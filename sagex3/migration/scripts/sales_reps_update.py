"""Each customer's account manager and report line for Sage X3, from Charlotte's mapping, every build (MIG-AM, 10 Dec).

    python sales_reps_update.py <run folder> <set folder> [--map file]      (regenerate.py step 3e)

Charlotte (10 Dec) filled in "Account_manager_mapping.xlsx" (our MIG-AM workbook of 1 Dec): on its Customers sheet,
"X3 sales rep - override" gives each customer its line as "<report line> - <person(s)>", e.g. "Beauty - <name>",
or "Account not required on Sage", "Finance", "Unassigned - All Other".

In Sage X3 the customer carries both (x3MasterData.customerSalesReps and customerStatisticalGroups, schema search
1 Dec): the person is the customer's SALES REP (rep 1, rep 2 when two share it) and the line is a customer
STATISTICAL GROUP (group 1), which reports add up by. The customer template (YA004BPC, 34 columns) has neither field,
so they go to Acuity as an update list after the customers load, with the sales reps and the group values to create
first.

Inputs:
  <run>/ref/*ccount_manager*.xlsx      Charlotte's mapping (Customers sheet: Access code, X3 code, the override)
  <run>/ref/x3/customers.csv           the customers Sage X3 already holds (x3_api.py pull customers, as the build)
  <set>/**/*YA004BPC*.txt              the customers this set adds (fix-first files included: they load once fixed)
  <set>/**/*YA004BICY*.txt, *SOHPJ*.txt  open debtor items and open sales orders, by customer

Writes <set>/6_customer_sales_reps/ - stays out of git (customer and staff names):
  Customer_sales_reps_for_Acuity_<cut-off>.xlsx   Read me (what SDI would like, and "is this what you need?"),
      Summary, Sales reps (to create), Report lines (statistical group 1 values to create), Customer update (BPCNUM,
      REP 1, REP 2, TSCCOD 1 - only customers in Sage X3 or this set). Sent to Acuity as it is.
  Customer_sales_reps_checks_<cut-off>.xlsx       ours, not sent: Not required on Sage (each against Sage X3 and the
      set's open items and orders), Not covered (customers in Sage X3 with no line).

Codes for the sales reps and report lines are PROPOSED (initials; first word + initials) for Acuity to change; the
workbook says so. The list is taken as SDI gives it: no questions back (James, 10 Dec). Read-only on Access and Sage X3.
"""
import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEAD = PatternFill("solid", fgColor="1F4E78")
AMBER = PatternFill("solid", fgColor="FFF2CC")
NOT_REQUIRED = "account not required on sage"
NO_PERSON = re.compile(r"^(all other|other|unassigned|none|tbc|n/?a)?$", re.I)
SMALL = {"and", "the", "of", "&"}


def norm_code(x):
    return str(x or "").strip().upper()


def split_label(label):
    """'Beauty - A Person' -> ('Beauty', ['A Person']); 'Finance' -> ('Finance', [])."""
    s = re.sub(r"\s+", " ", str(label or "")).strip()
    m = re.match(r"^(.*?\S)\s*-\s+(.*)$", s) or re.match(r"^(.*?\S)\s+-\s*(.*)$", s)
    line, who = (m.group(1).strip(), m.group(2).strip()) if m else (s, "")
    people = [p.strip() for p in re.split(r"\s*/\s*|\s+and\s+|\s*&\s*", who) if p.strip()]
    return line, [p for p in people if not NO_PERSON.match(p)]


def line_key(line):
    """'FMCG' and 'FMCG Accounts' are one report line; so are case and spacing variants."""
    k = re.sub(r"[^a-z0-9 ]", "", line.lower()).strip()
    return re.sub(r"\s+accounts?$", "", k).strip() or k


def propose(name, taken, kind):
    """Proposed code: a person's initials (one-word name: the name); a line's first word + initials of the rest."""
    words = [w for w in re.sub(r"\([^)]*\)", " ", name).replace("-", " ").split() if w.lower() not in SMALL]
    words = [re.sub(r"[^A-Za-z0-9]", "", w) for w in words]
    words = [w for w in words if w] or ["X"]
    if kind == "rep":
        base = (words[0][0] + words[-1][0]) if len(words) > 1 else words[0][:6]
    else:
        base = words[0][:6] + "".join(w[0] for w in words[1:]) if len(words) > 1 else words[0][:10]
    base = base.upper()[:10]
    code, n = base, 2
    while code in taken:
        code, n = f"{base[:9]}{n}", n + 1
    taken.add(code)
    return code


def read_mapping(path):
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if "Customers" not in wb.sheetnames:
            raise SystemExit(f"{path.name}: no Customers sheet - not the account manager mapping workbook")
        it = wb["Customers"].iter_rows(values_only=True)
        head = [str(h or "").strip() for h in next(it, [])]

        def col(*names):
            return next((head.index(n) for n in names if n in head), None)
        ca, cx = col("Access code"), col("X3 code")
        co, cr = col("X3 sales rep - override"), col("X3 sales rep (from Account managers)")
        if ca is None or (co is None and cr is None):
            raise SystemExit(f"{path.name}: the Customers sheet has no 'Access code' / 'X3 sales rep' columns")
        rows = []
        for r in it:
            get = lambda c: (r[c] if c is not None and c < len(r) else None)
            acc = norm_code(get(ca))
            if not acc:
                continue
            label = next((str(v).strip() for v in (get(co), get(cr)) if v not in (None, "") and str(v).strip()), "")
            rows.append({"access": acc, "x3": norm_code(get(cx)), "label": label,
                         "from": "override" if get(co) not in (None, "") else ("Account managers" if label else "")})
        qs = []
        if "Questions" in wb.sheetnames:
            q = list(wb["Questions"].iter_rows(values_only=True))
            if q:
                h = [str(x or "").strip() for x in q[0]]
                qa, qq, qn = (h.index(n) if n in h else None for n in ("About", "Question", "Answer"))
                for r in q[1:]:
                    g = lambda c: (str(r[c]).strip() if c is not None and c < len(r) and r[c] not in (None, "") else "")
                    if g(qq):
                        qs.append((g(qa), g(qq), g(qn)))
        return rows, qs
    finally:
        wb.close()


def set_codes(set_dir, pattern, col):
    """{code: rows} from every semicolon file in the set matching pattern (fix-first folders included)."""
    out = Counter()
    for p in sorted(set_dir.rglob(f"*{pattern}*.txt")):
        for line in p.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            f = line.split(";")
            if len(f) > col and f[col].strip():
                out[norm_code(f[col])] += 1
    return out


def x3_customers(run):
    """The customer codes Sage X3 holds now: ref/x3/customers.csv (x3_api.py pull customers), '_id' column."""
    p = run / "ref" / "x3" / "customers.csv"
    if not p.exists():
        return set()
    with open(p, encoding="utf-8-sig", newline="") as fh:
        return {norm_code(r.get("_id")) for r in csv.DictReader(fh) if norm_code(r.get("_id"))}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run")
    ap.add_argument("set")
    ap.add_argument("--map", help="Charlotte's mapping (default: the *ccount_manager*.xlsx in <run>/ref)")
    a = ap.parse_args()
    run, set_dir = Path(a.run), Path(a.set)
    mp = Path(a.map) if a.map else next(iter(sorted((run / "ref").glob("*ccount_manager*.xlsx"))), None)
    if not mp:
        print("No account manager mapping in ref/ (*ccount_manager*.xlsx) - nothing to do.")
        return 0
    rows, _questions = read_mapping(mp)       # the list's own Questions sheet isn't used (no questions back)
    in_x3, adds = x3_customers(run), set(set_codes(set_dir, "YA004BPC_", 1))
    loaded = in_x3 | adds
    items, orders = set_codes(set_dir, "YA004BICY", 2), set_codes(set_dir, "SOHPJ", 3)
    if not loaded:
        raise SystemExit(f"No customers: neither {run / 'ref' / 'x3' / 'customers.csv'} nor a *YA004BPC_*.txt in {set_dir}")
    as_at = ""
    tx = run / "extract" / "extract_transactions.txt"
    if tx.exists():
        as_at = next((r.split("\t")[-1].strip() for r in tx.read_text(encoding="utf-8-sig", errors="replace")
                      .splitlines() if r.startswith("CHECK\tas at\t")), "")
    stamp = as_at[:10] or "extract"

    # each mapping row -> its Sage code (X3 code, else the Access code when that is what's loaded)
    for r in rows:
        r["sage"] = r["x3"] if r["x3"] in loaded else (r["access"] if r["access"] in loaded else r["x3"] or "")
        r["in_load"] = r["sage"] in loaded
        r["line"], r["people"] = split_label(r["label"]) if r["label"] else ("", [])
        r["not_required"] = r["label"].lower() == NOT_REQUIRED

    # report lines and people over the customers that load
    lines, people = {}, {}
    line_names, line_cust, rep_cust, rep_lines = defaultdict(Counter), Counter(), Counter(), defaultdict(set)
    for r in rows:
        if r["not_required"] or not r["line"]:
            continue
        k = line_key(r["line"])
        line_names[k][r["line"]] += 1
        if r["in_load"]:
            line_cust[k] += 1
        for p in r["people"]:
            pk = p.lower()
            people.setdefault(pk, p)
            rep_lines[pk].add(k)
            if r["in_load"]:
                rep_cust[pk] += 1
    taken_l, taken_r = set(), set()
    for k in sorted(line_names, key=lambda k: -sum(line_names[k].values())):
        name = line_names[k].most_common(1)[0][0]
        lines[k] = (propose(name, taken_l, "line"), name)
    rep_code = {pk: propose(people[pk], taken_r, "rep") for pk in sorted(people, key=lambda pk: -rep_cust[pk])}

    covered = {r["sage"] for r in rows if r["in_load"] and r["label"]}
    by_code = {r["sage"]: r for r in rows if r["in_load"]}
    not_covered = sorted(c for c in loaded if c not in covered)

    def head(ws, cols):
        ws.append([c for c, _ in cols])
        for i, (_, w) in enumerate(cols, 1):
            c = ws.cell(row=ws.max_row, column=i)
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEAD, Alignment(wrap_text=True)
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = f"A{ws.max_row + 1}"      # a string: ws.cell() here would add an empty row

    def read_me(ws, lines_):
        for line in lines_:
            ws.append(line)
        ws["A1"].font = Font(bold=True, size=14)
        ws.column_dimensions["A"].width = 140
        for row in ws.iter_rows(min_row=2):
            row[0].alignment = Alignment(wrap_text=True, vertical="top")

    nr = [r for r in rows if r["not_required"]]
    nr_load = [r for r in nr if r["in_load"]]
    nr_keep = [r for r in nr_load if items[r["sage"]] or orders[r["sage"]]]
    upd = sorted((r for r in rows if r["in_load"] and r["label"] and not r["not_required"]), key=lambda r: r["sage"])

    # ---- 1. for Acuity: what to create and the customer update, and whether it's what they need
    wb = Workbook()
    read_me(wb.active, (
        ["SDI customers: account managers and report lines for Sage X3"],
        [f"SDI's account manager list ({mp.name}), against the {len(in_x3)} customers SDI Mig holds and the "
         f"{len(adds - in_x3)} this set adds. Extract as at {as_at or '?'}."],
        [],
        ["What SDI would like: each customer carries its account manager as its SALES REP (sales rep 1; sales rep 2 "
         "where two people share the account), and its report line as customer STATISTICAL GROUP 1. Sales reports "
         "add up by these."],
        ["The customer import (YA004BPC) has neither field, so this is an update after the customers load:"],
        ["   1. create the sales reps on the 'Sales reps' sheet;"],
        ["   2. create the statistical group 1 values on the 'Report lines' sheet;"],
        ["   3. update each customer on the 'Customer update' sheet (sales rep 1, sales rep 2, statistical group 1)."],
        ["The codes (yellow) are proposed: change them to suit your naming if you like, and the customer update follows."],
        ["Customers not on 'Customer update' have no account manager in SDI's list and stay as they are."],
        ["Is this what you need for the mapping, or would you like it in one of your import templates? This list "
         "comes with every build from now on."],
    ))
    wb.active.title = "Read me"
    sm = wb.create_sheet("Summary")
    head(sm, [("What", 60), ("Count", 12)])
    for k, v in (("Sales reps to create", len(rep_code)),
                 ("Statistical group 1 values (report lines) to create", len(lines)),
                 ("Customers to update", len(upd))):
        sm.append([k, v])

    ws = wb.create_sheet("Sales reps")
    head(ws, [("Sales rep code (proposed)", 16), ("Name", 34), ("Report lines", 44), ("Customers", 12)])
    for pk, code in rep_code.items():
        ws.append([code, people[pk], ", ".join(lines[k][1] for k in sorted(rep_lines[pk])), rep_cust[pk]])
        ws.cell(row=ws.max_row, column=1).fill = AMBER

    ws = wb.create_sheet("Report lines")
    head(ws, [("Statistical group 1 code (proposed)", 18), ("Description", 40), ("Customers", 12)])
    for k, (code, name) in lines.items():
        ws.append([code, name, line_cust[k]])
        ws.cell(row=ws.max_row, column=1).fill = AMBER

    ws = wb.create_sheet("Customer update")
    head(ws, [("BPCNUM (Sage customer)", 14), ("REP 1 (sales rep 1)", 14), ("REP 2 (sales rep 2)", 14),
              ("TSCCOD 1 (statistical group 1)", 16), ("Access code", 12), ("As SDI's list gives it", 50)])
    for r in upd:
        reps = [rep_code[p.lower()] for p in r["people"]]
        k = line_key(r["line"]) if r["line"] else ""
        ws.append([r["sage"], reps[0] if reps else "", reps[1] if len(reps) > 1 else "",
                   lines[k][0] if k in lines else "", r["access"], r["label"]])

    out = set_dir / "6_customer_sales_reps"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"Customer_sales_reps_for_Acuity_{stamp}.xlsx"
    wb.save(path)

    # ---- 2. ours: the list against the load (not sent to Acuity)
    ck = Workbook()
    read_me(ck.active, (
        ["Account manager list against the load (SDI's own check - not for Acuity)"],
        [f"'Not required on Sage': customers the list marks 'Account not required on Sage', against Sage X3 and "
         f"this set. {len(nr_load)} are in Sage X3: {len(nr_keep)} have open invoices or orders and must stay; "
         f"{len(nr_load) - len(nr_keep)} have nothing open."],
        [f"'Not covered': {len(not_covered)} customers in Sage X3 with no line on the list."],
    ))
    ck.active.title = "Read me"
    ws = ck.create_sheet("Not required on Sage")
    head(ws, [("Access code", 12), ("Sage code", 12), ("In Sage X3?", 12), ("Open invoices", 10),
              ("Open order lines", 10), ("What happens", 70)])
    for r in sorted(nr, key=lambda r: (not r["in_load"], r["access"])):
        if not r["in_load"]:
            what = "Agrees: not in Sage X3 and not in this set."
        elif items[r["sage"]] or orders[r["sage"]]:
            what = "Stays: it has open invoices or orders. No sales rep or report line."
        else:
            what = "In Sage X3 by the two-year rule (recent activity), nothing open. No sales rep or report line."
        ws.append([r["access"], r["sage"], "Yes" if r["in_load"] else "No", items[r["sage"]], orders[r["sage"]], what])
    ws = ck.create_sheet("Not covered")
    head(ws, [("Sage code", 12), ("On the list?", 16), ("Open invoices", 10), ("Open order lines", 10)])
    for c in not_covered:
        ws.append([c, "Yes, no line given" if c in by_code else "Not on it", items[c], orders[c]])
    ck_path = out / f"Customer_sales_reps_checks_{stamp}.xlsx"
    ck.save(ck_path)

    print(f"{mp.name}: {len(rows)} customers. Sage X3 + this set: {len(loaded)}; {len(upd)} to update, "
          f"{len(nr_load)} marked not required but in ({len(nr_keep)} with something open), {len(not_covered)} with "
          f"no line. {len(rep_code)} sales reps and {len(lines)} report lines to create.\n-> {path}\n-> {ck_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
