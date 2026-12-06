"""
Monday2Friday: pages, the workspace API, help, and the MCP endpoint.

Mounted in app.py:
    from m2f_routes import router as m2f_router
    app.include_router(m2f_router)

Pages (sign-in required, like every SDI Intelligence page):
    GET  /m2f                    the app; ?w=<workspace id> opens a workspace
    GET  /m2f/guide              user guide, FAQs and "ask a question"
    GET  /m2f/architecture       how it is built and how to extend it
    GET  /m2f/invoicing          invoicing rules per customer (company-wide)

Platform:
    GET  /api/m2f/workspaces                     the workspaces this person may open
    POST /api/m2f/admin/reload                   re-read workspace definitions (admins)

One workspace (everything below is /api/m2f/w/{wid}/...):
    GET  manifest | status | dashboard | am/{name} | pm/{name} | projects | projects/{pid}
         accounts | people | freezes | review/{freeze_id} | variations | questions | issues | roadmap
         export.xlsx (everything the workspace holds, as a spreadsheet)
    PUT  tracker (body = .xlsx: import a spreadsheet; ?replace=true once Monday2Friday is the master)
         assignments | review/{freeze_id}/notes/{pid} | questions/{qid}
    POST freezes | variations          PATCH variations/{vid}

  Monday2Friday as the master (the system of record, instead of the spreadsheet):
    POST adopt (admins)                 make the data on screen the master
    POST projects                       add a project
    PATCH projects/{pid}                edit a project's details
    PUT  projects/{pid}/forecast        {period: "2026-04", amount, status}; an empty amount removes it
    PUT  projects/{pid}/forecast        {period, move_to, merge}: move a month (a job that slips)
    GET  history | projects/{pid}/history   who changed what, when
    POST accounts (admins)              add an account {name, parent, code}

  Emails from a project (drafted for the sender's own Outlook, logged on the project):
    GET  email-templates                POST email-templates | PUT email-templates/{tid} (admins)
    POST projects/{pid}/email           {template}: the template filled in from the project
    POST projects/{pid}/emails          {template, to, subject}: record that it was opened to send

  monday.com, linked to projects (read-only; only GraphQL queries are sent to monday):
    GET  projects/{pid}/monday          the linked item (board, group, columns, updates) or suggested items
    GET  monday/search?q=               items on the workspace's monday boards whose names match
    PUT  projects/{pid}/monday          {item_id}: link the project to that item
    DELETE projects/{pid}/monday        unlink it

Invoicing rules (company-wide, one row per Sage customer code; see m2f/invoicing.py):
    GET  /api/m2f/invoicing?q=&account=&incomplete=      the register, with what each customer still needs
    PUT  /api/m2f/invoicing/{code}                         add or change a customer's rules
    DELETE /api/m2f/invoicing/{code}                       remove a customer (admins)
    GET  /api/m2f/invoicing/{code}/history                 who changed what
    POST /api/m2f/invoicing/import?apply=                  read an "Invoicing rules" sheet (admins; preview first)
    GET  /api/m2f/invoicing/export.xlsx                    the register as a workbook, for Acuity

Help:
    GET  /api/m2f/help/guide | /api/m2f/help/faq?q=&w=
    POST /api/m2f/help/ask {question, workspace} | /api/m2f/help/feedback {id, helpful}
    GET  /api/m2f/help/log (admins)

MCP:
    POST /mcp/m2f                read-only tools for agents (see m2f/mcp_server.py)

Identity comes from auth.py: a signed-in person, or a machine with X-SDI-Key while
the shared key is allowed. Changes are recorded under the signed-in name.

Settings (.env): M2F_DATA_DIR (pilot stores), M2F_WORKSPACES_DIR (extra workspace
definitions), M2F_ADMINS (platform admins), plus whatever "env:" names each
workspace definition uses (Boots: M2F_TRACKER_PATH, M2F_BOOTS_ALLOW, M2F_BOOTS_ADMINS).
"""
from __future__ import annotations

import os
from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response

import auth
from m2f import mcp_server
from m2f.help import HelpDesk
from m2f.access import COOKIE as ACCESS_COOKIE, REQUIRED as ACCESS_REQUIRED, AccessCode
from m2f.service import NotMaster, Platform, Workspace
from m2f.workspaces import _env_list

router = APIRouter(tags=["monday2friday"])
_HERE = Path(__file__).resolve().parent
_PAGES = _HERE / "m2f" / "web"
_MAX_UPLOAD = 25 * 1024 * 1024
_PAGE_HEADERS = {"Cache-Control": "no-store, must-revalidate"}
_platform: Platform | None = None
_helpdesk: HelpDesk | None = None

def m2f_user(request: Request) -> dict:
    """Signed in (or on the office network) AND, when an access code is set, unlocked. Every
    Monday2Friday API takes its user from here, so nothing is readable without the code."""
    user = auth.require_user(request)
    if access().locked_for(user, request.cookies.get(ACCESS_COOKIE)):
        raise HTTPException(status_code=403, detail=ACCESS_REQUIRED)
    return user


Who = Depends(m2f_user)
Month = Query(default=None, pattern=r"^\d{4}-\d{2}$")


def _data_root() -> Path:
    return Path(os.getenv("M2F_DATA_DIR", "").strip() or str(_HERE / "m2f_data"))


def platform() -> Platform:
    global _platform
    if _platform is None:
        _platform = Platform(_data_root())
    return _platform


def helpdesk() -> HelpDesk:
    global _helpdesk
    if _helpdesk is None:
        _helpdesk = HelpDesk(_data_root())
    return _helpdesk


def set_platform(p: Platform | None, h: HelpDesk | None = None) -> None:
    """Used by tests to point the router at a temporary platform."""
    global _platform, _helpdesk
    _platform, _helpdesk = p, h


def _by(user: dict, payload: dict) -> str | None:
    """The signed-in person's name. Only when nobody is signed in does a typed name stand in."""
    if user.get("kind") == "user":
        return user.get("name")
    typed = str(payload.get("by") or "").strip()
    return typed or user.get("name")


def _platform_admin(user: dict) -> bool:
    if user.get("kind") != "user":
        return True
    admins = _env_list("env:M2F_ADMINS")
    if not admins:
        return any(w.is_admin(user) for w in platform().registry.visible_to(user))
    return (user.get("email") or "").lower() in admins


def _ws(wid: str, user: dict, ready: bool = True, admin: bool = False) -> Workspace:
    p = platform()
    try:
        definition = p.registry.get(wid)
    except KeyError:
        raise HTTPException(status_code=404, detail="No such workspace")
    if not definition.allows(user):
        raise HTTPException(status_code=404, detail="No such workspace")
    if admin and not definition.is_admin(user):
        raise HTTPException(status_code=403, detail="Only this workspace's admins can do that.")
    ws = p.workspace(wid)
    if ready and not ws.ready():
        raise HTTPException(status_code=409, detail=ws.error or "The workspace's source isn't loaded yet.")
    return ws


def _page(request: Request, name: str):
    user = auth.current_user(request)
    if user is None:
        return auth.login_redirect(request)
    if access().locked_for(user, request.cookies.get(ACCESS_COOKIE)):
        name = "unlock.html"                      # Monday2Friday is private: ask for the access code
    path = _PAGES / name
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"{name} is missing from m2f/web")
    return FileResponse(str(path), media_type="text/html", headers=_PAGE_HEADERS)


# ── Pages ───────────────────────────────────────────────────────────────────
@router.get("/m2f", include_in_schema=False)
def page_app(request: Request):
    return _page(request, "index.html")


@router.get("/m2f/guide", include_in_schema=False)
def page_guide(request: Request):
    return _page(request, "guide.html")


@router.get("/m2f/architecture", include_in_schema=False)
def page_architecture(request: Request):
    return _page(request, "architecture.html")


@router.get("/m2f/invoicing", include_in_schema=False)
def page_invoicing(request: Request):
    return _page(request, "invoicing.html")


# ── Platform ────────────────────────────────────────────────────────────────
@router.get("/api/m2f/workspaces")
def workspaces(user: dict = Who):
    p = platform()
    admin = _platform_admin(user)
    return {"workspaces": [w.summary() for w in p.registry.visible_to(user)],
            "user": user.get("name"), "signed_in": user.get("kind") == "user", "is_admin": admin,
            "errors": p.registry.errors if admin else []}


@router.post("/api/m2f/admin/reload")
def reload_workspaces(user: dict = Who):
    if not _platform_admin(user):
        raise HTTPException(status_code=403, detail="Only Monday2Friday admins can reload workspaces.")
    return platform().reload()


# ── One workspace ───────────────────────────────────────────────────────────
@router.get("/api/m2f/w/{wid}/manifest")
def manifest(wid: str, user: dict = Who):
    return _ws(wid, user, ready=False).manifest(user)


@router.get("/api/m2f/w/{wid}/status")
def status(wid: str, user: dict = Who):
    return {**_ws(wid, user, ready=False).status(), "user": user.get("name")}


@router.put("/api/m2f/w/{wid}/tracker")
async def upload_tracker(wid: str, request: Request, replace: bool = False, by: str = "", user: dict = Who):
    ws = _ws(wid, user, ready=False, admin=True)
    data = await request.body()
    if not data:
        raise HTTPException(status_code=400, detail="Send the .xlsx file as the request body.")
    if len(data) > _MAX_UPLOAD:
        raise HTTPException(status_code=413, detail="Tracker is larger than 25 MB.")
    try:
        ws.save_upload(data, replace=replace, by=_by(user, {"by": by[:120]}))
    except NotMaster as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if ws.error:
        raise HTTPException(status_code=422, detail=ws.error)
    return ws.status()


@router.get("/api/m2f/w/{wid}/dashboard")
def dashboard(wid: str, asof: str | None = Month, user: dict = Who):
    return _ws(wid, user).dashboard(asof)


@router.get("/api/m2f/w/{wid}/am/{name}")
def am_workspace(wid: str, name: str, asof: str | None = Month, user: dict = Who):
    return _ws(wid, user).am_workspace(name, asof)


@router.get("/api/m2f/w/{wid}/pm/{name}")
def pm_overview(wid: str, name: str, asof: str | None = Month, user: dict = Who):
    return _ws(wid, user).pm_overview(name, asof)


@router.get("/api/m2f/w/{wid}/projects")
def projects(wid: str, hidden: bool = True, user: dict = Who):
    return {"projects": _ws(wid, user).project_rows(include_hidden=hidden)}


@router.get("/api/m2f/w/{wid}/projects/{pid}")
def project(wid: str, pid: str, user: dict = Who):
    detail = _ws(wid, user).project_detail(pid)
    if detail is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return detail


# ── Monday2Friday as the master ──────────────────────────────────────────────
def _edit(call):
    try:
        return call()
    except NotMaster as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail="Project not found")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/m2f/w/{wid}/adopt")
def adopt(wid: str, payload: dict = Body(default={}), user: dict = Who):
    ws = _ws(wid, user, admin=True)
    if payload.get("confirm") is not True:
        raise HTTPException(status_code=400, detail="Send {\"confirm\": true} to make Monday2Friday the master.")
    return _edit(lambda: ws.adopt(_by(user, payload)))


@router.post("/api/m2f/w/{wid}/projects", status_code=201)
def add_project(wid: str, payload: dict = Body(...), user: dict = Who):
    ws = _ws(wid, user)
    return _edit(lambda: ws.create_project(payload, _by(user, payload)))


@router.patch("/api/m2f/w/{wid}/projects/{pid}")
def edit_project(wid: str, pid: str, payload: dict = Body(...), user: dict = Who):
    ws = _ws(wid, user)
    return _edit(lambda: ws.update_project(pid, payload, _by(user, payload)))


@router.put("/api/m2f/w/{wid}/projects/{pid}/forecast")
def edit_forecast(wid: str, pid: str, payload: dict = Body(...), user: dict = Who):
    ws = _ws(wid, user)
    if payload.get("move_to"):
        return _edit(lambda: ws.move_forecast(pid, str(payload.get("period") or ""), str(payload["move_to"]),
                                              _by(user, payload), bool(payload.get("merge"))))
    return _edit(lambda: ws.set_forecast(pid, str(payload.get("period") or ""), payload.get("amount"),
                                         payload.get("status"), _by(user, payload)))


@router.post("/api/m2f/w/{wid}/accounts", status_code=201)
def add_account(wid: str, payload: dict = Body(...), user: dict = Who):
    ws = _ws(wid, user, admin=True)
    return _edit(lambda: ws.add_account(str(payload.get("name") or ""), payload.get("parent"),
                                        str(payload.get("code") or "").strip() or None, _by(user, payload)))


# ── monday.com, linked to projects ──────────────────────────────────────────
def _monday(call):
    from m2f.links.monday import MondayError
    try:
        return call()
    except KeyError:                       # before LookupError, which KeyError is a kind of
        raise HTTPException(status_code=404, detail="Project not found")
    except LookupError:
        raise HTTPException(status_code=404, detail="monday.com isn't linked to this workspace")
    except MondayError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/api/m2f/w/{wid}/projects/{pid}/monday")
def project_monday(wid: str, pid: str, user: dict = Who):
    ws = _ws(wid, user)
    return _monday(lambda: ws.monday_for(pid))


@router.get("/api/m2f/w/{wid}/monday/search")
def monday_search(wid: str, q: str = Query(default="", max_length=200), user: dict = Who):
    ws = _ws(wid, user, ready=False)
    return {"items": _monday(lambda: ws.monday_search(q))}


@router.put("/api/m2f/w/{wid}/projects/{pid}/monday")
def link_monday(wid: str, pid: str, payload: dict = Body(...), user: dict = Who):
    ws = _ws(wid, user)
    item_id = str(payload.get("item_id") or "").strip()
    if not item_id.isdigit():
        raise HTTPException(status_code=400, detail="item_id must be a monday item number")
    return _monday(lambda: ws.link_monday(pid, item_id, _by(user, payload)))


@router.delete("/api/m2f/w/{wid}/projects/{pid}/monday")
def unlink_monday(wid: str, pid: str, by: str = "", user: dict = Who):
    ws = _ws(wid, user)
    return _monday(lambda: ws.unlink_monday(pid, _by(user, {"by": by[:120]})))


# ── Emails from a project ───────────────────────────────────────────────────
@router.get("/api/m2f/w/{wid}/email-templates")
def email_templates(wid: str, user: dict = Who):
    ws = _ws(wid, user, ready=False)
    return {"templates": ws.email_templates(include_retired=ws.definition.is_admin(user)),
            "can_edit": ws.definition.is_admin(user)}


@router.post("/api/m2f/w/{wid}/email-templates", status_code=201)
def add_email_template(wid: str, payload: dict = Body(...), user: dict = Who):
    ws = _ws(wid, user, ready=False, admin=True)
    return _edit(lambda: ws.save_template({**payload, "id": None}, _by(user, payload)))


@router.put("/api/m2f/w/{wid}/email-templates/{tid}")
def edit_email_template(wid: str, tid: str, payload: dict = Body(...), user: dict = Who):
    ws = _ws(wid, user, ready=False, admin=True)
    return _edit(lambda: ws.save_template({**payload, "id": tid}, _by(user, payload)))


@router.post("/api/m2f/w/{wid}/projects/{pid}/email")
def render_email(wid: str, pid: str, payload: dict = Body(...), asof: str | None = Month, user: dict = Who):
    ws = _ws(wid, user)
    try:
        return ws.render_email(pid, str(payload.get("template") or ""), _by(user, payload), asof)
    except KeyError:                       # before LookupError, which KeyError is a kind of
        raise HTTPException(status_code=404, detail="Project not found")
    except LookupError:
        raise HTTPException(status_code=404, detail="No such email template")


@router.post("/api/m2f/w/{wid}/projects/{pid}/emails", status_code=201)
def log_email(wid: str, pid: str, payload: dict = Body(...), user: dict = Who):
    ws = _ws(wid, user)
    return _edit(lambda: ws.log_email(pid, payload, _by(user, payload)))


@router.get("/api/m2f/w/{wid}/history")
def history(wid: str, limit: int = Query(default=200, ge=1, le=5000), user: dict = Who):
    return {"history": _ws(wid, user, ready=False).history(limit=limit)}


@router.get("/api/m2f/w/{wid}/projects/{pid}/history")
def project_history(wid: str, pid: str, user: dict = Who):
    return {"history": _ws(wid, user, ready=False).history(pid)}


@router.get("/api/m2f/w/{wid}/accounts")
def accounts(wid: str, asof: str | None = Month, user: dict = Who):
    return _ws(wid, user).accounts(asof)


@router.get("/api/m2f/w/{wid}/people")
def people(wid: str, user: dict = Who):
    ws = _ws(wid, user)
    return {"people": ws.people(), "assignments": ws.assignments()}


@router.put("/api/m2f/w/{wid}/assignments")
def set_assignment(wid: str, payload: dict = Body(...), user: dict = Who):
    ws = _ws(wid, user, admin=True)
    try:
        ws.set_assignment(payload.get("kind", ""), str(payload.get("subject", "")).strip(),
                          payload.get("person"), _by(user, payload))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"assignments": ws.assignments()}


@router.get("/api/m2f/w/{wid}/freezes")
def freezes(wid: str, user: dict = Who):
    return {"freezes": _ws(wid, user).freezes()}


@router.post("/api/m2f/w/{wid}/freezes")
def freeze(wid: str, payload: dict = Body(default={}), user: dict = Who):
    return _ws(wid, user, admin=True).freeze(str(payload.get("label", "")), _by(user, payload))


@router.get("/api/m2f/w/{wid}/review/{freeze_id}")
def review(wid: str, freeze_id: int, asof: str | None = Month, user: dict = Who):
    result = _ws(wid, user).review(freeze_id, asof)
    if result["freeze"] is None:
        raise HTTPException(status_code=404, detail="Freeze not found")
    return result


@router.put("/api/m2f/w/{wid}/review/{freeze_id}/notes/{pid}")
def review_note(wid: str, freeze_id: int, pid: str, payload: dict = Body(...), user: dict = Who):
    _ws(wid, user).save_note(freeze_id, pid, payload.get("reason"), payload.get("next_action"),
                             payload.get("owner"), _by(user, payload))
    return {"saved": True}


@router.get("/api/m2f/w/{wid}/variations")
def variations(wid: str, open_only: bool = False, user: dict = Who):
    return {"variations": _ws(wid, user).variations(open_only)}


@router.post("/api/m2f/w/{wid}/variations", status_code=201)
def add_variation(wid: str, payload: dict = Body(...), user: dict = Who):
    try:
        return _ws(wid, user).save_variation(payload, _by(user, payload))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/api/m2f/w/{wid}/variations/{vid}")
def update_variation(wid: str, vid: int, payload: dict = Body(...), user: dict = Who):
    try:
        return _ws(wid, user).save_variation(payload, _by(user, payload), vid)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail="Variation not found")


@router.get("/api/m2f/w/{wid}/questions")
def questions(wid: str, user: dict = Who):
    ws = _ws(wid, user)
    return {"questions": ws.questions(), "owner": ws.definition.owner, "can_answer": ws.definition.is_admin(user)}


@router.put("/api/m2f/w/{wid}/questions/{qid}")
def answer(wid: str, qid: str, payload: dict = Body(...), user: dict = Who):
    ws = _ws(wid, user, admin=True)
    try:
        ws.record_decision(qid, payload.get("choice"), payload.get("answer"), _by(user, payload))
    except KeyError:
        raise HTTPException(status_code=404, detail="Unknown question")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"questions": ws.questions()}


@router.get("/api/m2f/w/{wid}/issues")
def issues(wid: str, code: str | None = None, user: dict = Who):
    ws = _ws(wid, user)
    return {"issues": [asdict(i) for i in ws.result.issues if code is None or i.code == code]}


@router.get("/api/m2f/w/{wid}/export.xlsx")
def export(wid: str, asof: str | None = Month, user: dict = Who):
    from datetime import date
    data = _ws(wid, user).export_workbook(user.get("name"), asof)
    name = f"monday2friday-{wid}-{date.today():%Y-%m-%d}.xlsx"
    return Response(content=data, headers={"Content-Disposition": f'attachment; filename="{name}"'},
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/api/m2f/w/{wid}/roadmap")
def roadmap(wid: str, user: dict = Who):
    return {"roadmap": _ws(wid, user, ready=False).roadmap()}


# ── The access code ─────────────────────────────────────────────────────────
_access = None


def access() -> AccessCode:
    global _access
    root = platform().data_root
    if _access is None or _access.path.parent != Path(root):
        _access = AccessCode(root)
    return _access


def _with_pass(body: dict, request: Request) -> JSONResponse:
    value, max_age = access().make_cookie()
    resp = JSONResponse(body)
    resp.set_cookie(ACCESS_COOKIE, value, max_age=max_age, httponly=True, samesite="lax",
                    secure=request.url.scheme == "https", path="/")
    return resp


@router.get("/api/m2f/access")
def access_status(request: Request, user: dict = Depends(auth.require_user)):
    a = access()
    locked = a.locked_for(user, request.cookies.get(ACCESS_COOKIE))
    # 6 Dec (James: "same method as for the other 2 screens we put a passcode on"): the code is made on the server,
    # never on the page, so nobody who merely has it can change it or turn it off. Settings no longer offers it.
    return {**a.info(), "applies_to_you": a.applies_to(user), "locked": locked,
            "can_manage": False, "set_on_server": True}


@router.post("/api/m2f/unlock")
def unlock(request: Request, payload: dict = Body(...), user: dict = Depends(auth.require_user)):
    a = access()
    if not a.configured():
        return {"unlocked": True}
    who = request.client.host if request.client else "unknown"
    if a.too_many(who):
        raise HTTPException(status_code=429, detail="Too many wrong codes. Wait a quarter of an hour, then try again.")
    if not a.check(str(payload.get("code") or "")):
        a.failed(who)
        raise HTTPException(status_code=401, detail="That isn't the access code.")
    a.succeeded(who)
    return _with_pass({"unlocked": True}, request)


SET_ON_SERVER = ("The Monday2Friday passcode is made on the server, the same way as the Daily Sales and Regional "
                 "Revenue ones (add_live_orders_to_portal.py --m2f-passcode). Ask James Gray for a new one.")


@router.post("/api/m2f/access")
def set_access_code(request: Request, payload: dict = Body(default={}), user: dict = Who):
    """6 Dec: refused for everyone. On the office link nobody signs in, so every visitor counted as an admin here and
    anyone who had the code could change it or turn it off. Only the server command sets it now (it writes the same
    _access.json, so the lock, the 30-day pass and Lock work as before); to turn it off, delete _access.json there."""
    raise HTTPException(status_code=403, detail=SET_ON_SERVER)


@router.get("/m2f/lock", include_in_schema=False)
def lock(request: Request):
    from fastapi.responses import RedirectResponse
    resp = RedirectResponse(url="/m2f", status_code=302)
    resp.delete_cookie(ACCESS_COOKIE, path="/")
    return resp


# ── Invoicing rules ─────────────────────────────────────────────────────────
_invoicing = None


def invoicing():
    """The register lives beside the workspaces' stores, so tests that point the router at a
    temporary platform get a temporary register too."""
    global _invoicing
    from m2f.invoicing import InvoicingRules
    root = platform().data_root
    if _invoicing is None or _invoicing.path.parent != Path(root):
        _invoicing = InvoicingRules(root)
    return _invoicing


def _suggestions(user: dict) -> dict:
    """Account names and team members from the workspaces this person can open, for the pickers."""
    accounts, people = [], []
    p = platform()
    for definition in p.registry.visible_to(user):
        try:
            ws = p.workspace(definition.id)
            people += [n for n in ws.team_names() if n not in people]
            if ws.ready():
                accounts += [a for a in ws.account_order() if a not in accounts]
        except Exception:                                   # a workspace with no data yet still lets the page load
            continue
    return {"accounts": accounts, "people": people}


def _rules(call):
    try:
        return call()
    except KeyError:
        raise HTTPException(status_code=404, detail="No such customer")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/m2f/invoicing")
def invoicing_list(q: str = Query(default="", max_length=200), account: str = Query(default="", max_length=200),
                   incomplete: bool = False, user: dict = Who):
    from m2f.invoicing import CHOICES, COLUMNS
    reg = invoicing()
    return {"rows": reg.rows(q, account, incomplete), "summary": reg.summary(), "choices": CHOICES,
            "columns": [{"field": f, "label": l} for f, l in COLUMNS], "suggestions": _suggestions(user),
            "can_admin": _platform_admin(user)}


@router.get("/api/m2f/invoicing/export.xlsx")
def invoicing_export(user: dict = Who):
    from datetime import date
    data = invoicing().workbook(user.get("name"))
    return Response(content=data, headers={"Content-Disposition": f'attachment; filename="invoicing-rules-{date.today():%Y-%m-%d}.xlsx"'},
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.post("/api/m2f/invoicing/import")
async def invoicing_import(request: Request, apply: bool = False, by: str = "", user: dict = Who):
    if not _platform_admin(user):
        raise HTTPException(status_code=403, detail="Only Monday2Friday admins can import invoicing rules.")
    data = await request.body()
    if not data:
        raise HTTPException(status_code=400, detail="Send the .xlsx or .csv file as the request body.")
    if len(data) > _MAX_UPLOAD:
        raise HTTPException(status_code=413, detail="The file is larger than 25 MB.")
    return _rules(lambda: invoicing().import_sheet(data, _by(user, {"by": by[:120]}), apply))


@router.get("/api/m2f/invoicing/{code}/history")
def invoicing_history(code: str, user: dict = Who):
    return {"history": _rules(lambda: invoicing().history(code))}


@router.put("/api/m2f/invoicing/{code}")
def invoicing_save(code: str, payload: dict = Body(...), user: dict = Who):
    return _rules(lambda: invoicing().save(code, payload, _by(user, payload)))


@router.delete("/api/m2f/invoicing/{code}")
def invoicing_remove(code: str, by: str = "", user: dict = Who):
    if not _platform_admin(user):
        raise HTTPException(status_code=403, detail="Only Monday2Friday admins can remove a customer.")
    _rules(lambda: invoicing().remove(code, _by(user, {"by": by[:120]})))
    return {"removed": True}


# ── Help ────────────────────────────────────────────────────────────────────
def _optional_ws(wid: str | None, user: dict):
    if not wid:
        return None
    try:
        definition = platform().registry.get(wid)
    except KeyError:
        return None
    return definition if definition.allows(user) else None


@router.get("/api/m2f/help/guide")
def help_guide(user: dict = Who):
    h = helpdesk()
    return {**h.guide(), "ai_available": h.ai_available()}


@router.get("/api/m2f/help/faq")
def help_faq(q: str = "", w: str | None = None, user: dict = Who):
    h, ws = helpdesk(), _optional_ws(w, user)
    return {"faq": h.search(q, ws, limit=8) if q.strip() else h.faqs(ws)}


@router.post("/api/m2f/help/ask")
def help_ask(payload: dict = Body(...), user: dict = Who):
    try:
        return helpdesk().ask(str(payload.get("question", "")), _by(user, payload),
                              _optional_ws(payload.get("workspace"), user))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/m2f/help/feedback")
def help_feedback(payload: dict = Body(...), user: dict = Who):
    try:
        helpdesk().feedback(int(payload.get("id", 0)), bool(payload.get("helpful")))
    except (KeyError, ValueError):
        raise HTTPException(status_code=404, detail="Question not found")
    return {"saved": True}


@router.get("/api/m2f/help/log")
def help_log(open_only: bool = False, user: dict = Who):
    if not _platform_admin(user):
        raise HTTPException(status_code=403, detail="Only Monday2Friday admins can see the question log.")
    return {"questions": helpdesk().log(only_open=open_only)}


# ── MCP ─────────────────────────────────────────────────────────────────────
@router.post("/mcp/m2f")
async def mcp_endpoint(request: Request, user: dict = Who):
    try:
        message = await request.json()
    except ValueError:
        return JSONResponse(status_code=400, content={"jsonrpc": "2.0", "id": None,
                                                      "error": {"code": -32700, "message": "Parse error"}})
    reply = mcp_server.handle(message, platform(), helpdesk(), user)
    if reply is None:
        return Response(status_code=202)
    return JSONResponse(reply)


@router.get("/mcp/m2f", include_in_schema=False)
def mcp_no_stream():
    return Response(status_code=405, headers={"Allow": "POST"})
