"""Routes already in the target at use status 1 ("In development") -> one file to reload them at status 2.

Ethan, Run 7 (9 Dec): "Routing 'In Development', not available ... The USESTA field (column D) needs to be hardcoded to
2 not 1." The build now writes 2 (rebuild/routes.py, the Estimate tool). But resetting SDI Mig's transactions leaves
master data in place, so every route loaded before today stays at 1 and its works orders are still refused. This
writes, for the set, the routes of products the target already holds - at status 2 - so Acuity can reload them as an
update (or set the status in Sage X3 and skip the file: Ethan's choice, asked 9 Dec).

Only routes X3 accepts: the product is in the target, it is manufactured there (FGML or PHANT - X3 routes manufactured
products only; the full route file's 'Issues to fix' lists the rest), and it is not already in the set's own
4_ZSDIROU2 file (those load new, already at 2).

    python routes_status_update.py <run folder> <set folder>

Writes <set>/1_master_data/4b_ZSDIROU2_routes_update_to_status_2.txt and .xlsx, and a line on the set workbook's
'Load order'. Nothing for a target that isn't SDI Mig (the go-live target gets every route new, at 2).
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from openpyxl import Workbook, load_workbook                           # noqa: E402
from openpyxl.styles import Font                                       # noqa: E402

from run_transactions import x3_lists                                 # noqa: E402

ENC = "cp850"
NAME = "4b_ZSDIROU2_routes_update_to_status_2"


def read(p):
    return [ln.split(";") for ln in p.read_bytes().decode(ENC).split("\r\n") if ln]


def main(argv=None):
    argv = argv or sys.argv[1:]
    if len(argv) != 2:
        raise SystemExit(__doc__)
    run, set_dir = Path(argv[0]), Path(argv[1])
    cats = (x3_lists(run / "ref" / "x3").get("products") or {})
    if not cats:
        raise SystemExit("STOP: no target product list in <run>/ref/x3 - runbook section 12, step 4")
    full = read(run / "out" / "ZSDIROU2_routes_MAPPED.txt")
    new = next(iter(sorted((set_dir / "1_master_data").glob("4_ZSDIROU2*.txt"))), None)
    loaded_new = {r[0] for r in read(new)} if new else set()
    keep = [r for r in full if r[0] in cats and cats[r[0]] in ("FGML", "PHANT") and r[0] not in loaded_new]
    left = {r[0] for r in full if r[0] in cats and cats[r[0]] not in ("FGML", "PHANT")}
    bad = [r for r in keep if r[3] != "2"]
    if bad:
        raise SystemExit(f"STOP: {len(bad)} routes in the build aren't at status 2 - rebuild with rebuild/routes.py "
                         "(USESTA = 2)")
    out = set_dir / "1_master_data"
    (out / f"{NAME}.txt").write_bytes("".join(";".join(r) + "\r\n" for r in keep).encode(ENC))
    src = load_workbook(run / "out" / "ZSDIROU2_routes_MAPPED.xlsx", read_only=True)
    wb = Workbook()
    n = wb.active
    n.title = "Notes"
    for r in src["Notes"].iter_rows(values_only=True):
        n.append(list(r))
        if r and r[0] == "Extract":
            break
    n.append([])
    n.append(["What", f"{len(keep):,} route lines on {len({r[0] for r in keep}):,} products SDI Mig already holds, at use "
                      "status 2 (available to use). They were loaded at 1 (In development), so their works orders "
                      "are refused (Ethan, Run 7). Reload as an update - or set the status in Sage X3 and skip this "
                      "file."])
    n.append(["Left out", f"routes of {len(left):,} products SDI Mig holds as bought-in (not FGML / PHANT) - X3 routes "
                          "manufactured products only; and the products in 4_ZSDIROU2 (loaded new, already at 2)."])
    d = wb.create_sheet("Data with Headings")
    heads = [list(r) for r in src["ZSDROU2"].iter_rows(max_row=3, values_only=True)]
    for h in heads[1:]:
        d.append(h)
    for c in d[1]:
        c.font = Font(bold=True)
    for r in keep:
        d.append(r)
    wb.save(out / f"{NAME}.xlsx")
    wbp = next(iter(sorted(set_dir.glob("0_Everything_accounted_for_*.xlsx"))), None)
    if wbp:
        w = load_workbook(wbp)
        if "Load order" in w.sheetnames:
            w["Load order"].append(["4b", f"{NAME}.txt", "routes SDI Mig already holds, at status 2 - an UPDATE of the "
                                    "routes loaded at 1 (or set the status in Sage X3 and skip it)", len(keep), "Ethan",
                                    "1-4"])
            w.save(wbp)
    print(f"{NAME}: {len(keep):,} route lines on {len({r[0] for r in keep}):,} products; left out: {len(left):,} "
          f"bought-in products, {len(loaded_new):,} loaded new in 4_ZSDIROU2")
    return 0


if __name__ == "__main__":
    sys.exit(main())
