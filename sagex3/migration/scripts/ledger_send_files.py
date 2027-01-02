"""The ledger and opening stock files as they go to Acuity: the load file as built, and a short workbook to check it against.

    python ledger_send_files.py <run>/out --out <folder>                                             the two ledgers
    python ledger_send_files.py <run>/out --out <folder> --stock <run>/extract/extract_transactions.txt    opening stock only
           --products extract_products.txt --standards standard_material_cost.txt --costs <the cost file>

  YA004BICY_SDI.txt / YA004BISY_SDI.txt ... byte for byte the built load files
  YA004BICY_SDI.xlsx / YA004BISY_SDI.xlsx . "Read me" (totals by type and currency), "Data with Headings" (the same lines),
                                            "Accounts to load first" (lines whose account is in the new accounts file)
  YA004SMR_SDI.txt / .xlsx ................ "Read me" (totals by area), "Data with Headings", "In A001 to move" (every lot with
                                            no Sage X3 location of its own, with the warehouse and bin Access has)
The built workbooks' own Notes, Mapping and Guide tabs are SDI's working notes, with figures from October, so they stay out.
STOPs if a workbook's lines and its load file differ, or if any stock still carries another product's cost
(stock_holder_costs.py wasn't run). Both hold customer and supplier balances: private folder, never in git.
"""
import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stock_holder_costs as holder  # noqa: E402

LEDGERS = {"YA004BICY": ("Sales ledger", "customer", {"MINV": 1, "MJDT": 1, "MCRN": -1, "MREC": -1, "MJCT": -1}),
           "YA004BISY": ("Purchase ledger", "supplier", {"MINV": 1, "MJCT": 1, "MCRN": -1, "MPAY": -1, "MJDT": -1})}
WORDS = {"MINV": "Invoices", "MCRN": "Credit notes", "MREC": "Receipts not allocated", "MPAY": "Payments not allocated",
         "MJDT": "Debit adjustments", "MJCT": "Credit adjustments"}
GREY = PatternFill("solid", fgColor="D9D9D9")


def same(cell, text):
    a = "" if cell is None else str(cell).strip()
    if a == text.strip():
        return True
    try:
        return float(a) == float(text)
    except ValueError:
        return False


def build(stem, folder, out):
    name, who, sign = LEDGERS[stem]
    raw = (folder / f"{stem}_guide_MAPPED.txt").read_bytes()
    lines = [x.split(";") for x in raw.decode("cp850").split("\r\n") if x]
    wb = load_workbook(folder / f"{stem}_guide_MAPPED.xlsx", data_only=True)
    data = [r[:len(lines[0])] for r in wb["Data with Headings"].iter_rows(values_only=True)]
    data = [r for r in data if any(v not in (None, "") for v in r)]
    bad = [i for i, (a, b) in enumerate(zip(data[1:], lines), 2) if not all(same(x, y) for x, y in zip(a, b))]
    if len(data) - 1 != len(lines) or bad:
        raise SystemExit(f"STOP: {stem}'s workbook and load file differ ({len(data) - 1} and {len(lines)} lines; first different row {bad[:3]})")
    first = {str(r[2]).strip() for r in wb["Load first"].iter_rows(min_row=2, values_only=True) if len(r) > 2 and r[2]} if "Load first" in wb.sheetnames else set()
    tot = defaultdict(lambda: [0, 0.0, 0.0])
    for r in lines:
        for key in ((r[6], r[0]), ("all", "")):
            tot[key][0] += 1
            tot[key][1] += sign[r[0]] * float(r[7])
            tot[key][2] += sign[r[0]] * float(r[8])
    new = Workbook()
    ws = new.active
    ws.title = "Read me"
    ws.append([f"SDI {name.lower()}: open items for Sage X3 ({stem})"])
    for text in (f"{stem}_SDI.txt is the file to import. This workbook has the same {len(lines):,} lines, with headings, for checking.",
                 f"Accounting date: {lines[0][5][6:]}/{lines[0][5][4:6]}/{lines[0][5][:4]} on every line.",
                 f"Load the new accounts first: {len(first)} {who}{'s' if len(first) != 1 else ''} on the 'Accounts to load first' tab." if first else ""):
        if text:
            ws.append([text])
    ws.append([])
    ws.append(["Currency", "What", "Lines", "Value in pounds", "Value in the currency"])
    h = ws.max_row
    for (ccy, typ), (n, gbp, cur) in sorted((k, v) for k, v in tot.items() if k[0] != "all"):
        ws.append([ccy, WORDS.get(typ, typ), n, round(gbp, 2), round(cur, 2)])
    ws.append(["Total", "Net of credits and payments", tot["all", ""][0], round(tot["all", ""][1], 2), None])
    for r in ws.iter_rows(min_row=h + 1, min_col=4, max_col=5):
        for c in r:
            c.number_format = "#,##0.00"
    for r in (1, h, ws.max_row):
        for c in ws[r]:
            c.font = Font(bold=True, size=13 if r == 1 else 11)
    for c in ws[h]:
        c.fill = GREY
    for L, w in zip("ABCDE", (14, 32, 10, 20, 24)):
        ws.column_dimensions[L].width = w

    def sheet(title, rows):
        s = new.create_sheet(title)
        for r in rows:
            s.append(list(r))
        for c in s[1]:
            c.font, c.fill, c.alignment = Font(bold=True), GREY, Alignment(wrap_text=True, vertical="top")
        for i, c in enumerate(s[1]):
            s.column_dimensions[c.column_letter].width = min(32, max(12, max(len(str(r[i] or "")) for r in rows[:300]) + 2))
        s.freeze_panes, s.auto_filter.ref = "D2", s.dimensions
    head = [str(v or "") for v in data[0]]
    sheet("Data with Headings", [head] + lines)
    if first:
        sheet("Accounts to load first", [head] + [r for r in lines if r[2].strip() in first])
    (out / f"{stem}_SDI.txt").write_bytes(raw)
    new.save(out / f"{stem}_SDI.xlsx")
    return name, len(lines), round(tot["all", ""][1], 2), len(first)


def area(loc):
    if loc == "A001":
        return "A001, the general location"
    if re.fullmatch(r"[A-L][A-F]\d\d", loc):
        return "Racking (BARD)"
    if re.fullmatch(r"A\d\d[LU]|[BC]\d{3}", loc):
        return "Goods in (GDSIN)"
    return "Despatch trailers (DESP)" if re.fullmatch(r"T\d{3}", loc) else "External stores (EXT)"


def code(x):
    """A product code as Access and Sage X3 both spell it: X3 codes have '-' where Access has '/', '.' or a space."""
    return re.sub(r"[^A-Z0-9]", "-", x.strip().upper()).rstrip("-")


def build_stock(folder, out, extract, left_out=()):
    stem = "YA004SMR"
    raw = (folder / f"{stem}_guide_MAPPED_clean_run.txt").read_bytes()
    lines = [x.split(";") for x in raw.decode("cp850").split("\r\n") if x]
    wb = load_workbook(folder / f"{stem}_guide_MAPPED_clean_run.xlsx", data_only=True)
    data = [r[:len(lines[0])] for r in wb["Data with Headings"].iter_rows(values_only=True)]
    data = [r for r in data if any(v not in (None, "") for v in r)]
    bad = [i for i, (a, b) in enumerate(zip(data[2:], lines), 3) if not all(same(x, y) for x, y in zip(a, b))]
    if len(data) - 2 != len(lines) or bad:
        raise SystemExit(f"STOP: {stem}'s workbook and load file differ ({len(data) - 2} and {len(lines)} lines; first different row {bad[:3]})")
    access = {}
    for x in Path(extract).read_text(encoding="utf-8", errors="replace").splitlines():
        r = x.split("\t")
        if r[0] == "SMR" and len(r) > 20 and code(r[8]) not in {code(x) for x in left_out}:
            access[r[7].strip()] = r
    wrong = [r[6] for r in lines if r[6] not in access or code(r[7]) not in (code(access[r[6]][8]), code(access[r[6]][8]) + "S")
             or abs(float(r[9]) - float(access[r[6]][10])) > 0.0051]
    if len(access) != len(lines) or wrong:
        raise SystemExit(f"STOP: {stem} doesn't match the Access lots ({len(lines)} and {len(access)}; first different line {wrong[:3]})")
    worth = lambda r: float(r[9]) * float(r[12] or 0)
    tot = defaultdict(lambda: [0, 0.0, 0.0])
    for r in lines:
        for k in (area(r[17]), "Total"):
            tot[k][0] += 1
            tot[k][1] += float(r[9])
            tot[k][2] += worth(r)
    move = [[r[6], r[7], float(r[9]), r[8], float(r[12] or 0), round(worth(r), 2), access[r[6]][20].strip(), access[r[6]][18].strip()] for r in lines if r[17] == "A001"]
    nobin = sum(not m[7] for m in move)
    day = lines[0][3]
    new = Workbook()
    ws = new.active
    ws.title = "Read me"
    for text in (f"SDI opening stock for Sage X3 ({stem})",
                 f"{stem}_SDI.txt is the file to import. This workbook has the same {len(lines):,} lines, with headings, for checking.",
                 f"Posted date: {day[6:]}/{day[4:6]}/{day[:4]} on every line.",
                 f"{sum(not float(r[12] or 0) for r in lines):,} lines are at £0, because the product has no standard cost or belongs to a customer.",
                 f"{len(move):,} lines are in the general location A001: {nobin:,} have no bin in Access, and {len(move) - nobin:,} are in a work area or bin "
                 "that isn't a Sage X3 location. They're on the 'In A001 to move' tab, with what Access says."):
        ws.append([text])
    ws.append([])
    ws.append(["Where it goes", "Lines", "Quantity", "Value in pounds"])
    h = ws.max_row
    for k in sorted(tot, key=lambda k: (k == "Total", -tot[k][0])):
        ws.append([k, tot[k][0], round(tot[k][1], 2), round(tot[k][2], 2)])
    for r in ws.iter_rows(min_row=h + 1, min_col=2, max_col=4):
        for c in r:
            c.number_format = "#,##0" if c.column == 2 else "#,##0.00"
    for r in (1, h, ws.max_row):
        for c in ws[r]:
            c.font = Font(bold=True, size=13 if r == 1 else 11)
    for c in ws[h]:
        c.fill = GREY
    for L, w in zip("ABCD", (32, 10, 18, 20)):
        ws.column_dimensions[L].width = w
    for title, rows, top in (("Data with Headings", [[str(v or "") for v in data[0]], [str(v or "") for v in data[1]]] + lines, 2),
                             ("In A001 to move", [["Line in the file", "Product", "Quantity", "Unit", "Unit cost, £", "Value, £", "Access warehouse", "Access bin (blank = none)"]] + move, 1)):
        s = new.create_sheet(title)
        for r in rows:
            s.append(list(r))
        for n in range(1, top + 1):
            for c in s[n]:
                c.font, c.fill, c.alignment = Font(bold=True), GREY, Alignment(wrap_text=True, vertical="top")
        for i, c in enumerate(s[1]):
            s.column_dimensions[c.column_letter].width = min(32, max(11, max(len(str(r[i] or "")) for r in rows[:300]) + 2))
        s.freeze_panes, s.auto_filter.ref = f"A{top + 1}", f"A{top}:{s.cell(1, len(rows[0])).column_letter}{len(rows)}"
    (out / f"{stem}_SDI.txt").write_bytes(raw)
    new.save(out / f"{stem}_SDI.xlsx")
    return tot, len(move), nobin


def check_costs(folder, products, standards, costs):
    """Two Access products can share one Sage X3 code. Stop if stock has the cost of the one that doesn't hold it (1 Jan: £289,698)."""
    stock = holder.semis(Path(folder) / f"{holder.STEM}.txt")
    fix, _ = holder.find(stock, holder.tabs(products), holder.tabs(standards), holder.semis(costs))
    bad = holder.unfixed(stock, fix)
    if bad:
        raise SystemExit(f"STOP: {len(bad)} products carry another product's cost ({', '.join(bad[:5])}). Run stock_holder_costs.py first")
    return len(fix)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run_out")
    ap.add_argument("--out", required=True)
    ap.add_argument("--stock", default="", metavar="extract_transactions.txt", help="opening stock only, checked lot by lot against this extract")
    ap.add_argument("--left-out", action="append", default=[], metavar="PRODUCT", help="a service left out of stock by stock_holder_costs.py")
    for x in ("products", "standards", "costs"):
        ap.add_argument(f"--{x}", default="", help="needed with --stock: checks each product has its own cost")
    a = ap.parse_args(argv)
    if a.stock and not (a.products and a.standards and a.costs):
        ap.error("--stock also needs --products, --standards and --costs, to check each product has its own cost")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if a.stock:
        fixed = check_costs(a.run_out, a.products, a.standards, a.costs)
        print(f"each product has its own cost ({fixed} shared codes repriced)")
        tot, n, nobin = build_stock(Path(a.run_out), out, a.stock, a.left_out)
        for k, (c, q, v) in tot.items():
            print(f"{k}: {c:,} lines, {q:,.2f}, {v:,.2f} in pounds")
        print(f"in A001: {n:,}, of which no bin in Access: {nobin:,}")
        return
    for stem in LEDGERS:
        name, n, total, first = build(stem, Path(a.run_out), out)
        print(f"{name}: {n:,} lines, {total:,.2f} in pounds, {first} accounts to load first")


if __name__ == "__main__":
    sys.exit(main())
