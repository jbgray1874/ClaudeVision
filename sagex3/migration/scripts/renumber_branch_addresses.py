"""
renumber_branch_addresses.py - a customer's X3 address codes become its stores' branch numbers (data action MIG-BR,
Marc / James 30 Nov). Written 30 Nov 2026.

Marc (Teams, 30 Nov): "we will need to look to renumber/update the big [supermarket] customer with the addresses.
Rather than having 001-1399 we should remove those addresses and use the actual [store] branch code as the number.
Also update the Description of the address to match Access." James: "It is held currently in the Contact field in
access and you can see the Site number at the beginning. This should be extracted and should become the *ADD code for
this customer only. So the new address number would be '2526' and the description would be '<Name> - 2526'."

Inputs:
  * the customer load files (YA004BPC, YA004BPCDL - ; separated, cp850), as they are about to be loaded;
  * sql/branch_addresses.sql's output: the account's Access address numbers with their Contact field;
  * --customer: the account's X3 code(s) in those files (BPCNUM), e.g. TES100.
For each address of those accounts:
  * the Contact field starts with the branch number ("2526 <STORE NAME> - 2526") -> address code 2526 (column R),
    description "<STORE NAME> - 2526" (column S: the Contact without its leading number, as Access has it - Marc's
    screenshot, 14 Dec);
  * an address with no branch number (head office, invoice address) keeps its code;
  * the default-address columns (F-I: BPAINV, BPAPYR, BPAADD, BPDADD) follow the default address if it is renumbered;
  * YA004BPCDL: the address code, and the delivery name (BPDNAM) becomes the same description.
Nothing is guessed: a branch number used twice, a kept code that is also a branch number, or a code longer than 5
characters stops the run with the list - fix those in Access or decide, then run again.
The open sales orders (YA004SOHPJ) carry no address code, so they are not touched.

    python renumber_branch_addresses.py --customer TES100 --contacts branch_addresses.txt
           --bpc YA004BPC.txt --bpcdl YA004BPCDL.txt --out <folder>
"""
import argparse
import re
from collections import Counter
from pathlib import Path

ENC = "cp850"
BPCNUM, DEFAULTS, ADDR, DESC = 1, (5, 6, 7, 8), 17, 18          # columns B, F-I, R, S
MAX_ADD = 5                                                      # X3's address code length
SMALL = {"and", "of", "the", "for", "at", "on", "in"}


def read_load(path):
    text = Path(path).read_bytes().decode(ENC)
    return [ln.split(";") for ln in text.replace("\r\n", "\n").split("\n") if ln.strip()]


def write_load(path, rows):
    with open(path, "w", newline="", encoding=ENC, errors="replace") as f:
        f.write("".join(";".join(r) + "\r\n" for r in rows))


def contacts(path):
    """{address number (int): contact text} from branch_addresses.sql's output (grid 'ADDR', tab delimited)."""
    out = {}
    for line in Path(path).read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n").split("\n"):
        f = line.split("\t")
        if len(f) < 4 or f[0].strip() != "ADDR" or not f[2].strip().isdigit():
            continue
        text = next((v.strip() for v in f[3:] if v.strip() and v.strip() != "NULL"), "")
        out[int(f[2])] = text
    return out


def title(s):
    words = s.split()
    return " ".join(w if any(ch.isdigit() for ch in w) else (w.lower() if i and w.lower() in SMALL else w.capitalize())
                    for i, w in enumerate(words))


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
    return m.group(1), desc[:30].rstrip()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--customer", required=True, nargs="+", help="the account's X3 code(s) in the files (BPCNUM)")
    ap.add_argument("--contacts", required=True, help="branch_addresses.sql's output")
    ap.add_argument("--bpc", required=True)
    ap.add_argument("--bpcdl", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if out.resolve() in (Path(a.bpc).resolve().parent, Path(a.bpcdl).resolve().parent):
        raise SystemExit("--out must be a different folder from the input files")
    cust = set(a.customer)
    con = contacts(a.contacts)
    if not con:
        raise SystemExit(f"{a.contacts}: no ADDR rows - was branch_addresses.sql run and saved with Results To File?")
    bpc, dl = read_load(a.bpc), read_load(a.bpcdl)

    # the map, per account: old code -> (new code, description)
    plan, log, stops = {}, [], []
    for r in bpc:
        if len(r) <= DESC or r[BPCNUM] not in cust:
            continue
        old = r[ADDR].strip()
        c = con.get(int(old)) if old.isdigit() else None
        new, desc = branch_of(c) if c else (None, None)
        if c is None:
            log.append([r[BPCNUM], old, old, r[DESC], r[DESC], "no Access contact for this address number - kept"])
        elif new is None:
            log.append([r[BPCNUM], old, old, r[DESC], r[DESC], f"contact '{c[:40]}' has no branch number - kept"])
        plan[(r[BPCNUM], old)] = (new or old, desc or r[DESC], c)
    for acc in cust:
        mine = {k: v for k, v in plan.items() if k[0] == acc}
        counts = Counter(v[0] for v in mine.values())
        dup = sorted(c for c, n in counts.items() if n > 1)
        if dup:
            stops.append(f"{acc}: address codes used twice after renumbering: {', '.join(dup[:20])}"
                         + (f" (+{len(dup) - 20} more)" if len(dup) > 20 else "")
                         + " - two Access addresses carry the same branch number, or a kept code equals a branch number")
        long = sorted(v[0] for v in mine.values() if len(v[0]) > MAX_ADD)
        if long:
            stops.append(f"{acc}: codes longer than {MAX_ADD} characters: {', '.join(long[:10])}")
    if stops:
        Path(out / "Branch_renumber_STOPPED.txt").write_text("\n".join(stops) + "\n", encoding="utf-8")
        raise SystemExit("STOP - nothing written:\n  " + "\n  ".join(stops))

    # apply: the address rows, then the default-address columns on every row of the account
    default_new = {}
    n_rows = 0
    for r in bpc:
        if len(r) <= DESC or r[BPCNUM] not in cust:
            continue
        old = r[ADDR].strip()
        new, desc, c = plan[(r[BPCNUM], old)]
        if new != old or desc != r[DESC]:
            log.append([r[BPCNUM], old, new, r[DESC], desc, f"from the Access contact '{c}'" if c else ""])
            n_rows += 1
        r[ADDR], r[DESC] = new, desc
    for (acc, old), (new, _, _) in plan.items():
        default_new.setdefault(acc, {})[old] = new
    for r in bpc:
        if len(r) > max(DEFAULTS) and r[BPCNUM] in cust:
            for i in DEFAULTS:
                v = r[i].strip()
                if v in default_new[r[BPCNUM]] and default_new[r[BPCNUM]][v] != v:
                    r[i] = default_new[r[BPCNUM]][v]
    n_dl = 0
    for r in dl:
        if len(r) > 1 and r[0] in cust and (r[0], r[1].strip()) in plan:
            new, desc, _ = plan[(r[0], r[1].strip())]
            if r[1] != new or (len(r) > 2 and r[2] != desc):
                n_dl += 1
            r[1] = new
            if len(r) > 2:
                r[2] = desc
    write_load(out / Path(a.bpc).name, bpc)
    write_load(out / Path(a.bpcdl).name, dl)
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Renumbered"
    ws.append(["Customer", "Old address code", "New address code", "Old description", "New description", "Note"])
    for row in log:
        ws.append(row)
    for col, w in zip("ABCDEF", (10, 10, 10, 32, 32, 70)):
        ws.column_dimensions[col].width = w
    wb.save(out / "Branch_renumber_log.xlsx")
    print(f"YA004BPC: {n_rows} addresses renumbered / re-described; YA004BPCDL: {n_dl} rows; "
          f"{sum(1 for x in log if 'kept' in x[5])} kept their code")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
