#!/usr/bin/env python3
"""Made-up data only. python3 test_renumber_branch_addresses.py"""
import sys
import tempfile
from pathlib import Path

import renumber_branch_addresses as R

NCOL = 70
NAMES = {0: "AD_ACC_CODE", 1: "AD_CODE", 2: "AD_CONTACT", 3: "AD_ADDRESS", 4: "AD_POSTCODE", 66: "AD_INV_ADDRESS",
         67: "AD_COUNTRY_CODE"}
bad = 0


def ok(name, got, want):
    global bad
    good = got == want
    bad += not good
    print(("PASS " if good else "FAIL ") + name + ("" if good else f": got {got!r}, want {want!r}"))


def extract(path, addresses):
    """extract_accounts.sql's output for [(number, contact, address text, postcode)]; address 1 is the invoice address"""
    out = ["COLUMN\tADR\tdbo.SL_ADDRESSES\t%d\t%s\tvarchar" % (i + 1, NAMES.get(i, f"AD_X{i}")) for i in range(NCOL)]
    out.append("XREFC\tSHP100\tSHP01")
    for no, con, text, pc in addresses:
        r = [""] * NCOL
        r[0], r[1], r[2], r[3], r[4], r[66], r[67] = "SHP01", str(no), con, text, pc, str(int(no == 1)), "GB"
        out.append("ADR\t" + "\t".join(r))
    Path(path).write_text("\r\n".join(out) + "\r\n", encoding="utf-8")


def row(code, desc, l1, l2="", l3="", pc="", name=""):
    r = [""] * 34
    r[0], r[1], r[2], r[13] = "DOM", "SHP100", name, "SHP100"
    for k in R.DEFAULTS:
        r[k] = "001"
    r[17], r[18], r[19], r[20], r[21], r[22], r[24], r[32] = code, desc, l1, l2, l3, pc, "GB", "2" if name else "1"
    r[27] = "pay@shop.example" if name else ""
    return r


def stops(f):
    try:
        f()
    except SystemExit as e:
        return "STOP" in str(e)
    return False


tmp = Path(tempfile.mkdtemp())
acc = [(1, "2600", "HEAD HOUSE  KING WAY  OLDTOWN", "AA1 1AA"),            # a store's number typed on head office
       (461, "2526 SHOP STORES - 2526", "CRESCENT ROAD  NEWTOWN", "BB1 1BB"),
       (470, "6730 HILLTOP EXTRA", "HILLTOP ROAD  HILLTOP", "DD1 1DD"),
       (480, "2600 SHOP STORES - 2600", "OLD MARKET  MIDTOWN", "EE1 1EE"),
       (990, "2600 SHOP STORES - 2600", "NEW RETAIL PARK  MIDTOWN", "EE2 2EE"),
       (600, "7 A BUILDER", "YARD LANE  BUILDTOWN", "HH1 1HH"),
       (601, "0", "BACK LANE  BUILDTOWN", "HH1 1HJ"),
       (651, "2900 SHOP STORES - 2900", "TOWER ROAD  TOWERTOWN", "SE1 OHX"),
       (652, "2901 SHOP STORES - 2901", "MOAT ROAD  MOATTOWN", "LE5"),
       (653, "2902 SHOP STORES - 2902", "UNIT 4  BRIDGE QUAY  QUAYTOWN  QUAYSHIRE", "LL1 1LL"),
       (654, "2903 SHOP STORES - 2903", "CLIFF ROAD  CLIFFTOWN", ""),
       (700, "2800 SHOP STORES - 2800", "UNIT 1 MALL  TWINTOWN", "JJ1 1JJ"),
       (701, "2801 SHOP STORES - 2801", "UNIT 1 MALL  TWINTOWN", "JJ1 1JJ")]
extract(tmp / "acc.txt", acc)
A = R.access_addresses(tmp / "acc.txt", {"SHP100"})
bpc = [row("001", "Shop Limited", "HEAD HOUSE", "KING WAY", "OLDTOWN", "AA1 1AA", "SHOP LIMITED"),
       row("240", "Shop Limited", "CRESCENT ROAD", "NEWTOWN", "", "BB1 1BB"),
       ["DOM", "OTH100"] + [""] * 32]
out, dl, log = R.renumber(bpc, A, "SHP100")
by, note = {r[17]: r for r in out}, {x[0]: x[4] for x in log}
no = {x[0]: x[5] for x in log}
ok("every Access address once", sorted(no.values()), sorted(a[0] for a in acc))
ok("head office is the file's own line", out[0], bpc[0])
ok("an old numbered address isn't left in", "240" in by, False)
ok("store number and description as Access", (no["2526"], by["2526"][18]), (461, "SHOP STORES - 2526"))
ok("4-digit number not repeated at the end", (no["6730"], by["6730"][18]), (470, "HILLTOP EXTRA - 6730"))
ok("a store on two addresses: the last added has it", no["2600"], 990)
ok("the older one is in as well, and both are listed", (by["A480"][19], "2 addresses" in note["A480"], "2 addresses" in note["2600"]),
   ("OLD MARKET", True, True))
ok("two stores at one address: both in", (no["2800"], no["2801"]), (700, 701))
ok("no store number: A and its Access number", (by["A600"][18], by["A601"][18], note["A601"]),
   ("7 A BUILDER", "BACK LANE", "No store number in Access"))
ok("name, phones and emails only on the main line", ([r[2] for r in out[1:]] + [r[27] for r in out[1:]]), [""] * 2 * (len(out) - 1))
ok("the account is still the default", {tuple(r[5:9]) for r in out}, {("001",) * 4})
ok("a fourth line goes in column X, AH stays empty", (by["2902"][23], {r[33] for r in out}), ("QUAYSHIRE", {""}))
ok("letter O typed for zero is put right", by["2900"][22], "SE1 0HX")
ok("a part postcode is loaded and listed", (by["2901"][22], note["2901"]), ("LE5", "Postcode to check"))
ok("no postcode: loaded and listed", note["2903"], "No postcode in Access")
ok("delivery file in step", [d[1:] for d in dl], [[r[17], r[18]] for r in out])
ok("other accounts left out", {r[1] for r in out}, {"SHP100"})
ok("a long name keeps its number", R.branch_of("6730 A VERY LONG STORE NAME INDEED HERE - 6730")[1], "A VERY LONG STORE NAME - 6730")
ok("every code once", len({r[17] for r in out}), len(out))
other = [row("001", "Shop Limited", "ELSEWHERE", pc="ZZ9 9ZZ", name="SHOP LIMITED")]
ok("stops if the main address isn't the same one", stops(lambda: R.renumber(other, A, "SHP100")), True)
ok("stops if the account isn't in the file", stops(lambda: R.renumber(bpc[2:], A, "SHP100")), True)
print("ALL PASS" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
