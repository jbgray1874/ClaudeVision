"""Stock lots with no value in Access: the values decided for them, as a file every build applies (15 Dec).

James (15 Dec): "for Sue's and all these changes, can we include these in any future builds ... so that we don't miss".
Simon Foister (Head of Manufacturing) decides the value of each stock lot Access holds at £0 (James, 15 Dec: "we add a
value for Simon ... and he decides"). His answers come back on the zero-value workbook (zero_value_stock.py, or the
fuller "every price source" sheet): a price each, or a note such as "Customer Owned - Should be 0 value". This turns
that workbook into <run>/ref/stock_values.csv; run_transactions.py then sets each matching lot's unit price in the
stock file (YA004SMR), every build, until Access itself holds a cost.

    python stock_values.py <the returned workbook .xlsx> <run>/ref/stock_values.csv [--by "Simon Foister"] [--on 2026-12-15]
                           [--suggested none|not-co|all]

What goes in, lot by lot (sheet "Lots"):
  * Simon's own price ("Simon: £ each"), whatever he typed, 0 included - always;
  * a lot with a note and no price: £0 (his notes say why: customer owned, transfer at 0, value in the assembly ...);
  * a lot Simon left alone, at its suggested value, only as --suggested says: "not-co" (the default) takes the suggestion
    for lots that aren't customer owned (Type CO); "all" takes every suggestion; "none" takes none. A lot not in the file
    stays as Access has it (£0).
Each row: Part (Access's code), Bin, Quantity, Price, Decision, Note, By, On. The stock file carries no Access lot
number, so a lot is found by part, bin and quantity (run_transactions.apply_stock_values). Stays out of git (part codes
can carry customers' names). Read-only on Access and Sage X3.
"""
import argparse
import csv
import datetime as dt
import sys
from pathlib import Path

from openpyxl import load_workbook

COLS = ["Part", "Bin", "Quantity", "Price", "Decision", "Note", "By", "On"]


def num(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def build(xlsx, suggested="not-co", by="", on=""):
    ws = load_workbook(xlsx, read_only=True, data_only=True)["Lots"]
    rows = list(ws.iter_rows(values_only=True))
    ix = {str(h).strip(): i for i, h in enumerate(rows[0]) if h}
    need = ("Part", "Bin", "Quantity", "Suggested £ each", "Simon: £ each", "Simon: note")
    miss = [c for c in need if c not in ix]
    if miss:
        raise SystemExit(f"{xlsx}: no column {', '.join(miss)} on the Lots sheet - is it the zero-value workbook?")
    out, skipped = [], 0
    for r in rows[1:]:
        if not r or r[ix["Part"]] in (None, ""):
            continue
        part, bin_, qty = str(r[ix["Part"]]).strip(), str(r[ix["Bin"]] or "").strip(), num(r[ix["Quantity"]])
        mine, note, sug = num(r[ix["Simon: £ each"]]), str(r[ix["Simon: note"]] or "").strip(), num(r[ix["Suggested £ each"]])
        co = str(r[ix["Type"]] or "").strip().upper() == "CO" if "Type" in ix else part.upper().endswith(" CO")
        src = str(r[ix["Suggested from"]] or "").strip() if "Suggested from" in ix else ""
        if mine is not None:
            price, why = mine, "Simon's price"
        elif note:
            price, why = 0.0, "Simon: no value"
        elif sug and (suggested == "all" or (suggested == "not-co" and not co)):
            price, why = sug, f"suggested ({src or 'from Access'}), not changed by Simon"
        else:
            skipped += 1
            continue
        out.append([part, bin_, "" if qty is None else f"{qty:g}", f"{price:.5f}".rstrip("0").rstrip("."), why, note, by, on])
    return out, skipped


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("xlsx")
    ap.add_argument("out")
    ap.add_argument("--by", default="")
    ap.add_argument("--on", default=str(dt.date.today()))
    ap.add_argument("--suggested", choices=("none", "not-co", "all"), default="not-co")
    a = ap.parse_args(argv)
    out, skipped = build(a.xlsx, a.suggested, a.by, a.on)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        w.writerows(out)
    priced = [r for r in out if float(r[3]) > 0]
    print(f"{a.out}: {len(out)} lots decided - {len(priced)} with a price, {len(out) - len(priced)} at 0; "
          f"{skipped} left as Access has them (no decision yet)")


if __name__ == "__main__":
    sys.exit(main())
