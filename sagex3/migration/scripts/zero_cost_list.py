"""Every product at £0 cost in the set, what Access holds for it, and the financial impact (28 Dec 2026, SCRUM-414).

James Gray, 28 Dec: "we list all this and the financial impact in the files we present now". Rule (27 Dec): a cost comes
from Access - James Ryan's "Standard material/purchase cost" first; £0 only where Access has no price the build uses.
This lists, never changes, the cost file: any other figure Access holds (stock cost, last purchase price, old cost,
works cost) is shown beside the stock it would value, for someone to decide.

Usage: zero_cost_list.py SET --extract extract_products.txt --access-co customer_owned_parts.txt [--suffix _SDI]
       [--previous-extract extract_products.txt]     adds the customer-owned prices changed since that extract
Writes SET/SDI_costs_at_zero.xlsx: 'Costs at £0' and 'Customer-owned prices'.
"""
import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import Workbook

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "rebuild")]
from common import product_codes  # noqa: E402
from costs import FALLBACK_RATES, currency  # noqa: E402

TYPES = {"CO", "CO MTC", "CO GM"}
GROUPS = [   # (group, what it means)
    ("Customer-owned - stock cost in Access", "Average cost of the lots in stock. Not used unless SDI decides to."),
    ("Customer-owned - last purchase price only", "Last priced purchase order line, in £."),
    ("Customer-owned - old or works cost only", "PMA_COST or PMA_WORKS_COST. Check before using: several look wrong."),
    ("Customer-owned - no figure in Access", "Nothing to take."),
    ("Not customer-owned - old or works cost only", "PMA_COST or PMA_WORKS_COST. Check before using."),
    ("Not customer-owned - no figure in Access", "No standard, stock cost, purchase price or BOM to cost it from."),
]


def grid(path):
    return [ln.split("\t") for ln in Path(path).read_bytes().decode("utf-8-sig", "replace").split("\r\n") if ln]


def f(v):
    try:
        return float(v or 0)
    except ValueError:
        return 0.0


def per(cost, n):
    return cost / n if n > 1 else cost


def access(rows, rates):
    """{Access code: figures} from the USE grid of extract_products.sql."""
    out = {}
    for r in rows:
        if r[0] != "USE" or len(r) < 21:
            continue
        cur = currency(r[15])
        rate = 1.0 if cur == "GBP" else rates.get(cur, 0.0)
        out[r[1]] = dict(field=per(f(r[13]), f(r[17])), lot=f(r[3]) / f(r[2]) if f(r[2]) > 0 else 0.0, po=f(r[14]) * rate,
                         old=per(f(r[18]), f(r[19])), works=f(r[20]), qty=max(f(r[2]), 0.0), so=f(r[4]), pol=f(r[5]), wo=f(r[6]),
                         last=max(r[7].strip(), r[8].strip(), r[9].strip()))
    return out


def merge(codes, A):
    m = defaultdict(float)
    m["last"] = ""
    for c in codes:
        a = A.get(c)
        if not a:
            continue
        for k in ("qty", "so", "pol", "wo"):
            m[k] += a[k]
        for k in ("field", "lot", "po", "old", "works"):
            m[k] = max(m[k], a[k])
        m["last"] = max(m["last"], a["last"])
    return m


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("set")
    ap.add_argument("--extract", required=True)
    ap.add_argument("--access-co", required=True)
    ap.add_argument("--previous-extract")
    ap.add_argument("--suffix", default="_SDI")
    a = ap.parse_args(argv)
    st = Path(a.set)
    lines = lambda n: [ln.split(";") for ln in (st / n).read_bytes().decode("cp850").split("\r\n") if ln]
    item = {r[1]: r for r in lines(f"ZSDIITM{a.suffix}.txt")}
    cost = {}
    for r in lines(f"YITC2{a.suffix}.txt"):
        cost[r[2]] = max(cost.get(r[2], 0.0), f(r[9]) + f(r[10]))
    rows = grid(a.extract)
    rates = dict(FALLBACK_RATES)
    rates.update({r[1].strip(): f(r[3]) for r in rows if r[0] == "RATE" and len(r) > 3 and f(r[3])})
    A = access(rows, rates)
    co = {r[1].strip() for r in grid(a.access_co) if r[0] == "CO" and any(x.strip() in TYPES for x in r[2:])}
    if not A or not co:
        raise SystemExit("STOP: no USE rows in the extract, or no customer-owned rows in the list")
    code, _ = product_codes(sorted({r[1] for r in rows if r[0] in ("ITEM", "MASTER", "USE") and len(r) > 1} | co))
    back = defaultdict(list)
    for acc, x in code.items():
        back[x].append(acc)
    src = lambda x: back.get(x) or (back.get(x[:-1]) if x.endswith("S") else None) or []      # an S copy: its sub-assembly
    name = lambda x: " ".join(t for t in item[x][2:5] if t).strip()

    out = []
    for x in item:
        if cost.get(x, 0.0) > 0:
            continue
        acc = src(x)
        m = merge(acc, A)
        own = any(c in co for c in acc)
        if own and m["lot"] > 0:
            g, fig, why = 0, m["lot"], "stock cost"
        elif own and m["po"] > 0:
            g, fig, why = 1, m["po"], "last purchase price"
        elif m["old"] > 0 or m["works"] > 0:
            g = 2 if own else 4
            fig, why = (m["works"], "works cost") if m["works"] > 0 else (m["old"], "old cost")
        else:
            g, fig, why = (3 if own else 5), None, ""
        out.append((g, x, acc[0] if acc else "", name(x), item[x][0], "Yes" if own else "No", m["qty"], m["so"] + m["pol"] + m["wo"],
                    fig, why, round(fig * m["qty"], 2) if fig else None, m["last"]))
    out.sort(key=lambda r: (r[0], -(r[10] or 0), -r[6], -r[7], r[1]))

    wb = Workbook()
    ws = wb.active
    ws.title = "Costs at £0"
    head = ["Group", "Sage X3 product", "Access part", "Description", "Category", "Customer-owned", "Stock in Access",
            "Open order lines", "Figure Access holds (£ each)", "Where from", "Stock value at that figure (£)", "Last used"]
    ws.append(["Summary", "Products", "In stock", "On an open order", "Stock value at Access's figure (£)", "What it means"])
    for i, (g, what) in enumerate(GROUPS):
        s = [r for r in out if r[0] == i]
        if s:
            ws.append([g, len(s), sum(r[6] > 0 for r in s), sum(r[7] > 0 for r in s), round(sum(r[10] or 0 for r in s), 2), what])
    ws.append(["Total", len(out), sum(r[6] > 0 for r in out), sum(r[7] > 0 for r in out), round(sum(r[10] or 0 for r in out), 2),
               "Not in the cost file. Listed for a decision."])
    ws.append([])
    ws.append(head)
    for r in out:
        ws.append([GROUPS[r[0]][0]] + list(r[1:]))

    # customer-owned products and James Ryan's price
    P = access(grid(a.previous_extract), rates) if a.previous_extract else {}
    w2 = wb.create_sheet("Customer-owned prices")
    w2.append(["Sage X3 product", "Access part", "Description", "Price in the cost file (£ each)", "Price at the previous extract (£ each)",
               "Stock in Access", "Stock value (£)", "What happened"])
    n = Counter()
    res = []
    for x in item:
        acc = src(x)
        if not any(c in co for c in acc):
            continue
        now, was = cost.get(x, 0.0), merge(acc, P)["field"] if P else None
        if now <= 0 and not was:
            continue
        what = "Price in Access: in the cost file" if now > 0 else "Priced at the previous extract, now £0 in Access: £0 in the cost file"
        n[what] += 1
        q = merge(acc, A)["qty"]
        res.append([x, acc[0], name(x), now, was, q, round(now * q, 2), what])
    for r in sorted(res, key=lambda r: (r[7], r[0])):
        w2.append(r)
    wb.save(st / "SDI_costs_at_zero.xlsx")
    print(f"   products {len(item):,}; at £0 {len(out):,}")
    for i, (g, _) in enumerate(GROUPS):
        s = [r for r in out if r[0] == i]
        print(f"     {g}: {len(s):,}, in stock {sum(r[6] > 0 for r in s):,}, open order {sum(r[7] > 0 for r in s):,}, "
              f"stock at that figure £{sum(r[10] or 0 for r in s):,.2f}")
    for k, v in n.items():
        print(f"     {k}: {v}")
    return out


if __name__ == "__main__":
    main()
