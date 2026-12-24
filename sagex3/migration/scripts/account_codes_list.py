#!/usr/bin/env python3
"""
account_codes_list.py - every customer and supplier account: its Access code and its Sage X3 code, side by side (24 Dec
2026, for Finance; SCRUM-413).

From the output of rebuild/sql/extract_accounts.sql (the cross-reference, the names, when each account was last used,
and live accounts with no Sage X3 code) and the customer and supplier files Sage X3 was loaded with (the names there).

    python account_codes_list.py --accounts extract_accounts.txt --bpc YA004BPC.txt --bps YA004BPS.txt --out <file.xlsx>
    python account_codes_list.py --test

Tabs: Read me, Customers, Suppliers, No Sage X3 code. Nothing is left out: an account on one side only is listed and
says so. An account's delivery addresses are not here: they have their own codes under it, and don't change its code.
"""
import argparse
import sys
import tempfile
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "rebuild"))
from common import read_grids  # noqa: E402

SIDES = (("Customers", "XREFC", "BPC", "ACTC", "NEWC"), ("Suppliers", "XREFS", "BPS", "ACTS", "NEWS"))
HEAD = ["Access code", "Access name", "Sage X3 code", "Sage X3 name", "In Sage X3", "Last used in Access", "Note"]


def sage_names(path):
    """{Sage X3 code: name} from a customer or supplier load file (; separated: category, code, name ...)."""
    out = {}
    for ln in Path(path).read_bytes().decode("cp850").replace("\r\n", "\n").split("\n"):
        f = ln.split(";")
        if len(f) > 2 and f[1].strip() and not out.get(f[1].strip()):
            out[f[1].strip()] = f[2].strip()
    return out


def access_names(grids, label):
    """{Access code: name}: the view's second column is the code; the name is found by its column name."""
    cols = [r[3].upper() for r in grids.get("COLUMN", []) if len(r) > 3 and r[0] == label]
    at = next((i for i, c in enumerate(cols) if c in (label + "NAM", label + "NAM_0", "NAME")), None)
    if at is None:
        at = next((i for i, c in enumerate(cols) if "NAM" in c), 2)
    return {r[1].strip(): r[at].strip() for r in grids.get(label, []) if len(r) > at and r[1].strip()}


def side(grids, xref, label, act, new, in_sage):
    pairs = sorted({(r[1].strip(), r[0].strip()) for r in grids.get(xref, []) if len(r) > 1 and r[1].strip()})
    if not pairs:
        raise SystemExit(f"no {xref} grid: this isn't extract_accounts.sql's output (Results To File, tab delimited)")
    names = access_names(grids, label)
    used = {}
    for r in grids.get(act, []):
        r = (r + [""] * 6)[:6]
        used[r[0].strip()] = max((d[:10] for d in (r[1], r[2], r[5]) if d), default="")
    by_sage, by_access = defaultdict(set), defaultdict(set)
    for a, s in pairs:
        by_sage[s].add(a)
        by_access[a].add(s)
    rows = []
    for a, s in pairs:
        note = []
        if len(by_sage[s]) > 1:
            note.append("Shares this Sage X3 code with " + ", ".join(sorted(by_sage[s] - {a})))
        if len(by_access[a]) > 1:
            note.append("This Access account is also " + ", ".join(sorted(by_access[a] - {s})) + " in Sage X3")
        if s not in in_sage:
            note.append("Has a Sage X3 code, but isn't in Sage X3's list yet")
        rows.append([a, names.get(a, ""), s, in_sage.get(s, ""), "Yes" if s in in_sage else "No", used.get(a, ""), ". ".join(note)])
    for s in sorted(set(in_sage) - set(by_sage)):
        rows.append(["", "", s, in_sage[s], "Yes", "", "In Sage X3, with no Access account behind it"])
    gaps = [[label == "BPC" and "Customer" or "Supplier", r[0], r[1], max((d[:10] for d in r[2:4] if d), default=""),
             int(float(r[4] or 0)), float(r[5] or 0), int(float(r[6] or 0))]
            for r in ((x + [""] * 7)[:7] for x in grids.get(new, []))]
    return rows, gaps


def build(accounts, bpc, bps, out, sage_as_at="the files loaded into Sage X3"):
    from openpyxl import Workbook
    from workbook_style import style_workbook
    grids, _ = read_grids(Path(accounts))
    grids = {g: [["" if c.strip() == "NULL" else c.strip() for c in r] for r in rows] for g, rows in grids.items()}
    as_at = next((r[1] for r in grids.get("CHECK", []) if r and r[0] == "as at"), "")
    wb, gaps, counts = Workbook(), [], {}
    rm = wb.active
    rm.title = "Read me"
    for (tab, *g), path in zip(SIDES, (bpc, bps)):
        rows, more = side(grids, *g, sage_names(path))
        gaps += more
        counts[tab] = Counter("Both" if r[0] and r[4] == "Yes" else "Access only" if r[0] else "Sage X3 only" for r in rows)
        counts[tab]["rows"] = len(rows)
        ws = wb.create_sheet(tab)
        ws.append(HEAD)
        for r in rows:
            ws.append(r)
    ws = wb.create_sheet("No Sage X3 code")
    ws.append(["Type", "Access code", "Access name", "Last used in Access", "Open items count", "Open balance (value)", "Open order lines"])
    for r in gaps:
        ws.append(r)
    for line in (["Customer and supplier codes: Access and Sage X3"], [f"Access as at {as_at}. Sage X3 names from {sage_as_at}."], [],
                 ["COUNTS"],
                 *([t, f"{c['rows']:,} lines: {c['Both']:,} in both, {c['Access only']:,} with a code but not in Sage X3's list, "
                       f"{c['Sage X3 only']:,} in Sage X3 only"] for t, c in counts.items()),
                 ["No Sage X3 code", f"{len(gaps):,} accounts used in the last two years, or with something open, that have no Sage X3 code"],
                 [], ["NOTES"],
                 ["One line per pair", "If two Access accounts share a Sage X3 code, or one has two, each pair has its own line and a note."],
                 ["Delivery addresses", "Not listed. A customer's address codes sit under its account, so changing them doesn't change any code here."]):
        rm.append(line)
    wb.save(out)
    style_workbook(out)
    return counts, gaps


def test():
    grids = (
        ["CHECK", "as at", "2026-12-24 12:00:00"], ["XREFC", "AAA100", "AAA01"], ["XREFC", "BBB100", "BBB01"], ["XREFC", "BBB100", "BBB02"],
        ["XREFC", "CCC100", "CCC01"], ["XREFC", "CCC101", "CCC01"], ["XREFS", "SUP500", "SUP01"],
        ["COLUMN", "BPC", "v", "1", "BCGCOD", "varchar"], ["COLUMN", "BPC", "v", "2", "BPCNUM", "varchar"], ["COLUMN", "BPC", "v", "3", "BPCNAM", "varchar"],
        ["COLUMN", "BPS", "v", "1", "BSGCOD", "varchar"], ["COLUMN", "BPS", "v", "2", "BPSNUM", "varchar"], ["COLUMN", "BPS", "v", "3", "BPSNAM", "varchar"],
        ["BPC", "DOM", "AAA01", "Alpha"], ["BPC", "DOM", "BBB01", "Beta"], ["BPC", "DOM", "BBB02", "Beta two"], ["BPC", "DOM", "CCC01", "Gamma"],
        ["BPS", "DOM", "SUP01", "Supplier"], ["NEWC", "NEW01", "New one", "2026-12-20", "NULL", "2", "10.50", "1"],
        ["ACTC", "AAA01", "2026-11-01", "2026-12-02", "0", "0", ""], ["ACTS", "SUP01", "2026-01-01", "NULL", "0", "0", "2026-02-03"])
    x = "\n\n".join("\n".join("\t".join(r) for r in g) for _, g in groupby(grids, key=lambda r: r[0]))   # as SSMS saves it
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / "a.txt").write_text(x, encoding="utf-8")
        (t / "c.txt").write_bytes(b"DOM;AAA100;ALPHA LTD;\r\nDOM;AAA100;;\r\nDOM;BBB100;BETA;\r\nDOM;CCC100;GAMMA;\r\nDOM;ZZZ100;ONLY SAGE;\r\n")
        (t / "s.txt").write_bytes(b"DOM;SUP500;SUPPLIER;\r\n")
        c, gaps = build(t / "a.txt", t / "c.txt", t / "s.txt", t / "o.xlsx")
        from openpyxl import load_workbook
        rows = {(r[0] or "", r[2]): r for r in load_workbook(t / "o.xlsx")["Customers"].iter_rows(min_row=2, values_only=True)}
    assert rows["AAA01", "AAA100"][1] == "Alpha" and rows["AAA01", "AAA100"][3] == "ALPHA LTD" and rows["AAA01", "AAA100"][5] == "2026-12-02"
    assert "BBB02" in rows["BBB01", "BBB100"][6] and "CCC101" in rows["CCC01", "CCC100"][6]
    assert rows["CCC01", "CCC101"][4] == "No" and rows["", "ZZZ100"][4] == "Yes"
    assert len(rows) == 6 and gaps == [["Customer", "NEW01", "New one", "2026-12-20", 2, 10.5, 1]], gaps
    assert c["Suppliers"]["Both"] == 1
    print("account_codes_list: ALL PASS")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("accounts", "bpc", "bps", "out"):
        ap.add_argument("--" + k)
    ap.add_argument("--sage-as-at", default="the files loaded into Sage X3")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args()
    if a.test:
        return test()
    if not all((a.accounts, a.bpc, a.bps, a.out)):
        ap.error("--accounts, --bpc, --bps and --out are needed")
    counts, gaps = build(a.accounts, a.bpc, a.bps, a.out, a.sage_as_at)
    for t, c in counts.items():
        print(t, dict(c))
    print("no Sage X3 code:", len(gaps), "->", a.out)


if __name__ == "__main__":
    main()
