"""
Live Orders endpoints for the SDI Intelligence portal. Written 20 Nov 2026 (history + regenerate added the same day).

Mount in app.py with two lines (add_live_orders_to_portal.py does it):
    from live_orders_routes import router as live_orders_router
    app.include_router(live_orders_router)

The workbooks live in Production's folder (K:\\Operations\\Reporting\\LiveOrders). Every generation is a new pair,
SDI_Live_Orders_<date>_<time>.xlsx (to open and edit) + .json (the views), never overwritten - the folder IS the
history. Regenerate pulls fresh data from Sage X3 (read-only), builds, saves a new pair and the views refresh.

Environments (22 Nov, James: "SDI Mig / Stage choice ... We are SDI is the users' UAT"): every data endpoint takes
?env=mig (SDI Mig, test - the default) or ?env=uat (We are SDI, UAT). Each has its own runs folder and X3 exports, and
its workbooks are named SDI_Live_Orders_<MIG|UAT>_<date>_<time> in the same folder (untagged names from before 22 Nov
are SDI Mig's). One Regenerate at a time across both, to be gentle on X3.

Endpoints (X-SDI-Key on all but the dashboard page, which holds no data):
    GET  /api/live-orders/latest            the newest run's data (.json)
    GET  /api/live-orders/history           every run: when, counts, file names
    GET  /api/live-orders/run/{name}        one past run's data (.json) - the dashboard shows it
    GET  /api/live-orders/workbook/{name}   one past run's workbook (.xlsx) download
    POST /api/live-orders/regenerate        start a new run (one at a time)
    GET  /api/live-orders/regenerate        is a run going, the last result, the last log lines
    GET  /api/live-orders/status            short status for a portal tile
    GET  /api/live-orders/files             every spreadsheet in Production's folder (generated + saved by hand)
    GET  /api/live-orders/file/{name}       download one of them
    GET  /api/live-orders/preview/{name}    its tabs and first rows (xlsx_preview.py), to look without Excel
    GET  /api/live-orders/notes             Production's notes typed in the portal (25 Nov), who and when
    POST /api/live-orders/notes             save one (wo, key, value, by)
    GET  /api/live-orders/watch             Purchasing's watch list of trouble parts (16 Dec, Dave) - one for SDI
    POST /api/live-orders/watch             add or remove one ({"code", "action": "add"|"remove", "by", "note"})
    GET  /api/live-orders/capacity          capacity settings, week changes and pencilled-in jobs (4 Dec, Rachael)
    POST /api/live-orders/capacity          one change (process / week / shopweek / reserve / unreserve, by)
    POST /api/live-orders/ask               ask the user guide (guide_ask.py: Claude, or the matching guide sections)
    GET  /api/live-orders/dashboard         the dashboard page
    GET  /api/live-orders/prototypes        Prototype Live Orders (2 Dec, LO-10): open lines with a project - stock,
                                            works orders, purchase orders, shortages - from the same X3 pull
    GET  /api/live-orders/prototypes/xlsx   the same as a workbook
    GET  /api/live-orders/prototypes/page   its page (no data)
    GET  /api/live-orders/prototypes/guide  its user guide (no data)
    GET  /api/live-orders/search/data       SDI Sage X3 Search (2 Dec): ?what=parts|pos|sos|groups|live - the parts list,
                                            PO lines, SO lines, product groups from the same X3 pull; live = how
                                            current the copy is (the real-time cache, 8 Dec)
    GET  /api/live-orders/x3/live           ?env=&sets=products,stock - the same 'how current' answer for any screen
    GET  /api/live-orders/pinv/page         SDI Purchase Stock Invoice Match Sage X3 (8 Dec, SCRUM-384): its page
    GET  /api/live-orders/pinv/<what>       info | folder | list | detail | pdf | csv  (x3_invoice_match.py GETS)
    POST /api/live-orders/pinv/<what>       upload (a PDF) | read (one invoice: Claude reads it, matched to Sage X3)
    GET  /api/live-orders/recon/page        Reconciliation Sage X3 (14 Dec): Access -> file sent -> Sage X3, item by item
    GET  /api/live-orders/recon/<what>      info | data | csv | status | guide  (recon.py GETS)
    POST /api/live-orders/recon/run         Reconcile now: read Access and Sage X3 now, then compare (in the background)
    GET  /api/live-orders/search/part       ?code= - one part: its BOM through every level, where used, route, orders
    GET  /api/live-orders/search/page       its page; /search/guide its user guide (no data)
    POST /api/live-orders/prototypes/pull   pull the invoice and delivery lines (the projects' history), read-only
    GET  /api/live-orders/revenue           Regional Revenue Generation (4 Dec, board; ITS OWN PASSCODE): every invoice
                                            line with its source - in-house / China / Poland / sub-con UK / design /
                                            other overseas / unclassified (regional_revenue.py)
    POST /api/live-orders/revenue/unlock    is this the Regional Revenue passcode (its own, not Daily Sales')
    POST /api/live-orders/revenue/tags      set a product's Revenue source tag (product, source, by); who and when kept
    POST /api/live-orders/revenue/pull      read invoices, suppliers, customers and PO lines fresh, read-only
    GET  /api/live-orders/revenue/page      its page; /revenue/guide its user guide (no data)

.env (written by add_live_orders_to_portal.py; all optional):
    LIVE_ORDERS_SHARE      \\\\sdi-dc01\\shareddata$\\Shared\\Operations\\Reporting\\LiveOrders  (network path: services
                           don't see mapped drives)
    LIVE_ORDERS_SHARE_USER K:\\Operations\\Reporting\\LiveOrders  (the path shown to people, for "Copy path")
    LIVE_ORDERS_RUNS       working folder for runs (latest.json, status.json, regenerate.log)
    LIVE_ORDERS_HOME       folder holding run_x3.py (C:\\SDI_X3\\repo\\sagex3\\production\\live_orders)
    LIVE_ORDERS_ROUTES     optional: a route load file instead of X3 routings (ignored if the file isn't there)
    LIVE_ORDERS_PYTHON     python to run it with (default: the portal's own)
    X3_API_CONFIG, X3_EXPORT_DIR  passed through to the X3 pull (the read-only connected-application settings)
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

from fastapi import APIRouter, Body, Header, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from starlette.concurrency import run_in_threadpool

import config

router = APIRouter(prefix="/api/live-orders", tags=["live-orders"])

RUNS = Path(os.getenv("LIVE_ORDERS_RUNS", str(Path.home() / "SDI_X3_runs")))
SHARE = Path(os.getenv("LIVE_ORDERS_SHARE", r"\\sdi-dc01\shareddata$\Shared\Operations\Reporting\LiveOrders"))
SHARE_USER = os.getenv("LIVE_ORDERS_SHARE_USER", r"K:\Operations\Reporting\LiveOrders")
HOME = Path(os.getenv("LIVE_ORDERS_HOME", r"C:\SDI_X3\repo\sagex3\production\live_orders"))
ROUTES = os.getenv("LIVE_ORDERS_ROUTES", "")
PYTHON = os.getenv("LIVE_ORDERS_PYTHON", sys.executable)
DASHBOARD = Path(os.getenv("LIVE_ORDERS_DASHBOARD", str(Path(__file__).with_name("live_orders_dashboard.html"))))
NAME = re.compile(r"^SDI_Live_Orders_(?:(MIG|UAT|LIVE)_)?\d{4}-\d\d-\d\d_\d{4,6}$")   # only our own files can be asked for
ENVS = {"mig": {"label": "SDI Mig (test)", "tag": "MIG"}, "uat": {"label": "We are SDI (UAT)", "tag": "UAT"}}

_proc = {"p": None, "started": None, "env": None}
_lock = threading.Lock()
_meta_cache = {}                                           # path -> (mtime, meta)


def _check_key(key):
    if config.API_KEY and key != config.API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing X-SDI-Key")


# 14 Dec (James: "Need to be able to open the buttons from the email in a phone also outside of the network and vpn"):
# as the Tracker does (tracker_routes.py), Purchase Invoice Match answers on the portal's outside address (App Proxy,
# SDI_PUBLIC_HOSTS) to a person signed in with Microsoft - but only to the people named in PINV_OUTSIDE_USERS (their
# email addresses, comma separated, in the portal's .env): the screen creates invoices in Sage X3, so it is not open to
# everyone in the company the way the Tracker is. Empty = nobody from outside. In the office nothing changes (the key).
def _outside(request):
    try:
        import auth
        return bool(request is not None and auth.ENABLED and auth.PUBLIC_HOSTS
                    and auth.request_host(request) in auth.PUBLIC_HOSTS)
    except Exception:                                    # noqa: BLE001 - no sign-in module: the key, as before
        return False


def _outside_person(request, allowed_env):
    """(person or None, allowed): the Microsoft-signed-in person on the outside address, and whether they're named in
    the screen's list (allowed_env: the .env setting that names them)."""
    if not _outside(request):
        return None, False
    import auth
    u = auth.current_user(request)
    if not u or u.get("kind") != "user":
        return None, False
    who = {x.strip().lower() for x in os.getenv(allowed_env, "").split(",") if x.strip()}
    mail = str(u.get("email") or u.get("preferred_username") or "").strip().lower()
    return u, bool(mail and mail in who)


def _check_pinv(key, request):
    person, ok = _outside_person(request, "PINV_OUTSIDE_USERS")
    if ok:
        return
    if person:
        raise HTTPException(status_code=403, detail="This screen isn't open to you from outside the office - ask James.")
    _check_key(key)


def _x3_envs():
    """The Sage X3 environments every screen offers: SDI Mig, We are SDI and, once its settings are here, live (x3_envs.py)."""
    folder = str(X3_API.parent)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import x3_envs
    return x3_envs


def _envs():
    """ENVS as it stands now: live joins it as soon as it's set up - no restart."""
    try:
        now = dict(_x3_envs().INFO)
        ENVS.update(now)
        for k in set(ENVS) - set(now):
            ENVS.pop(k, None)
    except Exception:                                      # noqa: BLE001 - the list can't be read: the two test ones
        ENVS.pop("live", None)
    return ENVS


def _screen(path):
    """A screen's page, with live on its switch once it's set up (and opened on live from go-live)."""
    try:
        return HTMLResponse(_x3_envs().page(Path(path).read_text(encoding="utf-8")), headers={"Cache-Control": "no-store"})
    except Exception:                                      # noqa: BLE001 - never lose a screen over this
        return FileResponse(path, media_type="text/html", headers={"Cache-Control": "no-store"})


def _env(env):
    if env not in _envs():
        raise HTTPException(status_code=400, detail="env is mig (SDI Mig), uat (We are SDI) or live (once it's set up)")
    return env


def _env_of(stem):
    m = NAME.match(stem)
    return None if not m else {"UAT": "uat", "LIVE": "live"}.get(m.group(1), "mig")


def _when(stem):
    return NAME.match(stem) and re.search(r"\d{4}-\d\d-\d\d_\d{4,6}$", stem).group(0)


def _runs(env):
    """SDI Mig keeps the original runs folder; We are SDI gets <folder>_UAT beside it, live <folder>_LIVE."""
    return RUNS if env == "mig" else RUNS.with_name(f"{RUNS.name}_{env.upper()}")


def _runs_in_share(env="mig"):
    if not SHARE.exists():
        return []
    return sorted((p for p in SHARE.glob("SDI_Live_Orders_*.json") if _env_of(p.stem) == env),
                  key=lambda p: _when(p.stem), reverse=True)


def _meta(p):
    m = p.stat().st_mtime
    hit = _meta_cache.get(str(p))
    if hit and hit[0] == m:
        return hit[1]
    try:
        meta = json.loads(p.read_text(encoding="utf-8")).get("meta", {})
    except (ValueError, OSError):
        meta = {}
    _meta_cache[str(p)] = (m, meta)
    return meta


def _latest(env="mig"):
    share = _runs_in_share(env)
    if share:
        return share[0]
    f = _runs(env) / "latest.json"
    return f if f.exists() else None


def _file(name, ext):
    if not NAME.match(name):
        raise HTTPException(status_code=400, detail="Not a Live Orders file name")
    f = SHARE / f"{name}.{ext}"
    if not f.exists():
        raise HTTPException(status_code=404, detail=f"{name}.{ext} is not in the Live Orders folder")
    return f


@router.get("/latest")
def latest(env: str = "mig", x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    f = _latest(_env(env))
    if not f:
        raise HTTPException(status_code=404, detail=f"No Live Orders run yet for {ENVS[env]['label']} - press Regenerate")
    return FileResponse(f, media_type="application/json", headers={"Cache-Control": "no-store"})


@router.get("/history")
def history(env: str = "mig", x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    out = []
    for p in _runs_in_share(_env(env)):
        m = _meta(p)
        x = p.with_suffix(".xlsx")
        out.append({"name": p.stem, "as_at": m.get("as_at"), "wos": m.get("wos"), "red": m.get("red"),
                    "amber": m.get("amber"), "green": m.get("green"), "overdue": m.get("overdue"),
                    "hours": m.get("hours"), "carried": m.get("carried"), "workbook": x.exists(),
                    "path": f"{SHARE_USER}\\{x.name}", "env": env})
    return {"folder": SHARE_USER, "env": env, "label": ENVS[env]["label"], "runs": out}


@router.get("/run/{name}")
def run(name: str, x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    return FileResponse(_file(name, "json"), media_type="application/json", headers={"Cache-Control": "no-store"})


@router.get("/workbook/{name}")
def workbook(name: str, x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    f = _file(name, "xlsx")
    return FileResponse(f, filename=f.name,
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def _running():
    p = _proc["p"]
    return p is not None and p.poll() is None


def _doing(verb=True):
    lab = ENVS[_proc["env"]]["label"]
    if _proc.get("what") == "overnight":
        return f"reading products, BOMs and routes for {lab} (the overnight refresh)"
    if _proc.get("what") == "prototypes":
        return f"reading invoices and deliveries for {lab} (Prototype Orders)"
    if _proc.get("what") == "revenue":
        return f"reading invoices and suppliers for {lab} (Regional Revenue)"
    return f"generating {lab}" if verb else lab


# ---------------------------------------------------------------- overnight refresh (25 Nov, SCRUM-333)
# Products, BOMs and routes change slowly and are the slow part of a pull, so they're read every night - SDI Mig, then
# We are SDI - and the day's Regenerates read only works orders, stock and orders (a few minutes). Read-only, the
# lean fields, one at a time like Regenerate (it shares the same lock: a Regenerate waits, and is waited for).
# LIVE_ORDERS_OVERNIGHT in .env: the time (default 05:30), or "off". If a night's read fails, the first Regenerate
# after 24 hours reads them itself, as before.
OVERNIGHT = os.getenv("LIVE_ORDERS_OVERNIGHT", "05:30").strip()
X3_API = Path(os.getenv("LIVE_ORDERS_X3_API", str(HOME.parent.parent / "integration" / "x3_api" / "x3_api.py")))
_overnight = {"started": False}


def _overnight_once(env):
    """Pull products / boms / routes for one environment, holding the one-at-a-time lock. Returns a short result."""
    deadline = dt.datetime.now() + dt.timedelta(hours=3)
    while True:                                           # wait for a Regenerate that's running to finish
        with _lock:
            if not _running():
                runs = _runs(env)
                runs.mkdir(parents=True, exist_ok=True)
                log = open(runs / "overnight.log", "a", encoding="utf-8")
                log.write(f"\n==== {dt.datetime.now().isoformat(timespec='seconds')} overnight refresh {env}\n")
                log.flush()
                p = subprocess.Popen([PYTHON, "-u", str(X3_API), "pull", "products", "boms", "routes", "--env", env],
                                     cwd=str(X3_API.parent), stdout=log, stderr=subprocess.STDOUT,
                                     env=dict(os.environ, PYTHONIOENCODING="utf-8"))
                _proc.update(p=p, started=dt.datetime.now().isoformat(timespec="seconds"), env=env, what="overnight")
                break
        if dt.datetime.now() > deadline:
            return {"env": env, "ok": False, "error": "a Regenerate was still running after 3 hours - skipped"}
        threading.Event().wait(30)
    try:
        code = p.wait(timeout=3 * 3600)
    except subprocess.TimeoutExpired:
        p.kill()
        code = -9
    log.close()
    return {"env": env, "ok": code == 0, "code": code, "finished": dt.datetime.now().isoformat(timespec="seconds")}


def _overnight_loop():
    hh, mm = (int(x) for x in OVERNIGHT.split(":"))
    while True:
        now = dt.datetime.now()
        nxt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if nxt <= now:
            nxt += dt.timedelta(days=1)
        threading.Event().wait((nxt - now).total_seconds())
        results = []
        for env in list(_envs()):                         # SDI Mig, We are SDI, then live
            try:
                results.append(_overnight_once(env))
            except Exception as e:                         # noqa: BLE001 - never stops the loop or the portal
                results.append({"env": env, "ok": False, "error": str(e)[:300]})
        try:
            (RUNS.parent / "live_orders_overnight.json").write_text(json.dumps(
                {"at": nxt.isoformat(timespec="minutes"), "results": results}, indent=1), encoding="utf-8")
        except OSError:
            pass


def start_overnight():
    """Started once when the portal loads this file (and only if LIVE_ORDERS_OVERNIGHT isn't "off")."""
    if _overnight["started"] or OVERNIGHT.lower() in ("", "off", "no", "0") or not re.match(r"^\d{1,2}:\d\d$", OVERNIGHT):
        return
    if not X3_API.exists():
        return
    _overnight["started"] = True
    threading.Thread(target=_overnight_loop, name="live-orders-overnight", daemon=True).start()


start_overnight()


@router.post("/regenerate")
def regenerate(env: str = "mig", full: bool = False, x_sdi_key: str | None = Header(default=None)):
    """Pull from Sage X3 (read-only), build, save a new workbook + views. One at a time, across both environments."""
    _check_key(x_sdi_key)
    _env(env)
    with _lock:
        if _running():
            raise HTTPException(status_code=409, detail=f"Already {_doing()} since {_proc['started']} - one at a time, "
                                                        f"try again when it's done")
        script = HOME / "run_x3.py"
        if not script.exists():
            raise HTTPException(status_code=500, detail=f"run_x3.py not found in {HOME} (LIVE_ORDERS_HOME)")
        runs = _runs(env)
        runs.mkdir(parents=True, exist_ok=True)
        cmd = [PYTHON, "-u", str(script), "--pull", "api", "--runs", str(runs), "--share", str(SHARE), "--env", env]
        if ROUTES and Path(ROUTES).is_file():     # optional: an old route load file. Default: routings from X3
            cmd += ["--routes", ROUTES]
        if full:
            cmd.append("--full")
        log = open(runs / "regenerate.log", "w", encoding="utf-8")
        _proc["p"] = subprocess.Popen(cmd, cwd=str(HOME), stdout=log, stderr=subprocess.STDOUT,
                                      env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        _proc["started"] = dt.datetime.now().isoformat(timespec="seconds")
        _proc["env"] = env
        _proc["what"] = "regenerate"
    return {"started": _proc["started"], "full": full, "env": env}


@router.get("/regenerate")
def regenerate_status(env: str = "mig", x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    runs = _runs(_env(env))
    mine = _running() and _proc["env"] == env and _proc.get("what") != "overnight"
    what = _proc.get("what") if _proc["env"] == env else None
    log = runs / {"prototypes": "prototypes_pull.log", "revenue": "revenue_pull.log"}.get(what, "regenerate.log")
    tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-12:] if log.exists() else []
    st = {}
    if (runs / "status.json").exists():
        st = json.loads((runs / "status.json").read_text(encoding="utf-8"))
        st.pop("trace", None)
    return {"running": mine, "busy": _doing(False) if _running() and not mine else None,
            "started": _proc["started"] if _proc["env"] == env else st.get("started"), "log": tail, "env": env,
            "last": {k: st.get(k) for k in ("ok", "started", "finished", "error", "warning", "published",
                                            "carried_from", "notes", "master_refreshed", "pull_failed", "adapter")}}


# ---------------------------------------------------------------- Production's notes, typed in the portal (25 Nov)
# James: "ok, do it" - Comments, Prog, Tube req, Material and Notes typed on the Live Orders page, shared by everyone,
# who and when kept. One store per environment, <runs>\notes.json; every change also appended to notes_log.jsonl.
# Regenerate merges them with anything typed in the workbook (live_orders_notes.py) into the next workbook.
NOTE_KEYS = ("comments", "prog", "tube", "mat", "notes")
WO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9/_.\-]{0,39}$")
# 30 Nov (Rachael, LO-11): a comment on a WO suggestion - keyed by its sales order and part, so it stays with the line
SUG_RE = re.compile(r"^SUG\|[^|<>\x00-\x1f]{1,40}\|[^|<>\x00-\x1f]{1,40}$")   # part codes can hold spaces, &, +
# 2 Dec (Prototype Live Orders, LO-10): the agreed action on a prototype order line - keyed by sales order and line
PRJ_RE = re.compile(r"^PRJ\|[^|<>\x00-\x1f]{1,40}\|[^|<>\x00-\x1f]{1,12}$")
_notes_lock = threading.Lock()


def _notes_file(env):
    return _runs(env) / "notes.json"


def _read_notes(env):
    f = _notes_file(env)
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (OSError, ValueError):
        return {}


@router.get("/notes")
def notes_get(env: str = "mig", x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    return {"env": _env(env), "notes": _read_notes(env), "now": dt.datetime.now().isoformat(timespec="seconds")}


@router.post("/notes")
def notes_post(body: dict = Body(...), env: str = "mig", x_sdi_key: str | None = Header(default=None)):
    """One cell: {"wo": "WO123", "key": "comments", "value": "text", "by": "Dave"}. Empty value clears it."""
    _check_key(x_sdi_key)
    _env(env)
    wo, key = str(body.get("wo") or "").strip(), str(body.get("key") or "")
    value, by = str(body.get("value") or "").strip(), str(body.get("by") or "").strip()[:60]
    if not (WO_RE.match(wo) or SUG_RE.match(wo) or PRJ_RE.match(wo)):
        raise HTTPException(status_code=400, detail="Not a works-order number or a suggestion")
    if key not in NOTE_KEYS:
        raise HTTPException(status_code=400, detail=f"key is one of {', '.join(NOTE_KEYS)}")
    if len(value) > 1000:
        raise HTTPException(status_code=400, detail="Too long - 1,000 characters at most")
    if not by:
        raise HTTPException(status_code=400, detail="Your name is needed, so others can see who wrote it")
    at = dt.datetime.now().isoformat(timespec="seconds")
    with _notes_lock:
        runs = _runs(env)
        runs.mkdir(parents=True, exist_ok=True)
        store = _read_notes(env)
        old = ((store.get(wo) or {}).get(key) or {}).get("v", "")
        store.setdefault(wo, {})[key] = {"v": value, "by": by, "at": at}
        tmp = runs / "notes.json.tmp"
        tmp.write_text(json.dumps(store, ensure_ascii=False, indent=0), encoding="utf-8")
        os.replace(tmp, _notes_file(env))
        with open(runs / "notes_log.jsonl", "a", encoding="utf-8") as lg:
            lg.write(json.dumps({"at": at, "by": by, "wo": wo, "key": key, "old": old, "new": value},
                                ensure_ascii=False) + "\n")
    return {"wo": wo, "key": key, "v": value, "by": by, "at": at}


# ---------------------------------------------------------------- Purchasing's watch list (16 Dec, Dave)
# Dave: "a box added that we can type in PART CODEs that cause us trouble ... bring these to the top of the PO Suggestions
# and highlights them in yellow. We suffer at the moment from troublesome parts being buried in the MRP list". A plain
# rule, not AI: a code is matched anywhere in the part code ("PAINT" watches PAINT085 and PAINT658). One list for SDI,
# whichever environment is shown (like capacity) - <runs>\po_watch.json, every change in po_watch_log.jsonl.
_watch_lock = threading.Lock()
WATCH_CODE_RE = re.compile(r"^[^<>|\x00-\x1f]{3,40}$")


def _watch_read():
    f = RUNS / "po_watch.json"
    try:
        d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (OSError, ValueError):
        d = {}
    return d if isinstance(d, dict) else {}


@router.get("/watch")
def watch_get(x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    return {"watch": _watch_read(), "now": dt.datetime.now().isoformat(timespec="seconds")}


@router.post("/watch")
def watch_post(body: dict = Body(...), x_sdi_key: str | None = Header(default=None)):
    """{"code": "PAINT085", "action": "add" | "remove", "by": "Dave", "note": "why it's watched"}."""
    _check_key(x_sdi_key)
    code, action = str(body.get("code") or "").strip(), str(body.get("action") or "add")
    by, note = str(body.get("by") or "").strip()[:60], str(body.get("note") or "").strip()[:300]
    if not WATCH_CODE_RE.match(code):
        raise HTTPException(status_code=400, detail="A part code, or part of one: 3 to 40 characters")
    if action not in ("add", "remove"):
        raise HTTPException(status_code=400, detail="action is add or remove")
    if not by or re.search(r"[<>\x00-\x1f]", by + note):
        raise HTTPException(status_code=400, detail="Your name is needed, so others can see who changed the list")
    at, key = dt.datetime.now().isoformat(timespec="seconds"), code.upper()
    with _watch_lock:
        RUNS.mkdir(parents=True, exist_ok=True)
        store = _watch_read()
        if action == "add":
            if key not in store and len(store) >= 300:
                raise HTTPException(status_code=400, detail="The watch list is full (300) - remove some first")
            store[key] = {"code": code, "by": by, "at": at, "note": note}
        else:
            store.pop(key, None)
        tmp = RUNS / "po_watch.json.tmp"
        tmp.write_text(json.dumps(store, ensure_ascii=False, indent=0), encoding="utf-8")
        os.replace(tmp, RUNS / "po_watch.json")
        with open(RUNS / "po_watch_log.jsonl", "a", encoding="utf-8") as lg:
            lg.write(json.dumps({"at": at, "by": by, "action": action, "code": code, "note": note}, ensure_ascii=False) + "\n")
    return {"watch": store}


# ---------------------------------------------------------------- capacity and pencilled-in work (4 Dec, Rachael)
# Rachael (3 Dec, SCRUM-370): her Metal / Joinery capacity charts live on Live Orders, from Sage X3's hours, with the
# hours available she can change (holidays, sickness, breakdowns) and jobs pencilled in. live_orders_capacity.py (read
# from the repo, LIVE_ORDERS_HOME) holds the rules; the page does the sums from the board. One store for every
# environment - <runs>\capacity.json - as these are SDI's settings, not test data; every change in capacity_log.jsonl.
# Nothing is written to Sage X3.
_cap_lock = threading.Lock()


def _cap():
    import importlib.util
    f = HOME / "live_orders_capacity.py"
    if not f.exists():
        raise HTTPException(status_code=500, detail=f"live_orders_capacity.py not found in {HOME} (LIVE_ORDERS_HOME)")
    spec = importlib.util.spec_from_file_location("live_orders_capacity", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@router.get("/capacity")
def capacity_get(x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    m = _cap()
    return {"store": m.load(RUNS / "capacity.json"), "shops": m.SHOPS, "now": dt.datetime.now().isoformat(timespec="seconds")}


@router.post("/capacity")
def capacity_post(body: dict = Body(...), x_sdi_key: str | None = Header(default=None)):
    """One change: {"action": "process" | "week" | "shopweek" | "reserve" | "unreserve", ..., "by": "Rachael"}."""
    _check_key(x_sdi_key)
    by = str(body.get("by") or "").strip()[:60]
    if not by or re.search(r"[<>\x00-\x1f]", by):
        raise HTTPException(status_code=400, detail="Your name is needed, so others can see who changed it")
    m = _cap()
    at = dt.datetime.now().isoformat(timespec="seconds")
    with _cap_lock:
        f = RUNS / "capacity.json"
        store = m.load(f)
        try:
            entry = m.apply(store, body, by, at)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        m.save(f, store)
        with open(RUNS / "capacity_log.jsonl", "a", encoding="utf-8") as lg:
            lg.write(json.dumps({"at": at, "by": by, **entry}, ensure_ascii=False) + "\n")
    return {"store": store, "entry": entry}


CAP_GUIDE = Path(os.getenv("CAP_GUIDE", str(HOME.parent.parent / "user_guides" / "Live_Orders_Capacity_how_to.html")))


@router.get("/capacity/guide", response_class=HTMLResponse)
def capacity_guide():
    """The Capacity tab's 📖 guide (Rachael, 4 Dec) - made-up data only, as the other guides."""
    if not CAP_GUIDE.exists():
        raise HTTPException(status_code=404, detail=f"Capacity guide not found: {CAP_GUIDE} (set CAP_GUIDE)")
    return FileResponse(CAP_GUIDE, media_type="text/html", headers={"Cache-Control": "no-store"})


@router.get("/status")
def status(env: str = "mig", x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    f = _latest(_env(env))
    age = round((dt.datetime.now().timestamp() - f.stat().st_mtime) / 3600, 1) if f else None
    return {"folder": SHARE_USER, "env": env, "latest": f.name if f else None, "age_hours": age,
            "running": _running() and _proc["env"] == env, "runs_saved": len(_runs_in_share(env)),
            "meta": _meta(f) if f else None}


SHEET_EXT = (".xlsx", ".xlsm", ".xls")


def _sheet_file(name):
    """A spreadsheet directly in Production's folder - by its plain name only, never a path."""
    if name != Path(name).name or not name.lower().endswith(SHEET_EXT) or name.startswith("~$") or len(name) > 160:
        raise HTTPException(status_code=400, detail="Not a spreadsheet name")
    f = SHARE / name
    if not f.is_file():
        raise HTTPException(status_code=404, detail=f"{name} is not in the Live Orders folder")
    return f


@router.get("/files")
def files(env: str = "", x_sdi_key: str | None = Header(default=None)):
    """Every spreadsheet in Production's folder (20 Nov, James): the generated ones and any saved there by hand.
    Excel's ~$ lock files are left out. The page sorts and filters. ?env= keeps that environment's generated ones
    and the hand-saved ones (which carry no environment)."""
    _check_key(x_sdi_key)
    if env:
        _env(env)
    out = []
    if SHARE.exists():
        for p in SHARE.iterdir():
            if p.is_file() and p.suffix.lower() in SHEET_EXT and not p.name.startswith("~$"):
                fe = _env_of(p.stem)
                if env and fe and fe != env:
                    continue
                st = p.stat()
                gen = bool(fe) and p.with_suffix(".json").exists()
                out.append({"name": p.name, "stem": p.stem, "modified": dt.datetime.fromtimestamp(st.st_mtime)
                            .isoformat(timespec="seconds"), "size": st.st_size, "generated": gen, "env": fe,
                            "path": f"{SHARE_USER}\\{p.name}"})
    out.sort(key=lambda f: f["modified"], reverse=True)
    return {"folder": SHARE_USER, "files": out}


@router.get("/file/{name}")
def sheet_download(name: str, x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    f = _sheet_file(name)
    return FileResponse(f, filename=f.name, media_type="application/octet-stream")


@router.get("/preview/{name}")
def preview(name: str, sheet: str = "", rows: int = 300, x_sdi_key: str | None = Header(default=None)):
    """A look inside a spreadsheet without Excel: its tabs and the first rows of one (xlsx_preview.py, run with the
    Live Orders Python, which has openpyxl / xlrd)."""
    _check_key(x_sdi_key)
    f = _sheet_file(name)
    script = HOME / "xlsx_preview.py"
    if not script.exists():
        raise HTTPException(status_code=500, detail=f"xlsx_preview.py not found in {HOME} (LIVE_ORDERS_HOME)")
    try:
        r = subprocess.run([PYTHON, str(script), str(f), "--sheet", sheet[:60], "--rows", str(max(10, min(rows, 2000)))],
                           capture_output=True, text=True, timeout=90, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="The workbook took too long to read")
    try:
        res = json.loads(r.stdout)
    except ValueError:
        raise HTTPException(status_code=500, detail=(r.stderr or r.stdout)[-400:] or "Couldn't read the workbook")
    if res.get("error"):
        raise HTTPException(status_code=500, detail=res["error"])
    return res


_guide_cache = {}


def _guide_text():
    """The Live Orders user guide (the page's User guide view) and the How it works rules, as plain text for Claude."""
    import guide_ask
    m = DASHBOARD.stat().st_mtime if DASHBOARD.exists() else 0
    if _guide_cache.get("m") != m:
        page = DASHBOARD.read_text(encoding="utf-8") if DASHBOARD.exists() else ""
        g = guide_ask.text_of(guide_ask.section(page, '<section class="view" id="v-ug">', "</section>"))
        try:                                              # How it works: the same rules as the workbook's tab
            import importlib.util
            spec = importlib.util.spec_from_file_location("live_orders_logic", HOME / "live_orders_logic.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            g += "\n\n## How it works (the rules)\n" + mod.LIVE + "\n" + "\n".join(
                f"- {r[0]}: {r[1]} (Access / Production's sheet: {r[2]}; Sage X3: {r[3]})" for r in mod.LOGIC)
        except (OSError, AttributeError, ImportError, SyntaxError):
            pass
        _guide_cache.update(m=m, text=g)
    return _guide_cache["text"]


@router.post("/ask")
def ask_guide(body: dict = Body(...), x_sdi_key: str | None = Header(default=None)):
    """Ask the user guide (25 Nov): {"q": question, "history": [{"q", "a"}, ...]} -> {"answer", "source", "why"}.
    Claude sees only the guide text; with no Claude the page shows the matching guide sections."""
    _check_key(x_sdi_key)
    import guide_ask
    return guide_ask.ask(body.get("q"), body.get("history"), guide_ask.with_architecture(_guide_text()),
                         "Live Orders - Production's board of open works orders, built from Sage X3 (read-only)")


# ---------------------------------------------------------------- Prototype Live Orders (2 Dec, LO-10 / SCRUM-367)
# James: "a Prototype live orders screen ... a project ID associated with it ... part codes, we will have to check
# stock levels, associate works orders, purchase orders". Built on request from the newest X3 data Live Orders'
# Regenerate (and the overnight read) already pulled - read-only, no pull of its own. prototype_orders.py does the
# work; it's read from the repo (LIVE_ORDERS_HOME) so a pull + robocopy updates it.
PROTO_PAGE = Path(os.getenv("PROTO_PAGE", str(HOME / "prototype_orders_page.html")))
_proto_cache = {}


def _proto(env):
    import importlib.util
    f = HOME / "prototype_orders.py"
    if not f.exists():
        raise HTTPException(status_code=500, detail=f"prototype_orders.py not found in {HOME} (LIVE_ORDERS_HOME)")
    spec = importlib.util.spec_from_file_location("prototype_orders", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    root = mod.exports_root(env)
    key = (env, f.stat().st_mtime, dt.date.today().isoformat(),
           tuple((str(x), x.stat().st_mtime) for x in (mod.newest(root, n) for n in mod.SETS) if x))
    hit = _proto_cache.get(env)
    if hit and hit[0] == key:
        return mod, hit[1]
    board = mod.build(root, env=env)
    board["meta"]["label"] = ENVS[env]["label"]
    _proto_cache[env] = (key, board)
    return mod, board


@router.get("/prototypes")
def prototypes(env: str = "uat", x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    return _proto(_env(env))[1]


@router.get("/prototypes/xlsx")
def prototypes_xlsx(env: str = "uat", x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    mod, board = _proto(_env(env))
    name = f"SDI_Prototype_Orders_{ENVS[env]['tag']}_{dt.datetime.now():%Y-%m-%d_%H%M}.xlsx"
    out = _runs(env) / "prototypes" / name
    mod.write_xlsx(board, out)
    return FileResponse(out, filename=name,
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.post("/prototypes/pull")
def prototypes_pull(env: str = "uat", x_sdi_key: str | None = Header(default=None)):
    """2 Dec: the projects' sales invoices and deliveries - Sage X3's invoice and delivery lines (with their project),
    invoice headers and customers. Read-only, one pull at a time with Regenerate and the overnight read."""
    _check_key(x_sdi_key)
    _env(env)
    with _lock:
        if _running():
            raise HTTPException(status_code=409, detail=f"Already {_doing()} since {_proc['started']} - one at a time, "
                                                        f"try again when it's done")
        if not X3_API.exists():
            raise HTTPException(status_code=500, detail=f"x3_api.py not found: {X3_API}")
        mod, _ = _proto(env)
        runs = _runs(env)
        runs.mkdir(parents=True, exist_ok=True)
        log = open(runs / "prototypes_pull.log", "w", encoding="utf-8")
        _proc["p"] = subprocess.Popen([PYTHON, "-u", str(X3_API), "pull", *mod.HISTORY_SETS, "--env", env],
                                      cwd=str(X3_API.parent), stdout=log, stderr=subprocess.STDOUT,
                                      env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        _proc.update(started=dt.datetime.now().isoformat(timespec="seconds"), env=env, what="prototypes")
    return {"started": _proc["started"], "env": env, "sets": mod.HISTORY_SETS}


PROTO_GUIDE = Path(os.getenv("PROTO_GUIDE", str(HOME.parent.parent / "user_guides" / "Prototype_Orders_how_to.html")))


@router.get("/prototypes/guide", response_class=HTMLResponse)
def prototypes_guide():
    """2 Dec: the Prototype Orders user guide (screenshots built in, made on made-up data), behind 📖 User guide."""
    if not PROTO_GUIDE.exists():
        raise HTTPException(status_code=404, detail=f"User guide not found: {PROTO_GUIDE} (set PROTO_GUIDE)")
    return FileResponse(PROTO_GUIDE, media_type="text/html", headers={"Cache-Control": "no-store"})


@router.get("/prototypes/page", response_class=HTMLResponse)
def prototypes_page():
    if not PROTO_PAGE.exists():
        raise HTTPException(status_code=404, detail=f"Prototype page not found: {PROTO_PAGE} (set PROTO_PAGE)")
    return _screen(PROTO_PAGE)


# ---------------------------------------------------------------- Regional Revenue Generation (4 Dec, the board)
# James: "what would be the easiest way of reviewing revenue generated from China / Poland / In-house manufactured /
# sub-con UK / Design work?" ... "a new Regional Revenue Generation Sage X3 ... for the board of directors". Revenue by
# customer is finance data, so every endpoint that returns figures (or changes them) needs the portal key AND the
# Regional Revenue passcode, with its own lock-out count. 6 Dec (James: "it can't be the same password as the sales
# screen"): its own passcode, REVENUE_PASS_HASH in .env (add_live_orders_to_portal.py --revenue-passcode), so the
# board's passcode never opens Daily Sales and Finance's Daily Sales passcode never opens this screen.
# regional_revenue.py does the work, read from the repo (LIVE_ORDERS_HOME) so a pull + robocopy updates it.
REVENUE_PAGE = Path(os.getenv("REVENUE_PAGE", str(HOME / "regional_revenue_page.html")))
REVENUE_GUIDE = Path(os.getenv("REVENUE_GUIDE", str(HOME.parent.parent / "user_guides" / "Regional_Revenue_how_to.html")))
_rev_cache = {}
_rev_fails = {"n": 0, "until": 0.0}
_tags_lock = threading.Lock()
REV_SOURCES = ("inhouse", "china", "poland", "ukcon", "design", "overseas")


def _fin_ok(given):
    """The Regional Revenue passcode against its stored hash (pbkdf2$rounds$salt$hash), checked as Daily Sales checks
    its own."""
    import hashlib
    import hmac
    stored = os.getenv("REVENUE_PASS_HASH", "")
    try:
        kind, rounds, salt, want = stored.split("$")
        if kind != "pbkdf2":
            return False
        got = hashlib.pbkdf2_hmac("sha256", (given or "").encode("utf-8"), bytes.fromhex(salt), int(rounds)).hex()
        return hmac.compare_digest(got, want)
    except ValueError:
        return False


def _fin_check(key, finance):
    import time
    _check_key(key)
    if not os.getenv("REVENUE_PASS_HASH"):
        raise HTTPException(status_code=403, detail="The Regional Revenue passcode isn't set up on the server yet "
                                                    "(add_live_orders_to_portal.py --revenue-passcode)")
    now = time.time()
    if _rev_fails["until"] > now:
        raise HTTPException(status_code=429, detail=f"Too many wrong passcodes - try again in "
                                                    f"{int(_rev_fails['until'] - now) + 1} seconds")
    if not _fin_ok(finance):
        _rev_fails["n"] += 1
        if _rev_fails["n"] >= 5:
            _rev_fails.update(n=0, until=now + 60)
        raise HTTPException(status_code=403, detail="That isn't the Regional Revenue passcode")
    _rev_fails["n"] = 0


def _tags_file(env):
    return _runs(env) / "revenue_tags.json"


def _read_tags(env):
    f = _tags_file(env)
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (OSError, ValueError):
        return {}


def _revenue(env):
    import importlib.util
    f = HOME / "regional_revenue.py"
    if not f.exists():
        raise HTTPException(status_code=500, detail=f"regional_revenue.py not found in {HOME} (LIVE_ORDERS_HOME)")
    spec = importlib.util.spec_from_file_location("regional_revenue", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    root = mod.exports_root(env)
    tf = _tags_file(env)
    ref = os.getenv("REVENUE_PRODUCT_COUNTRY", "")
    key = (env, f.stat().st_mtime, tf.stat().st_mtime if tf.exists() else 0, ref,
           tuple((str(x), x.stat().st_mtime) for x in (mod.newest(root, n) for n in mod.SETS) if x))
    hit = _rev_cache.get(env)
    if hit and hit[0] == key:
        return mod, hit[1]
    board = mod.build(root, env=env, tags=_read_tags(env), ref_file=ref)
    board["meta"]["label"] = ENVS[env]["label"]
    _rev_cache[env] = (key, board)
    return mod, board


@router.post("/revenue/unlock")
def revenue_unlock(x_sdi_key: str | None = Header(default=None), x_sdi_finance: str | None = Header(default=None)):
    _fin_check(x_sdi_key, x_sdi_finance)
    return {"ok": True}


@router.get("/revenue")
def revenue(env: str = "uat", x_sdi_key: str | None = Header(default=None),
            x_sdi_finance: str | None = Header(default=None)):
    _fin_check(x_sdi_key, x_sdi_finance)
    return _revenue(_env(env))[1]


@router.post("/revenue/tags")
def revenue_tag(body: dict = Body(...), env: str = "uat", x_sdi_key: str | None = Header(default=None),
                x_sdi_finance: str | None = Header(default=None)):
    """{"product": "DESIGNFEE", "source": "design", "by": "Claire"}; an empty source clears the tag (back to the
    derived answer). Kept per environment in <runs>/revenue_tags.json; every change appended to revenue_tags_log.jsonl."""
    _fin_check(x_sdi_key, x_sdi_finance)
    _env(env)
    prod = str(body.get("product") or "").strip().upper()
    src, by = str(body.get("source") or "").strip(), str(body.get("by") or "").strip()[:60]
    if not prod or len(prod) > 40 or re.search(r"[<>|\x00-\x1f]", prod):
        raise HTTPException(status_code=400, detail="Not a product code")
    if src and src not in REV_SOURCES:
        raise HTTPException(status_code=400, detail=f"source is one of {', '.join(REV_SOURCES)} (or empty to clear)")
    if not by:
        raise HTTPException(status_code=400, detail="Your name is needed, so others can see who tagged it")
    at = dt.datetime.now().isoformat(timespec="seconds")
    with _tags_lock:
        runs = _runs(env)
        runs.mkdir(parents=True, exist_ok=True)
        store = _read_tags(env)
        old = (store.get(prod) or {}).get("v", "")
        if src:
            store[prod] = {"v": src, "by": by, "at": at}
        else:
            store.pop(prod, None)
        tmp = runs / "revenue_tags.json.tmp"
        tmp.write_text(json.dumps(store, ensure_ascii=False, indent=0), encoding="utf-8")
        os.replace(tmp, _tags_file(env))
        with open(runs / "revenue_tags_log.jsonl", "a", encoding="utf-8") as lg:
            lg.write(json.dumps({"at": at, "by": by, "product": prod, "old": old, "new": src}, ensure_ascii=False) + "\n")
    return {"product": prod, "source": src, "by": by, "at": at}


@router.post("/revenue/pull")
def revenue_pull(env: str = "uat", x_sdi_key: str | None = Header(default=None),
                 x_sdi_finance: str | None = Header(default=None)):
    """Read the sales invoices and their lines, suppliers, customers and PO lines fresh from Sage X3 - read-only, one
    pull at a time (shared with Regenerate and the overnight read). Products come from the overnight refresh."""
    _fin_check(x_sdi_key, x_sdi_finance)
    _env(env)
    with _lock:
        if _running():
            raise HTTPException(status_code=409, detail=f"Already {_doing()} since {_proc['started']} - one at a time, "
                                                        f"try again when it's done")
        if not X3_API.exists():
            raise HTTPException(status_code=500, detail=f"x3_api.py not found: {X3_API}")
        mod, _ = _revenue(env)
        runs = _runs(env)
        runs.mkdir(parents=True, exist_ok=True)
        log = open(runs / "revenue_pull.log", "w", encoding="utf-8")
        _proc["p"] = subprocess.Popen([PYTHON, "-u", str(X3_API), "pull", *mod.PULL_SETS, "--env", env],
                                      cwd=str(X3_API.parent), stdout=log, stderr=subprocess.STDOUT,
                                      env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        _proc.update(started=dt.datetime.now().isoformat(timespec="seconds"), env=env, what="revenue")
    return {"started": _proc["started"], "env": env, "sets": mod.PULL_SETS}


@router.get("/revenue/guide", response_class=HTMLResponse)
def revenue_guide():
    if not REVENUE_GUIDE.exists():
        raise HTTPException(status_code=404, detail=f"User guide not found: {REVENUE_GUIDE} (set REVENUE_GUIDE)")
    return FileResponse(REVENUE_GUIDE, media_type="text/html", headers={"Cache-Control": "no-store"})


@router.get("/revenue/page", response_class=HTMLResponse)
def revenue_page():
    if not REVENUE_PAGE.exists():
        raise HTTPException(status_code=404, detail=f"Regional Revenue page not found: {REVENUE_PAGE} (set REVENUE_PAGE)")
    return _screen(REVENUE_PAGE)


# ---------------------------------------------------------------- SDI Sage X3 Search (2 Dec)
# Dave: "The search function on SAGE is not great - could SDI Intelligence have a search function for PARTS LIST
# similar to [Access's] ... multiple column searching (same for Purchase Order List and Sales Order List)". James: and
# explore the BOMs and routes of any part, lower down the same screen. Read-only, from the X3 pull Live Orders makes;
# x3_search.py is read from the repo (LIVE_ORDERS_HOME), so a pull + robocopy updates it.
SEARCH_PAGE = Path(os.getenv("SEARCH_PAGE", str(HOME / "x3_search_page.html")))
SEARCH_GUIDE = Path(os.getenv("SEARCH_GUIDE", str(HOME.parent.parent / "user_guides" / "SDI_Sage_X3_Search_how_to.html")))
_search_cache = {}


def _search_mod():
    """x3_search.py from the repo, read afresh on each call - so a pull + robocopy changes the screen, no restart."""
    import importlib.util
    f = HOME / "x3_search.py"
    if not f.exists():
        raise HTTPException(status_code=500, detail=f"x3_search.py not found in {HOME} (LIVE_ORDERS_HOME)")
    spec = importlib.util.spec_from_file_location("x3_search", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, f


def _search(env):
    mod, f = _search_mod()
    root = mod.exports_root(env)
    key = (env, f.stat().st_mtime, tuple((str(x), x.stat().st_mtime) for x in (mod.newest(root, n) for n in mod.SETS) if x),
           getattr(mod, "drawings_mtime", lambda: None)())       # 14 Dec: a new drawing register shows at once (Dave)
    hit = _search_cache.get(env)
    if hit and hit[0] == key:
        return hit[1], hit[2]
    D = mod.Data(root)
    D.cache = {}
    _search_cache[env] = (key, mod, D)
    return mod, D


@router.get("/search/data")
def search_data(env: str = "uat", what: str = "parts", x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    # 8 Dec (the real-time cache): the lists the screen's module offers (WHATS) - a new one needs no change here and no
    # restart; one in NOCACHE (live: how current the data is) is answered fresh, without building the screen's data
    mod, _ = _search_mod()
    whats = tuple(getattr(mod, "WHATS", ("parts", "pos", "sos", "groups")))
    if what not in whats:
        raise HTTPException(status_code=400, detail="what is one of " + ", ".join(whats))
    if what in tuple(getattr(mod, "NOCACHE", ())):
        return getattr(mod, what)(_env(env))
    mod, D = _search(_env(env))
    if what in tuple(getattr(mod, "FRESH", ())):          # 14 Dec: light lists worked out on every ask (pro formas)
        return {"meta": dict(mod.meta(D, env), label=ENVS[env]["label"]), **getattr(mod, what)(D)}
    if what not in D.cache:
        D.cache[what] = getattr(mod, what)(D)
    return {"meta": dict(mod.meta(D, env), label=ENVS[env]["label"]), **D.cache[what]}


# 8 Dec (James: "we need to build a real time cache"): the real-time workers (x3_live.py, one per environment) start
# with the service and keep the Sage X3 copy within ~30 seconds of Sage X3; the 5-minute scheduled task stands aside
# while they run. OFF unless .env says X3_LIVE=1 (James: "the server has little memory.. maybe we deploy onto the new
# server and keep as is for now") - off, the portal behaves exactly as before. A file _live_off in an exports folder
# pauses one environment's worker, no restart.
def _start_live():
    try:
        mod, _ = _search_mod()
        if hasattr(mod, "live_start"):
            on = mod.live_start()
            print("[Sage X3] real-time cache:", on if any(on.values()) else "off (X3_LIVE=1 in .env turns it on)",
                  flush=True)
    except Exception as e:                                    # noqa: BLE001 - never stop the portal starting
        print(f"[Sage X3] real-time cache didn't start: {e}", flush=True)


_live_timer = threading.Timer(20, _start_live)
_live_timer.daemon = True
_live_timer.start()


@router.get("/x3/live")
def x3_live_status(env: str = "uat", sets: str = "", x_sdi_key: str | None = Header(default=None)):
    """How current the Sage X3 copy is, for any screen (sets = the data sets it shows, comma-separated; none = the
    Search screen's). The same answer the Search screen polls - so Prototype Orders, Regional Revenue and the rest can
    refresh themselves the same way with a page change only, no restart."""
    _check_key(x_sdi_key)
    import importlib
    mod, _ = _search_mod()                     # puts the Sage X3 modules (x3_api, x3_live) on the path
    live = importlib.import_module("x3_live")
    names = [s for s in re.split(r"[,\s]+", sets) if re.fullmatch(r"[a-z_]{1,40}", s)][:30] or list(mod.SETS)
    env = _env(env)
    live.start(env)
    return live.status(env, names)


@router.get("/search/part")
def search_part(code: str, env: str = "uat", x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    if len(code) > 60:
        raise HTTPException(status_code=400, detail="A part code is at most 60 characters")
    mod, D = _search(_env(env))
    # 8 Dec: the answer says which environment it's from, so the page never shows it under the other one
    return dict(mod.explore(D, code), env=env)


# 10 Dec (Selina, Customer Services - SCRUM-409 / 407 / 405): the Customer Services screen. Its data is the Search
# module's "cs" list (/search/data?what=cs), so only the page and the Excel feed are here. The feed is a plain CSV a
# spreadsheet can refresh from (Excel: Data -> From Web); it carries its own read-only token (CS_FEED_TOKEN in .env,
# made by add_live_orders_to_portal.py), not the portal passcode, and reads only the order book.
CS_PAGE = Path(os.getenv("CS_PAGE", str(HOME / "cs_page.html")))


@router.get("/cs/page", response_class=HTMLResponse)
def cs_page():
    if not CS_PAGE.exists():
        raise HTTPException(status_code=404, detail=f"Customer Services page not found: {CS_PAGE} (set CS_PAGE)")
    return _screen(CS_PAGE)


# 14 Dec (James: the copy of Selina's list to the server failed): the list is uploaded from the screen itself, for the
# environment shown (x3_search.save_dni checks it first); the screen's copy of the list is then made again.
@router.post("/cs/dni-upload")
async def cs_dni_upload(request: Request, env: str = "uat", x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    env = _env(env)
    body = await request.body()
    mod, _ = _search_mod()
    try:
        out = mod.save_dni(env, body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    hit = _search_cache.get(env)
    if hit:
        hit[2].cache.pop("dni", None)
    return out


# 14 Dec (James: "build the pro forma tracker now"): marks on a pro forma order (paid, a pro forma or not, a note - with
# who and when), and reading Sage X3's receipts and invoices again now. The list itself is /search/data?what=pf.
@router.post("/cs/pf-mark")
def cs_pf_mark(body: dict = Body(...), env: str = "uat", x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    mod, _ = _search_mod()
    try:
        return mod.pf_mark(_env(env), body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/cs/pf-read")
def cs_pf_read(env: str = "uat", x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    mod, _ = _search_mod()
    return mod.pf_refresh(_env(env))


@router.get("/cs/pf-read")
def cs_pf_read_status(env: str = "uat", x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    mod, _ = _search_mod()
    return mod.pf_status(_env(env))


# 14 Dec (SCRUM-404, Selina's CSQ-41): the multi-site order loader - one generic pair of routes, so later changes to
# cs_multisite.py need no restart (pull + robocopy is enough). Its one write is the Sage X3 sales order create.
_ms = {}


def _ms_mod():
    import importlib.util
    f = HOME / "cs_multisite.py"
    if not f.exists():
        raise HTTPException(status_code=503, detail=f"cs_multisite.py not found in {HOME} - pull and robocopy")
    m = f.stat().st_mtime
    if _ms.get("m") != m:
        spec = importlib.util.spec_from_file_location("cs_multisite", f)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _ms.update(m=m, mod=mod)
    return _ms["mod"]


@router.get("/cs/ms/{what}")
def cs_ms_get(what: str, request: Request, x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    mod = _ms_mod()
    if what not in getattr(mod, "GETS", ()):
        raise HTTPException(status_code=404, detail="not a request this screen answers")
    q = {k: v for k, v in request.query_params.items() if k in ("env", "id")}
    try:
        out = getattr(mod, "get_" + what)(**q)
    except mod.MsError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if what == "template":
        return Response(out, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": 'attachment; filename="Multi-site store list template.xlsx"'})
    if what == "guide":
        return HTMLResponse(out, headers={"Cache-Control": "no-store"})
    return out


@router.post("/cs/ms/{what}")
async def cs_ms_post(what: str, request: Request, x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    mod = _ms_mod()
    if what not in getattr(mod, "POSTS", ()):
        raise HTTPException(status_code=404, detail="not a request this screen answers")
    q = {k: v for k, v in request.query_params.items() if k in ("env",)}
    body = await request.body()
    from starlette.concurrency import run_in_threadpool        # the Sage X3 call never holds up the other screens
    try:
        return await run_in_threadpool(getattr(mod, "post_" + what), body=body, **q)
    except mod.MsError as e:
        raise HTTPException(status_code=400, detail=str(e))


# 14 Dec (CSQ-37): invoice emails - the same generic pair as the multi-site loader (cs_invoice_mail.py read afresh when it
# changes). Its only outward action is sending the emails, test mode until the server's INV_MAIL_LIVE / INV_MAIL_REPLY_TO.
_inv = {}


def _inv_mod():
    import importlib.util
    f = HOME / "cs_invoice_mail.py"
    if not f.exists():
        raise HTTPException(status_code=503, detail=f"cs_invoice_mail.py not found in {HOME} - pull and robocopy")
    m = f.stat().st_mtime
    if _inv.get("m") != m:
        spec = importlib.util.spec_from_file_location("cs_invoice_mail", f)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _inv.update(m=m, mod=mod)
    return _inv["mod"]


@router.get("/cs/inv/{what}")
def cs_inv_get(what: str, request: Request, x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    mod = _inv_mod()
    if what not in getattr(mod, "GETS", ()):
        raise HTTPException(status_code=404, detail="not a request this screen answers")
    q = {k: v for k, v in request.query_params.items() if k in ("env", "name")}
    try:
        return _pinv_answer(getattr(mod, "get_" + what)(**q))
    except mod.MailError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/cs/inv/{what}")
async def cs_inv_post(what: str, request: Request, x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    mod = _inv_mod()
    if what not in getattr(mod, "POSTS", ()):
        raise HTTPException(status_code=404, detail="not a request this screen answers")
    q = {k: v for k, v in request.query_params.items() if k in ("env",)}
    body = await request.body()
    from starlette.concurrency import run_in_threadpool        # sending never holds up the other screens
    try:
        return await run_in_threadpool(getattr(mod, "post_" + what), body=body, **q)
    except mod.MailError as e:
        raise HTTPException(status_code=400, detail=str(e))


CS_GUIDE = Path(os.getenv("CS_GUIDE", str(HOME.parent.parent / "user_guides" / "Customer_Services_how_to.html")))


@router.get("/cs/guide", response_class=HTMLResponse)
def cs_guide():
    """14 Dec: the Customer Services screen's user guide (no data in it)."""
    if not CS_GUIDE.exists():
        raise HTTPException(status_code=404, detail=f"User guide not found: {CS_GUIDE} - pull and robocopy")
    return FileResponse(CS_GUIDE, media_type="text/html", headers={"Cache-Control": "no-store"})


@router.get("/cs/feed-link")
def cs_feed_link(env: str = "uat", x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    tok = os.getenv("CS_FEED_TOKEN", "")
    if not tok:
        return {"url": "", "detail": "The Excel link isn't switched on yet: run add_live_orders_to_portal.py --apply on "
                                     "the server, then restart."}
    return {"url": f"/api/live-orders/cs/feed.csv?env={_env(env)}&t={tok}"}


@router.get("/cs/feed.csv")
def cs_feed(env: str = "uat", t: str = ""):
    import csv
    import hmac
    import io
    tok = os.getenv("CS_FEED_TOKEN", "")
    if not tok or not hmac.compare_digest(str(t), tok):
        raise HTTPException(status_code=403, detail="Not allowed")
    mod, D = _search(_env(env))
    if "cs" not in D.cache:
        D.cache["cs"] = mod.cs(D)
    data = D.cache["cs"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([c for c, _ in data["cols"]])
    w.writerows(data["rows"])
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Cache-Control": "no-store"})


# 15 Dec (Dave Wright, SCRUM-423): FGSL Stock Lines Sage X3 - the bought-in finished goods SDI sells as they are: each open
# order line's supply (stock, a PO due in, or not ordered), the parts to buy and the open POs. Its data is the Search
# module's "fgsl" list (/search/data?what=fgsl), so only the page and its guide are here. Read-only.
FGSL_PAGE = Path(os.getenv("FGSL_PAGE", str(HOME / "fgsl_page.html")))
FGSL_GUIDE = Path(os.getenv("FGSL_GUIDE", str(HOME.parent.parent / "user_guides" / "FGSL_Stock_Lines_how_to.html")))


@router.get("/fgsl/page", response_class=HTMLResponse)
def fgsl_page():
    if not FGSL_PAGE.exists():
        raise HTTPException(status_code=404, detail=f"FGSL page not found: {FGSL_PAGE} - pull and robocopy")
    return _screen(FGSL_PAGE)


@router.get("/fgsl/guide", response_class=HTMLResponse)
def fgsl_guide():
    if not FGSL_GUIDE.exists():
        raise HTTPException(status_code=404, detail=f"User guide not found: {FGSL_GUIDE} - pull and robocopy")
    return FileResponse(FGSL_GUIDE, media_type="text/html", headers={"Cache-Control": "no-store"})


@router.get("/search/page", response_class=HTMLResponse)
def search_page():
    if not SEARCH_PAGE.exists():
        raise HTTPException(status_code=404, detail=f"Search page not found: {SEARCH_PAGE} (set SEARCH_PAGE)")
    return _screen(SEARCH_PAGE)


# 8 Dec (SCRUM-384, INT-X3-07; James: "we need to build the provisional screen SDI PurchaseStockInvoiceMatchSageX3 .
# we need to start testing ASAP"): supplier invoices read by Claude (from K:\Finance\Purchase Ledger\PL Invoices, or
# uploaded) and matched to Sage X3's POs and receipts - x3_invoice_match.py. Read-only to Sage X3. The module says which
# requests it answers (GETS / POSTS), so a new one needs no change here; it's loaded again when its file changes.
PINV_PAGE = Path(os.getenv("PINV_PAGE", str(HOME / "x3_invoice_match_page.html")))
_pinv = {}


def _pinv_mod():
    import importlib.util
    f = HOME / "x3_invoice_match.py"
    if not f.exists():
        raise HTTPException(status_code=503, detail=f"x3_invoice_match.py not found in {HOME} - pull and robocopy")
    m = f.stat().st_mtime
    if _pinv.get("m") != m:
        spec = importlib.util.spec_from_file_location("x3_invoice_match", f)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _pinv.update(m=m, mod=mod)
    return _pinv["mod"]


def _pinv_answer(out):
    if isinstance(out, tuple) and out and out[0] == "pdf":
        return Response(out[1], media_type="application/pdf", headers={"Cache-Control": "no-store"})
    if isinstance(out, tuple) and out and out[0] == "csv":
        return Response(out[1], media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{out[2]}"'})
    return out


@router.get("/pinv/page", response_class=HTMLResponse)
def pinv_page(request: Request):
    if _outside(request):                             # from a phone / outside: Microsoft sign-in first, then the list
        person, ok = _outside_person(request, "PINV_OUTSIDE_USERS")
        if not person:
            import auth
            return auth.login_redirect(request)
        if not ok:
            return HTMLResponse("<p style='font:16px sans-serif;padding:24px'>Purchase Invoice Match isn't open to you "
                                "from outside the office. Ask James Gray to add you.</p>", status_code=403)
    if not PINV_PAGE.exists():
        raise HTTPException(status_code=404, detail=f"Page not found: {PINV_PAGE} (set PINV_PAGE)")
    return _screen(PINV_PAGE)


@router.get("/pinv/{what}")
def pinv_get(what: str, request: Request, x_sdi_key: str | None = Header(default=None)):
    _check_pinv(x_sdi_key, request)
    mod = _pinv_mod()
    if what not in getattr(mod, "GETS", ()):
        raise HTTPException(status_code=404, detail="not a request this screen answers")
    q = {k: v for k, v in request.query_params.items() if k in ("env", "path", "id")}
    try:
        return _pinv_answer(getattr(mod, "get_" + what)(**q))
    except mod.ReadError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/pinv/{what}")
async def pinv_post(what: str, request: Request, x_sdi_key: str | None = Header(default=None)):
    _check_pinv(x_sdi_key, request)
    mod = _pinv_mod()
    if what not in getattr(mod, "POSTS", ()):
        raise HTTPException(status_code=404, detail="not a request this screen answers")
    body = await request.body()
    q = {k: v for k, v in request.query_params.items() if k in ("env", "name", "force")}
    try:        # a read takes Claude 10-60 seconds: in a worker thread, so the rest of the portal carries on
        return await run_in_threadpool(getattr(mod, "post_" + what), body=body, **q)
    except mod.ReadError as e:
        raise HTTPException(status_code=400, detail=str(e))


# 14 Dec (James: "a new reconciliation screen and start with Purchase Invoice reconciliations across Access Supply Chain
# and Sagex3"): recon.py walks every open Access supplier item through the file sent to Acuity to Sage X3, the same walk
# as Finance's reconciliation workbook. Read-only. Like /pinv, the module says which requests it answers (GETS), and
# it's loaded again when its file changes.
RECON_PAGE = Path(os.getenv("RECON_PAGE", str(HOME / "recon_page.html")))
_recon = {}


def _recon_mod():
    import importlib.util
    f = HOME / "recon.py"
    if not f.exists():
        raise HTTPException(status_code=503, detail=f"recon.py not found in {HOME} - pull and robocopy")
    m = f.stat().st_mtime
    if _recon.get("m") != m:
        spec = importlib.util.spec_from_file_location("recon", f)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _recon.update(m=m, mod=mod)
    return _recon["mod"]


@router.get("/recon/page", response_class=HTMLResponse)
def recon_page():
    if not RECON_PAGE.exists():
        raise HTTPException(status_code=404, detail=f"Page not found: {RECON_PAGE} (set RECON_PAGE)")
    return _screen(RECON_PAGE)


@router.get("/recon/{what}")
def recon_get(what: str, request: Request, x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    mod = _recon_mod()
    if what not in getattr(mod, "GETS", ()):
        raise HTTPException(status_code=404, detail="not a request this screen answers")
    q = {k: v for k, v in request.query_params.items() if k in ("env", "kind")}
    try:
        return _pinv_answer(getattr(mod, "get_" + what)(**q))
    except mod.ReadError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/recon/{what}")
def recon_post(what: str, request: Request, x_sdi_key: str | None = Header(default=None)):
    _check_key(x_sdi_key)
    mod = _recon_mod()
    if what not in getattr(mod, "POSTS", ()):
        raise HTTPException(status_code=404, detail="not a request this screen answers")
    q = {k: v for k, v in request.query_params.items() if k in ("env",)}
    try:
        return getattr(mod, "post_" + what)(**q)
    except mod.ReadError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/topscroll.js")
def topscroll_js():
    """2 Dec: the scroll bar above wide tables, shared by every Sage X3 screen (no data, so no key)."""
    f = HOME / "topscroll.js"
    if not f.exists():
        raise HTTPException(status_code=404, detail=f"topscroll.js not found in {HOME}")
    return FileResponse(f, media_type="text/javascript", headers={"Cache-Control": "no-store"})


@router.get("/search/guide", response_class=HTMLResponse)
def search_guide():
    if not SEARCH_GUIDE.exists():
        raise HTTPException(status_code=404, detail=f"User guide not found: {SEARCH_GUIDE} (set SEARCH_GUIDE)")
    return FileResponse(SEARCH_GUIDE, media_type="text/html", headers={"Cache-Control": "no-store"})


@router.get("/architecture", response_class=HTMLResponse)
def architecture():
    """29 Nov: the System architecture page, shared with Estimate -> X3 (the 🏗 Architecture button)."""
    import guide_ask
    f = Path(guide_ask.ARCHITECTURE)
    if not f.exists():
        raise HTTPException(status_code=404, detail=f"System architecture page not found: {f}")
    return FileResponse(f, media_type="text/html", headers={"Cache-Control": "no-store"})


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard():
    if not DASHBOARD.exists():
        raise HTTPException(status_code=404, detail=f"Dashboard page not found: {DASHBOARD} (set LIVE_ORDERS_DASHBOARD)")
    return _screen(DASHBOARD)
