"""SDI Intelligence's Sage X3 pages as a service of their own, for the new server (2 Jan 2027).

James: "we have to move to the newe server bnefore monday foir all sage x3 SDI Intelligence web page services".
The same five sets of pages the portal has (Live Orders and everything under it, Estimate -> X3, Daily Sales, the Tracker,
Commercial Invoices), from the same files, and nothing else: no CRM, HR, email or estimating code runs here, so nothing
can run twice. The front door on SDI-APP01 sends the addresses in PREFIXES here and everything else to the portal as before.

Run from the portal's own folder (it uses that .env):
    .venv\\Scripts\\python.exe -m uvicorn x3_pages_app:app --host 0.0.0.0 --port 8071 --forwarded-allow-ips 10.0.0.5
"""
import os
import platform

from fastapi import FastAPI
from fastapi.responses import JSONResponse

import config                                            # first: it reads .env, which the pages' settings come from
import auth
import session_from_portal

session_from_portal.install(auth)

from commercial_invoice_routes import router as commercial_invoice_router     # noqa: E402 - after the settings
from daily_sales_routes import router as daily_sales_router                   # noqa: E402
from estimating_routes import router as estimating_router                     # noqa: E402
from live_orders_routes import router as live_orders_router                   # noqa: E402
from tracker_routes import router as tracker_router                           # noqa: E402

PREFIXES = ("/api/live-orders", "/api/estimate-x3", "/api/daily-sales", "/api/tracker", "/api/commercial-invoice")
# What may be reached on the outside address (SDI_PUBLIC_HOSTS): the same two as in the portal's own list
# (_PUBLIC_ALLOW, added by add_live_orders_to_portal.py). Both ask for a Microsoft sign-in themselves.
OUTSIDE = ("/api/tracker", "/api/live-orders/pinv")

app = FastAPI(title="SDI Intelligence: Sage X3 pages", docs_url=None, redoc_url=None, openapi_url=None)
for r in (live_orders_router, estimating_router, daily_sales_router, tracker_router, commercial_invoice_router):
    app.include_router(r)


@app.middleware("http")
async def outside_guard(request, call_next):
    if auth.PUBLIC_HOSTS and auth.request_host(request) in auth.PUBLIC_HOSTS:
        path = request.url.path
        if not any(path == a or path.startswith(a + "/") for a in OUTSIDE):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
    response = await call_next(request)
    response.headers["X-SDI-Server"] = platform.node()
    return response


@app.get("/api/x3-pages/health")
def health():
    return {"ok": True, "server": platform.node(), "sign_in_from": os.getenv("SDI_SESSION_FROM", ""),
            "overnight": os.getenv("LIVE_ORDERS_OVERNIGHT", "05:30"), "real_time": os.getenv("X3_LIVE", "")}
