"""Makes the two Regional Revenue Generation documents (4 Dec), with the screenshots built in:

  Regional_Revenue_how_to.html          the step-by-step user guide (the page's 📖 User guide button opens it,
                                        /api/live-orders/revenue/guide)
  Regional_Revenue_for_the_Board.html   the write-up for James Ryan and the board: the question, how each pound is
                                        given a source, what the board sees, the assumptions made and the questions

    python make_regional_revenue_docs.py <folder with 0_lock.png .. 23_excel.png, dark_overview.png> <out folder>
7 Dec: James Ryan's answers - UK bought-in split from Sub-con UK by marking the sub-con suppliers (UK suppliers tab), an
outsourced (FG_OUTSRC) product's works order doesn't make it in-house, 2026 from Access, the board only.
7 Dec (evening): the order's own evidence now reads what each purchase order line was raised for - a works order
sub-contracted to a ticked UK supplier counts as Sub-con UK, and a purchase order raised for the sales order gives that
supplier's country. Pictures 18_subcon_line.png and 19_po_for_so.png (a line of each, opened).
7 Dec (late, James: "exports for James ... make the graphs and charts much more professional"): the Excel and PDF board
packs, Change on last year by source, the month chart's £ / Share % and its same-month-last-year line, made / bought
under the total, two-line labels on the top tens. Pictures retaken on made-up data with a made-up 2025 (20_yoy,
21_month_pct, 22_boardpack, 23_excel new).

The screenshots are taken on a test copy with made-up customers, products and values - no real data. They are
embedded as JPEG (quality 86) to keep each file small enough to email.
"""
import base64
import datetime as dt
import html
import io
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:                  # no Pillow: embed the PNGs as they are (bigger files)
    Image = None

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
TODAY = dt.date.today().strftime("%-d %B %Y")


def img(n, width=1800):
    if Image is None:
        return "data:image/png;base64," + base64.b64encode((D / n).read_bytes()).decode()
    im = Image.open(D / n).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=86, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def fig(n, cap, alt, width=1800):
    return (f'<figure><img src="{img(n, width)}" alt="{html.escape(alt)}"><figcaption>{cap}</figcaption></figure>')


# the board's colours, in the screen's fixed order (validated categorical palette, light / dark)
SRC = [("In-house manufactured", "#257de0", "#338ced"), ("China", "#f47230", "#e76624"), ("Poland", "#00b894", "#00a888"),
       ("Sub-con UK", "#f2a600", "#d28e05"), ("Design work", "#ee7fac", "#e24d8b"), ("Other overseas", "#008a17", "#0aac23"),
       ("Unclassified", "#9a9b97", "#7d7f7b"), ("UK bought-in", "#6a4ce2", "#9887ef")]     # 7 Dec: --s7, violet
SRC_VARS = "".join(f"--s{i}:{l};" for i, (_, l, _) in enumerate(SRC))
SRC_VARS_D = "".join(f"--s{i}:{d};" for i, (_, _, d) in enumerate(SRC))

CSS = f"""
:root{{--y:#F5D947;--ink:#1d1e1d;--t:#1f2321;--muted:#5f6460;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;--soft:#f7f7f4;
  --g:#1e7a3a;--gb:#e3f4e8;--a:#a06400;--ab:#fff1c7;{SRC_VARS}}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;
  --card:#1c1d1c;--soft:#222322;--g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;{SRC_VARS_D}}}}}
:root[data-theme="dark"]{{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;--card:#1c1d1c;--soft:#222322;
  --g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;{SRC_VARS_D}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--t);font:15px/1.55 'Segoe UI','Helvetica Neue',Arial,sans-serif}}
header{{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;border-bottom:4px solid var(--y)}}
.w{{max-width:1080px;margin:0 auto;padding:0 16px}}header .w{{padding-top:24px;padding-bottom:20px}}
.brand{{color:var(--y);font-weight:800;font-size:12px}}h1{{margin:4px 0 6px;font-size:28px;letter-spacing:-.3px}}
.sub{{color:#d2d4d0;margin:0}}main.w{{padding-top:22px;padding-bottom:40px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:18px}}
h2{{font-size:18px;margin:0 0 6px;display:flex;align-items:center;gap:10px}}h3{{font-size:15px;margin:14px 0 4px}}
.n{{display:inline-flex;align-items:center;justify-content:center;min-width:28px;height:28px;border-radius:8px;background:var(--ink);color:var(--y);font-weight:800;font-size:14px}}
.where{{background:var(--soft);border-left:4px solid var(--y);padding:8px 12px;border-radius:6px;margin:8px 0}}
figure{{margin:12px 0 4px}}figure img{{width:100%;height:auto;border:1px solid var(--line);border-radius:10px;display:block}}
figcaption{{color:var(--muted);font-size:13px;margin-top:6px}}ul,ol{{margin:6px 0 0 20px;padding:0}}li{{margin:3px 0}}
table{{border-collapse:collapse;width:100%;font-size:14px;margin-top:6px}}th,td{{border-top:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}}
th{{background:var(--ink);color:#fff;font-weight:600}}.tw{{overflow-x:auto}}
.sw{{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:7px;vertical-align:-1px}}
.state{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:8px}}
.state div{{border:1px solid var(--line);border-radius:10px;padding:10px 12px}}.state .t{{display:block;font-weight:700}}
.ok{{border-top:4px solid var(--g)!important}}.next{{border-top:4px solid var(--a)!important}}.later{{border-top:4px solid var(--muted)!important}}
@media (max-width:760px){{.state{{grid-template-columns:1fr}}}}
.muted{{color:var(--muted)}}code{{background:var(--soft);border:1px solid var(--line);border-radius:4px;padding:0 4px;font-size:13px}}
footer{{color:var(--muted);font-size:13px;padding:0 16px 30px}}
@page{{size:A4;margin:12mm}}
@media print{{body{{background:#fff;font-size:12.5px}}.card{{break-inside:avoid;border:0;padding:0 0 10px}}figure{{break-inside:avoid}}
  header,.sw,.q .k{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}}}
"""

RULES = f"""<div class="tw"><table><tr><th>Source</th><th>When an invoice line counts here (first rule that applies)</th></tr>
<tr><td><b>Tagged</b></td><td>The product has a <b>Revenue source tag</b>. A tag always wins - it is how design work is marked, and how Finance corrects any product.</td></tr>
<tr><td><b>This order's works order, sub-contracted in the UK</b></td><td>A purchase order raised against <b>this order's works order</b> (Sage X3 keeps the works order on the purchase order line) went to a UK supplier <b>marked sub-con</b> → <span class="sw" style="background:var(--s3)"></span><b>Sub-con UK</b>, even though it was made on a works order. James Ryan, 7 December: UK sub-contracted jobs often have works orders.</td></tr>
<tr><td><b>This order's own works order</b></td><td>A works order made this product for <b>this sales order</b> → <span class="sw" style="background:var(--s0)"></span><b>In-house manufactured</b>, whatever the product's category - except a product whose accounting code is <b>FG_OUTSRC</b> (outsourced): UK sub-contracted jobs often have works orders, so it follows its purchase order instead (James Ryan, 7 December).</td></tr>
<tr><td><b>This order's own purchase order</b></td><td>A purchase order <b>raised for this sales order</b> (Sage X3 keeps the sales order on the purchase order line), or one for this product on <b>this order's project</b> (every job except a repeat or standard line has one) → that supplier's country. A project billed to more than one customer is a general project and isn't used.</td></tr>
<tr><td><span class="sw" style="background:var(--s0)"></span>In-house manufactured</td><td>Otherwise: we make the product - its Sage X3 <b>accounting code</b> is <b>FG_MANUF</b> (sales account 600100). Where Sage X3 gives no accounting code, its category: <b>FGML</b> (finished goods, made) or <b>PHANT</b>.</td></tr>
<tr><td><span class="sw" style="background:var(--s1)"></span>China</td><td>We buy it (accounting code <b>FG_OUTSRC</b> or <b>RAWMAT</b>; else category <b>FGSL</b> or <b>RAWML</b>) and the supplier on its purchase order is in China - <b>or Hong Kong</b> (James Ryan: yes).</td></tr>
<tr><td><span class="sw" style="background:var(--s2)"></span>Poland</td><td>Bought, and the supplier is in Poland.</td></tr>
<tr><td><span class="sw" style="background:var(--s3)"></span>Sub-con UK</td><td>Bought from a UK supplier <b>marked sub-con</b> on the <b>UK suppliers</b> tab.</td></tr>
<tr><td><span class="sw" style="background:var(--s7)"></span>UK bought-in</td><td>Bought from any other UK supplier (or one with no country in Sage X3). James Ryan, 7 December: "bought in to be split from UK sub-con".</td></tr>
<tr><td><span class="sw" style="background:var(--s4)"></span>Design work</td><td>Only by tag - Sage X3 has no reliable marker for design work yet. The screen lists products whose description looks like design (design, artwork, visuals, render) so they are quick to tag.</td></tr>
<tr><td><span class="sw" style="background:var(--s5)"></span>Other overseas</td><td>Bought, and the supplier is in any other country.</td></tr>
<tr><td><span class="sw" style="background:var(--s6)"></span>Unclassified</td><td>Nothing to go on: no product on the line, a product with no category, a bought product with no purchase order, or a supplier missing from the supplier list. <b>Listed with the reason, never guessed.</b></td></tr>
</table></div>
<p class="muted" style="margin:8px 0 0">So the <b>same product can count differently on different orders</b>: made for one job, bought from Poland for another, from China for stock. Which supplier, when the order has no purchase order of its own: the one on the <b>latest purchase order for that product on or before the invoice date</b> (purchases made for another job's project are left out unless there's nothing else); if there is none, the first one after it. Revenue is the line's value <b>excluding tax, in pounds</b> (converted at the invoice's own rate); credit notes count negative; the migrated opening balances (Sage X3 types MINV, MCRN, MREC, MJDT, MJCT) are balances, not sales, and are left out.</p>"""

# ------------------------------------------------------------------------------------------------ the user guide
guide = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Regional Revenue how-to</title>
<style>{CSS}</style></head><body>
<header><div class="w"><div class="brand">we.are.sdi · Board · Sage X3</div><h1>Regional Revenue Generation: how to use it</h1>
<p class="sub">Sage X3 sales split by where the product comes from - made in-house, China, Poland, sub-con UK, design work - with charts, drill-downs and tables. A step-by-step guide. {TODAY}.</p></div></header>
<main class="w">

<section class="card"><h2>Where it stands</h2>
<div class="state"><div class="ok"><span class="t">Beta: ready to test now</span>The whole screen on <b>We are SDI</b> (the Sage X3 test system) and <b>SDI Mig</b>: every chart, drill-down, table, tag and export.</div>
<div class="next"><span class="t">To finalise by Friday 11 December</span>James Ryan answered the ten questions on 7 December, and the screen follows them: UK bought-in split from Sub-con UK (mark the sub-con suppliers, step 10), an outsourced product's works order doesn't make it in-house, a works order sub-contracted to a ticked UK supplier counts as Sub-con UK, 2026 from Access for comparisons with last year, the board only.</div>
<div class="later"><span class="t">From go-live (4 January)</span>The same screen on live Sage X3. Comparisons with last year fill in as Sage X3 builds up history.</div></div>
<p style="margin:10px 0 0" class="muted">The screen reads Sage X3 and never changes it. The pictures in this guide are from a test copy with made-up customers, products and values.</p></section>

<section class="card"><h2>At a glance</h2>
<p><b>Where:</b> SDI Intelligence, <b>https://sdi-app01.sdi.local:8443/#regrevenue</b> - or <b>Regional Revenue Generation Sage X3</b> in the menu, under Daily Sales. On SDI's network.</p>
<ul><li><b>Its own passcode</b>: it opens with the <b>Regional Revenue passcode</b>. The Daily Sales passcode doesn't open it, and this one doesn't open Daily Sales.</li>
<li><b>One number at the top</b> - revenue for the period - then <b>one card per source</b> with its share, its change on last year and a 12-month trend line.</li>
<li><b>Charts</b>: the revenue mix (ring), revenue by month (stacked columns), top customers and top products.</li>
<li><b>Click anything to drill in</b>: a source, a slice, a column, a customer or a product. Everything on the screen follows.</li>
<li><b>UK or export</b> (7 December): where we sold to, beside where the product came from. <b>Sold to</b> shows all, the UK only or export only.</li>
<li><b>Change on last year, by source</b>: what grew and what fell, in pounds and per cent.</li>
<li><b>Tables</b> by source, customer, product and invoice line; <b>⬇ This table (CSV)</b> downloads the one you're looking at.</li>
<li><b>Board pack</b> (7 December): <b>⬇ Excel board pack</b> - one workbook with the summary, months, customers, products and every invoice line - and <b>🖨 Board pack (PDF)</b>, the screen on two A4 pages (step 13).</li>
<li><b>Unclassified &amp; tags</b>: the products the screen can't place, and where Finance tags design work.</li>
<li><b>📖 User guide</b> (this page) and <b>🏗 Architecture</b> (how it's built and what it reads from Sage X3) are on the screen.</li></ul></section>

<section class="card"><h2><span class="n">1</span>Open it</h2>
<ol><li>Open <b>Regional Revenue Generation Sage X3</b> from the menu.</li>
<li>Type the <b>Regional Revenue passcode</b> and press <b>Open</b>. If your browser offers a saved password, don't pick the Daily Sales one: it won't open this screen. It stays open until you close the tab or press <b>🔒 Lock</b>. Five wrong tries lock it for a minute.</li>
<li>Choose <b>We are SDI (UAT)</b> or <b>SDI Mig (test)</b> at the top. From go-live it reads live Sage X3.</li></ol>
<div class="where">The Regional Revenue passcode is given in person or by phone - never by email.</div>
{fig("0_lock.png", "The screen opens locked. Revenue by customer is finance data, so it has its own passcode.", "The passcode screen")}</section>

<section class="card"><h2><span class="n">2</span>Choose the period</h2>
<ul><li><b>Month to date</b>, <b>Quarter to date</b>, <b>Year to date</b>, <b>Last month</b>, <b>Last quarter</b>, <b>Last 12 months</b>, <b>All</b> - or <b>Custom</b> for any from / to dates.</li>
<li><b>Year starts</b>: the month the financial year starts (quarters and year to date follow it).</li>
<li><b>Date</b>: <b>Invoice</b> date or <b>Accounting</b> (posting) date.</li>
<li><b>Sold to</b>: <b>All</b>, <b>UK</b> or <b>Export</b> (step 6).</li>
<li><b>Compare</b>: with the <b>same period last year</b>, or the <b>previous period</b> of the same length.</li>
<li><b>Search</b> narrows everything to a customer or product as you type.</li></ul>
<p class="muted">Your choices are remembered on your PC.</p>
{fig("2_bar.png", "The period, year start, date, sold to and comparison - one row above everything else.", "The filter bar")}</section>

<section class="card"><h2><span class="n">3</span>Read the headline</h2>
<ul><li><b>Revenue</b> for the period, with the change on the comparison period. Until Sage X3 has a year of history it says <i>No comparison yet</i> rather than show a misleading change.</li>
<li><b>One card per source</b>: revenue, share of the total (the bar), the change, and the last 12 months as a trend line.</li>
<li><b>Sold to</b>, under the total: how much went to UK customers and how much was exported.</li>
<li><b>Made vs bought in</b>, under Sold to: in-house against everything bought in from every region (design work and unclassified are neither).</li>
<li>A link under the total takes you straight to anything <b>unclassified</b>.</li></ul>
{fig("1_overview.png", "Year to date: the total, with UK / export and made / bought under it, and the eight sources, each with its share, its change on last year and its trend. Made-up figures.", "The headline and source cards")}</section>

<section class="card"><h2><span class="n">4</span>The charts</h2>
<ul><li><b>Revenue mix</b>: each source's share of the period, with the values beside it.</li>
<li><b>Revenue by month</b>: the rolling year to the end of the period, stacked by source. The bars under the axis mark the months in your period. The dark line is the <b>same month last year</b> (where there's data that far back). <b>Hover</b> a column for its split, each source's share, the total, and the change on the same month last year.</li>
<li><b>£ revenue / Share %</b>, top right of the monthly chart: Share % shows each month as 100%, so a shift in the mix (say, more from Poland) is plain even when the months differ in size.</li>
<li><b>Change on last year, by source</b>: each source this period and last, the change in pounds and per cent, and a bar from a centre line - to the right it grew, to the left it fell. With <b>Compare: previous period</b> it compares with the period before instead. Click a source to drill in.</li></ul>
{fig("3_mix_month.png", "The mix and the monthly picture side by side; the line is the same month last year.", "Revenue mix and revenue by month")}
{fig("4_tooltip.png", "Hover a month for its split by source, each source's share, and the change on the same month last year.", "A month's tooltip", 1400)}
{fig("21_month_pct.png", "Share %: each month as 100%, to see the mix move.", "Revenue by month as shares", 1500)}
{fig("20_yoy.png", "Change on last year, by source: in-house and sub-con UK grew, Poland and other overseas fell. Made-up figures.", "Change on last year by source")}</section>

<section class="card"><h2><span class="n">5</span>Drill in</h2>
<p>Click a <b>source card</b>, a <b>slice</b> of the ring, a <b>column segment</b>, a <b>customer</b> or a <b>product</b>. The whole screen - total, charts and tables - shows just that. The drill shows as a chip next to the search box; press <b>✕</b> on it to go back. Drills combine (e.g. China, then a customer).</p>
<p><b>Down to the invoice line:</b> under the total, <b>See the invoice lines behind this ↓</b> opens the Invoice lines table with exactly the lines that make up the figure (step 8).</p>
{fig("5_drill.png", "China clicked: the total and the charts show China only; the chip at the top right undoes it.", "A drill into China")}</section>

<section class="card"><h2><span class="n">6</span>UK or export: where we sold to</h2>
<p>The sources say where a product <b>came from</b>. <b>Sold to</b> says where it <b>went</b>: a China-made product shipped to a customer in France counts as China <i>and</i> export. The two are separate views of the same sales.</p>
<ul><li><b>How each line is placed:</b> the country its <b>delivery</b> was shipped to, in Sage X3. A line with no delivery (a charge, say) uses the <b>customer's own country</b>. The United Kingdom is UK; any other country is export.</li>
<li><b>Under the total:</b> UK and export, each with its value and share. Click either to show only that.</li>
<li><b>Sold to</b> in the filter bar does the same: <b>All</b>, <b>UK</b> or <b>Export</b>. The total, the source cards, the charts and the tables all follow, so you can see, for example, what share of our exports is made in-house.</li>
<li>The <b>Invoice lines</b> table shows each line's Sold to and country; "(customer)" means it came from the customer's own country.</li></ul>
{fig("11_soldto.png", "Under the total: 83% to UK customers, 17% exported, and made against bought in. Click UK or Export to show only that.", "UK and export under the total", 1100).replace("<figure>", '<figure style="max-width:520px">', 1)}
{fig("12_export.png", "Export only: the total, the source cards and the charts show what we shipped abroad, and where it came from.", "Export only")}</section>

<section class="card"><h2><span class="n">7</span>Top customers and products</h2>
<p>The ten largest customers, each split by source (the account code under the name), and the ten largest products, coloured by their source (the description under the code). Click one to drill in.</p>
{fig("6_top.png", "Who buys what, and where it comes from.", "Top customers and top products")}</section>

<section class="card"><h2><span class="n">8</span>The tables</h2>
<ul><li><b>Sources</b>, <b>Customers</b> (revenue by source per customer), <b>Products</b> (with category, accounting code and source) and <b>Invoice lines</b> (every line: dates, invoice, customer, sold to, product, source and why, value, sales order, project, supplier and the supplier's country) and <b>Ledger check</b> (below).</li>
<li>Click a heading to sort; type in <b>Filter this table</b> to narrow it; click a row to drill in.</li>
<li><b>⬇ This table (CSV)</b>, above the table, downloads the table you're looking at, as shown. For everything at once, use the board pack (step 13).</li></ul>
{fig("7_customers.png", "Customers: revenue by source for each.", "The Customers table")}
{fig("8_lines.png", "Invoice lines: every line, with where it was sold to and the reason for its source.", "The Invoice lines table")}
<h3>Open an invoice line</h3>
<p>Click any invoice line to open what's behind it:</p>
<ul><li><b>Why it counts where it does</b>: the <b>purchase order</b> (number, date, supplier and country) or the <b>works order</b> that decided its source - or both, for a works order sub-contracted in the UK - or the accounting code, category or tag.</li>
<li>The invoice and line, the customer and where it was shipped, the sales order and project, the product with its category and accounting code, the quantity and revenue.</li>
<li>The invoice's <b>other lines</b>, each with its source.</li>
<li><b>Show only this customer</b> or <b>this product</b> drills the whole screen to it. On an unclassified line, <b>Tag this product</b> goes straight to its tag.</li></ul>
<p>Click the line again to close it.</p>
{fig("16_line_detail.png", "A Poland line opened: it counts as Poland because the latest purchase order before the invoice, PO00016 of 22/01/26, is from a supplier in Gdansk. The invoice's other three lines are listed with their sources.", "An invoice line opened")}
{fig("18_subcon_line.png", "A Sub-con UK line opened: the product is made (FG_MANUF) on works order WO-DEMO-1, but purchase order PO-SUBCON-1 on that works order went to a UK supplier ticked sub-con, so it counts as Sub-con UK. Made-up order, works order and supplier.", "A Sub-con UK line opened")}
{fig("19_po_for_so.png", "A line whose purchase order was raised for this sales order: PO-FOR-SO to a supplier in China, so it counts as China. Made-up data.", "A line bought for this sales order")}
<h3>Ledger check (Finance)</h3>
<p>Sage X3 posts each sale to a sales account set by the product's <b>accounting code</b>: <b>FG_MANUF</b> (manufactured) to 600100, <b>FG_OUTSRC</b> (outsourced) to 600500, <b>RAWMAT</b> (raw materials) to 600400. The screen's made or bought follows the same code, so its in-house and bought-in figures tie to those accounts.</p>
<ul><li>The <b>Ledger check</b> tab shows the period's revenue by accounting code, beside its sales account. Compare it with the sales accounts in Sage X3 for the same dates: they should agree, apart from lines without a product.</li>
<li><b>Category disagrees</b> counts products whose accounting code doesn't match their category (say, an outsourced category with a manufactured code). The code wins, as it does in the ledger. The <b>Products</b> tab marks them "≠ category", so Finance can correct whichever is wrong.</li>
<li><b>(no code read)</b>: products Sage X3 gave no readable accounting code for. The category decides those.</li></ul>
{fig("13_ledger.png", "Ledger check: revenue by accounting code and its sales account; two manufactured-code products have an outsourced category.", "The Ledger check tab")}
{fig("14_prod_acc.png", "Products: the two products whose accounting code disagrees with their category are marked, and count as in-house, as the ledger posts them.", "Accounting codes on the Products tab")}</section>

<section class="card"><h2><span class="n">9</span>Unclassified and tags (Finance)</h2>
<p>This tab lists the products the screen can't place (with the reason), the products that look like design work, and every product already tagged. The line above the table adds up what's unclassified <b>by reason</b> (e.g. "Bought, but no purchase order found £25,307 (1 product)"), so the biggest gap is plain.</p>
<ol><li>Choose the product's source in <b>Revenue source tag</b>. The first time, it asks your name.</li>
<li>The screen re-works at once. The tag applies to every sale of that product, past and future, and shows who set it and when.</li>
<li>Choose <b>Derived (no tag)</b> to take a tag off.</li></ol>
<p class="muted">Tags, and which UK suppliers are sub-con (step 10), are the only things this screen saves. They're kept by the portal, with a log of every change, until Sage X3 has a product field for them (to agree with Acuity).</p>
{fig("9_untag.png", "Two products tagged Design work, two still unclassified with their reasons.", "Unclassified and tags")}</section>

<section class="card"><h2><span class="n">10</span>UK suppliers: sub-con or bought-in</h2>
<p>James Ryan, 7 December: UK bought-in is to be split from UK sub-con. Sage X3 has no marker for it, so the <b>UK suppliers</b> tab lists every UK supplier on the lines in the period, with its revenue.</p>
<ol><li>Tick <b>sub-con</b> against each UK sub-contractor. The first time, it asks your name.</li>
<li>The screen re-works at once: that supplier's revenue moves to <b>Sub-con UK</b>, past and future. Every UK supplier not ticked counts as <b>UK bought-in</b>.</li>
<li>Untick to undo. Who marked it, and when, is kept.</li></ol>
<p><b>★ Suggested</b>: suppliers on Access purchase orders that were costed to a works order are likely sub-con, so the tab marks them "★ Access: POs on n works orders" (type ★ in the filter to list just those). They're suggestions only: nothing counts as Sub-con UK until it's ticked.</p>
<p>The tick also covers <b>works orders sent out</b>: when a purchase order on a sales order's works order went to a ticked supplier, that line counts as <b>Sub-con UK</b>, even though it was made on a works order (James Ryan, 7 December: UK sub-con jobs often have works orders). Open the line to see the purchase order and the works order (step 8). Sage X3 lines and the 2026 lines from Access are both treated this way.</p>
<p class="muted">Until the sub-con suppliers are ticked, all UK revenue shows as UK bought-in, and a note above the rules says so.</p>
{fig("17_uksup.png", "The UK suppliers tab: one supplier ticked sub-con (Sub-con UK), the other two UK bought-in (made-up suppliers).", "UK suppliers")}</section>

<section class="card"><h2><span class="n">11</span>2025 and 2026 from Access</h2>
<p>So the board has comparisons with last year now and from the first day of Sage X3, <b>2025 and 2026 come from Access</b> (James Gray, 7 December: both years, so 2026 compares with 2025 straight away): Access's invoiced lines (the same ones the Daily Sales report shows), each given its source by the same rules from Access's works orders and purchase orders. Tags and sub-con marks apply to them too. They're marked <b>(Access)</b> on the Invoice lines tab, and "from Access" when opened. Only dates before Sage X3's first invoice are used, so nothing counts twice. On the test systems (SDI Mig and We are SDI), whose invoices are test data, Access is used for every date it holds and the test invoices up to then are left out; a note says how many. James Gray loads them once, from a read-only Access extract. Access also records which works order a purchase order was costed to, so its jobs sub-contracted in the UK show as Sub-con UK once their suppliers are ticked (step 10).</p></section>

<section class="card"><h2><span class="n">12</span>Get fresh data</h2>
<p><b>↻ Read fresh from Sage X3</b> reads the sales invoices, deliveries, suppliers, customers, purchase orders (with the works order or sales order each was raised for) and works orders again (read-only) and takes a few minutes. Only one read runs at a time, shared with Live Orders. The line under the title says which day's Sage X3 data you're looking at.</p></section>

<section class="card"><h2><span class="n">13</span>Board pack: Excel and PDF</h2>
<p>Both follow what's on screen: the period, the date, Sold to, the comparison and any drill or search. Set the screen first, then press the button.</p>
<ul><li><b>⬇ Excel board pack</b> downloads one workbook, made in your browser (nothing is sent anywhere):
<ul><li><b>Summary</b>: what it covers (period, comparison, date, Sold to, filters, which Sage X3 and its data date), revenue by source with last year and the change, made or bought, and UK or export;</li>
<li><b>By month</b>: each month of the period by source, with the same month last year and the change;</li>
<li><b>Customers</b>, <b>Products</b> and <b>Invoice lines</b> (every line, with how its source was decided, the purchase order or works order, the supplier and its country), each with filters and frozen headings;</li>
<li><b>Notes</b>: the rules, the UK sub-con suppliers ticked, and when the data was read.</li></ul>
Pounds, percentages and dates are real numbers in Excel, so totals and pivots work straight away.</li>
<li><b>🖨 Board pack (PDF)</b> lays the screen out on two A4 landscape pages - the headline, cards and charts, then the change by source and the top tens - with a heading that says what it shows. In the print window choose <b>Save as PDF</b>. It always prints in the light theme.</li></ul>
{fig("23_excel.png", "The Excel board pack's Summary sheet (made-up figures).", "The Excel board pack", 1500)}
{fig("22_boardpack.png", "The PDF board pack, page 1 (made-up figures).", "The PDF board pack", 1600)}</section>

<section class="card"><h2>How the source of each sale is worked out</h2>
{RULES}
{fig("10_how.png", "The same rules are on the screen, under 📖 How the source of each sale is worked out.", "The rules on the screen")}</section>
</main>
<footer class="w">SDI Intelligence · Regional Revenue Generation Sage X3 · {TODAY}. Pictures from a test copy with made-up data.</footer>
</body></html>"""

# ------------------------------------------------------------------------------------------------ the board write-up
X3DATA = """<div class="tw"><table><tr><th>Sage X3 data</th><th>What the screen reads</th><th>What it's used for</th></tr>
<tr><td><b>Sales invoices</b></td><td>Invoice number, type, credit or debit, invoice date, accounting date, currency, customer, total excluding tax in the invoice's currency and in pounds</td><td>Which invoices count; credit notes negative; the pounds rate; the dates the periods run on</td></tr>
<tr><td><b>Sales invoice lines</b></td><td>Invoice and line, product and description, quantity, net price, amount excluding tax, sales order and line, project</td><td>The revenue itself, line by line</td></tr>
<tr><td><b>Products</b></td><td>Code, <b>accounting code</b> (FG_MANUF, FG_OUTSRC, RAWMAT), <b>category</b> (FGML, FGSL, PHANT, RAWML), descriptions, made / bought flags</td><td>Made in-house or bought in, as the sales ledger posts it</td></tr>
<tr><td><b>Purchase order lines</b></td><td>Order, <b>supplier</b>, order date, product, project, and the <b>works order</b> or <b>sales order</b> it was raised for</td><td>Who we buy each product from, and from when; which purchases belong to which job; which works orders went out to a UK sub-contractor</td></tr>
<tr><td><b>Works order lines</b></td><td>Works order, product, the <b>sales order</b> it was made for</td><td>What we made for each order</td></tr>
<tr><td><b>Suppliers</b></td><td>Code, name, <b>country</b></td><td>The region: China, Poland, UK, other</td></tr>
<tr><td><b>Customers</b></td><td>Code, name, country</td><td>Names in the customer views; UK or export where a line has no delivery</td></tr>
<tr><td><b>Deliveries</b></td><td>Delivery, <b>ship-to country</b></td><td>UK or export (where we sold to)</td></tr></table></div>
<p class="muted" style="margin:8px 0 0">Read through the portal's read-only link to Sage X3 when someone presses <b>↻ Read fresh from Sage X3</b> (products, with their accounting codes, also every morning at 05:30). Nothing is written back to Sage X3. 2025 and 2026 come from Access, once, from a read-only extract of its invoiced lines, works orders and purchase orders, so there are comparisons with last year now and from go-live. The only things the screen keeps are the product tags and the sub-con marks on UK suppliers, on SDI's server, with who set each one and when.</p>"""

Q = [("Hong Kong", "Do we count suppliers in <b>Hong Kong as China</b>?", "Yes - built that way now."),
     ("Which date", "Should the board's figures run on the <b>invoice date</b> or the <b>accounting (posting) date</b>? And which period should the screen open on?",
      "Invoice date, opening on <b>year to date</b>; month to date, quarter to date, last month / quarter, last 12 months and any date range are one click away."),
     ("Year start", "Which month does the <b>financial year</b> start (for quarter and year to date)?", "January until told otherwise - one setting on the screen."),
     ("Raw materials", "Raw materials we <b>sell on</b>: count them by their <b>supplier's country</b>?", "Yes - built that way, as you said."),
     ("UK", "Is every UK supplier <b>sub-con UK</b>, or do you want UK <b>bought-in</b> (stockists) split from UK <b>subcontract</b> work?",
      "All UK = sub-con UK for now; a split needs a marker on the supplier record, which SDI can set in Sage X3 itself."),
     ("Other overseas", "Suppliers in any other country (e.g. Europe outside Poland, USA): one <b>Other overseas</b> line, or named regions?", "One line for now."),
     ("Design work", "Sage X3 has no marker for design work. Who should <b>tag</b> design products - Finance? And should a design <b>charge on a made product's order</b> count as design or follow the product?",
      "Finance tags design products on the screen; a design charge counts as design."),
     ("History", "Sage X3 starts on 4 January, so 'same period last year' is blank until 2028. Do you want <b>2026 brought in from Access</b>, worked out the same way, so the board has comparisons from day one?",
      "Worth doing - we can build it from Access's invoices and purchase orders (read-only)."),
     ("Who sees it", "The screen now has its <b>own passcode</b> (not Finance's Daily Sales one). <b>Who should have it</b>: the whole board, or named directors only?", "The board and Finance; James Gray gives it out in person, and it can be changed at any time.")]
Q.append(("UK and export", "Acuity mentioned the <b>shipping destination</b>. It doesn't change where a product came from, so it's a separate view: revenue split by <b>UK and export</b> (where we sold to). Is it what you'd want?",
          "Built (7 December): <b>Sold to</b> - All, UK or Export - from the country each delivery was shipped to (the customer's own country where a line has no delivery). Everything on the screen follows it."))
# 7 Dec: James Ryan's answers, and what the screen does now
A = ["Yes. Built.", "Invoice date, year to date. Built.", "January. Built.", "Yes. Built.",
     "Bought-in to be split from UK sub-con; he can list the sub-con suppliers. Built: the UK suppliers tab, where the "
     "sub-con suppliers are ticked; every other UK supplier is UK bought-in. Also from his note: UK sub-con jobs often "
     "have works orders, so an outsourced (FG_OUTSRC) product's works order no longer makes it in-house, and a works order "
     "whose purchase order went to a ticked UK supplier counts as Sub-con UK (the screen reads the works order off the "
     "purchase order line).",
     "One line. Built.", "Yes. Built: tagged on the screen, by James Ryan or whoever he names, as the screen is the board's.",
     "Yes. Built: 2026 from Access, loaded once - with 2025 too, so 2026 compares with 2025 now.", "The board only, for now. The passcode is given in person.",
     "Yes, a second view showing the split. Built (Sold to)."]
QROWS = "".join(f'<div class="q"><span class="k">{i}</span><div><b>{html.escape(t)}</b><br>{q}<br><span class="muted">Our suggestion: {s}</span>'
                f'<br><b>James Ryan, 7 December:</b> {A[i - 1]}</div></div>'
                for i, (t, q, s) in enumerate(Q, 1))

board = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Regional Revenue for the Board</title>
<style>{CSS}
.lead{{font-size:17px;margin:0}}.big{{font-size:20px;font-weight:700;margin:0 0 6px}}
.flow{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-top:10px}}
.flow div{{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:var(--soft)}}
.flow .h{{display:block;font-size:13px;text-transform:uppercase;letter-spacing:.5px;color:var(--muted);margin-bottom:4px}}
.flow .arrow{{color:var(--muted)}}
@media (max-width:760px){{.flow{{grid-template-columns:1fr}}}}
.q{{display:grid;grid-template-columns:30px 1fr;gap:10px;padding:10px 0;border-top:1px solid var(--line)}}
.q .k{{display:inline-flex;align-items:center;justify-content:center;width:26px;height:26px;border-radius:7px;background:var(--y);color:#1d1e1d;font-weight:800;font-size:13px}}
.keys{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}
.keys div{{border:1px solid var(--line);border-radius:10px;padding:10px 12px}}.keys b{{display:block}}
@media (max-width:760px){{.keys{{grid-template-columns:1fr}}}}
</style></head><body>
<header><div class="w"><div class="brand">we.are.sdi · For the Board · Sage X3</div><h1>Regional Revenue Generation</h1>
<p class="sub">Where SDI's revenue is made: in-house, China, Poland, sub-con UK, design work - straight from Sage X3. For James Ryan and the board. {TODAY}.</p></div></header>
<main class="w">

<section class="card"><p class="big">The question</p>
<p class="lead">"What would be the easiest way of reviewing revenue generated from China / Poland / in-house manufactured / sub-con UK / design work? Would assigning a category type to each be the solution, or is there an easier way?"</p>
<p class="big" style="margin-top:14px">The answer</p>
<p class="lead">There's an easier way. <b>Sage X3 already knows most of it</b>: whether we make a product, and who we buy it from and where they are. So the screen <b>works out the source of every invoice line</b> itself - from the order first (its own works order or purchase order), then the product - with no category to set up and keep on every product, no extra keying and no development in Sage X3. Only <b>design work</b>, which Sage X3 can't see, needs a light tag, and Finance can tag any product to correct it.</p></section>

<section class="card"><h2>What the board sees</h2>
{fig("dark_overview.png", "The screen (dark theme): revenue for the period, one card per source with its trend, the revenue mix and revenue by month. Made-up test data.", "The Regional Revenue Generation screen", 2000)}
<div class="keys" style="margin-top:12px">
<div><b>Any period, one click</b>Month, quarter or year to date, last month or quarter, last 12 months, or any dates - against the same period last year.</div>
<div><b>Drill into anything</b>Click a source, a month, a customer or a product: every chart and table follows.</div>
<div><b>UK or export</b>Where we sold to, beside where it came from: all, UK only or export only, from each delivery's ship-to country.</div>
<div><b>Down to the invoice line</b>Every pound traces to an invoice line, with the reason for its source.</div>
<div><b>What grew, what fell</b>Each source against last year, in pounds and per cent, and the mix month by month.</div>
<div><b>Board pack in one click</b>An Excel workbook with every figure and invoice line, or the screen as a two-page PDF.</div></div></section>

<section class="card"><h2>How each pound gets its source</h2>
<p>Every sales invoice line gets <b>one</b> source - the first rule that applies:</p>
<div class="flow">
<div><span class="h">1 · Tagged?</span>A product's tag always wins - design work, or a correction by Finance.</div>
<div><span class="h">2 · What did this order do?</span>Its works order sent out to a UK sub-con supplier → <b>Sub-con UK</b>; otherwise made on a works order for this sales order → <b>In-house</b>; bought on a purchase order raised for this sales order or its project → that supplier's country.</div>
<div><span class="h">3 · Do we make the product?</span>Category FGML or PHANT → <span class="sw" style="background:var(--s0)"></span><b>In-house manufactured</b></div>
<div><span class="h">4 · Who do we buy it from?</span>The supplier on its latest purchase order, and that supplier's country → China / Poland / sub-con UK / other overseas.</div>
<div><span class="h">5 · Nothing to go on?</span>Unclassified - listed with the reason, <b>never guessed</b>.</div></div>
<h3>The rules in full</h3>
{RULES}</section>

<section class="card"><h2>Acuity's advice, and how the screen answers it</h2>
<p>When you asked Acuity, Marc Davies' advice was to see whether the two main attributes of a sale - the <b>customer</b> and the <b>product</b> - can carry an indicator without anyone keying it in; that the same product can be sold into more than one of these scenarios; and, if neither is enough, to use an attribute of the <b>transaction</b> itself, such as the <b>project</b> or the <b>shipping destination</b>. The screen does exactly that, from data Sage X3 already holds:</p>
<div class="tw"><table><tr><th>Acuity's point</th><th>What the screen does</th></tr>
<tr><td>An indicator on the <b>product</b>, with no keying</td><td>Used: the product's Sage X3 <b>accounting code</b> says whether we make it or buy it in (below).</td></tr>
<tr><td>Marc, 7 December: the <b>product accounting code</b> - FG_MANUF (manufactured), FG_OUTSRC (outsourced), RAWMAT (raw materials) - set from the category but kept on the product, gives each its own sales account; the <b>source location isn't held</b></td><td>Used: made or bought follows the accounting code, so in-house against bought-in <b>ties to the sales ledger</b> (600100, 600500, 600400). A <b>Ledger check</b> tab shows revenue by accounting code beside its sales account, and lists any product whose code and category disagree. The location (China, Poland, UK) comes from the supplier, as Marc says it isn't held.</td></tr>
<tr><td>The <b>same product</b> can be sold into more than one scenario</td><td>Handled: the source is decided for <b>each invoice line</b>, not fixed on the product. A product we usually buy from China but made for one job counts as in-house on that job.</td></tr>
<tr><td>An indicator on the <b>customer</b></td><td>Not needed: the customer says who bought it, not where it was made or sourced.</td></tr>
<tr><td>An attribute of the transaction: the <b>project</b></td><td>Used: a purchase order raised for the sales order, or on the order's own project, is that order's purchase, so its supplier's country is the source. The order's own <b>works order</b> is used the same way: in-house, or Sub-con UK when a purchase order on it went to a UK sub-con supplier.</td></tr>
<tr><td>An attribute of the transaction: the <b>shipping destination</b></td><td>Says where we sold to, not where it came from, so it isn't used for the source. It's now the screen's <b>UK / export</b> view (Sold to, built 7 December; question 10).</td></tr>
<tr><td>Anything Sage X3 can't tell</td><td><b>Design work</b> only: Finance tag design products on the screen, with who and when.</td></tr></table></div>
<p class="muted" style="margin:8px 0 0">So nothing has to change in Sage X3: no new fields, no development and no extra keying at order entry. The rules are SDI's own and can be changed in a day if the board wants them different.</p></section>

<section class="card"><h2>A closer look</h2>
{fig("20_yoy.png", "Change on last year, by source: what grew and what fell. Made-up figures.", "Change on last year by source")}
{fig("3_mix_month.png", "The mix for the period, and the rolling year by month against the same month last year - hover any month for its split.", "Mix and monthly charts")}
{fig("5_drill.png", "Click China: the total, the charts and the tables show China alone.", "A drill into China")}
{fig("6_top.png", "The top customers split by source, and the top products coloured by source.", "Top customers and products")}
{fig("9_untag.png", "Finance's view: what can't be placed, and why; design work tagged with who and when.", "Unclassified and tags")}
{fig("18_subcon_line.png", "Down to the invoice line: a job made on a works order, part of it sub-contracted to a UK supplier ticked sub-con, counts as Sub-con UK - and the line says which purchase order and works order decided it. Made-up data.", "A Sub-con UK invoice line")}</section>

<section class="card"><h2>How it links to Sage X3</h2>
<p>Everything on the screen comes from eight sets of Sage X3 data. It is the same data Sage X3's own sales and purchasing screens show - the screen joins it up.</p>
{X3DATA}</section>

<section class="card"><h2>The assumptions we've made</h2>
<p>So the screen works today, it's built on these. Each is a single setting if the answer is different.</p>
<ol><li><b>Hong Kong counts as China</b> (confirmed).</li>
<li><b>Raw materials sold on</b> count by their supplier's country.</li>
<li><b>A UK supplier marked sub-con</b> is <b>Sub-con UK</b>; any other UK supplier (or one with no country) is <b>UK bought-in</b> (James Ryan, 7 December). Any country other than China, Hong Kong, Poland and the UK is <b>other overseas</b>.</li>
<li>The <b>order's own evidence comes first</b>: a purchase order on its works order to a UK sub-con supplier (Sub-con UK); its works order (in-house - not for an outsourced FG_OUTSRC product, which follows its purchase order); or a purchase order raised for the sales order or on its project. Otherwise the supplier is the one on the <b>latest purchase order before the invoice</b> - so a product that moves supplier moves region from that date.</li>
<li><b>Made or bought follows the product's accounting code</b> (FG_MANUF made; FG_OUTSRC and RAWMAT bought), as the sales ledger does. Where Sage X3 gives none, the category: FGML and PHANT made, FGSL and RAWML bought (Sage X3 also flags FGSL as manufactured; in Access they were "bought out").</li>
<li><b>Design work</b> is only what's tagged.</li>
<li>Revenue is <b>excluding tax, in pounds</b>; credit notes reduce it; <b>migrated opening balances are not sales</b>.</li>
<li>The figures are <b>finance data</b>: the screen opens with a passcode and reads Sage X3 without changing it.</li></ol></section>

<section class="card"><h2>Questions for James Ryan, and his answers</h2>
<p class="muted" style="margin:0 0 4px">Each with our suggestion, and James Ryan's answer of 7 December.</p>
{QROWS}</section>

<section class="card"><h2>Where it stands</h2>
<div class="state"><div class="ok"><span class="t">Beta: for testing now</span>The whole screen, on the Sage X3 test systems (made-up data in these pictures). Open it at <b>https://sdi-app01.sdi.local:8443/#regrevenue</b> (SDI's network), or <b>Regional Revenue Generation Sage X3</b> in the menu.</div>
<div class="next"><span class="t">To finalise by Friday 11 December</span>Your answers are built, including UK sub-con work done on works orders. Left: tick the UK sub-con suppliers (UK suppliers tab), tag the design products, and load 2025 and 2026 from Access (so this year compares with last); then the passcode goes to the board. The tags stay on the screen; if we ever want them inside Sage X3, a product statistical group is a standard Sage X3 setting, not development.</div>
<div class="later"><span class="t">From go-live (4 January 2027)</span>Live figures from the first invoice. With 2026 brought in from Access, comparisons with last year from day one.</div></div></section>
</main>
<footer class="w">SDI Intelligence · Regional Revenue Generation Sage X3 · {TODAY}. The pictures use a test copy with made-up customers, products and values.</footer>
</body></html>"""

OUT.mkdir(parents=True, exist_ok=True)
for name, text in (("Regional_Revenue_how_to.html", guide), ("Regional_Revenue_for_the_Board.html", board)):
    (OUT / name).write_text(text, encoding="utf-8")
    print(OUT / name, f"{len(text) / 1e6:.1f} MB")
