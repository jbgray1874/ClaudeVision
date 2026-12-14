"""Tests for the multi-site order loader (cs_multisite.py) - no Sage X3 needed: stand-in data, and the write replaced.

    python test_cs_multisite.py
"""
import base64
import datetime as dt
import io
import json
import os
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="ms_test_"))
os.environ["X3_EXPORT_DIR"] = str(TMP / "exports")
os.environ["MS_HOME"] = str(TMP / "home")
os.environ["MS_CREATE_ENVS"] = "mig"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "integration" / "x3_api"))
import cs_multisite as M  # noqa: E402

DAY = TMP / "exports" / dt.date.today().isoformat()
DAY.mkdir(parents=True)
(DAY / "environment.json").write_text(json.dumps({"env": "mig"}), encoding="utf-8")
put = lambda n, rows: (DAY / f"{n}.json").write_text(json.dumps(rows), encoding="utf-8")   # noqa: E731
put("customers", [{"_id": "TES101", "companyName1": "SUPERMARKET", "taxRule.code": "DOM"},
                  {"_id": "MAR101", "companyName1": "OTHER", "taxRule.code": "DOM"}])
put("customer_addresses", [{"customer._id": "TES101", "code": c, "description": n, "zipCode": "LE1 1AA", "city": "X",
                            "isDefault": c == "001"} for c, n in (("001", "HEAD OFFICE"), ("2001", "STORE A"),
                                                                 ("2002", "STORE B"), ("0345", "STORE C"))])
put("products", [{"code": "MS-0339167CO", "localizedDescription1": "SHELF RISER", "productStatus": "active"},
                 {"code": "MS-0342363CO", "localizedDescription1": "A4 SPECIAL", "productStatus": "active"}])
put("so_lines", [{"salesOrder.id": "SON-S01A000001", "salesOrder.customerOrderReference": "PO-USED",
                  "soldToCustomer._id": "TES101"}])

FAILS = []


def ok(cond, what):
    print(("PASS  " if cond else "FAIL  ") + what)
    if not cond:
        FAILS.append(what)


def xlsx(rows, sheet2=None):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


fut = (dt.date.today() + dt.timedelta(days=30)).strftime("%d/%m/%Y")
past = (dt.date.today() - dt.timedelta(days=3)).strftime("%d/%m/%Y")

# ---- the template reads back as a valid list
t = M.get_template()
head, lines = M.parse("t.xlsx", t)
ok(head.get("customer") == "TES101" and head.get("po") == "PO123456" and len(lines) == 2, "the template reads back: 2 lines")

# ---- long layout, all good
good = xlsx([["Customer", "TES101"], ["Customer PO", "PO-NEW-1"], ["Required date", fut], [],
             ["Store", "Store name", "Product", "Quantity", "Price"],
             ["2001", "", "MS-0339167CO", 2, 10.5], ["2002", "", "MS-0339167CO", 1, ""], ["345", "", "MS-0342363CO", 3, ""]])
p = M.check("mig", "good.xlsx", good)
ok(p["ready"] and p["bad"] == 0 and not p["stops"], "a good list is ready to create")
ok([x["address"] for x in p["lines"]] == ["2001", "2002", "0345"], "store 345 finds address 0345 (leading zeros)")
ok(p["stores"] == 3 and p["qty"] == 6 and p["value"] == 21.0 and p["priced"] == 1, "summary: 3 stores, 6 off, £21 priced")
d = M.payload(p)
ok(d["soldToCustomer"] == "TES101" and d["customerOrderReference"] == "PO-NEW-1" and d["salesOrderType"] == "SON"
   and d["salesSite"] == "S01A", "payload header in Sage X3's own field names")
ok(d["salesOrderLines"][0] == {"product": "MS-0339167CO", "quantityInSalesUnitOrdered": 2.0,
                               "shipToCustomerAddress": "TES101|2001",
                               "requestedDeliveryDate": (dt.date.today() + dt.timedelta(days=30)).isoformat(),
                               "grossPrice": 10.5}, "a line: product, quantity, store address CUSTOMER|CODE, date, price")
ok("grossPrice" not in d["salesOrderLines"][1], "no price in the list: Sage X3 prices the line")

# ---- wide layout
wide = xlsx([["Customer", "TES101"], ["Customer PO", "PO-WIDE"], ["Required date", fut], [],
             ["Store", "Store name", "MS-0339167CO", "MS-0342363CO"], ["2001", "", 2, 1], ["", "STORE B", 1, 0]])
p2 = M.check("mig", "wide.xlsx", wide)
ok(len(p2["lines"]) == 3 and p2["ready"], "wide layout: a column per product, zero quantities left out, store by name")

# ---- every check
bad = xlsx([["Customer", "TES101"], ["Customer PO", "po-used"], ["Required date", past], [],
            ["Store", "Product", "Quantity"], ["9999", "MS-0339167CO", 1], ["2001", "NOPE", 1], ["2002", "MS-0339167CO", 0],
            ["2001", "MS-0339167CO", 1], ["2001", "MS-0339167CO", 2]])
p3 = M.check("mig", "bad.xlsx", bad)
whys = [x["why"] for x in p3["lines"]]
ok(any("PO po-used is already on SON-S01A000001" in s for s in p3["stops"]), "a PO already on an order is refused")
ok(any("has passed" in s for s in p3["stops"]), "a required date in the past is refused")
ok("isn't one of TES101's delivery addresses" in whys[0], "an unknown store is named")
ok("isn't in SDI Mig" in whys[1], "an unknown product is named")
ok("isn't more than 0" in whys[2], "a zero quantity is refused")
ok("same store and product as row 9" in whys[4], "the same store and product twice is caught")
ok(not p3["ready"], "a list with problems can't be created")
p4 = M.check("mig", "x.csv", "Customer,NOBODY\nCustomer PO,P1\nRequired date,{}\n\nStore,Product,Quantity\n2001,MS-0339167CO,1\n"
             .format(fut).encode())
ok(any("NOBODY isn't in SDI Mig" in s for s in p4["stops"]), "CSV: an unknown customer is refused")
try:
    M.parse("x.xlsx", xlsx([["nothing here"]]))
    ok(False, "a list with no Store table is refused")
except M.MsError as e:
    ok("No table headed 'Store'" in str(e), "a list with no Store table is refused")

# ---- the write: guarded, confirmed, once
sent = []
M._send = lambda env, data: (sent.append((env, data)) or (True, "SON-S01A009999"))
for body, want in (({"id": p["id"], "by": "", "confirm": "PO-NEW-1"}, "Say who you are"),
                   ({"id": p["id"], "by": "Selina", "confirm": "wrong"}, "Type the customer PO"),
                   ({"id": p3["id"], "by": "Selina", "confirm": "po-used"}, "still has lines to put right")):
    try:
        M.create("mig", body)
        ok(False, f"refused: {want}")
    except M.MsError as e:
        ok(want in str(e), f"refused: {want}")
try:
    M.create("uat", {"id": p["id"], "by": "Selina", "confirm": "PO-NEW-1"})
    ok(False, "We are SDI: not switched on")
except M.MsError as e:
    ok("isn't switched on for We are SDI" in str(e), "We are SDI: creating isn't switched on")
r = M.create("mig", {"id": p["id"], "by": "Selina", "confirm": "po-new-1"})
ok(r["order"] == "SON-S01A009999" and len(sent) == 1 and sent[0][1]["salesOrderLines"][2]["shipToCustomerAddress"] == "TES101|0345",
   "created once: Sage X3's order number back, the payload sent")
try:
    M.create("mig", {"id": p["id"], "by": "Selina", "confirm": "PO-NEW-1"})
    ok(False, "the same list can't be created twice")
except M.MsError as e:
    ok("Already created: SON-S01A009999" in str(e), "the same list can't be created twice")
h = M.get_history(env="mig")
ok(len(h["rows"]) == 1 and h["rows"][0]["by"] == "Selina", "history: the order, who made it")
log = [json.loads(x) for x in (TMP / "home" / "created_log.jsonl").read_text().splitlines()]
ok(len(log) == 1 and log[0]["ok"], "every write is logged")
st = M.get_status(env="mig")
ok(st["can_create"] and st["data"]["customer_addresses"] == DAY.name, "status: what was read, and when")
body = json.dumps({"name": "good.xlsx", "file": base64.b64encode(good).decode()}).encode()
ok(M.post_check(env="mig", body=body)["stores"] == 3, "the route's check takes the file as the page sends it")

print("\nALL PASS" if not FAILS else f"\n{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
