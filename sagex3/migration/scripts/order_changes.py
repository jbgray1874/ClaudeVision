"""What has changed since an order file was sent: new orders to load, and orders to correct by hand (30 Dec, James:
"can we produce just the extra transactions/changes as opposed to the entire file").

    python order_changes.py --sent YA004POH_SDI.txt --now YA004POH_SDI.txt --out <folder>

Works on the V2 layouts of YA004POH and YA004SOHPJ, which carry the Access order number (YA031MIGREF). Writes
<name>_new_orders.txt (whole orders the sent file didn't have, in the new file's own bytes) if there are any. An import
only creates orders, so an order that changed or closed can't be put right by loading it again: it would be there twice.
Those are printed, line by line, to correct in Sage X3. Works orders carry no number of ours: compare the extracts.
"""
import argparse
import sys
from collections import defaultdict
from pathlib import Path

ENC = "cp850"
KEY = {16: (2, 7), 23: (3, 16)}            # fields in the layout: (Access order number, line)
NAMES = {16: {4: "supplier", 5: "currency", 8: "product", 12: "quantity", 13: "date", 14: "price"},
         23: {4: "customer", 5: "order date", 6: "date", 17: "product", 20: "quantity", 21: "price"}}


def orders(data):
    lines = [ln for ln in data.decode(ENC).split("\r\n") if ln]
    width = {len(ln.split(";")) for ln in lines}
    if len(width) != 1 or not width <= set(KEY):
        raise SystemExit(f"STOP: not a V2 order file: {sorted(width)} fields")
    w = width.pop()
    d = defaultdict(dict)
    for ln in lines:
        f = ln.split(";")
        o, n = f[KEY[w][0]].strip(), f[KEY[w][1]].strip()
        if not o or n in d[o]:
            raise SystemExit(f"STOP: order '{o}' line {n}: no Access number, or the same line twice")
        d[o][n] = ln
    return d, w


def compare(sent, now):
    """(new orders' lines, orders no longer open, [(order, line, what changed)])"""
    a, w = orders(sent)
    b, w2 = orders(now)
    if w != w2:
        raise SystemExit("STOP: the two files aren't the same kind of order")
    new = [ln for o in b if o not in a for ln in b[o].values()]
    closed = [o for o in a if o not in b]
    changed = []
    for o in (o for o in a if o in b):
        for n in sorted(set(a[o]) | set(b[o]), key=float):
            x, y = a[o].get(n), b[o].get(n)
            if x == y:
                continue
            if x is None or y is None:
                f = (x or y).split(";")
                changed.append((o, n, ("line added: " if x is None else "line closed: ")
                                + ", ".join(f"{t} {f[i]}" for i, t in NAMES[w].items())))
            else:
                p, q = x.split(";"), y.split(";")
                changed.append((o, n, "; ".join(f"{NAMES[w].get(i, f'field {i + 1}')} {p[i]} -> {q[i]}"
                                                for i in range(w) if p[i] != q[i])))
    return new, closed, changed


def main():
    ap = argparse.ArgumentParser()
    for x in ("--sent", "--now", "--out"):
        ap.add_argument(x, required=True)
    a = ap.parse_args()
    new, closed, changed = compare(Path(a.sent).read_bytes(), Path(a.now).read_bytes())
    if new:
        Path(a.out).mkdir(parents=True, exist_ok=True)
        p = Path(a.out) / (Path(a.now).stem + "_new_orders.txt")
        p.write_bytes("".join(ln + "\r\n" for ln in new).encode(ENC))
        print(f"{p.name}: {len(new)} lines to load")
    else:
        print("No new orders")
    print(f"No longer open: {len(closed)} {' '.join(closed)}")
    print(f"Changed: {len({c[0] for c in changed})} orders")
    for o, n, t in changed:
        print(f"  {o} line {n}: {t}")


if __name__ == "__main__":
    sys.exit(main())
