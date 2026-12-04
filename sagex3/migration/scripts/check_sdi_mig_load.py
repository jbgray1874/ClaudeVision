"""What actually went into SDI Mig, checked line by line against the files we sent (4 Dec). Read-only.

    python check_sdi_mig_load.py <run out folder> <SDI Mig pull folder> [--xout <xlsx>]

James (4 Dec): "we can check ourselves in Sage what went in?" Yes: the portal's read-only X3 link pulls SDI Mig's
own data (x3_api.py pull ... --env mig, server window). This compares that pull with the load files in the run's out
folder (the five sent to Acuity) and writes SDI_Mig_load_check_<date>.xlsx:

  Summary            per file: lines sent, lines in SDI Mig, matched, matched with a difference, sent but not in
                     SDI Mig (rejected, or loaded under another code), in SDI Mig but not sent (left from an earlier
                     run, or keyed by hand); values by currency, sent vs SDI Mig
  Sales orders       every line that isn't an exact match (customer, product, quantity, price, line, order date)
  Purchase orders    the same (supplier, product, quantity, price, line, order date)
  Works orders       the same (product, quantity, end date)
  Debtors            only if SDI Mig's sales invoices hold the open items (types MINV / MCRN / MREC ...); otherwise
                     the Summary says the open items need their own data set (found with  x3_api.py schema)
  Accounts           customers / suppliers in the files that SDI Mig doesn't hold (their lines can't load)
  Stock              what SDI Mig holds (nothing was loaded this time; anything there is left from an earlier run)

X3 numbers orders itself, so lines are matched on their content: the exact key first, then without the line number
and dates, then on account and product only (reported as a difference). The pull's field names are the ones in
x3_api.py (LEAN), none guessed; a column the pull hasn't got is left out of the key and the Summary says so.
Codes only, no names, but balances and orders: the workbook stays with the run (private).
"""
import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).parent))
from expected_totals import HEAD, MONEY, SIGN, TOTAL, data_rows, find, num  # noqa: E402

LEVELS = ("exact", "line number / date differ", "quantity / price differ")


def load(pull, name):
    """A data set from the pull folder: <name>.json (a list of rows) or <name>.csv. None if it isn't there."""
    j, c = pull / f"{name}.json", pull / f"{name}.csv"
    if j.exists():
        rows = json.loads(j.read_text(encoding="utf-8-sig"))
        return rows if isinstance(rows, list) else rows.get("rows", [])
    if c.exists():
        with open(c, encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))
    return None


def code(x):
    return str(x or "").strip().upper()


def day(x):
    """20261202 / 2026-12-02 / 2026-12-02T00:00:00 -> 20261202"""
    s = str(x or "").replace("-", "")[:8]
    return s if s.isdigit() else ""


def q(x):
    return round(num(x), 4)


def first(r, *names):
    for n in names:
        if n in r and r[n] not in (None, ""):
            return r[n]
    return ""


def match(sent, held, keys):
    """Greedy one-to-one match, most exact key first. -> pairs [(i, j, level)], sent-only [i], SDI Mig-only [j]"""
    left_s, left_h, pairs = list(range(len(sent))), list(range(len(held))), []
    for level, key in enumerate(keys):
        idx = defaultdict(list)
        for j in left_h:
            idx[key(held[j])].append(j)
        still = []
        for i in left_s:
            b = idx.get(key(sent[i]))
            if b:
                pairs.append((i, b.pop(0), level))
            else:
                still.append(i)
        used = {j for _, j, _ in pairs}
        left_s, left_h = still, [j for j in left_h if j not in used]
    return pairs, left_s, left_h


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", help="the run's out folder (the files sent)")
    ap.add_argument("pull", help="the SDI Mig pull folder (x3_api.py pull ... --env mig)")
    ap.add_argument("--xout", help="the workbook to write (default <out>/SDI_Mig_load_check_<today>.xlsx)")
    a = ap.parse_args()
    out, pull = Path(a.out), Path(a.pull)
    xout = Path(a.xout) if a.xout else out / f"SDI_Mig_load_check_{date.today():%Y-%m-%d}.xlsx"
    bold = Font(bold=True)

    wb = Workbook()
    sm = wb.active
    sm.title = "Summary"

    def head(ws, cols, widths):
        ws.append(cols)
        for i, w in enumerate(widths, 1):
            c = ws.cell(row=ws.max_row, column=i)
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEAD, Alignment(wrap_text=True)
            ws.column_dimensions[get_column_letter(i)].width = max(ws.column_dimensions[get_column_letter(i)].width or 0, w)

    def total_row(ws, n):
        for c in range(1, n + 1):
            ws.cell(row=ws.max_row, column=c).fill, ws.cell(row=ws.max_row, column=c).font = TOTAL, bold

    sm.append(["What went into SDI Mig - checked against the files sent"])
    sm["A1"].font = Font(bold=True, size=14)
    try:
        log = json.loads((pull / "api_log.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        log = {}
    at = f", pulled {log['at'].replace('T', ' ')}" if isinstance(log, dict) and log.get("at") else ""
    sm.append([f"SDI Mig read through the X3 API (read-only){at}. "
               "Lines are matched on content, because X3 gives orders its own numbers."])
    sm.append([])
    notes, console = [], []

    customers = {code(r.get("_id")): r for r in (load(pull, "customers") or [])}
    suppliers = {code(r.get("_id")): r for r in (load(pull, "suppliers") or [])}

    def area(title, sheet, sent, held, keys, cols, row_of, value_label="Value by currency (qty x price)"):
        """One file: match, the summary block, and a sheet of every line that isn't an exact match."""
        pairs, s_only, h_only = match(sent, held, keys)
        lv = Counter(level for _, _, level in pairs)
        head(sm, [title, "Lines", "", ""], [62, 12, 18, 18])
        for label, n in (("Sent in the file", len(sent)), ("In SDI Mig", len(held)),
                         ("Matched exactly", lv[0]), (f"Matched, {LEVELS[1]}", lv[1]),
                         (f"Matched, {LEVELS[2]}", lv[2]),
                         ("Sent but NOT in SDI Mig (rejected, or loaded under another code)", len(s_only)),
                         ("In SDI Mig but NOT sent (left from an earlier run, or keyed by hand)", len(h_only))):
            sm.append([label, n])
        val = defaultdict(lambda: [0.0, 0.0])
        for r in sent:
            val[r["ccy"] or "?"][0] += r["value"]
        for r in held:
            val[r["ccy"] or "(currency not in the pull)"][1] += r["value"]
        if any(v[0] or v[1] for v in val.values()):
            sm.append([value_label, "", "Sent", "In SDI Mig"])
            for ccy in sorted(val):
                sm.append([f"  {ccy}", "", round(val[ccy][0], 2), round(val[ccy][1], 2)])
                for c in (3, 4):
                    sm.cell(row=sm.max_row, column=c).number_format = MONEY
        total_row(sm, 4)
        sm.append([])
        ws = wb.create_sheet(sheet)
        head(ws, ["Result"] + [c for c, _ in cols], [34] + [w for _, w in cols])
        for i, j, level in sorted(pairs, key=lambda p: (-p[2], p[0])):
            if level:
                ws.append([f"Matched, {LEVELS[level]}"] + row_of(sent[i], held[j]))
        for i in s_only:
            ws.append(["Sent, not in SDI Mig"] + row_of(sent[i], None))
        for j in h_only:
            ws.append(["In SDI Mig, not sent"] + row_of(None, held[j]))
        ws.freeze_panes = "A2"
        console.append(f"{title}: sent {len(sent)}, in SDI Mig {len(held)}, matched {len(pairs)} "
                       f"({lv[0]} exact), not in SDI Mig {len(s_only)}, not sent {len(h_only)}")
        return pairs, s_only, h_only

    def g(r, k):
        return r[k] if r else ""

    # ---- sales order lines
    so_file = find(out, "YA004SOHPJ")
    so_pull = load(pull, "so_lines")
    if so_file and so_pull is not None:
        sent = [dict(acc=code(r[3]), date=day(r[4]), ref=str(r[6] or ""), ccy=code(r[11]), line=str(r[15] or ""),
                     product=code(r[16]), qty=q(r[19]), price=q(r[20]), value=num(r[19]) * num(r[20]), order="")
                for r in data_rows(so_file, "Data with Headings", 3)]
        held = []
        for r in so_pull:
            acc = code(first(r, "soldToCustomer._id", "soldToCustomer.code"))
            ccy = code(first(r, "salesOrder.currency.code", "currency.code")) or code((customers.get(acc) or {}).get("currency.code"))
            held.append(dict(acc=acc, date=day(r.get("orderDate")), ref=str(first(r, "salesOrder.customerOrderReference")),
                             ccy=ccy, line=str(r.get("lineNumber") or ""), product=code(r.get("product.code")),
                             qty=q(r.get("quantityInSalesUnitOrdered")), price=q(r.get("grossPrice")),
                             value=num(r.get("quantityInSalesUnitOrdered")) * num(r.get("grossPrice")),
                             order=str(first(r, "salesOrder.id")), status=str(r.get("lineStatus") or ""),
                             delivered=q(r.get("quantityInSalesUnitDelivered"))))
        if so_pull and "grossPrice" not in so_pull[0]:
            notes.append("Sales order lines: the pull has no price (grossPrice), so values in SDI Mig show 0 and "
                         "lines match without the price.")
        area("Sales order lines (YA004SOHPJ)", "Sales orders", sent, held,
             [lambda r: (r["acc"], r["product"], r["qty"], r["price"], r["line"], r["date"]),
              lambda r: (r["acc"], r["product"], r["qty"], r["price"]),
              lambda r: (r["acc"], r["product"])],
             [("Customer", 11), ("Product", 20), ("Line sent", 9), ("Line in SDI Mig", 9), ("SDI Mig order", 16),
              ("Order date sent", 11), ("Order date in SDI Mig", 11), ("Qty sent", 10), ("Qty in SDI Mig", 10),
              ("Price sent", 11), ("Price in SDI Mig", 11), ("Currency", 8), ("Customer ref sent", 18),
              ("Status in SDI Mig", 12)],
             lambda s, h: [g(s or h, "acc"), g(s or h, "product"), g(s, "line"), g(h, "line"), g(h, "order"),
                           g(s, "date"), g(h, "date"), g(s, "qty"), g(h, "qty"), g(s, "price"), g(h, "price"),
                           g(s or h, "ccy"), g(s, "ref"), g(h, "status")])
    else:
        notes.append("Sales order lines: " + ("no YA004SOHPJ in the out folder" if not so_file else "no so_lines in the pull"))

    # ---- purchase order lines
    po_file = find(out, "YA004POH")
    po_pull = load(pull, "po_lines")
    if po_file and po_pull is not None:
        sent = [dict(acc=code(r[3]), ccy=code(r[4]), date=day(r[2]), line=str(r[6] or ""), product=code(r[7]),
                     qty=q(r[11]), due=day(r[12]), price=q(r[13]), value=num(r[11]) * num(r[13]), order="")
                for r in data_rows(po_file, "Data with Headings", 3)]
        held = [dict(acc=code(first(r, "orderFromSupplier._id", "orderFromSupplier.code")),
                     ccy=code(first(r, "currency.code")), date=day(r.get("orderDate")), line=str(r.get("lineNumber") or ""),
                     product=code(r.get("product.code")), qty=q(r.get("quantityInPurchaseUnitOrdered")),
                     due=day(r.get("expectedReceiptDate")), price=q(r.get("grossPrice")),
                     value=num(r.get("quantityInPurchaseUnitOrdered")) * num(r.get("grossPrice")),
                     order=str(first(r, "purchaseOrder.id")), status=str(r.get("lineStatus") or ""))
                for r in po_pull]
        area("Purchase order lines (YA004POH)", "Purchase orders", sent, held,
             [lambda r: (r["acc"], r["product"], r["qty"], r["price"], r["line"], r["date"]),
              lambda r: (r["acc"], r["product"], r["qty"], r["price"]),
              lambda r: (r["acc"], r["product"])],
             [("Supplier", 11), ("Product", 20), ("Line sent", 9), ("Line in SDI Mig", 9), ("SDI Mig order", 16),
              ("Order date sent", 11), ("Order date in SDI Mig", 11), ("Due sent", 11), ("Due in SDI Mig", 11),
              ("Qty sent", 10), ("Qty in SDI Mig", 10), ("Price sent", 11), ("Price in SDI Mig", 11), ("Currency", 8),
              ("Status in SDI Mig", 12)],
             lambda s, h: [g(s or h, "acc"), g(s or h, "product"), g(s, "line"), g(h, "line"), g(h, "order"),
                           g(s, "date"), g(h, "date"), g(s, "due"), g(h, "due"), g(s, "qty"), g(h, "qty"),
                           g(s, "price"), g(h, "price"), g(s or h, "ccy"), g(h, "status")])
    else:
        notes.append("Purchase order lines: " + ("no YA004POH in the out folder" if not po_file else "no po_lines in the pull"))

    # ---- works orders (the product line of each; the header if the product lines weren't pulled)
    mfg_file = find(out, "YA004MFG")
    wo_lines, wo_heads = load(pull, "wo_products"), load(pull, "works_orders")
    if mfg_file and (wo_lines is not None or wo_heads is not None):
        sent = [dict(product=code(r[2]), start=day(r[3]), end=day(r[4]), qty=q(r[5]), value=0.0, ccy="", order="")
                for r in data_rows(mfg_file, "Data With Headings", 3)]
        if wo_lines is not None:
            held = [dict(product=code(r.get("product.code")), start=day(r.get("startDate")), end=day(r.get("endDate")),
                         qty=q(r.get("expectedQuantity")), value=0.0, ccy="", order=str(first(r, "workOrder.number")),
                         status=str(first(r, "workOrderStatus", "lineStatus")))
                    for r in wo_lines]
            keys = [lambda r: (r["product"], r["qty"], r["end"]), lambda r: (r["product"], r["qty"]),
                    lambda r: (r["product"],)]
        else:
            held = [dict(product="", start=day(r.get("startDate")), end=day(r.get("endDate")),
                         qty=q(r.get("plannedQuantity")), value=0.0, ccy="", order=str(r.get("number") or ""),
                         status=str(r.get("orderStatus") or "")) for r in wo_heads]
            keys = [lambda r: (r["qty"], r["start"], r["end"]), lambda r: (r["qty"], r["end"]), lambda r: (r["qty"],)]
            notes.append("Works orders: matched on the headers only (wo_products wasn't pulled), so not by product.")
        area("Works orders (YA004MFG)", "Works orders", sent, held, keys,
             [("Product", 20), ("SDI Mig works order", 16), ("Start sent", 11), ("Start in SDI Mig", 11),
              ("End sent", 11), ("End in SDI Mig", 11), ("Qty sent", 10), ("Qty in SDI Mig", 10), ("Status", 12)],
             lambda s, h: [g(s or h, "product"), g(h, "order"), g(s, "start"), g(h, "start"), g(s, "end"),
                           g(h, "end"), g(s, "qty"), g(h, "qty"), g(h, "status")])
        head(sm, ["Works orders: quantity to make", "", "Sent", "In SDI Mig"], [62, 12, 18, 18])
        sm.append(["Total quantity", "", round(sum(r["qty"] for r in sent), 2), round(sum(r["qty"] for r in held), 2)])
        total_row(sm, 4)
        sm.append([])
    else:
        notes.append("Works orders: " + ("no YA004MFG in the out folder" if not mfg_file else "no wo_products / works_orders in the pull"))

    # ---- debtors: only if SDI Mig's sales invoices hold the migrated open items
    bicy = find(out, "YA004BICY")
    inv = load(pull, "sales_invoices")
    types_held = Counter(code(r.get("invoiceType.code")) for r in (inv or []))
    if bicy and inv and any(t in SIGN["debtors"] for t in types_held):
        sent = []
        for r in data_rows(bicy, "Data with Headings", 2):
            t = code(r[0])
            sent.append(dict(type=t, doc=str(r[1] or ""), acc=code(r[2]), ccy=code(r[6]) or "GBP", gbp=round(num(r[7]), 2),
                             amt=round(num(r[8]), 2), date=day(r[9]), src=str(r[13] or ""),
                             value=SIGN["debtors"].get(t, 1) * num(r[7]), id=""))
        held = []
        for r in inv:
            t = code(r.get("invoiceType.code"))
            if t not in SIGN["debtors"]:
                continue
            gbp = abs(num(r.get("totalAmountExcludingTaxInCompanyCurrency")))
            held.append(dict(type=t, doc=str(r.get("customerSourceDocument") or ""),
                             acc=code(first(r, "billToCustomer._id", "soldToCustomer._id")), ccy=code(r.get("currency.code")),
                             gbp=round(gbp, 2), amt=round(abs(num(r.get("totalAmountExcludingTax"))), 2),
                             date=day(r.get("invoiceDate")), src="", value=SIGN["debtors"][t] * gbp, id=str(r.get("id") or ""),
                             status=str(r.get("status") or "")))
        area("Debtors: open items (YA004BICY) - from SDI Mig's sales invoices", "Debtors", sent, held,
             [lambda r: (r["type"], r["acc"], r["amt"], r["date"]), lambda r: (r["type"], r["acc"], r["amt"]),
              lambda r: (r["acc"], r["amt"])],
             [("Customer", 11), ("Type sent", 8), ("Type in SDI Mig", 8), ("Document sent", 14), ("SDI Mig document", 18),
              ("Date sent", 11), ("Date in SDI Mig", 11), ("Currency", 8), ("Amount sent", 13), ("Amount in SDI Mig", 13),
              ("GBP sent", 13), ("GBP in SDI Mig", 13)],
             lambda s, h: [g(s or h, "acc"), g(s, "type"), g(h, "type"), g(s, "doc"), g(h, "id"), g(s, "date"),
                           g(h, "date"), g(s or h, "ccy"), g(s, "amt"), g(h, "amt"), g(s, "gbp"), g(h, "gbp")],
             "Net GBP by currency (credits negative)")
    else:
        there = ", ".join(f"{t or 'blank'} {n}" for t, n in types_held.most_common(8))
        why = ("sales_invoices wasn't pulled" if inv is None else
               "SDI Mig's sales invoices hold no MINV / MCRN items" + (f" (types there: {there})" if there else ""))
        notes.append(f"Debtors and creditors (open items): {why}. The migrated open items need their own data set: "
                     "find the X3 node with  x3_api.py schema  (read-only, no data), then it is added here. "
                     "Field names are never guessed.")

    # ---- accounts in the files that SDI Mig doesn't hold
    ws = wb.create_sheet("Accounts")
    head(ws, ["Account", "Kind", "In which file", "Lines / items", "GBP (ledgers) / value (orders)"], [12, 10, 16, 12, 18])
    missing = 0
    for stem, kind, i_acc, first_row, sheet, held in (("YA004BICY", "customer", 2, 2, "Data with Headings", customers),
                                                      ("YA004SOHPJ", "customer", 3, 3, "Data with Headings", customers),
                                                      ("YA004BISY", "supplier", 2, 2, "Data with Headings", suppliers),
                                                      ("YA004POH", "supplier", 3, 3, "Data with Headings", suppliers)):
        p = find(out, stem)
        if not p or not held:
            continue
        cnt, val = Counter(), defaultdict(float)
        for r in data_rows(p, sheet, first_row):
            acc = code(r[i_acc])
            if acc not in held:
                cnt[acc] += 1
                val[acc] += num(r[7]) if stem in ("YA004BICY", "YA004BISY") else (
                    num(r[19]) * num(r[20]) if stem == "YA004SOHPJ" else num(r[11]) * num(r[13]))
        for acc in sorted(cnt):
            ws.append([acc, kind, stem, cnt[acc], round(val[acc], 2)])
            ws.cell(row=ws.max_row, column=5).number_format = MONEY
            missing += 1
    if not customers or not suppliers:
        notes.append("Accounts: " + ", ".join(k for k, v in (("customers", customers), ("suppliers", suppliers)) if not v)
                     + " not pulled, so not checked.")
    head(sm, ["Accounts in the files that SDI Mig doesn't hold", "", "", ""], [62, 12, 18, 18])
    sm.append(["Account / file pairs (see Accounts)", missing])
    total_row(sm, 4)
    sm.append([])

    # ---- stock (none loaded this time)
    stock = load(pull, "stock")
    if stock is not None:
        ws = wb.create_sheet("Stock")
        head(ws, ["Site", "Lots / rows", "Quantity (stock unit)"], [10, 12, 18])
        by = defaultdict(lambda: [0, 0.0])
        for r in stock:
            s = code(r.get("stockSite.code")) or "?"
            by[s][0] += 1
            by[s][1] += num(r.get("quantityInStockUnit"))
        for s in sorted(by):
            ws.append([s, by[s][0], round(by[s][1], 2)])
        head(sm, ["Opening stock (YA004SMR, not loaded this time)", "Rows", "", ""], [62, 12, 18, 18])
        sm.append(["Stock rows SDI Mig holds (should be none until the stock file loads)", len(stock)])
        total_row(sm, 4)
        sm.append([])
        console.append(f"Stock: {len(stock)} rows in SDI Mig")

    if notes:
        head(sm, ["Notes", "", "", ""], [62, 12, 18, 18])
        for n in notes:
            sm.append([n])
            sm.cell(row=sm.max_row, column=1).alignment = Alignment(wrap_text=True, vertical="top")
    sm.column_dimensions["A"].width = 90
    wb.save(xout)
    print("\n".join(console + notes))
    print(xout)


if __name__ == "__main__":
    main()
