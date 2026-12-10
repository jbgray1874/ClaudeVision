"""Prototype Live Orders (LO-10, Jira SCRUM-367) - a board of the open order lines that carry a project, from Sage X3.

James, 2 Dec: "build a Prototype live orders screen ... there is a project ID associated with it and there will be part
codes, we will have to check stock levels, associate works orders, purchase orders etc."

Read-only. It reads the same Sage X3 data sets Live Orders' Regenerate pulls (x3_api.py, one folder per day under the
environment's exports folder; each data set from the newest day that has it), so it needs no pull of its own:
    so_lines     the open sales-order lines, with their project (project { id }, an optional field: see x3_api.OPTIONAL)
    products     made or bought (by category: FGML / PHANT made, FGSL / RAWML bought; 4 Dec), description, unit
    stock        on hand by product (status A), less what's allocated
    wo_products  works orders: the one made for this order line, any other for the same part or project
    wo_materials X3's own shortages on those works orders
    boms         the part's components (one level), when no works order holds them yet
    po_lines     open purchase orders for the part, its components, or the project

Which lines (REP-14, agreed 4 Dec): prototype work is a product code starting PROT (PROTO_PREFIX; e.g. PROTO000001,
and Access's placeholder PROTOS). The board shows every open line for a PROTO part, plus the other open lines that carry a
project (all project work, Charlotte); each line says which, and the Prototype (PROTO) tile shows only the prototype
lines. The page narrows it further by project code or prefix.

For each line, in due-date order (so two lines never count the same stock or purchase order twice):
    stock first; then, for a made part, its works order and components; for a bought part, its purchase orders.
    RED   nothing covers it: no works order, a component short with nothing on order, nothing on order to buy, overdue
    AMBER covered, but late or loose: works order or PO after the due date, a works order not tied to this order,
          neither made nor bought in X3
    GREEN in stock, or a works order / PO in time with its components covered

    python prototype_orders.py --env uat [--json out.json] [--xlsx out.xlsx]
    python prototype_orders.py --exports <folder with day folders> ...      (a test copy)
"""
import argparse
import collections
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "integration" / "x3_api"))

SETS = ["so_lines", "products", "stock", "wo_products", "wo_materials", "boms", "po_lines", "customers",
        "sales_invoice_lines", "sales_invoices", "delivery_lines",        # 2 Dec: the project's invoices and deliveries
        "projects"]                                                       # 2 Dec: name, category, status (X3 projects)
HISTORY_SETS = ["sales_invoice_lines", "sales_invoices", "delivery_lines", "customers", "projects"]  # pulled by the page
# 4 Dec (James, from Marc's demo of PROTO000001 in We are SDI): "for prototype, we will have PROTO as the starting 5
# characters for product code", then "it might be PROT I think". PROT covers both: in SDI Mig (2 Dec, 20,133 products)
# only six codes start PROT, all prototype items (PROTMISC, PROTOMISC, PROTOPART, PROTOPRINT, PROTOS, PROTOTUBE), so
# nothing else is caught. The prototype rule (REP-14): a line is prototype work when its product code starts PROT.
# PROTO_PREFIX in the environment changes it without a code change.
PROTO_PREFIX = (os.environ.get("PROTO_PREFIX") or "PROT").strip().upper()


def is_proto(part):
    return str(part or "").strip().upper().startswith(PROTO_PREFIX)
SCHEMA = "sdi.prototype_orders/1"


# ---------------------------------------------------------------- reading the exports
def exports_root(env):
    from x3_api import exports_root as er                 # the same folders Live Orders' pull writes
    return er(env)


WRONG_ENV = {}       # 8 Dec: exports folder -> day folders left out because they hold the other environment's data


def newest(root, name):
    """The newest day folder that has this data set (a day's pull may have stopped part-way). 8 Dec (James: "when we
    switch environments - mig and wearesdi - that we don't mix them up"): a day folder that says it holds the OTHER
    environment's data (environment.json / api_log.json - e.g. copied into the wrong folder by hand) is never read."""
    root = Path(root)
    days = sorted((d for d in root.iterdir() if d.is_dir() and re.fullmatch(r"\d{4}-\d\d-\d\d", d.name)),
                  key=lambda d: d.name, reverse=True) if root.exists() else []
    for d in days + [root]:
        f = d / f"{name}.json"
        if f.exists():
            if d != root and _wrong_env(d, root):
                WRONG_ENV.setdefault(str(root), set()).add(d.name)
                continue
            return f
    return None


def _wrong_env(day, root):
    try:
        from x3_api import wrong_env
    except ImportError:                                   # a copy without the API module: nothing to check against
        return False
    return wrong_env(day, root)


def rows_of(f):
    """A data set's rows. 8 Dec (the real-time cache): through x3_live's shared in-memory copy, so a screen re-reads
    only the data sets whose file changed - every Sage X3 screen that reads through here (Search, Prototype Orders,
    Regional Revenue) shares it. Read straight from the file if x3_live isn't there (an older copy of the repo)."""
    if not f:
        return []
    try:
        from x3_live import cached_rows
    except ImportError:
        cached_rows = None
    if cached_rows:
        return cached_rows(f)
    try:
        r = json.loads(f.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return []
    return r if isinstance(r, list) else r.get("rows", [])


def g(r, *keys):
    """The first non-empty value among keys (the flattened GraphQL names)."""
    for k in keys:
        v = r.get(k)
        if v not in (None, ""):
            return v
    return ""


def num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return 0.0


def day(v):
    m = re.match(r"(\d{4}-\d\d-\d\d)", str(v or ""))
    return m.group(1) if m else ""


def closed(v):
    s = str(v or "").lower()
    return "closed" in s and "notclosed" not in s.replace(" ", "") and "unclosed" not in s


def yes(v):
    return str(v).strip().lower() in ("true", "1", "yes", "y")


# 4 Dec (Sue: "some codes look like bought out not Made. FGML - was in-house made, FGSL - was bought out"). In this
# X3 every FGML AND every FGSL product is flagged both manufactured and purchased (SDI Mig, 2 Dec: 3,459 FGML and
# 4,651 FGSL, all True / True), so the flags can't tell made from bought. The category can: FGML and PHANT are made
# in-house, FGSL and RAWML bought out (runbook 6.1). The flags are used only when the product has no category.
MADE_CATS, BOUGHT_CATS = {"FGML", "PHANT"}, {"FGSL", "RAWML"}


def made_bought(cat, made, bought):
    """-> (made, bought) from the product category; X3's own flags only when there's no category."""
    c = str(cat or "").strip().upper()
    if c in MADE_CATS:
        return True, False
    if c in BOUGHT_CATS:
        return False, True
    return bool(made), bool(bought)


def uk(d):
    """yyyy-mm-dd -> dd/mm/yy, for the reasons people read."""
    return f"{d[8:10]}/{d[5:7]}/{d[2:4]}" if re.fullmatch(r"\d{4}-\d\d-\d\d", d or "") else (d or "")


def sign(h):
    """-1 for a credit note (X3 keeps its amounts positive, with a debit / credit marker), else 1 - as Daily Sales."""
    v = h.get("debitOrCredit")
    try:
        return -1 if float(v) < 0 else 1
    except (TypeError, ValueError):
        pass
    return -1 if "credit" in f"{v or ''} {h.get('category') or ''}".lower() else 1


def q(x):
    x = round(float(x or 0), 3)
    return int(x) if x.is_integer() else x


# ---------------------------------------------------------------- the board
def build(root, today=None, env=""):
    today = today or dt.date.today()
    tdy = today.isoformat()
    files = {n: newest(root, n) for n in SETS}
    data = {n: rows_of(f) for n, f in files.items()}
    notes = []
    if not files["so_lines"]:
        return {"schema": SCHEMA, "meta": {"env": env, "built": dt.datetime.now().isoformat(timespec="seconds"),
                                           "error": "No sales-order lines from Sage X3 yet for this environment - "
                                                    "press Regenerate (on this page or Live Orders) first",
                                           "files": {}}, "tiles": {}, "projects": [], "lines": []}

    # products
    prod = {}
    for r in data["products"]:
        c = str(g(r, "code", "ITMREF")).strip()
        if c:
            cat = g(r, "productCategory.code", "TCLCOD")
            made, bought = made_bought(cat, yes(r.get("isManufactured")), yes(r.get("isPurchased")))
            prod[c] = dict(desc=g(r, "localizedDescription1", "ITMDES1"), cat=cat, unit=g(r, "stockUnit.code"),
                           made=made, bought=bought)
    names = {str(g(r, "_id", "code")): g(r, "companyName1", "shortCompanyName") for r in data["customers"]}
    # the X3 project record (x3ProjectManagement.project: fields listed on We are SDI, 2 Dec)
    pinfo_by = {}
    for r in data["projects"]:
        pid = str(g(r, "id", "_id"))
        if pid:
            pinfo_by[pid] = dict(name=g(r, "localizedDescription", "localizedShortDescription"),
                                 category=g(r, "category.code"), category_name=g(r, "category.description"),
                                 project_status=g(r, "projectStatus"), type=g(r, "type"), closed=yes(r.get("isClosed")),
                                 customer=str(g(r, "customer._id")), rep=g(r, "salesRepresentative.name"),
                                 start=day(g(r, "startDate", "openingDate")), end=day(r.get("endDate")),
                                 due=day(r.get("dueDate")))
    pname = {}                                         # names carried on the lines, when the projects aren't pulled
    for r in data["so_lines"] + data["po_lines"]:
        pid, nm = str(g(r, "project.id") or ""), g(r, "project.localizedDescription")
        if pid and nm:
            pname.setdefault(pid, nm)

    # stock: status A (or blank), on hand less allocated
    stock = collections.defaultdict(lambda: [0.0, 0.0])          # part -> [on hand, allocated]
    for r in data["stock"]:
        if str(g(r, "status.code", "status")).upper() not in ("A", ""):
            continue
        p = str(g(r, "product.code", "product._id")).strip().split("|")[0]   # 10 Dec: "<code>|<site>" in Sage X3
        stock[p][0] += num(r.get("quantityInStockUnit"))
        stock[p][1] += num(r.get("allocatedQuantity"))
    free = {p: max(0.0, v[0] - v[1]) for p, v in stock.items()}

    # BOMs: one level, the first BOM code of each parent (alternatives aren't added together)
    bom_alt, bom = {}, collections.defaultdict(list)
    for r in data["boms"]:
        par, cpn = str(g(r, "parentProduct.code")).strip(), str(g(r, "componentProduct.code")).strip()
        if not par or not cpn:
            continue
        end = day(r.get("validityEndDate"))
        if end and end < tdy:
            continue
        alt = str(g(r, "bomCode._id", "bomCode") or "")
        bom_alt.setdefault(par, alt)
        if alt == bom_alt[par]:
            bom[par].append((cpn, num(g(r, "linkQuantity", "linkQuantityInBomUnit"))))

    # works orders (open: not closed, not planned / suggested)
    wos, wo_by_so, wo_by_part, wo_by_project = {}, collections.defaultdict(list), collections.defaultdict(list), \
        collections.defaultdict(list)
    for r in data["wo_products"]:
        st = str(g(r, "workOrderStatus")).lower()
        if closed(r.get("lineStatus")) or closed(st) or st in ("planned", "suggested", "2", "3"):
            continue
        w = dict(wo=str(g(r, "workOrder.number", "workOrder")), part=str(g(r, "product.code")).strip(),
                 so=str(g(r, "salesOrder.id", "salesOrder") or ""), status=g(r, "workOrderStatus"),
                 qty=num(r.get("expectedQuantity")), done=num(r.get("totalCompletedQuantity")),
                 left=num(r.get("remainingQuantity")) if r.get("remainingQuantity") not in (None, "")
                 else max(0.0, num(r.get("expectedQuantity")) - num(r.get("totalCompletedQuantity"))),
                 start=day(r.get("startDate")), end=day(r.get("endDate")), rev=g(r, "majorProductVersion.code"),
                 project=str(g(r, "project.id", "project") or ""))
        if not w["wo"]:
            continue
        wos[(w["wo"], w["part"])] = w
        wo_by_part[w["part"]].append(w)
        if w["so"]:
            wo_by_so[(w["so"], w["part"])].append(w)
        if w["project"]:
            wo_by_project[w["project"]].append(w)
    short_by_wo = collections.defaultdict(list)                  # X3's own shortages on each works order
    for r in data["wo_materials"]:
        s = num(r.get("shortageQuantity"))
        if s > 0:
            short_by_wo[str(g(r, "number.number", "workOrder.number", "number"))].append(
                dict(part=str(g(r, "product.code")).strip(), short=s, need=num(r.get("requiredQuantity")),
                     date=day(r.get("requirementDate"))))

    # purchase orders (open lines with something left to receive)
    po_by_part, po_by_project = collections.defaultdict(list), collections.defaultdict(list)
    for r in data["po_lines"]:
        if yes(r.get("isClosed")) or closed(r.get("lineStatus")):
            continue
        left = num(r.get("remainingQuantityToReceiveInPurchaseUnit")) if r.get(
            "remainingQuantityToReceiveInPurchaseUnit") not in (None, "") else \
            num(r.get("quantityInPurchaseUnitOrdered")) - num(r.get("quantityInPurchaseUnitReceived"))
        if left <= 0:
            continue
        p = dict(po=str(g(r, "purchaseOrder.id", "purchaseOrder")), line=g(r, "lineNumber"),
                 part=str(g(r, "product.code")).strip(), supplier=str(g(r, "orderFromSupplier._id", "orderFromSupplier")),
                 left=left, due=day(r.get("expectedReceiptDate")), unit=g(r, "purchaseUnit.code"),
                 project=str(g(r, "project.id", "project") or ""))
        po_by_part[p["part"]].append(p)
        if p["project"]:
            po_by_project[p["project"]].append(p)
    for v in po_by_part.values():
        v.sort(key=lambda p: p["due"] or "9999")

    # the order lines: open, with a project or a PROTO part
    has_project = any(("project.id" in r or "salesOrder.project.id" in r) for r in data["so_lines"])
    if not has_project:
        notes.append("Sage X3 gave no project on the sales-order lines (the project field isn't in this X3's pull "
                     "yet, or no line has one): only lines for prototype parts (product code starting " + PROTO_PREFIX + ") are shown. Regenerate Live Orders "
                     "once to add the project field.")
    lines = []
    for r in data["so_lines"]:
        if closed(r.get("lineStatus")):
            continue
        ordered, deliv = num(r.get("quantityInSalesUnitOrdered")), num(r.get("quantityInSalesUnitDelivered"))
        out = ordered - deliv
        if out <= 0:
            continue
        part = str(g(r, "product.code")).strip()
        desc = g(r, "productDescriptionInUserLanguage") or prod.get(part, {}).get("desc", "")
        project = str(g(r, "project.id", "salesOrder.project.id") or "")
        proto = is_proto(part)
        if not (proto or project):
            continue
        why = "prototype part" if proto else "project"
        cust = str(g(r, "soldToCustomer._id", "soldToCustomer.code", "soldToCustomer"))
        lines.append(dict(project=project or "(no project)", why=why, proto=proto, so=str(g(r, "salesOrder.id", "salesOrder")),
                          line=g(r, "lineNumber"), customer=cust, customer_name=names.get(cust, ""),
                          cust_ref=g(r, "salesOrder.customerOrderReference"), part=part, desc=desc,
                          ordered=ordered, delivered=deliv, outstanding=out, order_date=day(r.get("orderDate")),
                          due=day(r.get("requestedDeliveryDate")), unit=g(r, "salesUnit.code")))
    lines.sort(key=lambda x: (x["due"] or "9999", x["so"], str(x["line"])))

    # cover each line in due-date order: stock, then works order + components, or purchase orders
    stock_left = dict(free)
    po_left = {(p["po"], str(p["line"]), p["part"]): p["left"] for v in po_by_part.values() for p in v}

    def take_stock(part, need):
        got = min(stock_left.get(part, 0.0), need)
        stock_left[part] = stock_left.get(part, 0.0) - got
        return got

    def take_pos(part, need):
        """[(po, taken)] from the part's open POs, earliest first."""
        out = []
        for p in po_by_part.get(part, []):
            if need <= 0:
                break
            k = (p["po"], str(p["line"]), p["part"])
            t = min(po_left.get(k, 0.0), need)
            if t > 0:
                po_left[k] -= t
                need -= t
                out.append((p, t))
        return out, need

    for ln in lines:
        part, out, due = ln["part"], ln["outstanding"], ln["due"]
        pinfo = prod.get(part, {})
        made = bool(bom.get(part)) or pinfo.get("made")
        bought = pinfo.get("bought") and not bom.get(part)
        ln["make_buy"] = "Make" if made else "Buy" if bought else "?"
        ln["stock_on_hand"] = q(stock.get(part, [0, 0])[0])
        ln["stock_free"] = q(free.get(part, 0.0))
        got = take_stock(part, out)
        ln["from_stock"] = q(got)
        todo = out - got
        ln["to_cover"] = q(todo)
        red, amber = [], []
        linked = wo_by_so.get((ln["so"], part), [])
        others = [w for w in wo_by_part.get(part, []) if w not in linked]
        proj_wos = [w for w in wo_by_project.get(ln["project"], []) if w["part"] != part]
        ln["wos"] = ([dict(w, link="this order") for w in linked] + [dict(w, link="same part") for w in others]
                     + [dict(w, link="same project") for w in proj_wos])
        for w in ln["wos"]:
            w["shortages"] = short_by_wo.get(w["wo"], []) if w["link"] == "this order" else []
            w.update(qty=q(w["qty"]), done=q(w["done"]), left=q(w["left"]))
        ln["pos"], ln["comps"] = [], []
        if due and due < tdy:
            red.append(f"Overdue: due {uk(due)}, {q(out)} still to deliver")
        if todo > 0 and made:
            if not linked:
                (amber if others else red).append(
                    "Works order for this part isn't tied to this order" if others else "No works order")
            for w in linked:
                if due and w["end"] and w["end"] > due:
                    amber.append(f"Works order {w['wo']} ends {uk(w['end'])}, after the due date")
            wo_left = sum(w["left"] for w in linked)
            if linked and wo_left < todo:
                amber.append(f"Works order(s) make {q(wo_left)}, {q(todo)} needed")
            # components: with a works order, X3's own shortages on it (already net of what X3 allocated to it);
            # without one (or no works-order materials pulled), the BOM for what's still to make
            needs = collections.defaultdict(float)
            if linked and files["wo_materials"]:
                for w in linked:
                    for s in short_by_wo.get(w["wo"], []):
                        needs[s["part"]] += s["short"]
                src = "works order shortage"
            else:
                for cpn, per in bom.get(part, []):
                    needs[cpn] += per * todo
                src = "BOM"
            for cpn, need in needs.items():
                if need <= 0:
                    continue
                s_got = take_stock(cpn, need) if src == "BOM" else 0.0
                taken, short = take_pos(cpn, need - s_got)
                c = dict(part=cpn, desc=prod.get(cpn, {}).get("desc", ""), need=q(need), source=src,
                         from_stock=q(s_got), on_po=q(sum(t for _, t in taken)), short=q(short),
                         po_due=max((p["due"] for p, _ in taken), default=""))
                ln["comps"].append(c)
                for p, t in taken:
                    ln["pos"].append(dict(p, taken=q(t), left=q(p["left"]), why=f"component {cpn}"))
                if short > 0:
                    red.append(f"{cpn}: {q(short)} short, nothing on order")
                elif c["po_due"] and ((due and c["po_due"] > due) or c["po_due"] < tdy):
                    amber.append(f"{cpn}: on order, due {uk(c['po_due'])}" + (" (late)" if c["po_due"] < tdy else ""))
        elif todo > 0 and bought:
            taken, short = take_pos(part, todo)
            for p, t in taken:
                ln["pos"].append(dict(p, taken=q(t), left=q(p["left"]), why="this part"))
                if due and p["due"] and p["due"] > due:
                    amber.append(f"PO {p['po']} due {uk(p['due'])}, after the order's due date")
                elif p["due"] and p["due"] < tdy:
                    amber.append(f"PO {p['po']} was due {uk(p['due'])} (late)")
            if short > 0:
                red.append(f"{q(short)} to buy, nothing on order")
        elif todo > 0:
            amber.append("Neither made (no BOM) nor bought in Sage X3 - check the product")
        for p in po_by_project.get(ln["project"], []):                 # anything else bought for the project
            if p["part"] != part and not any(x["po"] == p["po"] and x["part"] == p["part"] for x in ln["pos"]):
                ln["pos"].append(dict(p, taken=0, left=q(p["left"]), why="same project"))
        ln["status"] = "red" if red else "amber" if amber else "green"
        ln["reasons"] = red + amber or (["In stock"] if todo <= 0 else ["On track"])
        for k in ("ordered", "delivered", "outstanding"):
            ln[k] = q(ln[k])

    # 2 Dec (James: "a Project Name / Code associates itself with a prototype job, and there will then be sales
    # invoices, part numbers, etc. associated with that job"): the project's invoices and deliveries, from the invoice
    # and delivery lines' project { id } (confirmed on We are SDI, 1 Dec) - whatever the newest pull holds
    heads = {str(g(r, "id")): r for r in data["sales_invoices"]}
    hist = collections.defaultdict(lambda: dict(invoices=[], deliveries=[]))
    for r in data["sales_invoice_lines"]:
        pjc = str(g(r, "project.id", "project") or "")
        if not pjc:
            continue
        inv = str(g(r, "salesInvoice.id", "salesInvoice"))
        h = heads.get(inv, {})
        sg = sign(h)
        cust = str(g(r, "billToCustomer._id", "billToCustomer"))
        part = str(g(r, "product.code")).strip()
        hist[pjc]["invoices"].append(dict(
            invoice=inv, date=day(g(r, "invoiceDate") or h.get("invoiceDate")), so=str(g(r, "salesOrder.id", "salesOrder")),
            line=g(r, "salesOrderLineNumber"), customer=cust, customer_name=names.get(cust, ""), part=part,
            desc=g(r, "productDescriptionInUserLanguage") or prod.get(part, {}).get("desc", ""),
            qty=q(num(r.get("quantityInSalesUnitInvoiced")) * sg), amount=round(num(r.get("lineAmountExcludingTax")) * sg, 2),
            currency=g(h, "currency.code"), credit=sg < 0))
    for r in data["delivery_lines"]:
        pjc = str(g(r, "project.id", "project") or "")
        if not pjc:
            continue
        cust = str(g(r, "soldToCustomer._id", "soldToCustomer"))
        part = str(g(r, "product.code")).strip()
        hist[pjc]["deliveries"].append(dict(
            delivery=str(g(r, "salesDelivery.id", "salesDelivery")), date=day(r.get("shipmentDate")),
            so=str(g(r, "salesOrder.id", "salesOrder")), line=g(r, "salesOrderLineNumber"), customer=cust,
            customer_name=names.get(cust, ""), part=part,
            desc=g(r, "productDescriptionInUserLanguage") or prod.get(part, {}).get("desc", ""),
            qty=q(num(r.get("quantityInSalesUnitDelivered")))))
    if not files["sales_invoice_lines"] and not files["delivery_lines"]:
        notes.append("No sales invoices or deliveries read yet for this environment: press Regenerate on this page "
                     "(it pulls them after Live Orders' data) to see each project's invoices and deliveries.")

    # projects
    pj = collections.OrderedDict()
    for ln in sorted(lines, key=lambda x: x["project"]):
        p = pj.setdefault(ln["project"], dict(project=ln["project"], customers=set(), lines=0, red=0, amber=0, green=0,
                                             first_due="", orders=set(), value=0.0))
        p["lines"] += 1
        p[ln["status"]] += 1
        p["customers"].add(ln["customer_name"] or ln["customer"])
        p["orders"].add(ln["so"])
        if ln["due"] and (not p["first_due"] or ln["due"] < p["first_due"]):
            p["first_due"] = ln["due"]
    for pjc, h in hist.items():                    # a project with history but nothing open: shown as done
        if pjc not in pj:
            pj[pjc] = dict(project=pjc, customers=set(), lines=0, red=0, amber=0, green=0, first_due="", orders=set(),
                           value=0.0)
        for x in h["invoices"] + h["deliveries"]:
            pj[pjc]["customers"].add(x["customer_name"] or x["customer"])
            if x["so"]:
                pj[pjc]["orders"].add(x["so"])
    projects = []
    for p in pj.values():
        p["customers"], p["orders"] = sorted(c for c in p["customers"] if c), sorted(p["orders"])
        p["status"] = ("red" if p["red"] else "amber" if p["amber"] else "green") if p["lines"] else "done"
        p.pop("value")
        h = hist.get(p["project"], dict(invoices=[], deliveries=[]))
        p["invoices"] = sorted(h["invoices"], key=lambda x: (x["date"], x["invoice"]), reverse=True)
        p["deliveries"] = sorted(h["deliveries"], key=lambda x: (x["date"], x["delivery"]), reverse=True)
        tot = collections.defaultdict(float)
        for x in p["invoices"]:
            tot[x["currency"] or "?"] += x["amount"]
        p["invoiced"] = {k: round(v, 2) for k, v in tot.items()}
        p["last_invoice"] = p["invoices"][0]["date"] if p["invoices"] else ""
        x = pinfo_by.get(p["project"], {})
        p.update(name=x.get("name") or pname.get(p["project"], ""), category=x.get("category", ""),
                 category_name=x.get("category_name", ""), project_status=x.get("project_status", ""),
                 rep=x.get("rep", ""), start=x.get("start", ""), end=x.get("end", ""), due=x.get("due", ""),
                 x3_closed=x.get("closed", False))
        if x.get("customer") and not p["customers"]:
            p["customers"] = [names.get(x["customer"]) or x["customer"]]
        projects.append(p)
    projects.sort(key=lambda p: ({"red": 0, "amber": 1, "green": 2, "done": 3}[p["status"]],
                                 p["first_due"] or "9999", "" if p["status"] != "done" else p["last_invoice"]))

    tiles = dict(projects=len(projects), lines=len(lines), proto=sum(bool(x.get("proto")) for x in lines), red=sum(x["status"] == "red" for x in lines),
                 amber=sum(x["status"] == "amber" for x in lines), green=sum(x["status"] == "green" for x in lines),
                 overdue=sum(bool(x["due"] and x["due"] < tdy) for x in lines),
                 no_wo=sum("No works order" in x["reasons"] for x in lines),
                 short=sum(any(c["short"] > 0 for c in x["comps"]) or any("nothing on order" in r for r in x["reasons"])
                           for x in lines),
                 wos=len({w["wo"] for x in lines for w in x["wos"] if w["link"] == "this order"}),
                 pos=len({p["po"] for x in lines for p in x["pos"]}),
                 invoices=len({x["invoice"] for p in projects for x in p["invoices"]}),
                 deliveries=len({x["delivery"] for p in projects for x in p["deliveries"]}),
                 done=sum(p["status"] == "done" for p in projects))
    meta = dict(env=env, built=dt.datetime.now().isoformat(timespec="seconds"), today=tdy, project_field=has_project,
                files={n: (dict(day=f.parent.name, rows=len(data[n])) if f else None) for n, f in files.items()},
                notes=notes, rule=f"Prototype work = a product code starting {PROTO_PREFIX} (agreed 4 Dec, e.g. PROTO000001). The "
                                  "board shows every open sales-order line for a prototype part, plus the other open "
                                  "lines that carry a project; the Prototype lines tile shows only the prototype lines.")
    return {"schema": SCHEMA, "meta": meta, "tiles": tiles, "projects": projects, "lines": lines}


# ---------------------------------------------------------------- the workbook
def write_xlsx(board, path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    fills = {"red": "F8D7DA", "amber": "FFE8B3", "green": "D4EDDA"}
    head = PatternFill("solid", fgColor="1F3A5F")
    wb = Workbook()

    def sheet(title, cols, rows, widths, status_col=None):
        ws = wb.create_sheet(title)
        ws.append(cols)
        for c in ws[1]:
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), head, Alignment(wrap_text=True, vertical="top")
        for r in rows:
            ws.append(r)
            if status_col is not None and r[status_col] in fills:
                for c in ws[ws.max_row]:
                    c.fill = PatternFill("solid", fgColor=fills[r[status_col]])
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = "A2"
        if rows:
            ws.auto_filter.ref = ws.dimensions
        return ws

    m, t = board["meta"], board["tiles"]
    ws = wb.active
    ws.title = "Read me"
    for r in ([["Prototype Live Orders - from Sage X3 (read-only)"], [],
              ["Environment", m.get("env", "")], ["Built", m.get("built", "")], ["Which lines", m.get("rule", "")],
              ["Projects", t.get("projects")], ["Order lines", t.get("lines")],
              ["Red / amber / green", f"{t.get('red')} / {t.get('amber')} / {t.get('green')}"], [],
              ["Status", "RED: nothing covers it (no works order, a component short with nothing on order, nothing on "
                         "order to buy, or overdue). AMBER: covered but late or loose. GREEN: in stock, or a works "
                         "order / PO in time with its components covered."],
              ["Stock", "Free stock (status A, less allocated) is given to lines in due-date order, so two lines "
                        "never count the same stock. Purchase orders are shared out the same way."],
              ["Data", ", ".join(f"{k} {v['day']} ({v['rows']} rows)" for k, v in (m.get("files") or {}).items() if v)]]
              + [["Note", n] for n in m.get("notes", [])]):
        ws.append(r)
    ws["A1"].font = Font(bold=True, size=14)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 22, 120
    for row in ws.iter_rows(min_row=3):
        row[1].alignment = Alignment(wrap_text=True, vertical="top") if len(row) > 1 else None
    sheet("Projects", ["Project", "Name", "Category", "X3 status", "Status", "Open lines", "Red", "Amber", "Green", "First due", "Customers",
                       "Sales orders", "Invoices", "Invoiced (excl. tax)", "Last invoice", "Deliveries"],
          [[p["project"], p.get("name", ""), p.get("category_name") or p.get("category", ""), p.get("project_status", ""),
            p["status"], p["lines"], p["red"], p["amber"], p["green"], p["first_due"],
            ", ".join(p["customers"]), ", ".join(p["orders"]), len({x["invoice"] for x in p.get("invoices", [])}),
            "; ".join(f"{c} {v:,.2f}" for c, v in (p.get("invoiced") or {}).items()), p.get("last_invoice", ""),
            len({x["delivery"] for x in p.get("deliveries", [])})] for p in board["projects"]],
          [16, 30, 16, 12, 9, 9, 6, 7, 7, 11, 30, 40, 9, 18, 11, 10], status_col=4)
    sheet("Order lines", ["Project", "Status", "Why", "Sales order", "Line", "Customer", "Customer ref", "Part",
                          "Description", "Make / buy", "Ordered", "Delivered", "Outstanding", "Due", "Free stock",
                          "From stock", "To cover", "Works orders", "Purchase orders", "Reasons"],
          [[x["project"], x["status"], x["why"], x["so"], x["line"], x["customer_name"] or x["customer"],
            x["cust_ref"], x["part"], x["desc"], x["make_buy"], x["ordered"], x["delivered"], x["outstanding"],
            x["due"], x["stock_free"], x["from_stock"], x["to_cover"],
            ", ".join(f"{w['wo']} ({w['link']})" for w in x["wos"]),
            ", ".join(sorted({p["po"] for p in x["pos"]})), "; ".join(x["reasons"])] for x in board["lines"]],
          [14, 8, 10, 13, 6, 22, 14, 18, 28, 8, 9, 9, 10, 11, 9, 9, 9, 30, 22, 60], status_col=1)
    sheet("Works orders", ["Project", "Sales order", "Part", "Works order", "Link", "Status", "Qty", "Done", "Left",
                           "Start", "End", "Rev", "X3 shortages"],
          [[x["project"], x["so"], w["part"], w["wo"], w["link"], w["status"], w["qty"], w["done"], w["left"],
            w["start"], w["end"], w["rev"], "; ".join(f"{s['part']} {q(s['short'])}" for s in w.get("shortages", []))]
           for x in board["lines"] for w in x["wos"]], [14, 13, 18, 14, 12, 10, 7, 7, 7, 11, 11, 6, 40])
    sheet("Purchase orders", ["Project", "Sales order", "For", "PO", "Line", "Part", "Supplier", "Left to receive",
                              "Taken for this line", "Expected"],
          [[x["project"], x["so"], p["why"], p["po"], p["line"], p["part"], p["supplier"], p["left"], p["taken"],
            p["due"]] for x in board["lines"] for p in x["pos"]], [14, 13, 18, 13, 6, 18, 12, 12, 12, 11])
    sheet("Invoices", ["Project", "Invoice", "Date", "Customer", "Sales order", "Line", "Part", "Description", "Qty",
                       "Amount (excl. tax)", "Currency", "Credit note"],
          [[p["project"], x["invoice"], x["date"], x["customer_name"] or x["customer"], x["so"], x["line"], x["part"],
            x["desc"], x["qty"], x["amount"], x["currency"], "yes" if x["credit"] else ""]
           for p in board["projects"] for x in p.get("invoices", [])], [14, 16, 11, 22, 14, 6, 18, 28, 8, 14, 9, 9])
    sheet("Deliveries", ["Project", "Delivery", "Shipped", "Customer", "Sales order", "Line", "Part", "Description", "Qty"],
          [[p["project"], x["delivery"], x["date"], x["customer_name"] or x["customer"], x["so"], x["line"], x["part"],
            x["desc"], x["qty"]] for p in board["projects"] for x in p.get("deliveries", [])],
          [14, 16, 11, 22, 14, 6, 18, 28, 8])
    sheet("Components", ["Project", "Sales order", "Part", "Component", "Description", "From", "Needed", "From stock",
                         "On order", "Short", "PO due"],
          [[x["project"], x["so"], x["part"], c["part"], c["desc"], c["source"], c["need"], c["from_stock"], c["on_po"],
            c["short"], c["po_due"]] for x in board["lines"] for c in x["comps"]],
          [14, 13, 18, 18, 28, 18, 9, 10, 9, 8, 11])
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--env", default="uat", help="mig = SDI Mig, uat = We are SDI")
    ap.add_argument("--exports", default="", help="an exports folder instead of the environment's")
    ap.add_argument("--json", default="")
    ap.add_argument("--xlsx", default="")
    ap.add_argument("--today", default="", help="yyyy-mm-dd (tests)")
    a = ap.parse_args(argv)
    root = Path(a.exports) if a.exports else exports_root(a.env)
    board = build(root, dt.date.fromisoformat(a.today) if a.today else None, a.env)
    if a.json:
        Path(a.json).write_text(json.dumps(board, indent=1, default=str), encoding="utf-8")
    if a.xlsx:
        write_xlsx(board, a.xlsx)
    t = board["tiles"]
    print(board["meta"].get("error") or f"{t['projects']} projects, {t['lines']} lines: {t['red']} red, {t['amber']} "
                                        f"amber, {t['green']} green")
    for n in board["meta"].get("notes", []):
        print("NOTE:", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
