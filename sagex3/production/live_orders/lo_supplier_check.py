"""Where Live Orders' PO Suggestions gets the last supplier's NAME, and where it's lost - one environment at a time.
Read-only: it only reads the exports and the Live Orders file the portal shows.

16 Dec (James: "Supplier is still a code.."). Run on the server with the portal's Python:
    & "C:\\ClaudeVision\\sdi-intelligence-backend\\.venv\\Scripts\\python.exe" C:\\SDI_X3\\repo\\sagex3\\production\\live_orders\\lo_supplier_check.py
"""
import datetime as dt
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = Path(os.getenv("SDI_BACKEND_DIR", r"C:\ClaudeVision\sdi-intelligence-backend"))
for p in (BACKEND, HERE, HERE.parent.parent / "integration" / "x3_api"):
    if p.is_dir() and str(p) not in sys.path:
        sys.path.insert(0, str(p))
try:
    import config  # noqa: F401  (the portal's .env: X3_EXPORT_DIR, LIVE_ORDERS_RUNS, LIVE_ORDERS_SHARE)
except ImportError:
    print(f"(the portal's settings weren't found at {BACKEND} - set SDI_BACKEND_DIR)")
from x3_api import exports_root  # noqa: E402
from x3_envs import NAMES  # noqa: E402


def rows(f):
    d = json.loads(Path(f).read_text(encoding="utf-8-sig"))
    return d if isinstance(d, list) else d.get("rows", [])


def when(f):
    return dt.datetime.fromtimestamp(Path(f).stat().st_mtime).strftime("%d/%m %H:%M")


def newest(root, name):
    fs = sorted(Path(root).glob(f"*/{name}.json"), key=lambda f: f.parent.name)
    return fs[-1] if fs else None


for env in NAMES:
    root = exports_root(env)
    print(f"\n== {env.upper()} - exports folder {root}")
    names = {}
    f = newest(root, "suppliers")
    if f:
        rs = rows(f)
        names = {str(r.get("_id") or r.get("code") or "").strip(): str(r.get("companyName1") or r.get("shortCompanyName")
                                                                         or "").strip() for r in rs}
        print(f"  1. Supplier list: {f.parent.name}\\suppliers.json, saved {when(f)}: {len(rs)} suppliers, "
              f"{sum(1 for v in names.values() if v)} with a name. Fields: {', '.join(sorted(rs[0])[:8]) if rs else '-'}")
    else:
        print("  1. Supplier list: NONE in any day folder - Live Orders can only show codes until Regenerate fetches it")
    f = newest(root, "po_lines")
    if f:
        rs = rows(f)
        codes = {str(r.get("orderFromSupplier._id") or r.get("orderFromSupplier.code") or r.get("BPSNUM") or "").strip()
                 for r in rs} - {""}
        miss = sorted(c for c in codes if not names.get(c))
        print(f"  2. PO lines: {f.parent.name}\\po_lines.json, saved {when(f)}: {len(rs)} lines from {len(codes)} suppliers; "
              f"{len(codes) - len(miss)} of them found in the supplier list"
              + (f"; NOT found: {', '.join(repr(c) for c in miss[:6])}" if miss else ""))
    else:
        print("  2. PO lines: none - PO Suggestions has no last supplier at all")
    try:
        import live_orders_routes as R
        lf = R._latest(env)
    except Exception as e:  # noqa: BLE001
        lf = None
        print(f"  3. Couldn't ask the portal which Live Orders file it shows: {e}")
    if lf:
        d = json.loads(Path(lf).read_text(encoding="utf-8"))
        pos = d.get("pos") or []
        new = bool(pos) and all("des2" in x for x in pos)
        print(f"  3. Live Orders shows {Path(lf).name} (as at {(d.get('meta') or {}).get('as_at')}): {len(pos)} PO Suggestions, "
              f"{sum(1 for x in pos if x.get('supplier'))} with a last supplier, {sum(1 for x in pos if x.get('supplier_name'))} "
              f"of them with the name")
        coded = [x["supplier"] for x in pos if x.get("supplier") and not x.get("supplier_name")]
        if not new:
            print("     -> built BEFORE this morning's change: press Regenerate on Live Orders for this environment")
        elif coded:
            print(f"     -> still codes: {', '.join(sorted(set(coded))[:6])}"
                  + (" - these ARE in the supplier list, so the build isn't finding the list" if any(names.get(c) for c in coded)
                     else " - these aren't in the supplier list"))
        else:
            print("     -> every last supplier has its name")
    try:                                             # the last Regenerate for this environment: did it finish?
        runs = R._runs(env)
        st = json.loads((runs / "status.json").read_text(encoding="utf-8")) if (runs / "status.json").exists() else {}
        print(f"  4. Last Regenerate: started {st.get('started')}, finished {st.get('finished')}, ok {st.get('ok')}"
              + (f", ERROR: {str(st.get('error'))[:300]}" if st.get("error") else "")
              + (f", published {st.get('published')}" if st.get("published") else "")
              + (f", pull said: {'; '.join(st.get('pull_failed') or [])[:300]}" if st.get("pull_failed") else ""))
        log = runs / "regenerate.log"
        if log.exists():
            tail = [x for x in log.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()][-6:]
            print("     log, last lines:\n       " + "\n       ".join(x[:200] for x in tail))
    except Exception as e:  # noqa: BLE001
        print(f"  4. Couldn't read the last Regenerate's status: {e}")
