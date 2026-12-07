# Monday2Friday handover, and merging it with the Sage X3 work

4 December 2026. For JG, and for the session that brings the Monday2Friday work and the Sage X3
work together.

> **Status, 6 Dec 2026: the merge is done and deployed.** §3 steps 2 and 3 are done on `main-2026` (the Sage X3
> session agreed, and wrote the `app.py` block, `2c3fd0be`). Step 4, the deploy, is done too: the laptop merged
> `main-2026` at `bf6e6e22` into its portal branch (`git merge -X theirs`, because that branch already carried
> 20 Nov copies of the Live Orders and Estimate files: only those old lines were replaced), published it, and
> deployed it with `push-to-server.ps1`. The server runs that merge (portal header `EDCAC3F9`), with all 8 Sage X3
> screens and Monday2Friday CRM in the menu. The "SDI X3 screens guard" task is gone from the server. James set
> the access code in Settings, and Kayleigh has the walkthrough email
> (`output/Kayleigh_Monday2Friday_walkthrough_6_Dec.eml`); the code went to her separately.
> Still to do: the monday.com key (`M2F_MONDAY_TOKEN` in the server's `sdi-intelligence-backend\.env`, then a
> restart), and the Sage X3 IDs (§6). The rules from here are in `CLAUDE.md` and
> `SDI_Intelligence_HANDOFF_STATE_2.md`. Read §1 to §3 before changing `app.py`, `sdi-intelligence-portal.html` or
> anything on the server.

---

## 1. Why merge: three lines of work, one server, no branch that matches it

Everything below runs in one service on SDI-APP01: `SDIIntelligence`, port 8071, folder
`C:\ClaudeVision\sdi-intelligence-backend`. Three lines of work deploy into that one folder by
different routes, and they share three files there: `sdi-intelligence-portal.html`, `app.py` and
`.env`.

| Line of work | Branch | How it reaches the server | What it writes there |
|---|---|---|---|
| Engine and **Monday2Friday** (this session) | `jbgray1874/ClaudeVision` `main-2026` (head `8df50513`) | Laptop merges into the portal branch, then `tools\start\push-to-server.ps1 -Apply` copies tracked files | The whole of `app.py`; the portal page (held back if it would remove the Sage X3 menu); `m2f/`; `services.json` |
| **Portal** (SDI Live, HRInventry, ...) | `claude/app-portal-main-2026` (laptop: `jbgraysdi2026`; copy on `jbgray1874` at `aeb1e6f6`) | The same `push-to-server.ps1` | The same files. Its page, `app.py` and `services.json` differ from `main-2026`'s |
| **Sage X3 screens** | `jbgray1874/ClaudeVision` `claude/eloquent-babbage-o9etz3` (head `2210f56d`) | On the server, from `C:\SDI_X3\repo`: `deploy_live_orders_server.ps1`, `add_live_orders_to_portal.py --apply` | Copies its route modules and pages into the backend folder; **inserts** mounts into `app.py` and menu items, sections and labels into the portal page; adds settings to `.env` |

**What goes wrong, every time:**

1. Copying `app.py` from the laptop removes the Sage X3 mounts. Daily Sales, Tracker and Commercial
   Invoices stop answering until the Sage X3 installer is run again.
2. Copying the portal page removes the Sage X3 menu. This happened on 1 Dec and again between 2 and
   4 Dec. Since `c2f547c9`, `push-to-server.ps1` holds the page back when that would happen.
   The side effect: portal-page changes from `main-2026` and the portal branch don't reach the
   server either.
3. Monday2Friday's menu item can only go in after the Sage X3 menu is there.
   `add_m2f_to_portal.py` has to run after the Sage X3 installer, so the order matters.
4. Both installers find their place in the page by matching exact text (`<div class="grp">AI Services</div>`,
   `<a data-view="tracker">`, `SERVICES.forEach(s=>{`). Any edit to that text in a branch makes an
   installer miss or refuse.
5. No branch holds what the server actually runs, so nobody can test that combination before it goes
   live. Each fix is made on the server by hand, and the next deploy undoes it.

The fix is to make **one branch hold everything the server runs**, so that one deploy carries it all
and the in-place installers have nothing left to do (§3).

---

## 2. Facts about the Sage X3 branch the merge has to handle

- **It shares no history with `main-2026`.** `git merge-base origin/main-2026 origin/claude/eloquent-babbage-o9etz3`
  prints nothing.
  - It has 495 commits of its own; `main-2026` has 1,733 that it doesn't.
  - A `git merge` would need `--allow-unrelated-histories` and would conflict on every shared file.
    **Don't merge the histories.** Copy the server-facing files in (§3).
- **Its `app.py` and portal page are the 16 Jul 2026 snapshot** (`7cad3637`), thousands of lines
  behind. Its changes to those two files exist only as the text constants inside
  `add_live_orders_to_portal.py` (`MOUNT`, `NAV`, `SECTION`, `EST_*`, `DS_*` and the rest).
- **Files only that branch has, which the server runs**:
  - backend folder: `live_orders_routes.py`, `estimating_routes.py`, `guide_ask.py`,
    `daily_sales_routes.py`, `tracker_routes.py`, `tracker_export.py`,
    `commercial_invoice_routes.py`;
  - pages, from `sagex3/...`: `live_orders_dashboard.html`, `est_x3_page.html`,
    `daily_sales_page.html`, `tracker_page.html`, `commercial_invoice_page.html`, plus the
    Prototype Orders, Search and Regional Revenue pages served by `live_orders_routes.py`.
  - None of these exist on `main-2026`. Nothing on either branch has the same name, so copying them
    in doesn't overwrite anything.
- **The installer writes `.env`** (Live Orders, Daily Sales, Tracker and Commercial Invoices
  settings, with full paths into `C:\SDI_X3\repo`). Several route modules read their pages and data
  through those paths, so `C:\SDI_X3\repo` stays on the server as Sage X3's home whatever is merged.
- **The branch tracks `sdi-intelligence-backend/.env`**, plus old copies of the portal page
  (`...-damaged.html`, `..._1.html`, `..._pre_final.html` and others).
  - This handover did not open the `.env`.
  - Copy it nowhere. The Sage X3 side asked that `.env` is never touched.
  - JG to decide: if it holds live keys, take it out of the branch and change those keys.
- **Daily Sales and Regional Revenue have their own Finance passcode** (`--finance-passcode`).
  It is separate from Monday2Friday's access code (§5.4).

---

## 3. The merge, step by step

Copy the server-facing files in, review them, and cover them with tests. Do not do a history merge.
One session does steps 2 to 4, and JG runs the server commands.

**Step 0. Freeze (JG, now).** Until step 4:
- no `push-to-server.ps1 -Apply`;
- no Sage X3 installer `--apply`;
- the only exception is restoring the menu, if it vanishes.

**Step 1. Record what the server runs (JG, on the server, admin PowerShell).** This is for checking
against later. `.env` is deliberately left out.

```powershell
$d = "C:\ClaudeVision-server-snapshot-$(Get-Date -Format yyyyMMdd-HHmm)"; New-Item -ItemType Directory $d | Out-Null
$b = "C:\ClaudeVision\sdi-intelligence-backend"
Copy-Item "$b\sdi-intelligence-portal.html", "$b\app.py" $d
Get-ChildItem $b -File | Where-Object { $_.Name -match '^(live_orders|estimating|guide_ask|daily_sales|tracker|commercial_invoice|est_x3|prototype|x3_search|regional)' } | Copy-Item -Destination $d
Get-ChildItem $b -File | Select-Object Name, Length, LastWriteTime | Out-File "$d\backend-files.txt"
Get-Content C:\ClaudeVision\.sdi-commit; $d
```

Attach the files in that folder to the merge session's chat.

**Step 2. Build it on the branch the laptop deploys (merge session).**
- The laptop deploys `claude/app-portal-main-2026`, whose page, `app.py` and `services.json` differ
  from `main-2026`'s. So build on the portal branch after merging `main-2026` into it, or on
  `main-2026` and resolve those three files when the laptop merges. JG decides which; the portal
  branch is the safer base.
- Then:
  1. **Route modules and pages**: copy the files listed in §2 from the Sage X3 branch, at the paths
     the server uses (`git show origin/claude/eloquent-babbage-o9etz3:<path> > <path>`). Check each
     module's imports and its `.env` paths still resolve.
  2. **`app.py`**: add the Sage X3 mounts, which are the installer's `MOUNT`, `EST_MOUNT`,
     `DS_MOUNT` and the rest, beside `from m2f_routes import router as m2f_router`.
  3. **The portal page**: run both installers against a copy of the branch's page:
     - Sage X3 first: `add_live_orders_to_portal.py --target <temp folder>`, preview, then
       `--apply`, with its `REPO` pointing at a checkout of the Sage X3 branch for the pages.
     - Then `add_m2f_to_portal.py --target <temp folder> --apply`.
     - Commit the resulting page. It then carries:
       - the Sage X3 menu, sections and labels;
       - **Monday2Friday CRM** directly under Tracker Sage X3;
       - the AI Services filter `SERVICES.filter(s=>s.ai_services!==false)`.
     - Diff it against the step 1 snapshot: the only differences should be portal-branch changes
       the server hasn't had yet.
  4. **`.env`**: not committed. The installer's `.env` step stays a server-only job.
  5. **Tests**:
     - the backend suite;
     - a new test that every `data-view` in the menu has a section and a label;
     - a new test that both installers, in preview against the committed page and `app.py`, report
       nothing to do.
- After this, push-to-server's hold-back stops triggering, because the laptop's page now has the
  Sage X3 menu. Keep the hold-back as a safety net.

**Step 3. Agree who owns what from now on.** These need writing down in the Sage X3 runbook and in
`SDI_Intelligence_HANDOFF_STATE_2.md`:
- Once committed, the route modules live in **this** repository's branch. The Sage X3 side edits
  them there.
- `deploy_live_orders_server.ps1` keeps syncing `C:\SDI_X3\repo` and writing `.env` settings. It
  stops copying route modules and stops patching `app.py` and the page. Otherwise an older copy in
  `C:\SDI_X3\repo` overwrites the committed one.
- **New menu items go in the committed page, never patched in on the server.**

**Step 4. One deploy (JG).**
1. The usual laptop sync and its "fixes in" check (two-repo rule, `SDI_Intelligence_HANDOFF_STATE_2.md` §0).
2. `push-to-server.ps1 -Apply`, then `Restart-Service SDIIntelligence -Force`.
3. Hard refresh (Ctrl+F5). Check every Sage X3 screen, Monday2Friday CRM and AI Services.
4. Run both installers **without** `--apply`. Both must say there is nothing to do.

---

## 4. Monday2Friday: where everything is

SDI Monday2Friday is the CRM and forecast for Kayleigh Thornhill's Boots account team. It replaced
their tracker spreadsheet: Monday2Friday is now the master, and the spreadsheet is import and export
only.
- Link: `http://10.0.0.5:8071/m2f`, or **Monday2Friday CRM** in the portal menu, under the Sage X3
  screens.
- People: Kayleigh (AD), with AMs Chloe F, Izzie and Selina and PMs Chloe M, Ian K and Conor U.

| What | Where (under `sdi-intelligence-backend/`) |
|---|---|
| API and pages (mounted in `app.py`: `from m2f_routes import router as m2f_router`) | `m2f_routes.py` |
| Master data, edits, change log, forecasts, emails, monday links | `m2f/service.py` (SQLite store per workspace) |
| Workspace definition: Boots statuses and labels, team, groups, modules, monday settings | `m2f/workspaces/boots-account-team.json`, `m2f/workspaces.py` |
| Access code | `m2f/access.py`, `m2f/web/unlock.html` |
| Invoicing rules (SCRUM-377), company-wide | `m2f/invoicing.py`, `m2f/web/invoicing.html` |
| monday.com link (read-only) | `m2f/links/monday.py` |
| The app, user guide, architecture | `m2f/web/index.html`, `guide.html`, `architecture.html`; `m2f/help/guide.json`, `faq.json` |
| MCP server | `/mcp/m2f` (`m2f/mcp_server.py`) |
| Menu item on the server | `add_m2f_to_portal.py`: a no-op once §3 is done |
| Catalogue entry | `services.json` `monday2friday`, `"ai_services": false`, so it is not listed under AI Services |
| Tests | `tests/test_m2f_*.py`, `tests/test_add_m2f_to_portal.py`, fixtures `tests/m2f_fixtures.py` |

**Data**: `M2F_DATA_DIR`, by default `C:\ClaudeVision\sdi-intelligence-backend\m2f_data`.
- It is git-ignored and never copied by a deploy.
- **It is the live forecast now. Back it up** (a nightly copy of the folder is enough).
- Files:
  - one SQLite store per workspace;
  - `_invoicing.sqlite`, the invoicing rules;
  - `_access.json`, the access code's hash.

**Settings (`.env`)**:
- `M2F_DATA_DIR`, `M2F_WORKSPACES_DIR`, `M2F_ADMINS`;
- `M2F_TRACKER_PATH`, `M2F_BOOTS_ALLOW`, `M2F_BOOTS_ADMINS`;
- `M2F_MONDAY_TOKEN` (not set yet);
- `M2F_ACCESS_DAYS` (default 30);
- `M2F_HELP_AI`, `M2F_HELP_EFFORT`.

**Tests**: `cd sdi-intelligence-backend && python -m pytest tests -q`.
- At `8df50513`: 218 passed, 1 skipped.
- Run the repository-root `tests/` folder separately. Run together, the two folders clash on a
  `config` module.
- The root folder has 14 failures that were already there before this work (pack and member-schedule
  tests).

---

## 5. Monday2Friday: state on 4 Dec 2026

### 5.1 Built and on `main-2026`

| Commit | What |
|---|---|
| `5ba48e3f` | Master mode: projects and forecasts edited on screen, every change logged with who and when |
| `4fad315a`, `ccda9e65`, `07ff064c` | Email templates from a project; Kayleigh's feedback (statuses, team drop-downs, PO status and value, TBC codes, move a month, by-account lists, inline next step, account codes) |
| `ad0a82c1`, `cfffde8e` | monday.com link per project (read-only) |
| `78ad7476` | Invoicing rules per customer for Sage X3 automatic invoicing (SCRUM-377) |
| `cc3cc67f`, `8e08ae5c` | Monday2Friday CRM in the portal menu under the Sage X3 screens (`add_m2f_to_portal.py`) |
| `c2f547c9`, `f664cfab` | Deploys hold the portal page back, and warn in red when `app.py` is copied |
| `8df50513` | **Access code**; Monday2Friday taken off the AI Services list |

### 5.2 Deployed?

- The last deploy carried the invoicing rules (`78ad7476`) and the menu item (`cc3cc67f`); JG
  confirmed the item on screen ("it's on the menu now"). The deployed commit is in
  `C:\ClaudeVision\.sdi-commit` on the server.
- **`8df50513` is not deployed yet.** To deploy it, after the §3 freeze is lifted or as part of
  step 4:
  1. Laptop sync; check `8df50513` prints "fixes in".
  2. `push-to-server.ps1 -Apply`.
  3. On the server:
     `& "C:\Program Files\Python310\python.exe" C:\ClaudeVision\sdi-intelligence-backend\add_m2f_to_portal.py --apply`.
     It should list only "Monday2Friday taken off the AI Services list".
  4. `Restart-Service SDIIntelligence -Force`.

### 5.3 Waiting on people

- **monday.com key**: `M2F_MONDAY_TOKEN` in the server's `.env`, typed by JG. Get it from
  monday.com: avatar, then Developers, then My access tokens. The link shows "not connected" until
  it is set.
- **Kayleigh**:
  - link each Boots project to its monday item;
  - decide what should flow both ways with monday;
  - CPAs;
  - fill in invoicing rules per customer before go-live on 4 Jan.
- **Sage X3 side**: the integration questions in §6.

### 5.4 The access code: what Kayleigh and James need to know

- On the office link nobody signs in, so the access code is what keeps Monday2Friday's confidential
  data private.
- Once a code is set, anyone on the office link who hasn't typed it sees "Monday2Friday is private".
  The API and `/mcp/m2f` answer 403 `ACCESS_CODE_REQUIRED`.
- People signed in with Microsoft, and callers with the service key, are not asked.

**Setting it (JG, once `8df50513` is deployed).**
1. Open Monday2Friday, then **Settings and data**, then **Access code**.
2. Type a code you'll remember (8 or more letters or numbers) in "or type your own", and click
   **Use my code**.
   - Typing your own means you know the code without having to copy it off the screen.
   - **Make a new code** instead generates one like `ABCD-EFGH-JKLM` and shows it **once**.
3. Tell Kayleigh the code (phone or Teams is better than email). **Kayleigh can give it to her
   team.**
4. How the code behaves:
   - Case, spaces and dashes don't matter.
   - Each browser remembers it for 30 days.
   - The **Lock** link, at the bottom of Monday2Friday's menu, forgets it on that browser.

**Where the code is kept.** Only a salted hash is stored, in `m2f_data\_access.json`. The code is
not in git, `.env` or anywhere a session can read. Nobody can look it up later, so JG and Kayleigh
are the record of it.

**Changing it.** Settings, **Make a new code** or **Use my code**. Everyone has to type the new code.

**Lost it with nobody still unlocked?** On the server, delete `m2f_data\_access.json`. Monday2Friday
is open again until a new code is set.

**Known gap.** Because nobody signs in on the office link, anyone who has typed the code is
treated as an admin. `_platform_admin()` in `m2f_routes.py` returns True for anyone not signed in.
So any of Kayleigh's team could change or turn off the code from Settings.
- For now, keep to a team rule: **only James changes the code.**
- The proper fix comes with Microsoft sign-in on the office link, or an admin passcode for Settings.
  Not built yet.

---

## 6. Monday2Friday and Sage X3: the next joins (planned, not built)

Monday2Friday sits beside the Sage X3 screens so that each project and customer can be tied to its
Sage X3 records through three IDs:

| ID | What it is | Today in Monday2Friday | What it unlocks | Question for the Sage X3 side |
|---|---|---|---|---|
| **Project ID** | The Sage X3 project. Migrated orders carry `P00003`; real codes are being agreed with Acuity | "Project code", typed by hand, `TBC` until finance raise it | The project's orders, deliveries and invoices from Live Orders, beside its forecast: forecast against invoiced | Final format, and when real codes exist. Can Live Orders return one project's orders as JSON (read-only) for Monday2Friday to show? |
| **Opportunity ID** | The opportunity before it is an order: the quote or estimate stage | Not held | The pipeline from estimate to order; a link to the estimate in SDI Estimating and Estimate to X3 | Are opportunities kept in Sage X3, and under what ID? Or do we use the SDI Estimating job number? |
| **Finance ID** | The Sage X3 customer (BP) code | The account code (for example `BOT03`) and the invoicing rules' customer code | Invoicing rules joined to the Sage customer; invoiced and outstanding per account | Access codes become Sage BP codes at go-live (`migration.XREF_SAGE_BPC`). Can Monday2Friday read that mapping? Are the invoicing-rules sheet's columns what Acuity needs? |

The invoicing-rules export columns, in `m2f/invoicing.py` `COLUMNS`:
- Customer code, Customer name, Access code, Account, AM;
- Invoice per, Send invoices by, Invoice email(s), Customer portal;
- PO number required, Terms, Terms detail, Invoicing, Notes.

Order numbers also change at go-live (`legacy_numbers.csv` maps Access numbers to Sage numbers).
Any order or project number typed into Monday2Friday before then needs mapping too.

---

## 7. Rules for whoever picks this up

1. **Two repositories, always in sync.** Cloud sessions push `jbgray1874` `main-2026`; the laptop
   merges it into the portal branch and pushes `jbgraysdi2026`. Give JG the sync commands and the
   commit to check, and never ask for a rerun until the laptop prints "fixes in".
2. **Never touch `.env`** on the server or in git. The monday key and any other key are typed by JG
   on the server. Never ask for a key in chat.
3. Since §3 (6 Dec): never patch `app.py` or the portal page on the server, and never run the Sage X3
   installer with `--apply` or `--heal`. Changes go in the committed files on `main-2026`.
4. Monday2Friday's data folder is the live forecast. Never point a test at it, and never copy over
   it.
5. JG doesn't want `.md` files as deliverables for people. This file is the exception, because it was
   asked for. Kayleigh gets HTML guides and emails.
