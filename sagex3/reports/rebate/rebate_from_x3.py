"""Morrisons commission (REP-22): the invoiced lines from Sage X3, in the same columns as rebate_rolling.sql gives from
Access, so build_rebate_report.py reads either. READ ONLY - it reads a pull already on disk.

From January 2027 Access is retired, so the monthly report reads Sage X3's sales invoice lines (x3_api.py pull
sales_invoices sales_invoice_lines so_lines customers --env <env>). One row per invoice line:
  customer_code   the line's bill-to customer (else the invoice's sold-to)
  customer_name   from customers.json
  part_code       product.code (Sage X3's form; build_rebate_report.py matches parts ignoring spaces / punctuation)
  description     productDescriptionInUserLanguage
  price_per       netPrice
  quantity        quantityInSalesUnitInvoiced, negative on a credit note
  invoice_no / invoice_date
  due_date        the sales order line's requestedDeliveryDate (the order line's due date, as Access's COR_CUSTOMER_DUE),
                  else the invoice date
  order_no / order_date
--since keeps invoices dated on or after it (go-live, 2027-01-04): earlier invoices are Access's, already counted from
Access, and Sage X3 holds the open ones too (migrated) - they must not count twice.

    python rebate_from_x3.py <pull folder> <out.tsv> [--since 2027-01-04]
"""
import argparse
import csv
import datetime as dt
import json
from pathlib import Path

COLS = ["customer_code", "customer_name", "part_code", "description", "price_per", "quantity", "invoice_no",
        "invoice_date", "due_date", "order_no", "order_date", "project_no", "customer_rebate_pct"]


def rows_of(folder, name):
    f = Path(folder) / f"{name}.json"
    if not f.exists():
        return None
    d = json.loads(f.read_text(encoding="utf-8"))
    if isinstance(d, dict):
        d = d.get("rows") or d.get("data") or next((v for v in d.values() if isinstance(v, list)), [])
    return d


def g(r, *keys):
    """A field from a pulled row: flattened ('salesInvoice.id') or nested ({'salesInvoice': {'id': ...}})."""
    for k in keys:
        if k in r and r[k] not in (None, ""):
            return r[k]
        cur = r
        for part in k.split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        if cur not in (None, ""):
            return cur
    return ""


def is_credit(inv):
    d = str(g(inv, "debitOrCredit")).strip().lower()
    c = str(g(inv, "category", "invoiceType.code")).strip().lower()
    return d in ("-1", "credit") or "credit" in c


def build(folder, since=None):
    lines = rows_of(folder, "sales_invoice_lines")
    if lines is None:
        raise SystemExit(f"{folder} has no sales_invoice_lines.json - pull it first: x3_api.py pull sales_invoices "
                         "sales_invoice_lines so_lines customers --env <env>")
    invs = {g(r, "id"): r for r in (rows_of(folder, "sales_invoices") or [])}
    sol = {(g(r, "salesOrder.id"), str(g(r, "lineNumber"))): r for r in (rows_of(folder, "so_lines") or [])}
    cust = {g(r, "_id", "code"): g(r, "companyName1", "shortCompanyName") for r in (rows_of(folder, "customers") or [])}
    out, before = [], 0
    for ln in lines:
        inv_no = g(ln, "salesInvoice.id")
        inv = invs.get(inv_no, {})
        inv_date = str(g(ln, "invoiceDate") or g(inv, "invoiceDate"))[:10]
        if since and inv_date and inv_date < since:
            before += 1
            continue
        so, so_line = g(ln, "salesOrder.id"), str(g(ln, "salesOrderLineNumber"))
        o = sol.get((so, so_line), {})
        code = g(ln, "billToCustomer._id") or g(inv, "billToCustomer._id", "soldToCustomer._id")
        qty = float(g(ln, "quantityInSalesUnitInvoiced") or 0)
        if is_credit(inv) and qty > 0:
            qty = -qty
        out.append(dict(customer_code=code, customer_name=cust.get(code, ""), part_code=g(ln, "product.code"),
                        description=g(ln, "productDescriptionInUserLanguage"), price_per=g(ln, "netPrice") or 0,
                        quantity=qty, invoice_no=inv_no, invoice_date=inv_date,
                        due_date=str(g(o, "requestedDeliveryDate") or inv_date)[:10], order_no=so,
                        order_date=str(g(o, "orderDate"))[:10], project_no=g(ln, "project.id"), customer_rebate_pct=0))
    return out, before


def write(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS, delimiter="\t")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder")
    ap.add_argument("out")
    ap.add_argument("--since", help="keep invoices dated on or after this day (YYYY-MM-DD), e.g. go-live 2027-01-04")
    a = ap.parse_args()
    rows, before = build(a.folder, a.since)
    write(rows, a.out)
    print(f"{len(rows):,} Sage X3 invoice lines -> {a.out}" + (f"; {before:,} dated before {a.since} left to Access" if before else ""))
    _ = dt
