#!/usr/bin/env python3
"""finance_datasets.py: made-up lines only."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import finance_datasets as fd                                                                          # noqa: E402

bad = 0


def ok(c, what):
    global bad
    bad += not c
    print(("PASS  " if c else "FAIL  ") + what)


def stops(f, what):
    try:
        f()
        ok(False, what)
    except SystemExit:
        ok(True, what)


def lot(line, part, qty, value, bin_="AA01"):
    r = [""] * 22
    r[6], r[7], r[9], r[17], r[20] = str(line), part, str(qty), bin_, str(value)
    return r


def smr(line, code, qty, cost):
    r = [""] * 19
    r[6], r[7], r[9], r[12], r[17] = str(line), code, str(qty), str(cost), "A001"
    return r


def item(ref, audit, typ, gbp, ccy="£", amt=0, acc="AAA100"):
    return ["A01", acc, "NAME", typ, ref, audit, "20261201", "20261231", ccy, str(amt), str(gbp)]


def line(typ, doc, gbp, amt, ccy="GBP", acc="AAA100"):
    return [typ, doc, acc, "C01", "S01A", "20261231", ccy, str(gbp), str(amt), "20261201", acc, "20261231"]


a, b = fd.stock_sets([smr(1, "P-1", 4, 3), smr(2, "OWN", 1, 0)], [lot(2, "OWN", 1, 5), lot(1, "P/1", 4, 10, "")], {}, {"P-1": "FGML"}, {"OWN"})
ok(a[0][:3] == [1, "P-1", "P/1"] and a[0][6:] == [2.5, 10.0, 0.0, 10.0, "(none)"] and b[0][6:] == [3.0, 12.0, 0.0, 12.0, "A001"], "stock: each lot at what was paid, and at standard")
c, d = fd.stock_sets([smr(1, "P-1", 4, 3), smr(2, "OWN", 1, 0)], [lot(2, "OWN", 1, 5), lot(1, "P/1", 4, 10)], {}, {"P-1": "FGML"}, {"OWN"}, {"P-1": 0.5, "OWN": 9})
ok(c[0][6:10] == [3.0, 10.0, 2.0, 12.0] and d[0][6:10] == [3.0, 10.0, 2.0, 12.0], "stock: labour is added to Access's cost, and split out of ours")
ok(c[1][8] == d[1][8] == 0, "stock: no labour on a customer-owned product")
ok(a[0][4] == "Made" and b[1][4] == "Customer-owned", "stock: made and customer-owned are named")
ok(not fd.check("Stock", a, b, (1, 2, 5)), "stock: a different value isn't a fault, the quantity agrees")
ok(fd.check("Stock", a, fd.stock_sets([smr(1, "P-1", 5, 3), smr(2, "OWN", 1, 0)], [lot(2, "OWN", 1, 5), lot(1, "P/1", 4, 10)], {}, {}, set())[1], (5,)) == {5: 1},
   "stock: a different quantity is counted")
stops(lambda: fd.stock_sets([smr(9, "P", 1, 1)], [lot(1, "P", 1, 1)], {}, {}, set()), "stock: a line that isn't in Access stops it")
a, b = fd.ledger_sets([line("MINV", "INV1", 100, 100), line("MREC", "BACS", 30, 30), line("MREC", "BACS-2", 20, 20), line("MINV", "INV2", 17, 20, "EUR")],
                      [item("INV1", "1", "INV", 100), item("BACS", "2", "PAY", 30), item("BACS", "3", "PAY", 20), item("INV2", "4", "INV", 17, "EUR", 20)], "AGEDDR")
ok(not fd.check("Sales", a, b, range(1, 10)) and round(sum(r[8] for r in a), 2) == 67.0, "sales: payments come off, a repeated reference gets -2, currency kept")
a, b = fd.ledger_sets([line("MINV", "77", 50, 50), line("MJDT", "78", 5, 5)], [item("X", "77", "INV", 50), item("X", "78", "ADR", 5)], "AGEDCR")
ok(not fd.check("Purchase", a, b, range(1, 10)) and sum(r[8] for r in b) == 45, "purchases: matched on the audit number, a debit adjustment comes off")
ok(fd.check("Purchase", a, [r[:8] + [r[8] + 1, r[9]] for r in b], range(1, 10)) == {8: 2}, "a different amount is counted")
x = item("X", "79", "PAY", 9)
x[7] = "NULL"
a2, b2 = fd.ledger_sets([line("MPAY", "79", 9, 9)[:11] + ["20261201"]], [x], "AGEDCR")
ok(a2[0][6] == "" and not fd.check("Purchase", a2, b2, range(1, 10)), "no due date in Access: the item's own date isn't a fault")
ok(fd.check("Purchase", a2, [b2[0][:6] + ["05/12/2026"] + b2[0][7:]], range(1, 10)) == {6: 1}, "any other due date is")
stops(lambda: fd.check("Purchase", a, b[:1], (1,)), "a line in one set only stops it")
stops(lambda: fd.check("Purchase", a + a[:1], b, (1,)), "a repeated key stops it")
print("ALL PASS" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
