"""The six YA004 opening-transaction spreadsheets from one live extract, in one command.

    python run_transactions.py <run folder> [--stock-date 20261031] [--previous <last set>]

<run folder>/extract/extract_transactions.txt is the output of rebuild/sql/extract_transactions.sql,
taken that morning (rule 1: every extract is live). The products come from the same run folder's
product build (rebuild/run.py): the transactions use exactly the codes in that product file, and a
row is held back only if its product, customer or supplier isn't in the files being loaded.

It runs the proven chain unchanged - map_bins, build_mapped_guides, populate_guides,
recode_ledgers_v7, build_mfg, build_bicy_bisy, build_sheets - in a fresh working folder
(<run>/work), with reference files generated from the run's product build in place of the old UAT
product lists. Out come YA004SMR, YA004POH, YA004SOHPJ, YA004MFG, YA004BICY and YA004BISY, each as
the mapped spreadsheet and its ; load file, in <run>/out, with RUN_SUMMARY.md (the extract's checks
and control totals, rows and held-back reasons per file) and the change report against --previous.
"""
import argparse
import datetime as dt
import csv
import json
import os
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "rebuild"))
from common import product_codes, read_grids, write_load  # noqa: E402
from product_suppliers import old_clean  # noqa: E402
from products import load  # noqa: E402

BASE = Path("/tmp/claude-0/-home-user-ClaudeVision/e9ffe9d9-c7dd-5e34-8a16-6cb3c65dadea/scratchpad")
SET = BASE / "Current_mapped_set_2026-11-04"
# 2 Dec: the reference files below lived in the session's scratchpad, which was lost on 19 Nov. A run now takes them
# from <run>/ref (see reference_inputs), with Acuity's Track 1 guides from the repo's own template zip.
TEMPLATES_ZIP = HERE.parent.parent / "Sage X3 Essentials Import Templates.zip"
TRACK1 = ["YA004SOH", "YA004POH", "YA004SMR", "YA004BICX", "YA004BISX"]      # build_mapped_guides.py's guides
LOC_TYPES = {"BARD", "GDSIN", "DESP", "EXT", "WH01", "TUNN", "WH02"}         # X3 location types (runbook 7); INT
#   is left out on purpose: its type reads "TO BE DELETED" (Jim, 7 Dec), so its four locations get no stock
STRAY_LOCATIONS = {("EXT", "BARD")}   # 7 Dec (Acuity): BARD is its own type; the EXT location BARD is a stray, to be
#                                       deleted after RTZ - so no stock is ever mapped to it
# the grids populate_guides reads, in its order, with the number of columns each view returns
GRIDS = [("SOH", 20), ("POH", 15), ("SMR", 19), ("BICX", 23), ("BISX", 24)]
CHAIN = ["map_bins.py", "build_mapped_guides.py", "populate_guides.py", "recode_ledgers_v7.py", "build_mfg.py",
         "build_bicy_bisy.py", "build_sheets.py"]
OUTPUTS = [("out_sheets/YA004SMR_guide_MAPPED_clean_run.xlsx", "Data with Headings", 3),
           ("out_sheets/YA004POH_guide_MAPPED_clean_run.xlsx", "Data with Headings", 3),
           ("out_sheets/YA004SOHPJ_guide_MAPPED_clean_run.xlsx", "Data with Headings", 3),
           ("out_sheets/YA004MFG_works_orders_MAPPED_clean_run.xlsx", "Data With Headings", 3),
           ("out_mapped/YA004BICY_guide_MAPPED.xlsx", "Data with Headings", 2),
           ("out_mapped/YA004BISY_guide_MAPPED.xlsx", "Data with Headings", 2)]


def semi(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="cp850", errors="replace") as f:
        csv.writer(f, delimiter=";", lineterminator="\r\n").writerows(rows)


def data_rows(path, sheet, first):
    return [r for r in load_workbook(path, read_only=True)[sheet].iter_rows(min_row=first, values_only=True)
            if r and r[0] is not None]


# per file: (product column, {date column: name} that X3 needs in the future), 0-based (Ethan, 5 Nov)
RULES = {"YA004SMR": (7, {}), "YA004POH": (7, {12: "EXTRCPDAT"}),  # PHANT holds only with --hold-phant
         "YA004SOHPJ": (16, {5: "DEMDLVDAT"}), "YA004MFG": (2, {})}
# order-date column per file, and the sales order ship-date column (Ethan, 11 Nov - Run 4)
ORDER_COL = {"YA004POH": 2, "YA004SOHPJ": 4}
SHIP_COL = {"YA004SOHPJ": 8}
PHANT_WHY = "product is PHANT in X3 (Ethan, 5 Nov: PHANT stays PHANT) - waiting on Marc's PHANT workaround"


def x3_rules(path, sheet, first, cats, required, order_floor="20240101", order_to="20260101"):
    """Ethan's Run 3 findings, applied to a built transaction file in place:
    * a line on a PHANT product is held back - X3 holds no sales, purchase or stock data on PHANT
    * a required date in the past (POH EXTRCPDAT; SOHPJ DEMDLVDAT - the fields Ethan named) becomes `required` -
      X3 needs it in the future; each one is listed on 'Re-dated' with its old date, for SDI to
      confirm the order is still open or close it in Access.
    * an order date before `order_floor` is outside X3's calendar (Ethan, 11 Nov: the 2023 POs) and
      becomes `order_to`, listed the same way; closing the order in Access is the better fix
    * sales orders: order date <= ship date <= required delivery date (Ethan, 11 Nov). A ship date
      before the order date becomes the order date; one after the delivery date becomes it."""
    stem = next((k for k in RULES if path.name.startswith(k + "_")), None)
    if not stem:
        return 0, 0
    pcol, dates = RULES[stem]
    wb = load_workbook(path)
    ws = wb[sheet]
    rows = [[c.value for c in r] for r in ws.iter_rows(min_row=first) if r[0].value is not None]
    keep, held, redated = [], [], []
    for r in rows:
        if cats and cats.get(str(r[pcol] or "")) == "PHANT":
            held.append(r + [PHANT_WHY])
            continue
        if stem == "YA004SOHPJ":     # customer, order date (as in Access), customer ref, line, product, qty
            who = [r[3], r[4], r[6], r[15], r[16], r[19]]
        else:                        # supplier, order date (as in Access), -, line, product, qty
            # SMR / MFG rows are shorter and have no dates to move (12 Nov fix: this indexed past them)
            who = [r[3], r[2], "", r[6], r[7], r[11]] if stem == "YA004POH" else [""] * 6

        def move(col, name, new):
            redated.append(who + [name, int(r[col]), int(new)])
            r[col] = int(new)
        for col, name in dates.items():
            v = r[col]
            if v not in (None, "") and str(v).isdigit() and str(v) < required:
                move(col, name, required)
        oc = ORDER_COL.get(stem)
        if oc is not None and r[oc] not in (None, "") and str(r[oc]) < order_floor:
            move(oc, "ORDDAT", order_to)
        sc = SHIP_COL.get(stem)
        if sc is not None and r[sc] not in (None, ""):
            o, d = str(r[oc]), str(r[5])
            if str(r[sc]) < o:
                move(sc, "SHIDAT", o)
            elif d and str(r[sc]) > d:
                move(sc, "SHIDAT", d)
        keep.append(r)
    ws.delete_rows(first, ws.max_row - first + 1)
    for r in keep:
        ws.append(r)
    if held:
        hb = wb["Held back"] if "Held back" in wb.sheetnames else wb.create_sheet("Held back")
        for r in held:
            hb.append(r)
        _renote(wb, stem, keep, held)
    if redated:
        ws2 = wb.create_sheet("Re-dated")
        ws2.append(["Account", "Order date", "Customer order ref", "Line", "Product", "Quantity", "Field",
                    "Date in Access", "Date loaded"])
        for r in redated:
            ws2.append(r)
    wb.save(path)
    return len(held), len(redated)


# 2 Dec (Acuity: "In SDIMIG you will be loading Sales Ledger, Purchase Ledger, Purchase Orders, Sales orders, Works
# orders, Opening Stock Position. We will not be planning on any Customer/Supplier/Product/BOM etc updates"): every
# row must name a product, customer and supplier the target X3 already holds. Its own lists, from the read-only pull
# (x3_api.py pull products customers --env mig), go in <run>/ref/x3 as products / customers / suppliers .json or .csv.
# Per file: product column, account column and kind, line-number column (0-based, as built).
X3_CHECK = {"YA004SMR": (7, None, None, None), "YA004POH": (7, 3, "suppliers", 6), "YA004SOHPJ": (16, 3, "customers", 15),
            "YA004MFG": (2, None, None, None), "YA004BICY": (None, 2, "customers", None),
            "YA004BISY": (None, 2, "suppliers", None)}
X3_KEYS = {"products": ("code", "ITMREF"), "customers": ("_id", "code", "BPCNUM", "Customer"),
           "suppliers": ("_id", "code", "BPSNUM", "Supplier")}


def x3_lists(folder):
    """{'products': {code: category}, 'customers': {codes}, 'suppliers': {codes}} - a kind is left out when its file
    isn't there (then that kind isn't checked)."""
    out = {}
    for kind, keys in X3_KEYS.items():
        f = _first(folder, f"{kind}.json", f"{kind}.csv")
        if not f:
            continue
        if f.suffix == ".json":
            rows = json.loads(f.read_text(encoding="utf-8-sig"))
            rows = rows if isinstance(rows, list) else rows.get("rows", [])
        else:
            with open(f, newline="", encoding="utf-8-sig") as fh:
                rows = list(csv.DictReader(fh))
        key = next((k for k in keys if rows and k in rows[0]), None)
        if not key:
            raise SystemExit(f"{f}: no code column ({' / '.join(keys)})")
        if kind == "products":
            out[kind] = {str(r.get(key) or "").strip(): str(r.get("productCategory.code") or "").strip() for r in rows
                         if str(r.get(key) or "").strip()}
        else:
            out[kind] = {str(r.get(key) or "").strip() for r in rows if str(r.get(key) or "").strip()}
    return out


_PROD_CATS = {}


def prod_cats(run):
    """This run's own product build, code -> category (when the target's list has no categories)."""
    if run not in _PROD_CATS:
        _PROD_CATS[run] = {r[1]: r[0] for r in data_rows(run / "out" / "ZSDIITM_products_MAPPED.xlsx",
                                                         "Data with Headings", 4)}
    return _PROD_CATS[run]


def stock_on_s_copies(path, sheet, first, s_map, is_phant):
    """7 Dec (James: "we don't want to hold anything back"): X3 holds no stock on a PHANT, so a PHANT's lots go on its
    S copy - rebuild/products.py makes one (FGML, costed as its PHANT) for every PHANT that is stocked, bought or sold.
    Product (column H) and description (column E, the product key) become the S code; the lot, location, quantity and
    cost stay. Each move is listed on a "Moved to S copy" sheet. Returns (lots, GBP)."""
    wb = load_workbook(path)
    ws = wb[sheet]
    moved = []
    for row in ws.iter_rows(min_row=first):
        p = str(row[7].value or "").strip()
        if row[0].value is None or p not in s_map or not is_phant(p):
            continue
        row[7].value = s_map[p]
        if str(row[4].value or "").strip() == p:
            row[4].value = s_map[p]
        moved.append([p, s_map[p], row[15].value, row[17].value, row[11].value, row[12].value])
    if moved:
        ms = wb.create_sheet("Moved to S copy")
        ms.append(["PHANT product", "S copy (loaded with the stock)", "Supplier lot", "Location", "Quantity",
                   "Unit price"])
        for m in moved:
            ms.append(m)
        wb.save(path)
    return len(moved), round(sum(float(m[4] or 0) * float(m[5] or 0) for m in moved), 2)


def apply_stock_values(path, sheet, first, values_csv):
    """15 Dec (James: "include these in any future builds ... so that we don't miss"): the value decided for each stock lot
    Access holds at £0 - Simon's answers on the zero-value workbook, as stock_values.py writes them to
    <run>/ref/stock_values.csv. The stock file (YA004SMR) carries no Access lot number, so a lot is found by part, bin
    and quantity; failing that by part, when every decided lot of that part has the same price. Only lots still at £0
    are touched (a lot Access has since costed keeps Access's cost). Returns (priced, decided at 0, still undecided,
    decisions not found in the file)."""
    import re as _re
    key = lambda c: _re.sub(r"[^A-Z0-9]", "", str(c or "").upper())
    exact, by_part = {}, defaultdict(set)
    rows_csv = list(csv.DictReader(open(values_csv, encoding="utf-8-sig")))
    for r in rows_csv:
        try:
            price = float(r["Price"])
        except (KeyError, TypeError, ValueError):
            continue
        q = r.get("Quantity") or ""
        exact[(key(r["Part"]), str(r.get("Bin") or "").strip().upper(), round(float(q), 4) if q else None)] = price
        by_part[key(r["Part"])].add(price)
    wb = load_workbook(path)
    ws = wb[sheet]
    priced = zero = left = 0
    used = set()
    for row in ws.iter_rows(min_row=first):
        if row[0].value is None:
            continue
        try:
            cost = float(row[12].value or 0)
        except (TypeError, ValueError):
            continue
        if cost != 0:
            continue
        k = (key(row[7].value), str(row[17].value or "").strip().upper(), round(float(row[9].value or 0), 4))
        if k in exact:
            price = exact[k]
            used.add(k)
        elif len(by_part.get(k[0], ())) == 1:
            price = next(iter(by_part[k[0]]))
            used.update(x for x in exact if x[0] == k[0])
        else:
            left += 1
            continue
        if price > 0:
            row[12].value = round(price, 5)
            priced += 1
        else:
            zero += 1
    if priced:
        wb.save(path)
    return priced, zero, left, len(set(exact) - used)


def customer_owned_price(path, sheet, first, co_csv, set_dir):
    """Customer-owned stock (Access Type CO / CO MTC / CO GM, the product build's out/customer_owned.csv).
    17 Dec (SCRUM-427, Simon / Marc): every lot at £0. 21 Dec (James Gray: "take from Access SC ... James was updating
    these"): a customer-owned lot takes James Ryan's 'Standard material/purchase cost' where he has set one in Access,
    else £0. The value is the product's standard in the go-live set (<run>/ref/golive_set YITC), where
    apply_standard_material_cost.py puts his field for customer-owned products (0 where he has none), so the stock line
    and the set carry one number. Runs last, after Simon's zero-value decisions and the other pricing.
    Returns (lots at his value, their value, lots at £0, lot value taken off)."""
    co = {r["product"].strip() for r in csv.DictReader(open(co_csv, encoding="utf-8-sig")) if r.get("product")}
    _, std = set_standards(set_dir)
    wb = load_workbook(path)
    ws = wb[sheet]
    n_v, v_v, n_z, v_z = 0, 0.0, 0, 0.0
    for row in ws.iter_rows(min_row=first):
        p = str(row[7].value or "").strip()
        if row[0].value is None or p not in co:
            continue
        try:
            cost, qty = float(row[12].value or 0), float(row[9].value or 0)
        except (TypeError, ValueError):
            continue
        price = std.get(p, (0, 0.0))[1]
        if price > 0:
            row[12].value = round(price, 5)
            n_v, v_v = n_v + 1, v_v + price * qty
        else:
            if cost:
                v_z += cost * qty
            row[12].value = 0
            n_z += 1
    wb.save(path)
    return n_v, round(v_v, 2), n_z, round(v_z, 2)


def standard_material_price(path, sheet, first, cost_xlsx):
    """18 Dec (James Ryan, director - mandated, non-negotiable): every stock line is valued at the product's Access
    "Standard material/purchase cost" (ASC_PMA_TBL.PMA_COST_MAT per unit) - "all stock, finished goods, WIP, materials,
    the lot" - not at its lot price. The value per product is the run's own cost file (rebuild/costs.py), rows sourced
    'Access material cost' (that field). A product with no value in the field keeps its lot price and is counted.
    Runs after Simon's zero-value decisions and before the customer-owned rule, which prices customer-owned lots last.
    Returns (lines repriced, value before, value after, lines with no value in the field)."""
    wbc = load_workbook(cost_xlsx, read_only=True)
    field = {str(r[0]): float(r[3] or 0) for r in wbc["Cost source"].iter_rows(min_row=2, values_only=True)
             if r and r[0] and str(r[4] or "").startswith("Access material cost") and float(r[3] or 0) > 0}
    wb = load_workbook(path)
    ws = wb[sheet]
    n, before, after, none = 0, 0.0, 0.0, 0
    for row in ws.iter_rows(min_row=first):
        if row[0].value is None:
            continue
        p = str(row[7].value or "").strip()
        try:
            cost, qty = float(row[12].value or 0), float(row[9].value or 0)
        except (TypeError, ValueError):
            continue
        before += cost * qty
        if p in field:
            row[12].value = round(field[p], 5)
            n += 1
            after += field[p] * qty
        else:
            none += 1
            after += cost * qty
    if n:
        wb.save(path)
    return n, round(before, 2), round(after, 2), none



def set_standards(set_dir):
    """The go-live set's category (ZSDIITM*.txt) and latest-year standard (YITC*.txt) per product."""
    d = Path(set_dir)
    rd = lambda f: [ln.rstrip("\r").split(";") for ln in f.read_bytes().decode("latin-1").split("\n") if ln.strip()]
    cat, std = {}, {}
    for f in sorted(d.glob("ZSDIITM*.txt")):
        for r in rd(f):
            if len(r) > 1:
                cat[r[1]] = r[0]
    yitc = sorted(d.glob("YITC*.txt"))
    if not cat or len(yitc) != 1:
        raise SystemExit(f"STOP (SCRUM-414): {d} must hold the go-live set's ZSDIITM*.txt and exactly one YITC*.txt")
    for r in rd(yitc[0]):
        if len(r) > 9 and (r[2] not in std or r[8] >= std[r[2]][0]):
            std[r[2]] = (r[8], float(r[9] or 0))
    return cat, std


def golive_standard_price(path, sheet, first, set_dir, zero_at_standard=False):
    """18 Dec (SCRUM-414, Jim's reconciliation of 10 Dec): Sage X3 values a made product (FGML, standard-costed) at its
    STANDARD whatever price the stock line carries, so a made line priced at anything else posts a different value from
    our file - the GBP 0.82m gap Jim found. Every FGML stock line is therefore priced at the product's standard in the
    go-live cost file (YITC, the set Acuity loads: James Ryan's material + Access's labour), read from <run>/ref/golive_set
    (that set's ZSDIITM*.txt and YITC*.txt). Runs after the material-field pricing; FIFO lines keep their price.
    21 Dec (Jim's second point), only with zero_at_standard (--zero-at-standard; OFF by default, James Gray 21 Dec:
    James Ryan / Simon are setting values in Access): a FIFO line still at £0 takes the set's standard where it has one,
    the figure Sage X3 falls back to for a £0 line (customer-owned are priced after this).
    Returns (FGML lines repriced, value before, value after, FGML lines with no standard in the set,
    (£0 FIFO lines given the standard, their value))."""
    cat, std = set_standards(set_dir)
    wb = load_workbook(path)
    ws = wb[sheet]
    n, before, after, missing, z_n, z_v = 0, 0.0, 0.0, 0, 0, 0.0
    for row in ws.iter_rows(min_row=first):
        if row[0].value is None:
            continue
        p = str(row[7].value or "").strip()
        try:
            cost, qty = float(row[12].value or 0), float(row[9].value or 0)
        except (TypeError, ValueError):
            continue
        if cat.get(p) != "FGML":
            if zero_at_standard and cost == 0 and std.get(p, (0, 0))[1] > 0:
                row[12].value = round(std[p][1], 5)
                z_n, z_v = z_n + 1, z_v + std[p][1] * qty
            continue
        if p not in std:
            missing += 1
            continue
        before += cost * qty
        row[12].value = round(std[p][1], 5)
        after += std[p][1] * qty
        n += 1
    if n or z_n:
        wb.save(path)
    return n, round(before, 2), round(after, 2), missing, (z_n, round(z_v, 2))


def not_at_standard(path, sheet, first, set_dir):
    """28 Dec: the FGML stock lines whose cost isn't the product's standard in the go-live set (must be none)."""
    cat, std = set_standards(set_dir)
    out = []
    for r in load_workbook(path, read_only=True)[sheet].iter_rows(min_row=first, values_only=True):
        p = str(r[7] or "").strip()
        if r[0] is not None and cat.get(p) == "FGML" and p in std and abs(float(r[12] or 0) - std[p][1]) > 0.00001:
            out.append(p)
    return out

ORDER_S_COLS = {"YA004POH": (7, None), "YA004SOHPJ": (16, None), "YA004MFG": (2, 7)}   # product col, routing col


def orders_on_s_copies(path, sheet, first, stem, s_map, is_phant, new_s, known, access_codes=frozenset()):
    """7 Dec (--load-all, James: "we can't hold ANYTHING back"): a PHANT part's order lines and works orders go on its
    S code, as its stock does. A PHANT with no S copy yet (made, not stocked / bought / sold - e.g. only on a works
    order) gets one here by the same rule, code + S (Marc, 7 Dec: "a NEW product code ... suffix of your choice"),
    recorded in new_s for the master data. Returns the rows moved."""
    pcol, rcol = ORDER_S_COLS[stem]
    wb = load_workbook(path)
    ws = wb[sheet]
    moved = 0
    for row in ws.iter_rows(min_row=first):
        p = str(row[pcol].value or "").strip()
        if row[0].value is None or not p or not is_phant(p):
            continue
        s = s_map.get(p) or new_s.get(p)
        if not s:
            s = p + "S"
            # 10 Dec: an S code the TARGET already holds is this PHANT's S copy from an earlier load (the 7 Dec set made
            # them; SDI Mig has them since 8 Dec) - reuse it. Stop only if Access itself has a product with that code.
            if len(s) > 20 or s in access_codes:
                raise SystemExit(f"{p}: its S code {s} is too long or already a product - pick its code by hand")
            if s not in known:
                new_s[p] = s
        row[pcol].value = s
        if rcol is not None and str(row[rcol].value or "").strip() == p:
            row[rcol].value = s
        moved += 1
    if moved:
        wb.save(path)
    return moved


def x3_check(path, sheet, first, lists, label, hold_phant, keep_all=False):
    """Hold back, in place, every row the target X3 can't take for want of master data, and renumber what's left of each
    order from 1000 (orders start at line 1000 - populate_guides.py). Returns {reason: (rows, GBP)}.
    keep_all (opening stock, 7 Dec: nothing held back): those rows stay in the file and are listed on a "Load first"
    sheet - the products the target must hold before the stock is loaded."""
    stem = next((k for k in X3_CHECK if path.name.startswith(k + "_")), None)
    if not stem or not lists:
        return {}
    pcol, acol, akind, lcol = X3_CHECK[stem]
    prods, accts = lists.get("products"), lists.get(akind) if akind else None
    wb = load_workbook(path)
    ws = wb[sheet]
    rows = [[c.value for c in r] for r in ws.iter_rows(min_row=first) if r[0].value is not None]
    s = lambda v: "" if v is None else (str(int(v)) if isinstance(v, float) and v.is_integer() else str(v).strip())
    keep, held, got, order, n = [], [], {}, [], -1
    for r in rows:
        if lcol is not None and s(r[lcol]) == "1000":
            n += 1                                   # a new order starts at line 1000
        why = ""
        if accts is not None and s(r[acol]) not in accts:
            why = f"{akind[:-1]} is not in {label} (Acuity: master data is a separate December exercise)"
        elif prods is not None and pcol is not None and s(r[pcol]) not in prods:
            why = f"product is not in {label} (Acuity: master data is a separate December exercise)"
        elif hold_phant and prods is not None and pcol is not None and prods.get(s(r[pcol])) == "PHANT":
            why = f"product is PHANT in {label}: X3 takes no stock, sales, purchase or works-order lines on a PHANT"
        if why and keep_all:
            keep.append(r)
            order.append(n)
            held.append(r + [why])
            c, v = got.get(why, (0, 0.0))
            got[why] = (c + 1, v)
        elif why:
            held.append(r + [why])
            c, v = got.get(why, (0, 0.0))
            amt = r[7] if stem in ("YA004BICY", "YA004BISY") else 0     # GBP Amount (column H), for the ledger walk
            try:
                amt = float(amt or 0)
            except (TypeError, ValueError):
                amt = 0.0
            got[why] = (c + 1, v + amt)
        else:
            keep.append(r)
            order.append(n)
    if not held:
        return {}
    if keep_all:
        lf = wb.create_sheet("Load first")
        lf.append([f"These lines are IN the file. Their product or account isn't in {label} yet: load it first, or the "
                   "line fails."])
        for r in held:
            lf.append(r)
        wb.save(path)
        return {f"in the file, to load first - {k}": v for k, v in got.items()}
    if lcol is not None:                             # each order's remaining lines: 1000, 2000 ...
        seq, last = 0, object()
        for r, o in zip(keep, order):
            seq = 1 if o != last else seq + 1
            last = o
            r[lcol] = seq * 1000 if isinstance(r[lcol], (int, float)) else str(seq * 1000)
    ws.delete_rows(first, ws.max_row - first + 1)
    for r in keep:
        ws.append(r)
    hb = wb["Held back"] if "Held back" in wb.sheetnames else wb.create_sheet("Held back")
    for r in held:
        hb.append(r)
    _renote(wb, stem, keep, held)
    wb.save(path)
    return got


def flag_not_made(path, sheet, first, cat):
    """Runbook 1f (James, 7 Dec: "NO WE DONT HOLD ANYTHING BACK ... WE GET THEM IMPORTED AND HIGHLIGHT THE ISSUES"): a
    works order on a product that isn't made (FGSL / RAWML: X3 makes works orders on FGML / PHANT) stays in the file
    and is listed on "Issues to fix". Returns how many."""
    wb = load_workbook(path)
    ws = wb[sheet]
    hits = []
    for i, row in enumerate(ws.iter_rows(min_row=first, values_only=True)):
        if not row or row[0] is None:
            continue
        c = cat(str(row[2] or "").strip())
        if c and c not in ("FGML", "PHANT"):
            hits.append([first + i, f"works order on a bought-in product ({c}) - loaded; Marc to make the product FGML "
                                    "(made here), or Production to close the works order"] + list(row))
    if hits:
        iss = wb["Issues to fix"] if "Issues to fix" in wb.sheetnames else wb.create_sheet("Issues to fix")
        if iss.max_row <= 1 and iss["A1"].value is None:
            iss.append(["Row on Data With Headings", "Issue (the order IS in the load)"])
        for h in hits:
            iss.append(h)
        wb.save(path)
    return len(hits)


def highlight_issues(path, sheet):
    """Runbook 1f (James, 7 Dec: "WE GET THEM IMPORTED AND HIGHLIGHT THE ISSUES BUT STILL THEY ARE VISIBLE"): every row
    listed on "Issues to fix" is in the load; colour it on the data sheet, as the last step before the load file is
    written (no step after the builders moves or removes rows under --load-all). Returns how many."""
    from openpyxl.styles import PatternFill
    wb = load_workbook(path)
    if "Issues to fix" not in wb.sheetnames:
        return 0
    ws, fill, n = wb[sheet], PatternFill("solid", fgColor="FFEB9C"), 0
    for r in wb["Issues to fix"].iter_rows(min_row=2, values_only=True):
        if r and isinstance(r[0], (int, float)):
            for c in ws[int(r[0])]:
                c.fill = fill
            n += 1
    wb.save(path)
    return n


def _renote(wb, stem, keep, held):
    """7 Dec: the Notes sheet's counts were written before these rows were held back, so it still said every row was
    in the load (SMR: 8,363 in, 0 held, while the data had 8,135). Put them right; the stock values too."""
    if "Notes" not in wb.sheetnames:
        return
    val = lambda rows: round(sum(float(r[9] or 0) * float(r[12] or 0) for r in rows), 2)
    for row in wb["Notes"].iter_rows(min_col=1, max_col=2):
        k, c = row[0].value, row[1]
        if k == "rows in the load":
            c.value = len(keep)
        elif k == "rows held back" and isinstance(c.value, (int, float)):
            c.value += len(held)
        elif stem == "YA004SMR" and k == "stock value in the load":
            c.value = val(keep)
        elif stem == "YA004SMR" and k == "stock value held back" and isinstance(c.value, (int, float)):
            c.value = round(c.value + val(held), 2)


def _first(folder, *patterns):
    for pat in patterns:
        hits = sorted(Path(folder).glob(pat)) if Path(folder).is_dir() else []
        if hits:
            return hits[0]
    return None


def locations(path):
    """Marc's X3 location list (xlsx or csv) -> rows [type, code] as map_bins.py reads them (loc.json). The sheet and
    columns are found by their contents: a column of location types (BARD, GDSIN, DESP, EXT, WH01) beside the code."""
    rows = []
    if str(path).lower().endswith(".csv"):
        with open(path, newline="", encoding="utf-8-sig") as f:
            sheets = [list(csv.reader(f))]
    else:
        wb = _open_xlsx(path)
        sheets = [[["" if v is None else str(v).strip() for v in r] for r in ws.iter_rows(values_only=True)]
                  for ws in wb.worksheets]
    # the type either side of the code: Marc's 22 Oct sheet had Type, Location; Sage X3's own export (7 Dec) has
    # Site, Location, Location Type
    for grid in sheets:
        for i in range(max((len(r) for r in grid), default=0) - 1):
            for t, c in ((i, i + 1), (i + 1, i)):
                got = [[r[t].upper(), r[c]] for r in grid if len(r) > i + 1 and r[t].upper() in LOC_TYPES and r[c]
                       and (r[t].upper(), r[c].upper()) not in STRAY_LOCATIONS]
                if len(got) > len(rows):
                    rows = got
    return rows


def _open_xlsx(path):
    """A workbook exported from Sage X3 (7 Dec, Locations.xlsx) carries a gradient fill openpyxl can't read
    ("Duplicate position"). Only the values are wanted, so on that error the fills are dropped and it's read again."""
    try:
        return load_workbook(path, read_only=True, data_only=True)
    except ValueError:
        import io
        import re
        import zipfile
        out = io.BytesIO()
        with zipfile.ZipFile(path) as zi, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zo:
            for n in zi.namelist():
                b = zi.read(n)
                if n == "xl/styles.xml":
                    b = re.sub(rb"<gradientFill.*?</gradientFill>", b"<patternFill/>", b, flags=re.S)
                zo.writestr(n, b)
        out.seek(0)
        return load_workbook(out, read_only=True, data_only=True)


def reference_inputs(run, work, a):
    """Everything the chain reads besides the extract, from <run>/ref - never the session's scratchpad. Returns the
    problems (empty = ready), each saying what to supply."""
    ref, problems = run / "ref", []
    tdir = work / "uploads_tmpl5"                                  # build_mapped_guides.py's SRC
    tdir.mkdir(parents=True, exist_ok=True)
    import zipfile
    for code in TRACK1:
        mine = _first(ref / "templates", f"{code}_guide.xlsx")
        if mine:
            shutil.copy(mine, tdir / mine.name)
        elif TEMPLATES_ZIP.exists():
            with zipfile.ZipFile(TEMPLATES_ZIP) as z:
                hit = next((n for n in z.namelist() if n.endswith(f"/{code}_guide.xlsx")), None)
                if hit:
                    (tdir / f"{code}_guide.xlsx").write_bytes(z.read(hit))
        if not (tdir / f"{code}_guide.xlsx").exists():
            problems.append(f"Acuity's {code}_guide.xlsx: put it in {ref / 'templates'}")
    (work / "loclist").mkdir(parents=True, exist_ok=True)
    loc = _first(ref, "loc.json")
    src = _first(ref, "*ocation*.xlsx", "*ocation*.csv")
    if loc:
        shutil.copy(loc, work / "loclist" / "loc.json")
    elif src:
        rows = locations(src)
        if len(rows) < 100:
            problems.append(f"{src.name}: only {len(rows)} X3 locations found (expected about 2,470: a type column "
                            "BARD / GDSIN / DESP / EXT / WH01 beside the location code)")
        else:
            (work / "loclist" / "loc.json").write_text(json.dumps({"xl/worksheets/sheet2.xml": [["Type", "Location"]] + rows}),
                                                       encoding="utf-8")
    elif _first(ref / "x3", "stock.csv", "stock.json"):
        # 3 Dec (James: "do we have the old stock bin locations?"): with no list from Marc, the X3 locations come from
        # the target's own stock (x3_api.py pull stock --env mig) - the locations Run 4 loaded stock into, from his
        # list. Bins matching none of them go to A001, listed, until his full list is in.
        st = _first(ref / "x3", "stock.csv", "stock.json")
        codes = set()
        if st.suffix.lower() == ".csv":
            with open(st, encoding="utf-8-sig", newline="") as fh:
                rd = csv.DictReader(fh)
                col = next((c for c in (rd.fieldnames or []) if c.lower() in ("location.code", "location_code", "location")), None)
                for r in rd if col else []:
                    if (r.get(col) or "").strip():
                        codes.add(r[col].strip().upper())
        else:
            data = json.load(open(st, encoding="utf-8"))
            for r in data if isinstance(data, list) else data.get("rows", []):
                c = ((r.get("location") or {}).get("code") if isinstance(r.get("location"), dict) else r.get("location")) or ""
                if c.strip():
                    codes.add(c.strip().upper())
        if len(codes) < 20:
            problems.append(f"{st.name}: only {len(codes)} X3 locations found in the target's stock - pull it before the reset")
        else:
            (work / "loclist" / "loc.json").write_text(json.dumps({"xl/worksheets/sheet2.xml": [["Type", "Location"]]
                                                                   + [["X3", c] for c in sorted(codes)]}), encoding="utf-8")
            a.loc_note = (f"X3 locations: {len(codes):,} taken from {a.target}'s own stock ({st.name}), not Marc's full "
                          "list - bins matching none of them go to A001 and are listed (map_bins)")
    elif getattr(a, "without_stock", False):
        # 3 Dec: the chain still runs (bins all go to A001), but YA004SMR is left out of the outputs below
        (work / "loclist" / "loc.json").write_text(json.dumps({"xl/worksheets/sheet2.xml": [["Type", "Location"],
                                                                                              ["WH01", "A001"]]}),
                                                   encoding="utf-8")
    else:
        problems.append(f"Marc's X3 location list (the 22 Oct spreadsheet, ~2,470 locations): put it in {ref} "
                        "with 'location' in its name - or build the other five files with --without-stock")
    bins = Path(a.bins) if a.bins else _first(ref, "bins_and_delivery*.txt", "bins*.txt", "bins*.rpt")
    if bins and bins.exists():
        shutil.copy(bins, work / "bins" / "out.txt")
    elif getattr(a, "without_stock", False):
        # 27 Dec: no stock file in this run, so its bins aren't needed (sales and works orders before 1 January)
        (work / "bins" / "out.txt").write_text("WH01\tA001\t0\t0\t0\t0\n", encoding="utf-8")
    else:
        problems.append(f"the output of sql/bins_and_delivery.sql (read-only): put it in {ref} as bins_and_delivery.txt")
    for name, attr, stem, not_ in (("customers", "customers", "YA004BPC", "YA004BPCDL"),
                                   ("suppliers", "suppliers", "YA004BPS", "YA004BPSC")):
        f = Path(getattr(a, attr)) if getattr(a, attr) else next(
            (p for p in sorted(ref.glob("*.txt")) if p.name.upper().startswith(stem)
             and not p.name.upper().startswith(not_)), None)
        if f and f.exists():
            setattr(a, attr, str(f))
        else:
            problems.append(f"the {name} load file loaded in Run 5 ({'YA004BPC' if name == 'customers' else 'YA004BPS'}"
                            f" .txt): put it in {ref}")
    for attr, f in (("bom", run / "out" / "YA00408BOM_boms_MAPPED.xlsx"), ("routes", run / "out" / "ZSDIROU2_routes_MAPPED.xlsx")):
        if not getattr(a, attr):
            setattr(a, attr, str(f))
        if not Path(getattr(a, attr)).exists():
            problems.append(f"{Path(getattr(a, attr)).name}: run rebuild/run.py on this run folder first")
    return problems


def references(run, work, bom_file, route_file):
    """The product, BOM and route lists the chain checks against, from this run's product build.
    The views write product codes with the old cleansing; the chain maps old -> X3 code through
    the 'V6' (old) and 'V7' (X3) lists, so those are generated row for row from the code map."""
    item, master, _, _, _ = load(run / "extract" / "extract_products.txt")
    code, _ = product_codes(sorted(set(item) | set(master)))
    products = {r[1]: list(r[:13]) for r in data_rows(run / "out" / "ZSDIITM_products_MAPPED.xlsx",
                                                     "Data with Headings", 4)}
    old_to_x3 = {}
    for raw, x3 in code.items():
        if x3 in products:
            old_to_x3.setdefault(old_clean(raw), x3)
    for x3 in products:                                  # a code already in X3 form maps to itself
        old_to_x3.setdefault(x3, x3)
    cell = lambda v: "" if v is None else (str(int(v)) if isinstance(v, float) and v.is_integer() else str(v))
    v6 = [[cell(v) for v in [products[x][0], old] + products[x][2:]] for old, x in sorted(old_to_x3.items())]
    v7 = [[cell(v) for v in products[x]] for _, x in sorted(old_to_x3.items())]
    for p in (work / "uploads_final" / "ZSDIITM_Cleansing.txt", work / "out_std6" / "ZSDIITM_load6_products.txt"):
        semi(p, v6)
    semi(work / "out_v7" / "ZSDIITM_load7_products.txt", v7)
    x3_to_old = {}
    for old, x in old_to_x3.items():
        x3_to_old.setdefault(x, []).append(old)
    parents = lambda f, sheet, first: sorted({o for r in data_rows(f, sheet, first) for o in x3_to_old.get(r[0], [r[0]])})
    semi(work / "out_std6" / "YA00408BOM_load6_loadable.txt", [[p] for p in parents(bom_file, "Data with Headings", 3)])
    semi(work / "out_std6" / "ZSDIROU2_load6_routes.txt", [[p] for p in parents(route_file, "ZSDROU2", 4)])
    return len(products), len(old_to_x3)


def barred_orders(g, listed="", keep=()):
    """2 Jan 2027: the Access sales orders that are barred (order TYPE SBAR), which Customer Services keep out of Sage X3.
    The status doesn't say: 225 of the first 608 had a blank one, and 14 orders with status B aren't barred. They come
    from the extract's SBAR grid; an extract taken before it had one needs --barred-list. No list stops the build."""
    if "SBAR" in g:
        bar = {r[0].strip() for r in g["SBAR"]}
    elif listed:
        bar = set(Path(listed).read_text(encoding="utf-8").split())
    else:
        raise SystemExit("STOP: this extract doesn't say which sales orders are barred (no SBAR grid). Use the current "
                         "extract_transactions.sql, or give --barred-list, one Access order number per line")
    n = dict(GRIDS)["SOH"]
    there = {r[n].strip() for r in g["SOH"]}
    odd = ([] if "SBAR" in g else sorted(bar - there)) + sorted(set(keep) - bar)      # a list from a file can be out of date
    if odd:
        raise SystemExit(f"STOP: barred orders not in the extract, or --keep-barred orders that aren't barred: {odd[:10]}")
    return sorted((bar & there) - set(keep))


def give_code(g, acc, sage):
    """Put a new Sage X3 code on every row of an Access account. The row's own Access code decides (the reference column
    after the template's), not the code it carries: two Access accounts can share one Sage X3 code (EBA500, 28 Dec).
    Rows that had no code come off the extract's own "no Sage account" count, so what's left there is still uncoded."""
    hits = {}
    for k, what, ref, cols in (("SOH", "Sales order", dict(GRIDS)["SOH"] + 1, (3,)),
                               ("POH", "Purchase order", dict(GRIDS)["POH"] + 1, (3,)),
                               ("BICX", "Customer item", -1, (2, 9)), ("BISX", "Supplier item", -1, (2, 10))):
        for r in g.get(k, []):
            if r[ref].strip() == acc:
                if r[cols[0]].strip() == acc:
                    for chk in g.get("CHECK", []):
                        if chk[0].startswith(k + " ") and "no Sage account" in chk[0]:
                            chk[1] = str(int(chk[1]) - 1)
                for c in cols:
                    r[c] = sage
                hits[what] = hits.get(what, 0) + 1
    return hits


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run_dir")
    ap.add_argument("--stock-date", default="20261031", help="SMR Posted Date (Run 3: 20261031; go-live 20261231)")
    ap.add_argument("--fix-credit-notes", action="store_true",
                    help="the extract was made with the views before 3 Dec: put credit notes' type right (MCRN, not MINV)")
    ap.add_argument("--without-stock", action="store_true",
                    help="build the other five files when Marc's X3 location list isn't here yet: YA004SMR is not built "
                         "(its bins can't be mapped) and the run summary says so. Re-run with the list for stock (3 Dec)")
    ap.add_argument("--orders-only", action="store_true",
                    help="27 Dec: sales orders and works orders only, from a fresh extract_transactions.txt, checked against the "
                         "product, BOM and route set already sent (the run folder's out/). No other extract is taken again")
    ap.add_argument("--master-sent", action="store_true",
                    help="28 Dec: the products, BOMs, routes and costs are the set Acuity already has (1 January: stock, "
                         "purchase orders and the ledgers only), so only the transaction files must come from one extract")
    ap.add_argument("--leave-out-order", action="append", default=[], metavar="ACCESS_ORDER",
                    help="an Access sales order SDI has decided isn't loaded, e.g. a reporting entry (28 Dec)")
    ap.add_argument("--barred-list", default="", metavar="FILE",
                    help="the barred (type SBAR) Access sales orders, one per line, for an extract with no SBAR grid (before 2 Jan)")
    ap.add_argument("--keep-barred", action="append", default=[], metavar="ACCESS_ORDER",
                    help="a barred sales order Customer Services want in Sage X3 all the same (2 Jan)")
    ap.add_argument("--leave-out-line", action="append", default=[], metavar="ACCESS_ORDER/LINE",
                    help="one line of an Access sales order SDI has decided isn't loaded, e.g. VAT keyed as a line (1 Jan)")
    ap.add_argument("--account-code", action="append", default=[], metavar="ACCESS=SAGE",
                    help="the Sage X3 code of a customer or supplier not in the cross-reference when the extract was taken "
                         "(28 Dec; suppliers 30 Dec)")
    ap.add_argument("--accounting-date", help="BICY / BISY Accounting Date (column F). Default: the extract's "
                    "'as at' date (James, 12 Nov) - go-live 20261231")
    ap.add_argument("--zero-at-standard", action="store_true",
                    help="stock: a raw-material / bought-in line at £0 takes the go-live standard (off, 21 Dec)")
    ap.add_argument("--company", default="C01")
    # 2 Dec: defaults come from the run folder (<run>/ref and <run>/out), not the session's scratchpad (lost 19 Nov)
    ap.add_argument("--customers", default="", help="default: <run>/ref/YA004BPC*.txt (the Run 5 file)")
    ap.add_argument("--suppliers", default="", help="default: <run>/ref/YA004BPS*.txt (the Run 5 file)")
    ap.add_argument("--bom", default="", help="default: <run>/out/YA00408BOM_boms_MAPPED.xlsx (this run's build)")
    ap.add_argument("--routes", default="", help="default: <run>/out/ZSDIROU2_routes_MAPPED.xlsx (this run's build)")
    ap.add_argument("--bins", default="", help="bins_and_delivery.sql output; default <run>/ref/bins_and_delivery.txt")
    ap.add_argument("--previous", default="", help="the set to compare with (default: <run>/ref/previous if there)")
    ap.add_argument("--stock-all", action="store_true",
                    help="hold no opening stock back (James, 7 Dec): PHANT lots go on their S copies (<run>/out/"
                         "phant_s_codes.csv) and lots whose product the target doesn't hold yet stay in the file, listed "
                         "on 'Load first' - the products to load before the stock")
    ap.add_argument("--load-all", action="store_true",
                    help="hold nothing back for want of master data (James, 7 Dec): --stock-all for the stock, and PHANT "
                         "parts' order lines and works orders on their S codes (new S codes where needed, in "
                         "out/phant_s_codes_new.csv); every line whose product the target doesn't hold stays in, listed "
                         "on 'Load first'. top_up.py --consolidated then builds the master data to load before")
    ap.add_argument("--hold-phant", action="store_true",
                    help="hold back lines on PHANT products (off: James, 5 Nov - Ethan's fixes only)")
    ap.add_argument("--x3-lists", default="", help="the target X3's own products / customers / suppliers (.json or .csv "
                    "from x3_api.py pull); default <run>/ref/x3 if there. Rows naming anything not in them are held back")
    ap.add_argument("--target", default="SDI Mig", help="the X3 the files are for, as named in the held-back reasons")
    ap.add_argument("--order-floor", default="20240101",
                    help="an order date before this is outside X3's calendar (Ethan, 11 Nov) ...")
    ap.add_argument("--order-to", default="20260101", help="... and becomes this")
    ap.add_argument("--required-date", default=(dt.date.today() + dt.timedelta(days=1)).strftime("%Y%m%d"),
                    help="a past required date on POH / SOHPJ becomes this (X3 needs it in the future; default tomorrow)")
    ap.add_argument("--legacy-views", help="test only: an old views_v2 output (positional grids)")
    ap.add_argument("--legacy-wor", help="test only: an old works_orders_extract output")
    ap.add_argument("--extra", help="test only: the 27 Oct new-accounts export")
    a = ap.parse_args()
    a.without_stock = a.without_stock or a.orders_only
    run = Path(a.run_dir)
    work, out = run / "work", run / "out"
    if work.exists():
        shutil.rmtree(work)
    for d in ("run1", "wor", "bins", "out_mapped", "out_sheets", "out_mfg", "out_v7", "out_std6", "uploads_final"):
        (work / d).mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)

    # ---- the extract, in the layout the chain reads -----------------------------------------
    summary = []
    if a.legacy_views:
        shutil.copy(a.legacy_views, work / "run1" / "out.txt")
        shutil.copy(a.legacy_wor, work / "wor" / "out.txt")
        summary.append(f"Test run on old extracts: {a.legacy_views}, {a.legacy_wor}")
    else:
        g, _ = read_grids(run / "extract" / "extract_transactions.txt")
        missing = [k for k, _ in GRIDS + [("WOR", 25), ("CHECK", 0)] if k not in g]
        if missing:
            raise SystemExit(f"extract_transactions.txt: no {missing} grid - was the whole script saved?")
        for k, n in GRIDS:
            widths = Counter(len(r) for r in g[k])
            if min(widths) < n or len(widths) > 1:
                raise SystemExit(f"{k}: rows of {dict(widths)} columns, the chain expects {n} - has the view changed?")
        # the views add reference columns (Access codes, document type) after the template's columns:
        # the chain takes the first n, as it did with the 27 Oct new-accounts export (checked 4 Nov)
        if a.fix_credit_notes:
            # 8 Dec: never on an extract made after the 3 Dec views - it would flip correct credit notes back
            asat_ = next((r[1].strip() for r in g.get("CHECK", []) if len(r) > 1 and r[0].strip() == "as at"), "")
            if asat_[:10] >= "2026-12-04":
                raise SystemExit(f"STOP: --fix-credit-notes is only for extracts made with the views before 3 Dec; this "
                                 f"extract is {asat_[:16]} - run without it")
            # 3 Dec: an extract made with the views before 3 Dec typed credit notes the wrong way round (the 17 Nov
            # rule "CRN > 0 -> MINV"; Access holds credit notes positive). Each row still carries Access's own type
            # (BICX column 25, BISX column 26 of the grid), so the type is put right here: a CRN typed MINV was a
            # normal credit note (MCRN); a CRN typed MCRN was a negative one, i.e. a debit (MINV).
            swapped = 0
            for k, col in (("BICX", 24), ("BISX", 25)):
                for r in g.get(k, []):
                    if len(r) > col and r[col].strip().upper() == "CRN" and r[0] in ("MINV", "MCRN"):
                        r[0] = "MCRN" if r[0] == "MINV" else "MINV"
                        swapped += 1
            summary.append(f"Credit notes re-typed (--fix-credit-notes, extract made with the pre-3 Dec views): {swapped}")
        # 28 Dec: an account opened too late for the cross-reference (add_open_accounts_to_xref.sql not run before the
        # extract) has its Access code on its lines; --account-code gives it the Sage X3 code that script will.
        # 30 Dec: suppliers as well as customers, on the orders and the ledgers
        for pair in a.account_code:
            acc, _, sage = pair.partition("=")
            hits = give_code(g, acc, sage) if sage else {}
            if not hits:
                raise SystemExit(f"STOP: --account-code {pair}: nothing in the extract is on that Access account")
            summary += [f"{what} lines on Access account {acc}, given its new code {sage}: {n}" for what, n in hits.items()]
        # 28 Dec (James): an Access order that isn't a sale (a reporting entry on SDI's own account) stays out of the load.
        # Whole orders only, named one by one; the rules gate and order_layout.py read the line below and account for it
        for no in dict.fromkeys(a.leave_out_order + barred_orders(g, a.barred_list, a.keep_barred)):
            n = dict(GRIDS)["SOH"]
            hit = [r for r in g["SOH"] if len(r) > n and r[n].strip() == no]
            if not hit:
                raise SystemExit(f"STOP: --leave-out-order {no}: no such sales order in the extract")
            g["SOH"] = [r for r in g["SOH"] if not (len(r) > n and r[n].strip() == no)]
            summary.append(f"Sales order left out by decision, {no}: {len(hit)}")
        # 1 Jan 2027: one line, not the order - Sage X3 works VAT out from the tax rule, so a VAT line would charge it twice
        for pair in a.leave_out_line:
            n, (no, _, ln) = dict(GRIDS)["SOH"], pair.partition("/")
            order = [r for r in g["SOH"] if len(r) > n and r[n].strip() == no]
            hit = [r for r in order if r[13].strip() == ln]
            if len(hit) != 1 or len(order) < 2:
                raise SystemExit(f"STOP: --leave-out-line {pair}: {len(hit)} such lines, on an order of {len(order)}")
            g["SOH"] = [r for r in g["SOH"] if r is not hit[0]]
            summary.append(f"Sales order line left out by decision, {pair}: 1")
        # 7 Dec: the extract's SELECT had no ORDER BY, so an Access order's lines came back scattered (1,008 sales
        # orders in 3,004 runs, 262 purchase orders in 591) and the build's "line 1000 starts an order" put lines
        # under the wrong order - in the 3 Dec files too. Sort by the Access order number (the first REF_ column,
        # just after the template's columns) and line here, while it's still on the row.
        for k, ln in (("SOH", 13), ("POH", 6)):
            n = dict(GRIDS)[k]
            if g[k] and len(g[k][0]) > n:
                g[k].sort(key=lambda r: (r[n].strip(), float(r[ln] or 0)))
                # 24 Dec (SCRUM-392): the Access order number travels in the blank 'Order no'; order_layout.py puts it in
                # Acuity's YA031MIGREF column as the files are written for them
                for r in g[k]:
                    r[{"SOH": 2, "POH": 1}[k]] = r[n].strip()
        blocks = [["X\t0"]] * 6 + [["\t".join(r[:n]) for r in g[k]] for k, n in GRIDS]
        n_accounts = {r[0]: r[1] for r in g["CHECK"]}
        if n_accounts.get("new customer accounts in the cross-reference") == "0":
            raise SystemExit("STOP: the cross-reference has none of the 86 / 83 new accounts - run "
                             "add_new_accounts_to_xref.sql (it must end AFTER COMMIT 86 / 83 / 0) and re-extract")
        (work / "run1" / "out.txt").write_text("\n\n".join("\n".join(b) for b in blocks) + "\n", encoding="utf-8")
        (work / "wor" / "out.txt").write_text("\n".join("\t".join(r) for r in g["WOR"]) + "\n", encoding="utf-8")
        summary.append("## Extract checks\n")
        summary += [f"- {r[0]}: **{r[1]}**" for r in g["CHECK"]]
        summary.append("\n## Control totals (for the reconciliation)\n")
        summary += [f"- {r[0]}: {r[1]}" + (f", GBP {r[2]}" if len(r) > 2 and r[2] not in ("", "NULL") else "")
                    for r in g.get("TOTALS", [])]
        if g.get("DROPPED"):     # 3 Dec: each dropped row, grouped by account, for the reconciliation walk
            by = {}
            for r in g["DROPPED"]:
                k = (r[0], r[1]) if len(r) > 1 else (r[0], "")
                n, v = by.get(k, (0, 0.0))
                try:
                    v += float(r[5]) if len(r) > 5 and r[5] not in ("", "NULL") else 0.0
                except ValueError:
                    pass
                by[k] = (n + 1, v)
            summary.append("\n## Dropped in the extract (no Sage account), by Access account\n")
            summary.append("| What | Access account | Rows | Amount / qty (as held in Access) |")
            summary.append("|---|---|---|---|")
            summary += [f"| {k[0]} | {k[1]} | {n:,} | {v:,.2f} |" for k, (n, v) in sorted(by.items())]
        # 7 Dec (rule 1f): a row with no Sage account (now in the extract on its Access code) or with a blank part /
        # account code (not in the extract) - every count must be 0; nothing is left out on purpose any more
        bad = [r for r in g["CHECK"] if any(w in r[0] for w in ("dropped", "no Sage account", "not in the extract"))
               and r[1] not in ("0", "")]
        if bad:
            summary.append("\n**STOP check: rows without a Sage account or a code - " + "; ".join(f"{r[0]} {r[1]}" for r in bad)
                           + ". Every one must be 0 (runbook 1f, section 9): code the accounts "
                           "(add_open_accounts_to_xref.sql) and re-extract.**")
    xdir = Path(a.x3_lists) if a.x3_lists else run / "ref" / "x3"
    lists = x3_lists(xdir) if xdir.is_dir() else {}
    # 2 Dec: the chain reads only the account codes (column B) from the Run 5 BPC / BPS load files. With the target's own
    # lists, those codes stand in when the Run 5 files aren't supplied - they are what the target really holds.
    for attr, kind, stem in (("customers", "customers", "BPC"), ("suppliers", "suppliers", "BPS")):
        have = getattr(a, attr) or next((x for x in sorted((run / "ref").glob("*.txt")) if x.name.upper().startswith("YA004" + stem)
                                         and not x.name.upper().startswith("YA004" + stem + ("DL" if stem == "BPC" else "C"))), None)
        if not have and kind in lists:
            f = work / "x3ref" / f"{stem.lower()}_from_target.txt"
            semi(f, [[stem, c] for c in sorted(lists[kind])])
            setattr(a, attr, str(f))
            summary.append(f"{kind.capitalize()}: {len(lists[kind]):,} codes from {a.target}'s own list (no Run 5 {stem} file given)")
    problems = reference_inputs(run, work, a)
    if getattr(a, "loc_note", ""):
        summary.append(a.loc_note)
    if problems:
        raise SystemExit("STOP - not everything the opening transactions need is here:\n  - " + "\n  - ".join(problems))
    if not a.previous and (run / "ref" / "previous").is_dir():
        a.previous = str(run / "ref" / "previous")
    n_products, n_codes = references(run, work, Path(a.bom), Path(a.routes))

    # ---- the chain ------------------------------------------------------------------------------
    if not a.accounting_date:
        if a.legacy_views:
            raise SystemExit("--accounting-date is needed with --legacy-views")
        asat = [r for r in g["CHECK"] if len(r) > 1 and r[0].strip() == "as at"]
        if not asat:
            raise SystemExit("extract_transactions.txt: no 'as at' line - give --accounting-date")
        a.accounting_date = asat[0][1].strip()[:10].replace("-", "")
    summary.append(f"Accounting date (BICY / BISY column F): {a.accounting_date}")
    if a.stock_date:
        summary.append(f"Stock posted date (SMR column D): {a.stock_date}")
    as_at = next((r[1].strip()[:16] for r in g.get("CHECK", []) if len(r) > 1 and r[0].strip() == "as at"), "") \
        if not a.legacy_views else ""
    env = dict(os.environ, MIG_BASE=str(work), STOCK_DATE=a.stock_date, COMPANY=a.company,
               ACCOUNTING_DATE=a.accounting_date, EXTRACT_AS_AT=as_at,
               CUSTOMER_FILE=a.customers, SUPPLIER_FILE=a.suppliers)
    env.pop("OUT_DIR", None)
    if a.load_all:                     # runbook 1f (James, 7 Dec): every builder in the chain keeps every row
        env["LOAD_ALL"] = "1"
    if a.extra:
        env["EXTRA_EXPORT"] = a.extra
    with open(work / "chain.log", "w") as log:
        for step in CHAIN:
            log.write(f"\n===== {step}\n")
            log.flush()
            r = subprocess.run([sys.executable, str(HERE / step)], env=env, stdout=log, stderr=subprocess.STDOUT)
            if r.returncode:
                raise SystemExit(f"{step} failed - see {work / 'chain.log'}")

    # ---- the six files, with their load files -------------------------------------------------
    summary.append(f"\n## Files (products from {run / 'out'}: {n_products:,} products, {n_codes:,} codes mapped)\n")
    summary.append("| File | Rows | Held back | Why held back |")
    summary.append("|---|---|---|---|")
    # with the target's own lists, PHANT is judged by its categories (in check_x3 below), not this run's build
    cats = ({r[1]: r[0] for r in data_rows(run / "out" / "ZSDIITM_products_MAPPED.xlsx", "Data with Headings", 4)}
            if a.hold_phant and "products" not in lists else {})
    applied, checked = [], []
    s_all, new_s = None, {}
    if a.without_stock and not a.orders_only:
        summary.append("\n**YA004SMR (opening stock) NOT BUILT: Marc's X3 location list isn't in this run, so the bins can't be "
                       "mapped. Re-run with the list in <run>/ref for the stock file. The other five files are complete.**\n")
    for rel, sheet, first in OUTPUTS:
        if a.without_stock and "YA004SMR" in rel:
            continue
        if a.orders_only and not any(k in rel for k in ("YA004SOHPJ", "YA004MFG")):
            continue
        src = work / rel
        dst = out / src.name
        shutil.copy(src, dst)
        if "YA004SMR" in rel and (run / "ref" / "stock_values.csv").exists():   # 15 Dec: Simon's zero-value decisions
            n_p, n_z, n_l, n_x = apply_stock_values(dst, sheet, first, run / "ref" / "stock_values.csv")
            applied.append(f"- {dst.name}: stock lots at £0 in Access - {n_p:,} priced and {n_z:,} kept at £0 as decided "
                           f"(ref/stock_values.csv); {n_l:,} still undecided" + (f"; {n_x:,} decisions match no lot in this "
                           "extract (sold or moved since)" if n_x else ""))
        if "YA004SMR" in rel:                        # 18 Dec (James Ryan, mandated): every line at his cost field
            cost_xlsx = run / "out" / "YITC_product_costs_MAPPED.xlsx"
            if not cost_xlsx.exists():
                raise SystemExit(f"STOP (James Ryan's cost): {cost_xlsx} is missing - build the master data "
                                 "(rebuild/run.py) in this run first; stock is valued at Access's standard "
                                 "material/purchase cost from it.")
            n_s, v_b, v_a, n_none = standard_material_price(dst, sheet, first, cost_xlsx)
            applied.append(f"- {dst.name}: {n_s:,} stock lines valued at Access's standard material/purchase cost "
                           f"(James Ryan, 18 Dec): GBP {v_b:,.2f} at lot price -> GBP {v_a:,.2f}; {n_none:,} lines "
                           "have no value in that field and keep their lot price")
        if "YA004SMR" in rel:                        # 18 Dec (SCRUM-414): made lines at the go-live standard
            gset = run / "ref" / "golive_set"
            if not gset.is_dir():
                raise SystemExit(f"STOP (SCRUM-414): {gset} is missing - copy the go-live master data set Acuity loads "
                                 "(its ZSDIITM*.txt and YITC*.txt) there; Sage X3 posts made stock at that standard, so "
                                 "the stock file must carry the same price or the take-on and the posting differ.")
            n_g, g_b, g_a, g_m, (z_n, z_v) = golive_standard_price(dst, sheet, first, gset, a.zero_at_standard)
            applied.append(f"- {dst.name}: {n_g:,} made-product (FGML) stock lines priced at the go-live standard "
                           f"(material + labour), as Sage X3 will post them: GBP {g_b:,.2f} -> GBP {g_a:,.2f}"
                           + (f"; {g_m:,} FGML lines have no standard in the set - CHECK" if g_m else "")
                           + (f"; {z_n:,} raw-material / bought-in lines at £0 given the set's standard "
                              f"(GBP {z_v:,.2f}), the figure Sage X3 would fall back to" if a.zero_at_standard else
                              "; raw-material / bought-in lines at £0 stay at £0 (--zero-at-standard is off)"))
        if "YA004SMR" in rel:            # customer-owned: James Ryan's value in Access, else £0 (17 / 21 Dec), every run
            co_csv = run / "out" / "customer_owned.csv"
            if not co_csv.exists():
                raise SystemExit(f"STOP (SCRUM-427): {co_csv} is missing - build the master data (rebuild/run.py) in this "
                                 "run first; it lists the customer-owned products.")
            n_cv, v_cv, n_co, v_co = customer_owned_price(dst, sheet, first, co_csv, run / "ref" / "golive_set")
            applied.append(f"- {dst.name}: customer-owned lots: {n_cv:,} at James Ryan's value in Access (GBP {v_cv:,.2f}), "
                           f"{n_co:,} at £0 (GBP {v_co:,.2f} of lot value off the take-on; out/customer_owned.csv)")
        stock_all = (a.stock_all or a.load_all) and "YA004SMR" in rel
        order_stem = next((k for k in ORDER_S_COLS if k in rel), None) if a.load_all else None
        if order_stem:
            if s_all is None:
                s_file = run / "out" / "phant_s_codes.csv"
                s_all = ({r["PHANT product"]: r["S copy"] for r in csv.DictReader(open(s_file, encoding="utf-8-sig"))}
                         if s_file.exists() else {})
            tp = lists.get("products") if lists else None
            cat_of = ((lambda c: tp.get(c) or prod_cats(run).get(c)) if isinstance(tp, dict)  # 8 Dec: new products: the build's category
                      else (lambda c: cats.get(c) or prod_cats(run).get(c)))
            if a.orders_only:      # 28 Dec: these orders load after this run's own product file, so its category wins (a
                cat_of = lambda c: prod_cats(run).get(c) or (tp.get(c) if isinstance(tp, dict) else None)   # customer-owned part SDI Mig held as PHANT)
            known = set(prod_cats(run)) | (set(tp) if isinstance(tp, dict) else set())
            n_o = orders_on_s_copies(dst, sheet, first, order_stem, s_all, lambda c: cat_of(c) == "PHANT", new_s, known,
                                     set(prod_cats(run)))
            applied.append(f"- {dst.name}: {n_o:,} lines on PHANT parts put on their S codes; nothing held back for "
                           "want of master data (--load-all)")
        if stock_all:
            s_file = run / "out" / "phant_s_codes.csv"
            s_map = ({r["PHANT product"]: r["S copy"] for r in csv.DictReader(open(s_file, encoding="utf-8-sig"))}
                     if s_file.exists() else {})
            tp = lists.get("products") if lists else None
            cat_of = ((lambda c: tp.get(c) or prod_cats(run).get(c)) if isinstance(tp, dict)  # 8 Dec: new products: the build's category
                      else (lambda c: cats.get(c) or prod_cats(run).get(c)))
            n_s, v_s = stock_on_s_copies(dst, sheet, first, s_map, lambda c: cat_of(c) == "PHANT")
            applied.append(f"- {dst.name}: {n_s:,} PHANT lots (GBP {v_s:,.2f}) put on their S copies "
                           f"({len(s_map):,} S copies in {s_file.name}); nothing held back (--stock-all)")
            # 28 Dec: a lot moved to its S copy is now a made product (FGML), so it takes that product's standard, labour
            # included; it was priced under its PHANT code, at material only (207 lots, GBP 44,406 too low in the rehearsal)
            gset = run / "ref" / "golive_set"
            golive_standard_price(dst, sheet, first, gset)
            off = not_at_standard(dst, sheet, first, gset)
            if off:
                raise SystemExit(f"STOP (SCRUM-414): {len(off):,} made-product stock lines aren't at the go-live standard, "
                                 "so Sage X3 would post a different value: " + ", ".join(off[:8]))
            applied.append(f"- {dst.name}: every made-product (FGML) line checked: at the go-live standard, S copies included")
        h, d = x3_rules(dst, sheet, first, {} if stock_all else cats, a.required_date, a.order_floor, a.order_to)
        if h or d:
            applied.append(f"- {dst.name}: {h:,} lines held back on PHANT products; {d:,} past dates set to {a.required_date}")
        for why, (c, v) in x3_check(dst, sheet, first, lists, a.target, a.hold_phant,
                                     keep_all=stock_all or bool(order_stem) or a.load_all).items():
            checked.append(f"- {dst.name}: {c:,} " + (why if why.startswith("in the file") else f"held back - {why}")
                           + (f" (GBP {v:,.2f})" if v else ""))
        if a.load_all and order_stem == "YA004MFG":
            made_s = set(s_all.values()) | set(new_s.values())
            n_nm = flag_not_made(dst, sheet, first, lambda c: "FGML" if c in made_s else cat_of(c))
            if n_nm:
                applied.append(f"- {dst.name}: {n_nm:,} works orders on bought-in products - IN the file, on 'Issues to fix'")
        n_iss = highlight_issues(dst, sheet)
        txt, n, _ = write_load(dst, sheet, first)
        wb = load_workbook(dst, read_only=True)
        held = []
        if "Held back" in wb.sheetnames:
            held = [r for r in wb["Held back"].iter_rows(min_row=2, values_only=True) if r and any(r)]
        reasons = Counter(str([v for v in r if v not in (None, "")][-1])[:60] for r in held)
        summary.append(f"| {dst.name} | {n:,} | {len(held):,} | " + "; ".join(f"{k} {v}" for k, v in reasons.most_common(3))
                       + (f" (in the load with an issue, highlighted: {n_iss:,})" if n_iss else "") + " |")
    if a.load_all:
        with open(out / "phant_s_codes_new.csv", "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(["PHANT product", "S copy"])
            w.writerows(sorted(new_s.items()))
        applied.append(f"- {len(new_s):,} new S codes for PHANT parts on orders / works orders only "
                       "(phant_s_codes_new.csv) - top_up.py --consolidated builds their product, cost, BOM and route")
    if applied:
        summary.append("\n## Ethan's Run 3 rules (5 Nov)\n")
        summary += applied
    summary.append(f"\n## Checked against {a.target}'s own lists\n")
    if lists:
        summary.append("- From " + str(xdir) + ": " + ", ".join(f"{k} {len(v):,}" for k, v in lists.items())
                       + ("" if len(lists) == 3 else " - not checked: " + ", ".join(k for k in X3_KEYS if k not in lists)))
        summary += checked or ["- Every row names a product / account the target holds."]
    else:
        summary.append(f"- **Not checked**: no lists in {xdir}. Rows naming a product, customer or supplier the target "
                       "doesn't hold will be rejected by the import.")
    (out / "RUN_SUMMARY.md").write_text("# Opening transactions - run summary\n\n" + "\n".join(summary) + "\n",
                                        encoding="utf-8")
    print("\n".join(summary))
    # 7 Dec (James: "we know to run this for every extract"): every build is checked against the runbook's rules;
    # RULES_CHECK.md goes in <out>. A failing build is not for hand-over - hand-over zips come only from rules_gate.py
    # 8 Dec (runbook 1e / 1f): records for the accounts these files name that the target doesn't hold, to load first
    import build_accounts_load_first
    acc = build_accounts_load_first.build(run)
    summary.append(f"\n## Accounts to load first\n\n- {acc['customers']} customers ({acc['customer_addresses']} address "
                   f"rows) and {acc['suppliers']} suppliers the files name that {a.target or 'the target'} doesn't hold - "
                   f"{', '.join(acc['files']) or 'none needed'}"
                   + (f"\n- NOT BUILT (no details in the extract): {acc['missing']}" if acc["missing"] else ""))
    (out / "RUN_SUMMARY.md").write_text("# Opening transactions - run summary\n\n" + "\n".join(summary) + "\n",
                                        encoding="utf-8")
    import rules_gate
    gate_rc = rules_gate.main([str(out), "--run", str(run), "--stock-date", a.stock_date or "",
                               "--required-date", a.required_date, "--extract", as_at[:16],
                               "--accounting-date", a.accounting_date,
                               "--before-fix-first"] + (["--orders-only"] if a.orders_only else [])
                            + (["--master-sent"] if a.master_sent else []))   # 10 Dec: refused rows move at regenerate step 3b
    if a.previous:
        sys.path.insert(0, str(HERE.parent / "rebuild"))
        import changes
        print()
        changes.main(a.previous, out)
    if gate_rc:
        raise SystemExit("The build FAILED the rules gate - see RULES_CHECK.md in the out folder. Not for hand-over.")


if __name__ == "__main__":
    main()
