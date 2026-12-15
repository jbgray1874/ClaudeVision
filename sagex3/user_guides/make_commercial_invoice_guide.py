"""Makes Commercial_Invoices_how_to.html: Lee's step-by-step guide to the portal's Commercial Invoices screen, with the
screenshots built in (made on a test copy with the screen's Demo lines - no real customer, part or price).

    python make_commercial_invoice_guide.py <folder with 0_page_top.png .. 4_preview.png, 5_past_invoices.png> <out.html>
"""
import base64
import html
import sys
from pathlib import Path

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
img = lambda n: "data:image/png;base64," + base64.b64encode((D / n).read_bytes()).decode()
fig = lambda n, cap, alt: f'<figure><img src="{img(n)}" alt="{html.escape(alt)}"><figcaption>{cap}</figcaption></figure>'
page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Commercial Invoices - how to use it</title>
<style>
:root{{--y:#F5D947;--ink:#1d1e1d;--t:#1f2321;--muted:#5f6460;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;color-scheme:light}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--t);font:15px/1.55 'Segoe UI','Helvetica Neue',Arial,sans-serif}}
header{{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;border-bottom:4px solid var(--y)}}
.w{{max-width:1040px;margin:0 auto;padding:0 20px}}header .w{{padding-top:24px;padding-bottom:20px}}
.brand{{color:var(--y);font-weight:800;font-size:12px}}h1{{margin:4px 0 6px;font-size:28px;letter-spacing:-.3px}}
.sub{{color:#d2d4d0;margin:0}}main.w{{padding-top:22px;padding-bottom:40px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:18px}}
h2{{font-size:18px;margin:0 0 6px;display:flex;align-items:center;gap:10px}}
.n{{display:inline-flex;align-items:center;justify-content:center;min-width:28px;height:28px;border-radius:8px;background:var(--ink);color:var(--y);font-weight:800;font-size:14px}}
.where{{background:#f7f7f4;border-left:4px solid var(--y);padding:8px 12px;border-radius:6px;margin:8px 0}}
figure{{margin:12px 0 4px}}figure img{{width:100%;height:auto;border:1px solid var(--line);border-radius:10px;display:block}}
figcaption{{color:var(--muted);font-size:13px;margin-top:6px}}ul,ol{{margin:6px 0 0 20px;padding:0}}li{{margin:3px 0}}
.state{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:8px}}
.state div{{border:1px solid var(--line);border-radius:10px;padding:10px 12px}}.state .t{{display:block;font-weight:700}}
.glance{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}.glance>div{{border:1px solid var(--line);border-radius:10px;padding:10px 12px}}
.glance .t{{display:block;font-weight:700;margin-bottom:2px}}.glance ul{{margin:4px 0 0 18px}}.glance li{{margin:2px 0}}
@media (max-width:700px){{.glance{{grid-template-columns:1fr}}}}
.ok{{border-top:4px solid #1e7a3a!important}}.next{{border-top:4px solid #a06400!important}}.later{{border-top:4px solid #8a8f8b!important}}
@media (max-width:700px){{.state{{grid-template-columns:1fr}}}}
.q{{background:#fff8d6;border:1px solid #efd77a}}.q ol li{{margin:7px 0}}.muted{{color:var(--muted)}}
footer{{color:var(--muted);font-size:13px;padding:0 20px 30px}}
@page{{size:A4;margin:12mm}}
@media print{{body{{background:#fff;font-size:12.5px}}.card{{break-inside:avoid;border:0;padding:0 0 10px}}figure{{break-inside:avoid}}header{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}}}
</style></head><body>
<header><div class="w"><div class="brand">we.are.sdi · Shipping</div><h1>Commercial Invoices: how to use it</h1>
<p class="sub">Today's Access commercial invoice, rebuilt on Sage X3, with several pick notes on one invoice. A step-by-step guide for testing. 1 December 2026.</p></div></header>
<main class="w">
<section class="card"><h2>Where it stands</h2>
<div class="state"><div class="ok"><span class="t">Ready to try now</span>The whole screen, with <b>Demo</b> (made-up) lines: pick notes, shipment details, checks, print / PDF, Excel, and past invoices saved in K:\Logistics\Commercial Invoices.</div>
<div class="next"><span class="t">Next</span>Real pick tickets and deliveries from <b>We are SDI</b>, the Sage X3 test system, read the same way Live Orders and Estimating use it.</div>
<div class="later"><span class="t">From go-live (4 January)</span>Your commercial invoices made from live Sage X3, with several pick notes on one invoice.</div></div>
<p style="margin:10px 0 0"><b>Nothing changes for you yet:</b> keep making commercial invoices in Access as normal until the end of the year. This screen is for testing only and has no link to Access.</p>
<p class="muted" style="margin:6px 0 0">The screen reads Sage X3 and never changes it. It only saves the invoice (PDF, Excel and its data) in K:\Logistics\Commercial Invoices. It works the way today's Access commercial invoice does, so nothing about the invoice itself should feel new.</p></section>
<section class="card"><h2>At a glance</h2>
<p><b>Where:</b> SDI Intelligence, <b>http://10.0.0.5:8071</b> → <b>Commercial Invoices</b> (in the menu, under Estimate → X3).</p>
<div class="glance">
<div><span class="t">Pick notes</span><ul>
<li>As many as you like: one per line, commas, or a range (40015360-40015365), up to 500.</li>
<li>Green = found, red = not found.</li>
<li>The customer's other picked, not-yet-invoiced pick notes are offered to add, as Access does today.</li></ul></div>
<div><span class="t">Shipment details</span><ul>
<li>Invoice no, collection date, raised by, pallets and pallet weight (25 kg).</li>
<li>Shipped by, Incoterms (the customer's own, e.g. DDP), EORI, reason for sale.</li>
<li>Delivery address from the order, invoice address from the customer, consignee SDI.</li>
<li>Materials used filled in from the parts.</li>
<li>Remembered per customer: EORI, shipped by, Incoterms, reason, statement.</li></ul></div>
<div><span class="t">Lines and checks</span><ul>
<li>Pick note, sales order, customer PO, part, commodity code, origin, quantity, weight, value (order currency).</li>
<li>Missing details show amber and can be typed in. Untick a line to leave it off. Carriage is never pulled through (Lee, 2 Dec).</li>
<li>Stops for more than one customer. Warns for several delivery addresses, mixed currencies, missing customs details, no EORI.</li></ul></div>
<div><span class="t">The invoice</span><ul>
<li>Preview in the same layout as today's Access invoice. Print or save as PDF (A4 landscape).</li>
<li>Gross weight = lines + pallets × pallet weight.</li>
<li>Saved as a PDF and an Excel copy in <b>K:\Logistics\Commercial Invoices</b> (test ones in its <b>Test</b> folder), with a running list of every invoice.</li>
<li><b>Past invoices:</b> search by invoice, pick note, sales order, customer, PO or part; open one to reprint it, or get its PDF or Excel.</li></ul></div>
</div></section>
<section class="card"><h2>Before you start</h2>
<ol><li>Open <b>SDI Intelligence</b> (<b>http://10.0.0.5:8071</b>) and choose <b>Commercial Invoices</b> from the menu.</li>
<li>Until Sage X3 is connected to the screen, the <b>Read from</b> box is set to <b>Demo (made-up lines)</b>. Any pick note number you type gives made-up lines, so you can try every step.</li></ol>
{fig("0_page_top.png", "The Commercial Invoices screen: pick notes on the left, shipment details on the right.", "The Commercial Invoices screen")}
</section>
<section class="card"><h2><span class="n">1</span> Type the pick notes</h2>
<ul><li>One per line, or separated by commas.</li><li>A range: <b>40015360-40015365</b> (up to 500 at once).</li>
<li>Press <b>Find the lines</b>. Each pick note shows as a chip: <b>green</b> = found, <b>red</b> = not found.</li></ul>
<div class="where">You choose which pick notes go on the invoice; there's no limit to how they're grouped. Each pick note keeps its own lines and sales order.</div>
<div class="where"><b>The customer's other pick notes:</b> like today's Access commercial invoice, the screen looks for the same customer's other pick notes that are picked and not yet invoiced, and offers them in a box under the pick notes. Click one to add it, or <b>Add all</b>. Nothing is added unless you click.</div>
{fig("1_picks.png", "One pick note and a range, found (the carriage line left off automatically) - and the customer's other picked, not-yet-invoiced pick notes offered underneath.", "Pick notes typed and found, with the other pick notes offered")}
</section>
<section class="card"><h2><span class="n">2</span> Fill the shipment details</h2>
<ul><li><b>Invoice no</b>: the first pick note, unless you type another.</li>
<li><b>Collection date</b>, <b>Raised by</b>, <b>Number of pallets</b> and <b>Pallet weight</b> (25 kg each by default). The gross weight is the lines' weight plus pallets × pallet weight, as in Access (e.g. 6,127 kg + 33 × 25 kg = 6,952 kg).</li>
<li><b>Shipped by</b>, <b>Incoterms</b> (DDP by default), <b>EORI</b> and <b>Reason for sale</b> (Point of Sale Goods by default).</li>
<li><b>Materials used</b> fills itself in from the parts (metal, joinery, acrylic), as on today's Access invoice. You don't need to type it.</li>
<li><b>Delivery</b> and <b>invoice addresses</b> come from the order. <b>Consignee</b> starts as SDI. All three can be changed.</li>
<li><b>Customs statement and bank details</b>: printed at the foot (e.g. the Regime 40 statement and the clearance agent).</li></ul>
<div class="where">The EORI, shipped by, Incoterms, reason and statement are <b>remembered for each customer</b>, so the next invoice for that customer starts with them filled in.</div>
{fig("2_shipment.png", "Shipment details filled in (sample values).", "Shipment details form")}
</section>
<section class="card"><h2><span class="n">3</span> Check the lines</h2>
<ul><li>The tiles at the top count the pick notes, sales orders and lines, and give the net and gross weight and the value.</li>
<li>A missing <b>commodity code</b>, <b>country of origin</b>, <b>weight</b> or <b>value</b> shows with an amber box. Type it in. It's used on this invoice only.</li>
<li><b>Untick</b> a line to leave it off (it greys out and drops out of the totals).</li>
<li><b>Carriage</b> is never pulled through: the invoice covers the physical goods only, so carriage lines are left off automatically and the screen says how many it left off.</li>
<li>The checks underneath:
  <ul><li><b>Stop</b> (can't make the invoice): pick notes for more than one customer, or no lines.</li>
  <li><b>Warning</b> (you can still go on): several delivery addresses, mixed currencies, missing customs data, no EORI.</li></ul></li></ul>
{fig("3_lines_checks.png", "One commodity code missing (amber box and a warning), and the last line unticked. Carriage never appears - it is left off automatically.", "Lines with checks")}
</section>
<section class="card"><h2><span class="n">4</span> Preview and print</h2>
<ul><li>Press <b>👁 Preview / print</b> to see the invoice, laid out like the Access report.</li>
<li><b>🖨 Print / save as PDF</b> prints it on A4 landscape. To make a PDF, choose "Save as PDF" as the printer.</li>
<li><b>✕ Close</b> takes you back to change anything.</li></ul>
{fig("4_preview.png", "The invoice preview: header, addresses, Incoterms / EORI, the lines and totals.", "Invoice preview")}
</section>
<section class="card"><h2><span class="n">5</span> Make the invoice</h2>
<ul><li>Press <b>Make the invoice</b>. It's saved as a <b>PDF</b>, an <b>Excel</b> copy and its data in <b>K:\Logistics\Commercial Invoices</b>. The message under the button says where.</li>
<li>Until go-live, everything goes in the <b>Test</b> folder there. From go-live, real invoices go in a folder for each year.</li>
<li>A running list of every invoice made (<b>Commercial invoices list.xlsx</b>) is kept in the same place: number, date, customer, pick notes, sales orders, POs, weights, value and who raised it.</li></ul>
<h3 style="margin:14px 0 4px;font-size:15px">Finding an invoice again: Past invoices</h3>
<ul><li>At the bottom of the screen, <b>Past invoices</b> lists every invoice made, newest first.</li>
<li><b>Search</b> by invoice number, pick note, sales order, customer, customer PO or part. Type several words to narrow it down. You can also pick the dates made, and show <b>Real</b>, <b>Test</b> or <b>All</b>.</li>
<li><b>Open</b> shows the invoice to print it again. <b>PDF</b> and <b>Excel</b> download its copies.</li>
<li><b>📋 Copy path</b> copies the folder's address, to paste into File Explorer.</li></ul>
{fig("5_past_invoices.png", "Past invoices: search, then open one to reprint it, or get its PDF or Excel. Test invoices are marked Test.", "Past invoices list with search")}
</section>
<section class="card"><h2>What to try</h2>
<ol><li>A single pick note, then a list, then a range.</li>
<li>Fill the shipment details as you would for a real shipment.</li>
<li>Clear a commodity code and see the warning, then type it back.</li>
<li>Untick a line and check the totals change.</li>
<li>Preview, then save as PDF. Compare it with one of today's Access commercial invoices.</li>
<li>Make the invoice, then find it under Past invoices by one of its pick notes, open it, and download the PDF and Excel. Look for it in K:\Logistics\Commercial Invoices\Test too.</li>
<li>Make a second invoice for the same customer and check your details were remembered.</li></ol>
<p class="muted">Test invoices made in Demo show "Demo Customer GmbH", so they're easy to tell apart.</p>
</section>
<section class="card"><h2>Where the details come from</h2>
<p>In Sage X3, the equivalents of where today's Access invoice gets them:</p>
<ul><li><b>Weight per unit and commodity code</b>: the product record. Where Sage X3's product has no commodity code, the code Access holds for the part is used.</li><li><b>Country of origin</b>: Sage X3 keeps none on the product, so it comes from Access's part record.</li>
<li><b>Unit value</b>: the price on the sales order line, in the order's currency.</li>
<li><b>Delivery address</b>: the order. <b>Invoice address</b> and default <b>Incoterms</b>: the customer.</li>
<li><b>Materials used</b> (metal, joinery, acrylic): from the products, filled in for you.</li>
<li><b>CPC code</b> 10 00 001 and <b>25 kg</b> per pallet, as on today's invoice. Both can be changed.</li></ul>
<p class="muted">So if a weight, commodity code or origin is missing, it's missing on the product in Sage X3, and that's the place to fix it for next time.</p></section>
<section class="card q"><h2>Agreed with Lee (2 December)</h2>
<ol><li><b>Invoice number:</b> stays as Logistics type it.</li>
<li><b>Statement and bank details at the foot:</b> stay as set up, with the customer's statement box for anything extra.</li>
<li><b>One customer per invoice:</b> always - the screen stops if two are mixed.</li>
<li><b>Carriage:</b> never on a commercial invoice - left off automatically.</li>
<li><b>Electronic signature:</b> the <b>Raised by</b> name prints in the signature box with "Signed electronically by &lt;name&gt;" and the date and time, so the PDF can go straight out - no printing and scanning. (Worth checking the forwarder and clearance agents accept a typed electronic signature.)</li></ol>
<p class="muted">Still open: Acuity's product template has no column for the commodity code yet, and Sage X3 has no country of origin on the product, so both come from Access's part record until they do. A part with neither still shows the amber box.</p>
</section>
</main>
<footer class="w">The screenshots use the screen's Demo lines (made-up customer, parts and prices), not real orders.</footer></body></html>"""
OUT.write_text(page, encoding="utf-8")
print(OUT, round(OUT.stat().st_size / 1024), "KB")
