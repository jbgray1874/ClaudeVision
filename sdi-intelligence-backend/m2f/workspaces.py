"""
Workspace definitions: one JSON file per team, no code per team.

A workspace says where its data comes from (a connector), which screens it
shows (modules), who may open it (access), how its forecast statuses read,
and the open questions its owner must answer. Kayleigh's Boots account team is
m2f/workspaces/boots-account-team.json; a new team is a new file.

Files are read from the built-in folder (m2f/workspaces) and then from
M2F_WORKSPACES_DIR, so a team can be added on the server without a release.
A file in M2F_WORKSPACES_DIR with the same id replaces the built-in one.

Any string value "env:NAME" is read from the environment at load time, so paths
and member lists stay out of the repository.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from m2f.modules import resolve_modules

BUILT_IN = Path(__file__).with_name("workspaces")
_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
LINK_KINDS = {"monday"}
EVIDENCE_TYPES = {"status_totals", "unclassified_colours", "hidden_rows", "owner_coverage",
                  "people", "issues", "issue_cells"}


class WorkspaceError(ValueError):
    pass


def env_value(value):
    """'env:NAME' -> the environment variable's value; anything else unchanged."""
    if isinstance(value, str) and value.startswith("env:"):
        return os.getenv(value[4:], "").strip()
    return value


def _env_list(value) -> list[str]:
    value = env_value(value)
    if value is None or value == "":
        return []
    items = value if isinstance(value, list) else str(value).split(",")
    return [str(x).strip().lower() for x in items if str(x).strip()]


@dataclass
class WorkspaceDef:
    id: str
    name: str
    connector: dict
    description: str = ""
    owner: str = ""
    status: str = "pilot"
    statuses: dict = field(default_factory=dict)
    modules: list = field(default_factory=list)
    access: dict = field(default_factory=dict)
    questions: list = field(default_factory=list)
    roadmap: list = field(default_factory=list)
    faq: list = field(default_factory=list)          # workspace-specific help entries {id, q, a, tags}
    team: list = field(default_factory=list)         # [{"name", "role"}]: the names AM/PM pickers offer
    email_templates: list = field(default_factory=list)   # [{"id", "name", "to", "subject", "body"}]
    links: dict = field(default_factory=dict)        # other systems a project can link to: {"monday": {...}}
    source_file: str = ""

    # ── Access ───────────────────────────────────────────────────────────────
    def _members(self, key: str) -> list[str]:
        return _env_list(self.access.get(key))

    def allows(self, user: dict) -> bool:
        """Who may open this workspace.

        Nobody signed in (SSO off, or the office network) is the intranet mode the
        rest of SDI Intelligence runs in, so the workspace is open, as every other
        page is. A signed-in person needs to match the allow list: an email, an
        "@domain", or "*". An empty allow list means everyone signed in."""
        if user.get("kind") != "user":
            return True
        allow = self._members("allow")
        if not allow or "*" in allow:
            return True
        email = (user.get("email") or "").lower()
        named_admins = self._members("admins") + _env_list("env:M2F_ADMINS")
        return bool(email) and (any(email == a or (a.startswith("@") and email.endswith(a)) for a in allow)
                                or email in named_admins)

    def is_admin(self, user: dict) -> bool:
        """Who may change settings, freeze the forecast and answer the open questions.
        With no admins named (workspace "admins" or M2F_ADMINS), everyone the
        workspace allows is one, which is how a pilot starts."""
        if user.get("kind") != "user":
            return True
        admins = self._members("admins") + _env_list("env:M2F_ADMINS")
        if not admins:
            return self.allows(user)
        email = (user.get("email") or "").lower()
        return bool(email) and email in admins

    # ── Views of the definition ──────────────────────────────────────────────
    def module_list(self) -> list[dict]:
        return resolve_modules(self.modules)

    def summary(self) -> dict:
        return {"id": self.id, "name": self.name, "description": self.description, "owner": self.owner,
                "status": self.status, "connector": self.connector.get("kind")}


def _validate(data: dict, source: str) -> WorkspaceDef:
    where = f"{source}: "
    for key in ("id", "name", "connector"):
        if not data.get(key):
            raise WorkspaceError(where + f"'{key}' is required")
    if not _ID.match(data["id"]):
        raise WorkspaceError(where + "id must be lower-case letters, digits and hyphens")
    if not isinstance(data["connector"], dict) or not data["connector"].get("kind"):
        raise WorkspaceError(where + "connector needs a 'kind'")
    known = set(WorkspaceDef.__dataclass_fields__) - {"source_file"}
    unknown = set(data) - known
    if unknown:
        raise WorkspaceError(where + f"unknown setting(s): {', '.join(sorted(unknown))}")
    seen = set()
    for q in data.get("questions") or []:
        if not q.get("id") or not q.get("question"):
            raise WorkspaceError(where + "every question needs an 'id' and a 'question'")
        if q["id"] in seen:
            raise WorkspaceError(where + f"question id '{q['id']}' is used twice")
        seen.add(q["id"])
        for ev in q.get("evidence") or []:
            if ev.get("type") not in EVIDENCE_TYPES:
                raise WorkspaceError(where + f"question '{q['id']}' has unknown evidence type '{ev.get('type')}'")
    for f in data.get("faq") or []:
        if not (f.get("id") and f.get("q") and f.get("a")):
            raise WorkspaceError(where + "every faq entry needs 'id', 'q' and 'a'")
    for t in data.get("team") or []:
        if not (isinstance(t, dict) and t.get("name") and t.get("role")):
            raise WorkspaceError(where + "every team entry needs a 'name' and a 'role'")
    for kind, spec in (data.get("links") or {}).items():
        if kind not in LINK_KINDS:
            raise WorkspaceError(where + f"unknown link '{kind}' (known: {', '.join(sorted(LINK_KINDS))})")
        if kind == "monday" and not (isinstance(spec, dict) and (spec.get("workspace_ids") or spec.get("board_ids"))):
            raise WorkspaceError(where + "links.monday needs 'workspace_ids' or 'board_ids'")
    for t in data.get("email_templates") or []:
        if not all(t.get(k) for k in ("id", "name", "subject", "body")):
            raise WorkspaceError(where + "every email template needs 'id', 'name', 'subject' and 'body'")
    resolve_modules(data.get("modules") or [])          # raises on an unknown module
    from m2f.connectors import validate_spec             # late: connectors import model code
    validate_spec(data["connector"], source)
    return WorkspaceDef(**data, source_file=source)


class Registry:
    def __init__(self, folders: list[Path]):
        self.folders = folders
        self.workspaces: dict[str, WorkspaceDef] = {}
        self.errors: list[str] = []
        self.reload()

    def reload(self) -> None:
        found, errors = {}, []
        for folder in self.folders:
            if not folder or not folder.is_dir():
                continue
            for path in sorted(folder.glob("*.json")):
                try:
                    ws = _validate(json.loads(path.read_text(encoding="utf-8")), path.name)
                except (OSError, json.JSONDecodeError, WorkspaceError, ValueError) as exc:
                    errors.append(f"{path.name}: {exc}" if path.name not in str(exc) else str(exc))
                    continue
                found[ws.id] = ws
        self.workspaces, self.errors = found, errors

    def get(self, wid: str) -> WorkspaceDef:
        if wid not in self.workspaces:
            raise KeyError(wid)
        return self.workspaces[wid]

    def visible_to(self, user: dict) -> list[WorkspaceDef]:
        return [w for w in self.workspaces.values() if w.allows(user)]


def load_registry() -> Registry:
    extra = os.getenv("M2F_WORKSPACES_DIR", "").strip()
    return Registry([BUILT_IN] + ([Path(extra)] if extra else []))
