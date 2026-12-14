"""Reconciliation Sage X3 (14 Dec 2026): Access Supply Chain against Sage X3, item by item, every difference named.

James (14 Dec): "a new reconciliation screen and start with Purchase Invoice reconciliations across Access Supply Chain
and Sagex3". The first ledger is the purchase ledger (creditors): every open supplier invoice, credit note and payment
in Access, walked through the load to what Sage X3 holds:

    Access (the load's extract)  ->  the file sent to Acuity (YA004BISY, and the fix-first file)  ->  Sage X3

The matching is finance_reconciliation.py's - the same walk as Finance's reconciliation workbook (SCRUM-393), so the
screen and the workbook always agree. Each Access item gets one status:

    Matched              in Sage X3 at the amount sent
    Sage X3 differs      in Sage X3, with a different amount, date or type (the note says which)
    Not in Sage X3       sent, but Sage X3 doesn't hold it (refused by the import, or under another account)
    Held (fix-first)     kept out of the load until its account is put right
    Not sent             in Access, not in any load file
    Sent amount differs  in the load file at a different amount from Access
and, from the other side, "In the load file only" and "In Sage X3 only" (left from an earlier load, or keyed by hand).

Inputs:
  Access side   RECON_HOME (default C:\\ProgramData\\SDI\\recon) - the environment's own folder first (recon\\mig,
                recon\\uat), else RECON_HOME itself:
                  extract_transactions.txt    the load's extract (its BISX and AGEDCR grids)
                  *YA004BISY*.xlsx            the supplier open-items file sent to Acuity, and *FIX_FIRST* if any
                (copy the run's extract and the set's file there after each regenerate)
  Sage X3 side  the screen's data folder: supplier_invoices (x3_api.py pull supplier_invoices; the Purchase Invoice
                Match screen reads it every day)

Read-only: it reads files and Sage X3's own data; nothing changes Access or Sage X3. Names and balances are Finance's.
"""
import csv
import datetime as dt
import io
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent.parent / "migration" / "scripts"
for p in (HERE, HERE.parent.parent / "integration" / "x3_api", SCRIPTS, SCRIPTS.parent / "rebuild"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

RECON_HOME = Path(os.getenv("RECON_HOME", r"C:\ProgramData\SDI\recon"))
GETS = ("info", "data", "csv")
ENVS = ("mig", "uat")
KINDS = {"creditors": dict(label="Purchase invoices (creditors)", stem="YA004BISY", node="supplier_invoices")}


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
    """-> (folder, extract file, main load file, fix-first file) for the Access side: the environment's own folder
    (RECON_HOME\\mig, RECON_HOME\\uat, and anything under it) first, else RECON_HOME itself - never the other
    environment's folder. The newest of each file wins, so a new run's copy replaces the last without deleting it."""
    stem = KINDS["creditors"]["stem"]
    for base, own in ((RECON_HOME / env, True), (RECON_HOME, False)):
        if not base.is_dir():
            continue
        files = [f for f in base.rglob("*") if f.is_file() and not f.name.startswith("~$")
                 and (own or not set(f.relative_to(base).parts[:-1]) & set(ENVS))]
        newest = lambda fs: max(fs, key=lambda f: f.stat().st_mtime) if fs else None
        ex = newest([f for f in files if f.name.lower() == "extract_transactions.txt"])
        if ex:
            books = [f for f in files if f.suffix.lower() == ".xlsx" and stem in f.name]
            return (base, ex, newest([f for f in books if "FIX_FIRST" not in f.name]),
                    newest([f for f in books if "FIX_FIRST" in f.name]))
    return RECON_HOME / env, None, None, None


def r2(x):
    return round((x or 0.0) + 0.0, 2)


def creditors(env):
    FR = _fr()
    env = _env(env)
    base, ex, main_p, fix_p = inputs(env)
    if not ex or not main_p:
        return dict(ready=False, why=(f"The Access side isn't on the server for this environment yet: put the load's "
                                      f"extract_transactions.txt and its YA004BISY workbook in {RECON_HOME / env}"
                                      f" (or {RECON_HOME})."), folder=str(base))
    items, asat = FR.read_extract(ex, "creditors")
    load = FR.read_load(main_p, "creditors", "load") + (FR.read_load(fix_p, "creditors", "fix-first") if fix_p else [])
    # 1. Access -> the load files (the same keys as the workbook's walk)
    pairs, only_x, only_l = FR.match(items, load, [
        lambda r: (r["sage"], r["doc"], r2(r["balance"])) if "balance" in r else (r["acc"], r["doc"], r["gbp"]),
        lambda r: (r["sage"], r["doc"]) if "balance" in r else (r["acc"], r["doc"])])
    load_of = {i: j for i, j, _ in pairs}
    main_idx = [j for j, l in enumerate(load) if l["where"] == "load"]
    main_rows = [load[j] for j in main_idx]
    # 2. the load file -> Sage X3
    folder = x3_folder(env, "supplier_invoices")
    held = FR.read_pull(folder, "creditors") if folder else None
    if held is not None and not held:
        held = None                                  # no migrated types in it: not a reading of the load
    lv_name = ("exact", "date differs", "type differs", "amount differs")
    sage_of_main, only_s, only_h = {}, [], []
    if held is not None:
        p2, only_s, only_h = FR.match(main_rows, held, [
            lambda r: (r["type"], r["acc"], r["amt"], r["date"]),
            lambda r: (r["type"], r["acc"], r["amt"]),
            lambda r: (r["acc"], r["amt"]),
            lambda r: (r["acc"], r["src"], r["date"]) if r["src"] else (id(r),)])
        sage_of_main = {main_idx[i]: (held[j], lv) for i, j, lv in p2}

    def gbp_of(s, h):                                 # Sage X3's GBP; a supplier invoice at the rate sent
        if h.get("gbp") is not None:
            return h["gbp"]
        return r2(s["gbp"] * h["amt"] / s["amt"]) if s["amt"] else s["gbp"]

    name = {i["account"]: i["name"] for i in items}
    acc_of_sage = {i["sage"]: i["account"] for i in items}
    rows, per = [], defaultdict(lambda: defaultdict(float))
    COLS = ["Status", "Note", "Supplier", "Sage code", "Name", "Type", "Access document", "Supplier's invoice",
            "Date", "Due", "Currency", "Access GBP", "Sent GBP", "Sage X3 amount", "Sage X3 GBP", "Difference GBP",
            "Sage X3 document"]

    def row(status, note, acc, sage, typ, doc, src, date, due, ccy, a_gbp, s_gbp, h_amt, h_gbp, h_id):
        # the difference is always Sage X3 less Access, as it lands in the creditors ledger
        if h_gbp is not None and a_gbp is not None:
            diff = r2(h_gbp - a_gbp)
        elif status in ("Not in Sage X3", "Not sent", "Held (fix-first)"):
            diff = r2(-(a_gbp if a_gbp is not None else s_gbp or 0.0))
        elif status == "In Sage X3 only":
            diff = h_gbp
        elif status == "In the load file only":
            diff = s_gbp
        else:
            diff = None
        rows.append([status, note, acc, sage, name.get(acc, ""), typ, doc, src, _d(date), _d(due), ccy,
                     a_gbp, s_gbp, h_amt, h_gbp, diff, h_id])

    for i, it in enumerate(items):
        acc, a_gbp = it["account"], r2(it["balance"])
        per[acc]["access"] += a_gbp
        j = load_of.get(i)
        if j is None:
            row("Not sent", "in Access, not in any load file", acc, it["sage"], it["type"], it["doc"], "", it["date"],
                "", it["ccy"], a_gbp, None, None, None, "")
            continue
        l = load[j]
        if l["where"] == "fix-first":
            per[acc]["fix"] += l["gbp"]
            row("Held (fix-first)", "kept out of the load until the account is put right", acc, it["sage"], l["type"],
                it["doc"], l["src"], l["date"], l["due"], l["ccy"], a_gbp, l["gbp"], None, None, "")
            continue
        per[acc]["sent"] += l["gbp"]
        sent_diff = abs(l["gbp"] - a_gbp) >= 0.005
        if held is None:
            row("Sent amount differs" if sent_diff else "Sent", "Sage X3 not read yet" if not sent_diff else
                f"Access {a_gbp:,.2f}, file {l['gbp']:,.2f}", acc, it["sage"], l["type"], it["doc"], l["src"], l["date"],
                l["due"], l["ccy"], a_gbp, l["gbp"], None, None, "")
            continue
        hit = sage_of_main.get(j)
        if not hit:
            row("Not in Sage X3", "sent, but Sage X3 doesn't hold it - refused by the import, or under another account",
                acc, it["sage"], l["type"], it["doc"], l["src"], l["date"], l["due"], l["ccy"], a_gbp, l["gbp"],
                None, None, "")
            continue
        h, lv = hit
        g = gbp_of(l, h)
        per[acc]["sage"] += g
        if sent_diff:
            status, note = "Sent amount differs", f"Access {a_gbp:,.2f}, file {l['gbp']:,.2f}"
        elif lv or abs(g - l["gbp"]) >= 0.005:
            status = "Sage X3 differs"
            note = lv_name[lv] + ("" if abs(g - l["gbp"]) < 0.005 and lv != 3 else
                                  f"; sent {l['ccy']} {l['amt']:,.2f}, Sage X3 {h['ccy']} {h['amt']:,.2f}")
        else:
            status, note = "Matched", ""
        row(status, note, acc, it["sage"], l["type"], it["doc"], l["src"] or h.get("src", ""), l["date"], l["due"],
            l["ccy"], a_gbp, l["gbp"], h["amt"], g, h["id"])
    for j in only_l:
        l = load[j]
        acc = acc_of_sage.get(l["acc"], l["acc"])
        per[acc]["sent" if l["where"] == "load" else "fix"] += l["gbp"]
        row("In the load file only", f"in the {l['where']} file, not in Access's extract", acc, l["acc"], l["type"],
            l["doc"], l["src"], l["date"], l["due"], l["ccy"], None, l["gbp"], None, None, "")
    for j in only_h:
        h = held[j]
        gbp = h["gbp"] if h.get("gbp") is not None else (h["amt"] if h["ccy"] in ("GBP", "") else None)
        acc = acc_of_sage.get(h["acc"], h["acc"])
        per[acc]["sage"] += gbp or 0.0
        row("In Sage X3 only", "not sent in this load - left from an earlier load, or keyed by hand"
            + ("" if gbp is not None else f" ({h['ccy']}, not counted in GBP)"), acc, h["acc"], h["type"], "",
            h.get("src", ""), h["date"], "", h["ccy"], None, None, h["amt"], gbp, h["id"])

    st = Counter(r[0] for r in rows)
    money = lambda status, col: r2(sum(r[COLS.index(col)] or 0.0 for r in rows if r[0] == status))
    tot_access = r2(sum(i["balance"] for i in items))
    tot_sent = r2(sum(l["gbp"] for l in main_rows))
    tot_fix = r2(sum(l["gbp"] for l in load if l["where"] == "fix-first"))
    tot_sage = None if held is None else r2(sum(r[COLS.index("Sage X3 GBP")] or 0.0 for r in rows))
    walk = [("Access: open supplier items at the extract", len(items), tot_access, "total")]
    for s, txt in (("Not sent", "Not sent: in Access, not in a load file"),
                   ("Held (fix-first)", "Held in the fix-first file until the account is put right")):
        if st[s]:
            col = "Access GBP" if s == "Not sent" else "Sent GBP"
            walk.append((txt, st[s], -money(s, col), "step"))
    if st["Sent amount differs"]:
        walk.append(("Sent at a different amount from Access", st["Sent amount differs"],
                     r2(sum((r[12] or 0) - (r[11] or 0) for r in rows if r[0] == "Sent amount differs")), "step"))
    if st["In the load file only"]:
        walk.append(("In the load file, not in Access's extract", st["In the load file only"],
                     money("In the load file only", "Sent GBP"), "step"))
    walk.append((f"Sent to Acuity: {main_p.name}", len(main_rows), tot_sent, "total"))
    if held is not None:
        if st["Not in Sage X3"]:
            walk.append(("Sent, not in Sage X3", st["Not in Sage X3"], -money("Not in Sage X3", "Sent GBP"), "step"))
        moved = [r for r in rows if r[0] == "Sage X3 differs" and r[14] is not None and r[12] is not None
                 and abs(r[14] - r[12]) >= 0.005]
        if moved:
            walk.append(("In Sage X3 at a different amount", len(moved), r2(sum(r[14] - r[12] for r in moved)), "step"))
        if st["In Sage X3 only"]:
            walk.append(("In Sage X3, not sent (an earlier load, or keyed by hand)", st["In Sage X3 only"],
                         money("In Sage X3 only", "Sage X3 GBP"), "step"))
        walk.append(("Sage X3: migrated supplier items", len(held), tot_sage, "total"))
    sup = []
    for acc, v in per.items():
        d = None if held is None else r2(v["sage"] - v["access"])
        sup.append([acc, next((i["sage"] for i in items if i["account"] == acc), acc), name.get(acc, ""),
                    r2(v["access"]), r2(v["sent"]), r2(v["fix"]), None if held is None else r2(v["sage"]), d,
                    sum(1 for r in rows if r[2] == acc and r[0] != "Matched")])
    sup.sort(key=lambda x: (-(abs(x[7]) if x[7] is not None else abs(x[3] - x[4])), x[0]))
    return dict(ready=True, kind="creditors", label=KINDS["creditors"]["label"], cols=COLS, rows=rows, walk=walk,
                suppliers=dict(cols=["Supplier", "Sage code", "Name", "Access GBP", "Sent GBP", "Fix-first GBP",
                                     "Sage X3 GBP", "Difference GBP", "Items to look at"], rows=sup),
                counts=dict(st), totals=dict(access=tot_access, sent=tot_sent, fix=tot_fix, sage=tot_sage,
                                             diff=None if tot_sage is None else r2(tot_sage - tot_access)),
                asat=asat, sage_day=folder.name if folder else "", sage_read=held is not None,
                files=dict(extract=str(ex), load=main_p.name, fix=fix_p.name if fix_p else ""), folder=str(base),
                env=env, made=dt.datetime.now().isoformat(timespec="seconds"))


def _d(s):
    s = str(s or "").replace("-", "")
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) >= 8 and s[:8].isdigit() else ""


_CACHE = {}


def get_data(env="uat", kind="creditors", **_):
    """The reconciliation, made again when an input file changes (else from memory)."""
    env = _env(env)
    base, ex, main_p, fix_p = inputs(env)
    folder = x3_folder(env, "supplier_invoices")
    stamp = tuple((str(p), p.stat().st_mtime) for p in (ex, main_p, fix_p,
                                                        folder / "supplier_invoices.json" if folder else None) if p)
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
    base, ex, main_p, fix_p = inputs(env)
    folder = x3_folder(env, "supplier_invoices")
    return dict(env=env, folder=str(base), extract=str(ex or ""), load=main_p.name if main_p else "",
                fix=fix_p.name if fix_p else "", sage_day=folder.name if folder else "", home=str(RECON_HOME))


def get_csv(env="uat", **_):
    d = get_data(env)
    if not d.get("ready"):
        raise ReadError(d.get("why", "not ready"))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(d["cols"])
    w.writerows(d["rows"])
    return ("csv", "\ufeff" + buf.getvalue(),
            f"Purchase_invoice_reconciliation_{'SDIMig' if d['env'] == 'mig' else 'WeAreSDI'}_{dt.date.today()}.csv")


if __name__ == "__main__":                               # python recon.py [mig|uat]: the walk, for a quick look
    d = get_data(sys.argv[1] if len(sys.argv) > 1 else "mig")
    if not d.get("ready"):
        print(d["why"])
        sys.exit(1)
    print(f"Access at {d['asat']}; Sage X3 read {d['sage_day'] or 'not yet'}")
    for text, n, gbp, k in d["walk"]:
        print(f"  {'=' if k == 'total' else ' '} {text:<70} {n:>6} {gbp if gbp is not None else '':>16}")
    print("  " + ", ".join(f"{k}: {v}" for k, v in sorted(d["counts"].items(), key=lambda kv: -kv[1])))
