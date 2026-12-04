"""
Monday2Friday runtime: one Workspace per team, built from its definition.

A Workspace reads its source through a connector (see m2f/connectors) and
re-reads it whenever the connector's fingerprint changes, so a team keeps
working in its own system while the screens stay current. What the source can't
hold lives in the workspace's own pilot store (SQLite): forecast freezes,
movement notes, variations, answers to the open questions, and owners.

Nothing here knows about any one team. Status names, which statuses count as
at risk, the open questions and their evidence, and the roadmap all come from
the workspace definition (m2f/workspaces/*.json).

Projects are identified by source key prefix and name, never by row, because
rows shift whenever someone inserts one.

A workspace runs in one of two modes:
  * source: the screens read the team's source (a spreadsheet import, an MCP
    system) and change when it changes. Nothing about a project is edited here.
  * master: an admin has adopted the data, and Monday2Friday becomes the system of
    record. Projects and their monthly forecast are added and edited on screen,
    every change is logged with who and when, and a spreadsheet import replaces
    the data only when an admin confirms it (after a backup of the store).
"""
from __future__ import annotations

import json
import re
import shutil
import sqlite3
import threading
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from m2f import connectors
from m2f.connectors import ConnectorError
from dataclasses import asdict

from m2f.tracker_import import ImportIssue, TrackerImport, norm, summarise
from m2f.workspaces import Registry, WorkspaceDef, load_registry

ZERO = Decimal("0")
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
UNCLASSIFIED = "Unclassified"

PILOT_SCHEMA = """
CREATE TABLE IF NOT EXISTS freeze (
    id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT NOT NULL,
    frozen_at TEXT NOT NULL, frozen_by TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS freeze_line (
    freeze_id INTEGER NOT NULL REFERENCES freeze(id), pid TEXT NOT NULL, project TEXT NOT NULL,
    account TEXT NOT NULL, period TEXT NOT NULL, amount TEXT NOT NULL, status TEXT,
    PRIMARY KEY (freeze_id, pid, period));
CREATE TABLE IF NOT EXISTS movement_note (
    freeze_id INTEGER NOT NULL, pid TEXT NOT NULL, reason TEXT, next_action TEXT, owner TEXT,
    updated_at TEXT NOT NULL, updated_by TEXT, PRIMARY KEY (freeze_id, pid));
CREATE TABLE IF NOT EXISTS variation (
    id INTEGER PRIMARY KEY AUTOINCREMENT, pid TEXT, project TEXT, account TEXT, title TEXT NOT NULL,
    sell_value TEXT, margin_pct TEXT, cpa_impact TEXT, approval_status TEXT NOT NULL DEFAULT 'To price',
    po_ref TEXT, owner TEXT, next_action TEXT, due_date TEXT,
    created_at TEXT NOT NULL, created_by TEXT, updated_at TEXT NOT NULL, updated_by TEXT);
CREATE TABLE IF NOT EXISTS decision (
    question_id TEXT PRIMARY KEY, choice TEXT, answer TEXT, decided_by TEXT, decided_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS assignment (
    kind TEXT NOT NULL, subject TEXT NOT NULL, person TEXT NOT NULL,
    updated_at TEXT NOT NULL, updated_by TEXT, PRIMARY KEY (kind, subject));
CREATE TABLE IF NOT EXISTS master_meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS master_project (
    pid TEXT PRIMARY KEY, data TEXT NOT NULL, created_at TEXT NOT NULL, created_by TEXT,
    updated_at TEXT NOT NULL, updated_by TEXT);
CREATE TABLE IF NOT EXISTS master_line (
    id INTEGER PRIMARY KEY AUTOINCREMENT, pid TEXT NOT NULL, period TEXT, amount TEXT, status TEXT,
    cell TEXT, raw TEXT, fill TEXT);
CREATE INDEX IF NOT EXISTS master_line_pid ON master_line (pid, period);
CREATE TABLE IF NOT EXISTS email_template (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, to_field TEXT, subject TEXT NOT NULL, body TEXT NOT NULL,
    retired INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL, updated_by TEXT);
CREATE TABLE IF NOT EXISTS email_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, by TEXT, pid TEXT, project TEXT,
    template TEXT, to_addr TEXT, subject TEXT);
CREATE TABLE IF NOT EXISTS project_link (
    pid TEXT NOT NULL, system TEXT NOT NULL, ref TEXT NOT NULL, board_id TEXT, label TEXT,
    linked_at TEXT NOT NULL, linked_by TEXT, PRIMARY KEY (pid, system));
CREATE TABLE IF NOT EXISTS change_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, by TEXT, pid TEXT, project TEXT,
    field TEXT NOT NULL, old TEXT, new TEXT);
"""
VARIATION_STATUSES = ("To price", "Awaiting PO", "Decision needed", "Approved", "Rejected")
VARIATION_FIELDS = ("pid", "title", "sell_value", "margin_pct", "cpa_impact", "approval_status",
                    "po_ref", "owner", "next_action", "due_date")
ASSIGNMENT_KINDS = ("account_am", "project_am", "alias", "deputy", "account_code")
# Project fields people edit on screen once Monday2Friday is the master: API name -> stored key.
PROJECT_FIELDS = {
    "name": "name", "account": "account", "segment": "segment", "pm": "pm_raw", "am": "am_raw",
    "stage": "stage", "next_step": "next_step", "contact": "contact", "po_ref": "po_ref",
    "sales_order": "sales_order", "project_code": "project_code", "sell_value": "sell_value",
    "am_todo": "am_todo", "client_todo": "client_todo", "notes": "notes", "hidden": "hidden",
    "po_status": "po_status", "po_value": "po_value",
}
FIELD_LABELS = {
    "name": "Name", "account": "Account", "segment": "Segment", "pm_raw": "PM", "am_raw": "AM",
    "stage": "Stage", "next_step": "Next step", "contact": "Contact", "po_ref": "PO",
    "sales_order": "Sales order", "project_code": "Project code", "sell_value": "Sell value",
    "am_todo": "To do", "client_todo": "Client to do", "notes": "Notes", "hidden": "Hidden from lists",
    "po_status": "PO status", "po_value": "PO value",
}
PO_STATUSES = ("Waiting", "Received")
MONEY_KEYS = ("sell_value", "po_value")
_PERIOD = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class NotMaster(Exception):
    """Editing needs the workspace to be the master (see Workspace.adopt)."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def month_label(period: str) -> str:
    y, m = period.split("-")
    return f"{MONTH_NAMES[int(m) - 1]} {y}"


def add_months(period: str, n: int) -> str:
    y, m = (int(x) for x in period.split("-"))
    total = y * 12 + (m - 1) + n
    return f"{total // 12}-{total % 12 + 1:02d}"


def money(d: Decimal) -> str:
    return str(d.quantize(Decimal("0.01")))


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", norm(text)).strip("-")[:80] or "unnamed"


class PilotStore:
    """SQLite file holding what the tracker can't: freezes, notes, variations, answers, owners."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(PILOT_SCHEMA)

    def query(self, sql, params=()):
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, params).fetchall()]

    def write(self, sql, params=(), many=False):
        with self._lock, self._db:
            cur = self._db.executemany(sql, params) if many else self._db.execute(sql, params)
            return cur.lastrowid

    def transaction(self, steps) -> None:
        """Run several (sql, params, many) writes as one: all of them land or none do."""
        with self._lock, self._db:
            for sql, params, many in steps:
                (self._db.executemany if many else self._db.execute)(sql, params)

    def backup(self, folder: Path, tag: str) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{self.path.stem}-{datetime.now():%Y%m%d-%H%M%S}-{tag}.sqlite"
        with self._lock:
            dest = sqlite3.connect(target)
            try:
                self._db.backup(dest)
            finally:
                dest.close()
        return target

    def meta(self) -> dict:
        return {r["key"]: r["value"] for r in self.query("SELECT key, value FROM master_meta")}


class Workspace:
    def __init__(self, definition: WorkspaceDef, data_root: str | Path):
        self.definition = definition
        self.data_dir = Path(data_root) / definition.id
        self.connector = connectors.create(definition.connector, self.data_dir)
        self.store = PilotStore(self.data_dir / "m2f_pilot.sqlite")
        self._lock = threading.Lock()
        self._fingerprint = None
        self.result: TrackerImport | None = None
        self.loaded_at: str | None = None
        self.error: str | None = None
        self.projects: dict[str, dict] = {}
        self.lines: list[dict] = []
        self.issue_count: Counter = Counter()
        self._monday = None

    # ── Loading the source ──────────────────────────────────────────────────
    def is_master(self) -> bool:
        return "adopted_at" in self.store.meta()

    def refresh(self, force: bool = False) -> None:
        if self.is_master():
            if force or self.result is None:
                with self._lock:
                    self._load_master()
            return
        try:
            fingerprint = self.connector.fingerprint()
        except ConnectorError as exc:
            self.error = str(exc)
            return
        with self._lock:
            if not force and self.result is not None and fingerprint == self._fingerprint:
                return
            try:
                result = self.connector.load()
            except ConnectorError as exc:
                self.error = str(exc)
                return
            self._index(result)
            self.result, self._fingerprint, self.loaded_at, self.error = result, fingerprint, now(), None

    def save_upload(self, data: bytes, replace: bool = False, by: str | None = None) -> None:
        """Import a spreadsheet. Once Monday2Friday is the master, an import replaces the
        data only when replace is set, and the store is backed up first."""
        master = self.is_master()
        if master and not replace:
            raise NotMaster("Monday2Friday is the master for this workspace, so an import would replace "
                            "what people have entered here. Tick 'Replace' to do it anyway; the current "
                            "data is backed up first.")
        try:
            self.connector.save_upload(data)
        except ConnectorError as exc:
            raise ValueError(str(exc)) from exc
        if not master:
            self.refresh(force=True)
            return
        try:
            result = self.connector.load()
        except ConnectorError as exc:
            raise ValueError(str(exc)) from exc
        self.store.backup(self.data_dir / "backups", "before-replace")
        with self._lock:
            self._index(result)
            self.result = result
            self._write_master(by, "Replaced from an imported spreadsheet", self.connector.describe())

    # ── Monday2Friday as the master ─────────────────────────────────────────
    def adopt(self, by: str | None) -> dict:
        """Make the data on screen the system of record. Project ids don't change, so freezes,
        notes, variations and owners carry straight over."""
        if self.is_master():
            raise ValueError("Monday2Friday is already the master for this workspace.")
        self.refresh()
        if self.result is None:
            raise ValueError(self.error or "Import a spreadsheet first, then make Monday2Friday the master.")
        self.store.backup(self.data_dir / "backups", "before-adopt")
        with self._lock:
            self._write_master(by, "Monday2Friday became the master", self.connector.describe())
        return self.master_info()

    def _write_master(self, by: str | None, what: str, src: dict) -> None:
        r, at = self.result, now()
        snapshot = {"source": r.source, "accounts": r.accounts, "brands": r.brands, "people": r.people,
                    "reconciliation": r.reconciliation, "issues": [asdict(i) for i in r.issues],
                    "skipped_tabs": r.skipped_tabs}
        meta = {"adopted_at": at, "adopted_by": by, "adopted_from": src.get("source"),
                "adopted_source_modified": src.get("source_modified"),
                "snapshot": json.dumps(snapshot, default=str)}
        self.store.transaction([
            ("DELETE FROM master_project", (), False),
            ("DELETE FROM master_line", (), False),
            ("INSERT INTO master_project (pid, data, created_at, created_by, updated_at, updated_by) "
             "VALUES (?, ?, ?, ?, ?, ?)",
             [(pid, json.dumps({k: v for k, v in p.items() if k != "pid"}, default=str), at, by, at, by)
              for pid, p in self.projects.items()], True),
            ("INSERT INTO master_line (pid, period, amount, status, cell, raw, fill) VALUES (?, ?, ?, ?, ?, ?, ?)",
             [(l["pid"], l["period"], str(l["amount"]) if l["amount"] is not None else None, l["status"],
               l["cell"], l["raw"], l["fill"]) for l in self.lines], True),
            ("INSERT INTO master_meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
             [(k, v) for k, v in meta.items()], True),
            ("INSERT INTO change_log (at, by, pid, project, field, old, new) VALUES (?, ?, NULL, NULL, ?, NULL, ?)",
             (at, by, "workspace", f"{what}: {len(self.projects)} projects, {len(self.lines)} forecast cells "
                                   f"from {src.get('source') or 'the source'}"), False),
        ])
        self._load_master()

    def _load_master(self) -> None:
        meta = self.store.meta()
        snap = json.loads(meta.get("snapshot") or "{}")
        result = TrackerImport(source=snap.get("source") or "Monday2Friday",
                               accounts=snap.get("accounts") or [], brands=snap.get("brands") or [],
                               people=snap.get("people") or [], reconciliation=snap.get("reconciliation") or [],
                               issues=[ImportIssue(**i) for i in snap.get("issues") or []],
                               skipped_tabs=snap.get("skipped_tabs") or {})
        projects = {}
        for row in self.store.query("SELECT * FROM master_project"):
            p = json.loads(row["data"])
            p.update(pid=row["pid"], created_at=row["created_at"], created_by=row["created_by"],
                     updated_at=row["updated_at"], updated_by=row["updated_by"])
            p.setdefault("fields", {})
            p.setdefault("extra", {})
            projects[row["pid"]] = p
        self.projects = projects
        self.lines = [{"id": l["id"], "pid": l["pid"], "period": l["period"], "cell": l["cell"], "status": l["status"],
                       "amount": Decimal(l["amount"]) if l["amount"] is not None else None, "raw": l["raw"],
                       "fill": l["fill"] or "none"}
                      for l in self.store.query("SELECT * FROM master_line ORDER BY id") if l["pid"] in projects]
        by_key = {(p.get("tab"), p.get("key")): pid for pid, p in projects.items()}
        self.issue_count = Counter(by_key.get((i.tab.strip(), i.review_key)) for i in result.issues if i.review_key)
        self.result, self.loaded_at, self.error, self._fingerprint = result, now(), None, "master"

    def master_info(self) -> dict | None:
        meta = self.store.meta()
        if "adopted_at" not in meta:
            return None
        changes = self.store.query("SELECT COUNT(*) AS n, MAX(at) AS last FROM change_log WHERE pid IS NOT NULL")[0]
        return {"adopted_at": meta["adopted_at"], "adopted_by": meta.get("adopted_by"),
                "adopted_from": meta.get("adopted_from"), "changes": changes["n"], "last_change": changes["last"]}

    def _require_master(self) -> None:
        if not self.is_master():
            raise NotMaster("This workspace still reads its spreadsheet. An admin makes Monday2Friday the master "
                            "in Settings and data, and then projects and forecasts are edited here.")
        self.refresh()

    def _log(self, steps: list, at: str, by, pid, project, field, old, new) -> None:
        steps.append(("INSERT INTO change_log (at, by, pid, project, field, old, new) VALUES (?, ?, ?, ?, ?, ?, ?)",
                      (at, by, pid, project, field, old, new), False))

    def _clean_project(self, data: dict) -> dict:
        out = {}
        for api_name, key in PROJECT_FIELDS.items():
            if api_name not in data:
                continue
            v = data[api_name]
            if key == "hidden":
                out[key] = bool(v)
            elif key in MONEY_KEYS:
                out[key] = str(parse_amount(v)) if v not in (None, "") else None
            elif key == "po_status":
                v = str(v or "").strip().title() or None
                if v and v not in PO_STATUSES:
                    raise ValueError(f"PO status must be one of {', '.join(PO_STATUSES)}.")
                out[key] = v
            else:
                v = str(v).strip() if v is not None else ""
                out[key] = v or None
        if "name" in out and not out["name"]:
            raise ValueError("A project needs a name.")
        if "account" in out and not out["account"]:
            raise ValueError("A project needs an account.")
        return out

    def _parent_of(self, account: str) -> str | None:
        return next((a["parent"] for a in self.result.accounts if a["name"] == account), None)

    def _remember_account(self, account: str, steps: list) -> None:
        if any(a["name"] == account for a in self.result.accounts):
            return
        snap = json.loads(self.store.meta().get("snapshot") or "{}")
        snap.setdefault("accounts", []).append({"name": account, "parent": None})
        steps.append(("UPDATE master_meta SET value = ? WHERE key = 'snapshot'", (json.dumps(snap, default=str),), False))

    def create_project(self, data: dict, by: str | None) -> dict:
        self._require_master()
        clean = self._clean_project(data)
        if not clean.get("name") or not clean.get("account"):
            raise ValueError("A new project needs a name and an account.")
        base = f"M2F:{slug(clean['name'])}"
        pid, n = base, 1
        while pid in self.projects:
            n += 1
            pid = f"{base}~{n}"
        at = now()
        project = {"key": pid, "tab": "Monday2Friday", "row": None, "hidden": False,
                   "segment": clean.get("segment") or clean["account"], "parent": self._parent_of(clean["account"]),
                   "fields": {}, "extra": {}, **{k: None for k in PROJECT_FIELDS.values() if k != "hidden"}}
        project.update({k: v for k, v in clean.items() if v is not None})
        project["segment"] = project.get("segment") or clean["account"]
        with self._lock:
            steps = [("INSERT INTO master_project (pid, data, created_at, created_by, updated_at, updated_by) "
                      "VALUES (?, ?, ?, ?, ?, ?)", (pid, json.dumps(project, default=str), at, by, at, by), False)]
            self._remember_account(clean["account"], steps)
            self._log(steps, at, by, pid, clean["name"], "created", None, f"Added in {clean['account']}")
            self.store.transaction(steps)
            self._load_master()
        return self.project_detail(pid)

    def update_project(self, pid: str, data: dict, by: str | None) -> dict:
        self._require_master()
        if pid not in self.projects:
            raise KeyError(pid)
        clean = self._clean_project(data)
        at = now()
        with self._lock:
            current = self.projects[pid]
            stored = {k: v for k, v in current.items()
                      if k not in ("pid", "created_at", "created_by", "updated_at", "updated_by")}
            steps = []
            for key, value in clean.items():
                old = current.get(key)
                if _same(key, old, value):
                    continue
                stored[key] = value
                self._log(steps, at, by, pid, clean.get("name") or current["name"], FIELD_LABELS[key],
                          _show(old), _show(value))
            if not steps:
                return self.project_detail(pid)
            if "account" in clean:
                stored["parent"] = self._parent_of(clean["account"])
                self._remember_account(clean["account"], steps)
            steps.insert(0, ("UPDATE master_project SET data = ?, updated_at = ?, updated_by = ? WHERE pid = ?",
                             (json.dumps(stored, default=str), at, by, pid), False))
            self.store.transaction(steps)
            self._load_master()
        return self.project_detail(pid)

    def set_forecast(self, pid: str, period: str, amount, status: str | None, by: str | None) -> dict:
        """One project's forecast for one month: the amount and its status. An empty amount removes it."""
        self._require_master()
        if pid not in self.projects:
            raise KeyError(pid)
        if not _PERIOD.match(period or ""):
            raise ValueError("The month must look like 2026-04.")
        value = parse_amount(amount) if amount not in (None, "") else None
        status = (status or "").strip() or None
        allowed = [s for s in self.status_order() if s != UNCLASSIFIED]
        if status and status not in allowed:
            raise ValueError(f"Status must be one of {', '.join(allowed)}.")
        at = now()
        with self._lock:
            old_lines = [l for l in self.lines if l["pid"] == pid and l["period"] == period]
            old_amt = sum((l["amount"] for l in old_lines if l["amount"] is not None), ZERO)
            old_status = next((l["status"] for l in old_lines if l["amount"] is not None), None)
            names = self.status_labels()
            shown = lambda st: names.get(st or UNCLASSIFIED, st or UNCLASSIFIED)
            old = f"£{old_amt:,.2f} {shown(old_status)}" if old_lines else None
            new = f"£{value:,.2f} {shown(status)}" if value is not None else None
            if old == new and len(old_lines) <= 1:
                return self.project_detail(pid)
            steps = [("DELETE FROM master_line WHERE pid = ? AND period = ?", (pid, period), False)]
            if value is not None:
                steps.append(("INSERT INTO master_line (pid, period, amount, status, cell, raw, fill) "
                              "VALUES (?, ?, ?, ?, 'Monday2Friday', ?, 'none')",
                              (pid, period, str(value), status, str(value)), False))
            steps.append(("UPDATE master_project SET updated_at = ?, updated_by = ? WHERE pid = ?", (at, by, pid), False))
            self._log(steps, at, by, pid, self.projects[pid]["name"], f"Forecast {month_label(period)}",
                      old, new or "removed")
            self.store.transaction(steps)
            self._load_master()
        return self.project_detail(pid)

    def move_forecast(self, pid: str, period: str, to: str, by: str | None, merge: bool = False) -> dict:
        """Move a month's forecast to another month, keeping its status (a job that slips).
        If the new month already has a forecast, the two are added together only when merge is set."""
        self._require_master()
        if pid not in self.projects:
            raise KeyError(pid)
        for x in (period, to):
            if not _PERIOD.match(x or ""):
                raise ValueError("The month must look like 2026-04.")
        if period == to:
            raise ValueError("Choose a different month to move it to.")
        at = now()
        with self._lock:
            src = [l for l in self.lines if l["pid"] == pid and l["period"] == period and l["amount"] is not None]
            if not src:
                raise ValueError(f"There is no forecast in {month_label(period)} to move.")
            dst = [l for l in self.lines if l["pid"] == pid and l["period"] == to and l["amount"] is not None]
            if dst and not merge:
                raise ValueError(f"{month_label(to)} already has a forecast. Move it anyway to add the two together.")
            moved = sum((l["amount"] for l in src), ZERO)
            status = src[0]["status"]
            total = moved + sum((l["amount"] for l in dst), ZERO)
            steps = [("DELETE FROM master_line WHERE pid = ? AND period IN (?, ?)", (pid, period, to), False),
                     ("INSERT INTO master_line (pid, period, amount, status, cell, raw, fill) "
                      "VALUES (?, ?, ?, ?, 'Monday2Friday', ?, 'none')", (pid, to, str(total), status, str(total)), False),
                     ("UPDATE master_project SET updated_at = ?, updated_by = ? WHERE pid = ?", (at, by, pid), False)]
            shown = self.status_labels().get(status or UNCLASSIFIED, status or UNCLASSIFIED)
            self._log(steps, at, by, pid, self.projects[pid]["name"], "Forecast moved",
                      f"£{moved:,.2f} {shown} in {month_label(period)}",
                      f"{month_label(to)}" + (f" (now £{total:,.2f})" if dst else ""))
            self.store.transaction(steps)
            self._load_master()
        return self.project_detail(pid)

    # ── Accounts and the team ───────────────────────────────────────────────
    def account_order(self) -> list[str]:
        """Group divisions first, in the order the workspace lists them, then every other account A-Z."""
        groups = getattr(getattr(self.connector, "profile", None), "groups", {}) or {}
        first = [kid for kids in groups.values() for kid in kids]
        names = {a["name"] for a in self.result.accounts} | {p["account"] for p in self.projects.values()}
        rest = (n for n in names if n not in first and n not in groups)      # a group isn't an account of its own
        return [n for n in first if n in names] + sorted(rest, key=str.lower)

    def add_account(self, name: str, parent: str | None, code: str | None, by: str | None) -> dict:
        self._require_master()
        name = (name or "").strip()
        if not name:
            raise ValueError("An account needs a name.")
        if any(a["name"].lower() == name.lower() for a in self.result.accounts):
            raise ValueError(f"There is already an account called {name}.")
        parent = (parent or "").strip() or None
        with self._lock:
            snap = json.loads(self.store.meta().get("snapshot") or "{}")
            snap.setdefault("accounts", []).append({"name": name, "parent": parent})
            steps = [("UPDATE master_meta SET value = ? WHERE key = 'snapshot'", (json.dumps(snap, default=str),), False)]
            self._log(steps, now(), by, None, None, "account added", None, name + (f" (in {parent})" if parent else ""))
            self.store.transaction(steps)
            self._load_master()
        if code:
            self.set_assignment("account_code", name, code, by)
        return self.accounts()

    def team(self) -> list[dict]:
        return [dict(t) for t in self.definition.team]

    def team_names(self, *roles: str) -> list[str]:
        return [t["name"] for t in self.definition.team if not roles or t["role"] in roles]

    # ── Emails from a project ───────────────────────────────────────────────
    def email_templates(self, include_retired: bool = False) -> list[dict]:
        """The workspace's templates: its definition's (or the defaults), with any edits made in Settings."""
        base = {t["id"]: {"id": t["id"], "name": t["name"], "to": t.get("to", "contact"), "subject": t["subject"],
                          "body": t["body"], "edited": False, "retired": False}
                for t in (self.definition.email_templates or DEFAULT_TEMPLATES)}
        for row in self.store.query("SELECT * FROM email_template"):
            base[row["id"]] = {"id": row["id"], "name": row["name"], "to": row["to_field"] or "",
                               "subject": row["subject"], "body": row["body"], "edited": True,
                               "retired": bool(row["retired"]), "updated_at": row["updated_at"],
                               "updated_by": row["updated_by"]}
        return [t for t in base.values() if include_retired or not t["retired"]]

    def save_template(self, data: dict, by: str | None) -> dict:
        name, subject, body = (str(data.get(k) or "").strip() for k in ("name", "subject", "body"))
        if not (name and subject and body):
            raise ValueError("A template needs a name, a subject and a body.")
        tid = str(data.get("id") or "").strip() or slug(name)
        self.store.write("INSERT INTO email_template (id, name, to_field, subject, body, retired, updated_at, updated_by) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET name = excluded.name, "
                         "to_field = excluded.to_field, subject = excluded.subject, body = excluded.body, "
                         "retired = excluded.retired, updated_at = excluded.updated_at, updated_by = excluded.updated_by",
                         (tid, name, str(data.get("to") or "").strip(), subject, body,
                          1 if data.get("retired") else 0, now(), by))
        return next(t for t in self.email_templates(include_retired=True) if t["id"] == tid)

    def email_fields(self, pid: str, me: str | None, asof: str | None = None) -> dict:
        """Everything a template can use, for one project. Blank values show as [what's missing]."""
        p = self.projects[pid]
        a = self.assignments()
        per = self.periods(asof)
        labels = self.status_labels()
        by_month = defaultdict(lambda: [ZERO, None])
        for l in self.lines:
            if l["pid"] == pid and l["period"] and l["amount"] is not None:
                by_month[l["period"]][0] += l["amount"]
                by_month[l["period"]][1] = by_month[l["period"]][1] or l["status"]
        months = sorted(by_month)
        total = sum((v[0] for v in by_month.values()), ZERO)
        contact = str(p.get("contact") or "")
        emails = _EMAIL.findall(contact)
        contact_name = _EMAIL.sub("", contact).strip(" ,;<>()-") or None
        po_value = project_money(p, "po_value")
        f = p.get("fields") or {}

        def month_amount(period):
            v = by_month.get(period)
            return f"£{v[0]:,.2f}" if v else None
        values = {
            "project": p["name"], "account": p["account"], "group": p.get("parent"),
            "account_code": a["account_code"].get(p["account"]),
            "contact": contact_name, "contact_first": contact_name.split()[0] if contact_name else None,
            "contact_email": ", ".join(emails) or None,
            "pm": ", ".join(self.pms_of(p, a["alias"])) or None, "am": self.am_of(p, a),
            "stage": p.get("stage"), "next_step": p.get("next_step"), "client_todo": p.get("client_todo"),
            "po_ref": p.get("po_ref"), "po_status": p.get("po_status"),
            "po_value": f"£{po_value:,.2f}" if po_value is not None else None,
            "sell_value": f"£{project_money(p, 'sell_value'):,.2f}" if project_money(p, "sell_value") is not None else None,
            "project_code": p.get("project_code"), "sales_order": p.get("sales_order"),
            "delivery_date": f.get("delivery_date"),
            "this_month": per["this_label"], "next_month": per["next_label"],
            "forecast_this_month": month_amount(per["this"]), "forecast_next_month": month_amount(per["next"]),
            "forecast_total": f"£{total:,.2f}",
            "forecast_months": "\n".join(f"  {month_label(m)}: £{by_month[m][0]:,.2f} "
                                         f"({labels.get(by_month[m][1] or UNCLASSIFIED, by_month[m][1] or UNCLASSIFIED)})"
                                         for m in months) or None,
            "po_balance": f"£{po_value - total:,.2f}" if po_value is not None else None,
            "me": me, "today": f"{date.today():%d %B %Y}",
        }
        return {k: (None if v in (None, "") else str(v)) for k, v in values.items()}

    def render_email(self, pid: str, template_id: str, me: str | None, asof: str | None = None) -> dict:
        if pid not in self.projects:
            raise KeyError(pid)
        t = next((t for t in self.email_templates() if t["id"] == template_id), None)
        if t is None:
            raise LookupError(template_id)
        values = self.email_fields(pid, me, asof)
        missing = []

        def fill(text):
            def one(m):
                key = m.group(1)
                if key not in values:
                    return m.group(0)
                if values[key] is None:
                    missing.append(key)
                    return f"[{FIELD_HINTS.get(key, key.replace('_', ' '))}]"
                return values[key]
            return re.sub(r"\{(\w+)\}", one, text)
        subject, body = fill(t["subject"]), fill(t["body"])
        to = values.get("contact_email") if t["to"] == "contact" else (t["to"] if "@" in (t["to"] or "") else None)
        return {"template": t["id"], "name": t["name"], "to": to or "", "subject": subject, "body": body,
                "missing": sorted(set(missing)), "fields": values}

    def log_email(self, pid: str, data: dict, by: str | None) -> dict:
        if pid not in self.projects:
            raise KeyError(pid)
        at = now()
        name = str(data.get("template") or "")[:80]
        self.store.write("INSERT INTO email_log (at, by, pid, project, template, to_addr, subject) VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (at, by, pid, self.projects[pid]["name"], name,
                          str(data.get("to") or "")[:500], str(data.get("subject") or "")[:300]))
        return {"emails": self.emails(pid)}

    def emails(self, pid: str) -> list[dict]:
        return self.store.query("SELECT * FROM email_log WHERE pid = ? ORDER BY id DESC LIMIT 50", (pid,))

    # ── monday.com, linked to projects (read-only) ──────────────────────────
    def monday(self):
        """The workspace's monday.com link, or None when the definition doesn't turn it on."""
        spec = (self.definition.links or {}).get("monday")
        if not spec:
            return None
        if self._monday is None:
            from m2f.links.monday import MondayLink
            self._monday = MondayLink(spec)
        return self._monday

    def links_of(self, pid: str) -> dict:
        return {r["system"]: r for r in self.store.query("SELECT * FROM project_link WHERE pid = ?", (pid,))}

    def monday_for(self, pid: str) -> dict:
        """What the project panel shows: the linked item, or names on monday that look like this project."""
        from m2f.links.monday import MondayError
        if pid not in self.projects:
            raise KeyError(pid)
        link = self.monday()
        if link is None:
            return {"enabled": False}
        out = {"enabled": True, "configured": link.configured(), "link": self.links_of(pid).get("monday")}
        if not out["configured"]:
            out["error"] = f"monday.com isn't connected yet: an admin sets {link.token_env} on the server."
            return out
        try:
            if out["link"]:
                out["item"] = link.item(out["link"]["ref"])
            else:
                out["suggestions"] = link.search(self.projects[pid]["name"], limit=6)
        except MondayError as exc:
            out["error"] = str(exc)
        return out

    def monday_search(self, text: str) -> list[dict]:
        link = self.monday()
        if link is None:
            raise LookupError("monday")
        return link.search(text, limit=12)

    def link_monday(self, pid: str, item_id: str, by: str | None) -> dict:
        """Link a project to a monday item. The item is looked up first, so only a real item is linked."""
        if pid not in self.projects:
            raise KeyError(pid)
        link = self.monday()
        if link is None:
            raise LookupError("monday")
        item = link.item(str(item_id).strip(), max_age=0)
        at = now()
        steps = [("INSERT INTO project_link (pid, system, ref, board_id, label, linked_at, linked_by) VALUES (?, 'monday', ?, ?, ?, ?, ?) "
                  "ON CONFLICT(pid, system) DO UPDATE SET ref = excluded.ref, board_id = excluded.board_id, label = excluded.label, "
                  "linked_at = excluded.linked_at, linked_by = excluded.linked_by",
                  (pid, item["id"], item["board_id"], f"{item['board']}: {item['name']}", at, by), False)]
        self._log(steps, at, by, pid, self.projects[pid]["name"], "Linked to monday.com", None, f"{item['board']}: {item['name']}")
        self.store.transaction(steps)
        return self.monday_for(pid)

    def unlink_monday(self, pid: str, by: str | None) -> dict:
        if pid not in self.projects:
            raise KeyError(pid)
        old = self.links_of(pid).get("monday")
        if old:
            steps = [("DELETE FROM project_link WHERE pid = ? AND system = 'monday'", (pid,), False)]
            self._log(steps, now(), by, pid, self.projects[pid]["name"], "Unlinked from monday.com", old["label"], None)
            self.store.transaction(steps)
        return self.monday_for(pid)

    def history(self, pid: str | None = None, limit: int = 200) -> list[dict]:
        if pid:
            return self.store.query("SELECT * FROM change_log WHERE pid = ? ORDER BY id DESC LIMIT ?", (pid, limit))
        return self.store.query("SELECT * FROM change_log ORDER BY id DESC LIMIT ?", (limit,))

    def source_label(self) -> str | None:
        return "Monday2Friday" if self.is_master() else self.connector.describe().get("source")

    def _index(self, result: TrackerImport) -> None:
        parents = {a["name"]: a["parent"] for a in result.accounts}
        seen: Counter = Counter()
        by_key, projects = {}, {}
        for p in result.projects:
            base = f"{p.review_key.split('-')[0]}:{slug(p.name)}"
            seen[base] += 1
            pid = base if seen[base] == 1 else f"{base}~{seen[base]}"
            by_key[(p.tab, p.review_key)] = pid
            f = p.fields
            projects[pid] = {
                "pid": pid, "key": p.review_key, "tab": p.tab.strip(), "row": p.row, "hidden": p.hidden,
                "segment": p.segment, "account": p.account, "parent": parents.get(p.account),
                "name": p.name, "pm_raw": f.get("pm"), "am_raw": f.get("am"),
                "stage": f.get("stage_text"), "next_step": f.get("next_step"), "contact": f.get("contact"),
                "po_ref": f.get("po_ref"), "sales_order": f.get("sales_order"),
                "project_code": f.get("project_code"), "sell_value": f.get("sell_value"),
                "am_todo": f.get("am_todo"), "client_todo": f.get("client_todo"), "po_value": f.get("po_value"),
                "fields": f, "extra": p.extra,
            }
        self.projects = projects
        self.lines = [{
            "pid": by_key[(x.tab, x.review_key)], "period": x.period, "cell": x.cell, "status": x.status,
            "amount": Decimal(x.amount) if x.amount is not None else None, "raw": x.raw, "fill": x.fill,
        } for x in result.forecast_lines]
        self.issue_count = Counter(by_key.get((i.tab, i.review_key)) for i in result.issues if i.review_key)

    def ready(self) -> bool:
        self.refresh()
        return self.result is not None

    # ── People and ownership ────────────────────────────────────────────────
    def assignments(self) -> dict[str, dict[str, str]]:
        out = {k: {} for k in ASSIGNMENT_KINDS}
        for row in self.store.query("SELECT kind, subject, person FROM assignment"):
            out.setdefault(row["kind"], {})[row["subject"]] = row["person"]
        return out

    def set_assignment(self, kind: str, subject: str, person: str | None, by: str | None) -> None:
        if kind not in ASSIGNMENT_KINDS:
            raise ValueError(f"kind must be one of {', '.join(ASSIGNMENT_KINDS)}")
        if person:
            self.store.write("INSERT INTO assignment (kind, subject, person, updated_at, updated_by) "
                             "VALUES (?, ?, ?, ?, ?) ON CONFLICT(kind, subject) DO UPDATE SET "
                             "person = excluded.person, updated_at = excluded.updated_at, "
                             "updated_by = excluded.updated_by", (kind, subject, person.strip(), now(), by))
        else:
            self.store.write("DELETE FROM assignment WHERE kind = ? AND subject = ?", (kind, subject))

    def _person(self, raw: str, aliases: dict) -> str:
        return aliases.get(norm(raw), raw.strip().title() if raw.strip().islower() else raw.strip())

    def pms_of(self, project: dict, aliases: dict) -> list[str]:
        raw = project.get("pm_raw")
        if not raw:
            return []
        names = [n for n in re.split(r"\s*(?:/|&|,|\band\b)\s*", str(raw)) if n.strip()]
        return [self._person(n, aliases) for n in names if norm(n) not in {"tbc", "na", "n/a"}]

    def am_of(self, project: dict, a: dict) -> str | None:
        """The AM named on the project wins; the account's owner (or its group's) fills in where none is."""
        if project["pid"] in a["project_am"]:
            return a["project_am"][project["pid"]]
        raw = project.get("am_raw")
        if raw and norm(str(raw)) not in {"tbc", "na", "n/a"}:
            return self._person(str(raw), a["alias"])
        for account in (project["account"], project.get("parent")):
            if account and account in a["account_am"]:
                return a["account_am"][account]
        return None

    def project_rows(self, include_hidden: bool = True) -> list[dict]:
        a = self.assignments()
        linked = {r["pid"] for r in self.store.query("SELECT pid FROM project_link WHERE system = 'monday'")}
        totals = defaultdict(Decimal)
        for line in self.lines:
            if line["amount"] is not None:
                totals[line["pid"]] += line["amount"]
        rows = []
        for p in self.projects.values():
            if p["hidden"] and not include_hidden:
                continue
            rows.append({**{k: v for k, v in p.items() if k not in ("fields", "extra")},
                         "pms": self.pms_of(p, a["alias"]), "am": self.am_of(p, a),
                         "forecast_total": money(totals[p["pid"]]), "issues": self.issue_count.get(p["pid"], 0),
                         "monday": p["pid"] in linked, **po_check(p, totals[p["pid"]])})
        return rows

    def people(self) -> list[dict]:
        a = self.assignments()
        found: dict[str, dict] = {}
        for p in self.project_rows():
            for name in p["pms"]:
                found.setdefault(name, {"name": name, "pm_projects": 0, "am_projects": 0})["pm_projects"] += 1
            if p["am"]:
                found.setdefault(p["am"], {"name": p["am"], "pm_projects": 0, "am_projects": 0})["am_projects"] += 1
        for kind in ("account_am", "deputy"):
            for person in a[kind].values():
                found.setdefault(person, {"name": person, "pm_projects": 0, "am_projects": 0})
        for person in found.values():
            person["deputy"] = a["deputy"].get(person["name"])
            person["accounts"] = sorted(acc for acc, am in a["account_am"].items() if am == person["name"])
        return sorted(found.values(), key=lambda x: x["name"].lower())

    # ── Status labels follow Kayleigh's answer on the status mapping ─────────
    def status_order(self) -> list[str]:
        """The workspace's statuses in display order, then any others the source used, then Unclassified."""
        order = list(self.definition.statuses.get("order") or getattr(getattr(self.connector, "profile", None), "status_words", ()) or [])
        seen = sorted({l["status"] for l in self.lines if l["status"]} - set(order))
        return order + seen + [UNCLASSIFIED]

    def risk_statuses(self) -> set[str]:
        return set(self.definition.statuses.get("risk") or [])

    def status_labels(self) -> dict[str, str]:
        """Status names as the boards show them. A workspace can propose new names that
        switch on once its owner answers the named question "yes"."""
        cfg = self.definition.statuses
        labels = {s: s for s in self.status_order()}
        labels.update(cfg.get("labels") or {})
        qid = cfg.get("labels_question")
        d = self.decisions_recorded().get(qid) if qid else None
        if d and d.get("choice") == "yes":
            labels.update(cfg.get("labels_if_yes") or {})
        return labels

    # ── Forecast figures ────────────────────────────────────────────────────
    def _bucket(self, lines) -> dict:
        by_status = {s: ZERO for s in self.status_order()}
        for line in lines:
            if line["amount"] is not None:
                by_status[line["status"] or UNCLASSIFIED] = by_status.get(line["status"] or UNCLASSIFIED, ZERO) + line["amount"]
        return {"total": money(sum(by_status.values(), ZERO)),
                "by_status": {s: money(v) for s, v in by_status.items()}}

    def periods(self, asof: str | None) -> dict:
        this = asof or date.today().strftime("%Y-%m")
        nxt = add_months(this, 1)
        year = this[:4]
        return {"this": this, "next": nxt, "year": year, "this_label": month_label(this),
                "next_label": month_label(nxt), "year_label": f"FY{year[2:]}"}

    def cards(self, lines: list[dict], per: dict) -> dict:
        return {
            "this_month": {"label": per["this_label"], **self._bucket(l for l in lines if l["period"] == per["this"])},
            "next_month": {"label": per["next_label"], **self._bucket(l for l in lines if l["period"] == per["next"])},
            "full_year": {"label": per["year_label"],
                          **self._bucket(l for l in lines if (l["period"] or "")[:4] == per["year"])},
        }

    def by_account(self, lines: list[dict], per: dict) -> list[dict]:
        rows: dict[str, dict] = {}
        for line in lines:
            if line["amount"] is None:
                continue
            p = self.projects[line["pid"]]
            row = rows.setdefault(p["account"], {"account": p["account"], "parent": p["parent"],
                                                 "this": ZERO, "next": ZERO, "year": ZERO})
            if line["period"] == per["this"]:
                row["this"] += line["amount"]
            if line["period"] == per["next"]:
                row["next"] += line["amount"]
            if (line["period"] or "")[:4] == per["year"]:
                row["year"] += line["amount"]
        out = [{**r, "this": money(r["this"]), "next": money(r["next"]), "year": money(r["year"])}
               for r in rows.values() if r["this"] or r["next"] or r["year"]]
        return sorted(out, key=lambda r: (r["parent"] or r["account"], r["parent"] is not None, -Decimal(r["year"])))

    def at_risk(self, lines: list[dict], per: dict, limit: int = 12) -> list[dict]:
        a = self.assignments()
        risky = self.risk_statuses()
        risk = defaultdict(lambda: defaultdict(Decimal))
        for line in lines:
            if line["status"] in risky and line["amount"] and line["period"] in (per["this"], per["next"]):
                risk[line["pid"]][line["period"]] += line["amount"]
        out = []
        for pid, by_period in risk.items():
            p = self.projects[pid]
            out.append({"pid": pid, "project": p["name"], "account": p["account"],
                        "amount": money(sum(by_period.values(), ZERO)),
                        "months": [month_label(m) for m in sorted(by_period)],
                        "next_step": p["next_step"], "pms": self.pms_of(p, a["alias"]), "am": self.am_of(p, a)})
        return sorted(out, key=lambda r: -Decimal(r["amount"]))[:limit]

    def dashboard(self, asof: str | None = None) -> dict:
        per = self.periods(asof)
        return {"periods": per, "labels": self.status_labels(), "cards": self.cards(self.lines, per),
                "accounts": self.by_account(self.lines, per), "needs_decision": self.at_risk(self.lines, per),
                "latest_freeze": self.latest_freeze()}

    def _lines_for(self, pids: set[str]) -> list[dict]:
        return [l for l in self.lines if l["pid"] in pids]

    def am_workspace(self, name: str, asof: str | None = None) -> dict:
        per = self.periods(asof)
        mine = [p for p in self.project_rows() if p["am"] == name]
        pids = {p["pid"] for p in mine}
        lines = self._lines_for(pids)
        freeze = self.latest_freeze()
        moved = [m for m in self.review(freeze["id"], asof)["movements"] if m["pid"] in pids] if freeze else []
        live = sorted((p for p in mine if not p["hidden"]), key=lambda p: p["name"].lower())
        return {"person": name, "periods": per, "labels": self.status_labels(), "cards": self.cards(lines, per),
                "moved": moved, "projects": live, "hidden_projects": len(mine) - len(live),
                "needs_decision": self.at_risk(lines, per), "accounts": self.assignments_for(name)}

    def assignments_for(self, name: str) -> list[str]:
        return sorted(acc for acc, am in self.assignments()["account_am"].items() if am == name)

    def pm_overview(self, name: str, asof: str | None = None) -> dict:
        per = self.periods(asof)
        mine = [p for p in self.project_rows() if name in p["pms"]]
        live = [p for p in mine if not p["hidden"]]
        due = {l["pid"] for l in self._lines_for({p["pid"] for p in live})
               if l["period"] in (per["this"], per["next"]) and l["amount"]}
        risk = {r["pid"] for r in self.at_risk(self._lines_for({p["pid"] for p in live}), per, limit=999)}
        for p in live:
            p["billing_soon"] = p["pid"] in due
            p["at_risk"] = p["pid"] in risk
        live.sort(key=lambda p: (not p["at_risk"], not p["billing_soon"], p["name"].lower()))
        return {"person": name, "periods": per, "projects": live, "hidden_projects": len(mine) - len(live),
                "counts": {"live": len(live), "at_risk": len(risk), "billing_soon": len(due),
                           "no_next_step": sum(1 for p in live if not p["next_step"])}}

    def project_detail(self, pid: str) -> dict | None:
        p = self.projects.get(pid)
        if not p:
            return None
        a = self.assignments()
        lines = sorted((l for l in self.lines if l["pid"] == pid), key=lambda l: l["period"] or "")
        issues = [vars(i) for i in self.result.issues if i.review_key == p["key"] and i.tab.strip() == p["tab"]]
        variations = self.store.query("SELECT * FROM variation WHERE pid = ? ORDER BY id DESC", (pid,))
        master = self.is_master()
        return {**p, "pms": self.pms_of(p, a["alias"]), "am": self.am_of(p, a),
                "lines": [{**l, "amount": money(l["amount"]) if l["amount"] is not None else None,
                           "period_label": month_label(l["period"]) if l["period"] else None} for l in lines],
                "issues": issues, "variations": variations, "editable": master,
                "statuses": [s for s in self.status_order() if s != UNCLASSIFIED],
                "history": self.history(pid, 50) if master else [],
                "account_code": a["account_code"].get(p["account"]),
                "emails": self.emails(pid), **po_check(p, sum((l["amount"] for l in lines if l["amount"] is not None), ZERO))}

    def accounts(self, asof: str | None = None) -> dict:
        per = self.periods(asof)
        a = self.assignments()
        rows = self.by_account(self.lines, per)
        counts = Counter(p["account"] for p in self.projects.values() if not p["hidden"])
        for r in rows:
            r["owner"] = a["account_am"].get(r["account"]) or (a["account_am"].get(r["parent"]) if r["parent"] else None)
            r["live_projects"] = counts.get(r["account"], 0)
        known = {r["account"] for r in rows}
        for acc in self.result.accounts:
            if acc["name"] not in known:
                rows.append({"account": acc["name"], "parent": acc["parent"], "this": "0.00", "next": "0.00",
                             "year": "0.00", "owner": a["account_am"].get(acc["name"]),
                             "live_projects": counts.get(acc["name"], 0)})
        for r in rows:
            r["code"] = a["account_code"].get(r["account"])
        return {"periods": per, "accounts": rows, "brands": self.result.brands, "order": self.account_order(),
                "can_add": self.is_master()}

    # ── Forecast freeze and the weekly review ───────────────────────────────
    def freeze(self, label: str, by: str | None) -> dict:
        source = self.source_label()
        fid = self.store.write("INSERT INTO freeze (label, frozen_at, frozen_by, source) VALUES (?, ?, ?, ?)",
                               (label.strip() or f"Freeze {date.today():%d %b %Y}", now(), by, source))
        grouped = defaultdict(lambda: [ZERO, None])
        for line in self.lines:
            if line["amount"] is None or not line["period"]:
                continue
            g = grouped[(line["pid"], line["period"])]
            g[0] += line["amount"]
            g[1] = line["status"]
        self.store.write(
            "INSERT INTO freeze_line (freeze_id, pid, project, account, period, amount, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(fid, pid, self.projects[pid]["name"], self.projects[pid]["account"], period, money(v[0]), v[1])
             for (pid, period), v in grouped.items()], many=True)
        return self.store.query("SELECT * FROM freeze WHERE id = ?", (fid,))[0]

    def freezes(self) -> list[dict]:
        return self.store.query("SELECT f.*, COUNT(l.pid) AS lines FROM freeze f "
                                "LEFT JOIN freeze_line l ON l.freeze_id = f.id GROUP BY f.id ORDER BY f.id DESC")

    def latest_freeze(self) -> dict | None:
        rows = self.store.query("SELECT * FROM freeze ORDER BY id DESC LIMIT 1")
        return rows[0] if rows else None

    def review(self, freeze_id: int, asof: str | None = None) -> dict:
        per = self.periods(asof)
        frozen = self.store.query("SELECT * FROM freeze_line WHERE freeze_id = ?", (freeze_id,))
        before = defaultdict(dict)
        names = {}
        for row in frozen:
            before[row["pid"]][row["period"]] = (Decimal(row["amount"]), row["status"])
            names[row["pid"]] = (row["project"], row["account"])
        after = defaultdict(dict)
        for line in self.lines:
            if line["amount"] is None or not line["period"]:
                continue
            amt, _ = after[line["pid"]].get(line["period"], (ZERO, None))
            after[line["pid"]][line["period"]] = (amt + line["amount"], line["status"])
        notes = {n["pid"]: n for n in self.store.query("SELECT * FROM movement_note WHERE freeze_id = ?", (freeze_id,))}
        a = self.assignments()
        movements = []
        for pid in set(before) | set(after):
            changes = []
            for period in sorted(set(before[pid]) | set(after[pid])):
                b_amt, b_st = before[pid].get(period, (ZERO, None))
                a_amt, a_st = after[pid].get(period, (ZERO, None))
                if b_amt != a_amt or (b_st != a_st and b_amt and a_amt):
                    changes.append({"period": period, "label": month_label(period), "before": money(b_amt),
                                    "after": money(a_amt), "status_before": b_st, "status_after": a_st})
            if not changes:
                continue
            p = self.projects.get(pid)
            project, account = (p["name"], p["account"]) if p else names[pid]
            net = sum((Decimal(c["after"]) - Decimal(c["before"]) for c in changes), ZERO)
            movements.append({
                "pid": pid, "project": project, "account": account, "changes": changes, "net": money(net),
                "summary": describe(changes, self.status_labels()), "removed_from_tracker": p is None,
                "am": self.am_of(p, a) if p else None, "pms": self.pms_of(p, a["alias"]) if p else [],
                "reason": notes.get(pid, {}).get("reason"), "next_action": notes.get(pid, {}).get("next_action"),
                "owner": notes.get(pid, {}).get("owner"),
            })
        movements.sort(key=lambda m: -max(abs(Decimal(c["after"]) - Decimal(c["before"])) for c in m["changes"]))

        def total(source, period_test):
            return money(sum((amt for by in source.values() for period, (amt, _) in by.items() if period_test(period)), ZERO))

        compare = {}
        for key, test, label in (("this_month", lambda x: x == per["this"], per["this_label"]),
                                 ("next_month", lambda x: x == per["next"], per["next_label"]),
                                 ("full_year", lambda x: x[:4] == per["year"], per["year_label"])):
            b, now_ = total(before, test), total(after, test)
            compare[key] = {"label": label, "at_freeze": b, "now": now_, "change": money(Decimal(now_) - Decimal(b))}
        freeze = self.store.query("SELECT * FROM freeze WHERE id = ?", (freeze_id,))
        return {"freeze": freeze[0] if freeze else None, "periods": per, "compare": compare, "movements": movements,
                "variations": self.variations(open_only=True)}

    def save_note(self, freeze_id: int, pid: str, reason, next_action, owner, by) -> None:
        self.store.write(
            "INSERT INTO movement_note (freeze_id, pid, reason, next_action, owner, updated_at, updated_by) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(freeze_id, pid) DO UPDATE SET reason = excluded.reason, "
            "next_action = excluded.next_action, owner = excluded.owner, updated_at = excluded.updated_at, "
            "updated_by = excluded.updated_by", (freeze_id, pid, reason, next_action, owner, now(), by))

    # ── Variations ──────────────────────────────────────────────────────────
    def variations(self, open_only: bool = False) -> list[dict]:
        sql = "SELECT * FROM variation"
        if open_only:
            sql += " WHERE approval_status NOT IN ('Approved', 'Rejected')"
        return self.store.query(sql + " ORDER BY id DESC")

    def save_variation(self, data: dict, by: str | None, vid: int | None = None) -> dict:
        clean = {k: (str(data[k]).strip() if data.get(k) not in (None, "") else None)
                 for k in VARIATION_FIELDS if k in data}
        if clean.get("approval_status") and clean["approval_status"] not in VARIATION_STATUSES:
            raise ValueError(f"approval_status must be one of {', '.join(VARIATION_STATUSES)}")
        if "pid" in clean:
            p = self.projects.get(clean["pid"] or "")
            if clean["pid"] and not p:
                raise ValueError("Unknown project")
            clean["project"], clean["account"] = (p["name"], p["account"]) if p else (None, None)
        if vid is None:
            if not clean.get("title"):
                raise ValueError("A variation needs a title")
            clean.setdefault("approval_status", "To price")
            clean.update(created_at=now(), created_by=by, updated_at=now(), updated_by=by)
            cols = ", ".join(clean)
            vid = self.store.write(f"INSERT INTO variation ({cols}) VALUES ({', '.join('?' * len(clean))})",
                                   tuple(clean.values()))
        else:
            if not self.store.query("SELECT id FROM variation WHERE id = ?", (vid,)):
                raise KeyError(vid)
            clean.update(updated_at=now(), updated_by=by)
            sets = ", ".join(f"{k} = ?" for k in clean)
            self.store.write(f"UPDATE variation SET {sets} WHERE id = ?", (*clean.values(), vid))
        return self.store.query("SELECT * FROM variation WHERE id = ?", (vid,))[0]

    # ── Open questions for Kayleigh ─────────────────────────────────────────
    def decisions_recorded(self) -> dict:
        return {d["question_id"]: d for d in self.store.query("SELECT * FROM decision")}

    def record_decision(self, qid: str, choice: str | None, answer: str | None, by: str | None) -> None:
        q = next((q for q in self.definition.questions if q["id"] == qid), None)
        if q is None:
            raise KeyError(qid)
        if choice and q.get("choices") and choice not in q["choices"]:
            raise ValueError(f"choice must be one of {', '.join(q['choices'])}")
        self.store.write("INSERT INTO decision (question_id, choice, answer, decided_by, decided_at) VALUES "
                         "(?, ?, ?, ?, ?) ON CONFLICT(question_id) DO UPDATE SET choice = excluded.choice, "
                         "answer = excluded.answer, decided_by = excluded.decided_by, decided_at = excluded.decided_at",
                         (qid, choice, answer, by, now()))

    def questions(self) -> list[dict]:
        recorded = self.decisions_recorded()
        out = []
        for q in self.definition.questions:
            evidence = [line for spec in q.get("evidence") or [] for line in self._evidence(spec)]
            out.append({**{k: v for k, v in q.items() if k != "evidence"}, "evidence": evidence,
                        "decision": recorded.get(q["id"])})
        return out

    def _evidence(self, spec: dict) -> list[str]:
        """What the source shows, for one evidence spec in a workspace question."""
        kind, r = spec["type"], self.result
        if kind == "status_totals":
            by_status = defaultdict(Decimal)
            for line in self.lines:
                if line["amount"] is not None:
                    by_status[line["status"] or UNCLASSIFIED] += line["amount"]
            names = self.status_labels()
            return [f"{names.get(s, s)}" + (f" (the tracker's {s})" if names.get(s, s) != s else "") + f": £{by_status[s]:,.2f}"
                    for s in self.status_order() if by_status.get(s)]
        if kind == "unclassified_colours":
            groups = defaultdict(lambda: [0, ZERO, set()])
            for line in self.lines:
                if line["status"] is None and line["amount"] is not None:
                    g = groups[line["fill"]]
                    g[0] += 1
                    g[1] += line["amount"]
                    g[2].add(self.projects[line["pid"]]["tab"])
            return [f"#{fill}: {n} cells, £{amt:,.2f} ({', '.join(sorted(tabs))})" if fill != "none"
                    else f"No colour: {n} cells, £{amt:,.2f} ({', '.join(sorted(tabs))})"
                    for fill, (n, amt, tabs) in sorted(groups.items(), key=lambda kv: -kv[1][1])]
        if kind == "hidden_rows":
            hidden = [p for p in self.projects.values() if p["hidden"]]
            value = sum((l["amount"] for l in self.lines if l["amount"] and self.projects[l["pid"]]["hidden"]), ZERO)
            return [f"{len(hidden)} of {len(self.projects)} projects are hidden in the source.",
                    f"They carry £{value:,.2f} of forecast across all months."]
        if kind == "owner_coverage":
            with_am = sum(1 for p in self.projects.values() if p["am_raw"])
            return [f"Only {with_am} of {len(self.projects)} projects name an AM." if with_am < len(self.projects)
                    else "Every project names an AM."] + [
                f"'{p['key'].upper()}' appears as {', '.join(p['roles'])} on {p['projects']} projects."
                for p in r.people if len(p["key"]) <= 3]
        if kind == "people":
            match = norm(spec.get("match", ""))
            return [f"'{p['key'].title()}' is named as {', '.join(p['roles'])} on {p['projects']} projects."
                    for p in r.people if match and p["key"].startswith(match)]
        codes = set(spec.get("codes") or [])
        hits = [i for i in r.issues if i.code in codes]
        if kind == "issue_cells":
            return [f"{len(hits)} rows: " + ", ".join(f"{i.tab.strip()} {i.cell}" for i in hits)] if hits else []
        return [f"{i.tab.strip()} {i.cell}: {i.message}" if spec.get("with_cell") else i.message for i in hits]

    def roadmap(self) -> list[dict]:
        return self.definition.roadmap

    def manifest(self, user: dict) -> dict:
        """What the page needs to draw this workspace for this person."""
        d = self.definition
        open_q = sum(1 for q in self.questions() if not q["decision"]) if self.ready() else None
        return {**d.summary(), "modules": d.module_list(), "is_admin": d.is_admin(user),
                "open_questions": open_q, "has_questions": bool(d.questions),
                "upload_allowed": self.connector.supports_upload,
                "mode": "master" if self.is_master() else "source", "can_edit": self.is_master(),
                "statuses": self.status_order(), "labels": self.status_labels() if self.result else {},
                "tones": self.definition.statuses.get("tones") or {}, "team": self.team(),
                "po_statuses": list(PO_STATUSES), "monday": bool((d.links or {}).get("monday"))}

    # ── Export to Excel ─────────────────────────────────────────────────────
    def export_workbook(self, exported_by: str | None = None, asof: str | None = None) -> bytes:
        """Everything the workspace holds, as one .xlsx: projects with their months,
        forecast lines, variations, weekly notes, open questions and import flags."""
        import io
        from openpyxl import Workbook
        from openpyxl.styles import Font

        labels = self.status_labels()
        a = self.assignments()
        wb = Workbook()
        money_fmt = '£#,##0.00'

        def sheet(title, headers, rows, money_cols=()):
            ws = wb.create_sheet(title)
            ws.append(headers)
            for c in ws[1]:
                c.font = Font(bold=True)
            for row in rows:
                ws.append([None if v is None else v for v in row])
            for row in ws.iter_rows(min_row=2):
                for cell in row:
                    if cell.data_type == "f":          # text that starts with "=" stays text
                        cell.data_type = "s"
                    if cell.column - 1 in money_cols and isinstance(cell.value, (int, float)):
                        cell.number_format = money_fmt
            ws.freeze_panes = "B2"
            for i, h in enumerate(headers, start=1):
                ws.column_dimensions[ws.cell(1, i).column_letter].width = max(12, min(48, len(str(h)) + 4))
            return ws

        periods = sorted({l["period"] for l in self.lines if l["period"]})
        by_pid_period = defaultdict(Decimal)
        for l in self.lines:
            if l["amount"] is not None and l["period"]:
                by_pid_period[(l["pid"], l["period"])] += l["amount"]
        base = ["Project", "Account", "Group", "Segment", "PM", "AM", "Stage", "Next step", "PO",
                "Sales order", "Project code", "Contact", "Hidden in source", "Source key"]
        rows = []
        for p in sorted(self.projects.values(), key=lambda x: (x["account"], x["name"].lower())):
            months = [float(by_pid_period[(p["pid"], per)]) if (p["pid"], per) in by_pid_period else None for per in periods]
            total = sum(by_pid_period[(p["pid"], per)] for per in periods if (p["pid"], per) in by_pid_period)
            rows.append([p["name"], p["account"], p["parent"], p["segment"], ", ".join(self.pms_of(p, a["alias"])),
                         self.am_of(p, a), p["stage"], p["next_step"], _text(p["po_ref"]), _text(p["sales_order"]),
                         _text(p["project_code"]), p["contact"], "yes" if p["hidden"] else "no", p["key"]]
                        + months + [float(total)])
        sheet("Projects", base + [month_label(per) for per in periods] + ["Total"], rows,
              money_cols=range(len(base), len(base) + len(periods) + 1))
        sheet("Forecast", ["Project", "Account", "Month", "Amount", "Status", "Source"],
              [[self.projects[l["pid"]]["name"], self.projects[l["pid"]]["account"], l["period"],
                float(l["amount"]) if l["amount"] is not None else l["raw"],
                labels.get(l["status"] or UNCLASSIFIED, l["status"] or UNCLASSIFIED), l["cell"]]
               for l in sorted(self.lines, key=lambda l: (self.projects[l["pid"]]["name"].lower(), l["period"] or ""))],
              money_cols=(3,))
        sheet("Variations", ["Change", "Project", "Account", "Sell (£)", "Margin %", "CPA impact", "Approval",
                             "PO", "Owner", "Next action", "Due", "Logged by", "Logged at"],
              [[v["title"], v["project"], v["account"], _num(v["sell_value"]), v["margin_pct"], v["cpa_impact"],
                v["approval_status"], v["po_ref"], v["owner"], v["next_action"], v["due_date"], v["created_by"],
                v["created_at"]] for v in self.variations()], money_cols=(3,))
        latest = self.latest_freeze()
        if latest:
            review = self.review(latest["id"], asof)
            sheet(f"Moved since freeze", ["Project", "Account", "What moved", "Net change (£)", "Reason", "Next action", "Owner"],
                  [[m["project"], m["account"], m["summary"], float(Decimal(m["net"])), m["reason"], m["next_action"],
                    m["owner"]] for m in review["movements"]], money_cols=(3,))
        sheet("Open questions", ["Topic", "Question", "Answer", "Notes", "Answered by", "Answered at"],
              [[q.get("topic"), q["question"], (q["decision"] or {}).get("choice"), (q["decision"] or {}).get("answer"),
                (q["decision"] or {}).get("decided_by"), (q["decision"] or {}).get("decided_at")] for q in self.questions()])
        sheet("Flagged on import", ["Severity", "What", "Tab", "Cell", "Code"],
              [[i.severity, i.message, i.tab.strip(), i.cell, i.code] for i in self.result.issues])
        if self.is_master():
            sheet("Change history", ["When", "Who", "Project", "What", "Was", "Now"],
                  [[h["at"], h["by"], h["project"], h["field"], h["old"], h["new"]] for h in self.history(limit=100000)])
        about = wb.active
        about.title = "About"
        src = self.connector.describe()
        info = self.master_info()
        if info:
            src = {"source": f"Monday2Friday (the master since {info['adopted_at'][:10]}, adopted from "
                             f"{info['adopted_from'] or 'an import'})", "source_modified": info["last_change"]}
        for row in (["Workspace", self.definition.name], ["Exported at", now()], ["Exported by", exported_by],
                    ["Source", src.get("source")], ["Source last changed", src.get("source_modified")],
                    ["Projects", len(self.projects)], ["Forecast lines", len(self.lines)],
                    ["Freeze compared", latest["label"] if latest else "none yet"]):
            about.append(row)
        about.column_dimensions["A"].width, about.column_dimensions["B"].width = 22, 48
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    # ── Status for the settings panel ───────────────────────────────────────
    def status(self) -> dict:
        self.refresh()
        info = self.master_info()
        return {
            "workspace": self.definition.summary(),
            "ready": self.result is not None, "error": self.error, "loaded_at": self.loaded_at,
            **self.connector.describe(),
            "mode": "master" if info else "source", "master": info,
            "summary": (self._summary() if info else summarise(self.result)) if self.result else None,
            "reconciliation": self.result.reconciliation if self.result else [],
            "store": str(self.store.path), "freezes": len(self.freezes()),
            "variations": len(self.variations()), "decisions": len(self.decisions_recorded()),
        }

    def _summary(self) -> dict:
        """The figures the settings panel shows, from what Monday2Friday now holds."""
        return {"source": "Monday2Friday", "projects": len(self.projects),
                "projects_hidden": sum(1 for p in self.projects.values() if p.get("hidden")),
                "forecast_cells": len(self.lines),
                "forecast_cells_classified": sum(1 for l in self.lines if l["status"]),
                "issues_by_code": dict(Counter(i.code for i in self.result.issues))}


def parse_amount(v) -> Decimal:
    """A forecast or sell amount as typed: "£12,500", "12500.5" or "-300"."""
    text = str(v).replace("£", "").replace(",", "").strip()
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValueError(f"'{v}' isn't an amount. Type a number such as 12500 or 12,500.00.")
    if not value.is_finite() or abs(value) >= Decimal("1e12"):
        raise ValueError(f"'{v}' isn't an amount.")
    return value.quantize(Decimal("0.01"))


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
FIELD_HINTS = {"contact_first": "name", "po_ref": "PO number", "po_value": "PO value", "project_code": "project code",
               "sales_order": "sales order", "forecast_this_month": "amount this month",
               "forecast_next_month": "amount next month", "me": "your name", "contact_email": "email"}

# Starting templates for a workspace that defines none. Placeholders in {braces}; Settings edits them.
DEFAULT_TEMPLATES = [
    {"id": "po-chase", "name": "Chase the PO", "to": "contact",
     "subject": "PO request: {project}",
     "body": "Hi {contact_first},\n\nPlease could you send the PO for {project}?\n\nValue: {sell_value}\nOur project code: {project_code}\n\nWe're planning to invoice:\n{forecast_months}\n\nOnce the PO is through we'll confirm the invoice.\n\nThanks,\n{me}"},
    {"id": "invoice-notice", "name": "Invoice this month", "to": "contact",
     "subject": "{project}: invoice for {this_month}",
     "body": "Hi {contact_first},\n\nJust to let you know we'll be invoicing {forecast_this_month} for {project} this month against PO {po_ref}.\n\nIf anything needs to change before then, please let me know.\n\nThanks,\n{me}"},
    {"id": "delivery", "name": "Confirm delivery or install", "to": "contact",
     "subject": "{project}: delivery and install",
     "body": "Hi {contact_first},\n\nConfirming the plan for {project}:\n\nDelivery: {delivery_date}\nNext step: {next_step}\n\nCould you confirm this works your end, and let us know of any store access requirements?\n\nThanks,\n{me}"},
    {"id": "update", "name": "Project update", "to": "contact",
     "subject": "{project}: update",
     "body": "Hi {contact_first},\n\nA quick update on {project}.\n\nWhere we are: {stage}\nNext step: {next_step}\nWhat we need from you: {client_todo}\n\nAny questions, just shout.\n\nThanks,\n{me}"},
    {"id": "sales-order", "name": "Ask finance for a project code", "to": "",
     "subject": "Project code and sales order: {project}",
     "body": "Hi,\n\nPlease could you set up a project code and sales order for:\n\nProject: {project}\nAccount: {account} ({account_code})\nPO: {po_ref} ({po_value})\nPM: {pm}\nAM: {am}\n\nThanks,\n{me}"},
]


def project_money(p: dict, key: str) -> Decimal | None:
    v = p.get(key)
    if v in (None, ""):
        v = (p.get("fields") or {}).get(key)
    if v in (None, ""):
        return None
    try:
        return parse_amount(v)
    except ValueError:
        return None


def po_check(p: dict, forecast_total: Decimal) -> dict:
    """PO value against what is forecast on the project: what is left to load, or how far over it is."""
    po_value = project_money(p, "po_value")
    out = {"po_value": money(po_value) if po_value is not None else None, "po_balance": None, "po_flag": None,
           "code_tbc": not p.get("project_code"), "so_tbc": not p.get("sales_order")}
    if po_value is not None:
        balance = po_value - forecast_total
        out["po_balance"] = money(balance)
        if balance > 0:
            out["po_flag"] = f"£{balance:,.2f} of the PO isn't forecast yet"
        elif balance < 0:
            out["po_flag"] = f"Forecast is £{-balance:,.2f} more than the PO"
    return out


def _same(key: str, old, new) -> bool:
    if key == "hidden":
        return bool(old) == bool(new)
    if key in MONEY_KEYS and old not in (None, "") and new is not None:
        try:
            return parse_amount(old) == Decimal(new)
        except ValueError:
            return False
    return _show(old) == _show(new)


def _show(v):
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return "yes" if v else "no"
    return str(v)


def _text(v):
    """Reference numbers (POs, orders) stay text in the export, so Excel doesn't round them."""
    return None if v is None else str(v)


def _num(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return v


def describe(changes: list[dict], labels: dict | None = None) -> str:
    """Plain words for one project's movement since the freeze."""
    deltas = [(c, Decimal(c["after"]) - Decimal(c["before"])) for c in changes]
    moved = [(c, d) for c, d in deltas if d]
    if len(moved) == 2 and moved[0][1] == -moved[1][1]:
        src, dst = (moved[0], moved[1]) if moved[0][1] < 0 else (moved[1], moved[0])
        return f"£{abs(src[1]):,.0f} moved from {src[0]['label']} to {dst[0]['label']}"
    parts = []
    for c, d in deltas:
        if d and Decimal(c["before"]) == 0:
            parts.append(f"£{d:,.0f} added in {c['label']}")
        elif d and Decimal(c["after"]) == 0:
            parts.append(f"£{-d:,.0f} removed from {c['label']}")
        elif d:
            parts.append(f"{c['label']} {'up' if d > 0 else 'down'} £{abs(d):,.0f}")
        elif c["status_before"] != c["status_after"]:
            name = lambda st: (labels or {}).get(st or UNCLASSIFIED, st or UNCLASSIFIED)
            parts.append(f"{c['label']} {name(c['status_before'])} to {name(c['status_after'])}")
    return "; ".join(parts)


class Platform:
    """Every team's workspace, built lazily from the registry of definitions."""

    def __init__(self, data_root: str | Path, registry: Registry | None = None):
        self.data_root = Path(data_root)
        self.registry = registry or load_registry()
        self._workspaces: dict[str, Workspace] = {}
        self._lock = threading.Lock()

    def workspace(self, wid: str) -> Workspace:
        definition = self.registry.get(wid)            # KeyError for an unknown id
        with self._lock:
            ws = self._workspaces.get(wid)
            if ws is None or ws.definition is not definition:
                ws = Workspace(definition, self.data_root)
                self._workspaces[wid] = ws
            return ws

    def reload(self) -> dict:
        self.registry.reload()
        with self._lock:
            self._workspaces = {k: v for k, v in self._workspaces.items()
                                if self.registry.workspaces.get(k) is v.definition}
        return {"workspaces": sorted(self.registry.workspaces), "errors": self.registry.errors}
