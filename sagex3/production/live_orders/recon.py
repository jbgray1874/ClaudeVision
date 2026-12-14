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

Input: RECON_HOME (default C:\\ProgramData\\SDI\\recon) - the environment's own folder (recon\\mig, recon\\uat), else
RECON_HOME itself: the load's extract_transactions.txt, the newest one found. Read-only: nothing changes Access or Sage X3.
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
        ex = [f for f in base.rglob("extract_transactions.txt")
              if own or not set(f.relative_to(base).parts[:-1]) & set(ENVS)]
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
        return dict(ready=False, why=(f"Access's side isn't on the server for this environment yet: put the load's "
                                      f"extract_transactions.txt in {RECON_HOME / env} (or {RECON_HOME})."),
                    folder=str(base))
    items, asat = access_items(ex)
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
    base_info = dict(kind="creditors", label=KINDS["creditors"]["label"], cols=COLS, asat=asat, env=env,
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
    cut = asat.replace("-", "")[:8]                   # the extract date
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
            notes.insert(0, f"Access {it['ccy']} {it['amt']:,.2f}, Sage X3 {h['ccy'] or it['ccy']} {h['amt']:,.2f}")
        elif h["date"] and it["date"] and h["date"] != it["date"]:
            if it["date"] > cut and h["date"] == cut:     # the load's rule F11: a later item moves to the extract date
                status = "Matched"
                notes.insert(0, f"dated {_uk(it['date'])} in Access, after the extract: loaded at the extract date "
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
        rows.append(["Not in Sage X3", "in Access, not found in Sage X3", it["account"], it["sage"], it["name"],
                     it["type"], it["doc"], it["src"], _d(it["date"]), _d(it["due"]), it["ccy"], it["amt"], None,
                     a_gbp, None, -a_gbp, ""])
    for j in only_s:
        h = held[j]
        g = h["gbp"] if h.get("gbp") is not None else (h["amt"] if h["ccy"] in ("GBP", "") else None)
        acc = acc_of_sage.get(h["acc"], h["acc"])
        per[acc]["sage"] += g or 0.0
        rows.append(["In Sage X3 only", "in Sage X3, not in Access's extract - keyed by hand, or left from an earlier "
                     "load" + ("" if g is not None else f" ({h['ccy']}: no GBP, not counted)"), acc, h["acc"],
                     name.get(acc, ""), h["type"], "", h["src"], _d(h["date"]), "", h["ccy"], None, h["amt"], None, g,
                     g, h["id"]])
    st = Counter(r[0] for r in rows)
    col = {c: k for k, c in enumerate(COLS)}
    tot_sage = r2(sum(r[col["Sage X3 GBP"]] or 0.0 for r in rows))
    walk = [("Access: open supplier items at the extract", len(items), tot_access, "total")]
    for s_, txt in (("Not in Sage X3", "In Access, not found in Sage X3"),
                    ("Amount differs", "In Sage X3 at a different amount"),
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
    return dict(ready=True, sage_read=True, rows=rows, walk=walk, counts=dict(st),
                totals=dict(access=tot_access, sage=tot_sage, diff=r2(tot_sage - tot_access)),
                suppliers=dict(cols=["Supplier", "Sage code", "Name", "Access GBP", "Sage X3 GBP", "Difference GBP",
                                     "Items to look at"], rows=sup), **base_info)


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
