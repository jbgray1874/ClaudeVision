"""Tests for finance_signoff.py on made-up figures. Run: python test_finance_signoff.py"""
import contextlib
import io
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import finance_signoff as fs  # noqa: E402

bad = 0


def ok(c, t):
    global bad
    bad += not c
    print("PASS " if c else "FAIL ", t)


def aged(kind, acc, typ, ccy, foreign, gbp):
    return "\t".join([kind, "A01", acc, "NAME", typ, "1", "1", "20261201", "20261231", ccy, str(foreign), str(gbp)])


def item(typ, acc, ccy, gbp, amt):
    return ";".join([typ, "1", acc, "C01", "S01A", "20270101", ccy, str(gbp), str(amt), "20261201"])


def run(bicy=None, smr_qty="2", price="5"):
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        smr = ["SMR"] + [""] * 23
        smr[8], smr[10], smr[21] = "P1", "2", "8"
        poh = ["POH"] + [""] * 19
        poh[5], poh[7], poh[11 + 1], poh[13 + 1], poh[16] = "GBP", "P1", "3", "5", "500"
        cred = list(poh)
        cred[14], cred[16] = "-7", "501"
        x = ["CHECK\tas at\t2027-01-01 06:42:13", "\t".join(smr), "\t".join(poh), "\t".join(cred),
             aged("AGEDDR", "AAA100", "INV", "£", 0, 100), aged("AGEDDR", "AAA100", "CRN", "£", 0, 30),
             aged("AGEDDR", "BBB100", "INV", "EUR", 20, 17), aged("AGEDCR", "CCC500", "INV", "£", 0, 50),
             aged("AGEDCR", "CCC500", "ADR", "£", 0, 20)]
        (t / "x.txt").write_text("\n".join(x), encoding="utf-8")
        w = lambda n, rows: (t / n).write_bytes(("\r\n".join(rows) + "\r\n").encode("cp850"))
        w("YA004BICY_1.txt", bicy or [item("MINV", "AAA100", "GBP", 100, 100), item("MCRN", "AAA100", "GBP", 30, 30),
                                      item("MINV", "BBB100", "EUR", 17, 20)])
        w("YA004BISY_1.txt", [item("MINV", "CCC500", "GBP", 50, 50), item("MJDT", "CCC500", "GBP", 20, 20)])
        s = [""] * 18
        s[4], s[9], s[12] = "P1", smr_qty, "6"
        w("YA004SMR_1.txt", [";".join(s)])
        p = [""] * 16
        p[2], p[5], p[12], p[14] = "500", "GBP", "3", price
        c = list(p)
        c[14] = "0"
        w("po.txt", [";".join(p), ";".join(c)])
        b = io.StringIO()
        with contextlib.redirect_stdout(b):
            code = fs.main(["--extract", str(t / "x.txt"), "--out", str(t), "--xlsx", str(t / "o.xlsx"), "--po", str(t / "po.txt"),
                            "--gap", "1"])
        return code, b.getvalue()


code, said = run()
ok(code == 0 and "AGREES" in said, "matching figures agree, a credit order at 0 and stock at another price included")
ok("Sales ledger | Total, in £ | 3 | 3 | 87.00 | 87.00" in said, "credits come off the sales ledger")
ok("Purchase ledger | Total, in £ | 2 | 2 | 30.00 | 30.00" in said, "a debit adjustment comes off the purchase ledger")
ok("501 is a credit of 21.00" in said, "the credit order is named")
ok("Products at least 1 apart: 1" in said, "a product at another price is listed")
code, said = run(bicy=[item("MINV", "AAA100", "GBP", 100, 100), item("MINV", "BBB100", "EUR", 17, 20)])
ok(code == 1 and "Sales ledger AAA100" in said, "a missing credit stops it, and names the account")
code, said = run(bicy=[item("MINV", "AAA100", "GBP", 100, 100), item("MCRN", "AAA100", "GBP", 30, 30),
                       item("MINV", "BBB100", "EUR", 17, 21)])
ok(code == 1 and "EUR" in said, "a different currency amount stops it even when sterling agrees")
ok(run(smr_qty="3")[0] == 1, "a different stock quantity stops it")
ok(run(price="6")[0] == 1, "a different order price stops it")
# 1 Jan: the stock reconciliation. 2 made at 10 (4 of it labour) that cost 8 in all; 5 bought at 3 that cost 20; 1 customer-owned at 7
lot = lambda code, qty, cost: ["", "", "", "", "", "", "", code, "", str(qty), "", "", str(cost)]                  # noqa: E731
acc = lambda p: [""] * 20 + [str(p)]                                                                              # noqa: E731
cats, costs = {"MADE": "FGML", "BUY": "FGSL", "OWN": "FGSL", "ODD": "SERVI"}, {"MADE": 4.0, "BUY": 9.0}
paid, step, ours = fs.bridge([lot("MADE", 2, 10), lot("BUY", 5, 3), lot("OWN", 1, 7)], [acc(8), acc(20), acc(0)], cats, costs, {"OWN"})
ok((paid, ours) == (28.0, 42.0) and step == {"labour": (1, 8.0), "FGML": (1, 4.0), "FGSL": (1, -5.0), "RAWML": (0, 0.0), "owned": (1, 7.0)},
   "the stock steps: labour on made products only, customer-owned on its own, and they add up")
for rows, why in (([lot("NEW", 1, 1)], "a product not in the product file stops it"), ([lot("ODD", 1, 1)], "so does a category with no step")):
    try:
        fs.bridge(rows, [acc(1)], cats, costs, set())
        ok(False, why)
    except SystemExit:
        ok(True, why)
print("ALL PASS" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
