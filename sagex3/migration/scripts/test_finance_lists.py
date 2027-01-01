"""finance_lists.py on made-up accounts: what's filled, what's left alone, and the email checks."""
import sys
import tempfile
from pathlib import Path

from openpyxl import Workbook, load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent))
import finance_lists as L  # noqa: E402

bad = 0


def ok(what, got, want=True):
    global bad
    good = got == want
    bad += not good
    print("PASS" if good else "FAIL", what, "" if good else f"got {got!r}, want {want!r}")


tmp = Path(tempfile.mkdtemp())
CH = ["Sage Acc code", "Account Code", "Sage short acc code", "Account Name", "VAT code Access", "VAT Code Sage", "French VAT", "PL DOM / PL EU",
      "Statement email address", "Invoice email address", "Access notes", "Access payment terms", "Sage payment terms"]
SH = ["Sage acc code", "Account Code", "Sage Short acc ", "Account Name", "Access payment terms", "Sage payment terms", "Access VAT code",
      "Sage VAT code", "Access notes", "Sage remittance address", "Bank sort code", "Bank account number"]


def book(name, head, rows):
    wb = Workbook()
    ws = wb.active
    ws.title = "List Data"
    for r in [head] + rows:
        ws.append(r)
    wb.save(tmp / name)
    return str(tmp / name)


def line(n, **at):
    r = [""] * n
    for k, v in at.items():
        r[int(k[1:])] = v
    return ";".join(r)


def cust(code, mail, web="", main="2", tax="DOM"):
    return line(34, _1=code, _4="SHORT", _14=tax, _15="TFR_30_EOM", _27=web, _28=mail, _32=main)


new_c = book("c.xlsx", CH, [["", "AAA01", "", "One", "", "", "", "", "", "", "typed", "", ""], ["", "BBB01", "", "Two"], ["", "CCC01", "", "Three"],
                            ["", "DDD01", "", "Four"], ["", "EEE01", "", "Five"]])
new_s = book("s.xlsx", SH, [["", "SSS01", "", "Sup"], ["", "TTT01", "", "Not moved"]])
last_c = book("lc.xlsx", ["New Sage Acc code", "Account Code", "Short Acc", "Account Name", "VAT code Access", "French VAT", "PL DOM / PL EU", "Notes",
                          "statement email address"], [["x", "AAA01", "Poland to X", "One", "SV", "", "DOM", "an old note", "a@x.com"]])
last_s = book("ls.xlsx", ["New Sage code", "Account Code", "Short account", "Account Name", "VAT code Access", "Notes", "Remittance email address",
                          "Bank sort code", "Bank Account number"], [["", "SSS01", "", "Sup", "SV", "", "r@s.com", "01-02-03", "00012345"]])
(tmp / "bpc.txt").write_bytes("\r\n".join([cust("TEC108", "a@x.com", "invoices@x.com"), cust("TEC108", "wrong@x.com", main="1"),
                                           cust("BBB100", "b" * 59 + "@y.co"), cust("CCC100", "c@z.comorders")]).encode() + b"\r\n")
(tmp / "nbpc.txt").write_bytes((cust("DDD100", "") + "\r\n").encode())
(tmp / "bps.txt").write_bytes((line(26, _1="SSS500", _7="DOM", _8="BAC_IMM", _22="r@s.com", _21="min order 250") + "\r\n").encode())
acc = [["CHECK", "as at", "2027-01-01 06:39:00"], [], *[["XREFC", s, a] for s, a in (("TEC108", "AAA01"), ("BBB100", "BBB01"), ("CCC100", "CCC01"),
       ("DDD100", "DDD01"), ("EEE100", "EEE01"))], [], ["XREFS", "SSS500", "SSS01"], ["XREFS", "ZZZ500", "ZZZ01"], [],
       ["BPC", "", "AAA01"] + [""] * 17 + ["new@x.com"], [], ["BPS", "", "SSS01"] + [""] * 16 + ["r@s.com"], []]
(tmp / "acc.txt").write_text("\r\n".join("\t".join(r) for r in acc) + "\r\n", encoding="utf-8")
args = ["--accounts", str(tmp / "acc.txt"), "--bpc", str(tmp / "bpc.txt"), "--bps", str(tmp / "bps.txt"), "--new-bpc", str(tmp / "nbpc.txt"),
        "--customers", new_c, "--suppliers", new_s, "--last-customers", last_c, "--last-suppliers", last_s]


def rows(name, tab="List Data"):
    ws = load_workbook(name)[tab]
    head = [c.value for c in ws[1]]
    return {r[1]: dict(zip(head, r)) for r in ws.iter_rows(min_row=2, values_only=True)}


L.main(args + ["--out", str(tmp / "o1")])
c, s = rows(tmp / "o1" / "SDI_customer_list.xlsx"), rows(tmp / "o1" / "SDI_supplier_list.xlsx")
a = c["AAA01"]
ok("code, her short title and her Polish answer", (a["Sage Acc code"], a["Sage short acc code"], a["PL DOM / PL EU"]), ("TEC108", "Poland to X", "DOM"))
ok("the rule Claire asked for, not the one loaded", a["VAT Code Sage"], "Polish domestic")
ok("emails from the main address, invoice email from the website field", (a["Statement email address"], a["Invoice email address"]),
   ("a@x.com", "invoices@x.com"))
ok("what she typed stays", a["Access notes"], "typed")
ok("Access terms stay blank without the extract", a["Access payment terms"], None)
st = {k: v["Status in Sage X3"] for k, v in c.items()}
ok("statuses", (st["AAA01"], st["DDD01"][:4], st["EEE01"][:15]), ("In Sage X3", "New:", "Has a Sage code"))
e = rows(tmp / "o1" / "SDI_customer_list.xlsx", "Emails")
ok("differs, cut short, not valid, none", [e[k]["To check"] for k in ("AAA01", "BBB01", "CCC01", "DDD01")],
   ["Sage X3 and Access differ", "Cut short when loaded", "Not a valid address", "No email in Sage X3"])
ok("cut short is named", L.faults("b" * 64), ["Cut short when loaded"])
ok("and one Access has in full", L.faults("a@b.co", 80, ["a@b.com"]), ["Cut short when loaded"])
ok("good addresses pass", [L.faults(x) for x in ("a@b.co.uk / c@d.com", "x.y@z.commerce.fr", "", "min order 250")], [[], [], [], []])
ok("half an address fails", [bool(L.faults(x)) for x in ("a@gmail", "info@crave couk", "a@b.comorders")], [True, True, True])
ok("supplier: bank details as text, from her last list", (s["SSS01"]["Bank sort code"], s["SSS01"]["Bank account number"]), ("01-02-03", "00012345"))
ok("a supplier not moved has no code", (s["TTT01"]["Sage acc code"], s["TTT01"]["Status in Sage X3"][:15]), (None, "Not in Sage X3:"))
ok("one with a code but not on her list is named", any("ZZZ01" in str(v) for r in load_workbook(tmp / "o1" / "SDI_supplier_list.xlsx")["Read me"]
   .iter_rows(values_only=True) for v in r))

ex = [["CHECK", "as at", "2027-01-01 12:00:00"], [], *[["ACCX"] + r for r in (
    ["C", "AAA01", "SL_ACCOUNTS", "CU_TAX_CODE", "FZ"], ["C", "AAA01", "SL_ACCOUNTS", "CU_WEBX", "inv2@x.com"], ["C", "BBB01", "SL_ACCOUNTS", "CU_NOTES", "hello"],
    ["C", "AAA01", "SL_ACCOUNTS", "CU_TERMS_LINK", "757"], ["C", "AAA01", "SL_ACCOUNTS", "CU_WEB_PASSWORD", "04"],
    ["C", "DDD01", "SL_ADDRESSES", "AD_NOTE", "bills@d.com - for invoices"], ["S", "SSS01", "PL_ACCOUNTS", "SU_BANK_SORT", "04-05-06"],
    ["S", "SSS01", "PL_ACCOUNTS", "SU_DUE_DAYS", "60"], ["S", "SSS01", "PL_ACCOUNTS", "SU_DUEDATE_TYPE", "3"], ["S", "SSS01", "PL_ACCOUNTS", "SU_SETT_DAYS1", "0"],
    ["S", "SSS01", "PL_ACCOUNTS", "SU_NOTES", "Shop: Username: me@x.com Password: Secret123"],
    ["S", "TTT01", "PL_ACCOUNTS", "SU_BANK_AC_NO", "00999999"])], []]
(tmp / "ex.txt").write_text("\r\n".join("\t".join(r) for r in ex) + "\r\n", encoding="utf-8")
L.main(args + ["--extras", str(tmp / "ex.txt"), "--out", str(tmp / "o2")])
c, s = rows(tmp / "o2" / "SDI_customer_list.xlsx"), rows(tmp / "o2" / "SDI_supplier_list.xlsx")
ok("with the extract: VAT code, web address, notes; a link isn't shown as terms", (c["AAA01"]["VAT code Access"], c["AAA01"]["Invoice email address"],
   c["AAA01"]["Access payment terms"], c["BBB01"]["Access notes"]), ("FZ", "inv2@x.com", None, "hello"))
ok("supplier's terms in words", s["SSS01"]["Access payment terms"], "60 days end of month")
ok("terms: immediate, from invoice, a type we don't know", [L.supplier_terms(*x) for x in (("0", "0"), ("30", "0"), ("30", "2"), ("", ""))],
   ["Immediate", "30 days from invoice date", "30 days (date type 2 in Access)", ""])
n = s["SSS01"]["Access notes"]
ok("no password in the notes", ("Secret123" in n, "me@x.com" in n, "Password: [removed]" in n), (False, False, True))
ok("other ways of writing one", [L.no_secrets(x) for x in ("Accounts email password is Abc123", "logon jbloggs P4ss!  Accounts", "password changed 3/2")],
   ["Accounts email password is [removed]", "logon [removed]  Accounts", "password [removed]"])
e = rows(tmp / "o2" / "SDI_customer_list.xlsx", "Emails")["DDD01"]
ok("notes: the address's own note is kept, a repeat isn't, a supplier's old note isn't", [L.all_notes(*x) for x in (
    (["new A"], "new A | addr", True), (["new  a"], "New a", True), (["now"], "before", False), ([], "only before", True))],
   ["new A | addr", "new  a", "now", "only before"])
ok("an invoice address named in a note is listed", (e["What Access says about invoice emails"], "names an invoice address" in e["To check"]),
   ("bills@d.com - for invoices", True))
ok("and newer bank details", (s["SSS01"]["Bank sort code"], s["TTT01"]["Bank account number"]), ("04-05-06", "00999999"))
ok("a web address not in Sage X3 is flagged", "Web address not in Sage X3" in rows(tmp / "o2" / "SDI_customer_list.xlsx", "Emails")["AAA01"]["To check"])
for name, n14, want in (("same", "04050600012345", 0), ("old", "01020300012345", 1)):
    (tmp / "ex2.txt").write_text((tmp / "ex.txt").read_text(encoding="utf-8").replace("Secret123", "x") + "ACCX\tS\tSSS01\tPL_ACCOUNTS\tSU_BANK_AC_NO\t12345\r\n", encoding="utf-8")
    (tmp / "bpsc.txt").write_text(f"SSS500;001;GB;XXXX{n14};;;;GBP;2\r\n", encoding="cp850")
    L.main(args + ["--extras", str(tmp / "ex2.txt"), "--bpsc", str(tmp / "bpsc.txt"), "--out", str(tmp / "o4")])
    b = rows(tmp / "o4" / "SDI_supplier_list.xlsx", "Bank details to check")
    ok(f"bank details {name}: {want} to check", (len(b), [v["To check"][:9] for v in b.values()]), (want, ["Different"] * want))
(tmp / "half.txt").write_text("ACCX\tC\tAAA01\tT\tCU_NOTES\tx\r\n", encoding="utf-8")
try:
    L.main(args + ["--extras", str(tmp / "half.txt"), "--out", str(tmp / "o3")])
    ok("half an extract stops it", False)
except SystemExit as x:
    ok("half an extract stops it", "STOP" in str(x))
print("ALL PASS" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
