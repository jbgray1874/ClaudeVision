# ClaudeVision: rules every session follows

**Two GitHub repositories, kept in sync, always.** Cloud sessions push to `jbgray1874/ClaudeVision`
(`main-2026`). The laptop's `C:\ClaudeVision` pulls from `jbgraysdi2026/ClaudeVision` and runs the
portal branch `claude/app-portal-main-2026`, which merges `main-2026`. A session cannot push to
`jbgraysdi2026`, so after pushing engine work it gives JG the sync commands and the commit to check,
exactly as written in `SDI_Intelligence_HANDOFF_STATE_2.md` §0 ("TWO GITHUB REPOSITORIES"), and never
asks for a rerun until the laptop's check prints "fixes in".

**Git holds everything the portal server runs, Sage X3 screens and Monday2Friday included (6 Dec 2026).**
`sdi-intelligence-backend/app.py`, `sdi-intelligence-portal.html` and the Sage X3 route modules and pages beside
them are committed on `main-2026`, and `push-to-server.ps1` is the only way anything reaches the server. Never patch
`app.py` or the portal page on the server, and never run the Sage X3 installer (`add_live_orders_to_portal.py`)
with `--apply` or `--heal` there: it copies `C:\SDI_X3\repo`'s route files over the committed ones. New menu items,
mounts and Sage X3 screen code (the files beside `app.py`) go in the committed files on `main-2026`, by whichever
session owns them; fetch `main-2026` before starting. The Sage X3 migration runbook, scripts, engines and tracker
list stay on `claude/eloquent-babbage-o9etz3`, synced to `C:\SDI_X3\repo`, not the portal folder. `.env` is never committed or copied. `tests/test_git_holds_what_the_server_runs.py`
guards this.
