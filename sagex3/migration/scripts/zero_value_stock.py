"""Stock lots with no value in Access: one workbook for Operations to check and Finance to decide, every build (SCRUM-391).

    python zero_value_stock.py <run folder> <set folder>          (regenerate.py step 3f)

Finance (James to Claire, 9 Dec): "421 stock lots across 267 products have no cost in Access. Should they go into Sage
at zero, to match Access, or at standard cost?" Charlotte (10 Dec): "send this list to Simon ... all I can think is that
they are CO stock, so need him to double check beforehand."

What it reads (no new extract):
  <run>/extract/extract_transactions.txt   SMR grid: every Access stock lot as the load takes it (product, quantity, full
                                           cost each = material + labour + overhead + other, supplier lot, bin,
                                           warehouse). A lot with cost 0 is "zero value".
  <run>/extract/extract_products.txt       ITEM (description, category, unit) and USE (open order lines, last sale /
                                           purchase / works order, Access costs, last purchase price)
  <run>/out/YITC_product_costs_MAPPED.txt  the standard cost the build gives each product (else the set's YITC file):
                                           what the lot would be worth "at standard cost"

Writes <set>/7_zero_value_stock/Zero_value_stock_<cut-off>.xlsx - stays out of git (product names can carry customers):
  Read me      the question, what each column means, what to fill in
  Summary      lots, products, quantity; split by "code ends in CO" (customer-owned in SDI's naming), by product
               category and by warehouse; the value at standard cost where one exists
  By product   one row per product, with yellow columns for Operations: customer-owned? / still here? / cost to use
  Lots         every lot: warehouse, bin, quantity, supplier lot

Read-only on Access and Sage X3. The load is unchanged until Finance decides.
"""
import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "rebuild"))
from common import read_grids  # noqa: E402

HEAD = PatternFill("solid", fgColor="1F4E78")
AMBER = PatternFill("solid", fgColor="FFF2CC")
GREY = PatternFill("solid", fgColor="F2F2F2")


def norm(c):
    """The load's product code rule (vw_SMR_V2's ITMREF): no spaces / & / brackets, '.' -> '-', upper case."""
    return (str(c or "").strip().replace("\xa0", "").replace(" ", "").replace("&", "").replace("(", "")
            .replace(")", "").replace(".", "-").upper())


def num(x):
    try:
        return float(str(x).strip() or 0)
    except ValueError:
        return 0.0


def day(x):
    s = str(x or "").strip()
    return f"{s[6:8]}/{s[4:6]}/{s[:4]}" if len(s) == 8 and s.isdigit() and s != "19000101" else ""


def costs(run, set_dir):
    p = run / "out" / "YITC_product_costs_MAPPED.txt"
    if not p.exists():
        p = next(iter(sorted(set_dir.rglob("*YITC*.txt"))), None)
    out = {}
    if p:
        for line in p.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            f = line.split(";")
            if len(f) > 9 and f[0] == "I":
                out[norm(f[2])] = (num(f[9]), f[12].strip() if len(f) > 12 else "")
    return out, p


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run")
    ap.add_argument("set")
    a = ap.parse_args()
    run, set_dir = Path(a.run), Path(a.set)
    tx, _ = read_grids(run / "extract" / "extract_transactions.txt")
    pr, _ = read_grids(run / "extract" / "extract_products.txt")
    as_at = next((r[1] for r in tx.get("CHECK", []) if r and r[0].strip() == "as at"), "")
    stamp = as_at[:10] or "extract"
    item = {norm(r[0]): r for r in pr.get("ITEM", [])}
    use = {norm(r[0]): r for r in pr.get("USE", [])}
    std, std_file = costs(run, set_dir)

    # SMR (label dropped): 7 product, 8 unit, 9 quantity, 12 full cost each, 15 supplier lot, 17 bin, 19 warehouse
    lots = [r for r in tx.get("SMR", []) if len(r) > 19 and num(r[12]) == 0 and num(r[9]) > 0]
    all_lots = len(tx.get("SMR", []))
    by = defaultdict(list)
    for r in lots:
        by[r[7]].append(r)

    def info(code):
        i, u = item.get(code), use.get(code)
        desc = " ".join(x for x in ((i[2] if i else ""), (i[4] if i and len(i) > 4 else "")) if x.strip()) \
            or (u[20] if u and len(u) > 20 else "")
        cat = i[1] if i else "(not in the product file)"
        cost, src = std.get(code, (0.0, ""))
        return dict(desc=desc.strip(), cat=cat, unit=(i[5] if i and len(i) > 5 else ""),
                    co="Yes" if code.endswith("CO") else "No", std=cost,
                    src=src or ("Access standard cost" if cost else "no cost anywhere in Access"),
                    so=int(num(u[3])) if u else 0, po=int(num(u[4])) if u else 0, wo=int(num(u[5])) if u else 0,
                    last_sale=day(u[6]) if u else "", last_buy=day(u[7]) if u else "", last_wo=day(u[8]) if u else "",
                    lpp=num(u[13]) if u else 0, lpp_ccy=(u[14].strip() if u else ""), lpp_day=day(u[15]) if u else "")

    prods = {c: info(c) for c in by}
    for c, rs in by.items():
        p = prods[c]
        p["lots"], p["qty"] = len(rs), sum(num(r[9]) for r in rs)
        p["value"] = round(p["qty"] * p["std"], 2)
        p["wh"] = ", ".join(sorted({r[19] or "(none)" for r in rs}))

    wb = Workbook()
    bold = Font(bold=True)

    def head(ws, cols, fills=None):
        ws.append([c for c, _ in cols])
        for i, (_, w) in enumerate(cols, 1):
            c = ws.cell(row=ws.max_row, column=i)
            c.font, c.alignment = Font(bold=True, color="FFFFFF"), Alignment(wrap_text=True, vertical="top")
            c.fill = HEAD
            ws.column_dimensions[get_column_letter(i)].width = w
        if fills:
            for i in fills:
                ws.cell(row=ws.max_row, column=i).fill = PatternFill("solid", fgColor="BF8F00")
        ws.freeze_panes = f"B{ws.max_row + 1}"      # a string: ws.cell() here would add an empty row

    n_co = sum(1 for p in prods.values() if p["co"] == "Yes")
    l_co = sum(p["lots"] for p in prods.values() if p["co"] == "Yes")
    with_std = [p for p in prods.values() if p["std"] > 0]
    rm = wb.active
    rm.title = "Read me"
    for line in (
            ["Stock with no value in Access - to check before it loads into Sage X3"],
            [f"Access stock as at {as_at or '?'}: {len(lots)} of {all_lots:,} stock lots, on {len(prods)} products, have "
             "no cost in Access (material, labour, overhead and other all zero)."],
            [],
            ["The question (Finance): load these lots into Sage X3 at zero, to match Access, or at a standard cost? "
             "Charlotte thinks most are customer-owned (CO) stock, which would stay at zero."],
            [f"What the data says: {n_co} of the {len(prods)} products ({l_co} of the {len(lots)} lots) have a code "
             "ending in CO, SDI's naming for customer-owned stock. The rest are SDI's own products with no cost "
             "recorded."],
            [f"If loaded at standard cost: {len(with_std)} products have a cost in the build (stock lot cost, last "
             f"purchase price or BOM roll-up), worth £{sum(p['value'] for p in with_std):,.2f} in all. The other "
             f"{len(prods) - len(with_std)} have no cost anywhere in Access and would load at zero either way."],
            [],
            ["What to fill in (By product sheet, yellow columns), one row per product:"],
            ["   Customer-owned?  Yes if it is the customer's stock held for them (stays at zero); No if it's SDI's."],
            ["   Still here?      Yes if the stock is physically there; No if it should be written off before go-live."],
            ["   Cost to use      For SDI's own stock only: the cost per unit to load, if not the standard cost shown."],
            ["   Notes            Anything Finance should know."],
            [],
            ["Columns: 'Code ends in CO' is read from the product code. 'Standard cost' is what the build gives the "
             "product (and where it comes from). 'Open SO / PO / WO' are open order lines and works orders in Access. "
             "'Lots' lists every lot with its warehouse and bin."],
            [f"Source: the build's Access extract ({run.name}); standard costs from {std_file.name if std_file else '-'}."],
    ):
        rm.append(line)
    rm["A1"].font = Font(bold=True, size=14)
    rm.column_dimensions["A"].width = 150
    for row in rm.iter_rows(min_row=2):
        row[0].alignment = Alignment(wrap_text=True, vertical="top")

    sm = wb.create_sheet("Summary")
    head(sm, [("", 46), ("Products", 11), ("Lots", 9), ("Quantity", 14), ("With a standard cost", 12),
              ("Value at standard cost (£)", 16)])
    sm.freeze_panes = None

    def block(title, key):
        sm.append([title])
        sm.cell(row=sm.max_row, column=1).font = bold
        groups = defaultdict(list)
        for c, p in prods.items():
            groups[key(c, p)].append(p)
        for g, ps in sorted(groups.items(), key=lambda kv: -sum(p["lots"] for p in kv[1])):
            sm.append([f"   {g}", len(ps), sum(p["lots"] for p in ps), round(sum(p["qty"] for p in ps), 2),
                       sum(1 for p in ps if p["std"] > 0), round(sum(p["value"] for p in ps), 2)])
        sm.append([])

    sm.append(["All", len(prods), len(lots), round(sum(p["qty"] for p in prods.values()), 2), len(with_std),
               round(sum(p["value"] for p in prods.values()), 2)])
    sm.cell(row=sm.max_row, column=1).font = bold
    sm.append([])
    block("Code ends in CO (customer-owned)", lambda c, p: "Yes - code ends in CO" if p["co"] == "Yes" else "No")
    block("Product category", lambda c, p: p["cat"])
    block("Warehouse (a product in several counts in each)", lambda c, p: p["wh"])
    for row in sm.iter_rows(min_row=2):
        for cell in row[5:6]:
            cell.number_format = "#,##0.00"

    bp = wb.create_sheet("By product")
    cols = [("Product", 20), ("Description", 44), ("Category", 9), ("Code ends in CO", 9), ("Lots", 6),
            ("Quantity", 11), ("Unit", 6), ("Warehouses", 12), ("Standard cost (£ each)", 11),
            ("Where the cost comes from", 26), ("Value at standard (£)", 12), ("Last purchase price", 10),
            ("Currency", 8), ("Last priced purchase", 11), ("Last sale", 11), ("Last purchase", 11),
            ("Last works order", 11), ("Open SO lines", 8), ("Open PO lines", 8), ("Open WOs", 8),
            ("Customer-owned? (Y/N)", 12), ("Still here? (Y/N)", 11), ("Cost to use (£ each)", 11), ("Notes", 40)]
    head(bp, cols, fills=range(len(cols) - 3, len(cols) + 1))
    for c in sorted(prods, key=lambda c: (prods[c]["co"] != "Yes", c)):
        p = prods[c]
        bp.append([c, p["desc"], p["cat"], p["co"], p["lots"], round(p["qty"], 3), p["unit"], p["wh"],
                   round(p["std"], 5) if p["std"] else 0, p["src"], p["value"], round(p["lpp"], 5) if p["lpp"] else "",
                   p["lpp_ccy"], p["lpp_day"], p["last_sale"], p["last_buy"], p["last_wo"], p["so"], p["po"], p["wo"],
                   "", "", "", ""])
        r = bp.max_row
        for i in range(len(cols) - 3, len(cols) + 1):
            bp.cell(row=r, column=i).fill = AMBER
        if p["co"] == "Yes":
            bp.cell(row=r, column=4).font = bold
        bp.cell(row=r, column=11).number_format = "#,##0.00"
    bp.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{bp.max_row}"

    ls = wb.create_sheet("Lots")
    head(ls, [("Product", 20), ("Description", 40), ("Code ends in CO", 9), ("Warehouse", 10), ("Bin", 10),
              ("Quantity", 11), ("Unit", 6), ("Supplier lot / reference", 22), ("Standard cost (£ each)", 11),
              ("Value at standard (£)", 12)])
    for r in sorted(lots, key=lambda r: (not r[7].endswith("CO"), r[7], r[19], r[17])):
        p = prods[r[7]]
        ls.append([r[7], p["desc"], p["co"], r[19], r[17], round(num(r[9]), 3), r[8], r[15],
                   round(p["std"], 5) if p["std"] else 0, round(num(r[9]) * p["std"], 2)])
    ls.auto_filter.ref = f"A1:J{ls.max_row}"

    out = set_dir / "7_zero_value_stock"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"Zero_value_stock_{stamp}.xlsx"
    wb.save(path)
    print(f"Zero-value stock: {len(lots)} lots on {len(prods)} products ({l_co} lots / {n_co} products with a code "
          f"ending in CO); {len(with_std)} products have a standard cost, worth GBP "
          f"{sum(p['value'] for p in with_std):,.2f}.\n-> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
