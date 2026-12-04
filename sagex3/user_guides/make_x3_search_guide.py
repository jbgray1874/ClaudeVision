"""Makes SDI_Sage_X3_Search_how_to.html: the step-by-step guide to the portal's SDI Sage X3 Search screen, with the
screenshots built in. They're taken on a test copy with made-up parts, suppliers, customers and orders - no real data.
The page's 📖 User guide button opens it (/api/live-orders/search/guide); it also works as an email attachment.

    python make_x3_search_guide.py <folder with 1_parts.png .. 5_sos.png> <out.html>
"""
import base64
import datetime as dt
import html
import sys
from pathlib import Path

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
img = lambda n: "data:image/png;base64," + base64.b64encode((D / n).read_bytes()).decode()
fig = lambda n, cap, alt: (f'<figure><img src="{img(n)}" alt="{html.escape(alt)}"><figcaption>{cap}</figcaption>'
                           "</figure>")
TODAY = dt.date.today().strftime("%-d %B %Y")

page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>SDI Sage X3 Search - how to use it</title>
<style>
:root{{--y:#F5D947;--ink:#1d1e1d;--t:#1f2321;--muted:#5f6460;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;--soft:#f7f7f4;
  --g:#1e7a3a;--gb:#e3f4e8;--a:#a06400;--ab:#fff1c7}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;
  --card:#1c1d1c;--soft:#222322;--g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12}}}}
:root[data-theme="dark"]{{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;--card:#1c1d1c;--soft:#222322;
  --g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--t);font:15px/1.55 'Segoe UI','Helvetica Neue',Arial,sans-serif}}
header{{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;border-bottom:4px solid var(--y)}}
.w{{max-width:1040px;margin:0 auto;padding:0 16px}}header .w{{padding-top:24px;padding-bottom:20px}}
.brand{{color:var(--y);font-weight:800;font-size:12px}}h1{{margin:4px 0 6px;font-size:28px;letter-spacing:-.3px}}
.sub{{color:#d2d4d0;margin:0}}main.w{{padding-top:22px;padding-bottom:40px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:18px}}
h2{{font-size:18px;margin:0 0 6px;display:flex;align-items:center;gap:10px}}
.n{{display:inline-flex;align-items:center;justify-content:center;min-width:28px;height:28px;border-radius:8px;background:var(--ink);color:var(--y);font-weight:800;font-size:14px}}
.where{{background:var(--soft);border-left:4px solid var(--y);padding:8px 12px;border-radius:6px;margin:8px 0}}
figure{{margin:12px 0 4px}}figure img{{width:100%;height:auto;border:1px solid var(--line);border-radius:10px;display:block}}
figcaption{{color:var(--muted);font-size:13px;margin-top:6px}}ul,ol{{margin:6px 0 0 20px;padding:0}}li{{margin:3px 0}}
table{{border-collapse:collapse;width:100%;font-size:14px;margin-top:6px}}th,td{{border-top:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}}
th{{background:var(--ink);color:#fff;font-weight:600}}.tw{{overflow-x:auto}}
.state{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:8px}}
.state div{{border:1px solid var(--line);border-radius:10px;padding:10px 12px}}.state .t{{display:block;font-weight:700}}
.ok{{border-top:4px solid var(--g)!important}}.next{{border-top:4px solid var(--a)!important}}.later{{border-top:4px solid var(--muted)!important}}
@media (max-width:700px){{.state{{grid-template-columns:1fr}}}}
.muted{{color:var(--muted)}}code{{background:var(--soft);border:1px solid var(--line);border-radius:4px;padding:0 4px;font-size:13px;white-space:nowrap}}
footer{{color:var(--muted);font-size:13px;padding:0 16px 30px}}
@page{{size:A4;margin:12mm}}
@media print{{body{{background:#fff;font-size:12.5px}}.card{{break-inside:avoid;border:0;padding:0 0 10px}}figure{{break-inside:avoid}}header{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}}}
</style></head><body>
<header><div class="w"><div class="brand">we.are.sdi · Sage X3</div><h1>SDI Sage X3 Search: how to use it</h1>
<p class="sub">Search parts, purchase orders and sales orders column by column, and explore any part's BOM and route through every level - from Sage X3. A step-by-step guide. {TODAY}.</p></div></header>
<main class="w">

<section class="card"><h2>Where it stands</h2>
<div class="state"><div class="ok"><span class="t">Ready to try now</span>The whole screen on <b>We are SDI</b>, the Sage X3 test system: parts list, BOM and route explorer, purchase order and sales order lists, Excel (CSV).</div>
<div class="next"><span class="t">To agree</span>Anything you miss from Access's part, PO and SO lists - tell James and it can be added. <b>Material cost</b> isn't shown yet: Sage X3's standard costs aren't in the data we read.</div>
<div class="later"><span class="t">From go-live (4 January)</span>The same screen on live Sage X3.</div></div>
<p style="margin:10px 0 0" class="muted">The screen reads Sage X3 and never changes it. The pictures in this guide are from a test copy with made-up parts and orders.</p></section>

<section class="card"><h2>At a glance</h2>
<p><b>Where:</b> SDI Intelligence, <b>http://10.0.0.5:8071</b> → <b>SDI Sage X3 Search</b> (in the menu, under Prototype Orders).</p>
<ul><li><b>Parts list</b> - every part with its descriptions, drawing, stock, what's due in and what's needed, like Access's Stock - Part List.</li>
<li><b>BOM &amp; route explorer</b> - any part's bill of materials through every level, where it's used, its route and its open orders. Sage X3 shows one level at a time; this shows them all.</li>
<li><b>Purchase orders</b> and <b>Sales orders</b> - every order line, searchable the same way.</li>
<li>Type in the box under <b>any heading</b> to search that column - as many columns at once as you like.</li>
<li><b>⬇ Excel (CSV)</b> downloads what you've filtered; <b>📖 User guide</b> (this page) and <b>🏗 Architecture</b> are on the screen.</li></ul></section>

<section class="card"><h2><span class="n">1</span>Open it</h2>
<ol><li>Open <b>SDI Sage X3 Search</b> from the menu.</li>
<li>Choose <b>We are SDI (UAT)</b> at the top (SDI Mig is the migration test copy).</li>
<li>The line under the title says which day's Sage X3 data it's showing, and how many parts, BOMs and routes it has.</li></ol>
<div class="where">There's no Regenerate on this screen: it uses the data Live Orders reads from Sage X3 - products, BOMs and routes every morning at 05:30, and orders and stock whenever someone presses ↻ Regenerate on Live Orders. For the very latest, Regenerate on Live Orders, then press <b>⟳ Refresh</b> here.</div>
<p>The bar under the title jumps to each part of the page: <b>Parts list</b>, <b>BOM &amp; route explorer</b>, <b>Purchase orders</b>, <b>Sales orders</b>.</p></section>

<section class="card"><h2><span class="n">2</span>Search the parts list</h2>
<p>Type in the box under a heading to search that column. Fill in more boxes to narrow it further - each one has to match.</p>
<div class="tw"><table><tr><th>Type</th><th>Finds</th></tr>
<tr><td><code>1000</code></td><td>Anything containing 1000 (capitals don't matter). Two words, e.g. <code>bracket zinc</code>, finds rows containing both.</td></tr>
<tr><td><code>=MOCK-1000-00-GA</code></td><td>Exactly that, and nothing longer.</td></tr>
<tr><td><code>!RAW</code></td><td>Everything <b>not</b> containing RAW.</td></tr>
<tr><td><code>&gt;0</code> <code>&lt;10</code> <code>&gt;=5</code> <code>=0</code> <code>!=0</code></td><td>In number columns (stock, quantities): more than, less than, at least, equal to, not equal to.</td></tr>
<tr><td><code>12/26</code></td><td>In date columns: dates containing 12/26 (December 2026). Dates are dd/mm/yy.</td></tr></table></div>
<ul><li><b>Click a heading</b> to sort by it; click again to reverse.</li>
<li><b>Clear filters</b> empties every box. The count on the right says how many rows match (up to 400 show at once - narrow it, or download them all).</li>
<li><b>Click a part</b> to explore its BOM and route (step 3).</li></ul>
{fig("1_parts.png", "Parts containing 10 that are needed for sales (Needed for sales &gt;0): 92 of 293 parts.", "The parts list with two column filters")}
<p class="muted">The columns: Part, Description 1-3, Category, Drawing, Rev (the revision on its open orders), Made / bought (from the category: FGML and PHANT are made in-house, FGSL and RAWML bought out), Unit, Physical, Free, Due in on POs, Needed for sales, Needed for works orders, Due in on works orders, BOM, Route (Y when it has one) and Status.</p></section>

<section class="card"><h2><span class="n">3</span>Explore a part's BOM and route</h2>
<ol><li>Click a part anywhere on the page - or type its code in the explorer box and press <b>Explore</b> (or Enter).</li>
<li>At the top: its details, drawing and revision, how many BOM levels and route operations it has, and its stock and order totals.</li>
<li><b>Bill of materials - every level</b>: each component with its level number (indented under its parent), the quantity per parent (<b>Qty per</b>), the quantity for <b>one of the part you're exploring</b>, whether it has its own BOM and route, and its free stock, what's on purchase orders and what's on works orders.</li>
<li><b>Show BOM levels</b> limits the tree to the first 1, 2 or 3 levels.</li>
<li>Click a component to explore it in turn. <b>← Back</b> returns to the part before.</li></ol>
{fig("2_explore.png", "A finished part explored: 2 levels, 11 BOM lines. The sub-assemblies (level 1) have their own BOM and route; their materials show at level 2.", "The BOM explorer")}
<p class="muted">If the code isn't found, it suggests parts whose codes contain what you typed. A part that turns up inside its own BOM is marked and not followed further.</p></section>

<section class="card"><h2><span class="n">4</span>Its route, where it's used and its open orders</h2>
<p>Under the BOM:</p>
<ul><li><b>Route</b> - each operation with its work centre, description, set-up and run time, run type and base quantity, as Sage X3 holds them (times in Sage X3's units).</li>
<li><b>Where it's used</b> - every part whose BOM has it, and how many.</li>
<li><b>Open works orders</b> - quantity, done, left, dates, revision and the sales order it's made for.</li>
<li><b>Open sales order lines</b> and <b>open purchase order lines</b> for the part. Click an order number to see all that order's lines in the lists below.</li></ul>
{fig("3_route.png", "The route (3 operations), where it's used, its 4 open works orders and its 5 open sales order lines.", "Route, where used and open orders")}</section>

<section class="card"><h2><span class="n">5</span>Look up purchase orders</h2>
<p>Every purchase order line in the Sage X3 data. Type a PO number, supplier, part, project or date in the boxes - the same rules as the parts list.</p>
<ul><li><b>open lines only</b> is ticked to start with; untick it to see received and closed lines too.</li>
<li>Click a <b>PO number</b> to see all its lines; click a <b>part</b> to explore it.</li></ul>
{fig("4_pos.png", "All purchase order lines (open lines only unticked) for parts containing RAW.", "The purchase order list")}
<p class="muted">The columns: PO, Line, Supplier, Order date, Part, Description, Ordered, Received, Left to receive, Unit, Expected, Price, Currency, Open, Line status and Project.</p></section>

<section class="card"><h2><span class="n">6</span>Look up sales orders</h2>
<p>Every sales order line, searched the same way: an SO number, customer, customer's reference, part, revision, project or date.</p>
{fig("5_sos.png", "Sales orders starting SOMOCK500: 7 open lines, with the required date, Sage X3's ship date, part and revision.", "The sales order list")}
<p class="muted">The columns: SO, Line, Customer, Customer name, Customer ref, Order date, Required, Ship date, Part, Description, Rev, Ordered, Delivered, Outstanding, Invoiced (from the invoices pulled by Daily Sales' Build; blank until they have been pulled, and a credit note counts back), Unit, Price, Currency, Open, Line status, Project and Loaded by.</p></section>

<section class="card"><h2><span class="n">7</span>Take it to Excel</h2>
<p><b>⬇ Excel (CSV)</b> on each list downloads the rows that match your filters (all of them, not just the 400 on screen), sorted as you see them. It opens in Excel.</p></section>

<section class="card"><h2>Where the information comes from</h2>
<div class="tw"><table><tr><th>On the screen</th><th>From Sage X3</th></tr>
<tr><td>Descriptions, category, unit, made / bought, status</td><td>The product</td></tr>
<tr><td>Physical and free stock</td><td>Stock (free = status A, less what's allocated)</td></tr>
<tr><td>Due in on POs; the purchase order list</td><td>Purchase order lines (what's left to receive on open lines)</td></tr>
<tr><td>Needed for sales; the sales order list</td><td>Sales order lines (ordered less delivered, on open lines)</td></tr>
<tr><td>Needed for works orders</td><td>Works order material lines (required less consumed, on open works orders)</td></tr>
<tr><td>Due in on works orders</td><td>Works order product lines (what's left to make on open works orders; planned and suggested ones left out)</td></tr>
<tr><td>BOM, where used</td><td>Bills of materials (each part's first BOM code, as on Live Orders)</td></tr>
<tr><td>Route</td><td>Routing operations</td></tr>
<tr><td>Rev</td><td>The product version on the part's open sales and works orders</td></tr>
<tr><td>Drawing</td><td>Worked out from the part code, as on Live Orders</td></tr></table></div>
<p class="muted">Read-only: nothing here changes Sage X3, and Access isn't used. The 🏗 Architecture button shows how it fits together.</p></section>

<section class="card"><h2>Good to know</h2>
<ul><li>The numbers are Sage X3 <b>as at the date under the title</b>. If something looks out of date, Regenerate on Live Orders, then ⟳ Refresh here.</li>
<li><b>Material cost</b> (on Access's part list) isn't shown yet: Sage X3's standard costs aren't in the data we read. Say if you need it.</li>
<li>A part with stock or orders but no product record shows as <i>not in the product list</i>.</li>
<li>Questions or something not right: James Gray.</li></ul></section>
</main>
<footer class="w">SDI Intelligence · SDI Sage X3 Search · made {TODAY} from a test copy with made-up data.</footer>
</body></html>"""
OUT.write_text(page, encoding="utf-8")
print(f"{OUT}: {OUT.stat().st_size // 1024} KB")
