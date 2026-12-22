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
  6. 21 Dec: a line whose product isn't in the set's product file (its stock in Access went to 0 after the stock
     lines were taken, so the activity rule left it out) is priced by the same rules from Access's own lists
     (--access-co, --access-field, --extract): customer-owned at James Ryan's field or £0, else James Ryan's
     field, else the lot price. It is
     kept and highlighted (rule 1f), but Sage X3 rejects it, so it posts nothing; at cut-over stock and products come
     from one extract and there are none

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
from workbook_style import style_workbook                # noqa: E402

HEAD = ["VCRTYP", "VCRNUM", "STOFCY", "IPTDAT", "VCRDES", "TRSCOD", "VCRLIN", "ITMREF", "PCU", "QTYPCU", "STU",
        "QTYSTU", "PRI", "PCU", "QTYPCU", "BPSLOT", "LOT", "LOC", "STA"]
# the workbook's headings: plain English, the load file's field code in brackets (the .txt itself has no headings)
LABELS = ["Entry type (VCRTYP)", "Entry no. (VCRNUM)", "Site (STOFCY)", "Posted date (IPTDAT)", "Description (VCRDES)",
          "Transaction (TRSCOD)", "Line (VCRLIN)", "Product (ITMREF)", "Unit (PCU)", "Qty in unit (QTYPCU)",
          "Stock unit (STU)", "Quantity (QTYSTU)", "Price (PRI)", "Unit (PCU)", "Qty in unit (QTYPCU)",
          "Supplier lot (BPSLOT)", "Lot (LOT)", "Location (LOC)", "Status (STA)"]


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


KEPT = "kept"
STALE = ("Route x rate, through the BOM (no lots when labour was read)",
         "No route of its own: material only (no lots when labour was read)")


def made_label(src):
    """A short name for the labour workbook's 'Where it came from'."""
    if src == KEPT:
        return "Standard kept from SDI's original cost import (includes labour)"
    if src.startswith("Access's own labour"):
        return "Access's own labour (its labour views)"
    if "no route of its own" in src:
        return STALE[1]
    if src.startswith("route x rate (no stock in Access)"):
        return STALE[0]
    if src.startswith("placeholder route"):
        return "Placeholder route: material only"
    return src[:60]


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
    ap.add_argument("--access-co", help="sql/customer_owned_parts.sql output: prices lines whose product isn't in the set")
    ap.add_argument("--access-field", help="sql/standard_material_cost.sql output: the same")
    ap.add_argument("--extract", help="the run's extract_products.txt, to map Access codes to Sage X3 codes")
    ap.add_argument("--customer-owned-at-zero", action="store_true",
                    help="22 Dec: customer-owned at £0 whatever James Ryan's field holds - only for a trial set that must match the figures already sent. Off for the live run")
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
    field, co, co_val = {}, set(), {}
    for r in set_book(a.set, "SDI_standard_material_cost.xlsx")["Every product"].iter_rows(min_row=2, values_only=True):
        if not r or not r[0]:
            continue
        why = str(r[5] or "")
        if why.startswith("customer-owned"):
            co.add(str(r[0]))
            if why == "customer-owned: James Ryan's field" and num(r[4]) > 0:      # 21 Dec: his value, from Access
                co_val[str(r[0])] = num(r[4])
        elif why == "James Ryan's field" and num(r[3]) > 0:
            field[str(r[0])] = num(r[3])

    # 21 Dec (James Gray): where the labour in each made stock line comes from, from the set's labour workbook
    labour = {}
    try:
        for r in set_book(a.set, "SDI_labour_and_manufacturing.xlsx")["Made products"].iter_rows(min_row=2,
                                                                                               values_only=True):
            if r and r[0]:
                labour[str(r[0])] = (num(r[2]), str(r[4] or ""))
    except (KeyError, FileNotFoundError):
        labour = None

    # 21 Dec: Access's own lists, for a line whose product isn't in the set (rule 6)
    out_co, out_field = set(), {}
    if a.access_co and a.access_field and a.extract:
        from amend_acuity_set import from_access
        from apply_standard_material_cost import field_from_access
        out_co = set(from_access(Path(a.access_co), Path(a.extract))[0])
        out_field = field_from_access(a.access_field, a.extract)[0]

    lines = stock_lines(a.stock, a.sheet)
    rows, tot = [], defaultdict(lambda: [0, 0.0, 0.0])
    for n, f in enumerate(lines, 1):
        p = str(f[2]).strip()
        qty, before = num(f[6]), num(f[7])
        if p not in cat and p.endswith("S") and p[:-1] in co:
            # 22 Dec: a customer-owned sub-assembly is FGSL, so it has no S copy - its stock sits on the product itself
            # (rebuild/products.py). Only an older stock file still carries the S code.
            p = p[:-1]
            f = tuple(f[:2]) + (p,) + tuple(f[3:])
        c = "Customer-owned" if p in co else cat.get(p, "not in the set")
        if c == "not in the set" and (out_co or out_field):
            nf = " - product not in the product file, so Sage X3 rejects this line (its stock in Access is now 0)"
            if p in out_co:
                price, why = ((out_field[p], "customer-owned in Access: James Ryan's field" + nf)
                              if out_field.get(p, 0) > 0 and not a.customer_owned_at_zero else (0.0, "customer-owned in Access: £0" + nf))
            elif out_field.get(p, 0) > 0:
                price, why = out_field[p], "James Ryan's field (material)" + nf
            else:
                price, why = before, "no value in James Ryan's field: lot price kept" + nf
        elif p in co:      # 21 Dec (James Gray): James Ryan's value from Access where he has set one, else £0
            price, why = ((co_val[p], "customer-owned: James Ryan's field") if p in co_val
                          else (0.0, "customer-owned: £0 in this set" if a.customer_owned_at_zero else
                                "customer-owned: £0 (no value in James Ryan's field)"))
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
    # the Read me is written at the end, when every count is known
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
    co_rows = [r for r in rows if r[22] == "Customer-owned"]
    out_rows = [r for r in rows if r[22] == "not in the set"]
    z_rows = [r for r in rows if r[22] != "Customer-owned" and r[12] == 0]
    post = {id(r): (std[r[7]][1] if std.get(r[7], ("", 0))[1] > 0 else 0.0) for r in z_rows}
    z_std = [r for r in z_rows if post[id(r)] > 0]
    co_lot = round(sum(num(r[11]) * num(r[19]) for r in co_rows), 2)   # same basis as Totals (unrounded lines)
    co_file = round(sum(num(r[11]) * num(r[12]) for r in co_rows), 2)
    co_valued = [r for r in co_rows if num(r[12]) > 0]
    z_post = round(sum(post[id(r)] * num(r[11]) for r in z_std), 2)
    ws.append([])
    ws.append(["Lines at £0", "Lines", "Access lot value", "Sage X3 posts", "Tab"])
    ws.append(["Customer-owned (James Ryan's field, else £0)", len(co_rows), co_lot, co_file, "Customer-owned"])
    ws.append(["Other £0 lines with a standard in the set", len(z_std), 0, z_post, "Other lines at £0"])
    ws.append(["Other £0 lines with no standard", len(z_rows) - len(z_std), 0, 0, "Other lines at £0"])
    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["E"].width = 24
    for c in ws[ws.max_row - 3]:
        c.font = Font(bold=True)

    fill_co, fill_std, fill_zero = (PatternFill("solid", fgColor=c) for c in ("FFE699", "F8CBAD", "D9D9D9"))
    sl = wb.create_sheet("Stock lines")
    sl.append(LABELS + ["Price as built from Access", "Value as built from Access", "Value in this file", "Category",
                        "Why it has this price"])
    for r in rows:
        sl.append(r)
        fill = (fill_co if r[22] == "Customer-owned" else None if r[12] != 0 else
                fill_std if post.get(id(r), 0) > 0 else fill_zero)
        if fill:
            for c in sl[sl.max_row]:
                c.fill = fill

    co = wb.create_sheet("Customer-owned")
    co.append(["Product", "Quantity", "Location", "Access lot price", "Access lot value", "Value in this file", "Note"])
    for r in co_rows:
        co.append([r[7], num(r[11]), r[17], r[19], num(r[11]) * num(r[19]), num(r[11]) * num(r[12]), r[23]])
    co.append(["Total", None, None, None, co_lot, co_file, f"{len(co_rows):,} lines ({len(co_valued):,} with a value)"])
    ot = wb.create_sheet("Other lines at £0")
    ot.append(["Product", "Category", "Quantity", "Location", "Set's standard", "Value Sage X3 posts", "Note"])
    for r in sorted(z_rows, key=lambda r: (-post[id(r)], r[7])):
        v = post[id(r)]
        ot.append([r[7], r[22], num(r[11]), r[17], v or None, round(v * num(r[11]), 2),
                   "Sage X3 posts the set's standard" if v else "No standard: posts at £0"])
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
    made = defaultdict(lambda: [0, set(), 0.0, 0.0])
    for r in rows:
        if r[22] != "FGML":
            continue
        lab_unit, src = (labour or {}).get(r[7], (0.0, KEPT if labour is not None else "labour workbook not in the set"))
        m = made[made_label(src)]
        m[0] += 1
        m[1].add(r[7])
        m[2] += num(r[11]) * lab_unit
        m[3] += r[21]
    stale = sum(m[0] for k, m in made.items() if k in STALE)
    stale_p = len(set().union(*[m[1] for k, m in made.items() if k in STALE]))
    made_rm = [[], ["MADE STOCK: WHERE ITS LABOUR COMES FROM (from SDI_labour_and_manufacturing.xlsx)"]]
    for k, m in sorted(made.items(), key=lambda x: -x[1][3]):
        made_rm.append([k, f"{m[0]:,} lines, {len(m[1]):,} products: £{m[2]:,.2f} of labour in £{m[3]:,.2f} of stock."])
    if stale:
        made_rm.append(["CHECK", f"{stale:,} made lines ({stale_p:,} products) had no stock lots in Access when the labour "
                        "was read, so they take route x rate instead of Access's own labour: the stock quantities and the "
                        "labour came from different extracts. At cut-over, build both from the same extract."])
    n_all, b_all, v_all = len(rows), sum(t[1] for t in tot.values()), sum(t[2] for t in tot.values())
    fifo = ("Material only: James Ryan's figure (Access 'Standard material/purchase cost'), or Access's lot price "
            "where his field is empty.")
    for r_i, t in enumerate([
        ["Stock take-on for Sage X3 (YA004SMR): how every line is priced"],
        ["Generated by scripts/stock_from_golive_set.py from the stock lines built from Access and the go-live master "
         "data set. Nothing is edited by hand; a re-run applies the same rules to a fresh extract."],
        [],
        ["THE FILE"],
        ["Load file", f"YA004SMR_SDI.txt: {n_all:,} lines, posted date {a.stock_date}, site S01A, status A. Quantities "
         "and locations as built from Access. Supplier lot blank (lot management is off in Sage X3)."],
        ["Value", f"£{v_all:,.2f} in this file (£{b_all:,.2f} as built from Access)."],
        [],
        ["HOW EACH TYPE OF STOCK IS PRICED"],
        ["Made in the UK (FGML)", "The go-live standard in YITC_SDI: James Ryan's material plus Access's labour and "
         "manufacturing. Sage X3 posts made stock at its standard, so the file and the posting agree."],
        ["Raw materials (RAWML)", fifo],
        ["Bought-in (FGSL)", fifo],
        ["Customer-owned", f"£0 on all {len(co_rows):,} lines in this set, as in the figures already sent. Access holds "
         f"£{co_lot:,.2f} of lot value on them. James Ryan's values go in at the live run."] if a.customer_owned_at_zero else
        ["Customer-owned", f"James Ryan's 'Standard material/purchase cost' where he has set one in Access "
         f"({len(co_valued):,} lines, £{co_file:,.2f}); otherwise £0 ({len(co_rows) - len(co_valued):,} lines). Access "
         f"holds £{co_lot:,.2f} of lot value on these {len(co_rows):,} lines. James Ryan and Simon are setting values; "
         "the re-run carries them in."],
        [],
        ["THE LINES AT £0 (highlighted on 'Stock lines')"],
        ["Amber", f"Customer-owned ({len(co_rows):,} lines, {len(co_valued):,} with a value from James Ryan's field). "
         "Listed on 'Customer-owned' with Access's lot value."],
        ["Red", f"£0 in Access with nothing in James Ryan's field, but a standard in the set: Sage X3 posts them at "
         f"that standard ({len(z_std):,} lines, £{z_post:,.2f})."],
        ["Grey", f"£0 in Access with nothing in James Ryan's field and no standard: they post at £0 "
         f"({len(z_rows) - len(z_std):,} lines)."],
        ["", "Red and grey are listed on 'Other lines at £0'. They stay at £0 until a value is set in Access."
         if not a.zero_at_standard else "--zero-at-standard was on: £0 lines with a standard were given it."],
        *([[], ["PRODUCT NOT IN THE PRODUCT FILE (category 'not in the set')"],
           ["Lines", f"{len(out_rows):,} lines, {len({r[7] for r in out_rows}):,} products, £{sum(r[21] for r in out_rows):,.2f} "
                     "in this file. Access holds no stock of these products now, so the activity rule left them out of "
                     "the product file; the stock lines were taken earlier. Sage X3 rejects these lines, so it posts "
                     "nothing for them. Priced by the same rules from Access's own lists: customer-owned £0, else "
                     "James Ryan's field, else the lot price. At cut-over stock and products come from one extract, "
                     "so there are none."]] if out_rows else []),
        *made_rm,
        [],
        ["TABS"],
        ["Totals", "By category, as built from Access and in this file, and the lines at £0."],
        ["Customer-owned", "Every customer-owned line, with Access's lot price and value and the value in this file."],
        ["Other lines at £0", "Every other line at £0, with the standard Sage X3 posts where there is one."],
        ["Stock lines", "Every line as it goes into the load file (field codes in brackets), with the price and value "
         "as built from Access, the value in this file, the category and why it has its price."],
        [],
        ["RE-RUNS"],
        ["Changing a value", "Change the product's 'Standard material/purchase cost' in Access. A lot's own cost "
         "counts only where that field is empty. The same command on a fresh extract then rebuilds this file."],
    ], 1):
        for c_i, v in enumerate(t, 1):            # explicit rows: an earlier pass touched row 1, so append would skip it
            rm.cell(r_i, c_i, v)
    for row in rm.iter_rows(min_col=1, max_col=1):
        fill = {"Amber": fill_co, "Red": fill_std, "Grey": fill_zero}.get(row[0].value)
        if fill:
            row[0].fill = fill
    wb.move_sheet("Stock lines", offset=len(wb.sheetnames) - 1 - wb.sheetnames.index("Stock lines"))
    wb.save(out / "SDI_stock_take-on.xlsx")
    style_workbook(out / "SDI_stock_take-on.xlsx")

    zero = sum(1 for r in rows if r[12] == 0 and r[22] != "Customer-owned")
    for k, m in sorted(made.items(), key=lambda x: -x[1][3]):
        print(f"  made stock, {k}: {m[0]:,} lines, labour £{m[2]:,.2f}, value £{m[3]:,.2f}")
    if stale:
        print(f"  CHECK: {stale:,} made lines had no lots when the labour was read - stock and labour from different "
              "extracts; build both from the same extract at cut-over")
    print(f"{len(rows):,} lines -> {txt}")
    for c in sorted(tot):
        print(f"  {c:16} {tot[c][0]:6,} lines  before {tot[c][1]:14,.2f}  now {tot[c][2]:14,.2f}")
    print(f"  total            before {sum(t[1] for t in tot.values()):,.2f}  now {sum(t[2] for t in tot.values()):,.2f}")
    print(f"  lines at £0 that aren't customer-owned: {zero}")


if __name__ == "__main__":
    main()
