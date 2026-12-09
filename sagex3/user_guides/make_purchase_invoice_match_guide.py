"""Makes SDI_Purchase_Stock_Invoice_Match_how_to.html: the user guide to SDI Purchase Stock Invoice Match Sage X3
(9 Dec 2026, SCRUM-384 / INT-X3-07) - the provisional screen that replaces Capture and Access's Purchase Invoice
Register. Screenshots built in, taken on a test copy with a made-up supplier and made-up invoices.

James, 9 Dec: "We also need the user guide button and architecture button as usual."

    python make_purchase_invoice_match_guide.py <folder with p1_ready_pick.png, p2_results.png, p3_detail.png, p4_work.png, p5_ready_auto.png, p6_test.png> <out.html>
"""
import sys
from pathlib import Path

from guide_common import fig, page

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])

BODY = f"""
<style>b,code{{overflow-wrap:anywhere}}code{{white-space:normal}}</style>
<section class="card"><h2>What it's for - Farhana's Capture process, step by step</h2>
<p style="margin:0 0 8px">The aim is to replace Capture and Access's Purchase Invoice Register with the same process on Sage X3
(Farhana's notes, "Capture Process for AI Team"). Each step, today and on Sage X3, and where this screen is:</p>
<div style="overflow-x:auto"><table style="min-width:680px"><tr><th>Step</th><th>Today (Access and Capture)</th><th>On Sage X3</th><th>This screen now</th></tr>
<tr><td>1. Purchase order</td><td>Raised in Access and sent to the supplier. Each line shows ordered, delivered, accepted, <b>invoiced</b>, rejected, outstanding</td><td>Sage X3 purchase order</td><td>✓ Reads the PO lines: ordered, received, price, currency, supplier</td></tr>
<tr><td>2. Goods booked in</td><td>Goods In books each delivery against the PO: each its own receipt (a voucher), with the supplier's delivery note number</td><td>Sage X3 purchase receipt</td><td>Part: only the <b>total</b> booked in on the PO line - not each receipt, not the delivery note</td></tr>
<tr><td>3. The invoice arrives</td><td>The supplier emails a PDF to the Accounts inbox or to Capture</td><td>The same</td><td>✓ From the PL Invoices folder, or uploaded (the inbox isn't connected)</td></tr>
<tr><td>4. Read the invoice</td><td>Capture: supplier and supplier number, invoice or credit, invoice number and date, PO number, currency, VAT rate and value, net, gross; each line: order, order line, part, quantity, unit price, discount</td><td>-</td><td>✓ Claude reads the same, and the delivery note number</td></tr>
<tr><td>5. Match each line</td><td>Capture: each invoice line to the delivery booked in for it - its quantity <b>awaiting invoice</b>, at the PO's unit price. Matched: on automatically; not: waits to be done by hand</td><td>Invoice line → PO line → receipt line, with what's already invoiced</td><td>Part: the PO line's price ✓ and quantity against the total received ✓; each receipt and what's already invoiced - <b>not yet</b></td></tr>
<tr><td>6. Invoice on hold</td><td>Access makes the purchase invoice, status H (hold), each line linked to its delivery (voucher) and the supplier's delivery note</td><td>A Sage X3 purchase invoice on hold, matched to its receipts</td><td><b>Not yet</b> - nothing is written to Sage X3; needs Finance's rules and Acuity's route into Sage X3</td></tr>
<tr><td>7. Released and posted</td><td>Finance approves and posts it to the Purchase Ledger (the hope is to automate this)</td><td>Posted in Sage X3</td><td><b>Not yet</b></td></tr>
<tr><td>8. In the ledger</td><td>In the supplier ledger with its nominal code, the PDF attached</td><td>Sage X3 supplier account, the PDF attached</td><td><b>Not yet</b></td></tr>
</table></div>
<p class="muted" style="margin:8px 0 0">So today the screen reads every invoice and does the first half of the match. Next: each receipt and what's
already invoiced (step 5, from Sage X3's purchase receipts and invoices), then the invoice on hold in Sage X3 (step 6) - in SDI Mig
first, in We are SDI only with Finance's sign-off. It is provisional and read-only until then.</p></section>

<section class="card"><h2>Exactly what is matched - and where each piece comes from</h2>
<div style="overflow-x:auto"><table style="min-width:680px"><tr><th>What</th><th>Paper or system</th><th>Where it lives</th><th>How the screen gets it</th><th>What the screen uses</th></tr>
<tr><td><b>The supplier's invoice</b></td><td>A PDF the supplier emails (sometimes a scan of a paper invoice)</td><td>The PL Invoices folder, <b>\\\\sdi-dc01\\shareddata$\\Shared\\Finance\\Purchase Ledger\\PL Invoices</b>; or uploaded on the screen</td><td>Claude reads each PDF once; the reading is kept on the server</td><td>Supplier name, VAT number, invoice number and date, PO number(s), delivery note number(s), currency, net, VAT, gross, and every line: SDI part code, supplier's code, description, quantity, unit price, line value</td></tr>
<tr><td><b>The purchase order</b></td><td>System</td><td>Sage X3 - the environment chosen (SDI Mig or We are SDI)</td><td>Read-only from Sage X3, in the same copy Live Orders uses, kept current every 5 minutes (the date is in the Ready panel)</td><td>PO number, line, supplier, part, description, unit, quantity ordered, price, currency, closed or not</td></tr>
<tr><td><b>The goods booked in</b> (the receipt)</td><td>System</td><td>Sage X3: each receipt Goods In books adds to the PO line's <b>quantity received</b></td><td>The same copy of the PO lines</td><td>The <b>total</b> booked in on each PO line - not each delivery on its own (see "Not yet" below)</td></tr>
<tr><td><b>The supplier</b></td><td>System</td><td>Sage X3's supplier record</td><td>Read-only, kept current every 5 minutes</td><td>Supplier code, name and VAT numbers</td></tr>
<tr><td><b>The product</b></td><td>System</td><td>Sage X3's product record</td><td>Read-only</td><td>Its descriptions - to pair an invoice line with a PO line by its words</td></tr>
<tr><td><b>Old Access PO number → Sage X3 PO</b></td><td>A list on the server</td><td>The legacy-number register (built after each load)</td><td>Read when the screen looks</td><td>The Sage X3 PO for a PO number the supplier still quotes from Access</td></tr>
<tr><td><b>The supplier's delivery note</b></td><td>Paper, with the goods</td><td>Goods In</td><td>Not seen by the screen</td><td>Its number is shown if the invoice prints it, but not matched to anything yet</td></tr>
</table></div>
<h3>What is compared</h3><ul>
<li>The <b>PO number</b> on the invoice → the Sage X3 PO (its own number, or the Access number through the register).</li>
<li>The <b>supplier</b> on the invoice (VAT number, else name) → the PO's supplier.</li>
<li>Each <b>invoice line</b> → one PO line, by SDI part code, description and unit price. A line whose SDI part code isn't the PO line's is flagged, even at the same price.</li>
<li>The <b>unit price</b> → the PO line's price, to the penny (Finance to set the tolerance).</li>
<li>The <b>quantity invoiced</b> → the total <b>booked in</b> on that PO line: it mustn't be more.</li>
<li>The <b>currency</b> → the PO's. The <b>sums</b>: the lines add up to the net, net + VAT = gross, VAT at the rate.</li>
<li>The same supplier and invoice number read before → <b>duplicate</b>.</li></ul>
<h3>Not yet - the gaps against a full three-way match</h3><ul>
<li><b>Each delivery on its own.</b> Capture matches to the PO's deliveries; this screen compares with the total booked in on the PO line. It catches an invoice for more than has been booked in, but can't yet say which delivery an invoice is for.</li>
<li><b>Already invoiced.</b> It doesn't yet know how much of a PO line has been invoiced before, so a second invoice for the same goods with a different invoice number would pass if the quantity is within what's booked in.</li>
<li><b>The delivery note number</b> on the invoice isn't checked against the receipt.</li>
<li><b>Discounts:</b> the PO's price compared is its gross price; if POs carry line discounts, the net price should be compared - Finance to confirm.</li>
<li>These need Sage X3's purchase receipts and purchase invoices read too - their field names come from Sage X3 itself on the server, never guessed.</li></ul>
<h3>Before and after go-live</h3><ul>
<li><b>Before 4 January:</b> POs and booking in still happen in Access. SDI Mig and We are SDI hold the open POs moved across, with <b>0 booked in</b> - so testing uses <b>test mode</b> (section 9), which compares with the quantity ordered.</li>
<li><b>From 4 January:</b> Goods In books receipts in Sage X3, and the real check applies.</li>
<li><b>Goods booked in on Access before go-live but invoiced after:</b> Sage X3 has no receipt for them (only what was still to come was moved across), so they show No PO or "only 0 booked in" - Finance's accrual process covers these.</li></ul></section>

<section class="card"><h2><span class="n">1</span>Open it</h2><ol>
<li>Open <b>SDI Purchase Stock Invoice Match Sage X3</b> from the menu, or go to <b>http://10.0.0.5:8071/#pinvmatch</b>.</li>
<li>Choose <b>We are SDI</b> at the top (SDI Mig is the migration test copy). The match is always against the
environment shown - the two never mix.</li>
<li>Check the <b>Ready?</b> panel (below).</li></ol>
{fig(D, "p1_ready_pick.png", "The Ready? panel and the PL Invoices folder (a test copy with a made-up supplier).", "The screen's Ready panel and folder list")}
</section>

<section class="card"><h2><span class="n">2</span>Ready? - six checks</h2><ul>
<li><b>Claude reads the PDFs</b> - ✓ when the portal's Claude key is set up. If it's ✗, tell James. Once invoices have been read it also says how many, the tokens each took and what they have cost so far.</li>
<li><b>Auto-read</b> - whether the background reader (section 7) is <b>on</b>, <b>paused</b>, <b>stopped</b> or has hit the day's <b>cap</b>, and when it last ran. It starts as <b>not switched on</b>.</li>
<li><b>PL Invoices folder</b> - ✓ when the portal can open <b>\\\\sdi-dc01\\shareddata$\\Shared\\Finance\\Purchase Ledger\\PL Invoices</b> itself.
<b>~ the copy on the server</b> means it can't (the server isn't allowed into Finance's folder yet) and it's showing a copy
of the folder kept on the server instead - see <i>For IT and set-up</i> at the end. ✗ means neither: upload PDFs instead.</li>
<li><b>Sage X3 purchase orders</b> - the PO lines and suppliers it matches against, and the date they were read.</li>
<li><b>Quantity check</b> - normally <b>against what's been received</b>. Before go-live it can be switched to <b>TEST MODE</b>
(section 9).</li>
<li><b>Access PO numbers → Sage X3</b> - Sage X3 gives every migrated PO a new number (POH-...). Suppliers will still quote
the old Access number (5xxxxxx) for a while, so the screen looks it up in the <b>legacy-number register</b> - a list pairing
each Access order number with the number Sage X3 gave the same order when it was loaded. It's built straight after each load
into an environment: SDI Mig's is built (9 Dec); We are SDI's comes straight after the go-live load. An Access PO number that
isn't in it - because the load held that order back, or it can't be told apart from another - shows <b>No PO</b> with the
reason.</li></ul></section>

<section class="card"><h2><span class="n">3</span>Pick invoices and read them</h2><ol>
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
{fig(D, "p2_results.png", "Each invoice with its result. Click a tile to show only those; the search box finds a supplier, invoice, PO or reason.", "The results table with status tiles")}
<table><tr><th>Result</th><th>Means</th></tr>
<tr><td><b>Matched</b></td><td>Every line found on the PO at the PO's price, no more than has been received, the supplier
agrees and the totals add up - what Capture would process.</td></tr>
<tr><td><b>Check</b></td><td>The PO was found, but something differs. Every reason is listed (price, more invoiced than
received, carriage not on the PO, totals, duplicate, credit note...).</td></tr>
<tr><td><b>No PO</b></td><td>No Sage X3 purchase order found: no PO number on the invoice, or not in this environment's Sage
X3 data (or an Access number that isn't in the register yet).</td></tr>
<tr><td><b>Not read</b></td><td>Not an invoice (a statement, a remittance...), or it couldn't be read - the reason says
which.</td></tr></table>
<p class="muted" style="margin:6px 0 0"><b>⬇ Excel (CSV)</b> downloads the list as shown.</p></section>

<section class="card"><h2><span class="n">5</span>One invoice</h2>
<p style="margin:0 0 8px">Click an invoice: the <b>PDF</b> on the left, and on the right what was read, <b>why it needs a
look</b>, every check, and each line beside the Sage X3 PO line it was matched to (ordered, received, PO price).
<b>↻ Read again</b> has Claude read it afresh.</p>
{fig(D, "p3_detail.png", "One invoice: the PDF shows on the left in Edge or Chrome; the reasons, checks and lines on the right.", "One invoice's detail")}
</section>

<section class="card"><h2><span class="n">6</span>Working through the list</h2>
{fig(D, "p4_work.png", "The Work tiles filter the list; the Work column shows each invoice's status and note.", "The results with work status")}
<p style="margin:8px 0 6px">Each invoice has a <b>work status</b> so the list shows what's been done: <b>To do</b> (every invoice starts
here), <b>Query</b> (waiting on the supplier or a buyer) and <b>Done</b>, with a note.</p><ul>
<li><b>One invoice:</b> open it, click a status in the <b>Work status</b> box and type a note (<b>Save note</b> keeps it).</li>
<li><b>Several:</b> tick them in the table (the top box ticks everything shown), then <b>Mark ticked as</b> To do / Query / Done.</li>
<li><b>Who and when:</b> the first time, it asks for your name (once on each PC). Everyone who opens the screen sees the same
statuses, with who set them and when; hover over a status to see it. Every change is also logged.</li>
<li><b>Find them:</b> the <b>Work</b> tiles show only To do / Query / Done; the search box also searches the notes; the Excel
download has the status, note, who and when.</li>
<li>A status is only a marker for Finance: it doesn't change how an invoice matches, and nothing goes to Sage X3. It stays when
Sage X3's data changes.</li></ul></section>

<section class="card"><h2><span class="n">7</span>Reading automatically - switched off for now</h2>
<p style="margin:0 0 6px">Today an invoice is read when someone ticks it and presses <b>Read ticked</b>, or uploads it. A
<b>background reader</b> can do it for the invoices that arrive, so the list is ready when Finance opens it. <b>It is off, and
stays off until James says.</b> When it's on:</p><ul>
<li>Every 15 minutes the server looks at the PL Invoices folder (or its copy) and reads the <b>newest PDFs nobody has read</b>,
from the <b>last 14 days</b>: up to <b>10 a run and 150 a day</b>, one at a time. Anything already read is skipped.</li>
<li>It stops if Claude's key is refused or three reads in a row fail, and leaves a PDF Claude couldn't read after two tries
(open it and press <b>↻ Read again</b>).</li>
<li>It only <b>reads and keeps</b> the reading. The match to Sage X3 is still worked out when you open the screen.</li>
<li>The <b>Auto-read</b> tile in the Ready panel says whether it's on, when it last ran and how many it has read today.</li>
<li><b>Cost:</b> every reading is a paid call to Claude. The Claude tile shows the tokens and the cost so far, so the cost of a
day's invoices is known after the first few.</li>
<li><b>Memory:</b> it's a short-lived program (about 90 MB while it runs, nothing in between), and the heavy work happens at
Anthropic, not on the server.</li>
<li>Until IT gives the server read access to Finance's folder, it can only read what has been copied to the server.</li></ul>
{fig(D, "p5_ready_auto.png", "The Ready panel once the reader is on (a test copy): it says when it last ran and how many it has read today. Before then, the tile says &ldquo;not switched on&rdquo;.", "The Ready panel with Auto-read on")}</section>

<section class="card"><h2><span class="n">8</span>What it checks - and what it doesn't yet</h2><ul>
<li><b>The PO:</b> Sage X3's own number (POH-...), or the Access number through the register - only where that PO is in
this environment with the same supplier.</li>
<li><b>Each line</b> with a value: matched to a PO line by part code, unit price and description; the price must equal the
PO's (to the penny for now - Finance to set the tolerance); the quantity must not be more than Sage X3 says has been
<b>received</b> - the goods booked in to stock against that PO line. If the invoice shows SDI's part code and it isn't the
PO line's, the line is flagged, even at the same price - a different product is never matched.</li>
<li><b>Lines with no value</b> (sizes, fittings, notes) are ignored, as Capture does. <b>Carriage</b> that isn't on the PO
is flagged.</li>
<li><b>The supplier:</b> the PO's, against the invoice's VAT number (or name). <b>Totals:</b> the lines add up to the net,
net + VAT = gross, VAT at the rate. <b>Duplicates:</b> the same supplier and invoice number read twice.</li>
<li><b>Quantity:</b> no more than Sage X3 says has been <b>received</b> - or, in test mode before go-live, no more than
the PO line's quantity.</li>
<li><b>Not yet:</b> whether a line has already been invoiced; credit notes are listed for a look, not matched; invoices
with no PO (services, utilities) aren't matched; nothing is posted to Sage X3.</li></ul></section>

<section class="card"><h2><span class="n">9</span>Testing it</h2>
<div class="where"><b>Before go-live, switch TEST MODE on.</b> Until 4 January, goods are still booked in on Access, and the
purchase orders moved into Sage X3 carry only what was left to receive, with <b>0 received</b>. So even when the screen finds the
PO and every price is right, the quantity check fails ("only 0 received") and nothing can show <b>Matched</b>. In the Ready
panel, <b>switch test mode on</b> for the environment you're testing: the invoiced quantity is then compared with the
<b>PO line's quantity</b> instead. While it's on there's an amber banner, a match shows as <b>Matched · TEST</b>, and the Excel
download says which quantity was checked. It applies to everyone using that environment, records who switched it on, and
<b>stops by itself on 4 January</b> (go-live) even if it's left on. <b>Switch test mode off</b> puts it back.</div>
{fig(D, "p6_test.png", "Test mode on: the banner, and a match shown as Matched · TEST (a test copy with a made-up supplier).", "The results in test mode")}
<ol>
<li>Read 10-20 recent invoices from a mix of suppliers (big and small, UK and overseas, a scan or two).</li>
<li>For each, open it and compare what was read with the PDF: supplier, invoice number, date, PO, totals and the lines.
Note anything read wrongly.</li>
<li>For those that found their PO: is the result what you'd expect? If it says Check, is the reason right?</li>
<li>For No PO: is the PO really not in Sage X3 (We are SDI) - or is it an Access PO waiting for the register?</li>
<li>Mark each one you've looked at <b>Done</b> or <b>Query</b>, with a note, as you go (section 6).</li>
<li>Send James the file name, what's wrong and a screenshot - or add it to the Tracker.</li></ol></section>

<section class="card"><h2><span class="n">10</span>Questions for Finance (the rules it needs)</h2><ol>
<li>Volumes: invoices a month; how many come through Capture and how many through the Accounts inbox; how many match
first time.</li>
<li>Capture: which suppliers use it, and does it carry on after go-live?</li>
<li>Tolerances for a match (price, quantity); how carriage, discounts and zero-value lines are treated.</li>
<li>Invoices with no PO (services, utilities): in or out, and how they're coded.</li>
<li>Credit notes: what they're matched to.</li>
<li>Foreign-currency invoices: which exchange rate.</li>
<li>VAT: rates, reverse charge (EU), imports.</li>
<li>The due date: the supplier's terms or the invoice's?</li>
<li>Who releases and posts; value limits needing approval; hold reasons.</li>
<li>Duplicate checks today.</li>
<li>Which inbox the invoices arrive in, and how the PL Invoices folder is organised.</li>
<li>The checks and reports run afterwards (purchase invoice register, GRNI).</li></ol></section>

<section class="card"><h2>For IT and set-up</h2><ul>
<li><b>Folder access:</b> the portal runs as the server's own account (SDI-APP01), which can read the LiveOrders share but
not Finance's folder ("Access is denied"). The fix is <b>read-only</b> access for the computer account <b>SDI-APP01$</b> to
<b>\\\\sdi-dc01\\shareddata$\\Shared\\Finance\\Purchase Ledger\\PL Invoices</b>. Nothing is ever written there.</li>
<li><b>Until then, a copy on the server:</b> from a PC that can open the folder, copy the recent invoices to
<b>C:\\ProgramData\\SDI\\LiveOrders\\PurchaseInvoices\\PL Invoices copy</b> on the server, keeping the folders - robocopy from
<b>\\\\sdi-dc01\\shareddata$\\Shared\\Finance\\Purchase Ledger\\PL Invoices</b> (the UNC path - a mapped drive letter isn't there in every window) with <code>*.pdf /S /MAXAGE:90</code>. The screen uses the copy whenever it can't open the folder itself.</li>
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
matching rule, the register, the test switch, the work status and the background reader on made-up invoices - no Claude
key, no network, nothing in Sage X3 touched. It ends "ALL PASS".</li>
<li><b>Settings</b> (portal .env, all optional): <code>PINV_FOLDER</code>, <code>PINV_MODEL</code>,
<code>PINV_PRICE_TOL</code>, <code>PINV_WORK</code>, <code>PINV_TEST_UNTIL</code>; for the reader <code>PINV_AUTO_DAYS</code> (14), <code>PINV_AUTO_MAX_RUN</code> (10),
<code>PINV_AUTO_MAX_DAY</code> (150). The 🏗 Architecture button shows how it's built.</li></ul></section>
"""

OUT.write_text(page("SDI Purchase Stock Invoice Match Sage X3 - how to", "SDI Purchase Stock Invoice Match Sage X3",
                    "How to use the provisional screen that reads supplier invoices and matches them to Sage X3 - updated",
                    BODY, "SDI Intelligence · SDI Purchase Stock Invoice Match Sage X3 (provisional)"), encoding="utf-8")
print(OUT)
