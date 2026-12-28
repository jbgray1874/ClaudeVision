"""ZSDIITM - the complete product file, built from scratch from extract_products.sql.

Which products go in (runbook 1a and 6.1): every product that is live in Access, whatever its
grade, plus everything the current load rule takes:
  * it holds stock, or is on an open sales, purchase or works order
  * it was sold, bought or made in the last two years (--recent-years)
  * vw_DQ_ITM grades it GOOD or INCOMPLETE (the rule the loaded file was built on)
  * it is a component, at any depth, of a BOM whose parent goes in - so no BOM line is held
    back for a missing component
  * it is already loaded in X3 (--loaded): it stays, whatever today's grade
Every other product Access holds is on the "Not migrated" tab with what it was last doing.
Nothing is left out without a line saying why.

The rest is the runbook's, one copy each in common.py: the product code rule (4.1), Ethan's
character rule (5), a description 1 that is blank or only the code filled from description 3,
then the part master description (PMA_DESC), then description 2 (6.1), units EA as SDI decided (template guide).

Category: vw_ITM's, except PHANT, which is set by the usage test (runbook 13, item 9) unless
--phant access is given:
  A  on an open sales order, or not used in any migrated BOM      -> FGML (a product in its own right)
  B  used in a migrated BOM, but holds stock or has a works order -> FGML (a made, stocked sub-assembly)
  C  used only in BOMs, nothing on hand or being made, but bought -> PHANT, listed on Check
  D  used only inside migrated BOMs                               -> PHANT
A product vw_ITM does not hold takes vw_ITM's rule on the BOM: parent and component PHANT,
parent only FGML, component only RAWML, neither FGSL.

Usage:
    python products.py <run folder> [--today 20261231] [--phant usage|access] [--recent-years 2]
Reads <run folder>/extract/extract_products.txt. Writes <run folder>/out/ZSDIITM_products_MAPPED.xlsx
and, from it, the load file ZSDIITM_products_MAPPED.txt (; separated, as X3 imports it).
"""
import argparse
import csv
import datetime as dt
import re
BOM_ALL_RAW = set()
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook

from common import (extract_line, add_sheet, clip, customs_pair, ensure_dir, notes, product_codes, read_grids,
                    write_load, x3_text)

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "templates" / "ZSDIITM.xlsx"
MAKE = {"FGML", "PHANT"}
LOADED = {"GOOD", "INCOMPLETE"}           # the grades the loaded file was built on
NUMERIC = {7, 9, 11, 12}                  # PUUSTUCOE, SAUSTUCOE, ITMWEI, BASPRI
MAX_CODE = 20                             # X3's product code length
S_COPIES = {}                             # PHANT code -> its S copy, from the last build (Run 5, 20 Nov)
# 17 Dec (SCRUM-427, Simon / Marc): customer-owned products - Access's part Type (ASC_PMA_TBL.PMA_OTHER_FIELD, the
# month-end stock report's "Type" column) CO, CO MTC or CO GM. They migrate as FGSL with no BOM, no route, a cost of
# £0 and stock at £0. {X3 code: Access Type}, from the last build; boms / routes / costs / the stock file read it.
CUSTOMER_OWNED = {}
CO_TYPES = {"CO", "CO MTC", "CO GM"}
HAS_TYPE = False                          # set by load(): the extract carries the part Type (17 Dec)


def val(v):
    """A cell from the extract: SSMS writes a SQL NULL as the word NULL."""
    v = (v or "").strip()
    return "" if v == "NULL" else v


def num(v):
    try:
        return float(val(v) or 0)
    except ValueError:
        return 0.0


def as_cell(v, numeric):
    if numeric:
        f = num(v)
        return int(f) if f.is_integer() else f
    return v if v != "" else None


def code_only(d, x):
    """A description that is blank or only the product code, perhaps with a prefix: one word
    holding the code ("10074-02-SA01", "TPS02-9758-00-GA", "003.17.021")."""
    d = (d or "").strip()
    a, b = re.sub(r"[^A-Z0-9]", "", d.upper()), re.sub(r"[^A-Z0-9]", "", x.upper())
    return not a or (" " not in d and (b in a or a in b))


def run_on(text, width=30, boxes=3):
    """9 Dec (Sue, CSQ-51): a name over 30 characters runs on into the next description instead of being cut.
    -> (pieces, cut): up to `boxes` pieces of `width`, each cut at a word break ("EAN 4058..." and "UPC 0123..." kept
    whole); `cut` is True when the name was longer than all the boxes together."""
    words = []
    for w in (text or "").split():
        if words and words[-1].upper() in ("EAN", "UPC") and w[:1].isdigit():
            words[-1] += " " + w
        else:
            words.append(w)
    pieces, line = [], ""
    for w in words:
        while len(w) > width:                        # one word longer than a box: cut it
            if line:
                pieces.append(line); line = ""
            pieces.append(w[:width]); w = w[width:]
        if line and len(line) + 1 + len(w) > width:
            pieces.append(line); line = w
        else:
            line = f"{line} {w}" if line else w
    if line:
        pieces.append(line)
    return pieces[:boxes], len(pieces) > boxes


def ean_of(text):
    """The EAN printed in a name ("... EAN 4002395555178"), only when its check digit is right (8, 12, 13 or 14 digits)."""
    m = re.search(r"\bEAN\s*(\d{8,14})\b", text or "", re.I)
    d = m.group(1) if m else ""
    if len(d) not in (8, 12, 13, 14):
        return ""
    body, check = d[:-1], int(d[-1])
    total = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(body)))
    return d if (10 - total % 10) % 10 == check else ""


FULL_DESC3 = False                                   # set by load(): the extract carries description 3 in full


def load(extract):
    grids, plain = read_grids(extract)
    for need in ("ITEM", "MASTER", "USE", "BOM"):
        if need not in grids:
            raise SystemExit(f"{extract}: no {need} grid - was the whole of extract_products.sql run "
                             f"and saved with Results To File? ({len(plain)} unlabelled grids found)")
    item = defaultdict(list)
    # 9 Dec: the extract carries description 3 in full (a 15th ITEM column) - only then can a long name run on; an older
    # extract's description 3 is vw_ITM's, cut at 30, and the MASTER grid's cut at 60
    global FULL_DESC3
    FULL_DESC3 = any(len(r) > 14 for r in grids["ITEM"])
    # 17 Dec (SCRUM-427): the part Type is the ITEM grid's 20th column and MASTER's 16th; an older extract has neither,
    # and build() stops on it - the customer-owned rule can't be applied without it
    global HAS_TYPE
    HAS_TYPE = any(len(r) > 19 for r in grids["ITEM"])
    for r in grids["ITEM"]:
        r = [val(x) for x in r] + [""] * 20
        item[r[0]].append(r[:20])                     # [19]: part Type (17 Dec)                     # [17] [18]: commodity code, origin (15 Dec; blank in older)                     # [14]: description 3 in full (9 Dec; blank in older extracts)
                                                      # [15] [16]: drawing number, revision (10 Dec; blank in older)
    master = {val(r[0]): ([val(x) for x in r] + [""] * 16)[:16] for r in grids["MASTER"]}   # [15]: part Type (17 Dec)   # [11] [12]: drawing, rev; [13] [14]: commodity, origin
    use = {val(r[0]): ([val(x) for x in r] + [""] * 21)[:21] for r in grids["USE"]}
    # a BOM line counts when it has a quantity - the rule vw_BOMP applies, without its
    # hard-coded list of 51 components left out (discovery, 31 Oct)
    bom = {(val(r[0]), val(r[1])) for r in grids["BOM"] if len(r) < 3 or num(r[2]) > 0}
    rate = {val(r[0]): (num(r[2]), num(r[3]), num(r[4]), val(r[1])) for r in grids.get("RATE", [])}
    # 7 Dec (runbook 1f): every line of a migrated BOM now loads, a 0-quantity one too - so its component must be a
    # product. Used only to bring components in; the categories still follow the lines with a quantity (as before)
    global BOM_ALL_RAW
    BOM_ALL_RAW = {(val(r[0]), val(r[1])) for r in grids["BOM"]}
    return item, master, use, bom, rate


def loaded_file(path):
    """{product code: (category, description 1)} from the product file loaded into X3: the mapped
    spreadsheet, its ; load file (V1.3 'cleansed': category; code; description 1; ...), or (22 Dec) Sage X3's own
    product list (products.csv from integration/x3_api/x3_api.py pull products) - what it holds now, with nothing missed."""
    if not path:
        return {}
    if not Path(path).exists():
        raise SystemExit(f"STOP: --loaded {path} isn't there")
    if str(path).lower().endswith(".csv"):
        import csv
        with open(path, newline="", encoding="utf-8-sig") as f:
            rd = csv.DictReader(f)
            need = {"code", "localizedDescription1", "productCategory.code"}
            if not need <= set(rd.fieldnames or ()):
                raise SystemExit(f"STOP: {path} isn't a Sage X3 product list: no {sorted(need - set(rd.fieldnames or ()))}")
            return {r["code"].strip(): (r["productCategory.code"].strip(), r["localizedDescription1"].strip())
                    for r in rd if r["code"].strip()}
    if str(path).lower().endswith(".txt"):
        import csv
        with open(path, newline="", encoding="cp850", errors="replace") as f:
            return {r[1].strip(): (r[0].strip(), r[2].strip()) for r in csv.reader(f, delimiter=";") if len(r) > 2 and r[1].strip()}
    ws = load_workbook(path, read_only=True)["Data with Headings"]
    return {r[1]: (r[0] or "", r[2] or "") for r in ws.iter_rows(min_row=4, values_only=True) if r and r[1]}


def build(run_dir, today=None, phant="access", recent_years=2, loaded=None, include=(), reload=False):
    """include (8 Dec, scripts/bring_across.py): codes - Access's or Sage X3's - brought in on request whatever their
    activity (dormant products stay out of the migration, James 8 Dec; one needed later comes across this way). Their
    BOM components follow, at any depth, as for every product that goes in.
    reload (22 Dec, Marc's clear-and-reload of SDI Mig): the products in --loaded are being cleared and loaded again, so
    they all stay but take Access's category, not the one Sage X3 holds."""
    run_dir = Path(run_dir)
    in_x3 = loaded_file(loaded)
    loaded = {k: v[1] for k, v in in_x3.items()}
    today = today or dt.date.today().strftime("%Y%m%d")
    recent = f"{int(today[:4]) - recent_years}{today[4:]}"
    item, master, use, bom_raw, rate = load(run_dir / "extract" / "extract_products.txt")
    if not HAS_TYPE:                                  # 17 Dec (SCRUM-427, rule 1e): never built without the rule
        raise SystemExit("STOP (SCRUM-427): this extract_products.txt has no part Type column (ASC_PMA_TBL.PMA_OTHER_FIELD), "
                         "so the customer-owned rule can't be applied. Run today's sql/extract_products.sql (it has the "
                         "column, 17 Dec) and save its whole output as extract/extract_products.txt.")

    # ---- one X3 code per Access code, decided over every code Access holds ----------------
    raw_all = sorted(set(item) | set(master))
    code, shared = product_codes(raw_all)
    raws = defaultdict(list)
    for c in raw_all:
        raws[code[c]].append(c)

    # ---- what each product is doing, summed over the Access codes that become it ----------
    act = {}
    for x, cs in raws.items():
        a = dict(stock_qty=0.0, stock_value=0.0, so=0, po=0, wo=0, last_sale="", last_purchase="",
                 last_made="", part_dnu=0, stock_dnu="", archive="")
        for c in cs:
            u = use.get(c)
            if not u:
                continue
            a["stock_qty"] += num(u[1])
            a["stock_value"] += num(u[2])
            a["so"] += int(num(u[3]))
            a["po"] += int(num(u[4]))
            a["wo"] += int(num(u[5]))
            a["last_sale"] = max(a["last_sale"], u[6])
            a["last_purchase"] = max(a["last_purchase"], u[7])
            a["last_made"] = max(a["last_made"], u[8])
            a["part_dnu"] = max(a["part_dnu"], int(num(u[9])))
            a["stock_dnu"] = max(a["stock_dnu"], u[10])
            a["archive"] = max(a["archive"], u[11])
        grades = [r[13] for c in cs for r in item.get(c, [])] + [master[c][7] for c in cs if c in master]
        a["grade"] = next((g for g in ("GOOD", "INCOMPLETE", "REVIEW", "OLD", "EXCLUDE") if g in grades),
                          grades[0] if grades else "(not graded)")
        act[x] = a

    bom = {(code.get(p, p), code.get(c, c)) for p, c in bom_raw}
    comps, parents = defaultdict(set), defaultdict(set)
    for p, c in bom:
        if p != c:
            comps[p].add(c)
            parents[c].add(p)
    comps_all = defaultdict(set)                         # every BOM line, 0 quantity too (1f) - for bringing components in
    for p, c in {(code.get(p, p), code.get(c, c)) for p, c in BOM_ALL_RAW}:
        if p != c:
            comps_all[p].add(c)

    # ---- which products go in, and why ----------------------------------------------------
    why = defaultdict(list)
    for x, a in act.items():
        if a["stock_qty"] > 0:
            why[x].append("holds stock")
        for k, label in (("so", "open sales order"), ("po", "open purchase order"), ("wo", "open works order")):
            if a[k]:
                why[x].append(label)
        for k, label in (("last_sale", "sold"), ("last_purchase", "bought"), ("last_made", "made")):
            if a[k] >= recent:
                why[x].append(f"{label} since {recent}")
        if a["grade"] in LOADED:
            why[x].append(f"graded {a['grade']}")
        if x in loaded:
            # in X3 already, with its BOMs, routes and links: it stays, whatever today's grade
            # (395 loaded in October had aged from GOOD to REVIEW / OLD by 4 Nov)
            why[x].append("already loaded in X3")
    loaded_lost = sorted(set(loaded) - set(act))
    include_found, include_not_found = {}, []
    by_upper = {x.upper(): x for x in act}
    for c in include:
        c = str(c).strip()
        x = code.get(c) or (c if c in act else by_upper.get(c.upper())) or code.get(c.upper())
        if x in act:
            include_found[c] = x
            why[x].append("brought across on request")
        else:
            include_not_found.append(c)
    todo = list(why)
    while todo:                              # every component of a BOM that goes in, at any depth
        p = todo.pop()
        for c in comps_all.get(p, ()):
            if c not in act:
                continue                     # not a product Access holds: shows on the BOM file
            if c not in why:
                todo.append(c)
            if not any(w.startswith("component of") for w in why[c]):
                why[c].append(f"component of {p}")

    # ---- one row per product ----------------------------------------------------------------
    def bom_category(x):
        return ("PHANT" if comps.get(x) and parents.get(x) else "FGML" if comps.get(x)
                else "RAWML" if parents.get(x) else "FGSL")

    rows, held, codes_only, grouped, desc_check, run_ons, full_names, names = {}, [], [], [], [], [], {}, {}
    drawings = {}                                     # product -> (drawing, revision, where it goes), SCRUM-411
    customs = {}                                      # product -> (commodity code, origin, check), SCRUM-374
    ptype = {}                                        # product -> Access part Type (PMA_OTHER_FIELD), SCRUM-427
    d2_moved, d2_kept_out = [], []                    # 14 Dec (option B): what Description 2 held, moved to 3 / left out
    for x in sorted(why):
        cands = [(c, r) for c in raws[x] for r in item.get(c, [])]
        if cands:
            # a code on two Access products: the one graded GOOD / INCOMPLETE (the grades the
            # loaded file was built on, so a loaded code keeps its product), then the made one
            # where the code has a BOM, then the busier one, then the first (runbook 4.1)
            def rank(cr):
                c, r = cr
                u = use.get(c, [""] * 21)
                return (-(r[13] in LOADED), -(r[1] in MAKE and x in comps), -num(u[2]),
                        -(num(u[3]) + num(u[4]) + num(u[5])), c)
            cands.sort(key=rank)
            c, r = cands[0]
            cat = r[1] or bom_category(x)
            d1, d2, d3 = (clip(x3_text(v), 30) for v in r[2:5])
            full3 = x3_text(r[14]) if FULL_DESC3 and r[14] else d3
            dwg, drev = r[15], r[16]
            comm, orig = r[17], r[18]
            ptype[x] = r[19]
            units = [r[5] or "EA", r[6] or "EA", r[7] or "1", r[8] or "EA", r[9] or "1", r[10] or "KG",
                     r[11] or "0", r[12] or "0"]
            for c2, r2 in cands[1:]:
                held.append([r2[1], x, c2, clip(x3_text(r2[2]), 30),
                             f"Access code {c2} becomes {x}, the same code as {c} - X3 keeps one product per code"])
        else:
            c = raws[x][0]
            # vw_ITM's own mapping, for a product it leaves out: STKNAME, PMA_DESC_1, PMA_DESC_3
            m = master[c]
            cat = bom_category(x)
            d1, d2, d3 = (clip(x3_text(v), 30) for v in (m[3], m[4], m[5]))
            full3 = x3_text(m[5]) if FULL_DESC3 else d3
            dwg, drev = m[11], m[12]
            comm, orig = m[13], m[14]
            ptype[x] = m[15]
            units = ["EA", "EA", "1", "EA", "1", m[9] or "KG", m[8] or "0", m[10] or "0"]
            for c2 in raws[x][1:]:
                held.append(["", x, c2, "", f"Access code {c2} becomes {x}, the same code as {c} - X3 keeps one product per code"])
        # Description 1 that is only the code (STKNAME on sub-assemblies and parts: "10074-02-SA01",
        # "TPS02-9758-00-GA") takes the first real text Access has: description 3 (PMA_DESC_3), the
        # part master's own description (PMA_DESC, which vw_ITM never read), then description 2
        name3 = False                                     # Description 1 is the name from description 3
        if code_only(d1, x):
            pma_desc = clip(x3_text(use.get(c, [""] * 21)[20]), 30)
            found = next(((v, f) for v, f in ((d3, "description 3 (PMA_DESC_3)"), (pma_desc, "part master description (PMA_DESC)"),
                                              (d2, "description 2 (PMA_DESC_1)")) if not code_only(v, x)), None)
            if found:
                codes_only.append([x, d1, found[0], found[1]])
                d1 = found[0]
                name3 = found[1].startswith("description 3")
            elif loaded.get(x) and loaded[x] != d1:
                # Access offers only the code; X3 already holds better text - keep it, never worse
                codes_only.append([x, d1, loaded[x], "the description already loaded in X3"])
                d1 = loaded[x]
            else:
                d1 = d1 or d3 or d2 or x[:30]
                codes_only.append([x, d1, "", "no description anywhere in Access - SDI to supply"])
        # 9 Dec (Sue, CSQ-51; James: "change the rule"): a Description 1 that only repeats Description 2 - the group a
        # product belongs to ("STANDARD LINE", a customer's range, "PRICE EACH"...), perhaps after a BOM reference
        # ("BOM-0009 STANDARD LINE") - is no name, and Sage X3 copies Description 1 onto every order line, delivery
        # note and invoice. Description 3 holds the name, so it becomes Description 1; Description 2 keeps the group.
        # A Description 1 with more in it than the group (a supplier's part number, a stock name) is listed, unchanged,
        # for SDI to decide ("Description 1 to check").
        n1, n2, n3 = (" ".join((v or "").upper().split()) for v in (d1, d2, d3))
        if n2 and n3 and n3 != n1 and not code_only(d3, x):
            if re.sub(r"^BOM-\d+\s+", "", n1) == n2:
                grouped.append([x, d1, d3, d2])
                d1, name3 = d3, True
            elif n2 in n1 and n3 not in n1 and n1 not in n3:
                desc_check.append([x, d1, d2, d3])
        # 9 Dec (Sue, CSQ-51: "if description over 30 characters what happens to the rest ... gone into second description
        # area so can see full description?"; James: "yes, build it"): where Description 1 is the name from description 3,
        # the name is no longer cut at 30 - it runs on into Description 2, then 3, cut at word breaks. What Description 2
        # held (the group, e.g. STANDARD LINE) moves to Description 3 when the name fits in two; a name over 60 fills all
        # three and the group is left to the product group (Selina, SCRUM-382). The extract must carry description 3 in
        # full (desc3_full, 9 Dec); an older extract's 30-character text changes nothing
        f3, n_d3 = " ".join(full3.upper().split()), " ".join(d3.upper().split())
        if name3 and len(full3) > 30 and n_d3 and f3.startswith(n_d3[:15]):
            parts, cut = run_on(full3)
            moved = d2 if len(parts) < 3 else ""
            dropped = d2 if len(parts) == 3 and d2 else ""
            run_ons.append([x, *(parts + ["", ""])[:3], len(full3), moved or (f"left out: {dropped}" if dropped else ""),
                            "yes - the end is cut" if cut else ""])
            full_names[x] = full3
            d1, d2, d3 = parts[0], parts[1], parts[2] if len(parts) > 2 else moved
        # 10 Dec (Dave, SCRUM-411): the SDI drawing number and revision (Access PMA_DRAWING / PMA_DRAWING_REV, the
        # product's Page 4). 14 Dec (Dave, via James: "dave doesn't want us taking the comment / description field"):
        # never in a description. They go to Sage X3's own SDI Drawing Number / SDI Revision Number through the import
        # template (Ethan to add both to ZSDIITM), and product_drawings.csv lists every product's pair - the file Live
        # Orders reads them from (its drawing register) until Sage X3's API offers the two fields.
        dwg, drev = x3_text(dwg).strip(), x3_text(drev).strip()
        # 15 Dec (James Ryan, SCRUM-374): the commodity code and country of origin Access's commercial invoice prints
        # (PMA_COMMODITY_CODE, PMA_ANAL_FIELD5). ZSDIITM has no column for them yet, so product_customs.csv lists every
        # product's pair, checked: a code is 8 digits (the tariff heading) or 10; origin a 2-letter country, UK as GB.
        cc, co = customs_pair(comm, orig)
        if cc[0] or co[0]:
            customs[x] = (cc[0], co[0], "; ".join(t for t in (cc[1], co[1]) if t))
        if dwg or drev:
            drawings[x] = (dwg, drev, "SDI Drawing Number / SDI Revision Number (import template)")
        # 14 Dec (James, option B; Marc: which documents print Description 1 + 2?): Description 2 only ever continues
        # the name, so every customer and supplier document can print Description 1 followed by Description 2. What
        # Description 2 held (the group, e.g. STANDARD LINE, or other text from Access) moves to Description 3 when that
        # is free or only repeats the name; otherwise Description 3 keeps its own text and the group stays with the
        # product group (Selina, SCRUM-382). A name over 30 has already run on into Description 2 above.
        if x not in full_names and d2:
            n1_, n2_, n3_ = (" ".join((v or "").upper().split()) for v in (d1, d2, d3))
            if n2_ != n1_:
                if not n3_ or n3_ in (n1_, n2_):
                    d2_moved.append([x, d2])
                    d3 = d2
                else:
                    d2_kept_out.append([x, d2, d3])
            d2 = ""
        # 24 Dec (James: "are these ALL the rows?"): a product with a Description 1 of its own keeps its name in
        # Description 3, where only 30 characters fit. The rest was lost: no run-on, no sales text. The whole name now goes
        # to the sales text too. The descriptions themselves don't change.
        if x not in full_names and len(full3) > 30 and not code_only(full3, x):
            full_names[x] = full3
        # 24 Dec (James: "we need the FULL list, not just the ones greater than 30 x 3"): every product's whole name
        names[x] = full3 if len(full3) > 3 and not code_only(full3, x) else d1
        rows[x] = [cat, x, d1, d2, d3] + units

    # ---- PHANT: the usage test --------------------------------------------------------------
    phant_rows = []
    for x, r in rows.items():
        if r[0] != "PHANT":
            continue
        a = act[x]
        used_in = sorted(p for p in parents.get(x, ()) if p in rows)
        if a["so"] or not used_in:
            g, new = "A", "FGML"
        elif a["stock_qty"] > 0 or a["wo"]:
            g, new = "B", "FGML"
        elif a["po"] or a["last_purchase"]:
            g, new = "C", "PHANT"
        else:
            g, new = "D", "PHANT"
        if phant == "usage":
            r[0] = new
        phant_rows.append([x, r[2], g, "PHANT", r[0], len(used_in), ", ".join(used_in[:4]), len(comps.get(x, ())),
                           a["so"], a["wo"], round(a["stock_value"], 2), a["last_purchase"]])

    # ---- a product already in X3 keeps X3's category (Ethan, 5 Nov) -----------------------
    # Run 3: every PHANT -> FGML change on a loaded product was rejected. X3 keeps the category it
    # holds; any difference is listed on Check for Marc's PHANT workaround, not loaded.
    kept_cat = []
    # Not on a reload (22 Dec): the product records are cleared first, so Access's category goes in.
    for x, r in rows.items():
        if not reload and x in in_x3 and in_x3[x][0] and r[0] != in_x3[x][0]:
            kept_cat.append([x, r[2], in_x3[x][0], r[0]])
            r[0] = in_x3[x][0]

    # ---- customer-owned products are FGSL (17 Dec, SCRUM-427) ---------------------------------
    # Simon (17 Dec 09:16): "all parts with type CO ... do not migrate with their route and BOM and their cost is 0";
    # Marc (09:27): "make sure any CO products that exist today are NOT standard costed and move to FGSL". Applied
    # after the loaded-category rule: this is a decision, so it wins over the category X3 holds (in SDI Mig Acuity
    # changes those by hand; a live load takes the file as it is). Before the S copies, so a customer-owned PHANT gets
    # none - its stock stays on the product. Any other Type mentioning customer-owned is listed on Check, not applied.
    CUSTOMER_OWNED.clear()
    co_rows, co_check = [], []
    for x, r in rows.items():
        t = " ".join(ptype.get(x, "").upper().split())
        if t in CO_TYPES:
            CUSTOMER_OWNED[x] = t
            co_rows.append([x, r[2], t, r[0], "FGSL", "no BOM, no route, cost £0, stock £0 (SCRUM-427)"])
            r[0] = "FGSL"
        elif t in ("C/O", "CO-", "C O") or t.startswith("CUSTOMER"):
            co_check.append([x, r[2], r[0], "", f"Access Type '{ptype[x]}'",
                          "customer-owned? Not CO / CO MTC / CO GM, so the rule isn't applied - Simon to confirm"])

    # ---- PHANT S copies (Ethan, Import Run 5, 20 Nov - agreed with Marc) -------------------
    # "Create new product codes for all PHANT items that are in stock, bought or sold. Retain the original PHANT
    # record, and add a new record containing all the same data as the PHANT version, but adding a suffix of S to
    # the product code and changing the category to FGML." The stock, purchases and sales then belong to the S code
    # (product-suppliers and costs here; stock and orders in the transactions step, with phant_s_codes.csv).
    # "Bought" includes having a supplier in the product-supplier extract: Run 5's ZSDIITMSUP failures were PHANTs.
    with_supplier = set()
    sup_file = run_dir / "extract" / "product_suppliers.txt"
    if sup_file.exists():
        from product_suppliers import old_clean          # here, not at the top: product_suppliers imports this file
        to_x3 = {}
        for raw, x in code.items():
            to_x3.setdefault(old_clean(raw), x)
        _, plain = read_grids(sup_file)
        with_supplier = {to_x3.get(val(r[0])) for g in plain for r in g if len(r) == 16 and val(r[2]).isdigit()}
    S_COPIES.clear()
    s_rows, s_check = [], []
    for x in sorted(rows):
        r = rows[x]
        if r[0] != "PHANT":
            continue
        a = act[x]
        why_s = [w for w, on in (("in stock", a["stock_qty"] > 0),
                                 ("bought", a["po"] or a["last_purchase"] >= recent or x in with_supplier),
                                 ("sold", a["so"] or a["last_sale"] >= recent),
                                 # 28 Dec: a works order can't be on a PHANT either, so one with only an open works order
                                 # needs its S copy (41 on the 27 Dec extract); top_up.py made these until now
                                 ("on an open works order", a["wo"]),
                                 # 22 Dec: an S copy Sage X3 already holds stays, like every other product in --loaded
                                 ("already in Sage X3", x + "S" in in_x3 and x + "S" not in act)) if on]
        if not why_s:
            continue
        s = x + "S"
        if len(s) > MAX_CODE or s in rows or s in act:
            s_check.append([x, r[2], "PHANT", a["grade"], ", ".join(why_s),
                          f"needs an S copy but {s} " + ("is longer than 20 characters" if len(s) > MAX_CODE else
                                                         "is already a product code") + " - SDI / Marc to pick its code"])
            continue
        S_COPIES[x] = s
        s_rows.append([x, s, r[2], ", ".join(why_s), round(a["stock_qty"], 4), a["so"], a["po"],
                       a["last_sale"] or "never", a["last_purchase"] or "never", "yes" if x in with_supplier else ""])
    for x, s in S_COPIES.items():
        rows[s] = ["FGML", s] + list(rows[x][2:])
        act[s] = dict(act[x])                              # the S copy carries its PHANT's activity
        why[s] = [f"S copy of PHANT {x} (stocked, bought, sold or on a works order - Run 5)"]

    loaded_lost = [x for x in loaded_lost if x not in rows]      # 22 Dec: an S copy is ours, so it isn't lost

    # ---- the checks: stop on anything that would be a silent drop ---------------------------
    live = [x for x, a in act.items() if a["stock_qty"] > 0 or a["so"] or a["po"] or a["wo"]]
    missing = [x for x in live if x not in rows]
    assert not missing, f"live products left out: {missing[:10]}"
    gaps = [(p, c) for p in rows for c in comps_all.get(p, ()) if c in act and c not in rows]
    assert not gaps, f"BOM components left out: {gaps[:10]}"
    assert len(rows) == len({r[1] for r in rows.values()})

    check = list(s_check) + co_check
    for x, r in rows.items():
        if x in S_COPIES.values():
            continue                                       # an S copy: its PHANT is checked
        a = act[x]
        busy = a["stock_qty"] > 0 or a["so"] or a["po"] or a["wo"]
        if a["grade"] not in LOADED:
            check.append([x, r[2], r[0], a["grade"], "; ".join(why[x]),
                          f"graded {a['grade']} by vw_DQ_ITM but live - goes in (rule 1a); the grade ignores stock and purchases"])
        flags = [f for f, on in (("do-not-use", a["part_dnu"] or a["stock_dnu"] not in ("", "0")),
                                 ("archived", a["archive"] not in ("", "0"))) if on]
        if flags:
            check.append([x, r[2], r[0], a["grade"], "; ".join(why[x]),
                          f"marked {' and '.join(flags)} in Access" + (" but holds stock or is on an open order" if busy else "")
                          + " - vw_ITM left it out; it goes in on rule 1a"])
        if len(x) > MAX_CODE:
            check.append([x, r[2], r[0], a["grade"], "; ".join(why[x]), f"code longer than {MAX_CODE} characters"])
    # a held-back Access product that is live: its stock and orders would land on the kept code
    live_shared = []
    for h in held:
        u = use.get(h[2])
        if u and (num(u[1]) > 0 or num(u[3]) or num(u[4]) or num(u[5])):
            live_shared.append(h[2])
            h[4] += (f" - LIVE: stock {num(u[1]):g} (GBP {num(u[2]):,.2f}), {int(num(u[3]))} open SO lines, "
                     f"{int(num(u[4]))} open PO lines, {int(num(u[5]))} open works orders would land on {h[1]}. "
                     f"SDI to decide; suggested code {h[1][:18]}-2")
            check.append([h[1], h[3], h[0], "", f"Access product {h[2]} shares this code",
                          f"LIVE PRODUCT HIDDEN BY A SHARED CODE: {h[2]}'s transactions would land on {h[1]} - "
                          f"SDI to decide (suggested {h[1][:18]}-2)"])
    for x in loaded_lost:
        check.append([x, "", "", "", "already loaded in X3",
                      "LOADED PRODUCT NOT FOUND in Access under any code - check before the load"])
    for x, d, was, new in kept_cat:
        check.append([x, d, "", "", f"category kept as {was}, as in X3",
                      f"{new} by today's rule: X3 rejects a category change on a loaded product (Ethan, 5 Nov). "
                      "For Marc's PHANT workaround"])
    for p in phant_rows:
        if p[2] == "C":
            check.append([p[0], p[1], p[4], act[p[0]]["grade"], "; ".join(why[p[0]]),
                          "PHANT test C: used only inside BOMs but bought in - RAWML or FGSL rather than PHANT? (Marc / Ethan)"])

    not_migrated = []
    for x in sorted(set(act) - set(rows)):
        a = act[x]
        c = raws[x][0]
        d = item[c][0][2] if item.get(c) else (master.get(c, [""] * 11)[3] or master.get(c, [""] * 11)[5])
        not_migrated.append([x, ", ".join(raws[x]), clip(x3_text(d), 30), a["grade"], a["last_sale"] or "never",
                             a["last_purchase"] or "never", a["last_made"] or "never",
                             "no stock, no open order, nothing sold, bought or made since " + recent
                             + ", not in a migrated BOM, and not graded GOOD or INCOMPLETE"])

    # ---- the workbook -----------------------------------------------------------------------
    out = ensure_dir(run_dir / "out") / "ZSDIITM_products_MAPPED.xlsx"
    data = [rows[x] for x in sorted(rows)]
    wb = load_workbook(TEMPLATE)
    ws = wb["Data with Headings"]
    if ws.max_row >= 4:
        ws.delete_rows(4, ws.max_row)
    for r in data:
        ws.append([as_cell(v, i in NUMERIC) for i, v in enumerate(r)])
    ws.freeze_panes = "A4"

    reason_head = ["Product", "Access code(s)", "Description", "Category", "Why it goes in", "Grade (vw_DQ_ITM)",
                   "Stock qty", "Stock value GBP", "Open SO lines", "Open PO lines", "Open works orders",
                   "Last sale", "Last purchase", "Last works order"]
    reasons = [[x, ", ".join(raws[x]), rows[x][2], rows[x][0], "; ".join(why[x]), act[x]["grade"],
                round(act[x]["stock_qty"], 4), round(act[x]["stock_value"], 2), act[x]["so"], act[x]["po"],
                act[x]["wo"], act[x]["last_sale"], act[x]["last_purchase"], act[x]["last_made"]] for x in sorted(rows)]
    add_sheet(wb, "Why it goes in", reason_head, reasons, [20, 20, 32, 9, 50, 12, 10, 12, 8, 8, 8, 10, 10, 10])
    add_sheet(wb, "Check", ["Product", "Description", "Category", "Grade", "Why it goes in", "To check"], check,
              [20, 32, 9, 12, 40, 90])
    add_sheet(wb, "PHANT test", ["Product", "Description", "Group", "vw_ITM category", "Category in this file",
                                 "Used in migrated BOMs", "Parents (first few)", "Own BOM components",
                                 "Open SO lines", "Open works orders", "Stock value GBP", "Last purchase"],
              phant_rows, [20, 32, 7, 10, 10, 9, 40, 9, 8, 8, 12, 10])
    add_sheet(wb, "PHANT S copies", ["PHANT product (kept)", "S copy (FGML)", "Description", "Why", "Stock qty",
                                     "Open SO lines", "Open PO lines", "Last sale", "Last purchase", "Has a supplier"],
              s_rows, [20, 20, 32, 24, 10, 8, 8, 10, 10, 8])
    # 7 Dec (runbook 1f): not held back - merged. Both Access codes map to the one X3 code (common.product_codes),
    # so the other code's stock, orders and BOM lines load on the kept product
    add_sheet(wb, "Merged codes", ["Category", "Product", "Access code", "Description", "Why"], held, [9, 20, 20, 32, 90])
    add_sheet(wb, "Descriptions filled", ["Product", "Description 1 in Access", "Description 1 now", "Taken from"],
              codes_only, [20, 32, 32, 60])
    add_sheet(wb, "Description 1 was a group", ["Product", "Description 1 in Access (the group)", "Description 1 now (the "
                                                "name, from description 3)", "Description 2 (the group, kept)"],
              grouped, [20, 32, 32, 32])
    add_sheet(wb, "Description 1 to check", ["Product", "Description 1 (unchanged)", "Description 2 (the group)",
                                             "Description 3 (the name)"], desc_check, [20, 32, 32, 32])
    add_sheet(wb, "Name over 30 runs on", ["Product", "Description 1", "Description 2", "Description 3",
                                           "Name length (description 3 in Access)", "Description 2 before (moved to 3)",
                                           "Over 90 characters"], run_ons, [20, 32, 32, 32, 12, 40, 18])
    add_sheet(wb, "Drawing and revision", ["Product", "Drawing number", "Revision", "Goes to"],
              [[x, *drawings[x]] for x in sorted(drawings)], [20, 20, 10, 44])
    add_sheet(wb, "Commodity and origin", ["Product", "Commodity code", "Country of origin", "Check"],
              [[x, *customs[x]] for x in sorted(customs)], [20, 16, 10, 60])
    add_sheet(wb, "Customer-owned", ["Product", "Description", "Access Type", "Category by the other rules", "Category in this file",
                                     "Rule (SCRUM-427)"], co_rows, [20, 32, 10, 12, 12, 50])
    add_sheet(wb, "Not migrated", ["Product", "Access code(s)", "Description", "Grade", "Last sale", "Last purchase",
                                   "Last works order", "Why not"], not_migrated, [20, 20, 32, 12, 10, 10, 10, 90])

    count = lambda k: sum(1 for x in rows if k in " ".join(why[x]))
    cats = defaultdict(int)
    for r in data:
        cats[r[0]] += 1
    groups = defaultdict(int)
    for p in phant_rows:
        groups[p[2]] += 1
    notes(wb, [
        ["ZSDIITM - products, complete file"], [], extract_line(Path(run_dir) / "extract" / "extract_products.txt"),
        ["Built", f"{dt.date.today():%d %b %Y} by rebuild/products.py from extract_products.sql. A complete file, "
                  "built from scratch - load it as the product file, not as a top-up (runbook 1b)"],
        ["Products", f"{len(data):,}: " + ", ".join(f"{k} {v:,}" for k, v in sorted(cats.items()))],
        ["Why they go in", f"holding stock {count('holds stock'):,}; on an open order {count('open '):,}; "
                           f"sold, bought or made since {recent} {count(' since '):,}; graded GOOD or INCOMPLETE "
                           f"{count('graded '):,}; BOM components {count('component of'):,}. A product can have several "
                           "reasons - the 'Why it goes in' tab has each one"],
        ["Rule", "Every live product goes in, whatever its grade (runbook 1a). vw_DQ_ITM ignores stock and purchases, "
                 "so live products it grades OLD are in, and listed on Check"],
        ["PHANT", ("usage test applied: " if phant == "usage" else "vw_ITM's category kept (--phant access): ")
                  + ", ".join(f"{k} {v:,}" for k, v in sorted(groups.items()))
                  + ". A and B become FGML; C (bought in) is on Check; D stays PHANT"],
        ["Codes", "Upper case, letters, numbers and hyphens only - the same codes in every other file"],
        ["Descriptions", "Ethan's character rule, within 30 characters. Where description 1 is blank or only the code "
                         f"(sub-assemblies and parts), it takes description 3, then the part master description, then "
                         f"description 2: {sum(1 for r in codes_only if r[2]):,} filled, "
                         f"{sum(1 for r in codes_only if not r[2]):,} with no text anywhere in Access - the "
                         "'Descriptions filled' tab lists each. "
                         f"Where description 1 only repeats description 2 - the product's group, e.g. STANDARD LINE "
                         f"(9 Dec, CSQ-51) - it takes description 3, the name: {len(grouped):,} products ('Description 1 "
                         f"was a group'); {len(desc_check):,} more hold the group and something else in description 1 "
                         "and are left as they are for SDI to decide ('Description 1 to check'). "
                         f"Description 2 only ever continues the name (14 Dec, option B - documents print "
                         f"Description 1 + 2): what it held moves to Description 3 for {len(d2_moved):,} products; "
                         f"for {len(d2_kept_out):,} Description 3 has its own text, so Description 2's goes to the "
                         "product group. Drawing numbers are never in a description (Dave, 14 Dec). "
                         f"A name over 30 characters runs on into Description 2, then 3, at word breaks (9 Dec, CSQ-51): "
                         f"{len(run_ons):,} products ('Name over 30 runs on'); what Description 2 held moves to "
                         f"Description 3 when the name fits in two"
                         + ("" if run_ons else " - none in this extract: run the 9 Dec extract_products.sql, which carries "
                                                "description 3 in full")],
        ["Drawing and revision", f"{len(drawings):,} products have a drawing number or revision in Access. None goes in "
                                 "a description (Dave, 14 Dec): they go to Sage X3's SDI Drawing Number / SDI Revision "
                                 "Number through the import template, and product_drawings.csv lists them all - Live "
                                 "Orders' drawing register ('Drawing and revision')"],
        ["Commodity and origin", f"{sum(1 for v in customs.values() if v[0]):,} products have a commodity code and "
                                 f"{sum(1 for v in customs.values() if v[1]):,} a country of origin in Access; "
                                 f"{sum(1 for v in customs.values() if v[2]):,} to check. ZSDIITM has no column for them "
                                 "yet (SCRUM-374): product_customs.csv lists them for the update ('Commodity and origin')"],
        ["Units", "EA, conversion 1, as the template's guide records SDI's decision"],
        ["Merged codes", f"{len(held):,} Access products whose code becomes the same X3 code as another: one X3 product, "
                         "and both codes' stock, orders and BOM lines load on it ('Merged codes')"],
        ["Not migrated", f"{len(not_migrated):,} Access products that are not live - each with its last activity"],
        ["Check", f"{len(check):,} lines for SDI to look at - none stops the load"],
        ["PHANT S copies", f"{len(S_COPIES):,} PHANT products are stocked, bought, sold or on an open works order: each keeps its PHANT record "
                           "and gets a copy coded <product>S, category FGML (Ethan / Marc, Run 5). Their product-"
                           "suppliers and costs use the S code; phant_s_codes.csv maps them for stock and orders"],
    ], index=0)
    wb.save(out)
    # 9 Dec (James: "order isn't fixed ... needs fixed"): Sage X3 copies only Description 1 (30 characters) onto an order
    # line, so each run-on product's full name also goes into its sales text, which Sage X3 copies onto every new order
    # line as line text, and its EAN into the product's EAN field - written by integration/x3_api/x3_product_text.py
    texts = out.with_name("ZSDIITM_product_texts.csv")
    with open(texts, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["product", "sales_text", "ean"])
        for x in sorted(full_names):
            w.writerow([x, full_names[x], ean_of(full_names[x])])
        for s_ in sorted(S_COPIES):                          # a PHANT's S copy carries the same name
            if s_ in full_names:
                w.writerow([S_COPIES[s_], full_names[s_], ean_of(full_names[s_])])

    with open(out.with_name("ZSDIITM_product_names.csv"), "w", encoding="utf-8", newline="") as f:   # every product, any length
        w = csv.writer(f)
        w.writerow(["product", "name"])
        w.writerows([x, names[x]] for x in sorted(names) if x in rows)
        w.writerows([S_COPIES[s_], names[s_]] for s_ in sorted(S_COPIES) if s_ in names)

    # read back: what was saved is what was built
    got = [r for r in load_workbook(out, read_only=True)["Data with Headings"].iter_rows(min_row=4, values_only=True)
           if any(v is not None for v in r)]
    assert len(got) == len(data), (len(got), len(data))
    for g, r in zip(got, data):
        for i, v in enumerate(r):
            gv = g[i] if i < len(g) else None
            assert (num(v) == float(gv or 0)) if i in NUMERIC else ((gv or "") == v), (r, g)

    txt, n, lost = write_load(out, "Data with Headings", 4)
    assert n == len(data), (n, len(data))
    with open(out.parent / "product_customs.csv", "w", encoding="utf-8", newline="") as f:   # SCRUM-374
        w = csv.writer(f)
        w.writerow(["product", "commodity_code", "origin", "check"])
        for x in sorted(customs):
            w.writerow([x, *customs[x]])
            if x in S_COPIES:
                w.writerow([S_COPIES[x], *customs[x]])
    with open(out.parent / "product_drawings.csv", "w", encoding="utf-8", newline="") as f:   # SCRUM-411
        w = csv.writer(f)
        w.writerow(["product", "drawing", "revision", "goes_to"])
        for x in sorted(drawings):
            w.writerow([x, *drawings[x]])
            if x in S_COPIES:                                # a PHANT's S copy carries the same drawing
                w.writerow([S_COPIES[x], *drawings[x]])
    with open(out.parent / "customer_owned.csv", "w", encoding="utf-8", newline="") as f:   # SCRUM-427: stock file reads it
        w = csv.writer(f)
        w.writerow(["product", "access_type"])
        for x in sorted(CUSTOMER_OWNED):
            w.writerow([x, CUSTOMER_OWNED[x]])
    (out.parent / "phant_s_codes.csv").write_text("PHANT product,S copy\n" + "".join(f"{x},{s}\n" for x, s in
                                                  sorted(S_COPIES.items())), encoding="utf-8")
    summary = dict(loaded_not_found=len(loaded_lost), live_shared_codes=len(live_shared), load_file=f"{txt.name} ({n:,} lines" + (f", {lost} characters not in cp850)" if lost else ")"),
                   products=len(data), categories=dict(cats), held=len(held), check=len(check),
                   not_migrated=len(not_migrated), phant=dict(groups), phant_s_copies=len(S_COPIES), category_kept_from_x3=len(kept_cat),
                   customer_owned=f"{len(CUSTOMER_OWNED):,} FGSL ({sum(1 for r in co_rows if r[3] != 'FGSL'):,} changed category)", rates=rate, shared=len(shared))
    if include:
        summary.update(include_found=include_found, include_not_found=include_not_found)
    return out, summary, rows, code


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run_dir")
    ap.add_argument("--today", help="the run's date, yyyymmdd (default today)")
    ap.add_argument("--phant", choices=("usage", "access"), default="access")
    ap.add_argument("--recent-years", type=int, default=2)
    ap.add_argument("--loaded", help="the product file already loaded into X3, or its products.csv: every product in it stays")
    ap.add_argument("--reload", action="store_true", help="Sage X3's products are cleared first: --loaded products take Access's category")
    a = ap.parse_args()
    out, summary, _, _ = build(a.run_dir, a.today, a.phant, a.recent_years, a.loaded, reload=a.reload)
    print(out)
    for k, v in summary.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
