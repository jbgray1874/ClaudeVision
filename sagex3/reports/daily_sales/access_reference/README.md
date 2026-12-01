# How today's Daily Sales spreadsheet reads Access (reference only)

These queries are **not** a data source. The Daily Sales report runs on **Sage X3 only** (James, 1 Dec), like Live
Orders, Estimate → X3 and Commercial Invoices. They were written to learn exactly how Finance's spreadsheet gets its
figures from Access today, so the Sage X3 report follows the same rules. Nothing in the portal runs them.

| File | What it records |
|---|---|
| `daily_sales_access.sql` | The spreadsheet's four Power Query tabs as SQL: OS Orders, Invoiced, DNI, POR_TBL (and the customer cross-reference) |
| `daily_sales_view_definitions.sql` | The three Access views' own code: the OS Value price and currency, where the Account Manager label comes from, what Adjusted Nett adjusts |

Found since: the Account Manager label is the customer's CRM field `UserSort1` (1 Dec, MIG-AM). In Sage X3 it becomes
the customer's sales rep and report line (SCRUM-373).
