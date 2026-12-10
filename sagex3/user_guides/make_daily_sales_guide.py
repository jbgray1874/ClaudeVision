"""Makes Daily_Sales_how_to.html: Selina's step-by-step guide to testing the portal's Daily Sales & Invoice Report on
Sage X3 (We are SDI), with the screenshots built in. The screenshots were made on a test copy with made-up demo figures
- no real customer, person, rebate or sales figure.

    python make_daily_sales_guide.py <folder with 0_passcode.png .. 9_reports_built.png> <out.html>

The table of tabs comes from daily_sales.ABOUT - the same text the report workbook carries on "About this report".
"""
import base64
import html
import importlib.util
import sys
from pathlib import Path

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
spec = importlib.util.spec_from_file_location(
    "daily_sales", Path(__file__).resolve().parents[1] / "reports" / "daily_sales" / "daily_sales.py")
ds = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ds)

img = lambda n: "data:image/png;base64," + base64.b64encode((D / n).read_bytes()).decode()
fig = lambda n, cap, alt: f'<figure><img src="{img(n)}" alt="{html.escape(alt)}"><figcaption>{cap}</figcaption></figure>'
e = html.escape
tabs = "".join(f"<tr><td><b>{e(t)}</b></td><td>{e(w)}</td><td>{e(s)}</td><td class='muted'>{e(o)}</td></tr>"
               for t, w, s, o in ds.ABOUT)

page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Daily Sales - how to test it</title>
<style>
:root{{--y:#F5D947;--ink:#1d1e1d;--t:#1f2321;--muted:#5f6460;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;color-scheme:light}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--t);font:15px/1.55 'Segoe UI','Helvetica Neue',Arial,sans-serif}}
header{{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;border-bottom:4px solid var(--y)}}
.w{{max-width:1040px;margin:0 auto;padding:0 20px}}header .w{{padding-top:24px;padding-bottom:20px}}
.brand{{color:var(--y);font-weight:800;font-size:12px}}h1{{margin:4px 0 6px;font-size:28px;letter-spacing:-.3px}}
.sub{{color:#d2d4d0;margin:0}}main.w{{padding-top:22px;padding-bottom:40px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:18px}}
h2{{font-size:18px;margin:0 0 6px;display:flex;align-items:center;gap:10px}}h3{{font-size:15px;margin:14px 0 4px}}
.n{{display:inline-flex;align-items:center;justify-content:center;min-width:28px;height:28px;border-radius:8px;background:var(--ink);color:var(--y);font-weight:800;font-size:14px}}
.where{{background:#f7f7f4;border-left:4px solid var(--y);padding:8px 12px;border-radius:6px;margin:8px 0}}
figure{{margin:12px 0 4px}}figure img{{width:100%;height:auto;border:1px solid var(--line);border-radius:10px;display:block}}
figcaption{{color:var(--muted);font-size:13px;margin-top:6px}}ul,ol{{margin:6px 0 0 20px;padding:0}}li{{margin:3px 0}}
.state{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:8px}}
.state div{{border:1px solid var(--line);border-radius:10px;padding:10px 12px}}.state .t{{display:block;font-weight:700}}
.state .ok{{border-top:4px solid #1e7a3a}}.state .next{{border-top:4px solid #a06400}}.state .later{{border-top:4px solid #888}}
table{{border-collapse:collapse;width:100%;font-size:13.5px;margin-top:6px}}th,td{{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:#282928;color:var(--y);font-weight:600}}.muted{{color:var(--muted)}}
.glance{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}.glance div{{border:1px solid var(--line);border-radius:10px;padding:10px 12px}}
@media (max-width:760px){{.state,.glance{{grid-template-columns:1fr}}}}
@media print{{body{{background:#fff}}.card{{break-inside:avoid-page}}figure{{break-inside:avoid}}}}
</style></head><body>
<header><div class="w"><div class="brand">we.are.sdi · Finance</div><h1>Daily Sales &amp; Invoice Report: how to test it</h1>
<p class="sub">Finance's Daily Sales &amp; Invoice spreadsheet, rebuilt in SDI Intelligence on Sage X3 only. A step-by-step guide for testing on We are SDI. 1 December 2026.</p></div></header>
<main class="w">

<section class="card"><h2>Where it stands</h2>
<div class="state"><div class="ok"><span class="t">Ready to test now</span>The whole report on <b>We are SDI</b>, the Sage X3 test system: open orders, invoices, deliveries, the Summary, the months ahead, Finance inputs, searching and Excel.</div>
<div class="next"><span class="t">In test, the figures are small</span>We are SDI holds the migrated open orders plus only the invoices and deliveries made in testing. Check that the report <i>works</i> and <i>reads right</i>, not the totals.</div>
<div class="later"><span class="t">From go-live (4 January)</span>The same report on live Sage X3 replaces refreshing the spreadsheet.</div></div>
<p style="margin:10px 0 0"><b>Nothing changes for Finance yet:</b> the spreadsheet carries on as normal until go-live. The report reads Sage X3 and never changes it, and it doesn't read Access at all.</p></section>

<section class="card"><h2>At a glance</h2>
<div class="glance"><div><b>Where:</b> SDI Intelligence, <b>https://sdi-app01.sdi.local:8443</b> → <b>Daily Sales</b> in the menu.</div>
<div><b>Finance only:</b> it needs the <b>Finance passcode</b> (given to you in person, never by email), because it shows sales by customer and the rebates.</div>
<div><b>Each day:</b> open it → update the rebates if they've changed → <b>Build</b> → look through it → <b>⬇ Download workbook</b> if you want Excel.</div>
<div><b>No refresh, no month-end copy and paste:</b> Build reads Sage X3 there and then, and each month freezes itself.</div></div></section>

<section class="card"><h2><span class="n">1</span> Open it</h2>
<ul><li>Open <b>Daily Sales</b> from the portal's menu.</li><li>Type the <b>Finance passcode</b> and press <b>Open</b>. It is kept only in that browser tab; <b>🔒 Lock</b> (top right) forgets it.</li>
<li>Five wrong tries lock the page for a minute.</li></ul>
{fig("0_passcode.png", "The page asks for the Finance passcode first.", "Finance passcode box")}</section>

<section class="card"><h2><span class="n">2</span> Check it's ready</h2>
<ul><li>At the top, make sure <b>We are SDI (UAT)</b> is selected (yellow).</li>
<li>The <b>Status</b> box says what the report has to work with:
<ul><li><b>Settings</b> - the report lines and Finance's figures (should show the number of lines, e.g. "13 lines").</li>
<li><b>Report lines for Sage X3 customers</b> - how many customers have an account manager (from the account manager mapping).</li>
<li><b>Sage X3 We are SDI - newest pull</b> - the date of the latest Live Orders pull, which the open orders come from.</li></ul></li>
<li>The set-up (Finance's spreadsheet and the account manager mapping) is done once by James / Finance - you don't need to do it. See <i>When to load them again</i> below.</li></ul>
{fig("1_page_top.png", "The page once opened: We are SDI selected, the three steps, the set-up box and the account manager mapping just added.", "Daily Sales page top")}
{fig("2_setup_status.png", "Set-up (left) and Status (right): settings, report lines, the newest Sage X3 pulls and the reports built.", "Set-up and status")}</section>

<section class="card"><h2><span class="n">3</span> Finance inputs: rebates, forecast, budget</h2>
<p>Some figures are in no system - Finance decides them. They're typed here, instead of in the spreadsheet:</p>
<ul><li><b>Estimated rebates</b> - per report line, for this month and the next three. Total sales = invoiced less these; AM gross = invoiced plus these.</li>
<li><b>Forecast</b> - per report line, for the same months (the Summary's <i>Forecast (frozen)</i> column and the months ahead).</li>
<li><b>Budget</b> - the year's sales budget, for the headline's <i>Loaded Vs Budget FY</i>.</li></ul>
<ol><li>Type <b>your name</b> (the change log records who changed what).</li><li>Click a box and type the figure. A changed box turns yellow; the total updates.</li>
<li>Press <b>Save changes</b>. <b>Undo unsaved changes</b> puts it back as it was.</li><li>The <b>Changes</b> tab shows every change: when, who, the old and the new figure.</li></ol>
{fig("3_finance_inputs.png", "Finance inputs: one rebate changed (yellow) before saving. Demo figures.", "Finance inputs")}
{fig("3b_changes.png", "The Changes tab: who changed what, when, from and to.", "Change log")}</section>

<section class="card"><h2><span class="n">4</span> Build the report</h2>
<ul><li>Press <b>Build from We are SDI</b>. It reads Sage X3's invoices, deliveries and customers there and then (read-only), with the open orders and purchase orders from Live Orders' pull. Allow a minute or two.</li>
<li>The <b>Notes</b> box at the top says what was read (e.g. "Sage X3 pulled just now: sales_invoices: 30 rows …") and anything left out.</li>
<li>The five <b>headline</b> tiles: Total Sales YTD, Sales Loaded YTD, Sales Forecast FY, Sales Loaded FY, Loaded Vs Budget FY.</li>
<li>The <b>Summary</b>: one row per report line (account manager) for the reporting month - this month from its first working day.</li></ul>
<table><tr><th>Column</th><th>How it's worked out</th></tr>
<tr><td>Forecast (frozen)</td><td>Finance's forecast for the month (Finance inputs)</td></tr>
<tr><td>Loaded</td><td>Open orders due this month (by customer date) plus this month's invoices</td></tr>
<tr><td>Est. rebates</td><td>Finance's estimated rebates (Finance inputs)</td></tr>
<tr><td>Invoiced</td><td>This month's invoices and credit notes, net of VAT</td></tr>
<tr><td>DNI</td><td>Delivered, not yet invoiced, delivered this month</td></tr>
<tr><td>Total sales / AM gross</td><td>Invoiced less / plus the rebates</td></tr></table>
{fig("4_report_summary.png", "A report: the Notes, the headline and the Summary by report line. Demo figures.", "Report summary")}</section>

<section class="card"><h2><span class="n">5</span> Months ahead and past months</h2>
<ul><li><b>Months ahead</b> - forecast, loaded, estimated rebates and loaded less rebates for the next three months.</li>
<li><b>Past months</b> - the closed months, frozen at each month end. Click a month to see its lines. Nobody copies and pastes values any more: each Build keeps the month's figures, so a closed month freezes itself.</li></ul>
{fig("5_months_ahead.png", "Months ahead. Demo figures.", "Months ahead")}
{fig("6_past_months.png", "Past months, frozen at each month end. Demo figures.", "Past months")}</section>

<section class="card"><h2><span class="n">6</span> The data tabs, search and Excel</h2>
<ul><li><b>OS Orders</b>, <b>Invoiced</b>, <b>DNI</b> and <b>POR_TBL</b> have the spreadsheet's own columns (and the old Access number beside Sage X3's, from go-live).</li>
<li>Type in the search box - a customer, order, invoice or part number; several words narrow it - and press <b>Search</b>. The first 300 matches show, with the full count.</li>
<li><b>⬇ Excel</b> saves every row that matches (all of them) as a spreadsheet.</li></ul>
{fig("7_invoiced_search.png", "The Invoiced tab searched for one customer, with ⬇ Excel beside the search. Demo figures.", "Invoiced tab")}
{fig("8_dni.png", "The DNI tab: delivered, not yet invoiced. Demo figures.", "DNI tab")}</section>

<section class="card"><h2><span class="n">7</span> Download the whole report, and past reports</h2>
<ul><li><b>⬇ Download workbook</b> (in the report's top line) saves the whole report as Excel: Summary, About this report, OS Orders, Invoiced, DNI, SO PIVOT and POR_TBL.</li>
<li>Every report built is kept on the server and listed under <b>Reports built</b> - click one to open it again.</li></ul>
{fig("9_reports_built.png", "Status and Reports built: click a report to open it again.", "Reports built")}</section>

<section class="card"><h2>Every tab, and where its data comes from</h2>
<p>The same table is in every downloaded workbook, on the <b>About this report</b> tab.</p>
<table><tr><th>Tab</th><th>What it shows</th><th>Where the data comes from (Sage X3 only)</th><th>In today's spreadsheet</th></tr>{tabs}</table></section>

<section class="card"><h2>When to load the spreadsheet or the mapping again (James / Finance)</h2>
<table><tr><th>What</th><th>Load it again when…</th><th>Not needed for…</th></tr>
<tr><td><b>Finance's spreadsheet</b><br><span class="muted">"Finance's spreadsheet - set-up only, not daily"</span></td>
<td>Only: after Finance's <b>November</b> month-end and after the <b>December</b> month-end (those months' sales are in Access, so they come in as closed months); or if Finance change the <b>report lines</b> before go-live.</td>
<td>Daily use; rebates, forecast or budget (type them in Finance inputs). Loading it replaces those figures for the months it has.</td></tr>
<tr><td><b>Account manager mapping</b><br><span class="muted">"＋ Add the account manager mapping"</span></td>
<td>Whenever customers move to a different account manager, or new customers are added - until Sage X3 holds each customer's sales rep and report line itself.</td>
<td>Anything else.</td></tr></table></section>

<section class="card"><h2>What to try</h2>
<ol><li>Open it with the passcode; check We are SDI is selected and Status shows the settings and report lines.</li>
<li>Change one rebate in Finance inputs, save, and check it in the Changes tab.</li>
<li>Press Build; read the Notes; check the rebate you changed shows on its line (Est. rebates, Total sales, AM gross).</li>
<li>Look at Months ahead and Past months.</li>
<li>Search Invoiced for one customer, then ⬇ Excel; open the file.</li>
<li>⬇ Download workbook; open it and look at each tab, including <i>About this report</i> and <i>SO PIVOT</i>.</li>
<li>Compare the layout with today's spreadsheet: same lines, same columns, anything missing?</li></ol></section>

<section class="card"><h2>Good to know in test</h2>
<ul><li><b>Small figures:</b> We are SDI has only test invoices and deliveries, so Invoiced and DNI are small.</li>
<li><b>DNI:</b> only deliveries confirmed (validated) in Sage X3 count - until then the goods haven't left stock. The Notes say how many were left out.</li>
<li><b>Account managers:</b> each customer's line comes from the account manager mapping; customers not in it count as unassigned (Accounts - All Other).</li>
<li><b>November:</b> until Finance's November month-end is loaded, the year-to-date figures don't include November.</li></ul></section>

<section class="card"><h2>Tell us</h2>
<ul><li>Anything that reads wrong, is missing, or is laid out differently from today's spreadsheet.</li>
<li>Whether the Finance inputs cover everything Finance types today.</li>
<li>What you would want on the page that the spreadsheet doesn't do.</li></ul>
<p class="muted">The screenshots use made-up demo figures (demo customers, people and amounts), not real ones.</p></section>
</main></body></html>"""
OUT.write_text(page, encoding="utf-8")
print(OUT, round(OUT.stat().st_size / 1024), "KB")
