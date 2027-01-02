"""The checks behind new_server_setup.ps1 (2 Jan 2027, SCRUM-431): is this machine ready to run SDI Intelligence?

    drivers   the SQL Server drivers the portal's settings ask for
    settings  run as an administrator: how the old server runs the portal and its jobs, and which settings name that server
              or a folder that isn't here
    access    run as SYSTEM (the account the portal runs as): can it open each network folder, the database and Sage X3?

Shows setting NAMES, folders and addresses. Never a password, key, token or connection string. Reads only, except that
'access' makes and deletes one small file in each folder the portal saves to, as deploy_live_orders_server.ps1 does.
"""
import argparse
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SAVES_TO = ("LIVE_ORDERS_SHARE", "EST_SHARE", "CI_SHARE")      # the folders the portal saves workbooks and invoices to
OLD_NAMES = r"localhost|127\.0\.0\.1|10\.0\.0\.5(?!\d)|sdi-app01(?:\.sdi\.local)?"


def settings(backend):
    """{name: value} from the portal's .env and env\\common.env. The values never leave this file except as below."""
    got = {}
    for f in (Path(backend) / "env" / "common.env", Path(backend) / ".env"):
        if f.is_file():
            for line in f.read_text(encoding="utf-8-sig", errors="replace").splitlines():
                m = re.match(r"\s*(?:export\s+)?([A-Za-z_]\w*)\s*=\s*(.*?)\s*$", line)
                if m:
                    got[m.group(1)] = m.group(2).strip().strip("\"'")
    return got


def drivers(got):
    return sorted({d for v in got.values() for d in re.findall(r"ODBC Driver \d+ for SQL Server", v)})


def addresses(v):
    """Only scheme://host:port of each address on the old server - never the path, sign-in or query."""
    hits = []
    for m in re.finditer(rf"(?i)(?:(https?)://)?(?:[^/@\s|,;]*@)?\b({OLD_NAMES})(:\d+)?", v):
        hits.append((m.group(1) + "://" if m.group(1) else "") + m.group(2).lower() + (m.group(3) or ""))
    return sorted(set(hits))


def parts(v):
    return [p.strip().strip("\"'") for p in re.split(r"[|;,]", v) if p.strip()]


def folders(got, kind):
    """(name, path) for every local ('C:\\..') or network ('\\\\server\\..') path in the settings."""
    want = r"[A-Za-z]:\\" if kind == "local" else r"\\\\[^\\]+\\[^\\]+"
    return [(k, p) for k, v in got.items() for p in parts(v) if re.match(want, p)]


def on_old(path, old_root):
    """C:\\x -> \\\\10.0.0.5\\c$\\x (another drive letter: that drive's share)."""
    return re.sub(r"(?i)c\$$", lambda m: path[0].lower() + "$", old_root) + path[2:]


def old_service(old):
    """How the old server's portal service is started (names only for its extra settings)."""
    try:
        import winreg
        hk = winreg.ConnectRegistry("\\\\" + old, winreg.HKEY_LOCAL_MACHINE)
        with winreg.OpenKey(hk, r"SYSTEM\CurrentControlSet\Services\SDIIntelligence\Parameters") as k:
            vals = {}
            i = 0
            while True:
                try:
                    n, v, _ = winreg.EnumValue(k, i)
                except OSError:
                    break
                vals[n] = v
                i += 1
    except (ImportError, OSError) as e:
        return [f"  CHECK couldn't read the old server's service set-up: {str(e)[:120]}"]
    out = [f"  {n}: {vals[n]}" for n in ("Application", "AppParameters", "AppDirectory", "AppStdout") if vals.get(n)]
    extra = vals.get("AppEnvironmentExtra") or vals.get("AppEnvironment")
    if extra:
        extra = extra if isinstance(extra, list) else str(extra).split("\0")
        out.append("  extra settings (names): " + ", ".join(x.split("=", 1)[0] for x in extra if x))
    return out


def old_tasks(old_root):
    """The old server's own SDI scheduled tasks: name, on or off, and for our scripts the script and its options."""
    d = Path(old_root) / "Windows" / "System32" / "Tasks"
    out = []
    try:
        files = sorted(p for p in d.iterdir() if p.is_file() and re.search(r"(?i)sdi|brighthr", p.name))
    except OSError as e:
        return [f"  CHECK couldn't list the old server's scheduled tasks: {str(e)[:120]}"]
    for p in files:
        try:
            root = ET.fromstring(re.sub(r"^<\?xml[^>]*\?>", "", p.read_bytes().decode("utf-16", "replace").lstrip("\ufeff")))
        except (ET.ParseError, OSError):
            out.append(f"  ?    {p.name}: couldn't be read")
            continue
        ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
        off = (root.findtext("t:Settings/t:Enabled", "true", ns) or "true").lower() == "false"
        cmd = " ".join(f"{a.findtext('t:Command', '', ns)} {a.findtext('t:Arguments', '', ns)}"
                       for a in root.findall("t:Actions/t:Exec", ns))
        m = re.search(r"(?i)SDI_X3\\repo\\([^\"]+?\.(?:py|ps1))\"?\s*(.*)$", cmd)
        out.append(f"  {'off' if off else 'on ':<4} {p.name}" + (f" | {m.group(1)} {m.group(2)[:110]}".rstrip() if m else ""))
    return out or ["  none found"]


def report_settings(a):
    got = settings(a.backend)
    print(f"\n== How the old server runs the portal ==")
    print("\n".join(old_service(a.old)))
    print("\n== The old server's SDI scheduled tasks ==")
    print("\n".join(old_tasks(a.old_root)))
    print(f"\n== Settings ({len(got)}) that name the old server ==")
    hits = [(k, addresses(v)) for k, v in got.items()]
    print("\n".join(f"  {k}: {', '.join(h)}" for k, h in hits if h) or "  none")
    print("\n== Folders in the settings that aren't on this machine ==")
    miss = []
    for k, p in folders(got, "local"):
        if not os.path.exists(p):
            there = os.path.exists(on_old(p, a.old_root))
            miss.append(f"  {k}: {p} ({'on the old server, not copied' if there else 'not on the old server either'})")
    print("\n".join(miss) or "  none")
    return 0


def try_folder(k, p):
    try:
        os.listdir(p) if os.path.isdir(p) else open(p, "rb").close()
    except OSError as e:
        return f"  FAIL  {k}: {p} ({e.strerror or e})"
    if k not in SAVES_TO:
        return f"  OK    {k}: {p}"
    t = os.path.join(p, "_sdi_new_server_test.tmp")
    try:
        with open(t, "w") as f:
            f.write("ok")
        os.remove(t)
        return f"  OK    {k}: {p} (can save there)"
    except OSError as e:
        return f"  FAIL  {k}: {p} opens, but can't be saved to ({e.strerror or e})"


def try_database(a, got):
    """Each connection the portal uses: opens it, asks for nothing but 1, closes it."""
    code = ("import os,sys,re\n"
            "sys.path.insert(0, os.getcwd())\n"
            "import pyodbc, config\n"
            "from dotenv import dotenv_values\n"
            "c = {'the portal': config.db_connection_string()} if getattr(config, 'DB_CONFIGURED', False) else {}\n"
            "c.update({k: v for k, v in dotenv_values('.env').items() if v and re.match(r'(?i)\\s*DRIVER\\s*=', v)})\n"
            "for k, v in c.items():\n"
            "    try:\n"
            "        x = pyodbc.connect(v, timeout=8, readonly=True); x.cursor().execute('SELECT 1').fetchone(); x.close()\n"
            "        print('  OK    ' + k)\n"
            "    except Exception as e:\n"
            "        print('  FAIL  ' + k + ': ' + re.sub(r'(?i)(pwd|password)\\s*=[^;]*', r'\\1=***', str(e))[:220])\n"
            "print('  --    no database in the settings' if not c else '', end='')\n")
    py = Path(a.backend) / ".venv" / "Scripts" / "python.exe"
    py = str(py) if py.exists() else sys.executable
    try:
        r = subprocess.run([py, "-c", code], cwd=a.backend, capture_output=True, text=True, timeout=60)
        if r.returncode:
            return "  FAIL  " + (r.stderr.strip().splitlines() or ["no answer"])[-1][:220]
        return r.stdout.rstrip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"  FAIL  couldn't run the test: {str(e)[:160]}"


def try_sage(a, got):
    """x3_verify.py connections for each environment that's set up: read-only checks, from this machine."""
    home = Path(__file__).resolve().parent.parent / "sagex3" / "integration" / "x3_api"
    conf = got.get("X3_API_CONFIG", "")
    if not conf or not os.path.exists(conf):
        return "  FAIL  the Sage X3 settings file isn't here"
    env = dict(os.environ, **{k: got[k] for k in ("X3_API_CONFIG", "X3_LOAD_CONFIG", "X3_EXPORT_DIR") if got.get(k)})
    envs = ["mig", "uat"] + (["live"] if Path(conf).with_name(Path(conf).stem + "_live.json").exists() else [])
    out = []
    for e in envs:
        try:
            r = subprocess.run([sys.executable, str(home / "x3_verify.py"), "connections", "--env", e], cwd=home, env=env,
                               capture_output=True, text=True, timeout=200)
            got_lines = [x for x in r.stdout.splitlines() if re.match(r"\s*(OK|FAIL|--)\s", x)]
            out += [f"  [{e}] {x.strip()[:230]}" for x in got_lines] or [f"  FAIL  [{e}] {(r.stderr or r.stdout).strip()[-200:]}"]
        except (OSError, subprocess.TimeoutExpired) as x:
            out.append(f"  FAIL  [{e}] {str(x)[:160]}")
    return "\n".join(out)


def report_access(a):
    got = settings(a.backend)
    out = [f"\n== As the portal's own account ({os.environ.get('USERDOMAIN', '')}\\{os.environ.get('COMPUTERNAME', '')}$): network folders =="]
    seen, rows = set(), []
    for k, p in folders(got, "network"):
        if (p.lower(), k in SAVES_TO) not in seen:
            seen.add((p.lower(), k in SAVES_TO))
            rows.append(try_folder(k, p))
    out += rows or ["  none in the settings"]
    out += ["\n== Database ==", try_database(a, got), "\n== Sage X3 ==", try_sage(a, got), "-- end --"]
    text = "\n".join(out)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


# For the speed test: answers the server has to work for, and small enough that the network doesn't decide it.
WORK = ("/api/live-orders/prototypes", "/api/estimate-x3/runs", "/api/estimate-x3/saved", "/api/live-orders/history",
        "/api/live-orders/capacity", "/api/tracker/items")


def who_answers(a):
    """The address that answers each page on this machine: a reader (in turn) for what they may answer, else the main one.
    The front door will do the same (x3_pages_split.py)."""
    import itertools
    from x3_pages_split import can_read
    first, _, last = (a.readers or "").partition("-")
    ports = range(int(first), int(last or first) + 1) if first else ()
    turn, host = itertools.cycle(ports), a.new_url.rsplit(":", 1)[0]
    return lambda p: f"{host}:{next(turn)}" if ports and can_read("GET", p) else a.new_url


def busy(base, key, people, secs):
    """So many people asking at once for so many seconds: (answers, failures, typical seconds, slowest in 20, slowest)."""
    import threading
    import time
    took, bad, stop = [], [0], time.time() + secs

    def one(i):
        while time.time() < stop:
            p = WORK[i % len(WORK)]
            r = fetch(base(p), p, key, timeout=60)
            took.append(r[2])
            bad[0] += r[0] != 200
            i += 1
    ts = [threading.Thread(target=one, args=(i,)) for i in range(people)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    took.sort()
    return len(took), bad[0], took[len(took) // 2], took[int(len(took) * 0.95)], took[-1]


def report_speed(a):
    """The same work on both servers, after a first round that isn't counted. Reads only."""
    key = settings(a.backend).get("SDI_API_KEY", "")
    print("\n== Speed: the same work on both servers ==")
    for name, base in (("this machine", who_answers(a)), ("old server", lambda p: a.old_url)):
        for p in WORK * (12 if name == "this machine" and a.readers else 2):   # every reader has read each one first
            fetch(base(p), p, key)
        for people in (1, 15):
            n, bad, mid, p95, top = busy(base, key, people, a.secs)
            print(f"  {name:<13} {people:>2} at once: {n / a.secs:6.1f} answers a second; typical {mid:.2f}s, 1 in 20 over {p95:.2f}s, "
                  f"slowest {top:.2f}s" + (f"; {bad} FAILED" if bad else ""))
    print("\n== Can the switch be run from here? (looks only) ==")
    for what, cmd in (("services on the old server", ["sc.exe", "\\\\" + a.old, "query", "SDICaddy"]),
                      ("scheduled tasks on the old server", ["schtasks", "/Query", "/S", a.old, "/TN", "SDI Sage X3 top-up"])):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=40)
            print(f"  {'OK   ' if r.returncode == 0 else 'NO   '} {what}" + ("" if r.returncode == 0 else
                  ": " + " ".join((r.stderr or r.stdout).split())[:160]))
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"  NO    {what}: {str(e)[:120]}")
    return 0


def tls(host, port=443):
    """None if this Python can make a trusted connection to the host, else why not."""
    import socket
    import ssl
    try:
        with socket.create_connection((host, port), timeout=15) as c, ssl.create_default_context().wrap_socket(c, server_hostname=host):
            return None
    except OSError as e:
        return str(e)[:160]


def windows_visit(host):
    """Opens the site once the way Windows does, which fetches the site's root certificate if this machine hasn't got it
    yet. A new Windows machine holds only a few; Python reads the same list but can't fetch to it. Read only."""
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "[Net.ServicePointManager]::SecurityProtocol = 'Tls12'; try { Invoke-WebRequest "
                        f"'https://{host}/' -UseBasicParsing -TimeoutSec 20 | Out-Null }} catch {{ }}"], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        pass


def report_sage(a):
    """Sage X3 from this machine, a stage at a time, with no retries, so a fault says what it is."""
    import time
    got = settings(a.backend)
    home = Path(__file__).resolve().parent.parent / "sagex3" / "integration" / "x3_api"
    conf = got.get("X3_API_CONFIG", "")
    print("\n== Sage X3 from this machine ==")
    if not conf or not os.path.exists(conf):
        print("  FAIL  the Sage X3 settings file isn't here")
        return 1
    os.environ["X3_API_CONFIG"] = conf
    sys.path.insert(0, str(home))
    import x3_api
    from urllib.parse import urlsplit
    x3_api.CONF, x3_api.RETRY_WAITS, send = Path(conf), (), x3_api.http
    x3_api.http = lambda *p, **k: send(*p, **dict(k, timeout=45))
    done = {}
    for env in ["mig", "uat"] + (["live"] if Path(conf).with_name(Path(conf).stem + "_live.json").exists() else []):
        try:
            c = x3_api.for_env(x3_api.load_conf(), env)
            host = urlsplit(c["site"]).hostname
            if host not in done:
                why = tls(host)
                if why and "CERTIFICATE" in why.upper():
                    windows_visit(host)
                    again = tls(host)
                    print(f"  {'FAIL ' if again else 'OK   '} {host}: its certificate wasn't trusted here yet"
                          + (f", and still isn't ({again})" if again else ", and now is"))
                    why = again
                else:
                    print(f"  {'FAIL ' if why else 'OK   '} {host}: " + (why or "trusted connection"))
                done[host] = why
            if done[host]:
                print(f"  --    [{env}] not asked")
                continue
            t = time.time()
            d = x3_api.gql(c, "query { x3MasterData { product { query(first: 1) { edges { node { code } } } } } }")
            n = len((((d or {}).get("x3MasterData") or {}).get("product") or {}).get("query", {}).get("edges") or [])
            print(f"  {'OK   ' if n else 'CHECK'} [{env}] read {n} product in {time.time() - t:.1f}s")
        except (Exception, SystemExit) as e:                # noqa: BLE001 - say why, and carry on to the next
            print(f"  FAIL  [{env}] {x3_api.redact(str(e))[:220]}")
    exports = got.get("X3_EXPORT_DIR", "")
    base = Path(on_old(exports, a.old_root)).parent if exports else None
    print("  The old server's last Sage X3 round, for comparison:")
    for f in sorted(base.glob("*/sync.log")) if base and base.exists() else []:
        last = [x for x in f.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()][-1:]
        print(f"        {f.parent.name}: {(last or ['nothing yet'])[0].strip()[:170]}")
    return 0


# Pages and data that only read (never /regenerate, which starts work). "data" ones are asked for as the page asks.
PAGES = ("/api/live-orders/dashboard", "/api/live-orders/latest", "/api/live-orders/history", "/api/live-orders/files",
         "/api/live-orders/status", "/api/live-orders/capacity", "/api/live-orders/x3/live",
         "/api/live-orders/prototypes/page", "/api/live-orders/prototypes", "/api/live-orders/revenue/page",
         "/api/live-orders/search/page", "/api/live-orders/cs/page", "/api/live-orders/fgsl/page",
         "/api/live-orders/pinv/page", "/api/live-orders/recon/page", "/api/live-orders/architecture",
         "/api/estimate-x3/page", "/api/estimate-x3/runs", "/api/estimate-x3/saved", "/api/estimate-x3/x3/status",
         "/api/daily-sales/page", "/api/daily-sales/status", "/api/daily-sales/reports", "/api/daily-sales/inputs",
         "/api/tracker/page", "/api/tracker/items", "/api/tracker/changes",
         "/api/commercial-invoice/page", "/api/commercial-invoice/settings", "/api/commercial-invoice/storage",
         "/api/commercial-invoice/invoices")


def fetch(base, path, key, timeout=90):
    """(status, bytes, seconds) of one page. The key goes in the header and is never shown."""
    import time
    import urllib.error
    import urllib.request
    r = urllib.request.Request(base + path, headers={"X-SDI-Key": key} if key else {})
    t = time.time()
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=timeout) as f:
            return f.status, len(f.read()), time.time() - t
    except urllib.error.HTTPError as e:
        return e.code, len(e.read()), time.time() - t
    except OSError as e:
        return str(getattr(e, "reason", e))[:60], 0, time.time() - t


def report_pages(a):
    """Every Sage X3 page here beside the same page on the old server: the answer, its size and how long it took."""
    key = settings(a.backend).get("SDI_API_KEY", "")
    print("\n== Each page: this machine, and the old server ==")
    bad, t_new, t_old = 0, 0.0, 0.0
    here = who_answers(a)
    for p in PAGES:
        n, o = fetch(here(p), p, key), fetch(a.old_url, p, key)
        t_new, t_old = t_new + n[2], t_old + o[2]
        close = n[0] == o[0] and (n[1] == o[1] or abs(n[1] - o[1]) <= 0.1 * max(n[1], o[1], 1))
        # 403 on both is a page that wants its own passcode (Daily Sales), which this doesn't have
        word = "OK   " if n[0] in (200, 403) and close else "CHECK" if n[0] == o[0] or n[0] == 200 else "FAIL "
        bad += word != "OK   "
        print(f"  {word} {p}: {n[0]}, {n[1]:,} bytes, {n[2]:.1f}s (old server {o[0]}, {o[1]:,}, {o[2]:.1f}s)")
    print(f"  {len(PAGES) - bad} of {len(PAGES)} match. All of them took {t_new:.0f}s here and {t_old:.0f}s on the old server.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("part", choices=("drivers", "settings", "access", "pages", "sage", "speed"))
    ap.add_argument("--backend", default=r"C:\ClaudeVision\sdi-intelligence-backend")
    ap.add_argument("--old", default="10.0.0.5")
    ap.add_argument("--old-root", default=r"\\10.0.0.5\c$")
    ap.add_argument("--out", default="")
    ap.add_argument("--secs", type=int, default=15)
    ap.add_argument("--new-url", default="http://127.0.0.1:8071")
    ap.add_argument("--readers", default="", help="the readers' ports, e.g. 8072-8077")
    ap.add_argument("--old-url", default="http://10.0.0.5:8071")
    a = ap.parse_args(argv)
    if a.part == "drivers":
        print("\n".join(drivers(settings(a.backend))))
        return 0
    if a.part == "speed":
        return report_speed(a)
    if a.part == "sage":
        return report_sage(a)
    if a.part == "pages":
        return report_pages(a)
    return report_settings(a) if a.part == "settings" else report_access(a)


if __name__ == "__main__":
    sys.exit(main())
