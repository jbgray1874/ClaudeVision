"""Tests for po_suggestions.suggest with FGSL sales-order needs (15 Dec: FGSL belongs on PO Suggestions, not WO Suggestions).

    python test_po_suggestions.py
"""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import po_suggestions as P  # noqa: E402

fails = []


def ok(cond, what):
    print(("PASS  " if cond else "FAIL  ") + what)
    if not cond:
        fails.append(what)


T = dt.date(2026, 12, 15)
d = lambda n: T + dt.timedelta(days=n)
# one works order needing 10 of RAW1 and 4 of SHARED; FGSL parts FG1 (two sales orders), FG2 (covered), SHARED (both)
wos = [dict(wo="WO1", due=d(20), explode=[dict(comp="RAW1", make="Purchased", need=10, des="raw"),
                                          dict(comp="SHARED", make="Purchased", need=4, des="shared"),
                                          dict(comp="MADE1", make="Manufactured", need=3, des="made")])]
so = {"FG1": [(d(30), 6, "SO1", "fg one"), (d(10), 5, "SO2", "fg one")],
      "FG2": [(d(30), 3, "SO3", "fg two")],
      "SHARED": [(d(5), 2, "SO4", "shared")]}
stock = {"FG1": 2, "FG2": 3, "SHARED": 1}
pos = {"FG1": [[d(12), 4, "PO1"]]}
hist = {"FG1": dict(supplier="SUP1", price=2.0, cur="GBP", unit="EA", last_order=d(-30), lead=7, lead_n=3, orders=2)}
prods = {"FG1": dict(des="fg one", unit="EA"), "RAW1": dict(des="raw", unit="EA")}
out = {r["part"]: r for r in P.suggest(wos, stock, pos, {}, prods, hist, T, (), so_demand=so)}

ok(set(out) == {"RAW1", "FG1", "SHARED"}, "parts short: the WO material, the FGSL part, the shared part; not FG2 (stock covers it) or a made part")
ok(out["RAW1"]["kind"] == "Works orders" and out["RAW1"]["sos"] == [] and out["RAW1"]["wos"] == ["WO1"], "a WO-only part: For = Works orders")
f = out["FG1"]
ok(f["kind"] == "FGSL sales orders" and f["sos"] == ["SO2", "SO1"] and f["wos"] == [], "an FGSL part: For = FGSL sales orders, its orders earliest first")
ok(f["need"] == 11 and f["short"] == 5, "needs 11 (5 + 6) less stock 2 and PO 4: 5 to order")
ok(f["needed_by"] == d(30), "needed by the first order stock and POs can't cover (SO1, 30 days)")
ok(f["order_by"] == d(23) and f["supplier"] == "SUP1" and f["value"] == 10.0, "order by = needed by less its 7-day lead; last supplier; value at last price")
s = out["SHARED"]
ok(s["kind"] == "Both" and s["sos"] == ["SO4"] and s["wos"] == ["WO1"], "a part needed by both: For = Both, with each list")
ok(s["short"] == 5 and s["needed_by"] == d(5), "its stock is shared out once across both (2 + 4 - 1 = 5), earliest need first")
old = {r["part"]: r for r in P.suggest(wos, stock, pos, {}, prods, hist, T, ())}
ok(set(old) == {"RAW1", "SHARED"} and old["SHARED"]["short"] == 3, "without sales-order needs it is as before (works orders only)")

print("\nALL PASS" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
