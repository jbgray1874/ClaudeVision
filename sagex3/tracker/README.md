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
3. **Export for Acuity:**
   - It's an Excel copy, and Marc / Ethan type in the yellow columns. New items are rows with a blank ID.
   - The finance-only rebate items (REP-22, REP-23) are **left out** of Acuity's copy. They are not done; they're in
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
