"""One workbook for the go-live set: every tab Acuity needs, in place of eight separate workbooks (21 Dec 2026, SCRUM-414).

James Gray, 21 Dec: "why are there so many files.. this is completely unworkable..". So the set goes out as two
attachments: the zip of load files and this one workbook. It copies the tabs (values and their styling, including the
stock highlights) from the workbooks build_golive_set.py writes, and writes one Read me in front: the load files with
their line counts, then each source workbook's own explanation under its own heading. Nothing is recalculated here,
so the figures are exactly the build's.

Usage: combine_golive_workbooks.py SET_FOLDER OUT.xlsx [--per-quantity "Cost per quantity above 1 - to confirm.xlsx"]
"""
import argparse
import datetime as dt
import sys
from collections import Counter
from copy import copy
from pathlib import Path

from openpyxl import Workbook, load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workbook_style import page_setup, style_readme  # noqa: E402

# (source workbook, its tab, tab name here, what the tab is for)
TABS = [
    ("SDI_stock_take-on.xlsx", "Totals", "Stock totals",
     "Stock by category: as built from Access and as in YA004SMR_SDI.txt, and the lines at £0."),
    ("SDI_stock_take-on.xlsx", "Stock lines", "Stock lines",
     "Every line of YA004SMR_SDI.txt, with how it is priced. Amber = customer-owned, red = £0 but Sage X3 posts "
     "a standard, grey = £0 with no standard."),
    ("SDI_stock_take-on.xlsx", "Customer-owned", "Customer-owned stock",
     "Every customer-owned stock line: with the value it carries in this set and why."),
    ("SDI_stock_take-on.xlsx", "Other lines at £0", "Other lines at £0",
     "Every other stock line at £0, and the standard Sage X3 posts where there is one."),
    ("SDI_standard_material_cost.xlsx", "Every product", "Material cost",
     "The material cost of every product and where it came from (James Ryan's field first)."),
    ("SDI_standard_material_cost.xlsx", "No value in the field", "No value in James's field",
     "Products with nothing in James Ryan's field, and what was used instead."),
    ("SDI_costs_at_zero.xlsx", "Costs at £0", "Costs at £0",
     "Every product at £0 in the cost file, any other figure Access holds, and what the stock would be worth at it."),
    ("SDI_costs_at_zero.xlsx", "Customer-owned prices", "Customer-owned prices",
     "Customer-owned products with a price in Access, and those whose price has been removed since the last set."),
    ("SDI_labour_and_manufacturing.xlsx", "Made products", "Made products",
     "Every made product (FGML): material, labour and manufacturing, the standard, and where the labour came from."),
    ("Access work-station rates for Sage X3 work centres.xlsx", "Rates", "Work centre rates",
     "Access's rate per work station, by Sage X3 work centre."),
    ("SDI_check_of_go-live_master_data.xlsx", "Every finding", "Issues to fix",
     "Every issue found in the load files. Loaded as they are (nothing held back); each needs fixing in Access."),
    ("SDI_long_product_names.xlsx", "Names over 3 x 30", "Names over 3 x 30",
     "Product names that Sage X3's three 30-character descriptions can't hold, with the part that is cut off."),
    ("YITC2_SDI_mapping.xlsx", "Mapping", "YITC2 mapping",
     "Acuity's 14 cost fields: the guide's note, what SDI puts in, and where it comes from."),
    ("YITC2_SDI_mapping.xlsx", "Made, no labour", "Made, no labour",
     "Made products with nothing, or under 1p, in Labour Cost. Those in stock come first."),
    ("SDI_changes_to_go-live_master_data.xlsx", "Products", "Customer-owned products",
     "Every customer-owned product (Access type CO, CO MTC, CO GM): FGSL, James Ryan's price where Access has one, else £0; no BOM or route."),
    ("SDI_changes_to_go-live_master_data.xlsx", "Every change", "Placeholder routes",
     "Each placeholder (clear-down, 99,999-minute) operation, set to 0 time so it adds no labour."),
    ("SDI_compared_with_Acuity_files.xlsx", "Products", "Vs Acuity - products",
     "Products only in Acuity's export or only in the Access build."),
    ("SDI_compared_with_Acuity_files.xlsx", "Category", "Vs Acuity - categories",
     "Products whose category differs between Acuity's export and the Access build."),
    ("SDI_data_sources_in_Access.xlsx", "Where the data comes from", "Where the data comes from",
     "The Access tables and views behind each figure, and the logic."),
]
PER_QTY = ("In the go-live load", "Cost per quantity above 1",
           "Products whose cost in James Ryan's field is per more than one unit, and the per-unit cost used.")

# each source Read me goes in under this heading; its own TABS list is dropped (the tab names here differ)
READMES = [
    ("SDI_stock_take-on.xlsx", "STOCK TAKE-ON (YA004SMR_SDI.txt)"),
    ("SDI_labour_and_manufacturing.xlsx", "LABOUR AND MANUFACTURING ON MADE PRODUCTS"),
    ("SDI_standard_material_cost.xlsx", "MATERIAL COST (JAMES RYAN'S FIELD)"),
]
SUMMARIES = [
    ("SDI_check_of_go-live_master_data.xlsx", "Summary", "ISSUES FOUND IN THE LOAD FILES (tab 'Issues to fix')"),
    ("SDI_compared_with_Acuity_files.xlsx", "Summary", "COMPARED WITH ACUITY'S EXPORT OF 16 DECEMBER"),
    ("SDI_changes_since_previous_set.xlsx", "Summary", "CHANGED SINCE THE PREVIOUS SET"),
]


def copy_tab(src, dst, seen={}):
    # 22 Dec: a style is copied once per source workbook and reused, not once per cell (150 s -> about 40 s)
    for row in src.iter_rows():
        for c in row:
            if c.value is None and not c.has_style:
                continue
            d = dst.cell(row=c.row, column=c.column, value=c.value)
            k = (id(src.parent), tuple(c._style)) if c.has_style else None
            if k in seen:
                d._style = copy(seen[k])
            elif c.has_style:
                d.font, d.fill, d.border = copy(c.font), copy(c.fill), copy(c.border)
                d.alignment, d.number_format, d.protection = copy(c.alignment), c.number_format, copy(c.protection)
                seen[k] = copy(d._style)
    for k, cd in src.column_dimensions.items():
        dst.column_dimensions[k].width = cd.width
        dst.column_dimensions[k].hidden = cd.hidden
    for k, rd in src.row_dimensions.items():
        if rd.height:
            dst.row_dimensions[k].height = rd.height
    dst.freeze_panes = src.freeze_panes
    if src.auto_filter.ref:
        dst.auto_filter.ref = src.auto_filter.ref
    dst.sheet_view.showGridLines = src.sheet_view.showGridLines
    page_setup(dst, True)


def lines(p):
    return [x.split(";") for x in p.read_text(encoding="cp850").splitlines() if x.strip()] if p.exists() else []


def money(v):
    return f"£{v:,.2f}"


def load_file_rows(folder):
    rows = []
    for name in sorted(folder.glob("ZSDIITM*_SDI.txt")):
        f = lines(name)
        c = Counter(x[0] for x in f)
        rows.append((name.name, f"Products: {len(f):,} lines ("
                     + ", ".join(f"{k} {v:,}" for k, v in sorted(c.items())) + ")."))
    f = lines(folder / "YA004BOMP_SDI.txt")
    if f:
        rows.append(("YA004BOMP_SDI.txt", f"BOMs: {len(f):,} lines on {len({x[0] for x in f}):,} products."))
    p = folder / "ZSDIROU2_SDI.txt"
    if p.exists():          # 11 fields per operation, CR/LF after each (28 Dec); older sets run together
        t = p.read_bytes().decode("cp850").replace("\r\n", ";").split(";")[:-1]
        ops = [t[i:i + 11] for i in range(0, len(t), 11)]
        rows.append(("ZSDIROU2_SDI.txt", f"Routes: {len(ops):,} operations on {len({o[0] for o in ops}):,} products."))
    f = lines(folder / "YITC2_SDI.txt")
    if f:                   # 22 Dec: Acuity's YITC2 - labour in its own column (yitc2.py)
        yrs = Counter(x[8] for x in f if len(x) > 8)
        lab = sum(1 for x in f if len(x) > 10 and float(x[10] or 0) > 0)
        rows.append(("YITC2_SDI.txt", f"Standard costs: {len(f):,} lines, one per product per cost year "
                     f"({', '.join(f'year {k}: {v:,}' for k, v in sorted(yrs.items()))}). Material Cost holds the "
                     f"material; Labour Cost holds labour and manufacturing on made products ({lab:,} lines)."))
    f = lines(folder / "YA004SMR_SDI.txt")
    if f:
        val = sum(float(x[11] or 0) * float(x[12] or 0) for x in f if len(x) > 12)
        rows.append(("YA004SMR_SDI.txt", f"Stock take-on: {len(f):,} lines, {money(val)}."))
    return rows


def readme_rows(path, heading):
    """A source Read me's rows under a heading, without its title, 'Generated by' line or TABS section."""
    ws = load_workbook(path, read_only=True)["Read me"]
    out, skip = [(heading,)], False
    for i, r in enumerate(ws.iter_rows(values_only=True)):
        vals = [x for x in r[:2]]
        a = str(vals[0] or "").strip()
        if i == 0 or a.startswith("Generated by"):
            continue
        if a and vals[1:2] in ([None], [""], []) and a.split("(")[0].strip() == a.split("(")[0].strip().upper() \
                and len(a) > 3:
            skip = a.split("(")[0].strip() == "TABS"
            if not skip:
                out.append((f"{heading.split(' (')[0]}: {a}" if a != heading else a,))
            continue
        if skip or not any(v not in (None, "") for v in vals):
            continue
        out.append(tuple(v for v in vals))
    return out


def summary_rows(path, tab, heading):
    ws = load_workbook(path, read_only=True)[tab]
    rows = [r for r in ws.iter_rows(values_only=True)]
    out = [(heading,)]
    for r in rows[1:]:
        vals = [x for x in r if x not in (None, "")]
        if not vals or str(vals[0]).startswith(("Previous set", "New set", "Acuity's set", "SDI's (Access) set")):
            continue
        if len(vals) == 2:
            out.append((str(vals[0]).strip(), vals[1]))
        else:
            out.append((" - ".join(str(v) for v in vals[:-2]), f"{vals[-2]} lines, {vals[-1]} products"))
    return out


def combine(folder, out, per_quantity=None, title=None, rename=None, note=None):
    folder, out = Path(folder), Path(out)
    wb = Workbook()
    rm = wb.active
    rm.title = "Read me"
    rows = [(title or "SDI go-live master data: everything in one workbook",),
            *([(note,)] if note else []),
            (f"Built from Access Supply Chain on {dt.date.today():%d %b %Y} by scripts/build_golive_set.py and "
             "combined by scripts/combine_golive_workbooks.py. Nothing is edited by hand: the same command on a fresh "
             "Access extract rebuilds every file and every figure here.",),
            (),
            ("THE LOAD FILES (in the zip)",)] + load_file_rows(folder) + [(), ("THE TABS IN THIS WORKBOOK",)]
    made, opened = [], {}                       # each source workbook is opened once (22 Dec: it was once per tab)
    for book, tab, name, what in TABS:
        p = folder / book
        if not p.exists():
            continue
        if book not in opened:
            opened[book] = load_workbook(p)
        src = opened[book]
        if tab not in src.sheetnames:
            continue
        copy_tab(src[tab], wb.create_sheet(name))
        made.append((name, what))
    if per_quantity and Path(per_quantity).exists():
        src = load_workbook(per_quantity)
        if PER_QTY[0] in src.sheetnames:
            copy_tab(src[PER_QTY[0]], wb.create_sheet(PER_QTY[1]))
            made.append(PER_QTY[1:])
    rows += made
    renames = {old: new for book, old, new, _ in TABS if old != new} | (rename or {})
    for book, tab, heading in SUMMARIES:
        if (folder / book).exists():
            rows += [()] + summary_rows(folder / book, tab, heading)
    for book, heading in READMES:
        if (folder / book).exists():
            rows += [()] + readme_rows(folder / book, heading)
    if per_quantity and Path(per_quantity).exists():
        rows += [()] + readme_rows(per_quantity, "COST PER QUANTITY ABOVE 1")
    for r in rows:
        vals = []
        for v in r:
            if isinstance(v, str):
                for old, new in renames.items():
                    v = v.replace(f"'{old}'", f"'{new}'")
            vals.append(v)
        rm.append(vals)
    style_readme(rm)
    page_setup(rm, False)
    for ws in wb.worksheets:
        ws.sheet_view.tabSelected = ws.title == "Read me"
    wb.active = 0
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return [t for t, _ in made]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", help="the set folder build_golive_set.py wrote (--out)")
    ap.add_argument("out", help="the one workbook to write")
    ap.add_argument("--per-quantity", help="'Cost per quantity above 1 - to confirm.xlsx'")
    ap.add_argument("--title")
    ap.add_argument("--note", help="what this set is, shown under the title (extract date, stock date, exceptions)")
    a = ap.parse_args(argv)
    tabs = combine(a.folder, a.out, a.per_quantity, a.title, note=a.note)
    print(f"{Path(a.out).name}: Read me + {len(tabs)} tabs: {', '.join(tabs)}")


if __name__ == "__main__":
    main()
