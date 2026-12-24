#!/usr/bin/env python3
"""
renumber_branch_addresses.py - a customer's Sage X3 addresses, straight from Access, with each store's own number as its
address code (data action MIG-BR, SCRUM-369). Marc and James, 30 Nov; Marc again 14 and 23 Dec. Rebuilt 24 Dec 2026.

Wanted: "we should remove those addresses [001-1399] and use the actual [store] branch code as the number. Also update
the Description of the address to match Access." The number is at the start of the address's Contact field in Access
("2526 <STORE NAME> - 2526"), so the address code is 2526 and the description "<STORE NAME> - 2526".

24 Dec: BUILT FROM ACCESS, NOT FROM THE OLD FILE (rule 1g). The 23 Dec version renumbered the old file's 1,399 addresses
and added the missing stores. On the real extract that left 173 old addresses in beside the same place under its store
number, gave a store that has moved its older address, and gave head office a store's description. Now every address
Access has for the account is in the file once, and only the account's own line comes from the customer file.

  the account's main address   001, the customer file's own line, whatever is typed in its Contact field
  a store number               that number; if two addresses have it, the one added to Access last, and both are listed
  any other address            "A" + its Access address number (A3654), so a code that reads as a store is that store

Nothing is left out (rule 1f). A postcode that isn't a UK postcode is loaded as Access has it and listed first. The part of
a UK or Irish address that doesn't fit the three lines goes in column X, as in the loaded file; column AH stays empty there
(Sage X3 has refused rows over it).

Inputs:
  --accounts   the output of rebuild/sql/extract_accounts.sql (its COLUMN, XREFC and ADR grids)
  --bpc        the customer file (YA004BPC, ; separated, cp850): the account's own line, 001
  --customer   the Sage X3 account(s)

Writes, for those accounts only (Acuity clear the account's old addresses, then load):
  YA004BPC_<account>.txt, YA004BPCDL_<account>.txt (delivery addresses) and Store_numbers_<account>.xlsx (every address:
  its code, its Access address number, what to check)

    python renumber_branch_addresses.py --customer TES100 --accounts extract_accounts.txt --bpc YA004BPC.txt
           --out <folder>
"""
import argparse
import re
from collections import Counter, defaultdict
from pathlib import Path

import build_new_customers as bnc
from fix_customer_addresses import fix_gb, valid

ENC = "cp850"
BPCNUM, NAME, NAME2, SHORT, DEFAULTS, ADDR, DESC = 1, 2, 3, 4, (5, 6, 7, 8), 17, 18          # columns B, C-E, F-I, R, S
LINES, POST, COUNTY, COUNTRY, FLAG, TOWN = (19, 20, 21), 22, 23, 24, 32, 33
NO_STATE = {"GB", "IE", "IM"}                                    # column AH stays empty for these
MAX_ADD = 5                                                      # X3's address code length


def read_load(path):
    text = Path(path).read_bytes().decode(ENC)
    return [ln.split(";") for ln in text.replace("\r\n", "\n").split("\n") if ln.strip()]


def write_load(path, rows):
    with open(path, "w", newline="", encoding=ENC, errors="replace") as f:
        f.write("".join(";".join(r) + "\r\n" for r in rows))


def access_addresses(path, customers):
    """{Sage X3 account: [address]} from extract_accounts.sql; address = dict(no, main, contact, lines, postcode, country, town). Columns are found by name, and the reader's fixed positions are checked against those names."""
    cols, sage, rows = {}, defaultdict(set), []
    for line in Path(path).read_bytes().decode("utf-8-sig", errors="replace").replace("\r\n", "\n").split("\n"):
        f = [("" if x.strip() == "NULL" else x) for x in line.split("\t")]
        if f[0].strip() == "COLUMN" and len(f) > 5 and f[1].strip() == "ADR" and f[5].strip() not in (
                "image", "varbinary", "binary", "timestamp", "xml"):
            cols[f[4].strip().upper()] = len(cols)
        elif f[0].strip() == "XREFC" and len(f) > 2:
            sage[f[2].strip().upper()].add(f[1].strip().upper())      # one Access account can be several in Sage X3
        elif f[0].strip() == "ADR":
            rows.append(f[1:])
    con = [i for n, i in cols.items() if "CONTACT" in n]
    if not rows or not con or cols.get("AD_ACC_CODE") is None or cols.get("AD_CODE") != 1:
        raise SystemExit(f"{path}: this isn't extract_accounts.sql's output (Results To File, tab delimited), or its address "
                         "columns have changed")
    if not next((n for n, i in cols.items() if i == 4 and "POST" in n), None):
        raise SystemExit(f"{path}: the postcode isn't where the address reader expects it - check SL_ADDRESSES' columns")
    out = defaultdict(list)
    for r in rows:
        accs = sage.get(r[cols["AD_ACC_CODE"]].strip().upper(), set()) & set(customers)
        if not accs or not r[1].strip().isdigit():
            continue
        r = r + [""] * (len(cols) - len(r))
        texts = [r[i].strip() for i in con if r[i].strip()]
        contact = next((t for t in texts if branch_of(t)[0]), texts[0] if texts else "")
        lines, pc, cry, town = bnc.address(r, "", [], "")
        if cry == "GB" and pc and not valid("GB", pc):
            pc = fix_gb(pc) or pc
        inv = cols.get("AD_INV_ADDRESS")
        a = dict(no=int(r[1]), main=inv is not None and r[inv].strip() == "1", contact=contact, lines=lines, postcode=pc,
                 country=cry, town=town)
        for acc in accs:
            out[acc].append(a)
    return out


def squash(v):
    return re.sub(r"[^A-Z0-9]", "", (v or "").upper())


def branch_of(contact):
    """'2526 STORE NAME - 2526' -> ('2526', 'STORE NAME - 2526'); no leading number -> (None, None).
    9 Dec (the 7 Dec extract: 3,751 addresses): a leading number is a branch only when it is repeated at the end
    ("2526 ... - 2526", 3,424 of them) or has 4 or 5 digits ("6730 <STORE NAME>"); a short one is something else
    ("7 <a business>", "16 <a person>") and that address keeps its code."""
    m = re.match(r"^\s*(\d{1,8})\b\s*[-:]?\s*(.*)$", contact or "")
    if not m:
        return None, None
    end = re.search(r"-\s*(\d{1,8})\s*$", m.group(2))
    if not ((end and end.group(1) == m.group(1)) or len(m.group(1)) in (4, 5)):
        return None, None
    rest = m.group(2).strip()
    desc = " ".join(rest.split()) if rest else m.group(1)   # 14 Dec (Marc's screenshot; SCRUM-369): as Access has it
    if rest and not end:
        desc = f"{desc} - {m.group(1)}"                    # "<Store Name> - 6730", as the others read
    tail = f" - {m.group(1)}"
    if len(desc) > 30 and desc.endswith(tail):             # the name is cut short, never the number
        desc = desc[:30 - len(tail)].rstrip(" -") + tail
    return m.group(1), desc[:30].rstrip()


def main_address(addresses):
    """The account's own address: Access's invoice-address flag (the lowest number if several have it), else address 1."""
    flagged = sorted((a for a in addresses if a["main"]), key=lambda a: a["no"])
    return flagged[0] if flagged else next((a for a in addresses if a["no"] == 1), None)


def describe(a):
    """An address without a store number: its contact if that is a name, else its first line."""
    c = " ".join(a["contact"].split())
    return (c if re.search(r"[A-Za-z]", c) else a["lines"][0])[:30].rstrip()


def renumber(bpc, access, cust):
    """-> (the account's rows, its delivery addresses, the list: code, description, address, postcode, what, Access no.)"""
    old = [r for r in bpc if len(r) > DESC and r[BPCNUM].strip() == cust]
    head = next((list(r) for r in old if r[ADDR].strip() == r[DEFAULTS[0]].strip()), None)
    addresses = access.get(cust, [])
    first = main_address(addresses)
    if not head or not first:
        raise SystemExit(f"STOP - nothing written: {cust} has no main address in " + ("Access" if head else "the customer file"))
    if squash(head[POST]) != squash(first["postcode"]):
        raise SystemExit(f"STOP - nothing written: {cust}'s main address isn't the same one in Access and the customer file")
    stores = defaultdict(list)
    for a in addresses:
        num = branch_of(a["contact"])[0]
        if a is not first and num and len(num) <= MAX_ADD:
            stores[num].append(a)
    coded = [(num, max(v, key=lambda a: a["no"])) for num, v in sorted(stores.items(), key=lambda t: int(t[0]))]
    has = {id(a) for _, a in coded}
    coded += [(f"A{a['no']}", a) for a in sorted(addresses, key=lambda a: a["no"]) if a is not first and id(a) not in has]
    out, log = [head], [[head[ADDR], head[DESC], head[LINES[0]], head[POST], "The account's main address", first["no"]]]
    for code, a in coded:
        num, desc = branch_of(a["contact"])
        r = list(head) + [""] * (TOWN + 1 - len(head))
        r[NAME], r[NAME2], r[SHORT] = "", "", ""
        r[ADDR], r[DESC] = code, desc or describe(a)
        for k, v in zip(LINES, a["lines"]):
            r[k] = v
        for k in range(COUNTRY + 1, FLAG):
            r[k] = ""
        own = a["country"] in NO_STATE
        r[POST], r[COUNTRY], r[FLAG] = a["postcode"], a["country"], "1"
        r[COUNTY], r[TOWN] = (a["town"], "") if own else ("", a["town"])
        out.append(r[:max(len(head), TOWN + 1)])
        what = []
        if a["country"] == "GB" and a["postcode"] and not valid("GB", a["postcode"]):
            what.append("Postcode to check")
        elif not a["postcode"]:
            what.append("No postcode in Access")
        if num and len(stores.get(num, [])) > 1:
            what.append(f"Store {num} is on {len(stores[num])} addresses: " + (
                "this one was added last and has the number" if code == num else f"address {dict(coded)[num]['no']} has the number"))
        elif num and code != num:
            what.append(f"Store number longer than Sage X3 allows ({MAX_ADD})")
        elif not num:
            what.append("No store number in Access")
        log.append([code, r[DESC], a["lines"][0], a["postcode"], ". ".join(what), a["no"]])
    codes = Counter(r[ADDR] for r in out)
    if max(codes.values()) > 1 or any(not c or len(c) > MAX_ADD for c in codes):
        raise SystemExit(f"STOP - nothing written: {cust} would have a code twice, blank or too long")
    if sorted(x[5] for x in log) != sorted(a["no"] for a in addresses):
        raise SystemExit(f"STOP - nothing written: {cust}'s addresses aren't each in the file once")
    return out, [[cust, r[ADDR], r[DESC]] for r in out], log


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--customer", required=True, nargs="+", help="the Sage X3 account(s)")
    for k in ("accounts", "bpc", "out"):
        ap.add_argument("--" + k, required=True)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cust = [c.strip().upper() for c in a.customer]
    access, bpc = access_addresses(a.accounts, set(cust)), read_load(a.bpc)
    from openpyxl import Workbook
    from workbook_style import style_workbook
    for c in cust:
        rows, dl, log = renumber(bpc, access, c)
        write_load(out / f"YA004BPC_{c}.txt", rows)
        write_load(out / f"YA004BPCDL_{c}.txt", dl)
        wb = Workbook()
        order = ["Postcode to check", "No postcode in Access", "is on", "No store number", "Store number longer"]
        todo = sorted((x for x in log if any(o in x[4] for o in order)),
                      key=lambda x: (next(k for k, o in enumerate(order) if o in x[4]), re.sub(r"\D", "", x[4].split(" is on")[0])))
        for k, (t, want) in enumerate((("Addresses", log), ("To check", todo))):
            ws = wb.active if not k else wb.create_sheet()
            ws.title = t
            for r in [["Address code", "Description", "Address", "Postcode", "What to check", "Access address number"], *want]:
                ws.append(r)
        wb.save(out / f"Store_numbers_{c}.xlsx")
        style_workbook(out / f"Store_numbers_{c}.xlsx")
        n = Counter(o for x in log for o in order if o in x[4])
        print(f"{c}: {len(access.get(c, []))} addresses in Access, {len(rows)} written, "
              f"{sum(r[ADDR].isdigit() for r in rows[1:])} with a store's number; " + "; ".join(f"{k} {v}" for k, v in n.most_common()))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
