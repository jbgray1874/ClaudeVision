"""Access SupplyChain -> Sage X3 document numbers: the legacy-number register (29 Nov 2026).

Why: X3 gives every migrated open sales order, purchase order and works order a NEW number - SOHNUM, POHNUM and
MFGNUM are blank in the load files, so X3 numbers them. The Access numbers people know (on the Daily Sales &
Invoice Report, on emails, on the shop floor) would be lost. Open customer and supplier items keep the number we
load: Document (NUM) = the Access order number (+ -2, -3 when repeated), Source document (BPRVCR) = the Access
invoice number - so those go into the register as loaded.

How: straight after the go-live load, before anyone changes an order, pair each Access document in the run's
extract with the X3 document the load created, on what both sides hold:
    sales orders     customer, order date, customer order ref, number of lines and quantity
    purchase orders  supplier, order date, number of lines and quantity (then without the date: old POs were
                     re-dated to the order floor)
    works orders     product, quantity to make and start date (from the MFG guide's 'Access reference' tab)
Each pairing says how it was made. Where two documents are identical on every key, they pair in loading order
(Access in file order, X3 by number) and say so. Anything not paired is listed, never guessed.

Read-only: it reads the run folder and an X3 pull (the Live Orders exports); it writes only the register.

    python legacy_numbers.py build --run <run folder> --x3 <X3 pull day folder> [--out <folder>]
    python legacy_numbers.py find <number> [--register <csv>]

The register (default C:\\ProgramData\\SDI\\legacy_numbers\\legacy_numbers.csv, or LEGACY_NUMBERS) holds account
codes and document numbers - business data: keep it on the server, out of git.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "rebuild"))
REGISTER = Path(os.environ.get("LEGACY_NUMBERS", r"C:\ProgramData\SDI\legacy_numbers\legacy_numbers.csv"))
COLS = ["Kind", "Access number", "X3 number", "Account", "Date", "Lines", "Quantity", "Access link", "How matched",
        "Note"]
KINDS = {"SO": "sales order", "PO": "purchase order", "WO": "works order", "INV": "customer invoice / credit (open)",
         "PINV": "supplier invoice / credit (open)"}

# extract_transactions.sql grids: the template's columns, then the REF_ columns (views_v2.sql)
SOH = dict(account=3, date=4, ref=6, line=13, qty=17, access=20)
POH = dict(account=3, date=2, line=6, qty=11, access=15)


# ---------------------------------------------------------------------------------------------- helpers
def ymd(v) -> str:
    s = str(v or "").strip()
    if re.fullmatch(r"\d{8}", s):
        return s
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", s)
    if m:
        return "".join(m.groups())
    m = re.match(r"(\d\d)/(\d\d)/(\d{4})", s)
    return f"{m.group(3)}{m.group(2)}{m.group(1)}" if m else s


def q(v) -> float:
    try:
        return round(float(v), 3)
    except (TypeError, ValueError):
        return 0.0


def code(v) -> str:
    """An X3 reference read through GraphQL can come back as 'CODE|SITE' (stock, 28 Nov): keep the code."""
    return str(v or "").split("|")[0].strip().upper()


def ref(v) -> str:
    """A customer order ref as the load file had it (Ethan's character rule, 30 characters), letters and digits
    only - so the Access value and X3's compare whatever spacing survived."""
    s = unicodedata.normalize("NFKD", str(v or ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).replace("&", " AND ").replace("/", "-")
    s = " ".join(re.sub(r"[^A-Za-z0-9._\- ]", "", s).split())[:30]
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def bare(n) -> str:
    """'0000010016285' and 10016285 are the same Access order: compare without leading zeros or spaces."""
    return str(n or "").strip().lstrip("0") or "0"


def natural(n):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", str(n))]


def read_rows(path: Path):
    if path.suffix == ".json":
        rows = json.loads(path.read_text(encoding="utf-8-sig"))
        return rows if isinstance(rows, list) else rows.get("rows", [])
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


ENV = {"mig": "", "uat": "_UAT", "live": "_LIVE"}       # 9 Dec: the exports folder of each environment (x3_api.exports_root)
USED = {}                              # data set -> the file read (for the report)


def exports_root(env: str) -> Path:
    base = Path(os.environ.get("X3_EXPORT_DIR") or r"C:\ProgramData\SDI\LiveOrders\X3_exports")
    return base.with_name(base.name + ENV[env])


def x3_set(day: Path, name: str, env: str = ""):
    """A pull day folder; or (9 Dec, --env) an exports folder, where each data set comes from the newest day folder
    that has it (a day's pull can stop part-way), never from a day folder that says it holds the other environment."""
    for ext in (".json", ".csv"):
        p = day / f"{name}{ext}"
        if p.exists():
            USED[name] = p
            return read_rows(p)
    for sub in sorted((d for d in day.iterdir() if d.is_dir()), key=lambda d: d.name, reverse=True) if day.is_dir() else []:
        meta = sub / "environment.json"
        if env and meta.exists():
            try:
                if json.loads(meta.read_text(encoding="utf-8-sig")).get("env") not in (None, "", env):
                    continue
            except ValueError:
                pass
        for ext in (".json", ".csv"):
            p = sub / f"{name}{ext}"
            if p.exists():
                USED[name] = p
                return read_rows(p)
    return None


# ---------------------------------------------------------------------------------------------- the two sides
def headers(lines, number, account, date, qty, ref_=None, extra=None):
    """Lines -> one record per document: number, account, date, ref, lines, quantity, first position."""
    docs = {}
    for i, r in enumerate(lines):
        n = number(r)
        if not n:
            continue
        d = docs.setdefault(n, dict(number=n, account=account(r), date=date(r), ref=ref_(r) if ref_ else "",
                                    lines=0, qty=0.0, pos=i, extra=extra(r) if extra else ""))
        d["lines"] += 1
        d["qty"] = round(d["qty"] + qty(r), 3)
    return list(docs.values())


# 9 Dec (James: "why did we fail to match on so many? is this because sage doesn't have [them] as opposed to another
# issue?"): the extract holds EVERY open order, but the load held some lines back (a product not in Sage X3, a PHANT, a
# credit on an order...). Those were never in Sage X3. Counting them made an order loaded in part carry more lines than
# its Sage X3 copy - so it couldn't pair - and an order held back whole looked merely "not found". They are now taken out
# before pairing, using the guides' Held back tabs (matched on account, product and quantity), and reported as such.
HELD = {"PO": ("*POH*.xlsx", ["BPSNUM", "ITMREF", "QTYUOM"], lambda r: (r[POH["account"]], r[7], r[POH["qty"]])),
        "SO": ("*SOH*.xlsx", ["BPCORD", "CUSORDREF", "ITMREF", "QTY"],
               lambda r: (r[SOH["account"]], r[SOH["ref"]], r[14], r[SOH["qty"]]))}


def _num(v):
    try:
        return round(float(str(v).replace(",", "")), 4)
    except ValueError:
        return str(v if v is not None else "").strip()


def held_back(run: Path, kind: str):
    """{(account, product, qty...): [why, ...]} from the load guide's Held back tab, or None if the run hasn't it."""
    from openpyxl import load_workbook
    pat, cols, _ = HELD[kind]
    for f in sorted(run.glob(f"**/{pat}")):
        wb = load_workbook(f, read_only=True, data_only=True)
        if "Held back" not in wb.sheetnames:
            continue
        it = wb["Held back"].iter_rows(values_only=True)
        head = [str(h or "").strip() for h in next(it, [])]
        if not all(c in head for c in cols):
            continue
        ix = [head.index(c) for c in cols]
        start = head.index("Why it is held back") if "Why it is held back" in head else len(cols)
        out = {}
        for r in it:
            if not r or not any(v not in (None, "") for v in r):
                continue
            why = next((str(v).strip() for v in r[start:] if v not in (None, "")), "held back")
            out.setdefault(tuple(_num(r[i]) for i in ix), []).append(why)
        return f, out
    return None, None


def _drop_held(run, kind, lines, number, account, date):
    """The lines that were loaded, and {access number: what was held back} for the rest."""
    f, hb = held_back(run, kind)
    if not hb:
        return lines, {}, f
    keyf, kept, held = HELD[kind][2], [], {}
    for r in lines:
        k = tuple(_num(v) for v in keyf(r))
        if hb.get(k):
            h = held.setdefault(number(r), dict(lines=0, why=set(), account=account(r), date=date(r)))
            h["lines"] += 1
            h["why"].add(hb[k].pop())
        else:
            kept.append(r)
    return kept, held, f


def access_orders(run: Path):
    from common import read_grids
    f = next(iter(sorted(run.glob("**/extract/extract_transactions.txt"))), None) or \
        next(iter(sorted(run.glob("**/extract_transactions.txt"))), None)
    if not f:
        sys.exit(f"No extract_transactions.txt under {run} - point --run at the migration run folder.")
    g, _ = read_grids(f)
    so = [r for r in g.get("SOH", []) if len(r) > SOH["access"] and r[SOH["line"]].strip().isdigit()]
    po = [r for r in g.get("POH", []) if len(r) > POH["access"] and r[POH["line"]].strip().isdigit()]
    so, so_held, so_f = _drop_held(run, "SO", so, lambda r: r[SOH["access"]].strip(), lambda r: code(r[SOH["account"]]),
                                   lambda r: ymd(r[SOH["date"]]))
    po, po_held, po_f = _drop_held(run, "PO", po, lambda r: r[POH["access"]].strip(), lambda r: code(r[POH["account"]]),
                                   lambda r: ymd(r[POH["date"]]))
    s = headers(so, lambda r: r[SOH["access"]].strip(), lambda r: code(r[SOH["account"]]),
                lambda r: ymd(r[SOH["date"]]), lambda r: q(r[SOH["qty"]]), lambda r: ref(r[SOH["ref"]]))
    p = headers(po, lambda r: r[POH["access"]].strip(), lambda r: code(r[POH["account"]]),
                lambda r: ymd(r[POH["date"]]), lambda r: q(r[POH["qty"]]))
    return f, s, p, dict(SO=so_held, PO=po_held), dict(SO=so_f, PO=po_f)


def access_works_orders(run: Path):
    """The MFG guide's 'Access reference' tab: one row per works order loaded, in loading order."""
    from openpyxl import load_workbook
    for f in sorted(run.glob("**/*MFG*.xlsx")):
        wb = load_workbook(f, read_only=True, data_only=True)
        if "Access reference" not in wb.sheetnames:
            continue
        it = wb["Access reference"].iter_rows(values_only=True)
        head = [str(h or "").strip() for h in next(it)]
        rows = [dict(zip(head, r)) for r in it if r and r[0]]
        docs = [dict(number=str(r.get("Access works order") or "").strip(), account=code(r.get("X3 product")),
                     date=ymd(r.get("Created")), ref="", lines=1, qty=q(r.get("To make")), pos=i,
                     extra=str(r.get("Sales order") or "").strip()) for i, r in enumerate(rows)]
        return f, [d for d in docs if d["number"]]
    return None, []


def access_open_items(run: Path, name: str):
    """BICY / BISY guide: Document (B) = the X3 document number as loaded (X3 keeps a number we give it),
    Source document (N). Which Access number is where depends on the build (its Notes tab says):
      * Run 2 swap (BICY to 1 Dec, BISY to 11 Nov): B = the Access ORDER number, N = the invoice / supplier ref;
      * BISY from 12 Nov: B = the Access transaction number, N = the supplier's reference;
      * BICY from 2 Dec (Claire): B = the Access invoice / credit note number or payment ref, N = the sales order."""
    from openpyxl import load_workbook
    f = next(iter(sorted(run.glob(f"**/{name}_guide_MAPPED.xlsx"))), None)
    if not f:
        return None, []
    wb = load_workbook(f, read_only=True, data_only=True)
    notes = " ".join(str(c) for r in wb["Notes"].iter_rows(values_only=True) for c in r if c) if "Notes" in wb.sheetnames else ""
    swapped = "swapped, as Acuity did for Run 2" in notes
    out = []
    for r in wb["Data with Headings"].iter_rows(min_row=2, values_only=True):
        if not r or not r[1]:
            continue
        b, n = str(r[1]).strip(), str(r[13] or "").strip()
        if swapped:
            access, link, note = n, b.split("-")[0], "Document = the Access order number (Run 2 layout); check one in X3"
        elif name == "YA004BICY":
            access, link, note = b, n, "Document = the Access invoice number (2 Dec layout); Access link = its sales order"
        else:
            access, link, note = n, b, "Document = the Access transaction number (12 Nov layout); Access number = supplier's ref"
        out.append(dict(x3=b, access=access, link=link, note=note, account=code(r[2]),
                        date=ymd(r[9] if len(r) > 9 else ""), qty=q(r[7] if len(r) > 7 else 0)))
    return f, out


def x3_documents(day: Path, env: str = ""):
    so = x3_set(day, "so_lines", env) or []
    po = x3_set(day, "po_lines", env) or []
    wo = x3_set(day, "wo_products", env) or []
    g = lambda r, *ks: next((r[k] for k in ks if r.get(k) not in (None, "")), "")
    s = headers(so, lambda r: str(g(r, "salesOrder.id", "salesOrder._id")),
                lambda r: code(g(r, "soldToCustomer._id", "soldToCustomer.code")), lambda r: ymd(r.get("orderDate")),
                lambda r: q(r.get("quantityInSalesUnitOrdered")), lambda r: ref(r.get("salesOrder.customerOrderReference")))
    p = headers(po, lambda r: str(g(r, "purchaseOrder.id", "purchaseOrder._id")),
                lambda r: code(g(r, "orderFromSupplier._id", "orderFromSupplier.code")),
                lambda r: ymd(r.get("orderDate")), lambda r: q(r.get("quantityInPurchaseUnitOrdered")))
    w = headers(wo, lambda r: str(g(r, "workOrder.number", "workOrder._id")), lambda r: code(r.get("product.code")),
                lambda r: ymd(r.get("startDate")), lambda r: q(g(r, "expectedQuantity", "releaseQuantity")))
    has_ref = any(r.get("salesOrder.customerOrderReference") not in (None, "") for r in so)
    return dict(SO=s, PO=p, WO=w), dict(so=len(so), po=len(po), wo=len(wo), so_ref=has_ref)


# ---------------------------------------------------------------------------------------------- matching
def pair(access, x3, tiers):
    """Pair on the strictest key first. A key held by the same number of documents on both sides pairs them (in
    loading order if more than one); a key with different counts is left for the next, looser key."""
    out, a_left, x_left = [], list(access), list(x3)
    for how, key in tiers:
        ai, xi = defaultdict(list), defaultdict(list)
        for a in a_left:
            ai[key(a)].append(a)
        for x in x_left:
            xi[key(x)].append(x)
        ua, ux = set(), set()
        for k, as_ in ai.items():
            xs = xi.get(k, [])
            if not xs or len(xs) != len(as_):
                continue
            for a, x in zip(sorted(as_, key=lambda d: d["pos"]), sorted(xs, key=lambda d: natural(d["number"]))):
                out.append((a, x, how + ("" if len(as_) == 1 else f" - {len(as_)} identical, paired in loading order")))
                ua.add(id(a))
                ux.add(id(x))
        a_left = [a for a in a_left if id(a) not in ua]
        x_left = [x for x in x_left if id(x) not in ux]
    return out, a_left, x_left


# 15 Dec (James: "provide the candidates for them to fix"): an Access PO the register can't pair for certain (one Access
# order looking like several Sage X3 orders - SDI Mig has had more than one load - or a near match only) gets the Sage X3
# POs it COULD be: those left unpaired that share its strictest key, tier by tier (supplier, date, lines and quantity
# first). They go in the register marked "Candidate" so the invoice screen can pick the one whose lines match the invoice,
# and Search shows the Access number with a "?"; and in the not-paired list for someone to check.
def candidates(a_left, x_left, tiers):
    """{Access number: (how, [the Sage X3 documents it could be])}."""
    out = {}
    for a in a_left:
        for how, key in tiers:
            xs = sorted((x for x in x_left if key(x) == key(a)), key=lambda d: natural(d["number"]))
            if xs:
                out[a["number"]] = (how, xs)
                break
    return out


TIERS = {
    "SO": [("customer, order date, customer ref, lines and quantity",
            lambda d: (d["account"], d["date"], d["ref"], d["lines"], d["qty"])),
           ("customer, order date and customer ref", lambda d: (d["account"], d["date"], d["ref"])),
           ("customer, order date, lines and quantity", lambda d: (d["account"], d["date"], d["lines"], d["qty"]))],
    "PO": [("supplier, order date, lines and quantity", lambda d: (d["account"], d["date"], d["lines"], d["qty"])),
           ("supplier, lines and quantity (order date moved by the load)",
            lambda d: (d["account"], d["lines"], d["qty"])),
           ("supplier and order date", lambda d: (d["account"], d["date"]))],
    "WO": [("product, quantity to make and start date", lambda d: (d["account"], d["qty"], d["date"])),
           ("product and quantity to make", lambda d: (d["account"], d["qty"])),
           ("product and start date", lambda d: (d["account"], d["date"]))],
}


def build(run: Path, day: Path, out: Path, env: str = ""):
    xdocs, xinfo = x3_documents(day, env)
    if not xinfo["po"] and not xinfo["so"]:
        sys.exit(f"No Sage X3 order lines under {day} - point --x3 at a pull day folder (or use --env mig / uat).")
    tag = f"_{env}" if env else ""          # 9 Dec: one register per environment - the screens read <name>_<env>.csv first
    src, a_so, a_po, held, held_src = access_orders(run)
    wsrc, a_wo = access_works_orders(run)
    rows, unpaired, report = [], [], []
    tiers = dict(TIERS)
    if not xinfo["so_ref"]:     # X3 didn't send the customer order ref (an optional field, 25 Nov): don't key on it
        tiers["SO"] = [t for t in TIERS["SO"] if "ref" not in t[0]]
        report.append("X3's sales order lines came without the customer order ref - sales orders paired without it")
    for kind, acc in (("SO", a_so), ("PO", a_po), ("WO", a_wo)):
        got, a_left, x_left = pair(acc, xdocs[kind], tiers[kind])
        hk = held.get(kind, {})
        part = lambda n: (f"{hk[n]['lines']} line(s) held back by the load ({'; '.join(sorted(hk[n]['why']))[:160]}) - "
                          "paired on the lines that were loaded") if n in hk else ""
        for a, x, how in got:
            rows.append({"Kind": kind, "Access number": a["number"], "X3 number": x["number"],
                         "Account": a["account"], "Date": a["date"], "Lines": a["lines"], "Quantity": a["qty"],
                         "Access link": a.get("extra", ""), "How matched": how, "Note": part(a["number"])})
        cand = candidates(a_left, x_left, tiers[kind]) if kind == "PO" else {}
        for n_, (how_c, xs) in cand.items():
            a = next(a for a in a_left if a["number"] == n_)
            for i, x in enumerate(xs, 1):
                rows.append({"Kind": kind, "Access number": a["number"], "X3 number": x["number"],
                             "Account": a["account"], "Date": a["date"], "Lines": a["lines"], "Quantity": a["qty"],
                             "Access link": a.get("extra", ""),
                             "How matched": f"Candidate {i} of {len(xs)} ({how_c}) - not certain",
                             "Note": "the invoice screen picks the candidate whose lines match the invoice"
                                     + (f"; {part(a['number'])}" if a["number"] in hk else "")})
        for a in a_left:
            c = cand.get(a["number"])
            unpaired.append({"Kind": kind, "Access number": a["number"], "X3 number": "; ".join(x["number"] for x in c[1]) if c else "",
                             "Account": a["account"],
                             "Date": a["date"], "Lines": a["lines"], "Quantity": a["qty"],
                             "Access link": a.get("extra", ""), "How matched": f"Candidates ({c[0]})" if c else "",
                             "Note": (f"{len(c[1])} possible Sage X3 PO(s) - in the register as candidates; check which is right"
                                      if c else "loaded, but no Sage X3 order matches it alone - changed since, loaded more than "
                                                "once, or not in this pull") + (f"; {part(a['number'])}" if a["number"] in hk else "")})
        loaded = {a["number"] for a in acc}
        whole = sorted((n for n in hk if n not in loaded), key=natural)
        for n in whole:
            h = hk[n]
            unpaired.append({"Kind": kind, "Access number": n, "X3 number": "", "Account": h["account"], "Date": h["date"],
                             "Lines": h["lines"], "Quantity": "", "Access link": "", "How matched": "",
                             "Note": "held back by the load - never in Sage X3: " + "; ".join(sorted(h["why"]))[:200]})
        report.append(f"{KINDS[kind]}s: {len(acc) + len(whole)} in the Access extract - {len(whole)} held back whole by the "
                      f"load (never in Sage X3), {sum(1 for n in hk if n in loaded)} loaded in part, {len(acc)} loaded; "
                      f"{len(got)} of the {len(acc)} loaded paired, {len(a_left)} not; {len(x_left)} X3 documents with "
                      "no Access partner (created in X3, loaded more than once, or not loaded from Access)")
        if cand:
            report.append(f"{KINDS[kind]}s: {len(cand)} of the {len(a_left)} not paired have candidate Sage X3 orders "
                          f"({sum(len(v[1]) for v in cand.values())} candidates, in the register marked 'Candidate')")
    for kind in ("SO", "PO"):
        if held_src.get(kind) is None:
            report.append(f"{KINDS[kind]}s: no load guide with a Held back tab in the run - held-back lines were counted as "
                          "loaded (put the POH / SOHPJ guides in the run folder)")
    for name, kind in (("YA004BICY", "INV"), ("YA004BISY", "PINV")):
        f, items = access_open_items(run, name)
        for it in items:
            rows.append({"Kind": kind, "Access number": it["access"], "X3 number": it["x3"], "Account": it["account"],
                         "Date": it["date"], "Lines": 1, "Quantity": "", "Access link": it["link"],
                         "How matched": "as loaded (X3 keeps the document number we give it)",
                         "Note": it["note"]})
        report.append(f"{KINDS[kind]}: {len(items)} as loaded" + ("" if f else f" - no {name} guide in the run"))
    out.mkdir(parents=True, exist_ok=True)
    with open(out / f"legacy_numbers{tag}.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, COLS)
        w.writeheader()
        w.writerows(rows)
    with open(out / f"legacy_numbers_not_paired{tag}.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, COLS)
        w.writeheader()
        w.writerows(unpaired)
    stamp = dt.datetime.now().isoformat(timespec="seconds")
    (out / "legacy_numbers_log.txt").open("a", encoding="utf-8").write(
        f"{stamp}  {env or 'environment not given'}  run {run}  X3 pull {day}\n" + "".join(f"   {r}\n" for r in report))
    print(f"Access side: {src}" + (f" and {wsrc}" if wsrc else " (no MFG guide with an 'Access reference' tab)"))
    print(f"X3 side: {day} (sales order lines {xinfo['so']}, purchase order lines {xinfo['po']}, "
          f"works order products {xinfo['wo']})")
    for n, f in USED.items():
        print(f"  {n}: {f}")
    for r in report:
        print("  " + r)
    print(f"Register: {out / f'legacy_numbers{tag}.csv'} ({len(rows)} rows); not paired: "
          f"{out / f'legacy_numbers_not_paired{tag}.csv'} ({len(unpaired)} rows)")
    return 0


def find(number: str, register: Path, as_json=False):
    if not register.exists():
        if as_json:
            print(json.dumps(dict(ok=False, error=f"No register yet ({register}) - it is built straight after the "
                                                  f"go-live load")))
            return 1
        sys.exit(f"No register at {register} - build it first.")
    n = bare(number)
    hits = [r for r in read_rows(register) if n in (bare(r["Access number"]), bare(r["X3 number"]),
                                                    bare(r["Access link"]))]
    if as_json:
        print(json.dumps(dict(ok=True, number=number, hits=[dict(r, kind=KINDS.get(r["Kind"], r["Kind"]))
                                                           for r in hits[:50]])))
        return 0
    if not hits:
        print(f"{number}: not in the register.")
    for r in hits:
        print(f"{KINDS.get(r['Kind'], r['Kind'])}: Access {r['Access number']}  ->  X3 {r['X3 number']}   "
              f"account {r['Account']}, {r['Date']}, {r['How matched']}")
    return 0 if hits else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Access -> X3 document number register (read-only)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    b = sp.add_parser("build")
    b.add_argument("--run", required=True, help="the migration run folder (with extract/extract_transactions.txt)")
    b.add_argument("--x3", help="an X3 pull day folder with so_lines, po_lines, wo_products (or an exports folder)")
    b.add_argument("--env", choices=sorted(ENV), help="9 Dec: the environment the run was LOADED into - finds its "
                   "newest pull itself (unless --x3) and writes legacy_numbers_<env>.csv, which the screens read first")
    b.add_argument("--out", default=str(REGISTER.parent))
    f = sp.add_parser("find")
    f.add_argument("number")
    f.add_argument("--register", default=str(REGISTER))
    f.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        if not (a.x3 or a.env):
            ap.error("give --env mig / uat (or --x3 <pull folder>)")
        return build(Path(a.run), Path(a.x3) if a.x3 else exports_root(a.env), Path(a.out), a.env or "")
    return find(a.number, Path(a.register), a.json)


if __name__ == "__main__":
    sys.exit(main())
