"""The user guide for FGSL Stock Lines Sage X3 (15 Dec, Dave Wright - SCRUM-423).

James (14 Dec): "all new pages in SDI Intelligence Sagex3 need a user guide and an architecture button". The screen's
📖 User guide button shows this beside the screen (no data in it). Same look as the other guides (make_recon_cs_guides.page).

    python make_fgsl_guide.py        -> FGSL_Stock_Lines_how_to.html (this folder)
"""
from pathlib import Path

from make_recon_cs_guides import page

HERE = Path(__file__).resolve().parent

FGSL = page("FGSL Stock Lines Sage X3", "The finished goods SDI buys in and sells as they are: every open order line, "
            "where its supply is coming from, and what still has to be bought.", [
    ("What it's for", """<p>FGSL parts are the <b>finished goods SDI buys in and sells as they are</b> - no works order,
no BOM. For each one on an open sales order, this screen answers: is it in stock, is it on a purchase order and will that
arrive in time, has the PO arrived, or does it still need ordering?</p>
<p>It reads the Sage X3 data the portal already pulls - sales order lines, stock, purchase order lines and products - for
the environment you pick. <b>Nothing on this screen changes Sage X3.</b></p>
<div class="where">Find it: SDI Intelligence menu → <b>FGSL Stock Lines Sage X3</b> (under Customer Services).</div>"""),
    ("The three tabs", """<ul>
<li><b>🧾 Order lines</b> - every open sales order line on an FGSL part, earliest required date first, with where its
supply comes from. The number on the tab is the lines still short.</li>
<li><b>🛒 Parts to buy</b> - one row per part: what the orders need, the stock, what's on order and <b>To order</b>. Parts
to order come first, most urgent order-by date first. The number on the tab is the parts to order now.</li>
<li><b>🚚 On order (POs)</b> - every open purchase order line on an FGSL part, earliest expected date first, with what has
arrived so far and how late it is. The number on the tab is the overdue lines.</li>
<li><b>🧭 SDI MRP</b> - what to order for FGSL parts <i>and</i> works orders' bought-in materials, one row per need (see below). The number on
the tab is the needs to order now.</li></ul>
<p><b>Search any column:</b> under every heading there's a box. Text finds anything containing it; start with <b>=</b>
for an exact match (<b>=</b> on its own finds the empty ones); numbers take <b>&gt;0</b>, <b>&lt;10</b>, <b>=5</b>,
<b>!=0</b>. The boxes work together, and with the search box and filters above. <b>✕ Clear</b> empties them.</p>"""),
    ("SDI MRP - what to order (FGSL and works order materials)", """<p>Dave's planning list (15 Dec): Sage X3's purchase / transfer
suggestions, made easy to search. One row per <b>need</b>:</p>
<ul><li><b>FGSL</b> - each open sales order line on a part bought in and sold as it is.</li>
<li><b>Works order materials</b> - each open works order's bought-in material line still to issue (required less consumed): raw materials, packing and everything else that is bought, the same parts as Live Orders' PO Suggestions. Parts SDI makes (with a BOM or route, FGML) and phantoms are left out: their own materials are listed instead.</li></ul>
<p>Switch between <b>FGSL and works order materials</b>, <b>FGSL</b> (sales orders) only or <b>Works order materials</b> only with the box above the list. Live Orders' <b>PO Suggestions</b> shows the same materials one row per part; here it's one row per need.
Each part's stock (status A) and then its open POs are shared out to its needs, earliest required date first, so nothing
counts twice; what's left is <b>Remaining qty</b> - the quantity to order.</p>
<table><tr><th>Column</th><th>What it is</th></tr>
<tr><td>Supplier, Supplier name</td><td>The supplier (Sage X3's BP) of the part's last purchase order</td></tr>
<tr><td>Part, Description</td><td>The product and its descriptions (1, 2 and 3)</td></tr>
<tr><td>Planned qty</td><td>What the order line or works order still needs</td></tr>
<tr><td>From stock, From POs</td><td>How much of it the stock and the open POs cover</td></tr>
<tr><td>Remaining qty</td><td>What's left to order (red when there is any)</td></tr>
<tr><td>Required</td><td>The delivery date (sales order) or the material's requirement date (works order)</td></tr>
<tr><td>Order by</td><td>Required less the lead time of the part's POs (order date to expected date)</td></tr>
<tr><td>Source, Source document</td><td>Sales order or Works order, and its number / line</td></tr>
<tr><td>Customer / for</td><td>The customer, or the part the works order makes (and its sales order)</td></tr>
<tr><td>Project</td><td>The sales order's project, where it has one</td></tr>
<tr><td>Last price, Value to order</td><td>The last PO's price, and Remaining qty at that price</td></tr></table>
<p><b>Status:</b> <b>Order now</b> (short, and the order-by date has come), <b>To order</b> (short, order by the date
shown), <b>PO overdue</b> (covered by a PO that's late), <b>On order</b>, <b>In stock</b>. The list is in date order;
click a heading to sort. Live Orders' <b>PO Suggestions</b> tab links here. Read-only: you raise the POs in Sage X3.</p>"""),
    ("On Live Orders: PO Suggestions", """<p>Live Orders' <b>PO Suggestions</b> - Purchasing's list - holds FGSL parts too
(since 15 December): their open sales order lines count as needs beside the open works orders' materials, so a part's stock and
POs are shared out once, earliest date first, and <b>To order</b> is what's left.</p>
<ul><li>The box above the list shows <b>Works orders and FGSL sales orders</b>, <b>Works order materials</b> or <b>FGSL - bought in and
sold</b>. It remembers your choice on your PC.</li>
<li><b>For</b> says Works orders, FGSL sales orders or Both; <b>Sales orders (FGSL)</b> lists the orders; <b>Last supplier</b> shows the
code and name.</li>
<li>WO Suggestions stays made parts only: an FGSL part needs a PO, never a works order.</li>
<li>PO Suggestions, WO Suggestions, Late POs and Shortages work like SDI Sage X3 Search: a box under every heading, <b>click a
heading to sort</b>, <b>Clear filters</b>, and <b>⬇ Excel (CSV)</b> of the lines shown.</li></ul>
<p>PO Suggestions comes from the last Regenerate; SDI MRP and this screen are live (a few minutes behind at most). Both work it out the
same way, so they agree. PO Suggestions is one row per part; SDI MRP one row per need, with the project and source order.</p>
<div class="where">Find it: Live Orders Sage X3 → <b>PO Suggestions</b>.</div>"""),
    ("How a line's supply is worked out", """<ol>
<li><b>Stock first.</b> The part's stock in status A (allocated included) is shared out to its open order lines, earliest
required date first. Stock in another status (quarantine, for example) isn't counted.</li>
<li><b>Then purchase orders.</b> A PO line raised for that sales order is used first; then the part's other open PO lines,
earliest expected date first. A PO raised for a different open sales order is kept for that order.</li>
<li><b>What's left is Not ordered.</b></li></ol>
<p>So two order lines never count the same stock or the same PO, and on every line <b>From stock + From POs + Not ordered =
Outstanding</b>.</p>"""),
    ("What each status means", """<div class="tw"><table><tr><th>Order line status</th><th>What it means</th><th>What to do</th></tr>
<tr><td><span class="st g">In stock</span></td><td>All of it is in stock.</td><td>Nothing to buy.</td></tr>
<tr><td><span class="st g">On order - due in time</span></td><td>The rest is on POs due by the required date.</td><td>Nothing, unless the supplier slips.</td></tr>
<tr><td><span class="st a">On order - due after required</span></td><td>A PO covers it but is due after the required date.</td><td>Chase the supplier, or agree a new date with the customer.</td></tr>
<tr><td><span class="st r">PO overdue - not arrived</span></td><td>A PO it relies on is past its expected date and hasn't arrived.</td><td>Chase the supplier.</td></tr>
<tr><td><span class="st a">Part covered - rest to order</span></td><td>Stock or a PO covers some of it; <b>Not ordered</b> is still to buy.</td><td>Order the rest.</td></tr>
<tr><td><span class="st r">Needed - not ordered</span></td><td>Nothing covers it.</td><td>Order it.</td></tr>
</table></div>
<div class="tw"><table><tr><th>Part status</th><th>What it means</th></tr>
<tr><td><span class="st r">Order now</span></td><td>Some of the orders aren't covered: <b>To order</b> says how many.</td></tr>
<tr><td><span class="st r">PO overdue</span></td><td>Covered, but by a PO past its expected date.</td></tr>
<tr><td><span class="st g">On order</span></td><td>Covered by stock and POs.</td></tr>
<tr><td><span class="st g">In stock</span></td><td>Covered by stock alone.</td></tr>
<tr><td><span class="st g">Stock order - no sales order</span></td><td>On a PO with no sales order waiting for it.</td></tr>
</table></div>"""),
    ("Parts to buy - the columns", """<ul>
<li><b>Outstanding on SOs</b>, <b>Stock</b> (status A), <b>On PO</b> (still to come), <b>PO overdue</b> (on POs past their
expected date), <b>Received so far</b> (already booked in on the open POs).</li>
<li><b>To order</b> - what no stock or PO covers.</li>
<li><b>Earliest short</b> - the earliest required date of a line that's short. <b>Order by</b> - that date less the part's
lead time (red once it has passed).</li>
<li><b>Lead time (days)</b> - the middle value of order date → expected date across the part's PO lines. Lines over 120
days aren't counted: the load moved past expected dates on, so they aren't real lead times.</li>
<li><b>Last supplier</b>, <b>Last PO</b>, <b>Last PO date</b>, <b>Last price</b> - from the part's latest PO line.</li>
<li><b>Sold 3 / 12 months</b> - from Sage X3's invoice lines, once Daily Sales has pulled them.</li></ul>"""),
    ("Has it arrived?", """<p>When Goods In books a delivery in Sage X3, the PO line's <b>Received</b> goes up and the stock
goes up. The order line then shows the stock. On <b>On order (POs)</b> a line shows <b>Part arrived</b> once anything has
been booked in, and an order line relying on a part-received PO says "received n so far".</p>"""),
    ("Finding things", """<ul><li><b>Search</b> looks in every column: part, description, order, customer, customer PO,
supplier, PO.</li>
<li><b>Status</b>, <b>Due</b> and <b>Required</b> dates narrow the list. The tiles filter by status too.</li>
<li>Click a <b>part code</b> to show just that part; <b>✕ Clear</b> shows everything again.</li>
<li>Click a column heading to sort. <b>⬇ Excel</b> saves the rows shown.</li>
<li>Switch between <b>SDI Mig (test)</b> and <b>We are SDI (UAT)</b> at the top. <b>⟳ Refresh</b> reads the latest data.</li></ul>"""),
    ("Good to know", """<ul>
<li><b>SDI Mig dates:</b> the load moved past required and expected dates to 9 Dec 2026, so lines and POs dated that day
may only look late.</li>
<li>Migrated POs don't carry the sales order they were raised for, so in SDI Mig every PO is shared out by date. New POs
raised from a sales order in Sage X3 carry the link, and are kept for that order.</li>
<li>Quantities are compared as they stand on the order lines (SDI's FGSL parts are all in EA).</li>
<li>Nothing on this screen changes Sage X3.</li></ul>"""),
])

if __name__ == "__main__":
    out = HERE / "FGSL_Stock_Lines_how_to.html"
    out.write_text(FGSL, encoding="utf-8")
    print(out)
