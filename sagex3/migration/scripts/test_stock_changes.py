"""Made-up stock: the changes split into quantity and cost, add up to the difference, and keep one product under one code."""
import tempfile
from pathlib import Path

from openpyxl import Workbook, load_workbook

import stock_changes as s


def smr(path, rows):
    path.write_bytes("".join(";".join(["19", "", "S01A", "20261231", p, "", str(i), p, "EA", str(q), "EA", str(q), str(c), "EA", str(q), "", "", "A001", "A"]) + "\r\n"
                             for i, (p, q, c) in enumerate(rows, 1)).encode("cp850"))


checks = {}
with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    smr(t / "old.txt", [("AA-1", 10, 5), ("AA-1", 10, 7), ("BB-2S", 4, 2), ("CC3", 1, 0)])
    smr(t / "new.txt", [("AA-1", 5, 6), ("CC3", 1, 9), ("DD-4", 3, 10)])
    (t / "s.csv").write_text("PHANT product,S copy\nBB-2,BB-2S\n", encoding="utf-8")
    (t / "p.txt").write_bytes(b"FGSL;AA-1;ALPHA;;\r\nPHANT;BB-2;BETA;;\r\nRAWML;CC3;GAMMA;;\r\nRAWML;DD-4;DELTA;;\r\n")
    (t / "use.txt").write_text("USE\tAA/1\t8\t40\nUSE\tBB 2\t4\t8\nUSE\tCC3\t1\t0\nUSE\tZZ\t0\t0\n", encoding="utf-8")
    (t / "g.csv").write_text("AA,Customer one\n", encoding="utf-8")
    wb = Workbook()
    wb.active.title = "Sign-off"
    wb.save(t / "w.xlsx")
    args = ["--was", str(t / "old.txt"), "--was-date", "7 Dec", "--now", str(t / "new.txt"), "--now-date", "1 Jan", "--s-codes", str(t / "s.csv"),
            "--products", str(t / "p.txt"), "--groups", str(t / "g.csv"), "--at", f"21 Dec=use:{t / 'use.txt'}", "--add-to", str(t / "w.xlsx")]
    s.main(args)
    s.main(args)          # a second run replaces the tabs
    w = load_workbook(t / "w.xlsx")
    checks["tabs added once, after the others"] = w.sheetnames == ["Sign-off", "Stock changes", "Stock changes by product"]
    rows = {r[0]: r for r in w["Stock changes by product"].iter_rows(min_row=2, values_only=True)}
    checks["Access and Sage X3 spellings are one product"] = rows["AA-1"][3:6] == (20, 8, 5)
    checks["an S copy counts with its product"] = rows["BB-2"][3:6] == (4, 4, 0)
    checks["quantity at the old cost, the rest is cost"] = rows["AA-1"][9:12] == (-90, -90, 0) and rows["CC3"][9:12] == (9, 0, 9)
    checks["a new product is all quantity"] = rows["DD-4"][9:12] == (30, 30, 0)
    flat = {r[0]: r for r in w["Stock changes"].iter_rows(values_only=True) if r[0]}
    checks["total change"] = flat["Total change"][1] == round((30 + 9 + 30) - (120 + 8))
    checks["private group label"] = flat["Customer one"][1] == -90
for k, ok in checks.items():
    print("PASS  " if ok else "FAIL  ", k)
print("ALL PASS" if all(checks.values()) else "FAILED")
raise SystemExit(0 if all(checks.values()) else 1)
