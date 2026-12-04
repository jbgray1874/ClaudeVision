"""Makes SDI_X3_screens_Sales_and_Prototype.html: a write-up for Marc (Acuity) of two of the Sage X3 screens SDI has
built - the Sales orders list on SDI Sage X3 Search, and Prototype Orders - what each does, where it stands, the
feedback so far and the points we'd like Acuity's view on (James, 4 Dec: "a write up with html attachment and details
for Marc from Acuity also so he can see what's done").

Functional only: what the screens show and the rules behind them. No portal addresses (Acuity aren't on SDI's network)
and nothing about how the screens connect to Sage X3. No real data: the step-by-step guides that go with it have
pictures taken on made-up test data.

    python make_screens_for_acuity.py <out.html>
"""
import datetime as dt
import sys
from pathlib import Path

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "SDI_X3_screens_Sales_and_Prototype.html")
TODAY = dt.date.today().strftime("%-d %B %Y")

SO_COLS = ("SO, line, customer and name, customer's reference, order date, required date, ship date, part, "
           "description, revision, <b>ordered, delivered, outstanding, invoiced</b>, unit, price, currency, open, "
           "line status, project, entered by")

page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Sage X3 screens for SDI</title>
<style>
:root{{--y:#F5D947;--ink:#1d1e1d;--t:#1f2321;--muted:#5f6460;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;--soft:#f7f7f4;
  --g:#1e7a3a;--gb:#e3f4e8;--a:#a06400;--ab:#fff1c7;--r:#b42318;--rb:#fde2e1}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;
  --card:#1c1d1c;--soft:#222322;--g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;--r:#ff998d;--rb:#3a1d1b}}}}
:root[data-theme="dark"]{{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;--card:#1c1d1c;--soft:#222322;
  --g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;--r:#ff998d;--rb:#3a1d1b}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--t);font:15px/1.55 'Segoe UI','Helvetica Neue',Arial,sans-serif}}
header{{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;border-bottom:4px solid var(--y)}}
.w{{max-width:1040px;margin:0 auto;padding:0 16px}}header .w{{padding-top:24px;padding-bottom:20px}}
.brand{{color:var(--y);font-weight:800;font-size:12px}}h1{{margin:4px 0 6px;font-size:28px;letter-spacing:-.3px}}
.sub{{color:#d2d4d0;margin:0}}main.w{{padding-top:22px;padding-bottom:40px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:18px}}
h2{{font-size:18px;margin:0 0 8px;display:flex;align-items:center;gap:10px}}h3{{font-size:15px;margin:14px 0 4px}}
.n{{display:inline-flex;align-items:center;justify-content:center;min-width:28px;height:28px;border-radius:8px;background:var(--ink);color:var(--y);font-weight:800}}
.where{{background:var(--soft);border-left:4px solid var(--y);padding:8px 12px;border-radius:6px;margin:8px 0}}
ul,ol{{margin:6px 0 0 20px;padding:0}}li{{margin:3px 0}}
table{{border-collapse:collapse;width:100%;font-size:14px;margin-top:6px}}th,td{{border-top:1px solid var(--line);padding:8px;text-align:left;vertical-align:top}}
th{{background:var(--ink);color:#fff;font-weight:600}}.tw{{overflow-x:auto}}
.state{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:8px}}
.state div{{border:1px solid var(--line);border-radius:10px;padding:10px 12px}}.state .t{{display:block;font-weight:700}}
.ok{{border-top:4px solid var(--g)!important}}.next{{border-top:4px solid var(--a)!important}}.later{{border-top:4px solid var(--muted)!important}}
.rag{{display:inline-block;min-width:62px;text-align:center;border-radius:6px;padding:1px 8px;font-weight:700;font-size:12px}}
.R{{background:var(--rb);color:var(--r)}}.A{{background:var(--ab);color:var(--a)}}.G{{background:var(--gb);color:var(--g)}}
.new{{display:inline-block;background:var(--y);color:#1d1e1d;border-radius:5px;padding:0 6px;font-size:11px;font-weight:800;margin-left:4px}}
@media (max-width:700px){{.state{{grid-template-columns:1fr}}}}
.muted{{color:var(--muted)}}
footer{{color:var(--muted);font-size:13px;padding:0 16px 30px}}
@page{{size:A4;margin:12mm}}
@media print{{body{{background:#fff;font-size:12px}}.card{{break-inside:avoid;border:1px solid #ddd}}
  header,th,.rag,.new{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}}}
</style></head><body>
<header><div class="w"><div class="brand">we.are.sdi · SDI Intelligence</div>
<h1>Sage X3 screens: Sales orders and Prototype Orders</h1>
<p class="sub">What SDI has built on Sage X3 for Customer Services and Production, where it stands, the feedback so far,
and the points we'd like Acuity's view on. {TODAY}.</p></div></header>
<main class="w">

<section class="card"><h2>Where it stands</h2>
<div class="state"><div class="ok"><span class="t">Built, being tried now</span>Both screens are on SDI's intranet
portal (SDI Intelligence) and read <b>We are SDI</b>, the Sage X3 test system. Customer Services and Production are
trying them.</div>
<div class="next"><span class="t">Read-only</span>The screens only read Sage X3: nothing on them changes Sage. Notes and
actions people type are kept by the portal, with their name and the time.</div>
<div class="later"><span class="t">From go-live (4 January)</span>The same screens read live Sage X3. Until then the data
is test data, so it won't match Access.</div></div>
<p class="muted" style="margin:10px 0 0">The two step-by-step user guides are attached. Their pictures were taken on
made-up test data.</p></section>

<section class="card"><h2><span class="n">1</span>SDI Sage X3 Search – the Sales orders list</h2>
<div class="where"><b>For:</b> Customer Services, Production and Purchasing. <b>Replaces:</b> the order and part
enquiries they do in Access today: "where is my order?", "what's left to go out?", "who has this part on order?",
"can we ship from stock?"</div>
<div class="tw"><table><thead><tr><th style="width:18%">Part of the screen</th><th>What it shows</th></tr></thead><tbody>
<tr><td><b>Sales orders</b></td><td>Every sales order line, open and closed: {SO_COLS}. Open lines only at first, with
a tick box for the rest. <span class="new">NEW 4 Dec</span> the quantity <b>invoiced</b> per line, from the sales
invoices (a credit note counts back).</td></tr>
<tr><td><b>Purchase orders</b></td><td>Every purchase order line: supplier, part, ordered, received, left to receive,
expected date, price, currency, project.</td></tr>
<tr><td><b>Parts list</b></td><td>Like Access's Stock – Part List: descriptions, category, drawing, revision on open
orders, made / bought, physical stock, free stock, due in on POs, needed for sales, needed for works orders, due in on
works orders, and whether it has a BOM and a route.</td></tr>
<tr><td><b>Explorer</b></td><td>Any part's bill of materials through every level, its route, where it's used, and its
open works orders, sales orders and purchase orders.</td></tr>
</tbody></table></div>
<h3>How people use it</h3>
<ul><li>A search box under every column heading: words, <b>=CODE</b> for an exact code, <b>!</b> for "not",
<b>&gt;</b> / <b>&lt;</b> on numbers, and month / year on dates. Sort by any column.</li>
<li>Click an order to see all its lines; click a part to open it in the explorer.</li>
<li>Every list downloads to Excel (CSV), exactly as filtered.</li></ul>
<h3>Feedback so far</h3>
<ul><li><b>Customer Services (Sue, 4 Dec):</b> "Yes, this is good." It answers two of their open Sage X3 questions:
"what is left on an order that hasn't gone out" and "ordered, delivered, outstanding and invoiced on one screen".</li>
<li><b>Made / bought (fixed 4 Dec):</b> Sue spotted bought-out (FGSL) parts showing as <i>Made</i>. In Sage X3, FGSL
products are flagged as both manufactured and purchased, as FGML products are, so the flags can't tell them apart. The
screen now goes by the category: <b>FGML and PHANT are made in-house, FGSL and RAWML are bought out</b>.</li></ul>
<h3>Next</h3>
<ul><li>Customer Services finish trying it, and their remaining Sage X3 questions are worked through.</li>
<li>Costs aren't shown yet.</li></ul></section>

<section class="card"><h2><span class="n">2</span>Prototype Orders</h2>
<div class="where"><b>For:</b> Production, Projects and Customer Services. <b>Why:</b> prototype and project jobs get a
board of their own, alongside Production's Live Orders board. Access has no single view of them.</div>
<h3>What it shows</h3>
<ul><li>Every open sales order line that carries a <b>project</b>, plus Access's prototype placeholders (parts or
descriptions saying PROTO), grouped by project, with the project's name, category and status.</li>
<li>For each line: the stock, the works order made for it and its components, the purchase orders, and the project's
sales invoices and deliveries.</li>
<li>A red / amber / green status with the reason in words, and the agreed action typed against the line (shared with
everyone, with name and time).</li>
<li>Filter by project code or prefix; download to Excel.</li></ul>
<h3>How each line is checked</h3>
<p style="margin:4px 0">Lines are taken in due-date order, so the same stock or purchase order is never counted twice.
Stock first; then, for a <b>made</b> part, its works order and its components; for a <b>bought</b> part, its purchase
orders. Made or bought follows the category, as above.</p>
<div class="tw"><table><thead><tr><th style="width:12%">Status</th><th>When</th></tr></thead><tbody>
<tr><td><span class="rag R">RED</span></td><td>Nothing covers it: no works order, a component short with nothing on order,
nothing on order to buy, or overdue.</td></tr>
<tr><td><span class="rag A">AMBER</span></td><td>Covered, but late or loose: a works order or PO due after the order's
date, a works order not tied to this order, or a part that is neither made nor bought in Sage X3.</td></tr>
<tr><td><span class="rag G">GREEN</span></td><td>In stock, or a works order / PO in time with its components covered.</td></tr>
</tbody></table></div>
<h3>Where it stands</h3>
<ul><li>Built and on the portal. Charlotte (Projects): everything except repeat / standard-line orders will carry a
project code, so the board covers all project work.</li>
<li><b>Fixed 4 Dec:</b> a bought-out (FGSL) part is now checked against purchase orders, not works orders.</li>
<li>Picking out the prototype jobs from other project work needs a definition from SDI (Simon), and a field in Sage X3
to hold it (below).</li></ul></section>

<section class="card"><h2><span class="n">3</span>Points we'd like Acuity's view on</h2>
<ol>
<li><b>FGSL flagged as manufactured as well as purchased.</b> Is that intended for SDI's categories? Our screens now take
"made in-house" or "bought out" from the category (FGML / PHANT made, FGSL / RAWML bought). Please tell us if the
category isn't the right signal. FGSL stock-management is already with you for the stock file.</li>
<li><b>Project codes on orders.</b> The migrated open orders carry one generic project (P00003), already raised with
Ethan. At go-live, how will each order's real project come across? The Prototype board depends on it.</li>
<li><b>Picking out prototype work.</b> Which field would you recommend for marking a project as prototype work (for
example the project's category)? SDI will supply the definition.</li>
<li><b>Works orders and projects.</b> We link a works order to its project through its sales order. If SDI's works
orders should carry the project themselves, please say so.</li>
<li><b>Invoiced quantity.</b> We take it from the sales invoice lines against each order line, with credit notes counted
back. Is there anything in SDI's set-up (for example invoicing ahead of delivery) that would make that misleading?</li>
</ol></section>

<section class="card"><h2>The other Sage X3 screens on the portal</h2>
<div class="tw"><table><thead><tr><th style="width:26%">Screen</th><th>What it's for</th></tr></thead><tbody>
<tr><td><b>Live Orders Sage X3</b></td><td>Production's board from the works orders: red / amber / green for every job,
hours still to do by week and shop, works orders to raise and what to buy.</td></tr>
<tr><td><b>Estimate → Sage X3</b></td><td>Turns an estimating spreadsheet into the product, BOM and route import files
Sage X3 needs, and checks them.</td></tr>
<tr><td><b>Commercial Invoices Sage X3</b></td><td>Commercial invoices for export shipments, from the pick tickets.</td></tr>
<tr><td><b>Daily Sales Sage X3</b></td><td>Finance's Daily Sales &amp; Invoice report, rebuilt on Sage X3 (Finance only).</td></tr>
<tr><td><b>Tracker Sage X3</b></td><td>Every open Sage X3 question and item in one list, including Customer Services'
questions.</td></tr>
</tbody></table></div></section>

<section class="card"><h2>Questions</h2>
<p style="margin:0">James Gray, AI and Systems Controller, SDI Displays.</p></section>

</main>
<footer class="w">SDI Intelligence · Sage X3 screens: Sales orders and Prototype Orders · {TODAY}.</footer>
</body></html>
"""
OUT.write_text(page, encoding="utf-8")
print(OUT)
