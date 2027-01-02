"""Customer accounting code (ACCCOD, YA004BPC column Q) from Finance's customer list, by ACCESS code (10 Dec).

The code decides which debtors control account a customer's items post to: STD = non-assigned, ID = assigned
(invoice discounting), EU = assigned, euro. Finance's list (Claire's Customer_List_master.xlsx) holds it in column T
(User Sort 2) against each ACCESS account (column B): ASSIGNED -> ID, EURO -> EU, NON-ASSIGNED -> STD.

Claire, 10 Dec, on the 2 Dec comparison: "Go with the setting the Access report had on the spreadsheet I sent to you"
(the 40 that differed), "All the rest will be on my report too" (the 20 not on her list - they were, under their
Access codes: the 2 Dec workbook looked them up by her sheet's Sage-code column, which is mostly blank), and the four
she was asked to choose: "We need all 3 accounts in Sage, each with the setting" - the cross-reference now gives every
Access account its own Sage code, so each takes its own Access account's setting.

Until 10 Dec every load-first customer went out as STD (build_new_customers.py's default) - so the build now reads the
list from <run>/ref/ and the rules check compares column Q with it.

    python acccod.py updates <customers.json from x3_api.py pull customers> <extract_accounts.txt> <Customer_List_master.xlsx>
                     --xout <xlsx>          the customers whose code in a Sage X3 system differs from Finance's list
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "rebuild"))
from common import read_grids  # noqa: E402

ACCCOD = 16                                      # 0-based: YA004BPC column Q
T_TO_CODE = {"ASSIGNED": "ID", "EURO": "EU", "NON-ASSIGNED": "STD", "NON ASSIGNED": "STD", "NON - ASSIGNED": "STD"}
# How Sage X3 names each code (accountingCode.localizedDescription, as SDI Mig holds them on 2 Dec)
X3_NAME = {"Customer - Assigned": "ID", "Customer - Unassigned": "STD", "Customer - Assigned EUR": "EU"}


def finance_list(path):
    """Finance's customer list -> {Access code: User Sort 2 text}. Reads the sheet that has the headings Account Code
    and User Sort 2, whichever sheet the file was saved on. Stops if there isn't one: an unread list would put every
    customer on STD without saying so."""
    for ws in load_workbook(path, read_only=True, data_only=True).worksheets:
        rows = list(ws.iter_rows(values_only=True))
        head = [str(h or "").strip().lower() for h in rows[0]] if rows else []
        if "account code" in head and "user sort 2" in head:
            ia, it = head.index("account code"), head.index("user sort 2")
            return {str(r[ia]).strip().upper(): str(r[it] or "").strip().upper()
                    for r in rows[1:] if r and len(r) > max(ia, it) and r[ia]}
    raise SystemExit(f"{Path(path).name}: no sheet has the headings 'Account Code' and 'User Sort 2'")


def find_list(run):
    """The list in a run's ref folder (ref/Customer_List_master.xlsx, or any ref/*Customer*List*.xlsx)."""
    hits = sorted(Path(run, "ref").glob("*ustomer*ist*.xlsx"))
    return hits[0] if hits else None


def decide(accesses, tlist, euro):
    """-> (code, why). why is '' when the code is Finance's, else says it's provisional."""
    got = [(a, tlist.get(a, "")) for a in accesses]
    codes = Counter(T_TO_CODE[t] for _, t in got if t in T_TO_CODE)
    if len(codes) == 1:
        return next(iter(codes)), ""
    if codes:
        top = max(codes.values())
        best = sorted(c for c, n in codes.items() if n == top)
        code = "ID" if len(best) > 1 and "ID" in best else best[0]
        return code, "PROVISIONAL - its Access accounts disagree (" + ", ".join(f"{a} {t}" for a, t in got) + ")"
    code = "EU" if euro else "STD"
    return code, ("PROVISIONAL - not on Finance's list (" + ", ".join(accesses) + f"); {'euro' if euro else 'default'}"
                  f" -> {code}")


def codes_for(xref, tlist, currency):
    """xref: [(Sage, Access)], currency: {Sage: 'EUR'...} -> {Sage: (code, why)}"""
    acc = defaultdict(list)
    for s, a in xref:
        acc[s.strip().upper()].append(a.strip().upper())
    return {s: decide(sorted(a), tlist, (currency.get(s) or "").upper() == "EUR") for s, a in acc.items()}


def apply_rows(rows, xref, tlist, currency_col=9):
    """Set column Q on YA004BPC rows (lists) in place. -> (changed, provisional [(Sage, code, why)])"""
    cur = {r[1].strip().upper(): r[currency_col] for r in rows if len(r) > max(ACCCOD, currency_col)}
    dec = codes_for(xref, tlist, cur)
    changed, prov = 0, {}
    for r in rows:
        s = r[1].strip().upper()
        if s not in dec:
            dec[s] = decide([], tlist, (cur.get(s) or "").upper() == "EUR")
        code, why = dec[s]
        if r[ACCCOD] != code:
            r[ACCCOD] = code
            changed += 1
        if why:
            prov[s] = (s, code, why)
    return changed, sorted(prov.values())


def updates(a):
    c = json.loads(Path(a.customers).read_text(encoding="utf-8-sig"))
    c = c if isinstance(c, list) else c.get("rows", [])
    g, _ = read_grids(a.accounts)
    xref = [(r[0], r[1]) for r in g.get("XREFC", [])]
    tlist = finance_list(a.finance_list)
    cur = {str(r.get("_id") or "").upper(): r.get("currency.code") or "" for r in c}
    dec = codes_for(xref, tlist, cur)
    by_s = defaultdict(list)
    for s, x in xref:
        by_s[s.strip().upper()].append(x.strip().upper())
    rows, same = [], 0
    for r in sorted(c, key=lambda r: str(r.get("_id"))):
        s = str(r.get("_id") or "").upper()
        now = X3_NAME.get(r.get("accountingCode.localizedDescription") or "", r.get("accountingCode._id") or "")
        code, why = dec.get(s, decide([], tlist, cur.get(s) == "EUR"))
        if now == code:
            same += 1
            continue
        rows.append([s, cur.get(s, ""), now, code, ", ".join(f"{x} ({tlist.get(x) or 'not on the list'})" for x in by_s.get(s, [])),
                     why or "Finance's list"])
    wb = Workbook()
    ws = wb.active
    ws.title = "Update in Sage X3"
    ws.append(["Customer (Sage code)", "Currency", "Accounting code now", "Set to", "Access account (Finance's column T)", "Source"])
    for cell in ws[1]:
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F2937")
    for r in rows:
        ws.append(r)
    for col, w in zip("ABCDEF", (20, 10, 20, 10, 46, 70)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"
    n = wb.create_sheet("Read me")
    for r in (["Customer accounting codes to set in Sage X3, from Finance's customer list (column T, by Access account)"],
              ["STD = Customer - Unassigned; ID = Customer - Assigned; EU = Customer - Assigned EUR"],
              [f"{len(rows)} to change; {same} already right. Codes only - no names or balances."],
              ["Finance (Claire, 10 Dec): go with the setting on Finance's list; every Access account its own Sage account "
               "with its own setting."]):
        n.append(r)
    wb.save(a.xout)
    print(f"{len(rows)} to change ({Counter((r[2], r[3]) for r in rows).most_common()}); {same} already right -> {a.xout}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    u = sp.add_parser("updates")
    u.add_argument("customers")
    u.add_argument("accounts")
    u.add_argument("finance_list")
    u.add_argument("--xout", required=True)
    u.set_defaults(fn=updates)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
