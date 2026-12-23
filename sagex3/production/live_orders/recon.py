"""Reconciliation Sage X3 (14 Dec 2026): Access Supply Chain against Sage X3, item by item, every difference named.

James (14 Dec): "a new reconciliation screen and start with Purchase Invoice reconciliations across Access Supply Chain
and Sagex3" - and, the same morning: "We have 2 different data sets that we essentially have to compare and this should
be done in as optimal a way as possible. we don't need to involve acuity at all". So it compares two data sets and
nothing else: no load file, no mapping file, nothing for Acuity.

    Access   the extract's open supplier items (BISX: every open invoice, credit note and payment, with its Sage X3
             supplier code, document number, supplier's invoice number, dates, currency amount and GBP)
    Sage X3  its supplier invoices, as the portal already reads them every day (only the migrated types count)

Each Access item is paired with Sage X3's, most certain first: the same supplier and document number; else the same
supplier, supplier's invoice number and date; else the same supplier, amount and date; else the same supplier and
amount. Each gets one status:

    Matched          in Sage X3 at the same amount (the note says if the pairing wasn't on the document number, or
                     if Access dates it after the extract - the load moves it to the extract date, rule F11)
    Amount differs   in Sage X3 at a different amount (the note gives both)
    Date differs     the same amount, a different date - no money effect
    Not in Sage X3   in Access, not found in Sage X3
    In Sage X3 only  in Sage X3, not in Access's extract (keyed by hand, or left from an earlier load)

On demand (James, 14 Dec: "it needs to be a new report in SD Sage x3 intelligence that extracts a latest set of data from
both systems and reconciles on demand"): Reconcile now reads both systems at that moment, in the background -
  Access   the portal's own read-only connection to Access's database (SDI_DB_* in .env): the open supplier items
           (migration.vw_BISX_V2, the view the load is made from) and the suppliers' names, saved as a snapshot in
           RECON_HOME\\<env> (access_<date>_<time>.txt, the last 20 kept) so each result can be traced to what was read
  Sage X3  x3_api.py pull supplier_invoices for the environment - the same read-only pull every Sage X3 screen uses
then compares them. With Access read live, what's happened in Access since the load shows up as such: an item raised
after the load's date is "New in Access since the load", one Sage X3 holds that is no longer open in Access is "No
longer open in Access" (paid or allocated since), and a smaller open amount in Access says so in its note. An
extract_transactions.txt dropped in the same folder is read the same way (the newest file wins).
Read-only throughout: nothing changes Access or Sage X3.
"""
import csv
import datetime as dt
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent.parent / "migration" / "scripts"
for p in (HERE, HERE.parent.parent / "integration" / "x3_api", SCRIPTS, SCRIPTS.parent / "rebuild"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

RECON_HOME = Path(os.getenv("RECON_HOME", r"C:\ProgramData\SDI\recon"))
GETS = ("info", "data", "csv", "status", "guide")
GUIDE = HERE.parent.parent / "user_guides" / "Reconciliation_how_to.html"
POSTS = ("run",)
KEEP_SNAPSHOTS = 20
from x3_envs import NAMES as ENVS  # noqa: E402  (23 Dec: live too, once it's set up)
KINDS = {"creditors": dict(label="Purchase invoices (creditors)", node="supplier_invoices")}


class ReadError(Exception):
    pass


def _env(env):
    return env if env in ENVS else "uat"


def _fr():
    import finance_reconciliation as FR        # the walk Finance's workbook is made with
    return FR


def x3_folder(env, node):
    """The newest day folder holding this Sage X3 data set, or None."""
    over = os.getenv("RECON_X3_DIR")
    try:
        from prototype_orders import exports_root, newest
        f = newest(Path(over) if over else exports_root(env), node)
    except Exception:                          # noqa: BLE001 - no Sage X3 settings here: nothing read
        return None
    return f.parent if f else None


def inputs(env):
    """-> (folder, extract file): the environment's own folder (and anything under it) first, else RECON_HOME itself -
    never the other environment's folder. The newest extract wins, so a new run's copy replaces the last."""
    for base, own in ((RECON_HOME / env, True), (RECON_HOME, False)):
        if not base.is_dir():
            continue
        ex = [f for f in base.rglob("*.txt") if (f.name == "extract_transactions.txt" or f.name.startswith("access_"))
              and (own or not set(f.relative_to(base).parts[:-1]) & set(ENVS))]
        if ex:
            return base, max(ex, key=lambda f: f.stat().st_mtime)
    return RECON_HOME / env, None


def r2(x):
    return round((x or 0.0) + 0.0, 2)


def access_items(ex):
    """The extract's open supplier items, each with what Sage X3 should hold for it (BISX is already in Sage X3's terms:
    supplier code, document, currency amount, dates, the supplier's invoice number)."""
    FR = _fr()
    items, asat = FR.read_extract(ex, "creditors")
    grid = FR.read_grids(ex)[0].get("BISX", [])
    for it, r in zip(items, grid):                    # read_extract keeps the grid's order, one item per row
        sign = -1 if it["balance"] < 0 else 1
        it.update(amt=r2(sign * abs(FR.num(r[8]))), due=r[11].strip()[:8] if len(r) > 11 else "",
                  src=r[13].strip() if len(r) > 13 else "")
    return items, asat


def creditors(env):
    FR = _fr()
    env = _env(env)
    base, ex = inputs(env)
    if not ex:
        return dict(ready=False, why="Nothing read yet for this environment: press Reconcile now - it reads Access and "
                                     "Sage X3 as they are this minute, then compares them.", folder=str(base),
                    run=last_run(env))
    items, asat = access_items(ex)
    live = ex.name.startswith("access_")
    folder = x3_folder(env, "supplier_invoices")
    held = FR.read_pull(folder, "creditors") if folder else None
    if held is not None and not held:
        held = None                                  # no migrated types in it: nothing to compare with
    COLS = ["Status", "Note", "Supplier", "Sage code", "Name", "Type", "Access document", "Supplier's invoice",
            "Date", "Due", "Currency", "Access amount", "Sage X3 amount", "Access GBP", "Sage X3 GBP", "Difference GBP",
            "Sage X3 document"]
    name = {i["account"]: i["name"] for i in items}
    acc_of_sage = {i["sage"]: i["account"] for i in items}
    rows, per = [], defaultdict(lambda: defaultdict(float))
    base_info = dict(kind="creditors", label=KINDS["creditors"]["label"], cols=COLS, asat=asat, env=env, live=live,
                     access_from="Access, read live" if live else "the load's extract", run=last_run(env),
                     sage_day=folder.name if folder else "", files=dict(extract=str(ex)), folder=str(base),
                     made=dt.datetime.now().isoformat(timespec="seconds"))
    tot_access = r2(sum(i["balance"] for i in items))
    if held is None:                                  # Access only, until Sage X3 has been read
        for it in items:
            per[it["account"]]["access"] += it["balance"]
            rows.append(["Sage X3 not read", "", it["account"], it["sage"], it["name"], it["type"], it["doc"],
                         it["src"], _d(it["date"]), _d(it["due"]), it["ccy"], it["amt"], None, r2(it["balance"]), None,
                         None, ""])
        sup = [[a, next(i["sage"] for i in items if i["account"] == a), name.get(a, ""), r2(v["access"]), None, None, 0]
               for a, v in per.items()]
        sup.sort(key=lambda x: (-abs(x[3]), x[0]))
        return dict(ready=True, sage_read=False, rows=rows, counts={"Sage X3 not read": len(rows)},
                    walk=[("Access: open supplier items at the extract", len(items), tot_access, "total")],
                    totals=dict(access=tot_access, sage=None, diff=None),
                    suppliers=dict(cols=["Supplier", "Sage code", "Name", "Access GBP", "Sage X3 GBP", "Difference GBP",
                                         "Items to look at"], rows=sup), **base_info)
    # pair each Access item with Sage X3's, most certain first
    pairs, only_a, only_s = FR.match(items, held, [
        lambda r: (r["sage"], r["doc"]) if "balance" in r else (r["acc"], r["id"].upper()),
        lambda r: ((r["sage"], r["src"], r["date"]) if r["src"] else (id(r),)) if "balance" in r
        else ((r["acc"], r["src"], r["date"]) if r["src"] else (id(r),)),
        lambda r: (r["sage"], r["amt"], r["date"]) if "balance" in r else (r["acc"], r["amt"], r["date"]),
        lambda r: (r["sage"], r["amt"]) if "balance" in r else (r["acc"], r["amt"])])
    # the load's date in Sage X3 (the accounting date its migrated items carry): an Access item raised after it can't be
    # in Sage X3's migrated items yet - it's new since the load, not missing
    acd = Counter(h["acdate"].replace("-", "")[:8] for h in held if h.get("acdate"))
    load_day = acd.most_common(1)[0][0] if acd else ""
    cut = load_day or asat.replace("-", "")[:8]       # the load's date (else the extract's): rule F11 moves later items to it
    how = ("", "paired on the supplier's invoice number and date", "paired on supplier, amount and date",
           "paired on supplier and amount")
    for i, j, lv in pairs:
        it, h = items[i], held[j]
        a_gbp = r2(it["balance"])
        # Sage X3's GBP: its own where it has one; else at Access's rate for the item (same currency)
        g = h["gbp"] if h.get("gbp") is not None else (r2(a_gbp * h["amt"] / it["amt"]) if it["amt"] else a_gbp)
        same_amt = abs(h["amt"] - it["amt"]) < 0.005 and (h["ccy"] or it["ccy"]) == it["ccy"]
        notes = [how[lv]] if lv else []
        if lv and h["id"].upper() != it["doc"]:
            notes.append(f"Sage X3 document {h['id']}")
        if not same_amt:
            status = "Amount differs"
            less = abs(it["amt"]) < abs(h["amt"]) and (it["amt"] < 0) == (h["amt"] < 0)
            notes.insert(0, f"Access {it['ccy']} {it['amt']:,.2f}, Sage X3 {h['ccy'] or it['ccy']} {h['amt']:,.2f}"
                         + (" - less is open in Access now: part-paid or allocated since the load?" if less and live
                            else ""))
        elif h["date"] and it["date"] and h["date"] != it["date"]:
            if it["date"] > cut and h["date"] == cut:     # the load's rule F11: a later item moves to the load's date
                status = "Matched"
                notes.insert(0, f"dated {_uk(it['date'])} in Access, after the load: loaded at the load's date "
                                f"{_uk(cut)}, amount unchanged (rule F11)")
            else:
                status = "Date differs"
                notes.insert(0, f"Access {_uk(it['date'])}, Sage X3 {_uk(h['date'])}")
        else:
            status = "Matched"
        per[it["account"]]["access"] += a_gbp
        per[it["account"]]["sage"] += g
        rows.append([status, "; ".join(notes), it["account"], it["sage"], it["name"], it["type"], it["doc"],
                     it["src"] or h["src"], _d(it["date"]), _d(it["due"]), it["ccy"], it["amt"], h["amt"], a_gbp, g,
                     r2(g - a_gbp), h["id"]])
    for i in only_a:
        it = items[i]
        a_gbp = r2(it["balance"])
        per[it["account"]]["access"] += a_gbp
        new = bool(load_day and it["date"] > load_day)
        rows.append(["New in Access since the load" if new else "Not in Sage X3",
                     f"raised in Access after the load ({_uk(load_day)})" if new else "in Access, not found in Sage X3",
                     it["account"], it["sage"], it["name"], it["type"], it["doc"], it["src"], _d(it["date"]),
                     _d(it["due"]), it["ccy"], it["amt"], None, a_gbp, None, -a_gbp, ""])
    for j in only_s:
        h = held[j]
        g = h["gbp"] if h.get("gbp") is not None else (h["amt"] if h["ccy"] in ("GBP", "") else None)
        acc = acc_of_sage.get(h["acc"], h["acc"])
        per[acc]["sage"] += g or 0.0
        gone = live and acc in name                  # a supplier Access knows: its item is no longer open there
        rows.append(["No longer open in Access" if gone else "In Sage X3 only",
                     ("in Sage X3, no longer open in Access - paid or allocated in Access since the load, or keyed by "
                      "hand in Sage X3" if gone else "in Sage X3, not in Access's extract - keyed by hand, or left from "
                      "an earlier load") + ("" if g is not None else f" ({h['ccy']}: no GBP, not counted)"), acc,
                     h["acc"], name.get(acc, ""), h["type"], "", h["src"], _d(h["date"]), "", h["ccy"], None, h["amt"],
                     None, g, g, h["id"]])
    st = Counter(r[0] for r in rows)
    col = {c: k for k, c in enumerate(COLS)}
    tot_sage = r2(sum(r[col["Sage X3 GBP"]] or 0.0 for r in rows))
    walk = [("Access: open supplier items " + ("now" if live else "at the extract"), len(items), tot_access, "total")]
    for s_, txt in (("New in Access since the load", "Raised in Access since the load"),
                    ("Not in Sage X3", "In Access, not found in Sage X3"),
                    ("Amount differs", "In Sage X3 at a different amount"),
                    ("No longer open in Access", "In Sage X3, no longer open in Access (paid or allocated since)"),
                    ("In Sage X3 only", "In Sage X3, not in Access (keyed by hand, or an earlier load)")):
        if st[s_]:
            walk.append((txt, st[s_], r2(sum(r[col["Difference GBP"]] or 0.0 for r in rows if r[0] == s_)), "step"))
    walk.append(("Sage X3: migrated supplier items", len(held), tot_sage, "total"))
    sup = []
    for acc, v in per.items():
        sage = next((i["sage"] for i in items if i["account"] == acc), acc)
        sup.append([acc, sage, name.get(acc, ""), r2(v["access"]), r2(v["sage"]), r2(v["sage"] - v["access"]),
                    sum(1 for r in rows if r[2] == acc and r[0] != "Matched")])
    sup.sort(key=lambda x: (-abs(x[5]), -x[6], x[0]))
    return dict(ready=True, sage_read=True, rows=rows, walk=walk, counts=dict(st), load_day=_d(load_day),
                totals=dict(access=tot_access, sage=tot_sage, diff=r2(tot_sage - tot_access)),
                suppliers=dict(cols=["Supplier", "Sage code", "Name", "Access GBP", "Sage X3 GBP", "Difference GBP",
                                     "Items to look at"], rows=sup), **base_info)


# ------------------------------------------------------------------------------------------------ on demand
# The Access read: the same view the load is made from, and the suppliers' names, as the extract reads them - written
# in the extract's own layout, so one reader serves both. Read-only (ApplicationIntent=ReadOnly, readonly=True,
# READ UNCOMMITTED, as the extract).
ACCESS_SQL = {
    "AGEDCR": """SELECT LTRIM(RTRIM(ISNULL(t.PT_COPYSUPP, ''))) AS access_account, ISNULL(xs.SAGE_CODE, '') AS sage_code,
       ISNULL(n.name, '') AS name
FROM dbo.PL_TRANSACTIONS t
LEFT JOIN migration.XREF_SAGE_BPS xs ON xs.ACCESS_CODE = LTRIM(RTRIM(t.PT_COPYSUPP)) COLLATE DATABASE_DEFAULT
OUTER APPLY (SELECT TOP 1 LTRIM(RTRIM(a.SUNAME)) AS name FROM dbo.PL_ACCOUNTS a
             WHERE LTRIM(RTRIM(a.SUCODE)) COLLATE DATABASE_DEFAULT = LTRIM(RTRIM(t.PT_COPYSUPP)) COLLATE DATABASE_DEFAULT) n
WHERE t.PT_UNALLOCATED <> 0
GROUP BY LTRIM(RTRIM(ISNULL(t.PT_COPYSUPP, ''))), ISNULL(xs.SAGE_CODE, ''), ISNULL(n.name, '')""",
    "BISX": "SELECT * FROM migration.vw_BISX_V2",
}
_RUN = {}                                   # env -> the Reconcile now in progress
_lock = threading.Lock()


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, (dt.datetime, dt.date)):
        return v.strftime("%Y%m%d")
    return str(v).replace("\t", " ").replace("\r", " ").replace("\n", " ").strip()


def _connect():
    """The portal's own Access connection (SDI_DB_* in .env), read-only."""
    try:
        import config                                     # the portal's settings (this runs inside the portal)
        if not getattr(config, "DB_CONFIGURED", False):
            raise ReadError("The portal has no Access database connection set (SDI_DB_SERVER / SDI_DB_NAME in .env).")
        conn = config.db_connection_string()
    except ImportError:
        conn = os.getenv("RECON_ACCESS_CONN", "")
        if not conn:
            raise ReadError("No Access connection: run inside the portal, or set RECON_ACCESS_CONN.")
    import pyodbc
    if "applicationintent" not in conn.lower():
        conn = conn.rstrip(";") + ";ApplicationIntent=ReadOnly;"
    cn = pyodbc.connect(conn, readonly=True, timeout=20, autocommit=True)
    cn.timeout = 300
    return cn


def read_access_live(env):
    """Read Access now -> the snapshot file (extract layout), and how many supplier items."""
    folder = RECON_HOME / _env(env)
    folder.mkdir(parents=True, exist_ok=True)
    cn = _connect()
    try:
        cur = cn.cursor()
        cur.execute("SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED")
        cur.execute("SELECT CONVERT(varchar(19), GETDATE(), 120)")
        asat = cur.fetchone()[0]
        blocks = [f"CHECK\tas at\t{asat}"]
        n = 0
        for grid, sql in ACCESS_SQL.items():
            cur.execute(sql)
            rows = cur.fetchall()
            if grid == "BISX":
                n = len(rows)
            blocks.append("\n".join(grid + "\t" + "\t".join(_cell(v) for v in r) for r in rows) or "")
    finally:
        cn.close()
    out = folder / f"access_{dt.datetime.now():%Y%m%d_%H%M%S}.txt"
    tmp = out.with_suffix(".part")
    tmp.write_text("\n\n".join(b for b in blocks if b) + "\n", encoding="utf-8")
    tmp.replace(out)
    for old in sorted(folder.glob("access_*.txt"))[:-KEEP_SNAPSHOTS]:   # the last 20 kept
        old.unlink(missing_ok=True)
    return out, n, asat


def pull_sage(env):
    """Sage X3's supplier invoices, read now (x3_api.py pull - read-only) -> (ok, line)."""
    api = Path(os.getenv("RECON_X3_API", str(HERE.parent.parent / "integration" / "x3_api" / "x3_api.py")))
    r = subprocess.run([sys.executable, str(api), "pull", "supplier_invoices", "--env", _env(env)], capture_output=True,
                       text=True, timeout=1200, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    got = [ln.strip() for ln in (r.stdout or "").splitlines() if ln.startswith("supplier_invoices:")]
    ok = r.returncode == 0 and bool(got) and not any("FAILED" in x for x in got)
    if ok:
        m = re.search(r"(\d[\d,]*) rows", got[-1])
        return True, f"{int(m[1].replace(',', '')):,} supplier invoices read" if m else got[-1]
    return False, (got[-1] if got else ((r.stderr or r.stdout or "").strip().splitlines() or ["no output"])[-1][:300])


def _state_file(env):
    return RECON_HOME / _env(env) / "last_run.json"


def last_run(env):
    cur = _RUN.get(_env(env))
    if cur and cur.get("running"):
        return cur
    try:
        return json.loads(_state_file(env).read_text(encoding="utf-8"))
    except Exception:                                     # noqa: BLE001 - never run yet
        return {}


def run(env):
    """Reconcile now: read Access, read Sage X3, compare - in the background. -> the state."""
    env = _env(env)
    with _lock:
        if _RUN.get(env, {}).get("running"):
            return _RUN[env]
        st = dict(running=True, step="Reading Access…", started=dt.datetime.now().isoformat(timespec="seconds"),
                  t0=time.time())
        _RUN[env] = st

    def go():
        res = dict(st, running=False)
        try:
            snap, n, asat = read_access_live(env)
            res.update(access=f"{n:,} open supplier items at {asat}", access_file=snap.name)
            _RUN[env] = dict(res, running=True, step="Reading Sage X3…")
            if os.getenv("RECON_NO_PULL"):
                ok, line = True, "not read again (RECON_NO_PULL)"
            else:
                ok, line = pull_sage(env)
            res.update(sage=line, sage_ok=ok)
            _RUN[env] = dict(res, running=True, step="Comparing…")
            d = get_data(env)
            res.update(ok=True, summary=(f"{d.get('counts', {}).get('Matched', 0):,} matched, "
                                         f"{sum(v for k, v in d.get('counts', {}).items() if k != 'Matched'):,} to look at")
                       if d.get("ready") else d.get("why", ""))
            if not ok:
                res["warning"] = f"Sage X3 couldn't be read just now ({line}) - compared with its last read."
        except Exception as e:                            # noqa: BLE001 - the screen says what went wrong
            res.update(ok=False, error=f"{type(e).__name__}: {str(e)[:400]}")
        res.update(step="Done" if res.get("ok") else "Stopped", finished=dt.datetime.now().isoformat(timespec="seconds"),
                   seconds=round(time.time() - st["t0"]))
        res.pop("t0", None)
        try:
            _state_file(env).parent.mkdir(parents=True, exist_ok=True)
            _state_file(env).write_text(json.dumps(res, indent=1), encoding="utf-8")
        except OSError:
            pass
        _RUN[env] = res

    threading.Thread(target=go, name=f"recon-run-{env}", daemon=True).start()
    return {k: v for k, v in st.items() if k != "t0"}


def post_run(body=b"", env="uat", **_):
    return run(env)


def get_guide(**_):
    """The screen's user guide (HTML, no data in it): the page shows it beside the screen."""
    try:
        return dict(html=GUIDE.read_text(encoding="utf-8"))
    except OSError:
        raise ReadError("The user guide isn't on the server yet - pull and robocopy.")


def get_status(env="uat", **_):
    return {k: v for k, v in last_run(env).items() if k != "t0"}


def _uk(s):
    x = _d(s)
    return f"{x[8:10]}/{x[5:7]}/{x[:4]}" if x else ""


def _d(s):
    s = str(s or "").replace("-", "")
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) >= 8 and s[:8].isdigit() else ""


_CACHE = {}


def get_data(env="uat", kind="creditors", **_):
    """The reconciliation, made again when an input file changes (else from memory)."""
    env = _env(env)
    base, ex = inputs(env)
    folder = x3_folder(env, "supplier_invoices")
    stamp = tuple((str(p), p.stat().st_mtime) for p in (ex, folder / "supplier_invoices.json" if folder else None) if p)
    hit = _CACHE.get(env)
    if hit and hit[0] == stamp:
        return hit[1]
    try:
        out = creditors(env)
    except Exception as e:                               # noqa: BLE001 - the screen says what went wrong
        raise ReadError(f"The reconciliation couldn't be made: {type(e).__name__}: {e}")
    _CACHE[env] = (stamp, out)
    return out


def get_info(env="uat", **_):
    env = _env(env)
    base, ex = inputs(env)
    folder = x3_folder(env, "supplier_invoices")
    return dict(env=env, folder=str(base), extract=str(ex or ""), sage_day=folder.name if folder else "",
                home=str(RECON_HOME))


def get_csv(env="uat", **_):
    d = get_data(env)
    if not d.get("ready"):
        raise ReadError(d.get("why", "not ready"))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(d["cols"])
    w.writerows(d["rows"])
    return ("csv", "\ufeff" + buf.getvalue(),
            f"Purchase_invoice_reconciliation_{dict(mig='SDIMig', uat='WeAreSDI').get(d['env'], 'Live')}_{dt.date.today()}.csv")


if __name__ == "__main__":                               # python recon.py [mig|uat]: the walk, for a quick look
    d = get_data(sys.argv[1] if len(sys.argv) > 1 else "mig")
    if not d.get("ready"):
        print(d["why"])
        sys.exit(1)
    print(f"Access at {d['asat']}; Sage X3 read {d['sage_day'] or 'not yet'}")
    for text, n, gbp, k in d["walk"]:
        print(f"  {'=' if k == 'total' else ' '} {text:<70} {n:>6} {gbp if gbp is not None else '':>16}")
    print("  " + ", ".join(f"{k}: {v}" for k, v in sorted(d["counts"].items(), key=lambda kv: -kv[1])))
