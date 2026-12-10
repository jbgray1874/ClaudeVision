"""Makes Prototype_work_whats_new.html: what changed for prototype work in Sage X3 (6 Dec) - the PROT rule on Prototype
Live Orders (agreed 4 Dec, REP-14) and Live Orders reading a prototype works order's own materials and operations
(LO-13, SCRUM-379, built 6 Dec), with the screenshots built in. For Simon and James Ryan (James, 6 Dec).

The pictures are from a test copy with made-up orders, works orders and customers (MOCK...); the "before" picture is the
same data through the Live Orders engine as it was before LO-13.

    python make_prototype_whats_new.py <folder with pt1_board.png .. pt5_board_line.png> <out.html>
"""
import sys
from pathlib import Path

from guide_common import fig, page

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
F = lambda n, cap, alt: fig(D, n, cap, alt)
LO, PT = "https://sdi-app01.sdi.local:8443/#liveorders", "https://sdi-app01.sdi.local:8443/#protoorders"

body = f"""
<section class="card"><h2>Where it stands</h2>
<div class="state"><div class="ok"><span class="t">In now (test system)</span>Prototype parts are the ones whose code starts
<b>PROT</b>: Prototype Live Orders shows them with a <b>PROTO</b> badge and its own tile.</div>
<div class="next"><span class="t">Built 6 December</span>Live Orders reads a prototype works order's own materials and operations,
so it shows what's short and the hours, and the hours reach the capacity charts. It goes onto the portal with the next
update.</div>
<div class="later"><span class="t">To confirm</span>One short read of real works-order operations on We are SDI, to check the time
units Sage X3 sends. Then from go-live (4 January) on live Sage X3.</div></div>
<p class="muted" style="margin:10px 0 0">The pictures are from a test copy with made-up orders and customers. Nothing here
writes to Sage X3.</p></section>

<section class="card"><h2>At a glance</h2><ul>
<li><b>A prototype part's code starts with PROT</b>, e.g. PROTO000001. Nothing else to tick or fill in.</li>
<li><b>Prototype Live Orders</b> shows every open order line for a prototype part, with its works order, what's short, and
the project's invoices and deliveries.</li>
<li><b>Live Orders</b> now shows a prototype works order's <b>materials</b> and <b>hours</b> from the works order itself,
because a one-off prototype has no BOM or route of its own in Sage X3.</li>
<li><b>Capacity</b>: those hours now count in the week, like any other works order.</li></ul></section>

<section class="card"><h2><span class="n">1</span>Prototype Live Orders: the PROT parts</h2>
<div class="where">Open <a href="{PT}">{PT}</a>, or <b>Prototype Orders Sage X3</b> in the menu.</div>
<ul><li>The <b>Prototype lines</b> tile counts the order lines for PROT parts; click it to show just those.</li>
<li>The board also shows the other open lines that carry a project, so a prototype job and its project sit together.</li>
<li>The tick box <b>prototype lines with no project</b> shows prototype lines that haven't been given a project yet.</li></ul>
{F("pt1_board.png", "The board: the Prototype lines tile, red / amber / green, and one card per project.", "Prototype Live Orders board")}</section>

<section class="card"><h2><span class="n">2</span>A prototype line, opened</h2>
<ul><li>The part has a <b>PROTO</b> badge. <b>Why</b> says what's holding it up.</li>
<li><b>Works orders:</b> the one made for this order line, with how many are done and left.</li>
<li><b>Components:</b> what Sage X3 says is short on that works order, and whether anything is on order.</li></ul>
{F("pt5_board_line.png", "Project 400101: a prototype counter unit, 2 off. Works order WOMOCK70000 is made for it; its material PROTOMISC is 2 short with nothing on order, so the line is red.", "A prototype line opened")}</section>

<section class="card"><h2><span class="n">3</span>Live Orders: before, a prototype works order showed nothing</h2>
<p style="margin:0">Live Orders worked out materials and hours from the part's own BOM and route. A prototype part has neither,
so its works order showed <b>"No BOM in X3"</b> and <b>0.0 hours</b>, and nothing about what was short.</p>
{F("pt2_lo_before.png", "Before: the same works order, as Live Orders showed it until today.", "Before: no BOM, no hours")}</section>

<section class="card"><h2><span class="n">4</span>Live Orders: now it shows its materials and hours</h2>
<div class="where">Open <a href="{LO}">{LO}</a>, the <b>Live Orders</b> tab, and type PROTO in the search box.</div>
<ul><li><b>Materials:</b> the components on the works order itself, less what's already been issued to it, checked against
stock and purchase orders as for any works order. Here, PROTOMISC is 2 short with no PO.</li>
<li><b>Hours:</b> the operations on the works order itself: set-up until the operation is started, then the run time for
the quantity still to do. Operations already finished are skipped.</li>
<li>Only works orders whose part has no BOM or route of its own are read this way. Every other works order is worked out
exactly as before: on the test copy, all 299 others came out the same.</li></ul>
{F("pt3_lo_after.png", "After: material PROTOMISC 2 short (no PO), and 3.5 hours on Assy (MLAB001) - 30 min set-up and 2 × 90 min on the build operation; the laser operation is finished, so it adds nothing.", "After: materials and hours")}</section>

<section class="card"><h2><span class="n">5</span>Capacity: prototype hours now count</h2>
<p style="margin:0">The hours go into Rachael's capacity charts in the week the works order is due, on the process for their
work centre, and show in that week's list.</p>
{F("pt4_capacity_week.png", "Assy, w/c 14/12: the prototype works order adds its 3.5 h, listed with the week's other works orders.", "Capacity week detail")}
<p class="muted" style="margin:6px 0 0">Rachael's standard weeks were set less a prototype allowance, because prototype work
wasn't in the load before. She's been asked whether that allowance should now go, so prototype hours aren't counted twice.</p></section>

<section class="card"><h2>What it needs from Sage X3</h2><ul>
<li>The prototype part's code starts with <b>PROT</b>.</li>
<li>The prototype <b>works order</b> carries its materials and operations (with their work centres and times), as Sage X3
does for a one-off job. That's what Live Orders reads; nothing extra is needed.</li>
<li>The order line carries the <b>project</b>, so the prototype sits with its project on the board.</li></ul></section>

<section class="card"><h2>Good to know</h2><ul>
<li>Every screen here only reads Sage X3; nothing is written to it.</li>
<li>Until go-live it runs on the test system, so keep using Access as normal until 4 January.</li>
<li>The full step-by-step for the board is <b>Prototype Orders - how to use it</b> (the page's 📖 User guide button).</li>
<li>Something not right? Send James Gray a screenshot and a line about it.</li></ul></section>
"""
OUT.write_text(page("Prototype work in Sage X3 - what's new", "Prototype work in Sage X3: what's new",
                    "Prototype parts start PROT; Live Orders now shows a prototype works order's own materials and hours, "
                    "and the hours count in capacity.", body, "Prototype work in Sage X3 · what's new"), encoding="utf-8")
print(OUT)
