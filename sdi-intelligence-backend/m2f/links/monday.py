"""
monday.com, linked to Monday2Friday projects (read-only).

A workspace definition turns it on:

    "links": {"monday": {
        "account": "wearesdipm",              # the account's sub-domain, for "Open in monday" links
        "workspace_ids": [6349011],           # the monday workspaces whose boards projects link to
        "board_ids": [],                      # optional: only these boards
        "token_env": "M2F_MONDAY_TOKEN"}}     # .env name holding the monday API token

Each Monday2Friday project can be linked to one monday item. The project panel
then shows that item's board and group, its column values (status, people,
dates, timeline...), its latest updates and an "Open in monday" button. Nothing
is ever written to monday: this module only sends GraphQL queries.

Linking is a person's choice: Monday2Friday suggests items whose names match
the project's, and someone picks one. Names are never matched silently.
"""
from __future__ import annotations

import os
import re
import threading
import time

API_URL = "https://api.monday.com/v2"
API_VERSION = "2025-04"
_WORD = re.compile(r"[a-z0-9]+")
_SKIP_TYPES = {"name", "subtasks", "button", "doc", "board_relation", "mirror", "dependency", "auto_number", "item_id"}


class MondayError(Exception):
    """monday.com couldn't be reached or refused the request. The message is safe to show."""


class MondayClient:
    def __init__(self, token: str | None, timeout: float = 30.0, transport=None):
        import httpx
        self._http = httpx.Client(timeout=timeout, transport=transport, headers={
            "Content-Type": "application/json", "API-Version": API_VERSION,
            **({"Authorization": token} if token else {})})

    def query(self, query: str, variables: dict | None = None) -> dict:
        import httpx
        try:
            r = self._http.post(API_URL, json={"query": query, "variables": variables or {}})
        except httpx.HTTPError as exc:
            raise MondayError(f"monday.com couldn't be reached ({exc.__class__.__name__}).") from exc
        if r.status_code in (401, 403):
            raise MondayError("monday.com refused the API token. Check M2F_MONDAY_TOKEN on the server.")
        if r.status_code == 429:
            raise MondayError("monday.com is limiting requests just now. Try again in a minute.")
        try:
            data = r.json()
        except ValueError:
            raise MondayError(f"monday.com answered {r.status_code} without JSON.")
        if data.get("errors") or data.get("error_message"):
            first = (data.get("errors") or [{}])[0]
            msg = first.get("message") or data.get("error_message") or "unknown error"
            raise MondayError(f"monday.com: {msg}")
        if r.status_code >= 400:
            raise MondayError(f"monday.com answered {r.status_code}.")
        return data.get("data") or {}


def _words(text: str) -> set[str]:
    return {w for w in _WORD.findall(str(text or "").lower()) if len(w) > 1}


def match_score(project_name: str, item_name: str) -> float:
    """How alike two names are: shared words over all words, with a bonus when one contains the other."""
    a, b = _words(project_name), _words(item_name)
    if not a or not b:
        return 0.0
    score = len(a & b) / len(a | b)
    pa, pb = " ".join(sorted(a)), " ".join(sorted(b))
    if str(project_name).strip().lower() == str(item_name).strip().lower():
        return 1.0
    if pa in pb or pb in pa:
        score = max(score, 0.6)
    return round(score, 3)


class MondayLink:
    """One workspace's view of monday.com: its boards, a search over their items, and one item's detail."""

    def __init__(self, spec: dict, client: MondayClient | None = None):
        self.account = str(spec.get("account") or "").strip()
        self.workspace_ids = [int(x) for x in spec.get("workspace_ids") or []]
        self.board_ids = [int(x) for x in spec.get("board_ids") or []]
        self.token_env = spec.get("token_env") or "M2F_MONDAY_TOKEN"
        self._client = client
        self._lock = threading.Lock()
        self._index: tuple[float, list[dict]] | None = None
        self._items: dict[str, tuple[float, dict]] = {}

    # ── Set-up ───────────────────────────────────────────────────────────────
    def configured(self) -> bool:
        return self._client is not None or bool(os.getenv(self.token_env, "").strip())

    def client(self) -> MondayClient:
        if self._client is None:
            token = os.getenv(self.token_env, "").strip()
            if not token:
                raise MondayError(f"monday.com isn't connected: {self.token_env} isn't set on the server.")
            self._client = MondayClient(token)
        return self._client

    def item_url(self, board_id, item_id) -> str | None:
        if not self.account:
            return None
        return f"https://{self.account}.monday.com/boards/{board_id}/pulses/{item_id}"

    # ── Boards and their items ───────────────────────────────────────────────
    def boards(self) -> list[dict]:
        if self.board_ids:
            data = self.client().query("query ($ids: [ID!]) { boards(ids: $ids) { id name state items_count workspace_id } }",
                                       {"ids": self.board_ids})
        else:
            data = self.client().query("query ($ws: [ID]) { boards(workspace_ids: $ws, limit: 200, state: active) "
                                       "{ id name state items_count type workspace_id } }", {"ws": self.workspace_ids})
        return [b for b in data.get("boards") or [] if b.get("type") in (None, "board") and b.get("state") in (None, "active")]

    def index(self, max_age: float = 300.0) -> list[dict]:
        """Every item on the linked boards (id, name, board, group), kept for a few minutes."""
        with self._lock:
            if self._index and time.time() - self._index[0] < max_age:
                return self._index[1]
        items = []
        for board in self.boards():
            data = self.client().query(
                "query ($id: [ID!]) { boards(ids: $id) { items_page(limit: 500) { cursor items { id name group { title } } } } }",
                {"id": [board["id"]]})
            page = ((data.get("boards") or [{}])[0] or {}).get("items_page") or {}
            while True:
                for it in page.get("items") or []:
                    items.append({"id": str(it["id"]), "name": it["name"], "board_id": str(board["id"]),
                                  "board": board["name"], "group": (it.get("group") or {}).get("title")})
                cursor = page.get("cursor")
                if not cursor:
                    break
                data = self.client().query("query ($c: String!) { next_items_page(limit: 500, cursor: $c) "
                                           "{ cursor items { id name group { title } } } }", {"c": cursor})
                page = data.get("next_items_page") or {}
        with self._lock:
            self._index = (time.time(), items)
        return items

    def search(self, text: str, limit: int = 8) -> list[dict]:
        text = str(text or "").strip()
        if not text:
            return []
        scored = [(match_score(text, it["name"]), it) for it in self.index()]
        hits = [dict(it, score=s, url=self.item_url(it["board_id"], it["id"])) for s, it in scored if s > 0]
        return sorted(hits, key=lambda x: (-x["score"], x["name"].lower()))[:limit]

    # ── One item ─────────────────────────────────────────────────────────────
    def item(self, item_id: str, max_age: float = 60.0) -> dict:
        item_id = str(item_id)
        with self._lock:
            hit = self._items.get(item_id)
            if hit and time.time() - hit[0] < max_age:
                return hit[1]
        data = self.client().query(
            "query ($id: [ID!]) { items(ids: $id) { id name url state updated_at board { id name } group { title } "
            "column_values { id type text column { title } } "
            "updates(limit: 3) { id text_body created_at creator { name } } } }", {"id": [item_id]})
        found = (data.get("items") or [None])[0]
        if not found:
            raise MondayError("That monday item no longer exists, or the token can't see it.")
        board = found.get("board") or {}
        out = {
            "id": str(found["id"]), "name": found["name"], "state": found.get("state"),
            "board_id": str(board.get("id") or ""), "board": board.get("name"),
            "group": (found.get("group") or {}).get("title"), "updated_at": found.get("updated_at"),
            "url": found.get("url") or self.item_url(board.get("id"), found["id"]),
            "columns": [{"title": (c.get("column") or {}).get("title") or c["id"], "type": c.get("type"), "text": c["text"]}
                        for c in found.get("column_values") or []
                        if c.get("type") not in _SKIP_TYPES and (c.get("text") or "").strip()],
            "updates": [{"text": (u.get("text_body") or "").strip()[:600], "by": (u.get("creator") or {}).get("name"),
                         "at": u.get("created_at")} for u in found.get("updates") or []],
        }
        with self._lock:
            self._items[item_id] = (time.time(), out)
        return out

    def forget(self, item_id: str | None = None) -> None:
        with self._lock:
            if item_id is None:
                self._items.clear()
                self._index = None
            else:
                self._items.pop(str(item_id), None)
