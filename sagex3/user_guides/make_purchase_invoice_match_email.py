"""Makes SDI_Purchase_Invoice_Match_email.html (and, with pdf.js, the PDF): the email to Farhana and Charlotte on how
SDI Purchase Stock Invoice Match Sage X3 replaces Capture - the old process and the new one with screenshots, the
technical solution, the exact daily steps, and how every non-match and error is handled and shown. 9 Dec 2026.

James, 9 Dec: "we need a detailed e-mail explaining the technical solution and screen shots of old process and new
process and the EXACT steps that need to take place and screen shots of what happens in Sage instead with any
unmatched / errors, how those are handled and how those are made available to the user."

Inline styles and embedded JPEGs, so it can be opened in Edge, selected (Ctrl+A), copied and pasted into Outlook as the
email body - or the PDF attached. The Access screenshots have the supplier's details blanked; the screen's screenshots are
from a test copy with a made-up supplier.

    python make_purchase_invoice_match_email.py <folder with the .jpg screenshots> <out.html>
"""
import base64
import sys
from pathlib import Path

D, OUT = Path(sys.argv[1]), Path(sys.argv[2])
F = "font-family:Calibri,Arial,sans-serif;"
P = f'style="{F}font-size:11pt;line-height:1.45;margin:0 0 10px"'
H2 = f'style="{F}font-size:14pt;color:#1f3864;margin:22px 0 8px;border-bottom:2px solid #f5c518;padding-bottom:3px"'
H3 = f'style="{F}font-size:12pt;color:#1f3864;margin:14px 0 6px"'
TD = f'style="{F}font-size:10pt;border:1px solid #c9c9c9;padding:5px 7px;vertical-align:top"'
TH = f'style="{F}font-size:10pt;border:1px solid #c9c9c9;padding:5px 7px;background:#f2f2ee;text-align:left;vertical-align:top"'
LI = f'style="{F}font-size:11pt;line-height:1.45;margin:0 0 5px"'


def img(name, caption, width=680):
    b = base64.b64encode((D / f"{name}.jpg").read_bytes()).decode()
    return (f'<p style="margin:6px 0 2px"><img src="data:image/jpeg;base64,{b}" width="{width}" alt="{caption}" '
            f'style="max-width:100%;height:auto;border:1px solid #c9c9c9"></p>'
            f'<p style="{F}font-size:9.5pt;color:#595959;margin:0 0 12px"><i>{caption}</i></p>')


def table(head, rows):
    return ('<table cellspacing="0" cellpadding="0" style="border-collapse:collapse;width:100%;margin:4px 0 12px">'
            + "<tr>" + "".join(f"<th {TH}>{h}</th>" for h in head) + "</tr>"
            + "".join("<tr>" + "".join(f"<td {TD}>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>")


def ol(items):
    return f'<ol style="margin:0 0 10px 22px;padding:0">' + "".join(f"<li {LI}>{i}</li>" for i in items) + "</ol>"


def ul(items):
    return f'<ul style="margin:0 0 10px 22px;padding:0">' + "".join(f"<li {LI}>{i}</li>" for i in items) + "</ul>"


URL = "https://sdi-app01.sdi.local:8443/#pinvmatch"
B = []
B.append(f'<p {P}><b>Subject:</b> Purchase invoices on Sage X3 - how the Capture replacement works, what to do each day, and testing it</p>')
B.append(f'<p {P}>Hi Farhana, Charlotte,</p>')
B.append(f'<p {P}>From go-live on 4 January, Capture and Access\'s Purchase Invoice Register are replaced by a new screen in the '
         f'SDI Intelligence portal: <b>SDI Purchase Stock Invoice Match Sage X3</b> - <a href="{URL}">{URL}</a>. It does what '
         'Capture does, on Sage X3: it reads each supplier invoice, matches every line to the delivery booked in and awaiting '
         'invoice, and creates the Sage X3 purchase invoice - <b>not posted</b> - for you to check and post. This email shows the '
         'old process and the new one side by side, how it works, exactly what you do each day, and what happens with anything '
         'that doesn\'t match. It is ready for you to test in SDI Mig now.</p>')

# ---- 1. old process
B.append(f'<h2 {H2}>1. Today: Capture and Access</h2>')
B.append(f'<p {P}>Your notes of 14 October, with your screenshots (the supplier\'s details blanked out). The example: PO '
         '5029998 for one BOX06 carton at 51.57, delivery note 23709, invoice 39766.</p>')
B.append(ol(["Purchasing raises the PO in Access and sends it to the supplier.",
             "Goods In books the delivery in against the PO (a voucher, with the supplier's delivery note number).",
             "The supplier emails the invoice PDF to the Accounts inbox or to Capture.",
             "Capture reads it and matches each line to the delivery's quantity awaiting invoice, at the PO price.",
             "A match goes into Access as a purchase invoice on hold (status H), linked to the delivery; anything else waits to be done by hand.",
             "Finance releases and posts it; it sits in the supplier ledger with the PDF."]))
B.append(img("a1_access_po", "Access: purchase order 5029998 - BOX06, 1 ordered at 51.57, delivered and accepted 1, invoiced 0."))
B.append(img("a2_capture", "Capture: the invoice PDF and what Capture read - supplier, invoice 39766, order 5029998, VAT, net, gross, and the line."))
B.append(img("a3_access_invoice", "Access: the purchase invoice on hold (status H), the line linked to voucher 2610010010 and delivery note 23709."))
B.append(img("a4_access_ledger", "Access: the supplier ledger after posting - analysis code 135000 and delivery reference 23709."))

# ---- 2. new process
B.append(f'<h2 {H2}>2. From 4 January: the same process on Sage X3</h2>')
B.append(table(["Step", "Today (Access + Capture)", "From 4 January (Sage X3 + the new screen)"], [
    ["1. Purchase order", "Access PO", "Sage X3 purchase order (POH-...) - raised by Purchasing as now"],
    ["2. Goods booked in", "Access delivery (voucher) + delivery note", "Sage X3 <b>purchase receipt</b> (PTH-...) - Goods In types the supplier's delivery note on it"],
    ["3. Invoice arrives", "Accounts inbox / Capture", "Saved in the PL Invoices folder as now (or uploaded on the screen)"],
    ["4. Read the invoice", "Capture", "The screen reads it (Claude, an AI reader) - same fields, any supplier's layout"],
    ["5. Match each line", "Capture: to the delivery awaiting invoice, at the PO price", "The screen: to the Sage X3 receipt awaiting invoice, at the PO line's net price - and checks it isn't in Sage X3 already"],
    ["6. Invoice on hold", "Access makes it, status H", "<b>Create in Sage X3</b> on the screen makes the Sage X3 purchase invoice, <b>not posted</b>, each line against its receipt"],
    ["7. Release and post", "Finance, in Access", "Finance, in Sage X3 - as now"],
    ["8. Ledger", "Access supplier ledger + PDF", "Sage X3 supplier account"],
]))
B.append(img("e2_results", "The new screen: every invoice read, with its result - Matched, Created in Sage X3, Check, No PO, Not read - and the reason. (Test copy, made-up supplier.)"))

# ---- 3. where the invoices are saved and read from
FOLDER = r"\\sdi-dc01\shareddata$\Shared\Finance\Purchase Ledger\PL Invoices"
B.append(f'<h2 {H2}>3. Where the invoices are saved - and where the screen reads them</h2>')
B.append(ul([
    f"<b>Save every supplier invoice PDF where you do today:</b> <b>{FOLDER}</b>, in the same folders as now. That includes "
    "the ones that arrive in the Accounts inbox. Invoices that go to Capture today need to come to the Accounts inbox from go-live "
    "(point those suppliers, or Capture's mailbox, at it) and be saved in the same folder.",
    "<b>The screen reads them from that folder</b> - it shows its year / month folders, you tick the PDFs (or <b>Tick the newest "
    "10 not read</b>) and press <b>Read ticked</b>. It only reads: it never moves, renames or deletes a file there.",
    "<b>Or drag the PDFs onto the screen</b> (or <b>choose files</b>) - read straight away and kept on the server "
    "(C:\\ProgramData\\SDI\\LiveOrders\\PurchaseInvoices). This works today, for testing too.",
    "<b>The one thing IT does:</b> give the server's account <b>SDI-APP01$</b> read-only access to that folder. Until then the "
    "screen shows a copy of the folder kept on the server, refreshed by James.",
    "Each PDF is read <b>once</b> and kept by its fingerprint - opening the screen again, or re-saving the same PDF, never reads "
    "it twice. What was read is kept on the server; the PDFs are never emailed or put anywhere else.",
]))

# ---- 4. technical
B.append(f'<h2 {H2}>4. How it works - built on Sage X3\'s own API</h2>')
B.append(img("e0_arch", "The whole process, step by step: reading, matching, and creating the invoice in Sage X3 on Finance's click."))
B.append(ul([
    "<b>Reading the PDF - Claude</b>, an AI model run by Anthropic. It reads the page as a person would (scans too) and returns the "
    "supplier, VAT number, invoice number and date, PO numbers, delivery note numbers, currency, net, VAT, gross and every line "
    "(part, description, quantity, unit price, discount, value). Nothing is set up per supplier. It is told to leave a field blank "
    "rather than guess, and the PDF is always shown beside what was read. Each PDF is read once and kept.",
    "<b>Sage X3's data - read-only.</b> The portal keeps a copy of Sage X3's purchase order lines, <b>receipts</b> (each delivery, "
    "with the supplier's delivery note and how much is already invoiced), purchase and supplier invoices, suppliers and invoice "
    "types - read in full once a day and kept current every 5 minutes. Reading never changes anything in Sage X3.",
    "<b>Matching - SDI's own program rules, not AI.</b> The same invoice and the same Sage X3 data always give the same answer, "
    "with every reason listed. The rules are Capture's: the PO number; the supplier; each line to its PO line (part code, "
    "description, price); the price equal to the PO line's net price (to the penny); the quantity no more than is <b>awaiting "
    "invoice</b> on the receipts - booked in, less returned, rejected and already invoiced, the oldest delivery first, or the one "
    "whose delivery note is on the invoice; the currency; the totals and VAT; and not already in Sage X3.",
    "<b>Creating the invoice - Sage X3's own API</b>, through the same connection the Estimate screen uses to save estimates into "
    "Sage X3. Only on a Matched invoice, only when you press the button and type the invoice number, once only, and never posted. "
    "Sage X3 fills in the rest from the supplier and the receipt (payment terms, due date, tax, accounts). The invoice type is "
    "worked out from Sage X3 itself: its standard invoice type, INV - Invoice (never the go-live load's \"Migrated\" types).",
    "<b>Safety:</b> it creates nothing on its own; it can't change or delete anything in Sage X3; posting stays with Finance in "
    "Sage X3; every attempt is logged with who, when, what was sent "
    "and Sage X3's answer.",
    "<b>Before go-live</b> the screen also understands old Access PO numbers (5xxxxxx) that suppliers keep quoting, through the "
    "legacy-number register built at each load.",
]))
B.append(f'<h3 {H3}>Sage X3\'s own API - no database access, no import files, no screen-scraping</h3>')
B.append(ul([
    "Everything the screen reads from Sage X3, and the one thing it writes, goes through <b>Sage X3's official web API</b> - the "
    "GraphQL API of <b>Sage X3 Services</b> (the API layer Sage ships with Sage X3 v12, the same one Sage's own newer web pages "
    "and integrations use), on SDI's Sage X3 site: endpoint <b>X3ERPV12_SDIMIG</b> for SDI Mig, <b>X3ERPV12_ACUX3</b> for We are "
    "SDI.",
    "It signs in as a Sage X3 <b>connected application</b> (Sage X3 Administration &gt; Authentication &gt; Connected "
    "applications): a client ID and secret issued by Sage X3, and every request carries a short-lived signed token (a JWT, valid "
    "for under 5 minutes). Sage X3's own user rights apply on top: the reading connection's Sage X3 user has enquiry rights only.",
    "<b>Two separate connections:</b> a <b>read-only</b> one (its code refuses anything but queries) for everything the screen "
    "shows, and a <b>write</b> one - the same one the Estimate screen saves estimates into Sage X3 with - used only for "
    "<b>Create in Sage X3</b>.",
    "<b>Field names come from Sage X3 itself:</b> the API publishes its own schema, and the screen's fields were taken from it on "
    "SDI's Sage X3 (purchase orders, purchase receipts and their lines, purchase invoices, supplier invoices, suppliers, invoice "
    "types) - nothing is guessed.",
    "<b>Reads:</b> <i>x3Purchasing.purchaseOrderLine</i>, <i>purchaseReceipt</i> and <i>purchaseReceiptLine</i>, "
    "<i>purchaseInvoice</i>, <i>x3Finance.supplierInvoice</i>, <i>x3MasterData.supplier</i>, <i>x3PurchasingData."
    "purchaseInvoiceType</i> - in full once a day, then only what has changed, every 5 minutes (Sage X3's own change stamp).",
    "<b>The write:</b> <i>x3Purchasing.purchaseInvoice.create</i>. Sage X3 runs its own business rules on it exactly as if the "
    "invoice were entered on its screen - its checks, its defaults from the supplier and the receipt, its numbering - and links "
    "each line to its receipt line, as when you invoice a receipt by hand. Sage X3's API offers no update or delete of a purchase "
    "invoice, so the screen can only ever add one, never change or remove anything.",
    "<b>Nothing touches Sage X3's database directly</b> - no SQL, no import files, no custom code inside Sage X3. Sage X3 stays in "
    "charge of its own data and rules.",
    "<b>Reading the PDF:</b> Anthropic's Claude API (model <i>claude-opus-5-5</i>), given the PDF as a document and a fixed list "
    "of fields to return (structured output), so the answer always comes back in the same shape.",
    "<b>Where it runs:</b> the SDI Intelligence portal on SDI's server SDI-APP01; 74 automated tests check every rule; every "
    "create is logged with who, when, what was sent and Sage X3's answer.",
]))
B.append(img("e1_ready", "The Ready? panel: everything the screen depends on, with a tick or the reason - including the receipts and invoices read from Sage X3, and the invoice type it creates with."))

# ---- 4. exact steps
B.append(f'<h2 {H2}>5. Exactly what to do each day</h2>')
B.append(ol([
    f"Save each supplier invoice PDF in <b>{FOLDER}</b>, as today (section 3).",
    f'Open <a href="{URL}">{URL}</a> (or <b>SDI Purchase Stock Invoice Match Sage X3</b> in the portal menu). Choose '
    '<b>We are SDI</b> at the top (SDI Mig for testing).',
    "Glance at the <b>Ready?</b> panel - every tile should be green. Anything amber or red says what's wrong (tell James).",
    "<b>Read the new invoices:</b> in <i>1 · Pick invoices</i>, open the month's folder, press <b>Tick the newest 10 not read</b> "
    "(or tick them), then <b>Read ticked</b> - or drop PDFs on the upload box. Each takes 10-60 seconds; the bar shows progress. "
    "(Once the background reader is switched on, this happens by itself every 15 minutes.)",
    "In <i>2 · Matched against Sage X3</i>, click the <b>Matched</b> tile. For each one: open it, check the PDF against what was "
    "read and the step 6 table, press <b>Create in Sage X3 - not posted</b> and type the invoice number. It shows <b>Created in "
    "Sage X3</b> with Sage X3's number.",
    "In <b>Sage X3</b>, open the purchase invoice the screen created - <b>Open it in Sage X3</b> on the screen goes straight to it, "
    "or <b>Purchasing &gt; Invoices</b> - check it and <b>post it</b>, as you release and post in Access today. Then mark it "
    "<b>Done</b> on the screen.",
    "Click the <b>Check</b> tile and work through each one using the table in section 6 - mark it <b>Query</b> (with a note: who "
    "you asked) or <b>Done</b>. A Check that was waiting for Goods In turns <b>Matched</b> by itself once the delivery is booked: "
    "the screen re-checks against Sage X3 every time you look.",
    "Then the <b>No PO</b> and <b>Not read</b> tiles, the same way (section 6).",
    "At the end of the day, the <b>Work</b> tiles show what's still To do or on Query; <b>Excel (CSV)</b> downloads the list with "
    "every reason, status and note if you want a record.",
]))
B.append(img("p7_matched", "A Matched invoice: each line beside its Sage X3 PO line and the receipt (delivery) it matched, with the delivery note - and below, the Sage X3 invoice it will create."))
B.append(img("p10_create_button", "Create in Sage X3 - not posted: the invoice type and exactly what will go into Sage X3."))
B.append(img("p11_created", "After creating: Sage X3's number for the new purchase invoice, not posted, with who and when."))

# ---- 5. non-matches and errors
B.append(f'<h2 {H2}>6. Anything that doesn\'t match, and errors - what you see and what to do</h2>')
B.append(f'<p {P}>Nothing is ever dropped or hidden. Every invoice read stays on the list with its result; the <b>Why</b> column '
         'and the invoice\'s <b>Why it needs a look</b> box give every reason in plain words; the PDF is beside it; and the '
         '<b>work status</b> (To do / Query / Done, with a note, who and when) is shared by everyone who opens the screen.</p>')
B.append(table(["Result / reason on the screen", "What it means", "What to do"], [
    ["<b>Matched</b>", "Every line found on the PO at its price, against deliveries booked in and awaiting invoice; totals right; not in Sage X3 already", "Create in Sage X3, then post it in Sage X3"],
    ["<b>Check</b>: price x on the invoice, y on the PO", "The supplier has charged a different price", "Query the buyer or supplier. If the PO is corrected in Sage X3 it turns Matched by itself; or enter it by hand in Sage X3. Mark Query / Done"],
    ["<b>Check</b>: the goods aren't booked in yet", "No receipt in Sage X3 for that PO line", "Ask Goods In to book the delivery (with the supplier's delivery note). It turns Matched by itself"],
    ["<b>Check</b>: n invoiced, only m awaiting invoice", "Invoiced for more than has been delivered (or part is invoiced already)", "Query the supplier - part delivery or over-charge"],
    ["<b>Check</b>: already invoiced (delivery note ...)", "That delivery has been invoiced already - likely a duplicate", "Don't pay it twice: query the supplier, mark Done with a note"],
    ["<b>Check</b>: already in Sage X3", "Sage X3 already has an invoice from this supplier with this number (including ones entered in Access before go-live)", "A copy - mark Done"],
    ["<b>Check</b>: read twice", "The same invoice is in two PDFs", "Mark the copy Done"],
    ["<b>Check</b>: carriage isn't on the PO", "A carriage / delivery charge the PO doesn't have", "As Finance's carriage rule: enter by hand in Sage X3, or query"],
    ["<b>Check</b>: the part isn't the PO line's / matches no PO line", "A different or extra item", "Query the buyer"],
    ["<b>Check</b>: currency, supplier or VAT number differs", "The invoice doesn't belong with that PO as it stands", "Query"],
    ["<b>Check</b>: lines don't add up / net + VAT / VAT rate", "The supplier's maths - or a misread", "Compare with the PDF; <b>Read again</b> if it was misread; else query the supplier"],
    ["<b>Check</b>: only partly readable", "A poor scan", "Read again, or enter it by hand in Sage X3"],
    ["<b>Check</b>: credit note", "Credit notes aren't matched yet", "Enter it by hand in Sage X3"],
    ["<b>No PO</b>", "No PO number on the invoice, or not in Sage X3 (old Access PO not in the register; goods booked in on Access before go-live; a service or utility bill)", "Find the PO with the buyer; for pre-go-live deliveries, post against the received-not-invoiced accrual; non-PO invoices by hand in Sage X3"],
    ["<b>Not read</b>", "Not an invoice (a statement, a remittance), or couldn't be read", "Nothing for a statement or remittance - mark Done; otherwise Read again or enter by hand"],
    ["<b>Sage X3 didn't create it</b> (after pressing Create)", "Sage X3 refused - its own reason is shown, e.g. the invoice is already there, or a setting missing", "Nothing was created. Act on Sage X3's reason (or tell James) and press Create again; or enter it by hand. Every attempt is logged"],
]))
B.append(img("p3_detail", "Check: the price differs from the PO, 10 invoiced but only 6 booked in and awaiting invoice, and carriage not on the PO - every reason listed."))
B.append(img("e3_nopo", "No PO: the invoice shows no PO number - find the PO, or handle it by hand."))
B.append(img("e4_notread", "Not read: a statement, not an invoice."))
B.append(img("e5_refused", "Sage X3 refused to create it: Sage X3's own reason is shown on the invoice, and nothing was created (test copy)."))
B.append(img("p4_work", "Working through the list: To do / Query / Done with a note, shared by everyone, with who and when - and the Work tiles to filter."))

# ---- 7. In Sage X3
B.append(f'<h2 {H2}>7. What you see in Sage X3</h2>')
B.append(ul([
    "<b>Goods In</b> books each delivery in <b>Purchasing &gt; Receipts</b>, against the PO, typing the supplier's delivery note "
    "in <b>Packing Slip</b>. Each receipt line then shows how much of it is invoiced - that's what the screen reads as \"awaiting "
    "invoice\".",
    "The screen creates a normal Sage X3 <b>purchase invoice</b>, not posted, in <b>Purchasing &gt; Invoices</b>: the supplier, "
    "their invoice number and date, the currency and totals, each line against its receipt and PO line. You check it there and "
    "post it, as you release and post in Access today; once posted it is on the supplier's account, ready to pay when due.",
    "<b>Invoices the screen can't create</b> (a Check you've resolved, No PO, credit notes) are entered by hand in the same "
    "<b>Purchasing &gt; Invoices</b>, invoicing the receipt(s) as usual - the screen still gives you everything read off the PDF "
    "and the reasons beside it.",
    "<b>Purchasing &gt; Enquiries &gt; Invoices</b> and <b>&gt; Receipts</b> list them; on the screen, each receipt and each "
    "created invoice has an <b>open in Sage X3</b> link straight to the record.",
]))
B.append(img("x1_receipt", "Sage X3 (SDI Mig): Purchasing > Receipts - where Goods In books a delivery. 1: the supplier's delivery note; 2: each line against its PO line; 3: how much of it is invoiced - what the screen reads; 4: Sage X3's own match."))
B.append(img("x2_menu", "Sage X3: the Purchasing menu - Receipts (Goods In), Invoices (purchase invoices, entered by hand or created by the screen, checked and posted) and Enquiries > Invoices / Receipts."))

# ---- 7. testing
B.append(f'<h2 {H2}>8. Testing it now, in SDI Mig</h2>')
B.append(ol([
    "Ask Goods In to book 3-5 real recent deliveries in <b>SDI Mig</b> as Sage X3 receipts, against POs that are in SDI Mig, "
    "typing the supplier's delivery note number.",
    f"Open <a href=\"{URL}\">{URL}</a>, choose <b>SDI Mig</b>, and read those suppliers' invoices.",
    "Check each result is what you'd expect; for a Matched one, press <b>Create in Sage X3</b>.",
    "Find the invoice in Sage X3 (SDI Mig), check it, post it - and send James a screenshot of it in Sage X3 for this email's "
    "section 6.",
    "Also read a mix of other recent invoices - big and small suppliers, a scan or two - and check what was read against each "
    "PDF. (Before go-live, invoices whose goods were booked in on Access show \"not booked in yet\"; <b>test mode</b> in the "
    "Ready panel compares with the PO quantity instead, for trying the reading and matching on those.)",
    "Send James anything that looks wrong - the file name, what's wrong and a screenshot - or add it to the Tracker.",
]))

# ---- 8. questions
B.append(f'<h2 {H2}>9. The rules we need from Finance</h2>')
B.append(f'<p {P}>The screen applies Capture\'s rules as your notes describe them. To finish them (if you\'re not sure of one, '
         'Ethan at Acuity can help):</p>')
B.append(ol([
    "Capture's tolerance today: must price and quantity match exactly, or is a difference allowed (how much)?",
    "If the invoice's delivery note isn't the one Goods In booked, should that stop the match, or just be noted?",
    "Will Goods In type the supplier's delivery note on every Sage X3 receipt?",
    "Who releases and posts, and are there value limits or approvals?",
    "Goods booked in on Access before go-live but invoiced after: post them against the accrual?",
    "Carriage: only when it's on the PO, or accepted up to a limit?",
    "Invoices with no PO (services, utilities): how are they handled and coded?",
    "Credit notes: what are they matched to?",
    "Foreign currency: which exchange rate?",
    "VAT: reverse charge (EU) and imports?",
    "The due date: the supplier's terms or the invoice's?",
    "Volumes: how many invoices a month, and how many match first time today?",
    "About 427 supplier VAT numbers that came across from Access are made up - when will Finance replace them?",
]))
B.append(f'<p {P}>The full user guide is attached (the <b>User guide</b> button on the screen opens it too); the '
         '<b>Architecture</b> button shows the technical detail.</p>')
B.append(f'<p {P}>Thanks,<br>James</p>')

html = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, '
        'initial-scale=1"><title>Purchase invoices on Sage X3 - email</title></head>'
        f'<body style="margin:0;padding:16px;background:#ffffff;color:#1a1a1a"><div style="max-width:760px;margin:0 auto">'
        + "\n".join(B) + "</div></body></html>")
OUT.write_text(html, encoding="utf-8")
print(OUT, round(len(html) / 1e6, 2), "MB")
