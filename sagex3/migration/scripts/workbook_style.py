"""House style for the workbooks SDI sends with the go-live set (21 Dec 2026, SCRUM-414).

James Gray: "the s/sheet as pretty and professional as possible". The build applies this to every workbook it writes,
so a re-run looks the same. It changes no value, only how the workbook looks:

  * 'Read me' tabs come first: no gridlines, the title in navy, section headings (lines in CAPITALS) in navy on a pale
    band, text wrapped, rows sized to their text.
  * Table tabs: a navy heading row (white, bold, wrapped), frozen under the heading, filters on, columns sized to
    their content. Money shows as £ with 2 decimals (up to 5 for unit costs), quantities with thousands separators.
    A row starting "Total" is bold with a rule above. A heading row after a blank row (a second block) is styled as a
    heading too. Fills already on data rows (e.g. the stock highlights) are kept.

Usage: workbook_style.py FILE_OR_FOLDER [...]   styles every .xlsx given, or every .xlsx in each folder
"""
import math
import sys
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

NAVY, PALE, RULE, INK = "1F3864", "DCE6F1", "8EA9DB", "262626"
FONT = "Calibri"
HEAD_FILL = PatternFill("solid", fgColor=NAVY)
BAND_FILL = PatternFill("solid", fgColor=PALE)
TOP_RULE = Border(top=Side(style="thin", color=NAVY))
MONEY_2 = "£#,##0.00;-£#,##0.00"
MONEY_5 = "£#,##0.00###;-£#,##0.00###"
QTY_0, QTY_4 = "#,##0", "#,##0.0###"
LONG_TEXT = ("note", "why", "detail", "logic", "fields", "what", "description", "change", "comment", "source",
             "came from", "text")


def kind(header):
    """'qty', 'money' (a value: always to the penny), 'unit' (a price or cost per unit: up to 5 decimals) or None."""
    h = str(header or "").strip().lower()
    if h in ("per", "lines") or any(w in h for w in ("quantity", "qty", "lines", "operations", "runs ", "loops",
                                                     "products / codes", "count")):
        return "qty"
    if any(w in h for w in ("value", "total", "difference", "posts", "amount", "summed", "on the stock lots")):
        return "money"
    if any(w in h for w in ("cost", "price", "standard", "rate", "labour", "material", "overhead", "£")):
        return "unit"
    return None


def number_format(k, v):
    if k == "money":
        return MONEY_2
    if k == "unit":
        return MONEY_2 if abs(v * 100 - round(v * 100)) < 1e-6 else MONEY_5
    if k == "qty":
        return QTY_0 if float(v).is_integer() else QTY_4
    return None


def shown(v, fmt):
    """Roughly how many characters a cell shows (for column widths)."""
    if v is None:
        return 0
    if isinstance(v, (int, float)) and fmt:
        return len(f"{v:,.2f}") + (1 if "£" in fmt else 0)
    return max(len(s) for s in str(v).split("\n"))


def fit_height(row, widths, base=13.5):
    lines = 1
    for c in row:
        if c.value is None:
            continue
        w = widths.get(c.column_letter, 10)
        for part in str(c.value).split("\n"):
            lines = max(lines, math.ceil(len(part) / max(w * 1.25, 1)) or 1)
    return max(15.0, base * lines)


def is_section(text):
    """A heading line: its words before any bracket are in CAPITALS (e.g. 'THE LINES AT £0 (highlighted ...)')."""
    head = text.split("(")[0].strip()
    return len(head) > 3 and any(ch.isalpha() for ch in head) and head == head.upper()


def style_readme(ws):
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = NAVY
    two = any(len(r) > 1 and r[1].value not in (None, "") for r in ws.iter_rows())
    widths = {"A": 46, "B": 112} if two else {"A": 140}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w
    span = {"A": sum(widths.values())}
    for i, row in enumerate(ws.iter_rows(max_col=len(widths)), 1):
        a = row[0]
        text = str(a.value or "")
        row = [c for c in row if not isinstance(c, MergedCell)]     # a re-run: B is already merged into A
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
            c.font = Font(name=FONT, size=10, bold=bool(c.font and c.font.bold), color=INK)
        alone = two and text and (len(row) < 2 or row[1].value in (None, ""))
        if alone and f"A{i}:B{i}" not in {str(m) for m in ws.merged_cells.ranges}:
            ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=2)
        if i == 1:
            a.font = Font(name=FONT, size=15, bold=True, color=NAVY)
            a.alignment = Alignment(wrap_text=False, vertical="center")
            ws.row_dimensions[1].height = 30
            continue
        if text and is_section(text):
            for c in row:
                c.fill = BAND_FILL
                c.font = Font(name=FONT, size=10, bold=True, color=NAVY)
            a.alignment = Alignment(vertical="center")
            ws.row_dimensions[i].height = 20
            continue
        if two and text and not alone:
            a.font = Font(name=FONT, size=10, bold=True, color=INK)
        ws.row_dimensions[i].height = fit_height([a] if alone else row, span if alone else widths)


YES_NO = {"Yes", "No", "Y", "N"}


def column_shape(ws, r, j):
    """'num' when the cells under a heading are numbers, 'flag' when they are Yes/No, else 'text'."""
    nums = flags = other = 0
    for i in range(r + 1, min(ws.max_row, r + 60) + 1):
        v = ws.cell(i, j).value
        if v is None or v == "":
            if nums + flags + other:
                break
            continue
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            nums += 1
        elif str(v).strip() in YES_NO:
            flags += 1
        else:
            other += 1
    if nums and nums >= other:
        return "num"
    if flags and not other and not nums:
        return "flag"
    return "text"


def head_row(ws, r):
    """Navy heading row; a heading sits over its figures (right) or Yes/No (centre)."""
    for c in ws[r]:
        if c.value is None:
            continue
        shape = column_shape(ws, r, c.column)
        c.fill = HEAD_FILL
        c.font = Font(name=FONT, size=10, bold=True, color="FFFFFF")
        c.alignment = Alignment(wrap_text=True, vertical="center", indent=1 if shape != "flag" else 0,
                                horizontal={"num": "right", "flag": "center"}.get(shape, "left"))
    ws.row_dimensions[r].height = 30


NUM_ALIGN = Alignment(horizontal="right", vertical="top", indent=1)
FLAG_ALIGN = Alignment(horizontal="center", vertical="top")


def style_table(ws):
    if ws.max_row < 1 or ws.max_column < 1:
        return
    heads = [c.value for c in ws[1]]
    kinds = [kind(h) for h in heads]
    big = ws.max_row > 1500
    longcol = [any(w in str(h or "").lower() for w in LONG_TEXT) for h in heads]
    width = [min(max(len(str(h or "")), 8), 22) + 2 for h in heads]
    prev_blank = False
    for r_i, row in enumerate(ws.iter_rows(min_row=2), 2):
        vals = [c.value for c in row]
        if all(v in (None, "") for v in vals):
            prev_blank = True
            continue
        if prev_blank and all(isinstance(v, str) or v is None for v in vals):
            head_row(ws, r_i)
            prev_blank = False
            continue
        prev_blank = False
        total = str(vals[0] or "").strip().lower() == "total"
        for j, c in enumerate(row):
            v = c.value
            fmt = None
            if isinstance(v, (int, float)) and not isinstance(v, bool) and j < len(kinds):
                fmt = number_format(kinds[j], v)
                if fmt:
                    c.number_format = fmt
            if not big or r_i <= 400:
                if j < len(width):
                    width[j] = max(width[j], shown(v, fmt) + 2)
            f = c.font
            c.font = Font(name=FONT, size=10, bold=bool(total or (f and f.bold)), color=INK)
            if total:
                c.border = TOP_RULE
            pad = 1 if v is not None else 0
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                c.alignment = NUM_ALIGN            # right, with a gap before the next column
            elif isinstance(v, str) and v.strip() in YES_NO:
                c.alignment = FLAG_ALIGN
            elif j < len(longcol) and longcol[j] and not big:
                c.alignment = Alignment(horizontal="left", wrap_text=True, vertical="top", indent=pad)
            elif not big or isinstance(v, str):     # Excel only honours an indent on left/right text
                c.alignment = Alignment(horizontal="left", vertical="top", indent=pad)
    head_row(ws, 1)
    widths = {}
    for j, w in enumerate(width):
        col = ws.cell(1, j + 1).column_letter
        cap = 70 if (j < len(longcol) and longcol[j]) else 40
        widths[col] = min(max(w, 9), cap)
        ws.column_dimensions[col].width = widths[col]
    if not big:
        for r_i in range(2, ws.max_row + 1):
            row = ws[r_i]
            if any(c.alignment and c.alignment.wrap_text for c in row) and ws.row_dimensions[r_i].height is None:
                ws.row_dimensions[r_i].height = fit_height(row, widths)
    ws.freeze_panes = "A2"
    last = ws.cell(1, ws.max_column).column_letter
    end = ws.max_row
    while end > 2 and str(ws.cell(end, 1).value or "").strip().lower() in ("total", ""):
        end -= 1
    if end >= 2:
        ws.auto_filter.ref = f"A1:{last}{end}"


def page_setup(ws, title_row=True):
    """Prints landscape, one page wide, heading row repeated on every page."""
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    if ws.max_row <= 300:                    # small tabs print one page wide; a long list prints at normal size
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.page_margins.top = ws.page_margins.bottom = 0.5
    ws.oddFooter.left.text = "&A"
    ws.oddFooter.right.text = "Page &P of &N"
    if title_row:
        ws.print_title_rows = "1:1"


def style_workbook(path):
    path = Path(path)
    wb = load_workbook(path)
    for ws in wb.worksheets:
        page_setup(ws, ws.title.strip().lower() != "read me")
        if ws.title.strip().lower() == "read me":
            style_readme(ws)
        else:
            style_table(ws)
    if "Read me" in wb.sheetnames and wb.sheetnames[0] != "Read me":
        rm = wb["Read me"]
        wb.move_sheet(rm, offset=-wb.sheetnames.index("Read me"))
    wb.active = 0
    for ws in wb.worksheets:
        ws.sheet_view.tabSelected = ws.title == wb.sheetnames[0]
    wb.save(path)


def main(argv=None):
    args = argv if argv is not None else sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    files = []
    for a in args:
        p = Path(a)
        files += sorted(p.glob("*.xlsx")) if p.is_dir() else [p]
    for f in files:
        style_workbook(f)
        print(f"styled {f.name}")


if __name__ == "__main__":
    main()
