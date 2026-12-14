"""Customer Services: Selina's list against what's built - the page for the walk-through (James, 14 Dec: "we need to
walk through the functionality we have and assess against the list"). Her questions are the Tracker's CSQ items.

    python make_cs_walkthrough.py   -> Customer_Services_walkthrough.html
"""
import html
from pathlib import Path

from make_recon_cs_guides import page

P = "https://sdi-app01.sdi.local:8443"
CS = f'<a href="{P}/#csorders">Customer Services Sage X3</a>'
SR = f'<a href="{P}/#x3search">SDI Sage X3 Search</a>'


def table(head, rows):
    h = "".join(f"<th>{html.escape(x)}</th>" for x in head)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="tw"><table><tr>{h}</tr>{b}</table></div>'


PLAN = table(["#", "From the 10 Dec plan", "Where it stands", "Where"], [
    ["1", "Multi-site order loader", "<b>Built.</b> One Sage X3 order, a line per store, each to its store; every line checked first. Creates in SDI Mig (test) for now. Needs a real store list to test", CS + " → 🏬 Multi-site order"],
    ["2", "Morning email", "<b>Live</b>, 7:45 weekdays: late, this week, ready to go, delivered not invoiced (and the Access list), pro formas, lines to put right. <b>Not yet: orders on hold</b>", "Inbox"],
    ["3", "Pro forma and payment tracker", "<b>Built</b>: paid, part paid, waiting; which orders can be released; Finance can mark paid", CS + " → 💷 Pro formas"],
    ["4", "Ready to pick", "<b>Live</b>: the lines whose stock is in, all or part", CS + " → 🚚 Ready to ship"],
    ["5", "Invoice emails", "<b>Built</b>: Sage X3's invoice PDFs, one email per customer, logged. In test mode until switched on for customers", CS + " → ✉ Invoice emails"],
    ["6", "Outstanding orders upgrade", "<b>Live</b>: date filters, customer PO, part-shipped, Excel that refreshes", CS + " → 📦 Outstanding orders"],
    ["–", "Prototype order template", "To build", "–"],
    ["–", "How-to guides per process", "Waiting on Marc's answers", "–"],
    ["–", "Pallets and box sizes on commercial invoices", "To build", "–"]])

SCREEN = [
    ["CSQ-03", "What's left on an order", "📦 Outstanding orders; " + SR + " sales orders"],
    ["CSQ-13", "Ordered / delivered / outstanding / invoiced on one screen", SR + " sales orders (Invoiced column)"],
    ["CSQ-14, 15", "A dashboard and the reports", "This screen, Daily Sales, Commercial Invoices, SDI Sage X3 Search"],
    ["CSQ-17", "Pro formas", "💷 Pro formas (printing one: Marc, CSQ-26)"],
    ["CSQ-36", "Delivered but not invoiced", "🧾 Delivered, not invoiced; 📋 To invoice from Access"],
    ["CSQ-37", "Email invoices, several in one email", "✉ Invoice emails"],
    ["CSQ-38", "Has a pro forma or invoice been paid", "💷 Pro formas; invoices paid: to add (Sage X3's open items)"],
    ["CSQ-41", "Multi-site deliveries without typing 70 lines", "🏬 Multi-site order"],
    ["CSQ-45", "What's been put into stock, ready for picking", "🚚 Ready to ship"],
    ["CSQ-46", "All the orders under one PO", SR + " sales orders: search the customer PO"],
    ["CSQ-24", "Who loaded the order", SR + " sales orders (created by)"],
    ["CSQ-51", "Description 3 as the main description", "In the build; SDI Mig update file with Ethan (882 products)"],
    ["CSQ-52", "Made / bought looked wrong", "Fixed: from the part's category (FGML made, FGSL / RAWML bought)"]]

MARC = [
    ["CSQ-05, 18", "Credits: on the sales order or separate; a previous month's invoice"],
    ["CSQ-06", "Deferred invoice (customer pays in a year)"],
    ["CSQ-16", "Orders on hold: do they show on MRP / Daily Sales (our screens: to add)"],
    ["CSQ-20", "Back-to-back orders: when is the training"],
    ["CSQ-22", "Invoicing an order with no shipment (installs)"],
    ["CSQ-23, 28", "Re-opening projects; are open projects migrated"],
    ["CSQ-25", "Moving into CO"],
    ["CSQ-26, 35", "Printing a pro forma; payment terms and works order suggestions"],
    ["CSQ-30, 31", "Loading and despatching prototypes"],
    ["CSQ-32", "Boxed dims and pallet counts on the stock record"],
    ["CSQ-33", "Rebates"],
    ["CSQ-39, 40", "How several deliveries, and multi-site deliveries, show on the invoice"],
    ["CSQ-42, 44, 46b, 47b", "Part picking, pick locations, reversing a pick, reversing a delivery note"],
    ["CSQ-43", "Global allocation"],
    ["CSQ-48", "The Department box above the project code"],
    ["CSQ-49", "Where the drawing number goes: the two boxes are on the product's Identification tab; Ethan adding them to the template"]]

SDI = [["CSQ-27", "Is the project code mandatory on sales orders?", "James Ryan and Charlotte"],
       ["CSQ-29", "Who closes project codes in Sage X3?", "James Ryan and Charlotte"],
       ["CSQ-02", "Standard line prices: a Sage X3 price list, or the base price (67 of 130 have one)", "Selina / Sue with Acuity"],
       ["Bardon", "Allocate from Bardon first: for sales orders only? Leave external stock and goods in out of \"anywhere else\"?", "Selina"],
       ["TES101", "Which address keeps each of the 59 store numbers on two Access addresses", "Selina"]]

DONE = ("CSQ-01 (data carried over), 04 (booking in stock), 07 (stock status), 08 (project codes), 09, 10, 11 "
        "(permissions), 12 (accounts and VAT), 19 (global allocation to test), 21 (no & in codes), 34 (early settlement), "
        "47 (Sales Rep 2 / PM), 48b (analysis codes), 50 (date fields).")

AGENDA = """<ol><li><b>Outstanding orders</b> (5 min): filter one customer, a date range, part-shipped; the Excel that
refreshes.</li><li><b>Ready to ship and Delivered, not invoiced</b> (5 min): what can go today; what's left to invoice.</li>
<li><b>To invoice from Access</b> (5 min): her list, ticked off as invoices appear; By order.</li>
<li><b>Pro formas</b> (5 min): waiting, part paid, Paid - release; Finance's Mark paid.</li>
<li><b>Multi-site order</b> (5 min): the template, a check with a wrong store and a wrong product, then a good list -
in SDI Mig.</li><li><b>Invoice emails</b> (5 min): drop two PDFs, set an address, send a test to herself.</li>
<li><b>Morning email and Book of work</b> (2 min).</li><li><b>Her answers</b> (3 min): the store list, the 59 store
numbers, Bardon.</li></ol>"""

HTML = page("Customer Services: the list against what's built",
            "Selina's 10 Dec plan and her questions, each against what SDI Intelligence now does for the team - for "
            "the walk-through. 14 December 2026.", [
                ("The 10 Dec plan", PLAN),
                ("Her questions answered by a screen", table(["Question", "What she asked", "Where it's answered"], SCREEN)),
                ("Answered already", f"<p>{DONE}</p>"),
                ("With Marc: how Sage X3 does it", "<p>Process questions for Acuity, sent 9 Dec. The screens don't "
                 "replace his answers; once he answers, each becomes a short illustrated how-to.</p>"
                 + table(["Question", "What she asked"], MARC)),
                ("Decisions for SDI", table(["Item", "Decision", "Who"], SDI)),
                ("Still to build", "<ul><li>Orders on hold: on the screen and in the morning email (CSQ-16).</li>"
                 "<li>Invoices paid: from Sage X3's open items, beside each invoice (CSQ-38).</li>"
                 "<li>Prototype order template (CSQ-30, 31).</li><li>Pallets and box sizes on commercial invoices "
                 "(CSQ-32).</li><li>Multi-site orders and invoice emails in We are SDI, then live, once tried in "
                 "SDI Mig.</li></ul>"),
                ("The walk-through, 35 minutes", AGENDA)])

if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "Customer_Services_walkthrough.html"
    out.write_text(HTML, encoding="utf-8")
    print(out)
