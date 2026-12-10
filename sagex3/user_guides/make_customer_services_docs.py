"""Makes the Customer Services pack for SDI Sage X3 Search (Sue, 4 Dec), with the screenshots built in:

  SDI_X3_Search_Customer_Services_deck.html   a slide deck: what Customer Services asked for, what's done, and how to
                                              use it, one screen at a time (arrow keys / click; prints one slide a page)
  SDI_X3_Search_Customer_Services_guide.html  the same as a step-by-step guide to keep and print

    python make_customer_services_docs.py <folder with 1_screen.png .. 11_pos.png> <out folder>

Sue (4 Dec) on CSQ-03 / CSQ-13: "Yes, this is good ... need to check as some codes look like bought out not Made.
FGML - was Inhouse Made, FGSL - was bought out"; and it didn't show the quantity invoiced. Both fixed that day (made /
bought from the category; Invoiced column). Pictures from a test copy with made-up customers, parts and orders.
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
URL = "https://sdi-app01.sdi.local:8443/#x3search"
_cache = {}


def img(n, width=2000):
    if n in _cache:
        return _cache[n]
    if Image is None:
        s = "data:image/png;base64," + base64.b64encode((D / n).read_bytes()).decode()
    else:
        im = Image.open(D / n).convert("RGB")
        if im.width > width:
            im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
        b = io.BytesIO()
        im.save(b, "JPEG", quality=86, optimize=True, progressive=True)
        s = "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
    _cache[n] = s
    return s


def pic(n, alt, cls=""):
    return f'<img class="shot {cls}" src="{img(n)}" alt="{html.escape(alt)}">'


TOKENS = """
:root{--y:#F5D947;--ink:#1d1e1d;--t:#1f2321;--muted:#5f6460;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;--soft:#f7f7f4;
  --g:#1e7a3a;--gb:#e3f4e8;--a:#8a5a00;--ab:#fff1c7;--hl:#fff1a8}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;
  --card:#1c1d1c;--soft:#222322;--g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;--hl:#4a4116}}
:root[data-theme="dark"]{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;--card:#1c1d1c;--soft:#222322;
  --g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;--hl:#4a4116}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--t);font:15px/1.5 'Segoe UI','Helvetica Neue',Arial,sans-serif}
code,kbd{background:var(--soft);border:1px solid var(--line);border-radius:4px;padding:0 5px;font-size:.92em}
.chip{display:inline-block;font-weight:700;font-size:12px;border-radius:99px;padding:2px 9px;background:var(--gb);color:var(--g)}
.chip.a{background:var(--ab);color:var(--a)}
.mark{background:var(--hl);padding:0 3px;border-radius:3px}
table.t{border-collapse:collapse;width:100%;font-size:14px}table.t th,table.t td{border-top:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
table.t th{background:var(--ink);color:#fff;font-weight:600}
"""

# ---------------------------------------------------------------------------------------------- slides
# each: (kicker, title, body html, picture name or None, picture alt)
SLIDES = [
    ("Customer Services · Sage X3", "SDI Sage X3 Search for Customer Services",
     f"""<p class="lead">Your sales orders, stock and deliveries from Sage X3 on one screen: what you asked for, and how to
     use it, step by step.</p>
     <p class="big"><b>{URL}</b></p>
     <p class="muted">For Sue Rogers and the Customer Services team · {TODAY} · the pictures use a test copy with
     made-up customers, parts and orders.</p>""", None, ""),
    ("What you asked for", "Your three points, and where they stand",
     """<table class="t"><tr><th>You asked</th><th>What the screen does now</th><th></th></tr>
     <tr><td><b>CSQ-03</b> - what is left on an order that hasn't gone out</td><td>The <b>Sales orders</b> list shows
     <b>Outstanding</b> for every line, and <i>open lines only</i> is ticked as it opens</td><td><span class="chip">Live</span></td></tr>
     <tr><td><b>CSQ-13</b> - ordered, delivered and outstanding on one screen</td><td>All three on one line - and now
     <b>Invoiced</b> too, net of any credit note</td><td><span class="chip">Live</span></td></tr>
     <tr><td><b>Made / bought</b> - "FGML was in-house made, FGSL was bought out"</td><td>Goes by the <b>category</b>, as you said:
     FGML = <b>Made in-house</b>, FGSL = <b>Bought out</b>. Sage X3 flags bought-out parts as "manufactured" too, which
     is why some showed as Made</td><td><span class="chip">Live</span></td></tr></table>
     <p class="muted">Both changes went live on 4 December.</p>""", None, ""),
    ("Step 1", "Open the screen",
     f"""<ol><li>Go to <b>{URL}</b> in Edge or Chrome on an SDI PC - or <b>SDI Sage X3 Search</b> in the SDI Intelligence menu.</li>
     <li>Top right: choose <b>We are SDI (UAT)</b> (SDI Mig is the migration test copy). From go-live it reads live Sage X3.</li>
     <li>The line under the title says <b>which day's Sage X3 data</b> you're looking at.</li>
     <li>The tabs jump to <b>Parts list</b>, <b>BOM &amp; route explorer</b>, <b>Purchase orders</b> and <b>Sales orders</b>.</li></ol>""",
     "1_screen.png", "The SDI Sage X3 Search screen"),
    ("Step 2 · CSQ-03", "What's left to go out",
     """<p>Scroll to <b>Sales orders</b> (or click its tab). With <b>open lines only</b> ticked you see every line that still has
     something to deliver.</p>
     <ul><li><span class="mark">Ordered</span> - what the customer ordered</li><li><span class="mark">Delivered</span> - what has gone out</li>
     <li><span class="mark">Outstanding</span> - what's left to go out (ordered less delivered)</li>
     <li><span class="mark">Invoiced</span> - what's been invoiced on that line, less any credit note</li></ul>""",
     "2_sos_open.png", "Open sales order lines with ordered, delivered, outstanding and invoiced"),
    ("Step 3", "One customer's orders",
     """<p>Type part of the name in the <b>Customer name</b> box under the heading - here <code>example</code>. The list
     narrows as you type. You can type in as many boxes as you like at once (e.g. a customer <i>and</i> a part).</p>
     <p class="muted">Customer is the Sage X3 account code; Customer name is its name.</p>""",
     "3_sos_customer.png", "Sales orders for one customer"),
    ("Step 4", "Find an order by the customer's reference",
     """<p>Customers quote their own order number. Type it (or part of it) in the <b>Customer ref</b> box - here
     <code>PD 30</code> finds both of that customer's orders.</p>""",
     "4_sos_ref.png", "Sales orders found by the customer's reference"),
    ("Step 5 · CSQ-13", "A whole order - finished lines too",
     """<ol><li>Click an <b>SO number</b> anywhere on the screen - it shows every line of that order.</li>
     <li>Untick <b>open lines only</b> to include lines that have fully gone out.</li></ol>
     <p>Here both lines have gone (Outstanding 0, <b>closed</b>). Line 2000 shows <b>Invoiced 38</b> of 40 because a credit
     note took 2 back off - the column always nets credit notes off.</p>""",
     "5_sos_order.png", "A whole order with ordered, delivered, outstanding, invoiced and status"),
    ("Step 6", "What's due next - and what's late",
     """<p>Click a <b>heading</b> to sort by it - here <b>Ship date</b>, earliest first. Type <code>&gt;0</code> in
     <b>Outstanding</b> to keep only lines with something still to go.</p>
     <p>A ship or required date that has passed with something still outstanding is a line to chase.</p>""",
     "6_sos_sorted.png", "Open lines sorted by ship date"),
    ("Tips", "Searching the boxes",
     """<table class="t"><tr><th>Type</th><th>Finds</th></tr>
     <tr><td><code>exam</code></td><td>anything <b>containing</b> it (not case sensitive)</td></tr>
     <tr><td><code>=SO-26-1041</code></td><td>an <b>exact</b> match</td></tr>
     <tr><td><code>&gt;0</code> &nbsp; <code>&lt;10</code> &nbsp; <code>=5</code> &nbsp; <code>!=0</code></td><td>numbers: more than, less than, equal, not equal</td></tr>
     <tr><td><code>12/26</code></td><td>dates are shown and searched as dd/mm/yy</td></tr></table>
     <ul><li><b>Clear filters</b> empties every box in that list.</li>
     <li><b>⬇ Excel (CSV)</b> downloads the list exactly as filtered - handy to send to a customer or account manager.</li>
     <li>Drag the edge of a heading to widen a column; the screen remembers it.</li></ul>""", None, ""),
    ("Made or bought · fixed", "Is a part made here or bought in?",
     """<p>The <b>Parts list</b> (top of the screen) shows each part's <span class="mark">Category</span> and
     <span class="mark">Made / bought</span>:</p>
     <ul><li><b>FGML</b> (and PHANT) → <b>Made in-house</b></li><li><b>FGSL</b> and <b>RAWML</b> → <b>Bought out</b></li></ul>
     <p>If a part shows the wrong one, its <b>category</b> in Sage X3 is wrong - send us the code and it's corrected with
     the master data in December (CSQ-52).</p>""",
     "7_parts_mb.png", "The parts list with category and made / bought"),
    ("Stock", "Is it in stock - and is more coming?",
     """<ul><li><b>Physical</b> - all stock on site; <span class="mark">Free</span> - what's available (not held or allocated)</li>
     <li><span class="mark">Due in on POs</span> - still to arrive from suppliers</li>
     <li><span class="mark">Needed for sales</span> - outstanding on open sales orders</li>
     <li><span class="mark">Due in on works orders</span> - still to be made</li></ul>
     <p>Free + due in, against needed for sales, tells you quickly whether a new order can be covered.</p>""",
     "8_parts_stock.png", "The parts list stock columns"),
    ("Made parts", "When will a made part be ready?",
     """<p>Click a <b>part code</b> (or type it in the <b>BOM &amp; route explorer</b>). For a made part you see its stock,
     its <b>open works orders</b> - with the <b>end date</b> and the <b>sales order</b> each is for - and every open sales
     order line for it.</p>
     <p>Here 40 are outstanding on SO-26-1052, and works order WO-26-7701 makes 40 for that order, due to finish 10/12.</p>""",
     "9_explore_made.png", "A made part explored: works orders and open sales order lines"),
    ("Bought-out parts", "When does a bought-out part arrive?",
     """<p>Explore a bought-out part, or filter <b>Purchase orders</b> by its code: <span class="mark">Left to receive</span>
     and the <span class="mark">Expected</span> date show what's coming and when.</p>
     <p>Here 500 shelves are due on 14/12 - enough for the 240 outstanding on SO-26-1052.</p>""",
     "11_pos.png", "Purchase orders for a bought-out part"),
    ("Good to know", "Before you rely on it",
     """<ul><li><b>Test data until go-live.</b> It reads Sage X3's test system now, so figures won't match Access. Keep using
     Access as normal until 4 January.</li>
     <li><b>It only reads Sage X3</b> - nothing you do here changes an order.</li>
     <li><b>How fresh:</b> the date under the title. Orders, stock and POs refresh when Live Orders is refreshed and every
     morning; <b>Invoiced</b> comes from the invoices last read in - blank means they haven't been read yet.</li>
     <li><b>📖 User guide</b> on the screen has every column explained.</li></ul>
     <p class="big">Anything that doesn't look right, or that you'd like added - send James a screenshot and a line.</p>""",
     None, ""),
]


def slide(i, k, title, body, pic_name, alt):
    shot = f'<div class="pic">{pic(pic_name, alt)}</div>' if pic_name else ""
    lay = "with" if pic_name else "text"
    return (f'<section class="slide {lay}" id="s{i}" aria-label="Slide {i}"><div class="kick">{html.escape(k)}</div>'
            f'<h2>{html.escape(title)}</h2><div class="body">{body}</div>{shot}'
            f'<div class="foot"><span>SDI Sage X3 Search · Customer Services</span><span>{i} / {len(SLIDES)}</span></div></section>')


DECK_CSS = TOKENS + """
html,body{height:100%}body{display:flex;flex-direction:column;align-items:center;justify-content:center;overflow:hidden}
.slide{display:none;width:min(96vw,calc(92vh * 16 / 9));aspect-ratio:16/9;background:var(--card);border:1px solid var(--line);
  border-radius:18px;padding:3.2% 3.6% 2.4%;position:relative;overflow:hidden;flex-direction:column;
  font-size:clamp(11px,1.32vw,19px);box-shadow:0 10px 40px rgba(0,0,0,.12)}
.slide.on{display:flex}
.slide::before{content:"";position:absolute;left:0;top:0;right:0;height:7px;background:var(--y)}
.kick{color:var(--a);font-weight:800;font-size:.8em;letter-spacing:.6px;text-transform:uppercase}
.slide h2{font-size:2em;margin:.15em 0 .35em;letter-spacing:-.4px;line-height:1.15}
.body{flex:0 0 auto}.body p,.body li{margin:.25em 0}.body ul,.body ol{margin:.2em 0 .2em 1.2em;padding:0}
.slide.with .body{flex:0 0 auto}
.pic{flex:1 1 auto;min-height:0;display:flex;align-items:center;justify-content:center;margin-top:.6em}
.pic .shot{display:block;max-width:100%;max-height:100%;width:auto;height:auto;border:1px solid var(--line);border-radius:10px}
.slide.text .body{flex:1 1 auto}
.lead{font-size:1.35em;max-width:70%}.big{font-size:1.2em}.muted{color:var(--muted)}
.slide table.t{font-size:.92em}
.foot{margin-top:auto;padding-top:.6em;display:flex;justify-content:space-between;color:var(--muted);font-size:.72em}
#s1{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;justify-content:center}
#s1 h2{font-size:2.8em}#s1 .muted,#s1 .foot{color:#cfd1cd}#s1 .kick{color:var(--y)}
.nav{position:fixed;bottom:12px;right:16px;display:flex;gap:8px;align-items:center;color:var(--muted);font-size:13px}
.nav button{font:inherit;border:1px solid var(--line);background:var(--card);color:var(--t);border-radius:8px;padding:5px 12px;cursor:pointer}
.nav button:focus-visible{outline:2px solid var(--a)}
@media (max-width:700px){body{overflow:auto;justify-content:flex-start;padding:16px 0}
  .slide{display:flex;width:calc(100vw - 32px);aspect-ratio:auto;margin-bottom:16px;font-size:14px}
  .pic .shot{max-height:none}.slide.with .body{max-height:none}.nav{display:none}.lead{max-width:none}}
@page{size:338.7mm 190.5mm;margin:0}
@media print{html,body{height:auto;overflow:visible;display:block;background:#fff}
  .slide{display:flex!important;width:338.7mm;height:190.5mm;aspect-ratio:auto;border:0;border-radius:0;box-shadow:none;
    page-break-after:always;break-after:page;font-size:15px;-webkit-print-color-adjust:exact;print-color-adjust:exact}
  .nav{display:none}}
"""

DECK_JS = """
(function(){var s=[].slice.call(document.querySelectorAll('.slide')),i=0,n=document.getElementById('pos');
function go(k){i=Math.max(0,Math.min(s.length-1,k));s.forEach(function(e,j){e.classList.toggle('on',j===i)});
  n.textContent=(i+1)+' / '+s.length;try{history.replaceState(null,'','#'+(i+1))}catch(e){}}
document.addEventListener('keydown',function(e){if(['ArrowRight','PageDown',' '].indexOf(e.key)>=0){e.preventDefault();go(i+1)}
  else if(['ArrowLeft','PageUp'].indexOf(e.key)>=0){e.preventDefault();go(i-1)}else if(e.key==='Home')go(0);else if(e.key==='End')go(s.length-1)});
document.getElementById('prev').onclick=function(){go(i-1)};document.getElementById('next').onclick=function(){go(i+1)};
document.addEventListener('click',function(e){if(e.target.closest('.nav,a,button'))return;if(e.target.closest('.slide'))go(i+1)});
var h=parseInt((location.hash||'').slice(1),10);go(isNaN(h)?0:h-1)})();
"""

deck = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>Search for Customer Services</title><style>{DECK_CSS}</style></head><body>'
        + "".join(slide(i, *s) for i, s in enumerate(SLIDES, 1))
        + '<div class="nav"><button id="prev" aria-label="Previous slide">◀</button><span id="pos"></span>'
          '<button id="next" aria-label="Next slide">▶</button><span>← → keys</span></div>'
        + f"<script>{DECK_JS}</script></body></html>")

# ---------------------------------------------------------------------------------------------- the guide
GUIDE_CSS = TOKENS + """
header{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;border-bottom:4px solid var(--y)}
.w{max-width:1080px;margin:0 auto;padding:0 16px}header .w{padding-top:24px;padding-bottom:20px}
.brand{color:var(--y);font-weight:800;font-size:12px}h1{margin:4px 0 6px;font-size:28px;letter-spacing:-.3px}
.sub{color:#d2d4d0;margin:0}main.w{padding-top:22px;padding-bottom:40px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:18px}
.card h2{font-size:18px;margin:0 0 6px;display:flex;align-items:center;gap:10px}
.n{display:inline-flex;align-items:center;justify-content:center;min-width:28px;height:28px;border-radius:8px;background:var(--ink);color:var(--y);font-weight:800;font-size:14px}
.kick{color:var(--a);font-weight:800;font-size:12px;text-transform:uppercase;letter-spacing:.5px}
.shot{width:100%;height:auto;border:1px solid var(--line);border-radius:10px;display:block;margin-top:10px}
ul,ol{margin:6px 0 0 20px;padding:0}li{margin:3px 0}.muted{color:var(--muted)}.lead{font-size:17px}.big{font-size:16px}
.tw{overflow-x:auto}footer{color:var(--muted);font-size:13px;padding:0 16px 30px}
@page{size:A4;margin:12mm}
@media print{body{background:#fff;font-size:12.5px}.card{break-inside:avoid;border:0;padding:0 0 10px}
  header{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""
cards = []
for i, (k, title, body, pn, alt) in enumerate(SLIDES[1:], 1):
    num = f'<span class="n">{i}</span>' if pn or k.startswith("Step") else ""
    cards.append(f'<section class="card"><div class="kick">{html.escape(k)}</div><h2>{num}{html.escape(title)}</h2>'
                 f'<div class="tw">{body}</div>{pic(pn, alt) if pn else ""}</section>')
guide = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
         f'<title>Search for Customer Services guide</title><style>{GUIDE_CSS}</style></head><body>'
         f'<header><div class="w"><div class="brand">we.are.sdi · Customer Services · Sage X3</div>'
         f'<h1>SDI Sage X3 Search for Customer Services</h1><p class="sub">Sales orders, stock and deliveries from Sage X3 - '
         f'a step-by-step guide. {URL} · {TODAY}.</p></div></header><main class="w">' + "".join(cards)
         + '</main><footer class="w">SDI Intelligence · SDI Sage X3 Search · pictures from a test copy with made-up customers, '
           'parts and orders.</footer></body></html>')

OUT.mkdir(parents=True, exist_ok=True)
for name, text in (("SDI_X3_Search_Customer_Services_deck.html", deck), ("SDI_X3_Search_Customer_Services_guide.html", guide)):
    (OUT / name).write_text(text, encoding="utf-8")
    print(OUT / name, f"{len(text) / 1e6:.1f} MB")
