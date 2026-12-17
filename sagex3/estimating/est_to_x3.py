"""Estimating spreadsheet -> Sage X3 import files (EST-10 stage 1, Jira SCRUM-210 / 242-244).

Reads one estimate workbook and writes the same X3
import files the migration kit produces, ready to load in Usage > Imports. Two layouts are read, told
apart by row 10:
  * the estimating template as the estimators use it today (e.g. 12539-04-GA GIFT CARD HEADER, 1 Sep 2026):
    codes in H, no sheet-steel / other-sheet codes, labour by Access department; the parent is the
    Access part code in the labour block (A63), the X3 work centre comes from work_centres.csv and the
    sheet steel from gauge + sheet size against the X3 products' Description 2 / 3 (CR4 unless told);
  * Dave Wright's IMPORT layout (IMPORT.xls), the same sheet with X3 columns added (component code B / I,
    link quantity C, X3 work centre R, run minutes Q).
  * the compact estimate (30 Nov, Dave's MS- estimate): customer / description / drawing in C3:C5, rev F5, unit
    cost F6; materials under "Bill of Materials (Per Unit)" (part code G, qty per unit J, scrap K, value L) down to
    "Total Material Cost"; labour under "Operation" (description C, dept F, qty per unit G, rate per hour H,
    set-up K) down to "Total Labour Cost". Its blocks are found by their headings, not fixed rows.
  * ZSDIITM   the parent product - always written (20 Nov, James): if it is already in X3, X3 rejects that line
              on import, which is expected; the BOM and route still load onto it
  * YA00408BOM its bill of materials: standard materials, wire, sheet steel, other sheet material
  * ZSDIROU2  its route: one operation per labour line, X3 work centre, set-up and run time (minutes)
  * YITC      a NEW product's standard cost (30 Nov, Marc: "generate the product cost files so a new product has a
              cost"): the estimate's unit cost per unit, in the migration's YITC layout. Not written for a product
              X3 already has - its cost is left as X3 has it
Nothing is written to X3. Every line is checked first and the checks are in the workbook:
  component in X3? marked "DONT USE"? work centre valid? quantity > 0? parent new or existing?

Usage:
    python est_to_x3.py <estimate.xls|.xlsx> <out_dir> --products <ZSDIITM_products_MAPPED.xlsx>
        [--parent CODE] [--category FGML] [--rev-in-code]
  --products   the current X3 product list (the latest ZSDIITM file, or an X3 product export with
               the same layout) - every component is checked against it
  --parent     override the parent code (e.g. IMPORT, Dave's test part in X3)
IMPORT layout: the X3 code is the SDI drawing number (E5) (runbook 21.5); the revision (H5) goes in
Description 2. --rev-in-code appends it. Estimating template: the code is the part in A63 (runbook 22.7).
PART NO. BOX (6 Dec, Dave): in every layout, a box labelled "Part No." (or Part Number / Part Code / Parent Part)
in the header rows gives the parent part, and the Drawing No. box is then the SDI drawing number + revision (they
go in Description 2 as "Drg <drawing> Rev <rev>" until the import template has SDI Drawing Number / SDI Revision
Number columns). Without that box the rules above apply, as before.
  The value may also be UNDER the label (7 Dec, Dave: "CELL A5 for the PARENT PART", label in A4).
SEVERAL PARTS (7 Dec, Dave's answers on DAVE5): in the template layout, a code in column A that isn't the parent's is a
sub-part - "WE WILL ALWAYS USE COLUMN A WHEN WE WANT TO CREATE THEM". Each sub-part is its own product with its own BOM
(its materials, sheet, boards) and route (its labour); the parent's BOM lists the sub-parts (code H, qty K). The files
hold every part - sub-parts first, then the parent - so one import of each creates the sub-parts before the parent's BOM
names them. One part (every estimate before DAVE5) gives exactly the same files as before.
  --sheet-material  the material of sheet steel picked by gauge (default CR4; e.g. ZINTEC, Galvanised)

8 Dec (Dave, DAVE8: "had to delete 3 parts as they didn't exist in SAGE"; James: "if a part doesn't exist, they will
be added / created ... we need to try to pattern match"): a component not in Sage X3 is asked of X3 live (est_run.py),
then matched (Matcher: same letters and numbers, leading zeros, a code named in the line's description, the same
description); a near miss STOPs "did you mean"; anything else is CREATED as a new material (RAWML) from the line's
description and cost - first in ZSDIITM and YITC, so it's in X3 before any BOM names it. Until today Marc's 30 Nov
rule was a STOP (set it up in X3 by hand). A line whose description names a different X3 code is a WARN.
"""
import argparse
import collections
import csv
import datetime as dt
import difflib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from openpyxl import Workbook, load_workbook

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "migration" / "rebuild"))
from common import add_sheet, notes, product_code, write_load, x3_text  # noqa: E402

BOM_HEAD = ["ITMREF", "BOMALT", "USESTA", "BOHSTRDAT", "BOHENDDAT", "BASQTY", "QTYCOD", "BOMSEQ", "CPNITMREF",
            "CPNTYP", "LIKQTY"]
BOM_TITLES = ["Parent Product", "BOM Code", "Use Status", "Valid from", "Valid to", "Base Quantity",
              "Management Unit", "Sequence", "Component", "Component Type", "Link Quantity"]
ROU_H1 = ["ROUTING"] * 6 + ["ROUOPE"] * 5
ROU_H2 = ["ITMREF", "ROUALT", "FCY", "USESTA", "TIMUOMCOD", "WORTYP", "OPENUM", "WST", "ROODES", "SETTIM", "OPETIM"]
ROU_H3 = ["Routing", "Routing Code", "Site", "Use Status", "Time Unit", "Work Order Management Mode", "Operation",
          "Main Work Centre", "Operation Description", "Setup Time", "Run Time"]
ITM_H1 = ["ITMMASTER"] * 12 + ["ITMSALES"]
ITM_H2 = ["TCLCOD", "ITMREF", "ITMDES1", "ITMDES2", "ITMDES3", "STU", "PUU", "PUUSTUCOE", "SAU", "SAUSTUCOE",
          "WEU", "ITMWEI", "BASPRI"]
ITM_H3 = ["Category", "Product", "Description", "Description 2", "Description 3", "Stock unit", "Purchase Unit",
          "PUR-STK Conversion", "Sales Unit", "SAL-STK Conversion", "Weight Unit", "Item Weight", "Base Price"]
PLACEHOLDER = re.compile(r"(?i)^description of labour \d+$")
CARRIAGE = re.compile(r"(?i)^(delivery|carriage|freight|transport|shipping|courier)\b")
# the standard cost file - the migration's YITC layout, as loaded with 0 errors (build_yitc.py)
YITC_H2 = ["Line Indicator", "STOFCY", "ITMREF", "CSTTYP", "ITCSEQ", "ITCDAT", "ITCSTRDAT", "ITCENDDAT", "FIYNUM",
           "MATCST", "CLCQTY", "MATLEVCST"]
YITC_H3 = ["Line Indicator", "Site", "Product", "Cost Type", "Sequence no.", "Date Calculated", "To", "To",
           "Fiscal year", "Material Cost", "Calculation Quantity", "Material Cost Level"]


def yitc_row(code, unit_cost, today=None):
    """One YITC line: the migration's hard-coded values (site S01A, cost type 1, sequence 1, calculation quantity
    100), dated for the financial year (calendar year) the product is created in. X3 fiscal year 3 was 2026 in the
    migration; later years count on from it (Acuity confirmed 30 Nov: 2027 is fiscal year 4; YITC is the template)."""
    y = (today or __import__("datetime").date.today()).year
    c = round(float(unit_cost), 4)
    return ["I", "S01A", code, 1, 1, int(f"{y}0101"), int(f"{y}0101"), int(f"{y}1231"), 3 + (y - 2026), c, 100, c]


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def clean(v, places=6):
    f = round(num(v), places)
    return int(f) if f.is_integer() else f


def code_text(v):
    """A part-code cell as text (2 Dec, Dave: part codes not matching). Old .xls estimates give every number as a
    float, so a code typed as a number (11673) came back as '11673.0', which the code rule turned into '11673-0' -
    never an X3 product. Whole numbers lose the '.0'."""
    if v is None or isinstance(v, bool):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


# 6 Dec (Dave, 2 Dec: "Importer is using DRAWING NUMBER box on the estimate for identifying the PARENT PART. We will
# need that box to import the SDI Drawing Number + SDI Revision Number into SAGE from the estimate. How about we use
# this cell when importing for the PARENT PART?"). The parent part gets its own box, found by its LABEL, not a fixed
# cell, so it works wherever the box is put in the header and in every layout.
PART_LABEL = re.compile(r"^(sdi )?(parent )?part( no| number| num| code| ref)?$")
HEAD_LABEL = re.compile(r"^(customer|description|drawing( no| number)?|rev(ision)?|quantity|qty|unit cost|date|"
                        r"prepared by|sell)$")
COLS = "ABCDEFGHIJKLMN"


def _label(v):
    """A header label, made comparable: lower case, '#' read as 'no', full stops, colons and extra spaces dropped."""
    t = re.sub(r"[.:]", " ", str(v or "").lower().replace("#", " no "))
    return re.sub(r"\s+", " ", t).strip()


def part_no_box(ws):
    """The estimate's Part No. box, if it has one: (label cell, value cell, value). The label is looked for in the
    header rows 1-8 (the materials' own "Part code" column heading is on row 10, so it is never taken); the value is
    the first filled cell to its right, up to four columns along, stopping at another label - or, if there's nothing
    there, the cell under the label (7 Dec, Dave: "CELL A5 for the PARENT PART", under its label in A4). A blank box
    gives ''. None when there is no such label - the estimate is read as before."""
    v = lambda a: ws[a].value
    blank = lambda x: x in (None, "") or not str(x).strip()
    is_label = lambda x: bool(HEAD_LABEL.match(_label(x)) or PART_LABEL.match(_label(x)))
    for r in range(1, 9):
        for i, c in enumerate(COLS):
            if not PART_LABEL.match(_label(v(f"{c}{r}"))):
                continue
            for c2 in COLS[i + 1:i + 5]:
                x = v(f"{c2}{r}")
                if blank(x):
                    continue
                if is_label(x):
                    break                                    # the next label: nothing beside it
                return f"{c}{r}", f"{c2}{r}", code_text(x)
            below = v(f"{c}{r + 1}")
            if not blank(below) and not is_label(below):     # the part code under its label (Dave's DAVE5: A4 / A5)
                return f"{c}{r}", f"{c}{r + 1}", code_text(below)
            return f"{c}{r}", COLS[i + 1] + str(r) if i + 1 < len(COLS) else "", ""
    return None


DRAWINGS_CSV = os.environ.get("DRAWINGS_CSV", r"C:\ProgramData\SDI\drawings\product_drawings.csv")


def record_drawing(code, drawing, rev, source):
    """14 Dec: the drawing register - product, drawing, revision - that Live Orders reads (Sage X3's SDI Drawing Number /
    Revision aren't in its API). The latest estimate for a part wins. Only on the server (or where DRAWINGS_CSV is set)."""
    if not (os.environ.get("DRAWINGS_CSV") or os.name == "nt"):
        return
    import csv
    f = Path(DRAWINGS_CSV)
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        rows = {}
        if f.exists():
            for r in csv.DictReader(open(f, encoding="utf-8-sig")):
                rows[(r.get("product") or "").strip()] = r
        rows[code] = {"product": code, "drawing": drawing or "", "revision": rev or "",
                      "goes_to": f"estimate {source} {dt.date.today().isoformat()}"}
        tmp = f.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["product", "drawing", "revision", "goes_to"], extrasaction="ignore")
            w.writeheader()
            w.writerows(rows[k] for k in sorted(rows))
        tmp.replace(f)
    except OSError:                                          # the register is a help, never a reason to stop a build
        pass


def sdi_drawing_text(head):
    """'Drg <drawing> Rev <rev>' - what the Drawing No. box carries once the part code has its own box. The drawing
    number without a note in brackets after it (as the template's own drawing rule), to fit Description 2."""
    d = head.get("drawing") or ""
    return ((f"Drg {d}" if d else "") + (f" Rev {head['rev']}" if head.get("rev") else "")).strip()


def col_a_code(v):
    """A part code in column A of the estimating template, or ''. 6 Dec: the standard template keeps calculated numbers
    in column A of its sheet-steel rows (sheets per unit, e.g. 0.0101), and the 2 Dec several-parts check took them as
    part codes - so every single-part estimate with sheet steel stopped ("builds 4 parts" on the Gift Card). Codes in
    column A are text (402179-01-001M, the part code in A63); a number there is never one."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return ""
    return code_text(v)


def x3_code(raw, prods):
    """The X3 code for a part code from the estimate (2 Dec): the code as typed (upper case) when X3 has it - a
    material made by hand in X3 can keep a '/' or '.' that the migration's rule changes - else the migration's rule
    (spaces, &, / ...), which is how every migrated product was coded."""
    typed = code_text(raw).upper()
    return typed if typed and typed in prods else product_code(code_text(raw))


NEW_MATERIAL = "RAWML"           # 8 Dec: the category a material the estimate creates gets (bought in, on BOMs)
# 8 Dec (Dave: "make our sub parts PHANTOMS - on DAVE8 it's putting them in as FGML"; Marc Davies, Acuity: "Yes,
# sub-assemblies will be PHANT as standard. If you ever need to make a sub assembly in the future and hold stock of it,
# then it will be given a different part number and exist separately to the PHANT version (the stocked one FGML)")
SUB_CATEGORY = "PHANT"


def _alnum(s):
    return re.sub(r"[^A-Z0-9]", "", str(s or "").upper())


def _nozero(s):
    return re.sub(r"\d+", lambda m: str(int(m.group())), _alnum(s))


def _split30(text):
    """Text into Sage X3's two 30-character description boxes, at a space where it can (8 Dec: 'QUADRANT TRI' / 'M')."""
    out, cur = ["", ""], 0
    for w in str(text or "").split():
        while cur < 2:
            cand = (out[cur] + " " + w).strip()
            if len(cand) <= 30:
                out[cur] = cand
                break
            if not out[cur]:                                   # one word longer than the box: cut it
                out[cur], w = w[:30], w[30:]
                if not w:
                    break
            cur += 1
    return out[0], out[1]


NOTE_CODE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9.\-/]*\d[A-Za-z0-9]*)")


class Matcher:
    """8 Dec (Dave, DAVE8: "had to delete 3 parts as they didn't exist in SAGE"; James: "we need to try to pattern
    match"). A component code that isn't in Sage X3 as typed, or by the migration's code rule (x3_code), is matched
    against the product list in this order - the first that finds exactly ONE product wins:
      1. the same letters and numbers, whatever the dots, dashes, spaces or slashes (BOP-METAL-0064 -> BOPMETAL0064)
      2. the same, ignoring leading zeros in the numbers (FIXING068 -> FIXING68)
      3. a code named at the start of the estimate's own description for the line ('FIXING1122 - 4.0 x 10mm ...')
      4. the same description as one Sage X3 product (the estimate's text, without that code)
    Failing those, a code whose digits are the same and letters nearly so (FIXNG542 for FIXING542) is a typo: STOP,
    "did you mean". Anything else is a genuinely new material (est_to_x3.build creates it)."""

    def __init__(self, prods):
        self.prods = prods
        self.by_alnum, self.by_nozero, self.by_desc = (collections.defaultdict(set) for _ in range(3))
        for c, v in prods.items():
            self.by_alnum[_alnum(c)].add(c)
            self.by_nozero[_nozero(c)].add(c)
            d = _alnum(v[1] if isinstance(v, (tuple, list)) and len(v) > 1 else "")
            if len(d) >= 8:
                self.by_desc[d].add(c)

    def note_code(self, note):
        """A code at the start of the estimate's description, if Sage X3 has it: (code, the rest of the text)."""
        m = NOTE_CODE.match(str(note or ""))
        if not m:
            return None, str(note or "").strip()
        rest = re.sub(r"^[\s\-–:]+", "", str(note)[m.end():]).strip()
        tok = m.group(1)
        hit = x3_code(tok, self.prods)
        if hit not in self.prods:
            one = self.by_alnum.get(_alnum(tok), set())
            hit = next(iter(one)) if len(one) == 1 else None
        return hit, rest

    def find(self, raw, note=""):
        """-> (code, level, why) for an existing product; (None, 'STOP', 'did you mean ...') for a typo; or None."""
        one = lambda s: next(iter(s)) if len(s) == 1 else None
        c = one(self.by_alnum.get(_alnum(raw), set()))
        if c:
            return c, "INFO", f"Sage X3's {c} - the same letters and numbers; only the dots, dashes or spaces differ"
        c = one(self.by_nozero.get(_nozero(raw), set()))
        if c:
            return c, "WARN", f"Sage X3's {c} - the same apart from leading zeros: check it's the right part"
        c, rest = self.note_code(note)
        if c:
            return c, "WARN", f"Sage X3's {c}, named in the estimate's description ('{str(note).strip()[:60]}'): check"
        c = one(self.by_desc.get(_alnum(rest), set())) if len(_alnum(rest)) >= 8 else None
        if c:
            return c, "WARN", f"Sage X3's {c} has the same description ('{self.prods[c][1]}'): check it's the right part"
        key, digits = _alnum(raw), re.sub(r"\D", "", str(raw))
        if digits:
            pool = [x for x in self.prods if re.sub(r"\D", "", x) == digits and x[:1] == str(raw).strip()[:1].upper()]
            near = difflib.get_close_matches(key, [_alnum(x) for x in pool], n=3, cutoff=0.8)
            back = {_alnum(x): x for x in pool}
            if near:
                return None, "STOP", "did you mean " + " or ".join(back[n] for n in near) + "?"
        return None


def open_estimate(path):
    path = Path(path)
    if path.suffix.lower() == ".xls":                       # old Excel: values only
        return _xls_estimate(path)
    wb = load_workbook(path, data_only=True)
    if "Estimate" not in wb.sheetnames:
        raise SystemExit(f"{path.name} has no 'Estimate' sheet (it has: {', '.join(wb.sheetnames)}) - is it an estimate?")
    return wb["Estimate"]


def _xls_estimate(path):
    """An old .xls estimate. With xlrd (pip install xlrd) its saved values are copied into an in-memory sheet, cell
    for cell - no LibreOffice needed on the portal server (20 Nov). Without xlrd, LibreOffice converts it, as before."""
    try:
        import xlrd
    except ImportError:
        xlrd = None
    if xlrd:
        book = xlrd.open_workbook(str(path))
        names = book.sheet_names()
        if "Estimate" not in names:
            raise SystemExit(f"{path.name}: no 'Estimate' sheet (sheets: {', '.join(names)})")
        src = book.sheet_by_name("Estimate")
        ws = Workbook().active
        ws.title = "Estimate"
        for r in range(src.nrows):
            for c in range(src.ncols):
                cell = src.cell(r, c)
                if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    continue
                val = cell.value
                if cell.ctype == xlrd.XL_CELL_ERROR:
                    val = xlrd.error_text_from_code.get(val, "#ERR")
                elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                    val = bool(val)
                ws.cell(r + 1, c + 1, val)
        return ws
    tmp = Path(tempfile.mkdtemp())
    try:
        subprocess.run(["soffice", "--headless", "--convert-to", "xlsx", "--outdir", str(tmp), str(path)],
                       check=True, capture_output=True, timeout=180)
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        raise SystemExit(f"Can't read the old .xls estimate: install xlrd (python -s -m pip install xlrd) "
                         f"or LibreOffice, or save it as .xlsx ({e.__class__.__name__})")
    return load_workbook(tmp / (path.stem + ".xlsx"), data_only=True)["Estimate"]


def _x3_api_products(path):
    """products.json from the X3 API pull (x3_api.py: code, productCategory.code, localizedDescription1-3) - the live
    product list, so an estimate is checked against Sage X3 itself, not a migration file (20 Nov)."""
    import json
    rows = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    rows = rows if isinstance(rows, list) else rows.get("rows", [])
    g = lambda r, *k: next((r[x] for x in k if r.get(x) not in (None, "")), "")
    return [(str(g(r, "code", "ITMREF")).strip(), g(r, "productCategory.code", "TCLCOD"),
             g(r, "localizedDescription1", "ITMDES1"), g(r, "localizedDescription2", "ITMDES2"),
             g(r, "localizedDescription3", "ITMDES3")) for r in rows if g(r, "code", "ITMREF")]


def x3_products(path):
    if str(path).lower().endswith(".json"):
        return {c: (cat, d1 or "") for c, cat, d1, d2, d3 in _x3_api_products(path)}
    ws = load_workbook(path, read_only=True)["Data with Headings"]
    return {str(r[1]).strip(): (r[0], r[2] or "") for r in ws.iter_rows(min_row=4, values_only=True) if r and r[1]}


def x3_work_centres():
    with open(HERE.parent / "migration" / "rebuild" / "work_centres.csv") as f:
        rows = [r for r in csv.DictReader(f) if r["x3_work_centre"] != "x3_work_centre"]
    return {r["x3_work_centre"].strip() for r in rows if r["x3_work_centre"].strip()}


def access_work_centres():
    """Access department (as the estimate's Dept. column) -> X3 work centre, the migration's own map."""
    with open(HERE.parent / "migration" / "rebuild" / "work_centres.csv") as f:
        return {r["access_work_centre"].strip(): r["x3_work_centre"].strip() for r in csv.DictReader(f)
                if r["x3_work_centre"].strip() and r["x3_work_centre"] != "x3_work_centre"}


def sheet_index(path):
    """(sheet length, width, gauge) -> [(X3 code, material)] from Description 2 / 3, e.g. '2500 x 1250 x 1.2mm CR4'."""
    idx = {}
    if str(path).lower().endswith(".json"):                              # the X3 API product list
        rows, ref, des = [(c, d2, d3) for c, cat, d1, d2, d3 in _x3_api_products(path)], 0, (1, 2)
    else:
        ws = load_workbook(path, read_only=True)["Data with Headings"]
        rows = ws.iter_rows(values_only=True)
        h2 = next(r for r in rows if r and "ITMREF" in r)                # the X3 field-name row
        ref, des = h2.index("ITMREF"), (h2.index("ITMDES2"), h2.index("ITMDES3"))
    for r in rows:
        if r and str(r[ref] or "").startswith("SHEETMETAL"):
            m = re.search(r"(\d+)\s*[xX]\s*(\d+)\s*(?:mm)?\s*[xX]\s*([\d.]+)\s*(?:mm)?\s*(.*)", " ".join(str(r[i] or "") for i in des))
            if m:
                idx.setdefault((int(m[1]), int(m[2]), float(m[3])), []).append((str(r[ref]), m[4].strip(" -") or "?"))
    return idx


# The standard template's rows - used when an estimate's block headings can't all be found.
TEMPLATE_ROWS = dict(std=(11, 25), wire=(28, 35), sheet=(38, 48), other=(51, 58), lab=(63, 102), totmat=59, totlab=103)
BLOCK_HEADS = [("std", r"standard materials?"), ("wire", r"wire"), ("sheet", r"sheet steel"), ("other", r"other sheet( material)?"),
               ("totmat", r"total material cost"), ("lab", r"labour"), ("totlab", r"total labour cost")]
HEADER_WORDS = ("bill of material", "part description", "operation", "part code", "qty per unit")
LETTERS = [chr(65 + i) for i in range(26)]                    # A..Z: the columns looked at for headings
# 17 Dec (James: "make the columns flexible too"): each column of a block is found by its heading in the block's
# column-heading row (the row under the block heading); the letter here is the template's, used only when that
# heading isn't there - and then the check list says so. Headings as in every saved estimate (TES-401912-21, DAVE4/5/8,
# giftcard): Bill of Materials / Part code / Qty Per Unit / Scrap % / Total Value; Part Description / Qty Per Unit /
# Gauge / Length / Part Code / Kgs / Scrap % / Cost; ... Part Length / Part Width / Gauge / Sheet Length / Sheet Width /
# Qty Per Sheet / Cost Per Part; Operation / Part Description / Dept. / Qty Per Unit / Rate Per Hour / Set Up (Mins) /
# Total Value.
BLOCK_COLS = {
    "std": [("desc", r"bill of materials?\b.*", "C"), ("code", r"part code", "H"), ("qty", r"qty per unit", "K"),
            ("scrap", r"scrap\s*%?", "L"), ("value", r"total value", "M")],
    "wire": [("desc", r"part description", "C"), ("count", r"qty per unit", "E"), ("gauge", r"gauge", "F"),
             ("length", r"length", "G"), ("code", r"part code", "H"), ("qty", r"kgs?", "K"), ("scrap", r"scrap\s*%?", "L"),
             ("value", r"cost", "M")],
    "sheet": [("desc", r"part description", "C"), ("count", r"qty per unit", "E"), ("plen", r"part length", "F"),
              ("pwid", r"part width", "G"), ("gauge", r"gauge", "H"), ("slen", r"sheet length", "I"),
              ("swid", r"sheet width", "J"), ("per", r"qty per sheet", "K"), ("scrap", r"scrap\s*%?", "L"),
              ("value", r"cost per part", "M")],
    "other": [("desc", r"part description", "C"), ("count", r"qty per unit", "D"), ("plen", r"part length", "E"),
              ("pwid", r"part width", "F"), ("per", r"qty per sheet", "J"), ("scrap", r"scrap\s*%?", "K"),
              ("value", r"cost per part", "M")],
    "lab": [("op", r"operation", "C"), ("text", r"part description", "D"), ("dept", r"dept\.?|department", "G"),
            ("qty", r"qty per unit", "H"), ("rate", r"rate per hour", "I"), ("setup", r"set\s*-?\s*up\b.*", "L"),
            ("value", r"total value", "M")],
}
BLOCK_NAMES = dict(std="Standard materials", wire="Wire", sheet="Sheet steel", other="Other sheet material", lab="Labour")
COL_HEADINGS = {'std': {'desc': 'Bill of Materials', 'code': 'Part code', 'qty': 'Qty Per Unit', 'scrap': 'Scrap %', 'value': 'Total Value'}, 'wire': {'desc': 'Part Description', 'count': 'Qty Per Unit', 'gauge': 'Gauge', 'length': 'Length', 'code': 'Part Code', 'qty': 'Kgs', 'scrap': 'Scrap %', 'value': 'Cost'}, 'sheet': {'desc': 'Part Description', 'count': 'Qty Per Unit', 'plen': 'Part Length', 'pwid': 'Part Width', 'gauge': 'Gauge', 'slen': 'Sheet Length', 'swid': 'Sheet Width', 'per': 'Qty Per Sheet', 'scrap': 'Scrap %', 'value': 'Cost Per Part'}, 'other': {'desc': 'Part Description', 'count': 'Qty Per Unit', 'plen': 'Part Length', 'pwid': 'Part Width', 'per': 'Qty Per Sheet', 'scrap': 'Scrap %', 'value': 'Cost Per Part'}, 'lab': {'op': 'Operation', 'text': 'Part Description', 'dept': 'Dept.', 'qty': 'Qty Per Unit', 'rate': 'Rate Per Hour', 'setup': 'Set Up (Mins)', 'value': 'Total Value'}}   # the template's heading for each column, for the messages


def _norm(x):
    return re.sub(r"\s+", " ", str(x or "").strip().lower())


def heading_column(ws):
    """The column holding the block headings: wherever 'Standard Materials' is (column C in the template), so a
    template moved left or right is still read. None if there's no such heading."""
    for r in range(1, min(ws.max_row, 60) + 1):
        for c in LETTERS[:10]:
            if re.fullmatch(BLOCK_HEADS[0][1] + r"(\s*\(.*)?:?", _norm(ws[f"{c}{r}"].value)):
                return c
    return None


def template_blocks(ws):
    """2 Dec (James: "we have to match the data based off other indicators as the rows won't always match a standard
    layout of row numbers"): each block's rows from its heading (Standard Materials, Wire, Sheet Steel, Other Sheet
    Material, Total Material Cost, Labour, Total Labour Cost) to the next heading, skipping the column-heading row
    under it. 17 Dec: the headings are looked for in whichever column holds 'Standard Materials' (C in the template).
    If a needed heading is missing, the standard template's fixed rows are used, and the totals check (read_template)
    stops anything that doesn't add up. Returns (rows, how); rows["hc"] is the heading column, rows["hdr"] each
    block's column-heading row (or None)."""
    v = lambda a: ws[a].value
    hc = heading_column(ws) or "C"
    at = {}
    for r in range(1, ws.max_row + 1):
        t = _norm(v(f"{hc}{r}"))
        for key, pat in BLOCK_HEADS:
            if key not in at and re.fullmatch(pat + r"(\s*\(.*)?:?", t):
                at[key] = r

    def head_row(r):                                         # r is a column-heading row if it has the template's words
        words = " ".join(_norm(v(f"{c}{r}")) for c in LETTERS[:16])
        return any(w in words for w in HEADER_WORDS)
    # 17 Dec (Dave, TES-401912-21): an estimate with no Other Sheet Material block fell back to the fixed rows and read
    # labour from row 63 when it started at 60 - only the last of 4 operations loaded. Wire, Sheet Steel and Other Sheet
    # Material are optional now: a block whose heading isn't there is empty, and each block ends at the next heading found.
    need = ("std", "totmat", "lab", "totlab")
    if not all(k in at for k in need) or not (at["std"] < at["totmat"] < at["lab"] < at["totlab"]):
        rows = dict(TEMPLATE_ROWS, hc=hc)
        rows["hdr"] = {k: (rows[k][0] - 1 if head_row(rows[k][0] - 1) else None) for k in BLOCK_COLS}
        return rows, "the standard template's rows (not every block heading was found)"
    for k in ("wire", "sheet", "other"):                     # an optional heading must sit between the material headings
        if k in at and not at["std"] < at[k] < at["totmat"]:
            del at[k]
    found = sorted(at.values())
    end = lambda k: next(r for r in found if r > at[k]) - 1
    rows, hdr = {}, {}
    for k in ("std", "wire", "sheet", "other", "lab"):
        if k not in at:
            rows[k], hdr[k] = (1, 0), None
            continue
        h = at[k] + 1 if head_row(at[k] + 1) else None
        rows[k] = ((h or at[k]) + 1, end(k))
        hdr[k] = h
    rows.update(totmat=at["totmat"], totlab=at["totlab"], hc=hc, hdr=hdr)
    gone = [n for k, n in (("wire", "Wire"), ("sheet", "Sheet Steel"), ("other", "Other Sheet Material")) if k not in at]
    return rows, ("found by their headings" + (f" in column {hc}" if hc != "C" else "")
                  + (f" (no {', '.join(gone)} block)" if gone else ""))


def block_columns(ws, hdr_row, key):
    """{field: column letter} for one block, each found by its heading in the block's column-heading row; the
    template's letter where the heading isn't there. Returns (cols, defaulted field names)."""
    cells = {c: _norm(ws[f"{c}{hdr_row}"].value) for c in LETTERS} if hdr_row else {}
    cols, dflt = {}, []
    for field, pat, letter in BLOCK_COLS[key]:
        hit = next((c for c in LETTERS if cells.get(c) and re.fullmatch(pat, cells[c].rstrip(":"))), None)
        cols[field] = hit or letter
        if not hit:
            dflt.append(field)
    return cols, dflt


HEAD_LABELS = [("customer", r"customer", "D3"), ("description", r"description", "D4"),
               ("drawing", r"drawing( no\.?| number)?", "D5"), ("rev", r"rev(ision)?\.?( no\.?)?", "G5"),
               ("quantity", r"quantity|qty", "D6"), ("unit_cost", r"unit cost", "G6")]


def header_cells(ws):
    """17 Dec: the header boxes (Customer, Description, Drawing No., Rev, Quantity, Unit Cost) by their labels in rows
    1-8 - the value is the cell to the right of the label. The template's cells (D3, D4, D5, G5, D6, G6) otherwise."""
    out = {}
    for name, pat, dflt in HEAD_LABELS:
        hit = None
        for r in range(1, 9):
            for i, c in enumerate(LETTERS[:-1]):
                if re.fullmatch(pat, _norm(ws[f"{c}{r}"].value).rstrip(":")):
                    hit = f"{LETTERS[i + 1]}{r}"
                    break
            if hit:
                break
        out[name] = hit or dflt
    return out


def is_template(ws):
    """The estimating template as used today: 'Part code' in H10 (as always), or - 17 Dec, columns moved - the four
    block headings (Standard Materials, Total Material Cost, Labour, Total Labour Cost) found in one column."""
    if _norm(ws["H10"].value) == "part code":
        return True
    if is_compact(ws) or not heading_column(ws):              # Dave's compact estimate keeps its own reader
        return False
    R, how = template_blocks(ws)
    return how.startswith("found by their headings")


def read_template(ws, sheets, wcmap, material="CR4"):
    """The estimating template as used today. Same blocks one column to the left, no X3 columns. 17 Dec: blocks found
    by their headings in any column, and each column by its heading (BLOCK_COLS)."""
    v = lambda a: ws[a].value
    R, how = template_blocks(ws)
    C, dflt = {}, {}
    for k in BLOCK_COLS:
        C[k], dflt[k] = block_columns(ws, R["hdr"].get(k), k)
    H = header_cells(ws)
    drawing = code_text(v(H["drawing"]))
    head = dict(drawing=re.sub(r"\s*\(.*\)\s*$", "", drawing), drawing_full=drawing, rev=code_text(v(H["rev"])),
                description=str(v(H["description"]) or "").strip(), customer=str(v(H["customer"]) or "").strip(),
                quantity=v(H["quantity"]), unit_cost=v(H["unit_cost"]), material=v(f"{C['std']['value']}{R['totmat']}"),
                labour=v(f"{C['lab']['value']}{R['totlab']}"), layout="Estimating template",
                dcell=f"{H['drawing']} / {H['rev']}")
    pre, bom = [], []
    # 7 Dec (Dave): the part a row belongs to, from column A. 17 Dec: A is two columns left of the block headings (C in
    # the template), so if the whole template moves, the part codes are still read from where they moved to.
    pc = LETTERS[max(0, LETTERS.index(R["hc"]) - 2)]
    head["parts_col"] = pc
    own = lambda r: col_a_code(v(f"{pc}{r}"))
    c = C["std"]                                             # standard materials: code, qty per unit, scrap
    for r in range(R["std"][0], R["std"][1] + 1):
        if v(f"{c['code']}{r}"):
            bom.append(dict(block="Standard materials", cell=f"{c['code']}{r}", code=code_text(v(f"{c['code']}{r}")),
                            qty=v(f"{c['qty']}{r}"), scrap=v(f"{c['scrap']}{r}"), cost=v(f"{c['value']}{r}"),
                            note=str(v(f"{c['desc']}{r}") or ""), row=r, text=str(v(f"{c['desc']}{r}") or "").strip(),
                            qty_cell=f"{c['qty']}{r}", scrap_cell=f"{c['scrap']}{r}", owner=own(r)))
        elif v(f"{c['desc']}{r}") and num(v(f"{c['qty']}{r}")) > 0:
            if CARRIAGE.match(str(v(f"{c['desc']}{r}")).strip()):  # 7 Dec (DAVE5 row 19): delivery is a cost, not a material
                pre.append(["WARN", f"{c['code']}{r}", f"'{str(v(c['desc'] + str(r))).strip()}': no part code, so it isn't on the BOM",
                            "delivery / carriage is a cost in the estimate, not a material Sage X3 issues to a works "
                            f"order. If it should be on the BOM, type its part code in {c['code']}"])
            else:
                pre.append(["STOP", f"{c['code']}{r}", f"'{v(c['desc'] + str(r))}': no part code",
                            f"Standard materials - type the code in {c['code']}"])
    c = C["wire"]                                            # wire: code (gauge table), kg per unit
    for r in range(R["wire"][0], R["wire"][1] + 1):
        if num(v(f"{c['count']}{r}")) > 0:
            bom.append(dict(block="Wire", cell=f"{c['code']}{r}", code=code_text(v(f"{c['code']}{r}")), qty=v(f"{c['qty']}{r}"),
                            scrap=v(f"{c['scrap']}{r}"), cost=v(f"{c['value']}{r}"),
                            note=f"gauge {v(c['gauge'] + str(r))} x {v(c['length'] + str(r))}mm x {v(c['count'] + str(r))}",
                            row=r, text=str(v(f"{c['desc']}{r}") or "").strip(), qty_cell=f"{c['qty']}{r}",
                            scrap_cell=f"{c['scrap']}{r}", owner=own(r)))
    c = C["sheet"]                                           # sheet steel: no code - gauge, sheet size, parts per sheet
    for r in range(R["sheet"][0], R["sheet"][1] + 1):
        if num(v(f"{c['count']}{r}")) > 0:
            per = num(v(f"{c['per']}{r}"))
            key = (int(num(v(f"{c['slen']}{r}"))), int(num(v(f"{c['swid']}{r}"))), round(num(v(f"{c['gauge']}{r}")), 2))
            cands = sheets.get(key, [])
            pick = [x for x, m in cands if m.upper() == material.upper()]
            note = (f"{v(c['desc'] + str(r))}: {v(c['plen'] + str(r))} x {v(c['pwid'] + str(r))}mm from {key[0]} x {key[1]} x "
                    f"{key[2]}mm, {per:g} per sheet")
            if len(pick) == 1:
                pre.append(["INFO", f"{c['gauge']}{r}", f"Sheet {key[0]} x {key[1]} x {key[2]}mm {material} -> {pick[0]}",
                            "other materials in X3: " + (", ".join(f"{x} {m}" for x, m in cands if x != pick[0]) or "none")])
            elif not all(key):                                # 2 Dec (Dave, 11941): a row with no gauge / sheet size
                pre.append(["STOP", f"{c['gauge']}{r}", f"Sheet steel row {r}: no "
                            + " and no ".join(w for w, q in ((f"gauge ({c['gauge']})", key[2]),
                                                             (f"sheet length ({c['slen']})", key[0]),
                                                             (f"sheet width ({c['swid']})", key[1])) if not q)
                            + f" - read as {key[0]} x {key[1]} x {key[2]}mm",
                            "fill the gauge and sheet size; or, if it isn't sheet steel (a tube, a bar), list it under "
                            "Standard materials with its part code"])
            else:
                pre.append(["STOP", f"{c['gauge']}{r}", f"Sheet {key[0]} x {key[1]} x {key[2]}mm {material}: "
                            + ("no X3 sheet" if not pick else f"{len(pick)} X3 sheets ({', '.join(pick)})"),
                            "X3 has: " + (", ".join(f"{x} {m}" for x, m in cands) or "nothing that size")])
            bom.append(dict(block="Sheet steel", cell=f"{c['gauge']}{r}", code=pick[0] if len(pick) == 1 else "",
                            qty=num(v(f"{c['count']}{r}")) / per if per else 0, scrap=v(f"{c['scrap']}{r}"),
                            cost=v(f"{c['value']}{r}"), note=note, row=r, text=str(v(f"{c['desc']}{r}") or "").strip(),
                            parts=num(v(f"{c['count']}{r}")), per=per,
                            size=f"{clean(v(c['plen'] + str(r)))} x {clean(v(c['pwid'] + str(r)))}mm", sheet=key,
                            material=material, scrap_cell=f"{c['scrap']}{r}", owner=own(r)))
    c = C["other"]                                           # other sheet material: no code column
    for r in range(R["other"][0], R["other"][1] + 1):
        if num(v(f"{c['count']}{r}")) > 0:
            txt = str(v(f"{c['desc']}{r}") or "").strip()
            per = num(v(f"{c['per']}{r}"))
            first = re.split(r"[\s\-]+", txt)[0] if txt else ""
            bom.append(dict(block="Other sheet material", cell=f"{c['desc']}{r}", code=first,
                            qty=num(v(f"{c['count']}{r}")) / per if per else 0, scrap=v(f"{c['scrap']}{r}"),
                            cost=v(f"{c['value']}{r}"),
                            note=f"{txt}: {v(c['plen'] + str(r))} x {v(c['pwid'] + str(r))}mm, {per:g} per sheet",
                            row=r, text=txt, parts=num(v(f"{c['count']}{r}")), per=per, scrap_cell=f"{c['scrap']}{r}",
                            owner=own(r)))
            pre.append(["WARN", f"{c['desc']}{r}", f"Other sheet material: code taken from the description ('{first}')",
                        "the template has no code column for this block - check it"])
    ops, parent = [], ""
    c = C["lab"]                                             # labour: type, text, Access dept, qty, rate per hour, set-up
    for r in range(R["lab"][0], R["lab"][1] + 1):
        parent = parent or col_a_code(v(f"{pc}{r}"))
        if v(f"{c['op']}{r}") and num(v(f"{c['qty']}{r}")) > 0 and num(v(f"{c['rate']}{r}")) > 0:
            dept = str(v(f"{c['dept']}{r}") or "").strip()
            ops.append(dict(cell=f"{c['dept']}{r}", parent="", labour=str(v(f"{c['op']}{r}")).strip(),
                            text=str(v(f"{c['text']}{r}") or "").strip(), wc=wcmap.get(dept, ""), dept=dept,
                            run=60 / num(v(f"{c['rate']}{r}")) * num(v(f"{c['qty']}{r}")), setup=num(v(f"{c['setup']}{r}")),
                            seq=None, row=r, rate=num(v(f"{c['rate']}{r}")), per_unit=num(v(f"{c['qty']}{r}")),
                            how=(f"60 ÷ {clean(v(c['rate'] + str(r)))} per hour ({c['rate']}{r}) × "
                                 f"{clean(v(c['qty'] + str(r)))} per unit ({c['qty']}{r})"),
                            setup_cell=f"{c['setup']}{r}", owner=own(r)))
    head["labour_parent"] = parent
    head["labour_first"] = R["lab"][0]
    span = lambda k: f"{R[k][0]}-{R[k][1]}" if R[k][0] <= R[k][1] else "none"
    head["blocks"] = (f"{how}: standard materials {span('std')}, wire {span('wire')}, sheet steel {span('sheet')}, "
                      f"other sheet material {span('other')}, labour {span('lab')}")
    pre.insert(0, ["INFO", "Blocks", "Rows read - " + head["blocks"], "each block is found by its heading, so added or "
                   "removed rows (or a moved column) don't matter"])
    used = [k for k in BLOCK_COLS if R[k][0] <= R[k][1]]
    moved = [f"{BLOCK_NAMES[k]}: " + ", ".join(f"{COL_HEADINGS[k][f]} in {C[k][f]}" for f, _, d in BLOCK_COLS[k] if C[k][f] != d)
             for k in used if any(C[k][f] != d for f, _, d in BLOCK_COLS[k])]
    pre.insert(1, ["INFO", "Columns", "Columns found by their headings" + (" - moved from the template: " + "; ".join(moved)
                                                                           if moved else ", as in the template"),
                   "each column is read where its heading is, so a moved or added column doesn't matter"])
    for k in used:                                           # a block with a heading row but a heading missing
        if R["hdr"].get(k) and dflt[k]:
            pre.append(["WARN", f"row {R['hdr'][k]}", f"{BLOCK_NAMES[k]}: no heading for "
                        + ", ".join(f"'{COL_HEADINGS[k][f]}' (read from column {C[k][f]}, the template's)" for f in dflt[k]),
                        "check that column, or put the template's heading back"])
    # 17 Dec: the lines read must add up to the estimate's own totals. If they don't, rows were missed (a changed
    # layout) - a STOP, never a half route or BOM loaded into Sage X3 as READY. The totals are found by their own
    # headings, so the check still holds when the blocks fell back to the fixed rows (that fallback is what read only
    # row 63 of Dave's labour); "Total ..." rows inside a block are never counted. Each block's value column is its own.
    hc = R["hc"]
    is_total = lambda r: _norm(v(f"{hc}{r}")).startswith("total")
    tot_at = {}
    for r in range(1, ws.max_row + 1):
        t = _norm(v(f"{hc}{r}"))
        for key, pat in (("totmat", r"total material cost"), ("totlab", r"total labour cost")):
            if key not in tot_at and re.match(pat, t):
                tot_at[key] = r
    mv = lambda k, r: num(v(f"{C[k]['value']}{r}"))
    for label, keys, tot, tcol in (("Labour", ("lab",), "totlab", "lab"),
                                   ("Materials", ("std", "wire", "sheet", "other"), "totmat", "std")):
        got = sum(mv(k, r) for k in keys for r in range(R[k][0], R[k][1] + 1) if not is_total(r))
        R_tot = tot_at.get(tot, R[tot])
        want = mv(tcol, R_tot)
        if want and abs(got - want) > max(0.01, 0.002 * abs(want)):
            pre.append(["STOP", f"{C[tcol]['value']}{R_tot}", f"{label}: the rows read add up to {got:,.4f} a unit, but "
                        f"the estimate's total ({C[tcol]['value']}{R_tot}) is {want:,.4f}", "some rows weren't read - the "
                        "layout may have changed. Send the estimate to James Gray; nothing can be published from it"])
    lost = [r for r in range(R["lab"][0], R["lab"][1] + 1)
            if mv("lab", r) and not is_total(r) and r not in {o["row"] for o in ops}]
    if lost:
        pre.append(["WARN", "Labour", f"Labour rows with a value but not read as an operation: {', '.join(map(str, lost))}",
                    f"an operation needs a type in {c['op']}, a quantity per unit in {c['qty']} and a rate per hour in "
                    f"{c['rate']}"])
    # 2 Dec (Dave, DAVE4 / DAVE5): an estimate that builds several parts - each made part, joinery part and sub-assembly
    # with its own code in column A and its own operations. 7 Dec (Dave's answers): "CELL A5 for the PARENT PART";
    # "WE WILL ALWAYS USE COLUMN A WHEN WE WANT TO CREATE THEM"; each sub-part is its own product in Sage X3 with its own
    # BOM and route, and the parent's BOM lists them. So every line read carries its column-A code (owner); build()
    # makes the parts. head["owners"]: the column-A codes of the lines read, in the order they first appear.
    owners = {}
    for x in bom + ops:
        if x.get("owner"):
            owners.setdefault(x["owner"], x["row"])
    head["owners"] = sorted(owners.items(), key=lambda kv: kv[1])
    made = ({o["owner"] for o in ops if o.get("owner")}
            | {b["owner"] for b in bom if b.get("owner") and b["block"] in ("Sheet steel", "Other sheet material")})
    if len(made) > 1:
        head["labour_parent"] = ""                          # a sub-part's code, not the parent's
        head["layout"] = "Estimating template (several parts)"
    return head, bom, ops, pre


def _rows_between(ws, col, start_label, end_label, max_row=400):
    """(first data row, last data row) between a heading in `col` and the row whose `col` starts with end_label."""
    first = next((r for r in range(1, max_row) if str(ws[f"{col}{r}"].value or "").strip().lower()
                  .startswith(start_label.lower())), None)
    if not first:
        return None, None
    last = next((r for r in range(first + 1, max_row) if str(ws[f"{col}{r}"].value or "").strip().lower()
                 .startswith(end_label.lower())), first + 120)
    return first + 1, last - 1


def is_compact(ws):
    """Dave's compact estimate: 'Part code' in G10 and an 'Operation' heading in column B."""
    return str(ws["G10"].value or "").strip().lower() == "part code" and _rows_between(ws, "B", "Operation", "Total")[0]


def read_compact(ws, wcmap):
    """The compact estimate (30 Nov). Blocks found by their headings; the parent is the drawing number (C5)."""
    v = lambda a: ws[a].value
    drawing = code_text(v("C5"))
    head = dict(drawing=re.sub(r"\s*\(.*\)\s*$", "", drawing), drawing_full=drawing, rev=code_text(v("F5")),
                description=str(v("C4") or "").strip(), customer=str(v("C3") or "").strip(),
                quantity=v("C6"), unit_cost=v("F6"), material=None, labour=None, layout="Compact estimate")
    pre, bom, ops = [], [], []
    a, b = _rows_between(ws, "B", "Bill of Materials", "Total Material Cost")
    for r in range(a or 0, (b or -1) + 1):
        code, qty, txt = code_text(v(f"G{r}")), num(v(f"J{r}")), str(v(f"B{r}") or "").strip()
        if code:
            bom.append(dict(block="Materials", cell=f"G{r}", code=code, qty=v(f"J{r}"), scrap=v(f"K{r}"),
                            cost=v(f"L{r}"), note=txt, row=r, text=txt, qty_cell=f"J{r}", scrap_cell=f"K{r}"))
        elif txt and qty > 0:
            pre.append(["STOP", f"G{r}", f"'{txt}': no part code", "Materials - type the code in G"])
    if b:
        head["material"] = v(f"L{b + 1}")
    a, b = _rows_between(ws, "B", "Operation", "Total Labour Cost")
    for r in range(a or 0, (b or -1) + 1):        # labour: type B, text C, Access dept F, qty G, rate/h H, set-up K
        if v(f"B{r}") and num(v(f"G{r}")) > 0 and num(v(f"H{r}")) > 0:
            dept = str(v(f"F{r}") or "").strip()
            ops.append(dict(cell=f"F{r}", parent="", labour=str(v(f"B{r}")).strip(), text=str(v(f"C{r}") or "").strip(),
                            wc=wcmap.get(dept, ""), dept=dept, run=60 / num(v(f"H{r}")) * num(v(f"G{r}")),
                            setup=num(v(f"K{r}")), seq=None, row=r, rate=num(v(f"H{r}")), per_unit=num(v(f"G{r}")),
                            how=f"60 ÷ {clean(v(f'H{r}'))} per hour (H{r}) × {clean(v(f'G{r}'))} per unit (G{r})",
                            setup_cell=f"K{r}"))
    if b:
        head["labour"] = v(f"L{b + 1}")
    head["labour_parent"] = ""
    return head, bom, ops, pre


def read(ws):
    """The yellow cells, block by block. Returns header, BOM lines and operations, each with its cell."""
    v = lambda a: ws[a].value
    head = dict(drawing=code_text(v("E5")), rev=code_text(v("H5")),
                description=str(v("E4") or "").strip(), customer=str(v("E3") or "").strip(),
                quantity=v("E6"), unit_cost=v("H6"), material=v("N59"), labour=v("N103"), layout="IMPORT")
    bom = []
    for r in range(11, 26):                                  # standard materials: code I, link qty L
        if v(f"I{r}"):
            bom.append(dict(block="Standard materials", cell=f"I{r}", code=code_text(v(f"I{r}")),
                            qty=v(f"L{r}"), scrap=v(f"M{r}"), cost=v(f"N{r}"), row=r, text=str(v(f"D{r}") or "").strip(),
                            qty_cell=f"L{r}", scrap_cell=f"M{r}"))
    for r in range(28, 36):                                  # wire: code B (from the gauge table), link qty C
        if num(v(f"F{r}")) > 0:
            bom.append(dict(block="Wire", cell=f"B{r}", code=code_text(v(f"B{r}")), qty=v(f"C{r}"),
                            scrap=v(f"M{r}"), cost=v(f"N{r}"), note=f"gauge {v(f'G{r}')} x {v(f'H{r}')}mm x {v(f'F{r}')}",
                            row=r, text=str(v(f"D{r}") or "").strip(), qty_cell=f"C{r}", scrap_cell=f"M{r}"))
    for r in range(38, 49):                                  # sheet steel: code B, link qty C (sheets per unit)
        if v(f"B{r}") and num(v(f"F{r}")) > 0:
            bom.append(dict(block="Sheet steel", cell=f"B{r}", code=code_text(v(f"B{r}")), qty=v(f"C{r}"),
                            scrap=v(f"M{r}"), cost=v(f"N{r}"),
                            note=f"{v(f'G{r}')} x {v(f'H{r}')}mm, gauge {v(f'I{r}')}, {v(f'L{r}')} per sheet",
                            row=r, text=str(v(f"D{r}") or "").strip(), qty_cell=f"C{r}", scrap_cell=f"M{r}"))
    for r in range(51, 59):                                  # other sheet material: code B, link qty C
        if v(f"B{r}") and num(v(f"E{r}")) > 0:
            bom.append(dict(block="Other sheet material", cell=f"B{r}", code=code_text(v(f"B{r}")), qty=v(f"C{r}"),
                            scrap=v(f"L{r}"), cost=v(f"N{r}"),
                            note=f"{v(f'F{r}')} x {v(f'G{r}')}mm, {v(f'K{r}')} per sheet",
                            row=r, text=str(v(f"D{r}") or "").strip(), qty_cell=f"C{r}", scrap_cell=f"L{r}"))
    ops = []
    for r in range(63, 101):                                 # labour: parent C, type D, text E, X3 WC R, run Q, set-up M
        if v(f"D{r}") and num(v(f"I{r}")) > 0 and num(v(f"J{r}")) > 0:
            text = str(v(f"E{r}") or "").strip()
            ops.append(dict(cell=f"R{r}", parent=code_text(v(f"C{r}")), labour=str(v(f"D{r}")).strip(),
                            text=text if text and not PLACEHOLDER.match(text) else "", wc=str(v(f"R{r}") or "").strip(),
                            dept=str(v(f"H{r}") or "").strip(), run=v(f"Q{r}"), setup=v(f"M{r}"), seq=v(f"S{r}"),
                            row=r, how=f"run minutes per unit from Q{r}", setup_cell=f"M{r}"))
    return head, bom, ops, []


def sub_description(bom, ops, fallback):
    """A sub-part's description (7 Dec): the estimate has no box for it, so it's taken from the sub-part's own lines -
    its last labour line's text without its last '- operation' (the assembly: 'BASE FULL ASSY - Rivet' -> 'BASE FULL
    ASSY', 'PTP - MAIN DOOR ASSY - Assemble' -> 'PTP - MAIN DOOR ASSY'), else its
    first sheet / board line's description, else '<parent description> sub-part'. Returns (description, where from)."""
    for o in reversed(ops):
        t = str(o.get("text") or "").strip()
        cut = [m.start() for m in re.finditer(r"\s*-\s+", t)]    # a dash with a space after it; not P-Coat's
        t = (t[:cut[-1]] if cut and cut[-1] > 0 else t).strip()   # drop the last '- operation'
        if t:
            return x3_text(t)[:30].rstrip(), f"its last labour line (row {o['row']})"
    for b in bom:
        if b["block"] in ("Sheet steel", "Other sheet material") and b.get("text"):
            return x3_text(b["text"])[:30].rstrip(), f"its first {b['block'].lower()} line (row {b['row']})"
    return x3_text(f"{fallback} sub-part")[:30].rstrip(), "the parent's description"


def build(est_path, out_dir, products_path, parent=None, category="FGML", rev_in_code=False, sheet_material="CR4",
          live=None):
    """live: {code: (category, description)} that a live read of X3 found after the product list was made (est_run.py,
    2 Dec) - a material set up by hand in X3 today isn't on the list until the overnight read."""
    ws = open_estimate(est_path)
    prods, wcs = x3_products(products_path), x3_work_centres()
    live = dict(live or {})
    prods.update(live)
    missing = []                                                         # codes not found: est_run.py asks X3 live
    matcher, new_mats = Matcher(prods), {}                               # 8 Dec: pattern match; new materials
    if is_template(ws):                                                  # the estimating template as used today
        head, bom, ops, pre = read_template(ws, sheet_index(products_path), access_work_centres(), sheet_material)
        base = head["labour_parent"] or head["drawing"]
    elif is_compact(ws):                                                 # Dave's compact estimate (30 Nov)
        head, bom, ops, pre = read_compact(ws, access_work_centres())
        base = head["drawing"] + (head["rev"] if rev_in_code else "")
    else:                                                                # Dave's IMPORT layout
        head, bom, ops, pre = read(ws)
        base = head["drawing"] + (head["rev"] if rev_in_code else "")
    box = part_no_box(ws)                                                # 6 Dec (Dave): the Part No. box
    head["part_no"], head["part_no_cell"] = (box[2], box[1] or box[0]) if box else ("", "")
    if box and not parent:
        if not box[2]:
            raise SystemExit(f"The Part No. box is blank (its label is in {box[0]}): type the part code next to it in "
                             "the estimate, or in the Part code box on the page, and pre-check again. The Drawing No. "
                             "box is the SDI drawing number now, so it isn't used as the part code.")
        base = box[2]
    code = product_code(parent or base)                                  # the migration's code rule
    if not code:
        # 2 Dec (Dave's runs): the old wording named a command-line option nobody on the page can see
        where = {"Estimating template": "the drawing number (D5) and the part code at the top of the labour block (A63)",
                 "Compact estimate": "the drawing number (C5)", "IMPORT": "the SDI drawing number (E5)"}.get(
            head.get("layout"), "the drawing number")
        raise SystemExit(f"No part code to load: {where} {'are' if 'and' in where else 'is'} blank in this estimate. "
                         "Type the part code in the Parent box on the page and pre-check again, or fill it in the "
                         "estimate. If the estimate is filled in, it may be a layout the page doesn't know yet - send "
                         "it to James Gray.")
    checks, stop = [], 0

    def check(level, where, what, detail=""):
        nonlocal stop
        stop += level == "STOP"
        checks.append([level, where, what, detail])

    for c in pre:
        check(*c)
    # 30 Nov: Dave's estimate (a longer layout: labour around rows 110-140) read no material and no labour lines,
    # yet came back READY with only a product to load. Nothing read is a STOP, with the reason, never READY.
    if not bom and not ops:
        check("STOP", "Materials / labour", "Nothing was read from the materials or the labour blocks",
              "the estimate's rows aren't where this page expects them (a longer or changed layout?) - send the "
              "estimate to James Gray; nothing can be published from it")
    elif not ops:
        check("WARN", "Labour", "No labour lines were read - the route will be empty", "check the labour block")
    elif not bom:
        check("WARN", "Materials", "No material lines were read - the BOM will be empty", "check the materials blocks")
    dcell = head.get("dcell") or {"IMPORT": "E5 / H5", "Compact estimate": "C5 / F5"}.get(head["layout"], "D5 / G5")
    if parent:
        check("INFO", "Page", f"Parent = the part code typed on the page ({parent})", "it overrides the estimate")
    if box:                                                  # 6 Dec (Dave): the estimate has a Part No. box
        if not parent:
            check("INFO", head["part_no_cell"], f"Parent = the Part No. box ({box[2]})",
                  "so the Drawing No. box isn't the part code")
        if head["drawing"]:
            check("INFO", dcell, f"SDI drawing number and revision: {sdi_drawing_text(head)}",
                  "from the Drawing No. and Rev boxes; kept in the drawing register Live Orders reads, and into Sage "
                  "X3's SDI Drawing Number / SDI Revision Number once the import template has them - never a description")
        else:
            check("WARN", dcell, "The Drawing No. box is blank", "no SDI drawing number goes to Sage X3 for this part")
    elif parent:
        pass
    elif head["layout"] == "Compact estimate":
        check("INFO", "C5 / F5", f"Parent = the drawing number ({head['drawing'] or '(blank)'}), compact estimate layout",
              f"rev {head['rev']} goes in the drawing register (Live Orders), not a description")
    elif head["layout"] != "IMPORT":
        if head["labour_parent"]:
            check("INFO", f"{head.get('parts_col', 'A')}{head.get('labour_first', 63)} / {dcell.split(' / ')[0]}",
                  f"Parent = the part code in the labour block ({head['labour_parent']})",
                  f"drawing {head['drawing_full']} rev {head['rev']} goes in the drawing register (Live Orders), not a description")
        else:                                                # 2 Dec: no labour-block code, so the base is the drawing number
            check("INFO", dcell.split(" / ")[0], f"Parent = the drawing number ({head['drawing'] or '(blank)'})",
                  f"rev {head['rev']} goes in the drawing register (Live Orders), not a description")
    if not box and not parent:
        check("INFO", "Part No.", "No Part No. box in this estimate, so the part code comes from the drawing number"
              + ("" if head["layout"] in ("IMPORT", "Compact estimate") else " or the labour block") + ", as before",
              "add a box labelled 'Part No.' to the estimate's header (rows 1-8) and the part code comes from there; "
              "the Drawing No. box then carries the SDI drawing number and revision")
    # ---- the parts (7 Dec, Dave): "each sub-part its own product in Sage X3, with its own BOM and route - YES, and the
    # main part's BOM listing them - YES". A code in column A that isn't the parent's is a sub-part: its lines (materials,
    # sheet, boards, labour) become its own BOM and route. Lines with the parent's code, or none, are the parent's.
    # One part (every estimate before DAVE5) gives exactly the files it always did.
    parent_raw = {x for x in (box[2] if box else "", parent or "") if x}
    others = []                                           # [(X3 code, code as typed, first row)] of the sub-parts
    for raw, row in head.get("owners") or []:
        c = x3_code(raw, prods)
        if c and c != code and raw not in parent_raw and c not in [o[0] for o in others]:
            others.append((c, raw, row))
    named = {x3_code(b["code"], prods) for b in bom if b.get("code")}
    multi = head["layout"].startswith("Estimating template") and (
        len(others) > 1 or (len(others) == 1 and others[0][0] in named))
    if not multi:
        others = []
    # in the order the parent's BOM lists them (DAVE5 rows 88-108: SUB1 ... SUB21), then any it doesn't, by first row
    on_bom = {}
    for b in bom:
        if b.get("code"):
            on_bom.setdefault(x3_code(b["code"], prods), b["row"])
    others.sort(key=lambda o: (0, on_bom[o[0]]) if o[0] in on_bom else (1, o[2]))
    parts = [o[0] for o in others] + [code]               # sub-parts first, the parent last: the order they load in
    subs = {o[0] for o in others}
    for x in bom + ops:                                   # by the X3 code, so 'dave4sub1' and 'DAVE4SUB1' are one part
        c = x3_code(x["owner"], prods) if x.get("owner") else ""
        x["part"] = c if c in subs else code
    # 7 Dec (Dave, on DAVE5): a sub-part's lines are per PARENT unit, as the estimate costs them - "IT WILL NEED TO
    # DIVIDE THE LABOUR QTY BY THE NUMBER OF SUB PARTS ON THE BOM ... LABOUR ON SUBDAVE19 IS FOR 2 PER UNIT - SO THIS
    # WILL BE DIVIDED BY QTY OF SUBDAVE19 ON BOM WHICH IS 2". So every line of a sub-part - its run times and its
    # material quantities alike - is divided by how many of it the estimate uses per parent (the quantities on the BOM
    # lines that name it, before any division). Set-up times stay: they're per batch, not per piece.
    per = collections.Counter()
    for b in bom:
        c = x3_code(b["code"], prods) if b.get("code") else ""
        if c in subs and c != b["part"]:
            per[c] += num(b["qty"])
    for b in bom:
        d = per.get(b["part"], 0)
        if b["part"] != code and d > 0 and abs(d - 1) > 1e-9:
            b["qty"], b["div"] = num(b["qty"]) / d, clean(d)
    for o in ops:
        d = per.get(o["part"], 0)
        if o["part"] != code and d > 0 and abs(d - 1) > 1e-9:
            o["run"], o["per_unit"], o["div"] = o["run"] / d, o["per_unit"] / d, clean(d)
            o["how"] = o.get("how", "") + f" ÷ {clean(d)} ({code} uses {clean(d)})"
    if multi:
        check("INFO", f"{head.get('parts_col', 'A')}{others[0][2]}", f"This estimate builds {len(parts)} parts: the parent {code} and "
              f"{len(others)} sub-part{'s' if len(others) != 1 else ''} named in column A "
              f"({', '.join(o[0] for o in others[:4])}{' ...' if len(others) > 4 else ''})",
              "each sub-part is its own product with its own BOM (its materials, sheet and boards); the parent's BOM "
              "lists the sub-parts with the quantities typed against them, as Dave agreed (7 Dec). A sub-part is PHANT, "
              "so it has no route: its labour goes on the parent's route, led by its code (Marc / Dave, 8 Dec). Lines "
              "with the parent's code in column A, or none, are the parent's")
        if not ((box and box[2]) or parent):
            check("STOP", "A4 / A5", f"This estimate builds {len(parts)} parts but has no parent part code",
                  "type the parent part's code in the PARENT PART box (A5, under its label in A4), or in the Part code "
                  "box on the page, and pre-check again")
        loose = sorted({x["row"] for x in bom + ops if not x.get("owner")})
        if loose:                                         # e.g. DAVE5 rows 121-123: sheet steel with no code, no text
            check("WARN", ", ".join(f"{head.get('parts_col', 'A')}{r}" for r in loose[:8]) + (" ..." if len(loose) > 8 else ""),
                  f"{len(loose)} row{'s' if len(loose) != 1 else ''} with no code in column A, so on the parent "
                  f"{code}'s BOM / route: row{'s' if len(loose) != 1 else ''} {', '.join(map(str, loose[:12]))}"
                  + (" ..." if len(loose) > 12 else ""),
                  "in an estimate with sub-parts, type the part's code in column A of every line - the parent's own "
                  f"lines too ({code}) - so nothing lands on the wrong part")
    exists_of = {p: p in prods for p in parts}
    exists = exists_of[code]
    for p in parts:
        if not exists_of[p]:
            missing.append(p)
    if code in live:
        check("INFO", "Parent", f"{code}: found in Sage X3 by a live check", "made after the product list was read")
    check("INFO", head["part_no_cell"] if box and not parent else "E5 / H5" if head["layout"] == "IMPORT" else f"{head.get('parts_col', 'A')}{head.get('labour_first', 63)}",
          f"Parent {code}" + (f" ({head['rev']})" if head["rev"] else ""),
          f"already in X3 as {prods[code][0]} - '{prods[code][1]}': ZSDIITM is still written and X3 will reject that "
          f"line on import (expected); BOM / route are added to it" if exists
          else f"new product, category {category}")
    labour_parents = {o["parent"] for o in ops if o["parent"]}
    if labour_parents - {code}:
        check("WARN", "Labour C63:C100", f"Labour lines name parent {', '.join(sorted(labour_parents))}",
              f"the files use {code} (E5" + (" / --parent" if parent else "") + ")")

    bom_rows = []
    for p in parts:
        seq = 0
        mine = []                                          # this part's BOM rows
        for b in [b for b in bom if b["part"] == p]:
            raw, b["code"] = b["code"], x3_code(b["code"], prods)   # Access-style code -> X3 code (spaces, & ...)
            b["raw"] = raw
            if raw != b["code"]:
                check("INFO", b["cell"], f"{raw} -> {b['code']}", "X3 code rule, as in the migration")
            if not b["code"]:
                if b["block"] != "Sheet steel":                       # sheet steel already has its own STOP
                    check("STOP", b["cell"], f"{b['block']}: no part code", b.get("note", ""))
                continue
            if b["code"] not in prods and b["code"] not in parts:
                # 8 Dec: asked of Sage X3 live first (est_run.py), so a material set up by hand today wins; then the
                # pattern match (Matcher) - a typo STOPs, anything else is a new material, created below
                missing += [b["code"]] + ([raw.upper()] if raw.upper() != b["code"] else [])
                hit = matcher.find(raw, b.get("note", ""))
                if hit and hit[0]:
                    check(hit[1], b["cell"], f"{raw} -> {hit[0]}", f"{hit[2]} ({b['block']})")
                    b["code"] = hit[0]
                elif hit:
                    b["typo"] = hit[2]
            elif b["code"] in prods:                    # 8 Dec (DAVE8 H25: FIXING1112, described 'FIXING1122 - ...')
                said, _ = matcher.note_code(b.get("note", ""))
                if said and said != b["code"] and said not in parts:
                    check("WARN", b["cell"], f"{b['code']}: the estimate's description names {said}",
                          f"'{str(b.get('note', '')).strip()[:60]}' - both are in Sage X3: check which is right")
            qty = num(b["qty"])
            x = prods.get(b["code"])
            if qty <= 0:
                check("STOP", b["cell"], f"{b['code']}: no link quantity", b["block"])
                continue
            if b["code"] == p:
                check("STOP", b["cell"], f"{b['code']} is on its own BOM", f"row {b['row']}: a part can't be one of its "
                      "own components - check the code in H and column A")
                continue
            if b["code"] in parts:                         # a sub-part made in this estimate: created before the BOMs
                check("INFO", b["cell"], f"{b['code']}: a sub-part made in this estimate, on {p}'s BOM x {clean(qty)}",
                      "it's created as a product, with its own BOM and route, before the BOMs are loaded")
            elif not x and b.get("typo"):
                check("STOP", b["cell"], f"{b['code']}: not a product in Sage X3 - {b['typo']}",
                      f"{b['block']} - correct the code in the estimate and pre-check again"
                      + (f" (typed as '{raw}')" if raw != b["code"] else "")
                      + (" - no lines in this estimate have it in column A, so it isn't a sub-part made here either"
                         if multi else ""))
            elif not x:
                # 8 Dec (James: "if a part doesn't exist, they will be added / created"; until today Marc's 30 Nov rule
                # was a STOP - set it up in X3 by hand): a new bought-in material, from the estimate's own line
                m = new_mats.get(b["code"])
                if m is None:
                    note = str(b.get("note") or "")
                    tm = NOTE_CODE.match(note)
                    _, rest = matcher.note_code(note)
                    tok = tm.group(1) if tm else ""
                    # a code at the start of the text that isn't this part's own is a supplier's reference: Desc 3
                    ref = tok if tok and _alnum(tok) not in (_alnum(b["code"]), _alnum(raw)) else ""
                    d1, d2 = _split30(x3_text((rest if tok else note) or b["code"]))
                    q0 = num(b["qty"]) * (num(b.get("div")) or 1)          # per parent unit, before any division
                    sc, cst = num(b.get("scrap")), num(b.get("cost"))
                    unit = cst / (q0 * (1 + sc)) if cst > 0 and q0 > 0 else 0.0
                    m = new_mats[b["code"]] = dict(raw=raw, d1=d1 or b["code"], d2=d2 or None,
                                                   d3=x3_text(ref)[:30].rstrip() or None,
                                                   unit=round(unit, 4), cells=[], on=[], block=b["block"])
                m["cells"].append(b["cell"])
                m["on"].append(p)
                check("WARN", b["cell"], f"{b['code']}: not in Sage X3 - created as a new material ({NEW_MATERIAL})",
                      f"'{m['d1']}'" + (f" / '{m['d2']}'" if m["d2"] else "") + ", unit EA, "
                      + (f"standard cost {m['unit']} each (the estimate's line cost / quantity / scrap)" if m["unit"]
                         else "no cost in the estimate - add it in Sage X3")
                      + " - Purchasing to add its supplier"
                      + (f" (typed as '{raw}')" if raw != b["code"] else ""))
            elif b["code"] in live:
                check("INFO", b["cell"], f"{b['code']}: found in Sage X3 by a live check",
                      "made after the product list was read - it's on tomorrow's list")
            elif re.search(r"(?i)don'?t use|do not use", str(x[1])):
                check("WARN", b["cell"], f"{b['code']}: X3 description says '{x[1]}'", b["block"])
            if num(b.get("scrap")):
                check("INFO", b["cell"], f"{b['code']}: scrap {num(b['scrap']):.0%} not carried",
                      "the X3 BOM template has no scrap column - link quantity loads without it")
            same = next((r for r in mine if r[8] == b["code"]), None)
            if same:                                           # one line per component, as Access holds it
                same[10] = clean(num(same[10]) + qty)
                b["line"], b["merged"] = same[7], True
                check("INFO", b["cell"], f"{b['code']} appears again: quantities added", f"now {same[10]} per unit")
                continue
            seq += 10
            b["line"] = seq
            mine.append([p, 10, 2, None, None, 1, 1, seq, b["code"], 1, clean(qty)])
        bom_rows += mine

    # 9 Dec (Marc, 8 Dec: "Routes currently only exist at the top level part. There are no routes on phantoms"; Dave:
    # "PHANTOM sub assemblies - BOM - NO ROUTE ... will just set-up estimates for PHANTOM import for now"): a PHANT
    # sub-part gets no route of its own - its labour goes on the parent's route, so it reaches the parent's works order.
    # Its operations come first (made before the parent is assembled), each description led by the sub-part's code, and
    # its run times back to per PARENT unit (undoing the per-sub-part division above). A sub-part Sage X3 already holds
    # as stocked (FGML: its own works order) keeps its own route.
    def _cat(p):
        if exists_of.get(p):
            return str((prods.get(p) or ("",))[0] or "")
        return category if p == code else SUB_CATEGORY
    route_of = {p: code if (multi and p != code and _cat(p) == "PHANT") else p for p in parts}
    on_parent = [p for p in parts if route_of[p] != p]
    rou_rows = []
    for p in parts:
        if route_of[p] != p:
            continue                                     # a PHANT sub-part: its labour is on the parent's route
        n, mine = 0, []
        for o in [o for q in (on_parent if p == code else []) for o in ops if o["part"] == q] + \
                 [o for o in ops if o["part"] == p]:
            if o["wc"] not in wcs:
                dept = code_text(o["dept"]) if isinstance(o["dept"], (int, float)) else str(o["dept"] or "")
                if head["layout"] != "IMPORT" and re.fullmatch(r"\d+(\.\d+)?", dept.replace(".0", "") or "x"):
                    # 2 Dec (Dave, 11941): a number where the department belongs - the labour block isn't laid out as
                    # the template's (department in G), so these rows aren't labour as the page reads it
                    check("STOP", o["cell"], f"{o['labour']}: '{dept}' where the department belongs (column "
                          f"{o['cell'][0]})", "the labour rows don't look like the estimating template's (department "
                          "code such as LASM in that column) - is this a different layout? Send the estimate to James Gray")
                    continue
                check("STOP", o["cell"], f"{o['labour']}: work centre '{o['wc'] or '(blank)'}'"
                      + (f" (Access dept {dept})" if head["layout"] != "IMPORT" else "") + " is not an X3 work centre",
                      "map it in work_centres.csv (OVEN has no X3 work centre yet)")
                continue
            if not o["text"]:
                check("INFO", o["cell"].replace("R", "E"), f"{o['labour']}: no operation description",
                      "the labour type is used instead")
            n += 5
            o["opno"] = n
            sub = o["part"] != p                         # a PHANT sub-part's operation on the parent's route
            text = x3_text((f"{o['part']} " if sub else "") + (o["text"] or o["labour"]))[:30].rstrip()
            run = o["run"] * (per.get(o["part"], 0) or 1) if sub else o["run"]
            if sub:
                o["on_route"] = p
            # use status 2, available to use (9 Dec, Ethan Run 7: 1 is "In development" - no works order can use it)
            mine.append([p, 10, "S01A", 2, 2, 4, n, o["wc"], text, clean(o["setup"], 4), clean(run, 4)])
        if len(mine) > 150:
            # 8 Dec (Dave, a 173-operation unit: "I would need to take some labour and allocate to a FGML sub part and put
            # on the BOM"): say how far over, and how few operations the same labour makes by work centre
            nwc = len({r[7] for r in mine})
            check("STOP", "Labour", f"{len(mine)} operations" + (f" for {p}" if multi else "") + f" - {len(mine) - 150} "
                  f"over Sage X3's 150 per route ({nwc} work centres)",
                  "move some labour onto a sub-assembly (FGML, its own route) on the BOM, or combine lines on the same work "
                  f"centre - by work centre this labour is {nwc} operations")
        rou_rows += mine

    # what each part is: description, its BOM and route, and the BOMs it's on
    used_on = {}
    for r in bom_rows:
        if r[8] in parts:
            used_on.setdefault(r[8], []).append((r[0], r[10]))
    info = []
    for p in parts:
        mb, mo = [b for b in bom if b["part"] == p], [o for o in ops if o["part"] == p]
        nb, no = sum(r[0] == p for r in bom_rows), sum(r[0] == p for r in rou_rows)
        if p == code:
            desc, came = x3_text(head["description"] or code)[:30].rstrip(), "the estimate's description"
        else:
            desc, came = sub_description(mb, mo, head["description"] or code)
        rows_in = sorted({x["row"] for x in mb + mo})
        info.append(dict(code=p, role="parent" if p == code else "sub-part", new=not exists_of[p], per=clean(per.get(p, 0) or 1),
                         existing=prods.get(p), description=desc, description_from=came, bom=nb, ops=no,
                         used_on=[[a, clean(q)] for a, q in used_on.get(p, [])], rows=len(rows_in),
                         first_row=rows_in[0] if rows_in else None, raw=next((o[1] for o in others if o[0] == p), "")))
        if p == code or not multi or not ((box and box[2]) or parent):     # no parent yet: that STOP comes first
            continue
        cell = f"{head.get('parts_col', 'A')}{rows_in[0]}" if rows_in else head.get("parts_col", "A")
        check("INFO", cell, f"Sub-part {p}: " + (f"already in X3 as {prods[p][0]} - '{prods[p][1]}'" if exists_of[p]
                                                else f"new product, category {SUB_CATEGORY} (a sub-assembly: Marc, 8 Dec), '{desc}'"),
              f"BOM {nb} line{'s' if nb != 1 else ''}, route {no} operation{'s' if no != 1 else ''}, from {len(rows_in)} "
              f"row{'s' if len(rows_in) != 1 else ''}"
              + (f"; on {', '.join(f'{a} x {clean(q)}' for a, q in used_on[p])}" if p in used_on else "")
              + (f"; its lines are per {code}, so its quantities and run times are divided by {clean(per[p])}"
                 if per.get(p, 0) > 0 and abs(per[p] - 1) > 1e-9 else "")
              + ("" if exists_of[p] else f"; description from {came} - change it in Sage X3 if it should read otherwise"))
        if p in live:
            check("INFO", cell, f"{p}: found in Sage X3 by a live check", "made after the product list was read")
        near = difflib.get_close_matches(p, [q for q in parts if q != p and q in used_on]
                                         + [c for c in named if c not in parts and c != p], n=1, cutoff=0.8)
        if p not in used_on and near:                     # 7 Dec, DAVE6: DAVESUB3 in column A, for DAVE4SUB3
            # 7 Dec, DAVE8 (Dave: "is it thinking too much on this bit?"): say where the estimate already uses the
            # right code, so it's plain that only these cells differ
            on_bom = [b["cell"] for b in bom if b.get("code") and x3_code(b["code"], prods) == near[0]]
            own = sorted({x["row"] for x in bom + ops if x["part"] == near[0]})
            rws = lambda rs: ("row " if len(rs) == 1 else "rows ") + ", ".join(str(r) for r in rs[:6]) + (" ..." if len(rs) > 6 else "")
            seen = "; ".join(s for s in (f"the BOM names {near[0]} ({', '.join(on_bom[:4])})" if on_bom else "",
                                         f"{rws(own)} {'has' if len(own) == 1 else 'have'} {near[0]} in column A"
                                         if own else "") if s)
            check("STOP", cell, f"Column A code {p} isn't on any BOM - did you mean {near[0]}?",
                  f"{rws(rows_in)} {'says' if len(rows_in) == 1 else 'say'} {p}" + (f", but {seen}" if seen else "")
                  + f". Type {near[0]} in column A of {rws(rows_in)} if these lines belong to it; as it is, {p} would go "
                  f"into Sage X3 as a product of its own that nothing uses, and {near[0]} would be made without these lines")
        elif p not in used_on:
            check("WARN", cell, f"Sub-part {p} isn't on any BOM in this estimate",
                  f"it will be made as a product with its own BOM and route, but nothing uses it: add it to {code}'s "
                  "BOM (its code in H, the quantity per unit in K) - or remove its code from column A if it belongs to "
                  f"{code}")
        if p not in used_on and near:                     # the STOP above says it all
            continue
        if mo and not nb:
            check("WARN", cell, f"Sub-part {p}: no materials read - its BOM will be empty",
                  "its labour is read, but no material, sheet or board line has its code in column A - is that right?")
        if mb and not no:
            check("WARN", cell, f"Sub-part {p}: no labour read - it will have no route",
                  "its materials are read, but no labour line has its code in column A - is that right?")
    for c, m in new_mats.items():                       # 8 Dec: the new materials, on the Parts tab too
        info.append(dict(code=c, role="new material", new=True, per=1, existing=None, description=m["d1"],
                         description_from="the estimate's description for the line", bom=0, ops=0,
                         used_on=[[a, clean(sum(num(r[10]) for r in bom_rows if r[0] == a and r[8] == c))]
                                  for a in dict.fromkeys(m["on"])],
                         rows=len(m["cells"]), first_row=None, raw=m["raw"]))
    if new_mats:
        check("INFO", "Materials", f"{len(new_mats)} new material{'s' if len(new_mats) != 1 else ''} created in Sage X3 "
              f"as {NEW_MATERIAL}: {', '.join(list(new_mats)[:8])}{' ...' if len(new_mats) > 8 else ''}",
              "not in Sage X3 - not on the product list, not found by a live check, and no near match. Each goes in "
              "first, with its standard cost from the estimate; Purchasing adds the supplier (James, 8 Dec - until "
              "today these were set up by hand first)")

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^\w\-]+", "_", code)
    files = []
    if True:                                           # always (James, 20 Nov): X3 rejects it if the part exists
        wb = Workbook()
        s = wb.active
        s.title = "Data with Headings"
        for h in (ITM_H1, ITM_H2, ITM_H3):
            s.append(h)
        # 14 Dec (James, option B; Dave: no drawing in a description): Description 2 only ever continues the name, so
        # documents can print Description 1 + 2. The drawing number and revision go to the drawing register (Live
        # Orders reads them there) and to Sage X3's SDI Drawing Number / Revision once the import template has them.
        full = x3_text(head["description"] or code)
        desc, d2 = full[:30].rstrip(), None
        if len(full) > 30:                                    # runs on at a word break, as the product build does
            cut = full.rfind(" ", 0, 31)
            cut = cut if cut > 0 else 30
            desc, d2 = full[:cut].rstrip(), full[cut:].strip()[:30].rstrip() or None
        if head["drawing"] or head["rev"]:
            record_drawing(code, head["drawing"] if (box or not parent) else "", head["rev"], Path(est_path).name)
        itm_row = [category, code, desc, d2, desc,
                   "EA", "EA", 1, "EA", 1, "KG", 0, 0]
        # 8 Dec: new materials first (bought in, used by the parts), then the sub-parts, then the parent (7 Dec)
        itm_rows = [[NEW_MATERIAL, c, m["d1"], m["d2"], m["d3"] or x3_text(f"New from estimate {code}")[:30].rstrip(),
                     "EA", "EA", 1, "EA", 1, "KG", 0, 0] for c, m in new_mats.items()]
        for i in info:
            if i["role"] == "new material":
                continue
            if i["code"] == code:
                itm_rows.append(itm_row)
            else:
                sd = x3_text(i["description"])[:30].rstrip()
                itm_rows.append([SUB_CATEGORY, i["code"], sd, None, x3_text(f"Sub-part of {code}")[:30].rstrip(),
                                 "EA", "EA", 1, "EA", 1, "KG", 0, 0])
        for r in itm_rows:
            s.append(r)
        notes(wb, [[f"ZSDIITM - parent product from estimate {Path(est_path).name}"
                    + (f", and its {len(others)} sub-parts (first)" if multi else "")], [],
                   ["Rule", (f"Code = the Part No. box ({head['part_no_cell']}); the Drawing No. box is the SDI "
                             "drawing number + revision (in Description 2)" if box and not parent else
                             "Code = SDI drawing number (E5)" if head["layout"] == "IMPORT" else
                             "Code = the drawing number (C5)" if head["layout"] == "Compact estimate" else
                             "Code = the part code in A63")
                    + "; revision in Description 2; category " + category
                    + (f"; sub-parts {SUB_CATEGORY} (sub-assemblies, Marc 8 Dec)" if multi else "")
                    + ("; sub-parts: the codes in column A, 'Sub-part of <parent>' in Description 3 (Description 2 only continues a name, 14 Dec)" if multi else "")]],
              index=0)
        p = out / f"{stem}_ZSDIITM.xlsx"
        wb.save(p)
        files.append((p, write_load(p, "Data with Headings", 4)))
    for name, h, rows, first, sheet in (("YA00408BOM", (BOM_HEAD, BOM_TITLES), bom_rows, 3, "Data with Headings"),
                                        ("ZSDIROU2", (ROU_H1, ROU_H2, ROU_H3), rou_rows, 4, "ZSDROU2")):
        if not rows:
            continue
        wb = Workbook()
        s = wb.active
        s.title = sheet
        for x in h:
            s.append(x)
        for r in rows:
            s.append(r)
        p = out / f"{stem}_{name}.xlsx"
        wb.save(p)
        files.append((p, write_load(p, sheet, first)))
    cost_row = None
    # 8 Dec: the new materials' standard costs (from their estimate lines) go in the same cost file, first
    cost_rows = [yitc_row(c, m["unit"]) for c, m in new_mats.items() if m["unit"] > 0]
    if not exists:                       # a NEW product gets its standard cost from the estimate (30 Nov, Marc)
        if num(head.get("unit_cost")) > 0:
            cost_row = yitc_row(code, num(head["unit_cost"]))
            cost_rows.append(cost_row)
            check("INFO", "unit cost", f"Standard cost {round(num(head['unit_cost']), 2)} per unit (YITC)",
                  f"the estimate's unit cost; fiscal year {cost_row[5] // 10000} - for the new product only"
                  + (f" ({code}, the whole assembly)" if multi else ""))
        else:
            check("WARN", "unit cost", "No unit cost in the estimate - the new product goes into X3 without a cost",
                  "add it in X3 by hand, or fill the estimate's unit cost and run it again")
    if cost_rows:
        wb = Workbook()
        s = wb.active
        s.title = "Data with Headings"
        s.append(YITC_H2)
        s.append(YITC_H3)
        for r in cost_rows:
            s.append(r)
        p = out / f"{stem}_YITC.xlsx"
        wb.save(p)
        files.append((p, write_load(p, "Data with Headings", 3)))
    new_subs = [i["code"] for i in info if i["role"] == "sub-part" and i["new"]]
    if new_subs:                         # 7 Dec: the estimate's unit cost is the parent's; sub-parts have none of their own
        check("INFO", "unit cost", f"No standard cost file for the {len(new_subs)} new sub-part"
              f"{'s' if len(new_subs) != 1 else ''}",
              "the estimate's unit cost is for the whole assembly, so it goes on the parent only; Sage X3's cost "
              "calculation can roll each sub-part up from its BOM and route, or add the costs by hand (to agree with Marc)")

    # the check workbook: what was read, what will load, and every problem
    wb = Workbook()
    wb.remove(wb.active)
    add_sheet(wb, "Checks", ["Level", "Cell", "Check", "Detail"], checks, [8, 14, 60, 80])
    add_sheet(wb, "BOM read", ["Block", "Cell", "Component", "Link qty", "Scrap", "Est. cost", "X3 category",
                               "X3 description", "Note", "Part"],
              [[b["block"], b["cell"], b["code"], clean(b["qty"]), b.get("scrap"), round(num(b.get("cost")), 4),
                (prods.get(b["code"]) or (("SUB-PART" if b["code"] in parts else "NEW MATERIAL" if b["code"] in new_mats
                                            else "NOT IN X3"), ""))[0],
                (prods.get(b["code"]) or ("", ""))[1], b.get("note", ""), b["part"]]
               for b in bom], [20, 8, 18, 10, 7, 10, 11, 32, 40, 16])
    add_sheet(wb, "Route read", ["Cell", "Labour", "Dept", "X3 work centre", "Run (min / unit)", "Set-up (min)",
                                 "Description", "Part"],
              [[o["cell"], o["labour"], o["dept"], o["wc"], clean(o["run"], 4), clean(o["setup"], 4), o["text"],
                o["part"]] for o in ops], [8, 26, 8, 14, 14, 12, 30, 16])
    if multi:
        add_sheet(wb, "Parts", ["Part", "Role", "In X3", "Description", "BOM lines", "Route operations", "On the BOM of"],
                  [[i["code"], i["role"], "existing" if i["existing"] else "new", i["description"], i["bom"], i["ops"],
                    ", ".join(f"{a} x {q}" for a, q in i["used_on"])] for i in info], [16, 9, 9, 32, 10, 16, 24])
    summary = [[f"Estimate {Path(est_path).name} -> X3 import files"], [],
               ["Layout", head["layout"]],
               ["Parent", f"{code} ({'existing' if exists else 'new'}) - drawing {head['drawing']} rev {head['rev']}"
                          + (f" - from the Part No. box ({head['part_no_cell']})" if box and not parent else "")],
               ["Estimate", f"quantity {head['quantity']}, unit cost {round(num(head['unit_cost']), 2)} "
                            f"(material {round(num(head['material']), 2)}, labour {round(num(head['labour']), 2)})"],
               *([["Parts", f"{len(parts)}: {len(others)} sub-parts (column A), then the parent {code} - see the "
                                "Parts tab"]] if multi else []),
               ["BOM", f"{len(bom_rows)} lines from {len(bom)} read"], ["Route", f"{len(rou_rows)} operations from {len(ops)} read"],
               ["Result", "READY TO LOAD" if not stop else f"NOT READY - {stop} STOP check(s) on the Checks tab"],
               *([["New materials", f"{len(new_mats)} created (not in Sage X3): {', '.join(new_mats)}"]] if new_mats else []),
               ["Load order", "ZSDIITM -> YA00408BOM -> ZSDIROU2" + (" -> YITC (cost)" if cost_rows else "")
                              + ", in the TEST folder first"
                              + (" (ZSDIITM: X3 rejects the line - the part already exists; expected)" if exists else "")]]
    notes(wb, summary, index=0)
    wb.save(out / f"{stem}_CHECKS.xlsx")
    detail = dict(head=head, bom=bom, ops=ops, bom_rows=bom_rows, rou_rows=rou_rows, itm_row=itm_row, itm_rows=itm_rows,
                  parts=info, multi=multi,
                  itm_head=ITM_H3, bom_head=BOM_TITLES, rou_head=ROU_H3, existing=prods.get(code),
                  products=str(products_path), estimate=Path(est_path).name, category=category,
                  sheet_material=sheet_material, x3=prods, load_files=[f[1][0].name for f in files if f[1]],
                  cost_row=cost_row, cost_rows=cost_rows, cost_head=YITC_H3, new_materials=list(new_mats),
                  sdi_drawing=dict(number=head["drawing"], revision=head["rev"], from_box=bool(box),
                                   part_from=("page" if parent else "box") if box else ("page" if parent else "")))
    return dict(code=code, new=not exists, bom=len(bom_rows), ops=len(rou_rows), stop=stop,
                warn=sum(c[0] == "WARN" for c in checks), files=[f[0].name for f in files], checks=checks,
                # materials first, then the parts: est_run asks X3 about the first LIVE_MAX only (7 Dec: 22 parts)
                detail=detail, missing=list(dict.fromkeys(sorted((m for m in missing if m), key=lambda m: m in parts))),
                live=sorted(live), parts=parts)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("estimate")
    ap.add_argument("out_dir")
    ap.add_argument("--products", required=True)
    ap.add_argument("--parent")
    ap.add_argument("--category", default="FGML")
    ap.add_argument("--rev-in-code", action="store_true")
    ap.add_argument("--sheet-material", default="CR4")
    a = ap.parse_args()
    res = build(a.estimate, a.out_dir, a.products, a.parent, a.category, a.rev_in_code, a.sheet_material)
    print(f"{res['code']} ({'new' if res['new'] else 'existing'}): BOM {res['bom']} lines, route {res['ops']} ops, "
          f"{res['stop']} stop, {res['warn']} warn -> {', '.join(res['files'])}")
    for c in res["checks"]:
        if c[0] != "INFO":
            print("  ", c[0], c[1], c[2], "-", c[3])
