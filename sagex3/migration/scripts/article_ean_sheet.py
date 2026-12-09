"""
article_ean_sheet.py - READ ONLY. Turns product_article_ean.sql's output into a workbook for Customer Services.

9 Dec (Sue): Access keeps a customer's article number and the EAN barcode inside the product's description 3
("<name> 4939435927 EAN 40585464516"); Sage X3's description holds 30 characters, so they were cut off at the load.
She asked for the actual description only (no "STANDARD LINE"), with the article number and the EAN in fields of their
own, on the part and on the paperwork. This splits each description into:
  Name                     the description less the article number and the EAN
  Proposed description 1   the name, up to 30 characters (cut at a space)
  Proposed description 2   the rest of the name, where it's longer than 30 (Description 2 is free once the grouping
                           moves to a product statistical group)
  Article number           the number just before "EAN", or the UPC number (as Access holds one customer's)
  EAN                      the digits after "EAN"
and flags anything it can't split cleanly. Nothing is changed anywhere; the workbook is business data (customer
codes), so it stays out of git.

    python article_ean_sheet.py <product_article_ean.txt> <out.xlsx> [--load <ZSDIITM_products_MAPPED.txt>]

With --load (the run's product file), each product gets its Sage X3 code and whether it is in the go-live load, and the
"Over 30" sheet keeps only products in the load (Access holds thousands of old ones). Where Access's own EAN / barcode
fields (PMA_EAN_CODE, PMA_BAR_CODE, STK_BARCODE - found 9 Dec) hold a value, it is shown beside the one in the text.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rebuild"))
from common import product_code  # noqa: E402  - the one code rule, so a product matches its Sage X3 code

EAN = re.compile(r"\bEAN\s*[:#\-]?\s*(\d{8,14})\b", re.I)
UPC = re.compile(r"UPC\s*[:#\-]?\s*(\d{5,14})\b", re.I)
ARTICLE = re.compile(r"^[A-Z0-9][A-Z0-9\-/.]{3,}$", re.I)
WIDTH = 30


def _tidy(s):
    return re.sub(r"\s{2,}", " ", str(s or "")).strip(" -,;:/")


def split30(name, width=WIDTH):
    """(first, rest): the first up to `width` characters, cut at the last space that fits."""
    name = _tidy(name)
    if len(name) <= width:
        return name, ""
    cut = name.rfind(" ", 0, width + 1)
    cut = cut if cut > 0 else width
    return name[:cut].rstrip(), name[cut:].strip()


def split_description(text):
    """-> dict(name, article, ean, kind, note) for one Access description."""
    text = _tidy(text)
    out = dict(name=text, article="", ean="", kind="", note="")
    m = EAN.search(text)
    if m:
        out["ean"], out["kind"] = m.group(1), "article + EAN"
        before, after = text[:m.start()].rstrip(), text[m.end():].strip()
        toks = before.split()
        if toks:
            toks[-1] = toks[-1].lstrip("-")                      # "CDU GALP -4939808914 EAN ..."
            if not toks[-1]:
                toks = toks[:-1]
        if toks and ARTICLE.match(toks[-1]) and sum(ch.isdigit() for ch in toks[-1]) >= 4:
            out["article"] = toks[-1].strip(" -,;:")
            before = " ".join(toks[:-1])
        else:
            out["kind"] = "EAN only"
        out["name"] = _tidy(" ".join(x for x in (before, after) if x))
        if not out["name"]:
            out["note"] = "the description is only the EAN - the name is elsewhere (description 1 / stock name)"
        return out
    m = UPC.search(text)
    if m:
        out["article"], out["kind"] = m.group(1), "UPC"
        out["name"] = _tidy(text[:m.start()] + " " + text[m.end():])
        return out
    return out


def read_grids(path):
    grids = {}
    raw = Path(path).read_bytes()
    # SSMS writes Results To File as Unicode (UTF-16) or as the PC's code page, depending on its settings
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
    for line in text.splitlines():
        cells = line.split("\t")
        if cells and cells[0] in ("COLUMNS", "DESC"):
            grids.setdefault(cells[0], []).append([c.strip() for c in cells])
    return grids


def read_load(path):
    """The Sage X3 codes in the run's product file (ZSDIITM_products_MAPPED.txt: category;code;...)."""
    codes = set()
    for line in Path(path).read_text(encoding="utf-8-sig", errors="replace").splitlines():
        cells = line.split(";")
        if len(cells) > 1 and cells[1].strip():
            codes.add(cells[1].strip().upper())
    return codes


def main(src, out, load=None):
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    g = read_grids(src)
    loaded = read_load(load) if load else None
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Article and EAN"
    head = ["Product", "Sage X3 code", "In the go-live load", "Access description (in full)", "Length", "Kind", "Name",
            "Proposed description 1 (30)", "Proposed description 2 (rest)", "Article number", "EAN",
            "Access EAN field", "Access barcode field", "Open SO lines", "Last order", "Last customer", "Do not use", "Note"]
    long_ws = wb.create_sheet("Over 30, no numbers")
    long_ws.append(["Product", "Sage X3 code", "Access description (in full)", "Length", "Proposed description 1 (30)",
                    "Proposed description 2 (rest)", "Open SO lines", "Last order", "Last customer", "Note"])
    ws.append(head)
    n = dict(ean=0, upc=0, long=0, long_listed=0, still=0, field=0, notload=0)
    rows_a = []
    for r in g.get("DESC", []):
        r = r + [""] * (14 - len(r))
        code, d1, d3, _len, stk, dnu, open_lines, last, cust = r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9]
        f_ean, f_bar = r[10], " ".join(x for x in (r[11], r[12]) if x)
        x3 = product_code(code)
        inload = "" if loaded is None else ("Y" if x3 in loaded else "N")
        src_text = next((t for t in (d3, d1, stk) if EAN.search(t) or UPC.search(t)), d3 or stk or d1)
        s = split_description(src_text)
        if s["kind"] == "EAN only" and not s["name"]:
            s["name"] = _tidy(d3 if src_text != d3 else stk)
        p1, p2 = split30(s["name"])
        note = s["note"]
        if len(p2) > WIDTH:
            note = (note + "; " if note else "") + f"the name is {len(s['name'])} characters - more than two fields hold"
            n["still"] += 1
        if f_ean or f_bar:
            n["field"] += 1
            if f_ean and s["ean"] and f_ean != s["ean"]:
                note = (note + "; " if note else "") + "the EAN in the text and in Access's EAN field differ"
        if s["kind"] or f_ean:
            if inload == "N":
                n["notload"] += 1
            n["ean" if "EAN" in s["kind"] or (f_ean and not s["kind"]) else "upc"] += 1
            rows_a.append([code, x3, inload, src_text, len(src_text), s["kind"] or "EAN field only", s["name"], p1, p2,
                           s["article"], s["ean"] or f_ean, f_ean, f_bar, open_lines, last[:10], cust, dnu, note])
        elif len(src_text) > WIDTH and inload != "N":
            n["long"] += 1
            # with --load, only the ones on open sales orders are listed (thousands more are cut the same way)
            if loaded is None or float(open_lines or 0) > 0:
                n["long_listed"] += 1
                long_ws.append([code, x3, src_text, len(src_text), p1, p2, open_lines, last[:10], cust, note])
    rows_a.sort(key=lambda x: (x[2] == "N", x[0]))
    for row in rows_a:
        ws.append(row)
    cols = wb.create_sheet("Access columns")
    cols.append(["Table", "Column", "Type", "Length"])
    for r in g.get("COLUMNS", []):
        cols.append((r + [""] * 5)[1:5])
    rm = wb.create_sheet("Read me", 0)
    for line in [
        "Product names, article numbers and EAN barcodes - from Access, for Sage X3",
        "",
        "Access keeps a customer's article number and the EAN inside description 3 (e.g. '<name> 4939435927 EAN "
        "40585464516'). Sage X3's description holds 30 characters, so they were cut off at the load.",
        "Each description is split into the name (descriptions 1 and 2, 30 characters each), the article number and "
        "the EAN - for the fields Sage X3 has for them (the product's EAN code, and the customer's own product reference).",
        "Please check the 'Article and EAN' sheet: is each name, article number and EAN right? Change anything that isn't.",
        "'Over 30, no numbers': descriptions longer than 30 characters with no article / EAN, on open sales orders - "
        "how each would read in two fields of 30 (with the product file given, the rest are counted below, not listed).",
        "'Access columns': any column in Access that looks like a barcode or a customer part number (from the query).",
        "",
        f"Article + EAN / EAN only: {n['ean']:,}   UPC (article number): {n['upc']:,}   Over 30 with no numbers: "
        f"{n['long']:,} (listed: {n['long_listed']:,})   Too long even for two fields: {n['still']:,}   With Access's own EAN / barcode field: "
        f"{n['field']:,}" + ("" if loaded is None else f"   Not in the go-live load (listed last): {n['notload']:,}"),
        "Read-only: nothing in Access or Sage X3 was changed.",
    ]:
        rm.append([line])
    rm.column_dimensions["A"].width = 140
    rm["A1"].font = Font(bold=True, size=13)
    for sh in (ws, long_ws, cols):
        for c in sh[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="2F5D62")
            c.alignment = Alignment(wrap_text=True, vertical="top")
        sh.freeze_panes = "B2"
        for col in sh.columns:
            sh.column_dimensions[col[0].column_letter].width = min(60, max(10, max(len(str(c.value or "")) for c in col) + 2))
    wb.save(out)
    print(f"{out}: {n['ean']} article + EAN, {n['upc']} UPC, {n['long']} over 30 with no numbers, "
          f"{n['still']} too long for two fields, {n['field']} with Access's own EAN / barcode field"
          + ("" if loaded is None else f", {n['notload']} not in the go-live load"))


if __name__ == "__main__":
    a = sys.argv[1:]
    ld = None
    if "--load" in a:
        i = a.index("--load")
        ld = a[i + 1] if i + 1 < len(a) else None
        a = a[:i] + a[i + 2:]
    if len(a) != 2 or ("--load" in sys.argv and not ld):
        sys.exit(__doc__)
    main(a[0], a[1], ld)
