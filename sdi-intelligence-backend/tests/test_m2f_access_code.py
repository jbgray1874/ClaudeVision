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


def _server_sets(code=None):
    """What add_live_orders_to_portal.py --m2f-passcode does on the server: write _access.json in the data folder."""
    return m2f_routes.access().set(code, "James Gray (on the server)")


def test_once_set_everything_is_shut_until_the_code_is_typed(setup):
    new, _ = setup
    code = _server_sets()
    assert new().get("/api/m2f/access").json()["set_by"] == "James Gray (on the server)"
    kayleigh = new()                                                              # a browser without the code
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


def test_a_word_passcode_from_the_server_works_typed_any_way(setup):
    new, _ = setup
    _server_sets("amber-apple-arrow-42")                                          # the style the server command makes
    c = new()
    assert c.post("/api/m2f/unlock", json={"code": "Amber Apple Arrow 42"}).json() == {"unlocked": True}
    assert c.get(f"{W}/dashboard").status_code == 200


def test_signed_in_people_and_machines_are_not_asked(setup):
    new, who = setup
    _server_sets()
    who["user"] = KAY
    assert new().get(f"{W}/dashboard").status_code == 200
    who["user"] = MACHINE
    assert new().post("/mcp/m2f", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).status_code == 200


def test_guessing_is_limited(setup):
    new, _ = setup
    _server_sets("RIGHT-CODE-1234")
    c = new()
    for _ in range(8):
        assert c.post("/api/m2f/unlock", json={"code": "NOPE-NOPE-NOPE"}).status_code == 401
    assert c.post("/api/m2f/unlock", json={"code": "RIGHT-CODE-1234"}).status_code == 429


def test_a_new_code_signs_everyone_out_and_off_opens_it_again(setup):
    new, _ = setup
    kay = new()
    first = _server_sets()
    kay.post("/api/m2f/unlock", json={"code": first})
    assert kay.get(f"{W}/dashboard").status_code == 200
    _server_sets("SECOND-CODE-99")
    assert kay.get(f"{W}/dashboard").status_code == 403                          # old pass no longer works
    m2f_routes.access().turn_off()                                                # _access.json deleted on the server
    assert new().get(f"{W}/dashboard").status_code == 200


def test_the_page_can_never_set_change_or_turn_off_the_code(setup, monkeypatch):
    """6 Dec: on the office link everyone counted as an admin, so anyone with the code could change it or turn it off."""
    new, who = setup
    c = new()
    r = c.post("/api/m2f/access", json={})                                        # open, nobody signed in
    assert r.status_code == 403 and "--m2f-passcode" in r.json()["detail"]
    assert not m2f_routes.access().configured()
    code = _server_sets()
    c.post("/api/m2f/unlock", json={"code": code})                                # unlocked with the code
    assert c.post("/api/m2f/access", json={"off": True}).status_code == 403
    assert c.post("/api/m2f/access", json={"code": "MY-OWN-CODE-1"}).status_code == 403
    assert c.get("/api/m2f/access").json()["can_manage"] is False
    monkeypatch.setenv("M2F_ADMINS", "kay@example.com")
    who["user"] = KAY                                                             # even a signed-in admin
    assert new().post("/api/m2f/access", json={"off": True}).status_code == 403
    assert m2f_routes.access().check(code)                                        # still the server's code
