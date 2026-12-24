#!/usr/bin/env python3
"""
sales_text_file.py - product names too long for Sage X3's three 30-character descriptions, as Acuity's sales text import
ZSDIITMTXT (24 Dec 2026, SCRUM-414 / CSQ-51).

Acuity's template, 24 Dec: two columns, ; separated: product code; the text between <p> and </p>; CR LF after each line.

    python sales_text_file.py <ZSDIITM file> <run>/out/ZSDIITM_product_texts.csv --out <folder> [--all] [--over 90]
    python sales_text_file.py <ZSDIITM file> <the names file> --out <folder> --whole <run>/out/ZSDIITM_product_names.csv
           [--ordered account_products.txt]
    python sales_text_file.py --test

--whole (James, 24 Dec: "we need the FULL list - not just the ones greater than 30 x 3"): every product of the account, its
whole name whatever its length. --ordered adds what the account has ordered (sql/account_products.sql), whatever its name says.
By default only the products asked for on 24 Dec: codes or names carrying the account's own code words (WORDS below).
--all takes every product. A name goes in when it is over 90 characters, or shorter but still cut off by the way words
break over the three lines; --over 90 keeps to the first kind. Names come from the build, so from that day's Access.
Writes ZSDIITMTXT_SDI.txt (the load file) and SDI_sales_text.xlsx (the same rows, with why, and wording to check first:
sales text prints on the customer's paperwork).
"""
import argparse
import csv
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from long_product_names import cut_off  # noqa: E402

# the account's code words, and its own article numbers (4939... / 5139...)
WORDS = re.compile(r"^TIE\d*-|\bTIE\d\d|\bTTI\b|MILW|\bRYO|RYOBI|\bAEG\b|\b(?:4939|5139)\d{6}\b", re.I)
NOTES = re.compile(r"\bGBP\b|£|\bEUR\b|ONCE STOCK|STOCK GONE|REPLACED|NEXT ORD|ON ORDER|CH[A]?NGE\b|LEAD TIME|CHECK WEB|NEW DRAWING|NEW ONE|\bUSE\b.*\bINSTEAD", re.I)


def clean(text):
    """One line of plain text. ; is the file's separator and < > & belong to the text's own format."""
    text = re.sub(r"[\x00-\x1f]+", " ", text).replace(";", ",").replace("&", "and").replace("<", "(").replace(">", ")")
    return re.sub(r"\s+", " ", text).strip()


def choose(items, texts, everything=False, over=None):
    """[(product, category, line 1, line 2, line 3, full name, characters, why, wording to check)], longest first."""
    out = []
    for code, full in texts.items():
        f = items.get(code)
        if not f or not (everything or any(WORDS.search(v) for v in (code, full, *f[2:5]))):
            continue
        cut = cut_off(f[2:5], full)
        if len(full) > (over or 90):
            why = f"Over {over or 90} characters"
        elif cut and over is None:
            why = "90 or under, but still cut off"
        else:
            continue
        note = NOTES.search(full)
        out.append((code, f[0], *f[2:5], clean(full), len(full), why, note.group(0) if note else ""))
    return sorted(out, key=lambda r: (-r[6], r[0]))


def everyone(items, texts, rows):
    """Every product of the account in the product file, and how its name fits: the answer to 'is this all of them?'"""
    sent, out = {r[0]: r[7] for r in rows}, []
    for code, f in items.items():
        full = texts.get(code) or " ".join(v for v in f[2:5] if v)
        if WORDS.search(code) or WORDS.search(full) or WORDS.search(" ".join(f[2:5])):
            how = sent.get(code) and f"In the text file: {sent[code][0].lower()}{sent[code][1:]}"
            out.append((code, f[0], *f[2:5], clean(full), len(full), how or ("Fits in line 1" if code not in texts else "Fits in the three lines")))
    return sorted(out, key=lambda r: (-r[6], r[0]))


def whole(items, texts, names, ordered=()):
    """(rows for the file, ordered codes the product file doesn't have): every product of the account with its whole name."""
    fits = {r[0]: r[7] for r in everyone(items, texts, choose(items, texts))}
    missing = []
    for code in ordered:
        hits = [c for c in (code, code + "S") if c in items]          # a sub-assembly is ordered on its S copy
        missing += [] if hits else [code]
        for c in hits:
            fits.setdefault(c, "Ordered by the account; nothing in the name says so")
    rows = []
    for code, how in fits.items():
        how = how.replace("In the text file: ", "Cut off by the three lines: ").replace(", but still cut off", "")
        f, name = items[code], clean(names.get(code) or items[code][2])
        note = NOTES.search(name)
        rows.append((code, f[0], *f[2:5], name, len(name), how, note.group(0) if note else ""))
    return sorted(rows, key=lambda r: r[0]), missing


def read(itm, texts):
    items = {f[1]: f for f in (ln.split(";") for ln in Path(itm).read_text(encoding="cp850").splitlines()) if len(f) > 4}
    with open(texts, encoding="utf-8-sig", newline="") as fh:
        return items, {r["product"]: r["sales_text"] for r in csv.DictReader(fh)}


def write(rows, out, all_of_them=()):
    from openpyxl import Workbook
    from workbook_style import style_workbook
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    body = "".join(f"{r[0]};<p>{r[5]}</p>\r\n" for r in rows)
    (out / "ZSDIITMTXT_SDI.txt").write_bytes(body.encode("cp850", errors="replace"))
    wb = Workbook()
    ws = wb.active
    ws.title = "Read me"
    why = Counter(r[7] for r in rows)
    for line in (["Product names for Sage X3's sales text (import ZSDIITMTXT)"], [],
                 ["COUNTS"], ["Products", f"{len(rows):,}"], *([k, f"{v:,}"] for k, v in why.most_common()),
                 ["Wording to check", f"{sum(bool(r[8]) for r in rows):,}: the name holds a note, such as a price or 'once stock gone'. "
                                      "Sales text can print on the customer's paperwork"],
                 *([[k, f"{v:,}"] for k, v in [("All the account's products", len(all_of_them)),
                                               *Counter(r[7] for r in all_of_them).most_common()]] if all_of_them else []),
                 [], ["TABS"], ["Sales text", "Every line of ZSDIITMTXT_SDI.txt beside the three descriptions Sage X3 holds."],
                 ["Wording to check", "The lines to read before the file is loaded. Correct the name in Access, and the next build carries it."],
                 *([["All products", "Every one of the account's products in the go-live product file, and how its name fits."]] if all_of_them else [])):
        ws.append(line)
    for tab, keep in (("Sales text", lambda r: True), ("Wording to check", lambda r: r[8])):
        ws = wb.create_sheet(tab)
        ws.append(["Product", "Category", "Line 1", "Line 2", "Line 3", "Full name (text)", "Characters", "Why", "Wording to check"])
        for r in rows:
            if keep(r):
                ws.append(r)
    if all_of_them:
        ws = wb.create_sheet("All products")
        ws.append(["Product", "Category", "Line 1", "Line 2", "Line 3", "Full name", "Characters", "How it fits"])
        for r in all_of_them:
            ws.append(r)
    wb.save(out / "SDI_sales_text.xlsx")
    style_workbook(out / "SDI_sales_text.xlsx")
    return why


def test():
    long = "TTI " + "LONG NAME " * 9 + "ENDS HERE; & <NOW>"
    items = {"TIE-1": ["FGML", "TIE-1", "TTI LONG NAME LONG NAME LONG", "NAME LONG NAME LONG NAME LONG", "NAME LONG NAME LONG NAME"],
             "TIE-2": ["FGML", "TIE-2", "SHORT", "", ""], "TIE-3": ["FGSL", "TIE-3", "ONE TWO", "THREE", "FOUR"],
             "V1": ["RAWML", "V1", "V1 FOR MILWAUKEE", "", "WHITE LOGO 800"], "OTHER": ["FGML", "OTHER", "X", "", ""]}
    texts = {"TIE-1": long, "TIE-2": "SHORT", "TIE-3": "ONE TWO THREE FOUR ONCE STOCK GONE", "V1": "WHITE LOGO 800MM WIDE", "OTHER": "X" * 95, "GONE": "TTI " + "Y" * 95}
    rows = choose(items, texts)
    assert [r[0] for r in rows] == ["TIE-1", "TIE-3", "V1"] and rows[1][8] == "ONCE STOCK" and not rows[0][8]
    assert [r[0] for r in choose(items, texts, over=90)] == ["TIE-1"]
    assert [r[0] for r in choose(items, texts, everything=True)] == ["TIE-1", "OTHER", "TIE-3", "V1"]
    full = everyone(items, texts, rows)
    assert [(r[0], r[7]) for r in full] == [("TIE-1", "In the text file: over 90 characters"), ("TIE-3", "In the text file: 90 or under, but still cut off"),
                                            ("V1", "In the text file: 90 or under, but still cut off"),
                                            ("TIE-2", "Fits in the three lines")], full
    w, gone = whole(items, texts, {"TIE-2": "SHORT", "TIE-1": long, "OTHER": "PLAIN"}, ["OTHER", "OLD1"])
    assert [(r[0], r[5]) for r in w] == [("OTHER", "PLAIN"), ("TIE-1", clean(long)), ("TIE-2", "SHORT"), ("TIE-3", "ONE TWO"),
                                         ("V1", "V1 FOR MILWAUKEE")] and gone == ["OLD1"], w
    with tempfile.TemporaryDirectory() as t:
        write(rows, t, full)
        b = (Path(t) / "ZSDIITMTXT_SDI.txt").read_bytes()
    first = b.split(b"\r\n")[0]
    assert b.count(b"\r\n") == 3 and first.startswith(b"TIE-1;<p>TTI LONG") and first.endswith(b"ENDS HERE, and (NOW)</p>") and first.count(b";") == 1
    print("sales_text_file: ALL PASS")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("itm", nargs="?")
    ap.add_argument("texts", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--over", type=int)
    ap.add_argument("--whole", help="ZSDIITM_product_names.csv: every product of the account, any length")
    ap.add_argument("--ordered", help="the output of sql/account_products.sql")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args()
    if a.test:
        return test()
    if not (a.itm and a.texts and a.out):
        ap.error("the ZSDIITM file, the names file and --out are needed")
    items, texts = read(a.itm, a.texts)
    if a.whole:
        ordered = []
        if a.ordered:
            sys.path.insert(0, str(HERE.parent / "rebuild"))
            from common import product_code, read_grids
            ordered = [product_code(r[0]) for r in read_grids(a.ordered)[0]["ORDERED"]]
        with open(a.whole, encoding="utf-8-sig", newline="") as fh:
            rows, missing = whole(items, texts, {r["product"]: r["name"] for r in csv.DictReader(fh)}, ordered)
        print(len(rows), "products", dict(write(rows, a.out)), dict(Counter(r[1] for r in rows)), "| wording to check", sum(bool(r[8]) for r in rows),
              "| ordered", len(ordered), "of which not in the product file", len(missing), missing[:20])
        return
    rows = choose(items, texts, a.all, a.over)
    full = [] if a.all else everyone(items, texts, rows)
    print("all of the account's products", len(full), dict(Counter(r[7] for r in full)))
    print(dict(write(rows, a.out, full)), "| category", dict(Counter(r[1] for r in rows)), "| wording to check", sum(bool(r[8]) for r in rows))


if __name__ == "__main__":
    main()
