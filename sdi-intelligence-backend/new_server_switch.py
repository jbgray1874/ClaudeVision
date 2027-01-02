r"""New server, step 3 (2 Jan 2027, SCRUM-432): moves everyone's Sage X3 pages to VM 1, or back.

Run ON VM 1 (10.0.0.249), in PowerShell as administrator, after new_server_pages.ps1:
    & "C:\Program Files\Python310\python.exe" \\10.0.0.5\c$\SDI_X3\repo\sdi-intelligence-backend\new_server_switch.py check
    ... check    looks only: is everything ready? Changes nothing.
    ... go       the same checks, then the move. Anything that fails on the way puts everything back as it was.
    ... back     moves everyone back to the old server, with what was typed since.
    ... update   after the move: brings the latest screens and code from the old server's copy and restarts the pages here.

The address, the menu and the sign-in stay the same. The front door on the old server (Caddy) sends the five sets of Sage X3
addresses here (x3_pages_split.py) and everything else to the portal there, as before. What `go` does, in order:
  1. the front door answers "moving, back in a few minutes" for the Sage X3 pages, so nothing typed meanwhile is lost
  2. the seven Sage X3 jobs are turned off on the old server, once any that is running has finished
  3. the data is copied once more
  4. the pages here start keeping their own copy of Sage X3 current (every 30 seconds, and the night's full read)
  5. the seven jobs are set up here, run as SYSTEM
  6. the front door sends people here, and every set of pages is asked for through it
The old portal isn't restarted and its settings aren't touched. Its own night read carries on into its own folder.
No setting's value is shown.
"""
import argparse
import csv
import datetime as dt
import io
import json
import os
import platform
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from new_server_check import settings  # noqa: E402
from x3_pages_split import NOT_READS, PREFIXES, READS  # noqa: E402

JOBS = ("SDI Customer Services morning email", "SDI Morrisons commission monthly email", "SDI Purchase invoice reader",
        "SDI Sage X3 top-up", "SDI Supplier invoices morning email", "SDI Tracker afternoon email", "SDI Tracker daily email")
MAIN, READER = "SDISagePages", "SDISageReader"
PORT, READERS = 8071, 6
INNER = 18071                                    # the portal's own port on the old server (setup_https_front_door.ps1)
NIGHT = "04:00"                                  # the full read here; the old server's own is at 05:30
SYSTEM = "S-1-5-18"
SAMPLES = tuple((p, s) for p, s in zip(PREFIXES, ("/dashboard", "/page", "/page", "/page", "/page"))) + (
    ("/api/live-orders", "/capacity"), ("/api/estimate-x3", "/runs"), ("/api/tracker", "/items"), ("/api/live-orders", "/status"))
PAGE_FILES = ("*_routes.py", "*_page.html", "live_orders_dashboard.html", "guide_ask.py", "tracker_export.py", "system_architecture.html",
              "x3_pages_app.py", "x3_pages_split.py", "session_from_portal.py")


class Stop(Exception):
    """Said to James as it is."""


class Machine:
    """Everything that touches either server, so the tests can stand in for it."""

    def __init__(self, a):
        self.a = a
        self.root, self.old_root = Path(a.root), Path(a.old_root)
        self.backend = self.root / "ClaudeVision" / "sdi-intelligence-backend"
        self.data = self.root / "ProgramData" / "SDI"
        self.flag = self.data / "new_server_live.txt"
        self.keep = self.data / "new_server_switch"
        self.door = self.old_root / "SDI_Caddy"
        self.key = ""

    def run(self, cmd, timeout=120):
        try:
            r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, errors="replace", timeout=timeout)
            return r.returncode, (r.stdout + "\n" + r.stderr).strip()
        except (OSError, subprocess.TimeoutExpired) as e:
            return -1, str(e)[:200]

    def admin(self):
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())

    # ---- services
    def service(self, name, old=False):
        code, text = self.run(["sc.exe"] + (["\\\\" + self.a.old] if old else []) + ["query", name])
        m = re.search(r"STATE\s*:\s*\d+\s+(\w+)", text)
        return m.group(1) if code == 0 and m else None

    def turn(self, name, want, old=False, wait=60):
        """want: RUNNING or STOPPED. True when it got there."""
        if self.service(name, old) != want:
            self.run(["sc.exe"] + (["\\\\" + self.a.old] if old else []) + ["start" if want == "RUNNING" else "stop", name])
        end = time.time() + wait
        while time.time() < end:
            if self.service(name, old) == want:
                return True
            time.sleep(1)
        return False

    def set_env(self, name, values):
        code, text = self.run([self.root / "Tools" / "nssm.exe", "set", name, "AppEnvironmentExtra", *values])
        if code:
            raise Stop(f"couldn't change {name}'s settings: {text[:160]}")

    # ---- jobs
    def task(self, name, *what, old=False):
        return self.run(["schtasks", "/" + what[0]] + (["/S", self.a.old] if old else []) + ["/TN", name, *what[1:]])

    def task_running(self, name, old=False):
        code, text = self.task(name, "Query", "/FO", "CSV", "/NH", old=old)
        row = next((r for r in csv.reader(io.StringIO(text)) if r and r[0].strip("\\") == name), None)
        return bool(row and row[-1].strip().lower() == "running")

    # ---- files
    def copy(self, src, dst, *more):
        log = Path(tempfile.gettempdir()) / f"sdi_step3_{re.sub(r'[^A-Za-z0-9]', '_', str(dst))}.log"
        code, _ = self.run(["robocopy", src, dst, "/E", "/COPY:DAT", "/DCOPY:T", "/R:2", "/W:2", "/MT:16", "/XJ", "/NP", "/NDL",
                            "/XF", "new_server_*", f"/LOG:{log}", *more], timeout=1800)
        return 0 <= code < 8, log

    # ---- asking a page
    def ask(self, url, timeout=20, host=None):
        """(status, the server that answered, text)"""
        h = {"X-SDI-Key": self.key} if self.key else {}
        if host:
            h["Host"] = host
        ctx = None
        root = self.door / "data" / "pki" / "authorities" / "local" / "root.crt"
        if url.startswith("https") and root.exists():
            ctx = ssl.create_default_context(cadata=root.read_text())
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}), *([urllib.request.HTTPSHandler(context=ctx)] if ctx else []))
        try:
            with op.open(urllib.request.Request(url, headers=h), timeout=timeout) as f:
                return f.status, f.headers.get("X-SDI-Server", ""), f.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("X-SDI-Server", ""), e.read().decode("utf-8", "replace")
        except (OSError, ValueError) as e:
            return 0, "", str(getattr(e, "reason", e))[:160]


# ---------------------------------------------------------------- the front door (pure text, so it's easy to test)
def door_line(folder="C:/SDI_Caddy"):
    return f"import {folder}/sage_pages*.caddy"


def with_door_line(text, folder="C:/SDI_Caddy"):
    """The Caddyfile with the one line that lets sage_pages.caddy say where the Sage X3 pages go. Same text if it's there."""
    if door_line(folder) in text:
        return text
    out, n = re.subn(rf"(?m)^([ \t]*)(reverse_proxy 127\.0\.0\.1:{INNER}\b[^\r\n]*)",
                     lambda m: f"{m[1]}{door_line(folder)}{NL(text)}{m[1]}{m[2]}", text)
    if n != 2:
        raise Stop(f"the front door's settings aren't as expected (the portal is named {n} times, not twice), so they weren't changed")
    return out


def NL(text):
    return "\r\n" if "\r\n" in text else "\n"


def door_paths():
    return " ".join(f"{p} {p}/*" for p in PREFIXES)


def door_closed():
    return ("# Written by new_server_switch.py: the Sage X3 pages are being moved.\n"
            f"@sage path {door_paths()}\n"
            "handle @sage {\n\theader Retry-After 120\n"
            "\trespond \"{\\\"detail\\\": \\\"This page is being moved to the new server. Try again in a few minutes.\\\"}\" 503\n}\n")


def door_open(to, port=PORT, readers=READERS):
    """Changes, jobs and everything not in READS: the main process. READS: whichever reader is least busy; if a reader doesn't
    take the connection the next one is tried."""
    each = " ".join(f"{to}:{port + n}" for n in range(1, readers + 1))
    return ("# Written by new_server_switch.py: where SDI Intelligence's Sage X3 pages run. Delete this file and restart\n"
            "# SDICaddy to send them to the portal on this server again (new_server_switch.py back also brings the data).\n"
            f"@sage path {door_paths()}\n"
            "handle @sage {\n"
            f"\t@readers {{\n\t\tmethod GET HEAD\n\t\tpath {' '.join(READS)}\n\t\tnot query {NOT_READS[0]}={NOT_READS[1]}\n\t}}\n"
            f"\thandle @readers {{\n\t\treverse_proxy {each} {{\n\t\t\tlb_policy least_conn\n\t\t\tlb_try_duration 5s\n"
            "\t\t\tfail_duration 10s\n\t\t}\n\t}\n"
            f"\thandle {{\n\t\treverse_proxy {to}:{port}\n\t}}\n}}\n")


# ---------------------------------------------------------------- a job's own file
def read_job(f):
    return Path(f).read_bytes().decode("utf-16")


def job_on(xml):
    """Is the job turned on? (Settings/Enabled; a trigger has its own.)"""
    s = re.search(r"<Settings>.*?</Settings>", xml, re.S)
    m = re.search(r"<Enabled>\s*(\w+)\s*</Enabled>", s[0]) if s else None
    return not m or m[1].lower() != "false"


def job_runs(xml):
    """(program, [arguments]) of what the job starts."""
    import html
    import shlex
    cmd = html.unescape((re.search(r"<Command>(.*?)</Command>", xml, re.S) or ["", ""])[1]).strip().strip('"')
    args = html.unescape((re.search(r"<Arguments>(.*?)</Arguments>", xml, re.S) or ["", ""])[1]).strip()
    return cmd, [x.strip('"') for x in shlex.split(args, posix=False)]


def job_for_here(xml, now):
    """The same job to set up here: turned on, run as SYSTEM, and with its first day set so that a time already past today
    isn't made up for the moment it's created (an email sent twice). A job that repeats in the day just carries on."""
    who = (re.search(r"<UserId>(.*?)</UserId>", xml, re.S) or ["", ""])[1].strip()
    xml = re.sub(r"(<Principal\b[^>]*>).*?(</Principal>)",
                 rf"\g<1><UserId>{SYSTEM}</UserId><RunLevel>HighestAvailable</RunLevel>\g<2>", xml, flags=re.S)

    def start(m):
        if "<Repetition>" in m[0]:
            return m[0]

        def day(b):
            t = b[3]
            first = now.date() if t[:8] > now.strftime("%H:%M:%S") else now.date() + dt.timedelta(days=1)
            return f"{b[1]}{first.isoformat()}T{t}{b[4]}" if b[2] <= first.isoformat() else b[0]
        return re.sub(r"(<StartBoundary>)(\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d[^<]*)(</StartBoundary>)", day, m[0])
    xml = re.sub(r"<(Calendar|Time|Daily|Weekly)Trigger>.*?</\1Trigger>", start, xml, flags=re.S)
    xml = re.sub(r"<Settings>.*?</Settings>", lambda m: re.sub(r"<Enabled>\s*\w+\s*</Enabled>", "<Enabled>true</Enabled>", m[0]), xml, flags=re.S)
    return xml, who


# ---------------------------------------------------------------- the steps
class Switch:
    def __init__(self, m, say=print):
        self.m, self.say = m, say
        self.undo = []                                   # (what, how), newest last: run backwards if a step fails

    def names(self):
        return [MAIN] + [f"{READER}{n}" for n in range(1, READERS + 1)]

    def ports(self):
        return range(PORT, PORT + READERS + 1)

    def env_of(self, name, live):
        v = [f"SDI_SESSION_FROM=http://{self.m.a.old}:8071", "PYTHONIOENCODING=utf-8", f"X3_LIVE={int(live)}"]
        if name == MAIN:
            return v + [f"LIVE_ORDERS_OVERNIGHT={NIGHT if live else 'off'}"]
        return v + ["LIVE_ORDERS_OVERNIGHT=off", "SDI_PAGES_ROLE=reader", "X3_LIVE_WORKER=0"]

    def job_file(self, name):
        return self.m.old_root / "Windows" / "System32" / "Tasks" / name

    # ---- looks only
    def check(self, moving=True):
        m, bad = self.m, []

        def line(ok, what, why=""):
            self.say(f"  {'OK   ' if ok else 'FAIL '} {what}" + (f": {why}" if why else ""))
            if not ok:
                bad.append(what)
            return ok
        if platform.node().upper() != m.a.only.upper():
            raise Stop(f"this is {platform.node()}, not {m.a.only}. Run it on VM 1 (10.0.0.249). Nothing was changed")
        if not m.admin():
            raise Stop("open PowerShell as administrator and run it again. Nothing was changed")
        m.key = settings(m.backend).get("SDI_API_KEY", "")
        line(bool(m.key), "the portal's settings are here")
        if moving and m.flag.exists():
            raise Stop("everyone is on this server already. Nothing was changed")
        if not moving and not m.flag.exists():
            raise Stop("everyone is on the old server already. Nothing was changed")
        up = []
        for p in self.ports():
            code, _, text = m.ask(f"http://127.0.0.1:{p}/api/x3-pages/health", 10)
            up.append(code == 200 and json.loads(text).get("role") == ("main" if p == PORT else "reader"))
        line(all(up), f"the pages and their {READERS} readers are running here",
             "" if all(up) else f"{up.count(True)} of {len(up)} answered: run new_server_pages.ps1 again")
        door = m.door / "Caddyfile"
        try:
            with_door_line(door.read_text(encoding="utf-8"))
            line(m.service("SDICaddy", old=True) == "RUNNING", "the front door on the old server is running, and its settings can be changed")
        except OSError as e:
            line(False, "the front door's settings", str(e)[:140])
        line(m.ask(f"http://{m.a.old}:8071/api/live-orders/capacity")[0] == 200, "the front door answers")
        self.say("  The seven jobs:")
        self.jobs = {}
        with ThreadPoolExecutor(7) as pool:
            for name, got in zip(JOBS, pool.map(self.try_job, JOBS)):
                ok, on, why = got
                line(ok, f"  {name}", why)
                self.jobs[name] = on
        for env in ("mig", "uat"):
            code, _, text = m.ask(f"http://{m.a.old if moving else '127.0.0.1'}:8071/api/live-orders/status?env={env}")
            if code == 200 and (json.loads(text).get("running") or json.loads(text).get("busy")):
                line(False, "nobody is regenerating Live Orders", "someone is: run this again when it's done")
                break
        else:
            line(True, "nobody is regenerating Live Orders")
        return bad

    def try_job(self, name):
        """Is the job readable, on, and can its program start on this machine? (--help only: it does nothing.)"""
        saved = self.m.keep / f"{name}.xml"
        try:
            xml = read_job(self.job_file(name))
        except (OSError, UnicodeError) as e:
            return False, False, f"couldn't be read on the old server ({str(e)[:100]})"
        on = job_on(xml)
        if not on and saved.exists() and not self.m.flag.exists() and job_on(read_job(saved)):
            on, xml = True, read_job(saved)              # an earlier try turned it off and didn't get to turn it on again
        prog, args = job_runs(xml)
        script = next((x for x in args if re.search(r"(?i)\.(py|ps1)$", x)), "")
        here = self.m.root / re.sub(r"^[A-Za-z]:[\\/]", "", script).replace("\\", os.sep) if script else None
        if not script or not here.exists():
            return False, on, f"its script isn't on this machine ({script or 'none named'})"
        if script.lower().endswith(".py"):
            code, text = self.m.run([prog, here, "--help"], timeout=90)
            if code:
                return False, on, "its program doesn't start here: " + (text.splitlines() or ["no answer"])[-1][:140]
        return True, on, "" if on else "it's turned off on the old server, so it stays off here"

    # ---- changes
    def doing(self, what, how):
        self.undo.append((what, how))

    def set_door(self, sage):
        """Writes what the front door does with the Sage X3 pages (None: as before the move), tries it, and restarts it."""
        m = self.m
        main, part = m.door / "Caddyfile", m.door / "sage_pages.caddy"
        text = main.read_bytes().decode("utf-8")
        new = with_door_line(text)
        with tempfile.TemporaryDirectory() as t:         # Caddy itself reads the new settings first, on a copy
            d = Path(t).as_posix()
            (Path(t) / "Caddyfile").write_bytes(new.replace(door_line(), door_line(d)).encode("utf-8"))
            if sage:
                (Path(t) / "sage_pages.caddy").write_bytes(sage.encode("utf-8"))
            exe = m.keep / "caddy.exe"
            if not exe.exists():
                shutil.copy2(m.door / "caddy.exe", exe)
            code, why = m.run([exe, "adapt", "--config", f"{d}/Caddyfile", "--adapter", "caddyfile"])
        if code:
            raise Stop("the front door didn't accept the new settings, so they weren't used: " + why.splitlines()[-1][:200])
        kept = m.door / "Caddyfile.before_new_server"
        if not kept.exists():
            kept.write_bytes(main.read_bytes())
        if sage:
            self.put(part, sage)
        elif part.exists():
            part.unlink()
        if new != text:
            self.put(main, new)
        m.turn("SDICaddy", "STOPPED", old=True)
        if not m.turn("SDICaddy", "RUNNING", old=True):
            raise Stop("the front door didn't start again")

    @staticmethod
    def put(f, text):
        tmp = f.with_name(f.name + ".new")
        tmp.write_bytes(text.encode("utf-8"))
        os.replace(tmp, f)

    def through_door(self, want, secs=40):
        """Asks the front door for a few of the pages (and for the portal itself). want: this machine's name (moved), "" (on
        the old server) or 503 (closed). Returns what was wrong, or ''."""
        end, why = time.time() + secs, "no answer"
        bases = [(f"http://{self.m.a.old}:8071", None), (self.m.a.https, None)]
        while time.time() < end:
            why = ""
            for base, host in bases:
                for p, s in SAMPLES:
                    code, who, text = self.m.ask(base + p + s, 60, host)
                    good = code == 503 and "being moved" in text if want == 503 else code in (200, 403) and who.upper() == want.upper()
                    if not good and not why:
                        why = f"{base}{p}{s} answered {code or text} from {who or 'the old server'}"
                code, who, text = self.m.ask(base + "/api/me", 30, host)
                if (code not in (200, 401) or who) and not why:
                    why = f"the rest of the portal ({base}/api/me) answered {code or text} from {who or 'the old server'}"
            if not why:
                return ""
            time.sleep(2)
        return why

    def services_here(self, live):
        for n in self.names():
            self.m.set_env(n, self.env_of(n, live))
        for n in self.names():
            if not self.m.turn(n, "RUNNING"):
                raise Stop(f"{n} didn't start here")
        end = time.time() + 90
        todo = list(self.ports())
        while todo and time.time() < end:
            code, _, text = self.m.ask(f"http://127.0.0.1:{todo[0]}/api/x3-pages/health", 5)
            if code == 200 and json.loads(text).get("real_time") == str(int(live)):
                todo.pop(0)
            else:
                time.sleep(1)
        if todo:
            raise Stop(f"the pages here on port {todo[0]} didn't answer")

    def stop_here(self):
        for n in reversed(self.names()):
            if not self.m.turn(n, "STOPPED"):
                raise Stop(f"{n} didn't stop here")

    def wait_jobs(self, old):
        end = time.time() + 600
        for n in JOBS:
            while self.m.task_running(n, old=old):
                if time.time() > end:
                    raise Stop(f"{n} was still running after 10 minutes")
                time.sleep(3)

    def old_jobs(self, on):
        for n in JOBS:
            if self.jobs.get(n):
                code, why = self.m.task(n, "Change", "/ENABLE" if on else "/DISABLE", old=True)
                if code:
                    raise Stop(f"couldn't turn {'on' if on else 'off'} {n} on the old server: {why[:140]}")

    def clear_markers(self):
        """Locks and heartbeats copied from a round that was running on the other server would hold up the first one here."""
        for d in (self.m.data / "LiveOrders").glob("X3_exports*"):
            for n in ("_sync.lock", "_full_read_running.txt", "_live_worker.json"):
                (d / n).unlink(missing_ok=True)

    def go(self):
        m, say = self.m, self.say
        m.keep.mkdir(parents=True, exist_ok=True)
        for n in JOBS:                                    # as they are on the old server, before anything is turned off
            if job_on(read_job(self.job_file(n))) or not (m.keep / f"{n}.xml").exists():
                shutil.copy2(self.job_file(n), m.keep / f"{n}.xml")
        t0 = time.time()

        self.doing("the front door", lambda: self.set_door(None))
        self.set_door(door_closed())
        why = self.through_door(503)
        if why:
            raise Stop("the front door didn't close: " + why)
        say('  OK    the Sage X3 pages say "being moved"; the rest of the portal is as before')

        self.doing("the jobs on the old server", lambda: self.old_jobs(True))
        self.old_jobs(False)
        self.wait_jobs(old=True)
        say("  OK    the seven jobs are off on the old server, and none is still running")

        self.doing("the pages here", lambda: self.services_here(False))
        self.stop_here()
        for rel in ("ProgramData/SDI", "Users/administrator.SDI/SDI_X3_runs"):
            ok, log = m.copy(m.old_root / rel, m.root / rel)
            if not ok:
                raise Stop(f"{rel} didn't copy completely (see {log})")
        self.clear_markers()
        say("  OK    the data is copied")

        self.services_here(True)
        say(f"  OK    the pages are running here, with Sage X3 read every 30 seconds and in full at {NIGHT}")

        self.doing("the jobs here", self.jobs_here_off)
        others = []
        for n in JOBS:
            if not self.jobs.get(n):
                continue
            xml, who = job_for_here(read_job(m.keep / f"{n}.xml"), dt.datetime.now())
            f = m.keep / f"{n}.here.xml"
            f.write_bytes(xml.encode("utf-16"))
            code, why = m.run(["schtasks", "/Create", "/TN", n, "/XML", f, "/F"])
            if code:
                raise Stop(f"couldn't set up {n} here: {why[:160]}")
            if who and who not in (SYSTEM, "SYSTEM", "NT AUTHORITY\\SYSTEM"):
                others.append(n)
        say(f"  OK    {sum(bool(x) for x in self.jobs.values())} jobs are set up here, run as SYSTEM"
            + (f" (on the old server these ran as someone else: {', '.join(others)})" if others else ""))

        self.set_door(door_open(m.a.new))
        why = self.through_door(platform.node())
        if why:
            raise Stop("people couldn't be sent here: " + why)
        m.flag.write_text(f"{dt.datetime.now():%Y-%m-%d %H:%M} everyone's Sage X3 pages moved to {platform.node()}\n", encoding="utf-8")
        self.undo = []
        say(f"  OK    the front door sends the Sage X3 pages here, at both addresses. It took {time.time() - t0:.0f} seconds")
        self.current()

    def current(self):
        """Is the real-time copy running? Said, not a reason to go back: the 5-minute job covers it."""
        for env in ("mig", "uat", "live"):
            live, end = False, time.time() + 75
            while not live and time.time() < end:
                code, _, text = self.m.ask(f"http://127.0.0.1:{PORT}/api/live-orders/x3/live?env={env}")
                if code == 400:
                    break                                 # live isn't set up here yet
                s = json.loads(text) if code == 200 else {}
                live = bool(s.get("live") and s.get("rounds"))
                if not live:
                    time.sleep(3)
            if code != 400:
                self.say(f"  {'OK   ' if live else 'CHECK'} [{env}] " + (f"Sage X3 read at {s.get('as_at')}" if live else
                         f"no round finished yet{': ' + s['error'] if s.get('error') else ''}"))

    def jobs_here_off(self):
        for n in JOBS:
            self.m.task(n, "Change", "/DISABLE")

    def put_back(self):
        """A step failed: everything done so far is undone, newest first."""
        bad = []
        while self.undo:
            what, how = self.undo.pop()
            try:
                how()
                self.say(f"  OK    put back: {what}")
            except (Stop, OSError) as e:
                bad.append(what)
                self.say(f"  FAIL  {what} couldn't be put back: {str(e)[:200]}")
        why = self.through_door("")
        self.say("  OK    everyone is on the old server, as before" if not why and not bad else f"  FAIL  {why or 'see above'}. Tell Claude now")

    def back(self):
        m, say = self.m, self.say
        m.keep.mkdir(parents=True, exist_ok=True)
        self.jobs = {n: (m.keep / f"{n}.xml").exists() and job_on(read_job(m.keep / f"{n}.xml")) for n in JOBS}
        self.set_door(door_closed())
        say('  OK    the Sage X3 pages say "being moved"')
        self.jobs_here_off()
        self.wait_jobs(old=False)
        self.stop_here()
        for rel in ("ProgramData/SDI", "Users/administrator.SDI/SDI_X3_runs"):
            ok, log = m.copy(m.root / rel, m.old_root / rel, "/XO", "/XD", "new_server_switch")
            if not ok:
                raise Stop(f"{rel} didn't copy back completely (see {log}). The pages are still closed: tell Claude now")
        say("  OK    what was typed here is on the old server")
        self.old_jobs(True)
        self.set_door(None)
        why = self.through_door("")
        if why:
            raise Stop("the old server isn't answering for everything: " + why)
        m.flag.unlink()
        self.services_here(False)
        say("  OK    everyone is on the old server again, and its jobs are on")

    def update(self):
        """The latest code: the repo from the old server's copy, the screens beside the portal's files, then a restart."""
        m, src = self.m, self.m.root / "SDI_X3" / "repo" / "sdi-intelligence-backend"
        ok, log = m.copy(m.old_root / "SDI_X3" / "repo", m.root / "SDI_X3" / "repo")
        if not ok:
            raise Stop(f"the code didn't copy completely (see {log})")
        n = 0
        for f in sorted({x for p in PAGE_FILES for x in src.glob(p)}):
            to = m.backend / f.name
            if to.exists() and to.read_bytes() != f.read_bytes():
                shutil.copy2(f, to)
                n += 1
        self.stop_here()
        self.services_here(m.flag.exists())
        self.say(f"  OK    {n} screen files changed, and the pages are running again")


def main(argv=None, machine=Machine, say=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("check", "go", "back", "update"))
    ap.add_argument("--old", default="10.0.0.5")
    ap.add_argument("--new", default="10.0.0.249")
    ap.add_argument("--only", default="SDI-AIBVM01", help="the one machine this may run on")
    ap.add_argument("--root", default="C:\\")
    ap.add_argument("--old-root", default=r"\\10.0.0.5\c$")
    ap.add_argument("--https", default="https://sdi-app01.sdi.local:8443")
    a = ap.parse_args(argv)
    lines = []

    def tell(t):
        lines.append(t)
        print(t, flush=True)
    say = say or tell
    say(f"== New server, step 3 ({a.what}): {platform.node()}, {dt.datetime.now():%d %b %Y %H:%M} ==")
    m = machine(a)
    s = Switch(m, say)
    code = 0
    try:
        if a.what == "update":
            if platform.node().upper() != a.only.upper() or not m.admin():
                raise Stop(f"run it on {a.only}, in PowerShell as administrator. Nothing was changed")
            m.key = settings(m.backend).get("SDI_API_KEY", "")
            s.update()
        else:
            bad = s.check(moving=a.what != "back")
            if bad and a.what != "back":
                raise Stop("not ready yet (the lines marked FAIL above). Nothing was changed")
            if a.what == "check":
                say("Ready. Nothing was changed.")
            else:
                say("\n== Moving ==" if a.what == "go" else "\n== Moving back ==")
                getattr(s, a.what)()
    except (Stop, OSError, ValueError) as e:
        code = 1
        say(f"STOPPED: {e}")
        if s.undo:
            say("\n== Putting everything back ==")
            s.put_back()
    try:
        subprocess.run(["clip"], input="\r\n".join(lines).encode("utf-16"), timeout=20)
        print("\nThe result is on your clipboard: paste it to Claude.")
    except (OSError, subprocess.TimeoutExpired):
        pass
    return code


if __name__ == "__main__":
    sys.exit(main())
