"""One-off (2 Jan 2027): puts back the laptop's own portal settings (.env) after the server's copy went over them.

The laptop's programs have been running since the morning, so they still hold the settings they started with. This takes
the laptop's newest own backup of .env (one the copy didn't bring), brings it up to date from a running app.py, and writes
it. The server's version is kept in C:\\SDI_laptop_recovery. It also reports the state of the portal's Python folder.

    python laptop_settings_restore.py            works it out and writes .env only if it's sure
    python laptop_settings_restore.py --check    works it out and writes nothing
    python laptop_settings_restore.py --python   puts the laptop's own package versions back in the portal's Python folder

Shows setting NAMES only, never a value. Refuses to run on a server.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

LINE = re.compile(r"^(\s*(?:export\s+)?)([A-Za-z_]\w*)(\s*=\s*)(.*?)(\s*)$")


def unquote(v):
    v = v.strip()
    return v[1:-1] if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'" else v


def read(p):
    """{name: value} of a settings file."""
    out = {}
    for line in Path(p).read_text(encoding="utf-8-sig", errors="replace").splitlines():
        m = LINE.match(line)
        if m and not line.lstrip().startswith("#"):
            out[m.group(2)] = unquote(m.group(4))
    return out


def copied_in(log):
    """The files the copy brought that weren't on the laptop before, as paths under ClaudeVision."""
    got = set()
    with open(log, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = re.match(r"\s+New File\s.*?\\ClaudeVision\\(.+?)\s*$", line)
            if m:
                got.add(m.group(1).replace("\\", "/").lower())
    return got


def own_backups(backend, brought):
    """The laptop's own earlier .env files, newest first."""
    hits = [p for p in Path(backend).glob(".env*") if p.is_file() and p.name not in (".env", ".env.example")
            and f"sdi-intelligence-backend/{p.name}".lower() not in brought]
    return sorted(hits, key=lambda p: p.stat().st_mtime, reverse=True)


def running_settings(names):
    """The settings held by the running app.py that has most of these names. Nothing is stopped or changed."""
    try:
        import psutil
    except ImportError:
        d = tempfile.mkdtemp()
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--target", d, "psutil"], capture_output=True, timeout=120)
        sys.path.insert(0, d)
        try:
            import psutil
        except ImportError:
            return {}, "psutil couldn't be installed"
    best, who = {}, "no running app.py could be read"
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        cmd = " ".join(p.info["cmdline"] or [])
        if "python" not in (p.info["name"] or "").lower() or "app.py" not in cmd:
            continue
        try:
            e = p.environ()
        except (psutil.Error, OSError):
            continue
        hit = {n: e[n] for n in names if n in e}
        if len(hit) > len(best):
            best, who = hit, f"app.py, process {p.info['pid']}"
    return best, who


def rebuild(base_text, running, server):
    """The backup's text with each value as the running program has it, plus settings added since the backup."""
    out, seen, changed = [], set(), []
    for line in base_text.splitlines():
        m = LINE.match(line)
        if m and not line.lstrip().startswith("#"):
            n = m.group(2)
            seen.add(n)
            if n in running and running[n] != unquote(m.group(4)):
                q = '"' if re.search(r"[\s#]", running[n]) and '"' not in running[n] else ""
                line = f"{m.group(1)}{n}{m.group(3)}{q}{running[n]}{q}"
                changed.append(n)
        out.append(line)
    added = [n for n in server if n in running and n not in seen]
    if added:
        out += ["", "# added since the backup this was rebuilt from (2 Jan 2027)"] + [f"{n}={running[n]}" for n in added]
    return "\n".join(out) + "\n", changed, added


def sure(base, running):
    """Only write when the running program really holds these settings: most of the backup's names are in it."""
    return bool(base) and sum(n in running for n in base) >= 0.8 * len(base)


def python_folder(backend, log):
    """Packages there in two versions, and the files that were in use and so weren't copied."""
    two = defaultdict(list)
    for p in (Path(backend) / ".venv" / "Lib" / "site-packages").glob("*.dist-info"):
        n, _, v = p.name[:-len(".dist-info")].rpartition("-")
        two[n.lower().replace("-", "_")].append(v)
    used = set()
    with open(log, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = re.search(r"ERROR \d+ .*?\\(\.venv\\.+?)\s*$", line)
            if m:
                used.add(m.group(1))
    return {k: sorted(v) for k, v in two.items() if len(v) > 1}, sorted(used)


def own_versions(two, brought):
    """{package: (the laptop's version, [the server's])} for each package there in two versions. The server's is the one
    whose folder the copy brought; if that doesn't leave exactly one, the package is left alone."""
    out = {}
    for n, vs in two.items():
        srv = [v for v in vs if any(re.match(rf"sdi-intelligence-backend/\.venv/lib/site-packages/{n.replace('_', '[-_.]')}-{re.escape(v.lower())}\.dist-info/", b)
                                    for b in brought)]
        mine = [v for v in vs if v not in srv]
        out[n] = (mine[0], srv) if len(mine) == 1 and srv else (None, srv)
    return out


def put_packages_back(a, log, run=subprocess.run):
    """Removes the version folders the server's copy brought, then installs the laptop's own versions again."""
    two, _ = python_folder(a.backend, log)
    site = Path(a.backend) / ".venv" / "Lib" / "site-packages"
    py = str(Path(a.backend) / ".venv" / "Scripts" / "python.exe")
    want = []
    print("== The portal's Python folder on the laptop ==")
    for n, (mine, srv) in sorted(own_versions(two, copied_in(log)).items()):
        if not mine:
            print(f"  CHECK {n}: can't tell which version was the laptop's, so it was left alone")
            continue
        for p in list(site.glob("*.dist-info")):
            m, _, v = p.name[:-len(".dist-info")].rpartition("-")
            if m.lower().replace("-", "_") == n and v in srv:
                shutil.move(str(p), str(Path(a.keep) / ("server_" + p.name)))
        want.append(f"{n}=={mine}")
        print(f"  {n}: back to {mine} (the server has {', '.join(srv)})")
    if not want:
        print("  nothing to put back")
        return 0
    r = run([py, "-m", "pip", "install", "--force-reinstall", "--no-deps", "--disable-pip-version-check", "-q", *want],
            capture_output=True, text=True)
    if r.returncode:
        print("  FAIL  pip: " + " ".join((r.stderr or r.stdout).strip().splitlines()[-3:])[:600])
    else:
        print(f"  OK    {len(want)} packages installed")
    c = run([py, "-m", "pip", "check", "--disable-pip-version-check"], capture_output=True, text=True)
    print("  pip check: " + ("; ".join(c.stdout.strip().splitlines()[:8]) or "no answer"))
    t = run([py, "-c", "import fastapi, uvicorn, pydantic, anthropic, openpyxl; print('ok')"], capture_output=True, text=True)
    print("  the portal's packages load: " + ("yes" if t.stdout.strip() == "ok" else "NO - " + (t.stderr.strip().splitlines() or [""])[-1][:200]))
    return r.returncode


def main(argv=None, running=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--python", action="store_true")
    ap.add_argument("--backend", default=r"C:\ClaudeVision\sdi-intelligence-backend")
    ap.add_argument("--keep", default=r"C:\SDI_laptop_recovery")
    a = ap.parse_args(argv)
    if re.match(r"(?i)SDI-(APP|AI|DC|RDS)", os.environ.get("COMPUTERNAME", "")):
        print(f"STOPPED: this is {os.environ['COMPUTERNAME']}, a server. Nothing was changed.")
        return 1
    log = Path(a.keep) / "sdi_copy_ClaudeVision.log"
    if a.python:
        return put_packages_back(a, log)
    env = Path(a.backend) / ".env"
    server = read(env)
    mine = own_backups(a.backend, copied_in(log))
    print("== The laptop's own settings ==")
    for p in mine[:4]:
        print(f"  own backup: {p.name} ({len(read(p))} settings)")
    if not mine:
        print("  no backup of the laptop's own was found. Nothing was changed.")
        return 1
    base = read(mine[0])
    held, who = running(set(base) | set(server)) if running else running_settings(set(base) | set(server))
    print(f"  still held by: {who} ({len(held)} settings)")
    text, changed, added = rebuild(mine[0].read_text(encoding="utf-8-sig", errors="replace"), held, server)
    print(f"  newer than the backup: {', '.join(changed) or 'none'}")
    print(f"  added since the backup: {', '.join(added) or 'none'}")
    gone = [n for n in base if n not in held]
    print(f"  in the backup, not held now: {', '.join(gone) or 'none'}")
    print(f"  server settings the laptop didn't have: {len([n for n in server if n not in base and n not in held])}")
    if a.check or not sure(base, held):
        print("  .env NOT written: " + ("check only" if a.check else "too few of the settings could be read, so it isn't safe to say"))
    else:
        shutil.copy2(env, Path(a.keep) / "server.env")
        env.write_text(text, encoding="utf-8")
        print(f"  OK: .env is the laptop's own again ({len(read(env))} settings). The server's is kept in {a.keep}")
    two, used = python_folder(a.backend, log)
    print("\n== The portal's Python folder on the laptop ==")
    print(f"  in two versions: {', '.join(f'{k} ({chr(32).join(v)})' for k, v in sorted(two.items())) or 'none'}")
    print(f"  in use, so not copied: {len(used)}")
    for u in used[:20]:
        print(f"    {u}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
