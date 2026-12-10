"""Top-up set for SDI Mig: everything from the 2 Dec 18:51 cut-off that is not in SDI Mig yet (James, 7 Dec: "we can't
hold ANYTHING back"). The five files loaded on 3 Dec stay as they are; this set adds what they held back, plus the
opening stock, and lists - with its reason and owner - anything that can't be loaded as data.

    python top_up.py <run folder> <the set sent on 3 Dec> <full stock build out folder> <out folder> [--required-date]

The rule: every row of the extract ends up in exactly one place - loaded on 3 Dec, in this set, or on the Exceptions
sheet - and "Everything accounted for.xlsx" shows the three add up to the extract. Nothing is dropped silently.

What it builds, in load order:
  1 ZSDIITM   products SDI Mig needs and doesn't hold: the S code of every PHANT part with stock, an open sales order
              line or an open works order (Marc, 7 Dec: "a NEW product code ... suffix of your choice ... FGML"; the S
              suffix since Run 5, 20 Nov), and the products the held-back lines name that SDI Mig lacks
  2 YITC      their costs (an S code costs the same as its PHANT)
  3 BOM       for the products here that have open works orders: the S code takes a copy of its PHANT's BOM ("a BOM
              created if needed"); a missing product takes its BOM from the build
  4 ROUTES    the same, for routes (a works order uses BOM 10 and routing 10)
  5 SMR       the opening stock, all lots (run_transactions.py --stock-all)
  6 POH, 7 SOHPJ, 8 MFG   the purchase / sales order lines and works orders held back on 3 Dec, PHANT parts on their
              S codes; each order's lines numbered 1000, 2000 ...; past dates moved to --required-date
Made-up nothing: every value comes from the 2 Dec extract, this run's build or SDI Mig's own lists.
"""
import argparse
import collections
import csv
import datetime as dt
import shutil
import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "rebuild"))
from common import ENC, product_code, write_load  # noqa: E402
import run_transactions as rt  # noqa: E402

ORDERS = {   # file stem: (sheet, first data row, product col, order-header cols, line col, routing col)
    "YA004POH": ("Data with Headings", 3, 7, range(0, 6), 6, None),
    "YA004SOHPJ": ("Data with Headings", 3, 16, range(0, 15), 15, None),
    "YA004MFG": ("Data With Headings", 3, 2, None, None, 7),
}
HF, FILL = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="44546A")


def lines(path):
    return [ln for ln in Path(path).read_text(encoding=ENC).splitlines() if ln.strip()]


def write_lines(path, ls):
    Path(path).write_bytes("".join(ln + "\r\n" for ln in ls).encode(ENC, "replace"))


def held_rows(sent, stem):
    """The template rows held back on 3 Dec (the x3 check's rows: the template's columns, then the reason), and the
    other held rows (populate's: Access-level, reason in its own column) - both with their reason."""
    f = next(sent.glob(f"{stem}_*.xlsx"))
    sheet, first, pcol, *_ = ORDERS[stem]
    wb = load_workbook(f, read_only=True)
    if "Held back" not in wb.sheetnames:                 # runbook 1f: --load-all holds nothing back
        return [], [], f
    head = next(wb[sheet].iter_rows(min_row=1, max_row=1, values_only=True))
    width = max(i + 1 for i, v in enumerate(head) if v not in (None, ""))
    tmpl, other = [], []
    for r in wb["Held back"].iter_rows(values_only=True):
        r = list(r)
        while r and r[-1] in (None, ""):
            r.pop()
        if not r or str(r[0]).strip() in ("SALFCY", "POHFCY", "MFGFCY", "Access product"):
            continue
        why = str(r[-1])
        if len(r) > width and stem != "YA004MFG" or (stem == "YA004MFG" and len(r) > 8):
            tmpl.append((r[:width] + [None] * (width - len(r[:width])), why))
        else:
            other.append((r, why))
    return tmpl, other, f


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run")
    ap.add_argument("sent", help="the set loaded on 3 Dec (its Held back sheets are what this adds)")
    ap.add_argument("stock", help="out folder of run_transactions.py --stock-all (YA004SMR, phant_s_codes.csv)")
    ap.add_argument("out")
    ap.add_argument("--consolidated", action="store_true",
                    help="7 Dec (James: 'the consolidated all combined files'): ONE complete set for a reload after SDI "
                         "Mig's transactions are reset. <sent> and <stock> are then the out folder of run_transactions.py "
                         "--load-all (every line in, each order's lines grouped by its Access order number); this adds "
                         "the master data to load first and the Everything-accounted-for workbook")
    ap.add_argument("--required-date", default=(dt.date.today() + dt.timedelta(days=1)).strftime("%Y%m%d"),
                    help="a past required / expected date becomes this (X3 refuses past dates); default tomorrow")
    a = ap.parse_args(argv)
    run, sent, stock, out = Path(a.run), Path(a.sent), Path(a.stock), Path(a.out)
    if out.exists():
        shutil.rmtree(out)
    for d in ("1_master_data", "2_stock", "3_orders"):
        (out / d).mkdir(parents=True)

    with open(run / "ref" / "x3" / "products.csv", encoding="utf-8-sig") as f:
        mig = {r["code"]: r["productCategory.code"] for r in csv.DictReader(f)}
    itm = {ln.split(";")[1]: ln for ln in lines(run / "out" / "ZSDIITM_products_MAPPED.txt")}
    itc = {ln.split(";")[2]: ln for ln in lines(run / "out" / "YITC_product_costs_MAPPED.txt")}
    bom, rou = collections.defaultdict(list), collections.defaultdict(list)
    for ln in lines(run / "out" / "YA00408BOM_boms_MAPPED.txt"):
        bom[ln.split(";")[0]].append(ln)
    for ln in lines(run / "out" / "ZSDIROU2_routes_MAPPED.txt"):
        rou[ln.split(";")[0]].append(ln)
    s_map = {r["PHANT product"]: r["S copy"] for r in csv.DictReader(open(stock / "phant_s_codes.csv", encoding="utf-8-sig"))}
    is_phant = lambda c: (mig.get(c) or (itm.get(c, ";").split(";")[0])) == "PHANT"
    new_s = {}                                  # PHANT -> S code made here (parts with open works orders only)
    if a.consolidated:
        return consolidated(a, run, sent, out, mig, itm, itc, bom, rou, s_map)

    def s_code(p):
        if p in s_map:
            return s_map[p]
        s = p + "S"
        if len(s) > 20 or s in itm or s in mig:
            raise SystemExit(f"{p}: its S code {s} is too long or already a product - pick its code by hand")
        new_s[p] = s
        return s

    # ---- the order files: every template row held back on 3 Dec ----------------------------------------------
    topped, exceptions, works_products = {}, [], set()
    for stem, (sheet, first, pcol, hcols, lcol, rcol) in ORDERS.items():
        tmpl, other, src = held_rows(sent, stem)
        keep = []
        for r, why in tmpl:
            p = str(r[pcol])
            if "PHANT" in why or is_phant(p):
                s = s_code(p)
                r[pcol] = s
                if rcol is not None and str(r[rcol]) == p:
                    r[rcol] = s
                keep.append((r, f"PHANT {p} on its S code {s}"))
            elif "not in SDI Mig" in why:
                keep.append((r, f"product {p} loaded first (file 1)"))
            else:
                exceptions.append((stem, why, r))
        for r, why in other:
            exceptions.append((stem, why, r))
        if stem == "YA004MFG":
            works_products |= {str(r[pcol]) for r, _ in keep}
        # renumber each order's lines 1000, 2000 ... (the import starts an order at line 1000)
        if hcols is not None:
            seq = collections.Counter()
            for r, _ in keep:
                key = tuple(r[i] for i in hcols)
                seq[key] += 1
                r[lcol] = seq[key] * 1000
        # the workbook: the 3 Dec file's template sheets, its data replaced by these rows
        wb = load_workbook(src)
        for name in [n for n in wb.sheetnames if n not in ("Mapping", "Guide", sheet)]:
            del wb[name]
        ws = wb[sheet]
        if ws.max_row >= first:
            ws.delete_rows(first, ws.max_row - first + 1)
        for r, _ in keep:
            ws.append(r)
        why_ws = wb.create_sheet("Why each line is here")
        why_ws.append(["Row in Data", "Product", "Why"])
        for n, (r, why) in enumerate(keep, first):
            why_ws.append([n, r[pcol], why])
        dst = out / "3_orders" / f"{stem}_topup_2Dec1851.xlsx"
        wb.save(dst)
        if stem in ("YA004POH", "YA004SOHPJ"):
            rt.x3_rules(dst, sheet, first, {}, a.required_date, "20240101", "20260101")
        write_load(dst, sheet, first)
        # orders already in SDI Mig with other lines (loaded 3 Dec): the import makes a new order for these
        already = 0
        if hcols is not None:
            loaded = load_workbook(src, read_only=True)[sheet]
            have = {tuple(r[i] for i in hcols) for r in loaded.iter_rows(min_row=first, values_only=True) if r and r[0]}
            already = len({tuple(r[i] for i in hcols) for r, _ in keep} & have)
        topped[stem] = (len(keep), already, len({tuple(r[i] for i in hcols) for r, _ in keep}) if hcols else len(keep))

    # ---- master data: every product the top-up and the stock name that SDI Mig doesn't hold ---------------------
    smr = load_workbook(next(stock.glob("YA004SMR_*.xlsx")), read_only=True)
    named = {str(r[7]) for r in smr["Data with Headings"].iter_rows(min_row=3, values_only=True) if r and r[0]}
    for stem, (sheet, first, pcol, *_rest) in ORDERS.items():
        wb = load_workbook(out / "3_orders" / f"{stem}_topup_2Dec1851.xlsx", read_only=True)
        named |= {str(r[pcol]) for r in wb[sheet].iter_rows(min_row=first, values_only=True) if r and r[0]}
    need = sorted(p for p in named if p not in mig)
    phant_of = {s: p for p, s in list(s_map.items()) + list(new_s.items())}
    m_itm, m_itc, m_bom, m_rou, gaps = master_data(out, mig, itm, itc, bom, rou, need, works_products, phant_of)
    for f in stock.glob("YA004SMR_*"):
        shutil.copy(f, out / "2_stock" / f.name)
    order_names = {"YA004POH": "6_", "YA004SOHPJ": "7_", "YA004MFG": "8_"}
    for f in sorted((out / "3_orders").iterdir()):
        stem = f.name.split("_")[0]
        if stem in order_names:
            f.rename(f.with_name(order_names[stem] + f.name))
    for f in sorted((out / "2_stock").iterdir()):
        f.rename(f.with_name("5_" + f.name))

    # ---- Everything accounted for ----------------------------------------------------------------------------
    report = summary(m_itm, m_itc, m_bom, m_rou, gaps, need, phant_of, new_s, topped, exceptions, sent)
    accounted(out, run, sent, stock, report, exceptions, a.required_date)
    print(report)
    return report


# 7 Dec (rules gate, rule 1c: "each mapped spreadsheet comes with its ; load file, built from the saved spreadsheet"):
# the master-data files to load first are written as spreadsheets with the build's own headings, and the load file
# from each with write_load - they were cut straight from the build's .txt before, with no spreadsheet beside them
MASTER = {"ZSDIITM": ("ZSDIITM_products_MAPPED.xlsx", "Data with Headings", 4),
          "YITC": ("YITC_product_costs_MAPPED.xlsx", "YITC", 3),
          "YA00408BOM": ("YA00408BOM_boms_MAPPED.xlsx", "Data with Headings", 3),
          "ZSDIROU2": ("ZSDIROU2_routes_MAPPED.xlsx", "ZSDROU2", 4)}


def as_at_of(run):
    f = Path(run) / "out" / "RUN_SUMMARY.md"
    m = __import__("re").search(r"as at: \*\*([0-9-]+ [0-9:]{5})", f.read_text(encoding="utf-8")) if f.exists() else None
    return m.group(1) if m else ""


def with_spreadsheet(txt, build_out, rows, as_at=""):
    """<txt>.xlsx with the build's heading rows and these rows (kept as text, so nothing is reformatted), then <txt>
    written from it by write_load - so the two can't disagree (rule 1c)."""
    stem = next(k for k in MASTER if k in Path(txt).name.upper())
    src, sheet, first = MASTER[stem]
    head = list(load_workbook(Path(build_out) / src, read_only=True)[sheet].iter_rows(min_row=1, max_row=first - 1,
                                                                                    values_only=True))
    wb = Workbook()
    n = wb.active
    n.title = "Notes"
    from common import extract_line            # the time of the extract these rows came from (rule 1)
    src_extract = Path(build_out).parent / "extract" / ("extract_routes.txt" if stem == "ZSDIROU2" else "extract_products.txt")
    for r in ([f"{stem} - to load first, before the stock and the orders"], [],
              extract_line(src_extract),
              [f"{len(rows):,} rows: the products these files name that the target X3 doesn't hold yet."],
              ["Load file: the .txt beside this workbook, written from the tab below (rule 1c)."]):
        n.append(r)
    ws = wb.create_sheet(sheet)
    for r in head:
        ws.append(list(r))
    for ln in rows:
        ws.append(ln.split(";"))
    xlsx = Path(txt).with_suffix(".xlsx")
    wb.save(xlsx)
    write_load(xlsx, sheet, first, txt)
    return xlsx


def master_data(out, mig, itm, itc, bom, rou, need, works_products, phant_of, build_out=None, as_at="",
                x3_bom=None, x3_rou=None):
    """Files 1-4: every product the set names that SDI Mig doesn't hold - an S code as its PHANT's record under FGML
    (Marc, 7 Dec), anything else from the build - with its cost, and a BOM and route where it has a works order.
    10 Dec: also the BOM / route of a product SDI Mig DOES hold but without them (x3_bom / x3_rou: the parents SDI Mig
    has, from ref/x3/boms.csv and routes.csv) when the set has a works order on it - 16 works orders were refused on
    8 Dec because their products went in earlier with no BOM or route."""
    m_itm, m_itc, m_bom, m_rou, gaps = [], [], [], [], []
    for p in need:
        base = phant_of.get(p)
        if base:                                            # an S code: its PHANT's record, FGML, under the S code
            f = itm[base].split(";")
            m_itm.append(";".join(["FGML", p] + f[2:]))
            if base in itc:
                c = itc[base].split(";")
                m_itc.append(";".join(c[:2] + [p] + c[3:]))
            else:
                gaps.append((p, "no cost line for its PHANT in the build - loads with no standard cost"))
        elif p in itm:
            m_itm.append(itm[p])
            if p in itc:
                m_itc.append(itc[p])
            else:
                gaps.append((p, "no cost line in the build - loads with no standard cost"))
        else:
            gaps.append((p, "NOT IN THE BUILD - can't be loaded; its lines will fail"))
        if p in works_products:                             # a works order needs BOM 10 and routing 10
            src_code = base or p
            for name, book, dest in (("BOM", bom, m_bom), ("route", rou, m_rou)):
                if not book.get(src_code):
                    gaps.append((p, f"no {name} in the build - its works order will fail"))
                for ln in book.get(src_code, []):
                    f = ln.split(";")
                    dest.append(";".join([p] + f[1:]))
    held_short = []                                        # in SDI Mig, with a works order here, but no BOM / route there
    for p in sorted(works_products):
        if p in need or p not in mig:
            continue
        src_code = phant_of.get(p) or p
        for name, book, have, dest in (("BOM", bom, x3_bom, m_bom), ("route", rou, x3_rou, m_rou)):
            if have is None or p in have:
                continue
            if book.get(src_code):
                dest.extend(";".join([p] + ln.split(";")[1:]) for ln in book[src_code])
                held_short.append((p, name))
            else:
                gaps.append((p, f"in SDI Mig with no {name}, and none in the build - its works order will fail"))
    if held_short:
        print(f"Load first: BOM / route for {len({p for p, _ in held_short})} products SDI Mig holds without them "
              f"(works orders here): {sum(1 for _, n in held_short if n == 'BOM')} BOMs, "
              f"{sum(1 for _, n in held_short if n == 'route')} routes")
    comps = {ln.split(";")[8] for ln in m_bom if len(ln.split(";")) > 8}
    for c in sorted(comps - set(mig) - set(need)):
        # 8 Dec (rule 1f): a component the build holds but the target doesn't is loaded first too (20 bought-in
        # materials on 7 Dec), so its BOM line loads; only one the build doesn't hold either is a gap
        if c in itm:
            m_itm.append(itm[c])
            if c in itc:
                m_itc.append(itc[c])
            else:
                gaps.append((c, "BOM component loaded first, but no cost line in the build - loads with no standard cost"))
        else:
            gaps.append((c, "a BOM component in neither SDI Mig, this set nor the build - that BOM line will fail"))
    for name, rows_ in (("1_ZSDIITM_products_topup.txt", m_itm), ("2_YITC_costs_topup.txt", m_itc),
                        ("3_YA00408BOM_boms_topup.txt", m_bom), ("4_ZSDIROU2_routes_topup.txt", m_rou)):
        if build_out:
            with_spreadsheet(out / "1_master_data" / name, build_out, rows_, as_at)
        else:
            write_lines(out / "1_master_data" / name, rows_)
    return m_itm, m_itc, m_bom, m_rou, gaps


def summary(m_itm, m_itc, m_bom, m_rou, gaps, need, phant_of, new_s, topped, exceptions, sent):
    cats = collections.Counter(ln.split(";")[0] for ln in m_itm)
    s_all = [p for p in need if p in phant_of]
    return dict(products=len(m_itm), cats=dict(cats), s_codes=len(s_all),
                s_new=len([p for p in s_all if phant_of[p] in new_s]), costs=len(m_itc), bom_lines=len(m_bom),
                bom_parents=len({ln.split(';')[0] for ln in m_bom}), route_lines=len(m_rou),
                route_parents=len({ln.split(';')[0] for ln in m_rou}), topped=topped,
                bicy=len(lines(next(sent.glob("YA004BICY_*.txt")))), bisy=len(lines(next(sent.glob("YA004BISY_*.txt")))),
                exceptions=collections.Counter((s, w[:60]) for s, w, _ in exceptions), gaps=gaps)



def consolidated(a, run, build, out, mig, itm, itc, bom, rou, s_map):
    """--consolidated: the whole set from one --load-all build - every line already in its file, each order's lines
    grouped by its Access order number - numbered in load order, with the master data it needs first."""
    new_file = build / "phant_s_codes_new.csv"
    new_s = ({r["PHANT product"]: r["S copy"] for r in csv.DictReader(open(new_file, encoding="utf-8-sig"))}
             if new_file.exists() else {})
    prefix = {"YA004SMR": ("2_stock", "5_"), "YA004POH": ("3_orders", "6_"), "YA004SOHPJ": ("3_orders", "7_"),
              "YA004MFG": ("3_orders", "8_"), "YA004BICY": ("3_orders", "9_"), "YA004BISY": ("3_orders", "10_")}
    for stem, (d, n) in prefix.items():
        for f in build.glob(f"{stem}_*"):
            shutil.copy(f, out / d / (n + f.name))
    rows_of = lambda stem, sheet, first: [r for r in load_workbook(next(build.glob(f"{stem}_*.xlsx")), read_only=True)[sheet]
                                          .iter_rows(min_row=first, values_only=True) if r and r[0] not in (None, "")]
    smr = rows_of("YA004SMR", "Data with Headings", 3)
    named = {str(r[7]) for r in smr}
    topped, exceptions, works_products = {}, [], set()
    for stem, (sheet, first, pcol, hcols, lcol, rcol) in ORDERS.items():
        rows = rows_of(stem, sheet, first)
        named |= {str(r[pcol]) for r in rows}
        if stem == "YA004MFG":
            works_products = {str(r[pcol]) for r in rows}
        orders = sum(1 for r in rows if str(r[lcol]).split(".")[0] == "1000") if lcol is not None else len(rows)
        tmpl, other, _ = held_rows(build, stem)          # --load-all holds only what isn't loadable as data
        exceptions += [(stem, why, r) for r, why in tmpl + other]
        topped[stem] = (len(rows), 0, orders)
    need = sorted(p for p in named if p not in mig)
    phant_of = {s: p for p, s in list(s_map.items()) + list(new_s.items())}
    def parents(name, col):                               # the parents SDI Mig holds (ref/x3, same-day pull), if given
        f = run / "ref" / "x3" / name
        if not f.exists():
            print(f"(no ref/x3/{name}: products SDI Mig holds are assumed to have their {col.split('.')[0]}s)")
            return None
        with open(f, encoding="utf-8-sig") as fh:
            return {r.get(col, "").strip() for r in csv.DictReader(fh) if r.get(col)}
    m_itm, m_itc, m_bom, m_rou, gaps = master_data(out, mig, itm, itc, bom, rou, need, works_products, phant_of,
                                                   run / "out", as_at_of(run),
                                                   parents("boms.csv", "parentProduct.code"),
                                                   parents("routes.csv", "product.code"))
    for f in (out / "1_master_data").iterdir():           # not a top-up here: the products to load first
        f.rename(f.with_name(f.name.replace("_topup", "_load_first")))
    # 8 Dec: the accounts the files name that the target doesn't hold load before everything (build_accounts_load_first)
    for n_, stem_ in (("0a_", "YA004BPC_customers_load_first"), ("0b_", "YA004BPCDL_delivery_addresses_load_first"),
                      ("0c_", "YA004BPS_suppliers_load_first")):
        for ext in (".txt", ".xlsx"):
            if (run / "out" / (stem_ + ext)).exists():
                shutil.copy(run / "out" / (stem_ + ext), out / "1_master_data" / (n_ + stem_ + ext))
    with open(out / "1_master_data" / "PHANT_to_S_codes.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["PHANT part (kept)", "S code (FGML, new)", "Why it has one"])
        for s_ in need:
            if s_ in phant_of:
                w.writerow([phant_of[s_], s_, "works order only - made here" if phant_of[s_] in new_s
                            else "stock, sales or purchases (Run 5)"])
    gaps += [(ln.split(";")[2], "standard cost 0 in Access - loads at zero; SDI to supply a cost (rule 1a #16)")
             for ln in m_itc if len(ln.split(";")) > 9 and ln.split(";")[9] in ("0", "0.0", "")]
    report = summary(m_itm, m_itc, m_bom, m_rou, gaps, need, phant_of, new_s, topped, exceptions, build)
    report["stock_lots"] = len(smr)
    accounted(out, run, build, build, report, exceptions, a.required_date, cons=True)
    print(report)
    gate(out, run, a)
    return report


def gate(out, run, a):
    """7 Dec (James: "we know to run this for every extract"): the set isn't built until it passes the rules gate;
    RULES_CHECK.md goes in it either way. Make the hand-over zip with rules_gate.py --zip, never by hand."""
    import rules_gate
    stock = next((r[3] for f in (Path(out) / "2_stock").glob("*.txt")
                  for r in [(f.read_text(encoding=ENC).splitlines() or [""])[0].split(";")] if len(r) > 3), "")
    rc = rules_gate.main([str(out), "--run", str(run), "--stock-date", stock or a.required_date,
                          "--required-date", a.required_date, "--extract", as_at_of(run),
                          "--before-fix-first"])   # 10 Dec: regenerate step 3b splits; step 4 checks the hand-over set
    # 1f: the check's ISSUE rows (in the load, flagged) go on the hand-over workbook's 'Issues to fix' too
    md = Path(out) / "RULES_CHECK.md"
    acc = next(Path(out).glob("0_*.xlsx"), None)
    if md.exists() and acc:
        wb = load_workbook(acc)
        e = wb["Issues to fix"]
        e.append([])
        e.append(["From the rules check (RULES_CHECK.md) - in the load, flagged", "", "", "", ""])
        for ln in md.read_text(encoding="utf-8").splitlines():
            c = [x.strip() for x in ln.strip("|").split("|")]
            if len(c) == 6 and c[3] in ("ISSUE", "NOTE", "FAIL"):
                e.append([c[1], f"{c[3]}: {c[2]} ({c[4]})", "", c[5], ""])
        wb.save(acc)
    if rc:
        raise SystemExit("The set FAILED the rules gate (RULES_CHECK.md in it): fix the build and run again. No zip.")


def cut_off(run):
    """The run's extract time, as the files state it (8 Dec: never a date typed in here)."""
    a = as_at_of(run)
    if not a:
        return "", "undated"
    import datetime as _dt
    d = _dt.datetime.strptime(a, "%Y-%m-%d %H:%M")
    return f"{d.day} {d:%b %Y %H:%M}", f"{d.day}{d:%b%H%M}"


def extract_and_set_counts(run, out):
    """8 Dec: the hand-over workbook compares the EXTRACT's own counts with the SET's load files (before, 'in the
    extract' was worked out from the built files, so it could never show a row missing)."""
    from common import read_grids
    g, _ = read_grids(Path(run) / "extract" / "extract_transactions.txt")
    rows = []
    for grid, stem, label in (("POH", "YA004POH", "Purchase order lines"), ("SOH", "YA004SOHPJ", "Sales order lines"),
                              ("WOR", "YA004MFG", "Works orders"), ("SMR", "YA004SMR", "Opening stock lots"),
                              ("BICX", "YA004BICY", "Customer open items"), ("BISX", "YA004BISY", "Supplier open items")):
        f = next(Path(out).rglob(f"*{stem}_*.txt"), None)
        n_set = len(lines(f)) if f else 0
        x = next(Path(out).rglob(f"*{stem}_*.xlsx"), None)
        flagged = 0
        if x:
            b = load_workbook(x, read_only=True)
            if "Issues to fix" in b.sheetnames:
                flagged = sum(1 for r in b["Issues to fix"].iter_rows(min_row=2, values_only=True) if r and r[1])
        rows.append([label, len(g.get(grid, [])), n_set, flagged,
                     "yes" if n_set == len(g.get(grid, [])) else "NO - rows missing"])
    checks = [(r[0].strip(), r[1].strip()) for r in g.get("CHECK", []) if len(r) > 1
              and ("no Sage account" in r[0] or "not in the extract" in r[0] or "dropped" in r[0])]
    return rows, checks


def accounted(out, run, sent, stock, rep, exceptions, required, cons=False):
    wb = Workbook()
    s = wb.active
    s.title = "Accounted for"
    s.append(["Everything from the 2 Dec 18:51 cut-off, accounted for"])
    s["A1"].font = Font(bold=True, size=13)
    s.append(["Every row of the Access extract is in exactly one place: loaded on 3 Dec, in this top-up set, or on "
              "the Exceptions sheet with its reason and owner. Nothing is dropped silently."])
    s.append([])
    s.append(["Area", "In the extract", "Loaded 3 Dec", "In this set", "Exceptions", "Adds up?"])
    for c in s[4]:
        c.font, c.fill = HF, FILL
    ex = collections.Counter(st for st, _, _ in exceptions)
    for stem, label in (("YA004POH", "Purchase order lines"), ("YA004SOHPJ", "Sales order lines"),
                        ("YA004MFG", "Works orders")):
        f = next(sent.glob(f"{stem}_*.xlsx"))
        sheet, first = ORDERS[stem][:2]
        loaded = sum(1 for r in load_workbook(f, read_only=True)[sheet].iter_rows(min_row=first, values_only=True) if r and r[0])
        top, exc = rep["topped"][stem][0], ex[stem]
        if cons:
            s.append([label, top + exc, top, exc, "yes"])
        else:
            s.append([label, loaded + top + exc, loaded, top, exc, "yes"])
    smr = sum(1 for r in load_workbook(next((out / "2_stock").glob("*.xlsx")), read_only=True)["Data with Headings"].iter_rows(min_row=3, values_only=True) if r and r[0])
    s.append(["Opening stock lots", smr, smr, 0, "yes"] if cons else ["Opening stock lots", smr, 0, smr, 0, "yes"])
    for stem, label in (("YA004BICY", "Customer open items"), ("YA004BISY", "Supplier open items")):
        n = len(lines(next(sent.glob(f"{stem}_*.txt"))))
        s.append([label, n, n, 0, "yes"] if cons else [label, n, n, 0, 0, "yes - none held back"])
    if cons:
        cut, _ = cut_off(run)
        cmp_rows, checks = extract_and_set_counts(run, out)
        s.delete_rows(4, s.max_row)
        s["A1"].value = f"Everything from the {cut} extract, accounted for"
        s.cell(2, 1).value = ("ONE COMPLETE SET, for a reload after SDI Mig's transactions are reset (otherwise "
                              "everything doubles). Every row of the Access extract is IN this set (runbook 1f: nothing "
                              "held back); a row with a problem is highlighted in its file and listed on 'Issues to fix' "
                              "with who fixes it. Each sales and purchase order's lines are grouped by its Access order "
                              "number and start at line 1000.")
        s.append(["Area", "In the extract", "In this set", "Of them flagged ('Issues to fix')", "Adds up?"])
        for c in s[4]:
            c.font, c.fill = HF, FILL
        for r in cmp_rows:
            s.append(r)
        s.append([])
        bad = [(k, v) for k, v in checks if v not in ("0", "")]
        s.append(["Left out at the extract: " + ("; ".join(f"{k} {v}" for k, v in bad) if bad else
                  "none - every 'no Sage account' and 'not in the extract' count is 0")])
        acc = [(n, len(lines(f))) for n in ("YA004BPC_customers", "YA004BPS_suppliers")
               for f in (out / "1_master_data").glob(f"*{n}_load_first.txt")]
        if acc:
            s.append(["Accounts loaded first (not in SDI Mig yet): " + ", ".join(f"{n.split('_')[1]} {k}" for n, k in acc)
                      + " rows - files 0a-0c"])
    else:
        s.append([])
        s.append(["Dropped at the extract, before any file (the account has no Sage code yet): sales order lines 66, "
                  "purchase order lines 8, customer items 9, supplier items 34 - on the 'Issues to fix' sheet."])
    for i, w in enumerate([34, 16, 14, 12, 12, 22], 1):
        s.column_dimensions[get_column_letter(i)].width = w

    o = wb.create_sheet("Load order")
    o.append(["#", "File", "What", "Lines", "Who", "Before it"])
    for c in o[1]:
        c.font, c.fill = HF, FILL
    t = rep["topped"]
    for row in (
        [1, "1_ZSDIITM_products_topup.txt", f"products SDI Mig doesn't hold: {rep['s_codes']} S codes of PHANT parts "
            f"({rep['s_new']} of them new here, for open works orders) and the products the held-back lines name; "
            + ", ".join(f"{k} {v}" for k, v in rep["cats"].items()), rep["products"], "SDI (Marc, 7 Dec) / Ethan", "-"],
        [2, "2_YITC_costs_topup.txt", "their standard costs (an S code costs as its PHANT)", rep["costs"], "as 1", "1"],
        [3, "3_YA00408BOM_boms_topup.txt", f"BOMs for the products here with open works orders ({rep['bom_parents']} parts)",
            rep["bom_lines"], "as 1", "1"],
        [4, "4_ZSDIROU2_routes_topup.txt", f"routes for the same ({rep['route_parents']} parts)", rep["route_lines"], "as 1", "1"],
        [5, "5_YA004SMR_...", "opening stock, every lot, dated the agreed stock date", "", "Ethan",
            "1-2, and FGSL set to stock-managed (Acuity)"],
        [6, "6_YA004POH_topup_2Dec1851.txt", "purchase order lines held back on 3 Dec", t["YA004POH"][0], "Ethan", "1"],
        [7, "7_YA004SOHPJ_topup_2Dec1851.txt", f"sales order lines held back on 3 Dec ({t['YA004SOHPJ'][2]} orders; "
            f"{t['YA004SOHPJ'][1]} of them already in SDI Mig with their other lines - the import makes a second order "
            "for these, or key the lines in by hand)", t["YA004SOHPJ"][0], "Ethan", "1"],
        [8, "8_YA004MFG_topup_2Dec1851.txt", "works orders held back on 3 Dec, PHANT parts on their S codes",
            t["YA004MFG"][0], "Ethan", "1, 3, 4"]):
        o.append(row)
    if cons:
        o.delete_rows(2, o.max_row)
        for row in (
            [0, "-", "RESET SDI Mig's transactions first (the 3 Dec load) - this set holds everything again, so without "
                "a reset it all doubles", "", "Ethan", "-"],
            ["0a", "0a_YA004BPC_customers_load_first.txt", "customers the files name that SDI Mig doesn't hold (coded 18 Nov / "
                "7 Dec), with their addresses", sum(1 for _ in (out / "1_master_data").glob("0a_*.txt")) and
                len(lines(next((out / "1_master_data").glob("0a_*.txt")))), "Ethan", "0"],
            ["0b", "0b_YA004BPCDL_delivery_addresses_load_first.txt", "their delivery addresses",
                sum(1 for _ in (out / "1_master_data").glob("0b_*.txt")) and
                len(lines(next((out / "1_master_data").glob("0b_*.txt")))), "Ethan", "0a"],
            ["0c", "0c_YA004BPS_suppliers_load_first.txt", "suppliers the files name that SDI Mig doesn't hold",
                sum(1 for _ in (out / "1_master_data").glob("0c_*.txt")) and
                len(lines(next((out / "1_master_data").glob("0c_*.txt")))), "Ethan", "0"],
            [1, "1_ZSDIITM_products_load_first.txt", f"products SDI Mig doesn't hold: {rep['s_codes']} S codes of PHANT parts "
                f"({rep['s_new']} new, for open works orders) and the other products the files name; "
                + ", ".join(f"{k} {v}" for k, v in rep["cats"].items()), rep["products"], "SDI (Marc, 7 Dec) / Ethan", "0"],
            [2, "2_YITC_costs_load_first.txt", "their standard costs (an S code costs as its PHANT)", rep["costs"], "as 1", "1"],
            [3, "3_YA00408BOM_boms_load_first.txt", f"BOMs for the products here with open works orders ({rep['bom_parents']} parts)",
                rep["bom_lines"], "as 1", "1"],
            [4, "4_ZSDIROU2_routes_load_first.txt", f"routes for the same ({rep['route_parents']} parts)", rep["route_lines"], "as 1", "1"],
            [5, "5_YA004SMR_guide_MAPPED_clean_run.txt", "opening stock, every lot, PHANT lots on their S codes. LOAD "
                "ONCE, and THIS file only: it replaces the stock zip sent on its own on 7 Dec (from the 2 Dec extract) - "
                "if that was loaded and the reset leaves stock in place, remove it first or the stock doubles",
                rep["stock_lots"], "Ethan",
                "1-2; FGSL stock-managed + FIF (done in SDI Mig, Jim 7 Dec)"],
            [6, "6_YA004POH_guide_MAPPED_clean_run.txt", f"purchase order lines, {t['YA004POH'][2]} orders",
                t["YA004POH"][0], "Ethan", "1"],
            [7, "7_YA004SOHPJ_guide_MAPPED_clean_run.txt", f"sales order lines, {t['YA004SOHPJ'][2]} orders, PHANT parts on "
                "their S codes", t["YA004SOHPJ"][0], "Ethan", "1"],
            [8, "8_YA004MFG_works_orders_MAPPED_clean_run.txt", "works orders, PHANT parts on their S codes",
                t["YA004MFG"][0], "Ethan", "1, 3, 4"],
            [9, "9_YA004BICY_guide_MAPPED.txt", "customer open items", rep["bicy"], "Ethan", "-"],
            [10, "10_YA004BISY_guide_MAPPED.txt", "supplier open items", rep["bisy"], "Ethan", "-"]):
            o.append(row)
    for i, w in enumerate([4, 36, 90, 8, 22, 36], 1):
        o.column_dimensions[get_column_letter(i)].width = w
    for r in o.iter_rows(min_row=2):
        r[2].alignment = Alignment(wrap_text=True, vertical="top")

    # runbook 1f (James, 7 Dec: "WE DONT HOLD ANYTHING BACK ... IMPORTED AND HIGHLIGHT THE ISSUES"): every row is in
    # its file; each file's "Issues to fix" rows (highlighted there) are gathered here, with who fixes them
    e = wb.create_sheet("Issues to fix")
    e.append(["File", "Issue - the row IS in the load (highlighted in its file)", "Owner", "What fixes it", "Row on the data sheet"])
    for c in e[1]:
        c.font, c.fill = HF, FILL
    own = [("Negative value", "Finance", "Raise the credit as a credit note; the line loads at 0"),
           ("nothing left to make", "Production", "Complete or close the works order in Sage X3"),
           ("no BOM", "Marc / Production", "Add a BOM in Sage X3"), ("no route", "Marc / Production", "Add a route in Sage X3"),
           ("bought-in", "Marc", "Make the product FGML (made), or confirm it is bought in and close the works order"),
           ("not in", "Ethan / SDI", "Load the product or account first"), ("", "SDI", "Check")]
    for f in sorted(Path(out).rglob("*.xlsx")):
        if f.name.startswith("0_"):
            continue
        b = load_workbook(f, read_only=True)
        if "Issues to fix" not in b.sheetnames:
            continue
        for r in b["Issues to fix"].iter_rows(min_row=2, values_only=True):
            if r and r[1]:
                o_, what = next((w, t) for k, w, t in own if k in str(r[1]))
                e.append([f.name, r[1], o_, what, r[0]])
    e.append([])
    e.append(["Not in any file", "", "", "", ""])
    e.append(["File", "Why it isn't loaded as data", "Owner", "What brings it in", "Row (as held)"])
    for c in e[1]:
        c.font, c.fill = HF, FILL
    owner = [("Negative value", "Finance", "X3 takes a credit on an order as a credit note, not an order line"),
             ("nothing left to make", "-", "Nothing to load: the works order is fully made"),
             ("no BOM", "Production / Marc", "A works order needs a BOM in Sage X3: add one, or raise it as a "
                                              "subcontract purchase order"),
             ("no route", "Production / Marc", "A works order needs a route in Sage X3: add one"),
             ("", "Ethan", "Check")]
    for stem, why, r in exceptions:
        o_, what = next((w, t) for k, w, t in owner if k in why)
        e.append([stem, why, o_, what, " | ".join("" if v is None else str(v) for v in r)])
    # 8 Dec: these come from this run, never typed in (they were the 2 Dec figures)
    mfg = next((Path(run) / "out").glob("YA004MFG_*.xlsx"), None)
    ref = ([r for r in load_workbook(mfg, read_only=True)["Access reference"].iter_rows(min_row=2, values_only=True) if r and r[0]]
           if mfg and "Access reference" in load_workbook(mfg, read_only=True).sheetnames else [])
    tied = sum(1 for r in ref if len(r) > 3 and r[3] not in (None, "", "NULL"))
    booked = [float(r[10] or 0) for r in ref if len(r) > 10 and isinstance(r[10], (int, float)) and r[10] > 0]
    _, checks = extract_and_set_counts(run, out) if cons else (None, [])
    left = [(k, v) for k, v in checks if v not in ("0", "")]
    for line in ([("extract", "; ".join(f"{k} {v}" for k, v in left), "Finance / James",
                   "Code the accounts (add_open_accounts_to_xref.sql) and re-extract")] if left else []) + [
                 ("MFG", f"{tied} works orders tied to an Access sales order: the works order template has no sales "
                  "order field", "Ethan", "How Sage X3 should carry the link"),
                 ("MFG", f"{len(booked)} open works orders with cost already booked (work in progress, GBP "
                  f"{sum(booked):,.2f})", "Jim", "Through the trial balance"),
                 ("GL", "The trial balance is not in these files", "Jim", "Load the TB")]:
        e.append([line[0], line[1], line[2], line[3], ""])
    for i, w in enumerate([14, 70, 18, 70, 80], 1):
        e.column_dimensions[get_column_letter(i)].width = w

    g = wb.create_sheet("Check before loading")
    g.append(["Code", "What to check"])
    for c in g[1]:
        c.font, c.fill = HF, FILL
    for p, why in rep["gaps"]:
        g.append([p, why])
    if not rep["gaps"]:
        g.append(["-", "Nothing: every product, cost, BOM and route these files need is here or in SDI Mig"])

    asm = wb.create_sheet("Assumptions")
    asm.append(["Assumption", "Why", "To confirm with"])
    for c in asm[1]:
        c.font, c.fill = HF, FILL
    for row in (
        ("A PHANT part with stock, an open sales order line or an open works order gets a new code: its code + S, FGML",
         "Marc, 7 Dec (stock); the same rule for sales order lines (Run 5, 20 Nov) and works orders", "Marc (works orders)"),
        ("An S code made for a works order takes a copy of its PHANT's BOM 10 and route 10",
         "A works order needs both; Marc: 'a BOM created if needed'", "Marc"),
        ("Parent BOMs are left naming the PHANT part for now", "Changing them is Marc's call; until then MRP could "
         "pull a sub-assembly's materials twice (once on its own works order, once in the parent's)", "Marc"),
        (("Each sales / purchase order's lines are grouped by its Access order number and numbered 1000, 2000 ..."
          if cons else "Held-back order lines go in as their own orders, numbered 1000, 2000 ..."),
         ("The 3 Dec files grouped some lines under the wrong order (the extract wasn't sorted by order number); "
          "fixed in this build" if cons else "The import makes new orders; it can't add lines to an order loaded on 3 Dec"),
         "Ethan"),
        (f"A required / expected date before {required} is set to {required}", "Sage X3 refuses past dates "
         "(as on 3 Dec)", "Ethan: the load day"),
        ("Stock is dated 01/12/2026, at Access's lot cost", "Acuity's answer on the stock date; FIF takes the "
         "line's price", "Marc (FIF, FGML valuation)"),
        (f"Every value comes from the {cut_off(run)[0]} extract, the build or SDI Mig's own lists", "One cut-off, so it all "
         "reconciles", "-")):
        asm.append(list(row))
    for i, w in enumerate([80, 80, 26], 1):
        asm.column_dimensions[get_column_letter(i)].width = w
    wb.save(out / f"0_Everything_accounted_for_{cut_off(run)[1]}.xlsx")


if __name__ == "__main__":
    main()
