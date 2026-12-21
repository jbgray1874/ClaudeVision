"""Regenerate the complete load set from one Access extract: ONE command, every step, every check (8 Dec).

James, 8 Dec: "is the .md up to date so when we have to re generate the files for loading we can easily do?"
Until now the build was four commands with flags to remember (--load-all, --today, --stock-date, --required-date,
--extract, --zip); a missed flag cost a re-run. This runs them in order, stops at the first problem, and takes every
date it can from the extract itself. Runbook section 12 is the procedure around it.

    python regenerate.py <run folder> --load-day yyyymmdd --stock-date yyyymmdd [--target "SDI Mig"]

<run folder> (e.g. runs/2026-12-07) holds, before it starts (runbook section 12, "Where each file goes"):
    extract/  extract_accounts.txt  extract_products.txt  extract_routes.txt  extract_transactions.txt
              product_suppliers.txt
    ref/      bins_and_delivery.txt  branch_addresses.txt  supplier_bank_details.txt  Locations.xlsx (Jim's list)
              Customer_List_master.xlsx (Finance's customer list: column T = each customer's accounting code - 10 Dec)
    ref/x3/   boms.csv  routes.csv   optional, same pull (10 Dec): a product the target holds WITHOUT its BOM / route
              gets them in the load-first files when the set has a works order on it
    ref/x3/   products.csv  customers.csv  suppliers.csv   (x3_api.py pull products customers suppliers --env <target>,
              the SAME day as the extract)
    ref/supplier_code_corrections.csv   only if Sage codes were corrected after the extract (apply_code_corrections.py)

Steps - each one stops the whole run if it fails; nothing is skipped (rule 1e) and nothing held back (rule 1f):
    0. checks the inputs: every file above; the extract's 'as at'; its no-account / blank-code counts all 0; the load
       day not in the past and after the extract; the cost year (2027 for a go-live run, stock dated 31 Dec)
    1. rebuild/run.py                    products, costs, BOMs, routes, product-suppliers (code corrections first)
    2. run_transactions.py --load-all    the six transaction files + the accounts to load first
    3. top_up.py --consolidated          the hand-over set <run>_consolidated (master data first, stock, orders, the
                                         Everything-accounted-for workbook); it runs the rules check too
    3d. dni_exceptions.py                only if ref/ holds Selina's *DNI*.xlsx: her despatched-not-invoiced lines
                                         matched to Access (the extract's SODNI grid) -> 5_dni_exceptions/ (SCRUM-398)
    3e. sales_reps_update.py              only if ref/ holds Charlotte's *ccount_manager*.xlsx: each customer's sales
                                         rep and report line (statistical group 1) for Acuity -> 6_customer_sales_reps/
    3f. zero_value_stock.py              the stock lots with no value in Access, by product, for Operations to check
                                         and Finance to decide (zero or standard cost) -> 7_zero_value_stock/ (SCRUM-391)
    4. rules_gate.py --zip               the rules check again, and the zip - made only on a PASS
Writes <run>/REGENERATE.md (what ran, on what, the result) and <runs>/<target>_complete_set_<cut-off>.zip.
"""
import argparse
import datetime as dt
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REBUILD = HERE.parent / "rebuild"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REBUILD))

from common import read_grids          # noqa: E402

EXTRACTS = ("extract_accounts.txt", "extract_products.txt", "extract_routes.txt", "extract_transactions.txt",
            "product_suppliers.txt")
REFS = ("bins_and_delivery.txt", "branch_addresses.txt", "supplier_bank_details.txt")
LISTS = ("products.csv", "customers.csv", "suppliers.csv")


def ymd(s, what):
    try:
        return dt.datetime.strptime(s, "%Y%m%d").date()
    except ValueError:
        raise SystemExit(f"STOP: {what} must be yyyymmdd, got {s!r}")


def preflight(run, a):
    """Everything the build needs, checked before anything runs. Returns (as_at 'yyyy-mm-dd hh:mm', notes)."""
    problems, notes = [], []
    for f in EXTRACTS:
        p = run / "extract" / f
        if not p.exists() or p.stat().st_size == 0:
            problems.append(f"extract/{f} - missing or empty (SSMS, Results To File, whole output)")
    for f in REFS:
        p = run / "ref" / f
        if not p.exists() or p.stat().st_size == 0:
            problems.append(f"ref/{f} - missing or empty")
    if not any((run / "ref").glob("*ocation*.xlsx")) and not any((run / "ref").glob("*ocation*.csv")) \
            and not (run / "ref" / "loc.json").exists():
        problems.append("ref/Locations.xlsx - Jim's Sage X3 location list")
    if not any((run / "ref").glob("*ustomer*ist*.xlsx")):
        problems.append("ref/Customer_List_master.xlsx - Finance's customer list (column T: each customer's accounting "
                        "code; Claire, 10 Dec - without it every customer would go out STD)")
    for f in LISTS:
        p = run / "ref" / "x3" / f
        if not p.exists() or p.stat().st_size == 0:
            problems.append(f"ref/x3/{f} - x3_api.py pull products customers suppliers --env {a.env} (same day)")
        else:
            n = sum(1 for _ in open(p, encoding="utf-8-sig")) - 1
            notes.append(f"{a.target}'s {f[:-4]}: {n:,}")
    if problems:
        raise SystemExit("STOP - not everything is here yet:\n  - " + "\n  - ".join(problems))

    g, _ = read_grids(run / "extract" / "extract_transactions.txt")
    check = {r[0].strip(): r[1].strip() for r in g.get("CHECK", []) if len(r) > 1}
    as_at = check.get("as at", "")[:16]
    if not as_at:
        raise SystemExit("STOP: extract_transactions.txt has no 'as at' line - was the whole script saved?")
    bad = [f"{k}: {v}" for k, v in check.items()
           if any(w in k for w in ("dropped", "no Sage account", "not in the extract")) and v not in ("0", "")]
    if bad:
        raise SystemExit("STOP: the extract left rows out (every count must be 0, runbook 1f):\n  - " + "\n  - ".join(bad)
                         + "\nRun sql/add_open_accounts_to_xref.sql, then views_v2.sql, then re-extract.")
    if check.get("new customer accounts in the cross-reference") == "0":
        raise SystemExit("STOP: the cross-reference has no new accounts - run the account scripts 1, 1b, 1c and re-extract")

    extract_day = dt.datetime.strptime(as_at[:10], "%Y-%m-%d").date()
    load_day, stock_day = ymd(a.load_day, "--load-day"), ymd(a.stock_date, "--stock-date")
    if load_day < dt.date.today():
        raise SystemExit(f"STOP: --load-day {a.load_day} is in the past - Sage X3 refuses past dates. Give the day "
                         "Acuity will load (rebuild on that day if it slips).")
    if load_day <= extract_day:
        raise SystemExit(f"STOP: --load-day {a.load_day} must be after the extract ({as_at})")
    if stock_day > extract_day:
        notes.append(f"NOTE: stock dated {a.stock_date}, after the extract ({as_at[:10]})")
    if a.cost_year is None:
        a.cost_year = 2027 if stock_day >= dt.date(2026, 12, 31) else 2026
    notes.append(f"Costs (YITC) dated for {a.cost_year} (Acuity, 30 Nov: 2026 for test loads, 2027 for go-live)")
    for k in ("new customer accounts in the cross-reference", "new supplier accounts in the cross-reference"):
        if k in check:
            notes.append(f"{k}: {check[k]}")
    return as_at, notes


def step(n, title, cmd, log):
    print(f"\n===== {n}. {title}\n      {' '.join(str(c) for c in cmd)}", flush=True)
    log.append(f"\n## {n}. {title}\n\n`{' '.join(str(c) for c in cmd)}`\n")
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    out = (r.stdout or "") + (r.stderr or "")
    print(out.rstrip())
    log.append("```\n" + out.strip()[-4000:] + "\n```")
    if r.returncode:
        log.append(f"\n**STOPPED at step {n} (exit {r.returncode}).** Fix the build or the input it names, then run "
                   "regenerate.py again from the start. Never edit a file by hand.")
        raise SystemExit(r.returncode)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run", help="the run folder (extract/, ref/, ref/x3/ filled - runbook section 12)")
    ap.add_argument("--load-day", required=True, help="the day Acuity loads, yyyymmdd: past required / expected dates "
                                                      "become this (Sage X3 refuses past dates)")
    ap.add_argument("--stock-date", required=True, help="the stock's posted date, yyyymmdd (SDI Mig: 20261201; "
                                                        "go-live: 20261231)")
    ap.add_argument("--target", default="SDI Mig", help="the Sage X3 the set is for (default SDI Mig)")
    ap.add_argument("--env", default="", help="its x3_api.py --env name (default: mig for SDI Mig, else uat)")
    ap.add_argument("--made-stock-at-lot-cost", action="store_true",
                    help="SCRUM-414 option (a): made stock's standard = its Access full lot cost (passed to run.py)")
    ap.add_argument("--cost-year", type=int, default=None, help="YITC cost year (default 2027 if the stock is dated "
                                                                "31 Dec 2026 or later, else 2026)")
    ap.add_argument("--previous", default="", help="a previous run's out folder, for rebuild's WHAT_CHANGED.md")
    ap.add_argument("--loaded", default="", help="21 Dec: a product file already loaded in Sage X3 (e.g. SDI Mig's, as "
                                                 "Acuity exported it - ZSDIITM.txt): its products stay in the build "
                                                 "whatever their activity (passed to run.py --loaded). Without it, "
                                                 "dormant products stay out (James, 8 Dec)")
    ap.add_argument("--previous-set", default="", help="the set (zip or folder) Acuity loaded last: 0_READ_ME.md says "
                                                       "what changed against it, file by file")
    a = ap.parse_args(argv)
    a.env = a.env or ("mig" if a.target == "SDI Mig" else "uat")
    run = Path(a.run).resolve()
    started = dt.datetime.now()
    as_at, notes = preflight(run, a)
    print(f"Inputs complete. Extract as at {as_at}; load day {a.load_day}; stock dated {a.stock_date}; "
          f"target {a.target}.")
    for n in notes:
        print("  " + n)

    commit = subprocess.run(["git", "-C", str(HERE), "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True).stdout.strip() or "unknown"
    log = [f"# Regenerate - {run.name}", "",
           f"- Started {started:%Y-%m-%d %H:%M}, code at commit `{commit}`",
           f"- Extract as at **{as_at}**; load day **{a.load_day}**; stock dated **{a.stock_date}**; "
           f"target **{a.target}**"] + [f"- {n}" for n in notes]
    py, today = sys.executable, as_at[:10].replace("-", "")
    set_dir = run.parent / f"{run.name}_consolidated"
    try:
        cmd = [py, REBUILD / "run.py", run, "--today", today, "--cost-year", a.cost_year]
        if a.previous:
            cmd += ["--previous", a.previous]
        if a.loaded:
            cmd += ["--loaded", a.loaded]
        if a.made_stock_at_lot_cost:
            cmd += ["--made-stock-at-lot-cost"]
        step(1, "Products, costs, BOMs, routes, product-suppliers (rebuild/run.py)", cmd, log)
        step(2, "The six transaction files + the accounts to load first (run_transactions.py --load-all)",
             [py, HERE / "run_transactions.py", run, "--load-all", "--stock-date", a.stock_date,
              "--required-date", a.load_day, "--target", a.target], log)
        step(3, "The hand-over set (top_up.py --consolidated)",
             [py, HERE / "top_up.py", run, run / "out", run / "out", set_dir, "--consolidated",
              "--required-date", a.load_day], log)
        if a.target == "SDI Mig":
            step("3a", "Routes SDI Mig already holds, at status 2 (routes_status_update.py - Ethan, Run 7)",
                 [py, HERE / "routes_status_update.py", run, set_dir], log)
        step("3b", "Fix first: rows Sage X3 refuses to their own files (fix_first.py - James, 10 Dec)",
             [py, HERE / "fix_first.py", set_dir], log)
        step("3c", "The set explains itself: 0_READ_ME.md (explain_set.py - James, 10 Dec)",
             [py, HERE / "explain_set.py", set_dir] + (["--previous", a.previous_set] if a.previous_set else []), log)
        if any((run / "ref").glob("*DNI*.xlsx")):
            step("3d", "Despatched-not-invoiced exceptions: Selina's list matched to Access (dni_exceptions.py - 10 Dec)",
                 [py, HERE / "dni_exceptions.py", run, set_dir], log)
        if any((run / "ref").glob("*ccount_manager*.xlsx")):
            step("3e", "Customer sales reps and report lines: Charlotte's mapping for Acuity (sales_reps_update.py - 10 Dec)",
                 [py, HERE / "sales_reps_update.py", run, set_dir], log)
        step("3f", "Stock with no value in Access: by product, for Operations and Finance (zero_value_stock.py - 10 Dec)",
             [py, HERE / "zero_value_stock.py", run, set_dir], log)
        import top_up
        stamp = top_up.cut_off(run)[1]
        zip_path = run.parent / f"{a.target.replace(' ', '_')}_complete_set_{stamp}.zip"
        step(4, "The rules check and the zip (rules_gate.py --zip)",
             [py, HERE / "rules_gate.py", set_dir, "--run", run, "--stock-date", a.stock_date,
              "--required-date", a.load_day, "--extract", as_at, "--zip", zip_path], log)
    finally:
        (run / "REGENERATE.md").write_text("\n".join(log) + "\n", encoding="utf-8")

    from openpyxl import load_workbook
    wb = next(set_dir.glob("0_Everything_accounted_for_*.xlsx"))
    rows = [r for r in load_workbook(wb, read_only=True)["Accounted for"].iter_rows(values_only=True)]
    table = [r for r in rows if r and len(r) >= 5 and isinstance(r[1], int)]
    done = ["", "## Result", "", f"- Set: `{set_dir}`", f"- Zip: `{zip_path}` (made by the rules check on a PASS)",
            f"- Hand-over workbook: `{wb.name}`", "", "| Area | In the extract | In the set | Flagged | Adds up? |",
            "|---|---|---|---|---|"] + [f"| {r[0]} | {r[1]:,} | {r[2]:,} | {r[3]:,} | {r[4]} |" for r in table]
    done += ["", "Next (runbook section 12): the register of open issues, the email, then runbook 0a + log, Jira and "
                 "the tracker the same day."]
    with open(run / "REGENERATE.md", "a", encoding="utf-8") as fh:
        fh.write("\n".join(done) + "\n")
    print("\n".join(done))


if __name__ == "__main__":
    main()
