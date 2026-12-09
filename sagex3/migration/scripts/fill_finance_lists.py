"""Fill the yellow columns of Finance's Customer List and Supplier List from Access (Claire, 29 Oct / 7 Dec 2026).

Claire, 7 Dec: "Could you please provide the details in the attached customer and supplier spreadsheets, yellow
columns, ASAP as this will make it easier for us to review all of the data that has been transferred to Sage?"

    python fill_finance_lists.py --accounts <run>/extract/extract_accounts.txt [--extras finance_list_extras.txt]
        [--bank supplier_bank_details.txt] --customers "Customer List master.xlsx" --suppliers "Supplier List.xlsx"
        --out <folder>

Columns are found by their heading (row 1); data from row 3 (row 2 holds Finance's notes); only blank cells are
filled, nothing Finance typed is changed. Where each value comes from:
  * New Sage code ............ migration.XREF_SAGE_BPC / BPS (extract_accounts.sql XREFC / XREFS)
  * VAT code Sage ............ the tax rule the account files load (vw_BPC / vw_BPS VACBPR), with Finance's
                               corrections by account (BAL500 -> DOM, Claire 6 Dec)
  * VAT code Access .......... finance_list_extras.sql: the SL_ / PL_ACCOUNTS column with VAT and CODE in its name
  * statement email (cust.) .. the account's statement address in Access (SL_ADDRESSES.AD_STAT_ADDRESS = 1,
                               AD_E_MAIL), else the email the customer file loads
  * remittance email (supp.) . the email the supplier file loads (vw_BPS EMAIL), else a PL_ACCOUNTS MAIL column
  * Notes .................... the account's NOTE / MEMO columns (extras) and its addresses' notes (AD_NOTE)
  * queries email (cust.) .... an email address written in those notes
  * bank sort code / account . supplier_bank_details.sql (CONFIDENTIAL - the output is then Finance only)
A last column "Sage X3" says whether the account is in the migration (it has a Sage code) or not.
The output names customers and suppliers (and with --bank holds bank details): private folder, never in git.
"""
import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rebuild"))
from common import read_grids  # noqa: E402

TAX_FIX = {("S", "BAL500"): "DOM"}           # Finance's corrections (Claire, 6 Dec) - as accounts_two_year_cutoff.py
EMAIL = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")
NEW = PatternFill("solid", fgColor="E2EFDA")


def clean(v):
    v = (v or "").strip()
    return "" if v in ("NULL", "0") else v


def read_sources(a):
    g, _ = read_grids(a.accounts)
    cols = {lab: [r[3] for r in g.get("COLUMN", []) if r[0] == lab] for lab in ("BPC", "ADR", "BPS")}
    ix = {lab: {n: i for i, n in enumerate(c)} for lab, c in cols.items()}
    col = lambda lab, r, n: clean(r[ix[lab][n]]) if n in ix[lab] and ix[lab][n] < len(r) else ""
    src = {"C": defaultdict(dict), "S": defaultdict(dict)}
    for kind, grid in (("C", "XREFC"), ("S", "XREFS")):
        for r in g.get(grid, []):
            if len(r) > 1 and r[1].strip():
                src[kind][r[1].strip().upper()]["sage"] = r[0].strip()
    for kind, lab, key in (("C", "BPC", "BPCNUM"), ("S", "BPS", "BPSNUM")):
        for r in g.get(lab, []):
            access = col(lab, r, key).upper()           # the views' BPCNUM / BPSNUM hold the ACCESS code
            if access in src[kind]:
                d = src[kind][access]
                d["tax_sage"] = TAX_FIX.get((kind, d.get("sage", "")), col(lab, r, "VACBPR"))
                d["email_file"] = col(lab, r, "EMAIL")
    for r in g.get("ADR", []):
        code = col("ADR", r, "AD_ACC_CODE").upper()
        if not code:
            continue
        d = src["C"][code]
        if col("ADR", r, "AD_STAT_ADDRESS") == "1" and col("ADR", r, "AD_E_MAIL"):
            d["email_stat"] = col("ADR", r, "AD_E_MAIL")
        note = col("ADR", r, "AD_NOTE")
        if note:
            d.setdefault("notes", []).append(note)
    if a.extras:
        g2, _ = read_grids(a.extras)
        for r in g2.get("ACCX", []):
            if len(r) < 5:
                continue
            kind, code, colname, value = r[0].strip(), r[1].strip().upper(), r[3].strip().upper(), clean(r[4])
            if not value or kind not in src:
                continue
            d = src[kind][code]
            if "VAT" in colname and "CODE" in colname and "REG" not in colname:
                d.setdefault("tax_access", value)
            elif "NOTE" in colname or "MEMO" in colname:
                d.setdefault("notes", []).append(value)
            elif "MAIL" in colname:
                d.setdefault("email_acc", value)
    if a.bank:
        for line in Path(a.bank).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n"):
            f = line.split("\t")
            if len(f) == 9 and f[1].strip() and f[0] != "sage_code":
                d = src["S"][f[1].strip().upper()]
                d["sort"], d["account"] = f[2].strip(), f[3].strip()
    return src


def fill(path, kind, src, out, want):
    wb = load_workbook(path)
    ws = wb["List Data"]
    head = {str(ws.cell(1, c).value or "").strip().lower(): c for c in range(1, ws.max_column + 1)}
    def at(*names):
        return next((head[n.lower()] for n in names if n.lower() in head), None)
    c_code = at("Account Code")
    targets = {k: at(*names) for k, names in want.items()}
    c_flag = ws.max_column + 1
    ws.cell(1, c_flag, "Sage X3").font = Font(bold=True)
    ws.cell(2, c_flag, "In the migration? (has a Sage code)")
    n = defaultdict(int)
    for r in range(3, ws.max_row + 1):
        code = str(ws.cell(r, c_code).value or "").strip().upper()
        if not code:
            continue
        d = src[kind].get(code, {})
        notes = " | ".join(dict.fromkeys(d.get("notes", [])))
        values = {
            "sage": d.get("sage", ""),
            "tax_access": d.get("tax_access", ""),
            "tax_sage": d.get("tax_sage", ""),
            "email": (d.get("email_stat") or d.get("email_file") or d.get("email_acc", "")) if kind == "C"
                     else (d.get("email_file") or d.get("email_acc", "")),
            "notes": notes,
            "queries": ", ".join(dict.fromkeys(EMAIL.findall(notes))),
            "sort": d.get("sort", ""),
            "account": d.get("account", ""),
        }
        for k, c in targets.items():
            if c and values.get(k) and ws.cell(r, c).value in (None, ""):
                ws.cell(r, c, values[k]).fill = NEW
                n[k] += 1
        ws.cell(r, c_flag, "yes" if d.get("sage") else "no - not migrated (nothing open, no recent activity)")
        n["in Sage X3" if d.get("sage") else "not migrated"] += 1
    wb.save(out)
    return dict(n)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--accounts", required=True)
    ap.add_argument("--extras")
    ap.add_argument("--bank")
    ap.add_argument("--customers", required=True)
    ap.add_argument("--suppliers", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    src = read_sources(a)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    nc = fill(a.customers, "C", src, out / "Customer List master - filled.xlsx",
              {"sage": ["New Sage Acc code", "New Sage code"], "tax_access": ["VAT code Access"],
               "tax_sage": ["VAT Code Sage"], "email": ["statement email address"], "notes": ["Notes"],
               "queries": ["queries email address"]})
    ns = fill(a.suppliers, "S", src, out / "Supplier List - filled.xlsx",
              {"sage": ["New Sage code"], "tax_access": ["VAT code Access"], "tax_sage": ["VAT code Sage"],
               "email": ["Remittance email address"], "notes": ["Notes"],
               "sort": ["Bank sort code"], "account": ["Bank Account number"]})
    print("customers:", nc)
    print("suppliers:", ns)


if __name__ == "__main__":
    main()
