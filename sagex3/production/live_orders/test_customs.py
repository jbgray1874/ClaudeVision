"""Tests for commodity code and country of origin on SDI Sage X3 Search and Commercial Invoices (SCRUM-374, 15 Dec) -
made-up data only, nothing read from or written to Access or Sage X3.

    python test_customs.py
"""
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
tmp = Path(tempfile.mkdtemp(prefix="customs_"))
os.environ["CUSTOMS_CSV"] = str(tmp / "customs" / "product_customs.csv")
os.environ["DRAWINGS_CSV"] = str(tmp / "drawings" / "product_drawings.csv")
os.environ["LEGACY_NUMBERS"] = str(tmp / "legacy_numbers.csv")
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "migration" / "rebuild"))
from common import customs_pair  # noqa: E402
import drawings_from_access as R  # noqa: E402
import x3_search  # noqa: E402

FAILS = []


def check(name, ok, got=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   (got {got!r})"))
    if not ok:
        FAILS.append(name)


print("== the check (common.customs_pair, also used by the product build)")
check("8 digits kept", customs_pair("94032080", "CN") == (("94032080", ""), ("CN", "")), customs_pair("94032080", "CN"))
check("spaces taken out, 10 digits kept", customs_pair("9403 99 10 90", "pl")[0] == ("9403991090", ""))
check("UK becomes GB", customs_pair("94032080", "UK")[1] == ("GB", ""))
check("China becomes CN", customs_pair("", "China")[1] == ("CN", ""))
check("9 digits flagged", "9 digits" in customs_pair("940320800", "")[0][1])
check("a stray character isn't a code", customs_pair("`", "")[0] == ("", "commodity code '`' isn't a code"))
check("blank stays blank, nothing flagged", customs_pair("", "") == (("", ""), ("", "")))

print("== the customs register, built from Access's part master (drawings_from_access.py)")
#        raw code, drawing, revision, commodity, origin
pma = [("TIE-3882 MILW CH", "", "", "9403 20 80", "UK"), ("10024-03-GA", "D1", "A", "940320800", "PL"),
       ("BOX244", "", "", "", ""), ("SUB 1", "", "", "73269098", "CN")]
itm = [("SUB 1", "PHANT")]
cust = R.build_customs(pma, itm)
check("X3 code, digits only, UK as GB", cust.get("TIE-3882MILWCH") == ("94032080", "GB", ""), cust.get("TIE-3882MILWCH"))
check("9 digits kept with its check", cust.get("10024-03-GA", ("", "", ""))[2].startswith("commodity code"), cust.get("10024-03-GA"))
check("a part with neither isn't listed", "BOX244" not in cust)
check("a PHANT's S copy carries the same", cust.get("SUB1S") == cust.get("SUB1") == ("73269098", "CN", ""), cust)
R.write_customs(os.environ["CUSTOMS_CSV"], cust)
check("written, no temporary file left", Path(os.environ["CUSTOMS_CSV"]).exists()
      and not Path(os.environ["CUSTOMS_CSV"]).with_suffix(".tmp").exists())
check("the old 3-column read still builds (drawings only)", R.build([("P1", "D", "R")], []) == {"P1": ("D", "R")})

print("== SDI Sage X3 Search: Sage X3 first, then the register")
root = tmp / "exports"
day = root / "2026-12-15"
day.mkdir(parents=True)


def put(name, rows):
    (day / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")


put("products", [{"code": "TIE-3882MILWCH", "productCategory.code": "FGSL", "localizedDescription1": "Bay"},
                 {"code": "10024-03-GA", "productCategory.code": "FGSL", "localizedDescription1": "Header",
                  "intrastatCommodity": "94032010"},
                 {"code": "PLAIN1", "productCategory.code": "RAWML", "localizedDescription1": "Fixing"}])
put("so_lines", [{"salesOrder.id": "SO1", "lineNumber": "1000", "product.code": "TIE-3882MILWCH",
                  "quantityInSalesUnitOrdered": 2, "quantityInSalesUnitDelivered": 0, "lineStatus": "pending",
                  "soldToCustomer._id": "TEC103"}])
for n in ("stock", "po_lines", "wo_products", "wo_materials", "boms", "routes", "customers", "work_centres",
          "sales_invoices", "sales_invoice_lines", "product_groups"):
    put(n, [])
D = x3_search.Data(root)
P = x3_search.parts(D)
cols = [c for c, _ in P["cols"]]
rows = {r[0]: dict(zip(cols, r)) for r in P["rows"]}
check("the parts list has Commodity code, Origin, Customs from, Customers",
      cols[-4:] == ["Commodity code", "Origin", "Customs from", "Customers"], cols[-4:])
r1 = rows["TIE-3882MILWCH"]
check("no code in Sage X3: Access's, with its origin", (r1["Commodity code"], r1["Origin"], r1["Customs from"]) ==
      ("94032080", "GB", "Access"), r1)
check("customers on its open orders", r1["Customers"] == "TEC103", r1["Customers"])
r2 = rows["10024-03-GA"]
check("Sage X3 has a code: Sage X3's wins, origin still from Access",
      (r2["Commodity code"], r2["Origin"], r2["Customs from"]) == ("94032010", "PL", "Sage X3"), r2)
r3 = rows["PLAIN1"]
check("neither: blank (a '=' filter finds it)", (r3["Commodity code"], r3["Origin"], r3["Customs from"]) == ("", "", ""), r3)
ex = x3_search.explore(D, "TIE-3882MILWCH")
check("the part view shows them", ex.get("customs") == {"commodity": "94032080", "origin": "GB", "source": "Access"}
      and ex.get("customers") == "TEC103", (ex.get("customs"), ex.get("customers")))
m1 = x3_search.drawings_mtime()
check("the cache key includes the customs register (a new copy shows at once)", isinstance(m1, tuple) and m1[1] is not None, m1)

print("== Commercial Invoices: a blank commodity code and the origin from the register")
spec = importlib.util.spec_from_file_location("commercial_invoice", HERE.parents[1] / "reports" / "commercial_invoice" /
                                              "commercial_invoice.py")
CI = importlib.util.module_from_spec(spec)
spec.loader.exec_module(CI)
CI.CUSTOMS_CSV = Path(os.environ["CUSTOMS_CSV"])


class FakeX3:
    def __init__(self, env=None):
        self.sets = {
            "pick_tickets": [{"id": "PK1", "soldToCustomer.code": "TEC103", "shipmentDate": "2026-12-15"}],
            "pick_ticket_lines": [{"pickTicket": "PK1", "product.code": "TIE-3882MILWCH", "quantityInStockUnit": 2,
                                   "sourcePickTicket": "SO1", "sourcePickTicketLine": "1000"},
                                  {"pickTicket": "PK1", "product.code": "10024-03-GA", "quantityInStockUnit": 1,
                                   "sourcePickTicket": "SO1", "sourcePickTicketLine": "2000"},
                                  {"pickTicket": "PK1", "product.code": "PLAIN1", "quantityInStockUnit": 1,
                                   "sourcePickTicket": "SO1", "sourcePickTicketLine": "3000"}],
            "products_customs": [{"code": "TIE-3882MILWCH", "intrastatCommodity": ""},
                                 {"code": "10024-03-GA", "intrastatCommodity": "94032010"},
                                 {"code": "PLAIN1", "intrastatCommodity": ""}],
        }

    def rows(self, name):
        return self.sets.get(name, [])

    def has_today(self, name):
        return True


CI.X3Data = FakeX3
lines, _ = CI.lines_x3(["PK1"], pull=False)
by = {l["part"]: l for l in lines}
check("no code in Sage X3: Access's code and origin on the line",
      (by["TIE-3882MILWCH"]["commodity"], by["TIE-3882MILWCH"]["origin"]) == ("94032080", "GB"), by.get("TIE-3882MILWCH"))
check("Sage X3's code wins; origin from Access", (by["10024-03-GA"]["commodity"], by["10024-03-GA"]["origin"]) ==
      ("94032010", "PL"), by.get("10024-03-GA"))
check("neither: blank, so the screen still asks for it", (by["PLAIN1"]["commodity"], by["PLAIN1"]["origin"]) == ("", ""),
      by.get("PLAIN1"))

print("\nALL PASS" if not FAILS else f"\n{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
