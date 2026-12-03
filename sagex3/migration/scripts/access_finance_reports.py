"""Finance's three Access reports, from the transaction extract - at the very moment of the extract (3 Dec).

    python access_finance_reports.py <run folder or extract_transactions.txt> [--out <folder>]

James asked Finance (Claire) for Access's aged debtors and creditors "with transactions" and the stock valuation
at the moment of the extract, so the sign-off has no timing differences. These are the same three reports, made
from the same data in the same run (extract_transactions.sql grids AGEDDR, AGEDCR, STOCKVAL and SMR):

  Access_Aged_Debtors_with_Transactions_<as at>.xlsx    Summary by account, then Access's layout item by item
  Access_Aged_Creditors_with_Transactions_<as at>.xlsx  the same for suppliers
  Access_Stock_Valuation_<as at>.xlsx                    by warehouse (material / labour / overhead / other / full)
                                                         and every lot

The ageing follows Access's own report (checked against Claire's 4 Nov reports): an item is aged by its date
(Access's bands: 0-29, 30-59, 60-89, 90+ days before the "as at" date, under its headings Up to 30 / 31 to 60
/ 61 to 90 / Over 91); payments, credit notes and credit
adjustments (for suppliers: payments, credit notes and debit adjustments) go in the Unallocated column instead,
and Balance = the four ages less Unallocated. Amounts are as held in Access, in pounds.

Customer and supplier names come from Access as the extract runs; the outputs stay in the run folder (private).
"""
import argparse
import sys
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rebuild"))
from common import read_grids  # noqa: E402

AGES = ("Up to 30 Days", "31 to 60 Days", "61 to 90 Days", "Over 91 Days")
# Access's report: these types sit in the Unallocated column, not in an age (Claire's 4 Nov reports)
UNALLOCATED = {"AGEDDR": {"PAY", "CRN", "ACR"}, "AGEDCR": {"PAY", "CRN", "ADR"}}
MONEY = '#,##0.00;[Red]-#,##0.00'
HEAD = PatternFill("solid", fgColor="1F2937")
BAND = PatternFill("solid", fgColor="F3F4F6")
TOTAL = PatternFill("solid", fgColor="FFF2CC")


def _num(s):
    try:
        return float(s) if s not in ("", "NULL", None) else 0.0
    except ValueError:
        return 0.0


def _day(s):
    s = (s or "").strip()
    if len(s) >= 8 and s[:8].isdigit():
        try:
            return date(int(s[:4]), int(s[4:6]), int(s[6:8]))
        except ValueError:
            return None
    return None


def age_item(kind, typ, when, balance, asat):
    """-> (four ages, unallocated) as Access lays them out."""
    ages = [0.0, 0.0, 0.0, 0.0]
    if typ.upper() in UNALLOCATED[kind]:
        return ages, -balance
    days = (asat - when).days if when else 9999
    # Access's bands, read off Claire's 4 Nov reports: 0-29 days, 30-59, 60-89, 90 and over
    ages[0 if days < 30 else 1 if days < 60 else 2 if days < 90 else 3] = balance
    return ages, 0.0


def _sheet_head(ws, cols, widths):
    ws.append(cols)
    for i, w in enumerate(widths, 1):
        c = ws.cell(row=1, column=i)
        c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEAD, Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"


def _money(ws, row, first, last):
    for c in range(first, last + 1):
        ws.cell(row=row, column=c).number_format = MONEY


def ledger_report(kind, rows, asat, asat_text, out):
    who = "Debtors" if kind == "AGEDDR" else "Creditors"
    unal = "Unallocated Credits" if kind == "AGEDDR" else "Unallocated Debits"
    accounts = {}
    for r in rows:                       # access_account, sage_code, name, type, reference, access_number, date, due, currency, amount_currency, amount_gbp
        r = r + [""] * (11 - len(r))
        bal = _num(r[10])
        ages, un = age_item(kind, r[3].strip(), _day(r[6]), bal, asat)
        a = accounts.setdefault(r[0].strip(), {"name": r[2].strip(), "sage": r[1].strip(), "items": []})
        a["items"].append((r, bal, ages, un))
    wb = Workbook()
    rm = wb.active
    rm.title = "Read me"
    for line in (
        f"Access aged {who.lower()} with transactions - as at {asat_text} (the moment of the migration extract)",
        "",
        "Made from Access's own ledger in the same run as the extract for Sage X3 (extract_transactions.sql), so it "
        "has no timing difference from the files loaded.",
        "Every open item on every account, including accounts that have no Sage account (Sage code blank).",
        f"Aged like Access's report: by the item's date, days before {asat_text}. Payments, credit notes and "
        f"{'credit' if kind == 'AGEDDR' else 'debit'} adjustments go in '{unal}' instead; "
        f"Balance = the four ages less {unal}.",
        "Amounts are the open (unallocated) amounts as held in Access, in pounds.",
        "Differences from Access's printed report: no Period or Gross column, and 'Access no.' is Access's "
        "internal transaction number (not the Audit No.).",
        "",
        "Tabs: Summary by account (one line each, biggest first) | Transactions (Access's layout: each account, "
        "its items, its total) .",
    ):
        rm.append([line])
    rm.column_dimensions["A"].width = 130

    sm = wb.create_sheet("Summary by account")
    _sheet_head(sm, ["Access account", "Name", "Sage code", "Items", "Balance", *AGES, unal],
                [14, 40, 11, 7, 15, 14, 14, 14, 14, 15])
    tot = [0.0] * 6
    for code, a in sorted(accounts.items(), key=lambda kv: -abs(sum(i[1] for i in kv[1]["items"]))):
        ages = [sum(i[2][k] for i in a["items"]) for k in range(4)]
        un = sum(i[3] for i in a["items"])
        bal = sum(i[1] for i in a["items"])
        sm.append([code, a["name"], a["sage"] or "(none)", len(a["items"]), *[round(x, 2) for x in (bal, *ages, un)]])
        _money(sm, sm.max_row, 5, 10)
        for k, v in enumerate([bal, *ages, un]):
            tot[k] += v
    tot = [round(x, 2) for x in tot]
    sm.append(["Total", f"{len(accounts)} accounts", "", sum(len(a['items']) for a in accounts.values()), *tot])
    for c in range(1, 11):
        sm.cell(row=sm.max_row, column=c).fill, sm.cell(row=sm.max_row, column=c).font = TOTAL, Font(bold=True)
    _money(sm, sm.max_row, 5, 10)
    sm.auto_filter.ref = f"A1:J{sm.max_row - 1}"

    tx = wb.create_sheet("Transactions")
    _sheet_head(tx, ["Date", "Type", "Reference", "Due Date", "Balance", *AGES, unal, "Access no.", "Currency",
                     "Amount in currency"], [12, 7, 18, 12, 14, 14, 14, 14, 14, 15, 11, 9, 14])
    for code, a in sorted(accounts.items()):
        tx.append([a["name"] or code])
        tx.cell(row=tx.max_row, column=1).font = Font(bold=True)
        for r, bal, ages, un in sorted(a["items"], key=lambda i: (i[0][6], i[0][5])):
            d, due = _day(r[6]), _day(r[7])
            tx.append([d, r[3].strip(), r[4].strip(), due, bal, *ages, un, r[5].strip(), r[8].strip(),
                       _num(r[9]) if r[8].strip() not in ("", "GBP") else None])
            tx.cell(row=tx.max_row, column=1).number_format = "dd/mm/yyyy"
            tx.cell(row=tx.max_row, column=4).number_format = "dd/mm/yyyy"
            _money(tx, tx.max_row, 5, 10)
            tx.cell(row=tx.max_row, column=13).number_format = MONEY
        ages = [sum(i[2][k] for i in a["items"]) for k in range(4)]
        tx.append([code, f"Sage {a['sage'] or '(none)'}", "", "",
                   *[round(x, 2) for x in (sum(i[1] for i in a["items"]), *ages, sum(i[3] for i in a["items"]))]])
        for c in range(1, 11):
            tx.cell(row=tx.max_row, column=c).fill, tx.cell(row=tx.max_row, column=c).font = BAND, Font(bold=True)
        _money(tx, tx.max_row, 5, 10)
        tx.append([])
    tx.append(["Total", "", "", "", *tot])
    for c in range(1, 11):
        tx.cell(row=tx.max_row, column=c).fill, tx.cell(row=tx.max_row, column=c).font = TOTAL, Font(bold=True)
    _money(tx, tx.max_row, 5, 10)
    path = out / f"Access_Aged_{who}_with_Transactions_{asat:%Y-%m-%d}.xlsx"
    wb.save(path)
    return path, len(accounts), sum(len(a["items"]) for a in accounts.values()), tot


def stock_report(stockval, smr, asat, asat_text, out):
    wb = Workbook()
    rm = wb.active
    rm.title = "Read me"
    for line in (
        f"Access stock valuation - as at {asat_text} (the moment of the migration extract)",
        "",
        "Every lot with stock (physical quantity above 0) in Access, from the same run as the extract for Sage X3.",
        "Cost per lot = material + labour + overhead + other cost each, as held on the lot; 'Full cost' is what the "
        "opening stock file (YA004SMR) loads. 'Material' alone is what a material-only valuation shows.",
        "Tabs: By warehouse (with the cost split and the total) | Lots (every lot: part, warehouse, bin, quantity, "
        "unit cost, value).",
    ):
        rm.append([line])
    rm.column_dimensions["A"].width = 130
    ws = wb.create_sheet("By warehouse")
    _sheet_head(ws, ["Warehouse", "Lots", "Parts", "Quantity", "Material", "Labour", "Overhead", "Other", "Full cost"],
                [12, 8, 8, 14, 15, 14, 14, 14, 15])
    tot = [0.0] * 8
    for r in stockval:
        r = r + [""] * (9 - len(r))
        vals = [_num(x) for x in r[1:9]]
        ws.append([r[0], *vals])
        _money(ws, ws.max_row, 4, 9)
        tot = [a + b for a, b in zip(tot, vals)]
    tot = [round(x, 2) for x in tot]
    ws.append(["Total", *tot])
    for c in range(1, 10):
        ws.cell(row=ws.max_row, column=c).fill, ws.cell(row=ws.max_row, column=c).font = TOTAL, Font(bold=True)
    _money(ws, ws.max_row, 4, 9)
    lots = wb.create_sheet("Lots")
    _sheet_head(lots, ["Part", "Warehouse", "Bin", "Quantity", "Unit", "Unit cost (full)", "Value", "Supplier lot ref"],
                [24, 11, 12, 12, 7, 15, 15, 20])
    n, v = 0, 0.0
    for r in smr:               # SMR grid (vw_SMR_V2) without its label: ITMREF 7, PCU 8, QTYPCU 9, PRI 12, BPSLOT 15, LOC 17, REF_WAREHOUSE 19, REF_LOT_VALUE 20
        if len(r) < 21:
            continue
        lots.append([r[7], r[19], r[17], _num(r[9]), r[8], _num(r[12]), _num(r[20]), r[15]])
        lots.cell(row=lots.max_row, column=6).number_format = '#,##0.00000'
        lots.cell(row=lots.max_row, column=7).number_format = MONEY
        n, v = n + 1, v + _num(r[20])
    v = round(v, 2)
    lots.append(["Total", f"{n} lots", "", "", "", "", v])
    for c in range(1, 9):
        lots.cell(row=lots.max_row, column=c).fill, lots.cell(row=lots.max_row, column=c).font = TOTAL, Font(bold=True)
    lots.cell(row=lots.max_row, column=7).number_format = MONEY
    lots.auto_filter.ref = f"A1:H{lots.max_row - 1}"
    path = out / f"Access_Stock_Valuation_{asat:%Y-%m-%d}.xlsx"
    wb.save(path)
    return path, tot, n, v


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("src", nargs="+", help="the run folder (its extract/extract_transactions.txt), or one or more output "
                                          "files: extract_transactions, access_finance_reports, or the three single-report "
                                          "scripts (access_aged_debtors / access_aged_creditors / access_stock_valuation)")
    ap.add_argument("--out", help="where to write the workbooks (default <run>/finance_reports, or beside the first file)")
    a = ap.parse_args()
    first = Path(a.src[0])
    files = [first / "extract" / "extract_transactions.txt"] if first.is_dir() else [Path(x) for x in a.src]
    out = Path(a.out) if a.out else (first / "finance_reports" if first.is_dir() else first.parent / "finance_reports")
    out.mkdir(parents=True, exist_ok=True)
    made = 0
    for f in files:
        g, _ = read_grids(f)
        asat_row = next((r for r in g.get("CHECK", []) if r and r[0].strip() == "as at"), None)
        if not asat_row:
            raise SystemExit(f"{f.name}: no 'as at' line - was the whole output saved?")
        asat_dt = datetime.strptime(asat_row[1].strip()[:19], "%Y-%m-%d %H:%M:%S")
        asat, asat_text = asat_dt.date(), f"{asat_dt:%d/%m/%Y %H:%M}"
        for kind in ("AGEDDR", "AGEDCR"):
            if kind in g:
                path, n_acc, n_items, tot = ledger_report(kind, g[kind], asat, asat_text, out)
                made += 1
                print(f"{path.name}: {n_acc} accounts, {n_items} items, balance {tot[0]:,.2f} "
                      f"(ages {', '.join(f'{x:,.2f}' for x in tot[1:5])}; unallocated {tot[5]:,.2f})")
        if "STOCKVAL" in g:
            path, tot, n, v = stock_report(g["STOCKVAL"], g.get("SMR", []), asat, asat_text, out)
            made += 1
            print(f"{path.name}: {int(tot[0])} lots, material {tot[3]:,.2f}, full cost {tot[7]:,.2f}"
                  f" (lots tab: {n} lots, {v:,.2f})")
    if not made:
        raise SystemExit("no AGEDDR / AGEDCR / STOCKVAL grid in the file(s) - made with the 3 Dec scripts, whole output saved?")


if __name__ == "__main__":
    main()
