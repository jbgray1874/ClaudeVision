"""YITC2: the standard cost file with labour in its own column (Acuity's new template, 22 Dec 2026).

Ethan (Acuity), 22 Dec: "the new product standard costs template YITC2. The only change is that we've now added a
labour cost column." Marc, 21 Dec: no machine or overhead split - for go-live "we just put it all in labour".

Acuity's guide (YITC2_Guide.xlsx), 14 fields, table ITMCOST:
    /  STOFCY  ITMREF  CSTTYP  ITCSEQ  ITCDAT  ITCSTRDAT  ITCENDDAT  FIYNUM  MATCST  LABCST  CLCQTY  MATLEVCST  LABLEVCST
The old YITC had 12: the same without LABCST and LABLEVCST, so a made product's MATCST held material + labour.

Rule (no hand edits - golden rule 1g): built from the set's own YITC<suffix>.txt and SDI_labour_and_manufacturing.xlsx
(tab "Made products": material, labour and manufacturing, new standard), after add_labour_and_manufacturing.py:
  * a made product in that tab: MATCST = MATLEVCST = its material (James Ryan's field, or the build's where his field
    is empty); LABCST = LABLEVCST = its labour and manufacturing (Access's own labour, or route x rate). The old line's
    MATCST must equal material + labour, or the run STOPS - so the split can never disagree with the standard.
  * every other line: MATCST and MATLEVCST as they were, LABCST = LABLEVCST = 0.
Every other field, every line and their order are kept. Same encoding and line ends as the set's other files.

    python yitc2.py <set dir> [--suffix _SDI]      ->  YITC2<suffix>.txt beside YITC<suffix>.txt
    python yitc2.py <set dir> --workbook           ->  YITC2<suffix>_mapping.xlsx as well (run after the stock file)

The mapping workbook (22 Dec, James: "do we have the mapping file for ethan ... will stock contain these ... how will we
populate it"): Acuity's 14 fields with what SDI puts in each and where it comes from in Access, every line in Acuity's own
layout, the material / labour split of every made product, the made products with no labour, and the made stock lines
checked against the standard. It STOPS if a made stock line isn't priced at material + labour.
"""
import argparse
import sys
from pathlib import Path

from openpyxl import load_workbook

FIELDS = ("/", "STOFCY", "ITMREF", "CSTTYP", "ITCSEQ", "ITCDAT", "ITCSTRDAT", "ITCENDDAT", "FIYNUM",
          "MATCST", "LABCST", "CLCQTY", "MATLEVCST", "LABLEVCST")
TOL = 0.0001


def lines(path):
    return [ln.rstrip("\r\n").split(";") for ln in path.read_bytes().decode("latin-1").split("\n") if ln.strip()]


def write(path, rows):
    path.write_bytes(("\r\n".join(";".join(r) for r in rows) + "\r\n").encode("latin-1"))


def num(v):
    return f"{v:.5f}".rstrip("0").rstrip(".")


def made_split(set_dir):
    """{product: (material, labour, new standard)} from the labour workbook's "Made products" tab."""
    p = Path(set_dir) / "SDI_labour_and_manufacturing.xlsx"
    if not p.exists():
        raise SystemExit(f"STOP: {p.name} isn't in the set - run add_labour_and_manufacturing.py first")
    ws = load_workbook(p, read_only=True)["Made products"]
    rows = ws.iter_rows(values_only=True)
    head = next(rows)
    if tuple(head[:4]) != ("Product", "Material (James Ryan's field)", "Labour and manufacturing used", "New standard"):
        raise SystemExit(f"STOP: {p.name} 'Made products' columns changed: {head[:4]}")
    return {str(r[0]): (float(r[1] or 0), float(r[2] or 0), float(r[3] or 0)) for r in rows if r and r[0]}


def build(set_dir, suffix="_SDI"):
    d = Path(set_dir)
    src = d / f"YITC{suffix}.txt"
    old = lines(src)
    bad = [r for r in old if len(r) != 12 or r[0] != "I"]
    if bad:
        raise SystemExit(f"STOP: {src.name}: {len(bad)} lines aren't the 12-field YITC layout, e.g. {';'.join(bad[0])}")
    made = made_split(d)
    out, split, wrong, seen = [], 0, [], set()
    for r in old:
        p = r[2]
        if p in made:
            m, lab, new = made[p]
            for k in (9, 11):
                if abs(float(r[k] or 0) - new) > TOL:
                    wrong.append(f"{p} {FIELDS[k if k == 9 else 12]} {r[k]} <> material {m} + labour {lab}")
            out.append(r[:9] + [num(m), num(lab), r[10], num(m), num(lab)])
            split += 1
            seen.add(p)
        else:
            out.append(r[:9] + [r[9], "0", r[10], r[11], "0"])
    if wrong:
        raise SystemExit(f"STOP: {len(wrong)} YITC lines don't equal material + labour, e.g. {wrong[:3]}")
    dst = d / f"YITC2{suffix}.txt"
    write(dst, out)
    labour = sum(made[p][1] for p in seen)
    return {"file": dst.name, "lines": len(out), "products": len({r[2] for r in out}),
            "made products split": len(seen), "lines split": split,
            "made products in the workbook with no cost line": len(set(made) - seen),
            "labour per unit summed": round(labour, 2)}


FILES = [
    ("ZSDIITM", "Products", "The product and its category. FGML is what makes Sage X3 value it at its standard cost.",
     "No", "No change"),
    ("YITC2", "Standard costs", "Material Cost and Labour Cost per unit. This is where labour and manufacturing goes in.",
     "Yes, in its own column", "New: replaces YITC. Load YITC2 only"),
    ("YA004SMR", "Stock", "Quantity, location and one price per line. It has no labour column.",
     "Yes, inside the price on made products", "No change: the price is already material + labour"),
    ("YA004BOMP", "BOMs", "Components and quantity per unit.", "No", "No change"),
    ("ZSDIROU2", "Routes", "Operations, work centres, set-up and run times. Times, not money. Used by works orders after "
     "go-live.", "Times only", "No change"),
]

SOURCES = {   # field: (what SDI puts in, where it comes from)
    "/": ("I", "Fixed, as the guide says"),
    "STOFCY": ("S01A", "Fixed, as the guide says"),
    "ITMREF": ("Sage X3 product code", "Access part code (ASC_PMA_TBL), through the one code rule the product file uses"),
    "CSTTYP": ("1", "Fixed, as the guide says"),
    "ITCSEQ": ("1", "The guide's note says 1; its example shows 5. Acuity to confirm"),
    "ITCDAT": ("First day of the cost year", "Fixed for each cost year, as in the original cost file"),
    "ITCSTRDAT": ("First day of the cost year", "Fixed for each cost year, as in the original cost file"),
    "ITCENDDAT": ("Last day of the cost year", "Fixed for each cost year, as in the original cost file"),
    "FIYNUM": ("3 for 2026, 4 for 2027", "Two lines per product, one per cost year. The guide says 3; Acuity to confirm 4 "
               "for 2027"),
    "MATCST": ("Material cost per unit", "James Ryan's figure: Access 'Standard material/purchase cost' (ASC_PMA_TBL.PMA_COST_MAT "
               "/ PMA_COST_MAT_PER). Where it's empty: average lot cost, last purchase price, then the BOM's material"),
    "LABCST": ("Labour and manufacturing per unit on made products (FGML); 0 on everything else",
               "In stock: Access's own labour (its month-end stock report's views, UDEF_LOT_LABOUR_COST_SUMMARY and _DETAIL). "
               "Not in stock: route time x Access's work-station rate, through every level of the BOM"),
    "CLCQTY": ("100", "The calculation quantity in the original cost file. The costs are per unit, not per 100"),
    "MATLEVCST": ("The same as Material Cost", "As the guide's example"),
    "LABLEVCST": ("The same as Labour Cost", "As the guide's example"),
}
GUIDE = {     # Acuity's YITC2_Guide.xlsx, 22 Dec: field -> (description, note)
    "/": ("", "Hard code to letter I"), "STOFCY": ("Site", "Hardcode to S01A"),
    "ITMREF": ("Product", "Product code for this cost record"), "CSTTYP": ("Cost Type", "Hard code to 1"),
    "ITCSEQ": ("Sequence no.", "Hard code to 1"), "ITCDAT": ("Date Calculated", "First day of financial year"),
    "ITCSTRDAT": ("To", "First day of financial year"), "ITCENDDAT": ("To", "Last day of financial year"),
    "FIYNUM": ("Fiscal year", "Hard code to 3"), "MATCST": ("Material Cost", "Material Cost"),
    "LABCST": ("Labour Cost", "Labour Cost"), "CLCQTY": ("Calculation Quantity", "Batch Size of Product"),
    "MATLEVCST": ("Material Cost Level", "Material cost"), "LABLEVCST": ("Labour Cost Level", "Labour Cost"),
}


def source_short(text):
    t = str(text or "")
    if t.startswith("Access's own labour"):
        return "Access's own labour (in stock)"
    if t.startswith("placeholder"):
        return "Route x rate (Access's figure comes from a placeholder route)"
    if "phantom twin" in t:
        return "Route x rate, from the sub-assembly it copies"
    if "no route of its own" in t:
        return "No route of its own: its components' labour only"
    return "Route x rate (not in stock)"


def mapping_workbook(set_dir, suffix="_SDI"):
    from collections import Counter
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    sys.path.insert(0, str(Path(__file__).resolve().parent))      # the build runs each step with python -I
    import workbook_style as st
    d = Path(set_dir)
    rows = lines(d / f"YITC2{suffix}.txt")
    text = lambda n: [ln.split(";") for ln in (d / n).read_bytes().decode("cp850").splitlines() if ln.strip()]
    item = {f[1]: f for f in text(f"ZSDIITM{suffix}.txt")}
    ws0 = load_workbook(d / "SDI_labour_and_manufacturing.xlsx", read_only=True)["Made products"]
    it = ws0.iter_rows(values_only=True)
    head = {h: i for i, h in enumerate(next(it))}
    made = [r for r in it if r and r[0]]
    cost = {}
    for r in rows:
        v = (float(r[9]), float(r[10]))
        if cost.setdefault(r[2], v) != v:
            raise SystemExit(f"STOP: {r[2]} has different costs in its cost years")
    name = lambda p: item[p][2] if p in item else ""

    stock_p = d / f"YA004SMR{suffix}.txt"
    stock, wrong = [], []
    for f in (text(stock_p.name) if stock_p.exists() else []):
        p = f[7]
        if p in item and item[p][0] == "FGML":
            q, price = float(f[11]), float(f[12])
            m, lab = cost.get(p, (0.0, 0.0))
            if abs(price - m - lab) > TOL:
                wrong.append(f"{p} priced {price} <> {m} + {lab}")
            stock.append([p, name(p), q, m, lab, price, q * m, q * lab, q * price])
    if wrong:
        raise SystemExit(f"STOP: {len(wrong)} made stock lines aren't priced at material + labour, e.g. {wrong[:3]}")
    tm, tl, tv = (sum(r[i] for r in stock) for i in (6, 7, 8))
    ex = next((r for r in stock if r[2] >= 20 and 20 <= r[3] <= 300 and 20 <= r[4] <= 300), stock[0] if stock else None)
    if ex:
        qty = sum(r[2] for r in stock if r[0] == ex[0])
    none = [r for r in made if float(r[2] or 0) < 0.01]      # 0, or a placeholder route's 0.0001 minutes
    on_hand = {r[0] for r in stock}

    wb = Workbook()
    ws = wb.active
    ws.title = "Read me"
    out = [("YITC2: how SDI fills Acuity's standard cost template",),
           (f"Generated by scripts/yitc2.py from the go-live set. Nothing is edited by hand; every re-run makes this again "
            "from that day's Access extract.",), (),
           ("WHERE LABOUR AND MANUFACTURING GOES",),
           ("Made products (FGML)", "Material Cost + Labour Cost = the product's standard cost. Labour Cost is one figure per "
            "product: set-up and run time for every operation on it and on the made parts inside it, at Access's rate per work "
            "station. Access has one rate per station, so labour, machine and overhead aren't split (agreed with Acuity)."),
           ("Raw materials, bought-in goods and sub-assemblies", "Material only. Labour Cost is 0. A sub-assembly's labour is "
            "counted in the made product that uses it."),
           ("Stock", "Stock carries a quantity and one price. On a made product the price is material + labour, and Sage X3 values "
            "it at the product's standard cost. So labour reaches stock through this cost file."), (),
           ("COUNTS",),
           ("Lines", f"{len(rows):,}: {len(cost):,} products, one line for each of {len({r[8] for r in rows})} cost years"),
           ("Made products", f"{len(made):,}: {len(made) - len(none):,} with labour, {len(none):,} with none or under 1p (tab 'Made, no labour')"),
           ]
    if stock:
        out += [("Made stock", f"{len(stock):,} lines worth £{tv:,.2f}: £{tm:,.2f} material and £{tl:,.2f} labour and "
                 "manufacturing. Every line's price equals material + labour."), (),
                ("AN EXAMPLE",),
                (f"Product {ex[0]}", f"{ex[1]}. Material £{ex[3]:,.4f} + labour £{ex[4]:,.4f} = standard £{ex[5]:,.4f}. "
                 f"{qty:,.0f} in stock, so £{qty * ex[5]:,.2f}: £{qty * ex[3]:,.2f} material and £{qty * ex[4]:,.2f} labour.")]
    out += [(), ("TABS",), ("Files", "What each load file holds, and whether it changes for labour."),
            ("Mapping", "Acuity's 14 fields: the guide's note, what SDI puts in, and where it comes from."),
            ("Data with Headings", "Every line of the load file, in Acuity's layout."),
            ("Made products", "Material, labour and standard for each made product, and where its labour came from."),
            ("Made, no labour", "Made products with nothing, or under 1p, in Labour Cost, for Simon to check. Those in stock come first.")]
    if stock:
        out.append(("Made stock", "Each made stock line split into material and labour."))
    for r in out:
        ws.append(list(r))

    ws = wb.create_sheet("Files")
    ws.append(["Load file", "What", "What it holds", "Does it carry labour?", "Change needed (note)"])
    for r in FILES:
        ws.append([r[0] + suffix if r[0] != "YITC2" else "YITC2" + suffix, *r[1:]])

    exr = next((r for r in rows if ex and r[2] == ex[0]), rows[0])
    ws = wb.create_sheet("Mapping")
    ws.append(["No.", "Field", "Description", "Acuity's guide note", "What SDI puts in", "Source", "Text in the file (example)"])
    for i, k in enumerate(FIELDS):
        ws.append([i + 1, k, GUIDE[k][0], GUIDE[k][1], *SOURCES[k], exr[i]])

    data = wb.create_sheet("Data with Headings")
    data.append(["ITMCOST"] * 14)
    data.append(list(FIELDS))
    data.append([GUIDE[k][0] for k in FIELDS])
    for r in rows:
        data.append(r[:9] + [float(r[9]), float(r[10]), int(r[11]), float(r[12]), float(r[13])])

    ws = wb.create_sheet("Made products")
    ws.append(["Product", "Description", "Material cost", "Labour cost", "Standard cost", "Labour source", "Operations",
               "Runs of 100+ min per unit", "In the stock file"])
    for r in made:
        ws.append([r[0], name(r[0]), float(r[1] or 0), float(r[2] or 0), float(r[3] or 0), source_short(r[4]),
                   r[head["Operations"]], r[head["Runs 100+ min/unit"]], "Yes" if r[0] in on_hand else "No"])

    ws = wb.create_sheet("Made, no labour")
    ws.append(["Product", "Description", "Material cost", "Labour cost", "Operations", "In the stock file", "Why there's no labour"])
    for r in sorted(none, key=lambda r: (r[0] not in on_hand, r[0])):
        ops = r[head["Operations"]] or 0
        ws.append([r[0], name(r[0]), float(r[1] or 0), float(r[2] or 0), ops, "Yes" if r[0] in on_hand else "No",
                   "No route of its own, and no timed route on its parts" if not ops else
                   "Its route in Access has next to no time on it, e.g. 'Route to clear down'"])

    if stock:
        ws = wb.create_sheet("Made stock")
        ws.append(["Product", "Description", "Quantity", "Material per unit (cost)", "Labour per unit (cost)", "Price in the stock file",
                   "Material value", "Labour value", "Stock value"])
        for r in stock:
            ws.append(r)
        ws.append(["Total", "", sum(r[2] for r in stock), None, None, None, tm, tl, tv])

    for ws in wb.worksheets:
        if ws.title == "Read me":
            st.style_readme(ws)
        elif ws is not data:
            st.style_table(ws)
        st.page_setup(ws, title_row=ws.title != "Read me")
    for i in (1, 2, 3):
        for c in data[i]:
            c.fill = st.HEAD_FILL if i == 2 else st.BAND_FILL
            c.font = Font(name=st.FONT, size=10, bold=True, color="FFFFFF" if i == 2 else st.NAVY)
            c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    for i, w in enumerate((9, 9, 24, 11, 13, 16, 12, 12, 11, 15, 13, 20, 20, 19)):
        data.column_dimensions[data.cell(1, i + 1).column_letter].width = w
    data.freeze_panes = "D4"
    data.auto_filter.ref = f"A3:N{data.max_row}"
    dst = d / f"YITC2{suffix}_mapping.xlsx"
    wb.save(dst)
    return {"workbook": dst.name, "made products": len(made), "with no labour or under 1p": len(none), "of them in stock": len({r[0] for r in none} & on_hand), "made stock lines": len(stock),
            "made stock value": round(tv, 2), "of it labour": round(tl, 2),
            "labour from": dict(Counter(source_short(r[4]) for r in made))}


def test():
    import tempfile
    from openpyxl import Workbook
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        write(d / "YITC_SDI.txt", [
            "I;S01A;MADE1;1;1;20260101;20260101;20261231;3;12.5;100;12.5".split(";"),
            "I;S01A;MADE1;1;1;20270101;20270101;20271231;4;12.5;100;12.5".split(";"),
            "I;S01A;BOUGHT;1;1;20260101;20260101;20261231;3;4.2;100;4.2".split(";")])
        wb = Workbook()
        ws = wb.active
        ws.title = "Made products"
        ws.append(["Product", "Material (James Ryan's field)", "Labour and manufacturing used", "New standard"])
        ws.append(["MADE1", 10.0, 2.5, 12.5])
        wb.save(d / "SDI_labour_and_manufacturing.xlsx")
        c = build(d)
        got = [ln.split(";") for ln in (d / "YITC2_SDI.txt").read_text(encoding="latin-1").splitlines()]
        assert got[0] == "I;S01A;MADE1;1;1;20260101;20260101;20261231;3;10;2.5;100;10;2.5".split(";"), got[0]
        assert got[1][8:] == ["4", "10", "2.5", "100", "10", "2.5"], got[1]
        assert got[2] == "I;S01A;BOUGHT;1;1;20260101;20260101;20261231;3;4.2;0;100;4.2;0".split(";"), got[2]
        assert all(len(x) == len(FIELDS) for x in got) and c["lines split"] == 2, c
        assert (d / "YITC2_SDI.txt").read_bytes().endswith(b"\r\n")
        wb = load_workbook(d / "SDI_labour_and_manufacturing.xlsx")
        ws = wb["Made products"]
        for j, h in enumerate(("Where it came from", "Operations", "Runs 100+ min/unit"), 5):
            ws.cell(1, j, h)
        for j, v in enumerate(("Access's own labour (its labour views, stock lots)", 3, 0), 5):
            ws.cell(2, j, v)
        wb.save(d / "SDI_labour_and_manufacturing.xlsx")
        write(d / "ZSDIITM_SDI.txt", [["FGML", "MADE1", "A made part", ""], ["FGSL", "BOUGHT", "A bought part", ""]])
        smr = "19;;S01A;20261231;{0};;1;{0};EA;4;EA;4;{1};EA;4;;;A001;A"
        write(d / "YA004SMR_SDI.txt", [smr.format("MADE1", "12.5").split(";"), smr.format("BOUGHT", "4.2").split(";")])
        c = mapping_workbook(d)
        assert (c["made stock lines"], c["made stock value"], c["of it labour"]) == (1, 50.0, 10.0), c
        got = load_workbook(d / "YITC2_SDI_mapping.xlsx")
        assert [x.value for x in got["Data with Headings"][2]] == list(FIELDS)
        assert got["Data with Headings"].max_row == 3 + 3 and got["Mapping"].max_row == 15
        write(d / "YA004SMR_SDI.txt", [smr.format("MADE1", "10").split(";")])
        try:
            mapping_workbook(d)
        except SystemExit as e:
            assert "aren't priced at material + labour" in str(e), e
        else:
            raise AssertionError("a made stock price that isn't the standard must STOP")
        write(d / "YITC_SDI.txt", ["I;S01A;MADE1;1;1;20260101;20260101;20261231;3;99;100;99".split(";")])
        try:
            build(d)
        except SystemExit as e:
            assert "don't equal material + labour" in str(e), e
        else:
            raise AssertionError("a standard that isn't material + labour must STOP")
    print("yitc2: ALL PASS")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("set_dir", nargs="?")
    ap.add_argument("--suffix", default="_SDI")
    ap.add_argument("--workbook", action="store_true", help="also write the mapping workbook")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args(argv)
    if a.test:
        return test()
    if not a.set_dir:
        ap.error("set_dir is required")
    done = build(a.set_dir, a.suffix)
    if a.workbook:
        done.update(mapping_workbook(a.set_dir, a.suffix))
    for k, v in done.items():
        print(f"   {k}: {v:,}" if isinstance(v, (int, float)) else f"   {k}: {v}")


if __name__ == "__main__":
    sys.exit(main())
