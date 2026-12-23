"""Daily Sales & Invoice Report - Finance's spreadsheet rebuilt as code on SAGE X3 ONLY (James, 1 Dec: "in the same way
we've built the solutions for Sage X3 ONLY, this needs also to be a Sage X3 only solution"). Like Live Orders and
Estimate -> X3 it reads Sage X3 (read-only) and never Access SupplyChain. Today's Access spreadsheet was studied only
to learn the rules (below; its queries are kept in access_reference/ as the record). Tested on We are SDI / SDI Mig;
live Sage X3 from go-live.

What the spreadsheet does (reverse-engineered 29 Nov 2026 from Daily_Sales__Invoice_Report_Automated.xlsx):
  * four Power Query tabs read SQL Server SDILive (Access SupplyChain), read-only:
      OS Orders  <- dbo.UDEF_AOI_OUTSTANDING_SALES_ORDERS_V2   (open order lines; Sales Year/Month = customer date)
      Invoiced   <- dbo.UDEF_SALES_HISTORY_VIEW_V2  [Period year]='C' AND [Year]=<year>  (NET Value = Adjusted Nett)
      DNI        <- dbo.UDEF_DNI  [Del Status]='DNI'           (delivered, not yet invoiced)
      POR_TBL    <- dbo.POR_TBL  POR_ORDER_DATE > 1 Jan <year>  (purchase order lines, + a Delivery Status)
  * Summary: one row per report line (an account manager / key account). Each figure is a SUMIFS on the
    Account Manager label, with Excel's wildcards ("XX*") and no case:
      Loaded   = OS Orders OS Value (Sales Year/Month = the month) + Invoiced NET Value (Period = the month)
      Invoiced = Invoiced NET Value (Period = the month)
      DNI      = DNI OS Value (Del Year/Month = the month)
      Total    = Invoiced - rebates      AM gross = Invoiced + rebates
    Forecast comes from the SharePoint forecast workbook; rebates are typed in by Finance (FINANCE ONLY).
  * The reporting month is this month from its first working day, else last month.
  * Month end: someone pastes the month's figures as values into a history block. This code keeps a snapshot of
    every month it reports instead, so a closed month is frozen automatically.

Commands (run on the server; nothing here reads Access or writes to X3):
  prove <workbook.xlsx> --config <json>     check the rules: rebuild the Summary from a copy of today's spreadsheet
                                            (its own saved tabs) and compare to the penny - a test of the logic only
  config <workbook.xlsx> --out <json>       take Finance's own inputs - report lines, criteria, forecast, rebates,
                                            budget and closed months - from the spreadsheet into the PRIVATE
                                            settings file (never in git)
  labels <mapping.xlsx>                     each X3 customer's report line, from the account manager mapping (MIG-AM,
                                            SCRUM-373: X3 code -> label), until Sage X3 holds the sales rep and the
                                            report line on the customer itself
  x3 --env uat|mig --out <folder>           build from Sage X3's newest pull (open SO lines and PO lines today;
                                            invoices and deliveries once their X3 data names are confirmed), with the
                                            old Access numbers beside X3's from the legacy-number register (built
                                            from the migration files after the go-live load - not from Access)

The private settings file (default C:\\ProgramData\\SDI\\daily_sales.json, or DAILY_SALES_CONFIG) holds customer
names, forecast and rebates. It is finance data: never in git, Jira, email or screenshots.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
CONFIG = Path(os.environ.get("DAILY_SALES_CONFIG", r"C:\ProgramData\SDI\daily_sales.json"))

# The data tabs, with the spreadsheet's own column names and order. Access-number columns come after them.
TABS = {
    "OS Orders": ["Sales Year", "Sales Month", "Account Manager", "Cus Code", "Customer Name", "OS Value",
                  "SO Number", "Order Qty", "Assigned", "Curr", "Order Number", "Part Code", "Description",
                  "Project code", "WO Num", "Booked in", "Stock level", "Allocated", "Qty Delivered", "Balance",
                  "Customer Date", "Del Status"],
    "Invoiced": ["Period", "Account Manager", "Cus Code", "Customer Name", "NET Value", "Type", "Inv No",
                 "Part Code", "SO Number", "Order No", "Date"],
    "DNI": ["Del Year", "Del Month", "Account Manager", "Cus Code", "Customer Name", "OS Value", "SO Number", "PO No",
            "Proc Code", "Part Code", "Order Qty", "Qty Delivered", "Qty Invoiced", "Balance", "Description",
            "Project code", "Customer Date", "OS Curr", "Del Status"],
    "POR_TBL": ["SO Number", "Project Number", "PO Number", "WO Number", "POR_CREATED", "POR_DUE_DATE",
                "POR_PART_ONLY", "POR_C1", "POR_C2", "POR_VAL", "Supplier Code", "POR_QTY_ORDERED",
                "POR_QTY_DELIVERED", "POR_ORDER_DATE", "POR_QTY_INVOICED", "POR_CURR_CODE", "POR_FORN_PRICE",
                "POR_UOO_QTY_DELIVERED", "Delivery Status"],
}
# On the X3 build each tab also shows the old number beside X3's, from the legacy-number register.
ACCESS_COLS = {"OS Orders": ["Access SO Number"], "Invoiced": ["Access Inv No", "Access SO Number"],
               "DNI": ["Access SO Number"], "POR_TBL": ["Access PO Number", "Access SO Number", "Access WO Number"]}

# What each Summary figure adds up: tab, value column, year column (None = the tab holds one year), month column
SUMS = {"os": ("OS Orders", "OS Value", "Sales Year", "Sales Month"),
        "inv": ("Invoiced", "NET Value", None, "Period"),
        "dni": ("DNI", "OS Value", "Del Year", "Del Month")}
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


# ---------------------------------------------------------------------------------------------- the rules
def like(value, pattern) -> bool:
    """An Excel SUMIFS text criterion: whole value, no case, * = anything, ? = one character, ~ escapes."""
    out, i, p = "", 0, str(pattern)
    while i < len(p):
        ch = p[i]
        if ch == "~" and i + 1 < len(p):
            out, i = out + re.escape(p[i + 1]), i + 2
            continue
        out += ".*" if ch == "*" else "." if ch == "?" else re.escape(ch)
        i += 1
    return re.fullmatch(out, "" if value is None else str(value), re.I | re.S) is not None


def num(v) -> float:
    if v in (None, ""):
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def report_month(today: dt.date) -> tuple[int, int]:
    """=IF(TODAY()>=WORKDAY(EOMONTH(TODAY(),-1),1),TODAY(),EOMONTH(TODAY(),-1)): this month from its first working
    day (Mon-Fri; the spreadsheet gives WORKDAY no holiday list), otherwise last month."""
    first = today.replace(day=1)
    while first.weekday() >= 5:
        first += dt.timedelta(days=1)
    if today >= first:
        return today.year, today.month
    last = today.replace(day=1) - dt.timedelta(days=1)
    return last.year, last.month


def label_of(y: int, m: int) -> str:
    return f"{MONTHS[m - 1]} {y % 100:02d}"


def month_of(label: str) -> tuple[int, int] | None:
    """'NOV 26' / 'NOVEMBER 26' / 'JULY 26' -> (2026, 11)."""
    m = re.match(r"\s*([A-Za-z]{3})[A-Za-z]*\s+(\d{2})\s*$", str(label or ""))
    if not m or m.group(1).upper() not in MONTHS:
        return None
    return 2000 + int(m.group(2)), MONTHS.index(m.group(1).upper()) + 1


def sumif(data, what, crit, y, m, month_op="="):
    tab, val, ycol, mcol = SUMS[what]
    total = 0.0
    for r in data.get(tab, []):
        if ycol and r.get(ycol) != y:
            continue
        # Invoiced holds no year column (the query keeps the current year only), so the spreadsheet's months ahead
        # in NEXT year leave invoices out (JAN 27 = open orders only). The invoice date's year does the same here.
        if not ycol and isinstance(r.get("Date"), (dt.date, dt.datetime)) and r["Date"].year != y:
            continue
        rm = r.get(mcol)
        if month_op == "=" and rm != m or month_op == "<=" and not (isinstance(rm, (int, float)) and rm <= m):
            continue
        if any(like(r.get("Account Manager"), c) for c in crit):
            total += num(r.get(val))
    return total


def _pick(d: dict, y: int, m: int, label: str) -> float:
    return num((d or {}).get(f"{y:04d}-{m:02d}", {}).get(label))


def current_block(data, conf, y, m):
    """The reporting month: Forecast (frozen), Loaded, Rebates, Invoiced, DNI, Total, AM gross - per line."""
    rows = []
    for ln in conf["lines"]:
        c = ln["criteria"]
        e = _pick(conf.get("rebates"), y, m, ln["label"])
        f = sumif(data, "inv", c["invoiced"], y, m)
        rows.append(dict(label=ln["label"], forecast=_pick(conf.get("forecast"), y, m, ln["label"]),
                         loaded=sumif(data, "os", c["loaded_os"], y, m) + sumif(data, "inv", c["loaded_inv"], y, m),
                         rebates=e, invoiced=f, dni=sumif(data, "dni", c["dni"], y, m), total=f - e, gross=f + e))
    ns = conf.get("non_sales")
    if ns:
        f = sumif(data, "inv", ns["invoiced"], y, m)
        rows.append(dict(label=ns["label"], non_sales=True, forecast=0, loaded=0, rebates=0, invoiced=f, dni=0,
                         total=f, gross=f))
    sales = [r for r in rows if not r.get("non_sales")]
    tot = {k: sum(r[k] for r in sales) for k in ("forecast", "loaded", "rebates")}
    tot.update({k: sum(r[k] for r in rows) for k in ("invoiced", "dni", "total", "gross")})
    # 'Cumulative outstanding Invoicing & DNI': open order lines already delivered (Del Status DNI) with a customer
    # date up to this month, and every DNI line - both shown negative, as the spreadsheet does
    cum = dict(invoiced=-sum(num(r.get("OS Value")) for r in data.get("OS Orders", [])
                             if r.get("Sales Year") == y and isinstance(r.get("Sales Month"), (int, float))
                             and r.get("Sales Month") <= m and like(r.get("Del Status"), "DNI")),
               dni=-sum(num(r.get("OS Value")) for r in data.get("DNI", [])),
               total=sum(r["total"] for r in sales))
    return dict(year=y, month=m, label=label_of(y, m), rows=rows, total=tot, cumulative=cum)


def forward_block(data, conf, y, m):
    """A month ahead: Forecast, Loaded, estimated rebates, Sales less rebate."""
    rows = []
    for ln in conf["lines"]:
        c = ln["criteria"]
        d = sumif(data, "os", c["loaded_os"], y, m) + sumif(data, "inv", c["loaded_inv"], y, m)
        e = _pick(conf.get("rebates"), y, m, ln["label"])
        rows.append(dict(label=ln["label"], forecast=_pick(conf.get("forecast"), y, m, ln["label"]), loaded=d,
                         rebates=e, less_rebate=d - e))
    tot = {k: sum(r[k] for r in rows) for k in ("forecast", "loaded", "rebates", "less_rebate")}
    return dict(year=y, month=m, label=label_of(y, m), rows=rows, total=tot)


def add_months(y, m, k):
    i = y * 12 + (m - 1) + k
    return i // 12, i % 12 + 1


def _non_sales(h, k):
    return sum(num(r.get(k)) for r in h.get("rows", []) if "non sales" in str(r.get("label", "")).lower())


def build(data, conf, today=None, ahead=3, typed_112=False):
    """The whole Summary: headline, the reporting month, the months ahead and the closed months (history).
    typed_112: also take off the 112 typed into the spreadsheet's 'Sales Forecast FY' formula (F5) - only to prove
    the rebuild against the spreadsheet; it looks like a typing slip and is for Finance to confirm."""
    y, m = report_month(today or dt.date.today())
    cur = current_block(data, conf, y, m)
    fwd = [forward_block(data, conf, *add_months(y, m, k)) for k in range(1, ahead + 1)]
    hist = {k: v for k, v in (conf.get("history") or {}).items() if k < f"{y:04d}-{m:02d}"}
    fy = [v for k, v in hist.items() if k.startswith(f"{y:04d}-")]
    fy_fwd = [b for b in fwd if b["year"] == y]
    ht = lambda h, k: num(h.get("total", {}).get(k))
    head = {
        "Total Sales YTD": sum(ht(h, "total") for h in fy) + cur["total"]["total"],
        "Sales Loaded YTD": sum(ht(h, "loaded") - ht(h, "rebates") for h in fy)
                            + cur["total"]["loaded"] - cur["total"]["rebates"],
        # past months' AM gross without non-sales income + this month's and the rest of the year's forecast
        "Sales Forecast FY": sum(ht(h, "gross") - _non_sales(h, "gross") for h in fy) + cur["total"]["forecast"]
                             + sum(b["total"]["forecast"] for b in fy_fwd) - (112 if typed_112 else 0),
        "Sales Loaded FY": sum(ht(h, "loaded") - ht(h, "rebates") for h in fy)
                           + cur["total"]["loaded"] - cur["total"]["rebates"]
                           + sum(b["total"]["less_rebate"] for b in fy_fwd),
    }
    head["Loaded Vs Budget FY"] = head["Sales Loaded FY"] - num(conf.get("budget_fy"))
    return dict(month=cur["label"], headline=head, current=cur, ahead=fwd, history=hist)


def snapshot(rep, folder: Path):
    """Keep this month's figures (overwritten through the month): the last one of a closed month is its history -
    the automatic version of the spreadsheet's copy-and-paste-values at month end."""
    cur = rep["current"]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"month_{cur['year']:04d}-{cur['month']:02d}.json").write_text(json.dumps(cur, indent=1))


def history_from(folder: Path, conf):
    h = dict(conf.get("history") or {})
    for f in sorted(folder.glob("month_*.json")):
        h[f.stem[6:]] = json.loads(f.read_text())
    return h


# ---------------------------------------------------------------------------------------------- the spreadsheet
def _sumifs_calls(formula: str):
    """[(tab, [criteria strings])] for each SUMIFS in an Excel formula."""
    out, s = [], str(formula or "")
    for mt in re.finditer(r"SUMIFS\(", s, re.I):
        i, depth = mt.end(), 1
        while i < len(s) and depth:
            depth += {"(": 1, ")": -1}.get(s[i], 0)
            i += 1
        body = s[mt.end():i - 1]
        tab = re.match(r"\s*('([^']+)'|(\w+))!", body)
        lits = [x for x in re.findall(r'"([^"]*)"', body) if x not in ("1 ", "") and not x.startswith("<=")]
        out.append(((tab.group(2) or tab.group(3)) if tab else "", lits[-1:]))
    return out


def _crit(formula, tab):
    return [c for t, cs in _sumifs_calls(formula) if t == tab for c in cs]


def read_workbook(path):
    """The four data tabs of the spreadsheet (cached values) in the same shape as the Access / X3 reads."""
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True, read_only=True)
    data = {}
    for tab, cols in TABS.items():
        if tab not in wb.sheetnames:
            continue
        it = wb[tab].iter_rows(values_only=True)
        head = None
        for r in it:
            if r and sum(1 for c in r if c in cols) >= 3:
                head = list(r)
                break
        data[tab] = [dict(zip(head, r)) for r in it if r and any(v is not None for v in r)] if head else []
    return data


_GRIDS = {}


def summary_grid(path, values):
    """The Summary tab as {(row, col): cell} - formulas (values=False) or Excel's saved results (values=True).
    Read-only and the Summary tab only: the data tabs (20,000+ rows) are never parsed for this, so it takes seconds."""
    k = (str(Path(path).resolve()), Path(path).stat().st_mtime, values)
    if k not in _GRIDS:
        from openpyxl import load_workbook
        wb = load_workbook(path, data_only=values, read_only=True)
        g = {}
        for row in wb["Summary"].iter_rows():
            for c in row:
                if getattr(c, "value", None) is not None:
                    g[(c.row, c.column)] = c.value
        wb.close()
        _GRIDS[k] = g
    return _GRIDS[k]


class _Grid:
    def __init__(self, g):
        self.g, self.max_row = g, max((r for r, _ in g), default=0)

    def __call__(self, r, c):
        return self.g.get((r, c))


def config_from_workbook(path):
    """Report lines and their criteria, forecast, rebates, budget and history from today's spreadsheet."""
    f, v = _Grid(summary_grid(path, False)), _Grid(summary_grid(path, True))

    class wf:                                            # the few places below that ask for the sheet's size
        max_row = f.max_row
    conf = dict(budget_fy=num(v(1, 10)), lines=[], non_sales=None, forecast={}, rebates={}, history={},
                source=f"{Path(path).name} (read {dt.date.today().isoformat()})")
    blocks = []
    for r in range(1, wf.max_row + 1):
        c, e = str(f(r, 3) or ""), str(f(r, 6) or "")
        if re.match(r"Forecast(ed)? Sales", c) and f(r, 4) == "Loaded Sales":
            # the reporting month is the block whose month is a formula (B10); a month pasted at month end keeps its
            # '(FROZEN)' heading but holds values - that is history. A month ahead has 'Sales Less Est Rebate'.
            kind = "current" if str(f(r, 2) or "").startswith("=") else \
                "forward" if e.startswith("Sales Less") else "history"
            blocks.append((r, kind))
    for r0, kind in blocks:
        ym = month_of(v(r0, 2))
        rows, r = [], r0 + 1
        while r <= wf.max_row and str(f(r, 2) or "").strip() not in ("Total SDI", ""):
            rows.append(r)
            r += 1
        total_row = r
        key = f"{ym[0]:04d}-{ym[1]:02d}" if ym else None
        if kind == "current":
            for rr in rows:
                label = str(f(rr, 2)).strip()
                if "non sales" in label.lower():
                    conf["non_sales"] = dict(label=label, invoiced=_crit(f(rr, 6), "Invoiced"))
                    continue
                conf["lines"].append(dict(label=label, criteria=dict(
                    loaded_os=_crit(f(rr, 4), "OS Orders"), loaded_inv=_crit(f(rr, 4), "Invoiced"),
                    invoiced=_crit(f(rr, 6), "Invoiced"), dni=_crit(f(rr, 7), "DNI"))))
        labels = [ln["label"] for ln in conf["lines"]]
        if kind in ("current", "forward") and key:
            sales_rows = [rr for rr in rows if "non sales" not in str(f(rr, 2)).lower()]
            for i, rr in enumerate(sales_rows[:len(labels)]):
                if isinstance(v(rr, 3), (int, float)):
                    conf["forecast"].setdefault(key, {})[labels[i]] = v(rr, 3)
                if isinstance(v(rr, 5), (int, float)):
                    conf["rebates"].setdefault(key, {})[labels[i]] = v(rr, 5)
        if kind == "history" and key:
            hrows = [dict(label=str(f(rr, 2)).strip(), forecast=num(v(rr, 3)), loaded=num(v(rr, 4)),
                          rebates=num(v(rr, 5)), invoiced=num(v(rr, 6)), dni=num(v(rr, 7)), total=num(v(rr, 8)),
                          gross=num(v(rr, 9))) for rr in rows]
            conf["history"][key] = dict(year=ym[0], month=ym[1], label=label_of(*ym), rows=hrows, frozen=True,
                                        total=dict(forecast=num(v(total_row, 3)), loaded=num(v(total_row, 4)),
                                                   rebates=num(v(total_row, 5)), invoiced=num(v(total_row, 6)),
                                                   dni=num(v(total_row, 7)), total=num(v(total_row, 8)),
                                                   gross=num(v(total_row, 9))))
    return conf, blocks


def prove(path, conf_path=None):
    """Rebuild the Summary from the workbook's own tabs and compare with the figures Excel saved, to the penny.
    Returns {checked, same, different: [...], month, note}."""
    own, blocks = config_from_workbook(path)
    conf = json.loads(Path(conf_path).read_text()) if conf_path else own
    data = read_workbook(path)
    v = _Grid(summary_grid(path, True))
    checked, bad = 0, []

    def cmp(where, ours, theirs):
        nonlocal checked
        checked += 1
        if abs(num(ours) - num(theirs)) >= 0.005:
            bad.append(dict(where=where, ours=round(num(ours), 2), spreadsheet=round(num(theirs), 2),
                            difference=round(num(ours) - num(theirs), 2)))

    for r0, kind in blocks:
        ym = month_of(v(r0, 2))
        if kind == "history" or not ym:
            continue
        rows, r = [], r0 + 1
        while str(v(r, 2) or "").strip() not in ("Total SDI", ""):
            rows.append(r)
            r += 1
        if kind == "current":
            b = current_block(data, conf, *ym)
            for rr, ours in zip(rows, b["rows"]):
                for col, k in ((4, "loaded"), (6, "invoiced"), (7, "dni"), (8, "total"), (9, "gross")):
                    if not ours.get("non_sales") or k in ("invoiced", "total"):
                        cmp(f"{b['label']} {ours['label']} {k}", ours[k], v(rr, col))
            for col, k in ((4, "loaded"), (6, "invoiced"), (7, "dni"), (8, "total"), (9, "gross")):
                cmp(f"{b['label']} Total SDI {k}", b["total"][k], v(r, col))
            cmp(f"{b['label']} cumulative outstanding (invoicing)", b["cumulative"]["invoiced"], v(r + 1, 6))
            cmp(f"{b['label']} cumulative outstanding (DNI)", b["cumulative"]["dni"], v(r + 1, 7))
        else:
            b = forward_block(data, conf, *ym)
            for rr, ours in zip(rows, b["rows"]):
                cmp(f"{b['label']} {ours['label']} loaded", ours["loaded"], v(rr, 4))
                cmp(f"{b['label']} {ours['label']} less rebate", ours["less_rebate"], v(rr, 6))
            cmp(f"{b['label']} Total SDI loaded", b["total"]["loaded"], v(r, 4))
    cur = next((month_of(v(r0, 2)) for r0, k in blocks if k == "current"), None)
    if cur:   # the headline, on the month the spreadsheet was saved in
        rep = build(data, conf, today=dt.date(cur[0], cur[1], 28), typed_112=True)
        for i, k in enumerate(["Total Sales YTD", "Sales Loaded YTD", "Sales Forecast FY", "Sales Loaded FY",
                               "Loaded Vs Budget FY"], start=3):
            cmp(f"headline {k}", rep["headline"][k], v(i, 6))
    return dict(checked=checked, same=checked - len(bad), different=bad,
                month=label_of(*cur) if cur else "", rows={t: len(r) for t, r in data.items()},
                note="The spreadsheet's 'Sales Forecast FY' (F5) also takes off a typed 112. The check includes it; "
                     "the report itself leaves it out until Finance confirms what it is for.")


def print_proof(res):
    print("Note: " + res["note"])
    print(f"Checked {res['checked']} figures against the spreadsheet's saved values ({res['month']}): "
          f"{res['same']} the same to the penny, {len(res['different'])} different.")
    for b_ in res["different"]:
        print(f"  DIFFERENT - {b_['where']}: ours {b_['ours']:,.2f}  spreadsheet {b_['spreadsheet']:,.2f}  "
              f"difference {b_['difference']:,.2f}")


def labels_from_mapping(path):
    """{X3 customer code: report-line label} from the account manager mapping workbook (MIG-AM): its Customers sheet,
    'X3 code' and the 'Sales label (Daily Sales report)' (else the 'CRM account manager'). It is the migration's own
    mapping, like the customer cross-reference - the bridge until Sage X3 holds the rep and report line itself."""
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if "Customers" not in wb.sheetnames:
            raise ValueError("this isn't the account manager mapping workbook (no Customers sheet)")
        it = wb["Customers"].iter_rows(values_only=True)
        head = [str(h or "").strip() for h in next(it, [])]
        col = lambda *names: next((head.index(n) for n in names if n in head), None)
        cx, cl, cc = col("X3 code"), col("Sales label (Daily Sales report)"), col("CRM account manager")
        if cx is None or (cl is None and cc is None):
            raise ValueError("the Customers sheet has no 'X3 code' / account manager columns")
        out = {}
        for r in it:
            x3 = str(r[cx] or "").strip().upper() if len(r) > cx else ""
            lab = next((str(r[c]).strip() for c in (cl, cc) if c is not None and len(r) > c and r[c]), "")
            if x3 and lab:
                out[x3] = lab.upper()
        return out
    finally:
        wb.close()


# ---------------------------------------------------------------------------------------------- X3 (read-only pulls)
def _first(r, *names):
    for n in names:
        if r.get(n) not in (None, ""):
            return r[n]
    return None


def _date(v):
    if isinstance(v, (dt.date, dt.datetime)):
        return v if isinstance(v, dt.date) else v.date()
    try:
        return dt.date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _true(v, default=False):
    """X3's yes / no as GraphQL gives it (true / false), or as a CSV gives it back."""
    if v in (None, ""):
        return default
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("true", "yes", "y", "1")


def _sign(h):
    """-1 for a credit note, else 1 - X3 keeps credit note amounts positive with a debit / credit marker."""
    v = h.get("debitOrCredit")
    try:
        return -1 if float(v) < 0 else 1
    except (TypeError, ValueError):
        pass
    t = f"{v or ''} {h.get('category') or ''}".lower()
    return -1 if "credit" in t else 1


def _rate(h, doc, company):
    """The document's rate to company currency (GBP): its company-currency total over its own total."""
    d, c = num(h.get(doc)), num(h.get(company))
    return c / d if d and c else 1.0


def read_x3(day: Path, register=None, reps=None, default_label="OTHER - UNASSIGNED", year=None):
    """The tabs from Sage X3's pulls (the Live Orders exports, read-only). Each data set comes from the newest day that
    has it: open sales order and purchase order lines from Live Orders' pull; invoice and delivery lines (1 Dec) from
    the pull the Build makes. register: legacy numbers {(kind, x3 number): access number}. reps: customer -> label.
    year: the reporting year - the Invoiced tab holds that year, as the spreadsheet's query does."""
    from importlib import util
    sp = util.spec_from_file_location("x3_source", HERE.parent.parent / "production" / "live_orders" / "x3_source.py")
    xs = util.module_from_spec(sp)
    sp.loader.exec_module(xs)
    register, reps, notes = register or {}, reps or {}, []
    days = sorted((d for d in day.parent.iterdir() if d.is_dir() and re.fullmatch(r"\d{4}-\d\d-\d\d", d.name)),
                  reverse=True) if day.parent.exists() else [day]
    used = {}

    def rows(name):
        for d in ([day] if name in ("so_lines", "po_lines") else days):
            f = xs.find(d, name)
            if f:
                used[name] = d.name
                return xs.read_rows(f)
        return None
    label = lambda cus: reps.get(str(cus or "").split("|")[0].upper(), default_label)
    names = {str(_first(c, "_id", "code") or "").upper(): c.get("companyName1") or c.get("shortCompanyName") or ""
             for c in rows("customers") or []}                     # 1 Dec: customer names from Sage X3
    name = lambda cus: names.get(str(cus or "").split("|")[0].upper(), "")
    year = year or report_month(dt.date.today())[0]
    data = {t: [] for t in TABS}
    so = rows("so_lines")
    if so is None:
        notes.append("no so_lines in this pull - OS Orders is empty")
    for r in so or []:
        ordered, delivered = num(r.get("quantityInSalesUnitOrdered")), num(r.get("quantityInSalesUnitDelivered"))
        bal = ordered - delivered
        if bal <= 0 or str(r.get("lineStatus") or "").lower() in ("closed", "3"):
            continue
        d, cus = _date(r.get("requestedDeliveryDate")), _first(r, "soldToCustomer._id", "soldToCustomer.code")
        num_ = _first(r, "salesOrder.id", "salesOrder._id")
        data["OS Orders"].append({
            "Sales Year": d.year if d else None, "Sales Month": d.month if d else None,
            "Account Manager": label(cus), "Cus Code": cus,
            "Customer Name": name(cus),
            "OS Value": round(bal * num(r.get("grossPrice")), 2), "SO Number": num_, "Order Qty": ordered,
            "Assigned": "", "Curr": _first(r, "salesOrder.currency.code", "currency.code"),
            "Order Number": r.get("salesOrder.customerOrderReference"), "Part Code": r.get("product.code"),
            "Description": r.get("productDescriptionInUserLanguage"), "Project code": "", "WO Num": "",
            "Booked in": "", "Stock level": "", "Allocated": "", "Qty Delivered": delivered, "Balance": bal,
            "Customer Date": d, "Del Status": "DNI" if delivered > 0 else "IN PROGRESS",
            "Access SO Number": register.get(("SO", str(num_)), "")})
    po = rows("po_lines")
    for r in po or []:
        od, o, rc = _date(r.get("orderDate")), num(r.get("quantityInPurchaseUnitOrdered")), \
            num(r.get("quantityInPurchaseUnitReceived"))
        pnum = _first(r, "purchaseOrder.id", "purchaseOrder._id")
        data["POR_TBL"].append({
            "SO Number": "", "Project Number": "", "PO Number": pnum, "WO Number": "", "POR_CREATED": od,
            "POR_DUE_DATE": _date(r.get("expectedReceiptDate")), "POR_PART_ONLY": r.get("product.code"),
            "POR_C1": r.get("productDescriptionInUserLanguage"), "POR_C2": "", "POR_VAL": num(r.get("grossPrice")),
            "Supplier Code": r.get("orderFromSupplier._id"), "POR_QTY_ORDERED": o, "POR_QTY_DELIVERED": rc,
            "POR_ORDER_DATE": od, "POR_QTY_INVOICED": "", "POR_CURR_CODE": r.get("currency.code"),
            "POR_FORN_PRICE": num(r.get("grossPrice")), "POR_UOO_QTY_DELIVERED": rc,
            "Delivery Status": "Fully Received" if rc == o else "Part Delivered" if rc > 0 else "Outstanding",
            "Access PO Number": register.get(("PO", str(pnum)), "")})
    # Invoiced (1 Dec): sales invoice lines of the reporting year, net of tax, in GBP, credit notes negative
    heads = {str(_first(h, "id", "_id")): h for h in rows("sales_invoices") or []}
    il = rows("sales_invoice_lines")
    if il is None:
        notes.append("Invoiced: no sales invoice lines pulled from Sage X3 yet - tab empty")
    for r in il or []:
        no = _first(r, "salesInvoice.id", "salesInvoice._id")
        h = heads.get(str(no), {})
        d = _date(r.get("invoiceDate") or h.get("invoiceDate") or h.get("accountingDate"))
        if not d or d.year != year:
            continue
        amount = num(r.get("lineAmountExcludingTax")) or num(r.get("quantityInSalesUnitInvoiced")) * num(r.get("netPrice"))
        cus = _first(h, "soldToCustomer._id", "billToCustomer._id") or r.get("billToCustomer._id")
        so = _first(r, "salesOrder.id", "salesOrder._id")
        data["Invoiced"].append({
            "Period": d.month, "Account Manager": label(cus), "Cus Code": cus, "Customer Name": name(cus),
            "NET Value": round(_sign(h) * amount * _rate(h, "totalAmountExcludingTax",
                                                         "totalAmountExcludingTaxInCompanyCurrency"), 2),
            "Type": _first(h, "invoiceType.code", "category") or "", "Inv No": no, "Part Code": r.get("product.code"),
            "SO Number": so, "Order No": h.get("customerSourceDocument") or "", "Date": d,
            "Access Inv No": register.get(("INV", str(no)), ""), "Access SO Number": register.get(("SO", str(so)), "")})
    if il is not None and not heads:
        notes.append("Invoiced: no invoice headers pulled - credit notes can't be told apart and values stay in the "
                     "invoice's own currency")
    # DNI (1 Dec): validated delivery lines not yet invoiced, at the line's net price, in GBP
    dh = {str(_first(h, "id", "_id")): h for h in rows("deliveries") or []}
    dl = rows("delivery_lines")
    if dl is None:
        notes.append("DNI: no delivery lines pulled from Sage X3 yet - tab empty")
    not_valid = 0
    for r in dl or []:
        no = _first(r, "salesDelivery.id", "salesDelivery._id")
        h = dh.get(str(no), {})
        if h and not _true(h.get("isValidated"), default=True):
            not_valid += 1                               # not validated: not yet out of stock, so not delivered
            continue
        deliv = num(r.get("quantityInSalesUnitDelivered"))
        invd = num(r.get("quantityInStockUnitInvoiced")) / (num(r.get("salesUnitToStockUnitConversionFactor")) or 1)
        if _true(h.get("isInvoiced")) and not invd:
            invd = deliv
        bal = round(deliv - invd, 6)
        if bal <= 0:
            continue
        d = _date(r.get("shipmentDate") or h.get("shipmentDate"))
        cus = r.get("soldToCustomer._id") or h.get("soldToCustomer._id")
        so = _first(r, "salesOrder.id", "salesOrder._id")
        data["DNI"].append({
            "Del Year": d.year if d else None, "Del Month": d.month if d else None, "Account Manager": label(cus),
            "Cus Code": cus, "Customer Name": name(cus),
            "OS Value": round(bal * num(r.get("netPrice")) * _rate(h, "linesAmountExcludingTax",
                                                                     "linesAmountExcludingTaxInCompanyCurrency"), 2),
            "SO Number": so, "PO No": "", "Proc Code": "", "Part Code": r.get("product.code"), "Order Qty": "",
            "Qty Delivered": deliv, "Qty Invoiced": invd, "Balance": bal,
            "Description": r.get("productDescriptionInUserLanguage"), "Project code": r.get("project.id") or "",
            "Customer Date": "", "OS Curr": h.get("currency.code") or "", "Del Status": "DNI",
            "Access SO Number": register.get(("SO", str(so)), "")})
    if not_valid:
        notes.append(f"DNI: {not_valid} delivery line{'s' if not_valid != 1 else ''} not validated in Sage X3 yet - "
                     f"left out (not yet out of stock)")
    for n, d in sorted(used.items()):
        if n not in ("so_lines", "po_lines") and d != day.name:
            notes.append(f"{n} from the X3 pull of {d}")
    return data, notes


def read_register(path):
    """legacy_numbers.csv -> {(kind, X3 number): Access number}."""
    import csv
    out = {}
    if path and Path(path).exists():
        with open(path, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if r.get("X3 number"):
                    out[(r["Kind"], r["X3 number"])] = r["Access number"]
    return out


# ---------------------------------------------------------------------------------------------- the workbook
def write_report(rep, data, path, source, notes=()):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    hf, hfill, bold, money = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864"), \
        Font(bold=True), "#,##0.00;[Red]-#,##0.00"
    ws["B1"], ws["B1"].font = "SALES & INVOICE REPORT", Font(bold=True, size=14)
    ws["B2"] = f"Source: {source}. Built {dt.datetime.now():%d %b %Y %H:%M}. Reporting month {rep['month']}."
    r = 4
    for k, val in rep["headline"].items():
        ws.cell(r, 2, k).font = bold
        ws.cell(r, 4, round(val, 2)).number_format = money
        r += 1
    for n in notes:
        ws.cell(r, 2, f"Note: {n}").font = Font(italic=True, color="C00000")
        r += 1

    def header(r, title, cols):
        for i, h in enumerate([title] + cols, start=2):
            c = ws.cell(r, i, h)
            c.font, c.fill, c.alignment = hf, hfill, Alignment(wrap_text=True, vertical="center")

    r += 1
    cur = rep["current"]
    header(r, cur["label"], ["Forecasted Sales (FROZEN)", "Loaded Sales", "Estimated Customer Rebates",
                             "Invoiced Sales", "Delivered Not Invoiced", "TOTAL SALES", "AM GROSS SALE"])
    keys = ["forecast", "loaded", "rebates", "invoiced", "dni", "total", "gross"]
    for row in cur["rows"]:
        r += 1
        ws.cell(r, 2, row["label"])
        for i, k in enumerate(keys, start=3):
            ws.cell(r, i, round(row[k], 2)).number_format = money
    r += 1
    ws.cell(r, 2, "Total SDI").font = bold
    for i, k in enumerate(keys, start=3):
        c = ws.cell(r, i, round(cur["total"][k], 2))
        c.number_format, c.font = money, bold
    r += 1
    ws.cell(r, 2, "Cumulative outstanding Invoicing & DNI")
    for i, k in ((6, "invoiced"), (7, "dni"), (8, "total")):
        ws.cell(r, i, round(cur["cumulative"][k], 2)).number_format = money
    for b in rep["ahead"]:
        r += 2
        header(r, b["label"], ["Forecasted Sales", "Loaded Sales", "Estimated Customer Rebates",
                               "Sales Less Est Rebate"])
        for row in b["rows"] + [dict(label="Total SDI", **b["total"])]:
            r += 1
            ws.cell(r, 2, row["label"]).font = bold if row["label"] == "Total SDI" else Font()
            for i, k in enumerate(["forecast", "loaded", "rebates", "less_rebate"], start=3):
                ws.cell(r, i, round(row[k], 2)).number_format = money
    if rep["history"]:
        r += 2
        ws.cell(r, 2, "PAST MONTH ACTUALS (frozen at each month end)").font = Font(bold=True, size=12)
        for key in sorted(rep["history"], reverse=True):
            h = rep["history"][key]
            r += 2
            header(r, h.get("label", key), ["Forecasted Sales", "Loaded Sales", "Actual Customer Rebates",
                                             "Invoiced Sales", "Delivered Not Invoiced", "TOTAL SALES",
                                             "AM GROSS SALE"])
            for row in h.get("rows", []) + [dict(label="Total SDI", **h.get("total", {}))]:
                r += 1
                ws.cell(r, 2, row.get("label"))
                for i, k in enumerate(keys, start=3):
                    ws.cell(r, i, round(num(row.get(k)), 2)).number_format = money
    ws.column_dimensions["B"].width = 40
    for i in range(3, 10):
        ws.column_dimensions[get_column_letter(i)].width = 16
    # About this report: every tab, where it comes from, and its spreadsheet equivalent
    ab = wb.create_sheet("About this report")
    ab.append(["Tab", "What it shows", "Where the data comes from (Sage X3 only)", "In today's spreadsheet"])
    for c in ab[1]:
        c.font, c.fill = hf, hfill
    for row in ABOUT:
        ab.append(list(row))
    for col, w in zip("ABCD", (24, 60, 48, 52)):
        ab.column_dimensions[col].width = w
    for row in ab.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ab.freeze_panes = "A2"
    for tab, cols in TABS.items():
        if tab == "POR_TBL":
            _so_pivot(wb, data.get("OS Orders", []), hf, hfill, money)
        t = wb.create_sheet(tab)
        extra = [c for c in ACCESS_COLS.get(tab, []) if any(c in x for x in data.get(tab, []))]
        allc = cols + extra
        t.append(allc)
        for c in t[1]:
            c.font, c.fill = hf, hfill
        for x in data.get(tab, []):
            t.append([x.get(c) for c in allc])
        t.freeze_panes = "A2"
        t.auto_filter.ref = f"A1:{get_column_letter(len(allc))}{max(t.max_row, 1)}"
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    side = dict(file=Path(path).name, source=source, built=dt.datetime.now().isoformat(timespec="seconds"),
                month=rep["month"], headline=rep["headline"], current=rep["current"], ahead=rep["ahead"],
                history={k: dict(label=h.get("label", k), total=h.get("total", {}), rows=h.get("rows", []))
                         for k, h in rep["history"].items()},
                rows={t: len(data.get(t, [])) for t in TABS}, notes=list(notes),
                access_numbers={t: sum(1 for x in data.get(t, []) for c in ACCESS_COLS.get(t, []) if x.get(c))
                                for t in TABS})
    Path(path).with_suffix(".json").write_text(json.dumps(side, indent=1, default=str), encoding="utf-8")
    return path


# What each tab is and where it comes from (1 Dec, James: "we need to provide an explanation for all the tabs
# generated - where the data comes from"). Written into every workbook as "About this report", and in the guide.
ABOUT = [
    ("Summary", "The reporting month by report line (account manager): Forecast (frozen), Loaded, Est. rebates, Invoiced, "
                "DNI, Total sales, AM gross; the totals; cumulative outstanding; the three months ahead; the past months "
                "(frozen at each month end) and the five headline figures.",
     "Worked out from the tabs below, as the spreadsheet's SUMIFS do, plus Finance's inputs (forecast, rebates, "
     "budget) and the closed months.",
     "Summary: formulas on the data tabs; forecast linked from the Forecast 26 file; rebates typed; past months pasted "
     "as values at month end."),
    ("OS Orders", "Open sales order lines: what is ordered and not yet delivered. OS Value = the balance x the price. "
                  "Sales Year / Month = the customer (requested delivery) date.",
     "Sage X3 sales order lines, read-only (the pull Live Orders makes).",
     "OS Orders: Access view UDEF_AOI_OUTSTANDING_SALES_ORDERS_V2, through Power Query."),
    ("Invoiced", "This year's invoice and credit note lines, net of VAT, in pounds (credit notes as minus). Period = the "
                 "invoice month.",
     "Sage X3 sales invoices, read-only - pulled when Build is pressed.",
     "Invoiced: Access view UDEF_SALES_HISTORY_VIEW_V2, this year (NET Value = Adjusted Nett)."),
    ("DNI", "Delivered, not yet invoiced: delivery lines confirmed (validated) but not invoiced. OS Value = the quantity "
            "not yet invoiced x the price.",
     "Sage X3 sales deliveries, read-only - pulled when Build is pressed.",
     "DNI: Access view UDEF_DNI (Del Status = DNI)."),
    ("SO PIVOT", "Open order value by customer and sales order, by month of the customer date - the forward order book.",
     "Worked out from the OS Orders tab.",
     "SO PIVOT: an Excel pivot table on OS Orders."),
    ("POR_TBL", "Purchase order lines, with how much is received (Fully Received / Part Delivered / Outstanding).",
     "Sage X3 purchase order lines, read-only (the pull Live Orders makes).",
     "POR_TBL: Access table POR_TBL, through Power Query."),
    ("Account Manager (column)", "Which report line each customer adds up on.",
     "The account manager mapping (each Sage X3 customer's label) - until Sage X3 holds the sales rep and report line "
     "on the customer.",
     "The customer's account manager label in Access (CRM)."),
    ("Customer Name (column)", "The customer's name.", "Sage X3 customers, read-only - pulled when Build is pressed.",
     "Access customer record."),
    ("Access ... Number (columns)", "The old Access sales order / invoice / purchase order number beside Sage X3's.",
     "The register built from the migration files straight after the go-live load (it doesn't read Access).",
     "- (in the spreadsheet these are the only numbers)."),
    ("Instructions / Sheet3", "Not carried over: there is no Refresh All, no Forecast 26 file to open and no month-end "
                              "copy and paste. Build reads Sage X3; each month freezes itself; forecast, rebates and "
                              "budget are typed on the page (Finance inputs).", "-",
     "Instructions: the daily refresh and month-end routine. Sheet3: empty."),
]


def _so_pivot(wb, rows, hf, hfill, money):
    """The spreadsheet's SO PIVOT: open order value by customer and sales order, by month of the customer date."""
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    key = lambda d: d.strftime("%Y-%m") if isinstance(d, (dt.date, dt.datetime)) else "(no date)"
    months = sorted({key(x.get("Customer Date")) for x in rows}, key=lambda k: (k == "(no date)", k))
    piv = {}
    for x in rows:
        k = (str(x.get("Customer Name") or x.get("Cus Code") or ""), str(x.get("SO Number") or ""))
        piv.setdefault(k, {})
        mo = key(x.get("Customer Date"))
        piv[k][mo] = piv[k].get(mo, 0) + num(x.get("OS Value"))
    t = wb.create_sheet("SO PIVOT")
    head = ["Customer Name", "SO Number"] + [m if m == "(no date)" else label_of(int(m[:4]), int(m[5:])) for m in months] \
        + ["Grand Total"]
    t.append(head)
    for c in t[1]:
        c.font, c.fill = hf, hfill
    last = None
    for (cn, so) in sorted(piv):
        vals = [round(piv[(cn, so)].get(m, 0), 2) or None for m in months]
        t.append([cn if cn != last else None, so] + vals + [round(sum(v or 0 for v in vals), 2)])
        last = cn
    tot = [round(sum(piv[k].get(m, 0) for k in piv), 2) for m in months]
    t.append(["Grand Total", None] + tot + [round(sum(tot), 2)])
    for c in t[t.max_row]:
        c.font = Font(bold=True)
    for row in t.iter_rows(min_row=2, min_col=3):
        for c in row:
            c.number_format = money
    t.column_dimensions["A"].width, t.column_dimensions["B"].width = 36, 16
    for i in range(3, len(head) + 1):
        t.column_dimensions[get_column_letter(i)].width = 13
    t.freeze_panes = "C2"
    return t


# ---------------------------------------------------------------------------------------------- commands
def load_conf(path=None):
    p = Path(path) if path else CONFIG
    if not p.exists():
        sys.exit(f"No settings file at {p}. Make it from today's spreadsheet first:  daily_sales.py config "
                 f"<the spreadsheet> --out {p}")
    return json.loads(p.read_text(encoding="utf-8"))


sys.path.insert(0, str(HERE.parent.parent / "integration" / "x3_api"))
try:
    from x3_envs import NAMES as ENV_LABEL                 # 23 Dec: live too, once it's set up
except Exception:                                          # noqa: BLE001 - x3_api not there: as before
    ENV_LABEL = {"mig": "SDI Mig (test)", "uat": "We are SDI (UAT)"}


# ---------------------------------------------------------------------------------------------- Finance's inputs
# 1 Dec (James: "build the finance inputs section"): the figures no system holds - rebates, forecast, budget - typed
# on the page by Finance instead of taken from the spreadsheet each time. Every change is logged (who, when, old, new).
INPUT_KINDS = ("rebates", "forecast")


def input_months(today=None, ahead=3):
    """The months the report reads them for: the reporting month and the months ahead."""
    y, m = report_month(today or dt.date.today())
    return [f"{yy:04d}-{mm:02d}" for yy, mm in (add_months(y, m, k) for k in range(0, ahead + 1))]


def inputs_view(conf, today=None):
    months = input_months(today)
    lines = [ln["label"] for ln in conf.get("lines", [])]
    pick = lambda kind: {mo: {l: (conf.get(kind) or {}).get(mo, {}).get(l) for l in lines} for mo in months}
    y = int(months[0][:4])
    return dict(ok=True, month=label_of(*report_month(today or dt.date.today())), months=months,
                month_labels={mo: label_of(int(mo[:4]), int(mo[5:])) for mo in months}, lines=lines,
                rebates=pick("rebates"), forecast=pick("forecast"), budget_fy=conf.get("budget_fy"),
                budget_year=conf.get("budget_year") or y, log=(conf.get("input_log") or [])[-40:][::-1])


def set_inputs(conf, change, today=None):
    """change: {by, rebates: {month: {line: value or None}}, forecast: {...}, budget_fy}. Only the report's lines and
    months the page shows; a blank clears the figure. Returns the number of figures changed."""
    by = str(change.get("by") or "").strip()[:60]
    if not by:
        raise ValueError("Type your name, so the change log says who changed it")
    lines, months = {ln["label"] for ln in conf.get("lines", [])}, set(input_months(today))
    at = dt.datetime.now().isoformat(timespec="seconds")
    log, n = conf.setdefault("input_log", []), 0
    for kind in INPUT_KINDS:
        for mo, vals in (change.get(kind) or {}).items():
            if mo not in months:
                raise ValueError(f"{mo} isn't one of the months the report uses ({', '.join(sorted(months))})")
            for line, v in (vals or {}).items():
                if line not in lines:
                    raise ValueError(f"'{line}' isn't one of the report lines")
                new = None if v in (None, "") else round(float(str(v).replace(",", "").replace("£", "")), 2)
                old = (conf.get(kind) or {}).get(mo, {}).get(line)
                if (old in (None, "") and new is None) or (old not in (None, "") and new is not None
                                                          and abs(num(old) - new) < 0.005):
                    continue
                book = conf.setdefault(kind, {}).setdefault(mo, {})
                if new is None:
                    book.pop(line, None)
                else:
                    book[line] = new
                log.append(dict(at=at, by=by, what=kind, month=mo, line=line, old=old, new=new))
                n += 1
    if change.get("budget_fy") not in (None, ""):
        new = round(float(str(change["budget_fy"]).replace(",", "").replace("£", "")), 2)
        if abs(num(conf.get("budget_fy")) - new) >= 0.005:
            year = int(sorted(months)[0][:4])
            log.append(dict(at=at, by=by, what="budget", month=str(year), line="(the year)", old=conf.get("budget_fy"),
                            new=new))
            conf["budget_fy"], conf["budget_year"] = new, year
            n += 1
    del log[:-2000]
    return n


def write_conf(conf, path=None):
    p = Path(path) if path else CONFIG
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_suffix(".tmp")
    t.write_text(json.dumps(conf, indent=1), encoding="utf-8")
    os.replace(t, p)
    return p


def x3_day(env):
    """The newest day's X3 pull for an environment (the Live Orders exports: x3_api.exports_root) that has the sales
    order lines - or None."""
    try:
        sys.path.insert(0, str(HERE.parent.parent / "integration" / "x3_api"))
        from x3_api import exports_root
        root = exports_root(env)
    except Exception:                                   # noqa: BLE001 - x3_api not there: the default folders
        base = Path(os.environ.get("X3_EXPORT_DIR", Path.home() / "SDI_X3_exports"))
        root = base if env == "mig" else base.with_name(f"{base.name}_{env.upper()}")
    if not root.exists():
        return None
    days = sorted((d for d in root.iterdir() if d.is_dir() and re.fullmatch(r"\d{4}-\d\d-\d\d", d.name)
                   and any((d / f"so_lines{e}").exists() for e in (".json", ".csv"))), reverse=True)
    return days[0] if days else None


PULL_SETS = ["sales_invoices", "sales_invoice_lines", "deliveries", "delivery_lines", "customers"]


def pull_sales(env):
    """Pull Sage X3's sales invoices and deliveries for the environment, read-only (x3_api.py pull), into today's
    exports folder - the Build does this first. Returns notes; a failed pull never stops the build."""
    import subprocess
    api = HERE.parent.parent / "integration" / "x3_api" / "x3_api.py"
    try:
        r = subprocess.run([sys.executable, str(api), "pull", *PULL_SETS, "--env", env], capture_output=True,
                           text=True, timeout=1200, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    except subprocess.TimeoutExpired:
        return ["Sage X3 pull of invoices and deliveries took over 20 minutes - stopped; the newest earlier pull is used"]
    got = [ln.strip() for ln in r.stdout.splitlines() if any(ln.startswith(n + ":") for n in PULL_SETS)]
    bad = [g for g in got if "FAILED" in g]
    if r.returncode and not got:
        return ["Sage X3 pull of invoices and deliveries didn't run: " + (r.stderr or r.stdout).strip()[-300:]]
    return [f"Sage X3 pull: {g}" for g in got if "optional fields" not in g] if bad else \
           ["Sage X3 pulled just now: " + "; ".join(g.split(" (")[0] for g in got)]


def status(conf_path=None, register=None):
    """What the portal page shows before anything is run: counts only, never a figure."""
    p = Path(conf_path) if conf_path else CONFIG
    out = dict(settings=dict(path=str(p), exists=p.exists()))
    if p.exists():
        try:
            c = json.loads(p.read_text(encoding="utf-8"))
            out["settings"].update(lines=len(c.get("lines", [])), forecast_months=sorted(c.get("forecast", {})),
                                   rebate_months=sorted(c.get("rebates", {})), history_months=sorted(c.get("history", {})),
                                   x3_customers=len(c.get("x3_customer_labels", {})), budget=bool(c.get("budget_fy")),
                                   source=c.get("source", ""), labels_from=c.get("x3_labels_from", {}))
        except ValueError as e:
            out["settings"]["error"] = f"the settings file can't be read: {e}"
    out["x3"] = {e: (lambda d: dict(day=d.name if d else None))(x3_day(e)) for e in ENV_LABEL}
    reg = Path(register) if register else Path(os.environ.get(
        "LEGACY_NUMBERS", r"C:\ProgramData\SDI\legacy_numbers\legacy_numbers.csv"))
    n = 0
    if reg.exists():
        with open(reg, encoding="utf-8-sig") as f:
            n = max(0, sum(1 for _ in f) - 1)
    out["register"] = dict(path=str(reg), exists=reg.exists(), rows=n)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Daily Sales & Invoice Report (Sage X3 only)")
    ap.add_argument("--json", action="store_true", help="print the result as JSON (for the portal page)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("prove", help="check the rebuild against a spreadsheet's own saved figures")
    p.add_argument("workbook")
    p.add_argument("--config")
    c = sp.add_parser("config", help="take the report lines, forecast, rebates, budget and history from a spreadsheet")
    c.add_argument("workbook")
    c.add_argument("--out", default=str(CONFIG))
    lb = sp.add_parser("labels", help="each X3 customer's report line, from the account manager mapping (MIG-AM)")
    lb.add_argument("workbook")
    lb.add_argument("--config")
    x = sp.add_parser("x3", help="build from the newest X3 pull of an environment")
    x.add_argument("--env", choices=sorted(ENV_LABEL), default="uat")
    x.add_argument("--exports", help="a day's X3 pull folder; default the newest for --env")
    x.add_argument("--out", required=True)
    x.add_argument("--register", help="legacy_numbers.csv (Access -> X3 numbers)")
    x.add_argument("--config")
    x.add_argument("--pull", action="store_true", help="first pull Sage X3's invoices and deliveries (read-only)")
    ip = sp.add_parser("inputs", help="Finance's inputs (rebates, forecast, budget) for the months the report uses")
    ip.add_argument("--config")
    si = sp.add_parser("set-inputs", help="save Finance's inputs from a JSON file {by, rebates, forecast, budget_fy}")
    si.add_argument("change")
    si.add_argument("--config")
    st = sp.add_parser("status", help="settings, connections and the register - counts only")
    st.add_argument("--config")
    st.add_argument("--register")
    a_ = ap.parse_args(argv)
    say = (lambda d, text: print(json.dumps(d, default=str))) if a_.json else (lambda d, text: print(text))

    if a_.cmd == "status":
        s_ = status(a_.config, a_.register)
        say(s_, json.dumps(s_, indent=1, default=str))
        return 0
    if a_.cmd == "prove":
        res = prove(a_.workbook, a_.config)
        if a_.json:
            print(json.dumps(res, default=str))
        else:
            print_proof(res)
        return 0 if not res["different"] else 1
    if a_.cmd == "config":
        conf, _ = config_from_workbook(a_.workbook)
        out = Path(a_.out)
        if out.exists():
            old = json.loads(out.read_text(encoding="utf-8"))
            for k in ("forecast", "rebates", "history"):       # keep months typed in since; the workbook wins
                conf[k] = {**old.get(k, {}), **conf[k]}
            for k in ("x3_customer_labels", "x3_default_label", "x3_labels_from"):   # from the mapping: kept
                if k in old:
                    conf[k] = old[k]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(conf, indent=1), encoding="utf-8")
        res = dict(ok=True, path=str(out), lines=len(conf["lines"]), forecast_months=len(conf["forecast"]),
                   rebate_months=len(conf["rebates"]), history_months=len(conf["history"]))
        say(res, f"Settings written to {out}: {res['lines']} report lines, {res['forecast_months']} months of "
                 f"forecast, {res['rebate_months']} of rebates, {res['history_months']} closed months. FINANCE ONLY - "
                 f"keep it out of git, Jira and email.")
        return 0
    if a_.cmd in ("inputs", "set-inputs"):
        p = Path(a_.config) if a_.config else CONFIG
        if not p.exists():
            say(dict(ok=False, error="The report has no settings yet: take them from today's spreadsheet once (step 1)"),
                f"No settings file at {p}")
            return 1
        conf = json.loads(p.read_text(encoding="utf-8"))
        if a_.cmd == "set-inputs":
            try:
                n = set_inputs(conf, json.loads(Path(a_.change).read_text(encoding="utf-8")))
            except (ValueError, TypeError) as e:
                say(dict(ok=False, error=str(e)), f"Not saved: {e}")
                return 1
            if n:
                write_conf(conf, p)
            res = inputs_view(conf)
            res["changed"] = n
            say(res, f"{n} figure(s) changed in {p}")
            return 0
        v = inputs_view(conf)
        say(v, json.dumps(v, indent=1, default=str))
        return 0
    if a_.cmd == "labels":
        p = Path(a_.config) if a_.config else CONFIG
        conf = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        try:
            labels = labels_from_mapping(a_.workbook)
        except (ValueError, OSError, KeyError) as e:
            say(dict(ok=False, error=str(e)), f"Not taken: {e}")
            return 1
        conf["x3_customer_labels"] = labels
        shown = re.sub(r"^\d{8}-\d{6}_", "", Path(a_.workbook).name)
        conf["x3_labels_from"] = dict(file=shown, at=dt.datetime.now().isoformat(timespec="seconds"), customers=len(labels))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(conf, indent=1), encoding="utf-8")
        res = dict(ok=True, customers=len(labels), lines=len({v for v in labels.values()}), file=shown)
        say(res, f"Report lines for {len(labels)} X3 customers ({res['lines']} labels) taken from {shown} into {p}")
        return 0
    out = Path(a_.out)
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    conf = load_conf(a_.config)
    pulled = pull_sales(a_.env) if a_.pull else []
    day = Path(a_.exports) if a_.exports else x3_day(a_.env)
    if not day or not day.exists():
        msg = f"No X3 pull with sales order lines for {ENV_LABEL[a_.env]} yet - run Live Orders' Regenerate first"
        if a_.json:
            print(json.dumps(dict(ok=False, error=msg)))
            return 1
        sys.exit(msg)
    reps = conf.get("x3_customer_labels", {})
    data, notes = read_x3(day, read_register(a_.register or os.environ.get("LEGACY_NUMBERS")), reps,
                          conf.get("x3_default_label", "OTHER - UNASSIGNED"))
    notes.insert(0, f"X3 pull of {day.name}")
    notes[1:1] = pulled
    if reps == {}:
        notes.append("no report lines for X3 customers yet: add the account manager mapping (MIG-AM) on the page; "
                     "until then every X3 customer counts as unassigned")
    folder = out / f"months_x3_{a_.env}"
    conf["history"] = history_from(folder, conf)
    rep = build(data, conf)
    snapshot(rep, folder)
    f = write_report(rep, data, out / f"Daily_Sales_X3_{a_.env.upper()}_{stamp}.xlsx",
                     f"Sage X3 - {ENV_LABEL[a_.env]}", notes)
    res = dict(ok=True, file=f.name, json=f.with_suffix(".json").name, rows={t: len(data.get(t, [])) for t in TABS},
               notes=notes)
    say(res, f"Saved {f}" + "".join(f"\n  note: {n}" for n in notes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
