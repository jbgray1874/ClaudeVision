"""python scripts/test_acccod.py - Finance's customer list decides the accounting code. Made-up accounts only."""
import sys
import tempfile
from pathlib import Path

from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parent))
import acccod  # noqa: E402

bad = 0


def check(what, ok):
    global bad
    bad += not ok
    print(("ok    " if ok else "FAIL  ") + what)


with tempfile.TemporaryDirectory() as t:
    f = Path(t, "list.xlsx")
    w = Workbook()
    w.active.title = "Read me"                       # saved on its first sheet, as the 1 January list was
    w.active.append(["About this list"])
    d = w.create_sheet("List Data")
    for r in (["Sage Acc code", "Account Code", "User Sort 2"], ["AAA100", "AAA01", "ASSIGNED"],
              ["BBB100", "BBB01", "EURO"], ["CCC100", "CCC01", "NON - ASSIGNED"]):
        d.append(r)
    w.save(f)
    got = acccod.finance_list(f)
    check("the list is found on the second sheet", got == {"AAA01": "ASSIGNED", "BBB01": "EURO", "CCC01": "NON - ASSIGNED"})
    rows = [["DOM", c, "", "", "", "", "", "", "", "GBP", "", "", "", "", "", "", "STD"] for c in ("AAA100", "BBB100", "CCC100")]
    acccod.apply_rows(rows, [("AAA100", "AAA01"), ("BBB100", "BBB01"), ("CCC100", "CCC01")], got)
    check("assigned = ID, euro = EU, non-assigned = STD", [r[16] for r in rows] == ["ID", "EU", "STD"])
    w = Workbook()
    w.active.append(["nothing", "useful"])
    w.save(f)
    try:
        acccod.finance_list(f)
        check("stops when no sheet has the headings", False)
    except SystemExit:
        check("stops when no sheet has the headings", True)
print("ALL PASS" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
