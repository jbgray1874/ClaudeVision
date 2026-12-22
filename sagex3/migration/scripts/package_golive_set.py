"""Zip a go-live set's load files, with the products whose category SDI Mig holds differently in their own file.

Marc (Acuity, 21 Dec 2026): "487 products already in SDI Mig have a different category here ... Sage X3 won't change a
category through an import, so these need changing in SDI Mig by hand ... For the moment please separate these out into
their own file."

So the zip carries the product file in two parts, same layout (ZSDIITM, 13 fields, cp850, CRLF), lines byte for byte
as the set has them:
  ZSDIITM_SDI.txt            every product whose category SDI Mig holds the same, or that SDI Mig doesn't hold yet
  ZSDIITM_CATEGORY_SDI.txt   products SDI Mig holds under another category (to change by hand in SDI Mig first)

The set folder keeps the whole product file: every reader (stock, comparisons, the live-run stock step) works from it,
and compare_golive_sets.load() reads a ZSDIITM_CATEGORY file back in with the rest when given a zip.

Usage: package_golive_set.py SET_DIR --x3-products products.csv --out ZIP [--suffix _SDI]
       (build_golive_set.py step 7 calls zip_load_files() itself.)
"""
import argparse
import csv
import io
import zipfile
from collections import Counter
from pathlib import Path

# 22 Dec: YITC2 (Acuity's cost template with a labour column, yitc2.py) replaces YITC in the zip
LOADS = ("ZSDIITM", "ZSDIITM_ADD", "YA004BOMP", "ZSDIROU2", "YITC2", "YA004SMR")


def x3_categories(path):
    """{product code: category} from the products pull (x3_api.py pull products): columns code, productCategory.code."""
    rows = list(csv.reader(io.StringIO(Path(path).read_text(encoding="utf-8-sig"))))
    head = [h.strip() for h in rows[0]]
    if "code" not in head or "productCategory.code" not in head:
        raise SystemExit(f"STOP: {path} has no 'code' and 'productCategory.code' columns (x3_api.py pull products)")
    ic, ik = head.index("code"), head.index("productCategory.code")
    return {r[ic].strip(): r[ik].strip() for r in rows[1:] if len(r) > max(ic, ik) and r[ic].strip()}


def split_products(data, x3):
    """(kept bytes, moved bytes, Counter of 'held -> new') - lines kept exactly, CRLF on each."""
    kept, moved, why = [], [], Counter()
    for line in data.split(b"\r\n"):
        if not line.strip():
            continue
        f = line.decode("cp850").split(";")
        held = x3.get(f[1].strip(), "") if len(f) > 1 else ""
        if held and held != f[0].strip():
            moved.append(line)
            why[f"{held} -> {f[0].strip()}"] += 1
        else:
            kept.append(line)
    join = lambda ls: b"".join(ln + b"\r\n" for ln in ls)
    return join(kept), join(moved), why


def zip_load_files(set_dir, names, zname, x3_products=None, suffix="_SDI"):
    """Write the zip; with x3_products the product file goes in two parts. Returns {name in zip: lines} and the why."""
    set_dir, inside, why = Path(set_dir), {}, Counter()
    with zipfile.ZipFile(zname, "w", zipfile.ZIP_DEFLATED) as z:
        for n in names:
            data = (set_dir / n).read_bytes()
            if x3_products and n == f"ZSDIITM{suffix}.txt":
                kept, moved, why = split_products(data, x3_categories(x3_products))
                z.writestr(n, kept)
                inside[n] = kept.count(b"\r\n")
                if moved:
                    m = f"ZSDIITM_CATEGORY{suffix}.txt"
                    z.writestr(m, moved)
                    inside[m] = moved.count(b"\r\n")
                continue
            z.write(set_dir / n, n)
            # ZSDIROU2 has no line breaks: 11 fields per operation, each ending ';'
            inside[n] = data.count(b";") // 11 if n.startswith("ZSDIROU2") else data.count(b"\r\n")
    return inside, why


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("set_dir")
    ap.add_argument("--x3-products")
    ap.add_argument("--one-product-file", action="store_true",
                    help="22 Dec: Sage X3's products are cleared first, so every product goes in one ZSDIITM")
    ap.add_argument("--out", required=True)
    ap.add_argument("--suffix", default="_SDI")
    a = ap.parse_args(argv)
    if bool(a.x3_products) == a.one_product_file:
        ap.error("give --x3-products, or --one-product-file for a clear and reload - one of the two")
    d = Path(a.set_dir)
    if (d / f"YITC{a.suffix}.txt").exists() and not (d / f"YITC2{a.suffix}.txt").exists():
        raise SystemExit(f"STOP: no YITC2{a.suffix}.txt in the set - run  yitc2.py {d}  first (Acuity's cost template)")
    names = [f"{s}{a.suffix}.txt" for s in LOADS if (d / f"{s}{a.suffix}.txt").exists()]
    inside, why = zip_load_files(d, names, a.out, a.x3_products, a.suffix)
    for n, c in inside.items():
        print(f"   {n}: {c:,} {'operations' if n.startswith('ZSDIROU2') else 'lines'}")
    for k, v in why.most_common():
        print(f"   category in SDI Mig -> in the set: {k}: {v}")
    print(f"Zip: {a.out}")


if __name__ == "__main__":
    main()
