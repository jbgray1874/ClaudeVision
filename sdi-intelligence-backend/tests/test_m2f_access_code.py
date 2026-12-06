"""The Monday2Friday access code: confidential data stays shut on the office link until the code is typed."""
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from m2f_fixtures import tracker, workspace_definition, write_workspace  # noqa: E402,F401
import auth  # noqa: E402
import m2f_routes  # noqa: E402
from m2f.access import AccessCode, normalise  # noqa: E402
from m2f.help import HelpDesk  # noqa: E402
from m2f.service import Platform  # noqa: E402
from m2f.workspaces import Registry  # noqa: E402

OFFICE = {"name": "Office network (not signed in)", "email": "", "oid": "", "kind": "anonymous"}
KAY = {"name": "Kay Test", "email": "kay@example.com", "oid": "1", "kind": "user"}
MACHINE = {"name": "Service account (X-SDI-Key)", "email": "", "oid": "", "kind": "machine"}
W = "/api/m2f/w/test-ws"


@pytest.fixture
def setup(tracker, tmp_path, monkeypatch):
    who = {"user": OFFICE}
    monkeypatch.setattr(auth, "current_user", lambda request: who["user"])
    monkeypatch.delenv("M2F_ADMINS", raising=False)
    write_workspace(tmp_path / "ws", workspace_definition(tracker))
    m2f_routes.set_platform(Platform(tmp_path / "data", Registry([tmp_path / "ws"])), HelpDesk(tmp_path / "data"))
    app = FastAPI()
    app.include_router(m2f_routes.router)
    yield (lambda: TestClient(app)), who
    m2f_routes.set_platform(None)


def test_codes_ignore_case_spaces_and_dashes(tmp_path):
    a = AccessCode(tmp_path)
    code = a.set(None, "James")
    assert len(normalise(code)) == 12 and a.check(code.lower().replace("-", " ")) and not a.check("WRONG-CODE-0000")
    with pytest.raises(ValueError):
        a.set("short", "James")
    assert "hash" in (tmp_path / "_access.json").read_text() and normalise(code) not in (tmp_path / "_access.json").read_text()


def test_with_no_code_monday2friday_is_open_as_before(setup):
    new, _ = setup
    c = new()
    assert c.get(f"{W}/dashboard?asof=2026-10").status_code == 200
    assert "Monday2Friday is private" not in c.get("/m2f").text
    assert c.get("/api/m2f/access").json()["configured"] is False


def test_once_set_everything_is_shut_until_the_code_is_typed(setup):
    new, _ = setup
    james = new()
    r = james.post("/api/m2f/access", json={"by": "James"})
    code = r.json()["code"]
    assert r.json()["configured"] and r.json()["set_by"] == "James"
    assert james.get(f"{W}/dashboard").status_code == 200                       # the one who set it stays in
    kayleigh = new()                                                              # another browser
    assert kayleigh.get(f"{W}/dashboard").json()["detail"] == "ACCESS_CODE_REQUIRED"
    assert kayleigh.get(f"{W}/projects").status_code == 403
    assert kayleigh.get("/api/m2f/invoicing").status_code == 403
    assert kayleigh.get("/api/m2f/workspaces").status_code == 403
    assert kayleigh.post("/mcp/m2f", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).status_code == 403
    for page in ("/m2f", "/m2f/invoicing", "/m2f/guide", "/m2f/architecture"):
        assert "Monday2Friday is private" in kayleigh.get(page).text
    assert kayleigh.post("/api/m2f/unlock", json={"code": "WRONG-WRONG"}).status_code == 401
    assert kayleigh.post("/api/m2f/unlock", json={"code": code.lower()}).json() == {"unlocked": True}
    assert kayleigh.get(f"{W}/dashboard").status_code == 200
    assert "Monday2Friday is private" not in kayleigh.get("/m2f").text
    assert kayleigh.get("/api/m2f/access").json()["locked"] is False
    kayleigh.get("/m2f/lock", follow_redirects=False)                             # Lock asks again
    assert kayleigh.get(f"{W}/dashboard").status_code == 403


def test_signed_in_people_and_machines_are_not_asked(setup):
    new, who = setup
    new().post("/api/m2f/access", json={})
    who["user"] = KAY
    assert new().get(f"{W}/dashboard").status_code == 200
    who["user"] = MACHINE
    assert new().post("/mcp/m2f", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).status_code == 200


def test_guessing_is_limited(setup):
    new, _ = setup
    new().post("/api/m2f/access", json={"code": "RIGHT-CODE-1234"})
    c = new()
    for _ in range(8):
        assert c.post("/api/m2f/unlock", json={"code": "NOPE-NOPE-NOPE"}).status_code == 401
    assert c.post("/api/m2f/unlock", json={"code": "RIGHT-CODE-1234"}).status_code == 429


def test_a_new_code_signs_everyone_out_and_off_opens_it_again(setup):
    new, _ = setup
    james, kay = new(), new()
    first = james.post("/api/m2f/access", json={}).json()["code"]
    kay.post("/api/m2f/unlock", json={"code": first})
    assert kay.get(f"{W}/dashboard").status_code == 200
    james.post("/api/m2f/access", json={"code": "SECOND-CODE-99"})
    assert kay.get(f"{W}/dashboard").status_code == 403                          # old pass no longer works
    assert james.get(f"{W}/dashboard").status_code == 200
    assert kay.post("/api/m2f/access", json={"off": True}).status_code == 403     # locked people can't change it
    james.post("/api/m2f/access", json={"off": True})
    assert new().get(f"{W}/dashboard").status_code == 200


def test_only_admins_set_the_code(setup, monkeypatch):
    new, who = setup
    monkeypatch.setenv("M2F_ADMINS", "boss@example.com")
    who["user"] = KAY
    assert new().post("/api/m2f/access", json={}).status_code == 403
