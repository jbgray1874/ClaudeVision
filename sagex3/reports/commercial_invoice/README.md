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
5. **Make the invoice:** it's kept with an Excel copy and listed under "Invoices made", where it can be opened and
   printed again.

The gross weight is the lines' weight plus pallets × pallet weight. The 21 Sep Access sample: 6,127 kg + 33 × 25 kg =
6,952 kg.

## Where the lines come from

**Sage X3, not Access** (James, 1 Dec). Like Live Orders and Estimate → X3, this screen replicates today's Access process on Sage X3. Today's Access invoice was studied read-only (the `access_reference/` folder and its README) to learn the rules:
- a pick note is one sales order;
- one pick note gathers the customer's picked, not-yet-invoiced lines;
- the price is in the order currency;
- commodity / origin / weight / materials come from the part;
- the delivery address comes from the order; the invoice address and Incoterms come from the customer.

| Source | State |
|---|---|
| Sage X3 (read-only, as Live Orders) | **Next.** X3's pick tickets / deliveries, their order lines, the products (commodity code, country of origin, weight) and the customers (addresses, Incoterms, EORI). The X3 data names are to be found with `x3_api.py schema` on the server. The customs details must be in X3 first: SCRUM-374 (MIG-CI). |
| Demo | Made-up lines, to try the screen. Includes a carriage line and two "other pick notes". |

## Files

| File | What |
|---|---|
| `commercial_invoice.py` | Pick-note parsing (numbers and ranges, at most 500), the sources, the invoice (totals, checks), the Excel |
| `commercial_invoice_page.html` | The screen (copied into the portal by `add_live_orders_to_portal.py`) |
| `sdi-intelligence-backend/commercial_invoice_routes.py` | `/api/commercial-invoice` (portal key) |
| `access_reference/` | Reference only: how today's Access invoice is built (read-only queries and findings) |
| Server: `CI_RUNS` | The invoices made (json + Excel) |
| Server: `CI_SETTINGS` (`C:\ProgramData\SDI\commercial_invoice.json`) | **Private, not in git:** the statement / bank lines, and each customer's last EORI and shipment details |

Nothing here writes to Access or Sage X3.
