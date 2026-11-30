"""
tracker_export.py - the programme tracker's two presentable exports (PM-01, Jira SCRUM-363). Written 30 Nov 2026.

James (30 Nov): "make the issues tracker exportable to an html page and a pretty and super professional s/sheet".

  * report_html(...)  one self-contained web page (no internet needed): headline figures, progress by area, what SDI's
                      tools cover of each report, and every item by area with search and filters. Prints cleanly on
                      A4 landscape. Read-only - for sending round or putting on screen in a meeting.
  * report_xlsx(...)  the Excel copy: a Summary sheet, the Tracker sheet (the one Acuity types in and sends back - its
                      yellow columns are the editable ones and its header stays in row 1, so Import works as before),
                      Reports, and Read me. Colours follow the status; Status / Priority have drop-down lists.
Nothing here reads Jira, Access or Sage X3: it only lays out the items tracker_routes.py hands it (already scrubbed of
customer names by build_tracker.py; finance-only items already left out of Acuity's copy).
"""
import datetime as dt
import html
import io
from collections import Counter

GO_LIVE = dt.date(2027, 1, 4)
# status -> one of four buckets, each with its colour (labelled everywhere it is used, never colour alone)
BUCKETS = [("done", "Done", "1E7A3A", "E3F4E8"), ("prog", "In progress", "3B6EA8", "E6EEF8"),
           ("todo", "Not started", "8A8F8B", "EFEFEC"), ("blocked", "Blocked", "B42318", "FDE2E1")]
BNAME = {k: n for k, n, _, _ in BUCKETS}
STATUS_LIST = ["To Do", "In Progress", "In Review", "Blocked", "Done", "Open", "Answered"]
GROUP_ORDER = ["Data migration - Run 5 fixes", "Data migration", "Live Orders", "Estimating", "Reports",
               "Customer Services", "Customer Services - questions", "Integrations", "Opportunities (SDI Live)",
               "Spreadsheets", "Programme"]
COVER = {"Covered": ("1E7A3A", "E3F4E8"), "Partly": ("A06400", "FFF1C7"), "Not": ("B42318", "FDE2E1")}
PRI = {"P1": ("B42318", "FDE2E1"), "P2": ("A06400", "FFF1C7"), "P3": ("626763", "EFEFEC")}


def bucket(status):
    s = (status or "").strip().lower()
    if s in ("done", "answered", "closed", "resolved", "complete", "completed"):
        return "done"
    if s.startswith("block") or s == "on hold":
        return "blocked"
    if s in ("in progress", "in review", "review", "testing", "in test"):
        return "prog"
    return "todo"


def group_key(g):
    return (GROUP_ORDER.index(g) if g in GROUP_ORDER else len(GROUP_ORDER), g)


def summarise(items, today=None):
    today = today or dt.date.today()
    tot = Counter(bucket(i.get("status")) for i in items)
    groups = {}
    for i in items:
        c = groups.setdefault(i.get("group") or "Other", Counter())
        c[bucket(i.get("status"))] += 1
        c["n"] += 1
    cov = Counter(i.get("coverage") for i in items if i.get("coverage"))
    p1 = sum(1 for i in items if (i.get("priority") or "").upper() == "P1" and bucket(i.get("status")) != "done")
    return dict(n=len(items), tot=tot, groups=sorted(groups.items(), key=lambda kv: group_key(kv[0])), cov=cov,
                p1_open=p1, days=(GO_LIVE - today).days)


def _pct(a, b):
    return f"{round(100 * a / b)}%" if b else "-"


# ------------------------------------------------------------------ the web page
CSS = """
:root{--y:#F5D947;--ink:#1d1e1d;--t:#1f2321;--muted:#626763;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;--soft:#f7f7f4;
  --done:#1E7A3A;--doneb:#E3F4E8;--prog:#3B6EA8;--progb:#E6EEF8;--todo:#8A8F8B;--todob:#EFEFEC;--blocked:#B42318;--blockedb:#FDE2E1;
  --amb:#A06400;--ambb:#FFF1C7;color-scheme:light}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--t);font:13px/1.45 'Segoe UI','Helvetica Neue',Arial,sans-serif;
  -webkit-print-color-adjust:exact;print-color-adjust:exact}
.w{max-width:1440px;margin:0 auto;padding:0 20px}
header{background:radial-gradient(1200px 300px at 85% -40%,rgba(245,217,71,.22),transparent 60%),linear-gradient(135deg,#1b1c1b,#2b2c2a);
  color:#fff;border-bottom:4px solid var(--y)}
header .w{padding-top:22px;padding-bottom:18px}
.brand{color:var(--y);font-weight:800;font-size:12px;letter-spacing:.3px}
h1{margin:4px 0 6px;font-size:30px;letter-spacing:-.4px}
.sub{color:#d2d4d0;max-width:980px;margin:0}
.meta{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
.chip{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.18);border-radius:99px;padding:3px 10px;font-size:12px;color:#eee}
.chip b{color:var(--y)}
main.w{padding-top:20px;padding-bottom:40px}
.kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:12px;margin-bottom:18px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;border-top:4px solid var(--c,var(--ink))}
.kpi .l{color:var(--muted);font-size:12px}.kpi .v{font-size:28px;font-weight:650;font-variant-numeric:tabular-nums;line-height:1.15;margin-top:2px}
.kpi .s{color:var(--muted);font-size:12px}
@media (max-width:900px){.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin-bottom:18px;min-width:0}
.card h2{font-size:16px;margin:0 0 2px}.note{color:var(--muted);font-size:12px;margin:0 0 12px}
.tw{overflow-x:auto}
table{border-collapse:collapse;width:100%}
th,td{padding:7px 9px;border-top:1px solid var(--line);text-align:left;vertical-align:top}
thead th{background:#282928;color:var(--y);font-weight:600;font-size:12px;white-space:nowrap;border-top:0}
thead th:first-child{border-top-left-radius:8px}thead th:last-child{border-top-right-radius:8px}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
tr.total td{font-weight:700;border-top:2px solid var(--ink)}
.bar{display:flex;gap:2px;height:8px;min-width:160px;border-radius:99px;overflow:hidden;margin-top:5px}
.bar span{display:block;height:100%}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin:0 0 10px}
.legend i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.pill{display:inline-block;padding:1px 9px;border-radius:99px;font-size:11px;font-weight:700;white-space:nowrap}
.b-done{background:var(--doneb);color:var(--done)}.b-prog{background:var(--progb);color:var(--prog)}
.b-todo{background:var(--todob);color:#4d524e}.b-blocked{background:var(--blockedb);color:var(--blocked)}
.c-Covered{background:var(--doneb);color:var(--done)}.c-Partly{background:var(--ambb);color:var(--amb)}.c-Not{background:var(--blockedb);color:var(--blocked)}
.p-P1{background:var(--blockedb);color:var(--blocked)}.p-P2{background:var(--ambb);color:var(--amb)}.p-P3{background:var(--todob);color:#4d524e}
.muted{color:var(--muted)}.small{font-size:11.5px}
a{color:var(--prog);text-decoration:none}a:hover{text-decoration:underline}
.ctl{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:12px}
.ctl input,.ctl select{font:inherit;padding:7px 10px;border:1px solid var(--line);border-radius:8px;background:#fff;color:var(--t)}
.ctl input[type=search]{min-width:280px;flex:1 1 280px}
.ctl label{display:flex;gap:6px;align-items:center;color:var(--muted)}
h3.grp{margin:20px 0 8px;font-size:14px;display:flex;align-items:baseline;gap:10px;padding-bottom:6px;border-bottom:2px solid var(--y)}
h3.grp span{font-weight:400;color:var(--muted);font-size:12px}
table.items{table-layout:fixed;min-width:980px}table.items td{overflow-wrap:anywhere}
td.ref{white-space:nowrap;font-weight:700}td.ref a{font-weight:400;font-size:11.5px}
td.item{min-width:300px;max-width:520px}table.items td.item{min-width:0;max-width:none}
table.items td.ref{white-space:normal;overflow-wrap:normal}td.ref a{white-space:nowrap}td.txt{max-width:300px;font-size:12px}
td.who{white-space:nowrap;font-size:11.5px;color:var(--muted)}
footer{color:var(--muted);font-size:11.5px;padding:0 0 30px}
.empty{padding:14px;color:var(--muted)}
@media print{
  @page{size:A4 landscape;margin:10mm}
  body{background:#fff;font-size:10.5px}.ctl{display:none}.card{border:0;padding:0;margin-bottom:12px}
  header{border-bottom-width:3px}.kpi{break-inside:avoid}tr{break-inside:avoid}h3.grp{break-after:avoid}
  .tw{overflow:visible}td.item{min-width:0}.w{max-width:none;padding-left:0;padding-right:0}main.w{padding-top:12px}
}
"""

JS = """
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
function f(){const q=$('#q').value.trim().toLowerCase(),g=$('#g').value,b=$('#b').value,hd=$('#hd').checked;let n=0;
  $$('section.grp').forEach(sec=>{let k=0;const gm=!g||sec.dataset.g===g;
    sec.querySelectorAll('tbody tr').forEach(tr=>{const ok=gm&&(!b||tr.dataset.b===b)&&!(hd&&tr.dataset.b==='done')&&(!q||tr.textContent.toLowerCase().includes(q));
      tr.style.display=ok?'':'none';if(ok)k++});sec.style.display=k?'':'none';n+=k});
  $('#cnt').textContent=n+' of '+$$('section.grp tbody tr').length+' items';$('#none').style.display=n?'none':''}
['#q','#g','#b','#hd'].forEach(s=>$(s).addEventListener('input',f));f();
"""


def _e(v):
    return html.escape(str(v if v is not None else ""))


def _bar(c, n):
    segs = "".join(f'<span style="width:{100 * c[k] / n:.2f}%;background:#{col}" title="{name}: {c[k]} of {n}"></span>'
                   for k, name, col, _ in BUCKETS if c.get(k))
    return f'<div class="bar" role="img" aria-label="{_e(", ".join(f"{name} {c.get(k, 0)}" for k, name, _, _ in BUCKETS))}">{segs}</div>'


def report_html(items, audience, built, jira_url, now=None):
    now = now or dt.datetime.now()
    s = summarise(items, now.date())
    n, tot = s["n"], s["tot"]
    who = "Copy for Acuity" if audience != "sdi" else "SDI copy (all items)"
    days = s["days"]
    kp = [("Items", n, "in this copy", "var(--ink)"),
          ("Done", tot["done"], f"{_pct(tot['done'], n)} of all items, answered included", "var(--done)"),
          ("In progress", tot["prog"], _pct(tot["prog"], n) + " of all items", "var(--prog)"),
          ("Not started", tot["todo"], _pct(tot["todo"], n) + " of all items", "var(--todo)"),
          ("Needed for go-live, still open", s["p1_open"], "priority P1", "var(--blocked)"),
          ("Days to go-live", max(days, 0) if days >= 0 else "Live", "Monday 4 January 2027", "var(--y)")]
    out = [f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Sage X3 programme tracker</title>
<style>{CSS}</style></head><body>
<header><div class="w"><div class="brand">we.are.sdi · Sage X3 programme</div><h1>Programme tracker</h1>
<p class="sub">Every Sage X3 item in one place - Jira, the reports, Customer Services' questions and the data-migration
fixes - with where each one stands, who has it and what happens next.</p>
<div class="meta"><span class="chip"><b>{_e(who)}</b></span><span class="chip">As at {now:%a %d %b %Y, %H:%M}</span>
<span class="chip">Items from Jira {_e(str(built or '')[:16].replace('T', ' '))}</span>
<span class="chip">Go-live Monday 4 January 2027</span></div></div></header>
<main class="w">
<section class="kpis">"""]
    for lab, v, sub, col in kp:
        out.append(f'<div class="kpi" style="--c:{col}"><div class="l">{_e(lab)}</div><div class="v">{_e(v)}</div>'
                   f'<div class="s">{_e(sub)}</div></div>')
    out.append('</section><section class="card"><h2>Progress by area</h2><p class="note">How many items in each area '
               'are done, in progress or not started. "Done" includes answered questions.</p>')
    out.append('<div class="legend">' + "".join(f'<span><i style="background:#{c}"></i>{name}</span>'
                                                for _, name, c, _ in BUCKETS) + '</div>')
    out.append('<div class="tw"><table><thead><tr><th>Area</th><th class="n">Items</th><th class="n">Done</th>'
               '<th class="n">In progress</th><th class="n">Not started</th><th class="n">Blocked</th>'
               '<th class="n">Done %</th><th style="width:28%">Split</th></tr></thead><tbody>')
    for g, c in s["groups"]:
        out.append(f'<tr><td><b>{_e(g)}</b></td><td class="n">{c["n"]}</td><td class="n">{c["done"]}</td>'
                   f'<td class="n">{c["prog"]}</td><td class="n">{c["todo"]}</td><td class="n">{c["blocked"]}</td>'
                   f'<td class="n">{_pct(c["done"], c["n"])}</td><td>{_bar(c, c["n"])}</td></tr>')
    out.append(f'<tr class="total"><td>All areas</td><td class="n">{n}</td><td class="n">{tot["done"]}</td>'
               f'<td class="n">{tot["prog"]}</td><td class="n">{tot["todo"]}</td><td class="n">{tot["blocked"]}</td>'
               f'<td class="n">{_pct(tot["done"], n)}</td><td>{_bar(tot, n) if n else ""}</td></tr></tbody></table></div></section>')

    reps = sorted([i for i in items if i.get("coverage")], key=lambda i: i.get("ref") or i["id"])
    if reps:
        cv = s["cov"]
        out.append('<section class="card"><h2>Reports: what SDI\'s tools already give</h2><p class="note">Each report '
                   'from the 16 Nov report guides, checked strictly against Live Orders, Estimate → X3, Daily Sales and '
                   f'Commercial Invoices: <b>{cv["Covered"]}</b> covered, <b>{cv["Partly"]}</b> partly, '
                   f'<b>{cv["Not"]}</b> not covered (Sage X3\'s own screens only).</p>')
        out.append('<div class="tw"><table><thead><tr><th>Ref</th><th>Report</th><th>Used by</th><th>Sage X3 home</th>'
                   '<th>Covered?</th><th>What SDI\'s tools give</th><th>Still missing</th><th>Status</th></tr></thead><tbody>')
        for i in reps:
            cvg = i.get("coverage", "")
            out.append(f'<tr><td class="ref">{_e(i.get("ref") or i["id"])}</td><td class="item">{_e(i["title"])}</td>'
                       f'<td class="txt">{_e(i.get("users"))}</td><td class="txt">{_e(i.get("x3_home"))}</td>'
                       f'<td><span class="pill c-{_e(cvg)}">{_e("Not covered" if cvg == "Not" else cvg)}</span></td>'
                       f'<td class="txt">{_e(i.get("tools"))}</td><td class="txt">{_e(i.get("gap"))}</td>'
                       f'<td><span class="pill b-{bucket(i.get("status"))}">{_e(i.get("status"))}</span></td></tr>')
        out.append('</tbody></table></div></section>')

    groups = {}
    for i in items:
        groups.setdefault(i.get("group") or "Other", []).append(i)
    out.append('<section class="card"><h2>All items</h2><p class="note">By area. Search looks in every column. '
               'Click a Jira key to open it (SDI and Acuity Jira users).</p><div class="ctl">'
               '<input id="q" type="search" placeholder="Search items, refs, owners, answers…" aria-label="Search">'
               '<select id="g" aria-label="Area"><option value="">All areas</option>'
               + "".join(f'<option>{_e(g)}</option>' for g in sorted(groups, key=group_key))
               + '</select><select id="b" aria-label="Status"><option value="">Any status</option>'
               + "".join(f'<option value="{k}">{name}</option>' for k, name, _, _ in BUCKETS)
               + '</select><label><input id="hd" type="checkbox"> Hide done</label><span class="muted" id="cnt"></span></div>'
               '<p class="empty" id="none" style="display:none">Nothing matches.</p>')
    for g in sorted(groups, key=group_key):
        its = sorted(groups[g], key=lambda i: (bucket(i.get("status")) == "done", i.get("ref") or i["id"]))
        c = Counter(bucket(i.get("status")) for i in its)
        out.append(f'<section class="grp" data-g="{_e(g)}"><h3 class="grp">{_e(g)} <span>{len(its)} items · '
                   f'{c["done"]} done · {c["prog"]} in progress · {c["todo"]} not started</span></h3>'
                   '<div class="tw"><table class="items"><colgroup><col style="width:11%"><col style="width:30%">'
                   '<col style="width:9%"><col style="width:6%"><col style="width:7%"><col style="width:14%">'
                   '<col style="width:14%"><col style="width:9%"></colgroup>'
                   '<thead><tr><th>Ref</th><th>Item</th><th>Status</th><th>Priority</th>'
                   '<th>Owner</th><th>Next action</th><th>Answer / update</th><th>Last change</th></tr></thead><tbody>')
        for i in its:
            b = bucket(i.get("status"))
            jira = i.get("jira") or ""
            link = f'<br><a href="{_e(jira_url + jira)}" target="_blank" rel="noopener">{_e(jira)}</a>' if jira and jira_url else ""
            ref = i.get("ref") or i["id"]
            raised = ", ".join(x for x in (i.get("raised_by"), i.get("raised")) if x)
            sub = " · ".join(x for x in (i.get("area"), f"raised by {raised}" if raised else "") if x)
            ans = _e(i.get("answer"))
            if i.get("notes"):
                ans += ('<br>' if ans else '') + f'<span class="muted">Note: {_e(i["notes"])}</span>'
            pri = i.get("priority") or ""
            pill = f'<span class="pill p-{_e(pri)}">{_e(pri)}</span>' if pri else ""
            out.append(f'<tr data-b="{b}"><td class="ref">{_e(ref)}{link if jira != ref else ""}</td>'
                       f'<td class="item">{_e(i["title"])}' + (f'<div class="muted small">{_e(sub)}</div>' if sub else "")
                       + f'</td><td><span class="pill b-{b}">{_e(i.get("status") or "-")}</span></td>'
                       f'<td>{pill}</td>'
                       f'<td class="txt">{_e(i.get("owner"))}</td><td class="txt">{_e(i.get("next_action"))}</td>'
                       f'<td class="txt">{ans}</td><td class="who">{_e(i.get("changed"))}</td></tr>')
        out.append('</tbody></table></div></section>')
    out.append('</section>')
    left = " Finance-only items are left out of this copy." if audience != "sdi" else ""
    out.append(f'</main><footer class="w">Exported from SDI Intelligence (Tracker) on {now:%d %b %Y at %H:%M}. '
               f'Read-only: to change an item, use the Excel copy or the Tracker page.{left} '
               'Nothing here is read from or written to Sage X3.</footer>'
               f'<script>{JS}</script></body></html>')
    return "".join(out)


# ------------------------------------------------------------------ the Excel workbook
def report_xlsx(items, cols, editable, audience, built, jira_url, now=None):
    """cols: [(key, label)] of the Tracker sheet (row 1 = the labels: Import matches on them); editable: the keys
    Acuity may type in (yellow)."""
    from openpyxl import Workbook
    from openpyxl.formatting.rule import DataBarRule, FormulaRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    now = now or dt.datetime.now()
    s = summarise(items, now.date())
    n, tot = s["n"], s["tot"]
    who = "Copy for Acuity" if audience != "sdi" else "SDI copy (all items)"
    F = lambda c: PatternFill("solid", fgColor=c)
    thin = Side(style="thin", color="E3E4E0")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    DARK, YEL, BAND, YBAND, YBAND2 = "1D1E1D", "F5D947", "F7F7F4", "FFF9DB", "FFF3C4"
    base = "Calibri"

    wb = Workbook()
    wb.properties.title = "SDI - Sage X3 programme tracker"
    wb.properties.creator = "SDI Intelligence"

    # ---- Summary
    sm = wb.active
    sm.title = "Summary"
    sm.sheet_view.showGridLines = False
    sm.column_dimensions["A"].width = 3
    sm.column_dimensions["B"].width = 34
    for c in "CDEFGH":
        sm.column_dimensions[c].width = 16
    sm.column_dimensions["I"].width = 3
    for r in range(1, 6):
        for c in range(1, 10):
            sm.cell(r, c).fill = F(DARK)
    for c in range(1, 10):
        sm.cell(6, c).fill = F(YEL)
    sm.row_dimensions[1].height = 10
    sm.row_dimensions[6].height = 4
    sm["B2"] = "we.are.sdi  ·  Sage X3 programme"
    sm["B2"].font = Font(name=base, size=10, bold=True, color=YEL)
    sm["B3"] = "Programme tracker"
    sm["B3"].font = Font(name=base, size=24, bold=True, color="FFFFFF")
    sm.row_dimensions[3].height = 34
    sm["B4"] = (f"{who}   ·   as at {now:%a %d %b %Y, %H:%M}   ·   items from Jira "
                f"{str(built or '')[:16].replace('T', ' ')}   ·   go-live Monday 4 January 2027")
    sm["B4"].font = Font(name=base, size=10, color="D2D4D0")
    sm.row_dimensions[5].height = 8

    sm["B8"] = "At a glance"
    sm["B8"].font = Font(name=base, size=13, bold=True, color=DARK)
    sm["B9"] = "Every Sage X3 item: Jira, the reports, Customer Services' questions and the data-migration fixes."
    sm["B9"].font = Font(name=base, size=9, color="626763")
    sm["B9"].alignment = Alignment(wrap_text=True, vertical="top")
    tiles = [("Items", n, "in this copy", DARK), ("Done", tot["done"], f"{_pct(tot['done'], n)} - answered included", "1E7A3A"),
             ("In progress", tot["prog"], _pct(tot["prog"], n) + " of items", "3B6EA8"),
             ("Not started", tot["todo"], _pct(tot["todo"], n) + " of items", "8A8F8B"),
             ("P1 still open", s["p1_open"], "needed for go-live", "B42318"),
             ("Days to go-live", max(s["days"], 0) if s["days"] >= 0 else "Live", "Mon 4 Jan 2027", "C9A800")]
    white = Side(style="medium", color="FFFFFF")
    for j, (lab, v, sub, col) in enumerate(tiles):
        c = 3 + j
        for r, (val, font) in zip((8, 9, 10), ((lab, Font(name=base, size=9, color="626763")),
                                                 (v, Font(name=base, size=22, bold=True, color=DARK)),
                                                 (sub, Font(name=base, size=8.5, color="626763")))):
            cell = sm.cell(r, c, val)
            cell.font, cell.fill = font, F(BAND)
            cell.alignment = Alignment(horizontal="left", vertical="center", indent=1, wrap_text=r == 10)
            cell.border = Border(left=white, right=white,
                                 top=Side(style="thick", color=col) if r == 8 else None)
    sm.row_dimensions[8].height = 22
    sm.row_dimensions[9].height = 34
    sm.row_dimensions[10].height = 26

    r0 = 12
    sm.cell(r0, 2, "Progress by area").font = Font(name=base, size=13, bold=True, color=DARK)
    sm.cell(r0 + 1, 2, '"Done" includes answered questions. The bar in Done % is the share done.').font = \
        Font(name=base, size=9, color="626763")
    hdr = ["Area", "Items", "Done", "In progress", "Not started", "Blocked", "Done %"]
    hr = r0 + 2
    for j, h in enumerate(hdr):
        cell = sm.cell(hr, 2 + j, h)
        cell.font, cell.fill = Font(name=base, size=10, bold=True, color=YEL), F("282928")
        cell.alignment = Alignment(horizontal="left" if j == 0 else "right", vertical="center")
    sm.row_dimensions[hr].height = 22
    r = hr
    for k, (g, c) in enumerate(s["groups"]):
        r += 1
        vals = [g, c["n"], c["done"], c["prog"], c["todo"], c["blocked"], (c["done"] / c["n"]) if c["n"] else 0]
        for j, v in enumerate(vals):
            cell = sm.cell(r, 2 + j, v)
            cell.font = Font(name=base, size=10, bold=j == 0, color=DARK)
            cell.fill = F(BAND if k % 2 else "FFFFFF")
            cell.border = Border(bottom=thin)
            cell.alignment = Alignment(horizontal="left" if j == 0 else "right", vertical="center")
        sm.cell(r, 8).number_format = "0%"
    first, last = hr + 1, r
    r += 1
    totals = ["All areas", n, tot["done"], tot["prog"], tot["todo"], tot["blocked"], (tot["done"] / n) if n else 0]
    for j, v in enumerate(totals):
        cell = sm.cell(r, 2 + j, v)
        cell.font = Font(name=base, size=10, bold=True, color=DARK)
        cell.border = Border(top=Side(style="medium", color=DARK))
        cell.alignment = Alignment(horizontal="left" if j == 0 else "right")
    sm.cell(r, 8).number_format = "0%"
    if last >= first:
        sm.conditional_formatting.add(f"H{first}:H{last}", DataBarRule(start_type="num", start_value=0, end_type="num",
                                                                       end_value=1, color="7FC48F", showValue=True))
    r += 2
    cv = s["cov"]
    if cv:
        sm.cell(r, 2, "Reports: what SDI's tools already give").font = Font(name=base, size=13, bold=True, color=DARK)
        sm.cell(r + 1, 2, "From the 16 Nov report guides, checked strictly - see the Reports sheet.").font = \
            Font(name=base, size=9, color="626763")
        r += 2
        for lab, key in (("Covered", "Covered"), ("Partly covered", "Partly"), ("Not covered (Sage X3's own screens)", "Not")):
            fg, bg = COVER[key]
            a = sm.cell(r, 2, lab)
            a.font, a.fill = Font(name=base, size=10, bold=True, color=fg), F(bg)
            b = sm.cell(r, 3, cv.get(key, 0))
            b.font, b.fill = Font(name=base, size=10, bold=True, color=fg), F(bg)
            b.alignment = Alignment(horizontal="right")
            for x in (a, b):
                x.border = Border(bottom=Side(style="thin", color="FFFFFF"))
            r += 1
        r += 1
    sm.cell(r, 2, "How to use this copy").font = Font(name=base, size=13, bold=True, color=DARK)
    for line in ("Type on the Tracker sheet, in the YELLOW columns only (Status, Priority, Owner, Next action, "
                 "Answer / update, Notes). Leave the ID column as it is.",
                 "A new item: add a row at the bottom of the Tracker sheet with the ID blank and the Item filled in.",
                 "Save and send the file back: SDI imports it on the Tracker page, sees every change and takes them in.",
                 "Nothing in this file is linked to Sage X3 or Jira."):
        r += 1
        cell = sm.cell(r, 2, "•  " + line)
        cell.font = Font(name=base, size=10, color=DARK)
    sm.freeze_panes = None
    sm.page_setup.orientation = "landscape"
    sm.page_setup.fitToWidth, sm.page_setup.fitToHeight = 1, 1
    sm.sheet_properties.pageSetUpPr.fitToPage = True
    sm.print_options.horizontalCentered = True
    sm.page_margins.left = sm.page_margins.right = 0.4

    # ---- Tracker (Acuity types here; Import reads row 1's labels)
    ws = wb.create_sheet("Tracker")
    ws.sheet_properties.tabColor = YEL
    ws.append([lab for _, lab in cols])
    keys = [k for k, _ in cols]
    widths = {"id": 12, "ref": 13, "jira": 11, "group": 22, "area": 16, "title": 60, "status": 13, "priority": 9,
              "owner": 14, "next_action": 34, "answer": 50, "notes": 34, "raised_by": 14, "raised": 10, "changed": 22,
              "coverage": 13, "gap": 45}
    wrap = {"title", "answer", "next_action", "notes", "gap", "group", "area"}
    for j, k in enumerate(keys, 1):
        cell = ws.cell(1, j)
        ed = k in editable
        cell.font = Font(name=base, size=10, bold=True, color=DARK if ed else YEL)
        cell.fill = F(YEL if ed else DARK)
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        cell.border = Border(right=Side(style="thin", color="3A3B3A"))
        ws.column_dimensions[get_column_letter(j)].width = widths.get(k, 14)
    ws.row_dimensions[1].height = 30
    for i, it in enumerate(items):
        rr = i + 2
        for j, k in enumerate(keys, 1):
            v = it.get(k, "")
            cell = ws.cell(rr, j, v if v is not None else "")
            ed = k in editable
            cell.fill = F((YBAND2 if i % 2 else YBAND) if ed else (BAND if i % 2 else "FFFFFF"))
            cell.border = box
            cell.font = Font(name=base, size=10, bold=k in ("id",), color=DARK)
            cell.alignment = Alignment(vertical="top", wrap_text=k in wrap)
            if k == "jira" and v and jira_url:
                cell.hyperlink = jira_url + str(v)
                cell.font = Font(name=base, size=10, color="3B6EA8", underline="single")
    last = len(items) + 1
    L = {k: get_column_letter(j) for j, k in enumerate(keys, 1)}

    def colour_rule(col, values, fg, bg):
        ref = f"{L[col]}2"
        cond = ",".join(f'LOWER(TRIM({ref}))="{v.lower()}"' for v in values)
        ws.conditional_formatting.add(f"{L[col]}2:{L[col]}{max(last, 2)}",
                                      FormulaRule(formula=[f"OR({cond})"], stopIfTrue=True,
                                                  font=Font(bold=True, color=fg), fill=F(bg)))
    if "status" in L:
        colour_rule("status", ["Done", "Answered", "Closed", "Resolved"], "1E7A3A", "E3F4E8")
        colour_rule("status", ["In Progress", "In Review"], "3B6EA8", "E6EEF8")
        colour_rule("status", ["Blocked", "On hold"], "B42318", "FDE2E1")
    if "priority" in L:
        for p, (fg, bg) in PRI.items():
            colour_rule("priority", [p], fg, bg)
    if "coverage" in L:
        for cvg, (fg, bg) in COVER.items():
            colour_rule("coverage", [cvg], fg, bg)
    upto = max(last, 2) + 200                               # room for Acuity's new rows
    if "status" in L:
        dv = DataValidation(type="list", formula1='"' + ",".join(STATUS_LIST) + '"', allow_blank=True,
                            errorStyle="warning", showErrorMessage=True, errorTitle="Status",
                            error="Not one of the usual statuses - keep it anyway?", promptTitle="Status",
                            prompt="Pick from the list, or type your own")
        ws.add_data_validation(dv)
        dv.add(f"{L['status']}2:{L['status']}{upto}")
    if "priority" in L:
        dv2 = DataValidation(type="list", formula1='"P1,P2,P3"', allow_blank=True, errorStyle="warning",
                             showErrorMessage=True, errorTitle="Priority",
                             error="P1 = needed for go-live, P2 = before go-live, P3 = after go-live. Keep it anyway?")
        ws.add_data_validation(dv2)
        dv2.add(f"{L['priority']}2:{L['priority']}{upto}")
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(keys))}{max(last, 2)}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A3
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:1"
    ws.oddHeader.left.text = "SDI  ·  Sage X3 programme tracker"
    ws.oddHeader.right.text = f"{who}  ·  {now:%d %b %Y}"
    ws.oddFooter.right.text = "Page &P of &N"
    ws.page_margins.left = ws.page_margins.right = 0.3

    # ---- Reports
    reps = sorted([i for i in items if i.get("coverage")], key=lambda i: i.get("ref") or i["id"])
    if reps:
        rp = wb.create_sheet("Reports")
        rcols = [("ref", "Ref", 10), ("title", "Report", 40), ("users", "Used by", 22), ("x3_home", "Sage X3 home", 40),
                 ("guide", "Report guide", 20), ("coverage", "SDI's tools cover it?", 14),
                 ("tools", "What SDI's tools give", 50), ("gap", "Still missing", 45), ("status", "Status", 13)]
        for j, (k, lab, w) in enumerate(rcols, 1):
            cell = rp.cell(1, j, lab)
            cell.font, cell.fill = Font(name=base, size=10, bold=True, color=YEL), F(DARK)
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            rp.column_dimensions[get_column_letter(j)].width = w
        rp.row_dimensions[1].height = 30
        for i, it in enumerate(reps):
            for j, (k, _, _) in enumerate(rcols, 1):
                v = it.get(k, "")
                if k == "coverage" and v == "Not":
                    v = "Not covered"
                cell = rp.cell(i + 2, j, v)
                cell.font = Font(name=base, size=10, bold=k == "ref", color=DARK)
                cell.fill = F(BAND if i % 2 else "FFFFFF")
                cell.border = box
                cell.alignment = Alignment(vertical="top", wrap_text=k not in ("ref", "status"))
                if k == "coverage":
                    key = it.get("coverage")
                    if key in COVER:
                        cell.font = Font(name=base, size=10, bold=True, color=COVER[key][0])
                        cell.fill = F(COVER[key][1])
        rp.freeze_panes = "C2"
        rp.auto_filter.ref = f"A1:{get_column_letter(len(rcols))}{len(reps) + 1}"
        rp.page_setup.orientation = "landscape"
        rp.page_setup.fitToWidth, rp.page_setup.fitToHeight = 1, 0
        rp.sheet_properties.pageSetUpPr.fitToPage = True
        rp.print_title_rows = "1:1"

    # ---- Read me
    rm = wb.create_sheet("Read me")
    rm.sheet_view.showGridLines = False
    rm.column_dimensions["A"].width = 3
    rm.column_dimensions["B"].width = 18
    rm.column_dimensions["C"].width = 100
    rm["B2"] = "How to use this copy"
    rm["B2"].font = Font(name=base, size=16, bold=True, color=DARK)
    rm["B3"] = f"SDI - Sage X3 programme tracker. {who}, exported {now:%d %b %Y %H:%M}."
    rm["B3"].font = Font(name=base, size=10, color="626763")
    steps = [("1", "Type on the Tracker sheet, in the YELLOW columns only: Status, Priority, Owner, Next action, "
                   "Answer / update, Notes. Status and Priority have drop-down lists."),
             ("2", "Leave the ID column as it is - it is how your changes are matched back to each item."),
             ("3", "A new item: add a row at the bottom with the ID left blank and the Item filled in."),
             ("4", "Save the file and send it back. SDI imports it on the Tracker page, sees each change, and takes "
                   "them in.")]
    r = 5
    for a, b in steps:
        rm.cell(r, 2, a).font = Font(name=base, size=11, bold=True, color=DARK)
        rm.cell(r, 2).alignment = Alignment(horizontal="right", vertical="top")
        rm.cell(r, 3, b).font = Font(name=base, size=10, color=DARK)
        rm.cell(r, 3).alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    r += 1
    rm.cell(r, 2, "Colours").font = Font(name=base, size=12, bold=True, color=DARK)
    legend = [("Status", "Done / Answered", "1E7A3A", "E3F4E8"), ("Status", "In Progress / In Review", "3B6EA8", "E6EEF8"),
              ("Status", "Blocked", "B42318", "FDE2E1"), ("Status", "To Do / Open (not started)", DARK, YBAND),
              ("Priority", "P1 - needed for go-live (Mon 4 Jan 2027)", "B42318", "FDE2E1"),
              ("Priority", "P2 - define or resolve before go-live", "A06400", "FFF1C7"),
              ("Priority", "P3 - after go-live", "626763", "EFEFEC"),
              ("Coverage", "Covered / Partly / Not covered by SDI's own tools (Reports sheet)", "A06400", "FFF1C7"),
              ("Column", "Yellow = you can type here; the others come from Jira", DARK, YEL)]
    for kind, text, fg, bg in legend:
        r += 1
        a = rm.cell(r, 2, kind)
        a.font = Font(name=base, size=10, color="626763")
        b = rm.cell(r, 3, text)
        b.font, b.fill = Font(name=base, size=10, bold=True, color=fg), F(bg)
        b.border = Border(bottom=Side(style="thin", color="FFFFFF"))
    r += 2
    rm.cell(r, 2, "Sheets").font = Font(name=base, size=12, bold=True, color=DARK)
    for a, b in (("Summary", "Headline figures and progress by area."),
                 ("Tracker", "Every item - the one to type in and send back."),
                 ("Reports", "Each report from the 16 Nov guides: who uses it, its Sage X3 home, what SDI's tools give "
                             "and what is still missing."),
                 ("Read me", "This page.")):
        r += 1
        rm.cell(r, 2, a).font = Font(name=base, size=10, bold=True, color=DARK)
        rm.cell(r, 3, b).font = Font(name=base, size=10, color=DARK)
    if audience != "sdi":
        r += 2
        rm.cell(r, 2, "Note").font = Font(name=base, size=10, bold=True, color=DARK)
        rm.cell(r, 3, "Finance-only items are left out of this copy.").font = Font(name=base, size=10, color=DARK)

    rm.page_setup.fitToWidth, rm.page_setup.fitToHeight = 1, 0
    rm.sheet_properties.pageSetUpPr.fitToPage = True

    wb.active = 0
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
