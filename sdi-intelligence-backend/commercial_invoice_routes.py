"""
Commercial Invoices endpoints for the SDI Intelligence portal (REP-27, Jira SCRUM-366). Written 30 Nov 2026.
One commercial invoice for several sales orders / pick notes - typed one by one or as ranges.

    from commercial_invoice_routes import router as commercial_invoice_router
    app.include_router(commercial_invoice_router)          (add_live_orders_to_portal.py does it)

The work is done by sagex3/reports/commercial_invoice/commercial_invoice.py (CI_HOME), imported here. It reads Sage X3
read-only, as Live Orders does (being set up), or made-up demo lines. It never reads Access SupplyChain: today's Access
invoice was studied (access_reference/) only to rebuild the same process on Sage X3.
Invoices made are kept on the server (CI_RUNS: data, Excel, printable page, PDF) and on K: (CI_SHARE =
K:\\Logistics\\Commercial Invoices: PDF, Excel, data and a running list; Test\\ until go-live) - ci_store.py (1 Dec).
The customs statement and each customer's last EORI / shipped by / Incoterms are kept in the private settings file
(CI_SETTINGS, C:\\ProgramData\\SDI\\commercial_invoice.json). Nothing here writes to Sage X3 or Access.

Endpoints (X-SDI-Key on all but the page):
    GET  /api/commercial-invoice/page
    GET  /api/commercial-invoice/settings          lists, defaults, which sources are set up, where invoices are saved
    GET  /api/commercial-invoice/storage           can the server save to K: (and make PDFs)
    POST /api/commercial-invoice/lines             {picks: "40015356, 40015360-40015365", source}
    POST /api/commercial-invoice/doc               {invoice}: the invoice layout (one layout for screen, PDF, print)
    POST /api/commercial-invoice/make              {header..., source, lines: [...]}: make and keep the invoice
    GET  /api/commercial-invoice/invoices          past invoices: ?q= &frm= &to= (YYYY-MM-DD) &kind=real|test &offset= &limit=
    GET  /api/commercial-invoice/invoice/{name}    one invoice
    GET  /api/commercial-invoice/invoice/{name}/file   its Excel
    GET  /api/commercial-invoice/invoice/{name}/pdf    its PDF (made now if it's missing)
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
_index_cache = {}                                          # past invoices: path -> (mtime, summary)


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


def _store():
    """Where invoices are kept and the past-invoices search (ci_store.py), loaded fresh like the builder."""
    f = HOME / "ci_store.py"
    if not f.exists():
        raise HTTPException(status_code=500, detail=f"ci_store.py not found in {HOME} (CI_HOME)")
    spec = importlib.util.spec_from_file_location("ci_store", f)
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
            "sources": {"x3": True, "demo": True},            # 1 Dec: Sage X3 pick tickets (We are SDI) - not Access
            "share_user": _store().SHARE_USER}


@router.get("/storage")
def storage(x_sdi_key: str = Header(default="")):
    _check_key(x_sdi_key)
    return _store().status()


@router.post("/doc")
async def doc(request: Request, x_sdi_key: str = Header(default="")):
    _check_key(x_sdi_key)
    inv = await request.json()
    if not isinstance(inv, dict):
        raise HTTPException(status_code=400, detail="Send the invoice")
    return {"html": _store().doc_html(inv)}


@router.post("/lines")
async def lines(request: Request, x_sdi_key: str = Header(default="")):
    _check_key(x_sdi_key)
    b = await request.json()
    ci = _ci()
    try:
        picks = ci.parse_picks(b.get("picks"))
        if not picks:
            raise ValueError("Type at least one pick note number")
        res = ci.lines_for(picks, b.get("source") or "x3")
        got, notes = res if isinstance(res, tuple) else (res, [])
    except (ValueError, RuntimeError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:                                  # the database: say what went wrong, plainly
        raise HTTPException(status_code=502, detail=f"Couldn't read the pick notes: {e}")
    found = sorted({str(l["pick"]) for l in got if l.get("pick") not in (None, "")})
    custs = sorted({l.get("customer") or "" for l in got} - {""})
    preset = ci.settings().get("customers", {}).get(custs[0], {}) if len(custs) == 1 else {}
    try:                                                    # 1 Dec: the customer's other picked, not-invoiced pick notes
        others = ci.open_picks(picks, b.get("source") or "x3", got) if found and hasattr(ci, "open_picks") else []
    except Exception:                                       # noqa: BLE001 - a suggestion only; the lines still stand
        others = []
    return {"picks": picks, "found": found, "missing": [p for p in picks if str(p) not in found], "lines": got,
            "customers": custs, "preset": preset, "others": others, "notes": notes}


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
    inv["source"] = str(b.get("source") or "demo")[:10]   # demo / x3 (test) - "live" only after go-live
    store = _store()
    with _lock:
        stem = f"Commercial_invoice_{re.sub(r'[^A-Za-z0-9-]', '', inv['invoice_no']) or 'draft'}_{dt.datetime.now():%Y-%m-%d_%H%M%S}"
        saved = store.save(inv, stem, ci, RUNS)             # server copy, PDF, then K: and the running list
        try:
            ci.remember(inv["customer"], b)
        except OSError:
            pass                                            # the settings file is a convenience, not the invoice
    return {"ok": True, "name": stem, "invoice": inv, "saved": saved, "html": store.doc_html(inv)}


@router.get("/invoices")
def invoices(q: str = "", frm: str = "", to: str = "", kind: str = "", offset: int = 0, limit: int = 50,
             x_sdi_key: str = Header(default="")):
    """Past invoices, newest first: every word of q must match (invoice no, pick note, sales order, customer,
    customer PO, part, raised by, shipped by); frm / to are dates made (YYYY-MM-DD); kind real / test / all."""
    _check_key(x_sdi_key)
    for d in (frm, to):
        if d and not re.fullmatch(r"\d{4}-\d\d-\d\d", d):
            raise HTTPException(status_code=400, detail="Dates are YYYY-MM-DD")
    return _store().search(q[:200], frm, to, kind, offset, limit, RUNS, _index_cache)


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


@router.get("/invoice/{name}/pdf")
def invoice_pdf(name: str, x_sdi_key: str = Header(default="")):
    _check_key(x_sdi_key)
    j = _file(name, "json")
    pdf = j.with_suffix(".pdf")
    if not pdf.exists():                                    # made before 1 Dec, or Edge failed then: try now
        with _lock:
            notes = _store()._local_files(RUNS, name, _ci(), json.loads(j.read_text(encoding="utf-8")))
        if not pdf.exists():
            raise HTTPException(status_code=404, detail="The server couldn't make the PDF (" + "; ".join(notes) +
                                "). Open the invoice and use Print / save as PDF instead.")
    return FileResponse(pdf, filename=pdf.name, media_type="application/pdf", headers={"Cache-Control": "no-store"})
