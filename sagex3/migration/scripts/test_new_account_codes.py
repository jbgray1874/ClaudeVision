"""Tests for run_transactions.give_code on made-up accounts. Run: python test_new_account_codes.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_transactions import GRIDS, give_code  # noqa: E402

bad = 0
N = dict(GRIDS)


def ok(c, t):
    global bad
    bad += not c
    print("PASS " if c else "FAIL ", t)


def order(kind, code, access):
    r = [""] * N[kind] + ["1", access, "", "0"]
    r[3] = code
    return r


def item(kind, code, access):
    r = [""] * N[kind] + ["INV", "20261201", access]
    r[2] = r[9 if kind == "BICX" else 10] = code
    return r


g = {"SOH": [order("SOH", "NEW01", "NEW01"), order("SOH", "ABC100", "ABC01")],
     "POH": [order("POH", "SHA500", "SHA01"), order("POH", "SHA500", "SHA01PL"), order("POH", "NEW01", "NEW01")],
     "BICX": [item("BICX", "NEW01", "NEW01")], "BISX": [item("BISX", "NEW01", "NEW01"), item("BISX", "XYZ500", "XYZ01")],
     "CHECK": [["SOH lines with no Sage account (x)", "1"], ["POH lines with no Sage account (x)", "3"],
               ["BICX items with no Sage account (x)", "1"], ["BISX items with no Sage account (x)", "1"]]}
h = give_code(g, "NEW01", "NEW100")
ok(h == {"Sales order": 1, "Purchase order": 1, "Customer item": 1, "Supplier item": 1}, "every kind of row is counted")
ok(g["SOH"][0][3] == g["POH"][2][3] == "NEW100" and g["SOH"][1][3] == "ABC100", "only that account's orders get the code")
ok((g["BICX"][0][2], g["BICX"][0][9], g["BISX"][0][2], g["BISX"][0][10]) == ("NEW100",) * 4 and g["BISX"][1][2] == "XYZ500",
   "ledger items: the account and the paying account")
ok([c[1] for c in g["CHECK"]] == ["0", "2", "0", "0"], "coded rows come off the 'no Sage account' count, the rest stay")
h = give_code(g, "SHA01PL", "SHA501")
ok(h == {"Purchase order": 1} and [r[3] for r in g["POH"]] == ["SHA500", "SHA501", "NEW100"],
   "two Access accounts on one code: only the one named moves")
ok(g["CHECK"][1][1] == "2", "a row that already had a code doesn't change the count")
ok(give_code(g, "NONE01", "NON500") == {}, "an account with nothing open gives nothing (the build stops)")
print("ALL PASS" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
