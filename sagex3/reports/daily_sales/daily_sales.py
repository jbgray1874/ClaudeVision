"""Daily Sales & Invoice Report - the Access spreadsheet rebuilt as code, so it runs on Access today and on Sage X3
after go-live, and keeps the Access document numbers.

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

Commands (run on the server; nothing here writes to Access or X3):
  prove <workbook.xlsx> --config <json>     rebuild the Summary from the workbook's own tabs, compare to the penny
  config <workbook.xlsx> --out <json>       read report lines, criteria, forecast, rebates, budget and history
                                            from today's spreadsheet into the PRIVATE settings file (never in git)
  access --out <folder> [--year 2026]       read the four Access views (read-only) and build the report - the
                                            save-down of the Access numbers (SO, invoice, PO, WO). It also
                                            records each X3 customer's Account Manager label (via the
                                            migration cross-reference) for the X3 build
  x3 --exports <day folder> --out <folder>  build from the X3 pulls (open SO lines and PO lines today; invoices and
                                            deliveries once their X3 data sets are confirmed), with Access numbers
                                            from the legacy-number register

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


# ---------------------------------------------------------------------------------------------- Access (read-only)
SQL = HERE / "daily_sales_access.sql"


def read_access(year: int):
    """The four tabs straight from SDILive, as the spreadsheet's queries read them. Read-only connection."""
    import pyodbc
    conn = os.environ.get("SDI_SQL_CONN")
    if not conn:
        sys.exit("Set SDI_SQL_CONN first (the read-only SQL Server connection string - see the README).")
    if "applicationintent=readonly" not in conn.replace(" ", "").lower():
        conn += ";ApplicationIntent=ReadOnly"
    parts = {}
    for block in re.split(r"^-- TAB: ", SQL.read_text(encoding="utf-8"), flags=re.M)[1:]:
        name, body = block.split("\n", 1)
        parts[name.strip()] = body.replace("@YEAR", str(int(year)))
    data = {}
    with pyodbc.connect(conn, readonly=True, timeout=60) as cn:
        for tab in list(TABS) + ["XREF"]:
            cur = cn.cursor()
            cur.execute(parts[tab])
            cols = [d[0] for d in cur.description]
            data[tab] = [dict(zip(cols, r)) for r in cur.fetchall()]
    for r in data["POR_TBL"]:   # the spreadsheet's added column
        o, d = num(r.get("POR_QTY_ORDERED")), num(r.get("POR_QTY_DELIVERED"))
        r["Delivery Status"] = "Fully Received" if d == o else "Part Delivered" if d > 0 else "Outstanding"
    for tab in ("OS Orders", "DNI"):
        for r in data[tab]:
            for k in ("Sales Year", "Sales Month", "Del Year", "Del Month"):
                if isinstance(r.get(k), float) and r[k].is_integer():
                    r[k] = int(r[k])
    return data


def customer_labels(data):
    """{X3 customer code: the Account Manager label Access gives that customer} - the most used label across the
    tabs, through the migration's cross-reference. X3 has no such label: this keeps the Summary's report lines."""
    from collections import Counter
    xref = {str(r["ACCESS_CODE"]).strip().upper(): str(r["SAGE_CODE"]).strip().upper() for r in data.get("XREF", [])}
    seen = {}
    for tab in ("Invoiced", "OS Orders", "DNI"):
        for r in data.get(tab, []):
            c, am = str(r.get("Cus Code") or "").strip().upper(), str(r.get("Account Manager") or "").strip()
            if c and am:
                seen.setdefault(c, Counter())[am.upper()] += 1
    return {xref[c]: n.most_common(1)[0][0] for c, n in seen.items() if c in xref}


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


def read_x3(day: Path, register=None, reps=None, default_label="OTHER - UNASSIGNED"):
    """The tabs from a day's X3 pull (the Live Orders exports). Open sales order lines and purchase order lines are
    pulled today; invoice and delivery lines need their X3 data sets added (see the README) - until then those tabs
    are empty and say so. register: legacy numbers {(kind, x3 number): access number}. reps: customer -> label."""
    from importlib import util
    sp = util.spec_from_file_location("x3_source", HERE.parent.parent / "production" / "live_orders" / "x3_source.py")
    xs = util.module_from_spec(sp)
    sp.loader.exec_module(xs)
    register, reps, notes = register or {}, reps or {}, []
    rows = lambda name: xs.read_rows(xs.find(day, name)) if xs.find(day, name) else None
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
            "Account Manager": reps.get(str(cus or "").split("|")[0].upper(), default_label), "Cus Code": cus,
            "Customer Name": "",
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
    for name, tab in (("sales_invoice_lines", "Invoiced"), ("delivery_lines", "DNI")):
        if rows(name) is None:
            notes.append(f"{tab}: X3 data set '{name}' not pulled yet - tab empty (README: 'X3 data still to add')")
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
    for tab, cols in TABS.items():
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


# ---------------------------------------------------------------------------------------------- commands
def load_conf(path=None):
    p = Path(path) if path else CONFIG
    if not p.exists():
        sys.exit(f"No settings file at {p}. Make it from today's spreadsheet first:  daily_sales.py config "
                 f"<the spreadsheet> --out {p}")
    return json.loads(p.read_text(encoding="utf-8"))


ENV_LABEL = {"mig": "SDI Mig (test)", "uat": "We are SDI (UAT)"}


def x3_day(env):
    """The newest day's X3 pull for an environment (the Live Orders exports: x3_api.exports_root) that has the sales
    order lines - or None."""
    try:
        sys.path.insert(0, str(HERE.parent.parent / "integration" / "x3_api"))
        from x3_api import exports_root
        root = exports_root(env)
    except Exception:                                   # noqa: BLE001 - x3_api not there: the default folders
        base = Path(os.environ.get("X3_EXPORT_DIR", Path.home() / "SDI_X3_exports"))
        root = base if env == "mig" else base.with_name(f"{base.name}_UAT")
    if not root.exists():
        return None
    days = sorted((d for d in root.iterdir() if d.is_dir() and re.fullmatch(r"\d{4}-\d\d-\d\d", d.name)
                   and any((d / f"so_lines{e}").exists() for e in (".json", ".csv"))), reverse=True)
    return days[0] if days else None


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
                                   source=c.get("source", ""))
        except ValueError as e:
            out["settings"]["error"] = f"the settings file can't be read: {e}"
    try:
        import pyodbc  # noqa: F401
        has_odbc = True
    except ImportError:
        has_odbc = False
    out["access"] = dict(connection=bool(os.environ.get("SDI_SQL_CONN")), pyodbc=has_odbc)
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
    ap = argparse.ArgumentParser(description="Daily Sales & Invoice Report (Access today, Sage X3 after go-live)")
    ap.add_argument("--json", action="store_true", help="print the result as JSON (for the portal page)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("prove", help="check the rebuild against a spreadsheet's own saved figures")
    p.add_argument("workbook")
    p.add_argument("--config")
    c = sp.add_parser("config", help="take the report lines, forecast, rebates, budget and history from a spreadsheet")
    c.add_argument("workbook")
    c.add_argument("--out", default=str(CONFIG))
    w = sp.add_parser("sheet", help="build the report from a spreadsheet's own data tabs")
    w.add_argument("workbook")
    w.add_argument("--out", required=True)
    a = sp.add_parser("access", help="build from Access (read-only) - the save-down of the Access numbers")
    a.add_argument("--out", required=True)
    a.add_argument("--year", type=int, default=dt.date.today().year)
    a.add_argument("--config")
    x = sp.add_parser("x3", help="build from the newest X3 pull of an environment")
    x.add_argument("--env", choices=sorted(ENV_LABEL), default="mig")
    x.add_argument("--exports", help="a day's X3 pull folder; default the newest for --env")
    x.add_argument("--out", required=True)
    x.add_argument("--register", help="legacy_numbers.csv (Access -> X3 numbers)")
    x.add_argument("--config")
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
            for k in ("x3_customer_labels", "x3_default_label"):   # recorded by the Access save-down: kept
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
    out = Path(a_.out)
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    if a_.cmd == "sheet":       # the spreadsheet's own tabs, forecast, rebates and history: the same report, rebuilt
        conf, blocks = config_from_workbook(a_.workbook)
        data = read_workbook(a_.workbook)
        v = _Grid(summary_grid(a_.workbook, True))
        cur = next((month_of(v(r0, 2)) for r0, k in blocks if k == "current"), None)
        rep = build(data, conf, today=dt.date(cur[0], cur[1], 28) if cur else None)
        shown = re.sub(r"^\d{8}-\d{6}_", "", Path(a_.workbook).name)      # the portal keeps uploads as <stamp>_<name>
        f = write_report(rep, data, out / f"Daily_Sales_Spreadsheet_{stamp}.xlsx", f"the spreadsheet {shown} (its own tabs)")
        res = dict(ok=True, file=f.name, json=f.with_suffix(".json").name, rows={t: len(data.get(t, [])) for t in TABS})
        say(res, f"Saved {f}")
        return 0
    conf = load_conf(a_.config)
    if a_.cmd == "access":
        data = read_access(a_.year)
        labels = customer_labels(data)
        if labels:      # kept in the private settings for the X3 build: X3 customer -> Access's report line label
            conf["x3_customer_labels"] = {**conf.get("x3_customer_labels", {}), **labels}
            Path(a_.config or CONFIG).write_text(json.dumps(conf, indent=1), encoding="utf-8")
        conf["history"] = history_from(out / "months_access", conf)
        rep = build(data, conf)
        snapshot(rep, out / "months_access")
        f = write_report(rep, data, out / f"Daily_Sales_Access_{stamp}.xlsx", "Access SupplyChain (SDILive, read-only)")
        res = dict(ok=True, file=f.name, json=f.with_suffix(".json").name, rows={t: len(data.get(t, [])) for t in TABS},
                   x3_customers=len(labels))
        say(res, f"Saved {f}: OS Orders {len(data['OS Orders'])}, Invoiced {len(data['Invoiced'])}, "
                 f"DNI {len(data['DNI'])}, POR {len(data['POR_TBL'])} rows - the Access numbers as they stand today.")
        return 0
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
    if reps == {}:
        notes.append("no X3 customer -> report line labels in the settings yet: run the Access save-down once "
                     "('access'), which records them; until then every X3 customer counts as unassigned")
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
