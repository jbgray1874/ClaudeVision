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
  x3       Sage X3, read-only, the same way Live Orders reads X3: pick tickets / deliveries with their order lines,
           products (commodity code, country of origin, weight) and customers (addresses, Incoterms). To add once the
           X3 data names are found (x3_api.py schema). Nothing here reads Access SupplyChain (James, 1 Dec: like every
           SDI solution, it replicates today's Access process on Sage X3). How Access builds today's invoice - and so
           the rules to rebuild - is in access_reference/.
  demo     made-up lines, for trying the screen.

Private settings (C:\\ProgramData\\SDI\\commercial_invoice.json, not in git): the customs statement / bank lines and,
per customer, the last EORI, shipped by, Incoterms, reason for sale and statement used (materials come from the parts,
as in Access: 1 Dec) - so the next
invoice for that customer starts with them.

    python commercial_invoice.py lines --picks "40015356, 40015360-40015365" [--source x3|demo]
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
    """'40015356, 40015360-40015365; PCK-S01-000123' -> sorted, unique pick note / pick ticket numbers (as text).
    A range is two plain numbers ('40015360-40015365', either way round). Anything else of letters, digits and
    - / _ . is one Sage X3 pick ticket number (1 Dec: X3's format is to confirm with Lee)."""
    picks, bad = set(), []
    for part in re.split(r"[,;\s]+", str(text or "").strip()):
        if not part:
            continue
        m = re.fullmatch(r"(\d{1,12})\s*(?:-|–|to)\s*(\d{1,12})", part)
        if m:
            a, b = sorted((int(m.group(1)), int(m.group(2))))
            if b - a + 1 > MAX_PICKS:
                raise ValueError(f"The range {part} has {b - a + 1} pick notes - over {MAX_PICKS}")
            picks.update(str(x) for x in range(a, b + 1))
        elif re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9\-/_.]{0,29}", part):
            picks.add(part.upper())
        else:
            bad.append(part)
    if bad:
        raise ValueError("Not a pick note number or range: " + ", ".join(bad[:5]))
    if len(picks) > MAX_PICKS:
        raise ValueError(f"{len(picks)} pick notes - over {MAX_PICKS}")
    return sorted(picks, key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else 0, x))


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
          "materials", "incoterms", "vat_no", "eori"]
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
        p = int(p) if str(p).isdigit() else 40000000 + n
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
    nums = [int(p) for p in picks if str(p).isdigit()]
    base = min(nums) if nums else 40000000
    return [dict(pick=str(base + k), pick_date=dt.date.today().isoformat(), so=str(10010000 + (base + k) % 1000),
                 lines=n, customer="DEMO100") for k, n in ((30, 2), (41, 4)) if str(base + k) not in picks]


def _txt(v):
    return str(v).strip() if v is not None else ""


def _address(r, pre):
    """Address lines from parts {pre}_name, _1 .. _4, _postcode, _country - no blanks, no repeats."""
    out = []
    for k in ("name", "1", "2", "3", "4", "postcode", "country"):
        x = _txt(r.get(f"{pre}_{k}"))
        if x and x not in out:
            out.append(x)
    return "\n".join(out)


# ------------------------------------------------------------------ Sage X3 (1 Dec): pick tickets, read-only
# The same rules as today's Access invoice (access_reference/), on Sage X3's data - field names from `x3_api.py fields`
# on We are SDI, none guessed:
#   pick tickets + lines          -> the lines: product, quantity, and the sales order + line they were picked for
#   sales order lines (Live Orders' pull) -> price, currency, the customer's PO
#   products                      -> commodity code (intrastatCommodity), weight (productWeight, kg)
#   routes (Live Orders' pull)    -> materials: the route's work centres M / J / A = Metal / Joinery / Acrylic
#   customers                     -> name, EORI, VAT number
#   deliveries + their address lines -> delivery address, Incoterms, invoiced or not
#   customer addresses + lines    -> invoice address (the customer's default), delivery address before a delivery
# Country of origin isn't on the product in X3's data (SCRUM-374): it comes from the customs register (15 Dec), else
# it shows as missing for Lee to type.


def x3_env():
    """We are SDI until go-live, then live (x3_envs.default). CI_X3_ENV in .env still picks one by hand."""
    if os.getenv("CI_X3_ENV"):
        return os.environ["CI_X3_ENV"]
    folder = str(HERE.parent.parent / "integration" / "x3_api")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import x3_envs
    return x3_envs.default("uat")


PICK_SETS = ["pick_tickets", "pick_ticket_lines", "deliveries", "delivery_address_lines"]   # fresh at every Find
REF_SETS = ["customers", "products_customs", "customer_addresses", "customer_address_lines", "ship_to_addresses"]
FAMILY = {"M": "METAL", "J": "JOINERY", "A": "ACRYLIC"}


def _x3_tools():
    """x3_api (exports folders) and x3_source (reading a pulled data set) from the repo."""
    import importlib.util
    root = HERE.parent.parent
    sys.path.insert(0, str(root / "integration" / "x3_api"))
    import x3_api                                          # noqa: E402
    spec = importlib.util.spec_from_file_location("x3_source", root / "production" / "live_orders" / "x3_source.py")
    xs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(xs)
    return x3_api, xs


def pull_x3(names, env=None, timeout=900):
    """Pull these X3 data sets now (read-only) into today's exports folder. Returns what x3_api said, briefly."""
    import subprocess
    env = env or x3_env()
    api = HERE.parent.parent / "integration" / "x3_api" / "x3_api.py"
    try:
        r = subprocess.run([sys.executable, str(api), "pull", *names, "--env", env], capture_output=True, text=True,
                           timeout=timeout, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    except subprocess.TimeoutExpired:
        return "Sage X3 took too long to answer - the newest earlier pull is used"
    got = [ln.strip() for ln in r.stdout.splitlines() if any(ln.startswith(n + ":") for n in names)]
    if r.returncode and not got:
        return "Sage X3 pull didn't run: " + (r.stderr or r.stdout).strip()[-300:]
    return "; ".join(got)


class X3Data:
    """Each data set from the newest day's pull that has it."""
    def __init__(self, env=None):
        env = env or x3_env()
        x3_api, self.xs = _x3_tools()
        self.root = x3_api.exports_root(env)
        self.days = sorted((d for d in self.root.iterdir() if d.is_dir() and re.fullmatch(r"\d{4}-\d\d-\d\d", d.name)),
                           reverse=True) if self.root.exists() else []
        self.cache, self.when = {}, {}

    def rows(self, name):
        if name not in self.cache:
            self.cache[name] = []
            for d in self.days:
                f = self.xs.find(d, name)
                if f:
                    self.cache[name], self.when[name] = self.xs.read_rows(f), d.name
                    break
        return self.cache[name]

    def has_today(self, name):
        today = dt.date.today().isoformat()
        return any(self.xs.find(d, name) for d in self.days if d.name == today)


def _first(r, *names):
    for n in names:
        if r.get(n) not in (None, ""):
            return r[n]
    return None


def _key(v):
    """An X3 reference as it comes back: 'CUS100', or a composite 'CUS100|ADR01' / 'CUS100~ADR01' - the last part
    is the address code."""
    return str(v or "").strip().upper()


def _lines_of(rows, owner_key, owner):
    got = sorted(((int(_num(r.get("denormalizedIndex"))), _txt(r.get("addressLine"))) for r in rows
                  if _key(r.get(owner_key)) == owner), key=lambda t: t[0])
    return [t for _, t in got if t]


def _addr_block(name, lines, postcode, city, country):
    out = []
    for x in [name, *lines, " ".join(x for x in (_txt(postcode), _txt(city)) if x), _txt(country)]:
        x = _txt(x)
        if x and x.upper() not in (o.upper() for o in out):
            out.append(x)
    return "\n".join(out)


def _x3_context(data):
    """Look-ups shared by lines_x3 and open_picks_x3."""
    so = {(str(_first(r, "salesOrder.id", "salesOrder._id")), str(_num(r.get("lineNumber")))): r for r in data.rows("so_lines")}
    prods = {_key(r.get("code")): r for r in data.rows("products_customs")}
    custs = {_key(_first(r, "_id", "code")): r for r in data.rows("customers")}
    dels = {_key(_first(r, "id", "_id")): r for r in data.rows("deliveries")}
    fam = {}
    for r in data.rows("routes"):
        wc = _txt(_first(r, "mainWorkCenter.code", "workCenter.code"))
        if wc[:1].upper() in FAMILY:
            fam.setdefault(_key(r.get("product.code")), set()).add(FAMILY[wc[:1].upper()])
    return so, prods, custs, dels, fam


# 15 Dec (James Ryan, SCRUM-374: commodity codes for TTI): where Sage X3's product has no commodity code - and it holds
# no country of origin at all - the line takes them from the customs register drawings_from_access.py writes from
# Access's part master (PMA_COMMODITY_CODE, PMA_ANAL_FIELD5, checked: 8 or 10 digits, a 2-letter country, UK as GB).
# Logistics then types only what neither holds (the amber box). Read again whenever the file changes.
CUSTOMS_CSV = Path(os.getenv("CUSTOMS_CSV", r"C:\ProgramData\SDI\customs\product_customs.csv"))
_CUSTOMS = {"mtime": None, "rows": {}}


def customs_register():
    import csv
    try:
        m = CUSTOMS_CSV.stat().st_mtime
    except OSError:
        return {}
    if _CUSTOMS["mtime"] != m:
        out = {}
        try:
            with open(CUSTOMS_CSV, encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f):
                    k = _key(r.get("product"))
                    if k:
                        out[k] = ((r.get("commodity_code") or "").strip(), (r.get("origin") or "").strip())
        except OSError:
            return _CUSTOMS["rows"]
        _CUSTOMS.update(mtime=m, rows=out)
    return _CUSTOMS["rows"]


def lines_x3(picks, env=None, pull=True):
    """The lines of these pick tickets, from Sage X3 (read-only)."""
    notes = []
    if pull:
        notes.append(pull_x3(PICK_SETS, env))
        data = X3Data(env)
        stale = [n for n in REF_SETS if not data.has_today(n)]
        if stale:                                          # customers, products, addresses: once a day is enough
            notes.append(pull_x3(stale, env, timeout=1500))
    data = X3Data(env)
    so, prods, custs, dels, fam = _x3_context(data)
    heads = {_key(_first(r, "id", "_id")): r for r in data.rows("pick_tickets")}
    want = {_key(p) for p in picks}
    addr = {(_key((r.get("customer._id") or "")), _key(r.get("code"))): r for r in data.rows("customer_addresses")}
    out = []
    for r in data.rows("pick_ticket_lines"):
        pick = _key(r.get("pickTicket"))
        if pick not in want or str(r.get("canceledLine") or "").lower() in ("true", "1", "yes"):
            continue
        h = heads.get(pick, {})
        cus = _key(_first(h, "soldToCustomer.code", "soldToCustomer._id"))
        c = custs.get(cus, {})
        son, sol = _txt(r.get("sourcePickTicket")), _txt(r.get("sourcePickTicketLine"))
        o = so.get((son, str(_num(sol)))) or {}
        part = _key(r.get("product.code"))
        pr = prods.get(part, {})
        w = _num(pr.get("productWeight"))
        if _txt(pr.get("weightUnit.code")).upper() in ("G", "GR", "GRAM"):
            w /= 1000
        d = dels.get(_key(h.get("salesDelivery")), {})
        # delivery address: the delivery's own lines, else the customer's ship-to address
        ship = _key(_first(h, "shipToCustomerAddress._id")).replace("~", "|").split("|")[-1]
        if d:
            dl = _lines_of(data.rows("delivery_address_lines"), "id", _key(_first(d, "id", "_id")))
            delivery = _addr_block(c.get("companyName1"), dl, d.get("shipToCustomerPostalCode"),
                                   d.get("shipToCustomerCity"), d.get("shipToCustomerCountryName"))
        else:
            a = addr.get((cus, ship), {})
            al = [t for k_, t in sorted(((int(_num(x.get("denormalizedIndex"))), _txt(x.get("addressLine")))
                                         for x in data.rows("customer_address_lines")
                                         if _key(x.get("customer")) == cus and _key(x.get("code")) == ship))]
            delivery = _addr_block(c.get("companyName1"), al, a.get("zipCode"), a.get("city"), a.get("countryName"))
        default = next((a for (cc, _), a in addr.items() if cc == cus and str(a.get("isDefault")).lower() in ("true", "1")), {})
        il = [t for k_, t in sorted(((int(_num(x.get("denormalizedIndex"))), _txt(x.get("addressLine")))
                                     for x in data.rows("customer_address_lines")
                                     if _key(x.get("customer")) == cus and _key(x.get("code")) == _key(default.get("code"))))]
        invoice = _addr_block(c.get("companyName1"), il, default.get("zipCode"), default.get("city"),
                              default.get("countryName")) if default else ""
        inc = _txt(d.get("incoterm.code")) or next((_txt(x.get("incoterm.code")) for x in data.rows("ship_to_addresses")
                                                    if _key(x.get("customer._id")) == cus
                                                    and _key(x.get("shipToAddress.code")) == ship), "")
        out.append(dict(
            pick=pick, so=son, customer_po=_txt(o.get("salesOrder.customerOrderReference")), part=part,
            description=_txt(r.get("productDescription")) or _txt(pr.get("localizedDescription1")),
            commodity=_txt(pr.get("intrastatCommodity")) or customs_register().get(part, ("", ""))[0], cpc="",
            origin=customs_register().get(part, ("", ""))[1],     # Sage X3 holds no origin on the product (SCRUM-374)
            qty=_num(r.get("quantityInStockUnit")), weight_per=round(w, 4),
            currency=_txt(_first(o, "salesOrder.currency.code", "currency.code")) or "GBP",
            unit_value=_num(o.get("grossPrice")), customer=cus, customer_name=_txt(c.get("companyName1")),
            delivery_address=delivery, invoice_address=invoice,
            pick_date=_txt(_first(h, "shipmentDate", "deliveryDate"))[:10],
            materials=", ".join(m for m in MATERIALS if m in fam.get(part, set())), incoterms=inc,
            vat_no=_txt(_first(c, "europeanUnionVatNumber", "vatNumber")),
            eori=_txt(c.get("economicOperatorRegistrationAndIdNumber"))))
    return out, [n for n in notes if n]


def open_picks_x3(picks, lines, env=None):
    """The same customer's other pick tickets that aren't invoiced yet (no delivery, or a delivery not invoiced)."""
    if not lines:
        return []
    data = X3Data(env)
    dels = {_key(_first(r, "id", "_id")): r for r in data.rows("deliveries")}
    cust = lines[0].get("customer")
    count = {}
    for r in data.rows("pick_ticket_lines"):
        count[_key(r.get("pickTicket"))] = count.get(_key(r.get("pickTicket")), 0) + 1
    out, have = [], {_key(p) for p in picks}
    for h in data.rows("pick_tickets"):
        pid = _key(_first(h, "id", "_id"))
        if pid in have or _key(_first(h, "soldToCustomer.code", "soldToCustomer._id")) != cust:
            continue
        d = dels.get(_key(h.get("salesDelivery")), {})
        if d and str(d.get("isInvoiced")).lower() in ("true", "1", "yes"):
            continue
        so = next((_txt(r.get("sourcePickTicket")) for r in data.rows("pick_ticket_lines")
                   if _key(r.get("pickTicket")) == pid), "")
        out.append(dict(pick=pid, pick_date=_txt(_first(h, "shipmentDate", "deliveryDate"))[:10], so=so,
                        lines=count.get(pid, 0), customer=cust))
    return sorted(out, key=lambda x: x["pick"])[:50]


def open_picks(picks, source="x3", lines=None):
    """The same customer's other pick notes, picked and not yet invoiced - offered on the screen to add, as Access's
    own invoice gathers them from one pick note (access_reference/)."""
    if source == "demo":
        return open_picks_demo(picks)
    return open_picks_x3(picks, lines or []) if source == "x3" else []


CARRIAGE = re.compile(r"^CARRIAGE", re.I)


def is_carriage(line):
    """Lee, 2 Dec: "Carriage is not something we add to a commercial invoice, the invoice only covers the sale of
    physical goods ... can you write something in, so carriage is never pulled through?" - a CARRIAGE part, or a line
    described as carriage."""
    return bool(CARRIAGE.match(str(line.get("part") or "").strip())
                or str(line.get("description") or "").strip().lower().startswith("carriage"))


def lines_for(picks, source="x3"):
    """(lines, notes). Carriage lines are never pulled through (Lee, 2 Dec)."""
    if source == "demo":
        lines, notes = lines_demo(picks), []
    elif source == "x3":
        lines, notes = lines_x3(picks)
    else:
        raise RuntimeError(f"Unknown source {source}")
    keep = [l for l in lines if not is_carriage(l)]
    if len(keep) < len(lines):
        n = len(lines) - len(keep)
        notes = list(notes) + [f"{n} carriage line{'s' if n > 1 else ''} left off - a commercial invoice covers the "
                               "physical goods only"]
    return keep, notes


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
    lines = [l for l in lines if not is_carriage(l)]   # never on a commercial invoice (Lee, 2 Dec)
    pk = lambda x: (not str(x).isdigit(), int(x) if str(x).isdigit() else 0, str(x))
    picks = sorted({str(l["pick"]) for l in lines if l.get("pick") not in (None, "")}, key=pk) \
        or [str(x) for x in inp.get("picks", [])]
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
    if inv.get("raised_by"):                           # Lee, 2 Dec: signed electronically by the raised-by name
        ws.cell(r, 2, f"{inv['raised_by']} (signed electronically)")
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
    a1.add_argument("--source", default="x3", choices=("x3", "demo"))
    a2 = sub.add_parser("make")
    a2.add_argument("--input", required=True, help="JSON: {header..., lines: [...]}")
    a2.add_argument("--out", required=True)
    a = ap.parse_args()
    try:
        if a.cmd == "lines":
            picks = parse_picks(a.picks)
            got, notes = lines_for(picks, a.source)
            print(json.dumps({"ok": True, "picks": picks, "lines": got, "notes": notes}, default=str))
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
