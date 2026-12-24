# Programme tracker (PM-01, Jira SCRUM-363)

A portal page (**Tracker**, under Daily Sales) with every Sage X3 item in one list: the Jira items, each of Customer
Services' Sage questions (CS-11), and the Import Run 5 fixes (MIG-R5). It's for SDI and Acuity to track and update
together.

## How it's used

1. **Look and filter:**
   - search;
   - group, status, priority and owner filters;
   - tiles for not done, P1, Customer Services questions open, Run 5 fixes, and reports.
2. **Update an item:** click it and change the status, priority, owner, next action, answer or notes.
   - Type your name at the top first.
   - Every change keeps who and when, and its history shows under the item.
3. **Export:** choose who the copy is for (Acuity, or the SDI copy with every item), then:
   - **⬇ Excel**, with four sheets:
     - **Summary:** headline figures, progress by area, report coverage, how to use the copy.
     - **Tracker:** the sheet Marc / Ethan type in. Only the yellow columns are for typing, and Status and Priority
       have drop-down lists. A new item is a row with a blank ID. Its header stays in row 1, so Import reads it.
     - **Reports:** each report from the guides, with its coverage.
     - **Read me:** how to use the copy and what the colours mean.
   - **⬇ Web page (HTML):** a read-only report that opens in any browser, with search and filters.
     - It has the headline figures, progress by area, the reports, and every item by area.
     - It prints on A4 landscape.
   - The finance-only rebate items (REP-22, REP-23) are **left out** of Acuity's copies. They are not done; they're in
     the SDI copy and in Jira.
4. **Import Acuity's copy:** each change is listed (was / now) and ticked. Untick any you don't agree with, then take
   them in.
5. **Changes:** everything typed or imported, newest first. **Download changes** gives the Excel James uses to bring
   Jira up to date.

Nothing here changes Jira, Access or Sage X3.

## How it's built

| Part | What |
|---|---|
| `build_tracker.py` | Builds `tracker_items.json` from a Jira export, the questions workbook, and the Run 5 list. Customer names are taken out of titles. |
| `tracker_items.json` | The item list, in git. It reaches the server with the repo copy (robocopy). |
| `tracker_page.html` | The page (copied into the portal by `add_live_orders_to_portal.py`). |
| `sdi-intelligence-backend/tracker_routes.py` | `/api/tracker`: items, edit, new, export, import, changes (portal key). |
| `sdi-intelligence-backend/tracker_export.py` | The two exports: the Excel workbook and the web page (`/export?audience=acuity\|sdi&format=xlsx\|html`). |
| Server: `TRACKER_RUNS` (`%USERPROFILE%\SDI_X3_runs\tracker`) | `edits.json` (what was typed, newest per item and field) and `changes.jsonl` (every change). |

**Rebuilding the list:** Claude pulls the Sage X3 items from Jira, then runs:

```
python build_tracker.py --jira <jira_all.json> --questions <Sage_Questions.xlsx> --names <private name patterns>
```

Then commit, pull and robocopy. What people typed is kept, because it's stored separately and laid over the new list.

**Sage X3 scope:**
- the SageX3 Migration epic (SCRUM-40);
- INT-X3-01 / 03 / 05 / 06, REP-X3-01 and UAT-01, with their children;
- top-level items with an X3 reference (REP, EST, LO, CS, MIG, SHT, OPP, PM).

## The daily email (10 Dec; a management overview since 24 Dec)

**24 Dec (James):** the email covers all AI and software work, one row per work stream: Sage X3, New server, Estimating,
Creative Design, Technical Design and SDI Apps. **The Tracker page stays Sage X3 only.**

- `software_items.json` holds every Jira ticket that isn't on the Tracker page. `build_software.py` makes it from a Jira
  export of both projects (SCRUM and SDI), with names taken out of the titles by a private list. Only the email reads it.
- A ticket with tickets under it is a heading and isn't counted.
- Acuity's copy (`external`) never includes it. Without the file, the email is the Sage X3 one it was.
- The other streams are as last read from Jira, and the email says when. A daily reading, and a second page for all of
  this, come with the new server (SCRUM-433).

`tracker_digest.py` emails where the Tracker stands every weekday morning: the open, go-live (P1) and in-progress counts,
the go-live countdown, every item added, started or finished since the email before, what people typed on the page,
the open P1 items and Customer Services questions, each workstream's progress, and buttons back to the Tracker and Jira.
It reads exactly what the page shows (`tracker_items.json` with `edits.json` on top) and changes nothing.

| On the server | What it is |
|---|---|
| `C:\ProgramData\SDI\tracker_digest\recipients.txt` | Who gets it: one address per line. Add a line to add a person. Tags after a comma: `finance` (also sees finance-only items), `external` (Acuity: no SDI-only or finance-only items). |
| `C:\ProgramData\SDI\tracker_digest\mail.json` | How it sends (Microsoft 365: SMTP or Microsoft Graph). The password or secret is in a server environment variable it names - never in a file in git. |
| `C:\ProgramData\SDI\tracker_digest\state.json`, `sent.log` | Each item's status at the last send (so the next email can say what moved), and one line per email sent. |
| Scheduled task `SDI Tracker daily email` | Runs `tracker_digest.py send` at 07:30, Monday to Friday, as the account the portal runs under. |

```
python tracker_digest.py preview --out preview.html     build it as a file; nothing sent
python tracker_digest.py send --to name@wearesdi.com   a test to one person (state not saved)
python tracker_digest.py check                          who it goes to, and whether sending is set up
```
