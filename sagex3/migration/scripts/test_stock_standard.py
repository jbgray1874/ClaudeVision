"""Tests for how run_transactions.py prices made stock (28 Dec): made-up products only. Run: python test_stock_standard.py"""
import sys
import tempfile
from pathlib import Path

from openpyxl import Workbook, load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_transactions as T  # noqa: E402

bad = 0


def ok(c, t):
    global bad
    bad += not c
    print("PASS " if c else "FAIL ", t)


D = Path(tempfile.mkdtemp())
(D / "ZSDIITM_SDI.txt").write_text("PHANT;PANEL;x\nFGML;PANELS;x\nFGML;UNIT;x\nFGSL;BOLT;x\nFGSL;NOPRICE;x\n")
(D / "YITC_SDI.txt").write_text("".join(f"I;S01A;{p};1;1;2027{m};2027{m};20271231;4;{v};100;{v}\n" for p, v, m in (
    ("PANEL", 2, "0101"), ("PANELS", 5.5, "0101"), ("UNIT", 10, "0101"), ("BOLT", 0.25, "0101"), ("NOPRICE", 0, "0101"))))


def stock(*rows):
    wb = Workbook()
    ws = wb.active
    ws.title = "S"
    for p, q, c in rows:
        ws.append(["19", "", "S01A", "20261231", p, "", "1", p, "EA", q, "EA", q, c, "EA", "1", "", "", "A001", "A"])
    f = D / "s.xlsx"
    wb.save(f)
    return f


cost = lambda f: {r[7]: r[12] for r in load_workbook(f)["S"].iter_rows(values_only=True)}
f = stock(("PANEL", 3, 2), ("UNIT", 1, 7), ("BOLT", 4, 0), ("NOPRICE", 4, 0))
T.golive_standard_price(f, "S", 1, D)
ok(cost(f) == {"PANEL": 2, "UNIT": 10, "BOLT": 0, "NOPRICE": 0}, "a made product takes its standard; a line at 0 stays at 0 unless asked")
T.stock_on_s_copies(f, "S", 1, {"PANEL": "PANELS"}, lambda c: c == "PANEL")
ok(T.not_at_standard(f, "S", 1, D) == ["PANELS"], "stock moved to its S copy is caught while it's still at material only")
T.golive_standard_price(f, "S", 1, D)
ok(cost(f)["PANELS"] == 5.5 and not T.not_at_standard(f, "S", 1, D), "  ... and takes the S copy's standard, labour included")
f = stock(("BOLT", 4, 0), ("NOPRICE", 4, 0))
got = T.golive_standard_price(f, "S", 1, D, True)
ok(cost(f) == {"BOLT": 0.25, "NOPRICE": 0} and got[4] == (1, 1.0), "asked: a bought-in line at 0 takes Access's price; one with none stays at 0")
print("ALL PASS" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
