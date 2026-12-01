"""
Commercial invoice for several sales orders / picks on one shipment (REP-27, Jira SCRUM-366). Written 30 Nov 2026.

James (30 Nov): "This is the Commercial Invoices also that we need to build as new screen in SDI Intelligence next to
Live Orders and Estimating. we need to support multi sales orders / picks / pickings on the one ... allowing multi
line individual pick note numbers and a range also". Marc (30 Nov): "one commercial invoice for multiple shipments
rather than one commercial invoice/one shipment".

Access SupplyChain's report takes ONE pick note ("From pick note number") plus No of Pallets, Shipped by, Raised By,
EORI and Incoterms. This takes any number of pick notes - typed one by one or as ranges ("40015356, 40015360-40015365")
- and lays out the same invoice:
  header   invoice no, collection date, customer, number of pallets, raised by / signature, total gross weight,
           shipped by, delivery address, invoice address, consignee (SDI), Incoterms, materials used, reason for
           sale, EORI
  lines    customer PO, part (+ description, SDI SO no), commodity code, CPC code, country of origin, quantity,
           weight per, total weight, currency, unit value, sub-total value
  footer   total weight and value, and the customs statement (per customer / destination)
Gross weight = the lines' weight + pallets x the pallet weight (the 21 Sep sample: 6,127 kg + 33 x 25 kg = 6,952 kg).

Where the lines come from (--source):
  access   SDILive, read-only (SDI_SQL_CONN, ApplicationIntent=ReadOnly), with commercial_invoice_access.sql - the
           Access report's own query, from find_commercial_invoice_query.sql (James runs it in SSMS). Until that file
           is in place, this source says it isn't set up.
  x3       Sage X3's pick tickets / deliveries, after go-live (to add with the X3 node names).
  demo     made-up lines, for trying the screen.

Private settings (C:\\ProgramData\\SDI\\commercial_invoice.json, not in git): the customs statement / bank lines and,
per customer, the last EORI, shipped by, Incoterms, reason for sale and statement used (materials come from the parts,
as in Access: 1 Dec) - so the next
invoice for that customer starts with them.

    python commercial_invoice.py lines --picks "40015356, 40015360-40015365" [--source access|x3|demo]
    python commercial_invoice.py make --input invoice.json --out <folder>      (the portal sends this)
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SETTINGS = Path(os.getenv("CI_SETTINGS", r"C:\ProgramData\SDI\commercial_invoice.json"))
ACCESS_SQL = HERE / "commercial_invoice_access.sql"
OPEN_SQL = HERE / "commercial_invoice_open_picks.sql"          # the customer's other picked, not-invoiced pick notes
MAX_PICKS = 500
INCOTERMS = ["EXW", "FCA", "FAS", "FOB", "CFR", "CIF", "CPT", "CIP", "DAP", "DPU", "DDP"]
DEFAULTS = {
    "consignee": "SDI DISPLAYS LTD\nRIDGEFIELD BUSINESS PARK\nNANPANTAN ROAD\nCOPT OAK Nr LOUGHBOROUGH\nLE12 9YE\n"
                 "TEL: +44 (0) 116 2747061\nUNITED KINGDOM",
    "pallet_kg": 25.0, "cpc": "10 00 001", "incoterms": "DDP", "materials": "METAL",
    "reason": "Point of Sale Goods", "statement": "", "shipped_by": [], "raised_by": [], "customers": {},
}


# ------------------------------------------------------------------ pick note numbers
def parse_picks(text):
    """'40015356, 40015360-40015365; 40015370' -> sorted, unique pick note numbers. Ranges run either way."""
    picks, bad = set(), []
    for part in re.split(r"[,;\s]+", str(text or "").strip()):
        if not part:
            continue
        m = re.fullmatch(r"(\d{1,12})\s*(?:-|–|to)\s*(\d{1,12})", part) or re.fullmatch(r"(\d{1,12})", part)
        if not m:
            bad.append(part)
            continue
        a = int(m.group(1))
        b = int(m.group(2)) if m.lastindex == 2 else a
        a, b = min(a, b), max(a, b)
        if b - a + 1 > MAX_PICKS:
            raise ValueError(f"The range {part} has {b - a + 1} pick notes - over {MAX_PICKS}")
        picks.update(range(a, b + 1))
    if bad:
        raise ValueError("Not a pick note number or range: " + ", ".join(bad[:5]))
    if len(picks) > MAX_PICKS:
        raise ValueError(f"{len(picks)} pick notes - over {MAX_PICKS}")
    return sorted(picks)


# ------------------------------------------------------------------ settings (private)
def settings():
    s = dict(DEFAULTS)
    try:
        s.update(json.loads(SETTINGS.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return s


def remember(customer, used):
    """Keep what this customer's invoice used, so the next one starts with it (private file)."""
    s = settings()
    c = s.setdefault("customers", {}).setdefault(customer or "?", {})
    for k in ("eori", "shipped_by", "incoterms", "reason", "statement"):   # materials: from the parts (1 Dec)
        if used.get(k) is not None:
            c[k] = used[k]
    for k in ("shipped_by", "raised_by"):
        v = (used.get(k) or "").strip()
        if v and v not in s[k]:
            s[k] = ([v] + s[k])[:30]
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")


# ------------------------------------------------------------------ where the lines come from
FIELDS = ["pick", "so", "customer_po", "part", "description", "commodity", "cpc", "origin", "qty", "weight_per",
          "currency", "unit_value", "customer", "customer_name", "delivery_address", "invoice_address", "pick_date",
          "materials", "incoterms", "vat_no"]
CURRENCY = {"£": "GBP", "": "GBP", "STG": "GBP", "EURO": "EUR", "€": "EUR", "$": "USD", "US$": "USD"}
MATERIALS = ("METAL", "JOINERY", "ACRYLIC")


def materials_of(lines):
    """'Materials Used' as Access works it out (1 Dec, UDEF_COMMERCIAL_INVOICE): from each part's Metal / Joinery /
    Acrylic flags - not typed. The lines' own materials, in that order, e.g. 'METAL, ACRYLIC'."""
    seen = {m for l in lines for m in MATERIALS if m in str(l.get("materials") or "").upper()}
    return ", ".join(m for m in MATERIALS if m in seen)


def lines_demo(picks):
    """Made-up lines for trying the screen - no real customer, part or price."""
    out = []
    for n, p in enumerate(picks):
        so = 10010000 + p % 1000
        for k in range(1 + n % 3):
            out.append(dict(pick=p, so=str(so), customer_po=f"PO{4800000 + p % 9973}", part=f"DEMO-{100 + k}",
                            description=f"Demo display unit {k + 1}", commodity="9403991090", cpc="",
                            origin="UNITED KINGDOM" if k else "CHINA", qty=10 * (k + 1), weight_per=7.5 + k,
                            materials=MATERIALS[k % 3],
                            currency="EUR", unit_value=88.0 + 10 * k, customer="DEMO100", customer_name="Demo Customer GmbH",
                            delivery_address="Demo Customer GmbH\nc/o Demo Logistics\nDemostrasse 1\n12345 Demostadt\nGermany",
                            invoice_address="Demo Customer GmbH\nInvoice Street 2\n12345 Demostadt\nGermany",
                            pick_date=dt.date.today().isoformat()))
    if out:                                            # Access orders carry carriage as a line (1 Dec): show it
        c = dict(out[0], part="CARRIAGE", description="Carriage", commodity="", origin="", qty=1, weight_per=0,
                 unit_value=125.0, materials="")
        out.insert(1, c)
    return out


def open_picks_demo(picks):
    """Made-up 'other pick notes not yet invoiced' for the same customer, to try the screen."""
    base = min(picks) if picks else 40000000
    return [dict(pick=base + k, pick_date=dt.date.today().isoformat(), so=str(10010000 + (base + k) % 1000), lines=n,
                 customer="DEMO100") for k, n in ((30, 2), (41, 4)) if base + k not in picks]


def _connect():
    conn_str = os.getenv("SDI_SQL_CONN", "")
    if not conn_str:
        raise RuntimeError("No Access connection on the server (SDI_SQL_CONN) - see the Daily Sales set-up")
    if "applicationintent=readonly" not in conn_str.lower().replace(" ", ""):
        conn_str = conn_str.rstrip(";") + ";ApplicationIntent=ReadOnly"
    import pyodbc                                     # only for this source
    return pyodbc.connect(conn_str, readonly=True, timeout=30)


def _query(path, picks):
    """Run a read-only query with one ? per pick note wherever /*PICKS*/ is. Rows as dicts (lower-case names)."""
    sql = path.read_text(encoding="utf-8")
    n = sql.count("/*PICKS*/")
    sql = sql.replace("/*PICKS*/", ",".join("?" * len(picks)))
    with _connect() as cn:
        cur = cn.cursor()
        cur.execute(sql, *(list(picks) * n))
        cols = [c[0].lower() for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def _txt(v):
    return str(v).strip() if v is not None else ""


def _address(r, pre):
    parts = [_txt(r.get(f"{pre}_{k}")) for k in ("name", "1", "2", "3", "4", "postcode", "country")]
    out = []
    for x in parts:                                   # no blanks, no repeats (Access often repeats the postcode)
        if x and x not in out:
            out.append(x)
    return "\n".join(out)


def access_row(r):
    """One SDILive row (commercial_invoice_access.sql) -> one screen line."""
    so = _txt(r.get("so"))
    per = _num(r.get("price_per")) or 1
    mats = [m for m, f in (("METAL", "mat_metal"), ("JOINERY", "mat_joinery"), ("ACRYLIC", "mat_acrylic"))
            if _txt(r.get(f)).upper() == "Y"]
    cur = _txt(r.get("currency"))
    return dict(pick=int(r["pick"]), so=so.lstrip("0") or so, customer_po=_txt(r.get("customer_po")),
                part=_txt(r.get("part")), description=_txt(r.get("description")), commodity=_txt(r.get("commodity")),
                cpc="", origin=_txt(r.get("origin")).upper(), qty=_num(r.get("qty")),
                weight_per=_num(r.get("weight_per")), currency=CURRENCY.get(cur.upper(), cur.upper()),
                unit_value=round(_num(r.get("unit_price")) / per, 5), customer=_txt(r.get("customer")),
                customer_name=_txt(r.get("customer_name")), delivery_address=_address(r, "del"),
                invoice_address=_address(r, "inv"), pick_date=_txt(r.get("pick_date"))[:10],
                materials=", ".join(mats), incoterms=_txt(r.get("incoterms")), vat_no=_txt(r.get("vat_no")))


def lines_access(picks):
    if not ACCESS_SQL.exists():
        raise RuntimeError("The Access query (commercial_invoice_access.sql) is missing from the server's copy")
    return [access_row(r) for r in _query(ACCESS_SQL, picks)]


def open_picks(picks, source="access"):
    """The same customer's other pick notes, picked and not yet invoiced - offered on the screen to add (Access's own
    commercial invoice gathers them from one pick note). [] when there are none or the source can't say."""
    if source == "demo":
        return open_picks_demo(picks)
    if source != "access" or not OPEN_SQL.exists():
        return []
    out = []
    for r in _query(OPEN_SQL, picks):
        so = _txt(r.get("so"))
        out.append(dict(pick=int(r["pick"]), pick_date=_txt(r.get("pick_date"))[:10], so=so.lstrip("0") or so,
                        lines=int(_num(r.get("lines"))), customer=_txt(r.get("customer"))))
    return out


def lines_for(picks, source="access"):
    if source == "demo":
        return lines_demo(picks)
    if source == "access":
        return lines_access(picks)
    if source == "x3":
        raise RuntimeError("Sage X3 pick tickets / deliveries come after go-live (the X3 node names are to confirm)")
    raise RuntimeError(f"Unknown source {source}")


# ------------------------------------------------------------------ the invoice
def _num(v):
    try:
        return float(str(v).replace(",", "")) if v not in (None, "") else 0.0
    except ValueError:
        return 0.0


def make(inp, lines):
    """inp: the header the user typed; lines: from lines_for (with any edits made on the page). Returns the invoice,
    with totals and the checks to look at before it goes out."""
    s = settings()
    picks = sorted({int(l["pick"]) for l in lines if str(l.get("pick", "")).isdigit()}) or inp.get("picks", [])
    custs = sorted({(l.get("customer") or "", l.get("customer_name") or "") for l in lines})
    dels = sorted({(l.get("delivery_address") or "").strip() for l in lines} - {""})
    currs = sorted({l.get("currency") or "" for l in lines} - {""})
    checks = []
    if not lines:
        checks.append(["STOP", "No lines were found for these pick notes"])
    if len(custs) > 1:
        checks.append(["STOP", "The pick notes are for more than one customer: " + ", ".join(c[0] for c in custs)])
    if len(dels) > 1:
        checks.append(["WARN", f"{len(dels)} different delivery addresses - one invoice normally goes to one address"])
    if len(currs) > 1:
        checks.append(["WARN", "More than one currency: " + ", ".join(currs) + " - totals are shown per currency"])
    out_lines, tot_w, tot_q, tot_v = [], 0.0, 0.0, {}
    for l in lines:
        q, wp, uv = _num(l.get("qty")), _num(l.get("weight_per")), _num(l.get("unit_value"))
        row = dict(l, qty=q, weight_per=wp, unit_value=uv, total_weight=round(q * wp, 3), sub_total=round(q * uv, 2),
                   cpc=l.get("cpc") or s["cpc"])
        for f, label in (("commodity", "commodity code"), ("origin", "country of origin")):
            if not (row.get(f) or "").strip():
                checks.append(["WARN", f"Pick {row['pick']} {row['part']}: no {label}"])
        if not wp:
            checks.append(["WARN", f"Pick {row['pick']} {row['part']}: no weight"])
        if not uv:
            checks.append(["WARN", f"Pick {row['pick']} {row['part']}: no unit value"])
        tot_w += row["total_weight"]
        tot_q += q
        tot_v[row.get("currency") or ""] = round(tot_v.get(row.get("currency") or "", 0) + row["sub_total"], 2)
        out_lines.append(row)
    pallets = _num(inp.get("pallets"))
    pallet_kg = _num(inp.get("pallet_kg")) or _num(s["pallet_kg"])
    first = lines[0] if lines else {}
    inv = {
        "invoice_no": (inp.get("invoice_no") or (str(picks[0]) if picks else "")).strip(),
        "picks": picks, "made": dt.datetime.now().isoformat(timespec="seconds"),
        "collection_date": inp.get("collection_date") or first.get("pick_date") or dt.date.today().isoformat(),
        "customer": custs[0][0] if custs else "", "customer_name": custs[0][1] if custs else "",
        "pallets": pallets, "pallet_kg": pallet_kg,
        "net_weight": round(tot_w, 3), "gross_weight": round(tot_w + pallets * pallet_kg, 3),
        "raised_by": inp.get("raised_by", ""), "shipped_by": inp.get("shipped_by", ""),
        "delivery_address": inp.get("delivery_address") or (dels[0] if dels else ""),
        "invoice_address": inp.get("invoice_address") or first.get("invoice_address") or "",
        "consignee": inp.get("consignee") or s["consignee"],
        "incoterms": inp.get("incoterms") or s["incoterms"], "materials": inp.get("materials") or materials_of(lines) or s["materials"],
        "reason": inp.get("reason") or s["reason"], "eori": inp.get("eori", ""),
        "statement": inp.get("statement") if inp.get("statement") is not None else s["statement"],
        "lines": out_lines, "total_qty": tot_q, "total_value": tot_v,
        "sales_orders": sorted({str(l.get("so")) for l in lines if l.get("so")}),
        "checks": checks, "stop": sum(1 for c in checks if c[0] == "STOP"),
    }
    if not inv["eori"]:
        checks.append(["WARN", "No EORI number"])
    return inv


# ------------------------------------------------------------------ Excel, in the Access layout
def write_xlsx(inv, path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    wb = Workbook()
    ws = wb.active
    ws.title = "Commercial invoice"
    thin = Side(style="thin", color="999999")
    box = Border(top=thin, bottom=thin, left=thin, right=thin)
    bold, big = Font(bold=True), Font(bold=True, size=18)
    wrap = Alignment(wrap_text=True, vertical="top")
    widths = [16, 26, 14, 11, 16, 9, 10, 12, 9, 11, 13]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[chr(64 + i)].width = w
    ws["A1"] = "Commercial Invoice"
    ws["A1"].font = big
    hdr = [("Invoice No", inv["invoice_no"]), ("Collection Date", inv["collection_date"]),
           ("Customer", inv["customer_name"] or inv["customer"]), ("Number of Pallets", f"{inv['pallets']:,.2f}"),
           ("Raised by", inv["raised_by"]), ("Total Gross Weight (KG)", f"{inv['gross_weight']:,.2f}"),
           ("Shipped by", inv["shipped_by"]), ("Pick notes", ", ".join(str(p) for p in inv["picks"])),
           ("Sales orders", ", ".join(inv["sales_orders"]))]
    r = 3
    for k, v in hdr:
        ws.cell(r, 1, k).font = bold
        ws.cell(r, 2, v)
        r += 1
    ws.cell(r, 1, "Signature:").font = bold
    r += 2
    for c, (k, v) in zip((1, 4, 7), (("Delivery Address", inv["delivery_address"]), ("Invoice Address", inv["invoice_address"]),
                                       ("Consignee", inv["consignee"]))):
        ws.cell(r, c, k).font = bold
        ws.cell(r + 1, c, v).alignment = wrap
        ws.merge_cells(start_row=r + 1, start_column=c, end_row=r + 1, end_column=c + 2)
    ws.row_dimensions[r + 1].height = 15 * max(1, max(str(inv[k]).count("\n") + 1 for k in ("delivery_address", "invoice_address", "consignee")))
    for i, (k, v) in enumerate((("Incoterms", inv["incoterms"]), ("Materials Used", inv["materials"]),
                                ("Reason for Sale", inv["reason"]), ("EORI", inv["eori"]))):
        ws.cell(r + i, 10, k).font = bold
        ws.cell(r + i, 11, v)
    r += 6
    heads = ["Customer PO", "Part / description", "Commodity Code", "CPC Code", "Country of Origin", "Del Qty",
             "Weight per", "Total Weight", "Currency", "Unit Value", "Sub Total Value"]
    for i, h in enumerate(heads, 1):
        c = ws.cell(r, i, h)
        c.font, c.fill, c.border = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="282928"), box
        c.alignment = Alignment(wrap_text=True)
    r += 1
    for l in inv["lines"]:
        vals = [l.get("customer_po"), f"{l.get('part')}\n{l.get('description') or ''}\nSDI SO no: {l.get('so')}",
                l.get("commodity"), l.get("cpc"), l.get("origin"), l["qty"], l["weight_per"], l["total_weight"],
                l.get("currency"), l["unit_value"], l["sub_total"]]
        for i, v in enumerate(vals, 1):
            c = ws.cell(r, i, v)
            c.border, c.alignment = box, wrap
            if i in (6, 7, 8, 10, 11):
                c.number_format = "#,##0.00"
        ws.row_dimensions[r].height = 45
        r += 1
    ws.cell(r, 7, "Totals").font = bold
    ws.cell(r, 8, inv["net_weight"]).number_format = "#,##0.00"
    ws.cell(r, 8).font = bold
    for i, (cur, v) in enumerate(sorted(inv["total_value"].items())):
        ws.cell(r + i, 10, cur).font = bold
        ws.cell(r + i, 11, v).number_format = "#,##0.00"
        ws.cell(r + i, 11).font = bold
    r += max(2, len(inv["total_value"]) + 1)
    if inv.get("statement"):
        ws.cell(r, 1, inv["statement"]).alignment = wrap
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=11)
        ws.row_dimensions[r].height = 15 * (inv["statement"].count("\n") + 2)
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.save(path)
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("lines")
    a1.add_argument("--picks", required=True)
    a1.add_argument("--source", default="access", choices=("access", "x3", "demo"))
    a2 = sub.add_parser("make")
    a2.add_argument("--input", required=True, help="JSON: {header..., lines: [...]}")
    a2.add_argument("--out", required=True)
    a = ap.parse_args()
    try:
        if a.cmd == "lines":
            picks = parse_picks(a.picks)
            print(json.dumps({"ok": True, "picks": picks, "lines": lines_for(picks, a.source)}, default=str))
        else:
            inp = json.loads(Path(a.input).read_text(encoding="utf-8"))
            inv = make(inp, inp.get("lines", []))
            out = Path(a.out)
            out.mkdir(parents=True, exist_ok=True)
            stem = f"Commercial_invoice_{re.sub(r'[^A-Za-z0-9-]', '', inv['invoice_no']) or 'draft'}_{dt.datetime.now():%Y-%m-%d_%H%M%S}"
            (out / f"{stem}.json").write_text(json.dumps(inv, indent=1, default=str), encoding="utf-8")
            write_xlsx(inv, out / f"{stem}.xlsx")
            print(json.dumps({"ok": True, "name": stem, "stop": inv["stop"], "checks": inv["checks"]}, default=str))
    except (ValueError, RuntimeError) as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
