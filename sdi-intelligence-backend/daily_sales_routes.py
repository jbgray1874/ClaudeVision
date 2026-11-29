"""
Daily Sales & Invoice Report endpoints for the SDI Intelligence portal. Written 29 Nov 2026.

James (29 Nov): "add another section here for Daily Sales and Invoice Report, together with the architecture and the
user guide - how it works ... a functionality rich marriage with the s/sheet in the same way we did with estimating."

Mount in app.py (add_live_orders_to_portal.py does it, next to Estimate -> X3):
    from daily_sales_routes import router as daily_sales_router
    app.include_router(daily_sales_router)

FINANCE ONLY. The report shows sales by customer and the estimated customer rebates (finance only). The portal has one
shared key and no per-person sign-in, so every endpoint that returns figures also needs the Finance passcode in the
X-SDI-Finance header. The server keeps only a salted PBKDF2 hash of it (DAILY_SALES_PASS_HASH in .env, written by
add_live_orders_to_portal.py --finance-passcode, which reads the passcode from the clipboard). With no passcode set up,
the data endpoints refuse. Five wrong passcodes in a row lock them for a minute.

Nothing here writes to Access or Sage X3: daily_sales.py reads Access read-only (SDI_SQL_CONN, ApplicationIntent=
ReadOnly) and X3 through the Live Orders pulls; it writes only report files to DS_RUNS and the private settings file.

Endpoints (X-SDI-Key on all but the page and the architecture page, which hold no data; X-SDI-Finance where marked F):
    GET  /api/daily-sales/page                   the page (shown in the portal's frame)
    GET  /api/daily-sales/architecture           the shared System architecture page
    POST /api/daily-sales/ask                    Ask the guide (the page's user guide only - no figures)
    POST /api/daily-sales/unlock              F  is this the Finance passcode?
    GET  /api/daily-sales/status              F  settings (counts only), Access connection, newest X3 pulls, register
    POST /api/daily-sales/check?name=         F  body = the spreadsheet: keep it, check the rebuild against it
    POST /api/daily-sales/settings?upload=    F  take report lines, forecast, rebates, budget, history from an upload
    POST /api/daily-sales/build?source=       F  access | mig | uat | sheet (&upload=): build a report
    GET  /api/daily-sales/reports             F  every report built, newest first
    GET  /api/daily-sales/report/{name}       F  one report's figures (its JSON)
    GET  /api/daily-sales/report/{name}/file  F  the workbook
    GET  /api/daily-sales/report/{name}/rows?tab=&q=    F  a data tab, searched on the server
    GET  /api/daily-sales/find?number=        F  Access <-> X3 document number (the legacy-number register)

.env (written by add_live_orders_to_portal.py; all optional except the passcode):
    DS_HOME     folder holding daily_sales.py (C:\\SDI_X3\\repo\\sagex3\\reports\\daily_sales)
    DS_RUNS     where reports and uploaded spreadsheets are kept (default %USERPROFILE%\\SDI_X3_runs\\daily_sales)
    DS_PYTHON   python to run it with (default LIVE_ORDERS_PYTHON, else the portal's own)
    DAILY_SALES_CONFIG   the private settings file (C:\\ProgramData\\SDI\\daily_sales.json)
    DAILY_SALES_PASS_HASH   pbkdf2$<rounds>$<salt hex>$<hash hex> - never the passcode itself
    SDI_SQL_CONN   the read-only SQL Server connection for the Access build
    LEGACY_NUMBERS the register (C:\\ProgramData\\SDI\\legacy_numbers\\legacy_numbers.csv)
"""
import asyncio
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse

import config

router = APIRouter(prefix="/api/daily-sales", tags=["daily-sales"])

HOME = Path(os.getenv("DS_HOME", r"C:\SDI_X3\repo\sagex3\reports\daily_sales"))
SCRIPT = HOME / "daily_sales.py"
LEGACY = Path(os.getenv("DS_LEGACY", str(HOME.parent.parent / "migration" / "scripts" / "legacy_numbers.py")))
RUNS = Path(os.getenv("DS_RUNS", str(Path.home() / "SDI_X3_runs" / "daily_sales")))
PYTHON = os.getenv("DS_PYTHON") or os.getenv("LIVE_ORDERS_PYTHON") or sys.executable
PAGE = Path(os.getenv("DS_PAGE", str(Path(__file__).with_name("daily_sales_page.html"))))
REPORT = re.compile(r"^Daily_Sales_[A-Za-z0-9]+(_[A-Z]{3})?_\d{4}-\d\d-\d\d_\d{6}$")
UPLOAD = re.compile(r"^\d{8}-\d{6}_[\w.\- ]{1,80}\.(xlsx|xlsm)$")
SOURCES = {"access": "Access SupplyChain (read-only)", "mig": "Sage X3 - SDI Mig (test)",
           "uat": "Sage X3 - We are SDI (UAT)", "sheet": "the spreadsheet's own tabs"}
MAX_BYTES = 60 * 1024 * 1024
_build_lock = threading.Lock()
_fails = {"n": 0, "until": 0.0}
_guide_cache = {}


# ------------------------------------------------------------------ keys
def _check_key(key):
    if config.API_KEY and key != config.API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing X-SDI-Key")


def _pass_ok(given):
    """The passcode against the stored hash: pbkdf2$<rounds>$<salt hex>$<hash hex>."""
    stored = os.getenv("DAILY_SALES_PASS_HASH", "")
    try:
        kind, rounds, salt, want = stored.split("$")
        if kind != "pbkdf2":
            return False
        got = hashlib.pbkdf2_hmac("sha256", (given or "").encode("utf-8"), bytes.fromhex(salt), int(rounds)).hex()
        return hmac.compare_digest(got, want)
    except ValueError:
        return False


def _check(key, finance):
    """The portal key AND the Finance passcode (the report holds finance-only rebates)."""
    _check_key(key)
    if not os.getenv("DAILY_SALES_PASS_HASH"):
        raise HTTPException(status_code=403, detail="The Finance passcode isn't set up on the server yet - see "
                                                    "'Setting it up' in the user guide")
    now = time.time()
    if _fails["until"] > now:
        raise HTTPException(status_code=429, detail=f"Too many wrong passcodes - try again in "
                                                    f"{int(_fails['until'] - now) + 1} seconds")
    if not _pass_ok(finance):
        _fails["n"] += 1
        if _fails["n"] >= 5:
            _fails.update(n=0, until=now + 60)
        raise HTTPException(status_code=403, detail="That isn't the Finance passcode")
    _fails["n"] = 0


# ------------------------------------------------------------------ running daily_sales.py / legacy_numbers.py
def _run(args, timeout, script=None):
    script = script or SCRIPT
    if not script.exists():
        raise HTTPException(status_code=500, detail=f"{script.name} not found in {script.parent} (DS_HOME)")
    try:
        r = subprocess.run([PYTHON, str(script), *args], cwd=str(script.parent), capture_output=True, text=True,
                           timeout=timeout, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail=f"It took over {timeout // 60} minutes - try again later")
    line = next((ln for ln in reversed(r.stdout.strip().splitlines()) if ln.startswith("{")), "")
    try:
        return json.loads(line)
    except ValueError:
        err = (r.stderr or r.stdout).strip()
        if "pyodbc" in err:
            err = "The portal's Python can't reach SQL Server (pyodbc isn't installed) - see 'Setting it up'"
        raise HTTPException(status_code=500, detail=err[-700:] or f"{script.name} said nothing")


def _report_paths(name):
    if not REPORT.match(name):
        raise HTTPException(status_code=400, detail="Not a report name")
    j, x = RUNS / f"{name}.json", RUNS / f"{name}.xlsx"
    if not j.exists():
        raise HTTPException(status_code=404, detail="No such report")
    return j, x


def _upload_path(upload):
    if not UPLOAD.match(upload or ""):
        raise HTTPException(status_code=400, detail="Not an uploaded spreadsheet")
    f = RUNS / "uploads" / upload
    if not f.is_file():
        raise HTTPException(status_code=404, detail="That spreadsheet isn't kept any more - add it again")
    return f


# ------------------------------------------------------------------ page, architecture, guide
@router.get("/page", response_class=HTMLResponse)
def page():
    if not PAGE.exists():
        raise HTTPException(status_code=404, detail=f"Page not found: {PAGE}")
    return FileResponse(PAGE, media_type="text/html", headers={"Cache-Control": "no-store"})


@router.get("/architecture", response_class=HTMLResponse)
def architecture():
    """The System architecture page, shared with Live Orders and Estimate -> X3 (the 🏗 Architecture button)."""
    import guide_ask
    f = Path(guide_ask.ARCHITECTURE)
    if not f.exists():
        raise HTTPException(status_code=404, detail=f"System architecture page not found: {f}")
    return FileResponse(f, media_type="text/html", headers={"Cache-Control": "no-store"})


@router.post("/ask")
async def ask_guide(request: Request, x_sdi_key: str | None = Header(default=None)):
    """Ask the user guide: Claude sees only the page's user guide and the architecture page - never a figure."""
    _check_key(x_sdi_key)
    import guide_ask
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(status_code=400, detail="Send JSON: {\"q\": \"your question\"}")
    m = PAGE.stat().st_mtime if PAGE.exists() else 0
    if _guide_cache.get("m") != m:
        html_ = PAGE.read_text(encoding="utf-8") if PAGE.exists() else ""
        _guide_cache.update(m=m, text=guide_ask.text_of(guide_ask.section(html_, '<details class="card guide" id="guide">',
                                                                          "</details>")))
    return await asyncio.to_thread(guide_ask.ask, body.get("q"), body.get("history"),
                                   guide_ask.with_architecture(_guide_cache["text"]),
                                   "Daily Sales & Invoice Report - Finance's daily sales by account manager, rebuilt "
                                   "from the Access spreadsheet for Access and Sage X3, keeping the Access document "
                                   "numbers")


# ------------------------------------------------------------------ finance: status, the spreadsheet, builds
@router.post("/unlock")
def unlock(x_sdi_key: str | None = Header(default=None), x_sdi_finance: str | None = Header(default=None)):
    _check(x_sdi_key, x_sdi_finance)
    return {"ok": True}


@router.get("/status")
async def status(x_sdi_key: str | None = Header(default=None), x_sdi_finance: str | None = Header(default=None)):
    _check(x_sdi_key, x_sdi_finance)
    s = await asyncio.to_thread(_run, ["--json", "status"], 60)
    s["runs_folder"] = str(RUNS)
    return s


@router.post("/check")
async def check(request: Request, name: str, x_sdi_key: str | None = Header(default=None),
                x_sdi_finance: str | None = Header(default=None)):
    """The spreadsheet is the request body. It is kept (so it can be built from, or its settings taken) and the
    rebuild is checked against the figures Excel saved in it, to the penny."""
    _check(x_sdi_key, x_sdi_finance)
    base = Path(name).name
    if not re.search(r"\.(xlsx|xlsm)$", base, re.I):
        raise HTTPException(status_code=400, detail="The Daily Sales report is an .xlsx workbook")
    body = await request.body()
    if not body or len(body) > MAX_BYTES:
        raise HTTPException(status_code=400, detail="Empty file, or over 60 MB")
    up = RUNS / "uploads"
    up.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w.\- ]+", "_", base)[-80:]
    f = up / f"{dt.datetime.now():%Y%m%d-%H%M%S}_{safe}"
    f.write_bytes(body)
    try:
        res = await asyncio.to_thread(_run, ["--json", "prove", str(f)], 300)
    except HTTPException as e:
        res = {"error": f"This doesn't read as the Daily Sales report: {e.detail}"}
    res["upload"] = f.name
    return res


@router.post("/settings")
async def settings(upload: str, x_sdi_key: str | None = Header(default=None),
                   x_sdi_finance: str | None = Header(default=None)):
    """Take the report lines, forecast, rebates, budget and closed months from a kept spreadsheet into the private
    settings file (months already there that the spreadsheet doesn't have are kept)."""
    _check(x_sdi_key, x_sdi_finance)
    f = _upload_path(upload)
    args = ["--json", "config", str(f)] + (["--out", os.environ["DAILY_SALES_CONFIG"]]
                                           if os.getenv("DAILY_SALES_CONFIG") else [])
    return await asyncio.to_thread(_run, args, 120)


@router.post("/build")
async def build(source: str, upload: str = "", year: int = 0, x_sdi_key: str | None = Header(default=None),
                x_sdi_finance: str | None = Header(default=None)):
    """Build a report: access (the save-down of the Access numbers), mig / uat (Sage X3, the newest pull), or sheet
    (a kept spreadsheet's own tabs). One build at a time."""
    _check(x_sdi_key, x_sdi_finance)
    if source not in SOURCES:
        raise HTTPException(status_code=400, detail="source is access, mig, uat or sheet")
    RUNS.mkdir(parents=True, exist_ok=True)
    if source == "sheet":
        args = ["--json", "sheet", str(_upload_path(upload)), "--out", str(RUNS)]
    elif source == "access":
        args = ["--json", "access", "--out", str(RUNS)] + (["--year", str(year)] if year else [])
    else:
        args = ["--json", "x3", "--env", source, "--out", str(RUNS)]
    if not _build_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Another report is being built - try again in a minute")
    try:
        res = await asyncio.to_thread(_run, args, 900)
    finally:
        _build_lock.release()
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "The report wasn't built")
    name = Path(res["file"]).stem
    j, _ = _report_paths(name)
    out = json.loads(j.read_text(encoding="utf-8"))
    out["name"] = name
    return out


@router.get("/reports")
def reports(x_sdi_key: str | None = Header(default=None), x_sdi_finance: str | None = Header(default=None)):
    _check(x_sdi_key, x_sdi_finance)
    out = []
    if RUNS.exists():
        for j in sorted(RUNS.glob("Daily_Sales_*.json"), key=lambda p: p.name[-22:], reverse=True)[:300]:
            if not REPORT.match(j.stem):
                continue
            try:
                d = json.loads(j.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            out.append({"name": j.stem, "source": d.get("source"), "built": d.get("built"), "month": d.get("month"),
                        "rows": d.get("rows"), "notes": len(d.get("notes") or []),
                        "has_file": j.with_suffix(".xlsx").exists()})
    return {"folder": str(RUNS), "reports": out}


@router.get("/report/{name}")
def report(name: str, x_sdi_key: str | None = Header(default=None), x_sdi_finance: str | None = Header(default=None)):
    _check(x_sdi_key, x_sdi_finance)
    j, _ = _report_paths(name)
    d = json.loads(j.read_text(encoding="utf-8"))
    d["name"] = name
    return d


@router.get("/report/{name}/file")
def report_file(name: str, x_sdi_key: str | None = Header(default=None),
                x_sdi_finance: str | None = Header(default=None)):
    _check(x_sdi_key, x_sdi_finance)
    _, x = _report_paths(name)
    if not x.exists():
        raise HTTPException(status_code=404, detail="The workbook isn't there any more")
    return FileResponse(x, filename=x.name,
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


TABS = ("OS Orders", "Invoiced", "DNI", "POR_TBL")


def _rows(x, tab, q, limit):
    """One tab of a report: its heading and the rows holding q (any cell, no case), up to limit."""
    from openpyxl import load_workbook
    wb = load_workbook(x, read_only=True, data_only=True)
    try:
        it = wb[tab].iter_rows(values_only=True)
        head = [str(h or "") for h in next(it, [])]
        qs = [w for w in q.lower().split() if w]
        out, n = [], 0
        for r in it:
            if not r or all(v in (None, "") for v in r):
                continue
            vals = [v.strftime("%d/%m/%Y") if isinstance(v, (dt.date, dt.datetime)) else v for v in r]
            if qs:
                text = " ".join("" if v is None else str(v) for v in vals).lower()
                if not all(w in text for w in qs):
                    continue
            n += 1
            if len(out) < limit:
                out.append(["" if v is None else v for v in vals])
        return {"tab": tab, "head": head, "rows": out, "matched": n, "shown": len(out), "q": q}
    finally:
        wb.close()


@router.get("/report/{name}/rows")
async def report_rows(name: str, tab: str, q: str = "", limit: int = 300, x_sdi_key: str | None = Header(default=None),
                      x_sdi_finance: str | None = Header(default=None)):
    """A data tab of a report, searched on the server (Invoiced runs to 13,000+ rows): every row holding all the
    words typed, the first `limit` shown and the full count given."""
    _check(x_sdi_key, x_sdi_finance)
    if tab not in TABS:
        raise HTTPException(status_code=400, detail="tab is OS Orders, Invoiced, DNI or POR_TBL")
    _, x = _report_paths(name)
    if not x.exists():
        raise HTTPException(status_code=404, detail="The workbook isn't there any more")
    return await asyncio.to_thread(_rows, x, tab, q[:80], max(10, min(limit, 2000)))


@router.get("/find")
async def find(number: str, x_sdi_key: str | None = Header(default=None),
               x_sdi_finance: str | None = Header(default=None)):
    """An Access or X3 document number -> the other one (legacy_numbers.py, read-only)."""
    _check(x_sdi_key, x_sdi_finance)
    n = number.strip()
    if not re.fullmatch(r"[\w\-/. ]{1,40}", n):
        raise HTTPException(status_code=400, detail="Type an order, invoice or works order number")
    args = ["find", n, "--json"] + (["--register", os.environ["LEGACY_NUMBERS"]] if os.getenv("LEGACY_NUMBERS") else [])
    return await asyncio.to_thread(_run, args, 60, LEGACY)
