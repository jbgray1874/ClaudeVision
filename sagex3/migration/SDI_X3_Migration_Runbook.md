# SDI Displays – Access SupplyChain to Sage X3: migration runbook

Last updated 4 December 2026. Go-live run 31 Dec 2026; go-live 4 January 2027.
**Start with section 0 below:** where the SDI Mig sign-off reload stands today, the scripts, the reconciliation and
what's open. The dated entries at the end of this file are the running log and are written at every change (James,
3 Dec: "ensure that the .md file is up to date and being constantly written to").

This is the record of how the migration files are built and every rule behind them, so each
rerun between now and go-live starts from fresh Access data and the agreed rules, never from
an old file. Read section 1 before every run.

- Source: Access SupplyChain, SQL Server database `SDILive` (working schema `migration`)
- Target: Sage X3, UAT at `sdi-displays-trn.uk.sagex3.com`
- Partner: Acuity24. Marc Davies (X3 consultant) and Ethan Davies (templates, import logs)
- SDI: James Gray (AI and Systems Controller) builds and loads the files

---

## 0. Where it stands – 4 December 2026 (kept current; the running log is at the end of the file)

> **READ FIRST – before ANY file goes to Acuity, every time** (James, 7 Dec: "update the .md so this NEVER happens
> again. we've been working on this for months"). Each line is a rule that was broken on 7 Dec:
> 1. **A fresh, complete extract - section 12, steps 2 and 3, all 12 scripts in order:** the four cross-reference
>    scripts (incl. `add_open_accounts_to_xref.sql`, 7 Dec: a code for every account with anything open) and `views_v2`,
>    then ALL EIGHT extracts (rule 1e: every file, every run) - accounts, products, product-suppliers, routes,
>    transactions, branch addresses, bins, supplier bank details. The transactions extract's no-account and blank-code
>    counts must read 0 (`regenerate.py` stops otherwise).
>    **And the same day, SDI Mig's own lists** (server window, read-only): `x3_api.py pull products customers suppliers
>    --env mig` - the build decides what to load first against them; the 2 Dec lists were still in use on 7 Dec. Never build a hand-over set from an extract known to be wrong -
>    the 2 Dec extract ran after the DELETE that wiped the 18 Nov accounts (section 11) and was still used on 7 Dec.
> 2. **Nothing is held back (rule 1f).** Every row Access gives goes into its load file. A row with a problem is
>    still loaded, highlighted, and listed on "Issues to fix" with who fixes it. Never propose holding rows back.
> 3. **Build with ONE command (8 Dec): `scripts/regenerate.py <run> --load-day <yyyymmdd> --stock-date <yyyymmdd>`**
>    - it checks the inputs, then runs `rebuild/run.py`, `run_transactions.py --load-all`, `top_up.py --consolidated`
>    and the rules check with the zip. **The whole procedure, step by step, is section 12.** Never cut, edit or zip a
>    file by hand.
> 4. **The rules check runs by itself at the end of every build** (`rules_gate.py`, section 9). FAIL = no zip,
>    nothing sent. The zip is made only by `rules_gate.py <set> --zip`, and carries `RULES_CHECK.md`. ISSUE = in the
>    load and flagged, never a stop.
> 5. **Every change, the same day:** this runbook (0a and the running log), Jira and the tracker.
>
> **The complete set - every file, where it comes from, what builds it** (7 Dec, after the product-supplier file
> was found silently skipped; rule 1e). A builder whose extract is missing must STOP, never skip.
>
> | File | Extract (save as) | Built by | Stops if missing? |
> |---|---|---|---|
> | ZSDIITM products, YITC costs, YA00408BOM BOMs | `extract_products.sql` (`extract_products.txt`) | `rebuild/run.py` | yes |
> | ZSDIROU2 routes | `extract_routes.sql` (`extract_routes.txt`) | `rebuild/run.py` | yes |
> | ZSDIITMSUP product-suppliers | `product_suppliers_v4.sql` (`product_suppliers.txt`) + `ref/x3/suppliers.csv` | `rebuild/run.py` | **yes since 7 Dec** (it skipped silently before - not built from the 2 Dec extract) |
> | YA004SMR stock | `extract_transactions.sql` + `bins_and_delivery.txt` + Jim's location list | `run_transactions.py --load-all` | yes |
> | YA004POH, YA004SOHPJ, YA004MFG, YA004BICY, YA004BISY | `extract_transactions.sql` (`extract_transactions.txt`) | `run_transactions.py --load-all` | yes; the check FAILs if any of the six is missing |
> | YA004BPC / BPCDL / BPS - the accounts the files name that the target doesn't hold | `extract_accounts.sql` (`extract_accounts.txt`) | `build_accounts_load_first.py`, called by `run_transactions.py` (8 Dec) | yes - the check FAILs on any account in neither the target nor the set |
> | The full customer / supplier files (YA004BPC, BPCDL, BPS, BPSC) for a master-data reload | `extract_accounts.sql`, `branch_addresses.sql`, `supplier_bank_details.sql` | Run 5's files + `apply_run5_customer_fixes.py`, `renumber_branch_addresses.py`, `fix_suppliers.py`, `build_bpsc.py` | **not yet one step** (only needed if the accounts are reloaded whole) |
>
> Any account an order or item names must be in Sage X3 or in the set's own customer / supplier file - the check
> FAILs otherwise (it reads the set's YA004BPC / YA004BPS files as well as the target's lists).

### 0a. Open items – don't forget (kept current; last checked 8 Dec 10:20)

**Regenerating the load files is ONE command since 8 Dec 10:20 - section 12** (`scripts/regenerate.py`, proven to
rebuild the sent set byte for byte). Dormant products stay out (James, 8 Dec); one needed later comes across with
`scripts/bring_across.py` (section 12a).

**The top-up (8 Dec): the screens kept within 5 minutes of Sage X3 - LIVE on the server since 11:33 (scheduled task "SDI Sage X3 top-up", every 5 minutes as SYSTEM; both environments exit 0, 2-6 s a round; `x3_sync_task.log` and each exports folder's `sync.log`). 11:51 fix (rows handed back by the 5-minute overlap counted as changes every round): PC pull and robocopy. Still to do: laptop deploy for the architecture page.**

**The real-time cache (8 Dec 14:03, SCRUM-383 / LO-15): BUILT, tested on made-up data; for the NEW server - SDI-APP01 stays as it is (James 14:09: "the server has little memory.. maybe we deploy onto the new server and keep as is for now"). OFF unless the portal's .env says `X3_LIVE=1`; off, nothing changes (no worker, nothing held in memory, the 5-minute task as now). Memory: ~100 MB per environment on top of today's Search (~150 MB once opened), up to ~265 MB per environment with every data set held, ~180 MB more for a few seconds while a round rewrites routes.** A worker for each environment inside the portal service runs the same top-up round every 30 seconds (`x3_live.py`, read-only, 14 small questions); each data set is held in memory once and shared by every screen; SDI Sage X3 Search shows "● Live · Sage X3 as at …" and refreshes its own lists (filters, sort and scroll kept). The 5-minute scheduled task stays as the fall-back and stands aside while the worker's heartbeat (`_live_worker.json`) is fresh; one round at a time per environment (`_sync.lock`). Off, no restart: a `_live_off` file in an exports folder; `X3_LIVE_OFF=1` in .env keeps both off. To do on the new server: deploy, `X3_LIVE=1` in its .env, restart; check the badge and the logs.

**Product groups (8 Dec, SCRUM-382): BUILT 12:15 - the 🏷 Product groups tab in SDI Sage X3 Search reads ONLY Sage X3's product statistical groups (+ stock, orders, invoices), for the environment chosen - Selina tests on SDI Mig / We are SDI until go-live. Reports never take data from Access (James 12:05). Every screen and the top-up now refuse a day folder from the other environment. To do: PC pull and robocopy; `schema statistical` (server) to confirm Sage X3's node; laptop deploy for the route; Marc sets the groups up in a test environment; James + SDI decide the fields and list.**

**SDI Purchase Stock Invoice Match Sage X3 (8 Dec 14:51, SCRUM-384 / INT-X3-07): PROVISIONAL SCREEN BUILT, tested on made-up invoices; NOT on the server yet. Go / no-go Friday 11 Dec - testing ASAP (James).** Claude reads each invoice PDF (James 14:25: "details outside are ok.. we already have sagex3 outside"); matched to Sage X3 POs (Sage X3 numbers, or Access numbers via the legacy-number register) and receipts; read-only. To deploy: PC pull and robocopy; main-2026 (on James's OK) + laptop deploy + restart. (14:19: requirement on record.) Replaces Capture (reads supplier invoice PDFs, matches lines to PO receipts) + Access's Purchase Invoice Register (matched invoices on hold, released and posted by hand). Proposal: read the PDFs -> match each line to the Sage X3 PO line and receipt -> show matched / needs a look with the PDF -> later, post into Sage X3 (SDI Mig first; We are SDI only with Finance's sign-off). Read-only until then. Waiting on Farhana's full functional ask (asked 7 Dec; 12 questions below, 8 Dec 14:19). Training set: `\\sdi-dc01\shareddata$\Shared\Finance\Purchase Ledger\PL Invoices` (always the UNC path - James 9 Dec; read in place, never copied to git). **9 Dec 10:52: work status (To do / Query / Done + note, who and when) and a background reader (switched OFF until James says) built; the architecture page and guide say what does the analysis (Claude, not OCR or rules).**

**DAVE8 follow-ups (8 Dec 10:57): estimate materials pattern-matched or CREATED (reverses Marc's 30 Nov rule - tell Marc); the explorer reads a part loaded since 05:30 live from Sage X3. To do: PC pull and robocopy; reply to Dave (chat).**

**SDI Sage X3 Search - one Description (Dave, 8 Dec 09:12): built 10:35. To do: PC pull and robocopy** (no restart -
`x3_search.py`, the page and the guide are read from the repo), then James checks the parts list on We are SDI and
sends Dave the reply (drafted in chat).

James, 6 Dec: "we need to be keeping the .md up to date ... we shouldn't ever not remember anything like this". Every
open item is listed here until it's done; tick it off in the running log when it is.

**The Sage X3 files, 8 Dec 09:15 - THE COMPLETE SET IS READY, and passed the rules check.**
- `SDI_Mig_complete_set_7Dec2206.zip` (scratchpad `runs/`, private), from the 7 Dec 21:35-22:06 extract, made by
  `rules_gate.py --zip` after a PASS (127 pass, 6 issues flagged, 0 fail). Every extract row is in its file: PO 863,
  SO 3,891, WO 677, stock 8,478 lots, customer items 881, supplier items 2,212; nothing left out at the extract (all
  no-account / blank-code counts 0). Load first: 29 customers (64 addresses) and 15 suppliers SDI Mig doesn't hold
  (0a-0c), 640 products and costs, 1,143 BOM lines, 1,277 route operations. Hand-over workbook
  `0_Everything_accounted_for_7Dec2206.xlsx`: extract vs set counts, load order, 'Issues to fix' with owners.
- ~~James runs `sql/fix_new_supplier_codes_2026-12-07.sql`~~ **done 8 Dec 09:19: CORRECTED 11, suppliers not on 5xx 0.**
  ~~Send the zip to Acuity~~ **sent by James to Ethan, 8 Dec.** Ethan resets SDI Mig's transactions first, then loads
  in the workbook's order, **by 9 Dec** (past dates are set to 09/12/2026; later = rebuild, no new extract). The 7 Dec
  stock zip is superseded.
- **Everything still to resolve, by owner, is in ONE register (Claude Doc, private, 8 Dec 09:30):
  "SDI Mig reload – workarounds, assumptions and open issues"** https://claude.ai/artifact/WhiUtwFQi4qN7StZxhri1m -
  James J1-J7 (NEWC / NEWS 3 / 58, 30 status-C lines, dormant products, merged codes, the load date), Marc M1-M7 (S
  codes and parent BOMs naming the PHANT, 28 works orders on bought-in products, 11 with no BOM, 1 with no route,
  FGML valuation, 69 zero-cost), Finance F1-F8 (22 SO + 1 PO negative lines, WIP GBP 242,263.59 on 38 works orders,
  the TB, accounting date, intercompany, account checks, 150 twin lots, FIF in We are SDI), users U1-U7 (38 fully-made
  works orders, 2,522 lots at A001, 942 zero-price SO lines, past dates), Acuity A1-A8. Keep it current with this
  section; the counts come from the set's files (the earlier "39 fully made" / "22 negative" were 38 / 22 SO + 1 PO).

**Where it stands, 7 Dec 16:00 (James: "what items are still outstanding and can we not work them out?")**
- **We can work out ourselves (no one to wait for):**
  - Selina's two deferred orders (10017141, 10017198): a standalone sales order file of each order's positive lines from the 2 Dec extract; the negative lines listed for credit notes.
  - A sub-part's standard cost (asked of Marc): default to each sub-part's own estimate lines (materials + labour per sub-part); the parent keeps the estimate's unit cost. Tell Marc what we did instead of waiting.
  - The Regional Revenue drill-down document: add the FG_OUTSRC and Access sub-con examples now; the Sage X3 sub-con case after the field check.
  - Each screen's 📖 button to open its full guide (SCRUM-380 leftover).
  - James Ryan's UK sub-con suppliers: suggest them from Access (suppliers on purchase orders raised against works orders) once the history SQL has run; he confirms the ticks.
- **Needs a command from James (minutes each):** the field check for the sub-con gap (the 16:00 attempt printed nothing: set `$env:X3_API_CONFIG`, then run it with the **server's Python, `& "C:\Program Files\Python310\python.exe"`** - `C:\Python314` is the PC's, not the server's); the 2026 Access history (SSMS, converter, copy); the `wo_operations` 3-row trial (LO-13); `access_part_invoiced_check.sql`; deploy step 7 (screens and passcodes); after 05:30 on 8 Dec, the FG_OUTSRC check; passcodes in person; security (DB password, BrightHR secret, private repo).
- **Waiting on others, with the default if no answer:** Acuity (import rights for the 146 and the stock load; FGML valuation - default STD; Ethan's grouping check - default reload with the consolidated set after a reset; Ellis Gee's user; drawing / revision fields; country of origin; import logs, aged reports, TB); James Ryan (sub-con ticks, FG_OUTSRC fit, design tags); Dave (DAVE6 cells; materials divided - default yes, as built); Rachael (5); Simon (1); Claire (6); Finance (22 negative order lines as credit notes; accounts with no Sage code).

**Emails drafted, for James to send:**
- **Marc (8 Dec, 09:45): the reload's 7 decisions** (register M1-M7 + Production's 38 fully-made works orders), and
  **Jim and Claire (8 Dec, 09:45): Finance's 8 items** (register F1-F8 + the 2,522 lots at A001 for Jim). Answers by
  Fri 11 Dec. Attach `0_Everything_accounted_for_7Dec2206.xlsx` (and `PHANT_to_S_codes.csv` for Marc; the 0a / 0c
  workbooks for Jim and Claire) from the zip. Share the register doc with them first, or drop its link.
- ~~**James Ryan (7 Dec, 19:00): ONE combined email**~~ **SENT by James (~19:05), with the PDF board pack.** Waiting on James Ryan: UK sub-con ticks (★ two suggested), design tags, by Fri 11 Dec. Earlier note: **ONE combined email, replacing his unsent draft** (sub-con on works orders + board pack buttons + 2025/2026 from Access loaded + ★ suggestions + asks). Server updated (robocopy done, board pack buttons visible). Attach only the PDF board pack made from the screen. Earlier note - **James Ryan (7 Dec, 18:50): the board pack.** Regional Revenue now has 2025 and 2026 from Access, the Excel and PDF board packs and the new charts; asks: tick the UK sub-con suppliers (two ★ suggested), tag design products, by Fri 11 Dec. Attach ONE file: the PDF board pack made from the screen (Year to date, 🖨 Board pack (PDF) → Save as PDF). **Send after the PC pull + robocopy**, so what he opens matches. Passcode in person.
- **Dave (7 Dec, 10:15): Live Orders.** Press ↻ Regenerate on We are SDI to see the PO; a browser refresh only reloads the last board.
- **James Ryan (7 Dec, 10:15): reply to his answers.** Covers the works-order point (FG_OUTSRC), the UK bought-in / sub-con split, 2026 from Access, and board only.
- **Charlotte:** the screens and who shaped them, the reconciliation, and James's feedback on the team.
  - Attach `SDI_Intelligence_built_with_the_team_for_Charlotte.pdf` (with the feedback; sent in chat, **not in git**) and `Finance_automated_reconciliation.pdf`.
- **James Ryan (re-issued 7 Dec):** Regional Revenue is a beta for testing; to finalise and switch on this week; 10 questions, answers by Wednesday 9 Dec. Attach `Regional_Revenue_Sage_X3_walkthrough.pdf` (the board write-up and the step-by-step guide in one, 18 pages). The passcode is given in person.
- **Rachael (re-issued 6 Dec, 17:45):** everything she asked for, the capacity charts and, new, prototype hours in the load; **5 questions** (the 5th: the prototype allowance). Attach the updated `Live_Orders_Capacity_how_to.pdf` (section 7 added).
- **Simon and James Ryan (6 Dec, 17:45; replaces the Simon / Dave PROT email):** prototype work, the PROT rule and Live Orders' prototype works orders. Attach `Prototype_work_whats_new.pdf` (new, with before / after pictures) and `Prototype_Orders_how_to.pdf`.
- **Dave (6 Dec, 17:45; replaces the Part No. box email):** the Part No. box, the single-part stop fixed, the new step-by-step guide, three questions. Attach `Estimate_to_SageX3_how_to.pdf`.
- **Send Rachael's, Simon's and Dave's after the PC pull and robocopy**, when the estimate fix and LO-13 are on the server.
- ~~Sue and Lee~~ **sent by James, 6 Dec.**
- ~~Rachael, Simon / James Ryan, Dave, James Ryan (Regional Revenue)~~ **sent by James, 7 Dec.** Waiting for their answers.
- ~~**Selina, Sue and Dave (7 Dec): SDI Sage X3 Search.**~~ **Sent 7 Dec** (tracker).
- **Dave (7 Dec, 11:15): DAVE6.** The division (materials too: ask him to confirm), the DAVESUB3 / DAVESUB6 typos, row 66, the Parts tab "Lines ÷" (live since 11:14). Attach the updated `Estimate_to_SageX3_how_to.pdf`.
- **Opening stock to Marc and Jim (cc Ethan): NOT sent after all** (James, 14:50: "I didn't send anything yet"); the consolidated set replaces it. Earlier note: ~~sent by James, 7 Dec 11:19~~ (reply on Marc's "Location List": To Marc, Ethan; cc Jim), with the zip and what each file is. **The asks weren't in it**, so a follow-up on the same thread is drafted (11:45): FGSL stock-managed **and FIF**, reaching the FGSL already loaded and We are SDI; FGML's valuation; FIF takes the stock line's price; TUNN / WH02; go-live's stock date; who creates the S codes.
- ~~**PHANT works orders and SO lines to Marc (cc Ethan, Jim)**~~ **sent by James, 7 Dec ~11:44.** Waiting on Marc (works orders, parent BOMs) and Ethan (the 102 SO lines).
- ~~**The top-up set (7 Dec, 12:00)**~~ **superseded at 14:20 by the consolidated set** (James: "the consolidated all combined files"; the top-up hadn't been sent or loaded).
- **The consolidated set (7 Dec, 14:20): ONE complete set for a reload after Ethan resets SDI Mig's transactions.** **14:50, checked row by row: it holds everything** - the five 3 Dec files, the stock zip and all that was held back (log). Nothing has been sent to Acuity today; this is the one to send (`SDI_Mig_consolidated_2Dec1851_all_files.zip`, scratchpad, private; email drafted). It also fixes the 3 Dec order grouping (below). See the 14:20 log.
- ~~**Stock on its own to Marc and Ethan**~~ **SENT by James, 7 Dec ~15:45** (`SDI_Mig_opening_stock_2Dec1851_stock_date_20261201.zip`: 146 products, 146 costs, 8,363 lots; the FGML valuation question; Ethan to check one 3 Dec order for the grouping). Waiting on Acuity: rights for James to import the 146 products in SDI Mig (or Ethan loads them), then the stock; Marc on FGML valuation; Ethan on the order grouping. Then compare Sage X3's import log and stock valuation with the file.
- **Regional Revenue: UK sub-con jobs on works orders - one gap (James, 7 Dec ~16:00: "have we included works orders for UK sub contracted work including drill downs?").**
  - **Covered:** (1) FG_OUTSRC products: the works order is set aside and the line follows its PO, so a ticked UK sub-con supplier gives Sub-con UK; the drill-down shows "WO … set aside: FG_OUTSRC" and the PO. (2) Access history (2026 before Sage X3): a PO raised against the job's works order to a ticked UK sub-con supplier gives Sub-con UK (`po_wo_subcon`); the drill-down says so.
  - **Gap: Sage X3's own lines.** A job made on a works order whose product isn't FG_OUTSRC still counts in-house, even when a sub-con PO was raised for that works order: the purchase order line fields we read (`x3_api.py` po_lines) carry no works order. **Next (read-only, server window):** `x3_api.py fields x3Purchasing.purchaseOrderLine x3Manufacturing.workOrderOperationLine` to see whether a PO line names its works order, or a works order operation is marked subcontract; then the same rule as Access (field names never guessed).
  - The drill-down document (`Regional_Revenue_drill_down`, 08:58) predates the sub-con rules: to update with a Sub-con UK example once the gap is closed. James Ryan's email reworded to say this.
  - **15:58: gap closed.** James's `fields` run (server, `C:\SDI_X3\x3_fields_subcon.txt`): `purchaseOrderLine` has **`workInProgressOrderNumber`** (the works order a PO was raised for), `workOrderInProgressType` and **`salesOrder { id }`**; `workOrderOperationLine` has `subcontract`, `businessPartner { code }`, `purchaseOrder`.
    - `x3_api.py`: the three PO line fields added to po_lines' optional fields (each tried, kept if Sage X3 accepts it).
    - `regional_revenue.py`, Sage X3 lines now as Access: tag → **a PO on this order's works order to a UK supplier ticked sub-con = Sub-con UK** (`po_wo_subcon`, evidence "PO … on WO …") → the order's works order = in-house (not FG_OUTSRC) → **a PO raised for this sales order = its supplier's country** (`po_so`) → the project's PO → made → latest PO. Reason texts and the line detail made neutral (both sources).
    - Tested on made-up data: a made part on a works order stays in-house with no sub-con PO, or with one to an unticked supplier; with a ticked UK sub-con supplier's PO on that works order it becomes Sub-con UK; a PO raised for a sales order decides that line's supplier (China in the test). The page's script parses.
    - To the server: PC pull + robocopy (no restart); then **Read fresh from Sage X3** on Regional Revenue so the PO lines come with the new fields. **Done 16:00:** pull `a4000f7..a54c246`, robocopy copied 9 files. Next: Read fresh, then check today's `po_lines.json` carries `workInProgressOrderNumber`. The guide and board PDFs still describe the earlier rules: to refresh with the drill-down document.
    - **~16:05, James's count: 0** matches of `"workInProgressOrderNumber": "<value>"` in `X3_exports_UAT\2026-12-07\po_lines.json`. Not yet known which: the file predates the deploy (Read fresh not pressed since 16:00), or the key is there but empty (no PO on We are SDI raised against a works order - plausible on the test system). **Check (server, read-only):** the file's time, how many lines carry the key at all, how many have a value. Until a sub-con PO exists on a works order, the rule has nothing to show; it is ready.
    - **16:15, answered (James's check):** `po_lines.json` written **16:06:58** (after the deploy, so Read fresh ran); the key is on **1,098** PO lines (the field is read); ~~**0** carry a works order~~ **(wrong - corrected 16:50: that 0 was counted on the file before the 16:06 Read fresh; 1,095 carry a number, but a WPJ-… work-in-progress number, not a works order)**; **17** carry a sales order. ~~So We are SDI has no PO raised against a works order yet~~ (see the 16:50 correction) - the Sub-con UK works-order rule is live and waiting for one (or for go-live). The PO-for-this-sales-order rule has 17 lines to act on. **Deployed 16:12:** pull `a54c246..9a12a34`, robocopy copied 12 files (the refreshed guide behind 📖, the line-detail wording). James Ryan's email can go. **SENT by James (~16:20)** - one attachment, the board PDF.
    - **16:35, James: "can I check the works orders? Do we have any to check?"** New read-only `regional_revenue_wo_check.py` (reads the exports folder only): lines decided by a works order (in-house), FG_OUTSRC set aside, Sub-con UK via a PO on the works order, PO raised for the sales order, PO lines naming a works order / sales order, works orders and whether their sales order is invoiced, and **works order operations with a sub-con supplier**. The field list (x3_fields_subcon.txt) shows an operation can carry `subcontract`, `businessPartner { code }` (the sub-con supplier) and `purchaseOrder` - a second way Sage X3 records sub-con work, which may hold it even where no PO line names the works order. These four are now read (optional fields on wo_operations; Regional Revenue's Read fresh now pulls wo_operations). **Next: PC pull + robocopy, Read fresh on Regional Revenue (We are SDI), run the check (server).** If operations name a ticked UK sub-con supplier, extend the rule to use them (not built until the values are seen).
    - **16:50, James ran the check (We are SDI, after Read fresh):** 33 Sage X3 invoice lines. (1) **2 lines made on a works order for their sales order** (£22,009.62; invoice SIN-S01A00012 / SON-S01A000001, works orders MFG-S01A000001 and -000002) - to check in Sage X3. (2) FG_OUTSRC set aside 0. (3) Sub-con UK via a PO on the works order 0. (4) **2 lines decided by a PO raised for the sales order** (£14,428.44: POH-S01A000311 China, POH-S01A000303 Poland) - to check. (5) 1,098 PO lines; **1,095 carry a `workInProgressOrderNumber`, but they read WPJ-S01A…** (one per PO line, in sequence), while works orders are **MFG-S01A…** - so it looks like each PO line's own work-in-progress record, not the works order it was raised for. The rule only matches a number that is a works order, so nothing misfires; the check now shows the number prefixes, `workOrderInProgressType` and how many are real works orders. 17 name a sales order. (6) 111 works orders, 110 for a sales order, 2 of those invoiced. (7) **875 operations, `subcontract` = no on all, no supplier on any.** **So We are SDI has no sub-con work on works orders to check, by either route.** Sub-con ticks: none found beside the exports (James Ryan hasn't ticked yet).
    - **17:20, James's re-run of the check:** `workOrderInProgressType` = **supplierOrder** on all 1,095 WPJ numbers - confirmed: each PO line's own work-in-progress record, never a works order. On We are SDI James Ryan can see **2 lines made on a works order** (SIN-S01A00012) and **2 decided by a PO raised for the sales order**; there is no sub-con work on any works order, and nothing for him to enter. **Real works orders and sub-con on them come with 2026 from Access** (Access keeps the works order a PO was costed to, `POR_COST_WO`). The check gained section 8: Access lines by how decided, and the **UK suppliers on POs costed to invoiced 2026 works orders - the suggested sub-con tick list for James Ryan**. James asked to load 2026 from Access now: steps given (SSMS → converter → copy → reload → check).
    - **17:05, board pack and charts (James: "exports for james or make the graphs and charts much more professional")** - built, tested on made-up data, **not yet on the server: PC pull + robocopy (no restart)**:
      - **⬇ Excel board pack**: a real .xlsx made in the browser (nothing sent anywhere) - Summary (what it covers, revenue by source with last year and the change, made / bought, UK / export), By month (with the same month last year), Customers, Products, Invoice lines (every line, how decided, PO / WO, supplier, country) and Notes (rules, ticks, data dates); £ / % / date formats, frozen headings, filters. Checked with openpyxl and LibreOffice.
      - **🖨 Board pack (PDF)**: the screen on two A4 landscape pages in the light theme, with a heading saying what it shows (print window → Save as PDF).
      - Charts: **Change on last year, by source** (diverging bars from a centre line, figures in text ink); **Revenue by month** gets **£ revenue / Share %** and a **same month last year** line, and its tooltip the share and the change; **made vs bought** moved under Sold to so the eight sources sit in two even rows; top tens show the account code / description beneath the name / code. CSV moved to "⬇ This table (CSV)" above the table.
      - Fixed: "data of T/_U/ex" under the title once `access_history.json` sits in the exports folder (only date-named folders count now).
      - Guide (📖, step 4 and new step 13), board write-up and walkthrough rebuilt; the top pictures retaken (they predated UK bought-in) on made-up data with a made-up 2025.
    - **Earlier conclusion corrected:** at 16:15 I said 0 PO lines carried a works order. That 0 came from James's first count, run on the file before Read fresh added the field. The truth: 1,095 carry a WPJ number, not a works order.
    - **Next:** PC pull + robocopy, run the check again (no Read fresh needed) for section 5's breakdown. If WPJ is each PO line's own record, the PO → works order link for sub-con comes from the operation (`purchaseOrder`, `businessPartner`) - nothing to see on We are SDI until a sub-con operation exists (ask Acuity / Jim whether one can be set up in We are SDI, or wait for live).
    - **16:10, documents refreshed** (James: "yes refresh the documents for James Ryan"): `Regional_Revenue_how_to` (rules table, step 8 with a Sub-con UK line and a PO-for-this-SO line opened, step 10 "the tick also covers works orders sent out", step 12), `Regional_Revenue_for_the_Board` (flow step 2, Acuity's project point, assumptions, his answer 5, a Sub-con UK line picture), `Regional_Revenue_drill_down` (new sections: UK sub-con work on a works order; a PO raised for the sales order) and the walkthrough PDF (board + guide, 25 pages). Pictures from a test copy on made-up data (PO-SUBCON-1 on WO-DEMO-1 to a ticked UK supplier). The rules picture retaken from the screen's new text.
    - Page wording: the line detail said "the works order went to <supplier>"; now "part of the works order was sub-contracted to <supplier>". Deploy: PC pull + robocopy (no restart).
- **Dave (DAVE6) and James Ryan (Regional Revenue) emails re-issued 7 Dec ~15:45, with the HTML guides attached** (`Estimate_to_SageX3_how_to.html`; `Regional_Revenue_for_the_Board.html` + `Regional_Revenue_how_to.html`). **Dave's SENT (~16:00).** James Ryan's reworded for the sub-con gap, to send; **16:10 redrafted again** now the gap is closed. **James: "he won't want so many documents" - ONE attachment: `Regional_Revenue_for_the_Board.pdf` (11 pages, ~1 MB)**; the step-by-step is the screen's 📖 User guide (refreshed on the server by the PC pull + robocopy, so deploy before sending).
- **15:00, James: "why are we sending so many things? What does stock depend on?" Recommended: send the stock on its own now** (`SDI_Mig_opening_stock_2Dec1851_stock_date_20261201.zip`: 146 products, 146 costs, the stock; its stock file is byte-identical to the consolidated one). The stock depends only on its products (the 146: 128 PHANT S codes + 18 SDI Mig lacks, with costs), FGSL stock-managed (done), the locations (in SDI Mig) and the stock date (01/12). Not on customers, suppliers, open items or orders - and no reset, as stock wasn't in the 3 Dec load. The orders follow separately once Ethan says what SDI Mig made of the 3 Dec grouping (the consolidated set is ready for that).
  - **Checked line by line, 15:10 (all 8,363 lines):** stock date 20261201 on every line; every location is in Jim's listing (4,092 on A001, none on the stray EXT BARD); 4,809 products named - 4,663 in SDI Mig, 146 in the load-first file, 0 in neither; all 146 have a cost line; no line on a PHANT; categories RAWML 4,139, FGSL 2,563 (stock-managed since Jim's change), FGML 1,661; every line's unit is its product's stock unit. 442 lines carry a zero price (no cost in Access) - they load at zero value.
- **FGSL: done in SDI Mig (Jim, 7 Dec):** category FGSL 'Managed'; FGSL product-site records 'Managed' and 'FIF'.
  - **7 Dec 15:00, trimmed from the email (James: what have we put in, are we still asking):**
    - **We are SDI's FGSL setting:** not needed for this SDI Mig load. **Go-live checklist:** FGSL Managed + FIF (category and product-site) in the folder that goes live.
    - **FIF takes the stock line's price:** not asked; checked after the load instead (Sage X3's stock valuation against the file's £ per line).
    - **Parent BOMs naming the PHANT part:** already with Marc in the PHANT email (~11:44); not blocking the load (it's MRP afterwards). Nothing in the files changes a parent BOM.
    - **14:57, James: Marc's PHANT note is the agreement ("marc told us this").** Marc's "Not sure what may be still open on PHANT" answers the ~11:44 email: nothing else is open for him. The set follows his rule throughout - a PHANT part that needs to carry anything (stock, an open sales order line, an open works order) gets a new code, code + S, FGML, "a BOM created if needed" (only the works orders need one: a copy of the PHANT's BOM and route); James creates the codes before the upload (files 1-4). Parent BOMs are left as they are; no PHANT question goes back to Marc. The consolidated email says this in one paragraph.
    - **FGML's valuation:** the one question kept. The stock lines carry Access's lot cost whatever the method; with STD, Sage X3 values FGML stock (£0.58m) at standard instead.
    - **Past dates:** order lines due before 09/12 carry 09/12/2026 (Sage X3 refuses a past required date). Fine if the load is by 9 Dec; otherwise rebuild with a later `--required-date` (each file's "Re-dated" sheet lists the Access date).
- **The 3 Dec order files grouped some lines under the wrong order** (14:20 log): 195 of the 979 sales orders and 47 of the 247 purchase orders in those files mix accounts. Ethan to check what SDI Mig made of them; the consolidated reload replaces them.
- ~~**Dave (7 Dec, 09:35): several-part estimates built** (his DAVE5).~~ **Sent: Dave answered at 10:29.** It covers the A5 parent and each column-A code as its own product, BOM and route; DAVE5 reads as 22 parts; row 66 (BOP METAL 0066, no quantity) is the one thing to fix; four questions. Attach the updated `Estimate_to_SageX3_how_to.pdf`. **Send after the PC pull and robocopy** below.
- ~~Optional: a short reply to Marc closing off the revenue question.~~ **Sent by James, 7 Dec.**
- In person: the new Daily Sales passcode to Selina (and Charlotte); the server was restarted at 16:00, so it's live. The Regional Revenue passcode to James Ryan.

**To run (the laptop chat's deploy, checked 6 Dec 15:30):**
- ~~Steps 3, 5 preview, 4, 5 `-Apply` and 6~~ **done 6 Dec:** the server runs `edcac3f9`; the guard is gone; the restart took in the 12:54 Daily Sales passcode.
- ~~Confirm the guard is gone in the server window~~ **done 6 Dec:** the check printed nothing.
- Still to do: step 7 (check every screen, and both passcodes).
- Step 8 (push to jbgray1874, which is **public**): only once the laptop chat confirms its new commits hold no customer or contact names, account data or secrets; otherwise after the repo is made private.
- Step 9 (Kayleigh's code by email): replaced. The Monday2Friday code is now made on the server (SCRUM-381, below) and given in person or by phone; Kayleigh's email goes without it.
- **From then on:** Sage X3 portal changes reach the server only through the laptop's deploy. Before every `-Apply`, the laptop merges jbgray1874 `main-2026` and checks it's in. Never run the installer's `--apply` or `add_m2f_to_portal.py` on the server again; the passcode commands are still fine (they only write `.env`).

**To build:**
- ~~**Regional Revenue, to finalise by Fri 11 Dec (James Ryan's answers, 7 Dec)**~~ **built 7 Dec, 10:50** (log): the FG_OUTSRC rule, UK bought-in / Sub-con UK by supplier marks (UK suppliers tab), and 2026 from Access. **Still to do:**
  - PC pull and robocopy. No restart: the engine, page and guide are read from `C:\SDI_X3\repo`.
  - ~~Load **2025 and 2026** from Access~~ **LOADED 7 Dec 18:25** (2025 'L' 14,911 lines £37,475,780.57; 2026 'C' 13,973 lines £35,603,724.62 to 07/12/26; on the server's UAT exports folder). Earlier note: Load 2025 and 2026 from Access (James, 7 Dec 17:35: "make the extract take both years"): run `regional_revenue_history.sql` (read-only) in SSMS → Results To File `C:\SDI_X3\regional_revenue_history.rpt`, then `regional_revenue_history.py` (PC) → `C:\SDI_X3\access_history.json`, then copy it into the server's UAT exports folder. **17:30: James's copy failed - the file didn't exist yet (SSMS and the converter hadn't run).** Re-run in early January for December.
  - James Ryan ticks the UK sub-con suppliers and tags the design products (he's a director: he gets the passcode and does it himself).
  - After 05:30 on 8 Dec, check the FG_OUTSRC rule on real accounting codes (the Ledger check tab, and the note that counts the works orders set aside).
- ~~SCRUM-379 (LO-13): Live Orders and prototype works orders.~~ **Built 6 Dec:** a works order whose part has no BOM or route of its own uses the works order's own components and operations. **To confirm:** one 3-row trial pull of `wo_operations` on We are SDI, to check the time units on real data.
  - First, read-only: `x3_api.py fields x3Manufacturing.workOrderOperationLine`, then `pull wo_operations --limit 3 --env uat`.
  - **6 Dec:** the first try said "No settings yet". The settings aren't under James's own Windows account. Set `$env:X3_API_CONFIG` from the portal `.env` first; the command is in the chat.
- ~~SCRUM-380 (DOC-01): guides for Estimate → Sage X3 and Tracker Sage X3.~~ **Done 6 Dec:** `Estimate_to_SageX3_how_to` and `Tracker_Sage_X3_how_to`. Still to do: link them from each screen's 📖 button; it opens the in-page guide today.
- **Reconciliation:**
  - the load files → Sage X3 check for the ledger items;
  - the online Reconciliation Sage X3 screen (a mock-up only so far).
- `access_part_invoiced_check.sql`: run it to size the part-invoiced cases.
- Selina's two deferred orders (10017141, 10017198).
- **Monday2Friday access code made on the server (SCRUM-381): built, then held, 6 Dec. James: "pls let's not deploy this".**
  - Taken back out of both routes to the server: reverted on `main-2026` (b1489c00, so the laptop's merge brings nothing) and the installer's `--m2f-passcode` removed from this branch. Monday2Friday works exactly as before: its code is made in its own Settings.
  - Kept in history to bring back: `git revert b1489c00` on `main-2026`, and the installer from f46da3b8.
  - The gap it closed is still open: on the office link anyone who has the code can change it or turn it off.

**Waiting on answers:**
- ~~**James Ryan:** the 10 Regional Revenue questions~~ **answered 7 Dec, 09:59** (see the log). Now waiting on him for:
  - the list of UK sub-con suppliers, or he tags them on the screen;
  - whether the FG_OUTSRC rule fits his sub-con jobs;
  - who tags design products, now that the screen is board only.
- **Rachael:**
  - the work centres per process;
  - Joinery assembly (which week);
  - the standard hours;
  - WO due date or SO ship date;
  - the prototype allowance, now prototype hours are in the load (6 Dec).
- **Simon:** that prototype works orders carry their materials and operations in Sage X3, and REP-14 settled.
- ~~**Dave:** the part-code cell, the template box, multi-part estimates~~ **answered 7 Dec**; ~~his amended DAVE4 file~~ **received (DAVE5) and built, 7 Dec 09:35.**
- ~~**Dave (asked 7 Dec 09:35)**~~ **answered 10:29** (log): sub-part lines are per parent, so divide; rows 121–123 are SUB3 / SUB6 materials; descriptions OK. **Built 11:15.** Dave's DAVE6 has two column-A typos and row 66 still blank (email drafted). **DAVE8 (Dave, 7 Dec 17:18, a fresh parent on the same estimate): the same three cells, A121–A123, still say DAVESUB3 / DAVESUB6** while its BOM (H90, H93) and labour rows (192–199) say DAVE4SUB3 / DAVE4SUB6 - the stop is right; the message now says so (20:40). **Reply SENT by James (~20:50); on the server (robocopy done).** Waiting on Dave's corrected DAVE8.
- **Marc:** a sub-part's standard cost (the estimate's unit cost is the whole assembly's, so it goes on the parent only): X3's cost roll-up, or from the estimate's lines?
- **Acuity:**
  - **Opening stock (YA004SMR, asked 3 Dec, still open):** ~~the location list~~ (**received 7 Dec, 10:45**), ~~the stock date~~ (**01/12/2026, answered 7 Dec**), lot cost or standard cost, the 205 PHANT lots (~£40k), FGSL stock-managed.
    - 7 Dec: Jim sent We are SDI's location **types**: BARD, DESP, EXT, GDSIN, INT (to delete), TUNN, WH01 and WH02. He asked whether Marc sent a full location listing for each, and offered to resend. **Answer: yes, please resend.**
    - Marc's 22 Oct list has BARD, GDSIN, DESP, EXT and WH01 (just A001). **TUNN and WH02 are new.** What's needed is every location code under each type, not just the types.
    - EXT's description reads "External Location (Delete BARD…" (cut off): is BARD going?
    - **7 Dec 10:45: the full listing came (`Locations.xlsx`, Sage X3's own export): good enough to build the stock file.** 2,475 locations, each with its type: the 22 Oct list again (BARD 2,310, GDSIN 144, DESP 8, WH01 A001) plus an EXT location called BARD (EXT now 8) and 4 INT (to delete, given no stock). **TUNN and WH02 have no locations in it.** Mapping in the 10:50 log.
    - Left with Jim, not blocking: locations under TUNN / WH02 if stock should go there. ~~Whether "Delete BARD" means the EXT location or the BARD type~~ **answered 7 Dec 11:30: BARD is its own type; all BARD stock is in the list; the stray EXT location BARD is deleted after RTZ.** No stock maps to it (checked), and the build now leaves it out.
    - **FGSL: Marc asked Jim (7 Dec)** whether to set FGSL to stock-managed (it is still "Not Managed") and its valuation from STD to FIF, as RAWML. Jim's decision; **James has followed up with the questions below.** Recommended: yes to both. With FIF, the bought-in stock (RAWML and FGSL) should load at Access's lot cost and match Access. Asked with it: that the change reaches the 451 FGSL products already loaded (not only the category), in SDI Mig and We are SDI; that a FIF line takes the SMR price as its cost; and which method FGML and PHANT use (if STD, made stock is valued at the YITC standard, not Access's lot cost).
    - **Stock date: 01/12/2026 in the file** (reply to James's status table, 7 Dec): SMR Posted Date 20261201, `--stock-date 20261201`. Go-live's date (20261231 in section 6.9, or 01/01/2027 by the same pattern) to confirm. **James, 7 Dec 14:55: don't ask again in the email - the stock date was answered (01/12 in the file).** Checked: all 8,363 lines of the consolidated stock file carry 20261201; the go-live date is a later point.
    - Still open: made-product cost, ~~the 205 PHANT lots~~ (done as agreed, 11:35: on their S copies), and FGSL until Marc has made the change.
    - **PHANT (Marc's note, 7 Dec: "Not sure what may be still open on PHANT. To confirm what was agreed"):** a PHANT with stock gets a NEW code (suffix of SDI's choice), FGML, a BOM only if needed (not for stock); **James remaps the stock to the new code and creates the code before the stock upload**; if these delay the upload, bring them in later.
      - Done in the file sent: suffix **S** (as Run 5, 20 Nov), 128 products, FGML, no BOM; 205 lots (£40k) remapped ("Moved to S copy").
      - **Open: the 128 codes aren't in SDI Mig yet. Marc's note settles it: SDI creates them.** ~~SDI loads it through the import route the Estimate page uses~~ **No: SDI Mig has no Classic SOAP pool** (`x3_soap.POOLS` has We are SDI's SDIEST only), so the portal can't import there. **James imports them in SDI Mig by hand: Usage → Imports, template ZSDIITM with `ZSDIITM_PHANT_S_codes_128.txt`, then YITC with `YITC_PHANT_S_codes_128.txt`** (`PHANT_S_codes_for_SDI_Mig.zip`, split 11:50 from the load-first files; the 18 other products in their own pair). Ask Acuity to confirm James can run those imports in SDI Mig.
      - If they hold up the upload: rebuild without `--stock-all` (with `--hold-phant`) and the 205 lots come out, listed, to bring in later.
      - **Why the products come first:** every stock line names its product (column H). Sage X3 rejects a line whose product isn't in SDI Mig, or isn't stock-managed. So the 228 lots on the 146 products (£86k) need ZSDIITM / YITC loaded first, and the 2,563 FGSL lots (£2.79m) need the FGSL change. The other lines don't depend on either.
      - **James, 7 Dec 11:45: agreed.** Wait for Ethan's reply. If loading the 146 is SDI's, load them create-only into SDI Mig before the stock. **11:50: Marc's note says the S codes are SDI's** (above); the 18 other products: Ethan to say whether they come with December's master data or SDI loads them too.
    - **PHANT still open beyond stock** (the agreement covers stock only):
      - **102 open SO lines on 50 PHANT products** (~£324k), held back from the 3 Dec load. All 50 have an S copy: once the S copies are in SDI Mig, the lines can be remapped and loaded the same way.
      - **406 works orders on 348 PHANT products**, held back. Only 63 have an S copy (they're made, not stocked, bought or sold). Needs a decision (asked 3 Dec): S copies for PHANTs with open works orders too (with a BOM and route, which a works order needs), or leave those works orders out.
    - **James, 7 Dec 11:40: "we can't hold ANYTHING back."** So the SO lines and works orders go in too:
      - **Works orders: a question for Marc.** All 348 PHANT parts have a BOM and route in our build, so each can get an S code (285 new; none over 20 characters) with a copy of its BOM and route (the works order file uses BOM 10 and routing 10). **But 336 of the 348 are components in other BOMs.** Today a PHANT is exploded into its parent's works order; once it's made on its own works order, a parent BOM that still names the PHANT would pull its materials again. Marc to decide: give PHANT parts with open works orders an S code, and should parent BOMs then name the S code?
      - **SO lines: not a question for Marc** (sold PHANTs get an S code: the Run 5 agreement). 102 lines (£324k) on 52 orders; **43 of those orders were loaded on 3 Dec without these lines**, and the import makes new orders, it doesn't add lines. A question for Ethan: add the lines by hand in SDI Mig, or load them as extra orders. At go-live they go in with their orders.
      - **Everything else held back on 3 Dec, for the same rule:** SO 57 lines and PO 67 lines on products SDI Mig lacks (the 116; load first, as for stock); WO 14 on products SDI Mig lacks, 12 with no BOM 10, 1 with no route 10; 21 SO and 1 PO negative-value lines (X3 needs credit notes: Finance); lines dropped for accounts with no Sage code (SO 66, PO 8, customer items 9, supplier items 34: intercompany and expense accounts left out on purpose, and accounts opened since 18 Nov). 39 works orders have nothing left to make, so there's nothing to load for them.
      - Email to Marc (cc Ethan, Jim) drafted.
    - **Draft SMR built 7 Dec 11:00** (log): 8,135 lots, £4.53m, dated 20261201, on Jim's locations. **FGSL is 2,545 of those lots, £2.75m (61%)**, so Marc's FGSL change decides most of the load. Not sent.
    - **11:10, James: "we don't want to hold anything back".** Rebuilt with `--stock-all`: **all 8,363 lots, £4,614,648.59**. The 205 PHANT lots go on their S copies; 146 products must be loaded first (128 S copies, 18 SDI Mig lacks), cut into their own ZSDIITM / YITC files.
    - **SENT 7 Dec 11:19 (To Marc, Ethan; cc Jim), with the zip and the files explained; it asked only for files 1 and 2 to be loaded and FGSL set to stock-managed.** The rest goes in the follow-up (drafted 11:45). Waiting on Acuity for: FGSL stock-managed + FIF (Marc to go ahead); load the 146 products and costs; FGML's valuation method; that a FIF line takes the SMR price as its cost; TUNN / WH02 locations if wanted; ~~BARD~~ (answered 11:30); go-live's stock date. Then Ethan loads the stock.
  - **A Sage X3 user for Ellis Gee (PM):** asked of Jim, 7 Dec.
  - SDI Drawing Number / SDI Revision Number columns on ZSDIITM;
  - country of origin;
  - import logs, aged reports, TB lines and order counts (asked 4 Dec).
- **Claire:** her six answers (asked 4 Dec).

**Server and security:**
- ~~Restart SDIIntelligence once more~~ and ~~remove the guard~~: **done 6 Dec** in the laptop deploy. Don't run `--apply` again; the passcode commands are still fine.
- ~~PC pull and robocopy~~ **done, checked 7 Dec 07:09:** robocopy found all 2,529 files identical on the server (Copied 0), and the portal is on `edcac3f9`. The estimate fix, LO-13 and the guides are on the server. Next: Regenerate Live Orders.
- Change the DB password and the BrightHR secret; make the repository private; then untrack `.env`.
- ~~**PC pull and robocopy (7 Dec, 09:35): several-part estimates.**~~ **Done 7 Dec:** the server has `est_to_x3.py` with `def sub_description` (line 501). Dave's email can go. This brings `est_to_x3.py`, `est_run.py`, `est_workbook.py`, `x3_load.py` and `x3_soap.py`. Nothing to restart, and the current page works with them. Then Dave can pre-check DAVE5 (after fixing row 66) and load it into We are SDI.
- ~~**Laptop deploy: the Estimate page's Parts tab.**~~ **Done 7 Dec:** the laptop is on `afe3cbf5` (merges `a7abb708`), and `push-to-server.ps1 -Apply` copied exactly `est_x3_page.html` and `estimating_routes.py`. Still to do: James checks the Parts tab with DAVE5 at 10.0.0.5:8071. It's on jbgray1874 `main-2026` as **`a7abb708`** (7 Dec, James: "yes, we need the parts tab"), with the `estimating_routes.py` docstring escape fix.
  - Laptop: sync (prints "fixes in" for `a7abb708`), publish, then `push-to-server.ps1` preview and `-Apply`.
  - No restart: the page is read on every request.
  - Never the installer `--apply`.


**The sign-off reload into SDI Mig.**
- **Scope (Acuity):** transactions only. Six files:
  - YA004BICY (sales ledger);
  - YA004BISY (purchase ledger);
  - YA004POH (purchase orders);
  - YA004SOHPJ (sales orders);
  - YA004MFG (works orders);
  - YA004SMR (opening stock).
  - No customer, supplier, product or BOM changes. New master data is December's exercise.
- **Aim:** debtors, creditors and stock reconcile to the penny, from Access to the files to Sage, with every difference named.
- **We have the data under control:** every figure can be produced from Access at a given moment and walked to Sage.

**Scripts and build: SUPERSEDED 8 Dec - use section 12 only** (12 scripts, the target's lists, then ONE command,
`scripts/regenerate.py`). The 3 Dec list that stood here was four scripts short (no `add_open_accounts_to_xref.sql`,
accounts, product-suppliers, branch addresses, bank details) and built with `--hold-phant`, which breaks rule 1f.
- **Finance's three reports on their own:** `sql/access_aged_debtors.sql`, `access_aged_creditors.sql` and `access_stock_valuation.sql` (or all three in `access_finance_reports.sql`). All read-only.

**Reconcile, after the build** (section 12 builds the set; these compare it with Access and with Sage X3):
3. `scripts/access_finance_reports.py <output(s)>` turns the outputs into Finance's three reports, in Access's layout, with a cover page.
   - The ageing matches Access: 0–29 / 30–59 / 60–89 / 90+ days.
   - Credit-type items are held positive in Access and shown as credits.
   - Proven to the penny on Claire's 4 Nov reports.
4. `scripts/compare_access_reports.py --ours <ours> --access <Finance's xlsx>` compares item by item. Every difference is classed as Timing / Client / Population, and the walk must tie to 0.00.
5. `scripts/expected_totals.py <out> --customers <target customers.csv> --codes <Finance's codes> --cutoff <date>` writes `Expected_in_Sage_<cutoff>.xlsx`: every control figure Sage should show, from the files loaded.
6. `scripts/check_sdi_mig_load.py <out> <SDI Mig pull folder>` writes `SDI_Mig_load_check_<date>.xlsx`: what actually went into SDI Mig, line by line against the files sent (read-only; see "Checking SDI Mig ourselves" below).

**Figures at 3 Dec 10:41–10:43** (sent to Claire):
- Debtors: 87 accounts, 854 items, £8,437,843.26.
- Creditors: 275 accounts, 2,105 items, £5,405,109.50.
- Stock: 8,329 lots, £4,606,378.14 full cost (material £4,590,708.74).

**What won't load unless set up first** (preview from the 2 Dec trial extract vs SDI Mig's own lists):

| What | Works orders | SO lines | PO lines | Stock |
|---|---|---|---|---|
| PHANT parts | 427 of 686 | 102 (~£324k) | 0 | 205 lots (~£40k) |
| Products SDI Mig lacks (116) | 15 | 58 (~£623k) | 69 (~£416k) | 24 lots (~£51k) |
| The 18 Nov accounts | – | 15 customers' orders | 4 of 35 suppliers missing (31 in) | – |

- None of the 32 new customers is in SDI Mig.
- The S copies cover only 64 of the 368 PHANT parts with open works orders (question to Ethan).
- Negative-value order lines are held back as credits: 21 SO lines and 1 PO line (value is finance only).

**Cut-off: 2 Dec 18:51:37 (James).** Build from that extract with `--fix-credit-notes`. Known differences from it:
- the 18 Nov suppliers' 27 items (~£56k) and customers' 6 items (~£88k) aren't in it;
- accounts opened since 18 Nov have no Sage code (3 customers ~£10.7k, 7 suppliers ~£1.6k).

**Fixed on 3 Dec (would have spoiled the run):**
1. Script 1's DELETE removed the 18 Nov accounts. It is now insert-only, with 1b added.
2. Credit notes were loading as invoices (the 17 Nov "CRN > 0" rule). Fixed in `views_v2.sql`.
3. The stock view could double a lot through the part-master join. Fixed with one part-master row per part.

**Before the load (Acuity)** – the email to Ethan, cc Marc and Jim, 3 Dec, asks for:
- reset SDI Mig's Run 4 transactions;
- who loads;
- the PHANT S copies, plus a decision on PHANT works orders;
- the 116 products;
- the 32 customers and the missing suppliers;
- the accounting codes (279 of 303 from Finance's list);
- the stock date;
- reports with reference date = extract date, the TB, the stock valuation and the import logs.

**Finance (Claire): 4 Dec email SENT (cc Charlotte)** – five of six files loaded, the 2 Dec 18:51 cut-off and what Sage should show, why her 3 Dec 10:41 reports differ (timing), the reconciliation groups, the differences already known. Six asks:
1. the customer accounting codes: confirm the 40, choose the 4 merged accounts, code the 20 not on her list (decides the control-account split);
2. confirm the left-out accounts stay out (four intercompany customers, ESD01, FSC01, IBS01);
3. the 18 staff expense accounts with open claims go in as suppliers;
4. the control-account balances at 2 Dec (debtors, creditors, stock), or the trial balance;
5. FR / ES supplier VAT, SIRET and bank details, and CAP500;
6. the negative-value order lines, with Selina.

**3 Dec: the five files (BICY, BISY, POH, SOHPJ, MFG) were SENT to Ethan (cc Marc, Jim) and LOADED into SDI Mig the same day** ("extraordinarily well"). Stock (SMR) was not loaded: it waits on Ethan / Marc's answers (locations, stock date, cost, PHANT stock, FGSL).

**4 Dec: email SENT to Ethan (cc Marc, Jim)** – what Sage should show, the differences already known and what closes each, the static data to set up, next steps. It asks for:
- the import logs, with any rejected rows;
- the aged debtors and creditors, by account and in detail, reference date 2 Dec (bands may differ if X3 ages by due date; totals must not);
- the TB lines for the three debtors control accounts, creditors control, 999100 and 999200;
- the counts and values of PO lines, SO lines and works orders loaded, by currency.

**What SDI Mig should show** (from the files loaded; `Expected_in_Sage_2026-12-02.xlsx`):

| | Items | Amount |
|---|---|---|
| Debtors (net) | 843 | £8,739,471.67 |
| Creditors (net) | 2,066 | £5,362,643.00 |
| 999100 / 999200 | | −£8,739,471.67 / £5,362,643.00 |
| SO lines | 3,649 | GBP 3,359 lines £11,980,226.26; EUR 290 lines €3,678,238.43 |
| PO lines | 849 | GBP 514 £995,368.57; USD 308 $2,981,549.68; EUR 27 €372,774.00 |
| Works orders | 214 | 10,898 to make |

**Checking SDI Mig ourselves (4 Dec; read-only; no connector and no Acuity needed).** The portal's own read-only X3 link (`x3_api.py`, the connected application on the server) reads SDI Mig with `--env mig`:
1. Server window: `x3_api.py pull so_lines po_lines works_orders wo_products customers suppliers stock sales_invoices --env mig`. Lean fields only, as the portal pulls them.
2. `scripts/check_sdi_mig_load.py <run out> <that day's SDI Mig exports folder>` → `SDI_Mig_load_check_<date>.xlsx`:
   - each file: sent, in SDI Mig, matched exactly, matched with a difference, sent but not in SDI Mig, in SDI Mig but not sent (e.g. Run 4 left behind);
   - values by currency, sent vs SDI Mig;
   - accounts in the files that SDI Mig doesn't hold;
   - stock rows SDI Mig holds (none expected).
   - X3 numbers orders itself, so lines are matched on content (account, product, quantity, price, then line and date).
3. **The open items (debtors / creditors):** checked only if SDI Mig's sales invoices hold the MINV / MCRN items. Otherwise their X3 node is found first with `x3_api.py schema` (node names only, no data), then a data set is added. Field names are never guessed.
4. Re-run `expected_totals.py` with the fresh `customers.csv` for the control-account split with the codes SDI Mig holds today.

**Still needed:**
- from Acuity: the import logs, aged reports, TB lines and order counts (asked 4 Dec); the location list, for the stock file;
- from Finance: Claire's six answers (asked 4 Dec);
- SDI: the SDI Mig pull and check above; the open-items node; the stock file once answered; top-up files once the static data is in.

**Regional Revenue Generation Sage X3 (4 Dec, for the board; SCRUM-330 / SCRUM-378).** On the server since 4 Dec.
- Sage X3 sales invoice lines, each given one source: tag → made (FGML / PHANT) → the country of the supplier on the latest PO before the invoice → else Unclassified (listed, never guessed). Read-only; the only thing saved is a product's tag.
- **Passcode (6 Dec): its own**, `REVENUE_PASS_HASH`, made with `add_live_orders_to_portal.py --revenue-passcode`. The Daily Sales (Finance) passcode no longer opens it, and it doesn't open Daily Sales.
- **6 Dec:** the order's own works order or project PO is used first, then the product (after Acuity's advice). The board write-up answers Acuity's points.
- Waiting on James Ryan's ten answers (Hong Kong, date, year start, raw materials, UK split, other overseas, design tagging, 2026 history from Access, who has the passcode, UK / export split). Built on the suggested answers meanwhile.

---

## 1. Golden rules – how not to reintroduce old data

0. **SDILive is production. Access's own data must never change (James, 27 Oct).** The only
   objects a script may create or change are our own, in the `migration` schema: the XREF tables,
   ITM_LOOKUP and the views. Anything that touches `dbo` is SELECT only. Every write script must
   say at the top which migration objects it changes. Check before sending it: no INSERT, UPDATE,
   DELETE or ALTER may name anything outside `migration.`.
1. **Every extract is live, taken on the day of the run, at a fixed as-at time (James, 4 Nov).**
   Never build or hand over a file from an earlier extract as if it were current. Stock moved
   £21k in an hour while we worked. Products are selected by last activity against today's date
   (see 6.1), so an old product extract misses new products that are on live orders. Every file in
   a run comes from the same extract, and each file states the extract it came from.
   - **What went wrong on 3–4 Nov:** BICY and BISY were rebuilt for Company C01 and the column
     swap, and the transaction set was presented as current. All of it was still the 21 Oct
     extract (plus the 27 Oct new accounts). The fixes were right; the data was 2 weeks old. A
     rebuild that changes the rules must run on a fresh extract, or say plainly that it doesn't.
2. **The product file is the master.** Build it first. Routes, BOMs, costs, product-suppliers,
   works orders, stock and orders all take their product codes from it, never from their own
   source.
3. **One code rule, applied identically everywhere** (section 4). Never clean a code in one
   file and not another.
4. **Customer and supplier codes come from the cross-reference** (`migration.XREF_SAGE_BPC` /
   `XREF_SAGE_BPS`), never from the old `XREF_BPC` / `XREF_BPS` tables. Those hold a numbering
   that was never used (CUS1001, SUP1001).
5. **Never load a customer file with CUS101-style codes.** `YA004BPC_load4_customers-V9`
   went back to the old numbering. The codes in X3 are like TES101 and HAF500.
6. **Load from the mapped spreadsheets.** Each has a "Data with Headings" tab. The X3 file is
   the data rows only, semicolon separated, in the DOS code page (cp850), CRLF line ends. Every
   run writes it beside the spreadsheet (rule 1c).
7. **Hold back rather than drop.** Anything that would reject goes on a "Held back" tab with
   its reason, so nothing disappears silently.
8. **Check before handing over:** every code resolves (section 9), field counts match the
   template, no disallowed characters, keys unique.

---

### 1a. No exclusions by assumption (James, 30 Oct)

**Nothing is left out because of a guess about what Access holds or what X3 will need.** Every
record that's live in Access goes across. Where a value is missing, it gets the best value Access
does have, plus a flag; the record isn't dropped. A record is only left out on an explicit rule
that someone named has agreed, and it's listed with its reason. The exclusions found so far, and
what happens to each:

| # | Exclusion | Effect | Decision |
|---|---|---|---|
| 1 | **Costs:** only products with a non-zero Access standard cost got a cost | 6,902 of 16,499 products have no cost. 860 of them hold stock, and the stock load stops on them (FIXING49 etc., 30 Oct) | **Switched off, 30 Oct (`scripts/build_yitc.py`).** One complete cost file of 15,562: 9,597 Access standard costs, plus 778 stock lot cost, 2,049 last purchase price (393 of them EUR / USD converted at Access's own ledger rate, EUR 0.8643, USD 0.7484) and 3,138 BOM material roll-up for made products. Each cost's source is on the Cost source tab. Still on the Check tab: 73 products that hold stock at zero cost in Access (SDI to give a cost), and 864 with nothing in Access (no stock, purchases or costed BOM) |
| 2 | **Products:** OLD grade ignores stock, purchases and open orders | 1,681 live products, £603k stock, about 620 order lines held | **Switch off.** Any product with stock, open orders or recent purchases goes in |
| 3 | **Customers / suppliers:** GOOD grade only | 98 customers and 161 suppliers missed (fixed 27 Oct) | **Switched off.** Every live account goes in |
| 4 | **Order and invoice views** inner-joined to the cross-reference | 1,428 / 124 / 255 / 241 rows dropped silently | **Switch off.** LEFT JOIN: a missing account shows on Held back. STOP check in section 9 |
| 5 | **BOM lines** held when parent or component isn't in the product file | 33,596 lines | Follows 2: re-run once the products are in |
| 6 | **Product-suppliers:** main supplier only | 3,150 alternatives not loaded | Every pair now loads in the template's three columns, main supplier first. The PIO column was tried on 4 Nov and rejected by the import on 5 Nov; the priority is kept on a tab, not loaded |
| 7 | **Product-supplier links** for products not in the product file | 575 products | Follows 2 |
| 8 | **Stock lots** on products not in the product file | 2,176 lots, £603k | Follows 2 |
| 9 | **Order lines** with a product not in the product file | 418 SO and 204 PO lines | Follows 2 |
| 10 | **Works orders** held (no BOM or route, nothing left to make, prototypes) | 106 | Review the 42 with no BOM once 2 and 5 are done |
| 11 | **PHANT** set from "parent and component anywhere in Access" | 545 products mis-categorised | **5 Nov, Ethan: PHANT stays PHANT.** Run 3 rejected every PHANT → FGML change, so the usage test is off (`--phant access` is the default) and a product already in X3 keeps X3's category. Marc is working out another way. The test is kept as information on the "PHANT test" tab. **4 Nov: switched to the usage test.** Of 3,759 vw_ITM PHANT products: D 3,214 true phantoms stay PHANT (none holds stock or is on an open order of any kind); B 437 made or stocked sub-assemblies → FGML (360 have their own works orders; 102 hold £21.4k); A 97 sold → FGML; C 11 bought in, stay PHANT, to check. **X3's meaning:** the template guide calls PHANT a "Subassembly product", but an X3 phantom is never stocked or made on its own works order; its components are pulled into the parent's works order. **Open with Marc:** group B are real sub-assemblies. If SDI wants them shown as such, a "made, stocked sub-assembly" category (for example SUBML) can be created in X3 and the 437 switched over in one place (`products.py`). Group C is probably RAWML. `--phant access` restores vw_ITM's categories |
| 12 | **Routes on bought-in products** | 71 lines | Keep: X3 routes made products only (Ethan) |
| 13 | **Bank details for BACS suppliers only** | 44 suppliers on transfer terms | Keep: Ethan's template note |
| 14 | **Accounts left out:** intercompany, ledger accounts, employee expenses | 6 customers, 78 suppliers | Finance to decide. Until then they're listed, not silently dropped |
| 15 | **Dormant accounts:** no trade for 2 years and nothing open | not migrated | To confirm with SDI |
| 16 | **Products with no cost** left out of YITC (on Check instead) | 937 products had no cost line, 73 of them stocked | **Switched off, 2 Nov.** Loaded at 0, listed on Check for SDI to supply a cost. YITC now has a line for all 16,499 products |
| 17 | **vw_ITM drops products marked do-not-use or archived** in STK_STOCK (discovery, 31 Oct) | live ones never reached the product file | **Switched off** in `rebuild/`: they come through the master grid; live ones go in and are on Check |
| 18 | **vw_BOMP drops a hard-coded list of 51 components** and lines with no quantity | BOM lines missing, components never pulled into the product file | **Switched off** for products (`rebuild/` reads ASC_BOM_TBL). The 51 to review in the BOM part |
| 20 | **County / region never filled** on customer addresses: the template column has no X3 field code | X3 needs a State/Region for CA, AU, AE, US: DRE100, MAR101, PER101 rejected (XSAT), with their delivery addresses | **To fix for Run 3:** fill it for those countries (Run3_master_data_fixes.xlsx). Map the column properly in the customer part of the kit |
| 21 | **FGSL is not stock-managed in X3** | 451 FGSL products hold stock (1,222 lots, £1.72m); SMR rejected them (1,500+ errors) | **Decision for Marc / Ethan:** make FGSL stock-managed. These are bought-in goods SDI really stocks; otherwise the stock can't load. **7 Dec: Marc offers to set FGSL stock-managed and its valuation STD → FIF (as RAWML); recommended yes.** He's asked to update the products already loaded too |
| 22 | **vw_DQ_ITM grades against today's date** | 395 products loaded in October had aged from GOOD to REVIEW / OLD by 4 Nov and dropped out of the rebuild | **Fixed 4 Nov:** a product already loaded in X3 always stays (`--loaded`, default the previous set's ZSDIITM). A loaded product not found in Access is put on Check, never dropped |
| 23 | **Shared codes hide live products** (two Access products clean to one X3 code) | 129 held back on 4 Nov; **22 are live**, e.g. "M&S-PROTOTYPE *" (36 open SO lines, 15 works orders), "TIE-MILW 150MM S" (20,200 units), the "TUBE 11673-01(n)" series. Their stock and orders land on the kept product | **SDI decision.** Suggested: each live one takes its own code (`<code>-2`), applied in every file at once. Listed on the ZSDIITM Check tab |
| 19 | **Description 1 is only the code** (STKNAME on sub-assemblies / parts: "10074-02-SA01") | 1,753 loaded products show the code, not a name | **Fixed in `rebuild/`, 2 Nov:** takes description 3, then PMA_DESC (the part master's own description, which vw_ITM never read), then description 2. 1,653 fixed from data held; the other 100 from PMA_DESC on the next extract |

### 1b. Complete files only, never a top-up (James, 30 Oct)

**Every file is the whole file, rebuilt from scratch from one extract.** No top-up, add-on or
"new rows only" files. When something was missed, the fix is a new complete file with it in.
That way the file always matches Access as a whole, and the change report (`rebuild/changes.py`)
shows exactly what moved since the last load. The new-accounts-only files of 27 Oct and the cost
top-up of 30 Oct were withdrawn under this rule.

### 1c. Every run produces both the spreadsheets and the X3 load files (James, 31 Oct)

Each mapped spreadsheet comes with its `;` load file, built from the saved spreadsheet so the
two can't disagree (`rebuild/common.py`, `write_load`). The format is the one James loads (V1.3
"cleansed" files):
- data rows only, no headings;
- one field for every template column;
- `;` between fields, no quotes;
- CRLF after every line;
- DOS code page 850.

The writer stops if a value holds a `;` or a line break. Tested 2 Nov: the ZSDIITM and YITC files
match the loaded V1.3 files byte for byte on every unchanged row.

### 1e. Every file, every run - master data too (James, 4 Nov)

**A run rebuilds every file from the day's extract, the master data included.** BOMs and routes
were left as the 27 Oct build on 4 Nov, and it showed: 95 works orders held for no BOM. If a
file can't be rebuilt (its live source isn't extracted yet), the handover names it: which file,
why, and what's needed (rule 1d).

### 1d. Missing or unusable data: ask James for it, by name (James, 4 Nov)

**When an extract is missing, out of date, from the wrong moment or fails a check, say so and ask
James for exactly what's needed.** Don't build round it, don't fall back to an older extract, and
don't leave it implied. Every request names:
- the script (path in the repo);
- when to run it, and after what (e.g. after `add_new_accounts_to_xref.sql` has committed);
- what its check grid should show, so a bad run is caught at once;
- why it's needed and which file waits on it.

The 4 Nov lesson: `extract_transactions.sql` was run at 17:06, before the cross-reference commit
landed. Its CHECK grid showed 0 / 0 new accounts and 1,458 SOH lines dropped, against 56 after the
commit. The evening upload didn't include a rerun, and that had to be asked for plainly.



| # | Template | What it is | Track |
|---|---|---|---|
| 1 | YA004BPS | Suppliers | 2 |
| 1a | YA004BPSC | Supplier bank details (after suppliers; new 28 Oct) | 2 |
| 2 | YA004BPC | Customers | 2 |
| 3 | YA004BPCDL | Customer delivery addresses (after customers, never before) | 2 |
| 4 | ZSDIITM | Products | 2 |
| 5 | ZSDIITMSUP | Product-suppliers | 2 |
| 6 | YA00408BOM | Bills of materials | 2 |
| 7 | ZSDIROU2 | Routes | 2 |
| 8 | YITC | Product standard costs | 2 |
| 9 | YA004SMR | Opening stock | 1 |
| 10 | YA004POH | Open purchase orders | 1 |
| 11 | YA004SOHPJ | Open sales orders | 1 |
| 12 | YA004MFG | Open works orders (after BOMs and routes) | 1 |
| 13 | YA004BICY (was BICX) | Customer open items (sales ledger) | 1 |
| 14 | YA004BISY (was BISX) | Supplier open items (purchase ledger) | 1 |

Track 1 = opening transactions. Track 2 = master data. A failure in Track 1 is usually a
follow-through from Track 2: a missing product, customer or supplier.

### 1f. Nothing is held back – import it and highlight the issue (James, 7 Dec)

James, 7 Dec: "NO WE DONT HOLD ANYTHING BACK. THIS IS NOT A COLLEGE PROJECT. WE GET THEM IMPORTED AND HIGHLIGHT THE
ISSUES BUT STILL THEY ARE VISIBLE." (Earlier the same day: "we can't hold ANYTHING back".)
- **Every row Access gives goes into its load file.** A row with a problem stays in, is **highlighted** on the data
  sheet and listed on that workbook's **"Issues to fix"** sheet (its row, the issue, who fixes it). The hand-over
  workbook (`0_Everything_accounted_for`) gathers every file's issues, and the rules check's, on one sheet.
- **Where a template can't take a value, the row loads with the nearest value it can take, and the Access value is
  listed beside it** - as past dates load as the required date ("Re-dated"):
  - a negative value on an order line (a credit; Marc: the template takes positive values only) loads at 0 - Finance
    raises it as a credit note;
  - a works order with nothing left to make loads at the quantity ordered (X3 needs a quantity) - Production
    completes or closes it in Sage X3;
  - a BOM line with no quantity loads at 0 - Engineering sets it.
- **Loaded as they are, flagged:** works orders, BOMs and routes on bought-in products (FGSL / RAWML: Marc makes the
  product FGML or the order is closed); works orders whose product has no BOM / route; exact repeat BOM lines; BOM
  components Access doesn't hold as products. If Sage X3 refuses one, its import log says so - it is still listed.
- **Not "holding back":** products whose codes merge into one X3 code ("Merged codes": both codes' stock, orders and
  BOM lines load on the one product), and products / BOMs / routes outside the agreed scope (1e, "Not migrated" -
  nothing live). Both are listed.
- **An account with no Sage code is not a reason to drop a row:** `sql/add_open_accounts_to_xref.sql` gives every
  account with anything open a code (the 18 Nov rule: three letters of the name + the first free number from 100),
  and `views_v2.sql` no longer drops a row whose account has none - it comes through on its Access code, flagged.
  `extract_transactions.sql` counts those rows, and any open line with a blank part or account code (the only rows
  the views still can't carry); every count must be 0, or the build and the check stop (section 9). That includes the accounts `add_new_accounts_2026-11-18.sql` left out
  on purpose (customers: 2 ledger accounts, 2 intercompany, 1 with no address; suppliers: 56 staff expense accounts,
  5 non-suppliers): **any of them with an open item or order gets a code too** - its rows are loaded and flagged
  (e.g. intercompany, for Finance), never dropped. The new transactions extract's DROPPED grid names each one.
- **The only things not in the load are not rows held back:** merged product codes (they load on the kept product)
  and dormant master data outside the agreed scope (1e: no stock, no open order, nothing sold, bought or made in the
  last two years - "Not migrated", listed). Bringing those in too is James's call.
- **The build enforces it:** `run_transactions.py --load-all` sets `LOAD_ALL` for every builder (`populate_guides.py`,
  `build_mfg.py`); `rebuild/boms.py` and `routes.py` hold nothing back; `rules_gate.py` FAILs on any "Held back" sheet
  with rows and on any extract row missing from its file (extract grid count vs file lines).

---

## 3. Templates – exact layouts

All templates have a "Data with Headings" tab: X3 field codes in row 1, headings in row 2,
data from row 3, unless stated. Marc's macro skips the first two rows of "Data with Headings"
and its sheet names are hard-coded.

### Track 1

**YA004SMR – opening stock (19 columns)**
`VCRTYP, VCRNUM, STOFCY, IPTDAT, VCRDES, TRSCOD, VCRLIN, ITMREF, PCU, QTYPCU, STU, QTYSTU, PRI, PCU, QTYPCU, BPSLOT, LOT, LOC, STA`
  **Column D, Posted Date (IPTDAT), is the day the stock is loaded (`STOCK_DATE`), section 6.9.**
  **Column E, Description (VCRDES), is the product key: it carries the product code (ITMREF) on
  every line, the same as column H (James, 28 Oct).** It was "OPENING STOCK" on every line.
  The guide's examples (IMP1, IMP2) show it changes per line. `populate_guides.py` sets it,
  `recode_ledgers_v7.py` keeps it equal to the clean-run code, and `build_sheets.py` writes it.
- VCRTYP 19. STOFCY S01A. STA A.
- LOC = X3 location from Marc's list (section 7). LOT blank; the Access supplier lot goes in BPSLOT.
- Value at full lot cost, material plus labour, from the lot records, not the stock master.

**YA004SOHPJ – open sales orders (22 columns).** Replaced YA004SOH on 23 Oct.
`SALFCY, SOHTYP, SOHNUM, BPCORD, ORDDAT, DEMDLVDAT, CUSORDREF, STOFCY, SHIDAT, BPTNUM, INVDTAAMT(0), CUR, *71, DIE, CCE, SOPLIN, ITMREF, ITMDES, SAU, QTY, GROPRI, *91`
- SOHTYP SON. SOHNUM blank: X3 numbers the orders. BPTNUM (carrier) blank.
- INVDTAAMT(0) is the carriage charge, set to 0, because Access carries carriage as order
  lines (CARRIAGE, TES-DELIVERY, CARRIAGEIN).
- DIE = D02 and CCE = P00003 on every line. The two columns go between Header text (M) and
  Line (N). Ethan gave only the headings, "Dim Code" and "Dimension"; DIE and CCE are taken
  from his "DIE and CCE errors". To confirm.
- QTY = ordered less delivered. GROPRI = discounted price. Free-of-charge lines allowed.
- SOPLIN restarts at 1000 per order and steps by 1000.
- Header dates are the earliest on the order. Orders are arranged so no two with identical
  headers sit next to each other.

**YA004POH – open purchase orders (15 columns)**
`POHFCY, POHNUM, ORDDAT, BPSNUM, CUR, *71, POPLIN, ITMREF, ITMDES, PRHFCY, UOM, QTYUOM, EXTRCPDAT, GROPRI, *91`
- POHNUM blank. Lines restart at 1000 per order. Units EA.

**YA004BICY – customer open items (24 columns, one heading row only). Was YA004BICX (renamed 28 Oct).**
Invoice Type, Document, Customer, **Company**, Site, Accounting Date, Currency, GBP Amount, Transaction
Amount, Source Date, Paying Customer, Due Date, Payment Terms, Source Document, three
comments, Line, Site, Plan code, General accounts, Distribution, Comment, Transaction Amount.
- MINV / MCRN / MREC / MJDT / MJCT. General account 999100. Plan code 18L.
- Amounts are the outstanding balance, positive; the document type carries the sign.
- **Company (column D, new 28 Oct): C01 on every row (3 Nov).** S01A is the site, already in
  Site. C01 is the company Acuity put in for Run 2, and BICY then loaded with 0 errors. It's the
  default in `scripts/build_bicy_bisy.py` (`COMPANY=` overrides it).
- **Document (NUM, column B) and Source Document (BPRVCR, column N) are swapped (Run 2, Acuity).**
  NUM now holds the order number (ST_ORDER_NUMBER) and BPRVCR the Access invoice number
  (ST_HEADER_REF). Every NUM is kept unique, so no two items can merge into one X3 document:
  - a value used more than once takes -2, -3 (160 BICY items share 68 order numbers);
  - a blank or 0 takes the invoice number. These are the 18 receipts and journals that Acuity
    filled with 0 by hand.
  `SWAP=0` keeps B and N as built. **Ask Ethan whether X3 needs NUM unique**; if it doesn't, the
  suffixes can go.
- **2 Dec: SUPERSEDED for BICY (Claire Newall, 1 Dec).** The swap is off: Document (B) = the Access invoice /
  credit note number or payment reference (ST_HEADER_REF), Source Document (N) = the sales order number. A receipt
  or journal with no order takes its own reference in N. `SWAP_BICY=1` brings the old swap back. See "2 Dec, 14:00".

**YA004BISY – supplier open items (24 columns, one heading row only). Was YA004BISX (renamed 28 Oct).**
As BICY, with Supplier and Paying Supplier, and general account 999200. Columns: Invoice Type,
Document, Supplier, **Company**, Site, Accounting Date, Currency, GBP Amount, ... the same as BICY.
- **CURLED is removed (James, 28 Oct).** It was column 7 of BISX; X3 didn't recognise it.
- **Source Document** is the supplier's reference (PT_HEADER_REF2), else the order number, else the
  document (PT_HEADER_REF). On 28 Oct, 317 items (£1.6m) came out blank: Access holds a missing
  order number as '' not NULL, so the view's COALESCE stopped there. `views_v2.sql` now NULLIFs it,
  and `populate_guides.py` fills any blank with the document reference. The BICY Source Document
  (ST_ORDER_NUMBER) had no blanks.
- Company in column D, as BICY (C01). Document and Source Document swapped as BICY: 454 repeated
  values take -2, -3. The blanks Acuity filled with BLANK are already filled from the document
  reference (the 317 above), so none reach X3 blank.
- **12 Nov, AGREED with Ethan / Jim, and it supersedes everything above for BISY:** Document (B) = Access transaction number
  (PT_PRIMARY); Source Document (N) = supplier's reference; Comments (P) = PO number (blank if none);
  Line = 1; no swap, no suffixes. Done in `vw_BISX_V2` (`sql/views_v2.sql`) and `build_bicy_bisy.py`. Section 19.13.
- **Lines, not suffixes (11 Nov) – WITHDRAWN 12 Nov (`LINES=1` only): the 5xxxxxx number is the PO number, see 19.12.**
  Document (B) is the Access document number (5 and six digits), never one we made up. Rows that
  share an Access number (same supplier, currency, terms, type) are lines 1, 2, 3 of that one
  document (Line, column R), written next to each other; header GBP Amount and Transaction Amount
  carry the document total; each line keeps its own line amount (column X). 4 Nov data: 193
  documents became multi-line (415 rows now lines 2+, up to 18 lines); 1,641 documents; line total
  unchanged. A "Lines" tab lists every one. `LINES=0` rebuilds the old layout (proved identical to
  the file sent). **BICY is not changed:** its Document is the customer order number, and repeats
  there are different invoices, not lines.
  - **The catch, put to Ethan:** the "lines" of one Access number are separate supplier invoices
    (5028370: six supplier refs, 6 Aug–21 Sep, due 30 Oct and 29 Nov). X3 keeps the header of
    line 1 only: one supplier ref, one source date, one due date. 134 documents differ in source
    date, 56 in due date.
- **No Access document number (259 items, £1,332,793.58, 4 Nov):** Document = the supplier ref
  (B = N). With SDI Finance (Claire) to explain: `deliver/Finance_BISY_blank_Access_document_numbers.xlsx`.
  Many look like deposits / prepayments against POs ("PO5029719DEP"), direct-debit and card
  items, keyed straight into the purchase ledger. Confirm in Access with
  `rebuild/sql/check_bisy_document_numbers.sql`. They stay as they are until Finance answers.
- **Built by `scripts/build_bicy_bisy.py`** from the BICX / BISX files that `populate_guides.py`
  makes. It deletes CURLED, inserts Company at D, swaps B and N, updates the Mapping, Guide and
  Notes tabs, reads every row back, and writes the `;` load file (rule 1c). Rows and values are
  otherwise identical.
- **Load BICY and BISY from the file, not the macro.** They have one heading row and the
  macro skips two, so it would drop the first item.

### Track 2

**YA004BPSC – supplier bank details (9 columns, two heading rows; new from Ethan, 28 Oct)**
`BPSNUM, BPAADD, CRY, BIDNUM, PAB1, BICCOD, PAB2, CUR, BIDNUMFLG`

| X3 field | Heading | Mapped from | Rule |
|---|---|---|---|
| BPSNUM | Supplier | Sage supplier code: `migration.XREF_SAGE_BPS`, plus the 83 new pairs written into the query | |
| BPAADD | Address | `001` | the supplier's only address in YA004BPS |
| CRY | Country | the final supplier file (column 19), so the corrected country | |
| BIDNUM | Bank acct. number | `PL_ACCOUNTS.SU_BANK_SORT` + `SU_BANK_AC_NO` | `XXXX` + 6-digit sort code + 8-digit account number, digits only. 7-digit accounts padded with a leading 0. Access holds no bank identifier (BIC), so XXXX stays, as Ethan's note says |
| PAB1 / BICCOD / PAB2 | Domicile / BIC / Paying bank 2 | | blank |
| CUR | Currency | the final supplier file (column 5) | |
| BIDNUMFLG | By Default | `2` | Yes |

- **Only suppliers paid by BACS** (payment terms BAC_..., 662 of the 706). That's the template's
  note: "Bank details only needed for suppliers paid by BACs at this stage".
- Not loaded, and listed on the Check tab: a BACS supplier with no bank details in Access, and
  anything that isn't 6 + 8 digits. Access also holds `SU_BANK_AC_NAME`, `SU_BANK_BANKNAME` and
  `SU_BANK_BACSREF`; the template has no field for them.
- **Build:** run `sql/supplier_bank_details.sql` (read-only, one grid), then
  `scripts/build_bpsc.py <grid> YA004BPSC_bank_details_MAPPED.xlsx`. The tabs are renamed from
  Sheet1 / Sheet2 to "Data with Headings" / "Guide" because the macro looks for that name.
- **Confidential:** bank account details. The spreadsheet and the query output stay out of git
  and inside SDI.
- **Built 28 Oct:** 626 BACS suppliers loaded, all GBP, BIDNUM 18 characters. On the Check tab:
  - 35 BACS suppliers have no bank details in Access;
  - ASS500's 7-digit account was padded to 8 (Finance to confirm);
  - PRC500 is held: the account number 93957497 sits in the bank-name field and "HSBC" in the
    account field, so fix it in Access.
  44 suppliers on transfer terms (TFR_) aren't loaded. Four BACS suppliers have a UK sort code
  but a non-UK address country (FR, NL, HK, AT), and are loaded as they are.

**YA004BPS – suppliers (33 columns).** Only the first 14 codes of the template were recorded:
`BSGCOD, BPSNUM, BPSNAM, CRY, CUR, CRN, EECNUM, VACBPR, PTE, ACCCOD, BPAADD, BPADES, BPAADDLIG(0), BPAADDLIG(1)`
- Then, from the data: address line 3, county, (blank), postal code (R), country, telephone,
  telephone 2, website, email, nine blanks.
- Column AG = BPAADDFLG = 2 for every supplier (one address each).

**YA004BPC – customers (34 columns).** First 14 codes recorded:
`BCGCOD, BPCNUM, BPRNAM, BPRNAM(1), BPRSHO, BPAINV, BPAPYR, BPAADD, BPDADD, CUR, CRN, NAF, EECNUM, BPCINV`
- Then: VACBPR (O), PTE, ACCCOD, **R = address code**, BPADES, three address lines, postal
  code, county, country, two phones, two emails, three blanks, **AG = BPAADDFLG**, town.
- AG = 2 where column R is 001, otherwise 1 (Ethan).
- *Keep a copy of the original BPC and BPS template workbooks with this file. They were lost
  once.*

**YA004BPCDL – delivery addresses (3 columns, tab "Data with headings")**
`BPCNUM, BPAADD, BPDNAM`
- One row per customer address. BPDNAM = recognisable name, 30 characters.
- Access names every address after the company (all 1,399 Tesco addresses are "TESCO STORES
  LIMITED"). So for customers with several addresses the name is built as company word +
  address line 1 + postcode, e.g. `TESCO PITTODRIE EXPRE AB24 3DF`.

**ZSDIITM – products (three heading rows: table, code, heading; data from row 4)**
`TCLCOD, ITMREF, ITMDES1, ITMDES2, ITMDES3, STU, PUU, PUUSTUCOE, SAU, SAUSTUCOE, WEU, ITMWEI, BASPRI` (13 named, 18 fields in the file)
- Categories: FGML = sold, manufactured. FGSL = sold, bought in. PHANT = sub-assembly. RAWML =
  raw material, bought in.
- Units EA everywhere, conversions 1, weight unit KG. ZSDIITM is still the product template;
  YA004ITM is a different layout (statistical groups, expiry, serial, tax level GSR) and
  hasn't been confirmed as a replacement.

**ZSDIITMSUP – product-suppliers (3 columns, tab "Template")**
`ITMREF, BPSNUM, ITMREFBPS` – ITMREFBPS = the product code again.
- No priority column, so only each product's main supplier is loaded (section 6.4).

**YA00408BOM – bills of materials (11 columns)**
`ITMREF, BOMALT, USESTA, BOHSTRDAT, BOHENDDAT, BASQTY, QTYCOD, BOMSEQ, CPNITMREF, CPNTYP, LIKQTY`
(Parent Product, BOM Code, Use Status, Valid from, Valid to, Base Quantity, Management Unit,
Sequence, Component, Component Type, Link Quantity)
- BOMALT 10. BOMs only on FGML and PHANT. Parent, alternative and sequence must be unique.

**ZSDIROU2 – routes (tab "ZSDROU2", three heading rows, data from row 4)**
`ITMREF, ROUALT, FCY, USESTA, TIMUOMCOD, WORTYP, OPENUM, WST, ROODES, SETTIM, OPETIM`
- ROUALT 10. FCY S01A. USESTA 1 (the guide's note says "Hardcode to 10" but the example and
  every load use 1; asked Ethan). TIMUOMCOD 2 (minutes). WORTYP 4.
- OPENUM 5, 10, 15... per product. WST = an X3 work centre (section 8).
- SETTIM and OPETIM in minutes; run time per unit.
- The guide says ROODES should include the sub-assembly code where applicable. Access has no
  operation-to-sub-assembly link (asked Ethan).
- Routes only on FGML and PHANT.

**YITC – product standard costs (tab "YITC", 12 columns)**
`Line Indicator, STOFCY, ITMREF, CSTTYP, ITCSEQ, ITCDAT, ITCSTRDAT, ITCENDDAT, FIYNUM, MATCST, CLCQTY, MATLEVCST`
- Values: `I; S01A; product; 1; 1; 20260101; 20260101; 20261231; 3; cost; 100; cost`.
- **CSTTYP is 1 and the whole cost is in MATCST**, which is Ethan's "all costing under
  material". The 3 is FIYNUM, the fiscal year, not a cost type. One cost per product.

**YA004MFG – works orders (11 columns, tab "Data With Headings" with a capital W)**
`MFGFCY, BOMALT, ITMREF, STRDAT, ENDDAT, EXTQTY, MFGNUM, *1, *2, *3, *4`
- S01A; 10; product; start; end; quantity still to make; blank; product (routing); 10; C; 1.
- Ethan's example rows are format examples only. They don't match live Access orders.

---

## 4. Code rules

### 4.1 Product codes (V7 rule, used in every file)
1. Trim, then upper case.
2. Remove spaces, `&`, `(`, `)` and CHAR(160) (non-breaking space). Full stop becomes `-`.
   That was the original rule.
3. `/` and `_` become `-`. Every other symbol is removed: `% ? ° + ' @ : "` and anything else.
   Ethan's notes found `%` and `?` causing missing products.
   - If `/` to `-` would make a code the same as an existing one, drop the slash instead.
     (`ELEC/1M/90CM` and `ELEC-1M/90CM` exist side by side.)
   - Don't strip trailing hyphens: `CRL02-THESAINT-` and `CRL02-THESAINT` are both real codes.
4. Result: letters, digits and hyphens only.

In V7, 451 codes changed: 160 had a symbol and 291 were only mixed case. The full list of old
and new codes is in `V7_fix_report.xlsx`.

**Known problem: 33 codes belong to two different products.** The original clean-up merged
distinct Access codes, e.g. `BOT-AIRFREIGHT`, `SUBMETAL0011`, `JRL01-WALLBAY`. X3 keeps one
product per code, so one row loads (the manufactured version where the code has a BOM) and the
other is held back. **SDI to decide which product keeps each code.**

### 4.2 Customer and supplier codes
- Built by `xref_sage_codes.sql` (v3): Access account to Sage code by name.
  1. Exact name.
  2. Then both sides cut to 35 characters, with `& ( ) ' . ,` and spaces removed. The load
     files cut the names to 35 first, then removed those characters.
  3. Then manual pairs: KVT01 to KOV500 (Kovotvar), HCL02 to HOT100 (the load file misspells
     Hotel Chocolat).
- Result: 623 of 623 suppliers and 217 of 217 customers.
- **Check which version is in SDILive before every extract.** On 27 Oct the table in the database
  was still version 2 (215 of 217): WCP02 pointed at WCP100 instead of WCP101, and HCL02 / HOT100
  was missing. Run version 3 first. A quick check: `SELECT COUNT(DISTINCT SAGE_CODE) FROM
  migration.XREF_SAGE_BPC` must be 217.
- The old-to-new customer list for Customer Services (Sue Rogers) is built from this table:
  `SELECT ACCESS_CODE, ACCESS_NAME, SAGE_CODE, SAGE_NAME FROM SDILive.migration.XREF_SAGE_BPC`.
- **Creating new customer and supplier accounts is done by the import, not by Acuity.** An
  account missing from X3 (Techtronic ELC GmbH TIE02E/TIE02POL, M&S plc MAR002, Boots UK BOT01 ...)
  is added as rows in the YA004BPC / YA004BPS file, with a new code in the same pattern:
  3 letters of the name + 100 for customers or 500 for suppliers, the next number within a
  group (TEC100-102 exist, so Techtronic ELC would be TEC103).
- **Why live customers were missing (27 Oct):** the customer import took only accounts graded
  GOOD in `migration.vw_DQ_BPC`. 98 accounts not graded OLD were left out: 55 "possible
  duplicates" (same name, really per-country or per-currency accounts, 20 of them Techtronic),
  16 overseas accounts flagged because category and tax rule disagree, 12 "UK with no postcode"
  (mostly overseas), 3 with no address, 4 intercompany, and 8 GOOD ones newer than the file.
  On every rerun, select on "not OLD", not "GOOD only".
- `scripts/build_customers_to_add.py` turns that list into `Customers_to_add.xlsx` with an action
  and a proposed code per account: 86 to add, 1 to add once it has an address (IBS01), 4
  intercompany and 2 ledger accounts (ESD01 discount, FSC01 fuel scale charge) left out for
  Finance, and HCL02, which is already in X3 as HOT100. Within a 3-letter group, codes already
  given to Customer Services go first, then the most recently invoiced. **Codes promised to Sue:
  TIE02E = TEC103, TIE02POL = TEC104.** Don't let a rerun change them (they're in `PROMISED`).
- **A missing account isn't just a missing customer row.** The order and invoice views
  inner-join to the cross-reference, so an account with no Sage code silently loses its rows.
  The 27 Oct extract dropped:

  | File | Rows dropped (no Sage account) | Fix |
  |---|---|---|
  | YA004BPC customers | the 87 accounts themselves | new rows in the customer spreadsheet |
  | YA004BPCDL delivery addresses | their addresses | new rows from SL_ADDRESSES |
  | YA004BICX open sales invoices | 255 items, about GBP 4.48m (loaded: 587, GBP 5.25m) | rebuild after the xref |
  | YA004SOHPJ open sales orders | 1,428 lines | rebuild after the xref |
  | YA004BPS suppliers | to be measured: `sql/suppliers_missing_from_x3.sql` | new rows in the supplier spreadsheet |
  | YA004BISX open purchase invoices | 241 items | rebuild after the xref |
  | YA004POH open purchase orders | 124 lines | rebuild after the xref |
  | ZSDIITMSUP product-suppliers | links to the missing suppliers | rebuild after the xref |

  Products, BOMs, routes, costs, stock (SMR) and works orders carry no customer or supplier
  code and aren't affected. The "Held back" tabs in POH and SOHPJ are a separate issue:
  products not in the item load.
- `scripts/build_customer_mapping.py` builds the customer mapping table (all 304 live customers:
  217 in X3, plus 86 new, plus IBS01 once it has an address) and `sql/xref_new_customer_accounts.sql`,
  which adds the 86 new pairs to XREF_SAGE_BPC as MATCHED_BY = 'new account'. Accounts that share
  a name (Techtronic, Boots, Kurt Geiger ...) can't be matched by name, so these pairs are fixed by
  code. Load order: the customer import (which creates the accounts) before BICX and SOHPJ.
- `scripts/build_new_customers.py` turns the output of `sql/new_customer_details.sql` (vw_BPC
  plus SL_ADDRESSES) into customer rows and delivery addresses for the new accounts (27 Oct: 86
  customers, 3,901 addresses). It writes only the complete customer and delivery address files
  (rule 1b; the new-accounts-only files of 27 Oct are withdrawn), the full clean-run
  files with the new rows after the existing 2,268, which are left unchanged. Its rules:
  - the address code is the Access AD_CODE (three digits); the address Access flags as main is the default;
  - one SL_ADDRESSES field can hold several lines, padded to 30 or run together, so it's split;
    anything past three lines is folded into line 3 or 2, or listed if it doesn't fit;
  - the tax rule comes from the Access VAT code (DOM → DOM/DOM, EU → ROW/ROWC), with conflicts
    against the address country listed for Finance;
  - where Access says GB but the address names another country, the named country is used (994 addresses);
  - VAT numbers without a country prefix are blanked, with a suggested prefix on the Check tab;
  - blank addresses are left out, and duplicate delivery descriptions get the address code added.
- **Suppliers, the same.** `sql/new_supplier_details.sql` lists the live suppliers with no Sage
  code and their vw_BPS rows in one run (27 Oct: 161). `scripts/build_new_suppliers.py` decides
  and builds:
  - **Added (83):** every supplier with open invoices or PO lines (35 suppliers, about GBP 840k,
    110 PO lines), plus companies that traded in the last 24 months.
  - **Left out for Finance to confirm:** 72 employee expense accounts with nothing open (the first
    supplier load had none either), and 6 accounts that aren't suppliers (petty cash, HMRC, Lloyds
    Cardnet, "Joinery", two marked do not use).
  - **Codes:** next free from 500.
  - **Rows:** the 33-column supplier layout, with the character rule, EU → ROWS, no dummy or
    unprefixed VAT numbers (suggestions on the Check tab), the country taken from the address when
    Access says GB, and UK postcodes fixed.
  - **Cross-reference:** it also writes `sql/xref_new_supplier_accounts.sql` (codes only). Run it
    after `xref_sage_codes.sql`, as for customers.
- **Orders and invoices of the new accounts (27 Oct).** `sql/export_new_accounts_orders_invoices.sql`
  is read-only, with the new codes written in, so no cross-reference change is needed. It returns
  only those rows. `populate_guides.py` takes them as `EXTRA_EXPORT`, with `CUSTOMER_FILE` and
  `SUPPLIER_FILE` pointing at the final customer and supplier files. Then run `recode_ledgers_v7.py`
  and the Track 1 part of `build_sheets.py`. The rebuild without EXTRA reproduces the earlier load
  files byte for byte; with it, every existing row is unchanged and these rows are added:
  - SOHPJ: 1,149 lines (222 more held back for products not in the item load);
  - POH: 100 lines;
  - BICX: 230 items, GBP 3.54m;
  - BISX: 253 items, GBP 0.84m.
- The supplier and customer names aren't kept in git. `scripts/make_xref_inserts.py` rebuilds
  the full SQL from the **loaded** V4 supplier and V7 customer files. Don't use the V8 files:
  V8 rewrote `&` as AND, which breaks the name match.

---

## 5. Ethan's character rule (Import Notes, 23 Oct)

X3 allows letters, numbers, `-`, `_`, `.` (and spaces in text). Applied to every text field:
codes, descriptions, names, addresses, operation descriptions, comments.

| Character | Becomes |
|---|---|
| `&` | `AND` (with spaces) |
| `/` | `-` |
| `£` stuck to a word and followed by s (`Dowel£s`) | removed: an apostrophe Access lost (`Dowels`) |
| `£` otherwise | `GBP` |
| `°` | ` deg` |
| `Ø` | `DIA` |
| `½` / `¼` | `1-2` / `1-4` |
| accented letters | the plain letter (`José` → `Jose`) |
| en or em dash | `-` |
| ` ? ` between words | ` - ` (a dash Access lost) |
| anything else | removed |

- Nothing may grow past its field length; cut at the field's length.
- **References** (BICX/BISX document numbers, source documents) also lose their spaces.
  **Supplier lots** (SMR BPSLOT, LOT) get hyphens for spaces: `5019032 04.12` →
  `5019032-04.12`. The **customer PO** (CUSORDREF) keeps its spaces.
- **Emails, phone numbers and websites are left alone.** They need `@ + ( ) /`.
- Made-unique rule: if cleaning makes two document references the same, the second gets
  `-2`, `-3`... (first 18 characters + suffix).

---

## 6. Data rules by area

### 6.1 Products
- Selected by `migration.vw_DQ_ITM`: GOOD, INCOMPLETE, REVIEW, OLD or EXCLUDE, by last
  activity against GETDATE(). A product created after the extract, or with no activity yet, is
  graded OLD and dropped. **Extract on load day.**
- 137 in-use products (GOOD or INCOMPLETE, on orders or in stock) were missing from the first
  load and have been added since V6 (`items_to_append.sql`).
- **How vw_DQ_ITM grades.** Last activity is the latest of the product's last sales order, its
  last works order, or, for a BOM component, the last sales or works order of any product it's
  used in. OLD means no activity or more than 5 years ago. REVIEW is 2–5 years, INCOMPLETE is
  current with no description, GOOD is current. **It ignores purchase orders, goods received and
  stock on hand**, so a bought-in material that's in stock but not on a recently active BOM is OLD.
- **The same gap as the customers (27 Oct): live products graded OLD are left out.** The clean-run held-back tabs show:
  - 1,473 products holding stock, worth GBP 603,151 (2,176 SMR lots). Most are real materials:
    mild steel (MS) GBP 85k, fixings GBP 30k, powder GBP 27k, sub-assemblies, sheet metal,
    electrical, plastics, MDF.
  - 250 products on open orders (192 PO and 196 SO lines).
  - 271 of the stocked products are BOM components.

  Rule from now on: **any product with stock or an open order is migrated, whatever its grade.**
  The grade only decides what has to be fixed.
- Descriptions: Access STKNAME is often blank or repeats the code; the real text is in
  ITMDES3 / PMA_DESC_3. A blank first description takes description 3, then 2, then the code.
  **623 products still have only the code** (5 Nov): Access holds no other text for them in any field. SDI to supply.
- **Categories (Ethan, 5 Nov):** a product already in X3 keeps the category X3 holds: X3's import rejects a category change on an existing product. A new product takes vw_ITM's category, and PHANT stays PHANT. Build with `--loaded` set to the file loaded in X3 (`ZSDIITM_loaded_in_X3_Run2_V1.3.txt`, 16,499), not a later build.
- **The run date (`--today`) is the extract's date**, not the build day. The two-year activity window counts from it. On 5 Nov, a build dated the 5th dropped 16 products last bought on 4 Nov 2024.

### 6.2 BOMs
- 33,596 BOM lines are held back because a parent or component is not a product in the load:
  14,304 products, mostly old. **SDI decision:** bring them into the product file, or drop
  the lines.
- 92 BOMs load with one or more components missing (215 lines). They're listed on the BOM
  spreadsheet's "Missing components" tab.
- BOMs on bought-in FGSL products are held back. X3 builds manufactured products only.

### 6.3 Routes
- Routes on RAWML or FGSL products are held back (71 lines, 36 products). X3 routes manufactured products only (Ethan, Run 2).
- 5 Nov: 116 lines are on 15 products Access now routes, but X3 holds them as FGSL / RAWML from Run 2. **James, 5 Nov: leave them in, X3 skips them**, so the file goes as built (TES-12567-01-GA 48 lines, BOT-12631-08-00 19, TIE-12515 18, MS-0346603 16, and 11 others). If SDI makes them, they should be FGML in X3. That's a category change, so it goes with Marc's PHANT workaround.
- From live data since 5 Nov: `rebuild/routes.py`, with work centres from `rebuild/work_centres.csv`.
- Work centres: section 8.

### 6.4 Product-suppliers
- Access holds no supplier against the part: STK_STOCK_2.STK_SUPPLIER1–10 are empty.
- From purchase order history in ASC_POR_TBL, which starts on 1 September 2022. Each
  product's suppliers are ranked by most recent order. **Every pair loads** (since 4 Nov) in the
  template's three columns, main supplier first. The PIO column was rejected by the import on 5 Nov.
  The priority is on the "Supplier priority" tab, not loaded.
- 2,377 bought-in products haven't been bought since September 2022, so they have no
  supplier.
- 110 Access suppliers (1,770 products) have no Sage supplier code. MPR01 alone is 940
  products.

### 6.5 Suppliers and customers
- **Tax rules (VACBPR).** X3's table: DOM, FRDOM, FRVAT, FRZER, PLDKR, PLOEU, PLOKR, ROWC,
  ROWS, XVRS. **There is no EU rule.** For UAT, EU customers are ROW / ROWC (as UNI100, which
  loaded) and EU suppliers are ROWS. **Finance to confirm before go-live.**
- **VAT numbers (EECNUM).** Format: GB + 9 digits (or 12 for branch traders), no spaces. An
  EU number has its 2-letter country prefix.
  - The 180 suppliers rejected in UAT had dummy numbers: two real Polish numbers copied
    across 117 suppliers, TEMPJAF placeholders, and GB numbers on overseas companies.
  - Dummies are blanked, because UK suppliers load with a blank.
  - Access holds real VAT numbers for only 78 of 1,259 suppliers (PL_ACCOUNTS.SU_VAT_REG_NO).
  - About 427 supplier GB numbers are fabricated: they run in sequence and only 28 of 441
    pass the HMRC check digit. They load, but **finance must replace them**.
  - ROL100 had an 8-digit number, now blanked.
- Customer TEC100: postcodes moved out of the address lines (POSCOD error).
- A semicolon between two emails split two customer rows. The first email was kept.

#### Customer address rules (4 Nov, from Run 2's XPOSCOD / XSAT rejections)

`scripts/fix_customer_addresses.py` applies these to **every customer address**, not only the
ones X3 rejected. Every change goes on the "Address fixes" tab; anything a rule can't settle goes
on "Address check". **They must run on every rebuild of the customer file.**

1. **Postcode left in the address text → moved into the postcode field.** This applies when the
   postcode is blank. It covers a postcode at the end of a line, and the continental order with the
   postcode before the town ("75018 PARIS", "4815 HK BREDA", "F-36330 ARTHON", "DK-2650 Hvidovre"),
   with any country prefix stripped. It's removed from the line. Access's own address fields are
   used as evidence too (next item).
2. **Mistyped GB postcodes:**
   - letter O and zero, or letter I and one, are swapped back (SE1 OHX → SE1 0HX, S021 3SP →
     SO21 3SP, IG10 ILJ → IG10 1LJ). This applies only where one reading with the fewest changes
     is a valid GB postcode, and only to a postcode that already contains letters, so a foreign
     number like "10310" is never "corrected";
   - a space misplaced inside the inward code is fixed (DN2 4 PE → DN2 4PE), but only if the
     district stays as typed. "G13 SQ" is left alone: a digit is missing, not a space;
   - a Polish postcode is written NN-NNN (055 32 → 05-532).
3. **Text in the postcode field → the postcode only** ("77990,FRAN" → 77990). A US or AU state
   code found there ("NY 10013", "NSW 2000") moves to State/Region.
4. **Wrong country:**
   - a Dublin Eircode, or a Dublin district ("DUBLIN 15"), marked GB → IE, with the routing
     key as the postcode (D15);
   - a GB address that names another country in its text, with no valid GB postcode → that
     country (the rule used for the new accounts on 27 Oct). Cyprus, Shanghai, Dublin and so on;
   - a country name typed into the postcode field ("IRELAND", "TURKEY", "MALAYSIA") → that
     country, with the postcode left blank.
5. **Phone numbers → brackets removed** ("0046 (0) 470705100" → "0046 0 470705100", as James
   did by hand for Run 2).
6. **State/Region** (the template's "County / region" column, never filled before), using the
   standard ISO 3166-2 codes:
   - CA: from the postcode's first letter (M → ON);
   - AU: from the postcode range (2000 → NSW);
   - US: from the ZIP code range (10013 → NY), or the state code typed with it;
   - AE: from the emirate named in the address (Ras Al Khor, Jebel Ali or Dubai → DU; Sharjah → SH);
   - otherwise a state code written in the address.
   **Asked of Ethan:** the X3 field code for that column (it has none in the template; SAT?) and
   whether X3's region codes are these ISO codes.
7. **AE has no postcodes:** a number in an AE postcode is a PO box, so it's moved into the address
   as "PO BOX nnnnnn" and the postcode is left blank (DRE100's 239600).
8. **Access's own address fields are evidence** (from `bp_identifiers_run3.sql`, so for the
   accounts it covers). These fields are in `SL_ADDRESSES` but **the customer build never used
   them; the customer part of the kit must:**
   - **AD_COUNTRY** holds the real country as text where AD_COUNTRY_CODE says GB ("CANADA",
     "BRAZIL", "Nederland", "BANGKOK, THAILAND"). It decides the country before the address text does;
   - **AD_ADDRESS_USER1 / 2 and AD_COUNTRY** hold towns and postcodes ("L5L 5Y5", "S9 1TQ" typed in
     AD_COUNTRY with "FAO-" in the postcode field);
   - a Dutch postcode split across fields ("3315" + "LG Dordrecht") is joined: 3315 LG;
   - a GB postcode whose inward part was split ("G13 SQ", stored by Access as "G13SQ") takes its
     only valid reading, G1 3SQ (79 Gordon Street, Glasgow).

On 4 Nov: **507 fixes (223 on the six X3 rejected); 1 address left to check** (BEA101, AU, no
postcode or state; it isn't one of the six, so it wasn't in the Access query). Every rejected
address is settled.

#### Supplier VAT rule (4 Nov, from Run 2's FR rejections)

`scripts/fix_suppliers.py`. Run 2 blanked VAT numbers as dummies; the Access values are now
**checked, not assumed**:
- A French VAT number is FR + a 2-digit key + the 9-digit SIREN, where the key is
  (12 + 3 × (SIREN mod 97)) mod 97 and the SIREN passes the Luhn check. A value passing both is
  a real FR VAT number whatever prefix Access gave it, so it's restored with FR. GAL500 →
  FR65572062594 and ICE500 → FR73539546192 (Access had "GB…").
- A value passing no check (FR, GB or SIREN) stays blank, for Finance. Nothing is made up.
- The CRN (SIRET, 14 digits) can't be derived: it's the SIREN plus a 5-digit site number Access
  doesn't hold. Ethan has been asked whether X3 accepts the 9-digit SIREN meanwhile.
- Each rejected supplier is listed on "Supplier check" with what it still needs.
- **The VAT numbers are read straight from Access** (PL_ACCOUNTS.SU_VAT_REG_NO, via
  `bp_identifiers_run3.sql`). That found a third: BUR500 → FR96790182786, a new account of 27 Oct
  whose VAT number never reached the file. It also showed GAL500 and ICE500 are stored in Access
  with no prefix: the "GB" was added by the earlier build.
- **Supplier postcodes:** the customer rule 1 is applied to every supplier address. French and
  Spanish suppliers had the postcode before the town in an address line: 11 postcodes (22 field changes), e.g.
  AMG500 "75018 PARIS", BAL500 "F-36330 ARTHON", PLS500 "03802 ALCOY".
- **Tax codes:** Access has the FR suppliers on FZ / FV and BAL500 on SV (standard VAT), which is
  why BAL500 came out DOM. Finance to decide.

#### Where Access keeps VAT numbers (`sql/vat_sources_discovery.sql`, 4 Nov)

The users said Access SupplyChain holds VAT numbers the files don't have. Every VAT or registration
column in SDILive was checked:

| Column | Values (distinct) | Used for |
|---|---|---|
| `PL_ACCOUNTS.SU_VAT_REG_NO` | 79 (79) | supplier file, already |
| `SL_ACCOUNTS.CU_VAT_REG_NO` | 90 (85) | customer file, already |
| `SL_ADDRESSES.AD_VAT_REG_NO` | 631 (89) | **customer file: fills gaps (below)** |
| `SL_ADDRESSES_COPYA.AD_VAT_REG_NO` | 122 (70) | customer file: fills gaps (below) |
| `ASC_PL_ACCOUNTS.SUP_COMPANY_REG_NO`, `PL_ACCOUNTS.SU_COMPANY_REG_NUMBER` / `SU_CIS_COMPANY_REG_NO`, `ASC_COM_TBL`, `SL_ACC_TEMP`, `SOP_TRN_TEMP` VAT fields | 0 | – |

**Suppliers: there is nowhere else.** The gaps in the supplier file are gaps in Access. A blank
VAT number loads on a non-FR supplier, so Finance only has to supply the FR ones.

#### Customer VAT rule (4 Nov)

`sql/customer_vat_numbers.sql` (read-only; run after `add_new_accounts_to_xref.sql`) lists every
number per customer, from the account and from every address. Then `scripts/fill_customer_vat.py
<output>` works on the address-fixed BPC in place.

Of the 303 customers, 32 had a number. A blank EECNUM is filled only when all of these hold:
- the number passes its country's format (EU VIES formats, GB/XI with HMRC check digits, CH, NO);
- it's for the customer's own country;
- no other customer has it;
- it's the customer's only number, or the only one on an invoice, statement or main address.

Spaces, dots, dashes and NBSP are removed and the country prefix added (GB342074427), matching the
numbers already in the file. Everything else goes on the "VAT check" tab with the reason, e.g.
a Dutch-format number on a UK customer, or a number shared with another customer. Numbers
already in the file are never changed. Afterwards, copy the file to the current set and rerun
`exclude_customers.py` for the without-Tesco copy.

Tested on the six customers' addresses held from `bp_identifiers_run3.sql`:
- TEC105 gets GB342074427 (one copy in Access has NBSPs);
- PER101 gets NL001875607B01;
- a number shared with another account, and a GB number with bad check digits, are both held for checking.

**One company, two accounts.** A shared number is filled when every account holding it has the
same first two words of name and Access holds it on this account's own record. Examples:
SAS100 / SAS101, and TEC110 / TEC115 (TECHTRONIC). X3 doesn't require EECNUM to be unique. These
are marked "shared with …" on "VAT filled".

**Result, 4 Nov evening (output of 18:32):**
- **24 filled, 10 of them shared** (BOO104, CAS100, HHA100, LIP100, PER101, SAS100/101, SIM101,
  TEC106–112, TEC114, TEC115, TEC118–122, TES102, WIL102). **56 of 303 customers now have a VAT
  number, against 32.**
- **5 left on "VAT check":**

  | Customer | Number in Access | Why not filled |
  |---|---|---|
  | LIN101, LIN102 (CH) | the UK company's GB number, on delivery addresses | GB number on a Swiss customer |
  | PET101 (GB, NI) | PET100's IE number | not a UK number |
  | ROL100 | 8 digits | not a GB number |
  | TEC116 (PL) | TEC103's DE number | not a PL number |

- **The other 247 have no number anywhere in Access.**
- Stray numbers on delivery addresses of filled customers are listed and ignored, e.g. TEC119's
  "864199168801" (8 for B).

#### Stock and product prices (checked 4 Nov)

**Every product holding stock is in the product file with a cost line:** 4,888 products,
£4,065,281 at Access lot cost. 4,727 have a real cost. 161 are at 0, and Access values their
stock at £0 too, so the opening stock still ties to Access. SDI should still give them a cost.
Base price (BASPRI) comes from Access STK_BASEPRICE; 0 where Access holds none, and loaded all
the same.

### 6.6 Sales orders
- Ship (SHIDAT) and requested delivery (DEMDLVDAT) dates before 2025 move to the accounting
  date. 2024 dates were rejected.
- A ship date before its order date is an Access typo (e.g. ordered 19 Aug 2026, ship 20 Jun
  2025). It takes the requested delivery date.
- Order dates are never changed.
- Credits sitting on orders (negative prices, £93,241.98 in the 22 Oct extract, largest a
  customer's monthly credit of £75,023.49) are held back. They need raising as credit notes.
- Multi-drop orders: Access has no delivery address on the order or the line, and the store
  allocation isn't recorded on the order. Still to find.

### 6.7 Works orders (ASC_WOR_TBL)
- Open = WOR_STATUS blank (744 of 55,657). C = complete.
- WOR_ORDER_TYPE: WS = standard. WP = prototype (placeholder products such as PROTOS and
  M&S-PROTOTYPE, held back). WR = one row.
- Quantity = WOR_ORIG_QTY − WOR_GOOD_QTY. WOR_AMD_QTY has never been used (27,356 completed
  orders checked).
- Start = WOR_CREATED_DATE (WOR_FIRST_DATE is never set). End = WOR_DATE_SCHED, never before
  the start.
- 453 of 638 are child orders (e.g. 70021093/01 under 70021093). Asked Ethan whether X3
  creates them from the parent's BOM.
- Open questions to Ethan: order number, quantity meaning, work in progress (47 part-made,
  £292,085.66 booked), past dates, prototypes.

### 6.8 Ledgers
- Customer items: SL_TRANSACTIONS, customer = ST_COPYCUST. Supplier items: PL_TRANSACTIONS,
  supplier = PT_COPYSUPP.
- Outstanding balance, not original value. Sterling is held as "£" in Access and becomes GBP.
- Repeated references get a suffix. Archived-but-outstanding items are a finance question.
- Missing accounts: Marks & Spencer plc, Boots UK and two Techtronic ELC accounts hold £3.87m.
  M&S plc to MAR100 for UAT is asked.

### 6.9 Dates and site
- Accounting date for UAT: 20261031. It's used by BICX, BISX and the SOH date moves.
- **Stock (YA004SMR) Posted Date (IPTDAT, column D) = the day the stock is loaded, today's date
  on load day (James, 28 Oct), not the accounting date.** Set `STOCK_DATE` (yyyymmdd) when running
  `populate_guides.py`. It's a fixed value, not the system date, so a rebuild gives the same file.
  The view's 20261031 is replaced, on the Held back tab too. UAT file of 28 Oct: 20261028.
  **Go-live run: 20261231.**
- **Go-live run: dated 31 December 2026 (James, 28 Oct).** For that run:
  - the accounting date is **20261231**. Change the three `-- ACCOUNTING DATE` literals in
    `views_v2.sql` (vw_SMR_V2, vw_BICX_V2, vw_BISX_V2), and `ACCOUNTING_DATE` in `populate_guides.py`,
    which it uses to move SOH dates;
  - the stock posted date is `STOCK_DATE=20261231`;
  - the extract is taken at the 31 Dec close, all files on the same day (golden rule 1).

  An older note said 20270103 (the day before go-live, 4 Jan). That's replaced.
- S01A is the only site, for every site field.

---

## 7. Stock locations (Marc's X3 list, 22 Oct)

2,470 locations, each code unique across types:

| Type | Locations | Codes |
|---|---|---|
| BARD | 2,310 | AA01–LF33 |
| GDSIN | 144 | A01L–A36L, A01U–A36U, B001–B036, C001–C036 |
| DESP | 8 | T001–T008 |
| EXT | 7 | HARD, TPSM, SYST, ALDE, LOGX, PNCL, PION |
| WH01 | 1 | A001 |

Access bin to X3 location (`scripts/map_bins.py`):

| How | Rule | Bins |
|---|---|---|
| exact | The bin is already an X3 code | 437 |
| rule | Racking padded (AA2 → AA02); goods-in level (A10-UP → A10U); bays padded (B5 → B005) | 253 |
| suggested, for Marc to confirm | HARD*/HAR<n> → HARD; SYST; ALDER/ABG → ALDE; PION; LOG → LOGX; TPSM; TRAIL<n> → T00<n> | 27 |
| default | People's names, work areas, single-letter racking F1–O90 → A001 | 1,213 |

- Don't map NW H1–H90 to HARD: those are racking.
- **Go-live issue:** 3,986 of 6,303 lots (£2.47m of £3.44m) land in A001. Marc to create
  locations, or stock to be moved or counted before cut-over.
- **7 Dec: Sage X3's own listing (`Locations.xlsx`, 2,475)** = this list + EXT location BARD + 4 INT (to delete, left
  out). TUNN and WH02 have no locations. On the 2 Dec cut-off: 4,092 of 8,363 lots (£2.93m of £4.61m) land in A001,
  £2.08m of it stock with no bin in Access (log, 7 Dec 10:50).
- **7 Dec (Acuity): BARD is its own location type, not part of EXT.** All BARD stock is in the listing (the 2,310
  racking locations). The stray EXT location "BARD" is deleted after RTZ: the build leaves it out
  (`STRAY_LOCATIONS` in `run_transactions.py`), and no lot was ever mapped to it.

---

## 8. Work centres (X3 list, from James's screenshot)

| Code | Title | Code | Title |
|---|---|---|---|
| ALAB001 | Acrylics Assemble Pack | MLAB001 | Metal Assembly Packing |
| ALAB002 | Acrylics Drill | MLAB002 | Metal Dressing |
| ALAB003 | Acrylics Glue | MLAB003 | Metal Guillotine |
| ALAB004 | Acrylics Line Bend | MLAB004 | Metal Manual Labour |
| ALAB005 | Acrylics Manual Labour | MLAB005 | Metal Roll |
| ALAB006 | Acrylics Pin Router | MLAB006 | Metal Tube |
| AMAC001 | Acrylics CNC | MLAB007 | Metal Weld |
| AMAC002 | Acrylics Diamond Polish | MMAC001 | Metal Fold |
| AMAC003 | Acrylics Laser | MMAC002 | Metal Laser |
| JLAB001 | Joinery Benchwork | MMAC003 | Metal Powder Coat |
| JLAB002 | Joinery Assembly Pack | MMAC004 | Metal Punch |
| JLAB003 | Joinery Wetspray | MMAC005 | Metal Robomac |
| JMAC001 | Joinery CNC | MMAC006 | Metal Spot Weld |
| JMAC002 | Joinery Edge Banding | MMAC007 | Metal Tube Bend |
| JMAC003 | Joinery Machines General | STD | Standard Work Centre Labour |
| JMAC004 | Joinery Saw | LAB001, MAC001 | "To be removed" – never use |

- Group: A = Acrylics, J = Joinery, M = Metal. LAB = labour, MAC = machine. Site S01A.
- The mapping from the old Access work centres to these codes is in the routes file
  `ZSDIROU2_load1_routes-V4-cleansed` (for example Access LASM → MMAC002 Metal Laser, ROBO →
  MMAC005 Metal Robomac). **Keep that file. It is the only record of the mapping.**
- Check on every run: every WST is on this list, and the operation descriptions fit the title
  (laser on the laser centres, fold on Metal Fold, P-COAT on Metal Powder Coat).

---

## 9. Checks before handing files over

**Rule 1f (7 Dec 21:30) - also checked:** no load workbook has rows on a "Held back" sheet; every row of the
extract's SOH / POH / WOR / SMR / BICX / BISX grids is in its file (counts compared); rows with an issue are
reported as **ISSUE** (in the load, highlighted, never a stop). The STOP below must read **0** - give the accounts
codes and re-extract; nothing is "left out on purpose" without James's name in `agreed_exceptions.json`.

**Automatic since 7 Dec 20:15: `scripts/rules_gate.py`** (James: "we shouldn't even be running this.. we know to run
this for every extract"). It runs at the end of every build - `run_transactions.py` and `top_up.py --consolidated` -
writes `RULES_CHECK.md` into the set, and **any FAIL stops the build** ("Fix the build (not the file by hand)"). The
hand-over zip is made only by `rules_gate.py <set> --zip <out.zip>` on a passing set. A FAIL becomes EXCEPTION only
through `<set>/agreed_exceptions.json` with who, when and why. It checks, file by file: the template field count,
cp850 / CRLF / no quotes (1c); a spreadsheet beside every load file (1c); Ethan's characters (5); the V7 product rule
(4.1); every product in the target X3 or loaded first, never on PHANT in stock / orders / works orders; site S01A;
every account known; stock date and Jim's locations (7), no zero quantities; orders grouped (line 1000 starts one, one
header per order); dates (6.9: required dates not past, order date ≥ 2024, order ≤ ship ≤ delivery); BOM parents,
routes and works orders on FGML / PHANT; unique keys and codes, one cost per product; the STOP check below; each
file's Notes stating its extract time, all from one extract (1). **Still by hand:** the live-account completeness,
tax / VAT and ledger reconciliation checks below.

- [ ] **STOP if anything was dropped for want of an account.** The "rows dropped - no Sage
  account" check in `views_v2.sql` must read 0 for SOH, POH, BICX and BISX. On 27 Oct it read
  1,428 / 124 / 255 / 241. It was reported but not acted on, and live customers and suppliers
  with open invoices and orders were missing from X3. A non-zero count blocks the hand-over.
- [ ] Every live account (open items, open orders, or traded in 24 months) is in the customer or
  supplier file, whatever its data-quality grade. A grade decides what has to be fixed, never
  whether the account is migrated.
- [ ] Every file: field count equals the template's; headings equal the template.
- [ ] No disallowed characters in code and text fields (emails, phones and websites excepted).
- [ ] Product codes unique in the product file.
- [ ] Every ITMREF / CPNITMREF in BOMs, routes, costs, product-suppliers, works orders,
      stock, purchase orders and sales orders is in the product file, spelled exactly the same.
- [ ] BOM parents, routes and works orders only on FGML or PHANT.
- [ ] BOM parent + alternative + sequence unique. Route product + operation unique. One cost
      per product.
- [ ] Every customer and supplier on orders, open items, product-suppliers and delivery
      addresses is in the customer or supplier file.
- [ ] Tax rules only from X3's table. VAT numbers in a valid format or blank.
- [ ] All stock locations on Marc's list.
- [ ] Ledger totals reconcile to Access to the penny.

---

## 10. Access SupplyChain – where things are

There is no data dictionary for Access; everything below was found by querying the database.

| Data | Table, columns |
|---|---|
| Products | STK_STOCK (STKCODE, STKNAME, STK_DO_NOT_USE, STK_ARCHIVE); STK_STOCK_2 (STKCODE2, STK_SUPPLIER1–10, all empty); ASC_PMA_TBL (PMA_PART_ONLY, PMA_DESC_1/3, PMA_UOM, PMA_COST_MAT); migration.LOAD_ITM (ITMREF, ITMDES1–3) |
| Sales orders | ASC_COR_TBL (COR_OUR_NUMBER, COR_LINE_NUM, COR_PART_ONLY, COR_CUSTOMER_CODE, COR_ORDER_DATE, COR_CUSTOMER_DUE, COR_EXPECTED_DATE, COR_QTY_ORDERED / DELIVERED, COR_DISC_PRICE, COR_DISC_PRICE_PER, COR_ORIG_PRICE) |
| Purchase orders | ASC_POR_TBL (POR_NUMBER, POR_PART_ONLY, POR_SUP_CODE, POR_ORDER_DATE, POR_DUE_DATE, POR_QTY_ORDERED / DELIVERED, POR_FORN_PRICE, POR_UOP_PRICE, POR_UOP_PRICE_PER, POR_CURR_CODE, POR_UOM). History from 1 Sep 2022 |
| Stock lots | ASC_LOT_TBL (LOT_PART_ONLY, LOT_WH, LOT_NUM, LOT_SUB, bins). 11 warehouses |
| Works orders | ASC_WOR_TBL (WOR_ORDER, WOR_PARENT_ORDER, WOR_ITEM_ONLY, WOR_SALORD, WOR_ORIG_QTY, WOR_AMD_QTY, WOR_GOOD_QTY, WOR_CREATED_DATE, WOR_FIRST_DATE, WOR_DATE_SCHED, WOR_STATUS, WOR_ORDER_TYPE, WOR_BOOKED_MAT / LAB / SC_COST) |
| Customer ledger | SL_TRANSACTIONS (ST_COPYCUST = customer, ST_HEADER_REF); SL_ACCOUNTS (CUCODE, CUNAME, CU_COUNTRY_CODE, CU_TAX_CODE); SL_ADDRESSES (AD_ACC_CODE, AD_CODE ...) |
| Supplier ledger | PL_TRANSACTIONS (PT_COPYSUPP = supplier, PT_HEADER_REF); PL_ACCOUNTS (SUCODE, SUNAME, SU_VAT_REG_NO, SU_COUNTRY_CODE) |

---

## 11. Traps we hit – don't hit them again

**A manual Sage X3 pull for the SCREENS must write where the portal reads (8 Dec).** `x3_api.py pull` without `X3_EXPORT_DIR` writes to `C:\Users\administrator.SDI\SDI_X3_exports[_UAT]\<date>` - right for the migration's lists (section 12), but the portal reads `C:\ProgramData\SDI\LiveOrders\X3_exports[_UAT]` (the server's `X3_EXPORT_DIR`). On 8 Dec a products / BOMs / routes pull for Search landed in the user folder and was copied across with robocopy. For the screens: set `$env:X3_EXPORT_DIR="C:\ProgramData\SDI\LiveOrders\X3_exports"` first (the pull adds `_UAT` for `--env uat`) - or don't pull at all: since 8 Dec the explorer reads a new part live.

**Lessons from 7 Dec – the worst day of the migration so far (James: "this is very poor work"):**
- **Zips went to Acuity without the rules applied.** The stock zip was sent with load-first files that had no
  spreadsheet (1c); the consolidated set was ready to send with 117 rows dropped (section 9's STOP) and works orders
  on FGSL. Now the rules check runs inside every build and no zip is made unless it passes (section 0, READ FIRST).
- **A known-bad extract was still used.** The 3 Dec lessons below said the 2 Dec extract had lost the 18 Nov accounts
  (the DELETE), and the 3 Dec plan said re-extract - yet every 7 Dec set was built from it. A set is built only
  from a fresh, complete extract.
- **Rows were held back after James had said "we can't hold ANYTHING back"** (22 negative-value order lines, 52
  works orders, 169 BOM lines, 93 route operations), and holding back 14 more works orders was even proposed. Rule 1f:
  load it, highlight it, list who fixes it.
- **The runbook carried a wrong figure** (4,041 SO dates re-set; the build said 2,507). Figures in the log are copied
  from the build's own summary, never typed from memory.
- **Names in the public repo:** two supplier names went into the runbook and tracker. Codes only (section 0, rules).

**Lessons from 3 Dec – read before every extract:**
- **An "add" script must never delete.** `add_new_accounts_to_xref.sql` deleted every 'new account' row before re-adding its own 86 / 83. On 2 Dec that silently removed the 32 / 35 accounts of 18 Nov, and their items and orders dropped out. Every cross-reference script is now insert-only. The CHECK lines (new accounts 118 / 118; dropped counts) must be read before any build.
- **Access holds credit-type items positive.** PAY, CRN and ACR (for suppliers, ADR) have positive open amounts; the type gives the sign. Never infer "debit" from a positive amount on a credit type. The 17 Nov rule "CRN > 0 → MINV" turned every credit note into an invoice.
- **A join to a master table can multiply rows.** Join masters with OUTER APPLY (TOP 1) unless the key is known to be unique. Prove the count: SMR lots must equal STOCKVAL's.
- **Prove a report against the source's own report before trusting it.** The aged reports were run against Claire's 4 Nov Access reports until every band matched (Access bands are 0–29 / 30–59 / 60–89 / 90+ despite the headings).
- **Reports and load files come from the same moment.** A report run later can only be compared, never reconciled. Use the comparison tool and class every difference.

**Working lessons (5–11 Nov) – read before every run and every e-mail:**
- **Every date you give someone, check the weekday.** On 11 Nov a deadline went out as "Friday 14 November"; Friday was the 13th. Run `python3 -c "import datetime;print(datetime.date(2026,11,13).strftime('%A'))"` before sending.
- **A fixed replacement date goes stale.** Past required dates were moved to 6 Nov; by the reload on 11 Nov that date was itself in the past. The replacement date must be after the load day. Regenerate on the load day (`--required-date`), or use a date comfortably ahead (30 Nov for Run 4).
- **"Only these files, nothing else" means exactly that** (James, 5 Nov). Holding back lines on PHANT products was an extra nobody asked for, and it was undone. Apply only the change asked for, then say what else you'd recommend, separately.
- **Don't remove rows X3 will skip** (James, 5 Nov). The 116 route lines on bought-in products stay in the file; X3 skips them.
- **When Ethan flags a rule on one file, check every file it applies to.** He found 2023 order dates on POs; the same 385 lines sat in the sales orders and were fixed in the same pass.
- **Reconcile ledgers on a net basis** (invoices less credits and receipts / payments), excluding the accounts not in X3. Check journals' direction: CAP500's £22,500 journal is the only supplier difference (11 Nov).
- **Prove "nothing else changed" cell by cell** before sending a regenerated file, and keep every moved value on a "Re-dated" / "Held back" tab.
- **Keep superseded files out of reach:** move them to a `superseded_<date>` folder so they can't be attached by mistake.
- **E-mails go in the chat, ready to paste** – not in .md files (James, 5 Nov).
- **Lists that name customers or suppliers stay inside SDI.** Send one attachment per team (Purchasing, Customer Service, Finance) with only their items.
- **Never invent a key Acuity will reconcile against** (Ethan, 11 Nov). The -2, -3 suffixes on BISY made
  documents that don't exist in Access. Use the source system's numbers; where one is missing,
  ask (rule 1d), don't make one up.
- **A rule that merges rows must check what the merge loses** – header fields that differ between
  the rows (dates, references) go to the first row only. Say so before sending.
- **Tell the user plainly what wasn't rebuilt or what's missing** (rules 1d and 1e) – never leave a stale file in a "current" set unannounced.


- **Collation:** dbo tables are Latin1_General_BIN, the migration schema is CI_AS. Use
  `COLLATE DATABASE_DEFAULT` on every join, UNION and comparison across them.
- **Encoding:** Access exports are DOS cp850. 0x9C is £, 0xF8 is °, 0x9D is Ø. Read and write
  cp850, or 209 characters get mangled.
- **Excel damage:** codes read as dates (a midnight time stamped on), leading zeros lost.
  `standardise_v3.py` repairs them, but only onto a code that exists.
- **Semicolons inside values** (two emails) split a row and shift every later field.
- **Hidden characters:** CHAR(160) in codes; `?` where Access lost a character; `£s` where
  it lost an apostrophe.
- **The old migration views were wrong in ways that load silently:** the price-per divisor
  used as the price, a filter that dropped most live orders, the wrong site and date format,
  stock at standard cost from the stock master, and a currency rule that loaded 97% of
  supplier items at zero. Use views_v2.sql.
- **Names had been changed in the load files** (cut to 35 characters, & and brackets
  removed). The cross-reference must reproduce that.
- **Snapshot timing:** products graded by last activity against today's date.
- **Macro:** skips two heading rows. BICY and BISY (was BICX / BISX) have one.
- **Missing accounts drop rows silently.** The order and invoice views inner-join to the
  cross-reference, so an account with no Sage code loses its orders and invoices from the export.
  The data-quality grades (customers: GOOD only; products: OLD) left live accounts and products
  out. Every live record is migrated; a grade only says what to fix. See the section 9 STOP check.
- **Queries on SDILive:** read-only against Access (`dbo`), and narrow to the codes needed
  before joining or totalling. Two queries on 27 Oct ran far too long because they totalled whole
  tables first. Check brackets and REPLACE arguments before sending.
- **Don't start a dependent import while the one before it is still running.** On 27 Oct
  YA004BPCDL was loaded while the customer import (over an hour) was still going:
  - TES101 gave "Table modification in progress", because the customer import had the record open;
  - TEC100, DRE100 and MAR101 gave "BCGCOD / BPCPYR mandatory" and "Address code does not
    exist". Those customers weren't in X3 yet, so X3 tried to create them from the three
    delivery-address fields.

  Wait for each import to finish, read its log, then load the next. Reloading BPCDL afterwards is safe.
- **COALESCE over Access text columns:** Access often stores "nothing" as '' not NULL, so
  `COALESCE(a, b, c)` stops at an empty b. NULLIF every candidate:
  `COALESCE(NULLIF(a,''), NULLIF(b,''), c)`.
- **Supplier rejections cascade:** a rejected supplier takes its product-supplier rows, open
  items and purchase orders with it. Load suppliers first and read the log.
- **Linked folders in the transaction chain hold the 27 Oct set** (`out_v8`, `tmpl_t2`,
  `uploads_tmpl5`). Use them for templates only, never data. `build_sheets.py` read the works
  orders from `out_v8/YA004MFG_load8_works_orders.txt`, so the first evening build had 27 Oct's
  638 works orders. It was caught because the change report showed 0 changes. It now reads that
  run's `out_mfg/YA004MFG_load7_clean_run.txt`. **A file showing no change after a week is a
  question, not good news.**

---

## 12. How to regenerate the load files – the ONE procedure (8 Dec; use only this)

James, 8 Dec: "is the .md up to date so when we have to re generate the files for loading we can easily do?" It
wasn't: this section still described 27 Oct, and section 0's run-order table was 3 Dec's (four scripts short, and
`--hold-phant`, which breaks rule 1f). This is the whole procedure now. **Proven 8 Dec:** on a clean copy of the 7 Dec
inputs, `regenerate.py` rebuilt the set sent to Acuity - the same 29 files, every load file and CSV byte-identical,
the rules check PASS 127 / ISSUE 6 / FAIL 0.

**Who does what:** James runs the SQL (PC, SSMS on SDILive) and the Sage X3 pull (server). The build is one command,
run in a Claude session (or anywhere with Python 3, openpyxl and this repo). Same day for all of it.

### Step 1 – PC window: the latest scripts

```
git -C C:\SDI_X3\repo pull
```

### Step 2 – SSMS on SDILive, part A: the cross-reference (Results to Grid)

Open each file from `C:\SDI_X3\repo\sagex3\migration\`, **Ctrl+A then F5** (F5 with text highlighted runs only that
text - 7 Dec's "Could not find stored procedure"). These change **only our own `migration.*` objects**, never Access's
tables; all are insert-only and safe to re-run.

| # | Script | Read before going on |
|---|---|---|
| 1 | `sql\add_new_accounts_to_xref.sql` | the AFTER COMMIT line |
| 2 | `sql\add_new_accounts_2026-11-18.sql` | ADDED (0 / 0 on a re-run) |
| 3 | `sql\add_open_accounts_to_xref.sql` | ADDED c / s, and the ADDED ACCOUNTS grid - send it back (new codes: customers 1xx, suppliers 5xx) |
| 4 | `sql\views_v2.sql` | "Commands completed successfully" |

### Step 3 – SSMS on SDILive, part B: the extracts (Results To File)

Query → Results To → Results To File (tab-delimited), **Ctrl+A then F5**, save into `C:\SDI_X3\extract_<yyyy-mm-dd>\`
under exactly these names. All read-only. One session, one after the other.

| # | Script | Save as | Note |
|---|---|---|---|
| 5 | `rebuild\sql\extract_accounts.sql` | `extract_accounts.txt` | |
| 6 | `rebuild\sql\extract_products.sql` | `extract_products.txt` | |
| 7 | `sql\product_suppliers_v4.sql` | `product_suppliers.txt` | |
| 8 | `rebuild\sql\extract_routes.sql` | `extract_routes.txt` | |
| 9 | `rebuild\sql\extract_transactions.sql` | `extract_transactions.txt` | **the cut-off** - after close of business |
| 10 | `sql\branch_addresses.sql` | `branch_addresses.txt` | |
| 11 | `sql\bins_and_delivery.sql` | `bins_and_delivery.txt` | |
| 12 | `sql\supplier_bank_details.sql` | `supplier_bank_details.txt` | bank details: never git, never email |

### Step 4 – server window: the target's own lists (read-only, the SAME day)

```
$env:X3_API_CONFIG="C:\ProgramData\SDI\x3_api.json"
```

```
& "C:\Program Files\Python310\python.exe" C:\SDI_X3\repo\sagex3\integration\x3_api\x3_api.py pull products customers suppliers --env mig
```

`--env mig` is SDI Mig; use the go-live folder's name for the go-live run. The server's Python, never the PC's
(`C:\Python314`). It writes `products.csv`, `customers.csv`, `suppliers.csv` to
`C:\Users\administrator.SDI\SDI_X3_exports\<yyyy-mm-dd>` on the server (`\\10.0.0.5\c$\Users\administrator.SDI\SDI_X3_exports\<yyyy-mm-dd>` from the PC).

### Step 5 – hand the files over: where each one goes

The run folder is `runs/<extract date>` (scratchpad in a Claude session - private, never git).

| File | Goes in |
|---|---|
| 5, 6, 7, 8, 9 (the five extracts) | `<run>/extract/` |
| 10, 11, 12 | `<run>/ref/` |
| Jim's `Locations.xlsx` (Sage X3 location list) | `<run>/ref/` - the last one, unless Jim sends a new one |
| `products.csv`, `customers.csv`, `suppliers.csv` (step 4) | `<run>/ref/x3/` |
| `supplier_code_corrections.csv` | `<run>/ref/` - only if Sage codes were corrected after the extract (8 Dec) |

### Step 6 – build: ONE command

```
python sagex3/migration/scripts/regenerate.py runs/<yyyy-mm-dd> --load-day <yyyymmdd> --stock-date <yyyymmdd>
```

- `--load-day`: the day Acuity loads. Past required / expected dates become this (Sage X3 refuses past dates). Never
  in the past. If the load slips, run the same command with the new day - no new extract.
- `--stock-date`: the stock's posted date - SDI Mig reload `20261201`; go-live `20261231`.
- `--target "We are SDI"` (or the go-live folder's name) when the set is not for SDI Mig. The cost year is 2027
  automatically for stock dated 31 Dec 2026 (Acuity, 30 Nov: 2026 for test loads, 2027 for go-live).
- **It checks the inputs first** and stops naming anything missing, a no-account / blank-code count above 0 (re-run
  step 2's script 3, then 4, then re-extract), or a past load day. Then: products, costs, BOMs, routes and
  product-suppliers (`rebuild/run.py`, code corrections first) → the six transaction files and the accounts to load
  first (`run_transactions.py --load-all`) → the hand-over set (`top_up.py --consolidated`) → the rules check and the
  zip (`rules_gate.py --zip`). Any step failing stops everything. **Fix the build, then run the whole command again -
  never edit, cut or zip a file by hand.**
- **Writes:** the set `runs/<run>_consolidated/`, the zip `runs/<Target>_complete_set_<cut-off>.zip` (made only on a
  PASS, with `RULES_CHECK.md` in it), and `<run>/REGENERATE.md` (what ran, on what, the counts).
- **What a good run ends with:** `PASSED` in `RULES_CHECK.md` (FAIL 0; ISSUE rows are in the load and flagged), and
  every "Adds up?" = yes (each extract count equals its file's).

### Step 7 – hand over, the same day

1. The register of open issues (Claude Doc "SDI Mig reload – workarounds, assumptions and open issues") - refresh its
   counts from the new `0_Everything_accounted_for_<cut-off>.xlsx` ('Issues to fix', 'Check before loading').
2. The email to Ethan with the zip (drafted in chat; James sends): **reset the target's transactions first** (or
   everything doubles), load in the 'Load order' sheet's order (0a–0c accounts, 1–4 products / costs / BOMs / routes,
   5 stock, 6–8 orders, 9–10 open items), by the load day.
3. Runbook 0a and the running log, Jira (SCRUM-167) and the tracker.

### The go-live run (31 Dec) – what differs

- Target: the go-live Sage X3 folder - its lists pulled with its own `--env`, `--target` set to its name.
- `--stock-date 20261231`; costs dated 2027 (automatic); `--load-day` = the day Acuity loads in January.
- Not in this set: a whole customer / supplier master-data reload (section 0 table: "not yet one step"). Accounts the
  files name that the target doesn't hold ARE in it (0a–0c).

### What decides a product is migrated (rule 1a, `rebuild/products.py`)

A product goes in if it holds stock; is on an open sales, purchase or works order; was sold, bought or made in the
last 2 years; is graded GOOD or INCOMPLETE; or is a component, at any depth, of a BOM that goes in. Every other
product is on the products workbook's "Not migrated" sheet with its last activity - **dormant products stay out
(James, 8 Dec)**; one needed later comes across with `scripts/bring_across.py` (section 12a). The build stops if a
stocked or ordered product, or a BOM component, is left out.

**On 7 Dec:** 19,502 products migrated; 23,323 not migrated (14,618 with no sale, purchase or works order since
Access's history starts, spring 2023; 2,895 last used Apr–Dec 2023; 5,810 Dec 2023–Dec 2024). 1,166 of the 23,323 are
already in SDI Mig from the October loads (graded differently then); the reload is transactions only, so they stay
there.

### 12a. Bringing a product across from Access, when it's needed (8 Dec)

For a dormant product needed again - a repeat order, an estimate naming an old part. It uses the migration's own rules
and brings every BOM component the target doesn't hold, at any depth, components first.

1. **Build** (a Claude session, or anywhere with the repo and the latest run folder - which is only read):

   ```
   python sagex3/migration/scripts/bring_across.py runs/<latest run> <code> [<code> ...] --env uat
   ```

   Access's code or Sage X3's. `--env uat` = We are SDI, `mig` = SDI Mig. About a minute. It writes
   `runs/bring_across/<yyyymmdd-hhmm>_<code>/`: `<code>_ZSDIITM`, `_YITC`, `_YA00408BOM`, `_ZSDIROU2` (each .xlsx with
   its .txt, rule 1c), `<code>_bring_across.xlsx` (Notes: the extract it came from; Products: each one and why; Check)
   and `run.json`. A code Access doesn't hold STOPs, named. **Tested 8 Dec** on the 7 Dec run: a dormant product with
   28 components → 40 products (39 components SDI Mig lacks), 53 BOM lines, 239 route operations, components first.
2. **Read its Check sheet:** zero cost, a made product with no BOM or route, PHANT parts.
3. **Copy the folder to the server**, e.g. `C:\SDI_X3\bring_across\<folder>`.
4. **Load - server window, test environments only** (the Estimate → Sage X3 loader and its guard; create-only; a
   product X3 holds is never changed). First the dry run, which reads Sage X3 and says what it would create:

   ```
   & "C:\Program Files\Python310\python.exe" C:\SDI_X3\repo\sagex3\integration\x3_api\x3_load.py plan C:\SDI_X3\bring_across\<folder>
   ```

   then the load:

   ```
   & "C:\Program Files\Python310\python.exe" C:\SDI_X3\repo\sagex3\integration\x3_api\x3_load.py load C:\SDI_X3\bring_across\<folder> --apply --confirm <code> --by <name>
   ```

   - We are SDI: products, costs, BOMs and routes through Sage X3's import templates (ZSDIITM, YITC, YA004BOMP,
     ZSDIROU2) by the web service. SDI Mig has no web-service pool: products by the API, BOMs and routes imported by
     hand from the files.
   - **Live Sage X3 (after go-live): the loader refuses it** (live data is never changed without sign-off). Import the
     files by hand (Usage → Imports, in that order) or send them to Acuity until a live route is agreed.
- The product is as it was at that run's extract. If it has changed in Access since, re-run extracts 6 and 8
  (products, routes) into the run folder first.

---

## 13. State at 27 October 2026

**Files for the clean run (mapped spreadsheets):**

| Spreadsheet | Rows |
|---|---|
| YA004BPS_suppliers_MAPPED | 706 (623 + 83 new) |
| YA004BPC_customers_MAPPED | 6,169 rows (217 + 86 new customers) |
| YA004BPCDL_delivery_addresses_MAPPED | 6,169 |
| ZSDIITM_products_MAPPED | 16,499 |
| ZSDIITMSUP_product_suppliers_MAPPED | 8,644 (965 added, 54 changed for the new suppliers) |
| YA00408BOM_boms_MAPPED | 30,131 |
| ZSDIROU2_routes_MAPPED | 31,255 |
| YITC_product_costs_MAPPED | 9,597 |
| YA004MFG_works_orders_MAPPED_clean_run | 638 |
| YA004SMR_guide_MAPPED_clean_run | 6,303 lots, £3,437,532.29 |
| YA004POH_guide_MAPPED_clean_run | 579 lines (479 + 100 new suppliers') |
| YA004SOHPJ_guide_MAPPED_clean_run | 3,161 lines (2,012 + 1,149 new customers') |
| YA004BICY_guide_MAPPED (was BICX) | 817 items, £8,788,291.72 (+230, £3.54m). Company = C01; B and N swapped (3 Nov) |
| YA004BISY_guide_MAPPED (was BISX) | 2,280 items, £6,953,942.83 (+253, £0.84m). CURLED removed; Company = C01; B and N swapped (3 Nov) |

Data: everything from the 21 Oct export, except the new accounts' rows, which are from 27 Oct.
The real load needs one fresh extract of everything, on one day.

**Known gaps. Nothing else is known to be missing; these are:**

| Gap | Size | Where it shows | Status |
|---|---|---|---|
| Live products graded OLD (section 6.1) | 1,681 products: 1,473 with stock, 250 on open orders | SMR Held back: 2,176 lots, £603,151. SOHPJ Held back: 418 lines. POH Held back: 204 lines | **Must be fixed before go-live (James, 27 Oct).** Rebuild the complete product file with them in (rule 1b, no top-up file), and make sure their stock comes through in SMR. Stock in X3 has to match Access |
| Order lines with a negative value (a credit on an order) | 4 SO lines, 1 PO line | SOHPJ / POH Held back | X3 needs a credit note. SDI to decide |
| Accounts left out on purpose | Customers: 4 intercompany, ESD01, FSC01, IBS01 (no address). Suppliers: 72 employee expense accounts, 6 non-suppliers | Customers_to_add.xlsx, Suppliers_to_add.xlsx. Their 56 open sales order lines and 1 customer item are not loaded | Finance to confirm |
| Product-supplier links for products not in the product file | 575 products (106 bought in 2026; products_bought_2026_not_loaded.sql has their grades) | not loaded | Follows the OLD products decision |
| Alternative suppliers | 3,150 | not loaded: the template has no priority column | Ethan: a PIO column |
| VAT numbers missing | 221 accounts: 194 suppliers (185 dummy numbers removed), 27 customers | `VAT_numbers_needed.xlsx` (out_sue), with a column for the correct number | **Push back on the users / Finance for the real numbers** (27 Oct). Don't load dummies again |
| Products with no standard cost (YITC) | 6,902 of 16,499: 3,522 bought (RAWML / FGSL), 3,380 made (FGML / PHANT). 860 hold stock (£1.86m at lot cost). E.g. FIXING49, FIXING29, FIXING2685, FIXING443, PLASCOAT002, PLASCOAT004 (30 Oct) | YITC has only 9,597 costs: the cost source covered only products with an Access cost | A cost is available for 2,689 bought products: the stock lot cost (655) or the last purchase price (2,034). 833 bought products have none. Made products: ask Marc whether X3 rolls their cost up from BOM and route |
| Rows held in Track 2 | 33 shared product codes, 12 BOM lines, 71 route lines, 28 costs | V8_track2_report.xlsx | SDI decisions below |

**Waiting on Marc:** whether October is open in UAT; the go-live date; carriage as lines or
invoice element; the ship-to field on SOHPJ; static data (999100, 999200, 18L, payment terms,
EUR/USD); the 27 suggested bins, A001 and the racking; whether YA004ITM
replaces ZSDIITM.

**Waiting on Ethan:** DIE/CCE field names; the X3 lot
export; the tax rules for UAT; BOMs and routes on bought-in products; route use status 1 or
10; the sub-assembly code in operation descriptions; a PIO column on ZSDIITMSUP; S500; the
works order questions; clean-run error logs.

**SDI decisions:** which product keeps each of the 33 shared codes; the 14,304 products BOMs
use but the load leaves out; real VAT numbers and EU tax rules (finance); credits on sales
orders; the multi-drop store allocation; the bought-in products with no supplier (fewer now: 965 were the new suppliers' products);
the live products graded OLD; the employee expense and intercompany accounts left out.

**Confidentiality:** when emailing suppliers, email yourself and put the recipients in BCC,
never CC (Claire Newall). Supplier and customer lists are not kept in git.

---

## 14. Fixes applied – both tracks, file by file

**This is the summary of every improvement made to each mapped spreadsheet. Keep it current:**
add each new fix here the day it's made.

Counts are from the 21 Oct – 4 Nov builds. They will move with each fresh extract, but the
fixes themselves are what every rerun must repeat.

**Applies to every file (from 31 Oct):**
- Complete files only, never a top-up (rule 1b).
- A `;` load file built from each saved spreadsheet, in the format of the V1.3 files James
  loaded (rule 1c).
- No exclusions by assumption (rule 1a). **Zero prices and costs are never a reason to leave
  anything out (4 Nov check).** Rows at zero, all loaded: 15,154 products (base price), 602 SO
  lines, 22 PO lines, 241 stock lots, and 937 costs (loaded at 0 since 2 Nov).

### Track 1 – opening transactions

| File | Fixes applied |
|---|---|
| **YA004SMR** opening stock | Mapped column for column to the template. **Description (column E) = the product code, the product key on each line. Posted Date (column D) = 20261031 for Run 3, the last day of the previous period (Ethan, Run 2; was 20261028); 20261231 at go-live**, on the Held back tab too. Full lot cost (material + labour) from the lot records. Product codes as loaded. **Locations:** every Access bin mapped to Marc's list (437 exact, 253 by rule, 27 suggested, 1,213 to A001); 2,317 lots on a real location, 3,986 in A001. **Supplier lots:** 232 cleaned, spaces to hyphens. Held back 2,176 lots (£603,150.76) whose product is not in the product load. Clean run: 131 product codes changed to the V7 codes. |
| **YA004SOH → YA004SOHPJ** open sales orders | New template: Dim Code (DIE) = D02 and Dimension (CCE) = P00003 added between Header text and Line (22 columns). **Dates:** 293 lines with a ship or delivery date before 2025 moved to 20261031; 64 lines shipping before their order date given the requested delivery date; order dates unchanged; header dates the same on every line of an order (253 lines). **Text:** 145 cells cleaned to Ethan's rule; 878 blank descriptions filled from the product file. Lines renumbered from 1000 per order (271); 30 orders rearranged so identical headers are never adjacent. Units to EA, £ to GBP, outstanding quantity, discounted price. Held back 200 lines, including the credits on orders (£93,241.98). Clean run: 47 product codes changed. |
| **YA004POH** open purchase orders | Mapped to the template. **Text:** 36 descriptions cleaned (M&S-TOOLING → M AND S-TOOLING). 272 blank descriptions filled. Lines renumbered (33), 26 orders rearranged. Held back 193 lines. Clean run: 5 product codes changed. |
| **YA004BICX → BICY** customer open items | Mapped to the template. Outstanding balances, positive values, £ to GBP, Sage customer codes via the cross-reference, repeated references suffixed. Reconciles to Access to the penny. The character rule found nothing to change. **28 Oct:** renamed BICY; Company column added at D. **3 Nov:** Company = C01; Document and Source Document swapped as Acuity did, with every Document kept unique (160 suffixed; the 18 receipts and journals with order number 0 take the invoice number). **27 Oct:** +230 items for the new accounts. |
| **YA004BISX → BISY** supplier open items | **3 Nov:** Company = C01; Document and Source Document swapped, every Document kept unique (454 suffixed). **28 Oct:** CURLED removed, Company added at D; 317 blank Source Documents filled with the document reference. As BICX, plus CURLED = GBP (removed in BISY). **References:** 84 document references with spaces or / cleaned (2026158/77 → 2026158-77), still unique. 3,134 text cells tidied (dashes, double spaces). A 23-column version without CURLED exists in case X3 rejects it. |
| **YA004MFG** works orders (new) | 638 of the 744 open Access works orders, one line each. Quantity = ordered less made. Start = created date. End = scheduled date (13 that ended before they started now end on the start date). Held back 106: 36 with nothing left to make, 42 with no BOM, 25 not a product (all 16 prototypes), 3 with no route. Clean run: 42 codes changed. |

### Track 2 – master data

| File | Fixes applied |
|---|---|
| **YA004BPS** suppliers | **4 Nov (`scripts/fix_suppliers.py`), Run 2's FR rejections:** 3 VAT numbers restored from Access: GAL500 → FR65572062594, ICE500 → FR73539546192 and BUR500 → FR96790182786. All pass the French key and SIREN checks. 11 supplier postcodes moved out of the address lines (continental order; 22 field changes). The other 8 have nothing valid in Access. Each is listed on "Supplier check" with what Finance must supply: EECNUM; CRN = the 14-digit SIRET, whose 5-digit site number isn't in Access; BAL500's tax rule DOM; PLS500 is ES with a GB number. **VAT:** 186 dummy numbers blanked. These were two Polish numbers copied across 117 suppliers, TEMPJAF placeholders, and GB numbers on overseas companies; they were the cause of the 180 rejections in UAT. **Tax rule:** 28 suppliers on EU set to ROWS. **Text:** 211 name and address cells cleaned. Address flag 2 on all (already right). A reload file of the 179 rejected suppliers was made for UAT. |
| **YA004BPC** customers | **4 Nov (`scripts/fix_customer_addresses.py`), Run 2's XPOSCOD / XSAT rejections: 507 address fixes by rule, on every customer** (223 on the six X3 rejected), each listed on "Address fixes"; rules in section 6.5. **1 address left to check.** First pass, for the record:
  - postcode moved out of the address lines, 120;
  - GB postcode O/0 or I/1 confusion and spacing, 12, only where one reading is valid and the district is unchanged;
  - text removed from the postcode, 13, with a US / AU state code kept as the State/Region;
  - country corrected, 55: Dublin Eircodes and districts to IE (D15), a country named in the address or typed as the postcode;
  - phone brackets removed, 2;
  - State/Region with ISO codes, 14: CA from the postcode letter, AU / US from the postcode range, AE emirate from the address;
  - AE PO boxes moved out of the postcode, 4.
  10 addresses left on "Address check". The X3 field code and region codes for "County / region" are asked of Ethan. **Tax rule:** the 10 EU customers (56 address rows) set to ROW / ROWC, as UNI100. **VAT:** ROL100's 8-digit number blanked. **TEC100:** postcodes moved out of the address lines (POSCOD error). **Two rows** split by a semicolon between emails put back to 34 fields. **Text:** 367 cells cleaned. Address flag (AG) checked: 001 = 2, others = 1. |
| **YA004BPCDL** delivery addresses (new) | 2,268 rows, one per customer address. For customers with several addresses the name is built from company + store line + postcode, within 30 characters. Built from the cleaned customer file. |
| **ZSDIITM** products | **4 Nov, first live run of the rebuild kit** (`extract_products.sql` + `rebuild/run.py`): **19,868 products, +3,369, 0 removed.** The new products cover 1,412 holding £585k of stock, 358 on open SOs, 97 on open POs, 50 on works orders, 1,954 bought, sold or made in the last 2 years, and 525 BOM components. 2,078 of them were graded OLD and 1,001 REVIEW. Of the held-back transaction rows, 2,080 of 2,176 stock lots, 359 of 406 SO lines, 201 of 205 PO lines and 20 of 25 works orders now have their product; the rest have no stock or open order in Access today. PHANT usage test: 534 to FGML (97 sold, 437 stocked or made). Description 3 filled from PMA_DESC_3 on 10,701 loaded products. 52 description changes are Access edits since October; one looks wrong in Access ("OS OS" on BCR-12503-00-GA). **Already loaded = always stays** (register 22). 22 live products hidden by a shared code are on Check (register 23). **4 Nov, earlier: 1,653 descriptions filled.** Where description 1 was only the code (sub-assemblies, "zombie" parts: "10074-02-SA01" → "BASE WELDMENT"), it takes description 3, then 2 (`scripts/fill_product_descriptions.py`). The other 100 wait for PMA_DESC on the product extract. **Codes (V7):** 451 changed, 160 because of a symbol, 291 only to upper case, with no new duplicates. **Descriptions (V8):** 4,426 cells cleaned (Dowel£s → Dowels, £ per 1000 → GBP per 1000, 50° → 50 deg, & → AND). 68 blank descriptions filled. 137 missing in-use products added (V6). Held back 33 rows: a code on two products. |
| **ZSDIITMSUP** product-suppliers (new) | **4 Nov (`rebuild/product_suppliers.py`): 14,729 pairs, every supplier with a PIO priority:** 10,838 main and 3,891 alternatives (+6,087). 2 pairs gone, both because Access changed the PO line since 22 Oct. 4,148 pairs held, all for products not migrated (no activity). Earlier: | 7,679 products with their main supplier, from purchase history since Sept 2022. 3,150 alternatives held for a priority column. The cause of the blank suppliers in planning: 2,143 rows belonged to the 179 suppliers rejected on VAT. |
| **YA00408BOM** BOMs | **V6:** every code rewritten to the product file's spelling, Excel damage repaired, lines split into loadable and held back. 33,596 held: parent or component not in the product load (14,304 products). **V7:** 10 recovered by the code rule. **V8:** 11 lines on bought-in FGSL products held, 1 exact duplicate dropped, 1 clashing sequence moved on. 92 BOMs load with a component missing (listed). |
| **ZSDIROU2** routes | Work centres checked against X3's list: all 31 used are X3 codes, and each operation is on the right type of centre. 4,607 operation descriptions cleaned (P/C → P-C). 71 lines on 36 bought-in products held. Use status 1 kept (guide example; asked Ethan). |
| **YITC** product costs | **4 Nov (`rebuild/costs.py`): 19,868, one per product.** Loaded costs are kept (15,562). New products: Access material cost 2,523, stock lot cost 352, last purchase price 15, BOM roll-up 4, 0 on Check 475. 232 products loaded at 0 now carry an Access cost. 1,180 at 0 in all, 161 of them stocked. The RATE grid came back empty, so EUR / USD use Access's 30 Oct ledger rates. **2 Nov: a cost line for every product, 16,499** (Run 2 loaded 9,597). Sources, in order: Access standard cost 9,597; stock lot cost 778; last purchase price 2,049 (393 EUR / USD at Access's own ledger rate); BOM roll-up 3,138; **no cost in Access, loaded at 0, 937** (73 of them hold stock), all on Check. Codes aligned to the product file and Excel damage repaired (V6). Confirmed all under material (cost type 1). 28 second costs held, for codes that were on two products. |
| **YA004BPSC** supplier banks (new, 28 Oct) | 626 BACS suppliers. BIDNUM = "XXXX" + 6-digit sort code + 8-digit account. 37 on Check. Confidential: kept in the restricted bank folder, never in git or e-mail. `.txt` written 3 Nov. |

### Mapping and cross-reference work behind both tracks
- **Customer and supplier codes:** the cross-reference was rebuilt by name against the loaded
  files: 623/623 suppliers, 217/217 customers. The old CUS1001/SUP1001 numbering was dropped.
- **Product codes:** one rule everywhere (section 4.1). V6 aligned all product-side files to
  the product master; V7 removed every symbol; V8 cleaned descriptions.
- **Stock locations:** Access bins to Marc's 2,470 X3 locations (section 7).
- **Work centres:** checked against X3's 33 (section 8).
- **The old migration views** were rewritten (views_v2.sql): price-per divisor, order filter,
  site, date format, stock cost source, currency rule.
- **Missing live accounts (27 Oct):**
  - 86 customers and 83 suppliers added, with their addresses, product links, open orders and invoices (section 4.2);
  - existing rows unchanged in every file;
  - left out on purpose, for Finance to confirm: intercompany, ledger and employee expense accounts.

---

## 15. Templates and files received from Acuity

| Received | From, when | What it is | What we did with it |
|---|---|---|---|
| Five Track 1 guides: YA004SMR, SOH, POH, BICX, BISX | Ethan, 20 Oct zip | The opening transaction templates. Confirmed latest: BICX 10/06/2026, BISX 29/01/2026, others 23/10/2025 | Mapped column for column; field counts 19 / 20 (now 22) / 15 / 23 / 24 |
| Answers on the five files | Marc, 22 Oct | S01A only site; X3 bin codes to map; accounting date = last day of the previous period; positive values with currency in its own field; Invoice Element 1 = carriage; CURLED yes; carrier blank OK; X3 numbers orders; outstanding qty and discounted price correct; X3 calculates status; FOC lines OK; ship-to column can be added | Built into the files |
| **Location_List.xlsx** | Marc, 22 Oct | 2,470 X3 locations in 5 types (section 7) | Every Access bin mapped; stock file rebuilt |
| **Import_Error_Troubleshooting_Guide.xlsx** | Ethan, 20 Oct (sent again 27 Oct, identical) | The UAT errors: 180 supplier codes (VAT), 11 customer errors (10 VACBPR, 1 POSCOD) | Root causes found and fixed (dummy VAT numbers, no EU tax rule, TEC100 postcodes). S500 queried |
| **Import errors email** | Ethan, 20 Oct | Product, BOM, route and cost errors are missing products from stray symbols, mainly % and ?; clean every symbol | Done (V7). Also found most BOM errors are products missing from the load, and 33 shared codes |
| **YA004ITM_guide.xlsx** + macro email | Marc, 23 Oct (sent again, identical) | Macro version of an import template: a cover sheet with defaults and a button that writes the .txt from "Data with Headings", skipping 2 rows; sheet names hard-coded. Product layout of 19 columns (statistical groups, expiry, shelf life, serial, tax level GSR, back-to-back) | The macro didn't survive email (plain .xlsx, empty cover sheet). We use spreadsheets with the same sheet naming. Whether YA004ITM replaces ZSDIITM is asked |
| **SDI_Data_Migration_-_Import_Notes.docx** | Ethan, 23 Oct | Per-template fixes: allowed characters; BP tax rule table (no EU); AG address flag rule; GB and EU VAT formats; products and descriptions more thoroughly; BOMs need loaded products; work centre mapping; costs under material; SOH dates (2024) and DIE/CCE; SMR lots must be X3 lots; BICX/BISX "worked", missing accounts; IME column on BISX to come | Every point applied or asked (sections 5, 6, 14). The X3 lot export is still needed |
| **YA004SOHPJ** (instructions) | Ethan, 23 Oct | SOH + Dim Code (D02) and Dimension (P00003) between columns M and N | Built as YA004SOHPJ (22 columns), DIE/CCE to confirm |
| **YA004BPSC_guide.xlsx** | Ethan, 28 Oct | Supplier bank details: BPSNUM, BPAADD, CRY, BIDNUM (XXXX + sort code + account), PAB1, BICCOD, PAB2 blank, CUR, BIDNUMFLG 2. BACS suppliers only | Mapped (section 3); `supplier_bank_details.sql` + `build_bpsc.py`. Built 28 Oct: 626 loaded, 37 on the Check tab |
| **BICY / BISY layout** | James, 28 Oct | BICX and BISX renamed YA004BICY and YA004BISY; CURLED removed from BISY; new column Company between C (Customer / Supplier) and D (Site) in both | Built (`build_bicy_bisy.py`). Company = C01, the value that loaded in Run 2 (3 Nov) |
| **YA004BPCDL_guide.xlsx** | Ethan, 23 Oct (sent twice) | Customer delivery addresses: BPCNUM, BPAADD, BPDNAM. Load after customers | Built, 2,268 rows |
| **ZSDIITMSUP_Guide_V2.xlsx** | Ethan, 23 Oct (sent twice) | Product-suppliers: ITMREF, BPSNUM, ITMREFBPS (= product code) | Built, 7,679 rows; PIO asked |
| **YA004MFG_Guide.xlsx** | Ethan, 27 Oct | Works orders: 11 columns, BOM code and routing code 10, update code C, status 1. Example rows are illustrative, not live orders. Standard spreadsheet tools can't read its styles; it was read from the XML | Built, 638 orders; 6 questions asked |
| **X3 work centre list** (screenshot) | James, 27 Oct | 33 X3 work centres with group, type and title (section 8) | Routes checked against it: all match |

**Still to receive:** the X3 lot export (SMR); the field names for SOHPJ's two new columns; the IME column for BISX; clean-run
error logs; the original BPC and BPS template workbooks, to keep with this runbook.

---

## 16. Where the data stands, and the fixes for the next run (27 Oct)

### Better than where we started
- **Rejections fixed at the root:** the dummy VAT numbers (180 supplier rejections), the missing
  EU tax rule (10 customers), the postcode error, and the symbols in product codes that broke
  products, BOMs, routes and costs.
- **The extract is right:** the old views had a wrong price divisor, a filter that dropped most
  live orders, the wrong site and date format, stock at standard cost, and 97% of supplier items
  at zero. All of that was replaced by views_v2.sql, and BICX reconciles to Access to the penny.
- **One product code rule in every file.** Every file is checked against the product, customer
  and supplier files before hand-over.
- **Every file is a mapped spreadsheet on the template**, read back cell by cell.
- **The live accounts that were missing are in:**

  | | Before | Now |
  |---|---|---|
  | Customers | 217 | 303 |
  | Suppliers | 623 | 706 |
  | Customer open items | £5.25m | £8.79m |
  | Supplier open items | £6.11m | £6.95m |
  | Open sales order lines | 2,012 | 3,161 |
  | Open PO lines | 479 | 579 |
  | Product-supplier links | 7,679 | 8,644 |

- **The main open gap:** live products graded OLD (section 13, Known gaps).

### Fixes to make before the next run, most important first
1. **Product selection: migrate every live product. Required, not optional: every product with stock must be in the product file, and its stock must come through in SMR.** Change the OLD rule in
   `migration.vw_DQ_ITM` (our view, so allowed) so that stock on hand, an open PO or sales
   order, or a purchase in the last 24 months counts as activity. That brings in the 1,681
   products, the £603k of stock and about 620 order lines. Then their stock, orders, BOM lines and
   product-supplier links come through with no extra steps.
2. **Customer and supplier selection: migrate every live account,** whatever the grade.
   - Build the new accounts into the base customer and supplier files, not as an add-on.
   - Make the new account pairs manual pairs in `xref_sage_codes_TEMPLATE.sql`, so the separate
     `add_new_accounts_to_xref.sql` step goes away.
   - Keep the codes already given out: TIE02E = TEC103, TIE02POL = TEC104.
3. **Views: never drop a row without saying so.** Change the four order and invoice views from
   JOIN to LEFT JOIN on the cross-reference and return the Access code. `populate_guides.py`
   already holds back "Account is not in the customer/supplier load", so missing accounts show
   on the Held back tab, not vanish. Keep the section 9 STOP check.
4. **Check Track 1 against the clean-run files.** `populate_guides.py` checks products against
   the UAT product file (`uploads_final/ZSDIITM_Cleansing.txt`), and accounts against the loaded
   files unless `CUSTOMER_FILE` / `SUPPLIER_FILE` are set. Point all three at the final clean-run
   files.
5. **One extract, one day, for everything.** Today's files mix 21 Oct and 27 Oct data. Also make
   the "Data exported ..." date in the guides' Notes a parameter, not fixed text.
6. **Apply the new-account address rules to all customers and suppliers:**
   - split run-together Access address lines (the first customer file has
     "OAKWOOD DISTRIBUTION LTDGREAT BANK ROAD");
   - take the country from the address where Access says GB (994 addresses on the new customers alone);
     350 rows still have GB with a non-UK postcode (27 Oct file): mostly TTI store addresses with
     German postcodes (TEC106 / TEC118 140 each), plus TEC105 152 "77990FRAN". X3 accepted the
     same pattern on the first pass (TES101 "LE5", PER100), so they load, but the country is
     wrong. Detect the country from the postcode format and the town as well as from a country
     line;
   - the character rule on postcodes too: TEC122 002 / 003 have "FOT 2151" with an accented O;
   - move UK postcodes out of the address lines;
   - make delivery descriptions unique;
   - VAT numbers only with a valid country prefix.

   This is `build_new_customers.py` / `build_new_suppliers.py` logic, to run on the whole file.
7. **VAT numbers: push back on the users.** Send `VAT_numbers_needed.xlsx` (221 accounts) to
   Finance or the account owners and load their answers. Never put a placeholder in a VAT field.
   A blank loads; a dummy is rejected or, worse, accepted as wrong.
8. **Load time.** The full customer file (6,169 rows, one per address: Marks & Spencer plc alone
   has 1,207) took over an hour in UAT on 27 Oct. Records were being created; X3 builds every
   address. For go-live:
   - allow the time in the cut-over plan;
   - always load the complete file (rule 1b). Ask Marc how the import treats rows for records that already exist (skip or update);
   - ask Marc whether rows for existing customers are skipped or updated, and whether the import
     can run faster (for example without the address checks).
9. **Product category PHANT is set mechanically.** In `migration.vw_ITM` a product is PHANT if
   it's a BOM parent and also a component anywhere in Access's BOM table, including old BOMs
   that aren't migrated. Example: 9758-00-GA (MASTER TILL ASSEMBLY, £2,285, sold to PER100) has
   its own BOM (22 lines) and route (5 joinery operations). It's on 10 open sales order lines but
   is PHANT, only because two unmigrated BOMs (STDTPSSTORE001, TPS-9758-GA2) use it.

   Of 3,427 PHANT products:
   - 298 are on open works orders;
   - 127 hold stock;
   - 32 are on open sales orders;
   - 138 aren't a component of any migrated BOM.

   **Ask Marc / Ethan what PHANT does in X3.** If it's a true phantom (not stocked, exploded into
   the parent's works order), those products need to be FGML.

   **The test (28 Oct, `PHANT_review.xlsx` in out_sue lists all 3,427):**

   | Group | Test | Count | Category |
   |---|---|---|---|
   | A | Part in its own right: on an open sales order, or not used in any migrated BOM | 165 | FGML |
   | B | Stocked / made sub-assembly: used in a migrated BOM, but holds stock (£24k) or has its own open works order (292) | 367 | not PHANT: FGML, or a sub-assembly category if X3 has one (Marc) |
   | C | Used only inside BOMs, nothing on hand or on order, but has a supplier | 13 | check: RAWML / FGSL |
   | D | True phantom: used only inside migrated BOMs; not sold, stocked, made on its own or bought | 2,882 | PHANT |

   Rule for the next run: set the category from this test in the product build, not from
   "parent and component anywhere in Access". The files have no sales history beyond open
   orders, so a product sold in the past but not now falls to B or D; add last-sold to the extract.
10. **Decisions to get before the run:**
   - Finance: employee expense accounts and intercompany; EU tax rules.
   - SDI: the 33 shared product codes; credits on orders; the OLD-product stock if rule 1 isn't adopted.
   - Ethan: a PIO column for alternative suppliers.
   - Marc: service items (installation, delivery, tooling) and the multi-drop ship-to.
11. **Queries:** read-only against Access; narrow to the codes needed before any join or total;
   check brackets and REPLACE arguments; say what a query changes at the top.

---

## 17. Run 2 results, and Run 3 (4 Nov)

### Run 2, 27–28 Oct: what X3 rejected (Ethan's notes, 28 Oct)

| File | Errors | Cause | Fix | Owner |
|---|---|---|---|---|
| ZSDIITM, YA004BOMP, YITC | 0 | – | – | – |
| ZSDIROU2 | 32 | "Table is full 150": the X3 screen holds 150 operations | Widen the screen | Marc / Ethan |
| YA004BPS | 22 | 10 FR suppliers have no EECNUM (intra-EU VAT number) or CRN (SIRET), which X3 needs for FR. PLS500 is ES with a GB VAT number. BAL500 is FR on tax rule DOM | Finance to supply the numbers; never a dummy | James / Finance |
| YA004BPC | 6 | XPOSCOD postcode format: TEC100, TEC105, UNI103. XSAT missing State/Region: DRE100, MAR101, PER101 | Fix the addresses (register 20) | James |
| YA004BPCDL | 1,400+ | Every one belongs to the six customers above (1,425 addresses; MAR101 alone has 1,205) | Clears once the six load | – |
| ZSDIITMSUP | 22 | Error messages wrong; the records loaded | Ignore | – |
| YA004MFG | 3 | Possibly wrong messages | Acuity to investigate | Ethan |
| YA004POH | 3 | Supplier BAL500 missing (failed in BPS) | Clears with BPS | – |
| YA004SOHPJ | 900+ | "Sales product missing" on PHANT products. 32 PHANT products are on 82 open lines: sold, so not true phantoms (usage test, group A) | FGML, part of the PHANT decision (SCRUM-168) | Marc / Ethan |
| YA004SMR | 1,500+ | "Product not in managed stock" on FGSL products: 451 products, £1.72m | Make FGSL stock-managed (register 21) | Marc / Ethan |
| YA004BISY | 5, then 12 | Blank Source Document (Acuity filled BLANK); then SOG500 and BAL500, which failed in BPS | Blanks were already fixed in our build (the 317, section 3); suppliers clear with BPS | – |
| YA004BICY | 0 | Acuity added Company = C01, and swapped NUM and BPRVCR | Both now in our build (section 3) | – |

Acuity also noted for SMR: Posted Date (IPTDAT) "probably needs to be the last day of the
previous period". For Run 3 that's **20261031**, the same as the accounting date. Go-live stays
20261231.

### Run 3, 4 Nov: the plan (Acuity, 3 Nov)
- **RTZ on all transaction data. Master data stays** (products, customers, suppliers ...).
- Import any missing master data, to make it as clean as possible: the failed suppliers and
  customers above.
- Imports: BPSC, BICY, BISY, SOHPJ, POH, MFG, essentially every opening-transaction import, with
  the Run 2 errors fixed.
- Then reconcile the opening transactions with Jim, to judge their quality and find what's missing.

### Run 3: the extract and build, on the day (replaced 4 Nov: see the next section)

**Superseded.** `views_v2.sql` no longer outputs the data grids (it now ends with checks). Built
as below, the transactions would have had no stock grid and the other grids in the wrong
positions. Use "Opening transactions from a live extract" below.

### Opening transactions from a live extract (4 Nov; use this)

**One morning, three scripts on SDILive, one command:**
1. `sql/add_new_accounts_to_xref.sql`. It changes only `migration.XREF_*` and is re-runnable. Its
   checks should show 86 customers and 83 suppliers.
2. `sql/views_v2.sql`. It changes only `migration.` views and ITM_LOOKUP. Its output isn't needed.
3. `rebuild/sql/extract_transactions.sql`, **only after step 1 has committed** (its last line
   reads "AFTER COMMIT 86 83 0"). Run before the commit, its CHECK grid reads 0 / 0 and about
   1,900 rows are dropped: the 17:06 run on 4 Nov. Read-only. Save the **whole** output, Results To File,
   tab-delimited, as `<run>/extract/extract_transactions.txt`. Its labelled grids are:
   - CHECK: new accounts in the cross-reference and rows dropped for want of an account (the STOP check);
   - TOTALS: the control totals for the reconciliation;
   - SOH, POH, SMR, BICX, BISX, WOR: the data.

Then `python scripts/run_transactions.py <run> --stock-date 20261031`. `<run>/out` must hold the
day's product build (`rebuild/run.py`), so the transactions use exactly that product file's codes.

It runs the proven chain unchanged (map_bins → build_mapped_guides → populate_guides →
recode_ledgers_v7 → build_mfg → build_bicy_bisy → build_sheets) in a fresh `<run>/work` folder.
Reference files are generated from the product build, replacing the old UAT product lists. It
writes the six spreadsheets with their `;` load files, `RUN_SUMMARY.md` (the checks, control
totals, rows and held-back reasons per file) and the change report.

**Tested 4 Nov on the old (21 Oct) extract, to prove the chain:**
- the products from the 4 Nov build cut what's held back: stock lots 2,176 → 83 (8,396 lots load);
  PO lines 205 → 3 (781 load); SO lines 422 → 18 (3,565 load; 17 of the 18 are credits on orders);
- BICY and BISY come out identical to the current set;
- the SO and PO lines that differ are renumbered (new lines on the same orders) or carry a
  filled description. None is lost.
- Works orders: 66 are held for "no BOM", because new products have no BOM in the BOM file until
  the BOM part of the kit is built (SCRUM-164).
**The transaction data must be extracted on the day.** The files built so far come from the
21 Oct extract (`run1/out.txt`) plus the 27 Oct new-accounts export. A reconciliation against
today's Access would fail on everything that has moved since.

On SDILive, in this order (each script says what it changes):
1. `sql/add_new_accounts_to_xref.sql`. Changes only `migration.XREF_*`. Its checks must show
   86 customers and 83 suppliers added. On 27 Oct it hadn't been run, so the new accounts'
   rows were dropped.
2. `sql/views_v2.sql`. Changes only `migration.` views and ITM_LOOKUP. Save the **whole** output
   with Results To File, tab-delimited: it's the `run1/out.txt` that `populate_guides.py` reads
   (grids 7–11). **STOP check:** its "dropped" grid must be 0, or only the accounts left out on
   purpose. The views still inner-join the cross-reference (register 4).
3. `sql/works_orders_extract.sql`. Read-only; save grid 2 as `wor/out.txt`.
4. `sql/bins_and_delivery.sql`. Read-only; grid 1 as `bins/out.txt`, only if bins have changed.

Then build (section 12, step 5), with `STOCK_DATE=20261031`:
`map_bins.py` → `build_mapped_guides.py` → `populate_guides.py` → `recode_ledgers_v7.py` →
`build_mfg.py` → `build_bicy_bisy.py` (C01, swap) → `build_sheets.py`.
BPSC comes from `bank_private/` (confidential; 626 rows; its `.txt` written 3 Nov).

**Before the imports:** the master-data fixes in `out_run3/Run3_master_data_fixes.xlsx`
(`scripts/run3_fix_lists.py`):
- the 11 suppliers and what each needs;
- the 6 customers and their 248 addresses to fix. Examples: GB postcodes with a letter O for a
  zero (SO21, SE1 0HX, CM12 0BP); Cyprus, Shanghai and Dublin addresses marked GB; postcodes left
  in the address lines;
- the 451 FGSL products with stock;
- the PHANT and RAWML products on open sales orders.

**What RTZ means:** "Reset To Zero", Sage X3's reset of transaction data (RAZ, *remise à zéro*,
in the French product). It deletes the transactions for the company or site: stock, orders,
works orders, open items and journals. Setup and master data are kept. For Run 3 this means:
- the opening transactions load again **complete**, which suits rule 1b;
- master data is **not** reloaded. Any fix to a product, customer or supplier (descriptions,
  PHANT / FGSL categories, costs, the 6 customers, the 11 suppliers) has to go in by an update
  import or by hand. Ask Marc whether an import updates an existing record or skips it.
- **Products missing from X3 come first:** every stock lot, order line or works order on a product
  X3 doesn't hold fails again (section 18, item 1).

**Run 3 master data from the extract (4 Nov).** Run `rebuild/sql/extract_products.sql` and
`sql/product_suppliers_v4.sql`, saved as `<run>/extract/extract_products.txt` and
`product_suppliers.txt`. Then:
`python rebuild/run.py <run> --previous <current set> --previous-costs <current YITC> --suppliers <current BPS>`.
It builds three complete files, each with its `;` load file and the change report:
- **ZSDIITM:** every live product, including the OLD ones holding stock, live do-not-use / archived
  products, PHANT by the usage test, and descriptions from PMA_DESC;
- **YITC:** a cost line for every product; a loaded cost is kept, a new product is costed from Access;
- **ZSDIITMSUP:** every supplier pair with a PIO priority.

**First live run, 4 Nov (`runs/2026-11-04`):** done. ZSDIITM 19,868 (+3,369), YITC 19,868, ZSDIITMSUP
14,729. The change report against the current set is in `WHAT_CHANGED.md` and `What_changed.xlsx`.

**Words used with Acuity:**
- **FGSL** = Finished Good, Sold, bought in: a product SDI buys and resells without making it. It's
  one of the four X3 product categories in the template guide: FGML (finished good, made), FGSL
  (finished good, bought in), RAWML (raw material, bought in) and PHANT (sub-assembly). In the
  product file a product is FGSL when it's in no BOM, neither as a parent nor as a component.
- **The FR numbers** = the two identifiers X3 requires on a French supplier:
  - **EECNUM**, the intra-EU VAT number: "FR" + 2 check characters + the 9-digit SIREN, e.g.
    FR12345678901;
  - **CRN**, the company registration number: the SIRET, 14 digits (the 9-digit SIREN plus a
    5-digit site number).
  Both are on the supplier's invoices and letterhead. Finance supplies them; they're never made up.

**Learned 3–4 Nov:**
- **X3 numbers documents itself:** type, site, sequence, e.g. PIN-S01A000015 (purchase invoice;
  creation author ASL = Acuity's user) and MFG-S01A000001. Those numbers are never in our files,
  which carry the Access references. To trace one back, take its supplier, amount and source
  document from X3. Asked Ethan what X3 uses the NUM column for (section 3, BICY).
- **Routes over 150 operations:** only 2 of 6,348, TES-4495-00-08 and TES-4495-00-12 (162 each).
  They caused Run 2's "table is full 150". The screen needs about 170.
- **BPC hand fixes in the loaded V1.3:** James fixed 2 lines by hand: GAL100 phone "0046 (0)
  470705100" → "0046 0 470705100", and TEC105 address 152's postcode "77990,FRAN". The customer
  build must apply both itself: brackets out of phone numbers, and a postcode with no country
  text.
- **The current mapped set** (`Current_mapped_set_2026-11-04`) was checked line by line against the
  files loaded in Run 2:
  - identical: ZSDIITM (before the 4 Nov descriptions), BPCDL, POH, SOHPJ, MFG;
  - different: YITC, BPC (the 2 hand fixes), SMR (columns D and E), BICY and BISY.

### Run 3 build from the evening extract (4 Nov, 18:40)

`add_new_accounts_to_xref.sql` ended "AFTER COMMIT 86 83 0". The rerun of
`extract_transactions.sql` at 18:39:59 showed:
- new accounts 86 / 83;
- dropped rows 56 SO lines / 4 PO lines / 5 customer items / 16 supplier items: the accounts left
  out on purpose.

`extract_products.sql` was run the same evening. Built in
`Current_mapped_set_2026-11-04-pm` (scratchpad):

| File | Rows | Held back | Ties to |
|---|---|---|---|
| ZSDIITM / YITC | 19,883 | 129 (code on two products) | +15 products since the morning, 0 removed |
| ZSDIITMSUP | 14,746 | 4,148 | +17 pairs |
| YA004SMR | 8,621 | 0 | 8,621 lots, £4,090,220.20 = Σ qty × price in the view (the control total £4,090,221.33 is per-lot values rounded to 2 dp: £1.13) |
| YA004POH | 733 | 1 (credit line) | 734 lines |
| YA004SOHPJ | 3,712 | 16 (credit lines) | 3,728 lines |
| YA004MFG | 721 | 48 (38 nothing left to make, 9 no BOM in Access, 1 no route in Access) on the rebuilt BOMs and routes. 634 / 135 on the 27 Oct files | 769 open WOs |
| ZSDIROU2 | 33,499 operations, 7,094 products | 121 (routes on bought-in products) | Rebuilt 5 Nov from the live vw_ROU. The rules reproduce the old file from LOAD_ROU exactly. Of 6,347 routes in both, 6,318 are identical and 29 changed in Access; 747 are new. Access work centre OVEN (9 operations) has no X3 mapping; none is on a migrated product yet. 3 routes over 150 operations |
| YA00408BOM | 32,941 lines, 7,189 BOMs | 170 (155 no quantity, 10 component not a product, 4 exact repeats, 1 on a bought-in parent) | Rebuilt from ASC_BOM_TBL (`rebuild/boms.py`). Of the 6,333 BOMs in both files, 6,210 are identical in content; 856 BOMs are new |
| YA004BICY | 814 | 0 | 814 items, £8,506,050.44 (Σ of amounts, all types) |
| YA004BISY | 2,056 | 0 | 2,056 items, £6,813,472.18 |

The change report can't pair SMR, POH and SOHPJ rows, because the document number is blank: X3
numbers them itself. Their "added / removed" counts there are the whole file. Compare counts and
totals instead.

**Reconciliation (Jim):** `views_v2.sql` prints the control totals: customer and supplier
open items (count and GBP) and opening stock (lots and value, by warehouse). Tie each to X3
after the load. Any difference is a missing or merged transaction.

---

## 18. Everything held back or left out – review (4 Nov)

Under rule 1a, every item here needs a named decision or a fix. The figures are from the current
set. **Items 1–4 affect Run 3 directly.** **4 Nov evening:** the live build (section 17) cleared item 1 for the transactions. The figures now are SMR 0 held, POH 1, SOHPJ 16 (both credits, item 5), MFG 135 (item 6).

| # | What | Where | How many | Why | Revisit: what to do |
|---|---|---|---|---|---|
| 1 | **Products X3 doesn't hold** (live products graded OLD; do-not-use / archived products that are live) | SMR, SOHPJ, POH, MFG Held back; ZSDIITMSUP | **2,176 stock lots (£603k), 405 SO lines, 204 PO lines, 25 works orders; 6,265 product-supplier pairs on 5,689 products (1,752 bought since 2025)**. **4 Nov evening: 0. Every stock lot, SO, PO and WO line has its product** | Product not in the product file | **Run `rebuild/sql/extract_products.sql` and `sql/product_suppliers_v4.sql`, then `rebuild/run.py`. It builds the products, a cost for each and every product-supplier pair.** Import the missing products before the transactions. They're the "missing master data" for Run 3. Without them every one of these rows fails again |
| 2 | FGSL products with stock | SMR | 1,222 lots, 451 products, £1.72m | X3's FGSL isn't stock-managed | Marc / Ethan: make FGSL stock-managed (register 21). **7 Dec: Marc offers stock-managed + FIF** |
| 3 | Customers and suppliers X3 rejected | BPS, BPC, BPCDL, POH, BISY | 11 suppliers, 6 customers, 1,425 delivery addresses, 3 PO lines, 12 BISY items | FR numbers missing; postcodes; State/Region | **4 Nov evening: customer VAT gaps filled from Access addresses (24 customers; 56 of 303 now have one; 5 to check; section 6.5).** **Fixed as far as the data goes, 4 Nov:** customers, 220 fixes by rule with 10 addresses to check; suppliers, 2 FR VAT numbers restored, with the rest needing Finance. `sql/bp_identifiers_run3.sql` pulls every Access field for the 17 accounts, in case more is there. Assumptions and questions sent to Ethan. **Lesson: apply a fix the data settles the day it's raised; list only what genuinely needs someone.** The rules are in section 6.5. `bp_identifiers_run3.sql` is optional: it only looks for anything Access holds that we haven't mapped (a SIRET, a county) |
| 4 | PHANT products on open sales orders | SOHPJ | 32 products, 82 lines | PHANT has no sales data in X3 | **5 Nov, Ethan: PHANT stays PHANT, so these stay PHANT.** 91 open SO lines are on PHANT products and will fail as in Run 2, until Marc's workaround. Left in the file (James: Ethan's fixes only). `run_transactions.py --hold-phant` holds them back instead |
| 5 | Credits on sales orders (negative lines) | SOHPJ Held back | 16 SO lines and 1 PO line on 4 Nov evening (£93k on 27 Oct) | X3 takes a credit as a credit note, not an order line | Marc: raise them as credit notes, or Finance to confirm they're open |
| 6 | Works orders | MFG Held back | 5 Nov, after the BOM and route rebuilds: **38 nothing left to make, 9 no BOM, 1 no route** (of 769 open; 721 load) | No BOM / route to make them with, or already made | The 9 and 1 have no BOM / route in Access: SDI to add them or close the orders. The 38 are finished: close them in Access |
| 7 | Shared product codes | ZSDIITM Held back; YITC Held back | 129 on 4 Nov (was 33), **22 live** (register 23); 27 costs | Two Access products clean to one X3 code | SDI: which product keeps the code. Proposal: the other takes a suffix (-B) so neither is lost |
| 8 | BOMs and routes on bought-in products | BOM Held back; ROU Held back | 11 BOM lines; 71 route lines (36 products) | X3 builds and routes manufactured products only (Ethan) | Check each: if SDI makes it, the product is FGML, not FGSL / RAWML, and the lines load |
| 9 | BOM components missing | BOM Missing components | 215 lines on 92 BOMs | Component not in the product file | Clears with item 1 (components at any depth) |
| 10 | Components vw_BOMP drops by a hard-coded list | (never extracted) | 51 components | No reason recorded | SDI / Acuity: why. The kit reads ASC_BOM_TBL, so they come back unless excluded by name |
| 11 | Alternative suppliers | ZSDIITMSUP | 3,150 | The template has no priority column | **Done in the kit (`rebuild/product_suppliers.py`):** every pair goes in, in the template's three columns, main supplier first. The PIO column was rejected by Run 3's import (Ethan, 5 Nov), so the priority is kept on a tab only |
| 12 | Accounts left out on purpose | BPC / BPS, and their orders and items | Customers: 4 intercompany, ESD01, FSC01, IBS01. Suppliers: 72 employee expense, 6 non-suppliers. 56 SO lines, 1 customer item | Not trading accounts | Finance to confirm; the SO lines and item must be dealt with if they're real |
| 13 | Dormant accounts | not migrated | (none open) | No trade for 2 years, nothing open | SDI to confirm |
| 14 | Address text that didn't fit | BPC Check new accounts | 31 lines left out, 5 blank | Over three address lines | Fold into line 3 / 2 rather than lose it, or put the extra in the address description |
| 15 | Suppliers with no address | BPS Check new accounts | 19 | Blank in Access | X3 may need one; Finance / Purchasing |
| 16 | Supplier banks | BPSC Check | 37; 44 on transfer terms not loaded | Not BACS, or details incomplete | Ethan's template is BACS only; Finance to confirm the others |
| 17 | Accounts missing from the cross-reference | the order and open-item views (inner join) | 0 once `add_new_accounts_to_xref.sql` has run; the views' check grid shows it | Inner join drops the row | Switch the views to LEFT JOIN with a Held back reason (register 4) |
| 18 | Costs at zero | YITC Check | 4 Nov evening: 1,178 (159 stocked; Access values that stock at £0 too). Was 937 (73 stocked) before the 3,384 products added on 4 Nov | No cost in Access | Loaded at 0. SDI to supply a cost for the 159 stocked at least |
| 19 | Descriptions | ZSDIITM | 100 still only the code | No other text in the file | PMA_DESC on the product extract |

---

## 19. Where everything stands – 4 Nov 2026, evening

### 19.1 The current files

**`Current_mapped_set_2026-11-04-pm`** (scratchpad) holds every mapped spreadsheet with its `;`
load file, plus `Current_set_manifest.xlsx` (rows and source per file), `RUN_SUMMARY.md` and
`WHAT_CHANGED_2026-11-04-pm.md`. The morning set (`Current_mapped_set_2026-11-04`) is kept for
the comparison.

| File | Rows | Built from | Last changed |
|---|---|---|---|
| ZSDIITM products | 19,883 | `extract_products.sql`, 4 Nov evening + `rebuild/run.py` | **5 Nov: 551 categories put back** (534 FGML → PHANT; 17 to X3's category). In `Ethan_fixes_2026-11-05` |
| YITC product costs | 19,883 | same build; 1,178 at 0 (159 stocked) | 4 Nov evening |
| ZSDIITMSUP product-suppliers | 14,746 | `product_suppliers_v4.sql`, 4 Nov 18:14 | **5 Nov: PIO column removed.** In `Ethan_fixes_2026-11-05` |
| YA004SMR / POH / SOHPJ / MFG / BICY / BISY (POH and SOHPJ re-dated 5 Nov, in `Ethan_fixes_2026-11-05`) | 8,621 / 733 / 3,712 / 721 / 814 / 2,056 | `extract_transactions.sql`, 4 Nov 18:39:59 + `scripts/run_transactions.py --stock-date 20261031` | 4 Nov evening |
| YA004BPC customers | 6,169 rows, 303 customers | 27 Oct build + address fixes (`fix_customer_addresses.py`) + VAT (`fill_customer_vat.py`, from `customer_vat_numbers.sql` 4 Nov 18:32) | 4 Nov evening |
| YA004BPC / BPCDL **without Tesco** | 4,466 / 4,466 | `exclude_customers.py TESCO` on the set above (TES100–102 and Tesco-named addresses out) | 4 Nov evening |
| **YA004BPS suppliers** | 706 (623 + 83 new) | 27 Oct build + `fix_suppliers.py` (4 Nov: FR VAT for GAL500, ICE500, BUR500; 11 postcodes; VAT read from Access via `bp_identifiers_run3.sql`, 14:55) | 4 Nov 14:58. Not rebuilt since: supplier VAT has no other source in Access (6.5) |
| YA004BPSC supplier banks | – | `bank_private/` only, never in git or e-mail | 3 Nov |
| YA004BPCDL delivery addresses | 6,169 | 27 Oct build | 27 Oct |
| YA00408BOM | 32,941 lines, 7,189 BOMs | `extract_products.sql` BOM grid (ASC_BOM_TBL, every line), 4 Nov evening + `rebuild/boms.py` | 4 Nov evening |
| ZSDIROU2 routes | 33,499 operations | `extract_routes.sql`, 5 Nov 09:55 (migration.vw_ROU, a live view over ASC_PLN_TBL) + `rebuild/routes.py` | 5 Nov, as built. 116 lines are on 15 products X3 holds as bought-in; X3 skips them (6.3). In `Ethan_fixes_2026-11-05`. The old file came from migration.LOAD_ROU, a one-off copy of vw_ROU (31,326 of 65,158 operations) |
| Tesco customer pack | – | `build_customer_pack.py` → `out_packs/Tesco_customer_pack.xlsx` | 4 Nov |

**Master data is built from 27 Oct and 4 Nov extracts, not a single one.** The customer,
supplier and delivery-address files are still the 27 Oct builds with 4 Nov fixes (BOMs rebuilt 4 Nov evening, routes 5 Nov). James, 5 Nov: they won't have changed, so they stay for Run 3. `rebuild/sql/extract_accounts.sql` is ready; its NEWC / NEWS grids list any account opened since 27 Oct. RTZ
keeps master data in X3, so Run 3 only needs those already loaded. **The go-live run rebuilds all
of them from that morning's extract (rule 1; SCRUM-166, 164, 165).**

### 19.2 What 4 Nov found and fixed

| # | Finding | What was done | Where |
|---|---|---|---|
| 1 | Transactions were first built on the 21 Oct extract | Rule 1: every extract is live on the day. The transactions were rebuilt from the 18:39 extract | 1, 17 |
| 2 | `add_new_accounts_to_xref.sql` rolled back (implicit transaction) | Explicit COMMIT and an "AFTER COMMIT 86 83 0" check; `run_transactions.py` stops on 0 accounts | 17 |
| 3 | `extract_transactions.sql` run before the commit (17:06): 0 / 0 accounts, 1,458 SO lines dropped | Rerun at 18:39; rule 1d: ask James for missing or unusable data by name | 1d |
| 4 | `build_sheets.py` read works orders from the linked 27 Oct folder | Now reads the run's own works orders; 218 added, 222 removed vs 27 Oct | 11 |
| 5 | 2,176 stock lots, 405 SO, 204 PO lines held for products X3 lacked | Product rebuild (+3,384 products); tonight 0 held for want of a product | 6.1, 18 |
| 6 | Zero-cost products were left out | Loaded at 0 and listed (1,178; 159 stocked) | 18 item 18 |
| 7 | SA / zombie parts had the code as description | Description 3, then 2; 1,653 filled, 100 left | 6.1 |
| 8 | PHANT on sold, made or stocked products | Usage test: 534 to FGML (97 sold, 437 made or stocked), 11 bought, flagged | register 11 |
| 9 | Run 2 customer rejections (XPOSCOD / XSAT) | 507 address fixes by rule; 1 left to check (BEA101) | 6.5 |
| 10 | Run 2 supplier rejections (FR VAT) | 3 FR VAT numbers restored from Access with the FR key and Luhn check; 11 postcodes | 6.5 |
| 11 | Users: "VAT numbers are in Access" | Every VAT column searched (`vat_sources_discovery.sql`). Suppliers: only SU_VAT_REG_NO (79). Customers: addresses hold more, so 24 filled; 56 of 303 have one | 6.5 |
| 12 | Tesco to be taken out of the customer files | Without-Tesco BPC / BPCDL; a Tesco-only pack too | 19.1 |
| 13 | Invoice PIN-S01A000015 asked about | X3's own document number; Access numbers are kept in the open items' document fields | 17 |
| 15 | **BOMs and routes were left as the 27 Oct build** (James: "everything had to be rebuilt") | BOMs rebuilt from tonight's ASC_BOM_TBL lines: works orders held for no BOM 95 → 9. That moved 78 to "no route" (2 → 80): their products have no route in the 27 Oct file. Routes need live data: `extract_routes.sql` asked for. **Rule: every file is rebuilt every run, master data included; a file not rebuilt is named as such, with the reason, when the set is handed over** | 1, 19.1 |
| 14 | Stock control total differs by £1.13 | Per-lot rounding in the control total; the file equals Σ qty × price | 17 |

### 19.3 Open decisions (also SCRUM-168)

| Decision | Who | Blocks |
|---|---|---|
| 22 live products hidden by a shared code: which keeps the code | SDI | 22 products' stock and orders |
| FGSL stock-managed in X3 (451 products, £1.72m stock); **7 Dec: Marc offers it, with FIF valuation** | Marc / Ethan | SMR on those products |
| PHANT group B (437 made or stocked sub-assemblies): FGML or a category of their own; group C (11 bought) | Marc / Ethan | Product categories |
| X3 accepts the 9-digit SIREN in CRN until Finance gives SIRETs | Ethan | FR suppliers |
| BAL500 tax rule (SV in Access); PLS500; FR VAT / SIRET for the rest | Finance | FR suppliers |
| 5 customer VAT numbers on "VAT check" | Finance | – (customers load without) |
| County / region field code (SAT) | Ethan | Customer addresses |
| Does X3 need NUM unique (BICY / BISY) | Ethan | Open items |
| Do reimports update or skip existing records | Marc | Every rerun |
| Take Tesco out of the transaction files too | James | SOHPJ, BICY |
| TES102 open items (£13.9k) need the account in X3 | Finance / Marc | BICY |
| 17 credit lines (16 SO, 1 PO): credit notes or not open | Marc / Finance | SOHPJ, POH |
| 38 finished works orders still open in Access | SDI | MFG |
| **The PHANT workaround**: how sold, stocked or made sub-assemblies (534) are held in X3 | Marc | 91 SO lines on PHANT products; stock and works orders on them |
| 15 products X3 holds as bought-in that Access now routes: made by SDI, so FGML? | SDI / Marc | 116 route lines |
| **Re-dated orders: still open?** 85 PO lines (16 from 2023–24) and 2,680 SO lines (799 from 2025) loaded with required date 6 Nov 2026 | SDI (Purchasing / Sales) | Close the finished ones in Access before go-live |
| Required date for the reload: 6 Nov 2026 now. It must be after Ethan's load date | Ethan / James | POH, SOHPJ |
| 623 products with only the code as description | SDI | – |
| 9 works orders with no BOM and 1 with no route in Access | SDI | MFG |

### 19.4 Still to do

- BOMs (`rebuild/boms.py`) and routes (`rebuild/routes.py`, `work_centres.csv`) are in the kit and run from `run.py`. MFG now loads 721 of 769: 38 finished, 9 with no BOM in Access, 1 with no route in Access.
- Customer and supplier builders over every account, from `extract_accounts.sql` (SCRUM-166), before the go-live run.
- SCRUM-165 / 166: routes, customers, suppliers, banks and delivery addresses into the kit, so
  the go-live run rebuilds everything from one live extract.
- SCRUM-160: the automatic e-mail after each rebuild. `RUN_SUMMARY.md` and `WHAT_CHANGED.md` are
  its content.
- E-mail drafts to Ethan (assumptions and questions, the Run 2 fixes) were written on 4 Nov. Send
  them bcc, per Claire Newall's rule, with no supplier names on CC.
- Reconcile the Run 3 load with Jim against the control totals in section 17.

### 19.5 Ethan, 5 Nov 09:13: Run 3 product, SO and PO imports gave thousands of errors

Ethan loaded the remaining product master data, then the sales and purchase orders, on 4 Nov.
He's going through the logs, and will RTZ SDIMIG once the fixes are in. Likely causes, checked
against the files (ask for the logs; don't wait):
- **The product file is complete (rule 1b):** 19,883 products, 16,499 already in X3 from Run 2. A
  create-only import fails every existing one. Ask whether the import can update. If not, send
  the 3,384 new products as a second file next to the complete one.
- **512 existing products change category** (495 PHANT → FGML, 14 FGSL → FGML, 3 others). X3 may
  refuse a category change on an existing product.
- **Knock-on:** 400 of 3,712 SO lines, 179 of 733 PO lines and 2,082 of 8,621 stock lots are on
  the new products.
- Find out which file versions he loaded. The evening set (`Current_mapped_set_2026-11-04-pm`)
  replaces the earlier ones.

Reply drafted 5 Nov (`Email_reply_to_Ethan_2026-11-05.md`, scratchpad). It asks for the logs,
whether the import can update, how to change categories, and which files were loaded.

### 19.6 Routes rebuilt from live data (5 Nov)

`extract_routes.sql` (09:55) showed that migration.vw_ROU is a live view over ASC_PLN_TBL
(65,158 operations). The old route file came from migration.LOAD_ROU, a one-off copy of it.
`rebuild/routes.py` rebuilds the routes from vw_ROU. The rules are the old file's, read back
from LOAD_ROU, and reproduce all 31,253 matched lines:
- work centres map through `rebuild/work_centres.csv` (37 Access work centres, each to one X3
  work centre);
- run time per unit is run time / per quantity;
- operations are numbered 5, 10, 15 by route, operation and sub-operation.

Results: 33,499 operations on 7,094 products. Works orders now load 721 of 769.

### 19.7 Ethan's Run 3 findings (5 Nov 12:29) and the fixes

| File | Ethan | Fix (only this; James, 5 Nov) |
|---|---|---|
| ZSDIITM | Products changed PHANT → FGML were rejected: PHANT stays PHANT. Marc to find another way | 551 categories put back: 534 FGML → PHANT, and 17 products already in X3 take X3's category. `products.py` now defaults to `--phant access`, and a product in `--loaded` (the Run 2 V1.3 file) keeps X3's category, listed on Check |
| ZSDIITMSUP | The added PIO column caused the errors | Column D removed; the priority is kept on a "Supplier priority" tab. Pairs unchanged (14,746) |
| YA004POH | Expected receipt dates in the past (2023) fail: the date must be in the future. Open, or remove? | 85 lines re-dated to 6 Nov 2026 (12 from 2023, 4 from 2024, 69 from 2026), listed on "Re-dated" for SDI to confirm or close in Access |
| YA004SOHPJ | DEMDLVDAT in the past (2025) fails | 2,680 of 3,712 lines re-dated to 6 Nov 2026 (799 from 2025), listed on "Re-dated" |

The date is `run_transactions.py --required-date` (default tomorrow). It must be after the load
date, so rebuild on the day if Ethan loads later. Holding lines on PHANT products is
`--hold-phant`, off by default: James wanted Ethan's fixes only.
Sent with the four: the route file from 5 Nov 09:55 as built (33,499). 116 lines are on 15 products X3 holds as bought-in; X3 skips them (James). Ethan didn't raise this.

All five, with load files: `Ethan_fixes_2026-11-05` (scratchpad). E-mail: `Email_to_Ethan_fixes_2026-11-05.md`.

### 19.8 Order dates regenerated for a later reload (11 Nov)

6 Nov had passed before the reload, so YA004POH and YA004SOHPJ were regenerated from the 4 Nov
extract with `--required-date 20261130`. Every required date before 30 Nov 2026 is now 30 Nov,
so the files load on any day up to 29 Nov:
- POH: 517 of 733 lines (85 from before 6 Nov, 286 from 6–11 Nov, 146 from 12–29 Nov);
- SOHPJ: 3,128 of 3,712 lines (2,680, 201 and 247 in the same bands).

Nothing else changed, checked cell by cell against the extract build. Each file's "Re-dated" tab
keeps the original date. The 6 Nov versions are in `Ethan_fixes_2026-11-05/superseded_6Nov`.

### 19.9 Run 4 (11 Nov): Ethan's results and the fixes

**Loaded with 0 errors:** ZSDIITM, YA00408BOM, ZSDIROU2, YITC, YA004MFG.
**Errors from master data only (no change needed):** BICY, BISY, SMR, BPCDL, ZSDIITMSUP.

**Ledger reconciliation:**
- **Customers:** X3 £6,853,365.26 equals Access net, less the 6 customers not in X3 (MAR101, TEC105, UNI103; TEC100, PER101 and DRE100 hold no items). Ties to the penny.
- **Suppliers:** X3 £5,588,058.58 ties once these are accounted for:
  - the 11 suppliers not in X3 (SOG500, ECO500 and BAL500 hold items);
  - the CAP500 "SAVINGS" journal of £22,500, which the file adds but X3 deducts (a £45,000 swing; Jim to confirm its direction);
  - BRW500 invoice 1209156, £1,772.40, dated 2 Nov 2026, which isn't in X3 (Ethan to check).

  "Net" means invoices less credits and receipts / payments; journals as above.

**Fixes, now rules in `scripts/run_transactions.py` (`x3_rules`):**
- **Sales orders:** order date ≤ ship date ≤ required delivery date (Ethan). A ship date before the order date becomes the order date (548 lines); one after the delivery date becomes it (7). 558 SHIDAT changes in all, counting lines whose order date moved.
- **Order dates before 2024** are outside X3's calendar (`--order-floor 20240101`). They become 01/01/2026 (`--order-to`): 17 PO lines (8 Access POs) and 385 SO lines (115 order references). Ethan prefers closing them in Access. Lists for Purchasing and Customer Service are in `deliver/Run4_actions_for_SDI.xlsx`. If they're closed, the next extract drops them.
- Required dates still move to 30 Nov (19.8). Every move is listed on "Re-dated".

**Still open:**
- **Customers:** XPOSCOD on TEC100, TEC105, UNI103, PER101; XSAT on DRE100, MAR101, PER101, TEC105. Acuity investigating with us. 14 countries appear only on these customers (PT, CA, SG, MY, TH, BR, PY, MC, MT, CY, IN, RO, TR, BM), which points at X3's country set-up (postcode format / mandatory region).
- **Suppliers:** 11 with blank VAT / company number (10 FR, 1 ES). Finance to supply. GAL500, ICE500 and BUR500 have their FR VAT; they need the SIRET.

### 19.10 SDI actions from Run 4 – due Friday 13 November

Sent to all three teams in one e-mail on 11 Nov (one attachment per team, from `deliver/`):

| Team | People | Attachment | Action | Then (migration) |
|---|---|---|---|---|
| Purchasing | Sam, Simon Foister | `Purchasing_2023_POs_to_review.xlsx` – 8 POs dated 2023 (17 lines, ≈£20k; Access PO numbers) | Close each PO that isn't open in Access; mark "Y" + note if still open | Next extract drops closed POs. Any still open keep the 01/01/2026 order date (`--order-floor`) |
| Customer Service | Selina Kuddus, Debbie Freeth | `CustomerService_2023_SOs_to_review.xlsx` – 115 order refs dated 2023 (385 lines, ≈£216k) | Same: close in Access, or "Y" + note | Same. Our step, not Ethan's (same calendar issue as the POs) |
| Finance | Ewa, Farhana Khan | `Finance_Suppliers_VAT_SIRET.xlsx` – 11 suppliers (10 FR, 1 ES) with two yellow fill-in columns | VAT number and SIRET / CIF; PLS500 has a GB number on a Spanish supplier; BAL500 tax treatment | Put the numbers into YA004BPS (`fix_suppliers.py`) and send to Ethan for the supplier reload |
| Finance (question) | – | in the e-mail | CAP500 journal "SAVINGS" £22,500 (12 Oct): owed by SDI or to SDI? | Fixes the BISY reconciliation (also asked of Jim) |

**Also open with Acuity:** BRW500 invoice 1209156 (£1,772.40) not in X3 (Ethan); the six customers' XPOSCOD / XSAT errors (joint session); CAP500 direction (Jim).
**Reconciliation figures to repeat after the next load:** customers £6,853,365.26; suppliers £5,588,058.58 (with the items above).

---

## 20. The programme beyond the migration (integrations, reports, spreadsheets, UAT) – 10–11 Nov

Not data migration, but tracked here so nothing is forgotten. Everything is in Jira under the SageX3 epic **SCRUM-40** and in the **programme register**: `deliver/SDI_SageX3_Programme_Register.xlsx` and `.html` (scratchpad). Both are built from `register/register_data.py`, so update that file and rerun `build_xlsx.py` / `build_html.py` to refresh them.

| Area | Jira | What | Source |
|---|---|---|---|
| Opportunity → live project | SCRUM-208, 214–219 | Briefing creates an X3 opportunity; a win creates the project financial dimension (bespoke), written back; PDF attachment under SaaS is the big unknown | Marc's CRM minutes, 12 Oct |
| Estimating port | SCRUM-209 | Estimating prices from X3 data (codes, costs, suppliers, work-centre rates) | James |
| Estimating import | SCRUM-210, 242–244 | Dave Wright's IMPORT sheet: yellow cells (drawing / rev, BOM, wire, sheet, labour) → X3 product, BOM, route. Work centres match our map on all 30; OVEN unmapped, SALV to confirm. Test part "IMPORT" in X3 | Dave Wright, 23 Oct; James → Marc / Sergio, 28 Oct |
| Works orders auto-created | SCRUM-211 | Confirmed order → works orders with BOM and route, job cards | James |
| Live Orders | SCRUM-241, 245–249 | Production / warehouse schedule ("we can't function without it"): live WOs, material status, work-centre hours per week, WO suggestions flagging no BOM / route, exploded BOM with availability. "MCS" column to confirm | Dave Wright, 27 Oct; Rachael Smith |
| Reports | SCRUM-212, 220–240 | 21 Access reports registered: 11 likely X3 standard, 8 need definition, 2 done by Jim (Tungsten EDI, YINVLIST) | Simon Foister, Debbie Freeth, Selina Kuddus, Farhana Khan, 13–20 Oct |
| Spreadsheets | SCRUM-213, 252 | Working sheets read from / write to X3; self-refreshing Excel for AMs / PMs | James; Selina |
| Customer Service UAT | SCRUM-250, 251–260 | Report list from Marc; AM / PM reports; project-code training; back-to-back training; "&" in codes (migration already drops it – keep Sage's block); global allocation; pro forma; dashboards; real data / history; documented processes | Selina Kuddus |

**Sent / delivered:**
- E-mail to Acuity (Marc, Jim, Sergio) on 11 Nov: every integration, report and spreadsheet need, numbered, asking for an owner and a date for each.
- `deliver/charlotte/SDI_Data_Migration_File_Guide.html` and 14 sample screenshots: what each migrated file represents and every column explained. Rebuild with `register/build_guide.py`.
- `SDI_SageX3_Status_Report_2026-11-10.html` (status report).

**Still missing:**
- Replies from Sales, Estimating, Design and the rest of Finance to the 7 Oct request for reports / spreadsheets.
- Possibly Selina's earlier list (19 Oct: "on the list I sent through").

### 19.11 BISY document numbers and lines (Ethan / Jim, 11 Nov 16:24)

**Ethan's two points:**
1. **Blank Access document number.** Where Access has no document number, the build put the supplier's reference
   in Document (B), so B = Source Document (N). Document should be the Access number (starts with 5).
   Confirm they really are blank in Access; give Claire a handful to explain, or to find the real numbers.
   Then decide how to treat them. **SDI to action (Claire).**
2. **Suffixes.** -2, -3 aren't needed. Rows of the same invoice should be Line 1, 2, 3 (column R)
   under the same Document. Otherwise X3 can't be reconciled to Access (5028370 has 6 lines in Access). Only Access
   numbers, none of our own. **Ours to fix.**

**Done (11 Nov):**
- `scripts/build_bicy_bisy.py` now numbers the lines (`LINES=1`, the default, so every future run does it).
  `ONLY=YA004BISY` rebuilds just that file.
- Rebuilt from the 4 Nov evening run, as before:
  ```
  MIG_BASE=<scratch>/runs/2026-11-04-pm/work SRC_DIR=<scratch>/runs/2026-11-04-pm/work/out_mapped \
  OUT_DIR=<scratch>/Ethan_fixes_2026-11-11_BISY ONLY=YA004BISY python3 scripts/build_bicy_bisy.py
  ```
- Results: 2,056 rows; 1,641 documents; 193 documents with more than one line (415 rows moved to lines 2+);
  259 rows with no Access number left as they were. The line total is unchanged (£7,295,217.75, all
  2,056 rows). Every other cell is the same, as the read-back checks show. The file is in `Ethan_fixes_2026-11-11_BISY/`
  (xlsx + `;` txt, with a "Lines" tab).
- `deliver/Finance_BISY_blank_Access_document_numbers.xlsx` for Claire: 259 items, £1.33m;
  tabs Read me, Examples (8, the largest per supplier), All items (yellow fill-in column), By
  supplier. The biggest suppliers: WHT500 28, OPT500 20, FED503 18. The sheet names suppliers, so
  it stays inside SDI.
- `rebuild/sql/check_bisy_document_numbers.sql` (read-only, one short SELECT, 12 Nov: cut down from a two-query `SELECT *` version) for James: about 259 rows, nine columns, should come back.

**Asked of Ethan / Jim:**
- **Lost header detail.** On a multi-line document X3 keeps line 1's supplier ref, source date and due date.
  Should each line's supplier ref go in the line comment (column W)? Or should a document split where due
  dates differ?
- **Header amount.** We assumed it is the document total on every line. Is that right?

**Open:** Claire's answer on the 259; then James to run the SQL above, then a decision with Jim on their numbers.

### 19.12 What the BISY "document number" really is (12 Nov – James ran the check SQL)

**Result** (`check_bisy_document_numbers.sql` on live data, 12 Nov) for the open items with no 5xxxxxx number:
- PT_HEADER_REF2 is NULL on every row and PT_ORDER_NUMBER is blank.
- PT_HEADER_REF holds the supplier's own invoice reference, or text like "DD", "FP", "BACS", "SO", "FF", "PO 5027482 DEP", "DEPOSIT", "CORRECTION" or "SAVINGS".
- Every row has its own PT_PRIMARY (a transaction number, e.g. 58807–70522).

**What that proves.** The view's Source Document is `COALESCE(PT_HEADER_REF2, PT_ORDER_NUMBER, PT_HEADER_REF)`. REF2 is NULL, so the 5xxxxxx number in BISY column B is **PT_ORDER_NUMBER, the Access purchase order number**. The deposits read "PO 5029719 DEP", and Access PO numbers are 50xxxxx. It is not an invoice document number. So:
- **Ethan's issue 2 rests on a wrong premise.** Rows sharing 5028370 are 6 separate DIR500 supplier invoices (refs 173789 … 174454, 6 Aug – 21 Sep, two due dates) against **one PO**. They aren't 6 lines of one invoice. Merging them into one X3 document loses five supplier refs and their due dates, and breaks matching payments to supplier invoices. The lines build is therefore **off by default** (`LINES=1` to turn it on). The file in `Ethan_fixes_2026-11-11_BISY` should not be loaded; tell Ethan.
- **Issue 1 isn't missing data.** The 259 are items not raised against a PO:
  - overhead invoices keyed straight to the ledger (FUK01, WOS01, OPT01, HAR07, WCL02 …);
  - payments on account (DD, FP, BACS, SO, FF);
  - deposits against POs (XIG01, EDC02, EGT01, XYS01, YGE01);
  - two credits, a correction, and the CAP500 (COT02) "SAVINGS" ADR journal.
  Claire need only confirm. There is no document number to find.
- **Access's real unique key is PT_PRIMARY.** Every open item has one. It isn't in the extract yet.
- **Lead on the missing BRW500 invoice 1209156 (£1,772.40):** it's one of the 259 (BJL01, PT_PRIMARY 70265, dated 2 Nov). Document = supplier ref. Check whether X3 rejected it as a duplicate document number.

**Options for Ethan and Jim (SDI's recommendation is (a)):**
- (a) Document = PT_PRIMARY: unique, in Access, never made up. Source Document = supplier ref; PO number in a comment.
- (b) Document = supplier invoice ref (the Run 2 layout): not unique across suppliers.
- (c) Document = PO number with lines: Ethan's ask, but it loses data as above.

Adding PT_PRIMARY needs one column added to the BISX extract, `extract_transactions.sql` / `vw_BISX_V2`. Do it only once (a) is agreed.

**Lesson:** before restructuring on someone's description of a field ("the Access document number"), check what the field actually is in Access. Find the column it comes from and look at a sample.

**12 Nov, which BISY is current.** The BISY in X3 is the Run 4 file, from the 4 Nov evening build:
`Current_mapped_set_2026-11-04-pm/YA004BISY_guide_MAPPED.xlsx` + `.txt`. It has 2,056 rows and the -2 / -3 suffixes, and it **stays in X3 as it is**. It was re-sent to Ethan on 12 Nov for reference.

Ethan was told to disregard **both** files sent on 11 Nov with the lines: `YA004BISY_guide_MAPPED.xlsx` and `.txt`, now in `superseded_12Nov_BISY_lines_DO_NOT_LOAD`. The next BISY will be built with PT_PRIMARY as the Document once Ethan and Jim agree option (a).

**12 Nov: does the Run 4 BISY need changing? Yes, for the next run, but only once the document number is agreed.**
- Both of Ethan's points apply to the Run 4 file:
  - **Document (B) is the PO number**, with -2, -3 suffixes on 422 rows.
  - **259 rows have B = N** (the supplier ref, because there's no PO).
  - These can't be fixed by editing the file, because the answer depends on which document number is agreed.
- **If (a) is agreed (PT_PRIMARY):** both points go away together. Every row has its own Access number, so there are no suffixes and no stand-in references.
- **The steps, in order:**
  1. Add PT_PRIMARY to the BISX output of `extract_transactions.sql`, plus the live `migration.vw_BISX_V2` on the server (that view differs from `sql/views_v2.sql` in the repo; check it first).
  2. James re-runs the extract on the day (rule 1, live data).
  3. Change `build_bicy_bisy.py`: B = PT_PRIMARY, N = supplier ref, PO number in a comment, no suffixes.
  4. The read-back checks that B is unique, that no B equals N, and that the totals are unchanged.
- **Until then:** nothing is re-sent; X3 keeps the Run 4 file.
- **BICY is not affected.**
- **If Ethan and Jim choose differently:** (b) supplier ref still needs suffixes where it repeats; (c) loses data as described in 19.12.

**12 Nov: Run 4 BISY rebuilt to prove it is the right file.**
- Rebuilt from the 4 Nov evening run (`ONLY=YA004BISY`, lines off) into `repro_BISY_12Nov/`.
- The txt is byte-for-byte the file loaded in Run 4, and every cell on every tab of the xlsx is identical.
- Copied to `deliver/BISY_Run4/YA004BISY_guide_MAPPED_Run4_as_loaded.*`.

How to tell the two files apart:

| | Run 4 (correct) | 11 Nov lines version (withdrawn) |
|---|---|---|
| Tabs | Mapping, Notes, Data with Headings, Guide | the same + **Lines** |
| Line (column R) | 1 on every row | up to 18 (415 rows not 1) |
| Size, xlsx / txt | 277,346 / 352,566 bytes | 312,005 / 353,016 bytes |
| MD5, xlsx | 134843c4d2bfdd00d377cdf34edb6fce | 271dbf3400b4e251f10592c4b6b327cc |
| MD5, txt | a5eb08a22aa2f99838b57ad738bbb299 | 83336853c8de59cd193b972355ec2737 |

Both have 2,056 rows and GBP £6,813,472.18.

### 19.13 Ethan, 12 Nov 09:39 and 09:50: document number agreed; BRW500 dates; customer accounting codes; aged-report sign-off

**1. BISY document number – agreed.**
- Ethan: the repeated numbers were his mistake. Every Document must be unique, Line is always 1, and X3 accepts a row as long as no Document is missing.
- Agreed layout: B = Access transaction number, N = supplier's reference (as now), Comments = PO number (blank if none). "That works for X3 and for reconciling against Access."
- **Done:**
  - `sql/views_v2.sql`, `vw_BISX_V2`:
    - `Document = CAST(PT_PRIMARY AS varchar(20))`;
    - `SourceDocument = PT_HEADER_REF` (PT_HEADER_REF2, then PT_PRIMARY, if blank);
    - `Comments2 = PT_ORDER_NUMBER`.
    - The `ref_seq` in its CTE is now unused.
  - `scripts/build_bicy_bisy.py`:
    - BISY is no longer swapped (`SWAP_BISY=1` brings back the old swap, for the 4 Nov extract only).
    - New checks: every Document is all digits and unique, none equals N, and Line = 1.
    - On an old extract the build stops: "a Document is not an Access transaction number".
- **Tests (12 Nov):**
  - The 4 Nov extract with `SWAP_BISY=1` still reproduces the Run 4 BISY byte for byte.
  - BICY is unchanged, byte for byte.
  - Simulated new-view data builds cleanly, e.g. `MINV;60001;SIG500;…;0000013372;Purchase Overhead;5029976;;1;…`.
- **Needs the next live run:** James runs `sql/views_v2.sql` (now changes our own view only), then `rebuild/sql/extract_transactions.sql`.
- **BICY** still uses the order number with suffixes (170) and fills blanks (20). Ethan's "every number unique, none of our own" points the same way: BICY could use ST_PRIMARY. **Raised with Ethan, not changed.**

**2. BRW500 1209156 failed on dates, not the document number.** Source date (J) must not be after the accounting date (F). The invoice is dated 02/11/2026 and F was 31/10/2026.
- In the Run 4 files:
  - BISY: 1 item (this one) is dated after F;
  - BICY: **59 items (£763,936.91) are dated 2–4 Nov**, because the extract was taken on 4 Nov with F fixed at 31/10. Ethan reported no date errors on BICY; asked him to check.
- **Cause:** the accounting date (31/10, hard-coded as `'20261031'` in the views and `ACCOUNTING_DATE` in `populate_guides.py`) is earlier than the extract date (4 Nov).
- **DECIDED (James, 12 Nov): accounting date = the extract date.** It's the go-live rule (31 Dec / 31 Dec) and nothing is lost.
  Aged reports are compared as at that day. **Done, see 19.14.**

**3. Customer accounting code (ACCCOD), YA004BPC.**
- All 303 customers were loaded STD, so every customer debit posted to one control account. There should be three:
  - STD = Unassigned;
  - EU = Assigned EUR;
  - ID = Assigned (taken to mean the invoice discounting facility; to confirm).
- **Action: James and Claire.**
  - `deliver/Finance_Customer_Accounting_Codes.xlsx`: 303 customers, the 83 with open items first, largest balance first, with a STD/EU/ID drop-down (blank = STD). There are 21 EUR customers.
  - Once it's back, the codes go into `YA004BPC` (column Q, ACCCOD) and Ethan reloads customers before BICY.
- Confidential (names and balances), so it stays inside SDI.

**4. Aged debtors / creditors sign-off.**
- Ethan sent the X3 trial balance after the SL/PL load, plus the Aged Debtors and Aged Creditors reports from X3. The relevant person must sign them off against the same reports from Access "as at 31/10".
- **Watch:** X3 holds the open items as extracted on **4 Nov 18:39**, not as at 31/10. Run the Access reports as at the same moment, or reconcile on the extract's control totals:
  - customers £8,506,050.44 gross, 814 items;
  - suppliers £6,813,472.18 gross, 2,056 items;
  - net basis as in 19.9.
  Otherwise payments and invoices from 1–4 Nov show as differences.
- Action: James forwards it to Claire (Finance) with Ethan's reports.

**Next:** Ethan wants a new import run of every file we have, once these changes are made. Order:
1. ACCCOD back from Claire.
2. The accounting-date decision.
3. Re-run views and extracts on the day.
4. Full rebuild.

Every file, every run (rule 1e).

**Lesson:** a fixed accounting date in a view goes stale the moment the extract is taken on a later day. Every date set in the build must follow the run date.

### 19.14 Accounting date = extract date (James, 12 Nov) – built and proved

**Code:**
- `scripts/run_transactions.py`:
  - new `--accounting-date`. The default is the extract's own "as at" line (CHECK grid), e.g. 2026-11-04 18:39:59 → 20261104. Go-live gives 20261231 by itself.
  - The value is written into RUN_SUMMARY and passed to the chain as `ACCOUNTING_DATE`.
  - The run stops if the extract has no "as at" line.
- `scripts/populate_guides.py`:
  - BICX / BISX column F = `ACCOUNTING_DATE`.
  - The build **stops** if any item's Source Date (BICX index 8, BISX index 9; BISX has CURLED before it) is after it. That's the BRW500 failure, now caught before Ethan sees it.
  - The SOH rule "ship / delivery date before 2025 → 31/10" keeps its own constant, `SOH_OLD_DATE_TO = 20261031`, so only the ledgers change, as James asked. A first test moved 1,305 SOHPJ ship dates; that was caught and fixed.
- **Bug fixed on the way:** `x3_rules` (11 Nov) crashed on SMR / MFG rows (`IndexError`, r[11]). It had only ever been run on POH / SOHPJ, so the next full run would have failed. Fixed: the "who" columns are only read for POH.

**Proof:** a full `run_transactions.py` run on the 4 Nov extract (`runs/test-accdate`), compared with the Run 4 files:
- **BICY 814 / BISY 2,056:** only column F differs (20261031 → 20261104).
- **POH, SOHPJ, SMR, MFG:** identical.

**Trap found in the test – pass the run's own inputs, never the defaults.** The defaults point at old sets:
- `--bins` must be the run's `extract/bins.txt`. The default `bins/out.txt` moved 97 stock lots to A001.
- `--bom` must be the current BOM set, the 7,189 BOMs in `Current_mapped_set_2026-11-04-pm`. `runs/2026-11-04-pm/out` has 7,174, and 8 works orders were held back as "no BOM".
- `--routes`: the current routes file (`Ethan_fixes_2026-11-05/ZSDIROU2_routes_MAPPED.xlsx`).

Command used:
```
SWAP_BISY=1 python3 scripts/run_transactions.py <scratch>/runs/test-accdate --stock-date 20261031 \
  --required-date 20261130 --bins <run>/extract/bins.txt \
  --bom <scratch>/Current_mapped_set_2026-11-04-pm/YA00408BOM_boms_MAPPED.xlsx \
  --routes <scratch>/Ethan_fixes_2026-11-05/ZSDIROU2_routes_MAPPED.xlsx
```
`SWAP_BISY=1` was only because it was the old extract. **Next live run: no SWAP_BISY.** BOMs and routes are rebuilt by `rebuild/run.py` first, and their outputs are passed here (rule 1e).

### 20.1 Rebate rolling report (12 Nov) – recreate from Access SupplyChain, then in X3

James sent `Rebate_rolling.pdf` (November 2026 copy) and asked for it to be recreated from Access. The register has it as **REP-22**, with no Jira issue yet.

**What the report is (read from the PDF):**
- One row per customer order line for the Morrisons goalpost / branded-bay parts. Columns: customer code and name, part code, description, Price per, then a value in the month it falls in. The months are a rolling 12, December to November.
- Parts: the `10932-00-GA1 <brand>` variants (HAR, M&M, HVL, KEN, B/B, BEL, CAD, TOB, BRU, NES, ROW, GOU, VOL, SH, TET, QW, COM, HEI), `HHA-INSTALL M&M`, `LRS01-RIBENA`, `LRS01-LUCOZADE` and `WMM01-GOALPOST`. The customers are brand owners (HHA01, HVL01, JDE01, LRS01, MUL01, NES03, NTL01, PFG01, TCP01, TOH01, UUL01, DPP01) plus Morrisons, WMM01.
- **Value = quantity × Price per.** E.g. 19,080 = 72 × £265.00, and 32,771 = 172 × £190.53. A credit shows as a negative (HHA-INSTALL, -9,720).
- Monthly totals, then **a rebate of 6% of each month's total**: 90,472.95 → 5,428.38; 231,854.20 → 13,911.25; 52,750.00 → 3,165.00; 174,134.16 → 10,448.05.
- Grand total £549,211.31 and rebate total £32,952.68 (6%).
- Some lines show no value in any month. These are probably ordered but not yet invoiced or delivered in the window: to confirm.

**Unknowns, to settle before building:**
1. Which date puts a line in a month: invoice, delivery or order date?
2. How the parts are selected: a list, a code pattern, a flag, or Morrisons as the end customer.
3. Who the 6% is paid to, and whether it's always 6%.

**Asked of James (rule 1d):**
- (a) In the Access SupplyChain front end, open the report in Design view → Property Sheet → Record Source. Copy the query, or the query name, and its SQL view. That's the exact definition.
- (b) Run `sql/rebate_discovery.sql` (read-only, two short queries). It finds anything named "rebate" in SDILive, and shows every column of up to 60 order lines for these parts. Save the results as `rebate_discovery.txt`.

**Then:**
1. Write `sql/rebate_rolling.sql`, read-only, with the rolling window from the run date.
2. Build an SDI-branded workbook with the same layout, monthly totals and the 6% row.
3. Prove it against this PDF: the same lines, the month totals, £549,211.31 and £32,952.68.

The X3 version goes to Acuity with the reports list (SCRUM-212).

### 20.2 Rebate rolling report – built as a repeatable sample (12 Nov) – REP-22, Jira **SCRUM-275** (under SCRUM-212)

**James's decisions (12 Nov):**
- **Dates:** carry all three (invoice, delivery, order). Months go by invoice date by default; `--basis delivery|order` switches.
- **Selection:** by part code only, any customer – the 22 codes on the November report.
- **Empty lines:** explained as an assumption in the covering e-mail.

**Discovery results (12 Nov, `sql/rebate_discovery.sql`):**
- Rebate fields exist:
  - `UDEF_INVOICED_SALES` (view) "Rebate Val";
  - `vw_SalesLedgerDetailed` / `vw_SalesLedgerFull` "Rebate Value";
  - `UDEF_Customer_DSR_DATA` / `UDEF_DSR_DETAIL` "Rebate %";
  - supplier side: `SUP_REBATE`, `SUP_REBATE_TURNOVER` on `SUP_TBL`, `ASC_SUP_TBL`, `ASC_PL_ACCOUNTS`.
- `ASC_COR_TBL` sample: order lines for many more `10932-00-GA*` variants than the report shows (PEP, DOV, CCE, REG, SB, MOR, PRI, KK, CGA …). So the report uses a **fixed part list**, not a pattern.

**What the Access report is (proved against the PDF):**
- One row per **invoiced** line, not per order line. WMM01 HEI's order for 200 shows as 125 + 75. HHA-INSTALL has a credit of -72.
- Value = quantity × price per, to the penny.
- Rebate = 6% of each month's total, rounded per month; the rebate total is the sum of the twelve.
- Lines with no value are invoices from the month before the window (November 2025: DPP01 HAR, MUL01 x9, NES03 GOU, NTL01 VOL, TOH01 x3). They're listed but not counted.

**Built (repo `sagex3/reports/rebate/`):**
- `rebate_parts.csv`: the 22 part codes. Change the list here; no code change needed.
- `build_rebate_report.py <lines.csv|.txt> <out> [--end YYYY-MM] [--rate 0.06] [--basis invoice] [--sample]` writes `SDI_Rebate_Rolling_<YYYY-MM>.html` and `.xlsx`.
  - **HTML:** KPI tiles; a sales-by-month chart with hover; month and customer tables; the full report matrix (credits in red, out-of-period lines grey); how it's built; assumptions.
  - **Excel:**
    - Summary: tiles, chart, month and customer tables, and **one rebate-rate cell (named `RebateRate`) that every rebate follows**.
    - Rebate report: the PDF layout with live formulas, totals and a rebate row; frozen panes, filter, print setup.
    - Lines: every date and the invoice number.
    - By part.
    - Notes & assumptions.
- `rebate_source_check.sql` (read-only): the definition and five rows of `UDEF_INVOICED_SALES`, so `rebate_rolling.sql` can read it. **James to run it.**

**Sample (scratchpad `rebate/`, not in git – it names customers):**
- `sample_lines_from_Nov2026_pdf.csv`: 39 lines rebuilt from the PDF, quantity = value ÷ price.
- `out/SDI_Rebate_Rolling_2026-11_SAMPLE.html` and `.xlsx`.
- **Proof:**
  - total £549,211.31 and rebate £32,952.68;
  - every month: Dec 90,472.95, Jul 231,854.20, Aug 52,750.00, Sep 174,134.16;
  - the same again in Excel after a LibreOffice recalculation of the formulas.
  - Checked at desktop and phone width with no sideways page scroll.

**Assumptions sent to Finance:**
1. The rebate is on invoiced value.
2. It's 6% on every part and customer, paid to Morrisons.
3. Lines invoiced before the window are listed but not counted.
4. The part list is complete.

**Next steps:**
1. `rebate_source_check.txt` from James.
2. Write `rebate_rolling.sql` (read-only, from the run date back 13 months, the 22 parts) into the builder's columns.
3. Prove it against the PDF.
4. Schedule or document the monthly run.
5. Then the X3 version with Acuity.

**Lesson:** when recreating a report, rebuild the sample from the reference copy and prove the totals to the penny **before** wiring the live feed. The layout and the arithmetic are then settled separately from the data source.

**12 Nov, later – Access's invoiced-sales view (James ran `rebate_source_check.sql`).** `dbo.UDEF_INVOICED_SALES`:
- **Joins:**
  - `TBI_TBL` (invoice lines: TBI_OUR order, TBI_SUB, TBI_CUS, TBI_PART_ONLY / REV, TBI_QTY, TBI_INVOICE_NO, TBI_INVOICE_DATE);
  - to `COR_TBL` on part + rev + order + sub (COR_PRICE_PER, COR_QTY_ORDERED / DELIVERED, COR_CUSTOMER_DUE, COR_PROJECT);
  - to `SL_ACCOUNTS2` on CUCODE2 = TBI_CUS (collation LATIN1_GENERAL_BIN).
- **Values:**
  - Inv Value = COR_PRICE_PER × TBI_QTY;
  - **Rebate Val = Inv Value × CU_USRNUM1 / 100**, so Access holds a **per-customer rebate %** on the customer account (TIE02E: 3%);
  - Value = Inv Value − Rebate Val.
- Dates come out as text dd/mm/yyyy.
- **Consequences:**
  1. The report is built on **invoice lines**. Two identical TBI rows (TIE-1455/1M, 25 + 25 of 50) are two real part-invoices of one order line, not a duplicate.
  2. The Morrisons report's flat 6% is **not** the per-customer % in Access. Assumption 2 now asks Finance to confirm it is a separate Morrisons agreement.
  3. There's no delivery date on the invoice line. The order line's customer due date (COR_CUSTOMER_DUE) is carried instead, so `--basis` is now `invoice|due|order`.
- **Built:**
  - `sagex3/reports/rebate/rebate_rolling.sql` (read-only):
    - the view's joins, on real dates;
    - from the first of the month 12 months back, so 13 months: the Access report also lists the month before the window;
    - the 22 parts;
    - customer name from SL_ACCOUNTS.CUNAME, description from PMA_TBL.PMA_DESC_1 (OUTER APPLY TOP 1, so it never duplicates a line);
    - plus project_no and customer_rebate_pct.
    - Output: tab-delimited with headers → `build_rebate_report.py`.
  - Builder: due date, project and the Access customer rebate % are on the Lines tab.
  - **Tests:**
    - a feed in the SQL's exact layout gives £549,211.31 / £32,952.68;
    - `--basis order` on the sample gives 0, correct because the sample has no order dates.
- **Next:** James runs `rebate_rolling.sql` (save as `rebate_lines.txt`), then I build the live report and compare it with the November PDF line by line.

**12 Nov, evening – live run proved against Claire's November report.**
- James ran `rebate_rolling.sql`: **37 invoice lines**. Saved in the scratchpad at `rebate/live/rebate_lines.txt`; the paste had no header row, so one was added.
- **The month is the order line's customer due date (COR_CUSTOMER_DUE), not the invoice date:**
  - **By due date: total £549,211.31 and rebate £32,952.68, both to the penny.** December 90,472.95, July 231,854.20 and August 52,750.00 match exactly.
  - By invoice date: December is £17,295.60 too high. MUL01 B/B 38, CAD 2 and TOB 30 are on invoice 5014699 dated 16 Dec 2025, but due 28 Nov 2025; Claire's report shows them blank.
  - **So `build_rebate_report.py` now defaults to `--basis due`.**
- **The only difference, by due date:**
  - HHA01 10932-00-GA1 M&M 72 (£19,080, order 0000010016441, invoice 5019203, 30 Sep) is now due 9 Nov 2026, so it falls in November instead of September.
  - That order line was last changed on 12 Nov at 16:04 (the `ASC_COR_TBL` discovery row), after Claire's report. The due date was most likely moved.
  - The rebate total is the same: Sep 9,303.25 + Nov 1,144.80 = 10,448.05.
- **Line count: 37 in Access against 39 on Claire's.** Her HHA-INSTALL M&M shows 4 lines (30, -72, +72, +72); Access has 2 (30, 72) on invoice 5019204. Both net to 102 = £13,770.00. A credit and re-invoice pair that `TBI_TBL` no longer holds, or that sits in a credit-note table. Ask Claire.
- **Access per-customer rebate % (CU_USRNUM1) = 0 for every customer on the report.** The 6% is not taken from the customer account.
- Descriptions on Claire's report are the order-line text; ours are the part description (PMA_DESC_1). The values are not affected.
- **Live report:** `rebate/live/out/SDI_Rebate_Rolling_2026-11.html` and `.xlsx`. The sample stays in `rebate/out` (invoice basis, rebuilt from the PDF).

### 20.3 Rebate report – Jira, register, and a web app to re-run it (12 Nov)

**Jira SCRUM-275:**
- Moved to **In Progress**.
- The description is rewritten: how the report works (proved), step 1 done, web app to come.
- A comment records the live reconciliation: to the penny by due date; December £17,295.60 out by invoice date; the two differences; Access customer rebate % = 0.

**Register REP-22:** status **In test**. The next action is Claire's four confirmations, then the X3 version.

**The query now takes an end month.** `rebate_rolling.sql` has `@end_month` (default: this month), with `@from` = 12 months earlier and `@to` = the month after. That's 13 months, and nothing after the window is pulled in, so a past month can be re-run cleanly.

**Web app: `sagex3/reports/rebate/rebate_app.py`.**
- **Built on Python's own web server.** Nothing to install but `openpyxl`, plus `pyodbc` for "Run from Access". (Flask isn't available in the build environment and isn't needed.)
- **To run it, on a PC or server inside SDI that can reach SDILive:**
  ```
  pip install openpyxl pyodbc
  set SDI_SQL_CONN=DRIVER={ODBC Driver 17 for SQL Server};SERVER=<server>;DATABASE=SDILive;Trusted_Connection=yes;ApplicationIntent=ReadOnly
  python rebate_app.py                 (http://localhost:8765)
  python rebate_app.py --host 0.0.0.0  (shared on the SDI network - there's no login, so keep it inside SDI)
  ```
- **What the page does:**
  - **Run from Access:** pick the last month of the 12, the month basis (due / invoice / order) and the rebate %. It runs the same `rebate_rolling.sql` read-only (pyodbc `readonly=True`).
  - **Paste:** the SQL Server grid, with or without the heading row (the missing heading that caught us on 12 Nov is added automatically). Rows with fewer than 11 columns are refused, with the reason shown.
  - **Every run is kept** in `runs/<timestamp>_<YYYY-MM>/`: `rebate_lines.txt`, the HTML and the xlsx. They're listed on the page with the sales and rebate, and the Excel can be downloaded.
  - `runs/` is in `.gitignore`, because it names customers.
- **Tests (12 Nov):**
  - Paste the 37 live rows with no heading: report £549,211.31 / £32,952.68; Excel downloads.
  - "Run from Access" without a connection: refused, with the reason on the page.
  - A bad paste: refused.
  - "Run from Access" through a stand-in pyodbc that replays the 37 rows: it checks the SQL has the end month set, contains no INSERT / UPDATE / DELETE / DROP / ALTER, and the connection is read-only. Result £549,211.31 / £32,952.68.
  - Checked at desktop and phone width.
- **Still to do:**
  - James to choose the machine and the SQL login (read-only).
  - Optionally a Windows scheduled task to start it at boot.
  - Re-run when Claire answers.

## 21. Building our own reports, imports and integrations in Sage X3 – what to find out first (12 Nov)

James has an X3 admin login. **Work in the test folder only.** Production rules apply as for Access: no change to live X3 data or set-up without sign-off. Build in test, prove it, then move it to live as a patch.

**1. Find out first (ask Acuity: Marc / Jim / Sergio), because everything else depends on it:**
- **Hosting:**
  - Sage-hosted cloud (SaaS): no database access; APIs only.
  - Acuity / partner-hosted, or on-premises: database access possible.
- **Version and patch level:** the "?" (help) menu → About. GraphQL / REST APIs depend on it.
- **Folders and endpoints:** which folder is LIVE, which is TEST / UAT, and which one we may develop in.
- **Database:** type (SQL Server or Oracle), server, database name, and the schema, which is the folder name. Is a **read-only** login possible, or a reporting replica?
- **APIs for wiring in:** SOAP web services, REST, or GraphQL? Is there a "connected application" (OAuth client) for us? Are licences used per call or per user?
- **Reporting tools licensed:**
  - Crystal Reports (designer on our PC plus the X3 print server);
  - requests / inquiries to Excel;
  - Sage Enterprise Intelligence (BI), if licensed.
- **Development rights:** can SDI create specific objects (the Y/Z naming, activity codes)? Who moves patches from test to live?
- **Import templates:** the YA004… templates are Acuity's. May we copy them, and add our own (Y prefix)?

**2. Where to look in X3 with the admin login** (menus vary by version; the function codes are stable):
- **About** ("?" menu): version, patch level, current folder.
- **Administration → Administration → Endpoints / Solutions:** folders, application server, database server and name (on-premises or hosted only).
- **Administration → Users (GESAUS):** our own and any API user.
- **Import / export templates (GESAOE):** every field, separator and structure of each YA004 template. Templates are run from Usage → Imports/exports.
- **Report dictionary (GESARP):** where Jim's YINVLIST lives; one Crystal report per entry.
- **Web services:** classic SOAP pools and published web services (GESAWE). Connected applications for REST / GraphQL.
- **Development → scripts and dictionary:** the specific (Y/Z) objects already built for SDI.

**3. How we work, the same discipline as the migration:**
- Every report and import is first proved against the Access equivalent, to the penny. Rebate REP-22 is the pattern.
- Build and prove it in TEST. A patch takes it to LIVE.
- Write up each one here and in the register / Jira.

### 21.1 What we already know about SDI's X3 (RFI, 15 Apr 2026; Neil Morphew, Acuity, 18–26 May 2026)

**Hosting – settled:**
- **Sage X3 Cloud SaaS**, hosted by **Sage** on AWS UK South (London). Single tenant on Sage's hosting offer.
- **Not** a private cloud.
- **Consequences:**
  - **No direct database / SQL access.** Sage runs the servers.
  - **No server or endpoint settings for us.** Session timeouts are Sage's; the platform default is a check every minute and a 20-minute idle timeout.
  - SDI's network, VPN and Wi-Fi don't matter. X3 is reachable from anywhere over HTTPS. Full-tunnel or split-tunnel VPN is SDI's own choice.
  - **"Connection details" for us = the API endpoints + an API client (credentials)**, not a server, database and login.

**Login:**
- Sage ID with 2FA only.
- Linking Sage IDs to SDI's Azure / Entra tenant is expected in the next SaaS release; not available yet.
- SAML / OAuth to Azure exists only for private cloud.

**Printing:** Vasion Print, supplied through Sage. The Vasion client goes on **a device on SDI's network that can see the printers**, e.g. thermal label printers. A machine has to be chosen.

**Integration (RFI):**
- **SOAP, REST and GraphQL APIs**, plus file exchange.
- Real time via **webhooks**, or batch via the **X3 batch server**.
- Acuity's usual middleware is **Microsoft Power Automate** (security and logging).
- Built-in customisations use **Sage's Safe X3 framework**.

**AI:**
- No public Sage MCP server yet (roadmap, no date).
- **Acuity have built an MCP server on the X3 data model** and offer it.
- Sage Copilot exists; custom agents and workflows are still roadmap.

**Data validation:** Acuity use Excel, Power tools and SQL tools on the extracts, plus record counts, spot checks and report comparisons. That is what we already do.

**Demo environment:** offered, with a Teams workshop session.

**Charlotte (Apr):** X3 is the building block – customisable, open API, links to other software.
- **Note:** under SaaS that linking is **through the APIs**, not direct SQL.
- To ask Acuity / Sage: is there any SaaS read-only data access – a reporting replica, data export or BI connector – for reports that today read SQL directly, like our Access ones?

**What this changes in section 21:**
- Hosting, database and endpoint questions are answered: SaaS, no DB.
- **Ask Acuity for:**
  1. An API client for SDI in the **test** folder, with credentials and the base URLs for REST and GraphQL, and which objects are exposed.
  2. Whether webhooks and batch-server jobs can be set up by us or only by Acuity.
  3. Development rights in Safe X3 (Y/Z objects) on SaaS, and how patches reach live.
  4. Reporting options on SaaS: Crystal designer, requests / inquiries to Excel, any BI connector.
  5. Read-only data access for reports.
  6. Their MCP server: terms, data scope, and whether it works against test.
  7. Vasion device requirements.
- **Rebuild REP-22 in X3 via GraphQL / REST, or a request**, proved against Access as before.

### 21.2 Requirements e-mail to Acuity (Neil Morphew) – SDI developer and API access (12 Nov)

James is **telling** Acuity what SDI needs, not asking permission.
- **To:** Neil Morphew.
- **Cc:** Marc Davies, Jim Hildreth, Richard Sadler, Charlotte Blackwell.
- **Subject:** "Sage X3 Cloud – SDI developer and API access".

What the e-mail requires, first in the **test folder**, then mirrored in **live** once proved:
1. **API access:** an API client / connected application with credentials; REST and GraphQL base URLs; documentation of the objects exposed; read **and write**; a dedicated SDI integration user. **Also confirm whether API calls consume user licences** (add this line if it isn't in the sent version).
2. **Events and scheduling:** webhooks (order, works-order and opportunity changes) and the batch server. Can SDI set them up directly, and if not, Acuity's process and turnaround?
3. **Development access:** Safe X3 rights for SDI objects (Y/Z) in test; the process and lead time from test to live.
4. **Reporting:** the Crystal designer and report dictionary; queries / inquiries to Excel; any read-only data access on SaaS (reporting copy, export, BI connector), or a clear "none".
5. **Acuity MCP server:** scope, terms, access against test.
6. **Printing:** the specification of the SDI PC that hosts the Vasion client.
7. Which items can be set up straight away, dates for the rest, and a call this week.

It replaces the earlier draft ("developer access for reports, imports and integrations"), which asked the same seven things as questions.

**Actions:**

| Action | Owner | Status |
|---|---|---|
| Send the requirements e-mail | James | to send |
| API client + credentials + base URLs (test) | Acuity (Neil) | requested |
| Webhooks / batch server – who sets up | Acuity | requested |
| Safe X3 development rights, test → live process | Acuity | requested |
| Reporting tools + read-only data answer | Acuity | requested |
| MCP server scope and terms | Acuity | requested |
| Vasion PC specification; choose and prepare the machine | Acuity → SDI IT (Chris Sherlock) | requested |
| API licence consumption | Acuity | to confirm |
| Call with Neil | James / Neil | to book |
| Once the API client exists: rebuild REP-22 (rebate) on X3 data, proved against Access | James | after access |

### 21.3 What James can find out himself in the X3 web portal (admin login, TEST folder)

Read-only look-round, with nothing changed. Screenshot each screen for the runbook.
- **Menu paths vary by version.** If a menu isn't where expected, search for the function code (e.g. GESAOE).
- On SaaS, server-level screens may be hidden or locked. That itself is an answer – note it.

1. **The user / help menu ("?" → About):** product version, update / patch level, the current folder. This decides which APIs (REST / GraphQL) exist.
2. **The folder / endpoint selector (top right, by the user name):** every folder you can open – test, live, any seed / demo. Note the exact names.
3. **Administration → Administration → Endpoints / Solutions:** the folder and server set-up (may be hidden on SaaS).
4. **Administration → Users (GESAUS) and Roles / Groups:** our users, any existing integration or API user, and what an admin may change.
5. **Administration → Web services / Connected applications (GESAWE and the connected-apps screen):** whether any API client already exists, what's published, and whether REST / GraphQL appear.
6. **Usage → Imports/exports → Import/export templates (GESAOE):** the list of templates (YA004…, ZSDI…, YITC, the opportunity template). Open one and note the fields, separator and structure.
7. **Usage → Imports/exports → Imports:** how a template is run, and the import log, where Ethan's errors come from.
8. **Report dictionary (GESARP):** the reports present, including YINVLIST; which are standard and which are specific (Y / Z).
9. **Queries / inquiries (Requester):** whether we can build a query and export it to Excel – the quickest route for simple reports.
10. **Development → Data and parameters → Tables / dictionary:** table names behind the screens (ITMMASTER, SORDER, SORDERQ, SINVOICE, BPCUSTOMER, MFGHEAD …). They're the names the API objects use.
11. **Dashboards / landing pages:** what Customer Service will see (CS-08).

Send the screenshots or notes back, and they'll be logged here against each question in the e-mail. Some questions may be answered before Neil replies.

### 21.4 Likely solutions – estimating import (EST-10) and Live Orders (LO-00) (12 Nov, proposal)

**Estimating spreadsheet → X3** (Dave Wright's IMPORT.xls; the yellow cells hold the drawing / rev, BOM, wire, sheet and labour).

*Stage 1 – works now, no API needed.* A converter, built like the migration kit, reads the estimate workbook and writes the **same X3 import files we already produce**:
- product (ZSDIITM layout), BOM (YA00408BOM), route (ZSDIROU2) and cost (YITC);
- with the agreed work-centre map (30 matched; OVEN still to map; SALV to confirm) and run time in minutes → X3's unit;
- and checks before anything is written:
  - the parent code is new (or flagged as an update);
  - every component exists in X3 (or is created as a new product);
  - every work centre is valid;
  - quantities are > 0.
- The user loads the files in Usage → Imports.
- Tested on the "IMPORT" parent part in test.

*Stage 2 – the target, once the API client exists.* An **"Estimate → X3" app** (a button / web page, the same pattern as the rebate app):
1. Reads the won estimate.
2. **Checks it live against X3 through the API**: does the part exist, do the components and work centres?
3. Shows a preview of what will be created or changed.
4. Writes the product, BOM, route and cost through the API (or submits the import through the batch server).
5. Returns the X3 references and keeps a log.

**Repeatable:** run it twice and it updates, never duplicates. Later, it's triggered by the won opportunity / project (OPP-04).

**Depends on:**
- the API client;
- the PHANT decision (sub-assemblies);
- Marc mapping OVEN;
- agreed part numbering (drawing no + rev).

**Live Orders with stock checks, BOMs and routes** (Dave Wright / Rachael Smith: "can't function without it").

*Check X3 standard first* (Acuity to demo):
- works-order planning;
- the MRP workbench / suggestions;
- the work-centre load inquiry;
- material shortages / availability;
- dashboards.

Part of the need may be standard. LO-01 (the sit-down) decides the rest.

*Likely build for the rest* – an SDI board fed by X3:
- **Data:** read through the API every 10–15 minutes (or pushed by webhooks), into a small SDI cache:
  - open works orders with their BOM and operations (MFGHEAD / MFGITM / MFGOPE);
  - sales orders (SORDERQ);
  - stock and allocations (STOCK);
  - open POs (PORDERQ);
  - BOMs (BOMD), routes (ROUOPE) and MRP suggestions.
- **Calculations:**
  - **Material status per works order:** explode the BOM × quantity, set against free stock, allocations and PO due dates. Red: short with no PO. Amber: short, covered by a PO arriving before the start. Green: available. It replaces today's free-text column.
  - **Work-centre load:** route time × quantity, by week by work centre, against capacity.
  - **WO suggestions** from MRP, with parts with **no BOM or no route** flagged red ("can't make yet").
  - **Exploded BOM with availability** (also covers REP-03).
- **Front end:**
  - an SDI-branded web board with filters (work centre, customer, due week, status);
  - drill-down from order → works order → exploded BOM;
  - Excel export;
  - notes / priority held on the SDI side, or in an X3 custom field via the API.
- **Depends on:**
  - the API client;
  - X3 work-centre capacities and MRP set-up (REP-08);
  - the PHANT decision;
  - LO-01, to agree columns, rules and who updates what.

**Suggested order:**
1. Estimating stage 1, now.
2. LO-01 sit-down and the X3 standard demo.
3. Once the API client exists: estimating stage 2 and a first Live Orders board (material status + work-centre load).
4. Each one proved against today's spreadsheets before anyone relies on it.

### 21.5 Estimating import, stage 1 – built (12 Nov) – EST-10 / SCRUM-210, 242–244

**`sagex3/estimating/est_to_x3.py <estimate.xls|xlsx> <out> --products <current ZSDIITM file> [--parent IMPORT] [--category FGML] [--rev-in-code]`**

It reads one estimate in Dave Wright's IMPORT layout (old .xls is converted with LibreOffice, keeping the calculated values) and writes the **same X3 load files as the migration kit**: identical columns, `;`, cp850 and CRLF, checked line against line.

**What it reads (the yellow cells):**
- **Parent:** E5 (drawing), H5 (revision), E4 (description).
- **BOM, by block:**
  - **Standard materials:** rows 11–25. Code I, link quantity L, scrap M.
  - **Wire:** rows 28–35. Code B (from the gauge → WIRE table), link quantity C (kg).
  - **Sheet steel:** rows 38–48. Code B, link quantity C (= quantity / parts per sheet).
  - **Other sheet material:** rows 51–58. Code B, link quantity C.
- **Route:** labour rows 63–100.
  - One operation for each line with a quantity and a rate.
  - **The X3 work centre is already in column R** (the sheet maps Access dept → X3).
  - Run time = column Q (minutes per unit); set-up = column M (minutes).
  - Description = column E, or the labour type (column D) when E is the placeholder "Description of labour n".
  - Operations numbered 5, 10, 15.

**What it writes:**
- `<code>_ZSDIITM` (only if the parent is new): category FGML, code = drawing number, "Rev B" in Description 2.
- `<code>_YA00408BOM`: BOM code 10, use status 2, sequence 10, 20 ….
- `<code>_ZSDIROU2`: route 10, site S01A, use status 1, time unit 2, mode 4.
- `<code>_CHECKS.xlsx` with these tabs:
  - **Checks:** each one STOP / WARN / INFO, with its cell;
  - **BOM read** and **Route read:** what was read, with the X3 category and description of each component.
  - The front tab says READY TO LOAD or NOT READY.

**Checks it makes:**
- Component exists in X3.
- Component's X3 description isn't "DONT USE".
- Work centre is a valid X3 code (from `work_centres.csv`).
- Quantity > 0.
- Parent new or existing.
- Labour lines naming a different parent.
- No more than 150 operations.
- Scrap % noted as not carried.

**Run on Dave's IMPORT.xls (10 Nov copy), 11290-00-73-GA rev B, estimate quantity 900, unit cost £466.98:** a new parent, 14 BOM lines and 30 operations. **NOT READY:**
- **STOP:** `SHEET METAL 10 / 11 / 12` are not products in X3. The sheet-steel block has no gauge → code table, unlike wire.
- **WARN:** FIXING49's X3 description is "DONT USE".
- **WARN:** the labour lines' parent (column C) says IMPORT, not the drawing.
- **INFO:**
  - scrap 4% on wire / sheet is not carried, because the X3 BOM template has no scrap column;
  - all 30 operation descriptions are placeholders, so the labour type is used.

`--parent IMPORT` builds the same files for Dave's test part in X3.

**Questions for Dave (rule 1d):**
1. What is the X3 product code for each sheet-steel gauge? Add a gauge → code table, as wire has, or type the real code in B38:B48.
2. What replaces FIXING49 ("DONT USE")?
3. Confirm the parent code is the drawing number, without the revision (as the migration), and that the category is FGML.
4. Will column E carry real operation descriptions?
5. Column C (labour parent) should follow E5 – a formula.
6. Scrap: build it into the link quantity, or ask Acuity to add the scrap column to YA00408BOM?
7. Confirm run time (Q) and set-up (M) are minutes.

The Material Price Break tab shows #VALUE!, so prices / costs (YITC) are not part of stage 1.

**Next:**
1. Dave's answers.
2. Load into TEST against the IMPORT part.
3. Compare in X3 with the estimate.
4. Stage 2 (API) when the API client exists.

**13 Nov – recorded:**
- **Register:** EST-10 → In progress; EST-01 → Built, with the blockers named. Rebuilt: 65 items.
- **Jira:** SCRUM-210 comment (stage 1 built, blockers, next steps).
- **E-mail to Dave:** the 7 questions above, drafted 12 Nov, for James to send.
- To revisit shortly.

### 21.6 The users' projects and how to implement each on X3 Cloud (13 Nov)

**Routes:**
- **Std:** X3 standard, configured by Acuity.
- **X3 build:** a Crystal report, a request / inquiry to Excel, or Safe X3 code, built by Acuity or by SDI if it is given development rights.
- **API app:** SDI's own tool reading / writing X3 through REST / GraphQL – the rebate-app pattern.
- **Import:** an X3 import file / template.

| Project (register) | Raised by | Likely implementation | Depends on |
|---|---|---|---|
| Live Orders board (LO-00..05) | Dave Wright, Rachael Smith | Demo of X3 standard first (WO planning, MRP workbench, WC load, shortages, dashboards); then an **API app** board: material RAG per WO (BOM explosion vs stock, allocations, PO dates), WC hours per week, MRP suggestions flagging no BOM / route, drill-down exploded BOM, Excel export | API client; LO-01 sit-down; WC capacities; MRP set-up; PHANT |
| Estimating import (EST-10..03) | Dave Wright | Stage 1 **Import** (built: `est_to_x3.py`); stage 2 **API app** button with live checks, preview, write, idempotent; later triggered by a won opportunity | Dave's answers; API client; PHANT |
| Estimating port (EST-00) | James | Estimating reads codes, costs, suppliers and rates from X3 via **API** (a nightly cache), parity runs against Access | API client |
| Opportunity → live project (OPP-00..06) | Marc's CRM minutes / James | **Import** or **API** create / update from SDI Live; a won opportunity creates the project dimension (Acuity bespoke / webhook); PDF fallback = link to an SDI store | Acuity design (OPP-04, 05); API client |
| Works orders auto-created (PRD-00) | James | X3 **Std** (order → WO, MRP) + automation; job cards = an X3 report | PHANT; MRP set-up |
| PO delivery by date, receive goods (REP-01, 02) | Simon Foister (Sam) | **Std** inquiries / reports | Acuity confirm |
| Exploded BOMs incl. cartons (REP-03) | Simon (Sam) | **Std** BOM explosion inquiry; else shares the Live Orders drill-down | Acuity confirm |
| Outstanding POs / SOs to Excel (REP-04, 07) | Simon, Debbie Freeth | **Std** + request to Excel | – |
| Export invoices (REP-05) | Ewa | Define, then **X3 build** (request / Crystal) | Ewa's sample |
| Debtors (REP-06) | Ewa | **Std** aged debtors (also the migration sign-off) | – |
| MRP suggestions (REP-08) | Simon | **Std** MRP | MRP set-up, PHANT |
| End-of-month stock, stock usage (REP-09, 10) | Simon | **Std** valuation / consumption | Valuation basis |
| Internal revenue, total revenue (REP-11, 12) | Simon | Define, then **X3 build** or **API app** | Simon's calculation |
| Stock tracking / locations / movements (REP-13) | Simon | **Std** stock inquiries | – |
| Production Live / Proto Live (REP-14) | Simon | Define the prototype flag (category or project type), then a request / board filter (Live Orders) | Definition |
| Project tracker (REP-15) | Simon | **X3 build** on the project dimension, or **API app** | OPP-04 |
| Manufactured sales (REP-16) | Simon | **Std** sales analysis filtered on made categories (FGML / PHANT) | Definition |
| Department on-time delivery (REP-17) | Simon | **API app** or Crystal: due vs delivered by department (WC / route) | Definition of the measure |
| SDI MRP by operator (REP-18) | Debbie, Selina Kuddus | Request: shortages on orders by order-entry user | New MRP |
| Delivered not invoiced (REP-19) | Debbie | **Std** | – |
| Tungsten EDI, YINVLIST (REP-20, 21) | Farhana Khan | Built by Acuity – UAT only | UAT |
| Rebate rolling report (REP-22) | Claire | **Done on Access** (ties to the penny, web app); X3 version via **API app** or request – same SQL logic on X3 invoices | API client; Claire's confirmations |
| Spreadsheets refresh / write-back (SHT-00, CS-02) | Selina, James | Read: request exports or Power Query on the API; write: imports / API only | Sheet list per team; API client |
| Customer Service UAT (CS-01..10) | Selina | Acuity training / config (project codes, back-to-back, global allocation, pro forma, dashboards); "&" rule kept; AI-drafted process documents (SDI) | Acuity dates |

**Pattern for every one:** define with the user → build in TEST → prove against Access (to the penny, as REP-22) → live via patch / deployment → runbook + register + Jira.

## 22. How we organise ourselves (13 Nov)

**One list:**
- The programme register (`register/register_data.py` → xlsx + html) is the single list.
- Every item has an owner, a status and a next action. Jira mirrors it, and this runbook holds the detail and the lessons.
- Nothing is worked on that isn't on the register.

**Weekly rhythm:**
- **Monday:** update the register and send the status report.
- **One session a week with Acuity,** agenda from the register.
- **Front foot:** for every item, do what SDI can do itself first (as with Dave's estimate), then take Acuity only what needs Acuity.

**Four tracks (13 Nov):**
1. Requirements basis.
2. Technical checks in the X3 UI.
3. The Acuity meeting.
4. The estimating import.

### 22.1 Requirements basis – checked against the e-mails

**Selina Kuddus, 8 Oct ("Sage update from Customer Services"):** every point is on the register as CS-01..10. The register's dates were corrected from "Nov 2026" to **8 Oct 2026** (13 Nov).

| Selina's point | Register | Still needed |
|---|---|---|
| Marc's list of standard reports – compare, have fewer reports | CS-01 | **Marc's list (ask in the meeting)** |
| Reports to Excel that refresh on opening; AM / PM requirements | CS-02 | Ask the AMs / PMs |
| Project-code training (several teams create codes) | CS-03 | Training date |
| Back-to-back orders: training, test asap | CS-04 | Jim's session date |
| "&" in codes (M&S); web-services risk | CS-05 | Decision: the migration already drops "&"; keep Sage's block |
| Global allocation back on | CS-06 | Update date |
| Pro forma / deferred sales payment term | CS-07 | Option added |
| Dashboards demo | CS-08 | Demo date |
| Real data in test; how much history (2–3 years SO history?); cleansing | CS-09 | **History decision**; cleansing so far = dormant accounts / inactive products left out |
| Documented processes with AI | CS-10 | Process list |

**Debbie Freeth, 13 Oct:** her daily Access reports:
- SDI Reports → SDI MRP (pull down DF) = REP-18;
- Sales → Reports → Outstanding Orders = REP-07;
- Sales → Reports → Delivered not Invoiced = REP-19.

James asked her on 19 Oct for screenshots, filters and content. **Not received.**

**Selina, 19 Oct (for Debbie):** "two of the orders… already on the list I sent through". **That list is still not held here.** Ask Selina for it again. SDI MRP by operator (REP-18) may be covered by the new MRP – to test.

**Gaps to close:**
- Selina's list.
- Debbie's screenshots and filters.
- Marc's standard report list.
- Replies from Sales, Estimating, Design and the rest of Finance / Purchasing (asked 7 Oct).
- The history decision.

### 22.2 Technical checks in the X3 UI (James, admin, TEST folder, read-only first)

These follow 21.3, with the "can we do it ourselves?" question added. Screenshot each answer.

1. **About:** version / update. Decides REST / GraphQL.
2. **Folders:** names of TEST / LIVE / demo.
3. **Connected applications / web services:** can our admin create an API client (connected app) ourselves? If yes, **we self-serve the API** and don't wait for Acuity.
4. **Users / roles:** what our admin role can create (users, requests, dashboards, templates).
5. **Requester / queries:** build a test query (e.g. open SOs) and export it to Excel. If it works, many "standard + Excel" reports are ours to make.
6. **Dashboards / landing pages:** can we build and share one (CS-08)?
7. **Import templates (GESAOE) and Imports:** can we run an import in TEST ourselves? Then load the estimate files for the IMPORT part (22.4).
8. **Report dictionary (GESARP) / Crystal:** what exists; whether the designer is available to us.
9. **Development menu:** visible and usable on SaaS? (Y / Z objects, scripts.)
10. **Batch server / recurring tasks:** can we schedule a query or an export?

Record each as one of: **can do ourselves / needs Acuity / not available on SaaS**.

### 22.3 Acuity meeting, 13 Nov – Marc, Shaleenah, Charlotte, James (90 min)

The agenda is in the chat (13 Nov). The pre-reads and the decision / action log go here afterwards.

### 22.4 Estimating – revisited (13 Nov)

- **SHEET METAL 10 / 11 / 12 are in X3**, as SHEETMETAL10 / 11 / 12. The migration code rule removes spaces, and the converter now applies the same rule (`common.product_code`) to every component and the parent.
- **Result: 0 stops.** The estimate can be loaded in TEST.
- **Remaining warnings:**
  - FIXING49 is "DONT USE" in X3. Candidates: FIXING2664 "M6 Half Hexagon Thinsheet" or FIXING2833 "M6 Thinsheet Nutsert Brass" (FIXING47 / 48 / 50 are the M4 / M5 / M8 thinsheet inserts, so FIXING49 was the M6).
  - The labour parent is IMPORT.
- **Questions to Dave, now with proposals** (in the chat, 13 Nov).
- **Lesson:** check codes through the migration's code rule before calling a code missing. The rule is what turns Access codes into X3 codes.

### 22.5 Attachments checked, gaps chased, Jira / register updated (13 Nov)

**Attachments (copied aside to `in_13nov/` in the scratchpad):**
- **`IMPORT.xls` and `Live_Orders.xlsx`:** byte-identical to the 10 Nov copies (`dave_in/`, same MD5). Nothing changes. The estimating converter (21.5 / 22.4) and the Live Orders analysis (section 20, LO-00..05) stand.
- **`TTI_Delivery_Schedule_2021_V3.xlsx`** (Selina, 28 Oct, "TTI Report", kept on OneDrive): **new requirement → SHT-01, Jira SCRUM-276** (under SCRUM-213).
  - **Layout:** a weekly schedule for the TTI group accounts (TIE02E / POL / UK / ENL, TIE16E, RYO03, RY001); tabs Oct 26 Wk 40 – Feb 27 Wk 8; 21 columns, almost all hand-typed; only pallet sums / ratios are formulas.
  - **Order columns X3 can supply:**
    - due date, account, SDI order no, customer PO;
    - part, description, qty;
    - delivery address, invoice number, pick / delivery note numbers.
  - **Logistics columns (manual):**
    - who pays / VAT route ("through French VAT");
    - origin China / UK / Poland, plus the China PO number;
    - trailer, pallets, number per pallet;
    - lorry from SDI / Poland, into ELC;
    - label + batch, booked in with TTI;
    - **proof of export** – evidence for zero-rated EU sales, so it needs a proper home.
  - **Links:** comments reference Live Orders dates and prototype projects (SDI-PROTO / CUST-PROTOTYPE → REP-14).
  - **Proposal:** an X3 query / API feed refreshes the order columns; the logistics stays in the sheet keyed by order line, or moves to X3 user fields on the order / delivery; invoice and proof of export come through from X3.
  - **Next:** a walk-through with Selina.
- **Not Selina's "list".** Her 19 Oct "list I sent through" is still unaccounted for. She may mean the TTI report – the e-mail asks her to confirm.

**E-mails drafted (13 Nov, in the chat):**
1. Selina – her report list, or confirm it was the TTI report.
2. Debbie – screenshots / filters / content for SDI MRP (DF), Outstanding Orders, Delivered not Invoiced.
3. Marc – the X3 standard report list.

**Jira (13 Nov):**
- SCRUM-276 created (SHT-01 TTI delivery schedule);
- SCRUM-212 comment (requirements check, gaps chased, TTI);
- SCRUM-210 comment (0 stops, Dave's confirmations).

**Register:**
- SHT-01 added (**66 items**);
- the TTI report added to Sources;
- REP-00 next action = chase the three gaps;
- Selina's items dated 8 Oct;
- EST-01 / EST-10 updated;
- xlsx + html rebuilt (`deliver/`).

**Standing rule (James, 13 Nov):** every change goes to **Jira and the register (xlsx + html)** as well as this runbook, in the same turn.

### 20.4 Key-account partnership rebate and referral tracking – REP-23, Jira SCRUM-277 (13 Nov, Charlotte) – FINANCE ONLY

**Confidential: Directors don't want the rebate figures visible to AMs.** So:
- **No agreement figures or customer names in git, Jira or the register.**
- The terms, account list and open points live in a **private parameters file** in the scratchpad: `finance_private/partner_rebate_params.json`, folder mode 700. The finance workbook and the revenue query are in the same folder.

**The agreement in outline** (customer's financial year September – August):
1. A progressive tiered rebate. **Marginal bands**: each rate applies only to revenue inside its band.
2. A year-end bonus at a flat rate on qualifying revenue above a two-year-average baseline.
3. A referral reward per introduced customer: a goods rate, and a higher rate on **separately invoiced** design services. It is capped per customer, with no overall cap, over **12 months from that customer's first qualifying invoice**.

"Qualifying revenue" = net invoiced **and collected**, excluding VAT, adjusted for credits, cancellations and returns. Group entities plus **agreed pass-through revenue invoiced via a third party**.

**Built – repo `sagex3/reports/partner_rebate/` (generic, no figures):**
- **`partner_rebate.py`:** the calculator.
  - Tiered (marginal), bonus and referral (with the cap), all to the penny.
  - `--check` proves it against **every worked example in the agreement – all agree**.
  - The agreement's examples round each part to the pound and then add them, so one example is £0.85 from the exact pence figure. The agreement itself says reconcile to pence.
  - Revenue above the top band has no agreed rate (an open admin point), so it is shown separately and not priced.
- **`build_model.py`:** writes the finance-only workbook (proved by LibreOffice recalculation: the same figure as the calculator).
  - **Calculator:** live formulas, one input cell.
  - **Estimate:** monthly actuals by account, with the pass-through share entered by hand, and a run-rate projection.
  - **Referral register:**
    - introducer, registration, SDI confirmation;
    - first invoice → window end (EDATE);
    - goods / design → reward, capped.
  - **Open points.**
- **Private:** `partner_revenue.sql` (read-only, monthly invoiced by account from Sep 2024, the third party's lines for review, the sales-ledger columns). Its purpose is to reconcile to the agreement's two baseline years.

**Open points** (in the workbook):
- Entity scope: one group entity named in the agreement has no SDI account; a hearing-care entity and an Ireland entity – in or out?
- Which of the pass-through account's orders count.
- Collected vs invoiced.
- Revenue above the top band.
- Design services as a separate product / category.
- Settlement method.
- Confidentiality in X3.

**Tracking in X3 (proposal):**
- **Group scope:** a customer statistical group / user field on the group's accounts.
- **Pass-through:** an analytical **dimension or order flag** on the third party's orders that are the partner's work, so the revenue flows to the invoices.
- **Referrals:**
  - a **referral flag on the introduced customer**, plus a register of introducer, registration date (before selling – the X3 opportunity fits: OPP flow) and SDI confirmation;
  - the first qualifying invoice date and the 12-month window, derived from invoices.
- **Design services:** a separate product category so they're invoiced separately.
- **Confidentiality:**
  - the rebate report and the accrual / provision account are in **finance-only** functions and rights;
  - the AM sales report shows revenue only;
  - the monthly accrual is posted by Finance;
  - settlement is by credit note or payment, per the agreement.

Charlotte is checking how today's daily sales report hides the rebate by customer.

**Next:**
1. Charlotte: scope and open points.
2. James: run `partner_revenue.sql`.
3. Reconcile the baseline years.
4. Current-year estimate.
5. Referral register populated.
6. The X3 set-up with Acuity.

**13 Nov – e-mail to Charlotte drafted (in the chat):** the full explanation, how the calculator was proved, the estimate method, X3 tracking and confidentiality, and the questions. The questions are:
- entity scope (beauty, hearing-care, Ireland);
- pass-through identification;
- above the top band;
- settlement;
- brand meaning;
- collected-revenue source;
- quarterly referral reporting owner.

**Working today:** the calculator and the finance workbook (manual monthly figures can be typed in).

**Waiting on:**
- the revenue query results (baseline reconciliation, actuals);
- Charlotte's answers;
- the X3 set-up.

**13 Nov – first revenue run (results kept in the finance-only folder):**
- Accounts found by name: six partner-group accounts plus the pass-through account. One group account has no invoices since Sep 2024.
- **The invoice-line totals do not reproduce the agreement's baselines:**
  - year 1: the closest combination (the main UK account + optical + all pass-through) is ~£32k under;
  - year 2: even all accounts together are ~£454k under.
- **So the agreement's figures were not built from invoice lines.** Either lines without an order-line price drop out of the left join, or invoicing bypasses order lines (sales-ledger invoices, e.g. services).
- **Follow-up:** `partner_revenue_2.sql` (private): sales-ledger net (`ST_NETT`, INV / CRN) by account and month, still-unpaid (for "collected"), the count of unpriced invoice lines, and the pass-through account's lines by part-code prefix (BOT- = partner work?).
- **Lesson:** reconcile to the agreed figures before estimating – the obvious source (invoice lines) was not the agreement's source.

**13 Nov – ledger run (`partner_revenue_2.sql`, results in the finance-only folder):**
- **The sales-ledger net (INV − CRN) equals the invoice-line totals exactly**, and no invoice lines are unpriced. Access is consistent with itself.
- **The gap is real:**
  - year 2 is ~£454k under the agreed figure even with every group account + all pass-through;
  - year 1: main + optical + all pass-through is ~£32k under (invoice-only ~£27k over).
- The pass-through account's lines by prefix: partner-design parts (BOT-), its own codes (SRS-), project parts (11367-, 11019-), carriage, and other retailers' parts (M&S-, BRI-). **Only part of it is the partner's work.**
- **Hypothesis:**
  - revenue on accounts not named for the group (e.g. the group's beauty company / brand company) – `partner_revenue_3.sql`, which looks for accounts by name and brand;
  - or the agreement used a different basis (orders, a different date, or another ledger).
- **"Collected":** the ledger's still-unpaid column is available for the year-end test.
- Ask Charlotte which report produced the baseline figures.

**13 Nov – account search (`partner_revenue_3.sql`):**
- No other group, brand or beauty-company accounts: the same seven (one has no revenue).
- **No combination of accounts reproduces the agreement's two baseline years**, with or without VAT on any account.
  - Best year-2 fit is still ~£43k out, and it doesn't fit year 1 at the same time.
- **Conclusion:** the baselines came from a source other than Access's sales ledger / invoice lines. Possibilities: Boots' own purchase data, orders, another period basis, a pro-forma / manual adjustment.
- **The question goes to Charlotte** (e-mail redrafted in the chat with the reconciliation table).
- **The estimate is on hold** until the definition is known.
- The current-year-to-date figures are held in the finance-only folder.

**13 Nov – finance workbook v2 (`build_model.py`, private output):**
- **New "How to use" tab** (first): what it is, the tabs, then step by step – rebate for a figure, monthly actuals, pass-through share, projected rebate, referrals, year end – plus the built-in checks, what not to overwrite, and support.
- **New "Reconciliation" tab:** each account by agreed year, all accounts, the agreed figure, the difference; note that no combination reproduces both years.
- **Estimate:** pre-filled from the sales-ledger run (INV − CRN by month); the pass-through share is entered by Finance (yellow); all pass-through work is shown greyed for reference, not counted.
- Accounts and names now come from the private parameters file (Access codes; X3 codes noted).
- **Proved** by LibreOffice recalculation:
  - Calculator at the example figure = the calculator script;
  - Reconciliation totals = the ledger analysis;
  - the run rate counts the current part-month as a month, so it understates early in a month.

### 22.6 Back to estimating and Live Orders (13 Nov, after the Teams set-up)

**Estimating – IMPORT test part built:**
- `est_to_x3.py dave_in/IMPORT.xls est/out_IMPORT --products Ethan_fixes_2026-11-05/ZSDIITM_products_MAPPED.xlsx --parent IMPORT` gives **0 stops, 1 warning** (FIXING49 "DONT USE"), a 14-line BOM and 30 operations.
- **Load order in TEST:**
  1. ZSDIITM, only if IMPORT is not already a product in TEST. The products file is the migration list, so it reports IMPORT as new.
  2. YA00408BOM.
  3. ZSDIROU2.
- Then compare the BOM and route in X3 with the estimate.
- FIXING49 stays until Dave picks FIXING2664 or FIXING2833. It is a warning, not a stop, so the test load can go ahead.

**Live Orders (LO-00) – stage 1 without the API.** The same idea as estimating stage 1: don't wait for the API client.
- X3's own inquiries and export templates give the data: works orders and their operations / material lines, sales-order lines, stock, POs, BOMs, routes and MRP suggestions.
- An SDI builder then reproduces Dave's three tabs.
- **Column map for `Live_Orders.xlsx`, 41 columns** (X3 objects to confirm with Acuity):

| Live Orders column(s) | Comes from in X3 |
|---|---|
| Due date | Works-order end date |
| Customer Date | Sales-order line requested date, via the WO's originating order (the sheet's own lookup is broken: `#REF!`) |
| WO Num / SO Num | WO number / its originating SO and line |
| Part code, Description, Drawing, Rev | Product master (drawing = code; rev in Description 2, as migrated) |
| MATERIAL STATUS | WO material lines: allocated vs shortage, with PO due dates → RAG. Replaces today's free text |
| QTY / Booked in / Balance | WO planned / completed / remaining quantity |
| Metal / Joinery / Acrylics | Derived from the work centres on the WO's route |
| LASM … PACP (23 columns) | Remaining hours per work centre from the WO operations; the codes are already X3 work centres |
| Tube req, Comments, Prog | Manual, kept on the SDI side keyed by WO (or X3 user fields) |

- **WO Suggestions tab:** MRP suggestions, with "has BOM / has route" flags; red where either is missing.
- **BOM Report tab:** BOM explosion × quantity, against stock, on PO (with due date), on WO, make / buy.
- **"MCS"** (column 38) is still to be confirmed with Dave.

**Next:**
1. James to approve building the stage-1 board.
2. Prove it from Access today, so it can be compared line for line with Dave's sheet.
3. Switch the source to the X3 TEST exports.
4. LO-01 sit-down to agree columns and rules.

**Recorded:**
- Register: EST-10 and LO-00 next actions;
- Jira: SCRUM-210 and SCRUM-241 comments.

### 22.7 A real estimate from the estimating template (13 Nov) – the converter reads it, and it matches Access

**What James sent:** a real estimate made by the estimators (Tim, 1 Sep 2026) on today's template: **12539-04-GA (0359869) rev B, GIFT CARD HEADER**, quantity 40, unit cost £33.02. It is kept in the scratchpad (`est_in_13nov/`), not in git, because it holds customer data.

**How it relates to IMPORT.xls.** IMPORT.xls is Dave's copy of the **same template with X3 columns added**: component code (B / I), link quantity (C), X3 work centre (R) and run minutes (Q). The real template is one column to the left, and it has:
- **Codes:** standard-material codes in **H**.
- **Sheet steel:** **no code**, only gauge (H) and sheet size (I × J).
- **Other sheet material:** **no code column**.
- **Labour:** by **Access department** (G), with a rate per hour (I) and set-up minutes (L).
- **Parent:** the part code is in the labour block, **A63** (the customer part code, e.g. `XX-0359869`), not the drawing number.
- A **Route Import** tab: the route as the Access import takes it (part code / op number blank).

**Converter (`est_to_x3.py`) now reads both layouts**, told apart by row 10 ("Part code" in H10 = the template):
- **Parent:** A63, through the migration code rule (e.g. `X&Y-0359869` → `XY-0359869`: "&" and spaces removed). Found in X3 (FGML), so only the BOM and route are written.
- **Work centre:** Access department → X3 from `work_centres.csv` (the migration's own map).
- **Run time:** 60 / rate × qty, in minutes per unit.
- **Sheet steel:** gauge + sheet size → the X3 SHEETMETAL product whose Description 2 / 3 reads "L x W x Tmm CR4". `--sheet-material` picks ZINTEC / Galvanised instead. Each pick is listed, with the other materials X3 has for that size.
- **Other sheet material:** the code is taken from the first word of the description, with a WARN. The template has no code column there.
- **Repeated components** are merged into one line, as Access holds them.
- **IMPORT layout output is unchanged** (all three files byte-identical).

**Result: 0 stops, 0 warnings.** BOM 8 lines, route 9 operations.

**Proved against Access:** the part's migrated BOM and route (`track2/Clean_run/*_load7_*`):
- **Route: identical**, operation for operation (work centre, description, set-up, run). The only difference is "ASSEMBLE/BULK PACK" against "ASSEMBLE-BULK PACK"; today's migration text rule also turns "/" into "-".
- **BOM: the same 8 components and quantities.** The one difference is SHEETMETAL11: 0.015848 (exact, two parts added) against Access 0.016, which Access rounded up.

**This answers 5 of the 7 questions to Dave (21.5), from the evidence:**
- **Q3 parent:** it is the part code in A63, not the drawing number. The IMPORT layout keeps E5.
- **Q4 descriptions:** the real template carries them (column D).
- **Q5 labour parent:** A63.
- **Q6 scrap:** Access does not carry it on the BOM either, so we match it.
- **Q7 minutes:** confirmed, because the route matches Access.

**Still open:**
1. FIXING49 (IMPORT only).
2. **Sheet material:** the template has no material, so CR4 is assumed. Add a material column, or type the code.
3. **Other sheet material:** add a code column.
4. Wire gauges 2 / 2.5 / 4.5 / 10mm have no code in the template's gauge table.

**Files:** `est/out_GIFT/` (scratchpad) – the part's YA00408BOM / ZSDIROU2 / CHECKS.

**Recorded:**
- Register: EST-10 and EST-01;
- Jira: SCRUM-210.

### 22.8 Outlook outage (13 Nov) – today's emails held, plus one to Simon

A Microsoft-wide Outlook outage meant **none of today's emails went out**. They are kept, unsent, in the scratchpad (not git):
- `outbox_13Nov/UNSENT_emails_13Nov.md`:
  1. Selina (report list / TTI);
  2. Debbie (three daily reports);
  3. Marc (standard report list – "before today's meeting" replaced by Wed 18 Nov);
  4. **Dave – rewritten after 22.7**: four questions (sheet material, other-sheet code column, wire gauges without codes, FIXING49) and a TEST session on the IMPORT part;
  5. **Simon – new**: his 6 "needs definition" reports (REP-11, 12, 14, 15, 16, 17), with **REP-14 prototype vs production the priority** because it feeds Live Orders; Ewa cc'd for export-invoice samples (REP-05). His 10 likely-standard reports are listed for information.
- `finance_private/UNSENT_Charlotte_partner_rebate_email_13Nov.md` (confidential, mode 600).

The dates assume sending on Mon 16 Nov.

**Company notice during the outage:** a Teams team **"WeAreSDI – All Company"** was created:
- Private, 114 members added from the All Users group;
- channel **Announcements**;
- the outage notice was posted with an @team mention.

**Follow-ups:**
- the Global Admin to convert it to Org-wide (Teams admin centre → Teams → Manage teams → Privacy), so new starters join automatically;
- post the all-clear when Outlook is back.

**Lesson:** an all-staff channel didn't exist before this outage. Keep this one, so that the next outage doesn't depend on email.

### 22.9 IMPORT.xls has no macro – how it was meant to work (13 Nov)

**Checked:** neither IMPORT.xls nor the real estimate contains a VBA project, macro, button or shape. The only names in them are Excel's own filter names.

So IMPORT.xls is **a mapping, not a tool**. Dave added columns that mirror the X3 import fields:
- B "Component Type" → CPNTYP;
- C "UOM link quantity" → LIKQTY;
- R X3 work centre → WST;
- Q run minutes → OPETIM.

The cells were meant to be copied into X3's import layouts by hand, or picked up by something Acuity would build. Likewise, the estimate's **Route Import** tab is the flat table that Access's own route import reads. Nothing in the workbook does it automatically.

**The converter (`est_to_x3.py`) is that missing button.** It reads the estimate itself, so the IMPORT columns aren't needed.

**Proposed:**
1. A small "Estimate → X3" page, the same pattern as the rebate app: drop the estimate in, see the checks, download the files, then load them in Usage → Imports.
2. Later, stage 2 posts them through the API.

An Excel macro in the template was considered and **not recommended**. It would be harder to maintain and to check, and it would need the macro security settings changed on every estimator's PC.

**22.9 follow-up – email to Dave Wright and James Ryan (drafted 13 Nov, held for the outage).** It replaces the earlier Dave email in `outbox_13Nov/` and asks for the full import process.
- **Sets out** what we know.
- **14 numbered questions:**
  - today's Access steps: when, who, menu path for the Route Import tab, how the BOM gets in, who creates the part code, what else is set up, who checks, volume;
  - revisions and repeats: replace or version; whether made sub-parts become their own parts;
  - the template's gaps: sheet material, other-sheet code column, wire gauges without codes, FIXING49, scrap.
- **Asks for 30 minutes** watching a real Access import, then a TEST load of the IMPORT part.
- **Reply by Fri 20 Nov.**
- **Written to be answered in place** (proposals to agree, one-line answers), so a slow reply is still usable.

### 22.10 Estimate → X3 page built; X3-side gaps and questions for Acuity (13 Nov)

**`sagex3/estimating/est_app.py` – the "button" for the estimating import** (the rebate app's pattern: stdlib server, port **8766**, runs kept in `runs/`, gitignored).

    set EST_PRODUCTS=<latest ZSDIITM file or X3 product export>
    python est_app.py            (add --host 0.0.0.0 to share inside SDI; no login)

- **Upload an estimate** (either layout).
- **Options:**
  - part code override (e.g. IMPORT);
  - category FGML / FGSL;
  - sheet material CR4 / ZINTEC / Galvanised;
  - revision in the code;
  - a newer product list, used for that run only.
- **The result page shows:**
  - **READY TO LOAD / NOT READY**;
  - the part (new or existing), layout, BOM / route counts;
  - every check, STOP first, by cell;
  - the BOM and route as read, with each component's X3 category and description;
  - the files and a zip;
  - the load order in Usage → Imports.
- **Existing parts get a red warning:** load in TEST only, or as the IMPORT test part, until Acuity confirm whether the import replaces or adds lines.
- "Send to Sage X3" is shown but disabled (stage 2, needs the API client).

**Tested** (scratchpad `est_app_runs/`, screenshots `est_app_shots/`):
- the gift card estimate and Dave's IMPORT.xls give **byte-identical files to the command line**;
- a wrong file type is refused;
- path tricks return 404;
- the zip and file downloads work;
- no horizontal scroll at phone width.

**X3-side gaps → email to Acuity (Neil; cc Marc, Jim, Charlotte), held for the outage (`outbox_13Nov`, email 6).** 24 questions, reply by Fri 20 Nov:
- **A. Connection details (TEST, then LIVE):**
  - base URLs (REST / GraphQL / SOAP) and folder names;
  - connected app (client ID / secret) and an SDI integration user and role;
  - IP restrictions, rate limits, licence use;
  - API documentation, including write.
- **B. Estimating import:**
  - **re-import of an existing part – replace, add or reject** (the blocker for LIVE use);
  - does ZSDIITM create the product-site (S01A) record works orders need;
  - a scrap % field in YA00408BOM;
  - the revision approach (replace / alternative / validity);
  - costs (YITC / price lists);
  - OVEN, SALV, and time unit 2 = minutes;
  - user rights to run imports and see the log;
  - a schedulable product and work-centre export for the page's checks;
  - stage 2: API write or import file via the batch server.
- **C. Live Orders:**
  - read access (API object or export template) to works orders (header / products / operations / materials), SO lines, stock and allocations, PO lines, BOMs, routes and MRP results;
  - works-order webhooks;
  - automatic allocation / global allocation;
  - the WO → originating SO link;
  - work-centre capacities and MRP in TEST;
  - user fields on the WO for Production's notes;
  - a demo date for the standard planning screens.
- **D. Live Enquiry → opportunity:**
  - opportunity template / API write;
  - drawings and PDFs on SaaS (attach or link);
  - won → project design, date and event.
- **E.** The items still outstanding from the 12 Nov requirements email (21.2).

**Priority if Acuity can only do a few:** items 1–2 (API client) and 6 (re-import behaviour).

**Recorded:**
- Register: EST-10, LO-00;
- Jira: SCRUM-210, 241, 208.

### 22.11 Live Orders board built (13 Nov) – LO-00..05, Jira SCRUM-241 / 245–249

**Code – `sagex3/production/live_orders/`:**
- **`live_orders.sql`:** read only. Grids CHECK / WOR / SOH / POH / SMR: open works orders (ASC_WOR_TBL), open SO lines, open PO lines and stock (the migration views, already in X3 codes). It uses the same grids as `extract_transactions.sql`, so **either file feeds the board**.
- **`build_live_orders.py`:** extract + master data in X3 form → `SDI_Live_Orders_<date>.html` + `.xlsx`. Master data:
  - the products file (ZSDIITM);
  - BOMs (YA00408BOM);
  - routes (ZSDIROU2);
  - `work_centres.csv` for the Access names.
  - So codes and work centres are already X3's. After go-live, only the transaction source changes (X3 export or API).
- **`live_orders_app.py`:** web page on port 8767.
  - "Refresh from Access" through pyodbc (SDI_SQL_CONN, read-only), or upload a saved result.
  - Boards kept in `runs/` (gitignored).
  - Master files from LO_PRODUCTS / LO_BOMS / LO_ROUTES; optional LO_DAVE to compare against Dave's workbook.

**What it works out (Dave's three tabs and more):**
- **Live Orders:** one row per open WO. Balance = (amended or ordered) − made.
  - **Customer date:** from the WO's sales order (order + product, else the order). "SO not open" if the order isn't open; "Check SO dates" if it has several dates (Dave's own formula, which was broken with #REF!).
  - Part, description, drawing (part code without the customer prefix), rev.
  - **Material status:** BOM × balance. Stock is shared out in due-date order; shortages are covered by open PO lines, then by works orders for made components.
    - **GREEN** in stock;
    - **AMBER** covered on time, or a call-off material still to order;
    - **RED** short / late / no BOM.
    - Call-off list (provisional): SHEETMETAL, POWDER, PACK, PALLET, WIRE, CARRIAGE.
  - Metal / Joinery / Acrylics from the route's work centres (M / J / A).
  - **Hours** still to do per X3 work centre: run × balance, + set-up if nothing is made yet.
  - Comments / Prog / Tube req are left blank for Production (LO-01).
- **Work-centre load:** hours by week of the due date; overdue counts in this week. Heat-shaded.
- **WO Suggestions:** SO lines for made parts (BOM, route or FGML) not covered by stock or open WOs. Start = SO due − 14 days. Red = no BOM or no route.
  - SO lines due more than 60 days ago are **not** suggested; they're listed on Checks.
- **Exploded BOMs:** all levels, with stock, on PO (next due), on WO and make / buy. A drill-down per WO on the page.
- **Check against Dave:** WO by WO against `Live_Orders.xlsx`.

**Run on the live Access extract of 4 Nov 18:39** (`runs/2026-11-04-pm/extract/extract_transactions.txt`) with the 4 / 5 Nov master files:
- **731 WOs to make** (250 top level):
  - 170 green, 291 amber, 270 red;
  - 9 with no BOM, 10 with no route;
  - **11,103 hours** to do;
  - 135 overdue.
- **145 WO suggestions** (10 with no BOM / route).
- **Against Dave's sheet** (saved ~9 Oct, 220 WOs): **102 still open – part the same on all 102, balance the same on 98**. 118 have been completed since.
- **Data findings for go-live:**
  - **1,508 of 3,728 open SO lines were due more than 60 days ago.** They migrate as open orders (re-dated to 30 Nov in SOHPJ) – to Selina / CS to close or re-date.
  - **135 overdue WOs**, some from 2024–25 – to Dave.
- **Tested:** the page builds from an upload; Refresh is refused cleanly with no connection; filters work (157 red top-level WOs); the drill-down is readable; no JS errors; phone width OK.

**Outputs (scratchpad):** `live_orders/SDI_Live_Orders_2026-11-04.html / .xlsx`, screenshots in `live_orders/shots/`.

**Email to Dave + Rachael (cc Selina), held for the outage – outbox email 8:** 12 questions:
1. the material rule;
2. the call-off list and horizon;
3. top-level vs sub-assembly rows;
4. which due date drives planning;
5. hours to do vs total, and set-up;
6. MCS;
7. Comments / Prog / Tube req as X3 user fields;
8. booked in = made;
9. the 135 overdue WOs;
10. the 1,508 old SO lines;
11. the 14-day suggestion lead;
12. weekly capacity per work centre.

**Next:**
1. James runs `live_orders.sql` today (read-only), or uses the page's Refresh on an SDI PC, to see today's board.
2. Dave / Rachael's answers.
3. LO-01 session.
4. Switch the source to X3 TEST (Acuity email 6, section C).

### 22.12 Where we are – 13 Nov (Outlook outage day): estimating, Live Orders, Acuity, users

| Workstream | Built | Proved | Waiting on |
|---|---|---|---|
| Estimating → X3 (EST-10) | `est_to_x3.py` (both layouts) + `est_app.py` page | Gift card estimate = the part's Access route exactly; BOM the same 8 components | Dave + James Ryan (email 4); Acuity B (email 6); a TEST load of IMPORT |
| Live Orders (LO-00..05) | `live_orders.sql` + `build_live_orders.py` + `live_orders_app.py` | 102 of Dave's WOs: part 102 / 102, balance 98 / 102 | Dave + Rachael (email 8); Acuity C (email 6); LO-01 |
| Live Enquiry → opportunity (OPP) | not started – needs Acuity's design | – | Acuity D (email 6) |
| Rebate report (REP-22) | report + `rebate_app.py` | = Claire's November report to the penny | Claire + Nick (email 7) |

**From Acuity / Sage (email 6, 24 questions):**
- **A. Connection details:** base URLs, connected app / client ID and secret, integration user, IP restrictions, rate limits, licences, API documentation.
- **B. Estimating:** re-import replace / add / reject; product-site; scrap; revisions; costs; OVEN / SALV / time unit; rights; product export; stage-2 route.
- **C. Live Orders:**
  - read access to WOs (header / products / operations / materials), SO lines, stock and allocations, PO lines, BOMs, routes, MRP;
  - WO webhooks;
  - allocation;
  - WO → SO link;
  - capacities and MRP in TEST;
  - WO user fields;
  - a standard-screens demo.
- **D. Opportunity:** template / API write; PDFs; won → project.
- **E.** The 12 Nov items (development rights, reporting, MCP, Vasion).

**Users – emails held in `outbox_13Nov/UNSENT_emails_13Nov.md` (8 emails) + `finance_private/` (Charlotte):**
1. Selina – report list / TTI.
2. Debbie – her three daily reports.
3. Marc – standard report list.
4. Dave + James Ryan – the estimating import process (14 questions).
5. Simon (+ Ewa) – 6 report definitions.
6. Acuity – 24 X3-side questions.
7. Claire + Nick – the rebate report.
8. Dave + Rachael – Live Orders (12 questions).
- Charlotte (private) – the partner rebate.

**Answers already in hand (no need to ask again):**
- Estimating: the parent = A63 part code; descriptions in D; scrap not on Access BOMs; run minutes = 60 / rate × qty (route matches Access).
- IMPORT.xls has no macro.
- Live Orders: Dave's WO numbers = Access top-level WO numbers; his customer-date formula is broken (#REF!).

**Lesson (13 Nov):** part codes carry a customer prefix (e.g. a retailer's initials). Sections 22.7 and 22.11 first went into git with a real customer-prefixed part code. That was corrected in the next commit (history not rewritten, as with c45777d). **Use a neutral example (XX-…, ABC-…) in git; real codes stay in the scratchpad.**

### 22.13 First live run of live_orders.sql (13 Nov, 11:45) – board rebuilt from today's Access data

James ran `live_orders.sql` in SSMS (Results to Text, tab-delimited) and uploaded the output: 741 WOR, 3,880 SOH, 781 POH and 8,626 SMR rows, plus the CHECK as-at line. **It built first time; the parser needed no changes.** The output is kept in the scratchpad (`in_13nov/lo/`), not git.

| | 4 Nov | 13 Nov |
|---|---|---|
| Works orders on the board | 731 (250 top level) | 703 (260 top level) |
| Green / amber / red | 170 / 291 / 270 | 169 / 261 / 273 |
| Hours | 11,103.2 | 8,125.0 |
| WO suggestions | 145 | 118 |
| Overdue WOs | 135 | 99 |
| SO lines more than 60 days late | 1,508 | 1,557 |
| No BOM / no route | 9 / 10 | 51 / 52 |

- Between the two runs, 204 works orders were opened and 232 closed.
- **No BOM / no route rose because master data is still the 4 Nov mapped set.** The parts created since 4 Nov (new GA numbers, PROTOS, SUB… subcontract codes) aren't in it. **This is not a fault.**
  - Every refresh must use the current ZSDIITM / BOM / route set: the next migration extract, or X3 after go-live.
  - Otherwise new parts show no hours.
- **Against Dave's sheet:** 49 of his 220 rows are still open; for all 49 the part matches, and for 43 the balance matches. The other 171 have closed since he saved it.
- **Email 8 (Dave + Rachael)** still quotes 4 Nov, so it goes with the 4 Nov files. The 13 Nov board is the live version to show them.

**Lesson:** a Live Orders refresh is only as current as its master data. Refresh LO_PRODUCTS / LO_BOMS / LO_ROUTES alongside the transactions.

**Simon's email (email 5):** this answers his report list of **13 Oct 2026**: 17 reports (REP-01–17) for himself, Sam and Ewa. Nothing newer has come from him.

### 22.14 Held emails sent (Fri 13 Nov, after the Outlook outage) – Simon's held back for a rewrite

| # | To | Sent | Attachments | Reply by |
|---|---|---|---|---|
| 1 | Selina | 13 Nov | – | Tue 17 Nov |
| 2 | Debbie (cc Selina) | 13 Nov | – | Tue 17 Nov |
| 3 | Marc (cc Charlotte) | 13 Nov | – | Wed 18 Nov |
| 4 | Dave + James Ryan | 13 Nov | `Estimating_to_X3_examples.xlsx`: one workbook with a Read me tab (Gift Card + IMPORT: summary, BOM, route, checks) | Fri 20 Nov |
| 5 | Simon (cc Ewa) | **Not sent**: being rewritten to quote his 13 Oct email, with his report list attached | `Simon_Foister_reports_for_Sage_X3.xlsx` | Fri 20 Nov |
| 6 | Acuity (Neil; cc Marc, Jim, Charlotte) | 13 Nov | – | Fri 20 Nov |
| 7 | Claire + Nick | 13 Nov | Rebate HTML + xlsx | – |
| 8 | Live Orders (Dave / Rachael) | 13 Nov | 4 Nov board, HTML + xlsx (matches the figures in the email) | Fri 20 Nov |
| – | Charlotte (finance only) | 13 Nov | Finance-only workbook | – |

**Lessons (James, 13 Nov):**
- **Never send a pile of raw files.** The first email 4 set was 12 files: Sage load .txt files plus four separate workbooks. It was cut to **one workbook with a Read me tab** that says what every tab is for.
- **Every attachment needs a short "what this is" paragraph in the email body.**
- **Machine load files (.txt) are for Acuity / TEST only, never for users.**
- **Send one version of a board.** Sending the 4 Nov and 13 Nov boards together would show the same people two versions.
- **A reply email must say what it's replying to** (the sender's own email and date) and map each item to the register / Jira reference, so the recipient knows what relates to what. Attach their own list back to them, with a column for their answer.
- Dave's auto-reply: off 13 Nov, back Mon 16 Nov.

The register has been rebuilt (as at 13 Nov): REP-00, REP-05, REP-11–17, REP-22, REP-23, EST-01, EST-10 and LO-00 updated.

### 22.15 Finance's quantity-rebate provision workbook (14 Nov) – REP-23 widened to every rebate scheme (finance only)

Charlotte sent Finance's month-end **quantity rebate provision workbook**. It is **finance only**, so the customer names, rates and values are **not** recorded here, in Jira or in the register. The workbook is kept in the private finance folder.

**What it is:**
- One sheet per rebate customer (eight schemes, including the partner scheme and its referral bonus), plus a summary.
- Each sheet holds:
  - net sales by month, typed in by customer account;
  - the cumulative total for the scheme year;
  - a tier table;
  - the provision required;
  - the monthly movement.
- The summary carries every scheme, plus unreleased prior-year balances, to **one accrual nominal**.

**What it gives us:**
- **The full list of rebate schemes.** REP-23 widens from one partner to a single provision run that covers every scheme.
- **The typed monthly sales come from the sales ledger.** The partner sheet's four month cells match our Access ledger extract **to the penny** (invoices less credit notes, ex VAT). So the typing can be replaced by a query: Access now, X3 after go-live.
- **It answers two partner-scheme questions:**
  - Finance includes two of the group's accounts, the pass-through account, and a third brand whose account is still "??". The Ireland and hearing-care accounts are not included.
  - The scheme year starts in September.

**Questions for Finance:**
- Scheme years differ by customer. Confirm each one.
- For each scheme, is the rate **banded** (each rate only on its band) or **retrospective** (the step rate on the whole year)? The sheets use both.
- One tier table has a lower rate in its first band than in its second.
- One customer's band formulas don't match its own tier table (no effect this scheme year).
- One summary row is typed in, not linked to its sheet.
- Two accounts are marked "Less VAT".
- Two further customers are noted but have no sheet.
- What happens to the prior-year balances (release or settle)?
- REP-22's 6% scheme isn't in this workbook.

**Next:**
- James runs `quantity_rebates_sales.sql` (read-only, private finance folder), so every typed month can be reconciled to Access.
- Then we build the provision run: one parameter table per scheme, the same sheets and summary, and the movement for the journal.
- This lesson goes with the others: **finance rebate data stays in the private folder, whatever the scheme.**

**14 Nov, reconciled.** James ran `quantity_rebates_sales.sql`. We compared every monthly sales figure typed on Finance's workbook (Jan–Oct 2026) with the Access sales ledger (invoices less credit notes, ex VAT).
- **Where a cell holds a straight ledger figure, Access matches to the penny:** 115 of 137 typed cells. The scheme-year totals carried forward from 2025 also match exactly.
- **The other cells are of two kinds:**
  - deliberate adjustments in formulas (a rebate credit note added back, "less VAT" deductions, prior-year moves, year-end deductions);
  - a few unexplained differences (one typo'd account code, one possible typing slip).
- **Accounts the workbook leaves out:** Access has accounts for the same customer groups that aren't on the workbook, some with material sales. They're listed for Finance to say in or out.

The finance-only check workbook (28 questions) is in the private finance folder only.

**Design rules to agree before the monthly sales come from the ledger:**
1. **Rebate credit notes must not reduce qualifying sales.** We need a way to identify them in Access and X3, e.g. a nominal code or a product.
2. **Adjustments need a reason that can be recorded.** Each exclusion or move becomes a rule or a logged manual line, not an edit inside a formula.
3. **Each scheme gets an explicit list of accounts.**

### 22.16 Rebates – where everything stands (14 Nov): REP-22 (Claire / Nick) and REP-23 + quantity rebates (Charlotte, finance only)

SDI has **three kinds of rebate**. They are separate, and each needs its own data rules:

| | REP-22 Rebate rolling report | REP-23 partnership rebate | REP-23 quantity-rebate provisions |
|---|---|---|---|
| Who | Claire Newall, Nick Garrish (Charlotte copied) | Charlotte (finance only) | Charlotte (finance only) |
| What | 6% on the sales of a fixed list of 22 goalpost / branded-bay parts, any customer, 12 rolling months | One key account's agreement: banded tiers, a bonus above a baseline, referral rewards | Finance's month-end provision for **every** customer rebate scheme, to one accrual nominal |
| Basis | **Invoice lines** (TBI_TBL × COR_TBL), month = order line's **customer due date** | Net invoiced (and collected) by account, group's financial year | Net sales ledger by account and month (invoices − credit notes, ex VAT), each scheme's own year |
| Proved | **To the penny** against Claire's November report (12 Nov) | Calculator agrees with every worked example in the agreement | **115 of 137** typed monthly cells = Access to the penny; carried-forward totals exact (14 Nov) |
| Built | `sagex3/reports/rebate/` (SQL, builder, web app port 8765) | `sagex3/reports/partner_rebate/` (calculator, model builder; generic) | Read-only SQL + reconciliation (private finance folder) |
| Sent | Write-up + HTML / xlsx to Claire and Nick, **13 Nov** | Email + finance-only model to Charlotte, **13 Nov** | Check workbook + covering note to Charlotte: **ready 14 Nov** |
| Waiting on | Claire: the HHA01 due-date move, the HHA-INSTALL credit / re-invoice, flat 6% as a separate agreement, the part list (other GA variants) | Charlotte: entity scope, pass-through share, baseline source, collected vs invoiced, above top band, settlement | Charlotte: 28 cell questions, account scope, method / year / tiers per scheme, rebate credit notes, prior-year balances |

**REP-22 in detail (not finance-only; names were already in this runbook):**
- The rebate is a flat 6%, paid to the retailer. It is **not** the per-customer rebate % in Access (CU_USRNUM1 is 0 for every customer on the report).
- The run date sets the 13-month window. The month basis can be `due` (default; matches Claire), `invoice` or `order`.
- The web app keeps every run.
- The two line differences don't change the totals. Both are with Claire (email 7).
- Charlotte has been asked whether this 6% is accounted for outside the quantity-rebate workbook, because it isn't in it.
- **X3:** the same logic on X3 invoice lines, through the API app or a request. Prove it against the Access run first.

**Quantity rebates (generic: the detail is in `finance_private/REBATES_FINANCE_NOTES.md`):**
- **Eight schemes in Finance's workbook:**
  - one flat-rate scheme;
  - banded tier schemes with different scheme years;
  - one scheme that steps retrospectively at year end;
  - the partnership scheme and its referral bonus.
- The summary also carries unreleased prior-year balances.
- **Access already holds a per-customer rebate % (CU_USRNUM1).** For the flat-rate scheme it is set to that scheme's rate, and the daily invoiced-sales view nets it off. Charlotte is asked whether every flat rate should be held that way. In X3 that becomes a customer field or a price / discount structure.
- **What the reconciliation found:**
  - deliberate formula adjustments: a rebate credit note added back, "less VAT" deductions on two accounts, prior-year moves, a year-end deduction, one reversed sale;
  - slips: a typo'd account code, one month typed £26.7k high on one scheme;
  - accounts of the same customer groups missing from the sheets (one is material).
- **The covering note:** one attachment only, the check workbook. Charlotte already has her own workbook and the partnership model.
  - Five sections: adjustments, slips, account scope, rules per scheme, balances and the 6% scheme.
  - The open partnership questions from 13 Nov are repeated.
  - It asks for a 30-minute walk-through, or answers in the workbook's Answer column.

**The provision run to build (after Charlotte's answers), REP-23:**
1. **One parameter table per scheme:** account list, scheme year, method (banded or retrospective), tier table, caps, bonus or baseline, referral rules.
2. **Monthly sales from the ledger:** Access SL_TRANSACTIONS now, X3 invoices after go-live. Rebate credit notes are excluded, and adjustments are logged as rules or manual lines with a reason.
3. **Output in Finance's own layout:** a sheet per scheme and the Summary, with provision required, the monthly movement for the accrual journal, prior-year balances, and a checks tab listing unclassified items.
4. **Finance only:** private folder now. In X3, finance-only rights and an accrual account the AMs can't see, kept off the AM sales report.

**Lessons (rebates):**
- **Prove each report against the user's own figures, cell by cell, before automating.** Typed sheets hide judgement calls (credit notes added back, VAT taken off net figures, year-end deductions). Each becomes an explicit rule.
- **Rebate credit notes must not reduce the sales a rebate is calculated on.** We need an identifier for them in Access and X3.
- **Check account scope against the ledger by prefix, not just the user's list.** Missing accounts can be material.
- **Finance-only rebate data stays in the private folder**, whatever the scheme: no names or figures in git, Jira, the register or emails to anyone but Finance.
- **A covering note sends one explained file**: never the user's own workbook back, and never raw extracts.

**14 Nov, provision check (REP-23, finance only).** We recalculated each scheme's October provision three ways:
1. from Finance's own typed sales;
2. from Access on a banded basis;
3. from Access on a retrospective basis.

**Results:**
- **(1) agrees with Finance's provision to the penny for every scheme.** The workbook's arithmetic is right.
- **(2) differs only through the formula adjustments and slips already listed.** Most of the difference is one scheme's adjustments.
- **(3) shows the real exposure is the method.** One scheme was settled retrospectively last year, but it is accrued banded during the year. Two other schemes' closed-year amounts are held on a banded basis, and retrospective settlement would roughly double them.

**Changes to the covering note:**
- An "In short" block at the top, with five priority questions and a reply-by date of **Wed 25 Nov** (so November can run in parallel).
- A provision-check section.
- The check workbook gains a "Provision check" tab.
- It is still one attachment.

**Lesson:** checking the inputs isn't enough. Recalculate the outputs under each plausible rule and say plainly whether the posted figure is right, and what would change it.

### 22.17 BEFORE THE NEXT RE-EXTRACT (week of 16 Nov) – checklist, so nothing from 12–14 Nov is missed

**Read this first on the day.** Every item below changed after the Run 4 extract of 4 Nov. Rule 1 still applies: live data, extracted on the day, every file rebuilt.

**A. On SDILive, before extracting (our own `migration.` objects only, never Access's tables):**
1. **Run the 12 Nov `sql/views_v2.sql`.** This is the change that gives **BISY** its agreed document numbers (19.13, agreed with Ethan):
   - Document (B) = `PT_PRIMARY`, the Access transaction number. It's unique and contains nothing made up;
   - SourceDocument (N) = the supplier's reference `PT_HEADER_REF`, falling back to `PT_HEADER_REF2` and then `PT_PRIMARY` if that's blank;
   - Comments2 = the PO number `PT_ORDER_NUMBER`, blank if there isn't one;
   - Line = 1 on every row.

   - **It also carries the 17 Nov sign fix** (vw_BICX_V2 and vw_BISX_V2): an INV with a negative open amount loads as MCRN, a CRN with a positive one as MINV. Without it the two MAR101 credit notes (£148,751.02) load as invoices again.

   **Check first** that the live `migration.vw_BISX_V2` on the server is the repo version. On 12 Nov the server view differed from `sql/views_v2.sql`, so compare before running.
2. **After running it, check:** `SELECT TOP 5 Document, SourceDocument, Comments2 FROM migration.vw_BISX_V2`. Document must be all digits, and no Document may equal its SourceDocument.
   - **Sign check:** `SELECT COUNT(*) FROM migration.vw_BICX_V2 WHERE InvoiceType='MINV' AND <open amount> < 0` must be 0 (same for MPAY / MCRN in vw_BISX_V2). On the 4 Nov data, MAR101 refs 5019602 and 5018410 must show MCRN.
3. `sql/add_new_accounts_to_xref.sql` only if new customers or suppliers have been created since 4 Nov. Its checks show how many were added.

**B. Extract (on the day):**
4. `rebuild/sql/extract_transactions.sql`: save the **whole** output. Its CHECK "as at" line sets the accounting date.
   - **Claire runs the Access Aged Debtors and Aged Creditors (detail and summary) at the same moment** as the extract; agree the time with her (asked 17 Nov). That removes the timing differences (£859,654 on creditors at Run 4).
   - **Before extracting, find why the 5 invoices dated 27–30 Oct were not in the 4 Nov extract** (AFB01, MUN01, TDG03, BWS01, KOM01; £55,342.05). Check them in this extract's BICY rows; 3 of the 5 customers weren't in X3, so check they're in the customer file too.
5. Products, BOMs and routes are re-extracted and rebuilt by `rebuild/run.py` **first**. New parts since 4 Nov exist: the 13 Nov Live Orders run found 51 works orders with no BOM / route in the 4 Nov set.

**C. Build (19.14):**
6. `scripts/run_transactions.py` **without `SWAP_BISY`**. `SWAP_BISY=1` was only for the old 4 Nov extract.
   - The accounting date defaults to the extract's own "as at" date, so there is no 31/10 hard-coding.
   - The build **stops** if any item is dated after it (the BRW500 failure).
7. Pass the run's own inputs, never the defaults:
   - `--bins <run>/extract/bins.txt`;
   - `--bom` = this run's rebuilt BOM set;
   - `--routes` = this run's rebuilt routes.
8. **BISY checks** in `build_bicy_bisy.py`: every Document is all digits and unique, none equals N, and Line = 1. On an old extract the build stops with "a Document is not an Access transaction number", which is correct.
9. BICY is unchanged: still the order number, with suffixes. Ethan has been asked about using ST_PRIMARY instead; **not changed**.

**C2. Works orders (YA004MFG): Live Orders questions 6–9, sent to Marc and Ethan on 16 Nov (22.26). Settle these before the works orders are loaded again:**
- **Q6, operations already done.** Today WOs load at the remaining quantity with **all** operations open, so hours already worked in Access show as still to do. Options: load the completed quantity per operation, or load only the open operations.
- **Q7, WO → SO link.** Can YA004MFG carry the originating sales order and line, so the customer date shows?
- **Q8, Access WO number.** Carry it in a reference field (MFGNUM is blank, so X3 renumbers).
- **Q9, made to date.** Load the original quantity plus completed, not just the remaining quantity (EXTQTY).
- **If there's no answer by the run,** build as now and record that these four are open. Don't guess field names.

**D. Before Ethan imports:**
10. **ACCCOD** from Claire's Customer_List_master column T (ASSIGNED → ID, EURO → EU, NON-ASSIGNED → STD): 279 of 303 coded. Before loading, Claire must decide the **4 merged-account conflicts** (MAR101, BOO102, DEL101, WHI102) and the **20 unmatched** (TEC109 has a balance, EUR, probably EU) – asked 17 Nov, by Wed 18 Nov. Then put it into YA004BPC column Q and reload customers **before** BICY.
10a. **Customers must load before the open items.** Ethan was asked (17 Nov) to fix X3's country set-up for the 6 customers rejected on addresses (MAR101, TEC105, UNI103, TEC100, PER101, DRE100: XPOSCOD / XSAT) before Thursday. **Check all 6 load**; if MAR101 fails, £1.12m of debtors misses again.
10b. **Suppliers:** Claire to supply VAT / SIRET for the 11 FR / ES suppliers (and BAL500's tax rule). SOG500, ECO500, BAL500's open items only load once the suppliers do.
10c. **CAP500 £22,500 "SAVINGS" journal:** direction still open with Ethan / Jim.
11. The aged debtors / creditors sign-off is compared **as at the extract moment**, not 31/10. Use the run's control totals.
   - Ethan to produce X3's aged debtors and creditors as a **summary by account** as well as the detail (YBALAGEHIST), for the extract moment.
   - Ethan to send the **import logs** for any item that doesn't load.
   - Re-run the private reconciliation (`scratchpad/ar_ap_signoff/`: parse_access.py, parse_x3.py, recon_sl.py, recon_pl.py, build_wb.py) on the new reports and extract. **The target: Access = loaded = X3, with only explained differences.**
12. The master-data fix lists (Run 3) are still to be cleared.
13. Send Ethan **every file** (rule 1e), and say this is the run with the new BISY document numbers.

**E. Other things waiting, not part of the migration run:**
- **Charlotte's self-refreshing rebate workbook (REP-23): BUILT 14 Nov.** Attachment 2 of her email; the builder `qr_work/build_provision_wb.py` is in the private finance folder.
  - It reproduces the October provision check for every scheme, to the penny.
  - Still to come: her answers, entered as settings.
  - It needs **read-only SQL access to SDILive for Charlotte's Windows login** (IT or Acuity).
  - Design:
    - a Sales tab refreshed from the ledger;
    - a Schemes tab with the rules (accounts, year, banded / retrospective, tiers);
    - her sheets and Summary by formula;
    - a Checks tab.
  - It must reproduce October's £-for-£ provision check before she gets it.
  - Finance only: Finance folder, never in git.
- **Live Orders:** refresh `LO_PRODUCTS` / `LO_BOMS` / `LO_ROUTES` from this run's rebuilt set.

**F. Git on James's PC: never check out this branch in `C:\ClaudeVision`.**
- On 14 Nov, `git checkout claude/eloquent-babbage-o9etz3` in the working folder swapped James's estimating code for `main`'s version and estimating stopped working. Nothing was lost; going back to his own branch restores it.
- The branch only **adds** `sagex3/` (plus three `.gitignore` lines). James's folder was on another branch with its own work.
- **On James's PC, `origin` is a different remote. This branch lives on the `jbg` remote.**
- Use a separate folder:
  ```
  git worktree add C:\ClaudeVision_X3 claude/eloquent-babbage-o9etz3
  cd C:\ClaudeVision_X3
  git pull jbg claude/eloquent-babbage-o9etz3
  ```
  Or unzip the update zip into that folder.

**Lesson:** before giving any git command for James's PC, ask which branch and remote his folder uses. Default to a separate worktree, never his working folder.

**14 Nov – self-refreshing provision workbook built (REP-23, finance only, private folder).**
- **What it is:** formulas only.
  - Paste the read-only query output on the Sales tab and pick the as-at month.
  - Settings for each scheme: year start, banded or retrospective, the month the previous year was settled, the date a new scheme began. Tiers and accounts (include Y/N) are settings too. Manual adjustments must carry a reason.
  - Output: Summary (provision, movement for the accrual journal, prior-year balances, checks) and Monthly in Finance's layout.
- **Proved:**
  - Recalculated in LibreOffice: October equals the provision check's ledger-based banded figures for every scheme, to the penny.
  - A pasted header or dashed line is ignored.
  - Changing the as-at month works.
- **Sent to Charlotte** as attachment 2, with the check workbook.
- **For Charlotte to refresh it herself:** her Windows login needs read-only access to SDILive (IT / Acuity). Until then, James runs the query.
- **Lesson:** build the tool so the user's answers become settings, not formula edits. Prove it against the agreed check before it goes out.

### 22.18 Status check (15 Nov): rebates (Finance), estimating import, Live Enquiry – what's done, what's waiting, and the gap

| Workstream | Built and proved | Emails | Waiting on | What we can still do before replies |
|---|---|---|---|---|
| Finance rebates (REP-23 + quantity rebates) | Check workbook (115 / 137 cells to the penny, provision check); self-refreshing provision workbook (= check to the penny) | Charlotte: **ready, 2 attachments, not yet sent** | Charlotte's answers (5 priorities by Wed 25 Nov); read-only SDILive access for her login | Nothing: the next step is her answers |
| Rebate report (REP-22) | Report + app (to the penny) | Claire + Nick: sent 13 Nov | Claire's 4 confirmations | – |
| Estimating import (EST-10) | Converter + web page; the real estimate = the Access route / BOM | Dave + James Ryan: sent 13 Nov (14 questions + examples workbook); Acuity B: sent 13 Nov | Their replies by Fri 20 Nov; Acuity on re-import / product-site | **A TEST load of the IMPORT test part, if James has import rights in X3 TEST** |
| Live Enquiry → opportunity (OPP-00..06) | **Not built.** There's no template from Acuity yet, and we don't have the Live Enquiry workbook | Acuity D (3 questions): sent 13 Nov. **Users: none sent. That's the gap.** | Acuity (Fri 20 Nov); the users' workbook and answers | **The users' email is drafted (13 questions), waiting on James to confirm who it goes to** |

**Live Enquiry facts already in hand:**
- The list is `K:\Estimating\Completed\Manual Estimates\Live Enquiry.xls`, sheet "Live Enquiries". Its columns include Customer, Drawing No., Job Description and Enquiry Received.
- `src/live_enquiry_collector.py` already gathers each enquiry's drawings into `K:\Estimating\Completed\AI Estimating\Live Enquiry\<drawing – description>`. If X3 SaaS can't store files, that folder is the fallback link for OPP-05.

**Next:** once the workbook arrives, build stage 1 in the same way as estimating:
- read the list;
- check each customer against X3;
- write the opportunity import file with checks.

Then go to the API once Acuity has given us the template and the access.

### 22.19 Rebate rolling report (REP-22): installation lines removed (Nick Garrish, 15 Nov)

**Nick's reply to the 13 Nov email:** "the only immediate thing I can see is there are some lines that refer to install which would need removing."

- **The install lines are part code `HHA-INSTALL M&M`, the only installation code on the list.** Claire's November report shows four lines (30, −72, +72, +72). Access holds two invoice lines (30 and 72) on invoice 5019204. Both come to 102 units at £135, so **£13,770.00**.
- **Done:**
  - removed from `rebate_parts.csv` (now 21 codes) and from the part list in `rebate_rolling.sql`;
  - the report's notes say why: the rebate is on goods only;
  - the web app follows the CSV automatically.
- **Result (12 months to Nov 2026, by due date):**
  - **sales £535,441.31** (was £549,211.31, −£13,770.00);
  - **rebate £32,126.48** (was £32,952.68, −£826.20, i.e. 6% of the install value).
  - The rebuilt report is in the scratchpad `rebate/live/out/`.
- This also settles the open "HHA-INSTALL credit / re-invoice" question from the 13 Nov email, because the line is no longer on the report.
- **Still open with Claire:**
  - the HHA01 M&M due-date move (Sep → Nov);
  - the flat 6% as a separate agreement;
  - whether the part list is complete (other 10932-00-GA variants);
  - whether the 6% is accounted for outside Finance's quantity-rebate provisions (asked of Charlotte).

**Lesson:** a report recreated from a user's copy reproduces their mistakes as well as their totals. Ask the users to read the line list, not just the totals.

### 22.20 Dave's Live Orders sheet re-analysed (15 Nov) – his two "game changer" notes; "Live Enquiry" means this sheet

**Correction:** when James says "live enquiry" for Rachael and Liz, he means **Dave's Live Orders sheet** (`Live_Orders.xlsx`). The 15 Nov upload is byte-for-byte the copy we built the board from, MD5 4a2406…. The opportunity work (Live Enquiry → X3 opportunity, OPP-00..06) is a separate thing and stays with Acuity. The draft users' email in 22.18 is **withdrawn** and won't be sent.

**What Dave's sheet holds:**
- **Live Orders:** 304 rows. Due date, customer date (a broken #REF! formula), WO, SO, part, description, drawing, REV, material status (typed), qty / booked in / balance, Metal / Joinery / Acrylics, tube req, comments, prog, and 23 department hour columns. Black "weekly break lines" separate the weeks.
- **WO Suggestions:** MRP-style.
- **BOM Report:** an example exploded BOM, with level, part, description, qty used, required, in stock, on PO, **PO due date** ("new thing"), on WO, BOM, route, mat cost, **mat cost each** ("new thing"), department, procurement.

**His two notes (cell comments):**
1. **E30, part code: "Apply a link from this cell that takes the user to the BOM report (as per tab 3). This would be a game changer for a lot of people in office and on shop floor. BOM to show stock of parts / if on order / due date of order."**
   - **Done.** The web board already opened each works order's exploded BOM on click.
   - **New (15 Nov):** in the Excel version, every part code on Live Orders is now a link to that works order's line on Exploded BOMs. All 703 were checked: each lands on the right works order.
   - **New columns on Exploded BOMs, so it matches his tab 3:**
     - Has route;
     - Department (Metal / Joinery / Acrylics, from the component's route);
     - Mat cost each (X3 standard cost, YITC);
     - Mat cost (required × each), with a total on each works-order line.
   - The cost file is optional: `--costs <YITC .txt>` on the builder, or `LO_COSTS` for the web page.
   - The board's totals are unchanged: 703 WOs, 169 / 261 / 273.
2. **H13, REV: "Highlight REV cell in red if the letter / number in this cell does not match the rev indicated on the GA of the drawing located in the production folder."**
   - **Not built.** It needs the drawing files on W:\Production, which this session can't reach.
   - **Plan:** a small read-only script on James's PC.
     - It lists the GA drawings (PDF) for each board drawing number, reads the rev from the file name (or from the title block if the names don't carry it), and compares it with the works order's REV.
     - Mismatches turn the REV cell red, with a "Drawing rev" column next to it.
     - The existing `live_enquiry_collector.py` already searches `W:\Production\<customer>` by drawing number, and the rev check reuses that search.
   - **Needed from James:** a file listing to learn the naming, from
     `dir /s /b "W:\Production\*-GA*.pdf" > ga_list.txt`.

**Also on Dave's sheet and already covered:** WO Suggestions; department hours (work-centre hours and load by week); the black week break lines (the board sorts by due date; week grouping is a display choice for LO-01). Comments, Prog and Tube req stay typed by Production (LO-01).

### 22.21 RULE (James, 15 Nov): drawing sources

- **TTi (prototype work):** the **Design** and **Prototype** folders.
- **AI runner:** the **Design** folder only.
- **Never** `W:\Production`.

(The AI estimating runner lives outside this repo copy. This is only a record of the rule.)

### 22.22 Estimating import and Live Enquiry – James's direction (15 Nov)

**Estimating import.**
- **How it works today (James):** Dave copies and pastes from his estimating sheet into an **import spreadsheet with macros**, runs a few macros, and "the database is updated".
- **What we've seen:** the `IMPORT.xls` we have (10 and 13 Nov copies, MD5 02f980…) **contains no macros at all**: no VBA project. So the macro spreadsheet is a **different file**, probably an .xlsm or an add-in.
- **Questions for Dave:** which file it is, and **which database its macros write to**. Sage X3 isn't live yet, so today it's presumably Access SupplyChain or X3 TEST.
- **Target:** the same flow into X3. The estimate goes through our converter (`est_to_x3.py`, proved on a real estimate) and comes out as X3's product / BOM / route import files. Stage 2 loads them through the API.
- **Needed:** a copy of the macro workbook. With it, its macros are read and their steps reproduced, so nothing Dave's process does is missed. This was already asked in email 4 (Q2–Q3); the copy of the file is the quickest answer.

**Live Enquiry → recreated in Sage X3 (opportunities).**
- **Approach (James):** understand the data Access SupplyChain holds for enquiries, then map it onto X3.
- **Step 1, done:** `sagex3/live_enquiry/live_enquiry_discovery.sql` is read-only (SELECTs only). It returns:
  - tables and views whose names point to enquiries, quotes, estimates, prospects, opportunities, projects or CRM, with row counts;
  - every column with such a name on any table;
  - 5 sample rows from the 15 largest candidates.
- **James to run it** (Results to Text, tab-delimited) and upload the .rpt.
- **Step 2:** map the fields found against X3's opportunity (customer / prospect, description, value, dates, probability, stage "Identified" → "Won or lost", project on a win). The X3 field names must come from Acuity's opportunity template (OPP-01, asked 13 Nov).
- **Step 3:** build the stage-1 converter, the same pattern as estimating: Access enquiries → X3 opportunity import file with checks. Then go to the API.

**15 Nov – first discovery result (`live_enquiry_discovery.sql`, 177 objects, 480 columns, 39 sample rows):**
- **Access SupplyChain has a CRM module:** views for sales opportunities, pipeline, outstanding estimates, prospects, contacts, campaigns, tasks and leads.
  - The opportunity view carries an estimate number, estimate value, probability, and prospect fields (character, date and number).
  - **But** the only CRM table by name is `CRM_LOOKUPS`, with 15 rows from 2014, and the MetaData.Enquiry* and Workspace.Quote* tables are empty. So the CRM may never have been used.
- **`ORD_HEADER`** (the order header) has `OH_PROBABILITY`, `OH_QUOTE_DATE` and `OH_ESTIMATE_DROP_DATE`. Quotes and estimates may sit on order headers.
- **Projects exist:** the `CST_PROJECT` views (estimated sales and costs, an "IsProspect" flag), `ASC_ORC_PROJECTS`, `UDEF_SALES_ORDER_PROJECT_NUMBER` and `UDEF_WOR_PROJECT`. These are relevant to won → project (OPP-04).
- **Leads:** `DLR_LEADUPDATE` (lead id, status, lost status).
- **`historical_quote_*`** (1,982 estimates; materials, operations, labour; built May–June 2026) are **our own AI-estimating history tables** (paths `C:\ClaudeVision\src\output…`). They come from the manual estimate files. They're not Access's enquiry data, but they're useful for estimate values.
- **Next:** `live_enquiry_discovery_2.sql` (read-only). For those objects it gives:
  - real row counts;
  - full columns;
  - view definitions;
  - quote counts on ORD_HEADER by year;
  - recent rows.

  That shows whether the CRM / quotes are actually used, or whether the live enquiry process lives only in the K: workbook.

**15 Nov – follow-up result (`live_enquiry_discovery_2.sql`): enquiries are NOT held in Access.**
- **0 rows:**
  - sales opportunities (header / detail);
  - pipeline (current, analysis);
  - outstanding estimates (header / detail);
  - the CRM estimate report;
  - contact history;
  - leads (`DLR_LEADUPDATE`);
  - `ORD_HEADER`, so there are no quotes on order headers.
- **So the Live Enquiry pipeline exists only in the `K:\Estimating\Completed\Manual Estimates\Live Enquiry.xls` workbook. That workbook is the source to map onto X3 opportunities.**
- **What Access does hold around it (the master data the opportunity needs):**
  - **Accounts:** `AA_CRM_ACCOUNT_VIEW` has 1,034 rows: code, name, account manager / analysis (e.g. "Other – N. Garrish"), status, address, phone, email, credit limit. `AA_REP_CRM_PROSPECT_LIST_VIEW` has 517. These map to X3 customers (migrated) and **prospects** (for enquiries from non-customers).
  - **Contacts:** `AA_CRM_CONTACTS_SIMPLE_VIEW` has 14,419.
  - **Projects (Sage costing, `CH_*`):** 2,627 projects, codes **400000+** (e.g. 400000, 402591). Each has a name, customer (`CH_ACCOUNT`), status, type (e.g. PROTO), start / deadline / completed dates, estimated and actual sales and costs, and an IsProspect flag.
    - Sales-order lines carry the project (`COR_PROJECT`; `UDEF_SALES_ORDER_PROJECT_NUMBER`, 17,286 order / project pairs).
    - `UDEF_PROJECT_DETAIL` (13,611) links project → sales order → part / drawing.
    - `UDEF_WOR_PROJECT` (2,627) links project → GA drawing → value.
    - `ASC_ORC_PROJECTS` holds 11 distinct project codes on works orders.
  - **This is today's "won → project number".** In X3 it becomes the project / financial dimension created on a win (OPP-04). Its numbering (400000+) and fields are what Acuity's design has to carry.
- **Needed:**
  1. a copy of `Live Enquiry.xls`;
  2. who creates the project number in Access today, and at what point (on a win, or at enquiry?).

**15 Nov – CORRECTION (James): "Live Enquiry" IS the Live Orders sheet.** There is **no** `K:\Estimating\Completed\Manual Estimates\Live Enquiry.xls`. That path came from the July collector's example config and was wrongly treated as a real file. **Stop asking for it.**
- The task is to recreate **Dave's Live Orders sheet** in X3, mapped from the Access SupplyChain data. That's the work in 22.6 / 22.11 / 22.13 / 22.20.
- The two `live_enquiry_discovery` queries were a detour. They aren't needed for Live Orders, but their facts stand: no CRM / opportunity data in Access, and 2,627 Access projects.
- **Lesson:** use James's names for things. When a name is ambiguous, check the conversation before trusting old config files.

**Live Orders: Access source → X3 (the map for Acuity; X3 table names to be confirmed in their reply to C15):**

| Dave's column | Access SupplyChain today | X3 |
|---|---|---|
| Due date | `ASC_WOR_TBL.WOR_DATE_SCHED` (works-order scheduled date) | Works-order end date (MFGHEAD / MFGITM) |
| Customer date | `WOR_SALORD` → sales-order line due date (`vw_SOH_V2`); Dave's own formula is `#REF!` | Originating sales-order line (SORDERQ) requested / ship date |
| WO Num / SO Num | `WOR_ORDER`, `WOR_PARENT_ORDER`, `WOR_SALORD` | WO number; originating SO and line |
| Part code, Description | `WOR_ITEM_ONLY` → product master | ITMMASTER (code, description 1) |
| Drawing, REV | Part code; `WOR_ITEM_REV` | Product code / description 2 (rev, as migrated) |
| MATERIAL STATUS | Worked out: BOM × balance against stock (`vw_SMR_V2`), open POs (`vw_POH_V2`) and works orders. Today it's typed free text | WO material lines (MFGMAT): allocated / short, PO lines (PORDERQ) with due dates → RAG |
| QTY / Booked in / Balance | `WOR_ORIG_QTY` / `WOR_AMD_QTY`, `WOR_GOOD_QTY`; balance = qty − good | WO planned / completed / remaining (MFGITM) |
| Metal / Joinery / Acrylics | Route work centres (mapped LASM→MMAC002 etc.) | Work centres on the WO operations (MFGOPE) |
| LASM … PACP (23 hour columns) | Route run time × balance (+ set-up) per work centre | Remaining operation time per work centre (MFGOPE) |
| WO Suggestions | Uncovered sales-order lines for made parts | MRP suggestions (X3 MRP) |
| BOM Report (stock / on PO / PO due / on WO / cost) | Exploded BOM against stock, PO and WO; cost from YITC | BOM (BOMD) explosion with stock (STOCK), PO lines, WOs; standard cost |
| Tube req, Comments, Prog | Typed by Production (not in Access) | X3 user fields on the WO, or kept on the board side (LO-01) |

**15 Nov – "Live_Orders.shopfloor.xlsx".** This is byte-for-byte the same file as Dave's `Live_Orders.xlsx` (MD5 4a2406…), the fourth copy received.
- **New fact from its properties:** created by **"Crystal Decisions"** and last saved by David Wright on 26 Oct 2026, 09:16. So today's sheet is a **Crystal Reports export from Access**, which Production then edits by hand: material status, comments, Prog, tube req, the colours and the week break lines.
  - The Crystal report file (.rpt) behind it holds the exact Access tables and formulas. If it can be found on the network, it confirms the source of every column.
- **The 13 Nov Live Orders email went to Rachael and Liz** ("Hi Rachael, Liz"), not Dave and Rachael as earlier entries say. It was the 4 Nov board with 12 questions, replies due Fri 20 Nov.

### 22.23 Dave's original request (26 Oct, to James, cc Rachael) – and the Monday copy-over

> "This is probably the most important report we will need from SAGE, which will produce the Live Orders (Production Plan). I have attached a copy of the current one we use which **Rachael has to manually copy over every Monday into a new Live Orders for the week**. Can we link this to SAGE as a **live document, so all the manual work is taken away**. Live Orders (tab 1), WO Suggestions (tab 2), BOM Report (tab 3). This email is only my initial thoughts… will need a few meetings to figure out the details." – David Wright, Head of Estimating & Purchasing

**The requirement in his words:**
1. A live document from Sage, not a weekly copy.
2. No manual work.
3. The three tabs.
4. Meetings to settle the details (LO-01).

**Built 15 Nov: the Monday copy-over is gone.** `build_live_orders.py --carry <last week's sheet>` (or `LO_CARRY` for the web page) reads Production's typed columns and puts them on the new board against the same works order:
- Comments, Prog and Tube req;
- Production's typed material note.

It reads either Dave's own sheet or a board that Production has edited and saved.

- **Tested:**
  - from Dave's sheet, **45 works orders** got their notes on the 13 Nov board (of the 49 still open);
  - from that board saved again, the same 45 came through, so the round trip loses nothing;
  - the part-code → BOM links (703) are unchanged.
- **So the weekly cycle becomes:** refresh the board (or run the query), and last week's notes come across by themselves.
- **In X3:** the same notes become user fields on the works order (question 7 to Rachael and Liz), so they stay with the order.

### 22.24 Emails ready for Monday 16 Nov: Ethan + Dave (estimating TEST load) and Ethan (Live Orders on X3 data)

These are saved in the scratchpad `outbox_16Nov/` (not git).

**A. Estimating (to Ethan and Dave, cc James Ryan and Neil). Decision (James, 15 Nov): don't wait for Dave's macro sheet.**
- The converter's files use the migration's own templates and match Access on a real estimate. The macro sheet is now only a cross-check.
- **Ethan loads two real estimates into TEST:**
  - Dave's IMPORT part: product, 14 BOM lines, 30 operations. The parent IMPORT already exists, with a manual routing.
  - The Gift Card Header: 8 BOM lines and 9 operations, identical to the migrated ones.
- **The load answers Acuity Q6 and Q7 directly:** what re-importing an existing product, BOM or route does, and whether a works order can be raised for IMPORT straight away (product-site).
- **Dave:** the macro workbook as a cross-check, and 30 minutes on screen with the TEST load. Questions 10–13 still stand.
- **Attachments:**
  - `Estimating_X3_TEST_load_files.zip`: 5 load files (CRLF) plus a read-me, for Ethan;
  - `Estimating_to_X3_examples.xlsx`, for Dave.

**B. Live Orders (to Ethan, cc Neil and Dave).** An export from TEST so the board runs on X3 data. Section C of email 6 in practice. It asks for:
1. open WOs with the originating SO / line;
2. WO operations;
3. WO materials (required, allocated, short);
4. open SO lines;
5. open PO lines with expected dates;
6. stock.

**Questions in it:** do the Run 4 works orders (721) and the WO → SO link exist in TEST; three WO user fields (Comments, Prog, Tube req); has MRP run.
**Attachment:** the 13 Nov board.

**Live Orders: what's understood and what isn't.**
- **Understood and proved:** every column's source and logic, against Dave's sheet.
- **Still open:**
  - Production's rules: the 12 questions to Rachael and Liz, due Fri 20 Nov;
  - the REV drawing folder (Dave says production folder; to confirm with James);
  - the Crystal report behind the sheet;
  - work-centre capacities;
  - the X3 side, which Ethan's export answers.

**16 Nov – Finance's cell notes read; the email and attachments are rebuilt (REP-23, finance only, no figures here).**
- Finance's workbook carries **cell comments** that explain most of the differences:
  - deferred sales moved to the right month;
  - VAT on one country's invoices taken off;
  - rebate credit notes (a conference credit, and a credit that released prior-year balances);
  - one sale left out because it wasn't paid;
  - one scheme's year-end retrospective correction.
- **The 14 Nov check had read the values and formulas but not the comments.** That raised questions the notes already answered.
- **Now:**
  - 15 of the questions are marked answered, each with Finance's own note;
  - the provision workbook carries those adjustments, each with its reason;
  - the gap left is small and itemised;
  - one final email replaces the 14 Nov draft.
- **Lesson:** when checking a user's workbook, **read the cell comments first**. They're the user's own explanations. Never ask a question their workbook already answers.

**16 Nov – SENT to Charlotte (finance only):** the quantity-rebate email with two attachments (the check workbook with 33 questions, 15 answered by her own notes; the provision workbook). Reply due Wed 25 Nov. Next: a full November run on 1 Dec and a side-by-side with her November.

### 22.25 Estimating converter – how it runs, and embedding it in the estimating portal (16 Nov)

**Full technical write-up:** `sagex3/estimating/README.md`. It's the reference for James's estimating-portal build.

- **Restart (16 Nov):** estimating is now worked from **Tim's original estimate only** (12539-04-GA (0359869) Gift Card Header rev B, 1 Sep 2026, quantity 40). The file is identical to the 13 Nov upload.
  - **Fresh run:** `the Gift Card Header part (existing): BOM 8 lines, route 9 ops, 0 stop, 0 warn`.
  - The BOM and route `.txt` are byte-identical to the 13 Nov run.
  - **No ZSDIITM:** the part already exists in X3. A product file is only written for a new part, as with Dave's IMPORT test part before.
- **The email to Dave, Tim, James Ryan, Ethan and Marc (16 Nov, James's wording) has three attachments:**
  1. Tim's original `.xls`;
  2. `Tim_GiftCard_estimate_to_SageX3.xlsx`: Read me, Estimate → X3 line by line, BOM file, Route file, Checks;
  3. `Tim_GiftCard_SageX3_import_files.zip`: BOM and route `.txt` plus a read-me.
- **It asks for:**
  - **Tim:** check the conversion; is CR4 right?
  - **Dave:** check the conversion; send the import macros (Alt + F11 shows which file holds them).
  - **Acuity:** load in TEST, BOM then route; what does re-import do to an existing BOM / route (replace, add or reject); send logs and screenshots.
  - A 30-minute TEST walk-through with everyone; done by Fri 20 Nov.
- **How it runs:**
  - `est_to_x3.build(est_path, out_dir, products_path, parent, category, rev_in_code, sheet_material)` returns `{code, new, bom, ops, stop, warn, files, checks}`;
  - the same call from the command line;
  - or the `est_app.py` web page (port 8766: `POST /run`, `GET /run/<id>`, `/zip`).
- **Needs:**
  - Python 3.10+ with openpyxl;
  - LibreOffice for `.xls` estimates only;
  - the current X3 product list (ZSDIITM file or an X3 product export);
  - `migration/rebuild/common.py` and `work_centres.csv`, kept in the same layout.
- **Portal embedding:**
  - call `build()` from a background task;
  - show READY / NOT READY and the checks;
  - offer the `.txt` files only when `stop == 0`;
  - warn when the part already exists (Acuity B6);
  - keep every run;
  - stage 2 = the X3 API.
- **Correction:** with STOP checks, the load files **are still written** (so the user can see what was read). The result is NOT READY and the files must not be loaded. The 16 Nov README.txt in the converter zip said STOP prevents writing; that was wrong, and README.md replaces it.

**16 Nov – estimating emails (James to send):**
1. **To Dave, James Ryan, Tim, Ethan and Marc:** Tim's Gift Card Header converted. It asks for:
   - a check of the conversion (Tim, Dave);
   - CR4 for sheet steel (Tim);
   - Dave's import macros (Alt + F11);
   - the TEST load and re-import behaviour (Acuity);
   - a walk-through by Fri 20 Nov.
2. **To Dave (cc James Ryan): where "Send to Sage X3" will live.**
   - **Option 1, recommended:** the estimating portal runs the converter. It shows READY / NOT READY with checks by cell and keeps every run. It sends straight to X3 once the API is available.
   - **Option 2:** a "Send to Sage X3" button in the estimate template. The recommended form is a short macro that sends the estimate to the portal, so the rules stay in one place. Python on every PC, or rewriting the rules as macros, are not recommended.
   - **Asks:**
     - the trigger (quoted, won or ordered) and who presses the button;
     - Excel, the portal, or both;
     - the macros;
     - template changes (a Material column on sheet steel, a code column on other sheet).

### 22.26 Live Orders – focus on the Sage X3 piece (James, 16 Nov)

**Decision:** we are **not** replacing Rachael and Liz's sheet now. The follow-up email to them is dropped. The focus is **how Sage X3 delivers Live Orders**.

**Approach:** standard X3 first, then fill the gaps. Acuity confirm, for each of Dave's columns, which standard X3 screen or report covers it. They demo those screens, and propose how to deliver anything X3 doesn't cover (inquiry, report, WO user fields, or an export).

**For Acuity (Ethan, Neil, Marc; cc Dave):**
- `LiveOrders_requirement_to_SageX3.xlsx` takes every column of Dave's three tabs (Live Orders, WO Suggestions, BOM Report). For each it gives: what the column means; the Access source today; the X3 data; a possible standard X3 screen (ours, to confirm); and two answer columns for Acuity.
- Dave's current sheet goes with it.

**The SDI-built board (live_orders_app) stays as:**
- the reference for what each column means;
- the fallback for any gap X3 can't cover.

It isn't a replacement for Production's sheet now.

**16 Nov – Live Orders: Production's sheet reconciled automatically and mapped onto the X3 templates (James's direction: keep the work, make it useful to Acuity).**
- **`sagex3/production/live_orders/reconcile_dave.py`** is read-only. It compares Production's sheet (Dave's Crystal export of 26 Oct) with the Access extract nearest that date (4 Nov), works order by works order and column by column. It then traces every column to its Access source and to the X3 import template it was loaded with (YA004MFG, YA004SOHPJ, YA004POH, YA004SMR, ZSDIITM, ZSDIROU2, YA00408BOM).
- **Output: `LiveOrders_reconciliation_and_SageX3_mapping.xlsx`.** Tabs: Read me, Findings, Column map, By works order, Dept hours, Not open.
- **Results (102 of 220 works orders still open in both):**
  - part 102 / 102;
  - quantity 102 / 102;
  - balance 98 / 102 and booked-in 98 / 102 (made since);
  - sales order 98 / 102 ("Stock" = none);
  - due date 76 / 102 (25 of the 26 rescheduled later);
  - Metal / Joinery / Acrylics 63 / 102 (definition);
  - department hours: 297 of 334 work-centre lines agree where both have hours.
- **Gaps found between Production's sheet and X3 as loaded:**
  1. **Department hours:** the sheet uses each WO's own open operations. YA004MFG loads WOs at the remaining quantity with **all** operations open, so hours already done would show as still to do.
  2. **WO → SO link not loaded**, so there's no customer date.
  3. **Access WO number not carried** (MFGNUM blank; X3 renumbers).
  4. **Made-to-date not carried** (EXTQTY = remaining).
  5. **REV:** blank on 757 of 769 Access WOs; typed by Production. In X3 it's on the product only.
  6. **Notes and material status are typed:** they need WO user fields, or a calculation from WO materials.
- **Email to Marc and Ethan (cc Neil, Dave):** is there a process in Sage X3 today to provide this report, with the full explanation and the two attachments? It replaces the 22.26 requirement-only workbook.

**16 Nov – Live Orders process written up so both workbooks can be re-created (`sagex3/production/live_orders/README.md`).**
- **The board** (`SDI_Live_Orders_<date>.xlsx`, the "example of the target") comes from `build_live_orders.py`: extract + products + BOMs + routes (+ `--costs`, `--dave`, `--carry`).
- **The reconciliation** (`LiveOrders_reconciliation_and_SageX3_mapping.xlsx`) comes from `reconcile_dave.py`: Production's sheet + the extract nearest its date + the same master files.
- **Inputs used on 16 Nov:**
  - extracts: 4 Nov pm (`extract_transactions.txt`) for the reconciliation, and 13 Nov (`live_orders.sql` .rpt) for the board;
  - master files: the 4 Nov pm mapped set (BOMs, costs), with Ethan's 5 Nov fixes for products and routes.
- **Fixed:** the Findings tab had been added to the sent workbook by a one-off script, so a re-run would have left it out. It's now generated inside `reconcile_dave.py`, from the comparison itself, including the REV count over all 769 open works orders.
- **Proof:** re-running both commands on the original inputs reproduces every tab and row of the two workbooks as sent. The only difference is that the Findings text is now generated, with no fixed dates.
- **Lesson:** every tab of a deliverable must come from committed code, never from a one-off edit, so it can be re-run.

**16 Nov – Live Orders email SENT to Marc and Ethan (cc Neil Morphew, Dave Wright).**
- **Subject:** "Live Orders – how Production's report works today, reconciled to Access, mapped to Sage X3, and what we need from you".
- **Content:** how it works today; the three parts; the reconciliation; the mapping to X3; the example of the target; the six gaps; 12 questions (report 1–5, migration load 6–9, set-up / demo 10–12).
- **Attachments (3):** LiveOrders_reconciliation_and_SageX3_mapping.xlsx; Live_Orders (Dave, current sheet).xlsx; SDI_Live_Orders_2026-11-13.xlsx.
- **Correction (checked against the email as sent):** the sent version has **no reply-by date**, and nothing asks for Q6–9 sooner. It also doesn't say that no import is needed, that the after-go-live data comes from X3 itself, or that gaps 1–4 only affect the works orders migrated as open. A short follow-up was drafted to cover these, with a reply by Fri 27 Nov and Q6–9 before the migration run. Q6–9 are on the 22.17 re-extract checklist (C2).
- **Still open on our side:**
  - Dave: which drawing folder to use for the REV check;
  - Production's own rules: call-off list, sub-assembly rows, old overdue orders, capacities;
  - how "live" the report must be, and printing.

**16 Nov – Live Orders follow-up SENT to Marc and Ethan (cc Neil, Dave), as a reply on the same thread.**
- **Says:** Live Orders is a **view**, not a new import. Every figure comes from data X3 will hold:
  - at go-live, from the migration files (YA004MFG, YA004SOHPJ, YA00408BOM, ZSDIROU2, YA004SMR, YA004POH, ZSDIITM, YITC);
  - after go-live, from X3's own transactions, with the **estimating import** supplying BOMs and routes for new parts.
- **Gaps 1–4** (hours, customer date, WO number, made-to-date) affect **only the works orders migrated as open at go-live**. They are fixes to YA004MFG, not a new import, but they matter on day one.
- **Gaps 5–6** (revision per WO, Production's notes) are ongoing and need user fields on the works order.
- **What we need:** the YA004MFG fixes (questions 6–9), user fields, the standard view (or a proposal), capacities / MRP in TEST, and a demo with Dave.
- **Reply by:** questions 6–9 by **Wed 18 Nov** if possible (re-extract this week); everything else by **Fri 27 Nov**.
- **Lesson:** questions pasted from an email can lose their numbering. Refer to a question by its number **and** its heading or wording.

**16 Nov – estimating emails SENT (James confirmed):**
1. To Dave Wright, James Ryan, Tim, Ethan and Marc: Tim's estimate converted into the Sage X3 BOM and route load files.
2. To Dave: building the converter into the estimating portal and/or a spreadsheet (22.25).
- **Still to send:** the rebate reply to Nick (cc Claire, Charlotte): install line removed, now £535,441.31 sales and £32,126.48 rebate (22.19).
- **Still to do, in order:** Simon's email, then Claire's and Debbie's messages.

**16 Nov – rebate reply SENT to Nick Garrish (cc Claire Newall, Charlotte Blackwell).**
- **Says:** the install line (HHA-INSTALL M&M, £13,770.00) is removed from the part list, so the rebate is on goods only.
- **New figures, Dec 2025 – Nov 2026:** £535,441.31 sales and £32,126.48 rebate at 6% (was £549,211.31 and £32,952.68).
- **Attachments:** SDI_Rebate_Rolling_2026-11.xlsx and .html, each explained in the email.
- **Three questions to Claire, reply by Fri 20 Nov:**
  - the HHA01 72-unit order re-dated to 9 Nov;
  - whether 6% is paid to Morrisons under a separate agreement;
  - whether the 21 codes are complete (other 10932-00-GA variants).

**16 Nov – Simon's email SENT (to Simon Foister, cc Ewa).**
- **What it is:** a reply to his 13 Oct list. All 17 reports are on the register as REP-01 to REP-17, each with its Jira ticket.
- **Attachment:** Simon_Foister_reports_for_Sage_X3.xlsx. It has a Read me tab and a "Your 17 reports" tab with a "Your answer" column.
- **Reports:**
  - 10 look standard (REP-01–04, 06–10, 13): Acuity confirming, then we test with Simon;
  - 6 need his definition (REP-11, 12, 14–17). REP-14 (Production vs Proto Live) is the most important, because Live Orders needs the same split;
  - REP-05: export invoice samples from Ewa.
- **Reply by Fri 27 Nov** (moved from 20 Nov in the attachment).
- **Next:** Claire's and Debbie's messages from last week.

**16 Nov – Claire's year-end email (11 Nov, to all staff) and Debbie's reply (13 Nov).**
- **Claire's dates and rules:**
  - Access SupplyChain has a hard cut-off on **21 March 2027**, and the audit must finish before then;
  - hard customer-invoicing cut-off at the end of December: everything delivered is invoiced in Access;
  - Finance work through the holidays. Anything not processed in Access before the final extract is processed twice (Access for the year-end audit, then X3).
- **What this means for the go-live run:** the final extract (31 Dec) loads whatever is open in Access. **1,557 open SO lines are due more than 60 days ago** (13 Nov run); they need invoicing or closing, or they migrate as open orders.
- **Reply to Claire SENT (cc Charlotte, not reply-all; James confirmed 18 Nov).** It offers weekly read-only Access lists (old open SO lines, delivered not invoiced, receipts with no PO / open POs, subcon not booked in) and asks for the last invoicing time on 31 Dec. Only the old-SO-lines list exists today.
- **Debbie** gave the three Access menu paths and offered a call. Reply drafted: a 20-minute call Tue 17 / Wed 18 Nov, with screenshots taken on the call.

**16 Nov – Sage X3 standard screens for these reports (Sage online help, v11 / v12):**
- **Delivered not invoiced (REP-19):** Sales > Inquiries > Deliveries > Delivery list (CONSCSD) / Delivery lines (CONSCSF), "Not invoiced" filter; Deliveries by period; Invoices to be issued (FUNAUTFAE) for the month-end accrual.
- **Outstanding SOs (REP-07):** Order lines inquiry (CONSCSP); Sales order status report SLSSTAT.
- **Received not invoiced:** List of receipts (CONSCPR) with the "Not invoiced" tick box; Receipt lines (CONSCPS); FUNPTH accrual. Part-received lines are a known weak spot.
- **Subcontract not booked in:** Manufacturing > Inquiries > Subcontract (CONSSST); Purchasing > Subcontract lines (CONSSSC).
- **SDI MRP by operator (REP-18):** only partly standard. There's a shortage inquiry and MRP results, but **no standard filter by the user who entered the order**, so it's likely a custom inquiry. Ask Acuity.
- **James has admin access to the training site (sdi-displays-trn)** and checks each screen there (the menu search box takes the function names).
- **Lesson:** check function codes against the help URL before quoting them. The first list gave two wrong codes (CONSSCD / CONSSCF for CONSCSD / CONSCSF).

**16 Nov – Sage X3 screens guide for Debbie started (`sagex3/user_guides/x3_screens/`).**
- **What it is:** James captures each screen on the training site (sdi-displays-trn, X3ERPV12 / SDIMIG, Super administrator), **five at a time**. `screens.json` tracks all 13 screens and their status. `build_guide.py` builds the Word guide: per report, the Access path today, the X3 path and code, numbered steps, screenshots, and a "What to check" table.
- **Batch 1 (16 Nov):**
  - Delivery line list (CONSCSF), Shipments by period (FUNGRHSDH1) and Order lines (CONSCSP): selection screens captured;
  - the Sales invoice entry screen (GESSIH) was sent as "Invoices to be issued", but **it's the invoice entry screen**. Invoices to be issued is FUNAUTFAE, a Finance closing process, and still to find.
- **Seen on the screens:**
  - Start and End dates are mandatory (default about 3 months);
  - every enquiry has an Excel / CSV export;
  - Shipments by period has Memo / Recall, a saved selection;
  - Sales > Enquiries > Orders also holds List of orders (CONSCSO) and Orders per period.
- **Still to capture:** a results screen for each; Sales order status; Delivery list; Invoices to be issued; List of receipts; Receipt lines; Subcontract; Shortage; MRP results; Requester.
- **Then:** Marc validates (email drafted), then the guide goes to Debbie.
- **Open:** does Debbie have a login to the training site?

**16 Nov – the Sage X3 user guides redesigned (James: "an impressive document").**
- **`annotate.py`** crops each screenshot to the Sage X3 frame (no browser bars) and draws numbered red callouts on the boxes to set.
- **`build_guide.py debbie|claire`** builds a designed Word guide:
  - a cover page, then "At a glance" (Access report → X3 screen → ready / being confirmed) and "Before you start";
  - one chapter per report: a Today-in-Access / In-Sage-X3 panel, steps numbered to match the callouts, the marked screenshot, a tip, and a "What to check" table.
- **Debbie (7 pages):** Delivered not Invoiced; Outstanding Orders; SDI MRP (being confirmed).
- **Claire (8 pages):** Delivered not invoiced; Received not invoiced; Invoices to be issued (being confirmed); Subcontract (being confirmed).
- **Screenshots sent while Claude is working are not saved as files.** Send them after a reply has finished, or as one zip file. Never ask James to re-send what has already been read.

**16 Nov – rebate rolling report (REP-22): answers from Claire and Debbie.**
- **Correction:** the 16 Nov reply (and the 12 Nov sample email) went to **Nick Hedge**, not Nick Garrish. Claire forwarded it to Nick Garrish at 12:06. The rebate contact is **Nick Garrish**; check the recipient's surname before sending.
- **Q1 (HHA01 M&M, 72 units, £19,080, order 10016441):** Debbie says the due date should be **September**; the 9 November date is wrong, and **she will change it back in Access**. The next run puts it in September. The 12-month total doesn't change (£535,441.31 sales, £32,126.48 rebate): both months are in the window, and 6% of £19,080 is exactly £1,144.80, so per-month rounding is unaffected.
- **Q2 (rate):** Claire confirmed that **Morrisons invoice SDI for the 6% rebate separately once agreed**. So it's a flat 6%, a separate agreement from the customer-account rebate % in Access. The assumption stands.
- **Q3 (part list complete? other 10932-00-GA variants such as PEP, DOV, CCE, REG):** Debbie isn't sure; **Nick Garrish to discuss later this week**. Still open.
- **Next:** re-run after Debbie's date change; settle Q3 with Nick; then switch the report to live Access data and build it in X3.
- **No reply sent (James, 16 Nov):** Debbie and Claire answered, and Q3 is with Nick Garrish and Debbie. Wait for Nick.
- **To correct in the next rebate email:** the 12 Nov email said "months are taken from the invoice date". **It's the order line's due date** (the code default `--basis due`, as the Access report does; the 16 Nov email had it right).

**16 Nov – Sage X3 report guides SENT to Debbie Freeth and Simon Foister (cc Selina, Sam, Ewa).**
- **Attachments:** Sage_X3_guide_Debbie_Customer_Services (9 pp) and Sage_X3_guide_Simon_Sam_Ewa_reports (25 pp), each as PDF and Word (Word to fill in).
- **Ready to try:**
  - Debbie: Delivered not Invoiced; Outstanding Orders.
  - Simon: POs (REP-01/04), receipts (REP-02), sales orders (REP-07), debtors (REP-06), exploded BOMs (REP-03), stock usage and movements (REP-10/13).
- **Being confirmed:** SDI MRP by user (REP-18), MRP all-products list (REP-08), month-end stock value (REP-09), printouts.
- **Asked of them, reply by Fri 27 Nov:**
  - Debbie: a call Tue 17 / Wed 18 Nov; her MRP filters.
  - Simon: definitions for REP-11, 12, 14 (most important), 15, 16, 17; MRP and month-end needs; what he prints.
  - Sam: BOM call-off cartons.
  - Ewa: export-invoice samples (REP-05).
  - Selina: her 19 Oct list; a TTI schedule session.
- **Promised:** training-site logins, once Acuity confirm the environment.
- **Next:** Claire's guide and covering email; Marc's validation email (user filter, 200-result limit, load dates on migrated orders, environment, MRP list, stock valuation, BOM / subcontract).

**16 Nov – call with Acuity at 14:15 (Marc, Jim, Sergio).**
- **Brief:** the 10 Nov integrations email, item by item; the register as at 16 Nov, Acuity copy (`deliver/SDI_SageX3_Programme_Register_for_Acuity.*`, without the REP-22 / REP-23 rebate rows and figures).
- **The 13 Nov connection-details email** (to Neil, Marc, Jim, Sergio and Roberto; questions A1–A5 connections, B6–B14 estimating, C15–C21 Live Orders, D22–D24 opportunity, E outstanding) has **no reply yet**. James has sent the connection details to Sergio.
- **On the call:** chase an owner and date for each section of the 13 Nov email.
- **Rule:** the register shared with Acuity never carries the rebate rows or figures. Build the Acuity copy from a filtered `register_data.py`.

**17 Nov – DECISION: SDI builds Live Orders in-house on X3 data. Acuity are asked for access, not development. Jira SCRUM-329 (In Progress; under SCRUM-241).**
- **Why:**
  - 13 Nov: questions to Acuity, 24 of them.
  - 13 Nov: Marc's reply put the functional questions on his project review issues list and gave connectivity to Neil only. No answers or dates.
  - 16 Nov call: Acuity intend to do the development themselves, with no SDI access.
- **Email to Acuity drafted** (Marc, Sergio, Roberto, Jim, Ethan; cc Neil, Charlotte, Dave). It puts the full business and technical requirement on record and lists 10 access items (TEST first):
  - connection details, a connected app, an integration user;
  - read access (works orders with operations / materials / allocations, sales-order lines, stock / allocations, PO lines, products / BOMs / routes, work centres / capacities, MRP);
  - export templates; API documentation; IP / rate / licence;
  - three works-order user fields; webhooks; Safe X3 in TEST.
  - Dates asked: owner by Fri 20 Nov, TEST access by Fri 27 Nov; migration-load questions 6–9 by Wed 18 Nov.
- **Email to Charlotte drafted:** who holds the Sage subscription; the contract position; a written position from Neil by Wed 18 Nov; a three-way call; escalation if dates are missed; the fallback (hand-loaded imports, scheduled exports, board on Access until cut-over).
- **Neither email confirmed as sent yet.** Update SCRUM-329 when they are.
- **17 Nov – BOTH emails SENT (James confirmed):**
  1. **To Acuity** (Marc, Sergio, Roberto, Jim, Ethan; cc Neil, Charlotte, Dave): the Live Orders full requirement, the in-house build, and the 10-item access request. Attachments: LiveOrders_reconciliation_and_SageX3_mapping.xlsx; Live_Orders (Dave, current sheet).xlsx; SDI_Live_Orders_2026-11-13.xlsx.
  2. **To Charlotte:** the escalation (subscription holder, contract position, Neil's written position by Wed 18 Nov, a three-way call, escalation if dates are missed, the fallback).
- **Watch:**
  - Wed 18 Nov: Neil's written position, and the migration-load questions 6–9.
  - Fri 20 Nov: owner and date at Acuity for the access.
  - Fri 27 Nov: TEST access.

**17 Nov – production server facts, and the Remote Desktop problem.**
- **ACCESS-DB01** (`ACCESS-DB01.sdi.local`) is the production ERP database and app server: a Windows Server 2019 VMware VM, 32 GB RAM.
  - SQL Server (MSSQLSERVER), 19 databases: SDILive, SDIFinance, SDI_ACBL, ASC722, ADM, ADS, AA_*, TCDatabase.
  - Access SupplyChain Server 7.2.2 and Access NFP Server.
  - **All our SQL against it is read-only** (production rule); administrator rights don't change that.
- **The reverse DNS for its IP still says `server2k8`:** a stale record, reported to IT. Use `ACCESS-DB01` by name.
- **17 Nov afternoon:** Remote Desktop timed out at "Securing remote connection" (it worked that morning). Ping and port 3389 were fine. Likely cause: server load or memory (SQL Server default max memory starving Windows) or a stuck session. Passed to IT to check from the vSphere console.
  - **Never restart the server or SQL Server ourselves:** it cuts off every Access user.
  - **Work-around for the extracts:** run them from SSMS on James's PC, connecting straight to ACCESS-DB01 (port 1433), not by Remote Desktop.
- **The shared account `sdi.local\access` was made an administrator on 17 Nov.** That's a risk (shared, no audit trail); raise it with IT.

**17 Nov – Claire's sign-off reply (16 Nov): aged debtors and creditors reconciled three ways: Access report, our 4 Nov extract, X3 YBALAGEHIST (31 Oct, printed 11 Nov).**
- **The workbook is private** (`scratchpad/ar_ap_signoff/`, names balances, never in git); builder `build_wb.py`.
- **Debtors walk, exact to the penny:** Access £7,876,626.13 (821 items)
  - +£148,751.02: **our sign bug.** Two Access credit notes held as type INV with a negative amount (MAR101, refs 5019602 £74,375.50 and 5018410 £0.01) were loaded as MINV, i.e. positive.
  - −£55,342.05: **5 invoices dated 27–30 Oct missing from the extract.** Cause being checked; 3 of the 5 customers aren't in X3 yet.
  - +£5,069.40: 2 items paid in Access since the extract.
  - = **loaded £7,975,104.50 (814 items).**
  - −£1,121,739.24: **81 items not loaded by the X3 import**: MAR101 (77, the whole account), TEC105 (3), UNI103 (1).
  - = **X3 £6,853,365.26 (733 items).** Every other item matches X3 exactly.
- **Claire's "credits missing": they aren't.** All 20 payments on account and 5 credit notes are loaded. X3 shows them as BACS-2..11, FP-2..5 and STRIPEFP because Access's references repeat. The exceptions are MAR101's (account not loaded).
- **Claire's "Alfred Franks & Bartlett missing": it's one of the 5 invoices not in the extract** (£8,191.34, dated 30 Oct).
- **Creditors walk:** Access £6,483,733.01 (2,691 items)
  - −£859,654.23: most likely timing (to confirm). Entered or paid in Access after the extract but dated ≤ 4 Nov, as Claire's 24 Distribution example shows; spread over 162 suppliers.
  - = **loaded £5,624,078.78 (2,056 items)**
  - −£36,020.20: **8 items not loaded by the X3 import**: SOG500, BRW500 (dated after the accounting date), ECO500, BAL500.
  - = **X3 £5,588,058.58 (2,048 items).**
- **ACCCOD from Claire's customer list, column T:** ASSIGNED → ID, EURO → EU, NON-ASSIGNED → STD. Of the 303 X3 customers:
  - 279 coded (204 ID, 17 EU, all EUR in X3; 58 STD);
  - 4 where merged Access accounts disagree: MAR101, BOO102, DEL101, WHI102;
  - 20 with no match (1 with a balance: TEC109).
- **To fix before the re-extract:**
  1. **BICY build:** an Access INV with a negative amount must load as a credit note (MCRN). Check BISY for the same. (Not fixed yet; only on James's go-ahead.)
  2. Why the 5 late-October invoices weren't extracted.
  3. ACCCOD into YA004BPC column Q.
  4. Acuity's import log for the 81 debtor and 8 creditor items.
  5. **Run the Access aged reports at the same moment as the extract** (Claire's request), with summary reports.
- **17 Nov – sign bug FIXED in `sql/views_v2.sql` (vw_BICX_V2 and vw_BISX_V2) and `sql/export_new_accounts_orders_invoices.sql`.** The type now follows the sign of the open amount: INV with UNALLOCATED < 0 → MCRN; CRN with UNALLOCATED > 0 → MINV.
  - **Effect on the 4 Nov data:** the 2 MAR101 items become credit notes, and the loaded debtors fall from £7,975,104.50 to £7,826,353.48 (−£148,751.02). Nothing else changes: no other negative INV in debtors, none in creditors.
  - **Takes effect when views_v2.sql is run on SDILive** before the re-extract (22.17 step A1). These are our own `migration.` objects, the only kind we may change.
- **Why the 81 debtor items didn't load: their customers aren't in X3.** MAR101, TEC105 and UNI103 were rejected by the YA004BPC customer import (see Run 3 above):
  - XPOSCOD (postcode format): TEC100, TEC105, UNI103, PER101;
  - XSAT (missing State / Region): DRE100, MAR101, PER101, TEC105.
  - MAR101 has 1,205 delivery addresses; one failing address rejects the whole customer.
  - **Check before the re-extract** that the address fixes (Run3_master_data_fixes) are in the customer build and that all 6 load. Then their open items load too.

**17 Nov 15:50 – SL / PL sign-off email SENT to Claire Newall, Ethan Davies, Marc Davies and Jim Hildreth, cc Charlotte Blackwell.**
- **CORRECTION (18 Nov, checked against the sent copy): the EARLIER DRAFT went, not the corrected final.** It contains five errors:
  1. "all 20 payments on account loaded": it's 18 of 20 (WAT01 £4,469.40 and WRB01 £600 were entered after the extract).
  2. "the £859,654 is timing": it's *almost all* timing, to be proved by the same-moment reports.
  3. "Fixed: these now load as credit notes": only **from the next extract**. In X3 today the two MAR101 items are still invoices.
  4. "11; three also need a SIRET": it's 8 needing VAT + SIRET and 3 needing SIRET only; BAL500 also needs its tax rule, and PLS500 has a GB VAT number.
  5. **The "Before you send" note was sent at the bottom.**
  - **A short correction email was drafted on 18 Nov.**
  - **Lesson:** when a draft is revised, check the pasted sent copy against the final before marking it sent. Keep notes to James outside the email block.
- Below is the corrected final, as intended.
- **Subject:** "Aged debtors and creditors – reconciled Access → load → Sage, and what's needed before Thursday's reload".
- **Attachment:** SL_PL_signoff_reconciliation_4Nov_FINANCE.xlsx (private: names customers and balances; within SDI and Acuity only; never in git). Tabs: Read me, Summary, Debtors by account, Debtor items, Creditors by account, Customer codes.
- **What it said:** both walks as above, to the penny; all 5 credit notes and **18 of 20** payments loaded (the other 2, WAT01 £4,469.40 and WRB01 £600, were entered after the extract); creditor gap **almost all** timing; SOG500 / ECO500 / BAL500 are among the 11 FR / ES suppliers missing VAT / SIRET; the sign fix applies **from the next extract**.
- **Asked of Claire (by Wed 18 Nov):** the 4 ACCCOD conflicts, the 20 unmatched customers, the FR / ES supplier numbers, a time on Thursday to run the Access aged reports with the extract.
- **Asked of Ethan:** the country set-up for the 6 customers before Thursday (customers before open items); the import logs for the 81 + 8 items; ACCCOD in YA004BPC column Q; the CAP500 direction (with Jim); X3 aged reports as a summary by account too.
- **On our side:** sign fix into the extract (A1), the 5 late-October invoices found (B4), ACCCOD into the customer file (D10). All are on the 22.17 checklist.
- **Lessons from drafting it (so they're not repeated):**
  - Count before claiming "all": 18 of 20 payments, not 20.
  - Say "almost all timing" until the same-moment reports prove it.
  - Name the real reason per supplier (VAT / SIRET), not a generic "not loaded".
  - A fix in our SQL views only takes effect on the **next extract**; it doesn't change files already built.

**17 Nov – do we regenerate the files from the 4 Nov run? No. The next run is a fresh extract (Thu 19 Nov) with every file rebuilt.**
- The sign fix lives in the SDILive views (`migration.vw_BICX_V2` / `vw_BISX_V2`). The 4 Nov extract already holds the old types, so rebuilding from it changes nothing.
- The other fixes also need new data: BISY document numbers (A1), new parts / BOMs / routes since 4 Nov (B5), ACCCOD and address fixes in the customer file (D10, 10a), Claire's same-moment aged reports (B4).
- Rule 1 applies: live data, extracted on the day, every file rebuilt and sent to Ethan, with the reconciliation workbook rebuilt on the new extract.
- **Not affected, no rebuild needed:** the Live Orders workbooks (sent 16–17 Nov) and the X3 report guides. Live Orders' master files get refreshed from the new run's rebuilt set afterwards (22.17 E).

**17 Nov (late) – Remote Desktop to ACCESS-DB01 fixed without restarting the server: the Remote Desktop service was hung.**
- **The account is `sdi.local\access.group`, not `sdi.local\access`.** That's why `net user access /domain`, `qwinsta` and the first `Invoke-Command` failed: we were sending a name the server doesn't have. It's the name saved in James's Remote Desktop connection.
- **The symptoms, in order:**
  - a hang at "Securing remote connection";
  - with the right account, a certificate warning: the certificate is `Access-DB01.sdi.local`, and we connected by IP. Accept it, or connect by name;
  - "Remote Desktop Services is currently busy". **The service itself was hung.**
- **Cause:** one hung `administrator` session (session 1). Even `logoff 1` hung. No other users were on the server.
- **Fix:** James is IT. It was done over WinRM (port 5985), which keeps working when Remote Desktop is hung:
  ```
  $c = Get-Credential sdi.local\access.group
  $s = New-PSSession -ComputerName ACCESS-DB01 -Credential $c
  Invoke-Command -Session $s { quser }                                   # who is on: warn any Active users first
  Invoke-Command -Session $s { logoff <ID> }                             # gentle fix; hung here
  Invoke-Command -Session $s { tasklist /svc /fi "services eq TermService" }   # must list ONLY TermService
  Invoke-Command -Session $s { taskkill /PID <pid> /F; Start-Sleep 5; sc.exe start TermService; sc.exe query TermService; sc.exe query UmRdpService }
  Remove-PSSession $s
  ```
  Both services came back **RUNNING**.
- **What this touches:** only Remote Desktop sessions on ACCESS-DB01. SQL Server, Access SupplyChain Server and users on their own PCs are unaffected.
- **Never:**
  - kill `csrss` or `winlogon` (it crashes the server);
  - kill a svchost that hosts other services as well;
  - restart the server or SQL Server (it cuts off every Access user).
- **Oddities to look at later:**
  - **`Get-CimInstance` failed in the remote session.** A file named `Get-CimInstance` exists in `C:\Windows\system32` on ACCESS-DB01, probably from a stray output redirect. Check it and remove it.
  - The `access.group` account being an administrator, and the stale `server2k8` reverse DNS, are still open with IT.
- **Lesson:** read the username saved in the Remote Desktop connection before trying other account names.

**17 Nov (17:00–17:20) – the first fix wasn't the end: Remote Desktop still hangs, because of a hidden session that can't be killed.**
- **After restarting TermService:**
  - port 3389 was LISTENING, the firewall rules were on and no reboot was pending; the TCP test was True about a minute later;
  - a clean `Restart-Service TermService` timed out but did no harm.
- **The login succeeds** (RemoteConnectionManager event 1149: `access.group`, from 10.0.0.33). But no desktop appears, and the client gives up after about 90 s.
- **Cause: session 2, the `access.group` session from earlier today, still exists but is hidden.** It's missing from `qwinsta`, and `logoff 2` says "not found". Windows reconnects every new login into it.
  - Its Desktop Window Manager crashed: `WerFault` was running as DWM-2.
  - Task Manager in it had used about 30 minutes of CPU.
- **Its processes can't be killed.** After `Stop-Process -Force`, every process is still there, with its user name blank. They're stuck inside Windows' kernel, so the cause is most likely a driver. Candidates, to check after the restart:
  - the CrowdStrike Falcon sensor;
  - the LogMeIn Rescue driver (about 25 `LMI_Rescue*` processes in that session);
  - the display driver after the Windows Modules Installer run (16:43–16:46).
- **Session 1 (administrator) is in the same state:** its logoff hung.
- **Only a server restart clears kernel-stuck processes.** Do it out of hours: warn Access users, and check what the Active `intercity` console session (session 5) runs first, so it comes back after the restart. `Jack.adm` (session 3, disconnected) is lost too.
- **Until then:** extracts and queries go through SSMS on James's PC, straight to ACCESS-DB01:1433.
- **Find out who ran LogMeIn Rescue on the production server.**
- **Lesson:** if a process is still listed after `Stop-Process -Force` with a blank user name, it's stuck in the kernel. Stop trying to kill things; the way out is a planned restart.
- **17:18–17:21: new sessions fail too, so it's not only the `access.group` session.**
  - Session 6, a fresh session, failed while starting, at the step where Windows' screen-and-graphics layer connects it (LocalSessionManager event 36: `CsrConnected` / `EvCsrInitialized`, 0x800708CA).
  - On disconnect, the same layer timed out (event 20, "send disconnect message to Windows video subsystem failed", 0x80070102 = timeout).
  - **Windows' graphics subsystem is hung, so no new desktop can start.** Only a restart clears it.
  - Remote Desktop reuses the username saved in the connection (`access.group`), even when you mean to log in as another user. Choose "Use a different account", or run `cmdkey /delete:TERMSRV/10.0.0.200` first.
  - `SDI\james.gray` was added to the local Remote Desktop Users group on ACCESS-DB01 (17 Nov), for this test. Keep it or remove it after the restart (`net localgroup "Remote Desktop Users" SDI\james.gray /delete`).
- **Decision (James): no rush restart.** Access, SQL Server, PowerShell remoting and SSMS all work. Restart at an agreed out-of-hours time, or the next patch window.
- **About 17:30: a desktop got through the stuck subsystem by shadowing the console session.** Shadowing attaches to an existing session instead of starting one, so it doesn't need the hung part.
  - The console session is session 5, `intercity`, Active. Leave its programs alone.
  - Allow control without a prompt: set `Shadow = 2` (DWORD) under `HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Terminal Services`. It wasn't set before.
  - Run `runas /netonly /user:sdi.local\access.group "mstsc /v:10.0.0.200 /shadow:5 /control /noConsentPrompt"`.
  - A black screen with white outline shapes is the console's screensaver: move the mouse to wake it.
  - **Afterwards, remove the value:** `Remove-ItemProperty ... -Name Shadow`. Leaving it set lets any admin take over the console unseen.
  - The vSphere web console is the other route, with no changes needed.
- **OUR MISTAKE: `New-Item <key> -Force` on a registry key that exists DELETES the key and recreates it empty.** We ran it on the Terminal Services policy key above.
  - Recovery: `gpupdate /target:computer /force` re-applied domain and local policy. Afterwards the key held only `Shadow`, so no Group Policy sets anything there. The key was most likely empty before.
  - Only a value written there by hand, outside Group Policy, could have been lost. Told the MSP so they can compare with a backup.
  - **Rule: to set a registry value, use `Set-ItemProperty` alone. Create the key with `New-Item` only after `Test-Path` shows it's missing, and never with `-Force`.**

- **Shadow value removed again (17 Nov, James).** The Terminal Services policy key is back to empty, as it most likely was before. Still open: the planned restart, and the MSP email.
- **About 17:40: tested with `SDI\james.gray` (a new user, saved username cleared). It hangs the same way.** That confirms no new session can start for any user. The way forward is the vSphere console now, or the planned out-of-hours restart.

**17 Nov – new product requests: two emails SENT (James confirmed).**
1. **To Acuity (Marc, Ethan): product fields and cost / sales by manufacturing route. Jira SCRUM-330, register MIG-12. Reply asked by Wed 25 Nov.**
   - **Fields wanted on the product, labelled in SDI's wording:** drawing number, drawing revision, commodity code, stock nominal, COS nominal, sales analysis account.
     - Asked Acuity to add them to the product record **and to the ZSDIITM template** (13 fields today, none of these six).
     - X3 has a standard commodity code field. The BOM screen already has SDI Drawing / Revision fields: can they go on the product?
     - **Nominals:** in X3 these normally come from the product's **accounting code**, which holds the stock / COS / sales accounts, not three fields per product. If Acuity agree, Finance agree the codes and one goes on each product (as ACCCOD for customers).
   - **Cost / sales by route:** in-house, UK sub-contract, Poland sub-contract, Chinese sub-contract. The request was to rename the categories. Asked whether a **statistical group** is better, because:
     - categories drive made / bought behaviour;
     - the import won't change the category of an existing product (the PHANT lesson).
   - **Our side, once the fields exist:**
     - drawing = the part code without the customer prefix;
     - rev = as now (Description 2);
     - commodity and nominal codes: **find the source in Access** (not known yet).
2. **To TTI Customer Services: reviewing the TTI top-level parts before the transfer. Jira SCRUM-331, register MIG-13. SDI builds this; Acuity aren't needed.**
   - **Asked, by Wed 25 Nov:**
     - how to identify a TTI top-level part (customer prefix, TTI sales orders, or their own list; a date cut-off; top level only or with sub-assemblies);
     - which columns (proposed: code, description, drawing, rev, category, unit, price, cost; BOM and route tabs; the new fields);
     - which columns they'll edit;
     - how changes get in;
     - any data not held in Access;
     - who reviews.
   - **How changes get in:**
     - **(a) Corrections in Access before the final run.** Recommended: one source of truth.
     - **(b) An override sheet** that every run applies, with a change log.
   - **Edits made only in the spreadsheet are lost at the next rebuild.**
   - **Timeline:** the workbook goes out after their answers; changes back by **Fri 4 Dec**, in time for the trial run.
   - **On standby (James, 17 Nov):** build the workbook from the latest rebuilt product / BOM / route / cost files as soon as TTI answer. If they choose (b), add an override step to `rebuild/run.py` that logs every change it applies.

**18 Nov – Ethan: master data (customers, suppliers, products, BOMs, routes) and the estimating sheet to be imported again. Plan: what's rebuilt and what's reused.**
- **Rule 1 stands: live data, extracted on the day.** Nothing time-sensitive is reused.
- **Products, BOMs, routes: re-extract and rebuild with the kit** (`rebuild/run.py`). Not reused, even though Run 4 loaded them with 0 errors: parts have been created since 4 Nov (51 works orders had no BOM / route in the 4 Nov set), and the kit makes it automatic.
- **Customers and suppliers:** there's still no builder over every account (SCRUM-166). **Reuse the Run 4 files** (27 Oct build + 4 Nov fixes), then add:
  - new accounts since 27 Oct (`extract_accounts.sql` NEWC / NEWS, then `build_new_customers.py` / `build_new_suppliers.py`);
  - Run 4 / Claire fixes:
    - the 6 address-rejected customers, once Ethan confirms the country set-up;
    - ACCCOD in column Q, once Claire settles 4 conflicts + 20 unmatched;
    - FR / ES VAT / SIRET for the 11 suppliers, once Finance supply them (`fix_suppliers.py`).
- **Estimating sheet:** re-run `estimating/est_to_x3.py` against **this run's** product file.
- **Open items, orders, stock, works orders:** a fresh extract after `views_v2.sql` (sign fix, BISY numbers). Never reused.
- **The 2023 orders test:** `sql/check_old_open_orders.sql` (read-only). It lists every open SO / PO line dated before 2024 from the same views the extract reads, plus a summary by year.
  - At Run 4: 17 PO lines / 8 POs; 385 SO lines / 115 orders.
  - Compare with the two review lists: anything gone has been closed.

**18 Nov – correction email SENT (James confirmed), reply-all on the SL / PL thread** (Claire, Ethan, Marc, Jim; cc Charlotte). It fixed the five errors of the 17 Nov send:
- 18 of 20 payments loaded;
- creditor gap "almost all" timing;
- sign fix from the next extract;
- 8 suppliers need VAT + SIRET and 3 need SIRET only (plus BAL500's tax rule and PLS500's GB VAT);
- ignore the "Before you send" note.

The figures were unchanged.

**18 Nov – Claire (10:13): add the suppliers' email addresses from Access to Finance's supplier list. Remittances are bouncing; some addresses are wrong or don't say which company they are. "ASAP".**
- **Her list:** `Supplier List.xlsx`, sheet "List Data", 1,000 suppliers, column J "Remittance email address" empty (row 2 note: "From address section"). Kept private in `scratchpad/claire_supplier_emails/`, never in git.
  - The same email chain repeats her **29 Oct requests, still open:**
    - customer emails into the right Sage fields (4 places; invoices list from Selina; notes for a query address);
    - supplier bank details;
    - do the invoice addresses on her lists match the Sage accounts;
    - copies of all sales invoices / credits and all purchase invoices in ADM.
- **Where it is in Access:** Supplier → Address/Contact → **"Email (Statements)"** (Claire's screenshot). The column name isn't known, so:
  - **`sql/supplier_emails.sql` (read-only)** finds every text column with an '@' in every PL_ table keyed by supplier (SUCODE / AD_ACC_CODE). It returns a SUMMARY grid (suppliers per table.column) and an EMAIL grid (supplier, table, column, value).
  - **`scripts/fill_supplier_emails.py "<Supplier List.xlsx>" supplier_emails.txt out.xlsx`:**
    - fills J (PL_ACCOUNTS column with MAIL in its name first);
    - adds "Other emails in Access" (each with its table.column) and an "Email check" column: not valid / several in one field / free mail / doesn't contain the supplier's name / no email in Access.
    - It changes nothing else. Tested on dummy data.
- **Bank columns (L, M) are not filled here.** Bank details live only in `bank_private/` (rule), and go to Finance separately if asked.
- **Did Claire supply bank details? No.** Her list's "New Sage code", "VAT code", both email columns, "Bank sort code" and "Bank Account number" are **empty on all 1,000 rows**. Her 29 Oct email asks **us** to fill them. The filled columns (name, balance, phone, address, currency, contact) came out of Access, which we already load from.
- **James (18 Nov): what Finance send on, they intend to be reloaded.** So whatever we fill must also go into the X3 supplier files: emails and VAT checks into YA004BPS, bank details into YA004BPSC. They shouldn't stay only on her sheet.
- **Extended the same day:**
  - `supplier_emails.sql` adds a **SAGE** grid (Access → Sage code from XREF_SAGE_BPS) and a **TAX** grid (every VAT / TAX column on PL_ACCOUNTS).
  - `fill_supplier_emails.py` fills A (Sage code), G (VAT code: the column with VAT + CODE in its name), J, and, with `--bank <supplier_bank_details.sql output>`, L and M.
  - **With --bank, the workbook is confidential:** Finance only, private folder.
  - Re-run `supplier_bank_details.sql` live; the copy in `bank_private/` dates from 28 Oct.
- **Bank status in X3:** YA004BPSC was built 3 Nov (626 BACS suppliers; 37 on Check; 44 on transfer terms not in the file). Whether Ethan loaded it in Run 3 / 4 isn't recorded. **Ask Ethan.**
- **CORRECTION (James, 18 Nov): Claire asked only for the email addresses.** Apply only what's asked. `fill_supplier_emails.py` now fills **emails only** by default. `--codes` (Sage / VAT code) and `--bank` stay switched off unless Finance ask. The Sage code, VAT code and bank columns are left as she sent them. The 29 Oct items stay logged as open, not done unasked.

**18 Nov 10:40 – Jim Hildreth (Acuity) answered the product-fields email (SCRUM-330).**
- **Nominals: no product fields needed.** The stock / sales / COS accounts come from the **accounting code**, which the **product category** sets. The import inherits it; it isn't in the import file.

  | Category | Accounting code | Stock | Sales | CoS |
  |---|---|---|---|---|
  | FGML (sold, manufactured) | FG_MANUF | 230100 | 600100 | 700100 |
  | FGSL (sold, bought in / outsourced) | FG_OUTSRC | 230500 | 600500 | 700500 |
  | PHANT (sub-assembly) | FG_MANUF | 230100 | 600100 | 700100 |
  | RAWML (raw materials) | RAWMAT | 230000 | 600400 | 700400 |

- **What this means for the migration: the category now decides where every product posts in the ledger.**
  - **In-house vs outsourced is already split:** FGML → 600100 / 700100, FGSL → 600500 / 700500.
  - **The open category questions are now finance questions:**
    - the 451 FGSL stock-managed products (£1.72m stock) post to 230500;
    - the 15 products X3 holds as bought-in that Access routes would post as outsourced;
    - the PHANT group B decision.
  - **And the import won't change an existing product's category,** so a wrong category means wrong postings until someone changes it by hand.
  - **Finance (Claire) should confirm these accounts** against the chart of accounts and the year-end opening balances.
- **Jim's question:** "would the same single product not potentially be shared across those 3 'routes'?" (UK / Poland / China sub-contract).
  - If a product can come from more than one country, the split belongs on the **purchase** (supplier or order), not the product.
  - If each product has one route, three FGSL-type categories, each with its own accounting code, would give separate ledger accounts.
  - **To answer with data:** `sql/products_by_supplier_country.sql` (read-only) shows, for every product bought in the last 24 months, how many supplier countries it came from (SUMMARY), and lists every product bought from more than one (SHARED).
- **Still unanswered by Acuity:** drawing number / revision / commodity code on the product and the ZSDIITM template; statistical group vs categories.

**18 Nov – RULE (James): no failed loads. Month-end-style reconciliations must line up 100%, apart from documented adjustments made after the extract.**
- **Did we use fake VAT numbers or bank codes? Not ours; dummies were inherited and removed.**
  - **VAT:** the UAT data before our rebuild had dummy VAT numbers: two real Polish numbers copied across 117 suppliers, TEMPJAF placeholders, GB numbers on overseas companies. They caused 180 supplier rejections. Run 2 blanked 185 of them.
  - **Our rule since:** never a placeholder. A blank loads for UK accounts; FR / ES accounts need the real number, which is why the 11 suppliers still fail.
  - **Bank:** BIDNUM = `XXXX` + real sort code + real account number. The `XXXX` stands in for a bank identifier Access doesn't hold, as Ethan's template note asks. The account details are real.
  - **To confirm with Ethan:** that X3 accepts `XXXX`, and whether YA004BPSC was loaded.
- **How we get to no failed loads:**
  1. **Pre-load check on our side.** Before handing files over, check every customer and supplier against the rules X3 rejected on: postcode format (XPOSCOD), mandatory region (XSAT), FR / EU VAT format and key, SIRET, tax rule, and two emails in one field. Anything that would fail goes to a named owner before the run, not into the load.
  2. **Load order:** customers and suppliers before open items and orders, so no transaction misses its account.
  3. **Load report from Ethan for every file:** rows sent, rows loaded, rows rejected, with the log. A file isn't done until rejected = 0, or each rejection has a named reason and owner.
  4. **Same-moment reports:** Access aged debtors / creditors run at the extract moment (Claire), then a three-way reconciliation (Access = loaded = X3). The only differences allowed are documented adjustments made after the extract.

**18 Nov – master-data fix-up for Ethan's reload (James: "we can't wait; do what we can, eliminate rejections"). Output: `scratchpad/run5_master/`.**
- **BUG FOUND AND FIXED: the 4 Nov address fixes never blanked anything.** `ws.cell(r, c, None)` in openpyxl **leaves the old value**: it only writes when the value isn't None.
  - So every fix that should *empty* a field was logged on "Address fixes" but not applied:
    - DRE100's "239600" stayed in the postcode;
    - "IRELAND", "TURKEY", "ROMANIA", "INDIA", "MALAYSIA", "MEXICO" stayed in M&S / PER101 postcodes;
    - postcodes moved out of an address line stayed in the line too.
  - 26 values in all (customers 11 postcodes + 15 address lines; suppliers 1). **This is part of why the six customers failed again in Run 4.**
  - Fixed in `fix_customer_addresses.py` and `fix_suppliers.py` (`ws.cell(r, c).value = new or None`). No other script writes a blank this way: checked by grep.
  - **Lesson:** to blank a cell in openpyxl, assign `.value = None`; never `ws.cell(r, c, None)`. Check the data, not just the change log.
- **Supplier VAT checked:** no dummy or repeated VAT number left in YA004BPS (431 with VAT, none repeated, no TEMPJAF).
- **Rebuilt, same inputs as Run 4 plus the fixed scripts:**
  - `fix_customer_addresses.py` (507 fixes, now applied) → `fill_customer_vat.py` (4 Nov grid) → `fix_suppliers.py`.
  - Then two new steps:
    - **`hold_risky_addresses.py` (new): one failing address rejected a whole customer.** For the six rejected customers it holds back each non-default address that is:
      - in a country needing a State/Region X3 doesn't receive yet (AE, CA, AU, US; the template's region column has no field code);
      - in a country found only on the rejected customers (BM, BR, CA, CY, IN, MC, MT, MY, PT, PY, RO, SG, TH, TR);
      - or has a postcode failing our format check.

      26 held (MAR101 11, PER101 10, TEC105 4, TEC100 1), in `Held_addresses_for_later.xlsx` (BPC + BPCDL rows) to load once X3's country set-up is fixed. Nothing invented.
      - **Not rescuable this way:** DRE100 (AE) and UNI103 (CA), whose only address is the problem. They need Ethan's region field / country set-up. DRE100 holds no items; UNI103 holds 1.
    - **`fill_customer_acccod.py` (new): ACCCOD in column Q** from Claire's column T. ID 208, EU 21, STD 74.
      - **24 provisional**, on the "ACCCOD" tab for Claire:
        - 4 merged-account conflicts → majority, tie → ID (MAR101, BOO102, DEL101, WHI102 → ID);
        - 20 not on her list → EU for euro accounts (TEC106 / 109 / 111 / 116), else STD.
- **Result:** YA004BPC 6,143 rows / 303 customers (MAR101 1,194 addresses); YA004BPCDL 6,143; YA004BPS 706.
- **The 11 French / Spanish suppliers: NOT mocked.**
  - **Why:**
    - A mock VAT number that passes X3's check could be another real company's number.
    - We don't know yet whether a reload can overwrite an existing supplier (open with Marc), so a mock could stick.
    - The Run 2 dummies cost 180 rejections.
  - **Instead:** the real numbers are on the French public register (annuaire-entreprises.data.gouv.fr; blocked from this session's network).
    - **Only the SIRET is needed per French supplier:** the VAT number = FR + key + SIREN is calculated. The formula reproduces the 3 VAT numbers we hold.
    - `apply_supplier_ids.py <YA004BPS> Suppliers_SIRET_to_fill.xlsx` checks SIRET / SIREN (Luhn) and VAT key, and loads only valid numbers, logged on "Supplier ID fixes".
  - **Still open with Finance:** BAL500's tax rule (DOM, kept as Access has it); PLS500 (ES supplier with a GB number that fails the check).
- **DECISION (James, 18 Nov): for SDI source data that's missing, mock data we know will load, for this trial load. Questions about X3's set-up go to Ethan; source data comes from SDI.** Done with `apply_supplier_ids.py --mock`:
  - **8 suppliers with obviously fake numbers that pass X3's checks:** AMG500, AGE500, GRO500, VUS500, SOG500, BAL500, ECO500 (FR) and PLS500 (ES).
    - FR: SIREN `0000000nn`, which no real company has, never all zeros; SIRET = SIREN + `0001n`; VAT = FR + key + SIREN.
    - ES: `ESB0000000n`, a CIF of zeros with its control digit; it replaces the invalid GB number.
  - **3 with real SIREN / VAT but a mocked 5-digit site number:** GAL500, ICE500, BUR500.
  - Every mock is marked MOCK on the "Supplier ID fixes" tab. BAL500 keeps tax rule DOM (as Access) until Finance decide.
  - **GUARD:** without `--mock` the script refuses a file holding any mock, by the `0000000nn` / `ESB000000` patterns or the MOCK lines in the change log. So mocks can't reach the dress rehearsal or go-live.
  - **Before the dress rehearsal:** the real SIRETs (public register, annuaire-entreprises.data.gouv.fr; only the SIRET is needed per French supplier), then re-run without `--mock`.
  - **Risk to watch:** if a reload can't update an existing supplier (question to Ethan / Marc), the mocks stay in SDIMIG and the real numbers would need entering by hand.
- **Questions for Ethan (all X3 set-up, none Access data):**
  1. the field code for YA004BPC's "County / region" column, and whether region codes are ISO;
  2. country set-up for the held addresses' countries;
  3. do ID / EU / STD exist as accounting codes;
  4. does a reload update existing customers / suppliers;
  5. load order (customers → delivery addresses → open items / orders) and a sent / loaded / rejected report per file;
  6. was YA004BPSC loaded, and is the `XXXX` prefix accepted.

**18 Nov 11:30 – products, BOMs, routes and costs rebuilt from today's live extracts** (`extract_products.sql`, `extract_routes.sql` as at 11:27; `rebuild/run.py runs/2026-11-18 --previous runs/run4_loaded --loaded <Run 4 ZSDIITM> --previous-costs <Run 4 YITC> --suppliers run5_master BPS --today 20261118`; 59 seconds, every builder's checks passed).
- `runs/run4_loaded/` holds what Ethan loaded in Run 4: ZSDIITM, ZSDIITMSUP and ZSDIROU2 from `Ethan_fixes_2026-11-05`; YITC and BOM from `Current_mapped_set_2026-11-04-pm`.

| File | Run 4 | 18 Nov | Added | Removed | Changed |
|---|---|---|---|---|---|
| ZSDIITM products | 19,883 | 20,124 | 250 | 9 | 85 (descriptions 84, weight 1; **no category changes**) |
| YITC costs | 19,883 | 20,124 | 250 | 9 | 33 (zero → real cost) |
| YA00408BOM lines | 32,941 | 33,122 | 317 | 136 | 33 |
| ZSDIROU2 operations | 33,499 | 33,864 | 482 | 117 | 23 |

- **The 9 removed products** are one-off service codes no longer live in Access (COSHHREPORT, EN101122-FIRE, EN101133-ANNUAL...). They stay in X3; leaving them out doesn't delete them.
- **Held back, by rule:**
  - 129 products;
  - 439 BOM lines (268 on bought-in products, 157 with no quantity in Access, 9 with a component not in the product file, 5 exact repeats);
  - 318 route operations on bought-in products.
- 3 routes are still over 150 operations.
- 1,164 products are costed at zero (158 stocked).
- **Estimating import re-run** (`est_to_x3.py dave_in/IMPORT.xls ... --products <18 Nov ZSDIITM> --parent IMPORT`): 0 stops, 1 warning (FIXING49 "DONT USE"), BOM 14 lines, route 30 operations. Same as 13 Nov.
- **Not rebuilt today:** ZSDIITMSUP product-suppliers. It needs `product_suppliers_v4.sql`; it wasn't on Ethan's list.
- **extract_accounts.sql failed** (Msg 207: an ORDER BY used column aliases inside an expression). Fixed and re-sent; James is re-running it. It will show any customer or supplier opened since 27 Oct.
- **Hand-over folder:** `scratchpad/Run5_master_data_2026-11-18/`: customers, delivery addresses, suppliers (trial mocks), held addresses, products, costs, BOMs, routes, WHAT_CHANGED, and `estimating_IMPORT/`.

**18 Nov 11:31 – `extract_accounts.sql` (fixed) run: 303 customers and 707 suppliers have Sage codes; 37 customers and 96 suppliers that trade in Access have NONE (NEWC / NEWS).**
- **FOUND: why the 5 late-October invoices weren't in the 4 Nov extract.** AFB01, MUN01, TDG03, BWS01 and KOM01 have **no Sage code** in `migration.XREF_SAGE_BPC`. The views join on it, so their items and orders are dropped.
  - The transaction extract's CHECK lines ("BICX items dropped - customer has no Sage account") count exactly this. They weren't 0 on 4 Nov and weren't acted on.
  - **Rule from now:** the CHECK "dropped" lines must be 0, or only the accounts left out on purpose, before any build. `run_transactions.py` should stop otherwise.
- **New trading accounts with open business (must be added, or their items / orders miss X3):**
  - **Customers with open items, 7, £97,961.53:** AFB01 (2), BWS01, TDG03, ISL04 (£30,000), KOM01, LBU02, MUN01.
  - **Customers with open SO lines only, 15:** FWP01, CPG01, GFL02, GUL02, MRO01, TIE16E, CRC01, JMS01, WJS01, CSL03, CTS01, ISG01, OTL01, UAB02, WPI01. Several have only 2023–24 lines: check against the old-orders clean-up.
  - **Suppliers with open items / PO lines, 14:** GRD01, CIL01, TWW02, UAL01, WGS02, CLL01, DCD01, EMA01 (note "see AUL03": a duplicate?), FBS01, KRD01, PIF01, SCI01 (£16,586.40), SDS05, SJD01.
- **Left out on purpose (27 Oct rule; still for Finance to confirm):**
  - intercompany (VIV01, SDI02);
  - ledger accounts (ESD01, FSC01, HMR01, PET03, LBC04);
  - no address (IBS01);
  - "do not use" (ERG01, ZZZ01);
  - **employee expense accounts.** 18 of them hold open items (~£4.4k, mostly dated 31 Oct). If they stay out, those items are a reconciling difference. Finance to decide.
- **Trading but nothing open:** BOT04 (part of BOO102) and MAR38 (M&S Ireland) aren't in the cross-reference, along with ~10 others. Add them for completeness when the new accounts go in.
- **To add them (the 27 Oct route):**
  1. `new_customer_details.sql` / `new_supplier_details.sql` (read-only) → `build_customers_to_add.py` (new codes) → `build_new_customers.py` / `build_new_suppliers.py`;
  2. merge into the run5 files with today's fixes;
  3. a cross-reference insert for `migration.XREF_*` (our own objects), run before Thursday's transaction extract.

**18 Nov (pm) – the trading accounts with no Sage code are added: 32 customers, 35 suppliers.**
- **Inputs:** `new_customer_details_live.sql` (new, read-only, live rule; 37 customers, 84 addresses) and `new_supplier_details.sql` (96 suppliers).
- **Customers:**
  - `build_customers_to_add.py` gave new codes, checked against today's customer file: e.g. AFB01→ALF100, MUN01→MUN100, TDG03→TOP103, BWS01→BRI101, KOM01→KOM100, ISL04→INN102, LBU02→LMB100.
  - `build_new_customers.py` built 33 customers / 53 address rows.
  - **Left out:** ESD01 and FSC01 (ledger accounts), VIV01 and SDI02 (intercompany), and ISO100 / IBS01 (no address in Access, nothing open: it would only be rejected).
  - ACCCOD from Claire's column T, where she has the account; otherwise provisional (EU for euro accounts, else STD).
- **Suppliers:** `build_new_suppliers.py` added 35 (every supplier with open items or PO lines, **including 18 employee expense accounts with open claims**, plus trading suppliers). It left out 56 expense accounts with nothing open and 5 non-suppliers.
  - **Claire to confirm** that expense claims load as suppliers; it's needed for creditors to reconcile 100%.
- **TWO BUGS CAUGHT BEFORE ANYTHING RAN:**
  1. **`build_new_suppliers.py` picked codes against the October file (`out_v8`)**, so 5 new codes (CLA501, CON504, STA501, STE502, WIL501) already belonged to other suppliers. `merge_new_accounts.py` refused to add them.
     - **Fixed:** the builder now takes `EXISTING_BPS` = the run's supplier file. The codes became CLA502, CON505, STA502, STE503 and WIL502.
     - All 67 new codes were checked against the full cross-reference (extract_accounts XREFC / XREFS): no clash.
  2. **The builder's generated `sql/xref_new_supplier_accounts.sql` starts with `DELETE FROM migration.XREF_SAGE_BPS WHERE MATCHED_BY = 'new account'`.** Run as is, it would have removed the 83 suppliers added on 27 Oct, and their invoices and orders would drop out.
     - The 27 Oct file was restored from git (the builder overwrites it on each run: restore it after every run).
     - **Use `sql/add_new_accounts_2026-11-18.sql` instead:** insert-only (never deletes), skips any account or Sage code already there, explicit transaction and COMMIT, then checks: added 32 / 35; after commit 335 customers / 742 suppliers in the cross-reference.
- **`merge_new_accounts.py` (new):** appends the rows to the run's customer, delivery-address and supplier files, rewrites the load files, and adds a "New accounts" tab. It refuses a code already in a file.
- **Result:** YA004BPC 6,195 rows / 335 customers; YA004BPCDL 6,195 (keys match the customer file); YA004BPS 741.
  - Hand-over folder and zip refreshed. The to-add decision lists stay in `runs/2026-11-18/new_accounts/`, not in Ethan's zip: they name employees.
- **Order for Thursday:**
  1. Ethan loads customers → delivery addresses → suppliers.
  2. James runs `add_new_accounts_2026-11-18.sql` (it changes only our migration tables), then `views_v2.sql`.
  3. Then the transaction extract: its CHECK "dropped" lines must now show only the accounts left out on purpose.

**18 Nov – `add_new_accounts_2026-11-18.sql` RUN by James (earlier than planned; safe, insert-only): ADDED 32 / 35; AFTER COMMIT 335 customers / 742 suppliers in the cross-reference, exactly as expected.** A re-run on Thursday shows 0 / 0. From now on the extracts carry these accounts' items and orders; Ethan must load the new customers and suppliers before the open items.

**18 Nov – Tim's estimate files (Gift Card Header 12539-04-GA rev B), as sent on 16 Nov, checked against today's data.**
- **Re-run on today's product file:** byte-for-byte the files James holds (route 9 operations, BOM 8 lines; 0 stops, 0 warnings).
- **Against the migration's own route and BOM from Access (in today's ZSDIROU2 / YA00408BOM):**
  - the route is **identical**;
  - the BOM has the **same 8 components and quantities**, but:
    - the line order differs (Access 10 = SHEETMETAL11; estimate 10 = UPCSTICKER001);
    - the estimate's sheet quantities are unrounded (0.015848 vs 0.016);
    - the estimate leaves the validity dates blank (Access 19900101–20791231).
- **Rule: don't load both for the same part.** the Gift Card Header part is already in the migration files. Loading the estimate's BOM on top could pair line numbers with different components if X3 updates by line.
  - The estimate files prove the converter reproduces Access.
  - To test the estimating import in X3, use the IMPORT test part (`estimating_IMPORT/` in the hand-over zip), which is new and in nothing else.

**18 Nov – master-data email SENT to Ethan (cc Marc), with `Run5_master_data_2026-11-18.zip` (James confirmed).**
- **The zip holds:**
  - customers 6,195 rows / 335; delivery addresses 6,195; suppliers 741;
  - products 20,124; costs 20,124; BOM lines 33,122; route operations 33,864;
  - Held_addresses_for_later.xlsx; WHAT_CHANGED;
  - `estimating_IMPORT/` (the test part to load);
  - `estimating_TIM_<part>/` (Tim's original estimate + converted files: for comparison, **not to load**).
- **Not in it:** ZSDIITMSUP (offered); YA004BPSC bank (separate, confidential route).
- **The email laid out:**
  - the changes (address-fix bug, 26 held addresses, ACCCOD, placeholder supplier IDs, 32 + 35 new accounts);
  - a table of **everything provisional and who at SDI is confirming it**: SIRETs, 24 ACCCOD, expense accounts, intercompany / ledger accounts, BAL500 / PLS500, Jim's category accounts, product categories, zero costs, 2023 orders, TTI review;
  - the load order and a per-file sent / loaded / rejected report;
  - Ethan's 6 questions (region field code, country set-up, ACCCOD codes exist, **does a reimport update existing records** (the key one), bank file / XXXX, CAP500).
- **No individuals named:** expense accounts appear as a count.
- **James's follow-up to Ethan (18 Nov):** read it through before loading. Load Friday 20 Nov together, or Ethan runs test loads and feeds back. We're knowingly using placeholders to make imports work, as long as everyone knows and the users' answers keep coming.
- **SDI actions this week:**
  1. SIRET lookups (public register);
  2. one email to Claire with her questions;
  3. run `check_old_open_orders.sql` and chase Purchasing / Customer Service.
- **Follow-up SENT to Ethan (James confirmed):** read it through before loading; load together Fri 20 Nov, or Ethan test-loads and feeds back. Placeholders and provisional values are listed in section 4 of the email. Asked for per-file results and the six answers, above all whether a reload updates existing records.
- **Consequence:** the transaction extract (and Claire's same-moment aged reports) follows the master-data load, so it's Fri 20 Nov or later, not Thu 19 Nov.

**18 Nov – two emails DRAFTED, to send Fri 20 Nov (James).** The full text is in `scratchpad/drafts/DRAFTS_to_send_Fri_20Nov.md` (private: it names customers and staff, so not in git).
1. **To Claire (cc Charlotte): Finance decisions.**
   - ACCCOD: the 4 merged-account conflicts (provisional ID) and 21 customers not on her list (EU for euro accounts, else STD), listed by name and code.
   - Do staff expense accounts with open claims (18, ~£4,400) load as suppliers?
   - Confirm the accounts left out (2 intercompany, 5 ledger).
   - FR / ES suppliers: we look up the SIRETs unless Finance holds them; BAL500's tax rule; PLS500's GB VAT number.
   - Confirm Jim's category accounts (230100 / 600100 / 700100; 230500 / 600500 / 700500; 230000 / 600400 / 700400).
   - Timing of the same-moment aged reports (after the master-data load).
   - Her supplier email list (after `supplier_emails.sql`); her 29 Oct requests still open.
2. **To Jim (cc Marc, Ethan, Charlotte).**
   - The CAP500 £22,500 journal direction.
   - For the next load: X3 aged debtors / creditors as a summary by account plus the trial balance, at the same moment.
   - Confirm the X3 treatment of expense accounts (as suppliers) and of intercompany / ledger accounts (left out).
   - The sub-contract-routes answer by Friday. If `products_by_supplier_country.sql` has run by then, put the answer in.
- **Other emails still to deal with:**
  - MSP / Jack: the server restart (drafted 17 Nov; sent?);
  - Jim's sub-contract answer (needs the SQL);
  - Claire's supplier emails (needs `supplier_emails.sql`);
  - the 2023 orders chaser (needs `check_old_open_orders.sql`);
  - Live Orders: Neil's position and Q6–9 were due 18 Nov; chase 19 Nov;
  - Marc's validation of the guide screens (to draft);
  - Claire's year-end guide email (to draft);
  - the rebate due-date correction (waits on Nick Garrish);
  - training-site logins (wait on Acuity).

**18 Nov – James: add the product-supplier links (ZSDIITMSUP) and supplier bank details (YA004BPSC) to this set.** Both queries read `migration.XREF_SAGE_BPS`, which now holds 742 suppliers including the 35 new, so they need no change.
- `sql/product_suppliers_v4.sql` (read-only; grid 2) → `extract/product_suppliers.txt` → `rebuild/run.py ... --suppliers <run5 BPS>` builds ZSDIITMSUP.
- `sql/supplier_bank_details.sql` (read-only, CONFIDENTIAL) → `scripts/build_bpsc.py` → `bank_private/` only.
  - It goes to Ethan **separately, never in the general zip or in git**: a password-protected file with the password given by phone, or Acuity's secure share.
- Both go to Ethan as a follow-up to the 18 Nov master-data email.

**18 Nov – GOAL (James): "the BEST, MOST COMPREHENSIVE set of data, even if we fill gaps pending."** How we apply it:
1. **Every record that trades goes in.** No account, product, BOM, route, link or bank detail is left out for want of data.
2. **A gap the users must answer is filled with a placeholder that loads**, never left blank to fail. Each placeholder is:
   - **obvious** (it can't be mistaken for real data, e.g. SIREN `0000000nn`);
   - **flagged** (a tab in the file and a line in the hand-over email);
   - **owned** (who at SDI replaces it, by when);
   - **guarded** (the build refuses it for the dress rehearsal / go-live unless told otherwise).
3. **A gap only X3's set-up can close** (a region field code, a country's postcode rules) isn't faked. The record is held in its own file, ready to load the moment Ethan fixes it.
4. **Nothing is dropped silently:** every exclusion has a reason and an owner (the accounts left out on purpose, the held addresses).

**State of the 18 Nov set against this goal:**
- **Filled with flagged placeholders:**
  - the 11 FR / ES supplier VAT / SIRET numbers;
  - 24 + 1 provisional ACCCOD;
  - 18 expense accounts loaded as suppliers (Finance to confirm);
  - 1,164 products at cost 0 (158 stocked). 0 is the placeholder; SDI to price.
- **Held for X3's set-up:** 26 delivery addresses; DRE100 and UNI103 (their only address needs a region).
- **Being added now:** ZSDIITMSUP (product_suppliers_v4.sql) and YA004BPSC (supplier_bank_details.sql, confidential route).
- **Still to enrich:**
  - supplier remittance emails (Claire's list; `supplier_emails.sql`);
  - customer emails per purpose (statements / invoices / queries): her list's three email columns are empty on all 515 rows, so the source is Access plus Selina's invoice list, and the X3 fields are Ethan's;
  - 26 of 335 customers have no email on their default address.

**18 Nov – product-supplier links and supplier bank details built.**
- **ZSDIITMSUP** (`product_suppliers_v4.sql` → `run.py`): **14,987 pairs** (11,024 main, 3,963 alternatives); +260 / −19 against Run 4.
  - 4,139 held: product not in the product file (products not migrated).
  - The other files are identical to the morning's build (same extracts), so the rebuild is deterministic.
  - Added to the hand-over zip with the updated WHAT_CHANGED.
- **YA004BPSC** (`supplier_bank_details.sql`, 741 suppliers = the supplier file; `build_bpsc.py`, now with `SUPPLIERS` = the run's BPS .txt): **658 loaded** (626 on 3 Nov), 44 not paid by BACS (not loaded), **39 BACS suppliers with no bank details in Access** (on the Check tab, for Finance).
  - **Bank details are never placeholdered:** a wrong account could receive a payment.
  - Files: `bank_private/YA004BPSC_bank_details_MAPPED_2026-11-18.xlsx / .txt` (chmod 600). The raw query output was deleted from the uploads folder.
  - **NOT in the zip.** It goes to Ethan separately: James protects it with his own password (7-Zip, AES-256) and gives the password by phone.
- **James (18 Nov): no password on the bank file; it would only confuse.** It goes to Ethan as a plain attachment, addressed to Ethan only. It's still kept out of the hand-over zip and git, and the source stays in `bank_private/`.

**18 Nov – follow-up SENT to Ethan (James confirmed):** the updated zip (with ZSDIITMSUP, 14,987 pairs) replaces the earlier one. The supplier bank details went as a separate attachment, no password, Ethan only: 658 BACS suppliers; 44 not BACS; 39 BACS with no bank details, which Finance are following up.
- **Ethan now holds the full set:** customers, delivery addresses, suppliers, products, costs, BOMs, routes, product-supplier links, held addresses, WHAT_CHANGED, estimating IMPORT + Tim, and bank details.
- **Next:** the pre-load check (`scripts/preload_check.py`) on the hand-over set, before Friday's load.

**18 Nov – PRE-LOAD CHECK built and run on the hand-over set: 23 checks, 16 PASS, 0 FIX, 7 NOTE.** `scripts/preload_check.py <hand-over folder> <out.xlsx> [--bank <BPSC .txt>]`; result in `runs/2026-11-18/Preload_check_2026-11-18.xlsx`.
- **PASS (structural: these would be rejected or load wrong):**
  - one default address per customer;
  - ACCCOD is ID / EU / STD; tax rules set;
  - delivery addresses match customers address for address;
  - supplier codes unique; every FR supplier has a VAT with the right key and a SIRET that passes Luhn and matches the SIREN; ES VAT format;
  - bank: every row's supplier is in the supplier file, and BIDNUM = XXXX + 14 digits;
  - product codes unique; categories valid;
  - every cost, BOM parent / component, route product and product-supplier link points at a product (and supplier) in the files;
  - every route work centre is one we map to.
- **CALIBRATED against Run 4 (lesson: check against what X3 actually rejected, not a stricter idea of it).** The first run flagged 561 records, but the same patterns are on customers and suppliers X3 **loaded** in Run 4. They're now **NOTE\*** (data quality, worth tidying in Access, not a reason to stop):
  - 349 postcodes not in the country's usual format (306 GB, e.g. "FAO-", "LE5"; 33 DE holding GB postcodes: wrong country?);
  - 171 GB addresses with no postcode;
  - 26 default addresses with several emails in one field;
  - 3 GB supplier postcodes ("LANCS BB5");
  - 12 US / AU / AE / CA addresses with a region that X3 accepted (EGO100, AE, default address).
  - **So the six customers' Run 4 failures came from our unapplied fixes**, not regions in general. DRE100 and UNI103 are in the file and may load now.
- **NOTE (placeholders, 1,172):** 8 mocked FR / ES suppliers + 1,164 products at cost 0. The 3 mocked SIRET site numbers (GAL500, ICE500, BUR500) are on the supplier file's "Supplier ID fixes" tab. Plus the held-addresses file.
- **Run it on every hand-over from now on.** FIX must be 0 before a set goes to Ethan.

**End of 18 Nov. Next:**
- **Fri 20 Nov:** load with Ethan (or his test-load feedback); send the Claire and Jim drafts; then the transaction extract after `views_v2.sql` (`add_new_accounts_2026-11-18.sql` already run), with Claire's same-moment aged reports; three-way reconciliation.
- **Queries for James when convenient:** `supplier_emails.sql` (Claire's list), `check_old_open_orders.sql` (2023 orders), `products_by_supplier_country.sql` (Jim, Friday).
- **Waiting:** Ethan's 6 answers; Finance decisions; TTI (25 Nov); Neil / Q6–9 (chase 19 Nov).

**18 Nov (late) – Ethan's reply:** too much is still open with SDI users, so he will **push the imports through himself today, note the issues and relay them in one email**. Missing records go through on Fri 20 Nov.
- **His goal for go-live: Products, Customers, Suppliers, BOMs, Routes and Supplier Products fully ready, with "no excluded records and no import errors".**
- He asked for the **Supplier Banks import (YA004BPSC): it has never been tried.** That answers our question: it was not loaded in Run 3 or 4. It was attached to the follow-up; re-send it.
- **"No excluded records" needs agreeing:** some exclusions are scope by design, some are pending SDI. Counts from the 18 Nov build:
  - **Scope, out by design (not trading in 24 months, or not a trading account):**
    - 22,256 dormant products, with their 7,743 BOMs and 7,323 routes;
    - 4,139 product-supplier links on those products;
    - intercompany (2) and ledger (5) accounts;
    - 56 expense accounts with nothing open;
    - 44 suppliers not paid by BACS (no bank row, as the template asks).
  - **Pending, must be resolved for go-live:**
    - **129 products held:** two Access codes become the same X3 code under the code rule (e.g. "BOP METAL0006" and "BOPMETAL0006"). SDI must decide which keeps the code, and give the other one a new code.
    - 268 BOMs and 318 route operations on products held as bought-in (category decision);
    - 157 BOM lines with no quantity in Access; 9 BOM components not in the product file; 5 exact repeat lines;
    - 26 held delivery addresses (X3 country set-up, Ethan);
    - ISO100 (no address);
    - 39 BACS suppliers with no bank details (Finance).
- **Reply SENT to Ethan (James confirmed):** go ahead with today's test loads and one issues email; the supplier banks are on the earlier follow-up (no re-attachment); "no excluded records" agreed for everything that trades, with the scope / pending split above. **Next: Ethan's issues email.** Work it against the pending list. Anything failing outside that list is new.

**19 Nov – the session moved to a fresh machine overnight: the scratchpad is EMPTY.**
- **Lost:** every private working file: the hand-over set and zip, `run5_master/`, `runs/2026-11-18/` (extracts and outputs), `bank_private/`, `ar_ap_signoff/`, `finance_private/`, `drafts/` (the Friday emails to Claire and Jim), Claire's uploads, and the register builder (`register/`, `acuity_register/`).
- **Safe:**
  - everything in git (scripts, SQL, this runbook), which rebuilds every file from fresh extracts;
  - Ethan already holds the hand-over zip and the bank file.
- **Lesson:** the scratchpad is NOT durable. Private outputs James needs to keep (bank, Finance, drafts) must also be saved on SDI's side when produced. Anything rebuildable needs its inputs (the extract outputs) kept by James.

**19 Nov – Sue Rogers (Customer Services, 18 Nov 16:09): the new Sage codes for 7 Access customers, and are they all on the Sage test site?**
- **From git:**
  - CRC01 → **CRC100** (new 18 Nov; in Ethan's test load today);
  - CRL02 → **CUC100**, ISL03 → **INN101**, SSP02 → **SSP101** (new accounts of 27 Oct, loaded in Run 3 / 4).
- **HCL01, HCC01, GOO07:** original accounts matched by name, a list not kept in git. `sql/lookup_customer_codes.sql` (read-only) reads them from `migration.XREF_SAGE_BPC`.
- **Answered from SDILive (`lookup_customer_codes.sql`, 19 Nov; the first run failed with Msg 208 because SSMS was on `master`, so `USE SDILive` was added):**
  - CRC01 → CRC100 (new account, CRC Industries Europe BV; no ledger entries; in Ethan's load today);
  - CRL02 → CUC100 (new account, Cucina IFG);
  - GOO07 → GOO100 (matched by name, Goodfellow & Goodfellow);
  - HCC01 → HUT100 (name, Hutchison Catering);
  - HCL01 → HER100 (name, **Hertfordshire Catering** Ltd; Sue wrote "Hertfordshire College");
  - ISL03 → INN101 (new account, **Innovate Services** Ltd; Sue wrote "Impact Food Group". Cucina's Access name is "Cucina IFG", so check she means ISL03);
  - SSP02 → SSP101 (new account, SSP UK; note SSP100 is also SSP UK).
- **On the test site:** all except CRC100 were in the customer files loaded in Runs 3 / 4 (only the six address-rejected customers failed). CRC100 arrives with today's load.
- **Reply SENT to Sue (cc Selina; James confirmed, 19 Nov):** the 7 codes, all on the test site except CRC100 (in this week's load); SSP UK also has SSP100. The name differences weren't raised: Innovate Services is part of Impact Food Group (as "Cucina IFG"), and Hertfordshire Catering is her "Hertfordshire College". The codes come straight from the cross-reference.
- **Lesson:** when the code lookup is exact, a different trading name isn't a doubt. Only query a user when the code itself doesn't resolve.

**19 Nov – Live Orders: visual dashboard, data contract and integration plan (James: build the visualisation; automate imports / exports; what X3's UI offers; the SDI portal; an AI layer).** Jira SCRUM-329.
- **Data contract:** `build_live_orders.py` now also writes `SDI_Live_Orders_<date>.json` (schema `sdi.live_orders/1`), the board's data as one file. No calculation changed. It holds customer names: `runs/` only, never git.
- **`live_orders_dashboard.html` (new, self-contained, read-only):**
  - KPIs; works orders by due week × RAG; hours by week × shop (Metal / Joinery / Acrylics); hours by work centre;
  - bought-in material demand against supply (short = needed − stock − on PO − on WO);
  - filterable works orders with exploded BOMs.
  - **Data:** choose / drop the .json, or `?data=<url>`, or `window.LIVE_ORDERS_DATA`.
  - **Tested** in Chromium on synthetic data: light and dark mode, no errors, phone width fits.
- **`INTEGRATION_PLAN.md`:**
  - what the X3 UI allows without development (enquiry exports, Requester, export / import templates as **recurring batch-server tasks**, data dictionary, landing pages; REST / GraphQL / SOAP via a connected app, which needs Acuity);
  - stages 1–5: Access → X3 manual exports → scheduled exports → API → AI;
  - the portal (`GET /api/live-orders` + one tile; **built beside the portal, not in its files**, after the 14 Nov estimating break);
  - the AI layer: daily exceptions briefing, plain-English questions, draft POs / reschedules only via approved imports.
- **Self-serve list while Marc is silent (James's Super administrator login on the training site):**
  - read-only enquiries + exports, Requester, data dictionary, templates;
  - training site only, agreed first: the estimating IMPORT test load after Ethan's load, and checking whether Connected applications is visible (look, don't create);
  - Acuity only: production / TEST credentials, user fields, webhooks, Safe X3, licence / rate limits.
- **Email to Matt and Charlotte drafted (19 Nov)** on why SDI needs its own development access:
  - the Access SupplyChain dependency; the AI strategy; business knowledge over platform knowledge; speed and skill;
  - Acuity's non-response and the evidence of what we've built (estimating converter, Live Orders);
  - a proposed split (Acuity own the platform; SDI develop on its own data; TEST first, sign-off, audit);
  - asks: agreement, pressure on Neil (owner and date this week, TEST by 27 Nov), the contract position.
  - **James to send. Not yet confirmed.**

**19 Nov – X3 UI automation built: `sagex3/integration/x3_ui/` (James: automate filtering and exporting data sets through the X3 web UI, for Live Orders, BOMs, routes etc.).**
- **Why UI automation:** no API / batch-server access yet (SCRUM-329). Playwright drives the X3 web screens as a user would: open the function, fill the criteria, Search, Export, save the file to a dated folder.
- **`x3_ui.py`:**
  - `login`: James signs in once, incl. Sage ID / MFA; the session is saved in his profile, **never git**;
  - `record <FUNCTION>`: Playwright's inspector, to capture each screen's selectors once;
  - `export [names]`: runs the data sets, logs to `run_log.json`, takes a screenshot of any failed step and carries on;
  - `list`.
- **Read-only:** any step aimed at Save / Create / Delete / Post / Validate is refused; imports are not automated.
- **`datasets.json`:**
  - Live Orders: so_lines (CONSCSP), po_lines (CONSCPO), works_orders, wo_materials, wo_operations, stock (codes to confirm);
  - master data: products, boms, routes, customers, suppliers, via Exports templates exported to the client;
  - reports (off): CONSSMJ, CONSCSF, CONSCPS.
  - The X3 address pattern is to confirm on first login.
- **Tested 19 Nov against a mock screen in Chromium:** fill + relative dates, untick, search, wait, download saved, Save refused. **Not yet run against X3:** X3 isn't reachable from the cloud session, so it runs on James's PC.
- **Next:**
  1. James confirms the address pattern, captures so_lines and po_lines, runs them, and sends the files;
  2. write the X3 source adapter (X3 export layouts → the SOH / POH / SMR / WOR grids `build_live_orders.py` reads), so the board and dashboard run on X3 data;
  3. switch to the API when Acuity grant it.
- Can be scheduled daily with Windows Task Scheduler.

**19 Nov – SQL files NOT in git, lost with the old machine (`*.sql` is git-ignored unless force-added):**
- `sagex3/production/live_orders/live_orders.sql`: the Live Orders extract.
  - **Fallback:** `rebuild/sql/extract_transactions.sql` has the same grids (CHECK, WOR, SOH, POH, SMR) and the engine reads its output (README section 3).
  - **James to send his copy** (it was in `SDI_Live_Orders_python.zip`, 16 Nov) to commit.
- `partner_revenue.sql`, `_2`, `_3`, `quantity_rebates_sales.sql`: finance rebate queries. They were kept in the private finance folder, also lost. James may hold copies from running them. Re-create on request; **finance-only, never in git**.
- `xref_sage_codes.sql`: generated by design from `xref_sage_codes_TEMPLATE.sql` + `make_xref_inserts.py` (names stay out of git). Not a loss.
- **Rule:** every new non-private `.sql` is committed with `git add -f` in the same commit that first uses it. Check: `comm` of the `.sql` names in the runbook against `git ls-files "*.sql"`.


**20 Nov – Live Orders on X3 without Acuity: what happened with the browser route, and the API route built (James: "WE NEED THE ENTIRE SOLUTION TODAY"; "we are waiting for no one").**
- **The browser route (`x3_ui.py`) is blocked by the Sage ID check:**
  - a new browser is asked for Sage ID / MFA every time;
  - James's Sage Verify app (Pixel 9a) shows no code or prompt, while his everyday Edge is never asked.
- **`use-browser` (run X3 on a copy of the everyday Edge profile) failed:**
  - the copy needs Edge closed. I told James to run `Stop-Process -Name msedge`, which also closed this chat (it runs in Edge). **Mistake: never kill all Edge processes.**
  - Even when copied, Edge's sign-in cookies are tied to the original profile, so a copy isn't trusted. Dropped.
- **What James found as Super administrator on the training site (looked only, nothing created):**
  - Administration → Authentication → **Connected applications**: only "Sage Cloud Manager" (Sage's own, user cloudmanager: **leave alone**); "New connected application" is available;
  - Administration → Endpoints → **Sage X3 Services**: `x3-services_X3ERPV12` exists, so the GraphQL API is there.
- **Sage's documentation isn't readable from the cloud session:**
  - developer.sage.com blocks automated requests (Cloudflare), and the online help now redirects there;
  - the network allowlist was widened (developer.sage.com, online-help.sageerpx3.com, online-help.sagex3.com), but it didn't help.
  - Confirmed from public sources only: client ID + secret (shown once); an HS256 JWT signed with the secret (iss = client ID, iat / exp within the app's token validity, aud = the endpoint per a Sage community post); a Bearer header plus `x-xtrem-endpoint`; GraphQL at `/xtrem/api`; REST at `api1/x3/erp/<folder>/<class>?representation=<rep>.$query` with `$next` paging.
  - **So the client finds the exact URL / token form on the site itself (`probe`); nothing is assumed.**
- **Built and pushed (all read-only towards X3):**
  - `sagex3/integration/x3_api/x3_api.py` + README:
    - `setup` (secret typed hidden, saved in `%USERPROFILE%\.sdi\x3_api.json`, **never git / email**);
    - `probe` (tries 4 URLs × 3 audiences × with / without the endpoint header; saves the one X3 accepts; otherwise prints X3's answers, no secret);
    - `schema`, `draft` (writes `api_datasets.draft.json` from the schema, with sales / PO lines exploded);
    - `pull` (paged; writes `<name>.csv` / `.json` under `%USERPROFILE%\SDI_X3_exports\<date>`, same names as the screen exports);
    - `rest`, `query`. Mutations refused; GET only for REST.
  - `sagex3/production/live_orders/x3_source.py` + `x3_columns.json` (**force-added: `*.json` is git-ignored**). The X3 data sets (csv / xlsx / json) → the WOR / SOH / POH / SMR extract the engine reads:
    - open qty = ordered − delivered / received;
    - `dd/mm/yy` and ISO dates handled; stock status A only;
    - `--check` shows which X3 column fed each field. **The map is PROVISIONAL** until the first real pull.
  - `build_live_orders.py`: products can also come from an X3 products export (.csv / .json).
  - `run_x3.py`: pull (api / ui) → adapter → engine → `%USERPROFILE%\SDI_X3_runs\latest.json` + `status.json`. Keeps 60 runs; exit 0/1 for Task Scheduler.
  - `sdi-intelligence-backend/live_orders_routes.py`: `GET /api/live-orders/latest` and `/status` (X-SDI-Key), `/dashboard` (no data in it). Mounted with two lines in `app.py`: **James's change, when ready.**
  - `live_orders_dashboard.html`: opened as `/api/live-orders/dashboard#key=<key>`, it loads `/latest` with the key. The key after `#` never reaches the server and is removed from the address bar.
- **Tested 20 Nov against a mock X3** (checks the JWT signature / claims and the endpoint header; pages its data):
  - probe found the form, then schema, draft, pull with paging and line explode, and the mutation refused;
  - the adapter took a UI-style CSV (`;`, `dd/mm/yy`, "1,200") and API JSON, and dropped Q stock;
  - the engine built 5 WOs (RAG 1 / 2 / 2); the portal answered 401 without the key and 200 with it;
  - the dashboard loaded through the portal with no errors.
  - **Not yet tested against the real site.**
- **James's next steps (training site):**
  1. create the connected application (README §1: `SDI Live Orders read-only`, token 600 s, about 3 months);
  2. `setup`, `probe`, `schema`: send Claude the output (no secret in it);
  3. `draft` → `api_datasets.json` → `pull`;
  4. `x3_source.py --check`, then fix the column map;
  5. `run_x3.py`;
  6. mount the router, add the portal tile.
- **Rules learnt today:**
  - never kill all Edge processes;
  - a copied browser profile does not carry the Sage sign-in;
  - the connected application's **secret goes only into `setup`** (never chat, email, screenshots);
  - the API user should have enquiry-only rights before production;
  - "Sage Cloud Manager" is never touched.

**20 Nov – RECIPE: re-create the X3 API access after an environment clear-down (James: "we will lose these settings when they clear down the environment").**

Keep this up to date with every setting we choose. **Never write the secret here:** after a clear-down a new one is generated anyway.

- **Site / folder:** `https://sdi-displays-trn.uk.sagex3.com`, solution X3ERPV12, folder **SDIMIG**. James's role is Super administrator.
- **Already on the site (Sage's, never touch):**
  - Connected application "Sage Cloud Manager" (user cloudmanager);
  - Sage X3 Services endpoint `x3-services_X3ERPV12`. It has its own Sage client ID and an internal URL (`…svc.cluster.local:8240`), so it's reached through the public site.
- **Connected application** (Administration → Administration → Authentication → Connected applications → New):

  | Field | Value | Why |
  |---|---|---|
  | Name ✱ | `SDI Live Orders read-only` | |
  | Url ✱ | `http://localhost:8071` | descriptive only: the SDI Intelligence portal that calls X3 |
  | Active | ticked | |
  | Client ID | generated by X3 on Save | copied into `x3_api.py setup` (it isn't a secret, but it changes on re-creation) |
  | Tokens validity ✱ | `300` (seconds) | default; `setup` token lifetime 300 matches |
  | X3 Connector | **blank** | the "Sage X3 Connectors" list is empty on our site (20 Nov); not required |
  | Allowed user | **SDIJG** (James's own login; SDI logins are SDI + initials; found by filtering the Users pop-up on Gray) for training only | **before production: an enquiry-only user** |
  | Secret | shown once on Save → straight into `setup` | never chat / email / screenshot / git; "Regenerate secret" on the form if lost |

  The form also has a "Tokens currently valid" tab (Token ID, Issued at, Expires in, Subject), so the client sends a `jti` token ID.
- **On the PC** (`C:\SDI_X3\SDI_X3\integration\x3_api`):
  1. `python x3_api.py setup`. The answers:
     - site as above; folder SDIMIG; endpoint = the Administration → Endpoints row for folder SDIMIG (to record here once seen);
     - connector: Enter;
     - client ID from the form; X3 user = the Allowed user's login; secret pasted, hidden.
  2. Then `probe` → `schema` → `draft` → `api_datasets.json` → `pull`. Saved privately in `%USERPROFILE%\.sdi\x3_api.json`.
- **Endpoints (Administration → Administration → Endpoints, 20 Nov):** `syracuse`; **`X3ERPV12_SDIMIG`** (folder SDIMIG); `X3ERPV12_SEED`; `X3ERPV12_X3`; `X3ERPV12_ACUX3` ("We are SDI", folder ACUX3, the only one with Use Sage AI ticked: **leave alone**). The X3 Service and X3 Connector columns are blank on every row. **In `setup`, the endpoint is `X3ERPV12_SDIMIG`.**
- **SIGN-IN THAT WORKS (20 Nov, `claims` test on training): GraphQL `POST /xtrem/api` → `200 {"data":{"__typename":"RootQueryType"}}`.**
  - Header `Authorization: Bearer <JWT>` plus `x-xtrem-endpoint: X3ERPV12_SDIMIG`.
  - JWT HS256 signed with the secret. Claims:
    - `iss` = client ID;
    - `sub` = the allowed user (SDIJG): unknown or missing gives **Error 42**;
    - **`aud` present but EMPTY (`""`)**: the endpoint name or no aud gives **Error 45**;
    - `iat` / `exp` in **seconds**: milliseconds gives **Error 21**.
  - With the wrong endpoint name (`SDIMIG`), every JWT got *"Cannot read properties of null (reading 'info')"*.
  - **Seen:** once one token had worked, later tokens in the same run were let through even when expired or without `iss`. X3 seems to keep the sign-in open briefly. Not relied on.
  - REST `/api1/x3/erp/SDIMIG/...` with an endpoint-named aud gave Error 45; to re-test with the empty aud.
  - `x3_api.py` now defaults to the empty aud, and `probe` tries it first.
  - **CORRECTION (20 Nov, after the clone):** `probe` still got *"reading 'info'"* even with the empty aud. The only difference from the `claims` test that got in: **`probe` sent a `jti` (token ID)**, added after seeing the "Tokens currently valid" grid.
    - With a `jti`, X3 looks the token up in its own issued-token list and finds nothing. **`jti` removed. Never send one.**
    - So the *"info"* error came from the `jti`, not (only) the endpoint name. The endpoint `X3ERPV12_SDIMIG` and the empty aud are what the next check needs.
  - **First run from the clone (`C:\SDI_X3\repo`):** clone OK (3,610 objects); old copies moved to `C:\SDI_X3\_old`.
  - **Error 27 (`schema`, 20 Nov):** the token's whole life (`exp` − `iat`) was 330 s, more than the app's 300 s Tokens validity. The `claims` tokens that got in lived 270 s. **Fix: life = token validity − 30 s.** Error codes seen: 21 = timestamps in milliseconds; 27 = lifetime over the validity; 42 = unknown or missing `sub`; 45 = wrong or missing `aud`.
- **Lesson (20 Nov):** a copy command run from `PS C:\ClaudeVision>` put a stray `x3_api.py` in James's estimating folder. **Always `cd C:\SDI_X3\SDI_X3\integration\x3_api` first, and check the prompt before any copy.** Never put files in `C:\ClaudeVision`. The stray file is removed only after checking it's today's.
- **20 Nov – SIGNED IN AND THE SCHEMA READ.** `probe`: `GraphQL OK … /xtrem/api (aud=empty, endpoint header=yes)`. `schema`: **13,095 types**.
  - **Nodes for Live Orders (pinned in `x3_api.py` NODES):**
    - `x3Manufacturing.workOrder` and `.workOrderProductLine`, `.workOrderMaterialLine`, `.workOrderOperationLine`;
    - `x3StockData.stock`;
    - `x3Sales.salesOrderLine`;
    - `x3Purchasing.purchaseOrderLine`;
    - `x3MasterData.product`;
    - `x3ManufacturingData.manufacturingBomLine` and `.workCenter`;
    - `x3Manufacturing.routingOperation`.
  - **Also there:** stockJournal, allocation, workOrderSuggestion, purchaseOrderQuantityLine, salesDelivery, invoices, finance, etc.
  - **REST:** `/api1/x3/erp/SDIMIG/...` gives *"Endpoint not found: … dataset SDIMIG"*, so REST wants the endpoint name in the path. Not needed: GraphQL works.
  - **Next:** `draft` (writes `api_datasets.json` from the pinned nodes, Live Orders sets enabled), then `pull --limit 3` (a trial into `SDI_X3_samples`, prints **column names only**), then the column map.
- **20 Nov – first trial pull on training (`pull --limit 3`).**
  - **Field counts:** workOrder 67, workOrderProductLine 62, workOrderMaterialLine 67, workOrderOperationLine 109, stock 50, salesOrderLine 159, purchaseOrderLine 182, product 152, manufacturingBomLine 40, routingOperation 60, workCenter 34.
  - **Data:** **SO and PO lines came back (3 each); works orders, materials and stock gave 0 rows.** SDIMIG holds the migration's master data; open WOs and stock arrive at the go-live run.
  - **`x3_columns.json` mapped to the real names:**
    - **SO:** salesSite.code, salesOrder.id, soldToCustomer._id, orderDate, requestedDeliveryDate, shippingSite.code, lineNumber, product.code, productDescriptionInUserLanguage, salesUnit.code, quantityInSalesUnitOrdered − quantityInSalesUnitDelivered, grossPrice.
    - **PO:** purchaseSite.code, purchaseOrder.id, orderFromSupplier._id, orderDate, lineNumber, product.code, receiptSite.code, purchaseUnit.code, **remainingQuantityToReceiveInPurchaseUnit** (net, used alone), expectedReceiptDate, grossPrice, currency.code; **`isClosed` lines dropped**.
  - **Tested** on X3-shaped mock rows.
  - **WO / stock column names:** a trial against Sage's demo folder **SEED** (`pull --limit 3 --endpoint X3ERPV12_SEED`). `--endpoint` is refused without `--limit`, and the output goes to `SDI_X3_samples\<date>_<endpoint>`, never the exports. Read-only.
- **20 Nov – SO/PO mapping confirmed on the real sample** (`x3_source.py --check`): all fields found, 3/3 rows kept each. Only SO `CUSORDREF` and `CUR` are not on the line (they're header-level).
  - **SEED trial refused:** *"User does not exist for X3 user SDIJG"* (no X3 user for SDIJG in Sage's demo folder). **Not pursued:** creating a user there is an admin change.
  - **Instead, `x3_api.py columns`** prints the WO / stock column names from the saved schema (`api_datasets.json`), with no call to X3.
  - **Fixed:** `pull` crashed writing `api_log.json` when every data set failed (folder not created).
- **20 Nov – works orders and stock mapped** (names from `x3_api.py columns`, i.e. the training schema).
  - **WOR from `x3Manufacturing.workOrderProductLine`** (`wo_products`). It's used instead of the `workOrder` header when both exist. Fields:
    - works order: workOrder.number; product: product.code; version: majorProductVersion.code;
    - for: salesOrder, customer.code; status: workOrderStatus;
    - quantities: expectedQuantity, totalCompletedQuantity, actualRejectedQuantity;
    - dates: _createStamp, startDate, endDate.
  - **SMR from `x3StockData.stock`:** stockSite.code, product._id, quantityInStockUnit, lot, location.code, status.code (A only).
  - **Tested end to end** (adapter → engine) on X3-shaped mock rows: 1 WO, AMBER, as worked by hand.
  - **For later:** `workOrderMaterialLine` carries X3's own requiredQuantity / allocatedQuantity / shortageQuantity. Once WOs exist in X3, the board's material status can come from X3's allocations instead of its own sharing-out.
- **20 Nov – INCIDENT: the first full pull knocked over X3 Services on training.**
  - The SO request got *"socket hang up"*, then the PO request got *"connect ECONNREFUSED 10.62.127.172:8240"* (the internal X3 Services / GraphQL service).
  - **Cause (ours):** each request asked for **200 rows × 159–182 fields** with their linked records.
  - **Checks given to James:** the X3 screens (separate service; should be fine); `probe` again in 5 min; if still refused after ~15 min, tell Acuity (Ethan shares the site).
  - **Fix:**
    - **`LEAN` field lists**: only what the board uses, 4–17 fields per data set (`draft --all` gives every field, for exploring with `--limit` only);
    - **50 rows per page**, a 1 s pause between pages;
    - **back-off** on 5xx or connection errors (15 / 45 / 120 s), then that data set is given up.
  - **Rule:** never pull every field in bulk; trials only, with `--limit`.
- **Master data from X3:**
  - **products** (code, productCategory.code, localizedDescription1–3) and **BOMs** (parentProduct.code, componentProduct.code, linkQuantity; lines whose validity has ended are skipped) are now read from the API pull;
  - `run_x3.py` takes them from the same pull by default; both are in the default pull.
  - **Routings:** still the route load file, until real `routingOperation` rows show X3's time units (setupTime / runTime / rate / baseQuantity / managementUnit / runTimeType). A `pull routes --limit 3` trial will show them; routing data names no customers.
- **Results to fill in as we find them:**
  - the endpoint name;
  - the GraphQL path / audience / header `probe` accepted;
  - whether REST works with the same token;
  - the node paths `schema` shows for works orders, materials, operations, stock, SO / PO lines, products, BOMs and routes;
  - the column-map corrections.

  (`api_datasets.json` and `x3_columns.json` are committed, so they survive a clear-down.)
- **After a clear-down:**
  1. re-create the connected application from the table;
  2. `setup` with the new client ID and secret;
  3. `probe`.

  Nothing else changes.
- **20 Nov – first real run on the training site.**
  - The connected application was saved and the secret regenerated (no tokens existed). **Client ID recorded in James's private settings, not here** (it changes on re-creation).
  - `setup` answers: site / folder / endpoint / connector all defaults (`SDIMIG`, `x3-services_X3ERPV12`); user **SDIJG**; token 300.
  - **`probe` result:**
    - `/xtrem/api` and `/xtrem/graphql` **exist** (401); `/api` and `/graphql` don't (404); REST `/api1/x3/erp/SDIMIG/...` also 401.
    - Every 401 says *"Cannot read properties of null (reading 'info')"*, whatever the audience or header.
    - **Reading:** X3 looks the bearer token up in its own list of issued tokens (the connected application's "Tokens currently valid" grid, last column "Information") and finds nothing. Our self-signed JWT must first be **exchanged for an X3-issued access token**.
  - **Added `x3_api.py diagnose`.** It shows how X3 answers no sign-in / junk / wrong secret / unknown client / our JWT. It then tries the token-exchange addresses (`/auth/oauth2/token`, `/oauth2/token`, `/auth/token`, …) in four forms (JWT bearer assertion, client credentials as form / Basic / JSON). On success it saves `token_url` + `token_mode`, and every command then exchanges and caches the access token automatically.
  - Tokens and secrets are hidden in all output. Tested against a mock with an exchange.
- **Lessons for James's PowerShell steps:**
  - give **one command per box**: pasting whole instructions ran `edit` / `help`;
  - **"Enter" = accept the [bracketed] answer**;
  - a prompt can show a wrong answer from an earlier try: the typed answer replaces it;
  - right-click pastes in PowerShell, and nothing shows for the secret.

**20 Nov – Ian Knight's request (19 Nov): every part one customer has ordered over 3 years, and the ones they've stopped ordering.**
- **Query:** `sagex3/reports/customer_parts_history.sql` (read-only, SDILive, force-added).
  - The committed copy has the placeholder `XXXXX`; James's copy has the account code set (scratchpad). **The code and name are not in git.**
  - Grids:
    - **CHECK:** lines, parts, earliest / latest dates found;
    - **SUMMARY:** one row per part; first / last ordered; lines / qty in the 2 years before against the last 12 months; status STOPPED / NEW / Still ordering; STOPPED first;
    - **DETAIL:** every order line, sorted by part, description, date.
- **Source:** order lines from `COR_TBL` (as the rebate report), descriptions from `PMA_TBL` (TOP 1 per part).
  - Assumes `COR_CUSTOMER_CODE` / `COR_ORDER_STATUS` exist on `COR_TBL` as on `ASC_COR_TBL`. **If Msg 207, switch the FROM to `ASC_COR_TBL`.**
  - If CHECK's earliest date is well after 3 years ago, older lines may be elsewhere.
- **Status:** query sent to James. Reply to Ian drafted in chat (James to send). Results go to Ian only; never in git.
- **First run (20 Nov):** 1,445 order lines, 330 parts, earliest 24 Nov 2023 (the full 3 years); 119 STOPPED.
  - Many "stopped" parts were the same item re-coded and still ordered (prefix BOT- / SRS- / SRS02- added or dropped, ` OS` suffix).
  - **v2 summary:** a `core` code (customer prefix and OS / CO / CH suffix removed) gives the statuses RE-CODED (with `similar_code_still_ordered`), STOPPED, NEW, Still ordering, and Not a product (carriage, rework, installation, respray, etc.).
  - Checked on the run's codes: **102 truly stopped, 16 re-coded, 1 not a product.** v2 sent to James to re-run.
- **v2 run (20 Nov):** matches the check exactly: STOPPED 102, RE-CODED 16, Still ordering / NEW 202, Not a product 10 (= 330).
  - The largest "stopped" quantities are one-off June 2024 bulk orders (a fit-out), not lost repeat lines.
  - One negative line (a correction, 18 Nov).
  - The workbook (Summary + Detail tabs) is to be built by James from the SSMS grids. Email drafted; **not yet sent**.
- **Workbook built (20 Nov)** from the pasted v2 grids, taken from the session transcript so nothing was retyped. Checked: 330 / 1,445 rows.
  - **Tabs:** Read me (counts and definitions), Summary (colour-coded status, filters), Detail (adds qty outstanding).
  - **Status split:** STOPPED 102, RE-CODED 16, Still ordering 57, NEW 145, Not a product 10.
  - Scratchpad only, never git: it names the customer. Final email drafted in chat. **SENT to Ian by James (20 Nov). Done.**
- **20 Nov – `diagnose` on training (after copying the new `x3_api.py` from the zip view into the real folder).** The findings:
  - **No sign-in:** 401 Basic realm=Syracuse.
  - **Junk bearer:** *"Oauth2 Bearer authentication – No 'oauth2' or 'sageId2' in http query"*, so non-JWT bearers go to the OAuth2-server route.
  - **Any JWT** (wrong secret, unknown client ID, or ours): the same *"Cannot read properties of null (reading 'info')"*. So JWTs are taken as connected-app tokens, but **a lookup fails before the client or secret is checked**.
  - **Token-exchange URLs** (`/auth/oauth2/token`, `/oauth2/token`, `/auth/token`, `/xtrem/token`, …): none exist (404, "bad url", or a login redirect). There's no exchange: the self-signed JWT is sent directly.
  - **Leading suspect:** the endpoint name. We sent `SDIMIG` as `x-xtrem-endpoint` and `aud` (a guess). **Next:** James screenshots Administration → Endpoints (name + folder); then set `endpoint` and re-run `probe`.
  - Second suspect: the connected application's blank X3 Connector (the Sage X3 Connectors list was empty).
  - **Lesson:** the browser download went into the zip view in Explorer, not the real folder. Copy files into `C:\SDI_X3\SDI_X3\...` and check with `python x3_api.py -h`.

**RULE (James, 20 Nov): NO MORE ZIPS.** "It's horrible tech."
- **Why:** three zips, two "-old" folders, a download saved into a zip view, and `x3_api (1)` copies caused today's wrong-file and wrong-folder slips.
- **From now on:** James's PC has one linked copy of the project at **`C:\SDI_X3\repo`** (`git clone --branch claude/eloquent-babbage-o9etz3 --single-branch https://github.com/jbgray1874/claudevision.git repo`).
- **To update after Claude pushes:** `cd C:\SDI_X3\repo; git pull`.
- **Work folders:** `C:\SDI_X3\repo\sagex3\integration\x3_api`, `...\sagex3\production\live_orders`, and `C:\SDI_X3\repo\sdi-intelligence-backend` (portal files there are for reference; James's live portal is unchanged).
- **It never touches `C:\ClaudeVision`:** it's a separate folder and clone. The 14 Nov breakage was a checkout *inside* `C:\ClaudeVision`.
- **Old copies are moved, not deleted:** `C:\SDI_X3\_old` (SDI_X3, SDI_X3-old, SDI_X3-old2, the zips).
- **Unaffected:** settings (`%USERPROFILE%\.sdi\x3_api.json`, the X3 secret) and data (`SDI_X3_exports`, `SDI_X3_runs`) live outside the repo.
- **Claude:** push before saying "updated"; no zips; no file-by-file downloads for code. Private outputs (customer workbooks etc.) are still sent as files, never committed.

**20 Nov – Live Orders in the SDI Intelligence portal (James: "we will build in the SDI Intelligence portal").**
- **RULE (James):** no approach to Acuity about the API or the portal ("they have their own developers"). We build it ourselves.
  - **Production:** James will have admin on the live site too, so the connected application is set up there by us, with the same recipe (above).
  - Before go-live: an enquiry-only API user instead of SDIJG.
- **Installer:** `sdi-intelligence-backend/add_live_orders_to_portal.py`.
  - **Default:** a preview that changes nothing. `--apply` backs up (`.bak-<stamp>`) and then only adds:
    - the router and dashboard files next to `app.py`;
    - 3 lines in `app.py` after the HR router;
    - a "Live Orders" menu item (Overview group), its page (the dashboard in a frame, given the portal key after `#`) and its label;
    - `LIVE_ORDERS_RUNS=<full path>` in `.env` (the service runs as a system account, so `~` would be wrong).
  - Re-running does nothing.
  - **Live service folder:** `C:\ClaudeVision\sdi-intelligence-backend` (NSSM service SDIIntelligence). Restart the service after `--apply`.
- **Tested on a copy of the portal:**
  - preview / apply / re-run; the real `app.py` serves the page with the menu item;
  - `/api/live-orders/latest`: 401 without the key, 200 with it; dashboard 200; the HR endpoints still answer;
  - in a browser, clicking "Live Orders" shows the dashboard inside the portal, with no errors.
- **SECURITY (found while testing, not caused by this work):** `sdi-intelligence-backend/.env` **is committed to git** (on `main` and this branch; commit 7cad363 "Complete sync"). It holds the SDILive SQL login and the BrightHR client secret. The portal page also has the portal API key written into it.
  - **Recommended to James:** (1) change the SQL password and the BrightHR client secret, putting the new values in the live `.env` only; (2) stop tracking `.env`, done with care, because untracking it carelessly could delete the live `.env` on a later pull in `C:\ClaudeVision`. **Awaiting James.** Values are never written here.
- **Where the Live Orders requirements are recorded:**
  - section 20 (LO-00..05 analysis); 22.11 (board built, SCRUM-241 / 245–249); 22.13 (first live run);
  - 22.20 (Dave's sheet re-analysed: his "game changer" notes); 22.23 (Dave's 26 Oct request and the Monday copy-over); 22.26 (focus on X3);
  - `sagex3/production/live_orders/README.md` and `INTEGRATION_PLAN.md`; the docstring in `build_live_orders.py`.
  - The 12 questions to Rachael and Liz (13 Nov) were due today (Fri 20 Nov).

**20 Nov – Live Orders workbook, Production's folder, history and Regenerate (James: a spreadsheet "like Access's but super flash", editable; the portal sits on top of `K:\Operations\Reporting\LiveOrders`; every generation kept; regenerate from the portal; the whole history viewable).**
- **Requirements re-confirmed from James's 17 Nov email to Acuity.** The screens: 2a Live Orders, 2b Work-centre load, 2c WO Suggestions, 2e Exploded BOM; notes that stay with the WO; REV red against the GA drawing; print, Excel and refresh. Files received again (Dave's sheet, the 13 Nov board xlsx / html, the reconciliation workbook); kept outside git (they name customers).
- **`live_orders_xlsx.py` – the workbook:**
  - same tabs and column names as Dave's sheet, plus a Dashboard;
  - **Dashboard:** KPI tiles and native Excel charts (WOs by due week × status; hours by work centre); the chart figures sit on a hidden sheet; prints on one page;
  - **Live Orders:**
    - totals row on SUBTOTAL, so it follows the filter;
    - status colours by conditional formatting, so they follow edits;
    - overdue due dates red; customer date before due date shaded;
    - heat-mapped work-centre hours; balance data bars; Dave's weekly break lines;
    - ● M / J / A shop markers; part code → its Exploded BOM;
    - ✎ yellow editable columns (Comments, Prog, Tube req, material note);
    - detail columns fold away; A3 landscape, one page wide, headings repeated;
  - **Work-centre load:** heat map, totals, a stacked chart by week;
  - **WO Suggestions:** red rows for no BOM / no route; late starts red;
  - **Exploded BOMs:** foldable per WO; indented by level; short bought-in parts red; link back to Live Orders; cost totals.
  - `read_carry` finds the heading row (banner rows sit above it) and strips the ✎.
- **`run_x3.py`:**
  - **publishes every run as a new pair** `SDI_Live_Orders_<date>_<HHMM>.xlsx + .json` to `LIVE_ORDERS_SHARE` (default `\\sdi-dc01\shareddata$\Shared\Operations\Reporting\LiveOrders`, which is K:); **never overwrites: the folder is the history**;
  - carries notes from the **latest generated** workbook (by name, so opening an old one doesn't change which is carried);
  - `--pull api` pulls transactions every run and products / BOMs only if older than 24 h (`--master-hours`, `--full`).
- **Portal (`live_orders_routes.py`):** `/latest`, `/history`, `/run/{name}`, `/workbook/{name}`, `POST /regenerate` (one at a time, a background run, log in `regenerate.log`), `/regenerate` (status), `/status`.
  - File names are checked against a pattern, so only our own files can be served.
- **Dashboard page (in the portal):**
  - a **↻ Regenerate** button with progress;
  - a **Workbooks** history table: generated, counts, notes carried, View / Workbook ⬇ / Copy path (K: path);
  - **View** switches the page to that run;
  - **fixed:** the "hours by week and shop" chart was always empty (shop names sent as Metal / Joinery / Acrylics, compared with M / J / A).
- **Installer** now sets in `.env` (only the missing ones): `LIVE_ORDERS_RUNS / SHARE / SHARE_USER / HOME / ROUTES / PYTHON`, `X3_API_CONFIG`, `X3_EXPORT_DIR`. All are full paths: the service runs as a system account.
- **Tested (fake data):**
  - 300 WOs; round trip: Production typed notes → the next run carried 2 → the edited workbook untouched;
  - in a browser on a patched portal copy: Regenerate ×2 → 2 pairs saved, history shows both, View of the older run, no errors;
  - workbook rendered with LibreOffice and checked.
- **To check on the real set-up:**
  1. **the service account must be able to write** to `\\sdi-dc01\…\LiveOrders`. A Windows service reaches the network as the PC's computer account. If Regenerate fails with access denied, give that account write on the folder, or run the service as a domain user;
  2. the route file path (`LIVE_ORDERS_ROUTES`), until X3 routings are mapped (the routes.csv values are still awaited).

#### 20 Nov (late) – Live Orders page glammed up: eight views (James: "glam up the site … lots of views of the data")
- **`live_orders_dashboard.html` rewritten as tabs.** Same data file, same portal endpoints, still read-only (apart from Regenerate), no libraries, light and dark:
  | Tab | What it shows |
  |---|---|
  | **Overview** | Headline tiles (count up), red / amber / green ring, WOs by due week, hours by week × shop, busiest work centres, top 10 shortages, not-green WOs due in the next 14 days |
  | **Live Orders** | Production's grid: filters for status / shop / week (incl. overdue) / top level, search (part, WO, SO, account, description), Production's notes (Comments, Prog, Tube), click a row for the exploded BOM, Export CSV |
  | **Work-centre load** | Heat map: work centre × week, busiest first, filter by shop, totals |
  | **Shortages** | Every bought-in component (all BOM levels): short, needed, stock, on PO, next PO, on WO, WOs held up, first WO due. Purchasing's list, Export CSV |
  | **WO Suggestions** | Uncovered SO lines for made parts; no-BOM / no-route rows red; late starts red |
  | **Customers** | WOs per account by status, overdue, hours, next due; click an account to filter Live Orders |
  | **Trends** | Red / amber / green and hours across every saved generation (portal only; needs 2+) |
  | **Workbooks** | The history table (View / Workbook ⬇ / Copy path), portal only |
- **Data contract additions** (`build_live_orders.py`, schema unchanged `sdi.live_orders/1`, additive): per WO `pa` (parent), `dr` (drawing), `cat`, `n` (Production's notes carried from the workbook); per suggestion: start date, shops, SO qty, drawing.
- **Fixed:** the Live Orders shop filter never matched (shops are sent as words, the filter used M / J / A). Lesson, again: **compare shop families by first letter everywhere** (`charAt(0)`).
- **Fixed in dark mode:** text on the yellow tiles; charts redraw when the theme changes (their colours are read at draw time).
- **Tested (fake data, 300 WOs):** every tab standalone and in the portal (local FastAPI with the real routes file, 3 saved runs): Trends, Workbooks, View an older run → "viewing … back to latest", shop filter 150 Metal of 300, phone width (390 px) no sideways scroll, no script errors.
- **To get it on the portal:** `git pull` in `C:\SDI_X3\repo`, then run the installer with the real route file and `--apply` (it copies the new page and routes, backs up first), then restart SDIIntelligence.

#### 20 Nov (late) – Routings now come straight from Sage X3; installer applied on the portal PC
- **James applied the installer** (backups `*.bak-20261120-163620`). **Mistake:** the placeholder `C:\...\the file it found.txt` went in as `--routes-file`, so `.env` got `LIVE_ORDERS_ROUTES=C:\...\the file it found.txt`. The search had only found `<part>_ZSDIROU2.txt` (an estimating import file, one GA) and estimating walkthroughs: **not** a route file for Live Orders.
  - **Lesson: never paste a command with a placeholder in it.** Give the exact command or none. Before `--apply`, read the preview line by line.
- **James's point: Live Orders comes from the database, not from estimating spreadsheets.** Agreed, and the route file is no longer needed: his `routes.csv` sample (x3Manufacturing.routingOperation) holds the same numbers the ZSDIROU2 load put into X3. Example: op 5, LABOUR, JLAB001, setup 0, run 60, proportional, base qty 1, timeFor1.
  - **`build_live_orders.read_x3_routes`:** minutes, as the load file. proportional → run ÷ baseQuantity per unit; managementUnit `rate` → 60 ÷ rate; fixed → counted once like a setup; alternateIndex 0 only; routing code 10 preferred.
  - **Tested:** the 600-operation test route file converted to the X3 shape → identical routes for all 200 parts, and the same 1,748.1 hours end to end.
  - **`run_x3.py`:** `--routes` is optional; default `routes.json` from the pull. Routes are master data, pulled once a day with products and BOMs (`MASTER = products, boms, routes`). `x3_api.py`: routes is a Live Orders data set.
  - **Portal (`live_orders_routes.py`):** Regenerate no longer needs `LIVE_ORDERS_ROUTES`; it is used only if the file exists.
  - **Installer:** comments out any `LIVE_ORDERS_ROUTES` line whose file isn't there ("file not found - X3 routings used"). So re-running it fixes James's `.env`. Tested on a portal copy.
- **Dave's 26 Oct email re-read** (Live Orders tab 1, WO Suggestions tab 2, BOM Report tab 3; "link this to SAGE as a live document, so all the manual work is taken away"). All three are built from X3, with notes carried so Rachael doesn't copy them each Monday. His sheet (uploaded again) stays out of git: it names customers.
- **Reconciliation status (asked by James):** reconciled on 16 Nov, but against **Access** (Dave's sheet vs the 4 Nov extract: part and qty 102/102, balance and SO 98/102, due 76/102, hours 297/334 lines). **Not yet reconciled: the X3 build against Dave's sheet.** The training company has no WOs or stock loaded (pull returned 0), so it can't be done until the WOs are in X3. Then: run `reconcile_dave.py` on the X3 build, with the same tabs.
- **James's ruling (20 Nov):** "The reconciliation against Access SupplyChain gives us the logic that we need for Sage; that's the only thing we need to know." **No separate X3-vs-Dave reconciliation is needed.** The X3 build uses the logic proven against Access (16 Nov). The open item above is closed.
- **Installer re-run on the portal PC** (preview read first, then `--apply`; backups `*.bak-20261120-164905`): new page and routes copied, the placeholder `LIVE_ORDERS_ROUTES` commented out, SDIIntelligence restarted. Next: **Regenerate** in the portal (the first run pulls routings for every product, so it is slower).

#### 20 Nov (late) – Live Orders in the portal: first look on James's PC, and where the portal really runs
- **The menu item and page appear, but the frame is empty.** `http://localhost:8071/api/live-orders/dashboard` returns FastAPI's own `{"detail":"Not Found"}`, so the **running** portal has no Live Orders routes (our endpoint's own 404 says "Dashboard page not found …"). The page HTML is read from disk on every request, so the menu shows; the routes need app.py to be re-imported.
  - Suspects: (a) an older portal process still holds port 8071, so the restarted service can't bind; (b) the service's `.venv` Python fails importing `live_orders_routes` (see `C:\ClaudeVision\output\logs\sdi_service_error.log`); (c) app.py on the PC differs from git (mount after `uvicorn.run`).
  - Checks: the error log tail; who listens on 8071 (process path and start time); `Select-String app.py -Pattern "live_orders|__main__"`.
  - **Lesson:** the portal frame shows a JSON error as white on white (Edge's JSON viewer in dark mode, frame background #fff). Open the frame's URL in its own tab to read it.
- **Network facts (James, 20 Nov):**
  - James's PC is 192.168.11.2 (VPN "Ethernet 4") / 192.168.0.227, **not 10.0.16.151**;
  - the hosts entry `sdi-intelligence.sdi.local → 10.0.16.151` (Intune script `SDI-Intelligence-HostsEntry.ps1`) **times out**, so nobody reaches the portal by that name today;
  - **SDI-APP01 (10.0.0.5) answers on port 8071**: something (probably a copy of the portal, as the old portal page lists "SDI Intelligence portal (:8071)" on SDI-APP01) already runs there.
- **Deploy plan (once confirmed):** on SDI-APP01: clone the repo to `C:\SDI_X3\repo`, run `add_live_orders_to_portal.py --target <the server's portal folder>` (preview, then `--apply`), copy the X3 settings file privately (never git / chat / email), give SDI-APP01's computer account write on the LiveOrders folder, restart the service there. Then change `$CorrectIP` in the Intune hosts script to 10.0.0.5, and stop the copy on James's PC so there's one Regenerate.
- **Diagnosed (James's checks):**
  - port 8071 on the PC is held by `C:\Users\james.gray\AppData\Local\Programs\Python\Python310\python.exe`, started **14:44**, before the installer (16:36) and `Restart-Service` (16:49). It is a hand-started portal, not the NSSM service (`.venv\Scripts\python.exe`), so the restart never replaced it, and the service can't bind 8071 while it runs;
  - `app.py` on the PC is ~1,120 lines (git has 167) and **does** have the Live Orders mount (lines 1083–1084, above `__main__` at 1121);
  - the NSSM log folder `C:\ClaudeVision\output\logs` doesn't exist, so the service has no log.
  - **Fix:** look at that process's command line, stop it, restart the service, confirm the listener is now the `.venv` Python.
  - **Lesson:** after any portal change, check *who* listens on 8071 and when it started (`Get-NetTCPConnection -LocalPort 8071 -State Listen` → `Get-Process`). `Restart-Service` alone proves nothing.
- **SDI-APP01 (10.0.0.5:8071) runs the portal:** an older copy, Dashboard and AI Services menu, no Live Orders. Deploying = updating that copy (installer with `--target` its folder). Its folder and RDP access are still to confirm.
- **Fixed on James's PC (17:24):** the hand-started copy (PID 30964, `Python310\python.exe C:\ClaudeVision\sdi-intelligence-backend\app.py`) was stopped and the service restarted. **The Live Orders page now loads in the portal** ("No Live Orders data yet – 404 – press Regenerate", which is correct before the first run).
  - On this PC the service runs `Python310\python.exe` (James's per-user install), not `.venv`: the NSSM set-up differs from `SDI-Intelligence-WindowsService.ps1`.
- **New: the header says "BACKEND DEGRADED".** `/api/health` reports degraded when a file root (UNC share) or the database can't be reached. The hand-started copy ran **as James**; the service runs as **LocalSystem**, which reaches the network as the PC's computer account. From home over the VPN that account can't reach the shares. **The same blocks Regenerate saving to `\\sdi-dc01\…\LiveOrders`.**
  - **Fix for the PC today:** in `services.msc`, set the service's Log On to James's own account (the password goes in the Windows dialog, never on a command line or in chat), then restart.
  - **On SDI-APP01:** a proper service account with read on the file roots and write on LiveOrders.
- **The server check was run in Command Prompt, not PowerShell** ("'Get-NetTCPConnection' is not recognized"). Type `powershell` first.
- **First Regenerate pressed on James's PC (20 Nov, evening).** That run reuses today's products and BOMs (pulled earlier today, under 24 h old) and pulls the transactions plus **routings for the first time** (every routing operation, 50 a page, 1 s pause).
- **Fixed after it started (applies from the next run, after `git pull`):**
  - `run_x3.py` streams the pull's lines (`run_streamed`, `python -u`, PYTHONUNBUFFERED), so the portal shows live progress instead of only "Generating…". Before, the output was captured and only appeared at the end;
  - the pull's limit is now 4 h (`--pull-hours`), not 60 min. Data sets already written stay in today's exports folder, so a stopped pull resumes on the next press;
  - `live_orders_routes.py` starts `run_x3.py` with `-u` (installer copy and restart needed);
  - `x3_api.py` no longer needs `api_datasets.json`: without it, it uses the Live Orders data sets in the code (NODES / LEAN). The file was only on James's PC (git-ignored); a fresh copy on the server now pulls without a `draft`.
- **Next:** refresh products / BOMs / routings overnight (Task Scheduler, `run_x3.py --full` or a master-only pull), so a daytime Regenerate only pulls orders and stock (minutes).
- **First Regenerate result:** "Last run failed: No --routes given and no routes.json in any pull". Routings **were** asked for, but nothing came back, and the reason was lost:
  - `x3_api.pull` caught only SystemExit per data set, so any other error (connection reset, an unexpected X3 reply) **crashed the whole pull**;
  - Python exits 1 on a crash, and `run_x3` treats exit 1 as "some data sets failed, carry on". So it built with the morning's products and BOMs, then stopped on the missing routings with a misleading message.
- **Fixed:**
  - `x3_api.pull` catches every error per data set ("<name>: FAILED - <Error>: <message>"), carries on with the rest, and logs an unknown data-set name instead of crashing;
  - `run_x3.pull_failures` reads that day's `api_log.json` (and a crash's last line). Failures go in `status.json` (`pull_failed`); a missing master file now says "No routes from Sage X3 - the pull said: …"; a build that succeeded on partly old data gets a `warning`;
  - the portal shows the warning, and up to 400 characters of an error.
  - Tested: a forced ConnectionResetError on routes → so_lines and products still pulled, exit 1, the failure reported in X3's words.
- **To find this run's actual reason:** `status.json` → `pull.out` (the pull's last 2,000 characters; no secrets).
- **Second Regenerate (17:37 restart, new code): progress now shows live on the page** ("stock: 0 rows", "… 500 rows so far").

#### 20 Nov (late) – Server: SDI-APP01 gets Live Orders (`sdi-intelligence-backend/deploy_live_orders_server.ps1`)
- SDI-APP01 (10.0.0.5:8071) already runs the portal (older copy, backend online). The script updates that copy; it is run **on the server**, PowerShell as administrator.
- **From James's PC first** (admin share; robocopy leaves out `.git` and every `.env`. The repo's committed `.env` holds secrets and must not travel):
  1. `robocopy C:\SDI_X3\repo \\10.0.0.5\c$\SDI_X3\repo /E /XD .git /XF .env /NFL /NDL /NP`
  2. `New-Item -ItemType Directory -Force \\10.0.0.5\c$\ProgramData\SDI`
  3. `Copy-Item "$env:USERPROFILE\.sdi\x3_api.json" \\10.0.0.5\c$\ProgramData\SDI\x3_api.json`. **The X3 secret goes PC → server directly, never by email, chat, git or screenshot.**
- **On the server:** `powershell -ExecutionPolicy Bypass -File C:\SDI_X3\repo\sdi-intelligence-backend\deploy_live_orders_server.ps1`
  - finds the portal from the port 8071 listener (folder from the `app.py` argument, its Python, its service via the process or its NSSM parent); `-Target` if it can't;
  - Python 3.10+ and openpyxl (installs openpyxl if missing);
  - locks the X3 settings file (Administrators, SYSTEM, the service account) by SID;
  - working folder `C:\ProgramData\SDI\LiveOrders` (runs, X3 exports);
  - installer preview → **asks** → `--apply` (backups) with `--x3-config / --runs / --exports / --share`;
  - restarts the service and waits until `/api/live-orders/dashboard` answers;
  - if the service runs as LocalSystem: a one-off SYSTEM scheduled task writes and deletes a test file in the LiveOrders share. **This proves SDI-APP01$ can save the workbooks**; if not, grant it Modify (share and folder) or use a domain service account.
- **Then:** point the Intune hosts script (`SDI-Intelligence-HostsEntry.ps1`, `$CorrectIP`) at 10.0.0.5, so `sdi-intelligence.sdi.local` reaches the server, and stop the copy on James's PC (one Regenerate, one history).
- Not testable here (no PowerShell in the build container): read through line by line, PowerShell 5.1 syntax only.
- **Third Regenerate: the real reason, shown on the page by the new reporting:** `routes: GraphQL 200: [{"message": "RoutingOperation.mainWorkCenter: Mandatory property", … "path": ["x3Manufacturing","routingOperation","query","edges",21,"node", …]`.
  - **Some routing operations in SDI Mig have no main work centre**, although X3 calls it mandatory (loaded past X3's validation).
  - X3 then refuses the **whole page** of 50 that holds such a record, so the routes data set failed.
  - **Migration data finding:** routing operations with a blank main work centre in X3ERPV12_SDIMIG. The count comes from the next pull (the note on the page). Check those lines in the ZSDIROU2 load file before the next load.
- **Fixed (`x3_api.pull_graphql`):** X3's error names the bad record's position (`edges`, 21). The pull takes the records before it, steps over it by its cursor (a query for `edges { cursor }` only), and carries on. If X3 sends the rest of the page with the record nulled, that's used directly.
  - Skipped records are **counted and reported**, never silent: "routes: N rows (skipped K record(s) X3 couldn't return: …)" in the pull, `notes` in `api_log.json`, and a **warning on the portal page** after a successful build.
  - `GqlError` (a SystemExit) keeps X3's error list and any partial data.
  - **Tested** against a simulated X3 (130 records, 4 bad: two next to each other and the very last), both ways X3 might answer (whole page refused / page with the record nulled): all 126 good records, 4 skipped and reported.

#### 20 Nov (evening) – "We have that logic? It's live orders and live data, not a historical report" (James)
- **Yes, and it is the same code.** `x3_source.py` turns X3's data into the shape of the Access extract; then the **same `build_live_orders.py`** that was reconciled to Access on 16 Nov works out the board. The X3 version has no logic of its own. Every Regenerate reads X3 at that moment (open WOs, stock, open SO and PO lines) and works it out from scratch. The saved workbooks are just a record of each generation; the portal always opens the newest.
- **Gap found and fixed while checking:** X3's work-order lines and sales-order lines **include closed ones**; Access's extract never did.
  - Without a filter, a short-closed works order would show as live with a balance, and a closed SO line with undelivered quantity would show as demand in WO Suggestions.
  - Fix: `drop_if_contains` in `x3_columns.json` (wo_products: lineStatus / workOrderStatus contains "closed"; so_lines: lineStatus contains "closed"), in `x3_source.py`. It matches the word, whatever X3's enum spelling.
  - Tested: closed WO lines, closed WOs and a closed SO line dropped; firm, planned, open and partly delivered kept. PO lines already dropped closed (`isClosed`).
  - **To confirm on real data:** the actual lineStatus / workOrderStatus values once WOs are loaded (SO lines can be checked now from `so_lines.json`). Also whether **planned** (not firm) works orders belong on Live Orders: kept for now.
- **The logic is now written out for Production:** `live_orders_logic.py` (12 rules: what / the rule / how Access and Production's sheet did it / where it comes from in X3 / the 16 Nov reconciliation score, plus the "live data" statement). It is shown in two places:
  - the workbook's new **How it works** tab (the flash workbook had lost the old plain writer's Read me);
  - the portal's **How it works** tab (data contract: `live`, `logic`).
  - One list, so the two can't disagree. The material-status row says honestly that the 16 Nov reconciliation listed Production's typed status beside the board's, but didn't score it (LO-01).
- Tested: workbook rebuilt (tabs: Dashboard, Live Orders, Work-centre load, WO Suggestions, Exploded BOMs, How it works, Checks), rendered with LibreOffice; the portal tab shows all 12 rows, no errors.

#### 20 Nov (evening) – Jira brought up to date with the Live Orders work (James: "we should be updating Sage X3 Jira tasks with all of this work")
- **RULE (James): every piece of Sage X3 work goes on its own Jira task(s), not only SCRUM-329.** Find the tasks it touches (`project = SCRUM AND text ~ "Live Orders" …`) and update each: status, plus a comment saying what's built, what's left, and how it differs from the task as written.
- **James: Production will test it fully; minor changes in behaviour are accommodated.**
- **Moved to In Progress:** SCRUM-241 (INT-X3-06 Live Orders), SCRUM-246 (LO-02 board), SCRUM-247 (LO-03 load), SCRUM-248 (LO-04 suggestions), SCRUM-249 (LO-05 exploded BOM). None closes before Production's test (each task's "Done when").
- **Comments:** SCRUM-241, 245 (LO-01: 5 points for the sit-down), 246, 247, 248, 249, 233 (Proto Live orders not built), 222, 165 (routing ops with no main work centre), 167 (what Live Orders needs from the WO and stock load), 195 (portal page), 329.
- **New sub-tasks under SCRUM-241:** SCRUM-332 (LO-06 server, SDI-APP01), SCRUM-333 (LO-07 refresh schedule), SCRUM-334 (LO-08 Production test).
- **Gap found while writing them:** **material cost** on the exploded BOM is blank in the X3 version. The X3 standard cost isn't pulled yet (`run_x3` passes no `--costs`). To add: a cost data set from X3 (SCRUM-249 / 222).
- **Honest wording kept on Jira:**
  - LO-04's suggestions are the board's own (Production's tab-2 logic), not X3 MRP output;
  - LO-03 is a built view, not X3's capacity inquiries;
  - the material status is the board's share-out (Access logic), not X3 allocations. Each is a decision for LO-01.
- **Fourth Regenerate: the pull got through (orders, stock, routings); the build failed with "No module named 'openpyxl'".** Live Orders runs with `LIVE_ORDERS_PYTHON`, which the installer set to the Python it was run with (`C:\Python314\python.exe`), and that Python had no openpyxl. **Fix:** `C:\Python314\python.exe -m pip install openpyxl`, in PowerShell as administrator, so it lands in the shared site-packages the service (LocalSystem) reads.
  - Now `run_x3` adds the exact pip command to a missing-module error, and the installer warns when its own Python has no openpyxl. The server script already checks the portal's Python.
  - **Before re-running:** today's `api_log.json` holds the routing records X3 couldn't return. The next run won't re-pull routings (they're fresh), and it overwrites `api_log.json`, so read it first (for SCRUM-165).

#### 20 Nov (evening) – Next after Live Orders (James): the estimating import in the portal, then load into X3
- **James:** a button on the portal to load an estimating spreadsheet, generate the input files for review in the portal, then **auto-load into Sage X3** ("we're putting together a new ERP platform essentially in the portal"). James has the details if needed.
- **What exists (stage 1, built 12 Nov, proved 13 / 16 Nov):** `sagex3/estimating/est_to_x3.py` (Dave's IMPORT layout) writes the X3 load files plus `_CHECKS.xlsx` (STOP / WARN / INFO by cell), and `est_app.py` is a small web page around it. README §5 is the portal-embedding plan.
- **"Is BOM + route all the load?" No:**
  1. **ZSDIITM, the product itself:** written when the parent is new (estimated parts usually are);
  2. **YA00408BOM**, the BOM;
  3. **ZSDIROU2**, the route.
  Then, still to add:
  - **any new component** (e.g. a new bought-in part): a product record, and a product-supplier (ZSDIITMSUP) to buy it. Today the converter STOPs when a component isn't in X3;
  - **the standard cost (YITC):** not loaded today (Acuity question B10), and wanted for Live Orders' material cost;
  - **the product-site record:** to confirm whether ZSDIITM / the category creates it.
  - Load order: product → (product-site) → BOM → route → cost.
- **Loading into X3 is a WRITE.** The API connection we have is deliberately read-only ("SDI Live Orders read-only"; mutations refused in `x3_api.py`). Loading needs:
  - a separate write-capable connected application / user (James is admin; no Acuity);
  - a way in: GraphQL create mutations if X3 exposes them for product / BOM / routing (check the schema), or X3's import function run from the batch server;
  - **SDI Mig / test first**; live only after sign-off;
  - create-only, never change an existing product, BOM or route without an explicit "replace" (Acuity B6);
  - a log of every load.

#### 20 Nov (evening) – Same coverage as Access's Live Orders (James: "TO limit to the same coverage as the live orders in Access SupplyChain")
- **Access's coverage, from the extract SQL** (`extract_transactions.sql`, `views_v2.sql`):
  - WOR: `WOR_STATUS` blank (open), every order type; the board keeps balance > 0;
  - vw_SOH_V2: ordered − delivered > 0, status '' / B / H (C = completed left out), part and customer present;
  - vw_POH_V2: ordered − delivered − rejected > 0;
  - vw_SMR_V2: every lot with `LOT_PHYSICAL > 0`.
- **X3 now matches it** (`x3_columns.json` + `x3_source.py`):
  - works orders: closed **and planned / suggested** dropped (`drop_if` workOrderStatus planned / suggested / 2 / 3, exact match so a "firm…" value is never caught). Access had no planned works orders. This replaces the earlier "planned kept for now";
  - SO lines: closed dropped, and **open quantity ≤ 0 dropped** (new `drop_if_not_positive`, on the worked-out QTY);
  - PO lines: closed dropped, and **quantity still to receive ≤ 0 dropped**;
  - stock: status A only. All migrated stock loads as A, so it's the same at go-live; Q / R stock isn't usable anyway.
- Tested: 6 WOs (firm pending, firm closed-line, closed, planned, suggested, firm in progress) → 2 kept; 4 SO lines → 2 kept; 3 PO lines → 1 kept. The How it works text is updated to say so.
- **To confirm on real data:** the X3 workOrderStatus / lineStatus values once WOs are loaded (the filters must catch them). `x3_source.py <folder> --check` shows rows read / kept per data set.
- **Pull log history:** `x3_api.py` now also appends every pull to `api_log_history.jsonl` in the day's folder. A later pull had overwritten `api_log.json` and lost the routes' skipped-records note. **That count is still to get:** re-pull routes (`x3_api.py pull routes`) or wait for the overnight refresh.
- **openpyxl was installed only in James's user site-packages** (`AppData\Roaming\Python\Python314`); the service (LocalSystem) can't see that. **Fix:** `C:\Python314\python.exe -s -m pip install openpyxl` as administrator. `-s` ignores the user site, so pip installs into `C:\Python314\Lib\site-packages`.

#### 20 Nov (evening) – Estimating import: the product file (ZSDIITM) is now always generated (James)
- **James:** "can we generate the products anyway. If they're already in Sage X3 they get rejected."
- `est_to_x3.py` now **always** writes `<part>_ZSDIITM` (.txt + .xlsx), new part or not.
  - For a part already in X3, the Checks tab says "already in X3 as … : ZSDIITM is still written and X3 will reject that line on import (expected); BOM / route are added to it".
  - The load order note says the same. `est_app.py` and the README are updated.
- **Why it's safe:** X3 rejects a product that already exists, so the file can always be loaded first without checking by hand. It also covers a part that arrives in X3 between the check and the load.
- **One thing to confirm (James is admin):** the ZSDIITM import template must be **create-only**. If it were set to allow updates, an existing product's description / category would be overwritten from the estimate.
- Tested on a made-up estimate in the estimators' layout (H10 "Part code"), once with the part in the product list and once without: ZSDIITM, YA00408BOM and ZSDIROU2 written both times, 0 STOP, the right message for each.
- **Fifth Regenerate: "No module named 'openpyxl'" again.** The fix-it hint added earlier said `python -m pip install openpyxl` **without `-s`**. For James, pip then finds his user-folder copy, says "already satisfied", and installs nothing where the service can see it. **My mistake.** The hint (`run_x3.py`) and the installer's warning now give `"<python>" -s -m pip install openpyxl`, as administrator.
  - Check it landed: `Test-Path C:\Python314\Lib\site-packages\openpyxl` → True.
  - If pip says "Defaulting to user installation because normal site-packages is not writeable", the PowerShell isn't running as administrator.
- **James sent the 16 Nov write-up of Tim's Gift Card estimate** (`Tim_GiftCard_estimate_to_SageX3.xlsx`; names the customer, so kept out of git). Tabs: Read me (result), **Estimate → X3** (every estimate cell → X3 file / field / value / how), BOM file, Route file, Checks.
  - **That is the model for the portal's estimating review screen.** The converter's own `_CHECKS.xlsx` has Notes / Checks / BOM read / Route read but not the cell-by-cell "Estimate → X3" view, so add that as a generated tab, not a one-off.
  - Its Read me says "already exists in X3, so no product file is needed". That is superseded: ZSDIITM is now always written.

#### 20 Nov 19:41 – FIRST SUCCESSFUL LIVE ORDERS RUN FROM SAGE X3 (James's PC portal)
- After `C:\Python314\python.exe -s -m pip install openpyxl` (as administrator; it landed in `C:\Python314\Lib\site-packages`), Regenerate finished: **"Done 2026-11-20 19:41:22 – new workbook saved"**. The whole chain works: X3 API pull → build → workbook + data file saved to `K:\Operations\Reporting\LiveOrders` → portal views refreshed.
- **The service CAN write to the LiveOrders share** (despite "backend degraded", which is about the portal's other shares / DB).
- **Figures (SDI Mig):** 0 works orders (none loaded yet), **892 WO suggestions, 110 with no BOM / route**. Every open SO line for a made part shows as uncovered while there are no works orders.
- **Fixed:** with no works orders, the due-week and hours charts drew an empty grid labelled "1, 1". They now say "No works orders yet – none are open in Sage X3"; the customers chart likewise. Tested with an empty data file, every tab.

#### 20 Nov (evening) – Tim's original estimate re-run through the converter (now writing ZSDIITM always)
- James uploaded Tim's original Gift Card Header estimate (.xls; names the customer: scratchpad only, never git).
- **Result:** the part (existing), BOM 8 lines, route 9 operations, 0 STOP, 0 WARN, plus its `_ZSDIITM` product file (always written now; X3 will reject it as the part exists).
- **All 8 BOM components with their link quantities and all 9 operations with their work centres match the 16 Nov write-up line by line** (set-up / run checked on the sample line).
- **Caveat:** the X3 product list (`ZSDIITM_products_MAPPED.xlsx`) wasn't available, so a stand-in with the 13 products the write-up names (sheet sizes from its Checks tab) was used. (First written as 15: a miscount, corrected 20 Nov.) That proves the conversion, not today's product list. **For the portal build: get the product list from X3 itself** (products.json from the daily pull: codes, categories, descriptions 1–3), so the estimate is checked against live X3, not a migration file.

#### 20 Nov (evening) – ESTIMATE → X3 PAGE IN THE PORTAL (James: "estimating page in the portal first … the excellent s/sheet and the BOMs, routes … and the product file")
- **James's samples checked first:** his route and BOM load files (`_ZSDIROU2.txt`, `_YA00408BOM.txt`) are **byte-identical** to tonight's converter output from Tim's `.xls`; his `work_centres.csv` = the repo's; the write-up workbook = the one sent earlier.
- **Built:**
  - `est_to_x3.py`:
    - keeps each line's cells (row, text, qty / scrap cells, sheet parts / per sheet / size, labour rate / per unit / "how") and where it lands (BOM line, merged, op no.);
    - returns `detail`;
    - reads the **X3 API products.json** (code, productCategory.code, localizedDescription1–3), so the sheet-steel lookup uses Description 2 / 3 as before;
    - reads **.xls with xlrd** (LibreOffice fallback);
    - a file without an "Estimate" sheet gets a plain message.
  - `est_workbook.py` (new): **the write-up workbook on every run**, modelled on Tim's 16 Nov write-up. Tabs: Read me (result, checked against which product list as at when, files and load order), **Estimate → X3** (the part / the BOM row by row with the working, e.g. "1 ÷ 99 = 0.010101 sheets per unit", rows added together / the route with "60 ÷ 220 per hour (I63) × 1 per unit (H63)"), BOM file, Route file, **Product file**, Checks (STOP red, WARN amber). Same dark / yellow headings as the sample.
  - `est_run.py` (new): one run for the portal. Finds the newest X3 products.json (or EST_PRODUCTS), runs the converter, writes the workbook and `run.json` (no product list in it).
  - `sdi-intelligence-backend/estimating_routes.py` (new): `/api/estimate-x3`: page, POST run (the file is the raw request body, so no multipart library is needed; .xls / .xlsx only; 20 MB; runs off the event loop), runs (history), run, file, zip. Portal key on all but the page.
  - `est_x3_page.html` (new): upload (drop or choose), options (category if new, sheet material, part-code override, IMPORT revision), READY / NOT READY banner, tiles, downloads (write-up always; load files + zip only when READY), load order, tabs mirroring the workbook, history.
  - **Installer** adds the page too: menu item "Estimate → X3" under Live Orders, its section and frame, the router mount after Live Orders', `.env` EST_RUNS / EST_HOME / EST_PYTHON. It warns about missing openpyxl / xlrd (with the `-s` pip command).
  - **Server script:** installs openpyxl + xlrd with `-s`; `C:\ProgramData\SDI\Estimating` for runs; tells you to run a Live Orders Regenerate first (it pulls the product list).
- **Tested (scratchpad, never git: Tim's estimate names the customer):**
  - xlrd vs LibreOffice: byte-identical load files, and both = James's samples;
  - products.json format vs the ZSDIITM format: identical files;
  - the write-up's Estimate → X3 tab matches Tim's 16 Nov write-up line for line;
  - installer preview → apply → re-run ("Nothing to do") on a portal copy with Live Orders;
  - the patched portal running: menu item → page → upload Tim's .xls → READY TO LOAD, 8 / 9 / 0 / 0, every tab, workbook downloaded (6 tabs), history;
  - a not-ready estimate (unknown component H11, OVEN with no X3 work centre G63) → NOT READY, 2 STOP, load files withheld;
  - a non-estimate .xlsx → a clear error;
  - an .exe name → refused (400).
- **Still to come:**
  - the **automatic load into X3** (a separate write-capable connection, SDI Mig first, create-only, logged);
  - new components (product + product-supplier) and the standard cost (YITC) in the load;
  - who ran it is the PC's address (no portal login).
- **Names-out-of-git sweep while committing:** the customer-prefixed part code of Tim's estimate, the customer's name, and the estimate's file name (it carries the customer's article number) were in the estimating README (since 16 Nov) and in runbook entries (18 Nov and tonight). They are replaced with neutral wording / placeholders (`XX-0000001`, `<part>`, "the Gift Card Header part"). Git history still holds the old text. **Lesson: check `git diff --cached` for customer names and codes before every commit that touches estimating.**

#### 20 Nov (late) – Live Orders: the Workbooks list Production asked for (James)
- **James:** "a button … when you click it, the Live Orders s/sheets list appears with a view on that directory. We can order by date … the files get saved down with a date and time extension … for multiple run support". Also: "be able to see it from the live run".
- He was looking at the afternoon's first version (history at the top of one page). The views all exist as tabs (Overview … How it works, Workbooks); they're near-empty only because SDI Mig has no works orders.
- **Built:**
  - **📂 Workbooks button in the header.** It opens the Workbooks tab even before any data has loaded.
  - **Every spreadsheet in `K:\Operations\Reporting\LiveOrders`**, not only the generated pairs: anything Production saves there by hand too (tag "generated" / "saved by hand"). Excel's `~$` lock files are left out.
  - **Sort:** newest first / oldest first / by name; filter: generated / saved by hand; search by file name. Columns: file, saved (date + time), size, the run's counts (works orders, red / amber / green, hours, notes carried).
  - Per file: **Preview** (tabs + the first 300 rows, read-only, values as Excel last saved, including Production's typed notes), View in the dashboard (generated ones), Download, Copy path; and Copy folder path.
  - **After a run:** "Done … – saved SDI_Live_Orders_<date>_<time>.xlsx · Preview · Download" next to Regenerate.
  - The file names already carry date and time (`SDI_Live_Orders_YYYY-MM-DD_HHMM`, seconds added on a clash); never overwritten.
  - Backend: `/api/live-orders/files`, `/file/{name}` (plain names in the folder only; path tricks refused), `/preview/{name}` (runs the new `xlsx_preview.py` with LIVE_ORDERS_PYTHON, which has openpyxl / xlrd; the portal's own Python needs neither).
  - The page says plainly: **to edit, open from the folder** (a downloaded copy doesn't go back to the folder, and notes carry forward from the newest workbook *in the folder*).
- **Tested** (test server, 3 generated workbooks + 1 hand-saved + 1 lock file): list without the lock file; all three sorts and the filter; previews of a generated and a hand-saved workbook (6 tabs; Live Orders 300 of 306 rows); View in the dashboard → "viewing 20/11/2026 16:29"; after-run link → preview + download; `../` name → refused; no key → 401.

#### 20 Nov (late) – User guides on both screens, the Word guide, and the summary email (James)
- **James asked: "so we can read and write from Sage X3?"** **Answer: read only, today.** Live Orders reads through the API (read-only by design; the client refuses mutations). Estimate → X3 produces the load files, which are loaded by hand in Usage → Imports. Writing to X3 is the next stage: a separate write-capable connection, SDI Mig first, create-only, logged. The email says so.
- **In-page guides:**
  - Live Orders has a new **User guide** tab (what it is; Regenerate; the views table with who each is for; RAG; adding notes from the folder copy; look back; if something isn't right). In the portal the tabs now show from the start, so the guide and Workbooks are there before the first run.
  - Estimate → X3 has a **User guide** panel (what it does; 6 steps; common STOPs and what to do; what isn't carried). It opens by itself until the first run.
- **Word guide:** `sagex3/user_guides/live_orders_estimating/build_guide.py`, 7 pages with 9 screenshots (Live Orders on example data; Estimate → X3 on Tim's estimate). The guide and screenshots are kept out of git; see that folder's README.
  - Fixed: Word's "List Number" style ran on across lists (the Estimate steps started at 8); lists are now numbered explicitly.
- **Robocopy note:** the repo is ~120 MB / 2,378 files (a 62 MB search corpus), so the first copy over the VPN takes several minutes; later runs copy only changed files. Next time copy only what the server needs: `sagex3` and `sdi-intelligence-backend`.
- **Summary email** to Dave Wright, Rachael Smith, Liz Tart, Simon Foister and Charlotte Blackwell: drafted in chat (one at a time). Send it after the server step works, so the link opens for everyone.

#### 20 Nov (late) – Estimate → X3 saves to K:\Operations\Reporting\SageEstimates; User guide buttons; robocopy "hanging"
- **James: "we need to write them down to a location: K:\Operations\Reporting\SageEstimates".**
  - A **READY** run's three load files and its write-up are saved in `SageEstimates\<part>_<YYYY-MM-DD_HHMM>\` (seconds added if that minute is taken, so never overwritten). `est_run.py --publish/--publish-user`; the portal passes `EST_SHARE` (default `\\sdi-dc01\shareddata$\Shared\Operations\Reporting\SageEstimates`; services don't see K:) and `EST_SHARE_USER` (K:…).
  - **A NOT READY run is not saved there:** its files mustn't be loaded. If the save fails (e.g. no write access), the run still stands and the page says so.
  - The page header names the folder; after a READY run, "📁 Saved for loading in K:\…\<folder>" with Copy path; Earlier runs carry the folder.
  - The installer writes EST_SHARE / EST_SHARE_USER (`--est-share`, `--est-share-user`). The server script passes `--est-share` and now **write-tests both shares** (LiveOrders and SageEstimates) as SYSTEM.
  - Tested: READY → saved (4 files); same minute again → `…_2029` and `…_202944`; NOT READY → not saved.
- **James: "the user guides need to be a link … behind a button at the top of their pages".** A **📖 User guide** button in the header of both pages. Live Orders → the User guide tab; Estimate → X3 → opens the guide panel and scrolls to it. Tested.
- **Bugs found while testing:**
  - a bracket left open in my "saved to" line stopped the Estimate page's script (no upload, no guide). Caught by the browser test before anyone saw it;
  - **older bug:** choosing a file rewrote the upload box, which also held the hidden file picker, so a second estimate couldn't be chosen without reloading the page. The picker now sits outside the box.
- **Robocopy "hanging" (James):**
  - With `/NFL /NDL` robocopy prints nothing per file, so it looks frozen while it copies 2,378 files over the VPN.
  - Its default retry is `/R:1000000 /W:30`: one locked or refused file makes it wait 30 s a million times, which looks exactly like a hang.
  - **Use instead:** only the two folders the server needs (`sagex3`, `sdi-intelligence-backend`), `/R:2 /W:5 /MT:16`, file names shown, and the local `runs` folders left out (they can hold estimates).
- **Robocopy, the real story:** the repo is the whole SDI Intelligence project. `src` has 813 files / 75 MB, `venv` has **742 files committed to git by mistake**, plus `docs` 297 and `sql` 279, and stray root files from mistyped commands (`TEST.*`, `output.*`, `tets`, a long `ion.venvScripts…` name). The server needs only `sagex3` (171 files, 8.3 MB) and `sdi-intelligence-backend` (37, 1.7 MB): with the folder-only commands both copies took seconds. The first, whole-repo copy had been grinding through `src` / `venv`. **For James to decide:** take `venv` out of git and delete the stray files; delete the part-copied extra folders on the server.
- **Server script, first run (by mistake on James's PC, DESKTOP-GFAAP80):** it stopped safely before changing anything ("can't see app.py"), because James's portal runs as `python …\.venv\Scripts\uvicorn.exe app:app`, which doesn't name app.py.
  - **Fixed:** the portal folder now comes from `app.py` on the command line, else the NSSM service's AppDirectory (registry), else the uvicorn path (`…\.venv\Scripts\uvicorn.exe` → the folder above `.venv`).
  - The script now asks before carrying on if it isn't on SDI-APP01 (`-Server`).
  - Checked against James's command line: gives `C:\ClaudeVision\sdi-intelligence-backend`.
- **Server script on SDI-APP01 (20:39): applied.**
  - Portal folder `C:\ClaudeVision\sdi-intelligence-backend`; Python `C:\Program Files\Python310` (openpyxl there; xlrd installed for every account); X3 settings locked to Administrators + SYSTEM; working folders `C:\ProgramData\SDI\LiveOrders`, `…\Estimating`.
  - The preview was checked line by line before Y: 4 files copied, app.py mounts, menu / pages / labels, `.env` (runs / exports in ProgramData, code from `C:\SDI_X3\repo`, LiveOrders + SageEstimates shares, `x3_api.json` from ProgramData, no route file). Backups `*.bak-20261120-203949`.
  - **Finding: the server's portal is NOT a Windows service. It was started by hand.** So: (1) it still runs the old code until it's stopped and started again; (2) it stops when that person signs out and doesn't come back after a reboot; (3) the share write test was skipped (it only tests a service's account).
  - **Next:** find how it's started (process owner, parent, command line, any scheduled task), then make it an NSSM service like James's PC (`SDI-Intelligence-WindowsService.ps1`, adapted to the server's Python) and re-run the write test as that service's account.
- **Correction: SDI-APP01's portal IS a Windows service.** `SDIIntelligence`, Running, as SYSTEM (process owner `NT AUTHORITY\SYSTEM`), up since 13 Nov 10:37. The command is `"C:\Program Files\Python310\python.exe" "C:\ClaudeVision\sdi-intelligence-backend\.venv\Scripts\uvicorn.exe" app:app --host 0.0.0.0 --port 8071`; the parent of the port-8071 process is another python.exe (the uvicorn launcher).
  - The script looked for the service only on the process and its parent. **Fixed:** it walks up to 6 parents.
  - NSSM isn't at `C:\tools\nssm-2.24` on the server (it's elsewhere, or another wrapper); nothing needs installing.
  - Scheduled tasks with python in them are BrightHR-InVentry Presence Sync, SDI AM CRM Morning Review and SDI HR Morning Summary, not the portal.
  - **Next:** robocopy the backend folder again, re-run the script on the server. The installer now finds nothing to change; answer Y anyway and it restarts the service and write-tests both shares as SYSTEM (SDI-APP01$).
- **SDI-APP01 restarted on the new code (21:01:34).** The first Y run had stopped at the prompt, so the service had not been restarted. `Stop-Service SDIIntelligence` ended the 13 Nov process (28304) cleanly; port 8071 was then free; `Start-Service` → new listener PID 46832 at 21:01:34. `.venv\Scripts\python.exe -c "import app"` → "app loads OK".
  - **Left alone on purpose** (found while checking): 7 Notepad windows holding the portal's `.env` (since Aug); `voicecrm_connector.py` and `tti_connector.py` (live integrations, each a .venv + Python310 pair); an old hand-started `app.py` pair from 13 Oct (40704 / 40028), not holding 8071.
  - **Security note (existing, not tonight's):** the server's `.env` has **SDI_API_KEY blank**, so the portal's access gate is OFF. Any PC on the network can call every endpoint directly, the existing ones and the two new pages'. It fits "any internal user" for now; set a key before wider use. Not changed (James's call).
  - The share write tests didn't run (the script stopped at the prompt). The first Regenerate on the server shows whether SDI-APP01$ can save to K: (LiveOrders), and its first READY estimate the same for SageEstimates.
  - The first Regenerate on the server pulls everything (the server's X3_EXPORT_DIR is empty): expect 30–60 min. It also gives the routes "skipped" count for SCRUM-165.

#### 20 Nov (night) – Saved files you can see and reopen, and "Load into Sage X3" (James: "see the files generated from each and see that they are saved down … a button to load up old previously generated files … save estimates to Sage X3, not just load up files")
- **James, 20 Nov night:** "EXCELLENT WORK TONIGHT … to be able to connect to Sage X3 is a HUGE milestone." Testing tomorrow. Server checks (Regenerate on SDI-APP01, a READY estimate there, the health check) left for tomorrow.
- **Seeing that files are saved (both pages):** after each run the page now **reads the folder back** and says so.
  - Estimate → X3: "📁 Saved for loading in K:\…\SageEstimates\<part>_<date>_<time> · ✓ checked hh:mm: 4 files in the folder (names)", or "⚠ not found in the folder".
  - Live Orders: after "Done … saved SDI_Live_Orders_….xlsx" it adds "✓ in the folder (size, checked hh:mm)" from the Workbooks list.
- **Loading earlier files (Estimate → X3): 📂 Saved estimates button** (top right). It lists every folder in K:\Operations\Reporting\SageEstimates:
  - sort newest / oldest / by part; search; filter "in Sage X3" / "not loaded yet";
  - **Open** shows it on the page again, with its X3 load; **Files** lists each file with **👁 Preview** (load files and workbooks shown in the page, no Excel) and **Download**; **Copy path**.
  - A READY run's saved folder now also holds its `run.json` (no trace), so it reopens from K: alone, even from another PC's run. The four folders saved earlier today have no `run.json`: Open shows their files only.
  - Every file on a result (write-up, three load files) also has **👁 Preview**.
  - Live Orders already had this (📂 Workbooks: Preview, View in the dashboard, Download).
- **Save estimates to Sage X3: `sagex3/integration/x3_api/x3_load.py`** (the write half; `x3_api.py` stays read-only). On a READY result there's a yellow box:
  1. **Check against Sage X3**: a dry run. It reads X3 live and lists, for the product, the BOM and the route, CREATE or "ALREADY IN X3 - left as it is", the values to be sent ("What will be sent") and how each X3 menu number becomes X3's value ("USESTA 2 → availableToUse").
  2. **Load into Sage X3**: type the part code to confirm. It creates product → BOM → route, stops at the first thing X3 refuses (with X3's message), logs it in the run's `x3_load.json` (copied to the saved folder) and `x3_load_history.jsonl`, and shows **IN X3** in both lists.
- **Rules, in the code (not settings):**
  - **TEST COMPANY ONLY:** the training site (-trn) and endpoint X3ERPV12_SDIMIG; anything else is refused. Production live data is never changed. Live needs a code change and sign-off.
  - **CREATE-ONLY:** the only mutation it can build is `create`. It reads X3 first and skips anything that exists (a product with that code; any BOM or any route for that part). Nothing existing is changed or deleted. For the product this matches James's rule ("if they're already in Sage X3 they get rejected"): it's skipped instead of being sent to be refused.
  - No retry on a write. A separate connected application and settings file (`x3_load.json`, never in git or chat), so the Live Orders connection stays read-only.
  - The X3 field names aren't guessed: `x3_load.py mutations` reads X3's schema (read-only) and maps each load-file field (ITMREF, TCLCOD, CPNITMREF, WST …) onto X3's create input. Anything unmapped, or required by X3 and not in our files, is a STOP.
- **Tested against a fake X3** (schema with create mutations): 27 checks (README section 4), plus the whole page in a browser (upload → READY → saved ✓ → check: 3 CREATE → load → LOADED → check again: all "already in X3", load button off → reopen from 📂 → previews of .txt and .xlsx; no errors; phone width OK).
- **NOT YET RUN AGAINST THE REAL X3.** To switch it on (James, on SDI-APP01, PowerShell as administrator; README `sagex3/integration/x3_api` section 4):
  1. In X3 training: a second connected application (e.g. "SDI Estimate loader (test)") for X3ERPV12_SDIMIG, whose user can create products, BOMs and routings.
  2. `$env:X3_LOAD_CONFIG = "C:\ProgramData\SDI\x3_load.json"`, then `python x3_load.py setup` and `python x3_load.py mutations` (read-only). **Send Claude the `mutations` output.**
  3. If it lists no create for product / BOM / routing: they're switched on as admin in X3 Builder (API operations, GESAPIOPE, "mutations based on X3 class"). No Acuity.
  4. Re-run the server script: it adds `X3_LOAD_CONFIG` to `.env`, locks `x3_load.json` down like `x3_api.json`, and restarts the service.
  5. First real load: Tim's Gift Card Header. Its part is already in X3, so expect product "already in X3", BOM and route CREATE (if X3 holds no BOM / route for it), then compare in X3 with the write-up.
- **To check on the first plan:** the route file has use status **1** and the BOM **2** (as in the files loaded by hand). The plan shows what X3 calls each; if route 1 is "in development", say so before loading.
- **Security note:** SDI_API_KEY is blank on SDI-APP01 (existing), so any PC on the network could press Load. It only reaches the test company, create-only, with the part code typed. Set a key before this goes near live.
- **Register:** the builder (`register/`) was lost with the scratchpad on 19 Nov and hasn't been rebuilt. Tonight's items are in Jira and here: EST-10 (estimating import: page, saved list, load into X3 test) and LO-00 (Live Orders save check).
- Jira: SCRUM-210 → In Progress (comment: built vs "Done when"); **new SCRUM-335 (EST-04, sub-task of SCRUM-210): load into Sage X3, test company, create-only**; SCRUM-241 (comment: save check, missing-data email); SCRUM-167 (comment: what the email asks of the WO and stock load).
- **Missing-data email** (James: to Simon, Marc, Liz, James Ryan and Rachael) drafted in chat, for "full Live Orders sheets": WOs and stock in SDI Mig (empty), WO status values, routing operations with no main work centre, FGSL stock-managed, the 110 parts on WO Suggestions with no BOM / route, standard costs, PO receipt dates, call-off list, Comments / Prog / Tube req at cut-over, "MCS" and the REV folder. Kept to data: nothing about the API or the portal is asked of Acuity.
- **SDI-APP01 updated to tonight's code (22:01).** The server script printed the right preview (3 files + `.env` X3_LOAD_CONFIG) and then sat waiting: it was run from **PowerShell ISE**. ISE can't pass typing to a script started with `powershell -File`, so the Y/N question never showed and Y did nothing. Applied by hand instead:
  - `add_live_orders_to_portal.py … --apply` → backups `*.bak-20261120-220119`;
  - `Restart-Service SDIIntelligence -Force`;
  - `/api/estimate-x3/x3/status` answers `{"setup":false, … "ready":false}`, so the server runs the new code; "not set up" is expected until the X3 write connection exists.
  - **Server script fixed:** if it can't ask (ISE: input redirected) it stops with "Run it in Windows PowerShell (the blue console), or add -Yes" instead of waiting for ever. `-Yes` answers "Apply these changes?" (read the preview first), but never the wrong-machine check.
  - The script's write tests of the two K: folders didn't run: the first READY estimate on the server ("✓ checked: 4 files in the folder") and the first server Regenerate prove them.

#### 22 Nov – SDI Mig / We are SDI (UAT) switch on both pages; estimates load back into their own environment; "why is the sheet blank" report (James)
- **James, 22 Nov:** "build the SDI Mig / Stage choice switch through the web pages. We also need to write the save-back of the estimate to the relevant environment … the Live Orders sheet was blank despite us having some data in Sage X3 … get it set up on We are SDI also so that the users can test, as that's their UAT."
- **"We are SDI" = folder ACUX3, endpoint `X3ERPV12_ACUX3`**, on the same training site as SDI Mig. The 20 Nov note "leave alone" is superseded by James's instruction: it's the users' UAT. Reading it and creating estimates in it are both allowed. Production stays out of reach.
- **One list of environments:** `x3_api.ENVS`, `mig` = SDI Mig (test), X3ERPV12_SDIMIG; `uat` = We are SDI (UAT), X3ERPV12_ACUX3. The connected application is site-wide, so the same read-only settings file works for both: the endpoint header picks the folder. Each environment has its own folders, so nothing mixes:
  - X3 pulls: `X3_EXPORT_DIR` (SDI Mig, unchanged) and `X3_EXPORT_DIR_UAT` beside it;
  - runs: `LIVE_ORDERS_RUNS` and `…_UAT`;
  - workbooks in the same K: folder, named `SDI_Live_Orders_MIG_<date>_<time>` / `SDI_Live_Orders_UAT_…`. Untagged names from before 22 Nov count as SDI Mig. Production's notes carry forward only from the same environment's last workbook;
  - saved estimates: `<part>_MIG_<date>_<time>` / `<part>_UAT_…`.
- **Live Orders page:** a switch **SDI Mig (test) | We are SDI (UAT)** in the bar, and a badge "Sage X3: …" by the date. If the data loaded is from the other environment, the badge warns. Regenerate, the views, Workbooks and history all follow the switch. One Regenerate at a time across both; the other environment's page says "Busy: generating …".
- **Estimate → X3 page:** the same switch, shared with Live Orders (remembered on the PC).
  - The estimate is checked against **that environment's** X3 product list. For UAT that list arrives with its first Live Orders Regenerate; until then the page says so.
  - The saved folder is tagged.
  - **Load into Sage X3 writes back into the environment the run was checked against** (run.json `env`), whatever the switch shows now. The box says which.
- **`x3_load.py`:** allowed endpoints are now SDIMIG and ACUX3, on the -trn site only (still in code), and still create-only. X3's API set-up is per folder, so each endpoint has its own schema: `mutations --env uat` → `x3_load_schema_X3ERPV12_ACUX3.json`. `status --env`.
- **Blank sheet: the page now says why.**
  - `x3_source.py` counts, per data set, the rows X3 sent, the rows kept, and why the rest were left out (e.g. "200 workOrderStatus=planned, 100 workOrderStatus=closed"). It also lists the status values X3 sent ("statuses from X3: …"), to check the filters against real values.
  - The report travels in `status.json` (`adapter`) and in the run's JSON (`x3_report`). A **"What X3 sent"** link sits by the Done line. When no works orders come through, the panel opens by itself: "Sage X3 sent N works-order lines, but none are on the sheet - see left out", or "has no works orders: none were sent".
  - Also: a status value that names the opposite ("notClosed", "unclosed") no longer counts as closed.
  - **Why 20 Nov's sheet was blank:** not known yet. The next Regenerate shows it. Most likely SDI Mig really has no open firm works orders (SCRUM-167); otherwise their status values are caught by the closed / planned filters, and the report will show which.
- **Tested** (fake X3 data, MOCK names, both environments):
  - loader: 31 checks, including "a UAT run loads into X3ERPV12_ACUX3 only" and "UAT needs its own schema first";
  - Live Orders in a browser: SDI Mig regenerate → 300 works orders, `…_MIG_…` saved ✓; switch → UAT regenerate with every WO planned / closed → empty sheet and the "⚠ No works orders on the sheet - why" panel; Workbooks list per environment;
  - Estimate: the switch carried over (UAT) → READY → `<part>_UAT_…` folder ✓ → check → 3 CREATE → loaded into X3ERPV12_ACUX3 only; switch to SDI Mig → a separate check → 3 CREATE there; saved list "This environment / Both";
  - no page errors; phone width OK.
- **To switch UAT on (James):**
  1. pull, robocopy, installer `--apply` and restart on SDI-APP01, in the blue PowerShell console, not ISE;
  2. a 3-row trial read of ACUX3 (`x3_api.py pull --env uat --limit 3`): proves the X3 user can open that folder;
  3. Live Orders → We are SDI (UAT) → Regenerate (first full pull, 30–60 min);
  4. for loading estimates into UAT: `x3_load.py setup` (once), then `mutations --env uat` (read-only), and send Claude the output.
- **22 Nov, deployed on SDI-APP01** (09:49, backups `*.bak-20261122-094926`; four files; service restarted).
- **First read of We are SDI: `503 no available server`** for endpoint X3ERPV12_ACUX3, on every retry. That answer comes from Sage's cloud, not from our request: nothing is serving the X3 API (X3 Services / GraphQL) for that endpoint.
  - SDI Mig's endpoint answered normally on 20 Nov.
  - Either We are SDI's services are down or asleep right now, or the X3 API isn't switched on for that folder. The Endpoints screen showed the "X3 Service" column blank on every row, SDIMIG included, so that column doesn't settle it.
  - **Fixed in our code:**
    - a pull now stops at the first "X3 isn't answering" and marks the rest "not tried" (it was waiting ~3 min per data set);
    - Live Orders says "Sage X3 - We are SDI (UAT) - isn't answering … Nothing was read, so no new workbook" instead of a confusing missing-file error;
    - **new `x3_api.py ping [--env uat]`**: one try per environment, GraphQL and REST status codes only, no data.
  - **Next:**
    1. `ping` both environments.
    2. If SDI Mig is OK and We are SDI gives 503, ask whoever runs the site (Sage cloud / Acuity, James's call) to start or switch on the X3 Services (GraphQL API) for endpoint X3ERPV12_ACUX3.
    3. If REST answers for ACUX3, it is a fallback for reading.
- **22 Nov, `ping` from James's PC: BOTH environments, BOTH APIs answer `503 no available server`.** SDI Mig and We are SDI, GraphQL and REST alike. So the whole training site's X3 back end isn't answering: Sage's side is down, in maintenance or asleep (a Sunday). It is not our set-up and not specific to We are SDI.
  - Check: does the X3 sign-in at https://sdi-displays-trn.uk.sagex3.com work in a browser? If not, report "training site down" to whoever looks after the site (James's call; a site outage, not an API question).
  - Re-run `ping` later. Both GraphQL OK means Regenerate can run: SDI Mig first (its "What X3 sent" explains 20 Nov's blank sheet), then We are SDI.
- **22 Nov, James: "Sage is down at the weekends … we will need to be able to do work / testing on weekends."** A note to Marc was drafted in chat: is the training site shut down at weekends on purpose, can it stay up (users' UAT in We are SDI, migration work, and the cut-over itself, 31 Dec to 4 Jan, crosses a weekend), and if not always, which weekends with how much notice.
  - **James: don't mention the API work to Marc.** He wasn't happy about the connection to their environment, because it takes from his dev team's work. Our own tooling stays out of anything sent to Acuity.
  - Resume Monday 23 Nov: `ping`, then Regenerate SDI Mig, then We are SDI. The server already has the early-stop fix (robocopy 22 Nov).

#### 22 Nov – Year-end product-line report for one key customer (account director's request; `sagex3/reports/customer_year_end.sql` + `customer_year_end_xlsx.py`)
- **Asked:** a year-end record of every product line one customer buys, from Access, before the move to Sage, to review quantities and find cost-effective manufacturing improvements and margin. He's away, so James asked for it to be prepared on assumptions, which are stated when it goes back to him.
- **`customer_year_end.sql`** (READ ONLY; placeholders in git: the customer's name and part-code prefix are set in SSMS only):
  - accounts whose name matches, plus that customer's part-code prefix ordered through any other account;
  - every order line since 1 Jan last year (price = discounted price per its 'per' quantity, else the original, as vw_SOH_V2);
  - the works orders for those parts, completed since 1 Jan last year plus open ones, with booked material / labour / subcontract cost;
  - each part's Access standard cost;
  - Results to File, tab delimited.
- **`customer_year_end_xlsx.py --customer "<name>"`** (the name appears only in the workbook). Tabs:
  - Read me: period, accounts, **8 stated assumptions**;
  - Summary: this year to date against last year, margin bands, top 15 by value with a chart;
  - By part: units, value, prices, works orders, batch sizes, scrap, cost per unit and its basis, margin, flags;
  - Opportunities: margin under 25% or a loss, batch size, scrap / rejects, price below the usual price, high-labour volume lines; ranked by a rough yearly £, stated as estimates;
  - Order lines, Works orders, Accounts.
- **Key assumptions:**
  - calendar year to date, re-run on 31 Dec for the final record;
  - values as ordered, ex VAT, no invoices;
  - cost = booked works-order cost ÷ good quantity, else last year's, else standard cost; no overheads unless booked;
  - margin is a contribution figure;
  - carriage etc. kept separate.
- Tested on MOCK data (25 parts, 215 lines, 208 works orders); rendered with LibreOffice. Not yet run on Access. The output never goes in git (customer data).
- **Registered with the other Access → X3 reports (REP-00..23, section 20.3) under SCRUM-212:**
  - **REP-24** (SCRUM-336): this customer year-end report. X3 version after go-live: the same report from X3 sales order lines, works orders with actual costs, and standard costs once loaded (API app or request), proved against Access first, as REP-22.
  - **REP-25** (SCRUM-337): Ian Knight's customer parts history (20 Nov). Its `COR_PRICE_PER` price column is to be checked: `…_PER` is usually the "per" quantity; align with the vw_SOH_V2 price rule.
- **First `--run` on James's PC: `Login failed for user 'SDI\james.gray'` on 10.0.0.200** (18456): his Windows login has no access on that server.
  - Use the server name SSMS connects to (`--server`), or the SQL login SSMS uses (`--login <user>`; the password is asked for, hidden, never stored).
  - Separately: `sql/src/test_conn.py` in the repo holds a SQL login's password in plain text (and in git history). Flagged to James: change that password. Not touched.
- **Run on Access 22 Nov, the plain way (James's choice):** `sagex3/reports/customer_lines_plain.sql`, which is self-contained and read-only. Paste it into SSMS and press F5. It returns two grids, which are copied with headers into Excel, the same way as the earlier Access reports. The Results-to-File and `--run` routes stay in the repo but weren't used. Placeholders only in git.
  - Result: 392 parts and 4,678 order lines (1 Jan 2025 – 22 Nov 2026). Grid 1 and grid 2 totals agree to the penny.
  - **Findings that change how the margins can be read:**
    - Booked **labour is zero on every 2026 works order**, and so are **rejects and scrap**. Cost is materials (+ subcontract) only, so the margin is a *material* margin and the scrap flag never triggers.
    - A finished part's works order often carries only the final-assembly materials. 17 parts show a material margin over 90%, which isn't reliable.
    - The two largest lines this year have no works orders: probably bought in, with their cost on purchase orders.
    - About 44% of this year's product value has no cost in Access.
  - **Data to check in Access (on the workbook's "Check these" tab):**
    - one open line keyed at 10× the usual price;
    - two lines at about 0.5% of the usual price;
    - a few call-off (CO) lines carrying a price;
    - one part whose price went from about £10 to about £38.
  - Workbook built from the pasted grids by Claude: Read me (9 assumptions), Summary (SUMIFS formulas), By part, Order lines, Check these. It lives in the session scratchpad, **never in git** (customer data).
  - Re-run on 31 Dec for the final record.
  - **X3 lesson:** in X3, works orders need labour and scrap booked (time and production tracking) if this report is to give true margins after go-live. Noted on REP-24.
- **Sent to the account director, 22 Nov** (James, by email, with the workbook):
  - **Email 1:** headline figures, improvement pointers (batch sizes, price spread, the Flags column) and the margin caveat. Two lines in it were wrong or unclear: "I've asked for them to be checked" (nobody had been asked yet) and "estimate labour from the routing times" (unexplained).
  - **Email 2 (follow-up):** corrected both and asked four questions. **Waiting on his reply:**
    1. Who enters this customer's orders, so the mis-keyed lines on "Check these" can be checked and corrected in Access by the person who owns them? We don't change live data.
    2. The two largest lines have no works orders. Are they bought in, and who has the buy-in cost?
    3. Who can confirm that CO lines are call-offs of stock already invoiced on the CH/OS line? (This is assumption 4 in the workbook.)
    4. Does he need margins that include labour, or are material margins enough?
       - If labour is wanted: estimate it from Access routing times × work-centre hourly rates, with Charlotte for the rates.
       - Not started; a yes/no decision for him.
  - **Lesson:** draft emails must not claim an action that hasn't happened, and must explain technical terms (routing = route) in plain words.

#### 23 Nov – Sage X3 back up; Live Orders tested on both environments; links for the users' email
- **`ping` from James's PC, 23 Nov:** SDI Mig and We are SDI both answer **GraphQL: OK**, so We are SDI needs no extra set-up. The connected application covers the whole site.
  - REST returns 404 "Endpoint not found" on both. The REST URL uses the folder name where Sage expects its endpoint name. The portal doesn't use REST (it's a backup way of reading), so this is noted, not fixed.
- **20 Nov's blank SDI Mig sheet explained by its own numbers:** 0 works orders but 892 WO suggestions, 110 of them with no BOM or route. So SDI Mig has sales orders, BOMs and routes but no open works orders. Today's Regenerate on SDI Mig is running; its "What X3 sent" will say whether X3 sent no works orders or only planned ones.
- **Links for the users' email (not yet on the server: deploy after testing, with the guide changes):**
  - `…/api/live-orders/dashboard?view=ug` opens the user guide directly.
  - `?env=uat` on Live Orders or Estimate → X3 picks We are SDI and remembers it on that PC.
  - `…/api/estimate-x3/page?view=guide` opens the Estimate → X3 user guide directly.
  - Both were tested in a browser.
- **User guide updates:**
  - Use the page as normal while Regenerate runs; it runs on the server. (James asked whether clicking would interrupt it.)
  - One Regenerate at a time across both environments ("Busy").
  - The first run in an environment takes 30–60 minutes.
  - The example workbook name now includes UAT/MIG.
- **Deploy, once both environments are tested:**
  1. On James's PC: `git pull`, then robocopy the repo to the server.
  2. On the server: run the installer with `--apply`.
  - No service restart is needed for pages. Don't restart while a Regenerate is running.
- **Emails to users:** Live Orders and Estimate → X3 write-ups drafted for Dave first, each telling him to hold off until James has tested. Then Dave, James Ryan, Simon, Charlotte, Matt, Liz and Rachael Smith once testing is done. Estimating comes next.
- **SDI Mig Regenerate, 23 Nov 10:58–11:44 (about 45 min): works end to end.**
  - Saved `SDI_Live_Orders_MIG_2026-11-23_1144.xlsx`, ✓ in the folder (82 KB).
  - **What X3 sent, by data set:**

    | Data set | From X3 | Notes |
    |---|---|---|
    | wo_products | **0 rows** | |
    | stock | **0 rows** | |
    | so_lines | 2,625 rows | all `lineStatus=pending`; customer order ref and currency not in our field list (minor, to add) |
    | po_lines | 483 rows | all `isClosed=False` |

  - **So the empty sheet is the data, not Live Orders.** SDI Mig has no works orders and no stock loaded. Live Orders fills once works orders and stock are migrated into SDI Mig (SCRUM-167). The SO and PO lines are all open, so filtering them at X3 would save little here.
  - **Most of the 45 minutes was the once-a-day master data** (products, BOMs, routes), about 25,000 rows at 50 rows a request plus a 1 s pause. Later runs the same day read only the transactions.
- **Faster reading:** `x3_api.py` now reads 200 rows a request (was 50) with a 0.3 s pause (was 1 s). Both can be changed without code, through the `X3_PAGE` and `X3_PAUSE` environment variables.
  - The 20 Nov overload was 200 rows × 159 fields; our field lists are now about 10–15 fields.
  - To prove before We are SDI's first run: a one-request trial of 200 rows.
- **Is the data in Sage? Ethan says works, purchase and sales orders are in Sage,** but SDI Mig sent no works orders and no stock. A trial read of We are SDI sent 98 works-order lines and full pages of stock and BOMs. So either Ethan's data is in We are SDI, or SDI Mig's isn't visible to our connection's user or site.
- **New `x3_api/x3_inventory.py` (read only, same lean fields and paging as the Live Orders pull):** for SDI Mig and We are SDI side by side, it reads every data set Live Orders uses, plus works-order headers and operations and work centres. For each it reports:
  - rows, and identical rows repeated;
  - repeated keys (to tell our read doubling a line from two genuine lines);
  - status values;
  - date ranges, with the most common date;
  - errors.
  - Specific checks:
    - sales order lines with the same order, part and quantity;
    - how many lines share the most common requested delivery date (SDI Mig showed 06/11/26 on every WO Suggestions line);
    - works orders sent;
    - stock by site.
  - Writes `SDI_X3_inventory_<date>_<time>.xlsx` to Downloads (Summary, Checks, one tab per data set). It holds business data: not for git or email. Tested against a fake X3 (two environments, a failed data set, X3 not answering).
- **Live Orders page fix (James, testing the switch to We are SDI):** with no data yet for We are SDI, the header stayed on "Loading We are SDI (UAT)…" and the tiles still showed SDI Mig's figures (892 WO suggestions, 110 no BOM / route).
  - **Now:** switching environment clears the figures at once. If there's no data, the header says "No Live Orders data yet for We are SDI (UAT)" and the box says "It hasn't been generated in this environment yet – press Regenerate", instead of "404 Not Found".
  - User guide, How it works and Workbooks stay available.
  - Tested in a browser: SDI Mig with data → We are SDI with none → back to SDI Mig.
  - Deploy with the next pull / robocopy / installer `--apply`; no restart.
- **We are SDI Regenerate started about 12:30.** X3 sent 98 works-order lines (`wo_products: 98 rows`).

#### 24 Nov – monday.com: decision on how it would connect
- **James: monday.com and Sage X3 don't talk to each other directly.** Any link goes through our own code, which already reads X3 through the connected application. Third-party X3 ↔ monday sync tools (Stacksync, Alumio and so on) are not used.
- **Shape, if it goes ahead:** a small job on SDI-APP01 reads X3 with the existing code and writes chosen data to monday through monday's API. Claude agents use monday's official connector.
  - Writing into X3 from monday would follow the estimate loader's rules: create only, test environments only, until signed off.
- **Not started.** First: what monday would be used for (sales pipeline / CRM, production or project tracking, customer-facing), and whether SDI has an account.
  - monday.com is mainly a work-management platform; it also sells a CRM product.

#### 23–24 Nov – Live Orders and Estimate → X3 on We are SDI: first real run, test steps, users' emails
- **Live Orders, We are SDI Regenerate, 23 Nov 12:30–12:39.**
  - **First run of the day, about 10 minutes** (with the 200-row reading). SDI Mig's first run that morning took 45 minutes at 50 rows; its second run took a few minutes.
  - **First real Live Orders:** 20 works orders to make (20 top level), 396 hours. 17 red, 3 amber, 0 green, 0 overdue. 92 WO suggestions, 14 with no BOM or route.
  - Saved `SDI_Live_Orders_UAT_2026-11-23_1239.xlsx` ✓ in the folder.
  - **To check before users rely on it: 17 of 20 red and none green.** X3 has stock in We are SDI (the trial read over 200 rows). Stock arrives keyed `product._id`; if that isn't the part code, every component shows 0 stock.
    - Test 5 of James's steps: one red works order's component against X3 stock.
    - Also pending: James to paste What X3 sent.
- **Test steps written for James** (We are SDI only, for now):
  - **Live Orders (12 steps):** deploy, badge, What X3 sent, Overview, 2 works orders against X3, the red/stock check, work-centre load, shortages, WO suggestions, notes carry-forward over a second Regenerate, switching environments, the guide link.
  - **Estimate → X3 (11 steps):** READY / NOT READY, the write-up, the saved `_UAT_` folder, Saved estimates, a deliberate mistake, both layouts, an import by hand into We are SDI, Load box "not set up", the guide link.
- **Users' handover emails drafted for We are SDI:**
  - Live Orders: to Dave, James Ryan, Simon, Charlotte, Matt, Liz and Rachael Smith. It covers what it is, that this is test data and Access stays live until go-live, the links, step by step by role, and notes. To send after James's tests.
  - Estimate → X3: to Dave and the estimators. It says not to import into X3 themselves yet (send James the folder name), and lists the common STOPs.
- **24 Nov: James sent the Estimate → X3 email to Dave before testing it himself, for exposure.** Nothing can be broken: the page only reads X3, a run only adds a new folder in SageEstimates, and Load into Sage X3 isn't switched on. Dave's findings come back to James.
- **Estimate loader setup on SDI-APP01 (23 Nov) didn't complete.**
  - Python's typed questions didn't work in the consoles used: ISE holds the questions back, and in the remote-desktop console answers only moved on after Ctrl+C.
  - **Next:** setup takes the client ID and user on the command line and the secret from the clipboard, with no questions. Then `mutations --env mig` and `--env uat`.
  - The second connected application (create rights) is still to be confirmed as created.

#### 25 Nov – Live Orders: Simon's and Dave's feedback, notes in the portal, Ask the guide, fixes 1–6
- **Simon's and Dave's feedback, and James's decisions:**
  - **Customer date:** removed from the Live Orders view, CSV and workbook. The shop floor doesn't need it. It stays in the data file.
  - **The busy auto material column** ("SHEETMETAL14 to call off …"): removed from the main view.
    - The reason now shows at the top of each line's exploded BOM (click the line).
    - The workbook's Exploded BOMs tab is unchanged.
  - **Material** is now a blank typed column for Production's own notes (Dave: "leave blank for us to make notes").
  - **New typed Notes column** (Dave: "another section like this … to make notes").
  - **Shops** show as letters M / J / A everywhere, not coloured dots. In the workbook the three shop columns hold the letters.
  - **BOM level column:** kept. James will check it with Estimating.
  - **Simon: the spreadsheet isn't collaborative.** Answered by typing notes in the portal.
  - **"Where the job is" (process tracking):** deferred. It needs X3 works-order operations booked; to discuss with Production.
- **Notes typed in the portal (James: "ok, do it"):**
  - **Columns:** Comments, Prog, Tube req, Material, Notes.
  - **Typing:** click a cell, Enter to save. The page asks for a name once per PC.
  - **Sharing:** everyone sees the note within 30 seconds. Hovering shows who wrote it and when.
  - **Storage and log:** one store per environment, `<runs>\notes.json`. Every change is also logged to `notes_log.jsonl`: who, when, old and new text.
  - **Regenerate** merges the portal notes with anything typed in the newest workbook (`live_orders_notes.py`):
    - changed in one place only: that change is kept;
    - changed in both: the later change wins.
  - The new workbook and its data file then hold the merged notes.
  - Older runs opened from Workbooks are read-only.
  - **Tested over two runs:**
    - a portal-only note came through;
    - an Excel-only note came through;
    - with both changed, the later change won each way.
  - Notes typed in the 20 Nov layout's "Production's material note" column carry into Material.
- **Portal or spreadsheet, now in the user guide:**
  - The portal is the daily working tool.
  - The spreadsheet is the saved record: print, send, sort in Excel, look back.
- **Ask the guide (James: "like a chat bot"):** a 💬 box at the top of the Live Orders and Estimate → X3 user guides.
  - Claude answers from that page's guide only (plus How it works for Live Orders). It never sees works orders, estimates or X3 data. The page asks people not to type customer or supplier details.
  - Endpoints: `POST /api/live-orders/ask` and `POST /api/estimate-x3/ask`, both in `guide_ask.py`.
  - Model and settings: the current Opus model at low effort. The guide is sent as a cached prompt. The API's own refusal fallback is on.
  - **Without Claude,** the box shows the two guide sections that best match the question. This covers no `ANTHROPIC_API_KEY` in the portal's `.env`, no `anthropic` package, or any error.
  - **To switch Claude on:** James puts `ANTHROPIC_API_KEY` in the portal's `.env` himself and runs `pip install anthropic` for the portal's Python. Restart the service afterwards. The key never goes in chat, git or email.
- **Fix 1, the red/stock check:**
  - **What X3 sent** now has a "stock check" line: the parts in stock, the X3 column the part code came from, and how many of them appear on the PO, SO or works-order lines.
  - If none match, a WARNING opens the panel by itself.
  - The pull also asks X3 for the stock's `product { code }` and keeps it only if X3 accepts it. The adapter prefers `product.code`, so if `_id` was the problem, the next Regenerate fixes it.
- **Fix 4, SO lines:** the pull tries the order header's customer order reference and currency (`salesOrder { customerOrderReference }`, `salesOrder { currency { code } }`, and `currency { code }` on the line).
  - Each is tried once with one row and kept only if X3 accepts it.
  - The log line says which were kept.
- **Fix 5, overnight refresh (SCRUM-333):**
  - At 05:30 the portal reads products, BOMs and routes for SDI Mig, then We are SDI. The time is set by `LIVE_ORDERS_OVERNIGHT` in `.env`, or `off`.
  - It uses Regenerate's one-at-a-time lock: Regenerate shows "Busy: reading products, BOMs and routes … (the overnight refresh)".
  - The day's Regenerates then read only works orders, stock and orders.
  - If a night fails, the first Regenerate after 24 hours reads them itself, as before.
  - Logs: `<runs>\overnight.log` and `live_orders_overnight.json`.
- **Fix 6, user guide:** new sections for notes, portal or spreadsheet, red / amber / green and the shop letters, and the overnight refresh.
  - How it works is updated, and so is the Word guide's text (`build_guide.py`).
- **Tested here:**
  - the pipeline on mock X3 data (layout, letters, merged notes);
  - the notes and ask endpoints: validation, the log, environments kept apart, no key, a mock Claude, a refusal, a 500;
  - the overnight lock;
  - the optional-field probe;
  - the page in a browser: typing, Shift+Enter, Esc, polling, search, CSV, the BOM drop-down, the warning panel, and the chat on both pages.
- **Deploy:**
  1. pull;
  2. robocopy;
  3. the installer with `--apply`, which now also copies `guide_ask.py`;
  4. `Restart-Service SDIIntelligence -Force`, because the routes changed. Never during a Regenerate.
- **Still open:**
  - Fix 3, SDI Mig's SO due dates and doubled lines: needs the inventory summary from James.
  - Fix 2, the page fix: goes out with this deploy.
  - James to check the next We are SDI run's stock check line.

#### 26 Nov – Purchase orders through the toolset: James's direction, and PO Suggestions (read-only) built
- **James (25 Nov):** can the tool raise purchase orders, or suggest them for people to raise and save back to Sage X3? "The idea is to remove the dependency on Sage X3 using this SDI Intelligence toolset."
  - **Decision: start with suggestions only** ("Suggesting purchase orders is easy and safe - let's do this to start with").
  - **Licences:** everyone in the company has a Sage X3 licence (James).
  - **Raising orders in X3 from the tool is a later step**, built like the estimate loader:
    - a person presses the button;
    - create only, test environments first;
    - approval and signing stay in X3.
  - **Still to settle for that step:**
    - whether this X3 lets the API create purchase orders (`x3_load.py mutations --env uat`, once the loader setup is done);
    - the audit trail (X3 records the connected application as the creator; we'd log who pressed the button);
    - Charlotte's agreement on the controls, including approval limits.
- **PO Suggestions, built 26 Nov:** a tab in the portal and in the workbook, a "POs to raise now" tile on the Overview, a user guide section and a How it works rule.
  - **What it lists:** each bought-in part the open works orders are short of, every BOM level. It uses the same quantities as Shortages.
  - **To order** = needed − stock − on open POs − on works orders.
  - **Needed by** = the due date of the first works order that can't be covered (works orders in due order).
  - **Order by** = needed by − the part's usual lead time.
    - The lead time is the median number of days from order date to expected receipt on the part's X3 PO lines, open and closed.
    - If the part has no X3 PO lines, the page assumes 14 days and marks it *.
  - **Status:** Late (needed already), Order now, This week, Later.
  - **Call-off materials** are marked.
  - **Last supplier, price, currency, purchase unit and last ordered:** from the part's most recent X3 PO line.
  - **Est. value** = to order × last price, only where the purchase unit is the stock unit.
  - **Read-only:** nothing is written to X3. Purchasing raise the orders in X3 as now; the next Regenerate counts the new order as on order.
  - **Suppliers show as X3 codes.** Names would need the supplier record from X3, which isn't read yet.
  - **Not in yet:** minimum order quantities, pack sizes, price breaks.
  - **Tested on mock X3 data:** the figures were checked by hand, including the late, now, call-off and no-history cases, the workbook tab, the page filters, search, CSV, and Ask the guide finding the new section.
- **Deploy:**
  - Steps: pull, robocopy, then the installer with `--apply`.
  - Only the page and the build changed (no route code), so there's no service restart this time.
  - It shows after the next Regenerate.

#### 26 Nov – Dave's asks (weekly sections, zoom) and the read-only ideas advanced (James: "advancing as far as we can now that the users are engaged")
- **Dave, on the Live Orders page:** "it's great mate". He asked for two things:
  - weekly sections, as in his sheet;
  - zooming out below 100% and a bigger viewing area.
- **Weekly sections:**
  - **Portal:** a band above each week.
    - It shows the works orders, the balance, hours by shop (M / J / A) and the red count, for the lines shown under the current filters.
    - Overdue weeks are tinted.
    - Click a band to fold that week.
  - **Workbook:** a band row above each week, with its hours per work centre.
    - These use SUBTOTAL, so they follow the filter and row 5's totals skip them.
    - The colour scale covers only the works-order rows.
    - Notes carry-forward ignores the band rows (no WO number).
- **Zoom and full screen:**
  - **− 100% +** in the top bar sets the zoom from 50% to 130%, remembered per PC.
  - **⛶ Full screen** opens Live Orders in its own browser tab when it's inside the portal (F11 then hides the browser's bars).
  - The Live Orders table now fills the screen below the tabs at any zoom: 25 rows at 100%, 31 at 80%, 35 at 70% on a 900-pixel-high screen.
- **Ideas list (25 Nov): the read-only ones are built.**
  - **Late POs (Purchasing):**
    - open PO lines past their expected date, or due in the next 7 days;
    - for each, the works orders waiting on the part, and how many of them are red;
    - **✉ Copy chase text** per supplier. It copies an email body to paste and send by hand.
    - Nothing is sent from the portal. The guide repeats Claire's BCC rule for any email to several suppliers.
  - **Order lookup (Customer Services):**
    - every open SO line, searchable by order, customer order reference, account or part;
    - shows the works orders making it, with status and due date;
    - flags a works order due after the customer's date, and lines with no works order yet.
  - **Go-live data checks:**
    - made parts with no BOM or no route;
    - BOM components that aren't X3 products;
    - route work centres not in the work-centre map;
    - products with no description.
    - "Made" means `isManufactured`, or an FG category.
    - Up to 5,000 rows are listed, with counts per check. The list shrinks with each Regenerate as the data is fixed.
- **Each of these** has a portal tab, a workbook tab, a user guide section and a How it works row. Ask the guide finds each section.
- **Tested on mock X3 data:**
  - weekly bands, folding and filters;
  - zoom (rows on screen as above), and Full screen inside a frame opening its own tab;
  - the late PO line and the chase text;
  - the order lookup by customer ref, and its "late" filter;
  - the five planted data problems;
  - the workbook tabs and their order.
- **Still waiting on decisions:**
  - the morning shortage email: how the server sends email;
  - raising works or purchase orders in X3: whether X3 allows creating them through the API (`mutations`), and Charlotte's controls;
  - shop-floor booking: same as above;
  - reports from X3: after go-live.
- **Deploy:**
  - Steps: pull, robocopy, then the installer with `--apply`.
  - No service restart is needed for this change.
  - It shows after the next Regenerate. Weekly sections, zoom and full screen work as soon as the page reloads.

#### 26 Nov – Deployed to SDI-APP01, note sent to James Ryan and Simon
- **Deployed on SDI-APP01:**
  - pull and robocopy;
  - the installer with `--apply` (at 00:11 the routes, guide_ask and pages; at 13:27 the page);
  - `Restart-Service SDIIntelligence -Force` (done 26 Nov, after the 13:27 apply).
- **First installer attempt** failed with "C:\Program Files\Python310\python.exe is not recognized". It was run in a window on James's own PC instead of the server. On the server it worked.
- **Note sent by James to James Ryan and Simon:**
  - how to refresh: check the environment switch, Regenerate, wait for Done, F5 if the page looks old;
  - the new features: weekly sections, zoom / full screen, notes, Order lookup, PO Suggestions, Late POs, Data checks, the user guide with Ask the guide;
  - still We are SDI test data, with Access live until go-live;
  - not to act on red / amber / green, PO Suggestions or Late POs until the stock reading is confirmed.
- **Still needed from James:** the "stock check" line from What X3 sent, after a We are SDI Regenerate.

#### 26 Nov – Estimate → X3: several estimates at once, pre-check, publish; loader setup without typed questions
- **James's ask (verbatim):** "we need to be able to drop in or add n estimate sheets and then click a pre check ? Where we can see the Boms, Routes and Products in files and view through the form itself for them to check. then they can publish this to sage. they can also bi pass that validate process and export direct to sagex3 and also generate the import files which all get saved to the UI for estimators to see old ones also." He also asked that it "look awesome".
- **Built (commit d7fcb90):**
  - **Three steps across the top**, with live counts: 1 Add estimates, 2 Pre-check, 3 Publish to Sage X3.
  - **Adding:** drop or choose one or several `.xls` / `.xlsx` estimates. They go on a list, and ✕ removes one. Files that aren't estimates are refused by name.
  - **① Pre-check:**
    - Each estimate runs through the existing converter (`POST /run`) against the live X3 product list.
    - The list shows READY or NOT READY (with the number of STOPs), the part code, new or already in X3, BOM lines and route operations.
    - The part-code override applies only when there's one estimate.
  - **👁 View:** opens one estimate's product, BOM and route files, the estimate-to-X3 write-up and its checks, on the page. These are the screens already tested.
  - **② Publish to Sage X3:**
    - For each READY estimate, it checks against X3 (`x3-plan`), then loads it (`x3-load`, with that estimate's own part code as the confirmation).
    - One PUBLISH confirmation covers the whole list.
    - Only the test environments (the guard in `x3_load.py`), create only, never changes or deletes.
  - **⚡ Check and publish in one go:** the "bypass" route. It pre-checks and publishes straight away, with no stop to review.
    - **Our checks can't be skipped,** because they are what produce the import files.
    - **A NOT READY estimate is never published.** It's held back and named in the summary, because X3 would refuse it and leave a half-loaded part.
  - **Before asking for PUBLISH,** publishing checks that the X3 write connection is set up. If it isn't, it says so and points to the saved READY files for importing by hand.
  - **Saved and visible:** every run stays under Earlier runs, for every estimator. READY runs are also saved in `K:\Operations\Reporting\SageEstimates` (📂 Saved estimates).
  - **User guide** steps rewritten. Ask the guide picks them up.
- **Tested with a stand-in server:**
  - 4 estimates plus a non-estimate: 2 READY, 1 NOT READY, 1 failed;
  - View shows 1 product row, 8 BOM lines and 9 route operations;
  - with publishing not switched on: the message appears and PUBLISH is never asked for;
  - with it switched on: 2 plans and 2 loads, each confirmed with its own code;
  - one go: 1 published and 1 held back, named.
- **Loader setup with no typed questions** (the 23 Nov blocker): `x3_load.py setup --client-id <id> --user <login> --secret-from-clipboard`.
  - The secret is read from the clipboard, never typed into the console, and the clipboard is then cleared.
  - It refuses an empty clipboard, ordinary text, or a live site. The secret is never printed.
  - Run it with `$env:X3_LOAD_CONFIG = "C:\ProgramData\SDI\x3_load.json"` set first, so the portal's service reads the same file.
- **To switch publishing on:**
  1. Confirm the write connected application exists in X3: create rights, its client ID, user and secret.
  2. Run setup as above.
  3. Run `x3_load.py mutations --env uat` (read-only) and send Claude the output.
  4. Make a first test load of one estimate into We are SDI.
- **26 Nov, afternoon – James: "update the user guide to the side and make the functional estimate space directly under the Estimate → Sage X3 section".**
  - **Done.** The user guide is now a panel that slides in from the right.
    - It opens with 📖 User guide (or `?view=guide`).
    - It closes with ✕, Esc or a click outside.
    - Ask the guide is inside the panel.
  - **The workspace** (add, pre-check, publish, plus Earlier runs) now sits straight under the heading.
  - **First use:** the panel opens by itself once, on the first ever visit.
  - **The heading text** now describes the several-estimates flow.
  - **Deploy:** pull, robocopy, then the installer with `--apply`. No restart.

#### 26 Nov, afternoon – Publish to Sage X3 switched on (product); BOM and route by hand for now
- **The write connected application "SDI Estimate loader"** was created on the training site (Administration → Administration → Authentication → Connected applications).
  - Url: `http://10.0.0.5:8071`.
  - Tokens validity: 300.
  - X3 Connector: blank. The "reference could not be found" warning on save is harmless.
  - Allowed user: SDIJG (James) for testing. **A dedicated API user is needed before live.**
  - One connection serves every portal user; X3 records SDIJG as the creator, and the portal logs who pressed Publish. **Before live:** limit Publish to named people.
  - Name has no "(test)": James expects We are SDI to become the live company. The loader is locked to the `-trn` site, so live would need a code change and sign-off.
- **Setup on SDI-APP01:** `x3_load.py setup --client-id … --user SDIJG --secret-from-clipboard` with `X3_LOAD_CONFIG=C:\ProgramData\SDI\x3_load.json`.
  - The secret was read from the clipboard (32 characters) and the clipboard cleared.
  - First try: the secret got pasted into the console (right-click pastes) and shown on screen. That secret was regenerated straight away and is now useless.
  - Lesson: paste the setup command first, copy the secret, then left-click the window's title bar and press Enter.
- **`mutations --env uat`:**
  - The connection signs in to We are SDI (X3ERPV12_ACUX3).
  - 29 create operations are offered. **Product create works, and every product field maps.**
  - **No create for BOMs or routings.**
- **Tried in X3 → Development → Data and Parameters → API → Operations (GESAPIOPE), in SDI Mig:**
  - **What's there:** Sage's standard CUD operations, e.g. COM_ITM_CUD = Product, built on window OITM. There's also PUR_POH_CUD = purchase orders, useful later. There's none for BOM or routing.
  - **Nodes exist for both:**
    - ManufacturingBom (table BOM) and ManufacturingBomLine (BOMD);
    - Routing (ROUTING) and RoutingOperation (ROUOPE).
  - **New operation `ZSDI_BOM_CUD` wouldn't save:** with Main node name ManufacturingBom, X3 kept saying "The main node name is required". Nothing was saved.
  - **Still open:** ask **Sage support** (not Acuity) how to expose BOM and routing creation through the GraphQL API in this version. Do it in We are SDI's folder too: operations are per folder.
- **So Publish now (commit after d7fcb90):**
  - It creates the product through the API, or skips it if X3 already has it.
  - It marks the BOM and route "import by hand": Usage → Imports, template YA00408BOM, then ZSDIROU2, using the files in the part's saved folder in K:\Operations\Reporting\SageEstimates.
  - The page lists them per part.
  - Tested against a stand-in X3 (product create plus 2 by-hand) and in the browser.
- **Deploy:** pull, robocopy, then the installer with `--apply`. Then the first real publish of one estimate in We are SDI.

### 26 Nov (evening) – BOMs and routes saved to Sage X3 automatically, through X3's own import templates

James: "we can't really offer a manual solution… what else can we do to auto import". Later: "we need to do the same for routes and the save products also (only where a product doesn't exist already)". Estimating also want **updates**: "if they change an estimate and resave".

- **Routes tried and dropped (We are SDI):**
  - **GraphQL operation built on an import template.** An Operations (GESAPIOPE) record of type Create/Update/Delete, method "Creation", which turns out to mean import-based (Sage's COM_ITG_CUD is built this way, on its JSON template JSOITG).
    - It needs a **Json (API)** copy of the template, which has to name a node on each identifier.
    - X3 refused every BOM node: ManufacturingBom, SalesBom and ManufacturingBomLine gave "Invalid value" or "main node name is required". Node binding API_BOM is Published = Yes, with Table Filter `{ type: 'manufacturing' }`.
    - The copy **ZJSOBOM was never saved**. Nothing changed in X3.
  - **Correction:** the X3 template for BOMs is **YA004BOMP** ("Bill of Materials Essentials", object BOD, two levels: E = BOM, L = BOMD). **YA00408BOM is only the migration file's name.** The portal's "import by hand" wording now says YA004BOMP.
- **Route that works: X3's standard import web service AOWSIMPORT (classic SOAP).** It runs an existing import template on the file content it's sent, the same as Usage → Imports.
  - **Classic SOAP pool `SDIEST`** (Administration → Web services → Classic SOAP pools configuration):
    - endpoint We are SDI (X3ERPV12_ACUX3), locale en-GB, user SDIJG;
    - 1 channel, auto start;
    - started, channel ready.
    - There were no pools before.
  - **Web service AOWSIMPORT published in We are SDI** (Development → Script dictionary → Scripts → Web services):
    - Sub-programme, script AOWSIMPORT, subprogram IMPORT;
    - description "Import via a template (SDI)";
    - it wasn't in this folder's list before.
  - **Sign-in:** the existing "SDI Estimate loader" connected app works for SOAP: 200 with it, 401 without. No user password is needed.
  - **AOWSIMPORT's own description:** GRP1 holds I_MODIMP (template), I_AOWSTA, I_EXEC (REAL13:03), I_RECORDSEP, I_FILE (the file, ending END), and returns O_STATUS and O_MESSA.
- **`sagex3/integration/x3_api/x3_soap.py`:**
  - `check` is read-only.
  - `import <file> --template ZSDIITM|YA004BOMP|ZSDIROU2`:
    - It's a dry run by default; `--apply --confirm <part>` sends it.
    - One part per file.
    - A product X3 has is never changed.
    - A BOM or route X3 has is changed only with `--update`, and the dry run lists each change first.
    - Before an update, X3's version is saved as a load file in `C:\ProgramData\SDI\x3_before_update`.
    - After the import it re-reads X3, and every import is logged to `x3_load_history.jsonl`.
- **First real update (one migrated part's BOM in We are SDI, a test of an estimator re-saving):**
  - The estimate had the same 8 components as X3, numbered the other way round, and two sheet-metal quantities with more decimals.
  - X3 reported errors (O_STATUS 0) and changed **4 of the 8 lines**. That BOM now holds three components twice and is missing three.
  - **Fix in the tool:** a BOM update now keeps X3's line number for every component X3 already has, so only quantities change. A new component goes on the next free line. A component X3 has that the estimate doesn't is reported, not removed.
  - **That BOM is to be put back by hand** (BOMs BOMP, 4 lines). Then a dry run against the saved "before" file with `--keep-numbers` should show no difference.
- **Publish wired in (x3_load.py, estimating_routes.py, est_x3_page.html):**
  - Where the endpoint has a pool (We are SDI), plan and load send the run's three load files through ZSDIITM, YA004BOMP and ZSDIROU2:
    - **product: only if new;**
    - **BOM / route:** created if new. If X3's is the same, it's left. If it's different, it shows **X3 HAS A DIFFERENT ONE** with the changes, and is updated only when **"update"** is ticked.
  - The page has an update tick on Publish and on the single load.
  - SDI Mig has no pool, so it keeps the earlier route (products by the API, BOM and route by hand).
  - Tested against a stand-in X3 (new → created; re-saved with a changed quantity → "differs" → updated → the same) and in the browser.
- **Deploy:**
  1. pull and robocopy;
  2. the installer with `--apply`;
  3. **restart SDIIntelligence** (estimating_routes.py changed).
- **Before live:**
  - a pool on the live endpoint, and AOWSIMPORT published there;
  - a dedicated API user instead of SDIJG;
  - sign-off;
  - the test-only guard in x3_load.py has to change.
- **Open:**
  - the first route import and update (check whether set-up and run times compare in the same unit);
  - test what X3 does with a line removed from an estimate (it's reported and not removed, by design);
  - Sage support's answer on GraphQL BOM creation is no longer needed for this.

### 29 Nov – System architecture behind a button (Live Orders and Estimate → X3)

James: "a system architecture behind a button on each of the estimating and live orders page… If they are overlapping and they need to be combined… that is fine… I assume the architecture is simple". Also: "We have a user guide which the user can ask questions of. We need the system architecture on there too".

- **One shared page, `sdi-intelligence-backend/system_architecture.html`.** The two tools share one design, so there is one page.
  - It's served at `/api/live-orders/architecture` and `/api/estimate-x3/architecture`.
  - It opens in a side panel from the **🏗 Architecture** button on both pages, and from a link inside each user guide.
- **Ask the guide reads it** on both pages: Claude's guide text (`guide_ask.with_architecture`) and the page's own guide search when Claude is off.
- **Contents:**
  - the one-line summary;
  - a diagram: people → the portal on SDI-APP01 → Sage X3, with reading and writing shown separately, plus Claude as optional;
  - the parts;
  - how each tool works;
  - safety;
  - environments;
  - "why it's kept simple and when we'd change it";
  - looking after it.
  - It holds no secrets, client IDs or customer names.
- **Decision: no more complex architecture is needed now.**
  - The reasons: one server, a few users, short jobs, and X3 holds the data. If the portal is down, nobody is stopped.
  - Revisit at go-live (same design pointed at live), for many people publishing at once (publishes already run one at a time), if it becomes business-critical (standby server and monitoring), or for a later X3 version with BOM and route create in its API.
- **Also:** the Estimate page's "update" ticks are laid out properly.
- **Deploy:** pull, robocopy, the installer `--apply` (it now copies `system_architecture.html`), then restart SDIIntelligence (route code changed).
- **29 Nov, later – "Words explained" added to the architecture page** (James: "explain what soap API, etc. all mean so that it's completely comprehended").
  - It explains, in plain English: API, GraphQL, SOAP, web service, AOWSIMPORT, SOAP pool (SDIEST), connection and token, import template, load file, environment (folder / endpoint), UAT, training site, portal, server, Windows service, Python, dry run, update, log, Regenerate / overnight refresh, system of record, BOM, route, work centre, product-site, works order, and Claude with its API key.
  - The technical words in the diagram link to their explanations.
  - Ask the guide answers from it too.
  - Deploy: pull, robocopy, installer `--apply`. **No restart needed**: it's a page only.
- **29 Nov, later – diagrams and command-line checks** (James: "we also need a diagram. visuals are important… Diagramise the flow of one estimate being saved… same for the live orders"; and "can we run from the command line the connection tests and that the boms, routes and products are loaded or were there already? … we don't have direct access").
  - **Two step-by-step diagrams on the architecture page.** Each is a sequence with numbered steps, colour-coded: reads X3 green, writes to X3 amber, files blue.
    - **One estimate saved:** Pre-check, files saved, Publish, X3 read, then product, BOM and route through their templates, then re-read, log, and IN SAGE X3.
    - **Live Orders:** 05:30 overnight read, Regenerate, read works orders, stock and orders, build the board, notes, workbook, the board, and a note typed.
    - They work in light and dark mode and scroll inside their box on a phone.
  - **`sagex3/integration/x3_api/x3_verify.py`** gives read-only checks from PowerShell, through the portal's own connections:
    - `connections`: the Live Orders read connection, the Estimate loader connection, and the import web service (pool and AOWSIMPORT);
    - `part <PART>`: what X3 holds now for the product, its product-sites, BOM lines and route operations;
    - `files <folder or .txt>`: an estimate's product, BOM and route files compared with X3, as IN X3 / THE SAME / DIFFERENT (with each difference) / NOT IN X3.
  - `x3_soap.py import` now gives a plain message when a load file isn't found, instead of a Python error.
- **29 Nov, later – checks run on the server (read-only):**
  - **`connections`: all OK** – Live Orders read connection, Estimate loader, import web service (pool SDIEST). The Live Orders line needs `X3_API_CONFIG = C:\ProgramData\SDI\x3_api.json` in a PowerShell window; fixed in the script.
  - **`part`:** the test part's product is in X3 (FGML, product-site S01A). Its route has 9 operations numbered 5…45, in minutes.
  - **`files`** (the 18 Nov estimate files): **ROUTE THE SAME as X3** (9 operations), which confirms route reading, numbering and units. **BOM** differs as expected.
  - **Decision (James): leave X3 as it is for now and concentrate on code.**
    - The one test part's BOM in We are SDI **stays as the first import left it**: UPCSTICKER001, PALLET1 and POWDER248 twice; PRINT12539-04-06, MAGNET21 and PACK8 missing.
    - It's **known test damage, to put right before UAT sign-off**: by hand, or delete lines 50/60/80 and run `--update`. X3's original is saved in `C:\ProgramData\SDI\x3_before_update`.
    - That part is not used for further BOM tests; new tests use a fresh test part.
    - **Still to prove with a real write:** creating a new product, BOM and route through Publish; adding lines on an update; a route update.

### 29 Nov – "Most orders red" in Live Orders: found and fixed

- **Cause.** X3's stock record names its part as the **product-site id `PART|SITE`**, e.g. `PACK8|S01A`. The stock record's product link is the product-site, and its part code can't be read there.
  - Live Orders compared `PACK8|S01A` with the BOM's and the orders' `PACK8`, so it found **0 stock for every component**. That made most works orders RED.
- **How it was found.** The new read-only check `x3_verify.py stock PACK8 SHEETMETAL11` on We are SDI showed both are in stock at S01A, status A (6.54 and 61.168 available), under ids `PACK8|S01A` and `SHEETMETAL11|S01A`.
- **Fix (`x3_source.py`).** For stock, the part is what's before the `|`, and the site after it fills in a missing stock site. `x3_verify.py stock` now reports "CAN match it (part code before the |)".
- **Deploy.** Pull and robocopy. Live Orders runs from `C:\SDI_X3\repo`, so there's **no installer and no restart**. Then a We are SDI **Regenerate**: the stock check line should now say most stock parts are on the order lines, and the red count should drop.
- **Result (We are SDI, Regenerate 29 Nov 14:30):**
  - **Stock check:** 658 parts in stock, **126 of them on the order lines** (it was 0). The warning has gone.
  - **Works orders (22 to make):** **10 red, 1 amber, 11 green**. It was 20 / 2 / 0.
  - **WO suggestions:** 7 (was 86).
  - **POs to raise now:** 1, with 15 parts to order (was 87 and 132).
  - The 10 left red still need checking one by one against a works order's material text. We are SDI has only 8 open PO lines, so many shortages may be real.

### 29 Nov – Daily Sales & Invoice Report (REP-26, Jira SCRUM-348): reverse-engineered, rebuilt for Sage X3, Access numbers kept

**James:** "We need to reverse engineer this s.sheet and create an equivalent in Sage X3… the invoice numbers and other numbers unique to key documents will get a new id in Sage X3, so we need to be able to save down the Access SupplyChain numbers which are the ones current on the s/sheet."

- **What the spreadsheet is** (`Daily Sales & Invoice Report Automated.xlsx`, Finance). Four Power Query tabs read SQL Server `SDILive`, read-only:
  - **OS Orders** ← `UDEF_AOI_OUTSTANDING_SALES_ORDERS_V2`. Sales Year/Month = the **customer date** (every row checked).
  - **Invoiced** ← `UDEF_SALES_HISTORY_VIEW_V2`, `[Period year]='C' AND [Year]=2026`. NET Value = **Adjusted Nett**.
  - **DNI** ← `UDEF_DNI`, Del Status `DNI`.
  - **POR_TBL** ← `POR_TBL`, order date after 1 Jan 2026, plus a Delivery Status.
  - The **Summary** adds these up by *Account Manager* label (`SUMIFS`, wildcards, no case), one row per report line:
    - Loaded = open orders for the month + invoiced in the month;
    - Invoiced; DNI;
    - Total = invoiced − rebates; AM gross = invoiced + rebates;
    - three months ahead and five headline figures.
  - Forecast comes from the SharePoint forecast workbook. **Rebates are typed in daily by Finance (finance only).**
  - Month end is a manual copy-and-paste-values into a history block.
- **Rebuilt as code:** `sagex3/reports/daily_sales/daily_sales.py` (README in the same folder).
  - **Proof: `prove` rebuilds the Summary from the workbook's own tabs and matches all 160 figures to the penny.** That covers the current month by line, the totals, cumulative outstanding, the months ahead and the headline.
  - It found the rules the formulas don't say out loud:
    - in the next calendar year Loaded is open orders only;
    - Sales Forecast FY leaves out non-sales income.
  - **Month end is automatic:** every run keeps that month's figures, so a closed month freezes itself.
  - **Private settings, never in git:** report lines, criteria, forecast, rebates, budget and history live in `C:\ProgramData\SDI\daily_sales.json`. `config` reads them from today's spreadsheet.
- **For Finance to confirm** (no figure changes today):
  - F5 takes off a typed **112** (looks like a slip; the report leaves it out until confirmed);
  - **2026 is typed into two queries** (must be edited every January; the rebuild takes the year as a setting);
  - some "TB Check" cells point at odd cells;
  - the forecast only refreshes with the SharePoint workbook open in Excel desktop.
- **The X3 equivalent:** our own report, as Live Orders. It reads X3 through the read-only connection and writes the same workbook, with the Access number beside X3's.
  - **OS Orders** (X3 sales order lines) and **POR_TBL** (X3 PO lines): built, from the data Live Orders already pulls.
  - **Invoiced** (invoice lines) and **DNI** (delivery lines): their X3 node names are to confirm with `x3_api.py schema invoice deliver` on the server. Field names are never guessed.
  - **Account Manager:** X3 has no such label. The Access save-down records each X3 customer's label through `migration.XREF_SAGE_BPC`; new X3 customers count as unassigned.
- **Access numbers kept – three parts:**
  1. **Save-down:** `daily_sales.py access --out <folder>` reads the four views (read-only, `daily_sales_access.sql`) and saves the report with every Access number: SO, invoice, customer PO, PO, WO and project. **Run now, and a final one on 31 Dec before the extract.**
  2. **Legacy-number register:** `sagex3/migration/scripts/legacy_numbers.py build --run <run> --x3 <pull>`, run **straight after the go-live load**.
     - Why it's needed: X3 numbers every migrated SO, PO and WO afresh (SOHNUM, POHNUM and MFGNUM are blank).
     - It pairs each Access document with X3's on what both hold:
       - sales orders: customer, order date, customer ref, lines and quantity;
       - purchase orders: supplier, date, lines and quantity (then without the date, for re-dated old POs);
       - works orders: product, quantity and start date (the MFG guide's *Access reference* tab).
     - Open items go in as loaded: Document = the Access order number, Source document = the Access invoice number.
     - Every pair says how it was made; anything unpaired is listed, never guessed.
     - `find <number>` looks up either number.
     - Tested on made-up data: identical twins pair in loading order, a re-dated PO pairs, a missing order is listed.
  3. **The X3 report** shows Access SO / PO / Inv No beside X3's numbers, from the register.
  - **Better, to ask Acuity (not assumed):** carry the Access number on each migrated document, e.g. the order header text `*71` (blank today) or a reference field. Q8 already asks this for WOs.
- **Cut-over point for Claire / Charlotte:**
  - The SO load carries *ordered less delivered*. So **anything delivered in Access but not invoiced by the cut-over has no delivery in X3 to invoice from**: invoice it in Access first, or list it and handle it by hand.
  - The DNI tab is that list. It ties to the "last invoicing time on 31 Dec" question already asked.
- **Next (server):**
  1. `daily_sales_view_definitions.sql` in SSMS (read-only) – the three views' own code (OS Value currency, Account Manager source, Adjusted Nett).
  2. `daily_sales.py prove` and `config` on the real spreadsheet.
  3. `daily_sales.py access` – the first save-down.
  4. `x3_api.py schema invoice deliver customer` – pin the X3 invoice and delivery nodes.
  5. `legacy_numbers.py build` against the Run 3 folder and a We are SDI pull – the first real register. **(9 Dec: Run 3 was the newest load when this was written, 29 Nov. The register is built from whichever run was actually LOADED into an environment - now Run 6, the 7 Dec set, once Acuity has loaded it - with that environment's own pull.)**
- **29 Nov, later – written up for Finance (James: "we need it documented and an e-mail… the s.sheet explained").**
  - **Document:** *Daily Sales & Invoice Report – how it works, and its Sage X3 rebuild* (a Claude Doc, private until James shares it). It covers:
    - the data tabs and a data-flow diagram;
    - every Summary column and headline;
    - the daily and month-end routine, today and rebuilt;
    - the five points for Finance;
    - the four open questions about the Access views;
    - the X3 version, the Access-number plan, the delivered-not-invoiced cut-over point, and next steps.
  - No customer names or figures are in it.
  - **Email to Finance drafted in the chat**, for James to send.
  - Deploy check: the 16:28 pull said "Already up to date" and robocopy copied 0 files. Confirm the server has `sagex3\reports\daily_sales\daily_sales.py` before running anything.

### 29 Nov, later – Daily Sales in the portal (REP-26, SCRUM-348)

**James:** "add another section here for Daily Sales and Invoice Report, together with the architecture and the user guide - how it works ... a functionality rich marriage with the s/sheet in the same way we did with estimating."

- **New portal section "Daily Sales"**, under Estimate → X3. Files:
  - page `sagex3/reports/daily_sales/daily_sales_page.html`;
  - endpoints `sdi-intelligence-backend/daily_sales_routes.py` (`/api/daily-sales`);
  - added to the portal by `add_live_orders_to_portal.py`.
- **The three steps, as Estimate → X3:**
  1. **Bring in the spreadsheet:**
     - drop today's workbook; the page checks the rebuild against it (**160 of 160 to the penny**, in about 4 seconds);
     - then **Build from this spreadsheet**, or **Take its forecast, rebates and budget** into the private settings.
  2. **Build** from Access (today; the save-down of the Access numbers), SDI Mig or We are SDI. The newest X3 pull per environment is found automatically.
  3. **Look through it:**
     - Summary, Months ahead, Past months (click a month for its lines);
     - OS Orders / Invoiced / DNI / POR_TBL, searched on the server (all 13,286 invoice lines; "CRN" finds 283);
     - **Access numbers** lookup (the register), and **⬇ Download workbook**.
  - Also: **Status** tiles (settings, Access connection, newest X3 pulls, register) and **Reports built** (every report kept).
- **User guide** (side panel, with Ask the guide) and **🏗 Architecture**. The shared architecture page now covers Daily Sales:
  - overview, parts, environments and safety;
  - a 10-step diagram, "Daily Sales, from the passcode to the report".
- **Finance only.** The portal has one shared key and no per-person sign-in, so every figure also needs the **Finance passcode**:
  - the server keeps only a salted PBKDF2 hash (`DAILY_SALES_PASS_HASH`);
  - `add_live_orders_to_portal.py --finance-passcode` reads it from the clipboard and then clears the clipboard;
  - five wrong tries lock the page for a minute;
  - reports and dropped-in spreadsheets stay on the server (`DS_RUNS`), not on a shared drive.
- **Access build in the portal** needs:
  - `SDI_SQL_CONN`, read-only; stored from the clipboard by `--sql-connection`;
  - pyodbc in the portal's Python.
  - Its Status tile says if either is missing.
- **Engine changes (`daily_sales.py`):**
  - `--json` on every command, and a JSON copy of each report beside its workbook;
  - `sheet` builds from a spreadsheet's own tabs; `status` gives counts only;
  - `x3 --env mig|uat` finds the newest pull itself;
  - the Summary is read on its own, so the check takes 4 s instead of about 60 s. The proof is unchanged: 160 of 160.
- `legacy_numbers.py find --json` for the page.
- **Tested here end to end:** a local server with the real endpoints, driving the page in a browser.
  - Passcode wrong and right; status; drop and check; build from the spreadsheet; every tab; search; lookup; Ask the guide; architecture.
  - Dark mode; a phone in light mode (no sideways scroll).
  - The headline's Sales Forecast FY is exactly 112 above the spreadsheet's (the typed 112 left out, as intended).
- **Deploy (server):**
  1. pull and robocopy;
  2. installer `--apply`;
  3. `--finance-passcode` (James copies the passcode first);
  4. optionally `--sql-connection`;
  5. restart SDIIntelligence (route code and `.env` changed);
  6. on the page: drop the spreadsheet, **Take its forecast, rebates and budget**, then **Build**.
- **29 Nov, later – the Finance passcode is now typed at a prompt.** James found the clipboard step confusing ("means nothing"). He also typed his first choice straight onto the command line, where PowerShell rejected it but kept it in its history.
  - `--finance-passcode` now asks for the passcode twice, hidden, as a Windows password box does. It refuses a mismatch or fewer than 8 characters, then stores only the hash.
  - The first passcode must not be used: it is in the server's PowerShell history.
  - `--sql-connection` still reads the clipboard, because connection strings are long.
- **29 Nov, later – the passcode prompt "hung".**
  - Cause: the window had no console to type into (PowerShell ISE: earlier output showed `NativeCommandError`), so the hidden prompt waited unseen.
  - Fix: `--finance-passcode` now opens a small password window (typed twice) where there is no console, and keeps the hidden prompt in an ordinary PowerShell window. Cancelling changes nothing.
  - The hash stored by the first, clipboard version holds whatever was on the clipboard at the time, probably the copied command. The new run overwrites it.
- **29 Nov, later – the passcode is now made up by the command and shown once.**
  - The hidden typed prompt also hung in James's PowerShell, so nothing is typed any more.
  - `--finance-passcode` makes up three words and two digits, prints them once, stores only the hash and replaces any earlier one.
  - James writes it down and gives it to Finance in person or by phone.

### 30 Nov – Dave's first Estimate → X3 publish: two problems found and fixed

**Dave's screenshot (30 Nov 11:31):** in Load into Sage X3, "Can't load yet: the product (ZSDIITM): the load file (..._ZSDIITM.txt) isn't in C:\ProgramData\SDI\Estimating\<run>". The BOM and the route said "nothing in the estimate for this".

1. **Loader bug: fixed (`x3_load.py`).**
   - Cause: `est_run.py` writes the load files in the run's `out\` folder, but the SOAP publish looked only at the top of the run folder. A saved folder (SageEstimates) keeps them at the top, which is why earlier tests from Saved estimates worked.
   - Effect: every publish straight after Pre-check would have stopped the same way.
   - Fix: `_run_file()` looks in the folder, then in its `out\`. Tested: all three files found.
2. **Dave's estimate read no materials and no labour, yet came back READY.**
   - His workbook is a longer layout (tabs Estimate, Labour, Material Price Break, Route Import; labour around rows 110–140). The converter reads the template's fixed rows (materials 11–58, labour 63–102), so it found nothing.
   - **Fixed for safety (`est_to_x3.py`):** nothing read from both blocks is now a **STOP** (NOT READY, with the reason). Either block empty alone is a WARN.
   - Tested: a blank-layout estimate gives NOT READY with 1 STOP. The sample gift-card estimate still reads 6 BOM lines and 9 operations.
   - **Still to do:** teach the converter Dave's layout. This needs his estimate file, from the run's `in\` folder on the server.
- **Deploy:** pull and robocopy. Estimating runs from `C:\SDI_X3\repo`, so there's no installer and no restart.
- **30 Nov, later – Dave's layout taught, and new products now get a standard cost** (James: Marc said "we would need to generate the product cost files also so that when we have a new product we have a cost associated").
  - **Compact estimate layout (`est_to_x3.py read_compact`).** Dave's sheet keeps the same blocks in different places, so the reader finds them by their headings:
    - customer / description / drawing in C3:C5, rev F5, unit cost F6;
    - materials under "Bill of Materials (Per Unit)": part code G, qty per unit J, scrap K, down to "Total Material Cost";
    - labour under "Operation": description C, dept F, qty per unit G, rate per hour H, set-up K, down to "Total Labour Cost".
    - The parent is the drawing number (C5). The workbook's **Route Import** tab is not used: it's a partial copy of the labour, with a stray row of "23"s.
    - **Result on Dave's estimate:** 52 operations, all departments mapped to X3 work centres, 1 material (PALLET1), and the cost file. With the real We are SDI product list it should be READY. The template sample is unchanged (6 BOM lines, 9 operations).
  - **Standard cost (YITC) for a NEW product.** The estimate's unit cost per unit goes in the migration's proven 12-column layout: site S01A, cost type 1, sequence 1, the year's dates, fiscal year 3 for 2026, MATCST = MATLEVCST = unit cost, calculation quantity 100.
    - Example line: `I;S01A;<part>;1;1;20260101;20260101;20261231;3;1193.0483;100;1193.0483`.
    - It is **not written for a product X3 already has**, whose cost stays as it is. No unit cost on a new product gives a WARN.
    - Publish order: product → BOM → route → **cost**. The cost is sent only when the product is created in the same publish.
    - X3's import answer is the result; there's no read-back, because no X3 API data for costs is confirmed.
  - **To confirm with Acuity:**
    - the X3 **import template code** for costs. It's a setting, `X3_COST_TEMPLATE`, default `YITC` (the migration's file name; the BOM file YA00408BOM loads through template YA004BOMP, so don't assume);
    - the fiscal-year number for 2027 (3 + years after 2026 is assumed);
    - whether MATCST should be the full unit cost (material + labour) as in the migration.
  - **Tested with X3's answers simulated:** a new product plans product, BOM, route and cost (4 imports). An existing product plans BOM and route, with its cost left as X3 has it.
- **30 Nov, evening – the cost file checked against the migration's template, and shown to Dave everywhere** (James: "are the boms and routes and products and product costs … fully represented in the solution for Dave to see? … does this need a fourth Sage import template?").
  - **Yes, a fourth import template.** X3 keeps a product's standard cost in its own record, not on the product, BOM or route. So a new part needs its own cost import, as the migration's cost load did.
  - **Checked against the migration's cost template** (the mapped YITC workbook James attached; not in git):
    - same 12 columns in the same order: Line indicator, Site S01A, Product, Cost type 1, Sequence 1, Date calculated, From, To, Fiscal year 3, MATCST, Calculation qty 100, MATLEVCST;
    - its Guide tab says MATCST = "Total cost of product, per unit" and MATLEVCST = "Same as Material Cost", which is what we write. That answers the earlier "full unit cost?" question;
    - still to confirm: the **template code** in X3 (Usage → Imports/exports → Import/export templates; default `YITC`, setting `X3_COST_TEMPLATE`) and the 2027 fiscal-year number.
  - **Now on show for Dave, for every estimate:**
    - the page's new **Cost file** tab: the line that goes into X3, or why there's none (part already in X3, or no unit cost);
    - the **Estimate → X3** tab: the right cells for each layout (template, compact, IMPORT), and a **Unit cost** row showing where it lands (Material cost, MATCST), instead of "not loaded";
    - the write-up workbook: a **Cost file** sheet, a Read me line, and the load order product → BOM → route → cost;
    - `run.json` keeps the cost line, so saved estimates reopen with it;
    - the user guide, README and architecture page say four files, not three.
  - **Tested (against a saved X3 product list):** Dave's compact estimate gives READY, 52 operations, 1 BOM line and the cost line £1,193.0483 per unit. The template sample (part already in X3) shows "No cost file", with its cost left as X3 has it. The page renders both with no script errors.
- **30 Nov – where things stand at the end of the day.**
  - **Estimate → X3 deployed on the server** at 12:21: pull, robocopy (6 files) and installer `--apply` (Estimate page and architecture page updated). The service restart was given to James; it loads the new page.
  - **Note to Dave drafted** (for James to send after the restart): his error is fixed and his layout is read; new parts get a cost file; please pre-check again, look through the four file tabs, and use a test part code if he publishes.
  - **Daily Sales (SCRUM-348):**
    - the Finance passcode is stored on the server (made up by the installer and shown once) and the service was restarted;
    - **not yet a replacement for the spreadsheet for Selina:** the page can check, and build from, a dropped-in spreadsheet today. Building from Access itself needs the read-only SQL connection;
    - the server's Python has no **pyodbc**: the install step was given to James. Then the ODBC driver list, then `--sql-connection`;
    - still open: whether the service account can read SDILive; the X3 invoice and delivery data nodes; Charlotte's OK before Selina tests (rebates are finance only).
- **30 Nov – Estimate → X3 write-up for Marc** (James: "a write up of the functionality, including a non-coverage of new base materials … and how much we cover sub assemblies (phantoms)"). A Claude Doc, private until James shares it. It doesn't mention the portal's direct publish (James: don't raise the API work with Marc).
  - **Covered:** the new part's product, its one-level BOM and route, and its standard cost (new part only). Base materials and sub-assemblies already in X3 become normal BOM lines (component type 1), as in the migration.
  - **Not covered:**
    - **new base materials:** the estimate STOPs ("not a product in X3"), and they're set up in X3 by hand first;
    - **new sub-assemblies:** they need their own estimate first (product, BOM, route, cost), then the parent's estimate lists the code;
    - **phantom marking:** the converter offers FGML or FGSL only, never PHANT, and BOM lines are always type 1.
  - A sub-assembly built into the part but not listed separately is flattened into the parent's BOM and route: one level, the effect of a phantom.
  - **Questions for Acuity:**
    - the cost template code and the 2027 fiscal year;
    - whether a new product needs a product-site record first;
    - whether a phantom is held by category PHANT or by component type;
    - whether new base materials should get product lines;
    - whether re-importing a BOM or route replaces or adds.
- **30 Nov, late – what the estimate's "Unit Cost" really is (found while answering James).** The formulas were read from LibreOffice copies of both sample estimates:

  | Layout | Unit Cost cell | Formula |
  |---|---|---|
  | Estimators' template | G6 = M105 | ((material M59 + labour M103) ÷ (1 − M107)) ÷ 0.92 |
  | Compact | F6 = L99 | (material L39 + labour L97) ÷ (1 − L101) |

  - The sell price adds the margin after that.
  - On the template, the unit cost has **two uplifts on top of material + labour**: a percentage allowance and ÷ 0.92. So it isn't a pure cost.
  - **Sample part (template):**

    | Cost | £ per unit |
    |---|---|
    | Material + labour | 29.83 |
    | Unit Cost cell | 33.02 (+10.7%) |
    | Access standard cost, as migrated (YITC) | 30.70 |

    Material + labour is the closer match to the migrated cost.
  - **Recommendation, for James to decide:** the cost file takes **material + labour per unit**, not the Unit Cost cell. On Dave's compact estimate the two are the same today (its allowance is 0).
  - Until he decides, the cost file still takes the Unit Cost cell. Hold the email to Marc, whose write-up says "unit cost".
  - **The STOP for a component not in X3 stays for now.** The BOM import fails without the component, and the STOP also catches mistyped codes.
    - A bought material needs a purchase unit, a supplier and a category. The estimate gives only a code, a quantity and a price (and, on the compact layout, a supplier name).
    - Possible later: a tick to "create as a new material", writing a RAWML product line and its cost from the estimate, with Purchasing completing it. This is question 4 to Marc.
- **30 Nov, 14:04 – Marc (Acuity) answered the write-up's five questions** (to James, cc Dave and Tim):
  1. **Cost template:** YITC is correct for a new product's standard cost. **2027 is fiscal year 4.** That's what the code already does (3 + years after 2026). Tested: a 2027 line gives fiscal year 4.
  2. **Product-site:** SDI has one site, so ZSDIITM creates the product-site with the new product. No separate load, and the load order stays product → BOM → route → cost.
  3. **Phantoms:** create the phantom with ZSDIITM, **category PHANT**. The parent's BOM line stays a normal component.
     - **Done:** the Estimate page's category list offers PHANT (page, `est_app.py`, and the check in `estimating_routes.py`).
     - How to use it: run the phantom's own estimate with PHANT, then list its code on the parent's estimate.
     - The phantom gets a cost line too, as the migration's 3,221 costed PHANT products did.
     - Tested: Dave's estimate as PHANT gives READY, with category PHANT on the product line and its cost line.
  4. **New base materials:** made by hand in X3 first, including their standard cost. The STOP stays; its message now says to set the material up in X3 with its standard cost, then pre-check again.
  5. **Existing BOM / route:** an import updates it. James: the **Also update Sage X3** box already covers this. Checked in `x3_load.py`: without the tick, a different BOM or route is "differs" and isn't sent.
  - **Still open (ours, not Acuity's):** whether the cost file takes material + labour or the estimate's Unit Cost cell (above).
  - **Deploy:** pull, robocopy, installer `--apply`, restart (`estimating_routes.py` changed).
- **30 Nov, 14:08 – Dave's first update test (DAVE1, We are SDI): the BOM went in, but the route was never sent.**
  - **What Dave did:**
    1. Made product DAVE1 by hand in X3.
    2. Loaded its BOM and route from the page.
    3. Added two components (POWDER10, MAGTAPE01) and a Dress operation to the estimate.
    4. Loaded again with "update X3 if it has a different BOM / route" ticked.
  - **What happened:**
    - The page said NOT LOADED: "the BOM (YA004BOMP): X3 reported a problem (status 0). Stopped here: nothing after it was sent."
    - But Dave says the BOM change did go into X3.
    - The message had no "line(s) don't match" part, so reading X3 back matched the estimate. X3 applied the BOM update but still answered O_STATUS 0.
    - Because the load stops at the first problem, the route (with the Dress operation) was never sent. That's the "can't amend the route" Dave saw.
  - **Fix (`x3_soap.apply`):** what X3 holds afterwards decides.
    - If reading X3 back matches the estimate, the step is done. It's marked `x3_warned`, and X3's own messages are shown as a warning. Then the load carries on to the route.
    - If X3 still differs, it's a stop, as before.
  - **The page now shows X3's own words** under any step X3 refused or warned about. Before, it showed only "status 0". The NOT LOADED line also gives X3's first message.
  - The wording "X3's previous version kept" became "X3's previous version saved on the server". It is a saved file; X3 itself may have changed.
  - **Tested with X3's answers simulated:**
    - status 0 with X3 now matching → done, with a warning;
    - status 0 with X3 still different → stop;
    - only X3-only lines left → done.
    - The page draws both cases, with no script errors.
  - **Next:** after the deploy, Dave loads DAVE1 again with the box ticked. The BOM now matches, so it's skipped; the route update is sent; the page shows what X3 says.
  - **Still to learn:** X3's message for status 0 on an update. It's in the run's `x3_load.json` and will now show on the page.
- **30 Nov, 14:16 – Marc (Teams): does Live Orders cover the persistent notes request** (Acuity's list, row 25: revision, comments, programme and tube-required notes kept against the works order each week)?
  - **James replied: yes.** Production's five notes columns are typed per works order (portal or spreadsheet), saved centrally with who and when, and carried forward at every refresh (`live_orders_notes.py`). The revision comes from the works order's product version in X3.
  - So the X3 works-order user fields (asked for on 16 Nov, gaps 5–6) aren't needed for this, unless SDI wants the notes in X3 too. Waiting on Marc. Jira: SCRUM-241.
- **30 Nov, 14:22 – deploy:** robocopy copied 4 files, and `--apply` copied `est_x3_page.html`. A restart is still needed; then Dave re-tests DAVE1.

### 30 Nov, afternoon – new inputs logged: Run 5 fixes, Customer Services feedback and questions, commercial invoice, prototype Live Orders, tracker page

**1. Ethan, Import Run 5 findings (sent 20 Nov 18:10; forwarded again today: "ensure as many of these have been completed as possible ready for our import runs this week").** Not actioned yet. To do before this week's runs:

| File | Finding | Fix |
|---|---|---|
| YA004BPC | Of 26 held-back address rows, only 8 erred | Add them back, fixed: Canadian postcodes without the space; Portuguese postcodes without the dash and with the county (col X) filled; the state field (SAT, col AH) emptied where it holds a city or country (UAE, Brazil). Ethan's fixed lines file and the held-address workbook were sent (customer data, not in git). |
| YA004BPCDL | Follows BPC | Held addresses back into the main file |
| YA004BPS | No issues | Replace the placeholder VAT / SIRET for the 11 French and Spanish suppliers when Finance provides them; retest |
| YA004BPSC | 2 bank formats wrong | BAL500 (French) and LKW500 (Austrian) bank account formats |
| ZSDIITM | No issues | **PHANT agreed with Marc:** for every PHANT product that is stocked, bought or sold, keep the PHANT record and add a copy with an **S suffix**, category **FGML** |
| ZSDIITMSUP | 197 rows failed (Ethan's .err file) | Use the new S codes where the product is a PHANT; most rows are CARRIAGE and other non-stock items, to check |
| YA004BOM | No issues | – |
| ZSDIROU2 | 1 error, message unclear | Investigate |
| YITC | No issues | Add a cost line for every new S product |

- **Next, Acuity:** copy We are SDI to production, reset the folder (RTZ), import the latest files, then add data as we go. More templates are coming from Ethan.
- **Regenerate every mapping template this week** from fresh extracts, with the data cleansing and these fixes.

**2. Selina, 17 Nov – tested Delivered not Invoiced (DNI) and Outstanding orders (OSOD):**
- **DNI (Delivery line list):**
  - remove the date filters;
  - add the sales order's customer PO;
  - Excel export doesn't work, because the Excel add-in isn't activated.
- **OSOD:**
  - remove the date filters;
  - does it show part-shipped lines?
  - add the customer PO;
  - show whether the part is Manufactured, Purchased or Ignored (design / installation lines), as Access does.
- No reply sent yet.

**3. Selina's Sage questions workbook: 54 questions** from Customer Services (Selina, Sue, Jenny, Debbie), 8 Oct onwards. 10 answered "Yes", 4 "No", 40 not answered. Areas:

| Area | Questions |
|---|---|
| Invoicing / credits | 14 |
| Stock | 11 |
| Sales orders | 8 |
| Picking and shipping | 8 |
| Project codes | 5 |
| Account managers | 2 |
| General system | 2 |
| Protos | 2 |
| Reporting | 1 |
| Data migration | 1 |

They're grouped as **Customer Services** in Jira and on the tracker page.

**4. Commercial invoice for several sales orders (new; Marc to Lee, 30 Nov 11:55):** one commercial invoice for several shipments, not one per shipment.
- It's a report that ties one or more sales orders / picks to a delivery note, e.g. 10 sales orders on one commercial invoice.
- The inputs follow the Access SupplyChain "Commercial invoice" report options: from pick note number, number of pallets, shipped by, raised by, EORI and Incoterms.
- James will send the Access commercial invoice layout. Lee and Simon were asked for the spreadsheet process.

**5. Live Orders (Marc, 30 Nov):**
- **Flag works orders / suggestions with no BOM or route:** already done. Red on WO Suggestions, and Checks lists works orders with no route or with a part missing.
- **New:** record the agreed action on each flag or suggestion in the portal, like Production's notes.
- **Prototype Live Orders** is a separate board to build. It needs the production / prototype split (REP-14, waiting on Simon's answer).

**6. Estimating, all levels of standard cost (SCRUM-210 / 242 / 244):**
- products and phantom sub-assemblies (via their own PHANT estimate) get a cost line;
- BOMs and routes carry no cost of their own in X3: X3 holds the cost per product;
- new base materials are set up by hand with their cost (Marc, 30 Nov).

**7. The tracker page (James):** a page under Estimate → X3 and Live Orders listing every Jira / reporting / Customer Services item, exportable to Excel for Marc to update and send back, with his changes shown before they're taken in.
- Built from Jira. The old register builder was lost with the scratchpad on 19 Nov, so Jira is the source.
- The two rebate items (REP-22, REP-23) stay in Jira and in SDI's view but are left out of Acuity's copy (finance only). They are **not** done: REP-22 is in progress, REP-23 to do.

**8. The report guides** (Debbie's 9 pages, Simon / Sam / Ewa's 25 pages, sent 16 Nov) are being checked against Live Orders and Estimate → X3, to update them.
- **30 Nov, late afternoon – Jira items and the Tracker page.**
  - **New Jira items:**

    | Key | Ref | What |
    |---|---|---|
    | SCRUM-362 | MIG-R5 | Run 5 fixes and regenerated templates |
    | SCRUM-363 | PM-01 | Tracker page |
    | SCRUM-364 | CS-11 | Customer Services' 54 questions |
    | SCRUM-365 | CS-12 | Selina's DNI / OSOD feedback |
    | SCRUM-366 | REP-27 | Commercial invoice for several sales orders / picks |
    | SCRUM-367 | LO-10 | Prototype Live Orders |
    | SCRUM-368 | LO-11 | Agreed action on no-BOM / no-route flags and suggestions |

    Comments went on SCRUM-210 (standard costs at every level) and SCRUM-233 (REP-14 drives LO-10).
  - **The Tracker page (portal menu: Tracker, under Daily Sales):**
    - **157 items:** 100 Jira items (SCRUM-341, estimating performance, left out), 54 Customer Services questions and 9 Run 5 rows (CS-11 and MIG-R5 are among the Jira items).
    - **Typing:** status, priority, owner, next action, answer and notes, with who and when.
    - **Export:** Acuity's copy leaves out REP-22 / REP-23 (finance only, not done); the SDI copy has everything.
    - **Import:** Acuity's edited copy, with every change listed (was / now) and ticked before it's taken in.
    - **Changes:** a list and an Excel download, for bringing Jira up to date.
  - **Files:**
    - `sagex3/tracker/` holds `build_tracker.py`, `tracker_items.json`, `tracker_page.html` and the README;
    - `sdi-intelligence-backend/tracker_routes.py`;
    - the installer adds the mount, menu, page, label and `.env` (TRACKER_ITEMS, TRACKER_RUNS).
  - **Customer names:** they're scrubbed from titles using a **private patterns file** (`--names`, kept in the scratchpad, not git). Without it the build STOPs, so a wiped scratchpad can't leak names. Re-create the file from the Jira titles if it's lost.
  - **Tested locally (FastAPI + browser):**
    - filters and tiles;
    - an edit with its history;
    - the Acuity export (no finance rows; yellow columns);
    - an edited copy imported: 3 changes and 1 new item taken in;
    - the changes list and download;
    - phone width with no sideways scroll; no script errors.
  - The installer was tested on a stand-in portal: it adds the Tracker, and a second run does nothing.
  - **Deploy:** pull, robocopy, installer `--apply`, restart.
- **30 Nov, evening – Run 5 fixes coded (MIG-R5, SCRUM-362; commit 5c01abe5).** Tested on made-up extracts and files in the scratchpad.

  | File | Done | Still needed |
  |---|---|---|
  | ZSDIITM | `rebuild/products.py`: every PHANT that is **stocked, bought (or has a supplier) or sold** keeps its record and gets an **S copy, FGML**. There's a "PHANT S copies" tab and `phant_s_codes.csv`. A code too long for an S goes on Check | – |
  | ZSDIITMSUP | `product_suppliers.py`: a PHANT's suppliers go on its S copy, which covers Run 5's 197 refused rows. The template (lost 19 Nov) is now written in code: ITMREF, BPSNUM, ITMREFBPS | – |
  | YITC | `costs.py`: the S copy costs the same as its PHANT. **`--cost-year`**: 2026 (FY 3) for test loads, 2027 (FY 4) for go-live (Acuity, 30 Nov). A 2026 cost ends on 31 Dec | Ethan: which year for the production load |
  | YA004BPC / BPCDL | `scripts/apply_run5_customer_fixes.py`: the 26 held addresses go back in; Ethan's tested lines replace theirs (incl. DRE100, UNI103); CA / PT postcode and AE / BR column-AH rules apply to every row; there's a log | Ethan: the PT county (his summary says fill it, his tested lines leave it blank) |
  | YA004BPS | `apply_supplier_ids.py` (18 Nov) loads real SIRETs and refuses mocks | Finance: the real VAT / SIRET |
  | YA004BPSC | – | BAL500 (FR) and LKW500 (AT) need their IBAN in X3's format, not the UK sort code + account the builder makes. Finance to supply; fix by hand or in the file |
  | ZSDIROU2 | – | Ethan: the 1 error's details |

  - **Test result (made-up data):**
    - 3 S copies: a stocked one, a bought one, and one that only had a supplier;
    - suppliers moved onto the S codes; the S cost lines copied their PHANT's;
    - a 2027 run gives 20270101–20271231, FY 4;
    - customers: 26 rows back in, grouped with their customer, plus the DRE100 / UNI103 fixes, and a Canadian postcode elsewhere caught by the rule.
  - **Open for Ethan / Marc:** should open stock, SO lines and PO lines on these PHANTs move to the S code too? `phant_s_codes.csv` is the map for the transactions step.
  - **To regenerate this week (James):**
    1. Run `rebuild/sql/extract_products.sql`, `extract_routes.sql` and `sql/product_suppliers_v4.sql` (read-only, Results To File).
    2. Upload them with the Run 5 files Ethan loaded (YA004BPC / BPCDL .txt, ZSDIITM, YITC, YA004BPS).
    3. Claude runs `run.py` and the customer fix, and returns the full set.
- **30 Nov, evening – Commercial Invoices screen built (REP-27, SCRUM-366; commit 719b8bb5).** James: "a new screen in SDI Intelligence next to Live Orders and Estimating … multi sales orders / picks … multi line individual pick note numbers and a range also … much better looking".
  - **Portal menu:** Commercial Invoices, under Estimate → X3.
  - **Pick notes** are typed one by one or as ranges (at most 500). The header follows the Access report's options and layout:
    - invoice no, collection date, raised by, pallets and pallet weight;
    - shipped by, Incoterms (DDP), EORI, materials, reason;
    - the three addresses and the customs statement.
  - **Lines** are editable where customs data is missing, and a line can be left off.
  - **Checks:** stop on more than one customer; warn on several delivery addresses, mixed currencies, missing commodity code / origin / weight / value, or no EORI.
  - **Output:** a print-ready invoice (A4 landscape, save as PDF) and an Excel copy, both kept under "Invoices made".
  - **Gross weight** = lines + pallets × pallet weight. The sample: 6,127 + 33 × 25 = 6,952 kg, as Access.
  - **Remembered per customer, in the private settings file (`C:\ProgramData\SDI\commercial_invoice.json`, not git):** the statement / bank lines (the sample's footer has SDI's bank details and a clearance agent per destination), EORI, shipped by, Incoterms, materials and reason.
  - **Data:** a demo source now. The Access source waits for `find_commercial_invoice_query.sql` (James, SSMS) and the read-only SQL connection (as Daily Sales). The X3 source comes after go-live.
  - **Tested locally (FastAPI + browser), on demo data:**
    - 5 pick notes (single numbers and a range) gave 9 lines on 5 sales orders;
    - edits and an unticked line were handled;
    - checks, preview, the print layout and the Excel worked;
    - the invoices-made list worked, and the customer's details came back on the next invoice;
    - phone width with no sideways scroll; no script errors.
  - **Deploy:** pull, robocopy, installer `--apply`, restart.
- **30 Nov, evening – the report guides checked against our tools, and updated (update 2).**
  - **Coverage, strict: no report is fully covered by our tools yet. 9 are partly covered, 12 are not.**
    - **Partly:**

      | Report | Partly covered by |
      |---|---|
      | Outstanding Orders / REP-07 | Live Orders → Order lookup: no dates, customer order ref, CSV. Still missing: Manufactured / Purchased / Ignored and a part-shipped marker |
      | SDI MRP / REP-18 | Red / amber / green, shortages and suggestions. No filter by who entered the order |
      | REP-01 | Late POs (late or due within 7 days) only |
      | REP-03 | Exploded BOMs for open works orders only |
      | REP-04 | A subset |
      | REP-08 | Our own sums, not X3 MRP |
      | REP-12 | The Daily Sales invoiced figures (Finance only) |
      | REP-14 | The Live Orders board, waiting on the split |

    - **Not:** DNI / REP-19 (Daily Sales' DNI tab is Finance-only and reads Access only), REP-02, 05, 06, 09, 10, 11, 13, 15, 16, 17, and the printouts.
  - **Guides (Word + PDF, not in git, sent to James):**
    - a "What's changed since 16 November" page;
    - cover and footer show Update 2, 30 November;
    - Ready-to-try changed to "Tested 17 Nov – changes asked for" on DNI / Outstanding Orders;
    - Live Orders (Order lookup, WO / PO Suggestions, Exploded BOMs, Late POs) added where it now helps;
    - the Excel add-in note, the 01/01/20 start date, and the customer PO / made-bought-ignore gaps added;
    - Simon's chapter 9 questions point at REP-27, LO-10, the Daily Sales report and Live Orders' made / on-time rules.
  - **Page breaks:** the empty page-break lines became "start on a new page" lines, so the added text can't leave a blank page. Each chapter starts on its own page. Debbie 10 pages, Simon 26.
  - **Jira tidy-ups found:** LO-08 is the ref on both SCRUM-334 and SCRUM-339. LO-09 (SCRUM-340) is still To Do, though Order lookup and Late POs went on the server on 26 Nov.
- **30 Nov, 17:30 – data action MIG-BR (SCRUM-369): the big supermarket account's address codes become store branch numbers** (Marc, Teams 16:16; James). Commit c8c54c0d.
  - **Today:** Access TES01 (X3 TES100–102) loads addresses numbered 001–1399.
  - **Wanted:** the branch number at the start of the address's Contact field in Access ("2526 … - 2526") becomes the address code (*ADD, column R), and the description (column S) becomes "<Store Name> - 2526". This account only.
  - **Built:**
    - `sql/branch_addresses.sql` (read-only; the Contact column is found by name, `@ACC` = TES01);
    - `scripts/renumber_branch_addresses.py`:
      - customer file: R and S, plus F–I when the default address is renumbered;
      - delivery-address file: the code and the delivery name;
      - an address with no branch number keeps its code;
      - a duplicate branch number, a kept code clashing with one, or a code over 5 characters stops the run, with the list.
    - YA004SOHPJ has no address code, so it isn't touched.
    - Tested on made-up data: 3 renumbered, 1 kept, and a duplicate stopped.
  - **To confirm with Ethan:** the address code length (5 assumed), and that Run 5's 001–1399 addresses go with the reset to zero (RTZ) before the production load.
  - **Regeneration (Tue / Wed):** James runs `branch_addresses.sql` with the other extracts. The renumbering runs after the Run 5 customer fixes.
- **30 Nov – Reports on the portal (James: "the reports also need to be on the SDI Intelligence portal as an integrated set of issues / requirements … in the same list as estimating and live orders").**
  - A **Reports** menu entry opens the Tracker's new **Reports** view: 21 reports, each with who uses it, its Sage X3 home and the guide's status, what our tools give, coverage (1 covered, 9 partly, 11 not) and what's still missing, plus the item's status, next action and Jira link. A report can be updated in place.
  - The coverage comes from `sagex3/tracker/report_coverage.json`, which the builder merges into the REP rows. The Excel export for Acuity adds "Our tools cover it?" and "Still missing".
  - **Deploy:** pull, robocopy, installer `--apply`, restart.
- **30 Nov, 17:36 – deployed:** installer `--apply` (tracker_routes.py, tracker_page.html, the Reports menu entry) and restart. On the portal now: Live Orders, Estimate → X3, Commercial Invoices, Daily Sales, Reports, Tracker.
- **30 Nov, 17:45 – Production's feedback on Live Orders (LO-12, SCRUM-370; commit cfc66fa4).**
  - **Rachael, WO Suggestions:**
    - **done:** an SO loaded column (the order's date in X3); "Suggested start" is now **"Live order date"** (page and workbook); a **Drawing** column on the page;
    - **fixed:** the dashboard's single "no BOM / no route" tile counted works orders only, so it read 0 while the suggestions had red lines. There are now two tiles, one for works orders and one for suggestions;
    - **built 21:30 (below):** comments on suggestions (LO-11, SCRUM-368);
    - **to check:** initials of who loaded the order. The X3 "created by" field isn't pulled; check its name in X3's schema on the server before adding it, because an unknown field name would break the pull;
    - **to ask:** what "OS" in Shops means (outsourced / subcontract operations?).
  - **Dave:**
    - show the drawing revision on WO Suggestions;
    - **red when the Sage revision ≠ the revision of the drawing in the production folder**, on WO Suggestions and the Live Orders tab. Needs the folder's path and how the revision shows in the file name.
    - A suggestion has no works order, so its revision is the product's current version, which still needs pulling.
  - Tracker rebuilt: 159 items.
- **30 Nov, 18:35 – the installer ran on James's PC, not the server.**
  - It was run in the PC window (prompt `C:\ClaudeVision`), so it updated the PC's own copy of the portal: Live Orders, Estimate, Commercial Invoices, Reports, Tracker. Backups: `*.bak-20261130-183530`.
  - The server was not touched. The server step (apply + restart) was given again.
  - An undo for the PC is to follow, once `git -C C:\ClaudeVision status --short` is seen.
  - **Lesson:** `--apply` and `Restart-Service` belong in the **server** window (prompt `C:\SDI_X3\repo\...`); `pull` and `robocopy` in the PC window. Say which window with every command.
- **30 Nov, ~20:00 – the server has the new Live Orders page.**
  - Checked from the PC (read-only) with `Select-String` on `\\10.0.0.5\c$\ClaudeVision\sdi-intelligence-backend\live_orders_dashboard.html`: it holds "Live order date".
  - No restart is needed: the page is read from disk on every request, and app.py and the routes haven't changed since the 17:36 restart.
  - Next: Ctrl + F5, then Regenerate (it builds the SO loaded / Drawing data).
- **30 Nov, 21:30 – comments on WO Suggestions built (LO-11, SCRUM-368; commit a69a9640).** Rachael: a way to mark suggestions that shouldn't be raised.
  - A **✎ Comments** column on the WO Suggestions tab. Click the cell, type, press Enter.
  - It works like the works orders' notes:
    - shared with everyone, and keeps who and when;
    - kept by the portal in `notes.json` under `SUG|<sales order>|<part>`, so it stays with the line after each Regenerate;
    - written to a new **Comments** column on the workbook's WO Suggestions sheet.
  - Typed in the portal only. A comment typed in the workbook isn't read back.
  - Tested locally: a comment typed in the browser survives a reload and a Regenerate, and reaches the workbook.
- **30 Nov, 21:35 – the Tracker exports, made presentable (PM-01, SCRUM-363).** James: "make the issues tracker exportable to an html page and a pretty and super professional s/sheet".
  - On the Tracker page: choose **who the copy is for** (Acuity, or the SDI copy with every item), then **⬇ Excel** or **⬇ Web page (HTML)**.
  - **Excel**, four sheets:
    - **Summary:** headline tiles, progress by area, report coverage, how to use the copy;
    - **Tracker:** the sheet Acuity types in, with yellow editable columns, colours by status / priority / coverage, Status and Priority drop-downs, Jira links, and print set-up (A3 landscape);
    - **Reports;**
    - **Read me**, with a colour key.
  - The Tracker sheet keeps its header in row 1, so **Import** works as before. Tested: an edited copy brings back its status change, answer and new row.
  - **Web page:** one read-only file that opens in any browser, with no internet needed. It has the headline figures, progress by area, the reports, and every item by area, with search, area and status filters and "hide done". It prints on A4 landscape.
  - Finance-only items stay out of both Acuity copies (tested).
  - New file `sdi-intelligence-backend/tracker_export.py`; the installer now copies it.
- **Deploy for both** (PC window: pull, robocopy; server window: `--apply`, then restart, because `live_orders_routes.py` and `tracker_routes.py` changed).

### 1 Dec – where things stand, and the full regeneration for this week's runs

- **Rachael's seven WO Suggestions points (LO-12, SCRUM-370):**

  | Her point | State |
  |---|---|
  | Date the order was loaded | Done: **SO loaded** column |
  | Initials of who loaded it | **Built 1 Dec (commit ba386656): "Loaded by"** on the page, "SO Loaded By" in the workbook. X3's creation user is tried as an optional field (its GraphQL name isn't confirmed; each likely spelling is tried once, and one X3 doesn't know is left out). If the column stays blank after a Regenerate, the field name needs finding on the server |
  | "Suggested start" → "Live order date" | Done |
  | Drawing number | Done |
  | Comments ("don't raise") | Built 30 Nov (LO-11) |
  | OS symbol in Shops | **Question for Rachael:** what OS marks in the Access report (work sent to a subcontractor?). Sage X3's work-centre list has no outsourced centre, so there's nothing to show yet |
  | Dashboard said no lines without BOM / route | Fixed: two tiles |

  - Comments and Loaded by need the deploy (pull, robocopy, `--apply`, restart), then a Regenerate.
- **Tracker:**
  - SCRUM-335 (load an estimate into X3 from the portal) and SCRUM-339 (raising POs from the tool) are now **SDI only**. Like the finance items, they're left out of Acuity's copies, because the portal's direct loading isn't raised with Acuity (James).
  - New item **SCRUM-372 MIG-B2B** (Ethan, 1 Dec), the back-to-back flag on products:
    - the flag itself, a default PO price (price list) and the preferred supplier (ITMBPS);
    - Customer Services may need to provide the list;
    - plan: a read-only candidate list from Access for Selina to confirm.
  - 160 items.
  - The email to Simon, Lee, Rachael, Dave, Tim and Selina (cc Marc) is drafted. Send it after the deploy, with the Acuity Excel and web page exported from the live portal.
- **Commercial Invoices (REP-27) and Daily Sales (REP-26)** both wait on the same thing: the **read-only SQL connection** on the server.
  - The steps:
    1. pyodbc in the server's Python;
    2. its ODBC driver list;
    3. `--sql-connection` from the clipboard (Trusted_Connection, ApplicationIntent=ReadOnly).
  - The service account also needs read access to SDILive.
  - Commercial Invoices also needs the Access report's query (`find_commercial_invoice_query.sql`, James in SSMS).
- **Full regeneration for this week's runs** (Ethan's chaser, 1 Dec):
  - **James, in SSMS on SDILive, in this order** (Results To File, tab-delimited, whole output):
    1. `sql/add_new_accounts_to_xref.sql` and `sql/views_v2.sql`. These change only SDI's own `migration` tables and views.
    2. `rebuild/sql/extract_accounts.sql`;
    3. `rebuild/sql/extract_products.sql`;
    4. `sql/product_suppliers_v4.sql`;
    5. `rebuild/sql/extract_routes.sql`;
    6. `rebuild/sql/extract_transactions.sql` (after step 1 has committed);
    7. `sql/branch_addresses.sql`.
  - **Upload them with the Run 5 files that were loaded:** YA004BPC, YA004BPCDL, YA004BPS, YA004BPSC, ZSDIITM and YITC. Also say the big supermarket account's X3 code(s).
  - **Claude then runs:**
    - `rebuild/run.py` (products with the PHANT S copies, BOMs, routes, costs, product-suppliers);
    - `scripts/run_transactions.py`;
    - `scripts/apply_run5_customer_fixes.py`;
    - `scripts/renumber_branch_addresses.py`.
  - Each of Run 5's 197 refused product-supplier rows will be checked against the new product file:
    - a PHANT's rows go to its S code;
    - CARRIAGE (155 rows), CLOTHING, SUBMETAL and the others will be looked at one by one (not a product in the file, or a category that takes no supplier).
  - **Still needed from others:**
    - Finance: the FR / ES VAT and SIRET, and the BAL500 / LKW500 IBANs.
    - Ethan:
      - the ZSDIROU2 error's details;
      - the PT county;
      - the cost year for production;
      - whether PHANT transactions move to the S codes;
      - the back-to-back field and templates.
- **1 Dec, late morning – the read-only Access connection, step 1 done.**
  - pyodbc 5.3.0 is installed in the server's Python 3.10 (pip upgraded to 26.3).
  - ODBC drivers: "SQL Server" and **"ODBC Driver 17 for SQL Server"**.
  - The portal service (SDIIntelligence, run by nssm) runs as **LocalSystem**. A Windows-login connection from it reaches SQL Server as the server's machine account (`SDI\<server name>$`).
  - Next:
    1. Confirm the server name.
    2. IT gives that account **read-only** access to SDILive (db_datareader). This changes SQL Server security, not data: IT / James decide.
    3. Store the connection with `--sql-connection` and restart.
  - Lesson: `& "..."` is PowerShell only. In Command Prompt, drop the `&`.
- **1 Dec – Rachael's email:**
  - It now says where each change is (tab, column) and comes with two screenshots made from sample data: the WO Suggestions columns numbered 1–5, and the two Overview tiles.
  - Send it after the deploy and a Regenerate.
- **Regeneration:** James runs the SSMS extracts after month end (2 Dec, or later today). The checklist is above and on SCRUM-362.
- **1 Dec, 11:35 – customers and their account managers (data action MIG-AM, SCRUM-373).** James: "a list from Access Supply Chain of Customers and how they are attached to Account Managers. We will need to map these to Sage X3."
  - `sql/customer_account_managers.sql` (read-only) lists both places Access ties a customer to an account manager:
    - the CRM account view (`AA_CRM_ACCOUNT_VIEW`);
    - the "Account Manager" label the sales views give each customer, which is the one the Daily Sales report adds up by.
    - It also lists the Access → X3 cross-reference. Each part runs on its own, so one surprise can't stop the rest.
  - `scripts/build_account_manager_map.py` makes `Account_manager_mapping.xlsx`:
    - Account managers: one row per label, with yellow X3 sales rep columns;
    - Customers: the X3 code, CRM manager, sales label, recent trade and the X3 rep looked up from the label, with an override;
    - Checks;
    - Read me.
  - Tested on made-up data. The output holds customer names, so it stays out of git.
  - Next: James runs the SQL; then the rep for each account manager is filled in; ask Acuity for the X3 sales rep codes and the customer field.
- **1 Dec – Rachael's guide page:** `sagex3/user_guides/Live_Orders_WO_Suggestions_whats_new.html`.
  - It covers every point, where to find it, and six screenshots (sample data) built into the file. It opens in any browser, works as an email attachment, and fits a phone.
  - Made by `make_live_orders_whats_new.py`.
- **1 Dec – SQL connection:** the server is **SDI-APP01**, so the portal's SQL Server login would be `SDI\SDI-APP01$` (LocalSystem). pyodbc is confirmed on the server (its ODBC driver list printed there).
- **1 Dec, 11:50 – first run of `customer_account_managers.sql`:**
  - **Read:** labels and the cross-reference (518 label rows, 335 cross-reference rows).
  - **Not read:** the CRM part stopped on "Target string size is too small to represent the XML instance". The view has an XML column.
  - **Fixed in the SQL:** XML, binary and image columns are left out, and text is cut to 400 characters after converting. The label rows now carry the customer's name too.
  - **Mapping workbook, first cut** (to James, not git):
    - 457 Access customers, 335 with an X3 code, 312 trading in the last 24 months;
    - **18 account-manager labels**, once capitals and mixed case are merged;
    - 20 checks: 14 customers trading with no X3 code, and 6 trading with no account manager.
  - **The labels are "<key account> - <person>".** So each one maps to two things in X3:
    - the **person**, who becomes the X3 sales rep. There are about 7 people, plus "unassigned".
    - the **key account / report line**, which the Daily Sales report adds up by. In X3 this is likely a customer statistical group; to agree with Acuity.
  - The builder now splits each label into these two (suggested columns), and takes the CRM's SalesAnalysisName and AssignedToName.
  - **Next:**
    - James re-runs the fixed SQL (pull first) for the CRM view and customer names.
    - SDI fills in the X3 sales rep for each label.
    - Acuity: the sales rep codes and the field for the report line.
- **1 Dec, 12:30 – Commercial Invoices (REP-27): Lee's guide, and where it stands.**
  - **Ready to test now with Demo lines:**
    - the screen has been on the portal since 30 Nov;
    - it switches to Demo itself while Access isn't connected;
    - every step works: pick notes and ranges, shipment details, checks, preview / PDF, make, invoices made, Excel.
  - **Not yet on real pick notes.** It waits on:
    1. the Access report's query (`find_commercial_invoice_query.sql`, James in SSMS);
    2. the read-only SQL connection (IT's read access for `SDI\SDI-APP01$`, then `--sql-connection`).
  - **From the Access sample (21 Sep):** one pick note already holds several sales orders (its pick note had two). So the screen's job is **several pick notes on one invoice**. Invoice no = the pick note; gross = net + pallets × 25 kg; one line per pick line; CPC 10 00 001; Regime 40 statement at the foot.
  - **Pick rules still to confirm with Lee** (they're in his guide):
    - several pick notes per invoice, and the most;
    - the quantity is the picked quantity, also on part picks;
    - the same part on two picks: one line or two;
    - the invoice number with several picks, and after go-live (X3 delivery numbers differ);
    - where the weights come from, and whether a pallet is always 25 kg;
    - commodity / CPC / origin on every part;
    - the value, and what goes on free-of-charge items;
    - whether the statement goes by customer or by destination;
    - one customer per invoice, and several delivery addresses.
  - **Guide:** `sagex3/user_guides/Commercial_Invoices_how_to.html`, made by `make_commercial_invoice_guide.py`. It has 6 screenshots of a test copy with Demo lines (made-up customer, parts and prices), dates in UK format, and fits a phone.
- **1 Dec, 13:00 – Access's commercial invoice query found** (`find_commercial_invoice_query.sql` output).
  - The report reads **`dbo.UDEF_COMMERCIAL_INVOICE`** (changed May 2025). That's the open SO lines (ordered > invoiced, not type SBAR), with:
    - the customer PO, part and description;
    - **commodity code** (PMA_COMMODITY_CODE) and **country of origin** (PMA_ANAL_FIELD5);
    - **weight per** (PMA_WEIGHT) and **price** (COR_PRICE_PER);
    - the customer's VAT no;
    - **Metal / Joinery / Acrylic** (PMA_ANAL_FIELD1-3), which give "Materials used".
  - **The pick note and its quantity are not in the view.** The report joins them itself. Candidates:
    - COR_TBL.COR_PCK_PICK_NO with COR_QTY_PICKED / COR_THIS_DVY_QTY;
    - or SO_PICKNOTE (SPCK_NUMBER, SPCK_QTY_DESPATCHED).
  - `sagex3/reports/commercial_invoice/check_pick_fields.sql` (read-only) settles which, using the 21 Sep sample's pick note (Del Qty 200 / 80 / 20 / 40 / 21). It also shows the CORDEL delivery record, the delivery notes, and how complete the customs data is (counts).
  - **So Lee's questions drop from 9 to 5.** Weights, commodity / origin, value, CPC and materials come from Access's own template. The 5 left are about the new part, several pick notes on one invoice:
    - how many picks go on one invoice, and what ties them;
    - the same part on two picks;
    - the invoice number (now, and after go-live);
    - whether the statement goes by customer or by destination;
    - one customer, and several delivery addresses.
  - The guide is updated with a "Where the details come from" section.
  - **Planned with the Access query:** "Materials used" filled from the parts' flags, as Access does.
- **1 Dec, 13:40 – James's answers, and Access's report options** (screenshots of "Report Options – Commercial invoice").
  - Access takes **six options only**:
    - from pick note number (one, "Equal to", no range);
    - no of pallets, shipped by (e.g. a carrier for one customer), raised by, EORI, Incoterms (DDP).
  - **Not typed in Access:**
    - **Materials used** is worked out from the parts' Metal / Joinery / Acrylic flags, as the view shows.
    - "Reason for sale" (Point of Sale Goods) and the footer are fixed on the report.
  - **Answers:**
    - Lee chooses which pick notes go on an invoice, with no rule to build;
    - each pick note is independent, with its own sales order, so the **lines stay per pick note**.
  - **Changed (commercial_invoice.py and the page):**
    - "Materials used" fills itself from the lines' parts (METAL, JOINERY, ACRYLIC), and is no longer remembered per customer;
    - Demo lines carry a material, so it shows when testing.
    - Tested: Find fills it, and it reaches the invoice.
  - **Lee's questions now 3:**
    - the invoice number with several picks, and after go-live;
    - whether the footer is the same on every invoice or changes by customer / destination;
    - one customer per invoice, and several delivery addresses.
  - Guide rebuilt. **Deploy before Lee tests:** pull and robocopy (commercial_invoice.py); `--apply` (the page); restart (the module is loaded at start).
- **1 Dec, ~14:00 – deployed and checked:**
  - `--apply` on the server (hostname **SDI-App01**) copied the Live Orders page, the Tracker files and the Commercial Invoices page; restarted.
  - `check_pick_fields.sql` "didn't bring back a lot" (the file isn't uploaded yet). The likely cause: the sample's pick note isn't on the SO line's COR_PCK_PICK_NO.
  - `find_pick_number.sql` (read-only) searches every pick / despatch / delivery-note column of every table for 40015356. It returns counts only.
- **1 Dec, ~14:20 – `check_pick_fields.sql` results (James):**
  - **Pick notes are in `SO_PICKNOTE`:** 38,403 rows, SPCK_NUMBER 40000000–40016249, the last one created today. One row = one sales-order line (SPCK_COR_UNIQUE → COR_TBL.COR_UNIQUE), with SPCK_QTY / QTY_CONFIRMED / QTY_DESPATCHED, a status, and nett / gross weight.
  - **COR_TBL.COR_PCK_PICK_NO doesn't hold them:** that part came back empty.
  - **Pick note 40015356 = one line** (qty 200, despatched 200, status 4, 5,000 kg). The sample invoice numbered 40015356 has **5 lines on 2 orders**, so Access's "From pick note number" also takes the following pick notes. The rule is to be confirmed.
  - SO_DESPATCH (pallets, weight, carrier) has 15,504 rows and is still used. This pick isn't linked to one (SDSP_UNIQUE 0).
  - **Customs data on the 2,201 open lines:**
    - no commodity code on 1,852;
    - no origin on 2,008;
    - no weight on 1,824;
    - no price on 417;
    - no material flag on 1,534.
    Most of these are likely home orders that need no commercial invoice, but the screen's amber boxes will show the gaps on export lines.
  - The deliveries part failed on a collation conflict; fixed with COLLATE DATABASE_DEFAULT.
  - **Next:** `check_pick_rule.sql` (read-only) lists pick notes 40015350–40015375 with their SO line, part and customer, the pick statuses, lines per pick number, despatch records, prices, and the CORDEL / CUS_TBL records. Then `commercial_invoice_access.sql` gets written. `find_pick_number.sql` isn't needed now.
- **1 Dec, ~14:45 – `check_pick_rule.sql` results (the data stays out of git):**
  - **A pick note = one sales order, one or more of its lines.** 9,297 numbers have 1 line; the largest has 48. Statuses: 4 = 38,066, 3 = 323, 2 = 2, 1 = 12.
  - **The quantity:** SPCK_QTY = CONFIRMED = DESPATCHED on despatched (status 4) picks.
  - **The price is `COR_FOREIGN_PRICE` in `COR_CURRENCY`** ("£" or "EUR"): EUR 125 on the sample. `COR_PRICE_PER` is the GBP equivalent (108.04), though `UDEF_COMMERCIAL_INVOICE` labels it "Price Per".
  - **Weight:** SPCK_NETT_WEIGHT = part weight × qty (200 × 25 = 5,000), and is 0 where the part has no weight. One free-of-charge line was seen (customer PO "FOC", price 0). CARRIAGE appears as an order line on some picks.
  - **COR_OUR_NUMBER** is zero-padded ("0000010015186"); the invoice prints 10015186.
  - **CORDEL** (the order's delivery record) gives the sample's delivery address. **CUS_TBL** gives the invoice address, plus a default Incoterms (DDP), the VAT number and the **account manager label** (useful for MIG-AM).
  - **The "From pick note number" rule is NOT "the next pick notes":**
    - 40015357–40015362 belong to another account;
    - the sample's other four lines (SO 10015632) aren't in 40015350–40015375.
    - Likely rule: every line of the same customer that's picked and not yet invoiced.
  - **Next:** `check_pick_rule2.sql` (read-only):
    - the CORDEL / CUS_TBL column names;
    - the picks of SO 10015632;
    - the customer's picks a week either side of the sample;
    - the price-per values in use.
    Then `commercial_invoice_access.sql` gets written.
- **1 Dec, ~15:30 – Commercial Invoices reads real pick notes (once connected); `check_pick_rule2.sql` results:**
  - **Rule confirmed.** The sample invoice "40015356" = pick note 40015356 (17 Sep) + pick note 40015386 (21 Sep, the 4 lines of SO 10015632, 80 / 40 / 20 / 21). It doesn't include the customer's 11 Sep pick 40015315, which was already invoiced. So Access gathers the customer's **picked, not-yet-invoiced** lines from one pick note.
  - Every picked line is priced per 1 (COR_FORN_PRI_PER = 1 on 37,859 lines).
  - The CORDEL fields are NAME / ADD1–4 / POSTCODE / COUNTRY. The CUS_TBL fields are CUS_INV_NAME / ADD_1–4 / POSTCODE / COUNTRY, CUS_VAT_NUMBER, CUS_DEL_TERMS (= DDP), and **CUS_ANAL_1 = the account manager label** (for MIG-AM).
  - **Built:**
    - `commercial_invoice_access.sql` (the lines);
    - `commercial_invoice_open_picks.sql` (the customer's other open pick notes, last 90 days);
    - `commercial_invoice.py` (address building, currency names "£" → GBP, materials from the flags, the customer's Incoterms);
    - the screen: the "other pick notes" box with Add all / add one, and **carriage unticked by default** (James), with a note.
  - **Tested:**
    - with a stand-in database driver: quantities, EUR prices, weights, materials, addresses, the parameter counts, and 5,000 + 560 kg + 33 × 25 kg = 6,385 kg;
    - in the browser on Demo: carriage unticked, the box offered and added, and no suggestions left once all are added.
    - Caught and fixed: a "?" and the PICKS marker in the SQL comments were counted as parameters.
  - **Lee's guide** has a 4th question (carriage) and new screenshots.
  - **Live on real pick notes once:** IT grants read access to `SDI\SDI-APP01$`, then `--sql-connection` and a restart.
  - **Deploy now:** pull, robocopy, `--apply`, restart.
- **1 Dec, 13:25 – Commercial Invoices deployed** (pull; `--apply` copied commercial_invoice_routes.py and the page; restart). The module and SQL files come with the robocopy. Check: in Demo, a CARRIAGE line starts unticked and the "other pick notes" box shows. The full cover email to Lee is drafted, with the guide attached.
- **1 Dec, 13:40 – direction corrected (James): "this, like all other solutions, is NOT anything to do with Access SupplyChain. We merely have to understand what happens with Access today and replicate it into Sage X3, like estimating and Live Orders."**
  - **Commercial Invoices now reads Sage X3** (read-only, as Live Orders), or Demo. The Access source code is removed. The Access queries moved to `sagex3/reports/commercial_invoice/access_reference/`, with a README of the findings, as the record of today's rules.
  - **The IT request for SQL Server read access (`SDI\SDI-APP01$`) isn't needed for this. Hold it.** Daily Sales also rebuilds the report for Sage X3. Its Access build was there to prove the logic against Finance's spreadsheet.
  - **What X3 needs for commercial invoices** (Jira **SCRUM-374, MIG-CI**):
    - ZSDIITM already carries weight (WEU / ITMWEI from Access);
    - it has **no commodity code or country of origin**;
    - YA004BPC has no **Incoterms or EORI**.
    - Ethan to give the X3 fields; SDI adds them from Access's part and customer records at the regeneration.
  - **Next for the screen:**
    - find X3's pick-ticket / delivery data names (`x3_api.py schema delivery pick shipment` on the server, read-only);
    - then build the X3 source, with the same rules (several pick notes; the customer's picked, not-invoiced ones offered; order-currency price; materials from the product).
  - Lee's guide (HTML + PDF) and cover email are reworded for X3, with new screenshots. 162 tracker items.
- **1 Dec, 13:50 – deployed, and the test scope confirmed (James):** "he will continue to use Access Supply Chain as is until the end of the year. This is a test only against We are SDI, which is exactly what we do with Estimating and Live Orders."
  - **Checked in the code: Live Orders and Estimate → X3 have no link into Access.**
    - Live Orders (portal): `run_x3.py --pull api` reads Sage X3 only, SDI Mig or We are SDI (the switch at the top of the page).
    - Estimate → X3: reads the estimators' spreadsheets (K:\SageEstimates) and loads into the Sage X3 test systems. The estimate sheet still names Access departments, so a fixed list from the migration (`work_centres.csv`) gives the X3 work centre, and part codes are put into X3's format. Nothing connects to Access.
    - Left over, not in the portal: the first Live Orders tool (`production/live_orders/live_orders_app.py`, "Refresh from Access") and the Access proof build of Daily Sales (being rebuilt on X3).
  - **Commercial Invoices will be tested on We are SDI**, as Live Orders and Estimate are. Lee keeps making commercial invoices in Access until year end. The guide says so ("Nothing changes for you yet"), rebuilt HTML + PDF.
  - **Schema search failed:** "No settings yet". The X3 settings are in `C:\ProgramData\SDI\x3_api.json` (the portal's, via `X3_API_CONFIG` in its `.env`), not in the administrator's own folder. In the PowerShell window, set `$env:X3_API_CONFIG = "C:\ProgramData\SDI\x3_api.json"` first (that window only), then run the schema search. The settings file is not copied or shown.
- **1 Dec, 14:10 – Lee's email sent (with the guide, HTML + PDF).** James: "this guy is logistics" – Lee shouldn't be typing customs details.
  - Materials: found from the product's route in Sage X3 (M / J / A work centres), as Live Orders does. Value: from the sales order price.
  - Weight, commodity code and origin: from the product. The amber box is the last resort only.
  - Access today lacks them on most open pick note lines (commodity code 1,852, origin 2,008, weight 1,824 of 2,201). So the plan is:
    - carry across everything Access holds at the regeneration (SCRUM-374);
    - list the export-order parts still missing them, for product data to be filled once in X3.
- **Next: Selina's Daily Sales on Sage X3 (We are SDI).**
  - The schema search (`invoic`, `deliver`, `pick`) unblocks both Daily Sales (Invoiced and DNI tabs) and Commercial Invoices (pick tickets and deliveries).
  - Then take the Access build off the Daily Sales page, as with Commercial Invoices.
  - Report lines come from the X3 customer's sales rep (SCRUM-373).
- **1 Dec, ~15:00 – Commercial Invoices saved to K:, and a Past invoices search** (James: "K:\Logistics\Commercial Invoices - set it up as you suggest ... Can we change the web form to allow him to look through historical ones?").
  - **Where:** each invoice is kept twice by `ci_store.py`.
    - **K:\Logistics\Commercial Invoices** (`CI_SHARE` = `\\sdi-dc01\shareddata$\Shared\Logistics\Commercial Invoices`): its **PDF**, **Excel** and data (.json).
      - `Test\` until go-live (Demo, SDI Mig, We are SDI); then a folder for each year.
      - A running list, `Commercial invoices list.xlsx` (`- test` in `Test\`), rebuilt with every invoice.
    - **The server** (`CI_RUNS`, `C:\Users\administrator.SDI\SDI_X3_runs\commercial_invoice`): the same plus the printable page. Past invoices searches these.
  - **PDF made on the server** with Microsoft Edge (headless, its own temporary profile; only that process is ever stopped), from the same layout as the preview. The page now gets that layout from the server, so screen, PDF and print match.
  - **If K: or Edge isn't available**, the invoice is still made and the page says why. Missing copies go across with the next invoice; `python ci_store.py sync` does them all, and `python ci_store.py status` checks K: and Edge.
  - **Past invoices** (replaces "Invoices made"):
    - search by invoice, pick note, sales order, customer, customer PO or part (every word must match);
    - dates made; Real / Test / All; 50 at a time;
    - Open (reprint), PDF, Excel; Copy path.
  - **Installer:** adds `CI_SHARE` and `CI_SHARE_USER` to `.env` (only if missing). Restart needed (routes changed).
  - **Tested here** on a stand-in K: folder:
    - two invoices made; an older one copied across with its PDF;
    - search, filters, open, PDF and Excel downloads;
    - the list written; no empty "real" list before go-live;
    - with K: and Edge unavailable, the invoice is still kept on the server, with both reasons shown.
  - **Does Access keep anything when it prints one?** Known so far: the report reads a view (`UDEF_COMMERCIAL_INVOICE`), and the options are typed at print time. `access_reference/check_access_saves_invoice.sql` (read-only, names and counts only) checks for any table holding EORI, pallets, shipped by and similar, and when it was last written. Best run just after Lee prints one. Either way, saving to K: is separate and safe: the portal never writes to Access.
  - Lee's guide: step 5 and "Past invoices" rewritten, new screenshots (HTML + PDF, 10 pages).
- **1 Dec, 14:49 – the K: deploy found the portal's files overwritten.** `--apply` (from `C:\ClaudeVision\sdi-intelligence-backend`) also re-copied the Live Orders and Estimate files, re-added the Commercial Invoices mount to `app.py`, and re-added the menu.
  - The replaced copies (`*.bak-20261201-144911`) were last written at:
    - portal page: **1 Dec 14:11**;
    - `app.py`: 30 Nov 18:07, without the Commercial Invoices mount, which it had at 13:45;
    - Live Orders and Estimate files: 20 Nov.
  - The Commercial Invoices files (13:44) were ours.
  - So at about 14:11 a whole set of portal files was copied in from another copy, with the old dates kept, as a copy (not a git pull) does. It was most likely a deploy of the main SDI Intelligence portal.
  - The installer adds our parts and keeps the rest of `app.py` and the portal page, so that deploy's own changes stay.
  - Restarted at ~14:50. Anyone using Live Orders or Commercial Invoices between ~14:11 and the restart may have seen the older version.
  - **Rule:** after any deploy of the main portal to the server, run `add_live_orders_to_portal.py --apply` and restart.
- **1 Dec, ~15:20 – account manager mapping (MIG-AM, SCRUM-373) checked for Charlotte.** James: "check the work for Charlotte for customer to account manager."
  - **Found in the first cut:**
    - 1,275 sales lines (496 in 24 months) have **no customer code**. They had been listed as one blank "customer". They're now counted on a Questions sheet instead.
    - **No customer names:** the first run came before the SQL fix, and the CRM part wasn't read. Re-running the current `customer_account_managers.sql` brings both.
    - "Other labels seen" is always empty, and that's expected: the sales views give every line the customer's current label.
  - **Builder now adds two sheets for Charlotte (it's her Daily Sales report):**
    - **Report lines:** 14 key accounts (the part of the label before the dash), the labels and people each covers, and yellow X3 columns: statistical-group code, keep / merge / leave out, notes.
    - **Questions:** 12, each with a yellow answer:
      - do the key accounts match the Daily Sales Summary lines?
      - one label with no person and 35 trading customers: who is the rep?
      - two labels with two people: one rep, or rep 1 and rep 2?
      - two spellings of "unassigned";
      - what EXCLUDE (11 customers) and Discontinued (24) mean;
      - two people each on three report lines: one rep per person, with the report line kept separately?
      - 5 trading customers with no account manager; 13 trading with no X3 code;
      - the lines with no customer code.
  - Counts now: 456 customers, 18 labels, 14 report lines, 18 checks.
  - The example in the builder's docstring was a customer name; it's now neutral.
  - **Next:** James re-runs the SQL (names + CRM). Rebuild, then send to Charlotte with the cover email.
- **1 Dec, 15:27 – account managers, second run (the fixed SQL): the workbook for Charlotte.**
  - **Read in full:** CRM 1,042 rows (each account appears twice, once without a code: 521 customers), labels, cross-reference.
  - **The CRM's account manager is in `UserSort1`, not SalesAnalysisName / AssignedToName** (both empty). The builder now picks the CRM column that agrees most with the sales labels, rather than going by its name.
  - **The CRM and the sales labels agree for all 434 customers that have both** (ignoring capitals). The sales views take the label from the customer record, so there is one source.
  - **Counts:**
    - 532 customers: 521 in the CRM with names, plus 11 invoiced codes that are no longer in Access's customer list;
    - 18 labels; 14 report lines; 14 questions; 18 checks.
  - **New questions:**
    - The CRM's `UserSort2` marks each customer ASSIGNED (353), NON-ASSIGNED (136) or EURO (30), with two odd spellings. Is this the reports' "Assigned", and does it go to X3?
    - 87 CRM customers have no sales at all (11 of them in the X3 cross-reference).
  - **Checks explained:**
    - the 5 "trading with no account manager" are all codes no longer in Access's customer list (one invoice each, last June 2025);
    - of the 13 "trading with no X3 code", 5 are those, and 8 are live customers. These are probably new since the cross-reference was built; `add_new_accounts_to_xref.sql` at the regeneration should give them X3 codes.
  - The workbook (customer names, not in git) goes to James for Charlotte, with the cover email.
- **1 Dec, ~15:50 – Daily Sales re-pointed to Sage X3 only (REP-26, SCRUM-348).** James: "in the same way we've built the solutions for Sage X3 ONLY, this needs also to be a Sage X3 only solution."
  - **Engine (`daily_sales.py`):**
    - removed the `access` build (the pyodbc read of SDILive) and the `sheet` build (reports from the spreadsheet's own tabs);
    - kept `prove`, which checks the rules against the spreadsheet (160 of 160), and `config`, which takes Finance's own forecast, rebates, budget and closed months;
    - `x3` now defaults to We are SDI.
  - **Report lines:** new `labels <mapping.xlsx>` takes each X3 customer's line from the account manager mapping (MIG-AM). The old way, recording them in the Access save-down, is gone.
  - **Access queries:** `daily_sales_access.sql` and `daily_sales_view_definitions.sql` moved to `access_reference/` (with a README), as the record of today's rules only.
  - **Routes:**
    - sources `uat` and `mig` only; `access` and `sheet` are refused;
    - new `POST /mapping`;
    - no `SDI_SQL_CONN`.
  - **Page:**
    - We are SDI / SDI Mig switch (no Access);
    - step 1 "Set it up": the spreadsheet check, its settings, **＋ Add the account manager mapping**;
    - status tile "Report lines for Sage X3 customers";
    - guide rewritten.
  - **Architecture page:** the Daily Sales lane "Access SupplyChain" is now "Private settings"; the text says Sage X3 only.
  - **Tested here** (local server, test passcode):
    - check 160/160;
    - settings taken (13 lines);
    - mapping taken (335 X3 customers, 18 labels), and a non-mapping workbook is refused;
    - `access` and `sheet` are refused;
    - a We are SDI build works, with the Invoiced / DNI "not pulled yet" notes;
    - the page works end to end with no script errors.
  - **Still to do:**
    1. The X3 invoice and delivery lines for the Invoiced and DNI tabs. They need the schema search on the server (`$env:X3_API_CONFIG = "C:\ProgramData\SDI\x3_api.json"` first).
    2. Report lines on the X3 customer itself (sales rep / statistical group; Acuity).
  - The SQL Server request stays on hold: nothing needs it now.
- **1 Dec, 16:10 – schema search done (read-only), and the portal files overwritten a second time.**
  - **X3 has the data we need:**
    - **Daily Sales:** `x3Sales.salesInvoice` / `salesInvoiceLine` (Invoiced), `x3Sales.salesDelivery` / `salesDeliveryLine` (DNI);
    - **Commercial Invoices:** `x3Stock.pickTicket` / `pickTicketLine` / `pickList`;
    - **Account managers:** `x3MasterData.customerSalesReps` and `customerStatisticalGroups`. So X3's customer carries both the sales rep and the statistical groups (report line) – the answer to the "which field" question, to confirm with Acuity. Invoices and deliveries carry them too (`salesInvoiceHeaderSalesReps`, `salesDeliverySalesReps` …).
  - **New read-only command:** `x3_api.py fields <nodes> [--out file]` lists a node's field names from the saved schema. No data, no call to X3. Next: James runs it for these nodes; then the data sets (fields named, never guessed) are added to the pull.
  - **The 16:09 `--apply` again re-copied the Live Orders and Estimate files, `app.py`'s mounts and the menu.** Something replaced them between 14:49 and 16:09 too. It is recurring: find what is copying files into `C:\ClaudeVision\sdi-intelligence-backend` on the server.
- **1 Dec, ~16:25 – Daily Sales: Invoiced and DNI from Sage X3; export to a spreadsheet** (James: "she will also need to export to a s/sheet").
  - **Field names** come from `x3_api.py fields` on We are SDI (`C:\SDI_X3\x3_fields.txt`). None are guessed.
  - **New X3 data sets (read-only), pulled on request, not by Live Orders:**
    - `sales_invoices`, `sales_invoice_lines`, `deliveries`, `delivery_lines`;
    - for Commercial Invoices next: `pick_tickets`, `pick_ticket_lines`;
    - `customer_reps`, `customer_stat_groups`.
    - `load_datasets` now adds data sets defined in the code to an existing `api_datasets.json`.
  - **Build** first pulls invoices and deliveries for the environment (`daily_sales.py x3 --pull`). A failed pull never stops the build; it's noted. Each data set comes from the newest day that has it.
  - **Invoiced:**
    - sales invoice lines of the reporting year, net of tax, in GBP (the invoice's company-currency total over its own total);
    - credit notes negative (debitOrCredit / category);
    - Type = the invoice type; Order No = the customer's document.
  - **DNI:**
    - validated delivery lines with quantity delivered minus invoiced (stock units over the conversion factor), at the net price, in GBP;
    - deliveries not validated are left out and counted in a note.
  - **Tested on made-up pulls:**
    - EUR invoice 600 / 400 → £516 / £344;
    - credit note −£50;
    - last year's invoice left out;
    - DNI £172; one unvalidated delivery and one invoiced delivery left out;
    - Summary invoiced £810.
  - **Export:** "⬇ Excel" on each data tab saves every row matching the search, with real dates, as its own workbook (`GET /report/{name}/rows.xlsx`). "⬇ Download workbook" still gives the whole report.
  - **For Charlotte (found in testing):** in the spreadsheet, the FMCG line's DNI column counts only "ACCOUNTS-ANDY/IZZIE", not "FMCG ACCOUNT - OTHER", although its Loaded and Invoiced columns count both. It looks like a slip; the rebuild follows the spreadsheet until she says.
  - **Still to do:**
    - customer names on the tabs (the X3 customer node: `fields x3MasterData.customer`);
    - who is the account manager in X3 (`customer_reps` / `customer_stat_groups`, once loaded);
    - a check against a real credit note in We are SDI.
- **1 Dec, ~16:50 – three findings.**
  - **Why the portal's files kept going back: the main portal's deploy.** `tools/start/push-to-server.ps1` (portal branch `claude/app-portal-main-2026`) runs on the laptop with `-Apply`. It copies the tracked files under `sdi-intelligence-backend/` to `\\10.0.0.5\C$\ClaudeVision`, with their old dates (`Copy-Item`).
    - Those include `app.py` and `sdi-intelligence-portal.html`, which on that branch have no Live Orders / Estimate / Commercial Invoices / Daily Sales / Tracker lines. The 14:11 menu page is a laptop copy.
    - `start-service.ps1` (the "SDI Intelligence Service" task, port 8072) copies nothing, and the restart wasn't the cause: files were current after the 16:30 restart.
    - **Rule:** after every `push-to-server.ps1 -Apply`, run `add_live_orders_to_portal.py --apply` on the server, then restart.
  - **The uploaded `Account_manager_mapping.xlsx`** is our 15:27 workbook, edited:
    - an "Account managers" column, **New Ones**: 14 new account manager / report-line names;
    - 144 customers given one of them in "X3 sales rep - override" (98 of them trading).
    - **Mostly renamed:** seven existing key accounts keep their customers under new line names (52, 29, 20, 17, 7, 6 and 1 customers). One line now names two people.
    - **Really new:**
      - a new key account with two people (4 customers, from OTHER - UNASSIGNED);
      - FMCG split between two people (8 customers and none yet);
      - two new key-account lines for the Accounts people, and two new "Other Accounts" lines, not given to any customer yet.
    - **Not done yet:** 213 trading customers, mostly under the Accounts labels (90), FMCG (30), Other (56), one retail key account (20) and EXCLUDE (9).
    - These are the lines X3 should carry (sales rep + statistical group) and Daily Sales should add up by, once complete. Finance's report lines (13 today) would change to match.
  - **X3 fields, second list (`x3_fields2.txt`):**
    - customer: name `companyName1`, **EORI `economicOperatorRegistrationAndIdNumber`**, VAT `europeanUnionVatNumber` / `vatNumber`;
    - product: **commodity code `intrastatCommodity`**, `productWeight` + `weightUnit`;
    - **no country of origin on the product node** (SCRUM-374: ask Acuity where it lives);
    - Incoterms is on invoices and deliveries (`incoterm`), not on the customer node.
    - New data sets `customers` and `products_customs`. Daily Sales now shows customer names from X3 on OS Orders, Invoiced and DNI (the Build pulls `customers` too).
- **1 Dec, ~17:20 – Daily Sales: Finance inputs on the page** (James: "build the finance inputs section"). So the spreadsheet isn't needed day to day.
  - **New "✏️ Finance inputs" card** (finance passcode, as the rest of the page). Finance types:
    - the **estimated rebates** and the **forecast** per report line, for the reporting month and the three months ahead (the months the report uses);
    - the year's **budget**.
  - **"Your name"** is required. Every change is logged with who, when, the old and the new figure (Changes tab; last 2,000 kept in the private settings). Unsaved edits are marked and can be undone.
  - **Engine:** `daily_sales.py inputs` / `set-inputs <json>` (`set-inputs` refuses months or lines the report doesn't use, and a change with no name). **Routes:** `GET` / `POST /api/daily-sales/inputs`.
  - **The spreadsheet** is now needed only once: to bring in the report lines, today's figures and the closed months, and to check the rules.
  - **The daily routine:** open the page, update the rebates, Build, ⬇ Download workbook.
  - **Tested here:**
    - edit, save refused without a name, save, budget, change log;
    - a Build straight after shows the typed rebate in Est. rebates, Total and AM gross;
    - no script errors.
  - **The "No settings file at C:\ProgramData\SDI\daily_sales.json" seen at James's first Build:** every step (settings, mapping, inputs, build) now passes the same settings file explicitly. If it shows again, check `Test-Path C:\ProgramData\SDI\daily_sales.json` and `DAILY_SALES_CONFIG` in the portal's `.env`.
- **1 Dec, ~17:45 – Daily Sales ready for Selina's testing: guide, wording, and two workbook tabs.**
  - **Page wording.** The drop box is now **"Finance's spreadsheet - set-up only, not daily"**. It says when to drop it:
    - at set-up;
    - after the November and December month-ends (those months are in Access, so they come in closed);
    - or if the report lines change.
  - Step 1 is "Set it up - once". The button is "Take its settings: report lines, closed months, forecast, rebates, budget"; its question warns that the spreadsheet's figures replace typed Finance inputs for the same months.
  - The mapping button says: add it again when customers move account manager or new customers are added. The in-page guide has a "When to load them again" table.
  - **Workbook:**
    - new **SO PIVOT** tab: open order value by customer and SO by month of customer date, as the spreadsheet's pivot;
    - new **"About this report"** tab: every tab, what it shows, where its data comes from (Sage X3 only) and its spreadsheet equivalent (`daily_sales.ABOUT`).
    - The spreadsheet's tabs: Summary, OS Orders, Invoiced, DNI, Instructions, SO PIVOT, POR_TBL, Sheet3 (empty). Instructions (daily refresh, Forecast 26 file, month-end paste) isn't carried over: Build, automatic month end and Finance inputs replace it.
  - **`DS_PULL=0`:** Build doesn't pull invoices and deliveries first, for when X3 is down, or a demo.
  - **Selina's guide:** `sagex3/user_guides/Daily_Sales_how_to.html` + `.pdf`, made by `make_daily_sales_guide.py`. It covers:
    - where it stands; at a glance;
    - 7 steps with screenshots: open, check, Finance inputs, Build, months ahead / past, tabs / search / Excel, download / reports built;
    - every tab and its source; when to load the spreadsheet / mapping again;
    - what to try; good to know; tell us.
  - Screenshots are of a demo copy with made-up lines, customers and figures: no real rebates or sales.
  - Email drafted for James to send. Charlotte's OK is needed first, as the report shows rebates (finance only).
- **1 Dec, ~18:20 – Commercial Invoices reads Sage X3 pick tickets (We are SDI, read-only).** James: "now Lee's commercial invoices from the pick tickets".
  - **Field names** from `x3_api.py fields` (x3_fields, x3_fields2, x3_fields3); none guessed.
  - **New data sets:** `customer_addresses`, `customer_address_lines`, `ship_to_addresses`, `delivery_address_lines`. `deliveries` now also carries incoterm and the ship-to / bill-to address fields.
  - **What each Find pulls:**
    - always: `pick_tickets`, `pick_ticket_lines`, `deliveries`, `delivery_address_lines`;
    - the first Find of the day: `customers`, `products_customs`, the address sets (this is the slow one: every product).
  - **Each line:**
    - pick ticket line (product, quantity in stock unit, the SO + line it was picked for; cancelled lines left out);
    - price, currency and customer PO from Live Orders' `so_lines`;
    - commodity code (`intrastatCommodity`) and weight (`productWeight`, grams to kg) from the product;
    - materials from Live Orders' routes (M / J / A work centres);
    - EORI (`economicOperatorRegistrationAndIdNumber`) and VAT from the customer;
    - Incoterms from the delivery, else the customer's ship-to address;
    - delivery address from the delivery's own lines + postcode / city / country, else the ship-to address;
    - invoice address from the customer's default address.
    - **Country of origin isn't in X3's product data** (SCRUM-374): it shows as missing for Lee to type.
  - **Other pick tickets offered:** the same customer's, with no delivery or one not yet invoiced.
  - **Pick numbers are text now.** A range is two plain numbers; anything else (letters, digits, - / _ .) is one X3 pick ticket. X3's format is to confirm with Lee. The screen fills EORI from X3 when nothing is remembered for the customer, and shows the pull notes.
  - **Tested on made-up pulls:**
    - prices, PO and currency, materials M+A → METAL, ACRYLIC, grams → kg, EORI / VAT / Incoterms (DDP from the delivery, DAP from ship-to);
    - both addresses, the cancelled line left out;
    - other pick tickets offered (the invoiced one and another customer's left out);
    - the invoice made with the warnings; the screen end to end with no script errors.
  - **Later:** pulling every pick ticket and product on Find is fine on We are SDI, but after go-live needs X3 filters (only open pick tickets) or the overnight refresh for products.

### 2 Dec – Prototype Live Orders, Dave's estimate part codes, and the regeneration made self-contained

James: "3 things today. 1. a Prototype live orders screen … a project ID … part codes, check stock levels, associate works orders, purchase orders. 2. Create all the master data files, finance files – everything from Access SupplyChain. 3. Estimating: Dave said some part codes weren't matching the estimate BOMs and he was getting error messages."

**1. Prototype Live Orders built (LO-10, SCRUM-367; commit 1aaa83c5).**
- **Portal menu: Prototype Orders**, under Live Orders. Read-only, from the same Sage X3 data Live Orders' Regenerate pulls (no pull of its own); We are SDI / SDI Mig switch.
- **Which lines:** open SO lines with a **project**, plus lines whose part or description says PROTO. The page narrows it by project code / prefix. The production / prototype rule is still REP-14 (Simon).
- **Each line, in due-date order** (stock and POs are never counted twice):
  - free stock (status A, less allocated);
  - made parts: the works order made for the line and X3's own material shortages on it (or the BOM when there's no works order yet), against stock and open POs;
  - bought parts: open POs;
  - other works orders / POs for the same part or project listed.
- **Red** = no works order, a component short with nothing on order, nothing on order to buy, or overdue. **Amber** = covered but late or loose. **Green** = in stock or on track. Reasons shown per line.
- **Page:** tiles that filter, projects that expand, details per line (works orders, POs, components), search, **agreed action** per line (kept with Production's notes as `PRJ|order|line`, who and when), Excel (Projects, Order lines, Works orders, Purchase orders, Components), Regenerate.
- **Project field:** `project { id }` is tried as an optional field on SO lines, works orders and PO lines (confirmed on We are SDI's invoice and delivery lines; on these nodes it's tried, and left out if X3 doesn't know it).
- **Files:** `production/live_orders/prototype_orders.py` and `prototype_orders_page.html` (read from the repo, so pull + robocopy updates them); endpoints in `live_orders_routes.py` (`/prototypes`, `/prototypes/xlsx`, `/prototypes/page`); the installer adds the menu item.
- **Tested locally** on made-up X3 data: every case as expected, agreed action saved, filters, light / dark / phone width, no script errors; installer on a stand-in portal, second run does nothing.

**2. Estimate → X3: Dave's part codes (SCRUM-210; commit 6bb5a871).** Two causes:
- The pre-check's product list is read overnight (05:30) and at a Live Orders Regenerate, so a material set up by hand in X3 today stayed "not a product in X3". **Fix:** codes not on the list are asked of Sage X3 directly (read-only, at most 40 a run); found ones are used, with an INFO line.
- Old .xls estimates give numbers as decimals: a code typed as 11673 became "11673.0" → "11673-0". **Fix:** whole numbers lose the ".0" (codes, drawing, revision). A code X3 holds exactly as typed is used as typed; otherwise the migration's code rule, as before.
- Tim's estimate gives the same load files as before; Dave's is READY through the live check.
- **`estimating/est_runs_report.py`** (read-only, server window): the latest runs' STOP / WARN checks, codes as typed → as loaded, and X3's answers on each load. Run it to see exactly what Dave got.

**3. The regeneration (MIG-R5, SCRUM-362; commit cda76db0).**
- **Found:** the opening-transactions chain still read Acuity's Track 1 guides, Marc's X3 location list, the bins extract and the 27 Oct Track 2 set from the session scratchpad, lost on 19 Nov. It would have failed this week.
- **Fixed:** `run_transactions.py` takes them from the run folder: the five guides from the repo's own template zip (or `<run>/ref/templates`); `<run>/ref` for Marc's location list (any spreadsheet with "location" in its name), the `bins_and_delivery.sql` output and the Run 5 YA004BPC / YA004BPS files; the BOM and routes from the same run's build. A STOP names anything missing. `build_sheets.py` skips the old Track 2 part when its inputs aren't there.
- **James, SSMS on SDILive, one morning** (Results To File, tab-delimited, whole output): `add_new_accounts_to_xref.sql` + `views_v2.sql`; `extract_accounts.sql`; `extract_products.sql`; `product_suppliers_v4.sql`; `extract_routes.sql`; `extract_transactions.sql`; `branch_addresses.sql`; **and `bins_and_delivery.sql` (new to the list)**.
- **Upload with them:** Run 5's YA004BPC, YA004BPCDL, YA004BPS, YA004BPSC, ZSDIITM, YITC; Marc's X3 location list (22 Oct); the supermarket account's X3 code(s).
- **Then Claude runs:** `rebuild/run.py`, `run_transactions.py`, `apply_run5_customer_fixes.py`, `renumber_branch_addresses.py`, and returns the full set with the change report.
- If `extract_accounts` shows accounts opened since 18 Nov, `build_new_customers` / `build_new_suppliers` still read the old scratchpad; fix them the same way on the day.

**Deploy:** PC window: pull, robocopy. Server window: `--apply`, restart. Then one Regenerate on We are SDI (adds the project field).

### 2 Dec, 10:30 – deployed; pick tickets; projects' invoices; the regeneration review

- **Deployed:** pull, robocopy, `--apply` (live_orders_routes.py, Prototype Orders menu item), restart (10:24).
- **Commercial Invoices and Sage X3 pick tickets.** Simon's screenshot (We are SDI, Picking Ticket STD: Full entry) shows the X3 object the screen already reads (`x3Stock.pickTicket` / `pickTicketLine`):
  - numbers like **PIC-S01A000032**: site S01A, 6 digits; the screen takes them as typed;
  - each line carries its sales order (SON-S01A000065), product, quantity and unit;
  - the delivery is SDH-S01A000045, status Delivered.
  - James's screenshot showed "Sage X3 isn't connected", i.e. the old module. The files on the server already match the repo, so after today's restart it should offer "Sage X3 - We are SDI (test)". To check: Ctrl + F5, then Find with PIC-S01A000032.
  - **Still between it and Lee's real use:**
    - Lee testing it on real pick tickets;
    - his 3 questions;
    - **customs data on the products**: ZSDIITM has no commodity code or country of origin column, so Access's PMA_COMMODITY_CODE / origin don't reach X3 (Ethan, SCRUM-374);
    - after go-live, the production X3 endpoint (only SDI Mig and We are SDI are set up) and a filter for open pick tickets;
    - CARRIAGE lines on a pick ticket come through as lines (untick them, or a rule to leave them off: Lee to say).
- **Prototype Orders: each project's history (commit 4b27622c).** James: "a Project Name / Code associates itself with a prototype job, and there will then be sales invoices, part numbers, etc."
  - Each project now shows its **sales invoices** (credit notes negative, totals by currency) and **deliveries**, from X3's invoice and delivery lines' `project { id }`.
  - A project with nothing open shows as "nothing open", with its history.
  - Excel gets Invoices and Deliveries sheets.
  - Regenerate now pulls Live Orders' data, then the invoice and delivery lines (`POST /prototypes/pull`, read-only).
  - **Project name:** X3 has an `x3ProjectManagement.project` node; its field names are to be listed with `fields` before the name is added.
- **`est_runs_report.py`** didn't find the runs: EST_RUNS is in the portal's .env, not the window's. It now reads `C:\ClaudeVision\sdi-intelligence-backend\.env`.
- **The regeneration, for James to check: `scripts/make_regeneration_review.py`** writes one page, straight from the files that run (kept out of git: the cross-reference SQL holds account names). It has:
  - the 9 SQL files in run order, each with its own description, what it writes (scanned: all read-only except 1a / 1b, which change only `migration.*`), its grids and its full text;
  - each build script's rules in its own words;
  - the runbook's rule sections 1, 4–9 and 11;
  - what to confirm: the stock posted date (`--stock-date` still defaults to 20261031), the cost year, PHANT transactions, PT county, Finance's VAT / IBANs, customs data, the ZSDIROU2 error and new accounts.

### 2 Dec, late morning – Dave's estimate runs read, the live check fixed; Prototype Orders' guide, architecture and project names

**Dave's runs** (`est_runs_report.py` on the server; 54 runs, the newest of today's):
- **The live product check never worked.** Its GraphQL query had one "}" too many ("Syntax Error: Unexpected }"), so MISCMATL0014 was never asked of X3.
  - **Fixed** (`est_run.py`), with `test_live_query()` checking the query text.
  - After the deploy, Dave pre-checks again: if X3 has MISCMATL0014 it's found; if not, it really needs setting up in X3.
- **"No parent code … --parent"** (MS-0352249.xls at 10:24 / 10:25, and "Blank Estimate Sheet 2027.xls" twice): the drawing number and the labour block's part code were both blank.
  - The message now says which cells, and to type the part code in the Parent box.
  - The 2027 blank sheet may be a new layout: its file is needed.
- **"MS-0352249 - 11941-00-GA _Rev B_ BOM _ ROUTE.xls":**
  - sheet-steel rows read as "4505 x 0 x 0.0mm" (no gauge or width);
  - the labour rows hold part names (Top, Back, Sides …) with numbers (19, 45, 445) where the department belongs.
  - So it isn't laid out as the estimating template. The messages now say this plainly. Its file is needed to teach the converter the layout.
- **Already fine:** codes typed with dots (246.26.720 → 246-26-720, the migration's rule) are now found in X3. The tubes and castors missing on 30 Nov have been set up.
- **Files needed** (from the PC, File Explorer): `\\10.0.0.5\c$\ProgramData\SDI\Estimating\<run>\in\` for the 10:12 run (11941) and the 10:23 run (Blank Estimate Sheet 2027).

**`fields` on We are SDI (2 Dec):**
- `salesOrderLine` and `purchaseOrderLine` have `project { id _id localizedDescription }`.
- `workOrderProductLine` has no project, only `projectTaskNumber`, so works orders link through their sales order.
- `x3ProjectManagement.project` has 64 fields, among them id, localizedDescription, category { code description }, customer, salesRepresentative, projectStatus, type, isClosed and the dates.

**Prototype Orders (commit 002186d5):**
- **Project data:** a `projects` data set (those fields only) gives each project its **name, category, X3 status and sales rep**. There's a **category filter**, and search finds names. SO / PO lines also carry the project name.
- **📖 User guide** and **🏗 Architecture** buttons open in a side panel, as on Live Orders:
  - the guide is `sagex3/user_guides/Prototype_Orders_how_to.html` (+ PDF), made by `make_prototype_orders_guide.py` with screenshots of a test copy on made-up data. It's served at `/api/live-orders/prototypes/guide` and also works as an email attachment;
  - `system_architecture.html` has **How Prototype Orders works** (a step-by-step diagram and the flow) and a parts-table row. `arch_diagrams.py` keeps the diagram code in git; re-running it replaces the section rather than adding another.
- **Deploy:** pull, robocopy, `--apply` (live_orders_routes.py, system_architecture.html), restart. Then Regenerate on Prototype Orders, which pulls projects too.

### 2 Dec, 11:00 – Dave's MS-0352249: the live check works; a needless BOM update stopped

- **10:54:** the live check found MISCMATL0014 in X3 (made today), so MS-0352249 is **READY**: 14 BOM lines, 40 operations. The fix is proven on real data.
- **10:51 publish (the 10:43 run):**
  - product skipped (already in X3); route the same (skipped); no cost file (product already in X3).
  - **BOM "update":** X3 answered "Error 10\MS-0352249\2 Table modification in progress" three times. Reading X3 back, the BOM matched the estimate except **PALLET1**, which X3 has on line 10 and the estimate doesn't.
  - **Cause:** the plan sent an update when the only difference was a line X3 has extra. An import never removes such a line (by design: reported, not removed), so the update could change nothing.
  - **Fixed** (`x3_soap.prepare`): only a NEW or CHANGED line makes an update. A line only X3 has is reported ("X3 also has PALLET1 … left in X3; remove it there by hand if it should go"). Tested both ways.
  - "Table modification in progress" usually means the record was being changed in X3 at the same moment (e.g. the BOM open for editing): close it in X3 before publishing.
- **Deploy:** pull and robocopy (no restart: the loader runs from the repo).

### 2 Dec, 11:30 – Lee's answers (Commercial Invoices) and Rachael's "Loaded by"

**Lee (11:18):** "it works a treat" on real pick tickets.
- **His answers:**
  - **Invoice number:** leave as is; Logistics types its own unique shipment number (date, destination, loads that day).
  - **Footer statement and bank details:** leave as set up; the free-text box for extra details is wanted.
  - **One customer per invoice:** yes. The screen already stops on more than one customer.
- **Carriage:** "never on a commercial invoice … can you write something in, so carriage is never pulled through?"
  - **Done** (commit 58cc714a): a CARRIAGE part, or a line described as carriage, is left off at Find and at Make, and the page says how many.
- **Signature:** "a digital signature to match the name of the 'raised by' person … so we don't need to print a copy and scan it back in".
  - **Done:** the signature box shows the raised-by name in a handwriting style (Segoe Script on the server's Edge), with "Signed electronically by <name>, <date time>". The Excel says the same.
  - It's a typed electronic signature, not a certificate-based one. Lee to confirm the forwarder / clearance agent accepts it.
- **Commodity codes and origin, "once the parts are set up correctly, will they pull through?":**
  - **Commodity code:** yes, it's read from the product (`intrastatCommodity`).
  - **Country of origin:** not on X3's product record as we read it (SCRUM-374). Once Acuity says where X3 keeps it, it fills in too.
  - **The migration:** ZSDIITM has no column for either, so Access's codes don't reach X3 yet (Ethan).
- **Still to do:** Commercial_Invoices_how_to (guide) still says carriage starts unticked. Refresh it at its next rebuild.
- **Deploy:** pull, robocopy, `--apply` (the page), restart (the module is loaded at start).

**Rachael's "Loaded by" (LO-12):**
- It was blank. The 1 Dec build tried `salesOrder { createUser }` and two other guesses, and X3 has none of them.
- `fields` on We are SDI lists `_createUser { code _id name }` on the sales-order line. That's now the optional field; the existing column mapping (CREUSR) already matches it.
- Pull and robocopy, then a Regenerate fills the column.

### 2 Dec, 12:00 – Rachael: "Live order date" didn't match Sage (LO-12)

- **Rachael (1 Dec 13:41):** one line has ship date / live order date 29/01 and customer required date 01/02 in Sage, but WO Suggestions showed live order date 18/01. "Is there a buffer?"
- **Cause:** "Live order date" was the old "Suggested start" renamed on 30 Nov, and it kept its sum: the required date less 14 days (01/02 − 14 = 18/01). It was never read from Sage X3.
- **Fixed (commit below):**
  - the sales-order line's **ship date** (`shipmentDate`, listed by `fields` on We are SDI) is pulled (optional field) and mapped (SHIDAT);
  - WO Suggestions' Live order date is that ship date;
  - only a line with no ship date in X3 falls back to due − 14, shown **≈** (page tooltip, grey italic "≈" in the workbook).
  - The in-page "How it works" text and the workbook banner say so.
- **Tested** on the mock X3 data: 35 suggestions take the X3 ship date, 27 are estimated (due − 14), and the page has no script errors.
- **Deploy:** pull and robocopy, `--apply` (the dashboard page), then Regenerate.

### 2 Dec, 12:15 – Dave's drawing revision (LO-12): part 1 built, part 2 needs answers

- **Part 1 – the revision on WO Suggestions: built.**
  - The sales-order line's product version (`majorProductVersion { code }`, listed by `fields` on salesOrderLine) is pulled (optional field), mapped (SOREV) and shown as **Rev** after Drawing on the page, and as **Drawing Rev** in the workbook (last column, so no other column moves).
  - The Live Orders tab already shows each works order's revision (its product version).
  - Tested on mock X3 data: 62 suggestions with their revisions; no script errors.
- **Part 2 – red when Sage's revision ≠ the drawing in the production folder: needs Dave's answers.**
  - Which folder, and how does the revision show in the file name? Several revisions side by side, or only the current one?
  - Red on both tabs? Missing drawing amber?
  - **For James:** the 15 Nov drawing-source rule says "Never W:\Production" (for TTi / the AI runner). If Dave's folder is W:\Production, it's James's call whether Live Orders may list its file names (read-only, names only, no drawing opened).
- **Deploy:** pull and robocopy, `--apply` (the dashboard page), Regenerate.

### 2 Dec, 13:30 – SDI Sage X3 Search (LO-13, SCRUM-375)

- **Asked:**
  - Dave (email "SDI Intelligence - SEARCH TOOLS"): Access's Stock - Part List, searchable in every column, and the same for the purchase order and sales order lists.
  - James: explore the BOM and route of **any** part, not only a live order's. Sage X3 shows one level at a time.
- **Built (commit 305a206f):** a new portal screen, **SDI Sage X3 Search**. It sits under Prototype Orders in the menu.
  - It is read-only, from the Sage X3 data Live Orders already pulls: products, BOMs and routes at 05:30 and at Regenerate; orders and stock at Regenerate. It has no pull of its own.
  - It has the We are SDI / SDI Mig switch.
  - **Parts list** columns: Part, Description 1–3, Category, Drawing, Rev (on open orders), Made / bought, Unit, Physical, Free, Due in on POs, Needed for sales, Needed for works orders, Due in on works orders, BOM, Route, Status.
  - **The parts list, PO lines and SO lines** each have a filter box under every heading:
    - contains (several words must all match);
    - `=` exact, `!` not;
    - numbers `>0 <10 >= <= != =`;
    - dates dd/mm/yy.
  - **Sort and download:** click a heading to sort. Up to 400 rows show; the CSV has every matching row.
  - **BOM & route explorer:**
    - Any part's BOM through every level (up to 12), with the quantity per one of the part and each component's free stock, PO and WO quantities. A loop is marked and not followed.
    - Where it's used.
    - Route operations with set-up and run times.
    - Open works orders, SO and PO lines.
    - Click a part anywhere to explore it; ← Back.
  - **Not shown:** material cost. X3's standard costs aren't in the data we read. Add it if Dave needs it, once we confirm the field from `fields`.
- **Files:**
  - `sagex3/production/live_orders/x3_search.py` (engine) and `x3_search_page.html`.
  - Routes `/api/live-orders/search/{data,part,page,guide}` in `live_orders_routes.py`. The engine is loaded from the repo and reloaded when the file or the newest pull changes.
  - Menu item in `add_live_orders_to_portal.py`.
  - "How SDI Sage X3 Search works" in `system_architecture.html` (`arch_diagrams.py`).
  - Guide `sagex3/user_guides/SDI_Sage_X3_Search_how_to.html` / `.pdf` (`make_x3_search_guide.py`).
- **Tested** on mock X3 data (293 parts, 45 PO lines, 223 SO lines):
  - filters combined;
  - an 11-line, 2-level BOM with drill-down and Back;
  - route, where used, open WOs;
  - an unknown part gives suggestions;
  - order-number click-through;
  - phone width;
  - the guide and architecture buttons.
  - No script errors.
  - Fixed during the test: an open works order's "Left" read 0 when X3 gives no remaining quantity; it now uses expected less completed, as the totals do.
- **Deploy:** pull, robocopy, `--apply` (routes, menu item, architecture page), restart. If a list is empty, Regenerate on Live Orders first.
- **Next:** Dave to try it against what he used Access's lists for.

### 2 Dec, 14:00 – Claire: X3's aged reports show the order numbers, not the invoice numbers; Acuity's reload scope

**1. Claire Newall (1 Dec 12:03): "the invoice number on the Acuity debtors report is actually the sales order … the creditors report … the PO number".**
- **Checked** against her Access aged reports (as at 4 Nov: debtors £7,876,626.13 / 821 items, creditors £6,483,733.01 / 2,691 items, the same reports reconciled on 17 Nov) and YBALAGEHIST (31 Oct, printed 11 Nov). The files are private, in the scratchpad only.
  - **Debtors: she's right.** X3's Document Number is the Access sales order. For example, one customer's invoice 5018579 (£6,090) is document 10016050 in X3. Orders with several invoices show as 10015703, 10015703-2 … -6.
    - Cause: the Run 2 swap (section 3). Acuity put the order number in Document and the invoice number in Source Document.
    - Acuity's own BICX guide says the opposite: Document = "Current System Unique Reference", Source Document = "Supplementary Reference, e.g. Order No. of an Invoice".
  - **Creditors: she's right about the file X3 holds now.** It's the Run 4 BISY, where Document = the PO number. That layout was replaced on 12 Nov (agreed with Ethan / Jim):
    - Document = the Access transaction number (PT_PRIMARY);
    - Source Document = the supplier's invoice reference, i.e. **column D of Access's aged creditors**;
    - Comments = the PO number.
    - PT_PRIMARY is not Access's "Audit No." (column M). one supplier's invoice 1209156 is Audit No. 70242 but PT_PRIMARY 70265.
- **Fixed for debtors (`scripts/build_bicy_bisy.py`):** no swap for BICY.
  - Document (B) = the Access invoice / credit note number or payment reference (ST_HEADER_REF, column D of Access's aged debtors). BACS and FP references that repeat keep -2, -3, as before.
  - Source Document (N) = the sales order number. A receipt or journal with no order (0 or blank) takes its own reference.
  - `SWAP_BICY=1` brings the Run 2 layout back.
  - The checks: Document never blank, never used twice; nothing else changes.
  - `legacy_numbers.py` (the Access-number register) reads the layout from the guide's Notes tab, so old and new files are both read correctly.
  - **Tested** on made-up rows. Invoices keep their own numbers, with their orders in N; two invoices on one order no longer need a -2. With `SWAP_BICY=1` the output is the old layout (10014224, 10014224-2), the same pattern as Claire's report.
- **Creditors: no build change.** The next BISY already carries column D, in X3's Source Document (the supplier document number). For Claire to see it on the aged creditors, YBALAGEHIST needs that column. **Ask Ethan.**
  - Alternative, if Claire would rather have column D as the document number itself: Document = the supplier's reference, with -2 where it repeats (DD, FP, BACS and 5 others in the 4 Nov data). This needs Ethan / Jim to agree, as it changes the 12 Nov layout.
- **Takes effect** at the next build of the open-item files (`run_transactions.py`), from a fresh extract.

**2. Acuity: what the SDI Mig reload covers.**
- In Acuity's words: "In SDIMIG you will be loading Sales Ledger, Purchase Ledger, Purchase Orders, Sales orders, Works orders, Opening Stock Position. We will not be planning on any Customer/Supplier/Product/BOM etc updates. If new master data has been added since our last runs in October then that will be done as a separate exercise(s) during December."
- **What it means for the regeneration:**
  - **This run:** the transaction files only: YA004BICY, YA004BISY, YA004POH, YA004SOHPJ, YA004MFG, YA004SMR.
  - **Moves to the December master-data exercise:**
    - the PHANT S copies and their suppliers and costs;
    - the Run 5 customer fixes (PT county, CA postcodes, the state field);
    - the branch renumbering;
    - ZSDIROU2;
    - back-to-back;
    - commodity code / origin columns;
    - the FR / ES VAT, SIRET and IBANs;
    - the cost year;
    - new accounts and products since October.
  - **Every transaction must name a customer, supplier and product SDI Mig already holds.** Anything else is rejected. In particular:
    - lines on PHANT products: X3 holds no sales, purchase or stock data on a PHANT, and the S copies won't be there;
    - items for accounts or products created since October.
    - **Before the files go:** check every code against SDI Mig's own lists, and hold back and list what won't load.
  - **Ask Ethan:**
    - which run's master data SDI Mig holds;
    - who loads the files ("you will be loading");
    - the accounting date and stock date for this run;
    - whether SDI Mig is reset first;
    - whether the master-data exercise comes before the transactions (if not, PHANT lines and new-account items wait).
- **The extracts James runs are unchanged.** The master-data builds can wait for the December exercise.

### 2 Dec, 14:30 – Claire's two further files; tonight's extract; the Search screen's "Not Found"

- **Claire's files (kept in the scratchpad, never in git):**
  - `SL_PL_signoff_reconciliation_4Nov_FINANCIAL.xlsx` is our own 17 Nov workbook, unchanged: created and saved 17 Nov 15:38 by the builder, with no edits or comments. It's the earlier draft that went, which still says "all 20 payments"; it's 18 of 20 (see 17 Nov).
  - `YBALAGEHIST_19.pdf` is the **creditors** half of the same SDI Mig aged report (`YBALAGEHIST_CrDII_SDIMIG`, 11 Nov 16:35, 93 pages). Its total is £5,588,058.58, the figure reconciled on 17 Nov.
  - It shows Claire's point: one supplier's Access invoice 147303 (£3,518.64) is document 5029404 in X3, its PO number. Several invoices on one PO show as 5027675, 5027675-2 … -4. Items with no PO show the supplier's ref (e.g. INV-009198, DEPOSIT).
  - Nothing new to reconcile. The 12 Nov BISY layout and today's BICY change answer both points from the next load.
- **Tonight, after close of business: James runs the extracts** (SSMS on SDILive, Results To File, tab-delimited, in this order):
  1. `add_new_accounts_to_xref.sql`;
  2. `views_v2.sql` (steps 1 and 2 change only `migration.*`);
  3. `extract_accounts.sql`;
  4. `extract_products.sql`;
  5. `product_suppliers_v4.sql`;
  6. `extract_routes.sql`;
  7. `extract_transactions.sql`;
  8. `branch_addresses.sql`;
  9. `bins_and_delivery.sql`.
  - **Claire's request:** Finance runs Access's aged debtors and creditors (with transactions) at the same time, so the sign-off has no timing differences. `extract_transactions.sql` records its own "as at" time.
  - **All nine are run,** though Acuity reload transactions only. The transaction files are checked against this run's account and product build, and the master files are ready for December's exercise.
- **SDI Sage X3 Search showed `{"detail":"Not Found"}`.** That's FastAPI's answer for a route the running service doesn't have; a missing page gives a different message. The 13:47 `--apply` had copied the routes file, but the service hadn't restarted. Fix: `Restart-Service SDIIntelligence -Force`, then check that `/api/live-orders/search/page` returns 200.

### 2 Dec, 14:45 – Dave's DAVE5: "Not loaded: the part code didn't match"; Search screen live

- **Search:** after `Restart-Service SDIIntelligence -Force`, `/api/live-orders/search/page` returns 200. The screen is live.
- **Dave (DAVE5, 14:07):**
  - The check had passed (14:04, "1 create to send"); pressing 2 then gave "Not loaded: the part code didn't match".
  - He removed three sheet-steel descriptions, tried again, and it loaded.
- **Cause: the confirm prompt, not the sheet steel.**
  - The message comes only from the "Type the part code to confirm" prompt after 2. It needed an exact match, so a code typed in small letters, with a space, or partly was refused. Nothing was sent to X3.
  - The part code comes from the estimate's header, labour block or Parent box, never from the sheet-steel rows. Removing the descriptions just meant a second, correctly typed attempt.
- **Fixed:**
  - `est_x3_page.html`:
    - the prompt shows the code on its own line and ignores capitals and spaces;
    - X3 is still sent the estimate's own code;
    - a mismatch now says what was typed, what the code is, and that nothing was sent.
  - `x3_load.py load`: the same compare, and a blank code is still refused.
  - Tested: "dave5" for DAVE5 and " 402179-00-ga " for 402179-00-GA load; a partial code is refused; the page script parses.
- **Deploy:** pull, robocopy, `--apply` (copies the page). No restart needed: the page is read fresh, and x3_load.py runs from the repo.

### 2 Dec, 15:00 – SQL Server on SDI-APP01 (10.0.0.5): two named instances, neither ours

- **Seen with `Get-Service` (read-only):**
  - **`MSSQL$SWPDM`** is running (Automatic). SWPDM is the name SOLIDWORKS's installer gives the PDM database instance.
    **SDI doesn't use PDM (James).** It's most likely a leftover from a SOLIDWORKS install or trial, still holding memory.
    Check its DATA folder: only master / model / msdb / tempdb means it's empty, and IT can decide whether to disable or remove it.
  - **`MSSQL$TRUMPFSQL2`** is running (Automatic), with its Full-text launcher. That's the TRUMPF machine software's database (TruTops).
  - **SQL Server Agent** for both: Stopped, Disabled. No scheduled SQL jobs run on this box.
  - **Also running:** SQL Server Browser (named instances are found by name), the CEIP telemetry services and the VSS Writer.
- **Not used by the portal.** It reads Sage X3 (read-only pulls into files) and Access's SDILive on ACCESS-DB01, never these instances.
- **Rules:**
  - Never start, stop, restart or change either instance. They belong to the design and machine-shop systems.
  - They share the server's memory with the portal. SQL Server takes memory as it needs it unless capped, so if the server runs short, `sqlservr` will be near the top of the memory list. Capping it is IT's / the vendor's call.
- **No PDM at SDI**, so LO-12 part 2 (Sage revision ≠ drawing) still needs Dave's answer on where the current drawings and revisions are kept.

### 2 Dec, 15:30 – Tonight's run: checked against SDI Mig's own lists

- **Why:** Acuity load no master data with this reload, so every row must name a product, customer and supplier SDI Mig already holds. Until now `run_transactions.py` checked only against this run's own master build, which includes the new accounts, new products and PHANT S copies SDI Mig won't have.
- **New in `run_transactions.py`:**
  - `--x3-lists` (default `<run>/ref/x3`): SDI Mig's `products`, `customers` and `suppliers` files, `.json` or `.csv` as `x3_api.py pull` writes them.
  - `--target "SDI Mig"`: the name used in the reasons.
- **What the check does:**
  - Any row naming something not in the target's list goes to the file's "Held back" tab with the reason. This covers SMR / POH / SOHPJ / MFG by product, SOHPJ / BICY by customer, and POH / BISY by supplier.
  - With `--hold-phant`, lines on products that are PHANT **in SDI Mig** are held too.
  - Each order's remaining lines are renumbered 1000, 2000 …, so no order loses its line 1000 or merges with the one before.
  - RUN_SUMMARY.md lists the held rows per file and reason, with GBP for BICY / BISY, for the ledger walk.
  - A kind with no list is reported as not checked.
- **Tested** on made-up files:
  - a middle line held, with the order renumbered;
  - a first line and a PHANT line held, with the order still starting at 1000;
  - a missing customer, whose whole order is held;
  - BICY held amounts totalled;
  - no supplier list, so suppliers are not checked.
- **SDI Mig's lists (server window, read-only):** `x3_api.py pull products customers --env mig`, then upload `products.csv` and `customers.csv` from that day's exports folder.
- **Suppliers:** there's no supplier data set yet. `x3_api.py fields x3MasterData.supplier` lists its field names from the saved schema; the node is added only from that output (field names are never guessed).

### 2 Dec, 16:00 – The SDI Mig transaction reload: assumptions, and how the balances tie

**What's loaded today (Run 4, 4 Nov extract):**
- Sales and purchase ledger open items are in SDI Mig: X3 aged debtors £6,853,365.26 (733 items), creditors £5,588,058.58 (2,048), reconciled 17 Nov.
- Stock, orders and works orders from the same run are also in.
- **No general-ledger (nominal) balances have been loaded.** This runbook has no record of a TB load, and it isn't in Acuity's reload list.

**How the ledgers relate to the balances:**
- Each open item posts the customer or supplier control account, chosen by the customer's accounting code (STD / EU / ID), against a migration clearing account: **999100** for sales items, **999200** for purchase items (in BICY / BISY).
- So the aged debtors equal the debtors control balance, and 999100 holds the same amount the other way. Creditors and 999200 work the same way.
- The opening stock (SMR) posts the stock accounts, which the product category sets (e.g. 230000 / 230100 / 230500), against X3's stock-receipt account (to confirm with Ethan).
- When the GL opening balances go in, their debtors, creditors and stock lines must post to the **same** clearing accounts. 999100 / 999200 / stock clearing then come back to zero, which proves the sub-ledgers match the GL. Ethan / Jim to confirm, plus when and how the TB is loaded.

**Assumptions to confirm for this reload (asked of Ethan, 2 Dec):**
- **Master data:**
  - Every row names a customer, supplier and product SDI Mig already holds. Anything else is held back and listed.
  - This includes the 6 address-failed customers (MAR101 alone was £1.1m in Run 4) and the 11 FR / ES suppliers.
- **Accounting codes:** SDI Mig's customers need STD / EU / ID before the sales ledger goes in, or it all posts to one control account again. This is a field update on existing customers.
  - Claire's column T gives 279 of 303.
  - 4 merged-account conflicts and 20 unmatched are still with her. Her 2 Dec sheet came back blank.
- **SDI Mig is reset** (its Run 4 transactions removed) before the reload; otherwise everything doubles.
- **Dates:**
  - accounting date = the extract's "as at";
  - stock posted date: the same date is proposed. The runbook has both "the day loaded" (28 Oct) and "last day of the previous period" (Ethan, Run 2).
- **Stock:**
  - stock is at full Access lot cost (material + labour). Does X3 take the SMR price as the receipt cost, or its own standard (YITC, October's in SDI Mig)?
  - is FGSL stock-managed in SDI Mig now? Register 21: 451 products, £1.72m, were rejected in Run 3.
- **PHANT lines:** held back unless the S copies are loaded first.
- **Works orders:**
  - built as before: remaining quantity, all operations open;
  - Q6–Q9 (16 Nov) still open;
  - work in progress (material issued, labour booked in Access) isn't carried by the WO file, so it sits in the GL.
- **Cut-off:**
  - sales orders carry only the quantity still to deliver, so delivered-not-invoiced goods have no X3 line to invoice from;
  - purchase orders carry only the quantity still to receive, so received-not-invoiced goods have no X3 receipt to match.
  - Finance's lists (offered 18 Nov) cover go-live; for this test, note them.
- **Currency:** EUR / USD items carry Access's GBP value; X3's rate on the accounting date may differ (revaluation).
- **Left out on purpose:** 4 intercompany customers, ESD01, FSC01, IBS01; 72 employee-expense and 6 non-supplier accounts. Their rows stay out (Finance to confirm).
- **CAP500:** the £22,500 "SAVINGS" journal direction is still open with Jim.
- **Timing:** the extract runs after close of business, with Finance's Access aged reports at the same moment, and nothing posted in Access in between.

### 2 Dec, 16:30 – Menu names, full width, Rachael, Charlotte's project rule, Dave's parent part

**Portal (`add_live_orders_to_portal.py`, `--apply`):**
- **Names (James):** the Sage X3 screens now say so in the menu and the title bar:
  - Live Orders Sage X3, Prototype Orders Sage X3, Estimate → Sage X3, Commercial Invoices Sage X3, Daily Sales Sage X3, Tracker Sage X3;
  - SDI Sage X3 Search already had it.
  - The installer turns the page back to the base names, makes its usual changes, then renames. A second run finds nothing to do and never adds a label twice.
  - "reports" is left alone: the portal has its own Status Reports view with that key.
- **Full width (James: "pull across to the right to expand the column view"):** the portal's `.view` is `max-width:1180px`, so on a wide screen Live Orders stopped short. The Sage X3 sections get `max-width:none`. Tested at 1920px: the Live Orders section went from 1,180 to the full 1,672 px.
- **SDI Sage X3 Search reads Sage X3 only** (the newest read-only pull from We are SDI or SDI Mig), never Access.

**Rachael (2 Dec 14:58, LO-12):**
- WO Suggestions now has everything she needs.
- The "OS" (Shops column) question is parked.
- She'll look through the rest of Live Orders.

**Charlotte (2 Dec 15:32, "Sage Customer set up"), to take into account wherever projects come up:**
- "**Everything other than a repeat order or 'standard line' will have a project code.**" Agreed with James Ryan.
- Standard lines stay on the customer's normal account. Charlotte's 23 Nov idea of separate standard-line customers (e.g. a second account per big customer) was dropped on 26 Nov in favour of project codes.
- Still open (Selina): what counts as a project (store roll-outs and bespoke designs clearly do; a one-off order of standard goods?), and whether X3 should stop forcing a project on every order. Sage session on projects on Friday.
- **What it means here:**
  - **Prototype Orders** shows every open line with a project, so after go-live that's all non-standard work, not only prototypes. The prototype view needs the project's category (REP-14); the board already filters by category.
  - **The migration:** YA004SOHPJ gives every migrated open order line the dimension CCE = P00003 (one generic project, 23 Oct). Under this rule, is P00003 right for migrated non-standard orders? Do they need their own projects? Is a project mandatory on import? (Ethan, 2 Dec.)
  - **Reports by project** (Daily Sales, Prototype Orders) only work if project codes are used as agreed.

**Dave (2 Dec 15:00, DAVE4 / DAVE5):**
- The new message showed the problem plainly: the load expected a customer-prefixed drawing number as the part code, and Dave typed his own part code.
- **Today's rule (estimating template):**
  - the parent is the first part code in the labour block (column A, rows 63–102), else the drawing number (D5);
  - D4 is read as the description.
- **Dave asks for:**
  - the parent part to come from his part-code cell;
  - the drawing-number box to carry the SDI drawing number and revision into X3.
- **Needs:**
  - his DAVE4 / DAVE5 workbook, to see which cell and how it's labelled;
  - the X3 fields for drawing number and revision on the product. Still unanswered by Acuity: no ZSDIITM column. The product version (`majorProductVersion`) is what orders carry as the revision.

### 2 Dec, 17:00 – SDI Mig's lists pulled; suppliers added; Ethan's Run 5 list checked

- **Pulled from SDI Mig (read-only, 15:5x):** products 20,133 rows; customers 303 rows. Saved in the server's exports folder, 2026-12-02. To upload for the check: `products.csv`, `customers.csv`.
- **Suppliers:** `fields x3MasterData.supplier` lists 133 fields. The new data set `suppliers` (`x3_api.py`, on request) reads only confirmed ones:
  - `_id`, `companyName1`, `shortCompanyName`, `country.code`, `currency.code`, `isActive`;
  - `accountingCode._id`;
  - `europeanUnionVatNumber`, `vatNumber`, `siteIdentificationNumber`.
  - It also shows whether the FR / ES VAT and SIRET placeholders are what SDI Mig holds.
  - Customers' accounting code isn't in the confirmed customer field list yet: `fields x3MasterData.customer` first.
- **Ethan's Import Run 5 list (20 Nov; resent today: "ensure as many of these have been completed as possible"):**

  | File | Ethan | Where it stands |
  |---|---|---|
  | YA004BPC / BPCDL | 26 held addresses back in, 8 fixed (PER101, TEC100, TEC105, MAR101, DRE100, UNI103) | Built: `apply_run5_customer_fixes.py` (his tested lines, the CA / PT / AE / BR rules on every row, a log). Open: PT county (summary says fill it, tested lines leave it blank). Needs the Run 5 files + his two attachments |
  | YA004BPS | Real VAT / SIRET for the 11 FR / ES suppliers | Built (`apply_supplier_ids.py`, refuses placeholders); **waiting on Finance** |
  | YA004BPSC | BAL500 (FR), LKW500 (AT) bank formats | **Waiting on Finance** for the IBANs |
  | ZSDIITM | PHANT S copies, FGML | Built (`rebuild/products.py`) |
  | ZSDIITMSUP | Use the S codes | Built (`product_suppliers.py`) |
  | YA004BOM | – | – |
  | ZSDIROU2 | 1 unclear error | **Waiting on Ethan** for the details |
  | YITC | Costs for the new S products | Built (`costs.py`) |

  - All of it is master data, so with Acuity's 2 Dec scope it goes in with December's master-data exercise.
  - **Except the six customers** (the same six as the 17 Nov £1.1m): if SDI Mig doesn't hold them, their open items are held back again. Check SDI Mig's customer list; if missing, ask Ethan to load those six first.

### 2 Dec, 17:15 – Live Orders: resizable columns

- **James:** "pull across to the right to expand the column view of the columns, that needs to be expandable".
- **Built** in `live_orders_dashboard.html`, for every table on every tab:
  - Drag the right-hand edge of a column heading to widen or narrow that column; the cursor changes on the edge. Double-click the edge to put it back.
  - Widths are kept on the PC (browser storage) per table and heading, and re-applied whenever a table is redrawn (filters, refresh, Regenerate).
  - The week bands and opened rows aren't squeezed.
  - A drag doesn't count as a click.
  - The Live Orders tab says how, above the table.
- **Tested** on mock data:
  - Live Orders' Description went 220 → 440 px, stayed after a reload, and went back to 220 on double-click.
  - On WO Suggestions at 70% zoom, a 140-pixel drag gave +200 page px, as it should.
  - No page errors.
- **Deploy:** pull, robocopy, `--apply` (copies the dashboard), Ctrl + F5. Today's restart (for the menu names) covers it.

### 2 Dec, 17:45 – A scroll bar above wide tables on every Sage X3 screen; SDI Mig's suppliers and customer codes

- **James:** "for all the sage x3 screens … scroll bars top and bottom to move across the columns / attributes".
- **Built:** `sagex3/production/live_orders/topscroll.js`, served at `/api/live-orders/topscroll.js` (`live_orders_routes.py`; no data, no key). Each of the seven pages loads it with one script tag:
  - Live Orders, Prototype Orders, SDI Sage X3 Search, Estimate → X3, Commercial Invoices, Daily Sales, Tracker.
- **How it works:**
  - Any box that scrolls sideways and holds a table gets a thin bar just above it, with a grey thumb so it always shows. The two move together.
  - The bar shows only while the table is wider than its box, and follows tables as they're redrawn, filtered, resized or switched by tab.
- **Tested** on mock data:
  - Live Orders' Live Orders, WO Suggestions and Shortages tabs, and the Search page's parts, PO and SO lists, each get a bar the full width of the table.
  - Moving the bar moves the table (300 → 300), and the other way (120 → 120).
  - No page errors.
- **SDI Mig's lists (read-only):**
  - suppliers 736 rows;
  - `fields x3MasterData.customer` confirms `accountingCode { _id }`, now in the customers data set. A re-pull of customers shows each customer's STD / EU / ID as SDI Mig holds it.
- **Deploy:** pull, robocopy, `--apply`, **restart** (new route), Ctrl + F5.

### 2 Dec, 18:00 – Dave's DAVE4: the longer estimate layout; the page now stops on it

- **DAVE4.xls (kept in the scratchpad: customer estimate):** the estimating template's header is as normal (C3 Customer, C4 Description, C5 Drawing No. = DAVE4, F5 Rev = H, D6 quantity). The blocks are the **longer layout**:

  | Block | Standard layout | DAVE4 |
  |---|---|---|
  | Standard materials | rows 11–25 | rows 10–87 |
  | Wire | rows 28–35 | from row 88 |
  | Sheet steel | rows 38–48 | rows 100–141, each a made part with its own code in column A (…M) |
  | Other sheet material | rows 51–58 | rows 147–152 (…J joinery parts) |
  | Labour | rows 63–102 | rows 163–345: each operation names its part in column A (…M, …J, sub-assemblies …-101) |

- **What happened:**
  - Read as the standard layout, the page took 15 materials, no route, and as parent the first code in column A rows 63–102: A87, a customer part number.
  - So the confirm prompt expected that, and Dave typed his drawing number (D5).
  - DAVE5 was then loaded the same way: **We are SDI (test) got a 15-line BOM on that customer-numbered product, from part of the estimate.** It's test data; it can stay or be removed by hand in X3 (the portal never deletes).
- **Fixed now (`est_to_x3.py`):**
  - The template reader spots the longer layout (Sheet Steel after row 60, or Labour after row 104) and **STOPs** with the reason, so nothing partial can be loaded.
  - The parent falls back to the drawing number (D5), not a code from those rows.
  - The parent INFO line says which cell the parent came from.
  - Tested on DAVE4: STOP with the reason, parent = DAVE4. A standard template and Dave's compact estimate are unaffected.
- **To support the longer layout (with Dave):**
  1. Parent = the Drawing No. box (D5), revision = Rev (G5)?
  2. Do the made parts (…M), joinery parts (…J) and sub-assemblies (…-101) each become an X3 product with its own BOM (its sheet / board) and route (its operations), with the parent's BOM listing them? Or is everything flattened onto the parent?
  3. The SDI drawing number and revision into X3: which product fields? There's no ZSDIITM column yet (Acuity, December list). Until then the revision goes in Description 2.

### 2 Dec, 18:15 – SDI Mig's own lists, read (products, customers, suppliers)

The lists are kept in the scratchpad, `sdimig_lists/` (they hold names and VAT numbers).

- **Customers: 303.**
  - **All six that failed on addresses are in:** MAR101, TEC105, UNI103, TEC100, PER101, DRE100. Their open items (£1.12m at 4 Nov) can load this time.
  - `accountingCode._id` is a record key, different for each of the 303 customers, not STD / EU / ID. `accountingCode.localizedDescription` (confirmed by `fields`) is now in the pull, to read the code.
  - Many ROW customers have no country code.
- **Suppliers: 736** (686 GB, 18 CN, 10 FR, 7 PL, 3 US, 3 HK, 2 BE, 1 CH, 1 AT …).
  - **All 10 French suppliers are in**, so SOG500 / ECO500 / BAL500's items (≈£34k at 4 Nov) can load this time.
  - **7 carry placeholder numbers:** AGE500, AMG500, BAL500, ECO500, GRO500, SOG500, VUS500 (FR…000000…, SIRET 000000…). These are to be replaced with Finance's real numbers before go-live, never loaded to production as they are.
  - BUR500, GAL500 and ICE500 have their real FR VAT numbers.
  - **PLS500 (ES) is not in SDI Mig:** anything on it is held back.
  - LKW500 (AT) is in, with no VAT number.
- **Products: 20,133:** RAWML 8,248, FGSL 4,651, PHANT 3,775, FGML 3,459.
  - **No PHANT S copies** (expected: master data is December's). PHANT lines can't load, so tonight's build runs with `--hold-phant` and lists them, unless Ethan says otherwise.
  - Whether FGSL is stock-managed isn't in this data.
- **For tonight's build:** `run_transactions.py --x3-lists <scratchpad>/sdimig_lists --target "SDI Mig" --hold-phant`.

### 2 Dec, 18:30 – SDI Mig's customer accounting codes don't all match Finance's list

- **What the code holds:** `accountingCode.localizedDescription` gives the code:
  - "Customer - Assigned" (ID): 180 customers;
  - "Customer - Unassigned" (STD): 121;
  - "Customer - Assigned EUR" (EU): 2.
  - All 736 suppliers are "Supplier Standard".
- **Against Finance's list** (Claire's column T, as in the 17 Nov workbook): 239 the same, **40 different**, 4 to choose, 20 not on her list.
  - The 40 are all STD in SDI Mig: 25 that Finance has as ID and 15 that Finance has as EU. Only 2 of the 21 EUR customers are on EU.
  - **12 of the 40 had open balances at 4 Nov: £853,134.64**, the largest TEC103 at £438,634. Loaded as they are, these items post to the wrong debtors control account.
- **Workbook for Claire:** `scratchpad/acccod/Customer_accounting_codes_Sage_vs_Finance_2Dec.xlsx`, private (names and balances), with tabs Different / To choose / Not on your list / All 303.
- **Ask:**
  - Claire confirms the 40, chooses the 4 and codes the 20.
  - Ethan sets the agreed codes on SDI Mig's existing customers before the sales ledger goes in. It's a field update, the one master-data change this reload needs.

### 2 Dec, 18:45 – Tonight's extract for the SDI Mig transaction reload: six scripts, not nine

- **Needed** (Acuity reload transactions only; the master extracts still feed the Access → X3 product code map and the BOM / route files the chain checks against):
  1. `sql/add_new_accounts_to_xref.sql` (changes only `migration.*`);
  2. `sql/views_v2.sql` (changes only `migration.*`; carries the 17 Nov sign fix and the BISY document numbers);
  3. `rebuild/sql/extract_products.sql`;
  4. `rebuild/sql/extract_routes.sql`;
  5. `rebuild/sql/extract_transactions.sql`;
  6. `sql/bins_and_delivery.sql`.
- **Not needed tonight** (master data, December's exercise): `extract_accounts.sql`, `product_suppliers_v4.sql`, `branch_addresses.sql`.
- **Run 5 BPC / BPS files no longer needed for this run:** `run_transactions.py` reads only their account codes. When they aren't supplied, it now takes the codes from the target's own lists (`<run>/ref/x3` or `--x3-lists`), which are what SDI Mig really holds, and says so in the run summary.
- **Build:**
  - `rebuild/run.py <run>` (products, BOMs, routes, for the code map);
  - then `run_transactions.py <run> --x3-lists <SDI Mig lists> --target "SDI Mig" --hold-phant`.

### 2 Dec, 19:00 – Estimate → X3: blocks found by their headings, not row numbers (James)

- **James:** "we have to match the data based off other indicators as the rows won't always match a standard layout of row numbers".
- **`est_to_x3.template_blocks`:** each block of the estimating template is found by its heading in column C and runs to the next heading, skipping the column-heading row under it:
  - Standard Materials, Wire, Sheet Steel, Other Sheet Material, Total Material Cost, Labour, Total Labour Cost.
  - The columns within each block are the template's (checked on DAVE4: materials H/K/L/M, wire E/F/G/H/K, sheet steel E–M, other sheet D–M, labour C/D/G/H/I/L).
  - If any heading is missing, or they're out of order, the standard rows are used as before (11–25, 28–35, 38–48, 51–58, 63–102).
  - A new INFO line says which rows were read and how.
- **The row-number check (17:45) is replaced by an indicator:** codes in column A of the sheet steel, other sheet and labour rows. More than one code means the estimate builds several parts, each with its own operations, and it STOPs until Dave agrees how they go into X3. The parent is then the drawing number (D5), not a sub-part's code.
- **DAVE4 now reads:** standard materials 11–87, wire 90–97, sheet steel 100–144, other sheet 147–158, labour 163–345.
  - 49 material lines and 167 operations, where before it read 15 and 0.
  - STOP: "builds 74 parts".
  - Two real points for Dave:
    - H65 has a part code but no quantity;
    - 167 operations is more than X3's 150 per route. One route for the whole job can't hold them, which points to each made part having its own route.
- Single-part estimates in any layout length now read whole.

### 3 Dec – Selina: two "deferred" sales orders with negative lines (10017141, 10017198); projects (Jim)

**Selina:** "a couple of deferred sales orders in Access SC … negative value lines and this is not something Sage allows. Is it possible for you to migrate one standalone order … 10017141 and the other one is 10017198".

- **What the migration does today (`vw_SOH_V2`, `populate_guides.py`):**
  - It takes a line only if it has something outstanding, has status blank, B or H, and has a part and a customer with a Sage account.
  - **If "deferred" is another status, the order isn't migrated at all.**
  - A **negative quantity** isn't outstanding, so the view drops it without a word.
  - A **negative price** is held back ("a credit on an order, which X3 needs as a credit note") and listed on the Held back tab. It was 4 SO lines and 1 PO line in Run 4; "SDI to decide" is still open.
- **`sql/check_orders_for_selina.sql` (new, read-only; tonight after `views_v2.sql`):** for the listed orders it gives three grids:
  - LINES: every Access line, with what the migration does with it and why;
  - VIEW: exactly what goes into YA004SOHPJ;
  - ALL: every column, to see how Access marks "deferred" rather than guess it.
- **Then:** the two orders are built through the same chain as tonight's run (the SOH grid narrowed to these orders), giving a standalone YA004SOHPJ for them plus a one-page "Access line → Sage" for Selina.
  - Either James imports it by hand into **We are SDI** (Usage → Imports, YA004SOHPJ), or Selina sees the orders in SDI Mig after Acuity's reload.
- **Ways to carry a negative line (for Selina / Finance to choose):**
  1. leave it off the order and raise a credit note when invoicing;
  2. take it off the price of another line on the same order;
  3. a separate deferral item agreed with Finance.

**Projects (Jim Hildreth / Selina, 3 Dec):**
- Jim: a project code could be held on every product, and the SO line would inherit it.
- The reply on the thread prefers a **"default" project code** for these (standard) orders, checked and updated every time an order is entered, because inheriting from the product leaves more room for human error. To talk through at the projects session.
- This fits the migrated open orders carrying one default project (P00003, Ethan question 6).

### 3 Dec – Published; Jira brought up to date; email to Sue (Customer Services) on Search and Daily Sales

- **Published (James, 3 Dec):** pull + robocopy, so the server now has:
  - Estimate → X3's heading-based blocks;
  - `check_orders_for_selina.sql`.
- **Jira:**
  - SCRUM-362: the 2 Dec reload work (SDI Mig list check, six scripts, ledgers vs GL, accounting codes);
  - SCRUM-335: heading blocks live;
  - SCRUM-376: the script published;
  - SCRUM-375 / SCRUM-348: the Sue email.
- **Email to Sue Rogers (drafted):** a short guide to SDI Sage X3 Search and Daily Sales Sage X3, with use cases for Customer Services. It says where the guides are: the 📖 User guide button on each screen, plus the two PDFs attached from `sagex3/user_guides`.
  - **Daily Sales is Finance only** (passcode; it shows sales by customer and the estimated rebates). So the email:
    - asks Sue to leave Finance inputs alone;
    - says the passcode comes from James in person.
  - James to confirm she should have it (and Charlotte's OK, as for Selina) before giving it.
- **Second, short email to Sue (drafted):** the Tracker (http://10.0.0.5:8071/#tracker) for the open issues.
  - Customer Services' 54 questions: 10 answered, 4 in progress, 40 open. Sue raised 17 of them: 6 answered, 1 in progress, 10 open.
  - How she can find them: Group "Customer Services - questions" and Status "Not done". Search doesn't cover "raised by".
  - How she can update them: her name first, then click an item; ＋ New item for new questions.
  - It also asks whether the Search screen's Sales orders list answers CSQ-03 and CSQ-13 (what's left on an order). They're only marked answered if she agrees.
- **Third, short email to Sue (drafted):** Prototype Orders Sage X3. It covers:
  - where it is, and that it's test data until go-live;
  - Regenerate vs Refresh;
  - four use cases:
    - a customer asks about a prototype job;
    - what needs chasing (the red tiles);
    - recording an agreed action;
    - a project's invoices and deliveries.
  - Excel, and the 📖 User guide button, with `Prototype_Orders_how_to.pdf` attached.

### 3 Dec – Claire's sign-off files and emails (12–17 Nov) checked again against this reload: two gaps

- **Files:** all five uploads are byte-for-byte the files already read on 2 Dec (`Finance_Customer_Accounting_Codes`, `YBALAGEHIST_18` debtors, `YBALAGEHIST_19` creditors, and our own 17 Nov workbook twice). Nothing new in them.
- **Covered by the drafted Ethan / Claire emails or the build:**
  - "assigned" = invoice discounting, and column T (ACCCOD: the 40 differing, the 4 merged, the 20 missing);
  - credits (the sign fix: negative invoices load as credit notes; payments on account);
  - running the Access reports at the same moment as the extract;
  - Sage summary-by-account reports;
  - the six address-failed customers (now in SDI Mig);
  - the FR / ES suppliers (PLS500 not in SDI Mig);
  - the creditor item dated 2 Nov (after the accounting date: the accounting date is now the extract date);
  - CAP500;
  - document numbers (1 Dec).
- **GAP 1: the new accounts from 18 Nov aren't in SDI Mig.**
  - The five late-October invoices (AFB01's is the one Claire asked about) were missing because their accounts had no Sage code. That was fixed in our cross-reference on 18 Nov (`add_new_accounts_2026-11-18.sql`), so they're in the extract.
  - But their Sage customers (ALF100, MUN100, TOP103, BRI101, KOM100, INN102, LMB100, …) are Run 5 accounts. **SDI Mig holds 303 customers, the pre-Run 5 count (Run 5: 335). None of those 7 is there.** In a transactions-only reload, their items are held back again:
    - 7 customers with open items, £97,961.53 at 18 Nov;
    - 15 customers with open SO lines only.
  - Suppliers: SDI Mig has 736 (Run 5's file 741). Most new codes are there; CON505 isn't. The build lists any that are missing.
  - **Ask Ethan** whether the 32 new customers (YA004BPC / BPCDL) and the 35 new suppliers are in SDI Mig, and if not, to load them before the ledgers, with the accounting-code update. **Tell Claire** that otherwise they're listed as held back.
- **GAP 2: employee expense accounts.**
  - The 2 Dec assumptions and the Claire draft say "72 employee-expense accounts stay out". That's out of date.
  - On 18 Nov the **18 with open claims (~£4.4k)** were added as suppliers so creditors reconcile 100% (Claire to confirm). Only the **56 with nothing open** stay out.
  - Claire's point 5 is corrected.
- **Also for Ethan:**
  - YBALAGEHIST's reference date to be the extract date. On 12 Nov it was 31 Oct against a 4 Nov extract, which caused most of the timing confusion.
  - The import log for any rejected row.
- **Minor:** Claire's copy of the workbook is the draft wording "all 20 payments on account". It's 18 of 20 (the other 2, £5,069.40, were entered after the extract). The totals are unchanged.

### 3 Dec – The 2 Dec 18:51 extract: script 1 removed the 18 Nov accounts; re-extract needed

- **The extract ran** (James, 2 Dec, "as at" 2026-12-02 18:51:37):
  - customer open items: 843, £8,815,011.55 gross / £8,739,502.93 net;
  - supplier open items: 2,066, £6,473,838.76 gross;
  - stock: 8,363 lots, £4,614,649.59;
  - open SO lines 3,829 and open PO lines 917; works orders 686.
- **But the CHECK lines weren't 0:**
  - dropped for want of a Sage account: SOH 66 lines, POH 8 lines, BICX 9 items, BISX 34 items;
  - "new accounts in the cross-reference" read 86 / 83, not 118 / 118.
- **Cause: `sql/add_new_accounts_to_xref.sql` (script 1).**
  - It began each table with `DELETE ... WHERE MATCHED_BY = 'new account'`, then re-added only its own 86 / 83 (27 Oct) accounts.
  - The 18 Nov accounts (`add_new_accounts_2026-11-18.sql`, 32 customers / 35 suppliers) carry the same label, so they were deleted. Their items and orders were dropped, including the late-October invoices Claire asked about.
  - This is the danger the 18 Nov note warned of. Script 1 should not have been on the 2 Dec list without the 18 Nov script after it.
  - Only SDI's own `migration.*` tables were affected; no Access data.
- **Fixed:**
  - Script 1 is now **insert-only** (no DELETE). Its checks read 86 / 83, or 118 / 118 with the 18 Nov accounts.
  - The run list adds **1b. `add_new_accounts_2026-11-18.sql`** (insert-only, re-adds the 32 / 35).
  - `extract_transactions.sql` has a new **DROPPED** grid: every dropped item and order line, with its Access account, reference and amount. RUN_SUMMARY.md lists it by account, for the reconciliation walk. Tested on made-up rows.
- **Other checks on the 2 Dec extract:**
  - Every customer and supplier code in BICX / BISX / SOH / POH is in SDI Mig's own lists. Nothing would be held back on accounts, except that the 18 Nov accounts weren't in the extract at all.
  - Products, BOMs, routes and costs built cleanly:
    - 19,438 products (PHANT 3,492, 243 S copies);
    - 31,878 BOM lines;
    - 33,149 operations (3 routes over 150);
    - 2,420 products at zero cost (194 of them stocked).
  - The transaction build stops for want of Marc's X3 location list (the 22 Oct spreadsheet). The copy in the scratchpad is a test mock.
- **So the 2 Dec extract isn't the sign-off run:**
  1. it's missing the 18 Nov accounts' items;
  2. Finance didn't run the Access aged reports at the same moment (the emails hadn't gone).
  - It stays as the **dry run**: build all six files from it once Marc's list is in, to find anything else before the real extract.
- **Re-extract, at a moment agreed with Finance**, in this order:
  - 1 (insert-only), 1b (18 Nov accounts), 2 `views_v2`, 3 products, 4 routes, 5 transactions (CHECK dropped = only the accounts left out on purpose; DROPPED grid reviewed), 6 bins;
  - 7, Selina's orders, optional.
- **Before the build:** SDI Mig's customer, supplier and product lists are pulled again (after Ethan's reset, new accounts and accounting codes), so the hold-back check reflects what's really there.
- **Finance's reports, from the same run (James: "can we not run these?"):** `extract_transactions.sql` now also gives four new grids:
  - **AGEDDR / AGEDCR:** Access's aged debtors and creditors "with transactions". Every open item on every account, with its Sage code where it has one, the reference, Access number, date, due date, currency amount and GBP.
  - **STOCKVAL:** the stock valuation by warehouse, with lots, quantity and the cost split (material / labour / overhead / other / full).
  - **NLTABLES:** the names of tables that look like a nominal ledger.
  - Being in the same run, there's no timing difference at all.
  - **The trial balance can't be built yet.** Access's nominal-ledger table and column names aren't confirmed (and aren't guessed). NLTABLES finds them, then a TB grid is added from the confirmed names. Until then, Finance gives the debtors control, creditors control and stock balances.
  - **Still worth one Access-screen print** of the aged debtors and creditors at the same moment, by James or Finance:
    - debtors: the SQL matched Access's report on 4 Nov, with every difference explained;
    - creditors: the £859k "timing" was never proven. One matching print proves the SQL is Access's report.

### 3 Dec – What can't be extracted or loaded in this reload (from the 2 Dec extract vs SDI Mig's lists)

These are previews: products were matched by the V7 code rule, not the build's full code map. The dry-run build gives the exact figures.
- **Products SDI Mig lacks:**
  - SO lines 58 (~£623k);
  - PO lines 69 (~£416k);
  - stock lots 24 (~£51k);
  - works orders 15.
  - Held back and listed. They are new or changed products since October, for December's master data, unless Ethan adds them first.
- **PHANT products** (no S copies in SDI Mig):
  - **works orders 427 of 686**;
  - SO lines 102 (~£324k);
  - stock lots 205 (~£40k).
  - Held back with `--hold-phant`. The works orders are the big one. Ask Ethan whether the S copies can be loaded before this reload.
- **Order lines with a negative price:** SO 21 lines, PO 1 line. Held back: X3 needs a credit note. **Much larger in value than Run 4's 4 lines.** The value is kept out of this file (credits / rebates are finance only). Finance and Selina to decide.
  - **Selina's two orders are in the extract** (status blank, so "deferred" isn't an Access status):
    - 10017141: 19 lines, one negative (CUST-BOP);
    - 10017198: 2 lines, CUST-DESIGN negative and DESIGN positive, of the same amount.
  - The negative lines are held back and the rest load. `check_orders_for_selina.sql` isn't needed.
- **Accounts:**
  - the 18 Nov accounts, if SDI Mig doesn't get them;
  - those left out on purpose;
  - the Spanish supplier PLS500.
- **Not in Access, or not in any of the six files:**
  - the trial balance (table names not yet known);
  - delivery addresses on orders (Access has none on the order or line; multi-drop not recorded);
  - work in progress on open works orders (stays in the GL);
  - delivered / received but not invoiced (Finance accruals);
  - works order history (operations done, Access WO number, SO link, made to date: Q6–Q9 open).
- **`scripts/access_finance_reports.py` (new):** builds Finance's three Access reports from the extract (the AGEDDR, AGEDCR, STOCKVAL and SMR grids), as at the extract's own "as at" time:
  - `Access_Aged_Debtors_with_Transactions_<date>.xlsx`: Read me, Summary by account, and Transactions (Access's layout: account, items, total);
  - `Access_Aged_Creditors_with_Transactions_<date>.xlsx`: the same for suppliers;
  - `Access_Stock_Valuation_<date>.xlsx`: Read me, By warehouse (material / labour / overhead / other / full), and Lots.
  - Written to `<run>/finance_reports/`. They are private (names and balances), never in git.
  - **Ageing follows Access exactly, read off Claire's 4 Nov reports:**
    - by item date, in bands of 0–29, 30–59, 60–89 and 90+ days (Access heads them "Up to 30 / 31 to 60 / 61 to 90 / Over 91");
    - payments, credit notes and credit adjustments go in Unallocated Credits (suppliers: payments, credit notes and debit adjustments go in Unallocated Debits);
    - Balance = the four ages less Unallocated.
  - **Tested on Claire's 4 Nov Access reports** (821 debtor and 2,691 creditor items fed through as AGEDDR / AGEDCR). Every figure matches to the penny:
    - debtors £7,876,626.13 (3,883,932.05 / 1,786,490.95 / 1,042,862.64 / 1,433,882.86; unallocated 270,542.37);
    - creditors £6,483,733.01 (1,996,857.57 / 2,007,253.46 / 2,086,366.63 / 1,320,697.13; unallocated 927,441.78).
  - **Differences from Access's print:** no Period or Gross column, and the Access no. is the internal number, not the Audit No.
  - **Run it after tonight's extract:** `python scripts/access_finance_reports.py <run>`. Send the three files to Claire, and save them with the run.
- **PHANT works orders: the S copies don't cover them.**
  - Run 5's S-copy rule makes an FGML copy only for a PHANT that is stocked, bought or sold (`products.py`).
  - Of the **368 PHANT parts with open works orders (427 WOs), only 64 have an S copy.** So loading the S copies would not let most of these works orders load.
  - They are sub-assemblies Access makes on their own works orders.
  - **Question for Ethan (and production):**
    - (a) give PHANT parts with open works orders an S copy too, so their WOs load against it; or
    - (b) leave these WOs out, because X3 makes a phantom inside its parent's works order.
  - Not changed until answered.
- **For Ethan:** `scratchpad/ethan3dec/Products_to_set_up_before_the_SDI_Mig_reload_3Dec.xlsx` (private: part codes, descriptions). It has two lists:
  - Not set up: 116 products;
  - PHANT parts: 469, with their S copy where there is one.
  - Each list shows the WO / SO / PO / stock lines and values on each part. From the 2 Dec trial extract.
- **Finance's reports aren't at the same moment as ours (James, 3 Dec: "account for any timing differences / client differences or other population differences"). `scripts/compare_access_reports.py` (new)** matches Finance's Access aged report (saved to Excel) against ours, item by item: account + type + reference + date, with repeated references paired by amount. Every difference goes into one group:
  - **Timing:** new since the earlier report / cleared since the earlier report / amount changed (part paid or allocated);
  - **Client:** the same item on a different account;
  - **Population:** a whole account on one report only (a filter on Access's report, or nothing open on one side).
  - It writes `Compare_<kind>_<date>.xlsx` with four tabs:
    - Read me, which includes Finance's report filters;
    - Walk: Finance's total → each group → our total, with a check line that must be 0.00;
    - By account;
    - Differences.
  - `--finance-time` says which report came later (default: ours).
  - **Tested on Claire's 4 Nov reports:**
    - identical copies (821 / 2,691 items) give 0 differences and a check of 0.00;
    - a changed copy (one account dropped, items cleared, part paid, moved, new, plus an account on one side only) has every item classed correctly and the walk ties to 0.00.
  - **Stock valuation:** Finance's Access stock valuation layout hasn't been seen yet. It will be compared by part (and lot) once one arrives.

### 3 Dec, 10:41 – Finance's three reports from Access; two bugs found and fixed (credit notes loading as invoices; stock lots)

- **The three reports** (James ran `access_aged_debtors / _creditors / access_stock_valuation.sql` at 10:41–10:43; private, in `scratchpad/finance_reports_3dec/`):
  - **Debtors:** 87 accounts, 854 items, balance **£8,437,843.26** (ages 3,614,382.14 / 2,934,451.07 / 641,955.73 / 1,379,823.43; unallocated credits 132,769.11).
  - **Creditors:** 275 accounts, 2,105 items, balance **£5,405,109.50** (ages 1,257,461.87 / 2,038,348.45 / 1,433,291.72 / 1,251,093.44; unallocated debits 575,085.98).
  - **Stock:** 11 warehouses, 8,329 lots: material £4,590,708.74, labour £15,669.40, **full cost £4,606,378.14**.
  - Each workbook has a cover page (Summary) with the headline figures and notes, the account / warehouse tabs, and the detail. They print landscape at one page wide.
- **Access holds credit-type items as positive open amounts:** payments, credit notes and credit adjustments (for suppliers, debit adjustments too). The type gives the sign; Access's own aged report shows them as credits.
  - Today: debtors PAY 11 and CRN 3; creditors PAY 26 and CRN 3, all positive.
  - The report now signs them as Access does. The comparison does the same.
  - Re-tested on Claire's 4 Nov reports, fed in Access's stored sign: still to the penny.
- **BUG (since 17 Nov): positive credit notes went into BICY / BISY as invoices.**
  - The 17 Nov sign fix also said "CRN with UNALLOCATED > 0 → MINV", but every normal credit note is positive.
  - In the 2 Dec extract this affected 2 customer credit notes and 4 supplier credit notes.
  - **Fixed in `sql/views_v2.sql`** (and the older `export_new_accounts_orders_invoices.sql`):
    - INV < 0 → MCRN;
    - CRN or PAY < 0 → MINV (a refund or reversal);
    - otherwise CRN → MCRN and PAY → MREC / MPAY as before.
  - **Script 2 (`views_v2.sql`) must be run again before the sign-off extract.**
- **Stock view:**
  - `vw_SMR_V2` joined the part master (ASC_PMA_TBL) to each lot, so a part held twice there would load its lots twice.
  - At 10:43 the view gave 8,335 lots (£4,608,964.29) against 8,329 (£4,606,378.14) counted straight from the lot table. Part of that may be stock booked in between, as the queries ran a moment apart in the working day.
  - **Fixed:** the view takes one part-master row per part (OUTER APPLY TOP 1).
  - The stock valuation script now lists lots straight from the lot table (LOTS grid), so its two tabs always agree.
  - **Check on the sign-off extract** (after hours): the SMR lot count must equal STOCKVAL's.
- **3 Dec: the three reports were SENT to Claire** (James). Next steps:
  - When her Access reports come back, run `compare_access_reports.py` for debtors and creditors. Every difference is classed as timing, client or population, and the walk must tie to 0.00.
  - Before the sign-off extract: pull, robocopy and re-run script 2 (`views_v2.sql`: the credit-note and stock fixes), then script 5.

### 3 Dec – The five files can be built without Marc's location list; dry run on the 2 Dec extract

- **`run_transactions.py --without-stock` (new):**
  - Marc's X3 location list is needed only for YA004SMR (bins → X3 locations).
  - Without the list, the build makes the other five files and leaves SMR out. The run summary says so in bold.
  - Re-run with the list in `<run>/ref` to make the stock file.
- **`populate_guides.py`:**
  - A ledger item dated after the accounting date (the extract date) no longer stops the build. It keeps its amount and moves to the accounting date, so the ledger still equals Access, and each one is named in the fixes.
  - On 2 Dec this was one supplier credit note keyed for 12 Dec, described "Date Error" (Access no. 71254, £2,056.17); it had cleared by 3 Dec.
- **Dry run** (2 Dec 18:51 extract, `--target "SDI Mig" --hold-phant --without-stock`). The whole chain ran; nothing failed.

| File | Rows | Held back | Why |
|---|---|---|---|
| YA004BICY | 843 | 0 | |
| YA004BISY | 2,066 | 0 | |
| YA004POH | 849 | 68 | 67 product not in SDI Mig; 1 negative value |
| YA004SOHPJ | 3,649 | 180 | 102 PHANT; 57 product not in SDI Mig; 21 negative value |
| YA004MFG | 214 | 472 | 406 PHANT; 39 nothing left to make; 14 product not in SDI Mig |

- **Not for loading:**
  - this extract has the credit-note bug (from the old view);
  - it is missing the 18 Nov accounts' items;
  - no Finance reports were taken at its moment.
- **The files to upload** come from the fresh extract: 1b, 2 (the fixed views), then 5 and 6 at the sign-off moment. Build with `--without-stock` until Marc's list is in.
- **Stock locations without Marc's list (James: "do we have the old stock bin locations?"):**
  - We have Access's bins (script 6, `bins_and_delivery.sql`), but not the X3 locations they map to.
  - **SDI Mig's own stock holds every X3 location Run 4 loaded into, from Marc's list.** `run_transactions.py` now takes the X3 locations from `<run>/ref/x3/stock.csv` (`x3_api.py pull stock --env mig`) when Marc's list isn't there:
    - exact matches map;
    - the rest go to A001 and are listed by map_bins;
    - the run summary says the locations came from the target's stock.
  - **The pull must be taken BEFORE Ethan resets SDI Mig**, or its stock (and the locations in use) is gone.
  - Tested with made-up locations: the stock file built (8,135 lots; 205 held back as PHANT, 23 as products not in SDI Mig).
  - Marc's full list replaces this when it comes.

### 3 Dec, afternoon – The cut-off stays at 2 Dec 18:51 (James); what that means

- **James:** last night's extract (2 Dec 18:51:37) *is* the cut-off. The outputs re-uploaded this afternoon are byte-for-byte last night's.
- **The three problems found today, against that extract:**
  1. **Credit notes typed as invoices:** put right in the build. `run_transactions.py --fix-credit-notes` re-types each row whose Access type is CRN (MINV ↔ MCRN). On the 2 Dec extract: **6 re-typed (2 customer, 4 supplier)**. No re-run needed.
  2. **The 18 Nov accounts' items aren't in the extract** (script 1 had removed their codes). Sized from the 3 Dec 10:41 reports:
     - **suppliers:** 15 accounts, 27 items, ~£56,296. 31 of the 35 suppliers are in SDI Mig, so these would otherwise load;
     - **customers:** 5 accounts, 6 items, ~£87,927. None of the 32 is in SDI Mig, so they would be held back anyway.
     - Listed as a known difference unless a top-up or re-extract is agreed.
  3. **Possible doubled stock lots** (part-master join): can't be checked from that extract. At most a handful of lots; it shows in the stock reconciliation.
- **New: accounts opened since 18 Nov, with no Sage code at all** (3 Dec 10:41):
  - customers EUL03, KUL02, TIE20: 3 items, ~£10,707;
  - suppliers CBE01, DJE01, DWE02, LIA01, LTE01, MAL01, TTE01: 7 items, ~£1,574 (probably staff expense claims).
  - These need Sage codes and adding to Sage, like the 18 Nov ones.
- **Build from the 2 Dec extract:** `run_transactions.py <run> --x3-lists <SDI Mig lists> --target "SDI Mig" --hold-phant --fix-credit-notes`.
  - Add `--without-stock` until SDI Mig's stock locations (`stock.csv`) or Marc's list are in `<run>/ref` (`ref/x3/stock.csv`).
- **Finance reports:** Claire's and ours (3 Dec 10:41) are a later moment than the cut-off. The comparison classes the differences as timing.

### 3 Dec, late afternoon – Five files go now; stock waits for Ethan (James: "we're miles behind")

- **The five load files are ready**, from the 2 Dec 18:51 cut-off with `--fix-credit-notes` and `--without-stock`. They're in `scratchpad/runs/2026-12-02/out`: the .xlsx with Held back tabs, the .txt load files, and RUN_SUMMARY.md.

| File | Loads | Held back |
|---|---|---|
| YA004BICY | 843 | 0 |
| YA004BISY | 2,066 | 0 |
| YA004POH | 849 | 68 |
| YA004SOHPJ | 3,649 | 180 |
| YA004MFG | 214 | 472 |

- **Stock (YA004SMR) left for now:**
  - the SDI Mig stock pull came back empty (no rows: SDI Mig holds no stock now);
  - Marc's location list isn't to hand.
  - Ethan is asked for the current X3 location list. SMR is built from the cut-off as soon as it's in, or from We are SDI's stock locations (`x3_api.py` exports_UAT stock.csv).
- **Before the ledgers go in:**
  - Acuity reset SDI Mig's earlier transactions;
  - the customer accounting codes are set.
- **Load order:** BISY, BICY, POH, SOHPJ, MFG.
- **The five load files checked (James: "are those with all the fixes for special characters?"):**
  - Ethan's character rule ran on every file (chain log: text and reference fixes on each file).
  - A scan of the five .txt load files finds only letters, numbers, `- _ .`, spaces and the `;` separator.
- **What's held back, and its value** (2 Dec cut-off):
  - **POH, 68 lines:**
    - 67 lines on products not in SDI Mig, £413,412.47;
    - 1 negative line, −£206.61.
  - **SOHPJ, 180 lines:**
    - 102 PHANT, £324,461.57;
    - 57 products not in SDI Mig, £632,551.70;
    - 21 negative-value lines, −£1,045,766.70 (credits on orders; finance only).
  - **MFG, 472 works orders:**
    - 406 PHANT;
    - 39 nothing left to make (fully made, not closed in Access);
    - 14 products not in SDI Mig;
    - 12 with no BOM on code 10, 1 with no route.
  - **Reconciliation:**
    - orders aren't ledger balances, so none of this changes debtors, creditors or stock. BICY / BISY hold nothing back;
    - the order book reconciles with every held line named and valued.
- **Email to Ethan with the five files drafted** (3 Dec):
  - every exclusion and why: PHANT parts, products set up since October, negative-value lines, works orders with nothing left to make or no BOM / route;
  - stock held back, with the questions it waits on: the location list, the stock date, cost vs standard, PHANT stock, the FGSL question;
  - SDI on standby to build YA004SMR from the same cut-off once answered.
  - It doesn't give the value of the negative order lines (finance only) and doesn't say SDI Mig's contents were read.

### 3 Dec – SENT to Ethan (cc Marc, Jim): the five transaction files, cut-off 2 Dec 18:51; stock on standby

- **Sent by James:**
  - YA004BISY (2,066), YA004BICY (843), YA004POH (849 / 68 held), YA004SOHPJ (3,649 / 180 held), YA004MFG (214 / 472 held);
  - each as a spreadsheet (Held back and Re-dated tabs) and a .txt load file, with RUN_SUMMARY.md.
- **The email:**
  - **Before loading:** reset SDI Mig; set the accounting codes. Load order BISY, BICY, POH, SOHPJ, MFG.
  - **Every exclusion and why:**
    - PHANT parts;
    - products set up since October;
    - negative-value order lines (count only);
    - works orders with nothing left to make, or with no BOM / route on code 10.
  - **The 18 Nov accounts:** a separate file once they're in SDI Mig.
  - **Stock held back on five questions:**
    - the location list;
    - the stock date;
    - lot cost vs standard cost;
    - PHANT stock (205 lots);
    - FGSL.
    - SDI is on standby to build YA004SMR from the same cut-off.
  - **After the load:** aged reports with the reference date 2 Dec, and the import logs.
- **Where the files are:** `scratchpad/runs/2026-12-02/out/` (run folder `runs/2026-12-02`: `extract/` the SQL outputs, `ref/` bins and SDI Mig lists, `out/` the files and RUN_SUMMARY.md, `work/chain.log`).
  - Private (names): kept out of git. James has them from the chat.
- **Next:**
  - Ethan's answers: reset done, codes set, stock questions, PHANT, the 116 products, the 32 / 35 accounts;
  - then the load;
  - then Sage's aged reports, reconciled with `compare_access_reports.py` and the 2 Dec extract;
  - build SMR when the stock answers are in.
- **Order dates and the load day (3 Dec):**
  - The files sent move overdue required / expected dates to **04/12/2026** (`--required-date` defaults to the day after the build). X3 rejects past dates (Run 2: POH expected dates and SOHPJ DEMDLVDAT).
  - **If Acuity load after 4 Dec, ~4,086 lines would fail** (3,928 SOHPJ, 158 POH).
  - A rebuild with a fixed later date (18 Dec) was tried and set aside. It also moves orders genuinely due 4–17 Dec (316 POH and 348 SOHPJ lines would get a wrong date). BICY, BISY and MFG were byte-identical.
  - **Rule:** POH and SOHPJ are regenerated **on the load morning** with `--required-date <load day>`, from the same 2 Dec extract; only the overdue dates change. BICY, BISY and MFG don't change.
  - Ethan has been asked for the load date. `out/` = as sent; `out_try_18Dec/` = the set-aside rebuild.
- **3 Dec – SENT to Ethan: order dates and the load day.**
  - The files move overdue dates to 04/12/2026; loading after the 4th would reject ~4,086 lines.
  - Asked: **when will you be loading?** SDI regenerates YA004SOHPJ and YA004POH that morning from the same 2 Dec cut-off, with the load day as the date. Only overdue lines move.
  - BISY, BICY and MFG stand as sent.
  - Asked Ethan to make sure December is open in SDI Mig (ledgers dated 02/12/2026).
  - **On the load morning:**

    ```
    run_transactions.py <runs/2026-12-02> --target "SDI Mig" --hold-phant --without-stock --fix-credit-notes --required-date <load day yyyymmdd>
    ```

    Then send only the new YA004POH and YA004SOHPJ.
- **3 Dec – Claire update NOT sent (James: "we leave Claire out of it for now").** A short update was drafted and is held until the load. It covers:
  - the cut-off is 2 Dec 18:51;
  - the 3 Dec 10:41 reports are a later moment, so differences are classed as timing;
  - stock isn't in this load;
  - the 18 Nov accounts' items aren't in this load (~£56k suppliers, ~£88k customers);
  - 3 customers and 7 suppliers opened since 18 Nov have no Sage code.
  - Claire's outstanding asks from the 3 Dec morning email are unchanged.
  - **Send Finance the reconciliation after the load,** with these points in it.
- **3 Dec – Ethan loads today (James).** The files' replacement date for overdue orders is 04/12/2026, which is still in the future today, so **POH and SOHPJ stand as sent**. No regeneration unless the load slips past 3 Dec.
- **After the load:**
  - Ethan's import logs: every rejected row is explained and fixed at source;
  - Sage's aged debtors / creditors (reference date 2 Dec) reconciled against the loaded BICY / BISY and the 2 Dec extract;
  - then the walk to Finance's 3 Dec reports (timing).

### 3 Dec – Rachael (Live Orders): reserved capacity, capacity charts on the Overview, available hours she can change

- **Rachael, 11:58:**
  - Production "reserve" capacity on the plan for upcoming jobs, so everyone sees what's pencilled in. Simon and Rachael had thought of a "reserved capacity" works order with notes.
  - She asked for her **capacity charts** (metal and joinery; none for acrylics) on the Overview. They'd be **live from Live Orders**, with **available hours she can change** (holidays, sickness, breakdowns) and the **contingency hours** on bench and welding.
  - She'd like a proper conversation.
- **What exists:**
  - the Overview's "Hours still to do, by week and shop" (route hours on open WOs by due week; overdue counts this week);
  - the workbook's Work-centre load tab (hours per X3 work centre per week).
  - X3 WO operation lines (`wo_operations`: expected work centre, set-up / run time, completed quantity) are in the API data sets, so the load can use each WO's own open operations.
- **Missing:**
  - capacity (available hours per shop / work centre per week, editable);
  - reservations.
- **Advice:** no dummy WO in Sage. It would be read as real work and real material demand (PO Suggestions, WO Suggestions, MRP, WIP), and needs a product with BOM / route. Reservations should be kept by the portal like the notes: job, customer, shop / work centre, hours, week, who, notes. They show as a separate "pencilled in" band on the capacity chart until the real WO exists.
- **Proposed:**
  - a Capacity view with load vs capacity per week for Metal and Joinery (and Acrylics when wanted);
  - stacked bars of hours to do plus reservations, with an available-hours line;
  - an editable available-hours table (standard week plus exceptions);
  - contingency on bench and welding.
- **Needed:**
  - her two spreadsheets (the SharePoint links need her sign-in), to match the layout;
  - a 30-minute session on how the hours and contingency are worked out today.
- Reply drafted (3 Dec).
- **3 Dec – reply SENT to Rachael:**
  - reservations kept in Live Orders (not a dummy WO in Sage);
  - capacity charts for Metal and Joinery, live, with editable available hours and contingency.
  - Asked for her two spreadsheets as attachments and a 30-minute session.

### 3 Dec – Commercial Invoices (REP-27, SCRUM-366): where it stands after Lee's testing

- **Lee (2 Dec 11:23):** "All tested prior to this email and works as should." His answers (2 Dec 11:18) were actioned the same day (see 2 Dec 11:30):
  - carriage never pulled through;
  - an electronic signature from "Raised by";
  - invoice number as Logistics types it;
  - footer and statement box as set up (the per-customer statement / bank details box is the free-text box);
  - one customer per invoice.
  - A reply covering all of it was drafted on 2 Dec. **Check it was sent.**
- **Still open:**
  - Lee to confirm the forwarder / clearance agents accept the typed electronic signature;
  - **country of origin**: where X3 keeps it (SCRUM-374, Acuity);
  - **commodity codes and origin from Access** into X3: ZSDIITM columns, December master data (in the Ethan email);
  - the guide (Commercial_Invoices_how_to) still says carriage "starts unticked". Re-take screenshot 3 and fix the text at its next rebuild.
- From go-live the screen reads live X3. Until then Lee keeps using Access.

### 3 Dec – SDI Intelligence quick guide (for Kayleigh)

- **`sagex3/user_guides/make_sdi_intelligence_overview.py` → `SDI_Intelligence_overview.html` and `.pdf`** (3 pages, A4). It's a high-level guide for someone new to the portal:
  - where it stands (We are SDI test data; Access until go-live);
  - how to open it;
  - a table of the seven Sage X3 screens: what each is for, who it's for, and a direct link (`http://10.0.0.5:8071/#<view>`);
  - good to know;
  - the portal's other pages;
  - who to ask.
- No screenshots and no real data. Each screen's 📖 User guide has the detail. The Daily Sales passcode is "given in person".
- An email to Kayleigh with the PDF attached has been drafted.

### 3 Dec, evening – Loaded (James: "the load into Sage went extraordinarily well"); closing the differences to zero

- **Kayleigh's guide landed** (she's an Account Director).
- **What SDI Mig should show, as at 2 Dec 18:51** (from the extract, with credit notes corrected):
  - **Debtors:** 843 items, **net £8,739,471.67**:
    - invoices 828: £8,776,919.32;
    - receipts 10: −£37,432.01;
    - credit notes 3: −£337.93;
    - debit adjustments 2: £322.29;
    - 5 items in EUR.
  - **Creditors:** 2,066 items, **net £5,362,643.00**:
    - invoices 2,038: £5,918,240.88;
    - payments 23: −£551,932.36;
    - credit notes 4: −£3,665.51;
    - 1 debit adjustment: £0.01;
    - 67 items in USD, 17 in EUR.
  - **Orders:** POH 849, SOHPJ 3,649, MFG 214.
- **The reconciliation, item by item** (Access cut-off → files → SDI Mig). Every difference falls in one group:
  1. rejected by X3 (import log);
  2. held back by SDI (Held back tabs);
  3. not yet set up (static data);
  4. control account (accounting codes);
  5. currency (X3 rate vs Access GBP);
  6. timing (vs Finance's own reports, a later moment).
- **To bring it to zero:**
  - static data set up by Acuity:
    - customers: the 32 (18 Nov) and 3 new since;
    - accounting codes;
    - suppliers: any of the 35 not in, 7 new since, FR VAT / SIRET, PLS500, IBANs;
    - products: the 116, PHANT S copies plus the WO decision, FGSL, standard costs (2,420 at zero), commodity code / origin;
    - the location list;
    - BOM / route for 13 products;
    - December open.
  - SDI then sends **top-up files** with only the released lines (no duplicates), each with control totals.
  - Re-reconcile until only agreed items remain (the left-out accounts, signed off by Finance).
  - The TB load against 999100 / 999200 / stock clearing proves the ledgers equal the GL.
  - The same process runs again on the 31 Dec go-live run.
- Emails drafted: Acuity (Jim, Marc, Ethan) and Claire.
- **Loaded into SDI Mig on 3 Dec: FIVE files** (BISY, BICY, POH, SOHPJ, MFG). **Opening stock (YA004SMR) was NOT loaded.** It waits on Acuity's answers (locations, stock date, cost, PHANT stock, FGSL); SDI builds it from the same 2 Dec cut-off once answered.
- **4 Dec – the email edits for five files, not six:** the Acuity and Claire emails say the five files were loaded and opening stock follows. "Six" in the Acuity draft meant the six groups of differences and was reworded.
- **`scripts/expected_totals.py` (new) → `Expected_in_Sage_<cutoff>.xlsx`** (James: "do we not have other numbers to analyse … how about the balances?").
  - It covers every control figure Sage should show, from the loaded files themselves:
    - ledgers by document type, currency and age band;
    - balance per customer / supplier;
    - the clearing accounts;
    - the debtors control-account split by accounting code (as the target holds the codes vs Finance's list);
    - orders by customer / supplier and currency;
    - works orders.
  - **2 Dec cut-off, as loaded:**
    - **Debtors:** net £8,739,471.67 (843 items: invoices £8,776,919.32; receipts −£37,432.01; credit notes −£337.93; debit adjustments £322.29); EUR 5 items (€362,931.71 = £313,683.41).
      - **Ages:** 0–29 days £3,543,403.17; 30–59 £2,912,059.27; 60–89 £941,955.73; 90+ £1,379,823.44; unallocated £37,769.94.
      - **999100** should stand at −£8,739,471.67.
    - **Creditors:** net £5,362,643.00 (2,066 items: invoices £5,918,240.88; payments −£551,932.36; credit notes −£3,665.51; debit adjustment −£0.01); USD 67 items ($853,172.96 = £639,633.26); EUR 17 items (€137,376.92 = £118,735.45).
      - **Ages:** 0–29 days £1,226,868.47; 30–59 £2,021,328.12; 60–89 £1,524,935.34; 90+ £1,145,108.95; unallocated £555,597.88.
      - **999200** should stand at £5,362,643.00.
    - **Sales order lines:** 3,649. GBP 3,359 lines, £11,980,226.26; EUR 290 lines, €3,678,238.43.
    - **Purchase order lines:** 849. GBP 514 lines, £995,368.57; USD 308 lines, $2,981,549.68; EUR 27 lines, €372,774.00.
    - **Works orders:** 214, 10,898 to make.
  - **Debtors control-account split:**

    | Code | As SDI Mig held the codes on 2 Dec | As Finance's list says |
    |---|---|---|
    | Assigned | £5,967,766.99 (55 customers) | £5,592,378.29 |
    | Assigned EUR | £8,321.31 (2 customers) | £315,961.76 |
    | Unassigned | £2,763,383.37 (22 customers) | £436,635.11 |
    | "to follow" | | £2,394,496.51 |

    - **£483,251.36** sits on customers whose code differs from Finance's list;
    - **£2,394,496.51** sits on customers whose code Finance still has to give.
    - The codes were read on 2 Dec: if Ethan set them before the load, re-pull before comparing.

### 4 Dec – SENT: Ethan (cc Marc, Jim) and Claire (cc Charlotte); checking SDI Mig ourselves

- **Both emails SENT** (James redrafted his own Ethan draft with the additions):
  - **Ethan:** what Sage should show (debtors 843 / £8,739,471.67; creditors 2,066 / £5,362,643.00; 999100 / 999200; SO, PO and works orders by currency); the asks (import logs, aged reports with reference date 2 Dec, TB lines for the control and clearing accounts, order counts and values by currency); the reconciliation groups; the differences table with what closes each; the static data list; next steps. No figures that come from reading SDI Mig.
  - **Claire:** the load, the cut-off and expected totals, timing against her 3 Dec reports, the groups, the known differences (control-account split, the 18 Nov accounts, accounts opened since, stock to follow, credits on orders) and six asks (section 0).
- **James: "we can check ourselves in Sage what went in without connectors?"** Yes. The portal's read-only X3 link already reads SDI Mig (`--env mig`); no connector or Acuity report is needed for the orders, works orders, accounts and stock.
  - **New `scripts/check_sdi_mig_load.py`:** compares SDI Mig's pull with the five files sent, line by line, and writes `SDI_Mig_load_check_<date>.xlsx` (Summary; Sales orders; Purchase orders; Works orders; Debtors if available; Accounts; Stock).
    - Lines are matched on content, most exact key first, because X3 numbers the orders itself.
    - Uses only the pull's field names in `x3_api.py` (LEAN). A missing column is left out of the key and noted.
  - **Tested** on a simulated pull built from the 2 Dec files, with planted differences: 5 SO lines dropped, 3 quantities changed, 10 lines renumbered, 4 left-over lines; 2 PO lines dropped, 1 price changed; 3 works orders dropped, 5 end dates moved; 2 debtors items dropped; 1 customer missing. It found every one.
  - **The open items** are only checked if SDI Mig's sales invoices hold the MINV / MCRN items. If not, `x3_api.py schema` (node names only) finds the node, and a data set is added from its `fields` output.

### 4 Dec – Sue (Customer Services): two questions answered; made / bought fixed; write-up for Marc; portal menu

- **Sue on SDI Sage X3 Search's Sales orders list:** "Yes, this is good."
  - **CSQ-03** (what's left on an order not gone out) and **CSQ-13** (ordered, delivered, outstanding and invoiced on one screen) are marked Answered in the Tracker.
  - **New: an Invoiced column** on the Sales orders list (`x3_search.py`). It is the quantity invoiced per order line, from the newest sales invoice lines Daily Sales' Build pulled, with credit notes counted back. It shows blank until invoices have been pulled. The page's column positions moved by one (`x3_search_page.html`).
- **Sue: "some codes look like bought out not Made. FGML was in-house made, FGSL was bought out."**
  - **Cause:** Sage X3 flags every FGSL product as manufactured as well as purchased, as it does FGML (SDI Mig, 2 Dec: 4,651 FGSL and 3,459 FGML, all both). The Search screen read the manufactured flag first, so bought-out parts showed as Made.
  - **Fix (`prototype_orders.made_bought`):** made or bought comes from the category. FGML / PHANT are made in-house; FGSL / RAWML are bought out. The flags are used only when a product has no category.
  - Used by SDI Sage X3 Search ("Made in-house" / "Bought out") and Prototype Orders, where a bought-out part is now checked against purchase orders, not works orders. Live Orders already went by BOM / route / FGML.
  - Tracker **CSQ-52**: Sue to send any code whose category itself is wrong (that is X3 master data, December's exercise).
  - The Search user guide (HTML and PDF) explains Made / bought and Invoiced.
- **Write-up for Marc (Acuity):** `user_guides/make_screens_for_acuity.py` → `SDI_X3_screens_Sales_and_Prototype.html` / `.pdf`.
  - It covers the Sales orders list (and the rest of the Search screen) and Prototype Orders: what each shows, the RAG rules, feedback, the 4 Dec fixes and the other Sage X3 screens.
  - It asks five questions:
    - is FGSL meant to be flagged manufactured?
    - how real project codes come across at go-live (migrated orders carry P00003);
    - which field marks prototype work;
    - whether works orders should carry the project;
    - is the invoiced quantity sound for SDI's set-up?
  - Functional only: no portal addresses, nothing on how the screens connect to Sage X3. The two step-by-step guides go with it.
- **Portal menu (James, 4 Dec: "some menu items have disappeared since yesterday").**
  - The menu showed only "Live Orders" and "Estimate → X3", by their old names. Prototype Orders, SDI Sage X3 Search, Commercial Invoices, Daily Sales and Tracker were gone.
  - So the server's `sdi-intelligence-portal.html` had been replaced by an older copy. None of the repo branches holds these items: they are added on the server by `add_live_orders_to_portal.py`.
  - **Fix:** run `add_live_orders_to_portal.py` (preview, then `--apply`; it only adds and backs up first), then restart the service. Listing the page's file times first shows when it was replaced.
  - **Done 4 Dec (James: "all back now good").**
  - **What the file times showed:** before the fix the page was dated **1 Dec 14:11:25** (531,050 bytes), older than the last patch (2 Dec 15:56). A copied file keeps its original date, so an old copy had been put over it.
    - The backups show it happened before too. The 1 Dec 14:49 and 16:09 backups are both that same 14:11 copy, so it was put back between those two runs as well.
    - So some other deploy keeps copying a fixed copy of the page (dated 1 Dec 14:11) onto the server. The Monday2Friday work deploys to the same backend.
  - **To prevent it:** that deploy should leave `sdi-intelligence-portal.html` alone (robocopy `/XF`), or run `add_live_orders_to_portal.py --apply` and restart after it. A note was drafted for that session; there was no route to message it directly.
- **Detailed write-ups for Marc, one per screen (James: "what it does, what it takes from Sage, what it gives the users, how it brings data together and what each of the views are ... with screenshots ... he doesn't have access to our 10.0.0.5").**
  - `user_guides/make_acuity_writeups.py` → `SDI_X3_Search_Sales_orders_for_Acuity.html` / `.pdf` and `SDI_X3_Prototype_Orders_for_Acuity.html` / `.pdf` (6 pages each).
  - Each one covers:
    - what the screen does;
    - who uses it, and for what;
    - every Sage X3 record and field it reads, in business words, from the screens' own field lists;
    - how it joins and calculates;
    - each view, with a screenshot;
    - what's not there yet;
    - questions for Acuity.
  - The screenshots (`user_guides/acuity_shots/`) were taken today on a local copy of each screen, running today's code on made-up test data, so they show the Invoiced column and Made in-house / Bought out. The environment switch is hidden.
  - Nothing on how the screens connect to Sage X3, and no portal address.
- **Prototype rule agreed (James, 4 Dec, after Marc's demo of PROTO000001 in We are SDI): "for prototype, we will have PROTO as the starting 5 characters for product code."** This settles REP-14.
  - **What changed on the board (`prototype_orders.is_proto`):**
    - every open line for a product whose code starts PROTO is taken, with or without a project;
    - the other open lines that carry a project stay on the board;
    - the old "part or description contains PROTO" test is gone.
  - Each line says why it's on the board. PROTO lines carry a PROTO badge, and a **Prototype (PROTO) lines** tile shows only them. The tick box is now "PROTO lines with no project".
  - Tested on made-up data: PROTOS (no project) and PROTO000001 (project 400002) are taken as prototype; the project lines stay.
  - Updated to match: the in-page help, the user guide (HTML and PDF), and Marc's Prototype write-up. The write-up has a new PROTO-tile screenshot, and question 2 is now "confirm every prototype product is created as PROTO…, and in which category".
  - **Seen in Marc's demo:** the product in We are SDI has **SDI Drawing Number** and **SDI Revision Number** fields. Search and Prototype Orders work the drawing out from the part code at present. They could read these fields once `x3_api.py fields x3MasterData.product` gives their names (never guessed).
- **How Sage X3 handles prototypes (Marc's demo in We are SDI, 4 Dec, screenshots from James):**
  - **Product PROTO000001** "Prototype Test MD": category FGML (sold, manufactured), active, SDI Drawing Number SDI00023345, SDI Revision Number 1.
  - **Works order MFG-S01A000111** runs on the shared route **STDROUTE** ("Standard Route BOM", alternate 10 "Standard Route"), not a route of the prototype's own. Its one component is **PROTOMISC** ("PROTO MISC", 2 EA) and its one operation is 5 on work centre STD (14/12/26). Ordinary works orders run on their own part's route.
  - Other products have PROTO inside the code but don't start with it (a customer-prefixed prototypes code, and CUST-PROTOTYPE "Customer invoice prototype"). Under the agreed rule they are not prototype lines.
  - **What it means for our screens:**
    - **Prototype Orders:** fine. A works order made for a PROTO line is matched by its sales order and product, and its components come from the works order itself (Sage X3's shortages). With no works order yet, a PROTO part has no BOM of its own, so the line just shows "No works order".
    - **Live Orders:** a PROTO works order would show **red "No BOM in X3" and no hours**. Live Orders takes each works order's BOM and route from the product (`boms[code]`, `routes[code]`), and the prototype's BOM and route live under STDROUTE.
    - **Proposed fix (to agree):** Live Orders takes each works order's own components and operations, which Sage X3 copies onto the works order (the Components and Operations tabs). It falls back to the product's BOM and route when they're missing. That needs the works-order operations read on Regenerate. First, a read-only trial (`x3_api.py pull wo_operations --limit 3 --env uat`) confirms the field names.
    - **PROTOMISC also starts PROTO.** As a component it never reaches the Prototype board, but if it were ever sold it would count as prototype. One option is to count PROTO… only on FGML products, which Marc's PROTO000001 is.
- **Prefix PROT, not only PROTO (James: "it might be PROT I think").** `PROTO_PREFIX` now defaults to **PROT**, and can be set in the service's environment without a code change.
  - In SDI Mig (2 Dec, 20,133 products) only six codes start PROT, all prototype items: PROTMISC, PROTOMISC (FGSL), PROTOPART (RAWML), PROTOPRINT "Standard Proto Charge" (FGSL), PROTOS "Prototypes" (FGSL) and PROTOTUBE (FGSL). PROT catches nothing else, and covers PROTO000001.
  - The tile is now "Prototype lines" (badge PROTO). The board's help, the user guide and Marc's write-up say "starting PROT"; question 2 asks Marc which prefix SDI will use, PROT or PROTO.

### 4 Dec – CFO: different customer / supplier codes, and part-invoiced orders

**Different codes:**
- Every Access account is mapped to its Sage code in the cross-reference (`migration.XREF_SAGE_BPC` / `XREF_SAGE_BPS`: 335 customers, 742 suppliers). Every file is translated through it at extract time: the open invoices, the sales orders and the purchase orders. Works orders carry no account.
- Merged Access accounts land on the one Sage account and their balances add; the reconciliation is done per Sage code.
- An account with no Sage code at the cut-off can't load. Its items are held back and listed by account (the DROPPED grid), then go in as a top-up once the account is set up.
- **Traceability:**
  - each open item keeps its Access invoice number as its document number, with the order number alongside;
  - sales orders keep the customer's order reference;
  - Sage X3 numbers orders and works orders itself, so `legacy_numbers.py` pairs every Access order / PO / works order number with its Sage number straight after the load.

**Part-delivered / part-invoiced:** the ledgers carry what's invoiced and unpaid. The orders carry what's not yet delivered (SO: ordered − delivered) or received (PO: ordered − received − rejected). Four cases fall between the two:
1. **SO delivered, not invoiced:** there's no delivery in Sage X3 to invoice from. The plan agreed with Claire (18 Nov) is a hard invoicing cut-off, with everything delivered invoiced in Access. Anything left is invoiced by hand in Sage X3.
2. **SO invoiced ahead of delivery** (stage or advance invoices): the invoice is in the ledger, and the open line migrates with its undelivered quantity, so Sage X3 would invoice it again on delivery. These lines must be marked; how is to agree with Acuity / Jim.
3. **PO received, not invoiced (GRNI):** the supplier's invoice arrives after go-live with no receipt in Sage X3 to match, so it is posted against Finance's accrual.
4. **PO invoiced ahead of receipt** (deposits, pro-formas): the invoice is in the ledger and the line migrates open; don't match a second invoice on receipt.
- **New, read-only: `sql/access_part_invoiced_check.sql`.** It lists all four cases at the moment it runs: lines, value by currency, and the oldest order. It uses the load views' price rules and COR_QTY_INVOICED / POR_QTY_INVOICED, which the Daily Sales and Commercial Invoice scripts already read.
  - Run it now for the size, and again at the cut-off.
  - Finance clears what it can in Access before 31 Dec; the rest is the by-hand list.
  - Not yet run: the counts aren't known.
- **Open question for Jim:** how work in progress on part-made works orders comes across. The works orders carry only the quantity left to make.
- **Explainer for Charlotte (she asked: "Is it covered but too complex to explain?").** `user_guides/make_finance_migration_note.py` → `Finance_data_migration_explained.html` / `.pdf`. Answer: covered, and not too complex.
  - **Sections:**
    1. what moves, and what it's made of;
    2. different codes: the cross-reference, merged accounts, held back and topped up, invoice numbers kept, the order-number register, accounting codes;
    3. part-delivered / part-invoiced: the rule, a worked example, and the four in-between cases with how each is handled;
    4. the automatic reconciliation: three checks with where each stands, and the six reasons a difference can have;
    5. what we need from Finance.
  - Examples use made-up codes and numbers.
  - It states plainly what's still to do: the files → Sage check for the ledger items, the decision on invoiced-ahead lines, and WIP (Jim).
- **SENT to Charlotte** (the note and `Finance_data_migration_explained.pdf`).

### 4 Dec – How the rules applied to this run (2 Dec 18:51 cut-off, loaded 3 Dec), for Charlotte's questions

**Different codes, in this run:** every row changed code, from the Access account to its Sage code, through the cross-reference.
- 3,829 SO lines: 98 Access customers → 98 Sage codes.
- 917 PO lines: 92 suppliers.
- 843 customer items: 79 customers.
- 2,066 supplier items: 252 suppliers.
- None of these open items or orders sat on a merged account: every Sage code had one Access account.
- **Dropped at extract for want of a Sage code** (the CHECK grid):
  - 66 SO lines and 8 PO lines;
  - 9 customer items: the 18 Nov customers' 6 (~£87.9k) and 3 accounts opened since (~£10.7k);
  - 34 supplier items: the 18 Nov suppliers' 27 (~£56.3k) and 7 opened since (~£1.6k).
  - All wait for the accounts to be set up, then a top-up.
- **Works orders carry no customer:** WOR_CUSTOMER is blank on all 686 open Access works orders. But **552 of the 686 are tied to a sales order (WOR_SALORD), and the MFG template has no field for it.** The migrated works orders are not tied to their sales orders in Sage. Prototype Orders shows them as "not tied". Raise with Acuity: carry the Access SO / line, e.g. header text or the sales-order link.

**Part-delivered / part-invoiced, in this run:**
- **SO:** the undelivered balance (ordered − delivered) of every open line (status blank, B or H): 3,829 lines, 3,649 loaded and 180 held back. A line fully delivered but not fully invoiced was not loaded, because nothing is left to deliver. Its invoice-to-come is covered only by the invoicing cut-off.
- **Invoiced quantity was not looked at in this run.** A line invoiced ahead of delivery loaded its full undelivered balance. `access_part_invoiced_check.sql` will size this.
- **PO:** ordered − received − rejected: 917 lines, 849 loaded and 68 held back. Received-not-invoiced is an accrual, not a ledger item, so it isn't in any file.
- **Invoices already raised and unpaid** are in the ledgers (843 / 2,066 items), whether they cover part of an order or all of it.
- **Works orders:** the quantity still to make (ordered − made): 686 open, 214 loaded and 472 held back. Of those 472:
  - 406 are PHANT;
  - 39 have nothing left to make;
  - 14 are products not in SDI Mig;
  - 12 have no BOM;
  - 1 has no route.
- 56 of the 686 are part-made. **£259,229.89 of cost is booked on the open works orders** (material £259,164.89, subcontract £65.00), and the works order file doesn't carry it. That is the WIP question for Jim.

**Not moved, by design:** closed history (paid invoices, finished orders and works orders) stays in Access; only open items move.

**Not moved in this run:**
- opening stock (8,363 lots, £4,614,649.59, waiting on Acuity's answers);
- the trial balance;
- the items and lines above (no Sage account, or held back with a reason).
- **Charlotte's pack, redrafted to cover everything (4 Dec, v2):**
  - **`Finance_data_migration_explained.pdf` (8 pages):**
    - the short answer;
    - what moves, with the rehearsal's own numbers;
    - different codes, in the rehearsal: 98 / 92 / 79 / 252 accounts, no merges, 66 / 8 / 9 / 34 waiting;
    - **sales orders and works orders** in detail, as she asked: what comes across, what changes, and what's held back;
    - part-invoicing: what it means, how Access holds it, the rule, the four cases, and that the rehearsal didn't check them;
    - everything that didn't move, with who closes it;
    - the reconciliation;
    - what Finance needs to do.
  - **New `scripts/what_did_not_move.py <run>` → `What_did_not_move_<cutoff>.xlsx`:** a Summary, plus every SO / PO / works order line held back with its reason and value, the works orders Access ties to a sales order, and the works orders with booked cost.
    - **2 Dec run:**
      - SO held back: 102 PHANT (EUR 240,650.00; GBP 83,811.57), 57 not in SDI Mig (GBP 629,851.70; EUR 2,700.00), 21 credit lines;
      - PO held back: 67 not in SDI Mig (GBP 404,826.78; USD 8,585.69), 1 credit line;
      - works orders held back: 406 PHANT, 39 nothing left to make, 14 not in SDI Mig, 12 no BOM, 1 no route;
      - 552 works orders tied to an SO;
      - 56 works orders with £259,229.89 booked;
      - re-dated: 2,897 SO lines (3,928 dates) and 156 PO lines (158 dates).
    - The workbook stays with the run (codes and values).
  - Drafted, not sent: the cover email to Charlotte, the works order → sales order question to Ethan (cc Marc), and the finance questions to Jim (cc Marc, Ethan): WIP, invoiced-ahead, DNI after the cut-off, GRNI, supplier invoiced ahead, TB.
- **SENT (4 Dec):**
  - to Charlotte: the v2 pack (`Finance_data_migration_explained.pdf` and `What_did_not_move_2026-12-02.xlsx`);
  - to Ethan (cc Marc): carrying the works order → sales order link;
  - to Jim (cc Marc, Ethan): WIP £259,229.89, invoiced-ahead lines, DNI after the cut-off, GRNI, supplier invoiced ahead, and the TB.
- **Waiting on:**
  - their answers;
  - James running `access_part_invoiced_check.sql`, for the four cases' counts and values.

### 4 Dec – Automatic invoicing and emailing from Sage X3 (SCRUM-377)

James: "can I auto send out invoices based on various aspects in Sage, to save users having to send manually? SO based on delivery and contractual details."

**What standard Sage X3 offers** (Acuity to confirm what's set up for SDI; function names to be checked on the training site, not assumed):
- automatic invoicing of validated, uninvoiced deliveries, as a scheduled run, grouped by each customer's invoicing mode (per delivery / per order / per period);
- the rules held on the customer: invoicing mode and period, payment terms, the invoice contact and email, invoicing elements such as carriage;
- sending: invoices printed to an email destination, or a workflow rule that emails the invoice on validation;
- stage or advance invoicing: prepayments or invoicing schedules, and project milestones if project billing is used.

**SDI to capture per customer:** invoice per delivery / order / month; email address or portal; PO required; stage terms; and which cases stay manual (export / commercial invoices, credit holds, disputes).

**What SDI's side can add:** a read-only daily exception list (delivered not invoiced, which the Daily Sales DNI tab already is; invoices not sent). The portal never writes invoices.

**Next:** the question to Marc, and a requirements sheet for Finance and Customer Services.
- **Note for the Monday2Friday (CRM) session, drafted for James to paste in** (no route to message it from here). It covers:
  - the portal page being overwritten. Its commits on 1 Dec at 14:35 and 14:58 sit beside the 1 Dec 14:11 page copy that keeps reappearing. Ask: exclude the page, or re-run the patch after a deploy; don't touch `.env`;
  - Access → Sage customer codes and order numbers at go-live (the cross-reference, the legacy-number register);
  - prototype work is a product code starting PROT; the Sage X3 projects; the migrated orders carry P00003;
  - Prototype Orders and SDI Sage X3 Search as possible drop-in modules;
  - per-customer invoicing rules for SCRUM-377, which could live in its Accounts module.

### 4 Dec – The portal deploy and the Sage X3 screens: the proposal from the main portal session

**What the main portal session found:**
- `push-to-server.ps1 -Apply` copies the laptop's `app.py` and `sdi-intelligence-portal.html` to the server.
- Neither file holds the Sage X3 menu items or mounts, because `add_live_orders_to_portal.py` adds them on the server only. So every portal deploy that touches either file removes the screens and unmounts Daily Sales, Tracker and Commercial Invoices.
- That's what happened with the Monday2Friday deploy: the laptop's page was dated 1 Dec 14:11.
- No data was lost: the copy never touches `.env`, the X3 data, or our page and route files.

**Their change (`main-2026` f664cfab):** `push-to-server.ps1` now warns in red whenever it copies either file, and gives the restore command. The handoff notes carry the same rule.

**Their proposal:**
1. Commit our menu items, sections, labels, frame scripts and CSS into the portal page on `claude/app-portal-main-2026`.
2. Commit our mounts into its `app.py`, each guarded, as `install_sameday(app)` is.
3. Keep copying in the route files and pages.
4. Keep the installer for the `.env` settings and secrets.

James gave the say-so to push to the portal branch for this.

**Our answer:**
- Agreed. Generate the edits with the installer itself, so the branch and the server can't drift.
- Each mount guarded (an import failure is logged and skipped).
- The installer accepts the old unguarded mounts and the new guarded ones, so it never adds a second mount.
- Route files and pages stay ours, copied by the installer.
- A new Sage X3 screen means one small commit to the portal branch as well.
- This session to make the change once the portal session has pushed its pending `app.py` / page edits.

**Confirmed:**
- `deploy_live_orders_server.ps1` runs the current installer, so it restores all seven screens and the "… Sage X3" names. Its header now says so.
- It only fills `.env` settings that are missing; the passcode and SQL connection aren't touched.
- To check `C:\SDI_X3\repo` on the server is current, look for `PROTO_PREFIX` in `prototype_orders.py` (added 4 Dec).
- The menu is back as of 4 Dec (James).
- **The Monday2Friday session's reply (4 Dec), and our answers:**
  1. **The portal page.**
     - Their `push-to-server.ps1` (`main-2026` c2f547c9) now holds the page back whenever the server's copy has our menu and the laptop's doesn't; replacing it takes `-ReplacePortalPage`.
     - `app.py` is still copied when it changes, and the script then prints our installer and restart commands in red.
     - `.env` is never copied. James adds `M2F_MONDAY_TOKEN` by hand, which is fine: the installer adds only missing settings and leaves other keys alone.
     - Our side still to do: the guarded mounts and menu, committed into the portal branch, so a changed `app.py` no longer unmounts our screens.
  2. **Codes and numbers at go-live.** Monday2Friday holds Access-era account codes (typed in Settings), plus project SO numbers and project codes from the customer's tracker. It will add a mapping step: preview, then write the Sage code beside the Access one and keep both.
     - Confirmed: the example code it holds is an Access customer code. It's in Access's aged debtors and maps to a Sage code in the extract.
     - `legacy_numbers.csv` columns: Kind (SO / PO / WO / INV / PINV), Access number, X3 number, Account (the Sage code), Date, Lines, Quantity, Access link, How matched, Note. It is built straight after the go-live load. Compare Access numbers without leading zeros (`bare()`).
     - The cross-reference: read `SDILive.migration.XREF_SAGE_BPC` / `XREF_SAGE_BPS` (ACCESS_CODE, ACCESS_NAME, SAGE_CODE, SAGE_NAME) through the existing read-only connection (`SDI_SQL_CONN`), read only. Allow two Access codes on one Sage code; an Access code that's missing has no Sage account yet.
     - Project codes: open until Acuity answer how real project codes come across (the migrated orders carry P00003).
  3. **Links:** agreed that Monday2Friday links to `/#protoorders` and `/#x3search` in a new tab, so the key never passes through its page. They're held back from the customer team's menu until go-live, unless James says otherwise. A `?project=` filter on `/api/live-orders/prototypes` follows when real project codes exist.
  4. **Invoicing rules:** yes from the Sage X3 side, to live in Monday2Friday's Accounts, per Sage customer code. Suggested extra fields:
     - bill-to customer code, if invoices go to another Sage customer;
     - invoice contact name;
     - effective from.

     Acuity may refine the values. James to give the final yes.
- **SENT to the Monday2Friday session (4 Dec).** James decided:
  - **yes to the invoicing rules** in Monday2Friday's Accounts (SCRUM-377);
  - **the Prototype Orders and Search links appear in Monday2Friday at go-live**;
  - James and the Monday2Friday session will **move the Monday2Friday menu link to sit under the Sage X3 menu items**.

### 4 Dec – Revenue by source: China / Poland / in-house / sub-con UK / design (James)

James: "what would be the easiest way of reviewing revenue generated from China / Poland / In-house manufactured / sub-con UK / Design work? Would assigning a category type to each be the solution, or is there an easier way?" He wants it as a screen under the Sage X3 menu.

This is the 17 Nov request to Acuity ("cost / sales by route", SCRUM-330, MIG-12), with design work added. Jim asked then: "would the same single product not potentially be shared across those 3 routes?" `sql/products_by_supplier_country.sql` (read-only, written 18 Nov) answers that from Access's purchase orders, but **it hasn't been run yet**.

**What Sage X3 already holds:**
- **In-house vs bought out:** the category. FGML / PHANT post sales to 600100; FGSL posts to 600500 (Jim, 18 Nov). So this split is already in the ledger.
- **Which country a bought-out product came from:** the supplier's country on the purchase order. SDI Mig suppliers by country: GB 686, CN 18, FR 10, PL 7, HK 3, US 3, and others.
- **Design work:** nothing reliable. A keyword search of the product list finds a handful of design / artwork / drawing charge codes among a lot of noise, so design needs an explicit flag.

**Recommendation:**
- **Derive** what Sage already knows: made = in-house; bought = the country of the supplier that supplied it (China, including Hong Kong?; Poland; UK = sub-con UK).
- **Add one light tag** on the product only where needed: a product statistical group "Revenue source" for design work, and to override a derived answer. It's reporting only; unlike a category, it doesn't change postings or made / bought behaviour, and changing it is harmless.
- **New categories** (a separate sales account per source) only if Finance wants the split in the ledger itself. That's with Jim, and it needs one source per product.

**Screen (to build):** "Revenue by source Sage X3", built from the sales invoice lines (net of credit notes) by month and source, with drill-down to customer / product / invoice, an Unclassified list, and Excel.

**Decisions needed:**
- how design work is identified (a list of product codes, or the tag);
- whether Hong Kong counts as China;
- invoice date or accounting date;
- whether raw materials sold on count by their supplier's country.


### 4 Dec – Regional Revenue Generation Sage X3: built (board)

James decided:
- **Hong Kong:** a question for James Ryan. Built as China meanwhile.
- **Which date:** a question for James Ryan. The screen offers month, quarter and year to date, last month, last quarter, last 12 months, all, and any date range, on invoice date or accounting date.
- **Raw materials sold on:** count them by their supplier's country (assumed yes, stated, and put to James Ryan).
- **Design work:** start with the suggested approach, a tag per product, set on the screen by Finance.
- Build the screen as **"Regional Revenue Generation Sage X3"** for the board of directors: charts, drill-downs and tables.

**Built (repo; not yet on the server):**
- `sagex3/production/live_orders/regional_revenue.py`: the engine.
  - Reads sales_invoice_lines, sales_invoices, products, po_lines, suppliers and customers (lean fields).
  - Each line gets one source: tag → made (FGML / PHANT) → supplier country on the latest PO on or before the invoice (else the first after) → else Unclassified, with the reason.
  - CN / HK = China; PL = Poland; GB / blank = Sub-con UK; anything else = Other overseas. A supplier missing from the supplier list is Unclassified, never assumed UK.
  - GBP = line × header company-currency total ÷ header total. Credits are negative. Migrated opening items (MINV, MCRN, MREC, MJDT, MJCT) are left out.
- `sdi-intelligence-backend/live_orders_routes.py`: `/api/live-orders/revenue` with `/unlock`, `/tags`, `/pull`, `/guide` and `/page`.
  - Locked by the same Finance passcode hash as Daily Sales: 5 wrong tries lock it for 60 s.
  - Tags are kept in `<runs>/<env>/revenue_tags.json`, with every change logged to `revenue_tags_log.jsonl`.
  - "Read fresh from Sage X3" pulls sales_invoices, sales_invoice_lines, suppliers, customers and po_lines. It shares Live Orders' one-at-a-time lock.
- `sagex3/production/live_orders/regional_revenue_page.html`: the screen.
  - Period presets, year start, invoice / accounting date, and comparison with the same period last year or the previous period. It says "No comparison yet" when Sage X3 holds no data for the comparison period.
  - A headline total and seven source cards, each with share, change and a 12-month trend.
  - A "Made vs bought in" tile, the revenue mix ring, stacked monthly columns with hover, top customers (split by source) and top products.
  - Tabs: Sources, Customers, Products, Invoice lines, and Unclassified & tags.
  - Click anything to drill in. CSV export of the table on view. Light and dark themes, using the validated palette.
- `add_live_orders_to_portal.py`: the menu item "Regional Revenue Generation Sage X3", under Daily Sales. Tested twice on a copy of the portal page; the second run had nothing to do.
- `sagex3/user_guides/make_regional_revenue_docs.py` produces:
  - `Regional_Revenue_how_to.html` / `.pdf`: the user guide, opened by the screen's 📖 button;
  - `Regional_Revenue_for_the_Board.html` / `.pdf`: the board write-up, with the question, the rules, screenshots, assumptions and nine questions for James Ryan.
  - All pictures use made-up test data.

**Tested** on a local copy with mock data (425 invoices, 1,048 lines, 13 months): totals matched by hand; passcode, tags, drill-downs and both themes work, with no page errors.

**Questions to James Ryan** (each with our suggestion):
1. Hong Kong as China.
2. Invoice or accounting date, and the opening period (we suggest year to date).
3. The financial year start.
4. Raw materials by supplier country.
5. Whether UK sub-con should be split from UK bought-in.
6. One "Other overseas" line.
7. Who tags design work, and whether a design charge counts as design.
8. Bringing 2026 in from Access, so comparisons work from day one.
9. A board passcode of its own.

**Deploy:**
1. PC: `git pull`, then robocopy to the server.
2. Server: `add_live_orders_to_portal.py --apply`, then `Restart-Service SDIIntelligence -Force`.
3. Open the screen, enter the Finance passcode, then press Read fresh from Sage X3 on We are SDI.

### 4 Dec (late) – Sage X3 screens showing {"detail":"Not Found"}; Regional Revenue architecture; Sue's fixes in this release

**Seen by James before today's release was deployed:** SDI Sage X3 Search, Commercial Invoices and most other Sage X3 screens showed `{"detail":"Not Found"}` inside the portal. The menu items were still there.

**Cause:** the server's `app.py` had lost the Sage X3 mount lines (`live_orders_routes`, `estimating_routes`, `daily_sales_routes`, `tracker_routes`, `commercial_invoice_routes`).
- The page frames call `/api/...`. With nothing mounted there, FastAPI answers 404.
- This is the same failure as after the Monday2Friday deploy: a portal deploy that copies `app.py` from a copy without those lines.
- The portal branch's own `app.py` has no Sage X3 mounts, and `Deploy-AMCRM.ps1` deliberately doesn't copy `app.py`. So it was replaced another way: by hand, or by the Monday2Friday push.

**Fix:** `add_live_orders_to_portal.py --apply` puts back every missing mount (it checks each one), then restart. It's part of today's deploy.

**So it can't look broken silently again:** the installer now adds `SDI_X3_GUARD` to the portal page.
- Each Sage X3 frame first sends a HEAD to its page. A 404 means the endpoints aren't mounted; a mounted GET route answers 405.
- When it gets a 404, the frame shows in words: "This Sage X3 screen is not switched on on the server ... run add_live_orders_to_portal.py --apply, then Restart-Service SDIIntelligence -Force".
- Tested on a copy of the portal page: the missing screens showed the message, and the mounted ones loaded normally.

**Still to agree:** a note to the Monday2Friday / portal session to keep the Sage X3 block when they deploy `app.py`. Alternatively, commit guarded mounts to the portal branch (James's earlier say-so, after the portal session's edits are pushed).

**Regional Revenue: architecture and documents:**
- `arch_diagrams.py` adds a "How Regional Revenue Generation works" section to `system_architecture.html`: a step-by-step diagram, plus the exact Sage X3 data read.
  - Sales invoices: type, credit/debit, invoice and accounting dates, currency, customer, totals ex tax in currency and GBP.
  - Sales invoice lines: product, quantity, net price, amount ex tax, SO and line, project.
  - Products: category, made / bought flags.
  - PO lines: supplier, order date, product.
  - Suppliers and customers: country.
- The section is in the parts table, and it has the same markers so a re-run replaces it.
- The screen has a 🏗 Architecture button.
- `Regional_Revenue_architecture.pdf` is that page cut down to this screen.
- The board write-up gains a "How it links to Sage X3" table and the address `http://10.0.0.5:8071/#regrevenue`. The user guide gains the address and the Architecture button.

**Sue's fixes (CSQ-03 / CSQ-13, commit 0c178076, 4 Dec morning) go live with this deploy:**
- Made / bought comes from the category: FGML = made in-house, FGSL = bought out. X3 flags FGSL as manufactured too.
- The Invoiced column on the Search Sales orders list.

The email to Sue goes after the deploy.

### 4 Dec (evening) – released; Sue's Customer Services pack; Lee's guide brought up to date

**James:** "Changes all released." Today's Regional Revenue screen, the Sage X3 mounts and the 404 message, and Sue's fixes are all on the server.

**Sue (Customer Services): a deck and a guide** (SCRUM-375; CSQ-03 / CSQ-13):
- `sagex3/user_guides/make_customer_services_docs.py` builds `SDI_X3_Search_Customer_Services_deck.html` / `.pdf` (14 slides, arrow keys, one slide per printed page) and `SDI_X3_Search_Customer_Services_guide.html` / `.pdf`.
- The slides cover:
  - what she asked for and where it stands;
  - opening the screen;
  - what's left to go out;
  - one customer;
  - the customer's reference;
  - a whole order, with Invoiced net of a credit note;
  - due next / late;
  - search tips;
  - made / bought by category;
  - stock;
  - when a made part is ready (works orders);
  - when a bought-out part arrives (POs);
  - good to know.
- Pictures come from a test copy of the Search screen on made-up data: DEMO parts, Demo customers, and FGSL parts flagged "manufactured" as Sage X3 does, to show the fix. The columns each step is about are highlighted.

**Lee (Commercial Invoices): the guide now matches what he agreed on 2 Dec** (SCRUM-366):
- Carriage is "never pulled through" (it used to say "starts unticked").
- Screenshots 0–4 are retaken on the Demo lines. They show "1 carriage line left off", and the preview shows "Signed electronically by …".
- "Questions for you" becomes "Agreed with Lee (2 Dec)".
- Two page fixes found while retaking them:
  - the preview's "Pick notes" and the pick-notes tile listed every pick note typed. They now list only those with a ticked line, as the saved invoice (`make()`) already did.
  - The "Read from" note said "Reads Sage X3" even with Demo chosen. It now follows the choice.

**Rachael (capacity):** the solution was proposed on 3 Dec (SCRUM-370):
- reservations ("pencilled in") kept in Live Orders, not a dummy works order in Sage;
- live Metal / Joinery capacity charts: hours to do from works orders and routes, plus reservations, against hours available that she can edit (holidays, sickness, breakdowns), with contingency on bench and welding.

Waiting on her two spreadsheets as attachments (the SharePoint links need her sign-in) and a 30-minute talk about how she works out the hours available and the contingency.

### 4 Dec (late evening) – the Sage X3 screens lost again; a self-heal guard; Rachael's live capacity charts built

**The screens showed "not switched on" again** (James's screenshot, after release). This time the new message showed instead of `{"detail":"Not Found"}`. The menu had changed: "Monday2Friday CRM" now sits under the Sage X3 items. So a Monday2Friday / portal deploy had copied `app.py` again.
- `origin/main-2026` (pushed today) has an `app.py` with the Monday2Friday mount and **none of the Sage X3 lines**. Every deploy of it wipes them.
- **Proper fix (needs James's say-so):** the Sage X3 block in `main-2026`'s `app.py`, or the deploy leaving `app.py` alone.
- **Our safeguard, ready now:** `add_live_orders_to_portal.py --heal`.
  - It does nothing when all is well.
  - Otherwise it puts back what's missing (`app.py` mounts, menu, pages, copies; with backups; never `.env`), restarts `SDIIntelligence` only if a `.py` changed, and logs to `C:\ProgramData\SDI\x3_screens_heal.log`.
  - `install_x3_screens_guard.ps1` registers it as the scheduled task "SDI X3 screens guard", every 5 minutes, as SYSTEM.
  - Tested on `main-2026`'s `app.py`: the first run restored all five mounts and kept Monday2Friday's, and the file still parses; the second run was silent.

**Rachael: live capacity charts (SCRUM-370).** Her 3 Dec reply sent the Metal and Joinery Capacity Graphs (19 Oct; kept in the scratchpad only, since they hold staff names). Her rules:
- paint / powder and assembly load in the week the job is due, the other processes a week earlier;
- Bench, Weld and ManM / Dress are loaded to 85%.

Built:
- `sagex3/production/live_orders/live_orders_capacity.py`:
  - **Processes and defaults from her sheets** (hours only, no names):
    - Metal: Laser 65, Punch 70, Fold 126, Tube bend / Drill 15, Spot weld 112.5, Weld 325.5 @85%, ManM & Dress 148 @85%, Powder coat 75.5 (due week), Assy 583 (due week).
    - Joinery: CNC 93.5, Edge 37.5, Saw 83.5, MC J 83.5, Bench 402.1 @85%, Spray 82.5 (due week), Manual / Pack 55.5 (due week).
  - **Work centres** mapped via `work_centres.csv` (Access department → X3).
  - **Store:** one `<runs>\capacity.json` shared by every environment, plus `capacity_log.jsonl`.
  - **Changes it accepts:** process settings, a week's ± hours with a reason, a shop's % open for a week, pencil in and remove. A work centre can't sit in two processes.
- `live_orders_routes.py`: GET/POST `/api/live-orders/capacity` and `/capacity/guide`.
- `live_orders_dashboard.html`:
  - a **Capacity** tab:
    - Metal / Joinery / Acrylics switch;
    - per-process charts: hours to do, pencilled in (hatched), over capacity (red), and the hours-available line (dashed when changed);
    - the week-by-week table: % used, hours to do (+ pencilled) / available, carried over, later;
    - click a week for its works orders and to change that week's hours, or the whole shop's % open;
    - pencil in / remove jobs; settings; CSV; and a guide button;
  - **Overview cards** for Metal and Joinery, next 4 weeks.
- Load is the board's own route hours per X3 work centre, by the works order's due week (overdue counts in this week).
- Capacity = standard × loaded-to % × shop % open ± the week's change.
- Carry-over = max(0, carry + load + pencilled − capacity). Unlike her sheet, there are no negative arrears.

**Tested** on a test copy with 104 made-up works orders across every Metal and Joinery work centre:
- endpoints, validation and log;
- every click path: the Overview link, the week detail, saving −75 h on Weld (325.5 × 85% − 75 = 202 h, as shown), a settings change, pencilling in and removing;
- no page errors.

Guide: `sagex3/user_guides/Live_Orders_Capacity_how_to.html` / `.pdf` (made-up data).

**To confirm with Rachael:**
- the work centres per process: Tube bend / Drill, Assy, and where the guillotine MLAB003, rolling MLAB005 and robot MMAC005 go;
- Joinery's "assembly": Spray and Manual / Pack in the due week, Bench the week before?
- the standard hours;
- the works order due date, or the sales order ship date?

### 6 Dec – 10.0.0.5:8071 not answering ("took too long to respond", every site)

**What James saw:** `10.0.0.5:8071` timed out (`ERR_CONNECTION_13:03D_OUT`), and none of the 10.0.0.5 sites answered. `localhost:8071` on James's PC shows the old local copy (static build, data of 20 Nov), not the server.
- A timeout, rather than a refusal, means nothing answers at all. Either the portal service isn't listening (Windows Firewall drops the connection) or the server or network is unreachable.

**Ruled out from here:**
- All 56 server-side Python files compile under **Python 3.10** (the server's version).
- The five Sage X3 routers (live_orders, estimating, daily_sales, tracker, commercial_invoice) import and answer under Python 3.10 (`uv python install 3.10`; a test FastAPI app).
- So nothing in today's code stops the portal starting.

**The guard made safe** (`add_live_orders_to_portal.py --heal`):
- At most one restart in 30 minutes. If something keeps undoing the repair, the guard logs "NOT restarted" instead of restarting every 5 minutes.
- Heal backups are named `*.bak-heal-<time>`, and only the newest 5 of each file are kept, so they can't fill the disk.
- Both were tested.

**Checks for James, in order:**
1. **PC:** `Test-NetConnection 10.0.0.5 -Port 8071`. If ping fails too, it's the network, VPN or server, not the portal.
2. **Server:** `Get-Service SDIIntelligence`; `Get-NetTCPConnection -LocalPort 8071 -State Listen`; `Get-PSDrive C`; the NSSM events in the Application log.
3. The guard's log, if the guard is installed: `C:\ProgramData\SDI\x3_screens_heal.log`.
4. `Start-Service SDIIntelligence` if it's stopped.

### 6 Dec – the screens restored; the guard installed; the Sage X3 block pushed to `main-2026`

**Server (James, 10:54):**
- `add_live_orders_to_portal.py --apply` copied the updated routes and pages and put the mounts back in `app.py` (backups `*.bak-20261206-105452`).
- `Restart-Service`.
- `install_x3_screens_guard.ps1`: "SDI X3 screens guard" now runs every 5 minutes.

**`main-2026` @ `2c3fd0be` (James: "yes, push the Sage X3 block to main-2026"):**
- `app.py` mounts `live_orders_routes`, `estimating_routes`, `daily_sales_routes`, `tracker_routes` and `commercial_invoice_routes` beside Monday2Friday's `m2f_router`.
- It's guarded: a module that's missing or fails to load is skipped with a note, so the laptop (which has none of them) still starts, and the portal never goes down because of one of them.
- With those names present, the installer adds no mounts of its own (tested in preview).
- Tested under Python 3.10:
  - without the modules: five notes, no error;
  - with them: every Sage X3 router answers.
- **It reaches the server when the laptop next merges `main-2026` into its portal branch and runs `push-to-server.ps1`.** Until then, the guard covers any deploy.

**The Monday2Friday handover (`MONDAY2FRIDAY_HANDOVER.md` on `main-2026`, 4 Dec)** proposes making one branch hold everything the server runs:
- copy the Sage X3 route modules and pages in;
- commit the page with both menus;
- after that, the installers have nothing to do.

This push is its step 2.2. The rest is to do in one session, with a freeze on deploys and a server snapshot first (its steps 0–1).

**Security (found from the handover's note):** this branch has tracked `sdi-intelligence-backend/.env` since the 16 Jul snapshot (`7cad3637`).
- It holds what look like a real database password (`SDI_DB_PASSWORD`) and a BrightHR client secret (`BH_CLIENT_SECRET`). Values not opened here.
- To decide (James): rotate both, then untrack the file (`git rm --cached` + `.gitignore`). Untracking alone leaves them in the history.

### 6 Dec – who owns what from now on; Marc's view on revenue by source

**James decided:**
- Keep the two chats separate.
- **The laptop (Monday2Friday) chat owns the server's portal folder:**
  - it alone changes `app.py` and the portal page;
  - it alone deploys (`push-to-server.ps1`);
  - it does the merge in `MONDAY2FRIDAY_HANDOVER.md` §3.
- This chat **commits Sage X3 screen changes to `main-2026`** (James: "yes, commit Sage X3 changes to main-2026 from now on").
  - It no longer runs the installer against `app.py` or the page.
  - The migration runbook, scripts and `tracker_items.json` stay on `claude/eloquent-babbage-o9etz3`, synced to `C:\SDI_X3\repo` as before.
  - Once the merge is deployed, James removes the "SDI X3 screens guard" task.
- **The repository `jbgray1874/ClaudeVision` is public.** The tracked `.env` (DB password, BrightHR client secret) has been readable since July. James to change both and make the repo private; then untrack `.env`.

**Marc (Acuity) on James Ryan's question:**
> Establish whether either of the two major attributes of a sale, customer and product, can hold an indicator without a Sage user having to enter it. The same product could be sold into more than one of these scenarios, so a customer attribute may be needed too. Failing those, an attribute of the transaction itself: project, and shipping destination.

**How our build lines up with that:**
- **Product:** the category gives made or bought.
- **Transaction:** the source is decided per invoice line, from the purchase order before the invoice (the supplier's country), not fixed per product. So a product that changes supplier changes region from that date.
- **Light tag:** only design work, which no attribute holds today.
- **Refinement to offer:** where a sales order line has its own works order or back-to-back purchase order, use that order's source first. It's the "attribute of the transaction" Marc describes.
- **Project:** could mark design work.
- **Shipping destination:** says where it was sold to, not where it was made.

### 6 Dec – Monday2Friday access code: only James and Kayleigh can change it; prototype (PROT) email

- **James wants:** "the unique password that Kayleigh and I can share and she can share with who she likes ... but only she and I can reset it."
  - Today `POST /api/m2f/access` lets any unlocked visitor change the code: nobody signs in on the office link, so everyone counts as an admin.
  - The spec for the laptop (Monday2Friday) chat, which owns that code:
    - keep the one shared access code;
    - changing or turning it off needs a **personal reset PIN** (James's or Kayleigh's), stored hashed and set on the server;
    - every change is logged with who and when.
  - Sent to that chat, not built here, per the 6 Dec ownership rule.
- **Prototype rule (PROT) email** drafted for Simon and Dave (cc Rachael), with `Prototype_Orders_how_to.pdf`. It settles REP-14 unless Simon wants more.

### 6 Dec – Regional Revenue: its own passcode, not Daily Sales'

- **James:** "how do I find what this is? How do I reset it also? it also can't be these password as the sales screen".
  - Until now the screen used the Finance passcode, the same as Daily Sales. Only a salted hash is kept on the server, so nobody can read the passcode back. Edge had saved the Daily Sales one for 10.0.0.5:8071 and offered it here ("No username").
- **Changed (James Ryan's question 10 is now decided):**
  - **`live_orders_routes.py`:** the Regional Revenue endpoints check **`REVENUE_PASS_HASH`** only. They say "The Regional Revenue passcode isn't set up on the server yet" until it is set, and "That isn't the Regional Revenue passcode" for any other code, the Daily Sales one included. The lock-out is unchanged: five wrong tries lock it for a minute.
  - **`add_live_orders_to_portal.py --revenue-passcode`:** makes up a passcode (three words and two digits), shows it once, and stores only its PBKDF2 hash in `.env` as `REVENUE_PASS_HASH`.
    - Running it again gives a new passcode; that's the reset.
    - `DAILY_SALES_PASS_HASH` is never touched; `--finance-passcode` still resets Daily Sales only.
  - **`regional_revenue_page.html`:**
    - the box is now headed "Regional Revenue passcode" and says the Daily Sales one doesn't open it;
    - the passcode is kept in the tab as `sdiRev`, apart from Daily Sales' `sdiFin`;
    - a hidden "Regional Revenue" username, so Edge saves it under that name instead of over the Daily Sales one.
  - The guide, the board write-up (question 10 now asks who should have it) and the architecture section, with their PDFs, are updated.
- **Tested:**
  - with no `REVENUE_PASS_HASH`, the screen says it isn't set up;
  - the Daily Sales passcode is refused (403), and the screen's own passcode opens it (200);
  - five wrong tries give 429;
  - Daily Sales refuses the Regional Revenue passcode and still takes its own;
  - running the command twice keeps one line in `.env`;
  - Python 3.10 compile check.
- **To deploy:** PC pull + robocopy; on the server, `--apply`, then `--revenue-passcode`, then restart. Until the passcode is made, the screen stays locked with the "isn't set up" message.
- The passcode is given in person or by phone, never by email.

### 6 Dec – Estimate → Sage X3: the part code from a Part No. box; the Drawing No. box is the SDI drawing number + revision (Dave)

- **Dave (2 Dec):** "Importer is using DRAWING NUMBER box on the estimate for identifying the PARENT PART. We will need that box to import the SDI Drawing Number + SDI Revision Number into SAGE from the estimate. How about we use this cell when importing for the PARENT PART?"
  - His screenshot of the cell didn't come through with the email. So the box is found by its **label**, not a fixed cell, and works wherever it is put.
- **Built (`est_to_x3.py`, `est_workbook.py`, `est_run.py`, `est_x3_page.html`):**
  - **`part_no_box`:** a label "Part No." (or Part Number, Part Code, Parent Part, Part #) in header rows 1–8, any column A–N.
    - The value is the first filled cell to its right, up to four columns along, stopping at another label.
    - The materials' own "Part code" column heading is on row 10, so it is never taken.
  - **With the box:**
    - the part code is that value, through the migration's code rule;
    - the Drawing No. and Rev boxes are the **SDI drawing number and revision**.
    - They go in the product's **Description 2 as "Drg <drawing> Rev <rev>"** (a new part only, as before). A note in brackets after the drawing number is left out.
    - If that's over 30 characters, only "Rev <rev>" goes in, with a WARN.
    - A blank box **stops** the run with a message, unless a part code is typed on the page. The drawing number is never used as the part code then.
    - A blank Drawing No. box is a WARN.
  - **Without the box,** the estimate is read **exactly as before**. Checked by building the old and new code side by side, with and without a part code typed on the page: the Gift Card, Dave's compact estimate and DAVE4 give the same product, BOM, route and cost files.
  - **Shown to the user:**
    - the check page and the write-up workbook say "Part code (the Part No. box)" with its cell, and "SDI drawing number / revision";
    - a new INFO line says where the part code came from;
    - an estimate with no box gets an INFO suggesting one;
    - the page's user guide and the README explain it.
  - **Tested:**
    - with the Part No. box: in a merged box (C2 / D2:E2), as "Part #" with a number typed as a number (11673), and in the compact layout;
    - with the box blank, with and without a part code typed on the page;
    - with a drawing number too long for Description 2, and with the Drawing No. box blank;
    - DAVE4 with a box still stops, because it builds several parts;
    - the page was run on a test copy with no script errors.
- **Sage X3's own SDI Drawing Number / SDI Revision Number product fields** (seen in Marc's demo) aren't in the ZSDIITM import template. Their import names are still to come from Acuity, and they are never guessed. Until then Description 2 carries them.
- **Next:**
  - Dave adds a **Part No.** box to the estimating template, for example C2 with the value in D2 (row 2 is empty), and confirms that's the cell he meant;
  - ask Acuity to add the two SDI fields to ZSDIITM.
- `est_x3_page.html` is also committed to `main-2026` (`sdi-intelligence-backend/`), so a portal deploy carries the same page.

### 6 Dec, 12:45 – Regional Revenue passcode made on the server; main-2026 holds every Sage X3 server file

- **Server:** `--revenue-passcode` ran at 12:42, with a backup of `.env`. `--apply` found nothing to do: the guard had already copied the new code after the robocopy.
  - The passcode was pasted into the chat, so James makes a new one (run it again, not pasted) and restarts the service. That restart is also what makes the portal read the hash.
- **`main-2026` at 2e9d98a4:** all 13 files the installer puts on the server match this branch, file by file:
  - the five route modules, `guide_ask.py`, `tracker_export.py`, `system_architecture.html`;
  - the five pages.
- **The laptop chat's merge must include 2e9d98a4 before it deploys.** Its check compares against the `main-2026` it fetched earlier. A merge from before 11:45 would put back the old Regional Revenue code (Finance passcode), with the guard already gone.
- **After that deploy:**
  - only `main-2026` reaches the portal folder (`push-to-server.ps1`, which refuses a tracked `.env`);
  - `--apply` is not run again;
  - `--revenue-passcode` / `--finance-passcode` still work, because they only write `.env`;
  - the engines stay in `C:\SDI_X3\repo` (pull + robocopy);
  - this branch, which still tracks the old `.env`, is never merged into the laptop's branch.
- **12:49:** a fresh Regional Revenue passcode was made (not pasted). It was made after the 12:45 restart, so it needs one more restart; until then the earlier, pasted passcode is the one in use.
- **James: "can we do for the sales one also?"** Daily Sales gets a new Finance passcode with `--finance-passcode`, then one restart for both. Selina and Charlotte need the new Daily Sales passcode in person; the old one, and Edge's saved copy of it, stop working.
- **Marc's reply to James Ryan** (product / customer / transaction attributes) is reflected in the build: the source is worked out per invoice line from the purchase order, because the same product can come from different places. It isn't in the board write-up yet. The order-level refinement (the line's own works order or back-to-back PO first) is still to build.

### 6 Dec, 13:30 – Regional Revenue: the order's own works order or project PO first; Acuity's advice answered in the board write-up

- **James:** "yes, we need to do this, then get the email to James. This is me heading off Marc doing a development. I want to control the narrative and bring everything in house as much as possible."
- **`regional_revenue.py`, the rule order is now:**
  1. tag;
  2. **the order's own evidence:**
     - a works order line for the product made for this sales order (`workOrderProductLine.salesOrder`) = in-house;
     - else a PO line for the product on this invoice line's project (`project { id }` on both) = that supplier's country;
  3. made (FGML / PHANT);
  4. the product's latest PO before the invoice;
  5. Unclassified.
- **Two safeguards:**
  - **A project billed to more than one customer** (e.g. the migration's P00003) is general, not an order's own. It isn't used for matching, and a note lists it.
  - **A PO on another job's own project** doesn't set the product's "latest PO" for other orders, unless the product has no other PO.
- **What it reads:**
  - only field names already in `x3_api.py`, none guessed;
  - `wo_products` is added to the screen's Read fresh: the lean works-order lines Live Orders already reads, with no status filter, so finished works orders count;
  - nothing new in Sage X3.
- **Tested on the made-up data:**
  - with no works orders or projects, all 1,047 lines are unchanged;
  - the order with its own Polish project PO → Poland, while that product's other orders stay China;
  - the order with a works order → in-house;
  - a general project → not used;
  - a tag still wins.
- **Documents:**
  - the page's "How it works" (from the engine's rules);
  - the user guide;
  - the board write-up:
    - a 5-step flow;
    - a new section, **"Acuity's advice, and how the screen answers it"**: product, same product in different scenarios, customer, project, shipping destination and design. "Nothing has to change in Sage X3: no new fields, no development, no extra keying";
    - 7 data sets;
    - an updated assumption;
    - **question 10**: a UK / export split from the deliveries' destination (it replaces nothing: the passcode question is 9);
    - "Next" no longer says to agree the tag's home with Acuity;
  - the architecture section;
  - all three PDFs;
  - the screenshots were retaken on the made-up data, with two made-up works orders.

### 6 Dec, 13:45 – For Charlotte: the screens and who shaped them; the automated reconciliation (with Claire and Charlotte)

- **James:** for Charlotte, a page of every SDI Intelligence app, which are relevant, and who helped with each. Also a separate document on the automated online reconciliation, with a screenshot, how it will work, and that Claire and Charlotte have been working on it. It follows the 4 Dec `Finance_data_migration_explained`.
- **`SDI_Intelligence_built_with_the_team.html` / `.pdf`** (`make_team_overview_for_charlotte.py`), with an at-a-glance table and a card per screen: what it does, what it replaces, how they shaped it, its link and a test-data screenshot. Shaped with:
  - Live Orders: James Ryan, Dave, Simon, Rachael;
  - capacity: Rachael;
  - Prototype Orders: Simon, Dave;
  - Search: Selina, Dave;
  - Estimate: Dave;
  - Commercial Invoices: Lee Merrill;
  - Daily Sales: Selina, Sue Rogers;
  - Regional Revenue: James Ryan;
  - Tracker: Sue, Selina;
  - reconciliation: Claire, Charlotte.
  - The rest of SDI Intelligence comes from the portal's own catalogue (`services.json` on `main-2026`), split into "of interest to Finance" (Data Migration, Monday2Friday, Finance Agent, Chief of Staff Agent) and the other workstreams. The pilot account's customer name is left out.
  - Credits only state what happened: for example, the 160-figure Daily Sales check is described as a check against the spreadsheet, not as Selina's test.
- **`Finance_automated_reconciliation.html` / `.pdf`** (`make_reconciliation_note.py`):
  - the three checks and the scripts behind them;
  - the eight reasons a difference can have, and the walk to the penny;
  - the track record: 17 Nov three-way to the penny; the 2 Dec rehearsal counts;
  - **how the online version will work**: a Reconciliation Sage X3 screen, Finance only, that runs after every load, shows the walks, lets Finance agree each difference, then Claire and Charlotte sign off, with an audit pack in Excel;
  - what Finance needs to provide.
  - **The screen doesn't exist yet**: its picture is a **mock-up** (`user_guides/mockups/reconciliation_mockup.html`). It's labelled so, with made-up codes and figures that tie; no names appear on the agreed rows.
- **`SDI_Intelligence_overview`** (the 3 Dec quick guide) now has Regional Revenue and the Capacity tab.
- **13:30, James's feedback on the team, for Charlotte:**
  - It's in the Charlotte email and in a copy of the document made only for her (`SDI_Intelligence_built_with_the_team_for_Charlotte`, scratchpad, sent to James).
  - **Not in git:** the repository is public, and it's personal feedback about named colleagues.
  - The generator reads it from a file passed on the command line, which isn't committed.
  - The git copy keeps only factual credits, updated from James's account:
    - Dave: also Prototype Orders; suggested the BOM / route explorer;
    - Selina: the PO / SO searches, collated Customer Services' go-live questions with Acuity, bringing more of today's spreadsheets into SDI Intelligence.

### 6 Dec, 13:45 – Open-items list added to section 0; Rachael's and the prototype emails re-issued; feedback restructured

- **James:** "we need to be keeping the .md up to date ... we shouldn't ever not remember anything like this". Section **0a** now lists every open email, build, question and server step. Section 0's Regional Revenue lines are brought up to date.
- **Rachael:** every request is built and on the server:
  - the live order date (2 Dec);
  - Loaded by;
  - WO Suggestions;
  - pencilled-in capacity;
  - the capacity charts with Overview cards.
  - The OS symbol is parked, as she asked. Her four questions remain. Her 4 Dec email is re-issued with a short "everything you asked for is in" list.
- **Prototype:** the PROT rule is in, checked on the server. **Not built:** Live Orders for prototype works orders (new **SCRUM-379**). The Simon / Dave email is re-issued and says so.
- **New: SCRUM-380:** step-by-step guides for Estimate → Sage X3 and Tracker Sage X3, the only two screens without one.
- **Charlotte's feedback section** is restructured by person, each with the screens they helped build. It's in Charlotte's copy only, not in git.

### 6 Dec, 14:15 – Estimate → Sage X3: single-part estimates were stopping (fixed); Estimate and Tracker guides built

- **Bug found while taking the guide pictures:**
  - Tim's Gift Card estimate (the standard template, proven 13 / 16 Nov) stopped with "This estimate builds 4 parts".
  - **Cause:** the 2 Dec several-parts check took every value in column A as a part code. The template keeps calculated numbers there in the sheet-steel rows (sheets per unit: 0.0101, 0.0057, 0.0167).
  - So **every single-part estimate with sheet steel stopped from 2 Dec until today.** It also hid the labour-block part code (A63), so the part code fell back to the drawing number.
  - **Fixed (`est_to_x3.col_a_code`):** a number in column A is never a part code.
- **Tested:**
  - the Gift Card: READY, 8 BOM lines, 9 operations, part code from A63, as on 13 / 16 Nov;
  - DAVE4 still stops: 216 real codes in column A;
  - Dave's compact estimate is unchanged;
  - the demo estimate with a Part No. box is READY.
- **Smoke run of every Sage X3 engine** on test data, with Python 3.10 compile of all route modules and engines. Every one ran cleanly:
  - Search on the 2 Dec We are SDI pull: 293 parts;
  - Prototype Orders;
  - the Live Orders extract;
  - Regional Revenue;
  - Commercial Invoices (demo picks);
  - Estimate.
  - There are no automated tests for these screens yet.
- **Guides built:**
  - `Estimate_to_SageX3_how_to.html` / `.pdf` (7 pages), with two made-up estimates (DEMO-0001 READY, DEMO-0002 with a STOP). No customer names or customer part codes.
  - `Tracker_Sage_X3_how_to.html` / `.pdf` (5 pages), made on a copy of the tracker's items.
  - Both use the shared helper `guide_common.py`.
- **Charlotte's page:** the Estimate picture now shows a READY estimate. It had shown the bug's NOT READY.

### 6 Dec, 14:45 – Live Orders: prototype works orders use their own components and operations (SCRUM-379 / LO-13); the laptop deploy checked

- **Fields confirmed** by `x3_api.py fields` on We are SDI (James, 6 Dec; the settings path is taken from the portal `.env`):
  - `workOrderOperationLine`: 109 fields;
  - `workOrderMaterialLine`: 67 fields.
- **`build_live_orders.read_wo_lines`:** when a works order's part has **no BOM or route of its own** (a prototype on STDROUTE), it uses:
  - the works order's own components (`requiredQuantity − consumedQuantity`);
  - its own operations: set-up until started; run = `unitTime / baseQuantity` × (expected − completed), with `timeUnit` hours ×60, else minutes. An operation with nothing left to make is skipped.
  - An INFO check says so, and the expanded BOM shows its own components.
  - **Ordinary works orders are untouched:** they still take the product's BOM and route, as reconciled with Access.
- **Read:**
  - `wo_operations` is added to Live Orders' pull (`run_x3.TRANSACTIONS`, `x3_api.LIVE_ORDERS`);
  - four confirmed fields are added (`operationDescription timeUnit baseQuantity completedSetupTime`), also as optional extras, so an older `api_datasets.json` gets them.
- **Tested** on the made-up 2 Dec test pull (300 works orders):
  - without the works-order files, every works order is **identical** to before;
  - with them, only the prototype works order changes: "No BOM in X3" with no hours becomes "PROTOMISC short 2 (no PO)" and MLAB001 3.5 h (30 min set-up + 2 × 90 min; a finished operation skipped);
  - "no route" goes from 1 to 0.
- **To confirm on real data:** a 3-row trial pull of `wo_operations` (We are SDI), to see `unitTime` / `timeUnit` values.
- **Laptop deploy steps (the laptop chat's 3–9) checked for James:**
  - Before step 3: the laptop branch must contain `0a47355e`, or step 5 ships the old Regional Revenue code with the guard already gone.
  - Step 4 (guard removal) goes only after that check.
  - Step 9: don't email the Monday2Friday code, and the reset PINs aren't built (no reset-PIN code on `main-2026`).

### 6 Dec, 15:00 – The laptop's branch brought up to date before its deploy

- **The check on the laptop** (DESKTOP-GFAAP80): `0a47355e` wasn't in the laptop's copy at all ("Not a valid object name").
- **Fetched** jbgray1874 `main-2026` directly by URL. The laptop already had `932f036e` (Regional Revenue's own passcode); it was missing `2e9d98a4` (`est_x3_page.html`) and `0a47355e` (`system_architecture.html`).
- **Merged** cleanly ("ort"): 2 files, 8 insertions, 6 deletions.
- **Next:**
  - confirm all three commits are in;
  - then the laptop chat's steps 3–8, with the guard removed just before step 5's `-Apply`;
  - step 9 (Kayleigh's code) waits for the reset PINs, and goes by phone.

### 6 Dec, 15:30 – The laptop chat's deploy, checked before running

- **Checked on GitHub:**
  - `bf6e6e22` (the commit step 3 checks for) is on jbgray1874 `main-2026`, so the laptop's merge brought it in.
  - Every portal file the deploy copies that changed this week (`live_orders_routes.py`, `daily_sales_routes.py`, `commercial_invoice_routes.py`, `system_architecture.html`) is the same on `main-2026` as on this branch.
  - No `.env` is tracked on `main-2026` or on the portal branch.
  - Both pushes in step 3 only go ahead if nothing on GitHub would be lost.
  - The passcode options of `add_live_orders_to_portal.py` only write the hash to `.env`, then stop: they don't touch `app.py` or the page.
- **Changes to the laptop chat's plan:**
  - step 4 (guard) after step 5's preview, just before `-Apply`;
  - step 7 also checks Daily Sales asks for the 12:54 passcode and Regional Revenue for its own;
  - step 8 waits for the laptop chat to confirm nothing customer-related or secret is in its new commits (jbgray1874 is public);
  - step 9 on hold.
- **Monday2Friday:** the laptop chat's commands are fine to run, under the rules in 0a.

### 6 Dec, 16:00 – The laptop chat's deploy, steps 3–6 run

- **Step 3 (laptop):** both pushes were fast-forwards (`05825f4d..edcac3f9`) to the laptop's own GitHub copy (jbgraysdi2026): nothing on GitHub was replaced. The laptop's 8071 and 8072 and its estimating runner restarted on `edcac3f9`.
- **Step 5:** 6 files differed and were copied: `app.py`, the portal page, `add_m2f_to_portal.py`, two tests and `push-to-server.ps1`.
  - The green "SAGE X3 SCREENS: this checkout carries them" line showed, with nothing held back.
  - **No Sage X3 screen file was in the list.** The server's copies (`live_orders_routes.py`, `daily_sales_routes.py`, Commercial Invoices, Tracker, the Estimate and architecture pages) were already identical to `main-2026`'s, so nothing was rewound.
  - The engines in `C:\SDI_X3\repo` and `.env` (the passcodes) are never touched by this deploy.
- **Step 4:** `Unregister-ScheduledTask` ran in the server window with no error. The confirming `Get-ScheduledTask` was run in the laptop window, so it's still to be confirmed on the server.
- **Step 6:** `Restart-Service SDIIntelligence -Force` on the server. This also takes in the 12:54 Daily Sales passcode.
- **The check** that the laptop has jbgray1874 `main-2026`: True (already up to date).
- **For the laptop chat:** its second estimating runner slot (`-s2`) is still on `b07a958`; its script says to run `install-runner-slot.ps1` for it.
- **Next:**
  - the guard check in the server window;
  - step 7;
  - step 8 waits for the laptop chat's answer on the public repo;
  - step 9 on hold.
- **Guard check in the server window:** `Get-ScheduledTask -TaskName "SDI X3 screens guard"` printed nothing, so the guard is gone. Next: step 7.

### 6 Dec, 17:00 – Monday2Friday's access code made on the server, like the other two passcodes (SCRUM-381)

- **James:** "the passcode still isn't there.. kayleigh and i need that .. can you do this here?" then "same method as for the other 2 screens we put a passcode on".
- **The problem with the old way:** Monday2Friday's code was made in its own Settings. On the office link nobody signs in, so every visitor counted as an admin: anyone who had the code could change it or turn it off.
- **Built:**
  - `add_live_orders_to_portal.py --m2f-passcode` (this branch), run on the server.
    - It makes up a code in the same three-words-and-a-number style, shows it once, and writes only a salted hash, in Monday2Friday's own format, to `_access.json` in its data folder.
    - The data folder is found the way the portal finds it (`M2F_DATA_DIR`, else `m2f_data`). If that folder isn't there, it stops and changes nothing.
    - Monday2Friday reads that file on every request, so no restart is needed. Running it again makes a new code, keeps a backup of the old hash, and signs everyone out.
  - **`main-2026` 40bdb74b (Monday2Friday):**
    - `POST /api/m2f/access` is refused for everyone, and Settings no longer shows the access-code card.
    - The unlock box, the help, the FAQ and the architecture page say how it's done now.
    - The tests set the code the way the server does, plus a new test that the page can never set, change or turn it off.
- **Tests:**
  - Portal suite: 227 passed (226 before, plus the new one).
  - The command on a made-up server folder:
    - the printed code unlocks Monday2Friday through the real routes, typed in capitals with spaces;
    - the previous code is refused;
    - the page's attempt to turn it off is refused;
    - a missing data folder stops with nothing changed.
- **Ownership:** Monday2Friday was the laptop chat's; James asked for this here. The laptop picks it up with its usual merge of jbgray1874 `main-2026` before its next deploy.
- **Replaces** the reset-PIN spec sent to the laptop chat earlier today. Kayleigh asks James for a new code.

### 6 Dec, 17:45 – Monday2Friday change not deployed; prototype and capacity write-ups; Dave's update; Sue and Lee sent

- **James: "pls let's not deploy this"** (the Monday2Friday server-made code, SCRUM-381). Nothing had been run.
  - `main-2026`: reverted (b1489c00). Its tree is identical to 0a47355e, so the laptop's routine merge before a deploy brings nothing.
  - This branch: `--m2f-passcode` taken back out of `add_live_orders_to_portal.py`, so the PC pull doesn't carry it either.
  - Both kept in history (40bdb74b, f46da3b8) to bring back.
- **Prototype write-up for Simon and James Ryan:** `Prototype_work_whats_new` (HTML + PDF, 4 pages, `make_prototype_whats_new.py`).
  - Covers the PROT rule on the board, a prototype line opened, Live Orders before / after LO-13, and the prototype hours in a capacity week.
  - Pictures are from a test copy with made-up data (MOCK), a 2-off prototype: before, "No BOM in X3" and 0.0 h; after, "PROTOMISC short 2 (no PO)" and 3.5 h on MLAB001.
  - Checked: the other 299 works orders come out identical before and after.
- **Rachael:** the Capacity guide gains section 7 (prototype works orders now count) and a 5th question.
  - Her standard weeks are "less the prototype allowance" (the 19 Oct sheets), because prototype work wasn't in the load before. With LO-13 it is, so prototype hours could be counted twice.
  - The question: drop the allowance, or leave prototype works orders out of the charts.
- **Dave:** an update email drafted: the Part No. box, the single-part stop fixed (any single-part estimate with sheet steel stopped from 2 to 6 Dec), the new step-by-step guide, and his three open questions.
- **Sue and Lee:** James sent their emails, 6 Dec.
- **Send order:** Rachael's, Simon / James Ryan's and Dave's emails go after the PC pull and robocopy, which bring the estimate fix and LO-13 to the server.

### 7 Dec, 07:30 – Server checked up to date; James Ryan's Regional Revenue letter and one combined document

- **Server check (James, 07:09):**
  - `git -C C:\SDI_X3\repo pull`: already up to date.
  - Robocopy to the server: 2,529 files, Copied 0, all identical. The estimate fix, LO-13, the Prototype write-up and the updated Capacity guide are on the server.
  - `C:\ClaudeVision\.sdi-commit` is `edcac3f9`, the 6 Dec deploy. `main-2026` has changed nothing since: the Monday2Friday commit and its undo cancel out.
  - So Rachael's, Simon / James Ryan's and Dave's emails can go once Live Orders is regenerated.
- **James Ryan (James: "state that it's beta and for testing but that we need to get it live and finalised this week"):**
  - Both Regional Revenue documents now say beta for testing, to finalise and switch on this week (from 7 December). The pictures are the 6 Dec 13:03 set, taken after the own-passcode and order-level-rules changes.
  - New: `Regional_Revenue_Sage_X3_walkthrough.pdf`, the board write-up (9 pages, with the 10 questions) followed by the step-by-step guide (9 pages, 11 screenshots).
  - The letter asks for answers by Wednesday 9 Dec, to finalise by Friday 11 Dec.
  - The figures stay test data until Sage X3 goes live on 4 January.

### 7 Dec, 09:00 – Laptop releases checked; SDI Sage X3 Search guide rewritten for Selina, Sue and Dave

- **Server check after the laptop release:** the Sage X3 installer preview on the server says "Nothing to do". Every Sage X3 screen, file and menu item on the server is current.
- **How to check every laptop release from now on:**
  - All 13 Sage X3 portal files are byte-identical between this branch (the server's `C:\SDI_X3\repo`) and `main-2026`.
  - So the installer preview, run without `--apply`, is an exact read-only check of the live portal. It must say "Nothing to do".
  - Routine: before `-Apply`, the "Has every Sage X3 change" check must say True; after the restart, the preview must say "Nothing to do".
  - The laptop chat is asked not to edit those 13 files or the Sage X3 menu entries.
- **The laptop's GitHub copy (jbgraysdi2026/ClaudeVision) can't be added to this session:** same repository name as jbgray1874/ClaudeVision, so both would check out into one folder.
  - Instead, before a release, James runs a `git diff` on the laptop of those 13 files against jbgray1874 `main-2026`. It must print nothing.
- **SDI Sage X3 Search guide rewritten** (`make_x3_search_guide.py`, now on `guide_common`), 9 pages:
  - 8 new pictures on today's screen, from a test copy with made-up customers (Example Stores Ltd and so on), invoices, a credit note, and a three-line order.
  - New: Invoiced and Loaded by; made / bought from the category; PROT parts; a "which part is for you" table; Customer Services' two walk-throughs (a customer's orders, and an order from the customer's PO); a useful-searches table.
  - No column dragging on this screen (Live Orders only), so the guide doesn't mention it.
  - It answers **CSQ-46** (Selina, 13 Nov: "search for and view all the orders loaded under a particular PO"), now marked Answered in the tracker.

### 7 Dec, 10:30 – Regional Revenue: UK / export split built; why the screen showed £0; James's Sage login

- **Why the screen showed £0 (James's screenshot):** it was on **SDI Mig (test)**, which has no sales invoices: Acuity's reload of the transactions hasn't happened. Switch to We are SDI (UAT). If that's also £0, press ↻ Read fresh from Sage X3; it reports an error if Sage X3 can't be reached.
- **James's Sage login (Sage ID, "We could not send the notification"):** that's the push to the Sage Verify app on his phone.
  - Use "Enter verification code instead" with the 6-digit code in the Sage Verify app (it works without the push), or "Authenticate a different way".
  - If neither works, Sage ID's multi-factor sign-in has to be reset by whoever administers SDI's Sage ID accounts (via Acuity or Sage).
  - The portal doesn't use his login: it reads Sage X3 through its own connected application.
- **UK / export split built** (James: "for the revenue view we should do UK / export split"):
  - **The difference from the UK question (5):** the sources say where a product came from (the supplier side; question 5 was about splitting UK suppliers into sub-con and bought-in). UK / export says where it went (the customer side). They are two separate views of the same sale.
  - **Engine (`regional_revenue.py`):**
    - `deliveries` added to the data read and to Read fresh.
    - Each line gets sold-to, its country and how it was decided, as three new fields at the end of each row: first the country of the line's delivery (`salesDelivery { id }` to `shipToCustomerCountryName`); else the customer's `country { code }`; else counted as UK, with a note.
    - All field names come from the field list confirmed on We are SDI.
    - A new rule is shown on the screen.
  - **Page (`regional_revenue_page.html`):**
    - **Sold to** (All / UK / Export) in the filter bar; everything follows it.
    - A UK / export bar under the total, with values and shares; click either part to filter.
    - A **Sold to** column next to Customer on Invoice lines ("(customer)" when it came from the customer's country). The old Country column is now "Supplier country".
  - **Tested on made-up data:**
    - 924 lines placed by their delivery, 123 by the customer's own country;
    - 83% UK and 17% export;
    - Export only gives £1.31m, and the cards and charts follow.
    - The engine compiles on Python 3.10, and the page script parses.
  - **Documents:**
    - The how-to has a new step 6, "UK or export", with two pictures. The Board write-up's question 10 now says built, and so does the row on Acuity's shipping-destination advice. The combined walkthrough is 20 pages.
    - All Regional Revenue pictures retaken. A test customer named after a real retailer is renamed "Sports Retail Demo" in the test data, so it no longer appears in the pictures.
  - **To the server:** PC pull and robocopy (engine and page; no laptop deploy needed), then Read fresh on We are SDI.
- **Laptop check:** `git fetch` failed with "not a git repository" because it was run in `C:\Users\james.gray`. Run it in `C:\ClaudeVision` on the laptop.

### 7 Dec, 12:00 – Marc's second answer: made / bought follows the product accounting code; Ledger check tab

- **Marc Davies (Acuity), replying to James Ryan:**
  - The product accounting code is set from the product category but kept on the product record: FG_MANUF (manufactured finished goods), FG_OUTSRC (outsourced finished goods), RAWMAT (raw materials).
  - Each has its own sales account. Jim Hildreth, 18 Nov: 600100, 600500 and 600400.
  - The source location isn't held in Sage X3.
- **What it means:**
  - His advice and the screen agree, and no Sage X3 development is needed.
  - One gap: the screen took made / bought from the category. A product whose accounting code was changed, but not its category, would make the screen disagree with the sales ledger.
- **The field, confirmed** by `fields x3MasterData.product` on We are SDI: `accountingCode { _id localizedDescription }`.
  - It's read as an optional field: tried on one row first, and left out if Sage X3 refuses, so the 05:30 products read can't fail because of it.
  - For customers the same field's `_id` turned out to be a record key, so the code is read from either the `_id` or the description: FG_MANUF / Manufactured, FG_OUTSRC / Outsourced, RAWMAT / Raw material.
- **Built (`regional_revenue.py`, page):**
  - Made / bought follows the accounting code where it can be read, and the category where it can't.
  - A new reason: "Made in-house (accounting code FG_MANUF)".
  - Notes cover three cases: codes not read yet; codes that can't be read; and products whose code disagrees with their category (the code wins, as in the ledger).
  - A new **Ledger check** tab: revenue by accounting code beside its sales account, with lines, products and how many disagree with their category. The Products tab has an Accounting code column, with "≠ category" where they disagree.
- **Tested on made-up data:** two FGSL products given FG_MANUF count as in-house, with the note. The other codes follow their category. Products without a code fall back to the category.
- **Documents:** both updated: the rules table, the Ledger check section with two pictures, a new row for Marc's point in the advice table, the data-sets table (eight sets, with deliveries), and the assumptions. All pictures retaken. 23 pages combined.
- **To confirm on real data after the next products read:** what the accounting code's `_id` and description actually hold. If the Ledger check shows everything as "(no code read)", send me the note it shows.
- **Optional reply to Marc** drafted in chat, keeping the work in house.
- **7 Dec, after 12:00:** James ran the PC pull and robocopy (UK / export and the accounting code are on the server) and sent Marc the reply. Nothing to run on the server: the screens read the engine, page and reader from `C:\SDI_X3\repo` fresh each time. Next: Read fresh on Regional Revenue (We are SDI); tomorrow after 05:30, the Ledger check tab.

### 7 Dec, 14:00 – Regional Revenue on We are SDI: numbers showing; drill down to the invoice line

- **James, after Read fresh on We are SDI (UAT):**
  - The numbers show: £442k year to date. In-house £133k (30.1%), China £14.2k, Poland £251, sub-con UK £1.5k, design £0, other overseas £0.
  - **Unclassified is £294k (66.3%).** The data starts 21/10/26.
- **"Can it drill down to underlying data?" Partly, already:** a source card, ring slice, column or bar filters everything, and the Invoice lines table lists every line. **Added:**
  - **Engine:** each line keeps the document that decided it: the PO number and date (own project, latest before the invoice, or first after it) or the works order number. Also the invoice line and sales order line numbers. That's four more row fields, 21 in all.
  - **Page:**
    - **Click an invoice line** to open the evidence ("Why: the latest purchase order before the invoice: PO … dated …, from … in …"), the customer and ship-to, the sales order and project, the product with its category and accounting code, quantity and revenue, and the invoice's other lines.
    - Buttons: Show only this customer, Show only this product, and Tag this product (unclassified lines).
    - "See the N invoice lines behind this ↓" under the total.
    - The Unclassified tab adds up what's unclassified **by reason**.
  - Tested on made-up data in the browser: no errors.
  - The guide has a new "Open an invoice line" section and picture. The documents are rebuilt: 23 pages.
- **The 66% unclassified, to look at next:**
  - Likeliest: products bought before Sage X3's data starts (21/10/26) have no purchase order in Sage X3, so "Bought, but no purchase order found".
  - The new reason summary will say which reasons, and how much each.
  - If it's that: the screen already takes a product → supplier-country file from Access's purchase history (`REVENUE_PRODUCT_COUNTRY` in the portal `.env`; `sql/products_by_supplier_country.sql` is the read-only starting point, with Access codes mapped to Sage X3 codes).

### 7 Dec, 15:00 – Dave's answers on Estimate → Sage X3; drill-down document for James Ryan

- **Dave (08:52, cc Tim Wilkes):**
  1. **The parent part is in cell A5.** On the 2 Dec DAVE4, A5 is empty, so it's in his amended copy.
  2. **No Part No. box in the template:** "part numbers don't exist at estimating stage - but we will always use column A when we want to create them".
  3. **Several-part estimates:** yes, each sub-part is its own product with its own BOM and route, and the main part's BOM lists them. That keeps each route under 150 operations.
  - He sent an **amended DAVE4** with the sub-parts added to the BOM, for the top-level DAVE4 parent. **The file hasn't reached this chat yet**: it's needed to build and test.
- **To build once the file is here:**
  - the parent part from A5;
  - each column-A code with its own BOM lines and operations becoming its own product, BOM and route;
  - the parent's BOM listing the sub-parts;
  - the load order: sub-parts first, then the parent;
  - the "builds several parts" stop replaced by this.
- **James Ryan:** `Regional_Revenue_drill_down` (HTML + PDF, 5 pages, `make_regional_revenue_drilldown.py`). It covers from a figure to its lines, the lines, a line opened (its PO or works order), unclassified by reason (with the two-thirds unclassified on the test system and its likely fix), and the week's other news: UK / export (his question 10) and the Ledger check. Email drafted in chat.

### 7 Dec, 09:35 – Several-part estimates built (Dave's DAVE5)

- **Dave's amended estimate** (DAVE5.xls): `PARENT PART` in A4, `DAVE4` in A5. Every line has its part code in column A. DAVE4's own lines: 95 materials, plus 21 BOM lines `DAVE4SUB1`–`21` (rows 88–108; SUB9 × 4; SUB12, 13, 14, 19, 20 × 2) and 2 labour lines. 21 sub-parts, each with its own sheet, boards and labour.
- **Before:** it stopped at once: "The Part No. box is blank (its label is in A4)". The code is under the label, not beside it.
- **Built (`est_to_x3.py`):**
  - **The Part No. box:** the value can be under the label as well as beside it (A4 / A5).
  - **Parts:** every line read carries its column-A code. In the template layout, a code that isn't the parent's is a sub-part (two or more such codes, or one that is also on a BOM): its lines become its own BOM and route, and it's its own product.
    - Same category as the parent; Description 2 `Sub-part of DAVE4`; Description 1 from its last labour line without the operation (`BASE FULL ASSY - Rivet` → BASE FULL ASSY).
    - Lines with the parent's code, or none, are the parent's.
    - The parent's BOM lists the sub-parts; those aren't "not a product in X3", because they're made in the same load.
  - **Files:** one per template with every part, the sub-parts first (in the parent's BOM order), then the parent. BOM line and operation numbers restart for each part. YITC for the parent only (the estimate's unit cost is the whole assembly's).
  - **Checks:**
    - **STOP:** several parts but no parent code; a part on its own BOM; more than 150 operations in one part's route (replaces the whole-estimate count).
    - **WARN:** a sub-part on no BOM; a sub-part with no materials or no labour; rows with no column-A code.
    - DELIVERY / carriage with no code is a **WARN** (not on the BOM), not a STOP.
    - The "builds several parts" STOP of 2 Dec is gone.
  - **Write-up workbook** (`est_workbook.py`): a Parts tab; the part on every BOM and route line; every product line.
  - **Run** (`est_run.py`): `parts`, `itm_rows` and `multi` in run.json. New sub-parts aren't reported as missing after the live check.
- **Load into Sage X3** (`x3_load.py`, `x3_soap.py`):
  - **Plan:** one record per part per template.
  - **Through the import templates (We are SDI):** one import per template with every part's lines (products, then BOMs, then routes, then the cost), so each sub-part exists before DAVE4's BOM names it. Each part is then read back and checked on its own. A problem on any part stops it before the next template.
  - **Fewer X3 reads:** BOM / route existence is read once per part, and the after-import check is one read, not two.
  - **SDI Mig (GraphQL):** one create per part, in the same order.
  - A one-part run works as before.
- **Page** (`est_x3_page.html`): a Parts tab and tile, the part on each Estimate → X3 line, every product line, a load prompt that counts ("CREATE 22 products, 20 BOMs, 22 routes, 1 standard cost"), and the part on each load result. **It reaches the server with the laptop deploy** (0a).
- **Tested** (no Sage X3 call):
  - **Gift Card and Dave's compact estimate:** byte-identical load files, rows and checks, before and after.
  - **DAVE5:** 22 parts; 96 BOM lines (DAVE4 66, 20 sub-part BOMs); 167 operations (largest route SUB7, 24); 1 STOP, which is Dave's row 66 (BOP METAL 0066, no quantity); 10 WARN (DELIVERY, rows 121–123 with no column-A code, SUB3 and SUB6 with no materials, six other-sheet codes from descriptions).
  - **DAVE5 with row 66 filled, against a stand-in X3:**
    - plan: 65 creates;
    - load: 4 imports (22 products → 97 BOM lines for 20 parts → 167 operations for 22 parts → 1 cost), sub-parts first, every part read back OK;
    - parts already in X3 are skipped;
    - a refused route stops the load and names the part;
    - the GraphQL route makes 64 creates;
    - in the browser: READY, Parts tab, prompt, LOADED, no page errors.
  - **The old DAVE4** (no parent box): STOP "builds 74 parts but has no parent part code".
  - `test_several_parts.py` (new): made-up three-part estimate, build and fake-X3 load. Passes.
- **Guide:** `Estimate_to_SageX3_how_to` (HTML + PDF) has a several-parts section, a Parts tab picture (made-up DEMO-0003), and the new messages. The page's own guide and `README.md` are updated too.
- **Questions:**
  - **Dave:** the sub-part quantity basis; SUB3 and SUB6 have no materials; rows 121–123; the descriptions.
  - **Marc:** sub-part standard costs.
- Jira SCRUM-335 (comment); tracker EST-04.

### 7 Dec, 09:45 – Server has the several-part estimates; the laptop chat's 6 Dec merge re-checked

- **Server:** `Select-String` found `def sub_description` at line 501 of `C:\SDI_X3\repo\sagex3\estimating\est_to_x3.py`, so the pull and robocopy are in. Nothing to restart.
- **The laptop chat's 6 Dec report** (`main-2026` up to `bf6e6e22`; deployed 6 Dec, handover `f08938bf`), checked against this branch:
  - **12 of the 13 Sage X3 screen files** on `main-2026` are byte-identical to this branch's latest.
  - **`est_x3_page.html`** on `main-2026` is the 6 Dec page (`4efaa75b`): nothing is rewound; only today's Parts tab is missing.
  - **`app.py`:** the Sage X3 block is after the HR mount, with the same five modules, each guarded. Correct.
  - **`CLAUDE.md`:** screen code beside `app.py` lives on `main-2026`; engines, runbook, scripts and tracker stay on this branch, synced to `C:\SDI_X3\repo`. Agreed.
  - **Steps 1–6 of that report were run on 6 Dec:** not to repeat. Step 7 (check every screen and both passcodes) is still open in 0a.
  - **Step 8 told James to type the Monday2Friday access code into Kayleigh's email:** against the passcode rule (in person or by phone; never email, Teams or chat). If it went by email, change it.
  - **The laptop chat's note:** `estimating_routes.py` line 22 gives a harmless `SyntaxWarning` (`K:\Operations` in a docstring). To fix on `main-2026` with today's page.

### 7 Dec, 10:00 – Parts tab on main-2026; opening stock and the location types; Search stays without a passcode

- **`main-2026` `a7abb708`** (James: "yes, we need the parts tab"):
  - `sdi-intelligence-backend/est_x3_page.html` from this branch's `f32ca361`;
  - `estimating_routes.py`: the `K:\Operations\Reporting\SageEstimates` path in its docstring had invalid escapes (`\O`, `\R`, `\S`). The backslashes are doubled, so the text reads the same. The same fix is on this branch, so the two copies stay identical.
  - Backend tests: 226 passed, 1 skipped, before and after; the warning is gone.
  - To the server: the laptop's sync, publish and `push-to-server.ps1` (0a). No restart.
- **Opening stock (YA004SMR): why it's held.** It was held on 3 Dec, when the five transaction files went to Ethan (cc Marc, Jim). The questions are in the 3 Dec email and in James's note to Marc:
  1. **Locations:** each Access bin maps to a Sage location from Marc's 22 Oct list, which needs confirming or updating.
  2. **Stock date:** the cut-off (02/12/2026) or the last day of the previous period.
  3. **Cost:** full Access lot cost (material + labour) or Sage's standard cost; with standard cost, the stock value won't match Access.
  4. **PHANT:** 205 lots (~£40k): wait for the S copies, or go to the S codes once those are loaded.
  5. **FGSL:** stock-managed in SDI Mig now? It was rejected in Run 3.
  - The file is built and checked from the same 2 Dec 18:51 cut-off, so it matches the five files loaded. It is built again with the answers.
- **7 Dec, Jim (09:42): We are SDI's location types:**
  - S01A BARD Bardon, DESP Despatch, EXT External Location (Delete BARD…), GDSIN Goods In, INT TO BE DELETED, TUNN Tunnels, WH01 Warehoue 1, WH02 Warehouse 2.
  - They correspond to the types in We are SDI, without INT.
  - He asked whether Marc sent a full location listing for each, and offered to resend.
  - **Against Marc's 22 Oct list** (section 7): it had BARD (2,310), GDSIN (144), DESP (8), EXT (7) and WH01 (1: A001). **TUNN and WH02 are new.**
  - Today 1,213 Access bins (3,986 lots, £2.47m) fall back to A001. Tunnels and Warehouse 2 are likely where many of them belong.
  - **Reply: yes, please resend the full listing, every location code under each type, TUNN and WH02 included.** Also ask whether BARD is being deleted.
  - Our reader can't fetch the list: it sees only locations holding stock.
- **SDI Sage X3 Search: no passcode** (James, 7 Dec).
  - It sits behind the portal's access key, like Live Orders, Estimate and Tracker.
  - It shows purchase and sales prices on its PO and SO lists.
  - Daily Sales, Regional Revenue and Monday2Friday keep their own passcodes.
- **Laptop deploy done (7 Dec):**
  - laptop on `afe3cbf5`; 8071 and 8072 on HEAD;
  - `push-to-server.ps1` preview: 356 files considered, 2 differ (`est_x3_page.html`, `estimating_routes.py`), then `-Apply`. No restart needed.
  - Dave's email now says the Parts tab is live, not "in the next portal update".
  - Seen in the laptop's output, not part of this deploy: the laptop's estimating runner slot `-s2` is on `b07a958`, not HEAD ("run install-runner-slot.ps1"). That's the laptop chat's to deal with.

### 7 Dec, 10:15 – Dave on Live Orders; James Ryan's answers on Regional Revenue

- **Times:** today's entries above were first stamped 17:30–18:30 by mistake. The work happened between 09:35 and 10:15, and the headings are corrected.
- **Dave (10:02, cc Adam Baldwin, Laurisa Boulter), Live Orders:**
  - He loves the part in red on the BOM.
  - He ordered the part (PAINT085, for MFG-S01A000083 on SON-S01A000041) in Sage X3 and "refreshed both". When will Live Orders show it on order?
  - **Answer:** at the next **↻ Regenerate**, with We are SDI selected.
    - Live Orders reads works orders, stock and PO lines from Sage X3 only at a Regenerate. A browser refresh reloads the last board, and the 05:30 overnight read is products, BOMs and routes only.
    - Any open PO line with quantity still to receive counts as on order for that part code (`x3_columns.json`: closed lines and nothing-left lines dropped). The line goes amber, or green, depending on the PO's due date.
    - If it's still red after a Regenerate: send the PO number. A purchase unit different from the stock unit would show the wrong quantity, but not none.
- **The Estimate page's ERROR runs, 08:53–09:17** (DAVE3, DAVE4, Blank Estimate Sheet 2027): these were before the new import reached the server (about 09:45). The likely cause is the part code under its PARENT PART label, which the old import couldn't read. To re-run them. A blank template still stops ("Part No. box is blank"), as it should.
- **James Ryan (09:59): the 10 Regional Revenue questions, answered:**
  1. Hong Kong counts as China: **yes** (built).
  2. **Invoice date, year to date** (built).
  3. Year starts **January** (built).
  4. Raw materials by supplier country: **yes** (built).
  5. **Split UK bought-in from UK sub-con.** He can provide a list of UK sub-con suppliers (to build).
  6. **One "Other overseas" line** (built).
  7. Design work tagged: **yes** (built).
  8. **2026 from Access: yes** (to build).
  9. **Board only for now** (passcode in person). Who tags design products, if Finance doesn't see it?
  10. **UK / export second view: yes** (built 7 Dec, "Sold to").
- **His point:** "UK sub-contracted work often have works orders, so is there another way of identifying those jobs? ... plenty of data fields we can use at part level."
  - **Confirmed in `regional_revenue.py`.** The rules run: tag → the order's own works order (in-house) → a PO on the job's project → a made product → the latest PO. A sub-con job with a works order is counted in-house.
  - **Proposed:**
    - **Part level:** the product's accounting code FG_OUTSRC (outsourced; sales account 600500, Marc's point) beats the works order, so the line follows its PO and supplier country.
    - **Supplier level:** his UK sub-con supplier list, or tags on the screen, marks the UK sub-con suppliers. That splits UK sub-con from UK bought-in.
    - The accounting codes are read from 05:30 on 8 Dec, so the rule can be checked on real codes then (the Ledger check tab).

### 7 Dec, 10:50 – Regional Revenue: James Ryan's answers built (FG_OUTSRC, UK bought-in / Sub-con UK, 2026 from Access)

James: "yes build all three. we give him all that he needs. He's a director." So James Ryan ticks the sub-con suppliers and tags design work himself.
- **Engine** (`regional_revenue.py`):
  1. **FG_OUTSRC beats the works order.** A product whose accounting code is FG_OUTSRC (outsourced, 600500) isn't counted in-house because a works order was made for the order. It follows the project PO or its latest PO; with neither, it's Unclassified "no PO", never guessed. The line's evidence says "WO … set aside: FG_OUTSRC", and a note counts the lines and £.
  2. **UK bought-in.** A new source, `ukbought`, sits beside Sub-con UK.
     - A UK supplier (or one with no country) is **UK bought-in** unless it's **marked sub-con**; then it's **Sub-con UK**.
     - Marks are kept with the screen's tags as `SUP:<supplier code>` = `ukcon` (the existing tag route; Sage X3 product codes never contain a colon), so there's no portal or `.env` change.
     - `meta.uk_suppliers` holds each UK supplier's revenue and mark. Until any supplier is marked, a note says all UK counts as bought-in.
     - Each source has a fixed colour slot (`SLOT`): UK bought-in is slot 8, violet (`#6a4ce2` / `#9887ef`). The display order was re-validated in both modes: worst adjacent CVD ΔE 11.8 light / 10.1 dark, all checks pass.
  3. **2026 from Access.**
     - An optional `access_history.json` in the env's exports folder (in `SETS`, so the screen's cache sees it). Rows end `"access"`.
     - **Same rules, from Access's evidence:** tag → a PO on its works order to a marked UK sub-con supplier (Sub-con UK, `po_wo_subcon`) → the order's own works order (in-house; not for FG_OUTSRC) → a PO for the product on this sales order (`po_so`) → made product (Sage X3 accounting code / category) → latest PO before the invoice (else first after).
     - Codes are matched by the migration's product code rule; customers and suppliers by `XREF_SAGE_BPC` / `BPS`; the customer's Sage X3 country gives UK / export.
     - Only lines dated before Sage X3's first invoice are used, so nothing is counted twice. On We are SDI that's Jan–Oct 2026; from go-live, all of 2026.
- **Extract** (`regional_revenue_history.sql`, read-only), every field one an existing extract already reads:
  - `UDEF_SALES_HISTORY_VIEW_V2`, filtered as the Daily Sales Invoiced tab;
  - `ASC_WOR_TBL` (WOR_ORDER / ITEM_ONLY / SALORD);
  - `POR_TBL` (POR_NUMBER / PART_ONLY / SUP_CODE / ORDER_DATE / SO_NO / COST_WO) plus `ASC_POR_TBL`;
  - `PL_ACCOUNTS.SU_COUNTRY_CODE`; the XREFs.
  - A CHECK grid counts the view's lines by Period year.
  - **Converter:** `regional_revenue_history.py` (SSMS Results To File → `access_history.json`; uses the migration's `read_grids`). The output holds supplier names: PC / server only, never git.
- **Page** (`regional_revenue_page.html`):
  - the UK bought-in card;
  - a **UK suppliers** tab: every UK supplier on the period's lines, with revenue, share, lines, products, "Counts as" and a **sub-con** tick box, which saves the mark (name asked once);
  - "(Access)" on history lines and "from Access" in the line detail;
  - line-detail sentences for the two new reasons;
  - "Made vs bought in" includes UK bought-in.
- **Tested on made-up data** (no Sage X3, no Access):
  - No marks: everything as before except UK £1.19m moving from Sub-con UK to UK bought-in.
  - Marking GBS01 moved £742k to Sub-con UK.
  - FG_OUTSRC on two works-order products set both works orders aside, with the note.
  - A made-up Access extract (300 lines): converter OK; 300 history rows classified (works order in-house 30, PO on works order to a marked sub-con supplier 5, the rest by POs); the screen's first date moved back a year, so "vs same period last year" lit up.
  - Browser: the new card, UK suppliers tab, a tick saved (`SUP:GBS02` with name), the Access lines and detail; no page errors.
- **Documents:** `Regional_Revenue_how_to` (new steps 10 "UK suppliers" with a picture, and 11 "2026 from Access"; rules updated) and `Regional_Revenue_for_the_Board` (James Ryan's answer under each question; assumptions and "where it stands" updated). HTML + PDF, plus `Regional_Revenue_Sage_X3_walkthrough.pdf` (24 pages).

### 7 Dec, 11:15 – Dave's answers: a sub-part's lines are per parent, so divided; DAVE6's typos caught

- **Dave (10:29, cc Tim Wilkes), on the four questions:**
  1. Per one sub-part, or per parent? **"IT WILL NEED TO DIVIDE THE LABOUR QTY BY THE NUMBER OF SUB PARTS ON THE BOM - SO LABOUR ON SUBDAVE19 IS FOR 2 PER UNIT - SO THIS WILL BE DIVIDED BY QTY OF SUBDAVE19 ON BOM WHICH IS 2."**
  2. and 3. SUB3 / SUB6 materials: he put them on rows 121–123.
  4. Descriptions from the last labour line: "YES THAT'S A GOOD IDEA - SAVE TYPING TWICE".
- **Built (`est_to_x3.py`):**
  - Every line of a sub-part (run times and material quantities) is divided by how many of it the parent uses: the sum of the quantities on the BOM lines naming it, taken before any division. Set-up stays (per batch).
  - Materials are divided like labour. The estimate costs every line per DAVE4, and SUB19's 2 bag hook mains go with its 2 sets of labour. **To confirm with Dave**: asked in the email.
  - **A column-A code on no BOM that's close to one on a BOM is a STOP**: "did you mean …?" (`difflib`, cutoff 0.8).
  - The workbook (Parts tab "Lines divided by", the working shows "÷ 2") and the page (Parts tab "Lines ÷"; the working "2 ÷ 323 ÷ 2 = …", "the line is per DAVE4, which uses 2 of DAVE4SUB19") show it.
  - Guide, page guide and README updated.
- **DAVE6.xls** (his upload, twice, identical):
  - rows 121–123 carry `DAVESUB3` / `DAVESUB6`, missing the "4": STOP "did you mean DAVE4SUB3 / DAVE4SUB6?";
  - row 66 (BOP METAL 0066) still has no quantity.
  - With those three fixed (scratch copy): **READY**, 22 parts, 98 BOM lines; SUB3 and SUB6 get their sheet steel.
  - DAVE4SUB19: sheet 0.004457 per SUB19, which is (2/323 + 2/735) ÷ 2; laser run 0.075 min (60/800 × 2 ÷ 2); set-up 5.
- **Tested:**
  - Gift Card and compact estimate unchanged.
  - `test_several_parts.py`: 4 tests pass (division, set-up kept, typo STOP).
  - Browser: Parts tab ÷ 4 / ÷ 2, no page errors.
- **Page:** `est_x3_page.html` changed, so it goes to `main-2026` again (permission: "let's do this work, and can we add in the parts view also") and the laptop deploys it.
- **Access history: James ran the converter first.** The SQL's results file comes first, from SSMS. The UAT exports folder is `C:\ProgramData\SDI\LiveOrders\X3_exports_UAT` (from the server's `X3_EXPORT_DIR`).

### 7 Dec, 10:40 – Opening stock: Marc's FGSL change (stock-managed, FIF); the location listing still to come; Ellis Gee as a user

- **Marc, to Jim (7 Dec):** "FGSL that is still 'Not Managed' which needs correcting and furthermore the stock valuation method is STD which I don't think is correct as they will be bought in... so should be FIF just like Raw Materials". He'll update both if Jim agrees. (Marc's question is to Jim, not James; James has followed up with the points below.)
  - **Recommended: yes to both.** Stock-managed is register 21 (451 products, 1,222 lots, £1.72m, rejected in Run 3). FIF puts bought-in resale stock on the same basis as RAWML.
  - **It should also answer part of question 3 (cost):** with FIF, an opening stock line's price should become its cost (Marc to confirm), so RAWML and FGSL would load at Access's lot cost and match Access.
  - **The points to settle with it (James followed up, 7 Dec):**
    - that the change reaches the 451 FGSL products already in SDI Mig (product and product-site), not only new ones, and is made in We are SDI as well;
    - that X3 takes the SMR line's price as the FIF cost;
    - the method on FGML and PHANT. If it's STD, made stock is valued at the YITC standard, not Access's lot cost (material + labour), so its value won't match Access. Finance (Claire) needs to know that for the stock reconciliation and Simon's end-of-month valuation (REP-09).
- **Locations: not there yet.** Jim's 7 Dec message is the location types only. James asked him to resend the full listing ("Pls send to ensure I have the latest"). Needed: every location code under each type (TUNN and WH02 have none in Marc's 22 Oct list), and whether BARD is being deleted (2,310 of the 22 Oct locations are BARD).
- **So the stock file can't be rebuilt yet.** Still open: the listing and BARD, the stock date, made-product cost, the 205 PHANT lots. FGSL closes once Marc has made the change.
- **Ellis Gee (PM):** James asked Jim to add him as a Sage X3 user. Waiting on Acuity (0a).
- **The history converter** now says what to do when its results file isn't there (SSMS first), and lists the `.rpt` files in that folder.

### 7 Dec, 10:50 – The full location listing: good enough; the 2 Dec stock mapped to it

- **`Locations.xlsx` (James, 10:45): Sage X3's own export of every location, 2,475, with site, location and type.** It is the listing that was asked for.
  - Against Marc's 22 Oct list: the same BARD (2,310, AA01–LF33), GDSIN (144), DESP (8, T001–T008) and WH01 (A001). EXT has one more location, **BARD** (now ALDE, BARD, HARD, LOGX, PION, PNCL, SYST, TPSM). INT has 4 (DESP, GDIN, WH01, WH02): its type is "TO BE DELETED", so they're left out and get no stock.
  - **TUNN (Tunnels) and WH02 (Warehouse 2) are types with no locations yet.**
- **The build couldn't read it as exported:** openpyxl stops on a gradient fill in Sage X3's styles ("Duplicate position"), and the type column comes after the code (22 Oct had it before). `run_transactions.py` now reads it: fills dropped on that error (values only), the type found either side of the code, TUNN / WH02 known, INT left out. Put the file in the run's `ref` folder with "location" in its name.
- **The 2 Dec cut-off's stock mapped to it** (`map_bins.py`, 2,016 Access bins, 8,363 lots, £4.61m):

  | Lands in | Bins | Lots | Value |
  |---|---|---|---|
  | BARD racking (exact or padded) | 1,535 | 2,164 | £1.14m |
  | EXT stores (HARD, ALDE, SYST, PION, LOGX; suggested from the bin name) | 30 | 182 | £0.32m |
  | GDSIN | 106 | 1,858 | £0.20m |
  | DESP (trailers) | 3 | 67 | £0.03m |
  | **A001 (no match)** | **342** | **4,092** | **£2.93m** |

  - Of the A001 £2.93m, **£2.08m (2,480 lots) has no bin in Access at all** (warehouses OS £1.15m, 01 £0.71m, 03 £0.14m, 02 £0.06m, GI, TN). No location list changes that.
  - The other £0.85m is named work areas and people (P COAT, WELD, ASSY, S RACK, MEZZ, CONT, BDFL £161k), plus Access warehouse TN (bin 4, £53k; Tunnels?) and 02 (£65k; Warehouse 2?).
  - **For SDI Mig this is fine:** the stock loads, with A001 as the catch-all, listed lot by lot. **For go-live:** create locations under TUNN / WH02 (and say which Access warehouses or bins go there), or move / count the A001 stock into real locations after cut-over (the go-live issue in section 7).
- **BARD:** the BARD type still has its 2,310 racking locations, and £1.14m of the stock maps to them. Jim's "Delete BARD" most likely means the new EXT location BARD; worth his yes, since if the type went, that stock would need a new home. **Answered 11:30 (log): it is the stray EXT location.**
- **So locations are no longer a blocker.** The stock file waits on the stock date, made-product cost, the PHANT lots and FGSL (Marc / Jim).

### 7 Dec, 11:00 – Stock date 01/12; Dave's engine on the server; a draft stock file from the 2 Dec cut-off

- **Stock date: 01/12/2026 "in the file"** (reply to James's status table). SMR Posted Date = 20261201 (`--stock-date 20261201`). The five files loaded on 3 Dec carry accounting date 20261202. Go-live's stock date to confirm (section 6.9 says 20261231).
- **Server:** James's PC pull (`f872d77..a4000f7`) then robocopy: Copied 0, Skipped 2,536, so the server already matched the PC. The check before it read True for James Ryan's Regional Revenue, False for Dave's engine and page; to check again. Dave's page needs the laptop (`main-2026` `1ef35cec`, still its head).
- **Access history:** the converter ran again before SSMS had made its results file. SSMS step spelled out again (0a).
- **Draft stock file (YA004SMR), built in a copy of the 2 Dec run** (`runs/2026-12-02_stock`, scratchpad, private): the same extract (as at 2 Dec 18:51), Jim's `Locations.xlsx`, `--stock-date 20261201 --hold-phant --fix-credit-notes --required-date 20261204`, checked against SDI Mig's own lists.
  - **The other five files came out byte-identical to the ones loaded on 3 Dec**, so the stock matches them.
  - **In the load: 8,135 lots, £4,528,764.22**, all dated 20261201. Held back 228 lots (£85,884): 205 on PHANT products (128 products, £40,329) and 23 whose product isn't in SDI Mig (18 products, £45,555). Total 8,363 lots, £4.61m, as the extract.
  - **By location:** BARD 2,065 lots £1.12m; EXT 182 £0.32m; GDSIN 1,856 £0.20m; DESP 67 £0.03m; **A001 3,965 £2.87m**.
  - **By SDI Mig category: FGSL 2,545 lots £2.75m; RAWML 4,134 £1.24m; FGML 1,456 £0.54m.**
    - FGSL is 61% of the value. Until Marc makes FGSL stock-managed, those lines fail as in Run 3.
    - With FIF on FGSL and RAWML, £3.99m (88%) loads at Access's lot cost. Only FGML's £0.54m depends on the made-product cost question.
  - 432 lines (276 products) carry a zero cost: Access has none for them.
  - **Not sent.** It waits on FGSL (Marc / Jim), FGML's valuation, and the PHANT lots (held back and listed meanwhile).
- **11:10, James: "we don't want to hold anything back."** So the stock file now holds every lot (`run_transactions.py --stock-all`, new):
  - **8,363 lots, £4,614,648.59, all dated 20261201** (the whole extract). The other five files again byte-identical to 3 Dec.
  - **PHANT lots go on their S copies:** X3 holds no stock on a PHANT, so its 205 lots (128 products, £40,329) are put on the S copy `rebuild/products.py` made for it (FGML, costed as its PHANT; every one of the 128 has one). Listed on "Moved to S copy".
  - **Lots whose product isn't in SDI Mig stay in, listed on "Load first":** 228 lots on **146 products: the 128 S copies, and 18 products SDI Mig lacks** (23 lots, £45,555; 14 FGSL, 4 RAWML). Their product and cost lines are cut from this run's build into `ZSDIITM_load_first_before_stock.txt` (146) and `YITC_load_first_before_stock.txt` (146; 6 at zero cost).
  - **By category:** FGSL 2,563 lots £2.79m (60.5%); RAWML 4,139 £1.24m (27.0%); FGML 1,661 £0.58m (12.6%, S copies included).
  - **What SDI Mig needs before it loads (email to Marc and Jim, cc Ethan, drafted):** FGSL stock-managed + FIF; the 146 products and costs; FGML's valuation method (FGML and the S copies, £0.58m); that a FIF line takes the SMR price as its cost (87% of the value). Also: TUNN / WH02 locations if wanted, BARD, and go-live's stock date.
  - The files: `SDI_Mig_opening_stock_2Dec1851_stock_date_20261201.zip` (scratchpad, private: SMR xlsx + txt, the two load-first files, run summary). Sent to James to attach.
- **Server checked, 7 Dec ~11:15 (James's PC check, all True):** James Ryan's Regional Revenue (`regional_revenue.py`), Dave's dividing and typo check (`est_to_x3.py`) and Dave's Parts tab page (`est_x3_page.html`, by `push-to-server.ps1 -Apply`: 356 files considered, 1 differed). **All of James Ryan's and Dave's fixes are live.** Still to do for them: load the Access history (SSMS first) for James Ryan's 2026 comparison; Dave fixes DAVE6's three column-A cells and row 66.
- **11:19: the stock zip SENT by James** as a reply on Marc's "Location List" (To Marc, Ethan; cc Jim), with `SDI_Mig_opening_stock_2Dec1851_stock_date_20261201.zip`: the two load-first files (146 products, 146 costs), the SMR load file and the SMR workbook, each explained; before the stock: files 1 and 2 loaded, Acuity sets FGSL to stock-managed.
  - **Not in it** (they were in the longer draft): FIF with the FGSL change, and reaching the FGSL already loaded and We are SDI; FGML's valuation; that FIF takes the stock line's price; TUNN / WH02; go-live's stock date. **Follow-up on the same thread drafted, 11:45**, which also says whose job the S codes are (the agreement: SDI's).
- **11:30, Acuity's reply on BARD:** "BARD is now its own Location Type and not part of EXT. Anything related to BARD stock is in the list I have sent. The stray 'BARD' location under EXT will be deleted when RTZ have happened."
  - **Already right in the file sent:** all 2,164 BARD lots (£1.14m) are on the BARD type's racking locations from the list (AA01–LF33). **No lot is on the stray EXT location BARD,** and no Access bin maps to it (checked on the 2 Dec bins).
  - **To keep it that way:** `run_transactions.py` now leaves the stray location out of the list it maps to (`STRAY_LOCATIONS`), so no future extract can put stock there before it's deleted. The mapping on the 2 Dec bins is unchanged (exact 1,539, rule 107, suggested 28, A001 342 bins).
- **11:35, PHANT checked against what was agreed** (Marc's note, "Not sure what may be still open on PHANT"): a PHANT with stock gets a new code with a suffix of SDI's choice, FGML, a BOM only if needed (not for stock); James remaps the stock and creates the code before the stock upload; if they delay it, bring them in later.
  - **The file sent does it:** suffix S (Run 5's, agreed 20 Nov), all 128 PHANT products with stock, FGML, no BOM, 205 lots remapped and listed.
  - **Open:** creating the 128 codes in SDI Mig (the email asked Acuity; the agreement says SDI). The ZSDIITM / YITC load-first files are ready either way; SDI's import route can load them create-only into SDI Mig if Ethan says it's ours.
  - **Beyond stock** (not in the agreement): 102 open SO lines on 50 PHANT products (all have S copies) and 406 works orders on 348 PHANT products (63 have S copies) were held back on 3 Dec. Listed in 0a.
- **11:50, Marc's PHANT note (James: "he wrote this"):** the S codes for PHANT parts with stock are SDI's to create, before the stock upload.
  - **SDI Mig has no Classic SOAP pool**, so the portal's import route (We are SDI only, pool SDIEST) can't create them there. James imports them by hand in SDI Mig: Usage → Imports, ZSDIITM then YITC.
  - The load-first files are split for it (`PHANT_S_codes_for_SDI_Mig.zip`, scratchpad, private): `ZSDIITM_PHANT_S_codes_128.txt` + `YITC_PHANT_S_codes_128.txt`, and the 18 other products as `ZSDIITM_other_products_18.txt` + `YITC_other_products_18.txt`.
  - **What's still open on PHANT, for Marc:** the 128 codes (SDI, next); the works orders and parent BOMs, and the 102 SO lines (the separate email, ~11:44). The follow-up on "Location List" now answers his note.
- **12:00 – The top-up set: nothing held back** (James: "what is the best way to ensure that we don't miss any data ... let's re-create the files with the zip file with an e-mail"). `scripts/top_up.py` (new).
  - **The method:** one cut-off (2 Dec 18:51) for everything; every extract row ends in exactly one place (loaded 3 Dec / this set / Exceptions, with reason and owner), and `0_Everything_accounted_for` shows the three add up per area; master data before transactions; every product, cost, BOM and route a file needs checked against SDI Mig's own lists before sending ("Check before loading": nothing missing); each assumption written down with who confirms it; after the load, SDI Mig read back and compared (`check_sdi_mig_load.py`) with Ethan's import logs.
  - **Adds up:** PO lines 917 = 849 loaded + 67 here + 1 exception; SO lines 3,829 = 3,649 + 159 + 21; works orders 686 = 214 + 420 + 52; stock 8,363 = 0 + 8,363; customer items 843 and supplier items 2,066 all loaded 3 Dec.
  - **Master data (files 1–4):** 563 products (FGML 463, FGSL 61, RAWML 39): **449 S codes of PHANT parts** (with stock, an open SO line or an open works order; 285 new, made for works orders, as code + S, FGML) and 114 products SDI Mig lacks; 563 costs (an S code costs as its PHANT); **BOMs 1,048 lines and routes 1,126 lines on 360 parts** (the 348 S codes with works orders take a copy of their PHANT's BOM 10 and route 10; 12 missing products with works orders take the build's). Every BOM component is in SDI Mig. `PHANT_to_S_codes.csv` lists the 449.
  - **Stock (file 5):** all 8,363 lots, £4,614,648.59, dated 20261201 (unchanged from the 11:19 file).
  - **Orders (files 6–8):** POH 67 lines on 29 orders (16 of them already in SDI Mig with their other lines); SOHPJ 159 lines on 100 orders (52 already in SDI Mig); MFG 420 works orders (406 PHANT ones on their S codes). The import makes new orders, so the 68 orders already in SDI Mig get a second order unless Ethan keys the lines in. Past dates set to 20261209.
  - **Exceptions (not loadable as data, each with an owner):** 21 SO and 1 PO negative-value lines (credit notes: Finance); 39 works orders with nothing left to make; 13 works orders on products with no BOM / route in Access (6 SUBZINC RAWML sub-con jobs, PROTOS ×2, UUL-REMOVE, MS-035526350, BQ13FTPOSBAY, BWSTESTRCDUBR, SUBMETAL198 no route: Production / Marc); rows dropped at the extract for accounts with no Sage code (SO 66, PO 8, customer items 9, supplier items 34: Finance / Ethan, set the account up, then a top-up); WO ↔ SO link (552), WIP (56, £259,229.89), the TB.
  - **Assumptions written in the workbook,** each with who confirms: S codes for works orders with a copy of the PHANT's BOM and route (Marc); parent BOMs left naming the PHANT for now (Marc: MRP could pull twice); held-back lines as their own orders (Ethan); past dates to 09/12 (Ethan: the load day); stock 01/12 at lot cost (Marc: FIF, FGML valuation).
  - **Who loads:** files 1–4 SDI (Marc's note) by hand in SDI Mig (Usage → Imports; no SOAP pool there), or Ethan if quicker; FGSL stock-managed + FIF (Acuity); then Ethan 5–8.
- **14:20 – Jim's FGSL change; the 3 Dec order grouping; the consolidated set** (James: "can you send me the consolidated all combined files? That last one hasn't been re loaded yet").
  - **Jim, 7 Dec: FGSL done in SDI Mig.** "1. Product Category FGSL set to 'Managed' 2. Product/Site Records for FGSL set to 'Managed' and 'FIF' costing method." That covers the FGSL products already loaded (the product-site records), so the stock's FGSL lines (2,563, £2.79m) can load. Still to ask: We are SDI too; FGML's valuation; FIF takes the line's price.
  - **BARD (checked again):** all BARD stock (2,164 lots, £1.14m) is on the BARD racking (AA01–LF33); none on the stray EXT location BARD.
  - **Found while consolidating: the 3 Dec sales and purchase order files grouped some lines under the wrong order.**
    - The extract's `SELECT 'SOH' ... FROM migration.vw_SOH_V2` (and POH) had **no ORDER BY**, so SQL Server returned the lines roughly in product order: 1,008 sales orders came back in 3,004 runs, 262 purchase orders in 591.
    - The build takes "line 1000" as the start of an order (the view numbers each Access order's lines 1000, 2000 ...), so on unsorted rows a run of lines could hold several Access orders. **In the 3 Dec files, 195 of 979 sales orders and 47 of 247 purchase orders mix accounts** (e.g. a TES101 line 1000 followed by three PER100 lines). In the extract itself every Access order has one customer and one line 1000.
    - What SDI Mig did with them depends on how the import tells orders apart (on line 1000: lines under another account's order; on the header changing: orders split). **Ethan to check one:** the order holding TES101's line for 10314-00-01CO (customer ref P10023415322), and whether PER100's lines 10342-00GA1LHS / GA2MID / GA3RHS are on it.
    - **Fixed:** `run_transactions.py` sorts the SOH / POH rows by the Access order number (the first REF_ column, still on the row there) and line before the build; `populate_guides.py` stops if the rows don't start with an order's line 1000; `rebuild/sql/extract_transactions.sql` now orders both grids by REF_ORDER_NUMBER and line. Rebuilt: **every sales and purchase order holds one account, and nothing varies within an order.**
  - **The consolidated set** (`run_transactions.py --load-all`, new: PHANT parts' order lines and works orders on their S codes, new S codes where needed, nothing held back for want of master data; then `top_up.py --consolidated`, new):
    - 0 reset SDI Mig's transactions (Ethan), or everything doubles;
    - 1–4 master data (same as the top-up: 563 products incl. 449 PHANT S codes (285 new), 563 costs, BOMs 1,048 / routes 1,126 lines on 360 parts) and `PHANT_to_S_codes.csv`;
    - 5 stock 8,363 lots, £4,614,648.59 (byte-identical to the 11:19 file);
    - 6 POH 916 lines, 261 orders; 7 SOHPJ 3,808 lines, 1,006 orders; 8 MFG 634; 9 BICY 843 and 10 BISY 2,066 (identical to 3 Dec).
    - **Adds up:** PO 917 = 916 + 1 exception; SO 3,829 = 3,808 + 21; WO 686 = 634 + 52; stock 8,363; items 843 / 2,066. "Check before loading": nothing missing.
    - Past required / expected dates set to 20261209 (2,507 SO, 275 PO dates - the build's RUN_SUMMARY; this line said 4,041 SO until the 7 Dec audit corrected it).
    - `--full` (the merge on the 3 Dec files) was dropped: it inherited their grouping.
- **14:50 – The consolidated zip is everything, not the difference** (James: "this needs to combine ALL data - from the first zip that wasn't sent plus the parts held back"; nothing has been sent today). Checked row by row (line numbers and re-set dates aside):
  - the five files loaded on 3 Dec: BICY 843 / 843, BISY 2,066 / 2,066, POH 849 / 849, SOHPJ 3,649 / 3,649, MFG 214 / 214 - all in;
  - the stock zip: stock 8,363 / 8,363, products 146 / 146, costs 146 / 146 - all in;
  - everything held back on 3 Dec: POH 67, SOHPJ 159, MFG 420, and the master data (563 products, 563 costs, 1,048 BOM and 1,126 route lines) - all in.
  - So POH 916 = 849 + 67; SOHPJ 3,808 = 3,649 + 159; MFG 634 = 214 + 420. Missing: 0.
  - The email is redrafted as the first send of the day (no "replaces the 11:19 zip"). The reset stays: SDI Mig still holds the 3 Dec load.
- **Two fixes in the files' Notes sheet** (`populate_guides.py`, `run_transactions.py`):
  - it said "Data exported 21 October 2026" whatever the extract; it now gives the extract's as-at (2 Dec 18:51);
  - its counts were written before the SDI Mig check held rows back, so the SMR said 8,363 in the load and 0 held. They now follow the hold-backs (8,135 in, 228 held, £4.53m). The data rows themselves were always right.
- **16:10 – James Ryan's documents refreshed for the sub-con works-order rule; the 0 count** (James: "yes refresh the documents for James Ryan ... e-mail and document for james").
  - **The 0 count:** `workInProgressOrderNumber` with a value appears 0 times in today's UAT `po_lines.json`. Either Read fresh hasn't run since the 16:00 deploy (the file is from the 05:30 refresh or earlier), or We are SDI has no PO raised against a works order. Read-only check sent: file time, key count, value count.
  - **Documents** (`sagex3/user_guides`, made by `make_regional_revenue_docs.py` and `make_regional_revenue_drilldown.py`): the rule order is now tag → PO on the order's works order to a ticked UK sub-con supplier (Sub-con UK) → the order's works order (in-house; not FG_OUTSRC) → a PO raised for this sales order, or on its project (that supplier's country) → made → latest PO. Two new pictures (`18_subcon_line.png`, `19_po_for_so.png`) and the rules picture retaken, from a test copy with made-up data. The documents say both Sage X3's lines and Access's 2026 lines follow it (checked in `regional_revenue.py`: the Access classifier has had `po_wo_subcon` and `po_so` since the morning).
  - **Page:** the Sub-con UK line's sentence reworded ("part of the works order was sub-contracted to ..."). To the server with the next PC pull + robocopy.
  - Email to James Ryan redrafted in chat with ONE attachment, `Regional_Revenue_for_the_Board.pdf` (James: "he won't want so many documents"); the step-by-step and drill-down are on the screen (📖 User guide, step 8). James sends it after the PC pull + robocopy.
- **16:15 – The 0 count explained; the documents on the server.** James's server check: today's UAT `po_lines.json` written 16:06:58 (after the 16:00 deploy); `workInProgressOrderNumber` on all 1,098 PO lines, none with a value; `salesOrder.id` with a value on 17. So the fields are read, and We are SDI simply has no purchase order raised against a works order yet. Deployed 16:12 (pull `a54c246..9a12a34`, robocopy 12 files): the refreshed how-to behind 📖 and the line-detail wording. James Ryan's email (one attachment, the board PDF) is ready to send.
- **16:35 – A works-order check for James** (James: "can I check the works orders? Do we have any to check?"). We are SDI has no PO naming a works order (16:15). But `workOrderOperationLine` also has `subcontract`, `businessPartner { code }`, `purchaseOrder` and `subcontractWorkCenter { code }` (James's 15:58 `fields` run), so sub-con work may be recorded on the operation instead. Changes:
  - `x3_api.py`: those four added to wo_operations' optional fields (each tried, kept if accepted);
  - `regional_revenue.py`: wo_operations added to the data sets and to Read fresh (not used by the rules yet);
  - new `regional_revenue_wo_check.py` (read-only, exports folder only): counts and up to 8 examples of each - lines made on a works order for the sales order, FG_OUTSRC set aside, Sub-con UK via a PO on the works order, PO raised for the sales order; PO lines naming a works order / sales order; works orders made for an invoiced sales order; operations with a sub-con supplier (and whether that supplier is ticked) and the `subcontract` values. Tested on made-up data; the screen's build unchanged.
  - Then: if operations name UK sub-con suppliers, add "an operation on this order's works order sub-contracted to a ticked UK supplier = Sub-con UK" to the rules, once the values are seen.
- **16:50 – James's works-order check on We are SDI; a correction.** Results in 0a (Regional Revenue). Two lines made on a works order and two decided by a PO raised for the sales order, to check in Sage X3. No sub-con work on any works order: no operation is sub-contract, and the 1,095 PO "work-in-progress numbers" are WPJ-… (apparently each PO line's own record), not MFG-… works orders. **Correction:** the 16:15 entry said none of the PO lines carried a works order number; that came from a count on the file before Read fresh. `regional_revenue_wo_check.py` section 5 now breaks the numbers down (prefix, `workOrderInProgressType`, how many are works orders).
- **17:05 – Regional Revenue: board pack (Excel + PDF) and more professional charts** (James: "can we also do some exports for james or make the graphs and charts / graphs much more professional?"). All in `regional_revenue_page.html` (no server code): the Excel board pack (.xlsx built in the browser, six sheets, real number formats, filters), the PDF board pack (two A4 landscape pages via print), Change on last year by source, the month chart's £ / Share % and same-month-last-year line, made / bought under the total, two-line top-ten labels, CSV above the table. A "data of" date bug fixed. Guide step 13 and the board write-up updated, pictures retaken. To the server with the PC pull + robocopy.
- **17:20 – Works orders for James Ryan; loading 2026 from Access.** We are SDI's PO work-in-progress numbers are all type supplierOrder (the PO line's own record). James Ryan has 2 works-order lines and 2 PO-for-the-order lines to look at on We are SDI, and no sub-con. The real picture comes from Access 2026: `regional_revenue_wo_check.py` section 8 lists its lines by how decided and suggests the UK sub-con suppliers (UK suppliers on POs costed to invoiced 2026 works orders). James to run the SQL in SSMS, convert, copy to the UAT exports folder.
- **17:35 – 2025 and 2026 from Access** (James: "yes make the extract take both years"; his Copy-Item failed because `access_history.json` hadn't been made - the SSMS step and the converter come first).
  - `regional_revenue_history.sql`: `[Year] BETWEEN 2025 AND 2026`, every Period year flag, with `[Year]` and `[Period year]` on each line; the CHECK grid by year and flag; purchase orders from 2023 (so an early-2025 sale finds its latest purchase).
  - `regional_revenue_history.py`: `--years 2025 2026` (default); keeps the latest year's `'C'` lines (as the Daily Sales report) and, for 2025, the one flag the view uses - with more than one it **stops and lists them** (lines, £) and asks for `--flag 2025=<flag>` (never guessed). Prints each year's lines, £, dates and flag, and how many PO lines are costed to a works order. Older one-year results files still convert.
  - The screen reads it as before ("2025–2026 from Access"): with 2025 in, 2026 compares with 2025 now. Tested on made-up files (one flag, two flags, the old format) and through the screen's build.
  - Guide step 11 and the board write-up say both years.
- **17:50 – Access extract: "Invalid object name 'dbo.UDEF_SALES_HISTORY_VIEW_V2'"** (James's first SSMS run of `regional_revenue_history.sql`). The script had no `USE SDILive;` (every other Access script has it), so SSMS ran it in its default database. Added. Rerun: pick SDILive in SSMS's database box (or pull and reopen the file), Execute, Results To File.
- **18:00 – One command for 2025 and 2026 from Access, no SSMS** (James: "can you not give me clean sql. this is getting a little pathetic now" - the SSMS Results To File step hadn't produced the .rpt twice). New `regional_revenue_history.ps1`: runs `regional_revenue_history.sql` (read-only) on ACCESS-DB01 / SDILive with James's Windows login (as SSMS does from his PC, port 1433), writes `C:\SDI_X3\regional_revenue_history.rpt` in the Results-To-File layout, runs the converter, and copies `access_history.json` to the server's UAT exports folder. Stops with the message at whichever step fails (connection, SQL, converter: e.g. 2025's Period year flags, re-run with `-Flag 2025=<flag>`). PC window: `powershell -ExecutionPolicy Bypass -File C:\SDI_X3\repo\sagex3\production\live_orders\regional_revenue_history.ps1` after a pull. Not run here (no PowerShell in the sandbox); the layout it writes was checked through the converter.
- **18:10 – The one command couldn't log in** (`Login failed for user 'SDI\james.gray'` - as on 22 Nov, his Windows login has no access on ACCESS-DB01; SSMS uses another login). Back to **the plain way** (James's choice on 22 Nov): new `regional_revenue_history_plain.sql` - self-contained, read-only, `USE SDILive`, returns **one grid** (every row labelled CHECK / LINES / WOS / POS / POA / SUPPLIERS, built in a #temp table so no collation clash, blanks never NULL). Paste into SSMS, F5, right-click the grid > Save Results As > Text (Tab delimited) > `C:\SDI_X3\regional_revenue_history.txt`; then `regional_revenue_history.ps1 -From <that file>` converts and copies. The converter reads the single grid (tested, UTF-16 as SSMS may save), and still the multi-grid file.
- **18:20 – Access 2025 / 2026: the Period year flags seen.** James's SSMS grid (the plain SQL) converted until 2025: the view holds 2025 under **'L' (14,911 lines, £37,475,780.57)** and 'C' (2 lines, £0.00). So the flag is Current / Last relative to today: 2026 = 'C', 2025 = 'L'. Run now with `-Flag 2025=L`. The converter now expects 'C' for this year and 'L' for last year (so a January re-run takes 2026 as 'L' without a flag), still stops if neither fits; the script sets UTF-8 so £ shows (it showed as ú).
- **18:25 – 2025 and 2026 from Access LOADED** (James, `regional_revenue_history.ps1 -From C:\SDI_X3\regional_revenue_history.txt -Flag 2025=L`):
  - 2025: 14,911 invoiced lines, £37,475,780.57, 06/01/25 – 31/12/25 (Period year 'L'; 'C' 2 lines £0.00 left out);
  - 2026: 13,973 invoiced lines, £35,603,724.62, 06/01/26 – 07/12/26 (Period year 'C' - the Daily Sales report's Invoiced filter, so it ties to that report);
  - 220 works orders for those sales orders; 22,564 PO lines (115 costed to a works order); 1,282 suppliers. Copied to `\\10.0.0.5\c$\ProgramData\SDI\LiveOrders\X3_exports_UAT\access_history.json`.
  - **To watch:** 220 works orders across two years' sales orders looks low - check whether `ASC_WOR_TBL.WOR_SALORD` holds the sales order as the view's [SO Number] does (the made-product rule still puts made products in-house either way). And on We are SDI, Access stops at Sage X3's first test invoice (early Nov 2026), so Nov–Dec 2026 show We are SDI's test invoices, not Access: 2026 to date reads low against 2025 on the test screen. Offered: on the test systems, Access for all of 2026.
  - Next: reload the screen; run `regional_revenue_wo_check.py` on the server (section 8: Access lines by how decided, and the UK suppliers on POs costed to works orders = suggested sub-con ticks for James Ryan).
- **18:40 – Access for all of 2026 on the test systems; suggested sub-con suppliers** (James: "yes use Access for all of 2026 on the test systems. we should add these in for james").
  - James's check after the load (section 8): Access 26,943 lines £67,764,130.79 on the screen; 85 lines made on a works order for their sales order (£191,815.93); 0 via a sub-con PO on the works order; 0 via a PO raised for the sales order. UK suppliers on POs costed to invoiced 2026 works orders: **PLI500** (5 works orders, £7,941.50) and **MOT501** (1, £3,170.60). Access links few POs to works orders (115 PO lines costed to one), so **the supplier tick is the main route to Sub-con UK**: any product whose latest PO is from a ticked UK supplier counts as Sub-con UK.
  - `regional_revenue.py`: on the test systems (`TEST_ENVS` = SDI Mig, We are SDI) Access is used for every date it holds, and Sage X3's test lines on or before Access's last date are left out (with a note). Live Sage X3 is unchanged: Access stops at Sage X3's first invoice.
  - Suggestions: UK suppliers on Access POs costed to any works order are sent as `meta.subcon_suggested`; the UK suppliers tab has a **Suggested** column ("★ Access: POs on n works orders"), lists them even with no sales in the period, and says how to filter to them. Suggestions only - nothing counts as Sub-con UK until ticked (James Ryan's call; James Gray can tick them too, it records his name).
  - Guide steps 10 and 11 updated. Tested on made-up data (test vs live cut-off, the tab). To the server: PC pull + robocopy.
- **19:05 – James Ryan's email SENT** (board pack PDF; 2025 and 2026 from Access; sub-con on works orders; ★ suggestions; asks by Fri 11 Dec). Server up to date (robocopy done, board pack buttons seen). Nothing left to build for James Ryan or Dave - waiting on them (see 0a).
- **19:10 – James: "Are we still updating .md file? For the generation of the zip files, did we take into account all our rules?"** Yes: 64 runbook commits today. The rules question is being answered by a read-only audit of the three zips (stock - sent; consolidated - ready; PHANT S codes) against sections 1, 1a–1e, 4, 5, 6, 7, 9, 11 and the 2–7 Dec decisions, rule by rule with evidence from the files. Result to be logged here.
- **19:45 – The audit's answer: no, not every rule was applied to the zips.** Checked rule by rule against the files (stock zip - sent; consolidated - ready, not sent; PHANT S codes):
  - **Rule 1c broken in both:** the load-first files (products, costs, BOMs, routes) were cut straight from the build's .txt with no spreadsheet beside them.
  - **Section 9's STOP ignored in the consolidated set:** 117 rows dropped in the extract for want of an account (SOH 66, POH 8, BICX 9, BISX 34) - a non-zero count blocks the hand-over.
  - **Rule "works orders only on FGML / PHANT":** 14 works orders in the consolidated set are on FGSL products.
  - **Rule 1:** the works-order and master-data files don't state the extract they came from; the 2 Dec products extract has no 'as at' at all.
  - **Runbook figure wrong:** the 14:20 entry said 4,041 SO dates re-set; the build says 2,507 (corrected above).
  - The rest held: field counts, characters, V7 codes, site, locations, stock date, accounts known, order grouping, keys and costs unique.
- **20:15 – The rules gate, built into every build** (James: "we shouldn't even be running this.. we know to run this for every extract. this is very poor work." / "ok go ahead"). Section 9 describes it.
  - New `scripts/rules_gate.py`; `run_transactions.py` and `top_up.py --consolidated` run it at the end and stop on a FAIL (no zip).
  - **Build fixes:** `top_up.py` writes each load-first file as a spreadsheet with the build's headings and a Notes sheet, and the .txt from it (`write_load`), so the two can't disagree (1c); the Load order says "LOAD ONCE" on the stock (a second load doubles it); the exceptions wording says a complete new extract, never a top-up (1b); zero-cost products listed for SDI to cost. `build_mfg.py` and `rebuild/products.py`, `boms.py`, `costs.py`, `routes.py` put "Data extracted from Access as at ..." in their Notes (new `common.extract_line`); `extract_products.sql` now writes its 'as at' (`extract_routes.sql` already did).
  - **Rebuilt the consolidated set through it** (`runs/2026-12-02_consolidated_v2`): all 10 load files **byte-identical** to 14:20's; spreadsheets now beside the four load-first files; **FAILS on 5** (the 117 STOP, the 14 FGSL works orders, no 'as at' on the three product-extract files) - no zip. Decisions listed in 0a.
  - **The stock zip already sent:** spreadsheets made for its two load-first files; the .txt written from them are byte-identical to what Acuity has (`runs/2026-12-02_stockall/addendum`). Re-gated with them: rule 1c passes; rule 1 FAILs (the products extract has no 'as at').
- **20:40 – Dave's DAVE8: "is it thinking too much on this bit?"** (his 17:18 email; DAVE8 = the DAVE6 estimate with a fresh parent part). No: DAVE8's BOM names **DAVE4SUB3** (H90) and **DAVE4SUB6** (H93), and their labour rows (192–196, 199) say the same, but the sheet-steel rows **A121–A122 say DAVESUB3 and A123 DAVESUB6** - the same three cells as DAVE6. Let through, those would become two new products nothing uses, and DAVE4SUB3 / DAVE4SUB6 would be made with empty BOMs (no steel). With the three cells corrected (checked here): DAVE4SUB3 gets its 2 sheet lines, DAVE4SUB6 its 1, 21 sub-parts, no stray products. `est_to_x3.py`: the stop now says where the estimate already uses the right code ("rows 121, 122 say DAVESUB3, but the BOM names DAVE4SUB3 (H90); rows 192–196 have DAVE4SUB3 in column A"); test added. To the server with the PC pull + robocopy (engine). Reply to Dave drafted.
- **20:50 – Deployed and sent.** PC pull + robocopy done (the gate, the builders and the DAVE8 message, `04738330`, on the server); James's reply to Dave sent (correct A121–A123).
  - **James: "do we need to regenerate the files for Sage to upload?"** Yes, but from a **new extract**, not by re-running the 2 Dec build (that gives the same 5 FAILs). The 117 dropped rows and the products' missing 'as at' can only be fixed at source; the 3 Dec plan already said the 2 Dec extract is the dry run, not the sign-off run (re-extract at a moment agreed with Finance). The 2 Dec extract predates the DROPPED grid, so the dropped accounts can't be named from it: the new transactions extract lists them one by one. Proposed: the build holds the 14 FGSL works orders back on the Exceptions sheet (owner Marc). **James: "NO WE DONT HOLD ANYTHING BACK" - wrong proposal; see 21:30 and rule 1f.** The stock zip already sent can load as it is.
- **21:30 – "Update the .md so this NEVER happens again ... let's regenerate"; "NO WE DONT HOLD ANYTHING BACK ... WE GET THEM IMPORTED AND HIGHLIGHT THE ISSUES BUT STILL THEY ARE VISIBLE"** (James, on the proposal to hold back the FGSL works orders).
  - **Runbook:** a READ FIRST box at the top of section 0 (fresh extract, nothing held back, scripts only, the check makes the zip, update everything); new golden rule **1f**; section 9 (no "Held back" rows, extract vs file counts, ISSUE status, the STOP must read 0); section 11 "Lessons from 7 Dec".
  - **Build - nothing held back anywhere:**
    - `run_transactions.py --load-all` sets `LOAD_ALL` for the chain; open items keep every row (`keep_all`); works orders on bought-in products are listed (`flag_not_made`); every row on a workbook's "Issues to fix" is highlighted before its load file is written (`highlight_issues`).
    - `populate_guides.py`: a negative value on an order line loads at 0 with the Access value on "Issues to fix" (Finance: credit note) - 21 SO lines, 1 PO line.
    - `build_mfg.py`: works orders with nothing left to make load at the quantity ordered (Production to complete / close), no-BOM / no-route ones load as they are - 52 works orders.
    - `rebuild/boms.py`: zero-quantity, repeat, bought-in-parent and missing-component lines load, flagged (167); `routes.py`: routes on bought-in products load, flagged (93); `products.py`: components of every BOM line now come in (categories unchanged; 'Held back' renamed 'Merged codes' - those codes load as one product); `common.issues_sheet`.
    - `top_up.py`: the hand-over workbook's 'Exceptions' becomes 'Issues to fix', gathering every file's and the check's issues with owners.
    - `rules_gate.py`: FAIL on any "Held back" rows and on extract rows missing from their file; works orders / BOMs / routes on bought-in products and BOM components Access doesn't hold are ISSUE (loaded, flagged).
  - **Regenerated** (`runs/2026-12-02_v3` → `runs/2026-12-02_consolidated_v3`): PO 917, SO 3,829, WO 686, stock 8,363, BICY 843, BISY 2,066 - all of the extract; load first 584 products / 584 costs / 1,099 BOM lines / 1,193 route operations. Check: PASS 120, ISSUE 6, NOTE 3, **FAIL 4** - the 117 dropped rows and the products extract's missing 'as at', both fixed only by the new extract (0a lists the steps). No zip until then.
- **21:45 – James: "SO NOTHING IS HELD BACK NOW? we cannot leave rows out... is this clear?"** Yes. In the build, nothing: every row the extract gives is in its file (counts match for all six files; the check fails otherwise). Still out, at the extract: the 117 rows the 2 Dec extract dropped for want of an account code - they come in with the new extract. Rule 1f now also says the accounts the 18 Nov script left out on purpose (ledger, intercompany, no-address, staff expense, non-suppliers) get codes if they have anything open. Dormant products outside the agreed scope (23,325, "Not migrated") are listed, not held back - bringing them in is James's call.
- **22:15 – James: "do we not need new [scripts] and do they HOLD ALL THE RULES WE NEED?"** No, they didn't. Checked every join and filter in the extract SQL:
  - **`views_v2.sql` dropped rows by design:** sales order lines, purchase order lines, customer and supplier items all INNER JOINed the cross-reference, so any row whose account had no Sage code vanished (counted, but dropped: the 117). **Fixed:** LEFT JOIN; such a row comes through on its Access code (with COLLATE DATABASE_DEFAULT, as the joins), and the build / check flag it.
  - **The account scripts were fixed lists** (27 Oct, 18 Nov): accounts opened since, and those left out on purpose, never got a code. **New `sql/add_open_accounts_to_xref.sql`**: insert-only, explicit COMMIT, a code for every account with an open SO / PO line or ledger item, by the 18 Nov rule, never clashing with a code in either cross-reference; lists what it added. (Accounts that only traded in 24 months, with nothing open, stay with the accounts extract's NEWC / NEWS lists, as on 18 Nov.)
  - **The views silently left out open lines with a blank part or account code** (not even counted). **Fixed:** `extract_transactions.sql` counts them ("... - not in the extract") and DROPPED lists each; a count of completed (status C) lines with quantity outstanding is shown for information.
  - **`run_transactions.py` / `rules_gate.py`:** the STOP reads every "no Sage account" and "not in the extract" count (old labels too); all must be 0.
  - Checked: all three SQL files parse as T-SQL (sqlglot); not run here (no SQL Server). The rest of the extract already held the rules: as-at in every extract, orders sorted by order number, every warehouse, archived items kept, credit-note types.
- **22:40 – James: "only these 2 are new.. why only 4 files to run?"** Right on both. New: `add_open_accounts_to_xref.sql`; changed: `views_v2.sql`, and (same names, new content) `extract_transactions.sql`, `extract_products.sql`. And a complete run is SEVEN extracts, not four (rule 1e; the runbook's own morning list): the four plus `product_suppliers_v4.sql`, `branch_addresses.sql`, `bins_and_delivery.sql` - I had listed only the transaction set. `product_suppliers_v4.sql` now writes its 'as at' too (a labelled grid at the end, read apart from grid 2), and `rebuild/product_suppliers.py` puts it in the file's Notes. Run order in 0a.
- **23:00 – James: "are we not generating this anymore; product_suppliers_v4.sql?" ... "this is really slack. I'm losing confidence here."** He was right: **the product-supplier file (ZSDIITMSUP) was not built from the 2 Dec extract at all.** `rebuild/run.py` built it only when `product_suppliers.txt` and `--suppliers` were both there and otherwise skipped it without a word - the same silent-skip as the rest of today. Fixed:
  - `rebuild/run.py` STOPS (rule 1e) if `product_suppliers.txt` is missing, and uses the target's own `ref/x3/suppliers.csv` when no supplier spreadsheet is given (and stops if neither);
  - `rebuild/product_suppliers.py` (1f): a pair whose supplier isn't in the target yet is loaded and flagged ('Issues to fix', highlighted); only a pair on an out-of-scope product is listed ('Not migrated'); the Notes give the extract's 'as at'. Tested on a made-up extract: the in-scope pairs load, the new supplier's pair is flagged, the out-of-scope one is listed; with no extract the build stops.
  - Swept every file of a complete set (the table at the top of section 0). The one area still not rebuilt whole from the day's extract: **the customer / supplier files** (Run 5's files plus fixes; new accounts added by their own scripts). The check now counts the set's own YA004BPC / YA004BPS files as known accounts and FAILs a transactions set missing any of its six files.
- **23:20 – James: "are we sure this is it? No more re-runs or false starts."** Checked before answering: the SQL list (steps 1-11) is complete; every other input the build needs is already in hand (Jim's location list, Run 5's account files, the S-code list) **except SDI Mig's own lists, last pulled 2 Dec** - added: `x3_api.py pull products customers suppliers --env mig` on the server, the same day as the extract. The new SQL (steps 3, 4, 9) is syntax-checked and uses only column names from scripts that already run, but has not run on SQL Server: if one errors, only that script is fixed and re-run (1-4 are safe to re-run; the extracts only read).
- **23:35 – SDI Mig's lists pulled (James, server, read-only):** products 20,133, customers 303, suppliers 736 - the same counts as 2 Dec, so nothing has been added to SDI Mig since (the 146 products from the stock zip aren't loaded yet). Saved in `C:\Users\administrator.SDI\SDI_X3_exports\2026-12-07`; the build uses these, not the 2 Dec copies. Extract running (steps 1-11).
- **23:30 (21:29 UTC) – Extract, step by step (James, SSMS):**
  - 1 `add_new_accounts_to_xref.sql`: AFTER COMMIT 86 / 83 / 0 (no clashes).
  - 1b `add_new_accounts_2026-11-18.sql`: **ADDED 32 / 35 - first run since 2 Dec**, so the 18 Nov accounts had been missing from the cross-reference since the old DELETE (the root of the 117 dropped rows), and nobody had put them back. AFTER COMMIT 335 / 742, as expected.
  - 1c: "Could not find stored procedure 'add_open_accounts_to_xref.sql'" - the file name was typed into the query window, so SQL Server read it as a procedure name; nothing ran, nothing changed. Re-run by opening the file (File > Open > File).
- **23:45 – Extract run complete (James, SSMS, 7 Dec ~21:35 UTC); files in `C:\SDI_X3\extract_2026-12-07`.**
  - 1c `add_open_accounts_to_xref.sql` (run with Ctrl+A, F5 - a highlighted file name had been run as a procedure): **ADDED 8 customers, 11 suppliers**; AFTER COMMIT 343 / 753. Customers: CWU01 COS101, EUL03 ECO100, KUL02 KAO100, PFT01 PER103, SDI02 SDI100, TIE20 TEC126, VIV01 SDI101, WUC01 WAT102. Suppliers: BRC01 BRI102, CBE01 CHA104, DJE01 DAN100, DWE02 DIL100, KTH01 KAY100, LIA01 LIA100, LTE01 LIZ101, MAL01 MAR103, OSL01 OPT100, SSL02 SPO100, TTE01 TOM100. **For Finance (rule 1f: loaded and flagged, not dropped):** SDI100 / SDI101 are SDI's own companies (intercompany, open sales orders); seven of the suppliers are staff expense accounts (open purchase ledger items).
  - 2 `views_v2.sql`: **all four no-account counts 0.** SOH 3,891 lines / 1,030 orders (942 priced at zero); POH 863 lines; stock 8,478 lots, £4,520,872.40 (2,522 lots with no bin); customer items 881, £9,233,309.51; supplier items 2,212, £6,839,285.69. (2 Dec: SOH 3,829, POH 917, lots 8,363, items 843 / 2,066 - five days of trading.)
  - Extracts 5-12 saved. Next: upload them with SDI Mig's three lists; Claude builds.


- **8 Dec 09:15 – The complete set, built and checked** (James: "on the server... they are there!"; all eight extracts and SDI Mig's three lists uploaded).
  - Extract checked on arrival: one session 21:35-22:06; every no-account / blank-code count 0; products and product-suppliers carry their 'as at' (the new SQL ran).
  - **My mistake, fixed:** `add_open_accounts_to_xref.sql` numbered its 11 new suppliers from 100 (customer band); every SDI Mig supplier is 5xx and customers and suppliers share one code list in X3. Corrected codes (BRI502, CHA502, DAN502, DIL501, KAY500, LIA500, LIZ500, MAR501, OPT501, SPO500, TOM500) - checked against both cross-references and SDI Mig. `sql/fix_new_supplier_codes_2026-12-07.sql` corrects our table; `scripts/apply_code_corrections.py` applied the same to the extract (43 fields, all supplier columns, originals kept, logged); the script now numbers suppliers from 500.
  - **Found and fixed while building:** `--fix-credit-notes` must not be used on this extract (would flip correct credit notes) - now refused after 4 Dec; a new PHANT's stock lot (not in SDI Mig) wasn't moved to its S code - the build now takes its own category for products the target doesn't hold; the check read ZSDIITMSUP as ZSDIITM; 20 BOM components the build holds but SDI Mig doesn't are now loaded first; the hand-over workbook had 2 Dec figures and dates typed in (title, 117 dropped, 552 / 56 works orders, file name) and worked out 'in the extract' from the built files - it now compares the extract's own counts with the set; the account builders' generated SQL no longer DELETEs.
  - **Accounts:** new `build_accounts_load_first.py` - 29 customers (64 addresses) and 15 suppliers the files name that SDI Mig doesn't hold, from tonight's accounts extract with the 18 Nov rules; first in the set (0a-0c).
  - **Result:** `runs/2026-12-07_consolidated` PASSED (127 / 6 issues / 0 fail); zip `SDI_Mig_complete_set_7Dec2206.zip` made by the check. Master data built in full too (`runs/2026-12-07/out`: 19,502 products, 32,036 BOM lines, 33,203 route operations, 14,564 product-supplier pairs).
- **09:20 – Supplier-code fix run (James, SSMS):** CORRECTED 11; the 11 now BRI502, CHA502, DAN502, DIL501, KAY500, LIA500, LIZ500, MAR501, OPT501, SPO500, TOM500 - as the set carries them; suppliers not on 5xx: 0. The cross-reference and the set agree. Next: the zip to Acuity.
- **09:30 – Zip sent to Ethan (James); the open-issues register written** (James: "Do we want to state what the
  workarounds are and assumptions and issues we've worked around etc. that still need resolving - through either the
  users, or me or marc?").
  - Claude Doc "SDI Mig reload – workarounds, assumptions and open issues" (private):
    https://claude.ai/artifact/WhiUtwFQi4qN7StZxhri1m - summary, then one table per owner (James, Marc, Finance, users,
    Acuity), then every workaround with its count. Every count read from the set's files, not from memory.
  - Checked while writing: the 94 rows flagged "account not in the load" (SO 70, customer items 9, supplier items 15,
    PO 1) all name accounts in 0a-0c, so they clear once those load. Selina's two deferred orders (10017141: 19 lines,
    10017198: 2 lines) are in the set in full, one negative line each loaded at 0 for Finance - no standalone file
    needed.
- **10:20 – Regenerating made one command; dormant products left out, with a way back** (James: "leave them out,
  build the bring-across-from-Access step. is the .md up to date so when we have to re generate the files for loading
  we can easily do?").
  - **The .md was NOT up to date** (found and fixed): section 12 still described 27 Oct, and section 0's run-order table
    was 3 Dec's - four scripts short and building with `--hold-phant` (breaks 1f). Section 12 is now the one procedure:
    the 12 scripts with their save-as names, the server pull with its full command, where each file goes, ONE build
    command, the hand-over and the go-live differences. Section 0's old table is marked superseded; READ FIRST points
    to section 12.
  - **New `scripts/regenerate.py`:** checks every input first (the extracts, ref files, the target's three lists, the
    no-account counts, a load day not past), then runs `rebuild/run.py`, `run_transactions.py --load-all`,
    `top_up.py --consolidated` and `rules_gate.py --zip`, stopping at the first failure; writes `REGENERATE.md`.
    **Proven:** on a clean copy of the 7 Dec inputs it rebuilt the set sent to Ethan - 29 files, all 14 load files /
    CSVs byte-identical, PASS 127 / ISSUE 6 / FAIL 0. It stops, naming them, on a past load day or missing files
    (tested).
  - **Dormant products (J3): left out (James).** New `scripts/bring_across.py` (section 12a) builds one on request -
    product, cost, BOM, route and every component the target lacks, components first, by the migration's rules - into
    a folder the Estimate → Sage X3 loader (`x3_load.py plan / load`, create-only, test environments only) takes as a
    several-part estimate. Tested on the 7 Dec run: a dormant product with 28 components → 40 products, 53 BOM lines,
    239 route operations; the loader reads it as 40 parts (checked offline: no Sage X3 call from here).
    `products.build` / `run.py` gain `include` / `--include` (no change without it).
  - Found: 1,166 of the 23,323 dormant products are already in SDI Mig from the October loads; the reload is
    transactions only, so they stay there. Register J3 and M6 (FGML valuation: £587,786 at lot cost vs £643,981 at
    standard for 1,683 made-stock lots, +£56,195 under STD) updated.

- **10:35 – SDI Sage X3 Search: one Description, one search box** (Dave, 09:12: "Could we combine these boxes into one
  search box? To me Description is one thing - it's just that Sage splits it into 3 boxes which is a pain").
  - `x3_search.py`: new `descriptions()` - Sage X3's three description fields as one, joined with " · ", in order,
    leaving out any that only repeats text another holds (the same words, or inside a longer one): nothing lost, nothing
    twice. The parts list has ONE Description column (16 columns, was 18) and one search box (words in any order, from
    any of the three); the part explorer's Description line uses the same rule (it showed repeats before). Only the part
    code is read by position on the page, so nothing else moved.
  - Checked: Dave's example (Description 2 and 3 both inside Description 1) shows once; three different descriptions all
    show; repeats and blanks drop out. On the test copy (made-up data), one search for a word in Description 3 finds it.
  - Guide `SDI_Sage_X3_Search_how_to.html` / `.pdf`: new "One description, one search box" part with a new picture
    (`s1b_description.png`), every picture retaken on the new screen, the column list updated.
  - **To do:** PC pull and robocopy (no restart). Reply to Dave drafted in chat.
- **10:57 – Dave's DAVE8 follow-ups: materials not in Sage X3, and the explorer** (Dave 09:09: "Done it - success! had
  to delete 3 parts as they didn't exist in SAGE ... the 'BOM & route explorer' not showing the DAVE8 BOM and route";
  James: "i thought we created the product and product price file, so if a part doesn't exist, they will be added /
  created? ... we need to try to pattern match"; "YES definitely" to the explorer reading a new part live).
  - **Why the 3 parts:** the estimate made products and costs only for the parts it MAKES (DAVE8 and its 21
    sub-parts). A material not in Sage X3 STOPPED ("set it up in X3 by hand" - Marc, 30 Nov); pre-check had already
    asked X3 live, so the 3 really weren't in We are SDI. Deleting them left DAVE8's BOM short of them and their cost.
  - **Now (`est_to_x3.py`):** asked of X3 live first, then pattern-matched (`Matcher`: the same letters and numbers;
    leading zeros; a code named in the line's description; the same description). A near miss (same digits, letters
    nearly) STOPs "did you mean". Anything else is **created as a new RAWML material** from the line's description
    (a supplier reference at its start goes to Description 3) and cost (line cost / quantity / scrap), first in the
    product and cost files, so it's in X3 before any BOM names it; Purchasing adds the supplier. **This reverses
    Marc's 30 Nov rule - tell Marc.** New WARN: a line whose description names a different X3 code (DAVE8 H25:
    FIXING1112 described as "FIXING1122 - 4.0 x 10mm C/SUNK RIVET" - both in X3; Dave to check).
  - Tested: DAVE8 against SDI Mig's real product list with 3 materials removed and one renamed -> READY, the 3
    created with costs (19.07, 7.87, 0.03), TECHPOLE-1113 matched TECHPOLE1113; the several-parts tests pass.
  - **The explorer (`x3_search.py`):** the Search screen reads the products / BOMs / routes the portal pulls through
    the Sage X3 API at 05:30 (`LIVE_ORDERS_OVERNIGHT`); orders and stock at a Live Orders Regenerate (products / BOMs
    / routes again only when over 24 hours old). Now a part not in that read is read from the API when explored
    (read-only, the estimate loader's filter forms), with its parts the read lacks (up to 40), and merged into
    today's files - the parts list and Live Orders see it too until the next read. Tested against a fake Sage X3
    and in the browser on made-up data; first real use is Dave's next look at DAVE8.
  - **To do:** PC pull and robocopy (no restart). The Estimate page's help text changed too
    (`est_x3_page.html`): it goes with the next laptop deploy. Reply to Dave drafted in chat.
- **11:20 – James's manual We are SDI pull (products 16,694, BOM lines 30,395, route operations 32,301) went to the user folder, not the portal's** - my command didn't set `X3_EXPORT_DIR`. Copied across with robocopy (products / boms / routes). Trap added to section 11. We are SDI holds 16,694 products against SDI Mig's 20,133 and the 7 Dec build's 19,502 - to check with its products.csv (DAVE8's missing materials).
- **11:20 – "SDI Intelligence need to read from Sage X3, not from files ... we have the Sage X3 API access" (James).**
  - Where it stands: every screen already reads Sage X3 through the API (read-only connected application) - but the
    big lists (We are SDI: 16,694 products, 30,395 BOM lines, 32,301 route operations; a full read takes 10-20 min)
    are read at 05:30 and saved, and orders / stock at a Live Orders Regenerate; the screens open from that copy.
  - The way to keep them current with Sage X3: (1) one part / one order read live when opened (the explorer does,
    since today); (2) the lists topped up every few minutes with only what changed in Sage X3 since the last read -
    which needs X3's last-changed field and a 'changed since' filter; (3) a live 'contains' search, only if X3's
    filter takes one. None of these names is guessed: new read-only `x3_api.py live-check --env uat` finds them (time-like
    fields per data set and whether `_gt` is accepted; `_regex` / `_like` / `_contains`; one part's read time) and
    saves `x3_live_check_uat.txt`. James runs it on the server after a PC pull and robocopy; the design follows its answer.
- **11:28 – The top-up: the screens kept within 5 minutes of Sage X3** (James: "The lists are topped up every few
  minutes with only what changed - how do we do this? update the user guide and system architecture also").
  - **live-check on We are SDI (11:21):** every data set has `_updateStamp` [Datetime]; X3 takes
    `{_updateStamp: {_gt: '2026-12-07T00:00:00Z'}}` (a date alone is refused: "The date cannot be parsed") in 0.2-0.5 s;
    `_regex` works on code and description (0.3 s); one part 0.2 s, DAVE8's 61 BOM lines 0.2 s.
  - **New `x3_api.py sync --env <env>`:** for each data set the screens use, only the records changed since its last
    round (5 minutes' overlap), merged into the copy by key (product code; order + line; works order + line ...); a
    changed BOM / route re-read whole for that part (lines taken off go too); stock read in full when anything that
    moves it changed and every 30 minutes (X3 deletes a stock record when it's used up). A record deleted in X3 has no
    stamp: the 05:30 and Regenerate full reads still catch those. Never while a full read is writing (`pull` now leaves
    `_full_read_running.txt` in the exports folder); files swapped in whole; `sync.log`, `sync_state.json`.
  - **New `x3_sync.ps1`:** one round for We are SDI then SDI Mig, with the portal's settings
    (`C:\ProgramData\SDI\x3_api.json`, exports `C:\ProgramData\SDI\LiveOrders\X3_exports`). Task Scheduler every 5
    minutes, as SYSTEM:
    `schtasks /Create /TN "SDI Sage X3 top-up" /SC MINUTE /MO 5 /RU SYSTEM /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\SDI_X3\repo\sagex3\integration\x3_api\x3_sync.ps1" /F`
    (stop it: `schtasks /End /TN "SDI Sage X3 top-up"`; remove: `schtasks /Delete /TN "SDI Sage X3 top-up" /F`).
  - Tested against a fake Sage X3 on made-up data: a new and a changed product, a BOM line taken off, a changed order
    line, used-up stock, a quiet round (11 queries), a round skipped while a full read runs.
  - **Docs:** system architecture - new "How the screens stay current with Sage X3" section and diagram, Search / Live
    Orders / Regional Revenue text, "Top-up" in the glossary (laptop deploy); Search guide and the explorer's wording.
  - Dave's changes from this morning (one Description; materials matched or created; the explorer's live read) are on
    the server since James's 11:20 pull and robocopy. Emails to Dave and Marc drafted in chat.
- **11:38 – Top-up switched on; sub-parts PHANT; laptop deploy staged.**
  - **James's manual round (11:31):** We are SDI 17.3 s - 2 suppliers updated, 3 new sales order lines (entered after the
    08:49 Regenerate), stock read in full (722); SDI Mig 12.7 s, nothing changed, stock 0 rows (SDI Mig holds no stock
    yet). Scheduled task "SDI Sage X3 top-up" created (every 5 minutes, SYSTEM). sync.log after a few minutes still
    showed only the manual round - to confirm with `schtasks /Query`; the script now logs every scheduled run, as whom
    and any error, to `C:\ProgramData\SDI\LiveOrders\x3_sync_task.log`.
  - **Safety added:** an empty answer never replaces a copy that has rows (SDI Mig's stock came back 0); a data set's own
    filter (if `api_datasets.json` gives one) is kept, ANDed with the stamp.
  - **Sub-parts PHANT** (Dave 09:32: "make our sub parts PHANTOMS - on DAVE8 it's putting them in as FGML"; Marc 10:23:
    "Yes, sub-assemblies will be PHANT as standard. If you ever need to make a sub assembly ... and hold stock of it, then
    it will be given a different part number ... (the stocked one would be FGML)"). `est_to_x3.py`: column-A sub-parts are
    created PHANT; the parent keeps its category. DAVE8: 21 PHANT, 3 RAWML, parent FGML. The 21 DAVE4SUB parts already
    in We are SDI stay FGML (a product X3 has is never changed by the tool) - change by hand if wanted.
  - **Open with Marc:** does a phantom's ROUTE go onto the parent's works order? If not, the sub-parts' labour (most of
    DAVE8's) is on no works order - then it should move to the parent's route. Asked in the reply.
  - **Laptop deploy:** `est_x3_page.html` (help: materials matched / created, sub-parts PHANT) and
    `system_architecture.html` (the top-up section) on `main-2026` as `3e4ccfc2` - two files only. Laptop: merge
    `main-2026`, then `push-to-server.ps1` preview and `-Apply`; no `--apply` of the installer.
- **11:51 – The top-up confirmed running on the server; repeated rows fixed.**
  - **Confirmed (James):** `schtasks /Query` - Last Run 11:38:01, Last Result 0, next 11:43, as SYSTEM.
    `x3_sync_task.log` from 11:43 (the new script): `==== ... as SYSTEM`, uat exit 0 (5-6 s), mig exit 0 (1.6-2.2 s).
    We are SDI's `sync.log` has rounds at 11:38, 11:43 and 11:48; at 11:48 one route changed in Sage X3 and was re-read
    whole for its part.
  - **Flaw seen in the log:** every round reported the same 1 supplier and 3 sales order lines "changed" (since 10:18 /
    09:29 UTC), so stock was read in full every round. Cause: each ask goes back 5 minutes before the last change seen
    (a record saved just then may land late), so rows stamped inside those 5 minutes came back every round until
    something newer changed. The copy stayed right (the same rows were swapped in again), but the log misled and stock
    was read every 5 minutes instead of every 30.
  - **Fix (`x3_api.py` sync):** each changed row's signature (row + stamp) is kept in `sync_state.json` ("seen"); a row
    handed back again unchanged is neither counted nor applied, and doesn't set off a stock read. A row changed again
    has a new stamp, so it still comes through. Tested against a fake Sage X3: round 1 applies 3 new SO lines and a
    route (stock read); rounds 2-3 "no change", no stock read; round 4 picks up one line changed again (stock read).
  - **To do:** PC pull and robocopy (the task picks it up on its next round; nothing to restart). The first round after
    has no "seen" yet, so it reports those rows once more, then goes quiet.
- **12:02 – Product groups for customer reporting (SCRUM-382, LO-14).** SDI: group products for certain customers
  (standard / repeat lines, or a purpose such as ticketing), then report stock, usage, WOs and POs in progress for
  them; Access does it with a shared description 2. Marc: 5 product statistical groups, free to use - decide with James.
  - **What Access holds (7 Dec run, 19,502 migrated products):** 3,024 have a description 2 (1,948 values, spellings
    merged), already loaded into Sage X3's description 2 as it is. Real groups (A Line 183, STANDARD LINE 145, HORTI 64,
    A Line Renewal 35, a few smaller ranges) sit next to price notes, print notes (3 spellings) and checks. Ticketing
    was never a group: 365 products mention tickets, 30 of them in description 2. The ranges are each bought by several
    customer accounts, so the customer isn't a group field - it comes from the orders.
  - **Proposed:** 1 Range, 2 Purpose, 3 Stock policy, 4 Revenue source (Regional Revenue's design tag), 5 spare; pick
    lists in Sage X3, one value per field per product.
  - **New `scripts/product_groups_sheet.py <run> <out.xlsx>`** (read-only): Description 2 values (products, stock, open
    SO / WO / PO, customer accounts, looks like, proposed group, SDI's keep / merge / leave out), Products, Ticketing,
    The five groups. Workbook in the scratchpad (data, not git).
  - **Search tool:** a Groups view (pick a group: stock, needed, on WOs, due on POs, usage, customers; drill in), from
    description 2 until the statistical groups are loaded. Not built - waits for the decision. **SUPERSEDED 12:15:**
    built on Sage X3's statistical groups only - no description 2 / Access data in any report (James 12:05).
  - **To do:** James with SDI (the fields, the list, who sets a new product's group, go-live or after), then Marc
    (the lists in Sage X3; statistical group columns on ZSDIITM or a small update). Find the GraphQL field with
    `x3_api.py fields x3MasterData.product` before building.
- **12:15 – Product groups report built, on Sage X3 only; the two environments can't mix (SCRUM-382).**
  - **James (12:05):** "we are building a SAGEX3 solution. we are not to take anything for any report for SDI Intelligence
    for anything. Selina was merely saying what she has in access today but that she wants in sagex3 from jan 4th, so we
    build a report in SDI intelligence to switch between the 2 environments for her to test until go-live. the reporting
    off files for caching and speed. we have to ensure that when we switch environments - mig and wearesdi that we don't
    mix them up." So: no report reads Access or description 2; `product_groups_sheet.py` is at most a migration aid
    for filling the groups in Sage X3, never a report source. The "group by description 2 meanwhile" and "load
    Access's 12 months of usage" ideas (12:02, chat) are withdrawn.
  - **`x3_api.py`:** `product_groups_set()` finds where Sage X3 keeps the products' statistical groups in its own saved
    schema (x3_schema.json): the node named product...statistical... (not a category's), with the fields the schema
    lists - as the customers' `customerStatisticalGroups` (code, denormalizedIndex, value). None in the schema: not
    read. Pulled with Live Orders' read (optional: a refusal doesn't fail the read); the top-up re-reads a product's
    groups whenever the product changes (by code, the same way as a BOM's lines).
  - **Environments never mix:** a day folder now says which Sage X3 it came from (`environment.json`, else the pull's
    `api_log.json` endpoint). Every screen's reader (`prototype_orders.newest`) and the top-up (`_newest`) skip a
    folder from the OTHER environment; the top-up refuses to write into one (FAILED line, nothing changed); the Search
    screen names any folder left out. On the page each load is numbered: an answer that lands after a switch, or says
    it's from the other environment, is dropped (found in testing: a slow We are SDI answer could otherwise land on SDI
    Mig's screen). The explorer's answer carries its environment.
  - **`x3_search.py` `groups()`** + the **🏷 Product groups** tab: one row per product with a group; Group 1-5 (code -
    description), physical, free, due in on POs, needed for sales / WOs, due in on WOs, open SO / WO / PO lines, sold
    last 3 and 12 months (invoice lines, credit notes back), issued to works orders, customers; a group picker with
    totals; CSV named with the environment. Tested on made-up data: totals, a group picked, SDI Mig's folder planted in
    We are SDI's left out, a mid-load switch, the top-up re-reading a changed product's groups and refusing the wrong
    folder, the schema search choosing the product node over the customer and product-category ones.
  - **Docs:** user guide section 10 (Product groups, picture s10_groups.png on made-up data; 11 pages) and the SDI Mig /
    We are SDI note; architecture (Search: product groups, environments never mix).
  - **To do:** PC pull and robocopy (x3_api, x3_search, page, guide). Server: `schema statistical` to confirm Sage X3's
    node (refreshes the saved schema - read-only). Laptop deploy of `live_orders_routes.py` (lets the page ask for
    `groups`; the explorer's answer says its environment) and `system_architecture.html`. Then Marc sets up the group
    values in a test environment and Selina sets a few products to try it.
- **12:23 – Product groups: Sage X3's node confirmed; portal files on main-2026; the morning read brings the groups.**
  - **`schema statistical` on the server (James):** `x3MasterData.productStatisticalGroups` is there - the node the code
    picks (the only product...statistical... that isn't a category's; the order / invoice / receipt line ones start
    with their document's name). The saved schema (C:\ProgramData\SDI\x3_schema.json) was refreshed by it.
  - **main-2026 `cfa3a3b9`** (James: "yes, add them to main-2026"): `live_orders_routes.py` (what=groups; the explorer's
    answer says its environment) and `system_architecture.html` - only today's lines differ; main-2026's own server
    checks (test_git_holds_what_the_server_runs) pass. Goes with the pending laptop deploy (`3e4ccfc2` + `cfa3a3b9`).
  - **`x3_api.py pull`:** a pull that reads products also reads `product_groups` - the 05:30 overnight read and Live
    Orders' Regenerate name their data sets, so they'd have missed it; optional, so a refusal fails nothing (tested).
  - **Guide / architecture:** the overview, "Which part is for you" and the parts table mention Product groups (James:
    "we will need the user guide and architectural guide amended ... a new search item in the same screen").
  - **To do:** PC pull and robocopy; first read of the groups now (server, X3_EXPORT_DIR set to the portal's folder);
    laptop deploy; Marc sets up values in a test environment.
- **12:28 – Product groups: first read refused by Sage X3; fixed.**
  - **James's first read (We are SDI):** `product_groups: FAILED - GraphQL 200: "An error occurred. Contact your
    administrator" ... path x3MasterData.productStatisticalGroups.query.edges, code system-error` (locations column 102 =
    the edges, column 310 = inside the field list). My mistake: the read asked for EVERY field the schema lists on the
    node, and one of them makes Sage X3 fail.
  - **Fix (`x3_api.py`):** the node is read with what the customers' node is read with - `code denormalizedIndex value
    { code description }` - each checked against this node's own fields in the schema. And an optional data set Sage X3
    refuses is now tried field by field: the log line says which field it won't give, and the rest are read (tested:
    a refused field left out, the read OK, the note in api_log.json). Not for other data sets - they fail as before.
  - **To do:** PC pull and robocopy, then the same two reads again (server window, X3_EXPORT_DIR still set).
- **12:30 – Product groups: Sage X3 errors on the node itself (We are SDI).** With the fix, the read tried field by
  field: `Sage X3 gives none; refuses code, denormalizedIndex` (the node's only core fields here - no `value`), then
  `system-error` on x3MasterData.productStatisticalGroups.query.edges (Support IDs a66bc2940d411dcb-MAN and
  a66bc66a8c852b11-MAN). So it isn't a field: Sage X3 fails on the node however it's asked (5 rows, one field).
  The customers' node (`customerStatisticalGroups`) has never been read either, so there's no proof these group nodes
  work in this X3. Nothing breaks meanwhile: the read is optional, the top-up skips it with no base, and the Groups tab
  now says the groups "aren't in the data yet" (it said "once the server knows where Sage X3 keeps them").
  - **Diagnostics asked (read-only):** the same read on SDI Mig; a 3-row trial of `customer_stat_groups` (to
    SDI_X3_samples, not the exports); `fields x3MasterData.productStatisticalGroups` (the saved schema, no call to X3);
    `fields x3MasterData.product` filtered for "statist". Then the email to Acuity with the Support IDs.
  - **SDI Mig (James):** the same - `Sage X3 gives none; refuses code, denormalizedIndex`, system-error on the edges,
    Support ID a66bcc304edcb11c-MAN. So it's the node in this Sage X3, not one environment.
- **12:36 – Product groups: Sage X3 fails on every statistical-groups node; the read now also tries through the product.**
  - **James's checks:** `customer_stat_groups` 3-row trial on We are SDI - the same system-error on
    x3MasterData.customerStatisticalGroups.query.edges (Support ID a66bcdb9cea3b3a5-MAN). So Sage X3 fails on these
    statistical-groups nodes read on their own, not only the products'. `fields x3MasterData.productStatisticalGroups`:
    `_access { name } | _updateUser | _createUser | _sortValue | _id | denormalizedIndex | code | statisticalGroup { code
    _id description } | _etag | _createStamp | _updateStamp` - the group is `statisticalGroup`, not `value` (my copy of
    the customers' unconfirmed LEAN). `fields x3MasterData.product | Select-String statist`: only statisticalUnit - the
    product has no group fields of its own (lists inside a record aren't shown by `fields`).
  - **Changes (`x3_api.py`, `x3_search.py`):** the node is read as code denormalizedIndex statisticalGroup { code
    description }; the Search screen takes the group from statisticalGroup (value still accepted). If this schema has a
    statistical-groups LIST inside the product, the read falls back to it when the node is refused - through each
    product (explode), flattened to the node's columns; the top-up's per-product re-read too, and a refusal there is
    "not read", not a failed round. `fields --lists` shows the lists inside a record. Tested on made-up data (node
    refused, read through the product, the Search screen's groups from it).
  - **Support IDs for Acuity:** a66bc2940d411dcb-MAN, a66bc66a8c852b11-MAN (We are SDI, products), a66bcc304edcb11c-MAN
    (SDI Mig, products), a66bcdb9cea3b3a5-MAN (We are SDI, customers). Email to Marc drafted (chat).
  - **To do:** PC pull and robocopy; `fields --lists x3MasterData.product` (server); the groups read again.
- **12:42 – Product groups read through each product: works, 0 groups; a silent gap closed.**
  - **`fields --lists x3MasterData.product` (James):** the product holds `statisticalGroups -> ProductStatisticalGroups`
    (with productSites, supplierProducts, customerProducts, alternativeBom2/3, packingUnits, routingCodes, taxLevels,
    dimensions, productAttributes).
  - **The read again (We are SDI):** node refused field by field as before, then "trying each product's own list
    (product.statisticalGroups)" - 16,000+ products read with no error, `product_groups: 0 rows`. 0 is what we'd expect
    while no product has a statistical group (Marc: "not been utilised").
  - **But:** `pull_graphql` took a page X3 sent with part of a record missing (an error on a list inside it) without
    saying so - the skip note only counted whole records. So 0 couldn't yet be told from "every product's list
    errored". Fixed: such pages are counted and noted on the log line with X3's message (tested: an errored list
    inside each product -> a note; empty lists -> none). This applies to every data set (never silent).
  - **To do:** PC pull and robocopy; the read again on both environments - no "part of a record missing" note means
    the groups are read and simply empty; then Marc sets up values in a test environment. The node error is no longer
    blocking: worth reporting to Acuity with the Support IDs, as an FYI.
- **12:54 – Product groups read on both environments: OK, empty.** After the 7112ccea pull (James): We are SDI - 16,000+
  products read through their statisticalGroups list, `product_groups: 0 rows`, no "part of a record missing" note;
  SDI Mig - 20,000+ products, 0 rows, no note. So the read works and no product has a statistical group yet. Each
  environment's folder now has its product_groups.json (empty): the top-up re-reads a changed product's groups from
  here on, and the 05:30 read reads them with the products. Next: laptop deploy (main-2026 cfa3a3b9) for the Groups
  tab; Marc sets up values in a test environment (email drafted); Selina tags a few products and tests.
- **12:58 – Product groups: each product's own list is now the first way; no help needed from Acuity.** James: "he's
  not helpful with anything api / system related. we need to work everything out ourselves." The read through
  product.statisticalGroups is proven on both environments, so it's now the data set's own read (no refused queries
  in every morning's log); the productStatisticalGroups node is only its fallback. The top-up re-reads a changed
  product the same way. Tested on made-up data (list read; list refused -> node; one product). The node error goes
  to Acuity only as an FYI, if at all. What's left is Sage X3 SET-UP, not API: the group values must exist before
  anyone can tag a product (Marc: "free for you to populate") - SDI can do that in Sage X3 itself.
- **13:03 – Product groups: Selina sets them up in We are SDI and tests; the screen is built and waiting.** James: "can we
  get selina to set up what is needed in WEARESDI and to check what needs to be checked, and we build the solution
  waiting for that data into the sage x3 search screen? we can change the solution as any new information comes to
  sight." The 🏷 Product groups tab is built (needs the laptop deploy, main-2026 cfa3a3b9, to show on the portal);
  the server has 3398a5e (robocopy 12:44) - 685eba9d (each product's list first) comes with the next pull and
  robocopy. Email to Selina drafted (chat): pick a few test groups, set the values up in Sage X3 (We are SDI only),
  tag 5-10 products, check the tab against Sage X3, and tell us the menus, table numbers and field names she used,
  so the guide gets the real steps and the tab gets the fields' names. Assumption to confirm with her test: setting a
  product's group changes the product's last-changed stamp, so the top-up shows it within minutes (otherwise it shows
  after the 05:30 read).
- **13:10 – Product groups tab built for Selina: what the report needs, her questions, the report's layout.** James: "we need
  to build a screen for her in sagex3 search screen with a template that either needs underlying data or
  clarifications, but it needs to be built first before an e-mail gets sent. we also need to change the user guide
  and the architecture to include a section about this. the e-mail to her should have some technical merit around
  what is done with the API".
  - **`x3_search.py`:** `PG_SPEC` - the five fields' names (blank until SDI names them; proposed Range, Purpose, Stock
    policy, Revenue source, spare) and eight questions for SDI (which groups and customers; field names; what usage
    means and over which periods; stock detail; the Access report's layout; more than one range; who sets a new
    product's groups; the Sage X3 menus and table numbers) - one edit when she answers. `groups()` returns "needs":
    groups read / products tagged / stock and orders read / invoices read / field names / questions, each ok, data
    (waiting for Sage X3 data) or ask (needs an answer); the group columns take the fields' names.
  - **Page:** "What this report needs" panel (✓ Ready / ⏳ Waiting for data / ❓ Needs an answer), the questions with
    📋 Copy the open questions, and - while no product has a group - the report's layout with one made-up EXAMPLE row
    (grey italics; never in the CSV, which says "nothing to download yet"). Tested in a browser on made-up data, both
    states (SDI Mig with groups, We are SDI without), no page errors.
  - **Guide:** section 10 rewritten - what it's for, the needs panel, before any product has a group (new picture
    s10a_groups_needs.png), setting groups up in Sage X3 (to be confirmed, Q8), using it, how it gets the data; 12
    pages. **Architecture:** new "How Product groups works" (diagram + 7 steps: purpose, where Sage X3 keeps them and
    the node error / product-list route, when, the report, what it needs, environments, read-only) and "Statistical
    group" in the glossary - on main-2026 as `ae7df749` (James: "yes, add them to main-2026"; checks pass).
  - **To do:** PC pull and robocopy (tab, guide); laptop deploy (main-2026 3e4ccfc2 + cfa3a3b9 + ae7df749); then the
    email to Selina (chat).
- **13:17 – A link straight to the Product groups tab: http://10.0.0.5:8071/#x3search/groups/uat.** James: "she NEEDS A
  LINK". The portal's address router (main-2026 `sdi-intelligence-portal.html`, routeHash) takes `#x3search/<tab>/<env>`:
  it opens SDI Sage X3 Search with `?go=<tab>&env=<env>` in the frame's address (before #, so the frame reloads; the
  key stays after #). The Search page (`x3_search_page.html`) reads go / env there or after #, switches to that
  environment (and remembers it), and scrolls to the tab once the lists are in. Tested in a browser: the page opened
  by link (We are SDI, at Product groups), the portal link (frame reloads, We are SDI, at Product groups), and a plain
  `#x3search` unchanged. On main-2026 as `687514ec` (with the architecture page's mention); main-2026's checks pass.
  Guide section 10 and the architecture page give the link. Email to Selina redrafted with the link, step-by-step
  instructions and the questions (chat). To do: PC pull and robocopy; laptop deploy (main-2026 3e4ccfc2 + cfa3a3b9
  + ae7df749 + 687514ec); then the email.
- **13:25 – The link is #x3search/groups/wearesdi (no "uat" in a link); Dave's 7 Dec answers checked.** James, on
  http://10.0.0.5:8071/#x3search/groups/uat showing the Dashboard: "don't call anything UAT ... i meant as a url
  link ... wearesdi is going to be our live prod environment. or mig.. these are THE ONLY ENVS we have". The Dashboard
  was the old portal (the link handling is in main-2026, not deployed yet). The link now names the environment
  `wearesdi` / `sdimig` (portal main-2026 `4092668e`; the Search page maps them); guide and architecture give
  http://10.0.0.5:8071/#x3search/groups/wearesdi. A wider relabel of "We are SDI (UAT)" on the screens was started and
  undone - James meant the link only (the screens' environment switch still reads "We are SDI (UAT)" / "SDI Mig
  (test)", as since 22 Nov - asked). My product-groups wording no longer calls We are SDI a test copy. Tested in a
  browser: the portal link (We are SDI, at Product groups), the page link, a plain #x3search unchanged.
  - **Dave's 7 Dec answers (James: "did we fix this?"):** Q1 sub-part quantities - yes, 7 Dec: every line of a
    sub-part (labour run times and material quantities) is divided by how many of it the parent's BOM uses (SUB19's
    lines ÷ 2), shown on each line; set-up times are not divided (per batch) - to confirm with Dave. Q2/Q3 rows
    121-123 now SUB3 / SUB6's (Dave's estimate) - nothing to do. Q4 descriptions from the last labour line - agreed,
    in since 7 Dec.
  - **To do:** PC pull and robocopy; laptop deploy (main-2026 3e4ccfc2, cfa3a3b9, ae7df749, 687514ec, 4092668e); then
    the email to Selina (chat).
- **13:42 – Laptop deploy of today's portal changes (James).** The laptop checkout (C:\ClaudeVision, branch
  claude/app-portal-main-2026, clean - only untracked .bak / zip files) fetched https://github.com/jbgray1874/claudevision
  main-2026 and merged it (`merge --no-edit FETCH_HEAD`): no conflicts, 4 files - est_x3_page.html, live_orders_routes.py
  (what=groups; the explorer's answer says its environment), sdi-intelligence-portal.html (the #x3search/<tab>/<env>
  link) and system_architecture.html (How Product groups works). The 7-8 Dec commits were already on the laptop.
  `push-to-server.ps1` preview: 356 tracked files, those 4 differ; `-Apply` run. Still to do: `Restart-Service
  SDIIntelligence -Force` (live_orders_routes.py is Python), Ctrl+F5, open http://10.0.0.5:8071/#x3search/groups/wearesdi;
  then the email to Selina (final draft in chat, with the Access description-2 workbook as her optional starting list).
  Regional Revenue's own passcode (REVENUE_PASS_HASH) was already set on the server on 6 Dec, so nothing locks.
- **13:47 – SDIIntelligence restarted (James): Running.** The groups list (what=groups) and the explorer's environment tag
  are now live. Next: Ctrl+F5, open http://10.0.0.5:8071/#x3search/groups/wearesdi and check the Product groups tab
  (needs panel, questions, the EXAMPLE row); then the email to Selina. Proposed next (awaiting James's go): a real-time
  cache - the copy held in the portal's memory per environment, a worker applying Sage X3's changes every ~30 s, the
  screens updating themselves, snapshots still written, and the lists' logic in modules the service re-reads (fewer
  restarts).
- **14:06 – The real-time cache built (SCRUM-383, LO-15; James: "yes, start building the real time cache ... is this a
  lot of work and can it be enabled for all services requiring it?").** Commit ebc1453f on the branch; tested on made-up
  data; not on the server yet.
  - **What it does:** the portal service starts a worker for SDI Mig and one for We are SDI 20 seconds after it starts
    (`sagex3/integration/x3_api/x3_live.py`). Every 30 seconds (`X3_LIVE_SECONDS`) each runs the top-up round
    (`x3_api.py sync`): Sage X3 is asked only for what changed since the last round - 14 small read-only questions per
    environment, about one a second between both, about 0.2 s each. Changes are swapped into the copy as before.
  - **Memory:** each data set's file is read once and kept in memory until it changes (`cached_rows`), shared by SDI Sage
    X3 Search, Prototype Orders and Regional Revenue (`prototype_orders.rows_of`). Before, any change made every screen
    read the whole copy again.
  - **The Search screen:** "● Live · Sage X3 as at hh:mm:ss" beside the title; every 20 seconds the page asks how current
    it is (`what=live`, a few bytes); when its data changed, the lists refresh in place keeping the filter boxes, sort and
    scroll - never a list being typed in, at most once a minute, not while the tab is hidden. "⚠ … not updating" when
    Sage X3 isn't answering (hover: why); the lists keep the last copy.
  - **Safety:** read-only. One round at a time per environment, whoever runs it - worker, scheduled task or the
    explorer's live part read (`_sync.lock` in the exports folder; one older than 15 minutes is taken over). Stock read in
    full when something moved it, no more than every 2 minutes (and at least every 30). The worker writes a quiet round
    to `sync.log` at most every 5 minutes; every change, refusal and failure always. The token cache is now one per
    connection and environment (both workers share the service's process). A failure inside a round never stops the
    worker; Sage X3 not answering = it waits longer each time (up to 10 minutes) and stops the heartbeat, so the
    scheduled task carries on.
  - **The scheduled task "SDI Sage X3 top-up" stays** - the fall-back. While the worker's heartbeat
    (`_live_worker.json`) is younger than 2 minutes its rounds print "the portal's real-time worker is keeping this
    current - skipped this round" and change nothing.
  - **Off switch, no restart:** create `_live_off` in an environment's exports folder (that worker idles; the task takes
    over); delete it to resume. `X3_LIVE_OFF=1` in the portal's .env keeps both off (needs a restart).
  - **Route** (`live_orders_routes.py`): the Search lists now come from `x3_search.py` (a new list needs no restart);
    `what=live` answered fresh; `/api/live-orders/x3/live?env=&sets=` - the same answer for any screen.
  - **Tested (made-up data):** worker rounds, heartbeat, status; the task standing aside; Sage X3 not answering and a
    `sys.exit` inside a round (worker carries on); off switch; lock held and stale; stock held over then read; quiet
    logging; the explorer waiting for a round; the route (live, parts, bad list, bad environment, key); the page in
    Chromium - a change shows with no click, the filter, ▼ sort and scroll kept; a list being typed in waits; no errors.
  - **Docs:** architecture "How the screens stay current with Sage X3" rewritten (new diagram); Search guide "Open it" and
    "Good to know" (HTML + PDF, 13 pages).
  - **"Can it be enabled for all services?"** Yes. Prototype Orders and Regional Revenue already read the shared copy, so
    a reload is never more than ~30 s behind; their pages need the same self-refresh - a page change only, no restart.
    Live Orders' board is a workbook built at Regenerate - more work. Daily Sales and Commercial Invoices are on demand and
    can read the copy instead of pulling.
  - **To do:** PC pull and robocopy (safe on its own: with the old route the page shows no Live badge); laptop deploy of
    live_orders_routes.py + the architecture page (main-2026, on James's OK) and `Restart-Service SDIIntelligence
    -Force`; then on the server check the badge, `sync.log` (the worker's rounds) and `x3_sync_task.log` ("skipped").
- **14:11 – Real-time cache: off by default; it goes on the new server (James 14:09: "how much memory will that take ? the
  server has little memory.. maybe we deploy onto the new server and keep as is for now").**
  - **Measured** (rows shaped like Sage X3's, from api_datasets.json, at We are SDI's sizes - 16,694 products, 30,395 BOM
    lines, 32,301 route operations, the rest estimated): a data set takes about 4.3x its JSON file size in memory -
    ~62 MB of files, ~265 MB in memory per environment if every data set is held. SDI Sage X3 Search ALREADY holds
    ~150 MB per environment once opened (products, routes, order lines); the cache adds ~100 MB per environment for the
    rest of Search's data (stock, BOM lines, invoices and their lines, customers) - ~0.2 GB both environments, ~0.5 GB with
    every data set held. A round that rewrites routes peaks at ~180 MB for a few seconds (the scheduled task does the same
    today, in its own process, when routes change). SDI-APP01 also runs two SQL Server instances (2 Dec) - no headroom to
    spare.
  - **Correction to 14:06:** the PC pull and robocopy was NOT memory-neutral on its own - Search, Prototype Orders and
    Regional Revenue read through `rows_of`, which would have kept every data set they read in memory even with the old
    route. James hadn't run it.
  - **Now opt-in:** `x3_live.enabled()` = `X3_LIVE=1` in the portal's .env (and not `X3_LIVE_OFF=1`). Off: `cached_rows`
    reads the file every time and keeps nothing (as before 8 Dec), no worker starts, the page's badge says "Sage X3 as at
    hh:mm · checked every 5 minutes" (new route) or nothing (old route), the service log says "real-time cache: off
    (X3_LIVE=1 in .env turns it on)". The other 8 Dec fixes still apply either way: one round at a time (`_sync.lock`),
    the explorer waiting for a round, the stock gap, the token per connection, a new day's folder stamped with its
    environment. Tested: off holds nothing and starts nothing; on as at 14:06; X3_LIVE_OFF wins; the route off; the
    top-up tests again.
  - **Docs:** architecture "How the screens stay current" says 5 minutes, or 30 s where the cache is on, with an "On and
    off" and a "Memory" item for sizing the new server; Search guide: 5 minutes, plus a paragraph for where the portal runs
    the real-time cache (HTML + PDF).
  - **SDI-APP01: nothing to deploy for this.** The code is safe there (off) whenever the next pull and robocopy happens for
    something else. **New server:** size it with ~0.5 GB for the portal's Sage X3 data on top of what it runs today
    (plus ~0.2 GB headroom for a round); deploy, set `X3_LIVE=1` in its .env, restart.
- **14:19 – Purchase invoice capture: requirement on record; a new screen (SCRUM-384, INT-X3-07; James: "update the .md
  file so we don't lose this... a new screen will be needed for this one").**
  - **The thread:** 7 Oct James to Farhana (cc Charlotte, Debbie, AI Software and Systems): purchase invoices need
    automating in Sage and there's no day-one readiness; some suppliers are on "Capture" - "assist with my understanding
    so that we can replicate this outside of and integrate into Sage x3". 14 Oct Farhana's notes "Capture Process for AI
    Team" (after the 13 Oct meeting). 7 Dec James: "re-visit this again as we are struggling a bit to get this over the
    line ... up to date with FULL FUNCTIONAL ASK to write / build a technical automated solution ... away from Access
    Supply Chain"; past invoices to learn from: `K:\Finance\Purchase Ledger\PL Invoices`. The notes (Word, with
    screenshots of a supplier's invoice, PO and ledger) are kept by James and in this session's scratchpad - **not in git
    or Jira** (supplier name, address and VAT number on them).
  - **Today (Access Supply Chain + Capture), from the notes:**
    1. Purchasing raises the PO and sends it to the supplier.
    2. Goods-in books the goods in.
    3. The supplier sends the invoice to the Accounts inbox or to Capture.
    4. **Capture** reads the PDF: supplier name, supplier number, debit/credit, invoice number, invoice date, PO number,
       currency, VAT rate, VAT value, net, gross. It matches each invoice line to the PO's deliveries - what's been booked
       in, unit price and quantity: a match is processed automatically; no match waits for manual processing.
    5. A matched invoice is exported to Access as an invoice on hold (status H) in the **Purchase Invoice Register**,
       waiting to be released and posted to the purchase ledger by hand. Farhana: "The hope is to try and automate this
       part of the process."
    6. Posted: in the supplier ledger with the PDF attached (Capture saves it with the transaction), paid when due.
  - **The example in the notes (codes only):** PO 5029998 (supplier CUT02, order type PS), line 10, part BOX06, 1 EA at
    51.57, delivered and accepted 1. Invoice 39766 of 13/10/2026: net 51.57, VAT 20% 10.31, gross 61.88, delivery note
    23709. Capture's line: order 5029998 / line 10 / BOX06 / qty 1 / unit price 51.57 / discount 0 - matched; the VAT
    rate field flagged amber for a look; the invoice's extra zero-value lines (sizes, fittings) not matched to anything.
    Access: our ref 6042302, status H, due 12/12/2026 (60 days), period C 10; posted in batch ASCPOST028.
  - **After go-live Access is gone,** so Capture's export target goes too: Capture either exports to Sage X3 (to ask the
    vendor / Farhana) or is replaced by our screen.
  - **The new screen (proposal, to agree with Farhana and Charlotte):**
    1. **In:** invoice PDFs from the Accounts inbox, Capture, or a drop folder; the history in K:\...\PL Invoices to learn
       each supplier's layout and to test against what was actually posted.
    2. **Read:** header fields and lines from the PDF's text (OCR for scans). An AI service to read layouts only with
       James's OK - the invoices would leave SDI.
    3. **Match:** each line to its Sage X3 PO line and what's been received and not yet invoiced - quantity and unit
       price within Finance's tolerances; supplier, VAT and duplicates (same supplier + invoice number) checked. Our pull
       already has PO lines with ordered and received quantities and price (`po_lines`); receipts and purchase invoices
       are not read yet - their nodes come from Sage X3's saved schema, never guessed.
    4. **Show:** each invoice matched or needing a look, with the reason (price, quantity not received, PO not found,
       VAT), the PDF beside the fields read - like Capture's screen.
    5. **Post (later, once agreed):** a matched invoice into Sage X3 as a purchase invoice against its receipts, PDF
       attached; SDI Mig first; We are SDI only with Finance's sign-off; auto-post or leave for release is Finance's call.
  - **Still needed from Farhana (the full functional ask, asked 7 Dec):**
    1. Volumes: invoices a month; via Capture vs the Accounts inbox; how many match first time.
    2. Capture: which suppliers (codes); does it continue after go-live (contract, renewal date); can it export to Sage X3?
    3. Tolerances for an auto-match; carriage, discounts and zero-value lines.
    4. Non-PO invoices (services, utilities): in or out of scope; how coded (nominal, cost centre, project).
    5. Credit notes: matched to what (returns, price credits)?
    6. Foreign-currency invoices: which exchange rate.
    7. VAT: rates, reverse charge (EU), imports.
    8. Due date: the supplier's terms or the invoice's?
    9. Who releases and posts; value limits needing approval; hold reasons.
    10. Duplicate checks today.
    11. Which inbox the invoices arrive in; how K:\...\PL Invoices is organised.
    12. The checks and reports run afterwards (purchase invoice register, GRNI).
  - **Related:** Tungsten EDI (REP-20, built by Acuity, UAT only) - supplier e-invoicing; check for overlap. SCRUM-377
    (automatic sales invoicing) is the sales side.
  - **Next:** Farhana's updated notes; then a read-only look at how K:\...\PL Invoices is organised (a listing, no files
    copied) to size it; then the screen's first version - read and match only.
- **14:51 – SDI Purchase Stock Invoice Match Sage X3: the provisional screen built (SCRUM-384, INT-X3-07; James 14:23:
  "Sage x3 is replacing access. read the K:\Finance\Purchase Ledger\PL Invoices for the reading of the documents....we
  need to build the provisional screen SDI PurchaseStockInvoiceMatchSageX3 . we need to start testing ASAP. go live no go
  live decision this friday so today is pivitol"; 14:25 on sending invoices to Claude: "yes, details outside are ok.. we
  already have sagex3 outside").** Branch commit 1096681d; portal side ready on main-2026 as a local commit (209c4252),
  waiting on James's OK to push.
  - **The K: folder can't be reached from this cloud session** (no computer folder shared), so the screen reads it on the
    server: `\\sdi-dc01\shareddata$\Shared\Finance\Purchase Ledger\PL Invoices` (= K:\..., the same share as
    LiveOrders; `PINV_FOLDER` overrides). If the service's account can't open it, the screen says so and uploads work.
  - **`sagex3/production/live_orders/x3_invoice_match.py`:**
    1. Invoices: the PL Invoices folder browsed one level at a time (read in place; paths kept inside it), or uploaded PDFs
       (kept in `C:\ProgramData\SDI\LiveOrders\PurchaseInvoices\uploads`, by SHA-1).
    2. **Read by Claude** (the portal's `ANTHROPIC_API_KEY`, model `claude-opus-5-5`, `PINV_MODEL` to change): the PDF sent
       as a document; the answer as structured output (a fixed JSON schema: supplier, VAT no., company no., invoice no.,
       date, due date, PO numbers, delivery notes, account ref, currency, net, VAT, gross, VAT rate, carriage, terms,
       readable, notes, and every line: SDI part code, supplier code, description, quantity, unit, unit price, discount,
       net, VAT rate, PO). Told to copy exactly and leave blank what isn't shown. Read once per PDF
       (`PurchaseInvoices\reads\<sha>.json`, with the model, seconds and tokens); Read again on the screen.
    3. **Matched every time it's shown** (follows Sage X3 as goods are received), per environment, never mixed: PO
       numbers - Sage X3's (POH-...) or the Access number via `legacy_numbers.csv` (a per-environment
       `legacy_numbers_uat.csv` / `_mig.csv` wins; an entry counts only if that PO is in the environment with the same
       supplier); each valued line to its PO line (part code, unit price within `PINV_PRICE_TOL` = 0.01, description);
       quantity against **received**; supplier (the PO's vs the invoice's VAT number / name); lines = net, net + VAT =
       gross, VAT at the rate; the same supplier + invoice number read twice; zero-value lines ignored (as Capture);
       carriage not on the PO flagged; credit notes listed for a look.
    4. **Matched / Check (every reason) / No PO / Not read.** Not checked yet: "already invoiced" (Sage X3's invoiced
       quantity on PO lines isn't in our pull - its field name to come from the schema, not guessed).
    5. Command line on the server: `x3_invoice_match.py read <pdf> --env uat` and `match --env uat`.
  - **Page** `x3_invoice_match_page.html`: Ready panel (Claude, the folder, Sage X3 PO lines, the register), the folder
    browser (tick the newest 10 not read, read ticked), upload (drop or choose), two reads at a time with progress,
    results with status tiles, search and Excel (CSV), and each invoice's PDF beside what was read, why it needs a look,
    every check and its lines against the PO lines. Nothing is written to Sage X3.
  - **Routes** (`live_orders_routes.py`): `/api/live-orders/pinv/page`, GET `/pinv/<what>` (info, folder, list, detail,
    pdf, csv), POST `/pinv/<what>` (upload, read - in a worker thread, so a 10-60 s read never holds up the portal). The
    module lists what it answers and is loaded again when its file changes: changes to it need only a pull and robocopy.
  - **Portal** (main-2026): menu item "SDI Purchase Stock Invoice Match Sage X3" after Regional Revenue, its frame,
    `#pinvmatch`. Architecture: "How SDI Purchase Stock Invoice Match works" (diagram).
  - **Tested** (made-up supplier, invoices made as PDFs; the read stubbed - no key in this session): Access PO 5029998
    found through the register -> Matched; price 12.50 vs 12.00, 10 invoiced vs 6 received, carriage not on the PO ->
    Check with the three reasons; no PO -> No PO (supplier still found by VAT number); the same invoice in another PDF ->
    Duplicate; a register entry with another supplier refused; SDI Mig shows nothing of We are SDI's; paths outside the
    folder refused; not a PDF refused; the page in Chromium (folder, tick, read, upload, detail, tiles, search, CSV,
    environment switch, phone width, no errors); the portal with the menu item and frame.
  - **To test on the server (James / Farhana):** the Ready panel all ✓; read 10 recent invoices from the folder; compare
    each reading with the PDF; see which match. Expected today: many "No PO" - invoices for Access POs find their Sage X3
    PO only through the legacy-number register (built at the go-live load) and only where that PO was migrated (open POs);
    We are SDI's own POs match directly. Judge reading accuracy on every invoice, matching on invoices whose PO is in
    Sage X3.
- **18:07 – Sue (Customer Services): order lines show "STANDARD LINE", not the product's name (CSQ-51, SCRUM-364).**
  Sue: "on [a customer's] Orders not showing Description 3 field which Is main description. Description with Standard Line
  in this is the description we use in Access to group [their] Std lines? Let me know when this will be updated?" (with a
  screenshot of the Search Sales orders list, and Access's part list: Description 3 = the name, Description 2 = "STANDARD
  LINE").
  - **Cause (checked on the 8 Dec SDI Mig product pull):** the product load maps Access Description 1 (STKNAME) to Sage
    X3's Description 1, Description 2 to 2, Description 3 to 3 (`rebuild/products.py`; Description 1 replaced only when
    it's blank or just the code). For one customer's standard lines Access's Description 1 is "STANDARD LINE", so in Sage
    X3 **124 products** (73 FGSL, 30 FGML, 19 PHANT, 2 RAWML) have Description 1 = "STANDARD LINE" (or "BOM-0009 STANDARD
    LINE"), Description 2 = "STANDARD LINE", Description 3 = the name. Sage X3 copies Description 1 onto every order line -
    and onto what prints on orders, delivery notes and invoices. **70 of the 124 names are exactly 30 characters - Sage
    X3's description length - so were probably cut short at the load.** The list (codes and descriptions - business
    data, not in git): scratchpad `desc1/Products_main_description_STANDARD_LINE_SDI_Mig_2026-12-08.csv`, sent to James.
  - **Screen fixed (`x3_search.line_description`):** the Sales orders and Purchase orders lists show the line's own text,
    then the product's three descriptions, repeats left out - "STANDARD LINE · <the name>" - and the Description box
    finds a word in any of them. Tested on the 8 Dec product pull. Guide (HTML + PDF): "On the order lists". To deploy: PC
    pull and robocopy (no restart).
  - **Sage X3 itself - a decision for James (before go-live):** set Description 1 of these products to the name
    (Description 3), keep "STANDARD LINE" in Description 2, and hold the grouping as a product statistical group (the
    Product groups report, SCRUM-382) - by an Acuity product update or by hand; check the 70 names that may be cut; check
    We are SDI's count (this list is SDI Mig's); the regenerate rule to match (a Description 1 that's a group label takes
    Description 3), so the go-live load doesn't bring it back.
- **18:12 – Purchase invoice screen pushed to main-2026 (James: "Yes, push the purchase invoice screen to main-2026").**
  main-2026 `209c4252` on `4092668e` (unchanged since prepared): `live_orders_routes.py` (the /pinv routes; the real-time
  cache code, off unless X3_LIVE=1), `sdi-intelligence-portal.html` (menu item "SDI Purchase Stock Invoice Match Sage
  X3", `#pinvmatch`), `system_architecture.html` (How SDI Purchase Stock Invoice Match works; the real-time cache).
  - **To deploy, in order:** PC pull and robocopy (the module and page must be on the server first, with today's Search
    fix); laptop fetch + merge main-2026, `push-to-server.ps1` preview then `-Apply`; `Restart-Service SDIIntelligence
    -Force`; open http://10.0.0.5:8071/#pinvmatch - the Ready panel.
  - **The "STANDARD LINE" descriptions (CSQ-51) - James: "can we fix this with importing or can acuity / sage fix
    this?"** It's data, not a Sage X3 fault - nothing in Sage X3 changes it by itself. Two parts:
    1. Products already in Sage X3: an update import through X3's own product template (ZSDIITM) with Description 1 =
       the name, category unchanged - X3's import already updates an existing product (Ethan, 5 Nov: it rejects only a
       category change). Acuity to run it (they own the loads; our loader is create-only for products by design -
       "a product X3 has is never changed"). The list with the proposed Description 1 is ready (sent to James).
    2. The go-live load: the regenerate rule (`rebuild/products.py`) to take Description 3 when Access's Description 1
       is a group label, so the product file and the migrated open orders' line descriptions come right - on James's go.
    Order lines already entered keep the text they were given; Sage X3's description holds 30 characters.

### 9 Dec – Purchase invoice screen on the server; descriptions fixed at the source; Tracker brought up to date

- **09:00 – The invoice screen on the server (James's screenshot, http://10.0.0.5:8071/#pinvmatch):** Claude ✓
  (claude-opus-5-5); Sage X3 POs ✓ (1,097 PO lines, 319 POs, 695 suppliers, We are SDI, 08/12/26); **PL Invoices ✗
  "Access is denied"**; register ✗ (not on the server yet). James: "The K:// issue . pls check. We also need the user
  guide button and architecture button as usual."
  - **Why:** the portal service runs as SYSTEM, so on the network it is the server's computer account (SDI-APP01$). That
    can read the LiveOrders share but not `\\sdi-dc01\shareddata$\Shared\Finance\Purchase Ledger\PL Invoices`.
    **The fix (IT): read-only access for SDI-APP01$ on that folder** (share and folder permissions). Nothing is ever
    written there.
  - **Meanwhile, a copy on the server:** the screen now reads `C:\ProgramData\SDI\LiveOrders\PurchaseInvoices\PL
    Invoices copy` when the share refuses it (the share is tried first, at most once a minute; each reading records which
    it came from). The Ready panel shows "~ the copy on the server" with its count and newest file. Copy from James's PC:
    `robocopy "\\sdi-dc01\shareddata$\Shared\Finance\Purchase Ledger\PL Invoices" "\\10.0.0.5\c$\ProgramData\SDI\LiveOrders\PurchaseInvoices\PL
    Invoices copy" *.pdf /S /MAXAGE:90 /R:1 /W:1 /NP /NFL /NDL` (the last 90 days, keeping the folders).
  - **📖 User guide and 🏗 Architecture buttons** beside the screen, as on the other Sage X3 screens. The guide comes
    through the screen's own requests (`guide` in the module's GETS - no route change, no restart); the architecture page
    opens at "How SDI Purchase Stock Invoice Match works". **User guide** `sagex3/user_guides/
    SDI_Purchase_Stock_Invoice_Match_how_to.html` / `.pdf` (`make_purchase_invoice_match_guide.py`, 4 pages, screenshots on
    a test copy with a made-up supplier): open it, the Ready checks, picking and reading, the results, one invoice, what it
    checks and doesn't yet, testing, the 12 questions for Finance, IT and set-up. Tested: share refused -> the copy listed
    and read; the guide in the side panel; Esc closes; phone width; no script errors. Commit 0e4ea6ce.
  - **The register:** not built yet - it needs the run folder loaded into each environment and that environment's current
    PO / SO / works-order lines from the server. Until then an invoice quoting an Access PO number (5xxxxxx) shows No PO.
  - **To deploy:** PC pull and robocopy - no restart, no laptop deploy (module, page, guide and Tracker are read fresh).
- **09:15 – Descriptions fixed at the source (James: "yes, draft the Ethan email and change the rule"; CSQ-51).**
  - **Every product scanned** (the 7 Dec product file, 19,502): **896 have a Description 1 that only repeats their group
    (Description 2)** - A LINE 180, STANDARD LINE 133, HORTI 50, A LINE RENEWAL 35, LIMESTONE 24, CONCEPT 11 21, PRICE EACH,
    ... - with the name in Description 3. 597 more have the group plus something else in Description 1 (a supplier's part
    number, a stock name: "663.16.910 Pric each", "CARTON1600 H325740") - not changed by rule, listed for SDI to decide. 41
    have an old internal code as Description 1 ("FIXING2789") - noted, not changed.
  - **The rule** (`rebuild/products.py`): Description 1 equal to Description 2 (after a leading "BOM-nnnn" reference) ->
    Description 3, the name; Description 2 keeps the group. Workbook tabs "Description 1 was a group" and "Description 1
    to check". **Order lines** (`scripts/populate_guides.py`): an open SO / PO line whose description is only the product's
    group takes the product's name.
  - **Tested - the 7 Dec set rebuilt with `regenerate.py` (same settings as 8 Dec's proof):** 896 products change Description
    1 only (33 of them in the load-first file of new products); 353 open SO lines take the product's name; customers,
    suppliers, costs, BOMs, routes, stock, POs, works orders and open items byte-identical; rules check PASS. Commit ff8ae682.
  - **For products already in Sage X3:** `ZSDIITM_description_update_SDI_Mig_2026-12-09.txt` - the 861 SDI Mig already
    has, in the ZSDIITM layout, only Description 1 changed (859 show the group in SDI Mig today) - for Acuity to import as
    an update (the template updates an existing product; it refuses only a category change). The import CREATES a code the
    environment hasn't got, so it's only the 861; We are SDI needs its own list (from a We are SDI product pull). And
    `Product_descriptions_group_to_name_2026-12-09.xlsx` ("Changed" 896, "To decide" 597). Scratchpad `descfix_out/`,
    sent to James - business data, not in git.
  - **Not changed by any import:** order lines already entered; names longer than 30 characters (Sage X3's limit).
- **09:16 – CSQ-02 checked (James: "this should be data already in Sage X3 ... Can we check?"):** Access has 224 products
  marked STANDARD LINE; **all 130 live ones are in Sage X3** (SDI Mig) and in the go-live file; 92 have had no stock,
  order, sale, purchase or works order in two years (dormant - bring across on request); 2 others not listed. **Base
  price: 67 of the 130 have one, 63 none.** Customer prices as a Sage X3 price list or the base price - for Acuity.
- **09:17 – The Tracker brought up to date (James: "can we keep updating this as we go"):** CSQ-14 Answered (no test
  dashboard - every screen reads either environment); CSQ-08 Answered (project codes migrated; then whoever has the
  rights); CSQ-12 Answered (accounts migrated with details and VAT; only the code changes); CSQ-50 Answered (Required =
  customer's requested delivery date; Ship date = SDI's planned ship date = Live Orders' live order date); CSQ-02, CSQ-51
  In progress (above); CSQ-33, CSQ-05, CSQ-06 Open - to Acuity; CSQ-03 / 13, SCRUM-375, SCRUM-382, SCRUM-384 with the
  8-9 Dec work.
- **Emails drafted (chat):** Sue (the fixes so far, what to test, her questions answered), Farhana (where the invoice
  screen is, how to use it, what to test, the questions), Selina (product groups and seeding them from Access description
  2 at migration), Ethan / Marc (the description update and rule, statistical groups in the product template, prices,
  credits / deferred invoices / rebates).
- **09:38 – Always the UNC path; the register for SDI Mig made buildable today (James: "needs to be the UNC path ...
  YES. this is completely required"; "Run 3 is old.. we're on 6 now. what does this mean?").**
  - **The copy from K: failed:** `robocopy "K:\Finance\..."` gave ERROR 3 (the system cannot find the path). A mapped
    drive letter isn't there in every window (an Administrator window doesn't see the user's mapped drives), so every
    path is now the UNC path `\\sdi-dc01\shareddata$\Shared\Finance\Purchase Ledger\PL Invoices` (Explorer: "Shared
    (\\sdi-dc01\shareddata$) (K:)"):
    - **the screen** (`x3_invoice_match.py`: `FOLDER_USER` now defaults to the UNC path, so the Ready panel, the
      folder trail and the note show it);
    - **the guide** (text and retaken screenshots; HTML + PDF rebuilt);
    - **the architecture page** (the PL Invoices lane and step 2, with the copy on the server);
    - **the runbook's commands** (the robocopy above) and the Tracker.
    - The Commercial Invoices screen already writes through the UNC path (`CI_SHARE`); only its label says K:.
  - **"Run 3" explained:** the register pairs each Access PO / SO / WO number with the number Sage X3 gave it when it
    was loaded (Sage X3 numbers migrated orders afresh). So it is built from the run that was actually LOADED into an
    environment, plus that environment's own pull. "Run 3" was the newest load when the plan was written (29 Nov) -
    corrected in the plan above. Today: **SDI Mig** holds the 3 Dec load (the 2 Dec 18:51 extract: POH, SOHPJ, MFG,
    BICY, BISY), so its register is built from that; **We are SDI** and the go-live load get theirs from whichever run
    Acuity loads there (the newest set, once loaded).
  - **`legacy_numbers.py build --env mig | uat` (new):** finds that environment's newest pull itself
    (`C:\ProgramData\SDI\LiveOrders\X3_exports` / `X3_exports_UAT`; each data set from the newest day folder that has
    it, never one that says it holds the other environment) and writes `legacy_numbers_<env>.csv` +
    `legacy_numbers_not_paired_<env>.csv` - the file the invoice screen reads first. Tested on a made-up exports folder
    (a We are SDI day folder skipped, data sets taken from different days, the right file names).
  - **`Register_SDI_Mig_run_2026-12-02.zip`** (scratchpad, sent to James; business data, never git): the 2 Dec
    extract and the MFG / BICY / BISY files exactly as loaded on 3 Dec (`out_sent_3Dec`). Test-built from the zip: 1,008
    SOs, 262 POs, 634 WOs on the Access side; 843 + 2,066 open items as loaded. On the server it is unzipped to
    `C:\ProgramData\SDI\legacy_numbers\run_2026-12-02` and built with Python310 (it has openpyxl: the installer's
    Python).
- **10:52 – SDI Purchase Stock Invoice Match: work status, a background reader (off), and what does the analysis (James: "build both,
  keep the reader off until I say"; "Can't be a lot of memory to do that"; "is it pattern matching / reg ex? Do we use OCR?";
  "There must be something doing the analysis of the documents to read them and scan them and pattern match for the correct data").**
  - **What does the analysis: Claude.** Not OCR software, regular expressions or templates that we run. The portal hands the PDF to
    Claude (`claude-opus-5-5`, run by Anthropic, through the API) as a document, with instructions and a fixed list of fields; Claude
    looks at each page as an image and fills the list. It recognises the text (a scan should work too - to be confirmed on real
    scans), understands the layout and works out which number is the invoice number, the PO, the VAT number - by understanding the
    document, not by fixed rules, so nothing is set up per supplier. **Our code then does the matching: exact comparisons, no AI**
    (the PO, part codes, price within tolerance, quantity against received, supplier, totals, duplicates); the same invoice and the same
    Sage X3 data always give the same result. The only regular expressions are small tidy-ups (dropping spaces and punctuation from PO
    and VAT numbers, splitting names into words, a carriage / delivery / freight word list). Claude can misread: the PDF is shown
    beside what was read, and accuracy is to be measured on real invoices.
  - **Work status (new, POST `mark`; no route change, no restart):** To do / Query / Done and a note on each invoice, set one at a
    time (the Work status box on the invoice) or on every ticked invoice (Mark ticked as ...). Kept in `marks.json` in the work folder,
    shared, with who and when (a name asked once on each PC, `sdiName`, as on Live Orders), every change logged in `marks_log.jsonl`.
    The list has Work tiles to filter, the search covers notes, the Excel download carries the status, note, who and when. It never
    changes the match or Sage X3.
  - **The background reader (new, OFF):** `x3_invoice_match.py auto` (a command, so no thread in the portal and nothing resident). Reads
    the newest unread PDFs saved in the last 14 days (`PINV_AUTO_DAYS`), 10 a run (`PINV_AUTO_MAX_RUN`), 150 a day
    (`PINV_AUTO_MAX_DAY`), one at a time; skips anything already read (from the folder index, without opening the PDF); a PDF Claude
    failed on is tried twice, then left; stops if the key is refused or three reads in a row fail; one run at a time (a lock, stale
    after 30 minutes); `_auto_off` in the work folder pauses it; `--dry-run` counts what it would read and calls Claude for nothing;
    the key is taken from the portal's `.env` (read by the program, never shown). It only reads and keeps - the match is worked out when
    the screen looks, so it never loads Sage X3 data. The Ready panel has an **Auto-read** tile (not switched on / on and when it last
    ran / paused / stopped / capped). **Nothing runs until a scheduled task is created, and James says when.**
  - **Memory, measured on test data (Linux, here):** the reader about **91 MB** while it runs (8.8 MB Python, +6.5 MB the module, +68.6 MB
    the Anthropic package and client, +7 MB for a 1.5 MB PDF encoded) and nothing between runs; the analysis itself happens at
    Anthropic. In the portal the match index keeps about **25 MB** per environment for a real 20,130-product file (the 8 Dec pull) with
    8,000 PO lines and 2,000 suppliers (46 MB peak while it is built), only while that environment's screen is in use. To check on the
    server: the portal's memory before and after opening the screen.
  - **Cost known, not guessed:** each reading records its tokens; `usage.json` keeps a running total; the Claude tile shows the tokens
    per invoice and the cost so far at list price (Opus 5.5: $4 in / $20 out per million tokens), once real readings exist.
  - **Tests (made-up invoices, fake reader, no Claude calls):** 30 checks pass - no key stops the run; the key from a `.env` file; dry
    run (the 40-day-old PDF left out, no status written); a one-read cap; next run skips the read one; nothing new is idle; the work
    status refused without a name or with an unknown status; bulk marking ignoring an unread id; a note surviving a status change;
    reset removing the entry; the log (5 lines); the CSV columns; `_auto_off`; the daily cap; three failures stop the run; two tries
    then left alone; a refused key stops at the first; the info carrying the reader's state and the usage; no `.busy` claim left behind.
    In a browser: marking from the invoice and in bulk, the Work tiles, the status surviving a reload, the CSV, no console errors.
  - **Guide** (`SDI_Purchase_Stock_Invoice_Match_how_to`, HTML + PDF, 10 sections, screenshots retaken with the real UNC path): new
    "What does the analysis?" box, "Working through the list", "Reading automatically - switched off for now", the Auto-read check,
    the IT notes. **Architecture page:** reading (Claude), matching (our code), work status, the reader (with a second diagram), memory
    and the files kept. Deploy: PC pull + robocopy, **no restart** (the module reloads when its file changes; the page is read afresh).
- **10:55 – How much will the invoice screen match? (James: "We are loading in live data at a recent point in time so we should be able to do a lot of matching?")** Yes going forward, with two limits that come from what the PO load carries:
  - **What the load brings:** every open PO line at the cut-off, at **ordered − received − rejected** (2 Dec extract: 917 lines, 849 loaded). A line already fully received isn't loaded; a part-received line loads only what is left, so Sage X3 shows **received = 0** on it. The screen's quantity check is "invoiced ≤ received" (`x3_invoice_match.py`, the Received check).
  - **After go-live, it should match a lot:** goods booked in on Sage X3 against an open PO (migrated or new) have their receipt, so an invoice for them finds its PO, price and received quantity. The register turns an Access PO number into the Sage X3 one.
  - **Limit 1 - received before go-live, invoiced after (GRNI, case 3 under "Part-delivered / part-invoiced"):** there is no PO line or receipt in Sage X3 (nothing for a fully received line; only the remainder for a part-received one), so these invoices show **No PO** or "only 0 received". The plan is to post them against Finance's accrual. They may be most of the first weeks' invoices; the size isn't known - `sql/access_part_invoiced_check.sql` (read-only, case 3) hasn't been run.
  - **Limit 2 - testing now:** SDI Mig and We are SDI hold the migrated open POs with received = 0, and goods are still booked in Access, so a PO that is FOUND still fails the quantity check ("only 0 received") and shows **Check**, never **Matched**. The PO, supplier, price and line checks still work and show. Proposed: a clearly labelled pre-go-live test switch that compares with the quantity ordered instead (James to say yes). **Built 11:35 (below).**
- **11:35 – The test switch, and the libraries in the architecture document (James: "yes, build the test switch..those details above .
  That table and the explanation is the level of detail that needs to also be in the architecture document").**
  - **Test switch:** per environment, switched on and off in the Ready panel's new **Quantity check** tile (a name asked once on each PC;
    a confirm box when switching on). While on, the invoiced quantity is compared with the PO line's quantity (`ordered`) instead of
    what's been received; the check is labelled "Ordered (TEST)" with the quantity received beside it; an amber banner sits over the
    results; a match shows as **Matched · TEST** (list and invoice); the Excel download has a "Quantity checked against" column. Kept in
    `settings.json` in the work folder, every change in `settings_log.jsonl`. **It stops working by itself on `PINV_TEST_UNTIL`
    (2027-01-04, go-live)** even if left on, and switching it on after that is refused - so a test result can't be taken for a real
    match. The other environment is unaffected.
  - **Tests (made-up data, fake reader):** 14 checks pass - the migrated line (0 received) fails the received check normally; no name
    refused; on for We are SDI: 39766 Matched · TEST against the PO line; 39801 still Check for price and carriage only; the list and
    CSV flagged; SDI Mig unaffected; off restores the received check; on go-live day it's ignored though left on; switching on after
    go-live refused; three changes logged. The earlier 30 reader / work-status checks still pass. In a browser: name prompt and
    confirm, banner, Matched · TEST, switched off again, no console errors.
  - **Architecture page:** a new "What it's built with" part in the SDI Purchase Stock Invoice Match section - a table of every library
    and what it's used for (`anthropic`, the only one to install, used in `claude_read`; `base64`, `hashlib`, `json` / `csv` / `io`,
    `re`, `os` / `pathlib` / `datetime` / `time` / `threading`, `argparse` from Python's standard library; SDI's `prototype_orders`,
    `x3_api`, `x3_live`; FastAPI and Starlette; the page in plain HTML and JavaScript), what is **not** used (no OCR, no PDF-reading
    library, no machine learning, no templates - the server never looks inside a PDF), the test-only tools (Playwright, `pdftotext`) and
    the note that `openpyxl` in `prototype_orders` is never called by this screen. The test switch is a step of its own, and the files
    kept list `settings.json` / `settings_log.jsonl`. Long paths in the section now wrap, which fixes a 20-pixel sideways scroll on a
    phone that came in with the UNC change at 09:38.
  - **Guide:** six Ready checks (the Quantity check), a "Before go-live, switch TEST MODE on" box with a screenshot in "Testing it",
    the quantity rule in "What it checks", the settings in "For IT and set-up"; screenshots retaken.
  - Deploy: PC pull + robocopy (no restart); the architecture page through main-2026 (laptop deploy, no restart).
- **11:42 – "What it's built with" on every screen's architecture section (James: "add it to every screen's architecture section..
  not a copy and paste of This one though.. every case will be different").** Each table is taken from that screen's own code: an
  import scan of every file the screen runs (module-level and inside functions, sorted into Python's standard library, SDI's code and
  installed packages), then the line where each one is used read to say what it does there. Built by `arch_diagrams.py` (`BUILT`,
  between `<!-- built:KEY -->` markers at the end of each section, so a re-run replaces rather than repeats; run twice to check).
  - **Live Orders:** `openpyxl` (the workbook; last week's typed columns carried forward), `xlrd` (preview of old `.xls` only),
    `anthropic` (Ask the guide only - the guide and rules, nothing from Sage X3), `subprocess` (Regenerate as its own process), the Sage X3
    connection (`urllib`, HMAC-signed token), `statistics` (median lead time), `uuid` (capacity reservations), `importlib`; the old
    stand-alone `live_orders_app.py` (pyodbc to Access) is not used by the portal.
  - **Estimate → X3:** `openpyxl`, `xlrd` (LibreOffice only if xlrd is missing), `anthropic` (Ask the guide), `difflib` ("did you mean"),
    `zipfile`, `xml.sax.saxutils` in `x3_soap.py` - the SOAP import web service, the one screen that writes to Sage X3.
  - **Daily Sales:** `openpyxl` (Finance's spreadsheets and the report), `anthropic` (Ask the guide), the passcode (PBKDF2-SHA256 with
    `hmac.compare_digest`, lock-out), `subprocess` (pull then build), `importlib` (loads `x3_source.py`), `legacy_numbers.py`.
  - **Prototype Orders:** `openpyxl` for the Excel download only; the pull from the page as its own process.
  - **SDI Sage X3 Search / Product groups:** nothing installed; CSV downloads built in the browser.
  - **Regional Revenue:** nothing installed for the board - charts as inline SVG and the Excel file written by the page itself (its XML
    zipped with the browser's CompressionStream); its own passcode; the Access history by PowerShell + .NET SqlClient (SELECTs only)
    from a PC, never the portal.
  - **The screens staying current:** nothing installed - `urllib` (read-only GraphQL client: GET / POST only, mutations refused),
    `hmac` / `hashlib` / `base64` (the signed token), `threading` (token lock, workers); Windows Task Scheduler + `x3_sync.ps1`.
  - Rendered and checked: one table per section after two runs, no sideways scroll on a phone, no page errors. main-2026: the page.
- **12:49 – Architecture sections for Commercial Invoices and the Tracker (James: "yes, add sections for Commercial Invoices and
  Tracker. need all done"),** from their code (`commercial_invoice_routes.py`, `commercial_invoice.py`, `ci_store.py`,
  `tracker_routes.py`, `tracker_export.py`, `build_tracker.py`), each with a diagram, the steps and its own built-with table:
  - **Commercial Invoices:** pick notes one by one or as ranges; Sage X3's pick tickets and lines, deliveries and delivery addresses
    pulled fresh (read-only, We are SDI) at every Find, products / customers / SO lines / routes from the newest pull; country of origin
    not in Sage X3 (SCRUM-374); per-customer EORI / shipped by / Incoterms in the private settings file; kept on the server and on
    `\\sdi-dc01\shareddata$\Shared\Logistics\Commercial Invoices` (Test\ until go-live); the PDF by Microsoft Edge headless from
    the page's own layout (throwaway profile). Built with: `openpyxl` (Excel and the running list), Edge, `subprocess`, `tempfile` /
    `shutil`, `html`, `importlib`, `threading`; no PDF library, no Access.
  - **Tracker:** `build_tracker.py` turns a Jira export into `tracker_items.json` (customer names out by a private list; the build stops
    without it); edits kept with who and when (`edits.json`, `changes.jsonl`); Excel and web exports (Acuity's without finance-only
    items); Import in memory with a one-off token (`secrets`); no connection to Jira, Access or Sage X3. Built with: `openpyxl`, `secrets`,
    `io`, `threading`, `html`.
  - The diagrams were drawn, looked at and corrected: the Tracker has three columns (no Sage X3 column, so nothing in Sage X3's green),
    and labels shortened so none touches its step number. The parts table gained Commercial Invoices, Tracker and SDI Purchase Stock
    Invoice Match rows; the portal pages row names all the screens. Checked: one copy of each section after two runs, no sideways
    scroll on a phone, no page errors.
- **12:49 – On the server (James):** the PL Invoices copy is complete - robocopy at 12:45 found 5,951 PDFs (779 MB, 27 folders), all
  either copied already or older than 90 days. The register build hasn't run yet: the zip wasn't in Downloads, and the build command
  was pasted twice on one line.
- **12:56 – The SDI Mig legacy-number register is built (James, on the server):** `legacy_numbers_mig.csv`, 3,819 rows (not paired:
  `legacy_numbers_not_paired_mig.csv`, 994 rows), from the 2 Dec extract and the files loaded on 3 Dec, against SDI Mig's pull
  (`so_lines` and `po_lines` of 8 Dec, `wo_products` of 9 Dec).
  - **Purchase orders: 262 in the 3 Dec load, 177 paired (68%), 85 not.** Sales orders 1,008 / 542 paired; works orders 634 / 191
    paired. Open invoices as loaded: 843 customer, 2,066 supplier.
  - SDI Mig holds far more than that load (about 2,800 sales orders, 459 POs, 648 works orders), so it has had other loads or orders made
    in it. Where one Access order matches more than one Sage X3 order, the register doesn't guess between them and leaves it unpaired; POs
    held back at the 3 Dec load aren't in Sage X3 to pair. For go-live the register is built on We are SDI straight after its one clean
    load, where the rate should be far higher - to be checked then.
  - For the invoice screen: an invoice quoting one of the 177 paired Access PO numbers now finds its SDI Mig PO.
- **13:04 – Why so many didn't pair, and the register fixed (James: "so what are we pairing with? ... why did we fail to match on
  so many? is this because sage doesn't have [them] as opposed to another issue? are we extracting from access?").**
  - **What it pairs:** order numbers only - each Access PO / SO / works order with the Sage X3 order the load made from it (supplier or
    customer, date, lines, quantity). Not stock. Nothing is read from Access: the Access side is the 2 Dec extract file already taken.
  - **Found:** the register counted every open order in the extract, including lines the 3 Dec load held back. POs: of 262, 231 were
    loaded whole, 11 in part (68 lines held back), **20 held back whole - never in Sage X3**. SOs: of 1,008, 917 whole, 68 in part,
    23 not at all (164 of 180 held-back lines placed). An order loaded in part had more lines in Access than in Sage X3, so couldn't pair.
  - **Fix (`legacy_numbers.py`):** held-back lines (from the POH / SOHPJ guides' Held back tabs, matched on account, product and
    quantity) are taken out before pairing; orders held back whole are listed as "held back by the load - never in Sage X3: <why>";
    orders loaded in part pair on their loaded lines, with a note; the summary splits held back / in part / loaded.
  - **Tested on a clean simulated load** (the 849 PO lines loaded on 3 Dec, as Sage X3 POs - each new order at line 1000): old code
    228 of 262; new code **231 of the 242 loaded (95%)**, 20 held back named, 11 not paired (split across more than one Sage X3 PO by
    the load). On SDI Mig the old code paired 177: the rest of the gap is SDI Mig itself - it holds 459 POs against 247 from the 3 Dec
    load (other loads, or orders made in it), so some matches are ambiguous and left unpaired rather than guessed.
  - New package `Register_SDI_Mig_run_2026-12-02_v2.zip` (adds the POH and SOHPJ guides); James to expand it and rebuild.
  - Works orders are counted differently (the MFG guide's Access reference tab) and stay as they were - to look at separately.
- **13:12 – SDI Purchase Stock Invoice Match: fully tested, ready to deploy, guide / architecture / email (James: "let's get this
  stock and purchase orders matching with invoices... fully tested and deployed and a user guide and architecture write up and an
  e-mail detailing how it works deployable to Farhana and Charlotte").**
  - **`test_x3_invoice_match.py` (new, beside the module):** 41 checks on made-up invoices, a stand-in for Claude (no key, no network,
    nothing in Sage X3): Matched; Access PO number via the register (and a register entry for another supplier refused); price over
    and within the tolerance; more than received; 0 received; carriage; zero-value lines; lines not adding up; net + VAT; VAT rate;
    credit note; no PO; statement; another supplier's VAT number; currency; lines in another order; PO number with spaces; partly
    read; a part on no PO line; duplicates; environments never mixing; the test switch (refused without a name, per environment,
    stops at go-live); work status; the background reader (dry run, pause, cap, only new). ALL PASS.
  - **It found a real gap, now fixed:** a line could pair with a PO line on price alone, so a different product at the same price
    could show Matched. When the invoice gives SDI's part code and it isn't the PO line's, the line is now flagged ("the invoice's
    part X isn't the PO line's Y").
  - **"Received"** = Sage X3's quantity received on the PO line - the goods booked in to stock against it. **"Already invoiced"** is
    still not checked: the PO line pull has no invoiced quantity and its Sage X3 field name isn't known yet - one read-only
    `x3_api.py fields x3Purchasing.purchaseOrderLine` on the server gives it (never guessed).
  - Guide: the register in plain words, "received" explained, the part check, the tests for IT. Architecture page: the register (what it
    pairs, held-back lines, 95% on a clean simulated load), the part check, the tests.
  - On the server (12:59-13:0x): PC and server repo at e73beb7; robocopy's 26 extra files are Python caches and old copies of
    reference SQL (harmless). The register build ran on the new code but without the v2 files (the newest zip found was v1): to redo.
- **13:16 – Exactly what the invoice screen matches, paper and system, and where each lives (James: "can we actually detail what
  is actually matching.., delivery notes to stock and purchase invoices is it ? Paper and system matching ? the details behind this
  are VERY important.... and where each lives / is retrieved from").**
  - **Capture today** (Farhana's notes, re-read): PO raised in Access → Goods In books the goods in → the supplier emails the invoice
    PDF to the Accounts inbox or Capture → Capture reads 11 header fields and matches each line "to the purchase order deliveries by
    looking at what has been booked in, the unit price and quantity" → matched invoices to Access's Purchase Invoice Register on hold
    → released and posted by hand. A three-way match: PO, goods booked in, invoice.
  - **This screen:** the invoice PDF (paper or emailed; the PL Invoices folder by its UNC path, or uploaded; read once by Claude)
    against Sage X3 data pulled read-only into the exports folder and kept current every 5 minutes: the PO line
    (`x3Purchasing.purchaseOrderLine`: PO, line, supplier, product, ordered, price, currency, closed) and **the total booked in on that
    line** (`quantityInPurchaseUnitReceived`), the supplier (`x3MasterData.supplier`: VAT numbers, names), the product (descriptions),
    and the register for Access PO numbers. The supplier's paper delivery note goes to Goods In and isn't seen by the screen; its number
    is read off the invoice and shown, not matched.
  - **Gaps against a full three-way match, now written down:** (1) each receipt on its own (Capture matches to the deliveries; the screen
    uses the line's total); (2) quantity already invoiced on the PO line - a second invoice for the same goods under another number
    isn't caught; (3) the delivery note number against the receipt; (4) the PO's gross price is compared - net where POs carry line
    discounts (Finance to confirm). (1)-(3) need Sage X3's purchase receipts and purchase invoices; their node and field names come
    from the server's schema (`x3_api.py schema receipt purchaseinvoice`, `x3_api.py fields ...`) - never guessed.
  - Written into the guide (a new "Exactly what is matched - and where each piece comes from" section with the table, what is compared,
    the gaps, before / after go-live) and the Architecture page (the same with Sage X3 node and field names and file paths).
- **13:21 – Back to what we are solving: Farhana's Capture process on Sage X3 (James, sending the Capture document again: "THIS IS
  NOT WHAt we are tryuing to achive here... this is what we are trying tro solve").** The register is a side detail (suppliers
  quoting old Access PO numbers during the changeover). The document's screenshots (looked at, not copied - they show a real supplier)
  make the target exact:
  1. Access PO line: ordered, delivered, accepted, **invoiced**, rejected, outstanding.
  2. Goods In books **each delivery** - its own receipt (a voucher number) with the supplier's delivery note number.
  3. Invoice PDF to the Accounts inbox or Capture.
  4. Capture reads: supplier name and number, debit / credit, invoice number and date, order number, currency, VAT rate and value,
     net, gross; line items: order number, order line, product code, quantity, unit price, discount (zero-value lines left out).
  5. Each line matched to the delivery's quantity **awaiting invoice**, at the PO price; matched - on automatically, else by hand.
  6. Access makes the purchase invoice **on hold (status H)**, each line linked to its delivery voucher and the supplier's delivery
     note; control value, due date from terms, period.
  7. Finance approves and posts (the hope is to automate). 8. Supplier ledger: invoice, nominal code, delivery reference, the PDF.
  - **Built:** 1 (read), 3 (folder / upload), 4 (Claude), half of 5 (PO line price; quantity against the line's TOTAL received).
    **Not yet:** 5 per delivery and already invoiced; 6-8 (writing to Sage X3).
  - **Next:** `x3_api.py find-fields` (new, read-only) lists every Sage X3 node whose name holds receipt / purchaseinvoice /
    purchaseorderline / supplierinvoice, with all fields and lists, in one go, saved to `x3_fields_capture.txt` - so per-receipt and
    already-invoiced matching can be built on real field names. Then step 6 (the invoice on hold in Sage X3): SDI Mig first, needs
    Finance's rules and Acuity's route into Sage X3 (an import template or the web service).
  - Guide and Architecture page now open with the eight steps: today, on Sage X3, and this screen now.
- **13:44 – The invoice screen now does Capture's match on Sage X3: each invoice line to the DELIVERY awaiting invoice
  (SCRUM-384).** James: "we match orders booked in Sage and sent to the supplier with the invoice received from the
  supplier... 100 percent replacing the Capture system process... this is a SAGE solution. no connection to access".
  `find-fields` on the server (x3_fields_capture.txt) gave the real names, so:
  - **Four new read-only data sets** in `x3_api.py`: `po_receipt_lines` (x3Purchasing.purchaseReceiptLine),
    `po_receipts` (purchaseReceipt - `supplierPackingSlip` is the supplier's delivery note), `purchase_invoices`
    (purchaseInvoice) and `supplier_invoices` (x3Finance.supplierInvoice - where go-live's open items are); in `SYNC_KEYS`
    so the 5-minute top-up keeps them current. `po_lines` optional fields: `_id`, `netPrice`,
    `quantityInPurchaseUnitInvoiced`, `numberOfReceipts`, `numberOfInvoices`, `matchingTolerance`. `with_optional` now
    counts a plain name (`_id`) only at the top level (`orderFromSupplier { _id }` had hidden it); other sets unchanged.
  - **The screen reads them itself**: in full once a day per environment, and whenever one has never been read
    (`x3_api.py pull ... --env`, background thread, as Daily Sales' Build; `capture_pull.json`). The Ready panel has two new
    tiles (receipts, invoices).
  - **Matching** (`x3_invoice_match.py`): the price against the PO line's NET price (gross less discount on the invoice
    passes when its value is the net); the quantity against the receipts' **awaiting invoice** (received − returned −
    rejected − invoiced), oldest first - or only the delivery whose note is on the invoice, so a second invoice for an
    invoiced delivery says "already invoiced"; receipt lines joined by `purchaseOrderLine._id`, else PO + part; the
    delivery note shown (not blocking); **already in Sage X3** = supplier + `supplierSourceDocument`. Receipts not read yet:
    the PO line's total received less invoiced. Test switch: only for a PO line with no receipt.
  - **Step 6 shown, not created**: a matched invoice shows the Sage X3 purchase invoice it would make (supplier, their
    number and date, each line against its receipt line). Nothing is written to Sage X3.
  - **Tests: 55, ALL PASS** (14 new: receipts, delivery note, already invoiced, no receipt, net price / discount,
    already in Sage X3, step 6, test switch beside receipts).
  - **Guide** rewritten: "What it replaces - the Capture process today, in Access" with Farhana's four screenshots
    (supplier name, address, VAT, phone, buyer and a customer's brand blanked before they went in), the same process on
    Sage X3, "Access → Sage X3: what each thing becomes", "Reconciling Access and Sage X3 at go-live", the matched invoice
    with its receipt and step 6. Architecture section updated to match.
  - **Data mapping - no change for the match**: supplier and part codes are kept, PO lines carry their price. Three points:
    (1) deliveries booked in on Access before go-live but not invoiced have no Sage X3 receipt - Finance's accrual (loading
    them as receipts would double the stock the stock load already has) - to confirm with Finance / Acuity; (2) the PO load
    should carry Access's line discount where there is one (the match compares the net price) - Acuity; (3) supplier VAT
    numbers on the Sage X3 supplier records let the screen recognise the supplier (else by name).
  - **Testing the whole process before go-live**: Goods In books a few real deliveries in SDI Mig as Sage X3 receipts
    with the supplier's delivery note, then those invoices are read with test mode off.
