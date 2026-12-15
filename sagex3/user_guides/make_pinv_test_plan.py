"""Testing SDI Purchase Stock Invoice Match before go-live - step by step (15 Dec 2026, SCRUM-384).

James: "we need to concentrate on matching now ... step by step guide on how to test this that still makes sense before
go live". Until 4 January Goods In books deliveries in Access and Finance keys invoices in Access, so Sage X3 holds the
POs but no deliveries, under new numbers. The plan tests what can be tested now - the reading, the matching rules
(against Access, with Finance's own keying as the answer key) and the Sage X3 end (a few receipts booked by hand in SDI
Mig) - then runs alongside Finance every day until go-live, with pass marks to sign off against.

    python make_pinv_test_plan.py [<out folder>]   ->  Purchase_Invoice_Match_test_plan.html
"""
import sys
from pathlib import Path

from make_walkthroughs_15dec import page

PORTAL = "https://sdi-app01.sdi.local:8443"
PY = r'& "C:\ClaudeVision\sdi-intelligence-backend\.venv\Scripts\python.exe"'
LO = r"C:\SDI_X3\repo\sagex3\production\live_orders"


def cmd(where, c):
    return f'<p class="muted" style="margin:8px 0 2px">{where}:</p><pre style="white-space:pre-wrap;background:#1d1e1d;color:#f2f2ee;' \
           f'padding:10px 12px;border-radius:8px;font:13px/1.45 Consolas,monospace;margin:0;overflow-wrap:anywhere">{c}</pre>'


EXPORT = cmd("Server", PY + " " + LO + r"\x3_invoice_match.py access-export --work C:\ProgramData\SDI\LiveOrders\PurchaseInvoices")
SELFTEST = cmd("Server", PY + " " + LO + r"\pinv_selftest.py --env mig --show")
COPY = cmd("PC (copy the results to Documents)", r'robocopy \\10.0.0.5\c$\ProgramData\SDI\LiveOrders\PurchaseInvoices\selftest '
           r'"$env:USERPROFILE\Documents\Invoice match self-test" /NFL /NDL /NP')


def plan():
    cards = [
        ("Why testing looks different before go-live", f"""<p>Until 4 January, <b>Goods In books deliveries in Access</b> and
<b>Finance keys supplier invoices in Access</b>. The Sage X3 test copies (SDI Mig, We are SDI) hold the purchase orders but no deliveries,
and under new numbers (POH-…), while suppliers print the Access number (50xxxxx). So matched against Sage X3 alone, almost every
invoice shows <b>No PO</b> or <b>not booked in</b>. That's expected, not a fault.</p>
<p>So we test the three parts separately, each in the way that works now:</p>
<table><tr><th>What</th><th>The question</th><th>How</th><th>Answer key</th></tr>
<tr><td><b>A. Reading</b></td><td>Does Claude read each PDF right: supplier, invoice number, PO, lines, totals?</td>
<td>The self-test, daily</td><td>What Finance keyed in Access</td></tr>
<tr><td><b>B. Matching rules</b></td><td>Would the screen have done what Finance did?</td>
<td><b>Match against Access (test)</b>: Access's own POs and the deliveries Goods In booked</td><td>Finance's keying: what they passed, and the total</td></tr>
<tr><td><b>C. The Sage X3 end</b></td><td>Does <b>Create in Sage X3</b> put the right invoice in Sage X3?</td>
<td>A few deliveries booked by hand in SDI Mig</td><td>The PDF, line by line</td></tr></table>
<p>What can only be tested from 4 January: real volumes against deliveries booked in Sage X3 (step 9, the first week).</p>
<div class="where">The screen: <a href="{PORTAL}/#pinvmatch">{PORTAL}/#pinvmatch</a> (SDI Purchase Stock Invoice Match Sage X3).
Nothing in steps 1-8 changes Access, and the only thing written to Sage X3 is the few test invoices in SDI Mig in step 6.</div>"""),

        ("Set up (James, once, 10 minutes)", f"""<ol>
<li>Open the screen and choose <b>SDI Mig (test)</b> at the top.</li>
<li>Open the <b>Ready panel</b>. Every line should be green, or say why not. Expected now: "no deliveries booked in on Sage X3 yet".</li>
<li>Press <b>Match against Access (test)</b> and give your name. The panel turns amber, "Matching against ACCESS (test)". It stops by itself on 04/01/27.</li>
<li>Leave <b>test mode</b> off. Matching against Access already has real deliveries, so test mode isn't needed.</li>
<li>Check automatic reading is on (the panel says so). It reads new PDFs in the folder, 10 every 15 minutes, up to 150 a day.</li></ol>
<p>The Access export (PO lines, deliveries, purchase ledger) refreshes itself hourly. To refresh it now:</p>
{EXPORT}"""),

        ("The self-test: the screen against Finance (James, daily, 15 minutes)", f"""<p>It scores every invoice read against
what Finance keyed in Access, and writes a scorecard. Nobody has to type an answer key.</p>
{SELFTEST}
{COPY}
<p>Read the four numbers at the top:</p>
<table><tr><th>Number</th><th>What it is</th><th>Today</th><th>Needed by go-live</th></tr>
<tr><td><b>Matched, but not the gross Finance keyed</b></td><td>Would put a wrong invoice in Sage X3. The one that matters most.</td><td>-</td><td><b>0</b>, every day</td></tr>
<tr><td><b>Agreement</b></td><td>Of the invoices Finance keyed, how many the screen Matched</td><td>172 of 288 (60%)</td><td>85% or more, every Check left explained</td></tr>
<tr><td><b>Gross not as keyed</b></td><td>A reading to check against the PDF</td><td>-</td><td>2% or fewer of those keyed</td></tr>
<tr><td><b>Check, by kind</b></td><td>Why the rest weren't Matched</td><td>price 38, other 37, line not on PO 24…</td><td>An agreed rule for each kind (step 4)</td></tr></table>
<p class="muted">Write the four numbers in the Tracker item (SCRUM-384) each day, so the trend shows.</p>"""),

        ("Work through the differences (James first, then with Farhana and Debbie)", """<p>The scorecard's <b>Keyed, screen differs</b>
sheet lists each invoice Finance keyed that the screen didn't Match. For each, open it on the screen (the PDF beside what was read, and the
<b>Why</b> box) and decide: <b>the screen is right</b> (a real difference Finance accepted, so a rule or tolerance is needed) or <b>the screen is
wrong</b> (a misreading, or a rule to fix).</p>
<table><tr><th>Kind</th><th>Look at</th><th>Usual answer</th></tr>
<tr><td>Price differs</td><td>The unit: per box against per each (e.g. 500 × 0.6235 on the invoice, 10 × 31.18 on the PO)</td><td>Compare line values, or a tolerance (decision D1)</td></tr>
<tr><td>Line not on the PO</td><td>The supplier's own part code against ours</td><td>Match on the supplier's code, or on price and quantity</td></tr>
<tr><td>Carriage / surcharge not on the PO</td><td>Did Finance accept it?</td><td>Accept up to a limit, or Check (D4)</td></tr>
<tr><td>Already invoiced</td><td>Was it keyed in Access already?</td><td>Correct: the duplicate guard working</td></tr>
<tr><td>No quantity or price read; totals don't add up</td><td>The PDF layout</td><td>A reading fix, or the supplier sends a clearer PDF</td></tr>
<tr><td>Already in Sage X3 / read twice</td><td>The same PDF saved twice</td><td>Correct: nothing to do</td></tr>
<tr><td>Credit note</td><td>-</td><td>Not matched yet: by hand, as now</td></tr></table>
<p>Send James the decisions; each rule change goes in, and the next day's self-test shows whether agreement went up and wrong matches stayed at 0.</p>"""),

        ("The session with Farhana and Debbie (90 minutes)", """<p>Use the session plan (<b>Purchase_Invoice_Match_session_plan.html</b>).
The scorecard's <b>Session cases</b> sheet gives real invoices for each scenario (S1-S15). By the end:</p>
<ul><li>Farhana and Debbie have worked real invoices on the screen: To do, Query, Done, a note.</li>
<li>Decisions D1-D7 are made: price tolerance, quantity, delivery note, carriage, who does what, automatic reading, the morning email.</li></ul>"""),

        ("The Sage X3 end, in SDI Mig (James and someone who books receipts in Sage X3, 45 minutes)", """<p>Proves that
<b>Create in Sage X3</b> puts the right invoice in. It needs a delivery booked in Sage X3, which only happens for real from 4 January, so book a few by hand in SDI Mig.</p>
<ol><li>Pick 5 invoices from the scorecard that are Matched against Access, with different shapes: one line, several lines, a part delivery, EUR or USD, carriage on the PO.</li>
<li>In Sage X3 (SDI Mig), book the purchase receipt for each PO line: the quantity on the invoice, and the supplier's delivery note number.</li>
<li>On the screen, switch Access matching off for SDI Mig: <b>Switch Access matching off</b>. Wait 5 minutes for the top-up to bring the receipts in, then press <b>⟳ Refresh</b>.</li>
<li>Each of the 5 should now be <b>Matched</b> against its Sage X3 receipt. An invoice that prints an Access PO number finds its Sage X3 PO through the order-number register.</li>
<li>Open each one, press <b>Create in Sage X3 (SDI Mig) - not posted</b>, and type the invoice number to confirm. It shows <b>Created in Sage X3</b> with its number.</li>
<li>In Sage X3, open each purchase invoice and check it against the PDF: supplier, invoice number and date, each line against its receipt, net, VAT, gross. It should be unposted.</li>
<li>Switch <b>Match against Access (test)</b> back on for the daily self-test.</li></ol>
<p><b>Pass:</b> 5 of 5 created and right. Anything wrong is a fix before go-live.</p>"""),

        ("Every day until go-live: run it alongside Finance (10 minutes a day)", """<ul>
<li>Finance carries on keying invoices in Access as now. Their keying is the answer key.</li>
<li>Invoices saved in the folder are read by themselves. The 07:50 email tells James, Farhana and Debbie what's ready, to check, and with no PO.</li>
<li>James runs the self-test (step 3) and writes the four numbers on SCRUM-384.</li>
<li>Farhana or Debbie opens the screen, looks at what's Matched against what they keyed, and marks anything odd as <b>Query</b> with a note.</li>
<li>Over Christmas the reader keeps going on its own; nothing needs doing.</li></ul>"""),

        ("Go-live sign-off (Claire / Charlotte, before 4 January)", """<table><tr><th>✔</th><th>What must be true</th></tr>
<tr><td>☐</td><td><b>0</b> Matched invoices with a gross Finance didn't key, over the last 5 working days</td></tr>
<tr><td>☐</td><td>Readings: gross as keyed on 98% or more of keyed invoices over the last 5 working days</td></tr>
<tr><td>☐</td><td>Agreement 85% or more, and every remaining kind of Check has an agreed rule (D1-D7 signed off)</td></tr>
<tr><td>☐</td><td>5 of 5 test invoices created right in SDI Mig (step 6)</td></tr>
<tr><td>☐</td><td>The go-live load carries each open PO's Access number, so invoices printing 50xxxxx find their Sage X3 PO</td></tr>
<tr><td>☐</td><td>Automatic reading and the 07:50 email running without errors for 5 working days</td></tr>
<tr><td>☐</td><td>Who does what agreed: Farhana and Debbie create Matched invoices; Finance checks and posts them in Sage X3</td></tr></table>"""),

        ("Go-live and the first week (from 4 January)", """<ol>
<li>Both test switches stop by themselves on 04/01/27. The Ready panel shows <b>Matching against Sage X3's purchase orders</b>, with no test banner.</li>
<li>Goods In books deliveries in Sage X3. From then, invoices match against the deliveries booked, as Capture did.</li>
<li>Farhana or Debbie creates the Matched invoices (<b>Tick all Matched</b>, then create). Finance checks and posts each one in Sage X3.</li>
<li>Check, No PO and Not read are handled by hand in Sage X3, as now, with a note on the screen.</li>
<li>Each day of the first week, James compares Created against keyed by hand, and any Created invoice Finance had to change. Anything found is fixed the same day.</li></ol>"""),
    ]
    return page("Testing invoice matching before go-live",
                "Step by step: what can be tested now, how, who, and what must be true before 4 January · 15 December 2026", cards,
                "SDI Intelligence · SCRUM-384 · SDI Purchase Stock Invoice Match Sage X3")


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent
    p = out / "Purchase_Invoice_Match_test_plan.html"
    p.write_text(plan(), encoding="utf-8")
    print(p, f"{p.stat().st_size / 1024:.0f} KB")
