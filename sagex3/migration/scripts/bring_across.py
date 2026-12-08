"""Bring a product across from Access, when it's needed: its product, cost, BOM and route (8 Dec).

James, 8 Dec: dormant products (no stock, no open order, nothing sold, bought or made in two years - 23,323 on 7 Dec)
are LEFT OUT of the migration; "build the bring-across-from-Access step" for the day one is needed again (a repeat
order, an estimate naming an old part). This builds that one product - with the SAME rules as the migration
(rebuild/products.py, costs, boms, routes: codes, characters, categories, PHANT, costs) - and every BOM component it
needs that Sage X3 doesn't hold, at any depth, in load order (components first, then the product).

    python bring_across.py <run folder> CODE [CODE ...] [--env uat|mig] [--x3-products <products.csv>] [--out <folder>]

    <run folder>   the latest extract's run folder (runbook section 12): extract/ and ref/ as regenerate.py takes them.
                   Only read - the build runs on a copy, so that run's files are never touched.
    CODE           Access's code (e.g. "BOP METAL 0006") or Sage X3's (BOPMETAL0006); several allowed.
    --env          the Sage X3 the folder is for: uat = We are SDI (default), mig = SDI Mig.
    --x3-products  that X3's product list (x3_api.py pull products --env <env>): components it already holds are left
                   out. Default <run>/ref/x3/products.csv. Either way, the load re-reads X3 and never changes a product
                   it has.

Writes <out> (default <runs>/bring_across/<yyyymmdd-hhmm>_<code>/):
    <code>_ZSDIITM.txt / .xlsx   products        <code>_YITC.txt / .xlsx         costs
    <code>_YA00408BOM.txt / .xlsx  BOMs          <code>_ZSDIROU2.txt / .xlsx     routes
    <code>_bring_across.xlsx     Notes (the extract it came from, why each product is in) and Check (to look at first)
    run.json                     so the estimate loader takes it as it is (integration/x3_api/x3_load.py):
        python x3_load.py plan <out>                                   read-only: what it would create
        python x3_load.py load <out> --apply --confirm <code> --by <name>
    The loader is create-only and test-only (SDI Mig, We are SDI): live Sage X3 needs a code change and sign-off
    first (James: never change live data). The same files can be imported by hand (Usage -> Imports: ZSDIITM, YITC,
    YA004BOMP, ZSDIROU2, in that order) or sent to Acuity.
"""
import argparse
import ast
import csv
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REBUILD = HERE.parent / "rebuild"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REBUILD))

from openpyxl import Workbook                    # noqa: E402
from openpyxl.styles import Font, PatternFill    # noqa: E402
from openpyxl import load_workbook               # noqa: E402

from common import extract_line, write_load      # noqa: E402

ENC = "cp850"
# the build's files, the template each goes through, and the sheet / first data row its spreadsheet uses (top_up.MASTER)
FILES = [("ZSDIITM", "ZSDIITM_products_MAPPED", "Data with Headings", 4),
         ("YITC", "YITC_product_costs_MAPPED", "YITC", 3),
         ("YA00408BOM", "YA00408BOM_boms_MAPPED", "Data with Headings", 3),
         ("ZSDIROU2", "ZSDIROU2_routes_MAPPED", "ZSDROU2", 4)]
HF, FILL = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="44546A")


def lines(p):
    return [ln for ln in Path(p).read_bytes().decode(ENC).split("\r\n") if ln]


def build_copy(run, work, codes, today):
    """The migration build on a copy of the run's inputs, with the codes brought in. Returns {asked: sage code} and the
    codes it couldn't find."""
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    for d in ("extract", "ref"):
        shutil.copytree(run / d, work / d, ignore=shutil.ignore_patterns("code_corrections_applied.txt"))
    r = subprocess.run([sys.executable, str(REBUILD / "run.py"), str(work), "--today", today,
                        "--include", ",".join(codes)], capture_output=True, text=True)
    (work / "build.log").write_text((r.stdout or "") + (r.stderr or ""), encoding="utf-8")
    if r.returncode:
        raise SystemExit(f"STOP: the build failed - see {work / 'build.log'}:\n{(r.stderr or r.stdout)[-1500:]}")
    found = re.search(r"include_found: (\{.*\})", r.stdout)
    missing = re.search(r"include_not_found: (\[.*\])", r.stdout)
    return (ast.literal_eval(found.group(1)) if found else {}), (ast.literal_eval(missing.group(1)) if missing else [])


def target_products(path):
    if not path or not Path(path).exists():
        return None
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        col = next((c for c in (rd.fieldnames or []) if c in ("code", "_id", "ITMREF", "product")), None)
        return {(r.get(col) or "").strip() for r in rd} - {""} if col else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run")
    ap.add_argument("codes", nargs="+")
    ap.add_argument("--env", choices=("uat", "mig"), default="uat")
    ap.add_argument("--x3-products", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args(argv)
    run = Path(a.run).resolve()
    for need in ("extract/extract_products.txt", "extract/extract_routes.txt", "extract/product_suppliers.txt",
                 "ref/x3/suppliers.csv"):
        if not (run / need).exists():
            raise SystemExit(f"STOP: {run / need} is missing - give the latest extract's run folder (runbook section 12)")
    src = extract_line(run / "extract" / "extract_products.txt")
    m = re.search(r"as at (\d{4})-(\d\d)-(\d\d)", src[1])
    today = "".join(m.groups()) if m else dt.date.today().strftime("%Y%m%d")

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    first = re.sub(r"[^A-Za-z0-9-]+", "", a.codes[0].upper())[:30] or "PRODUCT"
    out = Path(a.out) if a.out else run.parent / "bring_across" / f"{stamp}_{first}"
    work = out / "work"
    print(f"Building from the extract in {run.name} ({src[1]}) ...", flush=True)
    asked, unknown = build_copy(run, work, a.codes, today)
    if unknown:
        raise SystemExit("STOP: not a product Access holds (as at that extract): " + ", ".join(unknown)
                         + " - check the code (Access's or Sage X3's), or take a newer extract.")
    req = list(dict.fromkeys(asked[c] for c in a.codes if c in asked))
    b = work / "out"
    itm = {ln.split(";")[1]: ln for ln in lines(b / "ZSDIITM_products_MAPPED.txt")}
    itc = {ln.split(";")[2]: ln for ln in lines(b / "YITC_product_costs_MAPPED.txt")}
    bom, rou = {}, {}
    for ln in lines(b / "YA00408BOM_boms_MAPPED.txt"):
        bom.setdefault(ln.split(";")[0], []).append(ln)
    for ln in lines(b / "ZSDIROU2_routes_MAPPED.txt"):
        rou.setdefault(ln.split(";")[0], []).append(ln)

    x3p = a.x3_products or (run / "ref" / "x3" / "products.csv")
    has = target_products(x3p)
    # every product the asked ones need, components first (post-order), at any depth; a component X3 already holds
    # isn't sent (its BOM line still names it)
    order, seen, checks = [], set(), []
    def walk(x, path):
        if x in seen:
            return
        seen.add(x)
        for ln in bom.get(x, []):
            c = ln.split(";")[8]
            if c in path:
                checks.append([c, "BOM loop", f"{' > '.join(path + [c])} - X3 will refuse it"])
                continue
            if c not in itm:
                checks.append([c, "component not in the build", f"named by {x}'s BOM; not a product Access holds - "
                                                                  "X3 refuses the BOM unless it has it"])
                continue
            if has is None or c not in has:
                walk(c, path + [c])
        order.append(x)
    for x in req:
        walk(x, [x])
    send = [x for x in order if x in req or has is None or x not in has]
    in_x3 = [x for x in req if has and x in has]

    why = {}
    wb_src = load_workbook(b / "ZSDIITM_products_MAPPED.xlsx", read_only=True)
    if "Why it goes in" in wb_src.sheetnames:
        for r in wb_src["Why it goes in"].iter_rows(values_only=True):
            if r and r[0] in send and len(r) > 4:
                why[r[0]] = r[4] or ""                    # Product, Access code(s), Description, Category, Why ...
    for x in send:
        cat = itm[x].split(";")[0]
        if x not in itc or float(itc[x].split(";")[9] or 0) == 0:
            checks.append([x, "zero cost", "loads at 0 - supply a standard cost (rule 1a #16)"])
        if cat in ("FGML", "PHANT") and x not in bom:
            checks.append([x, "no BOM", f"{cat} with no BOM in Access - a works order on it can't be made"])
        if cat == "FGML" and x not in rou:
            checks.append([x, "no route", "FGML with no route in Access - a works order on it will fail"])
        if cat == "PHANT":
            checks.append([x, "PHANT", "a phantom: never stocked or made on its own works order - its components "
                                       "go into the parent's"])

    # ---- the files: spreadsheet first, the load file written from it (rule 1c) --------------------------------
    out.mkdir(parents=True, exist_ok=True)
    picked = {"ZSDIITM": [itm[x] for x in send],
              "YITC": [itc[x] for x in send if x in itc],
              "YA00408BOM": [ln for x in send for ln in bom.get(x, [])],
              "ZSDIROU2": [ln for x in send for ln in rou.get(x, [])]}
    code = req[0]
    label = re.sub(r"[^A-Za-z0-9-]+", "", code)[:30] or "PRODUCT"
    load_files = []
    for stem, src_name, sheet, first_row in FILES:
        rows = picked[stem]
        if not rows:
            continue
        head = list(load_workbook(b / f"{src_name}.xlsx", read_only=True)[sheet].iter_rows(
            min_row=1, max_row=first_row - 1, values_only=True))
        wb = Workbook()
        n = wb.active
        n.title = "Notes"
        for r in ([f"{stem} - brought across from Access on request"], [], extract_line(
                run / "extract" / ("extract_routes.txt" if stem == "ZSDIROU2" else "extract_products.txt")),
                  ["Rows", f"{len(rows):,}, for {', '.join(send)} (components first, then the product)"],
                  ["Load file", "the .txt beside this workbook, written from the tab below (rule 1c)"]):
            n.append(r)
        ws = wb.create_sheet(sheet)
        for r in head:
            ws.append(list(r))
        for ln in rows:
            ws.append(ln.split(";"))
        xlsx = out / f"{label}_{stem}.xlsx"
        wb.save(xlsx)
        txt = out / f"{label}_{stem}.txt"
        write_load(xlsx, sheet, first_row, txt)
        assert lines(txt) == rows, f"{txt.name}: the load file differs from the build's lines"
        load_files.append(txt.name)

    wb = Workbook()
    n = wb.active
    n.title = "Notes"
    for r in [["Brought across from Access"], [], src,
              ["Asked for", ", ".join(f"{c} -> {asked[c]}" if asked[c] != c else c for c in a.codes)],
              ["Why", "Dormant products are left out of the migration (James, 8 Dec); this one is needed. Built with "
                      "the migration's own rules, from the extract above."],
              ["Products", f"{len(send)}: " + ", ".join(send)],
              ["Already in Sage X3", ", ".join(in_x3) or "-"],
              ["Sage X3 list used", str(x3p) if has is not None else "none - every component is included; the load "
                                                                      "skips any X3 already holds"],
              ["Load order", "ZSDIITM products, YITC costs, YA004BOMP BOMs (file YA00408BOM), ZSDIROU2 routes"],
              ["Load", f"x3_load.py plan <this folder>, then x3_load.py load <this folder> --apply --confirm {code}"]]:
        n.append(r)
    n["A1"].font = Font(bold=True, size=13)
    n.column_dimensions["A"].width = 22
    n.column_dimensions["B"].width = 120
    w = wb.create_sheet("Products")
    w.append(["Product", "Category", "Description", "Asked for / component", "Why it goes in (the build)"])
    for c in w[1]:
        c.font, c.fill = HF, FILL
    for x in send:
        f = itm[x].split(";")
        w.append([x, f[0], f[2], "asked for" if x in req else "component", why.get(x, "")])
    k = wb.create_sheet("Check")
    k.append(["Product", "What", "Detail"])
    for c in k[1]:
        c.font, c.fill = HF, FILL
    for r in checks:
        k.append(r)
    wb.save(out / f"{label}_bring_across.xlsx")

    split = lambda rows: [ln.split(";") for ln in rows]
    itm_rows = split(picked["ZSDIITM"])
    run_json = dict(ok=True, ready=True, code=code, estimate=f"bring-across {', '.join(a.codes)}",
                    source="bring_across.py", as_at=src[1], env={"key": a.env}, load_files=load_files,
                    itm_rows=itm_rows, itm_row=next(r for r in itm_rows if r[1] == code),
                    bom_rows=split(picked["YA00408BOM"]), rou_rows=split(picked["ZSDIROU2"]),
                    parts=[{"code": x, "role": "asked" if x in req else "component"} for x in send],
                    multi=len(send) > 1, checks=checks, when=dt.datetime.now().isoformat(timespec="seconds"))
    (out / "run.json").write_text(json.dumps(run_json, indent=1), encoding="utf-8")
    shutil.rmtree(work)

    print(f"\nBrought across: {', '.join(send)}  ({len(send)} product(s): {len(req)} asked for, "
          f"{len(send) - len([x for x in send if x in req])} component(s) Sage X3 doesn't hold)")
    for stem, rows in picked.items():
        print(f"  {stem:10} {len(rows):4} line(s)")
    if in_x3:
        print(f"  Already in Sage X3 (product left as it is; a missing BOM / route still goes): {', '.join(in_x3)}")
    for r in checks:
        print(f"  CHECK {r[0]}: {r[1]} - {r[2]}")
    print(f"\nFolder: {out}\nNext (server window, test environments only):\n"
          f"  python x3_load.py plan {out}\n  python x3_load.py load {out} --apply --confirm {code} --by <name>")
    return out


if __name__ == "__main__":
    main()
