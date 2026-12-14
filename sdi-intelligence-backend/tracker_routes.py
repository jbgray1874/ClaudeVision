"""
Programme tracker endpoints for the SDI Intelligence portal (PM-01, Jira SCRUM-363). Written 30 Nov 2026.

James (30 Nov): "another page / link below estimating and live orders so we can track all these jira / reporting
items which are also easily exportable for Marc to track and update and send back to us any changes".

    from tracker_routes import router as tracker_router
    app.include_router(tracker_router)          (add_live_orders_to_portal.py does it)

The item list (TRACKER_ITEMS, sagex3/tracker/tracker_items.json) is built from Jira by build_tracker.py and arrives with
the repo copy (robocopy). What people type on the page (status, priority, owner, next action, answer, notes) is kept
on the server in TRACKER_RUNS\\edits.json, newest per item and field, with who and when, and every change is appended to
changes.jsonl. Nothing here touches Jira, Access or Sage X3: James brings the changes back to Jira (Download changes).

14 Dec (James: "able to view the tracker from phone if you click on the SDI Intelligence Tracker link from within outlook
on your phone and it resolves permissions, and also can play the .wav file"): on the portal's outside address (the App
Proxy one, SDI_PUBLIC_HOSTS) a person signed in with Microsoft is let in without the key - the page sends anyone not
signed in to Microsoft's sign-in first, then back. Inside the office nothing changes (the key, as before). The
portal's outside guard lets /api/tracker through (add_live_orders_to_portal.py adds it to app.py's allow-list).

Endpoints (X-SDI-Key, or a Microsoft sign-in on the outside address, on all but the page):
    GET  /api/tracker/page                     the page (shown in the portal's frame)
    GET  /api/tracker/items                    the items, with what was typed on top
    POST /api/tracker/edit                     {id, field, value, by}
    POST /api/tracker/new                      {title, group, ..., by}: an item that isn't in Jira yet
    GET  /api/tracker/export?audience=acuity|sdi&format=xlsx|html
                                               the Excel copy (Summary, Tracker, Reports, Read me) or a read-only web
                                               page (tracker_export.py, 30 Nov); Acuity's leaves out finance-only items
    POST /api/tracker/import?name=             body = an edited copy: the changes it holds, not yet taken in
    POST /api/tracker/import/apply             {token, take: [n, ...], by}: take those changes in
    GET  /api/tracker/changes?since=           every change typed or imported (?xlsx=1 for Excel)
    GET  /api/tracker/briefing?v=internal      the latest spoken briefing (the Tracker email's sound file), to play
"""
import datetime as dt
import io
import json
import os
import re
import secrets
import threading
from pathlib import Path

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import FileResponse, Response

import config

router = APIRouter(prefix="/api/tracker", tags=["tracker"])

ITEMS = Path(os.getenv("TRACKER_ITEMS", r"C:\SDI_X3\repo\sagex3\tracker\tracker_items.json"))
RUNS = Path(os.getenv("TRACKER_RUNS", str(Path.home() / "SDI_X3_runs" / "tracker")))
PAGE = Path(os.getenv("TRACKER_PAGE", str(Path(__file__).with_name("tracker_page.html"))))
EDITABLE = ("status", "priority", "owner", "next_action", "answer", "notes")
LABELS = {"status": "Status", "priority": "Priority", "owner": "Owner", "next_action": "Next action",
          "answer": "Answer / update", "notes": "Notes"}
COLS = [("id", "ID"), ("ref", "Ref"), ("jira", "Jira"), ("group", "Group"), ("area", "Area"), ("title", "Item"),
        ("coverage", "Our tools cover it?"), ("gap", "Still missing"), ("status", "Status"), ("priority", "Priority"), ("owner", "Owner"), ("next_action", "Next action"),
        ("answer", "Answer / update"), ("notes", "Notes"), ("raised_by", "Raised by"), ("raised", "Raised"),
        ("changed", "Last change")]
MAX_BYTES = 20 * 1024 * 1024
_lock = threading.Lock()
_imports = {}                                    # token -> {"at", "name", "changes": [...]}


DIGEST_HOME = Path(os.getenv("DIGEST_HOME", r"C:\ProgramData\SDI\tracker_digest"))


def _outside(request):
    """True when the request came in on the portal's outside address (SDI_PUBLIC_HOSTS) with sign-in set up."""
    try:
        import auth
        return bool(request is not None and auth.ENABLED and auth.PUBLIC_HOSTS
                    and auth.request_host(request) in auth.PUBLIC_HOSTS)
    except Exception:                                    # noqa: BLE001 - no sign-in module: the key, as before
        return False


def _person(request):
    """The person signed in with Microsoft on the outside address, or None."""
    if not _outside(request):
        return None
    import auth
    u = auth.current_user(request)
    return u if u and u.get("kind") != "anonymous" else None


def _check_key(key, request=None):
    if _person(request):
        return
    if config.API_KEY and key != config.API_KEY:
        raise HTTPException(status_code=401, detail="Sign in, or present a valid X-SDI-Key")


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def _base():
    try:
        return json.loads(ITEMS.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise HTTPException(status_code=500, detail=f"The item list can't be read ({ITEMS}): {e}")


def _edits():
    f = RUNS / "edits.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (OSError, ValueError):
        return {}


def _save_edits(ed):
    RUNS.mkdir(parents=True, exist_ok=True)
    tmp = RUNS / "edits.json.tmp"
    tmp.write_text(json.dumps(ed, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(RUNS / "edits.json")


def _log(entry):
    RUNS.mkdir(parents=True, exist_ok=True)
    with open(RUNS / "changes.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _clean(v, n=4000):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(v if v is not None else "")).strip()[:n]


def _merged():
    """The items with what was typed on top: each editable field shows the newest typed value, and 'changed' the
    newest change on the item (who, when)."""
    doc, ed = _base(), _edits()
    items = []
    for it in doc.get("items", []) + ed.get("_new", {}).get("items", []):
        it = dict(it)
        it.setdefault("next_action", ""), it.setdefault("notes", "")
        last = None
        for f, e in (ed.get(it["id"]) or {}).items():
            if f in EDITABLE:
                it[f] = e.get("v", "")
                if not last or e.get("at", "") > last["at"]:
                    last = e
        it["changed"] = f"{last['by']}, {last['at'][:16].replace('T', ' ')}" if last else ""
        it["changed_at"] = last["at"] if last else ""
        items.append(it)
    return doc, items


def _set(ed, iid, field, value, by, how):
    """One change: stored (newest wins) and logged. Returns the change, or None when nothing changed."""
    _, items = _merged()
    cur = next((i for i in items if i["id"] == iid), None)
    if cur is None:
        raise HTTPException(status_code=404, detail=f"No item {iid}")
    old = cur.get(field, "") or ""
    if _clean(old) == value:
        return None
    ent = {"v": value, "by": by, "at": _now(), "how": how}
    ed.setdefault(iid, {})[field] = ent
    ch = {"at": ent["at"], "by": by, "how": how, "id": iid, "ref": cur.get("ref", ""), "jira": cur.get("jira", ""),
          "field": field, "old": old, "new": value}
    _log(ch)
    return ch


# ------------------------------------------------------------------ page and items
@router.get("/page")
def page(request: Request):
    if _outside(request) and not _person(request):     # from a phone / outside: Microsoft sign-in first, then back
        import auth
        return auth.login_redirect(request)
    if not PAGE.exists():
        raise HTTPException(status_code=404, detail=f"Page not found: {PAGE}")
    return FileResponse(PAGE, media_type="text/html", headers={"Cache-Control": "no-store"})


@router.get("/items")
def items(request: Request, x_sdi_key: str = Header(default="")):
    _check_key(x_sdi_key, request)
    doc, its = _merged()
    return {"built": doc.get("built"), "sources": doc.get("sources", []), "jira_url": doc.get("jira_url", ""),
            "items": its, "editable": list(EDITABLE)}


@router.post("/edit")
async def edit(request: Request, x_sdi_key: str = Header(default="")):
    _check_key(x_sdi_key, request)
    b = await request.json()
    field, by = b.get("field"), _clean(b.get("by"), 60)
    if field not in EDITABLE:
        raise HTTPException(status_code=400, detail="That field can't be changed here")
    if not by:
        raise HTTPException(status_code=400, detail="Type your name first (it's kept with each change)")
    with _lock:
        ed = _edits()
        ch = _set(ed, _clean(b.get("id"), 40), field, _clean(b.get("value")), by, "typed")
        if ch:
            _save_edits(ed)
    return {"ok": True, "changed": bool(ch)}


@router.post("/new")
async def new(request: Request, x_sdi_key: str = Header(default="")):
    """An item that isn't in Jira yet (e.g. raised in a meeting): kept here until James adds it to Jira."""
    _check_key(x_sdi_key, request)
    b = await request.json()
    by, title = _clean(b.get("by"), 60), _clean(b.get("title"), 300)
    if not by or not title:
        raise HTTPException(status_code=400, detail="Your name and the item are needed")
    with _lock:
        ed = _edits()
        nw = ed.setdefault("_new", {"items": []})
        iid = f"NEW-{len(nw['items']) + 1:03d}"
        it = dict(id=iid, ref=iid, jira="", parent="", group=_clean(b.get("group"), 60) or "New (not in Jira yet)",
                  area=_clean(b.get("area"), 60), title=title, status="Open", priority=_clean(b.get("priority"), 10),
                  owner=_clean(b.get("owner"), 60), raised_by=by, raised=dt.date.today().strftime("%d.%m.%y"),
                  answer="", finance_only=False, kind="New", jira_updated="")
        nw["items"].append(it)
        _log({"at": _now(), "by": by, "how": "new item", "id": iid, "ref": iid, "jira": "", "field": "item",
              "old": "", "new": title})
        _save_edits(ed)
    return {"ok": True, "id": iid}


# ------------------------------------------------------------------ Excel out and back in
def _xlsx(rows, cols, title, readme, yellow=()):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = title
    ws.append([c[1] for c in cols])
    hdr, yel = PatternFill("solid", fgColor="282928"), PatternFill("solid", fgColor="FFF6C7")
    for i, (k, _) in enumerate(cols, 1):
        c = ws.cell(1, i)
        c.font, c.fill = Font(bold=True, color="F5D947"), hdr
    for r in rows:
        ws.append([r.get(k, "") for k, _ in cols])
    widths = {"id": 12, "ref": 13, "jira": 11, "group": 20, "area": 16, "title": 60, "status": 13, "priority": 9,
              "owner": 14, "next_action": 34, "answer": 50, "notes": 34, "raised_by": 12, "raised": 10, "changed": 22,
              "at": 18, "by": 16, "coverage": 12, "gap": 45, "how": 14, "field": 14, "old": 40, "new": 40}
    for i, (k, _) in enumerate(cols, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = widths.get(k, 14)
        if k in yellow:
            for rr in range(2, ws.max_row + 1):
                ws.cell(rr, i).fill = yel
        for rr in range(2, ws.max_row + 1):
            ws.cell(rr, i).alignment = Alignment(wrap_text=k in ("title", "answer", "next_action", "notes", "old", "new", "gap"),
                                                 vertical="top")
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    rm = wb.create_sheet("Read me")
    for line in readme:
        rm.append([line])
    rm.column_dimensions["A"].width = 120
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


@router.get("/export")
def export(request: Request, x_sdi_key: str = Header(default=""), audience: str = "acuity", format: str = "xlsx"):
    _check_key(x_sdi_key, request)
    doc, its = _merged()
    if audience != "sdi":
        its = [i for i in its if not (i.get("finance_only") or i.get("sdi_only"))]   # sdi_only: 1 Dec
    import tracker_export as tx                                # 30 Nov: the presentable copies
    its.sort(key=lambda i: (tx.group_key(i["group"]), i.get("ref") or i["id"]))
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    who = "Acuity" if audience != "sdi" else "SDI"
    if format == "html":
        page = tx.report_html(its, audience, doc.get("built"), doc.get("jira_url", ""))
        return Response(page.encode("utf-8"), media_type="text/html; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="SDI_SageX3_tracker_{who}_{stamp}.html"',
                                 "Cache-Control": "no-store"})
    data = tx.report_xlsx(its, COLS, EDITABLE, audience, doc.get("built"), doc.get("jira_url", ""))
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="SDI_SageX3_tracker_{who}_{stamp}.xlsx"',
                             "Cache-Control": "no-store"})


@router.post("/import")
async def import_copy(request: Request, x_sdi_key: str = Header(default=""), name: str = ""):
    """Read an edited copy and list what it changes. Nothing is taken in yet."""
    _check_key(x_sdi_key, request)
    body = await request.body()
    if not body or len(body) > MAX_BYTES:
        raise HTTPException(status_code=400, detail="Empty file, or over 20 MB")
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(body), read_only=True, data_only=True)
    except Exception:
        raise HTTPException(status_code=400, detail="That isn't an Excel workbook (.xlsx)")
    ws = wb["Tracker"] if "Tracker" in wb.sheetnames else wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise HTTPException(status_code=400, detail="The workbook is empty")
    head = [str(h or "").strip().lower() for h in rows[0]]
    by_label = {lab.lower(): k for k, lab in COLS}
    idx = {by_label[h]: i for i, h in enumerate(head) if h in by_label}
    if "id" not in idx or "title" not in idx:
        raise HTTPException(status_code=400, detail="This isn't a tracker export: it needs the ID and Item columns")
    _, its = _merged()
    cur = {i["id"]: i for i in its}
    changes, unknown = [], []
    for r in rows[1:]:
        g = lambda k: _clean(r[idx[k]]) if k in idx and idx[k] < len(r) else None
        iid, title = g("id"), g("title")
        if not iid and not title:
            continue
        if not iid:
            changes.append({"kind": "new", "id": "", "ref": "", "field": "item", "old": "", "new": title,
                            "fields": {k: g(k) or "" for k in EDITABLE + ("group", "area")}})
            continue
        it = cur.get(iid)
        if not it:
            unknown.append(iid)
            continue
        for f in EDITABLE:
            v = g(f)
            if v is None:
                continue
            if v != _clean(it.get(f)):
                changes.append({"kind": "change", "id": iid, "ref": it.get("ref") or iid, "title": it["title"][:90],
                                "field": f, "label": LABELS[f], "old": it.get(f) or "", "new": v})
    token = secrets.token_hex(8)
    with _lock:
        for t in [t for t, v in _imports.items() if v["at"] < _now()[:10]]:
            _imports.pop(t, None)
        _imports[token] = {"at": _now(), "name": _clean(name, 120), "changes": changes}
    return {"token": token, "name": _clean(name, 120), "changes": changes, "unknown": unknown[:50],
            "rows": len(rows) - 1}


@router.post("/import/apply")
async def import_apply(request: Request, x_sdi_key: str = Header(default="")):
    _check_key(x_sdi_key, request)
    b = await request.json()
    by = _clean(b.get("by"), 60)
    if not by:
        raise HTTPException(status_code=400, detail="Type your name first (it's kept with each change)")
    with _lock:
        imp = _imports.get(b.get("token") or "")
        if not imp:
            raise HTTPException(status_code=404, detail="That import has expired - import the file again")
        take = set(int(n) for n in b.get("take") or [])
        ed, done = _edits(), 0
        src = f"imported from {imp['name'] or 'a copy'}"
        for n, ch in enumerate(imp["changes"]):
            if n not in take:
                continue
            if ch["kind"] == "change":
                done += bool(_set(ed, ch["id"], ch["field"], ch["new"], f"{by} ({src})", "imported"))
            else:
                nw = ed.setdefault("_new", {"items": []})
                iid = f"NEW-{len(nw['items']) + 1:03d}"
                f = ch["fields"]
                nw["items"].append(dict(id=iid, ref=iid, jira="", parent="", group=f.get("group") or "New (not in Jira yet)",
                                        area=f.get("area", ""), title=ch["new"], status=f.get("status") or "Open",
                                        priority=f.get("priority", ""), owner=f.get("owner", ""), raised_by=by,
                                        raised=dt.date.today().strftime("%d.%m.%y"), answer=f.get("answer", ""),
                                        notes=f.get("notes", ""), next_action=f.get("next_action", ""),
                                        finance_only=False, kind="New", jira_updated=""))
                _log({"at": _now(), "by": f"{by} ({src})", "how": "new item (imported)", "id": iid, "ref": iid,
                      "jira": "", "field": "item", "old": "", "new": ch["new"]})
                done += 1
        _save_edits(ed)
        _imports.pop(b.get("token"), None)
    return {"ok": True, "taken": done}


@router.get("/changes")
def changes(request: Request, x_sdi_key: str = Header(default=""), since: str = "", xlsx: int = 0):
    _check_key(x_sdi_key, request)
    out = []
    f = RUNS / "changes.jsonl"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not since or e.get("at", "") >= since:
                out.append(e)
    out.reverse()
    if not xlsx:
        return {"changes": out[:2000], "total": len(out)}
    cols = [("at", "When"), ("by", "Who"), ("how", "How"), ("id", "ID"), ("ref", "Ref"), ("jira", "Jira"),
            ("field", "Field"), ("old", "Was"), ("new", "Now")]
    data = _xlsx(out, cols, "Changes", ["Every change typed on the tracker page or imported from a copy, newest first.",
                                         "James brings these back into Jira."])
    name = f"SDI_SageX3_tracker_changes_{dt.datetime.now():%Y-%m-%d_%H%M}.xlsx"
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


# 14 Dec: the spoken briefing the Tracker email carries, as a link anyone can tap on a phone (signed in with Microsoft
# on the outside address, or with the key). v = the email's view: internal (default) or finance.
@router.get("/briefing")
def briefing(request: Request, v: str = "internal", x_sdi_key: str = Header(default="")):
    if _outside(request) and not _person(request):
        import auth
        return auth.login_redirect(request)
    _check_key(x_sdi_key, request)
    v = re.sub(r"[^a-z_]", "", (v or "internal").lower()) or "internal"
    got = [f for f in (DIGEST_HOME / f"briefing_{v}.mp3", DIGEST_HOME / f"briefing_{v}.wav") if f.exists()]
    if not got:
        raise HTTPException(status_code=404, detail="No briefing has been made yet - it comes with the 9am and 5pm email")
    f = max(got, key=lambda x: x.stat().st_mtime)
    return FileResponse(f, media_type="audio/mpeg" if f.suffix == ".mp3" else "audio/wav",
                        headers={"Cache-Control": "no-store", "Content-Disposition": f'inline; filename="{f.name}"'})

