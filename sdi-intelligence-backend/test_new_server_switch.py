"""Tests for the switch to the new server (2 Jan 2027), on made-up folders with stand-ins for Windows' own commands.
Run: python test_new_server_switch.py            (with CADDY=<path to caddy> the front door's settings are tried for real)"""
import datetime as dt
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import new_server_switch as S  # noqa: E402

fails = []


def ok(c, what):
    print(("PASS  " if c else "FAIL  ") + what)
    if not c:
        fails.append(what)


NODE, CADDY = platform.node(), os.environ.get("CADDY", "")
JOB = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><URI>\\{name}</URI></RegistrationInfo>
  <Triggers>{trigger}</Triggers>
  <Principals><Principal id="Author"><UserId>{who}</UserId><LogonType>Password</LogonType><RunLevel>HighestAvailable</RunLevel></Principal></Principals>
  <Settings><StartWhenAvailable>true</StartWhenAvailable><Enabled>{on}</Enabled></Settings>
  <Actions Context="Author"><Exec><Command>{prog}</Command><Arguments>{args}</Arguments></Exec></Actions>
</Task>"""
DAILY = "<CalendarTrigger><StartBoundary>2026-12-01T{t}</StartBoundary><Enabled>true</Enabled><ScheduleByWeek/></CalendarTrigger>"
OFTEN = "<TimeTrigger><Repetition><Interval>PT5M</Interval></Repetition><StartBoundary>2026-12-08T11:33:00</StartBoundary></TimeTrigger>"
DOOR = """{
	admin off
}

https://sdi-app01.sdi.local:8443 {
	tls internal
	reverse_proxy 127.0.0.1:18071
}

http://:8071 {
	redir @browser https://x{uri} 302
	reverse_proxy 127.0.0.1:18071
}
""".replace("\n", "\r\n").replace("	redir @browser https://x{uri} 302\r\n", "")


class Fake(S.Machine):
    """Two servers in two folders. fail: a step that goes wrong; log: what was done, in order."""
    fail, is_admin, busy_job = "", True, ""

    def __init__(self, a):
        super().__init__(a)
        self.services = {(n, False): "RUNNING" for n in ["SDISagePages"] + [f"SDISageReader{i}" for i in range(1, 7)]}
        self.services["SDICaddy", True] = "RUNNING"
        self.env, self.here, self.log, self.busy = {}, {}, [], 2

    def admin(self):
        return self.is_admin

    def service(self, name, old=False):
        return self.services.get((name, old))

    def turn(self, name, want, old=False, wait=60):
        if self.fail == f"{want} {name}" and not getattr(self, "failed", False):
            self.failed = True
            return False
        self.services[name, old] = want
        self.log.append(f"{name} {want}")
        return True

    def set_env(self, name, values):
        self.env[name] = dict(v.split("=", 1) for v in values)

    def old_job(self, name):
        return self.old_root / "Windows/System32/Tasks" / name

    def run(self, cmd, timeout=120):
        cmd = [str(c) for c in cmd]
        if cmd[0] == "schtasks":
            name, old = cmd[cmd.index("/TN") + 1], "/S" in cmd
            if cmd[1] == "/Query":
                self.busy -= self.busy_job == name
                return 0, f'"\\{name}","N/A","{"Running" if self.busy_job == name and self.busy > 0 else "Ready"}"'
            if cmd[1] == "/Create":
                if self.fail == "create":
                    return 1, "ERROR: Access is denied."
                self.here[name] = Path(cmd[cmd.index("/XML") + 1]).read_bytes().decode("utf-16")
                self.log.append(f"set up {name}")
                return 0, "SUCCESS"
            on = "true" if "/ENABLE" in cmd else "false"
            edit = lambda x: re.sub(r"(<StartWhenAvailable>true</StartWhenAvailable><Enabled>)\w+", rf"\g<1>{on}", x)
            if old:
                f = self.old_job(name)
                f.write_bytes(edit(f.read_bytes().decode("utf-16")).encode("utf-16"))
            elif name in self.here:
                self.here[name] = edit(self.here[name])
            self.log.append(f"{name} {'on' if on == 'true' else 'off'} {'old' if old else 'here'}")
            return 0, "SUCCESS"
        if cmd[0] == "robocopy":
            if self.fail == "copy":
                return 9, ""
            newer = "/XO" in cmd
            for f in Path(cmd[1]).rglob("*"):
                to = Path(cmd[2]) / f.relative_to(cmd[1])
                if f.is_file() and not f.name.startswith("new_server_") and "new_server_switch" not in f.parts and \
                        not (newer and to.exists() and to.stat().st_mtime >= f.stat().st_mtime):
                    to.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, to)
            self.log.append("copied back" if newer else "copied")
            return 1, ""
        if cmd[0].endswith("caddy.exe"):
            if self.fail == "caddy":
                return 1, "Error: adapting config"
            if CADDY:
                r = subprocess.run([CADDY] + cmd[1:], capture_output=True, text=True)
                return r.returncode, r.stdout + r.stderr
            return 0, ""
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout + r.stderr

    def ask(self, url, timeout=20, host=None):
        path = "/" + url.split("/", 3)[3]
        port = re.search(r":(\d+)/", url)[1]
        if "127.0.0.1" in url:
            n = "SDISagePages" if port == "8071" else f"SDISageReader{int(port) - 8071}"
            if self.services[n, False] != "RUNNING":
                return 0, "", "refused"
            if "health" in path:
                return 200, NODE, '{"role": "%s", "real_time": "%s"}' % ("main" if port == "8071" else "reader", self.env.get(n, {}).get("X3_LIVE", "0"))
            if "x3/live" in path:
                return (400, NODE, "") if "env=live" in path else (200, NODE, '{"live": true, "rounds": 1, "as_at": "now"}')
            return 200, NODE, "{}"
        if self.services["SDICaddy", True] != "RUNNING":
            return 0, "", "refused"
        part = self.door / "sage_pages.caddy"
        text = part.read_text() if part.exists() and S.door_line() in (self.door / "Caddyfile").read_text() else ""
        sage = any(path.startswith(p) for p in S.PREFIXES)
        if sage and "503" in text:
            return 503, "", "This page is being moved"
        if sage and "10.0.0.249" in text:
            return (502, "", "bad gateway") if self.fail == "door" else (200, NODE, "{}")
        return (401 if path == "/api/me" else 200), "", "{}"


def world():
    t = Path(tempfile.mkdtemp())
    new, old = t / "new", t / "old"
    be = new / "ClaudeVision/sdi-intelligence-backend"
    for d in (be / "env", new / "ProgramData/SDI/LiveOrders/X3_exports", new / "Users/administrator.SDI/SDI_X3_runs", new / "Tools",
              old / "ProgramData/SDI/LiveOrders/X3_exports", old / "Users/administrator.SDI/SDI_X3_runs", old / "SDI_Caddy",
              old / "Windows/System32/Tasks", new / "SDI_X3/repo/x"):
        d.mkdir(parents=True)
    (be / ".env").write_text("SDI_API_KEY=k\n")
    (old / "SDI_Caddy/Caddyfile").write_bytes(DOOR.encode())
    (old / "SDI_Caddy/caddy.exe").write_text("x")
    (old / "ProgramData/SDI/notes.json").write_text("typed today")
    (old / "ProgramData/SDI/LiveOrders/X3_exports/_sync.lock").write_text("1")
    (new / "ProgramData/SDI/x3_api_live.json").write_text("only here")
    (new / "SDI_X3/repo/x/job.py").write_text("import argparse\nargparse.ArgumentParser().parse_known_args()\n")
    (new / "SDI_X3/repo/x/job.ps1").write_text("")
    for n in S.JOBS:
        top = "top-up" in n
        (old / "Windows/System32/Tasks" / n).write_bytes(JOB.format(
            name=n, trigger=OFTEN if top else DAILY.format(t="00:00:01"), who="SDI\\someone" if "Tracker" in n else S.SYSTEM,
            on="false" if "commission" in n else "true", prog="powershell.exe" if top else f"&quot;{sys.executable}&quot;",
            args=r"-File C:\SDI_X3\repo\x\job.ps1" if top else r"C:\SDI_X3\repo\x\job.py send --env mig").encode("utf-16"))
    return new, old


def run(what, new, old, **k):
    said, made = [], []
    kind = type("F", (Fake,), k)
    code = S.main([what, "--root", str(new), "--old-root", str(old), "--only", k.pop("only", NODE)],
                  machine=lambda a: made.append(kind(a)) or made[0], say=said.append)
    return code, "\n".join(said), made[0]


def same(old, before):
    now = {n: (old / "Windows/System32/Tasks" / n).read_bytes() for n in S.JOBS}
    return now == before and not (old / "SDI_Caddy/sage_pages.caddy").exists()


S.time.sleep = lambda s: None
print("== looks only")
new, old = world()
jobs = {n: (old / "Windows/System32/Tasks" / n).read_bytes() for n in S.JOBS}
c, t, m = run("check", new, old)
ok(c == 0 and "Ready" in t and not m.log and same(old, jobs), "ready, and nothing was changed")
ok("stays off" in t, "a job that's off on the old server is said, and isn't a fault")
c, t, m = run("go", new, old, only="ANOTHER-PC")
ok(c == 1 and "not ANOTHER-PC" in t and not m.log, "refuses on any other machine")
c, t, m = run("go", new, old, is_admin=False)
ok(c == 1 and "administrator" in t and not m.log, "refuses without administrator")
(new / "SDI_X3/repo/x/job.py").rename(new / "SDI_X3/repo/x/job.py_")
c, t, m = run("go", new, old)
ok(c == 1 and "isn't on this machine" in t and not m.log, "a job whose script isn't here stops it before anything changes")
(new / "SDI_X3/repo/x/job.py_").rename(new / "SDI_X3/repo/x/job.py")
(new / "SDI_X3/repo/x/job.py").write_text("import a_module_not_here\n")
c, t, m = run("go", new, old)
ok(c == 1 and "doesn't start here" in t and not m.log, "so does one that can't start here")
(new / "SDI_X3/repo/x/job.py").write_text("import argparse\nargparse.ArgumentParser().parse_known_args()\n")

print("== the move")
c, t, m = run("go", new, old, busy_job=S.JOBS[2])
ok(c == 0 and "STOPPED" not in t, "it finishes" + ("" if c == 0 else "\n" + t))
i = m.log.index
ok(i("SDI Tracker daily email off old") < i("copied") < i("set up SDI Tracker daily email"), "old jobs off, then the copy, then the jobs here")
ok(S.JOBS[1] not in m.here and len(m.here) == 6, "six jobs set up here; the one that was off isn't")
ok(all("<Enabled>true</Enabled></Settings>" in x and S.SYSTEM in x and "Password" not in x for x in m.here.values()), "each on, and as SYSTEM")
tom = (dt.date.today() + dt.timedelta(days=1)).isoformat()
ok(f"<StartBoundary>{tom}T00:00:01" in m.here["SDI Tracker daily email"], "an email whose time has passed today starts tomorrow, so it isn't sent twice")
ok("2026-12-08T11:33:00" in m.here["SDI Sage X3 top-up"], "a job that repeats all day carries on at once")
ok(all("<Enabled>false</Enabled></Settings>" in (old / "Windows/System32/Tasks" / n).read_bytes().decode("utf-16") for n in S.JOBS), "all off on the old server")
ok((new / "ProgramData/SDI/notes.json").read_text() == "typed today" and (new / "ProgramData/SDI/x3_api_live.json").exists(), "the data came, and live Sage X3's settings here stayed")
ok(not (new / "ProgramData/SDI/LiveOrders/X3_exports/_sync.lock").exists(), "a lock from the old server isn't left behind")
ok(m.env["SDISagePages"]["LIVE_ORDERS_OVERNIGHT"] == S.NIGHT and m.env["SDISagePages"]["X3_LIVE"] == "1", "the main process keeps the copy current")
ok(all(m.env[f"SDISageReader{n}"] == {**m.env["SDISageReader1"]} and m.env[f"SDISageReader{n}"]["X3_LIVE_WORKER"] == "0" and
       m.env[f"SDISageReader{n}"]["LIVE_ORDERS_OVERNIGHT"] == "off" for n in range(1, 7)), "the readers don't")
door = (old / "SDI_Caddy/Caddyfile").read_bytes()
ok(door.count(b"import C:/SDI_Caddy/sage_pages*.caddy\r\n") == 2 and (old / "SDI_Caddy/Caddyfile.before_new_server").read_bytes() == DOOR.encode(), "the front door has the line in both places, and the earlier settings are kept")
ok((new / "ProgramData/SDI/new_server_live.txt").exists(), "noted as live, so the set-up scripts won't overwrite it")
c, t, _ = run("go", new, old)
ok(c == 1 and "already" in t, "a second go does nothing")

print("== back")
(new / "ProgramData/SDI/notes.json").write_text("typed on the new server")
os.utime(new / "ProgramData/SDI/notes.json", (4e9, 4e9))
(old / "ProgramData/SDI/other.json").write_text("the old server's own, newer")
os.utime(old / "ProgramData/SDI/other.json", (4e9, 4e9))
(new / "ProgramData/SDI/other.json").write_text("older copy")
c, t, m = run("back", new, old)
ok(c == 0 and same(old, jobs), "everyone's back, and the old jobs are as they were" + ("" if c == 0 else "\n" + t))
ok((old / "ProgramData/SDI/notes.json").read_text() == "typed on the new server", "what was typed on the new server came back")
ok("newer" in (old / "ProgramData/SDI/other.json").read_text(), "newer files of the old server's other programs are kept")
ok(not (new / "ProgramData/SDI/new_server_live.txt").exists() and m.env["SDISagePages"]["X3_LIVE"] == "0", "the new server is idle again")
c, t, m = run("go", new, old)
ok(c == 0 and len(m.here) == 6, "and it can be moved again")

print("== each way it can go wrong: everything is put back")
for what, why in (("caddy", "didn't accept"), ("copy", "didn't copy"), ("create", "couldn't set up"), ("door", "couldn't be sent here"),
                  ("STOPPED SDISageReader3", "didn't stop"), ("RUNNING SDISageReader3", "didn't start"), ("RUNNING SDICaddy", "didn't start again")):
    new, old = world()
    jobs = {n: (old / "Windows/System32/Tasks" / n).read_bytes() for n in S.JOBS}
    c, t, m = run("go", new, old, fail=what)
    good = c == 1 and why in t and not (new / "ProgramData/SDI/new_server_live.txt").exists() and m.services["SDICaddy", True] == "RUNNING"
    good = good and same(old, jobs) and not any("<Enabled>true</Enabled></Settings>" in x for x in m.here.values())
    ok(good and ("as before" in t or what == "caddy"), f"{what}" + ("" if good else "\n" + t))

print("== the front door's own words")
ok(S.with_door_line(S.with_door_line(DOOR)) == S.with_door_line(DOOR), "the line is added once")
try:
    S.with_door_line("http://:8071 {\n\treverse_proxy 127.0.0.1:18071\n}\n")
    ok(False, "unexpected settings are refused")
except S.Stop:
    ok(True, "unexpected settings are refused")
ok("sage_pages*.caddy" in (Path(__file__).resolve().parent / "setup_https_front_door.ps1").read_text(encoding="utf-8"), "setup_https_front_door.ps1 keeps the line when it's run again")
if CADDY:
    for name, text in (("closed", S.door_closed()), ("open", S.door_open("10.0.0.249"))):
        d = Path(tempfile.mkdtemp())
        (d / "sage_pages.caddy").write_text(text)
        (d / "Caddyfile").write_text(S.with_door_line(DOOR).replace(S.door_line(), S.door_line(d.as_posix())))
        r = subprocess.run([CADDY, "validate", "--config", str(d / "Caddyfile"), "--adapter", "caddyfile"], capture_output=True, text=True,
                           env=dict(os.environ, XDG_DATA_HOME=str(d), HOME=str(d)))
        ok(r.returncode == 0, f"Caddy itself accepts it, {name}" + ("" if not r.returncode else r.stderr[-300:]))
print("\nALL PASS" if not fails else f"\n{len(fails)} FAILED")
sys.exit(bool(fails))
