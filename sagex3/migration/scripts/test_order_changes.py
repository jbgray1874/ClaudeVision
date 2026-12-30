"""Tests for order_changes.py on made-up orders. Run: python test_order_changes.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import order_changes as C  # noqa: E402

bad = 0


def ok(c, t):
    global bad
    bad += not c
    print("PASS " if c else "FAIL ", t)


po = lambda o, n, q="1", p="5": ";".join(["S01A", "", o, "20261201", "SUP500", "GBP", "", n, "A", "A", "S01A", "EA", q, "20270105", p, ""])
f = lambda *x: "".join(ln + "\r\n" for ln in x).encode("cp850")
sent = f(po("1", "1000"), po("1", "2000"), po("2", "1000"), po("3", "1000"))
new, closed, ch = C.compare(sent, sent)
ok((new, closed, ch) == ([], [], []), "nothing changed gives nothing")
new, closed, ch = C.compare(sent, f(po("1", "1000", "7"), po("3", "1000"), po("3", "2000"), po("4", "1000"), po("4", "2000")))
ok(new == [po("4", "1000"), po("4", "2000")], "a new order is loaded whole")
ok(closed == ["2"], "an order no longer open is listed, not loaded")
ok([c[:2] for c in ch] == [("1", "1000"), ("1", "2000"), ("3", "2000")], "changed, closed and added lines are listed")
ok(ch[0][2] == "quantity 1 -> 7" and ch[1][2].startswith("line closed") and ch[2][2].startswith("line added"), "each says what changed")
so = ";".join(["S01A", "SON", "", "9"] + ["x"] * 12 + ["1000"] + ["A"] * 6)
ok(C.compare(f(so), f(so))[2] == [] and C.orders(f(so))[1] == 23, "the sales order layout reads too")
try:
    C.orders(f(po("", "1000")))
    ok(False, "a line with no Access number stops")
except SystemExit:
    ok(True, "a line with no Access number stops")
print("ALL PASS" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
