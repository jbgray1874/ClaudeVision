"""Makes SDI_Intelligence_overview.html: a short, high-level guide to SDI Intelligence (the SDI intranet portal) for
someone new to it - what each Sage X3 screen is for, who it's for, and a direct link to each (3 Dec, for Kayleigh).
No screenshots and no real data: each screen's own 📖 User guide has the step-by-step detail.

    python make_sdi_intelligence_overview.py <out.html>
"""
import datetime as dt
import sys
from pathlib import Path

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "SDI_Intelligence_overview.html")
TODAY = dt.date.today().strftime("%-d %B %Y")
PORTAL = "https://sdi-app01.sdi.local:8443"

SCREENS = [
    ("Live Orders Sage X3", "liveorders", "Production, Purchasing, Customer Services",
     "The production board, from Sage X3's works orders: red / amber / green for every job, in weekly sections, with "
     "the hours still to do by week and shop. Its tabs include <b>WO Suggestions</b> (works orders to raise) and "
     "<b>PO Suggestions</b> (what to buy). Click a line for why it's red or amber and its full bill of materials. "
     "Notes typed on a line are shared with everyone. Its <b>Capacity</b> tab has Production's Metal and Joinery "
     "capacity charts, with jobs pencilled in."),
    ("Prototype Orders Sage X3", "protoorders", "Production, Projects, Customer Services",
     "Every prototype job by its project: the open order lines, stock, works orders and purchase orders, and the "
     "project's invoices and deliveries. Each line says why it's red, amber or green, and the agreed action can be "
     "typed against it."),
    ("SDI Sage X3 Search", "x3search", "Everyone",
     "Look anything up in Sage X3: the parts list (stock, what's due in, what's needed), purchase orders and sales "
     "orders, searched column by column. The explorer shows any part's bill of materials and route through every "
     "level, where it's used and its open orders."),
    ("Estimate → Sage X3", "estx3", "Estimating",
     "Turns an estimating spreadsheet into the part, bill of materials and route Sage X3 needs, checks them, and can "
     "load them into the Sage X3 test system."),
    ("Commercial Invoices Sage X3", "comminv", "Logistics",
     "Commercial invoices for export shipments, made from Sage X3's pick tickets, with several pick tickets on one "
     "invoice. Each invoice is saved as a PDF and an Excel copy in K:\\Logistics\\Commercial Invoices, and past "
     "invoices can be found and reprinted."),
    ("Daily Sales Sage X3", "dailysales", "Finance only",
     "Finance's Daily Sales &amp; Invoice report, built from Sage X3: open orders, invoices, deliveries not yet "
     "invoiced, the months ahead and the order book. It opens with the Finance passcode, which is given in person."),
    ("Regional Revenue Generation Sage X3", "regrevenue", "The board and Finance",
     "Sage X3 revenue by where the product comes from: in-house, China, Poland, sub-con UK, design work and other "
     "overseas, for any period, against last year, down to the invoice line. It opens with its own passcode, given "
     "in person."),
    ("Tracker Sage X3", "tracker", "Everyone",
     "Every Sage X3 item in one list: the Jira items, Customer Services' Sage questions, the data-migration fixes and "
     "which reports are covered. Filter by group or status. Anyone can add an update: type your name at the top "
     "first, then click an item."),
]
OTHER = ["Dashboard", "AI Tools", "Files &amp; Directories", "Status Reports", "Go-Live Guide", "Testing",
         "Permissions", "Architecture", "R&amp;D Capture", "Servers", "AI Programme"]

rows = "\n".join(
    f'<tr><td><b>{name}</b></td><td>{what}</td><td>{who}</td>'
    f'<td><a href="{PORTAL}/#{view}">{PORTAL}/#{view}</a></td></tr>'
    for name, view, who, what in SCREENS)

page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>SDI Intelligence - quick guide</title>
<style>
:root{{--y:#F5D947;--ink:#1d1e1d;--t:#1f2321;--muted:#5f6460;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;--soft:#f7f7f4;
  --g:#1e7a3a;--a:#a06400;--link:#1d5fa8}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;
  --card:#1c1d1c;--soft:#222322;--g:#7fd39a;--a:#f2c661;--link:#8cc0ff}}}}
:root[data-theme="dark"]{{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;--card:#1c1d1c;--soft:#222322;
  --g:#7fd39a;--a:#f2c661;--link:#8cc0ff}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--t);font:15px/1.55 'Segoe UI','Helvetica Neue',Arial,sans-serif}}
a{{color:var(--link)}}
header{{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;border-bottom:4px solid var(--y)}}
.w{{max-width:1040px;margin:0 auto;padding:0 16px}}header .w{{padding-top:24px;padding-bottom:20px}}
.brand{{color:var(--y);font-weight:800;font-size:12px}}h1{{margin:4px 0 6px;font-size:28px;letter-spacing:-.3px}}
.sub{{color:#d2d4d0;margin:0}}main.w{{padding-top:22px;padding-bottom:40px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:18px}}
h2{{font-size:18px;margin:0 0 8px}}
.where{{background:var(--soft);border-left:4px solid var(--y);padding:8px 12px;border-radius:6px;margin:8px 0}}
ul{{margin:6px 0 0 20px;padding:0}}li{{margin:3px 0}}
table{{border-collapse:collapse;width:100%;font-size:14px;margin-top:6px}}th,td{{border-top:1px solid var(--line);padding:8px;text-align:left;vertical-align:top}}
th{{background:var(--ink);color:#fff;font-weight:600}}td a{{word-break:break-all}}.tw{{overflow-x:auto}}
.state{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:8px}}
.state div{{border:1px solid var(--line);border-radius:10px;padding:10px 12px}}.state .t{{display:block;font-weight:700}}
.ok{{border-top:4px solid var(--g)!important}}.next{{border-top:4px solid var(--a)!important}}.later{{border-top:4px solid var(--muted)!important}}
@media (max-width:700px){{.state{{grid-template-columns:1fr}}}}
.muted{{color:var(--muted)}}code{{background:var(--soft);border:1px solid var(--line);border-radius:4px;padding:0 4px;font-size:13px}}
footer{{color:var(--muted);font-size:13px;padding:0 16px 30px}}
@page{{size:A4;margin:12mm}}
@media print{{body{{background:#fff;font-size:12px}}.card{{break-inside:avoid;border:1px solid #ddd}}
  header{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}th{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}}}
</style></head><body>
<header><div class="w"><div class="brand">we.are.sdi · SDI Intelligence</div><h1>SDI Intelligence: a quick guide</h1>
<p class="sub">SDI's intranet portal: the Sage X3 screens, what each one is for, who it's for, and a direct link to each. {TODAY}.</p></div></header>
<main class="w">

<section class="card"><h2>Where it stands</h2>
<div class="state"><div class="ok"><span class="t">Ready to try now</span>The Sage X3 screens on <b>We are SDI</b>, the Sage X3 test system. The data is test data, so it won't match Access yet.</div>
<div class="next"><span class="t">Nothing changes yet</span>Keep working in Access as normal until go-live. The screens are for trying out and feedback.</div>
<div class="later"><span class="t">From go-live (4 January)</span>The same screens read live Sage X3.</div></div></section>

<section class="card"><h2>Opening it</h2>
<div class="where">Open <a href="{PORTAL}">{PORTAL}</a> in Edge or Chrome, on a PC on the SDI network.</div>
<ul>
<li>The <b>menu</b> is on the left. The Sage X3 screens are the ones ending in <b>"Sage X3"</b>.</li>
<li>The <b>direct links</b> below open a screen straight away. Save the ones you use as favourites.</li>
<li>Every Sage X3 screen has a <b>📖 User guide</b> button (top right) with step-by-step instructions and pictures, and a <b>🏗 Architecture</b> button showing where its information comes from.</li>
<li>Choose <b>We are SDI (UAT)</b> at the top of a screen when it offers a choice. <b>SDI Mig</b> is the copy used for the data migration.</li>
</ul></section>

<section class="card"><h2>The Sage X3 screens</h2>
<div class="tw"><table><thead><tr><th style="width:17%">Screen (menu name)</th><th>What it's for</th><th style="width:15%">Who it's for</th><th style="width:22%">Direct link</th></tr></thead>
<tbody>
{rows}
</tbody></table></div></section>

<section class="card"><h2>Good to know</h2>
<ul>
<li><b>They read Sage X3; they don't change it.</b> The exceptions are the notes and actions you type, which the portal keeps (with your name and the time), and Estimate → Sage X3, which loads into the test system only.</li>
<li><b>How up to date it is:</b> each screen says which day's Sage X3 data it's showing. On Live Orders, <b>↻ Regenerate</b> reads fresh data; <b>⟳ Refresh</b> just reloads the page.</li>
<li><b>Excel:</b> most lists have a <b>⬇ Excel</b> button that downloads exactly what you've filtered.</li>
<li><b>Wide tables</b> have a scroll bar above as well as below. On Live Orders you can widen a column by dragging the edge of its heading.</li>
<li><b>Daily Sales</b> is for Finance only and opens with the Finance passcode; <b>Regional Revenue</b> has its own passcode. Both are given in person.</li>
</ul></section>

<section class="card"><h2>Also on the menu</h2>
<p style="margin:0">The portal's own pages: {", ".join(OTHER)}.</p></section>

<section class="card"><h2>Questions or something not right?</h2>
<p style="margin:0">Send James Gray a screenshot and a line about what you were doing. Ideas for anything you'd like to see are just as welcome.</p></section>

</main>
<footer class="w">SDI Intelligence · quick guide · {TODAY}. Each screen's 📖 User guide has the full detail.</footer>
</body></html>
"""
OUT.write_text(page, encoding="utf-8")
print(OUT)
