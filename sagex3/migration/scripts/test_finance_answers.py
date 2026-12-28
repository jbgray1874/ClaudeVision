"""Tests for finance_answers.py (23 Dec): made-up rows and numbers only. Run: python test_finance_answers.py"""
import csv
import datetime as dt
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import accounts_two_year_cutoff as cut  # noqa: E402
import apply_supplier_ids as asi  # noqa: E402
import finance_answers as fa  # noqa: E402

fails = []


def ok(c, what):
    print(("PASS  " if c else "FAIL  ") + what)
    if not c:
        fails.append(what)


def cust(code, cat="DOM", tax="DOM", acc="STD", cry="GB", regno="", vat="", addr="001", cur="GBP"):
    r = [""] * 34
    r[0], r[1], r[2], r[5], r[7], r[9], r[10], r[12], r[14], r[16], r[17], r[24] = \
        cat, code, "NAME " + code, "001", "001", cur, regno, vat, tax, acc, addr, cry
    return r


def supp(code, cry="FR", siret="", vat="", tax="ROWS", cat="ROWS", cur="EUR"):
    r = [""] * 26
    r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7] = cat, code, "NAME " + code, cry, cur, siret, vat, tax
    return r


fake_vat, fake_siret = asi.mock_ids(2, "FR")
siren = next(f"4000000{n:02d}" for n in range(100) if asi.luhn(f"4000000{n:02d}"))
siret = next(siren + f"0002{d}" for d in range(10) if asi.luhn(siren + f"0002{d}"))
GIVEN = {"AMG500": ("FR", asi.fr_vat(siren), siret), "GRO500": ("FR", asi.fr_vat(siren), "123")}


def rows():
    return ([cust("ECO100"), cust("TEC126", "ROW", "ROWC", cry="DE", cur="EUR", vat="DE811111113"), cust("TEC116", cry="PL", regno="262222222", cur="EUR"),
             cust("TEC116", cry="CH", regno="262222222", addr="002", cur="EUR"), cust("TEC106", "ROW", "ROWC", cry="DE", regno="811111113"),
             cust("BEA101", cry="AU"), cust("COS100", cry="DE"), cust("OTH100"), cust("OTH100", cry="IE", addr="002")],
            [supp("AMG500", siret=fake_siret, vat=fake_vat), supp("GRO500", siret=fake_siret, vat=fake_vat),
             supp("BAL500", siret=fake_siret, vat=fake_vat, tax="DOM", cur="GBP"), supp("VUS500", siret=fake_siret, vat=fake_vat),
             supp("LKW500", "AT"), supp("OTH500", "GB", vat="GB1", tax="DOM", cat="DOM", cur="GBP")])


ok(asi.is_mock(fake_vat) and asi.is_mock(fake_siret), "a made-up number is recognised, also inside a French VAT number")
ok(not asi.is_mock(asi.fr_vat(siren)) and not asi.is_mock(siret), "a real one isn't taken for made up")
c, s = rows()
fa.apply(c, s, GIVEN)
by = {r[1]: r for r in reversed(c)}
ok(by["ECO100"][16] == "ID" and by["TEC126"][16] == "EU", "accounting codes ID and EU")
ok(by["TEC116"][24] == "DE" and by["TEC116"][0] == "ROW" and by["TEC116"][12] == "DE262222222", "TEC116: Germany, overseas, German VAT number")
ok(by["TEC116"][14] == "DOM", "28 Dec: its Polish tax rule isn't guessed, and it's no longer set to the overseas rule")
ok(c[3][24] == "CH" and c[3][12] == "DE262222222", "  ... its delivery address keeps its country; the number is on every row")
ok(by["TEC106"][12] == "DE811111113", "a VAT number in the company number field goes to its own field")
ok(by["BEA101"][14] == "DOM" and by["OTH100"] == rows()[0][7], "an account Finance hasn't answered on isn't changed")
sb = {r[1]: r for r in s}
ok(sb["AMG500"][5] == siret and sb["AMG500"][6] == asi.fr_vat(siren), "a made-up supplier number is replaced from Finance's sheet")
ok(sb["GRO500"][6] == asi.fr_vat(siren) and sb["GRO500"][5] == "", "a company number that fails its check isn't used, and the made-up one goes")
ok(sb["BAL500"][3] == "GB" and sb["BAL500"][0] == "DOM" and sb["BAL500"][5] == "" and sb["BAL500"][6] == "", "BAL500: a UK supplier")
ok(not any(asi.is_mock(r[5]) or asi.is_mock(r[6]) for r in s), "no made-up number is left on any supplier")
fr = [cust("TEC103", "ROW", "ROWC", cry="DE"), cust("SAS101", cry="FR"), cust("SDI100"), cust("MEN101")]
fa.apply(fr, [])
ok(fr[0][14] == "FRZER" and fr[1][14] == "DOM", "28 Dec: the French zero-rated rule is put on; the French customer one waits for its code")
lo = {(r[0], r[3]) for r in fa.check(fr, [])}
ok(("SDI100", "Leave out") in lo and ("MEN101", "Ask") in lo, "28 Dec: customers not needed are listed; one with open orders is asked about")
codes = [k for v in fa.FINANCE_TAX.values() for k in v.split()]
ok(len(codes) == len(set(codes)) == 21 and "BOO104" not in codes, "28 Dec: 21 accounts on a French or Polish rule, each once")
again = fa.apply(c, s, GIVEN)
ok(again == [], "running it twice changes nothing more")

c, s = rows()
out = fa.check(c, s, [["OTH500", "X"]])
got = lambda g: {r[0] for r in out if r[3] == g}
ok(c == rows()[0] and s == rows()[1], "checking a file never changes it")
ok({"ECO100", "TEC126", "TEC116", "TEC106", "BAL500"} == got("Correct"), "the list: to correct")
ok(got("Add") == {"MAR103", "MAR104", "DEL102", "EAR100", "HMR100"}, "the list: accounts to add")
ok(got("Number") == {"AMG500", "GRO500", "BAL500", "COS100"}, "the list: real numbers to put in")
ok(got("Bank") == {"BAL500", "LKW500"} and got("Leave out") == {"VUS500"}, "the list: bank lines and accounts to leave out")
ok(got("Ask") == {"BEA101", "COS100"}, "only overseas accounts nobody has answered on are asked about")
ok(not any(fake_vat in str(r) or fake_siret in str(r) for r in out), "made-up numbers are never printed as if real")

# a VAT number that can't be right is asked about, never moved into place (23 Dec)
bad = "811111114"
c, s = rows()
for r in c:
    if r[1] == "TEC106":
        r[10] = bad
fa.apply(c, s)
ok(all(r[12] == "" for r in c if r[1] == "TEC106"), "a number that fails its check digit isn't put in")
ok("TEC106" in {r[0] for r in fa.check(c, s) if r[3] == "Ask" and r[4] == "EU VAT number"}, "  ... it's on the list for Finance")
for r in c:
    if r[1] == "TEC106":
        r[10] = ""
ok("TEC106" in {r[0] for r in fa.check(c, s) if r[3] == "Ask" and r[5] == "(empty)"}, "an EU customer with no number anywhere is asked about")
ok(fa.vat_ok("") and fa.vat_ok("ESB12345678") and not fa.vat_ok("DE" + bad), "numbers it can't test are left alone")

# what Sage X3 holds now (Acuity change accounts by hand after the files are cut)
import acccod  # noqa: E402
X = Path(tempfile.mkdtemp())
c, s = rows()
back = {v: k for k, v in acccod.X3_NAME.items()}


def x3_csv(path, rs, cols, fields, edit):
    seen = {}
    for r in rs:
        if r[1] not in seen and fa.first_address(r) or cols is fa.S:
            seen[r[1]] = {"_id": r[1], "companyName1": r[2], **{k: r[cols[f]] for f, k in fields.items()}}
            if cols is fa.C:
                seen[r[1]][fields["accounting"]] = back.get(r[cols["accounting"]], r[cols["accounting"]])
    edit(seen)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, list(next(iter(seen.values()))))
        w.writeheader()
        w.writerows(seen.values())


x3_csv(X / "customers.csv", c, fa.C, fa.X3_FIELDS["C"], lambda d: None)
same, changed = fa.from_x3(X / "customers.csv", "C", c)
ok(changed == [] and sorted(same) == sorted(c), "Sage X3 as in the file: nothing changed, every address row kept")
x3_csv(X / "customers.csv", c, fa.C, fa.X3_FIELDS["C"], lambda d: (d["ECO100"].update({"accountingCode.localizedDescription": back["ID"]}), d.pop("OTH100")))
now, changed = fa.from_x3(X / "customers.csv", "C", c)
ok({(r[0], r[2]) for r in changed} == {("ECO100", "Accounting code"), ("OTH100", "Gone")}, "a change made by hand, and an account taken out, are listed")
ok("ECO100" not in {r[0] for r in fa.check(now, None) if r[3] == "Correct"}, "  ... and what Acuity have already put right comes off the list")
x3_csv(X / "suppliers.csv", s, fa.S, fa.X3_FIELDS["S"], lambda d: None)
now, changed = fa.from_x3(X / "suppliers.csv", "S", s)
ok(changed == [] and now == s, "suppliers the same way")
fa.main(["check", "--x3", str(X), "--out", str(X / "o.xlsx")])
ok((X / "o.xlsx").exists(), "it runs on a Sage X3 read alone, without the files")

# the go-live accounts: the two-year cut-off with Finance's answers
T = Path(tempfile.mkdtemp())
(T / "run/ref").mkdir(parents=True)
(T / "run/ref/Finance_account_numbers.csv").write_text("kind,code,field,value\nC,COS100,vat,DE 811 111 113\nS,BAL500,vat,GB999999973\n")
c, s = rows()
cut.write_load(T / "YA004BPC.txt", c)
cut.write_load(T / "YA004BPS.txt", s)
d = dt.date(2026, 12, 23)
cut.activity = lambda run: (d, {("S", "VUS500"): dict(open=0, last=dt.date(2020, 1, 1), access=["X"])})
sys.argv = ["x", str(T / "run"), "--bpc", str(T / "YA004BPC.txt"), "--bps", str(T / "YA004BPS.txt"), "--out", str(T / "out")]
cut.main()
c2, s2 = cut.read_load(T / "out/YA004BPC.txt"), cut.read_load(T / "out/YA004BPS.txt")
ok(next(r for r in c2 if r[1] == "COS100")[12] == "DE811111113", "a number from the private file is used, spaces taken out")
b = next(r for r in s2 if r[1] == "BAL500")
ok(b[6] == "GB999999973" and b[3] == "GB", "  ... for a supplier too")
ok("VUS500" not in {r[1] for r in s2}, "a supplier not used for two years is left out")
ok(not any(asi.is_mock(r[5]) or asi.is_mock(r[6]) for r in s2), "no made-up number reaches a go-live file")
print("\n" + ("ALL PASS" if not fails else f"{len(fails)} FAILED"))
sys.exit(1 if fails else 0)
