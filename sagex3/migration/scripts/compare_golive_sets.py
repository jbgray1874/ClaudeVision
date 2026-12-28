"""What changed between two go-live master data sets (21 Dec 2026, SCRUM-429).

James Ryan and Simon are changing stock, costs and routes in Access before cut-over. Each re-extract runs the same
logic (build_golive_set.py), so the new set differs from the last one only where Access changed. This lists exactly
those differences, product by product, so they can be checked and explained to Acuity before the load:

  Summary              counts for each kind of change
  Standard cost        products whose standard (YITC) moved, per cost year: before, after, difference
  Category             products whose category changed (e.g. FGML -> FGSL when marked customer-owned)
  Products             products added or removed
  BOMs                 parents whose BOM lines changed (components added / removed / quantity changed)
  Routes               products whose route changed (operations, set-up and run minutes)

Read-only: it reads two sets (folders or zips) and writes one workbook.

Usage: compare_golive_sets.py PREVIOUS NEW OUT.xlsx      (PREVIOUS / NEW: a set folder or its zip)
"""
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

FILES = ("ZSDIITM", "ZSDIITM_ADD", "YITC", "YA004BOMP", "ZSDIROU2")


def load(src):
    """{base name: text} for the five files we amend, from a folder or a zip; suffix-agnostic (_SDI or none)."""
    src = Path(src)
    if src.is_dir():
        items = {p.name: p.read_bytes() for p in src.iterdir() if p.suffix.lower() == ".txt"}
    else:
        z = zipfile.ZipFile(src)
        items = {Path(n).name: z.read(n) for n in z.namelist() if n.lower().endswith(".txt")}
    out = {}
    moved = []                       # 21 Dec (Marc): products whose category SDI Mig holds differently, in their own file
    for name, data in items.items():
        stem = name[:-4]
        if stem.upper().startswith("ZSDIITM_CATEGORY"):
            moved.append(data.decode("latin-1"))
            continue
        for base in FILES:
            rest = stem[len(base):]
            if stem == base or (rest.startswith("_") and not rest[1:].upper().startswith("ADD")
                                and stem.startswith(base)):
                out[base] = data.decode("latin-1")
    missing = [b for b in FILES if b not in out and b != "ZSDIITM_ADD"]
    if missing:
        raise SystemExit(f"STOP: {src} has no {', '.join(missing)} file")
    for text in moved:               # they are still products of the set: read them with the rest
        out["ZSDIITM"] = out["ZSDIITM"].rstrip("\r\n") + "\r\n" + text
    return out


def recs(text):
    return [ln.split(";") for ln in text.replace("\r\n", "\n").split("\n") if ln]


def products(s):
    p = {}
    for base in ("ZSDIITM", "ZSDIITM_ADD"):
        for r in recs(s.get(base, "")):
            if len(r) > 1 and r[1]:
                p[r[1]] = r[0]
    return p


def costs(s):
    """{(product, cost year): standard} - the last line of each product's year (by start date, then sequence)."""
    best = {}
    for r in recs(s["YITC"]):
        if len(r) < 10 or r[0] != "I":
            continue
        try:
            v = float(r[9] or 0)
        except ValueError:
            continue
        year = {"3": "2026", "4": "2027"}.get(r[8], r[8])
        key, k = (r[2], year), (r[6], int(r[4] or 0))
        if key not in best or k > best[key][0]:
            best[key] = (k, v)
    return {key: v for key, (k, v) in best.items()}


def boms(s):
    b = defaultdict(dict)
    for r in recs(s["YA004BOMP"]):
        if len(r) > 10:
            b[r[0]][r[8]] = b[r[0]].get(r[8], 0.0) + float(r[10] or 0)
    return b


def routes(s):
    tok = s["ZSDIROU2"].replace("\r\n", ";").split(";")     # 11-field records: CR/LF (28 Dec) or run together
    if tok and tok[-1] == "":
        tok.pop()
    if len(tok) % 11:
        raise SystemExit(f"STOP: ZSDIROU2 has {len(tok)} fields, not a multiple of 11")
    r = defaultdict(list)
    for i in range(0, len(tok), 11):
        x = tok[i:i + 11]
        r[x[0]].append((x[6], x[7], float(x[9] or 0), float(x[10] or 0)))
    return {p: sorted(v) for p, v in r.items()}


def compare(prev_src, new_src, out, before="Previous", after="New", added="added", removed="removed"):
    """before / after name the two sets in the headings; added / removed name a product in only one of them
    (21 Dec: also used to compare SDI's set built from Access with Acuity's files)."""
    a, b = load(prev_src), load(new_src)
    pa, pb = products(a), products(b)
    ca, cb = costs(a), costs(b)
    ba, bb = boms(a), boms(b)
    ra, rb = routes(a), routes(b)

    cost_rows = sorted(([k[0], k[1], pb.get(k[0], pa.get(k[0], "")), ca.get(k), cb.get(k),
                         round((cb.get(k) or 0) - (ca.get(k) or 0), 5)]
                        for k in set(ca) | set(cb) if abs((cb.get(k) or 0) - (ca.get(k) or 0)) > 0.00001
                        or (k in ca) != (k in cb)), key=lambda r: (-abs(r[5]), r[0], r[1]))
    cat_rows = sorted([p, pa[p], pb[p]] for p in set(pa) & set(pb) if pa[p] != pb[p])
    prod_rows = sorted([[p, added, pb[p]] for p in set(pb) - set(pa)] + [[p, removed, pa[p]] for p in set(pa) - set(pb)])
    bom_rows = []
    for p in sorted(set(ba) | set(bb)):
        x, y = ba.get(p, {}), bb.get(p, {})
        if x == y:
            continue
        what = ([f"+{c}" for c in sorted(set(y) - set(x))] + [f"-{c}" for c in sorted(set(x) - set(y))]
                + [f"{c} qty {x[c]:g}->{y[c]:g}" for c in sorted(set(x) & set(y)) if abs(x[c] - y[c]) > 1e-9])
        bom_rows.append([p, len(x), len(y), "; ".join(what)[:500]])
    rou_rows = []
    for p in sorted(set(ra) | set(rb)):
        x, y = ra.get(p, []), rb.get(p, [])
        if x == y:
            continue
        rou_rows.append([p, len(x), len(y), round(sum(o[2] for o in x), 3), round(sum(o[2] for o in y), 3),
                         round(sum(o[3] for o in x), 4), round(sum(o[3] for o in y), 4)])

    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    summary = [["What changed", "Count"], [f"Products {added}", sum(1 for r in prod_rows if r[1] == added)],
               [f"Products {removed}", sum(1 for r in prod_rows if r[1] == removed)],
               ["Category changed", len(cat_rows)], ["Standard cost changed (products)", len({r[0] for r in cost_rows})],
               ["  cost lines changed (product x cost year)", len(cost_rows)],
               ["BOMs changed", len(bom_rows)], ["Routes changed", len(rou_rows)],
               [], [f"{before} set", str(prev_src)], [f"{after} set", str(new_src)]]
    for r in summary:
        ws.append(r)
    sheets = [("Standard cost", ["Product", "Cost year", "Category", f"{before} standard", f"{after} standard",
                                 "Difference per unit"], cost_rows),
              ("Category", ["Product", before, after], cat_rows),
              ("Products", ["Product", "Where", "Category"], prod_rows),
              ("BOMs", ["Parent", f"{before} lines", f"{after} lines", "What differs (+ only in " + after.lower()
                        + ", - only in " + before.lower() + ")"], bom_rows),
              ("Routes", ["Product", f"{before} operations", f"{after} operations", f"{before} set-up min",
                          f"{after} set-up min", f"{before} run min/unit", f"{after} run min/unit"], rou_rows)]
    for title, head, rows in sheets:
        s = wb.create_sheet(title)
        s.append(head)
        for r in rows:
            s.append(r)
    for s in wb.worksheets:
        for c in s[1]:
            c.font = Font(bold=True)
        s.column_dimensions["A"].width = 34
    wb.save(out)
    return {r[0]: r[1] for r in summary[1:8]}


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    for k, v in compare(*sys.argv[1:4]).items():
        print(f"{k}: {v}")
