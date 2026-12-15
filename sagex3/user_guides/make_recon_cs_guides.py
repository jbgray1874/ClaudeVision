"""The user guides for two Sage X3 screens added in December: Reconciliation Sage X3 and Customer Services Sage X3.

James (14 Dec): "all new pages in SDI Intelligence Sagex3 need a user guide and an architecture button". Each screen's
📖 User guide button shows its guide beside the screen (no data in it). The look is the other guides' own (the style is
taken from Prototype_Orders_how_to.html, so the guides stay alike).

    python make_recon_cs_guides.py        -> Reconciliation_how_to.html, Customer_Services_how_to.html (this folder)
"""
import html
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
STYLE = re.search(r"<style>.*?</style>", (HERE / "Prototype_Orders_how_to.html").read_text(encoding="utf-8"), re.S)[0]


def page(title, sub, cards):
    body = "".join(f'<section class="card"><h2><span class="n">{n}</span>{html.escape(h)}</h2>{c}</section>\n'
                   for n, (h, c) in enumerate(cards, 1))
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">\n<meta name="viewport" content="width=device-width,'
            f'initial-scale=1"><title>{html.escape(title)} - how to use it</title>\n{STYLE}\n</head><body>\n<header><div class="w">'
            f'<div class="brand">we.are.sdi · Sage X3 · user guide</div><h1>{html.escape(title)}</h1><p class="sub">{sub}</p>'
            f'</div></header>\n<main class="w">\n{body}</main></body></html>\n')


RECON = page("Reconciliation Sage X3", "Access Supply Chain against Sage X3, item by item, every difference named - "
             "read from both systems when you press one button.", [
    ("What it's for", """<p>Before go-live, Finance needs to know that what was loaded into Sage X3 matches what Access
holds, item by item. This screen does it for the <b>purchase ledger</b> first: every open supplier invoice, credit note
and payment.</p><p>It compares <b>two data sets</b>, nothing else: Access and Sage X3. There are no files to copy, no
mapping files, and nothing for Acuity.</p><div class="where">Find it: SDI Intelligence menu → <b>Reconciliation Sage
X3</b> (just above the Tracker). Sales invoices and stock are next on the same screen.</div>"""),
    ("Reconcile now", """<ol><li>Pick the environment at the top: <b>SDI Mig (test)</b> or <b>We are SDI (UAT)</b>.</li>
<li>Press <b>⟳ Reconcile now</b>. A bar shows each step: <i>Reading Access…</i>, <i>Reading Sage X3…</i>,
<i>Comparing…</i>. It takes a minute or two, and you can keep working meanwhile.</li>
<li>When it's done, the bar turns green with the time and a one-line summary, and the result fills in.</li></ol>
<p><b>Access</b> is read live, through the portal's own read-only connection: the open supplier items, from the same
view the load is made from. <b>Sage X3</b> is read through its API, the same read-only read every Sage X3 screen uses.
Opening the screen again shows the last result and when it was made.</p>"""),
    ("Reading the summary", """<ul><li><b>The verdict</b> at the top: green when everything matches, red with the number of
items to look at and how far Sage X3 is from Access.</li>
<li><b>The tiles</b>: Access's total, Sage X3's total, the difference, how many items matched and how many need a look.
Click a tile to list those items.</li>
<li><b>The walk</b>: Access's total, then each kind of difference with its count and value, down to Sage X3's total.
It always adds up. Click a step to see the items behind it.</li></ul>"""),
    ("What each status means", """<div class="tw"><table><tr><th>Status</th><th>What it means</th><th>What to do</th></tr>
<tr><td><span class="st g">Matched</span></td><td>In Sage X3 at the same amount. An item Access dates after the load is
matched too: the load moves it to the load's date with the amount unchanged, and the note says so.</td><td>Nothing.</td></tr>
<tr><td><span class="st r">Not in Sage X3</span></td><td>Open in Access, not found in Sage X3.</td><td>Check the load's
import log for it; it may be held back or under another supplier.</td></tr>
<tr><td><span class="st r">Amount differs</span></td><td>In Sage X3 at a different amount; the note gives both. If less
is open in Access now, the note says it may have been part-paid since the load.</td><td>Compare the two; part-payments
since the load are expected.</td></tr>
<tr><td><span class="st a">Date differs</span></td><td>The same amount on a different date. No money effect.</td>
<td>Usually nothing.</td></tr>
<tr><td><span class="st g">New in Access since the load</span></td><td>Raised in Access after the load's date. Sage X3's
migrated items can't hold it.</td><td>Nothing now: it goes over at the final load.</td></tr>
<tr><td><span class="st g">No longer open in Access</span></td><td>Sage X3 holds it, but it's been paid or allocated in
Access since the load (or keyed by hand in Sage X3).</td><td>Expected while Access carries on; cleared at the final
load.</td></tr>
<tr><td><span class="st a">In Sage X3 only</span></td><td>In Sage X3 for a supplier with nothing open in Access: keyed by
hand, or left from an earlier load.</td><td>Check who keyed it, or whether an old load left it.</td></tr></table></div>
<p>Access carries on until go-live, so a live read always shows some <i>new since the load</i> and <i>no longer
open</i> items. They're named so they aren't mistaken for errors. The ones to chase are <b>Not in Sage X3</b>,
<b>Amount differs</b> without a part-payment, and <b>In Sage X3 only</b>.</p>"""),
    ("The lists", """<ul><li><b>⚠ Differences</b>: every item that isn't simply matched, the most serious first.</li>
<li><b>🏢 By supplier</b>: each supplier's total in Access and in Sage X3, the largest difference first. Click a supplier
to see its items.</li><li><b>📄 All items</b>: everything, matched or not.</li></ul>
<p>Search by supplier, name, document, supplier's invoice or Sage X3 document; filter by status, type and currency;
click a column heading to sort. <b>⬇ Excel</b> saves what's on screen.</p>"""),
    ("How items are paired", """<p>Each Access item is paired with Sage X3's, the most certain way first:</p><ol>
<li>the same supplier and document number (Sage X3 keeps Access's document number);</li><li>the same supplier's
invoice number and date;</li><li>the same supplier, amount and date;</li><li>the same supplier and amount.</li></ol>
<p>The note says when a pair wasn't made on the document number. <b>Difference GBP</b> is always Sage X3 less Access,
as it lands in the creditors ledger.</p>"""),
    ("Good to know", """<ul><li>Read-only throughout: nothing here changes Access or Sage X3.</li>
<li>Each Access read is kept on the server (the last 20), so any result can be traced to what was read.</li>
<li>If Sage X3 can't be read at that moment, the comparison uses its last read and the bar says so.</li>
<li>If Access can't be read (for example the portal's database login can't see the migration view), the bar says
exactly why.</li></ul>"""),
])

CS = page("Customer Services Sage X3", "The order book in one place: what to deliver, what can go now, what to "
          "invoice, and every Customer Services item on the Tracker.", [
    ("What it's for", """<p>One screen for Customer Services, built on Selina's list of what the team needs once Sage X3
is live. It reads Sage X3's own data (the same data SDI Sage X3 Search and Live Orders use) and changes nothing in
Sage X3.</p><div class="where">Find it: SDI Intelligence menu → <b>Customer Services Sage X3</b>. Switch between
<b>SDI Mig (test)</b> and <b>We are SDI (UAT)</b> at the top.</div>"""),
    ("At a glance: everything Customer Services has", """<p>What's live for the team today, where to find it, and
what's still being built. Each link opens the screen (in the office, or on the VPN).</p>
<div class="tw"><table><tr><th>What</th><th>What it does for the team</th><th>Status</th><th>Open it</th></tr>
<tr><td>📦 Outstanding orders</td><td>Every order line still to deliver, oldest first: filter by order date, required
date, customer PO, part-shipped and due; Excel, or an Excel that refreshes itself</td><td>Live</td>
<td><a href="https://sdi-app01.sdi.local:8443/#csorders">Customer Services Sage X3</a></td></tr>
<tr><td>🚚 Ready to ship</td><td>The lines that can go out now because the stock is in, all or part</td><td>Live</td>
<td><a href="https://sdi-app01.sdi.local:8443/#csorders">Customer Services Sage X3</a></td></tr>
<tr><td>🧾 Delivered, not invoiced</td><td>Sage X3 lines delivered but not yet invoiced: the invoicing to do</td>
<td>Live</td><td><a href="https://sdi-app01.sdi.local:8443/#csorders">Customer Services Sage X3</a></td></tr>
<tr><td>📋 To invoice from Access</td><td>Selina's list of lines delivered in Access before go-live, ticked off as each
is invoiced in Sage X3</td><td>Live</td><td><a href="https://sdi-app01.sdi.local:8443/#csorders">Customer Services Sage X3</a></td></tr>
<tr><td>🧩 Part-completed orders</td><td>Orders part done in Access when they moved: the whole order again, Access
beside Sage X3, with both order numbers</td><td>Live</td><td><a href="https://sdi-app01.sdi.local:8443/#csorders">Customer Services Sage X3</a></td></tr>
<tr><td>💷 Pro formas</td><td>Each pro forma: paid, part paid or waiting, and which orders can be released</td>
<td>Live</td><td><a href="https://sdi-app01.sdi.local:8443/#csorders">Customer Services Sage X3</a></td></tr>
<tr><td>🏬 Multi-site order</td><td>A customer's store list becomes one Sage X3 order with a line per store, each
delivered to its store</td><td>Live in SDI Mig (test)</td><td><a href="https://sdi-app01.sdi.local:8443/#csorders">Customer Services Sage X3</a></td></tr>
<tr><td>✅ Order checks</td><td>Lines to put right: a zero price, or no customer PO</td><td>Live</td>
<td><a href="https://sdi-app01.sdi.local:8443/#csorders">Customer Services Sage X3</a></td></tr>
<tr><td>📚 Book of work</td><td>Every Customer Services item on the Tracker, with its status and latest note</td>
<td>Live</td><td><a href="https://sdi-app01.sdi.local:8443/#csorders">Customer Services Sage X3</a></td></tr>
<tr><td>📧 Morning email, 7:45</td><td>Late lines, this week's lines, what can go, what to invoice, pro formas to
release or chase, lines to put right - to the team, every weekday</td><td>Live</td><td>In your inbox</td></tr>
<tr><td>🔎 SDI Sage X3 Search</td><td>Sales orders with the Access order number beside the Sage X3 one; customer
invoices and credit notes; product groups by customer</td><td>Live</td><td><a href="https://sdi-app01.sdi.local:8443/#x3search">SDI Sage X3 Search</a></td></tr>
<tr><td>📈 Daily Sales, 🧾 Commercial Invoices</td><td>The daily sales report and commercial invoices, from Sage X3</td>
<td>Live</td><td><a href="https://sdi-app01.sdi.local:8443/#dailysales">Daily Sales</a> · <a href="https://sdi-app01.sdi.local:8443/#comminv">Commercial Invoices</a></td></tr>
<tr><td>⚖ Reconciliation</td><td>Access against Sage X3, item by item: supplier invoices now; customer invoices and
stock next</td><td>Live (supplier invoices)</td><td><a href="https://sdi-app01.sdi.local:8443/#recon">Reconciliation Sage X3</a></td></tr>
<tr><td>✉ Invoice emails</td><td>Sage X3's invoice PDFs, one email per customer with all their invoices attached,
logged</td><td>Live - test mode until switched on for customers</td><td><a href="{P}/#csorders">Customer Services Sage X3</a></td></tr>
<tr><td>⏸ Orders on hold</td><td>Orders on hold, in the screen and the morning email</td><td>To build</td><td>-</td></tr>
<tr><td>🧪 Prototype order template</td><td>Prototype orders entered the same way every time (CSQ-30, 31)</td>
<td>To build</td><td>-</td></tr>
<tr><td>📦 Pallets and box sizes</td><td>Kept in the portal and printed on commercial invoices until Sage X3 has a field
(CSQ-32)</td><td>To build</td><td>-</td></tr></table></div>"""),
    ("The tabs", """<div class="tw"><table><tr><th>Tab</th><th>What's on it</th></tr>
<tr><td>📦 Outstanding orders</td><td>Every sales order line with something still to deliver, oldest required date first.
Filter by order date, required date, customer PO, part-shipped, whether it can go now, and when it's due.</td></tr>
<tr><td>🚚 Ready to ship</td><td>Lines that can go out now: the stock is in, all of it or part. Free stock is shared out
in required-date order, so two lines never count the same stock.</td></tr>
<tr><td>🧾 Delivered, not invoiced</td><td>Sage X3 lines delivered but not yet invoiced: the invoicing to do. Needs
Sage X3's invoice lines (Daily Sales' Build pulls them).</td></tr>
<tr><td>📋 To invoice from Access</td><td>Order lines delivered in Access before go-live but not invoiced there. They
aren't brought into Sage X3 as orders, so each one is invoiced by hand; it's ticked off here when its Sage X3
invoice appears.</td></tr>
<tr><td>🧩 Part-completed orders</td><td>Orders that were part delivered or part invoiced in Access when they moved.
Only the remainder moved to Sage X3; here each order is whole again, line by line: what Access ordered, delivered
and invoiced (with its invoice numbers), what moved, and what Sage X3 has delivered and invoiced since.</td></tr>
<tr><td>💷 Pro formas</td><td>Each pro forma order: its value with VAT, the money received against it, what's
still to pay, and whether it can be released. Finance can mark one paid, and anyone can add a note.</td></tr>
<tr><td>🏬 Multi-site order</td><td>The customer's store list becomes one Sage X3 sales order, with a line per store
and product, each delivered to that store's address. Every line is checked against Sage X3 before anything is
sent.</td></tr>
<tr><td>✅ Order checks</td><td>Lines to put right: a zero price, or no customer PO on the order.</td></tr>
<tr><td>📚 Book of work</td><td>Every Customer Services item on the Sage X3 Tracker: the team's questions and requests,
the screens being built, and the questions with Marc, each with its status, who it's with and the latest
note.</td></tr></table></div><p>The tiles at the top of each tab are clickable: each one filters the list.
<b>⬇ Excel</b> saves the lines shown; <b>🔗 Excel that refreshes</b> gives a link for a spreadsheet that updates
itself.</p>"""),
    ("Outstanding orders and Ready to ship, step by step", """<ol><li>Open <b>📦 Outstanding orders</b>: every sales
order line with something still to deliver, the oldest required date first. Each line shows the Sage X3 order and,
beside it, the Access order it came from.</li>
<li>Narrow it down with the filters: <b>Order date</b> and <b>Required</b> date ranges, <b>Shipped</b> (not started or
part shipped), <b>Ready</b> and <b>Due</b> (late, this week, next week, later). Type in the search box to find an order,
a customer, their PO, a part or an Access order number. Click a tile to filter by it, and a column heading to sort.</li>
<li><b>Search any column</b> (every tab): under each heading there's a box. Text finds anything containing it; start with <b>=</b> for an exact match (<b>=</b> on its own finds the empty ones), <b>!=</b> to leave something out; numbers take <b>&gt;0</b>, <b>&lt;10</b>, <b>=5</b>. The boxes work together with the filters above; <b>Clear</b> empties them.</li>
<li><b>🚚 Ready to ship</b> lists the lines that can go now. Free stock (status A, less what's already allocated) is
shared out to the open lines in required-date order, so two lines never count the same stock. <i>Ready - in stock</i>:
all of it is there; <i>Part ready</i>: some is; <i>Being made</i>: a works order is open for it; <i>On order (PO)</i>:
a purchase order is open for it.</li>
<li><b>⬇ Excel</b> saves the lines shown. <b>🔗 Excel that refreshes</b> gives a link: in Excel, <b>Data → From
Web</b>, paste it, press OK, then <b>Load</b>; <b>Data → Refresh All</b> brings it up to date from Sage X3.</li></ol>"""),
    ("Delivered, not invoiced, and order checks", """<ul><li><b>🧾 Delivered, not invoiced</b>: the Sage X3 lines where
more has been delivered than invoiced, with what's still to invoice and its value. It needs
Sage X3's invoice lines, which Daily Sales' Build reads.</li>
<li><b>✅ Order checks</b>: lines to put right before they cause trouble at delivery or invoice: a <b>zero price</b>,
or <b>no customer PO</b> on the order. The project code isn't checked until it's decided whether it's mandatory
(CSQ-27).</li></ul>"""),
    ("To invoice from Access, step by step", """<ol><li>Open <b>📋 To invoice from Access</b>. Each line shows the
Access order, the Sage X3 order made from it (where there is one), the customer, the part, what's still to invoice,
and its value.</li>
<li>To invoice a line in Sage X3: <b>Sales &gt; Invoices &gt; Sales invoice ALL: Full entry invoice</b>; enter the
customer and their PO; on the <b>Controls</b> tab set <b>Stock Transaction</b> to <b>No</b> (the goods have already
gone); type the part, the quantity <b>Still to invoice</b> and the <b>Unit price</b>; validate.</li>
<li>At the next Sage X3 read the line is ticked off: <i>Invoiced</i>, or <i>Part invoiced</i> if some is left.</li></ol>
<ul><li><b>On Selina's list</b> says whether the line was on her list of 10 December. The others are delivered and
not invoiced in Access too: they're in Finance's accrual, so they need invoicing or a decision. The filter <b>Not on
Selina's list</b> shows just those.</li>
<li><b>By order</b> adds each Access order up: its lines, what's still to invoice and its value.</li>
<li>A line's quantity is delivered less invoiced on the Access order line itself, so a despatch note reversed in
Access is already taken off and can't be counted twice.</li>
<li><b>⬆ Upload the list</b> puts a new copy of the list (<code>dni_lines.csv</code>) on the server for the
environment shown. It's checked first; a wrong file is turned away with the reason.</li></ul>"""),
    ("Part-completed orders, step by step", """<p>When an order moved from Access to Sage X3, only what was still to
deliver went across. A line already finished in Access didn't move at all, and a line part delivered moved with just
its remainder. This tab puts each such order back together.</p>
<ol><li>Open <b>🧩 Part-completed orders</b>. Each line shows the <b>Access SO</b> and the <b>Sage X3 SO</b> made from it.</li>
<li>Type an order number (Access or Sage X3), customer, customer PO or part in the search box to see one order. Or use the box under any heading: for example <b>Status</b> <code>part delivered</code>, <b>Still to invoice</b> <code>&gt;0</code>, or <b>Customer</b> and a name.</li>
<li>Read across: <b>Ordered</b>; <b>Delivered</b> and <b>Invoiced in Access</b> (with Access's invoice numbers);
<b>Moved to Sage X3</b>; <b>Delivered</b> and <b>Invoiced in Sage X3</b>; then the totals and what's <b>Still to
deliver</b> and <b>Still to invoice</b>.</li>
<li>The <b>Status</b> says where each line stands: <b>Done in Access</b> (finished before the move), <b>Not
started</b>, <b>Part delivered</b>, <b>To invoice</b>, <b>Complete</b>, <b>Delivered in Access, not invoiced</b>
(invoice it by hand in Sage X3 - see To invoice from Access) or <b>Not found in Sage X3</b> (tell James).</li>
<li><b>⬇ Excel</b> downloads the lines shown.</li></ol>
<p>Access is read, read-only, whenever the copy is over an hour old, so a delivery booked in Access before go-live
shows within the hour. Nothing here changes Access or Sage X3.</p>"""),
    ("Pro formas, step by step", """<p>An order is on the list when its customer reference says pro forma
(PROFORMA, PRO FORMA, PROFORMA EU and so on), or when someone adds it with <b>＋ Add as pro forma</b>.</p>
<ol><li>Open <b>💷 Pro formas</b>. Each order shows its value, the value <b>With VAT</b> (20% added for UK
customers), what's <b>Received</b>, what's <b>Still to pay</b>, and whether it's been delivered or invoiced yet.</li>
<li>Press <b>⟳ Read payments now</b> to read Sage X3's receipts and invoices again. It takes about a minute, and the
list updates itself when it's done.</li>
<li>When an order shows <b>Paid - release</b>, the money is in: release it for production or despatch.</li>
<li>If Finance confirms a payment that Sage X3 doesn't show yet, press <b>✓ Mark paid</b> and add a note, such as
"paid by card, 14 Dec". Your name and the time are recorded. <b>Undo paid</b> takes the mark off.</li></ol>
<div class="tw"><table><tr><th>Status</th><th>What it means</th></tr>
<tr><td>Awaiting payment</td><td>Nothing received yet.</td></tr>
<tr><td>Part paid</td><td>Some money is in; <b>Still to pay</b> shows the rest.</td></tr>
<tr><td>Paid - release</td><td>Paid in full, or marked paid: release the order.</td></tr>
<tr><td>No value - check the price</td><td>The order adds up to nothing, so there's nothing to pay: check its
prices.</td></tr>
<tr><td>Released</td><td>Everything on the order has been delivered.</td></tr>
<tr><td>Invoiced</td><td>Everything on the order has been invoiced.</td></tr></table></div>
<ul><li>Money received is the customer's receipts in Sage X3 that aren't yet allocated to an invoice. It's shared
across that customer's open pro formas, oldest order first, in the order's currency.</li>
<li><b>✎ Note</b> leaves a note everyone sees. <b>Not a pro forma</b> takes an order off the list.</li>
<li>The filter shows the orders still open by default; pick a status, or <b>all</b>, to see the rest.</li></ul>"""),
    ("Multi-site order, step by step", """<ol><li>Open <b>🏬 Multi-site order</b> and press <b>⬇ Template</b>. At the
top: the customer's Sage X3 code, their PO and the required date. Below, a row per store and product: <b>Store</b>
(the store's delivery address code in Sage X3), <b>Product</b>, <b>Quantity</b>, and optionally <b>Price</b> and a
line's own <b>Required date</b>. Or use the second sheet: a column per product code, with the quantities under it.
Paste in the customer's store list.</li>
<li>Press <b>📄 Choose the store list</b>, then <b>Check the list</b>. Each line shows the Sage X3 address it
found (code, name, postcode) and ✓, or why it can't go.</li>
<li>When all the lines check out, type the customer PO and press <b>Create the order in Sage X3</b>. The Sage X3
order number appears, and the order is listed under <b>Orders made here</b>, with your name.</li></ol>
<div class="tw"><table><tr><th>Checked</th><th>Why it stops</th></tr>
<tr><td>Customer</td><td>Not in Sage X3.</td></tr>
<tr><td>Customer PO</td><td>Missing, or already on an order for this customer (so nothing is ordered twice).</td></tr>
<tr><td>Store</td><td>Not one of the customer's delivery addresses, or matches more than one. A store number
finds its address with or without leading zeros (345 = 0345); else the store name is tried.</td></tr>
<tr><td>Product</td><td>Not in Sage X3, or not active.</td></tr>
<tr><td>Quantity, price, dates</td><td>Not more than 0; not a price; a date that has passed; the same store and
product twice.</td></tr></table></div>
<ul><li><b>⟳ Read Sage X3 now</b> reads the customers, their delivery addresses, the products and the orders
again: press it after an address or product is added in Sage X3.</li>
<li>Without a price, Sage X3 prices the line from its price list.</li>
<li>Creating is switched on for <b>SDI Mig (test)</b> first. In We are SDI you can check lists until it's switched
on there.</li>
<li>For the big supermarket account, the store's address code becomes its store number once the renumbered
addresses are loaded (SCRUM-369). Until then, use the address code Sage X3 shows.</li></ul>"""),
    ("Invoice emails, step by step", """<ol><li>In Sage X3, print the day's invoices and save each PDF with its
invoice number in the file name (e.g. <code>SIN-S01A000123.pdf</code>).</li>
<li>Open <b>✉ Invoice emails</b> and press <b>📄 Add invoice PDFs</b>. Each PDF is matched to its Sage X3 invoice by
that number and grouped by customer, with the date, the customer's reference and the amount from Sage X3. A PDF it
can't place is listed with what to do (rename it, or <b>⟳ Read invoices now</b> if the invoice is new).</li>
<li>The first time, type the customer's invoice email address(es) and press <b>Save address</b>; it's kept for next
time.</li>
<li>Press <b>Send</b> for one customer, or <b>Send all ready</b>, and type the number of customers to confirm. Each
customer gets <b>one email</b> with all their invoices attached and a short covering note listing them. Every send is
in <b>Emails sent</b>, and the PDFs move out of the list.</li></ol>
<ul><li><b>Test mode</b> (until it's switched on for customers): every email goes to your own @wearesdi.com address,
marked TEST and saying which address it would have gone to. Nothing reaches a customer, and the PDFs stay in the list.</li>
<li>An invoice that was emailed before says so, with when and to whom, if its PDF is dropped in again.</li>
<li><b>View</b> opens a PDF; <b>Remove</b> takes it off the list (it's kept on the server, not deleted).</li>
<li>The PDFs are Sage X3's own: nothing on them is changed.</li></ul>"""),
    ("Book of work", """<p>The list comes straight from the Tracker, so it's always as current as the Tracker, which is
kept in step with Jira. Open items come first, newest change first. Filter <b>still open</b>, <b>all</b>, <b>with
Marc / Acuity</b> or <b>with SDI</b>. Click an item's number to open it in the Tracker, where you can add a note or
change its status.</p>"""),
    ("The morning email", """<p>At 7:45 on weekdays the team gets the same picture by email: late lines, this week's
lines not yet delivered, what's ready to ship, delivered but not invoiced (including the Access list), pro formas
paid and ready to release, pro formas still waiting for payment, and lines to put right.</p>"""),
    ("Still to come", """<div class="tw"><table><tr><th>What</th><th>For</th><th>Needs</th></tr>
<tr><td>Invoice emails to customers (test mode until then)</td><td>CSQ-37</td><td>A reply-to address for customers'
replies, set on the server, and a test run in SDI Mig</td></tr>
<tr><td>Orders on hold, on the screen and in the morning email</td><td>The 10 Dec list</td><td>Sage X3's hold status,
which the portal can read</td></tr>
<tr><td>Prototype order template</td><td>CSQ-30, 31</td><td>An agreed layout for prototype orders</td></tr>
<tr><td>Pallets and box sizes on commercial invoices</td><td>CSQ-32</td><td>Kept in the portal until Sage X3 has a
field</td></tr>
<tr><td>Multi-site orders in We are SDI</td><td>CSQ-41</td><td>A real store list tried in SDI Mig first</td></tr>
<tr><td>How-to guides for each Sage X3 process</td><td>Selina's "documented processes"</td><td>Marc's answers to the
how-to list (global allocation, back-to-back orders, reversing a delivery note and the rest)</td></tr>
</table></div>"""),
    ("Good to know", """<ul><li><b>Made / bought</b>: made in-house or bought out, from the part's category; <i>Service</i> for carriage,
delivery, installation, design and artwork codes.</li>
<li>Nothing on this screen changes Sage X3. The paid marks and notes on pro formas are kept by SDI
Intelligence.</li>
<li>Being built now: the invoice mailer.</li></ul>"""),
])

if __name__ == "__main__":
    for name, text in (("Reconciliation_how_to.html", RECON), ("Customer_Services_how_to.html", CS)):
        (HERE / name).write_text(text, encoding="utf-8")
        print(HERE / name)
