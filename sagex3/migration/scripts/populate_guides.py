"""Fill the five mapped guides with the real data and write a load file for each.

Source: the five export grids from views_v2.sql (run1/out.txt), checked against the
V6 item file and the customer and supplier loads. Rows that X3 would reject are not
put in the load: they go on a 'Held back' sheet with the reason, so the load itself
should go in clean.

Fixes applied on the way through, each one counted on the Notes sheet:
  * blank descriptions filled from the item file (ITMDES1, then ITMDES3, then ITMDES2)
  * units that are not EA - 'EACH', '100', 'M' - set to EA, since every item in the
    load has EA as its stock unit and X3 rejects a unit the item does not have
  * semicolons inside a value replaced, so the .txt cannot split a field
  * Ethan's character rule (Import Notes, 23 Oct): X3 takes letters, numbers, - _ and .
    in text. & becomes AND, / becomes -, accents lose the accent, the rest goes.
    References (document numbers, supplier lots) also lose their spaces
  * SOH ship and requested delivery dates before 2025 moved to the accounting date -
    Ethan's log shows the 2024 dates rejected
  * SOH written as YA004SOHPJ: Dim Code D02 and Dimension P00003 added between Header
    text and Line
  * SMR Description (VCRDES, column E) carries the product code - it is the product key on
    each line (James, 28 Oct). It was "OPENING STOCK" on every line
  * SMR Posted Date (IPTDAT, column D) is the day the stock is loaded, STOCK_DATE (28 Oct),
    not the accounting date
"""
import csv
import json
import os
import re
import unicodedata
from collections import Counter

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

BASE = os.environ.get("MIG_BASE", "/tmp/claude-0/-home-user-ClaudeVision/e9ffe9d9-c7dd-5e34-8a16-6cb3c65dadea/scratchpad")   # run_transactions.py sets a fresh folder per run
OUT = os.environ.get("OUT_DIR", f"{BASE}/out_mapped")
LOADS = f"{OUT}/load_files"
os.makedirs(LOADS, exist_ok=True)
HF = Font(name="Arial", bold=True, size=10, color="FFFFFF")
HFILL = PatternFill("solid", fgColor="C00000")
ISSUE_FILL = PatternFill("solid", fgColor="FFEB9C")          # a row with an issue, in the load (1f)
BF = Font(name="Arial", size=10)
BOLD = Font(name="Arial", bold=True, size=10)


def read_semi(p):
    with open(p, newline="", encoding="cp850", errors="replace") as f:
        return [r for r in csv.reader(f, delimiter=";") if r and r[0].strip()]


# --- the export grids -------------------------------------------------------
# EXTRA: an export of rows to add to the same files (export_new_accounts_orders_invoices.sql,
# four grids: SOH, POH, BICX, BISX). Its rows are cut to the columns of the original export
# (the views also return REF_ columns) and go through exactly the same rules.
EXTRA = os.environ.get("EXTRA_EXPORT")
# 7 Dec (James: "WE DONT HOLD ANYTHING BACK ... WE GET THEM IMPORTED AND HIGHLIGHT THE ISSUES BUT STILL THEY ARE
# VISIBLE"; runbook 1f). run_transactions.py --load-all sets it: every row stays in the load; a row with an issue
# is listed on "Issues to fix" with its row on the data sheet, and highlighted there.
LOAD_ALL = os.environ.get("LOAD_ALL") == "1"
CUSTOMER_FILE = os.environ.get("CUSTOMER_FILE", f"{BASE}/upl2/bpc.txt")
SUPPLIER_FILE = os.environ.get("SUPPLIER_FILE", f"{BASE}/upl2/bps.txt")
blocks, cur = [], []
for line in open(f"{BASE}/run1/out.txt", encoding="utf-8", errors="replace").read().split("\n"):
    if line.strip() == "":
        if cur:
            blocks.append(cur)
            cur = []
    else:
        cur.append(line)
if cur:
    blocks.append(cur)
DATA = {
    "YA004SOH": [r.split("\t") for r in blocks[6]],
    "YA004POH": [r.split("\t") for r in blocks[7]],
    "YA004SMR": [r.split("\t") for r in blocks[8]],
    "YA004BICX": [r.split("\t") for r in blocks[9]],
    "YA004BISX": [r.split("\t") for r in blocks[10]],
}
if EXTRA:
    extra = [[l.split("\t") for l in b.strip("\n").splitlines()]
             for b in open(EXTRA, encoding="utf-8", errors="replace").read().replace("\r\n", "\n").split("\n\n")
             if b.strip()]
    for name, rows in zip(("YA004SOH", "YA004POH", "YA004BICX", "YA004BISX"), extra):
        width = len(DATA[name][0])
        assert all(len(r) >= width for r in rows), name
        DATA[name] += [r[:width] for r in rows]

# --- what the rows have to agree with --------------------------------------
items = {}
groups = {}             # 9 Dec (CSQ-51): product -> its group (description 2), where description 1 is now the name
for r in read_semi(f"{BASE}/uploads_final/ZSDIITM_Cleansing.txt"):
    code = r[1].strip().upper()
    d = next((x.strip() for x in (r[2], r[4], r[3]) if x.strip()), "")
    items.setdefault(code, d[:30])
    # 28 Dec: descriptions 2 and 3 - since 14 Dec a name can run on into 2, and the group then sits in 3
    groups.setdefault(code, {" ".join(x.upper().split()) for x in r[3:5]} - {"", " ".join(r[2].upper().split())})
customers = {r[1].strip() for r in read_semi(CUSTOMER_FILE)}
suppliers = {r[1].strip() for r in read_semi(SUPPLIER_FILE)}

# template layout: header rows, columns that are numbers, and where the codes sit
SPEC = {
    "YA004SOH": dict(head=2, nums={4, 5, 8, 10, 13, 17, 18}, item=14, desc=15, unit=[16],
                     bp=3, bps=customers, qty=17, price=18),
    "YA004POH": dict(head=2, nums={2, 6, 11, 12, 13}, item=7, desc=8, unit=[10],
                     bp=3, bps=suppliers, qty=11, price=13),
    "YA004SMR": dict(head=2, nums={0, 3, 6, 9, 11, 12, 14}, item=7, desc=None, unit=[8, 10, 13],
                     bp=None, bps=None, qty=9, price=12),
    "YA004BICX": dict(head=1, nums={4, 6, 7, 8, 10, 16, 22}, item=None, desc=None, unit=[],
                      bp=2, bps=customers, qty=None, price=None),
    "YA004BISX": dict(head=1, nums={4, 7, 8, 9, 11, 17, 23}, item=None, desc=None, unit=[],
                      bp=2, bps=suppliers, qty=None, price=None),
}


def as_cell(i, v, nums):
    v = v.strip()
    if i in nums and v != "":
        try:
            f = float(v)
            return int(f) if f.is_integer() and "." not in v else f
        except ValueError:
            return v
    return v


# the free-text columns in each template and the length the guide allows them
TEXT_LIMITS = {
    "YA004SMR": {4: 30, 15: 30},
    "YA004SOH": {6: 30, 15: 30},
    "YA004POH": {8: 30},
    "YA004BICX": {12: 20, 13: 30, 14: 30, 15: 30, 21: 30},
    "YA004BISX": {13: 20, 14: 30, 15: 30, 16: 30, 22: 30},
}

# Ethan's character rule, by column: free text keeps its spaces, references do not
X3_TEXT = {"YA004SMR": [4], "YA004SOH": [6, 12, 15, 19], "YA004POH": [5, 8, 14],
           "YA004BICX": [13, 14, 15, 21], "YA004BISX": [14, 15, 16, 22]}
X3_REF = {"YA004SMR": [15, 16], "YA004BICX": [1, 12], "YA004BISX": [1, 13]}   # customer PO keeps its spaces
OUTNAME = {"YA004SOH": "YA004SOHPJ"}
SOH_NEW = ["D02", "P00003"]           # Dim Code, Dimension - inserted before Line (col N)
# Accounting date (BICX / BISX column F): the EXTRACT date, never a fixed day (James, 12 Nov). X3
# rejects an item whose source date (J) is after it - BRW500 1209156, dated 2 Nov, failed against
# a fixed 31/10 on the 4 Nov extract. run_transactions.py passes the extract's "as at" date.
ACCOUNTING_DATE = os.environ.get("ACCOUNTING_DATE", "20261031")
assert len(ACCOUNTING_DATE) == 8 and ACCOUNTING_DATE.isdigit(), ACCOUNTING_DATE
OLDEST_DATE = "20250101"
SOH_OLD_DATE_TO = "20261031"   # SOH ship / delivery dates before 2025 move here - unchanged on 12 Nov (ledgers only)
# Stock is posted on the day it is loaded (James, 28 Oct): set STOCK_DATE to the load day on
# every run. A fixed value, not the system date, so a rebuild gives the same file.
STOCK_DATE = os.environ.get("STOCK_DATE", "20261028")
assert len(STOCK_DATE) == 8 and STOCK_DATE.isdigit(), STOCK_DATE


# a supplier lot keeps its word breaks as hyphens - "5019032 04.12" must not become one number
REF_SPACE = {"YA004SMR": "-"}


def x3_text(v, ref=False, space=""):
    v = unicodedata.normalize("NFKD", v)
    v = "".join(ch for ch in v if not unicodedata.combining(ch))
    v = v.replace("&", "AND" if ref else " AND ").replace("/", "-")
    v = re.sub(r"[^A-Za-z0-9._\- ]", "", v)
    return space.join(v.split()) if ref else " ".join(v.split())


summary = {}
for tmpl, rows in DATA.items():
    s = SPEC[tmpl]
    fixes = Counter()
    good, held, good_oid = [], [], []
    issues = []                                       # (the row as loaded, the issue) - LOAD_ALL
    # The view numbers each Access order's lines from 1000, so 1000 marks an order start
    # exactly. Tag every row with its order now, before any line is held back - working it
    # out afterwards from the line numbers merges orders whose first line was removed.
    ln_col = {"YA004SOH": 13, "YA004POH": 6}.get(tmpl)
    # 7 Dec: the rows must arrive with each Access order's lines together - run_transactions.py sorts them by the
    # Access order number before handing them over (the extract's SELECT had no ORDER BY). Check it, don't assume it.
    if ln_col is not None:
        if rows and rows[0][ln_col].strip() != "1000":
            raise SystemExit(f"{tmpl}: the first row isn't an order's line 1000 - the rows aren't grouped by order")
    oids, oid = [], 0
    for r in rows:
        if ln_col is not None and r[ln_col].strip() == "1000":
            oid += 1
        oids.append(oid)
    for r, this_oid in zip(rows, oids):
        if any(";" in x for x in r):
            fixes["values with a semicolon cleaned"] += 1
        r = [x.replace(";", " ").replace("\xa0", " ").strip() for x in r]
        if s["item"] is not None and " " in r[s["item"]]:
            r[s["item"]] = r[s["item"]].replace(" ", "")
            fixes["stray space removed from a product code"] += 1
        reason = None
        if s["item"] is not None and r[s["item"]].strip().upper() not in items:
            reason = "Product is not in the item load"
        if s["bp"] is not None and r[s["bp"]].strip() not in s["bps"]:
            reason = (reason + "; " if reason else "") + "Account is not in the customer/supplier load"
        # Marc: every value field is a positive number - credits are carried by the
        # document type, not the sign. A negative price on a sales order line is a credit
        # sitting on an order, which the order template cannot take.
        if any(r[c].strip() and float(r[c]) < 0 for c in s["nums"] if c < len(r)
               and r[c].strip().lstrip("-").replace(".", "", 1).isdigit()):
            reason = (reason + "; " if reason else "") + \
                "Negative value - a credit on an order, which X3 needs as a credit note instead"
        issue = None
        if reason and LOAD_ALL:
            # loaded, never held back (1f). The template takes no negative value (Marc), so a credit on an order
            # line loads at 0 with the Access value beside it - as a past date loads as the required date
            neg = [c for c in sorted(s["nums"]) if c < len(r) and r[c].strip().startswith("-")
                   and r[c].strip().lstrip("-").replace(".", "", 1).isdigit()]
            was = [r[c].strip() for c in neg]
            for c in neg:
                r[c] = "0"
            issue = (reason + (f" - loaded at 0 (Access: {', '.join(was)}); Finance to raise it as a credit note"
                               if neg else " - loaded as it is; X3's import log will say if it can't take it"))
        elif reason:
            if tmpl == "YA004SMR":
                r[4] = r[s["item"]]
                r[3] = STOCK_DATE
            held.append(r + [reason])
            continue
        if s["desc"] is not None and not r[s["desc"]].strip():
            r[s["desc"]] = items.get(r[s["item"]].strip().upper(), "")
            fixes["descriptions filled from the item file"] += 1
        elif s["desc"] is not None:
            # 9 Dec (Sue, CSQ-51): an order line whose description is only the product's group ("STANDARD LINE",
            # "BOM-0009 STANDARD LINE") takes the product's name - the product file's description 1 since the same day
            code = r[s["item"]].strip().upper()
            line = re.sub(r"^BOM-\d+\s+", "", " ".join(r[s["desc"]].upper().split()))
            if items.get(code) and (line in groups.get(code, ()) or line == "STANDARD LINE"):   # 28 Dec: a name
                # that fills all three descriptions leaves no room for the group, so that one is tested by name
                r[s["desc"]] = items[code]
                fixes["line description that was only the product's group: the product's name"] += 1
        for u in s["unit"]:
            if r[u].strip() != "EA":
                fixes[f"unit '{r[u].strip()}' set to EA"] += 1
                r[u] = "EA"
        # a pound sign in free text would rely on the file encoding; spell it out instead
        if any("\u00a3" in x for x in r):
            r = [x.replace("\u00a3", "GBP ") for x in r]
            fixes["pound sign in text written as GBP"] += 1
        # free-text fields: one space between words, characters the X3 file may not read
        # the same way spelled out, and nothing longer than the template allows
        for c, limit in TEXT_LIMITS.get(tmpl, {}).items():
            v = r[c]
            for a, b in (("\u00d8", "DIA "), ("\u00f8", "dia "), ("\u00b0", " deg"), ("\u00bd", "1/2"),
                         ("\u00bc", "1/4"), ("\u2013", "-"), ("\u2014", "-"), ("\u2019", "'")):
                v = v.replace(a, b)
            # a '?' in a description is a character Access lost before export - a dash
            # between words, a trademark sign after a model number
            v = v.replace(" ? ", " - ").replace("?", "")
            v = " ".join(v.split())
            if len(v) > limit:
                v = v[:limit].rstrip()
            if v != r[c]:
                fixes["text tidied (double spaces, special characters, length)"] += 1
                r[c] = v
        for cols, ref in ((X3_TEXT.get(tmpl, []), False), (X3_REF.get(tmpl, []), True)):
            for c in cols:
                v = x3_text(r[c], ref, REF_SPACE.get(tmpl, ""))
                limit = TEXT_LIMITS.get(tmpl, {}).get(c)
                if limit and len(v) > limit:
                    v = v[:limit].rstrip()
                if v != r[c]:
                    fixes["references: spaces and characters X3 does not allow removed" if ref else
                          "text: characters X3 does not allow replaced or removed"] += 1
                    r[c] = v
        if tmpl == "YA004SMR":                 # Description = the product key (column E)
            r[4] = r[s["item"]]
            r[3] = STOCK_DATE                  # Posted Date (column D) = the load day
            # 9 Dec (Ethan, Run 7): lot management is off in Sage X3, so Access's lot reference doesn't go in the
            # Supplier Lot column (P). KEEP_SUPPLIER_LOT=1 puts it back if lots are switched on
            if len(r) > 15 and r[15].strip() and os.environ.get("KEEP_SUPPLIER_LOT") != "1":
                r[15] = ""
                fixes["supplier lot left blank - lot management is off in Sage X3 (Access's lot reference stays in Access)"] += 1
        good.append(r)
        good_oid.append(this_oid)
        if issue:
            issues.append((r, issue))

    # Renumber within each Access order so every order starts at 1000 and goes up in
    # 1000s, as the guide asks - held-back lines leave gaps otherwise.
    if ln_col is not None:
        seq, last, renum = 0, None, 0
        for r, o in zip(good, good_oid):
            seq = 1 if o != last else seq + 1
            last = o
            if r[ln_col] != str(seq * 1000):
                renum += 1
            r[ln_col] = str(seq * 1000)
        if renum:
            fixes["line numbers renumbered from 1000"] = renum

    # Requested delivery date and ship date are header fields in the template but are
    # held per line in Access. Different values on one order could make X3 split it, so
    # every line takes the order's earliest date - nothing becomes late by it.
    if tmpl == "YA004SOH":
        by = {}
        for r, o in zip(good, good_oid):
            by.setdefault(o, []).append(r)
        changed = 0
        for lines_ in by.values():
            for c in (5, 8):
                first = min(x[c] for x in lines_)
                for x in lines_:
                    if x[c] != first:
                        x[c] = first
                        changed += 1
        if changed:
            fixes["order dates made the same on every line (earliest kept)"] = changed
        moved = 0
        for x in good:
            hit = False
            for c in (5, 8):
                if x[c] < OLDEST_DATE:
                    x[c], hit = SOH_OLD_DATE_TO, True
            moved += hit
        if moved:
            fixes[f"lines with a ship or delivery date before 2025 moved to {SOH_OLD_DATE_TO}"] = moved
        # A ship date before the order date is a typing error in Access (BOO101: ordered
        # 20260819, due 20261218, ship 20250620). Ship on the requested delivery date instead.
        early = 0
        for x in good:
            if x[8] < x[4]:
                x[8], early = x[5], early + 1
        if early:
            fixes["lines shipping before their order date given the requested delivery date"] = early

    # BISX Source Document: the view falls back supplier ref -> order number -> document, but a
    # blank order number in Access is '' not NULL, so the fallback stopped short (317 items,
    # 28 Oct). Finish it here: a blank takes the document reference.
    if tmpl in ("YA004BICX", "YA004BISX"):   # column F = the accounting date; no item dated after it
        for r in good:
            r[4] = ACCOUNTING_DATE
        src = 8 if tmpl == "YA004BICX" else 9      # Source Date: BISX has CURLED before it
        assert all(len(r[src].strip()) == 8 and r[src].strip().isdigit() for r in good), tmpl
        # 3 Dec: an item dated after the extract (e.g. a supplier credit note keyed 12 Dec, "Date Error") would be
        # rejected by X3. It keeps its amount and moves to the accounting date, so the ledger still equals Access;
        # each one is named in the run's fixes for Finance to see.
        late = [r for r in good if r[src].strip() > ACCOUNTING_DATE]
        for r in late:
            r[src] = ACCOUNTING_DATE
        if late:
            fixes[f"items dated after the accounting date moved to it ({ACCOUNTING_DATE}): "
                  + ", ".join(r[1] for r in late[:20])] = len(late)
        fixes[f"accounting date (column F) = {ACCOUNTING_DATE}, the extract date"] = len(good)

    if tmpl == "YA004BISX":
        filled = 0
        for r in good:
            if not r[13].strip():
                r[13] = r[1][:20]
                filled += 1
        if filled:
            fixes["blank Source Document filled with the document reference"] = filled

    # Cleaning a reference can make two the same. The template rejects duplicates, so the
    # second and later take a suffix, as the view does for references that repeat in Access.
    if tmpl in ("YA004BICX", "YA004BISX"):
        seen = Counter()
        for r in good:
            seen[r[1]] += 1
            if seen[r[1]] > 1:
                r[1] = f"{r[1][:18]}-{seen[r[1]]}"
                fixes["document references made unique after cleaning"] += 1
        assert len({r[1] for r in good}) == len(good)

    # Stock locations: Access bins mapped to Marc's X3 location list (build/map_bins.py).
    # A bin with no X3 equivalent, or no bin at all, goes to A001 for UAT.
    if tmpl == "YA004SMR":
        bin_map = {k.upper(): v for k, v in json.load(open(f"{BASE}/loclist/bin_map.json")).items()}
        moved = Counter()
        for r in good:
            src = r[17].strip().upper() or "(NO BIN)"
            r[17] = bin_map.get(src, "A001")
            moved["mapped" if r[17] != "A001" else "A001"] += 1
        fixes["stock lots given an X3 location from Marc's list"] = moved["mapped"]
        fixes["stock lots sent to A001 (no X3 equivalent, or no bin)"] = moved["A001"]

    # With Order no blank, X3 has to tell orders apart from the rows themselves. If two
    # orders with identical header details sit next to each other they could be read as
    # one. Reorder so that never happens - safe whether X3 splits on the header changing
    # or on the line number going back to 1000.
    hdr_cols = {"YA004SOH": range(0, 13), "YA004POH": range(0, 6)}.get(tmpl)
    if hdr_cols is not None:
        # 15 Dec: 'order_blocks', not 'groups' - that name is the product -> group map the description rule reads;
        # reusing it here emptied the map after the first file, so PO lines kept 'STANDARD LINE' (Sue, CSQ-51)
        order_blocks, last = [], None
        for r, o in zip(good, good_oid):
            if o != last:
                order_blocks.append([])
                last = o
            order_blocks[-1].append(r)
        hkey = lambda g: tuple(g[0][c] for c in hdr_cols)
        arranged, pending = [], list(order_blocks)
        while pending:
            for i, g in enumerate(pending):
                if not arranged or hkey(g) != hkey(arranged[-1]):
                    arranged.append(pending.pop(i))
                    break
            else:                      # only identical headers left - nothing to separate them with
                arranged.append(pending.pop(0))
        moved = sum(1 for a, b in zip(order_blocks, arranged) if a is not b)
        clash = sum(1 for a, b in zip(arranged, arranged[1:]) if hkey(a) == hkey(b))
        good = [r for g in arranged for r in g]
        good_oid = [i for i, g in enumerate(arranged) for _ in g]
        if moved:
            fixes["orders reordered so identical headers are not adjacent"] = moved
        if clash:
            fixes["adjacent orders that could not be separated"] = clash

    # ---- the guide -------------------------------------------------------
    name = OUTNAME.get(tmpl, tmpl)
    if tmpl == "YA004SOH":
        out_good = [r[:13] + SOH_NEW + r[13:] for r in good]
        out_held = [r[:13] + SOH_NEW + r[13:] for r in held]
        nums = {c if c < 13 else c + 2 for c in s["nums"]}
    else:
        out_good, out_held, nums = good, held, s["nums"]
    path = f"{OUT}/{name}_guide_MAPPED.xlsx"
    wb = load_workbook(path)
    ws = wb["Data with Headings"]
    ws.delete_rows(s["head"] + 1, ws.max_row)
    for r in out_good:
        ws.append([as_cell(i, v, nums) for i, v in enumerate(r)])
    ws.freeze_panes = ws.cell(s["head"] + 1, 1)

    if issues:                                        # LOAD_ALL: in the load, listed and highlighted
        at = {id(r): i for i, r in enumerate(good)}
        hs = wb.create_sheet("Issues to fix")
        hs.append(["Row on Data with Headings", "Issue (the row IS in the load)"] + [c.value for c in ws[1]])
        for c in hs[1]:
            c.font, c.fill = HF, HFILL
        for r, why_ in sorted(issues, key=lambda x: at[id(x[0])]):
            i = at[id(r)]
            row = out_good[i]
            hs.append([s["head"] + 1 + i, why_] + [as_cell(j, v, nums) for j, v in enumerate(row)])
            for c in ws[s["head"] + 1 + i]:
                c.fill = ISSUE_FILL
        hs.freeze_panes = "C2"
        hs.column_dimensions["B"].width = 70

    if held:
        hs = wb.create_sheet("Held back")
        hdr = [c.value for c in ws[1]][:len(out_held[0]) - 1] + ["Why it is held back"]
        hs.append(hdr)
        for c in hs[1]:
            c.font, c.fill = HF, HFILL
        for r in out_held:
            hs.append([as_cell(i, v, nums) for i, v in enumerate(r)])
        hs.freeze_panes = "A2"
        hs.column_dimensions["A"].width = 12

    # ---- numbers for the Notes sheet --------------------------------------
    n = {"rows in the load": len(good), "rows held back": len(held)}
    if LOAD_ALL:
        n["rows with an issue (in the load, highlighted; 'Issues to fix')"] = len(issues)
    if tmpl == "YA004SOH":
        n["orders"] = len(set(good_oid))
    if s["qty"] is not None and s["price"] is not None and tmpl == "YA004SMR":
        n["stock value in the load"] = round(sum(float(r[9]) * float(r[12]) for r in good), 2)
        n["stock value held back"] = round(sum(float(r[9]) * float(r[12]) for r in held), 2)
    if tmpl == "YA004BICX":
        n["GBP total"] = round(sum(float(r[6]) for r in good), 2)
    if tmpl == "YA004BISX":
        n["GBP total"] = round(sum(float(r[7]) for r in good), 2)
    if tmpl == "YA004POH":
        n["orders"] = len(set(good_oid))
        n["lines priced at zero"] = sum(1 for r in good if float(r[13] or 0) == 0)
    if tmpl == "YA004SOH":
        n["lines priced at zero"] = sum(1 for r in good if float(r[18] or 0) == 0)
    n.update(fixes)
    if tmpl == "YA004SMR":
        n["posted date (column D) - the agreed stock date"] = STOCK_DATE
        n["description (column E) - the product code, the product key on each line"] = "every line"

    notes = wb["Notes"]
    notes.insert_rows(3, amount=len(n) + 4)
    notes.cell(3, 1, "This file, as built").font = BOLD
    # 7 Dec: the date the extract was taken, from run_transactions.py (it said "21 October" whatever the extract)
    as_at = os.environ.get("EXTRACT_AS_AT", "")
    notes.cell(4, 1, (f"Data extracted from Access as at {as_at}." if as_at else
                      "Data exported 21 October 2026 from views_v2.sql.") + " Stock and open items "
                     "move daily - re-export on the agreed as-at date before the real load.").font = BF
    for i, (k, v) in enumerate(n.items(), start=5):
        notes.cell(i, 1, k).font = BF
        c = notes.cell(i, 2, v)
        c.font = BF
        if isinstance(v, float):
            c.number_format = "#,##0.00"
    wb.save(path)

    # ---- the load file: data rows only, same delimiter and encoding as the others ----
    with open(f"{LOADS}/{name}_load1.txt", "w", newline="", encoding="cp850", errors="replace") as f:
        csv.writer(f, delimiter=";", lineterminator="\r\n").writerows(out_good)
    summary[name] = n

for t, n in summary.items():
    print(t)
    for k, v in n.items():
        print(f"    {k:42} {v}")
