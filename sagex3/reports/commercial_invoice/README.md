# Commercial Invoices (REP-27, Jira SCRUM-366)

A portal screen (**Commercial Invoices**, under Estimate → X3) that makes one commercial invoice for **several sales
orders / pick notes**. Access SupplyChain's report takes one pick note only.

## How it's used

1. **Pick notes:** type them one per line, or with commas. A range is written as `40015360-40015365`. The chips show
   which were found.
2. **Shipment details:**
   - invoice no (the first pick note by default), collection date, raised by, number of pallets and pallet weight;
   - shipped by, Incoterms (DDP by default), EORI;
   - materials used, reason for sale;
   - delivery, invoice and consignee addresses;
   - the customs statement / bank lines printed at the foot.
   - The EORI, shipped by, Incoterms, materials, reason and statement are **remembered per customer**, so the next
     invoice for that customer starts with them.
3. **Lines:**
   - Each line shows its pick, SDI SO, customer PO, part, commodity code, origin, quantity, weight and value.
   - **Carriage** lines start unticked (James, 1 Dec: left off by default; Lee to confirm).
   - The same customer's other picked, not-yet-invoiced pick notes are offered under the pick notes (Add all, or one by one).
   - A missing commodity code, origin, weight or value can be typed in for this invoice. Untick a line to leave it off.
   - **Checks:**
     - stop: more than one customer, or no lines;
     - warn: several delivery addresses, mixed currencies, missing customs data, no EORI.
4. **Preview / print:** the invoice in the Access layout, laid out better. **Print / save as PDF** gives A4 landscape.
5. **Make the invoice:** it's saved as a PDF, an Excel copy and its data in **K:\Logistics\Commercial Invoices** (below).
6. **Past invoices:** search every invoice made (invoice, pick note, sales order, customer, customer PO, part; dates
   made; real / test), open one to reprint it, or download its PDF or Excel.

The gross weight is the lines' weight plus pallets × pallet weight. The 21 Sep Access sample: 6,127 kg + 33 × 25 kg =
6,952 kg.

## Where invoices are kept (1 Dec)

James: "K:\Logistics\Commercial Invoices - set it up". `ci_store.py` keeps each invoice twice:

| Where | What |
|---|---|
| **K:\Logistics\Commercial Invoices** (`CI_SHARE`, the network path `\\sdi-dc01\shareddata$\Shared\Logistics\Commercial Invoices`; services don't see K:) | Each invoice's **PDF**, **Excel** and data (.json). `Test\` holds everything made before go-live (Demo, SDI Mig, We are SDI); from go-live, real invoices go in a folder per year. A running list, `Commercial invoices list.xlsx` (`... - test.xlsx` in `Test\`), is rebuilt with every invoice made. |
| The server (`CI_RUNS`) | The same, plus the printable page (.html). The portal lists and searches these, so Past invoices is quick and works even if K: is down. |

- **The PDF** is made on the server from the same layout as the preview (`ci_store.doc_html`: one layout for screen, PDF and print), with Microsoft Edge in headless mode. It uses its own temporary profile, and only that one process is ever stopped. If Edge is missing or fails, the invoice is still made, the printable page goes to K: instead, and the page says so.
- **If K: can't be reached**, the invoice is kept on the server and the page says so. The next invoice made copies anything missing (20 at a time). `python ci_store.py sync` copies all of them; `python ci_store.py status` checks K: and Edge.
- **Access SupplyChain** isn't touched. Whether Access itself keeps anything when it prints a commercial invoice: `access_reference/check_access_saves_invoice.sql` (read-only; names and counts only).

## Where the lines come from

**Sage X3, not Access** (James, 1 Dec). Like Live Orders and Estimate → X3, this screen replicates today's Access process on Sage X3. Today's Access invoice was studied read-only (the `access_reference/` folder and its README) to learn the rules:
- a pick note is one sales order;
- one pick note gathers the customer's picked, not-yet-invoiced lines;
- the price is in the order currency;
- commodity / origin / weight / materials come from the part;
- the delivery address comes from the order; the invoice address and Incoterms come from the customer.

| Source | State |
|---|---|
| Sage X3 (read-only, as Live Orders) | **Built 1 Dec, on We are SDI (`CI_X3_ENV`, default uat).** "Find" pulls the pick tickets, their lines, deliveries and delivery address lines fresh, and once a day the customers, products (commodity code, weight), customer addresses and ship-to addresses. Price, currency and customer PO come from Live Orders' sales order lines; materials from Live Orders' routes (M / J / A work centres). EORI and VAT come from the customer; Incoterms from the delivery, else the ship-to address. **Country of origin isn't in X3's product data** (SCRUM-374): it shows as missing. Pick ticket numbers may carry letters (X3's format to confirm with Lee); a range is two plain numbers. |
| Demo | Made-up lines, to try the screen. Includes a carriage line and two "other pick notes". |

## Files

| File | What |
|---|---|
| `commercial_invoice.py` | Pick-note parsing (numbers and ranges, at most 500), the sources, the invoice (totals, checks), the Excel |
| `ci_store.py` | Where invoices are kept (server + K:), the PDF, the running list, the Past invoices search |
| `commercial_invoice_page.html` | The screen (copied into the portal by `add_live_orders_to_portal.py`) |
| `sdi-intelligence-backend/commercial_invoice_routes.py` | `/api/commercial-invoice` (portal key) |
| `access_reference/` | Reference only: how today's Access invoice is built (read-only queries and findings) |
| Server: `CI_RUNS` | The invoices made (json, Excel, printable page, PDF), and `shared.json` (which are on K:) |
| `K:\Logistics\Commercial Invoices` (`CI_SHARE`) | The team's copy: PDF, Excel, data; `Test\` until go-live; the running list |
| Server: `CI_SETTINGS` (`C:\ProgramData\SDI\commercial_invoice.json`) | **Private, not in git:** the statement / bank lines, and each customer's last EORI and shipment details |

Nothing here writes to Access or Sage X3.
