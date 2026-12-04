"""Everything in Access at the cut-off that did NOT move into Sage X3 in a run, and why - one workbook (4 Dec).

    python what_did_not_move.py <run folder> [--xout <xlsx>]

Charlotte (4 Dec): "you mention in the explanation that not everything gets moved across ... works orders and sales
orders and part invoiced things". Reads the run's extract (extract/extract_transactions.txt: CHECK, TOTALS, WOR) and
the load files' own Held back and Re-dated tabs (out/), and writes What_did_not_move_<cutoff>.xlsx:

  Summary              every category: how many, the value where there is one, why, and what happens next
  Sales orders held    every SO line held back, with the reason and its value
  Purchase orders held every PO line held back
  Works orders held    every works order held back
  WO tied to an SO     the open works orders Access ties to a sales order (the works order file has no field for it)
  WO cost booked       the open works orders with cost booked or something already made (work in progress)

Values are quantity x the load price, in the line's currency. Codes only, no names; but customer, supplier and part
codes and values - the workbook stays with the run (private).
"""
import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rebuild"))
from common import read_grids  # noqa: E402

HEAD = PatternFill("solid", fgColor="1F2937")
TOTAL = PatternFill("solid", fgColor="FFF2CC")
MONEY = '#,##0.00;[Red]-#,##0.00;"-"'


def num(x):
    try:
        return float(x) if x not in (None, "", "None", "NULL") else 0.0
    except (TypeError, ValueError):
        return 0.0


def tab(path, sheet, first=1):
    """Rows of a load file's tab (first = the first data row, 1-based), blank rows dropped."""
    if not path:
        return []
    wb = load_workbook(path, read_only=True)
    if sheet not in wb.sheetnames:
        return []
    return [list(r) for i, r in enumerate(wb[sheet].iter_rows(values_only=True), 1) if i >= first and r and any(r)]


def find(out, stem):
    return next(iter(sorted(out.glob(f"{stem}*.xlsx"))), None)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run", help="the run folder (extract/ and out/)")
    ap.add_argument("--xout")
    a = ap.parse_args()
    run = Path(a.run)
    grids, _ = read_grids(run / "extract" / "extract_transactions.txt")
    check = {r[0]: r[1] for r in grids.get("CHECK", []) if len(r) > 1}
    totals = {r[0]: r[1:] for r in grids.get("TOTALS", [])}
    cutoff = check.get("as at", "")[:10]
    xout = Path(a.xout) if a.xout else run / "out" / f"What_did_not_move_{cutoff or 'run'}.xlsx"
    out = run / "out"
    bold = Font(bold=True)
    wb = Workbook()
    sm = wb.active
    sm.title = "Summary"

    def head(ws, cols, widths):
        ws.append(cols)
        for i, w in enumerate(widths, 1):
            c = ws.cell(row=ws.max_row, column=i)
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEAD, Alignment(wrap_text=True, vertical="top")
            ws.column_dimensions[get_column_letter(i)].width = max(ws.column_dimensions[get_column_letter(i)].width or 0, w)
        ws.freeze_panes = ws.cell(row=ws.max_row + 1, column=1).coordinate

    def sheet(title, cols, rows, widths, money=()):
        ws = wb.create_sheet(title)
        head(ws, cols, widths)
        for r in rows:
            ws.append(r)
            for c in money:
                ws.cell(row=ws.max_row, column=c).number_format = MONEY
        return ws

    summary = []   # [area, what, count, value text, why, next]

    def vals(d):
        return "; ".join(f"{c} {v:,.2f}" for c, v in sorted(d.items()) if abs(v) > 0.005) or ""

    # ---- dropped at extract: the account has no Sage code
    for key, area, what in (("SOH lines dropped - customer has no Sage account", "Sales orders", "lines"),
                            ("POH lines dropped - supplier has no Sage account", "Purchase orders", "lines"),
                            ("BICX items dropped - customer has no Sage account", "Customer open items", "items"),
                            ("BISX items dropped - supplier has no Sage account", "Supplier open items", "items")):
        if key in check:
            summary.append([area, f"Dropped at extract: the account has no Sage code yet ({what})", int(num(check[key])),
                            "listed by the extract's DROPPED grid", "Account not set up in Sage at the cut-off",
                            "Set up the account, then a top-up file"])

    # ---- sales orders held back
    so = tab(find(out, "YA004SOHPJ"), "Held back", 2)
    rows, by = [], defaultdict(lambda: [0, defaultdict(float)])
    for r in so:
        why = str(r[22] or "")
        v = num(r[19]) * num(r[20])
        by[why][0] += 1
        by[why][1][str(r[11] or "GBP")] += v
        rows.append([r[3], r[4], r[5], r[6], r[15], r[16], r[17], num(r[19]), num(r[20]), r[11], round(v, 2), why])
    sheet("Sales orders held", ["Customer (Sage)", "Order date", "Required", "Customer ref", "Line", "Part",
                                "Description", "Qty to deliver", "Price", "Currency", "Value", "Why held back"], rows,
          [12, 11, 11, 18, 7, 20, 30, 10, 11, 8, 13, 60], money=(11,))
    for why, (n, d) in sorted(by.items(), key=lambda kv: -kv[1][0]):
        summary.append(["Sales orders", "Held back from the file", n, vals(d), why, ""])

    # ---- purchase orders held back
    po = tab(find(out, "YA004POH"), "Held back", 2)
    rows, by = [], defaultdict(lambda: [0, defaultdict(float)])
    for r in po:
        why = str(r[15] or "")
        v = num(r[11]) * num(r[13])
        by[why][0] += 1
        by[why][1][str(r[4] or "GBP")] += v
        rows.append([r[3], r[2], r[6], r[7], r[8], num(r[11]), r[12], num(r[13]), r[4], round(v, 2), why])
    sheet("Purchase orders held", ["Supplier (Sage)", "Order date", "Line", "Part", "Description", "Qty to receive",
                                   "Expected", "Price", "Currency", "Value", "Why held back"], rows,
          [12, 11, 7, 20, 30, 10, 11, 11, 8, 13, 60], money=(10,))
    for why, (n, d) in sorted(by.items(), key=lambda kv: -kv[1][0]):
        summary.append(["Purchase orders", "Held back from the file", n, vals(d), why, ""])

    # ---- works orders held back
    # two layouts on this tab: the build's own (Access product, works order, type, ordered, made, scheduled, why)
    # and the load-file rows the target check moved there (site, BOM, product, start, end, qty ... why in column 12)
    wo = []
    for r in tab(find(out, "YA004MFG"), "Held back", 2):
        r = list(r) + [None] * 12
        if r[6] is None and r[11]:
            wo.append([r[2], "", "", num(r[5]), "", r[4], str(r[11])])
        else:
            wo.append([r[0], r[1], r[2], num(r[3]), num(r[4]), r[5], str(r[6] or "")])
    by = Counter(r[6] for r in wo)
    sheet("Works orders held", ["Product", "Access works order", "Type", "Ordered / to make", "Made", "Scheduled",
                                "Why held back"], wo, [20, 18, 6, 12, 9, 11, 60])
    for why, n in by.most_common():
        summary.append(["Works orders", "Held back from the file", n, "", why, ""])

    # ---- works orders: the sales-order link and the cost booked (from the extract's WOR grid)
    wor = grids.get("WOR", [])
    tied = [[r[1], r[3], r[5], num(r[8]), num(r[10]), r[16] if len(r) > 16 else ""] for r in wor if len(r) > 5 and r[5].strip()]
    sheet("WO tied to an SO", ["Access works order", "Product", "Access sales order / line", "Ordered", "Made",
                               "Scheduled"], tied, [18, 20, 22, 9, 9, 11])
    if wor:
        summary.append(["Works orders", "Tied to a sales order in Access: the link is not in the works order file",
                        len(tied), "", "The works order template has no sales-order field",
                        "Ask Acuity how to carry it (Ethan)"])
    cost = []
    for r in wor:
        mat, lab, sub = num(r[20]), num(r[21]), num(r[22])
        if mat or lab or sub or num(r[10]) > 0:
            cost.append([r[1], r[3], r[5], num(r[8]), num(r[10]), max(0.0, num(r[8]) - num(r[10])), mat, lab, sub,
                         round(mat + lab + sub, 2)])
    sheet("WO cost booked", ["Access works order", "Product", "Access sales order / line", "Ordered", "Made",
                             "Still to make", "Material booked", "Labour booked", "Subcontract booked", "Total booked"],
          sorted(cost, key=lambda x: -x[9]), [18, 20, 22, 9, 9, 10, 14, 13, 14, 13], money=(7, 8, 9, 10))
    if wor:
        booked = sum(x[9] for x in cost)
        summary.append(["Works orders", "Cost already booked on open works orders (work in progress), or part-made",
                        len(cost), f"GBP {booked:,.2f}", "The works order file carries only the quantity still to make",
                        "Agree with Jim how WIP comes across (trial balance)"])

    # ---- re-dated lines (moved, but their date changed)
    for stem, area in (("YA004SOHPJ", "Sales orders"), ("YA004POH", "Purchase orders")):
        rd = tab(find(out, stem), "Re-dated", 2)
        n = len({tuple(r[:5]) for r in rd})              # one row per date changed; a line can have two
        if n:
            summary.append([area, f"Moved, but a past date set to the load day (Sage X3 refuses past dates): "
                                  f"{len(rd):,} dates on these lines", n, "",
                            "Required / expected date before the load day", "Re-date in Sage after go-live if needed"])

    # ---- not loaded in this run, and not moved by design
    st = totals.get("opening stock (lots, value)")
    if st and not find(out, "YA004SMR"):
        summary.append(["Opening stock", "Not loaded in this run", int(num(st[0])), f"GBP {num(st[1]):,.2f}",
                        "Waiting on Acuity's answers: locations, stock date, cost, PHANT stock, FGSL",
                        "Build the stock file from the same cut-off"])
    summary.append(["General ledger", "Trial balance not loaded in this run", "", "", "With Jim / Acuity",
                    "Load the TB against 999100 / 999200 / stock clearing"])
    summary.append(["All", "Closed history (paid invoices, finished orders and works orders)", "", "",
                    "Not moved by design: only open items move", "Stays in Access"])
    summary.append(["Sales and purchase orders", "Delivered / received but not invoiced; invoiced ahead",
                    "not checked in this run", "", "The run used delivered / received quantities only",
                    "access_part_invoiced_check.sql lists them"])

    sm.append([f"What did not move into Sage X3 - Access at {check.get('as at', '')}"])
    sm["A1"].font = Font(bold=True, size=14)
    sm.append(["Everything open in Access at the cut-off either moved or is listed here with the reason. Values are "
               "quantity x price in the line's currency."])
    sm.append([])
    head(sm, ["Area", "What", "How many", "Value", "Why", "What happens next"], [18, 60, 11, 30, 60, 44])
    for r in summary:
        sm.append(r)
        for c in range(1, 7):
            sm.cell(row=sm.max_row, column=c).alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(xout)
    for r in summary:
        print(" | ".join(str(x) for x in r[:4]))
    print(xout)


if __name__ == "__main__":
    main()
