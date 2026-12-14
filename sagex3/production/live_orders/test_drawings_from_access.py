"""Checks for drawings_from_access.py with a stand-in Access connection (no database needed).

    python test_drawings_from_access.py
"""
import csv
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import drawings_from_access as D                                             # noqa: E402

fails = 0


def check(name, ok):
    global fails
    print(("PASS  " if ok else "FAIL  ") + name)
    fails += 0 if ok else 1


class Cur:
    def __init__(self, pma, itm):
        self.pma, self.itm, self.last = pma, itm, None

    def execute(self, sql):
        self.last = self.pma if "ASC_PMA_TBL" in sql else self.itm
        return self

    def fetchall(self):                                  # pyodbc gives rows, not bare values
        return [r if isinstance(r, tuple) else (r,) for r in self.last]


class Conn:
    def __init__(self, pma, itm):
        self.c = Cur(pma, itm)

    def cursor(self):
        return self.c

    def close(self):
        pass


PMA = [("DAVE8", "123456", "A"), ("abc.1", "D-77", ""), ("NODRG", "", ""), ("PH1", "9001", "B"),
       ("X/1", "555", "C"), ("Ø10 ROD", "R 1", "2")]
ITM = [("DAVE8", "PHANT"), ("ABC.1", "FGML"), ("X-1", "FGML"), ("PH1", "PHANT"), ("PH1S", "FGML"), ("Ø10 ROD", "PHANT")]

pma, itm = D.read_access(Conn(PMA, ITM))
check("reads the part master and the product view", len(pma) == 6 and itm[0] == ("DAVE8", "PHANT"))
acc = D.build(pma, itm)
check("DAVE8 keeps drawing and revision", acc.get("DAVE8") == ("123456", "A"))
check("code rule: abc.1 -> ABC-1", acc.get("ABC-1") == ("D-77", ""))
check("a part with no drawing or revision is left out", "NODRG" not in acc)
check("the / rule: X/1 becomes X1 where X-1 is already a product", acc.get("X1") == ("555", "C") and "X-1" not in acc)
check("a PHANT's S copy carries its drawing", acc.get("DAVE8S") == ("123456", "A"))
check("no S copy for a product that isn't PHANT", "ABC-1S" not in acc and "X1S" not in acc)
check("no S copy where code+S is already a product", "PH1S" not in acc)
check("code rule drops the symbol, text rule keeps the drawing", acc.get("10ROD") == ("R 1", "2"))

with tempfile.TemporaryDirectory() as t:
    out = Path(t) / "drawings" / "product_drawings.csv"
    out.parent.mkdir()
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["product", "drawing", "revision", "goes_to"])
        w.writerow(["DAVE8", "999999", "Z", "estimate DAVE8 (Estimate -> Sage X3, 14 Dec)"])
        w.writerow(["NEWPART", "777", "1", "estimate NEWPART"])
        w.writerow(["OLD", "1", "1", "SDI Drawing Number / SDI Revision Number (import template)"])
    rows, kept = D.merge(acc, D.read_register(out))
    by = {r["product"]: r for r in rows}
    check("estimate rows kept (2)", kept == 2)
    check("an estimate wins over Access for its product", by["DAVE8"]["drawing"] == "999999")
    check("a new estimate-only part stays", "NEWPART" in by)
    check("old non-estimate rows are replaced by Access", "OLD" not in by)
    D.write(out, rows)
    back = D.read_register(out)
    check("written and read back, sorted", [r["product"] for r in back] == sorted(by))
    check("no temporary file left", not any(p.suffix == ".tmp" for p in out.parent.iterdir()))

print("ALL PASS" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
