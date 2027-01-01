"""Why opening stock differs from an earlier stock file: product by product, at every date a snapshot exists. Two tabs for a workbook.

    python stock_changes.py --was <old YA004SMR.txt> --was-date "7 Dec" --now <new YA004SMR.txt> --now-date "1 Jan"
        --s-codes <run>/out/phant_s_codes.csv --products <ZSDIITM> --groups <private groups.csv>
        [--at "15 Dec=eom:<Access month-end stock report .xls>"] [--at "21 Dec=use:<extract_products.txt>"] [--paid "7 Dec=4520871.43"]
        --add-to <workbook.xlsx> [--add-to <another.xlsx>]

  "Stock changes" ............ the total at each date, what fell and what came in between them, and the change by type of product
  "Stock changes by product" . every product that moved: quantity at each date, and how much is quantity and how much is cost
Every quantity is valued at the earlier file's cost (the new file's for a product that wasn't in it), so the quantity changes are
quantities only; the rest is the change in cost. STOPs unless the two add up to the difference between the files.
groups.csv: pattern,label in the order tried, matched on the start of the code. It names customers, so it stays out of git.
Reading the .xls needs xlrd.
"""
import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

GREY = PatternFill("solid", fgColor="D9D9D9")
KINDS = {"RAWML": "Other materials", "FGML": "Other made products", "FGSL": "Other bought-in products"}


def key(code):
    """One spelling for a product: Access and Sage X3 differ in punctuation and spaces."""
    return re.sub(r"[^A-Z0-9]", "", str(code).upper()) or str(code).strip()


def num(v):
    return float(v or 0)


def smr(path, base):
    qty, val = Counter(), Counter()
    for x in Path(path).read_bytes().decode("cp850").splitlines():
        r = x.split(";")
        if len(r) > 12:
            k = base.get(key(r[7]), key(r[7]))
            qty[k] += num(r[9])
            val[k] += num(r[9]) * num(r[12])
    return qty, val


def snapshot(kind, path):
    """Quantity, what was paid, and descriptions at one date: Access's month-end stock report, or the USE grid of a product extract."""
    qty, paid, text = Counter(), Counter(), {}
    if kind == "eom":
        import xlrd
        s = xlrd.open_workbook(path).sheets()[0]
        h = [str(v).strip() for v in s.row_values(0)]
        c, q, v, d = h.index("Part"), h.index("Quantity"), h.index("Lot Value"), h.index("Description")
        for r in (s.row_values(i) for i in range(1, s.nrows)):
            if r[q] != "":
                qty[key(r[c])] += num(r[q])
                paid[key(r[c])] += num(r[v])
                text.setdefault(key(r[c]), str(r[d]).strip())
    elif kind == "use":
        for x in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
            r = x.split("\t")
            if r[0] == "USE" and len(r) > 3 and num(r[2]):
                qty[key(r[1])] += num(r[2])
                paid[key(r[1])] += num(r[3])
    else:
        raise SystemExit(f"STOP: {kind} isn't a kind of snapshot (eom or use)")
    return qty, paid, text


def compare(was, now, middle, was_date, now_date):
    """-> dates, {date: qty}, unit cost per product, [(from, to, down, up, n down, n up)], rows per product"""
    (q0, v0), (q1, v1) = was, now
    dates = [was_date] + [m[0] for m in middle] + [now_date]
    Q = {was_date: q0, now_date: q1, **{m[0]: m[1] for m in middle}}
    codes = set().union(*Q.values())
    cost = {}
    for k in codes:
        if q0.get(k):
            cost[k] = v0[k] / q0[k]
        elif q1.get(k):
            cost[k] = v1[k] / q1[k]
        else:
            cost[k] = next((m[2][k] / m[1][k] for m in middle if m[1].get(k)), 0.0)
    steps = []
    for a, b in zip(dates, dates[1:]):
        d = [(Q[b].get(k, 0) - Q[a].get(k, 0)) * cost[k] for k in codes]
        steps.append((a, b, sum(x for x in d if x < -0.005), sum(x for x in d if x > 0.005), sum(x < -0.005 for x in d), sum(x > 0.005 for x in d)))
    rows = []
    for k in codes:
        change = v1.get(k, 0) - v0.get(k, 0)
        by_qty = (q1.get(k, 0) - q0.get(k, 0)) * cost[k]
        rows.append((k, [Q[d].get(k, 0) for d in dates], cost[k], v0.get(k, 0), v1.get(k, 0), change, by_qty, change - by_qty))
    total = sum(v1.values()) - sum(v0.values())
    if abs(sum(r[6] + r[7] for r in rows) - total) > 0.01 or abs(sum(s[2] + s[3] for s in steps) - sum(r[6] for r in rows)) > 1 + 0.005 * len(codes):
        raise SystemExit("STOP: the changes don't add up to the difference between the two files")
    return dates, Q, cost, steps, rows


def write(path, dates, Q, cost, steps, rows, kinds, names, text, groups, paid):
    wb = load_workbook(path)
    for t in ("Stock changes", "Stock changes by product"):
        if t in wb.sheetnames:
            del wb[t]
    label = lambda k: next((g for p, g in groups if k.startswith(key(p))), KINDS.get(kinds.get(k), "Other"))
    ws = wb.create_sheet("Stock changes")
    value = {d: sum(q * cost[k] for k, q in Q[d].items()) for d in dates}
    by_cost = sum(r[7] for r in rows)
    value_now = value[dates[-1]] + by_cost

    def table(head, lines, total=None):
        ws.append(head)
        for c in ws[ws.max_row]:
            c.font, c.fill, c.alignment = Font(bold=True), GREY, Alignment(wrap_text=True, vertical="top")
        for x in lines + ([total] if total else []):
            ws.append(x)
            for c in ws[ws.max_row][1:]:
                if isinstance(c.value, (int, float)):
                    c.number_format = "#,##0"
        if total:
            for c in ws[ws.max_row]:
                c.font = Font(bold=True)
        ws.append([])
    ws.append([f"Opening stock: why it has changed since {dates[0]}"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([f"Every quantity is valued at the cost in the {dates[0]} stock file, so these are changes in quantity. Changes in cost are shown on their own line."])
    ws.append([])
    table(["Date", "Products in stock", "Value at standard cost, £", "What was paid for it in Access, £"],
          [[d, sum(1 for q in Q[d].values() if q > 0), round(value[d]), round(paid[d]) if d in paid else None] for d in dates])
    table(["Between", "Products that fell", "Fell by, £", "Products that rose", "Rose by, £", "Net, £"],
          [[f"{a} and {b}", nd, round(dn), nu, round(up), round(dn + up)] for a, b, dn, up, nd, nu in steps],
          ["Total", None, round(sum(s[2] for s in steps)), None, round(sum(s[3] for s in steps)), round(sum(s[2] + s[3] for s in steps))])
    g = Counter()
    for r in rows:
        g[label(r[0])] += r[6]
    table(["Type of product", "Change, £"], [[k, round(v)] for k, v in sorted(g.items(), key=lambda x: x[1])] + [["Changes in cost", round(by_cost)]],
          ["Total change", round(value_now - value[dates[0]])])
    for L, w in zip("ABCDEF", (36, 18, 20, 20, 16, 16)):
        ws.column_dimensions[L].width = w
    s = wb.create_sheet("Stock changes by product")
    s.append(["Product", "Description", "Type"] + [f"Quantity, {d}" for d in dates]
             + ["Cost each used, £", f"Value, {dates[0]}, £", f"Value, {dates[-1]}, £", "Change, £", "From quantity, £", "From cost, £"])
    moved = sorted((r for r in rows if abs(r[5]) > 0.005 or len({round(q, 3) for q in r[1]}) > 1), key=lambda r: r[5])
    for k, qs, c, a, b, ch, x, y in moved:
        s.append([names.get(k, k), text.get(k, ""), label(k)] + [round(q, 3) for q in qs] + [round(c, 5), round(a, 2), round(b, 2), round(ch, 2), round(x, 2), round(y, 2)])
    for c in s[1]:
        c.font, c.fill, c.alignment = Font(bold=True), GREY, Alignment(wrap_text=True, vertical="top")
    for i, w in enumerate([24, 40, 26] + [12] * len(dates) + [12, 14, 14, 14, 14, 14]):
        s.column_dimensions[s.cell(1, i + 1).column_letter].width = w
    for r in s.iter_rows(min_row=2, min_col=len(dates) + 5):
        for c in r:
            c.number_format = "#,##0.00"
    s.freeze_panes, s.auto_filter.ref = "B2", s.dimensions
    wb.save(path)
    return value, g, by_cost, len(moved)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for o in ("--was", "--was-date", "--now", "--now-date", "--s-codes", "--products"):
        ap.add_argument(o, required=True)
    ap.add_argument("--groups", default="")
    ap.add_argument("--at", action="append", default=[])
    ap.add_argument("--paid", action="append", default=[])
    ap.add_argument("--add-to", action="append", required=True)
    a = ap.parse_args(argv)
    base = {key(r[1]): key(r[0]) for r in list(csv.reader(open(a.s_codes, encoding="utf-8-sig")))[1:] if len(r) > 1}
    kinds, names, text = {}, {}, {}
    for x in Path(a.products).read_bytes().decode("cp850").splitlines():
        r = x.split(";")
        if len(r) > 4:
            kinds.setdefault(key(r[1]), r[0])
            names.setdefault(key(r[1]), r[1])
            text.setdefault(key(r[1]), " ".join(t.strip() for t in r[2:5] if t.strip())[:80])
    middle, paid = [], {k.strip(): float(v) for k, v in (p.split("=", 1) for p in a.paid)}
    for m in a.at:
        date, src = m.split("=", 1)
        kind, path = src.split(":", 1)
        q, v, t = snapshot(kind, path)
        middle.append((date, q, v))
        paid[date] = sum(v.values())
        for k, x in t.items():
            text[k] = text.get(k) or x
    groups = [(r[0], r[1]) for r in csv.reader(open(a.groups, encoding="utf-8"))] if a.groups else []
    was, now = smr(a.was, base), smr(a.now, base)
    dates, Q, cost, steps, rows = compare(was, now, middle, a.was_date, a.now_date)
    for path in a.add_to:
        value, g, by_cost, n = write(path, dates, Q, cost, steps, rows, kinds, names, text, groups, paid)
    print({d: round(v) for d, v in value.items()}, "paid", {d: round(v) for d, v in paid.items()})
    for s in steps:
        print(f"{s[0]} to {s[1]}: fell {s[2]:,.0f} ({s[4]:,} products), rose {s[3]:,.0f} ({s[5]:,}), net {s[2] + s[3]:,.0f}")
    for k, v in sorted(g.items(), key=lambda x: x[1]):
        print(f"  {k}: {v:,.0f}")
    print(f"  Changes in cost: {by_cost:,.0f}\n{sum(was[1].values()):,.2f} to {sum(now[1].values()):,.2f}; {n:,} products listed")


if __name__ == "__main__":
    sys.exit(main())
