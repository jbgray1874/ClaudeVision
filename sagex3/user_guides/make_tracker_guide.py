"""Makes Tracker_Sage_X3_how_to.html: the step-by-step guide to the portal's Tracker Sage X3 screen, with the screenshots
built in (6 Dec, SCRUM-380: it was one of the two screens without one). Taken on a test copy of the tracker's items (an
edit made for the pictures went to the copy, not the real tracker). It follows the screen's own "How it works" tab.

    python make_tracker_guide.py <folder with t1_top.png .. t7_help.png> <out.html>
"""
import sys
from pathlib import Path

from guide_common import fig, page

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
F = lambda n, cap, alt, narrow=False: fig(D, n, cap, alt, narrow)
PORTAL = "https://sdi-app01.sdi.local:8443/#tracker"

body = f"""
<section class="card"><h2>Where it stands</h2>
<div class="state"><div class="ok"><span class="t">In use now</span>Every Sage X3 item in one list: the Jira items, Customer
Services' Sage questions, the data-migration fixes and the reports still to cover.</div>
<div class="next"><span class="t">Kept up to date</span>Anyone can add an update with their name; Acuity's edited copy can be taken back
in; James brings Jira up to date from the changes.</div>
<div class="later"><span class="t">Through go-live</span>The same list carries the go-live items (P1) and what follows (P3).</div></div>
<p class="muted" style="margin:10px 0 0">Nothing on this screen changes Jira, Access or Sage X3.</p></section>

<section class="card"><h2>At a glance</h2><ul>
<li><b>One list</b> of every Sage X3 item, searchable and filtered by group, status, priority and owner.</li>
<li><b>Click an item</b> to change its status, priority, owner, next action, answer or notes. Every change keeps <b>who and when</b>.</li>
<li><b>Export</b> a copy to Excel or a web page, for SDI or for Acuity; <b>import</b> Acuity's edited Excel copy back.</li>
<li><b>Reports</b> shows every report people use today and what SDI's own screens now give.</li></ul></section>

<section class="card"><h2><span class="n">1</span>Open it and type your name</h2>
<div class="where">Open <a href="{PORTAL}">{PORTAL}</a>, or <b>Tracker Sage X3</b> in the menu.</div>
<ul><li>Type your name in the box at the top right <b>first</b>. It's kept with every change you make.</li>
<li>The tiles across the top count all items, those not done, the P1 items needed for go-live, Customer Services' open questions,
the Run 5 fixes, the reports not done, and items not yet in Jira. Click a tile to show just those.</li></ul>
{F("t1_top.png", "The top of the tracker: your name, the tiles and the tabs.", "The tracker's top")}</section>

<section class="card"><h2><span class="n">2</span>Find an item</h2><ul>
<li>Type in <b>Search</b>: a reference, a Jira key, or words in the item or its answer.</li>
<li>Narrow it with <b>Group</b>, <b>Status</b>, <b>Priority</b> and <b>Owner</b>. The count says how many are shown.</li>
<li>Each Jira key opens the item in Jira.</li></ul>
{F("t2_list.png", "Searching for Live Orders: 12 of 169 items, each with its group, status, priority, owner, next action and latest answer.", "The item list")}</section>

<section class="card"><h2><span class="n">3</span>Update an item</h2><ol>
<li>Click the item. Its panel opens on the right.</li>
<li>Change the <b>status</b>, <b>priority</b>, <b>owner</b>, <b>next action</b>, <b>answer / update</b> or <b>notes</b>.</li>
<li>Press <b>Save</b>. The change is kept with your name and the time, and shows in the item's <b>History</b>.</li></ol>
{F("t3_item.png", "An item's panel, with a next action typed in (on a test copy).", "An item's panel", narrow=True)}
<p class="muted" style="margin:6px 0 0">Priority: <b>P1</b> needed for go-live (4 January), <b>P2</b> to define or resolve before go-live,
<b>P3</b> after go-live. <b>+ New item</b> adds one that isn't in Jira yet.</p></section>

<section class="card"><h2><span class="n">4</span>Export a copy</h2><ul>
<li>Choose who the copy is for: <b>SDI</b>, or <b>Acuity</b> (finance-only items are left out of Acuity's copies).</li>
<li><b>⬇ Excel</b>: a Summary sheet, the Tracker sheet (Acuity type in the yellow columns, add new items as rows with no ID, and send
it back), Reports and Read me.</li>
<li><b>⬇ Web page</b>: a read-only report - headline figures, progress by area, the reports and every item, with search - that opens
in any browser and prints on A4 landscape.</li></ul></section>

<section class="card"><h2><span class="n">5</span>Take in Acuity's copy</h2><ol>
<li>Open the <b>Import Acuity's copy</b> tab and drop the Excel file they sent back.</li>
<li>Each change is listed, <b>was / now</b>, ticked. Untick any you don't agree with.</li>
<li>Press <b>Take in the ticked changes</b>. Nothing is taken in until you do.</li></ol>
{F("t5_import.png", "The Import Acuity's copy tab, before a file is dropped.", "The import tab")}</section>

<section class="card"><h2><span class="n">6</span>Reports</h2>
<p style="margin:0">The <b>Reports</b> tab lists every report people use today, who uses it, where it lives in Sage X3, and whether SDI's
own screens (Live Orders, Estimate → Sage X3, Daily Sales, Commercial Invoices and the rest) cover it: <b>Covered</b> only where a
screen really provides it. Click a report to update it.</p>
{F("t4_reports.png", "The Reports tab: each report, its Sage X3 home, what our screens give and what's still missing.", "The reports tab")}</section>

<section class="card"><h2><span class="n">7</span>Changes</h2>
<p style="margin:0">The <b>Changes</b> tab lists everything typed or imported, newest first, with who, when, the field, and the old and new
value. <b>⬇ Download changes (Excel)</b> is how James brings Jira up to date.</p>
{F("t6_changes.png", "The change made in step 3, with who made it and when.", "The changes tab")}</section>

<section class="card"><h2>Good to know</h2><ul>
<li>The list is rebuilt from Jira when James updates it.</li>
<li>The <b>How it works</b> tab on the screen has these rules in short.</li>
<li>Something not right? Send James Gray a screenshot and a line about it.</li></ul>
{F("t7_help.png", "The How it works tab.", "How it works")}</section>
"""
OUT.write_text(page("Tracker Sage X3 - how to use it", "Tracker Sage X3: how to use it",
                    "Every Sage X3 item in one list: find it, update it with your name, export a copy and take Acuity's "
                    "changes back in. A step-by-step guide.", body, "Tracker Sage X3 · how to use it"), encoding="utf-8")
print(OUT)
