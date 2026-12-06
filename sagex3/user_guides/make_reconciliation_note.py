"""Makes Finance_automated_reconciliation.html: the automated reconciliation of the finance data moving from Access to
Sage X3, and how its online version in SDI Intelligence will work (6 Dec, for Charlotte; Claire and Charlotte have been
working on it with James).

James, 6 Dec: "add in a screen shot / details of the automated online reconciliation with all the details (separate
document from the other one) with a paragraph on how that will work also and that Claire and Charlotte have been
working with me on this. We had a detailed document before on this that we had provisionally put together" - that is
Finance_data_migration_explained (4 Dec), section 6, which this document takes further.

What exists today: the checks run as scripts on every load and write private workbooks (expected_totals.py,
check_sdi_mig_load.py, access_finance_reports.py, compare_access_reports.py). The online screen is the next step:
its picture is a MOCK-UP (mockups/reconciliation_mockup.html) with made-up codes and figures, and says so.

    python make_reconciliation_note.py <folder with recon_mock.png> <out folder>
"""
import base64
import datetime as dt
import io
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    Image = None

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
TODAY = dt.date.today().strftime("%-d %B %Y")


def img(name, width=1700):
    p = D / name
    if Image is None:
        return f"data:image/png;base64,{base64.b64encode(p.read_bytes()).decode()}"
    im = Image.open(p).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=86, optimize=True)
    return f"data:image/jpeg;base64,{base64.b64encode(b.getvalue()).decode()}"


CSS = """
:root{--y:#F5D947;--ink:#1d1e1d;--t:#1f2321;--muted:#5f6460;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;--soft:#f7f7f4;
  --g:#1e7a3a;--a:#a06400;--link:#1d5fa8}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;
  --card:#1c1d1c;--soft:#222322;--g:#7fd39a;--a:#f2c661;--link:#8cc0ff}}
:root[data-theme="dark"]{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;--card:#1c1d1c;--soft:#222322;
  --g:#7fd39a;--a:#f2c661;--link:#8cc0ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--t);font:15px/1.55 'Segoe UI','Helvetica Neue',Arial,sans-serif}
a{color:var(--link)}
header{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;border-bottom:4px solid var(--y)}
.w{max-width:1060px;margin:0 auto;padding:0 16px}header .w{padding-top:26px;padding-bottom:22px}
.brand{color:var(--y);font-weight:800;font-size:12px}h1{margin:4px 0 6px;font-size:29px;letter-spacing:-.3px}
.sub{color:#d2d4d0;margin:0;max-width:820px}main.w{padding-top:22px;padding-bottom:40px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:18px}
h2{font-size:19px;margin:0 0 8px}h3{font-size:15px;margin:14px 0 6px}
.lead{font-size:16.5px;margin:0}
.n{display:inline-flex;align-items:center;justify-content:center;width:26px;height:26px;border-radius:7px;background:var(--y);
  color:#1d1e1d;font-weight:800;font-size:13px;margin-right:8px;vertical-align:2px}
.flow{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-top:12px}
.flow div{border:1px solid var(--line);border-radius:10px;padding:10px 12px;position:relative;background:var(--soft)}
.flow b{display:block}.flow .k{font-size:12px;color:var(--muted);font-weight:700}
.people{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:8px}
.people div{border:1px solid var(--line);border-radius:10px;padding:10px 12px;border-top:4px solid var(--y)}.people b{display:block}
table{border-collapse:collapse;width:100%;font-size:14px;margin-top:6px}th,td{border-top:1px solid var(--line);padding:8px;text-align:left;vertical-align:top}
th{background:var(--ink);color:#fff;font-weight:600}.tw{overflow-x:auto}
.ok{color:var(--g);font-weight:700}.to{color:var(--a);font-weight:700}
ul,ol{margin:6px 0 0 20px;padding:0}li{margin:3px 0}
figure{margin:12px 0 0}figure img{width:100%;border:1px solid var(--line);border-radius:10px;display:block}
figcaption{color:var(--muted);font-size:12.5px;margin-top:5px}
.note{background:var(--soft);border-left:4px solid var(--y);padding:8px 12px;border-radius:6px;margin:10px 0 0}
.muted{color:var(--muted)}
footer{color:var(--muted);font-size:13px;padding:0 16px 30px}
@media (max-width:760px){.flow,.people{grid-template-columns:1fr}}
@page{size:A4;margin:12mm}
@media print{body{background:#fff;font-size:12px}.card{break-inside:avoid;border:1px solid #ddd}
  header,th,.n,.people div{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""

body = f"""
<section class="card"><p class="lead">Every pound and every open line that moves from Access to Sage X3 is checked
<b>automatically, three ways, to the penny</b>: Access against the files we load, those files against what Sage X3 actually
holds, and Sage X3 against Finance's own Access reports. Every difference left is <b>given a reason</b>, and nothing is
signed off until the only differences are ones Finance has agreed. The checks run today on every rehearsal load. The next
step is to put them <b>online in SDI Intelligence</b>, so Finance can see each run, agree each difference and sign off on
screen instead of in workbooks.</p>
<div class="flow"><div><span class="k">Start</span><b>Access</b>at the cut-off, with Finance's same-moment reports</div>
<div><span class="k">Check 1</span><b>The load files</b>what we send to Sage X3, with what's held back and why</div>
<div><span class="k">Check 2</span><b>Sage X3</b>what actually went in, line by line, read back from Sage X3</div>
<div><span class="k">Check 3</span><b>Finance's reports</b>aged debtors, aged creditors, stock: walked to the penny</div></div></section>

<section class="card"><h2>Who has been working on it</h2>
<div class="people"><div><b>Claire Newall</b>Finance. Runs Access's aged debtors and creditors at the moment of each extract, so
there are no timing differences; gives each customer its accounting code; agrees the differences that are left.</div>
<div><b>Charlotte Blackwell</b>Finance Director. Set the questions it has to answer (different customer and supplier codes,
part-delivered and part-invoiced orders) and will sign off the result.</div>
<div><b>James Gray</b>Built the checks and runs them on every load; building the online version.</div></div>
<p class="muted" style="margin:10px 0 0">The rule agreed on 18 November: no failed loads, and the reconciliation must line up
100%, apart from documented adjustments made after the extract.</p></section>

<section class="card"><h2><span class="n">1</span>The three checks</h2>
<div class="tw"><table><thead><tr><th style="width:22%">Check</th><th>What it proves</th><th style="width:30%">What it compares</th><th style="width:15%">Where it stands</th></tr></thead><tbody>
<tr><td><b>Access → the load files</b></td><td>Every open item and order line in Access at the cut-off is either in a load
file or listed with its reason, and the control totals tie.</td><td>Debtors and creditors by document type, currency and age
band; the clearing accounts the ledgers post against; the debtors control-account split by accounting code; sales and
purchase orders by currency; works orders; stock.</td><td><span class="ok">Built</span>, run on every rehearsal</td></tr>
<tr><td><b>The load files → Sage X3</b></td><td>What Sage X3 actually holds, against what was sent: matched, matched with a
difference, sent but not in Sage X3 (rejected), or in Sage X3 but not sent.</td><td>Line by line, read back from Sage X3
ourselves (read-only), with Acuity's import logs as confirmation. Sage X3 numbers orders itself, so lines are matched on their
content.</td><td><span class="ok">Built</span> for orders and works orders; <span class="to">next</span> for the ledger items</td></tr>
<tr><td><b>Sage X3 → Finance's Access reports</b></td><td>Sage X3's aged debtors and creditors, and the stock valuation, match
Finance's own Access reports item by item, with every difference classed.</td><td>Access's "Aged Debtors / Creditors by Days
with Transactions" and the stock valuation, run by Finance at the moment of the extract, against Sage X3's aged balance.</td>
<td><span class="ok">Built</span>, proven to the penny on Claire's 4 November reports</td></tr>
</tbody></table></div></section>

<section class="card"><h2><span class="n">2</span>Every difference gets a reason</h2>
<div class="tw"><table><thead><tr><th style="width:28%">Reason</th><th>What it means</th><th style="width:30%">What closes it</th></tr></thead><tbody>
<tr><td>Rejected by Sage X3</td><td>Sent, but Sage X3 refused it</td><td>Fixed at source and sent again</td></tr>
<tr><td>Held back on purpose</td><td>Left out of the load, with the reason (for example an account Finance has excluded)</td><td>Agreed by Finance</td></tr>
<tr><td>Not yet set up in Sage X3</td><td>The customer, supplier or product isn't in Sage X3 yet, so its items wait</td><td>Set up, then a top-up load</td></tr>
<tr><td>Control account</td><td>The customer's accounting code puts it in a different debtors control account</td><td>The right code; a transfer journal if it was wrong at the load</td></tr>
<tr><td>Currency</td><td>Sage X3's exchange rate against the sterling value held in Access</td><td>Agreed by Finance (pence)</td></tr>
<tr><td>Timing</td><td>Posted, paid or allocated between the cut-off and the moment a report was run: new since, cleared since, or a changed amount</td><td>Disappears when Finance's report is run at the extract moment</td></tr>
<tr><td>Client</td><td>The same item on a different account</td><td>Checked with Finance; usually a merged or re-coded account</td></tr>
<tr><td>Population</td><td>A whole account on one side only (a filter in a report, or nothing open on one side)</td><td>Checked with Finance</td></tr>
</tbody></table></div>
<p style="margin:10px 0 0">For each ledger the check is a <b>walk</b>: Finance's Access total, then each group of differences,
to Sage X3's total. It must tie to the penny, so nothing can hide in a rounding line.</p></section>

<section class="card"><h2><span class="n">3</span>How it has done so far</h2><ul>
<li><b>17 November:</b> aged debtors and creditors reconciled three ways, to the penny: Claire's Access reports, our 4 November
extract, and Sage X3's aged balance report.</li>
<li><b>The 2 December rehearsal</b> (loaded into SDI Mig on 3 December): 843 customer items, 2,066 supplier items, 3,829 sales
order lines, 917 purchase order lines and 686 works orders were checked from Access into the files. Everything held back is
listed by account with its reason, waiting for the accounts to be set up and topped up.</li>
<li><b>Different codes:</b> every row changed from its Access account to its Sage X3 code through the cross-reference, and the
reconciliation is done per Sage X3 code, so merged accounts add up correctly.</li>
<li><b>Still to finish:</b> the files → Sage X3 check for the ledger items; the decision on order lines invoiced ahead of delivery;
and how work in progress on part-made works orders comes across.</li></ul></section>

<section class="card"><h2><span class="n">4</span>The online version: how it will work</h2>
<p style="margin:0">Today the checks write workbooks that James sends to Finance. The online version puts the same checks on a
<b>Reconciliation Sage X3</b> screen in SDI Intelligence, for Finance only, behind its own passcode. After every load (each
rehearsal, the go-live run on 31 December and every top-up) it runs by itself: it reads the Access extract taken at the
cut-off, the files that were loaded, what Sage X3 now holds (read-only) and Finance's same-moment Access reports, and shows
the three checks with a clear tied or to-look-at for each. Finance can open the walk for debtors and creditors, drill from any
difference to the account and the item, and mark each remaining difference agreed, with their name and the time kept. When
every difference is agreed, Claire and then Charlotte sign off on the screen, and the whole run downloads as an audit pack in
Excel. Every run is kept, so the go-live sign-off sits beside the rehearsals that led to it.</p>
<figure><img src="{img("recon_mock.png")}" alt="Mock-up of the Reconciliation Sage X3 screen"><figcaption><b>Mock-up, with
made-up account codes and figures</b>: how the Reconciliation Sage X3 screen will look. The three checks, the sign-off, the
debtors and creditors walks to the penny, and every difference with its reason.</figcaption></figure>
<h3>What Finance will do on it</h3><ol>
<li>Run Access's aged debtors and creditors at the extract moment, as now, and drop them on the screen.</li>
<li>Look at anything marked "to look at", and at each difference and its reason.</li>
<li>Agree each difference, or send it back to be fixed and topped up.</li>
<li>Sign off: Claire, then Charlotte. Then download the audit pack.</li></ol>
<div class="note">It reads Access and Sage X3 and never changes either. The only things it keeps are Finance's agreements and
sign-offs, with names and times, on SDI's own server.</div></section>

<section class="card"><h2><span class="n">5</span>What we need from Finance</h2><ol>
<li>The customer accounting codes (Claire): they decide the debtors control-account split.</li>
<li>Confirmation of the accounts deliberately left out (intercompany and similar), so they show as agreed differences.</li>
<li>Access's aged debtors and creditors at the moment of each extract, and the stock valuation.</li>
<li>The invoicing cut-off on 31 December: the last time invoices are raised in Access.</li>
<li>Decisions on order lines invoiced ahead of delivery and on work in progress, once the check gives the numbers.</li>
<li>The control-account balances at the cut-off, or the trial balance, for the final tie-out.</li></ol></section>
"""

page = (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>Automated reconciliation</title>'
        f'<style>{CSS}</style></head><body><header><div class="w"><div class="brand">we.are.sdi · Sage X3 migration · '
        f'Finance</div><h1>Proving the move to Sage X3 to the penny: the automated reconciliation</h1>'
        f'<p class="sub">How the finance data moving from Access to Sage X3 is checked, where it stands, and how the online '
        f'version will work. With Claire Newall and Charlotte Blackwell. {TODAY}.</p></div></header>'
        f'<main class="w">{body}</main><footer class="w">Sage X3 migration · automated reconciliation · {TODAY}. Follows '
        f'"Moving the finance data from Access to Sage X3" (4 December). The screen picture is a mock-up with made-up '
        f'figures.</footer></body></html>')
out = OUT / "Finance_automated_reconciliation.html"
out.write_text(page, encoding="utf-8")
print(out, f"{out.stat().st_size / 1e6:.1f} MB")
