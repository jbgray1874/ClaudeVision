"""Makes SDI_Purchase_Stock_Invoice_Match_how_to.html: the user guide to SDI Purchase Stock Invoice Match Sage X3
(9 Dec 2026, SCRUM-384 / INT-X3-07) - the screen that replaces Capture and Access's Purchase Invoice
Register. Screenshots built in, taken on a test copy with a made-up supplier and made-up invoices.

James, 9 Dec: "We also need the user guide button and architecture button as usual."

    python make_purchase_invoice_match_guide.py <folder with a1-a4 (Access, supplier details blanked), p1_ready_pick.png, p2_results.png, p3_detail.png, p4_work.png, p5_ready_auto.png, p6_test.png, p8_control.png, p7_matched.png> <out.html>
"""
import sys
from pathlib import Path

from guide_common import fig, page

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])

BODY = f"""
<style>b,code{{overflow-wrap:anywhere}}code{{white-space:normal}}</style>
<section class="card"><h2>What it replaces - the Capture process today, in Access</h2>
<p style="margin:0 0 8px">This screen replaces <b>Capture</b> and Access's <b>Purchase Invoice Register</b> with the same process
on <b>Sage X3</b>. Farhana's notes ("Capture Process for AI Team", 14 October) describe how it works today; her screenshots
are below with the supplier's details blanked out. The example is one purchase order, one delivery and one invoice: PO
<b>5029998</b> for one <b>BOX06</b> carton at <b>51.57</b>, from supplier <b>CUT02</b>.</p>
<ol>
<li><b>The purchase order</b> is raised by Purchasing and sent to the supplier. In Access each PO line shows what was
<b>ordered</b>, <b>delivered</b>, <b>accepted</b>, <b>invoiced</b>, <b>rejected</b> and <b>outstanding</b>.</li></ol>
{fig(D, "a1_access_po.png", "Access: the purchase order 5029998 - one line, BOX06, 1 ordered at 51.57; delivered and accepted 1, invoiced 0. (Supplier name and buyer blanked.)", "Access purchase order screen")}
<ol start="2">
<li><b>The goods arrive</b> and Goods In (Sam James) <b>books them in</b> against the PO. Each delivery is its own record
with a <b>voucher</b> number (here 2610010010) and the <b>supplier's delivery note</b> number (23709).</li>
<li><b>The invoice arrives</b>: the supplier emails a PDF to the Accounts inbox or to Capture.</li>
<li><b>Capture reads the PDF</b>: supplier name and number, invoice or credit, invoice number and date, the PO number,
currency, VAT rate and value, net and gross, and each line - order number, order line, part, description, quantity, unit
price, discount. Lines with no value (sizes, fittings) are left out.</li></ol>
{fig(D, "a2_capture.png", "Capture: the invoice PDF on the left, what Capture read on the right (supplier, invoice number 39766, date, order 5029998, GBP, VAT, net 51.57, gross 61.88) and the line underneath (5029998 / line 10 / BOX06 / 1 / 51.57). (Supplier details blanked.)", "Capture reading an invoice")}
<ol start="5">
<li><b>Capture matches each line to the delivery</b> booked in for it - what's <b>awaiting invoice</b> on that delivery, at
the PO's unit price and quantity. If every line matches, it goes through on its own; if not, it waits for someone to do it
by hand.</li>
<li><b>Access makes the purchase invoice, on hold</b> (status <b>H</b>): each line linked to its delivery (the voucher)
and the supplier's delivery note, with the control value, the due date from the supplier's terms and the period. Finance
releases and posts it - the hope is to automate this part.</li></ol>
{fig(D, "a3_access_invoice.png", "Access: the purchase invoice from Capture, status H (hold). The line: BOX06, awaiting invoice now 0, this invoice 1 at 51.57, order 5029998, voucher 2610010010, the supplier's delivery note 23709. (Supplier name and phone blanked.)", "Access purchase invoice on hold")}
<ol start="7">
<li><b>Posted</b>: the invoice is in the supplier ledger, ready to pay when it falls due, with its nominal (analysis) code
(135000), the delivery reference and the PDF saved with it.</li></ol>
{fig(D, "a4_access_ledger.png", "Access: the supplier ledger - invoice 39766, order 5029998, net 51.57, VAT 10.31, gross 61.88; underneath, analysis code 135000, BOX06 and the delivery reference 23709.", "Access supplier ledger")}
<p class="muted" style="margin:8px 0 0">So Capture's match is a <b>three-way match</b>: the <b>invoice</b> (paper - a PDF
from the supplier) against the <b>purchase order</b> (what SDI agreed to buy, at what price) and the <b>delivery</b> (what
Goods In booked in - the system's record of the goods and the supplier's paper delivery note). An invoice is paid only for
goods that have arrived and haven't been invoiced already, at the price agreed.</p></section>

<section class="card"><h2>The same process on Sage X3 - step by step</h2>
<p style="margin:0 0 8px">On 4 January Sage X3 replaces Access. The screen matches against <b>Sage X3</b>
and the supplier's PDF; goods received in Access before go-live are the one exception (see <b>Reconciling Access and Sage X3 at
go-live</b>). Each step, today and on Sage X3, and where this screen is:</p>
<div style="overflow-x:auto"><table style="min-width:680px"><tr><th>Step</th><th>Today (Access and Capture)</th><th>On Sage X3</th><th>This screen</th></tr>
<tr><td>1. Purchase order</td><td>Access PO: ordered, delivered, accepted, invoiced, rejected, outstanding</td><td>Sage X3 purchase order (POH-...)</td><td>✓ Reads every PO line: supplier, part, quantity ordered, received and invoiced, net price, currency</td></tr>
<tr><td>2. Goods booked in</td><td>Each delivery booked in: a voucher, with the supplier's delivery note</td><td>Sage X3 <b>purchase receipt</b> (PTH-...): one per delivery, the supplier's delivery note on it</td><td>✓ Reads every receipt line: what was booked in, returned, rejected and <b>already invoiced</b>, and the delivery note</td></tr>
<tr><td>3. The invoice arrives</td><td>PDF to the Accounts inbox or Capture</td><td>The same</td><td>✓ From the PL Invoices folder, or uploaded</td></tr>
<tr><td>4. Read the invoice</td><td>Capture reads the header and the lines</td><td>-</td><td>✓ Claude reads the same, and the delivery note number</td></tr>
<tr><td>5. Match each line</td><td>To the delivery's quantity awaiting invoice, at the PO's price</td><td>Invoice line → PO line → receipt line(s) awaiting invoice</td><td>✓ <b>Done</b>: each line to its PO line and to the receipts awaiting invoice (oldest first, or the one whose delivery note is on the invoice); the price; not already in Sage X3</td></tr>
<tr><td>6. Invoice on hold</td><td>Access makes it, status H, linked to the deliveries</td><td>A Sage X3 <b>purchase invoice</b>, its lines against the receipt lines, not posted, waiting for Finance</td><td>✓ <b>Built</b>: on a Matched invoice, <b>Create in Sage X3</b> makes it - not posted, each line against its receipt line - in SDI Mig or We are SDI</td></tr>
<tr><td>7. Released and posted</td><td>Finance approves and posts (hope: automate)</td><td>Posted in Sage X3</td><td>Not yet</td></tr>
<tr><td>8. In the ledger</td><td>Supplier ledger, nominal code, PDF attached</td><td>Sage X3 supplier account; the nominal from the product's purchase account</td><td>Not yet</td></tr>
</table></div>
<p class="muted" style="margin:8px 0 0">The orders and the invoices are days apart: a PO is raised, the goods come in
days or weeks later, and the invoice after that. The screen matches whatever is in Sage X3 at the moment you look - so an
invoice that says "not booked in yet" today goes green once Goods In books the delivery.</p></section>

<section class="card"><h2>Access → Sage X3: what each thing becomes</h2>
<div style="overflow-x:auto"><table style="min-width:680px"><tr><th>In Access / Capture</th><th>In Sage X3</th><th>Where the screen reads it</th><th>Who fills it in</th></tr>
<tr><td>PO number 5029998</td><td>A new number, POH-...; the Access number is kept only in the legacy-number register</td><td>Sage X3 purchase order lines; the register on the server</td><td>Purchasing; the register is built at each load</td></tr>
<tr><td>PO line: ordered / delivered / invoiced</td><td>PO line: quantity ordered / received / invoiced; gross and net price</td><td>Purchase order line</td><td>Purchasing; Sage X3 updates received and invoiced</td></tr>
<tr><td>Delivery booked in (voucher 2610010010)</td><td>Purchase receipt PTH-... and its lines</td><td>Purchase receipt lines</td><td>Goods In</td></tr>
<tr><td>The supplier's delivery note 23709</td><td>The receipt's <b>supplier's delivery note</b> (packing slip) field</td><td>Purchase receipt</td><td><b>Goods In must type it</b> when booking in - it's what ties the invoice to the delivery</td></tr>
<tr><td>Awaiting invoice</td><td>Receipt line: booked in, less returned, rejected and already invoiced</td><td>Purchase receipt lines</td><td>Sage X3 keeps it as invoices are entered</td></tr>
<tr><td>Capture's reading of the PDF</td><td>-</td><td>Claude</td><td>Automatic</td></tr>
<tr><td>Purchase invoice, status H</td><td>Purchase invoice not yet posted (and Sage X3's own match status against the receipts)</td><td>Purchase invoices - and "already in Sage X3"</td><td>This screen, once step 6 is built; Finance today</td></tr>
<tr><td>Supplier invoice number (Supplier's reference 39766)</td><td>The supplier's document number on the Sage X3 invoice</td><td>Purchase invoices and supplier invoices</td><td>Whoever enters the invoice</td></tr>
<tr><td>Supplier ledger, analysis code 135000, PDF</td><td>Supplier account; the nominal from the product's accounting code; the PDF attached</td><td>Not read</td><td>Sage X3 on posting</td></tr>
</table></div></section>

<section class="card"><h2>In Sage X3 itself</h2><ul>
<li><b>Purchasing &gt; Receipts</b>: Goods In books each delivery against the PO, typing the supplier's delivery note in
<b>Packing Slip</b>. Each receipt line shows how much of it is invoiced - what the screen reads as "awaiting invoice".</li>
<li><b>Purchasing &gt; Invoices</b>: the purchase invoices - the ones the screen creates (not posted), and the ones entered by
hand (a Check you've resolved, No PO, credit notes). Finance checks and posts them here.</li>
<li><b>Purchasing &gt; Enquiries &gt; Invoices / Receipts</b> list them. On the screen, each receipt and each created invoice has
an <b>open in Sage X3</b> link straight to the record (Sage X3's own link for it, read through its API).</li></ul>
{fig(D, "x1_receipt.png", "Sage X3 (SDI Mig): Purchasing > Receipts. 1: the supplier's delivery note; 2: each line against its PO line; 3: how much of it is invoiced - what the screen reads; 4: Sage X3's own match.", "Sage X3 purchase receipt screen")}
{fig(D, "x2_menu.png", "Sage X3: the Purchasing menu - Receipts, Invoices, and Enquiries > Invoices / Receipts.", "Sage X3 Purchasing menu")}</section>

<section class="card"><h2>Reconciling Access and Sage X3 at go-live</h2>
<p style="margin:0 0 8px">For a few weeks after 4 January, invoices will arrive for orders and deliveries that started in
Access. What Sage X3 holds for them depends on what the go-live load moved across:</p>
<div style="overflow-x:auto"><table style="min-width:680px"><tr><th>The invoice is for...</th><th>What Sage X3 holds</th><th>What the screen shows</th><th>What Finance does</th></tr>
<tr><td>Goods booked in on Sage X3 (from 4 January) - against a new PO or a PO moved across</td><td>The PO and the receipt</td><td><b>Matched</b>, or Check with the reason</td><td>The normal process</td></tr>
<tr><td>An open Access PO quoted by its old number (5xxxxxx)</td><td>The PO under its new POH-... number</td><td>Found through the list of old and new numbers: our own (the <b>legacy-number register</b>) until Acuity's mapping templates arrive</td><td>Nothing different; if a note says it's one of several possible orders, check it's the right one</td></tr>
<tr><td>Goods booked in on Access <b>before</b> go-live, invoiced after</td><td>No receipt: the load moved across only what was <b>still to receive</b> on each open PO line; a PO line fully received in Access isn't there at all</td><td><b>Matched - in Access</b>: matched against a final, read-only copy of Access's orders and delivery notes, taken when Access stops. Each quantity is used once. A Check if it could be for either system's delivery, or covers both</td><td>Open it to see what to enter, enter it by hand against the <b>received-not-invoiced accrual</b> taken at go-live, then mark it Done. How Sage X3 posts these is to agree with Finance and Acuity</td></tr>
<tr><td>An invoice already entered in Access (an open item moved to the Sage X3 supplier ledger)</td><td>The supplier invoice, with the supplier's number</td><td>Check: "<b>already entered in Access before go-live</b>", or "already in Sage X3"</td><td>Nothing - it's marked Done by itself, unless the totals differ</td></tr></table></div>
<p style="margin:10px 0 0"><b>Does it change the data mapping?</b> Not for the match itself: suppliers keep their codes (CUT02),
parts keep their codes (BOX06), and each PO line moved across carries its price. What the load files show:</p><ul>
<li><b>Deliveries received before go-live but not invoiced</b> have no receipt in Sage X3: the PO load carries only
ordered less delivered less rejected, a fully delivered line isn't loaded, and no receipts are loaded. Loading them as receipts
would add their stock a second time (the stock load already counts it). So their invoices are matched against
Access's final copy and entered by hand against the received-not-invoiced accrual - how is to agree with Finance and Acuity.</li>
<li><b>An order part-delivered at go-live is in both systems:</b> the delivered part stays in Access and the rest moves to Sage X3.
One invoice covering both parts is a Check, for Finance to enter by hand.</li>
<li><b>Discounts:</b> Access's PO lines hold a unit price and no line discount, and the PO load carries that price
(gross price = net price in Sage X3). So an invoice should match the PO price as it does today; the screen still compares with
the net price in case a discount is added to a PO in Sage X3.</li>
<li><b>Supplier VAT numbers:</b> Access holds real VAT numbers for only 78 of its 1,259 suppliers, and about 427 of the GB
numbers in it are made up (Finance is to replace them). So the screen mostly knows the supplier from the <b>PO</b>, and checks
the name and VAT number printed on the invoice where it can.</li></ul></section>

<section class="card"><h2>Exactly what is matched - and where each piece comes from</h2>
<div style="overflow-x:auto"><table style="min-width:680px"><tr><th>What</th><th>Paper or system</th><th>Where it lives</th><th>How the screen gets it</th><th>What the screen uses</th></tr>
<tr><td><b>The supplier's invoice</b></td><td>Paper: a PDF the supplier emails (sometimes a scan)</td><td>The PL Invoices folder, <b>\\\\sdi-dc01\\shareddata$\\Shared\\Finance\\Purchase Ledger\\PL Invoices</b>; or uploaded on the screen</td><td>Claude reads each PDF once; the reading is kept on the server</td><td>Supplier name, VAT number, invoice number and date, PO number(s), delivery note number(s), currency, net, VAT, gross, and every line: SDI part code, supplier's code, description, quantity, unit price, discount, line value</td></tr>
<tr><td><b>The purchase order</b></td><td>System</td><td>Sage X3 - the environment chosen (SDI Mig or We are SDI)</td><td>Read-only, kept current every 5 minutes</td><td>PO number, line, supplier, part, quantity ordered / received / invoiced, net and gross price, currency, closed or not</td></tr>
<tr><td><b>The delivery</b> (the receipt)</td><td>System, from the supplier's paper delivery note</td><td>Sage X3 purchase receipts - one per delivery Goods In books in</td><td>Read-only: in full once a day, kept current every 5 minutes</td><td>Each receipt line: PO line, part, booked in, returned, rejected, <b>already invoiced</b>, price; the receipt's date and the <b>supplier's delivery note</b></td></tr>
<tr><td><b>Invoices already in Sage X3</b></td><td>System</td><td>Sage X3 purchase invoices and supplier invoices</td><td>Read-only, as the receipts</td><td>The supplier and the supplier's invoice number</td></tr>
<tr><td><b>The supplier</b></td><td>System</td><td>Sage X3's supplier record</td><td>Read-only</td><td>Supplier code, name and VAT numbers</td></tr>
<tr><td><b>The product</b></td><td>System</td><td>Sage X3's product record</td><td>Read-only</td><td>Its descriptions - to pair an invoice line with a PO line by its words</td></tr>
<tr><td><b>Old Access PO number → Sage X3 PO</b></td><td>A list on the server</td><td>The legacy-number register (built after each load)</td><td>Read when the screen looks</td><td>The Sage X3 PO for a PO number the supplier still quotes from Access</td></tr>
</table></div>
<h3>What is compared, line by line</h3><ol>
<li>The <b>PO number</b> on the invoice → the Sage X3 PO (its own number, or the Access number through the register).</li>
<li>The <b>supplier</b> on the invoice (VAT number, else name) → the PO's supplier.</li>
<li>Each <b>invoice line</b> → one PO line, by SDI part code, description and unit price. A line whose SDI part code isn't
the PO line's is flagged, even at the same price.</li>
<li>The <b>unit price</b> → the PO line's <b>net</b> price, to the penny (Finance to set the tolerance). An invoice printing
the gross price less a discount is fine when the line's value comes to the net price.</li>
<li>The <b>quantity</b> → the PO line's <b>receipts awaiting invoice</b>, as Capture's "Select Delivery By Order": the oldest
delivery first - or, when the invoice quotes a delivery note that Goods In typed on a receipt, only that delivery. More
than is awaiting invoice is flagged, and says why: not booked in yet, already invoiced, or only part of it.</li>
<li>The <b>delivery note</b> on the invoice → the receipt's. A difference, or a receipt without one, is shown for a look
but doesn't stop the match (to agree with Finance).</li>
<li>The <b>currency</b> → the PO's. The <b>sums</b>: the lines add up to the net, net + VAT = gross, VAT at the rate.</li>
<li><b>Already in Sage X3</b>: the same supplier and invoice number on a Sage X3 purchase or supplier invoice. <b>Read twice</b>:
the same supplier and invoice number in two PDFs here.</li></ol>
<h3>Not yet</h3><ul>
<li><b>Posting</b> (steps 7-8) stays in Sage X3 with Finance: the portal creates the invoice not posted (step 6); Finance
checks it and posts it there.</li>
<li><b>Credit notes</b> are listed for a look, not matched. <b>Invoices with no PO</b> (services, utilities) aren't matched.</li></ul></section>

<section class="card"><h2><span class="n">1</span>Open it</h2><ol>
<li>Open <b>SDI Purchase Stock Invoice Match Sage X3</b> from the menu, or go to <b>https://sdi-app01.sdi.local:8443/#pinvmatch</b>.</li>
<li>Choose <b>We are SDI</b> at the top (SDI Mig is the migration test copy). The match is always against the
environment shown - the two never mix.</li>
<li>Look at <b>What's happening</b> at the top (below). If a setting needs attention it says so there.</li></ol>
{fig(D, "p1_ready_pick.png", "Settings and checks, and the PL Invoices folder (a test copy with a made-up supplier).", "Settings and checks and the folder list")}
</section>

<section class="card"><h2>What's happening - the control panel</h2>
{fig(D, "p8_control.png", "What's happening: the five steps, the next PDFs to read, the last ones read and how it fits together (a test copy with made-up suppliers).", "The control panel at the top of the screen")}
<p style="margin:0 0 8px">The first thing on the screen (16 Dec, James: "a control panel within the screen to show what is being worked on (reading, then to match, etc. and what is next)"). It updates itself every 30 seconds. Five steps, left to right - one flow, each invoice going through them in turn:</p><ol>
<li><b>Saved by Finance</b> - how many supplier invoice PDFs were saved in PL Invoices (every month folder) in the last 14 days. Saving the PDF there is all Finance do.</li>
<li><b>Reading - automatic</b> - what the reader (Claude, on the server) is doing: <b>Reading now</b> and which PDF, <b>Next run</b> at what time (every 15 minutes), <b>Day's limit reached</b> (150 a day; it carries on tomorrow), or <b>Switched off</b>. Underneath: how many PDFs are waiting.</li>
<li><b>Matched - straight away</b> - every invoice read, and how it matched: Matched, Check, No PO, Not read. Matching isn't a queue: it's worked out again every time the screen is opened (in a second or two), so a newly read invoice shows its result at once, and a Check can turn Matched by itself once Goods In books the delivery.</li>
<li><b>Finance's to-do list</b> - Farhana and Debbie's list: To do, Query, Done (section 6).</li>
<li><b>In Sage X3</b> - invoices created from the screen, not posted: Finance checks and posts them in Sage X3.</li></ol>
<p style="margin:6px 0 6px">Every count is a button: click it to list just those invoices, click it again to list them all. Underneath the steps:</p><ul>
<li><b>Next to read</b> - the PDF being read now, then the next few the reader will take, by name and when they were saved (newest first), and how many more are waiting.</li>
<li><b>Just read</b> - the last six read, with when, the supplier, the invoice number and the result. Click one to open it.</li>
<li><b>How it fits together</b> - the five steps in a sentence each.</li></ul>
<p style="margin:6px 0 0"><b>Reading and matching at the same time?</b> Yes. They are two steps one after the other for each invoice, not separate jobs: the reader works through new PDFs in the background while people work the list, and each invoice it finishes appears in the list (matched) within 30 seconds. The <b>Settings and checks</b> drawer and the <b>PL Invoices folder</b> drawer under the panel stay closed until they're needed (click the line to open one). Step 3 also has the <b>Match against Access (test)</b> / <b>Switch back to Sage X3</b> button.</p></section>

<section class="card"><h2><span class="n">2</span>Settings and checks - nine checks</h2>
<p style="margin:0 0 6px">In the <b>⚙ Settings and checks</b> drawer under the control panel - closed, with "all fine" or how many need attention beside its name. The control panel also says so when one needs attention, with a link that opens it.</p><ul>
<li><b>Claude reads the PDFs</b> - ✓ when the portal's Claude key is set up. If it's ✗, tell James. Once invoices have been read it also says how many, the tokens each took and what they have cost so far.</li>
<li><b>Auto-read</b> - whether the background reader (section 7) is <b>on</b>, <b>paused</b>, <b>stopped</b> or has hit the day's <b>cap</b>, and when it last ran. It starts as <b>not switched on</b>.</li>
<li><b>PL Invoices folder</b> - ✓ when the portal can open <b>\\\\sdi-dc01\\shareddata$\\Shared\\Finance\\Purchase Ledger\\PL Invoices</b> itself.
<b>~ the copy on the server</b> means it can't (the server isn't allowed into Finance's folder yet) and it's showing a copy
of the folder kept on the server instead - see <i>For IT and set-up</i> at the end. ✗ means neither: upload PDFs instead.</li>
<li><b>Sage X3 purchase orders</b> - the PO lines and suppliers it matches against, and the date they were read.</li>
<li><b>Sage X3 receipts (deliveries booked in)</b> - how many receipts and lines it has, with the supplier's delivery note
and what's invoiced of each. The screen reads them in full from Sage X3 once a day by itself (the first time you open it
in a day - a minute or two, press <b>⟳ Refresh</b>), and they're kept current every 5 minutes. Until they've been read
once, a line is checked against the PO line's total received instead.</li>
<li><b>Sage X3 invoices (already in Sage X3?)</b> - the purchase and supplier invoices it checks each invoice number
against.</li>
<li><b>Create in Sage X3 (step 6)</b> - whether the portal may create invoices in this environment (SDI Mig for now), and the
<b>Sage X3 invoice type</b> it uses. The screen works the type out from Sage X3 itself: Sage X3's standard invoice type
(in SDI Mig, <b>INV - Invoice</b>) - never a credit note, return or complementary type, and never the go-live load's
"Migrated AP ..." types - and says so. The drop-down lists Sage X3's types if it
ever needs changing (Save keeps your name and the time).</li>
<li><b>Quantity check</b> - normally <b>against what's been received</b>. Before go-live it can be switched to <b>TEST MODE</b>
(section 9).</li>
<li><b>Access PO numbers → Sage X3</b> - Sage X3 gives every migrated PO a new number (POH-...). Suppliers will still quote
the old Access number (5xxxxxx) for a while, so the screen looks it up in the <b>legacy-number register</b> - a list pairing
each Access order number with the number Sage X3 gave the same order when it was loaded. It's built straight after each load
into an environment: SDI Mig's is built (9 Dec); We are SDI's comes straight after the go-live load. An Access PO number that
isn't in it - because the load held that order back, or it can't be told apart from another - shows <b>No PO</b> with the
reason.</li></ul></section>

<section class="card"><h2><span class="n">3</span>Reading a PDF by hand - only when one can't wait</h2>
<p style="margin:0 0 6px">New PDFs are read automatically (section 7). The <b>📁 PL Invoices folder</b> drawer works like File Explorer (16 Dec): it opens at the top of PL Invoices; click a folder to go into it (newest first, with when each last changed), <b>⬆ ..</b> to go back up, and a PDF's name to open it beside the screen - read or not. <b>✓ read - see the match</b> opens what was read and the match. To read one straight away:</p><ol>
<li><b>From the folder:</b> click into the year / month folders, tick the PDFs (or <b>Tick the newest 10 not read</b>), then
<b>Read ticked</b>.</li>
<li><b>Or upload:</b> drop PDFs onto the upload box, or <b>choose files</b> - they're read straight away.</li>
<li><b>Claude</b> reads each PDF - supplier, VAT number, invoice number and date, PO numbers, delivery notes, currency, net,
VAT, gross and every line - whatever the supplier's layout. That takes about 10-60 seconds an invoice; two are read at a
time, and the bar shows how far it's got.</li>
<li>Each PDF is read <b>once</b> and the reading is kept on the server. The <b>match</b> to Sage X3 is worked out again every
time you look, so it follows Sage X3 as goods are received.</li></ol>
<div class="where"><b>What does the analysis?</b> <b>Claude</b>, an AI model run by Anthropic - not OCR software, and not rules or
templates that we run. It looks at each page of the PDF as an image and does the three things a person does: recognises the
text on the page (a scan should work too - to be confirmed on real scans), understands the layout (the header, the table of
lines, the totals) and works out which number is the invoice number, which is the PO and which is the VAT number. It reads by
understanding the document, so <b>nothing is set up per supplier</b>, and it is told to copy exactly and leave a field blank
rather than guess. The PDF is sent to Anthropic's service for this step. <b>Claude can misread</b> - that's why the PDF sits
beside what was read.<br><b>The matching that follows is ordinary program code, not AI:</b> exact comparisons of the PO, part
codes, prices, quantities received, supplier and totals - so the same invoice and the same Sage X3 data always give the same
answer, with every reason listed.</div></section>

<section class="card"><h2><span class="n">4</span>The results</h2>
{fig(D, "p2_results.png", "Each invoice with its result. Click a button above the list to show only those; the search box finds a supplier, invoice, PO or reason.", "The results table with the filter buttons")}
<table><tr><th>Result</th><th>Means</th></tr>
<tr><td><b>Matched</b></td><td>Every line found on the PO at the PO's price, against deliveries booked in and awaiting
invoice, the supplier agrees, the totals add up and it isn't in Sage X3 already - what Capture would process.</td></tr>
<tr><td><b>Created in Sage X3</b></td><td>Matched, and created in Sage X3 from this screen (step 6) - not posted; its Sage X3
number is shown. Finance checks and posts it in Sage X3.</td></tr>
<tr><td><b>Check</b></td><td>The PO was found, but something differs. Every reason is listed (price; not booked in yet;
already invoiced; more than awaiting invoice; carriage not on the PO; totals; already in Sage X3; read twice; credit
note...).</td></tr>
<tr><td><b>No PO</b></td><td>No Sage X3 purchase order found: no PO number on the invoice, or not in this environment's Sage
X3 data (or an Access number that isn't in the register yet).</td></tr>
<tr><td><b>Not read</b></td><td>Not an invoice (a statement, a remittance...), or it couldn't be read - the reason says
which.</td></tr></table>
<p class="muted" style="margin:6px 0 0"><b>⬇ Excel (CSV)</b> downloads the list as shown.</p></section>

<section class="card"><h2>What to do with each result - nothing is dropped</h2>
<p style="margin:0 0 8px">Every invoice read stays on the list with its result. The <b>Why</b> column and the invoice's <b>Why it
needs a look</b> box give every reason in plain words, the PDF is beside it, and the work status (To do / Query / Done, with a
note, who and when) is shared by everyone. The screen re-checks against Sage X3 every time you look, so a Check waiting on Goods
In or a corrected PO turns Matched by itself.</p>
<div style="overflow-x:auto"><table style="min-width:640px"><tr><th>On the screen</th><th>What it means</th><th>What to do</th></tr><tr><td><b>Matched</b></td><td>Every line on the PO at its price, against deliveries booked in and awaiting invoice; totals right; not in Sage X3 already</td><td>Create in Sage X3 (section 5), then post it in Sage X3</td></tr><tr><td><b>Matched - in Access</b> (from 4 January)</td><td>As Matched, but the goods were received in Access before go-live, so Sage X3 has no delivery for them. Matched to Access's final copy</td><td>Open it to see what to enter, enter it by hand in Sage X3 against the accrual, then mark it Done</td></tr><tr><td><b>Check</b>: price x on the invoice, y on the PO</td><td>The supplier charged a different price</td><td>Query the buyer or supplier. If the PO is corrected in Sage X3 it turns Matched by itself; or enter it by hand in Sage X3</td></tr><tr><td><b>Check</b>: the goods aren't booked in yet</td><td>No receipt in Sage X3 for that PO line</td><td>Ask Goods In to book the delivery (with the supplier's delivery note) - it turns Matched by itself</td></tr><tr><td><b>Check</b>: n invoiced, only m awaiting invoice</td><td>More invoiced than delivered (or part invoiced already)</td><td>Query the supplier - part delivery or over-charge</td></tr><tr><td><b>Check</b>: already invoiced (delivery note ...)</td><td>That delivery is invoiced already - likely a duplicate</td><td>Don't pay it twice: query the supplier, mark Done with a note</td></tr><tr><td><b>Check</b>: already in Sage X3</td><td>Sage X3 has an invoice from this supplier with this number (including ones entered in Access before go-live)</td><td>A copy - mark Done</td></tr><tr><td><b>Check</b>: read twice</td><td>The same invoice in two PDFs</td><td>Mark the copy Done</td></tr><tr><td><b>Check</b>: carriage isn't on the PO</td><td>A carriage / delivery charge the PO doesn't have</td><td>As Finance's carriage rule: by hand in Sage X3, or query</td></tr><tr><td><b>Check</b>: the part isn't the PO line's / matches no PO line</td><td>A different or extra item</td><td>Query the buyer</td></tr><tr><td><b>Check</b>: currency, supplier or VAT number differs</td><td>Doesn't belong with that PO as it stands</td><td>Query</td></tr><tr><td><b>Check</b>: lines don't add up / net + VAT / VAT rate</td><td>The supplier's maths, or a misread</td><td>Compare with the PDF; Read again if misread; else query the supplier</td></tr><tr><td><b>Check</b>: only partly readable</td><td>A poor scan</td><td>Read again, or enter it by hand in Sage X3</td></tr><tr><td><b>Check</b>: credit note</td><td>Credit notes aren't matched yet</td><td>Enter it by hand in Sage X3</td></tr><tr><td><b>No PO</b></td><td>No PO number, or not in Sage X3 (old Access PO not in the register; goods booked in on Access before go-live; a service bill)</td><td>Find the PO with the buyer; pre-go-live deliveries against the accrual; non-PO invoices by hand in Sage X3</td></tr><tr><td><b>Not read</b></td><td>Not an invoice (statement, remittance), or couldn't be read</td><td>Nothing for a statement or remittance - mark Done; otherwise Read again or enter by hand</td></tr><tr><td><b>Sage X3 didn't create it</b> (after Create)</td><td>Sage X3 refused - its own reason is shown</td><td>Nothing was created: act on the reason (or tell James) and press Create again, or enter by hand. Every attempt is logged</td></tr></table></div>
{fig(D, "e5_refused.png", "Sage X3 refused to create it: its own reason is shown on the invoice, and nothing was created (test copy).", "Sage X3's refusal shown on the invoice")}
{fig(D, "e3_nopo.png", "No PO: the invoice shows no PO number.", "A No PO invoice")}</section>

<section class="card"><h2><span class="n">5</span>One invoice</h2>
<p style="margin:0 0 8px">Click an invoice: the <b>PDF</b> on the left, and on the right what was read, <b>why it needs a
look</b>, every check, and each line beside the Sage X3 PO line and the <b>receipt (delivery)</b> it was matched to.
<b>↻ Read again</b> has Claude read it afresh.</p>
<p style="margin:0 0 8px"><b>Checking it yourself</b> (16 Dec): below the lines, <b>The purchase order</b> shows every line of the PO - not only the ones on this invoice, which are marked ◀ - with what was ordered, delivered and invoiced, the price, and every delivery Goods In booked against it: the booking number, the date, the <b>supplier's delivery note number</b> Goods In typed, how much came in and how much is awaiting invoice. So the PDF on the left, the PO and the deliveries are all on one screen. (The delivery note itself is paper; its number is what's recorded.) While matching against Access, all of this is Access's, and the headings say so.</p>
{fig(D, "p3_detail.png", "An invoice that needs a look: the price differs from the PO, 10 invoiced but only 6 booked in and awaiting invoice, and carriage not on the PO.", "One invoice's detail")}
<p style="margin:8px 0 8px">A <b>matched</b> invoice also shows <b>step 6</b>: the Sage X3 purchase invoice it would make, on
hold for Finance - the supplier, the supplier's invoice number and date, and each line against its receipt. It is
<b>not created</b> in Sage X3 yet; it's there so Finance can check what would go in.</p>
{fig(D, "p7_matched.png", "A matched invoice (the Access example on Sage X3): BOX06 against PO line POH-S01A000123 / 1000 and receipt PTH-S01A000077 with delivery note 23709 - and below, the Sage X3 invoice it would make. Test copy, made-up numbers.", "A matched invoice with its receipt and the proposed Sage X3 invoice")}
<h3>Creating it in Sage X3 (step 6)</h3><ol>
<li>Open a <b>Matched</b> invoice. Check the step 6 table: the supplier, their invoice number and date, and each line against
its receipt, quantity and price.</li>
<li>Press <b>Create in Sage X3 - not posted</b> and type the invoice number to confirm.</li>
<li>Sage X3 creates the purchase invoice, <b>not posted</b>, each line against its receipt line. The screen shows <b>Created in
Sage X3</b> with Sage X3's number, who created it and when, and an <b>Open it in Sage X3</b> link.</li>
<li>In Sage X3 (<b>Purchasing &gt; Invoices</b>), Finance checks it and posts it - the release and post step, as today.</li></ol>
<p style="margin:8px 0 4px"><b>Several at once</b> (14 Dec): press <b>Tick all Matched</b> above the list (or tick the ones you
want), then <b>Create ticked in Sage X3</b>. Type the number of invoices to confirm. Each is created exactly as above, with the
same checks; the screen then lists what was created, with Sage X3's numbers, and any Sage X3 refused, with its reason. Up to 25
are sent at a time; more are sent in turn. Invoices that aren't Matched, test-mode matches and ones already created are never
counted, even if ticked.</p>
{fig(D, "p13_create_ticked.png", "After Create ticked: the Matched invoice is now Created in Sage X3, and the button is back to 0. Test copy with a stand-in for Sage X3.", "The list after creating the ticked Matched invoices")}
{fig(D, "p10_create_button.png", "A matched invoice ready to create: the button, the invoice type, and what will go into Sage X3. Test copy with a stand-in for Sage X3.", "The Create in Sage X3 button")}
{fig(D, "p11_created.png", "After creating: Sage X3's number for the new purchase invoice, not posted, with who and when.", "The created banner")}
<p style="margin:8px 0 0"><b>It won't create</b> an invoice that isn't Matched, a test-mode match (no receipts behind it), one
already created here or already in Sage X3, without your name and the invoice number typed again, or before the invoice type
is chosen. Each invoice is created <b>once</b>; every attempt is logged with what was sent and Sage X3's answer. If Sage X3
refuses, its reason is shown and nothing is recorded as created.</p>
</section>

<section class="card"><h2><span class="n">6</span>Working through the list</h2>
{fig(D, "p4_work.png", "The To-do list buttons filter the list; the To-do list column shows each invoice's status and note.", "The results with work status")}
<p style="margin:8px 0 6px"><b>What it's for:</b> the match result says what the invoice is; the <b>to-do list</b> says whether someone has dealt with it - so Farhana and Debbie can see what's left, what's waiting on a supplier, and who did what, without asking each other. Each invoice is on it: <b>To do</b> (every invoice starts
here), <b>Query</b> (waiting on the supplier or a buyer) and <b>Done</b>, with a note.</p><ul>
<li><b>Done by itself</b> (15 Dec): an invoice <b>created in Sage X3</b> from this screen is marked Done, and until go-live so
is one Finance has <b>already keyed in Access</b> - shown as <b>Done · auto</b>, the reason on hover. A status set by hand always
wins: set it back to <b>To do</b> to reopen one. From go-live only created invoices are marked Done by themselves.</li>
<li><b>One invoice:</b> open it, click a status in the <b>To-do list</b> box and type a note (<b>Save note</b> keeps it).</li>
<li><b>Several:</b> tick them in the table (the top box ticks everything shown; <b>☑ Tick all Matched</b> ticks the Matched ones that can be created). Once something is ticked, a yellow bar appears under the search: <b>N ticked: On the to-do list, mark them - Mark To do / Mark Query / Mark Done</b> (these change the invoices; to only <i>see</i> a list, click To do, Query or Done above the list) · <b>Create N in Sage X3 - not posted</b> (only the ticked Matched ones) · <b>Untick all</b>. The line above it is only for finding: search every column, Clear filters, Excel, Tick all Matched, and your name.</li>
<li><b>Find any invoice</b> (15 Dec): click a button above the list or a count in the control panel (the one selected is yellow; click it again to show all) and the line under them says what you're looking at, with <b>Show all</b>. Under every column heading is a search box - supplier, Sage X3 supplier, date, PO, invoice, reason, work, PDF: type part of it; several with commas mean any of them (<i>50311, 50313</i>), <i>!text</i> means not it, and the money columns take <i>&gt;100</i>, <i>&lt;50</i> or <i>=12.50</i>. Click a heading to sort (again to reverse, a third time to stop). <b>✕ Clear filters</b> empties them.</li>
<li><b>Who and when:</b> your name is in the <b>Working as</b> box beside the search - type it once on each PC (✎ to change it). Everyone who opens the screen sees the same
statuses, with who set them and when; hover over a status to see it. Every change is also logged.</li>
<li><b>Find them:</b> the <b>To do / Query / Done</b> buttons above the list show only those; the search box also searches the notes; the Excel
download has the status, note, who and when.</li>
<li>A status is only a marker for Finance: it doesn't change how an invoice matches, and nothing goes to Sage X3. It stays when
Sage X3's data changes.</li></ul></section>

<section class="card"><h2><span class="n">7</span>Reading automatically - you choose</h2>
<p style="margin:0 0 6px">An invoice can be read when someone ticks it and presses <b>Read ticked</b>, or uploads it. The
<b>background reader</b> can also do it for the invoices that arrive, so the list is ready when Finance opens it. <b>You choose
on the screen</b> (14 Dec): the <b>Auto-read</b> box in <b>Settings and checks</b> has <b>Switch automatic reading on / off</b>, for
everyone, with who and when kept. Read ticked and Upload always work as well. The reader runs once its scheduled task is on the
server (James sets it up once). When it's on:</p><ul>
<li>Every 15 minutes the server looks at the PL Invoices folder (or its copy) and reads the <b>newest PDFs nobody has read</b>,
from the <b>last 14 days</b>: up to <b>10 a run and 150 a day</b>, one at a time. Anything already read is skipped.</li>
<li>It stops if Claude's key is refused or three reads in a row fail, and leaves a PDF Claude couldn't read after two tries
(open it and press <b>↻ Read again</b>).</li>
<li>It only <b>reads and keeps</b> the reading. The match to Sage X3 is still worked out when you open the screen.</li>
<li>The control panel's <b>Reading</b> step and <b>Next to read</b> show what it's doing and what's next; the <b>Auto-read</b>
box in Settings and checks has the switch.</li>
<li><b>The morning email</b> (14 Dec): weekdays before 8, Farhana and Debbie get the day's list from SDI Intelligence - how many
invoices are ready to create in Sage X3 (and their value), the ones to check and why, the ones with no PO, what was created
since the last email and by whom, and whether every PDF has been read - with a button straight to this screen. It only
reads: creating stays on the screen.</li>
<li><b>Cost:</b> every reading is a paid call to Claude. The Claude box in Settings and checks shows the tokens and the cost so far, so the cost of a
day's invoices is known after the first few.</li>
<li><b>Memory:</b> it's a short-lived program (about 90 MB while it runs, nothing in between), and the heavy work happens at
Anthropic, not on the server.</li>
<li>Until IT gives the server read access to Finance's folder, it can only read what has been copied to the server.</li></ul>
{fig(D, "p5_ready_auto.png", "Settings and checks once the reader is on (a test copy): it says when it last ran and how many it has read today. Before then, it says &ldquo;not switched on&rdquo;.", "Settings and checks with Auto-read on")}</section>

<section class="card"><h2>Where the readings are kept - and what Read again does</h2><ul>
<li><b>Two jobs.</b> <b>Reading</b> turns a PDF into data: Claude writes down the supplier, invoice number and date, PO numbers,
delivery notes, each line (code, description, quantity, price, value) and the totals. <b>Matching</b> compares that with Sage X3's
POs and deliveries - worked out again every time you look, so it always uses the latest rules and data.</li>
<li><b>The reading is saved on the server</b>, in <b>C:\\ProgramData\\SDI\\LiveOrders\\PurchaseInvoices\\reads</b>: one small file
per PDF, named after the PDF's fingerprint (a code worked out from its contents). Nothing is written to the PL Invoices
folder, Access or Sage X3 by reading.</li>
<li><b>Read once.</b> Before reading a PDF, the screen (and the background reader) works out its fingerprint and looks for that
file. If it's there, the PDF was read already and is skipped - even if it's saved again under another name. A PDF that's
changed has a new fingerprint, so it's read as new.</li>
<li><b>Which folders.</b> The whole PL Invoices folder and every folder in it - the month folders (Oct 2026, Nov 2026, Dec 2026
...) and the year folders. The background reader takes the PDFs <b>saved</b> in the last 14 days, wherever they are.</li>
<li><b>↻ Read again</b> (on one invoice) sends that PDF to Claude again and replaces its saved reading - for a PDF read before a
check was added (one read before 15 Dec isn't asked whether the PDF holds a second invoice), or one that looks misread.
About 20 seconds and a few pence; nothing goes to Sage X3.</li>
<li><b>Created invoices</b> are listed under the <b>Created in Sage X3</b> button with Sage X3's number and an <b>open in Sage
X3</b> link. They are made <b>not posted</b>: Finance opens each in Sage X3 (Purchasing &gt; Invoices), checks it and posts it
there as now. The screen never posts. Creating is for SDI Mig now; We are SDI from go-live.</li>
</ul></section>

<section class="card"><h2><span class="n">8</span>What it checks - and what it doesn't yet</h2><ul>
<li><b>The PO:</b> Sage X3's own number (POH-...), or the Access number through the register - only where that PO is in
this environment with the same supplier.</li>
<li><b>Each line</b> with a value: matched to a PO line by part code, unit price and description; the price must equal the
PO line's net price (to the penny for now - Finance to set the tolerance); the quantity must be covered by the
<b>receipts awaiting invoice</b> on that PO line - deliveries booked in and not yet invoiced. If the invoice shows SDI's part
code and it isn't the PO line's, the line is flagged, even at the same price - a different product is never matched.</li>
<li><b>Four rules added 15 December</b> (from the self-test against Finance's own keying):
<ul><li><b>The same PDF saved twice</b> (same supplier, invoice number and total): the first one read is the invoice; the later one is
marked <i>A copy</i> - nothing to do. The same number with a <i>different</i> total is still flagged.</li>
<li><b>Priced in a different unit</b> - per pack, per 100, per 1000: matched when the line's value equals a whole number of the
PO's units at the PO's price and the units differ by a clean factor (500 at 0.6235 = 10 at 31.18). The quantity is then checked in
the PO's units. A price rise is never taken for this.</li>
<li><b>The supplier's own part code:</b> taken as the PO line when price and quantity both agree and it can only be that line (the
only one at that price, or a near-identical code). Once an invoice relying on it is created in Sage X3, the pairing is
remembered for that supplier. A code that is another SDI part is always flagged.</li>
<li><b>Lump sums on a one-line PO</b> - an install, storage, transport legs with no part code or unit price: the lines are
added up and checked by value against what's awaiting invoice on that line. Carriage stays apart.</li></ul></li>
<li><b>One invoice per PDF:</b> Claude says when a PDF holds more than one invoice. Then it's a Check (only the first was read):
save each invoice as its own PDF, or enter them by hand. The same invoice printed twice (a copy page) is only noted.</li>
<li><b>Paired by value, 15 December</b> (from the 79 invoices Finance keyed that the screen didn't match). A line is paired by
its value only when the numbers leave one answer:
<ul><li><b>Discounts:</b> a list price with the discount taken in the line's value is compared at its net price each.</li>
<li><b>Packs:</b> 3 tins of 5 litres at the litre price is 15 litres; 500 m at 110.00 per 100 m is 1.10 a metre.</li>
<li><b>Charges with only a value</b> (a surcharge, an install, storage, carriage): paired with the PO line of that value, or a
whole number of its units (1,148.58 = 709 x 1.62).</li>
<li><b>Sizes on their own lines:</b> lines at one price that add up to exactly one PO line's quantity are that line.</li>
<li><b>One line for several PO lines:</b> when only one set of PO lines adds up to its value (and quantity), it is split across
them in Sage X3.</li>
<li><b>Priced in parts</b> (a light box and its graphic) against one PO line, and <b>the one line left</b> on the invoice and
the PO with the same quantity.</li>
<li><b>SDI's drawing number on the invoice</b> is accepted when the supplier's code is the PO line's part, or the part's
description names the drawing.</li>
<li><b>Carriage in the net total but not read as a line</b>, and <b>a net total misread</b> (when the lines and VAT make the
gross, the lines stand).</li>
<li><b>A price below the PO's</b> is taken, with a note, when the line is certainly the PO line (its part code, the only line
left, or within 2%) - Sage X3 books the invoice's price. A dearer price is always a Check. <i>For Finance to confirm.</i></li>
</ul></li>
<li><b>Lines with no value</b> (sizes, fittings, notes) are ignored, as Capture does. <b>Carriage</b> that isn't on the PO
is flagged.</li>
<li><b>The supplier:</b> the PO's, against the invoice's VAT number (or name). <b>Totals:</b> the lines add up to the net,
net + VAT = gross, VAT at the rate. <b>Duplicates:</b> the same supplier and invoice number read twice.</li>
<li><b>Quantity:</b> no more than is <b>awaiting invoice</b> on the receipts - or, in test mode before go-live, when a PO
line has no receipt in Sage X3, no more than the PO line's quantity.</li>
<li><b>Already invoiced / already in Sage X3:</b> a receipt's invoiced quantity is taken off what's awaiting; an invoice
number already on a Sage X3 purchase or supplier invoice from the same supplier is flagged.</li>
<li><b>Not yet:</b> credit notes are listed for a look, not matched; invoices with no PO (services, utilities) aren't
matched; nothing is created or posted in Sage X3.</li></ul></section>

<section class="card"><h2><span class="n">9</span>Testing it</h2>
<div class="where" style="margin-bottom:10px"><b>The best test: book some deliveries in SDI Mig.</b> Pick a few recent
invoices whose POs are in SDI Mig. Ask Goods In to book those deliveries in <b>SDI Mig</b> as Sage X3 receipts against the
POs, typing the <b>supplier's delivery note number</b>. Then read the invoices with test mode <b>off</b>: this tests the
whole Sage X3 process - PO, receipt, invoice, awaiting invoice, delivery note - exactly as it will run from 4 January.
SDI Mig is the test copy, so nothing real changes.</div>
<div class="where"><b>Otherwise, before go-live, switch TEST MODE on.</b> Until 4 January, goods are still booked in on Access, and the
purchase orders moved into Sage X3 carry only what was left to receive, with <b>no receipts</b>. So even when the screen finds
the PO and every price is right, the quantity check fails ("the goods aren't booked in yet") and nothing can show
<b>Matched</b>. In Settings and checks, <b>switch test mode on</b> for the environment you're testing: for a PO line with no
receipt, the invoiced quantity is then compared with the <b>PO line's quantity</b> instead (a PO line that has receipts
is still checked against them). While it's on there's an amber banner, a match shows as <b>Matched · TEST</b>, and the Excel
download says which quantity was checked. It applies to everyone using that environment, records who switched it on, and
<b>stops by itself on 4 January</b> (go-live) even if it's left on. <b>Switch test mode off</b> puts it back.</div>
{fig(D, "p6_test.png", "Test mode on: the banner, and a match shown as Matched · TEST (a test copy with a made-up supplier).", "The results in test mode")}
<div class="where"><b>Try the go-live way (trial).</b> In Settings and checks, <b>Try it on</b> matches each invoice to Sage X3 first, then to goods received in Access, from a trial copy of Access on the server. It is for one environment, and everyone using it sees it until it's switched off.</div>
<div class="where"><b>Or match against Access itself (test).</b> Until the go-live load carries the Access order number, most
invoices quote an Access PO that Sage X3 can't be led to, so they show <b>No PO</b>. To test the reading and the matching on real
invoices now, press <b>Match against Access (test)</b> in Settings and checks. Each invoice is then matched to <b>Access's own purchase
order</b> and the <b>deliveries Goods In booked in Access</b>: the PO number as the supplier printed it, the part, the price, and each
delivery with the supplier's delivery note - so an invoice naming a delivery note is checked against that delivery, and a part
delivery against what actually came in. It behaves as Sage X3 will: a delivery waits only for what Access hasn't invoiced yet, so
a delivery with no invoice yet just waits, and an invoice for goods not yet booked in, or for a delivery already invoiced, is
<b>Check</b>. The one exception: an invoice Finance has already keyed in Access counts in what Access has invoiced, so for that
invoice its own delivery is counted back - the one it names by delivery note, else the newest - and the line says so. Access's PO lines and deliveries for the last 18 months are copied to files on the server when you switch it on,
and kept up to date - within 5 minutes while anyone has the screen open, and at once with <b>↻ Refresh from Access now</b> in Settings and checks; nothing in Access is changed. A match made this way is <b>Matched · TEST</b> and <b>can't be created in
Sage X3</b>. An amber banner shows while it's on, the Excel download says the quantity was checked against Access, and
<b>Switch Access matching off</b> puts the screen back on Sage X3's purchase orders.</div>
<ol>
<li>Read 10-20 recent invoices from a mix of suppliers (big and small, UK and overseas, a scan or two).</li>
<li>For each, open it and compare what was read with the PDF: supplier, invoice number, date, PO, totals and the lines.
Note anything read wrongly.</li>
<li>For those that found their PO: is the result what you'd expect? If it says Check, is the reason right?</li>
<li>For No PO: is the PO really not in Sage X3 (We are SDI) - or is it an Access PO waiting for the register?</li>
<li>For a matched invoice: does the <b>step 6</b> invoice it would make look right - the receipt, quantity and price you'd
have posted?</li>
<li>Mark each one you've looked at <b>Done</b> or <b>Query</b>, with a note, as you go (section 6).</li>
<li>Send James the file name, what's wrong and a screenshot - or add it to the Tracker.</li></ol></section>

<section class="card"><h2><span class="n">10</span>Questions for Farhana (the rules it needs)</h2>
<p style="margin:0 0 6px">The screen applies Capture's rules as Farhana's notes describe them. What we still need from Finance -
Farhana has been testing in Sage X3, and can ask Ethan at Acuity anything she isn't sure of:</p><ol>
<li><b>Capture's rules today:</b> must the price and quantity match exactly, or does Capture allow a difference (how much)?
The screen matches the price to the penny and never more than is awaiting invoice.</li>
<li><b>The delivery note:</b> if the invoice's delivery note isn't the one Goods In booked, should that stop the match, or
just be noted?</li>
<li><b>Goods In:</b> will they type the supplier's delivery note number on every Sage X3 receipt?</li>
<li><b>Releasing and posting:</b> who releases and posts, and are there value limits or approvals?</li>
<li><b>Goods booked in on Access before go-live</b> but invoiced after (no receipt in Sage X3): how will you post them -
against the received-not-invoiced accrual?</li>
<li><b>Carriage:</b> only when it's on the PO, or accepted on the invoice up to a limit?</li>
<li><b>Invoices with no PO</b> (services, utilities): in or out, and how they're coded.</li>
<li><b>Credit notes:</b> what they're matched to.</li>
<li><b>Foreign currency:</b> which exchange rate.</li>
<li><b>VAT:</b> reverse charge (EU), imports.</li>
<li><b>The due date:</b> the supplier's terms or the invoice's?</li>
<li><b>Volumes:</b> invoices a month, and how many match first time today.</li>
<li><b>Supplier VAT numbers:</b> about 427 in Sage X3 are made up from Access - when will Finance replace them?</li></ol></section>

<section class="card"><h2>For IT and set-up</h2><ul>
<li><b>Folder access:</b> the portal runs as the server's own account (SDI-APP01), which can read the LiveOrders share but
not Finance's folder ("Access is denied"). The fix is <b>read-only</b> access for the computer account <b>SDI-APP01$</b> to
<b>\\\\sdi-dc01\\shareddata$\\Shared\\Finance\\Purchase Ledger\\PL Invoices</b>. Nothing is ever written there.</li>
<li><b>Until then, a copy on the server:</b> from a PC that can open the folder, copy the recent invoices to
<b>C:\\ProgramData\\SDI\\LiveOrders\\PurchaseInvoices\\PL Invoices copy</b> on the server, keeping the folders - robocopy from
<b>\\\\sdi-dc01\\shareddata$\\Shared\\Finance\\Purchase Ledger\\PL Invoices</b> (the UNC path - a mapped drive letter isn't there in every window) with <code>*.pdf /S /MAXAGE:90</code>. The screen uses the copy whenever it can't open the folder itself.</li>
<li><b>Sage X3 receipts and invoices:</b> the data sets <code>po_receipt_lines</code>, <code>po_receipts</code>,
<code>purchase_invoices</code>, <code>supplier_invoices</code> (Sage X3's purchaseReceiptLine, purchaseReceipt,
purchaseInvoice and x3Finance supplierInvoice - field names as Sage X3 itself listed them with <code>x3_api.py find-fields</code>,
9 Dec) - and the suppliers. Read in full by the screen once a day per environment (<code>x3_api.py pull ... --env</code>, read-only, in the
background; its last result in <code>capture_pull.json</code>), and topped up every 5 minutes by the Sage X3 top-up. By hand:
<code>x3_api.py pull po_receipt_lines po_receipts purchase_invoices supplier_invoices --env mig</code> (or <code>uat</code>).
The PO lines also bring their own key, net price, invoiced quantity and matching tolerance.</li>
<li><b>Step 6 - creating invoices:</b> through Sage X3's API (<code>x3Purchasing.purchaseInvoice.create</code>, listed with every
field by <code>x3_load.py create-fields</code> on both environments), with Estimate &rarr; Sage X3's write connection
(<code>x3_load.json</code>) and its guard: the training site and the SDI Mig / We are SDI endpoints only, a create only (Sage X3 offers
no update for purchase invoices), no retry. In SDI Mig and We are SDI. The site sent is <code>PINV_SITE</code> (S01A). It uses the <b>same write connection as Estimate</b> (the one that saves estimates into Sage X3) - no new user or
set-up. If that connection's Sage X3 user isn't allowed to create purchase invoices, Sage X3 refuses the first create: the
screen shows Sage X3's reason, nothing is created, and the attempt is logged. Kept: <code>created.json</code> (one per invoice) and <code>created_log.jsonl</code> (every attempt, what
was sent, Sage X3's answer). Sage X3's invoice types come from <code>purchase_invoice_types</code> (<code>x3PurchasingData.purchaseInvoiceType</code>).</li>
<li><b>Uploads and readings</b> are kept in <b>C:\\ProgramData\\SDI\\LiveOrders\\PurchaseInvoices</b> on the server
(<code>uploads</code>, <code>reads</code>) - never in git or email.</li>
<li><b>The register:</b> <code>legacy_numbers.py build --run &lt;the run loaded&gt; --env mig|uat</code> pairs each Access PO with the
Sage X3 PO the load made (supplier, order date, lines, quantity), leaving out the lines the load held back; orders held back
whole are listed as never in Sage X3. Built straight after each load into an environment. The screen reads <code>C:\\ProgramData\\SDI\\legacy_numbers\\legacy_numbers.csv</code> (or <code>legacy_numbers_uat.csv</code> /
<code>_mig.csv</code> for one environment).</li>
<li><b>The background reader (off):</b> <code>x3_invoice_match.py auto</code>, run by a scheduled task every 15 minutes. It does nothing until
the task is created - James says when. It takes the key from the portal's <code>.env</code>, as the service does. Check first, calling Claude for nothing:
<code>--dry-run</code> says what it would read. <b>Pause</b> it any time with an empty file called <code>_auto_off</code> in
<b>C:\\ProgramData\\SDI\\LiveOrders\\PurchaseInvoices</b>; delete the file to carry on. Its status, day count and log are in
the same folder (<code>auto_status.json</code>, <code>auto_state.json</code>, <code>auto.log</code>); the tokens used so far in <code>usage.json</code>; the work
status in <code>marks.json</code> and <code>marks_log.jsonl</code>.</li>
<li><b>Test mode</b> is kept in <code>settings.json</code> in the same folder, every change logged in
<code>settings_log.jsonl</code>; it stops working on <code>PINV_TEST_UNTIL</code> (2027-01-04, go-live).</li>
<li><b>Tests:</b> <code>python C:\\SDI_X3\\repo\\sagex3\\production\\live_orders\\test_x3_invoice_match.py</code> checks every
matching rule (including each receipt, the delivery note, already invoiced and already in Sage X3), step 6 (what is
sent, every refusal, Sage X3 refusing, the log - with a stand-in for Sage X3), the register, the test switch, the work status
and the background reader on made-up invoices - no Claude
key, no network, nothing in Sage X3 touched. It ends "ALL PASS".</li>
<li><b>Settings</b> (portal .env, all optional): <code>PINV_FOLDER</code>, <code>PINV_MODEL</code>,
<code>PINV_PRICE_TOL</code>, <code>PINV_WORK</code>, <code>PINV_TEST_UNTIL</code>; for the reader <code>PINV_AUTO_DAYS</code> (14), <code>PINV_AUTO_MAX_RUN</code> (10),
<code>PINV_AUTO_MAX_DAY</code> (150). The 🏗 Architecture button shows how it's built.</li></ul></section>
"""

OUT.write_text(page("SDI Purchase Stock Invoice Match Sage X3 - how to", "SDI Purchase Stock Invoice Match Sage X3",
                    "How to use the screen that reads supplier invoices, matches them to Sage X3 and creates the purchase invoices in Sage X3 - replacing Capture",
                    BODY, "SDI Intelligence · SDI Purchase Stock Invoice Match Sage X3"), encoding="utf-8")
print(OUT)
