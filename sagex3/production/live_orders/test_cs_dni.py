"""Tests for the Customer Services screen's "To invoice from Access" list (x3_search.dni, SCRUM-398, 11 Dec) and its
section in the morning email - made-up data only, nothing read from or written to Sage X3.

    python test_cs_dni.py
"""
import csv
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
tmp = Path(tempfile.mkdtemp(prefix="cs_dni_"))
os.environ["LEGACY_NUMBERS"] = str(tmp / "legacy_numbers.csv")
os.environ["DNI_LINES"] = str(tmp / "dni_lines.csv")
sys.path.insert(0, str(HERE))
import x3_search  # noqa: E402

FAILS = []


def check(name, ok, got=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   (got {got!r})"))
    if not ok:
        FAILS.append(name)


root = tmp / "exports"
day = root / "2026-12-12"
day.mkdir(parents=True)


def put(name, rows):
    (day / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")


heads = [dict(id=i, **{"invoiceType.code": t, "invoiceDate": d, "debitOrCredit": dc})
         for i, t, d, dc in (("INV1", "FINV", "2026-12-11", "1"), ("INV2", "FINV", "2026-12-12", "1"),
                             ("INV3", "FINV", "2026-12-01", "1"), ("INV4", "FINV", "2026-12-12", "1"),
                             ("INV5", "FINV", "2026-12-12", "1"), ("CRN1", "FCRN", "2026-12-12", "-1"),
                             ("INV6", "MINV", "2026-12-12", "1"), ("INV7", "FINV", "2026-12-12", "1"))]
put("sales_invoices", heads)


def line(inv, so, cust, part, qty, when):
    return {"salesInvoice.id": inv, "lineNumber": "1", "salesOrder.id": so, "salesOrderLineNumber": "1" if so else "",
            "billToCustomer._id": cust, "product.code": part, "quantityInSalesUnitInvoiced": qty, "invoiceDate": when,
            "netPrice": 1, "lineAmountExcludingTax": qty}


put("sales_invoice_lines", [
    line("INV1", "SOX1", "TEC103", "P1", 12, "2026-12-11"),     # on the Sage X3 order made from Access 10013314
    line("INV2", "", "ABC100", "P2", 3, "2026-12-12"),          # raised by hand
    line("INV3", "", "ABC100", "P3", 5, "2026-12-01"),          # before the cut-over: doesn't count
    line("INV4", "SOX9", "ABC100", "P3", 5, "2026-12-12"),      # a new Sage X3 order: not this line
    line("INV5", "", "XYZ100", "P4", 2, "2026-12-12"),          # raised by hand ...
    line("CRN1", "", "XYZ100", "P4", 2, "2026-12-12"),          # ... and credited
    line("INV6", "", "MIG100", "P5", 1, "2026-12-12"),          # a migrated opening item
    line("INV7", "", "TEC103", "P1", 1, "2026-12-12"),          # by hand, the rest of B
])
put("products", [{"code": c, "localizedDescription1": f"Part {c}"} for c in ("P1", "P2", "P3", "P4", "P9")])
with open(tmp / "legacy_numbers.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["Kind", "Access number", "X3 number"])
    w.writerow(["SO", "10013314", "SOX1"])

cols = ["As at", "Sage customer", "Access customer", "Access SO", "Access line", "Product", "Order date", "Customer PO",
        "Project", "Delivered not invoiced", "Unit price", "Currency", "Value", "Still to deliver"]


def dni_row(so, ln, cust, part, qty, price, ccy):
    return ["2026-12-10", cust, "X", so, ln, part, "2026-11-01", "PO-" + so[-3:], "", qty, price, ccy, qty * price, 0]


with open(tmp / "dni_lines.csv", "w", newline="", encoding="utf-8-sig") as fh:
    w = csv.writer(fh)
    w.writerow(cols)
    for r in (dni_row("0000010013314", "10", "TEC103", "P1", 10, 5, "EUR"),     # A
              dni_row("0000010013314", "20", "TEC103", "P1", 4, 5, "EUR"),      # B
              dni_row("0000010099999", "10", "ABC100", "P2", 3, 100, "GBP"),    # C
              dni_row("0000010099999", "20", "ABC100", "P3", 5, 20, "GBP"),     # D
              dni_row("0000010077777", "10", "XYZ100", "P4", 2, 50, "GBP"),     # E
              dni_row("0000010066666", "10", "MIG100", "P5", 1, 9, "GBP")):     # F
        w.writerow(r)

print("== the list from Access, matched to Sage X3 invoices")
D = x3_search.Data(root)
out = x3_search.dni(D)
ix = {c: i for i, (c, _) in enumerate(out["cols"])}
by = {(r[ix["Access SO"]][-3:], r[ix["Access line"]]): r for r in out["rows"]}
A, B, C, Dl, E, F = (by[k] for k in (("314", "10"), ("314", "20"), ("999", "10"), ("999", "20"), ("777", "10"), ("666", "10")))
check("the file is read and every line listed", len(out["rows"]) == 6 and out["as_at"] == "2026-12-10", len(out["rows"]))
check("A: invoiced on the Sage X3 order made from its Access order", A[ix["Status"]] == "Invoiced"
      and A[ix["Matched by"]] == "same order" and A[ix["Sage X3 invoices"]] == "INV1", A)
check("A: the Sage X3 order is shown beside the Access one", A[ix["Sage X3 SO"]] == "SOX1", A[ix["Sage X3 SO"]])
check("B: the order's invoice is used once - B gets what A left (2), then 1 raised by hand",
      B[ix["Status"]] == "Part invoiced" and B[ix["Invoiced in Sage X3"]] == 3 and B[ix["Still to invoice"]] == 1
      and B[ix["Matched by"]] == "same order + customer and part" and B[ix["Sage X3 invoices"]] == "INV1, INV7", B)
check("B: value still to invoice at the Access price", B[ix["Value still to invoice"]] == 5.0, B[ix["Value still to invoice"]])
check("C: an invoice raised by hand, same customer and part", C[ix["Status"]] == "Invoiced"
      and C[ix["Matched by"]] == "customer and part" and C[ix["Sage X3 invoices"]] == "INV2", C)
check("D: an invoice from before the cut-over and one on a new Sage X3 order don't count", Dl[ix["Status"]] == "To invoice"
      and Dl[ix["Invoiced in Sage X3"]] == 0, Dl)
check("E: a credit note counts back", E[ix["Status"]] == "To invoice" and E[ix["Still to invoice"]] == 2, E)
check("F: a migrated opening item (MINV) doesn't count", F[ix["Status"]] == "To invoice", F)
t = out["totals"]
check("totals: 2 invoiced, 1 part, 3 to invoice", (t.get("Invoiced"), t.get("Part invoiced"), t.get("To invoice")) == (2, 1, 3), t)
check("totals: still to invoice by currency", t["still"] == {"EUR": 5.0, "GBP": 209.0}, t["still"])
check("a part Sage X3 doesn't hold is flagged (F), the others aren't", F[ix["Checks"]] == "part not in Sage X3"
      and A[ix["Checks"]] == "" and t.get("no_part") == 1, (F[ix["Checks"]], t.get("no_part")))
check("the product's description is shown", A[ix["Description"]] == "Part P1", A[ix["Description"]])

print("== no register: only invoices raised by hand match")
os.rename(tmp / "legacy_numbers.csv", tmp / "legacy_numbers_off.csv")
D2 = x3_search.Data(root)
o2 = x3_search.dni(D2)
a2 = next(r for r in o2["rows"] if r[ix["Access SO"]].endswith("314") and r[ix["Access line"]] == "10")
check("without the register, A takes only the invoice raised by hand", a2[ix["Invoiced in Sage X3"]] == 1
      and a2[ix["Matched by"]] == "customer and part" and o2["register"] == "", a2)
os.rename(tmp / "legacy_numbers_off.csv", tmp / "legacy_numbers.csv")

print("== no list on the server")
os.rename(tmp / "dni_lines.csv", tmp / "dni_lines_off.csv")
o3 = x3_search.dni(x3_search.Data(root))
check("no file: no rows, and where it goes is given", o3["rows"] == [] and o3["file"] == ""
      and o3["expected"].endswith("dni_lines.csv"), o3)
os.rename(tmp / "dni_lines_off.csv", tmp / "dni_lines.csv")

print("== the environment's own copy wins")
(tmp / "dni_lines_mig.csv").write_text(",".join(cols) + "\n" + ",".join(map(str, dni_row("0000010055555", "10", "QQQ100", "P9", 1, 1, "GBP"))) + "\n",
                                       encoding="utf-8")
D4 = x3_search.Data(root)
D4.env = "mig"
o4 = x3_search.dni(D4)
check("dni_lines_mig.csv is read for SDI Mig", len(o4["rows"]) == 1 and o4["file"].endswith("dni_lines_mig.csv"), o4["file"])

print("== the morning email's section")
try:
    import cs_morning_email as M
    subject, body = M.build([], {"invoices": True}, "2026-12-12", "mig", acc=out)
    check("the email lists the lines still to invoice from Access", "From Access - delivered, still to invoice" in body
          and "4 of 6 lines still" in body and "10099999" in body, body[:200])
    check("an invoiced line isn't in the email's list", "PO-314" not in body or body.count("PO-314") == 1, body.count("PO-314"))
    _, body2 = M.build([], {"invoices": True}, "2026-12-12", "mig", acc=o3)
    check("no list on the server: no section", "From Access" not in body2)
except ImportError as e:
    print(f"SKIP  the morning email ({e})")

print()
print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: " + "; ".join(FAILS))
sys.exit(1 if FAILS else 0)
