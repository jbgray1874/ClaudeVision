"""HRInventry Anywhere, the app portal's HR app: named people only, a job the app polls, and nothing else
of /api/hr reachable from outside the office.

The app is reached through the App Proxy, which cuts a request off after about
85 seconds, while a BrightHR check takes minutes - so the routes start a job and
the screen polls it. Who is in the building is personal data and an update
writes to the fire roll call, so only a signed-in person on SDI_HR_APP_USERS
gets in: not the shared key, not the office network's unsigned access.
"""
import datetime
import json
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi import FastAPI                     # noqa: E402
from fastapi.testclient import TestClient       # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import auth                                     # noqa: E402
import config                                   # noqa: E402
import hr_config as cfg                         # noqa: E402
import hr_rollcall                              # noqa: E402
import hr_routes                                # noqa: E402

ALLOWED = {"name": "Pat Example", "email": "pat.example@wearesdi.com", "oid": "1", "kind": "user"}


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "HR_SNAPSHOT_DIR", str(tmp_path))
    monkeypatch.setattr(cfg, "HR_ROLLCALL_DIR", str(tmp_path / "Roll calls"))
    # The spreadsheet is written straight away here, not a few seconds later.
    monkeypatch.setattr(hr_rollcall, "_schedule_export", hr_rollcall.export)
    monkeypatch.setattr(hr_routes, "_roll_seen", {"people": []})
    monkeypatch.setattr(cfg, "HR_APP_USERS", {"pat.example@wearesdi.com"})
    monkeypatch.setattr(config, "API_KEY", "machine-key")
    who = {"user": ALLOWED}
    monkeypatch.setattr(auth, "current_user", lambda request: who["user"])
    calls = []

    def blip():
        calls.append("blip")
        (tmp_path / "blip_latest.json").write_text(
            '{"on_site": [{"first_name": "Zoe", "surname": "Test", "clocking": {"start": "2026-10-20T07:00:00Z"}},'
            ' {"first_name": "Alex", "surname": "Example", "clocking": {"start": "2026-10-20T06:30:00Z"}}]}',
            encoding="utf-8")
        return {"status": "ok", "on_site": 2, "employees_checked": 190, "warnings": []}

    def push(apply=False, **kw):
        calls.append(("push", apply))
        calls.append(("by", kw.get("by")))
        return {"status": "ok", "signed_in_names": ["Zoe Test"], "signed_out_names": [], "warnings": []}

    monkeypatch.setattr(hr_routes.hr_blip, "run_blip", blip)
    monkeypatch.setattr(hr_routes.hr_onsite_push, "run_push", push)
    monkeypatch.setattr(hr_routes, "_app_state", {"running": None, "last": {}})
    monkeypatch.setattr(hr_routes, "_sleep", lambda s: None)      # waits are instant here
    a = FastAPI()
    a.include_router(hr_routes.router)
    client = TestClient(a)
    client.who, client.calls = who, calls
    return client


def _finished(client, kind):
    for _ in range(100):
        status = client.get("/api/hr/app/status").json()
        if status["running"] is None:
            return status["last"][kind]
        time.sleep(0.02)
    pytest.fail("the job never finished")


def test_a_check_reads_brighthr_and_changes_nothing(app):
    r = app.post("/api/hr/app/check")
    assert r.status_code == 200 and r.json()["running"]["kind"] == "check"
    job = _finished(app, "check")
    assert job["state"] == "done" and job["by"] == "Pat Example"
    assert app.calls == ["blip"]                                   # no push
    assert [p["name"] for p in job["result"]["clocked_in"]] == ["Alex Example", "Zoe Test"]


def test_an_update_checks_then_writes_to_inventry(app):
    app.post("/api/hr/app/update")
    job = _finished(app, "update")
    assert app.calls[:2] == ["blip", ("push", True)]               # live, after the check
    assert app.calls[2] == ("by", "HRInventry Anywhere (pat.example@wearesdi.com)")
    assert job["result"]["push"]["signed_in_names"] == ["Zoe Test"]


def test_a_busy_brighthr_check_does_not_update(app, monkeypatch):
    monkeypatch.setattr(hr_routes.hr_blip, "run_blip",
                        lambda: {"status": "busy", "warnings": ["A BrightHR Blip query is already running"]})
    app.post("/api/hr/app/update")
    job = _finished(app, "update")
    assert "already running" in job["result"]["not_updated"]
    assert ("push", True) not in app.calls


def test_one_job_at_a_time(app, monkeypatch):
    monkeypatch.setattr(hr_routes, "_app_state", {"running": {
        "id": "update-1", "state": "running", "kind": "update", "by": "Sam Other",
        "started": datetime.datetime.now(datetime.timezone.utc).isoformat()}, "last": {}})
    r = app.post("/api/hr/app/check")
    assert r.status_code == 409 and "Sam Other" in r.json()["detail"]
    assert app.calls == []


def test_a_failure_is_reported_to_the_app(app, monkeypatch):
    def boom():
        raise RuntimeError("BrightHR token refused")
    monkeypatch.setattr(hr_routes.hr_blip, "run_blip", boom)
    app.post("/api/hr/app/check")
    job = _finished(app, "check")
    assert job["state"] == "error" and "token refused" in job["error"]


@pytest.mark.parametrize("user, code", [
    (None, 401),                                                    # not signed in
    ({"name": "Office network (not signed in)", "email": "", "kind": "anonymous"}, 401),
    ({"name": "Service account (X-SDI-Key)", "email": "", "kind": "machine"}, 401),
    ({"name": "Not Listed", "email": "someone.else@wearesdi.com", "kind": "user"}, 403),
])
def test_only_a_signed_in_person_on_the_list_gets_in(app, user, code):
    app.who["user"] = user
    for method, path in (("get", "/api/hr/app/status"), ("post", "/api/hr/app/check"),
                         ("post", "/api/hr/app/update"), ("post", "/api/hr/app/issues"),
                         ("get", "/api/hr/app/rollcall"), ("post", "/api/hr/app/rollcall/new"),
                         ("get", "/api/hr/app/rollcall/runs"), ("get", "/api/hr/app/rollcall/runs/20261103-140512"),
                         ("get", "/api/hr/app/history")):
        assert getattr(app, method)(path).status_code == code
    assert app.calls == []


def test_each_kind_keeps_its_own_last_result(app):
    app.post("/api/hr/app/check")
    _finished(app, "check")
    app.post("/api/hr/app/update")
    _finished(app, "update")
    last = app.get("/api/hr/app/status").json()["last"]
    assert set(last) == {"check", "update"}


class FakeInVentry:
    def __init__(self, *a, **kw):
        pass

    def get_personnel(self):
        return [
            {"ID": "INV-1", "FirstName": "Zoe", "Surname": "Test", "EmailAddress": "zoe@wearesdi.com",
             "LastActivity": "IN", "LastActivityDate": "2026-10-28T07:01:00", "LastEventLocation": "BRIGHTHR SYNC"},
            {"ID": "INV-2", "FirstName": "Ann", "Surname": "Desk", "EmailAddress": "",
             "LastActivity": "IN", "LastActivityDate": "2026-10-28T08:15:00", "LastEventLocation": "CONSOLE"},
            {"ID": "INV-3", "FirstName": "Gone", "Surname": "Home", "EmailAddress": "",
             "LastActivity": "OUT", "LastActivityDate": "2026-10-27T17:00:00", "LastEventLocation": "CONSOLE"},
        ]


def _snapshot(tmp_path, *people):
    (tmp_path / "blip_latest.json").write_text(json.dumps({
        "summary": {"timestamp": "2026-10-28T07:30:00+00:00"},
        "on_site": [{"first_name": f, "surname": l, "clocking": {"start": t}} for f, l, t in people]}),
        encoding="utf-8")


def test_the_roll_call_merges_inventry_and_brighthr(app, monkeypatch, tmp_path):
    import hr_inventry_api as api
    monkeypatch.setattr(cfg, "INVENTRY_ACTION_LOCATION", "BRIGHTHR SYNC")
    monkeypatch.setattr(api, "InVentryAPI", FakeInVentry)
    now = datetime.datetime.now(datetime.timezone.utc)
    _snapshot(tmp_path, ("Zoe", "Test", (now - datetime.timedelta(hours=2)).isoformat()),
              ("New", "Starter", (now - datetime.timedelta(hours=1)).isoformat()),      # not on InVentry
              ("Sam", "Forgot", (now - datetime.timedelta(days=80)).isoformat()))       # left out
    r = app.get("/api/hr/app/rollcall").json()
    by_name = {p["name"]: p for p in r["people"]}
    assert set(by_name) == {"Ann Desk", "New Starter", "Zoe Test"}
    assert "inventry" in by_name["Zoe Test"] and "brighthr" in by_name["Zoe Test"]  # one entry, both
    assert "inventry" not in by_name["New Starter"]
    assert by_name["Ann Desk"]["inventry"]["by"] == "reception"
    assert r["forgotten_left_out"] == 1 and r["inventry_problem"] is None


def test_the_roll_call_still_works_when_inventry_is_down(app, monkeypatch, tmp_path):
    import hr_inventry_api as api

    class Down:
        def __init__(self, *a, **kw):
            pass

        def get_personnel(self):
            raise api.InVentryAPIError("InVentry rejected the credentials (401)")
    monkeypatch.setattr(api, "InVentryAPI", Down)
    _snapshot(tmp_path, ("Zoe", "Test", datetime.datetime.now(datetime.timezone.utc).isoformat()))
    r = app.get("/api/hr/app/rollcall")
    assert r.status_code == 200
    assert [p["name"] for p in r.json()["people"]] == ["Zoe Test"]
    assert "401" in r.json()["inventry_problem"] and "BrightHR only" in r.json()["inventry_problem"]


def test_a_tick_is_shared_and_a_new_roll_call_clears_it(app, monkeypatch, tmp_path):
    import hr_inventry_api as api
    monkeypatch.setattr(api, "InVentryAPI", FakeInVentry)
    key = next(p["key"] for p in app.get("/api/hr/app/rollcall").json()["people"] if p["name"] == "Ann Desk")

    r = app.post("/api/hr/app/rollcall/tick", json={"key": key, "ticked": True})
    assert r.json()["ticked"]["by"] == "Pat Example"
    # Another marshal's phone sees it.
    seen = {p["name"]: p["ticked"] for p in app.get("/api/hr/app/rollcall").json()["people"]}
    assert seen["Ann Desk"]["by"] == "Pat Example" and seen["Zoe Test"] is None

    after = app.post("/api/hr/app/rollcall/new").json()
    assert after["accounted"] == 0 and after["started_by"] == "Pat Example"


def test_a_tick_needs_a_person(app):
    assert app.post("/api/hr/app/rollcall/tick", json={"ticked": True}).status_code == 400


# ── each roll call is kept: present ticked, absent not ──────────────────────
# Simon asked for every roll call to be saved, the ticked marked present and
# the rest absent, listed beside the roll call. It is saved at every tick, so
# nobody has to remember to in an evacuation.

def _tick(app, name, ticked=True):
    key = next(p["key"] for p in app.get("/api/hr/app/rollcall").json()["people"] if p["name"] == name)
    assert app.post("/api/hr/app/rollcall/tick", json={"key": key, "ticked": ticked}).status_code == 200


def _saved_roll_call(app, monkeypatch, tmp_path):
    import hr_inventry_api as api
    monkeypatch.setattr(cfg, "INVENTRY_ACTION_LOCATION", "BRIGHTHR SYNC")
    monkeypatch.setattr(api, "InVentryAPI", FakeInVentry)
    _snapshot(tmp_path, ("New", "Starter", datetime.datetime.now(datetime.timezone.utc).isoformat()))
    app.post("/api/hr/app/rollcall/new")
    _tick(app, "Ann Desk")
    _tick(app, "Zoe Test")
    runs = app.get("/api/hr/app/rollcall/runs").json()
    assert len(runs["runs"]) == 1
    return runs


def test_a_roll_call_is_saved_with_the_ticked_present_and_the_rest_absent(app, monkeypatch, tmp_path):
    runs = _saved_roll_call(app, monkeypatch, tmp_path)
    run = runs["runs"][0]
    assert (run["present_count"], run["absent_count"], run["count"]) == (2, 1, 3)
    assert run["started_by"] == "Pat Example" and runs["live"] == run["id"]
    kept = app.get(f"/api/hr/app/rollcall/runs/{run['id']}").json()
    assert [p["name"] for p in kept["present"]] == ["Ann Desk", "Zoe Test"]
    assert [p["name"] for p in kept["absent"]] == ["New Starter"]
    assert kept["present"][0]["ticked_by"] == "Pat Example" and kept["present"][0]["ticked_at"]
    assert "brighthr" in kept["absent"][0]       # where they were on the list from


def test_unticking_someone_makes_them_absent_again(app, monkeypatch, tmp_path):
    run = _saved_roll_call(app, monkeypatch, tmp_path)["runs"][0]
    _tick(app, "Zoe Test", ticked=False)
    kept = app.get(f"/api/hr/app/rollcall/runs/{run['id']}").json()
    assert [p["name"] for p in kept["absent"]] == ["New Starter", "Zoe Test"]


def test_a_new_roll_call_keeps_the_last_one_in_the_list(app, monkeypatch, tmp_path):
    first = _saved_roll_call(app, monkeypatch, tmp_path)["runs"][0]
    # A new roll call in a later second, so the two have different names.
    later = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=5)
    monkeypatch.setattr(hr_rollcall, "_now", lambda: later)
    app.post("/api/hr/app/rollcall/new")
    _tick(app, "New Starter")
    runs = app.get("/api/hr/app/rollcall/runs").json()
    assert [r["id"] for r in runs["runs"]][1] == first["id"]
    assert runs["live"] == runs["runs"][0]["id"] != first["id"]
    assert (runs["runs"][0]["present_count"], runs["runs"][0]["absent_count"]) == (1, 2)
    # The first is exactly as it was left.
    assert (runs["runs"][1]["present_count"], runs["runs"][1]["absent_count"]) == (2, 1)


def test_a_roll_call_nobody_ticked_is_not_listed(app, monkeypatch):
    import hr_inventry_api as api
    monkeypatch.setattr(api, "InVentryAPI", FakeInVentry)
    app.post("/api/hr/app/rollcall/new")
    assert app.get("/api/hr/app/rollcall/runs").json()["runs"] == []


def test_a_left_open_roll_call_is_not_rewritten_by_who_is_in_later(app, monkeypatch, tmp_path):
    """Only the list seen at the ticks is kept: opening the roll call next week
    must not add next week's people to last week's drill as absent."""
    run = _saved_roll_call(app, monkeypatch, tmp_path)["runs"][0]
    _snapshot(tmp_path, ("Next", "Week", datetime.datetime.now(datetime.timezone.utc).isoformat()))
    assert "Next Week" in [p["name"] for p in app.get("/api/hr/app/rollcall").json()["people"]]
    kept = app.get(f"/api/hr/app/rollcall/runs/{run['id']}").json()
    assert "Next Week" not in [p["name"] for p in kept["present"] + kept["absent"]]


def test_each_roll_call_is_a_spreadsheet_in_hrs_folder(app, monkeypatch, tmp_path):
    from openpyxl import load_workbook
    run = _saved_roll_call(app, monkeypatch, tmp_path)["runs"][0]
    sheets = list((tmp_path / "Roll calls").glob("Roll call *.xlsx"))
    assert len(sheets) == 1 and run["spreadsheet"].endswith(sheets[0].name)
    rows = [r for r in load_workbook(sheets[0]).active.iter_rows(values_only=True)]
    head = rows.index(("Status", "Name", "Manager", "Ticked by", "Ticked at", "On InVentry since",
                       "Clocked in on BrightHR"))
    body = [(r[0], r[1]) for r in rows[head + 1:]]
    # Absent first: on a fire roll call they are the names that matter.
    assert body == [("Absent", "New Starter"), ("Present", "Ann Desk"), ("Present", "Zoe Test")]
    assert run["spreadsheet_problem"] is None


def test_a_folder_the_server_cannot_write_to_is_said_and_the_roll_call_is_still_kept(app, monkeypatch, tmp_path):
    blocked = tmp_path / "not-a-folder"
    blocked.write_text("a file where the folder should be", encoding="utf-8")
    monkeypatch.setattr(cfg, "HR_ROLLCALL_DIR", str(blocked / "Roll calls"))
    run = _saved_roll_call(app, monkeypatch, tmp_path)["runs"][0]
    assert run["present_count"] == 2
    assert "could not be saved in" in run["spreadsheet_problem"]
    assert "saved in the app" in run["spreadsheet_problem"]
    # Once the folder is there, opening the roll call saves its spreadsheet.
    monkeypatch.setattr(cfg, "HR_ROLLCALL_DIR", str(tmp_path / "Roll calls"))
    app.get(f"/api/hr/app/rollcall/runs/{run['id']}")
    again = app.get(f"/api/hr/app/rollcall/runs/{run['id']}").json()
    assert again["spreadsheet_problem"] is None and again["spreadsheet"]


def test_a_tick_never_waits_for_the_spreadsheet(app, monkeypatch, tmp_path):
    """The shared folder is written in the background. A share that stalls
    must not hold up a tick in an evacuation."""
    import hr_inventry_api as api
    monkeypatch.setattr(api, "InVentryAPI", FakeInVentry)
    waiting = []
    monkeypatch.setattr(hr_rollcall, "_schedule_export", waiting.append)
    monkeypatch.setattr(hr_rollcall, "export", lambda rid: pytest.fail("written on the tick's path"))
    _tick(app, "Ann Desk")
    assert len(waiting) == 1


def test_only_a_kept_roll_call_can_be_opened(app):
    for bad in ("20261103-140512", "..%2F..%2Fsecrets", "latest", "2026-11-03"):
        assert app.get(f"/api/hr/app/rollcall/runs/{bad}").status_code == 404


def test_a_mapped_drive_is_written_through_its_share(monkeypatch):
    import config
    monkeypatch.setattr(config, "DRIVE_MAP", {"K": r"\\sdi-dc01\shareddata$\Shared"})
    assert hr_rollcall._server_path(r"K:\IT\HRSystemsOutput\Roll calls") == \
        r"\\sdi-dc01\shareddata$\Shared\IT\HRSystemsOutput\Roll calls"
    assert hr_rollcall._server_path(r"\\server\share\x") == r"\\server\share\x"
    # And shown the way people know it, however .env spells the folder.
    monkeypatch.setattr(cfg, "HR_ROLLCALL_DIR", r"\\SDI-DC01\shareddata$\Shared\IT\HRSystemsOutput\Roll calls")
    assert hr_rollcall.folder() == r"K:\IT\HRSystemsOutput\Roll calls"


def test_the_data_check_reports_without_changing_anything(app, monkeypatch):
    import hr_inventry_api as api
    monkeypatch.setattr(api, "InVentryAPI", FakeInVentry)
    monkeypatch.setattr(hr_routes.hr_blip, "_get_token", lambda: "t")
    monkeypatch.setattr(hr_routes.hr_blip, "_current_staff", lambda token: [
        {"id": "BH-1", "first_name": "Zoe", "surname": "Test", "email": "zoe@wearesdi.com"},
        {"id": "BH-2", "first_name": "New", "surname": "Starter", "email": ""}])
    app.post("/api/hr/app/issues")
    job = _finished(app, "issues")
    issues = job["result"]["issues"]
    assert [u["name"] for u in issues["unmatched"]] == ["New Starter"]
    assert app.calls == []                                            # no check, no push


def test_history_lists_checks_and_who_ran_them(app):
    app.post("/api/hr/app/check")
    _finished(app, "check")
    entries = app.get("/api/hr/app/history").json()["entries"]
    assert entries[0]["kind"] == "check"
    assert entries[0]["by"] == "HRInventry Anywhere (pat.example@wearesdi.com)"
    assert entries[0]["staff_checked"] == 190


def test_the_list_is_read_without_regard_to_case(app):
    app.who["user"] = dict(ALLOWED, email="Pat.Example@WeAreSDI.com")
    assert app.get("/api/hr/app/status").status_code == 200


def test_an_empty_list_lets_nobody_in(app, monkeypatch):
    monkeypatch.setattr(cfg, "HR_APP_USERS", set())
    assert app.get("/api/hr/app/status").status_code == 403


def test_from_outside_only_the_app_part_of_hr_is_reachable():
    try:
        import app as backend
    except Exception as exc:                                       # noqa: BLE001
        pytest.skip(f"backend not importable here: {exc}")
    allowed = backend._PUBLIC_ALLOW

    def reachable(path):
        return any(path == a or path.startswith(a + "/") for a in allowed)

    assert reachable("/api/hr/app/status") and reachable("/api/hr/app/update")
    for internal in ("/api/hr/blip", "/api/hr/blip/push", "/api/hr/blip/load", "/api/hr/sync",
                     "/api/hr/inventry/check", "/api/files"):
        assert not reachable(internal), internal


# ── one person, two names ───────────────────────────────────────────────────
# 12 November: the morning summary listed three people as missing from
# InVentry, and the same three, under their short names, as on InVentry but not
# clocked in - BrightHR's "Robert Lane" is InVentry's "Rob Lane". The update had
# matched them by email; the roll call compared names only, so each appeared
# twice, and in a drill one of the two entries would have stayed unticked.

def _inv(name, email, by="sync"):
    first, last = name.lower().split(" ", 1)
    return {"name": name, "since": "2026-11-12T07:46:00", "by": by, "email": email, "first": first, "surname": last}


def _bh(first, surname, email):
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    return {"first_name": first, "surname": surname, "email": email, "clocking": {"start": now}}


def test_one_person_under_two_names_is_one_entry_joined_by_email():
    people, _ = hr_rollcall.build([_inv("Rob Lane", "rob.lane@wearesdi.com")],
                                  {"on_site": [_bh("Robert", "Lane", "Rob.Lane@wearesdi.com")]})
    assert len(people) == 1
    p = people[0]
    assert p["name"] == "Robert Lane" and p["inventry"]["name"] == "Rob Lane"
    assert "brighthr" in p and "inventry" in p


def test_a_shared_email_never_joins_two_different_people():
    """The update's own rule: an email only counts if a name also agrees."""
    people, _ = hr_rollcall.build([_inv("Andy One", "team@wearesdi.com")],
                                  {"on_site": [_bh("Jamie", "Two", "team@wearesdi.com")]})
    assert sorted(p["name"] for p in people) == ["Andy One", "Jamie Two"]


def test_the_roll_call_shows_inventrys_name_beside_brighthrs(app, monkeypatch, tmp_path):
    import hr_inventry_api as api

    class Nickname(FakeInVentry):
        def get_personnel(self):
            return [{"ID": "INV-9", "FirstName": "Rob", "Surname": "Lane", "EmailAddress": "rob.lane@wearesdi.com",
                     "LastActivity": "IN", "LastActivityDate": "2026-11-12T07:46:00",
                     "LastEventLocation": "BRIGHTHR SYNC"}]
    monkeypatch.setattr(cfg, "INVENTRY_ACTION_LOCATION", "BRIGHTHR SYNC")
    monkeypatch.setattr(api, "InVentryAPI", Nickname)
    (tmp_path / "blip_latest.json").write_text(json.dumps({"on_site": [_bh("Robert", "Lane", "rob.lane@wearesdi.com")]}),
                                               encoding="utf-8")
    people = app.get("/api/hr/app/rollcall").json()["people"]
    assert [(p["name"], p["inventry"].get("name")) for p in people] == [("Robert Lane", "Rob Lane")]
    assert "email" not in people[0]["inventry"]                       # matching data stays on the server
    page = (Path(__file__).resolve().parent.parent / "appportal" / "hr-inventry.html").read_text(encoding="utf-8")
    assert "' (as '+p.inventry.name+')'" in page


def test_the_managers_list_can_be_given_as_k(monkeypatch, tmp_path):
    """HR knows the folder as K:; the service opens it through the share."""
    import hr_managers
    sheet = tmp_path / "managers.csv"
    sheet.write_text("Name,Email,Manager,BrightHR id\nZoe Test,zoe@wearesdi.com,Jo Manager,BH-1\n", encoding="utf-8")
    monkeypatch.setattr(cfg, "server_path", lambda p: str(sheet) if p.startswith("K:") else p)
    assert hr_managers.read(r"K:\IT\HRSystemsOutput\HRInventry managers.csv")["name"]["zoe test"] == "Jo Manager"


# ── presses while the 5-minute sync is running ──────────────────────────────

def _check_written(tmp_dir, minutes_ago=1, status="ok"):
    t = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=minutes_ago)
    (Path(tmp_dir) / "blip_latest.json").write_text(json.dumps({
        "summary": {"timestamp": t.isoformat(), "status": status, "on_site": 1, "employees_checked": 190,
                    "warnings": []},
        "on_site": [{"first_name": "Zoe", "surname": "Test", "clocking": {"start": t.isoformat()}}]}),
        encoding="utf-8")
    return t


def test_a_check_uses_the_automatic_check_from_the_last_few_minutes(app):
    _check_written(hr_routes.cfg.HR_SNAPSHOT_DIR, minutes_ago=2)
    app.post("/api/hr/app/check")
    job = _finished(app, "check")
    assert app.calls == []                                         # BrightHR not asked again
    assert job["state"] == "done" and "Used the automatic check" in job["result"]["note"]
    assert [p["name"] for p in job["result"]["clocked_in"]] == ["Zoe Test"]


def test_a_check_waits_for_the_one_running_instead_of_stopping(app, monkeypatch):
    """18:53 on 30 Nov: two presses each stopped at once with 'busy', because
    the 5-minute sync was checking BrightHR."""
    tries = []

    def busy_then_finished():
        tries.append(1)
        _check_written(hr_routes.cfg.HR_SNAPSHOT_DIR, minutes_ago=0)    # the other check finishes
        return {"status": "busy", "warnings": ["A BrightHR Blip query is already running"]}
    monkeypatch.setattr(hr_routes.hr_blip, "run_blip", busy_then_finished)
    app.post("/api/hr/app/check")
    job = _finished(app, "check")
    assert len(tries) == 1
    assert job["result"]["blip"]["status"] == "ok" and "Waited for the check" in job["result"]["note"]


def test_an_update_does_not_write_twice_when_the_automatic_update_used_the_same_check(app):
    t = _check_written(hr_routes.cfg.HR_SNAPSHOT_DIR, minutes_ago=1)
    hr_routes_history = __import__("hr_history")
    hr_routes_history.record({"time": (t + datetime.timedelta(seconds=20)).isoformat(), "kind": "update",
                              "by": "scheduled task", "status": "ok", "signed_in": ["Zoe Test"],
                              "signed_out": [], "brighthr_on_site": 1, "inventry_on_site_after": 1})
    app.post("/api/hr/app/update")
    job = _finished(app, "update")
    assert ("push", True) not in app.calls
    assert job["result"]["auto_update"]["signed_in"] == ["Zoe Test"]


def test_an_update_writes_itself_when_nothing_updates_automatically(app):
    _check_written(hr_routes.cfg.HR_SNAPSHOT_DIR, minutes_ago=1)
    app.post("/api/hr/app/update")
    job = _finished(app, "update")
    assert ("push", True) in app.calls and job["result"]["push"]["signed_in_names"] == ["Zoe Test"]


def test_a_job_stuck_for_over_15_minutes_frees_the_buttons(app, monkeypatch):
    long_ago = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=20)
    monkeypatch.setattr(hr_routes, "_app_state", {"running": {
        "id": "issues-1", "state": "running", "kind": "issues", "by": "Sam Other",
        "started": long_ago.isoformat()}, "last": {}})
    status = app.get("/api/hr/app/status").json()
    assert status["running"] is None
    assert status["last"]["issues"]["state"] == "error"
    assert "had not finished after 15 minutes" in status["last"]["issues"]["error"]
    assert app.post("/api/hr/app/check").status_code == 200       # a new press is allowed


def test_a_stuck_job_finishing_late_does_not_free_a_newer_one(monkeypatch):
    newer = {"id": "check-2", "state": "running", "kind": "check", "by": "Pat",
             "started": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    monkeypatch.setattr(hr_routes, "_app_state", {"running": dict(newer), "last": {}})
    monkeypatch.setattr(hr_routes, "_get_check", lambda: ({"status": "busy", "warnings": []}, None))
    hr_routes._run_app_job("check", {"name": "Old", "email": "old@example.com"},
                           {"id": "check-1", "kind": "check", "by": "Old", "started": "x"})
    assert hr_routes._app_state["running"]["id"] == "check-2"
    assert hr_routes._app_state["last"]["check"]["id"] == "check-1"
