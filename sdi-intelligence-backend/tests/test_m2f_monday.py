"""monday.com linked to Monday2Friday projects, against a simulated monday GraphQL API.

Checks the panel's suggestions, linking and unlinking, what an item shows, the
messages when monday refuses or isn't set up, and that only read queries are
ever sent to monday.
"""
import json
import sys
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from m2f_fixtures import tracker, workspace_definition, write_workspace  # noqa: E402,F401
import auth  # noqa: E402
import m2f_routes  # noqa: E402
from m2f.help import HelpDesk  # noqa: E402
from m2f.links.monday import MondayClient, MondayLink, match_score  # noqa: E402
from m2f.service import Platform  # noqa: E402
from m2f.workspaces import Registry  # noqa: E402

KAY = {"name": "Kay Test", "email": "kay@example.com", "oid": "1", "kind": "user"}
W = "/api/m2f/w/test-ws"
SPEC = {"account": "wearesdipm", "workspace_ids": [6349011], "token_env": "TEST_MONDAY_TOKEN"}

BOARDS = [{"id": "111", "name": "Boots projects", "state": "active", "items_count": 4, "type": "board", "workspace_id": "6349011"},
          {"id": "222", "name": "Notes", "state": "active", "items_count": 0, "type": "document", "workspace_id": "6349011"}]
PAGE1 = [{"id": "901", "name": "Alpha display", "group": {"title": "Live"}},
         {"id": "902", "name": "Alpha display phase 2", "group": {"title": "Live"}},
         {"id": "903", "name": "Window refresh", "group": {"title": "Pipeline"}}]
PAGE2 = [{"id": "904", "name": "Gamma order install", "group": {"title": "Done"}}]
ITEM_901 = {"id": "901", "name": "Alpha display", "url": "https://wearesdipm.monday.com/boards/111/pulses/901", "state": "active",
            "updated_at": "2026-12-02T10:00:00Z", "board": {"id": "111", "name": "Boots projects"}, "group": {"title": "Live"},
            "column_values": [
                {"id": "name", "type": "name", "text": "Alpha display", "column": {"title": "Name"}},
                {"id": "status", "type": "status", "text": "Working on it", "column": {"title": "Status"}},
                {"id": "person", "type": "people", "text": "Chloe M", "column": {"title": "PM"}},
                {"id": "date4", "type": "date", "text": "2026-12-14", "column": {"title": "Install"}},
                {"id": "text", "type": "text", "text": "", "column": {"title": "Notes"}},
                {"id": "subitems", "type": "subtasks", "text": "3 subitems", "column": {"title": "Subitems"}}],
            "updates": [{"id": "1", "text_body": "Artwork signed off by Boots.", "created_at": "2026-12-01T09:00:00Z", "creator": {"name": "Chloe M"}}]}


class FakeMonday:
    """Answers the queries Monday2Friday sends, and remembers each one."""

    def __init__(self, status=200):
        self.sent, self.status = [], status

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.sent.append({"query": body["query"], "variables": body.get("variables"), "auth": request.headers.get("Authorization"),
                          "version": request.headers.get("API-Version")})
        if self.status != 200:
            return httpx.Response(self.status, json={"errors": [{"message": "Not authenticated"}]})
        q, v = body["query"], body.get("variables") or {}
        if "workspace_ids" in q:
            return httpx.Response(200, json={"data": {"boards": BOARDS}})
        if "next_items_page" in q:
            return httpx.Response(200, json={"data": {"next_items_page": {"cursor": None, "items": PAGE2}}})
        if "items_page" in q:
            return httpx.Response(200, json={"data": {"boards": [{"items_page": {"cursor": "c1", "items": PAGE1}}]}})
        if "items(ids" in q:
            return httpx.Response(200, json={"data": {"items": [ITEM_901] if v.get("id") == ["901"] else []}})
        return httpx.Response(200, json={"errors": [{"message": "unexpected query"}]})


def _app(tmp_path, monkeypatch, fake=None, links=None):
    monkeypatch.setattr(auth, "current_user", lambda request: KAY)
    write_workspace(tmp_path / "ws", workspace_definition(tmp_path / "tracker.xlsx", **({"links": links} if links is not None else {"links": {"monday": SPEC}})))
    platform = Platform(tmp_path / "data", Registry([tmp_path / "ws"]))
    m2f_routes.set_platform(platform, HelpDesk(tmp_path / "data"))
    if fake is not None:
        platform.workspace("test-ws")._monday = MondayLink(SPEC, client=MondayClient("tok-123", transport=httpx.MockTransport(fake)))
    app = FastAPI()
    app.include_router(m2f_routes.router)
    return TestClient(app)


@pytest.fixture
def setup(tracker, tmp_path, monkeypatch):
    fake = FakeMonday()
    client = _app(tmp_path, monkeypatch, fake)
    pid = next(p["pid"] for p in client.get(f"{W}/projects").json()["projects"] if p["name"] == "Alpha display")
    yield client, fake, pid
    m2f_routes.set_platform(None)


def test_names_are_matched_by_their_words():
    assert match_score("Alpha display", "Alpha display") == 1.0
    assert match_score("Alpha display", "alpha  DISPLAY phase 2") >= 0.6
    assert match_score("Alpha display", "Window refresh") == 0.0
    assert match_score("", "anything") == 0.0


def test_an_unlinked_project_is_offered_items_whose_names_match(setup):
    client, fake, pid = setup
    assert client.get(f"{W}/manifest").json()["monday"] is True
    m = client.get(f"{W}/projects/{pid}/monday").json()
    assert m["enabled"] and m["configured"] and m["link"] is None
    first = m["suggestions"][0]
    assert first["id"] == "901" and first["score"] == 1.0 and first["board"] == "Boots projects" and first["group"] == "Live"
    assert first["url"] == "https://wearesdipm.monday.com/boards/111/pulses/901"
    assert [s["id"] for s in m["suggestions"]] == ["901", "902"]          # "Window refresh" shares no words
    names = [i["name"] for i in client.get(f"{W}/monday/search?q=gamma install").json()["items"]]
    assert names == ["Gamma order install"]                              # found on the second page of items
    assert all(s["query"].lstrip().startswith("query") for s in fake.sent)   # read queries only, never a mutation
    assert {s["auth"] for s in fake.sent} == {"tok-123"} and {s["version"] for s in fake.sent} == {"2025-04"}


def test_linking_shows_the_items_board_columns_and_updates(setup):
    client, fake, pid = setup
    assert client.put(f"{W}/projects/{pid}/monday", json={"item_id": "abc"}).status_code == 400
    bad = client.put(f"{W}/projects/{pid}/monday", json={"item_id": "999"})
    assert bad.status_code == 502 and "no longer exists" in bad.json()["detail"]
    m = client.put(f"{W}/projects/{pid}/monday", json={"item_id": "901"}).json()
    assert m["link"]["ref"] == "901" and m["link"]["label"] == "Boots projects: Alpha display" and m["link"]["linked_by"] == "Kay Test"
    item = m["item"]
    assert item["url"].endswith("/boards/111/pulses/901") and item["group"] == "Live"
    assert [(c["title"], c["text"]) for c in item["columns"]] == [("Status", "Working on it"), ("PM", "Chloe M"), ("Install", "2026-12-14")]
    assert item["updates"][0] == {"text": "Artwork signed off by Boots.", "by": "Chloe M", "at": "2026-12-01T09:00:00Z"}
    row = next(p for p in client.get(f"{W}/projects").json()["projects"] if p["pid"] == pid)
    assert row["monday"] is True
    h = client.get(f"{W}/projects/{pid}/history").json()["history"]
    assert h[0]["field"] == "Linked to monday.com" and h[0]["new"] == "Boots projects: Alpha display"
    gone = client.delete(f"{W}/projects/{pid}/monday").json()
    assert gone["link"] is None and gone["suggestions"]
    assert client.get(f"{W}/projects/{pid}/history").json()["history"][0]["field"] == "Unlinked from monday.com"


def test_a_refused_token_is_said_plainly(tracker, tmp_path, monkeypatch):
    client = _app(tmp_path, monkeypatch, FakeMonday(status=401))
    pid = next(p["pid"] for p in client.get(f"{W}/projects").json()["projects"] if p["name"] == "Alpha display")
    m = client.get(f"{W}/projects/{pid}/monday").json()
    assert m["configured"] and "refused the API token" in m["error"]
    m2f_routes.set_platform(None)


def test_without_a_token_the_panel_says_monday_isnt_connected(tracker, tmp_path, monkeypatch):
    monkeypatch.delenv("TEST_MONDAY_TOKEN", raising=False)
    client = _app(tmp_path, monkeypatch)
    pid = next(p["pid"] for p in client.get(f"{W}/projects").json()["projects"] if p["name"] == "Alpha display")
    m = client.get(f"{W}/projects/{pid}/monday").json()
    assert m["enabled"] and not m["configured"] and "TEST_MONDAY_TOKEN" in m["error"]
    m2f_routes.set_platform(None)


def test_a_workspace_without_monday_has_no_monday_panel(tracker, tmp_path, monkeypatch):
    client = _app(tmp_path, monkeypatch, links={})
    pid = next(p["pid"] for p in client.get(f"{W}/projects").json()["projects"] if p["name"] == "Alpha display")
    assert client.get(f"{W}/projects/{pid}/monday").json() == {"enabled": False}
    assert client.get(f"{W}/monday/search?q=x").status_code == 404
    assert client.get(f"{W}/manifest").json()["monday"] is False
    m2f_routes.set_platform(None)


@pytest.mark.parametrize("links, message", [({"jira": {}}, "unknown link 'jira'"), ({"monday": {"account": "x"}}, "needs 'workspace_ids'")])
def test_bad_link_settings_are_reported(tracker, tmp_path, links, message):
    write_workspace(tmp_path / "ws", workspace_definition(tracker, links=links))
    reg = Registry([tmp_path / "ws"])
    assert not reg.workspaces and message in reg.errors[0]
