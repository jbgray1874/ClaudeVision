"""Trace every line of the go-live load files back to the raw Access extract (22 Dec 2026, James Gray: "our data needs to
be rock solid"). Read-only, and it shares no code with the build: it reads the raw extract and the finished load files
only, applies the product-code rule (runbook 4.1) written out again here, and works each figure out again. A difference is listed, never
fixed. Exit code 1 if anything can't be explained by a named rule.

  1 extract   every query output is whole (starts and ends with its CHECK line / last grid); counts per grid; the route
              view against the route table itself (ASC_PLN_TBL).
  2 products  every product is an Access part, or the S copy of one; no duplicates; category is one of the four.
  3 BOMs      each product's component + quantity list = Access's ASC_BOM_TBL list, both ways (nothing lost, nothing extra).
  4 routes    each product's operations in order, set-up and run / per = ASC_PLN_TBL; placeholders zeroed are counted.
  5 costs     material = PMA_COST_MAT / PMA_COST_MAT_PER; customer-owned by its rule; the rest have no value in the field.
  6 labour    in stock: Access's own labour / quantity; not in stock: route x work-centre rate, rolled up the BOM again.
  7 stock     every line's product, quantity and location = the stock source; price = the rule for its category.

    python trace_to_access.py --extract <run>/extract --sql <sql folder> --set <set or unzipped folder> --stock-source <xlsx>
           [--book <the combined workbook, for the work-centre rates>] [--suffix _SDI]
"""
import argparse
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

BAD = []


def say(area, what, n=0, examples=()):
    print(f"  {'DIFF' if n else 'ok  '}  {area}: {what}" + (f" - {n:,}" if n else "") + (f"  e.g. {list(examples)[:5]}" if n else ""))
    if n:
        BAD.append((area, what, n))


def text(p):
    b = Path(p).read_bytes()
    return b.decode("utf-16" if b[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", errors="replace").replace("\r\n", "\n")


def grid(p, *labels):
    g = {x: [] for x in labels}
    for ln in text(p).split("\n"):
        k = ln.split("\t", 1)[0]
        if k in g:
            g[k].append([x.strip() for x in ln.split("\t")[1:]])
    return g


def key(s):
    """The Sage X3 code an Access code becomes (runbook 4.1), written out again here."""
    s = re.sub(r"[ &()\xa0]", "", s.strip().upper())
    return ALT.get(s) or re.sub(r"[^A-Z0-9-]", "", re.sub(r"[./_]", "-", s))


ALT = {}                 # two Access codes that become one: the one with a / drops it instead (the V7 rule, runbook 4.1)


def shared(codes):
    g = defaultdict(set)
    for c in codes:
        g[key(c)].add(c)
    for k, cs in g.items():
        for c in cs if len(cs) > 1 else ():
            n = key(c.replace("/", ""))
            if "/" in c and n not in g:
                ALT[re.sub(r"[ &()\xa0]", "", c.strip().upper())] = n


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def finish():
    print("\nRESULT:", "every line traced to Access" if not BAD else f"{len(BAD)} check(s) with differences")
    return 1 if BAD else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for x in ("--extract", "--sql", "--set"):
        ap.add_argument(x, required=True)
    ap.add_argument("--stock-source", help="the take-on lines the stock file was built from; without it stock isn't traced")
    ap.add_argument("--stock-sheet")
    ap.add_argument("--book", help="workbook with the work-centre rates (the combined one, or Access work-station rates ...xlsx)")
    ap.add_argument("--suffix", default="_SDI")
    a = ap.parse_args()
    ex, sq, st = Path(a.extract), Path(a.sql), Path(a.set)
    lines = lambda n: [x.split(";") for x in (st / f"{n}{a.suffix}.txt").read_bytes().decode("cp850").splitlines() if x.strip()]

    print("1 extract")
    P = grid(ex / "extract_products.txt", "CHECK", "ITEM", "MASTER", "USE", "BOM", "RATE")
    Q = grid(ex / "extract_routes.txt", "CHECK", "PLN", "ROU")
    C = grid(sq / "standard_material_cost.txt", "CHECK", "COST")
    O = grid(sq / "customer_owned_parts.txt", "CHECK", "CO")
    L = grid(sq / "access_lot_labour.txt", "CHECK", "LAB")
    print("     taken:", {n: g["CHECK"][0][1] for n, g in (("products and BOMs", P), ("routes", Q), ("material cost", C), ("customer-owned", O), ("labour", L))})
    print("     rows:", {"parts": len(P["ITEM"]), "BOM lines": len(P["BOM"]), "route operations": len(Q["PLN"]), "costs": len(C["COST"]), "customer-owned": len(O["CO"]), "lots with labour": len(L["LAB"])})
    say("extract", "each separate query ran to its end", *(lambda b: (len(b), b))([n for n, g in (("cost", C), ("customer-owned", O), ("labour", L)) if g["CHECK"][-1][0] != "done"]))
    say("extract", "last grid of the products query is there", int(not P["RATE"]))
    shared({r[0] for g in (P["ITEM"], P["MASTER"]) for r in g})
    part = {}
    for r in P["ITEM"] + P["MASTER"]:
        part.setdefault(key(r[0]), r[0])
    costcodes = {key(r[0]) for r in C["COST"]}
    miss = sorted(costcodes - set(part) - {""})
    say("extract", "every part in the cost query is in the product query", len(miss), miss)
    tab = lambda r: (key(r[0]), num(r[1]), num(r[2]), num(r[3]), num(r[4]), num(r[5]))
    # ASC_PLN_TBL as dumped (the timestamp column is left out by the query): 4 part, 6 route, 7 op, 8 sub-op, 11 text, 12 set-up, 13 run, 14 per
    pln = Counter((key(r[4]), num(r[6]), num(r[7]), num(r[8]), round(num(r[12]), 3), round(num(r[13]), 3), num(r[14])) for r in Q["PLN"])
    rou = Counter((key(r[0]), num(r[1]), num(r[3]), num(r[4]), round(num(r[8]), 3), round(num(r[9]), 3), num(r[10])) for r in Q["ROU"])
    d = (pln - rou) + (rou - pln)
    say("extract", "route view = route table, operation by operation", sum(d.values()), d)

    print("2 products")
    I = lines("ZSDIITM")
    cat = {r[1]: r[0] for r in I}
    say("products", "no code twice", len(I) - len(cat))
    say("products", "category is FGML, FGSL, RAWML or PHANT", sum(c not in ("FGML", "FGSL", "RAWML", "PHANT") for c in cat.values()))
    base = {}
    for x in cat:
        if x.endswith("S") and cat[x] == "FGML" and cat.get(x[:-1]) == "PHANT" and (key(x) not in part or key(x[:-1]) in part):
            base[x] = x[:-1]
    src = lambda x: key(base.get(x, x))
    no = [x for x in cat if src(x) not in part]
    say("products", f"every product is an Access part ({len(cat) - len(base):,}) or the S copy of one ({len(base):,})", len(no), no)
    co = {key(r[0]) for r in O["CO"]}
    wrong = [x for x in cat if key(x) in co and cat[x] != "FGSL"]
    say("products", "every customer-owned part is FGSL", len(wrong), wrong)

    def day(v):
        return v if len(v) == 8 and v.isdigit() else ""
    since = str(int(P["CHECK"][0][1][:4]) - 2) + P["CHECK"][0][1][5:7] + P["CHECK"][0][1][8:10]
    have = {src(x) for x in cat}
    live = {key(r[0]) for r in P["USE"] if num(r[1]) > 0 or num(r[3]) > 0 or num(r[4]) > 0 or num(r[5]) > 0}
    recent = {key(r[0]) for r in P["USE"] if max(day(r[6]), day(r[7]), day(r[8])) >= since}
    gone = sorted(live - have)
    say("products", f"every part with stock or an open order in Access is in the file ({len(live):,})", len(gone), gone)
    gone = sorted(recent - have)
    say("products", f"every part sold, bought or made since {since} is in the file ({len(recent):,})", len(gone), gone)

    print("3 BOMs")
    raw, got = defaultdict(Counter), defaultdict(Counter)
    for r in P["BOM"]:
        raw[key(r[0])][(key(r[1]), round(num(r[2]), 6))] += 1
    B = lines("YA004BOMP")
    for r in B:
        got[r[0]][(key(r[8]), round(num(r[10]), 6))] += 1
    lost = [x for x in cat if key(x) not in co and raw.get(src(x)) and x not in got]
    say("BOMs", "every live product with a BOM in Access has it", len(lost), lost)
    diff = [x for x in got if got[x] != raw.get(src(x), Counter())]
    say("BOMs", f"all {len(got):,} BOMs, {len(B):,} lines: same components, same quantities", len(diff),
        [(x, list((got[x] - raw[src(x)]).items())[:2], list((raw[src(x)] - got[x]).items())[:2]) for x in diff[:3]])
    print("     left out by rule: customer-owned", sum(1 for x in cat if key(x) in co and raw.get(key(x))))

    print("4 routes")
    ops, desc = defaultdict(list), defaultdict(list)
    for r in sorted(Q["PLN"], key=lambda r: (num(r[6]), num(r[7]), num(r[8]))):
        ops[key(r[4])].append((round(num(r[12]), 4), round(num(r[13]) / (num(r[14]) or 1), 4), r[11], num(r[13])))
    f = (st / f"ZSDIROU2{a.suffix}.txt").read_bytes().decode("cp850").replace("\r", "").replace("\n", "").split(";")
    f = f[:-1] if f[-1] == "" else f
    R = [f[i:i + 11] for i in range(0, len(f), 11)]
    say("routes", "file divides into whole records", int(len(f) % 11 != 0))
    mine = defaultdict(list)
    for r in R:
        mine[r[0]].append((round(num(r[9]), 4), round(num(r[10]), 4)))
    lost = [x for x in cat if key(x) not in co and ops.get(src(x)) and x not in mine]
    say("routes", "every live product with a route in Access has it", len(lost), lost)
    zeroed, diff = 0, []
    for x, m in mine.items():
        w = ops.get(src(x), [])
        same = len(m) == len(w)
        for p, q in zip(m, w) if same else ():
            if abs(p[0] - q[0]) < 1e-3 and abs(p[1] - q[1]) < 1e-3:
                continue
            if p[0] == 0 and p[1] <= 1e-4 and ("CLEAR" in q[2].upper() or q[3] >= 99999):
                zeroed += 1
            else:
                same = False
        if not same and Counter(m) != Counter((q[0], q[1]) for q in w):
            diff.append((x, m[:3], [q[:3] for q in w[:3]]))
    say("routes", f"all {len(mine):,} routes, {len(R):,} operations: same set-up and run times, same order", len(diff), diff)
    print("     placeholder ('route to clear down') operations given next to no time by rule:", zeroed)

    print("5 costs")
    field = {}
    for r in C["COST"]:
        v = num(r[1]) / (num(r[2]) if num(r[2]) > 1 else 1)
        field.setdefault(key(r[0]), set()).add(round(v, 5))
    Y = lines("YITC2")
    mat, lab = {}, {}
    years = defaultdict(set)
    for r in Y:
        mat.setdefault(r[2], num(r[9])), lab.setdefault(r[2], num(r[10]))
        years[r[8]].add((r[2], r[9], r[10]))
    say("costs", "one line per product per year, the same in both", int(len({frozenset(v) for v in years.values()}) != 1 or set(mat) != set(cat) or len(Y) != len(years) * len(cat)))
    used = zero = none = 0
    diff = []
    for x in cat:
        v = field.get(src(x), {0.0})
        if key(x) in co:
            zero += mat[x] == 0
            if mat[x] and not any(abs(mat[x] - q) < 6e-5 for q in v):
                diff.append((x, mat[x], v))
        elif max(v) > 0:
            used += 1
            if not any(abs(mat[x] - q) < 1.01e-4 for q in v):
                diff.append((x, mat[x], v))
        else:
            none += 1
    say("costs", f"James Ryan's figure exactly, on all {used:,} products that have one", len(diff), diff)
    print(f"     customer-owned at 0: {zero:,}; no value in his field, so the fallback is used: {none:,}")
    say("costs", "labour only on made products", sum(1 for x in cat if lab[x] and cat[x] != "FGML"))

    print("6 labour")
    q, v = defaultdict(float), defaultdict(float)
    for r in L["LAB"]:
        q[key(r[0])] += num(r[1])
        v[key(r[0])] += num(r[3]) + num(r[4])          # labour (set-up + run) + overhead, as the month-end report
    hold = {x for x in mine if ops.get(src(x)) and all("CLEAR" in o[2].upper() or o[3] >= 99999 for o in ops[src(x)])}
    made = [x for x in cat if cat[x] == "FGML"]
    direct = [x for x in made if q.get(src(x))]
    diff = [(x, lab[x], round(v[src(x)] / q[src(x)], 4)) for x in direct
            if x not in hold and abs(lab[x] - v[src(x)] / q[src(x)]) > 1e-3]
    say("labour", f"Access's own labour on made products in stock ({len([x for x in direct if x not in hold]):,}; "
                  f"{len([x for x in direct if x in hold])} more have a placeholder route, so none is taken)", len(diff), diff)
    if a.book:
        from openpyxl import load_workbook
        wb = load_workbook(a.book, read_only=True, data_only=True)
        ws = wb["Work centre rates" if "Work centre rates" in wb.sheetnames else "Rates"]
        rate = {r[4]: num(r[5]) for r in ws.iter_rows(min_row=2, values_only=True) if r[4]}
        mins = defaultdict(float)
        for r in R:
            mins[r[0]] += (num(r[9]) / 100 + num(r[10])) / 60 * rate.get(r[7], 0)
        tree = defaultdict(list)
        for r in B:
            if cat.get(r[8]) in ("FGML", "PHANT"):
                tree[r[0]].append((r[8], num(r[10])))
        memo = {}

        def roll(x, up=()):
            if x in up:
                return 0.0
            if x not in memo:
                memo[x] = mins[x] + sum(n * roll(c, up + (x,)) for c, n in tree[x])
            return memo[x]
        rest = [x for x in made if x not in set(direct) or x in hold]
        diff = [(x, lab[x], round(roll(x), 4)) for x in rest if abs(lab[x] - roll(x)) > 2e-3]
        say("labour", f"route time x Access's rate, rolled up the BOM, on the other {len(rest):,}", len(diff), diff)

    if not a.stock_source:
        print("7 stock: not in this set")
        return finish()
    print("7 stock")
    from openpyxl import load_workbook
    wb = load_workbook(a.stock_source, read_only=True, data_only=True)
    ws = wb[a.stock_sheet] if a.stock_sheet else wb.worksheets[0]
    S0 = [r for i, r in enumerate(ws.iter_rows(values_only=True)) if i > 1 and r[2] not in (None, "")]
    S1 = lines("YA004SMR")
    print(f"     source lines {len(S0):,}, load lines {len(S1):,}, quantity {sum(num(r[6]) for r in S0):,.4f} / {sum(num(r[11]) for r in S1):,.4f}")
    own = lambda c: c[:-1] if c.endswith("S") and c not in cat and c[:-1] in cat and c[:-1] in co else c   # customer-owned: no S copy
    A = Counter((own(key(str(r[2]))), round(num(r[6]), 4), str(r[12] or "").strip().upper()) for r in S0)
    Z = Counter((key(r[7]), round(num(r[11]), 4), r[17].strip().upper()) for r in S1)
    d = (A - Z) + (Z - A)
    say("stock", "every line: same product, quantity and location", sum(d.values()), d)
    say("stock", "every line's product is in the product file", sum(r[7] not in cat for r in S1), [r[7] for r in S1 if r[7] not in cat])
    how, diff = Counter(), []
    for r in S1:
        x, p = r[7], num(r[12])
        fv = field.get(src(x), {0.0}) if x in cat else {0.0}
        if key(x) in co:
            how["customer-owned at 0" if p == 0 else "customer-owned, valued"] += 1
        elif cat.get(x) == "FGML":
            how["made: material + labour"] += 1
            if abs(p - mat[x] - lab[x]) > 2e-4:
                diff.append((x, p, mat[x] + lab[x]))
        elif any(abs(p - q_) < 6e-5 for q_ in fv if q_ > 0):
            how["James Ryan's figure"] += 1
        elif max(fv) > 0:
            diff.append((x, p, fv))
        else:
            how["no figure in his field: the lot's own price"] += 1
    say("stock", "every price follows its rule", len(diff), diff)
    print("    ", dict(how), f"| value £{sum(num(r[11]) * num(r[12]) for r in S1):,.2f}")
    return finish()


if __name__ == "__main__":
    sys.exit(main())
