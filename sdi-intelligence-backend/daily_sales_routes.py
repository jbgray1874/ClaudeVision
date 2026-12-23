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
add_live_orders_to_portal.py --finance-passcode, which asks for it, hidden, twice). With no passcode set up,
the data endpoints refuse. Five wrong passcodes in a row lock them for a minute.

SAGE X3 ONLY (James, 1 Dec): like Live Orders and Estimate -> X3, the report reads Sage X3 (read-only, through the Live
Orders pulls) and never Access SupplyChain. Today's spreadsheet is used only to check the rules (to the penny) and to
take Finance's own inputs (report lines, forecast, rebates, budget). Each X3 customer's report line comes from the
account manager mapping (MIG-AM) until Sage X3 holds it on the customer. Nothing here writes to Sage X3; it writes only
report files to DS_RUNS and the private settings file.

Endpoints (X-SDI-Key on all but the page and the architecture page, which hold no data; X-SDI-Finance where marked F):
    GET  /api/daily-sales/page                   the page (shown in the portal's frame)
    GET  /api/daily-sales/architecture           the shared System architecture page
    POST /api/daily-sales/ask                    Ask the guide (the page's user guide only - no figures)
    POST /api/daily-sales/unlock              F  is this the Finance passcode?
    GET  /api/daily-sales/status              F  settings (counts only), newest X3 pulls, report lines, register
    POST /api/daily-sales/check?name=         F  body = the spreadsheet: keep it, check the rules against it
    POST /api/daily-sales/settings?upload=    F  take report lines, forecast, rebates, budget, history from an upload
    POST /api/daily-sales/mapping?name=       F  body = the account manager mapping (MIG-AM): each X3 customer's line
    POST /api/daily-sales/build?source=       F  uat | mig: build a report from Sage X3
    GET  /api/daily-sales/inputs              F  Finance's inputs: rebates, forecast (the months the report uses), budget
    POST /api/daily-sales/inputs              F  save them {by, rebates: {month: {line: value}}, forecast, budget_fy}
    GET  /api/daily-sales/reports             F  every report built, newest first
    GET  /api/daily-sales/report/{name}       F  one report's figures (its JSON)
    GET  /api/daily-sales/report/{name}/file  F  the workbook
    GET  /api/daily-sales/report/{name}/rows?tab=&q=    F  a data tab, searched on the server
    GET  /api/daily-sales/report/{name}/rows.xlsx?tab=&q=   F  the same rows (all that match) as a spreadsheet
    GET  /api/daily-sales/find?number=        F  Access <-> X3 document number (the legacy-number register)

.env (written by add_live_orders_to_portal.py; all optional except the passcode):
    DS_HOME     folder holding daily_sales.py (C:\\SDI_X3\\repo\\sagex3\\reports\\daily_sales)
    DS_RUNS     where reports and uploaded spreadsheets are kept (default %USERPROFILE%\\SDI_X3_runs\\daily_sales)
    DS_PYTHON   python to run it with (default LIVE_ORDERS_PYTHON, else the portal's own)
    DAILY_SALES_CONFIG   the private settings file (C:\\ProgramData\\SDI\\daily_sales.json)
    DAILY_SALES_PASS_HASH   pbkdf2$<rounds>$<salt hex>$<hash hex> - never the passcode itself
    LEGACY_NUMBERS the register (C:\\ProgramData\\SDI\\legacy_numbers\\legacy_numbers.csv)
    DS_PULL        0 = Build doesn't pull invoices / deliveries first (X3 down, or a demo); default 1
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
SOURCES = {"uat": "Sage X3 - We are SDI (UAT)", "mig": "Sage X3 - SDI Mig (test)"}   # Sage X3 only (1 Dec)
MAX_BYTES = 60 * 1024 * 1024


def _x3_envs():
    """The Sage X3 environments every screen offers: SDI Mig, We are SDI and, once its settings are here, live (x3_envs.py)."""
    folder = str(HOME.parent.parent / "integration" / "x3_api")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import x3_envs
    return x3_envs


def _sources():
    try:
        return SOURCES | {k: f"Sage X3 - {v}" for k, v in _x3_envs().NAMES.items()}
    except Exception:                                      # noqa: BLE001 - the list can't be read: the two test ones
        return SOURCES


def _screen(path):
    """The page, with live on its switch once it's set up (and opened on live from go-live)."""
    try:
        return HTMLResponse(_x3_envs().page(Path(path).read_text(encoding="utf-8")), headers={"Cache-Control": "no-store"})
    except Exception:                                      # noqa: BLE001 - never lose a screen over this
        return FileResponse(path, media_type="text/html", headers={"Cache-Control": "no-store"})


_build_lock = threading.Lock()
_inputs_lock = asyncio.Lock()                             # one save of Finance's inputs at a time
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
        raise HTTPException(status_code=500, detail=err[-700:] or f"{script.name} said nothing")


def _report_paths(name):
    if not REPORT.match(name):
        raise HTTPException(status_code=400, detail="Not a report name")
    j, x = RUNS / f"{name}.json", RUNS / f"{name}.xlsx"
    if not j.exists():
        raise HTTPException(status_code=404, detail="No such report")
    return j, x


async def _keep_upload(request, base):
    body = await request.body()
    if not body or len(body) > MAX_BYTES:
        raise HTTPException(status_code=400, detail="Empty file, or over 60 MB")
    up = RUNS / "uploads"
    up.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w.\- ]+", "_", base)[-80:]
    f = up / f"{dt.datetime.now():%Y%m%d-%H%M%S}_{safe}"
    f.write_bytes(body)
    return f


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
    return _screen(PAGE)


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
                                   "on Sage X3 only (read-only), with the old Access document numbers beside X3's")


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
    """The spreadsheet is the request body. It is kept (so its settings can be taken) and the rules are checked
    against the figures Excel saved in it, to the penny. Reports are built from Sage X3 only, never from it."""
    _check(x_sdi_key, x_sdi_finance)
    base = Path(name).name
    if not re.search(r"\.(xlsx|xlsm)$", base, re.I):
        raise HTTPException(status_code=400, detail="The Daily Sales report is an .xlsx workbook")
    f = await _keep_upload(request, base)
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


def _conf_arg():
    """The settings file every step uses - the same one, said explicitly (1 Dec)."""
    return ["--config", os.environ["DAILY_SALES_CONFIG"]] if os.getenv("DAILY_SALES_CONFIG") else []


@router.get("/inputs")
async def inputs(x_sdi_key: str | None = Header(default=None), x_sdi_finance: str | None = Header(default=None)):
    """Finance's own figures - rebates and forecast for the months the report uses, and the year's budget - with the
    latest changes (who, when, old, new). 1 Dec: typed here instead of taken from the spreadsheet each time."""
    _check(x_sdi_key, x_sdi_finance)
    res = await asyncio.to_thread(_run, ["--json", "inputs"] + _conf_arg(), 60)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "Not read")
    return res


@router.post("/inputs")
async def inputs_save(request: Request, x_sdi_key: str | None = Header(default=None),
                      x_sdi_finance: str | None = Header(default=None)):
    _check(x_sdi_key, x_sdi_finance)
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(status_code=400, detail="Send JSON")
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Send JSON")
    RUNS.mkdir(parents=True, exist_ok=True)
    f = RUNS / f"inputs_{dt.datetime.now():%Y%m%d-%H%M%S-%f}.json"
    f.write_text(json.dumps(body), encoding="utf-8")
    try:
        async with _inputs_lock:
            res = await asyncio.to_thread(_run, ["--json", "set-inputs", str(f)] + _conf_arg(), 60)
    finally:
        try:
            f.unlink()
        except OSError:
            pass
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "Not saved")
    return res


@router.post("/mapping")
async def mapping(request: Request, name: str, x_sdi_key: str | None = Header(default=None),
                  x_sdi_finance: str | None = Header(default=None)):
    """The account manager mapping workbook (MIG-AM, SCRUM-373) is the request body: each X3 customer's report line
    goes into the private settings, so the X3 report adds up by the same lines as Finance's spreadsheet."""
    _check(x_sdi_key, x_sdi_finance)
    base = Path(name).name
    if not re.search(r"\.(xlsx|xlsm)$", base, re.I):
        raise HTTPException(status_code=400, detail="The account manager mapping is an .xlsx workbook")
    f = await _keep_upload(request, base)
    args = ["--json", "labels", str(f)] + (["--config", os.environ["DAILY_SALES_CONFIG"]]
                                           if os.getenv("DAILY_SALES_CONFIG") else [])
    res = await asyncio.to_thread(_run, args, 120)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "Not taken")
    return res


@router.post("/build")
async def build(source: str, x_sdi_key: str | None = Header(default=None),
                x_sdi_finance: str | None = Header(default=None)):
    """Build a report from Sage X3's newest pull: uat (We are SDI) or mig (SDI Mig). One build at a time."""
    _check(x_sdi_key, x_sdi_finance)
    if source not in _sources():
        raise HTTPException(status_code=400, detail="source is uat (We are SDI), mig (SDI Mig) or live (once it's set up) - Sage X3 only")
    RUNS.mkdir(parents=True, exist_ok=True)
    args = ["--json", "x3", "--env", source, "--out", str(RUNS)] + _conf_arg() \
        + ([] if os.getenv("DS_PULL", "1") == "0" else ["--pull"])   # invoices + deliveries first (DS_PULL=0: not)
    if not _build_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Another report is being built - try again in a minute")
    try:
        res = await asyncio.to_thread(_run, args, 1500)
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


def _rows(x, tab, q, limit, raw=False):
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
            vals = list(r) if raw else [v.strftime("%d/%m/%Y") if isinstance(v, (dt.date, dt.datetime)) else v for v in r]
            if qs:
                text = " ".join("" if v is None else (v.strftime("%d/%m/%Y") if isinstance(v, (dt.date, dt.datetime))
                                                      else str(v)) for v in vals).lower()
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


def _rows_xlsx(x, tab, q):
    """Every row of a tab holding q, as its own workbook (1 Dec, James: "she will also need to export to a s/sheet")."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    r = _rows(x, tab, q, 1_000_000, raw=True)
    wb = Workbook()
    ws = wb.active
    ws.title = tab[:31]
    ws.append(r["head"])
    for i in range(1, len(r["head"]) + 1):
        c = ws.cell(1, i)
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864")
        ws.column_dimensions[get_column_letter(i)].width = max(10, min(40, len(str(r["head"][i - 1])) + 4))
    for row in r["rows"]:
        ws.append(row)
        for c in ws[ws.max_row]:
            if isinstance(c.value, (dt.date, dt.datetime)):
                c.number_format = "dd/mm/yyyy"
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), r["matched"]


@router.get("/report/{name}/rows.xlsx")
async def report_rows_xlsx(name: str, tab: str, q: str = "", x_sdi_key: str | None = Header(default=None),
                           x_sdi_finance: str | None = Header(default=None)):
    """A data tab's rows holding every word of q (all of them, not just the first 300) as an Excel file."""
    from fastapi.responses import Response
    _check(x_sdi_key, x_sdi_finance)
    if tab not in TABS:
        raise HTTPException(status_code=400, detail="tab is OS Orders, Invoiced, DNI or POR_TBL")
    _, x = _report_paths(name)
    if not x.exists():
        raise HTTPException(status_code=404, detail="The workbook isn't there any more")
    body, n = await asyncio.to_thread(_rows_xlsx, x, tab, q[:80])
    fn = f"{name}_{tab.replace(' ', '_')}" + (f"_{re.sub(r'[^A-Za-z0-9]+', '-', q)[:30]}" if q else "") + ".xlsx"
    return Response(body, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{fn}"', "X-Rows": str(n),
                             "Cache-Control": "no-store"})


@router.get("/find")
async def find(number: str, x_sdi_key: str | None = Header(default=None),
               x_sdi_finance: str | None = Header(default=None)):
    """An old Access or an X3 document number -> the other one (legacy_numbers.py: the register built from the
    migration files after the go-live load - it doesn't read Access)."""
    _check(x_sdi_key, x_sdi_finance)
    n = number.strip()
    if not re.fullmatch(r"[\w\-/. ]{1,40}", n):
        raise HTTPException(status_code=400, detail="Type an order, invoice or works order number")
    args = ["find", n, "--json"] + (["--register", os.environ["LEGACY_NUMBERS"]] if os.getenv("LEGACY_NUMBERS") else [])
    return await asyncio.to_thread(_run, args, 60, LEGACY)
