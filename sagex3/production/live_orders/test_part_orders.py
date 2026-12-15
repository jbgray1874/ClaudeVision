"""Tests for part_orders.py: part-completed sales orders, Access beside Sage X3 - made-up orders, no Access, no network."""
import collections
import os
import sys
import tempfile
import types
from pathlib import Path

TMP = tempfile.mkdtemp()
os.environ["PART_ORDERS_DIR"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parent))
import part_orders as P  # noqa: E402

fails = []


def ok(cond, what):
    print(("PASS  " if cond else "FAIL  ") + what)
    if not cond:
        fails.append(what)


def g(r, *keys):
    for k in keys:
        if r.get(k) not in (None, ""):
            return r[k]
    return ""


def day(s):
    s = str(s or "")
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 else s


#      order, line, access acct, sage cust, customer PO, part, order date, status, cur, ordered, delivered, invoiced, price, moved
L = [("0000010000100", 1, "ACC1", "DEMO01", "PO-77", "PART-A", "20261101", "B", "GBP", 10, 10, 10, 5.0, 0),
     ("0000010000100", 2, "ACC1", "DEMO01", "PO-77", "PART-B", "20261101", "B", "GBP", 20, 5, 5, 2.5, 15),
     ("0000010000100", 3, "ACC1", "DEMO01", "PO-77", "PART C/1", "20261101", "B", "GBP", 8, 0, 0, 4.0, 8),
     ("0000010000100", 4, "ACC1", "DEMO01", "PO-77", "PART-D", "20261101", "C", "GBP", 4, 4, 2, 1.0, 0),
     ("0000010000200", 1, "ACC2", "", "X-1", "PART-E", "20261105", "", "EUR", 6, 2, 2, 3.0, 4)]
INV = [("10000100", "PART-A", "INV-5001", "INV", "20261110", 50.0),
       ("10000100", "PART-B", "INV-5002", "INV", "20261112", 12.5),
       ("10000100", "PART-B", "CRN-0301", "CRN", "20261113", -2.5)]
P.export(lines=L, invoices=INV, say=lambda *_: None)
ok(P.lines_file().exists() and P.invoices_file().exists(), "the Access copy is written: lines and invoices")

D = types.SimpleNamespace(
    so=[{"salesOrder.id": "SOH001", "lineNumber": 1000, "product.code": "PART-B", "quantityInSalesUnitOrdered": 15,
         "quantityInSalesUnitDelivered": 15},
        {"salesOrder.id": "SOH001", "lineNumber": 2000, "product.code": "PART-C1", "quantityInSalesUnitOrdered": 8,
         "quantityInSalesUnitDelivered": 3},
        {"salesOrder.id": "SOH999", "lineNumber": 1000, "product.code": "PART-B", "quantityInSalesUnitOrdered": 1,
         "quantityInSalesUnitDelivered": 0}],
    invoiced=collections.Counter({("SOH001", "1000"): 10.0}),
    access={"SO": {"SOH001": "10000100"}}, cust={"DEMO01": "Demo Retail Ltd"}, prod={}, register="register.csv")
L2 = P.build(D, g, day, refresh=False)
cols = [c for c, _ in L2["cols"]]
rows = [dict(zip(cols, r)) for r in L2["rows"]]
by = {(r["Access SO"], r["Access line"]): r for r in rows}
ok(L2["orders"] == 2 and len(rows) == 5, "every line of each part-completed order, 2 orders, 5 lines")
r = by[("0000010000100", "1")]
ok(r["Status"] == "Done in Access" and r["Moved to Sage X3"] == 0 and r["Sage X3 SO"] == "SOH001",
   f"a line finished in Access: Done in Access, nothing moved, the Sage X3 order still shown ({r['Status']})")
ok("INV-5001" in r["Access invoices"], "  ... with its Access invoice")
r = by[("0000010000100", "2")]
ok(r["Status"] == "To invoice" and r["Delivered in all"] == 20 and r["Invoiced in all"] == 15 and r["Still to invoice"] == 5
   and r["Moved to Sage X3"] == 15 and r["Sage X3 SO"] == "SOH001",
   f"5 done in Access, 15 moved and delivered in Sage X3, 10 invoiced there: all delivered, 5 still to invoice ({r['Status']})")
ok(r["Value still to invoice"] == 12.5, "  ... value still to invoice 5 x 2.50")
ok("CRN-0301" in r["Access invoices"] and "(credit)" in r["Access invoices"], "  ... Access's invoice and credit note on it")
r = by[("0000010000100", "3")]
ok(r["Status"] == "Part delivered" and r["Part"] == "PART-C1" and r["Delivered in Sage X3"] == 3 and r["Still to deliver"] == 5,
   f"nothing done in Access, moved whole, 3 delivered in Sage X3: Part delivered, Sage X3's part code (PART C/1 -> {r['Part']})")
r = by[("0000010000100", "4")]
ok(r["Status"] == "Delivered in Access, not invoiced" and r["Still to invoice"] == 2,
   f"delivered in Access, half invoiced, not moved: says so, 2 still to invoice ({r['Status']})")
r = by[("0000010000200", "1")]
ok(r["Status"] == "Not found in Sage X3" and r["Customer"] == "ACC2", "an order not in the register: Not found in Sage X3, Access account shown")
ok(r["Currency"] == "EUR", "  ... its currency")
ok(not any(x["used"] for x in []) and all(rr["Sage X3 SO"] != "SOH999" for rr in rows), "another Sage X3 order's line is never taken")
D.access = {"SO": {"SOH001": "10000100?"}}
r = {rr[1] + "/" + str(rr[2]): rr for rr in P.build(D, g, day, refresh=False)["rows"]}["0000010000100/2"]
ok(r[3] == "SOH001?", f"a pairing the register isn't sure of is still used, shown with '?' ({r[3]})")
D.access = {"SO": {"SOH001": "10000100"}}
L3 = P.build(types.SimpleNamespace(so=[], invoiced=None, access={"SO": {}}, cust={}, prod={}, register=""), g, day, refresh=False)
ok(L3["invoices"] is False and len(L3["rows"]) == 5, "no Sage X3 invoice lines pulled: says so, the Access side still shows")
os.remove(P.lines_file())
L4 = P.build(D, g, day, refresh=False)
ok(L4["rows"] == [] and L4["file"] == "", "no Access copy yet: an empty list that says so")
ok(P.status_of(5, True, 5, 5, 5) == "Complete" and P.status_of(5, True, 10, 0, 0) == "Not started", "the statuses: Complete, Not started")
print("ALL PASS" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
