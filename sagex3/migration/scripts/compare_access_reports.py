"""Finance's Access aged report against ours, item by item - every difference named (3 Dec).

    python compare_access_reports.py --ours <our output (.txt)> --access <Finance's Access report (.xlsx)>
                                     [--kind debtors|creditors] [--out <folder>]

James (3 Dec): "we will have to account for any timing differences / client differences or other population
differences". Finance's report (Access's "Aged Debtors / Creditors by Days with Transactions", saved to Excel)
and ours (access_aged_debtors.sql / access_aged_creditors.sql, or the AGEDDR / AGEDCR grid of the extract) are
matched item by item, and every difference is put in one of these groups:

  Timing - new since the earlier report      on the later report only (posted between the two runs)
  Timing - cleared since the earlier report  on the earlier report only (paid / allocated / matched between)
  Timing - amount changed                    the same item, a different open amount (part paid or allocated)
  Client - item on a different account       the same item (type, reference, date, amount) under another account
  Population - account on one report only    a whole account missing from the other report (a filter in Access's
                                             report - on stop, credit limit, currency - or an account with nothing
                                             open on one side)

Items are matched on account + type + reference + date; repeated references (BACS, DD ...) are paired by amount.
Writes Compare_<kind>_<ours as at>.xlsx: Read me, Walk (Finance's total -> each group -> our total, which must
tie to the penny), By account, Differences (every item that differs, with its group).
"""
import argparse
import sys
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rebuild"))
from common import read_grids  # noqa: E402

MONEY = '#,##0.00;[Red]-#,##0.00'
HEAD = PatternFill("solid", fgColor="1F2937")
TOTAL = PatternFill("solid", fgColor="FFF2CC")


def _num(x):
    try:
        return round(float(x), 2) if x not in ("", None, "NULL") else 0.0
    except (TypeError, ValueError):
        return 0.0


def _ref(x):
    return str(x or "").strip().upper()


def read_ours(path, kind):
    g, _ = read_grids(path)
    grid = "AGEDDR" if kind == "debtors" else "AGEDCR"
    if grid not in g:
        raise SystemExit(f"{Path(path).name}: no {grid} grid")
    asat = next((r[1].strip()[:19] for r in g.get("CHECK", []) if r and r[0].strip() == "as at"), "")
    items = []
    for r in g[grid]:
        r = r + [""] * (11 - len(r))
        typ = r[3].strip().upper()
        credit = {"PAY", "CRN", "ACR"} if kind == "debtors" else {"PAY", "CRN", "ADR"}
        amt = _num(r[10])                     # Access holds credit-type items positive; its report shows them negative
        items.append({"account": r[0].strip().upper(), "name": r[2].strip(), "type": typ,
                      "ref": _ref(r[4]), "date": r[6].strip()[:8], "balance": -amt if typ in credit else amt})
    return items, asat


def read_access(path):
    """Access's 'Aged ... by Days with Transactions' saved to Excel: a name row, the account's items (a date in
    column A), then '<account> | Credit Limit | ...'. The as-at date and filters are in the last rows."""
    ws = load_workbook(path, read_only=True, data_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    items, block, name, filters = [], [], "", []
    for r in rows[1:]:
        if not r or r[0] is None:
            continue
        c0 = r[0]
        if isinstance(c0, (datetime, date)):
            block.append(r)
        elif len(r) > 1 and r[1] == "Credit Limit":
            for b in block:
                d = b[0].strftime("%Y%m%d")
                items.append({"account": str(c0).strip().upper(), "name": name, "type": str(b[2] or "").strip().upper(),
                              "ref": _ref(b[3]), "date": d, "balance": _num(b[6])})
            block = []
        elif isinstance(c0, str) and all(c in (None, "") for c in r[1:]):
            name = c0.strip()
        elif isinstance(c0, str) and len(r) > 1 and r[1] not in (None, "") and all(c in (None, "") for c in r[2:]):
            filters.append(f"{c0.strip()}: {r[1]}")
    return items, filters


def compare(fin, ours, ours_later=True):
    """-> list of (group, side, item, other_balance) and the matched count."""
    diffs, matched = [], 0
    key = lambda i: (i["account"], i["type"], i["ref"], i["date"])
    pool = defaultdict(list)
    for i in ours:
        pool[key(i)].append(i)
    left_fin = []
    for f in fin:                                   # 1. same item, same amount
        cand = pool.get(key(f), [])
        hit = next((o for o in cand if abs(o["balance"] - f["balance"]) < 0.005), None)
        if hit:
            cand.remove(hit)
            matched += 1
        else:
            left_fin.append(f)
    left_fin2 = []
    for f in left_fin:                              # 2. same item, amount changed
        cand = pool.get(key(f), [])
        if cand:
            o = cand.pop(0)
            diffs.append(("Timing - amount changed", "both", o, f["balance"]))
        else:
            left_fin2.append(f)
    left_ours = [o for v in pool.values() for o in v]
    acc_fin = {i["account"] for i in fin}
    acc_ours = {i["account"] for i in ours}
    loose = defaultdict(list)                       # 3. the same item on another account
    for o in left_ours:
        loose[(o["type"], o["ref"], o["date"], o["balance"])].append(o)
    rest_fin = []
    for f in left_fin2:
        cand = loose.get((f["type"], f["ref"], f["date"], f["balance"]), [])
        if cand:
            o = cand.pop(0)
            diffs.append(("Client - item on a different account", "both", o, f["balance"]))
            o["_from"] = f["account"]
        else:
            rest_fin.append(f)
    rest_ours = [o for v in loose.values() for o in v]
    later, earlier = ("ours", "Finance") if ours_later else ("Finance", "ours")
    for f in rest_fin:                              # 4. one side only
        if f["account"] not in acc_ours:
            diffs.append(("Population - account on Finance's report only", "Finance", f, None))
        else:
            diffs.append(("Timing - cleared since the earlier report" if later == "ours" else
                          "Timing - new since the earlier report", "Finance", f, None))
    for o in rest_ours:
        if o["account"] not in acc_fin:
            diffs.append(("Population - account on our report only", "ours", o, None))
        else:
            diffs.append(("Timing - new since the earlier report" if later == "ours" else
                          "Timing - cleared since the earlier report", "ours", o, None))
    return diffs, matched


def effect(d):
    """What the difference adds to Finance's total to reach ours."""
    group, side, item, other = d
    if side == "both":
        return item["balance"] - other
    return item["balance"] if side == "ours" else -item["balance"]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ours", required=True, help="our output: access_aged_debtors / _creditors, or the extract")
    ap.add_argument("--access", required=True, help="Finance's Access report saved to Excel (.xlsx)")
    ap.add_argument("--kind", choices=("debtors", "creditors"), default="",
                    help="default: from the file names")
    ap.add_argument("--finance-time", default="", help="when Finance ran their report, e.g. '2026-12-03 15:10' "
                                                      "(says which report is the later one; default: ours is later)")
    ap.add_argument("--out", help="default: beside our output")
    a = ap.parse_args()
    kind = a.kind or ("creditors" if "cred" in (a.ours + a.access).lower() else "debtors")
    ours, asat = read_ours(a.ours, kind)
    fin, filters = read_access(a.access)
    ours_later = True
    if a.finance_time:
        ours_later = asat >= a.finance_time.replace("T", " ")
    diffs, matched = compare(fin, ours, ours_later)
    t_fin, t_ours = round(sum(i["balance"] for i in fin), 2), round(sum(i["balance"] for i in ours), 2)
    groups = defaultdict(lambda: [0, 0.0])
    for d in diffs:
        groups[d[0]][0] += 1
        groups[d[0]][1] += effect(d)
    check = round(t_fin + sum(v[1] for v in groups.values()) - t_ours, 2)

    wb = Workbook()
    rm = wb.active
    rm.title = "Read me"
    for line in (f"Access aged {kind}: Finance's report against ours (ours as at {asat})", "",
                 f"Finance's report: {len(fin)} items, {t_fin:,.2f}. Ours: {len(ours)} items, {t_ours:,.2f}. "
                 f"Matched exactly: {matched} items.",
                 "Every difference is in one group. The Walk tab goes from Finance's total to ours; the check line "
                 "must be 0.00.",
                 "Timing: posted, paid or allocated in Access between the two runs. Client: the same item on a "
                 "different account. Population: a whole account on one report only (a filter on Access's report - on "
                 "stop, credit limit - or nothing open on one side).",
                 "Finance's report filters: " + ("; ".join(filters) if filters else "(none found)")):
        rm.append([line])
    rm.column_dimensions["A"].width = 140

    def head(ws, cols, widths):
        ws.append(cols)
        for k, w in enumerate(widths, 1):
            c = ws.cell(row=1, column=k)
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEAD, Alignment(wrap_text=True)
            ws.column_dimensions[get_column_letter(k)].width = w
        ws.freeze_panes = "A2"

    wk = wb.create_sheet("Walk")
    head(wk, ["", "Items", "Amount"], [60, 10, 18])
    wk.append(["Finance's Access report", len(fin), t_fin])
    for gname in sorted(groups):
        n, v = groups[gname]
        wk.append([gname, n, round(v, 2)])
    wk.append(["Our report", len(ours), t_ours])
    wk.append(["Check (must be 0.00)", "", check])
    for r in range(2, wk.max_row + 1):
        wk.cell(row=r, column=3).number_format = MONEY
    for r in (2, wk.max_row - 1, wk.max_row):
        for c in range(1, 4):
            wk.cell(row=r, column=c).fill, wk.cell(row=r, column=c).font = TOTAL, Font(bold=True)

    by = defaultdict(lambda: [0.0, 0.0, "", 0])
    for i in fin:
        by[i["account"]][0] += i["balance"]
        by[i["account"]][2] = by[i["account"]][2] or i["name"]
    for i in ours:
        by[i["account"]][1] += i["balance"]
        by[i["account"]][2] = by[i["account"]][2] or i["name"]
    for d in diffs:
        by[d[2]["account"]][3] += 1
    ba = wb.create_sheet("By account")
    head(ba, ["Account", "Name", "Finance's report", "Ours", "Difference", "Items differing"], [14, 40, 16, 16, 16, 10])
    for acc, (f, o, n, k) in sorted(by.items(), key=lambda kv: -abs(kv[1][1] - kv[1][0])):
        ba.append([acc, n, round(f, 2), round(o, 2), round(o - f, 2), k])
        for c in (3, 4, 5):
            ba.cell(row=ba.max_row, column=c).number_format = MONEY
    ba.auto_filter.ref = f"A1:F{ba.max_row}"

    df = wb.create_sheet("Differences")
    head(df, ["Group", "On", "Account", "Name", "Type", "Reference", "Date", "Ours", "Finance's report", "Effect",
              "Was on account"], [44, 9, 12, 30, 6, 16, 11, 14, 14, 14, 12])
    for d in sorted(diffs, key=lambda d: (d[0], d[2]["account"], d[2]["date"])):
        group, side, it, other = d
        o_bal = it["balance"] if side in ("ours", "both") else None
        f_bal = other if side == "both" else (it["balance"] if side == "Finance" else None)
        dt = it["date"]
        df.append([group, side, it["account"], it["name"], it["type"], it["ref"],
                   datetime.strptime(dt, "%Y%m%d").date() if len(dt) == 8 and dt.isdigit() else dt,
                   o_bal, f_bal, round(effect(d), 2), it.get("_from", "")])
        df.cell(row=df.max_row, column=7).number_format = "dd/mm/yyyy"
        for c in (8, 9, 10):
            df.cell(row=df.max_row, column=c).number_format = MONEY
    df.auto_filter.ref = f"A1:K{max(df.max_row, 2)}"

    out = Path(a.out) if a.out else Path(a.ours).parent
    out.mkdir(parents=True, exist_ok=True)
    stamp = asat[:10] if asat else datetime.now().strftime("%Y-%m-%d")
    path = out / f"Compare_{kind}_{stamp}.xlsx"
    wb.save(path)
    print(f"{path.name}: Finance {len(fin)} items {t_fin:,.2f}; ours {len(ours)} items {t_ours:,.2f}; "
          f"matched {matched}; check {check:,.2f}")
    for gname in sorted(groups):
        print(f"  {gname}: {groups[gname][0]} items, {groups[gname][1]:,.2f}")


if __name__ == "__main__":
    main()
