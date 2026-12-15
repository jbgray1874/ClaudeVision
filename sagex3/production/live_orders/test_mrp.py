"""Tests for SDI MRP (x3_search.mrp, 15 Dec, Dave): FGSL from sales orders and RAWML from works orders - made-up data."""
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
tmp = Path(tempfile.mkdtemp(prefix="mrp_"))
os.environ["LEGACY_NUMBERS"] = str(tmp / "legacy_numbers.csv")
sys.path.insert(0, str(HERE))
import x3_search  # noqa: E402

FAILS = []


def check(name, ok, got=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   (got {got!r})"))
    if not ok:
        FAILS.append(name)


day = tmp / "exports" / "2026-12-15"
day.mkdir(parents=True)


def put(name, rows):
    (day / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")


def prod(code, cat, d2=""):
    return {"code": code, "productCategory.code": cat, "localizedDescription1": f"{code} name",
            "localizedDescription2": d2, "stockUnit.code": "EA"}


put("products", [prod("A", "FGSL", "blue"), prod("R", "RAWML", "18mm"), prod("S", "RAWML"), prod("M", "FGML"),
                 prod("K", "PACKING"), prod("H", "PHANT")])
put("stock", [{"product._id": "A|S01A", "quantityInStockUnit": 4, "allocatedQuantity": 0, "status.code": "A"},
              {"product._id": "R|S01A", "quantityInStockUnit": 10, "allocatedQuantity": 2, "status.code": "A"}])
put("so_lines", [
    {"salesOrder.id": "SO1", "lineNumber": "1000", "product.code": "A", "quantityInSalesUnitOrdered": 6,
     "quantityInSalesUnitDelivered": 0, "requestedDeliveryDate": "2026-12-20", "soldToCustomer._id": "CUS1",
     "salesUnit.code": "EA", "lineStatus": "pending", "project.id": "PRJ-9"},
    {"salesOrder.id": "SO2", "lineNumber": "1000", "product.code": "M", "quantityInSalesUnitOrdered": 2,
     "quantityInSalesUnitDelivered": 0, "requestedDeliveryDate": "2026-12-28", "soldToCustomer._id": "CUS2",
     "salesUnit.code": "EA", "lineStatus": "pending", "project.id": "PRJ-7"}])
put("wo_products", [
    {"workOrder.number": "WO1", "product.code": "M", "salesOrder": "SO2", "workOrderStatus": "firm", "lineStatus": "pending",
     "remainingQuantity": 2},
    {"workOrder.number": "WO9", "product.code": "M", "workOrderStatus": "closed", "lineStatus": "closed"}])
put("wo_materials", [
    {"number.number": "WO1", "lineNumber._id": "10", "product.code": "R", "requirementDate": "2026-12-18",
     "requiredQuantity": 20, "consumedQuantity": 5, "materialStatus": "pending"},
    {"number.number": "WO1", "lineNumber._id": "20", "product.code": "S", "requirementDate": "2027-02-20",
     "requiredQuantity": 3, "consumedQuantity": 0, "materialStatus": "pending"},
    {"number.number": "WO1", "lineNumber._id": "30", "product.code": "K", "requirementDate": "2026-12-19",
     "requiredQuantity": 4, "consumedQuantity": 0, "materialStatus": "pending"},
    {"number.number": "WO1", "lineNumber._id": "40", "product.code": "H", "requirementDate": "2026-12-19",
     "requiredQuantity": 1, "consumedQuantity": 0, "materialStatus": "pending"},
    {"number.number": "WO9", "lineNumber._id": "10", "product.code": "R", "requirementDate": "2026-12-01",
     "requiredQuantity": 99, "consumedQuantity": 0, "materialStatus": "pending"}])
put("po_lines", [
    {"purchaseOrder.id": "PO1", "lineNumber": "1000", "product.code": "R", "quantityInPurchaseUnitOrdered": 2,
     "quantityInPurchaseUnitReceived": 0, "remainingQuantityToReceiveInPurchaseUnit": 2, "expectedReceiptDate": "2026-12-17",
     "orderDate": "2026-12-03", "orderFromSupplier._id": "SUP1", "grossPrice": 12.5, "currency.code": "GBP", "isClosed": False},
    {"purchaseOrder.id": "PO2", "lineNumber": "1000", "product.code": "S", "quantityInPurchaseUnitOrdered": 1,
     "quantityInPurchaseUnitReceived": 1, "remainingQuantityToReceiveInPurchaseUnit": 0, "expectedReceiptDate": "2026-11-20",
     "orderDate": "2026-11-10", "orderFromSupplier._id": "SUP2", "grossPrice": 3, "currency.code": "GBP", "isClosed": False}])
put("suppliers", [{"_id": "SUP1", "companyName1": "Sheet Supplier Ltd"}, {"_id": "SUP2", "companyName1": "Fixings Ltd"}])
put("customers", [{"_id": "CUS1", "companyName1": "Demo Retail"}])
for n in ("boms", "routes", "work_centres", "sales_invoices", "sales_invoice_lines", "product_groups"):
    put(n, [])
D = x3_search.Data(tmp / "exports")
M = x3_search.mrp(D, dt.date(2026, 12, 15))
cols = [c for c, _ in M["cols"]]
rows = [dict(zip(cols, r)) for r in M["rows"]]
by = {(r["Part"], r["Source document"]): r for r in rows}
check("FGSL from sales orders; every bought-in works order material, not only RAWML (PACKING too); PHANT, FGML and closed WOs left out",
      sorted(by) == [("A", "SO1/1000"), ("K", "WO1/30"), ("R", "WO1/10"), ("S", "WO1/20")], sorted(by))
a = by[("A", "SO1/1000")]
check("FGSL line: 6 needed, 4 from stock, 2 left to order", (a["Planned qty"], a["From stock"], a["Remaining qty"]) == (6, 4, 2),
      (a["Planned qty"], a["From stock"], a["Remaining qty"]))
check("  ... Type FGSL, Source Sales order, customer, project, both descriptions",
      a["Type"] == "FGSL" and a["Source"] == "Sales order" and a["Customer / for"] == "Demo Retail" and a["Project"] == "PRJ-9"
      and "blue" in a["Description"], a)
check("  ... no PO ever: no supplier; no lead time known, so order by its required date - To order",
      a["Supplier"] == "" and a["Order by"] == "2026-12-20" and a["Status"] == "To order", (a["Order by"], a["Status"]))
r = by[("R", "WO1/10")]
check("RAWML line: required less consumed (15), stock 10 (allocated included), PO 2, 3 left",
      (r["Planned qty"], r["From stock"], r["From POs"], r["Remaining qty"]) == (15, 10, 2, 3), r)
check("  ... the supplier is the last PO's (BP), with its name and price", r["Supplier"] == "SUP1" and r["Supplier name"] == "Sheet Supplier Ltd"
      and r["Last price"] == 12.5 and r["Value to order"] == 37.5, r)
check("  ... the works order's part and its sales order, the project through that sales order",
      r["Customer / for"] == "M (SO SO2)" and r["Project"] == "PRJ-7" and r["Source"] == "Works order", r)
check("  ... order by = required less lead time (14 days): 04/12, so Order now", r["Order by"] == "2026-12-04" and r["Status"] == "Order now", r)
s = by[("S", "WO1/20")]
check("a later requirement with a lead time: To order, order by 10/02/27", s["Status"] == "To order" and s["Order by"] == "2027-02-10", s)
check("rows in required-date order", [x["Required"] for x in rows] == sorted(x["Required"] for x in rows))
check("totals by type", M["totals"].get("FGSL") == 1 and M["totals"].get("RAWML") == 2 and M["totals"].get("PACKING") == 1, M["totals"])
print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
