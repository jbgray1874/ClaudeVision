"""Microsoft sign-in for the Sage X3 pages when they run on their own server (2 Jan 2027).

People sign in on the portal, which keeps the sessions (sessions.db) on its own machine. When the Sage X3 pages run on
another machine they don't have that file, so a signed-in person would look signed out. This asks the portal who the
cookie belongs to (its own /api/me) and remembers the answer for a minute. Nothing else is passed on or kept.

SDI_SESSION_FROM   the portal's address, e.g. http://10.0.0.5:8071. Empty: nothing is asked, sign-in works as before.
"""
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request

KEEP = 60                       # seconds an answer is remembered (signing out takes effect within this time)
_seen, _lock = {}, threading.Lock()


def ask(base, cookie_name, cookie, host, timeout=6):
    """The signed-in person as the portal knows them, or None. Any fault means None: the page then asks for sign-in."""
    r = urllib.request.Request(base.rstrip("/") + "/api/me", headers={"Cookie": f"{cookie_name}={cookie}", "Host": host})
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(r, timeout=timeout) as f:
            u = json.loads(f.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError):
        return None
    if not isinstance(u, dict) or not u.get("signed_in") or u.get("kind") != "user":
        return None
    return {k: v for k, v in u.items() if k not in ("signed_in", "sso_enabled")}


def install(auth):
    """auth.current_user also accepts a session the portal holds. The checks that come before it are unchanged."""
    base = os.getenv("SDI_SESSION_FROM", "").strip()
    if not base or getattr(auth, "_sdi_session_from", None):
        return False
    here = auth.current_user

    def current_user(request):
        u = here(request)
        if u is not None and u.get("kind") != "machine":
            return u
        raw = request.cookies.get(auth.COOKIE_NAME)
        if not raw:
            return u
        key = hashlib.sha256((auth.request_host(request) + "\n" + raw).encode("utf-8")).hexdigest()
        now = time.time()
        with _lock:
            for k in [k for k, v in _seen.items() if v[0] < now]:
                _seen.pop(k, None)
            hit = _seen.get(key)
        if hit:
            return hit[1]
        got = ask(base, auth.COOKIE_NAME, raw, request.headers.get("host", ""))
        if got:
            with _lock:
                _seen[key] = (now + KEEP, got)
        return got or u

    auth.current_user = current_user
    auth._sdi_session_from = base
    return True
