"""Fix first: rows Sage X3 will refuse leave the main load files for their own files, with the reason and owner.

James, 10 Dec 2026 (Ethan's Run 7 - the same refusals again): "the feeds all have to be perfect". He chose a separate
fix-first file over rule 1f's "load it and highlight it" for rows X3 refuses. Nothing is dropped: each moved row is in
<set>/4_fix_first_load_after_the_fix/ in the same template, listed on its source workbook's 'Moved to fix-first' sheet
and on the set workbook's 'Fix first' sheet, and loads as it is once the fix is made (in Access, then the next
extract makes it disappear from this folder; or in Sage X3, then Ethan loads the file).
What X3 refuses is in x3_refusals.py (accounts' mandatory VAT / company numbers, works orders with no BOM or route or
on raw material). A row that depends on a refused account (its delivery addresses, orders, open items, product-
suppliers) moves with it - it would fail for want of the account.
Open quantities under 0.001 (a rounding remainder Access leaves on a line received or used in full, Run 7) are not
open at all: those rows are taken out of the load and listed on the set workbook's 'Not open (under 0.001)' sheet -
the SQL leaves them out of the extract from 9 / 10 Dec, so this only acts on an older extract.

    python fix_first.py <set folder>

Runs after top_up.py --consolidated and before rules_gate.py (regenerate.py step 3b). Re-running is safe: a set
already split has nothing left to move.
"""
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from openpyxl import Workbook, load_workbook                         # noqa: E402
from openpyxl.styles import Font, PatternFill                        # noqa: E402

import x3_refusals as R                                              # noqa: E402

ENC = "cp850"
FOLDER = "4_fix_first_load_after_the_fix"
KINDS = ["YA004BPCDL", "YA004BPC", "YA004BPS", "ZSDIITMSUP", "YA004SOHPJ", "YA004POH", "YA004MFG", "YA004SMR",
         "YA004BICY", "YA004BISY", "ZSDIROU2", "YA00408BOM", "ZSDIITM", "YITC"]
# where each kind names its account: (column, customers / suppliers)
ACCOUNT_OF = {"YA004BPC": (1, "c"), "YA004BPCDL": (0, "c"), "YA004SOHPJ": (3, "c"), "YA004BICY": (2, "c"),
              "YA004BPS": (1, "s"), "YA004POH": (3, "s"), "YA004BISY": (2, "s"), "ZSDIITMSUP": (1, "s")}
GREY = PatternFill("solid", fgColor="D9D9D9")
HEAD = Font(bold=True)


def kind_of(name):
    u = Path(name).name.upper()
    return next((k for k in KINDS if k in u), None)


def read_txt(p):
    t = p.read_bytes().decode(ENC)
    return [ln.split(";") for ln in t.split("\r\n") if ln != ""]


def write_txt(p, rows):
    p.write_bytes("".join(";".join(r) + "\r\n" for r in rows).encode(ENC))


def norm(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def data_sheet(wb):
    return next((wb[s] for s in wb.sheetnames if s.lower().startswith("data with heading")), None)


def first_data_row(ws, rows):
    """The sheet row holding the load file's first line (headings above it), or None."""
    if not rows:
        return None
    want = [norm(v) for v in rows[0][:6]]
    for i, r in enumerate(ws.iter_rows(min_row=1, max_row=12, values_only=True), start=1):
        if [norm(v) for v in list(r)[:6]] == want:
            return i
    return None


def works_order_gaps(set_dir):
    """{product: reason} from the set's 'Check before loading' sheet: products whose works order will fail."""
    wbp = next(iter(sorted(Path(set_dir).glob("0_Everything_accounted_for_*.xlsx"))), None)
    if not wbp:
        return {}
    wb = load_workbook(wbp, read_only=True)
    if "Check before loading" not in wb.sheetnames:
        return {}
    out = {}
    for r in wb["Check before loading"].iter_rows(min_row=2, values_only=True):
        if r and r[0] and r[1] and "works order will fail" in str(r[1]):
            out.setdefault(str(r[0]).strip(), str(r[1]).split(" - ")[0])
    return out


def mfg_refused(xlsx, rows):
    """{txt index: reason} for works orders X3 refuses - from the build's own 'Issues to fix' sheet."""
    out = {}
    if not xlsx.exists():
        return out
    wb = load_workbook(xlsx, read_only=True)
    if "Issues to fix" not in wb.sheetnames:
        return out
    ws = data_sheet(wb)
    start = first_data_row(ws, rows) if ws is not None else None
    if start is None:
        raise SystemExit(f"STOP: can't line {xlsx.name}'s data sheet up with its load file - fix the build")
    # the Access works order of each load line: the workbook's 'Access reference' sheet, in the load file's order
    ref = []
    if "Access reference" in wb.sheetnames:
        ref = [norm(r[1]) for r in list(wb["Access reference"].iter_rows(values_only=True))[1:]]
        if len(ref) != len(rows):
            ref = []
    for r in wb["Issues to fix"].iter_rows(min_row=2, values_only=True):
        if not r or not r[0]:
            continue
        why = R.mfg_reason(r[1])
        if not why:
            continue
        i = int(r[0]) - start
        # two layouts on the sheet: [row, issue, product, works order, ...] and the bought-in flag's [row, issue,
        # <the load line's own fields>] - the line's product (column 3) must be among the issue row's values
        vals = [norm(v) for v in r[2:] if v not in (None, "")]
        if not (0 <= i < len(rows)) or not any(rows[i][2] == v or (len(v) > 3 and rows[i][2].startswith(v)) for v in vals):
            raise SystemExit(f"STOP: {xlsx.name} 'Issues to fix' row {r[0]} doesn't match load line {i + 1} - fix the build")
        wo = ref[i] if ref else ""
        out[i] = why + (f" (Access works order {wo})" if wo else "")
    return out


def split(set_dir):
    set_dir = Path(set_dir)
    files = sorted(p for p in set_dir.rglob("*.txt") if kind_of(p.name) and FOLDER not in str(p))
    rows = {p: read_txt(p) for p in files}
    moved = defaultdict(dict)            # path -> {index: (reason, owner)}
    not_open = defaultdict(list)         # path -> [index]
    bad_acc = {"c": {}, "s": {}}         # code -> reason
    for p, rr in rows.items():
        k = kind_of(p.name)
        if k in R.ACCOUNT_COLS:
            c = R.ACCOUNT_COLS[k]
            side = "c" if k == "YA004BPC" else "s"
            for r in rr:
                why = R.account_reasons(r[c["cry"]], r[c["eec"]], r[c["crn"]])
                if why:
                    bad_acc[side].setdefault(r[c["code"]], "; ".join(why))
        if k == "YA004MFG":
            for i, why in mfg_refused(p.with_suffix(".xlsx"), rr).items():
                moved[p][i] = (why, R.OWNER["mfg"])
            # 10 Dec: a works order on a product with no BOM / route in SDI Mig, the build or the load-first files -
            # the set's own 'Check before loading' list (top_up.py, from ref/x3/boms.csv and routes.csv)
            fail = works_order_gaps(set_dir)
            for i, r in enumerate(rr):
                if i not in moved[p] and len(r) > 2 and r[2] in fail:
                    moved[p][i] = (fail[r[2]], R.OWNER["mfg"])
        for i, r in enumerate(rr):
            if R.under_open_min(k, r):
                not_open[p].append(i)
    for p, rr in rows.items():
        k = kind_of(p.name)
        if k not in ACCOUNT_OF:
            continue
        col, side = ACCOUNT_OF[k]
        for i, r in enumerate(rr):
            code = r[col] if len(r) > col else ""
            if code in bad_acc[side] and i not in moved[p]:
                own = k in ("YA004BPC", "YA004BPS")
                moved[p][i] = ((bad_acc[side][code] if own else f"account {code} is fix-first: {bad_acc[side][code]}"),
                               R.OWNER["account" if own else "dependent"])
    for p in list(not_open):
        not_open[p] = [i for i in not_open[p] if i not in moved[p]]
    return rows, moved, not_open, bad_acc


def copy_notes(src_wb, dst_wb, extra):
    ws = dst_wb.create_sheet("Notes", 0)
    if src_wb is not None and "Notes" in src_wb.sheetnames:
        for r in src_wb["Notes"].iter_rows(values_only=True):
            ws.append(list(r))
    ws.append([])
    for ln in extra:
        ws.append(ln)


def write_fix_first(set_dir, p, rr, idx, src_xlsx):
    out = set_dir / FOLDER
    out.mkdir(exist_ok=True)
    stem = p.stem + "_FIX_FIRST"
    write_txt(out / f"{stem}.txt", [rr[i] for i in sorted(idx)])
    src = load_workbook(src_xlsx, read_only=True) if src_xlsx.exists() else None
    wb = Workbook()
    wb.remove(wb.active)
    copy_notes(src, wb, [["Fix first", f"{len(idx)} rows Sage X3 will refuse until fixed - moved here from {p.name} "
                                        f"(James, 10 Dec). Load this file after the fix; the 'Why' sheet says what "
                                        "and who."]])
    d = wb.create_sheet("Data with Headings")
    ws = data_sheet(src) if src is not None else None
    start = first_data_row(ws, rr) if ws is not None else None
    if ws is not None and start:
        for r in ws.iter_rows(min_row=1, max_row=start - 1, values_only=True):
            d.append(list(r))
    for i in sorted(idx):
        d.append(rr[i])
    w = wb.create_sheet("Why")
    w.append(["Line in " + p.name, "Key", "Why Sage X3 refuses it", "Who fixes it"])
    for c in w[1]:
        c.font = HEAD
    for i in sorted(idx):
        w.append([i + 1, " / ".join(v for v in rr[i][:4] if v), *idx[i]])
    wb.save(out / f"{stem}.xlsx")
    return out / f"{stem}.txt"


def mark_source(p, rr, idx, gone):
    """The source workbook: a 'Moved to fix-first' sheet, those rows greyed on its data sheet, a Notes line."""
    x = p.with_suffix(".xlsx")
    if not x.exists():
        return
    wb = load_workbook(x)
    ws = data_sheet(wb)
    start = first_data_row(ws, rr) if ws is not None else None
    if "Moved to fix-first" in wb.sheetnames:
        del wb["Moved to fix-first"]
    m = wb.create_sheet("Moved to fix-first")
    m.append(["Row on the data sheet", "Line in the original load file", "Key", "Where it went", "Why", "Who"])
    for c in m[1]:
        c.font = HEAD
    for i in sorted(set(idx) | set(gone)):
        where, why, who = ((f"{FOLDER}/{p.stem}_FIX_FIRST.txt", *idx[i]) if i in idx else
                           ("not loaded - not open", f"under {R.OPEN_MIN} left: a rounding remainder, not open (Run 7)",
                            "-"))
        m.append([start + i if start else "", i + 1, " / ".join(v for v in rr[i][:4] if v), where, why, who])
        if start:
            for c in ws[start + i]:
                c.fill = GREY
    if "Notes" in wb.sheetnames:
        n = wb["Notes"]
        n.append([])
        n.append(["Fix first (10 Dec)", f"{len(idx)} rows moved to {FOLDER} (Sage X3 would refuse them); "
                                        f"{len(gone)} not open (under {R.OPEN_MIN} left). They are greyed on the data "
                                        "sheet and listed on 'Moved to fix-first'; the load file no longer holds them."])
    wb.save(x)


def update_set_workbook(set_dir, summary, not_open_rows, remaining=None):
    wbp = next(iter(sorted(set_dir.glob("0_Everything_accounted_for_*.xlsx"))), None)
    if wbp is None:
        return
    wb = load_workbook(wbp)
    for s in ("Fix first", "Not open (under 0.001)"):
        if s in wb.sheetnames:
            del wb[s]
    f = wb.create_sheet("Fix first", 2)
    f.append(["Rows Sage X3 will refuse until fixed - in " + FOLDER + " (James, 10 Dec: the main files hold only "
              "rows Sage X3 accepts; nothing is dropped)"])
    f.append([])
    f.append(["Fix-first file", "Rows", "Moved from", "Why", "Who fixes it"])
    for c in f[3]:
        c.font = HEAD
    for name, n, src, whys, who in summary:
        f.append([name, n, src, whys, who])
    o = wb.create_sheet("Not open (under 0.001)")
    o.append(["Kind", "File", "Line", "Key", "Quantity"])
    for c in o[1]:
        c.font = HEAD
    for r in not_open_rows:
        o.append(r)
    if "Accounted for" in wb.sheetnames and (summary or not_open_rows):
        acc = wb["Accounted for"]
        acc.append([])
        acc.append([f"Of 'In this set': {sum(x[1] for x in summary):,} rows are in {FOLDER} (Sage X3 refuses them "
                    f"until fixed - 'Fix first' sheet) and {len(not_open_rows):,} are not open (under {R.OPEN_MIN} left - "
                    "'Not open (under 0.001)' sheet). The main load files hold the rest."])
    if "Load order" in wb.sheetnames and remaining:
        for row in wb["Load order"].iter_rows(min_row=2):           # each file's lines = what its load file now holds
            if len(row) > 3 and row[1].value in remaining:
                row[3].value = remaining[row[1].value]
    if "Load order" in wb.sheetnames and summary:
        lo = wb["Load order"]
        lo.append([])
        lo.append(["FF", FOLDER, "rows Sage X3 refuses until fixed - load each file AFTER its fix ('Fix first' sheet)",
                   sum(s[1] for s in summary), "Ethan, once told", "the fix"])
    wb.save(wbp)


def main(argv=None):
    if not argv:
        argv = sys.argv[1:]
    if len(argv) != 1:
        raise SystemExit(__doc__)
    set_dir = Path(argv[0])
    if (set_dir / FOLDER).exists() or any("Moved to fix-first" in load_workbook(x, read_only=True).sheetnames
                                         for x in set_dir.rglob("*.xlsx") if FOLDER not in str(x)):
        print(f"Already split ({FOLDER} or a 'Moved to fix-first' sheet is there) - nothing to do. A new split needs a "
              "fresh build (regenerate.py).")
        return 0
    rows, moved, not_open, bad_acc = split(set_dir)
    summary, no_rows, remaining = [], [], {}
    for p, rr in rows.items():
        idx, gone = moved.get(p) or {}, not_open.get(p) or []
        if not idx and not gone:
            continue
        mark_source(p, rr, idx, gone)
        if idx:
            ff = write_fix_first(set_dir, p, rr, idx, p.with_suffix(".xlsx"))
            whys = Counter(w.split(" (Access")[0].split(": ")[0] if not w.startswith("account ") else "its account is fix-first"
                           for w, _ in idx.values())
            summary.append([ff.name, len(idx), p.name, "; ".join(f"{k} x{v}" for k, v in whys.most_common()),
                            ", ".join(sorted({o for _, o in idx.values()}))])
        for i in gone:
            no_rows.append([kind_of(p.name), p.name, i + 1, " / ".join(v for v in rr[i][:4] if v),
                            next((rr[i][c] for c in R.QTY_COLS.get(kind_of(p.name), []) if c < len(rr[i])), "")])
        keep = [r for i, r in enumerate(rr) if i not in idx and i not in set(gone)]
        write_txt(p, keep)
        remaining[p.name] = len(keep)
        print(f"{p.relative_to(set_dir)}: {len(idx)} to fix-first, {len(gone)} not open, {len(rr) - len(idx) - len(gone)} "
              "stay in the load")
    update_set_workbook(set_dir, summary, no_rows, remaining)
    for side, accs in bad_acc.items():
        for code, why in sorted(accs.items()):
            print(f"  {'customer' if side == 'c' else 'supplier'} {code}: {why}")
    print(f"Fix first: {sum(s[1] for s in summary)} rows in {len(summary)} files; not open: {len(no_rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
