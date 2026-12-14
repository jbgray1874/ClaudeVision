"""Makes Live_Orders_Route_how_to.html: a short guide, with screenshots, to the Route view on Live Orders (14 Dec, Simon:
"the overall where we are with manufacturing routes ... We can't lose the exploded BOMs at the same time").
The screenshots are taken on a test copy with made-up works orders, parts and customers - no real data. It works as an
email attachment (the pictures are inside the file).

14 Dec (James: tick boxes for exploded BOMs and manufacturing routes, both on by default, and each section closed with
an option to open it): section 2 shows the ticks and the closed sections (s0_ticks.png, s2a_closed.png).

    python make_live_orders_route_guide.py <folder with s0_ticks.png, s1_route_column.png, s2a_closed.png,
                                            s2_route_table.png> <out.html>
"""
import sys
from pathlib import Path

from guide_common import fig, page

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
URL = "https://sdi-app01.sdi.local:8443/#liveorders"

body = f"""
<section class="card"><h2>What's new</h2>
<p>Live Orders now shows <b>where each works order is on its route</b> - which operations are done, which work centre it
is at, and what's still to do. The exploded BOM is still there, under the route, as before.</p>
<p>Open Live Orders: <a href="{URL}">{URL}</a> (the <b>Live Orders</b> tab).</p>
<div class="state">
<div><span class="t">Route column</span>One glance per works order: operations done of the total, and the work centre
it's at or goes to next.</div>
<div><span class="t">Route table</span>Click a works order: every operation, its work centre, quantities, status and
hours left.</div>
<div><span class="t">Exploded BOM</span>Unchanged, under the route table: components, stock, on order, next PO.</div>
</div></section>

<section class="card"><h2>1. The Route column</h2>
<p>It sits after <b>Shops</b> (outlined below). For each works order:</p>
<ul>
<li><b>The bar</b> fills as operations are completed: <b>green</b> when every operation is done, <b>amber</b> while an
operation is in progress, <b>grey</b> when nothing is booked on the next operation yet.</li>
<li><b>2/5</b> = 2 of its 5 operations are done.</li>
<li><b>at DRES</b> = work has started on the operation at that work centre. <b>next P/C</b> = that's the next operation,
not started yet. <b>done</b> = every operation is complete.</li>
<li>Work centres are shown by Production's own names (P/C, FOLD, DRES, PACM ...), the department codes from Access. Where one
Sage X3 work centre covers two of them, both are shown (BENC/MANJ).</li>
<li>Hover over a Route cell to see every operation and its status.</li>
</ul>
{fig(D, "s1_route_column.png", "One week of works orders. The Route column shows where each one is: some not started, some part-way, some done.", "Live Orders with the Route column outlined")}
</section>

<section class="card"><h2>2. Click a works order for its route</h2>
<p>Click anywhere on a works order's line. Under it you'll see the material status, then two closed headings:
<b>Manufacturing route</b> (with how far it's got) and <b>Exploded BOM</b> (with how many lines, and how many are short).
A BOM can run to many lines, so each one stays closed until you click its heading. Click the works order's line again to
close it all.</p>
{fig(D, "s2a_closed.png", "A works order opened: both sections closed. The headings already say 2 of 5 operations done, at DRES, and 1 BOM line short.", "A works order opened with its route and BOM sections closed")}
<p>Click <b>▸ Manufacturing route</b> to open it:</p>
{fig(D, "s2_route_table.png", "The route opened: two operations done, welding under way, powder coat and assembly still to do. The exploded BOM stays closed below.", "The route section opened, showing every operation")}
<table><tr><th>Column</th><th>What it shows</th></tr>
<tr><td>Op</td><td>The operation number on the route (10, 20, 30 ...), in order.</td></tr>
<tr><td>Work centre</td><td>Where the operation is done.</td></tr>
<tr><td>Operation</td><td>What's done there (laser cut, fold, weld ...).</td></tr>
<tr><td>Expected</td><td>The quantity the operation is to make.</td></tr>
<tr><td>Completed</td><td>The quantity booked as done in Sage X3.</td></tr>
<tr><td>Status</td><td><b>Done</b> - all the expected quantity is booked. <b>Started</b> - some quantity, or set-up time,
is booked. <b>To do</b> - nothing booked yet.</td></tr>
<tr><td>Hours left</td><td>The set-up still to do plus the run time for the quantity still to make. 0 when Done.</td></tr>
</table></section>

<section class="card"><h2>3. Where it comes from</h2>
<ul>
<li><b>The route</b> - each operation and its work centre - is the part's route in Sage X3. Existing parts' routes come over
from Access in the data load; a new part gets its route from Dave's estimate sheet when it's loaded through Estimate →
Sage X3. Nobody types the work centres in.</li>
<li><b>The progress</b> - Completed, Status and Hours left - moves only when someone records the work done against each
operation in Sage X3. Until that's done, every operation shows <b>To do</b>.</li>
<li>It's read from Sage X3 each time Live Orders is regenerated (the <b>Regenerate</b> button), so press it to see the latest progress.</li>
<li>The route is also in <b>Export CSV</b>, in a Route column (e.g. "2/5 · at DRES").</li>
</ul></section>

<section class="card"><h2>4. Handy with it</h2>
{fig(D, "s0_ticks.png", "Untick Manufacturing routes or Exploded BOMs to leave that section out when you open a works order. Both are ticked to start with, and your choice is remembered on your PC.", "The two tick boxes in the Live Orders filter bar", narrow=True)}
<ul>
<li>Use the week filter (<b>All weeks</b>) and the shop filter (<b>All shops</b>) to see one week or one shop's orders and
how far through each one is.</li>
<li>A works order with no route in Sage X3 shows <b>-</b> in the Route column - it needs a route before it can be tracked.</li>
<li>The <b>User guide</b> tab on Live Orders has the same explanation.</li>
</ul>
<p class="muted">The screenshots use made-up works orders, parts and customers.</p></section>
"""

OUT.write_text(page("Live Orders: the Route view", "Live Orders: where each works order is on its route",
                    "For Production. Written", body, "SDI Intelligence · Live Orders"), encoding="utf-8")
print("Written", OUT)
