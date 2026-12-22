"""Where SDI Purchase Stock Invoice Match stands before go-live - for Charlotte, Farhana and Debbie (22 Dec 2026, SCRUM-384).

James: "an e-mail to Charlotte, Farhana and Debbie on where it stands that it's finished with me doing development
testing - ... an HTML with all the screen shots and walk through and how it will work and limitations today and how it
can only really be tested once sage goes live".

The screenshots are the user guide's own (SDI_Purchase_Stock_Invoice_Match_how_to.html, built by
make_purchase_invoice_match_guide.py): Access with the supplier's details blanked, the screen on a test copy with made-up
suppliers. They are taken from that page by caption, so this page always shows the guide's current pictures.

    python make_pinv_status.py [<out folder>]   ->  SDI_Purchase_Invoice_Match_where_it_stands.html
"""
import re
import sys
from pathlib import Path

from make_walkthroughs_15dec import PORTAL, page

HERE = Path(__file__).parent
GUIDE = HERE / "SDI_Purchase_Stock_Invoice_Match_how_to.html"
SCREEN = f"{PORTAL}/#pinvmatch"

# the 21 Dec self-test (pinv_selftest.py --env mig, after a fresh Access export): every invoice read against what
# Finance keyed in Access
READ, KEYED, SAME, CHECK, NO_PO, NOT_READ, COPIES = 536, 510, 434, 64, 22, 16, 12


def figures():
    """{caption: the guide's <figure> markup}."""
    h = GUIDE.read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r"<figure.*?</figure>", h, re.S):
        cap = re.search(r"<figcaption>(.*?)</figcaption>", m.group(0), re.S)
        if cap:
            out[re.sub(r"<[^>]+>", "", cap.group(1)).strip()] = m.group(0)
    return out


def fig(figs, starts):
    hits = [f for c, f in figs.items() if c.startswith(starts)]
    if len(hits) != 1:
        raise SystemExit(f"STOP: {len(hits)} screenshots in the guide start '{starts}' - rebuild the guide or fix the caption")
    return hits[0]


def status():
    f = figures()
    pct = round(100 * SAME / KEYED)
    cards = [
        ("Where it stands", f"""<p><b>The screen is built, and my development testing is finished.</b> It reads each supplier
invoice PDF Finance saves, matches it to its purchase order and to what Goods In booked in (the supplier's delivery note),
and creates the matched ones in Sage X3 for Finance to check and post. It replaces Capture and Access's Purchase Invoice
Register.</p>
<p>I tested it on <b>{READ} real supplier invoices</b> from the PL Invoices folder, against what Finance actually keyed
in Access:</p>
<table><tr><th>Result</th><th>Invoices</th><th>What it means</th></tr>
<tr><td><b>Matched exactly as Finance keyed it</b></td><td>{SAME} of {KEYED} ({pct}%)</td><td>Ready to create in Sage X3 with no one keying it</td></tr>
<tr><td><b>Check</b></td><td>{CHECK}</td><td>Something needs a person: a price, a quantity not booked in yet, carriage, a credit note. The reason is shown on each one</td></tr>
<tr><td><b>No PO</b></td><td>{NO_PO}</td><td>Mostly invoices that print no PO number: leases, finance, utilities, services. Keyed by hand, as today</td></tr>
<tr><td><b>Not read</b></td><td>{NOT_READ}</td><td>{COPIES} are a second copy of a PDF already read; the other {NOT_READ - COPIES} each say why they couldn't be used</td></tr></table>
<p><b>Nothing was matched to the wrong amount.</b> The one invoice whose total differed from what Finance keyed (Dice Display
8144: the PDF shows £249.48, Access has £498.96) was stopped as a Check, so it could not have gone into Sage X3.</p>
<div class="where">The screen: <a href="{SCREEN}">{SCREEN}</a> (SDI Intelligence, <b>SDI Purchase Stock Invoice Match
Sage X3</b>). The full user guide opens from its <b>📖 User guide</b> button.</div>"""),

        ("How it works from 4 January", f"""<ol>
<li><b>Finance saves the supplier's PDF</b> into the PL Invoices folder, as today. Nothing else to do: the screen looks every
15 minutes and reads anything saved in the last 14 days.</li>
<li><b>The control panel</b> shows what's being read now, what's next, and how many are at each step. Every number is a
filter.</li></ol>
{fig(f, "What's happening")}
<ol start="3">
<li><b>Each invoice is matched</b> line by line to its purchase order and to the delivery Goods In booked in: part,
quantity, price, the supplier's delivery note, and what's already invoiced.</li></ol>
{fig(f, "A matched invoice (the Access example on Sage X3)")}
<ol start="4">
<li><b>Each invoice gets a result</b>: Matched, Check, No PO or Not read. The buttons above the list show one kind at a time;
the search finds a supplier, invoice, PO or reason.</li></ol>
{fig(f, "Each invoice with its result")}
<ol start="5">
<li><b>A Check says exactly why</b>, so it can be sorted in Sage X3 by hand, with a note on the screen.</li></ol>
{fig(f, "An invoice that needs a look")}
<ol start="6">
<li><b>Farhana or Debbie creates the Matched invoices</b> in Sage X3: tick them (or Tick all Matched) and press Create.
Each one goes into Sage X3 as a purchase invoice, <b>not posted</b>: the supplier, invoice number and date from the PDF,
and each line against its delivery and PO line. Sage X3 fills in the prices, VAT and accounts from the delivery itself.
The screen shows Sage X3's invoice number, and who created it and when.</li></ol>
{fig(f, "A matched invoice ready to create")}
{fig(f, "After creating: Sage X3's number")}
<ol start="7">
<li><b>Finance checks and posts</b> each created invoice in Sage X3 (Purchasing &gt; Invoices). SDI Intelligence
never posts anything: what gets posted is always Finance's decision.</li>
<li><b>The to-do list</b> (To do / Query / Done) shows who has dealt with what. A created invoice is marked Done by itself.</li>
<li><b>A 07:50 email</b> each weekday tells James, Farhana and Debbie what's ready, what needs a check and what has no PO.</li></ol>
{fig(f, "The To-do list buttons")}"""),

        ("What it can't do today", """<ul>
<li><b>Connected to the Sage X3 test copies only.</b> Today the screen works with SDI Mig and We are SDI, and is built so it
can't write to live Sage X3 by accident. Before 4 January it has to be connected to live Sage X3, with its own Sage X3
user from Acuity, and allowed to create purchase invoices there (and nothing else). Until that's done, invoices are keyed
by hand in Sage X3.</li>
<li><b>No delivery notes in Sage X3 yet.</b> Until 4 January, Goods In books every delivery (the supplier's delivery note)
in Access, so the Sage X3 test copies have the purchase orders but nothing booked in against them. An invoice can only be
matched to what has been delivered, so in Sage X3 alone every invoice stops at "not booked in".</li>
<li><b>Different PO numbers.</b> Suppliers print the Access PO number (50xxxxx). Sage X3 gave each migrated order a new
number, so on the invoice and in Sage X3 the same order has two numbers. The screen links them through a mapping built
from the migration load.</li>
<li><b>So the test was run against Access.</b> Because of both points, I tested against Access's own orders and delivery
notes (<b>Match against Access (test)</b>), scored against what Finance keyed. That proves the reading and the matching
rules. It can't prove the three-way match inside Sage X3, which needs deliveries booked in Sage X3.</li>
<li><b>Creating in Sage X3 hasn't been done on a real delivery.</b> It has only been tried against a stand-in, because there
is nothing booked in to create against. The first real ones will be in the first days live.</li>
<li><b>Not matched, by design:</b> credit notes; invoices with no PO number; a PDF holding two invoices (save each as its
own PDF). These are keyed by hand, as now.</li>
<li><b>It creates, it doesn't post.</b> Finance posts in Sage X3.</li></ul>"""),

        ("After go-live: Access orders and Sage X3 orders side by side", """<p>For some weeks after 4 January, invoices
will arrive for orders raised in Access as well as orders raised in Sage X3. The screen handles all three kinds, so nothing
has to wait until every order is raised in Sage X3:</p>
<table><tr><th>The invoice is for</th><th>How it's matched</th><th>In Sage X3</th></tr>
<tr><td><b>An order raised in Sage X3</b> (from 4 January)</td><td>Its Sage X3 PO and the delivery Goods In books in Sage X3:
the full three-way match</td><td>Created, not posted, for Finance to post</td></tr>
<tr><td><b>An Access order still open at go-live</b>, delivered after 4 January</td><td>The Access number on the invoice is
looked up in the mapping to find the order's new Sage X3 number. Then it's matched to that PO and the delivery booked in
Sage X3</td><td>Created, not posted, as above</td></tr>
<tr><td><b>Goods delivered in Access before go-live</b>, invoiced after (received, not invoiced)</td><td>There is no delivery
in Sage X3 to match. The screen matches it against Access's final copy of the orders and delivery notes, taken at
cut-over, as in today's testing</td><td>Posted against Finance's accrual for goods received not invoiced. How depends on
how Acuity brings that accrual into Sage X3</td></tr></table>
<p>The third kind shrinks as suppliers invoice the last Access deliveries. At the 9 December count there were about 1,750
such lines.</p>"""),

        ("What I need from Finance", """<table><tr><th>Question</th><th>Why</th></tr>
<tr><td><b>Carriage not on the purchase order</b>: accept it up to an amount (for example £25), or always check?</td>
<td>11 invoices in the test stopped only for carriage of £5 to £25</td></tr>
<tr><td><b>A price below the order's</b>: take it with a note, or always check?</td>
<td>Today it's taken with a note only when the line is certainly that order line</td></tr>
<tr><td><b>Dice Display 8144</b>: the PDF shows one invoice of £249.48; Access has £498.96 keyed. Which is right?</td>
<td>The only invoice in the test whose total differed from Finance's</td></tr>
<tr><td><b>Who does what</b>: Farhana and Debbie create the Matched invoices; Finance checks and posts them</td>
<td>To confirm before 4 January</td></tr>
<tr><td><b>Goods received in Access, invoiced after go-live</b>: how should these be posted in Sage X3 against the accrual?</td>
<td>The screen will match them against Access's cut-over records. Finance and Acuity decide how they're posted</td></tr></table>"""),

        ("What can only be tested once Sage X3 is live", """<p>The real test is the three-way match inside Sage X3: the
supplier's invoice, the Sage X3 purchase order, and the delivery Goods In books in Sage X3. None of that exists until
4 January, so it can only be proven on live invoices.</p>
<p><b>The first week:</b></p>
<ol>
<li>On 4 January the test switch stops by itself. The screen matches against Sage X3's orders, with no test banner.</li>
<li>Goods In books deliveries in Sage X3. From then, invoices match against them, as Capture did.</li>
<li>Farhana or Debbie creates the Matched invoices; Finance checks and posts each one.</li>
<li>Check, No PO and Not read are handled by hand in Sage X3, with a note on the screen.</li>
<li>Each day, James compares what was created with what Finance changed, and fixes anything the same day.</li></ol>
<p>Until then, Finance carries on keying invoices in Access as now. The screen keeps reading over Christmas, and its results
can be compared with what's keyed at any time.</p>"""),
    ]
    return page("SDI Purchase Stock Invoice Match: where it stands",
                "Built and tested; what it does, what it can't do yet, and what can only be tested once Sage X3 is live · "
                "22 December 2026", cards, "SDI Intelligence · SCRUM-384 · SDI Purchase Stock Invoice Match Sage X3")


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
    p = out / "SDI_Purchase_Invoice_Match_where_it_stands.html"
    p.write_text(status(), encoding="utf-8")
    print(p, f"{p.stat().st_size / 1024:.0f} KB")
