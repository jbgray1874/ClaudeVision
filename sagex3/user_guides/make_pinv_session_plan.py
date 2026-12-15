"""Makes Purchase_Invoice_Match_session_plan.html: the test and training session for SDI Purchase Stock Invoice Match
Sage X3 with Farhana Khan and Debbie Marshall (15 Dec 2026, SCRUM-384).

James, 14 Dec: "once we've trained Farhana and Debbie .. we need a training plan for that for me to walk through";
15 Dec: "Start matching prep". No business data: the session's real invoices come from the self-test scorecard
(production/live_orders/pinv_selftest.py), which stays on the server / in the scratchpad.

    python make_pinv_session_plan.py [out.html]
"""
import sys
from pathlib import Path

from guide_common import page

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("Purchase_Invoice_Match_session_plan.html")
URL = "https://sdi-app01.sdi.local:8443/#pinvmatch"
PY = r"C:\ClaudeVision\sdi-intelligence-backend\.venv\Scripts\python.exe"
LO = r"C:\SDI_X3\repo\sagex3\production\live_orders"

SCEN = [
    ("S1", "Matched, and Finance has already keyed it in Access",
     "Matched · TEST - every line at the PO's price, against the delivery Goods In booked; the line says it was invoiced in Access by this invoice",
     "Open it beside the PDF. Is it what you posted in Access - same delivery, quantity, price, total?"),
    ("S2", "Matched, not keyed yet", "Matched · TEST",
     "Would you post it exactly as it is? If not, what's different?"),
    ("S3", "Price differs from the PO", "Check: price x on the invoice, y on the PO (both shown)",
     "Mark Query with a note for the buyer. When the PO is corrected it turns Matched by itself."),
    ("S4", "Goods not booked in yet", "Check: no delivery booked in for this PO line",
     "Mark Query for Goods In. Once they book it in, it turns Matched by itself."),
    ("S5", "Delivery already invoiced", "Check: already invoiced",
     "A duplicate, or a second invoice for the same goods? Don't post it until you know."),
    ("S6", "Part delivery: invoiced for more than came in", "Check: more than awaiting invoice",
     "Only what was delivered can be invoiced. Query the supplier for the rest."),
    ("S7", "Carriage not on the PO", "Check: carriage isn't on the PO",
     "Agree the carriage rule (decision D4 below)."),
    ("S8", "Credit note", "Check: credit notes aren't matched yet",
     "Enter it by hand in Sage X3 against the original invoice."),
    ("S9", "Read twice, or already in Sage X3", "Check: already in Sage X3 / read twice",
     "Nothing to post - mark Done with a note."),
    ("S10", "Foreign currency (EUR / USD)", "Matched or Check; the invoice's currency is compared with the PO's",
     "Is the currency right? Which rate does Finance use?"),
    ("S11", "No PO", "No PO, with the reason (no PO number printed, or a PO that isn't open)",
     "Services and utilities: enter by hand in Sage X3. Otherwise find the PO."),
    ("S12", "Not an invoice", "Not read: a statement, remittance or reminder",
     "Nothing to do here."),
    ("S13", "Is the reading right?", "What was read, beside the PDF",
     "Supplier, invoice number, date, PO, net / VAT / gross and every line. Note anything read wrongly."),
    ("S14", "Working the list together", "To do / Query / Done, with a note, who and when",
     "Farhana marks one Query; Debbie sees it on her screen and marks it Done."),
    ("S15", "Create in Sage X3 (SDI Mig, the test copy)", "Matched against a real Sage X3 receipt, then Created, with its Sage X3 number",
     "Uses the POs Debbie booked deliveries against in SDI Mig. Create it, then find it in Sage X3: not posted, each line against its receipt."),
]

DEC = [
    ("D1", "Price", "The price must match the PO to the penny (per unit).", "Keep, or allow a tolerance? How much?"),
    ("D2", "Quantity", "Never more than is awaiting invoice on the delivery.", "Keep?"),
    ("D3", "Delivery note", "The delivery note on the invoice picks the delivery; if it isn't one Goods In booked, it's noted.",
     "Note it, or stop the match?"),
    ("D4", "Carriage", "Only when carriage is on the PO; otherwise Check.", "Keep, or accept carriage up to a limit?"),
    ("D5", "Who does what", "Farhana or Debbie creates the invoice from the screen; Finance checks and posts it in Sage X3.",
     "Confirm who creates and who posts."),
    ("D6", "Reading automatically", "Invoices saved in the folder are read every 15 minutes, 10 at a time, up to 150 a day.",
     "Keep it on from go-live?"),
    ("D7", "The morning email", "07:50 weekdays: what's ready to create, to check and with no PO.", "Right people, right time?"),
]


def rows(data):
    return "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in data)


BODY = f"""
<style>td:first-child{{font-weight:800;white-space:nowrap}}.box{{display:inline-block;width:14px;height:14px;border:1.5px solid var(--muted);border-radius:3px;vertical-align:middle}}
.cmd{{background:var(--soft);border:1px solid var(--line);border-radius:6px;padding:6px 10px;font:13px Consolas,monospace;overflow-x:auto;white-space:pre}}</style>

<section class="card"><h2>What this session is for</h2>
<p style="margin:0">The screen replaces Capture: it reads each supplier invoice, matches it to the purchase order and the
delivery Goods In booked, and creates the Sage X3 purchase invoice for Finance to post. Until go-live, goods are still
booked in on Access, so we test it against <b>Access's own POs and deliveries</b> (the <b>Match against Access (test)</b> switch).
Finance has already keyed most of these invoices in Access, so <b>what Finance did is the answer key</b>: we can see straight away
where the screen agrees and where it doesn't. Nothing is created in Sage X3 from a test match, and nothing in Access changes.</p>
<div class="where"><b>Who:</b> Farhana Khan, Debbie Marshall, James Gray · <b>Time:</b> 90 minutes · <b>Where:</b> the screen,
<a href="{URL}">{URL}</a>, on SDI Mig (test)</div></section>

<section class="card"><h2><span class="n">1</span>Before the session - James runs it first</h2>
<ol>
<li><b>Server - refresh Access's POs, deliveries and purchase ledger</b> (read-only):
<div class="cmd">&amp; "{PY}" {LO}\\x3_invoice_match.py access-export</div></li>
<li><b>Screen</b> - open it, choose <b>SDI Mig (test)</b>, and in the Ready panel press <b>Match against Access (test)</b>
(type your name).</li>
<li>Press <b>⬇ Excel (CSV)</b>.</li>
<li><b>Score it</b> against what Finance keyed in Access:
<div class="cmd">&amp; "{PY}" {LO}\\pinv_selftest.py "&lt;the CSV&gt;"</div>
The scorecard shows where the screen agrees with Finance, the readings to check, every Check by kind, and picks real
invoices for each scenario below (the <b>Session cases</b> sheet).</li>
<li>Fix anything the screen gets wrong <b>before</b> the session, so Farhana and Debbie test the real thing.</li>
<li><b>For S15:</b> list the POs Debbie booked deliveries against in SDI Mig, and make sure their invoices are in the folder.</li>
</ol></section>

<section class="card"><h2><span class="n">2</span>The session</h2><div class="tw"><table>
<tr><th>Time</th><th>What</th><th>Who drives</th></tr>
{rows([
    ("0-10", "Why it changes: Capture and the Purchase Invoice Register become this screen; what Matched, Check, No PO and Not read mean; the 07:50 email.", "James"),
    ("10-25", "A tour: the environment switch, the Ready panel (nine checks), the list and its tiles, one invoice (the PDF beside what was read, the Why box), the work status, the Excel.", "James, then Farhana"),
    ("25-70", "The scenarios below, on real invoices from the scorecard. Farhana and Debbie take turns; each one is marked Done or Query with a note as they go.", "Farhana and Debbie"),
    ("70-80", "The daily routine from 4 January (section 4), start to finish on one invoice.", "Debbie"),
    ("80-90", "The decisions (section 5), anything that needs changing, and sign-off (section 6).", "All"),
])}</table></div></section>

<section class="card"><h2><span class="n">3</span>The scenarios</h2>
<p style="margin:0 0 6px">One real invoice for each, from the scorecard's <b>Session cases</b> sheet. Tick when the screen
did what it should <b>and</b> they knew what to do.</p><div class="tw"><table>
<tr><th>#</th><th>Scenario</th><th>The screen should show</th><th>What you do</th><th>OK?</th></tr>
{rows([(a, b, c, d, '<span class="box"></span>') for a, b, c, d in SCEN])}</table></div></section>

<section class="card"><h2><span class="n">4</span>The daily routine from 4 January</h2><ol>
<li><b>07:50</b> - the email arrives: how many are ready to create, to check, and with no PO. Its button opens the screen,
in the office or on a phone.</li>
<li>Invoices saved in the purchase ledger folder have already been read - nobody uploads anything.</li>
<li><b>Matched:</b> open it, glance at the PDF beside it, press <b>Create in Sage X3</b> (or create all the matched ones in one go).
Sage X3 then holds the purchase invoice, <b>not posted</b>, each line against its receipt.</li>
<li><b>Finance checks and posts it in Sage X3</b>, as now with Access's invoices on hold.</li>
<li><b>Check:</b> read the reason, mark <b>Query</b> with a note (the buyer, the supplier or Goods In). The screen re-checks
every time it's opened, so a corrected PO or a delivery booked in turns it Matched by itself.</li>
<li><b>No PO:</b> enter it by hand in Sage X3, then mark it Done.</li>
<li>By the end of the day nothing old is left at To do.</li></ol></section>

<section class="card"><h2><span class="n">5</span>Decisions to confirm on the day</h2>
<p style="margin:0 0 6px">What the screen does today. Each one is a setting or a small change, made the same day.</p><div class="tw"><table>
<tr><th>#</th><th>Rule</th><th>What the screen does now</th><th>Confirm</th></tr>
{rows(DEC)}</table></div></section>

<section class="card"><h2><span class="n">6</span>Sign-off</h2>
<p style="margin:0 0 6px">The screen is ready for go-live when all of these are true:</p><ul>
<li><span class="box"></span> <b>Reading:</b> at least 20 invoices checked against their PDFs, with nothing read wrongly left unexplained.</li>
<li><span class="box"></span> <b>Results:</b> every Matched invoice is one Farhana would have posted, and every Check gives the right reason.</li>
<li><span class="box"></span> <b>Against Access:</b> every invoice Finance keyed in Access is either Matched or has a reason both agree with.</li>
<li><span class="box"></span> <b>Creating:</b> one invoice created in SDI Mig and found in Sage X3, not posted, against its receipt (S15).</li>
<li><span class="box"></span> <b>The routine:</b> Farhana and Debbie can each do section 4 without help.</li>
<li><span class="box"></span> <b>Decisions</b> D1-D7 agreed, and any changes made.</li></ul>
<p style="margin:10px 0 0">Signed: Farhana Khan ______________ Debbie Marshall ______________ James Gray ______________ Date ________</p>
</section>

<section class="card"><h2>Feedback afterwards</h2>
<p style="margin:0">On the screen: mark the invoice <b>Query</b> and say what's wrong in the note - James sees every one.
Anything bigger goes to James or on the Tracker. The screen's <b>User guide</b> button has every step with pictures.</p></section>
"""

OUT.write_text(page("Purchase invoice matching - test and training session", "Purchase invoice matching - test and training session",
                    "Farhana Khan and Debbie Marshall, with James Gray: what we test, how, and what has to be true before go-live -",
                    BODY, "SDI Intelligence · SDI Purchase Stock Invoice Match Sage X3"), encoding="utf-8")
print(OUT)
