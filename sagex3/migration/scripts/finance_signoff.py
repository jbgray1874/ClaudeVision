"""One page for Finance to sign: what the load files hold against what Access holds (1 Jan 2027, go-live).

    python finance_signoff.py --extract <run>/extract/extract_transactions.txt --out <run>/out --xlsx <file>
                              [--po <final YA004POH file>] [--products <extract_products.txt>] [--gap 10000]

Acuity load stock, purchase orders and both ledgers only once Finance sign them off. This reads the finished load files
and the raw Access extract and works each total out separately, so a fault in the build shows as a difference:
  ledgers          our file by document type and currency against Access's own aged lists (AGEDDR / AGEDCR)
  purchase orders  quantity x price by currency; a credit loads at 0, and is listed
  stock            lots and quantities line by line; value at the standard costs, with Access's lot value beside it
Exit code 1 if any count, quantity or ledger balance differs. Read-only. The workbook holds names and balances: it
stays with the run, never in git.
"""
import argparse
from calendar import month_name
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

MONEY = '#,##0.00;[Red]-#,##0.00;0.00'
HEAD, WARN = PatternFill("solid", fgColor="1F2937"), PatternFill("solid", fgColor="FDE9D9")
OURS = {"AGEDDR": {"MINV": 1, "MJDT": 1, "MCRN": -1, "MREC": -1, "MJCT": -1},
        "AGEDCR": {"MINV": 1, "MJCT": 1, "MCRN": -1, "MPAY": -1, "MJDT": -1}}
ACCESS = {"AGEDDR": {"INV": 1, "ADR": 1, "CRN": -1, "PAY": -1, "ADC": -1},
          "AGEDCR": {"INV": 1, "ADC": 1, "CRN": -1, "PAY": -1, "ADR": -1}}


def num(v):
    return float(v) if v not in ("", "NULL", None) else 0.0


def load(path):
    return [x.split(";") for x in Path(path).read_bytes().decode("cp850").split("\r\n") if x]


def grids(path):
    g = defaultdict(list)
    for x in Path(path).read_bytes().decode("utf-8-sig", "replace").replace("\r", "").split("\n"):
        r = x.split("\t")
        if len(r) > 1:
            g[r[0]].append(r[1:])
    return g


def owned_codes(path):
    return {r.split(",")[0].strip() for r in Path(path).read_text(encoding="utf-8-sig").splitlines()[1:]}


def one(out, stem):
    f = sorted(Path(out).glob(f"{stem}*.txt"))
    if len(f) != 1:
        raise SystemExit(f"{stem}: expected one load file in {out}, found {len(f)}")
    return load(f[0])


def ledger(rows, access, kind):
    """-> per currency [our lines, Access lines, ours GBP, Access GBP, ours in currency, Access in currency], per account"""
    cur, acc = defaultdict(lambda: [0, 0, 0.0, 0.0, 0.0, 0.0]), {}
    for r in rows:
        s = OURS[kind][r[0]]
        c = cur[r[6]]
        c[0] += 1
        c[2] += s * num(r[7])
        c[4] += s * num(r[8])
        a = acc.setdefault(r[2], ["", 0, 0.0, 0.0])
        a[1] += 1
        a[2] += s * num(r[7])
    for r in access:
        s, ccy = ACCESS[kind][r[3].strip()], r[8].strip()
        ccy = "GBP" if ccy in ("£", "\ufffd", "") or ord(ccy[0]) > 127 else ccy
        c = cur[ccy]
        c[1] += 1
        c[3] += s * num(r[10])
        c[5] += s * (num(r[9]) if ccy != "GBP" else num(r[10]))
        a = acc.setdefault(r[1].strip(), ["", 0, 0.0, 0.0])
        a[0] = a[0] or r[2].strip()
        a[3] += s * num(r[10])
    return dict(cur), acc


def stock(rows, access):
    """-> totals, per product [qty, our value, Access lot value], lines whose quantity differs"""
    if len(rows) != len(access):
        raise SystemExit(f"stock: {len(rows)} lines in the file, {len(access)} lots in Access")
    bad, by = [], defaultdict(lambda: [0.0, 0.0, 0.0])
    for a, b in zip(rows, access):
        if abs(num(a[9]) - num(b[9])) > 1e-6:
            bad.append((a[4], a[9], b[9]))
        x = by[a[4]]
        x[0] += num(a[9])
        x[1] += num(a[9]) * num(a[12])
        x[2] += num(b[20])
    return by, bad


def bridge(rows, access, cats, costs, owned):
    """Access's stock value to ours, in steps an auditor can follow. Each lot counts once. -> [step, products, £]"""
    step = {k: [set(), 0.0] for k in ("labour", "FGML", "FGSL", "RAWML", "owned")}
    paid = ours = 0.0
    for a, b in zip(rows, access):
        code, v, p = a[7], num(a[9]) * num(a[12]), num(b[20])
        paid, ours = paid + p, ours + v
        if code not in cats:
            raise SystemExit(f"stock reconciliation: {code} isn't in the product file")
        kind = "owned" if code in owned else cats[code]
        if kind not in step:
            raise SystemExit(f"stock reconciliation: {code} is {kind}, which has no step")
        lab = num(a[9]) * costs.get(code, 0.0) if kind == "FGML" else 0.0
        if lab:
            step["labour"][0].add(code)
            step["labour"][1] += lab
        step[kind][0].add(code)
        step[kind][1] += v - p - lab
    if abs(paid + sum(x[1] for x in step.values()) - ours) >= 0.01:
        raise SystemExit("stock reconciliation: the steps don't add up")
    return paid, {k: (len(x[0]), x[1]) for k, x in step.items()}, ours


def purchase(rows, access):
    cur, credits = defaultdict(lambda: [0, 0, 0.0, 0.0]), []
    for r in rows:
        cur[r[5]][0] += 1
        cur[r[5]][2] += num(r[12]) * num(r[14])
    for r in access:
        ccy = r[4].strip()
        cur[ccy][1] += 1
        v = num(r[11]) * num(r[13])
        cur[ccy][3] += v
        if v < 0:
            credits.append((r[15], ccy, v))
    return dict(cur), credits


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for x in ("--extract", "--out", "--xlsx"):
        ap.add_argument(x, required=True)
    ap.add_argument("--po")
    ap.add_argument("--products")
    ap.add_argument("--gap", type=float, default=10000.0)
    ap.add_argument("--categories", help="ZSDIITM load file: adds the 'Stock reconciliation' tab (with --costs, --customer-owned)")
    ap.add_argument("--costs", help="YITC2 load file")
    ap.add_argument("--customer-owned", help="customer_owned.csv")
    ap.add_argument("--stock-account", default="139000", help="Access's stock nominal")
    ap.add_argument("--stock-balance", type=float, help="its closing balance, from Finance's trial balance")
    ap.add_argument("--maybe", help="an account Finance have yet to confirm as stock, e.g. '133000 Finished Goods=123.45'")
    ap.add_argument("--also", help="another account that counts as stock, e.g. '133000 Finished Goods=123.45'")
    ap.add_argument("--labour-note", default="Access works this out, but keeps it apart from stock. Sage X3 includes it in the cost of a made product")
    ap.add_argument("--stock-file", default="YA004SMR_SDI.txt", help="the name the stock load file goes out under")
    ap.add_argument("--left-out", action="append", default=[], metavar="PRODUCT", help="a service left out of stock: shown as its own step")
    ap.add_argument("--journal-note", help="leave the accounts off the stock tab: start at the bins, and say this about the journal")
    ap.add_argument("--also-note", default="", help="who says so, and what is still to confirm")
    ap.add_argument("--control", action="append", default=[], help="a ledger's control account on the trial balance, e.g. 'Sales ledger=123.45'")
    ap.add_argument("--note", action="append", default=[], help="a line under the journal on the 'Stock reconciliation' tab")
    ap.add_argument("--reconciled-by", default="", help="who agrees the figures to Access")
    ap.add_argument("--approver", action="append", default=[], help="who signs, one column each (Acuity, 1 Jan)")
    ap.add_argument("--review", action="store_true", help="says on the first tab that the final version is the one to sign")
    a = ap.parse_args(argv)
    g = grids(a.extract)
    asat = next(r[1] for r in g["CHECK"] if r[0] == "as at")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rebuild"))
    from common import product_code                                        # noqa: E402
    gone = [r for r in g["SMR"] if product_code(r[7]) in a.left_out]
    g["SMR"] = [r for r in g["SMR"] if product_code(r[7]) not in a.left_out]
    if {product_code(r[7]) for r in gone} != set(a.left_out):
        raise SystemExit("stock: --left-out names a product Access has no stock of")
    lost = sum(num(r[20]) for r in gone)
    table, fails = [], []                                    # area, currency, lines ours/Access, value ours/Access, note

    def row(area, unit, n1, n2, v1, v2, note="", must=True):
        table.append([area, unit, n1, n2, round(v1, 2), round(v2, 2), round(v1 - v2, 2), note])
        if n1 != n2 or (must and abs(v1 - v2) >= 0.01):
            fails.append(f"{area} {unit}: lines {n1} / {n2}, value {v1:,.2f} / {v2:,.2f}")

    people = {}
    for name, stem, kind in (("Sales ledger", "YA004BICY", "AGEDDR"), ("Purchase ledger", "YA004BISY", "AGEDCR")):
        cur, acc = ledger(one(a.out, stem), g[kind], kind)
        people[name] = acc
        for c in sorted(cur, key=lambda c: c != "GBP"):
            v = cur[c]
            note = "" if c == "GBP" else f"{v[4]:,.2f} {c} in our file, {v[5]:,.2f} {c} in Access"
            row(name, f"{c} accounts, in £", v[0], v[1], v[2], v[3], note)
            if c != "GBP" and abs(v[4] - v[5]) >= 0.01:
                fails.append(f"{name} {c}: {note}")
        row(name, "Total, in £", sum(v[0] for v in cur.values()), sum(v[1] for v in cur.values()),
            sum(v[2] for v in cur.values()), sum(v[3] for v in cur.values()), "Net of credits, receipts and payments")
    for x in a.control:
        name, v = x.split("=")
        ours = next(r[4] for r in table if r[0] == name and r[1].startswith("Total"))
        table.append([name, "Trial balance, in £", "", "", ours, float(v), round(ours - float(v), 2),
                      "Access column is the control account on the December trial balance"])
        if abs(ours - float(v)) >= 1:
            fails.append(f"{name}: the trial balance has {float(v):,.2f}, our file {ours:,.2f}")
    if a.po:
        cur, credits = purchase(load(a.po), g["POH"])
        for c in ("USD", "GBP", "EUR"):
            if c in cur:
                v, cr = cur[c], [x for x in credits if x[1] == c]
                note = "; ".join(f"Order {x[0]} is a credit of {-x[2]:,.2f}, which loads at 0" for x in cr)
                row("Purchase orders", c, v[0], v[1], v[2], v[3] - sum(x[2] for x in cr), note)
    by, bad = stock(one(a.out, "YA004SMR"), g["SMR"])
    if bad:
        fails.append(f"stock: {len(bad)} lines with another quantity, e.g. {bad[:3]}")
    n = len(g["SMR"])
    row("Stock", "Quantity", n, n, sum(v[0] for v in by.values()), sum(num(r[9]) for r in g["SMR"]))
    if a.stock_balance:
        books = a.stock_balance + (float(a.also.split("=")[1]) if a.also else 0)
        v = sum(x[1] for x in by.values())
        table.append(["Stock", "In the accounts, in £", "", "", round(v, 2), round(books, 2), round(v - books, 2),
                      f"Access column is {a.stock_account}" + (f" and {a.also.split('=')[0]}" if a.also else "") + " on the December trial balance"])
    if a.journal_note:                                       # Access works labour out but leaves it off the lot: put it on both sides
        made, own = {r[1] for r in load(a.categories) if r[0] == "FGML"}, owned_codes(a.customer_owned)
        each = {r[2]: num(r[10]) for r in load(a.costs)}
        for c, v in by.items():
            v[2] += v[0] * each.get(c, 0.0) if c in made and c not in own else 0.0
    row("Stock", "With labour, in £" if a.journal_note else "In the bins, in £", n, n, sum(v[1] for v in by.values()),
        sum(v[2] for v in by.values()), "Ours is at the standard costs (James Ryan). Access's is what each lot cost"
        + (", plus Access's own labour" if a.journal_note else ""), must=False)

    text = {}
    if a.products:
        for r in grids(a.products)["ITEM"]:
            text[product_code(r[0])] = (r[14] or r[4] or r[2]).strip()

    wb = Workbook()
    ws = wb.active
    ws.title = "Sign-off"
    ws.append(["Sage X3 go-live: figures to sign off"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([f"Everything is from Access at {asat[11:16]} on {int(asat[8:10])} {month_name[int(asat[5:7])]} {asat[:4]}."
               + (" This is for checking. The final version, after the last Access extract, is the one to sign." if a.review else "")])
    ws.append([])
    ws.append(["What", "", "Lines, our file", "Lines, Access", "Our file", "Access", "Difference", "Note"])
    top = ws.max_row
    for r in table:
        ws.append(r)
    for c in ws[top]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), HEAD
    for c in ws[top][2:7]:
        c.alignment = Alignment(horizontal="right")
    for r in ws.iter_rows(min_row=top + 1, max_row=ws.max_row):
        for c in r[2:4]:
            c.number_format = "#,##0"
        for c in r[4:7]:
            c.number_format = MONEY
        if str(r[1].value).startswith("Total"):
            for c in r:
                c.font = Font(bold=True)
        for c in r:
            c.alignment = Alignment(vertical="top")
        r[7].alignment = Alignment(wrap_text=True, vertical="top", indent=1)
    ws.append([])
    for x in ("Before you sign, please check:",
              "1. Nothing else will be posted in Access: no invoices, receipts, payments, stock bookings or orders. "
              "If anything is, we need to take the figures again.",
              "2. The ledger totals agree with your own aged debtors and aged creditors reports.",
              "3. You're happy with stock at the standard costs. The products that differ most from what was paid are at the top of "
              "the 'Stock to check' tab.",
              "4. Once signed, these become the figures Sage X3 is reconciled to."):
        ws.append([x])
    ws[f"A{ws.max_row - 4}"].font = Font(bold=True)
    ws.append([])
    who = ([f"Reconciled to Access by {a.reconciled_by}"] if a.reconciled_by else []) + [f"Approved by {x}" for x in a.approver]
    ws.append(["Signed off", "", *(who or ["Name", ""]), "Date and time"])
    for c in ws[ws.max_row]:
        c.font, c.alignment = Font(bold=True), Alignment(wrap_text=True, vertical="top")
    for x in ("Sales ledger", "Purchase ledger", "Purchase orders", "Stock"):
        ws.append([x])
    for col, w in zip("ABCDEFGH", (18, 20, 15, 15, 18, 18, 17, 58)):
        ws.column_dimensions[col].width = w
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    def tab(title, head, rows, money, widths):
        s = wb.create_sheet(title)
        s.append(head)
        for c in s[1]:
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEAD, Alignment(wrap_text=True)
        for r in rows:
            s.append(r)
        for r in s.iter_rows(min_row=2):
            for i in money:
                r[i].number_format = MONEY
        for i, w in enumerate(widths):
            s.column_dimensions["ABCDEFGHIJ"[i]].width = w
        s.freeze_panes = "A2"
        s.auto_filter.ref = s.dimensions
        return s

    if a.categories:
        cats = {r[1]: r[0] for r in load(a.categories)}
        costs = {r[2]: num(r[10]) for r in load(a.costs)}
        owned = owned_codes(a.customer_owned)
        paid, step, ours = bridge(one(a.out, "YA004SMR"), g["SMR"], cats, costs, owned)
        also = a.also.split("=") if a.also else None
        why = (a.also_note if also else
               f"Finance to confirm: {a.maybe.split('=')[0]} is £{float(a.maybe.split('=')[1]):,.2f}. If it's stock, enter it in the yellow box"
               if a.maybe else "Finance to enter, if there are any")
        books = a.stock_balance + float(also[1]) if a.stock_balance and also else None
        sums = lambda formula, v: round(v, 2) if books else formula       # plain values once both are known: other tools can read them  # noqa: E731
        if a.journal_note:
            out = [["Services, which Sage X3 can't hold as stock", len(a.left_out), round(-lost, 2), "Left out: " + ", ".join(a.left_out)]] if gone else []
            s = tab("Stock reconciliation", ["Step", "Products", "Value, £", "Why"], [
                ["Stock in Access's bins, at what was paid", "", round(paid + lost, 2), "What each lot cost. This leaves out nearly all labour"],
                *out,
                ["Labour on made products", step["labour"][0], round(step["labour"][1], 2), a.labour_note],
                ["Stock in Access, with labour", "", round(paid + step["labour"][1], 2), ""],
                ["Bought-in products at standard cost", step["FGSL"][0], round(step["FGSL"][1], 2), "Standard cost in place of the price paid"],
                ["Raw materials at standard cost", step["RAWML"][0], round(step["RAWML"][1], 2), "The same"],
                ["Materials in made products at standard cost", step["FGML"][0], round(step["FGML"][1], 2), "The same"],
                ["Customer-owned products with a price set", step["owned"][0], round(step["owned"][1], 2),
                 "Most are at £0. A few have a price set in Access"],
                ["Opening stock in Sage X3", "", round(ours, 2), a.stock_file],
                [],
                ["Difference to explain", "", round(ours - paid - step["labour"][1], 2), "Sage X3, less stock in Access with labour: the four steps above"],
                ["The journal in Access", "", "", a.journal_note],
                *[[x] for x in a.note]], (2,), (52, 11, 18, 88))
            for r in (2, *(x + len(out) for x in (4, 9, 11))):
                for c in s[r]:
                    c.font = Font(bold=True)
            s.auto_filter.ref = None
        else:
            s = tab("Stock reconciliation", ["Step", "Products", "Value, £", "Why"], [
                [f"Stock account ({a.stock_account}) at 31 December", "", a.stock_balance,
                 "From the December trial balance" if a.stock_balance else "Finance to enter, once December is closed"],
                [f"{also[0][7:]} ({also[0][:6]}) at 31 December" if also else "Other accounts that count as stock", "",
                 float(also[1]) if also else None, why],
                ["Stock in the accounts", "", sums('=IF(C2="","",ROUND(C2+C3,2))', books or 0), ""],
                ["In the accounts, but not in Access's bins", "", sums('=IF(C2="","",ROUND(C6-C4,2))', paid - (books or 0)), "Finance to explain"],
                ["Stock in Access's bins, at what was paid", "", round(paid, 2), "What each lot cost"],
                ["Labour on made products", step["labour"][0], round(step["labour"][1], 2),
                 "Sage X3 includes labour in the cost of a made product. Access's lot cost leaves nearly all of it out"],
                ["Bought-in products at standard cost", step["FGSL"][0], round(step["FGSL"][1], 2), "Standard cost in place of the price paid"],
                ["Raw materials at standard cost", step["RAWML"][0], round(step["RAWML"][1], 2), "The same"],
                ["Materials in made products at standard cost", step["FGML"][0], round(step["FGML"][1], 2), "The same"],
                ["Customer-owned products with a price set", step["owned"][0], round(step["owned"][1], 2),
                 "Most are at £0. A few have a price set in Access"],
                ["Opening stock in Sage X3", "", round(ours, 2), a.stock_file],
                [],
                ["Journal needed in Access", "", sums('=IF(C2="","",ROUND(C12-C4,2))', ours - (books or 0)),
                 "Opening stock in Sage X3, less stock in the accounts. A plus figure increases stock"],
                *[[x] for x in a.note]], (2,), (52, 11, 18, 88))
            s.auto_filter.ref = None
            for r in (4, 6, 12, 14):
                for c in s[r]:
                    c.font = Font(bold=True)
            for c in [x for x, v in (("C2", a.stock_balance), ("C3", a.also)) if not v]:
                s[c].fill = PatternFill("solid", fgColor="FFF59D")
        print(f"Stock reconciliation: {paid:,.2f} + " + " + ".join(f"{k} {v[1]:,.2f}" for k, v in step.items()) + f" = {ours:,.2f}")

    gaps = [[c, text.get(c, ""), round(v[0], 2), v[1] / v[0] if v[0] else 0, v[2] / v[0] if v[0] else 0,
             round(v[1], 2), round(v[2], 2), round(v[1] - v[2], 2)] for c, v in by.items() if abs(v[1] - v[2]) >= a.gap]
    gaps.sort(key=lambda r: -abs(r[7]))
    tab("Stock to check", ["Product", "Description", "Quantity", "Standard cost (our file)", "Cost each in Access, with labour" if a.journal_note else "Average paid (Access lots)",
                           "Value, our file", "Value in Access, with labour" if a.journal_note else "Value, Access lots", "Difference"], gaps, (2, 3, 4, 5, 6, 7),
        (20, 60, 13, 16, 16, 17, 17, 17))
    for name, acc in people.items():
        rows = sorted(([c, v[0], v[1], round(v[2], 2), round(v[3], 2), round(v[2] - v[3], 2)] for c, v in acc.items()),
                      key=lambda r: -abs(r[3]))
        fails += [f"{name} {r[0]}: {r[3]} / {r[4]}" for r in rows if abs(r[5]) >= 0.01]
        tab(name, ["Sage X3 account", "Name", "Items", "Our file, in £", "Access, in £", "Difference"], rows, (3, 4, 5),
            (17, 44, 9, 18, 18, 14))
    wb.save(a.xlsx)
    for r in table:
        print(" | ".join(f"{v:,.2f}" if isinstance(v, float) else str(v) for v in r))
    print(f"Products at least {a.gap:,.0f} apart: {len(gaps)}")
    for f in fails:
        print("DIFFERENCE  " + f)
    print("AGREES with Access" if not fails else f"{len(fails)} DIFFERENCES - not for sign-off")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
