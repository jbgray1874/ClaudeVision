"""One command: SDI's go-live master data set, built from Access, zipped, with every workbook (18 Dec 2026, SCRUM-414).

21 Dec (James): Access is the source of every file; Acuity is a vendor, not the baseline. By default (--base access)
the product, BOM, route and cost rows are our own build from the Access extract (--run: rebuild/run.py's out files),
written in the Sage X3 import layouts Acuity loads (ZSDIITM, YA004BOMP, ZSDIROU2, YITC); Acuity's files (--acuity-set),
if given, are only checked for layout and compared with ours (SDI_compared_with_Acuity_files.xlsx). --base acuity
reproduces the set sent on 21 Dec (Acuity's export of SDI Mig, amended). Nothing is edited by hand (golden rule 1g);
every step is one of the scripts below, run in this order:
  0. base (--base access)           our run's four load files in the import layouts: ZSDIITM, YA004BOMP (= our
                                    YA00408BOM), ZSDIROU2 (CR/LF after every record, 28 Dec), YITC (2026 line per
                                    product ensured; step 2 adds 2027)
  1. amend_acuity_set.py            customer-owned -> FGSL / no BOM / no route / £0; placeholder routes zero-timed;
                                    inflated placeholder costs replaced; missing products added (ZSDIITM_ADD);
                                    route codes held nowhere removed
  2. apply_standard_material_cost.py James Ryan's "Standard material/purchase cost" on every cost line (2026 + 2027)
  3. add_labour_and_manufacturing.py made products: + Access's own labour (lots in stock) or route x Access's
                                    work-station rates (not in stock); placeholder routes add nothing
  4. check_acuity_set.py            read-only integrity check
  5. workbooks                      Access work-station rates for Sage X3 work centres; cost per quantity above 1;
                                    where the data comes from in Access
  5b. stock (with --stock)          stock_from_golive_set.py: the stock take-on (YA004SMR_SDI.txt + SDI_stock_take-on.xlsx)
                                    priced by this set's rules - the value Sage X3 posts, line for line
  6. compare (with --previous-set)  compare_golive_sets.py: what changed since the set last sent, product by product
                                    (standard costs, categories, products, BOMs, routes) -> SDI_changes_since_previous_set.xlsx
  7. style + zip                    every workbook in the house style (workbook_style.py), then the two files
                                    to send: <set name>_SDI.zip (load files only) and <set name>_SDI.xlsx, ONE
                                    workbook with every tab (combine_golive_workbooks.py, 21 Dec)

Re-runs (21 Dec): James Ryan and Simon change stock, costs and routes in Access before cut-over. A re-run is the same
queries and this same command on a fresh extract - the logic doesn't change, only Access's data. Pass the zip sent
last time as --previous-set so every difference is listed. What reaches the files: the "Standard material/purchase
cost" field, quantities, routes and work-station rates, the customer-owned flag. A lot's own cost reaches the stock
file only where that product's field is empty (the field wins).

Inputs:
  --base B           access (default): the rows come from --run; acuity: from --acuity-set (the 21 Dec way)
  --acuity-set DIR   Acuity's set (ZSDIITM.txt, YA004BOMP.txt, ZSDIROU2.txt, YITC.txt, ...): with --base access only
                     for the layout check and the comparison; required with --base acuity
  --run DIR          a fresh regenerate run (extract/extract_products.txt, out/YITC_product_costs_MAPPED.txt,
                     out/ZSDIITM_products_MAPPED.txt, out/YA00408BOM_boms_MAPPED.txt, out/ZSDIROU2_routes_MAPPED.txt;
                     out/YA004SMR_guide_MAPPED_clean_run.xlsx if present). Build it with --cost-year 2027 and, to keep
                     the products SDI Mig already holds whatever their activity, --loaded <SDI Mig's product file>
  --x3-products CSV  products held in SDI Mig (the products pull)
  --sql DIR          the outputs (SSMS, Results To File) of, by file name:
                       customer_owned_parts.txt        sql/customer_owned_parts.sql
                       standard_material_cost.txt      sql/standard_material_cost.sql
                       access_lot_labour.txt           sql/access_lot_labour.sql
                       access_work_station_rates.txt   sql/access_work_station_rates.sql
  --out DIR          new, empty folder for the amended set (the zip is written beside it)
  --previous-set Z   optional: the zip (or folder) sent last time; adds SDI_changes_since_previous_set.xlsx
  --stock F          optional: the stock lines built from Access (YA004SMR .txt, or a workbook tab - --stock-sheet);
                     adds the stock take-on file priced by this set (--stock-date yyyymmdd, the posted date)

Usage: build_golive_set.py --run R --x3-products P.csv --sql Q --out O [--acuity-set A] [--base access|acuity]
       [--suffix _SDI] [--previous-set Z] [--set-name N]
"""
import argparse
import csv
import subprocess
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SQL_FILES = ("customer_owned_parts.txt", "standard_material_cost.txt", "access_lot_labour.txt",
             "access_work_station_rates.txt")

SOURCES = [   # Area, What, Access table / view, Fields, Logic, Query / script
    ("Products and categories", "One Sage X3 product per Access part (ZSDIITM)",
     "ASC_PMA_TBL (part master), STK_STOCK, ASC_LOT_TBL, order tables", "part code, descriptions, units, activity",
     "Access part codes become Sage X3 codes by the build's one rule (rebuild/common.py).",
     "rebuild/sql/extract_products.sql; rebuild/products.py"),
    ("Customer-owned flag", "Which parts are customer-owned", "ASC_PMA_TBL", "PMA_OTHER_FIELD = CO, CO MTC or CO GM",
     "Customer-owned: category FGSL, no BOM, no route, cost £0, stock £0 (agreed with Acuity, 17 Dec). If James Ryan / "
     "Simon decide some of it carries a value, one rule in the stock build changes: those lines keep their price "
     "(FGSL is valued at the line price, so the product files don't change).",
     "sql/customer_owned_parts.sql; scripts/amend_acuity_set.py"),
    ("BOMs", "Parent, component, quantity per unit (YA004BOMP)", "ASC_BOM_TBL (product extract, BOM grid)",
     "parent, component, quantity", "Every line of a migrated parent. Customer-owned parents removed; a customer-owned "
     "component stays at £0.", "rebuild/sql/extract_products.sql; rebuild/boms.py"),
    ("Routes", "Operations, work centre, set-up and run times (ZSDIROU2)", "ASC_PLN_TBL (via migration.vw_ROU)",
     "PLN_PART_ONLY, PLN_OP, PLN_WORK_CENTRE, PLN_WORK_STATION, PLN_SET_UP_TIME (min per batch), PLN_RUN_TIME "
     "(min per PLN_PER units)",
     "Access work centres mapped to Sage X3 work centres (rebuild/work_centres.csv). Placeholder routes ('route to "
     "clear down', 99,999.999 min) kept with no time.", "rebuild/sql/extract_routes.sql; rebuild/routes.py"),
    ("Material cost", "James Ryan's 'Standard material/purchase cost' (Item Maintenance, page 2, first cost box)",
     "ASC_PMA_TBL", "PMA_COST_MAT / PMA_COST_MAT_PER (when PER > 1)",
     "On every cost line (2026 and 2027): Material Cost = Material Cost Level, quantity 100. Customer-owned £0. Field "
     "empty: the build's next Access source - the average lot cost, the last purchase price, the BOM material "
     "roll-up (rebuild/costs.py).", "sql/standard_material_cost.sql; scripts/apply_standard_material_cost.py"),
    ("Labour on the part", "Checked: Access holds none", "ASC_PMA_TBL",
     "PMA_AV_LABOUR (rolled-up), PMA_AV_THIS_LABOUR (this level)", "0, so Access's standard holds no labour.",
     "sql/made_labour_check.sql"),
    ("Costs on stock lots", "Material and labour held per lot", "ASC_LOT_TBL",
     "LOT_PHYSICAL, LOT_COST_EACH, LOT_LAB_COST_EACH, LOT_OHD_COST_EA, LOT_OTHER_COST_EA",
     "The lots hold material and almost no labour; overhead and other are 0.", "sql/made_labour_per_unit.sql"),
    ("Labour on the month-end stock report", "Access's own labour calculation",
     "Views UDEF_LOT_LABOUR_COST_DETAIL and UDEF_LOT_LABOUR_COST_SUMMARY, over UDEF_ASC_V_BOM_EXPLOSION_VIEW, "
     "ASC_LOT_TBL, ASC_PLN_TBL, ASC_WCS_TBL",
     "BOM explosion: MasterPart, OwnedPart, QuantityUsed, BoMLevel; routes as above; WCS_COST",
     "Per lot, every operation of every item in its BOM at every level: set-up = PLN_SET_UP_TIME/60 x WCS_COST; run = "
     "(PLN_RUN_TIME/PLN_PER) x QuantityUsed x LOT_PHYSICAL/60 x WCS_COST; labour = set-up + run. Set-up is charged in "
     "full to each lot.", "sql/access_lot_labour.sql"),
    ("Work-station rates", "Cost per hour per work centre / station", "ASC_WCS_TBL", "WCS_WC, WCS_WS, WCS_COST",
     "Mapped to Sage X3 work centres; where several feed one, the busiest one's rate.",
     "sql/access_work_station_rates.sql"),
    ("Labour in the made-product standard", "Material + labour per made product (FGML)",
     "The labour views and rates above", "",
     "In stock: Access's labour / quantity over its lots. Not in stock: route time x work-station rate, set-up over "
     "100, rolled up through made and phantom components. Placeholder route: no labour. Nothing in James Ryan's field: "
     "the labour goes on the build's material cost the same way.", "scripts/add_labour_and_manufacturing.py"),
    ("Stock file (YA004SMR)", "One line per lot in stock", "ASC_LOT_TBL",
     "LOT_PHYSICAL > 0; lot price = LOT_COST_EACH + LOT_LAB_COST_EACH + LOT_OHD_COST_EA + LOT_OTHER_COST_EA",
     "Price order: lot price; Simon's decisions for £0 lots; James Ryan's material figure where his field has a value "
     "(empty or 0: the lot price stays); made products (FGML) at the go-live standard, James Ryan's material + labour, "
     "the same figure Sage X3 posts; customer-owned £0. Raw materials (RAWML) and bought-in (FGSL) carry material "
     "only. Lines at £0 in Access with nothing in his field stay at £0 until a value is set in Access.",
     "scripts/run_transactions.py (from an extract); scripts/stock_from_golive_set.py (reprices an existing file)"),
    ("General ledger", "Stock balances for Finance's cut-over journal", "Access nominal ledger",
     "139000 Receipt of Stock, 132100 WIP (labour in stock), 132000 WIP (works orders), 132200 WIP China",
     "Labour reaches the GL only through the monthly 'Stock Movement - Labour' journal.",
     "sql/access_stock_gl_balances.sql"),
]


def run(step, args):
    print(f"== {step}")
    r = subprocess.run([sys.executable, "-I", str(HERE / args[0])] + [str(a) for a in args[1:]],
                       capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip().splitlines()
    for ln in out[-3:]:
        print("   " + ln[:240])
    if r.returncode:
        raise SystemExit(f"STOP: {step} failed (exit {r.returncode})")


def tsv_rows(path, grid):
    for ln in Path(path).read_bytes().decode("utf-8", errors="replace").replace("\r", "").splitlines():
        f = [x.strip() for x in ln.split("\t")]
        if f and f[0] == grid:
            yield f


def rates_workbook(out, wcs_txt, labour_xlsx):
    used = {}
    for r in load_workbook(labour_xlsx, read_only=True)["Work centre rates"].iter_rows(min_row=2, values_only=True):
        if r and r[0]:
            used[str(r[0])] = (r[1], str(r[2]))
    mp = {r["access_work_centre"]: r["x3_work_centre"] for r in csv.DictReader(open(HERE.parent / "rebuild" / "work_centres.csv"))}
    wcs = [f for f in tsv_rows(wcs_txt, "WCS") if len(f) >= 4]
    by_x3 = defaultdict(set)
    for f in wcs:
        if float(f[3] or 0) > 0:
            by_x3[mp.get(f[1], "")].add(float(f[3]))
    wb = Workbook()
    ws = wb.active
    ws.title = "Rates"
    ws.append(["Access work centre", "Access work station", "Access cost per hour (ASC_WCS_TBL)",
               "Route operations in Access", "Sage X3 work centre", "Rate the Sage X3 work centre should carry", "Note"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for f in wcs:
        wc, st, rate = f[1], f[2], float(f[3] or 0)
        ops = int(f[4]) if len(f) > 4 and f[4].isdigit() else None
        x3 = mp.get(wc, "")
        use = used.get(x3, (None, ""))
        note = []
        if not x3:
            note.append("no Sage X3 work centre in our mapping" + (" (not used on any route)" if ops == 0 else ""))
        if rate == 0:
            note.append("rate 0 (subcontract) - not used")
        if x3 and len(by_x3[x3]) > 1:
            note.append(f"Sage X3 {x3} is fed by several Access work centres with different rates; it takes the "
                        f"busiest one's ({use[1]})")
        ws.append([wc, st, rate, ops, x3, use[0], "; ".join(note)])
    for col, w in zip("ABCDEFG", (14, 14, 18, 14, 16, 20, 90)):
        ws.column_dimensions[col].width = w
    rm = wb.create_sheet("Read me")
    for t in ["Access's work-station rates (ASC_WCS_TBL.WCS_COST), read by sql/access_work_station_rates.sql.",
              "Access's month-end stock labour is set-up + run time x these rates, per lot, through every BOM level.",
              "For Sage X3's own costing to match after go-live, each Sage X3 work centre should carry the rate in column F."]:
        rm.append([t])
    rm.column_dimensions["A"].width = 120
    wb.save(out)


def per_quantity_workbook(out, cost_txt, smc_xlsx, stock_xlsx=None):
    rows = []
    for f in tsv_rows(cost_txt, "COST"):
        try:
            c, p = float(f[2]), float(f[3])
        except (IndexError, ValueError):
            continue
        if p > 1:
            rows.append((f[1], c, p))
    cat = {str(r[0]): r[1] for r in load_workbook(smc_xlsx, read_only=True)["Every product"].iter_rows(min_row=2, values_only=True) if r and r[0]}
    qty = defaultdict(float)
    if stock_xlsx and Path(stock_xlsx).exists():
        for r in load_workbook(stock_xlsx, read_only=True)["Data with Headings"].iter_rows(values_only=True):
            if r and len(r) > 12 and r[7]:
                try:
                    qty[str(r[7]).strip()] += float(r[9] or 0)
                except (TypeError, ValueError):
                    pass
    return write_per_quantity(out, [(code, cat.get(code, ""), c, p, qty.get(code, 0)) for code, c, p in rows])


def mis_keyed(cost, per):
    """'Per' equal to the cost's whole pounds (e.g. £28.75 per 28): looks like the cost typed into the 'per' box."""
    return per >= 2 and float(per).is_integer() and int(per) == int(cost)


def write_per_quantity(out, rows):
    """21 Dec (James Gray: the sheet must be clear and professional). rows: (Access part, category in the go-live
    set or '', cost as keyed, per, stock quantity). Read me, the parts in the load, then every part; house style."""
    rows = sorted(rows, key=lambda r: (not r[1], r[0]))
    load = [r for r in rows if r[1]]
    flag = [r for r in rows if mis_keyed(r[2], r[3])]
    flag_load = [r for r in load if mis_keyed(r[2], r[3])]
    held = [r for r in rows if r[4]]
    ex = next((r for r in flag_load if r[0] == "TUBE2833"), flag_load[0] if flag_load else None)
    wb = Workbook()
    rm = wb.active
    rm.title = "Read me"
    text = [
        ["Standard costs keyed per more than one unit: for James Ryan to confirm"],
        ["Generated by scripts/build_golive_set.py from Access (read-only). Nothing is edited by hand."],
        [],
        ["WHAT THIS IS"],
        ["The 'per' box", "In Access, the 'Standard material/purchase cost' can be keyed per a quantity: the 'per' box "
         "next to it (ASC_PMA_TBL.PMA_COST_MAT_PER). £10 per 4 means £2.50 each. The build divides the cost by 'per' "
         f"to get the cost per unit. These are the {len(rows):,} parts where 'per' is more than 1."],
        [],
        ["WHAT WE NOTICED"],
        ["Probable keying error", f"On {len(flag):,} of the {len(rows):,}, 'per' is the cost's whole pounds"
         + (f" (e.g. {ex[0]}: £{ex[2]:,.2f} per {ex[3]:g}, so £{ex[2] / ex[3]:,.2f} each)" if ex else "")
         + ". That looks like the cost typed into the 'per' box by mistake. If so, the cost per unit is the cost "
         "as keyed, not the divided figure. These rows are highlighted."],
        [],
        ["WHAT IT AFFECTS"],
        ["Stock take-on", "Nothing: none of these parts holds stock." if not held else
         f"{len(held):,} of these parts hold stock; see 'Stock value used'."],
        ["Standard costs (YITC_SDI)", f"{len(load):,} parts are in the go-live load ({len(flag_load):,} of them "
         "flagged). They go in at the divided cost until this is confirmed."],
        ["Not in the load", f"{len(rows) - len(load):,} parts are not in the go-live load, so nothing changes for them."],
        [],
        ["THE ASK"],
        ["James Ryan", "For each part, correct the 'per' box in Access (usually to 1) or confirm the quantity is "
         "right. The re-run then picks it up; nothing is changed by hand."],
        [],
        ["TABS"],
        ["In the go-live load", f"The {len(load):,} parts in the load: the ones that matter now."],
        ["All parts", f"All {len(rows):,}, the ones in the load first."],
    ]
    for r_i, t in enumerate(text, 1):
        for c_i, v in enumerate(t, 1):
            rm.cell(r_i, c_i, v)
    head = ["Access part", "In the go-live load", "Category", "Cost as keyed", "Per", "Cost per unit used (cost / per)",
            "Cost per unit if 'per' is 1", "'Per' = the cost's whole pounds", "Stock quantity", "Stock value used"]
    amber = PatternFill("solid", fgColor="FFE699")
    for title, rs in (("In the go-live load", load), ("All parts", rows)):
        ws = wb.create_sheet(title)
        ws.append(head)
        for code, cat_, c, p, q in rs:
            ws.append([code, "Yes" if cat_ else "No", cat_ or "", c, p, round(c / p, 5), c,
                       "Yes" if mis_keyed(c, p) else "No", q, round(c / p * q, 2)])
            if mis_keyed(c, p):
                for cell in ws[ws.max_row]:
                    cell.fill = amber
    wb.save(out)
    from workbook_style import style_workbook
    style_workbook(out)
    return len(rows)


def per_quantity_rows_from_workbook(path):
    """The rows of a cost-per-quantity workbook written before 21 Dec, to re-lay it out without the inputs."""
    rows = []
    for r in load_workbook(path, read_only=True).worksheets[0].iter_rows(min_row=2, values_only=True):
        if not r or not r[0] or str(r[0]).strip().lower() == "total" or r[2] is None:
            continue
        cat = r[1] if r[1] not in (None, "?") else ""
        rows.append((str(r[0]), cat, float(r[2]), float(r[3]), float(r[5] or 0)))
    return rows


def sources_workbook(out):
    wb = Workbook()
    rm = wb.active
    rm.title = "Read me"
    for t in ["Where the go-live costs and stock values come from in Access Supply Chain (SDILive).",
              "Every figure is read by a read-only query and turned into the Sage X3 files by a script; nothing is edited by hand.",
              "Each query is run again from a fresh Access extract at cut-over, so the files are regenerated, not patched."]:
        rm.append([t])
    rm.column_dimensions["A"].width = 120
    ws = wb.create_sheet("Where the data comes from")
    ws.append(["Area", "What", "Access table / view", "Fields", "Logic", "Query / script (SDI repository)"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in SOURCES:
        ws.append(list(r))
    for col, w in zip("ABCDEF", (24, 34, 42, 46, 80, 40)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(out)


BASE_FILES = {   # 21 Dec: import file -> (our run's out file, fields per record)
    "ZSDIITM": ("ZSDIITM_products_MAPPED.txt", 13),
    "YA004BOMP": ("YA00408BOM_boms_MAPPED.txt", 11),
    "ZSDIROU2": ("ZSDIROU2_routes_MAPPED.txt", 11),
    "YITC": ("YITC_product_costs_MAPPED.txt", 12),
}
CATEGORIES = {"FGML", "FGSL", "RAWML", "PHANT"}


def acuity_width(path, joined):
    """Fields per record in one of Acuity's files (ZSDIROU2 has no record separator: 11 fields per record)."""
    text = path.read_bytes().decode("latin-1")
    if joined and "\r\n" not in text:
        return 11 if len([t for t in text.split(";")]) % 11 in (0, 1) else None
    first = next((ln for ln in text.split("\r\n") if ln), "")
    return len(first.split(";"))


def base_from_run(rdir, base, acuity=None):
    """Step 0 (--base access): our run's four load files, written as the Sage X3 import files Acuity loads, into the
    new folder `base`. The rows are the build's, unchanged; only the file names and a 2026 cost line per product (the stock is posted on 31 Dec 2026) are
    added. Stops on a record with the wrong number of fields, an unknown category, or a layout that differs from
    Acuity's file of the same name."""
    base.mkdir(parents=True)
    counts = {}
    for name, (src, width) in BASE_FILES.items():
        text = (rdir / "out" / src).read_bytes().decode("latin-1")
        if "\n" in text.replace("\r\n", ""):
            raise SystemExit(f"STOP: {src} has a line break that isn't CRLF")
        recs = [ln.split(";") for ln in text.split("\r\n") if ln]
        bad = [i for i, r in enumerate(recs, 1) if len(r) != width]
        if bad:
            raise SystemExit(f"STOP: {src}: {len(bad)} line(s) without {width} fields (first: line {bad[0]})")
        if acuity and (acuity / f"{name}.txt").exists():
            w = acuity_width(acuity / f"{name}.txt", name == "ZSDIROU2")
            if w != width:
                raise SystemExit(f"STOP: Acuity's {name}.txt has {w} fields per record, our {src} {width} - layouts differ")
        if name == "ZSDIITM":
            odd = sorted({r[0] for r in recs} - CATEGORIES)
            if odd:
                raise SystemExit(f"STOP: {src}: unknown categories {odd}")
        if name == "YA004BOMP" and any(r[1] != "10" for r in recs):
            raise SystemExit(f"STOP: {src}: a BOM code other than 10 - not the layout Acuity loads")
        if name == "ZSDIROU2" and any(r[1] != "10" or r[2] != "S01A" for r in recs):
            raise SystemExit(f"STOP: {src}: route code / site not 10 / S01A - not the layout Acuity loads")
        if name == "YITC":
            if any(r[0] != "I" or r[1] != "S01A" for r in recs):
                raise SystemExit(f"STOP: {src}: not the YITC layout (I;S01A;...)")
            has26 = {r[2] for r in recs if r[8] == "3"}
            add = [["I", "S01A", r[2], r[3], r[4], "20260101", "20260101", "20261231", "3", r[9], r[10], r[11]]
                   for r in recs if r[2] not in has26]      # each line of a product with no 2026 line, as 2026
            recs = sorted(recs + add, key=lambda r: (r[2], r[8], r[4]))
            counts["YITC 2026 lines added"] = len(add)
        # 28 Dec (Ethan, Acuity): the routes need a CR/LF after every record like the other files. Until then ZSDIROU2 was
        # written as Acuity's own export of 16 Dec has it: records run together, each ending ';', no line breaks
        data = "\r\n".join(";".join(r) for r in recs) + "\r\n"
        (base / f"{name}.txt").write_bytes(data.encode("latin-1"))
        counts[name] = len(recs)
    return counts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--acuity-set", help="Acuity's files: layout check + comparison (--base access), or the base (--base acuity)")
    ap.add_argument("--base", choices=("access", "acuity"), default="access",
                    help="access (21 Dec, default): rows from our Access build; acuity: Acuity's export amended")
    ap.add_argument("--previous-extract", help="the extract_products.txt of the set sent last time: lists customer-owned "
                                               "prices changed since")
    ap.add_argument("--set-name", help="zip name (default SDI_go-live_master_data_<yyyymmdd>, or Acuity's folder name with --base acuity)")
    ap.add_argument("--run", required=True)
    ap.add_argument("--x3-products", required=True)
    ap.add_argument("--sql", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--suffix", default="_SDI")
    ap.add_argument("--previous-set", help="the zip (or folder) sent last time")
    ap.add_argument("--stock", help="stock lines built from Access: YA004SMR .txt or a workbook")
    ap.add_argument("--stock-sheet", default="Original SDI Data SMR")
    ap.add_argument("--stock-date", help="the stock's posted date, yyyymmdd (needed with --stock)")
    ap.add_argument("--customer-owned-at-zero", action="store_true",
                    help="22 Dec: customer-owned at £0 whatever James Ryan's field holds - only for a trial set that must match the figures already sent. Off for the live run")
    ap.add_argument("--note", help="what this set is, shown at the top of the workbook (extract date, stock date, exceptions)")
    ap.add_argument("--one-product-file", action="store_true",
                    help="22 Dec: Sage X3's products are cleared first (Marc's reload), so the zip has one whole ZSDIITM")
    ap.add_argument("--zero-at-standard", action="store_true",
                    help="stock: raw-material / bought-in lines at £0 take the set's standard (off by default, 21 Dec)")
    a = ap.parse_args(argv)
    if a.base == "acuity" and not a.acuity_set:
        raise SystemExit("STOP: --base acuity needs --acuity-set")
    acuity = Path(a.acuity_set) if a.acuity_set else None
    rdir, sql, out = Path(a.run), Path(a.sql), Path(a.out)
    extract = rdir / "extract" / "extract_products.txt"
    need = [extract, rdir / "out" / "YITC_product_costs_MAPPED.txt", rdir / "out" / "ZSDIITM_products_MAPPED.txt",
            Path(a.x3_products)] + [sql / f for f in SQL_FILES]
    if a.base == "access":
        need += [rdir / "out" / f for f, _ in BASE_FILES.values()]
    if acuity:
        need.append(acuity)
    missing = [str(p) for p in need if not p.exists()]
    if missing:
        raise SystemExit("STOP: missing inputs:\n  " + "\n  ".join(missing))
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"STOP: {out} is not empty - give a new folder")
    out.mkdir(parents=True, exist_ok=True)

    if a.base == "access":
        src = out.parent / f"{out.name}_base_from_Access"
        if src.exists():
            raise SystemExit(f"STOP: {src} already exists - give a new --out")
        print("== 0 base: our Access build in the import layouts")
        for k, v in base_from_run(rdir, src, acuity).items():
            print(f"   {k}: {v:,}")
        label = f"SDI's go-live master data, built from Access (run {rdir.name})"
        kept_from = "the build's next Access source: average lot cost, last purchase price or BOM material roll-up"
    else:
        src = acuity
        label = f"Acuity's go-live master data ({src.name})"
        kept_from = "SDI's original cost import"
    run("1 customer-owned and placeholder rules", ["amend_acuity_set.py", src, out, "--access-list",
        sql / "customer_owned_parts.txt", "--extract", extract, "--suffix", a.suffix, "--clear-down", "--our-costs",
        rdir / "out" / "YITC_product_costs_MAPPED.txt", "--add-products", rdir / "out" / "ZSDIITM_products_MAPPED.txt",
        "--x3-products", a.x3_products, "--base-label", label])
    changes = out / "SDI_changes_to_go-live_master_data.xlsx"
    (out / "customer_owned_changes.xlsx").rename(changes)
    (out / "customer_owned_changes.csv").unlink(missing_ok=True)
    run("2 James Ryan's material cost", ["apply_standard_material_cost.py", out, "--access-cost",
        sql / "standard_material_cost.txt", "--extract", extract, "--customer-owned", changes, "--kept-from", kept_from]
        + (["--customer-owned-at-zero"] if a.customer_owned_at_zero else []))
    run("3 labour and manufacturing", ["add_labour_and_manufacturing.py", out, "--access-rates",
        sql / "access_work_station_rates.txt", "--access-labour", sql / "access_lot_labour.txt", "--extract", extract]
        + (["--labour-on-kept"] if a.base == "access" else []))
    # 22 Dec (Acuity's YITC2, Ethan): labour in its own column. Built from YITC + the labour workbook; STOPS if a
    # standard isn't material + labour. YITC stays in the set for the stock build; the zip carries YITC2.
    run("3b YITC2: labour in its own column", ["yitc2.py", out, "--suffix", a.suffix])
    run("4 check", ["check_acuity_set.py", "--suffix", a.suffix, "--our-products",
        rdir / "out" / "ZSDIITM_products_MAPPED.txt", "--x3-products", a.x3_products, out,
        out / "SDI_check_of_go-live_master_data.xlsx"])
    print("== 5 workbooks")
    rates_workbook(out / "Access work-station rates for Sage X3 work centres.xlsx",
                   sql / "access_work_station_rates.txt", out / "SDI_labour_and_manufacturing.xlsx")
    n = per_quantity_workbook(out.parent / "Cost per quantity above 1 - to confirm.xlsx",
                              sql / "standard_material_cost.txt", out / "SDI_standard_material_cost.xlsx",
                              rdir / "out" / "YA004SMR_guide_MAPPED_clean_run.xlsx")
    sources_workbook(out / "SDI_data_sources_in_Access.xlsx")
    print(f"   rates, data sources, cost per quantity ({n} parts)")
    # 21 Dec: ZSDIITM_ADD exists only on the acuity base (products Acuity's file lacked); from Access every product
    # is already in ZSDIITM
    files = [f"{s}{a.suffix}.txt" for s in ("ZSDIITM", "ZSDIITM_ADD", "YA004BOMP", "ZSDIROU2", "YITC2")
             if s != "ZSDIITM_ADD" or a.base == "acuity"] + [
        "SDI_changes_to_go-live_master_data.xlsx", "SDI_standard_material_cost.xlsx",
        "SDI_labour_and_manufacturing.xlsx", "SDI_check_of_go-live_master_data.xlsx",
        "Access work-station rates for Sage X3 work centres.xlsx", "SDI_data_sources_in_Access.xlsx"]
    if a.stock:
        if not a.stock_date:
            raise SystemExit("STOP: --stock needs --stock-date")
        run("5b stock take-on", ["stock_from_golive_set.py", a.stock, out, "--out", out, "--stock-date", a.stock_date,
            "--sheet", a.stock_sheet, "--access-co", sql / "customer_owned_parts.txt", "--access-field",
            sql / "standard_material_cost.txt", "--extract", extract] + (["--zero-at-standard"] if a.zero_at_standard else [])
            + (["--customer-owned-at-zero"] if a.customer_owned_at_zero else []))
        files += ["YA004SMR_SDI.txt", "SDI_stock_take-on.xlsx"]
    run("5c YITC2 mapping workbook", ["yitc2.py", out, "--suffix", a.suffix, "--workbook"])   # 22 Dec: after the stock file
    # it styles itself (its template tab has three heading rows), so it isn't in `files`; it stays in the set folder
    # 28 Dec (James Gray): every £0 cost, what Access holds for it and the financial impact, in the workbook sent
    run("5c2 costs at £0", ["zero_cost_list.py", out, "--extract", extract, "--access-co", sql / "customer_owned_parts.txt",
        "--suffix", a.suffix] + (["--previous-extract", a.previous_extract] if a.previous_extract else []))
    files.append("SDI_costs_at_zero.xlsx")
    run("5d names over 3 x 30", ["long_product_names.py", out, rdir / "out" / "ZSDIITM_product_texts.csv", "--suffix", a.suffix])
    # 22 Dec (James Gray: "our data needs to be rock solid"): every line traced to the raw extract by a script that shares
    # no code with the build. Anything it can't explain stops the build here, before a zip is made
    run("5e trace every line back to Access", ["trace_to_access.py", "--extract", rdir / "extract", "--sql", sql, "--set", out,
        "--suffix", a.suffix, "--book", out / "Access work-station rates for Sage X3 work centres.xlsx"]
        + (["--stock-source", a.stock, "--stock-sheet", a.stock_sheet] if a.stock else []))
    if a.previous_set:
        from compare_golive_sets import compare
        print("== 6 compare with the previous set")
        for k, v in compare(a.previous_set, out, out / "SDI_changes_since_previous_set.xlsx").items():
            print(f"   {k}: {v}")
        files.append("SDI_changes_since_previous_set.xlsx")
    if acuity and a.base == "access":
        from compare_golive_sets import compare
        print("== 6b compare with Acuity's files")
        for k, v in compare(acuity, out, out / "SDI_compared_with_Acuity_files.xlsx", before="Acuity's",
                            after="SDI's (Access)", added="only in SDI's (Access)", removed="only in Acuity's").items():
            print(f"   {k}: {v}")
        files.append("SDI_compared_with_Acuity_files.xlsx")
    from workbook_style import style_workbook          # 21 Dec: every workbook in the house style
    for f in files:
        if f.endswith(".xlsx"):
            style_workbook(out / f)
    import datetime as dt
    stem = a.set_name or (f"SDI_go-live_master_data_{dt.date.today():%Y%m%d}" if a.base == "access"
                          else src.name.replace(" ", "_"))
    # 21 Dec (James Gray): the zip holds the load files only; the workbooks go beside it, attached on their own
    zname = out.parent / f"{stem}{a.suffix}.zip"
    loads = [f for f in files if f.endswith(".txt")]
    # 21 Dec (Marc): products SDI Mig holds under another category go in their own file (ZSDIITM_CATEGORY), as Sage X3
    # won't change a category through an import; the set folder keeps the whole product file (package_golive_set.py)
    from package_golive_set import zip_load_files
    inside, why = zip_load_files(out, loads, zname, None if a.one_product_file else a.x3_products, a.suffix)
    for k, v in why.most_common():
        print(f"   category in SDI Mig -> in the set: {k}: {v} (in ZSDIITM_CATEGORY{a.suffix}.txt)")
    loads = list(inside)
    # 21 Dec (James Gray: "why are there so many files.. this is completely unworkable.."): two attachments only -
    # the zip of load files and ONE workbook with every tab (combine_golive_workbooks.py). The separate workbooks
    # stay in the set folder for reference; they are not sent.
    from combine_golive_workbooks import combine
    book = out.parent / f"{stem}{a.suffix}.xlsx"
    tabs = combine(out, book, out.parent / "Cost per quantity above 1 - to confirm.xlsx",
                   title=f"SDI go-live master data ({stem}{a.suffix}): everything in one workbook", note=a.note)
    print(f"== 7 send: {zname.name} ({len(loads)} load files) + {book.name} (Read me + {len(tabs)} tabs)")
    print("   for the cut-over stock file: copy this set's ZSDIITM*.txt and YITC*.txt into <run>/ref/golive_set "
          "before run_transactions.py")


if __name__ == "__main__":
    main()
