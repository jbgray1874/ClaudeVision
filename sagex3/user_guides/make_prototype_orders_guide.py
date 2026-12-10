"""Makes Prototype_Orders_how_to.html: the step-by-step guide to the portal's Prototype Orders screen (LO-10), with the
screenshots built in. They're taken on a test copy with made-up projects, customers, parts and orders - no real data.
The page's 📖 User guide button opens it (/api/live-orders/prototypes/guide); it also works as an email attachment.

    python make_prototype_orders_guide.py <folder with 1_board.png .. 6_filter.png> <out.html>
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
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Prototype Orders - how to use it</title>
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
h2{{font-size:18px;margin:0 0 6px;display:flex;align-items:center;gap:10px}}
.n{{display:inline-flex;align-items:center;justify-content:center;min-width:28px;height:28px;border-radius:8px;background:var(--ink);color:var(--y);font-weight:800;font-size:14px}}
.where{{background:var(--soft);border-left:4px solid var(--y);padding:8px 12px;border-radius:6px;margin:8px 0}}
figure{{margin:12px 0 4px}}figure img{{width:100%;height:auto;border:1px solid var(--line);border-radius:10px;display:block}}
figcaption{{color:var(--muted);font-size:13px;margin-top:6px}}ul,ol{{margin:6px 0 0 20px;padding:0}}li{{margin:3px 0}}
table{{border-collapse:collapse;width:100%;font-size:14px;margin-top:6px}}th,td{{border-top:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}}
th{{background:var(--ink);color:#fff;font-weight:600}}.tw{{overflow-x:auto}}
.st{{font-weight:700;border-radius:99px;padding:1px 8px;font-size:12px;white-space:nowrap}}.r{{background:var(--rb);color:var(--r)}}.a{{background:var(--ab);color:var(--a)}}.g{{background:var(--gb);color:var(--g)}}
.state{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:8px}}
.state div{{border:1px solid var(--line);border-radius:10px;padding:10px 12px}}.state .t{{display:block;font-weight:700}}
.ok{{border-top:4px solid var(--g)!important}}.next{{border-top:4px solid var(--a)!important}}.later{{border-top:4px solid var(--muted)!important}}
@media (max-width:700px){{.state{{grid-template-columns:1fr}}}}
.muted{{color:var(--muted)}}code{{background:var(--soft);border:1px solid var(--line);border-radius:4px;padding:0 4px;font-size:13px}}
footer{{color:var(--muted);font-size:13px;padding:0 16px 30px}}
@page{{size:A4;margin:12mm}}
@media print{{body{{background:#fff;font-size:12.5px}}.card{{break-inside:avoid;border:0;padding:0 0 10px}}figure{{break-inside:avoid}}header{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}}}
</style></head><body>
<header><div class="w"><div class="brand">we.are.sdi · Production</div><h1>Prototype Orders: how to use it</h1>
<p class="sub">Every prototype job by its project: the open order lines, stock, works orders, purchase orders, and the project's invoices and deliveries - from Sage X3. A step-by-step guide. {TODAY}.</p></div></header>
<main class="w">

<section class="card"><h2>Where it stands</h2>
<div class="state"><div class="ok"><span class="t">Ready to try now</span>The whole screen on <b>We are SDI</b>, the Sage X3 test system: projects, order lines, stock, works orders, POs, invoices, deliveries, agreed actions, Excel.</div>
<div class="next"><span class="t">To agree</span>Which jobs count as <b>prototype</b> work (REP-14, Simon). Until then the board shows every open line with a project, and you can narrow it by project, category or status.</div>
<div class="later"><span class="t">From go-live (4 January)</span>The same board on live Sage X3.</div></div>
<p style="margin:10px 0 0" class="muted">The screen reads Sage X3 and never changes it. The pictures in this guide are from a test copy with made-up projects, customers and parts.</p></section>

<section class="card"><h2>At a glance</h2>
<p><b>Where:</b> SDI Intelligence, <b>https://sdi-app01.sdi.local:8443</b> → <b>Prototype Orders</b> (in the menu, under Live Orders).</p>
<ul><li><b>One card per project</b> - its number, name and category from Sage X3, a red / amber / green bar, its open lines, first due date, customer, orders, invoices and deliveries.</li>
<li><b>Prototype work is a product code starting PROT</b> (e.g. PROTO000001; agreed 4 Dec). The board shows every open line for a prototype part, plus the other open lines that carry a project. Prototype lines have a <b>PROTO</b> badge.</li>
<li><b>Each line says why</b> it's red, amber or green, in words.</li>
<li><b>Click a line</b> for its works orders, purchase orders and components.</li>
<li><b>Type the agreed action</b> on a line - everyone sees it, with who and when.</li>
<li><b>⬇ Excel</b> for the whole board; <b>📖 User guide</b> (this page) and <b>🏗 Architecture</b> are on the screen.</li></ul></section>

<section class="card"><h2><span class="n">1</span>Open it and get fresh data</h2>
<ol><li>Open <b>Prototype Orders</b> from the menu.</li>
<li>Choose <b>We are SDI (UAT)</b> at the top (SDI Mig is the migration test copy).</li>
<li>Press <b>↻ Regenerate</b> for fresh data. It reads Sage X3 in two steps - first the same data as Live Orders (orders, works orders, stock, POs), then the invoices, deliveries and projects - and takes a few minutes. Only one pull runs at a time, shared with Live Orders.</li>
<li><b>⟳ Refresh</b> just reads the board again from the last pull (no wait).</li></ol>
<div class="where">The line under the title says when the board was built and from which day's Sage X3 data.</div>
{fig("1_board.png", "The board: tiles at the top, filters, then one card per project. The coloured edge and the bar show how its lines stand.", "The Prototype Orders board")}</section>

<section class="card"><h2><span class="n">2</span>Find what needs attention</h2>
<ul><li><b>Click a tile</b> to see just those lines: <b>Prototype lines</b>, <b>Red</b>, <b>Amber</b>, <b>Green</b>, <b>Overdue</b>, <b>No works order</b>, or <b>Short, nothing on order</b>. Click it again to show everything.</li>
<li><b>Search</b> finds a project, its name, an order, a part, a customer, a works order, a PO, an invoice or a delivery number.</li>
<li><b>Projects</b>: type project numbers or their start (e.g. <code>400, 4021</code>) to see only those. Remembered on your PC.</li>
<li><b>Category</b>: the project's category in Sage X3 (e.g. Prototype).</li>
<li>Tick boxes: prototype lines that have no project, and projects with nothing open (only invoices or deliveries).</li></ul>
{fig("6_filter.png", "The Red tile clicked: only red lines show. The filters are underneath.", "Tiles and filters")}</section>

<section class="card"><h2><span class="n">3</span>Open a project</h2>
<p>Click a project's card. Its open lines show, most urgent first:</p>
<ul><li><b>Order / line</b> and customer; <b>Part</b> and description; <b>Make / buy</b> (from Sage X3's product).</li>
<li><b>Outstanding</b> (still to deliver) and <b>Due</b> (red when it's past).</li>
<li><b>Free stock</b> of the part; the <b>works orders</b> (green = made for this order line) and <b>purchase orders</b> involved.</li>
<li><b>Why</b>: the reasons for its colour; <b>✎ Agreed action</b>: what's been agreed.</li></ul>
{fig("2_project.png", "Project 400001 opened: one line red (no works order, a component short), one green (works order made for it, components covered).", "A project opened")}</section>

<section class="card"><h2><span class="n">4</span>Look at a line in detail</h2>
<p>Click a line to see how it's covered:</p>
<ul><li><b>🏭 Works orders</b> - the one made for this order line, and others for the same part or project; quantity, done, left, dates, revision, and <b>Sage X3's own shortages</b> on it.</li>
<li><b>🛒 Purchase orders</b> - open POs for the part, its components or the project: how much is left to receive, how much is counted for this line, and when it's expected.</li>
<li><b>🧩 Components</b> - what's needed, how much comes from stock, how much is on order, and what's <b>short</b>.</li></ul>
<p class="muted">Under them: the part's stock, how much of it this line gets, and what's left to make or buy.</p>
{fig("3_line.png", "A red line opened: no works order yet, and component C1 is 5 short with nothing on order.", "A line's details")}</section>

<section class="card"><h2><span class="n">5</span>The project's invoices and deliveries</h2>
<p>An open project also shows its history from Sage X3: every <b>sales invoice</b> line that carries the project (credit notes shown as <span class="st r">credit</span>, negative), with the total by currency, and every <b>delivery</b>. A project with nothing still open shows as <b>nothing open</b>, with its history.</p>
{fig("4_history.png", "A finished project: two invoices (one a credit note) and one delivery.", "A project's invoices and deliveries")}</section>

<section class="card"><h2><span class="n">6</span>Record the agreed action</h2>
<ol><li>Click the yellow <b>✎ Agreed action</b> cell on a line.</li>
<li>Type what's been agreed, and press <b>Enter</b> (Shift + Enter for a new line, Esc to leave it).</li>
<li>The first time, it asks your name - so everyone sees who wrote it and when.</li></ol>
<p class="muted">Actions are kept on the server with Production's notes and stay with the line after every Regenerate.</p>
{fig("5_action.png", "Typing an agreed action on a line.", "Typing an agreed action")}</section>

<section class="card"><h2><span class="n">7</span>Take it to Excel</h2>
<p><b>⬇ Excel</b> downloads the board as a workbook: <b>Read me</b>, <b>Projects</b>, <b>Order lines</b>, <b>Works orders</b>, <b>Purchase orders</b>, <b>Invoices</b>, <b>Deliveries</b> and <b>Components</b> - coloured red / amber / green, with filters and frozen headings.</p></section>

<section class="card"><h2>What the colours mean</h2>
<div class="tw"><table><tr><th>Colour</th><th>When</th></tr>
<tr><td><span class="st r">RED</span></td><td>Nothing covers it: no works order for a made part; a component short with nothing on order; nothing on order for a bought part; or the line is past its due date.</td></tr>
<tr><td><span class="st a">AMBER</span></td><td>Covered, but late or loose: a works order or PO due after the line's due date (or already late); a works order for the part that isn't tied to this order; works orders that make less than is needed; a part that's neither made nor bought in Sage X3.</td></tr>
<tr><td><span class="st g">GREEN</span></td><td>In stock, or a works order / PO in time with its components covered.</td></tr></table></div>
<p class="muted">Lines are covered in due-date order, so two lines never count the same stock or purchase order twice - the line due first takes its share first.</p></section>

<section class="card"><h2>Where the information comes from</h2>
<div class="tw"><table><tr><th>On the screen</th><th>From Sage X3</th></tr>
<tr><td>Project number on a line</td><td>The sales order line's project</td></tr>
<tr><td>Project name, category, status, sales rep</td><td>The project record (Project management)</td></tr>
<tr><td>Make / buy, description</td><td>The product</td></tr>
<tr><td>Free stock</td><td>Stock, status A, less what's allocated</td></tr>
<tr><td>Works orders and their shortages</td><td>Works order product lines and material lines</td></tr>
<tr><td>Components (no works order yet)</td><td>The part's bill of materials</td></tr>
<tr><td>Purchase orders</td><td>Open purchase order lines (and their project)</td></tr>
<tr><td>Invoices and deliveries</td><td>Sales invoice lines and delivery lines that carry the project</td></tr></table></div>
<p class="muted">Read-only: nothing here changes Sage X3, and Access isn't used. The 🏗 Architecture button shows how it fits together.</p></section>

<section class="card"><h2>Good to know</h2>
<ul><li><b>Which projects are prototype work</b> isn't decided yet (REP-14). The board shows every project with open lines; use <i>Projects</i> or <i>Category</i> to narrow it.</li>
<li>A <b>works order</b> belongs to a line when Sage X3 links it to that sales order. Others for the same part show as "same part" (amber if the line has none of its own).</li>
<li>If a number looks wrong, check the <b>Built</b> time under the title: the board shows Sage X3 as at the last Regenerate.</li>
<li>Questions or something not right: James Gray.</li></ul></section>
</main>
<footer class="w">SDI Intelligence · Prototype Orders (LO-10) · made {TODAY} from a test copy with made-up data.</footer>
</body></html>"""
OUT.write_text(page, encoding="utf-8")
print(f"{OUT}: {OUT.stat().st_size // 1024} KB")
