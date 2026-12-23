"""The step-by-step diagrams (inline SVG sequence diagrams) on system_architecture.html.

29 Nov: Live Orders and Estimate -> X3 were drawn with this same code. 2 Dec: Prototype Orders - its section goes in
between the markers <!-- prototype-orders --> ... <!-- /prototype-orders -->, so running this again replaces it
rather than adding a second copy. 4 Dec: Regional Revenue Generation, between <!-- regional-revenue --> markers.

    python arch_diagrams.py [system_architecture.html]
"""
import sys
from html import escape
from pathlib import Path

W, X = 980, [125, 375, 625, 860]
KIND = {"user": "u", "read": "r", "write": "w", "file": "f"}


def tspans(lines, x, y0, dy=16, cls="lb", anchor="middle"):
    return f'<text class="{cls}" x="{x}" y="{y0}" text-anchor="{anchor}">' + "".join(
        f'<tspan x="{x}" dy="{0 if i == 0 else dy}">{escape(t)}</tspan>' for i, t in enumerate(lines)) + "</text>"


def diagram(pid, title, lanes, steps):
    out, y, n = [], 92, 0
    for kind, *rest in steps:
        if kind == "msg":
            a, b, k, label = rest
            lines = label.split("\n")
            y += 14 + 16 * len(lines)
            x1, x2 = X[a] + (8 if b > a else -8), X[b] + (-8 if b > a else 8)
            n += 1
            mid = (x1 + x2) / 2
            out.append(f'<line class="m {KIND[k]}" x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" marker-end="url(#{pid}-{KIND[k]})"/>')
            out.append(tspans(lines, mid, y - 8 - 16 * (len(lines) - 1)))
            bx = x1 + (13 if b > a else -13)
            out.append(f'<circle class="bd" cx="{bx}" cy="{y}" r="11"/><text class="bn" x="{bx}" y="{y + 4}" text-anchor="middle">{n}</text>')
            y += 18
        else:                                                # a note box on one lane
            lane, k, label = rest
            lines = label.split("\n")
            h = 16 * len(lines) + 14
            y += 12
            n += 1
            out.append(f'<rect class="nb {KIND[k]}" x="{X[lane] - 112}" y="{y}" width="224" height="{h}" rx="8"/>')
            out.append(tspans(lines, X[lane], y + 20, cls="lb"))
            bx = X[lane] - 112
            out.append(f'<circle class="bd" cx="{bx}" cy="{y + h / 2}" r="11"/><text class="bn" x="{bx}" y="{y + h / 2 + 4}" text-anchor="middle">{n}</text>')
            y += h + 10
    H = y + 16
    head = []
    for i, (t, sub) in enumerate(lanes):
        head.append(f'<line class="ll" x1="{X[i]}" y1="62" x2="{X[i]}" y2="{H - 6}"/>')
        head.append(f'<rect class="hb h{i}" x="{X[i] - 105}" y="6" width="210" height="54" rx="9"/>')
        head.append(f'<text class="ht" x="{X[i]}" y="29" text-anchor="middle">{escape(t)}</text>')
        head.append(f'<text class="hs" x="{X[i]}" y="47" text-anchor="middle">{escape(sub)}</text>')
    marks = "".join(f'<marker id="{pid}-{c}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                    f'<path class="ah {c}" d="M0,0 L10,5 L0,10 z"/></marker>' for c in KIND.values())
    return (f'<div class="sqw"><svg class="sq" viewBox="0 0 {W} {H}" role="img" aria-labelledby="{pid}-t">'
            f'<title id="{pid}-t">{escape(title)}</title><defs>{marks}</defs>' + "".join(head) + "".join(out) + "</svg></div>")


KEY_READ = ('<div class="key"><span><i style="border-color:var(--muted)"></i>a person, or the portal working</span>'
            '<span><i style="border-color:var(--g)"></i>reads Sage X3 (nothing changed)</span>'
            '<span><i style="border-color:var(--m)"></i>files on SDI\'s network</span></div>')

PT = diagram("pt", "Prototype Orders, from Regenerate to the board, step by step",
    [("Production / prototypes", "Prototype Orders page (browser)"), ("SDI Intelligence portal", "server SDI-APP01"),
     ("Notes and workbook", "server"), ("Sage X3", "SDI Mig or We are SDI")],
    [("msg", 0, 1, "user", "Choose the environment,\npress ↻ Regenerate"),
     ("msg", 1, 3, "read", "Read open order lines (with their project),\nworks orders and materials, stock, POs"),
     ("msg", 1, 3, "read", "Then read invoice and delivery lines,\ninvoices, customers and projects"),
     ("note", 1, "user", "Keep the newest pull in the\nenvironment's exports folder"),
     ("note", 1, "user", "Cover each project line in due-\ndate order: stock, its works order\nand X3's shortages, open POs"),
     ("msg", 1, 2, "file", "Read the agreed actions\n(kept with Production's notes)"),
     ("msg", 1, 0, "user", "Projects and lines: red / amber /\ngreen and why; invoices, deliveries"),
     ("msg", 0, 1, "user", "Type an agreed action on a line"),
     ("msg", 1, 2, "file", "Save it, with who and when"),
     ("msg", 0, 1, "user", "⬇ Excel"),
     ("msg", 1, 0, "user", "The workbook (projects, lines,\nWOs, POs, invoices, deliveries)")])

PT_SECTION = ("<!-- prototype-orders -->\n<h2 id=\"prototype-orders\">How Prototype Orders works</h2>\n"
              '<p class="muted">One Regenerate and a look at the board, step by step. Numbers follow the order things '
              "happen; read down the page.</p>\n" + KEY_READ + "\n" + PT + """
<ol class="flow">
<li><b>↻ Regenerate</b> reads Sage X3 (read-only) in two steps: first the same pull as Live Orders - open sales-order lines with their project, works orders and their materials, stock, open purchase-order lines; then the invoice and delivery lines, invoice headers, customers and projects. One pull at a time, shared with Live Orders and the overnight read.</li>
<li><b>Which lines:</b> every open sales-order line with a project, plus any line whose part or description says PROTO. The page narrows it by project code, category or status. Simon's definition of prototype work (REP-14) will set the rule.</li>
<li><b>The board</b> is worked out when the page opens, from the newest pull. Each line is covered in due-date order - free stock, then the works order made for it with X3's own material shortages (or the BOM when there's no works order yet), then open purchase orders - so two lines never count the same stock or PO twice. Red / amber / green, with the reasons.</li>
<li><b>Each project's history:</b> its sales invoices (credit notes negative) and deliveries, from the lines that carry the project. The project's name, category and status come from Sage X3's project record.</li>
<li><b>Agreed actions</b> typed on a line are kept on the server with Production's notes, with who and when.</li>
<li><b>Nothing is written to Sage X3, and Access isn't read.</b></li>
</ol>
<!-- /prototype-orders -->
""")
XS = diagram("xs", "SDI Sage X3 Search, from the page to the answer, step by step",
    [("Anyone", "SDI Sage X3 Search (browser)"), ("SDI Intelligence portal", "server SDI-APP01"),
     ("Exports folder", "the newest X3 pull · server"), ("Sage X3", "SDI Mig or We are SDI")],
    [("msg", 1, 3, "read", "05:30 and Regenerate: the full read;\nthen only what changed - every\n5 minutes, or 30 s (real-time cache)"),
     ("msg", 1, 2, "file", "Keep the copy of each data set\ncurrent (5 minutes, or 30 s)"),
     ("msg", 0, 1, "user", "Open the screen; choose\nthe environment"),
     ("msg", 1, 2, "file", "Read each data set (kept in\nmemory until it changes)"),
     ("msg", 1, 0, "user", "Parts list, PO and SO lines, product\ngroups - all from the environment\nchosen, never the other one"),
     ("msg", 0, 1, "user", "Type in the column boxes,\nor click a part"),
     ("msg", 1, 3, "read", "A part not in the copy yet (just\nloaded): read it live, with its\nnew sub-parts, and add it"),
     ("note", 1, "user", "Explode its BOM through every\nlevel, find where it's used, its\nroute and its open orders"),
     ("msg", 1, 0, "user", "BOM, where used, route,\nworks orders, SO and PO lines")])

XS_SECTION = ("<!-- x3-search -->\n<h2 id=\"x3-search\">How SDI Sage X3 Search works</h2>\n"
              '<p class="muted">Searching parts, exploring a BOM and route, looking up orders. Numbers follow the order '
              "things happen; read down the page.</p>\n" + KEY_READ + "\n" + XS + """
<ol class="flow">
<li><b>No pull of its own:</b> it reads the copy of Sage X3's data the portal keeps - read in full at 05:30 (products, BOMs, routes) and at Live Orders' Regenerate (works orders, stock, orders), and <b>topped up with what changed</b> - every 5 minutes, or every 30 seconds where the real-time cache is on, when the screen shows ● Live and the time and refreshes its lists itself (see How the screens stay current). One Description column holds Sage X3's three description boxes.</li>
<li><b>A part loaded since the last read</b> (an estimate just loaded): the explorer reads it from Sage X3 there and then, with any of its parts that are new too, and adds them to the copy - it says "Read from Sage X3 at …".</li>
<li><b>Customer invoices</b> (9 Dec, for Sue and Selina): every sales invoice and credit note line - customer, the sales order and line it came from, part, product group, quantity, value (a credit note negative, so a filtered list adds up) - from the invoices Daily Sales' Build reads, topped up like the rest. The Sales orders list's <b>delivered, not invoiced</b> tick box uses the same invoices.</li>
<li><b>Parts list:</b> one row per part - descriptions, category, drawing, made or bought, physical and free stock, due in on purchase orders, needed for sales and for works orders, due in on works orders, BOM and route, commodity code, country of origin and the customers who buy it - searchable column by column, as Access's part list. The commodity code is Sage X3's (<code>intrastatCommodity</code>) where the product holds one, else Access's, from the customs register <code>C:\ProgramData\SDI\customs\product_customs.csv</code> that <code>drawings_from_access.py</code> writes from Access read-only (<code>PMA_COMMODITY_CODE</code>, <code>PMA_ANAL_FIELD5</code>); the origin always comes from that register, as Sage X3's product holds none. A column says which source each code came from.</li>
<li><b>BOM and route explorer:</b> any part's BOM through every level (quantities per one of the part), where it's used, its route operations and times, and its open works orders, sales and purchase order lines. Click a component to explore it in turn.</li>
<li><b>Purchase and sales orders:</b> every order line in the pull, open and closed, searchable column by column; click an order number to see all its lines.</li>
<li><b>Product groups</b> (8 Dec): products grouped by Sage X3's five product statistical groups - a customer's standard lines, or a purpose such as ticketing - with their stock, what's needed, works orders and POs in progress, quantity sold and issued to works orders, totals for the group picked, and what the report still needs. See <a href="#product-groups">How Product groups works</a>.</li>
<li><b>The two environments never mix</b> (8 Dec): SDI Mig and We are SDI each have their own Sage X3 connection, exports folder and in-memory copy; each day's folder records which Sage X3 its data came from, and a folder from the other environment (copied to the wrong place by hand) is left out by every screen and by the top-up, and named on the screen. Switching environment on the page drops anything still loading for the one you left.</li>
<li><b>Nothing is written to Sage X3, and Access isn't read.</b> Material cost isn't shown: Sage X3's standard costs aren't in the data we read.</li>
</ol>
<!-- /x3-search -->
""")
RR = diagram("rr", "Regional Revenue Generation, from the passcode to the board's figures, step by step",
    [("Board / Finance", "Regional Revenue page (browser)"), ("SDI Intelligence portal", "server SDI-APP01"),
     ("Tags and exports", "server"), ("Sage X3", "SDI Mig or We are SDI")],
    [("msg", 0, 1, "user", "Open the screen; type the\nRegional Revenue passcode"),
     ("note", 1, "user", "Check it against the stored hash\n(5 wrong tries: locked 1 minute)"),
     ("msg", 0, 1, "user", "↻ Read fresh from Sage X3"),
     ("msg", 1, 3, "read", "Read sales invoices and their lines,\nsuppliers, customers, PO lines\nand works order lines"),
     ("msg", 1, 2, "file", "Keep the newest pull of each data set\n(products kept current by the top-up)"),
     ("msg", 1, 2, "file", "Read the revenue source tags"),
     ("note", 1, "user", "Give every invoice line one source:\ntag, the order's own works order\nor project PO, made, the country\nof the supplier on the PO before\nthe invoice - else Unclassified"),
     ("msg", 1, 0, "user", "Every line in GBP, with its\nsource and the reason"),
     ("note", 0, "user", "Periods, comparisons, charts and\ndrill-downs worked out in the\nbrowser; ⬇ Excel (CSV)"),
     ("msg", 0, 1, "user", "Tag a product (Finance)"),
     ("msg", 1, 2, "file", "Save the tag with who and when;\nlog every change")])

RR_SECTION = ("<!-- regional-revenue -->\n<h2 id=\"regional-revenue\">How Regional Revenue Generation works</h2>\n"
              '<p class="muted">Opening the screen, reading Sage X3 and tagging a product, step by step. Numbers follow '
              "the order things happen; read down the page.</p>\n" + KEY_READ + "\n" + RR + """
<ol class="flow">
<li><b>Its own passcode:</b> the screen opens with the Regional Revenue passcode, not the Daily Sales one (6 Dec), so the board's passcode opens only this screen. Only a hash of it is kept on the server (REVENUE_PASS_HASH, made by <code>--revenue-passcode</code>); the page sends the passcode with each request and forgets it when the tab closes.</li>
<li><b>↻ Read fresh from Sage X3</b> reads, read-only: <b>sales invoices</b> (number, type, credit or debit, invoice date, accounting date, currency, customer, totals excluding tax in the invoice's currency and in pounds), <b>sales invoice lines</b> (invoice, line, product and description, quantity, net price, amount excluding tax, sales order and line, project), <b>suppliers</b> (code, name, <b>country</b>), <b>customers</b> (code, name, country), <b>purchase order lines</b> (order, supplier, order date, product, project) and <b>works order lines</b> (works order, product, the sales order it was made for). Products (code, <b>category</b>, descriptions, made / bought flags) come from the portal's copy - read in full at 05:30 and topped up with what changed (every 5 minutes, or 30 seconds where the real-time cache is on). One pull at a time, shared with Live Orders.</li>
<li><b>One source per invoice line</b>, the first rule that applies: the product's <b>tag</b>; the <b>order's own evidence</b> (6 Dec) - a works order for the product made for this sales order = in-house, or a purchase order for the product on this order's project = that supplier's country (a project billed to more than one customer is general and not used); <b>made</b> (category FGML or PHANT) = in-house; <b>bought</b> (FGSL, RAWML) = the country of the supplier on the latest purchase order for that product on or before the invoice date, leaving out other jobs' project purchases unless there's nothing else (else the first one after): China (and Hong Kong), Poland, UK = sub-con UK, any other country = other overseas; otherwise <b>Unclassified</b>, with the reason - never guessed.</li>
<li><b>Money:</b> the line's amount excluding tax, in pounds at the invoice's own rate (its total in pounds ÷ its total in its currency); credit notes negative; the migrated opening balances (types MINV, MCRN, MREC, MJDT, MJCT) left out.</li>
<li><b>Tags</b> are the only thing the screen saves: per product, in the environment's runs folder on the server, with who and when and a log of every change - until Sage X3 has a product field for them.</li>
<li><b>Nothing is written to Sage X3, and Access isn't read.</b></li>
</ol>
<!-- /regional-revenue -->
""")
TU = diagram("tu", "How the screens stay current with Sage X3, the real-time cache, step by step",
    [("Anyone", "a Sage X3 screen (browser)"), ("SDI Intelligence portal", "server SDI-APP01 · real-time worker"),
     ("Exports folder", "the copy the screens read · server"), ("Sage X3", "SDI Mig or We are SDI")],
    [("note", 1, "user", "Every 30 seconds: one round\nper environment (a worker\neach); one at a time (a lock)"),
     ("msg", 1, 3, "read", "For each data set the screens use:\nwhat has changed since last time?"),
     ("msg", 3, 1, "read", "Only the changed records - usually\nnone (about 0.2 s a question)"),
     ("note", 1, "user", "Swap them in by key; a changed\nBOM or route re-read whole;\nstock re-read when moved\n(no more than every 2 min)"),
     ("msg", 1, 2, "file", "Write each copy whole; note the\ntime; keep the heartbeat fresh"),
     ("note", 1, "user", "Each data set held in memory once,\nshared by every screen; only a\nfile that changed is read again"),
     ("msg", 0, 1, "user", "Every 20 seconds: anything\nnew? (a few bytes)"),
     ("msg", 1, 0, "user", "'Live - as at' time; the lists\nrefresh in place, filters, sort\nand scroll kept"),
     ("msg", 1, 3, "read", "05:30 and Regenerate: the full read,\nwhich also drops records deleted\nin Sage X3")])

TU_SECTION = ("<!-- x3-topup -->\n<h2 id=\"x3-topup\">How the screens stay current with Sage X3</h2>\n"
              '<p class="muted">The real-time cache (8 Dec), step by step. Numbers follow the order things happen; read '
              "down the page.</p>\n" + KEY_READ + "\n" + TU + """
<ol class="flow">
<li><b>Why a copy at all:</b> a full read of We are SDI is 16,694 products, 30,395 BOM lines and 32,301 route operations - 10 to 20 minutes through Sage X3's API. So the screens open from a copy on the server, and the copy is kept up to date instead of read again in full.</li>
<li><b>Real time</b> (8 Dec, James: "we need to build a real time cache"): where it's switched on, the portal itself runs a round <b>every 30 seconds</b> for each environment - one worker for SDI Mig and one for We are SDI, started with the portal (<code>x3_live.py</code>). A change made in Sage X3 is on SDI Sage X3 Search within about a minute, without anyone pressing anything. Where it's off, the scheduled task does the same round <b>every 5 minutes</b> and the screens read the files as they always have.</li>
<li><b>How it knows what changed:</b> Sage X3 stamps every record when it changes (<code>_updateStamp</code>), and its API answers "changed since" in about 0.2 seconds (checked on We are SDI, 8 Dec: <code>x3_api.py live-check</code>). Each round asks, for each data set the screens use - products, BOMs, routes, works orders and their lines, stock, sales and purchase order lines, customers, suppliers, invoices, work centres - only for what changed since its last round: 14 small questions per environment, about one a second between both. A quiet round changes nothing.</li>
<li><b>How it updates the copy:</b> changed records replace the old ones by their key (a product's code, an order's number and line, …); a changed BOM or route is read again whole for that part, so a line taken off goes too; a changed product has its statistical groups read again; stock is read again in full when an order, works order or stock record changed - no more than every 2 minutes, so a busy morning doesn't re-read it every 30 seconds - and at least every 30 minutes, because Sage X3 deletes a stock record when it's used up.</li>
<li><b>In memory:</b> each data set's copy is held in the portal's memory once and shared by every screen that reads it (SDI Sage X3 Search, Prototype Orders, Regional Revenue); only a data set whose file changed is read again. Before 8 Dec any change meant every screen read the whole copy again.</li>
<li><b>On the screen:</b> SDI Sage X3 Search shows <b>● Live · Sage X3 as at hh:mm:ss</b>. Every 20 seconds it asks the portal how current its data is (a few bytes); when anything it shows has changed, its lists refresh in place - keeping what's typed in the column boxes, the sort and the scroll - never in a list someone is typing in, at most once a minute, and not while the tab is hidden. <b>⚠ … not updating</b> means Sage X3 isn't answering (hover for why); the lists keep the last copy read.</li>
<li><b>What it can't see:</b> a record deleted in Sage X3 has no change time. The full read at 05:30, and Live Orders' Regenerate for works orders, stock and orders, still catch those - as before.</li>
<li><b>Safe, with a fall-back:</b> read-only; one round at a time for each environment, whoever runs it (a lock file, <code>_sync.lock</code>); never while a full read is writing; each copy is written whole and swapped in. The 5-minute scheduled task (<code>x3_sync.ps1</code>) stays: while the worker's heartbeat (<code>_live_worker.json</code>) is fresh it stands aside; if the portal stops, or Sage X3 stops answering, it carries on within minutes. <code>sync.log</code> in the exports folder has every change and failure (a quiet round at most every 5 minutes); where each data set got to is in <code>sync_state.json</code>.</li>
<li><b>On and off:</b> <b>off unless the portal's settings say <code>X3_LIVE=1</code></b> (8 Dec: SDI-APP01 is short of memory, so it stays as it is; the real-time cache goes on the new server). A file named <code>_live_off</code> in an environment's exports folder pauses its worker with no restart (the 5-minute task takes over); <code>X3_LIVE_OFF=1</code> overrides; <code>X3_LIVE_SECONDS</code> sets the interval (30 by default, 10 at least).</li>
<li><b>Memory</b> (measured 8 Dec on rows shaped like Sage X3's, at We are SDI's sizes): a data set takes about 4-5 times its file size in memory. SDI Sage X3 Search already holds about 150 MB per environment once opened (products, routes, order lines); the cache adds about 100 MB per environment for the rest of its data, up to about 265 MB per environment with every data set held - roughly 0.5 GB for both environments - and a round that rewrites the biggest data set (routes) needs up to about 180 MB more for a few seconds (the scheduled task does the same today, in its own process). Size the server with that headroom, alongside anything else it runs.</li>
<li><b>The other screens:</b> Prototype Orders and Regional Revenue read the same in-memory copy, so opening or reloading them shows data no more than about 30 seconds old; their pages don't refresh themselves yet - the portal's <code>/api/live-orders/x3/live</code> gives them the same "how current" answer when they do. Live Orders' board is a workbook built at Regenerate and is unchanged.</li>
<li><b>Single parts are read live:</b> a part the copy doesn't have yet is read from Sage X3 when it's explored (SDI Sage X3 Search), so a part loaded a minute ago shows straight away.</li>
</ol>
<!-- /x3-topup -->
""")
# 8 Dec (SCRUM-382; James: "change the user guide and the architecture to include a section about this"): Product groups
PG = diagram("pg", "Product groups, from a group set in Sage X3 to the report, step by step",
    [("SDI (Selina)", "Sage X3 · We are SDI"), ("Sage X3", "SDI Mig or We are SDI · read-only API"),
     ("SDI Intelligence portal", "server SDI-APP01"), ("Exports folder", "the copy the screens read · server")],
    [("msg", 0, 1, "user", "Set up the group values; give\nproducts their groups (up to 5 fields)"),
     ("msg", 2, 1, "read", "05:30 with the products: each\nproduct's own list of statistical\ngroups (read-only)"),
     ("msg", 1, 2, "read", "Product code, which field (1-5),\nthe group's code and description"),
     ("msg", 2, 3, "file", "One row per product and field, in\nthat environment's folder only"),
     ("msg", 2, 1, "read", "Each top-up: products changed?\nRe-read just their groups"),
     ("note", 2, "user", "Join with stock, orders, works\norders, invoices; check what the\nreport still needs"),
     ("msg", 2, 0, "user", "Product groups tab: the groups,\ntotals, what's still needed, and\nquestions for SDI")])

PG_SECTION = ("<!-- product-groups -->\n<h2 id=\"product-groups\">How Product groups works</h2>\n"
              '<p class="muted">The 🏷 Product groups tab of SDI Sage X3 Search (8 Dec, SCRUM-382). Numbers follow the order '
              "things happen; read down the page.</p>\n" + KEY_READ + "\n" + PG + """
<ol class="flow">
<li><b>What it's for:</b> SDI groups products for certain customers - a customer's standard (repeat) lines, or products with a purpose such as ticketing - and reports each group's stock, usage, and works orders and POs in progress. In Access this was a shared description; in Sage X3 it's the product's five <b>statistical group</b> fields, each holding one value from a list set up in Sage X3. Nothing is taken from Access: the report reads Sage X3 only.</li>
<li><b>Where Sage X3 keeps them:</b> the API's schema (<code>x3_api.py schema</code> / <code>fields</code>, read-only) shows a node <code>x3MasterData.productStatisticalGroups</code> (code, denormalizedIndex = which field, statisticalGroup { code description }) and the same as a list inside each product (<code>product.statisticalGroups</code>). Asked for on its own, Sage X3 answers "system-error" on that node - and on <code>customerStatisticalGroups</code> - in both environments (Support IDs in the runbook, 8 Dec), even one field and five rows at a time. Read as each product's own list it answers cleanly: 16,000+ products on We are SDI and 20,000+ on SDI Mig, no errors. So that's how it's read; the node is only a fallback. The names are taken from the schema, never guessed.</li>
<li><b>When:</b> with the products every morning at 05:30 (and Live Orders' Regenerate), into each environment's own exports folder; then the top-up (every 5 minutes, or 30 seconds where the real-time cache is on) re-reads the groups of any product changed in Sage X3. A page Sage X3 sends with part of a record missing is noted on the read's log line, never taken silently.</li>
<li><b>The report:</b> one row per product with a group - its groups, physical and free stock, due in on POs, needed for sales and works orders, due in on works orders, open order lines, quantity sold in the last 3 and 12 months (sales invoice lines, credit notes counting back), issued to works orders, and customers - joined from the same copy as the rest of the screen. Pick a group for its products and totals.</li>
<li><b>What the report needs:</b> the tab checks, each time it's read, what it depends on - the groups read, products with a group, stock and orders read, invoices read (for the Sold columns), the field names - and shows each as Ready, Waiting for data or Needs an answer, with SDI's open questions. While no product has a group it shows the report's layout with one made-up row, never in the download. A link goes straight to it: the portal's <code>#x3search/groups/wearesdi</code> (or <code>/sdimig</code>) opens the screen at this tab in that environment. The field names and questions are held in one place in <code>x3_search.py</code> (PG_SPEC), so an answer changes the screen with one edit.</li>
<li><b>Environments:</b> SDI Mig and We are SDI are read, stored and cached separately; a folder from the other environment is never read, and the page drops any answer that arrives after a switch.</li>
<li><b>Read-only:</b> nothing is written to Sage X3; the groups are set in Sage X3 itself, by SDI.</li>
</ol>
<!-- /product-groups -->
""")
# 8 Dec (SCRUM-384, INT-X3-07; James: "build the provisional screen SDI PurchaseStockInvoiceMatchSageX3"): purchase invoices
PI = diagram("pi", "SDI Purchase Stock Invoice Match, from a supplier's invoice PDF to the Sage X3 purchase invoice, step by step",
    [("Finance", "the screen (browser)"), ("SDI Intelligence portal", "server SDI-APP01"),
     ("PL Invoices · exports", "\\\\sdi-dc01\\...\\PL Invoices · Sage X3 copy"), ("Claude · Sage X3", "reads the PDF · POs, receipts")],
    [("msg", 0, 1, "user", "Tick PDFs in the PL Invoices\nfolder, or upload them"),
     ("msg", 1, 2, "file", "Read the PDF (read-only);\nread before? use that reading"),
     ("msg", 1, 3, "read", "Claude reads it: supplier, VAT no.,\ninvoice no., date, POs, totals\nand every line"),
     ("msg", 1, 2, "file", "Keep the reading (one per PDF);\nSage X3 PO lines, receipts,\ninvoices, suppliers, register"),
     ("note", 1, "user", "Find the PO; each line to its PO\nline (part, net price) and to the\nreceipts awaiting invoice; not\nalready in Sage X3; totals"),
     ("msg", 1, 0, "user", "Matched (+ the Sage X3 invoice it\nwould make) / Check / No PO /\nNot read - PDF beside it"),
     ("msg", 0, 1, "user", "Matched: press Create in Sage X3,\ntype the invoice number"),
     ("msg", 1, 3, "write", "Create the purchase invoice, NOT\nposted, lines against receipts\n(the write Estimate uses)"),
     ("msg", 1, 0, "user", "Created in Sage X3 + its number\n(or Sage X3's reason) - Finance\nposts it in Sage X3")])

PI2 = diagram("pi2", "The background reader (switched off until its scheduled task is created), step by step",
    [("Scheduled task", "every 15 minutes (SDI-APP01)"), ("PL Invoices · or its copy", "read-only"),
     ("Claude", "reads the PDF"), ("Work folder", "reads · usage · status · log")],
    [("note", 0, "user", "Stop if _auto_off is there, or\nanother run is going, or today's\ncap (150) is used"),
     ("msg", 0, 1, "file", "List the PDFs saved in the last\n14 days, newest first"),
     ("msg", 0, 3, "file", "Skip any already read; leave any\nClaude failed on twice"),
     ("msg", 0, 2, "read", "Send each new PDF (up to 10 a run),\none at a time"),
     ("msg", 0, 3, "file", "Keep the reading, the tokens used,\nthe day's count and the run's status"),
     ("note", 0, "user", "Stop at once if Claude's key is\nrefused, or three reads in a row fail")])

PI_SECTION = ("<!-- purchase-invoices -->\n<style>.pi-w code{white-space:normal;overflow-wrap:anywhere}</style>\n<h2 id=\"purchase-invoices\">How SDI Purchase Stock Invoice Match works</h2>\n"
              '<p class="muted">The screen (8-9 Dec, SCRUM-384 / INT-X3-07) that replaces Capture and Access\'s '
              "Purchase Invoice Register. Numbers follow the order things happen; read down the page.</p>\n" + KEY_READ.replace(
                  "</div>", '<span><i style="border-color:var(--a)"></i>creates in Sage X3 (on Finance\'s click)</span></div>')
              + "\n" + PI + """
<h3>What it replaces - Farhana's Capture process, step by step</h3>
<div class="tw pi-w"><table><tr><th>Step</th><th>Today (Access and Capture)</th><th>On Sage X3</th><th>This screen now</th></tr>
<tr><td>1. Purchase order</td><td>Access PO; each line ordered, delivered, accepted, invoiced, rejected, outstanding</td><td>Purchase order (<code>purchaseOrderLine</code>)</td><td>Read: ordered, received, price, currency, supplier</td></tr>
<tr><td>2. Goods booked in</td><td>Each delivery its own receipt (voucher), with the supplier's delivery note</td><td>Purchase receipt (<code>purchaseReceipt</code>, <code>purchaseReceiptLine</code>; the delivery note is <code>supplierPackingSlip</code>)</td><td>Read: each receipt line - booked in, returned, rejected, invoiced - and the delivery note</td></tr>
<tr><td>3. Invoice arrives</td><td>PDF to the Accounts inbox or Capture</td><td>The same</td><td>PL Invoices folder or upload</td></tr>
<tr><td>4. Read</td><td>Capture: 11 header fields; each line's order, order line, part, quantity, price, discount</td><td>-</td><td>Claude: the same, and the delivery note</td></tr>
<tr><td>5. Match</td><td>Each line to its delivery's quantity awaiting invoice, at the PO price</td><td>Invoice line &rarr; PO line &rarr; receipt line, less what's invoiced</td><td><b>Done</b> (9 Dec): PO line net price; receipts awaiting invoice (oldest first, or the delivery note's); already in Sage X3</td></tr>
<tr><td>6. Invoice on hold</td><td>Purchase invoice, status H, lines linked to the delivery voucher and delivery note</td><td>Purchase invoice (<code>purchaseInvoice</code>), lines against <code>purchaseReceipt</code> / <code>purchaseReceiptLine</code>, not posted</td><td><b>Built</b> (9 Dec): Create in Sage X3 on a Matched invoice - <code>x3Purchasing.purchaseInvoice.create</code>, not posted, lines against <code>purchaseReceiptLine</code>; SDI Mig and We are SDI</td></tr>
<tr><td>7-8. Post; ledger</td><td>Finance approves and posts; supplier ledger with the PDF</td><td>Posted; supplier account with the PDF</td><td>Not yet</td></tr>
</table></div>
<ol class="flow pi-w">
<li><b>Why:</b> today (Farhana's notes, 14 Oct) Purchasing raises the PO in Access; Goods In books the goods in against it; the supplier emails the invoice PDF to the Accounts inbox or to Capture; Capture reads it and matches each line to the PO's deliveries - what has been booked in, at the PO's unit price and quantity - a <b>three-way match</b> (PO, goods booked in, invoice). A match goes into Access's Purchase Invoice Register on hold, to be released and posted by hand; the rest wait to be done by hand. Sage X3 replaces Access on 4 January, so the match moves onto Sage X3's purchase orders and what is booked in against them.</li>
<li><b>The invoices:</b> the PL Invoices folder (<code>\\\\sdi-dc01\\shareddata$\\Shared\\Finance\\Purchase Ledger\\PL Invoices</code> - always the UNC path, as a mapped drive letter isn't there for the service; read in place, never changed; until the server's account has read access, a copy on the server: <code>C:\\ProgramData\\SDI\\LiveOrders\\PurchaseInvoices\\PL Invoices copy</code>), or PDFs uploaded on the screen (kept in the portal's work folder on the server).</li>
<li><b>Reading - done by Claude, an AI model; we run no OCR software, rules or templates.</b> Everything the screen depends on is the analysis of the document: recognising the text on the page (scans included), understanding the layout (the header, the table of lines, the totals) and working out which number is the invoice number, which is the PO and which is the VAT number. That analysis is done by <b>Claude</b> (model <code>claude-opus-5-5</code>), a multimodal AI model run by Anthropic, reached through the API with the portal's own key - so the PDF is sent to Anthropic's service for this step (James 8 Dec: "details outside are ok.. we already have sagex3 outside"). The portal hands it the PDF as a document, with instructions and a fixed list of fields (a JSON schema); Claude looks at each page as an image and fills the list: supplier, VAT number, invoice number and date, PO numbers, delivery notes, currency, net, VAT, gross, and every line (SDI part code, supplier code, description, quantity, unit price, net). It reads by understanding the document rather than following fixed rules for each supplier, so any supplier's layout works with nothing set up per supplier (a scan should too - to be confirmed on real scans). It is told to copy exactly and leave a field blank rather than guess. The portal's own code does no analysis at this step: it sends the PDF, receives the fields and keeps them. <b>Claude can misread</b> - which is why the PDF is shown beside what was read, and why accuracy is measured on real invoices before anyone relies on it. Each PDF is read once and kept by its fingerprint (SHA-1); Read again reads it afresh. Each reading records the tokens it used, and a running total is kept, so the cost per invoice is known rather than guessed.</li>
<li><b>Matching - ordinary program code of ours, no AI</b> (the second half: Claude only reads, our code decides) (worked out every time the screen looks, so it follows Sage X3 as goods are received), against the environment chosen - SDI Mig or We are SDI, never mixed: the PO numbers on the invoice - Sage X3's own (POH-...) or the Access number (5xxxxxx) through the legacy-number register built at the go-live load, used only where that PO is in this environment with the same supplier; each valued line to its PO line by part code, unit price (to the penny, <code>PINV_PRICE_TOL</code>) and description - and if the invoice shows SDI's part code and it isn't the PO line's, that line is flagged even at the same price, so a different product is never matched; the price against the PO line's <b>net</b> price (<code>netPrice</code>, after its discounts - a line printed at the gross price less a discount passes when its value comes to the net); the quantity against the <b>receipts awaiting invoice</b> on that PO line (9 Dec, Capture's "Select Delivery By Order": each receipt line's booked in less returned, rejected and already invoiced; the oldest delivery first - or, when the invoice quotes a delivery note Goods In typed on a receipt, only that delivery, so an invoice for a delivery already invoiced says so instead of taking another's quantity; receipt lines joined to the PO line by Sage X3's own link <code>purchaseOrderLine._id</code>, else PO + part) - until the receipts have been read once, the PO line's total received less invoiced (with the test switch on and no receipt for the line, its quantity ordered - below); the delivery note on the invoice against the receipt's (shown, not blocking); already in Sage X3 (the same supplier and supplier's invoice number - <code>supplierSourceDocument</code> - on a Sage X3 purchase or supplier invoice); the supplier (the PO's, against the invoice's VAT number or name); lines = net, net + VAT = gross, VAT at the rate; the same supplier and invoice number read twice. Zero-value lines are ignored, as Capture does; carriage not on the PO is flagged. The same invoice and the same Sage X3 data always give the same result, with every reason listed. The only pattern-matching is small tidying: dropping spaces and punctuation from PO and VAT numbers before comparing, splitting names into words, and a word list that recognises carriage / delivery / freight lines.</li>
<li><b>Receipts and invoices from Sage X3</b> (9 Dec, Farhana's Capture document: "this is what we are trying to solve"): four data sets added to <code>x3_api.py</code> with the field names Sage X3 itself listed on the server (<code>x3_api.py find-fields</code>, read-only, saved as <code>x3_fields_capture.txt</code>) - <code>po_receipt_lines</code> (<code>x3Purchasing.purchaseReceiptLine</code>), <code>po_receipts</code> (<code>purchaseReceipt</code>: the supplier's delivery note), <code>purchase_invoices</code> (<code>purchaseInvoice</code>) and <code>supplier_invoices</code> (<code>x3Finance.supplierInvoice</code>, where the open items loaded at go-live are). The screen reads them in full itself, once a day per environment and whenever one has never been read (<code>x3_api.py pull ... --env</code> in a background thread, as Daily Sales' Build does; the result in <code>capture_pull.json</code>); the 5-minute top-up then keeps them current (<code>SYNC_KEYS</code>). The PO lines also bring their own <code>_id</code>, <code>netPrice</code>, <code>quantityInPurchaseUnitInvoiced</code> and <code>matchingTolerance</code> (optional fields, so an older Sage X3 still pulls); receipts and purchase invoices also bring their own <code>recordUrl</code> - Sage X3's link to the record - so the screen's <b>open in Sage X3</b> goes straight to it. Read-only, like everything else.</li>
<li><b>Step 6 shown</b> (and since 9 Dec afternoon created - next item): a matched invoice carries the Sage X3 purchase invoice it would make, on hold - supplier, the supplier's invoice number and date, currency, totals and each line against its receipt line - for Finance to check. </li>
<li><b>Step 6 - the portal creates the Sage X3 purchase invoice</b> (9 Dec, James: "when we go live.. this will be through the portal.. we auto create"): on a Matched invoice, <b>Create in Sage X3</b> sends one <code>x3Purchasing.purchaseInvoice.create</code> - found, with every input field, in Sage X3's own schema on both environments by <code>x3_load.py create-fields</code> (read-only). Sent: <code>invoiceType</code> (worked out from Sage X3: of its <code>x3PurchasingData.purchaseInvoiceType</code> types, those of category exactly "invoice" and not the go-live load's "Migrated AP ..." types - in SDI Mig that is INV, Invoice (9 Dec: MINV, Migrated AP Open Invoice, is what the 2,187 loaded open items use, so "most used" alone would have picked it); of those the one Sage X3's own invoices use most, else the only one; can be changed on the screen, who and when kept), <code>site</code> (S01A, as the PO load), <code>billBySupplier</code>, <code>supplierSourceDocument</code> (their invoice number), <code>sourceDocumentDate</code>, <code>currency</code>, <code>totalAmountExcludingTax</code> / <code>IncludingTax</code>, and per line <code>purchaseReceipt</code>, <code>purchaseReceiptLine</code> (the receipt line's <code>_id</code>), <code>purchaseOrder</code>, <code>purchaseOrderLine</code>, <code>product</code>, <code>quantityInPurchaseUnitInvoiced</code>, <code>netPrice</code>. No status is sent, so Sage X3 makes it not posted; Finance posts it in Sage X3. Through Estimate &rarr; Sage X3's write route (<code>x3_load.send_create</code>: the training site and the two test endpoints only, create only - Sage X3 offers no update for purchase invoices - no retry). In SDI Mig and We are SDI. Refused unless: a name, the invoice number typed again, the invoice type chosen, Matched now with every line against a real receipt (never a test-mode match), and not created before. Every attempt goes on <code>created_log.jsonl</code> with what was sent and Sage X3's answer; a created invoice shows <b>Created in Sage X3</b> with its number (<code>created.json</code>).</li>
<li><b>Access and Sage X3 at go-live:</b> the load moved only what was still to receive on each open PO line, so deliveries booked in on Access before 4 January have no Sage X3 receipt - their invoices are matched to a <b>final copy of Access</b> instead (23 Dec, James: "build Access matching"; <code>x3_invoice_match.py access-final</code>, read-only on Access, run once when Access stops, kept in <code>access\\final</code> and never overwritten). It holds the order lines of the last 18 months plus every older one still awaiting invoice, their deliveries, and 24 months of the purchase ledger. From go-live each invoice is matched to Sage X3 first, then to that copy, and the delivery note decides (or only one can be right); if it could be either, or covers both, it's a Check. The copy never moves, so the screen counts what each invoice takes from a delivery and a second invoice for the same goods stops, naming the first. An invoice already in Access's ledger is stopped and marked Done. A match there has its own status (<i>Matched - in Access</i>) and can't be created in Sage X3: Finance enters it by hand against the received-not-invoiced accrual, from the lines the screen lists. Before go-live the same thing runs on a trial copy (<code>access-final --trial --as-at</code>), switched on for one environment, and <code>pinv_selftest.py --trial</code> scores it against what Finance keyed since. Loading them as receipts would count their stock twice (the stock load already has it), so the data mapping isn't changed for this. Invoices already entered in Access come across as supplier-ledger open items, so a resent copy shows "already in Sage X3". From go-live everything is booked in on Sage X3 and matched here. From the load files (<code>vw_POH_V2</code>, <code>build_mapped_guides.py</code>): Access PO lines carry a unit price and no line discount, so gross = net on the migrated PO lines; Access holds real VAT numbers for only 78 of 1,259 suppliers (about 427 GB numbers are made up, for Finance to replace), so the supplier mostly comes from the PO.</li>
<li><b>The legacy-number register</b> (<code>legacy_numbers.py</code>): Sage X3 gave every migrated order a new number, but suppliers keep quoting the Access PO number. The register pairs each Access order with the order the load made from it - supplier or customer, order date, number of lines and quantity, strictest first - built straight after each load into an environment from that load's own files (<code>legacy_numbers_mig.csv</code> / <code>_uat.csv</code>). It pairs order numbers only, not stock. Lines the load held back are left out first (from the load files' Held back tabs), and orders held back whole are listed as never in Sage X3; where one Access order looks like more than one Sage X3 order it is left unpaired, never guessed. On a clean simulated load of the 3 Dec POs it paired 231 of the 242 loaded (95%); on SDI Mig, which also holds other loads, fewer (177 of 262 before the held-back fix). The screen uses an entry only where that PO is in the environment with the same supplier.</li>
<li><b>The pre-go-live test switch</b> (9 Dec, James: "yes, build the test switch"): before go-live, goods are still booked in on Access, and the migrated PO lines carry only what was left to receive, with 0 received in Sage X3 - so a PO the screen finds can never pass "invoiced &le; received", and nothing could show Matched. The switch, per environment and set on the screen (who and when kept in <code>settings.json</code>, every change logged in <code>settings_log.jsonl</code>), compares the invoiced quantity with the PO line's quantity instead. While it is on: an amber banner over the results, the Quantity check in Settings and checks says TEST MODE, a match shows as <b>Matched &middot; TEST</b>, the check is labelled "Ordered (TEST)" with the quantity received beside it, and the Excel download says which quantity was checked against. <b>It stops working by itself on 4 January 2027</b> (go-live; <code>PINV_TEST_UNTIL</code>) even if left on, and can't be switched on after that - so a test result can never be taken for a real match.</li>
<li><b>The Access test switch</b> (15 Dec, James: "another test switch ... matching with the access supply exported files ... until we get the new mapping file"): Sage X3 numbers every migrated PO afresh and the load carries no Access number, so most invoices can't be led to their Sage X3 PO yet. With this switch on for an environment, the matcher takes <b>Access's own PO lines</b> instead of Sage X3's: <code>x3_invoice_match.py access-export</code> reads <code>ASC_POR_TBL</code> (last 18 months; supplier through <code>migration.XREF_SAGE_BPS</code>) read-only through the portal's own connection into <code>access\access_po_lines.csv</code> in the work folder - on switching on, then kept within 5 minutes while it's on (15 Dec, James: hourly "need to be a LOT more often"): the screen starts a refresh in the background when it's looked at and the export is over <code>ACCESS_MAX_AGE</code> (300 s, <code>PINV_ACCESS_MAX_AGE</code>) old, the background reader refreshes on each 15-minute run, and <b>Refresh from Access now</b> (<code>POST pinv/access_refresh</code>) reads it at once. One export at a time (<code>access\\_exporting</code> lock, taken over after 10 minutes); a failure is kept in <code>export_error.json</code> and shown on the tile. Its deliveries come from <code>ASC_DVY_TBL</code> (the RS rows - each goods-in booking with the supplier's delivery note; RE is its mirror, RSV/REV reversal pairs) into <code>access_deliveries.csv</code>, so the match is delivery by delivery, as against Sage X3's receipts; without them, the PO line's delivered less rejected. Awaiting invoice is what Access hasn't invoiced (DVY_QTY_INVOICED off), as Sage X3's receipts will be; for an invoice Finance has already keyed in Access (found in its purchase ledger) its own share is counted back - the delivery it names, else the newest - since Access already counts that invoice. Every such match is TEST and can't be created in Sage X3.</li>
<li><b>Results:</b> Matched (every check passed - what Capture would process), Check (the PO found, something differs - every reason listed), No PO, Not read (not an invoice, or couldn't be read); the PDF beside what was read; Excel (CSV).</li>
<li><b>The control panel</b> (16 Dec, James: "a control panel within the screen to show what is being worked on ... and what is next"): the top of the screen shows the five steps - saved by Finance, reading (the background reader's state from <code>auto_status.json</code>), matched (worked out on every look), Finance's to-do list (<code>marks.json</code>), created in Sage X3 - with every count a filter; <b>Next to read</b> (the reader keeps the next few unread PDFs, newest saved first, in <code>auto_status.json</code> as <code>queue</code>, from the folder index without opening a PDF) and <b>Just read</b> (the last six readings by <code>read_at</code>). The page asks for <code>/pinv/info</code> every 30 seconds. The settings and reading by hand sit in two drawers, closed until needed.</li>
<li><b>Working through the list:</b> each invoice has a work status - To do, Query or Done - and a note, set one at a time or on every ticked invoice. It is kept on the server (<code>marks.json</code>), shared by everyone who opens the screen, with who and when (a name asked once on each PC), and every change goes on a log (<code>marks_log.jsonl</code>). It never changes the match or anything in Sage X3. The list filters on it and the Excel download carries it. Done by itself (15 Dec, James: "Auto mark Done", <code>_auto_work</code>): when nobody has set a status by hand, an invoice created in Sage X3 is Done, and until go-live one already keyed in Access's purchase ledger (the Access export's ledger file, whichever environment or switch) - shown <i>Done · auto</i>. A hand choice, To do included, is kept in <code>marks.json</code> and always wins.</li>
<li><b>Several at once</b> (14 Dec, James): <b>Tick all Matched</b> then <b>Create ticked in Sage X3</b> - one confirm (the number typed), then <code>POST pinv/create_all</code> with up to 25 ids a request; each goes through the same checks and the same single <code>purchaseInvoice.create</code> as one invoice, is logged the same way, and one Sage X3 refuses doesn't stop the rest (the screen lists created and refused, with Sage X3's reason).</li>
<li><b>Matching rules added 15 Dec</b> (the self-test against Finance's Access keying, <code>pinv_selftest.py</code>, which also counts <i>Matched, but not the gross Finance keyed</i> - must be 0): (1) the same PDF saved twice - same supplier, number and total - the first read is the invoice, a later one <i>A copy</i> (<code>_dups</code> now carries when read and the gross); (2) priced in a different unit - <code>_unit_factor</code>: the line's value a whole number of the PO's units at the PO price, the units differing by a clean factor, the quantity then checked in the PO's units and the Sage X3 line written in them; (3) the supplier's own code - taken as the PO line when price and quantity agree and it is the only line at that price or a near-identical code, never when it is another SDI product (<code>_prod_norm</code>); pairings learned when such an invoice is created (<code>supplier_codes.json</code> in the work folder, <code>_learn_codes</code>); (4) on a one-line PO, lines with no code or unit price added up and checked by value against what's awaiting invoice; (5) a PDF holding more than one invoice - Claude lists the others (<code>other_invoice_numbers</code>) - is a Check, never matched as one (invoice 8144: two invoices, only the first read); a copy page of the same invoice is only noted. Euro and dollar invoices' gross isn't compared with Access's ledger, which keeps pounds. Carriage is unchanged (Finance's rule to come). (6) Round 3 (the self-test's lines file, <code>pinv_selftest.py --explain</code>: each unmatched invoice beside its PO lines): lines paired by value when the numbers leave one answer - a discount taken in the line's value (its net price each, <code>p_eff</code>), packs (3 x 5 litres = 15), a charge with only a value against the PO line of that value or a whole number of its units, sizes on their own lines that add up to exactly one PO line, one line split across the only set of PO lines it adds up to (<code>_split</code>, several Sage X3 lines), a line priced in parts, the one line left on each side with the same quantity, carriage in the net total but not read as a line, a misread net total (lines + VAT = gross); SDI's drawing number accepted when the supplier's code is the PO part or the part's description names it (Access's part descriptions now come with the export); a price below the PO's taken with a note only when the line is certainly that PO line (<code>PINV_LOWER_PRICE=check</code> turns it off). Tested by <code>test_pinv_rules_r3.py</code>, each case from a real invoice with made-up names.</li>
<li><b>The morning email</b> (14 Dec): <code>pinv_morning_email.py send --pull</code>, a scheduled task on weekdays at 07:50, reads Sage X3's PO lines, suppliers, receipts and invoices (x3_api pull), builds the screen's own list (<code>get_list</code>) and sends Farhana and Debbie (recipients.txt) ready to create, to check, no PO, created since the last email (created_log.jsonl) and PDFs not read yet - through SDI Intelligence's Microsoft Graph sender, as the Tracker email. Read-only.</li>
<li><b>The background reader (Finance switch it on or off on the screen, 14 Dec):</b> <code>x3_invoice_match.py auto</code>, run by a scheduled task every 15 minutes; until the task exists nothing happens. The Auto-read tile's switch writes or removes <code>_auto_off</code> in the work folder (who and when in <code>settings_log.jsonl</code>), which every run checks first. Each run (second diagram below) reads the newest unread PDFs of the last 14 days, up to 10 a run and 150 a day, one at a time; it stops if Claude's key is refused or three in a row fail, and leaves a PDF Claude failed on twice. It only reads and keeps the reading: the match is worked out when someone opens the screen, so a run never loads Sage X3's data. A <code>_auto_off</code> file in the work folder pauses it at once; the Auto-read box in Settings and checks says whether it is on, paused, stopped or capped, and when it last ran. <code>--dry-run</code> says what it would read, calling Claude for nothing.</li>
<li><b>Tested:</b> <code>test_x3_invoice_match.py</code> (beside the module) runs 198 checks on made-up invoices with a stand-in for Claude - every matching rule (price within and over the tolerance, more than received, 0 received, carriage, zero-value lines, totals, VAT, credit notes, no PO, statements, another supplier's VAT number, currency, lines in another order, a PO number printed with spaces, a partly read document, a part on no PO line even at a PO line's price, duplicates), the register (an Access number found; one whose PO has another supplier refused), the environments never mixing, the test switch (per environment, refused without a name, stopping at go-live), the work status and the background reader - and (9 Dec) the receipts: a line matched to the delivery awaiting invoice with its delivery note, more than awaiting (part already invoiced), an invoice for a delivery already invoiced (by its delivery note), a receipt without a delivery note, no receipt yet, the net price after a discount, an invoice printing gross less discount, the gross price with no discount taken, the supplier's number already in Sage X3, the step 6 invoice it would make, and the test switch beside real receipts - and step 6 with a stand-in for Sage X3: exactly what is sent, each refusal (wrong environment, no name, no invoice type, a type Sage X3 doesn't have, the number not typed, a Check, a test-mode match, twice), Sage X3 refusing, and the log. No key, no network, nothing in Sage X3 touched; it ends "ALL PASS". The check for a part at the same price was added because this test found the gap.</li>
<li><b>Memory</b> (measured here on test data; to check on the server): the reader is a short-lived process of about 91 MB while it runs - 69 MB of that is the Anthropic package, a 1.5 MB PDF adds about 7 MB - and nothing between runs. It is small because the analysis happens at Anthropic, not on SDI-APP01. In the portal, the match keeps about 25 MB per environment (measured on a real 20,130-product file with 8,000 PO lines and 2,000 suppliers; a 46 MB peak while it's built), only while that environment's screen is in use.</li>
<li><b>What is kept</b> in the work folder <code>C:\\ProgramData\\SDI\\LiveOrders\\PurchaseInvoices</code> (never in git or email): <code>uploads</code> (PDFs dropped on the screen), <code>reads</code> (one reading per PDF, <code>&lt;sha1&gt;.json</code> - the SHA-1 of the PDF's bytes: the screen and the reader skip any PDF whose reading exists, whatever it's called or wherever it's saved; <b>Read again</b> overwrites it. The reader walks the whole PL Invoices tree - year and month folders - for PDFs saved in the last 14 days), <code>usage.json</code> (tokens and seconds so far), <code>marks.json</code> and <code>marks_log.jsonl</code> (the work status), <code>settings.json</code> and <code>settings_log.jsonl</code> (the test switch), and for the reader <code>auto_status.json</code>, <code>auto_state.json</code>, <code>auto.log</code>, <code>_auto_off</code>.</li>
<li><b>Not yet:</b> posting (7-8) stays with Finance in Sage X3. Credit notes are listed, not matched.</li>
</ol>
<h3 id="purchase-invoices-matched">Exactly what is matched - and where each piece lives</h3>
<div class="tw pi-w"><table><tr><th>What</th><th>Paper or system</th><th>Where it lives</th><th>How the screen gets it</th><th>Fields used</th></tr>
<tr><td>The supplier's invoice</td><td>A PDF (emailed; sometimes a scan of paper)</td><td><code>\\\\sdi-dc01\\shareddata$\\Shared\\Finance\\Purchase Ledger\\PL Invoices</code> (or its copy on the server), or uploaded</td><td>Claude reads it once; kept as <code>reads\\&lt;sha1&gt;.json</code> in the work folder</td><td>supplier name, VAT number, invoice number and date, PO numbers, delivery note numbers, currency, net, VAT, gross; per line SDI part code, supplier code, description, quantity, unit price, net</td></tr>
<tr><td>The purchase order</td><td>System</td><td>Sage X3, the environment chosen</td><td>Read-only pull (<code>x3Purchasing.purchaseOrderLine</code>) into <code>X3_exports[_UAT]\\&lt;day&gt;\\po_lines.json</code>; kept current by the 5-minute top-up</td><td><code>purchaseOrder.id</code>, <code>lineNumber</code>, <code>orderFromSupplier</code>, <code>product.code</code>, description, <code>purchaseUnit</code>, <code>quantityInPurchaseUnitOrdered</code> / <code>Received</code> / <code>Invoiced</code>, <code>netPrice</code>, <code>grossPrice</code>, <code>currency</code>, <code>isClosed</code>, <code>_id</code></td></tr>
<tr><td>The delivery (each receipt)</td><td>System, from the supplier's paper delivery note</td><td>Sage X3 purchase receipts - one per delivery Goods In books in</td><td><code>x3Purchasing.purchaseReceiptLine</code> &rarr; <code>po_receipt_lines.json</code>, <code>purchaseReceipt</code> &rarr; <code>po_receipts.json</code>: in full once a day by the screen, kept current by the top-up</td><td>receipt line: <code>purchaseReceipt.id</code>, <code>lineNumber</code>, <code>receiptDate</code>, <code>purchaseOrder.id</code>, <code>purchaseOrderLine._id</code>, <code>product.code</code>, <code>quantityInPurchaseUnitReceived</code> / <code>Returned</code> / <code>Rejected</code> / <code>Invoiced</code>, <code>netPrice</code>; receipt: <code>supplierPackingSlip</code> (the supplier's delivery note), <code>receiptDate</code></td></tr>
<tr><td>Invoices already in Sage X3</td><td>System</td><td>Sage X3 purchase invoices and supplier-ledger invoices</td><td><code>purchase_invoices.json</code>, <code>supplier_invoices.json</code>, as the receipts</td><td><code>billBySupplier._id</code>, <code>supplierSourceDocument</code> (the supplier's invoice number), <code>id</code>, <code>status</code></td></tr>
<tr><td>The supplier</td><td>System</td><td>Sage X3 (<code>x3MasterData.supplier</code>)</td><td><code>suppliers.json</code>, kept current by the top-up</td><td><code>_id</code>, <code>companyName1</code>, <code>shortCompanyName</code>, <code>europeanUnionVatNumber</code>, <code>vatNumber</code></td></tr>
<tr><td>The product</td><td>System</td><td>Sage X3 (<code>x3MasterData.product</code>)</td><td><code>products.json</code></td><td><code>localizedDescription1-3</code> - to pair lines by their words</td></tr>
<tr><td>Access PO number &rarr; Sage X3 PO</td><td>A file on the server</td><td><code>C:\\ProgramData\\SDI\\legacy_numbers\\legacy_numbers_&lt;env&gt;.csv</code></td><td>Read when the screen looks</td><td>Kind PO, Access number, X3 number, Account (used only if that PO is in the environment with that supplier)</td></tr>
<tr><td>The supplier's delivery note</td><td>Paper, with the goods; its number on the invoice too</td><td>Typed by Goods In on the Sage X3 receipt (<code>supplierPackingSlip</code>)</td><td>Read off the invoice by Claude; the receipt's from <code>po_receipts.json</code></td><td>Picks the delivery an invoice is for; a difference is shown, not blocking</td></tr>
</table></div>
<ul class="pi-w">
<li><b>Compared:</b> the PO number (directly, or via the register); the supplier (VAT number, else name) against the PO's; each invoice line to one PO line (SDI part code, description words, unit price - a differing SDI part code is flagged even at the same price); the unit price against <code>netPrice</code> (tolerance <code>PINV_PRICE_TOL</code>); the quantity against the receipts' quantity awaiting invoice (received &minus; returned &minus; rejected &minus; invoiced; rejected taken off too, the cautious side); the delivery note; the currency; the invoice's own sums and VAT; already in Sage X3 (supplier + <code>supplierSourceDocument</code>); read twice here (supplier + invoice number).</li>
<li><b>Before go-live</b> the POs in SDI Mig and We are SDI carry only what was still to come, with no receipts, and booking in happens in Access - so testing either books a few deliveries in SDI Mig as Sage X3 receipts (the whole process, as from 4 January) or uses the test switch. Goods booked in on Access before 4 January but invoiced after have no receipt in Sage X3: Finance's accrual covers them.</li>
</ul>
<h3 id="purchase-invoices-built-with">What it's built with</h3>
<p>One library that isn't part of Python: <b><code>anthropic</code></b>, Anthropic's official Python package. It is used in one function (<code>claude_read</code>), to send the PDF to Claude and receive the filled-in fields - <b>all of the analysis of the document happens on that call, at Anthropic</b>. Everything else is Python's own standard library or SDI's code.</p>
<div class="tw pi-w"><table><tr><th>Library</th><th>What kind</th><th>What it's used for</th></tr>
<tr><td><code>anthropic</code></td><td>the only one to install (in the portal's Python)</td><td>sends the PDF to Claude and receives the filled-in fields (<code>claude_read</code>); its errors become plain messages ("the key was refused", "Claude is busy")</td></tr>
<tr><td><code>base64</code></td><td>Python standard library</td><td>encodes the PDF for that request</td></tr>
<tr><td><code>hashlib</code></td><td>Python standard library</td><td>the SHA-1 fingerprint of each PDF, so it is read only once and a duplicate is spotted</td></tr>
<tr><td><code>json</code>, <code>csv</code>, <code>io</code></td><td>Python standard library</td><td>the readings, the work status, the settings and the Excel (CSV) download</td></tr>
<tr><td><code>re</code></td><td>Python standard library</td><td>the small tidy-ups before comparing: spaces and punctuation out of PO and VAT numbers, names split into words, the carriage / delivery / freight word list</td></tr>
<tr><td><code>os</code>, <code>pathlib</code>, <code>datetime</code>, <code>time</code>, <code>threading</code></td><td>Python standard library</td><td>files and folders, dates, and a lock so two saves can't clash</td></tr>
<tr><td><code>argparse</code></td><td>Python standard library</td><td>the command line: <code>read</code>, <code>match</code> and <code>auto</code> (the background reader, with <code>--dry-run</code>)</td></tr>
<tr><td><code>prototype_orders</code>, <code>x3_api</code>, <code>x3_live</code></td><td>SDI's own code (this repository)</td><td>find each environment's newest Sage X3 pull and read its rows - the screen itself makes no call to Sage X3</td></tr>
<tr><td>FastAPI, Starlette</td><td>the portal's web framework (already installed)</td><td>the <code>/api/live-orders/pinv/...</code> routes; a reading runs in a worker thread, so the rest of the portal carries on</td></tr>
<tr><td>the page</td><td>plain HTML and JavaScript</td><td>no external libraries and nothing loaded from the internet; the PDF is shown by the browser's own viewer</td></tr>
</table></div>
<ul class="pi-w">
<li><b>Not used:</b> no OCR library (such as Tesseract), no PDF-reading library (such as PyPDF or pdfplumber), no machine-learning library and no template engine. The server never looks inside the PDF itself - it fingerprints the bytes and sends them - which is part of why it needs so little memory.</li>
<li><b>Only in testing, never on the server:</b> Playwright (browser tests and the guide's screenshots) and <code>pdftotext</code> (a stand-in reader used instead of Claude in tests, so testing costs nothing).</li>
<li><code>openpyxl</code> appears in <code>prototype_orders</code>, but only inside the Prototype Orders workbook function, which this screen never calls.</li>
</ul>
<h3>The background reader, step by step</h3>
""" + PI2 + """
<!-- /purchase-invoices -->
""")
PART_RR = ("<tr><td>Regional Revenue Generation</td><td>Reads Sage X3's newest pull (read-only): sales invoices and lines, "
           "products, suppliers and their countries, purchase order lines; gives every invoice line one source (in-house, "
           "China, Poland, sub-con UK, design work, other overseas) with the reason; keeps Finance's product tags"
           "</td><td>SDI-APP01</td></tr>")
PART_XS = ("<tr><td>SDI Sage X3 Search</td><td>Reads Sage X3's newest pull (read-only): a parts list searchable column by "
           "column, any part's BOM through every level, where used and route, every purchase and sales order line, every "
           "customer invoice and credit note line (customer, order, part, product group), and "
           "product groups (Sage X3's product statistical groups: stock, usage, works orders, POs) - per environment, "
           "never mixed</td><td>SDI-APP01</td></tr>")
PART = ("<tr><td>Prototype Orders builder</td><td>Reads Sage X3's newest pull (read-only): the open order lines that carry a "
        "project, with their stock, works orders and X3's shortages, purchase orders, and each project's invoices and "
        "deliveries; red / amber / green with the reasons; the workbook</td><td>SDI-APP01</td></tr>")


# ---------------------------------------------------------------- 9 Dec: Commercial Invoices and the Tracker (James: "yes, add
# sections for Commercial Invoices and Tracker. need all done") - from commercial_invoice_routes.py, commercial_invoice.py,
# ci_store.py, tracker_routes.py, tracker_export.py and build_tracker.py, read on 9 Dec.
CI = diagram("ci", "Commercial Invoices, from pick notes to the PDF on K:, step by step",
    [("Logistics", "the screen (browser)"), ("SDI Intelligence portal", "server SDI-APP01"),
     ("Files", "server copy · K:\\Logistics share"), ("Sage X3", "We are SDI, read-only")],
    [("msg", 0, 1, "user", "Pick notes, one by one\nor as ranges (40015360-65)"),
     ("msg", 1, 3, "read", "Pull the pick tickets and their lines,\ndeliveries and delivery addresses\n(fresh at every Find)"),
     ("msg", 1, 2, "file", "Read products, customers, SO lines\nand routes from the newest pull;\nthis customer's last EORI, shipped\nby, Incoterms (private settings)"),
     ("note", 1, "user", "Lay the invoice out as Access does:\nparts, commodity code, weights +\npallets, values, materials (M / J / A)"),
     ("msg", 1, 0, "user", "The invoice to check and fill in\n(the same layout as the PDF)"),
     ("msg", 0, 1, "user", "Make it"),
     ("msg", 1, 2, "file", "Keep it twice: the server's copy (data,\nExcel, page, PDF) and K: (PDF, Excel,\ndata, the running list)"),
     ("msg", 1, 0, "user", "PDF and Excel; past invoices\nsearched from the server's copy")])

CI_SECTION = ("<!-- commercial-invoices -->\n<h2 id=\"commercial-invoices\">How Commercial Invoices works</h2>\n"
              '<p class="muted">One commercial invoice for several sales orders or pick notes on one shipment (30 Nov - 2 Dec, REP-27 / SCRUM-366). '
              "Numbers follow the order things happen; read down the page.</p>\n" + KEY_READ + "\n" + CI + """
<ol class="flow bw">
<li><b>Why:</b> Access SupplyChain's commercial invoice takes one pick note at a time. Marc (30 Nov): "one commercial invoice for multiple shipments rather than one commercial invoice / one shipment". This screen takes any number - typed one by one or as ranges - and lays out the same invoice on Sage X3's data.</li>
<li><b>The lines:</b> Sage X3's pick tickets and their lines (product, quantity, and the sales order line each was picked for), pulled fresh, read-only, at every Find from We are SDI (<code>CI_X3_ENV</code>). Price, currency and the customer's PO come from the sales order lines; the weight and commodity code from the product (where Sage X3 holds no commodity code, Access's, from the customs register <code>C:\ProgramData\SDI\customs\product_customs.csv</code>); the country of origin from that register; the materials (Metal / Joinery / Acrylic) from the route's work centres; the name, EORI and VAT number from the customer; the delivery and invoice addresses and Incoterms from the deliveries and the customer's addresses. Field names were taken from Sage X3's own data, none guessed. <b>Country of origin isn't on the product in Sage X3</b> (SCRUM-374): it shows as missing for Logistics to type.</li>
<li><b>The invoice:</b> the same rules as Access's (studied once, read-only; the queries are kept in <code>access_reference/</code> as the record): header (invoice number, collection date, customer, pallets, raised by and the signature, gross weight, shipped by, addresses, Incoterms, reason for sale, EORI), lines (customer PO, part and description, SO, commodity and CPC codes, country of origin, quantity, weights, values) and the customs statement. Gross weight = the lines' weight + pallets x the pallet weight.</li>
<li><b>Remembered per customer:</b> the last EORI, shipped by, Incoterms, reason for sale and statement used, in a private settings file on the server (<code>C:\\ProgramData\\SDI\\commercial_invoice.json</code>, not in git), so the next invoice for that customer starts with them.</li>
<li><b>Kept twice:</b> the server's copy (the data, Excel, the printable page and the PDF) - the past-invoices search reads this, so it works even if K: is down - and the team's copy on <code>\\\\sdi-dc01\\shareddata$\\Shared\\Logistics\\Commercial Invoices</code> (K:; always reached by the network path, as a service doesn't see mapped drives): PDF, Excel, data and a running list of every invoice. Everything made before go-live goes in <code>Test\\</code>; real invoices by year. If K: can't be reached the invoice is still made, the page says so, and the next one copies across anything missing.</li>
<li><b>The PDF:</b> made on the server by Microsoft Edge in headless mode from the very layout the page previews (one layout for screen, PDF and print), with its own throwaway profile; only that Edge process is ever stopped. If Edge isn't there, the printable page goes to K: instead and the browser's Print still works.</li>
<li><b>Never:</b> nothing is written to Sage X3, and Access SupplyChain is neither read nor written.</li>
</ol>
<!-- /commercial-invoices -->
""")

TR = diagram("tr", "The Tracker, from Jira to the page and back, step by step",
    [("People", "SDI · Acuity · James"), ("SDI Intelligence portal", "server SDI-APP01"),
     ("Files", "items · edits · changes")],
    [("note", 2, "file", "build_tracker.py (James): a Jira\nexport -> tracker_items.json,\ncustomer names out; it reaches\nthe server with the repo copy"),
     ("msg", 0, 1, "user", "Open the Tracker"),
     ("msg", 1, 2, "file", "Read the items, with what people\nhave typed on top (edits.json)"),
     ("msg", 0, 1, "user", "Change a status, priority, owner,\nnext action, answer or note; or add\nan item that isn't in Jira yet"),
     ("msg", 1, 2, "file", "Keep it with who and when; every\nchange also on changes.jsonl"),
     ("msg", 1, 0, "user", "Export: Excel or a web\npage (Acuity's copy leaves\nout finance-only items)"),
     ("msg", 0, 1, "user", "Import Acuity's edited\ncopy: each change shown;\ntake in the ones chosen"),
     ("msg", 1, 0, "user", "Download changes - James brings\nthem back into Jira")])

TR_SECTION = ("<!-- tracker -->\n<h2 id=\"tracker\">How the Tracker works</h2>\n"
              '<p class="muted">The programme tracker (30 Nov, PM-01 / SCRUM-363): every Jira and reporting item in one list that SDI and Acuity can '
              "update and export. Numbers follow the order things happen; read down the page.</p>\n" + KEY_READ + "\n" + TR + """
<ol class="flow bw">
<li><b>Why:</b> James (30 Nov): "track all these jira / reporting items which are also easily exportable for Marc to track and update and send back to us any changes".</li>
<li><b>The items:</b> <code>build_tracker.py</code> turns a Jira export (and the Sage questions sheet) into <code>sagex3/tracker/tracker_items.json</code>. Customer names are taken out of titles by a private list of replacements - without that list the build stops, so a title is never written unscrubbed. The file reaches the server with the repo copy; the page never calls Jira.</li>
<li><b>What people type</b> (status, priority, owner, next action, answer, notes, and new items) is kept on the server in <code>edits.json</code> - the newest per item and field, with who and when (a name asked once on each PC) - and every change is added to <code>changes.jsonl</code>. The list is shown with the edits on top.</li>
<li><b>Exports:</b> a presentable Excel workbook (Summary, Tracker, Reports, Read me; colours by status, drop-down lists for Status and Priority; its yellow columns are the ones to edit) and a self-contained web page that prints on A4 landscape. Acuity's copy leaves out the finance-only items.</li>
<li><b>Coming back:</b> Import reads an edited copy (in memory, never saved as a file), lists every change it holds against what the page has, and takes in only the ones ticked - with a one-off token, so only the copy that was reviewed can be taken in. Download changes gives James the list to bring back into Jira.</li>
<li><b>Listen and phones (14 Dec):</b> 🔊 Listen reads out the last two working days in the browser's own voice (Web Speech; the most natural voice the device has; a word list fixes pronunciation). The 9am / 5pm email carries the same briefing as an MP3, made on the server by a natural voice that runs there (Piper, offline) or Windows' speech, and served at <code>/api/tracker/briefing</code>. On the portal's outside address (App Proxy) a person signed in with Microsoft is let in (<code>auth.py</code>); app.py's outside allow-list includes <code>/api/tracker</code>, and the Tracker is on the SDI Apps screen. The email's links go there, so they open on a phone anywhere.</li>
<li><b>Never:</b> the Tracker doesn't touch Jira, Access or Sage X3.</li>
</ol>
<!-- /tracker -->
""")
PART_CI = ("<tr><td>Commercial Invoices</td><td>Reads Sage X3's pick tickets (read-only, fresh at every Find) with the newest pull's "
           "products, customers, sales order lines and routes; lays out one commercial invoice for several pick notes; keeps it on "
           "the server and on K:\\Logistics (PDF by Microsoft Edge, Excel, data, running list)</td><td>SDI-APP01</td></tr>")
PART_TR = ("<tr><td>Tracker</td><td>The programme's Jira and reporting items (built from a Jira export, customer names taken "
           "out), with what SDI and Acuity type on top; Excel and web exports; an edited copy imported back</td><td>SDI-APP01</td></tr>")
PART_PI = ("<tr><td>SDI Purchase Stock Invoice Match</td><td>Supplier invoice PDFs read by Claude (Anthropic, through the API), "
           "matched by SDI's code to Sage X3's purchase orders and receipts, and the matched ones created in Sage X3 as purchase "
           "invoices, not posted, through Sage X3's own API (on Finance's click); Finance's work status; a background reader, off "
           "until switched on</td><td>SDI-APP01 · Anthropic · Sage X3</td></tr>")

# 14 Dec (James: "all new pages in SDI Intelligence Sagex3 need a user guide and an architecture button"): the two
# screens added in December. Written from recon.py / cs_page.html / x3_search.py as they stand.
RC_SECTION = ("<!-- reconciliation -->\n<h2 id=\"reconciliation\">How Reconciliation works</h2>\n"
              '<p class="muted">Reconciliation Sage X3 (14 Dec): Access Supply Chain against Sage X3, item by item, read from both '
              "systems when someone presses Reconcile now. Purchase invoices first; sales invoices and stock next.</p>\n"
              """<ol class="flow bw">
<li><b>Why:</b> James (14 Dec): "a new reconciliation screen and start with Purchase Invoice reconciliations across Access Supply Chain and Sagex3" - "2 different data sets that we essentially have to compare ... we don't need to involve acuity at all" - "extracts a latest set of data from both systems and reconciles on demand".</li>
<li><b>Reconcile now</b> (<code>POST /api/live-orders/recon/run</code>) starts a background job; the page follows it (<code>/recon/status</code>) and shows each step.</li>
<li><b>Access, read live:</b> the portal's own database connection (<code>SDI_DB_*</code> in its .env), opened read-only (<code>readonly</code>, <code>ApplicationIntent=ReadOnly</code>, READ UNCOMMITTED as the extract). It reads <code>migration.vw_BISX_V2</code> - the view the supplier load is made from, so each item already carries its Sage X3 supplier code, document number, supplier's invoice number, dates, currency amount and GBP - and the suppliers' names. Saved as a snapshot in <code>C:\\ProgramData\\SDI\\recon\\&lt;env&gt;</code> in the extract's own layout (the last 20 kept), so every result can be traced to what was read.</li>
<li><b>Sage X3, read now:</b> <code>x3_api.py pull supplier_invoices --env &lt;env&gt;</code>, the read-only GraphQL pull every Sage X3 screen uses. Only the migrated invoice types count. If it fails, the comparison uses the last read and says so.</li>
<li><b>Compare</b> (<code>recon.py</code>, with <code>finance_reconciliation.py</code>'s readers): each Access item paired with Sage X3's - supplier and document number, then supplier's invoice and date, then supplier, amount and date, then supplier and amount. Statuses: Matched; Amount differs; Date differs; Not in Sage X3; New in Access since the load (dated after the load's date, read from the migrated items' accounting date); No longer open in Access; In Sage X3 only. The walk adds up from Access's total to Sage X3's.</li>
<li><b>The result</b> is worked out again only when an input changes (cached by file times); the page shows the summary, differences, by supplier and all items, with Excel of what's shown.</li>
<li><b>Never:</b> nothing is written to Access or Sage X3; no files to copy; nothing for Acuity.</li>
</ol>
<!-- /reconciliation -->
""")
CS_SECTION = ("<!-- customer-services -->\n<h2 id=\"customer-services\">How Customer Services works</h2>\n"
              '<p class="muted">Customer Services Sage X3 (10 Dec, Selina Kuddus\'s team - SCRUM-405 / 407 / 409 / 398): the order '
              "book in one place, from the Sage X3 data the portal already reads. Changes nothing in Sage X3.</p>\n"
              """<ol class="flow bw">
<li><b>The order lists</b> (Outstanding orders, Ready to ship, Delivered not invoiced, Order checks) are the Search module's <code>cs</code> list (<code>/api/live-orders/search/data?what=cs</code>, <code>x3_search.cs()</code>): Sage X3's sales order lines, stock, works orders, purchase orders and invoice lines, as the real-time copy and the 5-minute top-up keep them. Free stock (status A, less allocated) is shared out to open lines in required-date order.</li>
<li><b>To invoice from Access</b> (<code>what=dni</code>, <code>x3_search.dni()</code>): the order lines delivered but not invoiced in Access at the cut-over (<code>dni_lines.csv</code>, built by <code>dni_exceptions.py</code> from the extract's SO_DNI grid and Selina's list; each line delivered less invoiced on the Access order line, so reversed despatch notes are already off). Uploaded from the screen (<code>POST /cs/dni-upload</code>, checked first, one file per environment). Each line is ticked off against the chosen environment's Sage X3 invoices dated from the cut-over: on the Sage X3 order made from the Access order (the Access-number register), or raised by hand (same customer and part); each invoice counted once, credit notes back.</li>
<li><b>Searching the lists:</b> every list on the screen has a search box under each heading (15 Dec): text finds anything containing it, <code>=x</code> an exact match, <code>=</code> alone empty cells, <code>!=x</code> leaves x out, number columns <code>&gt;5 &lt;5 =5</code>; worked out in the browser, nothing sent.</li>
<li><b>Book of work:</b> the Tracker's items (<code>/api/tracker/items</code>, the same portal key) for Customer Services - the group, or raised by / with Selina, Sue or Debbie, or a CSQ question - with the latest real note; read in the browser, nothing stored.</li>
<li><b>Part-completed orders</b> (<code>what=partso</code>, <code>part_orders.py</code>, worked out fresh on every ask): orders part done in Access when they moved - only the remainder is in Sage X3 (the migration's open-line rule, <code>vw_SOH_V2</code>). Access is read read-only through the portal's own connection (<code>ASC_COR_TBL</code> lines of every order with a line still open and something already delivered or invoiced; Access's invoices from <code>UDEF_SALES_HISTORY_VIEW_V2</code>) into <code>C:\ProgramData\SDI\part_orders</code>, refreshed in the background when over an hour old. Each Access order finds its Sage X3 order through the legacy-number register, and each line its Sage X3 line by part; the row shows both order numbers, Access's ordered / delivered / invoiced, what moved, Sage X3's delivered / invoiced since, and what's still to deliver and invoice.</li>
<li><b>Pro formas</b> (<code>what=pf</code>, <code>x3_search.pf()</code>, worked out fresh on every ask): an order is a pro forma when its customer reference matches <code>PRO FORMA</code> (any spacing), or someone added it. Its value is Σ gross price × quantity ordered, plus 20% VAT when the customer's tax rule is DOM. Money received is the customer's open receipts in Sage X3 (<code>x3FinanceData.openItem</code>, sign −1, not credit notes), amount less paid, shared across that customer's open pro formas oldest order first, per currency. Delivered and invoiced come from the order lines and Sage X3's invoice lines. Statuses: Invoiced, Released, Paid - release, No value - check the price, Part paid, Awaiting payment.</li>
<li><b>Paid marks and notes</b> (<code>POST /cs/pf-mark</code>, <code>x3_search.pf_mark()</code>): kept by SDI Intelligence in <code>C:\ProgramData\SDI\cs\proforma_&lt;env&gt;.json</code>, each with who and when; every change is also added to <code>proforma_&lt;env&gt;_log.jsonl</code>. Sage X3 is not changed.</li>
<li><b>⟳ Read payments now</b> (<code>POST /cs/pf-read</code>, <code>x3_search.pf_refresh()</code>): runs <code>x3_api.py pull open_items sales_invoices sales_invoice_lines</code> for the environment shown, in the background; the page asks <code>GET /cs/pf-read</code> until it has finished, then reads the list again.</li>
<li><b>Multi-site order</b> (<code>cs_multisite.py</code>, through <code>GET/POST /cs/ms/{what}</code> - one generic pair, read afresh when the file changes, so no restart for later changes): the customer's store list (Excel or CSV; a row per store and product, or a column per product) is read and checked against Sage X3's customers, <code>customerAddress</code> (each store's delivery address), products and order lines (the PO not already used). The checked order is kept under its id in <code>C:\ProgramData\SDI\cs\multisite\plans</code>.</li>
<li><b>The one write - Create the order:</b> <code>x3Sales.salesOrder.create</code> with <code>SalesOrder_Input</code>, through Estimate → Sage X3's write route (<code>x3_load.send_create</code>: create only, test environments only by its guard, no retry), and only where <code>MS_CREATE_ENVS</code> allows (SDI Mig). Header: salesSite / shippingSite S01A, salesOrderType SON, soldToCustomer, customerOrderReference, orderDate, requestedDeliveryDate. A line per store and product: product, quantityInSalesUnitOrdered, <code>shipToCustomerAddress</code> = <code>CUSTOMER|ADDRESS</code> (as Sage X3 keys it on its pick tickets), requestedDeliveryDate, grossPrice when given. Every field name is Sage X3's own (<code>x3_load.py create-fields salesorder</code>, 10 Dec). The person is named and types the PO to confirm; the PO is checked once more just before the write; a list is created once; every attempt goes to <code>created_log.jsonl</code>.</li>
<li><b>⟳ Read Sage X3 now</b> (<code>POST /cs/ms/read</code>): <code>x3_api.py pull customers customer_addresses products so_lines</code> in the background, read-only.</li>
<li><b>Invoice emails</b> (<code>cs_invoice_mail.py</code>, through <code>GET/POST /cs/inv/{what}</code>, read afresh when the file changes): Sage X3's own invoice PDFs, dropped on the tab, kept in <code>C:\\ProgramData\\SDI\\cs\\invoice_mail\\&lt;env&gt;\\inbox</code>, each matched to its Sage X3 invoice (<code>x3Sales.salesInvoice</code>, as last read) by the invoice number in its file name, grouped by bill-to customer. The customer's invoice address(es) are kept here (<code>addresses_&lt;env&gt;.json</code>, with who and when). <b>Send</b>: one email per customer, all their PDFs attached, through Microsoft Graph <code>sendMail</code> from SDI Intelligence's sender with the portal's own app-only token (as the Tracker and morning emails). <b>Test mode</b> unless the server sets <code>INV_MAIL_LIVE=1</code> and <code>INV_MAIL_REPLY_TO</code>: every email goes to the person's own @wearesdi.com address, marked TEST. Every send is logged (<code>all_sends_&lt;env&gt;.jsonl</code>; live ones also <code>sent_&lt;env&gt;.jsonl</code>); sent PDFs move to <code>sent/&lt;date&gt;</code>.</li>
<li><b>Excel that refreshes:</b> <code>/cs/feed.csv</code> with its own read-only token (<code>CS_FEED_TOKEN</code>), the order book only.</li>
<li><b>The morning email</b> (<code>cs_morning_email.py</code>, 7:45 weekdays, scheduled on the server): the same lists, read fresh from Sage X3 (open items included), sent by SDI Intelligence; pro formas paid and ready to release, and those still waiting for payment.</li>
<li><b>Writes:</b> to Sage X3, only the multi-site order create above (SDI Mig). Outward: the invoice emails (test mode until switched on). On SDI-APP01: the list upload, the paid marks and notes, the checked lists and the created-orders log. Nothing is written to Access.</li>
</ol>
<!-- /customer-services -->
""")
FG_SECTION = ("<!-- fgsl -->\n<h2 id=\"fgsl\">How FGSL Stock Lines works</h2>\n"
              '<p class="muted">FGSL Stock Lines Sage X3 (15 Dec, Dave Wright - SCRUM-423): the finished goods SDI buys in and '
              "sells as they are (category FGSL, no BOM) - each open order line's supply, the parts to buy and the open POs. "
              "Changes nothing in Sage X3.</p>\n"
              """<ol class="flow bw">
<li><b>The data</b> is the Search module's <code>fgsl</code> list (<code>/api/live-orders/search/data?what=fgsl</code>, <code>x3_search.fgsl()</code>): Sage X3's products (<code>productCategory</code> FGSL), sales order lines, stock, purchase order lines and suppliers, as the real-time copy and the 5-minute top-up keep them for the environment chosen. Worked out once per data refresh and kept with the Search module's other lists. <b>SDI MRP</b> (<code>what=mrp</code>, <code>x3_search.mrp()</code>, 15 Dec, Dave): one row per need - FGSL from open sales order lines; works order materials from the open works orders' material lines still to issue (required less consumed) - every bought-in material (raw materials, packing and the rest: the same parts as Live Orders' PO Suggestions), leaving out parts with a BOM or route, FGML and PHANT, whose own materials are listed instead (15 Dec 16:52; it had counted RAWML only) - with each part's status A stock then its open PO lines shared out in required-date order (a PO raised for that sales order first); Remaining qty is what's left to order, from the last PO's supplier, order by = required less that part's PO lead time. Every table on the screen has a search box under each heading. Live Orders' PO Suggestions links to it (🧭 SDI MRP), and holds the same FGSL and works order needs one row per part. <b>Watch list</b> (16 Dec, Dave: "troublesome parts being buried in the MRP list"): codes Purchasing type in are kept by the portal, one list for SDI, in <code>&lt;runs&gt;\\po_watch.json</code> (every change in <code>po_watch_log.jsonl</code>; <code>GET/POST /api/live-orders/watch</code>, name required); the page matches each anywhere in a part code, puts those parts at the top of PO Suggestions in yellow whatever the filters, and shows a part's full details in a small window as a code is typed. The Description column carries all three Sage X3 descriptions, and Regenerate now pulls the supplier list once a day, so the last supplier shows by name.</li>
<li><b>Stock first:</b> the part's stock in status A (allocated included - FGSL is never on a works order) is shared out to its open sales order lines (ordered less delivered, line not closed) in required-date order.</li>
<li><b>Then POs:</b> the part's open PO lines (<code>remainingQuantityToReceiveInPurchaseUnit</code> &gt; 0, not closed): a PO line whose <code>salesOrder</code> is that order first, then the others by <code>expectedReceiptDate</code>; a PO raised for another open sales order is kept for it. What's left is <i>Not ordered</i>. Each line: From stock + From POs + Not ordered = Outstanding.</li>
<li><b>Status of a line:</b> In stock; On order - due in time (latest PO used due by the required date); On order - due after required; PO overdue - not arrived (a PO used is past its expected date); Part covered - rest to order; Needed - not ordered.</li>
<li><b>Parts to buy:</b> per part - demand, stock, on PO, overdue on PO, received so far, To order (the lines' Not ordered added up), earliest short date, Order by (that date less the lead time), the last PO line's supplier, PO, date and price, and quantities invoiced in the last 3 and 12 months (Sage X3's invoice lines). Lead time: the middle value of order date → expected date over the part's PO lines, lines over 120 days left out (the load moved past expected dates on).</li>
<li><b>On order (POs):</b> every open PO line on an FGSL part, with received so far, days late, and the order lines it's counted against.</li>
<li><b>Served by</b> <code>/fgsl/page</code> and <code>/fgsl/guide</code> (<code>live_orders_routes.py</code>); the page is plain HTML and JavaScript (<code>fgsl_page.html</code>).</li>
<li><b>Writes:</b> none - not to Sage X3, not to Access, nothing kept on SDI-APP01.</li>
</ol>
<!-- /fgsl -->
""")
PART_FG = ("<tr><td>FGSL Stock Lines</td><td>Sage X3's open order lines on bought-in finished goods, each with its supply "
           "(stock, POs due in, or not ordered); the parts to buy; the open POs</td><td>SDI-APP01</td></tr>")
PART_RC = ("<tr><td>Reconciliation</td><td>Access's open supplier items, read live and read-only, against Sage X3's supplier "
           "invoices, item by item; a snapshot of each Access read kept</td><td>SDI-APP01</td></tr>")
PART_CS = ("<tr><td>Customer Services</td><td>Sage X3's order book for the team; the Access delivered-not-invoiced lines ticked "
           "off against Sage X3's invoices; pro formas against the customer's receipts; multi-site orders created from a store list; the Tracker's Customer Services items</td><td>SDI-APP01</td></tr>")


# ---------------------------------------------------------------- 9 Dec: "What it's built with", one per screen
# James (9 Dec): "add it to every screen's architecture section.. not a copy and paste of This one though.. every case
# will be different". Each table is taken from that screen's own code (its imports, and where and why each is used),
# checked line by line on 9 Dec. Each sits at the end of its section between <!-- built:KEY --> markers, so running
# this again replaces it. The purchase invoice section carries its own (inside PI_SECTION).
def _built(intro, rows, notes=()):
    head = "<tr><th>Library</th><th>What kind</th><th>What it's used for on this screen</th></tr>"
    body = "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td></tr>" for a, b, c in rows)
    nl = ("<ul class=\"bw\">" + "".join(f"<li>{n}</li>" for n in notes) + "</ul>") if notes else ""
    return ('<style>.bw code{white-space:normal;overflow-wrap:anywhere}</style>\n<h3>What it\'s built with</h3>\n'
            f'<p>{intro}</p>\n<div class="tw bw"><table>{head}{body}</table></div>\n{nl}')


STD = "Python standard library"
OWN = "SDI's own code (this repository)"
WEB = "the portal's web framework (already installed)"
X3CONN = ("<code>urllib.request</code>, <code>hmac</code>, <code>hashlib</code>, <code>base64</code>", f"{STD}, inside <code>x3_api.py</code>")

BUILT = [
 ("How Live Orders works", "live-orders", _built(
  "Live Orders has the most code behind it: <b>↻ Regenerate</b> starts a build as its own process, which pulls Sage X3, "
  "reshapes the data into the layout of the Access extract, works out the board and writes the workbook. Three installed "
  "libraries - <code>openpyxl</code> for the workbook, <code>xlrd</code> for looking inside old <code>.xls</code> files, and "
  "<code>anthropic</code> for the Ask the guide box only. The rest is Python's standard library and SDI's code.",
  [("<code>openpyxl</code>", "installed (the Live Orders Python)", "writes the workbook (<code>live_orders_xlsx.py</code>): its sheets, colours, conditional formats, data bars, bar charts and links between sheets; reads last week's sheet so Production's typed columns carry forward (<code>read_carry</code>); reads an <code>.xlsx</code> data file when one is given (<code>x3_source.py</code>)"),
   ("<code>xlrd</code>", "installed", "only for 🔍 preview of an old <code>.xls</code> workbook (<code>xlsx_preview.py</code>, with openpyxl for <code>.xlsx</code>) - a look inside a saved sheet without Excel"),
   ("<code>anthropic</code>", "installed (the portal's Python)", "the Ask the guide box only (<code>guide_ask.py</code>): Claude is given the user guide and the How it works rules - nothing from Sage X3 or the workbooks is sent. Without a key the box shows the best-matching guide sections instead"),
   ("<code>subprocess</code>", STD, "Regenerate starts <code>run_x3.py</code> as its own process, so a long build never holds up the portal; the overnight products / BOMs / routes pull runs <code>x3_api.py</code> the same way"),
   (X3CONN[0], X3CONN[1], "the read-only Sage X3 pull: GraphQL over HTTPS with a short-lived token signed with the connected application's secret (HMAC SHA-256)"),
   ("<code>collections</code>, <code>datetime</code>, <code>re</code>, <code>csv</code>", STD, "the build (<code>build_live_orders.py</code>): each line covered in due-date order by stock, its works order and X3's shortages, then open POs"),
   ("<code>statistics</code>", STD, "PO suggestions (<code>po_suggestions.py</code>): each supplier's median lead time"),
   ("<code>uuid</code>", STD, "the capacity charts (<code>live_orders_capacity.py</code>): an id for each pencilled-in reservation"),
   ("<code>html</code>", STD, "text made safe in the board's HTML (<code>build_live_orders.py</code>)"),
   ("<code>importlib</code>", STD, "the routes load <code>live_orders_capacity.py</code> again when its file changes - no restart"),
   ("<code>run_x3</code>, <code>x3_source</code>, <code>build_live_orders</code>, <code>live_orders_logic</code>, <code>live_orders_xlsx</code>, <code>live_orders_notes</code>, <code>po_suggestions</code>, <code>daily_lists</code>, <code>live_orders_capacity</code>", OWN, "<code>x3_source</code> turns Sage X3's data into the shape of the Access extract, so the same build that was reconciled to Access on 16 Nov runs on it; <code>live_orders_logic</code> is the LOGIC text in the workbook; <code>live_orders_notes</code> merges Production's notes in; <code>common.product_code</code> (the migration kit) writes a part code one way everywhere"),
   ("FastAPI, Starlette", WEB, "the <code>/api/live-orders/</code> routes: Regenerate and its progress, the workbook download, notes, capacity reservations, preview, Ask the guide"),
   ("the page", "plain HTML and JavaScript", "capacity charts drawn as inline SVG by the page's own code; column widths and the environment remembered in the browser; drop a saved board's data file on the page to view it; no outside libraries (the scroll bar above wide tables is the portal's own <code>topscroll.js</code>)")],
  ["<b>Not used by the portal:</b> a database driver. The older stand-alone <code>live_orders_app.py</code> read Access with <code>pyodbc</code>; the portal's Live Orders reads Sage X3 only."])),
 ("How Estimate → X3 works", "estimate-x3", _built(
  "Estimate → X3 reads Estimating's spreadsheets cell by cell, and it is <b>one of the two screens that write to Sage X3</b> (the other: SDI Purchase Stock Invoice Match, which creates purchase invoices) - products, "
  "BOMs and routes, through Sage X3's own import web service. Installed: <code>openpyxl</code>, <code>xlrd</code>, and "
  "<code>anthropic</code> for the Ask the guide box only.",
  [("<code>openpyxl</code>", "installed", "reads the estimate workbook (<code>est_to_x3.py</code>) and writes the run's workbook - what was found and what will load (<code>est_workbook.py</code>, and the migration kit's load-file writer in <code>common.py</code>)"),
   ("<code>xlrd</code>", "installed", "reads an old <code>.xls</code> estimate's saved values cell for cell (<code>est_to_x3.py</code>), and previews <code>.xls</code> files. If xlrd were missing, LibreOffice (<code>soffice</code>) would convert the file instead - not needed on the server"),
   ("<code>anthropic</code>", "installed", "the Ask the guide box only: Claude is given the user guide; no estimate data is sent"),
   ("<code>difflib</code>", STD, "\"did you mean ...?\" - the part codes nearest one that doesn't match (80% alike or more)"),
   ("<code>asyncio</code>, <code>subprocess</code>", STD, "the build (<code>est_run.py</code>), the load (<code>x3_load.py</code>) and previews run as separate processes in a worker thread, so the portal carries on"),
   ("<code>zipfile</code>", STD, "a run's files downloaded as one zip"),
   (X3CONN[0], X3CONN[1], "read-only look-ups in Sage X3 before loading: is the product, BOM or route there already"),
   ("<code>xml.sax.saxutils</code>", f"{STD}, inside <code>x3_soap.py</code>", "builds the SOAP request to Sage X3's import web service (<code>CAdxWebServiceXmlCC</code>) with the load file's text safely escaped - the write path, signed in with a Bearer token"),
   ("<code>getpass</code>", f"{STD}, inside <code>x3_load.py</code>", "command-line set-up only: asks for the import's secret without showing it"),
   ("<code>est_run</code>, <code>est_to_x3</code>, <code>est_workbook</code>, <code>x3_api</code>, <code>x3_load</code>, <code>x3_soap</code>", OWN, "the estimate to Sage X3's products, BOMs and routes; <code>common</code> from the migration kit gives the part-code and Sage X3 text rules and the load-file layout the migration itself uses"),
   ("FastAPI, Starlette", WEB, "the <code>/api/estimate-x3/</code> routes: upload, build, the zip, preview, Load into Sage X3, Ask the guide"),
   ("the page", "plain HTML and JavaScript", "drag-and-drop estimates, downloads; no outside libraries")],
  ["<b>Not used:</b> no OCR and no AI reading the estimate - every value comes from its cell."])),
 ("How Daily Sales works", "daily-sales", _built(
  "Daily Sales rebuilds Finance's daily sales and invoice report from Sage X3's invoices and deliveries, with the Access numbers "
  "beside Sage X3's. Installed: <code>openpyxl</code>, and <code>anthropic</code> for the Ask the guide box only.",
  [("<code>openpyxl</code>", "installed", "reads Finance's spreadsheets - the report's own saved figures to prove the rebuild against (<code>prove</code>), the report lines, forecast, rebates, budget and history (<code>config</code>), the account-manager mapping (<code>labels</code>) - and writes the report workbook with its pivot; the routes read rows back to show them and to download a slice"),
   ("<code>anthropic</code>", "installed", "the Ask the guide box only"),
   ("<code>hashlib</code>, <code>hmac</code>", STD, "the Daily Sales passcode: a PBKDF2-SHA256 hash (<code>DAILY_SALES_PASS_HASH</code> in the .env) compared in constant time, with a lock-out after wrong tries"),
   ("<code>subprocess</code>, <code>asyncio</code>", STD, "the Build pulls invoices and deliveries (<code>x3_api.py pull</code>) and then builds (<code>daily_sales.py x3</code>), as separate processes in a worker thread"),
   ("<code>importlib</code>", STD, "loads <code>x3_source.py</code> (Live Orders' reshaping of Sage X3's data) from its own folder"),
   ("<code>csv</code>, <code>json</code>, <code>datetime</code>, <code>re</code>", STD, "the report's tabs, Finance's inputs (rebates, forecast, budget) and dates"),
   ("<code>daily_sales</code>, <code>x3_api</code>, <code>x3_source</code>, <code>legacy_numbers</code>", OWN, "the report; the pull; <code>legacy_numbers.py</code> puts the Access number beside each Sage X3 number"),
   ("FastAPI, Starlette", WEB, "the <code>/api/daily-sales/</code> routes"),
   ("the page", "plain HTML and JavaScript", "the passcode kept for that tab only; downloads; no outside libraries")],
  ["<b>Not used:</b> a database driver - the report reads Sage X3's pulls."])),
 ("How Prototype Orders works", "prototype-orders", _built(
  "Prototype Orders reads the newest Sage X3 pull that Live Orders already makes. Only the Excel download needs an installed library.",
  [("<code>openpyxl</code>", "installed", "the ⬇ Excel download only (<code>write_xlsx</code>): projects, lines, works orders, POs, invoices and deliveries"),
   ("<code>collections</code>, <code>datetime</code>, <code>re</code>, <code>json</code>", STD, "open order lines grouped by project; red / amber / green and the reasons; dates"),
   ("<code>subprocess</code>", f"{STD}, in the routes", "\"pull\" on the page runs <code>x3_api.py pull</code> (read-only) for the projects' invoice and delivery lines, as its own process"),
   ("<code>prototype_orders</code>, <code>x3_api</code>, <code>x3_live</code>", OWN, "the board; which folder holds each environment's pull and the check that a day's folder holds the right environment; the in-memory copy (off unless switched on)"),
   ("FastAPI, Starlette", WEB, "the <code>/api/live-orders/prototypes</code> routes"),
   ("the page", "plain HTML and JavaScript", "comments with who and when (a name asked once on each PC); the workbook downloaded from the server; no outside libraries")],
  ["Opening it makes no call to Sage X3 - it reads the pull's files."])),
 ("How SDI Sage X3 Search works", "x3-search", _built(
  "SDI Sage X3 Search needs <b>nothing installed</b> beyond the portal itself: Python's standard library and SDI's code. Its downloads are CSV, so no spreadsheet library either.",
  [("<code>collections</code>", STD, "a BOM through every level, where a part is used, its route"),
   ("<code>json</code>, <code>datetime</code>, <code>time</code>, <code>re</code>", STD, "each data set read from the newest pull; dates; the searches"),
   ("<code>x3_search</code>, <code>prototype_orders</code>", OWN, "the lists and the BOM / route explorer; the newest pull, and made or bought from the product's category"),
   ("<code>x3_api</code>", OWN, "<code>read_live</code> / <code>merge_live</code>: what changed in Sage X3 since the last look, swapped into the copy"),
   ("<code>x3_live</code>", OWN, "the in-memory copy and its worker - off unless switched on (<code>X3_LIVE=1</code>)"),
   ("FastAPI, Starlette", WEB, "the <code>/api/live-orders/search/...</code> routes"),
   ("the page", "plain HTML and JavaScript", "CSV downloads built in the browser; with the real-time copy on, it refreshes itself about once a minute, keeping filters, sort and scroll; no outside libraries")])),
 ("How Regional Revenue Generation works", "regional-revenue", _built(
  "Regional Revenue Generation needs <b>nothing installed</b> for the board: its charts and even its Excel file are made by the page itself. Its 2025-26 history comes from Access through a script run on a PC, never by the portal.",
  [("<code>hashlib</code>, <code>hmac</code>", STD, "its own passcode (PBKDF2-SHA256, <code>REVENUE_PASS_HASH</code>), separate from Daily Sales', with its own lock-out"),
   ("<code>collections</code>, <code>csv</code>, <code>json</code>, <code>re</code>, <code>datetime</code>", STD, "every invoice line given one source (in-house, China, Poland, sub-con UK, design work, other overseas) with the reason; the UK / export split; Finance's product tags"),
   ("<code>subprocess</code>", f"{STD}, in the routes", "\"pull\" on the page runs <code>x3_api.py pull</code> (read-only) as its own process"),
   ("<code>regional_revenue</code>, <code>prototype_orders</code>, <code>common</code>", OWN, "the board; made or bought and the newest pull; <code>common.product_code</code> writes the Access history's part codes as Sage X3's; <code>regional_revenue_wo_check.py</code> is a check command"),
   ("PowerShell + .NET <code>SqlClient</code>", "Windows (on a PC)", "<code>regional_revenue_history.ps1</code> runs <code>regional_revenue_history.sql</code> - SELECTs only - on ACCESS-DB01 with the user's own Windows login; <code>regional_revenue_history.py</code> turns the result into <code>access_history.json</code>, copied to the server"),
   ("FastAPI, Starlette", WEB, "the <code>/api/live-orders/revenue/...</code> routes, behind the passcode"),
   ("the page", "plain HTML and JavaScript", "charts drawn as inline SVG by the page's own code; the Excel file written by the page itself (<code>xlsxFile</code>: the workbook's XML parts zipped with the browser's built-in <code>CompressionStream</code>); the passcode kept for that tab only; no outside libraries")])),
 ("How the screens stay current with Sage X3", "x3-topup", _built(
  "Keeping the copies current needs <b>nothing installed</b>: the Sage X3 connection is Python's standard library, and the 5-minute task is Windows' own scheduler.",
  [("<code>urllib.request</code>", STD, "every call to Sage X3: GraphQL at <code>/xtrem/api</code> over HTTPS. The client refuses anything but GET / POST and any GraphQL mutation - read-only by construction"),
   ("<code>hmac</code>, <code>hashlib</code>, <code>base64</code>", STD, "the short-lived token (a JWT) signed with the connected application's secret (HMAC SHA-256), sent as a Bearer token"),
   ("<code>threading</code>", STD, "one token shared safely by the environments' workers (<code>_TOKEN_LOCK</code>); the real-time workers in <code>x3_live.py</code>, one per environment every 30 seconds, when switched on"),
   ("<code>json</code>, <code>csv</code>, <code>datetime</code>, <code>time</code>", STD, "each data set kept as JSON (and CSV); <code>sync_state.json</code>, where each data set got to; the <code>_updateStamp</code> \"changed since\" filter"),
   ("<code>hashlib</code>, <code>types</code>", f"{STD}, inside <code>x3_live.py</code>", "a version for each data set, so a screen knows when to refresh; the worker calls the same <code>sync</code> the scheduled task runs"),
   ("<code>getpass</code>", STD, "command-line set-up only: the connected application's secret, typed without showing"),
   ("Task Scheduler + PowerShell (<code>x3_sync.ps1</code>)", "Windows", "every 5 minutes, one round per environment; skips its rounds while the portal's own worker is running; everything it prints goes to <code>x3_sync_task.log</code>"),
   ("<code>x3_api</code>, <code>x3_live</code>", OWN, "the pull and the top-up (<code>sync</code>); the in-memory copy, its worker and the switches (<code>X3_LIVE</code>, <code>X3_LIVE_OFF</code>, <code>_live_off</code>)")],
  ["Files beside each exports folder: <code>_sync.lock</code> (one round at a time per environment), <code>sync_state.json</code>, <code>sync.log</code>, <code>_live_worker.json</code> (the worker's heartbeat)."])),
 ("How Product groups works", "product-groups", _built(
  "Product groups is a tab of SDI Sage X3 Search, so it needs <b>nothing installed</b> either; its downloads are CSV.",
  [("the pull (<code>x3_api.py</code>, standard library)", OWN, "reads each product's statistical groups (<code>productStatisticalGroups</code>: the five group fields, each value with its description) with the products - read-only"),
   ("<code>collections</code>", STD, "products grouped per value; per group: physical and free stock, open SO lines, open works orders, open PO lines, sold in the last 3 and 12 months, and the customers"),
   ("<code>x3_search.groups</code>", OWN, "the report, the \"What this report needs\" checks, and the EXAMPLE row shown until a group is set (never in a download)"),
   ("the page", "plain HTML and JavaScript", "the Groups tab; CSV downloads built in the browser; no outside libraries")],
  ["The groups are set in Sage X3 itself; this screen only reads them."])),
]


BUILT += [
 ("How Commercial Invoices works", "commercial-invoices", _built(
  "Commercial Invoices has one installed library, <code>openpyxl</code>, for its Excel files. Its PDFs come from <b>Microsoft Edge</b>, already on the server, so no PDF library is needed.",
  [("<code>openpyxl</code>", "installed", "the invoice's Excel copy (<code>commercial_invoice.write_xlsx</code>: header, lines, totals, borders) and the running list of every invoice on K: (<code>ci_store.write_list</code>)"),
   ("Microsoft Edge (<code>msedge.exe</code>)", "Windows, already on the server", "the PDF: Edge in headless mode prints the same HTML layout the page previews; if it isn't there, the printable page goes to K: instead"),
   ("<code>subprocess</code>", STD, "runs Edge for the PDF, and <code>x3_api.py pull</code> for the pick tickets at every Find, each as its own process"),
   ("<code>tempfile</code>, <code>shutil</code>", STD, "Edge's throwaway profile (removed afterwards); the invoice's files copied to K:"),
   ("<code>html</code>", STD, "text made safe in the one layout used for screen, PDF and print (<code>doc_html</code>)"),
   ("<code>importlib</code>", STD, "the routes load <code>commercial_invoice.py</code> from its folder (<code>CI_HOME</code>), which loads <code>ci_store.py</code> and the Sage X3 pull"),
   ("<code>threading</code>", f"{STD}, in the routes", "a lock, so two invoices made at once can't clash"),
   ("<code>json</code>, <code>re</code>, <code>datetime</code>", STD, "pick-note ranges (\"40015360-40015365\"), each invoice's data, the private settings file"),
   ("<code>commercial_invoice</code>, <code>ci_store</code>, <code>x3_api</code>", OWN, "the invoice; where it's kept and the past-invoices search; the read-only pull (pick tickets and their lines, deliveries and their addresses)"),
   ("FastAPI, Starlette", WEB, "the <code>/api/commercial-invoice/</code> routes"),
   ("the page", "plain HTML and JavaScript", "the invoice previewed in the page's own layout; the raised-by name remembered on the PC; the browser's Print as well as the PDF; no outside libraries")],
  ["<b>Not used:</b> no PDF library and no Access - its queries in <code>access_reference/</code> are the record of how today's invoice is built, not something the screen runs."])),
 ("How the Tracker works", "tracker", _built(
  "The Tracker needs one installed library, <code>openpyxl</code>, for its Excel export and import. It makes no outside calls at all - not even to Jira.",
  [("<code>openpyxl</code>", "installed", "the Excel export (<code>tracker_export.report_xlsx</code>: Summary, Tracker, Reports, Read me; colours by status, drop-down lists (data validation), data bars); an edited copy read back on Import; the changes list as Excel"),
   ("<code>secrets</code>", STD, "a one-off token, so \"take these changes in\" applies only to the copy just reviewed"),
   ("<code>io</code>", STD, "the uploaded copy read in memory - never saved as a file"),
   ("<code>threading</code>", STD, "a lock, so two people's saves can't clash"),
   ("<code>html</code>, <code>collections</code>, <code>datetime</code>", STD, "the self-contained web page export (prints on A4 landscape); counts by area and status; dates"),
   ("<code>json</code>, <code>re</code>", STD, "<code>edits.json</code> (newest per item and field) and <code>changes.jsonl</code> (every change)"),
   ("<code>build_tracker.py</code>", f"{OWN}, run off the server", "the item list from a Jira export and the Sage questions sheet, customer names taken out; Python's standard library only"),
   ("FastAPI, Starlette", WEB, "the <code>/api/tracker/</code> routes"),
   ("the page", "plain HTML and JavaScript", "search and filters; your name remembered on the PC; no outside libraries")],
  ["<b>Not used:</b> no connection to Jira, Access or Sage X3."])),
 ("How Reconciliation works", "reconciliation", _built(
  "Reconciliation needs one installed library beyond the web framework: <code>pyodbc</code>, the database driver the portal's own database check (<code>/api/db/ping</code>) uses, for the read-only Access connection. If it isn't installed, Reconcile now says so.",
  [("<code>pyodbc</code>", "installed", "Access read live: <code>migration.vw_BISX_V2</code> and the suppliers' names, read-only (<code>recon.read_access_live</code>)"),
   ("<code>subprocess</code>", STD, "Sage X3 read now: <code>x3_api.py pull supplier_invoices</code>, in its own process"),
   ("<code>threading</code>, <code>time</code>", STD, "Reconcile now runs in the background; its progress is what the page follows"),
   ("<code>json</code>, <code>csv</code>, <code>io</code>, <code>re</code>, <code>collections</code>, <code>datetime</code>", STD, "the last run's state, the Excel (CSV) download, the walk and the counts"),
   ("<code>finance_reconciliation.py</code>, <code>common.py</code>", OWN, "the extract layout's reader, the Sage X3 supplier-invoice reader and the pairing - the same as Finance's reconciliation workbook"),
   ("<code>x3_api.py</code>", OWN, "the Sage X3 read (GraphQL)"),
   ("FastAPI, Starlette", WEB, "the <code>/api/live-orders/recon/</code> routes"),
   ("the page", "plain HTML and JavaScript", "summary, walk, lists, filters, Excel; no outside libraries")],
  ["<b>Not used:</b> nothing written to Access or Sage X3; no files to copy; Acuity not involved."])),
 ("How FGSL Stock Lines works", "fgsl", _built(
  "FGSL Stock Lines needs nothing installed beyond what SDI Sage X3 Search already uses: it is that module's <code>fgsl</code> list, read in the browser.",
  [("<code>x3_search.py</code>", OWN, "the three lists (<code>fgsl</code>): order lines with their supply, parts to buy, open POs"),
   ("<code>collections</code>, <code>datetime</code>", STD, "sharing stock and POs out in date order; lead times and late days"),
   ("FastAPI, Starlette", WEB, "<code>/fgsl/page</code>, <code>/fgsl/guide</code>; the data comes through <code>/search/data</code>"),
   ("the page", "plain HTML and JavaScript", "tabs, tiles, filters, part filter, sorting, Excel; no outside libraries")],
  ["<b>Not used:</b> nothing written to Sage X3 or Access; no Sage X3 call of its own (it reads the portal's copy)."])),
 ("How Customer Services works", "customer-services", _built(
  "Customer Services needs nothing installed beyond what SDI Sage X3 Search already uses: it is that module's <code>cs</code> and <code>dni</code> lists, read in the browser.",
  [("<code>x3_search.py</code>", OWN, "the order lists (<code>cs</code>), the Access list ticked off against Sage X3's invoices (<code>dni</code>), the upload check (<code>save_dni</code>), and the pro formas (<code>pf</code>, <code>pf_mark</code>, <code>pf_refresh</code>)"),
   ("<code>dni_exceptions.py</code>", f"{OWN}, run with the build", "<code>dni_lines.csv</code> from the extract's SO_DNI grid and Selina's list"),
   ("<code>cs_morning_email.py</code>", OWN, "the 7:45 email, read fresh from Sage X3 and sent by SDI Intelligence"),
   ("<code>cs_multisite.py</code>", OWN, "the multi-site order loader: reads and checks the store list, creates the order"),
   ("<code>cs_invoice_mail.py</code>", OWN, "invoice emails: matches Sage X3's invoice PDFs to their invoices, keeps the customers' addresses, sends one email per customer"),
   ("<code>urllib.request</code>, <code>base64</code>", STD, "Microsoft Graph <code>sendMail</code> with the PDFs attached (the portal's <code>morning_review.app_only_token</code>)"),
   ("<code>x3_load.py</code>", OWN, "the one write: <code>send_create</code> (create only, test environments only) - the route Estimate → Sage X3 uses"),
   ("<code>openpyxl</code>", "installed (already used by the portal)", "reads the store list and writes its template"),
   ("<code>x3_api.py</code>", f"{OWN}, run as its own process", "⟳ Read payments now and ⟳ Read Sage X3 now: pulls from Sage X3, read-only"),
   ("<code>csv</code>, <code>hmac</code>, <code>io</code>, <code>json</code>, <code>subprocess</code>, <code>threading</code>", STD, "the list file; the Excel link's own token; the paid marks and their log; the payment read in the background"),
   ("FastAPI, Starlette", WEB, "<code>/cs/page</code>, <code>/cs/guide</code>, <code>/cs/dni-upload</code>, <code>/cs/pf-mark</code>, <code>/cs/pf-read</code>, <code>/cs/ms/{what}</code>, <code>/cs/inv/{what}</code>, <code>/cs/feed.csv</code>; the data comes through <code>/search/data</code>"),
   ("the page", "plain HTML and JavaScript", "tabs, tiles, filters, by order, the pro forma buttons, Book of work from the Tracker; no outside libraries")],
  ["<b>Not used:</b> nothing written to Access; Sage X3 is written only by the multi-site order create, on SDI Mig."])),
]


def _put_built(s):
    import re as _re
    for title, key, html in BUILT:
        a, b = f"<!-- built:{key} -->", f"<!-- /built:{key} -->\n"
        while a in s:
            s = s[:s.index(a)] + s[s.index(b) + len(b):]
    heads = [(m.start(), _re.sub(r"<[^>]+>", "", m.group(0)).replace("&rarr;", "→").strip())
             for m in _re.finditer(r"<h2[^>]*>.*?</h2>", s)]
    for title, key, html in BUILT:
        k = next(i for i, (_, t) in enumerate(heads) if t == title)
        end = heads[k + 1][0]
        s = s[:end] + f"<!-- built:{key} -->\n{html}\n<!-- /built:{key} -->\n" + s[end:]
        heads = [(m.start(), _re.sub(r"<[^>]+>", "", m.group(0)).replace("&rarr;", "→").strip())
                 for m in _re.finditer(r"<h2[^>]*>.*?</h2>", s)]
    return s


def main(argv=None):
    p = Path((argv or sys.argv[1:] or [str(Path(__file__).with_name("system_architecture.html"))])[0])
    s = p.read_text(encoding="utf-8")
    for _t, key, _h in BUILT:                                            # 9 Dec: out first, back in at the end
        ka, kb = f"<!-- built:{key} -->", f"<!-- /built:{key} -->\n"
        while ka in s:
            s = s[:s.index(ka)] + s[s.index(kb) + len(kb):]
    a, b = "<!-- prototype-orders -->", "<!-- /prototype-orders -->\n"
    if a in s:
        s = s[:s.index(a)] + s[s.index(b) + len(b):]
    anchor = "<h2>Safety built in</h2>"
    assert anchor in s, "no 'Safety built in' heading to put the section before"
    s = s.replace(anchor, PT_SECTION + anchor, 1)
    a2, b2 = "<!-- x3-search -->", "<!-- /x3-search -->\n"
    if a2 in s:
        s = s[:s.index(a2)] + s[s.index(b2) + len(b2):]
    s = s.replace(anchor, XS_SECTION + anchor, 1)
    a3, b3 = "<!-- regional-revenue -->", "<!-- /regional-revenue -->\n"     # 4 Dec: Regional Revenue Generation
    if a3 in s:
        s = s[:s.index(a3)] + s[s.index(b3) + len(b3):]
    s = s.replace(anchor, RR_SECTION + anchor, 1)
    a4, b4 = "<!-- x3-topup -->", "<!-- /x3-topup -->\n"                 # 8 Dec: the top-up
    if a4 in s:
        s = s[:s.index(a4)] + s[s.index(b4) + len(b4):]
    s = s.replace(anchor, TU_SECTION + anchor, 1)
    a5, b5 = "<!-- product-groups -->", "<!-- /product-groups -->\n"       # 8 Dec: Product groups
    if a5 in s:
        s = s[:s.index(a5)] + s[s.index(b5) + len(b5):]
    s = s.replace(anchor, PG_SECTION + anchor, 1)
    a6, b6 = "<!-- purchase-invoices -->", "<!-- /purchase-invoices -->\n"   # 8 Dec: purchase invoice match
    if a6 in s:
        s = s[:s.index(a6)] + s[s.index(b6) + len(b6):]
    s = s.replace(anchor, PI_SECTION + anchor, 1)
    for ma, mb, sec in (("<!-- commercial-invoices -->", "<!-- /commercial-invoices -->\n", CI_SECTION),   # 9 Dec
                        ("<!-- tracker -->", "<!-- /tracker -->\n", TR_SECTION),
                        ("<!-- reconciliation -->", "<!-- /reconciliation -->\n", RC_SECTION),         # 14 Dec
                        ("<!-- customer-services -->", "<!-- /customer-services -->\n", CS_SECTION),
                        ("<!-- fgsl -->", "<!-- /fgsl -->\n", FG_SECTION)):                                   # 15 Dec
        if ma in s:
            s = s[:s.index(ma)] + s[s.index(mb) + len(mb):]
        s = s.replace(anchor, sec + anchor, 1)
    for td, row in (("<td>Commercial Invoices</td>", PART_CI), ("<td>Tracker</td>", PART_TR),
                    ("<td>SDI Purchase Stock Invoice Match</td>", PART_PI), ("<td>Reconciliation</td>", PART_RC),
                    ("<td>Customer Services</td>", PART_CS), ("<td>FGSL Stock Lines</td>", PART_FG)):
        if td not in s:
            s = s.replace("<tr><td>Access-number register</td>", row + "\n<tr><td>Access-number register</td>", 1)
    s = s.replace("Commercial Invoices, Daily Sales and Regional Revenue Generation screens, user guides, this page",
                  "Commercial Invoices, Daily Sales, Regional Revenue Generation, SDI Purchase Stock Invoice Match and Tracker "
                  "screens, user guides, this page", 1)
    if 'id="g-statgroup"' not in s and "</dl>" in s:                     # 8 Dec: glossary
        s = s.replace("</dl>", '<dt id="g-statgroup">Statistical group</dt>\n<dd>Five fields on every Sage X3 product '
                      "for grouping products however SDI likes - a customer's standard lines, a purpose such as ticketing. "
                      "Each holds one value from a list set up in Sage X3. The Product groups tab of SDI Sage X3 Search "
                      'reports on them (<a href="#product-groups">How Product groups works</a>).</dd>\n</dl>', 1)
    if "<td>Regional Revenue Generation</td>" not in s:
        s = s.replace("<tr><td>Access-number register</td>", PART_RR + "\n<tr><td>Access-number register</td>", 1)
    s = s.replace("Commercial Invoices and Daily Sales screens, user guides", "Commercial Invoices, Daily Sales and "
                  "Regional Revenue Generation screens, user guides", 1)
    if "<td>SDI Sage X3 Search</td>" not in s:
        s = s.replace("<tr><td>Access-number register</td>", PART_XS + "\n<tr><td>Access-number register</td>", 1)
    if "Prototype Orders builder" not in s:
        s = s.replace("<tr><td>Access-number register</td>", PART + "\n<tr><td>Access-number register</td>", 1)
    s = s.replace("The Live Orders, Estimate → X3 and Daily Sales screens, user guides, this page",
                  "The Live Orders, Prototype Orders, SDI Sage X3 Search, Estimate → X3, Commercial Invoices and Daily Sales screens, user "
                  "guides, this page", 1)
    p.write_text(s, encoding="utf-8")
    s = s.replace("The Live Orders, Prototype Orders, Estimate → X3, Commercial Invoices and Daily Sales screens",
                  "The Live Orders, Prototype Orders, SDI Sage X3 Search, Estimate → X3, Commercial Invoices and Daily "
                  "Sales screens", 1)
    s = _put_built(s)
    p.write_text(s, encoding="utf-8")
    print(f"{p}: Prototype Orders, SDI Sage X3 Search, Regional Revenue Generation, top-up and Product groups sections in place")


if __name__ == "__main__":
    main()
