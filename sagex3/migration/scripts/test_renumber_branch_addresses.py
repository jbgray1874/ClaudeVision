#!/usr/bin/env python3
"""Made-up data only. python3 test_renumber_branch_addresses.py [--file YA004BPC.txt --customer TES101]
With --file: every address of that account is given a scrambled Access number and an invented store number, and each must
come back with its own (nothing from the file is printed but counts)."""
import argparse
import random
import sys
import tempfile
from pathlib import Path

import renumber_branch_addresses as R

NCOL = 70
NAMES = {0: "AD_ACC_CODE", 1: "AD_CODE", 2: "AD_CONTACT", 3: "AD_ADDRESS", 4: "AD_POSTCODE", 67: "AD_COUNTRY_CODE"}
bad = 0


def ok(name, got, want):
    global bad
    good = got == want
    bad += not good
    print(("PASS " if good else "FAIL ") + name + ("" if good else f": got {got!r}, want {want!r}"))


def extract(path, addresses):
    """extract_accounts.sql's output for [(number, contact, address text, postcode)]"""
    out = ["COLUMN\tADR\tdbo.SL_ADDRESSES\t%d\t%s\tvarchar" % (i + 1, NAMES.get(i, f"AD_X{i}")) for i in range(NCOL)]
    out.append("XREFC\tSHP100\tSHP01")
    for no, con, text, pc in addresses:
        r = [""] * NCOL
        r[0], r[1], r[2], r[3], r[4], r[67] = "SHP01", str(no), con, text, pc, "GB"
        out.append("ADR\t" + "\t".join(r))
    Path(path).write_text("\r\n".join(out) + "\r\n", encoding="utf-8")


def row(code, desc, l1, l2="", l3="", pc="", town="", main="001"):
    r = [""] * 34
    r[0], r[1], r[13] = "DOM", "SHP100", "SHP100"
    for k in R.DEFAULTS:
        r[k] = main
    r[17], r[18], r[19], r[20], r[21], r[22], r[24], r[32], r[33] = code, desc, l1, l2, l3, pc, "GB", "1", town
    return r


tmp = Path(tempfile.mkdtemp())
acc = [(1, "ACCOUNTS PAYABLE", "HEAD HOUSE  KING WAY  OLDTOWN", "AA1 1AA"),
       (461, "2526 SHOP STORES - 2526", "CRESCENT ROAD  NEWTOWN", "BB1 1BB"),
       (462, "2527 SHOP STORES - 2527", "88 HAMILTON ROAD  SEATOWN", "CC1 1CC"),
       (470, "6730 HILLTOP EXTRA", "HILLTOP ROAD  HILLTOP", "DD1 1DD"),
       (480, "2600 SHOP STORES - 2600", "OLD MARKET  MIDTOWN", "EE1 1EE"),
       (990, "2600 SHOP STORES - 2600", "NEW RETAIL PARK  MIDTOWN", "EE2 2EE"),
       (500, "240 SHOP STORES - 240", "PIER ROAD  PORTTOWN", "FF1 1FF"),
       (501, "2700 SHOP STORES - 2700", "STATION ROAD  FARTOWN", "GG1 1GG"),
       (600, "7 A BUILDER", "YARD LANE  BUILDTOWN", "HH1 1HH"),
       (650, "246 SHOP STORES - 246", "DOCK ROAD  DOCKTOWN", "KK1 1KK"),
       (651, "2900 SHOP STORES - 2900", "TOWER ROAD  TOWERTOWN", "SE1 OHX"),
       (652, "2901 SHOP STORES - 2901", "MOAT ROAD  MOATTOWN", "LE5"),
       (653, "2902 SHOP STORES - 2902", "UNIT 4 BRIDGE QUAY RETAIL PARK  QUAYTOWN", "LL1 1LL"),
       (700, "2800 SHOP STORES - 2800", "UNIT 1 MALL  TWINTOWN", "JJ1 1JJ"),
       (701, "2801 SHOP STORES - 2801", "UNIT 1 MALL  TWINTOWN", "JJ1 1JJ")]
extract(tmp / "acc.txt", acc)
A = R.access_addresses(tmp / "acc.txt", {"SHP100"})
bpc = [row("001", "Shop Limited", "HEAD HOUSE", "KING WAY", "OLDTOWN", "AA1 1AA"),
       row("240", "Shop Limited", "CRESCENT ROAD", "NEWTOWN", "", "BB1 1BB"),     # the file's own number, not Access's 240
       row("241", "Shop Limited", "88 HAMILTON ROAD", "SEATOWN", "", "CC1 1CC"),
       row("242", "Shop Limited", "HILLTOP ROAD", "HILLTOP", "", "DD1 1DD"),
       row("243", "Shop Limited", "OLD MARKET", "MIDTOWN", "", "EE1 1EE"),
       row("244", "Shop Limited", "NEW RETAIL PARK", "MIDTOWN", "", "EE2 2EE"),
       row("245", "Shop Limited", "PIER ROAD", "PORTTOWN", "", "FF1 1FF"),
       row("246", "Shop Limited", "YARD LANE", "BUILDTOWN", "", "HH1 1HH"),
       row("247", "Shop Limited", "UNIT 1 MALL", "TWINTOWN", "", "JJ1 1JJ"),
       row("249", "Shop Limited", "UNIT 4 BRIDGE QUAY", "RETAIL PARK", "QUAYTOWN", ""),
       row("248", "Shop Limited", "NOWHERE ROAD", "NOWHERE", "", "ZZ9 9ZZ"),
       ["DOM", "OTH100"] + [""] * 32]
out, dl, log, gone = R.renumber(bpc, A, "SHP100", add=False)
new = {l[0]: l[1] for l in log}
ok("store number from the address, not the file's number", new["240"], "2526")
ok("4-digit number not repeated at the end", new["242"], "6730")
ok("its description gets the number", next(l[3] for l in log if l[0] == "242"), "HILLTOP EXTRA - 6730")
ok("description as Access", next(l[3] for l in log if l[0] == "240"), "SHOP STORES - 2526")
ok("head office keeps its code", new["001"], "001")
ok("head office is still the default", out[1][5:9], ["001"] * 4)
ok("a store on two addresses: the last added has it", (new["243"], new["244"]), ("243", "2600"))
ok("a store whose number is an old code", new["245"], "240")
ok("a kept code that is another store's number gets an A", new["246"], "A246")
ok("two stores at one address: not guessed", new["247"], "247")
ok("not in Access: kept", new["248"], "248")
ok("missing stores listed", sorted(gone), ["246", "2700", "2800", "2801", "2900", "2901"])
ok("delivery file in step", [d[1] for d in dl], [r[17] for r in out])
ok("other accounts left out", {r[1] for r in out}, {"SHP100"})
out2, dl2, log2, _ = R.renumber(bpc, A, "SHP100")
extra = [r for r in out2 if r[17] == "2700"][0]
ok("missing store added", (extra[18], extra[19], extra[22], extra[5], extra[32]), ("SHOP STORES - 2700", "STATION ROAD", "GG1 1GG", "001", "1"))
ok("no postcode in the file: found by its words", new["249"], "2902")
ok("letter O typed for zero is put right", [r[22] for r in out2 if r[17] == "2900"], ["SE1 0HX"])
ok("a part postcode is loaded and listed", [(l[5], "Postcode to check" in l[6]) for l in log2 if l[1] == "2901"], [("LE5", True)])
ok("added stores are in the delivery file", {"2700", "2900"} <= {d[1] for d in dl2}, True)
ok("a long name keeps its number", R.branch_of("6730 A VERY LONG STORE NAME INDEED HERE - 6730")[1], "A VERY LONG STORE NAME - 6730")
ok("every code once", len({r[17] for r in out2}), len(out2))

ap = argparse.ArgumentParser()
ap.add_argument("--file")
ap.add_argument("--customer", default="TES101")
a = ap.parse_args()
if a.file:
    rows = [r for r in R.read_load(a.file) if len(r) > 18 and r[1] == a.customer]
    random.seed(7)
    nums, stores = random.sample(range(1, 4000), len(rows)), random.sample(range(2000, 9000), len(rows))
    adr, want = [], {}
    for r, n, s in zip(rows, nums, stores):
        text = "  ".join(x for x in (r[19], r[20], r[21], r[33] if len(r) > 33 else "") if x)
        adr.append((n, f"{s} STORE NAME - {s}", text, r[22]))
        want[r[17]] = str(s)
    extract(tmp / "big.txt", adr)
    for x in (R, ):
        big = x.access_addresses(tmp / "big.txt", {"SHP100"})
    for r in rows:
        r[1] = "SHP100"
    _, _, log, gone = R.renumber(rows, big, "SHP100")
    right = sum(l[1] == want[l[0]] for l in log)
    wrong = [l for l in log if l[1] != want[l[0]] and l[6].startswith("Store number")]
    print(f"full size: {len(log)} addresses, {right} right, {len(wrong)} WRONG, {len(log) - right - len(wrong)} left for checking")
    ok("full size: none wrong", len(wrong), 0)
print("ALL PASS" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
