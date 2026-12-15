"""Part-completed sales orders: Access and Sage X3 side by side (15 Dec 2026, Selina / Customer Services).

James: "for Access Supply Chain, we only move across what is still to be complete on that sales order as opposed to
what has already been invoiced / delivered.. so we need a new screen that can connect to both sage and access supply
chain so the ID of both is shown but that the part sales order details are on show."

The migration loads an Access order line as what is LEFT to deliver (ordered less delivered, migration.vw_SOH_V2), and
leaves out the lines already complete. So in Sage X3 a part-done order shows only its remainder. This puts the whole
order back together, line by line:
  - from Access (read-only, the portal's own connection): every line of each order that was PART done when it moved -
    at least one line still open by the migration's own rule, and something on the order already delivered or
    invoiced - with what Access ordered, delivered and invoiced, and Access's invoices on the order;
  - from Sage X3 (the data Search already pulls): the order made from it (the legacy-number register), what moved
    across, and what Sage X3 has delivered and invoiced since.
Two files in PART_ORDERS_DIR (default C:\\ProgramData\\SDI\\part_orders): access_so_lines.csv, access_so_invoices.csv.
They're refreshed from Access in the background when the list is asked for and they're over an hour old (Access is
still live until go-live), or by `python part_orders.py export`. Read-only on Access and on Sage X3.
"""
import collections
import csv
import datetime as dt
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIR = Path(os.environ.get("PART_ORDERS_DIR", r"C:\ProgramData\SDI\part_orders"))
MAX_AGE = int(os.environ.get("PART_ORDERS_MAX_AGE") or 3600)       # seconds before the Access copy is refreshed

# The orders: at least one line still open by the migration's rule (vw_SOH_V2: ordered - delivered >= 0.001, status
# '', B or H, a part and a customer), and something on the order already delivered or invoiced.
_ORDERS = """
WITH o AS (
    SELECT LTRIM(RTRIM(c.COR_OUR_NUMBER)) AS order_no
    FROM   dbo.ASC_COR_TBL c
    GROUP BY LTRIM(RTRIM(c.COR_OUR_NUMBER))
    HAVING SUM(CASE WHEN c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0) >= 0.001
                     AND ISNULL(c.COR_ORDER_STATUS, '') IN ('', 'B', 'H')
                     AND LTRIM(RTRIM(ISNULL(c.COR_PART_ONLY, ''))) <> ''
                     AND LTRIM(RTRIM(ISNULL(c.COR_CUSTOMER_CODE, ''))) <> '' THEN 1 ELSE 0 END) > 0
       AND SUM(CASE WHEN ISNULL(c.COR_QTY_DELIVERED, 0) > 0 OR ISNULL(c.COR_QTY_INVOICED, 0) > 0 THEN 1 ELSE 0 END) > 0
)"""
LINES_SQL = _ORDERS + """
SELECT LTRIM(RTRIM(c.COR_OUR_NUMBER))                                          AS order_no,
       c.COR_LINE_NUM                                                          AS line_no,
       LTRIM(RTRIM(ISNULL(c.COR_CUSTOMER_CODE, '')))                           AS access_account,
       ISNULL(xc.SAGE_CODE, '')                                                AS customer,
       LTRIM(RTRIM(ISNULL(c.COR_CUSTOMER_ORDER, '')))                          AS customer_po,
       LTRIM(RTRIM(ISNULL(c.COR_PART_ONLY, '')))                               AS part,
       CONVERT(varchar(8), c.COR_ORDER_DATE, 112)                              AS order_date,
       ISNULL(c.COR_ORDER_STATUS, '')                                          AS status,
       CASE WHEN LTRIM(RTRIM(ISNULL(c.COR_CURRENCY, ''))) IN ('EUR', 'USD') THEN LTRIM(RTRIM(c.COR_CURRENCY))
            ELSE 'GBP' END                                                     AS currency,
       CAST(ISNULL(c.COR_QTY_ORDERED, 0) AS decimal(18, 5))                    AS ordered,
       CAST(ISNULL(c.COR_QTY_DELIVERED, 0) AS decimal(18, 5))                  AS delivered,
       CAST(ISNULL(c.COR_QTY_INVOICED, 0) AS decimal(18, 5))                   AS invoiced,
       CAST(COALESCE(
            CASE WHEN ISNULL(c.COR_DISC_PRICE, 0) <> 0
                 THEN c.COR_DISC_PRICE / NULLIF(CAST(c.COR_DISC_PRICE_PER AS decimal(18, 6)), 0) END,
            CASE WHEN ISNULL(c.COR_ORIG_PRICE, 0) <> 0
                 THEN c.COR_ORIG_PRICE / NULLIF(CAST(c.COR_ORIG_PRICE_PER AS decimal(18, 6)), 0) END,
            0) AS decimal(18, 5))                                              AS unit_price,
       CAST(CASE WHEN c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0) >= 0.001
                  AND ISNULL(c.COR_ORDER_STATUS, '') IN ('', 'B', 'H')
                 THEN c.COR_QTY_ORDERED - ISNULL(c.COR_QTY_DELIVERED, 0) ELSE 0 END AS decimal(18, 5)) AS moved
FROM   dbo.ASC_COR_TBL c
JOIN   o ON o.order_no = LTRIM(RTRIM(c.COR_OUR_NUMBER))
LEFT JOIN migration.XREF_SAGE_BPC xc ON xc.ACCESS_CODE = LTRIM(RTRIM(c.COR_CUSTOMER_CODE)) COLLATE DATABASE_DEFAULT
"""
LINES_COLS = ["order_no", "line_no", "access_account", "customer", "customer_po", "part", "order_date", "status",
              "currency", "ordered", "delivered", "invoiced", "unit_price", "moved"]
# Access's invoices and credit notes on those orders (the sales history view Daily Sales reads)
INVOICES_SQL = _ORDERS + """
SELECT LTRIM(RTRIM(ISNULL(CAST(v.[SO Number] AS varchar(30)), '')))            AS order_no,
       UPPER(LTRIM(RTRIM(ISNULL(CAST(v.[Part code] AS varchar(60)), ''))))      AS part,
       LTRIM(RTRIM(ISNULL(CAST(v.[Reference] AS varchar(40)), '')))            AS ref,
       LTRIM(RTRIM(ISNULL(CAST(v.[Type] AS varchar(20)), '')))                 AS type,
       CONVERT(varchar(8), CAST(v.[Date] AS date), 112)                        AS inv_date,
       CAST(v.[Adjusted Nett] AS decimal(18, 2))                               AS net
FROM   dbo.UDEF_SALES_HISTORY_VIEW_V2 v
JOIN   o ON TRY_CAST(o.order_no AS bigint) = TRY_CAST(LTRIM(RTRIM(CAST(v.[SO Number] AS varchar(30)))) AS bigint)
"""
INV_COLS = ["order_no", "part", "ref", "type", "inv_date", "net"]

COLS = [("Status", "t"), ("Access SO", "t"), ("Access line", "t"), ("Sage X3 SO", "t"), ("Customer", "t"),
        ("Customer name", "t"), ("Customer PO", "t"), ("Part", "t"), ("Description", "t"), ("Order date", "d"),
        ("Ordered", "n"), ("Delivered in Access", "n"), ("Invoiced in Access", "n"), ("Moved to Sage X3", "n"),
        ("Delivered in Sage X3", "n"), ("Invoiced in Sage X3", "n"), ("Delivered in all", "n"),
        ("Invoiced in all", "n"), ("Still to deliver", "n"), ("Still to invoice", "n"), ("Unit price", "n"),
        ("Currency", "t"), ("Value still to invoice", "n"), ("Access invoices", "t")]

_STATE = {"running": False, "error": "", "finished": ""}
_LOCK = threading.Lock()


def lines_file():
    return DIR / "access_so_lines.csv"


def invoices_file():
    return DIR / "access_so_invoices.csv"


def _write(f, cols, rows):
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for r in rows:
            w.writerow(["" if v is None else (f"{v:f}".rstrip("0").rstrip(".") if hasattr(v, "as_tuple") else v) for v in r])
    os.replace(tmp, f)


def export(say=print, lines=None, invoices=None):
    """Read Access (read-only) and write the two files. lines / invoices: rows to write instead (tests)."""
    if lines is None or invoices is None:
        sys.path.insert(0, str(HERE))
        import x3_invoice_match as XM                  # the portal's own Access connection, read-only
        con = XM._access_conn()
        try:
            cur = con.cursor()
            lines = [tuple(r) for r in cur.execute(LINES_SQL).fetchall()] if lines is None else lines
            try:
                invoices = [tuple(r) for r in cur.execute(INVOICES_SQL).fetchall()] if invoices is None else invoices
            except Exception as e:                      # noqa: BLE001 - the lines still show without the invoice numbers
                say(f"Access invoices not read: {str(e)[:200]}")
                invoices = []
        finally:
            con.close()
    _write(lines_file(), LINES_COLS, lines)
    _write(invoices_file(), INV_COLS, invoices)
    (DIR / "export.json").write_text(json.dumps(dict(at=dt.datetime.now().isoformat(timespec="seconds"),
                                                     lines=len(lines), invoices=len(invoices))), encoding="utf-8")
    say(f"Access part-completed orders: {len({r[0] for r in lines})} orders, {len(lines)} lines, "
        f"{len(invoices)} invoice lines -> {DIR}")
    return len(lines), len(invoices)


def _refresh_bg():
    def go():
        try:
            export(say=lambda *_: None)
            _STATE.update(error="")
        except Exception as e:                          # noqa: BLE001 - shown on the screen
            _STATE.update(error=str(e)[:300])
        finally:
            _STATE.update(running=False, finished=dt.datetime.now().isoformat(timespec="seconds"))
    with _LOCK:
        if _STATE["running"]:
            return
        _STATE["running"] = True
    threading.Thread(target=go, daemon=True).start()


def _age():
    f = lines_file()
    return time.time() - f.stat().st_mtime if f.exists() else None


def _num(v):
    try:
        return float(str(v).replace(",", "")) if str(v).strip() else 0.0
    except ValueError:
        return 0.0


def _q(x):
    return round(x, 4) if abs(x - round(x)) > 1e-9 else int(round(x))


def _key(s):
    return re.sub(r"[^A-Z0-9]", "", str(s or "").upper())


def _acc_no(s):
    s = str(s or "").strip()
    return s.lstrip("0") or s


def _read(f):
    if not f.exists():
        return []
    with open(f, newline="", encoding="utf-8-sig") as fh:
        return [{k: str(v or "").strip() for k, v in r.items()} for r in csv.DictReader(fh)]


def status_of(moved, found, ordered, deliv_all, inv_all):
    if moved <= 0:
        return "Done in Access" if inv_all >= ordered - 1e-9 else "Delivered in Access, not invoiced"
    if not found:
        return "Not found in Sage X3"
    if deliv_all >= ordered - 1e-9 and inv_all >= ordered - 1e-9:
        return "Complete"
    if deliv_all >= ordered - 1e-9:
        return "To invoice"
    return "Part delivered" if deliv_all > 1e-9 else "Not started"


def build(D, g, day, desc=None, refresh=True):
    """The list for the screen: one row per Access line of each part-completed order, with its Sage X3 side."""
    age = _age()
    if refresh and (age is None or age > MAX_AGE):
        _refresh_bg()
    lines, invs = _read(lines_file()), _read(invoices_file())
    meta = {}
    try:
        meta = json.loads((DIR / "export.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    base = dict(cols=COLS, rows=[], as_at=meta.get("at", ""), file=str(lines_file()) if lines else "",
                refreshing=_STATE["running"], error=_STATE["error"], register=str(getattr(D, "register", "") or ""),
                invoices=D.invoiced is not None, orders=0)
    if not lines:
        return base
    # Sage X3 orders made from each Access order (the register: Sage X3 order -> "Access no(s)")
    x3_of, unsure = collections.defaultdict(list), set()
    for x3, accs in (getattr(D, "access", {}) or {}).get("SO", {}).items():
        for a in str(accs).split(","):
            a = a.strip()
            if a:
                if a.endswith("?"):                     # the register's pairing isn't certain (a candidate)
                    unsure.add(x3)
                x3_of[_acc_no(a.rstrip("?"))].append(x3)
    # Sage X3's lines on those orders, by order and part
    want = {x for v in x3_of.values() for x in v}
    x3_lines = collections.defaultdict(list)
    for r in D.so:
        so = str(g(r, "salesOrder.id", "salesOrder")).strip()
        if so not in want:
            continue
        ln = str(g(r, "lineNumber")).strip()
        inv = 0.0 if D.invoiced is None else float(D.invoiced.get((so, ln), 0.0))
        x3_lines[so].append(dict(so=so, line=ln, part=str(g(r, "product.code")).strip(), key=_key(g(r, "product.code")),
                                 ordered=_num(r.get("quantityInSalesUnitOrdered")),
                                 delivered=_num(r.get("quantityInSalesUnitDelivered")), invoiced=inv, used=False))
    inv_by = collections.defaultdict(list)
    for r in invs:
        inv_by[(_acc_no(r["order_no"]), _key(r["part"]))].append(r)
    rows, orders = [], set()
    for a in sorted(lines, key=lambda r: (r["order_no"], _num(r["line_no"]))):
        orders.add(a["order_no"])
        ordered, d_acc, i_acc, moved = (_num(a[k]) for k in ("ordered", "delivered", "invoiced", "moved"))
        sos = x3_of.get(_acc_no(a["order_no"]), [])
        hit = None
        if moved > 0:
            cands = [x for so in sos for x in x3_lines.get(so, []) if not x["used"] and x["key"] == _key(a["part"])]
            cands.sort(key=lambda x: abs(x["ordered"] - moved))
            hit = cands[0] if cands else None
            if hit:
                hit["used"] = True
        d_x3, i_x3 = (hit["delivered"], hit["invoiced"]) if hit else (0.0, 0.0)
        d_all, i_all = d_acc + d_x3, i_acc + i_x3
        st = status_of(moved, hit is not None, ordered, d_all, i_all)
        still_d, still_i = max(0.0, ordered - d_all), max(0.0, ordered - i_all)
        price = _num(a["unit_price"])
        refs = inv_by.get((_acc_no(a["order_no"]), _key(a["part"])), [])
        part = hit["part"] if hit else a["part"]
        shown = [x + ("?" if x in unsure else "") for x in ([hit["so"]] if hit else sos)]
        rows.append([st, a["order_no"], a["line_no"], ", ".join(shown), a["customer"] or a["access_account"],
                     D.cust.get(a["customer"], ""), a["customer_po"], part,
                     (desc or (lambda c: _desc(D, c)))(part), day(a["order_date"]), _q(ordered), _q(d_acc), _q(i_acc), _q(moved), _q(d_x3), _q(i_x3),
                     _q(d_all), _q(i_all), _q(still_d), _q(still_i), round(price, 4), a["currency"],
                     round(still_i * price, 2),
                     ", ".join(f"{r['ref']} {r['inv_date'][6:8]}/{r['inv_date'][4:6]}/{r['inv_date'][2:4]}"
                               + (" (credit)" if r["type"].upper().startswith("C") else "")
                               for r in sorted(refs, key=lambda r: r["inv_date"]))])
    return dict(base, rows=rows, orders=len(orders))


def _desc(D, code):
    p = getattr(D, "prod", {}).get(code)
    if not p:
        return ""
    for k in ("localizedDescription1", "description1", "localizedDescription"):
        if p.get(k):
            return str(p[k])
    return ""


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("export", help="read Access (read-only) and write the two files")
    a = ap.parse_args(argv)
    if a.cmd == "export":
        backend = Path(os.getenv("SDI_BACKEND_DIR", r"C:\ClaudeVision\sdi-intelligence-backend"))
        if backend.is_dir() and str(backend) not in sys.path:
            sys.path.insert(0, str(backend))
        export()


if __name__ == "__main__":
    main()
