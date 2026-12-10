"""Makes SDI_Intelligence_built_with_the_team.html: for Charlotte (6 Dec) - every SDI Intelligence app, which ones
matter for the move to Sage X3 and for Finance, and who at SDI has helped shape each Sage X3 screen with James.

James, 6 Dec: "this is for Charlotte ... put an html page together of what they have been working with us on. For
this we need all the sdi intelligence apps and which ones are relevant and who has been helping me with each (Lee for
commercial invoices), Selina and Dave for SDI Sage X3 Search, James for Regional Revenue, James, Dave, Simon and Rachael
for Live Orders, Estimate Dave, Tracker Sage X3 / Daily Sales Selina and Sue". The reconciliation is its own document
(make_reconciliation_note.py), with Claire and Charlotte.

The screenshots are from the screens' own user guides and test copies: made-up or test data, no real customer figures.
The other apps' names, status and one-liners are the portal's own catalogue (services.json on main-2026).

    python make_team_overview_for_charlotte.py <screenshot folder> <out folder> [<feedback .html> <out name>]

The optional feedback section (James's feedback on the team, for Charlotte) is read from a file that is NOT kept in
git - the repository is public - and written to a separate copy with its own name (6 Dec).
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
FEEDBACK = Path(sys.argv[3]).read_text(encoding="utf-8") if len(sys.argv) > 3 else ""
NAME = sys.argv[4] if len(sys.argv) > 4 else "SDI_Intelligence_built_with_the_team.html"
TODAY = dt.date.today().strftime("%-d %B %Y")
PORTAL = "https://sdi-app01.sdi.local:8443"


def img(name, width=1500):
    p = D / name
    if Image is None:
        return f"data:image/png;base64,{base64.b64encode(p.read_bytes()).decode()}"
    im = Image.open(p).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=84, optimize=True)
    return f"data:image/jpeg;base64,{base64.b64encode(b.getvalue()).decode()}"


# (menu name, view, picture, replaces, people, what it does, how they shaped it)
SCREENS = [
    ("Live Orders Sage X3", "liveorders", "liveorders.png",
     "Production's live orders sheet: a Crystal report exported from Access to Excel, edited by hand and copied into "
     "a new sheet every Monday",
     ["James Ryan", "Dave Wright", "Simon Foister", "Rachael Smith"],
     ["Production's daily plan from Sage X3's works orders: what has to be made, when, whether the materials are in, "
      "and the hours still to do by work centre and week.",
      "Red / amber / green for every job, with the reason; WO Suggestions (works orders to raise) and PO Suggestions "
      "(what to buy).",
      "Production's own notes stay with the works order from week to week, so nothing is re-typed on a Monday."],
     ["<b>Dave</b> set the requirement (\"we can't function without it\"), and his own sheet was used to check it "
      "against the Access report.",
      "<b>Simon and Dave</b> chose the layout: the Metal / Joinery / Acrylics letters and the notes columns.",
      "<b>Rachael</b> found that the live order date wasn't Sage's ship date (now fixed), asked to see who loaded "
      "each order, and checked WO Suggestions until it had everything she needed."]),
    ("Capacity charts (in Live Orders)", "liveorders", "capacity.jpg",
     "Rachael's Metal and Joinery capacity spreadsheets, filled in by hand each week",
     ["Rachael Smith"],
     ["Rachael's capacity graphs, live: hours loaded per work centre per week against the hours available, from "
      "Sage X3's works orders.",
      "Upcoming jobs can be pencilled in against capacity before their works order exists.",
      "The overview shows where each shop is over or under this week."],
     ["<b>Rachael</b> sent her two spreadsheets and the rules behind them: which processes load in the week due and "
      "which the week before, and Bench, Weld and Dress planned at 85% for contingency."]),
    ("Prototype Orders Sage X3", "protoorders", "protoorders.png",
     "Following prototype jobs across Access screens and emails",
     ["Simon Foister", "Dave Wright"],
     ["Every prototype job by its project: the order lines, stock, works orders, purchase orders, invoices and "
      "deliveries.",
      "Prototype parts are recognised by their code: every product starting PROT."],
     ["<b>Simon</b> defines what counts as prototype work; the rule that prototype part codes start PROT went to "
      "<b>Simon and Dave</b> to confirm.",
      "<b>Dave</b> also gave feedback on the board as it was built."]),
    ("SDI Sage X3 Search", "x3search", "x3search.png",
     "Access's parts list and look-ups",
     ["Selina Kuddus", "Dave Wright"],
     ["Look anything up in Sage X3: the parts list with stock, what's due in and what's needed; purchase orders and "
      "sales orders, searched column by column.",
      "The explorer shows any part's bill of materials and route through every level, and where it's used."],
     ["<b>Dave</b> asked for Access's part list from Sage X3, and suggested the explorer that opens any part's bill "
      "of materials and route through every level.",
      "<b>Selina</b> shaped the purchase order and sales order searches, from Customer Services' needs."]),
    ("Estimate → Sage X3", "estx3", "estx3.png",
     "Keying an estimate's part, bill of materials and route into the system by hand",
     ["Dave Wright"],
     ["Turns an estimating spreadsheet into the part, bill of materials, route and standard cost Sage X3 needs.",
      "Every line is checked against Sage X3 first; only a READY estimate can be loaded, into the test system."],
     ["<b>Dave</b> ran real estimates through it, which showed it had to find each block by its heading and stop on "
      "estimates that build several parts.",
      "Today it takes the part code from its own <b>Part No.</b> box, so the drawing box carries the SDI drawing "
      "number and revision into Sage X3, as Dave asked."]),
    ("Commercial Invoices Sage X3", "comminv", "comminv.png",
     "Access's commercial invoice for export shipments",
     ["Lee Merrill"],
     ["Commercial invoices made from Sage X3's pick tickets, with several pick tickets on one invoice.",
      "Each invoice is saved as a PDF and an Excel copy in K:\\Logistics\\Commercial Invoices; past invoices can be "
      "found and reprinted."],
     ["<b>Lee</b> checked it against his own commercial invoices and set the rules: no carriage line pulled through, "
      "and the electronic signature taken from the person who raised it (agreed 2 December)."]),
    ("Daily Sales Sage X3", "dailysales", "dailysales.png",
     "Finance's Daily Sales &amp; Invoice spreadsheet",
     ["Selina Kuddus", "Sue Rogers"],
     ["Finance's Daily Sales &amp; Invoice report, built from Sage X3: open orders, invoices, deliveries not yet "
      "invoiced, the months ahead and the order book, by account manager.",
      "Rebates, forecast and budget are typed into the screen, with a log of who changed what and when.",
      "Finance only, behind the Finance passcode."],
     ["It was checked against Finance's spreadsheet: all 160 figures in the check matched to the penny.",
      "<b>Selina and Sue</b> have been testing it; <b>Selina</b> is working with James on bringing more of the "
      "spreadsheets used today into SDI Intelligence in the same way."]),
    ("Regional Revenue Generation Sage X3", "regrevenue", "regrevenue.jpg",
     "Nothing: this is new, for the board",
     ["James Ryan"],
     ["Sage X3 revenue by where the product comes from: in-house, China, Poland, sub-con UK, design work and other "
      "overseas, for any period, against last year, down to the invoice line.",
      "Each sale's source is worked out from data Sage X3 already holds: the order's own works order or purchase "
      "order first, then the product. Only design work needs a tag.",
      "Its own passcode, separate from Daily Sales."],
     ["<b>James Ryan</b> asked the question it answers, and has the ten points to agree. Acuity's advice to him is "
      "answered in the board write-up, with no development needed in Sage X3."]),
    ("Tracker Sage X3", "tracker", "tracker.png",
     "Sage X3 questions spread across Jira, emails and spreadsheets",
     ["Sue Rogers", "Selina Kuddus"],
     ["Every Sage X3 item in one list: the Jira items, Customer Services' Sage questions, the data-migration fixes and "
      "the reports still to cover.",
      "Anyone can add an update with their name; it exports to Excel or a web page, and Acuity's edited copy can be "
      "imported back."],
     ["<b>Selina</b> collated and organised Customer Services' questions and issues for go-live, worked through with "
      "Acuity and James; with <b>Sue</b>, each now has an owner and the answer on record."]),
]

# The other SDI Intelligence apps, from the portal's own catalogue (services.json on main-2026, 6 Dec): name, status,
# what it is. FIN = also of interest to Finance.
FIN = [
    ("SDI Sage X3 Data Migration", "Rehearsal loads in December; go-live run 31 December",
     "Every Access table classified, cleansed and loaded into Sage X3, and proven to the penny by the automated "
     "reconciliation (see the separate document, with Claire and Charlotte)."),
    ("SDI Monday2Friday", "Pilot · one account team",
     "Account and delivery workspaces for each team: forecast by month and status, and the weekly review against a "
     "forecast freeze."),
    ("SDI Finance Agent", "Planned",
     "Variance reporting, cost analysis, board-report drafting and aged-debtor chasing."),
    ("SDI Chief of Staff Agent", "Concept",
     "An AI chief of staff for the MD, drawing on sales and finance intelligence."),
]
OTHER = [
    ("SDI Estimating Intelligence", "Live · parallel run", "Cost-estimating engine: SolidWorks PDF / DXF in, costed workbook out."),
    ("SDI Intelligence Brief to Book", "Built · in testing", "A typed client brief read by the estimating engine."),
    ("SDI Technical Design Intelligence", "In build", "Reads SolidWorks project data, and builds SDI its own design vault."),
    ("SDI Drawing Search Intelligence", "Live · studio trial", "Finds the fixture that already exists before a new one is drawn."),
    ("SDI Client Briefing Intelligence", "In testing", "A client brief comes back structured, with precedent attached."),
    ("SDI Intelligence AM CRM", "Live · sandbox pilot", "An account manager's tracker, read and updated by voice."),
    ("SDI HR Inventry", "Built", "Who is on site; staff sign-in and sign-out."),
    ("SDI People Data Intelligence · BrightHR", "Live", "Signs staff in and out to match BrightHR."),
    ("SDI Delivery Note Scanner", "Built", "Photograph a delivery note; it is read and filed against the order."),
    ("SDI Account Manager Scanner", "Being added", "The account managers' scanning app."),
    ("SDI Web Intelligence", "Beta", "AI-readiness on wearesdi.com."),
    ("SDI Recording Intelligence · OBS", "Live", "Screen recording and streaming for demos and presentations."),
    ("SDI Tech Radar Intelligence", "Live · on demand", "A scan of the AI marketplace, tuned to SDI."),
    ("SDI AI Roadmap", "Live", "The delivery plan, phase by phase."),
    ("SDI Brief &amp; Concept, Immersive Design, Design for Manufacture, Production Scheduling, Manufacture &amp; "
     "Robotics, Quality Inspection Intelligence", "Planned / discovery", "The later phases of the AI programme."),
    ("SDI Sales, Design Support and Production Control Agents; ChatBot and Voice Intelligence", "Planned",
     "Assistants for each team, and for enquiries on wearesdi.com."),
]

people = sorted({p for s in SCREENS for p in s[4]} | {"Claire Newall", "Charlotte Blackwell"},
                key=lambda n: n.split()[-1])
glance = "\n".join(
    f'<tr><td><a href="#{s[1]}-{i}"><b>{s[0]}</b></a></td><td>{s[3]}</td><td>{", ".join(s[4])}</td></tr>'
    for i, s in enumerate(SCREENS))
glance += ('\n<tr><td><a href="#recon"><b>Automated reconciliation</b></a> (data migration)</td><td>Month-end-style '
           'sign-off workbooks, built by hand</td><td>Claire Newall, Charlotte Blackwell</td></tr>')
cards = "\n".join(f"""<section class="card shot" id="{s[1]}-{i}"><div class="hd"><h2>{s[0]}</h2>
<span class="who">{" · ".join(s[4])}</span></div>
<p class="rep"><b>Replaces:</b> {s[3]}</p>
<div class="two"><div><h3>What it does</h3><ul>{"".join(f"<li>{x}</li>" for x in s[5])}</ul></div>
<div><h3>How they shaped it</h3><ul>{"".join(f"<li>{x}</li>" for x in s[6])}</ul>
<p class="link"><a href="{PORTAL}/#{s[1]}">{PORTAL}/#{s[1]}</a></p></div></div>
<figure><img src="{img(s[2])}" alt="{s[0]}"><figcaption>{s[0]}, on test data.</figcaption></figure></section>"""
                  for i, s in enumerate(SCREENS))
fin = "".join(f"<tr><td><b>{n}</b></td><td>{st}</td><td>{d}</td></tr>" for n, st, d in FIN)
oth = "".join(f"<tr><td><b>{n}</b></td><td>{st}</td><td>{d}</td></tr>" for n, st, d in OTHER)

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
.w{max-width:1080px;margin:0 auto;padding:0 16px}header .w{padding-top:26px;padding-bottom:22px}
.brand{color:var(--y);font-weight:800;font-size:12px}h1{margin:4px 0 6px;font-size:29px;letter-spacing:-.3px}
.sub{color:#d2d4d0;margin:0;max-width:820px}main.w{padding-top:22px;padding-bottom:40px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:18px}
h2{font-size:19px;margin:0 0 8px}h3{font-size:14px;margin:4px 0 4px;color:var(--muted);text-transform:uppercase;letter-spacing:.4px}
.lead{font-size:16.5px;margin:0}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-top:14px}
.kpis div{border:1px solid var(--line);border-radius:10px;padding:10px 12px;border-top:4px solid var(--y)}
.kpis b{display:block;font-size:24px}
.state{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:8px}
.state div{border:1px solid var(--line);border-radius:10px;padding:10px 12px}.state .t{display:block;font-weight:700}
.ok{border-top:4px solid var(--g)!important}.next{border-top:4px solid var(--a)!important}.later{border-top:4px solid var(--muted)!important}
ul{margin:4px 0 0 18px;padding:0}li{margin:3px 0}
table{border-collapse:collapse;width:100%;font-size:14px;margin-top:6px}th,td{border-top:1px solid var(--line);padding:8px;text-align:left;vertical-align:top}
th{background:var(--ink);color:#fff;font-weight:600}.tw{overflow-x:auto}
.shot .hd{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap}
.who{background:var(--y);color:#1d1e1d;font-weight:700;font-size:13px;border-radius:99px;padding:3px 12px}
.rep{margin:2px 0 8px;color:var(--muted)}
.two{display:grid;grid-template-columns:1fr 1fr;gap:18px}
.link{margin:8px 0 0;font-size:13px}
figure{margin:12px 0 0}figure img{width:100%;border:1px solid var(--line);border-radius:10px;display:block}
figcaption{color:var(--muted);font-size:12.5px;margin-top:5px}
.people{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}.people span{border:1px solid var(--line);border-radius:99px;padding:3px 11px;font-size:13.5px}
.muted{color:var(--muted)}
.fb{border-left:5px solid var(--y)}.fb p{margin:6px 0}.fbp{border-top:1px solid var(--line);padding-top:8px;margin-top:10px}.fb .nm{font-weight:800;font-size:16px;margin:0}.fb .hb{color:var(--muted);font-size:13.5px;margin:2px 0}
footer{color:var(--muted);font-size:13px;padding:0 16px 30px}
@media (max-width:760px){.two,.state{grid-template-columns:1fr}.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}}
@page{size:A4;margin:12mm}
@media print{body{background:#fff;font-size:12px}.card{break-inside:avoid;border:1px solid #ddd}
  header,th,.who,.kpis div{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""

page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>SDI Intelligence - built with the team</title>
<style>{CSS}</style></head><body>
<header><div class="w"><div class="brand">we.are.sdi · SDI Intelligence · for Charlotte Blackwell</div>
<h1>The Sage X3 screens, and the people who shaped them</h1>
<p class="sub">What SDI has built in-house for the move to Sage X3, who across the business has helped build each one, and where
the rest of SDI Intelligence fits. {TODAY}.</p></div></header>
<main class="w">

<section class="card"><p class="lead">SDI Intelligence now has <b>eight Sage X3 screens</b>, built in-house over November and
December. Each one was shaped by the people who will use it: they set the rules, tested it against what they use today, and
their feedback was usually built in the same day. The screens read Sage X3 and never change it. They replace Access reports and
hand-kept spreadsheets from go-live, with no development needed from Acuity.</p>
<div class="kpis"><div><b>8</b>Sage X3 screens, plus Rachael's capacity charts</div><div><b>{len(people)}</b>people across
Production, Finance, Customer Services, Logistics and the board</div><div><b>Read-only</b>to Sage X3: nothing in Sage X3 is changed</div>
<div><b>4 Jan</b>live on Sage X3 from go-live</div></div>
<div class="people">{"".join(f"<span>{p}</span>" for p in people)}</div></section>

<section class="card"><h2>Where it stands</h2>
<div class="state"><div class="ok"><span class="t">On the server now</span>Every screen below is in SDI Intelligence at
<a href="{PORTAL}">{PORTAL}</a>, reading We are SDI, the Sage X3 test system.</div>
<div class="next"><span class="t">Being tested</span>Each screen's users are testing it against what they use today. Access
stays in use until go-live.</div>
<div class="later"><span class="t">From 4 January</span>The same screens read live Sage X3. Finance's screens open only with
their own passcodes, given in person.</div></div></section>

<section class="card"><h2>At a glance</h2>
<div class="tw"><table><thead><tr><th style="width:27%">Screen</th><th>What it replaces</th><th style="width:28%">Shaped with</th></tr></thead>
<tbody>{glance}</tbody></table></div></section>

{('<section class="card fb"><h2>Feedback on the team</h2>' + FEEDBACK + '</section>') if FEEDBACK else ''}

{cards}

<section class="card" id="recon"><h2>The automated reconciliation (data migration)</h2>
<p style="margin:0"><b>Claire Newall and Charlotte Blackwell</b> have been working with James on proving the move of the finance
data to the penny: Access against the load files, the load files against Sage X3, and Sage X3 against Finance's own Access
reports, with every difference given a reason. It has its own document: <b>Finance_automated_reconciliation.pdf</b>.</p></section>

<section class="card"><h2>The rest of SDI Intelligence</h2>
<p style="margin:0 0 4px">SDI Intelligence is SDI's intranet portal. Besides the Sage X3 screens, these apps are on it.
Status and descriptions are taken from the portal's own catalogue.</p>
<h3 style="margin-top:12px">Also of interest to Finance</h3>
<div class="tw"><table><thead><tr><th style="width:27%">App</th><th style="width:24%">Status</th><th>What it is</th></tr></thead>
<tbody>{fin}</tbody></table></div>
<h3 style="margin-top:14px">The other workstreams</h3>
<div class="tw"><table><thead><tr><th style="width:27%">App</th><th style="width:24%">Status</th><th>What it is</th></tr></thead>
<tbody>{oth}</tbody></table></div></section>

<section class="card"><h2>How the work has been run</h2><ul>
<li><b>In-house, under SDI's control.</b> The screens, the rules and the data stay on SDI's own server. Acuity is asked only
for access, and for questions and settings inside Sage X3 itself.</li>
<li><b>Read-only to Sage X3.</b> The only things the screens keep are what people type into them (notes, tags, Finance's
inputs), each with the person's name and the time.</li>
<li><b>Shaped by the people who use it.</b> Each screen was tested against what its users have today, and every request is in
the Tracker and Jira with its answer.</li>
<li><b>Documented.</b> Every screen has a step-by-step user guide and an architecture page behind buttons on the screen.</li>
</ul></section>

</main>
<footer class="w">SDI Intelligence · built with the team · {TODAY}. Pictures are from test copies with made-up or test data.</footer>
</body></html>
"""
out = OUT / NAME
out.write_text(page, encoding="utf-8")
print(out, f"{out.stat().st_size / 1e6:.1f} MB")
