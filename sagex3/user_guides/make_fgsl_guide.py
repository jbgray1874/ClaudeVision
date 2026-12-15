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
arrived so far and how late it is. The number on the tab is the overdue lines.</li></ul>"""),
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
