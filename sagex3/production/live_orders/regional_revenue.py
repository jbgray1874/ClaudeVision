"""Regional Revenue Generation (4 Dec, for the board): Sage X3 sales revenue by where the product came from - in-house,
China, Poland, sub-con UK, design work, other overseas - from the sales invoice lines. Read-only.

James, 4 Dec: "what would be the easiest way of reviewing revenue generated from China / Poland / In-house manufactured
/ sub-con UK / Design work? Would assigning a category type to each be the solution, or is there an easier way?" and
"build the revenue screen ... Regional Revenue Generation Sage X3 ... for the board of directors". Agreed approach
(SCRUM-330): derive what Sage X3 already knows; a light tag only where it can't (design work, or to override).

Each invoice line gets ONE source, first rule that applies:
  1. tag        the product's Revenue source tag (held by the portal per product until Sage X3 has the product
                statistical group "Revenue source"; Finance tag design work, and can override any derived answer)
  -- the ORDER's own evidence first (6 Dec, after Acuity's advice to James Ryan: "the same product could be sold into
     more than one of these scenarios ... consider an attribute of the transaction itself ... project"):
  2. works order  a works order line for this product made for this sales order (workOrderProductLine.salesOrder)
                = in-house, whatever the product's category
  3. project PO   a purchase order line for this product on this invoice line's project (Charlotte, 2 Dec: every
                job other than a repeat / standard line has a project) = that supplier's country. A project billed
                to more than one customer (e.g. the migration's general P00003) is a general project, not the
                order's own, and isn't used
  -- then the PRODUCT:
  4. in-house   the product is made: category FGML or PHANT (prototype_orders.made_bought)
  5. supplier   the product is bought (FGSL / RAWML - raw materials sold on included, James 4 Dec): the country of the
                supplier on the latest purchase order line for that product on or before the invoice date; failing
                that the earliest after it; failing that a product -> country reference file (Access purchase
                history, optional). CN = China, HK = China (ASSUMED - question to James Ryan), PL = Poland,
                GB / blank = Sub-con UK, any other country = Other overseas
  6. unclassified  no product, no category, or a bought product with no supplier found - listed, never guessed
7 Dec, James Ryan's answers (the 10 questions):
  * UK split: a UK supplier MARKED sub-con on the screen = Sub-con UK; any other UK supplier = UK bought-in ("bought in
    to be split from UK sub-con"). Marks are kept with the screen's tags, as "SUP:<supplier code>" = ukcon.
  * "UK sub-contracted work often have works orders": a product whose accounting code is FG_OUTSRC (outsourced, sales
    account 600500) is not counted in-house because of its works order (rule 2) - it follows its PO (rules 3 and 5).
  * 7 Dec, the rest of his point: a job made on a works order that a UK sub-con supplier worked on. A purchase order
    line names the works order it was raised for (purchaseOrderLine.workInProgressOrderNumber, and its sales order:
    salesOrder { id } - both listed by `x3_api.py fields` on We are SDI, 7 Dec). So, after the tag: a PO on this
    order's works order to a supplier marked sub-con = Sub-con UK (as Access's history already did); and before the
    project PO: a PO raised for this very sales order = that supplier's country.
  * 2026 from Access, for comparisons with last year: access_history.json in the exports folder (made by
    regional_revenue_history.py from the read-only regional_revenue_history.sql) - Access's invoiced lines classified by
    the same rules, from Access's own works orders and purchase orders, for dates before Sage X3's first invoice.
Revenue = the line's amount excluding tax, in GBP (the invoice header's company-currency total / its own-currency
total, applied to the line); credit notes count negative. Migrated opening items (types MINV, MCRN, MREC, MJDT,
MJCT) are not revenue and are left out. Both dates are kept (invoice date, accounting date): the page chooses.

    python regional_revenue.py --env uat [--json out.json] [--exports <folder>]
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "integration" / "x3_api"))
from prototype_orders import day, exports_root, g, made_bought, newest, num, rows_of, yes  # noqa: E402

SCHEMA = "sdi.regional_revenue/1"
TEST_ENVS = {"mig", "uat"}      # SDI Mig and We are SDI: test invoices, so Access for all its dates (7 Dec)
SETS = ["sales_invoice_lines", "sales_invoices", "products", "po_lines", "suppliers", "customers", "wo_products",
        "deliveries",                              # 7 Dec: the ship-to country, for UK / export
        "wo_operations",                           # 7 Dec: sub-contract operations on works orders (the check script)
        "access_history"]                          # 7 Dec (James Ryan): 2026 from Access, put there by hand, never pulled
PULL_SETS = ["sales_invoices", "sales_invoice_lines", "suppliers", "customers", "po_lines",   # the page's "read fresh"
             "wo_products",                     # 6 Dec: the works order lines, for "made for this sales order"
             "deliveries",                      # 7 Dec: the delivery's ship-to country, for UK / export
             "wo_operations"]                   # 7 Dec: works order operations with their sub-con supplier / PO
# the board's sources, in this fixed order (the page colours them in the same order, never by rank)
SOURCES = [("inhouse", "In-house manufactured"), ("china", "China"), ("poland", "Poland"), ("ukcon", "Sub-con UK"),
           ("ukbought", "UK bought-in"),       # 7 Dec (James Ryan): "bought in to be split from UK sub-con"
           ("design", "Design work"), ("overseas", "Other overseas"), ("unclassified", "Unclassified")]
SOURCE_IDS = {s for s, _ in SOURCES}
# each source's colour slot on the page: fixed per source, so adding UK bought-in (slot 8, violet) repaints nothing
SLOT = {"inhouse": 1, "china": 2, "poland": 3, "ukcon": 4, "design": 5, "overseas": 6, "unclassified": 7, "ukbought": 8}
COUNTRY = {"CN": "china", "HK": "china", "PL": "poland", "GB": "uk", "UK": "uk", "": "uk"}   # HK = China: James Ryan, 7 Dec
SUP_MARK = "SUP:"                               # a supplier's mark in the tags: "SUP:<code>" = {"v": "ukcon", ...}
# 7 Dec (James: "for the revenue view we should do UK / export split"): where we SOLD to, as opposed to where the
# product came from. Sage X3 gives the delivery's ship-to country as a name (shipToCustomerCountryName) and the
# customer's as a code (country { code }); these count as the UK, anything else named is export.
UK_NAMES = {"UNITED KINGDOM", "UK", "GB", "GREAT BRITAIN", "ENGLAND", "SCOTLAND", "WALES", "NORTHERN IRELAND",
            "UNITED KINGDOM OF GREAT BRITAIN AND NORTHERN IRELAND"}
UK_CODES = {"GB", "UK", "XI"}                       # XI: Northern Ireland, as some systems code it since 2021
DESTS = [("uk", "UK"), ("export", "Export")]
# 7 Dec (Marc Davies, Acuity): the product's accounting code - defaulted from its category, but kept on the product -
# is FG_MANUF, FG_OUTSRC or RAWMAT, and decides the sales account (Jim Hildreth, 18 Nov: 600100 / 600500 / 600400).
# Made / bought follows it where Sage X3 gives it, so in-house vs bought-in ties to the sales ledger; else the category.
ACC = {"FG_MANUF": ("made", "600100", "Manufactured finished goods"),
       "FG_OUTSRC": ("bought", "600500", "Outsourced finished goods"),
       "RAWMAT": ("bought", "600400", "Raw materials")}


def acc_of(r):
    """(FG_MANUF / FG_OUTSRC / RAWMAT or '', what Sage X3 showed). Read from the code or its description, as Sage X3
    may give a record key as the _id (it does for customers)."""
    raw = " ".join(x for x in (str(g(r, "accountingCode._id") or "").strip(),
                               str(g(r, "accountingCode.localizedDescription") or "").strip()) if x)
    u = raw.upper().replace("-", "_")
    if "FG_MANUF" in u or "MANUFACTURED" in u:
        return "FG_MANUF", raw
    if "FG_OUTSRC" in u or "OUTSOURCED" in u:
        return "FG_OUTSRC", raw
    if "RAWMAT" in u or "RAW MATERIAL" in u:
        return "RAWMAT", raw
    return "", raw
DEST_HOW = {"delivery": "the delivery's ship-to country", "customer": "the customer's country (no delivery on the line)",
            "none": "no country on the delivery or the customer: counted as UK"}
MIGRATION_TYPES = {"MINV", "MCRN", "MREC", "MJDT", "MJCT"}
# words that suggest design work, for the Unclassified list's "looks like design" hint only - never classified by them
DESIGN_HINT = re.compile(r"\bDESIGN|\bARTWORK\b|TECHNICAL DRAWING|\bVISUALS?\b|\bRENDER", re.I)
REASONS = {"tag": "Revenue source tag", "wo": "Made in-house on a works order for this sales order",
           "po_so": "Supplier on the purchase order raised for this sales order",
           "po_wo_subcon": "Its works order has a purchase order with a UK sub-con supplier",
           "made_acc": "Made in-house (accounting code FG_MANUF)",
           "po_project": "Supplier on the purchase order for this project", "made": "Made in-house (category)",
           "po": "Supplier on the latest PO before the invoice", "po_after": "Supplier on the first PO after the invoice",
           "ref": "Supplier country from the purchase history file", "no_po": "Bought, but no purchase order found",
           "no_supplier": "The PO's supplier isn't in the supplier list",
           "no_product": "No product on the line", "no_category": "Product has no category in Sage X3"}


def source_of(ctry, sup, subcon):
    """The board's source for a supplier's country: UK split by the supplier's sub-con mark (James Ryan, 7 Dec)."""
    s = COUNTRY.get(ctry, "overseas")
    return ("ukcon" if sup in subcon else "ukbought") if s == "uk" else s


def credit_ids(heads):
    return {str(g(h, "id")) for h in heads
            if str(h.get("debitOrCredit")).strip().lower() in ("-1", "credit")
            or "credit" in str(h.get("category") or "").lower()}


def read_ref(path):
    """An optional product -> supplier country file (columns product, country), e.g. from Access's purchase history."""
    out = {}
    if path and Path(path).exists():
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                p = str(r.get("product") or r.get("Product") or "").strip().upper()
                c = str(r.get("country") or r.get("Country") or "").strip().upper()
                if p:
                    out[p] = c
    return out


def _gbp(v):
    return f"£{v:,.0f}"


def access_history(path, x3_first, prod, tags, subcon, sup_name, cust_ctry, notes):
    """2026 from Access (James Ryan, 7 Dec: "bring 2026 in from Access" - comparisons with last year from day one).
    access_history.json, written by regional_revenue_history.py from the read-only regional_revenue_history.sql:
    Access's invoiced lines (UDEF_SALES_HISTORY_VIEW_V2, as the Daily Sales report reads them), its works orders made
    for a sales order (ASC_WOR_TBL), its purchase order lines (POR_TBL, with the sales order and works order they were
    raised for) and each supplier's country (PL_ACCOUNTS), with Sage X3's customer and supplier codes (XREF_SAGE_BPC /
    BPS). Each line gets its source by the same rules, from Access's own evidence:
      tag -> a PO against its works order to a UK supplier marked sub-con (Sub-con UK) -> the order's own works order
      (in-house; not for FG_OUTSRC) -> a PO for this product on this sales order -> made product (Sage X3's accounting
      code / category) -> the latest PO for the product on or before the invoice date (else the first after).
    Only lines dated before Sage X3's first invoice are used, so nothing is counted twice. Rows end "access"."""
    if not path:
        return None
    try:
        H = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        notes.append(f"2026 from Access: access_history.json couldn't be read ({e.__class__.__name__}) - not used.")
        return None
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "migration" / "rebuild"))
    from common import product_code                       # the migration's code rule: Access code -> Sage X3 code
    pc = lambda c: product_code(str(c or ""))
    ctry = {str(k).strip().upper(): str(v or "").strip().upper() for k, v in (H.get("suppliers") or {}).items()}
    names = {str(k).strip().upper(): str(v or "") for k, v in (H.get("supplier_names") or {}).items()}
    wos = {}                                              # (sales order, product) -> works order
    for w in H.get("wos") or []:
        so, pu = str(w.get("so") or "").strip(), pc(w.get("part"))
        if so and pu:
            wos.setdefault((so, pu), str(w.get("wo") or "").strip())
    on_wo, on_so, by_part = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(list)
    for x in H.get("pos") or []:
        pu, sup = pc(x.get("part")), str(x.get("sup") or "").strip().upper()
        d, po = str(x.get("date") or "")[:10], str(x.get("po") or "").strip()
        if not sup:
            continue
        if x.get("wo"):
            on_wo[str(x["wo"]).strip()].append((d, sup, po))
        if pu and x.get("so"):
            on_so[(str(x["so"]).strip(), pu)].append((d, sup, po))
        if pu:
            by_part[pu].append((d or "0000-00-00", sup, po))
    for v in list(on_wo.values()) + list(on_so.values()) + list(by_part.values()):
        v.sort()
    # 7 Dec (James: "we should add these in for james"): UK suppliers on Access POs costed to a works order
    # (POR_COST_WO) - suggested on the UK suppliers tab as likely sub-con; James Ryan confirms by ticking
    suggest = collections.defaultdict(set)
    for w, hits in on_wo.items():
        for _, sup, _ in hits:
            if (ctry.get(sup) or "GB") == "GB":
                suggest[sup].add(w)
    rows, later, why_n = [], 0, collections.Counter()
    for L in H.get("lines") or []:
        idate = str(L.get("date") or "")[:10]
        if not idate:
            continue
        if x3_first and idate >= x3_first:
            later += 1
            continue
        gbp = round(num(L.get("net")), 2)
        part, so, cc = str(L.get("part") or "").strip(), str(L.get("so") or "").strip(), str(L.get("cus") or "").strip()
        pu = pc(part)
        p = prod.get(pu)
        t = (tags.get(pu) or {}).get("v", "")
        src, why, sup, c, ev, ev_date = "unclassified", "no_product", "", "", "", ""
        wo = wos.get((so, pu), "") if so and pu else ""
        subpo = next((x for x in on_wo.get(wo, []) if x[1] in subcon), None) if wo else None
        if t in SOURCE_IDS and t != "unclassified":
            src, why = t, "tag"
        elif not pu:
            pass
        elif subpo:                                       # a UK sub-con supplier worked on this job's works order
            sup, c, ev, ev_date = subpo[1], ctry.get(subpo[1], "GB"), f"PO {subpo[2]} on WO {wo}", subpo[0]
            src, why = "ukcon", "po_wo_subcon"
        elif wo and not (p and p["acc"] == "FG_OUTSRC"):
            src, why, ev = "inhouse", "wo", f"WO {wo}"
        else:
            hit = on_so.get((so, pu)) if so else None
            if hit:
                h = [x for x in hit if x[0] <= idate] or hit
                sup, ev, ev_date, why = h[-1][1], f"PO {h[-1][2]}", h[-1][0], "po_so"
            elif p and not p["cat"] and not (p["made"] or p["bought"]):
                why = "no_category"
            elif p and p["made"]:
                src, why = "inhouse", "made_acc" if p["acc"] else "made"
            elif not p and not by_part.get(pu):
                why = "no_category"
            else:
                lst = by_part.get(pu, [])
                before = [x for x in lst if x[0] <= idate]
                h = before[-1] if before else (lst[0] if lst else None)
                if h:
                    sup, ev, ev_date, why = h[1], f"PO {h[2]}", h[0], "po" if before else "po_after"
                else:
                    why = "no_po"
            if why in ("po_so", "po", "po_after"):
                c = ctry.get(sup, "GB") or "GB"
                src = source_of(c, sup, subcon)
            if wo and p and p["acc"] == "FG_OUTSRC" and why != "tag":
                ev = (ev + "; " if ev else "") + f"WO {wo} set aside: FG_OUTSRC"
        why_n[why] += 1
        dest = cust_ctry.get(cc, "")
        dest_row = (("uk" if dest in UK_CODES else "export"), dest, "customer") if dest else ("uk", "", "none")
        rows.append([idate, idate, str(L.get("ref") or ""), cc, pu or part, src, why, gbp, 0, so, "", sup, c,
                     1 if gbp < 0 else 0, *dest_row, ev, ev_date if ev_date != "0000-00-00" else "", "", "", "access"])
    used = [r for r in rows]
    meta = dict(file=str(path), made=H.get("made", ""), year=H.get("year", ""), lines=len(used),
                total=round(sum(r[7] for r in used), 2), first=min((r[0] for r in used), default=""),
                last=max((r[0] for r in used), default=""), after_x3=later,
                unclassified=round(sum(r[7] for r in used if r[5] == "unclassified"), 2))
    yr = H.get("year") or "2026"
    notes.append(f"{yr} from Access: {len(used):,} invoiced lines, {_gbp(meta['total'])}, {meta['first']} to "
                 f"{meta['last']}" + (f"; {later:,} lines on or after Sage X3's first invoice ({x3_first}) left out, so "
                                      "nothing counts twice" if later else "") + ".")
    if meta["unclassified"]:
        notes.append(f"{yr} from Access: {_gbp(meta['unclassified'])} unclassified - mostly products no longer in Sage "
                     "X3 or never bought on a purchase order Access holds; tag them as for Sage X3's lines.")
    return {"rows": rows, "meta": meta, "names": names, "countries": ctry,
            "suggest": {s: len(w) for s, w in suggest.items()}}


def build(root, env="uat", tags=None, ref_file=None):
    files = {n: newest(root, n) for n in SETS}
    data = {n: rows_of(f) for n, f in files.items() if n != "access_history"}
    tags = tags or {}
    subcon = {k[len(SUP_MARK):].strip().upper() for k, v in tags.items()
              if k.startswith(SUP_MARK) and (v or {}).get("v") == "ukcon"}
    tags = {k: v for k, v in tags.items() if not k.startswith(SUP_MARK)}
    notes = []
    built = dt.datetime.now().isoformat(timespec="seconds")
    meta = dict(env=env, built=built, days={n: (f.parent.name if f else None) for n, f in files.items()
                                            if n != "access_history" or f},
                sources=[{"id": s, "label": l, "slot": SLOT[s]} for s, l in SOURCES], reasons=REASONS, notes=notes,
                rules=["A Revenue source tag comes first (Finance's choice, e.g. design work).",
                       "Then the order's own evidence: a purchase order on this order's works order to a UK supplier "
                       "marked sub-con = Sub-con UK; otherwise a works order for the product on this sales order = "
                       "in-house; a purchase order raised for this sales order, or for the product on this order's "
                       "project = that supplier's country. So the same product can count differently on different "
                       "orders.",
                       "Then the product: made = its accounting code FG_MANUF (sales account 600100) = in-house; "
                       "bought (FG_OUTSRC 600500, RAWMAT 600400) = the country of the supplier on its latest purchase "
                       "order before the invoice. Without an accounting code, the category: FGML / PHANT made, FGSL / "
                       "RAWML bought. Else Unclassified, listed, never guessed.",
                       "UK: a supplier marked sub-con (UK suppliers tab) = Sub-con UK; any other UK supplier = UK "
                       "bought-in (James Ryan, 7 Dec).",
                       "A works order doesn't make an FG_OUTSRC (outsourced) product in-house: it follows its purchase "
                       "order, as UK sub-con jobs often have works orders (James Ryan, 7 Dec).",
                       "Hong Kong is counted as China (James Ryan, 7 Dec).",
                       "Raw materials sold on count by their supplier's country.",
                       "Design work = products tagged Design (no reliable marker in Sage X3 yet).",
                       "Revenue = invoice line excluding tax, in GBP; credit notes negative; migrated opening "
                       "items left out.",
                       "2026 from Access (when loaded): Access's invoiced lines, as the Daily Sales report reads them, "
                       "by the same rules from Access's works orders and purchase orders; only dates before Sage X3's "
                       "first invoice, so nothing is counted twice.",
                       "UK or export (where we sold to, separate from where the product came from): the country the "
                       "line's delivery was shipped to; without a delivery, the customer's own country. United "
                       "Kingdom = UK, any other country = export."],
                dests=[{"id": d, "label": l} for d, l in DESTS], dest_how=DEST_HOW,
                acc={k: {"made": v[0] == "made", "sales": v[1], "label": v[2]} for k, v in ACC.items()})
    if not files["sales_invoice_lines"]:
        notes.append("No sales invoice lines read from Sage X3 yet for this environment - press Read fresh from "
                     "Sage X3 (or Build on Daily Sales).")
        return {"schema": SCHEMA, "meta": meta, "customers": {}, "products": {}, "rows": []}

    # products: category and made / bought
    prod = {}
    for r in data["products"]:
        c = str(g(r, "code")).strip()
        if c:
            cat = str(g(r, "productCategory.code") or "").strip().upper()
            made, bought = made_bought(cat, yes(r.get("isManufactured")), yes(r.get("isPurchased")))
            acc, acc_t = acc_of(r)
            cat_made = made
            if acc:                                          # the accounting code decides, as the ledger does
                made, bought = ACC[acc][0] == "made", ACC[acc][0] == "bought"
            prod[c.upper()] = dict(code=c, d=g(r, "localizedDescription1"), cat=cat, made=made, bought=bought,
                                   acc=acc, acc_t=acc_t, differs=bool(acc and cat and cat_made != made))
    read_acc = sum(1 for p in prod.values() if p["acc"])
    if prod and not read_acc and not any(p["acc_t"] for p in prod.values()):
        notes.append("Product accounting codes not read yet, so made / bought comes from the category. They're read "
                     "with the products, every morning at 05:30.")
    odd = sorted({p["acc_t"] for p in prod.values() if p["acc_t"] and not p["acc"]})
    if odd:
        notes.append(f"{sum(1 for p in prod.values() if p['acc_t'] and not p['acc']):,} products' accounting codes "
                     f"couldn't be read as FG_MANUF / FG_OUTSRC / RAWMAT (Sage X3 shows e.g. \"{odd[0][:40]}\"): their "
                     "category is used.")
    # suppliers: country; purchase order lines by product, oldest first
    country = {str(g(r, "_id", "code")).strip().upper(): str(g(r, "country.code") or "").strip().upper()
               for r in data["suppliers"]}
    sup_name = {str(g(r, "_id", "code")).strip().upper(): g(r, "companyName1", "shortCompanyName") for r in data["suppliers"]}
    proj_cust = collections.defaultdict(set)
    for r in data["sales_invoice_lines"]:
        pj = str(g(r, "project.id", "project") or "").strip()
        if pj:
            proj_cust[pj].add(str(g(r, "billToCustomer._id", "billToCustomer.code") or ""))
    general = {pj for pj, cs in proj_cust.items() if len(cs) > 1}
    # 6 Dec: a PO bought for one job's own project belongs to that job. For the product's "latest PO" (other orders)
    # only stock / general purchases count - unless the product has no other PO at all.
    pos = collections.defaultdict(list)
    for r in data["po_lines"]:
        p = str(g(r, "product.code")).strip().upper()
        s = str(g(r, "orderFromSupplier._id", "orderFromSupplier.code", "orderFromSupplier")).strip().upper()
        pj = str(g(r, "project.id", "project") or "").strip()
        if p and s:
            pos[p].append((day(r.get("orderDate")) or "0000-00-00", s, bool(pj) and pj not in general,
                           str(g(r, "purchaseOrder.id", "purchaseOrder") or "").strip()))
    for v in pos.values():
        v.sort()
    # 6 Dec: the order's own evidence. Works orders made for a sales order (any status - finished ones count), and
    # purchase order lines by project (general projects - billed to more than one customer - left out, above).
    wo_for = {(str(g(r, "salesOrder")).strip(), str(g(r, "product.code")).strip().upper()):
              str(g(r, "workOrder.number", "workOrder") or "").strip() for r in data["wo_products"]
              if str(g(r, "salesOrder") or "").strip() and str(g(r, "product.code") or "").strip()}
    # 7 Dec: what a PO line was raised for - a works order (workInProgressOrderNumber) or a sales order (salesOrder.id)
    po_wo, po_so = collections.defaultdict(list), collections.defaultdict(list)
    for r in data["po_lines"]:
        s = str(g(r, "orderFromSupplier._id", "orderFromSupplier.code", "orderFromSupplier")).strip().upper()
        if not s:
            continue
        x = (day(r.get("orderDate")) or "0000-00-00", s, str(g(r, "purchaseOrder.id", "purchaseOrder") or "").strip())
        w = str(r.get("workInProgressOrderNumber") or "").strip()
        if w:
            po_wo[w].append(x)
        o, p_ = str(g(r, "salesOrder.id", "salesOrder") or "").strip(), str(g(r, "product.code")).strip().upper()
        if o and p_:
            po_so[(o, p_)].append(x)
    for v in list(po_wo.values()) + list(po_so.values()):
        v.sort()
    po_proj = collections.defaultdict(list)
    for r in data["po_lines"]:
        pj = str(g(r, "project.id", "project") or "").strip()
        p = str(g(r, "product.code")).strip().upper()
        s = str(g(r, "orderFromSupplier._id", "orderFromSupplier.code", "orderFromSupplier")).strip().upper()
        if pj and p and s and pj not in general:
            po_proj[(pj, p)].append((day(r.get("orderDate")) or "0000-00-00", s,
                                     str(g(r, "purchaseOrder.id", "purchaseOrder") or "").strip()))
    for v in po_proj.values():
        v.sort()
    if not files["wo_products"]:                            # not read at all (an empty read just means none)
        notes.append("Works orders not read yet, so \"made for this sales order\" can't be used - press Read fresh "
                     "from Sage X3.")
    if general:
        notes.append(f"{len(general)} project{'' if len(general) == 1 else 's'} billed to more than one customer "
                     f"({', '.join(sorted(general)[:3])}{' ...' if len(general) > 3 else ''}) treated as general, not "
                     "an order's own project.")
    ref = read_ref(ref_file)
    if not data["suppliers"]:
        notes.append("Suppliers not read yet, so supplier countries are unknown - press Read fresh from Sage X3.")
    cust = {str(g(r, "_id", "code")).strip(): g(r, "companyName1", "shortCompanyName") for r in data["customers"]}

    heads = {str(g(h, "id")): h for h in data["sales_invoices"]}
    credits = credit_ids(data["sales_invoices"])
    ship_to = {str(g(d, "id")).strip(): str(d.get("shipToCustomerCountryName") or "").strip() for d in data["deliveries"]}
    cust_ctry = {str(g(r, "_id", "code")).strip(): str(g(r, "country.code") or "").strip().upper() for r in data["customers"]}

    def sold_to(r, cc):
        """(uk / export, the country, how): the delivery's ship-to country first, then the customer's own."""
        name = ship_to.get(str(g(r, "salesDelivery.id", "salesDelivery") or "").strip(), "")
        if name:
            return ("uk" if re.sub(r"[^A-Z ]", "", name.upper()).strip() in UK_NAMES else "export"), name, "delivery"
        code = cust_ctry.get(cc, "")
        if code:
            return ("uk" if code in UK_CODES else "export"), code, "customer"
        return "uk", "", "none"
    rows, skipped, unconverted, outsrc = [], 0, 0, []
    for r in data["sales_invoice_lines"]:
        inv = str(g(r, "salesInvoice.id", "salesInvoice"))
        h = heads.get(inv, {})
        if str(g(h, "invoiceType.code") or "").upper() in MIGRATION_TYPES:
            skipped += 1
            continue
        amt = num(r.get("lineAmountExcludingTax"))
        tot, tot_gbp = num(h.get("totalAmountExcludingTax")), num(h.get("totalAmountExcludingTaxInCompanyCurrency"))
        cur = str(g(h, "currency.code") or "GBP").upper()
        if tot and tot_gbp:
            gbp = amt * tot_gbp / tot
        elif cur == "GBP":
            gbp = amt
        else:
            gbp, unconverted = amt, unconverted + 1
        sign = -1 if inv in credits else 1
        gbp = sign * abs(gbp) if gbp else 0.0
        part = str(g(r, "product.code")).strip()
        pu = part.upper()
        idate = day(r.get("invoiceDate")) or day(h.get("invoiceDate"))
        adate = day(h.get("accountingDate")) or idate
        src, why, sup, ctry = "unclassified", "no_product", "", ""
        ev, ev_date = "", ""                                # the document that decided it: a PO or works order
        p = prod.get(pu)
        t = (tags.get(pu) or {}).get("v", "")
        so = str(g(r, "salesOrder.id", "salesOrder") or "").strip()
        pj = str(g(r, "project.id", "project") or "").strip()
        pp = po_proj.get((pj, pu), []) if pj and pu else []
        aside = wo_for.get((so, pu), "") if so and pu and p and p["acc"] == "FG_OUTSRC" and (so, pu) in wo_for else None
        wo_no = wo_for.get((so, pu), "") if so and pu else ""
        subpo = next((x for x in po_wo.get(wo_no, []) if x[1] in subcon), None) if wo_no else None
        sopo = po_so.get((so, pu), []) if so and pu else []
        if t in SOURCE_IDS and t != "unclassified":
            src, why = t, "tag"
        elif not pu:
            pass
        elif subpo:                                         # 7 Dec: a UK sub-con supplier worked on this job's works order
            sup, ev, ev_date = subpo[1], f"PO {subpo[2]} on WO {wo_no}".strip(), subpo[0]
            ctry, src, why = country.get(sup, ""), "ukcon", "po_wo_subcon"
        elif so and (so, pu) in wo_for and not (p and p["acc"] == "FG_OUTSRC"):     # made for this very order
            src, why = "inhouse", "wo"
            ev = f"WO {wo_for[(so, pu)]}".strip()
        elif sopo:                                          # 7 Dec: a PO raised for this very sales order
            before = [x for x in sopo if x[0] <= (idate or "9999")]
            hits = before[-1] if before else sopo[0]
            sup, ev, ev_date = hits[1], f"PO {hits[2]}".strip(), hits[0]
            if sup in country:
                ctry, why = country[sup], "po_so"
                src = source_of(ctry, sup, subcon)
            else:
                why = "no_supplier"
        elif pp:                                            # bought for this order's project
            before = [x for x in pp if x[0] <= (idate or "9999")]
            hitp = before[-1] if before else pp[0]
            sup, ev, ev_date = hitp[1], f"PO {hitp[2]}".strip(), hitp[0]
            if sup in country:
                ctry, why = country[sup], "po_project"
                src = source_of(ctry, sup, subcon)
            else:
                why = "no_supplier"
        elif not p or not p["cat"] and not (p["made"] or p["bought"]):
            why = "no_category"
        elif p["made"]:
            src, why = "inhouse", "made_acc" if p["acc"] else "made"
        else:
            lst = pos.get(pu, [])
            lst = [x for x in lst if not x[2]] or lst              # other jobs' own purchases only if nothing else
            before = [x for x in lst if x[0] <= (idate or "9999")]
            hit = (before[-1], "po") if before else ((lst[0], "po_after") if lst else (None, ""))
            if hit[0]:
                sup, why = hit[0][1], hit[1]
                ev, ev_date = f"PO {hit[0][3]}".strip(), hit[0][0]
                if sup in country:
                    ctry = country[sup]
                else:
                    why = "no_supplier"                     # supplier not in the supplier list: never guessed
            elif pu in ref:
                ctry, why = ref[pu], "ref"
            else:
                why = "no_po"
            if why in ("po", "po_after", "ref"):
                src = source_of(ctry, sup, subcon)           # a blank country on a supplier record is taken as GB
        if aside is not None and why not in ("tag", "po_wo_subcon"):   # James Ryan, 7 Dec: an outsourced product's WO
            outsrc.append((pu, gbp))
            ev = ((ev + "; ") if ev not in ("", "PO", "WO") else "") + f"WO {aside} set aside: FG_OUTSRC".replace("WO  ", "WO ")
        cc = str(g(r, "billToCustomer._id", "billToCustomer.code") or g(h, "billToCustomer._id", "soldToCustomer._id"))
        rows.append([idate, adate, inv, cc, part, src, why, round(gbp, 2), num(r.get("quantityInSalesUnitInvoiced")),
                     str(g(r, "salesOrder.id", "salesOrder") or ""), str(g(r, "project.id", "project") or ""), sup, ctry,
                     1 if inv in credits else 0, *sold_to(r, cc), ev if ev not in ("PO", "WO") else "",
                     ev_date if ev_date != "0000-00-00" else "", str(g(r, "lineNumber") or ""),
                     str(g(r, "salesOrderLineNumber") or "")])
    if outsrc:
        notes.append(f"{len(outsrc):,} line{'' if len(outsrc) == 1 else 's'} ({_gbp(sum(x[1] for x in outsrc))}) on "
                     f"{len({x[0] for x in outsrc})} outsourced (FG_OUTSRC) product{'' if len({x[0] for x in outsrc}) == 1 else 's'} "
                     "had a works order for the order: they follow the purchase order, not in-house (James Ryan, 7 Dec).")
    x3_first = min((x[0] for x in rows if x[0]), default="")
    # 7 Dec (James: "use Access for all of 2026 on the test systems"): SDI Mig and We are SDI hold test invoices, so
    # there Access is used for every date it has, and Sage X3's test lines on or before Access's last date are left
    # out. On live Sage X3 (from go-live) Access stops at Sage X3's first invoice, as before.
    test = env in TEST_ENVS
    hist = access_history(files.get("access_history"), "" if test else x3_first, prod, tags, subcon, sup_name,
                          cust_ctry, notes)
    if hist is not None:
        meta["history"] = hist["meta"]
        if test and hist["meta"]["last"]:
            cut = hist["meta"]["last"]
            gone = [x for x in rows if x[0] and x[0] <= cut]
            rows = [x for x in rows if not (x[0] and x[0] <= cut)]
            if gone:
                notes.append(f"Test system: Access is used for every date it holds (to {cut}); {len(gone):,} Sage X3 "
                             f"test line{'' if len(gone) == 1 else 's'} ({_gbp(sum(x[7] for x in gone))}) on or before "
                             "then are left out, so nothing counts twice. On live Sage X3, Access stops at Sage X3's "
                             "first invoice.")
        rows.extend(hist["rows"])
        meta["subcon_suggested"] = {s: {"wos": n, "name": hist["names"].get(s, "") or sup_name.get(s, "")}
                                    for s, n in hist.get("suggest", {}).items()}
    if skipped:
        notes.append(f"{skipped:,} line{'' if skipped == 1 else 's'} on migrated opening items (MINV / MCRN ...) left out: "
                     "they are balances, not sales.")
    if unconverted:
        notes.append(f"{unconverted} foreign-currency lines had no GBP total on their invoice: shown at the currency "
                     "amount.")
    if not files["deliveries"]:
        notes.append("UK / export: deliveries not read yet, so each line uses its customer's own country - press Read "
                     "fresh from Sage X3 for the ship-to country.")
    nodest = sum(1 for x in rows if x[16] == "none")
    if nodest:
        notes.append(f"UK / export: {nodest:,} line{'' if nodest == 1 else 's'} had no country on the delivery or the "
                     "customer, counted as UK.")
    used = {x[4].upper() for x in rows if x[4]}
    products = {}
    for pu in used:
        p = prod.get(pu, {})
        d = p.get("d", "") or next((g(r, "productDescriptionInUserLanguage") for r in data["sales_invoice_lines"]
                                     if str(g(r, "product.code")).strip().upper() == pu), "")
        products[pu] = {"d": d, "c": p.get("cat", ""), "hint": bool(DESIGN_HINT.search(f"{pu} {d}")),
                        "tag": tags.get(pu), "acc": p.get("acc", ""), "acc_t": p.get("acc_t", ""),
                        "differs": p.get("differs", False)}
    differs = sorted(pu for pu in used if products[pu]["differs"])
    if differs:
        notes.append(f"{len(differs)} product{'' if len(differs) == 1 else 's'} sold in this data have an accounting "
                     f"code that disagrees with the category ({', '.join(differs[:3])}{' ...' if len(differs) > 3 else ''}): "
                     "the accounting code is used, as the ledger does. See the Ledger check tab.")
    uk = collections.defaultdict(lambda: [0.0, 0])           # UK suppliers by revenue, for marking the sub-con ones
    for x in rows:
        if x[11] and COUNTRY.get(x[12], "overseas") == "uk":
            uk[x[11]][0] += x[7]
            uk[x[11]][1] += 1
    meta["uk_suppliers"] = sorted(([s, sup_name.get(s, "") or (hist or {}).get("names", {}).get(s, ""), round(v[0], 2), v[1],
                                    s in subcon] for s, v in uk.items()), key=lambda z: -z[2])
    meta["subcon_marked"] = sorted(subcon)
    if uk and not subcon:
        notes.append(f"No UK supplier is marked sub-con yet, so all {len(uk)} UK suppliers' revenue counts as UK bought-in. "
                     "Mark the sub-con ones on the UK suppliers tab (James Ryan, 7 Dec: \"bought in to be split from UK "
                     "sub-con\").")
    meta.update(lines=len(rows), credits=sum(x[13] for x in rows),
                first=min((x[0] for x in rows if x[0]), default=""), last=max((x[0] for x in rows if x[0]), default=""),
                suppliers={s: [sup_name.get(s, "") or (hist or {}).get("names", {}).get(s, ""),
                               country.get(s, "") or (hist or {}).get("countries", {}).get(s, "")]
                           for s in {x[11] for x in rows if x[11]}})
    return {"schema": SCHEMA, "meta": meta, "customers": {c: cust.get(c, "") for c in {x[3] for x in rows}},
            "products": products,
            "cols": ["invoice_date", "accounting_date", "invoice", "customer", "product", "source", "why", "gbp", "qty",
                     "sales_order", "project", "supplier", "country", "credit", "sold_to", "sold_to_country",
                     "sold_to_how", "evidence", "evidence_date", "invoice_line", "sales_order_line", "origin"],
            "rows": rows}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--env", default="uat")
    ap.add_argument("--exports", default="")
    ap.add_argument("--json", default="")
    ap.add_argument("--tags", default="", help="a tags JSON file {product: {v: source}}")
    ap.add_argument("--ref", default=os.environ.get("REVENUE_PRODUCT_COUNTRY", ""))
    a = ap.parse_args(argv)
    tags = json.loads(Path(a.tags).read_text(encoding="utf-8")) if a.tags else {}
    board = build(Path(a.exports) if a.exports else exports_root(a.env), a.env, tags, a.ref)
    tot = collections.Counter()
    for x in board["rows"]:
        tot[x[5]] += x[7]
    print(json.dumps(board["meta"]["days"]), board["meta"]["lines"], "lines")
    for s, l in SOURCES:
        print(f"  {l:<22} {tot[s]:>14,.2f}")
    if a.json:
        Path(a.json).write_text(json.dumps(board, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
