"""Made-up rows only. Barred sales orders (Access type SBAR) never reach the load, whatever their status."""
import tempfile
from pathlib import Path

import run_transactions as rt

N = dict(rt.GRIDS)["SOH"]


def row(order, status):
    r = [""] * (N + 3)
    r[N], r[N + 2] = order, status
    return r


def ok(what, good):
    print(("PASS  " if good else "FAIL  ") + what)
    return good


def stops(*a, **k):
    try:
        rt.barred_orders(*a, **k)
    except SystemExit as e:
        return str(e)
    return ""


soh = [row("001", "B"), row("001", "B"), row("002", ""), row("003", "H"), row("004", "B"), row("005", "")]
g = {"SOH": soh, "SBAR": [["001"], ["002 "]]}
with tempfile.TemporaryDirectory() as d:
    f = Path(d) / "barred.txt"
    f.write_text("001\n002\n")
    good = [ok("the type decides, not the status (002 is blank, 004 is B and stays)", rt.barred_orders(g) == ["001", "002"]),
            ok("one Customer Services want is kept", rt.barred_orders(g, keep=["002"]) == ["001"]),
            ok("an older extract takes the list from a file", rt.barred_orders({"SOH": soh}, str(f)) == ["001", "002"]),
            ok("no list at all stops the build", "barred" in stops({"SOH": soh})),
            ok("a barred order already left out of the extract (no part code) is no problem",
               rt.barred_orders({"SOH": soh, "SBAR": [["001"], ["009"]]}) == ["001"]),
            ok("a list from a file that doesn't match the extract stops it", "002" in stops({"SOH": soh[:2]}, str(f))),
            ok("keeping an order that isn't barred stops it", "004" in stops(g, keep=["004"]))]
print("ALL PASS" if all(good) else f"{good.count(False)} FAILED")
raise SystemExit(0 if all(good) else 1)
