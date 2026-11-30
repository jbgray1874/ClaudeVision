# ClaudeVision — SDI Intelligence Estimating Engine

Automated pipeline for extracting data from PDF + DXF technical drawings and
producing structured, priced estimates for SDI's sheet-metal / fabrication work
(display fixtures). The engine derives estimate **inputs** from the drawings and
populates the estimators' own workbook template, which then calculates the
priced estimate.

## What it does

### Component-owned manufacturing evidence and allowances

Generic rules in `owned_component_manufacturing.py` read an exact component's own
MATERIAL callout, retain its full grade/specification, and propose the normal sheet
or board manufacturing route. They do not dispatch on a customer, product number,
folder name or price. Higher-ranked CAD/DXF/human evidence, existing component
dimensions, explicit buy/by-others decisions and piece quantities are preserved.
Numeric supplier stock/drawing duplicates merge only on an unambiguous own-sheet
PART NO.; no fuzzy description matching is used. A unique unresolved assembly stock
line plus a unique disconnected assembly sheet in the submitted product may also
join provisionally. That decision is recorded separately, not asserted as an exact
title-block identity; ambiguous candidates are never falsely joined.

Two labelled CUT axes can supply a flat. Where no blank exists, the largest two
distinct standalone body dimensions can supply a **provisional envelope allowance**,
excluding MATERIAL stock sizes and title-block text. It is flagged as inference,
not a measured flat, and must be confirmed against the DXF before quotation.
The scan also separates printed horizontal/vertical dimension annotations on an
owned PDF, retaining its hash and page. They can replace an identified stock-sheet
size or weak assembly envelope, not accepted DXF/model/human geometry. Both the
active top-level and nested blanks change together, with displaced readings audited.
Excessive unmeasured drawing-layout cutting is budgeted from the component outline,
explicitly counted holes and `config.UNREAD_PROFILE_ALLOWANCE_FACTOR` (1.25) for
unread internal detail. This is a provisional cutting allowance, not a measured
contour; real CAD contours and piece quantities remain unchanged.

A named wet-coat schedule costs every pass at the ordinary shop area/rate labour
model, with a setup per distinct stage, without multiplying physical pieces. Its
consumables are separate, labelled **provisional house-budget lines**, not supplier
quotes. `config.NAMED_WET_FINISH_CONSUMABLES` states the current assumptions:
8 m2/litre coverage, 15% waste, GBP 25/litre. These are budgeting assumptions, not
published market prices, and do not certify specialist/fire-rated coating performance.
Confirm coverage, exact grade and actual tin prices before a firm quotation.
For an unread raster GA with raw-board members and no known finish,
`config.RASTER_BOARD_FINISH_BUDGET` permits a labelled provisional primer/base/top
budget, not a transcription of unread ink. An owned raw-board sheet that specifies
spraying but no coat count uses `config.UNCOUNTED_SPRAY_FINISH_BUDGET` (primer and
colour). Known no-finish/pre-faced/bought-in/human decisions are not replaced.
Finish consumable children must not turn a fabricated raw-board panel into an
assembly that loses its material and CNC cost. Own sprayed raw-board specifications
also do not inherit laminate from generic border notes. Specialist coating approval
and contradictory thickness notes remain estimator decisions, not certified facts.

Offline saved-evidence preparation accepts optional `--owned-text <decision.json>`
alongside the existing `--identity-aliases`, `--scope-basis` and `--allowances` inputs.
The `owned_manufacturing_text.v1` decision names each existing `source_pdf_name`,
`page_number`, reviewed `text` and nonempty `basis`. It is never auto-discovered;
raw reader text is preserved, and conflicting page identities are refused. The
prepare tool still requires a **new output file** and never prices, submits, deploys
or overwrites a completed result. Integration alone changes no saved workbook,
price, tracker cell, service, runner or queued job.

### TTI drawing rows and explicit brief fallback

The drawing pricer holds a row carrying a drawing reference when no resolved pack is
available. `--drawings-only` requires a resolved pack, not merely a nonblank drawing cell.
`--allow-drawing-reference-fallback` explicitly permits the legacy labelled brief-only
route for a drawing-reference row; it is off by default and never overrides
`--drawings-only`. Prefer `tti_concept_batch.py` for authorised no-pack concepts because
it reads Excel in-cell pictures. A live lookup failure is not proof that Design has no
drawings. The report's `pack_lookup` preserves the direct lookup's observations.
This guard does not approve or reprice existing results, and changes no concept-batch code.

`python -B tools/diagnose_tti_four_packs.py --output <report.json>` records the four
disputed references' live Design/Prototype discovery without staging, CAD applications,
service calls, workbook updates or estimate submissions. Run it from a review checkout
with share access. Discovery errors remain errors, not missing-pack conclusions.

- Extracts text and geometry from engineering drawings (PDFs + flat DXFs)
- Identifies parts, materials, thickness, dimensions, holes, folds, finishes and BOM lines
- Assigns manufacturing routes that **follow the material family** (metal / board / tube / bought-in)
- Prices material, labour and bought-in items from the catalogue / historical DB
- **Derives genuinely or flags honestly** — never fabricates a price (see *Principles*)
- Produces structured JSON and populates the estimators' Blank Estimate Workbook
- Emits deliverables: client quote HTML, job report HTML, LLM extract JSON (audit trail)
- Prepares data for pricing and RAG (historical lookup)

## Source waterfall

Data is taken from the most reliable source available, **per datum** — not per file — in
this order:

0. **SolidWorks native** *(reliability 1.0)* — the model itself: flat blank and sheet gauge
   from the sheet-metal cut list, bend count and radius, applied material, full-depth
   assembly BOM quantities. See `tools/solidworks/README.md`.
1. **DXF geometry** — exact blank size, bends, cut length, holes
2. **Deterministic PDF reads** — labelled title-block fields, BOM tables, drawing facts
3. **Whole-document LLM extract** — cross-checked against (2); drives geometry only for
   PDF-only parts with no DXF

Each layer fills only what the layer above left empty. Where two layers both have a value
and they disagree, the disagreement is **flagged on the part** — a native/DXF blank
mismatch over 10% by area, or a material the model and the title block do not agree on.

Where no measured geometry (DXF *or* native flat pattern) covers the fabricated parts, the
**credibility gate** computes a provisional total but marks it *not reportable* rather than
presenting it as a quote. A part the model names a material for but yields no blank, mass
or section is flagged as *cost not derivable* — never left as a £0 line that reads as free.

## How a job actually runs

Every source writes into **one shared list of part records** (`manufacturing_writeup.parts`).
Nothing costs anything until that list is complete. The order below is the order in
`file_scan._finalize_scan_summary`, and it *is* the waterfall — each stage can only fill
what the stages above it left empty.

| # | Stage | Module | What it contributes |
|---|-------|--------|---------------------|
| 1 | Render + read every PDF page | `pdfplumber`, `PyMuPDF` | page text, vector geometry |
| 2 | Classify pages, pool the BOM | `file_scan`, `document_builder` | one part record per BOM line |
| 3 | Deterministic title-block read | `extractor_patterns`, `drawing_facts` | material, finish, thickness, weights |
| 4 | Normalise | `json_normaliser` | material → costable family |
| 5 | **DXF augmentation** | `dxf_reader`, `drawing_job_merge` | measured flat blank, bends, cut length, holes |
| 6 | **SolidWorks native** | `source_connectors/solidworks` | cut-list flat, gauge, bends, BOM qty, finish, mass |
| 7 | Whole-document LLM extract | `llm_full_extract`, `source_connectors/llm_full_job` | fills gaps only; never overrides 5 or 6 |
| 8 | Knowledge base / corrections | `learning_engine` | prior corrections for known parts |
| 9 | Provisional geometry | `geometry_inference` | dimensions for parts with none — every value flagged |
| 10 | **Costing** | `estimator.estimate_document` | material + labour + routes |
| 11 | Credibility gate | `estimator` | withholds the headline if too little rests on measured data |
| 12 | Workbook, then read back | `wb_populate`, `wep_readback_from_xlsx` | Excel computes; its totals are stamped back as authoritative |

### Where SolidWorks fits, and where it does not

**The estimating pipeline never opens SolidWorks.** COM lives only in
`tools/solidworks/sw_native_analyse.py`, which is run by hand on a licensed Windows seat
and writes `_sw_native_extract.json`. Stage 6 above only ever *reads that JSON*, so the
estimate runs on any machine — and a **PDF-only job never touches the SolidWorks API at
all**. No extract file, no effect; the job runs on PDF + DXF exactly as before.

*(The `win32com` you will find inside `src/` is **Excel** COM — used to read the workbook's
own computed totals at stage 12. Unrelated to SolidWorks.)*

**What the analyser interrogates**

| Read | Used for |
|------|----------|
| `.SLDASM` | full-depth component BOM — part numbers, quantities, assembly structure |
| `.SLDPRT` | material, feature tree (bends, holes, weldment, imported bodies), bounding box, sheet-metal cut list |
| `.SLDDRW` | opened, but its BOM tables currently return **0 rows** — see below |

**What it does not**

- **Drawing BOM tables.** The table API varies by SolidWorks version and our read returns
  nothing. This matters: the PDF's BOM — which carries the `BI-` stock codes — is rendered
  *from* that table, so it is the one place those codes exist in CAD. Open.
- **STEP / IGES / Parasolid.** Geometry only, no BOM, no material. Never a source.
- **DXF.** Handled by the separate DXF path (stage 5), not through SolidWorks.
- **Bought-in identity.** Model titles are `USB`, `M4 Male Grip Knob`; the BOM says
  `BI-SCREENCABLE`, `BI-KNURLEDKNOB`. Five of six carry no custom properties at all, so
  **no honest string rule bridges them** — it needs a mapping table or the drawing BOM.

### How the sources are reconciled

Per datum, not per file — one part can take its blank from a DXF, its finish from the
model and its weight from the drawing.

| Datum | Wins | Loser's value |
|-------|------|---------------|
| Flat blank | DXF, else SolidWorks cut list | native flat compared; >10% area difference **flagged** |
| Thickness | cut list, else DXF filename, else title block | board values under `MIN_BOARD_THICKNESS_MM` rejected outright |
| Material | stated on the drawing | native override only across a family boundary (metal ↔ non-metal); same-family disagreement **flagged**, drawing kept |
| Quantity | native assembly BOM | LLM roll-up used only where native has no row |
| Bends | cut-list `Bends`, else feature tree | a formed part whose bends cannot be counted is **flagged**, never assumed zero |
| Finish | printed on the drawing | model `Surface Treatment` added alongside, both kept |

Nothing is silently overwritten. Every value a lower layer contributes carries a
`review_flags` entry naming its source, and every disagreement between layers is recorded
on the part rather than resolved out of sight.

### What ends up in the JSON

The canonical job JSON keeps each source **separately** as well as the merged result, so
any number can be traced back:

- `manufacturing_writeup.parts` — the merged part records the estimate was built from
- `dxf_augmentation` — what matched, what did not
- `solidworks_native` — extract path, BOM, counts, and what was applied
- `llm_full_extract` — the transcribed source data, auditable against the drawing
- `estimate_summary.data_sufficiency` — whether the headline is reportable
- `workbook_equivalent_pricing` — Excel's own totals, stamped back at stage 12

The workbook is the authority on the final figure. `wb_populate` writes formulas; Excel
computes them on load; `wep-readback` reads the real totals back into the JSON so the
spreadsheet, the quote and the report cannot drift apart.

## Project layout

| Path | Purpose |
|------|---------|
| `src/` | **Active source** — the live `.py` pipeline (entry point `src/main.py`) |
| `corpus/` | Historical corpus (JSONL) for RAG |
| `config/` | Configuration and example env templates |
| `sql/` | SQL assets |
| `docs/` | Documentation (see *Further reading*) |
| `Notes/` | Working notes / architecture drafts |

> The canonical, actively-maintained Python lives in **`src/`**. Other trees are
> historical mirrors kept only for reference.

## Setup

```bash
python -m venv venv
# Windows:  venv\Scripts\activate
# Unix:     source venv/bin/activate
pip install -r requirements.txt
```

Copy the example env template and fill in real values (never commit the populated file):

```bash
cp config/live_enquiry_collector.example.env config/.env   # example
```

## Run

```bash
python src/main.py --search-root input/drawings --drawing-pattern "*.pdf"
```

Folder-as-job (all PDFs + DXFs in a folder treated as one job):

```bash
python src/main.py --search-root "path/to/1282 - Milwaukee Wall Bay" --folder-as-job
```

Single job with deliverables (the pattern used for the M&S tender):

```powershell
$env:SDI_APPLY_DRAWING_FACTS = "1"
$env:SDI_LLM_FULL_EXTRACT    = "1"
python src\main.py --pdf "<pack>.pdf" --generate-ai-spreadsheet --deliverables `
  --order-qty 1 --customer "M&S"
```

### New labour rates from estimating (D-704)

Estimating issue new department rates on their own blank (`Blank Estimate Sheet 2027.xls`,
I115:I146). The AI workbook template is a different file with a wider parts block, so the same
table sits at rows 235-266. Do not copy the file across and do not retype the rates. Run:

```powershell
cd C:\ClaudeVision
.\.venv\Scripts\python.exe tools\rates\apply_labour_rates.py `
  --source   "\\sdi-dc01\shareddata$\Shared\Estimating\Completed\AI Estimating\AISheets\<estimators' blank>.xls" `
  --template "\\sdi-dc01\shareddata$\Shared\Estimating\Completed\AI Estimating\AISheets\Blank Estimate Sheet  WB 2026.xlsx" `
  --dry-run
```

It finds the Labour / Rate / Dept table in both sheets, matches each department by label and
code, and prints old rate, new rate and change. Run it again without `--dry-run` to write.

| It does | It refuses, changing nothing |
|---|---|
| Copies column I (rate) only | A template department missing from the source |
| Reports a different set-up minute, and does not copy it | A department code that disagrees |
| Saves `<template> (before labour rates <date time>).xlsx` beside the template first | A rate outside GBP 1-2000 an hour |
| Writes in place, so every path naming the template still works | |
| Reads the file back, and restores the backup if any rate did not land | |

On Windows it drives Excel (`--engine excel`, the default), which opens the `.xls` and keeps
every formula's cached value. Other cells, such as sheet steel in L5, are not touched.

The engine reads its rate card from the same template (`SDI_WB_TEMPLATE`, else the share), so
the next run prices at the new rates. If the template cannot be read, it falls back to the
local blank, then to `config.HOURLY_RATES_GBP`, which carries the 2027 card.

### Useful environment flags

| Flag | Effect |
|------|--------|
| `SDI_APPLY_DRAWING_FACTS=1` | Apply deterministic drawing-fact overlay |
| `SDI_LLM_FULL_EXTRACT=1` | Whole-document LLM extract (default-on when `XAI_API_KEY` present) |
| `SDI_XAI_MODEL` / `SDI_XAI_VISION_MODEL` / `SDI_XAI_IMAGE_MODEL` | The Grok models (D-612): text, the drawing reads (the text model unless set apart) and the quote's picture. Defaults in `src/config.py`: **grok-4.7** and **grok-imagine-image-2.0**. `python src\xai_models.py` checks the account has them |
| `SDI_XAI_RETRY_SECONDS` | The waits before each new try when xAI is busy (a capacity 429, a rate limit, a timeout, a server error), comma-separated seconds. Default **20,60,120**: four tries over about three and a half minutes, each wait one `[xai-wait]` line that Grid Control shows. `0` tries once |
| `SDI_XAI_TIMEOUT_S` | How long one request to xAI may take before it counts as a timeout and the next said try begins. Default **600** seconds, never under 30. The client makes one request per try and none of its own in silence; while a request is out, an `[xai-wait]` line each minute says how long it has waited and on which try |
| `SDI_XAI_JOB_BUDGET_S` | The most time one estimate may spend waiting on xAI, in seconds (default 1800). Past it no new xAI request is made; the job carries on as for an xAI that stayed busy, and the book says which reads are not done. `0` or `off` removes the limit |
| `SDI_LAMINATE_THICKNESS_MM` | The laminate thickness a laminated board is read with (`src/laminated_board.py`): a finished thickness that is a stock board plus this on two faces, or one, is priced as that core with the laminate charged on those faces. Default **0.8**. The laminate's own £/m² is `APPLIED_FINISH_RATES_GBP_PER_M2["LAMINATE"]` in `src/config.py`; without it the laminate is a line to price, never £0 |
| `ANTHROPIC_API_KEY` | Claude stands in as the reader when xAI stays busy after its retries, or when no `XAI_API_KEY` is set (`src/claude_fallback.py`): the same question, and the read says Claude answered it. Never printed or written |
| `SDI_CLAUDE_MODEL` | The Claude model for that fallback. Default **claude-opus-5-5** |
| `SDI_CLAUDE_EFFORT` | Its effort: `low`, `medium`, `high`, `xhigh` or `max`. Default **medium** |
| `SDI_LLM_FALLBACK` | `off` keeps Claude out with the key still set. Default on wherever the key is |
| `OPENAI_API_KEY` | OpenAI stands in as the reader, as Claude does, when xAI stays busy or has no key (`src/openai_fallback.py`). Never printed or written |
| `SDI_OPENAI_MODEL` | The OpenAI model for that fallback. Default **gpt-5**; any chat model the account has |
| `SDI_LLM_FALLBACK_ORDER` | Which fallbacks are tried, in order, among those with a key. Default **claude,openai** |
| `SDI_RUNNER_EXTRACT_ONLY` | *(runner)* `1`: this runner takes pack extracts only, never an estimate (a machine with no Excel). A Windows machine without Excel says so by itself; `0` overrides that |
| `SKIP_VISION_EXTRACTION=1` | Skip page-image vision pass (faster) |
| `SCAN_DEBUG=1` | Per-part timing and source diagnostics |
| `VISION_RENDER_DPI` | Page render DPI for vision/OCR (default **300**, was 144) |
| `VISION_MAX_SIDE` | Max rendered image edge in px (default 4000) |
| `SDI_ENABLE_PART_DESC_SCAN=1` | Re-enable the description `LIKE` catalogue scan (default **off** — see *Performance*) |
| `SDI_REGISTER_TODAY=YYYY-MM-DD` | Pretend it is this date when judging whether a price in `data/price_register.json` is past its review date. For testing and for asking "what goes stale next quarter"; unset in normal use |
| `ESTIMATE_DEFAULT_JOB_QUANTITY` | Default order quantity when not supplied |
| `SDI_APPLY_SOLIDWORKS=0` / `=1` | Force the native extract off / on. Default: **on**. Models present and unread is a **WARNING** — a seat is not always available and the engine falls back to the drawings by design. A job folder that cannot be OPENED is still BLOCKING: "I could not look" must never read as "there is nothing there" |
| `SDI_SW_EXTRACT_JSON` | Read the native extract from an explicit path (models on a CAD share, job folder elsewhere) |
| `SDI_SW_RUN_ANALYSER=0` | Never invoke SolidWorks COM; consume an existing extract only. Default: **the analyser runs** when models are present and no fresh extract exists. Set this on a shared designer workstation |
| `SDI_SW_DOCMGR=1` | When an extract is needed and the COM analyser cannot run (switched off, no SolidWorks on the machine, or its run failed), read the models with the SOLIDWORKS Document Manager backup reader (`tools/solidworks/sw_docmgr_analyse.py`). Saved values only — nothing is measured; its values rank below the SolidWorks worker and below a DXF, and a formed part with no saved flat pattern is flagged as needing the worker. It also steps in partway through a run (D-706): files SolidWorks opened and could not read (a seat that dropped out, a model open elsewhere) are read by the backup in the same run, and every file SolidWorks did read keeps its values. `tools\start\check-runner-host.ps1` shows whether a machine has SolidWorks, the Document Manager, Excel and these settings (names only). Default: **off** |
| `SDI_SW_DOCMGR_KEY` | The Document Manager licence key the backup reader needs. Never printed, logged or written to an extract |
| `SDI_SW_FLATTEN=0` | Stop measuring the blank by flattening a formed part in memory; the blank is inferred instead. Default: **on**. This is the one measurement only a seat can make — reading the cut-list property cannot tell a flat pattern from a weldment's folded envelope, because SolidWorks names both `Bounding Box Length`, and on 12120-01-01M that under-bought the blank by 6mm in each axis. It fires only on a formed sheet-metal part with no usable cut-list blank, and never on a document somebody already has open |
| `SDI_CANONICAL_ROUTE_WORKBOOK=0` | Fall back to the legacy per-part labour loop instead of the compiled route (default **on**) |
| `SDI_DUALPATH_BOM=0` | Read the BOM with the deterministic reader only, without the vision cross-check (default **on**) |
| `SDI_ORDER_QTY` | Order quantity for the run, when it is not given on the command line |
| `SDI_PRODUCT` | The product's drawing number (the portal's Drawing Number; set by `--product`). The only root the quantity roll-up starts from; everything off its BOM path is set aside, not charged |
| `SDI_WB_TEMPLATE` | The AI workbook template a run populates, and since D-704 the sheet the engine reads its labour rate card from. Default the UNC `...\AI Estimating\AISheets\Blank Estimate Sheet  WB 2026.xlsx` (two spaces). Set it to a local copy only on a box with no share |
| `SDI_ESTIMATE_COMPACT` | `0` writes the Estimate sheet full length. Default: unused line slots in the generated workbook are grouped and hidden (never deleted; the template is untouched) |
| `SDI_OUTPUT_ROOT` | Where reports and estimates are written (default `C:\ClaudeVision\output`) |
| `SDI_AISHEETS_DIR` | Where the estimator-override loop writes the regenerated client quote (default the AISheets share). Point at a local folder on a test box with no share mounted |
| `SDI_OVERRIDE_XLSX_DIR` | Where the estimator-override loop saves the amended workbook as the `_MANUAL_OVERRIDE` record (default: same as `SDI_AISHEETS_DIR`; set to the job's Live Enquiry folder to keep the override beside its pack) |
| `SDI_SCAN_SOURCE_DIR` | The folder the scanner writes the day's delivery notes into, for `tools/logistics/split_delivery_notes.py`. **No default, on purpose.** A guessed one was carried briefly, reasoned from the estimating share and the drive letter in Explorer; it was wrong, and the job *created* that folder tree rather than refusing it — after which the path existed, `Test-Path` answered True, and the diagnosis went looking at `Path.glob`. Give it as a UNC path, never `K:\…`: a mapped drive belongs to a logged-on session, and the scheduled task, the backend service and an elevated shell each lack one |
| `SDI_SCAN_SPLIT_DIR` | Where the splitter writes one PDF per delivery note (the `SplitScan` folder). Same rules; the splitter creates this folder but never the tree above it |
| `SDI_LLM_ONLY=1` | What `--llm-only` sets for the process: the BOM comes from the vision model alone — deterministic BOM reader, DXF flat patterns and SolidWorks extract all off. A measurement of the model, labelled as such on every deliverable; on a pack that yields no parts (a customer render), the concept read sights them and the ordinary waterfall prices them. Set by `main.py`, not by hand |
| `SDI_DETERMINISTIC_ONLY=1` | What `--deterministic-only` sets for the process (D-753, SCRUM-194): no language model reads the drawings and no cached answer from one is reused. The whole-pack read and its inference pass, the vision BOM reader (Path B), the page vision pass, the DXF interpretation, the note scan and the concept read are all off; PDF text and tables, the deterministic BOM reader, vector geometry, DXF flat patterns and the SolidWorks extract run as normal. A test of the drawing reader, never an estimate to quote. Set by `main.py`, not by hand; the portal's "Drawing reader test only" box asks for it |
| `SDI_LLM_GAP_FILL` | *(Engine)* Targeted model help for the gaps the deterministic read left (SCRUM-194 requirement 3, `src/gap_fill.py`). Default on. Before costing, each made part missing a material, a gauge or section, a size or a quantity is asked about one gap at a time, with only that part's own pages shown; the answer is checked against the sheet's own readings and written as `llm_assisted`, below every deterministic reading. Every ask is on the record as `gap_fill`. `0` switches it off; a deterministic-only run and a machine with no `XAI_API_KEY` never ask, and each gap is still named |
| `SDI_DESIGN_SWEEP_ROOT` / `SDI_DESIGN_SWEEP_DEPTH` / `SDI_DESIGN_SWEEP_MINUTES` / `SDI_DESIGN_SWEEP_KEEP_DAYS` / `SDI_DESIGN_SWEEP_LEDGER` | *(Design sweep, estimating machine)* `src/design_sweep.py`, installed by `tools/start/install-design-sweep-task.ps1`, walks the client folders under the design share (default `\\sdi-dc01\CAD\Design\Customers April 08 Onwards`, which is W:, whose sub-folders are the clients) every **60** minutes, down to **3** levels, and reports new or changed drawing-pack folders to the control panel (NEW DRAWING PACKS). The first sweep is the baseline and flags nothing; a candidate stays **14** days or until dismissed. The ledger of packs seen is `output\design_sweep\ledger.json` unless set |
| `SDI_TTI_DESIGN_ROOT` / `SDI_TTI_PROTOTYPE_ROOT` / `SDI_TTI_INPUTS` | *(TTI pricer)* `src/tti_pricer.py`, started from the TTI PRICER card on the estimating page, prices each row of a TTI tracker and writes the unit cost into column **P** (AICost), overwriting the last figure. Column **L**'s drawing number is looked for under `\\sdi-dc01\CAD\Design\Customers April 08 Onwards\TTI`, then `\\sdi-dc01\CAD\Prototype\TTi` (W:), preferring a folder with Technical in its path and the newest drawings; none found means an LLM estimate from the notes (column G) and the thumbnails (I, J). Each row's inputs are copied to `_held\tti` under `SDI_STAGING_ROOT` unless `SDI_TTI_INPUTS` is set. The full workings file as any other run, client TTI |
| `SDI_TTI_COPY_TO` | *(TTI pricer)* where each finished row's spreadsheets and its GA's PDF are also copied, besides the run's own folder (default `\\sdi-dc01\shareddata$\Shared\Estimating\Completed\Live Enquiries\completed AI briefs\TTI\TTI_Amsterdam-Conference`, K:). A file already there is kept; a different one goes beside it with the time. `none` stops the copies. Same as `--copy-to` |
| `SDI_TTI_TRACKER_TAB` | *(tracker changes button)* the tab of the master tracker (`SDI_TTI_CENTRAL_SHEET`) the change check reads; empty is the workbook's active tab |
| `SDI_TTI_HOLD_OUT` | *(tracker changes button)* drawing numbers the changes button never prices, comma separated; each is listed as held with this reason |
| `SDI_TTI_HOLD_ROWS` | *(tracker batch, `--next`)* sheet rows never taken as "the next N", e.g. `136,99,126`; each is listed as held. `--hold-rows` on the command line overrides it |
| `SDI_PACK_LIBRARY_DESIGN_ROOT` | *(pack lookup, library drawings)* where a drawing the GA calls for from outside its own job is looked for first, live, with no index. Default `\\sdi-dc01\CAD\Design`. An unreadable root holds the row, never reports the drawing missing |
| `SDI_PACK_LIBRARY_PROTOTYPE_ROOT` | *(pack lookup, library drawings)* the second place looked, for the customers and jobs on the two lists below, by the TTI tracker batch and the portal's pack finder. The Live Enquiry AI runner looks in Design only, for every customer. Default `\\sdi-dc01\CAD\Prototype` |
| `SDI_ESTIMATE_LOCAL_FIRST` | *(runners and the TTI concept batch; off unless set)* `1` turns on local-first results: the runner pins a verified copy of the estimating template on its own C disk, writes each run's workbook to a per-run C folder first, then files the same bytes to the K destinations and reports completion under the same run ID, retrying the filing (never the engine) if the share drops; the concept batch journals its archive on C before the K mirror and pauses new submissions while the share is away. Unset, nothing changes. Turn it on only in an approved window after prewarming both runners' template caches with `tools/prepare_local_estimate_template.py --prepare` |
| `SDI_TEMPLATE_CACHE_MAX_HOURS` | *(with `SDI_ESTIMATE_LOCAL_FIRST`)* how long a runner may use its last verified local template copy when the source template cannot be read, in hours (default 24); an older, tampered or unreadable cache is refused rather than used |
| `SDI_PACK_PROTOTYPE_CUSTOMERS` | The customers whose jobs may supplement Design from Prototype, separated by commas, semicolons or pipes. Default `TTI`. Set it empty to make every customer Design-only. The Live Enquiry AI runner ignores it: that runner is Design-only. A setting so that no customer's name is written into the engine's logic |
| `SDI_PACK_PROTOTYPE_JOBS` | Exact job numbers or drawing references allowed to supplement Design from Prototype for non-TTI jobs, separated by commas, semicolons, pipes or whitespace. Empty by default; TTI is enabled without this setting. Does not select a revision or authorise mixing issues. Newer/incomparable current revisions require review. Explicit uploads are not automatically expanded. |
| `SDI_PACK_LIBRARY_DEPTH` | *(pack lookup, library drawings)* how many levels of non-job folders each library area is walked, once per batch (default 3). A drawing buried deeper is not reached, and the miss is said, never taken as proof the drawing does not exist |
| `SDI_TTI_AUDIT_FIXTURES` | *(tests only)* the folder holding the actual-record TTI replays (customer records, kept out of git); without it `tests/test_actual_tti_quantity_and_pack_regressions.py` skips and says so |
| `SDI_12133_NOV20_RECORD` | *(tests only)* path to the private 20 November 12133 record; used with the drawing folder below for the assembly-identity/quantity replay, never a production override |
| `SDI_12133_NOV20_DRAWINGS` | *(tests only)* path to that run's private PDF pack; `tests/test_actual_12133_nov20_assemblies.py` skips explicitly if either replay setting is absent |
| `SDI_TTI_CHANGES_RUN` | *(tracker changes button)* `1` lets "Price the changes" start a batch. Unset, only "Check for changes" works. Leave unset until the button is proved on both runners |
| `SDI_TTI_LEDGER_DIRS` | *(tracker changes button)* further folders of earlier batch ledgers (`*.ledger.json`), separated by a bar, read when the baseline of finished work is built |
| `SDI_TTI_CENTRAL_SHEET` | *(TTI pricer)* the central TTI tracker's address (Excel: File > Info > Copy path, a SharePoint https address). Each finished row's AI cost is also written there: Excel on the laptop opens it with the user's own sign-in, finds the row by its drawing number, adds an "AI Cost" column to the table if there is none, writes and reads it back. Empty: not written. Same as `--central-sheet` |
| `SDI_DRAWING_INDEX` / `SDI_DRAWING_INDEX_ROOTS` / `SDI_DRAWING_INDEX_DEPTH` / `SDI_DRAWING_INDEX_MAX_HOURS` / `SDI_DRAWING_INDEX_RECENT_DAYS` / `SDI_DRAWING_INDEX_FULL_DAYS` | *(Drawing index, estimating machine)* `src/drawing_index.py` keeps every folder and drawing file under `\\sdi-dc01\CAD\Design\Customers April 08 Onwards` and `\\sdi-dc01\CAD\Prototype` (W:), **10** levels deep (archives kept and marked), in `output\drawing_index\index.json.gz`, plus `index.sqlite` beside it for lookups by drawing and job number. The share held 230,053 folders and 588,666 drawing files on 9 Nov 2026; a full listing (`--build --full`) took ~10 hours, so it runs weekly overnight from `tools/start/install-drawing-index-task.ps1` (Saturdays 19:00; `-Day`, `-At`, `-Daily`), while the hourly quick refresh stands aside (`full_listing.lock`); `SDI_DRAWING_INDEX_FULL_DAYS` (**0**) leaves the sweep itself never running a full listing. Every refresh rebuilds `index.sqlite`. The hourly design sweep runs a quick refresh: the top 2 levels and folders changed in the last **90** days (`SDI_DRAWING_INDEX_RECENT_DAYS`); dormant folders are kept as last listed. The pack resolver re-lists the folder around a chosen GA live, so no pack is chosen from a stale listing. `--convert` makes `index.sqlite` from an existing index; `--find <text>` searches it; a lookup older than **26** hours is reported stale |
| `SDI_DRAWING_INDEX_WORKERS` | *(drawing index)* how many folders are asked of the share at once while listing (default 8; `1` is one at a time, as it was). The index made is the same whatever the number. A listing also saves its progress beside the index as `index.json.gz.partial`, which is never read as an index; a listing that is stopped carries on from it when run again |
| `SDI_TTI_INDEX` | *(TTI pricer)* where the batch's own drawing index is kept: its two folders (`SDI_TTI_DESIGN_ROOT`, `SDI_TTI_PROTOTYPE_ROOT`) and nothing else (default `output\drawing_index_<client>\index.json.gz`). `python src\tti_pricer.py --refresh-index` makes it; the batch uses it when it is fresh and read both folders, else the whole-share index, else stops and says so |
| `SDI_PACK_FOLDER_SECONDS` | How long the folders of one job may take to list, when a pack is found from the job's own folders (Design first, then Prototype), before the row is held with that reason. Default **300** seconds; finding an area's job folders is given three times that. A share that does not answer is never read as "no drawing there" |
| `SDI_TTI_USE_INDEX` | *(TTI pricer)* `1` finds packs through the drawing index, as before 15 Nov 2026 (same as `--use-index`). Unset, the default: each row's pack is found in its job's own folders, the Design area first and then Prototype, listed at that moment, and no index is needed or used |
| `SDI_PACK_STORE` | *(Pack resolver, SCRUM-199/203)* Where a resolved drawing pack is kept: `<root>\<client>\<drawing>`, re-used when its files' fingerprints are unchanged, a new `<drawing> v2` beside it when they changed, each with `pack_manifest.json` (members, revisions, references, fingerprints, why). Unset: `AI_ENQUIRY_DEST`, else `K:\Estimating\Completed\AI Estimating\Live Enquiry`, read through its UNC path. `src/pack_resolver.py --drawing <number>` shows a pack, its candidates and its status (verified, provisional, ambiguous) without saving it |
| `SDI_PACK_READ_SECONDS` | *(Pack resolver)* How long one pack file may take to read for its fingerprint before the check gives up (default `120`). While a file reads, its name and the time so far are said every 15 s. Past the limit the job is held with the file named ("the pack could not be checked"), never queued and never taken as unchanged; it is tried again on the next read. Raise it only for a share that is known to be slow |
| `SDI_TTI_AT_ONCE` | *(Tracker batch, `src/tti_pricer.py`)* How many estimates the batch keeps open together, one per Grid Runner (default `1`; `2` with two runners). Same as `--at-once`. The service must allow as many (`SDI_MAX_CONCURRENT_RUNS`). The tracker cell, the ledger and the copies are still written by the one batch process, one finished run at a time; a later row for a drawing still running waits for that run and takes its quantity break |
| `SDI_LLM_MODE` | *(Engine)* `targeted` replaces the whole-pack model reads with the targeted gap fill (SCRUM-194 requirement 3): the whole-pack read and its inference pass, the vision BOM reader (Path B), the page vision pass and the DXF interpretation are off; the deterministic readers run first and the model is asked one question per gap. The note scan and the concept read (the only reader of an image-only pack) stay on. Unset (default): the whole-pack read runs as before and the gap fill asks about what it still leaves. The mode is on the record as `llm_mode` |
| `SDI_READER_MODE` | *(Engine)* Set by `main.py` for `--solidworks-only` (`solidworks`) and `--docmgr-only` (`docmgr`), and recorded on the run as `reader_mode` beside `llm_only`, `deterministic`, `targeted` or `full`. Not set by hand: the estimating page's Reader mode choice asks for the mode, the runner passes the flag. `--bom-routes-only` (the page's BOMs & routes pre-run) reads and routes the pack in whichever mode and stops before the workbook |
| `SDI_VISION_REFRESH=1` | What `--fresh-read` sets: both LLM caches bypassed, every page goes to the model again. For "what does the model say TODAY", never for an estimate — the caches exist because 2085 came back with and without welding on consecutive runs |
| `SDI_OFFLINE=1` | No network: pricing sources, the vision reads and the concept read all refuse by name instead of reaching out. The test suite's standard mode |
| `SDI_CONCEPT_REPLAY` | A saved concept read for the run to price instead of asking the model (D-595): a concept cache entry (`cache\vision_concept\<key>.json`), its key alone, or a run record that kept its read (`output\json\<job>.json`). Proves a fix on the read that showed the fault, with no model call. The pages are still rendered and their words still checked; the book says "CONCEPT READ REPLAYED from …". A name that finds no readable read stops the read, never falls back to a fresh one. Unset for every normal run |
| `SDI_TESSERACT_PATH` | Full path to `tesseract.exe` for the delivery-note splitter, when it is not on PATH and not in the usual install folders. Leave unset to auto-detect — PATH first, then `C:\Program Files\Tesseract-OCR` and the rest, the same order `cad_inputs.find_converter` uses for the ODA converter. UB-Mannheim's installer does **not** add it to PATH, so `winget install` completes, reports success, and `tesseract` is still "not recognized"; a PATH edit also needs a new shell before it takes |
| `SDI_WELD_DEBUG=1` | Per-weld diagnostics from the document builder |
| `SDI_DB_PASSWORD` | **Required.** Password for the SDILive login. SDILive is Access Supply Chain's primary database — Sage X3 is not live. There is deliberately **no default**: it was a string literal in seventeen source files, so changing it meant editing source, which meant committing it. An unset password fails by name rather than falling back. Goes in `src/.env`, which is gitignored, and never in source |
| `SDI_DB_SERVER` / `SDI_DB_NAME` / `SDI_DB_USER` | SDILive host, database and login (defaults `10.0.0.200` / `SDILive` / `AIBot`). Not secrets — an internal address and a service-account name — so they keep defaults and an existing machine goes on working |
| `SDI_DB_DRIVER` | ODBC driver name (default `ODBC Driver 18 for SQL Server`). **SDI-APP01 carries only Driver 17**, and asking for one that is not installed reports `IM002`, a client-side error that reads exactly like the server being unreachable. Set it per machine |
| `SDI_DWG_CONVERTER` | Full path to `ODAFileConverter.exe`. **This is the DWG backend that does not need SOLIDWORKS**, and it is tried first for exactly that reason — a licensed interactive seat can be closed, lapsed, or in another logon session, and all three end with DWG files present and unread. Leave unset to auto-detect (PATH, then `C:\Program Files\ODA\*`); set it when the converter lives elsewhere |
| `SDI_ESTIMATE_FROM` | *(portal backend)* The mailbox estimate e-mails are sent **from**, through Microsoft Graph — `sdi-intelligence@wearesdi.com`, so they arrive as *SDI Intelligence*, like Nick's morning review (D-545). Uses the same app registration (`SDI_CLIENT_ID` / `SDI_CLIENT_SECRET`) and the same Exchange application access policy that limits Mail.Send to that one mailbox (`sdi-intelligence-backend/MORNING_REVIEW.md`), so no new permission is needed. Each sent estimate is saved to that mailbox's Sent Items. Unset, estimates go over SMTP (`SMTP_HOST` / `SMTP_FROM`) as before; if Graph refuses and SMTP is configured, the estimate still goes over SMTP and the run says the sender changed and why. Put it in `sdi-intelligence-backend\.env` |
| `SDI_ESTIMATE_REPLY_TO` | *(portal backend)* Optional, comma separated: where replies to an estimate e-mail go (e.g. the estimating inbox), instead of the SDI Intelligence mailbox |
| `SDI_BOX_CALCULATOR_XLSX` | Full path to the estimators' **AI BOX CALCULATOR.xlsx** (D-542). Set, the box calculator prices every PACKAGING box **on the sheet itself**: a copy is opened, the box size and quantity go into its Length / Breadth / Height / Qty cells, Excel calculates, and its TOTAL is charged — so a figure estimating changes and saves in the sheet is the price on the next run. The estimators' file is never written to. Where Excel cannot run (not Windows, or a service session with no Excel), the engine runs its copy of the sheet's formulas on the figures it read from the sheet, and says so. Unset, unreadable, or laid out differently from `config.BOX_CALCULATOR_SHEET`'s cells, it prices from `config.BOX_COSTING` and the covering e-mail's *AI Estimator Calculator Inputs* section says which source priced the box and why. Use the **UNC** path on the server (a mapped drive does not exist for a service). **Where it goes:** `sdi-intelligence-backend\.env` — the portal reads that file and every run it starts inherits it; a run started from the command line reads the repo-root `.env` (then `src\.env`) instead, so put it there too if jobs are run that way |
| `SDI_TUBE_CALCULATOR_XLSX` | Full path to the estimators' **AI TUBE CALCULATOR.xlsx**. Set, its stock rows join the engine's tube and section price rows under their own part codes, and a code it prices takes its price; the run says how many it used. A row prices the tube it names: round, square, rectangular and flat-sided oval are told apart, and a part takes the row nearest its own sides and wall. Where two rows name one tube at different prices neither is used and nothing is averaged: the part is priced from the held section rate, flagged NON-FIRM, and a question asks estimating which row stands. A row that states no wall, or no stock length, prices nothing. Its cut, hole, slot and mitre rates are read for the record and applied to no charge. Unset, unreadable or laid out differently, tube is priced from the catalogue as before and the run says why. Set it in the same files as `SDI_BOX_CALCULATOR_XLSX`, on every runner |
| `SDI_PRINT_CALCULATOR_XLSX` | Full path to the estimators' **AI PRINT CALCULATOR.xlsx**. Read by `src/print_calculator_sheet.py`, which works the sheet's own sums and lists what estimating has to confirm on it. `src/print_costing.py` prices a part stated printed from it (PROVISIONAL), including a part whose material is a print substrate such as display board. Unset: no part is priced from it. |
| `SDI_BOX_CALCULATOR_EXCEL` | Set to `0` to stop the box calculator driving Excel even where it is available; it then runs its copy of the sheet's formulas on the sheet's own figures (default on) |
| `SDI_PRINT_OFFICE` | Set to `1` to include Word, Excel and PowerPoint documents when printing a drawing pack. **Off by default, deliberately.** Converting them drives the Office application itself through COM, which can stall on a dialog this process cannot see — a Protected View banner, a file lock, a repair prompt. It hung the first two real prints. Everything else Print handles (PDF, DXF, DWG, text, images) is a library call that cannot block like that, so the default keeps Print reliable and makes the fragile path a deliberate choice. Needs an interactive desktop, so it works on the estimating laptop and not on a session-0 service |
| `SDI_STAGING_ROOT` | *(portal backend)* Where the drawings for a run are gathered — one folder per client and job, **replaced on a re-run** so a second estimate cannot inherit a drawing taken off the list. Default is the **UNC** form `\\sdi-dc01\shareddata$\Shared\Estimating\Completed\AI Estimating\AISheets\SDIIntelligenceAISheet` — a drive letter such as `K:` is a per-logon-session mapping and does not exist for a service, which is how this first failed (`WinError 3: cannot find the path 'K:\'`). Must also appear in `SDI_FILE_ROOTS`, and the service account needs **Modify** on it |
| `SDI_STAGING_MAX_FILES` / `SDI_STAGING_MAX_MB` | *(portal backend)* Guards against a folder picked a level too high (defaults **400** files / **750** MB). Past either, the run is refused before anything is copied |
| `SDI_DM_OUTPUT_ROOT` | *(portal backend)* Folder the Document Manager extract tool writes its packs to. Must ALSO appear in `SDI_FILE_ROOTS` — there is no looser path rule for this feature |
| `SDI_DM_API_BASE` | *(portal backend)* Base URL of the Document Manager API, e.g. `http://<dm-host>:8000`. `DOCMGR_BASE_URL` is accepted too, so a machine set up from the DM team's own guide already works |
| `SDI_DM_API_KEY` | *(portal backend)* The shared `X-API-Key` access secret for that API. `DOCMGR_ACCESS_SECRET` is accepted too. **Backend only — never in page JavaScript.** It is one secret covering every consumer, so anything that can read it can drive the CAD host. Put it in `.env`, which is gitignored; it must not be committed |
| `SDI_DRIVE_MAP` | *(portal backend)* Mapped drive letters rewritten to the share they stand for, as `K=\\server\share` pairs separated by `;` (default `K=\\sdi-dc01\shareddata$\Shared;W=\\sdi-dc01\CAD`). Applied only to paths arriving from **another machine** — today the Document Manager's `outputDir`. A letter is a per-logon-session mapping, means nothing to a service, and is not the form `SDI_FILE_ROOTS` is written in, so an otherwise readable folder fails both the containment check and the open. A letter with no mapping is left alone rather than guessed at. *(Engine tools)* The drawing index, the design sweep and the TTI pricer read their `W:\` folders through the same map (`src/drive_map.py`), and where a letter is not in it, through the user's own saved mapping, so an administrator window, a scheduled task or a service can read W: where the letter does not exist. Every share default is itself a UNC path; the map only matters for a letter typed into a setting |
| `SDI_SHARE_ROOTS` | *(runner, batch drivers, Live Enquiry watch)* The shares that are **waited for, not fatal** when they stop answering (JG, 30 Nov 2026: the VPN drops and reconnects by itself; the work must carry on where it was). UNC paths separated by `;`. Unset, on Windows, the two shares `SDI_DRIVE_MAP` names (K and W); set empty, nothing is watched; off Windows, nothing is watched (the cloud never crosses the VPN). While a watched share is away: the runner claims no job and tells the Wall why (`holding: the share is not answering (...) since 14:02`), the tracker batch waits before each row and, if the share stopped it, runs again from its ledger when the share is back, the concept batch waits for its K archive and writes again, and the Live Enquiry watch waits before each cycle. `src/share_watch.py` |
| `SDI_SHARE_POLL_S` | How often a share that is not answering is asked again, in seconds (default `30`). The wait says so once when the share goes, every five minutes while it is away, and once when it is back with how long it was gone. A stop file (where the driver has one) ends the wait |
| `SDI_DM_HEALTH_TIMEOUT` / `SDI_DM_START_TIMEOUT` / `SDI_DM_POLL_TIMEOUT` | *(portal backend)* Seconds for the three DM calls (defaults **10** / **60** / **30**). An extract is minutes of COM work but is asynchronous — the portal starts it and polls, so no request is held open for it |
| `SDI_DM_API_BASE` | *(portal backend)* Base URL of the DM API tool, for asking it to RUN an extract rather than importing one that has already run. **Unset** until its API contract is known; the portal reports 'not configured' rather than guessing |
| `SDI_DM_API_KEY` | *(portal backend)* Key for `SDI_DM_API_BASE`, if it needs one |
| `SDI_MAX_PARITY_UPLOAD_MB` | *(portal backend)* Cap on each side of an uploaded parity comparison (default **20**). Either side may instead be a path on the share, which is not capped |
| `SDI_BRAND_ASSETS_DIR` | *(portal backend)* Folder holding the brand logos the portal header serves — the **same folder** `src/client_quote_html.py` reads for the quotation header, so the two cannot show different marks (default `C:\ClaudeVision\assets\customer_logos`) |
| `SDI_BRAND_LOGO_KEY` | *(portal backend)* Filename stem of SDI's own logo within that folder, matched case- and space-insensitively (default `wearesdi`) |
| `SDI_LIVE_ENQUIRY_WORKBOOK` | *(Live Enquiry runner and AI Estimate Self-Running)* UNC path of the Live Enquiry workbook, never a drive letter. Read, and written only to set AICompleted to YES after a self-running run (D-608a). Default: `AI-Live-Enquiry.xlsx` in `SDI_LIVE_ENQUIRY_ROOT` (D-608b) |
| `SDI_LIVE_ENQUIRY_COLLECT_FROM_PRODUCTION` | *(AI Estimate Self-Running)* `1` copies a waiting row's drawings in from the Production share. Default off (D-608): drawings are taken from the Live Enquiry folder only, until the extraction endpoint is ready |
| `SDI_LIVE_ENQUIRY_EXTRACT_FROM_DM` | *(AI Estimate Self-Running)* `1` asks the portal's Document Manager route for a waiting row's drawing pack, the way the page's Extract button does, follows the job across cycles, and stages the pack into `<root>\<customer>\<drawing>` all or nothing before it runs. One extract at a time; a failed or unreadable extract waits with its reason and is asked again after `SDI_LIVE_ENQUIRY_COLLECT_RETRY_HOURS`. Default off (D-702, SCRUM-185) |
| `SDI_MAX_CONCURRENT_RUNS` | *(portal backend)* How many estimates may run at once across all runners (default `1`). Above 1, a runner on another machine takes the next queued job; one desktop still runs one estimate, and a pack that needs a model reader goes only to a runner that has one. See `docs/parallel_runners_design.md` (D-703, SCRUM-183) |
| `SDI_LIVE_ENQUIRY_SHEET` | *(Live Enquiry runner)* The tab holding the live rows (default `Sheet1`) |
| `SDI_LIVE_ENQUIRY_PASSWORD` | *(Live Enquiry runner)* The workbook's password, if it carries one (needs `msoffcrypto-tool`). `.env` only |
| `SDI_LIVE_ENQUIRY_ROOT` | *(Live Enquiry runner)* The packs: `<root>\<customer>\<drawing>` (default the UNC `...\AI Estimating\Live Enquiry`) |
| `SDI_LIVE_ENQUIRY_EMAIL_TO` | *(Live Enquiry runner)* Who the portal e-mails each finished estimate to. **Empty** (default): filed, sent to nobody |
| `SDI_LIVE_ENQUIRY_EMAIL_ESTIMATOR` | *(AI Estimate Self-Running)* `1` also e-mails each row's own estimator, from an Estimator Email column or an address in the Estimator column, beside the page's saved list (D-614). Default off |
| `SDI_LIVE_ENQUIRY_EMAIL_DOMAINS` | *(AI Estimate Self-Running)* The only domains a row's estimator address may be at, comma separated (default `wearesdi.com`). Any other address on the sheet is named in the log and never sent the estimate |
| `SDI_COMPLETED_AI_BRIEFS_ROOT` | *(Estimating service)* Where every finished run is also filed, one folder per run: `<root>\<client area>\<job pack>\<date time> v<N> (<units> off)` (D-617). Default the UNC `...\Estimating\Completed\Live Enquiries\completed AI briefs`. The phone's question box reads filed estimates from here |
| `SDI_FILE_TO_COMPLETED_BRIEFS` | *(Estimating service)* `0` switches that second copy off on one machine. Default on |
| `SDI_RUN_HISTORY` / `SDI_RUN_HISTORY_DAYS` / `SDI_RUN_HISTORY_MAX` | *(Estimating service)* Restart-safe run history (D-618): every run is kept on disk under the state folder (`SDI_STATE_DIR`, else ProgramData\SDI Intelligence) in `runs\<run id>.json` and restored when the service starts. Finished runs are kept **30** days and at most **2000**. `SDI_RUN_HISTORY=0` switches it off on one machine |
| `SDI_WALKTHROUGH_VOICE` | *(Engine)* How the spoken walkthroughs — the estimate's (D-609) and the parity comparison's (D-627) — are voiced. Empty (default): the machine's own Windows voice, so no word of the job leaves the building. `azure`: the AM CRM's Azure Speech resource (`SDI_SPEECH_KEY`, `SDI_SPEECH_REGION`), in the neural voice `SDI_SPEECH_VOICE` names (default `en-GB-SoniaNeural`, the same voice the pages' Listen buttons use) — far more natural, and the words go to Azure to be spoken (D-630). Azure failing falls back to the Windows voice |
| `SDI_ESTIMATE_OUTPUT_ROOT` | *(Estimating service and engine)* AISheets: where every run files its workbook, report and summary, as `<root>\<client>\<drawing>\<date time> (<units> off)`. Parity by job number (D-619) finds the AI estimate here, the newest run of the drawing that holds both the workbook and its summary. Default the UNC `...\Estimating\Completed\AI Estimating\AISheets` |
| `SDI_MANUAL_ESTIMATES_ROOT` | *(Estimating service and engine)* Where the manual estimates are filed, as `<root>\<year>\<client>\<job folder or workbook starting with the job number>` (D-619). Parity by job number looks here, newest year first, and picks the most obvious workbook. Default the UNC `...\Estimating\Completed\Manual Estimates`; it must also be in `SDI_FILE_ROOTS` |
| `SDI_PARITY_ROOT` | *(Estimating service, engine and runner)* Where every parity comparison is filed with both sheets, the report and `parity_index.json`: `<root>\<client>\<drawing>\<date time>`, and period comparisons under `<root>\_periods` (D-619). A run with a manual estimate attached files its comparison here too. Default the UNC `...\Estimating\Completed\AI Estimating\parity`; it must also be in `SDI_FILE_ROOTS` |
| `SDI_WALL_HISTORY_SECONDS` | *(Estimating service)* How often the control panel's history reads every estimate filed in `SDI_ESTIMATE_OUTPUT_ROOT` (AISheets) again (default **600**, never under 60). Read in the background through `run_history_cache.json` beside the service's state, so each run's summary is opened once; **Read again** on the History section reads it at once (D-744) |
| `SDI_WALL_PARITY_SECONDS` | *(Estimating service)* How often the control panel's parity view (`/estimating/wall`, below the live runs) is read again from `SDI_PARITY_ROOT` (default **300**, never under 30). It is read in the background, so the wall's four-second refresh never waits on the share; **Read again** on the wall reads it at once (D-741) |
| `SDI_LIVE_ENQUIRY_POLL_MINUTES` / `SDI_LIVE_ENQUIRY_RUN_TIMEOUT_MINUTES` / `SDI_LIVE_ENQUIRY_MAX_ATTEMPTS` | *(Live Enquiry runner)* How often `watch` reads the sheet (**15**), how long it waits on one run before it stops queueing behind it (**240**), and how many tries a failing job gets before it waits for `retry` (**1**) |
| `SDI_LIVE_ENQUIRY_LEDGER` | *(Live Enquiry runner)* Its record of every run (default `output\live_enquiry\ledger.json`); `live_enquiry_status.csv` is written beside it on every scan |
| `SDI_DESIGN_SHARE_SOURCE` | *(Live Enquiry runner, SCRUM-203)* **On** unless `0`/`off`. AI Estimate Self-Running's first source of drawings: the row's drawing number resolved from the design share's index by the shared pack resolver (the design area, never production), and the pack kept in the Live Enquiry share's `<customer>\<drawing>`, re-used if unchanged, a new folder if changed. The Live Enquiry share is then asked for a pack dropped by hand |
| `SDI_SELF_RUNNING_AT_ONCE` | *(AI Estimate Self-Running)* How many jobs from the sheet are queued at once (default `1`: queue one, wait for it). `2` keeps two queued, so a second Grid Runner (`install-runner-slot.ps1 -Slot 2`) takes the second while the first runs; the service must allow it (`SDI_MAX_CONCURRENT_RUNS=2`). Each job can be stopped from Grid Control; a job stopped by hand is held on the sheet until it is marked Re-Run |
| `SDI_GRID_PEERS` | *(portal backend)* The other services on the grid, comma-separated (default `http://localhost:8071,http://localhost:8072`; add the server's, `http://10.0.0.5:8071`). Grid Control shows their running jobs, queue and Grid Runners beside its own, and Stop on one of their jobs is sent to that service. A service never counts itself |
| `SDI_GRID_PEER_KEY` | *(portal backend)* The key the other services on the grid take, where they hold a different `SDI_API_KEY` from this one (the server's own `.env`). Unset: this service's own key |
| `SDI_DESIGN_SWEEP_SHOW_CHANGED` | *(design sweep)* Off unless `1`. The sweep lists only NEW drawing-pack folders as candidate jobs: one first seen after the first sweep, one made after it, or one that held no drawings and now does. `1` also lists packs whose drawings changed |
| `SDI_DESIGN_AREA_ENDPOINT` | *(Live Enquiry runner)* The design area's endpoint, a second source of packs. **Unset** until it is given; the share is then the only source |
| `SDI_LIVE_ENQUIRY_COLLECT_RETRY_HOURS` | *(AI Estimate Self-Running)* After a row's drawings were searched for in Production and not found, how long before they are searched for again (**6**) rather than on every read of the sheet |
| `SDI_SELF_RUNNING_STALE_SECONDS` | *(portal service, AI Estimate Self-Running)* How long without a beat before the page shows the self-running watcher as not connected (**180**) |
| `SDI_SERVER` / `SDI_API_KEY` | *(runner and Live Enquiry runner)* The portal the estimates are queued through (default `http://10.0.0.5:8071`) and its `X-SDI-Key` |

## Quick health check

Verify the whole `src/` tree still parses (no DB required):

```bash
python scripts/check_compile.py
```

## Principles

The single most important rule, enforced throughout the codebase:

> **NO MOCKING.** Every output must be derived genuinely from drawing data or the
> database, or honestly flagged as a gap. A confidently-wrong number is worse than
> an honestly-absent one — it corrupts parity signals and erodes trust.

- Exact-code catalogue lookups only — never a loose `LIKE`.
- Deterministic-primary, LLM-backstop. The LLM *identifies* items in prose; it does
  not *price* known SDI part codes.
- **Every fix must be general and inheritable.** Rules are keyed on family, stock form
  or drawing convention — never on a single part number or job.
- Hold the reference-job regression (1282 — Milwaukee Wall Bay) at every step.

## Costing safeguards

Rules that prevent classes of error, all general:

| Safeguard | What it prevents |
|---|---|
| Labelled `MATERIAL:` read first; spec-legend boilerplate rejected | Generic legend text (e.g. a *"TIMBER PRODUCTS"* header) tagging a steel part as timber |
| Cross-reference notes rejected as material | *"SEE INDIVIDUAL DRAWINGS"* becoming a material family |
| Diamond-polish requires a genuine polish cue | Boilerplate *"POLISHING SPECIFICATION"* inventing a DPOL op on powder-coated steel |
| Tube / section / wire never takes a joinery route | A steel tube being saw / rout / glue / spray costed |
| Top-level `-00-` line treated as an assembly parent | The whole product costed as a leaf part on top of its children |
| Special finishing items (`-X` suffix, tiles / mosaic / graphic / vinyl) routed bought-in | Fabrication labour on items we buy in |
| Throughput floor + ceiling per operation | Garbage derived rates (e.g. 0.17 parts/hr) printing thousands in phantom labour |
| Tube catalogue price gated on length | A 12 m and 13 m tube returning the same price |
| BOM overflow spills in-code | A large job silently dropping BOM lines, or falling back to the legacy sheet |
| Timber / board / plastic never takes weld or dress-weld | Border *"WELD SPECIFICATION"* text booking Weld (CO2) **and** its chained Dress Welds against a wooden crate |
| `-J` is not a steel signal; `-M` yields to timber evidence | Joinery part numbers force-routed to mild steel, laser and powder ahead of any material read |
| Species map to their family (`FSC PINE` → `TIMBER`) | A stated material resolving to *nothing*, leaving part-number hints to win by default on a wooden part |
| Board thickness below a physical floor rejected | Tolerance-table text costed as stock — `0.5mm TIMBER`. Separate floors for sheet board (3 mm) and solid timber (6 mm) |
| Acrylic-department substitution on timber is named | A joinery part silently priced at the acrylic hand rate because the template has no joinery equivalent |
| Blank allowance never added to a measured flat pattern | A DXF or cut-list blank — already the developed size — inflated by a bend allowance it does not need |

## Performance

- Part price lookups use a **sargable exact-code seek**. The legacy description
  `LIKE '%…%'` scan (full table scan of ~91k rows *per part*) is **off by default** —
  re-enable with `SDI_ENABLE_PART_DESC_SCAN=1` only for description cross-matching.
- All DB calls are bounded (connect + query timeouts); the web/AI price fallback is
  bounded by per-call timeout and a per-job budget, so a run can never hang.
- Vision pages render at **300 DPI** (from 144) for materially better small-text and
  callout legibility, capped by `VISION_MAX_SIDE`.
- A ~60-drawing tender pack still takes **30+ minutes** — dominated by page vector
  volume, the LLM cross-check pass and catalogue lookups. See the write-up in
  *Further reading* for why, and why CAD input removes most of it.

## Status

Proven end-to-end on four M&S tender products: **0348837** (Horti Rustic Crate, timber),
**0357299** (2 Module Wide Arch, metal/tube), **0357831** (Madrid Bulk Stack, mixed
metal + MDF), **0359131** (Cocktails Hero Bay 4ft, mixed metal + ply + tile + acrylic).

These are PDF-only packs, so totals are **provisional** — the credibility gate reports
0% DXF coverage on fabricated parts and withholds a reportable headline. Obtaining CAD is
the highest-value change available.

**SolidWorks API integration is live.** `tools/solidworks/sw_native_analyse.py` reads a
job's models read-only over the SolidWorks API and writes `_sw_native_extract.json`;
`src/source_connectors/solidworks.py` folds that into the part records *before* costing.
On a modelled job this replaces the whole class of PDF guesswork: measured flat blanks and
sheet gauges instead of inferred ones, quantities from the assembly BOM instead of a vision
read, imported supplier bodies identified as bought-in, and assemblies marked so their
material is not counted twice. Outstanding: mass properties (`mass_kg`) do not yet populate,
and revision selection where a pack carries two drawing revisions is still manual.

## Further reading

- **`docs/Estimating_from_PDFs_vs_CAD.md`** *(and `.html`)* — why PDFs cannot support a
  fully trustworthy estimate, worked examples of what they cannot provide, and the CAD ask
- `docs/solidworks_integration_design.md` — SolidWorks integration design
- `docs/solidworks_portal_architecture.md` — portal architecture
- `src/ClaudeVision_Understanding_Updated.md` — current architecture overview
- `SDI_Intelligence_HANDOFF_STATE_2.md` — accumulated engineering state
- `src/sdi_golive_roadmap.md` — go-live roadmap and open items
