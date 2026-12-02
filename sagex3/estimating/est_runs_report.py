"""What happened in the latest Estimate -> X3 runs - READ ONLY, changes nothing (2 Dec 2026, SCRUM-210 / 242-244).

James, 2 Dec: "Dave said some part codes weren't matching off with estimate BOMs and he was getting error messages."
This prints, for the newest runs on the portal server: the estimate, the part, READY or NOT READY, every STOP / WARN
the pre-check gave (cell and reason), the live X3 check's result, and - when it was loaded - what Sage X3 answered for
each file (its own messages and any line that still differs). So we see exactly what Dave saw, without guessing.

Run in the SERVER window (it reads the portal's run folders):
    & "C:\\Program Files\\Python310\\python.exe" C:\\SDI_X3\\repo\\sagex3\\estimating\\est_runs_report.py
Options: --last 15 (runs shown), --by dave (only runs whose estimate, part or user contains it), --runs <folder>.
"""
import argparse
import json
import os
import sys
from pathlib import Path

RUNS = [os.environ.get("EST_RUNS", ""), r"C:\Users\administrator.SDI\SDI_X3_runs\estimating",
        r"C:\Windows\System32\config\systemprofile\SDI_X3_runs\estimating",
        str(Path.home() / "SDI_X3_runs" / "estimating")]


ENV_FILES = [r"C:\ClaudeVision\sdi-intelligence-backend\.env"]     # the portal's settings (the service's EST_RUNS)


def from_env_file(key):
    """2 Dec: EST_RUNS is in the portal's .env, not in a PowerShell window's environment - read it from there."""
    for f in ENV_FILES:
        try:
            for line in Path(f).read_text(encoding="utf-8-sig", errors="replace").splitlines():
                k, _, v = line.partition("=")
                if k.strip() == key and v.strip():
                    return v.strip().strip('"').strip("'")
        except OSError:
            continue
    return ""


def runs_folder(given):
    for p in ([given] if given else [from_env_file("EST_RUNS")] + RUNS):
        if p and Path(p).is_dir():
            return Path(p)
    sys.exit("No Estimate -> X3 run folder found (looked at EST_RUNS in C:\\ClaudeVision\\sdi-intelligence-backend\\.env "
             "and the usual places). Give it with --runs <folder>")


def load(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--last", type=int, default=15)
    ap.add_argument("--by", default="", help="only runs whose estimate, part or user contains this")
    ap.add_argument("--runs", default="")
    a = ap.parse_args(argv)
    root = runs_folder(a.runs)
    runs = sorted((d for d in root.iterdir() if (d / "run.json").exists()),
                  key=lambda d: (d / "run.json").stat().st_mtime, reverse=True)
    want = a.by.lower()
    shown = 0
    print(f"Estimate -> X3 runs in {root} ({len(runs)} in all), newest first\n")
    for d in runs:
        r = load(d / "run.json") or {}
        if want and want not in " ".join(str(r.get(k, "")) for k in ("estimate", "code", "by")).lower():
            continue
        shown += 1
        if shown > a.last:
            break
        env = (r.get("env") or {}).get("label") or (r.get("env") or {}).get("key", "")
        state = ("ERROR" if r.get("error") else "READY" if r.get("ready") else f"NOT READY ({r.get('stop')} STOP)")
        print("=" * 100)
        print(f"{d.name}  |  {r.get('started', '')[:16].replace('T', ' ')}  |  by {r.get('by') or '?'}  |  {env}")
        print(f"   Estimate {r.get('estimate')}  ->  part {r.get('code') or '?'} ({'new' if r.get('new') else 'in X3'})"
              f"  |  {state}  |  BOM {r.get('bom')} lines, route {r.get('ops')} operations")
        print(f"   Product list: {(r.get('products') or {}).get('as_at', '?')}"
              + (f"  |  live check: asked {len(r['live_check']['asked'])}, found {', '.join(r['live_check']['found']) or 'none'}"
                 + (f" ({r['live_check']['error']})" if r['live_check'].get('error') else "")
                 if r.get("live_check") else ""))
        if r.get("error"):
            print(f"   ERROR: {r['error']}")
        for lvl, cell, what, why in r.get("checks") or []:
            if lvl in ("STOP", "WARN"):
                print(f"   {lvl:5} {cell:12} {what}  -  {why}")
        for b in r.get("bom_read") or []:                  # each part code: as typed -> as loaded
            if b.get("raw") and b.get("raw") != b.get("code"):
                print(f"   code  {b.get('cell', ''):12} typed '{b['raw']}' -> loaded as '{b.get('code')}'")
        x = load(d / "x3_load.json")
        if x:
            print(f"   LOAD into X3 {x.get('when', '')[:16].replace('T', ' ')} by {x.get('by') or '?'}: "
                  f"{'OK' if x.get('ok') else 'NOT LOADED'}" + (f" - {x['error']}" if x.get("error") else ""))
            for s in ((x.get("plan") or {}).get("stops") or [])[:10]:
                print(f"     before sending: {s}")
            for res in x.get("results") or []:
                if res.get("why") is not None and "o_status" not in res:          # not sent: same / differs / skipped
                    print(f"     {res.get('what')}: {res.get('action')} - {res.get('why')}")
                    for df in (res.get("diff") or [])[:15]:
                        print(f"        {df}")
                    continue
                print(f"     {res.get('what')}: {res.get('action')} -> "
                      f"{'done' if res.get('ok') else 'NOT done'}{' (X3 warned)' if res.get('x3_warned') else ''}"
                      f"  O_STATUS {res.get('o_status')} {res.get('o_message') or ''}")
                for m in (res.get("messages") or [])[:15]:
                    t, msg = (m if isinstance(m, (list, tuple)) and len(m) == 2 else ("", m))
                    print(f"        X3 says{(' (' + str(t) + ')') if t else ''}: {str(msg)[:250]}")
                for left in (res.get("left") or [])[:15]:
                    print(f"        still differs: {left}")
                for s in (res.get("stops") or [])[:10]:
                    print(f"        stop: {s}")
    if not shown:
        print("No runs matched.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
