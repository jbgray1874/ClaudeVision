# Where the go-live costs and stock values come from in Access Supply Chain (18 Dec 2026, SCRUM-414)

Every figure below is read from Access (SQL Server database `SDILive`) by a read-only query in `sagex3/migration/sql/`
or `sagex3/migration/rebuild/sql/`, then turned into the Sage X3 files by a script in `sagex3/migration/scripts/`.
Nothing is edited by hand. Each query is run again from a fresh Access extract at cut-over.
Access part codes become Sage X3 product codes by the build's single rule (`rebuild/common.py`, `product_codes`).

## 1. Products, categories and customer-owned parts

| What | Access source | Logic |
|---|---|---|
| Products, descriptions, units, stock / purchase / sales activity | `ASC_PMA_TBL` (part master), `STK_STOCK`, `ASC_LOT_TBL` and order tables, via `rebuild/sql/extract_products.sql` | One Sage X3 product per Access part, in the layout of Acuity's product file (ZSDIITM). |
| Customer-owned flag | `ASC_PMA_TBL.PMA_OTHER_FIELD` = `CO`, `CO MTC` or `CO GM` (`sql/customer_owned_parts.sql`) | Customer-owned → category FGSL, no BOM, no route, cost £0, stock £0 (`scripts/amend_acuity_set.py`). |

## 2. BOMs and routes

| What | Access source | Logic |
|---|---|---|
| BOM lines | Product extract, BOM grid (`rebuild/sql/extract_products.sql`) | Parent, component and quantity per unit (YA004BOMP). Customer-owned parents are removed. |
| Route operations | `ASC_PLN_TBL`: `PLN_PART_ONLY`, `PLN_OP`, `PLN_WORK_CENTRE`, `PLN_WORK_STATION`, `PLN_SET_UP_TIME` (minutes per batch), `PLN_RUN_TIME` (minutes per `PLN_PER` units). Read via `migration.vw_ROU` in `rebuild/sql/extract_routes.sql`. | One Sage X3 operation per Access operation (ZSDIROU2). Access work centres are mapped to Sage X3 work centres by `rebuild/work_centres.csv`. Placeholder routes ("route to clear down", 99,999.999 minutes) are kept with no time (set-up 0, run 0.0001), because Sage X3 won't take a works order on a product with no route. |

## 3. Material cost (James Ryan's field)

| What | Access source | Logic |
|---|---|---|
| Standard material / purchase cost | `ASC_PMA_TBL.PMA_COST_MAT` ÷ `PMA_COST_MAT_PER` when that is above 1. This is the first cost box on page 2 of Item Maintenance. Read by `sql/standard_material_cost.sql`. | It goes on every cost line of the product (2026 and 2027): Material Cost = Material Cost Level, at quantity 100 (YITC). Customer-owned products stay at £0. Where the field is 0 or empty, Acuity's existing cost is kept and the product is listed. Script: `scripts/apply_standard_material_cost.py`. |
| Labour held on the part | `ASC_PMA_TBL.PMA_AV_LABOUR` (rolled-up labour) and `PMA_AV_THIS_LABOUR` (this level's labour) | These are 0 for the parts checked (`sql/made_labour_check.sql`). Access does not hold labour against the part. |

## 4. Labour on made products (FGML)

**What Access holds on its stock lots.** `ASC_LOT_TBL` has `LOT_COST_EACH` (material), `LOT_LAB_COST_EACH`, `LOT_OHD_COST_EA` and `LOT_OTHER_COST_EA`. Across all 7,047 lots in stock these come to £3,408,485.38 material, £15,647.62 labour, and £0 for both overhead and other. So the lots carry almost no labour (`sql/made_labour_per_unit.sql`).

**Where the month-end stock report's labour comes from.** Its "Labour Value" (£721,272.08 on 18 Dec) is calculated by two of Access's own views. `sql/access_lot_labour.sql` prints their definitions and reads them.

- **`UDEF_LOT_LABOUR_COST_DETAIL`.** For each lot in `ASC_LOT_TBL` it:
  - explodes the lot's part through every BOM level, using `UDEF_ASC_V_BOM_EXPLOSION_VIEW` (`MasterPart`, `OwnedPart`, `QuantityUsed`, `BoMLevel`);
  - joins each owned part's route operations from `ASC_PLN_TBL`;
  - joins the work-station rate from `ASC_WCS_TBL` (`WCS_WC`, `WCS_WS`, `WCS_COST` per hour).
- **Calculation for each operation:**
  - set-up cost = `PLN_SET_UP_TIME / 60 × WCS_COST`
  - run cost = `(PLN_RUN_TIME / PLN_PER) × QuantityUsed × LOT_PHYSICAL / 60 × WCS_COST`
  - labour = set-up cost + run cost
- **`UDEF_LOT_LABOUR_COST_SUMMARY`.** Sums the detail per lot.
- **Effect.** Set-up is charged in full to every lot, so labour per unit depends on lot size.

**Work-station rates.** These are `ASC_WCS_TBL.WCS_COST`, read by `sql/access_work_station_rates.sql`. There are 39 rates; examples:

| Work station | Rate per hour |
|---|---|
| LASM | £68.19 |
| FOLD | £40.47 |
| P/C | £355.43 |
| PACM | £28.56 |
| WELD | £41.77 |

**Standard for a made product.** Material is James Ryan's field. Labour is added by `scripts/add_labour_and_manufacturing.py`:

| Case | Labour added |
|---|---|
| Made product in stock (440) | Access's own labour per unit: the summary view's labour ÷ quantity, over the product's lots. |
| Made product not in stock (2,566) | Route time × the work-station rate (`ASC_WCS_TBL`) for the operation's work centre. Set-up is spread over 100, and labour rolls up through made and phantom components in the BOM. |
| Product with a placeholder route (28) | None. Access's figure for these comes from the 99,999-minute route. |
| Made product with no material field (503) | None added. Acuity's existing standard is kept; it already includes labour. |

Labour is added into Material Cost (= Material Cost Level), as the original cost import did.

## 5. Stock file (YA004SMR) at cut-over

Built by `scripts/run_transactions.py` from `ASC_LOT_TBL`: one line per lot with `LOT_PHYSICAL > 0`. Prices are set in this order:

1. **Lot price.** `LOT_COST_EACH + LOT_LAB_COST_EACH + LOT_OHD_COST_EA + LOT_OTHER_COST_EA`.
2. **£0 lots.** Simon's decisions (`ref/stock_values.csv`).
3. **Material field.** James Ryan's field, where the product has one.
4. **Made products (FGML).** Priced at the go-live standard (material + labour) from the set Acuity loads, held in `ref/golive_set`. Sage X3 posts standard-costed stock at its standard, so the file carries exactly the value Sage X3 will post.
5. **Customer-owned.** Priced at £0.

## 6. General ledger (for Finance's cut-over journal)

These balances are read from Access's nominal ledger at 30 Nov 2026 (`sql/access_stock_gl_balances.sql`):

| Account | Balance |
|---|---|
| 139000 Receipt of Stock | £4,083,250.26 |
| 132100 Work in Progress (labour in stock) | £106,961.13 |
| 132000 Work in Progress (works orders) | −£99,594.58 |

Labour enters the GL only through the monthly "Stock Movement – Labour" journal. That journal is not the route × rate calculation behind the stock report, so the GL's labour and the stock labour differ.
