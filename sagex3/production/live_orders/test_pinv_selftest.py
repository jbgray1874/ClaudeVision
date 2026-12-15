"""Tests for pinv_selftest.py on made-up rows (no real supplier or invoice data)."""
import csv
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pinv_selftest as T  # noqa: E402

HEAD = ["Status", "Supplier (invoice)", "Sage X3 supplier", "Invoice", "Date", "PO numbers (invoice)", "Sage X3 POs",
        "Currency", "Net", "VAT", "Gross", "Reasons", "Work status", "Note", "By", "When", "Quantity checked against",
        "File", "Read", "Keyed in Access", "Gross agrees with Access"]
ACC = "Access PO line: delivered less rejected and invoiced (TEST)"
ROWS = [
    ["matched", "Supplier A", "SUP001", "INV1", "2026-12-01", "70001", "70001", "GBP", "10", "2", "12", "", "To do", "",
     "", "", ACC, "a.pdf", "", "2026-12-02", "yes"],
    ["check", "Supplier B", "SUP002", "INV2", "2026-12-01", "70002", "70002", "GBP", "10", "2", "12",
     "Line 1: price 5 on the invoice, 4 on the PO | Carriage 10.00 isn't on the PO", "To do", "", "", "", ACC, "b.pdf",
     "", "2026-12-03", "NO"],
    ["matched", "Supplier C", "SUP003", "INV3", "2026-12-01", "70003", "70003", "EUR", "10", "0", "10", "", "To do", "",
     "", "", ACC, "c.pdf", "", "no", ""],
    ["no_po", "Supplier D", "", "INV4", "2026-12-01", "", "", "GBP", "10", "2", "12", "No PO number on the invoice",
     "To do", "", "", "", ACC, "d.pdf", "", "no", ""],
    ["check", "Supplier E", "SUP005", "INV5", "2026-12-01", "70005", "70005", "GBP", "10", "2", "12",
     "Line 1: no delivery booked in Access for this PO line", "To do", "", "", "", ACC, "e.pdf", "", "no", ""],
    ["not_read", "", "", "", "", "", "", "", "", "", "", "Not an invoice: a statement", "To do", "", "", "", ACC,
     "f.pdf", "", "", ""],
]
fails = []


def ok(cond, what):
    print(("PASS  " if cond else "FAIL  ") + what)
    if not cond:
        fails.append(what)


with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "x.csv"
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEAD)
        w.writerows(ROWS)
    rows = T.read_csv(p)
    s = T.score(rows)
    s["rows"] = rows
    ok(s["n"] == 6 and s["access"] == 6, "reads every row, all matched against Access")
    ok(len(s["keyed"]) == 2 and len(s["agree"]) == 1 and len(s["differ"]) == 1, "keyed 2: agrees on 1, differs on 1")
    ok(len(s["misread"]) == 1 and s["misread"][0]["invoice"] == "INV2", "a gross not as keyed is a reading to check")
    ok(s["wrong"] == [], "a misread that isn't Matched isn't counted as a wrong match")
    r3 = copy.deepcopy(rows) if "copy" in dir() else None
    import copy as _cp
    r3 = _cp.deepcopy(rows)
    r3[0].update(status="not_read", reasons="A copy: the same invoice (INV1, same supplier and total) was read first from a.pdf")
    s3 = T.score(r3)
    ok(len(s3["copies"]) == 1 and len(s3["keyed"]) == 1 and "copies of a PDF" in T.summary_lines(s3)[1],
       "a copy of a PDF already read is left out of keyed / agree / differ and counted apart")
    import copy
    r2 = copy.deepcopy(rows)
    r2[0]["same_gross"] = "NO"                       # INV1 is Matched: now with a gross Finance didn't key
    s2 = T.score(r2)
    ok([r["invoice"] for r in s2["wrong"]] == ["INV1"], "Matched with a gross not as keyed = a wrong match (must be 0)")
    ok(any("must be 0): 1" in l for l in T.summary_lines(s2)), "and the summary says so")
    r4 = copy.deepcopy(rows)
    r4[0].update(status="check", same_gross="NO", reasons="Keyed in Access: Finance keyed a gross of 498.96, read 249.48 - check the reading")
    ok([r["invoice"] for r in T.score(r4)["wrong"]] == ["INV1"],
       "a Check only because Access's gross differs is still a wrong match (the rules alone would have Matched it)")
    ok(rows[1]["kinds"] == ["Price differs", "Carriage not on the PO"], "a Check's reasons sorted into kinds, in order")
    ok(rows[4]["kinds"] == ["Not booked in yet"], "no delivery booked = not booked in yet")
    ok([r["invoice"] for r in s["cases"]["S1"]] == ["INV1"], "S1 Matched and keyed")
    ok([r["invoice"] for r in s["cases"]["S2"]] == ["INV3"], "S2 Matched, not keyed")
    ok([r["invoice"] for r in s["cases"]["S10"]] == ["INV3"], "S10 foreign currency")
    ok([r["invoice"] for r in s["cases"]["S11"]] == ["INV4"] and len(s["cases"]["S12"]) == 1, "S11 No PO, S12 Not read")
    ok(not s["cases"]["S8"], "no credit note in the data: none found")
    out = Path(d) / "x_scorecard.xlsx"
    T.write_book(s, out)
    from openpyxl import load_workbook
    wb = load_workbook(out)
    ok(wb.sheetnames == ["Summary", "Keyed, screen differs", "Readings to check", "Check by kind", "No PO reasons",
                         "Session cases", "All"], "the workbook's sheets")
    ok(wb["All"].max_row == 7, "every invoice on 'All'")
    ok("agrees (Matched) on 1 (50%)" in wb["Summary"]["A3"].value, "the summary line on agreement")
    p2 = Path(d) / "y.csv"
    with open(p2, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEAD)
        w.writerow(ROWS[0][:16] + ["quantity received"] + ROWS[0][17:])
    s2 = T.score(T.read_csv(p2))
    ok("was OFF" in T.summary_lines(s2)[0], "warns when the download wasn't matched against Access")

print("ALL PASS" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
