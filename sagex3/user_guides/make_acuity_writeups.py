"""Makes two detailed write-ups for Marc (Acuity), one per screen, with the screenshots built in (4 Dec):

    SDI_X3_Search_Sales_orders_for_Acuity.html   SDI Sage X3 Search, the Sales orders list first
    SDI_X3_Prototype_Orders_for_Acuity.html      Prototype Orders

James, 4 Dec: "for Marc, a slightly more detailed write up on each - what it does, what it takes from Sage and what
it gives the users, how it brings data together and what each of the views are ... with screenshots and exactly how
it works ... he doesn't have access to our 10.0.0.5 as he's external."

Each says what the screen does, who it's for, exactly which Sage X3 records and fields it reads (the field lists are
the ones the screens read, in business words), how it joins and calculates, and each view with a screenshot.
Nothing on how the screens connect to Sage X3, no portal address, and no environment switch in the pictures.
The screenshots are taken on a local copy of each screen with made-up test data (acuity_shots/).

    python make_acuity_writeups.py <acuity_shots folder> <out folder>
"""
import base64
import datetime as dt
import html
import sys
from pathlib import Path

SHOTS = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("acuity_shots"))
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else Path(__file__).parent)
TODAY = dt.date.today().strftime("%-d %B %Y")


def img(path):
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def fig(sub, name, cap):
    return (f'<figure><img src="{img(SHOTS / sub / name)}" alt="{html.escape(cap)}"><figcaption>{cap}</figcaption>'
            "</figure>")


CSS = """
:root{--y:#F5D947;--ink:#1d1e1d;--t:#1f2321;--muted:#5f6460;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;--soft:#f7f7f4;
  --g:#1e7a3a;--gb:#e3f4e8;--a:#a06400;--ab:#fff1c7;--r:#b42318;--rb:#fde2e1}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;
  --card:#1c1d1c;--soft:#222322;--g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;--r:#ff998d;--rb:#3a1d1b}}
:root[data-theme="dark"]{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;--card:#1c1d1c;--soft:#222322;
  --g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;--r:#ff998d;--rb:#3a1d1b}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--t);font:15px/1.55 'Segoe UI','Helvetica Neue',Arial,sans-serif}
header{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;border-bottom:4px solid var(--y)}
.w{max-width:1080px;margin:0 auto;padding:0 16px}header .w{padding-top:24px;padding-bottom:20px}
.brand{color:var(--y);font-weight:800;font-size:12px}h1{margin:4px 0 6px;font-size:28px;letter-spacing:-.3px}
.sub{color:#d2d4d0;margin:0}main.w{padding-top:22px;padding-bottom:40px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:18px}
h2{font-size:19px;margin:0 0 8px;display:flex;align-items:center;gap:10px}h3{font-size:15px;margin:16px 0 4px}
.n{display:inline-flex;align-items:center;justify-content:center;min-width:28px;height:28px;border-radius:8px;background:var(--ink);color:var(--y);font-weight:800}
.where{background:var(--soft);border-left:4px solid var(--y);padding:8px 12px;border-radius:6px;margin:8px 0}
ul,ol{margin:6px 0 0 20px;padding:0}li{margin:3px 0}
table{border-collapse:collapse;width:100%;font-size:13.5px;margin-top:6px}th,td{border-top:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}
th{background:var(--ink);color:#fff;font-weight:600}.tw{overflow-x:auto}
figure{margin:12px 0 6px}figure img{width:100%;height:auto;border:1px solid var(--line);border-radius:10px;display:block}
figcaption{color:var(--muted);font-size:13px;margin-top:6px}
.rag{display:inline-block;min-width:62px;text-align:center;border-radius:6px;padding:1px 8px;font-weight:700;font-size:12px}
.R{background:var(--rb);color:var(--r)}.A{background:var(--ab);color:var(--a)}.G{background:var(--gb);color:var(--g)}
.new{display:inline-block;background:var(--y);color:#1d1e1d;border-radius:5px;padding:0 6px;font-size:11px;font-weight:800;margin-left:4px}
.flow{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:8px}
.flow div{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:var(--soft)}.flow b{display:block}
@media (max-width:760px){.flow{grid-template-columns:1fr}}
.muted{color:var(--muted)}code{background:var(--soft);border:1px solid var(--line);border-radius:4px;padding:0 4px;font-size:13px}
footer{color:var(--muted);font-size:13px;padding:0 16px 30px}
@page{size:A4;margin:11mm}
@media print{body{background:#fff;font-size:11.5px}.card{border:1px solid #ddd}figure{break-inside:avoid}
  header,th,.rag,.new,.n{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""


def page(title, h1, sub, body, foot):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><style>{CSS}</style>'
            f'</head><body><header><div class="w"><div class="brand">we.are.sdi · SDI Intelligence · for Acuity</div>'
            f'<h1>{h1}</h1><p class="sub">{sub}</p></div></header><main class="w">{body}</main>'
            f'<footer class="w">{foot} · {TODAY}. Screenshots: a copy of the screen with made-up test data.</footer>'
            f'</body></html>')


def reads(rows):
    """Sage X3 record | the fields read | what they're used for"""
    body = "".join(f"<tr><td><b>{a}</b></td><td>{b}</td><td>{c}</td></tr>" for a, b, c in rows)
    return ('<div class="tw"><table><thead><tr><th style="width:17%">Sage X3 record</th><th style="width:46%">'
            'Fields read</th><th>Used for</th></tr></thead><tbody>' + body + "</tbody></table></div>")


COMMON_NOTE = ("<p class=\"muted\" style=\"margin:8px 0 0\">Read-only: the screen never writes to Sage X3. It reads "
               "We are SDI (the Sage X3 test system) today and live Sage X3 from go-live on 4 January. The data is read "
               "when someone presses <b>↻ Regenerate</b> (on Live Orders or Prototype Orders), and products, BOMs and routes "
               "are also read overnight. Each screen shows the date of the data it's showing.</p>")

# ------------------------------------------------------------------ SDI Sage X3 Search - Sales orders
search = f"""
<section class="card"><h2>What it does</h2>
<p style="margin:0">SDI Sage X3 Search is Customer Services' and Production's look-up screen on Sage X3. Its <b>Sales
orders</b> list shows every sales order line, with what was <b>ordered, delivered, is outstanding and has been
invoiced</b>, the dates and the customer's reference, searchable column by column. Beside it are a <b>Parts list</b>
(stock, what's due in, what's needed), a <b>Purchase orders</b> list and a <b>BOM &amp; route explorer</b>. It replaces
the order and part enquiries SDI does in Access today.</p>
<div class="flow"><div><b>Takes from Sage X3</b>Sales order lines, invoices, customers, products, stock, purchase order
lines, works orders, BOMs, routings and work centres (read-only).</div>
<div><b>Brings together</b>Each order line with its customer's name, what's been invoiced against it and the part's
stock and supply; each part with everything that's due in or needed.</div>
<div><b>Gives users</b>One searchable screen for "where is my order?", "what's left to go out?", "can we ship from
stock?" and "who has this part on order?", with an Excel download of any list.</div></div></section>

<section class="card"><h2><span class="n">1</span>Who uses it, and for what</h2>
<div class="tw"><table><thead><tr><th style="width:34%">The question</th><th style="width:20%">Where</th><th>What they see</th></tr></thead><tbody>
<tr><td>A customer asks where their order is</td><td>Sales orders</td><td>Type the customer code or their PO number:
each line's required date, Sage X3's ship date, delivered, outstanding and invoiced. Click the part for its works
orders and stock.</td></tr>
<tr><td>What is left on an order that hasn't gone out?</td><td>Sales orders</td><td>"Open lines only" with the order
number: every line with something outstanding.</td></tr>
<tr><td>Ordered, delivered, outstanding and invoiced on one screen</td><td>Sales orders</td><td>All four on the same
line <span class="new">NEW 4 Dec</span></td></tr>
<tr><td>Can we ship from stock, and if not, when is more due?</td><td>Parts list</td><td>Free stock, due in on POs and
on works orders, and what's already needed for sales.</td></tr>
<tr><td>Who has this part on order?</td><td>Sales orders</td><td>Type the part code: every open line for it.</td></tr>
<tr><td>What goes into a product, and where is a part used?</td><td>Explorer</td><td>The BOM through every level, the
route, where used, and the part's open works orders, sales orders and purchase orders.</td></tr>
</tbody></table></div>
<p class="muted" style="margin:8px 0 0">Customer Services confirmed on 4 December that it answers two of their open
Sage X3 questions ("what is left on an order not gone out" and "ordered, delivered, outstanding and invoiced on one
screen").</p></section>

<section class="card"><h2><span class="n">2</span>What it takes from Sage X3</h2>
{reads([
    ("Sales order lines", "order, line, sales site, shipping site, sold-to customer, order date, requested delivery "
     "date, ship date, product, description, sales unit, quantity ordered, quantity delivered, gross price, line "
     "status, currency, the customer's order reference, revision (major version), project, who entered it",
     "The Sales orders list; 'needed for sales' and the revision on the Parts list"),
    ("Sales invoices and invoice lines", "invoice, debit or credit; for each line: the sales order and order line it "
     "invoices, quantity invoiced", "The Invoiced column (a credit note counts back)"),
    ("Customers", "code, company name", "The customer's name on each order line"),
    ("Products", "code, descriptions 1-3, category, stock unit, status, manufactured / purchased",
     "The Parts list, Made / bought, the explorer"),
    ("Stock", "site, product, lot, location, status, quantity in stock unit, allocated quantity",
     "Physical and free stock"),
    ("Purchase order lines", "order, line, supplier, order date, product, description, purchase unit, ordered, "
     "received, left to receive, expected receipt date, gross price, currency, closed, line status, project",
     "The Purchase orders list; 'due in on POs'"),
    ("Works orders (product lines)", "works order, product, revision, the sales order it's made for, status, "
     "expected, completed and remaining quantity, start and end dates", "'Due in on works orders'; open works "
     "orders in the explorer"),
    ("Works order materials", "works order, product, required, consumed and short quantities, requirement date, "
     "status", "'Needed for works orders'"),
    ("BOMs", "parent, BOM code, sequence, component, link quantity, unit, valid from / to",
     "The BOM through every level; where used"),
    ("Routings and work centres", "product, site, operation, work centre (and its name), operation description, "
     "set-up time, run time, base quantity", "The route in the explorer"),
])}
{COMMON_NOTE}</section>

<section class="card"><h2><span class="n">3</span>How it brings the data together</h2>
<h3>Each sales order line</h3>
<ul>
<li><b>Customer name</b> from the customer record, by the sold-to customer code.</li>
<li><b>Outstanding</b> = ordered − delivered (never below zero). The line counts as <b>open</b> when its status isn't
closed and something is outstanding.</li>
<li><b>Invoiced</b> = the quantity on every sales invoice line that points at this order and line. A credit note's
lines are taken off. It's blank (not 0) until invoices have been read.</li>
</ul>
<h3>Each part on the Parts list</h3>
<ul>
<li>Every product, plus anything that has stock or is on an order.</li>
<li><b>Physical</b> = all stock of the part, whatever its status. <b>Free</b> = stock in status A, less what's
allocated.</li>
<li><b>Due in on POs</b> = what's left to receive on open purchase order lines. <b>Needed for sales</b> = what's
outstanding on open sales order lines.</li>
<li><b>Needed for works orders</b> = required − consumed on the materials of open works orders. <b>Due in on works
orders</b> = what's still to make on open works orders.</li>
<li><b>Made / bought</b> follows the category: FGML and PHANT are made in-house, FGSL and RAWML are bought out. (Sage
X3 flags FGSL products as manufactured as well as purchased, so the flags alone can't tell them apart.)</li>
<li><b>Drawing</b> = the part code without a customer prefix (ABC-9149-00-GA1 → 9149-00-GA1). <b>Rev</b> = the
revision on its open sales orders.</li>
</ul>
<h3>The explorer</h3>
<ul>
<li>The <b>BOM through every level</b>, using each parent's first BOM code (as Production's Live Orders does). <b>Qty per
1</b> of the top part multiplies the link quantities down the levels. Each component shows its free stock, what's on
POs and what's on works orders.</li>
<li><b>Where used</b> = every parent whose BOM holds the part. The <b>route</b> lists the operations in order with the
work centre, set-up and run times.</li>
<li>The part's open works orders, sales order lines and purchase order lines, each a click through to the list.</li>
</ul></section>

<section class="card"><h2><span class="n">4</span>The views</h2>
<h3>Sales orders</h3>
<p style="margin:2px 0">Every sales order line, open and closed; "open lines only" is ticked at first. The columns: SO,
line, customer, customer name, customer ref, order date, required date, ship date, part, description, revision,
<b>ordered, delivered, outstanding, invoiced</b>, unit, price, currency, open, line status, project, entered by. Click an
order number for all its lines; click a part to explore it.</p>
{fig("search", "5_sos.png", "Sales orders filtered to one order range: ordered, delivered, outstanding and invoiced on each line.")}
<h3>Parts list</h3>
<p style="margin:2px 0">Like Access's Stock – Part List: part, descriptions 1-3, category, drawing, revision on open
orders, made / bought, unit, physical, free, due in on POs, needed for sales, needed for works orders, due in on works
orders, BOM and route (Y when it has one), status.</p>
{fig("search", "1_parts.png", "The parts list with two column searches: parts containing 10 that are needed for sales (&gt;0). FGSL shows as Bought out.")}
<h3>BOM &amp; route explorer</h3>
{fig("search", "2_explore.png", "A finished part explored: its stock and supply at the top, then its BOM through two levels, each component with its category, made / bought, free stock, on PO and on works orders.")}
{fig("search", "3_route.png", "Further down: the route, where the part is used, and its open works orders and sales order lines.")}
<h3>Purchase orders</h3>
<p style="margin:2px 0">Every purchase order line: PO, line, supplier, order date, part, description, ordered,
received, left to receive, unit, expected date, price, currency, open, line status, project.</p>
{fig("search", "4_pos.png", "Purchase order lines for parts containing RAW, open and closed.")}
<h3>Searching (every list)</h3>
<div class="tw"><table><thead><tr><th style="width:22%">Type</th><th>Finds</th></tr></thead><tbody>
<tr><td><code>bracket zinc</code></td><td>rows containing both words (capitals don't matter)</td></tr>
<tr><td><code>=ABC-1000</code></td><td>exactly that code, nothing longer</td></tr>
<tr><td><code>!RAW</code></td><td>everything not containing RAW</td></tr>
<tr><td><code>&gt;0</code>, <code>&lt;10</code>, <code>=0</code></td><td>number columns: more than, less than, equal to</td></tr>
<tr><td><code>12/26</code></td><td>date columns: December 2026 (dates are dd/mm/yy)</td></tr>
</tbody></table></div>
<p class="muted" style="margin:8px 0 0">Click a heading to sort. ⬇ Excel (CSV) downloads every matching row, not just
the ones on screen.</p></section>

<section class="card"><h2><span class="n">5</span>Not there yet</h2>
<ul><li>Costs aren't shown.</li>
<li>Invoiced depends on the invoices having been read (it's blank until then).</li>
<li>Nothing can be changed from the screen; changes are made in Sage X3.</li></ul></section>

<section class="card"><h2><span class="n">6</span>Points we'd like your view on</h2>
<ol>
<li><b>FGSL flagged as manufactured as well as purchased.</b> Is that intended? The screen now takes made in-house or
bought out from the category. Please say if the category isn't the right signal.</li>
<li><b>Free stock.</b> We count stock in status A, less what's allocated. Is status A the right one for SDI's set-up?</li>
<li><b>Invoiced quantity.</b> We add up the sales invoice lines against each order line, with credit notes taken off.
Is there anything in SDI's set-up (for example invoicing ahead of delivery) that would make that misleading?</li>
<li><b>Order line status.</b> A line counts as open unless its status is closed and while something is outstanding. Is
there any other status SDI should treat as finished?</li>
</ol></section>
"""

# ------------------------------------------------------------------ Prototype Orders
proto = f"""
<section class="card"><h2>What it does</h2>
<p style="margin:0">Prototype Orders is a board for SDI's prototype and project jobs, alongside Production's Live
Orders board. <b>Prototype work is a product code starting PROT</b> (agreed 4 December; PROTO000001 in your example). It
takes every <b>open sales order line for a prototype product</b>, plus the other open lines that carry a project, groups the
lines by project, and for each line works out whether it is covered: from <b>stock</b>, a <b>works order</b> and its components, or <b>purchase
orders</b>. Each line is <b>red, amber or green with the reason in words</b>, and the team type the agreed action
against it. Each project also shows its <b>invoices and deliveries</b>.</p>
<div class="flow"><div><b>Takes from Sage X3</b>Sales order lines (prototype products and lines with a project), projects, products, stock, works
orders and their materials, BOMs, purchase order lines, customers, sales invoices and deliveries (read-only).</div>
<div><b>Brings together</b>Each project's open lines, each line's stock, works order, components and purchase orders,
taken in due-date order so nothing is counted twice; plus what's already been invoiced and delivered.</div>
<div><b>Gives users</b>One board of every project job: what's at risk and why, what to chase, the agreed action
shared with everyone, and an Excel copy.</div></div></section>

<section class="card"><h2><span class="n">1</span>Who uses it, and for what</h2>
<ul>
<li><b>Production and Projects:</b> which prototype jobs are at risk, and why (no works order, a component short with
nothing on order, a late PO).</li>
<li><b>Customer Services:</b> where a project's order stands, and what has been invoiced and delivered.</li>
<li><b>Everyone:</b> the agreed action on each line, typed once and seen by all, with who typed it and when.</li>
</ul>
<p class="muted" style="margin:8px 0 0">Prototype lines are picked out by the product code (starting PROT) and carry a
PROTO badge; a tile shows only them. Charlotte (Projects): every order except repeat / standard-line orders will carry a
project code, so the other project work is on the board too.</p></section>

<section class="card"><h2><span class="n">2</span>What it takes from Sage X3</h2>
{reads([
    ("Sales order lines", "order, line, customer, order date, requested delivery date, ship date, product, "
     "description, quantity ordered and delivered, line status, <b>project</b>, revision",
     "The lines on the board, grouped by project; what's outstanding and when it's due"),
    ("Projects", "project, description, category, status, type, closed / active, customer, sales representative, "
     "opening, start, end and due dates", "The project's name, category and status on its card; the category filter"),
    ("Products", "code, description, category, stock unit, manufactured / purchased", "Make or buy, descriptions"),
    ("Stock", "product, status, quantity in stock unit, allocated quantity", "Free stock (status A, less allocated)"),
    ("Works orders (product lines)", "works order, product, <b>the sales order it's made for</b>, status, expected, "
     "completed and remaining quantity, start and end dates, revision", "The works order covering a made part"),
    ("Works order materials", "works order, component, required quantity, <b>shortage</b>, requirement date",
     "Sage X3's own shortages on that works order"),
    ("BOMs", "parent, BOM code, component, link quantity, valid to", "A made part's components when it has no works "
     "order yet"),
    ("Purchase order lines", "order, line, supplier, product, ordered, received, left to receive, expected receipt "
     "date, closed, line status, project", "Purchase orders covering a bought part or a short component"),
    ("Customers", "code, company name", "The customer's name"),
    ("Sales invoices and invoice lines", "invoice, date, debit or credit; for each line: sales order and line, "
     "product, quantity, amount excluding tax, currency, project", "The project's invoices (credit notes flagged)"),
    ("Delivery lines", "delivery, ship date, sales order and line, product, quantity, project",
     "The project's deliveries"),
])}
{COMMON_NOTE}</section>

<section class="card"><h2><span class="n">3</span>How it brings the data together</h2>
<h3>Which lines</h3>
<ul><li>Every <b>open sales order line for a prototype product</b> (product code starting PROT, e.g. PROTO000001; Access's placeholder PROTOS
too), with or without a project. These are the prototype lines.</li>
<li>Every other <b>open sales order line that carries a project</b>.</li>
<li>Grouped by project; prototype lines with no project sit under "(no project)". A tick box adds projects with nothing open
(invoiced or delivered), so finished jobs can be looked back on.</li></ul>
<h3>How each line is checked</h3>
<ol>
<li>Lines are taken in <b>due-date order</b>, so the earliest line gets the stock and purchase orders first and the
same stock or PO is never counted twice.</li>
<li><b>Stock first:</b> the part's free stock goes to the line.</li>
<li><b>A made part</b> (FGML / PHANT, or any part with a BOM): the works order made for this order line (its sales
order is this order); if none, another open works order for the same part or project, which shows as "not tied".
Its components: Sage X3's own shortages on that works order; with no works order yet, the BOM's components (one
level) against free stock and purchase orders.</li>
<li><b>A bought part</b> (FGSL / RAWML): its open purchase orders, earliest expected date first.</li>
</ol>
<div class="tw"><table><thead><tr><th style="width:12%">Status</th><th>When</th></tr></thead><tbody>
<tr><td><span class="rag R">RED</span></td><td>Nothing covers it: no works order, a component short with nothing on
order, nothing on order to buy, or overdue.</td></tr>
<tr><td><span class="rag A">AMBER</span></td><td>Covered, but late or loose: a works order or PO due after the line's
date, a works order not tied to this order, or a part that is neither made nor bought in Sage X3.</td></tr>
<tr><td><span class="rag G">GREEN</span></td><td>In stock, or a works order / PO in time with its components covered.</td></tr>
</tbody></table></div>
<p class="muted" style="margin:8px 0 0">The reason is written on the line, e.g. "No works order · C1: 5 short, nothing on
order". A project shows red if any of its lines is red, then amber, then green; "nothing open" when everything
has been delivered.</p>
<h3>Invoices, deliveries and actions</h3>
<ul><li>The project's <b>invoices and deliveries</b> are the invoice and delivery lines that carry the project; a credit
note is flagged.</li>
<li>The <b>agreed action</b> typed on a line is kept by the portal (not in Sage X3) with the person's name and the time,
seen by everyone.</li></ul></section>

<section class="card"><h2><span class="n">4</span>The views</h2>
<h3>The board</h3>
<p style="margin:2px 0">Tiles at the top count projects, order lines, <b>prototype lines</b>, red / amber / green,
overdue, no works order, short with nothing on order, works orders tied, purchase orders, sales invoices and deliveries. Click a tile to show only
those lines. One card per project: its code, name, category, status, a red / green bar of its lines, the first due
date, customer, orders, invoices and sales representative.</p>
{fig("prototype", "1_board.png", "The board: tiles, filters, then one card per project.")}
{fig("prototype", "7_proto.png", "The Prototype lines tile clicked: only the prototype lines show, each with a PROTO badge - here PROTOS (an Access placeholder, no project) and PROTO000001 on project 400002.")}
{fig("prototype", "6_filter.png", "The Red tile clicked: only red lines show. Underneath: search, project codes or prefixes, the prototype and finished-project tick boxes, category and status.")}
<h3>A project opened</h3>
<p style="margin:2px 0">Each line: status, order / line and customer, part, make / buy, outstanding, due date, free
stock, works orders, purchase orders, why, and the agreed action.</p>
{fig("prototype", "2_project.png", "A project with one red line (no works order, a component short) and one green line (works order made for it, components covered).")}
<h3>A line's details</h3>
{fig("prototype", "3_line.png", "A red line opened: no works order yet, and component C1 is 5 short with nothing on order. The stock sentence shows what earlier lines took first.")}
<h3>A project's invoices and deliveries</h3>
{fig("prototype", "4_history.png", "A finished project: two invoices (one a credit note) and one delivery.")}
<h3>The agreed action</h3>
{fig("prototype", "5_action.png", "Typing an agreed action on a line; everyone sees it with the name and time.")}
<p class="muted" style="margin:8px 0 0">⬇ Excel downloads the board: the projects, every line with its status and
reasons, the works orders and the purchase orders. ↻ Regenerate reads fresh data from Sage X3.</p></section>

<section class="card"><h2><span class="n">5</span>Not there yet</h2>
<ul><li>The migrated open orders carry one generic project (P00003), so on migrated data the board groups them together.</li>
<li>Nothing can be changed from the board; changes are made in Sage X3.</li></ul></section>

<section class="card"><h2><span class="n">6</span>Points we'd like your view on</h2>
<ol>
<li><b>Project codes at go-live.</b> The migrated open orders carry one generic project (P00003), already raised with
Ethan. How will each order's real project come across? The board depends on it.</li>
<li><b>Prototype products.</b> We pick out prototype work by a product code starting PROT, which covers PROTO000001 in
your example. Please confirm the prefix SDI will use (PROT or PROTO), and the category (FGML in your example).</li>
<li><b>Works orders and projects.</b> We link a works order to its project through the sales order it's made for. If
SDI's works orders should carry the project themselves, please say so.</li>
<li><b>FGSL flagged as manufactured as well as purchased.</b> The board takes make or buy from the category, so a
bought-out part is checked against purchase orders, not works orders. Is the category the right signal?</li>
</ol></section>
"""

OUT.mkdir(parents=True, exist_ok=True)
a = OUT / "SDI_X3_Search_Sales_orders_for_Acuity.html"
a.write_text(page("SDI Sage X3 Search", "SDI Sage X3 Search – Sales orders",
                  "What the screen does, what it takes from Sage X3, how it brings the data together, and each view, "
                  f"with screenshots. For Marc Davies, Acuity. {TODAY}.", search, "SDI Sage X3 Search – Sales orders"),
             encoding="utf-8")
b = OUT / "SDI_X3_Prototype_Orders_for_Acuity.html"
b.write_text(page("Prototype Orders", "Prototype Orders",
                  "What the screen does, what it takes from Sage X3, how it brings the data together, and each view, "
                  f"with screenshots. For Marc Davies, Acuity. {TODAY}.", proto, "Prototype Orders"), encoding="utf-8")
print(a)
print(b)
