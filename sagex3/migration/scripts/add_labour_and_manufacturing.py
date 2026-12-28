"""Add labour and manufacturing (from the routes) to made products' standard costs in the go-live set.

18 Dec (James Gray): "the FGML needs to have labour and manufacturing". James Ryan's field, Access's
"Standard material/purchase cost", is the MATERIAL only (Access shows its labour costs at 0), so a made product's
standard = his field + the labour and manufacturing of its route, rolled up through its BOM. Bought-in stock
(RAWML, FGSL - FIFO) and customer-owned products (FGSL at 0) get nothing added.

Rule (repeatable, no hand edits - golden rule 1g):
  * rate per Sage X3 work centre: the 2027 estimating sheet (tab Estimate, rows 115-146: col I rate per hour,
    col J department), each department mapped to its work centre by rebuild/work_centres.csv; a centre fed by
    several departments takes the busiest department's rate (SCRUM-428).
  * a product's own operations: (set-up / batch + run per unit) minutes / 60 x the centre's rate; batch 100, the
    cost file's calculation quantity. Placeholder routes are already zero-timed, so they add nothing.
  * rolled up: + quantity x the rolled-up labour of every made (FGML) or phantom (PHANT) component, as a standard
    cost roll-up does. A loop in the BOMs is cut and counted.
  * an FGML with no route and no BOM whose code ends in S and whose code without the S is a PHANT (the stocked
    copy of a phantom) takes the phantom's rolled-up figure.
  * applied only where the cost line came from James Ryan's field (SDI_standard_material_cost.xlsx, run before
    this). Where his field was empty, the cost kept is the standard already in the set (from SDI's original cost import), which already includes labour.
  * cost = material (his field) + labour and manufacturing, set on every YITC line of the product (MATCST and
    MATLEVCST), so running it again gives the same result.

18 Dec, later (James Gray): the route figure came out at 59% of what Access booked, artificially low, so the basis is
ACCESS'S OWN LABOUR: with --access-labour (output of sql/access_lot_labour.sql - Access's views
UDEF_LOT_LABOUR_COST_SUMMARY/_DETAIL: per lot, set-up + run x lot quantity at the work station's cost per hour, through
the BOM levels; the lots themselves hold almost no labour, see sql/made_labour_per_unit.sql) and --extract, a made
product in stock takes (labour + overhead) / quantity over its lots - the figure on Access's month-end stock report. Only a made product with no stock (no lots, so nothing booked) falls back to the route rule
above, and so does a product with a placeholder ('route to clear down') route, whose Access figure comes from the
99,999-minute route (JRL01-11640-09: £47,600 a unit). The workbook shows both figures for every product.

Usage: add_labour_and_manufacturing.py <set dir> --rates Blank_Estimate_Sheet_2027.xls
                                       [--access-labour made_labour_per_unit.txt --extract extract_products.txt]
                                       [--suffix _SDI] [--batch 100]
Writes SDI_labour_and_manufacturing.xlsx into the set and rewrites YITC<suffix>.txt in place.
"""
import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

HERE = Path(__file__).resolve().parent


def lines(path):
    return [ln.rstrip("\r\n").split(";") for ln in path.read_bytes().decode("latin-1").split("\n") if ln.strip()]


def write(path, rows):
    path.write_bytes(("\r\n".join(";".join(r) for r in rows) + "\r\n").encode("latin-1"))


def rates(xls, wcs=None):
    """Sage X3 work centre -> (rate per hour, Access work centre / department it came from). With wcs (output of
    sql/access_work_station_rates.sql) the rates are Access's own (ASC_WCS_TBL.WCS_COST, what its labour views use);
    otherwise the 2027 estimating sheet's."""
    dept = {}
    if wcs:
        for ln in Path(wcs).read_bytes().decode("utf-8", errors="replace").splitlines():
            f = [x.strip() for x in ln.split("\t")]
            if len(f) >= 4 and f[0] == "WCS" and f[1]:
                try:
                    v = float(f[3] or 0)
                except ValueError:
                    continue
                if v > 0:
                    dept[f[1]] = v
        if not dept:
            raise SystemExit(f"STOP: no WCS rows in {wcs} - is it the output of sql/access_work_station_rates.sql?")
    else:
        import xlrd   # only for the estimating sheet (--rates)
        sh = xlrd.open_workbook(xls).sheet_by_name("Estimate")
        for r in range(114, 146):
            d, v = str(sh.cell_value(r, 9)).strip(), sh.cell_value(r, 8)
            if d and isinstance(v, float):
                dept[d] = v
    by_wc = defaultdict(list)
    for row in csv.DictReader(open(HERE.parent / "rebuild" / "work_centres.csv")):
        by_wc[row["x3_work_centre"]].append((int(row["lines_27_oct"] or 0), row["access_work_centre"]))
    wc_rate = {}
    for wc, ds in by_wc.items():
        rated = [d for n, d in sorted(ds, reverse=True) if d in dept]
        if rated:
            wc_rate[wc] = (dept[rated[0]], rated[0])
    return wc_rate


def access_labour(path, extract_path):
    """Sage X3 code -> (qty, labour, overhead) from sql/made_labour_per_unit.sql, codes mapped as the build does."""
    sys.path.insert(0, str(HERE.parent / "rebuild"))
    from common import product_codes
    raw = {}
    for ln in Path(path).read_bytes().decode("utf-8", errors="replace").splitlines():
        f = [x.strip() for x in ln.split("\t")]
        if len(f) >= 7 and f[0] == "LAB" and f[1]:
            try:
                raw[f[1]] = (float(f[2] or 0), float(f[4] or 0), float(f[5] or 0))
            except ValueError:
                continue
    if not raw:
        raise SystemExit(f"STOP: no LAB rows in {path} - is it the whole output of sql/made_labour_per_unit.sql?")
    codes = set(raw)
    for ln in Path(extract_path).read_bytes().decode("utf-8", errors="replace").splitlines():
        f = ln.split("\t")
        if len(f) > 1 and f[0] in ("ITEM", "MASTER") and f[1].strip():
            codes.add(f[1].strip())
    code, _ = product_codes(sorted(codes))
    out = defaultdict(lambda: [0.0, 0.0, 0.0])
    for c, v in raw.items():                     # several Access codes on one Sage X3 code: their lots add up
        o = out[code.get(c, c)]
        for i in range(3):
            o[i] += v[i]
    return dict(out)


SRC_ACCESS = "Access's own labour (its labour views, stock lots)"
OLD_LABELS = {"Access booked labour + overhead (stock lots)": SRC_ACCESS}   # 18 Dec wording -> 21 Dec wording
MADE_HEAD = ["Product", "Material (James Ryan's field)", "Labour and manufacturing used", "New standard",
             "Where it came from", "Access's labour per unit (its labour views)", "Route x rate per unit (rolled up)",
             "Access stock quantity", "Access's labour on the stock lots (views)",
             "Access's overhead on the stock lots (views hold none)", "Operations", "Operations with no rate",
             "Runs 100+ min/unit", "Material from"]
COLUMN_NOTES = [
    ("Product", "Sage X3 product code (FGML)."),
    ("Material (James Ryan's field)", "Access 'Standard material/purchase cost': ASC_PMA_TBL.PMA_COST_MAT / PMA_COST_MAT_PER."),
    ("Labour and manufacturing used", "The figure added: Access's own labour per unit if in stock, else route x rate."),
    ("New standard", "Material + labour and manufacturing: on every YITC_SDI line of the product (MATCST and MATLEVCST)."),
    ("Where it came from", "Which of the rules above gave the labour."),
    ("Access's labour per unit (its labour views)", "Access's labour on the stock lots / quantity in stock. Blank: not in stock."),
    ("Route x rate per unit (rolled up)", "Route time x rate, set-up over 100, rolled up through the BOM. Shown for "
     "every product, to compare with Access's figure."),
    ("Access stock quantity", "Quantity on the product's stock lots in Access."),
    ("Access's labour on the stock lots (views)", "Set-up + run cost from UDEF_LOT_LABOUR_COST_SUMMARY, over all the lots."),
    ("Access's overhead on the stock lots", "Always 0: Access's labour views hold no overhead."),
    ("Operations", "Route operations on the product itself."),
    ("Operations with no rate", "Operations on a work centre with no rate: they add nothing (check)."),
    ("Runs 100+ min/unit", "Operations whose run is 100+ minutes per unit, as Access holds them (for Simon)."),
    ("Material from", "James Ryan's field; or, where it's empty and the set is built from Access (21 Dec), the build's "
                      "next Access source (rebuild/costs.py: average lot cost, last purchase price, BOM material roll-up)."),
]


def write_readme(ws, rows, yitc_changed, loops_cut, batch, rate_name="Access's work-station rate (ASC_WCS_TBL)",
                 fgml_kept=None, labour_on_kept=False):
    """The 'Read me' tab: how each type is valued and exactly how a made product's labour is built (21 Dec,
    James Gray: 'it needs to be in the logic and explained in the s/sheet'). Counts come from the rows written."""
    src = Counter(OLD_LABELS.get(r[4], r[4]).split(":")[0] for r in rows)
    acc = [r for r in rows if r[5] is not None]
    ex = {r[0]: r for r in rows}
    w = ex.get("JRL01-WALLBAY")
    t = [
        ["Labour and manufacturing on made products (FGML): how the standards in YITC_SDI are built"],
        ["Generated by scripts/add_labour_and_manufacturing.py from Access (read-only queries). Nothing is edited by hand; "
         "a re-run on a fresh extract applies the same rules to that day's data."],
        [],
        ["HOW EACH TYPE OF STOCK IS VALUED"],
        ["Customer-owned (Access CO, CO MTC, CO GM)", "James Ryan's price where Access has one, else £0; nothing added. Every £0 "
         "is on the tab 'Costs at £0', with any other figure Access holds."],
        ["Raw materials (RAWML)", "Material only: James Ryan's figure. Nothing added."],
        ["Bought-in (FGSL)", "Material only: James Ryan's figure. Nothing added."],
        ["Made in the UK (FGML)", "James Ryan's figure + labour and manufacturing, as below."],
        ["James Ryan's figure", "Access 'Standard material/purchase cost' (Item Maintenance page 2): "
         "ASC_PMA_TBL.PMA_COST_MAT / PMA_COST_MAT_PER. Access holds no labour against the part (PMA_AV_LABOUR = 0)."],
        [],
        ["WHERE A MADE PRODUCT'S LABOUR AND MANUFACTURING COMES FROM (in this order)"],
        [f"1. In stock in Access ({src.get(SRC_ACCESS, 0):,} products)",
         "Access's own labour per unit: the 'Labour Value' on its month-end stock report. Read by sql/access_lot_labour.sql "
         "from Access's views dbo.UDEF_LOT_LABOUR_COST_SUMMARY and dbo.UDEF_LOT_LABOUR_COST_DETAIL."],
        ["   What the views do", "For each stock lot (ASC_LOT_TBL), explode its BOM through every level "
         "(dbo.UDEF_ASC_V_BOM_EXPLOSION_VIEW) and cost every operation on the route (ASC_PLN_TBL) of every item at the "
         "work station's cost per hour (ASC_WCS_TBL.WCS_COST)."],
        ["   Set-up cost", "set-up minutes (PLN_SET_UP_TIME) / 60 x rate - once per lot, whatever the lot size"],
        ["   Run cost", "(run minutes PLN_RUN_TIME / per PLN_PER) x quantity used per unit x lot quantity / 60 x rate"],
        ["   Per unit", "(set-up + run, summed over the product's lots in stock) / quantity in stock"],
        (["   Example", f"JRL01-WALLBAY, {w[7]:g} in stock: its operations come to £{w[8]:,.2f}, the month-end report's "
          f"figure. Standard = £{w[1]:,.2f} material + £{w[2]:,.2f} = £{w[3]:,.2f}."] if w and w[5] is not None else []),
        [f"2. Not in stock ({src.get('route x rate (no stock in Access)', 0):,} products)",
         "No lot, so nothing for Access's views to cost. The same formula on the route, at %s per hour, "
         "mapped to Sage X3 work centres (tab 'Work centre rates'): (set-up minutes / %g + run minutes per unit) / 60 "
         "x rate, plus quantity x the same figure for every made or phantom component in its BOM (rolled up). %g is "
         "the cost file's calculation quantity." % (rate_name, batch, batch)],
        [f"3. Placeholder route ({src.get('placeholder route', 0):,} products)",
         "'Route to clear down': nothing added. Access's own figure comes from the 99,999-minute route "
         "(JRL01-11640-09: £95,200 for 2 units), so it isn't used. Material only until Simon gives a real route."],
        (["4. FGML with nothing in James Ryan's field" + (f" ({fgml_kept:,} products)" if fgml_kept is not None else ""),
          "Material from the build's next Access source (rebuild/costs.py: average lot cost, last purchase price or BOM "
          "material roll-up - material only), plus labour and manufacturing by 1-3 above. In the 'Made products' tab "
          "with 'Material from' = the build."] if labour_on_kept else
         ["4. FGML with nothing in James Ryan's field" + (f" ({fgml_kept:,} products)" if fgml_kept is not None else ""),
          "Not in the 'Made products' tab: the standard already in the set is kept "
          "(see SDI_standard_material_cost.xlsx). It came from SDI's original cost import and already includes labour."]),
        [],
        ["POINTS TO NOTE"],
        ["Set-up per lot", "Access charges each lot its full set-up, so labour per unit depends on lot size as well as "
         "the route. A product made in a lot of 1 carries the whole set-up."
         + (f" JRL01-WALLBAY: £{w[5]:,.2f} by Access (lot of 1) against £{w[6]:,.2f} by route x rate with set-up over "
            f"{batch:g}." if w and w[5] is not None else "")],
        ["Not in stock", f"Set-up is spread over {batch:g}, so labour per unit is lower than Access would show for a small "
         "lot. That affects future works orders, not the take-on value."],
        ["Overhead", "Access's labour views hold no overhead, so 'labour and manufacturing' is set-up + run."],
        ["Where it sits in Sage X3", "In the standard cost file YITC2_SDI (Acuity's template of 22 Dec): material in Material Cost, "
         "labour and manufacturing in Labour Cost. See YITC2_SDI_mapping.xlsx."],
        ["Sage X3 roll-up", "Sage X3 spreads set-up over a costing quantity, not per lot, so a later roll-up will "
         "differ. Don't run one over YITC_SDI before go-live."],
        ["Flags", "Operations on a work centre with no rate add nothing; runs of 100+ minutes per unit are as Access "
         "holds them (for Simon)."],
        [],
        ["COUNTS"],
        ["FGML updated", len(rows)],
        ["YITC lines changed", yitc_changed],
    ]
    t += [[k, v] for k, v in src.most_common()]
    t += [["Labour and manufacturing per unit, summed", round(sum(r[2] for r in rows), 2)],
          ["Made stock's labour at Access's figure (per unit x quantity, in-stock products)",
           round(sum((r[5] or 0) * (r[7] or 0) for r in acc), 2)],
          ["BOM loops cut", loops_cut], [],
          ["COLUMNS IN 'MADE PRODUCTS'"]]
    t += [[k, v] for k, v in COLUMN_NOTES]
    for row in t:
        ws.append(row)
    for row in ws.iter_rows():
        if row[0].value and str(row[0].value).isupper():
            row[0].font = Font(bold=True)
    ws["A1"].font = Font(bold=True, size=12)
    ws.column_dimensions["A"].width = 46
    ws.column_dimensions["B"].width = 150


def fgml_kept(set_dir):
    """FGML products whose standard is the one already in the set (nothing in James Ryan's field), from the material workbook."""
    smc = Path(set_dir) / "SDI_standard_material_cost.xlsx"
    if not smc.exists():
        return None
    return sum(1 for r in load_workbook(smc, read_only=True)["Every product"].iter_rows(min_row=2, values_only=True)
               if r and r[0] and r[1] == "FGML" and str(r[5] or "").startswith("no value in the field"))


def explain_only(path, batch):
    """Rewrite the Read me tab and the column headings of an existing SDI_labour_and_manufacturing.xlsx from its own
    'Made products' rows (no figure changes, no inputs needed)."""
    wb = load_workbook(path)
    old = {r[0]: r[1] for r in wb["Read me"].iter_rows(values_only=True) if r and r[0] and len(r) > 1}
    ws2 = wb["Made products"]
    for c, h in zip(ws2[1], MADE_HEAD):
        c.value = h
    for c in ws2["E"][1:]:
        c.value = OLD_LABELS.get(c.value, c.value)
    rows = [r for r in ws2.iter_rows(min_row=2, values_only=True) if r and r[0]]
    del wb["Read me"]
    ws = wb.create_sheet("Read me", 0)
    srcs = {r[3] for r in wb["Work centre rates"].iter_rows(min_row=2, values_only=True) if r and r[3]}
    write_readme(ws, rows, old.get("YITC lines changed"), old.get("BOM loops cut", 0), batch,
                 srcs.pop() if len(srcs) == 1 else "the work-centre rate", fgml_kept(path.parent))
    wb.active = 0
    wb.save(path)
    print(f"Read me rewritten from {len(rows):,} made products: {path}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("set_dir")
    ap.add_argument("--rates", help="2027 estimating sheet (used when --access-rates is not given)")
    ap.add_argument("--access-rates", help="output of sql/access_work_station_rates.sql: Access's own rates")
    ap.add_argument("--access-labour")
    ap.add_argument("--extract")
    ap.add_argument("--suffix", default="_SDI")
    ap.add_argument("--batch", type=float, default=100.0)
    ap.add_argument("--labour-on-kept", action="store_true",
                    help="21 Dec: the set is built from Access, so a made product with nothing in James Ryan's field "
                         "carries the build's material cost only - add labour and manufacturing to it too")
    ap.add_argument("--explain-only", action="store_true",
                    help="rewrite the Read me and headings of the set's existing workbook; no figures change")
    a = ap.parse_args(argv)
    if a.explain_only:
        return explain_only(Path(a.set_dir) / "SDI_labour_and_manufacturing.xlsx", a.batch)
    if a.access_labour and not a.extract:
        sys.exit("STOP: --access-labour needs --extract (to map Access codes to Sage X3 codes)")
    booked = access_labour(a.access_labour, a.extract) if a.access_labour else {}
    d = Path(a.set_dir)
    f = lambda stem: d / f"{stem}{a.suffix}.txt"

    smc = d / "SDI_standard_material_cost.xlsx"
    if not smc.exists():
        sys.exit("STOP: run apply_standard_material_cost.py first (SDI_standard_material_cost.xlsx not in the set)")
    material, cat, from_build = {}, {}, set()
    for r in load_workbook(smc, read_only=True)["Every product"].iter_rows(min_row=2, values_only=True):
        if r and r[0]:
            cat[str(r[0])] = r[1]
            if str(r[5] or "") == "James Ryan's field":
                material[str(r[0])] = float(r[3] or 0)
            elif a.labour_on_kept and str(r[5] or "").startswith("no value in the field: cost already in the set kept"):
                material[str(r[0])] = float(r[4] or 0)       # the build's Access material cost (rebuild/costs.py)
                from_build.add(str(r[0]))

    if not (a.rates or a.access_rates):
        sys.exit("STOP: give --access-rates (Access's work-station rates) or --rates (estimating sheet)")
    wc_rate = rates(a.rates, a.access_rates)
    rate_name = "Access's work-station rate (ASC_WCS_TBL)" if a.access_rates else "2027 estimating sheet's rate"
    tok = f("ZSDIROU2").read_bytes().decode("latin-1").replace("\r\n", ";").split(";")   # CR/LF or run together
    tok = tok[:-1] if tok and tok[-1] == "" else tok
    own, ops, norate, longrun = defaultdict(float), Counter(), Counter(), Counter()
    clear = re.compile(r"CLEAR[\s-]*DO?W?N|(ROUTE|ROUTR|BOM|ROUTING) (TO|FOR) CLEAR\b")   # as check_acuity_set.py
    placeholder = set()
    for r in (tok[i:i + 11] for i in range(0, len(tok), 11)):
        if len(r) < 11:
            continue
        su, run = float(r[9] or 0), float(r[10] or 0)
        ops[r[0]] += 1
        if clear.search(r[8].upper()):
            placeholder.add(r[0])
        if run >= 100:
            longrun[r[0]] += 1
        if r[7] not in wc_rate:
            norate[r[0]] += 1
            continue
        own[r[0]] += (su / a.batch + run) / 60 * wc_rate[r[7]][0]

    bom = defaultdict(list)
    for r in lines(f("YA004BOMP")):
        bom[r[0]].append((r[8], float(r[10] or 0)))

    memo, loops = {}, Counter()

    def rolled(p, path=()):
        if p in memo:
            return memo[p]
        if p in path:
            loops[p] += 1
            return 0.0
        v = own.get(p, 0.0)
        for c, q in bom.get(p, ()):
            if cat.get(c) in ("FGML", "PHANT"):
                v += q * rolled(c, path + (p,))
        memo[p] = v
        return v

    new, rows_out, how = {}, [], Counter()
    for p, c in cat.items():
        if c != "FGML" or p not in material:
            continue
        own_p = own.get(p, 0.0)
        lm = rolled(p)
        src = "route and BOM"
        if not ops[p] and not bom.get(p) and p.endswith("S") and cat.get(p[:-1]) == "PHANT":
            lm, src = rolled(p[:-1]), "phantom twin " + p[:-1]
        elif not ops[p] and not bom.get(p):
            src = "no route, no BOM"
        elif not ops[p]:
            src = "no route of its own (components only)"
        route_lm, acc = lm, None
        b = booked.get(p)
        if not b and p.endswith("S") and cat.get(p[:-1]) == "PHANT":
            b = booked.get(p[:-1])           # 22 Dec: an S copy holds its sub-assembly's stock, so it takes that labour
        if b and b[0] > 0 and p in placeholder:
            src = "placeholder route: Access's figure not used (it comes from the 99,999-minute route)"
        elif b and b[0] > 0:
            acc = (b[1] + b[2]) / b[0]
            lm, src = acc, SRC_ACCESS
        elif booked:
            src = "route x rate (no stock in Access): " + src
        how[src.split(" ")[0] if src.startswith("phantom") else src.split(":")[0]] += 1
        new[p] = round(material[p] + lm, 5)
        rows_out.append([p, round(material[p], 5), round(lm, 5), new[p], src,
                         round(acc, 5) if acc is not None else None, round(route_lm, 5),
                         b[0] if b else 0, round(b[1], 2) if b else 0, round(b[2], 2) if b else 0,
                         ops[p], norate[p], longrun[p],
                         "the build (James Ryan's field empty)" if p in from_build else "James Ryan's field"])

    yitc = lines(f("YITC"))
    changed = 0
    for r in yitc:
        if r[2] in new:
            v = f"{new[r[2]]:.5f}".rstrip("0").rstrip(".")
            if r[9] != v or r[11] != v:
                changed += 1
            r[9] = r[11] = v
    write(f("YITC"), yitc)

    wb = Workbook()
    ws = wb.active
    ws.title = "Read me"
    write_readme(ws, rows_out, changed, sum(loops.values()), a.batch, rate_name, fgml_kept(d), a.labour_on_kept)
    ws2 = wb.create_sheet("Made products")
    ws2.append(MADE_HEAD)
    for c in ws2[1]:
        c.font = Font(bold=True)
    for r in sorted(rows_out):
        ws2.append(r)
    ws3 = wb.create_sheet("Work centre rates")
    ws3.append(["Sage X3 work centre", "Rate per hour", "Access work centre the rate came from", "Source"])
    for wc, (v, dep) in sorted(wc_rate.items()):
        ws3.append([wc, v, dep, rate_name])
    wb.save(d / "SDI_labour_and_manufacturing.xlsx")
    print(f"FGML updated {len(new)}; YITC lines changed {changed}; centres with a rate {len(wc_rate)}; "
          f"{dict(how)}; loops cut {sum(loops.values())}; labour+mfg per unit summed £{sum(r[2] for r in rows_out):,.2f}")


if __name__ == "__main__":
    main()
