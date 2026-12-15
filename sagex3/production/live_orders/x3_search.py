"""SDI Sage X3 Search (2 Dec 2026) - search parts, explore any part's BOM and route, and look up purchase and sales
orders, from the Sage X3 data Live Orders already pulls. Read-only: nothing here changes Sage X3.

Dave, 2 Dec: "The search function on SAGE is not great - could SDI Intelligence have a search function for PARTS LIST
similar to the below? Access is very good for searching for items using multiple column searching (same required for
Purchase Order List and Sales Order List)." James: "explore the BOMs and Routes for a given part ... for any part.
Sage X3 doesn't have this level of detail ... in the same screen, lower down."

    parts(data)        one row per part: descriptions, category, drawing, made / bought, physical, free, due in on POs,
                       needed for sales, needed for works orders, due in on works orders, BOM, route, revision seen
    explore(data, c)   one part: its multi-level BOM (quantities per one of the part), where it's used, its route,
                       and its open works orders, sales-order and purchase-order lines
    pos(data), sos(data)   every purchase / sales order line in the pull (open and closed), for the PO and SO lists

The figures follow the same rules as Live Orders and Prototype Orders (stock status A is free, less allocated; planned
and suggested works orders left out). Material cost isn't in the Sage X3 data we read, so it isn't shown.

    python x3_search.py --exports <folder> [--part CODE]          (a test copy)
"""
import argparse
import collections
import csv
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prototype_orders  # noqa: E402
from prototype_orders import closed, day, exports_root, g, made_bought, newest, num, q, rows_of, yes  # noqa: E402

SETS = ["products", "stock", "po_lines", "so_lines", "wo_products", "wo_materials", "boms", "routes", "customers",
        "work_centres", "sales_invoices", "sales_invoice_lines",   # 4 Dec: invoices (pulled by Daily Sales' Build)
        "product_groups"]          # 8 Dec (SCRUM-382): the products' statistical groups in Sage X3 (x3_api.py)


# 8 Dec (the real-time cache): what the portal's route may ask this module for (so a new list needs no change to the
# route, and no restart), and which of them are answered fresh every time, without building the screen's data first.
WHATS = ("parts", "pos", "sos", "invs", "groups", "live", "cs", "dni", "pf", "fgsl", "partso", "mrp")
FRESH = ("pf", "partso")   # 15 Dec: partso too - its Access copy refreshes on its own clock       # 14 Dec: worked out on every ask (light), so a payment read or a mark shows at once
NOCACHE = ("live",)


def live(env):
    """How current this screen's data is: when the copy was last brought up to date with Sage X3, whether the
    portal's real-time worker is running (started here if it isn't), and a version that changes when any of this
    screen's data sets changes - the page polls this and refreshes its lists when the version moves."""
    import x3_live
    x3_live.start(env)
    return x3_live.status(env, SETS)


def live_start():
    """Start the real-time workers for both environments (the portal calls this when the service starts)."""
    import x3_live
    return x3_live.start_all()


# 14 Dec (Dave: drawing number and revision from the product's SDI Drawing Number / SDI Revision Number boxes, not from
# the code or a description): Sage X3's API has no drawing fields, so - as Live Orders - Search reads SDI Intelligence's
# drawing register: Access's part master for existing parts (drawings_from_access.py), the estimate's Drawing No. and
# Rev for new ones (Estimate -> Sage X3). Read again whenever the file changes. Blank when the part has no drawing.
# The portal loads this file afresh on every call, so the copy read is kept outside it (in sys.modules) and only read
# again when the file's time changes; the portal's Search cache key includes that time, so a new register shows at once.
DRAWINGS_CSV = Path(os.environ.get("DRAWINGS_CSV", r"C:\ProgramData\SDI\drawings\product_drawings.csv"))
_HOLD = sys.modules.get("_sdi_drawing_register")
if _HOLD is None:
    import types
    _HOLD = sys.modules["_sdi_drawing_register"] = types.ModuleType("_sdi_drawing_register")
    _HOLD.state = {"mtime": None, "rows": {}}
_DRG = _HOLD.state


def _mtime(path):
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def drawings_mtime():
    """When the registers the screen reads beside Sage X3 last changed - the drawing register and (15 Dec) the customs
    register. The portal's Search cache key includes it, so a new copy of either shows at once, with no restart."""
    return (_mtime(DRAWINGS_CSV), _mtime(CUSTOMS_CSV))


def drawing_register():
    m = _mtime(DRAWINGS_CSV)
    if m is None:
        return {}
    if _DRG["mtime"] != m:
        out = {}
        try:
            with open(DRAWINGS_CSV, encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f):
                    k = (r.get("product") or "").strip()
                    d, v = (r.get("drawing") or "").strip(), (r.get("revision") or "").strip()
                    if k and (d or v):
                        out[k] = (d, v)
        except OSError:
            return _DRG["rows"]
        _DRG.update(mtime=m, rows=out)
    return _DRG["rows"]


# 15 Dec (James Ryan, SCRUM-374: commodity codes for TTI): a part's commodity code and country of origin. Sage X3's own
# commodity code on the product first (intrastatCommodity, in the product pull when this Sage X3 offers it); else the
# customs register drawings_from_access.py writes from Access's part master (PMA_COMMODITY_CODE, PMA_ANAL_FIELD5), checked
# (8 or 10 digits; a 2-letter country, UK as GB). Sage X3 holds no country of origin on the product, so origin is the
# register's. Acuity's product template has no column for either yet, so most parts show Access's until it does.
CUSTOMS_CSV = Path(os.environ.get("CUSTOMS_CSV", r"C:\ProgramData\SDI\customs\product_customs.csv"))
if not hasattr(_HOLD, "cstate"):
    _HOLD.cstate = {"mtime": None, "rows": {}}
_CUS = _HOLD.cstate


def customs_register():
    m = _mtime(CUSTOMS_CSV)
    if m is None:
        return {}
    if _CUS["mtime"] != m:
        out = {}
        try:
            with open(CUSTOMS_CSV, encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f):
                    k = (r.get("product") or "").strip()
                    cc, co = (r.get("commodity_code") or "").strip(), (r.get("origin") or "").strip()
                    if k and (cc or co):
                        out[k] = (cc, co, (r.get("check") or "").strip())
        except OSError:
            return _CUS["rows"]
        _CUS.update(mtime=m, rows=out)
    return _CUS["rows"]


def customs_of(D, code):
    """-> (commodity code, origin, where the code came from: "Sage X3" / "Access" / "")."""
    x3 = str(g(D.prod.get(code, {}), "intrastatCommodity", "intrastatCommodity.code") or "").strip()
    reg = customs_register().get(code, ("", "", ""))
    if x3:
        return x3, reg[1], "Sage X3"
    return reg[0], reg[1], ("Access" if reg[0] or reg[1] else "")


def customers_of(D, code, most=6):
    """The customers on the part's open sales orders and those invoiced it in the last 12 months (codes)."""
    c = sorted({x for x in (D.cust_open.get(code, set()) | D.sold_to.get(code, set())) if x})
    return ", ".join(c[:most]) + (f" +{len(c) - most}" if len(c) > most else "")


def drawing_of(code):
    return drawing_register().get(code, ("", ""))[0]


def rev_of(D, code):
    """The drawing's revision; where it has none, the version on the part's open works / sales orders."""
    return drawing_register().get(code, ("", ""))[1] or D.rev.get(code, "")


# 10 Dec (Selina: "being able to see the Access Supply Chain purchase and sales order numbers still through our search
# tool, as Sage assigns their new codes"): the legacy-number register legacy_numbers.py builds after each load - each
# Access order paired with the Sage X3 order made from it. The environment's own copy (legacy_numbers_mig.csv /
# _uat.csv) wins. Read whenever the screen's data is read again (any Sage X3 change, or a new copy of this file).
REGISTER = Path(os.environ.get("LEGACY_NUMBERS", r"C:\ProgramData\SDI\legacy_numbers\legacy_numbers.csv"))


def access_numbers(env):
    """-> ({"SO": {Sage X3 order: "Access no(s)"}, "PO": {...}}, the register file or None). Codes only, read-only."""
    out = {"SO": {}, "PO": {}}
    regs = ([REGISTER.with_name(f"{REGISTER.stem}_{env}{REGISTER.suffix}")] if env else []) + [REGISTER]
    reg = next((r for r in regs if r.exists()), None)
    if not reg:
        return out, None
    import csv
    seen = collections.defaultdict(list)
    with open(reg, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            k, a, x = (str(r.get(c) or "").strip() for c in ("Kind", "Access number", "X3 number"))
            if a and (r.get("How matched") or "").startswith("Candidate"):   # 15 Dec: the register isn't certain
                a += "?"
            if k in out and a and x and a not in seen[(k, x)]:
                seen[(k, x)].append(a)
    for (k, x), acc in seen.items():
        out[k][x] = ", ".join(acc)
    return out, reg


class Data:
    """The newest pull of each data set for one environment, read once and indexed."""

    def __init__(self, root):
        self.root = Path(root)
        try:
            env = _env_of(root) or ""
        except Exception:                               # noqa: BLE001 - no X3 settings here (tests): the shared copy
            env = ""
        self.env = env
        self.access, self.register = access_numbers(env)
        self.files = {n: newest(root, n) for n in SETS}
        d = {n: rows_of(f) for n, f in self.files.items()}
        self.prod = {}
        for r in d["products"]:
            c = str(g(r, "code")).strip()
            if c:
                self.prod[c] = r
        self.cust = {str(g(r, "_id", "code")): g(r, "companyName1", "shortCompanyName") for r in d["customers"]}
        self.wc = {str(g(r, "code")): g(r, "description") for r in d["work_centres"]}
        # stock: physical (every status), free (status A less allocated)
        self.phys, self.free, self.alloc = collections.Counter(), collections.Counter(), collections.Counter()
        for r in d["stock"]:
            # 10 Dec: Sage X3's stock product key is "<code>|<site>" (SDI Mig pull) - the part code is before the |
            p = str(g(r, "product.code", "product._id")).strip().split("|")[0]
            qty = num(r.get("quantityInStockUnit"))
            self.phys[p] += qty
            if str(g(r, "status.code", "status")).upper() in ("A", ""):
                self.free[p] += qty - num(r.get("allocatedQuantity"))
                self.alloc[p] += num(r.get("allocatedQuantity"))
        # BOMs (first BOM code of each parent, as Live Orders) and where-used
        alt, self.bom, self.used_in = {}, collections.defaultdict(list), collections.defaultdict(set)
        for r in d["boms"]:
            par, cpn = str(g(r, "parentProduct.code")).strip(), str(g(r, "componentProduct.code")).strip()
            if not par or not cpn:
                continue
            a = str(g(r, "bomCode._id", "bomCode") or "")
            alt.setdefault(par, a)
            if a == alt[par]:
                self.bom[par].append(dict(seq=g(r, "sequence"), cpn=cpn, qty=num(g(r, "linkQuantity", "linkQuantityInBomUnit")),
                                          unit=g(r, "unit.code"), start=day(r.get("validityStartDate")),
                                          end=day(r.get("validityEndDate"))))
            self.used_in[cpn].add(par)
        for v in self.bom.values():
            v.sort(key=lambda x: num(x["seq"]))
        self.route = collections.defaultdict(list)
        for r in d["routes"]:
            p = str(g(r, "product.code")).strip()
            if p:
                self.route[p].append(r)
        for v in self.route.values():
            v.sort(key=lambda r: num(r.get("operationNumber")))
        # 4 Dec (Sue, CSQ-13: ordered, delivered, outstanding AND invoiced on one screen): the quantity invoiced per
        # sales order line, from the newest invoice lines Daily Sales' Build pulled (x3Sales.salesInvoiceLine:
        # salesOrder { id } salesOrderLineNumber quantityInSalesUnitInvoiced). A credit note's lines count back.
        # None when no invoice lines have been pulled, so the column shows blank rather than a false 0.
        credit = {str(g(r, "id")) for r in d["sales_invoices"]
                  if str(r.get("debitOrCredit")).strip() in ("-1", "credit") or "credit" in str(r.get("category")).lower()}
        self.invoiced = collections.Counter() if d["sales_invoice_lines"] else None
        # 9 Dec (James: "SDI Search is Sue's and Selina's ... should cover customers and their invoices"): the invoice
        # headers and lines kept for the Customer invoices list
        self.inv_head = {str(g(r, "id")): r for r in d["sales_invoices"]}
        self.credit, self.inv_lines = credit, d["sales_invoice_lines"]
        # 8 Dec (SCRUM-382, the Groups tab): quantity sold per part in the last 3 and 12 months, and who it was sold to
        self.sold3, self.sold12 = collections.Counter(), collections.Counter()
        self.sold_to = collections.defaultdict(set)
        d3, d12 = (str(dt.date.today() - dt.timedelta(days=n)) for n in (91, 365))
        for r in d["sales_invoice_lines"]:
            k = (str(g(r, "salesOrder.id", "salesOrder")).strip(), str(g(r, "salesOrderLineNumber")).strip())
            sign = -1 if str(g(r, "salesInvoice.id", "salesInvoice")) in credit else 1
            qty = sign * num(r.get("quantityInSalesUnitInvoiced"))
            if k[0]:
                self.invoiced[k] += qty
            p, when = str(g(r, "product.code")).strip(), day(r.get("invoiceDate"))
            if p and when >= d12:
                self.sold12[p] += qty
                self.sold_to[p].add(str(g(r, "billToCustomer._id", "billToCustomer")).strip())
                if when >= d3:
                    self.sold3[p] += qty
        self.groups, self.group_desc, self.group_cols = _groups_of(d["product_groups"])
        self.issued = collections.Counter()           # issued (consumed) to works orders, as Sage X3 holds it
        for r in d["wo_materials"]:
            self.issued[str(g(r, "product.code")).strip()] += num(r.get("consumedQuantity"))
        self.n_so, self.n_po, self.n_wo = collections.Counter(), collections.Counter(), collections.Counter()
        self.cust_open = collections.defaultdict(set)
        # orders
        self.so, self.po, self.wo, self.wom = d["so_lines"], d["po_lines"], d["wo_products"], d["wo_materials"]
        self.on_po, self.for_sales = collections.Counter(), collections.Counter()
        self.for_wo, self.on_wo, self.rev = collections.Counter(), collections.Counter(), {}
        for r in self.po:
            if not (yes(r.get("isClosed")) or closed(r.get("lineStatus"))):
                self.on_po[str(g(r, "product.code")).strip()] += max(0.0, _po_left(r))
                self.n_po[str(g(r, "product.code")).strip()] += 1
        for r in self.so:
            if not closed(r.get("lineStatus")):
                p = str(g(r, "product.code")).strip()
                self.for_sales[p] += max(0.0, num(r.get("quantityInSalesUnitOrdered")) - num(r.get("quantityInSalesUnitDelivered")))
                self.n_so[p] += 1
                self.cust_open[p].add(str(g(r, "soldToCustomer._id", "soldToCustomer.code", "soldToCustomer")).strip())
                if g(r, "majorProductVersion.code"):
                    self.rev.setdefault(p, g(r, "majorProductVersion.code"))
        open_wo = set()
        for r in self.wo:
            st = str(g(r, "workOrderStatus")).lower()
            if closed(r.get("lineStatus")) or closed(st) or st in ("planned", "suggested", "2", "3"):
                continue
            p = str(g(r, "product.code")).strip()
            open_wo.add(str(g(r, "workOrder.number", "workOrder")))
            self.on_wo[p] += _wo_left(r)
            self.n_wo[p] += 1
            if g(r, "majorProductVersion.code"):
                self.rev[p] = g(r, "majorProductVersion.code")      # a works order's version wins
        for r in self.wom:
            wo = str(g(r, "number.number", "workOrder.number", "number"))
            if wo in open_wo and not closed(r.get("materialStatus")):
                self.for_wo[str(g(r, "product.code")).strip()] += max(0.0, num(r.get("requiredQuantity"))
                                                                       - num(r.get("consumedQuantity")))
        self.days = {n: f.parent.name for n, f in self.files.items() if f}


def _groups_of(rows):
    """8 Dec (SCRUM-382): the products' statistical groups as Sage X3 gives them - one row per product and group field
    (x3MasterData.productStatisticalGroups: code, denormalizedIndex, statisticalGroup { code description }) ->
    ({part: {field no.: value}},
    {(field no., value): description}, the columns seen). Field numbers 1-5, whether X3 counts them from 0 or 1."""
    out, desc = collections.defaultdict(dict), {}
    cols = sorted({k for r in rows for k in r})
    idx = {str(r.get("denormalizedIndex")).strip() for r in rows if r.get("denormalizedIndex") not in (None, "")}
    first = 0 if "0" in idx else 1
    for r in rows:
        p = str(g(r, "code", "product.code", "product._id", "product")).strip()
        v = str(g(r, "statisticalGroup.code", "statisticalGroup._id", "value.code", "value._id", "value")).strip()
        if not p or not v or r.get("denormalizedIndex") in (None, ""):
            continue
        n = int(num(r.get("denormalizedIndex"))) - first + 1
        out[p][n] = v
        t = g(r, "statisticalGroup.description", "value.description", "value.localizedDescription")
        if t:
            desc[(n, v)] = str(t)
    return out, desc, cols


def _wo_left(r):
    if r.get("remainingQuantity") not in (None, ""):
        return max(0.0, num(r.get("remainingQuantity")))
    return max(0.0, num(r.get("expectedQuantity")) - num(r.get("totalCompletedQuantity")))


def _po_left(r):
    if r.get("remainingQuantityToReceiveInPurchaseUnit") not in (None, ""):
        return num(r.get("remainingQuantityToReceiveInPurchaseUnit"))
    return num(r.get("quantityInPurchaseUnitOrdered")) - num(r.get("quantityInPurchaseUnitReceived"))


def _mb(p):
    """4 Dec (Sue): by the category - FGML / PHANT made in-house, FGSL / RAWML bought out. X3 flags FGSL products
    as manufactured too, so the flags alone showed bought-out parts as Made."""
    made, bought = made_bought(g(p, "productCategory.code"), yes(p.get("isManufactured")), yes(p.get("isPurchased")))
    return "Made in-house" if made else "Bought out" if bought else ""


def descriptions(p):
    """8 Dec (Dave: "Could we combine these boxes into one search box? To me Description is one thing - it's just that
    Sage splits it into 3 boxes"): Sage X3's three description fields as ONE description - each in its own words, in
    order, leaving out any that only repeats text another already holds (same text, or contained in a longer one), so
    nothing is lost and nothing shows twice. One search box then finds a word from any of the three."""
    return _unique(_boxes(p))


def _boxes(p):
    return [" ".join(str(g(p, f"localizedDescription{i}") or "").split()) for i in (1, 2, 3)]


def _cont(prev, t):
    """9 Dec (Sue, CSQ-51): the migration runs a name over 30 characters on into the next description box, cut at a word
    break - so a box whose first word wouldn't have fitted on the box before may be continuing it (or the box before was
    simply cut at 30, as vw_ITM did)."""
    return bool(prev) and bool(t) and len(prev) + 1 + len(t.split()[0]) > 30


def _unique(texts):
    """Each text in its own words, in order, leaving out any that only repeats another (same, or inside a longer one)."""
    ds = [" ".join(str(t or "").split()) for t in texts]
    keep = []
    for i, d in enumerate(ds):
        low = d.lower()
        if d and not any(o and j != i and low in o.lower() and (low != o.lower() or j < i) for j, o in enumerate(ds)):
            keep.append(d)
    return keep


def line_description(D, r):
    """8 Dec (Sue, Customer Services: orders "not showing Description 3 field which Is main description"): an order
    line's description is what Sage X3 copied from the product's Description 1 - for a customer's standard-line products
    (124 in SDI Mig's data) that's "STANDARD LINE", Access's Description 1 carried across as it was; the product's name is
    in Description 3. So the order and PO lists show the line's own text, then the product's three descriptions, repeats
    left out ("STANDARD LINE · <the product's name>") - and a search finds a word from any of them."""
    # 9 Dec (Sue: "we don't need Standard line on the information for the customer - just actual description ...
    # Standard line is just a grouping we use"): a grouping label (a Description 2 shared by many products, or one the
    # product's Description 1 merely repeats - "STANDARD LINE", "BOM-0009 STANDARD LINE", "A Line") is left out, so the
    # line shows the product's name; if nothing else is left, the line's own text stays
    prod = D.prod.get(str(g(r, "product.code")).strip(), {})
    labels = _group_labels(D) | ({_bare(g(prod, "localizedDescription2"))}
                                 if _bare(g(prod, "localizedDescription1")) == _bare(g(prod, "localizedDescription2")) else set())
    labels.discard("")
    texts = _unique([g(r, "productDescriptionInUserLanguage")] + _boxes(prod))
    kept = [t for t in texts if _bare(t) not in labels]
    return " · ".join(kept or texts)


def shown(D, p):
    """9 Dec (Sue, on the Parts list: "Still showing for me as below"): a product's descriptions as shown on every list,
    without a grouping label (STANDARD LINE, A Line ...) - the same rule as the order lines; all of them if that would leave
    nothing. The grouping is reported under Product groups."""
    labels = _group_labels(D) | ({_bare(g(p, "localizedDescription2"))}
                                 if _bare(g(p, "localizedDescription1")) == _bare(g(p, "localizedDescription2")) else set())
    labels.discard("")
    ds = descriptions(p)
    return [t for t in ds if _bare(t) not in labels] or ds


def _first(D, p):
    """The first description that isn't a grouping label (BOM and where-used lines show one description)."""
    ds = shown(D, p)
    return ds[0] if ds else ""


def _bare(t):
    """A description without a leading BOM reference ("BOM-0009 STANDARD LINE" -> "STANDARD LINE"), in capitals."""
    return re.sub(r"^BOM-?\d+\s*", "", " ".join(str(t or "").split()), flags=re.I).upper()


def _group_labels(D):
    """Descriptions used as a grouping in Access (Description 2 shared by 10 or more products), worked out once.
    9 Dec (CSQ-51): a long name now runs on into Description 2 (and 3), and the group moves to Description 3 - so a
    Description 2 or 3 shared by 10 or more products counts, as long as at least 2 of them don't follow a full box (see
    _cont): the tail of a long name ("BZP", "BLACK") is never a group. A Description 3 group is short (20 characters at
    most - STANDARD LINE, A LINE, HORTI) and never some product's Description 1 (a name)."""
    if getattr(D, "_labels", None) is None:
        n, free, d1s = collections.Counter(), collections.Counter(), set()
        for p in D.prod.values():
            b = _boxes(p)
            d1s.add(_bare(b[0]))
            for i in (1, 2):
                t = _bare(b[i])
                n[i, t] += 1
                free[i, t] += not _cont(b[i - 1], b[i])
        D._labels = {t for (i, t), k in n.items()
                     if t and k >= 10 and free[i, t] >= 2 and (i == 1 or (t not in d1s and len(t) <= 20))}
    return set(D._labels)


PART_COLS = [("Part", "t"), ("Description", "t"), ("Category", "t"),
             ("Drawing", "t"), ("Rev", "t"), ("Made / bought", "t"), ("Unit", "t"), ("Physical", "n"),
             ("Free", "n"), ("Due in on POs", "n"), ("Needed for sales", "n"), ("Needed for works orders", "n"),
             ("Due in on works orders", "n"), ("BOM", "t"), ("Route", "t"), ("Status", "t"),
             # 15 Dec (SCRUM-374): customs details, and who buys it - filter Commodity code with "=" for the blanks
             ("Commodity code", "t"), ("Origin", "t"), ("Customs from", "t"), ("Customers", "t")]


def parts(D):
    codes = set(D.prod) | set(D.phys) | set(D.on_po) | set(D.for_sales) | set(D.on_wo)
    rows = []
    for c in sorted(codes):
        p = D.prod.get(c, {})
        rows.append([c, " · ".join(shown(D, p)), g(p, "productCategory.code"), drawing_of(c), rev_of(D, c), _mb(p), g(p, "stockUnit.code"),
                     q(D.phys[c]), q(D.free[c]), q(D.on_po[c]), q(D.for_sales[c]), q(D.for_wo[c]), q(D.on_wo[c]),
                     "Y" if D.bom.get(c) else "", "Y" if D.route.get(c) else "",
                     g(p, "productStatus") if p else "not in the product list",
                     *customs_of(D, c), customers_of(D, c)])
    return dict(cols=PART_COLS, rows=rows)


PO_COLS = [("PO", "t"), ("Line", "t"), ("Supplier", "t"), ("Order date", "d"), ("Part", "t"), ("Description", "t"),
           ("Ordered", "n"), ("Received", "n"), ("Left to receive", "n"), ("Unit", "t"), ("Expected", "d"),
           ("Price", "n"), ("Currency", "t"), ("Open", "t"), ("Line status", "t"), ("Project", "t"), ("Access PO", "t")]


def pos(D):
    rows = []
    for r in D.po:
        op = not (yes(r.get("isClosed")) or closed(r.get("lineStatus")))
        rows.append([str(g(r, "purchaseOrder.id", "purchaseOrder")), g(r, "lineNumber"),
                     str(g(r, "orderFromSupplier._id", "orderFromSupplier")), day(r.get("orderDate")),
                     str(g(r, "product.code")), line_description(D, r),
                     q(num(r.get("quantityInPurchaseUnitOrdered"))), q(num(r.get("quantityInPurchaseUnitReceived"))),
                     q(max(0.0, _po_left(r)) if op else 0), g(r, "purchaseUnit.code"), day(r.get("expectedReceiptDate")),
                     num(r.get("grossPrice")), g(r, "currency.code"), "Y" if op else "", g(r, "lineStatus"),
                     g(r, "project.id"), D.access["PO"].get(str(g(r, "purchaseOrder.id", "purchaseOrder")).strip(), "")])
    rows.sort(key=lambda x: (x[0], num(x[1])), reverse=False)
    return dict(cols=PO_COLS, rows=rows)


SO_COLS = [("SO", "t"), ("Line", "t"), ("Customer", "t"), ("Customer name", "t"), ("Customer ref", "t"),
           ("Order date", "d"), ("Required", "d"), ("Ship date", "d"), ("Part", "t"), ("Description", "t"), ("Rev", "t"),
           ("Ordered", "n"), ("Delivered", "n"), ("Outstanding", "n"), ("Invoiced", "n"), ("Unit", "t"), ("Price", "n"),
           ("Currency", "t"), ("Open", "t"), ("Line status", "t"), ("Project", "t"), ("Loaded by", "t"), ("Access SO", "t")]


def sos(D):
    rows = []
    for r in D.so:
        cust = str(g(r, "soldToCustomer._id", "soldToCustomer.code", "soldToCustomer"))
        out = max(0.0, num(r.get("quantityInSalesUnitOrdered")) - num(r.get("quantityInSalesUnitDelivered")))
        op = not closed(r.get("lineStatus")) and out > 0
        so, ln = str(g(r, "salesOrder.id", "salesOrder")).strip(), str(g(r, "lineNumber")).strip()
        inv = "" if D.invoiced is None else q(D.invoiced.get((so, ln), 0.0))
        rows.append([str(g(r, "salesOrder.id", "salesOrder")), g(r, "lineNumber"), cust, D.cust.get(cust, ""),
                     g(r, "salesOrder.customerOrderReference"), day(r.get("orderDate")),
                     day(r.get("requestedDeliveryDate")), day(r.get("shipmentDate")), str(g(r, "product.code")),
                     line_description(D, r), g(r, "majorProductVersion.code"),
                     q(num(r.get("quantityInSalesUnitOrdered"))), q(num(r.get("quantityInSalesUnitDelivered"))), q(out), inv,
                     g(r, "salesUnit.code"), num(r.get("grossPrice")), g(r, "salesOrder.currency.code", "currency.code"),
                     "Y" if op else "", g(r, "lineStatus"), g(r, "project.id"), g(r, "_createUser.code", "_createUser.name"),
                     D.access["SO"].get(so, "")])
    rows.sort(key=lambda x: (x[0], num(x[1])))
    return dict(cols=SO_COLS, rows=rows)



# 10 Dec (Selina, Customer Services - SCRUM-409 / 407 / 405): every sales order line still to deliver or still to
# invoice, with what can go out now. Free stock (status A less allocated) is shared out to the open lines in required-
# date order, so two lines never count the same stock. Read-only.
CS_COLS = [("SO", "t"), ("Line", "t"), ("Access SO", "t"), ("Customer", "t"), ("Customer name", "t"), ("Customer PO", "t"),
           ("Order date", "d"), ("Required", "d"), ("Ship date", "d"), ("Part", "t"), ("Description", "t"),
           ("Made / bought", "t"),
           ("Ordered", "n"), ("Delivered", "n"), ("Outstanding", "n"), ("Invoiced", "n"), ("Delivered not invoiced", "n"),
           ("Unit", "t"), ("Price", "n"), ("Currency", "t"), ("Outstanding value", "n"), ("DNI value", "n"),
           ("Shipped", "t"), ("Ready", "t"), ("Can go now", "n"), ("Works orders", "t"), ("Due", "t"), ("Project", "t"),
           ("Loaded by", "t"), ("Checks", "t")]


# 14 Dec (SCRUM-365, Selina 17 Nov: "show whether the part is Manufactured, Purchased or Ignored (design / installation
# lines), as Access does"): made / bought by the product's category (_mb), and a service line - carriage, delivery,
# installation, design or artwork, the codes Marc listed (SCRUM-412) - shown as Service, as Access's "Ignored".
SERVICE = re.compile(r"CARRIAGE|DELIVERY|INSTALL|DESIGN|ARTWORK", re.I)


def made_label(D, p):
    """By the part code only (a description can mention "delivery" on a real product)."""
    return "Service" if SERVICE.search(p or "") else _mb(D.prod.get(p, {}))


def _due_bucket(req, today):
    if not req:
        return "No date"
    d = dt.date.fromisoformat(req)
    mon = today - dt.timedelta(days=today.weekday())
    if d < today:
        return "Late"
    if d < mon + dt.timedelta(days=7):
        return "This week"
    if d < mon + dt.timedelta(days=14):
        return "Next week"
    return "Later"


def cs(D, today=None):
    """Customer Services: the open and not-yet-invoiced sales order lines, each with what can go out now."""
    today = today or dt.date.today()
    wos = collections.defaultdict(list)                  # (sales order, part) -> works orders making it
    loose = collections.defaultdict(list)                # part -> works orders with no sales order (the migrated ones)
    for r in D.wo:
        st = str(g(r, "workOrderStatus")).lower()
        if st in ("planned", "suggested", "2", "3") or closed(r.get("lineStatus")):
            continue
        so, pc = str(g(r, "salesOrder.id", "salesOrder")).strip(), str(g(r, "product.code")).strip()
        (wos[(so, pc)] if so else loose[pc]).append(r)
    lines = []
    for r in D.so:
        so, ln = str(g(r, "salesOrder.id", "salesOrder")).strip(), str(g(r, "lineNumber")).strip()
        ordered, delivered = num(r.get("quantityInSalesUnitOrdered")), num(r.get("quantityInSalesUnitDelivered"))
        out = max(0.0, ordered - delivered) if not closed(r.get("lineStatus")) else 0.0
        inv = None if D.invoiced is None else D.invoiced.get((so, ln), 0.0)
        dni = max(0.0, delivered - inv) if inv is not None else 0.0
        if out <= 0 and dni <= 0:
            continue
        lines.append((r, so, ln, ordered, delivered, out, inv, dni))
    free = collections.Counter({k: max(0.0, v) for k, v in D.free.items()})
    lines.sort(key=lambda x: (day(x[0].get("requestedDeliveryDate")) or "9999-99-99", x[1], num(x[2])))
    rows, tot = [], collections.Counter()
    for r, so, ln, ordered, delivered, out, inv, dni in lines:
        p = str(g(r, "product.code")).strip()
        price = num(r.get("grossPrice"))
        req = day(r.get("requestedDeliveryDate"))
        can = min(out, free[p]) if out > 0 else 0.0
        free[p] -= can
        made = wos.get((so, p)) or loose.get(p, [])
        wtxt = "; ".join(f"{g(w, 'workOrder.number', 'workOrder')}: {q(num(w.get('totalCompletedQuantity')))} of "
                         f"{q(num(w.get('expectedQuantity')) or num(w.get('releaseQuantity')))} made" for w in made)
        if out <= 0:
            ready = ""
        elif can >= out - 1e-9:
            ready = "Ready - in stock"
        elif can > 0:
            ready = "Part ready"
        elif any(_wo_left(w) > 0 for w in made):
            ready = "Being made"
        elif D.on_po.get(p, 0) > 0:
            ready = "On order (PO)"
        elif p in D.bom:
            ready = "No works order"
        else:
            ready = "Not in stock"
        cust = str(g(r, "soldToCustomer._id", "soldToCustomer.code", "soldToCustomer"))
        ref, proj = str(g(r, "salesOrder.customerOrderReference") or "").strip(), str(g(r, "project.id") or "").strip()
        # project code left out of the checks until it's decided whether it's mandatory (CSQ-27)
        checks = [t for t, bad in (("zero price", price == 0 and out > 0), ("no customer PO", not ref)) if bad]
        rows.append([so, ln, D.access["SO"].get(so, ""), cust, D.cust.get(cust, ""), ref, day(r.get("orderDate")), req,
                     day(r.get("shipmentDate")), p, line_description(D, r), made_label(D, p), q(ordered), q(delivered), q(out),
                     "" if inv is None else q(inv), q(dni), g(r, "salesUnit.code"), price,
                     g(r, "salesOrder.currency.code", "currency.code"), round(out * price, 2), round(dni * price, 2),
                     ("Part shipped" if delivered > 0 and out > 0 else "Not started" if out > 0 else "All delivered"),
                     ready, q(can), wtxt, _due_bucket(req, today) if out > 0 else "", proj,
                     g(r, "_createUser.code", "_createUser.name"), ", ".join(checks)])
        tot["lines"] += 1
        tot["open"] += out > 0
        tot["ready"] += ready == "Ready - in stock"
        tot["late"] += out > 0 and _due_bucket(req, today) == "Late"
        tot["dni"] += dni > 0
    return dict(cols=CS_COLS, rows=rows, invoices=D.invoiced is not None, totals=dict(tot), today=str(today))


# 11 Dec (James: "yes, build the DNI list for Selina" - SCRUM-398): the fallback if Sage X3 can't take her despatched-not-
# invoiced lines as deliveries. Every line on her list, as Access held it at the cut-over (the build's dni_exceptions.py
# writes dni_lines.csv; on the server C:\ProgramData\SDI\dni\dni_lines_<env>.csv, the environment's own copy first),
# ticked off as its Sage X3 invoice appears. Customer Services invoice them by hand in Sage X3 from this list, and what's
# still to invoice is also what's left of Finance's delivered-not-invoiced accrual (TB 143000). Read-only.
#   A Sage X3 invoice line counts against a line when it's dated on or after the list's "As at" day, isn't a migrated
#   opening item (MINV ...), and either
#     1. "same order": its sales order is the Sage X3 order made from the line's Access order (the legacy-number
#        register) and the part is the same; or
#     2. "customer and part": it has no sales order (an invoice raised by hand) and the customer and part are the same.
#   Each invoice line is used once: lines are filled in Access order and line order, by "same order" first. A credit
#   note found the same way counts back.
DNI_LINES = Path(os.environ.get("DNI_LINES", r"C:\ProgramData\SDI\dni\dni_lines.csv"))
MIGRATED = {"MINV", "MCRN", "MREC", "MJDT", "MJCT"}          # migrated opening items (as regional_revenue.py)
DNI_COLS = [("Status", "t"), ("Customer", "t"), ("Customer name", "t"), ("Access SO", "t"), ("Access line", "t"),
            ("Sage X3 SO", "t"), ("Customer PO", "t"), ("Project", "t"), ("Part", "t"), ("Description", "t"),
            ("Order date", "d"), ("To invoice", "n"), ("Invoiced in Sage X3", "n"), ("Still to invoice", "n"),
            ("Unit price", "n"), ("Currency", "t"), ("Value", "n"), ("Value still to invoice", "n"),
            ("Sage X3 invoices", "t"), ("Matched by", "t"), ("Still to deliver", "n"), ("Access part", "t"),
            ("Checks", "t"), ("As at", "d"), ("On Selina's list", "t")]


DNI_NEEDS = ("Access SO", "Product", "Delivered not invoiced", "Unit price")


def save_dni(env, body):
    """14 Dec (James: the copy to the server failed - "fix the copy step so the file lands on the server"): the list
    uploaded from the Customer Services screen itself, for one environment. Checked before it replaces anything."""
    import csv
    import io
    if not body or len(body) > 5 * 1024 * 1024:
        raise ValueError("That's not a list file (empty, or over 5 MB).")
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("That isn't the list file: send dni_lines.csv as it was built (a CSV, not the Excel copy).")
    rows = list(csv.DictReader(io.StringIO(text)))
    missing = [c for c in DNI_NEEDS if not rows or c not in rows[0]]
    if missing:
        raise ValueError("That isn't the list file - it has no " + ", ".join(missing) + " column. Use dni_lines.csv.")
    n = sum(1 for r in rows if (r.get("Access SO") or "").strip() and (r.get("Product") or "").strip())
    if not n:
        raise ValueError("The file has no lines.")
    target = DNI_LINES.with_name(f"{DNI_LINES.stem}_{env}{DNI_LINES.suffix}")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".part")
    tmp.write_bytes(body)
    tmp.replace(target)
    on = sum(1 for r in rows if (r.get("On the list") or "Yes") == "Yes")
    return dict(saved=str(target), lines=n, on_list=on, not_on_list=n - on, env=env)


def dni_file(env):
    files = ([DNI_LINES.with_name(f"{DNI_LINES.stem}_{env}{DNI_LINES.suffix}")] if env else []) + [DNI_LINES]
    return next((f for f in files if f.exists()), None), files[0]


def _acc_no(s):
    s = str(s or "").strip()
    return s.lstrip("0") or s


class _Pool:
    """The Sage X3 invoice quantity for one key (order and part, or customer and part), used up in date order."""

    def __init__(self):
        self.items, self.used = [], 0.0

    def left(self):
        return max(0.0, sum(x[2] for x in self.items) - self.used)

    def take(self, want):
        got = min(want, self.left())
        if got <= 1e-9:
            return 0.0, []
        start, self.used = self.used, self.used + got
        refs, cum = [], 0.0
        for when, iid, qty in sorted(self.items):
            if qty <= 0:
                continue
            lo, cum = cum, cum + qty
            if cum > start + 1e-9 and lo < self.used - 1e-9 and iid not in refs:
                refs.append(iid)
        return got, refs


def dni(D):
    """Selina's despatched-not-invoiced lines from Access, each with what Sage X3 has invoiced against it since."""
    import csv
    f, own = dni_file(getattr(D, "env", ""))
    base = dict(cols=DNI_COLS, rows=[], file=str(f or ""), expected=str(own), invoices=D.invoiced is not None,
                register=str(D.register or ""), as_at="", totals={})
    if not f:
        return base
    with open(f, newline="", encoding="utf-8-sig") as fh:
        lines = [{k: str(v or "").strip() for k, v in r.items()} for r in csv.DictReader(fh)]
    lines = [r for r in lines if r.get("Access SO") and r.get("Product")]
    as_at = min((r["As at"] for r in lines if r.get("As at")), default="")
    # Sage X3 orders made from each Access order (the register: Sage X3 order -> "Access no(s)")
    x3_of = collections.defaultdict(list)
    for x3, accs in D.access["SO"].items():
        for a in str(accs).split(","):
            if a.strip():
                x3_of[_acc_no(a)].append(x3)
    by_order, by_cust = collections.defaultdict(_Pool), collections.defaultdict(_Pool)
    for r in D.inv_lines:
        iid = str(g(r, "salesInvoice.id", "salesInvoice")).strip()
        h = D.inv_head.get(iid, {})
        if str(g(h, "invoiceType.code") or "").upper() in MIGRATED:
            continue
        when = day(r.get("invoiceDate") or h.get("invoiceDate"))
        if as_at and when and when < as_at:
            continue
        qty = (-1 if iid in D.credit else 1) * num(r.get("quantityInSalesUnitInvoiced"))
        part, so = str(g(r, "product.code")).strip(), str(g(r, "salesOrder.id", "salesOrder")).strip()
        if so:
            by_order[(so, part)].items.append((when, iid, qty))
        else:
            cust = str(g(r, "billToCustomer._id", "billToCustomer")
                       or g(h, "billToCustomer._id", "soldToCustomer._id")).strip()
            by_cust[(cust, part)].items.append((when, iid, qty))
    lines.sort(key=lambda r: (_acc_no(r["Access SO"]), num(r.get("Access line"))))
    got = [dict(qty=0.0, refs=[], how=[]) for _ in lines]
    for i, r in enumerate(lines):                          # 1. the Sage X3 order made from the Access order
        need = num(r.get("Delivered not invoiced"))
        for x3 in x3_of.get(_acc_no(r["Access SO"]), []):
            if need - got[i]["qty"] <= 1e-9:
                break
            q_, refs = by_order[(x3, r["Product"])].take(need - got[i]["qty"])
            if q_:
                got[i]["qty"] += q_
                got[i]["refs"] += [x for x in refs if x not in got[i]["refs"]]
                got[i]["how"].append("same order")
    for i, r in enumerate(lines):                          # 2. raised by hand: the customer and part
        need = num(r.get("Delivered not invoiced")) - got[i]["qty"]
        if need > 1e-9:
            q_, refs = by_cust[(r.get("Sage customer", ""), r["Product"])].take(need)
            if q_:
                got[i]["qty"] += q_
                got[i]["refs"] += [x for x in refs if x not in got[i]["refs"]]
                got[i]["how"].append("customer and part")
    rows, tot = [], collections.Counter()
    left_by = collections.defaultdict(float)
    for r, m in zip(lines, got):
        need, price = num(r.get("Delivered not invoiced")), num(r.get("Unit price"))
        inv = round(min(m["qty"], need), 4)
        left = round(max(0.0, need - inv), 4)
        status = "Invoiced" if left <= 1e-6 else "Part invoiced" if inv > 1e-6 else "To invoice"
        cust, p, ccy = r.get("Sage customer", ""), r["Product"], r.get("Currency") or "GBP"
        x3 = ", ".join(x3_of.get(_acc_no(r["Access SO"]), []))
        # a part Sage X3 doesn't hold can't be invoiced there (only said when the product list has been read)
        chk = "part not in Sage X3" if D.prod and p not in D.prod else ""
        rows.append([status, cust, D.cust.get(cust, ""), _acc_no(r["Access SO"]), r.get("Access line", ""), x3,
                     r.get("Customer PO", ""), r.get("Project", ""), p, " · ".join(shown(D, D.prod.get(p, {}))),
                     r.get("Order date", ""), q(need), q(inv), q(left), price, ccy, round(need * price, 2),
                     round(left * price, 2), ", ".join(m["refs"]), " + ".join(m["how"]),
                     q(num(r.get("Still to deliver"))), r.get("Access part", "") if r.get("Access part", "") != p else "",
                     chk, r.get("As at", ""), r.get("On the list") or "Yes"])
        tot[status] += 1
        tot["not_listed"] += (r.get("On the list") or "Yes") == "No"
        tot["no_part"] += bool(chk)
        left_by[ccy] += round(left * price, 2)
    return dict(base, rows=rows, as_at=as_at,
                totals=dict(tot, lines=len(rows), still={k: round(v, 2) for k, v in sorted(left_by.items())}))


# ---------------------------------------------------------------------------------------- the pro forma tracker
# 14 Dec (Selina's list, CSQ-17 / 26 / 35 / 38; James: "build the pro forma tracker now" - "we don't wait for marc"):
# each pro forma order, whether it's been paid, and which can now be released. From Sage X3's own data:
#   * a pro forma order: its customer reference says so (PROFORMA / PRO FORMA - as Access's pro forma orders arrive),
#     or someone marked it as one on the screen; an order marked "not a pro forma" is left out
#   * its value: the order lines' price x quantity ordered; with VAT at 20% for a UK (DOM tax rule) customer
#   * money received: the customer's receipts in Sage X3's open items not yet allocated to an invoice (open items on the
#     customer's credit side that aren't credit notes: amount less what's been allocated), shared out to that
#     customer's open pro forma orders oldest first, in the order's currency
#   * a person can mark an order paid (Finance's word, with who and when) - it counts as paid whatever the receipts say
# Status, in this order: Invoiced; Released (delivered in full); Paid - release (covered, or marked); No value -
# check the price (nothing to pay: a zero-price order); Part paid; Awaiting payment. Marks are kept on the server (PF_HOME), one file per environment, every change logged.
PF_HOME = Path(os.environ.get("PF_HOME", r"C:\ProgramData\SDI\cs"))
PF_REF = re.compile(r"PRO\W*FORMA", re.I)
VAT_UK = 0.20
PF_COLS = [("Status", "t"), ("Order", "t"), ("Access SO", "t"), ("Customer", "t"), ("Customer name", "t"),
           ("Customer ref", "t"), ("Order date", "d"), ("Lines", "n"), ("Currency", "t"), ("Order value", "n"),
           ("With VAT", "n"), ("Received", "n"), ("Still to pay", "n"), ("Delivered yet", "t"), ("Invoiced yet", "t"),
           ("How it's a pro forma", "t"), ("Paid by", "t"), ("Note", "t")]


def _pf_file(env, name="proforma"):
    return PF_HOME / f"{name}_{env or 'uat'}.json"


def pf_marks(env):
    import json
    try:
        return json.loads(_pf_file(env).read_text(encoding="utf-8"))
    except Exception:                                    # noqa: BLE001 - nothing marked yet
        return {}


def pf_mark(env, body):
    """A mark on one order: {"order", "what": "paid" | "unpaid" | "proforma" | "not_proforma" | "note", "by", "note"}."""
    import json
    order = str(body.get("order") or "").strip().upper()
    what = str(body.get("what") or "")
    by = str(body.get("by") or "").strip()[:60]
    note = str(body.get("note") or "").strip()[:300]
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9_\-/]{0,29}", order):
        raise ValueError("That isn't an order number.")
    if what not in ("paid", "unpaid", "proforma", "not_proforma", "note"):
        raise ValueError("Not a mark this screen knows.")
    if not by:
        raise ValueError("Your name is needed, so others can see who marked it.")
    at = dt.datetime.now().isoformat(timespec="seconds")
    PF_HOME.mkdir(parents=True, exist_ok=True)
    m = pf_marks(env)
    cur = m.setdefault(order, {})
    if what == "paid":
        cur["paid"] = dict(by=by, at=at, note=note)
    elif what == "unpaid":
        cur.pop("paid", None)
    elif what == "proforma":
        cur["kind"] = dict(v="yes", by=by, at=at)
    elif what == "not_proforma":
        cur["kind"] = dict(v="no", by=by, at=at)
    else:
        cur["note"] = dict(v=note, by=by, at=at)
    tmp = _pf_file(env).with_suffix(".tmp")
    tmp.write_text(json.dumps(m, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(_pf_file(env))
    with open(PF_HOME / f"proforma_{env or 'uat'}_log.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(dict(at=at, by=by, order=order, what=what, note=note), ensure_ascii=False) + "\n")
    return dict(order=order, what=what, by=by, at=at)


def pf_refresh(env):
    """Read Sage X3's open items (receipts) and invoices again now, in the background (x3_api.py pull, read-only)."""
    import json
    import subprocess
    import threading
    st_file = _pf_file(env, "proforma_read")
    try:
        cur = json.loads(st_file.read_text(encoding="utf-8"))
        if cur.get("running") and (dt.datetime.now() - dt.datetime.fromisoformat(cur["started"])).seconds < 1200:
            return cur
    except Exception:                                    # noqa: BLE001
        pass
    PF_HOME.mkdir(parents=True, exist_ok=True)
    st = dict(running=True, started=dt.datetime.now().isoformat(timespec="seconds"))
    st_file.write_text(json.dumps(st), encoding="utf-8")
    api = Path(os.environ.get("PF_X3_API", str(HERE.parent.parent / "integration" / "x3_api" / "x3_api.py")))

    def go():
        res = dict(st, running=False)
        try:
            r = subprocess.run([sys.executable, str(api), "pull", "open_items", "sales_invoices", "sales_invoice_lines",
                                "--env", env], capture_output=True, text=True, timeout=1200,
                               env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            got = [ln.strip() for ln in (r.stdout or "").splitlines() if re.match(r"(open_items|sales_invoice\w*):", ln)]
            res.update(ok=r.returncode == 0 and bool(got), lines=got[-3:] or [(r.stderr or r.stdout or "").strip()[-300:]])
        except Exception as e:                           # noqa: BLE001
            res.update(ok=False, lines=[str(e)[:300]])
        res["finished"] = dt.datetime.now().isoformat(timespec="seconds")
        st_file.write_text(json.dumps(res), encoding="utf-8")

    threading.Thread(target=go, name=f"pf-read-{env}", daemon=True).start()
    return st


def pf_status(env):
    import json
    try:
        return json.loads(_pf_file(env, "proforma_read").read_text(encoding="utf-8"))
    except Exception:                                    # noqa: BLE001
        return {}


def pf(D):
    env = getattr(D, "env", "")
    marks = pf_marks(env)
    tax = {}
    f = D.files.get("customers")
    for r in (rows_of(f) if f else []):
        tax[str(g(r, "_id", "code"))] = str(g(r, "taxRule.code") or "")
    # the orders, from their lines
    orders = collections.OrderedDict()
    for r in D.so:
        so = str(g(r, "salesOrder.id")).strip()
        if not so:
            continue
        o = orders.setdefault(so, dict(lines=[], cust=str(g(r, "soldToCustomer._id")).strip(),
                                        ref=str(g(r, "salesOrder.customerOrderReference") or "").strip(),
                                        ccy=str(g(r, "salesOrder.currency.code") or "GBP") or "GBP",
                                        date=day(r.get("orderDate"))))
        o["lines"].append(r)
    inv = collections.Counter()
    for r in D.inv_lines or []:
        iid = str(g(r, "salesInvoice.id", "salesInvoice")).strip()
        so = str(g(r, "salesOrder.id", "salesOrder")).strip()
        if so:
            inv[(so, str(g(r, "product.code")).strip())] += (-1 if iid in D.credit else 1) * num(r.get("quantityInSalesUnitInvoiced"))
    picked = []
    for so, o in orders.items():
        k = (marks.get(so) or {}).get("kind", {}).get("v")
        how = "customer ref" if PF_REF.search(o["ref"]) else ""
        if k == "no" or (not how and k != "yes"):
            continue
        picked.append((so, o, how or "marked on the screen"))
    # money received, per customer and currency: open receipts not yet allocated
    recv = collections.defaultdict(float)
    of = newest(D.root, "open_items")
    for r in (rows_of(of) if of else []):
        if "cust" not in str(r.get("businessPartnerType") or "").lower():
            continue
        t = str(g(r, "documentType.code") or "").upper()
        if num(r.get("sign")) >= 0 or "CRN" in t or "CN" == t[-2:]:
            continue
        left = abs(num(r.get("amountInCurrency"))) - abs(num(r.get("paidAmountInCurrency")))
        if left > 0.005:
            recv[(str(g(r, "businessPartner.code")).strip(), str(g(r, "currency.code") or "GBP"))] += left
    rows, tot = [], collections.Counter()
    picked.sort(key=lambda t: (t[1]["date"] or "9999", t[0]))
    left = dict(recv)
    for so, o, how in picked:
        net = round(sum(num(r.get("grossPrice")) * num(r.get("quantityInSalesUnitOrdered")) for r in o["lines"]), 2)
        gross = round(net * (1 + VAT_UK) if tax.get(o["cust"], "").upper() == "DOM" else net, 2)
        ordered = sum(num(r.get("quantityInSalesUnitOrdered")) for r in o["lines"])
        delivered = sum(min(num(r.get("quantityInSalesUnitDelivered")), num(r.get("quantityInSalesUnitOrdered")))
                        for r in o["lines"])
        invd = sum(min(max(inv[(so, str(g(r, "product.code")).strip())], 0), num(r.get("quantityInSalesUnitOrdered")))
                   for r in o["lines"])
        m = marks.get(so) or {}
        done_inv = ordered > 0 and invd >= ordered - 1e-6
        done_del = ordered > 0 and delivered >= ordered - 1e-6
        got = 0.0
        if not done_inv:                                 # an invoiced order's money is allocated to its invoice
            k = (o["cust"], o["ccy"])
            got = round(min(left.get(k, 0.0), gross), 2)
            left[k] = left.get(k, 0.0) - got
        paid = m.get("paid")
        status = ("Invoiced" if done_inv else "Released" if done_del
                  else "Paid - release" if paid or (gross > 0.005 and got >= gross - 0.01)
                  else "No value - check the price" if gross <= 0.005
                  else "Part paid" if got > 0.005 else "Awaiting payment")
        x3acc = D.access["SO"].get(so, "") if isinstance(D.access.get("SO"), dict) else ""
        rows.append([status, so, str(x3acc or ""), o["cust"], D.cust.get(o["cust"], ""), o["ref"], o["date"],
                     len(o["lines"]), o["ccy"], net, gross, got, round(max(gross - got, 0), 2) if not paid else 0.0,
                     "all" if done_del else "part" if delivered > 0 else "none",
                     "all" if done_inv else "part" if invd > 0 else "none", how,
                     f"{paid['by']} {paid['at'][:10]}" + (f" - {paid['note']}" if paid.get("note") else "") if paid else "",
                     (m.get("note") or {}).get("v", "")])
        tot[status] += 1
    return dict(cols=PF_COLS, rows=rows, totals=dict(tot), receipts=bool(of),
                receipts_day=of.parent.name if of else "", read=pf_status(env),
                unallocated={f"{c} {cc}": round(v, 2) for (c, cc), v in sorted(left.items()) if v > 0.005})


INV_COLS = [("Invoice", "t"), ("Line", "t"), ("Date", "d"), ("Type", "t"), ("Customer", "t"), ("Customer name", "t"),
            ("Customer ref", "t"), ("SO", "t"), ("SO line", "t"), ("Part", "t"), ("Description", "t"),
            ("Product group", "t"), ("Quantity", "n"), ("Net price", "n"), ("Line value", "n"), ("Currency", "t"),
            ("Project", "t"), ("Sales rep", "t")]


# 15 Dec (Dave Wright, SCRUM-423): "a new screen in SDI Intelligence for Sage X3 FGSL - what order, part description and
# details, stock on PO, if it's due in but not arrived, if it's needed but not ordered, if it's arrived, buy and sell parts
# of it that need to be ordered". FGSL is the bought-in finished goods SDI sells as they are (no BOM). For every open sales
# order line on an FGSL part, where its supply comes from: usable stock (status A, allocated included - FGSL is never on a
# works order) is shared out to the part's open lines in required-date order, then its open purchase order lines - a PO
# line raised for that sales order first (Sage X3's salesOrder link, where it carries one), then the others in expected-date
# order - so two lines never count the same stock or the same PO. What's left is needed and not ordered. Read-only.
FG_CATS = ("FGSL",)
FG_MAX_LEAD = 120                 # days: a PO line's order -> expected date over this isn't counted as lead time
FG_IN_STOCK, FG_DUE, FG_AFTER = "In stock", "On order - due in time", "On order - due after required"
FG_OVERDUE, FG_PART, FG_NONE = "PO overdue - not arrived", "Part covered - rest to order", "Needed - not ordered"
FGL_COLS = [("Status", "t"), ("Required", "d"), ("Due", "t"), ("SO", "t"), ("Line", "t"), ("Access SO", "t"),
            ("Customer", "t"), ("Customer name", "t"), ("Customer PO", "t"), ("Order date", "d"), ("Part", "t"),
            ("Description", "t"), ("Unit", "t"), ("Ordered", "n"), ("Delivered", "n"), ("Outstanding", "n"),
            ("From stock", "n"), ("From POs", "n"), ("Not ordered", "n"), ("POs", "t"), ("Latest PO due", "d"),
            ("Part's stock", "n"), ("Part on PO", "n"), ("Price", "n"), ("Currency", "t"), ("Outstanding value", "n"),
            ("Last supplier", "t")]
FGP_COLS = [("Status", "t"), ("Part", "t"), ("Description", "t"), ("Unit", "t"), ("Open SO lines", "n"),
            ("Customers", "t"), ("Outstanding on SOs", "n"), ("Stock", "n"), ("Allocated", "n"), ("On PO", "n"),
            ("PO lines", "n"), ("PO overdue", "n"), ("Received so far", "n"), ("To order", "n"),
            ("Earliest short", "d"), ("Order by", "d"), ("Next PO due", "d"), ("Last supplier", "t"),
            ("Supplier name", "t"), ("Last PO", "t"), ("Last PO date", "d"), ("Last price", "n"), ("Currency", "t"),
            ("Lead time (days)", "n"), ("Sold 3 months", "n"), ("Sold 12 months", "n")]
FGO_COLS = [("Status", "t"), ("Expected", "d"), ("Days late", "n"), ("PO", "t"), ("Line", "t"), ("Access PO", "t"),
            ("Supplier", "t"), ("Supplier name", "t"), ("Order date", "d"), ("Part", "t"), ("Description", "t"),
            ("Unit", "t"), ("Ordered", "n"), ("Received", "n"), ("Left to receive", "n"), ("Price", "n"),
            ("Currency", "t"), ("Value left", "n"), ("For sales orders", "t"), ("Raised for SO", "t")]


def _supplier_names(D):
    if getattr(D, "_sup", None) is None:
        f = newest(D.root, "suppliers")
        D._sup = {str(g(r, "_id", "code")).strip(): g(r, "companyName1", "shortCompanyName") for r in (rows_of(f) if f else [])}
    return D._sup


# 15 Dec (Dave: "MRP = Enterprise Planning. Suggests orders for FGSL (buy and sell top level parts) and RAWML (materials
# for manufactured units) ... BP = supplier, Product, Product Description (1, 2, 3), Planned Qty, Remaining Qty,
# Required Date, Source Document = Sales Order or Works Order, Project ... a search function like PARTS LIST ... in date
# order. MAYBE THIS IS JUST PO SUGGESTIONS - BUT WITH THE EXTRA INFO"; James: "can switch between the 2 and add in
# supplier"): SDI MRP - one row per source line, FGSL from open sales order lines and RAWML from the open works orders'
# material lines, each part's stock (status A, allocated included) then its open PO lines shared out in required-date
# order (a PO raised for that sales order first), so nothing is counted twice; what's left is to order.
MRP_CATS = {"FGSL": "Sales order", "Bought-in materials": "Works order"}
MRP_COLS = [("Status", "t"), ("Type", "t"), ("Required", "d"), ("Order by", "d"), ("Supplier", "t"),
            ("Supplier name", "t"), ("Part", "t"), ("Description", "t"), ("Unit", "t"), ("Planned qty", "n"),
            ("From stock", "n"), ("From POs", "n"), ("Remaining qty", "n"), ("Source", "t"), ("Source document", "t"),
            ("Customer / for", "t"), ("Project", "t"), ("POs", "t"), ("Last price", "n"), ("Currency", "t"),
            ("Value to order", "n"), ("Lead time (days)", "n")]
MRP_ORDER_NOW, MRP_TO_ORDER, MRP_OVERDUE, MRP_ON_ORDER, MRP_IN_STOCK = (
    "Order now", "To order", "PO overdue", "On order", "In stock")


def mrp(D, today=None):
    today = today or dt.date.today()
    tday = str(today)
    cat = {c: str(g(p, "productCategory.code")).strip().upper() for c, p in D.prod.items()}
    sup = _supplier_names(D)
    demand = collections.defaultdict(list)
    # FGSL: open sales order lines
    for r in D.so:
        p = str(g(r, "product.code")).strip()
        if cat.get(p) != "FGSL" or closed(r.get("lineStatus")):
            continue
        out = max(0.0, num(r.get("quantityInSalesUnitOrdered")) - num(r.get("quantityInSalesUnitDelivered")))
        if out > 1e-9:
            so, ln = str(g(r, "salesOrder.id", "salesOrder")).strip(), str(g(r, "lineNumber")).strip()
            cu = str(g(r, "soldToCustomer._id", "soldToCustomer.code", "soldToCustomer")).strip()
            demand[p].append(dict(req=day(r.get("requestedDeliveryDate")) or "", qty=out, kind="Sales order",
                                  doc=f"{so}/{ln}", so=so, who=D.cust.get(cu) or cu, proj=str(g(r, "project.id") or ""),
                                  unit=g(r, "salesUnit.code")))
    # RAWML: the open works orders' material lines (required less consumed)
    so_proj = {str(g(r, "salesOrder.id", "salesOrder")).strip(): str(g(r, "project.id") or "") for r in D.so}
    wo_info = {}
    for r in D.wo:
        st = str(g(r, "workOrderStatus")).lower()
        if closed(r.get("lineStatus")) or closed(st) or st in ("planned", "suggested", "2", "3"):
            continue
        wo_info.setdefault(str(g(r, "workOrder.number", "workOrder")),
                           (str(g(r, "product.code")).strip(), str(g(r, "salesOrder") or "").strip()))
    for r in D.wom:
        wo = str(g(r, "number.number", "workOrder.number", "number"))
        p = str(g(r, "product.code")).strip()
        # 15 Dec (James: "the row count seems less"): every BOUGHT-IN material the works orders need, as Live Orders'
        # PO Suggestions counts them - not only category RAWML (packing, fixings, sub-con and other bought-in parts too)
        if wo not in wo_info or closed(r.get("materialStatus")) or p in D.bom or p in D.route \
                or cat.get(p) in ("FGML", "PHANT"):
            continue
        need = max(0.0, num(r.get("requiredQuantity")) - num(r.get("consumedQuantity")))
        if need > 1e-9:
            made, so = wo_info[wo]
            demand[p].append(dict(req=day(r.get("requirementDate")) or "", qty=need, kind="Works order",
                                  doc=f"{wo}/{g(r, 'lineNumber._id', 'lineNumber')}", so=so,
                                  who=f"{made}" + (f" (SO {so})" if so else ""), proj=so_proj.get(so, ""),
                                  unit=g(D.prod.get(p, {}), "stockUnit.code")))
    # the parts' open PO lines and their last PO (supplier, price, lead time)
    po_open, last, leads = collections.defaultdict(list), {}, collections.defaultdict(list)
    for r in D.po:
        p = str(g(r, "product.code")).strip()
        if p not in demand:
            continue
        od = day(r.get("orderDate")) or ""
        if p not in last or od > (day(last[p].get("orderDate")) or ""):
            last[p] = r
        ex = day(r.get("expectedReceiptDate")) or ""
        if od and ex:
            n = (dt.date.fromisoformat(ex) - dt.date.fromisoformat(od)).days
            if 0 <= n <= FG_MAX_LEAD:
                leads[p].append(n)
        if yes(r.get("isClosed")) or closed(r.get("lineStatus")):
            continue
        left = max(0.0, _po_left(r))
        if left > 1e-9:
            po_open[p].append(dict(use=left, no=str(g(r, "purchaseOrder.id", "purchaseOrder")).strip(),
                                   ln=str(g(r, "lineNumber")).strip(), exp=day(r.get("expectedReceiptDate")) or "",
                                   so=str(g(r, "salesOrder.id", "salesOrder") or "").strip()))
    rows, tot = [], collections.Counter()
    for p in sorted(demand):
        pr = D.prod.get(p, {})
        desc = " · ".join(shown(D, pr)) if pr else ""
        left_stock = max(0.0, D.free[p] + D.alloc[p])
        pos_ = sorted(po_open.get(p, []), key=lambda x: (x["exp"] or "9999-99-99", x["no"], num(x["ln"])))
        lr = last.get(p, {})
        lsup = str(g(lr, "orderFromSupplier._id", "orderFromSupplier") or "").strip()
        price, cur = (num(lr.get("grossPrice")), g(lr, "currency.code")) if lr else ("", "")
        lv = sorted(leads.get(p, []))
        lead = lv[len(lv) // 2] if lv else ""
        sos_on = {d["so"] for d in demand[p] if d["kind"] == "Sales order"}
        for d in sorted(demand[p], key=lambda d: (d["req"] or "9999-99-99", d["doc"])):
            fs = min(d["qty"], left_stock)
            left_stock -= fs
            need, used = d["qty"] - fs, []
            for x in sorted(pos_, key=lambda x: (not (d["so"] and x["so"] == d["so"]),)):
                if need <= 1e-9:
                    break
                if x["use"] <= 1e-9 or (x["so"] and x["so"] != d["so"] and x["so"] in sos_on):
                    continue
                t = min(need, x["use"])
                x["use"] -= t
                need -= t
                used.append((x, t))
            order_by = str(dt.date.fromisoformat(d["req"]) - dt.timedelta(days=lead or 0)) if need > 1e-9 and d["req"] else ""
            if need > 1e-9:
                st = MRP_ORDER_NOW if (not order_by or order_by <= tday) else MRP_TO_ORDER
            elif not used:
                st = MRP_IN_STOCK
            elif any(x["exp"] and x["exp"] < tday for x, _ in used):
                st = MRP_OVERDUE
            else:
                st = MRP_ON_ORDER
            rows.append([st, cat.get(p, ""), d["req"], order_by, lsup, sup.get(lsup, ""), p, desc, d["unit"], q(d["qty"]),
                         q(fs), q(d["qty"] - fs - need), q(need), d["kind"], d["doc"], d["who"], d["proj"],
                         "; ".join(f"{x['no']}/{x['ln']} {q(t)} due {x['exp'] or '?'}" for x, t in used),
                         price, cur, round(need * price, 2) if price != "" else "", lead])
            tot[st] += 1
            tot[cat.get(p, "")] += 1
    rows.sort(key=lambda r: (r[2] or "9999-99-99", r[6], r[14]))
    return dict(cols=MRP_COLS, rows=rows, totals=dict(tot), today=tday, cats=MRP_CATS)


def fgsl(D, today=None):
    """Dave's FGSL screen: three lists - the open order lines (lines), the parts and what to buy (parts), and the open
    purchase order lines (pos) - each line with where its supply comes from."""
    today = today or dt.date.today()
    tday = str(today)
    cat = {c: str(g(p, "productCategory.code")).strip().upper() for c, p in D.prod.items()}
    is_fg = lambda c: cat.get(c) in FG_CATS
    sup = _supplier_names(D)
    # the open sales order lines on FGSL parts, by part, in required-date order
    so_by = collections.defaultdict(list)
    for r in D.so:
        p = str(g(r, "product.code")).strip()
        if not is_fg(p) or closed(r.get("lineStatus")):
            continue
        out = max(0.0, num(r.get("quantityInSalesUnitOrdered")) - num(r.get("quantityInSalesUnitDelivered")))
        if out > 1e-9:
            so_by[p].append((r, out))
    for v in so_by.values():
        v.sort(key=lambda x: (day(x[0].get("requestedDeliveryDate")) or "9999-99-99",
                              str(g(x[0], "salesOrder.id", "salesOrder")), num(x[0].get("lineNumber"))))
    # every PO line on FGSL parts: the open ones (left to receive) and the last one ordered (supplier, price, lead time)
    po_open, last, leads = collections.defaultdict(list), {}, collections.defaultdict(list)
    for r in D.po:
        p = str(g(r, "product.code")).strip()
        if not is_fg(p):
            continue
        od = day(r.get("orderDate")) or ""
        if p not in last or od > (day(last[p].get("orderDate")) or ""):
            last[p] = r
        ex = day(r.get("expectedReceiptDate")) or ""
        if od and ex:
            n = (dt.date.fromisoformat(ex) - dt.date.fromisoformat(od)).days
            if 0 <= n <= FG_MAX_LEAD:              # the load moved past expected dates on: a 2-year "lead time" isn't one
                leads[p].append(n)
        if yes(r.get("isClosed")) or closed(r.get("lineStatus")):
            continue
        left = max(0.0, _po_left(r))
        if left > 1e-9:
            po_open[p].append(dict(r=r, left=left, use=left, no=str(g(r, "purchaseOrder.id", "purchaseOrder")).strip(),
                                   ln=str(g(r, "lineNumber")).strip(), exp=day(r.get("expectedReceiptDate")) or "",
                                   so=str(g(r, "salesOrder.id", "salesOrder") or "").strip(), given=[]))
    for v in po_open.values():
        v.sort(key=lambda x: (x["exp"] or "9999-99-99", x["no"], num(x["ln"])))
    lines, prt, pos_rows = [], [], []
    tot = collections.Counter()
    for p in sorted(set(so_by) | set(po_open)):
        pr = D.prod.get(p, {})
        desc = " · ".join(shown(D, pr)) if pr else ""
        stock = max(0.0, D.free[p] + D.alloc[p])         # status A, allocated included (FGSL is never on a works order)
        left_stock, pos_ = stock, po_open.get(p, [])
        lr = last.get(p, {})
        lsup = str(g(lr, "orderFromSupplier._id", "orderFromSupplier") or "").strip()
        short_req, short_q, cust = "", 0.0, set()
        sos_on = {str(g(r, "salesOrder.id", "salesOrder")).strip() for r, _ in so_by.get(p, [])}
        for r, out in so_by.get(p, []):
            so, ln = str(g(r, "salesOrder.id", "salesOrder")).strip(), str(g(r, "lineNumber")).strip()
            req = day(r.get("requestedDeliveryDate")) or ""
            fs = min(out, left_stock)
            left_stock -= fs
            need, used = out - fs, []
            # a PO line raised for this sales order first, then any PO line not raised for another open sales order
            for x in sorted(pos_, key=lambda x: (x["so"] != so,)):
                if need <= 1e-9:
                    break
                if x["use"] <= 1e-9 or (x["so"] and x["so"] != so and x["so"] in sos_on):
                    continue
                t = min(need, x["use"])
                x["use"] -= t
                need -= t
                used.append((x, t))
                x["given"].append(f"{so}/{ln}")
            fp = out - fs - need
            if need > 1e-9 and fs + fp <= 1e-9:
                st = FG_NONE
            elif need > 1e-9:
                st = FG_PART
            elif not used:
                st = FG_IN_STOCK
            elif any(x["exp"] and x["exp"] < tday for x, _ in used):
                st = FG_OVERDUE
            elif req and max((x["exp"] or "9999-99-99") for x, _ in used) > req:
                st = FG_AFTER
            else:
                st = FG_DUE
            if need > 1e-9:
                short_q += need
                short_req = min(short_req or req or "9999-99-99", req or "9999-99-99")
            cu = str(g(r, "soldToCustomer._id", "soldToCustomer.code", "soldToCustomer")).strip()
            cust.add(D.cust.get(cu) or cu)
            price = num(r.get("grossPrice"))
            potxt = "; ".join(f"{x['no']}/{x['ln']} {q(t)} due {x['exp'] or '?'}"
                              + (f" (received {q(num(x['r'].get('quantityInPurchaseUnitReceived')))} so far)"
                                 if num(x["r"].get("quantityInPurchaseUnitReceived")) > 0 else "") for x, t in used)
            lines.append([st, req, _due_bucket(req, today), so, ln, D.access["SO"].get(so, ""), cu, D.cust.get(cu, ""),
                          g(r, "salesOrder.customerOrderReference"), day(r.get("orderDate")), p, line_description(D, r),
                          g(r, "salesUnit.code"), q(num(r.get("quantityInSalesUnitOrdered"))),
                          q(num(r.get("quantityInSalesUnitDelivered"))), q(out), q(fs), q(fp), q(need), potxt,
                          max((x["exp"] for x, _ in used if x["exp"]), default=""), q(stock),
                          q(sum(x["left"] for x in pos_)), price, g(r, "salesOrder.currency.code", "currency.code"),
                          round(out * price, 2), lsup])
            tot["lines"] += 1
            tot[st] += 1
        on_po = sum(x["left"] for x in pos_)
        overdue = sum(x["left"] for x in pos_ if x["exp"] and x["exp"] < tday)
        recd = sum(num(x["r"].get("quantityInPurchaseUnitReceived")) for x in pos_)
        demand = sum(o for _, o in so_by.get(p, []))
        lv = sorted(leads.get(p, []))
        lead = lv[len(lv) // 2] if lv else ""                # the middle value of the part's PO lines
        order_by = ""
        if short_q > 1e-9 and short_req and short_req != "9999-99-99":
            order_by = str(dt.date.fromisoformat(short_req) - dt.timedelta(days=lead or 0))
        pst = ("Order now" if short_q > 1e-9 else "PO overdue" if overdue > 1e-9 else
               "Stock order - no sales order" if not so_by.get(p) else "On order" if on_po > 1e-9 and demand > stock
               else "In stock")
        cn = sorted(c for c in cust if c)
        prt.append([pst, p, desc, g(pr, "stockUnit.code"), len(so_by.get(p, [])),
                    ", ".join(cn[:3]) + (f" +{len(cn) - 3} more" if len(cn) > 3 else ""),
                    q(demand), q(stock), q(D.alloc[p]), q(on_po), len(pos_), q(overdue), q(recd), q(short_q),
                    "" if short_req in ("", "9999-99-99") else short_req, order_by,
                    min((x["exp"] for x in pos_ if x["exp"]), default=""), lsup, sup.get(lsup, ""),
                    str(g(lr, "purchaseOrder.id", "purchaseOrder") or ""), day(lr.get("orderDate")) if lr else "",
                    num(lr.get("grossPrice")) if lr else "", g(lr, "currency.code") if lr else "", lead,
                    q(D.sold3.get(p, 0)), q(D.sold12.get(p, 0))])
        tot["parts"] += 1
        tot["to_order"] += short_q > 1e-9
        for x in pos_:
            r = x["r"]
            s = str(g(r, "orderFromSupplier._id", "orderFromSupplier") or "").strip()
            rc = num(r.get("quantityInPurchaseUnitReceived"))
            late = (today - dt.date.fromisoformat(x["exp"])).days if x["exp"] and x["exp"] < tday else 0
            ost = "Overdue - not arrived" if late and rc <= 0 else "Overdue - part arrived" if late else \
                "Part arrived" if rc > 0 else "Due"
            pos_rows.append([ost, x["exp"], late or "", x["no"], x["ln"], D.access["PO"].get(x["no"], ""), s, sup.get(s, ""),
                      day(r.get("orderDate")), p, line_description(D, r), g(r, "purchaseUnit.code"),
                      q(num(r.get("quantityInPurchaseUnitOrdered"))), q(rc), q(x["left"]), num(r.get("grossPrice")),
                      g(r, "currency.code"), round(x["left"] * num(r.get("grossPrice")), 2), ", ".join(x["given"]), x["so"]])
            tot["po_lines"] += 1
            tot["po_overdue"] += bool(late)
    pos_rows.sort(key=lambda r: (r[1] or "9999-99-99", r[3], num(r[4])))
    return dict(lines=dict(cols=FGL_COLS, rows=lines), parts=dict(cols=FGP_COLS, rows=prt),
                pos=dict(cols=FGO_COLS, rows=pos_rows), totals=dict(tot), today=tday, cats=list(FG_CATS),
                invoices=D.invoiced is not None)


def invs(D):
    """9 Dec (James: "SDI Search is Sue's and Selina's. purchase and sales orders and product groups that should cover
    customers and their invoices"): every sales invoice and credit note line in the Sage X3 data, with its customer, the
    sales order and line it came from (and that order's customer ref), the part, its product group(s) and the value.
    A credit note's quantity and value are negative, so a filtered list adds up. Read from the invoices Daily Sales'
    Build pulls (x3Sales.salesInvoice / salesInvoiceLine), topped up like the rest; nothing here changes Sage X3."""
    ref = {}
    for r in D.so:
        so = str(g(r, "salesOrder.id", "salesOrder")).strip()
        if so and g(r, "salesOrder.customerOrderReference"):
            ref.setdefault(so, g(r, "salesOrder.customerOrderReference"))
    rows = []
    for r in D.inv_lines:
        iid = str(g(r, "salesInvoice.id", "salesInvoice")).strip()
        h = D.inv_head.get(iid, {})
        cr = iid in D.credit
        sign = -1 if cr else 1
        cust = str(g(r, "billToCustomer._id", "billToCustomer") or g(h, "billToCustomer._id", "soldToCustomer._id")).strip()
        so = str(g(r, "salesOrder.id", "salesOrder")).strip()
        part = str(g(r, "product.code")).strip()
        gv = D.groups.get(part, {})
        rows.append([iid, g(r, "lineNumber"), day(r.get("invoiceDate") or h.get("invoiceDate")),
                     "Credit note" if cr else "Invoice", cust, D.cust.get(cust, ""), ref.get(so, ""), so,
                     g(r, "salesOrderLineNumber"), part, line_description(D, r),
                     " · ".join(gv[n] for n in sorted(gv)), q(sign * num(r.get("quantityInSalesUnitInvoiced"))),
                     num(r.get("netPrice")), round(sign * num(r.get("lineAmountExcludingTax")), 2) + 0.0,
                     g(h, "currency.code"), g(r, "project.id"), g(r, "salesRep1.name")])
    rows.sort(key=lambda x: (x[2], x[0], num(x[1])), reverse=True)
    return dict(cols=INV_COLS, rows=rows, read=D.files.get("sales_invoice_lines") is not None)

# 8 Dec (James: "build a screen for her ... with a template that either needs underlying data or clarifications ... we
# can change the solution as any new information comes to sight"). What the Product groups report is waiting for, held
# here so the screen shows it and it changes with one edit (an answer from Selina -> a field's name, a question closed).
# Field names: "" until SDI names the field in Sage X3; "proposed" is what's suggested meanwhile.
PG_SPEC = {
    "fields": {1: {"name": "", "proposed": "Range - a customer's standard / repeat lines"},
               2: {"name": "", "proposed": "Purpose - e.g. ticketing, installation"},
               3: {"name": "", "proposed": "Stock policy - e.g. repeat, make to order"},
               4: {"name": "", "proposed": "Revenue source - e.g. design (the board's revenue report)"},
               5: {"name": "", "proposed": "Spare"}},
    "questions": [
        {"id": "Q1", "ask": "Which groups first? The ranges (and any purpose groups such as ticketing) to set up for "
                            "testing, and the customer(s) each range is for.", "status": "open", "answer": ""},
        {"id": "Q2", "ask": "What is each of the five group fields called (proposed: Range, Purpose, Stock policy, "
                            "Revenue source, spare)?", "status": "open", "answer": ""},
        {"id": "Q3", "ask": "Usage: is it quantity sold (invoiced), quantity issued to works orders, or both - and over "
                            "which periods (shown: last 3 and 12 months)?", "status": "open", "answer": ""},
        {"id": "Q4", "ask": "Stock: is physical and free stock enough, or do you need it by warehouse / location, or "
                            "against a minimum / reorder level?", "status": "open", "answer": ""},
        {"id": "Q5", "ask": "Your Access report: which columns, totals and print layout must stay? A copy or screenshot "
                            "of it would settle it.", "status": "open", "answer": ""},
        {"id": "Q6", "ask": "Can a product be in more than one range? (Each field holds one value per product.)",
         "status": "open", "answer": ""},
        {"id": "Q7", "ask": "Who sets a new product's groups - Customer Services, or Estimating when the part is created "
                            "(the Estimate tool could do it)?", "status": "open", "answer": ""},
        {"id": "Q8", "ask": "In Sage X3 (We are SDI): the menu and table numbers you used to set up the values, so they "
                            "go in the user guide.", "status": "open", "answer": ""},
    ],
}
PG_NUM = ["Physical", "Free", "Due in on POs", "Needed for sales", "Needed for works orders", "Due in on works orders",
          "Open SO lines", "Open works orders", "Open PO lines", "Sold last 3 months", "Sold last 12 months",
          "Issued to works orders"]


def _pg_label(n):
    return PG_SPEC["fields"].get(n, {}).get("name") or f"Group {n}"


def groups(D):
    """8 Dec (SCRUM-382). Selina: products grouped for a customer - standard / repeat lines, or a purpose such as
    ticketing - with their stock, usage and the works orders and POs in progress. One row per product that has a value
    in any of Sage X3's five product statistical groups, read from Sage X3 like everything on this screen. With it,
    what the report is waiting for ("needs"): data from Sage X3, or a clarification from SDI (PG_SPEC)."""
    used = sorted({n for v in D.groups.values() for n in v})
    # the group columns: those in use, else the first three proposed (so the empty report shows its layout)
    fields = used or [n for n in (1, 2, 3)]
    cols = ([("Part", "t"), ("Description", "t"), ("Category", "t")] + [(_pg_label(n), "t") for n in fields]
            + [(c, "n") for c in PG_NUM] + [("Customers", "t")])
    sold = D.files.get("sales_invoice_lines") is not None
    rows = []
    for c in sorted(D.groups):
        p, gv = D.prod.get(c, {}), D.groups[c]
        who = sorted((D.cust_open.get(c, set()) | D.sold_to.get(c, set())) - {""})
        rows.append([c, " · ".join(shown(D, p)), g(p, "productCategory.code")]
                    + [(gv[n] + (f" - {D.group_desc[(n, gv[n])]}" if D.group_desc.get((n, gv[n])) else "")) if n in gv
                       else "" for n in fields]
                    + [q(D.phys[c]), q(D.free[c]), q(D.on_po[c]), q(D.for_sales[c]), q(D.for_wo[c]), q(D.on_wo[c]),
                       D.n_so[c], D.n_wo[c], D.n_po[c], q(D.sold3[c]) if sold else "", q(D.sold12[c]) if sold else "",
                       q(D.issued[c]), ", ".join(D.cust.get(w) or w for w in who)])
    values = [dict(field=n, label=_pg_label(n), code=v, desc=D.group_desc.get((n, v), ""),
                   parts=sum(1 for gv in D.groups.values() if gv.get(n) == v))
              for n in used for v in sorted({gv[n] for gv in D.groups.values() if n in gv})]
    # what the report needs: ok = there; data = waiting for Sage X3 data; ask = waiting for an answer from SDI
    day = {k: (f"{v[8:10]}/{v[5:7]}/{v[2:4]}" if re.fullmatch(r"\d{4}-\d\d-\d\d", str(v)) else v) for k, v in D.days.items()}
    names = {"stock": "stock", "so_lines": "sales orders", "po_lines": "purchase orders", "wo_products": "works orders",
             "wo_materials": "works order materials"}
    read = D.files.get("product_groups") is not None
    needs = [
        dict(item="Sage X3's product groups read", state="ok" if read else "data",
             detail=(f"read {day.get('product_groups', '')}, through each product's own list of groups (read-only API)"
                     if read else "not read yet - they come with the next morning's read of the products")),
        dict(item="Group values set up in Sage X3, and products tagged", state="ok" if rows else "data",
             detail=(f"{len(rows):,} product(s) with a group, {len(values):,} group value(s)" if rows else
                     "none yet - set the values up in Sage X3 and give a few products their groups (Selina, We are SDI)")),
        dict(item="Stock, sales orders, purchase orders, works orders",
             state="ok" if all(D.files.get(n) for n in ("stock", "so_lines", "po_lines", "wo_products")) else "data",
             detail="read " + ", ".join(f"{t} {day.get(n, '- not yet')}" for n, t in names.items())),
        dict(item="Sales invoices (the Sold columns)", state="ok" if sold else "data",
             detail=(f"read {day.get('sales_invoice_lines', '')}" if sold else
                     "not in the data yet - Daily Sales' Build reads them; then they're topped up like the rest")),
        dict(item="Names of the group fields", state="ok" if all(PG_SPEC["fields"][n]["name"] for n in fields) else "ask",
             detail="; ".join(f"Group {n}: " + (PG_SPEC['fields'][n]['name']
                                                 or "proposed " + PG_SPEC['fields'][n]['proposed'].split(' - ')[0])
                              for n in sorted(PG_SPEC["fields"]))),
    ]
    open_q = [x for x in PG_SPEC["questions"] if x["status"] != "answered"]
    needs.append(dict(item="Questions for SDI", state="ask" if open_q else "ok",
                      detail=f"{len(open_q)} open of {len(PG_SPEC['questions'])}"))
    return dict(cols=cols, rows=rows, fields=[dict(n=n, label=_pg_label(n)) for n in fields], values=values, read=read,
                group_rows=sum(len(v) for v in D.groups.values()), columns=D.group_cols, sold=sold, needs=needs,
                questions=PG_SPEC["questions"], field_spec={str(k): v for k, v in PG_SPEC["fields"].items()})


def _stock(D, c):
    return dict(physical=q(D.phys[c]), free=q(D.free[c]), on_po=q(D.on_po[c]), for_sales=q(D.for_sales[c]),
                for_wo=q(D.for_wo[c]), on_wo=q(D.on_wo[c]))


def _explore(D, code, max_levels=12):
    """Everything about one part: its BOM through every level, where it's used, its route and its open orders."""
    code = str(code or "").strip().upper()
    hit = code if code in D.prod or code in D.bom or code in D.route or code in D.used_in else \
        next((c for c in D.prod if c.upper() == code), None)
    if not hit:
        like = sorted(c for c in D.prod if code and code in c.upper())[:25]
        return dict(found=False, code=code, like=like)
    code = hit
    p = D.prod.get(code, {})
    tree = []

    def walk(par, per_top, level, path):
        for b in D.bom.get(par, []):
            c = b["cpn"]
            cp = D.prod.get(c, {})
            need = per_top * b["qty"]
            loop = c in path
            tree.append(dict(level=level, part=c, desc=_first(D, cp), cat=g(cp, "productCategory.code"),
                             mb=_mb(cp), link=q(b["qty"]), per_top=q(need), unit=b["unit"], seq=b["seq"],
                             has_bom=bool(D.bom.get(c)), has_route=bool(D.route.get(c)), loop=loop, **_stock(D, c)))
            if not loop and level < max_levels:
                walk(c, need, level + 1, path | {c})
    walk(code, 1.0, 1, {code})
    route = [dict(op=g(r, "operationNumber"), wc=g(r, "mainWorkCenter.code"), wc_name=D.wc.get(g(r, "mainWorkCenter.code"), ""),
                  desc=g(r, "operationDescription"), setup=q(num(r.get("setupTime"))), run=q(num(r.get("runTime"))),
                  rate=g(r, "rate"), base=g(r, "baseQuantity"), run_type=g(r, "runTimeType"), unit=g(r, "managementUnit"),
                  alt=g(r, "alternateIndex"), routing=g(r, "routing._id")) for r in D.route.get(code, [])]
    used = [dict(part=u, desc=_first(D, D.prod.get(u, {})),
                 qty=q(sum(b["qty"] for b in D.bom.get(u, []) if b["cpn"] == code)),
                 cat=g(D.prod.get(u, {}), "productCategory.code")) for u in sorted(D.used_in.get(code, []))]
    wos = [dict(wo=str(g(r, "workOrder.number", "workOrder")), status=g(r, "workOrderStatus"), line_status=g(r, "lineStatus"),
                qty=q(num(r.get("expectedQuantity"))), done=q(num(r.get("totalCompletedQuantity"))),
                left=q(_wo_left(r)), start=day(r.get("startDate")), end=day(r.get("endDate")),
                so=str(g(r, "salesOrder.id", "salesOrder") or ""), rev=g(r, "majorProductVersion.code"))
           for r in D.wo if str(g(r, "product.code")).strip() == code and not closed(r.get("lineStatus"))]
    so_rows = [r for r in sos(D)["rows"] if r[8] == code]
    po_rows = [r for r in pos(D)["rows"] if r[4] == code]
    total_run = sum(num(r.get("runTime")) for r in D.route.get(code, []))
    total_setup = sum(num(r.get("setupTime")) for r in D.route.get(code, []))
    return dict(found=True, code=code, desc=shown(D, p),
                cat=g(p, "productCategory.code"), mb=_mb(p), unit=g(p, "stockUnit.code"), status=g(p, "productStatus"),
                drawing=drawing_of(code), rev=rev_of(D, code), stock=_stock(D, code), bom=tree,
                customs=dict(zip(("commodity", "origin", "source"), customs_of(D, code))), customers=customers_of(D, code, 12),
                levels=max((t["level"] for t in tree), default=0), route=route,
                route_totals=dict(setup=q(total_setup), run=q(total_run), ops=len(route)), used_in=used, wos=wos,
                so_cols=SO_COLS, so=so_rows, po_cols=PO_COLS, po=po_rows)


# ---------------------------------------------------------------- 8 Dec: a part loaded today, read live
# Dave, 8 Dec: "the 'BOM & route explorer' not showing the DAVE8 BOM and route" - he'd loaded it at 09:00 and this
# screen reads the products / BOMs / routes the portal pulls from Sage X3 at 05:30 (x3_api.py, LIVE_ORDERS_OVERNIGHT).
# James: "YES definitely" - a part that isn't in that pull is read from Sage X3 there and then (read-only, the same
# filters the estimate loader uses on We are SDI), with any of its components the pull doesn't have either (a new
# sub-part, a new material), and added to today's files - so the parts list and Live Orders see it too, until the next
# pull replaces them.
LIVE_FORMS = {"products": ("code", ["{{code: '{c}'}}", "{{code: {{_eq: '{c}'}}}}"]),
              "boms": ("parentProduct.code", ["{{parentProduct: {{code: '{c}'}}}}", "{{parentProduct: '{c}'}}",
                                              "{{parentProduct: {{_id: '{c}'}}}}"]),
              "routes": ("product.code", ["{{product: {{code: '{c}'}}}}", "{{product: '{c}'}}",
                                          "{{product: {{_id: '{c}'}}}}"])}
LIVE_MAX = 40                                   # parts read in one go (DAVE8: itself, 21 sub-parts, a few materials)


def _env_of(root):
    import x3_api
    for e in x3_api.ENVS:
        if Path(x3_api.exports_root(e)).resolve() == Path(root).resolve():
            return e
    return None


def _live_rows(x3_api, c, ds, key, forms, part):
    """One part's rows of one data set, read live: (rows, "") or (None, why)."""
    lit, last = part.replace("\\", "\\\\").replace("'", "\\'"), ""
    for form in forms:
        try:
            rows = x3_api.pull_graphql(c, dict(ds, filter=form.format(c=lit)), limit=500)
        except x3_api.X3Unavailable as e:
            return None, f"Sage X3 isn't answering: {str(e)[:160]}"
        except (Exception, SystemExit) as e:          # noqa: BLE001 - that filter form isn't X3's: try the next
            last = str(e)[:160] or e.__class__.__name__
            continue
        mine = [r for r in rows if str(g(r, key)).strip() == part]
        if mine or not rows:                          # rows that aren't this part: the filter was ignored - next form
            return mine, ""
    return None, last or "no filter form accepted"


def read_live(D, code):
    """-> ({data set: rows}, info) for this part and the components of it the pull doesn't have; ({}, info) if not."""
    info = dict(at=dt.datetime.now().strftime("%H:%M"), parts=[], error="", more=False)
    try:
        import x3_api
        env = _env_of(D.root)
        if not env:
            raise SystemExit("couldn't tell which Sage X3 this data is from")
        c = x3_api.for_env(x3_api.load_conf(), env)
        if not c.get("site"):
            raise SystemExit("the read-only Sage X3 settings weren't found (X3_API_CONFIG)")
        sets = x3_api.load_datasets()
        ds = {n: dict(sets[n], filter="") for n in LIVE_FORMS}
        ds["products"] = x3_api.with_optional(c, "products", ds["products"])
    except (Exception, SystemExit) as e:              # noqa: BLE001 - no settings / no answer: say so, change nothing
        info["error"] = f"couldn't read Sage X3: {str(e)[:200]}"
        return {}, info
    got, todo = {n: [] for n in LIVE_FORMS}, [code]
    while todo and len(info["parts"]) < LIVE_MAX:
        part = todo.pop(0)
        info["parts"].append(part)
        mine = {}
        for n, (key, forms) in LIVE_FORMS.items():
            rows, why = _live_rows(x3_api, c, ds[n], key, forms, part)
            if rows is None:
                info["error"] = f"{n} for {part}: {why}"
                return {}, info                       # half a read is worse than none: change nothing
            mine[n] = rows
        if part == code and not mine["products"]:
            return {}, info                           # not in Sage X3 either
        for n in LIVE_FORMS:
            got[n] += mine[n]
        for r in mine["boms"]:
            cpn = str(g(r, "componentProduct.code")).strip()
            if cpn and cpn not in D.prod and cpn not in info["parts"] and cpn not in todo:
                todo.append(cpn)
    info["more"] = bool(todo)
    return got, info


def merge_live(root, got, parts):
    """Today's products / boms / routes = the newest pull, with these parts' rows replaced by what was just read.
    Written beside the pull's own files and swapped in whole (os.replace), so nothing reads half a file."""
    import time
    import x3_api
    today = Path(root) / dt.date.today().isoformat()
    today.mkdir(parents=True, exist_ok=True)
    # 8 Dec (the real-time cache): the portal's worker also writes these files every 30 seconds - wait for its round to
    # finish (a few seconds) so neither undoes the other's change; after 10 seconds go ahead as before
    take = getattr(x3_api, "_take_lock", None)
    lock = None
    for _ in range(40):
        lock = take(root) if take else None
        if lock or not take:
            break
        time.sleep(0.25)
    try:
        env = getattr(x3_api, "env_of_root", lambda r: None)(root)
        if env and hasattr(x3_api, "stamp_env"):
            x3_api.stamp_env(today, env)              # a new day's folder says which Sage X3 it's from
        done = set(parts)
        for n, (key, _) in LIVE_FORMS.items():
            base = rows_of(newest(root, n))
            rows = [r for r in base if str(g(r, key)).strip() not in done] + got[n]
            tmp = today / f"_live_{n}"
            x3_api.write_rows(rows, tmp)
            for ext in (".json", ".csv"):
                os.replace(tmp.with_suffix(ext), today / f"{n}{ext}")
    finally:
        if lock:
            try:
                lock.unlink()
            except OSError:
                pass


def explore(D, code, max_levels=12):
    """_explore; a part the morning's pull doesn't have is read from Sage X3 first (8 Dec)."""
    res = _explore(D, code, max_levels)
    if res.get("found"):
        return res
    got, info = read_live(D, res["code"])
    if got.get("products"):
        merge_live(D.root, got, info["parts"])
        res = _explore(Data(D.root), res["code"], max_levels)
    res["live"] = info
    return res


def meta(D, env=""):
    return dict(env=env, days=D.days, parts=len(D.prod), boms=len(D.bom), routes=len(D.route), po_lines=len(D.po),
                register=(D.register.name if D.register else ""), access_so=len(D.access["SO"]), access_po=len(D.access["PO"]),
                so_lines=len(D.so), missing=[n for n in ("products", "stock", "po_lines", "so_lines", "boms", "routes")
                                             if not D.files.get(n)],
                # 8 Dec: day folders left out because they hold the OTHER environment's data (prototype_orders.newest)
                wrong_env=sorted(prototype_orders.WRONG_ENV.get(str(Path(D.root)), set())))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--env", default="uat")
    ap.add_argument("--exports", default="")
    ap.add_argument("--part", default="")
    a = ap.parse_args(argv)
    D = Data(Path(a.exports) if a.exports else exports_root(a.env))
    print(json.dumps(meta(D, a.env)))
    print(len(parts(D)["rows"]), "parts;", len(pos(D)["rows"]), "PO lines;", len(sos(D)["rows"]), "SO lines")
    if a.part:
        e = explore(D, a.part)
        print(json.dumps({k: e[k] for k in e if k not in ("so", "po", "so_cols", "po_cols")}, default=str)[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())


# 15 Dec (James: "a new screen that can connect to both sage and access supply chain so the ID of both is shown but that
# the part sales order details are on show"): orders that were PART done in Access when they moved - only the remainder
# is in Sage X3 - put back together, line by line, Access beside Sage X3. The work is in part_orders.py (its Access copy,
# read-only, refreshed in the background when over an hour old); it's loaded again when its file changes, no restart.
def _part_orders():
    import importlib.util
    f = Path(__file__).resolve().parent / "part_orders.py"
    m = sys.modules.get("_sdi_part_orders")
    if m is None or getattr(m, "_mtime", None) != f.stat().st_mtime:
        spec = importlib.util.spec_from_file_location("_sdi_part_orders", f)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        m._mtime = f.stat().st_mtime
        sys.modules["_sdi_part_orders"] = m
    return m


def partso(D):
    return _part_orders().build(D, g, day, desc=lambda c: " · ".join(descriptions(D.prod[c])) if c in D.prod else "")
