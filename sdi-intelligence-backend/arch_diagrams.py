"""The step-by-step diagrams (inline SVG sequence diagrams) on system_architecture.html.

29 Nov: Live Orders and Estimate -> X3 were drawn with this same code. 2 Dec: Prototype Orders - its section goes in
between the markers <!-- prototype-orders --> ... <!-- /prototype-orders -->, so running this again replaces it
rather than adding a second copy.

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
    [("msg", 1, 3, "read", "Live Orders' Regenerate and the 05:30\nread pull products, BOMs, routes, stock,\norders"),
     ("msg", 1, 2, "file", "Keep the newest pull of each\ndata set"),
     ("msg", 0, 1, "user", "Open the screen; choose\nthe environment"),
     ("msg", 1, 2, "file", "Read the newest pull (kept in\nmemory until a newer one lands)"),
     ("msg", 1, 0, "user", "Parts list, PO lines and SO lines,\nfor searching column by column"),
     ("msg", 0, 1, "user", "Type in the column boxes,\nor click a part"),
     ("note", 1, "user", "Explode its BOM through every\nlevel, find where it's used, its\nroute and its open orders"),
     ("msg", 1, 0, "user", "BOM, where used, route,\nworks orders, SO and PO lines")])

XS_SECTION = ("<!-- x3-search -->\n<h2 id=\"x3-search\">How SDI Sage X3 Search works</h2>\n"
              '<p class="muted">Searching parts, exploring a BOM and route, looking up orders. Numbers follow the order '
              "things happen; read down the page.</p>\n" + KEY_READ + "\n" + XS + """
<ol class="flow">
<li><b>No pull of its own:</b> it reads the Sage X3 data Live Orders already pulls - products, BOMs, routes and stock overnight at 05:30 and at Regenerate; works orders, stock, purchase and sales order lines at every Regenerate.</li>
<li><b>Parts list:</b> one row per part - descriptions, category, drawing, made or bought, physical and free stock, due in on purchase orders, needed for sales and for works orders, due in on works orders, BOM and route - searchable column by column, as Access's part list.</li>
<li><b>BOM and route explorer:</b> any part's BOM through every level (quantities per one of the part), where it's used, its route operations and times, and its open works orders, sales and purchase order lines. Click a component to explore it in turn.</li>
<li><b>Purchase and sales orders:</b> every order line in the pull, open and closed, searchable column by column; click an order number to see all its lines.</li>
<li><b>Nothing is written to Sage X3, and Access isn't read.</b> Material cost isn't shown: Sage X3's standard costs aren't in the data we read.</li>
</ol>
<!-- /x3-search -->
""")
PART_XS = ("<tr><td>SDI Sage X3 Search</td><td>Reads Sage X3's newest pull (read-only): a parts list searchable column by "
           "column, any part's BOM through every level, where used and route, and every purchase and sales order line"
           "</td><td>SDI-APP01</td></tr>")
PART = ("<tr><td>Prototype Orders builder</td><td>Reads Sage X3's newest pull (read-only): the open order lines that carry a "
        "project, with their stock, works orders and X3's shortages, purchase orders, and each project's invoices and "
        "deliveries; red / amber / green with the reasons; the workbook</td><td>SDI-APP01</td></tr>")


def main(argv=None):
    p = Path((argv or sys.argv[1:] or [str(Path(__file__).with_name("system_architecture.html"))])[0])
    s = p.read_text(encoding="utf-8")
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
    p.write_text(s, encoding="utf-8")
    print(f"{p}: Prototype Orders and SDI Sage X3 Search sections in place")


if __name__ == "__main__":
    main()
