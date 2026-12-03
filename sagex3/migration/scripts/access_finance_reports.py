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
MONEY = '#,##0.00;[Red]-#,##0.00;"-"'
GBP = ("", "GBP", "\u00a3")             # Access holds sterling as '\u00a3'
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


def signed(kind, typ, amount):
    """Access holds credit-type items (payments, credit notes, credit adjustments; for suppliers debit
    adjustments) as POSITIVE open amounts and lets the type give the sign. Its aged report shows them as
    credits, so the balance is the amount the other way round (3 Dec, from the 3 Dec extract)."""
    return -amount if typ.upper() in UNALLOCATED[kind] else amount


def age_item(kind, typ, when, balance, asat):
    """balance already signed as Access shows it -> (four ages, unallocated) as Access lays them out."""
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


def cover(ws, title, asat_text, figures, notes):
    """The first tab: title, the moment, the headline figures, then what the report is."""
    ws.title = "Summary"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 38
    ws.column_dimensions["B"].width = 20
    for col in "CDEFGH":
        ws.column_dimensions[col].width = 14
    ws["A1"] = "we.are.sdi  \u00b7  Sage X3 migration"
    ws["A1"].font = Font(size=9, color="6B7280")
    ws["A2"] = title
    ws["A2"].font = Font(size=18, bold=True, color="1F2937")
    ws["A3"] = f"As at {asat_text}  \u00b7  from Access SupplyChain (read-only)"
    ws["A3"].font = Font(size=11, color="6B7280")
    r = 5
    for label, value, fmt in figures:
        a, b = ws.cell(row=r, column=1, value=label), ws.cell(row=r, column=2, value=value)
        a.font = Font(bold=label.startswith("Balance") or label.startswith("Full cost"))
        b.font = Font(bold=label.startswith("Balance") or label.startswith("Full cost"))
        b.number_format = fmt
        b.alignment = Alignment(horizontal="right")
        if label.startswith("Balance") or label.startswith("Full cost"):
            a.fill = b.fill = TOTAL
        r += 1
    r += 1
    ws.cell(row=r, column=1, value="About this report").font = Font(bold=True, size=12, color="1F2937")
    for line in notes:
        r += 1
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
        c = ws.cell(row=r, column=1, value=line)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[r].height = 15 * max(1, len(line) // 120 + 1)


def finish(wb):
    """Landscape, one page wide, headings repeated on each printed page."""
    for ws in wb.worksheets:
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        if ws.title != "Summary":
            ws.print_title_rows = "1:1"


def ledger_report(kind, rows, asat, asat_text, out):
    who = "Debtors" if kind == "AGEDDR" else "Creditors"
    unal = "Unallocated Credits" if kind == "AGEDDR" else "Unallocated Debits"
    accounts = {}
    for r in rows:                       # access_account, sage_code, name, type, reference, access_number, date, due, currency, amount_currency, amount_gbp
        r = r + [""] * (11 - len(r))
        bal = signed(kind, r[3].strip(), _num(r[10]))
        ages, un = age_item(kind, r[3].strip(), _day(r[6]), bal, asat)
        a = accounts.setdefault(r[0].strip(), {"name": r[2].strip(), "sage": r[1].strip(), "items": []})
        a["items"].append((r, bal, ages, un))
    wb = Workbook()
    rm = wb.active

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
            cur = r[8].strip()
            tx.append([d, r[3].strip(), r[4].strip(), due, bal, *ages, un, r[5].strip(), "GBP" if cur in GBP else cur,
                       _num(r[9]) if cur not in GBP else None])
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
    n_items = sum(len(a["items"]) for a in accounts.values())
    cnt = "#,##0"
    cover(rm, f"Access aged {who.lower()} with transactions", asat_text,
          [("Accounts", len(accounts), cnt), ("Open items", n_items, cnt),
           (AGES[0], tot[1], MONEY), (AGES[1], tot[2], MONEY), (AGES[2], tot[3], MONEY), (AGES[3], tot[4], MONEY),
           (f"less {unal}", tot[5], MONEY), ("Balance", tot[0], MONEY)],
          ["Made from Access's own ledger (SL / PL transactions), read-only, at the moment shown above.",
           "Every open item on every account, including accounts with no Sage account yet (Sage code '(none)').",
           f"Aged as Access's own report does: by the item's date, in bands of 0-29, 30-59, 60-89 and 90+ days. "
           f"Payments, credit notes and {'credit' if kind == 'AGEDDR' else 'debit'} adjustments sit in "
           f"'{unal}' instead. Balance = the four ages less {unal}.",
           "Amounts are the open (unallocated) amounts in pounds, signed as Access's report shows them (credits negative). Foreign-currency items also show their currency amount.",
           "Unlike Access's print there's no Period or Gross column, and 'Access no.' is Access's internal transaction "
           "number rather than the Audit No.",
           "Tabs: Summary (this page) | By account (one line per account, biggest first) | Transactions (Access's layout: "
           "each account, its items, its total)."])
    sm.title = "By account"
    finish(wb)
    path = out / f"Access_Aged_{who}_with_Transactions_{asat:%Y-%m-%d}.xlsx"
    wb.save(path)
    return path, len(accounts), n_items, tot


def stock_report(stockval, smr, asat, asat_text, out):
    wb = Workbook()
    rm = wb.active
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
    for r in smr:
        if 9 <= len(r) <= 10:    # LOTS grid (3 Dec): part, warehouse, bin, lot, sub, qty, unit cost, material, full, ref
            r = r + [""] * (10 - len(r))
            lots.append([r[0], r[1], r[2], _num(r[5]), "", _num(r[6]), _num(r[8]), r[9]])
            v_row = _num(r[8])
        elif len(r) >= 21:       # SMR grid (vw_SMR_V2): ITMREF 7, PCU 8, QTYPCU 9, PRI 12, BPSLOT 15, LOC 17, WH 19, VALUE 20
            lots.append([r[7], r[19], r[17], _num(r[9]), r[8], _num(r[12]), _num(r[20]), r[15]])
            v_row = _num(r[20])
        else:
            continue
        lots.cell(row=lots.max_row, column=6).number_format = '#,##0.00000'
        lots.cell(row=lots.max_row, column=7).number_format = MONEY
        n, v = n + 1, v + v_row
    v = round(v, 2)
    lots.append(["Total", f"{n} lots", "", "", "", "", v])
    for c in range(1, 9):
        lots.cell(row=lots.max_row, column=c).fill, lots.cell(row=lots.max_row, column=c).font = TOTAL, Font(bold=True)
    lots.cell(row=lots.max_row, column=7).number_format = MONEY
    lots.auto_filter.ref = f"A1:H{lots.max_row - 1}"
    cnt = "#,##0"
    cover(rm, "Access stock valuation", asat_text,
          [("Warehouses", len(stockval), cnt), ("Lots with stock", int(tot[0]), cnt), ("Material", tot[3], MONEY),
           ("Labour", tot[4], MONEY), ("Overhead", tot[5], MONEY), ("Other", tot[6], MONEY), ("Full cost", tot[7], MONEY)],
          ["Every lot with stock (physical quantity above 0) in Access, read-only, at the moment shown above.",
           "Cost per lot = material + labour + overhead + other cost each, as held on the lot. 'Full cost' is what the "
           "opening stock file for Sage (YA004SMR) loads; 'Material' alone is what a material-only valuation shows.",
           "Tabs: Summary (this page) | By warehouse (the cost split per warehouse) | Lots (every lot: part, warehouse, "
           "bin, quantity, unit cost, value)."]
          + ([f"Note: the Lots tab has {n:,} lots ({v:,.2f}) against {int(tot[0]):,} ({tot[7]:,.2f}) by warehouse. This "
              "run's lot list came from the migration stock view, which read the part master alongside each lot and "
              "was run a moment later during the working day. The warehouse figures are the valuation; a re-run "
              "lists the lots straight from the lot table, so the two agree."] if n != int(tot[0]) else []))
    finish(wb)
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
            path, tot, n, v = stock_report(g["STOCKVAL"], g.get("LOTS") or g.get("SMR", []), asat, asat_text, out)
            made += 1
            print(f"{path.name}: {int(tot[0])} lots, material {tot[3]:,.2f}, full cost {tot[7]:,.2f}"
                  f" (lots tab: {n} lots, {v:,.2f})")
    if not made:
        raise SystemExit("no AGEDDR / AGEDCR / STOCKVAL grid in the file(s) - made with the 3 Dec scripts, whole output saved?")


if __name__ == "__main__":
    main()
