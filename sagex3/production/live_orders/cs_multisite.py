"""Multi-site order loader - Customer Services Sage X3 (14 Dec 2026, SCRUM-404; Selina's CSQ-41: "the same product going
to 70 different stores without manually typing in one line per store"; James: "build the multi-site order loader now"
- built by us, not waiting on Acuity).

The customer's store list goes in (Excel or CSV); out comes ONE Sage X3 sales order with a line per store and product,
each line delivered to that store's address. Every field name is Sage X3's own: the create mutation
x3Sales.salesOrder.create and its SalesOrder_Input / SalesOrderLine_Input fields come from `x3_load.py create-fields
salesorder` (James ran it on SDI Mig, 10 Dec). Each line carries its own shipToCustomerAddress, which Sage X3 keys
CUSTOMER|ADDRESS (as its pick tickets show it, e.g. CUS100|SH1).

    check   the list is read and checked against Sage X3's own data (customer, each store's delivery address, each
            product, the PO not used already) - nothing is sent. The checked order is kept under its id.
    create  THE WRITE: the checked order, once, through x3_load.send_create (create only; test environments only - the
            same guard as Estimate -> Sage X3 and the purchase invoice screen), and only where MS_CREATE_ENVS allows
            (default SDI Mig). The person is named and types the customer PO to confirm. Logged.
    read    pulls the customer's addresses, customers, products and order lines from Sage X3 again (x3_api.py pull,
            read-only), in the background.

The list's layout (the template the screen gives out): the order details at the top (Customer, Customer PO, Required
date - label in column A, value in B), then a table headed Store. Long: Store | Store name | Product | Quantity | Price |
Required date (a row per store and product). Wide: Store | Store name | <product code> | <product code> ... (a column per
product, the quantity under it). Price and required date are optional: without a price Sage X3 prices the line itself.
"""
import base64
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from prototype_orders import exports_root, g, newest, rows_of  # noqa: E402

GETS = ("template", "plan", "history", "status", "guide")
POSTS = ("check", "create", "read")
MS_HOME = Path(os.environ.get("MS_HOME", r"C:\ProgramData\SDI\cs\multisite"))
CREATE_ENVS = {e.strip() for e in os.environ.get("MS_CREATE_ENVS", "mig").split(",") if e.strip()}
SITE = os.environ.get("MS_SITE", "S01A")              # every SDI sales order: sales and shipping site S01A, type SON
ORDER_TYPE = os.environ.get("MS_ORDER_TYPE", "SON")    # (the migration's YA004SOHPJ data, which Sage X3 accepted)
MAX_LINES = int(os.environ.get("MS_MAX_LINES", "500"))
from x3_envs import NAMES as ENV_NAMES, can_write as live_open  # noqa: E402  (23 Dec: live too, once it's set up)
READ_SETS = ("customers", "customer_addresses", "products", "so_lines")
GUIDE = HERE.parent.parent / "user_guides" / "Customer_Services_how_to.html"
_lock = threading.Lock()


class MsError(ValueError):
    """A reason the list or the order can't go ahead - shown to the person as it is."""


def _env(env):
    return env if env in ENV_NAMES else "uat"


def can_create(env):
    """(yes / no, why not). Live: only while writing to it is open (x3_load.may_write: from go-live day)."""
    if env == "live":
        return live_open() if env in ENV_NAMES else (False, "Live Sage X3 isn't set up yet.")
    return env in CREATE_ENVS, ""


def _norm(s):
    return " ".join(str(s if s is not None else "").split())


def _key(s):
    return re.sub(r"\s", "", str(s or "")).upper()


def _store_key(s):
    """A store number or address code as Sage X3 holds it: no spaces, capitals; a number keeps no leading zeros."""
    k = _key(s)
    if k.endswith(".0") and k[:-2].isdigit():           # Excel's 123.0
        k = k[:-2]
    return k.lstrip("0") or "0" if k.isdigit() else k


def _num(v):
    if v is None or str(v).strip() == "":
        return None
    try:
        return float(str(v).replace(",", "").replace("£", "").strip())
    except ValueError:
        return "bad"


def _date(v):
    """A date from the list: an Excel date, 2026-12-31, 31/12/2026 or 31/12/26. None when blank; 'bad' when not a date."""
    if v is None or str(v).strip() == "":
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v).strip()
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%d.%m.%Y", "%Y%m%d"):
        try:
            return dt.datetime.strptime(s[:10] if f == "%Y-%m-%d" else s, f).date()
        except ValueError:
            pass
    return "bad"


# ------------------------------------------------------------------ the list
def _cells(name, data):
    """The list as rows of cells, from Excel (.xlsx) or CSV."""
    if name.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception as e:                           # noqa: BLE001
            raise MsError(f"That isn't an Excel file Sage can read ({str(e)[:80]}).")
        has = lambda w: any(_norm(c).lower() == "store" for r in w.iter_rows(max_row=60, values_only=True)   # noqa: E731
                            for c in (r or ()))
        act = wb.active                                  # the sheet open when the list was saved, else the first with
        ws = act if act is not None and has(act) else next((w for w in wb.worksheets if has(w)), wb.worksheets[0])
        return [list(r) for r in ws.iter_rows(values_only=True)]
    if name.lower().endswith((".csv", ".txt")):
        text = data.decode("utf-8-sig", errors="replace")
        return [list(r) for r in csv.reader(io.StringIO(text))]
    raise MsError("Send the store list as Excel (.xlsx) or CSV.")


HEAD_LABELS = {"customer": "customer", "customer code": "customer", "customer po": "po", "po": "po",
               "customer order reference": "po", "order reference": "po", "required date": "required",
               "delivery date": "required", "required delivery date": "required", "order date": "order_date"}
LONG_COLS = {"store": "store", "store number": "store", "store no": "store", "address": "store", "address code": "store",
             "store name": "store_name", "name": "store_name", "product": "product", "part": "product",
             "product code": "product", "quantity": "qty", "qty": "qty", "price": "price", "unit price": "price",
             "gross price": "price", "required date": "required", "delivery date": "required"}


def parse(name, data):
    """The order details and the lines, as the person laid them out - nothing checked yet."""
    rows = [[c for c in r] for r in _cells(name, data)]
    head, hi = {}, None
    for i, r in enumerate(rows):
        first = _norm(r[0] if r else "").lower().rstrip(":")
        if first in ("store", "store number", "store no", "address code"):
            hi = i
            break
        if first in HEAD_LABELS and len(r) > 1:
            head[HEAD_LABELS[first]] = r[1]
    if hi is None:
        raise MsError("No table headed 'Store' in the list - use the template (⬇ Template).")
    cols = [_norm(c) for c in rows[hi]]
    kinds = [LONG_COLS.get(c.lower(), "") for c in cols]
    lines = []
    if "product" in kinds:                               # long: a row per store and product
        ix = {k: kinds.index(k) for k in set(kinds) if k}
        if "qty" not in ix:
            raise MsError("The table has a Product column but no Quantity column.")
        for n, r in enumerate(rows[hi + 1:], hi + 2):
            cell = lambda k: (r[ix[k]] if k in ix and ix[k] < len(r) else None)   # noqa: E731
            if all(_norm(c) == "" for c in r):
                continue
            lines.append(dict(row=n, store=_norm(cell("store")), store_name=_norm(cell("store_name")),
                              product=_norm(cell("product")), qty=cell("qty"), price=cell("price"),
                              required=cell("required")))
    else:                                                # wide: a column per product, the quantity under it
        prod_cols = [(j, c) for j, (c, k) in enumerate(zip(cols, kinds)) if c and not k]
        if not prod_cols:
            raise MsError("The table needs a Product column, or a column per product code with the quantities under it.")
        si = kinds.index("store")
        ni = kinds.index("store_name") if "store_name" in kinds else None
        ri = kinds.index("required") if "required" in kinds else None
        for n, r in enumerate(rows[hi + 1:], hi + 2):
            if all(_norm(c) == "" for c in r):
                continue
            for j, code in prod_cols:
                q = r[j] if j < len(r) else None
                if _norm(q) in ("", "0", "0.0"):
                    continue
                lines.append(dict(row=n, store=_norm(r[si] if si < len(r) else ""),
                                  store_name=_norm(r[ni]) if ni is not None and ni < len(r) else "",
                                  product=code, qty=q, price=None, required=r[ri] if ri is not None and ri < len(r) else None))
    if not lines:
        raise MsError("The table has no lines.")
    return {k: _norm(v) if k != "required" else v for k, v in head.items()}, lines


# ------------------------------------------------------------------ Sage X3's data
def _rows(env, name):
    f = newest(exports_root(env), name)
    return (rows_of(f) if f else []), (f.parent.name if f else "")


def x3_data(env):
    """What the check needs from Sage X3, as last read (x3_api.py pulls): customers, their addresses, products and the
    order lines (for a PO already used)."""
    cust, cday = _rows(env, "customers")
    addr, aday = _rows(env, "customer_addresses")
    prod, pday = _rows(env, "products")
    sol, sday = _rows(env, "so_lines")
    customers = {str(g(r, "_id", "code")).strip(): r for r in cust}
    addresses = {}
    for r in addr:
        c = str(g(r, "customer._id", "customer")).strip()
        addresses.setdefault(c, []).append(dict(code=str(r.get("code") or "").strip(), name=_norm(r.get("description")),
                                                postcode=_norm(r.get("zipCode")), city=_norm(r.get("city")),
                                                default=bool(r.get("isDefault"))))
    products = {}
    for r in prod:
        products[str(r.get("code") or "").strip().upper()] = r
    used = {}
    for r in sol:
        ref, c = _key(g(r, "salesOrder.customerOrderReference")), str(g(r, "soldToCustomer._id")).strip()
        if ref:
            used.setdefault((c, ref), set()).add(str(g(r, "salesOrder.id")).strip())
    return dict(customers=customers, addresses=addresses, products=products, used=used,
                read=dict(customers=cday, customer_addresses=aday, products=pday, so_lines=sday))


def _match_store(store, name, addrs):
    """The customer's Sage X3 delivery address for this store: by its code (a store number with or without leading
    zeros), else by the address's name. One match only - two is a question for the person, not a guess."""
    k = _store_key(store)
    hit = [a for a in addrs if k and _store_key(a["code"]) == k]
    if not hit and name:
        hit = [a for a in addrs if a["name"] and a["name"].upper() == name.upper()]
    if not hit and store and not k.isdigit():
        hit = [a for a in addrs if a["name"] and a["name"].upper() == _norm(store).upper()]
    return hit


def check(env, name, data, over=None):
    """Read the list and check every line against Sage X3. Returns the plan (kept under its id for create)."""
    over = over or {}
    head, lines = parse(name, data)
    for k in ("customer", "po", "required"):
        if _norm(over.get(k)):
            head[k] = over[k]
    X = x3_data(env)
    cust = _norm(head.get("customer")).upper()
    po = _norm(head.get("po"))
    today = dt.date.today()
    req = _date(head.get("required"))
    stops = []
    if not X["customers"]:
        stops.append("Sage X3's customers haven't been read yet for this environment - press ⟳ Read Sage X3 now.")
    if not cust:
        stops.append("Say which customer (its Sage X3 code) - in the list or on the screen.")
    elif X["customers"] and cust not in X["customers"]:
        stops.append(f"Customer {cust} isn't in {ENV_NAMES[env]}.")
    if not po:
        stops.append("Give the customer's PO (Customer PO) - it goes on the order as the customer order reference.")
    elif (cust, _key(po)) in X["used"]:
        stops.append(f"PO {po} is already on {', '.join(sorted(X['used'][(cust, _key(po))]))} for {cust} - "
                     "this would be a second order for it.")
    if req == "bad":
        stops.append(f"The required date ({head.get('required')}) isn't a date.")
        req = None
    elif req and req < today:
        stops.append(f"The required date {req:%d/%m/%Y} has passed.")
    addrs = X["addresses"].get(cust, [])
    if cust and X["customers"] and not addrs:
        stops.append(f"No delivery addresses read for {cust} - press ⟳ Read Sage X3 now (Sage X3's customer addresses).")
    out, seen = [], {}
    for ln in lines:
        why = []
        hit = _match_store(ln["store"], ln["store_name"], addrs) if addrs else []
        if not ln["store"] and not ln["store_name"]:
            why.append("no store")
        elif addrs and not hit:
            why.append(f"store {ln['store'] or ln['store_name']} isn't one of {cust}'s delivery addresses in Sage X3")
        elif len(hit) > 1:
            why.append(f"store {ln['store'] or ln['store_name']} matches {len(hit)} addresses ({', '.join(a['code'] for a in hit[:4])})"
                       " - use the address code")
        p = ln["product"].strip().upper()
        pr = X["products"].get(p)
        if not p:
            why.append("no product")
        elif X["products"] and not pr:
            why.append(f"product {ln['product']} isn't in {ENV_NAMES[env]}")
        elif pr and str(pr.get("productStatus") or "").lower() not in ("", "active", "1"):
            why.append(f"product {p} is {pr.get('productStatus')} in Sage X3")
        q = _num(ln["qty"])
        if q in (None, "bad") or q <= 0:
            why.append(f"quantity {ln['qty']!s} isn't more than 0")
        price = _num(ln["price"])
        if price == "bad" or (price is not None and price < 0):
            why.append(f"price {ln['price']} isn't a price")
        lreq = _date(ln["required"])
        if lreq == "bad":
            why.append(f"required date {ln['required']} isn't a date")
        elif lreq and lreq < today:
            why.append(f"required date {lreq:%d/%m/%Y} has passed")
        a = hit[0] if len(hit) == 1 else None
        k = (a["code"] if a else _store_key(ln["store"]), p)
        if k in seen:
            why.append(f"same store and product as row {seen[k]}")
        seen.setdefault(k, ln["row"])
        out.append(dict(row=ln["row"], store=ln["store"] or ln["store_name"], address=a["code"] if a else "",
                        address_name=", ".join(x for x in (a["name"], a["postcode"], a["city"]) if x) if a else "",
                        product=p, description=_norm(g(pr, "localizedDescription1")) if pr else "",
                        qty=q if isinstance(q, float) else None, price=price if isinstance(price, float) else None,
                        required=(lreq if isinstance(lreq, dt.date) else req or None) and
                        (lreq if isinstance(lreq, dt.date) else req).isoformat(),
                        ok=not why, why="; ".join(why)))
    if len(out) > MAX_LINES:
        stops.append(f"{len(out)} lines - more than {MAX_LINES} on one order. Split the list.")
    if not req and any(not x["required"] for x in out):
        stops.append("Give a required date - for the order, or on every line.")
    bad = [x for x in out if not x["ok"]]
    plan = dict(env=env, file=name, customer=cust,
                customer_name=_norm(g(X["customers"].get(cust), "companyName1")) if cust in X["customers"] else "",
                po=po, required=req.isoformat() if isinstance(req, dt.date) else "", order_date=today.isoformat(),
                lines=out, stops=stops, bad=len(bad), stores=len({x["address"] or x["store"] for x in out}),
                products=len({x["product"] for x in out}), qty=sum(x["qty"] or 0 for x in out),
                value=round(sum((x["qty"] or 0) * x["price"] for x in out if x["price"] is not None), 2),
                priced=sum(1 for x in out if x["price"] is not None), read=X["read"],
                ready=not stops and not bad and can_create(env)[0], can_create=can_create(env)[0], why=can_create(env)[1],
                create_envs=[ENV_NAMES[e] for e in sorted(CREATE_ENVS) if e in ENV_NAMES],
                checked=dt.datetime.now().isoformat(timespec="seconds"))
    plan["id"] = hashlib.sha1(json.dumps([env, cust, po, out], sort_keys=True, default=str).encode()).hexdigest()[:16]
    (MS_HOME / "plans").mkdir(parents=True, exist_ok=True)
    (MS_HOME / "plans" / f"{plan['id']}.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
    return plan


def payload(plan):
    """The create data, in Sage X3's own field names (x3_load.py create-fields salesorder, 10 Dec): the header, and a
    line per store and product delivered to that store's address. Sage X3 fills the rest (prices where none is given,
    tax, the order number)."""
    head = {"salesSite": SITE, "shippingSite": SITE, "salesOrderType": ORDER_TYPE, "soldToCustomer": plan["customer"],
            "customerOrderReference": plan["po"], "orderDate": plan["order_date"]}
    if plan.get("required"):
        head["requestedDeliveryDate"] = plan["required"]
    lines = []
    for x in plan["lines"]:
        ln = {"product": x["product"], "quantityInSalesUnitOrdered": x["qty"],
              "shipToCustomerAddress": f"{plan['customer']}|{x['address']}"}
        if x.get("required"):
            ln["requestedDeliveryDate"] = x["required"]
        if x.get("price") is not None:
            ln["grossPrice"] = x["price"]
        lines.append(ln)
    head["salesOrderLines"] = lines
    return head


# ------------------------------------------------------------------ the write
def _created():
    try:
        return json.loads((MS_HOME / "created.json").read_text(encoding="utf-8"))
    except Exception:                                    # noqa: BLE001 - none yet
        return {}


def _send(env, data):
    """THE WRITE: one create mutation through Estimate -> Sage X3's write route (x3_load.send_create: create only, test
    environments only, no retry)."""
    sys.path.insert(0, str(HERE.parent.parent / "integration" / "x3_api"))
    import x3_api as A
    import x3_load as L
    c = L.guard(A.for_env(L.load_conf(), env))
    ok, out = L.send_create(c, ["x3Sales", "salesOrder"], "data", "SalesOrder_Input", ["id"], data)
    if not ok:
        return False, out
    try:
        return True, out["x3Sales"]["salesOrder"]["create"]["id"]
    except (KeyError, TypeError):
        return True, json.dumps(out)[:200]


def create(env, body):
    pid = re.sub(r"[^0-9a-f]", "", str(body.get("id") or ""))[:16]
    by = _norm(body.get("by"))[:60]
    ok, why = can_create(env)
    if not ok:
        raise MsError(why or f"Creating orders isn't switched on for {ENV_NAMES[env]} yet - check the list there, create in "
                      f"{', '.join(ENV_NAMES[e] for e in sorted(CREATE_ENVS) if e in ENV_NAMES)}.")
    if not by:
        raise MsError("Say who you are - your name is asked once on each PC.")
    try:
        plan = json.loads((MS_HOME / "plans" / f"{pid}.json").read_text(encoding="utf-8"))
    except Exception:                                    # noqa: BLE001
        raise MsError("Check the list first.")
    if plan["env"] != env:
        raise MsError("That list was checked for the other environment - check it again here.")
    if plan["stops"] or plan["bad"]:
        raise MsError("The list still has lines to put right - fix them and check it again.")
    if _key(body.get("confirm")) != _key(plan["po"]):
        raise MsError(f"Type the customer PO ({plan['po']}) to confirm.")
    with _lock:
        done = _created().get(f"{env}:{pid}")
        if done:
            raise MsError(f"Already created: {done['order']} by {done['by']} at {done['at'][11:16]}.")
        X = x3_data(env)                                  # once more, just before the write: the PO still unused
        if (plan["customer"], _key(plan["po"])) in X["used"]:
            raise MsError(f"PO {plan['po']} is on {', '.join(sorted(X['used'][(plan['customer'], _key(plan['po']))]))} "
                          "now - it won't be created twice.")
        data = payload(plan)
        at = dt.datetime.now().isoformat(timespec="seconds")
        try:
            ok, out = _send(env, data)
        except SystemExit as e:                           # the write guard or settings refused - nothing was sent
            ok, out = False, str(e)
        entry = dict(at=at, by=by, env=env, id=pid, customer=plan["customer"], po=plan["po"], lines=len(plan["lines"]),
                     stores=plan["stores"], ok=ok, order=out if ok else "", error="" if ok else str(out)[:800], payload=data)
        MS_HOME.mkdir(parents=True, exist_ok=True)
        with open(MS_HOME / "created_log.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
        if not ok:
            raise MsError(f"Sage X3 didn't create it: {str(out)[:500]}")
        allc = _created()
        allc[f"{env}:{pid}"] = dict(order=out, by=by, at=at, customer=plan["customer"], po=plan["po"],
                                     lines=len(plan["lines"]), stores=plan["stores"], file=plan["file"])
        tmp = MS_HOME / "created.json.tmp"
        tmp.write_text(json.dumps(allc, indent=1), encoding="utf-8")
        tmp.replace(MS_HOME / "created.json")
    return dict(ok=True, order=out, lines=len(plan["lines"]), stores=plan["stores"])


# ------------------------------------------------------------------ the background read
def _state_file(env):
    return MS_HOME / f"read_{env}.json"


def read(env):
    """Pull the customers, their addresses, the products and the order lines from Sage X3 again (read-only)."""
    sf = _state_file(env)
    try:
        cur = json.loads(sf.read_text(encoding="utf-8"))
        if cur.get("running") and (dt.datetime.now() - dt.datetime.fromisoformat(cur["started"])).seconds < 1800:
            return cur
    except Exception:                                    # noqa: BLE001
        pass
    MS_HOME.mkdir(parents=True, exist_ok=True)
    st = dict(running=True, started=dt.datetime.now().isoformat(timespec="seconds"))
    sf.write_text(json.dumps(st), encoding="utf-8")
    api = Path(os.environ.get("MS_X3_API", str(HERE.parent.parent / "integration" / "x3_api" / "x3_api.py")))

    def go():
        res = dict(st, running=False)
        try:
            r = subprocess.run([sys.executable, str(api), "pull", *READ_SETS, "--env", env], capture_output=True,
                               text=True, timeout=1800, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            got = [ln.strip() for ln in (r.stdout or "").splitlines() if re.match(r"(%s):" % "|".join(READ_SETS), ln)]
            res.update(ok=r.returncode == 0 and bool(got), lines=got[-4:] or [(r.stderr or r.stdout or "").strip()[-300:]])
        except Exception as e:                           # noqa: BLE001
            res.update(ok=False, lines=[str(e)[:300]])
        res["finished"] = dt.datetime.now().isoformat(timespec="seconds")
        sf.write_text(json.dumps(res), encoding="utf-8")

    threading.Thread(target=go, name=f"ms-read-{env}", daemon=True).start()
    return st


# ------------------------------------------------------------------ the portal's routes call these
def get_status(env="uat", **_):
    env = _env(env)
    try:
        st = json.loads(_state_file(env).read_text(encoding="utf-8"))
    except Exception:                                    # noqa: BLE001
        st = {}
    X = x3_data(env)
    return dict(read=st, data=X["read"], can_create=can_create(env)[0],
                create_envs=[ENV_NAMES[e] for e in sorted(CREATE_ENVS) if e in ENV_NAMES])


def get_history(env="uat", **_):
    env = _env(env)
    rows = [dict(v, key=k) for k, v in _created().items() if k.startswith(env + ":")]
    return dict(rows=sorted(rows, key=lambda r: r["at"], reverse=True))


def get_plan(env="uat", id="", **_):                     # noqa: A002 - the route's query name
    try:
        return json.loads((MS_HOME / "plans" / f"{re.sub(r'[^0-9a-f]', '', id)[:16]}.json").read_text(encoding="utf-8"))
    except Exception:                                    # noqa: BLE001
        raise MsError("No such checked list.")


def get_template(**_):
    """The store list template (Excel)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Store list"
    bold = Font(bold=True)
    for r in (["Customer", "TES101"], ["Customer PO", "PO123456"], ["Required date", "31/01/2027"], [],
              ["Store", "Store name", "Product", "Quantity", "Price", "Required date"],
              ["2001", "Example store A", "MS-0339167CO", 2, None, None],
              ["2002", "Example store B", "MS-0339167CO", 1, None, None]):
        ws.append(r)
    for c in ("A1", "A2", "A3"):
        ws[c].font = bold
    for c in ws[5]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F2937")
    for col, w in zip("ABCDEF", (14, 28, 18, 10, 10, 14)):
        ws.column_dimensions[col].width = w
    wide = wb.create_sheet("Or a column per product")
    for r in (["Customer", "TES101"], ["Customer PO", "PO123456"], ["Required date", "31/01/2027"], [],
              ["Store", "Store name", "MS-0339167CO", "MS-0342363CO"], ["2001", "Example store A", 2, 1],
              ["2002", "Example store B", 1, 0]):
        wide.append(r)
    help_ = wb.create_sheet("How to fill it in")
    for r in (["Customer", "The customer's Sage X3 code."],
              ["Customer PO", "Their order reference - it goes on the order, and a PO already on an order is refused."],
              ["Required date", "For the whole order; a line's own Required date wins."],
              ["Store", "The store's delivery address code in Sage X3 (the store number, with or without leading zeros)."],
              ["Store name", "Used when the store isn't found by its code."],
              ["Product / Quantity", "A row per store and product - or use the second sheet: a column per product code."],
              ["Price", "Optional. Leave it blank and Sage X3 prices the line from its price list."],
              ["Which sheet is read", "The sheet that's open when you save the file (else the first one with a table "
                                      "headed Store). Delete the example lines."]):
        help_.append(r)
    help_.column_dimensions["A"].width = 24
    help_.column_dimensions["B"].width = 100
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def get_guide(**_):
    if not GUIDE.exists():
        raise MsError("The user guide isn't on the server yet - pull and robocopy.")
    return GUIDE.read_text(encoding="utf-8")


def post_check(env="uat", body=b"", **_):
    env = _env(env)
    try:
        d = json.loads(body or b"{}")
        data = base64.b64decode(d.get("file") or "")
    except Exception:                                    # noqa: BLE001
        raise MsError("Send the store list file.")
    if not data:
        raise MsError("Send the store list file.")
    if len(data) > 5_000_000:
        raise MsError("The file is over 5 MB - send the store list only.")
    return check(env, str(d.get("name") or "list.xlsx"), data,
                 {k: d.get(k) for k in ("customer", "po", "required")})


def post_create(env="uat", body=b"", **_):
    env = _env(env)
    try:
        d = json.loads(body or b"{}")
    except ValueError:
        raise MsError("Say which list.")
    return create(env, d)


def post_read(env="uat", **_):
    return read(_env(env))
