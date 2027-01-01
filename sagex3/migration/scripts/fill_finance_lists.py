"""Fill the yellow columns of Finance's Customer List and Supplier List from Access (Claire, 29 Oct / 7 Dec 2026).

1 Jan 2027: her lists of 30 Dec have other headings and are filled by finance_lists.py. This one is for the earlier layout.

Claire, 7 Dec: "Could you please provide the details in the attached customer and supplier spreadsheets, yellow
columns, ASAP as this will make it easier for us to review all of the data that has been transferred to Sage?"

    python fill_finance_lists.py --accounts <run>/extract/extract_accounts.txt [--extras finance_list_extras.txt]
        [--bank supplier_bank_details.txt] --customers "Customer List master.xlsx" --suppliers "Supplier List.xlsx"
        --out <folder>

Columns are found by their heading (row 1); data from row 3 (row 2 holds Finance's notes); only blank cells are
filled, nothing Finance typed is changed. Where each value comes from:
  * New Sage code ............ migration.XREF_SAGE_BPC / BPS (extract_accounts.sql XREFC / XREFS)
  * VAT code Sage ............ the tax rule Sage X3 holds (--x3: the customers / suppliers pull, taxRule), else the
                               one the account files load (vw_BPC / vw_BPS VACBPR) with Finance's corrections
                               (BAL500 -> DOM, Claire 6 Dec)
  * VAT code Access .......... finance_list_extras.sql: CU_TAX_CODE / SU_TAX_CODE (Settings tab "VAT Code")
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
            # 9 Dec (the extras run): Access's VAT code is CU_TAX_CODE / SU_TAX_CODE ("VAT Code" on the Settings tab),
            # the account's email CU_EMAIL / SU_EMAIL ("Email (Statements)"), its notes CU_NOTES / SU_NOTES
            if "TAX_CODE" in colname or ("VAT" in colname and "CODE" in colname and "REG" not in colname):
                d.setdefault("tax_access", value)
            elif "NOTE" in colname or "MEMO" in colname:
                d.setdefault("notes", []).insert(0, value)
            elif "MAIL" in colname:
                d.setdefault("email_acc", value)
    if a.x3:
        # the tax rule Sage X3 actually holds (x3_api.py pull customers suppliers - taxRule { code }), by Sage code
        import json
        for kind, name in (("C", "customers.json"), ("S", "suppliers.json")):
            f = sorted(Path(a.x3).glob(f"*/{name}")) or sorted(Path(a.x3).glob(name))
            if not f:
                continue
            data = json.loads(f[-1].read_text(encoding="utf-8"))
            data = data.get("rows", data) if isinstance(data, dict) else data
            by_sage = {v.get("sage"): v for v in src[kind].values() if v.get("sage")}
            for r in data:
                tr = r.get("taxRule.code") or (r.get("taxRule") or {}).get("code") if isinstance(r, dict) else None
                d = by_sage.get(str(r.get("_id", "")).strip())
                if d is not None and tr:
                    d["tax_x3"] = tr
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
            "tax_sage": d.get("tax_x3") or d.get("tax_sage", ""),
            # the account's own "Email (Statements)" first (Claire: statements / remittances go there), then the
            # statement address's email, then the one the account file loads
            "email": (d.get("email_acc") or d.get("email_stat") or d.get("email_file", "")) if kind == "C"
                     else (d.get("email_acc") or d.get("email_file", "")),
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
    # the VAT codes side by side: each Access code against the Sage tax rule, with how many accounts - so an odd pair
    # (a UK VAT code on an EU tax rule ...) stands out for Finance to check
    pairs = defaultdict(list)
    ca, cs = targets.get("tax_access"), targets.get("tax_sage")
    if ca and cs:
        for r in range(3, ws.max_row + 1):
            if ws.cell(r, c_flag).value == "yes":
                pairs[(str(ws.cell(r, ca).value or ""), str(ws.cell(r, cs).value or ""))].append(
                    str(ws.cell(r, c_code).value or ""))
        vs = wb.create_sheet("VAT codes compared")
        vs.append(["VAT code Access", "VAT code Sage", "Accounts", "Which (first 15)"])
        for (va, vg), codes in sorted(pairs.items(), key=lambda kv: -len(kv[1])):
            vs.append([va, vg, len(codes), ", ".join(codes[:15])])
        for c in vs[1]:
            c.font = Font(bold=True)
        vs.column_dimensions["D"].width = 90
    # 9 Dec (James: "We should put them in a nice s/sheet for her"): a Read me sheet first - what was filled, from where
    rm = wb.create_sheet("Read me", 0)
    lines = [["What was filled, and where it came from"], [],
             ["Shaded green", "the values added from Access on " + __import__("datetime").date.today().strftime("%d %b %Y")
              + " (data as at the 7 Dec extract). Nothing you had typed was changed."],
             ["New Sage code", "the account's code in Sage X3 (the migration's Access-to-Sage code list)"],
             ["VAT code Access", "Access, Settings tab, VAT Code (SV, FZ, SZ ...)"],
             ["VAT code Sage", "the tax rule Sage X3 holds on the account (SDI Mig, read 9 Dec) - DOM, EU, ROWC / ROWS, "
                               "XVRS; the 'VAT codes compared' sheet sets each against the Access code"],
             ["Email", "Access, Address/Contact tab, Email (Statements)" + ("; else the statement address's email"
                                                                          if kind == "C" else "")],
             ["Notes", "Access, Notes tab" + (" (and notes on the account's addresses)" if kind == "C" else "")]]
    if kind == "C":
        lines.append(["queries email", "any email address written in the notes"])
    else:
        lines.append(["Bank details", "Access supplier bank details - CONFIDENTIAL, Finance only"])
    lines += [["Sage X3 (last column)", "yes = migrated; no = nothing open and no activity in the last two years, "
                                       "so not migrated (your two-year rule)"],
              [], ["Counts"]] + [[k, v] for k, v in sorted(n.items())]
    for line in lines:
        rm.append(line)
    rm["A1"].font = Font(bold=True, size=13)
    rm.column_dimensions["A"].width, rm.column_dimensions["B"].width = 24, 100
    wb.active = 1
    wb.save(out)
    return dict(n)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--accounts", required=True)
    ap.add_argument("--extras")
    ap.add_argument("--bank")
    ap.add_argument("--x3", help="an X3_exports folder with customers.json / suppliers.json (the tax rule Sage X3 holds)")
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
