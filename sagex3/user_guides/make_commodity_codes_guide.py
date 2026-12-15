"""Makes Commodity_codes_on_SDI_Sage_X3_Search.html: a short guide for Sue Rogers (Customer Services) to the commodity
code and country of origin on SDI Sage X3 Search (15 Dec 2026, SCRUM-374). Pictures built in, taken on a test copy
with made-up parts and customers - no real data - so it works as an email attachment.

James, 15 Dec: "final e-mail for sue. which portal does it exist on? how does she see it? ... html file attached with
screen shots and user guide."

    python make_commodity_codes_guide.py <folder with c1_parts.png, c2_customer.png, c3_nocode.png, c4_part.png> [out.html]
"""
import sys
from pathlib import Path

from guide_common import fig, page

D = Path(sys.argv[1])
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).with_name("Commodity_codes_on_SDI_Sage_X3_Search.html")
URL = "https://sdi-app01.sdi.local:8443/#x3search"

BODY = f"""
<section class="card"><h2>Where it is</h2>
<p style="margin:0">On the <b>SDI Intelligence</b> portal, the screen <b>SDI Sage X3 Search</b>:</p>
<div class="where"><a href="{URL}">{URL}</a><br>or open SDI Intelligence and choose <b>SDI Sage X3 Search</b> in the menu on the left.</div>
<p style="margin:8px 0 0">At the top, choose <b>We are SDI (UAT)</b> or <b>SDI Mig (test)</b>. It only reads - nothing you do here
changes Sage X3 or Access. <span class="muted">The pictures below are a test copy with made-up parts and customers.</span></p></section>

<section class="card"><h2><span class="n">1</span>The new columns on the Parts list</h2>
<p style="margin:0">Open the <b>Parts list</b> tab. At the right-hand end of the list there are four new columns:</p>
<div class="tw"><table><tr><th>Column</th><th>What it shows</th></tr>
<tr><td><b>Commodity code</b></td><td>The part's customs (tariff) code - 8 or 10 digits.</td></tr>
<tr><td><b>Origin</b></td><td>The country it's made in, as a 2-letter code (GB, CN, PL...).</td></tr>
<tr><td><b>Customs from</b></td><td>Where the code came from: <b>Access</b> or <b>Sage X3</b> (see section 5).</td></tr>
<tr><td><b>Customers</b></td><td>The customer accounts that buy the part - on open sales orders, or invoiced it in the last 12 months.</td></tr>
</table></div>
{fig(D, "c1_parts.png", "The Parts list with the four new columns (yellow). In this picture the columns between Category and the new ones are left out so they fit.", "Parts list with commodity code, origin, customs from and customers columns")}
</section>

<section class="card"><h2><span class="n">2</span>One customer's parts</h2>
<p style="margin:0">Type the customer's account code in the box under <b>Customers</b>. For TTI, type <b>TEC</b>: every TTI account
(TEC100 to TEC126) starts with it, so you get all of TTI's parts in one list.</p>
{fig(D, "c2_customer.png", "Typing a customer's account code under Customers lists that customer's parts, each with its code and origin.", "Parts list filtered by customer")}
</section>

<section class="card"><h2><span class="n">3</span>Parts with no code yet</h2>
<p style="margin:0">Type <b>=</b> on its own in the box under <b>Commodity code</b> to list the parts that have none. Add <b>TEC</b>
under Customers as well to see just TTI's parts with no code - the ones to send to Logistics.</p>
{fig(D, "c3_nocode.png", "= under Commodity code lists the parts with no code.", "Parts list showing parts with no commodity code")}
<p style="margin:8px 0 0"><b>⬇ Excel (CSV)</b> downloads the list as it's filtered, with the new columns, to send on or work through.</p>
</section>

<section class="card"><h2><span class="n">4</span>One part</h2>
<p style="margin:0">Click a part code (or type it on the <b>BOM &amp; route explorer</b> tab and press <b>Explore</b>). The part's
details show its commodity code (with where it came from), origin and customers.</p>
{fig(D, "c4_part.png", "One part: commodity code (from Access), origin and customers, with its stock, BOM, route and open orders.", "One part's details with commodity code and origin")}
</section>

<section class="card"><h2><span class="n">5</span>Where the codes come from - and why Access</h2>
<p>We're going live on Sage X3, so why Access? Sage X3 has a place for the commodity code on each part, but the codes
weren't brought across in the data load. Until they are, the screen shows the codes from Access - from a copy SDI
Intelligence keeps, so nothing in Sage X3 depends on Access.</p><ul>
<li><b>Today:</b> the code and origin from Access, and <b>Customs from</b> says <b>Access</b>.</li>
<li><b>Next:</b> we're arranging for the codes to be loaded into Sage X3. As each part gets its code there, the screen uses
Sage X3's instead and Customs from says <b>Sage X3</b> - nothing for you to do. A code entered on a part in Sage X3 is used
the same way.</li>
<li><b>Country of origin</b> stays on SDI Intelligence's copy - Sage X3 has no place for it on the part.</li>
<li>The screen lists the parts that are in Sage X3. Old parts that weren't brought across from Access aren't on it.</li>
</ul></section>

<section class="card"><h2><span class="n">6</span>Commercial Invoices</h2>
<p style="margin:0">The <b>Commercial Invoices</b> screen uses the same codes and origins on each line of the invoice: Sage X3's
code where the part has one, otherwise Access's, and the origin from Access.</p></section>

<section class="card"><h2>More help</h2>
<p style="margin:0">The <b>📖 User guide</b> button at the top of SDI Sage X3 Search opens the full guide to the screen.</p></section>
"""

OUT.write_text(page("Commodity codes on SDI Sage X3 Search", "Commodity codes and country of origin",
                    "Where to see each part's commodity code and country of origin on SDI Sage X3 Search -",
                    BODY, "SDI Intelligence · SDI Sage X3 Search"), encoding="utf-8")
print(OUT)
