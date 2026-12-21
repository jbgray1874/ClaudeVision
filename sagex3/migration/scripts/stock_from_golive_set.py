"""The stock take-on file (YA004SMR) priced by the go-live master data set's rules (21 Dec 2026, SCRUM-414 / SCRUM-429).

Takes the stock lines of a take-on file already built from Access (the YA004SMR load file, or a workbook tab holding its
columns from VCRDES on, e.g. Jim's "Original SDI Data SMR") and prices every line the way the go-live set values it,
the same rules as run_transactions.py:

  1. the lot price as built from Access
  2. James Ryan's "Standard material/purchase cost" where his field has a value (SDI_standard_material_cost.xlsx,
     rows 'James Ryan's field') - every product, all stock (mandated, 18 Dec)
  3. made products (FGML) at the set's standard (YITC, the go-live cost year): his material + labour and manufacturing,
     the same figure Sage X3 posts made stock at
  4. OFF unless --zero-at-standard: a raw-material / bought-in line still at £0 takes the set's standard where it has
     one - the figure Sage X3 falls back to for a £0 line (Jim's second point). Left off (21 Dec, James Gray): James
     Ryan / Simon are setting values in Access, so £0 lines stay £0 until they do
  5. customer-owned at £0 (agreed with Acuity, 17 Dec). James Ryan / Simon will give many customer-owned lines a
     value; when they do, this rule changes in one place (the CO branch below) and the file is re-run

Raw materials (RAWML) and bought-in (FGSL) therefore carry material only. Quantities, locations and status are
unchanged; the supplier lot is left blank (lot management is off in Sage X3, 9 Dec). Posted date = --stock-date.

When the stock is re-extracted (after James Ryan's / Simon's changes in Access), run_transactions.py applies the same
rules to the new extract; this script reprices an existing file without a re-extract.

Writes, into --out: YA004SMR_SDI.txt (19 fields, ; separated, CRLF, cp850, as every load file) and
SDI_stock_take-on.xlsx (read me, totals by category, every line with its price before / after and why).

Usage: stock_from_golive_set.py STOCK (.txt | .xlsx) SET (folder | zip) --out DIR --stock-date yyyymmdd [--sheet TAB]
       [--zero-at-standard]
"""
import argparse
import io
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "rebuild"))
from common import ENC, load_value                      # noqa: E402
from compare_golive_sets import costs, load, products   # noqa: E402

HEAD = ["VCRTYP", "VCRNUM", "STOFCY", "IPTDAT", "VCRDES", "TRSCOD", "VCRLIN", "ITMREF", "PCU", "QTYPCU", "STU",
        "QTYSTU", "PRI", "PCU", "QTYPCU", "BPSLOT", "LOT", "LOC", "STA"]


def num(v):
    try:
        return float(str(v).strip() or 0)
    except ValueError:
        return 0.0


def stock_lines(path, sheet):
    """[(VCRDES .. STA) 14 fields] from a YA004SMR load file or a workbook tab with those columns."""
    path = Path(path)
    if path.suffix.lower() == ".txt":
        out = []
        for ln in path.read_bytes().decode(ENC).split("\r\n"):
            if ln:
                f = ln.split(";")
                if len(f) != 19:
                    raise SystemExit(f"STOP: {path} has a line with {len(f)} fields, not 19")
                out.append(f[4:5] + f[6:19])
        return out
    ws = load_workbook(path, read_only=True, data_only=True)[sheet]
    out = []
    for r in ws.iter_rows(values_only=True):
        if not r or r[0] in (None, "VCRDES", "Description") or r[2] in (None, ""):
            continue
        out.append(["" if v is None else v for v in r[:14]])
    return out


def set_book(src, name):
    src = Path(src)
    if src.is_dir():
        return load_workbook(src / name, read_only=True)
    return load_workbook(io.BytesIO(zipfile.ZipFile(src).read(name)), read_only=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("stock")
    ap.add_argument("set")
    ap.add_argument("--out", required=True)
    ap.add_argument("--stock-date", required=True)
    ap.add_argument("--sheet", default="Original SDI Data SMR")
    ap.add_argument("--zero-at-standard", action="store_true",
                    help="give a raw-material / bought-in line at £0 the set's standard (off by default, 21 Dec)")
    a = ap.parse_args(argv)
    if not (len(a.stock_date) == 8 and a.stock_date.isdigit()):
        raise SystemExit("STOP: --stock-date must be yyyymmdd")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    s = load(a.set)
    cat = products(s)
    std = {}
    for (p, year), v in costs(s).items():
        if p not in std or year > std[p][0]:
            std[p] = (year, v)
    field, co = {}, set()
    for r in set_book(a.set, "SDI_standard_material_cost.xlsx")["Every product"].iter_rows(min_row=2, values_only=True):
        if not r or not r[0]:
            continue
        why = str(r[5] or "")
        if why.startswith("customer-owned"):
            co.add(str(r[0]))
        elif why == "James Ryan's field" and num(r[3]) > 0:
            field[str(r[0])] = num(r[3])

    lines = stock_lines(a.stock, a.sheet)
    rows, tot = [], defaultdict(lambda: [0, 0.0, 0.0])
    for n, f in enumerate(lines, 1):
        p = str(f[2]).strip()
        qty, before = num(f[6]), num(f[7])
        c = "customer-owned" if p in co else cat.get(p, "not in the set")
        if p in co:
            price, why = 0.0, "customer-owned: £0"
        elif c == "FGML" and p in std:
            price, why = std[p][1], f"made: go-live standard ({std[p][0]}), James Ryan's material + labour"
        elif p in field:
            price, why = field[p], "James Ryan's field (material)"
        elif a.zero_at_standard and before == 0 and std.get(p, ("", 0))[1] > 0:
            price, why = std[p][1], "£0 in Access, no value in James Ryan's field: the set's standard (what Sage X3 posts)"
        else:
            price, why = before, ("made, no standard in the set: lot price kept - CHECK" if c == "FGML" else
                                  "£0 in Access, no value in James Ryan's field: £0 (Sage X3 posts the set's standard "
                                  f"{std[p][1]:.5f})" if before == 0 and std.get(p, ("", 0))[1] > 0 else
                                  "no value in James Ryan's field: lot price kept")
        line = ["19", "", "S01A", a.stock_date, p, "", n, p, f[3], f[4], f[5], f[6], round(price, 5), f[8], f[9], "",
                "", f[12], f[13] or "A"]
        rows.append(line + [before, round(qty * before, 2), round(qty * price, 2), c, why])
        t = tot[c]
        t[0] += 1
        t[1] += qty * before
        t[2] += qty * price

    txt = out / "YA004SMR_SDI.txt"
    with open(txt, "w", newline="", encoding=ENC, errors="replace") as fh:
        for r in rows:
            vals = [load_value(v) for v in r[:19]]
            if any(";" in v or "\r" in v or "\n" in v for v in vals):
                raise SystemExit(f"STOP: a ; or line break inside a value on line {r[6]}")
            fh.write(";".join(vals) + "\r\n")

    wb = Workbook()
    rm = wb.active
    rm.title = "Read me"
    for t in ["Stock take-on (YA004SMR) priced by the go-live master data set's rules - SDI, generated, not edited by hand.",
              "Raw materials (RAWML) and bought-in (FGSL): material only - James Ryan's 'Standard material/purchase cost', "
              "or the lot price where his field is empty.",
              "Made (FGML): the go-live standard - James Ryan's material + labour and manufacturing - the figure Sage X3 posts.",
              "Customer-owned: £0 for now. James Ryan and Simon are setting values in Access for many customer-owned "
              "lines; once they have, the re-run carries those values in.",
              ("Lines at £0 in Access with nothing in James Ryan's field: given the set's standard (--zero-at-standard)."
               if a.zero_at_standard else
               "Lines at £0 in Access with nothing in James Ryan's field stay at £0 until a value is set in Access. "
               "Where the set has a standard for one, Sage X3 posts it at that standard, so the file and the posting "
               "differ on those lines (see 'Stock lines', Why)."),
              "Quantities, locations and status as built from Access; supplier lot blank (lot management off in Sage X3).",
              "Highlighted in 'Stock lines': amber = customer-owned, set to £0 (also listed in 'Customer-owned at £0', "
              "with Access's lot value); red = £0 in Access with a standard in the set, which Sage X3 posts; grey = £0 in "
              "Access with no standard, posts at £0 (both listed in 'Other lines at £0').",
              f"Posted date {a.stock_date}. Source lines: {Path(a.stock).name}; set: {Path(a.set).name}.",
              "Re-run after James Ryan's / Simon's changes in Access: the same rules on the fresh extract."]:
        rm.append([t])
    rm.column_dimensions["A"].width = 130
    ws = wb.create_sheet("Totals")
    ws.append(["Category", "Lines", "Value before (as built from Access)", "Value now", "Difference"])
    for c in sorted(tot):
        n, b, v = tot[c]
        ws.append([c, n, round(b, 2), round(v, 2), round(v - b, 2)])
    ws.append(["Total", sum(t[0] for t in tot.values()), round(sum(t[1] for t in tot.values()), 2),
               round(sum(t[2] for t in tot.values()), 2), round(sum(t[2] - t[1] for t in tot.values()), 2)])
    for col, w in zip("ABCDE", (20, 10, 34, 18, 16)):
        ws.column_dimensions[col].width = w
    # 21 Dec (James Gray): the £0 lines highlighted and listed - customer-owned (the rule agreed with Acuity, Access's
    # lot value set to £0) apart from the other £0 lines (already £0 in Access, nothing in James Ryan's field)
    co_rows = [r for r in rows if r[22] == "customer-owned"]
    z_rows = [r for r in rows if r[22] != "customer-owned" and r[12] == 0]
    post = {id(r): (std[r[7]][1] if std.get(r[7], ("", 0))[1] > 0 else 0.0) for r in z_rows}
    z_std = [r for r in z_rows if post[id(r)] > 0]
    co_lot = round(sum(num(r[11]) * num(r[19]) for r in co_rows), 2)   # same basis as Totals (unrounded lines)
    z_post = round(sum(post[id(r)] * num(r[11]) for r in z_std), 2)
    ws.append([])
    ws.append(["Lines at £0", "Lines", "Access lot value", "Sage X3 posts", "Tab"])
    ws.append(["Customer-owned (rule agreed with Acuity)", len(co_rows), co_lot, 0, "Customer-owned at £0"])
    ws.append(["Other £0 lines with a standard in the set", len(z_std), 0, z_post, "Other lines at £0"])
    ws.append(["Other £0 lines with no standard", len(z_rows) - len(z_std), 0, 0, "Other lines at £0"])
    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["E"].width = 24
    for c in ws[ws.max_row - 3]:
        c.font = Font(bold=True)

    fill_co, fill_std, fill_zero = (PatternFill("solid", fgColor=c) for c in ("FFE699", "F8CBAD", "D9D9D9"))
    sl = wb.create_sheet("Stock lines")
    sl.append(HEAD + ["Price before", "Value before", "Value now", "Category", "Why"])
    for r in rows:
        sl.append(r)
        fill = (fill_co if r[22] == "customer-owned" else None if r[12] != 0 else
                fill_std if post.get(id(r), 0) > 0 else fill_zero)
        if fill:
            for c in sl[sl.max_row]:
                c.fill = fill

    co = wb.create_sheet("Customer-owned at £0")
    co.append(["Product", "Quantity", "Location", "Access lot price", "Access lot value", "Value in this file", "Note"])
    for r in co_rows:
        co.append([r[7], num(r[11]), r[17], r[19], num(r[11]) * num(r[19]), 0, "£0 by the rule agreed with Acuity (17 Dec). James Ryan / "
                   "Simon to give a value where it should carry one: set it in Access and the re-run carries it in."])
    co.append(["Total", None, None, None, co_lot, 0, f"{len(co_rows):,} lines"])
    ot = wb.create_sheet("Other lines at £0")
    ot.append(["Product", "Category", "Quantity", "Location", "Set's standard", "Value Sage X3 posts", "Note"])
    for r in sorted(z_rows, key=lambda r: (-post[id(r)], r[7])):
        v = post[id(r)]
        ot.append([r[7], r[22], num(r[11]), r[17], v or None, round(v * num(r[11]), 2),
                   "£0 in Access, nothing in James Ryan's field: Sage X3 posts the set's standard" if v else
                   "£0 in Access, nothing in James Ryan's field, no standard: posts at £0"])
    ot.append(["Total", None, None, None, None, z_post, f"{len(z_rows):,} lines ({len(z_std):,} with a standard)"])
    for t_, fill in ((co, fill_co), (ot, None)):
        for col, w in zip("ABCDEFG", (22, 12, 10, 16, 16, 18, 90)):
            t_.column_dimensions[col].width = w
        for c in t_[t_.max_row]:
            c.font = Font(bold=True)
        if fill:
            continue
        for row in t_.iter_rows(min_row=2, max_row=t_.max_row - 1):
            for c in row:
                c.fill = fill_std if row[4].value else fill_zero
    for row in co.iter_rows(min_row=2, max_row=co.max_row - 1):
        for c in row:
            c.fill = fill_co
    for s_ in wb.worksheets:
        for c in s_[1]:
            c.font = Font(bold=True)
    wb.save(out / "SDI_stock_take-on.xlsx")

    zero = sum(1 for r in rows if r[12] == 0 and r[22] != "customer-owned")
    print(f"{len(rows):,} lines -> {txt}")
    for c in sorted(tot):
        print(f"  {c:16} {tot[c][0]:6,} lines  before {tot[c][1]:14,.2f}  now {tot[c][2]:14,.2f}")
    print(f"  total            before {sum(t[1] for t in tot.values()):,.2f}  now {sum(t[2] for t in tot.values()):,.2f}")
    print(f"  lines at £0 that aren't customer-owned: {zero}")


if __name__ == "__main__":
    main()
