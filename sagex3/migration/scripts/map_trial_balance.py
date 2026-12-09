"""Claire's Access trial balance with the Sage X3 account beside every nominal. Written 9 Dec 2026.

Claire (Finance, 7 Dec): "The attached is the TB out of Access that has created the financial accounts for the YTD to end
of October. Can you please insert a column and enter the corresponding code in Sage?"

    python map_trial_balance.py <TB .tsv or .xlsx> <gl_accounts.json> <out.xlsx>            a workbook of its own
    python map_trial_balance.py <her TB .xlsx> <gl_accounts.json> <out.xlsx> --into           her file, columns inserted

The TB: one line per Access nominal - code, heading (1-12), description, debit, credit (a .tsv as copied from Access's
report, or her .xlsx with those columns in that order). gl_accounts.json: x3_api.py pull gl_accounts (Sage X3's chart
of accounts, x3FinanceData.account - SDI Mig, chart 18L, 202 accounts on 9 Dec).

An Access nominal is a base account with an optional department letter in front (A, C, D, E, P, V, W) and an optional
currency after (EUR, USD). The base account decides the Sage X3 account (MAP below); the department is not part of the
Sage account - in Sage X3 it is a dimension (analytical) on the posting, so it is shown in its own column for Finance /
Acuity to give the dimension code. Each line says how sure the match is:
  * match  - the Sage account is the same thing (Salaries -> 800010 Salaries)
  * check  - the nearest Sage account; Finance / Jim to confirm
  * none   - the chart in Sage X3 has no account for it yet (payroll and tax creditors, intercompany ...) - to add
Every Sage code in MAP is checked against the chart pulled from Sage X3: a code the chart hasn't got stops the run.
Totals by Sage account are on their own sheet (what the opening balances would be in Sage X3 terms).
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

DEPTS = "ACDEPVW"
# base Access nominal -> (Sage X3 account, how sure, note)
MAP = {
    # sales (heading 1)
    "500100": ("600100", "match", ""), "500200": ("600600", "check", "design, prototype and tooling sales"),
    "500300": ("600300", "match", ""), "500500": ("600500", "match", "buying / selling = outsourced products"),
    "500600": ("600600", "match", ""), "500800": ("600800", "match", ""), "502000": ("600200", "match", ""),
    "509100": ("620120", "match", ""), "509900": ("620100", "check", "no 'other services' sales account"),
    "518100": ("600700", "match", ""),
    # direct costs (heading 2)
    "510000": ("700100", "check", "materials go to cost of sales by product category in Sage X3"),
    "510111": ("700100", "check", "as 510000"), "510300": ("700100", "check", "as 510000"),
    "510200": ("715000", "match", ""), "513100": ("700500", "check", "bought-out parts: outsourced cost of sales"),
    "514100": ("714100", "match", ""), "516100": ("716100", "match", ""), "516200": ("716100", "match", ""),
    "516300": ("716100", "match", ""), "517100": ("716000", "match", ""), "517105": ("716000", "match", ""),
    "519100": ("620140", "match", ""), "519900": ("717000", "match", ""), "519991": ("717200", "match", ""),
    "520000": ("720000", "match", ""), "528100": ("720100", "match", ""), "529100": ("720500", "match", ""),
    "529101": ("720500", "match", ""), "529200": ("720400", "check", "shift allowance: nearest is bonus allowance"),
    "529300": ("720400", "check", "direct travel allowance: nearest is bonus allowance"),
    "529400": ("720700", "match", ""), "529500": ("720700", "match", ""), "529600": ("720600", "match", ""),
    "529700": ("720300", "match", ""), "529800": ("720200", "match", ""), "529900": ("720400", "match", ""),
    "531100": ("715000", "check", "other indirect materials"), "532100": ("714100", "match", ""),
    "533100": ("715100", "match", ""), "540100": ("717100", "match", ""), "542200": ("716200", "match", ""),
    "544100": ("716000", "check", "no design cost account - nearest is subcontractor costs"),
    "545100": ("716300", "match", ""), "547100": ("712000", "match", ""), "549200": ("716400", "match", ""),
    "549300": ("716400", "check", "pallet storage - no storage cost account"),
    "551200": ("700100", "check", "chargeable tooling purchases"), "551210": ("700100", "check", "prototype purchases"),
    "591100": ("719500", "check", "Access stock movement (material) - Sage X3 posts stock movements itself"),
    "592100": ("770000", "check", "Access stock movement (labour) - nearest is labour recovery"),
    # finance (heading 3)
    "703100": ("804050", "match", ""), "704100": ("804045", "match", ""), "709100": ("804040", "match", ""),
    # overheads (heading 4) and finance other (5)
    "600100": ("800010", "match", ""), "600200": ("800010", "check", "overtime - no own account"),
    "600300": ("800030", "match", ""), "600400": ("800010", "check", "holiday pay - no own account"),
    "600600": ("800090", "check", "indirect travel allowance"), "600800": ("800040", "match", ""),
    "600900": ("800150", "match", ""), "601100": ("800020", "match", ""), "601200": ("800025", "match", ""),
    "601300": ("800010", "check", "SSP - no own account"), "601400": ("800010", "check", "SMP - no own account"),
    "602200": ("800060", "check", "pensions - nearest is employee benefits"), "602300": ("800060", "match", ""),
    "603100": ("802030", "check", "business development"), "604100": ("800050", "match", ""),
    "605100": ("800080", "match", ""), "606100": ("800100", "match", ""), "606200": ("800110", "match", ""),
    "606300": ("800120", "match", ""), "606900": ("800090", "match", ""), "608100": ("800070", "match", ""),
    "609100": ("800150", "check", "refreshments"), "609600": ("800150", "check", "unreceipted items"),
    "609900": ("800150", "match", ""), "613100": ("801000", "match", ""), "613300": ("801010", "match", ""),
    "613900": ("801000", "check", "repairs other"), "614100": ("801030", "match", ""), "614200": ("801030", "match", ""),
    "615100": ("801050", "match", ""), "615200": ("801060", "match", ""), "615300": ("801070", "match", ""),
    "615400": ("801070", "check", "VAT fuel scale charge"), "615500": ("800140", "match", ""),
    "615900": ("801080", "match", ""), "618100": ("801020", "match", ""), "619900": ("801030", "check", "capital costs other"),
    "620100": ("800030", "match", ""), "621100": ("802020", "match", ""), "621200": ("802020", "match", ""),
    "625100": ("802000", "match", ""), "625300": ("802010", "match", ""), "629900": ("802030", "match", ""),
    "630100": ("801040", "check", "operating lease rentals"), "631100": ("802050", "check", "telephones"),
    "631200": ("802040", "match", ""), "631400": ("802050", "match", ""), "632100": ("802080", "match", ""),
    "633100": ("802080", "match", ""), "634100": ("802080", "match", ""), "635100": ("802060", "match", ""),
    "635200": ("802070", "match", ""), "639900": ("802090", "match", ""), "640100": ("803000", "match", ""),
    "641100": ("803010", "match", ""), "645100": ("803030", "match", ""), "650100": ("804000", "match", ""),
    "659900": ("804100", "check", "finance other costs"), "660100": ("804060", "match", ""),
    "662100": ("804070", "match", ""), "663100": ("804080", "match", ""), "664100": ("804090", "match", ""),
    "669900": ("804100", "match", ""), "670100": ("805000", "match", ""), "671100": ("805010", "match", ""),
    "672100": ("805020", "match", ""), "673100": ("805030", "match", ""), "674100": ("805040", "match", ""),
    "676100": ("805050", "match", ""), "677100": ("805060", "match", ""), "678100": ("805070", "match", ""),
    "679100": ("805080", "match", ""), "679900": ("805090", "match", ""), "691100": ("805100", "match", ""),
    "692100": ("805110", "match", ""), "699900": ("805120", "match", ""), "702100": ("806000", "match", ""),
    "750100": ("804020", "match", ""), "751100": ("804010", "match", ""), "752100": ("804020", "check", "other loans"),
    "753100": ("804030", "match", ""),
    "760200": ("807000", "match", ""), "760300": ("807010", "match", ""), "760400": ("807020", "match", ""),
    "760500": ("807030", "match", ""), "760600": ("807040", "match", ""), "760700": ("807050", "match", ""),
    "760800": ("807060", "match", ""), "760900": ("807070", "match", ""),
    # fixed assets and depreciation (heading 7)
    "101200": ("110500", "match", ""), "101300": ("110550", "match", ""), "101400": ("110600", "match", ""),
    "101500": ("110650", "match", ""), "101600": ("110700", "match", ""), "101700": ("110750", "match", ""),
    "101800": ("110800", "match", ""), "101900": ("110850", "match", ""),
    "102200": ("120500", "match", ""), "102300": ("120550", "match", ""), "102400": ("120600", "match", ""),
    "102500": ("120650", "match", ""), "102600": ("120700", "match", ""), "102700": ("120750", "match", ""),
    "102800": ("120800", "match", ""), "102900": ("120850", "match", ""),
    # current assets (heading 9)
    "121950": ("", "none", "intercompany current account - no account in the Sage X3 chart"),
    "121960": ("", "none", "intercompany current account - no account in the Sage X3 chart"),
    "132000": ("231100", "match", ""), "132100": ("231100", "match", ""), "132200": ("231100", "check", "WIP China"),
    "135000": ("719000", "match", ""),
    "139000": ("230000", "check", "receipt of stock - Sage X3 splits stock by category (230000 / 230100 / 230500)"),
    "139500": ("320500", "check", "receipt of non-stock items - nearest is goods received not invoiced"),
    "141000": ("220200", "check", "sales ledger control - Sage X3 has unassigned / assigned / EUR"),
    "143000": ("220500", "check", "delivered not invoiced costs"),
    "149000": ("", "none", "customer volume discounts (a balance-sheet accrual) - no account in the Sage X3 chart"),
    "151000": ("", "none", "other debtors - no account in the Sage X3 chart"),
    "152000": ("250300", "match", ""),
    "161000": ("201000", "match", ""), "161200": ("201010", "match", ""), "161300": ("201200", "match", ""),
    "161500": ("201100", "match", ""), "161600": ("201105", "match", ""), "161700": ("201300", "match", ""),
    "161800": ("201015", "match", ""), "161900": ("201005", "check", "savings account"),
    "169000": ("201500", "match", ""),
    # creditors (heading 10), loans (11), capital and reserves (12)
    "201000": ("320000", "match", ""), "202000": ("350000", "check", "purchase accruals"),
    "211000": ("", "none", "other creditors - no account in the Sage X3 chart"),
    "211001": ("", "none", "other creditors - overpayment - no account in the Sage X3 chart"),
    "211200": ("", "none", "other creditors China - no account in the Sage X3 chart"),
    "212000": ("350000", "match", ""), "213000": ("391010", "check", "Polish VAT"), "214000": ("390020", "check", "French VAT"),
    "219000": ("", "none", "deferred income - no account in the Sage X3 chart"),
    "221000": ("", "none", "PAYE & NI - no account in the Sage X3 chart"),
    "221950": ("", "none", "payroll control - no account in the Sage X3 chart"),
    "221960": ("", "none", "attachment of earnings - no account in the Sage X3 chart"),
    "224000": ("", "none", "pensions creditor - no account in the Sage X3 chart"),
    "231000": ("395000", "match", ""),
    "241000": ("", "none", "corporation tax - no account in the Sage X3 chart"),
    "251000": ("", "none", "deferred tax - no account in the Sage X3 chart"),
    "271000": ("400000", "check", "hire purchase and finance leases - nearest is long-term loans"),
    "301000": ("401000", "match", ""), "341000": ("402000", "match", ""),
}


def split(code):
    m = re.fullmatch(r"([A-Z]?)(\d{6})([A-Z]{3})?", code.strip().upper())
    if not m:
        return "", code.strip(), ""
    dept, base, cur = m.group(1), m.group(2), m.group(3) or ""
    return (dept if dept in DEPTS else ""), base, cur


def num(v):
    if isinstance(v, (int, float)):
        return float(v)
    v = str(v or "").replace(",", "").strip()
    return float(v) if v else 0.0


def read_tb(path):
    if str(path).lower().endswith(".xlsx"):
        ws = load_workbook(path, read_only=True, data_only=True).worksheets[0]
        rows = [list(r[:5]) for r in ws.iter_rows(values_only=True) if r and r[0] and split(str(r[0]))[1].isdigit()]
    else:
        rows = [l.rstrip("\n").split("\t")[:5] for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
    return [[str(r[0]).strip(), str(r[1]).strip(), str(r[2]).strip(), num(r[3]), num(r[4])] for r in rows]


def main(tb_path, chart_path, out):
    chart = json.loads(Path(chart_path).read_text(encoding="utf-8"))
    chart = chart.get("rows", chart) if isinstance(chart, dict) else chart
    sage = {str(r["code"]): r for r in chart}
    bad = sorted({v[0] for v in MAP.values() if v[0] and v[0] not in sage})
    if bad:
        raise SystemExit(f"Sage codes in MAP that the chart hasn't got: {bad}")
    tb = read_tb(tb_path)
    hf, hfill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="44546A")
    fills = {"match": PatternFill("solid", fgColor="E2EFDA"), "check": PatternFill("solid", fgColor="FFF2CC"),
             "none": PatternFill("solid", fgColor="F8CBAD"), "unknown": PatternFill("solid", fgColor="F8CBAD")}
    wb = Workbook()
    ws = wb.active
    ws.title = "TB with Sage codes"
    ws.append(["Access nominal", "Heading", "Description", "Debit", "Credit", "Sage X3 account", "Sage X3 description",
               "Department (Access prefix)", "Currency", "How sure", "Note"])
    totals, counts = defaultdict(float), defaultdict(int)
    for code, head, desc, dr, cr in tb:
        dept, base, cur = split(code)
        acc, sure, note = MAP.get(base, ("", "unknown", "not in the mapping - to add"))
        ws.append([code, int(head) if head.isdigit() else head, desc, dr, cr, acc,
                   sage.get(acc, {}).get("localizedDescription", ""), dept, cur, sure, note])
        ws.cell(ws.max_row, 10).fill = fills[sure]
        for c in (4, 5):
            ws.cell(ws.max_row, c).number_format = "#,##0.00"
        totals[acc or f"(none) {code}"] += dr - cr
        counts[sure] += 1
    ws.append([])
    ws.append(["Total", "", "", sum(r[3] for r in tb), sum(r[4] for r in tb)])
    for c in (4, 5):
        ws.cell(ws.max_row, c).number_format = "#,##0.00"
        ws.cell(ws.max_row, c).font = Font(bold=True)
    for col, w in zip("ABCDEFGHIJK", (14, 8, 36, 15, 15, 14, 32, 12, 9, 9, 60)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:K{len(tb) + 1}"
    t = wb.create_sheet("By Sage account")
    t.append(["Sage X3 account", "Sage X3 description", "Net (debit - credit)"])
    for acc in sorted(totals):
        t.append([acc, sage.get(acc, {}).get("localizedDescription", ""), round(totals[acc], 2)])
        t.cell(t.max_row, 3).number_format = "#,##0.00;[Red]-#,##0.00"
    t.append([])
    t.append(["Net of all lines", "", round(sum(totals.values()), 2)])
    t.column_dimensions["A"].width, t.column_dimensions["B"].width, t.column_dimensions["C"].width = 24, 34, 18
    c = wb.create_sheet("Sage X3 chart")
    c.append(["Account", "Description", "Class", "Control account", "Active", "Chart"])
    for code in sorted(sage):
        r = sage[code]
        c.append([code, r.get("localizedDescription"), r.get("classification"), r.get("isControlAccount"),
                  r.get("isActive"), r.get("chartOfAccounts.code") or (r.get("chartOfAccounts") or {}).get("code")])
    for s in (ws, t, c):
        for cell in s[1]:
            cell.font, cell.fill = hf, hfill
        s.freeze_panes = "A2"
    rm = wb.create_sheet("Read me", 0)
    for line in [["Access trial balance (YTD October) with the Sage X3 account beside each nominal"], [],
                 ["Lines", f"{len(tb)} Access nominals; debits {sum(r[3] for r in tb):,.2f} = credits {sum(r[4] for r in tb):,.2f}"],
                 ["Sage X3 chart", f"{len(sage)} accounts, read from Sage X3 (SDI Mig) on 9 Dec"],
                 ["How sure", f"match {counts['match']} (green) - the same account; check {counts['check']} (yellow) - the "
                              f"nearest Sage account, to confirm; none {counts['none'] + counts['unknown']} (red) - the Sage "
                              "chart has no account for it yet (to add, with Acuity)"],
                 ["Department", "the letter in front of an Access nominal (A, C, D, E, P, V, W) is a department. In Sage X3 "
                                "it isn't part of the account: it's a dimension on each posting - the column shows it so "
                                "the dimension code can be agreed"],
                 ["By Sage account", "the lines added up by Sage account - the opening balances in Sage X3 terms"]]:
        rm.append(line)
    rm["A1"].font = Font(bold=True, size=13)
    rm.column_dimensions["A"].width, rm.column_dimensions["B"].width = 18, 110
    wb.active = 1
    wb.save(out)
    print(f"{len(tb)} lines: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))


def into_her_file(tb_xlsx, chart_path, out):
    """9 Dec (Claire: "insert a column and enter the corresponding code in Sage"): her own workbook, her layout kept -
    four columns inserted after Credit (E): Sage X3 account, Sage X3 description, How sure, Note; the department and
    currency stay readable from her nominal. The summary sheets of the full workbook are added after hers."""
    chart = json.loads(Path(chart_path).read_text(encoding="utf-8"))
    chart = chart.get("rows", chart) if isinstance(chart, dict) else chart
    sage = {str(r["code"]): r for r in chart}
    tmp = Path(out).with_suffix(".full.xlsx")
    main(tb_xlsx, chart_path, tmp)
    full = load_workbook(tmp)
    wb = load_workbook(tb_xlsx)
    ws = wb.worksheets[0]
    ws.insert_cols(6, 4)
    fills = {"match": PatternFill("solid", fgColor="E2EFDA"), "check": PatternFill("solid", fgColor="FFF2CC"),
             "none": PatternFill("solid", fgColor="F8CBAD")}
    first = next((r for r in range(1, ws.max_row + 1) if split(str(ws.cell(r, 1).value or ""))[1].isdigit()), 1)
    head = first - 1 if first > 1 else None
    titles = ["Sage X3 account", "Sage X3 description", "How sure", "Note"]
    if head:
        for i, t in enumerate(titles):
            ws.cell(head, 6 + i, t).font = Font(bold=True)
    else:
        ws.insert_rows(1)
        for i, t in enumerate(titles):
            ws.cell(1, 6 + i, t).font = Font(bold=True)
    for r in range(1, ws.max_row + 1):
        code = str(ws.cell(r, 1).value or "").strip()
        dept, base, cur = split(code)
        if not base.isdigit():
            continue
        acc, sure, note = MAP.get(base, ("", "none", "not in the mapping - to add"))
        ws.cell(r, 6, acc)
        ws.cell(r, 7, sage.get(acc, {}).get("localizedDescription", ""))
        ws.cell(r, 8, sure).fill = fills.get(sure, fills["none"])
        ws.cell(r, 9, ("department " + dept + "; " if dept else "") + (cur + "; " if cur else "") + note)
    for col, w in zip("FGHI", (14, 32, 9, 70)):
        ws.column_dimensions[col].width = w
    for name in ("Read me", "By Sage account", "Sage X3 chart"):
        src, dst = full[name], wb.create_sheet(name)
        for row in src.iter_rows(values_only=True):
            dst.append(list(row))
        for col, dim in src.column_dimensions.items():
            dst.column_dimensions[col].width = dim.width
        dst["A1"].font = Font(bold=True)
    wb.save(out)
    tmp.unlink()


if __name__ == "__main__":
    if len(sys.argv) > 4 and sys.argv[4] == "--into":
        into_her_file(*sys.argv[1:4])
    else:
        main(*sys.argv[1:4])
