"""YITC (ITMCOST) update for the stock take-on: every made (FGML) product in stock gets its Access full lot cost.

14 Dec (Marc: "the only thing left is the stock figures ... likely to involve a ITMCOST update as a minimum";
James: "let's do this now with all the update we have"; SCRUM-414).

Why: Sage X3 values FGML stock at standard (VLTCOD STD), so the take-on price in the stock file is ignored and the stock
posts at whatever standard Sage X3 holds. In SDI Mig that standard is Sage X3's own roll-up (our material cost + labour
and machine from its routes - a standard cost calculation run after our YITC loaded), so made stock posted at
£1,403,374 against £578,403 at Access's lot cost (Jim's reconciliation, 11 Dec: £827,947.51 in all). Finance's option
(a), recommended: take made stock on at Access's full lot cost (material + labour + overhead + other, as Access booked it
and as the trial balance holds it). So each FGML product in stock gets standard = its stock value / its quantity in the
take-on file, and Sage X3 then posts exactly the file's value.

Bought-in stock (FIF) already posts at the file's cost and isn't touched. Products at £0 in the file, and products in
the file Sage X3 didn't post, are listed, not changed (a decision each - see the workbook).

    python yitc_takeon_update.py <Jim's reconciliation .xlsx> <products.json from a Sage X3 pull> <out folder>
                                 [--year 2026]

Reads the sheet "X3 versus SDI Data v2": Sage X3's posting (product, CSTTOT unit cost, VLTCOD valuation, ledger amount)
beside our take-on file (product, unit cost, quantity, total). Writes YITC_takeon_update_<date>.xlsx (YITC tab in the
template's layout, Guide, What changes, Not changed, Notes) and the load file .txt (cp850, ;, CRLF, as every load file).
"""
import argparse
import datetime as dt
import json
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "rebuild"))
from common import add_sheet, write_load                                     # noqa: E402
from build_yitc import GUIDE, YITC                                            # noqa: E402

SHEET = "X3 versus SDI Data v2"


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def read_recon(path):
    """{product: dict(x3_unit, valuation, x3_value, qty, value)} - one line per product, either side."""
    ws = load_workbook(path, read_only=True, data_only=True)[SHEET]
    out = {}
    for r in list(ws.iter_rows(values_only=True))[2:]:
        if not r or not (r[0] or r[6]):
            continue
        p = str(r[1] or r[6] or "").strip()
        if not p:
            continue
        out[p] = dict(posted=bool(r[0]), x3_unit=f(r[2]), valuation=(r[3] or ""), x3_value=f(r[4]),
                      in_file=bool(r[6]), qty=f(r[8]), value=f(r[9]))
    return out


def categories(products_json):
    out = {}
    for p in json.load(open(products_json, encoding="utf-8")):
        c = p.get("productCategory.code")
        if c is None and isinstance(p.get("productCategory"), dict):
            c = p["productCategory"].get("code")
        out[p["code"]] = (c or "", p.get("localizedDescription1") or "")
    return out


def build(recon, cats, year):
    change, keep, totals = [], [], defaultdict(float)
    for p in sorted(recon):
        r = recon[p]
        cat, desc = cats.get(p, ("", ""))
        totals["x3_before"] += r["x3_value"]
        totals["file"] += r["value"]
        std = r["valuation"] == "STD" or (not r["valuation"] and cat == "FGML")
        if not std:
            totals["x3_after"] += r["x3_value"]
            continue
        if not r["posted"]:
            keep.append([p, desc, cat, r["qty"], r["value"], 0.0, "In our file, not posted by Sage X3 - Ethan's import "
                         "log to say why; not changed here"])
            continue
        if r["qty"] <= 0 or r["value"] <= 0:
            totals["x3_after"] += r["x3_value"]
            keep.append([p, desc, cat, r["qty"], r["value"], r["x3_value"], "At £0 in our file (Access holds no cost for "
                         "its lots): left at Sage X3's standard until Finance decides - zero, to match Access, or a "
                         "standard"])
            continue
        new = round(r["value"] / r["qty"], 5)
        after = round(new * r["qty"], 2)
        totals["x3_after"] += after
        if abs(new - r["x3_unit"]) < 0.000005:
            continue
        change.append([p, desc, cat, r["qty"], r["x3_unit"], new, r["x3_value"], after, round(after - r["x3_value"], 2),
                       r["value"]])
    rows = [["I", "S01A", c[0], 1, 1, int(f"{year}0101"), int(f"{year}0101"), int(f"{year}1231"), 3 + (year - 2026),
             c[5], 100, c[5]] for c in change]
    return rows, change, keep, totals


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("recon")
    ap.add_argument("products")
    ap.add_argument("out")
    ap.add_argument("--year", type=int, default=2026, help="the cost year (SDI Mig holds 2026, fiscal year 3)")
    a = ap.parse_args(argv)
    recon, cats = read_recon(a.recon), categories(a.products)
    rows, change, keep, t = build(recon, cats, a.year)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"YITC_takeon_update_{dt.date.today():%d%b}.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "YITC"
    ws.append([c for c, _ in YITC])
    ws.append([h for _, h in YITC])
    for r in rows:
        ws.append(r)
    ws.freeze_panes = "A3"
    g = wb.create_sheet("Guide")
    for row in GUIDE:
        g.append(list(row))
    add_sheet(wb, "What changes", ["Product", "Description", "Category", "Quantity in stock", "Sage X3 standard now",
                                   "New standard (Access full lot cost)", "Sage X3 posted", "Will post",
                                   "Difference", "Our file's value"],
              change, [20, 32, 9, 12, 14, 16, 14, 14, 14, 14])
    add_sheet(wb, "Not changed", ["Product", "Description", "Category", "Quantity", "Our file's value",
                                  "Sage X3 posted", "Why"], keep, [20, 32, 9, 12, 14, 14, 90])
    moved = sum(c[8] for c in change)
    ws_n = wb.create_sheet("Notes", 0)
    for line in [
        ["YITC update for the stock take-on - made (FGML) products at Access's full lot cost"],
        [],
        ["What", f"{len(rows):,} cost lines, cost type 1, site S01A, {a.year} (fiscal year {3 + (a.year - 2026)}), "
                 "the whole cost as Material Cost per unit, calculation quantity 100 - the YITC template's layout."],
        ["Why", "Sage X3 values FGML stock at standard, so it posts at the standard it holds, not the take-on price. "
                "The standards in SDI Mig were recalculated from routes after our YITC loaded. Setting each FGML "
                "product's standard to its Access full lot cost (stock value / quantity in the take-on file) makes "
                "Sage X3 post the same value as Access and the trial balance."],
        ["Stock value", f"Sage X3 posted £{t['x3_before']:,.2f}; our file £{t['file']:,.2f}; after this update "
                        f"£{t['x3_after']:,.2f} (FGML moves by £{moved:,.2f})."],
        ["Left as they are", f"{len(keep):,} products - see Not changed: at £0 in our file (Finance to decide), or "
                             "not posted by Sage X3."],
        ["To load", "1. Load as an update of these products' cost records. The labour, machine and overhead costs "
                    "Sage X3's cost calculation put on them must go (clear them, or replace the records), or Sage X3 "
                    "adds them on top. 2. Don't run a standard cost calculation before the stock is taken on. "
                    "3. Revalue or reload the FGML stock so it takes the new standards."],
        ["Bought-in stock", "Valued FIFO at the take-on price, which already matches Access - not touched."],
        ["Source", "Jim's reconciliation (sheet 'X3 versus SDI Data v2'): Sage X3's posting beside our take-on file."],
    ]:
        ws_n.append(line)
    wb.save(path)
    txt, n, _ = write_load(path, "YITC", 3)
    assert n == len(rows)
    print(f"{len(rows):,} cost lines -> {path.name} / {txt.name}")
    print(f"Sage X3 posted £{t['x3_before']:,.2f}; our file £{t['file']:,.2f}; after the update £{t['x3_after']:,.2f}")
    print(f"Not changed: {len(keep)} (at £0 in our file: {sum(1 for k in keep if k[6].startswith('At'))}, "
          f"not posted: {sum(1 for k in keep if k[6].startswith('In our'))})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
