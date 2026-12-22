"""James Ryan's cost for every product: Access's "Standard material/purchase cost" into the go-live cost file (18 Dec).

James Ryan (director, mandated 16-18 Dec): "The value we want to be pulling over is the value in green from the
'standard material/purchase cost' field ... I would use the cost in that field for all stock, finished goods, WIP,
materials, the lot."  That field is ASC_PMA_TBL.PMA_COST_MAT, held per PMA_COST_MAT_PER units.

Rule, per product in the set's product files (ZSDIITM + ZSDIITM_ADD):
  customer-owned          James Ryan's field where he has set a value in Access, else 0 (James Gray, 21 Dec: "take
                          from Access SC ... James was updating these"; was 0 for all, the 17 Dec rule)
  the field above 0       that value per unit on EVERY cost line of the product (2026 and 2027), so whichever date
                          the stock take-on is posted at, the product is valued at it; a 2027 line (fiscal year 4) is
                          added where the product has none
  the field 0 or absent   the cost line is left as Acuity sent it (a 2027 line copies it) and the product is listed
                          (tab 'No value in the field') - there is no figure in the field to take
Nothing else in the file changes.

Values come from either
  --access-cost F --extract F  the output of sql/standard_material_cost.sql (today's Access) + any extract_products.txt
                               for the Sage X3 codes (common.product_codes, as the build), or
  --our-costs F.xlsx           a YITC workbook our build made: its 'Cost source' rows marked 'Access material cost'
                               (the same field, as at that extract)

Usage: python apply_standard_material_cost.py <amended set folder> [--suffix _SDI] (--access-cost F --extract F |
       --our-costs F.xlsx) [--customer-owned F.xlsx] [--stock-rows F.pkl]
Rewrites YITC<suffix>.txt in place and writes SDI_standard_material_cost.xlsx beside it (business data: not git).
"""
import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "rebuild"))


def read(path):
    return Path(path).read_bytes().decode("latin-1")


def num(v):
    s = f"{v:.5f}".rstrip("0").rstrip(".")
    return s or "0"


def field_from_access(cost_path, extract_path):
    from common import product_codes
    raw = {}
    for ln in read(cost_path).splitlines():
        f = [x.strip() for x in ln.split("\t")]
        if len(f) >= 4 and f[0] == "COST" and f[1]:
            try:
                v, per = float(f[2] or 0), float(f[3] or 0)
            except ValueError:
                continue
            raw[f[1]] = v / per if per > 1 else v
    if not raw:
        raise SystemExit(f"STOP: no COST rows in {cost_path} - is it the whole output of sql/standard_material_cost.sql?")
    codes = set(raw)
    for ln in read(extract_path).splitlines():
        f = ln.split("\t")
        if len(f) > 1 and f[0] in ("ITEM", "MASTER") and f[1].strip():
            codes.add(f[1].strip())
    code, _ = product_codes(sorted(codes))
    out = {}
    for a, v in raw.items():                          # several Access codes on one Sage X3 code: the highest value
        out[code[a]] = max(out.get(code[a], 0), v)
    return out, "sql/standard_material_cost.sql output"


def field_from_build(xlsx):
    from openpyxl import load_workbook
    wb = load_workbook(xlsx, read_only=True)
    out = {}
    for r in wb["Cost source"].iter_rows(min_row=2, values_only=True):
        if r and r[0] and str(r[4] or "").startswith("Access material cost"):
            out[str(r[0])] = float(r[3] or 0)
    return out, f"our build's cost file ({Path(xlsx).name}, rows sourced 'Access material cost')"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("set_dir")
    ap.add_argument("--suffix", default="_SDI")
    ap.add_argument("--access-cost")
    ap.add_argument("--extract")
    ap.add_argument("--our-costs")
    ap.add_argument("--kept-from", default="SDI's original cost import",
                    help="21 Dec: where the cost already in the set came from, for the Read me (build_golive_set.py "
                         "passes the build's Access sources when the set is built from Access)")
    ap.add_argument("--customer-owned-at-zero", action="store_true",
                    help="22 Dec: customer-owned at £0 whatever James Ryan's field holds - only for a trial set that must match the figures already sent. Off for the live run")
    ap.add_argument("--customer-owned", help="the amend_acuity_set.py workbook: its 'Products' codes stay at 0")
    a = ap.parse_args(argv)
    d = Path(a.set_dir)
    if a.access_cost:
        if not a.extract:
            raise SystemExit("STOP: --access-cost needs --extract for the Sage X3 codes")
        field, src = field_from_access(a.access_cost, a.extract)
    elif a.our_costs:
        field, src = field_from_build(a.our_costs)
    else:
        raise SystemExit("STOP: give --access-cost (+ --extract) or --our-costs")

    cat = {}
    for name in (f"ZSDIITM{a.suffix}.txt", f"ZSDIITM_ADD{a.suffix}.txt"):
        if (d / name).exists():
            for ln in read(d / name).split("\r\n"):
                if ln:
                    f = ln.split(";")
                    cat[f[1]] = f[0]
    co = set()
    if a.customer_owned:
        from openpyxl import load_workbook
        co = {str(r[0]) for r in load_workbook(a.customer_owned, read_only=True)["Products"].iter_rows(min_row=2, values_only=True) if r and r[0]}

    path = d / f"YITC{a.suffix}.txt"
    text = read(path)
    end = text.endswith("\r\n")
    lines = [ln.split(";") for ln in (text[:-2] if end else text).split("\r\n")]
    by = defaultdict(list)
    for i, f in enumerate(lines):
        by[f[2]].append(i)
    changed, kept, added, rows = [], [], [], []
    for x in sorted(cat):
        idx = by.get(x, [])
        before = [float(lines[i][9] or 0) for i in idx]
        if x in co:
            v = 0 if a.customer_owned_at_zero else field.get(x, 0)
            if v > 0:
                for i in idx:
                    lines[i][9] = lines[i][11] = num(v)
                if not any(lines[i][8] == "4" for i in idx):
                    lines.append(["I", "S01A", x, "1", "1", "20270101", "20270101", "20271231", "4", num(v), "100", num(v)])
                    added.append(x)
                rows.append([x, cat[x], max(before) if before else None, v, v, "customer-owned: James Ryan's field"])
            else:
                rows.append([x, cat[x], max(before) if before else None, field.get(x), 0,
                             "customer-owned: 0 in this set (his value goes in at the live run)" if field.get(x, 0) > 0 else
                             "customer-owned: 0 (no value in James Ryan's field)"])
            continue
        v = field.get(x, 0)
        if v > 0:
            for i in idx:
                lines[i][9] = lines[i][11] = num(v)
            note = "James Ryan's field"
            if not any(lines[i][8] == "4" for i in idx):
                lines.append(["I", "S01A", x, "1", "1", "20270101", "20270101", "20271231", "4", num(v), "100", num(v)])
                added.append(x)
            changed.append(x)
            rows.append([x, cat[x], max(before) if before else None, v, v, note])
        else:
            last = lines[max(idx, key=lambda i: (lines[i][8], lines[i][4]))] if idx else None
            if last and not any(lines[i][8] == "4" for i in idx):
                lines.append(["I", "S01A", x, "1", "1", "20270101", "20270101", "20271231", "4", last[9], "100", last[11]])
                added.append(x)
            kept.append(x)
            rows.append([x, cat[x], max(before) if before else None, field.get(x), float(last[9]) if last else None,
                         "no value in the field: cost already in the set kept" if last else "no value in the field and no cost line"])
    path.write_bytes(("\r\n".join(";".join(f) for f in lines) + ("\r\n" if end else "")).encode("latin-1"))

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    rm = wb.active
    rm.title = "Read me"
    by_cat = Counter(cat[x] for x in changed)
    for t in ["James Ryan's cost: Access's 'Standard material/purchase cost' in the go-live cost file (YITC)", "",
              f"Source: {src}.",
              f"Products in the set: {len(cat)}. Taking James Ryan's field: {len(changed)} ({dict(by_cat)}).",
              f"Customer-owned: {sum(1 for r in rows if r[5].startswith('customer'))} - "
              f"{sum(1 for r in rows if r[5] == "customer-owned: James Ryan's field")} take James Ryan's field, the rest 0.",
              f"No value in the field (0 or not in Access): {len(kept)} - the cost already in the set kept (from {a.kept_from}), listed on 'No value in the field'.",
              f"2027 cost lines (fiscal year 4) added: {len(added)}. Every cost line of a product taking the field carries "
              "it, 2026 and 2027, so the stock take-on is valued at it whatever its date."]:
        rm.append([t])
    rm["A1"].font = Font(bold=True, size=13)
    rm.column_dimensions["A"].width = 140
    H = PatternFill("solid", fgColor="F5D947")
    for name, sel in (("Every product", lambda r: True), ("No value in the field", lambda r: r[5].startswith("no value"))):
        ws = wb.create_sheet(name)
        ws.append(["Product", "Category", "Cost already in the set (highest line)", "James Ryan's field (per unit)", "Cost now", "Why"])
        for r in rows:
            if sel(r):
                ws.append(r)
        for c in ws[1]:
            c.font = Font(bold=True)
            c.fill = H
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
    wb.save(d / "SDI_standard_material_cost.xlsx")
    print(f"{src}: {len(field)} values. Products {len(cat)}: James Ryan's field {len(changed)} {dict(by_cat)}; "
          f"customer-owned: {sum(1 for r in rows if r[5].startswith('customer'))} "
          f"({sum(1 for r in rows if r[5] == "customer-owned: James Ryan's field")} at his field); no value in the field {len(kept)}; "
          f"2027 lines added {len(added)}")


if __name__ == "__main__":
    main()
