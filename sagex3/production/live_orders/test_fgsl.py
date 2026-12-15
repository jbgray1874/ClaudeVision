"""Tests for FGSL Stock Lines Sage X3 (x3_search.fgsl, SCRUM-423, 15 Dec) - made-up data only, nothing read from or
written to Sage X3.

    python test_fgsl.py
"""
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
tmp = Path(tempfile.mkdtemp(prefix="fgsl_"))
os.environ["LEGACY_NUMBERS"] = str(tmp / "legacy_numbers.csv")
sys.path.insert(0, str(HERE))
import x3_search  # noqa: E402

FAILS = []
TODAY = dt.date(2026, 12, 15)


def check(name, ok, got=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   (got {got!r})"))
    if not ok:
        FAILS.append(name)


root = tmp / "exports"
day = root / "2026-12-15"
day.mkdir(parents=True)


def put(name, rows):
    (day / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")


def prod(code, cat):
    return {"code": code, "productCategory.code": cat, "localizedDescription1": f"{code} name", "stockUnit.code": "EA"}


put("products", [prod(c, "FGSL") for c in ("A", "B", "C", "D", "E", "F")] + [prod("R", "RAWML"), prod("M", "FGML")])
put("stock", [{"product._id": "A|S01A", "quantityInStockUnit": 10, "allocatedQuantity": 4, "status.code": "A"},
              {"product._id": "B|S01A", "quantityInStockUnit": 3, "allocatedQuantity": 0, "status.code": "A"},
              {"product._id": "B|S01A", "quantityInStockUnit": 50, "allocatedQuantity": 0, "status.code": "Q"},
              {"product._id": "R|S01A", "quantityInStockUnit": 0, "allocatedQuantity": 0, "status.code": "A"}])


def so(no, ln, part, qty, req, delivered=0, cust="CUS100", price=2.5):
    return {"salesOrder.id": no, "lineNumber": ln, "product.code": part, "quantityInSalesUnitOrdered": qty,
            "quantityInSalesUnitDelivered": delivered, "requestedDeliveryDate": req, "orderDate": "2026-12-01",
            "soldToCustomer._id": cust, "salesUnit.code": "EA", "grossPrice": price, "lineStatus": "pending",
            "salesOrder.customerOrderReference": f"PO-{no}", "salesOrder.currency.code": "GBP"}


put("so_lines", [
    so("SO1", "1000", "A", 6, "2026-12-20"),          # A: stock 10 (allocated included) covers 6 ...
    so("SO2", "1000", "A", 6, "2026-12-22"),          # ... and 4 of this one; 2 from the PO due 18 Dec (in time)
    so("SO3", "1000", "B", 5, "2026-12-18"),          # B: 3 in status A (the Q stock doesn't count); 2 not ordered
    so("SO4", "1000", "C", 4, "2026-12-30"),          # C: the PO raised for SO5 isn't counted for SO4 ...
    so("SO5", "1000", "C", 4, "2026-12-31"),          # ... it covers SO5
    so("SO6", "1000", "D", 5, "2026-12-20"),          # D: PO overdue (expected 10 Dec), not arrived
    so("SO7", "1000", "E", 5, "2026-12-16"),          # E: PO due 20 Jan, after the required date
    so("SO8", "1000", "E", 3, "2026-12-17", delivered=3),   # fully delivered: not open
    so("SO9", "1000", "R", 9, "2026-12-20"),          # RAWML: not on this screen
])


def po(no, ln, part, qty, exp, received=0, sup="SUP500", for_so="", od="2026-11-20", price=1.0):
    return {"purchaseOrder.id": no, "lineNumber": ln, "product.code": part, "quantityInPurchaseUnitOrdered": qty,
            "quantityInPurchaseUnitReceived": received, "remainingQuantityToReceiveInPurchaseUnit": qty - received,
            "expectedReceiptDate": exp, "orderDate": od, "orderFromSupplier._id": sup, "purchaseUnit.code": "EA",
            "grossPrice": price, "currency.code": "GBP", "isClosed": False, "salesOrder": for_so or None}


put("po_lines", [
    po("PO1", "1000", "A", 5, "2026-12-18", od="2026-11-18"),
    po("PO2", "1000", "C", 4, "2026-12-24", for_so="SO5"),
    po("PO3", "1000", "D", 8, "2026-12-10", received=2),
    po("PO4", "1000", "E", 10, "2027-01-20"),
    po("PO5", "1000", "F", 7, "2027-01-05"),          # F: a PO, no sales order
    po("PO0", "1000", "A", 3, "2026-10-01", received=3, od="2026-09-01", sup="OLD500", price=0.9),   # closed by receipt
])
put("suppliers", [{"_id": "SUP500", "companyName1": "Supplier Ltd"}])
for n in ("wo_products", "wo_materials", "boms", "routes", "customers", "work_centres", "sales_invoices",
          "sales_invoice_lines", "product_groups"):
    put(n, [])

D = x3_search.Data(root)
R = x3_search.fgsl(D, today=TODAY)


def rows(t):
    cols = [c for c, _ in R[t]["cols"]]
    return [dict(zip(cols, r)) for r in R[t]["rows"]]


L, P, O = rows("lines"), rows("parts"), rows("pos")
by = {(r["SO"], r["Line"]): r for r in L}
pt = {r["Part"]: r for r in P}

print("== which lines")
check("only FGSL parts, only open lines (8 FGSL lines less 1 delivered)", len(L) == 7, len(L))
check("the RAWML line isn't there", ("SO9", "1000") not in by)
check("the delivered line isn't there", ("SO8", "1000") not in by)

print("== stock first, earliest required date first")
a1, a2 = by[("SO1", "1000")], by[("SO2", "1000")]
check("SO1: all 6 from stock (allocated stock counts)", (a1["From stock"], a1["Status"]) == (6, "In stock"), a1)
check("SO2: 4 from stock, 2 from PO1", (a2["From stock"], a2["From POs"], a2["Not ordered"]) == (4, 2, 0), a2)
check("SO2: PO1 due 18 Dec, required 22 Dec -> due in time", a2["Status"] == "On order - due in time", a2["Status"])
check("SO2: names the PO and its date", "PO1/1000 2 due 2026-12-18" in a2["POs"], a2["POs"])

print("== stock that isn't status A doesn't count")
b = by[("SO3", "1000")]
check("SO3: 3 from stock, 2 not ordered", (b["From stock"], b["Not ordered"]) == (3, 2), b)
check("SO3: part covered", b["Status"] == "Part covered - rest to order", b["Status"])

print("== a PO raised for a sales order is kept for it")
c4, c5 = by[("SO4", "1000")], by[("SO5", "1000")]
check("SO4: PO2 (for SO5) isn't counted -> needed, not ordered", (c4["Status"], c4["Not ordered"]) == ("Needed - not ordered", 4), c4)
check("SO5: covered by its own PO2", (c5["From POs"], c5["Status"]) == (4, "On order - due in time"), c5)

print("== overdue, late and arrived")
d = by[("SO6", "1000")]
check("SO6: PO3 expected 10 Dec, still 6 to come -> overdue", d["Status"] == "PO overdue - not arrived", d["Status"])
check("SO6: says 2 received so far", "received 2 so far" in d["POs"], d["POs"])
e = by[("SO7", "1000")]
check("SO7: PO4 due 20 Jan, required 16 Dec -> after required", e["Status"] == "On order - due after required", e["Status"])

print("== nothing counted twice")
check("every line: from stock + from POs + not ordered = outstanding",
      all(abs(r["From stock"] + r["From POs"] + r["Not ordered"] - r["Outstanding"]) < 1e-9 for r in L))

print("== parts to buy")
check("A: covered by stock and PO1", (pt["A"]["To order"], pt["A"]["Status"]) == (0, "On order"), pt["A"])
check("B: 2 to order now", (pt["B"]["To order"], pt["B"]["Status"]) == (2, "Order now"), pt["B"])
check("B: order by = the short line's required date less no lead time known",
      pt["B"]["Order by"] == "2026-12-18", pt["B"]["Order by"])
check("C: 4 to order (SO4)", (pt["C"]["To order"], pt["C"]["Status"]) == (4, "Order now"), pt["C"])
check("D: PO overdue", pt["D"]["Status"] == "PO overdue", pt["D"]["Status"])
check("F: a PO with no sales order", pt["F"]["Status"] == "Stock order - no sales order", pt["F"]["Status"])
check("A: last supplier from the latest PO line", (pt["A"]["Last supplier"], pt["A"]["Last PO"]) == ("SUP500", "PO1"), pt["A"])
check("A: lead time = the middle of its PO lines' order -> expected days (30 and 30)", pt["A"]["Lead time (days)"] == 30,
      pt["A"]["Lead time (days)"])
check("supplier name from the suppliers list", pt["A"]["Supplier name"] == "Supplier Ltd", pt["A"]["Supplier name"])
check("To order = the lines' Not ordered, part by part",
      all(abs(pt[p]["To order"] - sum(r["Not ordered"] for r in L if r["Part"] == p)) < 1e-9 for p in pt))

print("== on order (POs)")
po_ = {r["PO"]: r for r in O}
check("only open PO lines (PO0 fully received isn't there)", set(po_) == {"PO1", "PO2", "PO3", "PO4", "PO5"}, set(po_))
check("PO3: overdue - part arrived, 5 days late", (po_["PO3"]["Status"], po_["PO3"]["Days late"]) == ("Overdue - part arrived", 5), po_["PO3"])
check("PO1: counted against SO2 line 1000", po_["PO1"]["For sales orders"] == "SO2/1000", po_["PO1"]["For sales orders"])
check("PO2: raised for SO5", po_["PO2"]["Raised for SO"] == "SO5", po_["PO2"]["Raised for SO"])
check("listed earliest expected first", [r["PO"] for r in O][0] == "PO3", [r["PO"] for r in O])

print("== the route's list")
check("fgsl is one of the lists the route answers", "fgsl" in x3_search.WHATS)

print("\nALL PASS" if not FAILS else f"\n{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
