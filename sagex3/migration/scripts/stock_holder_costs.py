"""Give opening stock the standard cost of the Access product that actually holds it (1 Jan, SCRUM-429).

Sage X3 codes can't hold spaces, so two Access products whose codes differ only by a space share one Sage X3 code. The
cost file keeps one cost per code, and it can be the other product's. Where one Access product holds all of a shared
code's stock and has its own "Standard material/purchase cost", that is the cost (James Ryan's rule), with no labour
if Access holds it as bought in or a material. A shared code whose stock is split between both is listed, not changed.

  python3 stock_holder_costs.py <run>/out --products extract_products.txt --standards standard_material_cost.txt
                                --costs YITC2_SDI.txt --to <new out folder> --cost-update <YITC2 update file>
                                [--set-cost PRODUCT=COST ...] [--leave-out PRODUCT ...]
Copies <run>/out to the new folder with those stock lines repriced, and writes only the cost lines that change.

--set-cost (2 Jan 2027): a bought-in product's cost James Ryan has decided, where the standard in Access is wrong. It
stops on a product we make (its cost has labour in it), or one that isn't in the cost file.

--leave-out (2 Jan 2027): a product that's now a service in Sage X3 (SERVI), which can't hold stock. Its lines come out, so
the total that loads is the total that's signed. The other lines keep their numbers, which match them to Access's lots.
"""
import argparse
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rebuild"))
from common import product_code  # noqa: E402

STEM = "YA004SMR_guide_MAPPED_clean_run"


def num(v):
    return float(v or 0)


def short(v):
    return f"{v:.5f}".rstrip("0").rstrip(".") or "0"


def tabs(p):
    return [x.rstrip("\r\n").split("\t") for x in open(p, encoding="utf-8-sig", errors="replace")]


def semis(p):
    return [x.split(";") for x in Path(p).read_bytes().decode("cp850").split("\r\n") if x]


def find(stock, products, standards, costs):
    """-> {code: (new material, new labour, Access product, its stock)}, [shared codes with split stock]"""
    kind = {r[1].strip(): r[2] for r in products if r[0] == "ITEM"}
    held, shared = defaultdict(dict), defaultdict(set)
    for r in products:
        if r[0] in ("ITEM", "USE"):
            shared[product_code(r[1])].add(r[1].strip())
        if r[0] == "USE" and num(r[2]) > 0:
            held[product_code(r[1])][r[1].strip()] = num(r[2])
    std = {r[1].strip(): num(r[2]) / (num(r[3]) if num(r[3]) > 1 else 1) for r in standards if r[0] == "COST"}
    now = {}
    for r in costs:
        now.setdefault(r[2], (num(r[9]), num(r[10])))
    fix, split = {}, []
    for code in sorted({r[7] for r in stock}):
        h = held.get(code, {})
        if len(shared[code]) < 2 or not h or code not in now:
            continue
        mat, lab = now[code]
        want = {c: std.get(c, 0.0) for c in h}
        if all(v == 0 or abs(v - mat) <= max(0.0006, mat * 0.001) for v in want.values()):
            continue
        if len(h) > 1:
            split.append((code, h, want))
            continue
        c, q = next(iter(h.items()))
        fix[code] = (round(want[c], 5), lab if kind.get(c) == "FGML" else 0.0, c, q)
    return fix, split


def decided(pairs, costs, products):
    """--set-cost -> {code: (material, 0, who, None)}"""
    kind = {product_code(r[1]): r[2] for r in products if r[0] == "ITEM"}
    now = {r[2]: r for r in costs}
    out = {}
    for pair in pairs:
        code, _, v = pair.rpartition("=")
        if code not in now or not num(v) > 0:
            raise SystemExit(f"STOP: --set-cost {pair}: no such product in the cost file, or no cost given")
        if kind.get(code) == "FGML" or num(now[code][10]):
            raise SystemExit(f"STOP: --set-cost {pair}: SDI makes this product, so its cost has labour in it")
        out[code] = (num(v), 0.0, "James Ryan", None)
    return out


def unfixed(stock, fix):
    """Codes whose stock still isn't at the cost of the Access product that holds it."""
    return sorted({r[7] for r in stock if r[7] in fix and abs(num(r[12]) - fix[r[7]][0] - fix[r[7]][1]) > 0.00001})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    for x in ("--products", "--standards", "--costs", "--to", "--cost-update"):
        ap.add_argument(x, required=True)
    ap.add_argument("--set-cost", action="append", default=[], metavar="PRODUCT=COST")
    ap.add_argument("--leave-out", action="append", default=[], metavar="PRODUCT")
    a = ap.parse_args(argv)
    src = Path(a.out)
    stock, costs = semis(src / f"{STEM}.txt"), semis(a.costs)
    fix, split = find(stock, tabs(a.products), tabs(a.standards), costs)
    fix.update(decided(a.set_cost, costs, tabs(a.products)))
    price = {c: short(v[0] + v[1]) for c, v in fix.items()}
    value = lambda rows: sum(num(r[9]) * num(r[12]) for r in rows)  # noqa: E731
    before, to = value(stock), Path(a.to)
    shutil.copytree(src, to, dirs_exist_ok=True)
    for code, (mat, lab, acc, _) in fix.items():
        mine = [r for r in stock if r[7] == code]
        old = value(mine)
        for r in mine:
            r[12] = price[code]
        print(f"{code}: cost is {acc!r}'s, {short(mat)} + labour {short(lab)}. {len(mine)} lines, {old:,.2f} -> {value(mine):,.2f}")
    for code, h, want in split:
        print(f"NOT CHANGED {code}: stock is split between " + ", ".join(f"{c!r} {q:g} at {short(want[c])}" for c, q in h.items()))
    gone = [r for r in stock if r[7] in a.leave_out]
    if set(a.leave_out) - {r[7] for r in gone}:
        raise SystemExit(f"STOP: --leave-out {sorted(set(a.leave_out) - {r[7] for r in gone})}: not in the stock file")
    for r in gone:
        print(f"LEFT OUT {r[7]}: line {r[6]}, {r[9]} at {r[12]} = {value([r]):,.2f}")
    stock = [r for r in stock if r[7] not in a.leave_out]
    (to / f"{STEM}.txt").write_bytes("".join(";".join(r) + "\r\n" for r in stock).encode("cp850"))
    w = load_workbook(to / f"{STEM}.xlsx")
    for s in w:
        for r in s.iter_rows():
            if len(r) > 17 and str(r[0].value) == "19" and r[7].value in price:
                r[12].value = float(price[r[7].value]) if isinstance(r[12].value, (int, float)) else price[r[7].value]
        for n in [r[0].row for r in s.iter_rows() if len(r) > 17 and str(r[0].value) == "19" and r[7].value in a.leave_out][::-1]:
            s.delete_rows(n)
    w.save(to / f"{STEM}.xlsx")
    new = []
    for r in costs:
        if r[2] in fix:
            m, lab = short(fix[r[2]][0]), short(fix[r[2]][1])
            if r[12:14] != r[9:11]:
                raise SystemExit(f"{r[2]}: the cost line's two pairs of costs differ, so it can't be repriced safely")
            new.append(r[:9] + [m, lab, r[11], m, lab] + r[14:])
    Path(a.cost_update).write_bytes("".join(";".join(r) + "\r\n" for r in new).encode("cp850"))
    print(f"Stock {before:,.2f} -> {value(stock):,.2f} ({value(stock) - before:,.2f}). {len(new)} cost lines to update")
    return 0


if __name__ == "__main__":
    sys.exit(main())
