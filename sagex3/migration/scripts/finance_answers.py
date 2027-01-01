"""Finance's answers on single customers and suppliers, kept in ONE place (23 Dec, SCRUM-413 / 416 / 417 / 418 / 395).

James, 23 Dec: "I thought we'd grabbed a lot of her responses already". We had, but some were only written in the runbook,
and Acuity's go-live files (16 Dec) are an export of SDI Mig without them. Now every answer is here, by account code, and:

  * the go-live accounts take them: accounts_two_year_cutoff.py and build_accounts_load_first.py call apply()
  * any customer / supplier file from anyone is checked against them, one row per account still wrong:

    python finance_answers.py check --bpc YA004BPC.txt --bps YA004BPS.txt [--bpsc YA004BPSC.txt] --out corrections.xlsx
           [--sheet Finance_Suppliers_VAT_SIRET.xlsx]  [--numbers Finance_account_numbers.csv]
           [--x3 <folder with customers.csv and suppliers.csv from  x3_api.py pull customers suppliers>]

With --x3 the check is on what Sage X3 holds NOW (Acuity change accounts by hand after the files are cut), and it says
what has changed since the files. Fields the read doesn't return (a customer's company number) stay as in the files.

Codes only here (the repository is public): numbers come from the file itself, Finance's sheet, or the private --numbers
file (kind,code,field,value: C or S; field vat or siret). Bank details are never listed, only whether a line is there.
"""
import argparse
import csv
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "rebuild"))
import apply_supplier_ids as asi  # noqa: E402
from fill_customer_vat import clean  # noqa: E402

ENC = "cp850"
# 0-based columns of the two load files
C = dict(category=0, code=1, currency=9, company_no=10, vat=12, tax=14, accounting=16, own_address=17, country=24)
S = dict(category=0, code=1, country=3, currency=4, company_no=5, vat=6, tax=7)
NAME = 2                                                   # the account name, in both files
LABEL = dict(category="Category", country="Country", currency="Currency", company_no="Company number", vat="EU VAT number",
             tax="Tax rule", accounting="Accounting code")
HOME = {"GB", "XI", "GG", "JE", "IM", ""}
EU = set("AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK".split())
TEST = "test number"
UPD = "the 11 Dec update list (Access has them as overseas)"

CUSTOMERS = {
    "ECO100": (dict(accounting="ID"), "Claire, 11 Dec"),
    "KAO100": (dict(accounting="ID"), "Claire, 11 Dec"),
    "TEC126": (dict(accounting="EU"), "Claire, 11 Dec"),
    "CRC100": (dict(category="ROW", accounting="EU", country="SE"), "Claire, 11 Dec"),
    "TEC116": (dict(category="ROW", country="DE"), "Claire, 11 Dec: use its German VAT number"),
    **{k: (dict(category="ROW"), UPD) for k in ("BOO104", "SAS101", "TEC108", "TEC112", "TEC120", "TEC121", "WIL102")},
}
# Claire, 28 Dec: the tax rule of every account billed through the French or Polish VAT registration. It replaces the
# overseas rule (ROWC) of 11 Dec on nine of them. Acuity set these by hand; a rule is put on a file only once its code in
# Sage X3 is confirmed (X3_RULE), and until then the file keeps what it has. BOO104: Polish or French, Claire to say.
FINANCE_TAX = {
    "French, zero-rated": "TEC100 TEC103 TEC104 TEC109 TEC111 TEC114 TEC115 TEC118 TEC119 TEC125",
    "French customer": "CHA101 SAS101 TEC101 TEC113",
    "Polish domestic": "TEC108 TEC112 WIL102",
    "Polish EU": "CRC100 TEC116 TEC120 TEC121",
}
# and the suppliers that charge Polish VAT (Claire, 28 Dec); EBA500 stays zero-rated. Acuity set these by hand too
FINANCE_TAX_S = {"Polish domestic": "ATE501 EBA501 NIN501 PIO500 XIA503"}
# Codes as Acuity set them on the customers in Sage X3 (their screen, 1 Jan)
X3_RULE = {"French, zero-rated": "FRZER", "French customer": "FRDOM", "Polish domestic": "PLOKR", "Polish EU": "PLOEU"}
for _rule, _codes in FINANCE_TAX.items():
    if X3_RULE[_rule]:
        for _k in _codes.split():
            _was = CUSTOMERS.get(_k, ({}, ""))
            CUSTOMERS[_k] = (dict(_was[0], tax=X3_RULE[_rule]), _was[1] or f"Claire, 28 Dec: {_rule}")
SUPPLIERS = {                                              # a UK branch: no French company number
    "BAL500": (dict(category="DOM", country="GB", currency="GBP", tax="DOM", company_no=""),
               "Claire, 6, 10 and 11 Dec: London branch, a UK supplier"),
}
WANTED = {("C", k): "Claire, 10 Dec: wanted in Sage X3" for k in ("MAR103", "MAR104", "DEL102", "EAR100", "HMR100")}
NUMBER = {("C", "COS100"): ("vat", "Claire, 17 Dec: its German VAT number (in her email)"),
          ("S", "BAL500"): ("vat", "Kate, 14 Dec: its UK VAT number (in Kate's message)")}
SHEET = {"AMG500", "AGE500", "SOG500", "ECO500", "GRO500", "ICE500", "PLS500"}     # on Finance's VAT / SIRET sheet, 10 Dec
UNUSED = {"GAL500", "VUS500", "BUR500",                    # Finance, 10 Dec: not used for over two years - left out of go-live
          "APR500", "AGI500", "AMO500", "ANT500", "ARP500", "DAV500", "DNU500", "FEE500"}       # Claire, 28 Dec: not needed
# Claire, 28 Dec: customers not needed. The four in UNUSED_ORDERS have old open sales orders: Claire to say what happens to them
UNUSED_C = {"BOO105", "BOW100", "DOY100", "ESP100", "FIS100", "FLA100", "JOH100", "KAS100", "MAK100", "MEL100", "MIC100",
            "MRS100", "PAS100", "SDI100"}
UNUSED_ORDERS = {"ACN100", "CHE100", "JMS100", "MEN101"}
BANK = {"LKW500": "Claire, 11 Dec: the IBAN is on the Access account", "BAL500": "Access holds its bank (10 Dec)"}
OPEN = {("S", "GRO500"): "SIRET: Claire has asked the supplier (11 Dec)", ("C", "COS101"): "accounting code: Kate to check (11 Dec)"}


def made_up(value):
    """One of the November trial's made-up numbers: SIREN 0000000nn, on its own or inside a VAT number."""
    return asi.is_mock(value)


def vat_ok(value):
    """False only when an EU VAT number fails its own country's check digit; True when it passes or can't be tested."""
    v = re.sub(r"[^A-Z0-9]", "", (value or "").upper())
    c, n = v[:2], v[2:]
    d = [int(x) for x in n if x.isdigit()]
    mix = lambda w: sum(a * b for a, b in zip(w, d))
    dbl = lambda x: 2 * x // 10 + 2 * x % 10
    try:
        if c == "DE":
            t = 10
            for x in d[:8]:
                t = 2 * ((x + t) % 10 or 10) % 11
            return len(d) == 9 and (11 - t) % 10 == d[8]
        if c == "FR" and n.isdigit():
            return len(n) == 11 and int(n[:2]) == (12 + 3 * (int(n[2:]) % 97)) % 97
        if c == "IT":
            return len(d) == 11 and (10 - (sum(d[0:10:2]) + sum(dbl(x) for x in d[1:10:2])) % 10) % 10 == d[10]
        if c == "PL":
            return len(d) == 10 and mix((6, 5, 7, 2, 3, 4, 5, 6, 7)) % 11 == d[9]
        if c == "DK":
            return len(d) == 8 and mix((2, 7, 6, 5, 4, 3, 2, 1)) % 11 == 0
        if c == "HU":
            return len(d) == 8 and (10 - mix((9, 7, 3, 1, 9, 7, 3)) % 10) % 10 == d[7]
        if c == "AT":
            t = sum(dbl(x) if i % 2 else x for i, x in enumerate(d[:7]))
            return len(d) == 8 and (10 - (t + 4) % 10) % 10 == d[7]
        if c == "RO":
            return mix((7, 5, 3, 2, 1, 7, 5, 3, 2)[-(len(d) - 1):]) * 10 % 11 % 10 == d[-1]
        if c == "NL":
            return len(n) == 12 and (mix(range(9, 1, -1)) % 11 == d[8]
                                     or int("".join(str(int(x, 36)) for x in v)) % 97 == 1)
        if c == "IE" and n[:7].isdigit():
            t = mix(range(8, 1, -1)) + (9 * (ord(n[8]) - 64) if n[8:] not in ("", "W") else 0)
            return n[7] == "WABCDEFGHIJKLMNOPQRSTUV"[t % 23]
    except (IndexError, ValueError):
        return False
    return True


def numbers_file(path):
    if not path or not Path(path).exists():
        return {}
    return {(r["kind"].strip().upper(), r["code"].strip().upper(), r["field"].strip().lower()): r["value"].strip()
            for r in csv.DictReader(open(path, encoding="utf-8-sig")) if r.get("value", "").strip()}


def _set(row, cols, field, value, done, kind, why):
    i = cols[field]
    if i < len(row) and row[i] != value:
        done.append([kind, row[cols["code"]], LABEL[field], row[i], value, why])
        row[i] = value


def apply(bpc=None, bps=None, given=None, numbers=None):
    """Finance's answers put on the rows, in place. given: finance_sheet(); numbers: numbers_file().
    -> [[customer / supplier, code, field, was, now, why]]"""
    done, numbers, given = [], numbers or {}, given or {}
    vat = {}                                              # {customer: (number, why)}: goes on every one of its rows
    for r in bpc or []:
        code = r[C["code"]].strip().upper()
        want, why = CUSTOMERS.get(code, ({}, ""))
        for f, v in want.items():
            if f == "country" and not first_address(r):
                continue                                  # a delivery address keeps its own country
            _set(r, C, f, v, done, "customer", why)
        cry, n = r[C["country"]].strip().upper(), numbers.get(("C", code, "vat"))
        if n:
            vat[code] = (re.sub(r"\s", "", n).upper(), NUMBER.get(("C", code), ("", "Finance"))[1])
        elif first_address(r) and cry not in HOME and not r[C["vat"]].strip() and r[C["company_no"]].strip():
            good, _ = clean(r[C["company_no"]], cry)
            if good and vat_ok(good):                     # one that fails its check digit is asked about, never moved
                vat[code] = (good, "its VAT number is in the company number field")
    for r in bpc or []:
        if r[C["code"]].strip().upper() in vat:
            _set(r, C, "vat", vat[r[C["code"]].strip().upper()][0], done, "customer", vat[r[C["code"]].strip().upper()][1])
    for r in bps or []:
        code = r[S["code"]].strip().upper()
        want, why = SUPPLIERS.get(code, ({}, ""))
        for f, v in want.items():
            _set(r, S, f, v, done, "supplier", why)
        cry = r[S["country"]].strip().upper()
        if code in given and code not in SUPPLIERS:
            vat, crn, _ = asi.check(given[code][0] or cry, given[code][1], given[code][2])
            for f, v in (("vat", vat), ("company_no", crn)):
                if v:
                    _set(r, S, f, v, done, "supplier", "Finance's VAT / SIRET sheet, 10 Dec")
        for f in ("vat", "company_no"):
            n = numbers.get(("S", code, "siret" if f == "company_no" else "vat"))
            if n:
                _set(r, S, f, re.sub(r"\s", "", n).upper(), done, "supplier", "Finance")
            elif made_up(r[S[f]]):
                _set(r, S, f, "", done, "supplier", "a made-up number from the November trial load: never on live")
    return done


def first_address(r):
    """The customer's main address row (the file repeats the customer on one row per address)."""
    return len(r) <= C["own_address"] or r[C["own_address"]].strip() == r[7].strip()


def check(bpc, bps, bpsc=None, given=None, numbers=None):
    """What a file still has wrong against Finance's answers -> [[account, name, kind, group, what, in the file, should be,
    source]]. Groups: Correct, Add, Number, Bank, Ask."""
    out, given = [], given or {}
    name = {}
    for r in bpc or []:
        name.setdefault(("C", r[1].strip()), r[NAME].strip())
    for r in bps or []:
        name.setdefault(("S", r[1].strip()), r[NAME].strip())
    b2, s2 = [list(r) for r in bpc or []], [list(r) for r in bps or []]
    seen = {}
    for kind, code, field, was, now, why in apply(b2, s2, given, numbers):
        k = ("C" if kind == "customer" else "S", code)
        seen.setdefault((k, field), (was, now, why))
    for ((kd, code), field), (was, now, why) in seen.items():
        if code in (UNUSED if kd == "S" else UNUSED_C):
            continue
        if kd == "S" and not now and code in SHEET:
            src = "on Finance's sheet of 10 Dec" if code != "GRO500" or field == LABEL["vat"] else "from the supplier"
            out.append([code, name[(kd, code)], "Supplier", "Number", field, TEST, f"the real one, {src}", "Claire, 10 Dec"])
        elif kd == "S" and code == "BAL500" and field == LABEL["vat"] and not now:
            continue                                      # listed once below: the number to put in
        else:
            out.append([code, name[(kd, code)], "Customer" if kd == "C" else "Supplier", "Correct", field,
                        TEST if made_up(was) else was or "(empty)", now or "(empty)", why])
    for (kd, code), why in WANTED.items():
        if bpc is not None and (kd, code) not in name:
            out.append([code, "", "Customer", "Add", "The whole account", "not in the file", "SDI will send its row", why])
    for (kd, code), (field, why) in NUMBER.items():
        rows, cols = (b2, C) if kd == "C" else (s2, S)
        r = next((x for x in rows if x[1].strip() == code), None)
        if r is not None and not r[cols[field]].strip():
            out.append([code, name[(kd, code)], "Customer" if kd == "C" else "Supplier", "Number", LABEL[field], "(empty)" if kd == "C" else TEST,
                        "the number Finance gave", why])
    if bpsc is not None:
        have = {x.strip() for r in bpsc for x in r}
        for code, why in BANK.items():
            if ("S", code) in name and code not in have:
                out.append([code, name[("S", code)], "Supplier", "Bank", "Bank line", "none", "keyed by Finance in Sage X3", why])
    for code in sorted(UNUSED):
        r = next((x for x in bps or [] if x[1].strip() == code), None)
        if r is not None:
            out.append([code, name[("S", code)], "Supplier", "Leave out", "The whole account",
                        "in the file" + (", with made-up numbers" if made_up(r[S["vat"]]) else ""), "not in the file",
                        "Claire, 10 and 28 Dec: not needed"])
    for code in sorted(UNUSED_C | UNUSED_ORDERS):
        if ("C", code) in name:
            out.append([code, name[("C", code)], "Customer", "Leave out" if code in UNUSED_C else "Ask", "The whole account", "in the file",
                        "not in the file" if code in UNUSED_C else "not needed, but it has old open sales orders", "Claire, 28 Dec: not needed"])
    asked = set()
    for r in b2:                                          # overseas, still domestic, and nobody has said
        code, cry = r[1].strip(), r[C["country"]].strip().upper()
        if first_address(r) and cry not in HOME and r[C["tax"]].strip() == "DOM" and code not in CUSTOMERS and code not in asked | UNUSED_C:
            asked.add(code)
            out.append([code, name[("C", code)], "Customer", "Ask", "Tax rule and category", f"DOM, country {cry}",
                        "ROWC / ROW, unless Finance says domestic", "not asked before"])
    told = {("C", k) for k in UNUSED_C} | {("S", k) for k in UNUSED}
    for kd, rows, cols in (("C", b2, C), ("S", s2, S)):   # a VAT number that can't be right, wherever it sits
        for r in rows:
            code, cry = r[1].strip(), r[cols["country"]].strip().upper()
            v = r[cols["vat"]].strip()
            if not v and kd == "C" and cry not in HOME and first_address(r):
                v = clean(r[cols["company_no"]], cry)[0] or ""
            if v and (kd, code) not in told and not made_up(v) and not vat_ok(v):
                told.add((kd, code))
                out.append([code, name[(kd, code)], "Customer" if kd == "C" else "Supplier", "Ask", LABEL["vat"], v,
                            "the right number: this one fails its check digit", "not asked before"])
            elif not v and kd == "C" and cry in EU and first_address(r) and (kd, code) not in told | set(NUMBER):
                told.add((kd, code))
                out.append([code, name[(kd, code)], "Customer", "Ask", LABEL["vat"], "(empty)",
                            "its VAT number (none in Access or Sage X3)", "not asked before"])
    return out


GROUPS = [("Correct", "Correct"), ("Add", "Add the account"), ("Number", "Put in the real number"), ("Bank", "Bank details"),
          ("Leave out", "Leave out of live"), ("Ask", "Finance to confirm")]


def book(rows, path, title, notes=()):
    from openpyxl import Workbook
    from workbook_style import style_workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Read me"
    n = {g: len({r[0] for r in rows if r[3] == g}) for g, _ in GROUPS}
    for r in ([title, None], ["What this is", "Every customer and supplier whose details differ from Finance's answers, one row per change."],
              ["Accounts", len({r[0] for r in rows})], *[[t, n[g]] for g, t in GROUPS if n[g]],
              ["Test number", "A made-up number SDI used for the November trial load. None may reach live."], *notes,
              ["Bank details", "Not in this list. Finance keys them in Sage X3; they are never emailed."]):
        ws.append(r)
    for tab, groups in (("Corrections", ("Correct", "Add", "Number", "Leave out", "Bank")), ("Finance to confirm", ("Ask",))):
        t = wb.create_sheet(tab)
        t.append(["Account", "Name", "Customer / supplier", "What to do", "Field", "In the file now", "Should be", "Source"])
        lab = dict(GROUPS)
        for r in sorted((r for r in rows if r[3] in groups), key=lambda r: (groups.index(r[3]), r[2], r[0])):
            t.append([*r[:3], lab[r[3]], *r[4:]])
    wb.save(path)
    style_workbook(path)


def read(path):
    return [l.split(";") for l in Path(path).read_bytes().decode(ENC).split("\r\n") if l]


# what a Sage X3 read calls each field (x3_api.py, data sets customers and suppliers)
X3_FIELDS = {"C": dict(category="customerCategory.code", country="country.code", currency="currency.code",
                       vat="europeanUnionVatNumber", tax="taxRule.code", accounting="accountingCode.localizedDescription"),
             "S": dict(country="country.code", currency="currency.code", company_no="siteIdentificationNumber",
                       vat="europeanUnionVatNumber", tax="taxRule.code")}


def from_x3(path, kind, rows=None):
    """The accounts as Sage X3 holds them now, in the load file's columns -> (rows, changes since the file). An account
    no longer in Sage X3 is dropped; one that isn't in the file is added."""
    from acccod import X3_NAME
    cols, width = (C, 25) if kind == "C" else (S, 8)
    mine, out, changed = {}, [], []
    for r in rows or []:
        mine.setdefault(r[1].strip().upper(), []).append(list(r))
    for x in csv.DictReader(open(path, encoding="utf-8-sig")):
        code = (x.get("_id") or "").strip().upper()
        if not code:
            continue
        name = (x.get("companyName1") or "").strip()
        if code not in mine:
            changed.append([code, name, "New account", "", "in Sage X3, not in the file"])
        for r in mine.pop(code, None) or [["", code, name] + [""] * (width - 3)]:
            for f, k in X3_FIELDS[kind].items():
                if x.get(k) is None or (f == "country" and kind == "C" and not first_address(r)):
                    continue                              # not in this read, or a delivery address's own country
                v = x[k].strip()
                if f == "accounting":
                    v = X3_NAME.get(v, v)
                if r[cols[f]].strip() != v:
                    row = [code, name, LABEL[f], r[cols[f]].strip(), v]
                    if len(r) > cols["code"] and r[0] and row not in changed:
                        changed.append(row)
                    r[cols[f]] = v
            out.append(r)
    changed += [[c, r[0][NAME].strip(), "Gone", "in the file", "not in Sage X3 now"] for c, r in mine.items()]
    return out, changed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["check"])
    for k in ("bpc", "bps", "bpsc", "sheet", "numbers", "x3"):
        ap.add_argument(f"--{k}")
    ap.add_argument("--title", default="Customer and supplier corrections for Sage X3")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    bpc, bps, changed = a.bpc and read(a.bpc), a.bps and read(a.bps), []
    if a.x3:
        bpc, c1 = from_x3(Path(a.x3) / "customers.csv", "C", bpc)
        bps, c2 = from_x3(Path(a.x3) / "suppliers.csv", "S", bps)
        changed = [["Customer", *r] for r in c1] + [["Supplier", *r] for r in c2]
        print(f"Changed in Sage X3 since the files: {len({(r[0], r[1]) for r in changed})} accounts")
        for r in changed[:60]:
            print("   " + " | ".join(TEST if made_up(v) else v or "(empty)" for v in r))
    rows = check(bpc, bps, a.bpsc and read(a.bpsc),
                 asi.finance_sheet(a.sheet) if a.sheet else None, numbers_file(a.numbers))
    cur = {r[1].strip(): (r[C["currency"]].strip(), r[C["accounting"]].strip()) for r in bpc or []}
    eur, std = sum(c == "EUR" for c, _ in cur.values()), sum(c == "EUR" and x == "STD" for c, x in cur.values())
    notes = [["Accounting codes", f"{std} of the {eur} euro customers in the file are STD. Finance's customer list of 10 December has the "
              "right code for every account."]] if std else []
    book(rows, a.out, a.title, notes)
    for g, t in GROUPS:
        codes = sorted({r[0] for r in rows if r[3] == g})
        if codes:
            print(f"{t}: {len(codes)} - {', '.join(codes)}")
    for (kd, code), why in OPEN.items():
        print(f"Still open with Finance: {code} - {why}")
    print(f"-> {a.out}")


if __name__ == "__main__":
    main()
