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
                               capture_output=True, text=True, timeout=75)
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("part", choices=("drivers", "settings", "access"))
    ap.add_argument("--backend", default=r"C:\ClaudeVision\sdi-intelligence-backend")
    ap.add_argument("--old", default="10.0.0.5")
    ap.add_argument("--old-root", default=r"\\10.0.0.5\c$")
    ap.add_argument("--out", default="")
    a = ap.parse_args(argv)
    if a.part == "drivers":
        print("\n".join(drivers(settings(a.backend))))
        return 0
    return report_settings(a) if a.part == "settings" else report_access(a)


if __name__ == "__main__":
    sys.exit(main())
