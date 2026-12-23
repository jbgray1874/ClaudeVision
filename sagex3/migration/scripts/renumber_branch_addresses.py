#!/usr/bin/env python3
"""
renumber_branch_addresses.py - a customer's Sage X3 address codes become its stores' own numbers (data action MIG-BR,
SCRUM-369). Marc and James, 30 Nov; Marc again 14 and 23 Dec. Rewritten 23 Dec 2026.

Wanted: "we should remove those addresses [001-1399] and use the actual [store] branch code as the number. Also update
the Description of the address to match Access." The number is at the start of the address's Contact field in Access
("2526 <STORE NAME> - 2526"), so the new address code is 2526 and the description "<STORE NAME> - 2526".

23 Dec: WHY IT NO LONGER GOES BY THE ADDRESS NUMBER. The first version took the code in the customer file as Access's
address number. For the store account it isn't: the file counts its own 1-1399, and Access 461 is number 240 there. It
would have given every store another store's number. Each address is now found in Access by its postcode and its words,
and one that can't be found for certain keeps its code and is listed.

Inputs:
  --accounts   the output of rebuild/sql/extract_accounts.sql (its COLUMN, XREFC and ADR grids); branch_addresses.sql is
               no longer needed
  --bpc        the customer file as it is about to be loaded (YA004BPC, ; separated, cp850)
  --customer   the Sage X3 account(s)
Nothing waits (rule 1f): the same store number on two addresses goes to the one added to Access last (the higher address
number) and both are listed for Customer Services. An address without a store number (head office, the second address, one
not found) keeps its code, unless that code is any store's number in Access: then "A" goes in front, so that a code that
reads as a store's number is always that store.
Stores Access has and the file doesn't are added (James, 23 Dec), one address per store number, and listed;
--no-add leaves them out. Their postcodes get the customer file's own O / 0 repair; one that still isn't a UK postcode is
loaded as Access has it and listed first, because Sage X3 can refuse a whole customer over one address.

Writes, for those accounts only (Acuity clear the account's old addresses, then load):
  YA004BPC_<account>.txt, YA004BPCDL_<account>.txt (delivery addresses) and Store_numbers_<account>.xlsx (every address:
  old code, new code, what happened)

    python renumber_branch_addresses.py --customer TES100 --accounts extract_accounts.txt --bpc YA004BPC.txt
           --out <folder> [--no-add]
"""
import argparse
import re
from collections import Counter, defaultdict
from pathlib import Path

import build_new_customers as bnc
from fix_customer_addresses import fix_gb, valid

ENC = "cp850"
BPCNUM, DEFAULTS, ADDR, DESC = 1, (5, 6, 7, 8), 17, 18          # columns B, F-I, R, S
LINES, POST, COUNTY, COUNTRY, FLAG, TOWN = (19, 20, 21), 22, 23, 24, 32, 33
MAX_ADD = 5                                                      # X3's address code length
NOISE = {"THE", "ROAD", "RD", "STREET", "ST", "AVENUE", "LANE", "LTD", "LIMITED", "STORES", "STORE", "AND", "OF", "UK"}


def read_load(path):
    text = Path(path).read_bytes().decode(ENC)
    return [ln.split(";") for ln in text.replace("\r\n", "\n").split("\n") if ln.strip()]


def write_load(path, rows):
    with open(path, "w", newline="", encoding=ENC, errors="replace") as f:
        f.write("".join(";".join(r) + "\r\n" for r in rows))


def access_addresses(path, customers):
    """{Sage X3 account: [address]} from extract_accounts.sql; address = dict(no, contact, lines, postcode, country, town,
    words). Columns are found by name, and the reader's fixed positions are checked against those names."""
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
        a = dict(no=int(r[1]), contact=contact, lines=lines, postcode=pc, country=cry, town=town,
                 words=words(" ".join([r[3], *lines, town])))
        for acc in accs:
            out[acc].append(a)
    return out


def words(text):
    return {w for w in re.findall(r"[A-Z0-9]+", text.upper()) if len(w) > 1 and w not in NOISE}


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


def match(rows, addresses):
    """{row index: address} for the addresses that are certain. First by postcode, and the best (only) agreement on the
    words; then, for what is left, by words alone: at least three in common and four in five of the row's, one store only."""
    by_pc, found = defaultdict(list), {}
    for a in addresses:
        by_pc[squash(a["postcode"])].append(a)

    def best(w, pool, need):
        score = max((len(w & a["words"]) for a in pool), default=0)
        if score < need:
            return None
        top = [a for a in pool if len(w & a["words"]) == score]
        if len({branch_of(a["contact"])[0] for a in top}) > 1:    # two stores as good as each other: not guessed
            return None
        return max(top, key=lambda a: a["no"])                    # the same address keyed twice: the last added

    left = []
    for i, r in rows:
        w, pc = words(" ".join([*(r[k] for k in LINES), r[TOWN] if len(r) > TOWN else ""])), squash(r[POST])
        a = best(w, by_pc.get(pc, []), 1) if pc else None
        if a:
            found[i] = a
        else:
            left.append((i, w))
    taken = {a["no"] for a in found.values()}
    rest = [a for a in addresses if a["no"] not in taken]
    for i, w in left:
        a = best(w, rest, max(3, -(-len(w) * 4 // 5)))
        if a:
            found[i] = a
    return found


def plan_account(rows, addresses):
    """[(row index, old code, new code, description, note, address)] with every code used once."""
    found, want = match(rows, addresses), defaultdict(list)
    for i, r in rows:
        num = branch_of(found[i]["contact"])[0] if i in found else None
        if num and len(num) <= MAX_ADD:
            want[num].append(i)
    keep = {num: max(ix, key=lambda i: found[i]["no"]) for num, ix in want.items()}
    stores = {branch_of(a["contact"])[0] for a in addresses} - {None}
    used, out = set(keep) | stores, []
    for i, r in rows:
        old, a = r[ADDR].strip(), found.get(i)
        num, desc = branch_of(a["contact"]) if a else (None, None)
        if num and keep.get(num) == i:
            out.append((i, old, num, desc, "Store number" + (" (on two addresses: this one was added to Access last)"
                                                             if len(want[num]) > 1 else ""), a))
            continue
        if num and num in keep:
            note = f"Store {num} is on two addresses: the other one has the number. Customer Services to check"
        elif num:
            note = f"Store number {num} is longer than Sage X3 allows ({MAX_ADD}): code kept"
        elif a:
            note = "No store number in Access: code kept"
        else:
            note = "Not found in Access for certain: code kept. To check"
        new = old if old not in used else ("A" + old)[:MAX_ADD]
        while new in used:
            new = "A" + str(int(re.sub(r"\D", "", new) or 0) + 1).zfill(3)
        used.add(new)
        out.append((i, old, new, desc if num else r[DESC], note, a))
    return out, found


def missing(addresses, codes):
    """The stores Access has and the file doesn't: one address per store number, the last added."""
    best = {}
    for a in addresses:
        num = branch_of(a["contact"])[0]
        if num and len(num) <= MAX_ADD and num not in codes and (num not in best or a["no"] > best[num]["no"]):
            best[num] = a
    return best


def renumber(bpc, access, cust, add=True):
    """-> (the account's rows, its delivery addresses, the list of what happened, stores not in the file)"""
    rows = [(i, list(r)) for i, r in enumerate(bpc) if len(r) > DESC and r[BPCNUM].strip() == cust]
    if not rows:
        raise SystemExit(f"{cust} isn't in the customer file")
    plan, _ = plan_account(rows, access.get(cust, []))
    byi, to = dict(rows), {old: new for _, old, new, *_ in plan}
    log = []
    for i, old, new, desc, note, a in plan:
        r = byi[i]
        log.append([old, new, r[DESC], desc, r[LINES[0]], r[POST], note, a["no"] if a else ""])
        r[ADDR], r[DESC] = new, desc
        for k in DEFAULTS:
            r[k] = to.get(r[k].strip(), r[k])
    out = [byi[i] for i, *_ in plan]
    gone = missing(access.get(cust, []), {r[ADDR] for r in out})
    if add and gone:
        like = next((r for r in out if r[ADDR] != r[DEFAULTS[2]]), out[-1])
        for num, a in sorted(gone.items(), key=lambda t: int(t[0])):
            r = list(like) + [""] * (TOWN + 1 - len(like))
            r[ADDR], r[DESC] = num, branch_of(a["contact"])[1]
            for k, v in zip(LINES, a["lines"]):
                r[k] = v
            for k in range(COUNTRY + 1, FLAG):
                r[k] = ""
            r[POST], r[COUNTY], r[COUNTRY], r[FLAG], r[TOWN] = a["postcode"], "", a["country"], "1", a["town"]
            out.append(r[:len(like)])
            log.append(["", num, "", r[DESC], a["lines"][0], a["postcode"], "Added: in Access, not in the file" + (
                "" if a["country"] != "GB" or valid("GB", a["postcode"]) else ". Postcode to check"), a["no"]])
    codes = Counter(r[ADDR] for r in out)
    if max(codes.values()) > 1 or any(not c or len(c) > MAX_ADD for c in codes):
        raise SystemExit(f"STOP - nothing written: {cust} would have a code twice, blank or too long")
    return out, [[cust, r[ADDR], r[DESC]] for r in out], log, gone


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--customer", required=True, nargs="+", help="the Sage X3 account(s)")
    for k in ("accounts", "bpc", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--no-add", action="store_true", help="leave out the stores Access has and the file doesn't")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cust = [c.strip().upper() for c in a.customer]
    access, bpc = access_addresses(a.accounts, set(cust)), read_load(a.bpc)
    from openpyxl import Workbook
    from workbook_style import style_workbook
    for c in cust:
        rows, dl, log, gone = renumber(bpc, access, c, not a.no_add)
        write_load(out / f"YA004BPC_{c}.txt", rows)
        write_load(out / f"YA004BPCDL_{c}.txt", dl)
        wb = Workbook()
        tabs = [("Store numbers", lambda n: True), ("To check", lambda n: "check" in n.lower() or "two addresses" in n)]
        log.sort(key=lambda r: "Postcode to check" not in r[6])      # what could stop the load comes first
        for k, (t, keep) in enumerate(tabs):
            ws = wb.active if not k else wb.create_sheet()
            ws.title = t
            ws.append(["Old code", "New code", "Old description", "New description", "Address", "Postcode", "What happened",
                       "Access address number"])
            for r in log:
                if keep(r[6]):
                    ws.append(r)
        ws = wb.create_sheet("In Access, not in Sage X3")
        ws.append(["Store number", "Description", "Address", "Postcode", "Access address number", "Added to the file"])
        for num, x in sorted(gone.items(), key=lambda t: int(t[0])):
            ws.append([num, branch_of(x["contact"])[1], x["lines"][0], x["postcode"], x["no"], "No" if a.no_add else "Yes"])
        wb.save(out / f"Store_numbers_{c}.xlsx")
        style_workbook(out / f"Store_numbers_{c}.xlsx")
        n = Counter(re.split(r"[:(]", r[6])[0].strip() if not r[6].startswith("Store ") else
                    ("Store number" if r[6].startswith("Store number") and "longer" not in r[6] else "Second address or too long")
                    for r in log)
        print(f"{c}: {len(rows)} addresses written; " + "; ".join(f"{k} {v}" for k, v in n.most_common()))
        print(f"{c}: stores in Access that weren't in the file: {len(gone)}" + ("" if a.no_add else " (added)"))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
