"""Tests for the Monday2Friday platform and its API, on the synthetic tracker.

A test workspace definition (m2f_fixtures.workspace_definition) is written to a
temporary folder, so these tests exercise the same path a real team takes:
definition -> registry -> connector -> workspace -> API.
"""
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import openpyxl
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from m2f_fixtures import tracker, workspace_definition, write_workspace  # noqa: E402,F401  (pytest fixture)
import auth  # noqa: E402
import m2f_routes  # noqa: E402
from m2f.connectors.mcp_source import McpConnector  # noqa: E402
from m2f.help import HelpDesk  # noqa: E402
from m2f.service import Platform, describe  # noqa: E402
from m2f.workspaces import Registry  # noqa: E402

KAY = {"name": "Kay Test", "email": "kay@example.com", "oid": "1", "kind": "user"}
SAM = {"name": "Sam Other", "email": "sam@example.com", "oid": "2", "kind": "user"}
W = "/api/m2f/w/test-ws"


def _signed_in(monkeypatch, who=KAY):
    monkeypatch.setattr(auth, "current_user", lambda request: who)


def _app(folder, root, helpdesk=None):
    m2f_routes.set_platform(Platform(root, Registry([folder])), helpdesk or HelpDesk(root))
    app = FastAPI()
    app.include_router(m2f_routes.router)
    return TestClient(app)


@pytest.fixture
def client(tracker, tmp_path, monkeypatch):
    _signed_in(monkeypatch)
    monkeypatch.delenv("M2F_ADMINS", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    write_workspace(tmp_path / "ws", workspace_definition(tracker))
    yield _app(tmp_path / "ws", tmp_path / "data")
    m2f_routes.set_platform(None)


def _edit_tracker(path, changes):
    wb = openpyxl.load_workbook(path)
    ws = wb["Current -Boots"]
    for cell, value in changes.items():
        ws[cell] = value
    wb.save(path)
    st = os.stat(path)
    os.utime(path, (st.st_atime, st.st_mtime + 5))


def _pid(client, name):
    return next(p["pid"] for p in client.get(f"{W}/projects").json()["projects"] if p["name"] == name)


# ── Workspaces and the menu ─────────────────────────────────────────────────
def test_workspaces_are_listed_and_the_menu_comes_from_the_definition(client):
    data = client.get("/api/m2f/workspaces").json()
    assert [w["id"] for w in data["workspaces"]] == ["test-ws"] and data["signed_in"]
    m = client.get(f"{W}/manifest").json()
    assert m["owner"] == "Kay" and m["is_admin"] and m["open_questions"] == 4
    assert [x["id"] for x in m["modules"]][:3] == ["dashboard", "review", "variations"]
    assert m["modules"][-1] == {"id": "estimating", "kind": "link", "title": "SDI Estimating",
                                "url": "/estimating", "group": "More", "needs": []}


def test_status_reports_the_source(client):
    s = client.get(f"{W}/status").json()
    assert s["ready"] and s["source"] == "tracker.xlsx" and s["kind"] == "excel_tracker"
    assert s["summary"]["projects"] == 4 and s["workspace"]["id"] == "test-ws"


def test_an_unknown_workspace_is_404(client):
    assert client.get("/api/m2f/w/nope/dashboard").status_code == 404


# ── Access ──────────────────────────────────────────────────────────────────
def test_allow_list_hides_a_workspace_from_others(tracker, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_ALLOW", "kay@example.com")
    write_workspace(tmp_path / "ws", workspace_definition(tracker, access={"allow": "env:TEST_ALLOW"}))
    c = _app(tmp_path / "ws", tmp_path / "data")
    _signed_in(monkeypatch, SAM)
    assert c.get("/api/m2f/workspaces").json()["workspaces"] == []
    assert c.get(f"{W}/dashboard").status_code == 404
    _signed_in(monkeypatch, KAY)
    assert c.get(f"{W}/dashboard").status_code == 200
    m2f_routes.set_platform(None)


def test_domain_allow_and_named_admins(tracker, tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_ADMINS", "kay@example.com")
    write_workspace(tmp_path / "ws", workspace_definition(tracker, access={"allow": "@example.com", "admins": "env:TEST_ADMINS"}))
    c = _app(tmp_path / "ws", tmp_path / "data")
    _signed_in(monkeypatch, SAM)
    assert c.get(f"{W}/manifest").json()["is_admin"] is False
    assert c.post(f"{W}/freezes", json={"label": "x"}).status_code == 403
    assert c.put(f"{W}/questions/credit_limits", json={"choice": "yes"}).status_code == 403
    assert c.put(f"{W}/assignments", json={"kind": "account_am", "subject": "Boots", "person": "Sam"}).status_code == 403
    assert c.post(f"{W}/variations", json={"title": "Extra artwork"}).status_code == 201   # members can log variations
    _signed_in(monkeypatch, KAY)
    assert c.post(f"{W}/freezes", json={"label": "x"}).status_code == 200
    m2f_routes.set_platform(None)


def test_sign_in_is_required(client, monkeypatch):
    _signed_in(monkeypatch, None)
    assert client.get(f"{W}/status").status_code == 401
    assert client.post("/mcp/m2f", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 401
    page = client.get("/m2f", follow_redirects=False)
    assert page.status_code == 302 and page.headers["location"].startswith("/auth/login?next=")


def test_changes_are_recorded_under_the_signed_in_name(client):
    freeze = client.post(f"{W}/freezes", json={"label": "Week 1", "by": "Someone else"}).json()
    assert freeze["frozen_by"] == "Kay Test"
    client.put(f"{W}/questions/credit_limits", json={"choice": "yes", "by": "Someone else"})
    q = {x["id"]: x for x in client.get(f"{W}/questions").json()["questions"]}
    assert q["credit_limits"]["decision"]["decided_by"] == "Kay Test"


def test_typed_name_stands_in_only_when_nobody_is_signed_in(client, monkeypatch):
    _signed_in(monkeypatch, {"name": "Office network (not signed in)", "email": "", "oid": "", "kind": "anonymous"})
    assert client.post(f"{W}/freezes", json={"label": "Week 1", "by": "James"}).json()["frozen_by"] == "James"


# ── Screens ─────────────────────────────────────────────────────────────────
def test_dashboard_cards_and_accounts(client):
    d = client.get(f"{W}/dashboard?asof=2026-10").json()
    assert d["periods"]["this_label"] == "Oct 2026" and d["periods"]["year_label"] == "FY26"
    assert d["cards"]["this_month"]["total"] == "100.00"
    assert d["cards"]["this_month"]["by_status"]["Risk"] == "100.00"
    assert d["cards"]["next_month"]["by_status"]["TBC"] == "1200.50"
    assert d["cards"]["full_year"]["total"] == "1600.50"
    assert d["cards"]["full_year"]["by_status"]["Unclassified"] == "300.00"
    assert {a["account"] for a in d["accounts"]} == {"Boots UK"}
    assert d["needs_decision"][0]["project"] == "Alpha display"


def test_risk_statuses_come_from_the_definition(tracker, tmp_path, monkeypatch):
    _signed_in(monkeypatch)
    write_workspace(tmp_path / "ws", workspace_definition(tracker, statuses={"order": ["Invoiced"], "risk": []}))
    c = _app(tmp_path / "ws", tmp_path / "data")
    d = c.get(f"{W}/dashboard?asof=2026-10").json()
    assert d["needs_decision"] == []
    # the definition's order first, then any other status the source used, then Unclassified
    assert list(d["cards"]["this_month"]["by_status"]) == ["Invoiced", "Confirmed", "Risk", "TBC", "Unclassified"]
    m2f_routes.set_platform(None)


def test_bad_month_is_rejected(client):
    assert client.get(f"{W}/dashboard?asof=Nov").status_code == 422


def test_pm_overview_hides_hidden_rows_and_follows_aliases(client):
    pm = client.get(f"{W}/pm/Conor?asof=2026-10").json()
    assert [p["name"] for p in pm["projects"]] == ["Alpha display"]
    assert pm["hidden_projects"] == 1 and pm["projects"][0]["at_risk"]
    client.put(f"{W}/assignments", json={"kind": "alias", "subject": "conor", "person": "Conor Smith"})
    assert client.get(f"{W}/pm/Conor Smith").json()["counts"]["live"] == 1


def test_account_owner_drives_the_am_workspace(client):
    client.put(f"{W}/assignments", json={"kind": "account_am", "subject": "Boots", "person": "Kayleigh"})
    am = client.get(f"{W}/am/Kayleigh?asof=2026-10").json()
    assert am["accounts"] == ["Boots"] and am["cards"]["this_month"]["total"] == "100.00"
    assert {p["name"] for p in am["projects"]} == {"Alpha display", "12345", "Gamma order"}


def test_weekly_review_shows_what_moved_since_the_freeze(client, tracker):
    freeze = client.post(f"{W}/freezes", json={"label": "Week 1"}).json()
    _edit_tracker(tracker, {"D3": None, "E3": 100})
    r = client.get(f"{W}/review/{freeze['id']}?asof=2026-10").json()
    alpha = next(m for m in r["movements"] if m["project"] == "Alpha display")
    assert alpha["summary"] == "£100 moved from Oct 2026 to Nov 2026"
    assert r["compare"]["this_month"] == {"label": "Oct 2026", "at_freeze": "100.00", "now": "0.00", "change": "-100.00"}
    client.put(f"{W}/review/{freeze['id']}/notes/{alpha['pid']}", json={"reason": "Retailer moved install"})
    again = client.get(f"{W}/review/{freeze['id']}").json()
    assert next(m for m in again["movements"] if m["pid"] == alpha["pid"])["reason"] == "Retailer moved install"
    assert client.get(f"{W}/review/99").status_code == 404


def test_variations_register(client):
    pid = _pid(client, "Alpha display")
    assert client.post(f"{W}/variations", json={"pid": pid}).status_code == 400
    assert client.post(f"{W}/variations", json={"title": "x", "approval_status": "Maybe"}).status_code == 400
    v = client.post(f"{W}/variations", json={"title": "Extra install night", "pid": pid, "approval_status": "Decision needed"}).json()
    assert v["project"] == "Alpha display" and v["account"] == "Boots UK"
    assert client.patch(f"{W}/variations/{v['id']}", json={"approval_status": "Approved"}).json()["approval_status"] == "Approved"
    assert client.get(f"{W}/variations?open_only=true").json()["variations"] == []


def test_questions_carry_evidence_and_relabel_the_boards(client):
    q = {x["id"]: x for x in client.get(f"{W}/questions").json()["questions"]}
    assert q["status_mapping"]["evidence"][0].startswith("Invoiced:") or q["status_mapping"]["evidence"]
    assert any(e.startswith("#00B0F0") for e in q["colours"]["evidence"])
    assert any("F5" in e for e in q["outside"]["evidence"])
    assert client.put(f"{W}/questions/status_mapping", json={"choice": "maybe"}).status_code == 400
    client.put(f"{W}/questions/status_mapping", json={"choice": "yes", "answer": "Agreed"})
    labels = client.get(f"{W}/dashboard").json()["labels"]
    assert labels["Confirmed"] == "PO received" and labels["TBC"] == "Awaiting PO"
    assert client.put(f"{W}/questions/nope", json={}).status_code == 404


def test_roadmap_comes_from_the_definition(client):
    assert client.get(f"{W}/roadmap").json()["roadmap"][0]["title"] == "Finance queue"


def test_upload_replaces_the_source(tracker, tmp_path, monkeypatch):
    _signed_in(monkeypatch)
    definition = workspace_definition(tracker)
    definition["connector"] = dict(definition["connector"], path="env:NOT_SET_ANYWHERE")
    write_workspace(tmp_path / "ws", definition)
    c = _app(tmp_path / "ws", tmp_path / "data")
    assert c.get(f"{W}/dashboard").status_code == 409
    assert c.put(f"{W}/tracker", content=b"not a workbook").status_code == 400
    s = c.put(f"{W}/tracker", content=tracker.read_bytes()).json()
    assert s["ready"] and s["source_kind"] == "uploaded"
    m2f_routes.set_platform(None)


def test_workspaces_keep_separate_stores(tracker, tmp_path, monkeypatch):
    _signed_in(monkeypatch)
    write_workspace(tmp_path / "ws", workspace_definition(tracker))
    write_workspace(tmp_path / "ws", workspace_definition(tracker, id="second-ws", name="Second team"))
    c = _app(tmp_path / "ws", tmp_path / "data")
    c.post(f"{W}/freezes", json={"label": "Only here"})
    assert len(c.get(f"{W}/freezes").json()["freezes"]) == 1
    assert c.get("/api/m2f/w/second-ws/freezes").json()["freezes"] == []
    m2f_routes.set_platform(None)


# ── Definitions are checked ─────────────────────────────────────────────────
@pytest.mark.parametrize("change, message", [
    ({"modules": ["dashboard", "nope"]}, "unknown module"),
    ({"modules": [{"id": "x", "kind": "link", "title": "X", "url": "javascript:alert(1)"}]}, "must start with"),
    ({"connector": {"kind": "carrier-pigeon"}}, "unknown connector kind"),
    ({"questions": [{"id": "q", "question": "?", "evidence": [{"type": "astrology"}]}]}, "unknown evidence type"),
    ({"surprise": True}, "unknown setting"),
    ({"id": "Bad Id"}, "lower-case"),
])
def test_bad_definitions_are_reported_not_loaded(tracker, tmp_path, change, message):
    write_workspace(tmp_path / "ws", workspace_definition(tracker, **change) | ({"id": "bad"} if "id" not in change else {}))
    reg = Registry([tmp_path / "ws"])
    assert reg.workspaces == {} and message in reg.errors[0]


def test_reload_picks_up_a_new_team(client, tracker, tmp_path):
    write_workspace(tmp_path / "ws", workspace_definition(tracker, id="new-team", name="New team"))
    r = client.post("/api/m2f/admin/reload").json()
    assert r["workspaces"] == ["new-team", "test-ws"] and r["errors"] == []


def test_the_boots_definition_in_the_repo_loads():
    from m2f.workspaces import BUILT_IN
    reg = Registry([BUILT_IN])
    assert reg.errors == [] and "boots-account-team" in reg.workspaces
    boots = reg.get("boots-account-team")
    assert boots.owner == "Kayleigh" and len(boots.questions) == 11


# ── Help ────────────────────────────────────────────────────────────────────
def test_help_guide_and_faq_search(client):
    g = client.get("/api/m2f/help/guide").json()
    assert g["sections"] and g["ai_available"] is False
    hits = client.get("/api/m2f/help/faq?q=how do I freeze the forecast").json()["faq"]
    assert hits[0]["id"] == "freeze"
    assert len(client.get("/api/m2f/help/faq").json()["faq"]) > 10


def test_asking_without_ai_returns_the_closest_faq_and_logs_it(client):
    r = client.post("/api/m2f/help/ask", json={"question": "How do I log a variation?"}).json()
    assert r["source"] == "faq" and "Variations" in r["answer"] and r["related"][0]["id"] == "variation"
    r2 = client.post("/api/m2f/help/ask", json={"question": "zzqx flibber"}).json()
    assert r2["source"] == "none" and r2["answer"] is None and "admins" in r2["note"]
    client.post("/api/m2f/help/feedback", json={"id": r["id"], "helpful": False})
    log = client.get("/api/m2f/help/log?open_only=true").json()["questions"]
    assert {q["question"] for q in log} == {"How do I log a variation?", "zzqx flibber"}
    assert client.post("/api/m2f/help/ask", json={"question": "   "}).status_code == 400


class _FakeClaude:
    """Stands in for anthropic.Anthropic(): records the request, returns a fixed structured answer."""

    def __init__(self, payload):
        self.payload, self.calls = payload, []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(stop_reason="end_turn",
                               content=[SimpleNamespace(type="text", text=json.dumps(self.payload))])


def test_asking_with_ai_answers_from_the_guide_only(tracker, tmp_path, monkeypatch):
    _signed_in(monkeypatch)
    write_workspace(tmp_path / "ws", workspace_definition(tracker))
    fake = _FakeClaude({"answer": "Open Weekly review and click Freeze forecast now.", "covered": True, "faq_ids": ["freeze", "made-up"]})
    c = _app(tmp_path / "ws", tmp_path / "data", HelpDesk(tmp_path / "data", client=fake))
    r = c.post("/api/m2f/help/ask", json={"question": "how do I freeze", "workspace": "test-ws"}).json()
    assert r["source"] == "ai" and r["covered"] and r["answer"].startswith("Open Weekly review")
    assert [f["id"] for f in r["related"]][0] == "freeze"                 # unknown ids are dropped
    call = fake.calls[0]
    assert call["output_config"]["format"]["type"] == "json_schema" and call["model"] == "claude-opus-5-5"
    assert "<guide>" in call["system"] and "Test team" in call["messages"][0]["content"]
    assert "Alpha display" not in json.dumps(call)                         # no workspace data is sent
    m2f_routes.set_platform(None)


# ── MCP server ──────────────────────────────────────────────────────────────
def _rpc(client, method, params=None, mid=1):
    return client.post("/mcp/m2f", json={"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}})


def test_mcp_server_initialises_and_lists_read_only_tools(client):
    init = _rpc(client, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t"}}).json()
    assert init["result"]["protocolVersion"] == "2025-06-18" and "tools" in init["result"]["capabilities"]
    assert client.post("/mcp/m2f", json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code == 202
    tools = _rpc(client, "tools/list").json()["result"]["tools"]
    assert {t["name"] for t in tools} >= {"list_workspaces", "get_dashboard", "get_weekly_review", "search_help"}
    assert all(t["annotations"]["readOnlyHint"] for t in tools)
    assert _rpc(client, "nope").json()["error"]["code"] == -32601
    assert client.get("/mcp/m2f").status_code == 405


def test_mcp_tools_read_the_workspace(client):
    call = lambda name, args: _rpc(client, "tools/call", {"name": name, "arguments": args}).json()["result"]
    assert call("list_workspaces", {})["structuredContent"]["workspaces"][0]["id"] == "test-ws"
    dash = call("get_dashboard", {"workspace": "test-ws", "asof": "2026-10"})
    assert dash["isError"] is False and dash["structuredContent"]["cards"]["this_month"]["total"] == "100.00"
    projects = call("list_projects", {"workspace": "test-ws", "query": "alpha"})["structuredContent"]
    assert projects["count"] == 1
    assert call("get_weekly_review", {"workspace": "test-ws"})["isError"] is True      # no freeze yet
    assert call("get_dashboard", {"workspace": "someone-elses"})["isError"] is True
    assert call("search_help", {"question": "freeze"})["structuredContent"]["matches"][0]["id"] == "freeze"


# ── MCP connector ───────────────────────────────────────────────────────────
def _fake_mcp_server(payload, seen):
    """An in-process MCP server: initialize, then one tool returning `payload`."""
    def handler(request):
        msg = json.loads(request.content)
        seen.append((msg.get("method"), request.headers.get("authorization"), request.headers.get("mcp-session-id")))
        if "id" not in msg:
            return httpx.Response(202)
        if msg["method"] == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": msg["id"], "result": {
                "protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "fake"}}},
                headers={"Mcp-Session-Id": "s1"})
        body = "data: " + json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {
            "content": [{"type": "text", "text": json.dumps(payload)}]}}) + "\n\n"
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})
    return httpx.MockTransport(handler)


def test_mcp_connector_feeds_a_workspace(tmp_path, monkeypatch):
    _signed_in(monkeypatch)
    monkeypatch.setenv("TEST_MCP_TOKEN", "t0k")
    payload = {
        "projects": [{"OrderNo": "SO-1", "Title": "Wall bay", "account": "Boots UK", "pm": "Conor", "stage": "Production"},
                     {"OrderNo": "", "Title": "No key"}],
        "forecast": [{"OrderNo": "SO-1", "period": "2026-10", "amount": "1,500.00", "status": "Confirmed"},
                     {"OrderNo": "SO-1", "period": "Oct", "amount": 5},
                     {"OrderNo": "SO-9", "period": "2026-10", "amount": 5}],
        "accounts": [{"name": "Boots UK", "parent": "Boots"}],
    }
    seen = []
    monkeypatch.setattr(McpConnector, "transport", _fake_mcp_server(payload, seen))
    write_workspace(tmp_path / "ws", {
        "id": "sage-ws", "name": "Sage team",
        "connector": {"kind": "mcp", "url": "https://sage.example/mcp", "tool": "account_forecast",
                      "auth_env": "TEST_MCP_TOKEN",
                      "fields": {"projects": {"key": "OrderNo", "name": "Title"}, "forecast": {"project_key": "OrderNo"}}},
        "statuses": {"order": ["Confirmed"]}})
    c = _app(tmp_path / "ws", tmp_path / "data")
    d = c.get("/api/m2f/w/sage-ws/dashboard?asof=2026-10").json()
    assert d["cards"]["this_month"]["by_status"]["Confirmed"] == "1500.00"
    assert d["accounts"][0]["parent"] == "Boots"
    codes = [i["code"] for i in c.get("/api/m2f/w/sage-ws/issues").json()["issues"]]
    assert sorted(codes) == ["forecast_orphan", "period_unreadable", "record_incomplete"]
    assert seen[0] == ("initialize", "Bearer t0k", None) and seen[-1][2] == "s1"
    assert c.get("/api/m2f/w/sage-ws/status").json()["kind"] == "mcp"
    m2f_routes.set_platform(None)


def test_mcp_connector_without_its_token_says_so(tmp_path, monkeypatch):
    _signed_in(monkeypatch)
    monkeypatch.delenv("TEST_MCP_TOKEN", raising=False)
    write_workspace(tmp_path / "ws", {"id": "sage-ws", "name": "Sage team",
                                      "connector": {"kind": "mcp", "url": "https://sage.example/mcp",
                                                    "tool": "t", "auth_env": "TEST_MCP_TOKEN"}})
    c = _app(tmp_path / "ws", tmp_path / "data")
    r = c.get("/api/m2f/w/sage-ws/dashboard")
    assert r.status_code == 409 and "TEST_MCP_TOKEN is not set" in r.json()["detail"]
    m2f_routes.set_platform(None)


# ── Pages and helpers ───────────────────────────────────────────────────────
def test_pages_are_served(client):
    for path in ("/m2f", "/m2f/architecture", "/m2f/guide"):
        r = client.get(path)
        assert r.status_code == 200 and "text/html" in r.headers["content-type"], path


def test_describe_movements():
    def c(label, before, after, sb=None, sa=None):
        return {"label": label, "before": before, "after": after, "status_before": sb, "status_after": sa}
    assert describe([c("Mar 2027", "20000", "0"), c("Apr 2027", "0", "20000")]) == "£20,000 moved from Mar 2027 to Apr 2027"
    assert describe([c("Mar 2027", "0", "500")]) == "£500 added in Mar 2027"
    assert describe([c("Mar 2027", "500", "0")]) == "£500 removed from Mar 2027"
    assert describe([c("Mar 2027", "500", "500", "TBC", "Confirmed")]) == "Mar 2027 TBC to Confirmed"


# ── Import and export ───────────────────────────────────────────────────────
def test_export_to_excel_holds_everything(client, tracker):
    import io
    client.post(f"{W}/freezes", json={"label": "Week 1"})
    client.post(f"{W}/variations", json={"title": "=HYPERLINK(\"http://x\")", "sell_value": "1700"})
    client.put(f"{W}/questions/credit_limits", json={"choice": "yes", "answer": "From Sage"})
    r = client.get(f"{W}/export.xlsx?asof=2026-10")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["About", "Projects", "Forecast", "Variations", "Moved since freeze",
                             "Open questions", "Flagged on import"]
    projects = list(wb["Projects"].iter_rows(values_only=True))
    header = projects[0]
    assert header[:2] == ("Project", "Account") and "Oct 2026" in header and header[-1] == "Total"
    alpha = next(row for row in projects if row[0] == "Alpha display")
    assert alpha[header.index("Oct 2026")] == 100 and alpha[header.index("PO")] == "4100000001"
    variation = list(wb["Variations"].iter_rows(values_only=True))[1]
    assert variation[0] == '=HYPERLINK("http://x")' and wb["Variations"]["A2"].data_type == "s"   # text, never a formula
    answers = {row[1]: row[2] for row in wb["Open questions"].iter_rows(min_row=2, values_only=True)}
    assert answers["Credit limits from Sage?"] == "yes"


def test_import_only_workspace_asks_for_a_spreadsheet(tracker, tmp_path, monkeypatch):
    _signed_in(monkeypatch)
    definition = workspace_definition(tracker)
    definition["connector"] = {k: v for k, v in definition["connector"].items() if k != "path"}
    write_workspace(tmp_path / "ws", definition)
    c = _app(tmp_path / "ws", tmp_path / "data")
    r = c.get(f"{W}/dashboard")
    assert r.status_code == 409 and "No spreadsheet has been imported yet" in r.json()["detail"]
    assert c.put(f"{W}/tracker", content=tracker.read_bytes()).json()["ready"]
    assert c.get(f"{W}/dashboard?asof=2026-10").json()["cards"]["this_month"]["total"] == "100.00"
    m2f_routes.set_platform(None)


# ── Monday2Friday as the master ─────────────────────────────────────────────
def _adopt(client):
    r = client.post(f"{W}/adopt", json={"confirm": True})
    assert r.status_code == 200, r.text
    return r.json()


def test_nothing_is_edited_until_monday2friday_is_the_master(client):
    pid = _pid(client, "Alpha display")
    assert client.get(f"{W}/manifest").json()["mode"] == "source"
    assert client.patch(f"{W}/projects/{pid}", json={"next_step": "x"}).status_code == 409
    assert client.put(f"{W}/projects/{pid}/forecast", json={"period": "2026-10", "amount": 5}).status_code == 409
    assert client.post(f"{W}/adopt", json={}).status_code == 400          # needs confirm


def test_adopting_keeps_every_figure_and_everything_already_entered(client, tracker):
    freeze = client.post(f"{W}/freezes", json={"label": "Week 1"}).json()
    before = client.get(f"{W}/dashboard?asof=2026-10").json()
    pid = _pid(client, "Alpha display")
    client.post(f"{W}/variations", json={"title": "Extra night", "pid": pid})
    info = _adopt(client)
    assert info["adopted_by"] == "Kay Test" and info["adopted_from"] == "tracker.xlsx"
    assert client.get(f"{W}/dashboard?asof=2026-10").json() == before
    m = client.get(f"{W}/manifest").json()
    assert m["mode"] == "master" and m["can_edit"]
    s = client.get(f"{W}/status").json()
    assert s["mode"] == "master" and s["summary"]["projects"] == 4 and s["reconciliation"]
    assert client.get(f"{W}/review/{freeze['id']}").json()["movements"] == []
    assert client.get(f"{W}/projects/{pid}").json()["variations"][0]["title"] == "Extra night"
    # the spreadsheet changing no longer changes the screens
    _edit_tracker(tracker, {"D3": None, "E3": 100})
    assert client.get(f"{W}/dashboard?asof=2026-10").json()["cards"]["this_month"]["total"] == "100.00"
    assert client.post(f"{W}/adopt", json={"confirm": True}).status_code == 400   # already the master
    assert list((tracker.parent / "data" / "test-ws" / "backups").glob("*before-adopt.sqlite"))


def test_forecast_is_edited_on_screen_and_the_review_sees_it(client):
    freeze = client.post(f"{W}/freezes", json={"label": "Week 1"}).json()
    _adopt(client)
    pid = _pid(client, "Alpha display")
    bad = client.put(f"{W}/projects/{pid}/forecast", json={"period": "2026-13", "amount": "1"})
    assert bad.status_code == 400
    assert client.put(f"{W}/projects/{pid}/forecast", json={"period": "2026-10", "amount": "abc"}).status_code == 400
    assert client.put(f"{W}/projects/{pid}/forecast", json={"period": "2026-10", "amount": 1, "status": "Maybe"}).status_code == 400
    # move Oct's £100 at risk into Nov, confirmed
    client.put(f"{W}/projects/{pid}/forecast", json={"period": "2026-10", "amount": ""})
    p = client.put(f"{W}/projects/{pid}/forecast", json={"period": "2026-11", "amount": "£1,000", "status": "Confirmed"}).json()
    assert {(l["period"], l["amount"], l["status"]) for l in p["lines"]} >= {("2026-11", "1000.00", "Confirmed")}
    assert "2026-10" not in {l["period"] for l in p["lines"]}
    d = client.get(f"{W}/dashboard?asof=2026-10").json()
    assert d["cards"]["this_month"]["total"] == "0.00" and d["cards"]["next_month"]["by_status"]["Confirmed"] == "1000.00"
    r = client.get(f"{W}/review/{freeze['id']}?asof=2026-10").json()
    alpha = next(m for m in r["movements"] if m["pid"] == pid)
    assert alpha["summary"] == "£100 removed from Oct 2026; £1,000 added in Nov 2026"
    h = client.get(f"{W}/projects/{pid}/history").json()["history"]
    assert [x["field"] for x in h] == ["Forecast Nov 2026", "Forecast Oct 2026"]
    assert h[1] == {**h[1], "old": "£100.00 Risk", "new": "removed", "by": "Kay Test"}


def test_projects_are_added_and_edited_with_a_history(client):
    _adopt(client)
    assert client.post(f"{W}/projects", json={"name": "No account"}).status_code == 400
    new = client.post(f"{W}/projects", json={"name": "Window refresh", "account": "Sigma", "pm": "Chloe M",
                                             "next_step": "Survey 3 stores", "by": "ignored"}).json()
    assert new["pid"] == "M2F:window-refresh" and new["parent"] == "Boots" and new["editable"]
    client.put(f"{W}/projects/{new['pid']}/forecast", json={"period": "2026-12", "amount": 2500, "status": "TBC"})
    rows = {p["name"]: p for p in client.get(f"{W}/projects").json()["projects"]}
    assert rows["Window refresh"]["forecast_total"] == "2500.00" and rows["Window refresh"]["pms"] == ["Chloe M"]
    pid = _pid(client, "Alpha display")
    e = client.patch(f"{W}/projects/{pid}", json={"name": "Alpha display", "next_step": "Chase PO", "hidden": False,
                                                 "po_ref": "4100000001"}).json()
    assert e["next_step"] == "Chase PO"
    assert [x["field"] for x in e["history"]] == ["Next step"]       # unchanged fields aren't logged
    assert client.patch(f"{W}/projects/{pid}", json={"name": ""}).status_code == 400
    assert client.patch(f"{W}/projects/nope", json={"stage": "x"}).status_code == 404
    renamed = client.patch(f"{W}/projects/{pid}", json={"name": "Alpha display v2", "account": "New brand"}).json()
    assert renamed["pid"] == pid and renamed["parent"] is None
    assert "New brand" in {a["account"] for a in client.get(f"{W}/accounts").json()["accounts"]}
    assert client.get(f"{W}/history").json()["history"][0]["project"] == "Alpha display v2"


def test_an_import_after_adoption_replaces_only_when_confirmed(client, tracker):
    _adopt(client)
    pid = _pid(client, "Alpha display")
    client.patch(f"{W}/projects/{pid}", json={"next_step": "Entered in Monday2Friday"})
    r = client.put(f"{W}/tracker", content=tracker.read_bytes())
    assert r.status_code == 409 and "Replace" in r.json()["detail"]
    assert client.get(f"{W}/projects/{pid}").json()["next_step"] == "Entered in Monday2Friday"
    r = client.put(f"{W}/tracker?replace=true", content=tracker.read_bytes())
    assert r.status_code == 200 and r.json()["mode"] == "master"
    assert client.get(f"{W}/projects/{pid}").json()["next_step"] is None
    assert "Replaced from an imported spreadsheet" in client.get(f"{W}/history").json()["history"][0]["new"]
    assert list((tracker.parent / "data" / "test-ws" / "backups").glob("*before-replace.sqlite"))


def test_export_after_adoption_has_the_change_history(client):
    import io
    _adopt(client)
    pid = _pid(client, "Alpha display")
    client.patch(f"{W}/projects/{pid}", json={"stage": "On site"})
    wb = openpyxl.load_workbook(io.BytesIO(client.get(f"{W}/export.xlsx").content))
    assert wb.sheetnames[-1] == "Change history"
    rows = list(wb["Change history"].iter_rows(min_row=2, values_only=True))
    assert rows[0][1:] == ("Kay Test", "Alpha display", "Stage", None, "On site")
    assert dict(wb["About"].iter_rows(values_only=True))["Source"].startswith("Monday2Friday (the master since")


def test_only_admins_adopt(tracker, tmp_path, monkeypatch):
    _signed_in(monkeypatch, SAM)
    monkeypatch.setenv("TEST_ADMINS", "kay@example.com")
    write_workspace(tmp_path / "ws", workspace_definition(tracker, access={"allow": "@example.com", "admins": "env:TEST_ADMINS"}))
    c = _app(tmp_path / "ws", tmp_path / "data")
    assert c.post(f"{W}/adopt", json={"confirm": True}).status_code == 403
    m2f_routes.set_platform(None)


# ── Emails from a project ───────────────────────────────────────────────────
def test_email_templates_fill_in_from_the_project(client):
    templates = client.get(f"{W}/email-templates").json()["templates"]
    assert {t["id"] for t in templates} >= {"po-chase", "invoice-notice", "delivery", "update", "sales-order"}
    pid = _pid(client, "Alpha display")
    e = client.post(f"{W}/projects/{pid}/email?asof=2026-10", json={"template": "invoice-notice"}).json()
    assert e["subject"] == "Alpha display: invoice for Oct 2026"
    assert "invoicing £100.00 for Alpha display this month against PO 4100000001" in e["body"]
    assert e["body"].startswith("Hi [name],") and "contact_first" in e["missing"]
    assert e["body"].endswith("Kay Test") and e["to"] == ""
    chase = client.post(f"{W}/projects/{pid}/email", json={"template": "po-chase"}).json()
    assert "Oct 2026: £100.00 (Risk)" in chase["body"] and "Jan 2027: £50.00 (Confirmed)" in chase["body"]
    assert client.post(f"{W}/projects/{pid}/email", json={"template": "nope"}).status_code == 404
    assert client.post(f"{W}/projects/nope/email", json={"template": "po-chase"}).status_code == 404


def test_the_contacts_email_goes_in_to_and_sending_is_logged(client):
    _adopt(client)
    pid = _pid(client, "Alpha display")
    client.patch(f"{W}/projects/{pid}", json={"contact": "Jodie Smith <jodie.smith@boots.example>"})
    e = client.post(f"{W}/projects/{pid}/email", json={"template": "update"}).json()
    assert e["to"] == "jodie.smith@boots.example" and e["body"].startswith("Hi Jodie,")
    client.post(f"{W}/projects/{pid}/emails", json={"template": "Project update", "to": e["to"], "subject": e["subject"]})
    log = client.get(f"{W}/projects/{pid}").json()["emails"]
    assert log[0]["template"] == "Project update" and log[0]["by"] == "Kay Test" and log[0]["to_addr"] == e["to"]


def test_admins_edit_add_and_retire_templates(client):
    pid = _pid(client, "Alpha display")
    t = client.put(f"{W}/email-templates/po-chase", json={"name": "Chase the PO", "to": "contact",
                                                         "subject": "PO please: {project} ({account})", "body": "Hi {contact_first}"}).json()
    assert t["edited"]
    assert client.post(f"{W}/projects/{pid}/email", json={"template": "po-chase"}).json()["subject"] == "PO please: Alpha display (Boots UK)"
    new = client.post(f"{W}/email-templates", json={"name": "Survey booking", "subject": "Survey: {project}", "body": "Hi"}).json()
    assert new["id"] == "survey-booking"
    assert client.post(f"{W}/email-templates", json={"name": "No body", "subject": "x"}).status_code == 400
    client.put(f"{W}/email-templates/survey-booking", json={**new, "retired": True})
    assert client.post(f"{W}/projects/{pid}/email", json={"template": "survey-booking"}).status_code == 404


def test_only_admins_change_templates(tracker, tmp_path, monkeypatch):
    _signed_in(monkeypatch, SAM)
    monkeypatch.setenv("TEST_ADMINS", "kay@example.com")
    write_workspace(tmp_path / "ws", workspace_definition(tracker, access={"allow": "@example.com", "admins": "env:TEST_ADMINS"}))
    c = _app(tmp_path / "ws", tmp_path / "data")
    assert c.put(f"{W}/email-templates/po-chase", json={"name": "x", "subject": "y", "body": "z"}).status_code == 403
    assert c.get(f"{W}/email-templates").json()["can_edit"] is False
    m2f_routes.set_platform(None)


# ── Kayleigh's first feedback ───────────────────────────────────────────────
def test_a_month_moves_when_a_job_slips(client):
    _adopt(client)
    pid = _pid(client, "Alpha display")
    p = client.put(f"{W}/projects/{pid}/forecast", json={"period": "2026-10", "move_to": "2026-12"}).json()
    assert {(l["period"], l["amount"], l["status"]) for l in p["lines"]} == {("2026-12", "100.00", "Risk"), ("2027-01", "50.00", "Confirmed")}
    assert p["history"][0]["field"] == "Forecast moved" and p["history"][0]["new"] == "Dec 2026"
    clash = client.put(f"{W}/projects/{pid}/forecast", json={"period": "2026-12", "move_to": "2027-01"})
    assert clash.status_code == 400 and "already has a forecast" in clash.json()["detail"]
    p = client.put(f"{W}/projects/{pid}/forecast", json={"period": "2026-12", "move_to": "2027-01", "merge": True}).json()
    assert [(l["period"], l["amount"]) for l in p["lines"]] == [("2027-01", "150.00")]
    assert client.put(f"{W}/projects/{pid}/forecast", json={"period": "2026-05", "move_to": "2026-06"}).status_code == 400


def test_po_value_shows_what_is_left_to_forecast(client):
    _adopt(client)
    pid = _pid(client, "Alpha display")                     # £100 Oct + £50 Jan forecast
    assert client.patch(f"{W}/projects/{pid}", json={"po_status": "maybe"}).status_code == 400
    p = client.patch(f"{W}/projects/{pid}", json={"po_value": "£200.00", "po_status": "received"}).json()
    assert p["po_status"] == "Received" and p["po_balance"] == "50.00" and p["po_flag"] == "£50.00 of the PO isn't forecast yet"
    client.patch(f"{W}/projects/{pid}", json={"po_value": "120"})
    row = next(r for r in client.get(f"{W}/projects").json()["projects"] if r["pid"] == pid)
    assert row["po_flag"] == "Forecast is £30.00 more than the PO" and row["code_tbc"] and row["so_tbc"]
    client.patch(f"{W}/projects/{pid}", json={"po_value": "150", "project_code": "402188"})
    row = next(r for r in client.get(f"{W}/projects").json()["projects"] if r["pid"] == pid)
    assert row["po_flag"] is None and not row["code_tbc"]


def test_accounts_have_codes_and_can_be_added(client):
    _adopt(client)
    client.put(f"{W}/assignments", json={"kind": "account_code", "subject": "Boots UK", "person": "BOT01"})
    assert client.post(f"{W}/accounts", json={"name": "boots uk"}).status_code == 400   # already there
    client.post(f"{W}/accounts", json={"name": "Boots Opticians", "parent": "Boots", "code": "BOT03"})
    d = client.post(f"{W}/accounts", json={"name": "No7 Beauty", "code": "NO701"}).json()
    codes = {a["account"]: a["code"] for a in d["accounts"]}
    assert codes["Boots UK"] == "BOT01" and codes["No7 Beauty"] == "NO701" and codes["Boots Opticians"] == "BOT03"
    assert d["order"] == ["Boots UK", "Sigma", "Boots Opticians", "No7 Beauty"]   # group order, then A-Z


def test_status_names_and_team_come_from_the_definition(tracker, tmp_path, monkeypatch):
    _signed_in(monkeypatch)
    write_workspace(tmp_path / "ws", workspace_definition(
        tracker, statuses={"order": ["Invoiced", "Confirmed", "Awaiting PO", "TBC", "Risk"], "risk": ["Risk"],
                           "labels": {"Confirmed": "PO received", "Risk": "Delivery Risk"}, "tones": {"Risk": "fail"}},
        team=[{"name": "KT", "role": "AD"}, {"name": "Chloe M", "role": "PM"}]))
    c = _app(tmp_path / "ws", tmp_path / "data")
    m = c.get(f"{W}/manifest").json()
    assert m["labels"]["Confirmed"] == "PO received" and m["labels"]["Risk"] == "Delivery Risk"
    assert m["statuses"][:3] == ["Invoiced", "Confirmed", "Awaiting PO"] and m["team"][1]["role"] == "PM"
    c.post(f"{W}/adopt", json={"confirm": True})
    pid = next(p["pid"] for p in c.get(f"{W}/projects").json()["projects"] if p["name"] == "Alpha display")
    c.put(f"{W}/projects/{pid}/forecast", json={"period": "2027-02", "amount": 75, "status": "Awaiting PO"})
    assert c.get(f"{W}/dashboard?asof=2027-01").json()["cards"]["next_month"]["by_status"]["Awaiting PO"] == "75.00"
    m2f_routes.set_platform(None)


def test_the_am_named_on_a_project_wins_over_the_account_owner(client):
    _adopt(client)
    client.put(f"{W}/assignments", json={"kind": "account_am", "subject": "Boots UK", "person": "Selina"})
    pid = _pid(client, "Alpha display")
    assert client.get(f"{W}/projects/{pid}").json()["am"] == "Selina"         # from the account
    client.patch(f"{W}/projects/{pid}", json={"am": "Izzie"})
    assert client.get(f"{W}/projects/{pid}").json()["am"] == "Izzie"          # named on the project
    assert pid in {p["pid"] for p in client.get(f"{W}/am/Izzie").json()["projects"]}


def test_weekly_review_uses_the_workspaces_status_names(tracker, tmp_path, monkeypatch):
    _signed_in(monkeypatch)
    write_workspace(tmp_path / "ws", workspace_definition(
        tracker, statuses={"order": ["Invoiced", "Confirmed", "TBC", "Risk"], "risk": ["Risk"],
                           "labels": {"Confirmed": "PO received", "Risk": "Delivery Risk"}}))
    c = _app(tmp_path / "ws", tmp_path / "data")
    freeze = c.post(f"{W}/freezes", json={"label": "Week 1"}).json()
    c.post(f"{W}/adopt", json={"confirm": True})
    pid = next(p["pid"] for p in c.get(f"{W}/projects").json()["projects"] if p["name"] == "Alpha display")
    c.put(f"{W}/projects/{pid}/forecast", json={"period": "2026-10", "amount": 100, "status": "Confirmed"})
    alpha = next(m for m in c.get(f"{W}/review/{freeze['id']}").json()["movements"] if m["pid"] == pid)
    assert alpha["summary"] == "Oct 2026 Delivery Risk to PO received"
    m2f_routes.set_platform(None)


def test_the_change_log_uses_the_workspaces_status_names(tracker, tmp_path, monkeypatch):
    _signed_in(monkeypatch)
    write_workspace(tmp_path / "ws", workspace_definition(
        tracker, statuses={"order": ["Invoiced", "Confirmed", "TBC", "Risk"], "risk": ["Risk"],
                           "labels": {"Confirmed": "PO received", "Risk": "Delivery Risk"}}))
    c = _app(tmp_path / "ws", tmp_path / "data")
    c.post(f"{W}/adopt", json={"confirm": True})
    pid = next(p["pid"] for p in c.get(f"{W}/projects").json()["projects"] if p["name"] == "Alpha display")
    c.put(f"{W}/projects/{pid}/forecast", json={"period": "2026-10", "amount": 100, "status": "Confirmed"})
    c.put(f"{W}/projects/{pid}/forecast", json={"period": "2026-10", "move_to": "2026-11"})
    h = c.get(f"{W}/projects/{pid}/history").json()["history"]
    assert h[1]["old"] == "£100.00 Delivery Risk" and h[1]["new"] == "£100.00 PO received"
    assert h[0]["old"] == "£100.00 PO received in Oct 2026"
    m2f_routes.set_platform(None)
