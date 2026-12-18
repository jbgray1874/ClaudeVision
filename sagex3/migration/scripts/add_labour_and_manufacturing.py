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
    this). Where his field was empty, the cost kept is Acuity's original standard, which already includes labour.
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

import xlrd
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("set_dir")
    ap.add_argument("--rates", help="2027 estimating sheet (used when --access-rates is not given)")
    ap.add_argument("--access-rates", help="output of sql/access_work_station_rates.sql: Access's own rates")
    ap.add_argument("--access-labour")
    ap.add_argument("--extract")
    ap.add_argument("--suffix", default="_SDI")
    ap.add_argument("--batch", type=float, default=100.0)
    a = ap.parse_args(argv)
    if a.access_labour and not a.extract:
        sys.exit("STOP: --access-labour needs --extract (to map Access codes to Sage X3 codes)")
    booked = access_labour(a.access_labour, a.extract) if a.access_labour else {}
    d = Path(a.set_dir)
    f = lambda stem: d / f"{stem}{a.suffix}.txt"

    smc = d / "SDI_standard_material_cost.xlsx"
    if not smc.exists():
        sys.exit("STOP: run apply_standard_material_cost.py first (SDI_standard_material_cost.xlsx not in the set)")
    material, cat = {}, {}
    for r in load_workbook(smc, read_only=True)["Every product"].iter_rows(min_row=2, values_only=True):
        if r and r[0]:
            cat[str(r[0])] = r[1]
            if str(r[5] or "") == "James Ryan's field":
                material[str(r[0])] = float(r[3] or 0)

    if not (a.rates or a.access_rates):
        sys.exit("STOP: give --access-rates (Access's work-station rates) or --rates (estimating sheet)")
    wc_rate = rates(a.rates, a.access_rates)
    rate_name = "Access's work-station rate (ASC_WCS_TBL)" if a.access_rates else "2027 estimating sheet's rate"
    tok = f("ZSDIROU2").read_bytes().decode("latin-1").split(";")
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
        if b and b[0] > 0 and p in placeholder:
            src = "placeholder route: Access's figure not used (it comes from the 99,999-minute route)"
        elif b and b[0] > 0:
            acc = (b[1] + b[2]) / b[0]
            lm, src = acc, "Access booked labour + overhead (stock lots)"
        elif booked:
            src = "route x rate (no stock in Access): " + src
        how[src.split(" ")[0] if src.startswith("phantom") else src.split(":")[0]] += 1
        new[p] = round(material[p] + lm, 5)
        rows_out.append([p, round(material[p], 5), round(lm, 5), new[p], src,
                         round(acc, 5) if acc is not None else None, round(route_lm, 5),
                         b[0] if b else 0, round(b[1], 2) if b else 0, round(b[2], 2) if b else 0,
                         ops[p], norate[p], longrun[p]])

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
    readme = [
        ["Labour and manufacturing added to made products (FGML), 18 Dec"],
        ["Standard = James Ryan's field (Access 'Standard material/purchase cost', material only) + labour and manufacturing."],
        ["Labour and manufacturing = what Access booked on the product's stock lots: (labour + overhead) / quantity."
         if booked else "Labour and manufacturing = route time x the work centre rate (see below)."],
        ["No stock in Access: route time x the " + rate_name + " per hour for the work centre, set-up "
         "spread over a batch of %g, rolled up through the BOM (made and phantom components)." % a.batch],
        ["Bought-in (RAWML, FGSL) and customer-owned products: nothing added. FGML whose field was empty keep Acuity's "
         "original standard (it already includes labour)."],
        ["Flags: operations on a work centre with no rate add nothing; run times of 100+ minutes per unit are as Access "
         "holds them (for Simon)."],
        [],
        ["FGML updated", len(new)],
        ["YITC lines changed", changed],
        ["Labour and manufacturing per unit, summed", round(sum(r[2] for r in rows_out), 2)],
    ]
    readme += [[k, v] for k, v in how.most_common()]
    readme.append(["BOM loops cut", sum(loops.values())])
    for t in readme:
        ws.append(t)
    ws.column_dimensions["A"].width = 60
    ws2 = wb.create_sheet("Made products")
    ws2.append(["Product", "Material (James Ryan's field)", "Labour and manufacturing used", "New standard",
                "Where it came from", "Access booked per unit", "Route x rate per unit (rolled up)",
                "Access stock qty", "Access labour booked", "Access overhead booked", "Operations",
                "Operations with no rate", "Runs 100+ min/unit"])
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
