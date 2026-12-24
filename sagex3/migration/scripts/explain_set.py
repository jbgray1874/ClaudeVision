"""The set explains itself: 0_READ_ME.md - what each file is, the load order, the fixes since the last set, what is
in fix-first and who fixes it, and what changed file by file against the set Acuity loaded last.

James, 10 Dec 2026: "a finalized zip ... along with the explanation of every fix ... so we are clean for the next
run". Written by the build (regenerate step 3c), never by hand, so it always matches the files beside it.

    python explain_set.py <set folder> [--previous <the last set's folder or .zip>]

FIXES below is the running list of fixes to the files, newest first, each with its Jira item. Add one with every fix
that changes what Acuity loads.
"""
import argparse
import io
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from openpyxl import load_workbook                                   # noqa: E402
from order_layout import to_build                                    # noqa: E402

ENC = "cp850"
FIX_FIRST = "4_fix_first_load_after_the_fix"

# the template code -> what it loads (Acuity's names)
WHAT = [
    ("YA004BPCDL", "Customer delivery addresses"),
    ("YA004BPC", "Customers (account, main address, tax rule, VAT number)"),
    ("YA004BPSC", "Supplier bank details (confidential - not in SDI Mig sets)"),
    ("YA004BPS", "Suppliers (account, address, tax rule, VAT number)"),
    ("ZSDIITMSUP", "Product-suppliers (which supplier a product is bought from)"),
    ("ZSDIITM", "Products"),
    ("YITC", "Product standard costs"),
    ("YA00408BOM", "Bills of materials (BOMs)"),
    ("ZSDIROU2", "Routes (operations and work centres)"),
    ("YA004SMR", "Opening stock (each lot: quantity, location, cost)"),
    ("YA004POH", "Open purchase orders (lines still to receive)"),
    ("YA004SOHPJ", "Open sales orders (lines still to deliver)"),
    ("YA004MFG", "Open works orders"),
    ("YA004BICY", "Customer open items (sales ledger)"),
    ("YA004BISY", "Supplier open items (purchase ledger)"),
]
# columns that move with the load day (past dates become it): a row whose only change is one of these is 're-dated'
DATED = {"YA004POH": [1, 12], "YA004SOHPJ": [2, 5, 8], "YA004MFG": [3, 4]}
# description columns: a row whose only change is one of these (and the dates) is 're-described'
DESCRIBED = {"ZSDIITM": [2, 3, 4], "YA004SOHPJ": [17], "YA004POH": [8]}
FIXES = [
    ("10 Dec", "SCRUM-401", "Stock: SDI Mig held the opening stock twice on 825 products (Run 7 loaded it on top of an earlier "
                            "load). Reset the stock with the orders and ledger items before this load, then load it once."),
    ("10 Dec", "SCRUM-402", "Products SDI Mig already holds without their BOM / route now get them in files 3 and 4 when this set "
                            "has a works order on them (14 BOMs, 16 routes): 16 works orders were refused on 8 Dec for want of "
                            "them. A works order whose product has no BOM / route anywhere is fix-first (16 in all)."),
    ("10 Dec", "SCRUM-395", "Customer accounting codes (column Q: STD / ID / EU) are Finance's, from her customer list by "
     "Access account - until now every customer to load first went out STD, posting to the wrong debtors control "
     "account. The rules check compares every customer with her list."),
    ("10 Dec", "SCRUM-389", "Suppliers' VAT number and company number (SIRET / CIF) from Finance's sheet, each checked "
     "(French SIRET and VAT key, Spanish CIF with its letter): PLS500 now loads; it was refused for want of them."),
    ("10 Dec", "SCRUM-388", "Rows Sage X3 refuses are no longer in the main files: they are in " + FIX_FIRST + " with the "
     "reason and who fixes it (James, 10 Dec). Every Run 7 error is now in the rules check, and the account files are "
     "checked too."),
    ("10 Dec", "SCRUM-386", "Routes load at use status 2, available to use (was 1, In development - every works order on "
     "them was refused). 4b reloads the routes SDI Mig already holds at 2."),
    ("10 Dec", "SCRUM-387", "Open quantities under 0.001 (rounding remainders - one PO line, 17 stock lots) are not open "
     "and are not loaded; listed on 'Not open (under 0.001)'."),
    ("9 Dec", "Run 7", "Stock: the supplier lot is blank (lot management is off in Sage X3)."),
    ("9 Dec", "SCRUM-364", "Products: where Access holds the name in description 3 (STANDARD LINE parts), the name goes "
     "in Description 1. A fresh extract adds the full name running on into Descriptions 2 and 3."),
]


def kind_of(name):
    u = Path(name).name.upper()
    return next((k for k, _ in WHAT if k in u), None)


def read_files(src):
    p = Path(src)
    if p.is_file() and p.suffix.lower() == ".zip":
        with zipfile.ZipFile(p) as z:
            return {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}
    return {str(f.relative_to(p)).replace("\\", "/"): f.read_bytes() for f in sorted(p.rglob("*")) if f.is_file()}


def rows_of(b):
    return [ln.split(";") for ln in b.decode(ENC, "replace").split("\r\n") if ln]


def load_files(files, fix_first=False):
    """{kind: [rows]} of the main load files (or the fix-first ones)."""
    out = {}
    for n, b in files.items():
        if not n.lower().endswith(".txt") or (FIX_FIRST in n) != fix_first or "4b_" in Path(n).name:
            continue
        k = kind_of(n)
        if k:
            out.setdefault(k, []).extend(to_build(k, r) for r in rows_of(b))
    return out


def compare(kind, old, new):
    mask = DATED.get(kind, [])
    o, n = Counter(map(tuple, old)), Counter(map(tuple, new))
    same = sum((o & n).values())
    gone, added = o - n, n - o
    strip = lambda r: tuple(v for i, v in enumerate(r) if i not in mask)
    g2, a2 = Counter(strip(r) for r in gone.elements()), Counter(strip(r) for r in added.elements())
    redated = sum((g2 & a2).values()) if mask else 0
    g2, a2 = g2 - a2, a2 - g2                                  # what is left after the re-dated pairs
    dm = set(mask) | set(DESCRIBED.get(kind, []))
    strip2 = lambda r: tuple(v for i, v in enumerate(r) if i not in dm)
    g3 = Counter(strip2(r) for r in (o - n).elements())
    a3 = Counter(strip2(r) for r in (n - o).elements())
    described = max(sum((g3 & a3).values()) - redated, 0) if DESCRIBED.get(kind) else 0
    return dict(old=len(old), new=len(new), same=same, redated=redated, described=described,
                removed=sum(gone.values()) - redated - described, added=sum(added.values()) - redated - described)


# account files: which columns changed on accounts in both sets (keyed by the account code, column B)
ACCOUNT_FIELDS = {"YA004BPC": {16: "accounting code from Finance's list (SCRUM-395)"},
                  "YA004BPS": {5: "company no. from Finance (SCRUM-389)", 6: "VAT number from Finance (SCRUM-389)"}}


def account_changes(kind, old, new):
    """{reason: accounts} for the account files' rows that changed in a known column."""
    if kind not in ACCOUNT_FIELDS:
        return {}
    o = {r[1]: r for r in old if len(r) > 1}
    out = Counter()
    for r in new:
        prev = o.get(r[1] if len(r) > 1 else None)
        if not prev or prev == r:
            continue
        for col, why in ACCOUNT_FIELDS[kind].items():
            if col < len(r) and col < len(prev) and r[col] != prev[col]:
                out[why] += 1
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("set")
    ap.add_argument("--previous", default="", help="the set Acuity loaded last (folder or zip)")
    a = ap.parse_args(argv)
    set_dir = Path(a.set)
    files = read_files(set_dir)
    wbp = next(iter(sorted(set_dir.glob("0_Everything_accounted_for_*.xlsx"))), None)
    wb = load_workbook(wbp, read_only=True) if wbp else None
    title = ""
    if wb and "Accounted for" in wb.sheetnames:
        title = next((str(r[0]) for r in wb["Accounted for"].iter_rows(max_row=1, values_only=True) if r and r[0]), "")
    L = [f"# The set - read me first", "", f"{title}.", "",
         "Reset SDI Mig's transactions before loading, or everything doubles. Load in the order below. Do NOT load "
         f"`{FIX_FIRST}` until its owner has made the fix (the 'Fix first' sheet in "
         f"`{wbp.name if wbp else '0_Everything_accounted_for'}`).", "",
         "## Load order", "", "| # | File | What it loads | Lines |", "|---|---|---|---|"]
    if wb and "Load order" in wb.sheetnames:
        for r in wb["Load order"].iter_rows(min_row=2, values_only=True):
            if r and r[0] is not None and r[1] not in (None, "-"):
                what = next((w for k, w in WHAT if k in str(r[1]).upper()), str(r[2] or "")[:80])
                L.append(f"| {r[0]} | `{r[1]}` | {what} | {r[3] if r[3] is not None else ''} |")
    L += ["", "## What each template is", "", "| Code | What it loads |", "|---|---|"]
    L += [f"| {k} | {w} |" for k, w in WHAT]
    L += ["", "## Fixes in this set (newest first)", "", "| When | Jira | Fix |", "|---|---|---|"]
    L += [f"| {d} | {j} | {t} |" for d, j, t in FIXES]
    ff = load_files(files, fix_first=True)
    L += ["", f"## In `{FIX_FIRST}` - not loaded until fixed", ""]
    if wb and "Fix first" in wb.sheetnames:
        L += ["| File | Rows | Why | Who fixes it |", "|---|---|---|---|"]
        for r in wb["Fix first"].iter_rows(min_row=4, values_only=True):
            if r and r[0]:
                L.append(f"| `{r[0]}` | {r[1]} | {r[3]} | {r[4]} |")
    else:
        L.append("Nothing - every row is in the main files.")
    if wb and "Not open (under 0.001)" in wb.sheetnames:
        n_open = sum(1 for r in wb["Not open (under 0.001)"].iter_rows(min_row=2, values_only=True) if r and r[0])
        L += ["", f"Not loaded at all: {n_open} rows with under 0.001 left (rounding remainders, not open) - listed on "
                  "the 'Not open (under 0.001)' sheet."]
    if a.previous and Path(a.previous).exists():
        old_files = read_files(a.previous)
        old, new = load_files(old_files), load_files(files)
        L += ["", f"## Changed since the last set (`{Path(a.previous).name}`)", "",
              "Row by row, each main load file against the same file in the last set. 'Re-dated' rows differ only in "
              "a date moved to the new load day.", "",
              "| File | Last set | This set | Same | Re-dated | Re-described | Removed | Added | Fix-first | Why it differs |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for k, w in WHAT:
            if k not in old and k not in new:
                continue
            c = compare(k, old.get(k, []), new.get(k, []))
            moved = len(ff.get(k, []))
            why = []
            if moved:
                why.append(f"{moved} moved to fix-first")
            if c["redated"]:
                why.append("re-dated to the new load day")
            if k == "ZSDIROU2" and c["removed"]:
                why.append("use status 1 -> 2")
            if k == "YA004SMR" and c["removed"]:
                why.append("supplier lot blank; remainders under 0.001 out")
            if k == "YA004POH" and c["removed"] > c["added"]:
                why.append("a remainder under 0.001 out")
            if c["described"]:
                why.append("description changed (STANDARD LINE rule, 9 Dec)")
            for reason, n in account_changes(k, old.get(k, []), new.get(k, [])).items():
                why.append(f"{reason}: {n} account{'s' if n != 1 else ''}")
            L.append(f"| {k} | {c['old']:,} | {c['new']:,} | {c['same']:,} | {c['redated']:,} | {c['described']:,} | {c['removed']:,} | "
                     f"{c['added']:,} | {moved:,} | {'; '.join(why) or ('no change' if c['old'] == c['same'] == c['new'] else 'see the rules check')} |")
        extra = sorted({Path(n).name for n in files if n.endswith(".txt")} - {Path(n).name for n in old_files if n.endswith(".txt")})
        if extra:
            L += ["", "New files in this set: " + ", ".join(f"`{x}`" for x in extra)]
    L += ["", "## Proof", "", "`RULES_CHECK.md` beside this file: the rules check the set passed before it was zipped. "
          "Every extract row is accounted for - in the load, in fix-first, or not open."]
    (set_dir / "0_READ_ME.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"0_READ_ME.md written ({len(L)} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
