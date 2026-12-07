# Estimate → Sage X3 converter (EST-10, Jira SCRUM-210)

This is how the converter works and how to embed it in the estimating portal.

## 1. What it does

`est_to_x3.py` reads **one estimate workbook** exactly as the estimator saved it. There's no macro and no copy and paste. It writes the **Sage X3 import files** in the same templates and format as the data-migration files (`;`-separated, cp850, CRLF):

| File | X3 template | When |
|---|---|---|
| `<part>_ZSDIITM.txt` / `.xlsx` | ZSDIITM: the product | **Always** (20 Nov, James). If the part is already in X3, X3 rejects that line on import (expected) |
| `<part>_YA00408BOM.txt` / `.xlsx` | YA00408BOM: the bill of materials | Always |
| `<part>_ZSDIROU2.txt` / `.xlsx` | ZSDIROU2: the route | Always |
| `<part>_YITC.txt` / `.xlsx` | YITC: the standard cost (30 Nov) | **New part only**, with a unit cost. One line in the migration's 12-column layout: `I;S01A;<part>;1;1;<year>0101;<year>0101;<year>1231;<fiscal year no.>;<unit cost>;100;<unit cost>`. MATCST = MATLEVCST = the estimate's unit cost per unit. A part X3 already has keeps its cost |
| `<part>_CHECKS.xlsx` | – | Always: Notes (result), Checks, BOM read, Route read |

- The `.txt` files are what X3 loads (Usage → Imports, TEST first: ZSDIITM, then BOM, then route, then the cost).
- **Why a fourth template (30 Nov):** X3 keeps a product's standard cost in its own record (product-site costs), not on the product, BOM or route. A new part with no cost line has no cost in X3, so it gets the YITC file. The template code is a setting, `X3_COST_TEMPLATE` (default `YITC`, as the migration's cost load): check it in X3 under Usage → Imports/exports → Import/export templates.
- The `.xlsx` files are the same data, for people to read.
- **Nothing is written into Sage X3.** Stage 2 sends the files through the X3 API once Acuity provide API access.

**Proved (13 and 16 Nov):** on Tim's Gift Card Header estimate (rev B), the route is identical to Access's route for the same part, and the BOM has the same 8 components. Re-running on the original `.xls` gives byte-identical files.

## 1a. In the SDI Intelligence portal: Estimate → X3 (20 Nov 2026)

The portal has an **Estimate → X3** page (menu, under Live Orders):
1. Drop an estimate (.xls or .xlsx) and press **Generate the X3 files**.
2. The page shows **READY TO LOAD / NOT READY**, the counts, and the same views as the workbook: Estimate → X3 (every cell, where it lands, how it's worked out), BOM file, Route file, Product file, **Cost file** (30 Nov), Checks.
3. Download the **write-up workbook** (`<part>_estimate_to_SageX3.xlsx`, modelled on the 16 Nov write-up of Tim's Gift Card Header) and, once READY, the load files (or a zip), with the load order: product → BOM → route → cost.
4. Every run is kept (EST_RUNS): click an earlier run to see it again.

How it hangs together:
- `est_x3_page.html` (the page) → `sdi-intelligence-backend/estimating_routes.py` (`/api/estimate-x3`, portal key) → `est_run.py` (a subprocess, with the portal's `EST_PYTHON`) → `est_to_x3.build()` + `est_workbook.write()`.
- **Product list = Sage X3's own:** the newest `products.json` from the X3 pull (`X3_EXPORT_DIR`, refreshed daily by Live Orders), or `EST_PRODUCTS`. The migration ZSDIITM file still works.
- **Old .xls:** read with **xlrd** (`python -s -m pip install xlrd`), no LibreOffice needed; LibreOffice is the fallback. Tested byte-identical on Tim's estimate.
- Installed by `add_live_orders_to_portal.py` (with Live Orders) and, on the server, `deploy_live_orders_server.ps1`.
- **Saved estimates (20 Nov):** a READY run is saved in `K:\Operations\Reporting\SageEstimates\<part>_<date>_<time>` (load files, write-up, and `run.json` so it can be reopened). The page reads the folder back after each run and shows "✓ checked: 4 files in the folder". The **📂 Saved estimates** button lists every folder (newest / oldest / by part, search, filter in X3 / not loaded): **Open** shows it on the page again, **Files** lists each file with **Preview** (load files and workbooks shown in the page, no Excel) and **Download**, and **Copy path**. Folders saved before 21 Nov have no `run.json`: Open shows their files only.
- **Load into Sage X3 (20 Nov):** under a READY result, **1. Check against Sage X3** (a dry run: reads X3, writes nothing) then **2. Load into Sage X3** (type the part code to confirm). `estimating_routes.py` runs `sagex3/integration/x3_api/x3_load.py` - see its README section 4:
  - **test company only** (the -trn site, endpoint X3ERPV12_SDIMIG), refused in code for anything else;
  - **create-only:** product → BOM → route → cost, each skipped if X3 already has it (the cost goes only with a product created in the same publish); never an update or delete;
  - stops at the first refusal, with X3's message; logged in the run (`x3_load.json`, copied to the saved folder) and `x3_load_history.jsonl`; shown as **IN X3** in both lists.
  - Until the write connection is set up, the box says it isn't switched on and the files are loaded by hand (Usage → Imports, TEST first).

## 2. Files and folder layout

Keep this layout. The converter finds `common.py` and `work_centres.csv` by relative path.

```
sagex3/
  estimating/
    est_to_x3.py        the converter (library function + command line)
    est_app.py          a small web page around it (optional)
    README.md           this file
  migration/rebuild/
    common.py           shared rules: X3 code rule (product_code), X3 file writer (write_load), workbook helpers
    work_centres.csv    Access department -> X3 work centre (LASM -> MMAC002, FOLD -> MMAC001, ...)
```

## 3. Requirements

- **Python 3.10+** and **openpyxl** (`pip install openpyxl`).
- **LibreOffice** (`soffice` on the PATH), only for old `.xls` estimates. The converter turns a `.xls` into `.xlsx` in a temp folder (values kept). A `.xlsx` estimate doesn't need it. On Windows, add `C:\Program Files\LibreOffice\program` to the PATH.
- **The current X3 product list.** Use the latest ZSDIITM product file from the migration (`ZSDIITM_products_MAPPED.xlsx`, sheet "Data with Headings"), or an X3 product export in the same layout. It's used:
  - to check every component exists;
  - to see if the part already exists;
  - to find the sheet-steel product by gauge and size, from Description 2 / 3, e.g. "2500 x 1250 x 1.5mm CR4".

  Refresh it from X3 regularly (Acuity question B13: a scheduled product export).

## 4. Three ways to run it

### a) Library call (best for embedding in the portal)

```python
import sys
sys.path.insert(0, r"C:\ClaudeVision_X3\sagex3\estimating")
import est_to_x3

res = est_to_x3.build(
    est_path=r"C:\uploads\<estimate>.xls",
    out_dir=r"C:\portal\runs\20261116-0905_<part>",
    products_path=r"C:\portal\master\ZSDIITM_products_MAPPED.xlsx",
    parent=None,             # override the part code (e.g. "IMPORT"); None = take it from the estimate
    category="FGML",         # X3 category for a NEW part
    rev_in_code=False,       # IMPORT layout only: put the revision in the part code
    sheet_material="CR4",    # material assumed for sheet steel (template has no material column)
)
```

`build()` returns a dict:

```python
{
  "code":  "XX-0000001",        # X3 part code
  "new":   False,               # True = ZSDIITM written (part not in X3)
  "bom":   8,                   # BOM lines written
  "ops":   9,                   # route operations written
  "stop":  0,                   # STOP checks: if > 0 the result is NOT READY - do not load
  "warn":  0,                   # WARN checks: load allowed, but someone should look
  "files": ["XX-0000001_YA00408BOM.xlsx", "XX-0000001_ZSDIROU2.xlsx"],
  "checks": [["INFO", "H38", "Sheet 2500 x 1250 x 1.5mm CR4 -> SHEETMETAL11", "..."], ...]
}
```

- The `.txt` load files sit next to the `.xlsx` files in `out_dir`, with the same stem.
- **Raises `SystemExit("…")`** when there's no part code at all (no A63 / E5 and no `parent`). Catch it and show the message.
- **Files are still written when `stop > 0`,** so the user can see what was read. The portal must show **NOT READY** and must not offer them for loading.

### b) Command line

```
cd C:\ClaudeVision_X3\sagex3\estimating
python est_to_x3.py "<estimate.xls>" <out_dir> --products "<ZSDIITM_products_MAPPED.xlsx>" [--parent CODE] [--category FGML] [--rev-in-code] [--sheet-material CR4]
```

It prints, for example, `XX-0000001 (existing): BOM 8 lines, route 9 ops, 0 stop, 0 warn -> ...`, followed by any WARN / STOP lines.

### c) Web page (`est_app.py`)

```
set EST_PRODUCTS=C:\portal\master\ZSDIITM_products_MAPPED.xlsx
set EST_RUNS=C:\portal\est_runs          (optional; default estimating\runs)
python est_app.py                       -> http://localhost:8766
python est_app.py --host 0.0.0.0        -> on the SDI network (no login - keep it inside SDI)
```

| Route | What |
|---|---|
| `GET /` | Upload form, plus the list of past runs |
| `POST /run` | multipart/form-data. Fields: `estimate` (file, required), `products` (file, optional: a newer product list for this run), `parent`, `category`, `sheet_material`, `rev_in_code`. Redirects (303) to `/run/<id>`. |
| `GET /run/<id>` | READY / NOT READY, every check by cell, the BOM and route read, load order, download links |
| `GET /run/<id>/file/<name>` | One output file |
| `GET /run/<id>/zip` | All output files as a zip |

Every run is kept in `EST_RUNS/<timestamp>_<name>/` (the estimate, `out/`, `run.json`).

## 5. Embedding in the estimating portal (recommended)

1. **On "Send to Sage X3 (TEST)"** in the portal, save the uploaded estimate to a run folder and call `est_to_x3.build(...)` as in 4a. Run it in a worker or background task: a `.xls` conversion takes a few seconds.
2. **Show the result:**
   - `READY` if `stop == 0` (with a count of any WARN), else `NOT READY`;
   - the `checks` list as a table (level, estimate cell, check, detail);
   - the BOM and route read, from `<part>_CHECKS.xlsx` "BOM read" / "Route read", or from the `.xlsx` load files.
3. **Offer the `.txt` files** (and a zip) only when `stop == 0`. Show the load order: ZSDIITM, then YA00408BOM, then ZSDIROU2. When `new` is False, say *"part already in X3 – its ZSDIITM line will be rejected on import (expected); BOM and route load onto it"*.
4. **Keep every run:** the estimate, outputs, `run.json` with `res`, who ran it and when. That gives the audit trail.
5. **Stage 2 (later):** replace the download with a call to the X3 API (or submit to the X3 import folder). That needs Acuity's connected-app client ID / secret and an integration user (questions A1–A2, B14).
6. **Keep the product list current:** point `products_path` at the newest ZSDIITM file or the scheduled X3 product export.

## 6. What it reads from the estimate

The layout is detected automatically. The **estimators' template** has `H10 = "Part code"`, sheet **"Estimate"**:

| Estimate | Becomes |
|---|---|
| **A63** part code (first labour line) | X3 product code. Code rule: upper case; spaces, `&`, `( )`, CHAR(160) removed; `. / _` → `-`. So `A&B-0000001` → `AB-0000001`. |
| D4 description, D5 drawing, G5 rev | Product description / Description 2. These are only written if the part is new. |
| D6 quantity, M59 material, M103 labour | Shown on Notes only; **not loaded** (the quantity comes from the sales / works order) |
| **G6 unit cost** | A **new** part's standard cost: the YITC file, MATCST = G6 per unit (30 Nov). Not loaded for a part X3 already has |
| **Rows 11–25** standard materials: H code, K qty per unit, L scrap | BOM line: component H, link qty K. Scrap is **not loaded**, because the X3 template has no scrap column. |
| **Rows 28–35** wire: H code (gauge table), K qty | BOM line |
| **Rows 38–48** sheet steel: E parts, H gauge, I × J sheet, K parts per sheet | The X3 sheet is found by (I, J, H) + material (CR4 default). Link qty = E ÷ K. Rows on the same sheet are **added**. |
| **Rows 51–58** other sheet: C description, D qty, J per sheet | Code is taken from the description's first word (**WARN**: the template has no code column) |
| **Rows 63–102** labour: C operation, D description, G Access dept, H qty/unit, I rate/hour, L set-up | Route operation 5, 10, 15…: work centre = `work_centres.csv[G]`, set-up = L, **run minutes/unit = 60 ÷ I × H**, routing 10, site S01A, time unit 2 (minutes) |

**Dave's IMPORT layout** (IMPORT.xls, with the X3 columns: component B/I, link qty C, X3 work centre R, run minutes Q) is recognised and read too. Its part code is the drawing number in E5, and the revision is in H5; the unit cost is H6.

**The Part No. box** (6 Dec, Dave): in any layout, a box labelled **Part No.** (or Part Number, Part Code, Parent Part, Part #) in the header rows 1-8 gives the part code. The value is the first filled cell to the right of the label, up to four columns along. The **Drawing No.** and **Rev** boxes are then the SDI drawing number and revision. They go in the product's Description 2 as `Drg <drawing> Rev <rev>` (30 characters at most, else just the revision, with a WARN), until the ZSDIITM import has Sage X3's SDI Drawing Number / SDI Revision Number columns. A labelled box left blank stops the run with a message, unless a part code is typed on the page. With no Part No. box an estimate is read exactly as before (tested: the same files for the Gift Card, compact and DAVE4 estimates).

**Below the label** (7 Dec, Dave: "CELL A5 for the PARENT PART"): when nothing is to the right of the label, the cell under it is the value (DAVE5: `PARENT PART` in A4, `DAVE4` in A5).

**Several-part estimates** (7 Dec, Dave's answers and DAVE5). Every line read (standard materials, wire, sheet steel, other sheet, labour) carries its **column-A code**. A code that isn't the parent's is a **sub-part**. Its lines become its own BOM and route, and it is its own product: same category as the parent, Description 2 `Sub-part of <parent>`, and Description 1 from its last labour line without the operation (`BASE FULL ASSY - Rivet` → `BASE FULL ASSY`). Lines with the parent's code, or none, are the parent's. The parent's BOM lists the sub-parts as ordinary lines (code in H, qty in K), and those components aren't "not a product in X3": they are made in the same load.
- *When it applies:* the template layout, with two or more column-A codes other than the parent's, or one that is also on a BOM. Every single-part estimate gives byte-identical files (tested: Gift Card, Dave's compact MS- estimate).
- *Quantities (Dave, 7 Dec: "IT WILL NEED TO DIVIDE THE LABOUR QTY BY THE NUMBER OF SUB PARTS ON THE BOM"):* a sub-part's lines are per parent unit, as the estimate costs them. Its material quantities and run times are divided by how many of it the parent uses: the quantities on the BOM lines naming it, before any division. Set-up stays (per batch). E.g. DAVE4SUB19 (DAVE4 × 2): its sheet 0.008913 → 0.004457, its laser run 0.15 → 0.075 min.
- *Column-A typos:* a sub-part on no BOM whose code is close to one that is (`difflib`, 0.8; DAVE6's DAVESUB3 / DAVE4SUB3) is a STOP ("did you mean …?"), not a new product.
- *Files:* one file per template with every part. The sub-parts come first, in the parent's BOM order, then the parent; BOM line and operation numbers restart for each part. YITC is for the parent only, because the estimate's unit cost is the whole assembly's. Sub-part costs are an INFO for now (X3's cost roll-up, or by hand: to agree with Marc).
- *Checks:*
  - **STOP:** several parts but no parent code (box or page); a part on its own BOM; more than 150 operations in any one part's route.
  - **WARN:** a sub-part on no BOM; a sub-part with no materials or no labour; lines with no column-A code in a several-part estimate.
  - A DELIVERY / carriage line with no code is a **WARN** (not on the BOM), not a STOP.
- *Loading* (`x3_load.py` / `x3_soap.py`): one plan record per part per template. Through the import templates (We are SDI), **one import per template** carries every part's lines: every product, then every BOM, then every route, then the cost. So each sub-part exists before the parent's BOM names it. Each part is then read back and checked on its own, and a problem on any part stops the load before the next template. On SDI Mig (GraphQL) it is one create per part, in the same order.
- *Tests:* `python test_several_parts.py` uses a made-up three-part estimate and a fake X3.

**The compact estimate** (30 Nov, Dave's: `G10 = "Part code"` and an "Operation" heading in column B) is recognised and read too. C3 customer, C4 description, **C5 drawing = the part code**, F5 revision, C6 quantity, **F6 unit cost**. Materials under "Bill of Materials (Per Unit)": code G, qty J/K/L. Labour under "Operation": B operation, C description, F department, G qty, H rate, K set-up. If neither block gives a line, the result is **STOP** ("Nothing was read"), never READY.

## 7. Checks (`checks` list / CHECKS.xlsx)

| Level | Examples | Effect |
|---|---|---|
| STOP | component not in X3; no X3 sheet for that size / gauge / material; Access department with no X3 work centre (e.g. OVEN); quantity 0; no part code | `stop > 0` → **NOT READY**, don't load |
| WARN | component marked "DONT USE" in X3; other-sheet code taken from a description | Load allowed; someone should look |
| INFO | code rule applied; sheet picked (with the other materials available); scrap not carried; repeated component quantities added; part new or existing | For information |

## 8. Open points (affect the rules, not the code)

- **Sheet material:** the template has no material column, so CR4 is assumed. Asked of Tim / Dave.
- **Codes:** other-sheet codes, wire gauges with no code, and FIXING49 ("DONT USE") are with Dave / James Ryan.
- **Acuity – answered by Marc, 30 Nov:**
  - **Cost template:** YITC is right for a new product's standard cost; 2027 is fiscal year 4 (the code counts on from 3 for 2026).
  - **Product-site:** SDI has one site, so ZSDIITM creates the product-site (S01A) with the new product. No separate load.
  - **Phantoms:** create the phantom with ZSDIITM, category **PHANT**; the parent's BOM line stays a normal component. The page now offers PHANT: run the phantom's own estimate first, then the parent's estimate lists its code.
  - **New base materials:** made by hand in X3 first, with their standard cost, before an estimate uses them. The STOP ("not a product in X3") stays.
  - **Existing BOM / route:** an import updates it. Publish only does that when **Also update Sage X3** is ticked; otherwise a different BOM or route is shown as "differs" and left as it is.
  - API access (A1–A2, B14).
- **Dave's import macros:** not yet seen (IMPORT.xls has none). Asked for, as a cross-check that no step is missed.
