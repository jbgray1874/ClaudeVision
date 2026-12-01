"""
build_account_manager_map.py - Access customers and their account managers, for mapping to Sage X3 sales reps
(data action MIG-AM, 1 Dec 2026).

James (1 Dec): "a list from Access Supply Chain of Customers and how they are attached to Account Managers. We will
need to map these to Sage X3."

Input: the output of sql/customer_account_managers.sql (READ ONLY), saved from SSMS with Results To File.
Output: Account_manager_mapping.xlsx
  * Account managers - one row per account-manager label: how many customers and how much recent trade carry it, and
                       YELLOW columns for the Sage X3 sales rep code / name each one becomes (fill these in once)
  * Customers        - one row per Access customer: its X3 code, the CRM account manager, the label the sales views
                       give it (the one the Daily Sales report adds up by), recent trade, and the X3 sales rep it gets
                       (looked up from the Account managers sheet, or typed in the yellow override column)
  * Checks           - customers whose CRM manager and sales label differ, customers with more than one label in the
                       last 24 months, and customers trading in the last 24 months with no X3 code
  * Read me          - what each column is, and which CRM columns were used
Nothing is guessed: a label is taken as Access gives it (spaces trimmed); the CRM columns used are named on Read me.
The workbook holds customer names: keep it out of git.

    python build_account_manager_map.py customer_account_managers.txt --out <folder>
"""
import argparse
import re
from collections import Counter, defaultdict
from pathlib import Path


def read_grids(path):
    grids = defaultdict(list)
    raw = Path(path).read_bytes()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig", errors="replace")
    for line in text.replace("\r\n", "\n").split("\n"):
        cells = line.split("\t")
        g = cells[0].strip()
        if not g or g == "grid" or set(g) <= {"-"}:
            continue
        grids[g].append([("" if c.strip() == "NULL" else c.strip()) for c in cells[1:]])
    return grids


def pick(cols, *patterns):
    """The first column whose name matches one of the patterns, tried in order."""
    for p in patterns:
        for c in cols:
            if re.search(p, c, re.I):
                return c
    return None


NO_PERSON = {"UNASSIGNED", "NON-ASSIGNED", "OTHER", "EXCLUDE", "DISCONTINUED", ""}


def split_label(label):
    """'M&S - A. MORRANS' -> ('M&S', 'A. Morrans'): Access's labels are '<key account> - <person>' (1 Dec, first run).
    No person ('OTHER - UNASSIGNED', 'EXCLUDE') -> (label part, '')."""
    m = re.match(r"^\s*(.*?)\s*[-\u2013]\s*(.+?)\s*$", label or "")           # at the first dash
    if not m:
        return (label or "").strip(), ""
    acct, person = m.group(1).strip(), m.group(2).strip()
    if person.upper() in NO_PERSON or not re.search(r"[A-Za-z]", person):
        return label.strip(), ""
    return acct, person.title() if person.isupper() else person


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("extract", help="customer_account_managers.sql's output")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    g = read_grids(a.extract)
    if not (g.get("LABEL") or g.get("CRM")):
        raise SystemExit(f"{a.extract}: no LABEL or CRM rows - was customer_account_managers.sql run and saved with "
                         "Results To File (tab delimited)?")
    problems = [r for r in g.get("CHECK", []) if r and r[0] != "as at"]
    as_at = next((r[1] for r in g.get("CHECK", []) if r and r[0] == "as at" and len(r) > 1), "")

    # the CRM view, read by its column names
    cols = [r[2] for r in sorted(g.get("COLUMN", []), key=lambda r: int(r[1]) if r[1].isdigit() else 0) if len(r) > 2]
    crm_code = pick(cols, r"^(AC_?)?(CUS_?)?CODE$", r"ACC(OUNT)?_?(CODE|NO)$", r"^ACCOUNT$", r"CODE")
    crm_name = pick(cols, r"^(AC_?)?(CUS(TOMER)?_?)?NAME$", r"ACC(OUNT)?_?NAME", r"NAME")
    crm_mgr = pick(cols, r"^SalesAnalysisName$", r"MANAGER", r"ANALYSIS", r"(^|_)REP($|_)", r"SALES_?PERSON")
    crm_assigned = pick(cols, r"^AssignedToName$", r"ASSIGNED")
    crm_status = pick(cols, r"^(AC_?)?STATUS$", r"^OnStop$")
    if g.get("CRM") and not crm_code:
        raise SystemExit("STOP: can't tell which CRM column is the customer code. Columns: " + ", ".join(cols))
    crm = {}
    for r in g.get("CRM", []):
        rec = dict(zip(cols, r))
        code = (rec.get(crm_code) or "").strip().upper()
        if code:
            crm[code] = rec

    xref = {}
    for r in g.get("XREF", []):
        if len(r) >= 2 and r[0]:
            xref[r[0].strip().upper()] = r[1].strip()

    # the sales views' labels, per customer
    lab = defaultdict(lambda: defaultdict(lambda: dict(inv=0, inv24=0, open=0, last="")))
    names = {}                                   # the customer's name from the sales views (when the CRM isn't read)
    for r in g.get("LABEL", []):
        if len(r) < 4:
            continue
        src, code, label = r[0], r[1].strip().upper(), r[2].strip()
        n = int(float(r[3] or 0))
        n24 = int(float(r[4] or 0)) if len(r) > 4 and r[4] else 0
        x = lab[code][label]
        if len(r) > 7 and r[7] and code not in names:
            names[code] = r[7]
        if src == "invoiced":
            x["inv"] += n
            x["inv24"] += n24
            x["last"] = max(x["last"], r[6] if len(r) > 6 else "")
        else:
            x["open"] += n

    def main_label(code):
        ls = lab.get(code, {})
        if not ls:
            return "", []
        best = max(ls.items(), key=lambda kv: (kv[1]["inv24"] + kv[1]["open"], kv[1]["inv"], kv[1]["last"]))[0]
        return best, sorted(k for k in ls if k != best)

    codes = sorted(set(crm) | set(lab) | set(xref))
    rows = []
    for c in codes:
        rec = crm.get(c, {})
        label, others = main_label(c)
        ls = lab.get(c, {})
        inv24 = sum(v["inv24"] for v in ls.values())
        rows.append(dict(code=c, name=(rec.get(crm_name, "") if crm_name else "") or names.get(c, ""), x3=xref.get(c, ""),
                         crm_mgr=(rec.get(crm_mgr, "") if crm_mgr else "").strip(), label=label,
                         assigned=(rec.get(crm_assigned, "") if crm_assigned else "").strip(),
                         others="; ".join(others), inv=sum(v["inv"] for v in ls.values()), inv24=inv24,
                         last=max((v["last"] for v in ls.values()), default=""),
                         open=sum(v["open"] for v in ls.values()),
                         status=rec.get(crm_status, "") if crm_status else "",
                         others24=[k for k, v in ls.items() if k != label and (v["inv24"] or v["open"])]))

    # one row per label, case-insensitively (the Daily Sales report ignores case too)
    by_label = defaultdict(lambda: dict(names=Counter(), customers=0, active=0, inv24=0, open=0))
    for r in rows:
        for name in [r["label"]] + ([r["crm_mgr"]] if r["crm_mgr"] and r["crm_mgr"].lower() != r["label"].lower() else []):
            if not name:
                continue
            b = by_label[name.lower()]
            b["names"][name] += 1
            if name == r["label"]:
                b["customers"] += 1
                b["active"] += bool(r["inv24"] or r["open"])
                b["inv24"] += r["inv24"]
                b["open"] += r["open"]

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    F = lambda c: PatternFill("solid", fgColor=c)
    HDR, YEL = F("282928"), F("FFF6C7")

    def sheet(wb, title, head, widths, data, yellow=()):
        ws = wb.create_sheet(title)
        ws.append(head)
        for j, w in enumerate(widths, 1):
            c = ws.cell(1, j)
            c.font, c.fill = Font(bold=True, color="F5D947"), HDR
            c.alignment = Alignment(wrap_text=True, vertical="center")
            ws.column_dimensions[get_column_letter(j)].width = w
        ws.row_dimensions[1].height = 30
        for d in data:
            ws.append(d)
        for j in yellow:
            ws.cell(1, j).fill, ws.cell(1, j).font = F("F5D947"), Font(bold=True, color="1D1E1D")
            for i in range(2, ws.max_row + 1):
                ws.cell(i, j).fill = YEL
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = ws.dimensions
        return ws

    wb = Workbook()
    wb.remove(wb.active)
    labels = sorted(by_label.items(), key=lambda kv: (-kv[1]["active"], kv[0]))
    am = sheet(wb, "Account managers",
               ["Account manager label (as Access gives it)", "Other spellings in Access", "Customers (sales label)",
                "Of them trading in the last 24 months", "Invoice lines, 24 months", "Open order lines",
                "Key account / report line (from the label)", "Person (from the label)",
                "X3 sales rep code", "X3 sales rep name", "Notes"],
               [32, 26, 12, 14, 12, 12, 22, 18, 16, 22, 36],
               [[b["names"].most_common(1)[0][0], "; ".join(n for n, _ in b["names"].most_common()[1:]), b["customers"],
                 b["active"], b["inv24"], b["open"], *split_label(b["names"].most_common(1)[0][0]), "", "", ""]
                for _, b in labels],
               yellow=(9, 10, 11))
    n_am = am.max_row
    cu = sheet(wb, "Customers",
               ["Access code", "Customer", "X3 code", "CRM account manager", "Sales label (Daily Sales report)",
                "Other labels seen", "Invoice lines, 24 months", "Last invoice", "Open order lines", "CRM status",
                "X3 sales rep (from Account managers)", "X3 sales rep - override", "Notes", "CRM assigned to"],
               [12, 36, 12, 26, 26, 26, 11, 11, 10, 12, 18, 16, 30, 20],
               [[r["code"], r["name"], r["x3"], r["crm_mgr"], r["label"], r["others"], r["inv24"], r["last"], r["open"],
                 r["status"], "", "", "", r["assigned"]] for r in rows],
               yellow=(12, 13))
    for i in range(2, cu.max_row + 1):            # the rep follows the label; an override wins
        cu.cell(i, 11).value = (f'=IF(L{i}<>"",L{i},IF(E{i}="","",IFERROR(VLOOKUP(E{i},\'Account managers\'!$A$2:$I${n_am},'
                                f'9,FALSE),"")))')
    chk = []
    for r in rows:
        if r["crm_mgr"] and r["label"] and r["crm_mgr"].lower() != r["label"].lower():
            chk.append([r["code"], r["name"], "CRM account manager and sales label differ",
                        f"CRM: {r['crm_mgr']} / sales: {r['label']}"])
        if r["others24"]:
            chk.append([r["code"], r["name"], "more than one sales label in the last 24 months",
                        f"main: {r['label']}; also: {'; '.join(r['others24'])}"])
        if (r["inv24"] or r["open"]) and not r["x3"]:
            chk.append([r["code"], r["name"], "trading in the last 24 months but no X3 code in the cross-reference", ""])
        if not r["label"] and not r["crm_mgr"] and (r["inv24"] or r["open"]):
            chk.append([r["code"], r["name"], "trading but no account manager anywhere", ""])
    sheet(wb, "Checks", ["Access code", "Customer", "Check", "Detail"], [12, 36, 52, 60], chk)
    rm = wb.create_sheet("Read me", 0)
    for line in [
        "Access customers and their account managers - for mapping to Sage X3 sales reps (MIG-AM)",
        f"From customer_account_managers.sql, run {as_at or '(date not in the file)'}. Read only.",
        "",
        "How to use it:",
        "  1. Account managers: fill the yellow X3 sales rep code (and name) once per account manager label.",
        "     Access's labels are '<key account> - <person>': the person is suggested as the sales rep, the key account",
        "     is the Daily Sales report line (in X3 likely a customer statistical group - to agree with Acuity).",
        "     Labels in capitals and mixed case are one row (the Daily Sales report ignores case too).",
        "  2. Customers: the X3 sales rep then fills in from the label. Type in the override column where a",
        "     customer should have a different rep.",
        "  3. Look at Checks: where the CRM and the sales label disagree, decide which is right.",
        "",
        "Where the account manager comes from:",
        (f"  CRM account manager: the CRM account view, column {crm_mgr or '(none found)'}"
         f" (customer code {crm_code or '-'}, name {crm_name or '-'}, assigned to {crm_assigned or '-'}).")
        if g.get("CRM") else "  CRM account manager: the CRM view was not read this time (see 'Not read' below).",
        "  Sales label: the 'Account Manager' the sales views give the customer's invoices and open orders - the label",
        "  the Daily Sales report adds up by. Where a customer has several, the one on most recent trade is shown.",
        "  X3 code: the migration's cross-reference (Access code -> X3 code).",
        "",
        f"Customers: {len(rows)}; account managers: {len(labels)}; checks: {len(chk)}.",
    ] + ([f"Not read: {' / '.join(p)}" for p in problems] if problems else []):
        rm.append([line])
    rm.column_dimensions["A"].width = 120
    rm["A1"].font = Font(bold=True, size=13)
    path = out / "Account_manager_mapping.xlsx"
    wb.save(path)
    print(f"{len(rows)} customers, {len(labels)} account managers, {len(chk)} checks -> {path}")
    print(f"CRM columns used: code={crm_code} name={crm_name} manager={crm_mgr} status={crm_status}")
    for p in problems:
        print("NOT READ:", " / ".join(p))


if __name__ == "__main__":
    main()
