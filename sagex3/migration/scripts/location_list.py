"""Sage X3's stock locations for SDI, as Jim's export of 7 Dec 2026 has them (2,475), for a run whose Locations.xlsx is missing.

    python location_list.py <run>/ref/Locations.xlsx

The structure is in runbook section 7: 70 racking aisles of 33 bays, goods in, despatch, external stores, A001, and the four
INT locations (to be deleted, so they get no stock). Sage X3 has no aisle EE or GF and no bay above 33.
A fresh export from Sage X3 is always better: use it when there is one.
"""
import sys

from openpyxl import Workbook

AISLES = [a + b for a in "ABCDEFGHIJKL" for b in "ABCDEF" if a + b not in ("EE", "GF")]


def locations():
    rows = [(f"{a}{n:02d}", "BARD") for a in AISLES for n in range(1, 34)]
    rows += [(f"A{n:02d}{level}", "GDSIN") for n in range(1, 37) for level in "LU"]
    rows += [(f"{row}{n:03d}", "GDSIN") for row in "BC" for n in range(1, 37)]
    rows += [(f"T{n:03d}", "DESP") for n in range(1, 9)]
    rows += [(c, "EXT") for c in ("ALDE", "BARD", "HARD", "LOGX", "PION", "PNCL", "SYST", "TPSM")]
    rows += [("A001", "WH01")] + [(c, "INT") for c in ("DESP", "GDIN", "WH01", "WH02")]
    return rows


if __name__ == "__main__":
    rows = locations()
    if len(rows) != 2475 or len({r[0] for r in rows}) != 2475:
        raise SystemExit(f"STOP: {len(rows)} locations, not 2,475")
    wb = Workbook()
    wb.active.append(["Site", "Location", "Location type"])
    for code, kind in rows:
        wb.active.append(["S01A", code, kind])
    wb.save(sys.argv[1])
    print(f"{len(rows):,} locations")
