"""Makes Live_Orders_Capacity_how_to.html: the guide to the Capacity tab on Live Orders (Rachael, 3-4 Dec; SCRUM-370),
with the screenshots built in - taken on a test copy with made-up works orders, jobs and customers.
6 Dec: section 7, prototype works orders now carry their own hours (LO-13, SCRUM-379), and the question it raises about
the prototype allowance in the standard week.

    python make_capacity_guide.py <folder with 1_overview.png .. 9_prototype.png> <out.html>
"""
import base64
import datetime as dt
import html
import io
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    Image = None

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
TODAY = dt.date.today().strftime("%-d %B %Y")


def img(n, width=1900):
    if Image is None:
        return "data:image/png;base64," + base64.b64encode((D / n).read_bytes()).decode()
    im = Image.open(D / n).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=86, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def fig(n, cap, alt):
    return f'<figure><img src="{img(n)}" alt="{html.escape(alt)}"><figcaption>{cap}</figcaption></figure>'


page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Live Orders capacity how-to</title>
<style>
:root{{--y:#F5D947;--ink:#1d1e1d;--t:#1f2321;--muted:#5f6460;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;--soft:#f7f7f4;
  --g:#1e7a3a;--gb:#e3f4e8;--a:#a06400;--ab:#fff1c7;--r:#b42318;--rb:#fde2e1;--m:#3b6ea8}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;
  --card:#1c1d1c;--soft:#222322;--g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;--r:#ff998d;--rb:#3a1d1b;--m:#7fa9dc}}}}
:root[data-theme="dark"]{{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;--card:#1c1d1c;--soft:#222322;
  --g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;--r:#ff998d;--rb:#3a1d1b;--m:#7fa9dc}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--t);font:15px/1.55 'Segoe UI','Helvetica Neue',Arial,sans-serif}}
header{{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;border-bottom:4px solid var(--y)}}
.w{{max-width:1080px;margin:0 auto;padding:0 16px}}header .w{{padding-top:24px;padding-bottom:20px}}
.brand{{color:var(--y);font-weight:800;font-size:12px}}h1{{margin:4px 0 6px;font-size:28px;letter-spacing:-.3px}}
.sub{{color:#d2d4d0;margin:0}}main.w{{padding-top:22px;padding-bottom:40px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:18px}}
h2{{font-size:18px;margin:0 0 6px;display:flex;align-items:center;gap:10px}}
.n{{display:inline-flex;align-items:center;justify-content:center;min-width:28px;height:28px;border-radius:8px;background:var(--ink);color:var(--y);font-weight:800;font-size:14px}}
.where{{background:var(--soft);border-left:4px solid var(--y);padding:8px 12px;border-radius:6px;margin:8px 0}}
figure{{margin:12px 0 4px}}figure img{{width:100%;height:auto;border:1px solid var(--line);border-radius:10px;display:block}}
figcaption{{color:var(--muted);font-size:13px;margin-top:6px}}ul,ol{{margin:6px 0 0 20px;padding:0}}li{{margin:3px 0}}
table{{border-collapse:collapse;width:100%;font-size:14px;margin-top:6px}}th,td{{border-top:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}}
th{{background:var(--ink);color:#fff;font-weight:600}}.tw{{overflow-x:auto}}
.state{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:8px}}
.state div{{border:1px solid var(--line);border-radius:10px;padding:10px 12px}}.state .t{{display:block;font-weight:700}}
.ok{{border-top:4px solid var(--g)!important}}.next{{border-top:4px solid var(--a)!important}}.later{{border-top:4px solid var(--muted)!important}}
@media (max-width:760px){{.state{{grid-template-columns:1fr}}}}
.st{{font-weight:700;border-radius:99px;padding:1px 8px;font-size:12px;white-space:nowrap}}.r{{background:var(--rb);color:var(--r)}}.a{{background:var(--ab);color:var(--a)}}.g{{background:var(--gb);color:var(--g)}}
.muted{{color:var(--muted)}}code{{background:var(--soft);border:1px solid var(--line);border-radius:4px;padding:0 4px;font-size:13px}}
footer{{color:var(--muted);font-size:13px;padding:0 16px 30px}}
@page{{size:A4;margin:12mm}}
@media print{{body{{background:#fff;font-size:12.5px}}.card{{break-inside:avoid;border:0;padding:0 0 10px}}figure{{break-inside:avoid}}header,.st{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}}}
</style></head><body>
<header><div class="w"><div class="brand">we.are.sdi · Production · Sage X3</div><h1>Live Orders: Capacity</h1>
<p class="sub">Your Metal and Joinery capacity charts, live from Sage X3 all week - with the hours available you can change, and jobs pencilled in. A step-by-step guide. {TODAY}.</p></div></header>
<main class="w">

<section class="card"><h2>Where it stands</h2>
<div class="state"><div class="ok"><span class="t">Ready to try now</span>The Capacity tab and the Overview cards on <b>We are SDI</b> (the Sage X3 test system), with your hours from the 19 October spreadsheets.</div>
<div class="next"><span class="t">To confirm</span>Which Sage X3 work centres make up each process, which Joinery processes count in the week the job is due, and the prototype allowance now prototype hours are counted (see the end of this guide).</div>
<div class="later"><span class="t">From go-live (4 January)</span>The same, on live Sage X3 - no more re-doing the sheet each Monday.</div></div>
<p style="margin:10px 0 0" class="muted">Nothing here is written to Sage X3. The pictures are from a test copy with made-up works orders, jobs and customers.</p></section>

<section class="card"><h2>At a glance</h2>
<p><b>Where:</b> SDI Intelligence, <b>https://sdi-app01.sdi.local:8443/#liveorders</b> → the <b>Capacity</b> tab (and the two capacity cards on the <b>Overview</b>).</p>
<ul><li><b>Hours to do</b> come from Sage X3's open works orders - the route run time × the quantity still to make (plus set-up if none are made yet), as Work-centre load - so they're right after every Regenerate, all week.</li>
<li><b>Your rule:</b> paint / powder and assembly count in the week the works order is due; every other process counts the week before.</li>
<li><b>Hours available</b> = your standard week × the % you load it to (85% on Bench, Weld, ManM &amp; Dress) - changed week by week for holidays, sickness, breakdowns, overtime or a shutdown.</li>
<li><b>Pencil in</b> jobs that are coming but have no works order yet - everyone sees them, hatched, on the charts.</li>
<li>Everything you change is kept with your name and the time.</li></ul></section>

<section class="card"><h2><span class="n">1</span>The Overview</h2>
<p>The Overview has a card for Metal and one for Joinery: each process's % of capacity used for this week and the next three. <span class="st g">Green</span> under 90%, <span class="st a">amber</span> 90-100%, <span class="st r">red</span> over capacity. <b>Open Capacity →</b> goes to the full view.</p>
{fig("1_overview.png", "The capacity cards on the Overview.", "Capacity cards on the Overview")}</section>

<section class="card"><h2><span class="n">2</span>The charts</h2>
<p>Choose <b>Metal</b> or <b>Joinery</b>. One chart per process, eight weeks (this week + 7, as your sheet):</p>
<ul><li><b>Blue</b> - hours to do on Sage X3 works orders; <b>hatched</b> - pencilled in; <b>red</b> - the part over capacity.</li>
<li>The <b>black line</b> is the hours available that week; <b>dashed</b> when the week has been changed (holiday, shutdown...).</li>
<li>The number on each bar is the <b>% of capacity used</b>; <b>!</b> means hours with no capacity (e.g. the Christmas shutdown).</li>
<li>Hover a bar for the figures; click it for the detail (step 4).</li></ul>
{fig("2_charts.png", "Metal: this week is overloaded (overdue work counts this week); the Christmas shutdown week shows '!'.", "Metal capacity charts")}
{fig("8_joinery.png", "Joinery, with a job pencilled in (hatched) in w/c 14/12.", "Joinery capacity charts")}</section>

<section class="card"><h2><span class="n">3</span>Week by week</h2>
<p>The table under the charts works like your sheet. Each cell: <b>% used</b>, then <b>hours to do (+ pencilled in) / hours available</b>; <b>✎</b> marks a changed week; <b>↳ carried over</b> is what isn't done by the end of the week and rolls into the next. <b>Later</b> is work due after the eight weeks; the last column is what's still carried over at the end.</p>
{fig("3_table.png", "Metal week by week, with the Metal total at the bottom.", "Week-by-week table")}</section>

<section class="card"><h2><span class="n">4</span>Click a week: the works orders, and change its hours</h2>
<ul><li><b>Hours available</b>, built up: standard week × loaded-to %, × the shop's % open, ± this week's change.</li>
<li>What was <b>carried in</b> from the week before, and what's <b>to do</b> this week.</li>
<li>The <b>works orders</b> in that week, biggest first, and anything pencilled in.</li>
<li><b>Change this process this week:</b> type the hours (minus for a holiday, sickness or a breakdown; plus for overtime) and the reason, then <b>Save</b>. <b>Clear</b> puts it back.</li>
<li><b>Whole shop this week:</b> the % open - e.g. 80% for a bank-holiday week, 0% for a shutdown.</li></ul>
{fig("4_detail.png", "Weld, w/c 07/12: one welder on holiday (-37.5 h), with last week's overload carried in.", "Week detail")}</section>

<section class="card"><h2><span class="n">5</span>Pencil in a job</h2>
<ol><li><b>＋ Pencil in a job</b>, on Metal or Joinery.</li>
<li>Type the job (e.g. the quote), the customer, the week the work will be done and a note.</li>
<li>Type the hours for each process it needs (from the estimate, if you have it), then <b>Pencil it in</b>.</li>
<li>When the order comes in and its works order is raised, <b>Remove</b> it - the works order then carries the real hours.</li>
<li><b>New (9 December):</b> each pencilled-in job also shows on the <b>Live Orders</b> list, in its week, hatched and marked
<b>PENCILLED IN</b> - the job, customer, shop and hours, with no works order and no materials asked for - so everyone viewing
Live Orders sees what's coming. The week's band counts it apart from the works orders. <b>Status → Pencilled in</b> lists
just these.</li></ol>
{fig("5_reserve.png", "Pencilling in a job: hours by process, for the week chosen.", "Pencil in a job")}
{fig("7_pencilled.png", "Everything pencilled in for the shop, with who added it - Remove takes one off.", "Pencilled-in jobs")}
{fig("8_pencilled_on_lo.png", "The same job on the Live Orders list, in w/c 14/12: hatched, 32 hours of Metal, no works order (made-up test data).", "A pencilled-in job on Live Orders")}</section>

<section class="card"><h2><span class="n">6</span>Settings</h2>
<p><b>⚙ Settings</b> lists each process: its <b>Sage X3 work centres</b>, the <b>standard week</b> (the hours the people on it work, plus regular overtime, less the prototype allowance), the <b>core</b> hours (full strength, for reference), the % it's <b>loaded to</b>, and whether its hours count in the <b>week due</b>. Change one and <b>Save</b>; <b>Add</b> creates a new process. Work centres that aren't in any process are listed underneath with their hours, so nothing is missed.</p>
{fig("6_settings.png", "Metal settings, as taken from your 19 October sheet (picture from before 9 December: the guillotine MLAB003 and rolling MLAB005 now count in ManM & Dress).", "Capacity settings")}</section>

<section class="card"><h2><span class="n">7</span>Prototype works orders now count (new, 6 December)</h2>
<p>A prototype part (code starting PROT) has no route of its own in Sage X3: its materials and operations are on the works order itself. Until now Live Orders read only the part's route, so a prototype works order showed "No BOM in X3" and <b>no hours</b>, and its work never reached these charts.</p>
<ul><li>Now, when the part has no BOM or route of its own, Live Orders reads the <b>operations on the works order</b>: set-up until the operation is started, then the run time for the quantity still to do. Finished operations are skipped.</li>
<li>Those hours count in the week like any other works order, on the process for their work centre, and show in the week's list.</li>
<li>Parts with their own BOM and route are worked out exactly as before.</li></ul>
{fig("9_prototype.png", "Assy, w/c 14/12: prototype works order WOMOCK70000 (PROTO000001) now adds 3.5 h - 30 min set-up and 2 × 90 min on the build operation; its laser operation, already finished, adds nothing.", "A prototype works order in a week's list")}
<p class="muted" style="margin:6px 0 0">Your standard weeks were set <b>less the prototype allowance</b>, because prototype work wasn't in the load. Now it is, so prototype hours could be counted twice: see question 5 at the end.</p></section>

<section class="card"><h2>How it's worked out</h2>
<div class="tw"><table><tr><th>Figure</th><th>How</th></tr>
<tr><td>Hours to do</td><td>For every open works order: its route's run time × the quantity still to make, plus set-up if nothing is made yet - per Sage X3 work centre, added up per process. A prototype works order whose part has no route of its own uses the operations on the works order itself (6 Dec).</td></tr>
<tr><td>Which week</td><td>The week the works order is due for processes ticked <b>due week</b> (Powder coat, Assy, Spray, Manual / Pack); the week before for the rest. Overdue works orders count in this week.</td></tr>
<tr><td>Hours available</td><td>Standard week × loaded-to % × the shop's % open that week ± that week's change.</td></tr>
<tr><td>% used</td><td>(Hours to do + pencilled in) ÷ hours available.</td></tr>
<tr><td>Carried over</td><td>Hours not done by the end of the week roll into the next. Unlike the spreadsheet, a quiet week doesn't bank spare hours for later (no negative arrears).</td></tr></table></div></section>

<section class="card"><h2><span class="n">8</span>New on Live Orders (9 December)</h2><ul>
<li><b>Sub-assembly works orders sit under their parent</b> (Dave, DAVE8): a works order that makes a part another works order on
the <b>same sales order</b> needs is a sub-assembly of it. The list starts on <b>Top level only</b>, so the parent shows alone,
marked <b>Top +2 sub</b>; choose <b>Top level and subs</b> to see them. Their hours still count in the charts.</li>
<li><b>SO qty on WO Suggestions</b> (Rachael): the quantity on the sales order line beside <b>To make</b>, amber where the
suggestion is more than the order - an odd minimum order quantity stands out.</li>
<li><b>Outsource jobs show as OS</b> in the Shops column (Kerry): a works order routed to an outsource work centre (a code
starting OS) is made outside, so the shop floor doesn't make it too. Outsource work centres are in no process, so they never
load the charts.</li>
<li><b>Guillotine and rolling count in ManM & Dress</b> (your answer) - added to your settings as well.</li></ul></section>

<section class="card"><h2>Your answers (8 December)</h2>
<ol><li><b>Work centres:</b> guillotine and rolling are ManM - done. The robot: if it's the Robomac, it gets a work centre of its
own, "Wire" - Dave to confirm.</li>
<li><b>Joinery's "assembly":</b> Spray and Manual / Pack in the week due, Bench the week before - confirmed.</li>
<li><b>Standard hours:</b> still to check in Settings.</li>
<li><b>Due date:</b> the works order's due date - as it is.</li>
<li><b>Prototype allowance:</b> you'll adjust the prototype hours in the charts yourself (⚙ Settings or a week's hours), as they
vary so much by project.</li></ol></section>
</main>
<footer class="w">SDI Intelligence · Live Orders Sage X3 · Capacity · {TODAY}. Pictures from a test copy with made-up data.</footer>
</body></html>"""
OUT.write_text(page, encoding="utf-8")
print(OUT, f"{len(page) / 1e6:.1f} MB")
