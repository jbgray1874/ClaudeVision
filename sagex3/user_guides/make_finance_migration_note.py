"""Makes Finance_data_migration_explained.html: how the finance data moves from Access to Sage X3, how different
customer / supplier codes are handled, how part-delivered and part-invoiced orders come across, and how the
automatic reconciliation proves it to the penny (4 Dec, for Charlotte).

Charlotte, 4 Dec: "How will it work when we are migrating data with different cus/sup coding from current works
orders/sales orders etc? Also how will it migrate over part invoiced stuff? Is it covered but too complex to explain?"

Worked examples use made-up codes and numbers. The rehearsal figures are the 2 Dec cut-off loaded into SDI Mig.

    python make_finance_migration_note.py <out.html>
"""
import datetime as dt
import sys
from pathlib import Path

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "Finance_data_migration_explained.html")
TODAY = dt.date.today().strftime("%-d %B %Y")

CSS = """
:root{--y:#F5D947;--ink:#1d1e1d;--t:#1f2321;--muted:#5f6460;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;--soft:#f7f7f4;
  --g:#1e7a3a;--gb:#e3f4e8;--a:#a06400;--ab:#fff1c7;--r:#b42318;--rb:#fde2e1}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;
  --card:#1c1d1c;--soft:#222322;--g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;--r:#ff998d;--rb:#3a1d1b}}
:root[data-theme="dark"]{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;--card:#1c1d1c;--soft:#222322;
  --g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;--r:#ff998d;--rb:#3a1d1b}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--t);font:15px/1.55 'Segoe UI','Helvetica Neue',Arial,sans-serif}
header{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;border-bottom:4px solid var(--y)}
.w{max-width:1040px;margin:0 auto;padding:0 16px}header .w{padding-top:24px;padding-bottom:20px}
.brand{color:var(--y);font-weight:800;font-size:12px}h1{margin:4px 0 6px;font-size:28px;letter-spacing:-.3px}
.sub{color:#d2d4d0;margin:0}main.w{padding-top:22px;padding-bottom:40px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:18px}
h2{font-size:19px;margin:0 0 8px;display:flex;align-items:center;gap:10px}h3{font-size:15px;margin:14px 0 4px}
.n{display:inline-flex;align-items:center;justify-content:center;min-width:28px;height:28px;border-radius:8px;background:var(--ink);color:var(--y);font-weight:800}
.answer{background:var(--gb);border-left:5px solid var(--g);padding:10px 14px;border-radius:8px;margin:8px 0}
.watch{background:var(--ab);border-left:5px solid var(--a);padding:10px 14px;border-radius:8px;margin:8px 0}
ul,ol{margin:6px 0 0 20px;padding:0}li{margin:3px 0}
table{border-collapse:collapse;width:100%;font-size:14px;margin-top:6px}th,td{border-top:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}
th{background:var(--ink);color:#fff;font-weight:600}td.r,th.r{text-align:right}.tw{overflow-x:auto}
.flow{display:flex;align-items:stretch;gap:8px;flex-wrap:wrap;margin:10px 0}
.flow .b{flex:1;min-width:150px;border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:var(--soft)}
.flow .b b{display:block}.flow .ar{display:flex;align-items:center;font-size:22px;color:var(--muted)}
.ok{color:var(--g);font-weight:700}.to{color:var(--a);font-weight:700}
.muted{color:var(--muted)}footer{color:var(--muted);font-size:13px;padding:0 16px 30px}
@page{size:A4;margin:12mm}
@media print{body{background:#fff;font-size:12px}.card{border:1px solid #ddd}tr,.flow,.answer,.watch{break-inside:avoid}h2,h3{break-after:avoid}
  header,th,.n,.answer,.watch{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""

body = f"""
<section class="card"><h2>The short answer</h2>
<div class="answer"><b>Yes, it's covered, and it isn't too complex.</b> The rehearsal we loaded on 3 December showed
exactly how each part behaves, and it found three gaps. All three now have an owner.
<ul>
<li><b>Different codes:</b> every Access customer and supplier is translated to its new Sage code through one
cross-reference before anything is loaded. In the rehearsal every invoice and order line changed code that way.
Nothing is matched by hand. An account without a Sage code is held back and listed, never dropped.</li>
<li><b>Part-invoiced orders:</b> the <b>ledgers</b> bring over what has been <b>invoiced and not paid</b>; the
<b>orders</b> bring over only what has <b>not yet been delivered or received</b>. Four kinds of line fall between the
two, and each has a way through (section 4).</li>
<li><b>Works orders</b> bring over what's <b>still to make</b>. Two things don't come with them yet: the link to the
sales order, and the cost already booked (work in progress). Both are with Acuity (section 3).</li>
<li><b>Nothing goes missing silently:</b> everything open in Access either moves or is listed with its reason. The
attached workbook lists every line from the rehearsal.</li>
<li><b>The reconciliation</b> ties Access to Sage to the penny, and gives every difference a reason.</li>
</ul></div>
<div class="flow">
<div class="b"><b>1. Access at the cut-off</b>Every open invoice, order, works order and stock lot, read at one moment.</div>
<div class="ar">→</div>
<div class="b"><b>2. The load files</b>Translated to Sage codes and Sage's layout. Anything that can't go is on a Held
back list, with the reason.</div>
<div class="ar">→</div>
<div class="b"><b>3. Sage X3</b>Acuity load the files. We read back what went in.</div>
<div class="ar">→</div>
<div class="b"><b>4. Reconciled</b>Access = files = Sage, item by item. Every difference named.</div>
</div></section>

<section class="card"><h2><span class="n">1</span>What moves, and what happened in the rehearsal</h2>
<p style="margin:2px 0" class="muted">Rehearsal: Access at 2 December, 18:51, loaded into the Sage test system on
3 December.</p>
<div class="tw"><table><thead><tr><th style="width:17%">From Access</th><th style="width:30%">What comes across</th><th>In the rehearsal</th></tr></thead><tbody>
<tr><td><b>Sales ledger</b></td><td>Every open customer item: invoices, credit notes, receipts and adjustments not yet
allocated. The other side posts to holding account 999100.</td><td><b>843 items moved</b>, net £8,739,471.67. 9 items
(about £98.6k) are waiting for their customers to be set up in Sage.</td></tr>
<tr><td><b>Purchase ledger</b></td><td>Every open supplier item. The other side posts to 999200.</td><td><b>2,066
items moved</b>, net £5,362,643.00. 34 items (about £57.9k) are waiting for their suppliers.</td></tr>
<tr><td><b>Sales orders</b></td><td>Each open line, for the quantity <b>still to deliver</b></td><td><b>3,649 lines
moved</b>. 180 were held back with a reason, and 66 are waiting for their customers (section 3).</td></tr>
<tr><td><b>Purchase orders</b></td><td>Each open line, for the quantity <b>still to receive</b></td><td><b>849 lines
moved</b>. 68 were held back, and 8 are waiting for their suppliers.</td></tr>
<tr><td><b>Works orders</b></td><td>Each open works order, for the quantity <b>still to make</b></td><td><b>214
moved</b>. 472 were held back (section 3).</td></tr>
<tr><td><b>Opening stock</b></td><td>Every lot, by warehouse, at cost</td><td>Not in this load: 8,363 lots, £4,614,649.59,
waiting on Acuity's answers on locations and costs.</td></tr>
<tr><td><b>Trial balance</b></td><td>The general-ledger balances, loaded against 999100 / 999200 and the stock holding
account. That brings them back to zero and proves the ledgers equal the books.</td><td>Not yet. With Jim at
Acuity.</td></tr>
<tr><td><b>History</b></td><td>Paid invoices, finished orders and works orders</td><td>Not moved, by design: only open
items move, and the history stays in Access.</td></tr>
</tbody></table></div></section>

<section class="card"><h2><span class="n">2</span>Different customer and supplier codes</h2>
<h3>How it works</h3>
<ol>
<li><b>One cross-reference</b> holds every Access account and the Sage code it becomes: 335 customers and 742 suppliers
today. It was built as the customers and suppliers were set up in Sage, and it's checked on every run.</li>
<li><b>Every file is translated through it</b> when it's extracted: the open invoices, the sales orders and the
purchase orders.</li>
<li><b>Merged accounts:</b> where two Access accounts have become one Sage account, both load onto it and the balances
add up.</li>
<li><b>No Sage code, no load:</b> an account without a code at the cut-off is held back and listed by account, with
every item and its value. Once it's set up in Sage, its items go in as a small top-up file.</li>
</ol>
<h3>In the rehearsal</h3>
<div class="tw"><table><thead><tr><th></th><th class="r">Lines / items</th><th class="r">Accounts</th><th>Waiting for the account to be set up</th></tr></thead><tbody>
<tr><td>Sales order lines</td><td class="r">3,829</td><td class="r">98 customers</td><td>66 lines</td></tr>
<tr><td>Purchase order lines</td><td class="r">917</td><td class="r">92 suppliers</td><td>8 lines</td></tr>
<tr><td>Customer open items</td><td class="r">843</td><td class="r">79 customers</td><td>9 items, about £98.6k (the
customers added on 18 November, and 3 opened since)</td></tr>
<tr><td>Supplier open items</td><td class="r">2,066</td><td class="r">252 suppliers</td><td>34 items, about £57.9k (the
suppliers added on 18 November, and 7 opened since)</td></tr>
</tbody></table></div>
<p style="margin:6px 0 0">Every one of those rows changed from its Access code to its Sage code. None of the accounts
with open items or orders was a merged account this time.</p>
<h3>A made-up example</h3>
<div class="tw"><table><thead><tr><th>Access account</th><th>Sage code</th><th class="r">Open invoices in Access</th><th>In Sage</th></tr></thead><tbody>
<tr><td>ABC01</td><td>ABC100</td><td class="r">£12,000.00</td><td rowspan="2">ABC100: <b>£15,500.00</b> (both accounts, merged)</td></tr>
<tr><td>ABC02</td><td>ABC100</td><td class="r">£3,500.00</td></tr>
<tr><td>XYZ09 (opened last week)</td><td><i>none yet</i></td><td class="r">£800.00</td><td>Held back and listed; goes in as a top-up once XYZ09 is set up</td></tr>
</tbody></table></div>
<h3>Finding things afterwards</h3>
<ul>
<li>Each open invoice keeps its <b>Access invoice number</b>, with the order number alongside (the sales order on
customer items, the purchase order on supplier items).</li>
<li>Sage gives orders and works orders <b>new numbers</b>. Straight after the load we build a register that pairs every
Access sales order, purchase order and works order number with its Sage number, so a document can be found by either.</li>
<li>Which debtors control account a customer posts to comes from its <b>accounting code</b> in Sage. That's the list
Claire is confirming.</li>
</ul></section>

<section class="card"><h2><span class="n">3</span>Sales orders and works orders</h2>
<h3>Sales orders</h3>
<div class="tw"><table><thead><tr><th style="width:24%">Comes across</th><th>Changes on the way, or doesn't come across</th></tr></thead><tbody>
<tr><td>The customer (as its Sage code), the order date, the customer's order reference, each line's part, the quantity
<b>still to deliver</b>, the price (after any discount) and the currency</td>
<td><ul>
<li><b>New order numbers</b> in Sage. The register pairs them with the Access numbers.</li>
<li><b>Past dates:</b> Sage refuses a required or ship date in the past, so 2,897 lines had their date set to the load
day. They are listed, so Customer Services can re-date them in Sage.</li>
<li><b>Held back: 102 lines on PHANT parts.</b> Sage takes no sales lines on a phantom part. The fix is a sellable
copy of the part (some are already in Sage); with Acuity.</li>
<li><b>Held back: 57 lines on products not yet in Sage.</b> They come with December's master data.</li>
<li><b>Held back: 21 credit lines</b> (a negative value on an order). Sage needs a credit as a credit note, not as an
order line. How they're handled is to agree with Selina.</li>
<li><b>Waiting: 66 lines</b> for customers not yet set up.</li>
</ul></td></tr></tbody></table></div>
<h3>Works orders</h3>
<div class="tw"><table><thead><tr><th style="width:24%">Comes across</th><th>Doesn't come across yet, or held back</th></tr></thead><tbody>
<tr><td>The product, the BOM and route it's built on, the quantity <b>still to make</b> (ordered less made), and the
start and end dates. Works orders carry no customer in Access, so there's nothing to recode.</td>
<td><ul>
<li><b>The link to the sales order.</b> 552 of the 686 open works orders are tied to a sales order in Access, but
Acuity's works order file has no field for it, so in Sage they aren't tied yet. <b>With Acuity.</b></li>
<li><b>Cost already booked (work in progress).</b> £259,229.89 is booked on 56 open works orders (material £259,164.89,
subcontract £65.00). The works order file carries quantities, not cost, so this has to come through the trial
balance. <b>With Jim.</b></li>
<li><b>New works order numbers</b> in Sage; the register pairs them with the Access numbers.</li>
<li><b>Held back: 406 on PHANT parts</b> (Acuity's decision on phantom works orders), 14 on products not yet in Sage, and
13 with no BOM or route in Sage.</li>
<li><b>Not moved: 39 with nothing left to make.</b> They're finished, but still open in Access, so they should be closed
there.</li>
</ul></td></tr></tbody></table></div>
<h3>Purchase orders</h3>
<p style="margin:4px 0">The same as sales orders: the supplier (as its Sage code), the quantity <b>still to receive</b>
(ordered less received and rejected), the price and the currency. Past expected dates are set to the load day (156
lines). Held back: 67 lines on products not yet in Sage and 1 credit line; 8 lines are waiting for their suppliers.</p></section>

<section class="card"><h2><span class="n">4</span>Part-delivered and part-invoiced orders</h2>
<h3>What "part invoiced" means</h3>
<p style="margin:4px 0">Access records three quantities on every sales order line: <b>ordered</b>, <b>delivered</b> and
<b>invoiced</b>. An invoice is normally raised for what has been delivered, so a line for 10 can be delivered and
invoiced in stages (6, then 4), and it stays open until it's finished. A <b>part-invoiced</b> line is one where only
some of it has been invoiced so far. Purchase order lines are the same: ordered, received (less any rejected), and how
much the supplier has invoiced.</p>
<h3>How it comes across</h3>
<p style="margin:4px 0"><b>Ledgers</b> = what has been invoiced and not yet paid. <b>Orders</b> = what has not yet been
delivered (sales) or received (purchases). Each part of an order lands in exactly one place.</p>
<div class="tw"><table><thead><tr><th>A sales order line for 10, at the cut-off</th><th>In the sales ledger</th><th>On the Sage order</th></tr></thead><tbody>
<tr><td>6 delivered, 6 invoiced (not paid)</td><td>The invoice for 6</td><td>4 still to deliver</td></tr>
<tr><td>6 delivered, 6 invoiced and paid</td><td>Nothing (it's paid)</td><td>4 still to deliver</td></tr>
<tr><td>10 delivered, 10 invoiced</td><td>The invoice, if unpaid</td><td>Nothing (the line is finished)</td></tr>
</tbody></table></div>
<h3>The four kinds of line that fall between the two</h3>
<div class="tw"><table><thead><tr><th style="width:22%">Case</th><th style="width:20%">Example</th><th style="width:28%">Why it matters</th><th>How it's handled</th></tr></thead><tbody>
<tr><td><b>Delivered, not yet invoiced</b> (sales)</td><td>6 delivered, 4 invoiced</td><td>The 2 have gone but aren't on
the order or in the ledger in Sage, so there's nothing to invoice them from</td><td><b>Invoicing cut-off:</b> everything
delivered is invoiced in Access by the end of December (as Claire set out). Anything left is invoiced by hand in Sage,
from the list.</td></tr>
<tr><td><b>Invoiced ahead of delivery</b> (sales: stage or advance invoices)</td><td>4 invoiced, 2 delivered</td>
<td>The invoice is in the ledger, and the order still brings over 8 to deliver, so Sage would invoice 2 of them a second
time</td><td>Each line is listed, and marked in Sage so it isn't invoiced twice. <b>Method with Jim.</b></td></tr>
<tr><td><b>Received, not yet invoiced</b> (purchases)</td><td>6 received, 4 invoiced by the supplier</td><td>The
supplier's invoice for 2 arrives after go-live, with no receipt in Sage to match it to</td><td>Posted against the
received-not-invoiced accrual, from the list. <b>Method with Jim.</b></td></tr>
<tr><td><b>Supplier invoiced ahead of receipt</b> (deposits, pro-formas)</td><td>4 invoiced, 2 received</td><td>The
invoice is in the ledger, and the order still brings over what's to receive</td><td>When the goods arrive in Sage, the
receipt isn't matched to a second invoice</td></tr>
</tbody></table></div>
<div class="watch"><b>In the rehearsal</b> the orders were built from the delivered and received quantities only, so
these four cases weren't checked. A new read-only check now lists all four from Access, with values. We'll run it now
to see how big each is, and again at the cut-off, so as much as possible is cleared in Access before 31 December and
January has only a short list to handle by hand.</div></section>

<section class="card"><h2><span class="n">5</span>Everything that didn't move, and who closes it</h2>
<p style="margin:4px 0">The attached workbook (<b>What_did_not_move_2026-12-02.xlsx</b>) lists every line, with its
reason and value.</p>
<div class="tw"><table><thead><tr><th style="width:34%">What</th><th style="width:16%">Rehearsal</th><th>What closes it</th><th style="width:13%">Who</th></tr></thead><tbody>
<tr><td>Accounts not yet in Sage</td><td>9 customer and 34 supplier items; 66 SO and 8 PO lines</td><td>Set up the
accounts, then a top-up file</td><td>Acuity, then SDI</td></tr>
<tr><td>Products not yet in Sage</td><td>57 SO lines, 67 PO lines, 14 works orders</td><td>December's master data,
then a top-up</td><td>Acuity, then SDI</td></tr>
<tr><td>PHANT parts</td><td>102 SO lines, 406 works orders</td><td>Sellable copies, and a decision on phantom works
orders</td><td>Acuity</td></tr>
<tr><td>Works orders with no BOM or route in Sage</td><td>13</td><td>Add the BOM / route</td><td>Acuity</td></tr>
<tr><td>Works orders with nothing left to make</td><td>39</td><td>Close them in Access</td><td>Production</td></tr>
<tr><td>Credit lines on orders</td><td>21 SO, 1 PO</td><td>Raise as credit notes</td><td>SDI (Selina)</td></tr>
<tr><td>Works order ↔ sales order link</td><td>552 tied in Access</td><td>A field in the works order file, or the link
made in Sage</td><td>Acuity (Ethan)</td></tr>
<tr><td>Work in progress</td><td>£259,229.89 on 56 works orders</td><td>Through the trial balance</td><td>Jim</td></tr>
<tr><td>Part-invoiced lines (four cases)</td><td>to be sized by the new check</td><td>Section 4</td><td>Finance and
Jim</td></tr>
<tr><td>Opening stock</td><td>8,363 lots, £4,614,649.59</td><td>Acuity's answers, then the stock file from the same
cut-off</td><td>Acuity, then SDI</td></tr>
<tr><td>Trial balance</td><td>not loaded yet</td><td>Load it against the holding accounts</td><td>Jim</td></tr>
<tr><td>Past dates on orders</td><td>2,897 SO and 156 PO lines re-dated</td><td>Review and re-date in Sage</td><td>Customer
Services, Purchasing</td></tr>
<tr><td>Closed history</td><td>by design</td><td>Stays in Access</td><td>-</td></tr>
</tbody></table></div></section>

<section class="card"><h2><span class="n">6</span>The automatic reconciliation, to the penny</h2>
<div class="tw"><table><thead><tr><th style="width:26%">Check</th><th>What it proves</th><th style="width:20%">Where it stands</th></tr></thead><tbody>
<tr><td><b>Access → the files</b></td><td>Every open item and order line in Access at the cut-off is either in a load
file or listed with its reason, and the control totals tie: debtors, creditors (by type, currency and age band), orders
by currency, works orders.</td><td><span class="ok">Built</span>, used on the rehearsal</td></tr>
<tr><td><b>The files → Sage</b></td><td>What Sage actually holds, line by line, against what was sent: matched, matched
with a difference, sent but not in Sage (rejected), or in Sage but not sent. We read Sage ourselves (read-only), and
Acuity's import logs confirm.</td><td><span class="ok">Built</span> for orders and works orders; <span class="to">next</span>
for the ledger items</td></tr>
<tr><td><b>Sage → Finance's own Access reports</b></td><td>Aged debtors, aged creditors and the stock valuation, item by
item, with each difference classed: posted or paid since the cut-off (timing), on a different account (client), or on
one side only (population).</td><td><span class="ok">Built</span>, proven to the penny on Claire's 4 November
reports</td></tr>
</tbody></table></div>
<h3>Every difference gets one of these reasons</h3>
<div class="tw"><table><thead><tr><th style="width:26%">Reason</th><th>What closes it</th></tr></thead><tbody>
<tr><td>Rejected by Sage</td><td>Fixed at source and sent again</td></tr>
<tr><td>Held back on purpose</td><td>Listed with the reason; agreed by Finance, or set up and topped up</td></tr>
<tr><td>Not yet set up in Sage</td><td>Account or product set up, then a top-up file</td></tr>
<tr><td>Control account</td><td>The customer's accounting code; a transfer journal if it was wrong at the load</td></tr>
<tr><td>Currency</td><td>Sage's exchange rate against the sterling value in Access</td></tr>
<tr><td>Timing</td><td>Posted or paid between the cut-off and the moment a report was run</td></tr>
</tbody></table></div>
<p style="margin:8px 0 0">We repeat it until the only differences left are ones Finance has agreed. Then we do exactly the
same on the go-live run on 31 December.</p></section>

<section class="card"><h2><span class="n">7</span>What we need from Finance</h2>
<ol>
<li>The customer accounting codes (Claire): they decide the debtors control-account split.</li>
<li>Confirmation of the accounts deliberately left out (intercompany and similar), so they show as agreed differences.</li>
<li>The invoicing cut-off on 31 December: the last time invoices are raised in Access.</li>
<li>Decisions, with Jim, on lines invoiced ahead of delivery and on work in progress, once the check gives the
numbers.</li>
<li>How the credit lines on orders are handled (with Selina).</li>
<li>The control-account balances at the cut-off, or the trial balance, for the final tie-out.</li>
</ol></section>
"""

page = (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>Finance data migration</title>'
        f'<style>{CSS}</style></head><body><header><div class="w"><div class="brand">we.are.sdi · Sage X3 migration</div>'
        f'<h1>Moving the finance data from Access to Sage X3</h1><p class="sub">How different customer and supplier codes '
        f'are handled, how part-delivered and part-invoiced orders come across, and how we prove it to the penny. '
        f'{TODAY}.</p></div></header><main class="w">{body}</main>'
        f'<footer class="w">Sage X3 migration · finance data · {TODAY}. Examples use made-up codes and numbers.</footer>'
        f'</body></html>')
OUT.write_text(page, encoding="utf-8")
print(OUT)
