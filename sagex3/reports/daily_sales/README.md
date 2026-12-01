# Daily Sales & Invoice Report – rebuilt on Sage X3 only (REP-26)

The Finance spreadsheet `Daily Sales & Invoice Report Automated.xlsx` was taken apart on 29 Nov 2026 and rebuilt
as code. **It runs on Sage X3 only** (James, 1 Dec: "in the same way we've built the solutions for Sage X3 ONLY, this
needs also to be a Sage X3 only solution"). Like Live Orders and Estimate → X3, it reads Sage X3 read-only (We are SDI
and SDI Mig in test, live X3 from go-live) and **never reads Access**. Today's spreadsheet and its Access queries were
studied only to learn the rules; the queries are kept in `access_reference/` as that record. The old Access document
numbers show beside X3's from the legacy-number register, which is built from the migration files, not from Access.

**Proof:** `daily_sales.py prove` rebuilds the Summary from the workbook's own tabs. It matches all **160 figures to
the penny**: the current month by report line, the totals, the cumulative outstanding row, the three months ahead
and the five headline figures.

No customer names, forecast or rebate figures are in this folder. They live in the private settings file on the
server (`C:\ProgramData\SDI\daily_sales.json`). Rebates are **finance only**.

## 1. What the spreadsheet does

| Tab | Source (SQL Server `SDILive`, read-only Power Query) | Filter | Notes |
|---|---|---|---|
| OS Orders | `dbo.UDEF_AOI_OUTSTANDING_SALES_ORDERS_V2` | none | Open order lines. **Sales Year / Sales Month = the customer date** (checked: every row). Del Status `IN PROGRESS` or `DNI` (part delivered) |
| Invoiced | `dbo.UDEF_SALES_HISTORY_VIEW_V2` | `[Period year]='C' AND [Year]=2026` | NET Value = **Adjusted Nett** (Nett is dropped). Type INV / CRN / JNL. Period = the invoice date's month |
| DNI | `dbo.UDEF_DNI` | `[Del Status]='DNI'` | Delivered, not yet invoiced |
| POR_TBL | `dbo.POR_TBL` | `POR_ORDER_DATE > 1 Jan 2026` | PO lines with SO / project / WO links; adds Delivery Status (Fully Received / Part Delivered / Outstanding) |
| SO PIVOT | pivot of OS Orders | – | OS Value by customer and SO, by customer-date month |
| Summary | formulas | – | below |
| Instructions | text | – | the daily refresh and the month-end copy |

**Summary.** It has one row per *report line* (an account manager or key account). Each figure is a `SUMIFS` on the
**Account Manager** label, with Excel wildcards (`XX*`) and no case.

| Column | Rule |
|---|---|
| Forecasted Sales (FROZEN) | typed in; the months ahead link to the SharePoint forecast workbook (`[1]Sheet1!$N$23..`) |
| Loaded Sales | OS Orders OS Value with Sales Year/Month = the month **+** Invoiced NET Value with Period = the month |
| Estimated Customer Rebates | typed in daily by Finance (**finance only**) |
| Invoiced Sales | Invoiced NET Value, Period = the month |
| Delivered Not Invoiced | DNI OS Value, Del Year/Month = the month |
| TOTAL SALES | Invoiced − rebates |
| AM GROSS SALE | Invoiced + rebates |
| SDI Non Sales Income | Invoiced lines labelled `EXCLUDE` |
| Cumulative outstanding | −(OS Orders already delivered, `DNI`, customer date up to the month) and −(all DNI) |

**Further rules:**
- The reporting month is this month from its first working day (Mon–Fri), otherwise last month.
- The months ahead show Loaded, estimated rebates and Loaded less rebates. In the next calendar year (JAN 27,
  FEB 27) Loaded is open orders only: the Invoiced tab holds this year's invoices only.
- Headline figures:
  - **Total Sales YTD** = closed months' TOTAL SALES + this month's.
  - **Sales Loaded YTD** = closed months' (Loaded − rebates) + this month's.
  - **Sales Forecast FY** = closed months' AM gross less non-sales income + this month's and the rest of the year's
    forecast.
  - **Sales Loaded FY** = Loaded YTD + the year's months ahead less rebates.
  - **Loaded Vs Budget FY** = Sales Loaded FY − the budget (J1).
- **Month end:** someone copies the month and pastes it as values into the history block, before the first working
  day of the next month. **The rebuild does this itself.** Every run keeps that month's figures
  (`months_access\month_YYYY-MM.json`), so a closed month is frozen automatically.

**Things in the spreadsheet for Finance to confirm** (none changes a figure today):
1. *Sales Forecast FY* (F5) takes off a typed **112**. It looks like a typing slip. The proof includes it; the
   report leaves it out until Finance says what it is for.
2. The year **2026 is typed into two queries** (Invoiced, POR_TBL). In January they must be edited, or the
   spreadsheet keeps reading 2026. The rebuild takes the year as a setting.
3. The "TB Check" cells (column J) on some history blocks point at odd cells, e.g. `J949` and `K12`.
4. The same Account Manager label appears in capitals and in mixed case. `SUMIFS` ignores case, and so does the
   rebuild.
5. The forecast only updates when the SharePoint forecast workbook is open in Excel desktop.

## 2. The Sage X3 equivalent

Recommended: **our own report**, in the same pattern as Live Orders. It reads X3 through the read-only GraphQL
connection and writes the same workbook (Summary and the four tabs), with an extra column per tab for the old
Access number. The logic is the proven code above, so X3 and Access can be compared figure by figure.

| Tab | X3 source | Status |
|---|---|---|
| OS Orders | sales order lines (`x3Sales.salesOrderLine`, pulled for Live Orders) – remaining qty × price, month of the requested delivery date | **built** (X3 field for "invoiced on the order line" to confirm, for Del Status) |
| Invoiced | sales invoice lines (an `x3Sales` invoice node) | **node name to confirm** – `x3_api.py schema invoice` on the server |
| DNI | delivery lines not yet invoiced (`salesDelivery` node) | **node name to confirm** – `x3_api.py schema deliver` |
| POR_TBL | purchase order lines (`x3Purchasing.purchaseOrderLine`, pulled for Live Orders) | **built** (SO / WO / project links to confirm) |
| Account Manager | X3 has no such label. Each X3 customer's report line comes from the **account manager mapping** (MIG-AM, SCRUM-373: X3 code → label), taken in on the page (`daily_sales.py labels`), until X3 holds the sales rep and report line on the customer itself. Customers not in it count as unassigned | **built** |
| Forecast, rebates, budget | the private settings file. `daily_sales.py config` reads them from today's spreadsheet | **built** |

## 3. The Access numbers – how they are kept

X3 gives every migrated open **sales order, purchase order and works order a new number**: SOHNUM, POHNUM and
MFGNUM are blank in the load files. Open **customer and supplier items keep the number we load**: Document = the
Access order number; Source document = the Access invoice number.

1. **No Access save-down** (1 Dec: Sage X3 only). The old numbers come from the migration's own files.
2. **Legacy-number register (straight after the go-live load):**
   - `sagex3/migration/scripts/legacy_numbers.py build --run <run folder> --x3 <X3 pull>` pairs each Access
     document with the X3 document the load created.
   - It pairs on what both sides hold, and says how each pair was made:
     - sales orders: customer, order date, customer ref, lines and quantity;
     - purchase orders: supplier, date, lines and quantity;
     - works orders: product, quantity and start date, from the MFG guide's *Access reference* tab.
   - Open items go in as loaded. Anything not paired is listed, never guessed.
   - `legacy_numbers.py find <number>` looks up either number.
3. **The X3 report** shows *Access SO Number*, *Access PO Number* and *Access Inv No* beside X3's own numbers, from
   the register.

**Better still (asked of Acuity, not assumed):** carry the Access number into X3 on each migrated document. Options
are the order header text (`*71`, blank today) or a reference field. Then X3 itself would show it (Q8 asks the same
for works orders).

**Cut-over point (Claire / Charlotte):** the open sales order load carries *ordered less delivered*. So anything
**delivered in Access but not invoiced by the cut-over has no delivery in X3 to invoice from**. It must be invoiced
in Access before the final extract, or listed and handled by hand in X3. The DNI tab is that list.

## 4. In the portal – the Daily Sales section (29 Nov)

The **Daily Sales** menu item sits under Estimate → X3. Its page (`daily_sales_page.html`) and endpoints
(`sdi-intelligence-backend/daily_sales_routes.py`, `/api/daily-sales`) follow Estimate → X3:

1. **Set it up:**
   - Drop today's workbook; the page checks the rules against it (160 figures, to the penny), then **take its
     forecast, rebates and budget** into the private settings. Reports are never built from it.
   - **＋ Add the account manager mapping** (MIG-AM workbook): each X3 customer's report line.
2. **Build the report** from Sage X3: **We are SDI** (the default) or **SDI Mig**. Every report is kept and listed.
3. **Look through it:**
   - Summary, months ahead and past months (click one for its lines);
   - the four data tabs, searched on the server (Invoiced runs to 13,000+ rows);
   - the **Access numbers** lookup;
   - **⬇ Download workbook**.

The page also has 📖 **User guide**, with **Ask the guide**, and 🏗 **Architecture**: the shared page, which now covers
Daily Sales.

**Finance only.** The portal has one shared key and no per-person sign-in, so every figure also needs the **Finance
passcode**:
- The page asks for it and keeps it only in that browser tab.
- The server keeps only a salted PBKDF2 hash, `DAILY_SALES_PASS_HASH`, written by
  `add_live_orders_to_portal.py --finance-passcode`, which asks for it (typed twice, hidden).
- Five wrong tries lock it for a minute.
- Reports and the dropped-in spreadsheets stay on the server (`DS_RUNS`), not on a shared drive.

## 5. How to run (server, blue admin PowerShell)

```powershell
& "C:\Program Files\Python310\python.exe" C:\SDI_X3\repo\sagex3\reports\daily_sales\daily_sales.py prove "<the spreadsheet>"
& "C:\Program Files\Python310\python.exe" C:\SDI_X3\repo\sagex3\reports\daily_sales\daily_sales.py config "<the spreadsheet>"
& "C:\Program Files\Python310\python.exe" C:\SDI_X3\repo\sagex3\reports\daily_sales\daily_sales.py labels "<the account manager mapping.xlsx>"
& "C:\Program Files\Python310\python.exe" C:\SDI_X3\repo\sagex3\reports\daily_sales\daily_sales.py x3 --env uat --out "<folder>" --register C:\ProgramData\SDI\legacy_numbers\legacy_numbers.csv
```

**Reference only** (`access_reference/`): `daily_sales_access.sql` (the spreadsheet's four queries) and
`daily_sales_view_definitions.sql` (the views' own code: OS Value price and currency, where Account Manager comes
from, what *Adjusted* Nett adjusts). They record today's Access rules so the X3 report follows them; nothing runs them.
