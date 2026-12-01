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

| Source | State |
|---|---|
| Access SupplyChain (read-only) | **Written 1 Dec** from `UDEF_COMMERCIAL_INVOICE` and the `check_pick_*.sql` results. `commercial_invoice_access.sql` gives the lines of the pick notes typed:
  - a pick note is `SO_PICKNOTE.SPCK_NUMBER`: one sales order, one row per line;
  - the quantity is the despatched, else confirmed, else picked quantity;
  - the unit value is `COR_FOREIGN_PRICE` in `COR_CURRENCY` (priced per 1);
  - from the part record: commodity code, origin (PMA_ANAL_FIELD5), weight, and Metal / Joinery / Acrylic, which give "Materials used";
  - the delivery address is the order's `CORDEL`; the invoice address, VAT no and default Incoterms (`CUS_DEL_TERMS`) are the customer's `CUS_TBL`.
  `commercial_invoice_open_picks.sql` finds the same customer's **other pick notes, picked and not yet invoiced** (last 90 days), which the screen offers to add. That's how Access's own invoice works from one "From pick note number": the 21 Sep sample = pick 40015356 + 40015386. Both need the read-only SQL connection (`SDI_SQL_CONN`, as Daily Sales). Tested with a stand-in driver, not yet on SDILive |
| Sage X3 | After go-live: pick tickets / deliveries (node names to confirm) |
| Demo | Made-up lines, to try the screen |

## Files

| File | What |
|---|---|
| `commercial_invoice.py` | Pick-note parsing (numbers and ranges, at most 500), the sources, the invoice (totals, checks), the Excel |
| `commercial_invoice_page.html` | The screen (copied into the portal by `add_live_orders_to_portal.py`) |
| `sdi-intelligence-backend/commercial_invoice_routes.py` | `/api/commercial-invoice` (portal key) |
| `find_commercial_invoice_query.sql` | Read-only: finds the Access report's query and its fields |
| Server: `CI_RUNS` | The invoices made (json + Excel) |
| Server: `CI_SETTINGS` (`C:\ProgramData\SDI\commercial_invoice.json`) | **Private, not in git:** the statement / bank lines, and each customer's last EORI and shipment details |

Nothing here writes to Access or Sage X3.
