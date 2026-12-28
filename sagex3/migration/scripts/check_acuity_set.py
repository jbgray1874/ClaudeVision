"""Read-only integrity check of a go-live master data set (Acuity's layout), before it goes to live (18 Dec).

Checks every file against the others and against SDI's own build, and lists each finding with its rows:
  products   duplicate codes; codes Sage X3 / our build never produce ('/', '_', spaces, lower case, over 20);
             Description 1 that is only a group name (STANDARD LINE ...) or empty; category against our build
  BOMs       parent or component in no product file; bought-in (FGSL / RAWML) parents with a BOM; a component that is
             its own parent; quantity 0 or below; the same parent / sequence twice
  routes     product in no product file; bought-in products with a route; work centre not in rebuild/work_centres.csv;
             the same product / operation twice; run time 100+ minutes per unit; real operations with no time
  costs      products with no cost line; made products costed 0; lines per fiscal year; cost against our material
             cost (Access's standard material/purchase cost - James Ryan's field)
  suppliers  product-supplier lines for a product or supplier the set doesn't hold
  customers  delivery addresses for a customer the set doesn't hold; duplicate customer / supplier codes

Usage: python check_acuity_set.py <set folder> <out.xlsx> [--suffix _SDI] [--our-products F] [--our-costs F]
       [--x3-products F]
The set folder holds the files as Acuity names them, or with --suffix (e.g. ZSDIITM_SDI.txt) plus ZSDIITM_ADD_SDI.txt.
"""
import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
BAD_CODE = re.compile(r"[/_ a-z]")
GROUP_ONLY = re.compile(r"^(STANDARD LINE|STANDARD|BESPOKE|BESPOKE LINE|NON STANDARD)\b", re.I)


def rows(path):
    if not path.exists():
        return []
    return [ln.split(";") for ln in path.read_bytes().decode("latin-1").split("\r\n") if ln]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("set_dir")
    ap.add_argument("out")
    ap.add_argument("--suffix", default="")
    ap.add_argument("--our-products")
    ap.add_argument("--our-costs")
    ap.add_argument("--x3-products")
    a = ap.parse_args(argv)
    d, sfx = Path(a.set_dir), a.suffix
    f = lambda name: d / f"{name}{sfx}.txt"
    find = []                                                     # (area, check, product/key, detail)

    itm = rows(f("ZSDIITM")) + rows(d / f"ZSDIITM_ADD{sfx}.txt")
    cat = {}
    for r in itm:
        if r[1] in cat:
            find.append(("products", "duplicate code", r[1], f"{cat[r[1]]} and {r[0]}"))
        cat[r[1]] = r[0]
        if BAD_CODE.search(r[1]) or len(r[1]) > 20:
            find.append(("products", "code our build never produces", r[1], r[0]))
        if not r[2].strip():
            find.append(("products", "Description 1 empty", r[1], r[0]))
        elif GROUP_ONLY.match(r[2].strip()):
            find.append(("products", "Description 1 is a group name, not the product", r[1], f"{r[2]} | {r[3]}"))
    x3 = set()
    if a.x3_products:
        x3 = {row[0].strip() for row in list(csv.reader(Path(a.x3_products).read_text(encoding="utf-8-sig").splitlines()))[1:] if row}
    held = lambda x: x in cat or x in x3
    if a.our_products:
        ours = {r[1]: r for r in rows(Path(a.our_products)) if len(r) > 2}
        for x, c in cat.items():
            if x in ours and ours[x][0] != c:
                find.append(("products", "category differs from our build", x, f"set {c}, ours {ours[x][0]}"))
            if x in ours and ours[x][2] != [r for r in itm if r[1] == x][0][2] and GROUP_ONLY.match([r for r in itm if r[1] == x][0][2].strip() or "-"):
                find.append(("products", "our build has the product name for Description 1", x, ours[x][2]))

    bom = rows(f("YA004BOMP"))
    seen = Counter()
    for r in bom:
        p, c = r[0], r[8] if len(r) > 8 else ""
        seen[(p, r[7] if len(r) > 7 else "")] += 1
        if not held(p):
            find.append(("BOMs", "parent in no product file", p, ";".join(r)))
        if c and not held(c):
            find.append(("BOMs", "component in no product file", c, f"in {p}"))
        if cat.get(p) in ("FGSL", "RAWML"):
            find.append(("BOMs", "bought-in parent with a BOM", p, cat[p]))
        if c == p:
            find.append(("BOMs", "component is its own parent", p, ";".join(r)))
        try:
            if float(r[10]) <= 0:
                find.append(("BOMs", "quantity 0 or below", p, ";".join(r)))
        except (IndexError, ValueError):
            find.append(("BOMs", "quantity not a number", p, ";".join(r)))
    for (p, s), n in seen.items():
        if n > 1:
            find.append(("BOMs", "same parent / sequence twice", p, f"sequence {s} x{n}"))

    known = {row["x3_work_centre"] for row in csv.DictReader(open(HERE.parent / "rebuild" / "work_centres.csv"))}
    tok = f("ZSDIROU2").read_bytes().decode("latin-1").replace("\r\n", ";").split(";")   # CR/LF or run together
    tok = tok[:-1] if tok and tok[-1] == "" else tok
    rou = [tok[i:i + 11] for i in range(0, len(tok), 11)]
    ops = Counter()
    clear = re.compile(r"CLEAR[\s-]*DO?W?N|(ROUTE|ROUTR|BOM|ROUTING) (TO|FOR) CLEAR\b")
    for r in rou:
        ops[(r[0], r[6])] += 1
        if not held(r[0]):
            find.append(("routes", "product in no product file", r[0], ";".join(r)))
        if cat.get(r[0]) in ("FGSL", "RAWML"):
            find.append(("routes", "bought-in product with a route", r[0], cat[r[0]]))
        if r[7] not in known:
            find.append(("routes", "work centre not in our list", r[0], r[7]))
        run = float(r[10] or 0)
        if run >= 100:
            find.append(("routes", "run time 100+ minutes per unit", r[0], f"op {r[6]} {r[7]} {r[8]}: {r[10]}"))
        if run == 0 and float(r[9] or 0) == 0 and not clear.search(r[8].upper()):
            find.append(("routes", "real operation with no time", r[0], f"op {r[6]} {r[7]} {r[8]}"))
    for (p, o), n in ops.items():
        if n > 1:
            find.append(("routes", "same product / operation twice", p, f"op {o} x{n}"))

    itc = rows(f("YITC"))
    costed, years = defaultdict(list), Counter()
    for r in itc:
        costed[r[2]].append(r)
        years[r[8]] += 1
        if not held(r[2]):
            find.append(("costs", "cost line for a product in no product file", r[2], ";".join(r)))
        if float(r[9] or 0) < 0:
            find.append(("costs", "negative cost", r[2], ";".join(r)))
    for x, c in cat.items():
        if x not in costed:
            find.append(("costs", "no cost line", x, c))
        elif c == "FGML" and all(float(r[9] or 0) == 0 for r in costed[x]):
            find.append(("costs", "made product costed 0", x, ""))
    if a.our_costs:
        mat = {r[2]: float(r[9] or 0) for r in rows(Path(a.our_costs)) if len(r) > 9}
        for x, lines in costed.items():
            last = max(lines, key=lambda r: (r[8], r[4]))
            v = float(last[9] or 0)
            if x in mat and abs(v - mat[x]) > max(0.01, 0.01 * mat[x]):
                find.append(("costs", "differs from our material cost (James Ryan's field first)", x,
                             f"set {v:g} (year {last[8]}), ours {mat[x]:g}"))

    sup = {r[1] for r in rows(f("YA004BPS"))}
    for r in rows(f("ZSDIITMSUP")):
        if not held(r[0]):
            find.append(("suppliers", "product-supplier for a product in no product file", r[0], r[1]))
        if r[1] not in sup:
            find.append(("suppliers", "product-supplier for a supplier not in YA004BPS", r[0], r[1]))
    cus = Counter(r[1] for r in rows(f("YA004BPC")))
    for c, n in cus.items():
        if n > 1:
            find.append(("customers", "duplicate customer code", c, f"x{n}"))
    for r in rows(f("YA004BPCDL")):
        if r[0] not in cus:
            find.append(("customers", "delivery address for a customer not in YA004BPC", r[0], r[1]))
    for c, n in Counter(r[1] for r in rows(f("YA004BPS"))).items():
        if n > 1:
            find.append(("suppliers", "duplicate supplier code", c, f"x{n}"))

    summary = Counter((x[0], x[1]) for x in find)
    print(f"products {len(cat)} ({dict(Counter(cat.values()))}); BOM lines {len(bom)}; route operations {len(rou)}; "
          f"cost lines {len(itc)} by fiscal year {dict(years)}")
    for (area, check), n in sorted(summary.items()):
        print(f"  {area:10} {check}: {n} ({len({x[2] for x in find if x[0] == area and x[1] == check})} products / codes)")
    try:
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Summary"
        ws.append(["Area", "Check", "Lines", "Products / codes"])
        for (area, check), n in sorted(summary.items()):
            ws.append([area, check, n, len({x[2] for x in find if x[0] == area and x[1] == check})])
        ws2 = wb.create_sheet("Every finding")
        ws2.append(["Area", "Check", "Product / code", "Detail"])
        for x in find:
            ws2.append(list(x))
        wb.save(a.out)
        print("Written", a.out)
    except ImportError:
        pass


if __name__ == "__main__":
    main()
