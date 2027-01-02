"""session_from_portal.py with a made-up portal: who it accepts, what it remembers, and that a fault means signed out."""
import http.server
import json
import os
import threading
import types

import session_from_portal as s

asked = []


class Portal(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        asked.append((self.path, self.headers.get("Host"), self.headers.get("Cookie")))
        good = self.headers.get("Cookie") == "sdi=good"
        self.send_response(200 if good else 401)
        self.end_headers()
        self.wfile.write(json.dumps({"signed_in": good, "sso_enabled": True, "kind": "user", "email": "a@b.test"}
                                    if good else {"signed_in": False}).encode())

    def log_message(self, *a):
        pass


def req(cookie=None, host="apps.example.test"):
    return types.SimpleNamespace(cookies={"sdi": cookie} if cookie else {}, headers={"host": host})


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Portal)
threading.Thread(target=srv.serve_forever, daemon=True).start()
fails = []


def t(name, got, want):
    print(("OK    " if got == want else "FAIL  ") + name + ("" if got == want else f": {got!r}"))
    fails.extend([name] if got != want else [])


def auth(here=None):
    return types.SimpleNamespace(COOKIE_NAME="sdi", current_user=lambda r: here, request_host=lambda r: r.headers["host"])


os.environ["SDI_SESSION_FROM"] = ""
t("no address set: nothing changes", s.install(auth()), False)
os.environ["SDI_SESSION_FROM"] = f"http://127.0.0.1:{srv.server_port}"
a = auth()
t("installed", s.install(a), True)
t("a second install does nothing", s.install(a), False)
t("signed in on the portal", a.current_user(req("good")), {"kind": "user", "email": "a@b.test"})
n = len(asked)
a.current_user(req("good"))
t("the answer is remembered", len(asked), n)
t("the portal is asked with the same host and only the sign-in cookie", asked[0], ("/api/me", "apps.example.test", "sdi=good"))
t("another cookie", a.current_user(req("bad")), None)
t("no cookie: the portal isn't asked", (a.current_user(req()), len(asked)), (None, n + 1))
office = {"kind": "anonymous", "name": "Office network"}
b = auth(office)
s.install(b)
t("in the office: as before, not asked", (b.current_user(req("good")), len(asked)), (office, n + 1))
srv.shutdown()
srv.server_close()
s._seen.clear()
t("the portal doesn't answer: signed out", a.current_user(req("good")), None)
print("ALL PASS" if not fails else f"{len(fails)} FAILED")
raise SystemExit(bool(fails))
