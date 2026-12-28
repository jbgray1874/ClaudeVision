"""standard_material_cost.txt from extract_products.txt, so the cost query needn't be run as well (28 Dec 2026, SCRUM-414).

extract_products.sql already reads the same two columns of ASC_PMA_TBL (PMA_COST_MAT, PMA_COST_MAT_PER) into its USE grid.
Checked on 21 Dec, when both were run 26 minutes apart: 42,486 of 42,502 parts identical; the other 16 are part codes held twice in Access
in capitals and small letters, or with a trailing space, which the USE grid holds once at the higher figure (the build
takes the higher of two as well). The RATE grid comes after USE in the same script, so if it's there USE ran to its end;
without it this stops.

Usage: costs_from_products_extract.py extract_products.txt standard_material_cost.txt
"""
import sys
from pathlib import Path


def main(src, dst):
    rows = [ln.split("\t") for ln in Path(src).read_bytes().decode("utf-8-sig", "replace").split("\r\n")]
    at = [r[2] for r in rows if r[0] == "CHECK" and r[1:2] == ["as at"]]
    use = [r for r in rows if r[0] == "USE" and len(r) >= 21]
    if not at or not use or not any(r[0] == "RATE" for r in rows):
        raise SystemExit("STOP: the products extract isn't complete (as at, USE or RATE missing)")
    out = [f"CHECK\tas at\t{at[0]}"] + [f"COST\t{r[1]}\t{float(r[13] or 0):.5f}\t{r[17].strip()}" for r in use]
    out.append(f"CHECK\tdone\t{at[0]}")          # as sql/standard_material_cost.sql ends
    Path(dst).write_bytes(("\r\n".join(out) + "\r\n").encode("utf-8"))
    print(f"{len(use):,} costs as at {at[0]}, from the products extract")


if __name__ == "__main__":
    main(*sys.argv[1:3])
