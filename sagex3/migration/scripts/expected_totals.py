"""What Sage X3 should show after a load - every control figure, from exactly the files that were loaded (4 Dec).

    python expected_totals.py <run out folder> [--customers <target customers.csv>] [--codes <Finance codes .xlsx>]
                              [--cutoff 2026-12-02] [--out <xlsx>]

James (3 Dec): "do we not have other numbers to analyse - not just the debtors and creditors? how about the
balances, etc." Reads the five (or six) load files and writes Expected_in_Sage_<cutoff>.xlsx:

  Summary              every file's items and values; the debtors and creditors by document type; the clearing
                       accounts (999100 / 999200) the ledgers post against; the debtors control-account split by
                       accounting code (as the target holds the codes now, and as Finance's list says); orders by
                       currency; works orders; stock if loaded
  Debtors by customer  balance per customer (GBP, by currency), item count, accounting code now / Finance's
  Creditors by supplier
  Ageing               debtors and creditors in Access's bands (0-29 / 30-59 / 60-89 / 90+ days before the cut-off,
                       by document date; credit-type items unallocated), so X3's aged reports can be compared band
                       by band. X3 may age by due date: then the bands differ but the totals must not
  Sales orders by customer / Purchase orders by supplier   lines, quantity, value per currency
  Works orders         count and quantity to make
Names are not in the files (codes only); the workbook stays with the run (private: balances).
"""
import argparse
import csv
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

MONEY = '#,##0.00;[Red]-#,##0.00;"-"'
HEAD = PatternFill("solid", fgColor="1F2937")
TOTAL = PatternFill("solid", fgColor="FFF2CC")
SIGN = {"debtors": {"MINV": 1, "MJDT": 1, "MCRN": -1, "MREC": -1, "MJCT": -1},
        "creditors": {"MINV": 1, "MJCT": 1, "MCRN": -1, "MPAY": -1, "MJDT": -1}}
CREDIT_TYPES = {"debtors": {"MCRN", "MREC", "MJCT"}, "creditors": {"MCRN", "MPAY", "MJDT"}}
TYPE_NAME = {"MINV": "invoices", "MCRN": "credit notes", "MREC": "receipts", "MPAY": "payments",
             "MJDT": "debit adjustments", "MJCT": "credit adjustments"}
BANDS = ("0-29 days", "30-59 days", "60-89 days", "90+ days")


def num(x):
    try:
        return float(x) if x not in (None, "", "NULL") else 0.0
    except (TypeError, ValueError):
        return 0.0


def data_rows(path, sheet, first):
    ws = load_workbook(path, read_only=True)[sheet]
    return [list(r) for i, r in enumerate(ws.iter_rows(values_only=True), 1) if i >= first and r and any(r)]


def find(out, stem):
    return next(iter(sorted(out.glob(f"{stem}*.xlsx"))), None)


def ledger(path, kind, cutoff):
    """-> per type {n, gbp}, per account {n, net, by currency}, bands, net"""
    rows = data_rows(path, "Data with Headings", 2)
    types, accounts, bands, cur = defaultdict(lambda: [0, 0.0]), {}, [0.0] * 5, defaultdict(lambda: [0, 0.0, 0.0])
    net = 0.0
    for r in rows:
        t, acc, ccy, gbp, amt, src = str(r[0]), str(r[2]), str(r[6] or "GBP"), num(r[7]), num(r[8]), str(r[9] or "")
        if t not in SIGN[kind]:
            continue
        s = SIGN[kind][t]
        types[t][0] += 1
        types[t][1] += gbp
        net += s * gbp
        a = accounts.setdefault(acc, {"n": 0, "net": 0.0, "cur": defaultdict(float)})
        a["n"] += 1
        a["net"] += s * gbp
        a["cur"][ccy] += s * amt
        cur[ccy][0] += 1
        cur[ccy][1] += s * amt
        cur[ccy][2] += s * gbp
        if t in CREDIT_TYPES[kind]:
            bands[4] += gbp                                  # unallocated, as Access shows it
        else:
            try:
                d = date(int(src[:4]), int(src[4:6]), int(src[6:8]))
                days = (cutoff - d).days
            except ValueError:
                days = 9999
            bands[0 if days < 30 else 1 if days < 60 else 2 if days < 90 else 3] += s * gbp
    return types, accounts, bands, cur, net, len(rows)


def orders(path, kind):
    sheet = "Data with Headings"
    rows = data_rows(path, sheet, 3)
    if kind == "SO":
        acc_i, cur_i, qty_i, pri_i = 3, 11, 19, 20
    else:
        acc_i, cur_i, qty_i, pri_i = 3, 4, 11, 13
    by, cur = {}, defaultdict(lambda: [0, 0.0, 0.0])
    for r in rows:
        acc, ccy, q, p = str(r[acc_i] or ""), str(r[cur_i] or "GBP"), num(r[qty_i]), num(r[pri_i])
        a = by.setdefault(acc, {"n": 0, "qty": 0.0, "cur": defaultdict(float)})
        a["n"] += 1
        a["qty"] += q
        a["cur"][ccy] += q * p
        cur[ccy][0] += 1
        cur[ccy][1] += q
        cur[ccy][2] += q * p
    return by, cur, len(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", help="the run's out folder (the loaded files)")
    ap.add_argument("--customers", help="the target's customers.csv (x3_api pull), for the accounting codes it holds now")
    ap.add_argument("--codes", help="Finance's codes workbook (Customer_accounting_codes_for_SDI_Mig, tab Codes)")
    ap.add_argument("--cutoff", default="2026-12-02", help="the extract's date, yyyy-mm-dd (ageing is from it)")
    ap.add_argument("--xout", help="the workbook to write (default <out>/Expected_in_Sage_<cutoff>.xlsx)")
    a = ap.parse_args()
    out = Path(a.out)
    cutoff = date.fromisoformat(a.cutoff)
    now_code, fin_code = {}, {}
    if a.customers:
        with open(a.customers, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                now_code[r["_id"].strip().upper()] = (r.get("accountingCode.localizedDescription") or "").strip()
    if a.codes:
        for i, r in enumerate(load_workbook(a.codes, read_only=True)["Codes"].iter_rows(values_only=True)):
            if i and r and r[0]:
                fin_code[str(r[0]).strip().upper()] = str(r[4] or r[3] or "").strip()

    wb = Workbook()
    sm = wb.active
    sm.title = "Summary"
    bold = Font(bold=True)

    def head(ws, cols, widths):
        ws.append(cols)
        for i, w in enumerate(widths, 1):
            c = ws.cell(row=ws.max_row, column=i)
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEAD, Alignment(wrap_text=True)
            ws.column_dimensions[get_column_letter(i)].width = max(ws.column_dimensions[get_column_letter(i)].width or 0, w)

    def money(ws, cols):
        for c in cols:
            ws.cell(row=ws.max_row, column=c).number_format = MONEY

    def total_row(ws, n):
        for c in range(1, n + 1):
            ws.cell(row=ws.max_row, column=c).fill, ws.cell(row=ws.max_row, column=c).font = TOTAL, bold

    sm.append([f"What Sage X3 should show - from the files loaded (cut-off {cutoff:%d/%m/%Y})"])
    sm["A1"].font = Font(bold=True, size=14)
    sm.append(["Every figure below is from the load files themselves. A difference in Sage is either a rejected row "
               "(import log), a currency difference (Sage's rate), or a set-up difference (accounting code)."])
    sm.append([])
    ledgers = {}
    for kind, stem, acct in (("debtors", "YA004BICY", "999100"), ("creditors", "YA004BISY", "999200")):
        p = find(out, stem)
        if not p:
            continue
        types, accounts, bands, cur, net, n = ledger(p, kind, cutoff)
        ledgers[kind] = (types, accounts, bands, cur, net, n)
        head(sm, [f"{kind.capitalize()} ({stem})", "Items", "GBP (as loaded)", "Signed"], [44, 10, 18, 18])
        for t in sorted(types, key=lambda t: -types[t][1]):
            sm.append([TYPE_NAME.get(t, t) + f" ({t})", types[t][0], round(types[t][1], 2),
                       round(SIGN[kind][t] * types[t][1], 2)])
            money(sm, (3, 4))
        sm.append([f"Net {kind} (aged {kind} total in Sage)", n, "", round(net, 2)])
        money(sm, (4,))
        total_row(sm, 4)
        sm.append([f"Clearing account {acct} (the other side of the ledger postings)", "", "",
                   round(-net if kind == "debtors" else net, 2)])
        money(sm, (4,))
        sm.append([f"  … comes back to zero when the trial balance's {kind} line posts against {acct}"])
        for ccy in sorted(cur):
            sm.append([f"  in {ccy}: {cur[ccy][0]} items, {cur[ccy][1]:,.2f} {ccy}", "", "", round(cur[ccy][2], 2)])
            money(sm, (4,))
        sm.append([])

    if "debtors" in ledgers and (now_code or fin_code):
        _, accounts, _, _, _, _ = ledgers["debtors"]
        head(sm, ["Debtors control-account split, by accounting code", "Customers", "As the target holds the codes now",
                  "As Finance's list says"], [44, 10, 18, 18])
        split_now, split_fin, cnt = defaultdict(float), defaultdict(float), defaultdict(int)
        for acc, v in accounts.items():
            split_now[now_code.get(acc, "(code not known)")] += v["net"]
            split_fin[fin_code.get(acc, "(not on Finance's list)")] += v["net"]
            cnt[now_code.get(acc, "(code not known)")] += 1
        for k in sorted(set(split_now) | set(split_fin)):
            sm.append([k, cnt.get(k, ""), round(split_now.get(k, 0.0), 2), round(split_fin.get(k, 0.0), 2)])
            money(sm, (3, 4))
        real = {"Customer - Assigned", "Customer - Unassigned", "Customer - Assigned EUR"}
        moved = sum(v["net"] for acc, v in accounts.items()
                    if now_code.get(acc) in real and fin_code.get(acc) in real and now_code[acc] != fin_code[acc])
        pending = sum(v["net"] for acc, v in accounts.items() if fin_code.get(acc) and fin_code[acc] not in real)
        sm.append(["Balance on customers whose code differs from Finance's list (would post to the wrong control account)",
                   "", round(moved, 2), ""])
        money(sm, (3,))
        sm.append(["Balance on customers whose code Finance still has to give ('to follow')", "", round(pending, 2), ""])
        money(sm, (3,))
        total_row(sm, 4)
        sm.append([])

    so = find(out, "YA004SOHPJ")
    po = find(out, "YA004POH")
    for label, p, kind in (("Sales order lines (YA004SOHPJ)", so, "SO"), ("Purchase order lines (YA004POH)", po, "PO")):
        if not p:
            continue
        by, cur, n = orders(p, kind)
        head(sm, [label, "Lines", "Quantity", "Value (qty x price, order currency)"], [44, 10, 18, 18])
        for ccy in sorted(cur):
            sm.append([f"  {ccy}", cur[ccy][0], round(cur[ccy][1], 2), round(cur[ccy][2], 2)])
            money(sm, (4,))
        sm.append(["Total lines", n, round(sum(v[1] for v in cur.values()), 2), ""])
        total_row(sm, 4)
        sm.append([])
        ledgers[kind] = by
    mfg = find(out, "YA004MFG")
    if mfg:
        rows = data_rows(mfg, "Data With Headings", 3)
        head(sm, ["Works orders (YA004MFG)", "Orders", "Quantity to make", ""], [44, 10, 18, 18])
        sm.append(["Works orders", len(rows), round(sum(num(r[5]) for r in rows), 2), ""])
        total_row(sm, 4)
        sm.append([])
    smr = find(out, "YA004SMR")
    head(sm, ["Opening stock (YA004SMR)", "Lots", "Quantity", "Value"], [44, 10, 18, 18])
    sm.append(["Not loaded in this run" if not smr else "see the stock file's control totals", "", "", ""])
    sm.column_dimensions["A"].width = 60

    for kind, title, who in (("debtors", "Debtors by customer", "Customer"), ("creditors", "Creditors by supplier", "Supplier")):
        if kind not in ledgers:
            continue
        _, accounts, _, _, _, _ = ledgers[kind]
        ws = wb.create_sheet(title)
        curs = sorted({c for v in accounts.values() for c in v["cur"]})
        cols = [who, "Items", "Net GBP"] + [f"In {c}" for c in curs if c != "GBP"]
        if kind == "debtors":
            cols += ["Accounting code now", "Finance's code"]
        head(ws, cols, [12, 8, 16] + [14] * (len(curs) - (1 if "GBP" in curs else 0)) + [24, 24])
        for acc, v in sorted(accounts.items(), key=lambda kv: -abs(kv[1]["net"])):
            row = [acc, v["n"], round(v["net"], 2)] + [round(v["cur"].get(c, 0.0), 2) or None for c in curs if c != "GBP"]
            if kind == "debtors":
                row += [now_code.get(acc, ""), fin_code.get(acc, "")]
            ws.append(row)
            money(ws, range(3, 4 + len(curs)))
        ws.append(["Total", sum(v["n"] for v in accounts.values()), round(sum(v["net"] for v in accounts.values()), 2)])
        money(ws, (3,))
        total_row(ws, 3)
        ws.freeze_panes = "A2"

    ag = wb.create_sheet("Ageing")
    for kind in ("debtors", "creditors"):
        if kind not in ledgers:
            continue
        _, _, bands, _, net, _ = ledgers[kind]
        head(ag, [f"{kind.capitalize()} by age (Access's bands, by document date, at {cutoff:%d/%m/%Y})", "GBP"], [60, 18])
        for b, v in zip(BANDS, bands[:4]):
            ag.append([b, round(v, 2)])
            money(ag, (2,))
        ag.append(["less unallocated (payments, credit notes, credit adjustments)", round(bands[4], 2)])
        money(ag, (2,))
        ag.append(["Balance", round(net, 2)])
        money(ag, (2,))
        total_row(ag, 2)
        ag.append([])
    ag.append(["If Sage's aged report ages by due date, the bands will differ from these; the Balance must not."])

    for kind, title, who in (("SO", "Sales orders by customer", "Customer"), ("PO", "Purchase orders by supplier", "Supplier")):
        if kind not in ledgers:
            continue
        by = ledgers[kind]
        ws = wb.create_sheet(title)
        curs = sorted({c for v in by.values() for c in v["cur"]})
        head(ws, [who, "Lines", "Quantity"] + [f"Value {c}" for c in curs], [12, 8, 14] + [16] * len(curs))
        for acc, v in sorted(by.items(), key=lambda kv: -sum(kv[1]["cur"].values())):
            ws.append([acc, v["n"], round(v["qty"], 2)] + [round(v["cur"].get(c, 0.0), 2) or None for c in curs])
            money(ws, range(4, 4 + len(curs)))
        ws.freeze_panes = "A2"

    xout = Path(a.xout) if a.xout else out / f"Expected_in_Sage_{cutoff:%Y-%m-%d}.xlsx"
    wb.save(xout)
    for kind in ("debtors", "creditors"):
        if kind in ledgers:
            print(f"{kind}: {ledgers[kind][5]} items, net {ledgers[kind][4]:,.2f}")
    print(xout)


if __name__ == "__main__":
    main()
