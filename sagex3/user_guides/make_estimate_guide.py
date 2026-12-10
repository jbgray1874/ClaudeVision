"""Makes Estimate_to_SageX3_how_to.html: the step-by-step guide to the portal's Estimate -> Sage X3 screen, with the
screenshots built in (6 Dec, SCRUM-380: it was one of the two screens without one). Taken on a test copy with two
made-up estimates (DEMO-0001 READY, DEMO-0002 with a missing part code) - no customer names, no customer part codes.
7 Dec: estimates that build several parts (Dave's answers, DAVE5) - section 5, with e9_parts.png from a made-up DEMO-0003.
It follows the screen's own in-page guide (est_x3_page.html), which stays the 📖 User guide button.

    python make_estimate_guide.py <folder with e1_top.png .. e9_parts.png> <out.html>
"""
import sys
from pathlib import Path

from guide_common import fig, page

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
F = lambda n, cap, alt, narrow=False: fig(D, n, cap, alt, narrow)
PORTAL = "https://sdi-app01.sdi.local:8443/#estx3"

body = f"""
<section class="card"><h2>Where it stands</h2>
<div class="state"><div class="ok"><span class="t">Ready to try now</span>The whole screen, on <b>We are SDI</b> and <b>SDI Mig</b>,
the Sage X3 test systems: pre-check, the write-up, publishing and loading.</div>
<div class="next"><span class="t">New, 7 December</span>Estimates that build several parts: each code in column A is its own
product, with its own BOM and route, and the parent's BOM lists them (section 5), as agreed with Dave.</div>
<div class="later"><span class="t">From go-live (4 January)</span>Loading into live Sage X3, once it's agreed. Until then it only
loads into the test systems.</div></div>
<p class="muted" style="margin:10px 0 0">The pictures in this guide are from a test copy with two made-up estimates.</p></section>

<section class="card"><h2>At a glance</h2><ul>
<li>Turns a saved <b>estimate</b> into what Sage X3 needs: the <b>product</b>, its <b>bill of materials</b>, its <b>route</b>
and, for a new part, its <b>standard cost</b>.</li>
<li>Every line is <b>checked against Sage X3</b> first. The result is <span class="pill p-ok">READY</span> or
<span class="pill p-no">NOT READY</span>, with each thing to fix and the cell it's in.</li>
<li>A <b>write-up workbook</b> shows every line of the estimate, where it lands in Sage X3 and how each quantity and run time
is worked out.</li>
<li>READY estimates are <b>saved</b> to K:\\Operations\\Reporting\\SageEstimates and can be <b>loaded</b> into the Sage X3 test
systems. It creates only what Sage X3 hasn't got; it never changes a product or deletes anything.</li></ul></section>

<section class="card"><h2><span class="n">1</span>Open it and choose the environment</h2>
<div class="where">Open <a href="{PORTAL}">{PORTAL}</a>, or <b>Estimate → Sage X3</b> in the menu.</div>
<ul><li>At the top, choose <b>We are SDI (UAT)</b>, where you test, or <b>SDI Mig (test)</b>. The estimate is checked against that
system's products, and loads back into the same one. The choice is shared with Live Orders.</li>
<li>The three steps across the top are <b>Add estimates</b>, <b>Pre-check</b> and <b>Publish to Sage X3</b>. Each turns green when
done.</li></ul>
{F("e1_top.png", "The screen before any estimate is added: the environment, the three steps, the drop box and the options.", "The Estimate screen")}</section>

<section class="card"><h2><span class="n">2</span>Get the estimate ready</h2><ul>
<li><b>Any layout:</b> the estimators' template, the compact estimate and Dave's IMPORT layout are all read. Each block
(Standard Materials, Wire, Sheet Steel, Other Sheet Material, Labour) is found by its <b>heading</b>, so added or removed rows
don't matter.</li>
<li><b>The part code:</b> give the estimate a box labelled <b>Part No.</b> (or Part Number, Part Code, Parent Part) in its top rows
(1–8), with the code beside it or under it (e.g. <i>PARENT PART</i> in A4, the code in A5). Without one, the part code comes from
the drawing number, or the first code in the labour block, as before.</li>
<li><b>The drawing number and revision:</b> with a Part No. box, the <b>Drawing No.</b> and <b>Rev</b> boxes are the SDI drawing
number and revision. For a new part they go into Sage X3's Description 2, e.g. <i>Drg SDI00012345 Rev B</i>.</li>
<li><b>Several parts:</b> type each sub-part's code in <b>column A</b> of its lines, and list the sub-parts on the parent's BOM
(section 5).</li></ul></section>

<section class="card"><h2><span class="n">3</span>Add the estimates and pre-check</h2><ol>
<li>Drop one or several estimates in the box (or click it to choose them): the .xls or .xlsx exactly as saved. ✕ takes one off
the list.</li>
<li>The <b>options</b> can usually be left:
<ul><li><i>Category if the part is new</i>: FGML, or FGSL; PHANT for a phantom sub-assembly (run its own estimate first).</li>
<li><i>Sheet steel material</i>: CR4 unless the estimate says ZINTEC or Galvanised.</li>
<li><i>Part code override</i>: only to use a different code for one estimate, e.g. a test part.</li></ul></li>
<li>Press <b>① Pre-check</b>. Each estimate takes a few seconds; the list shows READY or NOT READY, the part code, and how many BOM
lines and route operations it makes.</li></ol>
{F("e2_list.png", "Two estimates pre-checked: DEMO-0001 is READY (7 BOM lines, 9 operations); DEMO-0002 has 1 thing to fix. Earlier runs, every estimator's, are listed on the right.", "The list after a pre-check")}</section>

<section class="card"><h2><span class="n">4</span>Look through a READY estimate</h2>
<p style="margin:0">Press <b>👁 View</b> on a line. The green banner means every line was checked. Underneath:</p><ul>
<li>the <b>files</b>: the write-up workbook and each Sage X3 load file, to download or preview, and the folder it was saved in,
with <b>Copy path</b>;</li>
<li>the tabs: <b>Estimate → X3</b> (where every line came from), and the <b>BOM file</b>, <b>Route file</b>, <b>Product file</b> and
<b>Cost file</b>, exactly as Sage X3 gets them, plus <b>Checks</b>.</li></ul>
{F("e3_ready.png", "DEMO-0001, READY TO LOAD: the part code from its Part No. box (D2), the SDI drawing number and revision into Description 2, and the start of the bill of materials.", "A READY estimate")}</section>

<section class="card"><h2><span class="n">5</span>The bill of materials and the route, line by line</h2><ul>
<li><b>BOM:</b> each line says which row it came from, the Sage X3 component, the quantity per unit and how it was worked out.
Sheet steel is matched to a Sage X3 sheet by gauge and size; a component listed twice is added together.</li>
<li><b>Route:</b> each labour line becomes an operation on its Sage X3 work centre, with set-up and run minutes. The run time is
60 ÷ the rate per hour × the quantity per unit.</li>
<li>Scrap isn't loaded: Sage X3's BOM import has no scrap column. It's listed so nothing is hidden.</li></ul>
{F("e4_bomroute.png", "Sections 2 and 3 of the Estimate → X3 tab: every BOM line and route operation, with how each was worked out.", "The BOM and route")}
{F("e5_itm.png", "The Product file tab: the line that creates the part in Sage X3 (a part Sage X3 already has is never changed).", "The product file")}
<h3>An estimate that builds several parts</h3><ul>
<li>Type the <b>parent's code</b> in the PARENT PART box (A5) and in column A of the parent's own lines.</li>
<li>Type each <b>sub-part's code</b> in column A of its lines: its materials, sheet steel, boards and labour. Those lines become the
sub-part's <b>own BOM and route</b>, and the sub-part goes into Sage X3 as its own product.</li>
<li>List the sub-parts on the <b>parent's BOM</b> like any material: the code in the Part code column, how many per unit in Qty
Per Unit. Type a sub-part's own lines as the estimate costs them, per <b>parent</b>: the import divides them by how many the parent uses (DAVE4 uses 2 of DAVE4SUB19, so its quantities and run times are halved; set-up stays). The Parts tab shows it under <b>Lines ÷</b>.</li>
<li>The <b>Parts</b> tab shows every part: its BOM lines, route operations, the BOM it's on, and its description, which comes from
its last labour line (e.g. <i>SHELF ASSY - P-Coat</i> gives SHELF ASSY).</li>
<li>Loading creates every product first (the sub-parts, then the parent), then every BOM, then every route, so each sub-part is in
Sage X3 before the parent's BOM names it. The estimate's unit cost goes on the parent only.</li></ul>
{F("e9_parts.png", "DEMO-0003 builds 4 parts: three sub-parts from column A, each with its own BOM and route, on the parent's BOM.", "The Parts tab")}</section>

<section class="card"><h2><span class="n">6</span>NOT READY: what to fix</h2>
<p style="margin:0">A red banner means at least one <b>STOP</b>. Open the <b>Checks</b> tab: each line says which cell to fix. Fix it in
the estimate, save, and pre-check it again. <b>WARN</b> = have a look; <b>INFO</b> = for information. A NOT READY estimate is
never saved for loading or published.</p>
{F("e6a_banner.png", "DEMO-0002 is NOT READY.", "A NOT READY banner")}
{F("e6_checks.png", "The Checks tab: the STOP is in cell H12 - a standard material with no part code.", "The Checks tab")}
<h3>The usual messages</h3><div class="tw"><table><tr><th style="width:38%">Message</th><th>What to do</th></tr>
<tr><td>"no part code"</td><td>A material line has a quantity but no code: type the Sage X3 code in the Part code column.</td></tr>
<tr><td>A component not in Sage X3, or marked DONT USE</td><td>Use the right Sage X3 code, or have the part set up in Sage X3 first.</td></tr>
<tr><td>"… is not an X3 work centre"</td><td>The labour line's department has no Sage X3 work centre yet; it needs mapping.</td></tr>
<tr><td>"no link quantity"</td><td>A line has a code but no quantity per unit.</td></tr>
<tr><td>Sheet steel: "no X3 sheet" or no gauge / size</td><td>Fill in the gauge and sheet size, or choose the right material option.</td></tr>
<tr><td>"The Part No. box is blank"</td><td>Type the part code next to it, or in the Part code option.</td></tr>
<tr><td>"This estimate builds … parts but has no parent part code"</td><td>Type the parent's code in the PARENT PART box (A5), or in the Part code option.</td></tr>
<tr><td>"Column A code … isn't on any BOM - did you mean …?"</td><td>A mistyped code in column A (DAVESUB3 for DAVE4SUB3): correct it, or the lines would make a product of their own.</td></tr>
<tr><td>WARN "Sub-part … isn't on any BOM"</td><td>Add it to the parent's BOM (code and quantity), or take its code out of column A if the lines are the parent's.</td></tr></table></div></section>

<section class="card"><h2><span class="n">7</span>Publish to Sage X3</h2><ul>
<li><b>② Publish to Sage X3</b> loads every READY estimate on the list; type PUBLISH to confirm.
<b>⚡ Check and publish in one go</b> pre-checks the list and publishes the READY ones straight away.</li>
<li>It goes into the <b>test systems only</b>, and creates only what Sage X3 hasn't got. If Sage X3 already has a different BOM or
route for the part (the estimate was changed and saved again), tick <b>Also update Sage X3</b> first; otherwise it's left as it
is. A product is never changed, nothing is deleted, and Sage X3's previous version is kept.</li>
<li><b>Where the files go:</b> each READY run is saved in <b>K:\\Operations\\Reporting\\SageEstimates</b>, in its own folder named by
part, environment, date and time: the load files and the write-up workbook.</li></ul></section>

<section class="card"><h2><span class="n">8</span>Or load one at a time</h2>
<p style="margin:0">Under a viewed estimate, the <b>Load into Sage X3</b> box:</p><ol>
<li><b>1. Check against Sage X3</b> reads Sage X3 (nothing is written) and lists what would be created: the product, the BOM, the
route. Anything Sage X3 already has shows as ALREADY IN X3 and is left as it is.</li>
<li><b>2. Load into Sage X3</b>: type the part code to confirm. It loads the product, then the BOM, then the route, through Sage X3's
own import templates, and stops at the first problem Sage X3 reports.</li>
<li>Then open the part in Sage X3 and compare its BOM and route with the write-up.</li></ol>
{F("e8_x3.png", "The Load into Sage X3 box after 1. Check: the product, BOM and route would each be created.", "The Load into Sage X3 box")}</section>

<section class="card"><h2><span class="n">9</span>Find an earlier estimate</h2>
<p style="margin:0"><b>📂 Saved estimates</b> (top) lists every folder in K:\\Operations\\Reporting\\SageEstimates, newest first, with a
search. <b>Open</b> shows it on the screen again, with the Sage X3 load; <b>Files</b> lists its files to preview or download; <b>Copy
path</b> copies the folder's address.</p>
{F("e7_saved.png", "Saved estimates: each run with its part, BOM lines and operations, whether it's in Sage X3, and its files.", "Saved estimates")}</section>

<section class="card"><h2>Good to know</h2><ul>
<li>It reads the estimate and Sage X3, and only <b>writes to the Sage X3 test systems</b> when you publish or load.</li>
<li>Every run is kept, every estimator's, under <b>Earlier runs</b>.</li>
<li>The screen's own <b>📖 User guide</b> has this guide's steps, and <b>💬 Ask the guide</b> answers questions from it.</li>
<li>Something not right? Send James Gray the estimate and a screenshot.</li></ul></section>
"""
OUT.write_text(page("Estimate to Sage X3 - how to use it", "Estimate → Sage X3: how to use it",
                    "Turn an estimate into the part, bill of materials, route and cost Sage X3 needs, checked line by line. "
                    "A step-by-step guide.", body, "Estimate → Sage X3 · how to use it"), encoding="utf-8")
print(OUT)
