"""The difference between two master data sets as small load files, and the orders that wait for it (29 Dec).

    python patch_set.py --previous <zip> --current <zip> --out <zip> [--sales-orders <txt>] [--works-orders <txt>]

For when the target holds the previous set and won't take the whole current one: only the products, BOMs, routes and
costs that were added or changed, each written whole (every line of a changed BOM or route), in the current set's own
bytes. The order files hold every line of an order with a product the previous set doesn't have: the ones refused if
the orders went in without it. Stops unless previous + patch = current. A product only in the previous set can't be
removed by an import, so it is reported.
"""
import argparse
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

FILES = [("ZSDIITM", 1, "products"), ("YA004BOMP", 0, "BOMs"), ("ZSDIROU2", 0, "routes"), ("YITC2", 2, "costs")]
ROU_FIELDS = 11                       # until 28 Dec the routes file had no record separator: 11 fields after 11 fields
ENC = "cp850"


def split(data, stem):
    """The file's records, as text without the line end; the routes in either layout."""
    t = data.decode(ENC)
    if stem == "ZSDIROU2" and "\r\n" not in t:
        f = t.split(";")
        f = f[:-1] if len(f) % ROU_FIELDS == 1 and f[-1] == "" else f
        if len(f) % ROU_FIELDS:
            raise SystemExit(f"STOP: {stem} doesn't split into {ROU_FIELDS}-field records ({len(f)} fields)")
        return [";".join(f[i:i + ROU_FIELDS]) for i in range(0, len(f), ROU_FIELDS)]
    return [ln for ln in t.split("\r\n") if ln]


def by_code(lines, col):
    d = defaultdict(list)
    for ln in lines:
        d[ln.split(";")[col]].append(ln.rstrip(";"))
    return d


def load(path):
    z = zipfile.ZipFile(path)
    out = {}
    for stem, _, _ in FILES:
        n = [x for x in z.namelist() if x.rsplit("/", 1)[-1].startswith((stem + "_", stem + "."))]
        if len(n) != 1:
            raise SystemExit(f"STOP: {path} must hold exactly one {stem} file ({n})")
        out[stem] = split(z.read(n[0]), stem)
    return out


def build(previous, current):
    """{stem: lines to load}, {stem: (added, changed, only in the previous set)}, the products the previous set lacks."""
    patch, counts, new = {}, {}, set()
    for stem, col, _ in FILES:
        a, b = by_code(previous[stem], col), by_code(current[stem], col)
        added = {k for k in b if k not in a}
        changed = {k for k in b if k in a and a[k] != b[k]}
        patch[stem] = [ln for ln in current[stem] if ln.split(";")[col] in added | changed]
        counts[stem] = (len(added), len(changed), sorted(set(a) - set(b)))
        if stem == "ZSDIITM":
            new = added
        after = {**a, **by_code(patch[stem], col)}
        if {k: v for k, v in after.items() if k in b} != dict(b):
            raise SystemExit(f"STOP: {stem}: the previous set plus the patch isn't the current set")
    return patch, counts, new


def waiting(lines, new, product, order=None):
    """Lines naming a new product; with an order column, every line of those orders."""
    hit = [ln for ln in lines if ln.split(";")[product] in new]
    if order is None:
        return hit
    o = {ln.split(";")[order] for ln in hit}
    return [ln for ln in lines if ln.split(";")[order] in o]


def main():
    ap = argparse.ArgumentParser()
    for x in ("--previous", "--current", "--out"):
        ap.add_argument(x, required=True)
    ap.add_argument("--sales-orders")
    ap.add_argument("--works-orders")
    a = ap.parse_args()
    patch, counts, new = build(load(a.previous), load(a.current))
    out = [(f"{i}_{s}_update.txt", patch[s]) for i, (s, _, _) in enumerate(FILES, 1)]
    for path, name, prod, order in ((a.sales_orders, "5_YA004SOHPJ_refused_only.txt", 17, 3),
                                    (a.works_orders, "6_YA004MFG_refused_only.txt", 2, None)):
        if path:
            out.append((name, waiting(split(Path(path).read_bytes(), ""), new, prod, order)))
    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED) as z:
        for n, lines in out:
            z.writestr(n, "".join(ln + "\r\n" for ln in lines).encode(ENC))
    for s, _, what in FILES:
        add, ch, gone = counts[s]
        print(f"{what}: {add} added, {ch} changed, {len(patch[s])} lines" + (f"; only in the previous set: {gone[:5]}" if gone else ""))
    for n, lines in out[4:]:
        print(f"{n}: {len(lines)} lines")
    print("previous + patch = current: yes")


if __name__ == "__main__":
    sys.exit(main())
