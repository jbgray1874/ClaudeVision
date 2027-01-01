#!/usr/bin/env python3
"""
order_layout.py - the Access order number on every migrated sales order and purchase order (SCRUM-392, SCRUM-384).
24 Dec 2026: Acuity's new templates (Ethan, 'guide_V2') have one more column, YA031MIGREF, after the Sage X3 order number.

Inside the build an order line keeps the old columns, with the Access number carried in 'Order no' (which Acuity want
blank), so every check still reads the columns it always did. The files for Acuity get Acuity's columns here and nowhere
else: Order no blank, the Access number in YA031MIGREF. rules_gate.py does it as it writes the zip; the command below
does it for the two order files on their own and fills in Ethan's workbooks:

    python order_layout.py <folder with the two built load files> --extract extract_transactions.txt --templates <folder
           with Ethan's two guide_V2 workbooks> --out <folder> [--only YA004SOHPJ]

--only: one of the two. James, 24 Dec: sales orders (and works orders) are taken on 24 December, purchase orders on
1 January with the finance data.

It stops, and writes nothing, unless every line has an Access number, an order's lines share one number and stay together,
and each number has the lines and the quantity Access has for it.
"""
import argparse
import io
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ENC, FIELD, MAX = "cp850", "YA031MIGREF", 16
# file: columns in the build, 'Order no', and in the build's columns: account, line, quantity; the extract's grid with its
# line, quantity and Access number columns
FILES = {"YA004SOHPJ": dict(n=22, no=2, acc=3, line=15, qty=19, grid="SOH", g=(13, 17, 20)),
         "YA004POH": dict(n=15, no=1, acc=3, line=6, qty=11, grid="POH", g=(6, 11, 15))}


def kind_of(name):
    return next((k for k in FILES if k in Path(name).name.upper()), None)


def to_acuity(kind, row):
    """A built row in Acuity's columns: Order no blank, the Access number beside it."""
    c = FILES[kind]["no"]
    return [*row[:c], "", row[c], *row[c + 1:]]


def to_build(kind, row):
    """A row in Acuity's columns back in the build's; a row already in the build's is left as it is."""
    if kind not in FILES or len(row) != FILES[kind]["n"] + 1:
        return row
    c = FILES[kind]["no"]
    return [*row[:c], row[c + 1], *row[c + 2:]]


def problems(kind, rows):
    """What is wrong with the Access numbers on these built rows ([] if nothing)."""
    f, out, seen, last = FILES[kind], [], {}, None
    for i, r in enumerate(rows, 1):
        no = r[f["no"]].strip()
        if not no:
            out.append(f"line {i}: no Access order number")
        elif len(no) > MAX:
            out.append(f"line {i}: {no} is longer than {MAX}")
        elif no != last and no in seen:
            out.append(f"line {i}: order {no}'s lines aren't together")
        elif no == last and r[f["line"]] == "1000":
            out.append(f"line {i}: two orders have the number {no}")
        elif no in seen and seen[no] != r[f["acc"]]:
            out.append(f"line {i}: order {no} has two accounts")
        seen.setdefault(no, r[f["acc"]])
        last = no
    return out


def text_for_acuity(kind, data):
    """The bytes of a built load file -> the bytes of the file for Acuity (one already in their columns is unchanged)."""
    rows = [ln.split(";") for ln in data.decode(ENC).split("\r\n") if ln]
    if rows and len(rows[0]) == FILES[kind]["n"] + 1:
        return data
    return "".join(";".join(to_acuity(kind, r)) + "\r\n" for r in rows).encode(ENC)


def workbook_for_acuity(kind, data, sheet="Data with Headings"):
    """The same for a built workbook: the new column in its data sheet."""
    from copy import copy
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data))
    ws = wb[sheet]
    if any(c.value == FIELD for c in ws[1]):
        return data
    c = FILES[kind]["no"] + 1                                # 'Order no', 1-based
    widths = {i: ws.column_dimensions[ws.cell(1, i).column_letter].width for i in range(1, ws.max_column + 1)}
    ws.insert_cols(c + 1)
    for r in range(1, ws.max_row + 1):
        a, b = ws.cell(r, c), ws.cell(r, c + 1)
        if a.has_style:
            b._style = copy(a._style)
        if r == 1:
            b.value = FIELD
        elif r == 2:
            b.value = "Access Order No"
        else:
            b.value, a.value = a.value, None
    for i, w in widths.items():
        ws.column_dimensions[ws.cell(1, i + (i > c)).column_letter].width = w
    ws.column_dimensions[ws.cell(1, c + 1).column_letter].width = 16
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def against_access(kind, rows, grid):
    """[differences]: each Access number's lines and quantity in the file and in the extract. Lines Access holds as open for
    under 0.001 aren't in the file (9 Dec)."""
    f = FILES[kind]
    ln, qty, no = f["g"]
    have, want = defaultdict(list), defaultdict(list)
    for r in rows:
        have[r[f["no"]]].append(float(r[f["qty"]] or 0))
    for r in grid:
        q = float(r[qty] or 0)
        if abs(q) >= 0.001 or q == 0:
            want[r[no].strip()].append(max(q, 0.0))              # a credit on an order loads at 0
    out = [f"{k}: in the file, not in Access" for k in have.keys() - want.keys()]
    out += [f"{k}: in Access, not in the file" for k in want.keys() - have.keys()]
    for k in have.keys() & want.keys():
        if len(have[k]) != len(want[k]) or abs(sum(have[k]) - sum(want[k])) > 0.01:
            out.append(f"{k}: {len(have[k])} lines, {sum(have[k]):g} in the file; {len(want[k])} lines, {sum(want[k]):g} in Access")
    return sorted(out)


def left_out(built):
    """The Access sales orders, and single lines as order/line, SDI decided not to load (run_transactions.py
    --leave-out-order and --leave-out-line), from the build's summary."""
    p = Path(built) / "RUN_SUMMARY.md"
    return set(re.findall(r"^Sales order (?:line )?left out by decision, (\S+): \d+$", p.read_text(encoding="utf-8") if p.exists() else "",
                          flags=re.M))


def fill(template, kind, rows, path):
    """Ethan's own workbook with our lines in it. The columns are checked against his headings first."""
    from openpyxl import load_workbook
    wb = load_workbook(template)
    ws = wb["Data with Headings"]
    head = [str(c.value).strip() for c in ws[1] if c.value not in (None, "")]
    at = FILES[kind]["no"] + 1
    if len(head) != FILES[kind]["n"] + 1 or head[at] != FIELD:
        raise SystemExit(f"STOP - {Path(template).name}'s columns aren't the ones we fill: {head}")
    if ws.max_row > 2:
        ws.delete_rows(3, ws.max_row - 2)                    # his examples
    numbers = {i for i, h in enumerate(head) if h in ("ORDDAT", "DEMDLVDAT", "SHIDAT", "EXTRCPDAT", "SOPLIN", "POPLIN", "QTY",
                                                     "QTYUOM", "GROPRI")}
    for r in rows:
        ws.append([(float(v) if "." in v else int(v)) if i in numbers and v else (v or None) for i, v in enumerate(r)])
    wb.save(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("built")
    for k in ("extract", "templates", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--only", choices=list(FILES), help="just this file")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rebuild"))
    from common import read_grids
    (grids, _), ready, wrong = read_grids(a.extract), {}, []
    if not {f["grid"] for f in FILES.values()} <= set(grids):
        raise SystemExit(f"STOP - {a.extract}: no SOH or POH grid - was the whole of extract_transactions.sql saved?")
    for kind in [a.only] if a.only else FILES:
        src = [p for p in sorted(Path(a.built).rglob("*.txt")) if kind_of(p.name) == kind and "fix_first" not in str(p)]
        guide = [p for p in sorted(Path(a.templates).glob("*.xlsx")) if kind_of(p.name) == kind]
        if len(src) != 1 or len(guide) != 1:
            raise SystemExit(f"STOP - {kind}: need one built file and one template, found {len(src)} and {len(guide)}")
        rows = [to_build(kind, ln.split(";")) for ln in src[0].read_bytes().decode(ENC).split("\r\n") if ln]
        bad = [f"field count: line {i}" for i, r in enumerate(rows, 1) if len(r) != FILES[kind]["n"]]
        grid = grids[FILES[kind]["grid"]]
        gone = left_out(a.built) if kind == "YA004SOHPJ" else set()
        if gone:                                             # so one still in the file is reported as not in Access
            ln, _, no = FILES[kind]["g"]
            grid = [r for r in grid if not {r[no].strip(), f"{r[no].strip()}/{r[ln].strip()}"} & gone]
            print(f"{kind}: left out by SDI's decision: {', '.join(sorted(gone))}")
        bad = bad or problems(kind, rows) + against_access(kind, rows, grid)
        wrong += [f"{kind} {b}" for b in bad]
        ready[kind] = (rows, guide[0])
    if wrong:
        raise SystemExit(f"STOP - nothing written, {len(wrong)} to look at:\n  " + "\n  ".join(wrong[:40]))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for kind, (rows, guide) in ready.items():
        done = [to_acuity(kind, r) for r in rows]
        (out / f"{kind}_SDI.txt").write_bytes("".join(";".join(r) + "\r\n" for r in done).encode(ENC))
        fill(guide, kind, done, out / f"{kind}_V2_SDI.xlsx")
        n = Counter(r[FILES[kind]["no"]] for r in rows)
        print(f"{kind}: {len(n):,} orders, {len(rows):,} lines, every one with its Access order number; agrees with Access")
    return 0


if __name__ == "__main__":
    sys.exit(main())
