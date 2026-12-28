"""Customer-owned products: amend Acuity's go-live master data files, as Marc asked (17 Dec, SCRUM-427).

Marc (17 Dec 13:45): "use these files to make any required amendments for customer-owned products. For each file you
amend, please add a suffix to the filename ... column structure, data separators and record separators unchanged."
Rule (Simon / Marc, 17 Dec): every customer-owned product that exists today is FGSL, not standard-costed, with no BOM
and no route; its cost is 0.

This is a rule run by a script, not a hand edit (rule 1g): same inputs, same files, every time.

What it changes - nothing else, byte for byte:
  ZSDIITM.txt    the category (field 1) of each customer-owned product -> FGSL
  YA004BOMP.txt  BOM lines whose parent is customer-owned are removed (a customer-owned COMPONENT in another product's
                 BOM stays - Simon to say; listed)
  ZSDIROU2.txt   route operations of customer-owned products are removed (this file has no record separator:
                 11-field records run on, joined by ';' - kept that way)
  YITC.txt       Material Cost and Material Cost Level (fields 10 and 12) -> 0 on every cost line of a customer-owned product
The other files of the set aren't touched and aren't written.

Which products: either
  --access-list customer_owned_parts.txt  the output of sql/customer_owned_parts.sql (every Access part with Type CO,
                CO MTC or CO GM) + --extract extract_products.txt (any run's), to turn each Access code into its Sage X3
                code exactly as the build does (common.product_codes); or
  --codes file.csv  Sage X3 codes, one per line (first column), e.g. Simon's in-stock list.
A code missing from the product file is tried with an S on the end (a PHANT's S copy holds its stock in our build;
Acuity's file has the S copy as the product).

Defaults that go in now (James, 17 Dec: "Not Monday. It goes in now." - production's answers can still change them):
  --clear-down   placeholder routes ('route / BOM to clear down' - Access's one-operation route so a works order can be
                 cleared down) STAY, because Sage X3 refuses a works order on a product with no route; their set-up goes
                 to 0 and run time to 0.0001 (as most already are) so they add no labour to a standard
  --our-costs F  our YITC (.txt): a clear-down product whose cost in Acuity's YITC is over 5x (and £50 above) ours,
                 and ours is above 0, takes ours - the placeholder time, not the part, made that cost (e.g. 99,999.999
                 minutes on one operation)
  --add-products F  our ZSDIITM (.txt): products the set uses - route, BOM parent or component, cost line - that its
                 product file doesn't hold are written to ZSDIITM_ADD<suffix>.txt from our build (customer-owned ones as
                 FGSL); any we don't hold either are listed

Usage:
  python amend_acuity_set.py <Acuity set folder> <out folder> (--access-list F --extract F | --codes F) [--suffix _SDI_CO]
      [--clear-down] [--our-costs F] [--add-products F]
Writes <name><suffix>.txt for the four files and customer_owned_changes.csv / .xlsx (business data: keep out of git).
"""
import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "rebuild"))

CO_TYPES = {"CO", "CO MTC", "CO GM"}
ROU_FIELDS = 11
CLEAR_DOWN = re.compile(r"CLEAR[\s-]*DO?W?N|(ROUTE|ROUTR|BOM|ROUTING) (TO|FOR) CLEAR\b")


def read(path):
    """The file as text, byte-exact on the way back out (latin-1 maps every byte to itself)."""
    return path.read_bytes().decode("latin-1")


def write(path, text):
    path.write_bytes(text.encode("latin-1"))


def lines(text):
    """CRLF records; returns (records, ends_with_crlf)."""
    if "\r\n" not in text:
        raise SystemExit("STOP: expected CRLF records")
    end = text.endswith("\r\n")
    recs = text[:-2].split("\r\n") if end else text.split("\r\n")
    return recs, end


def join(recs, end):
    return "\r\n".join(recs) + ("\r\n" if end else "")


def from_access(list_path, extract_path):
    """{sage code: (access code, type)} from customer_owned_parts.sql + the product extract's codes."""
    from common import product_codes
    co, check = {}, []
    for ln in list_path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        f = [x.strip() for x in ln.split("\t")]
        if len(f) >= 3 and f[0] == "CO" and f[2].upper() in CO_TYPES:
            co[f[1]] = f[2].upper()
        elif len(f) >= 3 and f[0] == "CHECK" and f[1] not in ("as at", "done", "check"):
            check.append((f[1], f[2]))
    if not co:
        raise SystemExit(f"STOP: no CO rows in {list_path} - is it the whole output of sql/customer_owned_parts.sql?")
    raw = set(co)
    for ln in extract_path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        f = ln.split("\t")
        if len(f) > 1 and f[0] in ("ITEM", "MASTER") and f[1].strip():
            raw.add(f[1].strip())
    code, _shared = product_codes(sorted(raw))
    return {code[a]: (a, t) for a, t in co.items()}, check


def from_codes(path):
    out = {}
    for row in csv.reader(path.read_text(encoding="utf-8-sig").splitlines()):
        if row and row[0].strip() and row[0].strip().lower() not in ("product", "sage x3 code", "code"):
            out[row[0].strip()] = ("", row[1].strip() if len(row) > 1 else "")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("set_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--access-list")
    ap.add_argument("--extract")
    ap.add_argument("--codes")
    ap.add_argument("--suffix", default="_SDI_CO")
    ap.add_argument("--clear-down", action="store_true")
    ap.add_argument("--our-costs")
    ap.add_argument("--add-products")
    ap.add_argument("--base-label", default=None, help="21 Dec: what the base files are, for the Read me (default: Acuity's go-live master data (<folder>)); build_golive_set.py passes SDI's set built from Access")
    ap.add_argument("--x3-products", help="the target's products pull (products.csv): with --add-products, routes of "
                                          "a product held nowhere else are kept only if Sage X3 has the product")
    a = ap.parse_args(argv)
    src, out = Path(a.set_dir), Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if a.access_list:
        if not a.extract:
            raise SystemExit("STOP: --access-list needs --extract (any run's extract_products.txt) for the Sage X3 codes")
        wanted, check = from_access(Path(a.access_list), Path(a.extract))
    elif a.codes:
        wanted, check = from_codes(Path(a.codes)), []
    else:
        raise SystemExit("STOP: give --access-list (+ --extract) or --codes")

    # ---- the product file decides which codes apply ---------------------------------------------
    itm_text = read(src / "ZSDIITM.txt")
    itm, itm_end = lines(itm_text)
    cat = {r.split(";")[1]: r.split(";")[0] for r in itm}
    co, missing = {}, []
    for x, (acc, typ) in sorted(wanted.items()):
        if x in cat:
            co[x] = (acc, typ, "")
        elif x + "S" in cat:
            co[x + "S"] = (acc, typ, f"S copy of {x} (PHANT in our build)")
        else:
            missing.append((x, acc, typ))
    # 18 Dec: the rule covers every customer-owned code wherever it appears - also one that isn't in the product
    # file (a PHANT whose S copy is, or a code only the BOM / route / cost files use)
    co_rm = set(wanted) | set(co)

    changes = []                                   # (file, product, what, before, after)
    # ZSDIITM: category -> FGSL
    new = []
    for r in itm:
        f = r.split(";")
        if f[1] in co and f[0] != "FGSL":
            changes.append(("ZSDIITM", f[1], "category", f[0], "FGSL"))
            f[0] = "FGSL"
            r = ";".join(f)
        new.append(r)
    write(out / f"ZSDIITM{a.suffix}.txt", join(new, itm_end))
    already = sum(1 for x in co if cat[x] == "FGSL")

    # YA004BOMP: drop BOM lines of customer-owned parents
    bom, bom_end = lines(read(src / "YA004BOMP.txt"))
    keep, kept_comp = [], []
    for r in bom:
        f = r.split(";")
        if f[0] in co_rm:
            changes.append(("YA004BOMP", f[0], "BOM line removed", r, ""))
            continue
        if len(f) > 8 and f[8] in co_rm:
            kept_comp.append((f[0], cat.get(f[0], ""), f[8], f[9] if len(f) > 9 else ""))
        keep.append(r)
    write(out / f"YA004BOMP{a.suffix}.txt", join(keep, bom_end))

    # ZSDIROU2: 11-field records. Acuity's own export has no record separator (joined by ';'); ours has CR/LF (28 Dec,
    # Ethan). Both are read; CR/LF is always written
    rou = read(src / "ZSDIROU2.txt").replace("\r\n", ";")
    tok = rou.split(";")
    tail = []
    if len(tok) % ROU_FIELDS == 1 and tok[-1] == "":
        tail, tok = [""], tok[:-1]
    if len(tok) % ROU_FIELDS:
        raise SystemExit(f"STOP: ZSDIROU2.txt doesn't split into {ROU_FIELDS}-field records ({len(tok)} fields)")
    recs = [tok[i:i + ROU_FIELDS] for i in range(0, len(tok), ROU_FIELDS)]
    if ";".join([";".join(r) for r in recs] + tail) != rou:
        raise SystemExit("STOP: ZSDIROU2.txt doesn't re-join to itself - layout not as expected")
    kept_r, clear_down = [], set()
    for r in recs:
        if r[0] in co_rm:
            changes.append(("ZSDIROU2", r[0], "route operation removed", ";".join(r), ""))
            continue
        if not r[7].strip() and not r[8].strip() and float(r[9] or 0) == 0 and float(r[10] or 0) == 0:
            changes.append(("ZSDIROU2", r[0], "route operation removed: empty (no work centre, description or time)",
                            ";".join(r), ""))
            continue
        if CLEAR_DOWN.search(r[8].upper()):
            clear_down.add(r[0])
            if a.clear_down and (float(r[9] or 0) > 0 or float(r[10] or 0) > 0.0001):
                before = ";".join(r)
                r = r[:9] + ["0" if float(r[9] or 0) > 0 else r[9], "0.0001" if float(r[10] or 0) > 0.0001 else r[10]]
                changes.append(("ZSDIROU2", r[0], "clear-down operation: set-up 0, run 0.0001", before, ";".join(r)))
        kept_r.append(r)
    write(out / f"ZSDIROU2{a.suffix}.txt", "".join(";".join(r) + "\r\n" for r in kept_r))

    # YITC: Material Cost (10) and Material Cost Level (12) -> 0
    ours = {}
    if a.our_costs:
        for ln in read(Path(a.our_costs)).splitlines():
            f = ln.split(";")
            if len(f) > 9:
                try:
                    ours[f[2]] = float(f[9] or 0)
                except ValueError:
                    pass
    itc, itc_end = lines(read(src / "YITC.txt"))
    new = []
    for r in itc:
        f = r.split(";")
        if len(f) >= 12 and f[2] in co_rm and (f[9] != "0" or f[11] != "0"):
            changes.append(("YITC", f[2], f"cost line {f[4]} ({f[6]}-{f[7]})", f"{f[9]} / {f[11]}", "0 / 0"))
            f[9] = f[11] = "0"
            r = ";".join(f)
        elif len(f) >= 12 and f[2] in clear_down and ours.get(f[2], 0) > 0:
            v, o = float(f[9] or 0), ours[f[2]]
            if v > max(5 * o, o + 50):
                nv = f"{o:.6f}".rstrip("0").rstrip(".")
                changes.append(("YITC", f[2], f"cost line {f[4]} ({f[6]}-{f[7]}): placeholder route made it, "
                                              "takes our Access material cost", f"{f[9]} / {f[11]}", f"{nv} / {nv}"))
                f[9] = f[11] = nv
                r = ";".join(f)
        new.append(r)
    write(out / f"YITC{a.suffix}.txt", join(new, itc_end))

    # ---- products the set uses but its product file doesn't hold -> an add-on file from our build ----
    added, not_ours = [], []
    if a.add_products:
        used = {r[0] for r in kept_r} | {r.split(";")[0] for r in keep} | \
               {r.split(";")[8] for r in keep if r.count(";") > 8} | {r.split(";")[2] for r in new if r.count(";") > 9}
        missing_p = sorted(x for x in used if x and x not in cat)
        our_rows = {}
        for ln in read(Path(a.add_products)).splitlines():
            f = ln.split(";")
            if len(f) == 13 and f[1]:
                our_rows[f[1]] = f
        co_all = {x for x in wanted} | {x + "S" for x in wanted}
        for x in missing_p:
            if x in our_rows:
                f = list(our_rows[x])
                if x in co_all and f[0] != "FGSL":
                    f[0] = "FGSL"
                added.append(f)
            else:
                not_ours.append(x)
        if added:
            write(out / f"ZSDIITM_ADD{a.suffix}.txt", "\r\n".join(";".join(f) for f in added) + "\r\n")

        # Routes for a product held nowhere - not in the product file, not added, not in Sage X3 (--x3-products,
        # the target's products pull) - can't load: an old spelling of a product that is held ('/' or '_' where
        # the Sage X3 code has '-'; that product carries its own route) or a code that exists nowhere. Removed, listed.
        x3_codes = set()
        if a.x3_products:
            for row in csv.reader(read(Path(a.x3_products)).splitlines()[1:]):
                if row:
                    x3_codes.add(row[0].strip())
        held = set(cat) | {f[1] for f in added}
        key = lambda s: re.sub(r"[^A-Z0-9]", "", s.upper())
        by_key = {key(x): x for x in held}
        gone = {x for x in not_ours if x not in x3_codes}
        if gone:
            kept2 = []
            for r in kept_r:
                if r[0] in gone:
                    twin = by_key.get(key(r[0]))
                    why = f"old spelling of {twin}, which has its own route" if twin else "product exists nowhere"
                    changes.append(("ZSDIROU2", r[0], f"route operation removed: {why}", ";".join(r), ""))
                else:
                    kept2.append(r)
            kept_r = kept2
            write(out / f"ZSDIROU2{a.suffix}.txt", "".join(";".join(r) + "\r\n" for r in kept_r))
            not_ours = [x for x in not_ours if x not in gone]

    # ---- what changed, for the email and for Simon -------------------------------------------------
    n = Counter(c[0] for c in changes)
    rm_ops = [c for c in changes if c[2] == "route operation removed"]
    gone_ops = Counter(c[1] for c in changes if c[2].startswith("route operation removed:"))
    gone_why = {x: any(c[1] == x and "old spelling" in c[2] for c in changes) for x in gone_ops}
    zero_cost = [c for c in changes if c[0] == "YITC" and c[4] == "0 / 0"]
    with open(out / "customer_owned_changes.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["file", "product", "change", "before", "after"])
        w.writerows(changes)
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        wb = Workbook()
        rm = wb.active
        rm.title = "Read me"
        base_label = a.base_label or f"Acuity's go-live master data ({src.name})"
        txt = [f"Customer-owned products and placeholder routes: the rules applied to {base_label}", "",
               "Rule (Simon / Marc, 17 Dec): every customer-owned product that exists today is FGSL, not standard-costed, "
               "with no BOM and no route; its cost is 0.",
               f"Customer-owned products in the product file: {len(co)} ({already} already FGSL, "
               f"{n['ZSDIITM']} changed to FGSL).",
               f"BOM lines removed: {n['YA004BOMP']} on {len({c[1] for c in changes if c[0] == 'YA004BOMP'})} parents. "
               f"Route operations removed: {len(rm_ops)} on {len({c[1] for c in rm_ops})} products. "
               f"Cost lines set to 0: {len(zero_cost)}.",
               f"Customer-owned component kept in another product's BOM: {len(kept_comp)} line(s) - Simon to say.",
               f"Not in the product file (nothing to change): {len(missing)}.",
               f"Listed for Simon, not applied (other types starting CO or C/O): {len(check)}.",
               f"Placeholder (clear-down) routes: {len(clear_down)} products keep theirs; "
               f"{sum(1 for c in changes if c[2].startswith('clear-down'))} operations set to set-up 0 / run 0.0001."
               if a.clear_down else "Placeholder routes: unchanged.",
               f"Cost lines from a placeholder route replaced by our Access material cost: "
               f"{sum(1 for c in changes if 'placeholder route made it' in c[2])}.",
               f"Products the set uses but its product file lacks: {len(added) + len(not_ours) + len(gone_ops)} - "
               f"{len(added)} in ZSDIITM_ADD{a.suffix}.txt from our build; {len(not_ours)} only in Sage X3 (tab 'Not held': "
               f"take their rows from there); {len(gone_ops)} held nowhere, so their "
               f"{sum(gone_ops.values())} route operations are removed ({sum(1 for x in gone_ops if gone_why[x])} are an "
               "old spelling of a product that has its own route)."
               if a.add_products else "", "",
               "Files: ZSDIITM, YA004BOMP, ZSDIROU2 and YITC with the suffix " + a.suffix + "; the layout, separators "
               "and record separators are those of the Sage X3 import files Acuity loads; every other line is byte for "
               "byte as in " + base_label + "."]
        for t in txt:
            rm.append([t])
        rm["A1"].font = Font(bold=True, size=13)
        rm.column_dimensions["A"].width = 140
        for c in rm["A"]:
            c.alignment = Alignment(wrap_text=True, vertical="top")
        tabs = [("Products", ["Sage X3 code", "Access code", "Access Type", "Category before", "Category after",
                              "BOM lines removed", "Route operations removed", "Cost lines set to 0", "Note"],
                 [[x, co[x][0], co[x][1], cat[x], "FGSL",
                   sum(1 for c in changes if c[0] == "YA004BOMP" and c[1] == x),
                   sum(1 for c in changes if c[0] == "ZSDIROU2" and c[1] == x),
                   sum(1 for c in changes if c[0] == "YITC" and c[1] == x), co[x][2]] for x in sorted(co)]),
                ("Every change", ["File", "Product", "Change", "Before", "After"], [list(c) for c in changes]),
                ("Component kept", ["Parent", "Parent category", "Customer-owned component", "Quantity"], kept_comp),
                ("Not in the file", ["Sage X3 code", "Access code", "Access Type"], missing),
                ("For Simon", ["Access code", "Access Type"], check),
                ("Products added", ["Category", "Product", "Description 1", "Description 2", "Description 3"],
                 [f[:5] for f in added]),
                ("Not held", ["Product used in the set, in neither product file" + (" but in Sage X3" if a.x3_products else "")],
                 [[x] for x in not_ours])]
        H = PatternFill("solid", fgColor="F5D947")
        for name, head, rows in tabs:
            ws = wb.create_sheet(name)
            ws.append(head)
            for r in rows:
                ws.append(list(r))
            for c in ws[1]:
                c.font = Font(bold=True)
                c.fill = H
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(60, max(12, max(len(str(x.value or "")) for x in col[:200]) + 2))
        wb.save(out / "customer_owned_changes.xlsx")
    except ImportError:
        pass
    print(f"Customer-owned in the product file: {len(co)} ({already} already FGSL); changes: {dict(n)}; "
          f"component lines kept: {len(kept_comp)}; not in the file: {len(missing)}; for Simon: {len(check)}")
    print(f"Clear-down routes: {len(clear_down)} products, {sum(1 for c in changes if c[2].startswith('clear-down'))} "
          f"operations neutralised; cost lines replaced: {sum(1 for c in changes if 'placeholder route made it' in c[2])}; "
          f"products added: {len(added)}; not held: {len(not_ours)}")
    print(f"Written to {out}")


if __name__ == "__main__":
    main()
