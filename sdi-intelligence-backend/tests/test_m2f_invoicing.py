"""Invoicing rules: one row per Sage customer, kept by the account managers, out to Acuity as a workbook."""
import io
import sys
from pathlib import Path

import openpyxl
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from m2f_fixtures import tracker, workspace_definition, write_workspace  # noqa: E402,F401
import auth  # noqa: E402
import m2f_routes  # noqa: E402
from m2f.help import HelpDesk  # noqa: E402
from m2f.invoicing import InvoicingRules, missing  # noqa: E402
from m2f.service import Platform  # noqa: E402
from m2f.workspaces import Registry  # noqa: E402

KAY = {"name": "Kay Test", "email": "kay@example.com", "oid": "1", "kind": "user"}
SAM = {"name": "Sam Other", "email": "sam@example.com", "oid": "2", "kind": "user"}
I = "/api/m2f/invoicing"


def _app(tracker, tmp_path, monkeypatch, who=KAY, admins=None):
    monkeypatch.setattr(auth, "current_user", lambda request: who)
    if admins is None:
        monkeypatch.delenv("M2F_ADMINS", raising=False)
    else:
        monkeypatch.setenv("M2F_ADMINS", admins)
    write_workspace(tmp_path / "ws", workspace_definition(tracker, team=[{"name": "Chloe F", "role": "AM"}]))
    m2f_routes.set_platform(Platform(tmp_path / "data", Registry([tmp_path / "ws"])), HelpDesk(tmp_path / "data"))
    app = FastAPI()
    app.include_router(m2f_routes.router)
    return TestClient(app)


@pytest.fixture
def client(tracker, tmp_path, monkeypatch):
    yield _app(tracker, tmp_path, monkeypatch)
    m2f_routes.set_platform(None)


def _sheet(rows, headers=None):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Invoicing rules"
    ws.append(headers or ["Customer code", "Customer name", "Account", "Invoice per", "Send invoices by", "Invoice email(s)"])
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_what_acuity_still_needs():
    assert missing({}) == ["invoice_per", "send_by", "po_required", "terms", "invoicing"]
    ready = {"invoice_per": "Delivery", "send_by": "Email", "po_required": "Yes", "terms": "Standard", "invoicing": "Automatic"}
    assert missing(ready) == ["invoice_emails"]
    assert missing({**ready, "invoice_emails": "ap@x.com"}) == []
    assert missing({**ready, "send_by": "Customer portal"}) == ["customer_portal"]


def test_a_customer_is_added_checked_and_its_changes_recorded(client):
    assert client.put(f"{I}/boots01", json={"account": "Boots UK"}).status_code == 400      # new needs a name
    assert client.put(f"{I}/bad code!", json={"name": "x"}).status_code == 400
    r = client.put(f"{I}/boots01", json={"name": "Boots UK Ltd", "account": "Boots UK", "am": "Chloe F",
                                          "invoice_per": "delivery", "send_by": "Email", "po_required": "y"}).json()
    assert r["code"] == "BOOTS01" and r["invoice_per"] == "Delivery" and r["po_required"] == "Yes"
    assert r["missing"] == ["terms", "invoicing", "invoice_emails"]
    assert client.put(f"{I}/BOOTS01", json={"invoice_per": "Weekly"}).status_code == 400
    assert client.put(f"{I}/BOOTS01", json={"invoice_emails": "not-an-email"}).status_code == 400
    r = client.put(f"{I}/BOOTS01", json={"invoice_emails": "ap@boots.example, invoices@boots.example", "terms": "Stage",
                                          "terms_detail": "50% on order", "invoicing": "Automatic", "by": "ignored"}).json()
    assert r["invoice_emails"] == "ap@boots.example; invoices@boots.example" and r["missing"] == []
    h = client.get(f"{I}/BOOTS01/history").json()["history"]
    assert h[-1]["field"] == "added" and {x["field"] for x in h} >= {"Invoice email(s)", "Terms", "Invoicing"}
    assert all(x["by"] == "Kay Test" for x in h)
    page = client.get(I).json()
    assert page["summary"] == {"customers": 1, "complete": 1, "automatic": 1, "manual": 0, "accounts": ["Boots UK"]}
    assert page["choices"]["invoicing"] == ["Automatic", "Manual"] and page["suggestions"]["people"] == ["Chloe F"]
    assert "Boots UK" in page["suggestions"]["accounts"]
    assert client.get(I + "?incomplete=true").json()["rows"] == []
    assert client.get(I + "?q=invoices@boots").json()["rows"][0]["code"] == "BOOTS01"


def test_import_previews_then_adds_without_wiping_filled_in_rules(client):
    client.put(f"{I}/BOOTS01", json={"name": "Boots UK Ltd", "invoice_per": "Monthly", "invoicing": "Manual"})
    sheet = _sheet([["BOOTS01", "Boots UK Limited", "Boots UK", None, None, None],
                    ["BOPT01", "Boots Opticians", "Boots Opticians", "Order", "Email", "ap@bopt.example"]])
    pre = client.post(f"{I}/import", content=sheet).json()
    assert pre == {"applied": False, "added": ["BOPT01"], "changed": [{"code": "BOOTS01", "fields": ["Customer name", "Account"]}],
                   "unchanged": 0, "problems": []}
    assert len(client.get(I).json()["rows"]) == 1                                  # a preview changes nothing
    done = client.post(f"{I}/import?apply=true", content=sheet).json()
    assert done["applied"]
    rows = {r["code"]: r for r in client.get(I).json()["rows"]}
    assert rows["BOOTS01"]["invoice_per"] == "Monthly" and rows["BOOTS01"]["name"] == "Boots UK Limited"   # blank kept
    assert rows["BOPT01"]["invoice_emails"] == "ap@bopt.example"
    bad = client.post(f"{I}/import?apply=true", content=_sheet([["NEW9", None, None, "Fortnightly", None, None]])).json()
    assert not bad["applied"] and len(bad["problems"]) == 1 and "Row 2" in bad["problems"][0]
    csv_ok = client.post(f"{I}/import", content=b"Customer code,Customer name\nCSV01,From a CSV\n").json()
    assert csv_ok["added"] == ["CSV01"]
    assert client.post(f"{I}/import", content=_sheet([["x"]], headers=["Name only"])).status_code == 400


def test_the_export_reads_back_in_unchanged(client):
    client.put(f"{I}/BOOTS01", json={"name": "Boots UK Ltd", "invoice_per": "Delivery", "send_by": "Customer portal",
                                      "customer_portal": "Coupa", "po_required": "Yes", "terms": "Advance", "invoicing": "Automatic"})
    r = client.get(f"{I}/export.xlsx")
    assert r.status_code == 200 and "invoicing-rules-" in r.headers["content-disposition"]
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Invoicing rules", "Change history", "About"]
    head = [c.value for c in wb["Invoicing rules"][1]]
    assert head[:3] == ["Customer code", "Customer name", "Access code"] and "Still needed" in head
    assert wb["Invoicing rules"].data_validations.dataValidation                      # drop-downs for the choices
    again = client.post(f"{I}/import", content=r.content).json()
    assert again["unchanged"] == 1 and not again["added"] and not again["changed"]


def test_only_admins_import_or_remove(tracker, tmp_path, monkeypatch):
    c = _app(tracker, tmp_path, monkeypatch, who=SAM, admins="kay@example.com")
    c.put(f"{I}/BOOTS01", json={"name": "Boots UK Ltd"})                             # anyone can add and edit
    assert c.post(f"{I}/import", content=_sheet([])).status_code == 403
    assert c.delete(f"{I}/BOOTS01").status_code == 403
    assert c.get(I).json()["can_admin"] is False
    m2f_routes.set_platform(None)
    k = _app(tracker, tmp_path, monkeypatch, who=KAY, admins="kay@example.com")
    assert k.delete(f"{I}/BOOTS01").json() == {"removed": True}
    assert k.get(f"{I}/BOOTS01/history").json()["history"][0]["field"] == "removed"
    assert k.delete(f"{I}/BOOTS01").status_code == 404
    m2f_routes.set_platform(None)


def test_the_page_and_the_menu_item(client):
    assert client.get("/m2f/invoicing").status_code == 200
    m = client.get("/api/m2f/w/test-ws/manifest").json()
    assert "invoicing" not in [x["id"] for x in m["modules"]]     # the test workspace doesn't list it; Boots does


def test_the_boots_workspace_lists_invoicing_rules():
    from m2f.workspaces import load_registry
    ids = [m["id"] for m in load_registry().get("boots-account-team").module_list()]
    assert ids.index("invoicing") == ids.index("accounts") + 1
