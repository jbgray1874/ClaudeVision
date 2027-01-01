#!/usr/bin/env python3
"""The two sets of figures Finance compare at the cut-over, in the same layout (1 Jan, for the Finance Director).

  1  Access: stock lots at what was paid, open customer and supplier items - from extract_transactions.txt
  2  Sage X3: the same lines as they'll be loaded - read back from the load files themselves, not from the build

Same tabs, same headings, same order, and a key that is unique in each tab ("Line" for stock, "Document" for the ledgers),
so either a person or a tool can match them. STOPs if a key repeats, or a line is in one set and not the other.
The workbooks hold account balances: inside SDI only.

  python3 finance_datasets.py --extract extract_transactions.txt --out <run>/out --products extract_products.txt
      --categories ZSDIITM.txt --customer-owned customer_owned.csv --to <folder>
"""
import argparse
import sys
from calendar import month_name
from collections import Counter
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

from finance_signoff import ACCESS, HEAD, MONEY, OURS, grids, load, num, one, owned_codes

KIND = {"INV": "Invoice", "MINV": "Invoice", "CRN": "Credit note", "MCRN": "Credit note", "PAY": "Payment", "MREC": "Payment",
        "MPAY": "Payment", "ADR": "Debit adjustment", "MJDT": "Debit adjustment", "ADC": "Credit adjustment", "MJCT": "Credit adjustment"}
TYPE = {"FGML": "Made", "FGSL": "Bought in", "RAWML": "Raw material"}
STOCK = ["Line", "Product", "Product in Access", "Description", "Type", "Quantity", "Unit cost, £", "Materials or purchase cost, £", "Labour, £",
         "Value, £", "Location"]
LEDGER = ["Document", "Account", "Account in Access", "Name", "Type", "Date", "Due date", "Currency", "Value, £", "Value in currency"]


def day(x):
    x = "" if x in (None, "NULL") else x.strip()
    return f"{x[6:8]}/{x[4:6]}/{x[:4]}" if len(x) == 8 else x


def stock_sets(rows, lots, text, cats, owned, labour=None):
    """Both sides of the stock, lot by lot: the load file's line number is the lot's line number. `labour` = {product: labour each}:
    Access works it out but leaves it off the lot, so it goes on both sides as its own column."""
    lot = {r[6].strip(): r for r in lots}
    a, b = [], []
    for r in rows:
        x = lot.get(r[6])
        if x is None:
            raise SystemExit(f"stock line {r[6]} isn't in the Access extract")
        code, old = r[7], x[7].strip()
        kind = "Customer-owned" if code in owned else TYPE.get(cats.get(code, ""), "")
        q, v = num(x[9]), num(x[20])
        lab = q * (labour or {}).get(code, 0.0) if kind == "Made" else 0.0
        a.append([int(r[6]), code, old, text.get(code, ""), kind, q, (v + lab) / q if q else 0, v, lab, v + lab, x[17].strip() or "(none)"])
        q = num(r[9])
        v = q * num(r[12])
        b.append([int(r[6]), code, old, text.get(code, ""), kind, q, num(r[12]), v - lab, lab, v, r[17]])
    return a, b


def ledger_sets(rows, items, kind):
    """Sales documents are the Access reference; purchases the audit number. A repeated reference has -2, -3 in the load file, so
    there the account and amount say which is which."""
    a, who, docs = [], {}, {}
    for r in rows:
        docs.setdefault((r[1].split("-")[0], r[2], round(num(r[7]), 2)), []).append(r[1])
    many = {k for k, n in Counter(r[4].strip() for r in items).items() if n > 1} if kind == "AGEDDR" else set()
    for r in items:
        doc = r[4 if kind == "AGEDDR" else 5].strip()
        if doc in many:
            left = docs.get((doc.split("-")[0], r[1].strip(), round(num(r[10]), 2)))
            doc = left.pop(0) if left else doc
        t, ccy = r[3].strip(), r[8].strip()
        ccy = "GBP" if ccy in ("£", "\ufffd", "") or ord(ccy[0]) > 127 else ccy
        s, gbp = ACCESS[kind][t], num(r[10])
        who[doc] = (r[0].strip(), r[2].strip())
        a.append([doc, r[1].strip(), r[0].strip(), r[2].strip(), KIND[t], day(r[6]), day(r[7]), ccy, s * gbp,
                  s * (gbp if ccy == "GBP" else num(r[9]))])
    b = []
    for r in rows:
        s, w = OURS[kind][r[0]], who.get(r[1], ("", ""))
        b.append([r[1], r[2], w[0], w[1], KIND[r[0]], day(r[9]), day(r[11]), r[6], s * num(r[7]), s * num(r[8])])
    order = lambda r: (r[1], r[0])                                                                            # noqa: E731
    return sorted(a, key=order), sorted(b, key=order)


def check(name, a, b, same):
    """-> how many lines differ, by column. `same` = columns that must agree."""
    for side, rows in (("Access", a), ("Sage X3", b)):
        twice = [k for k, n in Counter(r[0] for r in rows).items() if n > 1]
        if twice:
            raise SystemExit(f"{name}: {side} has {twice[0]} twice")
    x, y = {r[0]: r for r in a}, {r[0]: r for r in b}
    if set(x) != set(y):
        raise SystemExit(f"{name}: in one set only: {sorted(map(str, set(x) ^ set(y)))[:5]}")
    bad = Counter()
    for k in x:
        for i in same:
            p, q = x[k][i], y[k][i]
            if p == "" and i == 6 and q == y[k][5]:            # no due date in Access (payments, credits): Sage X3 gets the item's own
                continue
            if abs(p - q) >= 0.005 if isinstance(p, float) else p != q:
                bad[i] += 1
    return bad


def write(path, about, tabs):
    wb = Workbook()
    ws = wb.active
    ws.title = "Read me"
    for x in about:
        ws.append([x])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    ws.append(["Tab", "Lines", "Value, £"])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for name, head, rows, money in tabs:
        ws.append([name, len(rows), round(sum(r[head.index("Value, £")] for r in rows), 2)])
        ws.cell(ws.max_row, 2).number_format, ws.cell(ws.max_row, 3).number_format = "#,##0", MONEY
        s = wb.create_sheet(name)
        s.append(head)
        for c in s[1]:
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEAD, Alignment(wrap_text=True)
        for r in rows:
            s.append(r)
        for i, h in enumerate(head):
            col = s.cell(1, i + 1).column_letter
            s.column_dimensions[col].width = {"Name": 42, "Description": 58, "Product": 24, "Product in Access": 24}.get(h, 16)
            if h in money:
                for (c,) in s.iter_rows(min_row=2, min_col=i + 1, max_col=i + 1):
                    c.number_format = MONEY
        s.freeze_panes, s.auto_filter.ref = "B2", s.dimensions
    for c, w in zip("ABC", (24, 12, 20)):
        ws.column_dimensions[c].width = w
    wb.save(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for x in ("--extract", "--out", "--products", "--categories", "--customer-owned", "--to"):
        ap.add_argument(x, required=True)
    ap.add_argument("--costs", help="the cost file: labour on made products, shown on both sides")
    ap.add_argument("--access-note", action="append", default=[], help="a line for the Access file's Read me tab")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rebuild"))
    from common import product_code                                                                    # noqa: E402
    g = grids(a.extract)
    at = next(r[1] for r in g["CHECK"] if r[0] == "as at")
    at = f"{at[11:16]} on {int(at[8:10])} {month_name[int(at[5:7])]} {at[:4]}"
    text = {product_code(r[0]): (r[14] or r[4] or r[2]).strip() for r in grids(a.products)["ITEM"]}
    sets = {"Stock": stock_sets(one(a.out, "YA004SMR"), g["SMR"], text, {r[1]: r[0] for r in load(a.categories)},
                                owned_codes(a.customer_owned), {r[2]: num(r[10]) for r in load(a.costs)} if a.costs else None),
            "Sales ledger": ledger_sets(one(a.out, "YA004BICY"), g["AGEDDR"], "AGEDDR"),
            "Purchase ledger": ledger_sets(one(a.out, "YA004BISY"), g["AGEDCR"], "AGEDCR")}
    fails = 0
    for name, (x, y) in sets.items():
        bad = check(name, x, y, (1, 2, 5, 8) if name == "Stock" else range(1, 10))
        head = STOCK if name == "Stock" else LEDGER
        fails += bool(bad)
        v = head.index("Value, £")
        print(f"{name}: {len(x)} lines each, £{sum(r[v] for r in x):,.2f} in Access, £{sum(r[v] for r in y):,.2f} in Sage X3, "
              + ("every line agrees" if not bad else ", ".join(f"{head[i]} differs on {n}" for i, n in bad.items())))
    to = Path(a.to)
    to.mkdir(parents=True, exist_ok=True)
    match = ("Match the two files on the first column of each tab: 'Line' for stock, 'Document' for the ledgers. "
             "Both files have the same tabs, headings and lines.")
    minus = "On the ledgers, a minus is money the other way: a credit note, or a payment not yet matched to an invoice."
    for i, name, about in (
            (0, "1_Access_figures.xlsx", ["Access: closing position", f"Taken from Access at {at}, after month end.",
                                         "Stock is what's in the bins, at what was paid for each batch. Location is the Access bin.", *a.access_note]),
            (1, "2_Sage_X3_figures.xlsx", ["Sage X3: opening position", f"What will be loaded, dated 31 December. Built from Access at {at}.",
                                          "Stock is at standard cost, with labour on made products. Location is the Sage X3 location.",
                                          "Payments and credit notes have no due date in Access. Sage X3 needs one, so it's the item's own date."])):
        write(to / name, about + [match, minus],
              [(n, STOCK if n == "Stock" else LEDGER, s[i], ("Quantity", "Unit cost, £", "Materials or purchase cost, £", "Labour, £", "Value, £", "Value in currency"))
               for n, s in sets.items()])
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
