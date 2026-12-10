"""Our files against what actually went into SDI Mig, file by file and line by line. Read-only.

    python check_sdi_mig_load.py <the set sent: folder or .zip> <SDI Mig pull folder> [--xout <xlsx>]

James (10 Dec): "The reconciliation we need is this - our files against what is loaded into Sage." The set is the
folder or zip sent to Acuity (sub-folders and the 0_ / 1_ ... prefixes are fine; a fix_first folder is left out, since
it wasn't loaded). The pull is SDI Mig's own data through the portal's read-only X3 link:

    x3_api.py pull customers suppliers ship_to_addresses products boms routes stock so_lines po_lines works_orders
                   wo_products supplier_invoices open_items --env mig                  (server window)

The workbook (SDI_Mig_load_check_<date>.xlsx):

  Summary            one row per file: rows sent, in SDI Mig exactly, in SDI Mig with a difference, sent but NOT in
                     SDI Mig, in SDI Mig but not sent; then the notes
  By file            the same per file, with values by currency, sent vs SDI Mig
  Customers / Delivery addresses / Suppliers   each account in the load-first files: there? currency, accounting
                     code, VAT number as loaded
  Products / BOMs / Routes   each product, BOM line and route operation in the files
  Stock              every stock line (product, location, status, quantity); Stock by product = totals that differ
  Sales orders / Purchase orders / Works orders   every line that isn't an exact match
  Debtors / Creditors  every open item that isn't an exact match (debtors from SDI Mig's open items, 10 Dec)
  Accounts           customers / suppliers the order and ledger files use that SDI Mig doesn't hold
  Products missing   products the files use that SDI Mig doesn't hold

X3 numbers orders itself, so lines are matched on their content: the exact key first, then looser keys, each reported
as a difference. The pull's field names are the ones in x3_api.py (LEAN), none guessed; a column the pull hasn't got is
left out and the notes say so. Codes only, no names, but balances and orders: the workbook stays private.
"""
import argparse
import csv
import json
import re
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).parent))
from expected_totals import HEAD, MONEY, SIGN, TOTAL, data_rows, num  # noqa: E402
from acccod import X3_NAME  # noqa: E402

LEVELS = ("exact", "line number / date differ", "quantity / price differ")
MASTER = ("exact", "a detail differs (see the columns)", "matched on the code only")


def find(out, stem, ext="xlsx"):
    """The file for an import template anywhere under the set: 7_YA004SOHPJ_guide... or YA004SOHPJ_... - the stem
    followed by _ (so YA004BPC doesn't take YA004BPCDL). Files in a fix_first folder weren't loaded, so not those."""
    pat = re.compile(rf"(^|_){re.escape(stem)}_", re.I)
    hits = sorted(p for p in out.rglob(f"*.{ext}") if pat.search(p.name) and "fix" not in str(p.parent).lower())
    return hits[0] if hits else None


def text_rows(path):
    """A semicolon import file as Acuity loads it -> rows of strings"""
    return [line.split(";") for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines() if line.strip()]


def flat(x):
    return re.sub(r"[^0-9A-Z]", "", str(x or "").upper())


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
    xout = Path(a.xout) if a.xout else (out.parent if out.is_file() else out) / f"SDI_Mig_load_check_{date.today():%Y-%m-%d}.xlsx"
    if out.is_file() and out.suffix.lower() == ".zip":
        tmp = Path(tempfile.mkdtemp(prefix="sent_"))
        with zipfile.ZipFile(out) as z:
            z.extractall(tmp)
        out = tmp
    bold = Font(bold=True)

    wb = Workbook()
    sm = wb.active
    sm.title = "By file"
    overview = []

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

    def area(title, sheet, sent, held, keys, cols, row_of, value_label="Value by currency (qty x price)", levels=LEVELS,
             only_sent=False):
        """One file: match, the summary block, and a sheet of every line that isn't an exact match. only_sent: SDI Mig
        also holds what earlier runs loaded (accounts, products), so what it holds beyond the file isn't listed."""
        pairs, s_only, h_only = match(sent, held, keys)
        if only_sent:
            h_only = []
        lv = Counter(level for _, _, level in pairs)
        overview.append([title, len(sent), lv[0], len(pairs) - lv[0], len(s_only),
                         "n/a - holds earlier loads too" if only_sent else len(h_only)])
        head(sm, [title, "Lines", "", ""], [62, 12, 18, 18])
        rows = [("Sent in the file", len(sent)), ("In SDI Mig" + (" (all, from every load)" if only_sent else ""), len(held)),
                ("Matched exactly", lv[0])]
        rows += [(f"Matched, {levels[k]}", lv[k]) for k in range(1, len(levels))]
        rows += [("Sent but NOT in SDI Mig (rejected, or loaded under another code)", len(s_only))]
        if not only_sent:
            rows += [("In SDI Mig but NOT sent (left from an earlier run, or keyed by hand)", len(h_only))]
        for label, n in rows:
            sm.append([label, n])
        val = defaultdict(lambda: [0.0, 0.0])
        for r in sent:
            val[r.get("ccy") or "?"][0] += r["value"]
        for r in held:
            val[r.get("ccy") or "(currency not in the pull)"][1] += r["value"]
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
                ws.append([f"Matched, {levels[level]}"] + row_of(sent[i], held[j]))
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

    # ---- master data: the load-first files (accounts and products the earlier runs held back). SDI Mig also holds
    #      every account and product earlier runs loaded, so only "is each one in the file there, as sent" is checked.
    products = {code(r.get("code")): r for r in (load(pull, "products") or [])}

    def acc_code(h):
        d = (h or {}).get("accountingCode.localizedDescription") or ""
        return X3_NAME.get(d, d)

    bpc = find(out, "YA004BPC")
    if bpc and customers:
        sent = list({code(r[1]): dict(acc=code(r[1]), ccy=code(r[9]), accc=code(r[16]), vat=flat(r[12]), value=0.0)
                     for r in reversed(data_rows(bpc, "Data with Headings", 3)) if code(r[1])}.values())  # a row per
        # address in the file: one per customer here (the first row's values)
        held = [dict(acc=k, ccy=code(h.get("currency.code")), accc=acc_code(h), vat=flat(h.get("europeanUnionVatNumber")),
                     value=0.0) for k, h in customers.items()]
        area("Customers (YA004BPC, load first) - one per customer; the file has a row per address", "Customers", sent, held,
             [lambda r: (r["acc"], r["ccy"], r["accc"], r["vat"]), lambda r: (r["acc"], r["ccy"]), lambda r: (r["acc"],)],
             [("Customer", 11), ("Currency sent", 9), ("Currency in SDI Mig", 9), ("Accounting code sent", 10),
              ("Accounting code in SDI Mig", 14), ("VAT no. sent", 18), ("VAT no. in SDI Mig", 18)],
             lambda s_, h: [g(s_ or h, "acc"), g(s_, "ccy"), g(h, "ccy"), g(s_, "accc"), g(h, "accc"), g(s_, "vat"),
                            g(h, "vat")], levels=MASTER, only_sent=True)
    else:
        notes.append("Customers: " + ("no YA004BPC in the set" if not bpc else "customers not pulled"))

    bpcdl = find(out, "YA004BPCDL")
    ship = load(pull, "ship_to_addresses")
    if bpcdl and ship is not None:
        sent = [dict(acc=code(r[0]), adr=code(r[1]), value=0.0) for r in data_rows(bpcdl, "Data with Headings", 3) if code(r[0])]
        held = [dict(acc=code(first(r, "customer._id", "customer.code")), adr=code(first(r, "shipToAddress.code", "code")),
                     value=0.0) for r in ship]
        area("Delivery addresses (YA004BPCDL, load first)", "Delivery addresses", sent, held,
             [lambda r: (r["acc"], r["adr"]), lambda r: (r["acc"],)],
             [("Customer", 11), ("Address sent", 10), ("Address in SDI Mig", 10)],
             lambda s_, h: [g(s_ or h, "acc"), g(s_, "adr"), g(h, "adr")],
             levels=("exact", "customer there, another address code"), only_sent=True)
    else:
        notes.append("Delivery addresses: " + ("no YA004BPCDL in the set" if not bpcdl else "ship_to_addresses not pulled"))

    bps = find(out, "YA004BPS")
    if bps and suppliers:
        sent = list({code(r[1]): dict(acc=code(r[1]), cry=code(r[3]), ccy=code(r[4]), vat=flat(r[6]), value=0.0)
                     for r in reversed(data_rows(bps, "Data with Headings", 3)) if code(r[1])}.values())
        held = [dict(acc=k, cry=code(h.get("country.code")), ccy=code(h.get("currency.code")),
                     vat=flat(h.get("europeanUnionVatNumber")), accc=acc_code(h), value=0.0) for k, h in suppliers.items()]
        area("Suppliers (YA004BPS, load first) - one per supplier", "Suppliers", sent, held,
             [lambda r: (r["acc"], r["cry"], r["ccy"], r["vat"]), lambda r: (r["acc"], r["ccy"]), lambda r: (r["acc"],)],
             [("Supplier", 11), ("Country sent", 8), ("Country in SDI Mig", 8), ("Currency sent", 9),
              ("Currency in SDI Mig", 9), ("VAT no. sent", 18), ("VAT no. in SDI Mig", 18),
              ("Accounting code in SDI Mig", 16)],
             lambda s_, h: [g(s_ or h, "acc"), g(s_, "cry"), g(h, "cry"), g(s_, "ccy"), g(h, "ccy"), g(s_, "vat"),
                            g(h, "vat"), g(h, "accc")], levels=MASTER, only_sent=True)
    else:
        notes.append("Suppliers: " + ("no YA004BPS in the set" if not bps else "suppliers not pulled"))

    itm = find(out, "ZSDIITM")
    if itm and products:
        sent = [dict(prod=code(r[1]), cat=code(r[0]), unit=code(r[5]), des=str(r[2] or "").strip().upper(), value=0.0)
                for r in data_rows(itm, "Data with Headings", 4) if code(r[1])]
        held = [dict(prod=k, cat=code(h.get("productCategory.code")), unit=code(h.get("stockUnit.code")),
                     des=str(h.get("localizedDescription1") or "").strip().upper(), value=0.0) for k, h in products.items()]
        area("Products (ZSDIITM, load first)", "Products", sent, held,
             [lambda r: (r["prod"], r["cat"], r["unit"], r["des"]), lambda r: (r["prod"], r["cat"], r["unit"]),
              lambda r: (r["prod"],)],
             [("Product", 20), ("Category sent", 9), ("Category in SDI Mig", 9), ("Stock unit sent", 8),
              ("Stock unit in SDI Mig", 8), ("Description 1 sent", 32), ("Description 1 in SDI Mig", 32)],
             lambda s_, h: [g(s_ or h, "prod"), g(s_, "cat"), g(h, "cat"), g(s_, "unit"), g(h, "unit"), g(s_, "des"),
                            g(h, "des")], levels=("exact", "description 1 differs", "category / stock unit differ"),
             only_sent=True)
    else:
        notes.append("Products: " + ("no ZSDIITM in the set" if not itm else "products not pulled"))

    yitc = find(out, "YITC", "txt")
    if yitc and products:
        rows = [r for r in text_rows(yitc) if len(r) > 2]
        there = sum(1 for r in rows if code(r[2]) in products)
        overview.append(["Standard costs (YITC, load first) - product there; the cost itself isn't in a data set yet",
                         len(rows), there, 0, len(rows) - there, "n/a"])
        notes.append("Standard costs (YITC): checked that each product is in SDI Mig. The cost value isn't in any "
                     "data set the pull has, so it isn't compared.")

    bom = find(out, "YA00408BOM") or find(out, "YA004BOM")
    boms = load(pull, "boms")
    if bom and boms is not None:
        sent = [dict(parent=code(r[0]), seq=str(r[7] or "").strip(), comp=code(r[8]), qty=q(r[10]), value=0.0)
                for r in data_rows(bom, "Data with Headings", 3) if code(r[0])]
        parents = {r["parent"] for r in sent}
        held = [dict(parent=code(r.get("parentProduct.code")), seq=str(r.get("sequence") or "").strip(),
                     comp=code(r.get("componentProduct.code")), qty=q(first(r, "linkQuantity", "linkQuantityInBomUnit")),
                     value=0.0) for r in boms if code(r.get("parentProduct.code")) in parents]
        area("BOM lines (YA00408BOM, load first) - on the products in the file", "BOMs", sent, held,
             [lambda r: (r["parent"], r["seq"], r["comp"], r["qty"]), lambda r: (r["parent"], r["comp"], r["qty"]),
              lambda r: (r["parent"], r["comp"])],
             [("Parent", 20), ("Sequence sent", 9), ("Sequence in SDI Mig", 9), ("Component", 20), ("Qty sent", 10),
              ("Qty in SDI Mig", 10)],
             lambda s_, h: [g(s_ or h, "parent"), g(s_, "seq"), g(h, "seq"), g(s_ or h, "comp"), g(s_, "qty"),
                            g(h, "qty")], levels=("exact", "sequence differs", "quantity differs"))
    else:
        notes.append("BOMs: " + ("no YA00408BOM in the set" if not bom else "boms not pulled"))

    rou = find(out, "ZSDIROU2", "txt")
    routes = load(pull, "routes")
    if rou and routes is not None:
        sent = [dict(prod=code(r[0]), op=str(r[6]).strip(), wc=code(r[7]), setup=q(r[9]), run=q(r[10]), value=0.0)
                for r in text_rows(rou) if len(r) > 10 and code(r[0])]
        prods = {r["prod"] for r in sent}
        held = [dict(prod=code(r.get("product.code")), op=str(r.get("operationNumber") or "").strip(),
                     wc=code(r.get("mainWorkCenter.code")), setup=q(r.get("setupTime")), run=q(r.get("runTime")), value=0.0)
                for r in routes if code(r.get("product.code")) in prods]
        area("Route operations (ZSDIROU2, load first) - on the products in the file", "Routes", sent, held,
             [lambda r: (r["prod"], r["op"], r["wc"], r["setup"], r["run"]), lambda r: (r["prod"], r["op"], r["wc"]),
              lambda r: (r["prod"], r["wc"])],
             [("Product", 20), ("Operation sent", 9), ("Operation in SDI Mig", 9), ("Work centre", 11),
              ("Setup sent", 9), ("Setup in SDI Mig", 9), ("Run sent", 9), ("Run in SDI Mig", 9)],
             lambda s_, h: [g(s_ or h, "prod"), g(s_, "op"), g(h, "op"), g(s_ or h, "wc"), g(s_, "setup"), g(h, "setup"),
                            g(s_, "run"), g(h, "run")],
             levels=("exact", "setup / run time differ", "operation number differs"))
    else:
        notes.append("Routes: " + ("no ZSDIROU2 in the set" if not rou else "routes not pulled"))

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

    # ---- debtors: SDI Mig holds them as OPEN ITEMS (x3FinanceData.openItem, pulled as open_items - 10 Dec); the
    # sales invoices only if a pull has no open_items
    bicy = find(out, "YA004BICY")
    oi = load(pull, "open_items")
    inv = None if oi is not None else load(pull, "sales_invoices")
    held = []
    if oi is not None:
        docs = {}
        for r in oi:
            bpt = str(r.get("businessPartnerType") or "").lower()
            if bpt and "cust" not in bpt and bpt != "1":
                continue
            t = code(r.get("documentType.code"))
            # SDI Mig types the loaded items MSINV / MSCRN / MSREC / MSJDT (customer) - the load's MINV / MCRN ... with
            # S (sales) or P (purchase) after the M (pull of 10 Dec)
            t = "M" + t[2:] if re.match(r"^M[SP][A-Z]{3}$", t) else t
            if t not in SIGN["debtors"]:
                continue
            acc = code(r.get("businessPartner.code"))
            d = docs.setdefault((t, str(r.get("documentNumber") or ""), acc),
                                dict(type=t, doc="", acc=acc, ccy=code(r.get("currency.code")), gbp=0.0, amt=0.0, paid=0.0,
                                     date="", id=str(r.get("documentNumber") or ""), src="", status=""))
            d["amt"] += abs(num(r.get("amountInCurrency")))
            d["gbp"] += abs(num(r.get("amountInCompanyCurrency")))
            d["paid"] += abs(num(r.get("paidAmountInCurrency")))
            due = day(r.get("dueDate"))
            d["date"] = min(x for x in (d["date"], due) if x) if (d["date"] or due) else ""
        for d in docs.values():
            d["amt"], d["gbp"] = round(d["amt"], 2), round(d["gbp"], 2)
            d["value"] = SIGN["debtors"][d["type"]] * d["gbp"]
            d["status"] = f"paid {d['paid']:,.2f}" if d["paid"] else ""
            held.append(d)
    elif inv:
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
    if bicy and held:
        sent = []
        for r in data_rows(bicy, "Data with Headings", 2):
            t = code(r[0])
            # open items carry the DUE date (column L of the load); sales invoices the document date (column J)
            when = day(r[11]) if oi is not None and len(r) > 11 else day(r[9])
            sent.append(dict(type=t, doc=str(r[1] or ""), acc=code(r[2]), ccy=code(r[6]) or "GBP", gbp=round(num(r[7]), 2),
                             amt=round(num(r[8]), 2), date=when, src=str(r[13] or ""),
                             value=SIGN["debtors"].get(t, 1) * num(r[7]), id=""))
        src = "open items" if oi is not None else "sales invoices"
        area(f"Debtors: open items (YA004BICY) - from SDI Mig's {src}", "Debtors", sent, held,
             [lambda r: (r["type"], r["acc"], r["amt"], r["date"]), lambda r: (r["type"], r["acc"], r["amt"]),
              lambda r: (r["acc"], r["amt"]), lambda r: (r["type"], r["acc"], r["date"])],
             [("Customer", 11), ("Type sent", 8), ("Type in SDI Mig", 8), ("Document sent", 14), ("SDI Mig document", 18),
              ("Due date sent" if oi is not None else "Date sent", 11),
              ("Due date in SDI Mig" if oi is not None else "Date in SDI Mig", 11), ("Currency", 8), ("Amount sent", 13),
              ("Amount in SDI Mig", 13), ("GBP sent", 13), ("GBP in SDI Mig", 13)],
             lambda s, h: [g(s or h, "acc"), g(s, "type"), g(h, "type"), g(s, "doc"), g(h, "id"), g(s, "date"),
                           g(h, "date"), g(s or h, "ccy"), g(s, "amt"), g(h, "amt"), g(s, "gbp"), g(h, "gbp")],
             "Net GBP by currency (credits negative)",
             levels=("exact", "date differs", "type differs", "amount differs (same customer, type and date)"))
        paid = sum(d.get("paid", 0) for d in held)
        if paid:
            notes.append(f"Debtors: {sum(1 for d in held if d.get('paid'))} items have been paid or allocated in SDI Mig "
                         f"since the load (testing), {paid:,.2f} in their currencies. They still match on the amount loaded.")
    else:
        why = ("no YA004BICY in the set" if not bicy else
               "neither open_items nor sales_invoices was pulled" if oi is None and inv is None else
               "SDI Mig holds none of the migrated types (MINV / MCRN / MREC / MJDT / MJCT) for customers")
        notes.append(f"Debtors: {why}. Pull them with  x3_api.py pull open_items --env mig.")

    # ---- creditors: SDI Mig's supplier invoices hold the migrated open items (MINV / MCRN / MPAY ...)
    bisy = find(out, "YA004BISY")
    sinv = load(pull, "supplier_invoices")
    if bisy and sinv is not None:
        sent = []
        for r in data_rows(bisy, "Data with Headings", 2):
            t = code(r[0])
            if not t:
                continue
            sent.append(dict(type=t, doc=str(r[1] or ""), acc=code(r[2]), ccy=code(r[6]) or "GBP", gbp=round(num(r[7]), 2),
                             amt=round(abs(num(r[8])), 2), date=day(r[9]), src=code(r[13]),
                             value=SIGN["creditors"].get(t, 1) * abs(num(r[8])), id=""))
        held = []
        for r in sinv:
            t = code(r.get("invoiceType.code"))
            if t not in SIGN["creditors"]:
                continue
            amt = abs(num(r.get("totalAmountIncludingTax")))
            held.append(dict(type=t, doc="", acc=code(r.get("billBySupplier._id")), ccy=code(r.get("currency.code")),
                             gbp="", amt=round(amt, 2), date=day(r.get("sourceDocumentDate")),
                             src=code(r.get("supplierSourceDocument")), value=SIGN["creditors"][t] * amt,
                             id=str(r.get("id") or ""), status=str(r.get("status") or "")))
        area("Creditors: open items (YA004BISY) - from SDI Mig's supplier invoices", "Creditors", sent, held,
             [lambda r: (r["type"], r["acc"], r["amt"], r["src"]), lambda r: (r["type"], r["acc"], r["amt"]),
              lambda r: (r["acc"], r["amt"]), lambda r: (r["acc"], r["src"])],
             [("Supplier", 11), ("Type sent", 8), ("Type in SDI Mig", 8), ("Access document", 12), ("SDI Mig document", 18),
              ("Supplier's invoice no. sent", 16), ("Supplier's invoice no. in SDI Mig", 16), ("Date sent", 11),
              ("Date in SDI Mig", 11), ("Currency", 8), ("Amount sent", 13), ("Amount in SDI Mig", 13), ("GBP sent", 13)],
             lambda s_, h: [g(s_ or h, "acc"), g(s_, "type"), g(h, "type"), g(s_, "doc"), g(h, "id"), g(s_, "src"),
                            g(h, "src"), g(s_, "date"), g(h, "date"), g(s_ or h, "ccy"), g(s_, "amt"), g(h, "amt"),
                            g(s_, "gbp")],
             "Net amount by currency, in that currency (credits and payments negative)",
             levels=("exact", "supplier's invoice no. differs", "type differs", "amount differs"))
    else:
        notes.append("Creditors: " + ("no YA004BISY in the set" if not bisy else "supplier_invoices not pulled"))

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

    # ---- opening stock (YA004SMR): every line, then the totals per product
    smr = find(out, "YA004SMR")
    stock = load(pull, "stock")
    if smr and stock is not None:
        sent = [dict(site=code(r[2]), prod=code(r[7]), qty=q(r[11]), price=num(r[12]), loc=code(r[17]), sta=code(r[18]),
                     lot=str(r[16] or ""), value=0.0) for r in data_rows(smr, "Data with Headings", 3) if code(r[7])]
        # SDI Mig's product key is "<code>|<site>" (product._id, 10 Dec pull); lots are off in X3, so it holds one stock
        # line per product, location and status: the lots sent are added up the same way before they're compared
        held = [dict(site=code(r.get("stockSite.code")),
                     prod=code(first(r, "product.code", "product._id")).split("|")[0],
                     qty=q(r.get("quantityInStockUnit")), price=0.0, loc=code(r.get("location.code")),
                     sta=code(r.get("status.code")), lot=str(r.get("lot") or ""), value=0.0) for r in stock]

        def by_place(rows):
            acc = {}
            for r in rows:
                k = (r["site"], r["prod"], r["loc"], r["sta"])
                if k in acc:
                    acc[k]["qty"] = round(acc[k]["qty"] + r["qty"], 5)
                    acc[k]["value"] += r["qty"] * r["price"]
                else:
                    acc[k] = dict(r, value=r["qty"] * r["price"])
            return list(acc.values())
        sent_lots, held_lines = sent, held
        sent, held = by_place(sent), by_place(held)
        area("Opening stock (YA004SMR) - by product, location and status", "Stock", sent, held,
             [lambda r: (r["prod"], r["loc"], r["sta"], r["qty"]), lambda r: (r["prod"], r["qty"]),
              lambda r: (r["prod"],)],
             [("Product", 20), ("Site", 6), ("Location sent", 9), ("Location in SDI Mig", 9), ("Status sent", 7),
              ("Status in SDI Mig", 7), ("Lot in SDI Mig", 16), ("Qty sent", 10), ("Qty in SDI Mig", 10)],
             lambda s_, h: [g(s_ or h, "prod"), g(s_ or h, "site"), g(s_, "loc"), g(h, "loc"), g(s_, "sta"), g(h, "sta"),
                            g(h, "lot"), g(s_, "qty"), g(h, "qty")],
             levels=("exact", "location / status differ", "quantity differs"))
        tot = defaultdict(lambda: [0.0, 0.0, 0.0])
        for r in sent_lots:
            tot[r["prod"]][0] += r["qty"]
            tot[r["prod"]][2] += r["qty"] * r["price"]
        for r in held_lines:
            tot[r["prod"]][1] += r["qty"]
        ws = wb.create_sheet("Stock by product")
        head(ws, ["Product", "Qty sent", "Qty in SDI Mig", "Difference", "Value sent (qty x unit price)"], [20, 12, 12, 12, 16])
        differ = 0
        for prod in sorted(tot):
            a_, b_, v_ = tot[prod]
            if round(a_ - b_, 4):
                differ += 1
                ws.append([prod, round(a_, 4), round(b_, 4), round(b_ - a_, 4), round(v_, 2)])
                ws.cell(row=ws.max_row, column=5).number_format = MONEY
        ws.freeze_panes = "A2"
        head(sm, ["Opening stock: totals", "", "Sent", "In SDI Mig"], [62, 12, 18, 18])
        sm.append(["Lots sent / stock lines in SDI Mig (one per product, location, status)", "", len(sent_lots),
                   len(held_lines)])
        sm.append(["Products", "", len({r["prod"] for r in sent}), len({r["prod"] for r in held})])
        sm.append(["Quantity (stock unit)", "", round(sum(r["qty"] for r in sent), 2), round(sum(r["qty"] for r in held), 2)])
        sm.append(["Value sent (qty x unit price, GBP) - SDI Mig's value isn't in the pull", "",
                   round(sum(r["qty"] * r["price"] for r in sent_lots), 2), ""])
        sm.cell(row=sm.max_row, column=3).number_format = MONEY
        sm.append(["Products whose total quantity differs (see Stock by product)", differ])
        total_row(sm, 4)
        sm.append([])
    else:
        notes.append("Stock: " + ("no YA004SMR in the set" if not smr else "stock not pulled"))

    # ---- products the files use that SDI Mig doesn't hold (their lines can't load)
    if products:
        uses = defaultdict(Counter)
        for stem, sheet_, first_row, cols in (("YA004SOHPJ", "Data with Headings", 3, (16,)),
                                              ("YA004POH", "Data with Headings", 3, (7,)),
                                              ("YA004MFG", "Data With Headings", 3, (2,)),
                                              ("YA004SMR", "Data with Headings", 3, (7,)),
                                              ("YA00408BOM", "Data with Headings", 3, (0, 8))):
            f = find(out, stem)
            if not f:
                continue
            for r in data_rows(f, sheet_, first_row):
                for c in cols:
                    pc = code(r[c]) if c < len(r) else ""
                    if pc and pc not in products:
                        uses[pc][stem] += 1
        f = find(out, "ZSDIROU2", "txt")
        for r in (text_rows(f) if f else []):
            if code(r[0]) and code(r[0]) not in products:
                uses[code(r[0])]["ZSDIROU2"] += 1
        ws = wb.create_sheet("Products missing")
        head(ws, ["Product", "Used in (file: lines)"], [22, 70])
        for pc in sorted(uses):
            ws.append([pc, ", ".join(f"{k}: {n}" for k, n in sorted(uses[pc].items()))])
        head(sm, ["Products the files use that SDI Mig doesn't hold", "", "", ""], [62, 12, 18, 18])
        sm.append(["Products (see Products missing)", len(uses)])
        total_row(sm, 4)
        sm.append([])
        console.append(f"Products the files use that SDI Mig doesn't hold: {len(uses)}")
    else:
        notes.append("Products the files use: products not pulled, so not checked.")

    sm.column_dimensions["A"].width = 90
    su = wb.create_sheet("Summary", 0)
    su.append(["Our files against what is in SDI Mig"])
    su["A1"].font = Font(bold=True, size=14)
    su.append([f"The set: {Path(a.out).name}. SDI Mig read through the X3 API (read-only){at}. Lines are matched on "
               "content, because X3 gives orders its own numbers. Each file's sheet lists every line that isn't an "
               "exact match."])
    su.append([])
    head(su, ["File", "Rows sent", "In SDI Mig exactly", "In SDI Mig, a difference", "Sent, NOT in SDI Mig",
              "In SDI Mig, not sent"], [70, 11, 13, 13, 13, 16])
    for r in overview:
        su.append(r)
        if r[4]:
            su.cell(row=su.max_row, column=5).font = Font(bold=True, color="C00000")
    su.append(["Total", sum(r[1] for r in overview), sum(r[2] for r in overview), sum(r[3] for r in overview),
               sum(r[4] for r in overview), ""])
    total_row(su, 6)
    su.append([])
    missing_all = sum(r[4] for r in overview)
    su.append(["Every row sent is in SDI Mig." if not missing_all else
               f"{missing_all:,} rows sent are not in SDI Mig: each is listed on its file's sheet."])
    su.cell(row=su.max_row, column=1).font = bold
    if notes:
        su.append([])
        head(su, ["Notes", "", "", "", "", ""], [70, 11, 13, 13, 13, 16])
        for n in notes:
            su.append([n])
            su.cell(row=su.max_row, column=1).alignment = Alignment(wrap_text=True, vertical="top")
    su.freeze_panes = "A5"
    wb.save(xout)
    print("\n".join(console + notes))
    print(xout)


if __name__ == "__main__":
    main()
