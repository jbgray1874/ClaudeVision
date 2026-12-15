"""Two walkthroughs with screenshots (15 Dec 2026), each to attach to an email:

  SDI_MRP_and_FGSL_on_Live_Orders_walkthrough.html  - Dave Wright (SCRUM-423 / 425): SDI MRP on FGSL Stock Lines Sage X3,
      the Made / FGSL switch, Type and Supplier on Live Orders' WO Suggestions, and the column tools on Live Orders' lists.
  Part_completed_orders_walkthrough.html            - Selina Kuddus (SCRUM-424): the Part-completed orders tab on
      Customer Services Sage X3, and searching any column.

The screenshots are taken on made-up test data (no real customers, suppliers or orders):

    python make_walkthroughs_15dec.py <shots folder> [<out folder>]

Shots expected: d1_mrp, d2_mrp_filter, d3_po_both, d4_po_fgsl, d5_wo_search, d6_po_search, s1_part, s2_part_order,
s3_part_status (.png). Each is embedded as a JPEG, so the page is one file that opens anywhere.
"""
import base64
import html
import io
import sys
from pathlib import Path

from PIL import Image

PORTAL = "https://sdi-app01.sdi.local:8443"


def img(d, name):
    im = Image.open(d / f"{name}.png").convert("RGB")
    if im.width > 2000:
        im = im.resize((2000, round(im.height * 2000 / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=84, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def fig(d, name, cap):
    return (f'<figure><img src="{img(d, name)}" alt="{html.escape(cap)}"><figcaption>{cap}</figcaption></figure>')


CSS = """:root{--y:#F5D947;--ink:#1d1e1d;--t:#1f2321;--muted:#5f6460;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;color-scheme:light}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--t);font:15px/1.55 'Segoe UI','Helvetica Neue',Arial,sans-serif}
header{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;border-bottom:4px solid var(--y)}
.w{max-width:1080px;margin:0 auto;padding:0 20px}header .w{padding-top:24px;padding-bottom:20px}
.brand{color:var(--y);font-weight:800;font-size:12px}h1{margin:4px 0 6px;font-size:28px;letter-spacing:-.3px}
.sub{color:#d2d4d0;margin:0}main.w{padding-top:22px;padding-bottom:40px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:18px}
h2{font-size:18px;margin:0 0 8px;display:flex;align-items:center;gap:10px}
.n{display:inline-flex;align-items:center;justify-content:center;min-width:28px;height:28px;border-radius:8px;background:var(--ink);color:var(--y);font-weight:800;font-size:14px}
.where{background:#f7f7f4;border-left:4px solid var(--y);padding:8px 12px;border-radius:6px;margin:10px 0}
.where a{color:#1f4fbf;font-weight:600}figure{margin:12px 0 4px}
figure img{width:100%;height:auto;border:1px solid var(--line);border-radius:10px;display:block}
figcaption{color:var(--muted);font-size:13px;margin-top:6px}ol,ul{margin:6px 0 0 20px;padding:0}li{margin:4px 0}
table{border-collapse:collapse;width:100%;font-size:14px;margin-top:6px}th,td{border:1px solid var(--line);padding:6px 9px;text-align:left;vertical-align:top}
th{background:#f4f4f0}code{background:#f1f1ec;border:1px solid #e1e1da;border-radius:4px;padding:0 4px;font:13px Consolas,monospace}
.q{background:#fff8d6;border:1px solid #efd77a}.muted{color:var(--muted)}footer{color:var(--muted);font-size:13px;padding:0 20px 30px}
@media print{body{background:#fff}.card{break-inside:avoid;border:0;padding:0 0 10px}header{-webkit-print-color-adjust:exact;print-color-adjust:exact}}"""

SEARCH_RULES = """<table><tr><th>Type in a box under a heading</th><th>Finds</th></tr>
<tr><td><code>bracket</code></td><td>anything containing it (capitals don't matter)</td></tr>
<tr><td><code>=FGSL</code></td><td>exactly that</td></tr>
<tr><td><code>=</code> on its own</td><td>the empty cells</td></tr>
<tr><td><code>!=Made</code></td><td>everything except that</td></tr>
<tr><td><code>&gt;0</code> <code>&lt;10</code> <code>&gt;=5</code> <code>=0</code> <code>!=0</code></td><td>in a number column: more than, less than, equal to...</td></tr>
</table><p class="muted">The boxes work together: type in two and you get the lines matching both. Esc empties the box you're in.</p>"""


def page(title, sub, cards, foot):
    body = "".join(f'<section class="card"><h2><span class="n">{i}</span>{h}</h2>{c}</section>'
                   for i, (h, c) in enumerate(cards, 1))
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
            f'initial-scale=1"><title>{html.escape(title)}</title><style>{CSS}</style></head><body>'
            f'<header><div class="w"><div class="brand">we.are.sdi · SDI Intelligence · Sage X3</div><h1>{html.escape(title)}</h1>'
            f'<p class="sub">{sub}</p></div></header><main class="w">{body}</main><footer class="w">{foot}</footer></body></html>')


def dave(d):
    cards = [
        ("What's new, and where", f"""<p>Two things you asked for are live in SDI Intelligence, both read straight from Sage X3:</p>
<table><tr><th>What</th><th>Where</th></tr>
<tr><td><b>🧭 SDI MRP</b> - what to order for FGSL parts and for every bought-in material on open works orders, one row per need, in date order</td>
<td>FGSL Stock Lines Sage X3 → <b>SDI MRP</b> tab</td></tr>
<tr><td><b>FGSL on PO Suggestions</b> - FGSL parts to buy for their sales orders, beside the works orders' materials, with a box to show either or both, and the supplier's name</td><td>Live Orders Sage X3 → <b>PO Suggestions</b></td></tr>
<tr><td><b>Search, sort, Clear filters, Excel</b> on every column, like SDI Sage X3 Search</td>
<td>Live Orders: WO Suggestions, PO Suggestions, Late POs, Shortages. FGSL Stock Lines: every tab</td></tr></table>
<div class="where">Open: <a href="{PORTAL}/#fgsl">{PORTAL}/#fgsl</a> (FGSL Stock Lines) ·
<a href="{PORTAL}/#liveorders">{PORTAL}/#liveorders</a> (Live Orders). Nothing on these screens changes Sage X3.</div>
<p class="muted">The screenshots below are on made-up test data, so the parts, orders and suppliers aren't real.</p>"""),
        ("SDI MRP: what to order", fig(d, "d1_mrp", "FGSL Stock Lines Sage X3 → 🧭 SDI MRP. Every open need, earliest required date first.") + """
<ul><li><b>FGSL</b> rows come from open sales order lines on parts SDI buys in and sells as they are.</li>
<li><b>Works order material</b> rows come from each open works order's material lines still to issue (required less issued):
raw materials, packing and everything else bought in - the same parts as Live Orders' PO Suggestions. Parts SDI makes are left out;
their own materials are listed instead.</li>
<li>Each part's stock, then its open POs, is shared out to its needs, earliest required date first, so nothing counts twice.
<b>From stock</b> + <b>From POs</b> + <b>Remaining qty</b> = <b>Planned qty</b>. Remaining qty is what's left to order.</li>
<li><b>Supplier</b> and price come from the part's last PO. <b>Order by</b> is the required date less that part's PO lead time.</li>
<li><b>Status</b>: Order now (order-by date passed), To order, PO overdue, On order, In stock. The tiles at the top count them.</li>
<li><b>Source</b> and <b>Source document</b> say which sales order or works order the need is for, with its <b>Project</b>.</li></ul>"""),
        ("Switch and search", fig(d, "d2_mrp_filter", "Works order materials only, and Remaining qty <code>&gt;0</code>: just what's left to order for works orders.") + """
<ol><li>The box beside the search shows <b>FGSL and works order materials</b>, <b>FGSL</b> (sales orders) only, or <b>works order materials</b> only.</li>
<li>Type in the box under any heading to search that column - for example a supplier code under <b>Supplier</b>, or <code>&gt;0</code> under <b>Remaining qty</b>.</li>
<li><b>✕ Clear</b> empties the searches; <b>⬇ Excel</b> saves the rows shown.</li></ol>"""),
        ("Live Orders: PO Suggestions with FGSL", fig(d, "d3_po_both", "Live Orders → PO Suggestions, all statuses, sorted by For: the FGSL parts, then the works orders' materials.") + """
<ul><li>FGSL parts - bought in and sold as they are - need a purchase order, not a works order, so they're on <b>PO Suggestions</b>,
beside the materials the open works orders need. <b>WO Suggestions</b> stays as it was: made parts only.</li>
<li>Each part's open FGSL sales order lines count as needs, with the works orders', so its stock and open POs are shared out once,
earliest date first. <b>To order</b> is what's left.</li>
<li>The new box shows <b>Works orders and FGSL sales orders</b>, <b>Works order materials</b> or <b>FGSL - bought in and sold</b>. It remembers your choice on your PC.</li>
<li><b>For</b> says Works orders, FGSL sales orders or Both; <b>Sales orders (FGSL)</b> lists the orders. <b>Last supplier</b> now shows the code and name.</li>
<li>Order by, needed by, lead time, last price, the status and the call-off filter work as before, and the workbook's PO Suggestions sheet gets For, Sales orders and Supplier name too.</li></ul>"""),
        ("FGSL only", fig(d, "d4_po_fgsl", "Set to FGSL: the bought-in parts the sales orders are short of, how many, by when and who to buy from.") + """
<p>The status box beside it starts on <b>Order now (and late)</b>; choose <b>All</b> to see the later ones too.</p>"""),
        ("Search any column, sort, Excel", fig(d, "d6_po_search", "PO Suggestions, works order materials: searched by Part and sorted by To order (▲).") +
         fig(d, "d5_wo_search", "WO Suggestions (made parts) works the same way: <code>1108</code> typed under Part.") + """
<ul><li><b>Click a heading to sort</b> by it (▲); click again to reverse (▼). Dates sort by date, numbers by value.</li>
<li><b>Clear filters</b> empties every box (the sort stays). <b>⬇ Excel (CSV)</b> saves just the lines shown.</li>
<li>Your searches and sort stay put when you change the boxes above or after a Regenerate.</li>
<li>The same on <b>WO Suggestions</b>, <b>PO Suggestions</b>, <b>Late POs</b> and <b>Shortages</b>.</li></ul>""" + SEARCH_RULES),
        ("Good to know", """<ul><li><b>PO Suggestions</b> is worked out at each <b>Regenerate</b>. <b>SDI MRP</b> is live: the Sage X3 copy is a few minutes behind at most.
Both share out stock first, then open POs, earliest date first, so they agree.</li>
<li><b>SDI MRP</b> has one row per need. <b>PO Suggestions</b> has one row per part, all its needs added up.</li>
<li>The 📖 <b>User guide</b> and 🏗 <b>Architecture</b> buttons on each screen have the full detail, updated for these changes.</li></ul>
<div class="where q"><b>Is this what you need?</b> Anything missing from SDI MRP or WO Suggestions - a column, a filter, a different order - tell James and it goes on the Tracker.</div>"""),
    ]
    return page("SDI MRP and FGSL on Live Orders: walkthrough",
                "For Dave Wright · 15 December 2026, updated: FGSL is on PO Suggestions · screenshots on made-up test data", cards,
                "SDI Intelligence · SCRUM-423 / SCRUM-425 · read-only: nothing here changes Sage X3")


def selina(d):
    cards = [
        ("Why this tab", f"""<p>When an order moved from Access to Sage X3, only what was still to deliver went across. A line already finished in
Access didn't move at all, and a line part delivered moved with just its remainder. So in Sage X3 those orders look smaller than the
customer's order.</p>
<p><b>🧩 Part-completed orders</b> puts each of them back together, line by line: what Access ordered, delivered and invoiced (with
Access's invoice numbers), what moved to Sage X3, and what Sage X3 has delivered and invoiced since - with the <b>Access SO</b> and
<b>Sage X3 SO</b> side by side.</p>
<div class="where">Open: <a href="{PORTAL}/#csorders">{PORTAL}/#csorders</a> → <b>🧩 Part-completed orders</b>
(Customer Services Sage X3 in the menu). Nothing on this screen changes Access or Sage X3.</div>
<p class="muted">The screenshots below are on made-up test data, so the customers and orders aren't real.</p>"""),
        ("The tab", fig(d, "s1_part", "Customer Services Sage X3 → 🧩 Part-completed orders. The number on the tab is the lines still to deliver.") + """
<ul><li>The tiles count the orders, the lines still to deliver, delivered but not invoiced, finished in Access, not found in Sage X3, and delivered in Access but not invoiced, and the value still to invoice. They follow your searches.</li>
<li>Each row is one order line. Read across: <b>Ordered</b>; <b>Delivered</b> and <b>Invoiced in Access</b>; <b>Moved to Sage X3</b>;
<b>Delivered</b> and <b>Invoiced in Sage X3</b>; the totals; then <b>Still to deliver</b>, <b>Still to invoice</b> and its value.</li>
<li><b>Access invoices</b> lists Access's invoice numbers for the line, for when a customer quotes one.</li>
<li>The box beside the search picks the lines: all, still to deliver or invoice, or one status.</li></ul>"""),
        ("One order", fig(d, "s2_part_order", "An Access order number typed in the search box: just that order's lines.") + """
<p>Type an order number - Access or Sage X3 - a customer, their PO or a part in the search box to see one order.</p>"""),
        ("Search any column", fig(d, "s3_part_status", "<code>part</code> typed under Status: only the part-delivered lines.") + """
<p>Every tab on Customer Services has a box under each heading. For example: <b>Status</b> <code>part</code>, <b>Still to invoice</b>
<code>&gt;0</code>, or <b>Customer name</b> and a name. Click a heading to sort; <b>✕ Clear</b> empties the boxes; <b>⬇ Excel</b> saves the lines shown.</p>""" + SEARCH_RULES),
        ("What each status means", """<table><tr><th>Status</th><th>What it means</th><th>What to do</th></tr>
<tr><td>Done in Access</td><td>Finished before the move, so nothing of it is in Sage X3</td><td>Nothing</td></tr>
<tr><td>Not started</td><td>Nothing delivered yet</td><td>Deliver it in Sage X3 as normal</td></tr>
<tr><td>Part delivered</td><td>Some delivered (in Access, Sage X3 or both), some still to go</td><td>Deliver the rest in Sage X3</td></tr>
<tr><td>To invoice</td><td>Delivered, not all invoiced</td><td>Invoice it in Sage X3</td></tr>
<tr><td>Complete</td><td>All delivered and invoiced</td><td>Nothing</td></tr>
<tr><td>Delivered in Access, not invoiced</td><td>Access delivered it before the move but never invoiced it</td><td>Invoice it by hand in Sage X3 (see To invoice from Access)</td></tr>
<tr><td>Not found in Sage X3</td><td>The Sage X3 order made from it can't be found</td><td>Tell James</td></tr></table>"""),
        ("Good to know", """<ul><li>Access is read, read-only, whenever the copy is over an hour old, so a delivery booked in Access before go-live shows within the hour.
Sage X3 is as at the screen's last read (<b>⟳ Refresh</b>).</li>
<li>Pick the environment at the top: <b>SDI Mig (test)</b> or <b>We are SDI (UAT)</b>.</li>
<li>The 📖 <b>User guide</b> and 🏗 <b>Architecture</b> buttons on the screen have the full detail, updated for this tab.</li></ul>
<div class="where q"><b>Is this what you need?</b> Anything to add - a column, a filter, a total - tell James and it goes on the Tracker.</div>"""),
    ]
    return page("Part-completed orders: walkthrough",
                "For Selina Kuddus and Customer Services · 15 December 2026 · screenshots on made-up test data", cards,
                "SDI Intelligence · SCRUM-424 · read-only: nothing here changes Access or Sage X3")


if __name__ == "__main__":
    shots = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).parent
    for name, fn in (("SDI_MRP_and_FGSL_on_Live_Orders_walkthrough.html", dave), ("Part_completed_orders_walkthrough.html", selina)):
        p = out / name
        p.write_text(fn(shots), encoding="utf-8")
        print(p, f"{p.stat().st_size / 1024:.0f} KB")
