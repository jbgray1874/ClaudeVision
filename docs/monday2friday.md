# SDI Monday2Friday

Account and delivery workspaces inside SDI Intelligence: one platform, a
workspace per team. The full reference is the in-app Architecture page
(`/m2f/architecture`); the user guide and FAQs are at `/m2f/guide`. This note
is the short version for engineers.

## Shape

| Part | File | Role |
| --- | --- | --- |
| Workspace definitions | `sdi-intelligence-backend/m2f/workspaces/*.json`, `M2F_WORKSPACES_DIR` | One JSON per team: connector, screens, access, statuses, open questions, roadmap, FAQs. No code per team. |
| Registry | `m2f/workspaces.py` | Loads and validates definitions (bad files are reported, not loaded), resolves `env:` values, decides access and admin rights. |
| Connectors | `m2f/connectors/` | `excel_tracker` (tracker workbooks) and `mcp` (a tool on any MCP server); more kinds via `register()` and `M2F_CONNECTOR_PLUGINS`. |
| Tracker reader | `m2f/tracker_import.py` | Generic workbook reader driven by a `TrackerProfile`; dates months from FY headers, status from the colour legend, sub-accounts from the totals sheet, reconciles every total. |
| Runtime | `m2f/service.py` | `Platform` holds a `Workspace` per team: views, freezes, weekly review, variations, owners, questions; a SQLite pilot store per workspace. |
| Modules | `m2f/modules.py` | Built-in screens plus drop-in `link` / `embed` modules declared in a definition. |
| Help | `m2f/help.py`, `m2f/help/guide.json`, `m2f/help/faq.json` | One source for the guide page, FAQ search and the Claude assistant (answers from the guide only; questions logged with coverage and feedback). |
| MCP server | `m2f/mcp_server.py` | `POST /mcp/m2f`, read-only tools over the same runtime and access rules. |
| Routes and pages | `m2f_routes.py`, `m2f/web/*.html` | `/m2f`, `/m2f/guide`, `/m2f/architecture`; `/api/m2f/workspaces`, `/api/m2f/w/{id}/...`, `/api/m2f/help/...`. |
| Target schema | `m2f/schema_m2f.sql`, `m2f/db_load.py` | SDILive `m2f` schema and staging loader for moving a team off its tracker. |

The first workspace is `boots-account-team` (Kayleigh).

## Running and testing

```
cd sdi-intelligence-backend
python -m pytest tests/test_m2f_*.py -q
python -m m2f.tracker_import "<tracker.xlsx>" --workspace boots-account-team --out ..\output\m2f
```

Tests build synthetic workbooks, an in-process MCP server and a stand-in Claude
client; no client data is in the repository. `M2F_TRACKER=<path>` also
reconciles a real tracker through the Boots definition.

## Settings

See `config.example.env` (Monday2Friday section): `M2F_DATA_DIR`,
`M2F_WORKSPACES_DIR`, `M2F_ADMINS`, `M2F_CONNECTOR_PLUGINS`, `M2F_HELP_AI`,
`M2F_HELP_EFFORT`, and each workspace's `env:` names (Boots:
`M2F_TRACKER_PATH`, `M2F_BOOTS_ALLOW`, `M2F_BOOTS_ADMINS`).

## Rules the code keeps

- Nothing about any one team is in the code; it belongs in that team's definition.
- Sources are read as they are. Anything ambiguous is kept raw and raised as an
  issue or an open question, never filled in.
- Projects are keyed by source key prefix and name, never by row.
- Changes are recorded under the signed-in name, taken on the server.
- MCP tools are read-only until writes have a confirm-and-journal step.

## Pending for the Boots workspace (owner: Kayleigh)

Answered in the app under Questions for Kayleigh: status names, unlisted
colours, hidden rows, account owners and initials, Chloe's roles, the FY27
budget, values outside totals, Sigma line names, rows outside sub-accounts,
text amounts, and credit limits from Sage X3.
