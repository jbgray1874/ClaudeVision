# How Access SupplyChain's commercial invoice works today (reference only)

These queries are **not** a data source for the portal. They were run once, read-only, to learn how today's Access
commercial invoice is built, so that the portal's screen can do the same **on Sage X3** (as Live Orders and
Estimate → X3 do). Nothing in the portal reads Access.

What they showed (1 Dec 2026):

- **The report:** Access's commercial invoice reads `dbo.UDEF_COMMERCIAL_INVOICE`. That's the open sales-order lines (ordered > invoiced, not type SBAR) with these fields:
  - customer PO, part, description;
  - commodity code (part record), country of origin (part analysis field 5), weight per (part record), line price;
  - customer VAT no;
  - Metal / Joinery / Acrylic flags, which give "Materials used".
- **Report options:** one "From pick note number", number of pallets, shipped by, raised by, EORI, Incoterms. Reason for sale (Point of Sale Goods), the footer, CPC 10 00 001 and 25 kg per pallet are fixed.
- **A pick note** is one sales order, one row per line (`SO_PICKNOTE`). The quantity is the picked / despatched quantity.
- **"From pick note number"** gathers the customer's picked, not-yet-invoiced pick notes. The 21 Sep sample = pick notes 40015356 + 40015386. The customer's earlier, already-invoiced pick note isn't on it.
- **Price:** the order-currency price (`COR_FOREIGN_PRICE`, always per 1). `COR_PRICE_PER` is the GBP equivalent.
- **Addresses:** the delivery address is the order's delivery record; the invoice address, VAT no and default Incoterms (DDP) come from the customer record.
- **Customs data on the open lines:** of 2,201, these are missing:
  - commodity code on 1,852;
  - origin on 2,008;
  - weight on 1,824.
  Most of those lines are likely home orders that never need a commercial invoice.

| File | What it found |
|---|---|
| `find_commercial_invoice_query.sql` | The report's view and the fields it uses |
| `check_pick_fields.sql`, `check_pick_rule.sql`, `check_pick_rule2.sql` | Where pick notes live, the quantity, the price, the "From" rule, the address fields |
| `find_pick_number.sql` | Not needed in the end |
| `check_access_saves_invoice.sql` | Whether Access keeps anything when it prints a commercial invoice: the report's source (a view stores nothing), any table with columns like EORI / pallets / shipped by / raised by / Incoterms, and when such tables were last written. Names and counts only. Best run just after Lee prints one. |
| `commercial_invoice_access.sql`, `commercial_invoice_open_picks.sql` | The same logic written out as queries, as a precise record of the rules to rebuild on Sage X3 |
