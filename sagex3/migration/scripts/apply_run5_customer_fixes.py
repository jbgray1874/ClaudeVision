"""
apply_run5_customer_fixes.py - Ethan's Import Run 5 findings (20 Nov) for YA004BPC / YA004BPCDL (MIG-R5, Jira SCRUM-362).
Written 30 Nov 2026.

Ethan: "Of the 26 records you held back only 8 actually produced errors. If you add the held back addresses back into
the main BPC import file fixing the errors as suggested in the excel sheet, then we should have fixed all issues with
the BPC import." Plus DRE100 and UNI103 ("not in the excel document. Do not skip these fixes").

What it does, on the Run 5 load files (; separated, cp850, the files Ethan loaded):
  1. Ethan's tested lines (his "..._Error_Lines_Fixed_V1.txt", the fixes already applied) replace the matching rows,
     by customer + address code (columns B and R); a line whose row isn't in the file is added (DRE100, UNI103).
  2. The other held-back addresses (Held_addresses_for_later.xlsx, "YA004BPC rows" / "YA004BPCDL rows") go back in
     as they are, after the same customer's rows. A held row that still carries one of Ethan's notes ("(Delete)",
     "(Removed Space)", "Populate") and has no tested line stops the run - nothing is guessed.
  3. The same rules on every row, so a later rebuild can't bring the errors back:
       - Canadian postcodes (CA) without spaces; Portuguese postcodes (PT) without the dash (column W);
       - column AH emptied for UAE (AE) and Brazil (BR) addresses (it held a city or country: "DUBAI", "BRAZIL").
  4. Writes the two load files and a log workbook (every change, with the reason) into --out.

Ethan's summary also says to fill the county (column X) on the two Portuguese addresses, but his tested lines leave
it blank and loaded - so this follows the tested lines, and the log flags it for Ethan to confirm.

Customer data stays out of git: inputs and outputs live on SDI's side. Usage:
    python apply_run5_customer_fixes.py --bpc YA004BPC.txt --bpcdl YA004BPCDL.txt --held Held_addresses_for_later.xlsx
           --fixed YA004BPC_..._Error_Lines_Fixed_V1.txt --out <folder>
"""
import argparse
import re
from pathlib import Path

ENC = "cp850"
KEY = (1, 17)                     # BPCNUM, BPAADD (the address's own code: the second BPAADD column)
POSCOD, CRY, AH = 22, 24, 33      # columns W, Y, AH
NOTE = re.compile(r"\((removed|remove|delete)[^)]*\)|^\s*populate\s*$|\(delete\)", re.I)


def read_load(path):
    text = Path(path).read_bytes().decode(ENC)
    return [ln.split(";") for ln in text.replace("\r\n", "\n").split("\n") if ln.strip()]


def write_load(path, rows):
    with open(path, "w", newline="", encoding=ENC, errors="replace") as f:
        f.write("".join(";".join(r) + "\r\n" for r in rows))


def held_rows(path):
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    s = lambda v: "" if v is None else (str(int(v)) if isinstance(v, float) and v.is_integer() else str(v))
    bpc = [[s(v) for v in r] for r in list(wb["YA004BPC rows"].iter_rows(values_only=True))[1:] if r and r[1]]
    dl = [[s(v) for v in r] for r in list(wb["YA004BPCDL rows"].iter_rows(values_only=True))[1:] if r and r[0]]
    return bpc, dl


def insert_after_customer(rows, new, cust_col=1):
    """Put a row after the last row of the same customer (the file is grouped by customer), else at the end."""
    last = max((i for i, r in enumerate(rows) if len(r) > cust_col and r[cust_col] == new[cust_col]), default=None)
    if last is None:
        rows.append(new)
    else:
        rows.insert(last + 1, new)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bpc", required=True, help="the YA004BPC load file Ethan loaded in Run 5 (.txt)")
    ap.add_argument("--bpcdl", required=True, help="the YA004BPCDL load file (.txt)")
    ap.add_argument("--held", required=True, help="Held_addresses_for_later.xlsx (Ethan's annotated copy is fine)")
    ap.add_argument("--fixed", required=True, help="Ethan's tested lines, e.g. YA004BPC_..._Error_Lines_Fixed_V1.txt")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    bpc, dl = read_load(a.bpc), read_load(a.bpcdl)
    width = max(len(r) for r in bpc)
    dl_width = max(len(r) for r in dl) if dl else 3
    fixed = read_load(a.fixed)
    hbpc, hdl = held_rows(a.held)
    log = []                                              # [file, customer, address, what, was, now, why]

    def key(r):
        return (r[KEY[0]], r[KEY[1]]) if len(r) > KEY[1] else (None, None)

    # 1. Ethan's tested lines replace (or add) their rows
    fixed_keys = set()
    for f in fixed:
        f = (f + [""] * width)[:width]
        k = key(f)
        fixed_keys.add(k)
        at = next((i for i, r in enumerate(bpc) if key(r) == k), None)
        if at is not None:
            was = bpc[at]
            for i in range(width):
                if (was[i] if i < len(was) else "") != f[i]:
                    log.append(["YA004BPC", k[0], k[1], f"column {i + 1}", was[i] if i < len(was) else "", f[i],
                                "Ethan's tested line (Run 5)"])
            bpc[at] = f
        else:
            held_match = next((h for h in hbpc if key(h) == k), None)
            insert_after_customer(bpc, f)
            log.append(["YA004BPC", k[0], k[1], "row added", "", ";".join(f[:5]) + " ...",
                        "Ethan's tested line - a held-back address" if held_match else
                        "Ethan's tested line - a customer left out of Run 5"])

    # 2. the other held-back addresses, as they are
    for h in hbpc:
        h = (h + [""] * width)[:width]
        k = key(h)
        if k in fixed_keys:
            continue
        notes = [v for v in h if NOTE.search(v)]
        if notes:
            raise SystemExit(f"STOP: held row {k} still carries Ethan's notes {notes} and has no tested line - "
                             "fix it by hand or ask Ethan; nothing is guessed")
        if any(key(r) == k for r in bpc):
            log.append(["YA004BPC", k[0], k[1], "already in the file", "", "", "held row not added twice"])
            continue
        insert_after_customer(bpc, h)
        log.append(["YA004BPC", k[0], k[1], "row added", "", ";".join(h[:5]) + " ...", "held-back address (no error in Run 5)"])

    dl_keys = {(r[0], r[1]) for r in dl if len(r) > 1}
    for h in hdl:
        h = (h + [""] * dl_width)[:dl_width]
        if (h[0], h[1]) in dl_keys:
            continue
        insert_after_customer(dl, h, cust_col=0)
        dl_keys.add((h[0], h[1]))
        log.append(["YA004BPCDL", h[0], h[1], "row added", "", h[2] if len(h) > 2 else "", "held-back delivery address"])
    for f in fixed:                                       # a tested BPC line's address needs its delivery row too
        k = key((f + [""] * width)[:width])
        if k[0] and k not in dl_keys and any(r[0] == k[0] for r in dl):
            log.append(["YA004BPCDL", k[0], k[1], "CHECK", "", "", "no delivery-address row for this address - add if "
                        "it is a delivery address (Ethan: BPCDL follows BPC)"])

    # 3. the rules, on every row
    for r in bpc:
        if len(r) <= AH:
            continue
        k, cry = key(r), r[CRY].strip().upper()
        pc = r[POSCOD]
        new = pc.replace(" ", "") if cry == "CA" else pc.replace("-", "") if cry == "PT" else pc
        if new != pc:
            log.append(["YA004BPC", k[0], k[1], "postcode (W)", pc, new, f"{cry} postcode format (Ethan, Run 5)"])
            r[POSCOD] = new
        if cry in ("AE", "BR") and r[AH].strip():
            log.append(["YA004BPC", k[0], k[1], "column AH", r[AH], "", f"{cry}: AH held a city / country (Ethan, Run 5)"])
            r[AH] = ""
        if cry == "PT" and not r[23].strip():
            log.append(["YA004BPC", k[0], k[1], "county (X)", "", "", "CHECK: Ethan's summary says fill the county for "
                        "PT, but his tested lines leave it blank (and loaded) - confirm with Ethan"])

    # 4. write
    bpc_out, dl_out = out / Path(a.bpc).name, out / Path(a.bpcdl).name
    if bpc_out.resolve() == Path(a.bpc).resolve() or dl_out.resolve() == Path(a.bpcdl).resolve():
        raise SystemExit("--out must be a different folder from the input files")
    write_load(bpc_out, bpc)
    write_load(dl_out, dl)
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Changes"
    ws.append(["File", "Customer", "Address", "What", "Was", "Now", "Why"])
    for r in log:
        ws.append(r)
    for col, w in zip("ABCDEFG", (12, 10, 8, 16, 40, 40, 70)):
        ws.column_dimensions[col].width = w
    wb.save(out / "Run6_customer_fixes_log.xlsx")
    added = sum(1 for r in log if r[3] == "row added")
    print(f"YA004BPC: {len(bpc)} rows ({added} added); YA004BPCDL: {len(dl)} rows; {len(log)} log lines")
    print(f"-> {bpc_out}\n-> {dl_out}\n-> {out / 'Run6_customer_fixes_log.xlsx'}")


if __name__ == "__main__":
    main()
