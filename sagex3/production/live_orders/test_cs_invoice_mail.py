"""Tests for the invoice emails (cs_invoice_mail.py) - no Sage X3 or Microsoft 365: stand-in data, sending recorded.

    python test_cs_invoice_mail.py
"""
import base64
import datetime as dt
import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="inv_test_"))
os.environ["X3_EXPORT_DIR"] = str(TMP / "exports")
os.environ["INV_MAIL_HOME"] = str(TMP / "home")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "integration" / "x3_api"))
DAY = TMP / "exports" / dt.date.today().isoformat()
DAY.mkdir(parents=True)
(DAY / "environment.json").write_text(json.dumps({"env": "mig"}), encoding="utf-8")
(DAY / "customers.json").write_text(json.dumps([{"_id": "AAA100", "companyName1": "CUSTOMER A"},
                                                {"_id": "BBB100", "companyName1": "CUSTOMER B"}]), encoding="utf-8")
(DAY / "sales_invoices.json").write_text(json.dumps([
    {"id": "SIN-S01A000101", "invoiceDate": "2026-12-14", "billToCustomer._id": "AAA100", "currency.code": "GBP",
     "totalAmountExcludingTax": 120.5, "customerSourceDocument": "PO-1", "debitOrCredit": "1"},
    {"id": "SIN-S01A000102", "invoiceDate": "2026-12-14", "billToCustomer._id": "AAA100", "currency.code": "GBP",
     "totalAmountExcludingTax": 80, "customerSourceDocument": "PO-2", "debitOrCredit": "1"},
    {"id": "SIN-S01A0001020", "invoiceDate": "2026-12-14", "billToCustomer._id": "BBB100", "currency.code": "EUR",
     "totalAmountExcludingTax": 10, "customerSourceDocument": "", "debitOrCredit": "1"}]), encoding="utf-8")
FAILS = []


def ok(cond, what):
    print(("PASS  " if cond else "FAIL  ") + what)
    if not cond:
        FAILS.append(what)


def load(live=False):
    for k in ("INV_MAIL_LIVE", "INV_MAIL_REPLY_TO"):
        os.environ.pop(k, None)
    if live:
        os.environ.update(INV_MAIL_LIVE="1", INV_MAIL_REPLY_TO="reply.test@wearesdi.com")
    import cs_invoice_mail
    return importlib.reload(cs_invoice_mail)


M = load()
SENT = []
PDF = b"%PDF-1.4 test"
up = lambda names: M.post_upload(env="mig", body=json.dumps({"files": [{"name": n, "file": base64.b64encode(PDF).decode()}  # noqa: E731
                                                                      for n in names]}).encode())
r = up(["SIN-S01A000101.pdf", "Invoice SIN-S01A000102 copy.pdf", "SIN-S01A0001020.pdf", "scan001.pdf"])
bad = M.post_upload(env="mig", body=json.dumps({"files": [{"name": "x.pdf", "file": base64.b64encode(b"nope").decode()}]}).encode())
ok(len(r["saved"]) == 4 and bad["refused"] == ["x.pdf: not a PDF"], "upload: PDFs saved, a non-PDF refused")
L = M.get_list(env="mig")
gs = {g["customer"]: g for g in L["groups"]}
ok(sorted(gs) == ["AAA100", "BBB100"] and len(gs["AAA100"]["invoices"]) == 2, "grouped by customer: AAA100 has 2 invoices")
ok([x["invoice"] for x in gs["BBB100"]["invoices"]] == ["SIN-S01A0001020"], "the longest invoice number wins (…1020, not …102)")
ok([u["file"] for u in L["unknown"]] == ["scan001.pdf"], "a PDF with no invoice number is listed to rename")
ok(not gs["AAA100"]["ready"] and gs["AAA100"]["why"] == "no invoice email address yet", "no address: not ready")
ok("TEST" in L["mode"] and not L["live"], "test mode unless the server says live")
for body, want in (({"customer": "AAA100", "to": "accounts@a.com", "by": ""}, "Say who you are"),
                   ({"customer": "AAA100", "to": "not-an-email", "by": "Selina"}, "Not an email address")):
    try:
        M.post_address(env="mig", body=json.dumps(body).encode())
        ok(False, f"address refused: {want}")
    except M.MailError as e:
        ok(want in str(e), f"address refused: {want}")
M.post_address(env="mig", body=json.dumps({"customer": "aaa100", "to": "accounts@a.com, ap@a.com", "by": "Selina"}).encode())
ok(M.get_list(env="mig")["groups"][0]["to"] == "accounts@a.com; ap@a.com", "two addresses saved for AAA100")

M._graph_send = lambda to, subject, body, files: SENT.append((to, subject, body, [n for n, _ in files]))
for body, want in (({"customers": ["AAA100"], "by": "Selina", "confirm": "1", "test_to": "someone@gmail.com"}, "Test mode: give your own @wearesdi.com"),
                   ({"customers": ["AAA100"], "by": "Selina", "confirm": "2", "test_to": "test.user@wearesdi.com"}, "Type 1"),
                   ({"customers": ["AAA100"], "by": "", "confirm": "1", "test_to": "test.user@wearesdi.com"}, "Say who you are")):
    try:
        M.post_send(env="mig", body=json.dumps(body).encode())
        ok(False, f"send refused: {want}")
    except M.MailError as e:
        ok(want in str(e), f"send refused: {want}")
r = M.post_send(env="mig", body=json.dumps({"customers": ["AAA100", "BBB100"], "by": "Selina", "confirm": "2",
                                             "test_to": "test.user@wearesdi.com"}).encode())
ok(r["results"][0]["ok"] and r["results"][0]["test"] and not r["results"][1]["ok"]
   and r["results"][1]["why"] == "no invoice email address yet", "test send: AAA100 sent, BBB100 refused (no address)")
to, subj, body, files = SENT[0]
ok(to == ["test.user@wearesdi.com"] and subj.startswith("TEST - Invoices from") and "would have gone to accounts@a.com; ap@a.com" in body,
   "test: to the person, marked TEST, says where it would have gone")
ok(sorted(files) == ["Invoice SIN-S01A000102 copy.pdf", "SIN-S01A000101.pdf"] and "PO-1" in body and "GBP 120.50" in body,
   "one email, both PDFs attached, the invoices listed with reference and amount")
ok(len(list((TMP / "home" / "mig" / "inbox").glob("*.pdf"))) == 4, "a test send leaves the PDFs waiting")
ok(M.get_history(env="mig")["rows"][0]["test"] is True, "the test send is in the history")

M = load(live=True)
M._graph_send = lambda to, subject, body, files: SENT.append((to, subject, body, [n for n, _ in files]))
L = M.get_list(env="mig")
ok(L["live"] and "LIVE" in L["mode"], "live once the server sets INV_MAIL_LIVE and INV_MAIL_REPLY_TO")
r = M.post_send(env="mig", body=json.dumps({"customers": ["AAA100"], "by": "Selina", "confirm": "1"}).encode())
to, subj, body, files = SENT[-1]
ok(r["results"][0]["ok"] and to == ["accounts@a.com", "ap@a.com"] and not subj.startswith("TEST") and "TEST" not in body,
   "live: to the customer's addresses, no TEST mark")
ok(not (TMP / "home" / "mig" / "inbox" / "SIN-S01A000101.pdf").exists()
   and (TMP / "home" / "mig" / "sent" / dt.date.today().isoformat() / "SIN-S01A000101.pdf").exists(),
   "sent PDFs move to sent/<date>")
up(["SIN-S01A000101.pdf"])
again = M.get_list(env="mig")["groups"][0]["invoices"][0]
ok(again["sent_before"].endswith("accounts@a.com; ap@a.com"), "the same invoice dropped again says when it was sent before")
M.post_remove(env="mig", body=json.dumps({"name": "SIN-S01A000101.pdf"}).encode())
ok(not (TMP / "home" / "mig" / "inbox" / "SIN-S01A000101.pdf").exists() and list((TMP / "home" / "mig" / "removed").glob("*SIN-S01A000101.pdf")),
   "remove takes it off the list but keeps the file")
html_ = M.email_html("CUSTOMER A", [dict(invoice="SIN-1", date="2026-12-14", ref="PO-9", currency="GBP", amount=5.0, credit=True)])
ok("Dear CUSTOMER A" in html_ and "(credit note)" in html_ and "14/12/2026" in html_, "the email: greeting, credit note marked, UK date")
print("\nALL PASS" if not FAILS else f"\n{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
