"""Tests for patch_set.py on made-up products. Run: python test_patch_set.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import patch_set as P  # noqa: E402

bad = 0


def ok(c, t):
    global bad
    bad += not c
    print("PASS " if c else "FAIL ", t)


op = lambda p, n, t="5": f"{p};{n};S01A;2;2;4;5;W1;CUT;{t};1"
old = {"ZSDIITM": ["FGML;A;x", "FGSL;B;x", "FGSL;OLD;x"], "YA004BOMP": ["A;10;2;B;1", "A;10;2;C;1"],
       "ZSDIROU2": P.split((op("A", 10) + ";" + op("A", 20) + ";").encode(), "ZSDIROU2"),
       "YITC2": ["I;S;A;3;1", "I;S;A;4;1", "I;S;B;3;2", "I;S;B;4;2"]}
now = {"ZSDIITM": ["FGML;A;x", "FGML;B;x", "FGML;N;x"], "YA004BOMP": ["A;10;2;B;1", "N;10;2;B;1"],
       "ZSDIROU2": P.split((op("A", 10) + "\r\n" + op("A", 20) + "\r\n" + op("N", 10) + "\r\n").encode(), "ZSDIROU2"),
       "YITC2": ["I;S;A;3;1", "I;S;A;4;1", "I;S;B;3;2", "I;S;B;4;9", "I;S;N;3;5", "I;S;N;4;5"]}
ok(len(old["ZSDIROU2"]) == 2, "routes without a record separator are read as records")
p, c, new = P.build(old, now)
ok(new == {"N"} and p["ZSDIITM"] == ["FGML;B;x", "FGML;N;x"], "products: the new one and the one that changed, nothing else")
ok(c["ZSDIITM"][2] == ["OLD"], "a product only in the previous set is reported")
ok(p["YA004BOMP"] == now["YA004BOMP"], "a BOM that lost a component is sent whole")
ok(p["ZSDIROU2"] == [op("N", 10)], "routes: same route in either layout isn't a change")
ok(len(p["YITC2"]) == 4, "costs: every cost year of a changed product")
so = [";".join(["S", "", "", o] + [""] * 13 + [x, "d"]) for o, x in (("1", "A"), ("2", "N"), ("2", "B"), ("3", "B"))]
ok(P.waiting(so, new, 17, 3) == so[1:3], "sales orders: every line of an order with a new product")
ok(P.waiting(["S;10;N;q", "S;10;A;q"], new, 2) == ["S;10;N;q"], "works orders: only the new product's")
print("ALL PASS" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
