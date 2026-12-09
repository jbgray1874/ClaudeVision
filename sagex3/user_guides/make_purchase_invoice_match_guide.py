"""Makes SDI_Purchase_Stock_Invoice_Match_how_to.html: the user guide to SDI Purchase Stock Invoice Match Sage X3
(9 Dec 2026, SCRUM-384 / INT-X3-07) - the provisional screen that replaces Capture and Access's Purchase Invoice
Register. Screenshots built in, taken on a test copy with a made-up supplier and made-up invoices.

James, 9 Dec: "We also need the user guide button and architecture button as usual."

    python make_purchase_invoice_match_guide.py <folder with p1_ready_pick.png, p2_results.png, p3_detail.png> <out.html>
"""
import sys
from pathlib import Path

from guide_common import fig, page

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])

BODY = f"""
<style>b,code{{overflow-wrap:anywhere}}code{{white-space:normal}}</style>
<section class="card"><h2>What it's for</h2>
<p style="margin:0">Today, <b>Capture</b> reads supplier invoice PDFs and matches each line to what's been booked in on the
purchase order; a match goes into Access's <b>Purchase Invoice Register</b> on hold, and Finance releases and posts it.
Sage X3 replaces Access on 4 January, so this screen does the reading and matching against <b>Sage X3's</b> purchase orders
and receipts. <b>It's provisional and read-only:</b> it reads and matches, and shows you the result. Nothing is written to
Sage X3 - posting matched invoices comes once Finance has agreed the rules.</p></section>

<section class="card"><h2><span class="n">1</span>Open it</h2><ol>
<li>Open <b>SDI Purchase Stock Invoice Match Sage X3</b> from the menu, or go to <b>http://10.0.0.5:8071/#pinvmatch</b>.</li>
<li>Choose <b>We are SDI</b> at the top (SDI Mig is the migration test copy). The match is always against the
environment shown - the two never mix.</li>
<li>Check the <b>Ready?</b> panel (below).</li></ol>
{fig(D, "p1_ready_pick.png", "The Ready? panel and the PL Invoices folder (a test copy with a made-up supplier).", "The screen's Ready panel and folder list")}
</section>

<section class="card"><h2><span class="n">2</span>Ready? - four checks</h2><ul>
<li><b>Claude reads the PDFs</b> - ✓ when the portal's Claude key is set up. If it's ✗, tell James.</li>
<li><b>PL Invoices folder</b> - ✓ when the portal can open <b>\\\\sdi-dc01\\shareddata$\\Shared\\Finance\\Purchase Ledger\\PL Invoices</b> itself.
<b>~ the copy on the server</b> means it can't (the server isn't allowed into Finance's folder yet) and it's showing a copy
of the folder kept on the server instead - see <i>For IT and set-up</i> at the end. ✗ means neither: upload PDFs instead.</li>
<li><b>Sage X3 purchase orders</b> - the PO lines and suppliers it matches against, and the date they were read.</li>
<li><b>Access PO numbers → Sage X3</b> - Sage X3 gives every migrated PO a new number (POH-...). Suppliers will still quote
the old Access number (5xxxxxx) for a while, so the screen looks it up in the <b>legacy-number register</b>. Until the
register is on the server, an invoice quoting an Access PO number shows <b>No PO</b>.</li></ul></section>

<section class="card"><h2><span class="n">3</span>Pick invoices and read them</h2><ol>
<li><b>From the folder:</b> click into the year / month folders, tick the PDFs (or <b>Tick the newest 10 not read</b>), then
<b>Read ticked</b>.</li>
<li><b>Or upload:</b> drop PDFs onto the upload box, or <b>choose files</b> - they're read straight away.</li>
<li>Claude reads each PDF - supplier, VAT number, invoice number and date, PO numbers, delivery notes, currency, net, VAT,
gross and every line - whatever the supplier's layout, scans too. That takes about 10-60 seconds an invoice; two are read
at a time, and the bar shows how far it's got.</li>
<li>Each PDF is read <b>once</b> and the reading is kept on the server. The <b>match</b> to Sage X3 is worked out again every
time you look, so it follows Sage X3 as goods are received.</li></ol></section>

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

<section class="card"><h2><span class="n">6</span>What it checks - and what it doesn't yet</h2><ul>
<li><b>The PO:</b> Sage X3's own number (POH-...), or the Access number through the register - only where that PO is in
this environment with the same supplier.</li>
<li><b>Each line</b> with a value: matched to a PO line by part code, unit price and description; the price must equal the
PO's (to the penny for now - Finance to set the tolerance); the quantity must not be more than Sage X3 says has been
<b>received</b>.</li>
<li><b>Lines with no value</b> (sizes, fittings, notes) are ignored, as Capture does. <b>Carriage</b> that isn't on the PO
is flagged.</li>
<li><b>The supplier:</b> the PO's, against the invoice's VAT number (or name). <b>Totals:</b> the lines add up to the net,
net + VAT = gross, VAT at the rate. <b>Duplicates:</b> the same supplier and invoice number read twice.</li>
<li><b>Not yet:</b> whether a line has already been invoiced; credit notes are listed for a look, not matched; invoices
with no PO (services, utilities) aren't matched; nothing is posted to Sage X3.</li></ul></section>

<section class="card"><h2><span class="n">7</span>Testing it</h2><ol>
<li>Read 10-20 recent invoices from a mix of suppliers (big and small, UK and overseas, a scan or two).</li>
<li>For each, open it and compare what was read with the PDF: supplier, invoice number, date, PO, totals and the lines.
Note anything read wrongly.</li>
<li>For those that found their PO: is the result what you'd expect? If it says Check, is the reason right?</li>
<li>For No PO: is the PO really not in Sage X3 (We are SDI) - or is it an Access PO waiting for the register?</li>
<li>Send James the file name, what's wrong and a screenshot - or add it to the Tracker.</li></ol></section>

<section class="card"><h2><span class="n">8</span>Questions for Finance (the rules it needs)</h2><ol>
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
<li><b>The register:</b> <code>legacy_numbers.py build</code> pairs each Access PO with the Sage X3 PO the load made; the
screen reads <code>C:\\ProgramData\\SDI\\legacy_numbers\\legacy_numbers.csv</code> (or <code>legacy_numbers_uat.csv</code> /
<code>_mig.csv</code> for one environment).</li>
<li><b>Settings</b> (portal .env, all optional): <code>PINV_FOLDER</code>, <code>PINV_MODEL</code>,
<code>PINV_PRICE_TOL</code>, <code>PINV_WORK</code>. The 🏗 Architecture button shows how it's built.</li></ul></section>
"""

OUT.write_text(page("SDI Purchase Stock Invoice Match Sage X3 - how to", "SDI Purchase Stock Invoice Match Sage X3",
                    "How to use the provisional screen that reads supplier invoices and matches them to Sage X3 - updated",
                    BODY, "SDI Intelligence · SDI Purchase Stock Invoice Match Sage X3 (provisional)"), encoding="utf-8")
print(OUT)
