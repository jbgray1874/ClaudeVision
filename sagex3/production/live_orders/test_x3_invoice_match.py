"""Tests for SDI Purchase Stock Invoice Match Sage X3 (x3_invoice_match.py) - every matching rule, the register, the
test switch, the work status and the background reader. 9 Dec 2026 (James: "let's get this stock and purchase orders
matching with invoices... fully tested and deployed").

Made-up suppliers, POs and invoices in a temporary folder; Claude is replaced by a stand-in that returns fixed readings,
so it needs no key, no network and no Sage X3, and costs nothing. Safe to run on the server:

    python test_x3_invoice_match.py          prints PASS / FAIL for each check, and exits 1 if any fails
"""
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="pinv_test_"))
EXP = TMP / "X3_exports"
os.environ.update(PINV_WORK=str(TMP / "work"), X3_EXPORT_DIR=str(EXP), LEGACY_NUMBERS=str(TMP / "legacy" / "legacy_numbers.csv"),
                  PINV_FOLDER=str(TMP / "no-share"), PINV_ENV_FILE=str(TMP / "portal.env"), PINV_PRICE_TOL="0.01",
                  PINV_NO_PULL="1")      # never start a Sage X3 read
os.environ.pop("ANTHROPIC_API_KEY", None)
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "integration" / "x3_api")]

# ---------------------------------------------------------------- the made-up Sage X3 data (SDI Mig; We are SDI empty)
DAY = "2026-12-09"
PO_LINES = [  # PO, line, supplier, product, ordered, received, price, currency
    ("POH-T001", 1000, "S1", "BOX06", 10, 10, 5.00, "GBP"),
    ("POH-T001", 2000, "S1", "PNL02", 4, 2, 12.50, "GBP"),
    ("POH-T002", 1000, "S1", "BOX06", 5, 0, 5.00, "GBP"),      # a migrated line: 0 received in Sage X3
    ("POH-T003", 1000, "S2", "RAIL1", 2, 2, 100.00, "EUR"),
]


def _write(root, po_lines):
    d = root / DAY
    d.mkdir(parents=True, exist_ok=True)
    json.dump([{"purchaseOrder.id": p, "lineNumber": ln, "orderFromSupplier._id": s, "product.code": c,
                "productDescriptionInUserLanguage": c, "purchaseUnit.code": "EA", "quantityInPurchaseUnitOrdered": o,
                "quantityInPurchaseUnitReceived": r, "remainingQuantityToReceiveInPurchaseUnit": o - r, "grossPrice": pr,
                "currency.code": cu, "isClosed": False, "orderDate": "2026-11-20"} for p, ln, s, c, o, r, pr, cu in po_lines],
              open(d / "po_lines.json", "w"))
    json.dump([{"_id": "S1", "companyName1": "Test Packaging Ltd", "vatNumber": "GB123456789"},
               {"_id": "S2", "companyName1": "Other Supplies GmbH", "vatNumber": "DE999999999"}], open(d / "suppliers.json", "w"))
    json.dump([{"code": c, "localizedDescription1": c} for c in ("BOX06", "PNL02", "RAIL1")], open(d / "products.json", "w"))


_write(EXP, PO_LINES)
_write(Path(str(EXP) + "_UAT"), [])
(TMP / "legacy").mkdir()
with open(TMP / "legacy" / "legacy_numbers_mig.csv", "w", encoding="utf-8-sig") as fh:
    fh.write("Kind,Access number,X3 number,Account,Date,Lines,Quantity,Access link,How matched,Note\n"
             "PO,5029998,POH-T001,S1,20261120,2,14,,\"supplier, order date, lines and quantity\",\n"
             "PO,5030000,POH-T003,S1,20261120,1,2,,\"supplier, order date, lines and quantity\",\n"   # the wrong supplier
             # 15 Dec: an Access PO the register couldn't be certain of - two candidates; the screen picks by the lines
             "PO,5031111,POH-T001,S1,20261120,1,5,,\"Candidate 1 of 2 (supplier and order date) - not certain\",\n"
             "PO,5031111,POH-T002,S1,20261120,1,5,,\"Candidate 2 of 2 (supplier and order date) - not certain\",\n")

import x3_invoice_match as M  # noqa: E402

# ---------------------------------------------------------------- the stand-in for Claude: a fixed reading per PDF
READS = {}


def inv(key, po="POH-T001", lines=(("BOX06", 10, 5.00),), net=None, vat=None, gross=None, kind="invoice",
        vat_no="GB 123 4567 89", supplier="TEST PACKAGING LTD", number=None, currency="GBP", readable="yes", rate="20",
        dn=(), net_amounts=None):
    ls = [dict(line_ref="", our_part_code=c, supplier_code="", description=(c or "Carriage"), quantity=str(q),
               unit="EA", unit_price=f"{p:.4f}", discount="", net_amount=f"{q * p:.2f}", vat_rate=rate, po_number="")
          for c, q, p in lines]
    for ln, na in zip(ls, net_amounts or []):           # a line printed gross, less a discount
        ln["net_amount"] = f"{na:.2f}"
    n = (round(sum(net_amounts), 2) if net_amounts else round(sum(q * p for _c, q, p in lines), 2)) if net is None else net
    v = round(n * 0.2, 2) if vat is None else vat
    READS[key] = dict(document_type=kind, supplier_name=supplier, supplier_vat_number=vat_no, supplier_company_number="",
                      invoice_number=number or key, invoice_date="2026-12-01", due_date="2027-01-31", account_ref="",
                      currency=currency, net_total=f"{n:.2f}", vat_total=f"{v:.2f}",
                      gross_total=f"{(n + v if gross is None else gross):.2f}", vat_rate=rate, carriage_total="",
                      payment_terms="60 days", readable=readable, notes="", po_numbers=[po] if po else [],
                      delivery_note_numbers=list(dn), lines=ls)
    return key


def fake_read(pdf):
    key = pdf.decode("latin-1").split("INVTEST:")[1].split("\n")[0]
    return json.loads(json.dumps(READS[key])), dict(model="stand-in (test)", seconds=0.1, input_tokens=3000,
                                                    output_tokens=600)


M.claude_read = fake_read
os.environ["ANTHROPIC_API_KEY"] = "test-only"
FAILS = []


def ok(cond, what):
    print(("PASS  " if cond else "FAIL  ") + what)
    if not cond:
        FAILS.append(what)


def read(key, env="mig"):
    up = M.post_upload(f"%PDF-1.4\nINVTEST:{key}\n%%EOF".encode(), f"{key}.pdf")
    M.post_read(json.dumps({"id": up["id"]}).encode(), env=env)
    return up["id"]


def look(id_, env="mig"):
    return M.get_detail(id_, env)


def reasons(d):
    return " | ".join(d["match"]["reasons"])


# ---------------------------------------------------------------- 1. the matching rules
print("== the matching rules (SDI Mig)")
d = look(read(inv("I01")))
ok(d["row"]["status"] == "matched", f"Sage X3 PO number, price and quantity right: Matched ({reasons(d)})")
d = look(read(inv("I02", po="5029998")))
ok(d["row"]["status"] == "matched" and "POH-T001" in d["match"]["pos"], "an Access PO number finds its Sage X3 PO through the register")
ok(any("legacy-number register" in n for n in d["match"]["notes"]), "  ... and says it came through the register")
d = look(read(inv("I02a", po="PO-5029998")))
ok(d["match"]["pos"] == ["POH-T001"] and d["row"]["status"] == "matched", f"the PO printed as 'PO-5029998' is read as 5029998 ({d['match']['pos']})")
d = look(read(inv("I02b", po="5031111", lines=(("PNL02", 2, 12.50),))))
ok(d["match"]["pos"] == ["POH-T001"] and d["row"]["status"] == "matched",
   f"an Access PO with two candidate Sage X3 POs: the one with the invoice's part is picked (POH-T001) ({d['match']['pos']})")
ok(any("possible Sage X3 POs" in n for n in d["match"]["notes"]), "  ... and the note names the candidates")
d = look(read(inv("I02c", po="5031111", lines=(("BOX06", 5, 5.00),))))
ok(d["match"]["pos"] == ["POH-T002"], f"  ... same part and price on both: the one whose quantity fits is picked (POH-T002) ({d['match']['pos']})")
d = look(read(inv("I03", lines=(("BOX06", 10, 5.20),))))
ok(d["row"]["status"] == "check" and "price 5.2" in reasons(d), "a price over the tolerance: Check, with both prices")
d = look(read(inv("I04", lines=(("BOX06", 10, 5.005),))))
ok(d["row"]["status"] == "matched", "a price within the tolerance (0.01 a unit): Matched")
d = look(read(inv("I05", lines=(("PNL02", 3, 12.50),))))
ok(d["row"]["status"] == "check" and "only 2 received" in reasons(d), "more invoiced than received: Check ('3 invoiced, only 2 received')")
d = look(read(inv("I06", po="POH-T002", lines=(("BOX06", 5, 5.00),))))
ok(d["row"]["status"] == "check" and "only 0 received" in reasons(d), "a migrated line with 0 received: Check (the real rule)")
d = look(read(inv("I07", lines=(("BOX06", 10, 5.00), ("", 1, 15.00), ("FIT1", 1, 0.0)))))
ok(d["row"]["status"] == "check" and "Carriage 15.00" in reasons(d), "carriage that isn't on the PO: Check")
ok(not any("FIT1" in r for r in d["match"]["reasons"]), "  ... and a zero-value line is left alone, as Capture does")
d = look(read(inv("I08", net=55.00)))
ok(d["row"]["status"] == "check" and "Lines add up" in reasons(d), "lines that don't add up to the net: Check")
d = look(read(inv("I09", gross=70.00)))
ok(d["row"]["status"] == "check" and "Net + VAT = gross" in reasons(d), "net + VAT that isn't the gross: Check")
d = look(read(inv("I10", vat=5.00, gross=55.00)))
ok(d["row"]["status"] == "check" and "VAT" in reasons(d), "VAT that isn't the rate: Check")
d = look(read(inv("I11", kind="credit_note")))
ok(d["row"]["status"] == "check" and "Credit note" in reasons(d), "a credit note: Check (by hand for now)")
d = look(read(inv("I12", po="")))
ok(d["row"]["status"] == "no_po", "no PO number on the invoice: No PO")
d = look(read(inv("I13", po="5030000", lines=(("RAIL1", 2, 100.0),))))
ok(d["row"]["status"] == "no_po" and any("isn't in" in n for n in d["match"]["notes"]),
   "a register entry whose PO has another supplier is NOT used: No PO, with the reason")
d = look(read(inv("I14", kind="statement")))
ok(d["row"]["status"] == "not_read", "a statement: Not read (not an invoice)")
d = look(read(inv("I15", vat_no="DE999999999", supplier="OTHER SUPPLIES GMBH")))
ok(d["row"]["status"] == "check" and "Supplier" in reasons(d), "the invoice's VAT number is another supplier's: Check")
d = look(read(inv("I16", po="POH-T003", lines=(("RAIL1", 2, 100.0),), vat_no="DE999999999", supplier="OTHER SUPPLIES GMBH")))
ok(d["row"]["status"] == "check" and "Currency" in reasons(d), "invoice in GBP, PO in EUR: Check")
d = look(read(inv("I17", lines=(("PNL02", 2, 12.50), ("BOX06", 10, 5.00)))))
ok(d["row"]["status"] == "matched" and len([x for x in d["match"]["lines"] if x["po"]]) == 2,
   "two lines in another order than the PO: each to its own PO line, Matched")
d = look(read(inv("I18", po="POH T-001")))
ok(d["row"]["status"] == "matched", "a PO number printed with spaces and dashes is still found")
d = look(read(inv("I19", readable="partly")))
ok(d["row"]["status"] == "check" and "Readable" in reasons(d), "a document Claude could only partly read: Check")
d = look(read(inv("I20", lines=(("ZZZ99", 1, 5.00),), net=5.0)))
print("      (I20:", d["row"]["status"], "-", reasons(d)[:150], ")")
# 15 Dec (fix 3): a code SDI doesn't have - the supplier's own - at the only PO line's price, the quantity in: taken as it
pt = [c for L in d["match"]["lines"] for c in L["checks"] if c["what"] == "Part"]
ok(d["row"]["status"] == "matched" and pt and pt[0]["ok"] is None and "taken as BOX06" in pt[0]["detail"],
   "the supplier's own code (not an SDI part) at the only PO line's price, quantity in: taken as that line, noted")
M._learn_codes(d["match"])                   # as Create in Sage X3 does once it has created the invoice
ok(M._codes().get("S1", {}).get("ZZZ99") == "BOX06", "creating it remembers the pairing: S1's ZZZ99 is SDI's BOX06")
mo = M.match({"id": "y", "data": dict(READS["I20"], lines=[dict(READS["I20"]["lines"][0], unit_price="5.5000", net_amount="5.50")],
                                      net_total="5.50")}, M._xb("mig"), {})
ok(any(c["what"] == "Part" and "paired before" in c["detail"] for L in mo["lines"] for c in L["checks"])
   and "isn't the PO line's" not in " | ".join(mo["reasons"]) and "price 5.5" in " | ".join(mo["reasons"]),
   "next time the remembered code pairs the line even at another price - and the price is a Check of its own")
(M.work_dir() / "supplier_codes.json").unlink()   # the later tests start with nothing learned
d = look(read(inv("I27", lines=(("RAIL1", 1, 5.00),), net=5.0)))
ok(d["row"]["status"] == "check" and "isn't the PO line's" in reasons(d),
   "another real SDI part at a PO line's price: Check, never Matched (a different product)")
# 15 Dec (fix 2): the same goods priced in a different unit - the line's value is a whole number of the PO's units
d = look(read(inv("I28", lines=(("BOX06", 100, 0.50),))))
pr = [c for L in d["match"]["lines"] for c in L["checks"] if c["what"] == "Price"]
ok(d["row"]["status"] == "matched" and "different unit" in pr[0]["detail"],
   "100 at 0.50 against the PO's 10 at 5.00 (packs of 10): Matched, priced in a different unit")
d = look(read(inv("I29", lines=(("BOX06", 4, 500.0),), net_amounts=[20.0])))
pr = [c for L in d["match"]["lines"] for c in L["checks"] if c["what"] == "Price"]
ok(d["row"]["status"] == "matched" and "priced per 100" in pr[0]["detail"] and "quantity x price" not in reasons(d),
   "4 at 500.00 per 100 = 20.00, as 4 at the PO's 5.00: Matched, priced per 100")
d = look(read(inv("I30", lines=(("BOX06", 5, 6.00),))))
ok(d["row"]["status"] == "check" and "price 6" in reasons(d),
   "a price rise (5 at 6.00 = 30.00, which is also 6 x 5.00) is never taken for a different unit: Check")
# 15 Dec (fix 4): one line on the PO, invoice lines with no code or unit price: checked by value
def lump(key, nets, gross=None):
    k = inv(key, po="POH-T003", vat_no="DE999999999", supplier="OTHER SUPPLIES GMBH", currency="EUR",
            lines=tuple(("", 1, x) for x in nets))
    for i, ln in enumerate(READS[k]["lines"]):
        ln.update(our_part_code="", description=f"Rail installation day {i + 1}", quantity="", unit_price="")
    return k
d = look(read(lump("I31", [200.0])))
pr = [c for L in d["match"]["lines"] for c in L["checks"] if c["what"] == "Price"]
ok(d["row"]["status"] == "matched" and "checked by value" in pr[0]["detail"],
   "one lump-sum line on a one-line PO, its value = 2 x 100.00 received: Matched, checked by value")
d = look(read(lump("I32", [120.0, 80.0])))
ok(d["row"]["status"] == "matched" and any(c["what"] == "Lump sum" for L in d["match"]["lines"] for c in L["checks"]),
   "two lines with no code on a one-line PO, 200.00 together: Matched as one lump")
d = look(read(lump("I33", [150.0, 150.0])))
ok(d["row"]["status"] == "check", "a lump worth more than is awaiting invoice (3 x 100.00, 2 received): Check")
mo = M.match({"id": "x", "data": dict(READS["I31"])}, M._xb("mig"), {})
ok(mo["x3_invoice"] and mo["x3_invoice"]["lines"][0]["qty"] == 2 and abs(mo["x3_invoice"]["lines"][0]["net"] - 200) < 0.01,
   "the Sage X3 invoice line is in the PO's units: 2 at 100.00 = 200.00")
d = look(read(inv("I26", lines=(("ZZZ99", 1, 7.77),), net=7.77)))
ok(d["row"]["status"] == "check" and "matches no PO line" in reasons(d), "a line like nothing on the PO: Check ('matches no PO line')")
# 15 Dec (invoice 8144): a PDF holding two invoices is never matched as one; the same invoice printed twice is noted
k = inv("I36"); READS[k]["other_invoice_numbers"] = ["I36B"]
d = look(read(k))
ok(d["row"]["status"] == "check" and "also holds I36B" in reasons(d), "a PDF with two invoices: Check - only the first was read")
k = inv("I37"); READS[k]["other_invoice_numbers"] = ["I37"]
d = look(read(k))
ok(d["row"]["status"] == "matched" and any(c["what"] == "More than one invoice" and c["ok"] is None for c in d["match"]["checks"]),
   "the same invoice printed twice in one PDF (a copy page): noted, still Matched")
ok("other_invoice_numbers" in M.SCHEMA["required"] and "other_invoice_numbers" in M.SYSTEM, "Claude is asked for the other invoices in a PDF")
# 15 Dec (invoice 8144 re-read from the command line had no key): reading again never throws away a good reading
k36 = [r["id"] for r in M.get_list("mig")["rows"] if r["invoice_number"] == "I36"][0]
_cr = M.claude_read
def _no_key(pdf):
    raise M.ReadError("Claude isn't switched on (test).")
M.claude_read = _no_key
try:
    M.post_read(json.dumps({"id": k36}).encode(), env="mig", force="1")
    ok(False, "a failed re-read says so")
except M.ReadError as e:
    ok("earlier reading is kept" in str(e) and (M._load_read(k36) or {}).get("data"),
       "a re-read that fails keeps the earlier reading (and says so)")
M.claude_read = _cr
said = []
rr = M.reread("I36", "mig", say=said.append)
ok(rr and rr[0]["status"] == "check" and any("other invoices in the PDF: I36B" in x for x in said),
   "reread by invoice number (command line): read again from where it was, the result and the other invoices shown")
ok(M.reread("NOPE-999", "mig", say=said.append) == [] and "No reading" in said[-1], "  ... an invoice number never read: says so")
# duplicates last - they change the first invoice's result too
first = read(inv("I21", number="DUP-1"))
second = read(inv("I22", number="DUP-1"))
both = [look(first), look(second)]
copies = [x for x in both if "A copy" in reasons(x)]
ok(len(copies) == 1 and copies[0]["row"]["status"] == "not_read" and all("Duplicate" not in reasons(x) for x in both),
   "the same PDF saved twice (same supplier, number and total): one is the invoice, the other marked a copy")
d1 = read(inv("I34", number="DUP-2"))
d2 = read(inv("I35", number="DUP-2", lines=(("BOX06", 4, 5.00),)))
ok("Duplicate" in reasons(look(d1)) and "Duplicate" in reasons(look(d2)) and "different total" in reasons(look(d2)),
   "the same invoice number with a different total: both flagged Duplicate (a real question)")

print("== the two environments never mix")
d = look(read(inv("I23", po="5029998")), env="uat")
ok(d["row"]["status"] == "no_po", "SDI Mig's register and POs aren't used for We are SDI")

print("== the pre-go-live test switch")
d = look(read(inv("I24", po="POH-T002", lines=(("BOX06", 5, 5.00),))))
ok(d["row"]["status"] == "check" and not d["row"]["test"], "before: 0 received, Check")
try:
    M.post_setting(json.dumps({"test_qty_ordered": True}).encode(), env="mig")
    ok(False, "switching on without a name is refused")
except M.ReadError:
    ok(True, "switching on without a name is refused")
M.post_setting(json.dumps({"test_qty_ordered": True, "by": "Tester"}).encode(), env="mig")
d = look(read(inv("I24", po="POH-T002", lines=(("BOX06", 5, 5.00),))))
ok(d["row"]["status"] == "matched" and d["row"]["test"], "test mode: against the PO line's quantity - Matched, marked TEST")
d = look(read(inv("I25", po="POH-T002", lines=(("BOX06", 6, 5.00),))))
ok(d["row"]["status"] == "check" and "on the PO line (test mode)" in reasons(d), "test mode: more than the PO line still Check")
ok(not M.get_info("uat")["test"]["on"], "test mode is per environment (We are SDI unaffected)")
until = M.TEST_UNTIL
M.TEST_UNTIL = dt.date.today().isoformat()
ok(M.qty_basis("mig") == "received", "on go-live day the switch stops working, though left on")
try:
    M.post_setting(json.dumps({"test_qty_ordered": True, "by": "Tester"}).encode(), env="mig")
    ok(False, "switching on after go-live is refused")
except M.ReadError:
    ok(True, "switching on after go-live is refused")
M.TEST_UNTIL = until
M.post_setting(json.dumps({"test_qty_ordered": False, "by": "Tester"}).encode(), env="mig")

print("== the work status")
L = M.get_list("mig")
ids = [r["id"] for r in L["rows"]][:2]
try:
    M.post_mark(json.dumps({"ids": ids, "state": "done"}).encode())
    ok(False, "marking without a name is refused")
except M.ReadError:
    ok(True, "marking without a name is refused")
M.post_mark(json.dumps({"ids": ids, "state": "query", "note": "asked the buyer", "by": "Tester"}).encode())
L = M.get_list("mig")
ok(L["work"]["query"] == 2 and all(r["work"]["by"] == "Tester" for r in L["rows"] if r["id"] in ids),
   "two invoices marked Query, with who and when")
ok("Work status" in M.get_csv("mig")[1].splitlines()[0], "the Excel download carries the work status")

print("== the background reader (off until switched on)")
src = TMP / "work" / "PL Invoices copy" / "2026" / "12 December"
src.mkdir(parents=True)
for k in ("A1", "A2", "A3"):
    inv(k)
    (src / f"{k}.pdf").write_bytes(f"%PDF-1.4\nINVTEST:{k}\n%%EOF".encode())
r = M.auto_run(dry=True, say=lambda *_: None)
ok(r["would_read"] == 3 and r["read"] == 0, "dry run: would read 3, reads none")
(TMP / "work" / "_auto_off").write_text("")
ok(M.auto_run(say=lambda *_: None)["state"] == "paused", "_auto_off pauses it")
(TMP / "work" / "_auto_off").unlink()
r = M.auto_run(max_run=2, say=lambda *_: None)
ok(r["read"] == 2, "a run reads no more than its cap (2)")
q = M._auto_info().get("queue") or []
ok(r["waiting"] == 1 and len(q) == 1 and q[0]["name"].endswith(".pdf") and q[0]["saved"],
   f"the control panel's 'Next to read': the one PDF still waiting, by name and when it was saved ({q})")
r = M.auto_run(say=lambda *_: None)
ok(r["read"] == 1 and r["already"] == 2, "the next run reads only what's new")
ok(r["waiting"] == 0 and M._auto_info().get("queue") == [], "nothing left: 'Next to read' is empty")

print("== the folder as a file explorer (16 Dec): folders with dates, any PDF opens by its place in the folder")
top = M.get_folder("")
ok(top["ok"] and [d["name"] for d in top["dirs"]] == ["2026"] and top["dirs"][0].get("when"), f"top level: the year folder, with its date ({top['dirs']})")
k_, b_ = M.get_pdf(path="2026/12 December/A1.pdf")
ok(k_ == "pdf" and b_.startswith(b"%PDF"), "a PDF opens by its place in the folder")
for bad in ("../secret.pdf", "2026/../../x.pdf", "C:/Windows/x.pdf", "2026", "2026/12 December/nothere.pdf"):
    try:
        M.get_pdf(path=bad)
        ok(False, f"refused: {bad}")
    except M.ReadError:
        ok(True, f"refused: {bad} (outside the folder, a folder, or not there)")
u = M.get_info("mig")["usage"]
ok(u["reads"] > 0 and u["avg_in"] == 3000 and u.get("cost") is not None, "the token tally and cost show on the screen")

print("== Farhana's Capture process: each line to the DELIVERY awaiting invoice (Sage X3 receipts)")
day = EXP / DAY
PO_LINES.append(("POH-T004", 1000, "S1", "SHLF9", 10, 10, 10.00, "GBP"))     # gross 10.00, net 9.00 (10% discount)
_write(EXP, PO_LINES)
pl = json.load(open(day / "po_lines.json"))
for r in pl:
    r["_id"] = f"{r['purchaseOrder.id']}~{r['lineNumber']}"
    r["netPrice"] = 9.0 if r["purchaseOrder.id"] == "POH-T004" else r["grossPrice"]
json.dump(pl, open(day / "po_lines.json", "w"))
json.dump([{"id": "PTH-R001", "receiptDate": "2026-11-25", "supplier._id": "S1", "supplierPackingSlip": "DN-23709",
            "recordUrl": "https://x3.test/PTH-R001"},
           {"id": "PTH-R002", "receiptDate": "2026-11-28", "supplier._id": "S1", "supplierPackingSlip": "DN-23800"},
           {"id": "PTH-R003", "receiptDate": "2026-11-29", "supplier._id": "S1", "supplierPackingSlip": ""},
           {"id": "PTH-R004", "receiptDate": "2026-11-30", "supplier._id": "S1", "supplierPackingSlip": "DN-24000"}],
          open(day / "po_receipts.json", "w"))


def rl(rid, ln, po, pol, part, rec, inv_, net):
    return {"_id": f"{rid}~{ln}", "purchaseReceipt.id": rid, "lineNumber": ln, "purchaseOrder.id": po,
            "purchaseOrderLine._id": f"{po}~{pol}",
            "product.code": part, "quantityInPurchaseUnitReceived": rec, "quantityInPurchaseUnitInvoiced": inv_,
            "quantityInPurchaseUnitReturned": 0, "quantityInPurchaseUnitRejected": 0, "netPrice": net, "supplier._id": "S1",
            "receiptDate": ""}


json.dump([rl("PTH-R001", 1000, "POH-T001", 1000, "BOX06", 6, 0, 5.0),     # delivery 1: 6, none invoiced
           rl("PTH-R002", 1000, "POH-T001", 1000, "BOX06", 4, 4, 5.0),     # delivery 2: 4, invoiced already
           rl("PTH-R003", 1000, "POH-T001", 2000, "PNL02", 2, 0, 12.5),    # no delivery note entered by Goods In
           rl("PTH-R004", 1000, "POH-T004", 1000, "SHLF9", 10, 0, 9.0)],
          open(day / "po_receipt_lines.json", "w"))
json.dump([{"id": "PI-0001", "billBySupplier._id": "S1", "supplierSourceDocument": "OLD-77", "status": "Posted",
            "invoiceType.code": "PINV"}], open(day / "purchase_invoices.json", "w"))
json.dump([{"id": f"SI-{i}", "billBySupplier._id": "S2", "supplierSourceDocument": f"OPEN-{i}", "invoiceType.code": "MINV"}
           for i in range(3)], open(day / "supplier_invoices.json", "w"))
info = M.get_info("mig")
ok(info["receipts_read"] and info["receipt_lines"] == 4 and info["x3_invoices"] == 4 and info["pull"]["state"] == "off",
   "the Ready panel counts Sage X3's receipts and invoices (and starts no read in a test)")
d = look(read(inv("R01", lines=(("BOX06", 6, 5.00),), dn=["DN-23709"])))
al = d["match"]["lines"][0]["receipts"]
ok(d["row"]["status"] == "matched" and len(al) == 1 and al[0]["receipt"] == "PTH-R001" and al[0]["qty"] == 6,
   f"6 invoiced, 6 awaiting on the delivery DN-23709: Matched to receipt PTH-R001 ({reasons(d)})")
ok(any(c["what"] == "Delivery note" and c["ok"] for c in d["match"]["lines"][0]["checks"]), "  ... and the delivery note agrees")
ok(al[0]["url"] == "https://x3.test/PTH-R001", "  ... with the receipt's own link into Sage X3 (open in Sage X3)")
v = d["match"]["x3_invoice"]
ok(v and v["supplier"] == "S1" and v["supplier_document"] == "R01" and v["lines"][0]["receipt"] == "PTH-R001",
   "  ... and the Sage X3 invoice it would make (step 6) is shown: supplier, their invoice number, each receipt line")
d = look(read(inv("R02", lines=(("BOX06", 7, 5.00),))))
ok(d["row"]["status"] == "check" and "only 6 awaiting invoice" in reasons(d),
   f"7 invoiced, 10 booked in but 4 already invoiced: Check ({reasons(d)[:110]})")
d = look(read(inv("R03", lines=(("BOX06", 4, 5.00),), dn=["DN-23800"])))
ok(d["row"]["status"] == "check" and "already invoiced" in reasons(d) and "DN-23800" in reasons(d),
   "an invoice for a delivery that's invoiced already (its delivery note): Check 'already invoiced', not another delivery")
d = look(read(inv("R04", lines=(("PNL02", 2, 12.50),), dn=["DN-55555"])))
dn_chk = [c for c in d["match"]["lines"][0]["checks"] if c["what"] == "Delivery note"]
ok(d["row"]["status"] == "matched" and dn_chk and dn_chk[0]["ok"] is None,
   "Goods In didn't enter the delivery note: Matched, with the delivery note shown as a note to look at")
d = look(read(inv("R05", po="POH-T002", lines=(("BOX06", 5, 5.00),))))
ok(d["row"]["status"] == "check" and "aren't booked in yet" in reasons(d), "no receipt in Sage X3 yet: Check 'goods aren't booked in yet'")
d = look(read(inv("R06", po="POH-T004", lines=(("SHLF9", 10, 9.00),))))
ok(d["row"]["status"] == "matched", "the PO line's NET price (after its discount) is the price matched")
d = look(read(inv("R07", po="POH-T004", lines=(("SHLF9", 10, 10.00),), net_amounts=[90.00])))
ok(d["row"]["status"] == "matched", "an invoice printing the gross price less the discount (line value at net): Matched")
d = look(read(inv("R08", po="POH-T004", lines=(("SHLF9", 10, 10.00),))))
ok(d["row"]["status"] == "check" and "price" in reasons(d), "the gross price with no discount taken: Check")
d = look(read(inv("R09", number="OLD-77")))
ok(d["row"]["status"] == "check" and "Already in Sage X3" in reasons(d) and "PI-0001" in reasons(d),
   "the supplier's invoice number is in Sage X3 already: Check, naming the Sage X3 invoice")
M.post_setting(json.dumps({"test_qty_ordered": True, "by": "Tester"}).encode(), env="mig")
d = look(read(inv("R10", po="POH-T002", lines=(("BOX06", 5, 5.00),))))
ok(d["row"]["status"] == "matched" and d["row"]["test"], "test mode, no receipts for the line: against the PO line, marked TEST")
d = look(read(inv("R11", lines=(("BOX06", 7, 5.00),))))
ok(d["row"]["status"] == "check" and "awaiting invoice" in reasons(d), "test mode, receipts there: the real receipt check still applies")
M.post_setting(json.dumps({"test_qty_ordered": False, "by": "Tester"}).encode(), env="mig")

print("== step 6: the portal creates the Sage X3 purchase invoice (not posted) - a stand-in for Sage X3, nothing sent")
_r01 = [r for r in M.get_list("mig")["rows"] if r["invoice_number"] == "R01"][0]["id"]
try:
    M.post_create(json.dumps({"id": _r01, "by": "Tester", "confirm": "R01"}).encode(), env="mig")
    ok(False, "with no invoice types read from Sage X3 yet, nothing can be created")
except M.ReadError as e:
    ok("invoice type" in str(e), "with no invoice types read from Sage X3 yet, nothing can be created")
json.dump([{"code": "PINV", "localizedDescription": "Purchase invoice", "purchaseInvoiceCategory": "invoice"},
           {"code": "PCRN", "localizedDescription": "Credit note", "purchaseInvoiceCategory": "creditMemo"},
           {"code": "MINV", "localizedDescription": "Migrated AP Open Invoice", "purchaseInvoiceCategory": "invoice"},
           {"code": "ICV", "localizedDescription": "Complementary Invoice", "purchaseInvoiceCategory": "additionalInvoice"}],
          open(day / "purchase_invoice_types.json", "w"))
SENT = []


def fake_send(env, data):
    SENT.append((env, data))
    return (True, f"PIH-TEST{len(SENT):04d}") if data.get("supplierSourceDocument") != "R04" else \
        (False, "X3 answered 400: invoice type not allowed")


M._send = fake_send
info = M.get_info("mig")
ok([t["code"] for t in info["itypes"]] == ["PINV", "PCRN", "MINV", "ICV"] and info["create"]["allowed"] and M.get_info("uat")["create"]["allowed"],
   "Sage X3's invoice types are listed; creating is on in SDI Mig and We are SDI")
r01 = [r for r in M.get_list("mig")["rows"] if r["invoice_number"] == "R01"][0]["id"]


def refused(body, env="mig"):
    try:
        M.post_create(json.dumps(body).encode(), env=env)
        return ""
    except M.ReadError as e:
        return str(e)


ok("Only a Matched invoice" in refused({"id": r01, "by": "Tester", "confirm": "R01"}, env="uat"),
   "in We are SDI it needs a match in We are SDI's own Sage X3 data - SDI Mig's never counts")
ok("who you are" in refused({"id": r01, "confirm": "R01"}), "creating without a name is refused")
c = M.get_info("mig")["create"]
ok(c["type"] == "PINV" and "(1 of them)" in c["type_how"],
   f"the invoice type is Sage X3's standard invoice type - never the go-live load's 'Migrated' one its 3 open items use, "
   f"nor a credit note or complementary type ({c['type_how']})")
try:
    M.post_setting(json.dumps({"invoice_type": "ZZZ", "by": "Tester"}).encode(), env="mig")
    ok(False, "an invoice type that isn't Sage X3's is refused")
except M.ReadError:
    ok(True, "an invoice type that isn't Sage X3's is refused")
M.post_setting(json.dumps({"invoice_type": "PINV", "by": "Tester"}).encode(), env="mig")
ok(M.get_info("mig")["create"]["type"] == "PINV", "the invoice type is kept, with who set it")
ok("Type the invoice number" in refused({"id": r01, "by": "Tester", "confirm": "R0X"}), "the wrong invoice number typed: refused")
ok(not SENT, "  ... and nothing was sent to Sage X3 for any of those")
out = M.post_create(json.dumps({"id": r01, "by": "Tester", "confirm": " r01 "}).encode(), env="mig")
env_, data = SENT[-1]
ln = data["purchaseInvoiceLines"][0]
ok(out["x3_id"] == "PIH-TEST0001" and env_ == "mig" and data["invoiceType"] == "PINV" and data["site"] == "S01A"
   and data["billBySupplier"] == "S1" and data["supplierSourceDocument"] == "R01" and data["sourceDocumentDate"] == "2026-12-01"
   and data["currency"] == "GBP" and data["totalAmountExcludingTax"] == 30.0 and data["totalAmountIncludingTax"] == 36.0,
   f"created: the header in Sage X3's field names ({out['x3_id']})")
ok(ln == {"purchaseReceipt": "PTH-R001", "purchaseReceiptLine": "PTH-R001~1000", "purchaseOrder": "POH-T001",
          "purchaseOrderLine": "POH-T001~1000", "product": "BOX06", "quantityInPurchaseUnitInvoiced": 6, "netPrice": 5.0},
   "  ... each line against its receipt line and PO line, the quantity and the net price")
ok("status" not in data, "  ... and no status sent: Sage X3 makes it not posted")
row = [r for r in M.get_list("mig")["rows"] if r["id"] == r01][0]
ok(row["status"] == "created" and row["x3_id"] == "PIH-TEST0001", "the invoice now shows Created in Sage X3, with its number")
ok(row["work"]["state"] == "done" and row["work"].get("auto") and "Created in Sage X3" in row["work"]["note"],
   "  ... and its work status is Done by itself (15 Dec, James: auto mark Done)")
json.dump([{"id": "PI-0001", "billBySupplier._id": "S1", "supplierSourceDocument": "OLD-77", "status": "Posted",
            "invoiceType.code": "PINV"},
           {"id": "PIH-TEST0001", "billBySupplier._id": "S1", "supplierSourceDocument": "R01", "invoiceType.code": "PINV",
            "recordUrl": "https://x3.test/PIH-TEST0001"}], open(day / "purchase_invoices.json", "w"))
ok(M.get_detail(r01, "mig")["match"]["created"]["url"] == "https://x3.test/PIH-TEST0001",
   "once Sage X3's copy has it, the created invoice links straight to it in Sage X3")
ok("Already created" in refused({"id": r01, "by": "Tester", "confirm": "R01"}), "creating it a second time is refused")
r02 = [r for r in M.get_list("mig")["rows"] if r["invoice_number"] == "R02"][0]["id"]
ok("Only a Matched invoice" in refused({"id": r02, "by": "Tester", "confirm": "R02"}), "an invoice that needs a look (Check) can't be created")
M.post_setting(json.dumps({"test_qty_ordered": True, "by": "Tester"}).encode(), env="mig")
r10 = [r for r in M.get_list("mig")["rows"] if r["invoice_number"] == "R10"][0]["id"]
ok("test-mode match" in refused({"id": r10, "by": "Tester", "confirm": "R10"}), "a test-mode match (no receipts) can't be created")
M.post_setting(json.dumps({"test_qty_ordered": False, "by": "Tester"}).encode(), env="mig")
r04 = [r for r in M.get_list("mig")["rows"] if r["invoice_number"] == "R04"][0]["id"]
msg = refused({"id": r04, "by": "Tester", "confirm": "R04"})
ok("didn't create it" in msg and "not allowed" in msg and f"mig:{r04}" not in M._created(),
   "Sage X3 refuses: the reason is shown and nothing is recorded as created")
log = [json.loads(x) for x in (TMP / "work" / "created_log.jsonl").read_text().splitlines()]
ok(len(log) == 2 and log[0]["ok"] and not log[1]["ok"] and log[0]["by"] == "Tester" and log[0]["payload"]["invoiceType"] == "PINV",
   "every attempt is logged: who, when, what was sent, Sage X3's answer")

print("== 14 Dec: create every ticked Matched invoice in one go; the background reader switched on / off from the screen")
ok("Type the invoice number" in refused({"id": r04, "by": "Tester"}), "one invoice with no number typed: still refused")


def refused_all(body, env="mig"):
    try:
        M.post_create_all(json.dumps(body).encode(), env=env)
        return ""
    except M.ReadError as e:
        return str(e)


rows_now = M.get_list("mig")["rows"]
matched = [r["id"] for r in rows_now if r["status"] == "matched"]
ids = matched + [r01, r02]
ok("Type " + str(len(ids)) in refused_all({"ids": ids, "by": "Tester", "confirm": "1"}), "the wrong count typed: refused")
ok("who you are" in refused_all({"ids": [r02], "confirm": "1"}), "no name: refused, nothing sent")
n_sent = len(SENT)
out = M.post_create_all(json.dumps({"ids": ids, "by": "Tester", "confirm": str(len(ids))}).encode(), env="mig")
res = {x["id"]: x for x in out["results"]}
good = [i for i in matched if i != r04]
ok(out["created"] == len(good) and all(res[i]["ok"] and res[i]["x3_id"].startswith("PIH-TEST") for i in good),
   f"every Matched invoice ticked is created ({out['created']}), each with its Sage X3 number")
ok(not res[r04]["ok"] and "not allowed" in res[r04]["error"], "  ... one Sage X3 refuses is reported, and the rest still go")
ok(not res[r01]["ok"] and "Already created" in res[r01]["error"], "  ... one already created is skipped, not sent twice")
ok(not res[r02]["ok"] and "Only a Matched" in res[r02]["error"], "  ... a Check invoice ticked by mistake is refused")
ok(len(SENT) - n_sent == len(good) + (1 if r04 in matched else 0), "  ... Sage X3 is called only for the Matched ones")
ok("At most" in refused_all({"ids": ["%064x" % k for k in range(M.CREATE_ALL_MAX + 1)], "by": "Tester",
                            "confirm": str(M.CREATE_ALL_MAX + 1)}), f"more than {M.CREATE_ALL_MAX} at once: refused")
M.post_setting(json.dumps({"auto_read": False, "by": "Tester"}).encode(), env="mig")
ok((TMP / "work" / "_auto_off").exists() and M.get_info("mig")["auto"]["paused"], "the reader switched off from the screen")
M.post_setting(json.dumps({"auto_read": True, "by": "Tester"}).encode(), env="mig")
ok(not (TMP / "work" / "_auto_off").exists() and not M.get_info("mig")["auto"]["paused"], "  ... and on again")

print("== 15 Dec: the Access test switch - matching against Access's own POs (an export file), never created")
#            po, line, date, access sup, sage sup, part, unit, cur, ordered, delivered, rejected, invoiced, price
M.access_export(rows=[["5040001", 1, "20261120", "TPK01", "S1", "BOX06", "EA", "GBP", 10, 10, 0, 4, 5.0],
                      ["5040001", 2, "20261120", "TPK01", "S1", "PNL02", "EA", "GBP", 4, 2, 0, 0, 12.5],
                      ["5040002", 1, "20261121", "TPK01", "S1", "RAIL1", "EA", "GBP", 6, 6, 2, 0, 9.0]], say=lambda *_: None)
ok(M.access_file().exists() and not M.access_on("mig"), "the Access export is written; the switch is off until someone turns it on")
d = look(read(inv("A01", po="5040001", lines=(("BOX06", 10, 5.00),))))
ok(d["row"]["status"] == "no_po", "switch off: an Access PO number not in Sage X3 or the register is No PO, as before")
M.post_setting(json.dumps({"test_access": True, "by": "Tester"}).encode(), env="mig")
ok(M.access_on("mig") and not M.access_on("uat"), "switched on for SDI Mig only")
d = look(read(inv("A02", po="5040001", lines=(("BOX06", 10, 5.00),))))
ok(d["row"]["status"] == "matched" and d["row"]["test"] and d["match"]["pos"] == ["5040001"],
   f"switch on: the invoice matches Access's PO 5040001 on part, price and quantity delivered - as TEST ({reasons(d)})")
ok(any(c["what"] == "Access" and "already invoiced in Access" in c["detail"] for ln in d["match"]["lines"] for c in ln["checks"]),
   "  ... and it says how much of that PO line Access has already invoiced (shown, not taken off)")
d = look(read(inv("A03", po="5040001", lines=(("PNL02", 3, 12.50),))))
ok(d["row"]["status"] == "check" and "only 2 received" in reasons(d), "more invoiced than Access says was delivered: Check")
d = look(read(inv("A04", po="5040002", lines=(("RAIL1", 6, 9.00),))))
ok(d["row"]["status"] == "check" and "only 4 received" in reasons(d), "rejected goods are taken off what was delivered (6 - 2): Check")
d = look(read(inv("A05", po="PO-5040001", lines=(("BOX06", 10, 5.00),))))
ok(d["row"]["status"] == "matched", "a PO printed 'PO-5040001' is read as Access PO 5040001")
ok("can't be created" in refused({"id": [r for r in M.get_list("mig")["rows"] if r["invoice_number"] == "A02"][0]["id"], "by": "Tester", "confirm": "A02"}),
   "an Access test match can't be created in Sage X3")
csv_text = M.get_csv("mig")[1]
ok("Access PO line: delivered less rejected and invoiced (TEST)" in csv_text, "the Excel (CSV) says the quantity was checked against Access (TEST)")
ok(M.get_info("mig")["access"]["on"] and M.get_info("mig")["access"]["pos"] == 2, "the screen's info shows the switch and the export (2 POs)")
# 15 Dec (James: hourly is far too slow): every 5 minutes while the screen is open, a "Refresh from Access now" button,
# and never two exports at once
ok(M.ACCESS_MAX_AGE == 300 and M.get_info("mig")["access"]["every"] == 5, "the Access export is kept to within 5 minutes")
_real = M.access_export
M.access_export = lambda say=None, **k: 7
r_ = M.post_access_refresh(b"{}", env="mig")
ok(r_["ok"] and r_["lines"] == 7, "Refresh from Access now: reads Access at once and says how many PO lines")
lk = M.access_file().parent / "_exporting"
lk.write_text("x")
ok(M._try_export() is None, "  ... not while another refresh is running (the lock file)")
os.utime(lk, (time.time() - 700, time.time() - 700))
ok(M._try_export() == 7 and not lk.exists(), "  ... a lock left by a run that died (over 10 minutes) is taken over, then removed")
M.access_export = lambda say=None, **k: (_ for _ in ()).throw(RuntimeError("Access is down"))
try:
    M.post_access_refresh(b"{}", env="mig")
    ok(False, "a failed refresh says why")
except M.ReadError as e:
    ok("Access is down" in str(e) and "Access is down" in M.get_info("mig")["access"]["error"], "a failed refresh says why, on the button and the tile")
M.access_export = _real
try:
    M.post_access_refresh(b"{}", env="uat")
    ok(False, "refresh refused where the switch is off")
except M.ReadError:
    ok(True, "Refresh from Access now is refused where Access matching is off (We are SDI)")
M._access_refresh_bg()
ok(not (M._BG.get("t") and M._BG["t"].is_alive()), "the background refresh never starts in tests (PINV_NO_PULL)")
# 15 Dec: Access's goods-in deliveries (ASC_DVY_TBL, RS rows) - each delivery with the supplier's delivery note
#              id, receipt, dvy_no, po, part, date, qty, invoiced, outstanding, value, del note, supplier
M.access_export(rows=[["5040001", 1, "20261120", "TPK01", "S1", "BOX06", "EA", "GBP", 10, 10, 0, 4, 5.0],
                      ["5040001", 2, "20261120", "TPK01", "S1", "PNL02", "EA", "GBP", 4, 2, 0, 0, 12.5]],
                deliveries=[[901, 7001, 1, "5040001", "BOX06", "20261125", 6, 4, 2, 30.0, "DN-A", "TPK01"],
                            [902, 7002, 2, "5040001", "BOX06", "20261202", 4, 0, 4, 20.0, "DN-B", "TPK01"],
                            [903, 7003, 3, "5040001", "PNL02", "20261202", 2, 0, 2, 25.0, "DN-B", "TPK01"],
                            [904, 7004, 4, "5040001", "BOX06", "20261120", 3, 3, 0, 15.0, "DN-C", "TPK01"]],
                pl=[["TPK01", "S1", "A15", "INV", "20261212", "GBP", 60.00, "5040001", "88015"],
                    ["TPK01", "S1", "A17", "INV", "20261212", "GBP", 18.00, "5040001", "88017"]], say=lambda *_: None)
ok(M.get_info("mig")["access"]["deliveries"] == 4, "the export holds Access's deliveries too (4)")
d = look(read(inv("A11", po="5040001", lines=(("BOX06", 4, 5.00),), dn=("DN-B",))))
ok(d["row"]["status"] == "matched" and "GRN 7002" in reasons(d) + json.dumps(d["match"]["lines"]),
   f"an invoice naming delivery note DN-B matches that Access delivery (GRN 7002) ({reasons(d)})")
d = look(read(inv("A12", po="5040001", lines=(("BOX06", 7, 5.00),), dn=("DN-A",))))
ok(d["row"]["status"] == "check" and "only 2 awaiting invoice" in reasons(d) and "DN-A" in reasons(d),
   f"7 invoiced against DN-A, which brought 6 and Access has invoiced 4 of: only 2 waiting - Check, as Sage X3 ({reasons(d)[:90]})")
d = look(read(inv("A13", po="5040001", lines=(("BOX06", 10, 5.00),))))
ok(d["row"]["status"] == "check" and "only 6 awaiting invoice" in reasons(d),
   f"no delivery note, 10 invoiced, not keyed in Access: only what Access hasn't invoiced waits (2 + 4) - Check, as Sage X3 ({reasons(d)[:80]})")
d = look(read(inv("A16", po="5040001", lines=(("BOX06", 3, 5.00),), dn=("DN-C",))))
ok(d["row"]["status"] == "check" and "already invoiced" in reasons(d) and "invoiced in Access" in reasons(d),
   f"an invoice for delivery DN-C, which Access has invoiced in full, not keyed there: 'already invoiced' ({reasons(d)[:90]})")
d = look(read(inv("A17", po="5040001", lines=(("BOX06", 3, 5.00),), dn=("DN-C",))))
ok(d["row"]["status"] == "matched" and "GRN 7004" in json.dumps(d["match"]["lines"]),
   f"the same invoice keyed in Access by Finance: its delivery DN-C is counted back - Matched ({reasons(d)})")
d = look(read(inv("A15", po="5040001", lines=(("BOX06", 10, 5.00),))))
dl = json.dumps(d["match"]["lines"])
ok(d["row"]["status"] == "matched" and "2 of 2 awaiting invoice on GRN 7001" in dl and "4 of 4 awaiting invoice on GRN 7002" in dl
   and "4 on GRN 7001 (invoiced in Access - by this invoice" in dl,
   f"keyed in Access, no delivery note: what Access hasn't invoiced first, then its own share counted back, newest delivery first ({reasons(d)})")
# 15 Dec: what Finance keyed in Access's purchase ledger - the answer key for testing
#      access sup, sage sup, ref, type, date, currency, gross, order no, access no
M.access_export(rows=[["5040001", 1, "20261120", "TPK01", "S1", "BOX06", "EA", "GBP", 10, 10, 0, 4, 5.0]],
                deliveries=[[901, 7001, 1, "5040001", "BOX06", "20261125", 10, 0, 10, 50.0, "DN-A", "TPK01"]],
                pl=[["TPK01", "S1", "A21", "INV", "20261210", "GBP", 60.00, "5040001", "88001"],
                    ["TPK01", "S1", "A22", "INV", "20261210", "GBP", 61.50, "5040001", "88002"],
                    ["TPK01", "S1", "A24", "INV", "20261210", "EUR", 51.86, "5040001", "88003"]], say=lambda *_: None)
d = look(read(inv("A21", po="5040001", lines=(("BOX06", 10, 5.00),))))
kc = [c for c in d["match"]["checks"] if c["what"] == "Keyed in Access"]
ok(kc and kc[0]["ok"] is True and "the same as read" in kc[0]["detail"] and d["row"]["status"] == "matched",
   f"an invoice Finance keyed in Access: found, same gross - shown, the result unchanged ({kc[0]['detail'] if kc else '-'})")
d = look(read(inv("A22", po="5040001", lines=(("BOX06", 10, 5.00),))))
kc = [c for c in d["match"]["checks"] if c["what"] == "Keyed in Access"]
ok(kc and kc[0]["ok"] is False and "check the reading" in kc[0]["detail"] and d["row"]["status"] == "check"
   and "Keyed in Access: Finance keyed a gross of 61.50" in reasons(d),
   "  ... keyed with a different gross: a Check - check the reading (never Matched while testing against Access)")
d = look(read(inv("A23", po="5040001", lines=(("BOX06", 10, 5.00),))))
ok(any(c["what"] == "Keyed in Access" and "not found" in c["detail"] for c in d["match"]["checks"]), "  ... not keyed in Access: says so")
d = look(read(inv("A24", po="5040001", currency="EUR", lines=(("BOX06", 10, 5.00),))))
kc = [c for c in d["match"]["checks"] if c["what"] == "Keyed in Access"]
ok(kc and kc[0]["ok"] is None and "in GBP" in kc[0]["detail"],
   "  ... a euro invoice: Access keeps it in pounds, so its gross isn't compared (not a reading to check)")
csv_text = M.get_csv("mig")[1]
ok("Keyed in Access" in csv_text.splitlines()[0] and ",NO" in csv_text, "the Excel (CSV) has 'Keyed in Access' and 'Gross agrees with Access'")
rows_ = {r["invoice_number"]: r for r in M.get_list("mig")["rows"]}
ok(rows_["A21"]["work"]["state"] == "done" and "Already keyed in Access" in rows_["A21"]["work"]["note"]
   and rows_["A23"]["work"]["state"] == "",
   "an invoice Finance already keyed in Access is Done by itself; one not keyed stays To do")
uat_ = {r["invoice_number"]: r for r in M.get_list("uat")["rows"]}
ok(uat_["A21"]["work"]["state"] == "done", "  ... whichever environment the screen is on (Access matching off for We are SDI)")
M.post_mark(json.dumps({"ids": [rows_["A21"]["id"]], "state": "", "by": "Tester"}).encode())
ok({r["invoice_number"]: r for r in M.get_list("mig")["rows"]}["A21"]["work"]["state"] == "",
   "  ... set back to To do by hand: a hand choice always wins")
_u = M.TEST_UNTIL
M.TEST_UNTIL = "2000-01-01"
ok({r["invoice_number"]: r for r in M.get_list("mig")["rows"]}["A22"]["work"]["state"] == "",
   "  ... and from go-live nothing is marked Done because of Access")
M.TEST_UNTIL = _u
ok(M.get_list("mig")["work"]["done"] >= 1, "the Done tile counts them")
# 15 Dec (the self-test: 125 of 180): an invoice in Sage X3 because the migration loaded Access's open supplier invoices -
# keyed in Access, so its Sage X3 copy is the migrated one: a note, not a Check. Not keyed in Access: still a Check.
_pi = json.load(open(day / "purchase_invoices.json"))
json.dump(_pi + [{"id": "SI-MIG1", "billBySupplier._id": "S1", "supplierSourceDocument": "MIG-501", "status": "toValidate",
                  "invoiceType.code": "PINV"},
                 {"id": "SI-MIG2", "billBySupplier._id": "S1", "supplierSourceDocument": "MIG-502", "status": "toValidate",
                  "invoiceType.code": "PINV"}], open(day / "purchase_invoices.json", "w"))
os.utime(day / "purchase_invoices.json", (time.time() + 5, time.time() + 5))
M.access_export(rows=[["5040001", 1, "20261120", "TPK01", "S1", "BOX06", "EA", "GBP", 10, 10, 0, 0, 5.0]],
                deliveries=[[901, 7001, 1, "5040001", "BOX06", "20261125", 10, 0, 10, 50.0, "DN-A", "TPK01"]],
                pl=[["TPK01", "S1", "MIG-501", "INV", "20261125", "GBP", 60.00, "5040001", "88077"]], say=lambda *_: None)
d = look(read(inv("MIG-501", po="5040001", lines=(("BOX06", 10, 5.00),))))
dc = [c for c in d["match"]["checks"] if c["what"] == "Already in Sage X3"]
ok(d["row"]["status"] == "matched" and dc and dc[0]["ok"] is None and "migrated copy" in dc[0]["detail"],
   f"Access test: keyed in Access and in Sage X3 as the migrated copy - a note, Matched ({dc[0]['detail'][:70] if dc else '-'})")
M.access_export(rows=[["5040001", 1, "20261120", "TPK01", "S1", "BOX06", "EA", "GBP", 10, 10, 0, 0, 5.0]],
                deliveries=[[901, 7001, 1, "5040001", "BOX06", "20261125", 10, 0, 10, 50.0, "DN-A", "TPK01"]],
                pl=[], say=lambda *_: None)
d = look(read(inv("MIG-502", po="5040001", lines=(("BOX06", 10, 5.00),))))
ok(d["row"]["status"] == "check" and "already in Sage X3" in reasons(d),
   f"  ... not keyed in Access: in Sage X3 already is still a Check ({reasons(d)[:70]})")
M.access_export(rows=[["5040003", 1, "20261120", "TPK01", "S1", "RAIL1", "EA", "GBP", 5, 0, 0, 0, 9.0]], deliveries=[], say=lambda *_: None)
d = look(read(inv("A14", po="5040003", lines=(("RAIL1", 5, 9.00),))))
ok(d["row"]["status"] == "check" and "only 0 received" in reasons(d), "no deliveries in the export: back to the PO line's delivered total (0): Check")
M.post_setting(json.dumps({"test_access": False, "by": "Tester"}).encode(), env="mig")
# 15 Dec: the Access switch stops by itself on go-live, like the test mode, and can't be switched on after it
M.post_setting(json.dumps({"test_access": True, "by": "Tester"}).encode(), env="mig")
_until = M.TEST_UNTIL
M.TEST_UNTIL = "2000-01-01"
ok(not M.access_on("mig") and M._access_info("mig")["expired"], "after go-live the Access switch is off, whatever was left on")
try:
    M.post_setting(json.dumps({"test_access": True, "by": "Tester"}).encode(), env="mig"); _r = "accepted"
except M.ReadError as e:
    _r = str(e)
ok("stopped on" in _r, "and it can't be switched on after go-live")
M.TEST_UNTIL = _until
ok(M.access_on("mig"), "before go-live it is on again as it was left")
M.post_setting(json.dumps({"test_access": False, "by": "Tester"}).encode(), env="mig")
d = look(read(inv("A06")))
ok(d["match"]["pos"] == ["POH-T001"] and not d["row"]["test"] and "awaiting invoice" in reasons(d),
   "switched off: back to Sage X3's own POs and receipts (POH-T001, checked against its deliveries)")

print("== 23 Dec: goods received in Access before go-live - matched from go-live to a final copy of Access")
_quiet = lambda *_: None
ok(M.FINAL_PO_WHERE in M.ACCESS_EXPORT_SQL.replace("WHERE  p.POR_ORDER_DATE >= DATEADD(month, -18, GETDATE())", M.FINAL_PO_WHERE)
   and M.FINAL_DVY_WHERE in M.ACCESS_DVY_SQL.replace(
       "WHERE  d.DVY_TRANS_TYPE = 'RS' AND d.DVY_DATE >= DATEADD(month, -18, GETDATE())", M.FINAL_DVY_WHERE),
   "the final copy reads every line still awaiting invoice, however old")


class FakeCur:                                       # stands in for Access: keeps the SQL, gives nothing back
    seen = []
    description = [("PUL_SUPCODE",)]

    def execute(self, q, *a):
        FakeCur.seen.append(q)

    def fetchall(self):
        return []

    def fetchone(self):
        return None


class FakeCn:
    def cursor(self):
        return FakeCur()

    def close(self):
        pass


_conn = M._access_conn
M._access_conn = lambda: FakeCn()
try:
    M.access_final(say=_quiet)
    _r = "taken"
except M.ReadError as e:
    _r = str(e)
M._access_conn = _conn
ok("Not taken" in _r and not M.access_file(M._copy_dir()).exists(), "Access giving nothing back: no final copy is written, and it says so")
ok(all(q.lstrip().upper().startswith(("SELECT", "WITH", "--")) for q in FakeCur.seen) and "POR_QTY_INVOICED, 0)" in FakeCur.seen[0]
   and "DVY_QTY_INVOICED, 0))" in FakeCur.seen[1], "  ... it only ever reads (SELECT), with the wider rule in both queries")

#  Access when it stopped. 5029998 is on Sage X3 too, as POH-T001 (the register): 8 of BOX06 came in on Access, 12 were still to come
F_ROWS = [["5029998", 1, "20261120", "TPK01", "S1", "BOX06", "EA", "GBP", 20, 8, 0, 0, 5.0],
          ["5060001", 1, "20230310", "TPK01", "S1", "BOX06", "EA", "GBP", 10, 10, 0, 0, 5.0],
          ["5060002", 1, "20261101", "TPK01", "S1", "RAIL1", "EA", "GBP", 6, 6, 2, 0, 9.0],
          ["5060003", 1, "20261101", "TPK01", "S1", "PNL02", "EA", "GBP", 5, 5, 0, 5, 12.5],
          ["5060004", 1, "20261101", "TPK01", "S1", "BOX06", "EA", "GBP", 30, 30, 0, 0, 5.0]]
F_DVY = [[911, 8001, 1, "5029998", "BOX06", "20261128", 8, 0, 8, 40.0, "OLD-1", "TPK01"],
         [912, 8002, 2, "5060001", "BOX06", "20230320", 10, 0, 10, 50.0, "OLD-2", "TPK01"],
         [913, 8003, 3, "5060002", "RAIL1", "20261110", 6, 0, 6, 54.0, "OLD-3", "TPK01"],
         [914, 8004, 4, "5060003", "PNL02", "20261110", 5, 5, 0, 62.5, "OLD-4", "TPK01"],
         [915, 8005, 5, "5060004", "BOX06", "20261110", 10, 0, 10, 50.0, "OLD-5A", "TPK01"],
         [916, 8006, 6, "5060004", "BOX06", "20261117", 20, 0, 20, 100.0, "OLD-5B", "TPK01"]]
F_PL = [["TPK01", "S1", "F-DONE", "INV", "20261110", "GBP", 75.00, "5060003", "90001"],
        ["TPK01", "S1", "F-DIFF", "INV", "20261110", "GBP", 99.00, "5060003", "90002"],
        ["OTH01", "S2", "F-SAME", "INV", "20250110", "GBP", 60.00, "5011111", "90003"]]
M.TEST_UNTIL = "2026-12-20"                          # go-live has passed
_inf = M.get_info("mig")["final"]
ok(_inf["live"] and _inf["missing"] and _inf["on"] and not _inf["final"], "from go-live with no final copy yet: the last export is used, and the screen says it's missing")
A_ = M.access_final(say=_quiet, data=(F_ROWS, F_DVY, F_PL))
ok(A_["awaiting"]["lines"] == 4 and A_["awaiting"]["value"] == {"GBP": 40.0 + 50.0 + 36.0 + 150.0} and A_["awaiting"]["years"] == {"2023": 1, "2026": 3},
   f"the final copy says what is received and not invoiced, for Finance's accrual ({A_['awaiting']})")
_inf = M.get_info("mig")["final"]
ok(_inf["on"] and _inf["final"] and not _inf["missing"] and _inf["pos"] == 5 and M.get_info("uat")["final"]["on"],
   "the final copy is used from then on, on every environment, with no switch")
try:
    M.access_final(say=_quiet, data=(F_ROWS, F_DVY, F_PL)); _r = "overwritten"
except M.ReadError as e:
    _r = str(e)
ok("taken already" in _r, "a second final copy is refused")
M.access_final(say=_quiet, data=(F_ROWS, F_DVY, F_PL), again=True)
ok(len(list((TMP / "work" / "access").glob("final_*"))) == 1 and M.access_file(M._copy_dir()).exists(), "  ... unless asked for (--again), and the earlier one is kept")


def when(key, day):
    READS[key]["invoice_date"] = day
    return key


def st_(d):
    return d["row"]["status"]


d = look(read(inv("F1", po="5060001", lines=(("BOX06", 6, 5.00),))))
ok(st_(d) == "access" and not d["row"]["test"] and d["match"]["access_entry"]["lines"][0]["qty"] == 6 and d["po_view"],
   f"an order only Access had (2023): matched to the goods received there, with what to enter by hand ({reasons(d)})")
f1 = d["row"]["id"]
ok("received in Access before go-live" in refused({"id": f1, "by": "Tester", "confirm": "F1"}), "  ... and it can't be created in Sage X3")
time.sleep(1.1)                                      # read_at is to the second, and decides who comes first
d = look(read(inv("F2", po="5060001", lines=(("BOX06", 6, 5.00),))))
ok(st_(d) == "check" and "only 4" in reasons(d) and "matched to invoice F1" in reasons(d),
   f"a second invoice for the same goods: only the 4 left, and it names the invoice that took the rest ({reasons(d)})")
time.sleep(1.1)
d = look(read(inv("F3", po="5060001", lines=(("BOX06", 4, 5.00),))))
ok(st_(d) == "access", f"  ... a third for exactly the 4 left is matched ({reasons(d)})")
time.sleep(1.1)
d = look(read(inv("F4", po="5060001", lines=(("BOX06", 1, 5.00),))))
ok(st_(d) == "check" and "nothing left to invoice" in reasons(d) and "F1" in reasons(d) and "F3" in reasons(d),
   f"  ... and a fourth finds nothing left ({reasons(d)})")
ok(st_(look(f1)) == "access", "  ... while the first keeps its match when looked at again")
d = look(read(inv("F5", po="5060002", lines=(("RAIL1", 6, 9.00),))))
ok(st_(d) == "check" and "rejected in Access" in reasons(d), f"goods rejected in Access aren't paid for ({reasons(d)})")
d = look(read(inv("F6", po="5060002", lines=(("RAIL1", 4, 9.00),))))
ok(st_(d) == "access", f"  ... the 4 accepted are ({reasons(d)})")
d = look(read(inv("F-DONE", po="5060003", lines=(("PNL02", 5, 12.50),))))
ok(st_(d) == "check" and "Already entered in Access before go-live (dated 10/11/26)" in reasons(d) and d["row"]["work"]["state"] == "done",
   f"entered in Access before go-live: stopped, and Done by itself ({reasons(d)[:90]})")
d = look(read(inv("F-DIFF", po="5060003", lines=(("PNL02", 5, 12.50),))))
ok(st_(d) == "check" and "gross of 99.00" in reasons(d) and d["row"]["work"]["state"] == "", "  ... with a different gross: stopped, but left To do for someone to look at")
d = look(read(inv("F-SAME", po="5060004", lines=(("BOX06", 10, 5.00),), dn=("OLD-5A",))))
ok(st_(d) == "access", f"another supplier's old invoice with the same number doesn't stop a new one ({reasons(d)})")
d = look(read(inv("F7", po="5060004", lines=(("BOX06", 15, 5.00),), dn=("OLD-5B",))))
ok(st_(d) == "access" and d["match"]["lines"][0]["receipts"][0]["receipt"] == "GRN 8006", "the delivery note picks the delivery in Access")

# one order on both systems: 8 received in Access; on Sage X3 6 awaiting on DN-23709
d = look(read(inv("G1", po="5029998", lines=(("BOX06", 6, 5.00),), dn=("DN-23709",))))
ok(st_(d) == "matched" and d["match"]["route"] == "x3" and d["match"]["pos"] == ["POH-T001"] and d["match"]["x3_invoice"],
   f"on both systems, the delivery note is Sage X3's: matched there, and can be created ({reasons(d)})")
d = look(read(inv("G2", po="5029998", lines=(("BOX06", 6, 5.00),))))
ok(st_(d) == "check" and "either delivery" in reasons(d) and not d["match"]["x3_invoice"], f"  ... no delivery note, either could be right: Check, never a guess ({reasons(d)[:80]})")
d = look(read(inv("G3", po="5029998", lines=(("BOX06", 14, 5.00),))))
ok(st_(d) == "check" and "Covers goods from both systems" in reasons(d), f"  ... 14 invoiced = 8 in Access + 6 in Sage X3: Check, says so ({reasons(d)[:90]})")
d = look(read(when(inv("G4", po="5029998", lines=(("BOX06", 7, 5.00),)), "2026-12-22")))
ok(st_(d) == "check" and "may not be booked in on Sage X3 yet" in reasons(d),
   f"  ... dated after go-live, only Access has enough, but more was still to come: Check ({reasons(d)[:80]})")
d = look(read(inv("G5", po="5029998", lines=(("BOX06", 8, 5.00),), dn=("OLD-1",))))
ok(st_(d) == "access" and d["match"]["pos"] == ["5029998"], f"  ... the delivery note is Access's: matched there ({reasons(d)})")
d = look(read(inv("G6", po="POH-T001", lines=(("BOX06", 6, 5.00),), dn=("DN-23709",))))
ok(st_(d) == "matched" and d["match"]["route"] == "x3", "an invoice quoting a Sage X3 order is matched only there, as before")
d = look(read(inv("G7", po="5099999", lines=(("BOX06", 6, 5.00),))))
ok(st_(d) == "no_po", "an order in neither: No PO")

# Finance marks one Done after entering it by hand: its goods stay used, and it goes first
f2 = [r["id"] for r in M.get_list("mig")["rows"] if r["invoice_number"] == "F2"][0]
M.post_mark(json.dumps({"ids": [f1], "state": "done", "by": "Tester"}).encode())
rows_ = {r["invoice_number"]: r for r in M.get_list("mig")["rows"]}
ok(rows_["F1"]["status"] == "access" and rows_["F1"]["work"]["state"] == "done" and rows_["F2"]["status"] == "check", "an invoice marked Done keeps the goods it was matched to")
n_ = M.get_list("mig")["counts"] if "counts" in M.get_list("mig") else {}
ok(sum(1 for r in rows_.values() if r["status"] == "access") >= 6 and "Access delivery, received before go-live" in M.get_csv("mig")[1],
   "the list and the Excel (CSV) say which are for goods received in Access")
import pinv_morning_email as ME  # noqa: E402
try:
    _L = M.get_list("mig")
    subj, body = ME.build(_L, [], {}, [], "mig", dt.date.today())
    ok("to enter by hand" in subj and "Goods received in Access before go-live" in body, f"the morning email lists them apart ({subj})")
except Exception as e:                               # noqa: BLE001
    ok(False, f"the morning email lists them apart ({type(e).__name__}: {e})")
try:
    M.post_setting(json.dumps({"trial_final": True, "by": "Tester"}).encode(), env="mig"); _r = "accepted"
except M.ReadError as e:
    _r = str(e)
ok("Go-live has passed" in _r, "after go-live there is no trial to switch on")
M.TEST_UNTIL = _until

# before go-live: the trial
ok(not M.get_info("mig")["final"]["on"] and st_(look(f1)) == "no_po", "before go-live none of this is on, even with a final copy there")
try:
    M.post_setting(json.dumps({"trial_final": True, "by": "Tester"}).encode(), env="mig"); _r = "accepted"
except M.ReadError as e:
    _r = str(e)
ok("no trial copy" in _r, "the trial needs a trial copy first")
#  as at 15 Dec: delivery 922 came after; T-LATE was entered in Access on 16 Dec for delivery 921, T-EARLY on 10 Dec
#  T-NEW is for delivery 922 itself: goods that would be booked in on Sage X3, so the trial must not match it
T_ROWS = [["5070001", 1, "20261101", "TPK01", "S1", "BOX06", "EA", "GBP", 30, 20, 0, 20, 5.0]]
T_DVY = [[921, 8101, 1, "5070001", "BOX06", "20261130", 15, 15, 0, 75.0, "T-1", "TPK01"],
         [922, 8102, 2, "5070001", "BOX06", "20261218", 5, 5, 0, 25.0, "T-2", "TPK01"]]
T_PL = [["TPK01", "S1", "T-EARLY", "INV", "20261210", "GBP", 30.00, "5070001", "91001"],
        ["TPK01", "S1", "T-LATE", "INV", "20261216", "GBP", 60.00, "5070001", "91002"],
        ["TPK01", "S1", "T-NEW", "INV", "20261219", "GBP", 30.00, "5070001", "91003"]]
M.access_export(rows=T_ROWS, deliveries=T_DVY, pl=T_PL, say=_quiet)
tl = read(inv("T-LATE", po="5070001", lines=(("BOX06", 10, 5.00),), dn=("T-1",)))
tn = read(when(inv("T-NEW", po="5070001", lines=(("BOX06", 5, 5.00),), dn=("T-2",)), "2026-12-19"))
te = read(inv("T-EARLY", po="5070001", lines=(("BOX06", 5, 5.00),), dn=("T-1",)))
try:
    M.access_final(as_at="2026-12-15", say=_quiet, data=(T_ROWS, T_DVY, T_PL)); _r = "taken"
except M.ReadError as e:
    _r = str(e)
ok("trial copy only" in _r, "the final copy is always Access as it stands, never as at another day")
A_ = M.access_final(trial=True, as_at="2026-12-15", say=_quiet, data=(T_ROWS, T_DVY, T_PL))
ok(A_["awaiting"]["lines"] == 1 and A_["awaiting"]["value"] == {"GBP": 50.0} and A_["deliveries"] == 1 and A_["ledger"] == 1,
   f"a trial as at 15 Dec: the later delivery is left out, and the 10 invoiced on the 16th are back to awaiting ({A_['awaiting']})")
r_ = M.post_setting(json.dumps({"trial_final": True, "by": "Tester"}).encode(), env="mig")
ok(r_["final"]["on"] and r_["final"]["trial"] and not M.access_on("mig") and not M.get_info("uat")["final"]["on"],
   "the trial is on for SDI Mig only, and the older Access test is off")
d = look(tl)
ok(st_(d) == "access" and d["row"]["test"] and d["row"]["access_keyed"]["found"],
   f"in the trial, the invoice Finance entered later is matched to Access's delivery - and shown as keyed since ({reasons(d)})")
d = look(te)
ok(st_(d) == "check" and "Already entered in Access before go-live" in reasons(d), "  ... and the one entered before that day is stopped")
import pinv_selftest as PS  # noqa: E402
import contextlib  # noqa: E402
import io  # noqa: E402
_keep = (M._settings, M.access_on)
with contextlib.redirect_stdout(io.StringIO()):
    f_ = PS.from_screen("mig", trial=True)
    tk_ = PS.trial_key(M, "mig")
M._settings, M.access_on = _keep
s_ = PS.score(PS.read_csv(f_))
ok("_TRIAL" in f_.name and any(r["invoice"] == "T-LATE" for r in s_["agree"]) and any(r["invoice"] == "T-EARLY" for r in s_["before"]) and not s_["wrong"],
   f"the self-test scores the trial against what Finance keyed ({PS.summary_lines(s_)[2]})")
ok(st_(look(tn)) != "access" and (tk_["before"], tk_["before_ok"], tk_["after"], tk_["after_wrong"]) == (1, 1, 1, []),
   f"  ... with its own answer key: goods in before that day must match, later ones must not ({'; '.join(x.strip() for x in PS.trial_lines(tk_)[1:])})")
M.post_setting(json.dumps({"trial_final": False, "by": "Tester"}).encode(), env="mig")
ok(not M.get_info("mig")["final"]["on"] and st_(look(tl)) != "access", "the trial switched off: back to Sage X3 only")

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{'ALL PASS' if not FAILS else f'{len(FAILS)} FAILED'} - SDI Purchase Stock Invoice Match tests")
sys.exit(1 if FAILS else 0)
