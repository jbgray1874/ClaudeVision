"""Selina's despatched-not-invoiced exceptions, matched to Access line by line, every build (SCRUM-398, 10 Dec).

    python dni_exceptions.py <run folder> <set folder>          (regenerate.py step 3d)

Selina (10 Dec, "DNI to Migrate", to Marc and James): "any orders sitting in despatched not invoiced are not due to be
migrated across to Sage to show as having been delivered ... I have attached a list of the orders that we will
definitely need migrating to show as delivered not invoiced."

Why they don't migrate today: the sales order file carries what's left to DELIVER (ordered - delivered). A line that
has gone out but isn't invoiced has nothing left to deliver, so Sage X3 gets no line and no delivery to invoice from;
the value sits in Finance's delivered-not-invoiced accrual instead.

Inputs:
  <run>/ref/*DNI*.xlsx                  Selina's list (SO Number, Part Code, Order Qty, Qty Delivered, Qty Invoiced,
                                        Balance, OS Value ...). No list: nothing to do, and the step says so.
  <run>/extract/extract_transactions.txt  its SODNI grid: every Access order line delivered more than invoiced, open or
                                        closed, with the Sage customer code and the load's price rule (10 Dec)

Writes <set>/5_dni_exceptions/DNI_exceptions_<cut-off>.xlsx - codes only:
  Read me             what this is, and the route still to confirm with Marc
  Summary             her lines and value; matched in Access now; not delivered-not-invoiced any more; the Access
                      lines she didn't list (they stay with Finance's accrual, or are invoiced in Access before go-live)
  Listed lines        each of her lines with its Access line number, the Sage customer, the quantity and value not
                      invoiced as Access holds it now, and whether the line also has something left to deliver
  Not on the list     the other delivered-not-invoiced lines in Access
  For the load        the matched lines in one plain layout (Sage customer, Access SO and line, product, quantity
                      delivered not invoiced, price, currency) - mapped to the template Marc confirms
and <set>/5_dni_exceptions/dni_lines.csv (11 Dec): the same matched lines for the Customer Services screen's "To invoice
from Access" list - copied to C:\\ProgramData\\SDI\\dni\\dni_lines_<env>.csv on the server.

Nothing here goes into the main load files until Marc confirms how Sage X3 takes them (a delivery that moves no stock,
or the line at ordered - invoiced with the same quantity of stock to deliver from). Read-only on Access and Sage X3.
"""
import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rebuild"))
from common import product_code, read_grids  # noqa: E402

HEAD = PatternFill("solid", fgColor="1F3864")
TOTAL = PatternFill("solid", fgColor="FFF2CC")
MONEY = '#,##0.00'


def num(x):
    try:
        return float(str(x).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def so_key(x):
    s = str(x or "").strip()
    return s.lstrip("0") or s


def q(x):
    return round(num(x), 4)


def read_list(path):
    """Selina's sheet: the heading row is the one holding 'SO Number' (a total sits above it)."""
    ws = load_workbook(path, read_only=True, data_only=True).worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    h = next(i for i, r in enumerate(rows) if any(str(c or "").strip().lower() == "so number" for c in r))
    head = [str(c or "").strip().lower() for c in rows[h]]
    col = {name: head.index(name) for name in head if name}
    out = []
    for r in rows[h + 1:]:
        if not r or not str(r[col["so number"]] or "").strip():
            continue
        g = lambda k: r[col[k]] if k in col and col[k] < len(r) else None  # noqa: E731
        out.append(dict(so=so_key(g("so number")), so_text=str(g("so number") or "").strip(),
                        part=str(g("part code") or "").strip().upper(), ordered=q(g("order qty")),
                        delivered=q(g("qty delivered")), invoiced=q(g("qty invoiced")), balance=q(g("balance")),
                        value=num(g("os value")), account=str(g("cus code") or "").strip().upper(),
                        po=str(g("po no") or "").strip(), project=str(g("project code") or "").strip(),
                        manager=str(g("account manager") or "").strip()))
    return out


def read_access(run):
    g, _ = read_grids(run / "extract" / "extract_transactions.txt")
    if "SODNI" not in g:
        return None                    # an extract from before 10 Dec: the step says so and the build carries on
    out = []
    for r in g["SODNI"]:       # read_grids drops the label: order, line, account, sage, part, date, status, ccy, qty x3, price
        r = [c.strip() for c in r] + [""] * 12
        if not r[0]:
            continue
        r = ["SODNI"] + r
        ordered, delivered, invoiced, price = q(r[9]), q(r[10]), q(r[11]), num(r[12])
        if ordered <= 0 or invoiced < 0 or delivered <= invoiced:   # a credit line, not despatched-not-invoiced
            continue
        out.append(dict(so=so_key(r[1]), so_text=r[1], line=r[2], account=r[3].upper(), sage=r[4].upper(),
                        part=r[5].upper(), order_date=r[6], status=r[7], ccy=r[8] or "GBP", ordered=ordered,
                        delivered=delivered, invoiced=invoiced, price=price, dni=round(delivered - invoiced, 4),
                        value=round((delivered - invoiced) * price, 2), to_deliver=round(max(ordered - delivered, 0), 4)))
    return out


def match(listed, access):
    """Each listed line to one Access line: all three quantities first, then the quantity not invoiced, then order and
    part only (its quantities have moved since the list was made)."""
    keys = [lambda r: (r["so"], r["part"], r["ordered"], r["delivered"], r["invoiced"]),
            lambda r: (r["so"], r["part"], r.get("balance", r.get("dni"))),
            lambda r: (r["so"], r["part"])]
    left, free, pairs = list(range(len(listed))), list(range(len(access))), {}
    for level, key in enumerate(keys):
        idx = defaultdict(list)
        for j in free:
            a = access[j]
            idx[key(dict(a, balance=a["dni"]))].append(j)
        still = []
        for i in left:
            b = idx.get(key(listed[i]))
            if b:
                pairs[i] = (b.pop(0), level)
            else:
                still.append(i)
        used = {j for j, _ in pairs.values()}
        left, free = still, [j for j in free if j not in used]
    return pairs, left, free


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run")
    ap.add_argument("set")
    ap.add_argument("--list", help="Selina's list (default: the *DNI*.xlsx in <run>/ref)")
    a = ap.parse_args()
    run, set_dir = Path(a.run), Path(a.set)
    lst = Path(a.list) if a.list else next(iter(sorted((run / "ref").glob("*DNI*.xlsx"))), None)
    if not lst:
        print("No despatched-not-invoiced list in ref/ (*DNI*.xlsx) - nothing to match.")
        return 0
    listed, access = read_list(lst), read_access(run)
    if access is None:
        print("This extract has no SODNI grid (added 10 Dec): Selina's list can't be matched to it. Nothing written - "
              "the next extract (current rebuild/sql/extract_transactions.sql) carries it. The load files are unaffected.")
        return 0
    pairs, unmatched, others = match(listed, access)
    as_at = next((r for r in (run / "extract" / "extract_transactions.txt").read_text(
        encoding="utf-8-sig", errors="replace").splitlines() if r.startswith("CHECK\tas at\t")), "")
    stamp = as_at.split("\t")[-1].strip()[:10] or "extract"

    wb = Workbook()
    rm = wb.active
    rm.title = "Read me"
    bold = Font(bold=True)

    def head(ws, cols):
        ws.append([c for c, _ in cols])
        for i, (_, w) in enumerate(cols, 1):
            c = ws.cell(row=ws.max_row, column=i)
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEAD, Alignment(wrap_text=True)
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = f"A{ws.max_row + 1}"      # a string: ws.cell() here would add an empty row

    for line in (
            ["Despatched, not invoiced: Selina's exceptions, matched to Access"],
            [f"Her list: {lst.name}. Access: the extract as at {as_at.split(chr(9))[-1] if as_at else '?'} "
             "(SODNI grid: every order line delivered more than invoiced)."],
            [],
            ["Why these lines aren't in Sage X3 as delivered: the sales order file carries what's left to deliver "
             "(ordered less delivered). A line that has gone out but isn't invoiced has nothing left to deliver, so "
             "Sage X3 gets no line and no delivery to invoice from. Its value sits in Finance's delivered-not-invoiced "
             "accrual (TB 143000) instead."],
            ["What happens to her lines: matched here to their Access line and Sage customer, at the quantity and "
             "value Access holds now. 'For the load' lists them in one plain layout, ready for the route Marc "
             "confirms: a Sage X3 delivery that moves no stock, or the order line at ordered less invoiced with the "
             "same quantity in stock to deliver from. Once loaded, Finance takes these lines out of the accrual, or "
             "they count twice."],
            ["Lines Access has as delivered-not-invoiced that aren't on her list stay with Finance's accrual, or are "
             "invoiced in Access before go-live (Not on the list)."],
            ["Codes only. Values are quantity not invoiced x the load's unit price, in the order's currency."]):
        rm.append(line)
        rm.cell(row=rm.max_row, column=1).alignment = Alignment(wrap_text=True, vertical="top")
    rm["A1"].font = Font(bold=True, size=14)
    rm.column_dimensions["A"].width = 120

    lv = Counter(level for _, level in pairs.values())
    by_ccy = defaultdict(float)
    for i, (j, _) in pairs.items():
        by_ccy[access[j]["ccy"]] += access[j]["value"]
    sm = wb.create_sheet("Summary")
    head(sm, [("", 70), ("Lines", 10), ("Value", 16)])
    rows = [("Listed lines", len(listed), round(sum(r["value"] for r in listed), 2)),
            ("  matched to Access, quantities the same", lv[0], None),
            ("  matched, same quantity not invoiced (ordered changed)", lv[1], None),
            ("  matched on order and part; quantities moved since her list", lv[2], None),
            ("  NOT delivered-not-invoiced in Access now (invoiced since, or no such line)", len(unmatched), None),
            ("Matched lines: value not invoiced, as Access holds it now", len(pairs), None)]
    rows += [(f"    {c}", "", round(v, 2)) for c, v in sorted(by_ccy.items())]
    rows += [("Access lines delivered-not-invoiced that aren't on her list (Finance's accrual)", len(others),
              round(sum(access[j]["value"] for j in others if access[j]["ccy"] == "GBP"), 2)),
             ("  of which in GBP (value shown) - other currencies on the sheet", "", None),
             ("Orders on her list", len({r["so"] for r in listed}), None),
             ("Customers on her list", len({r["account"] for r in listed}), None),
             ("Her matched lines that also have something left to deliver (already open in the order file)",
              sum(1 for j, _ in pairs.values() if access[j]["to_deliver"] > 0), None)]
    for label, n, v in rows:
        sm.append([label, n, v])
        if v is not None:
            sm.cell(row=sm.max_row, column=3).number_format = MONEY
    for r in (2, 8):
        for c in range(1, 4):
            sm.cell(row=r, column=c).fill, sm.cell(row=r, column=c).font = TOTAL, bold

    hl = wb.create_sheet("Listed lines")
    head(hl, [("Result", 34), ("Access SO", 14), ("Line", 7), ("Access customer", 11), ("Sage customer", 11),
              ("Product", 20), ("Her ordered", 10), ("Her delivered", 10), ("Her invoiced", 10), ("Her value", 12),
              ("Access ordered", 10), ("Access delivered", 10), ("Access invoiced", 10), ("Not invoiced now", 11),
              ("Unit price", 11), ("Currency", 8), ("Value now", 12), ("Still to deliver", 10), ("Customer PO", 14),
              ("Project", 10)])
    label = ("matched", "matched (ordered changed)", "matched, quantities moved since her list")
    for i, r in enumerate(listed):
        if i in pairs:
            j, level = pairs[i]
            x = access[j]
            hl.append([label[level], r["so_text"], x["line"], x["account"], x["sage"], r["part"], r["ordered"],
                       r["delivered"], r["invoiced"], r["value"], x["ordered"], x["delivered"], x["invoiced"], x["dni"],
                       x["price"], x["ccy"], x["value"], x["to_deliver"], r["po"], r["project"]])
        else:
            hl.append(["NOT delivered-not-invoiced in Access now", r["so_text"], "", r["account"], "", r["part"],
                       r["ordered"], r["delivered"], r["invoiced"], r["value"], "", "", "", "", "", "", "", "", r["po"],
                       r["project"]])
            hl.cell(row=hl.max_row, column=1).font = Font(bold=True, color="C00000")
        for c in (10, 15, 17):
            hl.cell(row=hl.max_row, column=c).number_format = MONEY

    no = wb.create_sheet("Not on the list")
    head(no, [("Access SO", 14), ("Line", 7), ("Access customer", 11), ("Sage customer", 11), ("Product", 20),
              ("Order date", 10), ("Status", 7), ("Ordered", 10), ("Delivered", 10), ("Invoiced", 10),
              ("Not invoiced", 10), ("Unit price", 11), ("Currency", 8), ("Value", 12)])
    for j in sorted(others, key=lambda k: (access[k]["so"], access[k]["line"])):
        x = access[j]
        no.append([x["so_text"], x["line"], x["account"], x["sage"], x["part"], x["order_date"], x["status"],
                   x["ordered"], x["delivered"], x["invoiced"], x["dni"], x["price"], x["ccy"], x["value"]])
        for c in (12, 14):
            no.cell(row=no.max_row, column=c).number_format = MONEY

    fl = wb.create_sheet("For the load")
    head(fl, [("Sage customer", 11), ("Access SO", 14), ("Access line", 8), ("Product", 20),
              ("Qty delivered, not invoiced", 12), ("Unit price", 11), ("Currency", 8), ("Value", 12),
              ("Order date", 10), ("Still to deliver (already in the order file)", 14)])
    for i in sorted(pairs, key=lambda k: (access[pairs[k][0]]["sage"], access[pairs[k][0]]["so"], access[pairs[k][0]]["line"])):
        x = access[pairs[i][0]]
        fl.append([x["sage"], x["so_text"], x["line"], x["part"], x["dni"], x["price"], x["ccy"], x["value"],
                   x["order_date"], x["to_deliver"]])
        for c in (6, 8):
            fl.cell(row=fl.max_row, column=c).number_format = MONEY
    no_sage = sum(1 for j, _ in pairs.values() if not access[j]["sage"])

    out = set_dir / "5_dni_exceptions"
    out.mkdir(parents=True, exist_ok=True)
    xout = out / f"DNI_exceptions_{stamp}.xlsx"
    wb._sheets = [wb[n] for n in ("Read me", "Summary", "Listed lines", "Not on the list", "For the load")]
    wb.save(xout)
    cout = write_screen_list(out, stamp, listed, access, pairs, others)
    print(f"Her list: {len(listed)} lines, {len({r['so'] for r in listed})} orders, "
          f"value {sum(r['value'] for r in listed):,.2f}")
    print(f"Matched to Access: {len(pairs)} ({lv[0]} same quantities, {lv[1]} ordered changed, {lv[2]} moved since); "
          f"not delivered-not-invoiced now: {len(unmatched)}; matched with no Sage customer: {no_sage}")
    print(f"Access delivered-not-invoiced lines not on her list: {len(others)}")
    print(xout)
    print(f"{cout}  <- for the Customer Services screen: copy to C:\\ProgramData\\SDI\\dni\\dni_lines_<env>.csv on the server")
    return 0


# 11 Dec (James: "yes, build the DNI list for Selina" - SCRUM-398, the fallback if Sage X3 can't take her lines as
# deliveries): her matched lines as a plain file for the Customer Services screen's "To invoice from Access" list
# (x3_search.py dni()), which ticks each one off as its Sage X3 invoice appears. Codes only - no names.
# 14 Dec (James: "Selina's DNI screen with all the various features she needs"): every Access line delivered and not
# invoiced goes in, not only those on her list - "On the list" says which (the 54 not on it, GBP 47,871.55 on 10 Dec,
# are in Finance's accrual too and still need invoicing, or a decision). Older files without the column: all on it.
SCREEN_COLS = ["As at", "Sage customer", "Access customer", "Access SO", "Access line", "Product", "Access part",
               "Order date", "Customer PO", "Project", "Delivered not invoiced", "Unit price", "Currency", "Value",
               "Still to deliver", "On the list"]


def iso(s):
    s = str(s or "").strip()
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 and s.isdigit() else s[:10]


def write_screen_list(out, stamp, listed, access, pairs, others=()):
    import csv
    path = out / "dni_lines.csv"
    rows = [(access[j], listed[i], "Yes") for i, (j, _) in pairs.items()] + [(access[j], {}, "No") for j in others]
    rows.sort(key=lambda t: (t[0]["so"], num(t[0]["line"])))
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(SCREEN_COLS)
        for x, r, on in rows:
            # Product: the Sage X3 code, by the build's own rule (runbook 4.1: "12436-00-GA1 OS" -> 12436-00-GA1OS)
            w.writerow([stamp, x["sage"], x["account"], x["so_text"], x["line"], product_code(x["part"]), x["part"],
                        iso(x["order_date"]), r.get("po", ""), r.get("project", ""), x["dni"], x["price"], x["ccy"],
                        x["value"], x["to_deliver"], on])
    return path


if __name__ == "__main__":
    sys.exit(main())
