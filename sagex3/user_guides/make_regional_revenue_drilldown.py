"""Makes Regional_Revenue_drill_down.html: Regional Revenue's drill-down to the invoice line, for James Ryan (7 Dec;
James Gray: "new document and e-mail for James on invoice drill down"), with what else is new that week - UK / export
(his question 10) and the Ledger check (Marc Davies' accounting-code point). Pictures from a test copy with made-up
customers, products and values.
7 Dec (evening, James Gray: "have we included works orders for UK sub contracted work including drill downs?"): a works
order sub-contracted to a ticked UK supplier counts as Sub-con UK, and a purchase order raised for the sales order gives
its supplier's country - each shown when the line is opened (18_subcon_line.png, 19_po_for_so.png).

    python make_regional_revenue_drilldown.py <folder with 15_golines.png, 8_lines.png, 16_line_detail.png, 9_untag.png,
                                               11_soldto.png, 13_ledger.png, 18_subcon_line.png, 19_po_for_so.png> <out.html>
"""
import sys
from pathlib import Path

from guide_common import fig, page

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
F = lambda n, cap, alt, narrow=False: fig(D, n, cap, alt, narrow)
URL = "https://sdi-app01.sdi.local:8443/#regrevenue"

body = f"""
<section class="card"><h2>Where it stands</h2>
<div class="state"><div class="ok"><span class="t">Beta: for testing now</span>On <b>We are SDI</b>, the Sage X3 test system.
Every figure can now be followed down to the invoice line, and to the purchase order or works order behind it.</div>
<div class="next"><span class="t">To finalise this week</span>Your answers to the questions in the board write-up, and the
products still unclassified (section 4).</div>
<div class="later"><span class="t">From go-live (4 January)</span>The same screen on live Sage X3.</div></div>
<p class="muted" style="margin:10px 0 0">Open it at <a href="{URL}">{URL}</a> with the Regional Revenue passcode. The pictures
here are from a test copy with made-up customers, products and values.</p></section>

<section class="card"><h2>At a glance</h2><ul>
<li><b>From any figure to its invoice lines:</b> click a source, a month, a customer or a product, then <b>See the invoice
lines behind this</b>.</li>
<li><b>Open any line</b> to see why it counts where it does: the purchase order (number, date, supplier and country) or the
works order that decided it.</li>
<li><b>UK sub-con work on works orders:</b> a job made on a works order, with part of it sent out to a UK supplier ticked
sub-con, counts as <b>Sub-con UK</b>, and its line shows the purchase order and the works order (section 3).</li>
<li><b>What's unclassified, and why:</b> a total for each reason, so the biggest gap is plain.</li>
<li>Also new this week: <b>UK or export</b> (your question 10) and a <b>Ledger check</b> that ties the screen to the sales
accounts.</li></ul></section>

<section class="card"><h2><span class="n">1</span>From a figure to the lines behind it</h2><ol>
<li>Click what you want to look into: a <b>source card</b> (e.g. Poland), a slice of the ring, a month's column, or a customer
or product in the top-ten charts. The whole screen shows just that.</li>
<li>Under the total, click <b>See the invoice lines behind this ↓</b>. The table below opens on exactly those lines.</li></ol>
{F("15_golines.png", "Poland clicked: £611,483 on 59 invoice lines, with the link straight to them.", "The total with the link to its lines", True)}</section>

<section class="card"><h2><span class="n">2</span>The invoice lines</h2>
<p style="margin:0">One row per invoice line: date, invoice, customer, where it was sold to, product, its source and the reason,
the supplier and its country, and the revenue. Sort by any column, filter, or download them to Excel.</p>
{F("8_lines.png", "The invoice lines, each with where it was sold to and the reason for its source.", "The invoice lines")}</section>

<section class="card"><h2><span class="n">3</span>Open a line: what decided it</h2>
<p style="margin:0">Click any line. It opens underneath with:</p><ul>
<li><b>Why it counts where it does</b>, in a sentence, e.g. "The latest purchase order for this product before the invoice:
PO00016 dated 22/01/26, from a supplier in Gdansk, Poland", or "Works order WO… was made for this sales order, so it's
in-house", or "PO … on WO …: part of the works order was sub-contracted to … a UK supplier marked sub-con, so it counts
as Sub-con UK".</li>
<li>The invoice and line, the customer and where it was shipped, the sales order and project.</li>
<li>The product, with its category and accounting code (and so its sales account).</li>
<li>The invoice's other lines, each with its source.</li>
<li>Buttons to show only that customer or that product, or, on an unclassified line, to tag it.</li></ul>
{F("16_line_detail.png", "A Poland line opened: the purchase order that decided it, and the invoice's other lines.", "An invoice line opened")}
<h3>UK sub-con work on a works order</h3>
<p style="margin:0">UK sub-contracted jobs often have works orders (your note of 7 December). Sage X3 keeps the works order on
each purchase order line raised against it, so the screen can see when part of a job went out. Where a purchase order on the
sales order's works order went to a UK supplier ticked <b>sub-con</b> (UK suppliers tab), the line counts as <b>Sub-con UK</b>,
even though it was made on a works order. Opened, it names the purchase order, the works order and the supplier.</p>
{F("18_subcon_line.png", "A Sub-con UK line opened: made (FG_MANUF) on works order WO-DEMO-1, with purchase order PO-SUBCON-1 on that works order to a UK supplier ticked sub-con. Made-up data.", "A Sub-con UK line opened")}
<h3>A purchase order raised for the sales order</h3>
<p style="margin:0">Sage X3 also keeps the sales order a purchase order was raised for. That purchase order decides the line,
ahead of the product's general buying history: its supplier's country is the source.</p>
{F("19_po_for_so.png", "Bought for this sales order: PO-FOR-SO to a supplier in China, so the line counts as China. Made-up data.", "A line bought for this sales order")}
<p class="muted" style="margin:6px 0 0">The 2026 lines brought in from Access follow the same rules, from Access's own works
orders and purchase orders.</p></section>

<section class="card"><h2><span class="n">4</span>What's unclassified, and why</h2>
<p style="margin:0">The <b>Unclassified &amp; tags</b> tab lists every product the screen can't place, and now adds them up by
reason: for example "Bought, but no purchase order found" or "Product has no category in Sage X3".</p>
{F("9_untag.png", "The unclassified products, with the total for each reason above the table.", "Unclassified by reason")}
<p class="muted" style="margin:6px 0 0"><b>On the test system today, about two-thirds of the revenue is unclassified.</b> Sage X3's
data there only starts in late October, so many bought-in products have no purchase order in it yet. The reasons above will
confirm it. If so, the fix is ready: the screen can take each product's supplier country from Access's purchase history
(read-only), until Sage X3 has its own.</p></section>

<section class="card"><h2><span class="n">5</span>Also new this week</h2>
<h3>UK or export (your question 10)</h3>
<p style="margin:0">Where we <b>sold to</b>, beside where the product <b>came from</b>: the country each delivery was shipped to.
<b>Sold to: All / UK / Export</b> in the filter bar, and the split under the total. Click either to show only that.</p>
{F("11_soldto.png", "Under the total: how much went to UK customers and how much was exported.", "UK and export", True)}
<h3>Ledger check (Acuity's advice)</h3>
<p style="margin:0">Marc Davies pointed out that each product's <b>accounting code</b> (FG_MANUF manufactured, FG_OUTSRC outsourced,
RAWMAT raw materials) decides the sales account it posts to. Made or bought on the screen now follows that code, so in-house
against bought-in ties to the sales ledger. The new <b>Ledger check</b> tab shows revenue by accounting code beside its sales
account, for Finance to compare.</p>
{F("13_ledger.png", "Ledger check: revenue by accounting code beside its sales account (made-up figures).", "The Ledger check tab")}</section>

<section class="card"><h2>Good to know</h2><ul>
<li>Every figure on the screen adds up from these invoice lines, so anything can be checked back to Sage X3.</li>
<li>The screen only reads Sage X3; nothing is changed there.</li>
<li>The full step-by-step is the screen's <b>📖 User guide</b>.</li></ul></section>
"""
OUT.write_text(page("Regional Revenue - drill down to the invoice line", "Regional Revenue: down to the invoice line",
                    "Follow any figure to the invoice lines behind it, and see the purchase order or works order that "
                    "decided each one.", body, "Regional Revenue Generation Sage X3 · drill down"), encoding="utf-8")
print(OUT)
