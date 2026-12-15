"""Build the drawing register and the customs register on the server, straight from Access (read-only).

    "C:\\ClaudeVision\\sdi-intelligence-backend\\.venv\\Scripts\\python.exe" drawings_from_access.py

Why: Sage X3's API has no drawing fields (whole-schema check on SDI Mig and We are SDI, 14 Dec), so Live Orders takes
each product's drawing number and revision from SDI Intelligence's own register,
C:\\ProgramData\\SDI\\drawings\\product_drawings.csv (product, drawing, revision, goes_to):
  * existing parts: Access's part master (ASC_PMA_TBL: PMA_DRAWING, PMA_DRAWING_REV), read here, a one-off seed;
  * new parts: the Drawing No. and Rev boxes of the estimate, recorded by Estimate -> Sage X3 (est_to_x3.record_drawing).
Rows from estimates are kept: an estimate is newer than Access, so it wins for its product.

Same reading as the product build (rebuild/sql/extract_products.sql, #pma), same code rule (rebuild/common.product_codes,
over the part master and the product view together so the / rule lands on the same codes), and the same text rule
(x3_text). A PHANT product's S copy (code + S, where that code isn't already a product) carries the same drawing, as in
the build. Access is opened through the portal's own connection (SDI_DB_* in its .env) with ApplicationIntent=ReadOnly and
pyodbc readonly=True: nothing in Access is changed. The register is written to a temporary file and swapped in.

15 Dec (James Ryan, SCRUM-374): the same read also writes the customs register,
C:\\ProgramData\\SDI\\customs\\product_customs.csv (product, commodity_code, origin, check, source): Access's commodity
code (PMA_COMMODITY_CODE) and country of origin (PMA_ANAL_FIELD5) - what its commercial invoice prints - checked as the
product build checks them (common.customs_pair: 8 or 10 digits; a 2-letter country, UK as GB). SDI Sage X3 Search and
Commercial Invoices show them where Sage X3's product has none - Acuity's product template has no column for them yet.

    --dry-run       read and count, write nothing
    --out PATH      write somewhere else (default DRAWINGS_CSV, or the path above)
"""
import argparse
import csv
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "migration" / "rebuild"))
from common import customs_pair, product_codes, x3_text                      # noqa: E402

DRAWINGS_CSV = Path(os.environ.get("DRAWINGS_CSV", r"C:\ProgramData\SDI\drawings\product_drawings.csv"))
CUSTOMS_CSV = Path(os.environ.get("CUSTOMS_CSV", r"C:\ProgramData\SDI\customs\product_customs.csv"))
BACKEND = Path(os.getenv("SDI_BACKEND_DIR", r"C:\ClaudeVision\sdi-intelligence-backend"))
FROM_ACCESS = "Access part master (ASC_PMA_TBL), read by drawings_from_access.py"

SQL_PMA = """
SELECT LTRIM(RTRIM(PMA_PART_ONLY)) AS code,
       MAX(LTRIM(RTRIM(ISNULL(PMA_DRAWING, ''))))     AS drawing,
       MAX(LTRIM(RTRIM(ISNULL(PMA_DRAWING_REV, '')))) AS drawing_rev,
       MAX(LTRIM(RTRIM(ISNULL(PMA_COMMODITY_CODE, '')))) AS commodity,
       MAX(LTRIM(RTRIM(ISNULL(PMA_ANAL_FIELD5, ''))))    AS origin
FROM   dbo.ASC_PMA_TBL
WHERE  LTRIM(RTRIM(ISNULL(PMA_PART_ONLY, ''))) <> ''
GROUP BY LTRIM(RTRIM(PMA_PART_ONLY))
"""
SQL_ITM = ("SELECT LTRIM(RTRIM(ITMREF)), MAX(RTRIM(ISNULL(TCLCOD, ''))) FROM migration.vw_ITM "
           "WHERE LTRIM(RTRIM(ISNULL(ITMREF, ''))) <> '' GROUP BY LTRIM(RTRIM(ITMREF))")


def connect():
    """The portal's Access connection, read-only (as recon.py)."""
    if str(BACKEND) not in sys.path and BACKEND.is_dir():
        sys.path.insert(0, str(BACKEND))
    try:
        import config
        if not getattr(config, "DB_CONFIGURED", False):
            sys.exit("The portal has no Access connection set (SDI_DB_SERVER / SDI_DB_NAME in its .env).")
        conn = config.db_connection_string()
    except ImportError:
        conn = os.getenv("DRAWINGS_ACCESS_CONN", "")
        if not conn:
            sys.exit(f"No Access connection: the portal isn't at {BACKEND} (set SDI_BACKEND_DIR), "
                     "or set DRAWINGS_ACCESS_CONN.")
    import pyodbc
    if "applicationintent" not in conn.lower():
        conn = conn.rstrip(";") + ";ApplicationIntent=ReadOnly;"
    cn = pyodbc.connect(conn, readonly=True, timeout=20, autocommit=True)
    cn.timeout = 300
    return cn


def read_access(cn):
    """[(raw code, drawing, revision, commodity code, origin)] from the part master, and [(raw code, category)] from the
    product view."""
    cur = cn.cursor()
    pma = [tuple(str(x or "").strip() if i == 0 else str(x or "") for i, x in enumerate((list(row) + ["", ""])[:5]))
           for row in cur.execute(SQL_PMA).fetchall()]
    try:
        itm = [(str(r[0] or "").strip(), str(r[1] or "").strip()) for r in cur.execute(SQL_ITM).fetchall()]
    except Exception:                                  # no migration view on this database: the part master alone
        itm = []
    return pma, itm


def build(pma, itm):
    """{X3 code: (drawing, revision)} with the build's code and text rules, plus the PHANT S copies."""
    code, _ = product_codes([p[0] for p in pma] + [c for c, _ in itm])
    out = {}
    for raw, d, r, *_ in pma:
        x = code.get(raw)
        d, r = x3_text(d).strip(), x3_text(r).strip()
        if x and (d or r):
            out.setdefault(x, (d, r))
    known = set(code.values())
    phant = {code[c] for c, cat in itm if cat == "PHANT" and c in code}
    for x in sorted(phant & set(out)):
        s = x + "S"
        if s not in known and s not in out and len(s) <= 20:
            out[s] = out[x]
    return out


def build_customs(pma, itm):
    """{X3 code: (commodity code, origin, check)}, with the build's code rule and check, plus the PHANT S copies."""
    code, _ = product_codes([p[0] for p in pma] + [c for c, _ in itm])
    out = {}
    for raw, _d, _r, comm, orig in ((list(p) + ["", "", "", ""])[:5] for p in pma):
        x = code.get(raw)
        cc, co = customs_pair(comm, orig)
        if x and (cc[0] or co[0]):
            out.setdefault(x, (cc[0], co[0], "; ".join(t for t in (cc[1], co[1]) if t)))
    known = set(code.values())
    phant = {code[c] for c, cat in itm if cat == "PHANT" and c in code}
    for x in sorted(phant & set(out)):
        s = x + "S"
        if s not in known and s not in out and len(s) <= 20:
            out[s] = out[x]
    return out


def write_customs(path, customs):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["product", "commodity_code", "origin", "check", "source"])
        for x in sorted(customs):
            w.writerow([x, *customs[x], "Access part master (PMA_COMMODITY_CODE, PMA_ANAL_FIELD5)"])
    os.replace(tmp, path)


def read_register(path):
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def merge(access, existing):
    """Access rows, then every estimate row from the existing register on top (an estimate wins for its product)."""
    rows = {x: {"product": x, "drawing": d, "revision": r, "goes_to": FROM_ACCESS} for x, (d, r) in access.items()}
    kept = 0
    for r in existing:
        if (r.get("goes_to") or "").lower().startswith("estimate") and (r.get("product") or "").strip():
            x = r["product"].strip()
            rows[x] = {"product": x, "drawing": (r.get("drawing") or "").strip(),
                       "revision": (r.get("revision") or "").strip(), "goes_to": r["goes_to"]}
            kept += 1
    return [rows[x] for x in sorted(rows)], kept


def write(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["product", "drawing", "revision", "goes_to"])
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(DRAWINGS_CSV))
    ap.add_argument("--customs-out", default=str(CUSTOMS_CSV))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    cn = connect()
    try:
        pma, itm = read_access(cn)
    finally:
        cn.close()
    access = build(pma, itm)
    customs = build_customs(pma, itm)
    rows, kept = merge(access, read_register(a.out))
    print(f"Access part master: {len(pma):,} parts, {len(access):,} with a drawing or revision (S copies included)")
    print(f"Kept from estimates: {kept:,}")
    print(f"Customs: {sum(1 for v in customs.values() if v[0]):,} products with a commodity code, "
          f"{sum(1 for v in customs.values() if v[1]):,} with a country of origin, "
          f"{sum(1 for v in customs.values() if v[2]):,} to check (S copies included)")
    if a.dry_run:
        print(f"Dry run: {len(rows):,} products would be written to {a.out}")
        return 0
    write(a.out, rows)
    print(f"Register: {len(rows):,} products in {a.out}")
    write_customs(a.customs_out, customs)
    print(f"Customs register: {len(customs):,} products in {a.customs_out}")
    print("Next: Live Orders -> Regenerate.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
