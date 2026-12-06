# SDI Intelligence — Engineering Handoff / Accumulated State

**Purpose of this document:** This is a detailed working-state note for the SDI Intelligence AI
estimating engine, written so that a fresh chat (or a new collaborator) can pick up with the full
context that has been accumulated across many sessions, WITHOUT re-deriving decisions or repeating
mistakes. It is deliberately long. Read it fully before changing code. When in doubt, trust the
RUN OUTPUT and read-only diagnostics over any snapshot (including this document, which ages the
moment it is written).

Last updated: session of 2026-06-30 (Session 12+), after building the general FIXING/VINYL
bought-in recogniser and the cross-layer reconciliation pass.

---

## 0. WHAT HAS CHANGED SINCE §1–§12 WERE WRITTEN (2026-09-11)

### 0.TTI THE TTI TRACKER WORK, AS IT STANDS ON 15 NOV 2026 (read this before touching it)

Written so the next session does not lose it. Status words are JG's: implemented, tested,
deployed, proved on a real result. Only the last means fixed.

**How a drawing pack is found. JG's rule, word for word (15 Nov 2026):** "we find the pdfs, in
the ga pdfs we find the hierarchy of drawings needed, including the part and assembly files, as
well as the dxfs .. the ai runner only differs in that it doesn't read from the prototype
folder". And: "We need to take the latest one from design as the designers save there first and
then would usually move to prototype."

  * NO DRAWING INDEX in discovery. `src/drawing_index.py` was introduced on 9 Nov 2026 by a
    session, not asked for by JG. It was incomplete (it held almost none of the TTI Design area)
    and two tracker rows were priced from Prototype PDFs and DXFs while the Design folder held 11
    assemblies and 13 parts. JG: "forget the index". Do not bring it back as a prerequisite or as
    the authority for what exists. It survives only behind `--use-index`.
  * `pack_resolver.rows_for_job_now(drawing, areas)`: the job number names the job; each area is
    looked in, in order, for folders named for it; every folder of the job is listed at that
    moment; the resolver chooses. An area or folder that cannot be read, or does not answer in
    time, raises `PackCheckStalled` and the row is HELD. "Could not look" is never "not there".
  * TTI tracker batch (`src/tti_pricer.py`): Design, then Prototype. PROVED on 12181-00-GA.
  * AI runner (`src/live_enquiry_runner.py` `DesignShare`): Design ONLY. Deployed, not proved.
  * The page's Find drawing pack (`pack_resolver.main`): Design then Prototype. Deployed, not proved.

**Where a TTI estimate is saved. JG's instruction, word for word (15 Nov 2026):**
"results folder - full estimating extract: K:\Estimating\Completed\Live Enquiries\completed AI
briefs\TTI\$job_no . full estimating extract: C:\ClaudeVision (or ClaudeVision-s2 equivalent,
depending on the runner)\output\estimates . ONLY the GA PDF and the s/sheet estimate:
K:\Estimating\Completed\Live Enquiries\completed AI briefs\TTI\TTI_Amsterdam-Conference .
Drawing packs.. FULL ONLY HERE - K:\Estimating\Completed\AI Estimating\Live Enquiry\TTI\$job_no".
The estimate spreadsheets themselves also live in `K:\Estimating\Completed\AI Estimating\AISheets`
(`AISheets\<client>\<drawing>\<date time> (<qty> off)`). The conference copy and the tracker
cost are BATCH steps: a run started outside the batch does not get them.

**How the batch is run.** Five-job groups, two runners at once (the laptop cannot run three),
then a review gate before the next five. Each row's cost, files and ledger entry are written as
that row finishes. A request that got no answer is never sent again while its outcome is not
known: `--take-up ROW=RUN` names the run (checked against the row's drawing and units), or
`--resubmit-lost` says by hand that there is none. Never sync or publish while a job runs.
Master tracker: SharePoint, site TTiProjects2022, "TRACKER - MILWAUKEE AMSTERDAM CONFERENCE
2027.xlsx", tab Milwaukee, an Excel table `Table1` (A2:AN237 on 15 Nov). The batch has so far
run on a downloaded copy under `chatgptdropoff`.

**THE CHANGES BUTTON IS NOT READY. All five must be PROVED, not just built:**

  1. Permanent AI Row IDs written into the master tracker (tool in the reviewed package
     `tti_row_id_excel.py`, not yet brought in; trial on a backed-up copy first).
  2. A baseline built from the jobs already priced, so the first Check does not call them new
     (built: `POST /api/estimate/tti/changes/baseline`; no page button; never run on real results).
  3. The cost written back by row ID, re-found on the live master, not by row number or by
     drawing and quantity.
  4. The pack checked at preview must be the pack that is priced: a manifest handed from the
     preview to the batch, with a change between the two refused.
  5. Proof on the laptop, on both runners, with the Price button on for one row.

JG's acceptance: estimating or a PM says the tracker has changed; click Check changes; review
new / changed / unchanged / held with reasons; click Estimate changes. It opens the SharePoint
tracker itself. A change to an AI-written cost, formatting or row order never triggers an
estimate. A second click or an uncertain reply never makes a duplicate, across both services.
`SDI_TTI_CHANGES_RUN` stays unset until all five are proved. "Price the sheet" on the page runs
the same batch as the command line and is the first button to move to; it has no take-up.

**Choosing what runs (15 Nov 2026, JG: "set the number of jobs we want to run next based on
where we are on the sheet list ... re run a row we already have ran").** Two layers:

  * WORKS ON THE SHEET AS IT IS (batch and "Price the sheet" button): `--next N` takes the next N
    rows not yet run in sheet order (a drawing number, no cost, no earlier attempt on record, not
    in `--hold-rows` / `SDI_TTI_HOLD_ROWS` / `SDI_TTI_HOLD_OUT`); a row that finds no pack is
    listed and uses no place; `--from-row` moves where looking starts; `--drawings` names jobs by
    number; `--run-again` with rows or drawings named makes a NEW estimate for a row that
    FINISHED, keeps the earlier run in the ledger under `earlier`, and replaces the cost when the
    new run ends. A failed or unknown attempt is never "run again": that is recovery
    (`--take-up`, `--resubmit-lost`). The command line now takes the same one-writer claim as the
    page (`state\tti\batch.lock`) and a sheet's ledger is read from every folder a batch keeps
    one in. Tested, not yet deployed or proved.
  * BY PERMANENT ROW ID (reviewed package `tti_batch_controls`, routes
    `/api/estimate/tti/batches/{rows,preview,run,review}`, the lower panel in the TTI card): next
    N, deliberate rerun with a reason, and a review gate before the next batch. RUN IS OFF and its
    submit raises: it needs the AI Row ID column on the master and the seven capabilities the
    controller names (`stable_id_writeback`, `locked_writer`, `pack_input_pinning`,
    `durable_idempotent_submit`, `row_isolation`, `versioned_outputs`, `per_row_persistence`).
    Do not pass capability names to make the button clickable. A "Review / rerun" hyperlink
    column in the tracker (`#tti-row-id=<id>`) selects a row on the page and starts nothing.

**Drawing packs, as of the night of 15 Nov 2026 (build 044ae526, laptop merge db821ed4).**
JG: "no, we need to re extract. we know the drawing extracts we did were rubbish" ... "in the live
enquiry area on the K:// we need to create a new version" ... "only if someone does a one job run
and adds drawing files manually, otherwise it needs to re extract" ... "we need to have all the
logs in the html mail file - where they're specifically copied from - as well as the actual
copying of the files themselves and the identification of drawings that we would ideally have".

  * Every run copies its pack whole from W: into `Live Enquiry\<client>\<drawing> vN`. No saved
    extract is read again; earlier versions are left as they were (`pack_store.store`, fresh=True).
  * A folder a person filled by hand is used only on a one-job run; a batch passes it by.
  * A row whose pack files or top-level drawing are not all in the folder handed to the run is
    held ("held: pack not complete"); nothing is queued. Cause: 12736-00-01, priced on 15 Nov from
    a 10 Nov folder that lacked its top-level assembly PDF.
  * The tracker batch sends the pack's record with the job; the e-mail's pack block states where
    discovery looked, the W: folder, a "Copied from" folder for each file, the K: copy's folder,
    version, count and time, any file found and not given to the run (red), and "Drawings we
    would ideally have".
  * Nothing in the repository deletes, moves or renames anything on W: (29 write/delete lines in
    the 13 programs that name W: were read; all act on C: or K:). SolidWorks opens read-only and
    opens the K: copy. A server-side read-only right for the runner account would make it certain.

**The run started that night:** rows 3,4,5,7,8 again (`--run-again --drawings-only`), then
`--next 20` with the agreed hold rows. Plan (JG): 20 a day, check and send one by one; about 40
rows have packs; done by Wednesday. Next: review those packs and estimates, fix shared causes;
then the estimating pack status report and status report updates (JG has the details).

**Costing questions open on 12181-00-GA (run e2639e873262), for estimating, not to be guessed:**
timber cut from length sits on the Other Sheet row, which cannot price it (how does SDI price
timber sections?); two plywood pieces from files `_1_PLY` / `_2_PLY` under a part stated 18 mm
(each 18 mm, or two layers making 18?); the AI Print calculator has no 5 mm foamed PVC row (the
graphic is asked, with the 3 mm row's figure as a comparison, and not charged). A flag is not a
fix. AI Tube operations (cut, hole, slot) are not built. Document Manager stays OFF until it is
accepted.

Everything below §0 was written on 2026-06-30 and has not been revised since. Parts of it are now
WRONG rather than merely old, which is worse — a stale instruction reads exactly like a current
one. This section is the correction. Read it before §2, and treat it as superseding §2 wherever
the two disagree.

**Where the live specification actually lives.** Not in this file. The two pages under
`sdi-intelligence-backend/` are maintained against the working build and are the documents to
trust:

  * `sdi-estimating-guide.html` — the estimating user guide. Carries the money-provenance states,
    the three extract buttons, and what a degraded run means.
  * `sdi-intelligence-portal.html` — the architecture / delivery page, including the dependency
    preflight and the provenance table.

Both are current as of the commit that last touched them; `git log -1 -- <that file>` is the only
honest answer to "is the guide up to date". **They are only live for a reader once they are
deployed** — a pull that has not happened leaves the served copy behind the repo, and "the guide
is updated" and "the guide the estimators can see is updated" are different claims.

**§2 is out of date on the working method.** "Claude CANNOT edit JG's machine" and "the
`/mnt/project/` snapshot is STALE" describe a superseded arrangement in which complete files were
staged for manual deployment. Work now lands as commits on a branch (`main-2026`) which JG pulls.
The consequence worth keeping is unchanged and still bites: **what is deployed on
`C:\ClaudeVision` is whatever was last pulled, not what is on the branch.** Verify against run
output before reasoning about behaviour.

**TWO GITHUB REPOSITORIES, KEPT IN SYNC — ALWAYS (JG, standing rule).** The same code lives in two
places, and both must carry every change before anyone is told to pull or run:

  * `jbgray1874/ClaudeVision` — where cloud sessions commit and push (`main-2026`).
  * `jbgraysdi2026/ClaudeVision` — what the laptop pulls: `C:\ClaudeVision` runs the portal branch
    `claude/app-portal-main-2026`, which takes the engine by merging `main-2026`.

A cloud session attached to `jbgray1874` cannot push to `jbgraysdi2026`: it holds no login for that
account, and two repositories with the same name cannot be attached to one session. So a session
that has pushed engine work says so plainly, and the sync is done from the laptop, in this order:

    cd C:\ClaudeVision
    git fetch https://github.com/jbgray1874/ClaudeVision.git main-2026
    git merge --no-edit FETCH_HEAD
    git merge-base --is-ancestor <commit> HEAD; if ($?) { "fixes in" } else { "NOT in" }

Stop there unless it prints "fixes in"; if the merge reports a conflict, stop and send its output,
and never force-push or discard anything.

When the session has ALSO pushed portal work to `jbgray1874`'s `claude/app-portal-main-2026` (only
with JG's permission, as D-613's guard change was on 1 Nov 2026), that branch is merged the same way,
after checking the laptop already holds the portal commit it was built on, so nothing older rides in:

    git fetch https://github.com/jbgray1874/ClaudeVision.git claude/app-portal-main-2026
    git merge-base --is-ancestor <portal base> HEAD; if ($?) { git merge --no-edit FETCH_HEAD } else { "STOP: send  git log --oneline -5 FETCH_HEAD" }
    git merge-base --is-ancestor <portal commit> HEAD; if ($?) { "fixes in" } else { "NOT in" }

Then publish and restart, as ONE statement (3 Nov 2026 review: a printed "STOP" does not stop
the next pasted line; PowerShell runs each line of a paste on its own. A block in braces is read
whole before any of it runs, so a failed check really does stop the push and the restarts):

    git merge-base --is-ancestor <commit> HEAD
    if (-not $?) { "NOT in: stop here and send the output above" } else {
      git push origin HEAD
      git fetch origin main-2026
      git merge-base --is-ancestor FETCH_HEAD HEAD
      if (-not $?) { "STOP: send  git log --oneline HEAD..FETCH_HEAD" } else {
        git push origin HEAD:main-2026
        .\tools\start\restart-service.ps1
        .\tools\start\restart-service.ps1 -Port 8071 -TaskName "SDI Intelligence Service 8071"
        .\tools\start\restart-runner.ps1
        .\tools\start\check-services.ps1 -Ports 8071,8072
      }
    }

**SAGE X3 SCREENS AND MONDAY2FRIDAY CRM ARE IN GIT (6 Dec 2026; was "on the server", 4 Dec).** Until 6 Dec the
Sage X3 menu (Live Orders, Prototype Orders, SDI Sage X3 Search, Estimate -> Sage X3, Commercial Invoices, Daily
Sales, Regional Revenue, Tracker), their `app.py` mounts and their route modules were added to SDI-APP01's own files
by the Sage X3 installer and held in no branch, so every deploy, restore or other copy from git took them off
(1 Dec, 2-4 Dec, the laptop on 6 Dec). MONDAY2FRIDAY_HANDOVER.md step 3 put them on `main-2026`:

- `app.py`: the guarded Sage X3 block (`2c3fd0be`, the Sage X3 session's), straight after the HR mount (`80cd83c7`):
  those lines are the same on `main-2026` and the portal branch, so merging can't collide with SameDay or
  Monday2Friday. A screen whose module is missing or fails to load is skipped with a note, so the portal always starts.
- Beside it: `live_orders_routes.py`, `estimating_routes.py`, `guide_ask.py`, `daily_sales_routes.py`,
  `tracker_routes.py`, `tracker_export.py`, `commercial_invoice_routes.py`, `system_architecture.html` and the pages
  `live_orders_dashboard.html`, `est_x3_page.html`, `daily_sales_page.html`, `tracker_page.html`,
  `commercial_invoice_page.html`, from `claude/eloquent-babbage-o9etz3` at `35b6261c`. The engines (Prototype
  Orders, Search, Regional Revenue, Capacity) are still read from `C:\SDI_X3\repo` through `LIVE_ORDERS_HOME`, so
  that folder stays on the server, and their settings stay in the server's `.env`.
- `sdi-intelligence-portal.html`: the Sage X3 menu, sections, labels and "not switched on" script, made by running
  the installer itself against the committed page, then Monday2Friday CRM directly under Tracker
  (`add_m2f_to_portal.py`) and the AI Services list leaving it out.

Rules from here: never patch `app.py` or the portal page on the server; never run `add_live_orders_to_portal.py`
with `--apply` or `--heal` there (it copies `C:\SDI_X3\repo`'s route files over the committed ones when they
differ); the "SDI X3 screens guard" scheduled task is removed at the deploy that brings this in. The Sage X3 session
makes its changes to those files on `main-2026` (agreed 6 Dec); its migration runbook, scripts, engines and tracker
list stay on `claude/eloquent-babbage-o9etz3`, synced to `C:\SDI_X3\repo` rather than the portal folder. `push-to-server.ps1` says in green that the checkout carries the
Sage X3 screens and nothing needs running; only a checkout from before 6 Dec still gets the red restore steps
(installer, `add_m2f_to_portal.py`, restart). `sdi-intelligence-backend/tests/test_git_holds_what_the_server_runs.py`
fails if any of it goes missing.

Do not start a job unless check-services.ps1 shows EVERY service that answers on HEAD
(8071 included), and the job's report reads that commit on its "Engine build" line before a single
number is read. 6 Nov 2026 lost a morning to this: the block restarted 8072 and the runner but not
the laptop's 8071 task, which restart-service.ps1 does not touch without its own -Port and
-TaskName, and the 09:38 11908-22-GA run reported "Engine build 194d2c0", the night before's code.

The first block merges `jbgray1874`'s `main-2026` straight into the portal branch, with the commit
the session named as the proof. `git push origin HEAD` publishes the portal branch to
`jbgraysdi2026`. The next two lines keep `jbgraysdi2026`'s `main-2026` carrying every engine change:
it has held the portal branch's merges and three AM CRM connector commits since before 31 Oct, so
its history differs from `jbgray1874`'s `main-2026`. Both histories are preserved through merges,
never by force: it is moved forward to the portal tip, and only when that is a fast-forward. The two
`main-2026` branches point at one commit only if one is merged into the other, which would put the
portal history on the engine branch; that is a decision for JG, not a step of this sync.
`check-services.ps1` then reads every service on the machine, and nothing runs until each one that
answers is on HEAD.

30 Oct 2026 lost two hours to this: `git pull origin main-2026` said "Already up to date" because the
laptop's `origin` is `jbgraysdi2026`, which had none of the day's six commits, and the rerun replayed
the old read. 31 Oct 2026 hit it again the other way: the old first block pushed `jbgray1874`'s
`main-2026` over `jbgraysdi2026`'s, which was rejected because the two histories differ, and the
pull that followed brought back the old code. A session never tells JG to rerun until the check
prints "fixes in".

**§2 is still right that the venv is the only interpreter** — and this is now enforced rather than
remembered. `src/dependency_preflight.py` parses the "Core pipeline (required)" block of
`requirements.txt`, imports each module, and refuses to start the scan when a fatal package is
absent. It prints `sys.executable`, because the failure that prompted it was a box where
`.venv\Scripts\python.exe -c "import pdfplumber, pyodbc"` printed ok while `python src\main.py`
raised "pdfplumber is not installed". Two Pythons, and nothing on screen said which one was
running.

**Every saved record now declares whether it carries money.** `src/money_provenance.py` stamps one
of three states onto the record, unconditionally:

  * `excel_calculated` — Excel ran, the workbook was read back, the totals are the workbook's own.
  * `accepted_rows_only` — the accepted labour rows reached the JSON but no calculated totals did.
  * `pre_workbook` — the record predates the workbook stage. **Not a failure**, and not a price.

Plus `can_evidence_a_price`, one boolean for every consumer to read instead of inferring. This
exists because twenty-three archived 7332-01 records were searched for the one that could evidence
an accepted £80.09 and none could: they were all pre-workbook artefacts, with no
`final_estimate.totals` and no `workbook_labour.rows`. One cause, three symptoms — nothing to
check the figures against, an empty `operations` list on every part, and no link between the JSON
and the workbook. The read-back now writes both structures, which is the prerequisite for any
money-bearing baseline on any job.

**BOMs and routes are extractable without a costed run.** `src/bom_and_route_extract.py` builds
the BOM table, the route table and a derivation table (source file, page, reader, rank,
charged/ruled-out) from a saved record. It feeds an HTML file, a workbook tab named
`BOMs & Routes`, and `POST /api/estimate/extract` behind the three page buttons. Three refusals
are its substance: nothing is merged, a quantity is the row's own, and only a `required` operation
is charged.

Two bugs found building it, both worth remembering:

  * `source_drawing_data.operation_rows` read only `canonical_route`, while every real run writes
    `canonical_route_shadow`. The Operations sheet was therefore **empty on every job**, and an
    empty sheet read as "this pack states no operations". Both spellings and both nestings are now
    read.
  * A sheet row is a tooling **SETUP**, not a part. Thirteen route decisions legitimately reach
    twelve sheet rows when two parts share one nest. Nothing said so; the Routes block now carries
    a "shares that row with" column and says why the counts differ.

**The replay gate had never run.** All four replay tests were skipping silently for want of a
frozen `summary.json`. A missing fixture now FAILS (`SDI_REPLAY_ALLOW_MISSING=1` for local work),
provenance is required, and the reviewed 7332 expectations are pinned. `tools/freeze_replay_fixture.py`
freezes a baseline and refuses to in four specific ways: exit 3 when the record's own `processed_at`
contradicts the asserted date, 4 when a baseline is replaced without a stated review, 5 when the
record's numbers contradict the asserted ones, and 6 when they cannot be checked at all and no
companion artefact was hashed as evidence.

**The 7332-01 baseline to freeze** is the 2026-09-11 10:28 record at
`output\json\7332-01.json`: `money_provenance` is `excel_calculated`, unit £80.34, and the tube
bend appears on a priced row. Note that the record path is canonical per job and rewritten in
place, so **re-running 7332 overwrites it** — copy or freeze it before any re-run. The derived
fixture under `tests\replay\7332-01\` is a different, earlier, pre-workbook record and must not be
mistaken for it.

**Rules added on 2026-11-12/13 (release `510b8c28` on `main-2026`).** Each came from a fault
that cost reruns. They are generic and each has a regression test.

  * **A saved model read is reused only when it is complete.** `_sw_native_extract.json` sits
    beside the pack and is reused while the models' fingerprint matches. An extract that records
    a failed file, or one read out of somebody's open SolidWorks session, is read again. A file
    the Document Manager already read in its place is not asked for again. Before this, a failed
    read was inherited for good and rerunning an unchanged job reproduced the same failure. **So
    a rerun of an unchanged job proves nothing about a reader fix unless the record says the
    read was fresh.** The record carries `read_obtained` (fresh or reused, written when, by which
    reader build) and `read_cautions`.
  * **Whose document it was.** Each file's read records `document_owner`. For a document already
    open the reader records its configuration and unsaved state and says each caution. The
    engine closes only what it opened. Two runners take the one SolidWorks in turn for the model
    read only (`src/solidworks_turn.py`); costing runs side by side.
  * **A model envelope is not a blank.** A part its own model measured gets no category-default
    or borrowed blank. Its envelope is recorded (`model_envelope_unresolved`), no blank is
    written and it stays visibly unresolved. This is a safeguard, not finished costing: the
    construction still has to be evidenced or covered by a documented estimator allowance.
  * **A part is named by its code.** `.SLDPRT1` and the like come off the costed part's number;
    the printed spelling is kept in `part_number_as_printed`. Two parts are never merged.
  * **An unfinished run shows no validated price.** The service states `price_validated` (run
    finished without error and filed its workbook). Self-Running shows "failed/incomplete, no
    validated price" otherwise and keeps the figure under `unvalidated_price_gbp`. The job's last
    completed estimate is kept separately with its date. `src/ledger_correct.py` previews and,
    with `--apply`, holds existing rows whose run the audit found unfinished.
  * **Each runner files into its own output folder** (`wb_populate.workbook_output_dir`,
    `SDI_WB_OUTPUT_DIR`) and writes a run manifest (`<workbook stem>_deliverables.json`). The
    workbook folder used to be hard-coded for every runner, which crossed and lost files.
  * **The second runner is a git worktree** (`C:\ClaudeVision-s2`). Anything that reads `.git`
    directly must follow `gitdir:` and then `commondir`; the build reader now does.
  * **Tests.** `pytest-randomly` shuffles the order. `tests/conftest.py` empties the estimator's
    module-level price caches before every test; a new cache must be added to that list (a test
    enforces it). Two tests skip or run depending on whether an earlier test configured an API
    key, so the skip count moves by one between passes and the pass count with it. Run the suite
    from the main checkout and, before a release, once from a worktree as well.
  * **Price caches in production.** Each estimate is its own process, so the estimator's caches
    cannot cross jobs. The on-disk generated-price cache is shared on purpose and keyed on every
    field of the question plus provider, model and `CACHE_VERSION`. It has no age limit: open
    decision.

**Quantity and identity rules added on 2026-11-13.** Each was found by replaying a record, not
by rerunning a job.

  * **A space in a model assembly's name is not a second assembly.** The drawing printed
    `…-02GA`, the model named it `…-02 GA`; the product lost its edge to that sub-assembly and
    its children were set aside as "outside the product". The model tree now joins on the
    graph's own rule (white space only, exactly one record answering). A hyphen is still a
    different code.
  * **An assembly that shares a number with the part inside it is counted once.** The model's
    bill counts by number. For an assembly row the count comes from the assembly tree
    multiplied down from the product (`quantities_by_the_tree`).
  * **A sheet that lists its own number is not its own parent** (`src/bom_tree.py`). A
    self-row used to multiply at every depth: 26 plates and 52 bushes from a bill of 2 and 4.
  * **A count nobody read is not replaced by one.** The quantity cap still carries an
    uncounted quantity over the limit at 1, but marks it `quantity_unresolved`, flags it
    blocking and never passes it as a credible figure. It used to "reset to 1" with a warning,
    which hid the fault above.
  * **One bill row is one record.** The scan keeps the code it rejected
    (`part_number_rejected`); when that bill row is made a record, the nameless record of the
    same row is withdrawn.
  * **To check a quantity without a rerun:** replay the record's `document_analysis.bom_rows`
    through `bom_tree.resolve_effective_quantities`, and walk
    `solidworks_native.hierarchy` from the top assembly. Compare both with the costed
    quantity. Read records with `python3 -I` and print only the fields needed.

**The three calculators (2026-11-13).** Each is estimating's own workbook, named by a setting
and never copied into the repository. Unset, unreadable or laid out differently, the engine
prices as before and the run says why.

| Calculator | Setting | State |
|---|---|---|
| AI Box | `SDI_BOX_CALCULATOR_XLSX` | Live source of box pricing, read from the shared estimating drive (`src/box_calculator_sheet.py`). A calculator result is not proof the carton is right: the packing inputs still have to be. |
| AI Tube | `SDI_TUBE_CALCULATOR_XLSX` | `src/tube_calculator_sheet.py`. Its stock rows join the engine's tube and section price rows under their own part codes; a code it prices takes its price. Its cut, hole, slot and mitre rates are read and applied to nothing: open decision whether they replace the engine's tube-laser times. The sheet's own working area has every cost typed as 0. |
| AI Print | `SDI_PRINT_CALCULATOR_XLSX` | `src/print_calculator_sheet.py`. Works the sheet's sums cell for cell and prices NO estimate line yet. To confirm first: scrap entered as -0.7 (charges 30% of the sheet cost), one set-up cost for six substrates, one-orientation yield, sheet sizes and costs typed again inside the formulas. |

**Release `ddc6b5a0` (2026-11-13), the commit to deploy to both runners.** Full suite twice in
random order on that exact commit in a clean checkout: 11,561 passed and 11,562 passed, 0
failed (the one-test difference is the API-key skip described above). Test-merge into the
portal copy clean. An earlier pass on this set failed one test, the README rule that every
setting the engine reads is documented; the two calculator settings were added and the suite
rerun. Nothing in this release is proved on a fresh run yet. Box costing is accepted by JG as
an estimating allowance and is not a blocker. The five packs whose results this release should
change, and which are worth one diagnostic rerun each: 6364-01, 12674-01-GA, 12674-02-GA,
12773-01-GA, 11896-02-01-GA. The standing job-by-job checklist is on SCRUM-274; no item on it
closes because a run finishes.

**Corrections agreed with the reviewer on 2026-11-13. These supersede anything above that
reads differently.**

  * **Boxing and shipping are not blockers.** The AI Box calculator is accepted as an
    estimating allowance. Packaging stays a line with its source recorded; it holds no job.
  * **68-off on 11896-02-01-GA is a requested-quantity update, not a software fault.** That
    pack runs at 1, 8 and 68. Every other job keeps its agreed quantities.
  * **A TTI pilot run now is a test of the EXISTING estimating workflow.** It cannot prove
    the new calculators: both are switched off, tube operation rates are applied to nothing,
    and the print calculator prices no line.
  * **No tube stock row is assumed to be 6.1 m.** The reader takes each row's stock length
    from the row's own description (`stated_stock_length_m`). A row that states none, or two,
    replaces no catalogue price and is listed by `rows_without_a_stated_length`. On the
    workbook uploaded 13 Nov all 89 priced rows state 6.1 m and none is an exception.
  * **Two categories, neither customer-ready by itself:** a job that needs software repair,
    and a job that can go to estimating specifically for a rate or scope decision.
  * **TTI weekend batch:** pilot rows are chosen from the current TTI tracker and shown
    (row, drawing number, quantities) before anything is queued. The batch expands only after
    the pilot proves correct pack selection, no duplicate charging and reliable `AiCost`
    write-back. **Both tracker writers already exist and were extended on 13 Nov; do not
    build a third.** `src/tti_central.py` writes the central SharePoint sheet (row by drawing
    number, column by its `AI Cost`/`AiCost` header, one cell, read back) and now refuses a row
    whose Quantity differs from the quantity priced. `src/tti_pricer.py` writes the network
    copy and now takes its cost column from the same header, wherever it sits (P on one
    workbook, Q on another); `--col-cost` applies only when no column carries that header and
    the named column has no other heading. Not yet proved on the real tracker.
  * **Deployment state is whatever the laptop last printed.** A pushed commit is not a
    deployed one. As checked on the laptop on the evening of 13 Nov: both portals (8071,
    8072) and both runners were on portal commit `030ffc98`, which already includes
    `ddc6b5a0`, so the reader, quantity, duplicate-record and unfinished-price safeguards of
    that release ARE live there. What was missing from it: the tube stock-length rule
    (`7d3c5596`), the tracker-writer changes (`3d3df3f2`) and the bond rule below. An idle
    snapshot is not permission to restart: check both runners are idle immediately before
    any deployment. The server's portal is on older `00072f3f`; its work is paused and its
    grid configuration is left as it is.
  * **Two bonds that are two pieces of work are two charges (JG, 13 Nov 2026).** An
    assembly-scope bond naming several participants is ONE event, homed where they meet, not
    one per participant. A member's distinct bond does not suppress its assembly's bond:
    the one-level rule stands a bond down only for the same printed evidence, or a reading
    with none of its own. Source references, participants and quantity basis are kept.
    Labour time and set-up sharing remain estimating decisions.

Review copies sit in `C:\ClaudeVision\chatgptdropoff\AICalculators`; they are not the live
sources. Order of work agreed with JG: weekly Live Enquiry recovery first, then Print and
Tube, then the TTI jobs.

---

### 13 Nov 2026 evening: the release went live, and two tooling faults it exposed (e95107df)

- **Live.** Laptop checkout `65075d2a` contains `7f7f9790`. Both services and both runners report `65075d2`. The reruns of the weekly jobs started at 21:00 through Self-Running. A finished run is not acceptance: each record is checked against the standing list on SCRUM-274.
- **"2 SEPARATE RUNNERS STARTED" was a false alarm** (`bc0efa8c`). `restart-runner.ps1` matched every runner process on the machine, so the main runner's restart ended slot 2 too and then counted slot 2's return as a second main runner. A restart now touches only the slot asked for, read from `--slot` on the command line. There was never a second starter.
- **The publish left the watcher refused by its own lock** (`bc0efa8c`). A stopped watcher cannot release `live_enquiry.lock` and a new one refuses a lock touched in the last ten minutes. The publish step now ends leftover watcher processes, clears a lock whose holder has gone, will not remove one whose holder is alive, and waits to hear the watcher on 8071. Until that is deployed, `install-self-running-task.ps1` is the way to bring the watcher back.
- **A pack and the versions kept of it are one pack** (`e95107df`). Rows were held with "2 folders fit: X, X v2 - leave one" because the pack store files a changed pack beside the old one. The share now chooses: a folder a person made (no pack manifest, drawings in it) wins; otherwise the newest version; two folders a person made are still held. Nothing is deleted. Held on this at the time: 11896-01-00-GA, 11896-04-00-GA, 11896-08-01-GA.
- **Not proved on the laptop yet:** the two PowerShell changes could not be run in the cloud session. Their first proof is the next publish.
- **Still a sheet change, not software:** 11896-02-01-GA runs at 1 and 8 until 68 is on its row.

### 13 Nov 2026 late: the drawing pack, as kept, as read and as shown (48e9988b)

JG's rulings: the review copy must be an identical, accurate copy; "supported" is not "read"; a
kept file proves nothing about what was never gathered; no reruns to improve a review copy;
every e-mail and filed covering note shows the pack the run was given.

- **IGS and IGES are staged with the pack** (`700ae279`). Staging dropped them while the resolver gathered them. A selection of nothing but IGS is still refused.
- **Three answers, never one flag** (`45f36517`). The kept pack's `completeness` holds `source_pack`, `copy` and `read`. `intended_handling` per file is what the engine does with that kind of file. What a run read is written from its own record under `read_on_runs`.
- **Coverage of an unread IGS or STEP** needs a native model read on that run with the same file name or the same stated revision, and confirmed configurations. A drawing number alone establishes nothing.
- **Recovery** is `tools\dropoff_recover.py`: preview by default, `--apply` writes a new version beside the pack from sources whose fingerprints still match. The original and its run evidence are not written to.
- **E-mail and filed note** (`48e9988b`). Both carry, near the top: a link to the exact pack kept for the run (`/estimating/pack/<token>`, public portal address, behind sign-in), run id and pack version, each file's drawing number, revision, format and outcome, and PACK COMPLETENESS NOT PROVED with the reasons. Made at the one queueing place, so manual, Self-Running and TTI jobs all get it. Nothing is resent.
- **Not proved yet:** no real e-mail sent with the section, no real kept pack opened through the link, off-site access not confirmed, the page not loaded in a browser. The first job after deploy is the proof.
- **Limit:** the pack sits on the estimating laptop, so the link works while that laptop's service is up.
- **Still open, not resolved by any of this:** SA01 and SA02 unread on 11896-02-01-GA; `6364-02-015A` missing.
- **Agreed order:** let the running jobs finish; deploy when idle; check each record for missing parts, failed reads, wrong quantities and unpriced items; preview recovery of the four kept packs; rerun only estimates with an evidenced costing or scope fault.

### Where a run's estimate pack is written (JG, 13 Nov 2026: keep it like this)

- Main runner: `C:\ClaudeVision\output\estimates`. Slot 2: `C:\ClaudeVision-s2\output\estimates`.
- This is deliberate (`227f6204`, 12 Nov): one shared folder is how prices and attachments crossed on 10 and 11 Nov. JG has ruled it stays, going forwards. Do not merge the folders.
- A job that seems missing from one folder is in the other. The runner name on the job in Grid Control (ending `-s2` or not) and the run log's `[collect] looked in` line say which.
- Every finished run is also filed to AISheets and the completed AI briefs area, whichever runner ran it.

### 14 Nov 2026, after midnight: review verdict, rulings and the plan from here

- **Reviewer's verdict on six of tonight's records:** better component coverage, none cleared as a corrected estimate. Recorded on SCRUM-274 as regression evidence.
- **Two claimed fixes did not hold on a real run.** 6364-02 door pieces charged at 9, not 3 (`4931963e`): the count is the part's count times the per-part count from its own table, and one of those came out 3. The replay checked that step, not the charged line. 12674 bases still priced (£8.32, £6.24): `9f92c613` flags the base, it does not stop another fallback pricing it. Neither is diagnosed yet; both need the new records.
- **A reader fix does not force a fresh model read.** Reuse checks models, failures and schema, not reader code. Reruns cannot prove reader fixes without Fresh read. Proposed making a reader change force a fresh read; awaiting JG's OK (costs SolidWorks time).
- **Status words:** implemented, tested, deployed, proved on a real result. Only the last means fixed. Every costing fix gets a test from the saved record through to the charged workbook line.
- **JG rulings:** `v2` is the correct pack where both folders came from the pack store. Each runner keeps its own estimates folder.
- **Deployed:** `8541cc51` (laptop service `fbba4c3`). Pushed, not deployed: `3a6d404d`, one completed-estimates list on Grid Control with each bundle checked on the share and linked from the e-mail and note. Goes out with the first costing-fix release.
- **Agreed job plan:** 11896-08-01-GA run once after the preview; 11896-01-00-GA optional diagnostic (running 00:07); 11896-02-01-GA waits for piece review and the China Red rate, then 1, 8 and 68 together; 11896-04-00-GA held for the sheet decision; the other seven not rerun. Self-Running stays off until the preview shows exactly which jobs would start.
- **Next for the cloud session:** the eight `_record.json` files from 13 Nov, starting with the 6364-02 door pieces.

### 14 Nov 2026 morning: door count, base guess, the live checkout switch, repeat runs, polishing

Status words as agreed: implemented, tested, deployed, proved on a real result. Only the last means fixed.

- **Door pieces ×9 found and fixed** (`566ec856`). A piece listed under its part read its per-part count from the part's own table (3), and the part graph multiplied that by the part's 3 again. The piece now keeps its per-part count, and the graph does the multiplying, once. Tested on the final charged quantity (door pieces 3, not 9); replayed on seven records, only the six door pieces move. Deployed in `f7236bc0`. Not yet proved on a fresh estimate.
- **A drawn part whose construction nobody stated is not priced by a guess** (`d347ecbf`). The 12674 mounting bases (£8.32, £6.24) were priced by the market fallback from a measured size with no material and no thickness. A coded drawn part with no stated material, or no thickness for a measured blank, is now NOT PRICED with a manufacturing question. A safeguard, not a costing fix: both table estimates stay incomplete until the base's construction is established and costed. Deployed in `f7236bc0`.
- **The live checkout was switched to another project's branch at 09:49:43.** A pasted `git checkout claude/eloquent-babbage-o9etz3` ran in `C:\ClaudeVision`. That branch is the Sage X3 and Access runbook work and holds no estimating page, so both services answered "sdi-estimating-intelligence.html is not next to app.py". Restored with `git switch claude/app-portal-main-2026` (`f7236bc0`); tracked files were clean, nothing lost. **Rule: `C:\ClaudeVision` runs the services and holds the portal branch only. Other work goes in its own worktree (e.g. `git worktree add C:\ClaudeVision-ops <branch>`).** Any job the main runner started between 09:49:43 and the restore ran on the wrong code and is void.
- **Self-Running repeat runs: three faults found, fix pushed** (`20cbc620`, preview `d847094c`). Evidence: the ledger since 13 Nov 20:00 held one attempt each for 11896-08-01, 11896-08-02, 12773-01, 12674-01, 12674-02 and 12424-02, and none for the jobs that repeated (11896-04-00-GA, 11896-02-01-GA, 11896-01-00-GA, 6364-02). The TTI batch is ruled out: no tti_pricer process, and its files last written 11 Nov 19:32. Faults: an unreadable ledger was read as empty and saved over the real one; the run was queued before its attempt was saved; nothing asked the services what they had already run. Now: an unreadable ledger stops the cycle with the reason; the attempt is saved before the run is asked for; each cycle reads every service's run list and adopts any Self-Running run the ledger lacks. Tested (17 tests; 12 fail on the old code). The dry-run preview now reads the services too, so it shows exactly what a live cycle would start. Not deployed. The watcher stays disabled until it is.
- **Still to confirm on the laptop:** `self_running.log` lines with "cycle failed", the ledger's total attempts and earliest date, and the services' run list with `source` for runs since 13 Nov 20:00. These say which of the three faults fired.
- **12424 polishing charged on the insert and on its eight panels: fixed in code** (`54e6822a`). The insert's sheet says FINISH: POLISHED EDGES; that was charged on the insert as 31.7 minutes, timed from 15,864 mm of assembly-drawing line work (£17.48), while each panel was also polished on its own outline. config `EDGE_FINISH_OPERATIONS` now puts an edge finish on the members that carry it, whatever the evidence, and stands the assembly down with its reason. Replayed through the route compiler on seven saved records: 282 decisions, one changed. Not deployed. The unit-total change is to be read from the recalculated workbook in the combined replay, not taken as £17.48.
- **Still open on SCRUM-274, unchanged by this:** the cam lock's two identities on 6364-01 (£18.66 and £0) and its inherited machining and polish; 12773-02-103 at 40 off; the 12424 contradictory quantity warnings and UPC sticker; 6364-01 boards at 5 mm MFC; welding at parent and child on 11896-08-02 and 11896-01-00; edging source unit EA against metres; PACKOUT TOPPER at 12 unpriced; the 11896-04-00 top-assembly choice. The record-dependent ones need the records ZIP.

### 14 Nov 2026, late morning: deployed, and the settings file the branch switch took

- **Deployed.** Laptop `26bb8e3a` contains `0d52f882`: the repeat-run fix and preview (`20cbc620`, `d847094c`), polishing (`54e6822a`), door count (`566ec856`), base safeguard (`d347ecbf`). Both services and both runners on `26bb8e3`; both runners check in to both services. Status: deployed, not proved on a real result.
- **The branch switch also took the service's own settings file.** `claude/eloquent-babbage-o9etz3` tracks `sdi-intelligence-backend/.env`. On the portal branch that path is ignored, and git overwrites ignored files without asking: the checkout replaced the laptop's file with the branch's copy and the switch back deleted it. 8072 then would not start ("SDI_ALLOWED_ORIGINS is not set"). 909 laptop-only files at paths that branch tracks went the same way: a `venv` folder, Sage X3 files, old `.bak` copies, and five corpus files read only by offline ingest tools. None is used by estimating.
- **Repair.** Rebuilt from the branch's copy (`0915153a`). Its database password was stale (SQL state 28000); the root `.env` password connected with the same server, database, user and driver. Only the service file's `SDI_DB_PASSWORD` line was removed, so the root value applies; backup in the user profile (`sdi-env-backups`). Database error cleared. The service has no defaults for server, database or user: never remove those lines.
- **Access.** The API key is blank in the restored file, and "access gate is OFF" was already logged at the 09:42 start, before the switch. The runners send no key (none in the root `.env`, no environment variable, no `--api-key`) and the estimating page sends an empty one (`sdi-estimating-intelligence.html:1481`). Turning the key on is a separate change that needs every caller configured first. The restored file holds no Microsoft sign-in settings; public-route sign-in is a separate verification item. That branch on GitHub holds live service credentials in a committed `.env`: to be removed and the credentials rotated.
- **Self-Running stays disabled** until its dry-run preview is checked. The publish stopped at the disabled task; `e6e36160` (pushed, not deployed) leaves a disabled task off and carries on.
- **Next, diagnostic reruns, not acceptance**, started from the estimating page (Grid Control's Re-run hands a Self-Running job back to the disabled watcher): 6364-01 and 6364-02 (doors), 12424-02-GA (polishing), 12674-01-GA and 12674-02-GA (base). 11896-02-01-GA after the piece review and the China Red rate, at 1, 8 and 68.

## 1. WHAT THE PROJECT IS

SDI Intelligence is a Python engine at `C:\ClaudeVision\src\` that reads PDF + DXF engineering
drawings and produces a priced estimate workbook. Flow:

  drawings (PDF + DXF) → extraction (text, BOM rows, geometry) → part records →
  material + labour + bought-in estimation → priced estimate workbook (xlsx)

The goal is production go-live: the engine should produce estimates close enough to the manual
estimators' sheets that reviewers trust it, and structurally familiar enough that they can test it.

### People
- **James Gray (JG)** — lead developer / AI & Systems Controller. Treats Claude as a peer
  engineering collaborator. Actively challenges approaches that drift from first principles.
  Can run SQL directly against the database.
- **Tim Wilkes** — manual estimator; his rate card + manual sheets are the parity benchmark.
- **Tony Ford** — senior estimator; benchmark owner, non-technical. Owns verified tube rates.
- **James Ryan (JR) & Simon** — reviewers. Goal is to send them ~3 easy drawings to validate.
- A new starter is joining.

### The single most important principle (enforced repeatedly)
**NO MOCKING, EVER.** The engine must derive every output genuinely from drawing data / the
database, or honestly flag the gap. Hard-coded or approximated values that fake completeness are
WORSE than honest gaps — they corrupt parity signals and erode trust. A confidently-wrong number
(e.g. a £132 foam tape) is worse than an honestly-absent one. This has been enforced many times;
treat any temptation to "fill in a plausible value" as a signal to STOP and flag instead.

---

## 2. ENVIRONMENT FACTS (critical — these have caused wasted effort when forgotten)

- **Claude CANNOT edit JG's machine.** Claude produces complete drop-in files + read-only probe
  scripts to `/mnt/user-data/outputs/`. JG deploys them into `C:\ClaudeVision\src\` and runs.
- **The `/mnt/project/` snapshot is STALE.** It does NOT reflect what JG has deployed. Trust RUN
  OUTPUT over the snapshot. This caused wrong reasoning more than once — always verify the
  deployed code with `findstr` or a probe before assuming behaviour.
- **Run via the venv ONLY:** `C:\ClaudeVision\.venv\Scripts\python.exe`
- **Entry point is ALWAYS `main.py`.**
- **DXF reader SHIM:** `dxf_reader.py` imports from `dxf_reader.py.py` (double extension —
  DELIBERATE, do not "fix" or delete it).
- **Database:** SQL Server, **SDILive @ 10.0.0.200**, accessed via **pyodbc, ODBC Driver 18,
  autocommit**, user AIBot, via `config.get_connection(timeout=N)`. `sqlcmd` is NOT installed.
- **SQL comments must be plain `--`.** Decorative `====` separators trigger Msg 102 syntax errors
  in pyodbc DDL.
- **K: drive** maps to `\\10.0.0.4\shareddata$\Shared\Estimating`.
- **LLM = xAI/Grok**, called via `web_ai_price_lookup._call_xai_llm`; degrades gracefully if down.
- Verbatim descriptions only (never reword a catalogue/historical description).

### RUN COMMAND (regression anchor job 1282)
```
C:\ClaudeVision\.venv\Scripts\python.exe main.py --search-root "K:\Estimating\Completed\AI Estimating\Live Enquiry\1282 - Milwaukee Wall Bay" --folder-as-job
```

### PARITY COMMAND (vs Tim's manual .xls — needs --read-via-excel COM flag; openpyxl can't read .xls)
```
C:\ClaudeVision\.venv\Scripts\python.exe estimate_full_parity_report.py --summary-json "C:\ClaudeVision\output\json\1282 - Milwaukee Wall Bay.json" --workbook "K:\Estimating\Completed\Manual Estimates\2026\TTI\1282- MILWAUKEE RED 50cm PEG\1282-MILWAUKEE 50CM PEG WALL BAY(ISS 7)-.xls" --read-via-excel
```

### THE AUTHORITATIVE PRICING TEMPLATE (the SPEC)
`Blank_Estimate_Sheet__WB_2026.xlsx` (also at `C:\ClaudeVision\input\spreadsheets\`). JG declared
this the canonical SDI method — the engine MUST implement THIS template's formulas exactly, not
approximate them. Estimate sheet ~527 formulas, Labour ~264, Material Price Break ~26.

---

## 3. THE REGRESSION ANCHOR: JOB 1282

**1282 — Milwaukee 500mm Standard Wall Bay.** Folder-as-job: 7 PDFs + 14 DXFs, order qty 180 bays.
It is the HARDEST job in the corpus and is used as a stress test, NOT a first-correctness proof,
because it exercises many edge cases at once:
- Tubes via TWO detection paths (canonical "30x60x1.5 TUBE" and WALL-notation)
- A plastic/HIPS lens (1455-C-005)
- A weldment (1455-C-101)
- Loose electrical consumables described in assembly-note PROSE (page 10)
- Vinyl referenced by description (page 9)
- Packaging / delivery (commercial, order-specific)
- Per-bay vs per-order quantity complexity

Because so many edge cases overlap, 1282 is poor for proving the core path in isolation. The plan
is to ALSO use easy single-combination drawings (to prove each layer cleanly) and 12479 (Replen
Trolley) as a training/coding case (NOT a full run for now). Together they triangulate.

### Tim's GENUINE 1282 bought-in list (the target to converge on)
```
ELECTRICS - 50cm LOOM            £23.00  x1  -> £24.15   (bundled electrical assembly)
FIXING125  M8 x 25mm GUIDES      £0.22   x4  -> £0.92
FIXING2    CABLE TIES            £0.04   x3  -> £0.12    (real UDEF code is FIXING236)
FIXING5    4.0x10 POP RIVET      £0.01   x2  -> £0.02
FIXING1101 ADHESIVE CABLE CLIP   £0.12   x3  -> £0.37
FIXING49   M6 THREADED INSERT    £0.04   x4  -> £0.15
FIXING51   M8 LARGE THREADED INS £0.05   x4  -> £0.21
SLOTTEDTUBE01                    £3.65   x2  -> £7.59    (PREFERRED Tubes)
SLOTTEDTUBE02                    £3.65   x2  -> £7.59
SUBPLAS72  HEADER LENS (OPAL)    £1.02   x1  -> £1.07    (EAGLE)
VINYL03    KICK PLATE            £0.85   x1  -> £0.88
VINYL76    BASE PLATE            £0.85   x1  -> £0.88
POWDER5                          £4.00  x0.8 -> £3.33
BOX82 packaging                  £10.48  x1  -> £10.48   (Harleys)
Euro Pallet & misc               £2.50   x1  -> £2.50    (A.Dale)
Delivery Swadlincote             £280/artic x0.01 -> £2.86 (Hardings)
```
Tim total bought-in ≈ £63.62.

**Note on loom bundling:** Tim BUNDLES the electrical assembly into one "ELECTRICS 50cm LOOM" line
(£24.15). The engine SPLITS it into itemised parts (loom + junction box + LED light + downlights +
mains cable + earth strap + foam tape). JG has said **splitting/bundling is FINE — do not worry
about reconciling that difference.** They are not directly comparable and that's acceptable.

---

## 4. ARCHITECTURE — THE MULTI-LAYERED SOLUTION SET

JG's framing (important): the solution is a **multi-layered set, trained across a FINITE set of
drawing-pattern combinations.** "There are only so many combinations." Each layer handles a
different slice; the next layer backstops what the previous missed; the BOTTOM layer is always
"honest flag, don't guess" — that property is what makes the finite-combination approach robust
against combinations not yet seen.

### The layers (identification → pricing → flagging)
1. **DXF geometry** — flat-pattern parts: cut length, holes, bends from DXF (reliability 1.0 when
   a flat DXF is matched).
2. **Section detection** (tubes/RHS/SHS) — `document_builder._detect_section_stock`, two paths:
   - **canonical_profile**: "30 x 60 x 1.50mm TUBE 1125" (keyword + AxBxC). e.g. 3886-01.
   - **wall_notation**: detail drawings like 1448-01 page 4 ("60.0 EXT / 30.0 EXT / 1.5 WALL /
     1072.0 EXT"). Rule: "n.n WALL" = unambiguous tube signal; section sides = unqualified EXT
     dims >2×wall and ≤300mm; EXCLUDES qualified dims (FROM TOP/FROM BOTTOM/PITCH); large EXT
     >300 = length. Carries `review_section_profile=True` (flagged less-certain).
   - Section detection ALSO runs on the folder-as-job path in `drawing_job_merge.py` (the
     `[section]` print). This was a real deployment-gap bug: the section-detection pair
     (`drawing_job_merge.py` + `document_builder.py`) was not deployed while estimator.py was,
     so tubes priced as flat sheet with no `[section]` line. Lesson: confirm ALL related files
     deploy, not just the obvious one.
3. **Catalogue / UDEF pricing** — genuine prices from `dbo.UDEF_PARTS_TABLE_FOR_ESTIMATING`.
4. **Deterministic prose recogniser** — `bought_in_recogniser.py`: mines vocab from SDI history,
   matches head-word-anchored phrases in assembly-note prose, prices from historical_quote lines.
5. **LLM note-scan (backstop)** — `note_scan.py` via grok-4.3: finds items in unstructured prose
   the deterministic layer can't (interleaved descriptions).
6. **Honest flagging** — anything not grounded becomes "estimator to price", never a guess.

### Identification vs Pricing are DISTINCT roles
The LLM is excellent at *finding* items in prose (a genuine capability). It must NOT be relied on
to *price* known SDI part codes — for those, look up the real price (UDEF/history) or flag.
LLM-estimated prices are round-number guesses (junction box £12, LED £7.50) and must be LABELLED
as xAI/LLM estimates so estimators know to verify (see Pending #3 below).

---

## 5. KEY FILES

- `main.py` — entry point.
- `estimator.py` — the core: material/labour/bought-in estimation, section pricing, recognisers,
  reconciliation. (Most of this session's work is here.)
- `drawing_job_merge.py` — folder-as-job merge; runs section detection on the merged parts list
  BEFORE estimate_document. Imports `_detect_section_stock`, `_get_page_text`, `_page_lookup_key`
  from document_builder.
- `document_builder.py` — `_detect_section_stock` (two-path tube detection), page helpers.
- `bought_in_recogniser.py` — deterministic prose recogniser (layer 4).
- `note_scan.py` — LLM note-scan backstop (layer 5). (NOT in Claude's working copy this session —
  only on JG's machine; needs paste/upload to edit.)
- `web_ai_price_lookup.py` — xAI/Grok caller. Uploaded version reads `xai_model` from config with
  a grok-4.3 fallback (line ~265). If deployed src still 400s on grok-2 after config fix, the
  deployed copy is older than the upload — refresh it.
- `xlsx_output.py` — writes the estimate workbook + Decision Report + AI Provenance sheets.
- `config.py` — rate card (reverse-engineered from Tim's sheet), policies, model name, DB conn.
- `pricing_service.py` — pricing waterfall / PricingService.
- Template: `Blank_Estimate_Sheet__WB_2026.xlsx`.
- Catalogue tables: `dbo.UDEF_PARTS_TABLE_FOR_ESTIMATING`, `dbo.historical_quote_*`,
  `estimating_tube_rate` (dbo).

---

## 6. WHAT WAS BUILT / FIXED THIS SESSION (all staged in /mnt/user-data/outputs/, JG deploys)

### config.py
- **xai_model: "grok-2-latest" → "grok-4.3"** (line ~779). grok-2 was 400ing ALL session, so the
  LLM note-scan backstop was silently dead. With grok-4.3 it came alive and found 6 electrical
  items on 1282 (junction box, mains cable, earth strap, LED link light, GU10 downlight, loom).
  Current xAI flagship is grok-4.3 (verified via web search; older slugs redirect to it, but
  grok-2 is too old even for redirect).
- **Superseded 1 Nov 2026 by D-612.** The models are named once at the top of `src/config.py`
  (XAI_MODEL grok-4.7, XAI_VISION_MODEL, XAI_IMAGE_MODEL grok-imagine-image-2.0); `.env` overrides
  them with SDI_XAI_MODEL, SDI_XAI_VISION_MODEL and SDI_XAI_IMAGE_MODEL. No module names a model
  itself. `python src\xai_models.py` lists the account's models and checks the three settings.

### estimator.py (the big one — many changes; verified present via grep at end of session)
- **`_lookup_catalogue_tube_price`** (line ~540): matches a detected tube profile+length against
  UDEF priced rows by cross-section dims (order-independent) + wall±0.3 + length proximity,
  prefers "Preferred Tubes Ltd". Wired into the section path in `estimate_material` (~line 1399)
  BEFORE the mass-calc fallback. Verified: 3886-01 (L=1125) → SLOTTEDTUBE01 £3.57; 1448-01
  (L=1072) → SLOTTEDTUBE02 £3.57. NOTE: tube UNIT shows £4.54 = £3.57 catalogue material + in-house
  bend/finish/handling labour. This is CORRECT (SDI buys the tube as a length and bends/coats it).
- **Commercial placeholder skip** (top of `estimate_part`, ~line 2145): PACKAGING and DELIVERY
  stubs short-circuit estimation and stay £0 (`cost_method="commercial_placeholder_unpriced"`).
  Was a bug where they got re-priced to £16.97/£13.04.
- **Recogniser-price preservation guard** (top of `estimate_part`, ~line 2159): a bought-in stub
  carrying a price from the deterministic recogniser / LLM note-scan / UDEF-code recogniser KEEPS
  that price (returns immediately) instead of being re-costed via material+labour. This fixed the
  £132 foam tape (recogniser correctly set £0.28, but estimate_part was recomputing it as if it had
  geometry). Sources respected: `prose_recogniser_layer2`, `llm_note_scan`, `sdi_bom_code_udef_priced`.
  `sdi_bom_code_unpriced` passes through unpriced (None/flagged), NOT re-costed.
- **Tube ops display-strip** (in `estimate_process_times`, ~line 1748): for a bought-as-length
  tube (`_section_no_dxf`), strips `laser_cutting`/`saw` from the DISPLAYED `textual_operations`
  too (previously only the local `ops` used for labour was stripped, leaving the workbook showing
  a misleading "laser_cutting" on a tube that's never lasered). Cosmetic — does not change cost.
- **General SDI-coded bought-in recogniser** (`_recognise_sdi_coded_bought_in` ~line 2853,
  `_lookup_udef_exact_code` ~line 2687, regex `_SDI_BOUGHT_IN_CODE_RE` ~line 2733): finds ANY
  `FIXING\d+ / VINYL\d+ / PRINT\d+ / SUBPLAS\d+ / POWDER\d+` code in the BOM text and prices it
  from UDEF by **EXACT code** (`[Part code] = ?`, NEVER `LIKE` — a loose LIKE '%FIXING2%' matches
  FIXING236, FIXING2538, FIXING2658 (a £15 hinge), which would attach a wildly wrong price).
  Replaces reliance on the brittle hard-coded `patterns` list. Generalises to all drawings, no
  enumeration. If a code isn't priced in UDEF → flagged "estimator to price" (source
  `sdi_bom_code_unpriced`), never guessed. Verified in DB: FIXING125=£0.22 (M8 Swivel Glide),
  FIXING236=£0.02 (cable tie), FIXING1101=£0.12 (Adhesive Cable Clip), FIXING51x=rivet,
  VINYL76=£0.85 (Milwaukee Base Shelf 425x190), VINYL03=£0.85.
- **Vinyl-by-description matcher** (`_recognise_vinyl_callouts` ~line 2793,
  `_lookup_udef_vinyl_by_dimensions` ~line 2746, regex `_VINYL_CALLOUT_RE` ~line 2740): the
  page-9 vinyl is referenced by DESCRIPTION not code ("MILWAUKEE LOGO WHITE 425 W X 190 H"). The
  matcher extracts W×H and looks up UDEF vinyls by dimension. Prices ONLY when dimensions resolve
  to exactly ONE priced SKU (425x190 → unique VINYL76 £0.85, verified). 0 or many matches → flagged
  "estimator to price", never guessed. Verified: regex extracts 425/190 from real page-9 text.
- **Cross-layer reconciliation pass** (`_reconcile_bought_in` ~line 3105, `_bought_in_token_set`
  ~line 3055, `_bought_in_same_item` ~line 3074, `_BOUGHT_IN_SOURCE_RANK` ~line 3038; called at
  ~line 3384 before `estimable_parts` is built). Collapses the HARD duplicate case: the SAME
  physical item found by two DIFFERENT layers under different identifiers (BOM-table loom vs
  note-scan loom; FIXING5 vs BI-DOMERIVET). Matches on distinctive-token OVERLAP (containment),
  not exact key equality. Keeps the MOST-GROUNDED source (exact UDEF code 5 > BOM row 4 >
  deterministic 3 > unpriced-flag 2 > LLM 1 > placeholder 0), drops the duplicate, FLAGS the merge
  for audit (never silent). Guards verified: does NOT merge 50cm loom vs 100cm loom (number
  conflict), M8 glide vs M6 insert, or two different LED items. Fabricated parts and commercial
  placeholders are never dedup-dropped.

### xlsx_output.py (earlier this session)
- **Backed out Tim's JSON** (`job_bought_in_materials.json`): `_load_bought_in_for` is dead code,
  no longer called. Bought-in section is now sourced from the engine's part_estimates (drawing /
  catalogue derived), not from Tim's manually-produced sheets. JG: "back out tim's json read
  s/sheet. that's nasty." Honest trade-off accepted: output is genuine-but-incomplete vs Tim's
  complete-but-fake. Also fixed a dangling `_bi_total` reference that crashed xlsx generation.

### bought_in_recogniser.py (earlier this session)
- `best_priced_match` scoring changed from `shared/smaller` (let a 2-token phrase score 1.0 vs any
  longer line) to **Jaccard (shared/union)** + a plausibility guard rejecting implausibly-high
  prices on loose consumables. This is what found the CORRECT "Foam Tape 890x10x1.5mm" @ £0.28.

---

## 7. CURRENT 1282 STATE (as of last confirmed run, before the FIXING/VINYL/reconcile deploy)

- Document total ≈ £163.66 (was £128.31 before the LLM came alive and added 6 electrical items).
- Tubes: catalogue-priced £3.57/Preferred Tubes (unit £4.54 with in-house ops). CORRECT.
- Consumables (deterministic): Foam Tape £0.28, Dome Rivet £0.01, Adhesive Cable £1.16.
- Electricals (LLM note-scan): Junction box £12, mains cable £3.75, earth strap £0.85, LED link
  light £7.50, GU10 downlight £4.50 x2, 50cm lighting loom £2.25 — ALL round-number LLM guesses,
  flagged "AI-identified... verify", but NOT YET labelled clearly as xAI-sourced in the provenance
  sheet (Pending #3).
- Packaging £0 / Delivery £0, flagged. xlsx generates with Decision Report + AI Provenance sheets.

### AI Provenance sheet — how to read the rate/source column
- **"SDI Displays Ltd <date>"** = price came from the DATABASE (UDEF/historical). Most trustworthy.
- **"config rate card"** = from config.py rates, reverse-engineered from Tim's sheet. Grounded in
  SDI method.
- **blank / "—"** = NO grounded source = currently the LLM-estimated prices. Honest (no source) but
  not yet clearly labelled as "xAI LLM estimate" — that's Pending #3.

---

## 8. PENDING / NEXT STEPS (priority order)

### IMMEDIATE (in flight at handoff)
1. Confirm the run with the FIXING/VINYL recognisers + reconciliation pass:
   - Look for `[DEBUG] SDI-coded bought-in recognised: ... ['FIXING125','FIXING236',...]`
   - Look for `[DEBUG] Vinyl/logo callouts recognised: ... ['VINYL76']`
   - Look for `[reconcile] N duplicate bought-in line(s) merged` (tells us real cross-layer dupes)
   - Confirm the loom appears ONCE, fixings (GLIDE/NUTSERT/cable tie) and base-plate VINYL76
     appear with genuine UDEF prices.

2. **#3 — xAI/LLM price label.** Make note-scan-priced items carry `cost_source: "xai_llm_estimate"`
   (and a clear flag "Price is an xAI LLM estimate — verify") so the AI Provenance sheet shows the
   LLM as the price source instead of a blank. NEEDS `note_scan.py` (only on JG's machine). The
   relevant lines are around: stub price set at ~line 379-382 (`_price["source"]` flows into
   `cost_source`), flag built ~line 387. Get it via:
   `findstr /N "_price source cost_source def " note_scan.py`  or upload the file.

### THEN (JG's sequence)
3. **DXF quality examination** — NOT done yet. DXF MATCHING works (11/14 matched on 1282), but the
   extraction QUALITY/numbers are unexamined. Suspect numbers to verify:
   - 1449-01C reports **386 holes** (pegboard — plausible but check for path-doubling).
   - Tube cut-lengths 1448-01 = 10873mm / 3886-01 = 9379mm (GA-page rollup noise; harmless for
     catalogue-priced material but check it doesn't drive labour).
   - Several `reliability:1.0 dxf_flat_pattern` parts need cut-length / hole-count verification vs
     the drawings.
   PLAN: inspect 12479 DXFs directly here (uploaded) as a ground-truth training case + build a
   read-only 1282 DXF-quality probe. Tune against both combination sets at once. JG's intuition:
   tightening DXFs may also bring routes/assemblies closer.

4. Run main + parity with tubes/consumables/fixings/vinyl genuine; see where material & labour land.

5. **Find easy drawings; send 3 to JR.** A simple flat-steel job proves the core path cleanly,
   away from 1282's edge cases.

6. **AI-vs-manual STRUCTURAL comparison** (for adoption). JG wants the AI sheet to LOOK structurally
   familiar to the manual so reviewers trust it. Claude OFFERED to open both and produce an honest
   structural diff (section order, headers, layout divergence, what xlsx_output.py needs to change).
   NEEDS the AI-generated workbook uploaded (Claude has the template + Tim's manual data, not the
   generated output). Familiarity of layout is part of the product, not cosmetic.

### OTHER GENUINE GAPS STILL OPEN
- **Kick-plate vinyl (VINYL03)** — NOT captured and honestly NOT determinable from 1282's drawings:
  page 9 only states dimensions for the base-plate logo (425x190), not the kick plate; and the UDEF
  VINYL03 ("NOTHING BUT HEAVY DUTY 900x61") doesn't correspond to a Milwaukee kick plate. "Kick
  plate vinyl" matches 11 SKUs in UDEF. Leaving it flagged-absent is CORRECT — pricing it would be
  guessing. Needs a dimension on the drawing or a human to pick the SKU.
- **SerpAPI / web lookup TIMED OUT** — it's the BOTTOM of the pricing waterfall (fallback for
  genuinely-unknown parts only). It did NOT break the run (prices came from catalogue/history). JG
  asked whether to fix/replace. Advice: DON'T prioritise — not on critical path; for adoption you
  WANT unknowns flagged "estimator to price", not web-scraped. If replaced later, the cleaner
  answer is LLM-with-web-search via grok-4.3, not a separate SerpAPI dependency.
- Reconciliation is a HEURISTIC on description tokens. It catches the known dupes (loom, rivet) and
  holds the tested false-positive guards, but a future drawing could have two genuinely-different
  items with very similar descriptions. Safety net = every merge is FLAGGED, not silent. Tune token
  rules only if a wrong merge actually surfaces.
- Hard-coded `patterns` list in `extract_bought_in_from_pages` still exists (for non-coded items
  like SHFP28, MAGNET23). The general code-recogniser runs AFTER it and dedups against it. Fine.
- `main.py:~487` still references `job_bought_in_materials.json` (cosmetic, confirm not in the
  active path).
- `estimating_tube_rate` (dbo, 3 rows, Preferred Tubes, status pending_supplier_invoice) is the
  correct long-term home for Tony's verified tube rates — currently UNPRICED (unit_price_gbp=None),
  so UDEF is the genuine source for now. Needs Tony's prices later.
- BoughtInCatalogue duplicate-price hygiene (same SKU at two prices; a view filters out
  rag_fallback so the less-reliable web_indicative price can win). Lower priority.
- Three "Rose Hero Bay" M&S ingestion rejects (column truncation) logged for later.
- Vector DB / RAG corpus (pgvector or ChromaDB/Qdrant) — BACKLOG. Prerequisite: Tim's time rules
  integrated + 10+ parity runs done.

---

## 9. DISCIPLINE / WORKING PRINCIPLES (reinforced repeatedly — follow these)

- **NO MOCKING.** Derive genuinely or flag. Confidently-wrong > honestly-absent is FALSE — the
  reverse is true. (£132 foam tape, £15 hinge from loose LIKE — both are the trap.)
- **EXACT-code matching for catalogue lookups**, never loose LIKE, or you attach the wrong price.
- **VERIFY against real extracted data before building.** Test regexes/logic against the ACTUAL
  page text and DB, not idealised strings. Two failed tests on real data is the signal to find the
  right rule, not to tune until it passes.
- **Lean on read-only DIAGNOSTIC PROBES to find runtime reality BEFORE staging fixes.** Claude
  reasoned WRONGLY more than once about pipeline internals (assumed deployment gap, then logic bug;
  real causes were stale snapshot + downstream override + parts having empty `pages` at the
  section-loop stage). The probes showed truth; assumptions didn't. When a fix "should fire" but
  doesn't, BUILD A PROBE rather than reason in circles.
- **Trust RUN OUTPUT over the stale /mnt/project/ snapshot (and over this document).**
- **ONE change at a time, parity-check, hold the 1282 regression at every step.**
- **Deterministic-primary, LLM-backstop.** The deterministic layer is the primary; the LLM only
  backstops what it misses (and only PRICES via flag/verify, never grounds a price).
- **Distinguish IDENTIFICATION from PRICING** — finding an item and pricing it are different jobs.
- **Bottom layer always "honest flag, don't guess"** — this is what makes the finite-combination
  approach robust against unseen combinations.
- **WHAT THE ENGINE INFERRED STAYS IN (JG, 5 Nov 2026).** The engine drives the estimate; it is
  not a tool that questions everything. A weld it inferred stays charged, and a row it inferred
  stays a line, even with no recorded source. Do not turn inferred work into a question or drop
  it from the price. "Honest flag" is for where there is nothing to infer from. (D-715 and D-716
  did the opposite on 12676-01-GA2 and were reverted in ad86873f.)
- **JIRA STAYS CURRENT (JG, 7 Nov 2026): "this needs to be constantly updated. we need to update
  the start and end dates also as we go".** After each pushed change, comment on the SCRUM issue it
  serves: what changed, the commit, the status. Set Start date (`customfield_10015`) when work on an
  issue begins, from its first commit, and Due date when its development finishes. Status: To Do,
  then In Progress while being built, In Review when built, tested and live on the laptop, and Done
  only when JG accepts. Work done or under way that Jira does not have gets its own issue. No
  customer names in Jira.
- **Confirm ALL related files deploy**, not just the obvious one (the section-detection pair gap).
- **Solutions must EXTEND across all drawings**, not special-case 1282 (general recognisers, not
  enumerated lists).

---

## 10. READ-ONLY DIAGNOSTIC PROBES BUILT (in /mnt/user-data/outputs/ — pattern to reuse)

- `_section_diag.py` — replays section detection against the live JSON.
- `_part_fields_diag.py` — dumps all fields/keys on specific parts.
- `_section_value_diag.py` — inspects section_stock + costing values on the costed record.
- `_notescan_price_diag.py` — note-scan price provenance + loom double-count check.
- `_fixing_lookup_diag.py` — discovers DB columns, then checks FIXING/VINYL codes in UDEF /
  historical_quote_material. (KEY LEARNING: historical_quote_material columns are
  material_code / supplier_name / unit_price_gbp / material_cost_gbp / effective_date /
  source_sheet — NOT part_code/description. UDEF is the genuine bought-in source.)
- `_vinyl_match_diag.py` — confirmed 425x190 is UNIQUE in UDEF (→ VINYL76), kick-plate vinyl is
  ambiguous (11 SKUs).

Probe pattern: import config; `cn = config.get_connection(timeout=N)`; discover schema via
INFORMATION_SCHEMA.COLUMNS before guessing column names; print results; close. Read-only always.

---

## 11. DB FACTS WORTH KEEPING

- **UDEF** (`dbo.UDEF_PARTS_TABLE_FOR_ESTIMATING`): columns `[Part code]`, `[Description]`,
  `[System cost per]`, `[Supplier name]`, `[UOM]`. The genuine bought-in price source. Match by
  EXACT `[Part code]`.
- **historical_quote_material** (dbo): columns material_code, supplier_code, supplier_name, unit,
  unit_price_gbp, quantity_per_unit, scrap_pct, material_cost_gbp, effective_date, source_sheet,
  source_cell_ref, raw_material_json, created_at. (Engine reads dbo.historical_quote_*; the
  AIEstimating.historical_quote_* tables are EMPTY — ingestion must land in dbo.)
- SLOTTEDTUBE01 = "ERW RECT. 60 x 30 x 1.5mm @ 1125mm SLOTTED TUBE Drawing 3886 Lower Leg" £3.57.
  SLOTTEDTUBE02 = same @ 1072mm Drawing 1448 Upper Leg £3.57. Length is the discriminator.
- Preferred Tubes Ltd — verified real supplier (Birdhall Industrial Park, Stockport SK3 0SZ).

---

## 12. HOW TO RESUME IN A NEW CHAT

1. Read this whole document first.
2. Do NOT trust the /mnt/project/ snapshot — verify deployed code with `findstr` / a probe.
3. The deployed `src` + the latest RUN OUTPUT are the source of truth.
4. Before changing anything, confirm what's actually deployed (line-number / grep check) so edits
   match the real file, not this doc's possibly-aged description.
5. Keep the discipline in §9. When a fix "should work" but doesn't, build a read-only probe.
6. Produce drop-in files to outputs/ for JG to deploy; never assume Claude can edit the machine.
