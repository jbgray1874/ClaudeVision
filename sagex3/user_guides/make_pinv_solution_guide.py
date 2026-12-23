"""SDI Purchase Stock Invoice Match: the solution for the weeks when orders are in both Access and Sage X3, and the user
guide - one page to attach to the email to Charlotte, Farhana and Debbie (23 Dec 2026, SCRUM-384). It replaces the 22 Dec
"where it stands" page.

James, 23 Dec: "it's hybrid solution where we have to be able to cover half way house where old purchase orders are in
Access we've moved to Sage. we will be getting a new set of sage x3 mapping templates from Acuity to map access SC data to
sage so that we have [the] numbers side by side that we can work off ... write up that we will be waiting on this and that
this will be the solution. so, e-mail and html detailed user guide. state that I need to do testing still and will further
update over the coming days."

The screenshots are the on-screen user guide's own (SDI_Purchase_Stock_Invoice_Match_how_to.html, built by
make_purchase_invoice_match_guide.py), taken from it by caption: a test copy with made-up suppliers. No supplier is named
here: the repo is public.

    python make_pinv_solution_guide.py [<out folder>]   ->  SDI_Purchase_Invoice_Match_solution_and_user_guide.html
"""
import base64
import html
import io
import re
import sys
from pathlib import Path

from PIL import Image

from make_walkthroughs_15dec import CSS, PORTAL

HERE = Path(__file__).parent
GUIDE = HERE / "SDI_Purchase_Stock_Invoice_Match_how_to.html"
OUT = "SDI_Purchase_Invoice_Match_solution_and_user_guide.html"
SCREEN = f"{PORTAL}/#pinvmatch"
TITLE = "SDI Purchase Stock Invoice Match: solution and user guide"

# the 21 Dec self-test (pinv_selftest.py --env mig, after a fresh Access export): every invoice read against what
# Finance keyed in Access
READ, KEYED, SAME, CHECK, NO_PO, NOT_READ, COPIES = 536, 510, 434, 64, 22, 16, 12
# legacy_numbers.py against SDI Mig, 15 Dec: open Access POs paired for certain
PAIRED, OPEN_POS = 168, 262
# access_part_invoiced_check.sql, 9 Dec: goods received in Access and not invoiced
RNI_LINES, RNI_2023, RNI_2024 = "1,749", 236, 441

EXTRA = """
nav.toc{columns:2;column-gap:28px;margin-top:4px}nav.toc a{display:block;color:#1f4fbf;text-decoration:none;padding:3px 0;break-inside:avoid}
nav.toc a:hover,nav.toc a:focus{text-decoration:underline}
h3{font-size:15.5px;margin:18px 0 4px}p{margin:8px 0}
.tag{display:inline-block;border-radius:999px;padding:1px 10px;font-size:12.5px;font-weight:700;white-space:nowrap;border:1px solid}
.ok{background:#e4f4e7;color:#17592a;border-color:#b5dcbf}.wip{background:#fff3cd;color:#6d4b00;border-color:#ecd48a}
.wait{background:#e6eefc;color:#1c3f8f;border-color:#bccff3}.live{background:#eeeeea;color:#42463f;border-color:#d3d4ce}
.start{background:var(--ink);color:#fff;border-radius:10px;padding:10px 14px;text-align:center;font-weight:600}
.start span{color:#d2d4d0;font-weight:400}.down{text-align:center;color:var(--muted);font-size:20px;line-height:1.3}
.routes{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.route{border:1px solid var(--line);border-top:4px solid var(--y);border-radius:10px;padding:12px 14px;background:#fcfcfa}
.route h4{margin:0 0 2px;font-size:15px}.route dl{margin:8px 0 0}.route dt{color:var(--muted);font-size:12.5px;margin-top:8px}
.route dd{margin:0}.scroll{overflow-x:auto}.scroll table{min-width:640px}.scroll table.fit{min-width:0}
.num{text-align:right;font-variant-numeric:tabular-nums}td.gap{color:var(--muted)}
.step{display:flex;gap:10px;margin:18px 0 6px}.step b.i{flex:0 0 26px;height:26px;border-radius:50%;background:var(--y);color:var(--ink);text-align:center;line-height:26px}
.step div{padding-top:2px}
@media(max-width:760px){.routes{grid-template-columns:1fr}nav.toc{columns:1}h1{font-size:23px}.card{padding:16px}}
"""

TAG = {"ok": "Built", "wip": "Built, still to test", "wait": "Waiting for Acuity", "live": "Needs live Sage X3"}


def tag(kind, text=None):
    return f'<span class="tag {kind}">{text or TAG[kind]}</span>'


def figures():
    """{caption: the guide's <figure> markup}."""
    h = GUIDE.read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r"<figure.*?</figure>", h, re.S):
        cap = re.search(r"<figcaption>(.*?)</figcaption>", m.group(0), re.S)
        if cap:
            out[re.sub(r"<[^>]+>", "", cap.group(1)).strip()] = m.group(0)
    return out


def step(n, text):
    return f'<div class="step"><b class="i">{n}</b><div>{text}</div></div>'


def cards():
    figs = figures()

    def fig(starts, cap, top=None):
        hits = [f for c, f in figs.items() if c.startswith(starts)]
        if len(hits) != 1:
            raise SystemExit(f"STOP: {len(hits)} screenshots in the guide start '{starts}' - rebuild the guide or fix it here")
        src = re.search(r'src="(data:[^"]+)"', hits[0]).group(1)
        if top:         # the first `top` pixels only: the 9 Dec picture's lower half says creating isn't built yet
            im = Image.open(io.BytesIO(base64.b64decode(src.split(",", 1)[1]))).convert("RGB")
            buf = io.BytesIO()
            im.crop((0, 0, im.width, top)).save(buf, "JPEG", quality=88, optimize=True)
            src = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        return f'<figure><img src="{src}" alt="{html.escape(cap)}"><figcaption>{cap}</figcaption></figure>'

    pct = round(100 * SAME / KEYED)
    return [
        ("where", "Where it stands", f"""
<p>This screen reads the supplier invoices Finance saves, matches each one to its purchase order and to the delivery Goods In
booked in, and creates the matched ones in Sage X3 for Finance to check and post. It replaces Capture and Access's Purchase
Invoice Register.</p>
<p><b>I'm still testing it.</b> This page describes the solution and how to use it, and I'll update it over the coming days
as the open parts are finished.</p>
<div class="scroll"><table><tr><th>Part</th><th>Status</th><th>Detail</th></tr>
<tr><td><b>Reading invoices and the matching rules</b></td><td>{tag("ok", "Built and tested")}</td><td>Tested on {READ} real invoices against
Access's orders and deliveries. Of the {KEYED} Finance had keyed, {SAME} ({pct}%) matched exactly as keyed</td></tr>
<tr><td><b>Creating matched invoices in Sage X3</b></td><td>{tag("wip")}</td><td>Tried with a stand-in for Sage X3.
Not yet done against a real delivery in a Sage X3 test copy</td></tr>
<tr><td><b>Access orders that have moved to Sage X3</b></td><td>{tag("wait")}</td><td>Works now from our own list of old and new
order numbers, which isn't complete. Acuity's mapping will complete it (section 3)</td></tr>
<tr><td><b>Goods received in Access before go-live, invoiced after</b></td><td>{tag("wip")}</td><td>Built on 23 December and tested on made-up invoices. Next, a trial on
real ones (section 7)</td></tr>
<tr><td><b>Connection to live Sage X3</b></td><td>{tag("wip", "To do before 4 January")}</td><td>Today the screen is connected to the Sage X3
test copies only</td></tr>
<tr><td><b>The full match inside Sage X3</b></td><td>{tag("live")}</td><td>Needs Goods In to be booking deliveries in Sage X3, from
4 January</td></tr></table></div>
<div class="where">The screen: <a href="{SCREEN}">{SCREEN}</a>, or <b>SDI Purchase Stock Invoice Match Sage X3</b> in the SDI
Intelligence menu.</div>"""),

        ("solution", "The solution: one screen for Access orders and Sage X3 orders", f"""
<p>Sage X3 takes over on 4 January, but supplier invoices won't change over on the same day. For some weeks they'll arrive for
orders raised in Access as well as orders raised in Sage X3. Two things make the Access ones harder:</p>
<ul><li><b>The order has two numbers.</b> The supplier prints the Access number (50xxxxx). Sage X3 gave the same order a new one
(POH-...).</li>
<li><b>Only what was still to come has moved.</b> Goods already delivered stay in Access, so Sage X3 has no delivery to match
their invoice to.</li></ul>
<p>So the screen works out which kind of invoice it has, and matches it in the right place:</p>
<div class="start">Supplier's invoice PDF<br><span>Which order number is on it, and where were the goods booked in?</span></div>
<div class="down" aria-hidden="true">↓</div>
<div class="routes">
<div class="route"><h4>A. Sage X3 order</h4>Raised in Sage X3 from 4 January
<dl><dt>Order number</dt><dd>Sage X3's own, printed on the invoice</dd>
<dt>Matched against</dt><dd>The Sage X3 order and the delivery booked in Sage X3</dd>
<dt>In Sage X3</dt><dd>Created, not posted, for Finance to post</dd>
<dt>Status</dt><dd>{tag("ok")} {tag("live")}</dd></dl></div>
<div class="route"><h4>B. Access order, delivered after go-live</h4>Still open on 4 January, so it moved to Sage X3
<dl><dt>Order number</dt><dd>The Access number is looked up in the mapping to find the Sage X3 number</dd>
<dt>Matched against</dt><dd>The Sage X3 order and the delivery booked in Sage X3</dd>
<dt>In Sage X3</dt><dd>Created, not posted, for Finance to post</dd>
<dt>Status</dt><dd>{tag("ok")} {tag("wait")}</dd></dl></div>
<div class="route"><h4>C. Goods received in Access before go-live</h4>Delivered before 4 January, invoiced after
<dl><dt>Order number</dt><dd>The Access number, as printed</dd>
<dt>Matched against</dt><dd>A final copy of Access's orders and delivery notes, taken when Access stops. Read-only</dd>
<dt>In Sage X3</dt><dd>Entered by hand against Finance's accrual for goods received but not invoiced. The screen lists what to enter. How it's
posted is still to be agreed</dd>
<dt>Status</dt><dd>{tag("wip")}</dd></dl></div></div>

<h3>One order can be in both systems</h3>
<p>An order part-delivered at go-live is split: the delivered part stays in Access and the rest moves to Sage X3. With both
systems' numbers side by side, the whole order can be seen in one place. An example, with made-up numbers:</p>
<div class="scroll"><table class="fit"><tr><th></th><th>In Access</th><th>In Sage X3</th></tr>
<tr><td><b>Purchase order number</b></td><td>5099001</td><td>POH-S01A000456</td></tr>
<tr><td><b>Ordered</b> (100 in all)</td><td>100</td><td>40, the part still to come</td></tr>
<tr><td><b>Delivered</b></td><td>60 before go-live, delivery note 24011</td><td>40 after go-live, delivery note 24387</td></tr>
<tr><td><b>Invoiced before go-live</b></td><td>40, supplier's invoice 7101</td><td class="gap">None</td></tr>
<tr><td><b>Awaiting invoice</b></td><td><b>20</b>, matched to Access's final copy (C)</td><td><b>40</b>, matched to the Sage X3 delivery (B)</td></tr></table></div>
<ul><li>An invoice for the <b>20</b> will be matched to Access's delivery.</li>
<li>An invoice for the <b>40</b> will be matched to the Sage X3 delivery, and created in Sage X3.</li>
<li>One invoice for <b>all 60</b> will show as a Check that gives both quantities, for Finance to enter by hand.</li>
<li>If an invoice could be for either delivery, and its delivery note doesn't say, it's a Check too. The screen never guesses.</li></ul>
<p>Three safeguards stop anything being paid twice:</p>
<ul><li>An invoice number already in Sage X3 for that supplier is always stopped, including the open invoices brought over from
Access.</li>
<li>An invoice already entered in Access before go-live is stopped too, and marked Done.</li>
<li>Once an invoice is matched to an Access delivery (C), that quantity counts as used. A second invoice for the same goods shows as
a Check, and names the first one.</li></ul>
<p>C gets smaller as suppliers invoice their last Access deliveries. On 9 December there were {RNI_LINES} order lines received
and not yet invoiced.</p>"""),

        ("mapping", "The mapping we're waiting for from Acuity", f"""
<p>Acuity are sending a new set of Sage X3 mapping templates, which link the Access Supply Chain data to Sage X3. <b>This is
what the solution will work from.</b> It puts each system's numbers side by side, so an invoice quoting an Access number leads
straight to the right record in Sage X3.</p>
<div class="scroll"><table><tr><th>We need, for every record moved</th><th>From Access</th><th>From Sage X3</th><th>What it's for</th></tr>
<tr><td><b>Purchase orders</b></td><td>Order number and line</td><td>Order number and line (POH-...)</td><td>Finding the Sage X3 order from
the number the supplier prints</td></tr>
<tr><td><b>Supplier invoices</b></td><td>Supplier's invoice number and Access's reference</td><td>Sage X3's invoice number</td><td>Seeing
what's already in Sage X3, and tracing any invoice in either system</td></tr></table></div>
<h3>What we have until it arrives</h3>
<p>Nothing in Sage X3 says which Access order an order came from. So we built our own list, by comparing supplier, date, lines
and quantities. In the SDI Mig test copy on 15 December it paired <b>{PAIRED} of the {OPEN_POS}</b> open Access orders for certain. For
others, where there are possible orders, the screen picks the one that best fits the invoice's parts, prices and quantities, and says so on the
invoice.</p>
<h3>When it arrives</h3>
<ol><li>I load it into the screen in place of our own list.</li>
<li>I check that every open Access order has a Sage X3 order, and the other way round.</li>
<li>I run the real invoices through again and compare the results.</li>
<li>I send Finance the updated results and this guide.</li></ol>
<p><b>The mapping has to come from the live load.</b> Sage X3 gives new numbers every time data is loaded, so a mapping made
from a test copy won't fit live. If it isn't here by 4 January, I'll rebuild our own list straight after the live load. Any
order that can't be found shows as <b>No PO</b> with the reason, and is keyed by hand.</p>"""),

        ("use", "Using the screen, step by step", f"""
<p class="muted">The pictures are from a test copy with made-up suppliers.</p>
{step(1, "<b>Save the supplier's PDF in the PL Invoices folder</b>, as you do today. Save each invoice as its own PDF. The screen looks every 15 minutes and reads anything saved in the last 14 days.")}
{step(2, "<b>Open the screen and look at What's happening.</b> It shows what's being read, what's next, and how many invoices are at each step. Every number is a button: click it to list those invoices.")}
{fig("What's happening", "What's happening: from the saved PDF on the left to created in Sage X3 on the right.")}
{step(3, "<b>Look down the list.</b> Each invoice has a result: Matched, Check, No PO or Not read. <b>PO on invoice</b> is the number the supplier printed, and <b>Sage X3 PO</b> is the order it was matched to. For an Access order, that's the two numbers side by side.")}
{fig("Each invoice with its result", "The list. The second invoice quotes Access order 5029998, which is POH-S01A000123 in Sage X3.")}
{step(4, "<b>Click an invoice to open it.</b> The PDF is on the left. On the right, each line is shown beside its order line and the delivery it matched, with a tick for each check.")}
{fig("A matched invoice (the Access example on Sage X3)", "A matched invoice: part, price, delivery and delivery note all agree.", 560)}
{step(5, "<b>Work the Checks.</b> The yellow box says exactly why it stopped. Section 5 says what to do for each reason. Many clear by themselves, for example when Goods In books the delivery.")}
{fig("An invoice that needs a look", "A Check: the price differs, more is invoiced than was booked in, and carriage isn't on the order.")}
{step(6, "<b>Create the Matched ones.</b> Press Tick all Matched, or tick the ones you want, then Create ticked in Sage X3. Type how many you're creating, to confirm. You can also create one at a time from the open invoice.")}
{fig("A matched invoice ready to create", "What will go into Sage X3: supplier, invoice number and date, and each line against its delivery and order.")}
{fig("After creating: Sage X3's number", "Afterwards: Sage X3's own number for the invoice, who created it and when.")}
{step(7, "<b>Check and post in Sage X3</b> (Purchasing &gt; Invoices). The screen never posts. That's always Finance's decision.")}
{step(8, "<b>Keep the to-do list straight.</b> Mark each invoice To do, Query or Done, with a note. Everyone sees the same list. Created invoices are marked Done for you.")}
{fig("The To-do list buttons", "The To do, Query and Done buttons show one kind at a time.")}
<p>A <b>07:50 email</b> each weekday lists what's ready to create, what needs a check and what has no order. It goes to Farhana,
Debbie and me.</p>"""),

        ("results", "What each result means, and what to do", f"""
<div class="scroll"><table><tr><th>Result</th><th>Why</th><th>What to do</th></tr>
<tr><td><b>Matched</b></td><td>Every line is on the order at the right price, delivered and not yet invoiced</td><td>Create it, then post it in Sage X3</td></tr>
<tr><td><b>Matched - in Access</b></td><td>From 4 January: the goods were received in Access before go-live, and everything agrees (C)</td><td>Open it to see what to
enter, enter it by hand in Sage X3 against the accrual, then mark it Done</td></tr>
<tr><td><b>Check</b></td><td>The price differs from the order's</td><td>Ask the buyer or supplier. If the order is corrected in Sage X3, it turns Matched by itself</td></tr>
<tr><td><b>Check</b></td><td>The goods aren't booked in yet</td><td>Ask Goods In. It turns Matched once they book the delivery</td></tr>
<tr><td><b>Check</b></td><td>More is invoiced than is awaiting invoice</td><td>Ask the supplier: a part delivery, or charged too much</td></tr>
<tr><td><b>Check</b></td><td>Already invoiced, already in Sage X3, or read twice</td><td>Don't pay it twice. Confirm it's a copy and mark it Done</td></tr>
<tr><td><b>Check</b></td><td>Carriage isn't on the order</td><td>Finance's rule to decide (section 8). Until then, key it by hand</td></tr>
<tr><td><b>Check</b></td><td>Credit note, or two invoices in one PDF</td><td>Key a credit note by hand. Save each invoice as its own PDF</td></tr>
<tr><td><b>No PO</b></td><td>No order number on the invoice: leases, utilities, services</td><td>Key it by hand, as today</td></tr>
<tr><td><b>No PO</b></td><td>An Access order number with no Sage X3 order found</td><td>See the table below</td></tr>
<tr><td><b>Not read</b></td><td>A statement, a remittance, a second copy, or a poor scan</td><td>Mark it Done, or key it by hand if it is an invoice</td></tr></table></div>
<h3>After 4 January: invoices quoting an Access order number</h3>
<div class="scroll"><table><tr><th>What you see</th><th>What it means</th><th>What to do</th></tr>
<tr><td><b>Matched</b>, with a Sage X3 PO beside the Access number</td><td>The order moved, and the goods were booked in Sage X3 (B)</td><td>Create it as normal</td></tr>
<tr><td><b>Matched</b>, with a note that it's one of several possible Sage X3 orders</td><td>Our own list couldn't be certain</td><td>Check it's the right order before creating it. The mapping will end these</td></tr>
<tr><td><b>Matched - in Access</b></td><td>The goods were received in Access before 4 January (C)</td><td>Enter it by hand against the accrual, from the list on the
screen, then mark it Done</td></tr>
<tr><td><b>Check</b>: could be for either delivery, or covers goods from both systems</td><td>The order was part-delivered at go-live</td><td>Look at the paper delivery note, and enter
it by hand</td></tr>
<tr><td><b>Check</b>: already entered in Access before go-live</td><td>Finance keyed it in Access</td><td>Nothing. It's marked Done, unless the totals differ</td></tr>
<tr><td><b>Check</b>: goods aren't booked in yet</td><td>The order moved, but neither system has a delivery awaiting invoice</td><td>Ask Goods In</td></tr>
<tr><td><b>No PO</b></td><td>The order number isn't in Sage X3, our list or Access</td><td>Check the number with the supplier or the buyer</td></tr></table></div>"""),

        ("limits", "What it can't do yet", f"""
<ul><li><b>It isn't connected to live Sage X3.</b> It works with the two Sage X3 test copies, and is built so that it can't write to
live by accident. Before 4 January it needs connecting to live, allowed to create purchase invoices.</li>
<li><b>Goods received in Access before go-live (C)</b> are matched, but not created in Sage X3. Finance enters them by hand until
we've agreed how they're posted against the accrual.</li>
<li><b>Our own list of order numbers isn't complete</b> until Acuity's mapping arrives.</li>
<li><b>The match inside Sage X3 is unproven.</b> Goods In books real deliveries in Access until 4 January, so the test copies
don't hold the deliveries that these invoices are for.</li></ul>
<p>Some things are left to Finance on purpose: credit notes, invoices with no order number, and posting.</p>"""),

        ("testing", "The testing I still have to do", f"""
<div class="scroll"><table><tr><th>Test</th><th>When</th><th>What it proves</th></tr>
<tr><td><b>Compare again with what Finance has keyed</b></td><td>Over the coming days</td><td>That results hold on the newest invoices</td></tr>
<tr><td><b>Create an invoice in a Sage X3 test copy</b>, against a trial delivery booked there</td><td>Before 4 January</td><td>That Sage X3 accepts it, with the right
prices, VAT and accounts. I'll ask Finance to look at the result</td></tr>
<tr><td><b>Goods received in Access (C)</b>, on real invoices: with a copy of Access as if it had stopped on an earlier day, compared with what
Finance has keyed since</td><td>Before 4 January</td><td>That invoices for
earlier deliveries match, and nothing can be matched twice</td></tr>
<tr><td><b>Acuity's mapping</b></td><td>When it arrives</td><td>That every open Access order leads to its Sage X3 order</td></tr>
<tr><td><b>The live connection</b></td><td>Before 4 January</td><td>That the screen can read live Sage X3, and create purchase invoices there</td></tr>
<tr><td><b>The full match in live Sage X3</b></td><td>From 4 January</td><td>Invoice, order and delivery all in Sage X3, on real invoices</td></tr></table></div>
<h3>The first week live</h3>
<ol><li>Goods In books deliveries in Sage X3, typing the <b>supplier's delivery note number</b> each time. That number ties the invoice to
the delivery.</li>
<li>Farhana or Debbie creates the Matched invoices, and Finance checks and posts each one.</li>
<li>Check, No PO and Not read are handled by hand, with a note on the screen.</li>
<li>Each day I compare what was created with anything Finance had to change, and fix the cause.</li></ol>
<p><b>Until 4 January, please carry on keying invoices in Access as now.</b></p>"""),

        ("finance", "What I need from Finance", f"""
<div class="scroll"><table><tr><th>Question</th><th>Why it matters</th></tr>
<tr><td><b>Goods received in Access, invoiced after go-live:</b> how should these be posted in Sage X3 against the accrual?</td><td>It decides how these are entered, and whether the
screen can ever create them. It may need Acuity too</td></tr>
<tr><td><b>Old lines received and never invoiced:</b> can any be closed in Access before 4 January?</td><td>Of the {RNI_LINES} lines, {RNI_2023} are from 2023 and {RNI_2024} from 2024.
Closing them leaves fewer to match against</td></tr>
<tr><td><b>Carriage that isn't on the order:</b> accept it up to an amount, say £25, or always check it?</td><td>11 of the test invoices stopped only for carriage
of £5 to £25</td></tr>
<tr><td><b>A price lower than the order's:</b> take it with a note, or always check it?</td><td>Today it's taken with a note, and only when the line is certainly that order line</td></tr>
<tr><td><b>Supplier invoice 8144:</b> the PDF shows £249.48, but £498.96 is keyed in Access. Which is right?</td><td>It's the only test invoice whose total
differed from Finance's. The screen stopped it as a Check</td></tr>
<tr><td><b>Who does what:</b> Farhana and Debbie create the Matched invoices, and Finance checks and posts them. Is that right?</td><td>To settle before 4 January</td></tr></table></div>"""),
    ]


def build():
    cs = cards()
    toc = "".join(f'<a href="#{i}">{n}. {html.escape(h)}</a>' for n, (i, h, _) in enumerate(cs, 1))
    body = "".join(f'<section class="card" id="{i}"><h2><span class="n">{n}</span>{h}</h2>{c}</section>'
                   for n, (i, h, c) in enumerate(cs, 1))
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
            f'initial-scale=1"><title>{TITLE}</title><style>{CSS}{EXTRA}</style></head><body>'
            f'<header><div class="w"><div class="brand">we.are.sdi · SDI Intelligence · Sage X3</div><h1>{TITLE}</h1>'
            '<p class="sub">Matching supplier invoices while purchase orders move from Access to Sage X3 · 23 December 2026 · '
            'testing still under way</p></div></header><main class="w">'
            f'<section class="card"><nav class="toc" aria-label="Contents">{toc}</nav></section>{body}</main>'
            '<footer class="w">SDI Intelligence · SCRUM-384 · for Charlotte Blackwell, Farhana and Debbie Marshall</footer></body></html>')


if __name__ == "__main__":
    p = (Path(sys.argv[1]) if len(sys.argv) > 1 else HERE) / OUT
    p.write_text(build(), encoding="utf-8")
    print(p, f"{p.stat().st_size / 1024:.0f} KB")
