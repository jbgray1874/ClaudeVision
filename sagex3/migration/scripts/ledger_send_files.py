"""The sales and purchase ledger files as they go to Acuity: the load file as built, and a short workbook to check it against.

    python ledger_send_files.py <run>/out --out <folder>

  YA004BICY_SDI.txt / YA004BISY_SDI.txt ... byte for byte the built load files
  YA004BICY_SDI.xlsx / YA004BISY_SDI.xlsx . "Read me" (totals by type and currency), "Data with Headings" (the same lines),
                                            "Accounts to load first" (lines whose account is in the new accounts file)
The built workbooks' own Notes, Mapping and Guide tabs are SDI's working notes, with figures from October, so they stay out.
STOPs if a workbook's lines and its load file differ. Both hold customer and supplier balances: private folder, never in git.
"""
import argparse
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

LEDGERS = {"YA004BICY": ("Sales ledger", "customer", {"MINV": 1, "MJDT": 1, "MCRN": -1, "MREC": -1, "MJCT": -1}),
           "YA004BISY": ("Purchase ledger", "supplier", {"MINV": 1, "MJCT": 1, "MCRN": -1, "MPAY": -1, "MJDT": -1})}
WORDS = {"MINV": "Invoices", "MCRN": "Credit notes", "MREC": "Receipts not allocated", "MPAY": "Payments not allocated",
         "MJDT": "Debit adjustments", "MJCT": "Credit adjustments"}
GREY = PatternFill("solid", fgColor="D9D9D9")


def same(cell, text):
    a = "" if cell is None else str(cell).strip()
    if a == text.strip():
        return True
    try:
        return float(a) == float(text)
    except ValueError:
        return False


def build(stem, folder, out):
    name, who, sign = LEDGERS[stem]
    raw = (folder / f"{stem}_guide_MAPPED.txt").read_bytes()
    lines = [x.split(";") for x in raw.decode("cp850").split("\r\n") if x]
    wb = load_workbook(folder / f"{stem}_guide_MAPPED.xlsx", data_only=True)
    data = [r[:len(lines[0])] for r in wb["Data with Headings"].iter_rows(values_only=True)]
    data = [r for r in data if any(v not in (None, "") for v in r)]
    bad = [i for i, (a, b) in enumerate(zip(data[1:], lines), 2) if not all(same(x, y) for x, y in zip(a, b))]
    if len(data) - 1 != len(lines) or bad:
        raise SystemExit(f"STOP: {stem}'s workbook and load file differ ({len(data) - 1} and {len(lines)} lines; first different row {bad[:3]})")
    first = {str(r[2]).strip() for r in wb["Load first"].iter_rows(min_row=2, values_only=True) if len(r) > 2 and r[2]} if "Load first" in wb.sheetnames else set()
    tot = defaultdict(lambda: [0, 0.0, 0.0])
    for r in lines:
        for key in ((r[6], r[0]), ("all", "")):
            tot[key][0] += 1
            tot[key][1] += sign[r[0]] * float(r[7])
            tot[key][2] += sign[r[0]] * float(r[8])
    new = Workbook()
    ws = new.active
    ws.title = "Read me"
    ws.append([f"SDI {name.lower()}: open items for Sage X3 ({stem})"])
    for text in (f"{stem}_SDI.txt is the file to import. This workbook has the same {len(lines):,} lines, with headings, for checking.",
                 f"Accounting date: {lines[0][5][6:]}/{lines[0][5][4:6]}/{lines[0][5][:4]} on every line.",
                 f"Load the new accounts first: {len(first)} {who}{'s' if len(first) != 1 else ''} on the 'Accounts to load first' tab." if first else ""):
        if text:
            ws.append([text])
    ws.append([])
    ws.append(["Currency", "What", "Lines", "Value in pounds", "Value in the currency"])
    h = ws.max_row
    for (ccy, typ), (n, gbp, cur) in sorted((k, v) for k, v in tot.items() if k[0] != "all"):
        ws.append([ccy, WORDS.get(typ, typ), n, round(gbp, 2), round(cur, 2)])
    ws.append(["Total", "Net of credits and payments", tot["all", ""][0], round(tot["all", ""][1], 2), None])
    for r in ws.iter_rows(min_row=h + 1, min_col=4, max_col=5):
        for c in r:
            c.number_format = "#,##0.00"
    for r in (1, h, ws.max_row):
        for c in ws[r]:
            c.font = Font(bold=True, size=13 if r == 1 else 11)
    for c in ws[h]:
        c.fill = GREY
    for L, w in zip("ABCDE", (14, 32, 10, 20, 24)):
        ws.column_dimensions[L].width = w

    def sheet(title, rows):
        s = new.create_sheet(title)
        for r in rows:
            s.append(list(r))
        for c in s[1]:
            c.font, c.fill, c.alignment = Font(bold=True), GREY, Alignment(wrap_text=True, vertical="top")
        for i, c in enumerate(s[1]):
            s.column_dimensions[c.column_letter].width = min(32, max(12, max(len(str(r[i] or "")) for r in rows[:300]) + 2))
        s.freeze_panes, s.auto_filter.ref = "D2", s.dimensions
    head = [str(v or "") for v in data[0]]
    sheet("Data with Headings", [head] + lines)
    if first:
        sheet("Accounts to load first", [head] + [r for r in lines if r[2].strip() in first])
    (out / f"{stem}_SDI.txt").write_bytes(raw)
    new.save(out / f"{stem}_SDI.xlsx")
    return name, len(lines), round(tot["all", ""][1], 2), len(first)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run_out")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for stem in LEDGERS:
        name, n, total, first = build(stem, Path(a.run_out), out)
        print(f"{name}: {n:,} lines, {total:,.2f} in pounds, {first} accounts to load first")


if __name__ == "__main__":
    sys.exit(main())
