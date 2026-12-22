"""One rebuild: every mapped spreadsheet from the run's extracts, then the what-changed write-up.

    python run.py <run folder> --previous <previous run's out folder> [--today 20261231]
                  [--phant usage|access] [--recent-years 2]

<run folder>/extract/ holds the saved output of each sql/extract_*.sql; the spreadsheets go to
<run folder>/out/, with WHAT_CHANGED.md and What_changed.xlsx beside them. The previous run can be
any folder of mapped spreadsheets, such as the set that was last loaded.

Each builder stops on a silent drop (a live record left out without a reason), so a run that
finishes has passed its checks. Builders are added here as they are written (README, Status).
"""
import argparse
from pathlib import Path

import boms
import changes
import costs
import product_suppliers
import products
import routes


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run_dir")
    ap.add_argument("--previous", help="the previous run's out folder, for the what-changed write-up")
    ap.add_argument("--today", help="the run's date, yyyymmdd (default today)")
    ap.add_argument("--phant", choices=("usage", "access"), default="access",
                    help="access (default since 5 Nov: Ethan, PHANT must stay PHANT) or usage (the 4 Nov test)")
    ap.add_argument("--recent-years", type=int, default=2)
    ap.add_argument("--loaded", help="the product file loaded into X3 (xlsx or its ; .txt): its products stay and keep their category (default: ZSDIITM in --previous)")
    ap.add_argument("--reload", action="store_true",
                    help="22 Dec: Sage X3's products are cleared and loaded again (Marc's plan for SDI Mig). With --loaded "
                         "<its products.csv>: every product it holds stays, with Access's category")
    ap.add_argument("--previous-costs", help="the YITC spreadsheet loaded last: its costs are kept")
    ap.add_argument("--suppliers", help="the YA004BPS spreadsheet: product-suppliers keep these suppliers")
    ap.add_argument("--cost-year", type=int, default=2026,
                    help="the year the YITC costs are dated for: 2026 (fiscal year 3) for test loads, 2027 (fiscal "
                         "year 4) for the go-live run (Acuity, 30 Nov)")
    ap.add_argument("--made-stock-at-lot-cost", action="store_true",
                    help="14 Dec, SCRUM-414 option (a): each made (FGML) product in stock gets its average full lot cost "
                         "as its standard, so Sage X3 posts the take-on at Access's value. Off until Finance decides")
    ap.add_argument("--include", default="", help="8 Dec (scripts/bring_across.py): product codes, Access's or Sage "
                                                  "X3's, comma-separated, brought in whatever their activity")
    a = ap.parse_args()
    # 8 Dec: Sage-code corrections made after the extract (ref/supplier_code_corrections.csv) are applied to the
    # extract first, so every file is built on the corrected codes (scripts/apply_code_corrections.py)
    import sys as _sys
    _sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import apply_code_corrections
    n_fix = apply_code_corrections.apply(a.run_dir)
    if n_fix:
        print(f"Code corrections applied to the extract: {n_fix} fields (ref/code_corrections_applied.txt)")
    run = Path(a.run_dir)

    prev = Path(a.previous) / "ZSDIITM_products_MAPPED.xlsx" if a.previous else None
    loaded = a.loaded or (prev if prev and prev.exists() else None)
    if a.reload and not a.loaded:
        raise SystemExit("STOP: --reload needs --loaded <Sage X3's products.csv> - without it the products it holds would be dropped")
    include = [c for c in a.include.split(",") if c.strip()]
    path, summary, rows, code = products.build(run, a.today, a.phant, a.recent_years, loaded, include=include, reload=a.reload)
    print(f"Products: {path.name}")
    for k, v in summary.items():
        print(f"  {k}: {v}")

    path, summary = boms.build(run, rows, code, products.CUSTOMER_OWNED, products.S_COPIES)
    print(f"BOMs: {path.name}")
    for k, v in summary.items():
        print(f"  {k}: {v}")

    path, summary = routes.build(run, rows, code, products.CUSTOMER_OWNED, products.S_COPIES)
    print(f"Routes: {path.name if path else '-'}")
    for k, v in summary.items():
        print(f"  {k}: {v}")

    path, summary = costs.build(run, rows, code, a.previous_costs, products.S_COPIES, a.cost_year,
                                made_at_lot_cost=a.made_stock_at_lot_cost, customer_owned=products.CUSTOMER_OWNED)
    print(f"Costs: {path.name}")
    for k, v in summary.items():
        print(f"  {k}: {v}")

    # 7 Dec (rule 1e: every file, every run - it was skipped without a word whenever this extract or --suppliers was
    # missing, so no product-supplier file was built from the 2 Dec extract). Now it stops instead.
    ps = run / "extract" / "product_suppliers.txt"
    sup_list = a.suppliers or (run / "ref" / "x3" / "suppliers.csv")
    if not ps.exists():
        raise SystemExit(f"STOP (rule 1e): {ps} is missing - run sql/product_suppliers_v4.sql (whole output, Results To "
                         "File) and save it there as product_suppliers.txt. Every file is built every run.")
    if not Path(sup_list).exists():
        raise SystemExit(f"STOP (rule 1e): no supplier list for the product-supplier file - give --suppliers <YA004BPS "
                         f"spreadsheet>, or put the target X3's suppliers.csv in {run / 'ref' / 'x3'}.")
    if True:
        path, summary = product_suppliers.build(run, rows, code, sup_list, products.S_COPIES)
        print(f"Product-suppliers: {path.name}")
        for k, v in summary.items():
            print(f"  {k}: {v}")

    if a.previous:
        print()
        changes.main(a.previous, run / "out")
        print(f"\nWrite-up: {run / 'out' / 'WHAT_CHANGED.md'}")


if __name__ == "__main__":
    main()
