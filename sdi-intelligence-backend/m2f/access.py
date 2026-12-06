"""
The Monday2Friday access code: one shared code that opens Monday2Friday on the office link.

On the office network nobody signs in (auth.current_user says "anonymous"), so without this
anyone who can reach the server can read the forecast, the projects and the invoicing rules.
Those are confidential, so once an admin sets an access code, an anonymous visitor sees a
"Monday2Friday is private" page until they type it. The code is shared by the people who should
have it (James, Kayleigh and whoever she passes it to).

  * Made ON THE SERVER (6 Dec, the same way as the Daily Sales and Regional Revenue passcodes):
    add_live_orders_to_portal.py --m2f-passcode makes one up and shows it ONCE; only a salted PBKDF2
    hash is kept, in M2F_DATA_DIR/_access.json, so it takes effect at once, with no restart and
    nothing in .env. The page can no longer set, change or turn it off (m2f_routes refuses it).
  * A browser that types it gets a signed, HttpOnly cookie for 30 days (M2F_ACCESS_DAYS). The
    signing key is derived from the stored hash, so changing the code signs everyone out.
  * Wrong codes are limited to 8 a quarter of an hour per address.
  * Signed-in people (Microsoft sign-in) and machine callers with the service key are not asked:
    sign-in and the workspace allow lists already decide what they may see.
  * Lost the code with nobody unlocked? Delete _access.json in the data folder on the server;
    Monday2Friday is then open again until a new code is set.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

COOKIE = "m2f_access"
REQUIRED = "ACCESS_CODE_REQUIRED"            # the API's 403 detail, which the pages look for
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I/L to misread
ITERATIONS = 200_000
MAX_FAILS, WINDOW = 8, 15 * 60


def normalise(code: str) -> str:
    """Spaces and dashes don't matter, and nor does case, so a code read out over the phone works."""
    return "".join(ch for ch in str(code or "").upper() if ch.isalnum())


def new_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(12))
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"


def _pbkdf2(code: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", normalise(code).encode(), salt, iterations)


class AccessCode:
    def __init__(self, data_root: str | Path):
        self.path = Path(data_root) / "_access.json"
        self._lock = threading.Lock()
        self._fails: dict[str, list[float]] = {}

    # ── The stored code ──────────────────────────────────────────────────────
    def _read(self) -> dict | None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if data.get("hash") else None
        except (OSError, ValueError):
            return None

    def configured(self) -> bool:
        return self._read() is not None

    def info(self) -> dict:
        d = self._read() or {}
        return {"configured": bool(d), "set_at": d.get("set_at"), "set_by": d.get("set_by")}

    def set(self, code: str | None, by: str | None) -> str:
        """Store a new code (generated when none is given) and return it, for showing once."""
        code = (code or "").strip() or new_code()
        if len(normalise(code)) < 8:
            raise ValueError("An access code needs at least 8 letters or numbers.")
        salt = secrets.token_bytes(16)
        record = {"hash": f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${_pbkdf2(code, salt, ITERATIONS).hex()}",
                  "set_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "set_by": by}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record), encoding="utf-8")
        os.replace(tmp, self.path)
        return code

    def turn_off(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass

    def check(self, code: str) -> bool:
        d = self._read()
        if not d:
            return False
        try:
            _, iterations, salt, digest = d["hash"].split("$")
            return hmac.compare_digest(_pbkdf2(code, bytes.fromhex(salt), int(iterations)).hex(), digest)
        except (ValueError, KeyError):
            return False

    # ── Who is asked, and the browser's pass ─────────────────────────────────
    @staticmethod
    def applies_to(user: dict) -> bool:
        return user.get("kind") == "anonymous"

    def _key(self) -> bytes | None:
        d = self._read()
        return hashlib.sha256(("m2f-access:" + d["hash"]).encode()).digest() if d else None

    def make_cookie(self, now: float | None = None) -> tuple[str, int]:
        days = max(1, int(os.getenv("M2F_ACCESS_DAYS", "30") or 30))
        exp = int((now or time.time()) + days * 86400)
        sig = hmac.new(self._key(), f"m2f|{exp}".encode(), hashlib.sha256).hexdigest()
        return f"{exp}.{sig}", days * 86400

    def cookie_ok(self, value: str | None, now: float | None = None) -> bool:
        key = self._key()
        if not key or not value or "." not in value:
            return False
        exp, sig = value.split(".", 1)
        if not exp.isdigit() or int(exp) < (now or time.time()):
            return False
        return hmac.compare_digest(sig, hmac.new(key, f"m2f|{exp}".encode(), hashlib.sha256).hexdigest())

    def locked_for(self, user: dict, cookie: str | None) -> bool:
        return self.configured() and self.applies_to(user) and not self.cookie_ok(cookie)

    # ── Guessing ─────────────────────────────────────────────────────────────
    def too_many(self, who: str, now: float | None = None) -> bool:
        now = now or time.time()
        with self._lock:
            recent = [t for t in self._fails.get(who, []) if now - t < WINDOW]
            self._fails[who] = recent
            return len(recent) >= MAX_FAILS

    def failed(self, who: str, now: float | None = None) -> None:
        with self._lock:
            self._fails.setdefault(who, []).append(now or time.time())

    def succeeded(self, who: str) -> None:
        with self._lock:
            self._fails.pop(who, None)
