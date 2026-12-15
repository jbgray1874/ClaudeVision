"""Makes SDI_Sage_X3_Search_how_to.html: the step-by-step guide to the portal's SDI Sage X3 Search screen, with the
screenshots built in. They're taken on a test copy with made-up parts, suppliers, customers and orders - no real data.
The page's 📖 User guide button opens it (/api/live-orders/search/guide); it also works as an email attachment.

7 Dec (James: "a detailed user guide ... screenshots and walk through for Sage X3 search for Selina, Sue and Dave"):
rewritten on today's screen - new pictures (Invoiced and Loaded by on sales orders, made / bought from the category,
prototype parts), a "which part is for you" section, and a Customer Services walk-through.

8 Dec (Dave: "Could we combine these boxes into one search box?"): the parts list shows one Description (Sage X3's three
boxes in one, x3_search.descriptions) with one search box; new picture s1b_description.png.

8 Dec (SCRUM-382, Selina: products grouped for a customer, with stock, usage, WOs and POs): section 10, the Product
groups tab (Sage X3's product statistical groups); new pictures s10_groups.png and s10a_groups_needs.png (what the
report needs, the template while no product has a group). SDI Mig and We are SDI never mix.

    python make_x3_search_guide.py <folder with s1_parts.png .. s8_order.png, s1b_description.png, s10_groups.png, s10a_groups_needs.png> <out.html>
"""
import sys
from pathlib import Path

from guide_common import fig, page

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
F = lambda n, cap, alt: fig(D, n, cap, alt)
URL = "http://10.0.0.5:8071"

body = f"""
<section class="card"><h2>Where it stands</h2>
<div class="state"><div class="ok"><span class="t">Ready to use now</span>The whole screen on <b>We are SDI</b>, the Sage X3
test system: parts, BOMs and routes, purchase orders and sales orders. <b>New (8 Dec): Product groups</b> - ready
as soon as products have statistical groups set in Sage X3. <b>New (9 Dec): Customer invoices</b> (section 11), the
<b>delivered, not invoiced</b> tick box on Sales orders, and order and invoice lines showing the product's name,
without a grouping label such as STANDARD LINE.</div>
<div class="next"><span class="t">Your feedback</span>Anything you search for in Access that you can't find here: tell James
Gray, with an example.</div>
<div class="later"><span class="t">From go-live (4 January)</span>The same screen on live Sage X3.</div></div>
<p class="muted" style="margin:10px 0 0">It only reads Sage X3; nothing here changes it. The pictures are from a test copy
with made-up parts, customers and orders.</p></section>

<section class="card"><h2>At a glance</h2>
<div class="where">Open <a href="{URL}">{URL}</a> and choose <b>SDI Sage X3 Search</b> in the menu.</div><ul>
<li><b>Parts list:</b> every part with its descriptions, drawing, stock, what's due in and what's needed, like Access's
Stock - Part List.</li>
<li><b>BOM &amp; route explorer:</b> any part's bill of materials through every level, where it's used, its route and its
open orders. Sage X3 shows one level at a time; this shows them all.</li>
<li><b>Purchase orders</b> and <b>Sales orders:</b> every order line, searchable the same way - with what's been
delivered but not invoiced a tick away. The last column, <b>Access PO</b> / <b>Access SO</b>, is the Access Supply
Chain order number each Sage X3 order was loaded from (Sage X3 gives every order its own new number): type an Access
number in that column's box to find its Sage X3 order. Orders raised in Sage X3 after go-live have none.</li>
<li><b>Customer invoices:</b> every invoice and credit note line by customer, order, part and product group, with the
total of what you filter.</li>
<li><b>Product groups:</b> products grouped in Sage X3 (a customer's standard lines, ticketing …) with their stock,
usage, works orders and POs in progress, and totals for the group.</li>
<li>Type in the box under <b>any heading</b> to search that column, as many columns at once as you like.</li>
<li><b>⬇ Excel (CSV)</b> downloads what you've filtered.</li></ul></section>

<section class="card"><h2>Which part is for you</h2><div class="tw"><table>
<tr><th style="width:30%">If you want to…</th><th>Go to</th></tr>
<tr><td><b>Customer Services</b> (Selina, Sue): find an order, see what's outstanding, delivered and invoiced, and who
loaded it</td><td>Steps 6 to 8: the sales order list</td></tr>
<tr><td><b>Production and estimating</b> (Dave): find a part, see its BOM through every level, its route, where it's used
and its works orders</td><td>Steps 2 to 4: the parts list and the explorer</td></tr>
<tr><td>Find a prototype part</td><td>Step 3: type PROT in the Part box</td></tr>
<tr><td>Check what's on order from a supplier, or for a material</td><td>Step 5: the purchase order list</td></tr>
<tr><td>Take a list into Excel</td><td>Step 9</td></tr>
<tr><td>Report on a group of products - a customer's standard lines, or ticketing: stock, usage, works orders and
POs</td><td>Step 10: Product groups</td></tr></table></div></section>

<section class="card"><h2><span class="n">1</span>Open it</h2><ol>
<li>Open <b>SDI Sage X3 Search</b> from the menu.</li>
<li>Choose <b>We are SDI (UAT)</b> at the top. SDI Mig is the migration test copy.</li>
<li>The line under the title says which day's Sage X3 data it's showing, and how many parts, BOMs and routes it has.</li>
<li>The bar under the title jumps to each part of the page: Parts list, BOM &amp; route explorer, Purchase orders, Sales
orders, Product groups.</li></ol>
<p class="muted" style="margin:6px 0 0">There's no Regenerate on this screen: it reads the portal's copy of Sage X3's
data, through its read-only connection. The copy is read in full every morning at 05:30 (and orders and stock at each
↻ Regenerate on Live Orders), and <b>topped up every 5 minutes</b> with whatever has changed in Sage X3 since - so it's
never more than a few minutes behind. Press ⟳ Refresh to see the latest.</p>
<p class="muted" style="margin:6px 0 0"><b>Where the portal runs the real-time cache</b> (8 Dec; on the new server), the
copy is topped up <b>every 30 seconds</b> instead, and beside the title <b>● Live · Sage X3 as at 14:02:31</b> says how
current it is. When anything on the screen changes in Sage X3, the lists update themselves within about a minute -
keeping what you've typed in the boxes, the sort and where you'd scrolled (never while you're typing in a box).
<b>⚠ … not updating</b> means Sage X3 isn't answering just now: the lists show the last copy read, and hovering over it
says why.</p>
<p class="muted" style="margin:6px 0 0"><b>A part loaded since the morning</b> (an estimate loaded into Sage X3 today, for
example) and not in the copy yet: explore it and it's read from Sage X3 there and then, with any of its parts that are
new too. The explorer says "Read from Sage X3 at …", and from then on it's in the parts list too.</p></section>

<section class="card"><h2><span class="n">2</span>Search the parts list</h2><ol>
<li>Type in the box under a heading to search that column.</li>
<li>Fill in more boxes to narrow it further: each one has to match.</li>
<li>Click a heading to sort by it; click again to reverse.</li>
<li><b>Clear filters</b> empties every box. The count on the right says how many rows match. Up to 400 show at once: narrow
it, or download them all (step 9).</li></ol>
<h3>What to type</h3><div class="tw"><table><tr><th style="width:30%">Type</th><th>Finds</th></tr>
<tr><td><code>1000</code></td><td>Anything containing 1000 (capitals don't matter). Two words, e.g. <code>bracket zinc</code>,
finds rows containing both.</td></tr>
<tr><td><code>=MOCK-1000-00-GA</code></td><td>Exactly that, and nothing longer.</td></tr>
<tr><td><code>!RAW</code></td><td>Everything <b>not</b> containing RAW.</td></tr>
<tr><td><code>&gt;0</code> <code>&lt;10</code> <code>&gt;=5</code> <code>=0</code> <code>!=0</code></td><td>In number columns (stock,
quantities): more than, less than, at least, equal to, not equal to.</td></tr>
<tr><td><code>12/26</code></td><td>In date columns: dates containing 12/26 (December 2026). Dates are dd/mm/yy.</td></tr></table></div>
{F("s1_parts.png", "Parts containing 10 that are needed for sales (Needed for sales &gt;0).", "The parts list with two column filters")}
<h3>One description, one search box</h3>
<p style="margin:0">Sage X3 keeps a part's description in three boxes (Description, Description 2, Description 3). Here
they're shown as <b>one Description</b>, joined with <b>·</b>, so one search box finds a word in any of them. Text that
only repeats another box (the same words, or already inside a longer one) shows once, so nothing is lost and nothing
shows twice. The part explorer (step 4) shows it the same way.</p>
<p style="margin:6px 0 0"><b>On the order and invoice lists</b> (8-9 Dec): a sales or purchase order line's description is
what Sage X3 copied from the part's first description box when the order was entered - for some standard lines that's
only a grouping such as "STANDARD LINE". So the Sales orders, Purchase orders and Customer invoices lists show the
line's own text and the part's other descriptions, repeats left out and <b>without the grouping label</b> (a description
2 shared by many parts, such as STANDARD LINE or A Line - the grouping is in Product groups): just the part's name.
The Parts list and the BOM &amp; route explorer leave the grouping label out too (9 Dec) - to list a group's parts, use
Product groups.</p>
{F("s1b_description.png", "Typing gloss in the Description box finds it in Description 3 of one part and Description 2 of another; the repeated WHITE GLOSS FINISH shows once.", "The parts list searched on one Description box")}
<p class="muted" style="margin:6px 0 0">The columns: Part, Description (Sage X3's three description boxes in one), Category, Drawing and Rev (the drawing number and revision, as on Live Orders: from Access for existing parts, from
the estimate for new ones; where there's no drawing revision, Rev is the version on its open orders), Made / bought (from the category: FGML and PHANT are made in-house, FGSL and RAWML bought out), Unit, Physical,
Free, Due in on POs, Needed for sales, Needed for works orders, Due in on works orders, BOM, Route (Y when it has one) and
Status. A wide list has a scroll bar above it as well as below.</p></section>

<section class="card"><h2><span class="n">3</span>Find prototype parts</h2>
<p style="margin:0">A prototype part's code starts with <b>PROT</b> (agreed 4 December). Type <code>PROT</code> in the
<b>Part</b> box to list them all, with their stock and what's needed for sales.</p>
{F("s2_proto.png", "PROT in the Part box: a prototype counter unit (made in-house, 2 needed for sales) and its prototype materials.", "Prototype parts")}</section>

<section class="card"><h2><span class="n">4</span>Explore a part: its BOM, route, where it's used and its orders</h2><ol>
<li>Click a part anywhere on the page, or type its code in the explorer box and press <b>Explore</b> (or Enter).</li>
<li>At the top: its details, drawing and revision, how many BOM levels and route operations it has, and its stock and
order totals.</li>
<li><b>Bill of materials, every level:</b> each component with its level number (indented under its parent), the quantity
per parent (Qty per) and per one of the part you're exploring, whether it has its own BOM and route, and its free stock,
what's on purchase order and on works order.</li>
<li><b>Show BOM levels</b> limits it to the first 1, 2 or 3 levels.</li>
<li>Click a component to explore it in turn; <b>← Back</b> returns to the part before.</li></ol>
{F("s3_explore.png", "A finished part explored: 2 levels, 11 BOM lines. The two sub-assemblies (level 1) have their own BOM and route; their materials show at level 2.", "The BOM explorer")}
<p style="margin:10px 0 0">Under the BOM:</p><ul>
<li><b>Route:</b> each operation with its work centre, description, set-up and run time, run type and base quantity, as
Sage X3 holds them (times in Sage X3's units).</li>
<li><b>Where it's used:</b> every part whose BOM has it, and how many.</li>
<li><b>Open works orders:</b> quantity, done, left, dates, revision and the sales order it's made for.</li>
<li><b>Open sales order lines</b> and <b>open purchase order lines</b> for the part. Click an order number to see all that
order's lines in the lists below.</li></ul>
{F("s4_route.png", "The route (3 operations); where it's used (nowhere: it's a finished part); its 4 open works orders, each with the sales order it's made for; and its 4 open sales order lines.", "Route, where used and open orders")}
<p class="muted" style="margin:6px 0 0">If the code isn't found, it suggests parts whose codes contain what you typed. A part
that turns up inside its own BOM is marked and not followed further.</p></section>

<section class="card"><h2><span class="n">5</span>Look up purchase orders</h2><ul>
<li>Every purchase order line in the Sage X3 data. Type a PO number, supplier, part, project or date in the boxes, with the
same rules as the parts list.</li>
<li><b>open lines only</b> is ticked to start with; untick it to see received and closed lines too.</li>
<li>Click a PO number to see all its lines; click a part to explore it.</li></ul>
{F("s5_pos.png", "Every purchase order line (open lines only unticked) for materials containing RAW-01.", "The purchase order list")}
<p class="muted" style="margin:6px 0 0">The columns: PO, Line, Supplier, Order date, Part, Description, Ordered, Received,
Left to receive, Unit, Expected, Price, Currency, Open, Line status and Project.</p></section>

<section class="card"><h2><span class="n">6</span>Customer Services: find a customer's orders</h2><ol>
<li>Go to <b>Sales orders</b> (the bar at the top jumps there).</li>
<li>Type part of the customer's name in <b>Customer name</b>, or their account code in <b>Customer</b>.</li>
<li>To see only what's still to deliver, type <code>&gt;0</code> under <b>Outstanding</b>.</li>
<li>Each line shows <b>Ordered</b>, <b>Delivered</b>, <b>Outstanding</b> and <b>Invoiced</b> side by side, with the
required date, Sage X3's ship date, the part and its revision.</li></ol>
{F("s6_sos.png", "One customer's lines with something still outstanding: ordered, delivered, outstanding and invoiced on one line.", "Sales orders for one customer")}
<ul><li>Scroll right, with the bar above or below the list, for the rest: <b>Unit</b>, <b>Price</b>, <b>Currency</b>,
<b>Open</b>, <b>Line status</b>, <b>Project</b> and <b>Loaded by</b>, who entered the order in Sage X3.</li>
<li><b>Invoiced</b> comes from the invoices Daily Sales reads. It's blank until they've been read, and a credit note counts
back.</li>
<li><b>Delivered, not invoiced</b> (the tick box above the list, Selina's question CSQ-36): only the lines where more has been
delivered than invoiced - what still needs invoicing, part-invoiced lines and lines whose invoice was credited included.
It shows every such line, open or delivered in full; tick <b>open lines only</b> to go back.</li></ul>
{F("s7_sos_right.png", "The same lines scrolled right: invoiced, price, open, line status, project and who loaded each order.", "The rest of the sales order columns")}
{F("s8b_dni.png", "Delivered, not invoiced ticked: three lines - 8 delivered and 6 invoiced, 3 delivered and none invoiced, and 2 delivered whose invoice was credited (made-up test data).", "Delivered, not invoiced")}</section>

<section class="card"><h2><span class="n">7</span>Customer Services: find an order from the customer's reference</h2><ol>
<li>Type the customer's PO number, or part of it, in <b>Customer ref</b>. Or type our order number in <b>SO</b>.</li>
<li>Click the order number: the list shows every line of that order.</li>
<li>Untick <b>open lines only</b> to see lines already delivered in full as well.</li></ol>
{F("s8_order.png", "Order SOMOCK5006, all three lines: one partly delivered and invoiced, one delivered and invoiced in full, one not delivered yet.", "All the lines of one order")}</section>

<section class="card"><h2><span class="n">8</span>Useful searches</h2><div class="tw"><table>
<tr><th style="width:42%">To find…</th><th>Type</th></tr>
<tr><td>Orders due this month</td><td><code>12/26</code> under <b>Required</b> (or Ship date)</td></tr>
<tr><td>Delivered but not yet invoiced</td><td>Tick <b>delivered, not invoiced</b> above the sales order list (it finds
part-invoiced lines too)</td></tr>
<tr><td>A part on every order</td><td>The part code under <b>Part</b>, with open lines only unticked</td></tr>
<tr><td>Orders for a project</td><td>The project number under <b>Project</b></td></tr>
<tr><td>Everything one person loaded</td><td>Their Sage X3 user code under <b>Loaded by</b></td></tr>
<tr><td>Parts we're short of for sales</td><td><code>&gt;0</code> under <b>Needed for sales</b> and <code>=0</code> under
<b>Free</b> (parts list)</td></tr>
<tr><td>Bought-out parts</td><td><code>bought</code> under <b>Made / bought</b> (parts list)</td></tr>
<tr><td>A customer's invoices and credit notes</td><td>Their name under <b>Customer name</b> (Customer invoices)</td></tr>
<tr><td>Who a product group was invoiced to</td><td>The group under <b>Product group</b> (Customer invoices)</td></tr></table></div></section>

<section class="card"><h2><span class="n">9</span>Take it to Excel</h2>
<p style="margin:0"><b>⬇ Excel (CSV)</b> on each list downloads the rows that match your filters (all of them, not just the
400 on screen), sorted as you see them. It opens in Excel.</p></section>

<section class="card"><h2><span class="n">10</span>Product groups: a customer's standard lines, ticketing and so on</h2>
<p style="margin:0 0 8px">Sage X3 has five <b>statistical group</b> fields on every product, for grouping products however
we like - a customer's standard (repeat) lines, or products with a purpose such as ticketing. A product holds one value in
each field, so it can be in a range and in a purpose group at once. The groups are set on the product in Sage X3; the
<b>🏷 Product groups</b> tab reports on them: each grouped product's stock, what's needed, works orders and POs in
progress, what was sold and issued to works orders, and its customers - with totals for the group you pick.</p>
<div class="where" style="overflow-wrap:anywhere">Straight to it: <a href="{URL}/#x3search/groups/wearesdi">{URL}/#x3search/groups/wearesdi</a> opens
SDI Sage X3 Search at Product groups on We are SDI (<code>…/groups/sdimig</code> for SDI Mig).</div>
<h3>What this report needs</h3>
<p style="margin:0 0 6px">At the top of the tab, each thing the report depends on shows where it stands:</p>
<div class="tw"><table><tr><th style="width:24%">Shown as</th><th>Means</th></tr>
<tr><td><b>✓ Ready</b></td><td>It's there and being read from Sage X3.</td></tr>
<tr><td><b>⏳ Waiting for data</b></td><td>The report is ready for it, but it isn't in Sage X3 (or the copy) yet - for
example, no product has a group yet.</td></tr>
<tr><td><b>❓ Needs an answer</b></td><td>A decision or detail only SDI can give - what each group field is called, and the
questions listed under it. <b>📋 Copy the open questions</b> copies them for an email.</td></tr></table></div>
<h3>Before any product has a group</h3>
<p style="margin:0 0 6px">The tab shows the report's layout with one made-up row (in grey italics, marked EXAMPLE), so you can
see what each column will hold. It's never in the Excel download. As soon as a product has a group in Sage X3, the real
rows replace it.</p>
{F("s10a_groups_needs.png", "We are SDI before any product has a group: what the report needs (ready, waiting for data, needs an answer), the questions for SDI, and the report's layout with one made-up row.", "The Product groups tab waiting for data")}
<h3>Setting groups up in Sage X3 (We are SDI)</h3>
<ol>
<li>Each group field takes its values from a list in Sage X3 (a miscellaneous table). Open any product, find its
statistical group fields, and use the lookup on one of them to see which table it uses.</li>
<li>Add your values to that table (Setup → General parameters → Miscellaneous tables).</li>
<li>Open each product, set its groups, and save.</li></ol>
<p class="muted" style="margin:6px 0 10px">These steps are to be confirmed in We are SDI (question Q8 on the tab): the exact
menus and table numbers go here once they're checked.</p>
<h3>Using it</h3><ol>
<li>Pick a group in <b>Group</b>: the list shows just its products, and the boxes above the list add them up.</li>
<li>Filter further with the boxes under the headings, as on the other lists, and click a part to explore it.</li>
<li><b>⬇ Excel (CSV)</b> downloads what you see; the file name says which environment it's from.</li></ol>
{F("s10_groups.png", "Group 1 = RANGEA picked: its four products, their groups, stock and orders, and the totals above. Made-up parts and groups.", "The Product groups tab with groups")}
<h3>How it gets the data</h3><ul>
<li>Everything comes from Sage X3 through its read-only API, like the rest of this screen; Access isn't used and nothing is
written to Sage X3.</li>
<li>The groups are read through each product's own list of statistical groups (Sage X3 won't answer when they're asked
for on their own), every morning with the products, and again within minutes whenever a product is changed in Sage X3.
If setting a group turns out not to count as changing the product, it shows after the next morning's read instead.</li>
<li>Sold figures need Sage X3's sales invoices in the data (Daily Sales' Build reads them; then they're kept current);
quantities are in the sales unit. Issued to works orders is what Sage X3 shows as consumed on works order lines.</li>
<li>SDI Mig and We are SDI are read and kept separately, and never mixed.</li></ul></section>

<section class="card"><h2>Where the information comes from</h2><div class="tw"><table>
<tr><th style="width:42%">On the screen</th><th>From Sage X3</th></tr>
<tr><td>Descriptions, category, unit, made / bought, status</td><td>The product</td></tr>
<tr><td>Physical and free stock</td><td>Stock (free = status A, less what's allocated)</td></tr>
<tr><td>Due in on POs; the purchase order list</td><td>Purchase order lines (what's left to receive on open lines)</td></tr>
<tr><td>Needed for sales; the sales order list</td><td>Sales order lines (ordered less delivered, on open lines)</td></tr>
<tr><td>Invoiced</td><td>Sales invoice lines, read by Daily Sales (a credit note counts back)</td></tr>
<tr><td>Needed for works orders</td><td>Works order material lines (required less consumed, on open works orders)</td></tr>
<tr><td>Due in on works orders</td><td>Works order product lines (what's left to make on open works orders; planned and
suggested ones left out)</td></tr>
<tr><td>BOM, where used</td><td>Bills of materials (each part's first BOM code, as on Live Orders)</td></tr>
<tr><td>Route</td><td>Routing operations</td></tr>
<tr><td>Rev</td><td>The product version on the part's open sales and works orders</td></tr>
<tr><td>Drawing</td><td>SDI Intelligence's drawing register, as on Live Orders: Access's part master for existing parts, the estimate's Drawing No. and Rev for new ones (Sage X3's API can't read the SDI Drawing Number / SDI Revision Number boxes). Type a drawing number in the Drawing column's filter to find its part.</td></tr><tr><td>Commodity code, Origin, Customs from</td><td>For customs paperwork (15 Dec): the commodity code on the part in Sage X3 where it has one, else the code Access holds for the part, with its country of origin (Sage X3 keeps no origin on the product). <b>Customs from</b> says which. Type <b>=</b> in the Commodity code filter to list the parts with none.</td></tr><tr><td>Customers</td><td>The customers on the part's open sales orders and those invoiced it in the last 12 months (account codes). Type <b>TEC</b> here and <b>=</b> under Commodity code for TTI's parts with no code.</td></tr>
<tr><td>Product groups</td><td>The product's statistical groups (with each group's description)</td></tr>
<tr><td>Sold last 3 / 12 months; customers</td><td>Sales invoice lines (a credit note counts back) and open sales order
lines</td></tr>
<tr><td>Issued to works orders</td><td>Works order material lines (consumed)</td></tr></table></div>
<p class="muted" style="margin:8px 0 0">Read-only: nothing here changes Sage X3, and Access isn't used. The 🏗 Architecture
button shows how it fits together.</p></section>

<section class="card"><h2><span class="n">11</span>Customers and their invoices</h2>
<p style="margin:0 0 8px"><b>💷 Customer invoices</b> lists every sales invoice and credit note line in Sage X3, newest first:
the invoice, date, customer and name, the customer's ref and the sales order and line it came from, the part, its
<b>product group</b>, quantity, net price, line value, currency, project and sales rep.</p><ol>
<li>Type the customer's name in <b>Customer name</b> (or the account in <b>Customer</b>) to see everything invoiced to
them - add a month (<code>11/26</code>) under <b>Date</b> to narrow it.</li>
<li>Type a group under <b>Product group</b> to see who a range was invoiced to and how much - with the
<b>🏷 Product groups</b> tab, that's a group's stock, orders and invoices by customer.</li>
<li>Type <code>credit</code> under <b>Type</b> for credit notes only. A credit note's quantity and value are negative, so
the <b>value</b> shown on the right is the net total of whatever you've filtered, per currency.</li>
<li>Click an SO number to open the order in the Sales orders list, or a part for its BOM, stock and orders.</li></ol>
{F("s8c_invs.png", "Customer invoices: three invoice lines and a credit note for one customer, the filtered total on the right (made-up test data).", "Customer invoices")}
<p class="muted" style="margin:8px 0 0">Read from the invoices Daily Sales' Build reads from Sage X3, then kept up to date
like the rest. Until they've been read for an environment, the list says so.</p></section>

<section class="card"><h2>Good to know</h2><ul>
<li><b>SDI Mig or We are SDI:</b> everything on the screen is from the environment shown beside the title. Switching
reads the other one afresh and drops anything still loading from the first, so the two never mix.</li>
<li>The numbers are Sage X3 as at the date (or, with ● Live, the time) beside the title. Something deleted in Sage X3
today goes at the next 05:30 read, or at Regenerate on Live Orders for orders, works orders and stock - then ⟳ Refresh
here.</li>
<li>Material cost (on Access's part list) isn't shown yet: Sage X3's standard costs aren't in the data we read. Say if you
need it.</li>
<li>A part with stock or orders but no product record shows as not in the product list.</li>
<li>Something not right, or something you can't find? Send James Gray a screenshot and a line about it.</li></ul></section>
"""
OUT.write_text(page("SDI Sage X3 Search - how to use it", "SDI Sage X3 Search: how to use it",
                    "Search parts, explore any part's BOM and route through every level, look up purchase and sales "
                    "orders and customers' invoices, and report on product groups, from Sage X3. A step-by-step guide.", body, "SDI Sage X3 Search · how to use it"),
               encoding="utf-8")
print(OUT)
