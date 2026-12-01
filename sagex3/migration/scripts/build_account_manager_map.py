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
  * Report lines     - one row per key account (the label before the dash): the line the Daily Sales report adds up by,
                       which labels and people it covers, and YELLOW columns for its Sage X3 equivalent (2 Dec: for
                       Charlotte, whose report it is)
  * Questions        - the decisions the data raises (labels with no person or two people, two spellings of
                       "unassigned", EXCLUDE / Discontinued, trading customers with no label or no X3 code, sales lines
                       with no customer code), each with a YELLOW answer column
  * Checks           - customers whose CRM manager and sales label differ, customers with more than one label in the
                       last 24 months, and customers trading in the last 24 months with no X3 code
  * Read me          - what each column is, and which CRM columns were used
Sales lines with no customer code are counted on Questions, not listed as a customer (1 Dec check).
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
    """'RETAIL - A. PERSON' -> ('RETAIL', 'A. Person'): Access's labels are '<key account> - <person>' (1 Dec, first run).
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
    crm_sort2 = pick(cols, r"^UserSort2$")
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
    nocode = dict(inv=0, inv24=0, open=0, labels=Counter())   # sales lines with no customer code: counted, not a customer
    for r in g.get("LABEL", []):
        if len(r) < 4:
            continue
        src, code, label = r[0], r[1].strip().upper(), r[2].strip()
        n = int(float(r[3] or 0))
        n24 = int(float(r[4] or 0)) if len(r) > 4 and r[4] else 0
        if not code:
            nocode["inv" if src == "invoiced" else "open"] += n
            nocode["inv24"] += n24 if src == "invoiced" else 0
            nocode["labels"][label or "(none)"] += n
            continue
        x = lab[code][label]
        if len(r) > 7 and r[7] and code not in names:
            names[code] = r[7]
        if src == "invoiced":
            x["inv"] += n
            x["inv24"] += n24
            x["last"] = max(x["last"], r[6] if len(r) > 6 else "")
        else:
            x["open"] += n

    if crm:                      # which CRM column holds the account manager: the one that agrees most with the labels
        sales = {c: {k.lower() for k in v} for c, v in lab.items()}
        best, best_n = None, 0
        for col in cols:
            n = sum(1 for c, rec in crm.items() if (rec.get(col) or "").strip().lower() in sales.get(c, set()))
            if n > best_n:
                best, best_n = col, n
        if best and best_n >= max(10, len(crm) // 5):
            crm_mgr = best

    def main_label(code):
        ls = lab.get(code, {})
        if not ls:
            return "", []
        best = max(ls.items(), key=lambda kv: (kv[1]["inv24"] + kv[1]["open"], kv[1]["inv"], kv[1]["last"]))[0]
        return best, sorted(k for k in ls if k != best)

    codes = sorted((set(crm) | set(lab) | set(xref)) - {""})
    rows = []
    for c in codes:
        rec = crm.get(c, {})
        label, others = main_label(c)
        ls = lab.get(c, {})
        inv24 = sum(v["inv24"] for v in ls.values())
        rows.append(dict(code=c, name=(rec.get(crm_name, "") if crm_name else "") or names.get(c, ""), x3=xref.get(c, ""),
                         crm_mgr=(rec.get(crm_mgr, "") if crm_mgr else "").strip(), label=label,
                         assigned=" / ".join(x for x in ((rec.get(crm_assigned, "") if crm_assigned else "").strip(),
                                                         (rec.get(crm_sort2, "") if crm_sort2 else "").strip()) if x),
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
                "X3 sales rep (from Account managers)", "X3 sales rep - override", "Notes", "CRM assigned"],
               [12, 36, 12, 26, 26, 26, 11, 11, 10, 12, 18, 16, 30, 20],
               [[r["code"], r["name"], r["x3"], r["crm_mgr"], r["label"], r["others"], r["inv24"], r["last"], r["open"],
                 r["status"], "", "", "", r["assigned"]] for r in rows],
               yellow=(12, 13))
    for i in range(2, cu.max_row + 1):            # the rep follows the label; an override wins
        cu.cell(i, 11).value = (f'=IF(L{i}<>"",L{i},IF(E{i}="","",IFERROR(VLOOKUP(E{i},\'Account managers\'!$A$2:$I${n_am},'
                                f'9,FALSE),"")))')
    # Report lines: one per key account (case-insensitive), what Charlotte's report adds up by
    lines = defaultdict(lambda: dict(names=Counter(), labels=set(), people=set(), customers=0, active=0, inv24=0, open=0))
    for _, b in labels:
        main = b["names"].most_common(1)[0][0]
        acct, person = split_label(main)
        x = lines[acct.upper()]
        x["names"][acct] += b["customers"]
        x["labels"].add(main)
        if person:
            x["people"].add(person)
        for k in ("customers", "active", "inv24", "open"):
            x[k] += b[k]
    rl = sorted(lines.values(), key=lambda x: (-x["inv24"], x["names"].most_common(1)[0][0]))
    sheet(wb, "Report lines",
          ["Report line / key account (from the labels)", "Account manager labels it covers", "People on it",
           "Customers", "Of them trading in the last 24 months", "Invoice lines, 24 months", "Open order lines",
           "X3 report line (statistical group) code", "Keep / merge / leave out", "Notes"],
          [30, 44, 28, 11, 14, 12, 12, 20, 18, 36],
          [[x["names"].most_common(1)[0][0], "; ".join(sorted(x["labels"])), ", ".join(sorted(x["people"])) or "(no person)",
            x["customers"], x["active"], x["inv24"], x["open"], "", "", ""] for x in rl],
          yellow=(8, 9, 10))

    # Questions: the decisions the data raises
    pl = lambda n, w: f"{n:,} {w}{'' if n == 1 else 's'}"
    qs = [["Report lines", f"{len(rl)} key accounts, taken from the labels (the part before the dash) - see Report lines",
           "Do they match the lines on the Daily Sales Summary? (the report adds labels up with wildcards, so one line "
           "can cover several labels)"]]
    for _, b in labels:
        main = b["names"].most_common(1)[0][0]
        acct, person = split_label(main)
        up = main.upper()
        if not person and b["active"] and not any(w in up for w in ("UNASSIGNED", "NON-ASSIGNED", "EXCLUDE", "DISCONTINUED")):
            qs.append([main, f"{pl(b['customers'], 'customer')} ({b['active']} trading) have no person in their label",
                       "Who is their X3 sales rep?"])
        if person and re.search(r"/|&|\band\b", person):
            qs.append([main, f"Two people in one label: {person} ({pl(b['customers'], 'customer')})",
                       "One X3 sales rep (which?), or rep 1 and rep 2 on the customer?"])
    un = [b["names"].most_common(1)[0][0] for _, b in labels if re.search(r"UN-?ASSIGNED|NON-ASSIGNED", b["names"].most_common(1)[0][0], re.I)]
    if len(un) > 1:
        qs.append(["; ".join(un), "Two spellings of 'unassigned'", "The same thing? Merge them into one in X3?"])
    for _, b in labels:
        main = b["names"].most_common(1)[0][0]
        if re.search(r"EXCLUDE|DISCONTINUED", main, re.I):
            qs.append([main, f"{pl(b['customers'], 'customer')} ({b['active']} trading, {pl(b['inv24'], 'invoice line')} in 24 months)",
                       "What does it mean on the report (left out?) - and which X3 report line and rep do they get?"])
    people = defaultdict(set)
    for x in rl:
        for pe in x["people"]:
            people[pe.lower()].add(x["names"].most_common(1)[0][0])
    for pe, ls in sorted(people.items()):
        if len(ls) > 1:
            qs.append([pe.title(), f"On {len(ls)} report lines: {', '.join(sorted(ls))}",
                       "One X3 sales rep for the person, with the report line kept separately - right?"])
    gone = lambda r: bool(crm) and r["code"] not in crm and not r["name"]      # invoiced, but no longer a customer record
    nolabel = [r for r in rows if not r["label"] and not r["crm_mgr"] and (r["inv24"] or r["open"])]
    nox3 = [r for r in rows if (r["inv24"] or r["open"]) and not r["x3"]]
    if nolabel:
        ng = sum(1 for r in nolabel if gone(r))
        qs.append(["(see Checks)", f"{pl(len(nolabel), 'customer')} trading with no account manager in Access"
                   + (f" - {'all' if ng == len(nolabel) else ng} no longer in Access's customer list (no name either; "
                      f"last invoiced {max(r['last'] for r in nolabel)})" if ng else ""),
                   "Which account manager / report line? (if they're gone for good, none needed)"])
    if nox3:
        ng = sum(1 for r in nox3 if gone(r))
        qs.append(["(see Checks)", f"{pl(len(nox3), 'customer')} trading in the last 24 months with no X3 code"
                   + (f" ({ng} of them no longer in Access's customer list)" if ng else ""),
                   "Should the others be in X3? (they are not in the migration's customer list)"])
    if crm:
        idle = [r for r in rows if r["code"] in crm and not (r["inv"] or r["open"])]
        if idle:
            qs.append(["CRM only", f"{pl(len(idle), 'customer')} in the CRM with no sales at all in the sales views; "
                       f"{sum(1 for r in idle if r['x3'])} of them are in the X3 cross-reference",
                       "Nothing to decide for the report - for information (they keep their CRM label in the workbook)"])
    if crm_sort2:
        vals = Counter((crm[c].get(crm_sort2) or "").strip() for c in crm) - Counter({"": 10 ** 9})
        if vals:
            qs.append([f"CRM {crm_sort2}", "The CRM also marks each customer: "
                       + ", ".join(f"{k} ({v})" for k, v in vals.most_common()),
                       "Is this the 'Assigned' on your reports, and does it need carrying to X3? Are the odd spellings "
                       "the same as NON-ASSIGNED?"])
    if nocode["inv"] or nocode["open"]:
        qs.append(["(no customer code)", f"{pl(nocode['inv'], 'invoice line')} ({nocode['inv24']:,} in 24 months) and "
                   f"{pl(nocode['open'], 'open order line')} have no customer code in the sales views; labels on them: "
                   + ", ".join(f"{k} ({v})" for k, v in nocode["labels"].most_common(5)),
                   "Where do these come from in the report, and do they matter for X3?"])
    sheet(wb, "Questions", ["About", "What the data shows", "Question", "Answer"], [30, 70, 56, 40], qs, yellow=(4,))

    chk = []
    for r in rows:
        if r["crm_mgr"] and r["label"] and r["crm_mgr"].lower() != r["label"].lower():
            chk.append([r["code"], r["name"], "CRM account manager and sales label differ",
                        f"CRM: {r['crm_mgr']} / sales: {r['label']}"])
        if r["others24"]:
            chk.append([r["code"], r["name"], "more than one sales label in the last 24 months",
                        f"main: {r['label']}; also: {'; '.join(r['others24'])}"])
        why = (f"no longer in Access's customer list; last invoiced {r['last']}" if crm and r["code"] not in crm
               and not r["name"] else "")
        if (r["inv24"] or r["open"]) and not r["x3"]:
            chk.append([r["code"], r["name"], "trading in the last 24 months but no X3 code in the cross-reference", why])
        if not r["label"] and not r["crm_mgr"] and (r["inv24"] or r["open"]):
            chk.append([r["code"], r["name"], "trading but no account manager anywhere", why])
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
         f" (customer code {crm_code or '-'}, name {crm_name or '-'}, assigned {crm_assigned or '-'} / {crm_sort2 or '-'}).")
        if g.get("CRM") else "  CRM account manager: the CRM view was not read this time (see 'Not read' below).",
        "  Sales label: the 'Account Manager' the sales views give the customer's invoices and open orders - the label",
        "  the Daily Sales report adds up by. Where a customer has several, the one on most recent trade is shown.",
        "  X3 code: the migration's cross-reference (Access code -> X3 code).",
        "",
        f"Customers: {len(rows)}; account managers: {len(labels)}; report lines: {len(rl)}; questions: {len(qs)}; "
        f"checks: {len(chk)}.",
        "  'Other labels seen' is normally empty: the sales views give every line the customer's CURRENT label,",
        "  so a customer whose manager changed shows only the new one.",
    ] + ([f"Not read: {' / '.join(p)}" for p in problems] if problems else []):
        rm.append([line])
    rm.column_dimensions["A"].width = 120
    rm["A1"].font = Font(bold=True, size=13)
    path = out / "Account_manager_mapping.xlsx"
    wb.save(path)
    print(f"{len(rows)} customers, {len(labels)} account managers, {len(rl)} report lines, {len(qs)} questions, "
          f"{len(chk)} checks -> {path}")
    if not any(names.values()) and not crm:
        print("NOTE: no customer names in this extract - re-run the current customer_account_managers.sql for them")
    print(f"CRM columns used: code={crm_code} name={crm_name} manager={crm_mgr} status={crm_status} "
          f"assigned={crm_assigned}/{crm_sort2}")
    for p in problems:
        print("NOT READ:", " / ".join(p))


if __name__ == "__main__":
    main()
