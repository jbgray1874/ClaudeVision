"""
Commercial Invoices endpoints for the SDI Intelligence portal (REP-27, Jira SCRUM-366). Written 30 Nov 2026.
One commercial invoice for several sales orders / pick notes - typed one by one or as ranges.

    from commercial_invoice_routes import router as commercial_invoice_router
    app.include_router(commercial_invoice_router)          (add_live_orders_to_portal.py does it)

The work is done by sagex3/reports/commercial_invoice/commercial_invoice.py (CI_HOME), imported here. It reads Access
read-only (SDI_SQL_CONN) once the Access report's own query is in place, Sage X3 after go-live, or made-up demo lines.
Invoices made are kept in CI_RUNS (json + Excel); the customs statement and each customer's last EORI / shipped by /
Incoterms are kept in the private settings file (CI_SETTINGS, C:\\ProgramData\\SDI\\commercial_invoice.json).
Nothing here writes to Access or Sage X3.

Endpoints (X-SDI-Key on all but the page):
    GET  /api/commercial-invoice/page
    GET  /api/commercial-invoice/settings          lists, defaults, which sources are set up
    POST /api/commercial-invoice/lines             {picks: "40015356, 40015360-40015365", source}
    POST /api/commercial-invoice/make              {header..., lines: [...]}: save the invoice (json + Excel)
    GET  /api/commercial-invoice/invoices          every invoice made, newest first
    GET  /api/commercial-invoice/invoice/{name}    one invoice
    GET  /api/commercial-invoice/invoice/{name}/file   its Excel
"""
import datetime as dt
import importlib.util
import json
import os
import re
import threading
from pathlib import Path

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import FileResponse

import config

router = APIRouter(prefix="/api/commercial-invoice", tags=["commercial-invoice"])

HOME = Path(os.getenv("CI_HOME", r"C:\SDI_X3\repo\sagex3\reports\commercial_invoice"))
RUNS = Path(os.getenv("CI_RUNS", str(Path.home() / "SDI_X3_runs" / "commercial_invoice")))
PAGE = Path(os.getenv("CI_PAGE", str(Path(__file__).with_name("commercial_invoice_page.html"))))
NAME = re.compile(r"^Commercial_invoice_[A-Za-z0-9-]*_\d{4}-\d\d-\d\d_\d{6}$")
_lock = threading.Lock()


def _check_key(key):
    if config.API_KEY and key != config.API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing X-SDI-Key")


def _ci():
    """The builder, loaded fresh from the repo copy (so a robocopy updates it without a restart)."""
    f = HOME / "commercial_invoice.py"
    if not f.exists():
        raise HTTPException(status_code=500, detail=f"commercial_invoice.py not found in {HOME} (CI_HOME)")
    spec = importlib.util.spec_from_file_location("commercial_invoice", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@router.get("/page")
def page():
    if not PAGE.exists():
        raise HTTPException(status_code=404, detail=f"Page not found: {PAGE}")
    return FileResponse(PAGE, media_type="text/html", headers={"Cache-Control": "no-store"})


@router.get("/settings")
def settings(x_sdi_key: str = Header(default="")):
    _check_key(x_sdi_key)
    ci = _ci()
    s = ci.settings()
    return {"incoterms": ci.INCOTERMS, "shipped_by": s["shipped_by"], "raised_by": s["raised_by"],
            "defaults": {k: s[k] for k in ("consignee", "pallet_kg", "cpc", "incoterms", "materials", "reason", "statement")},
            "sources": {"access": ci.ACCESS_SQL.exists() and bool(os.getenv("SDI_SQL_CONN")),
                        "access_query": ci.ACCESS_SQL.exists(), "access_conn": bool(os.getenv("SDI_SQL_CONN")),
                        "x3": False, "demo": True}}


@router.post("/lines")
async def lines(request: Request, x_sdi_key: str = Header(default="")):
    _check_key(x_sdi_key)
    b = await request.json()
    ci = _ci()
    try:
        picks = ci.parse_picks(b.get("picks"))
        if not picks:
            raise ValueError("Type at least one pick note number")
        got = ci.lines_for(picks, b.get("source") or "access")
    except (ValueError, RuntimeError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:                                  # the database: say what went wrong, plainly
        raise HTTPException(status_code=502, detail=f"Couldn't read the pick notes: {e}")
    found = sorted({int(l["pick"]) for l in got if str(l.get("pick", "")).isdigit()})
    custs = sorted({l.get("customer") or "" for l in got} - {""})
    preset = ci.settings().get("customers", {}).get(custs[0], {}) if len(custs) == 1 else {}
    try:                                                    # 1 Dec: the customer's other picked, not-invoiced pick notes
        others = ci.open_picks(picks, b.get("source") or "access") if found and hasattr(ci, "open_picks") else []
    except Exception:                                       # noqa: BLE001 - a suggestion only; the lines still stand
        others = []
    return {"picks": picks, "found": found, "missing": [p for p in picks if p not in found], "lines": got,
            "customers": custs, "preset": preset, "others": others}


@router.post("/make")
async def make(request: Request, x_sdi_key: str = Header(default="")):
    _check_key(x_sdi_key)
    b = await request.json()
    ci = _ci()
    if not b.get("lines"):
        raise HTTPException(status_code=400, detail="No lines - find the pick notes first")
    if not (b.get("raised_by") or "").strip():
        raise HTTPException(status_code=400, detail="Type who raised it (Raised by)")
    inv = ci.make(b, b["lines"])
    if inv["stop"]:
        raise HTTPException(status_code=400, detail="; ".join(c[1] for c in inv["checks"] if c[0] == "STOP"))
    with _lock:
        RUNS.mkdir(parents=True, exist_ok=True)
        stem = f"Commercial_invoice_{re.sub(r'[^A-Za-z0-9-]', '', inv['invoice_no']) or 'draft'}_{dt.datetime.now():%Y-%m-%d_%H%M%S}"
        (RUNS / f"{stem}.json").write_text(json.dumps(inv, indent=1, default=str), encoding="utf-8")
        ci.write_xlsx(inv, RUNS / f"{stem}.xlsx")
        try:
            ci.remember(inv["customer"], b)
        except OSError:
            pass                                            # the settings file is a convenience, not the invoice
    return {"ok": True, "name": stem, "invoice": inv}


@router.get("/invoices")
def invoices(x_sdi_key: str = Header(default="")):
    _check_key(x_sdi_key)
    out = []
    for f in sorted(RUNS.glob("Commercial_invoice_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:300]:
        try:
            inv = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({"name": f.stem, "invoice_no": inv.get("invoice_no"), "made": inv.get("made"),
                    "customer": inv.get("customer_name") or inv.get("customer"), "picks": inv.get("picks", []),
                    "sales_orders": inv.get("sales_orders", []), "lines": len(inv.get("lines", [])),
                    "total_value": inv.get("total_value", {}), "raised_by": inv.get("raised_by")})
    return {"invoices": out}


def _file(name, ext):
    if not NAME.match(name or ""):
        raise HTTPException(status_code=400, detail="Bad invoice name")
    f = RUNS / f"{name}.{ext}"
    if not f.exists():
        raise HTTPException(status_code=404, detail="Not found")
    return f


@router.get("/invoice/{name}")
def invoice(name: str, x_sdi_key: str = Header(default="")):
    _check_key(x_sdi_key)
    return json.loads(_file(name, "json").read_text(encoding="utf-8"))


@router.get("/invoice/{name}/file")
def invoice_file(name: str, x_sdi_key: str = Header(default="")):
    _check_key(x_sdi_key)
    f = _file(name, "xlsx")
    return FileResponse(f, filename=f.name, headers={"Cache-Control": "no-store"},
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
