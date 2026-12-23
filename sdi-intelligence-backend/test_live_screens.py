"""Every screen with and without live Sage X3 (23 Dec, SCRUM-384). No network and no Sage X3: made-up settings only.
Three stages: live not set up; set up before go-live; from go-live. Run where FastAPI is installed (the portal's Python):
    python test_live_screens.py             the routes and the page text
    python test_live_screens.py serve 8123  the same portal on a port, for a browser test (stage from LIVE_STAGE)"""
import datetime as dt
import json
import os
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
T = Path(tempfile.mkdtemp())
LO, EST, DS, API = (REPO / "sagex3" / p for p in ("production/live_orders", "estimating", "reports/daily_sales", "integration/x3_api"))
for d in ("runs", "share", "est", "ds", "exports"):
    (T / d).mkdir()
os.environ.update(
    LIVE_ORDERS_RUNS=str(T / "runs"), LIVE_ORDERS_SHARE=str(T / "share"), LIVE_ORDERS_HOME=str(LO), LIVE_ORDERS_OVERNIGHT="off",
    LIVE_ORDERS_DASHBOARD=str(LO / "live_orders_dashboard.html"), EST_HOME=str(EST), EST_RUNS=str(T / "est"), EST_SHARE="",
    EST_PAGE=str(EST / "est_x3_page.html"), DS_HOME=str(DS), DS_RUNS=str(T / "ds"), DS_PAGE=str(DS / "daily_sales_page.html"),
    X3_API_CONFIG=str(T / "x3_api.json"), X3_LOAD_CONFIG=str(T / "x3_load.json"), X3_EXPORT_DIR=str(T / "exports" / "X3"),
    PINV_WORK=str(T / "pinv"), PINV_NO_PULL="1", MS_HOME=str(T / "ms"), RECON_HOME=str(T / "recon"), X3_LIVE="off")
TRN = dict(site="https://sdi-displays-trn.uk.sagex3.com", endpoint="X3ERPV12_SDIMIG", folder="SDIMIG", client_id="t", user="U", secret="s" * 20)
for f in ("x3_api.json", "x3_load.json"):
    (T / f).write_text(json.dumps(TRN))
cfg = types.ModuleType("config")
cfg.API_KEY = ""
sys.modules["config"] = cfg
sys.path[:0] = [str(HERE), str(API), str(LO)]
import x3_api as A  # noqa: E402
import x3_envs as E  # noqa: E402
from fastapi import FastAPI  # noqa: E402
import live_orders_routes as LR  # noqa: E402
import estimating_routes as ER  # noqa: E402
import daily_sales_routes as DR  # noqa: E402

app = FastAPI()
for r in (LR, ER, DR):
    app.include_router(r.router)
LIVE = dict(TRN, site=A.LIVE_SITE, endpoint="LIVE_EP", client_id="l")
TODAY = dt.date.today()
day = lambda n: (TODAY + dt.timedelta(days=n)).isoformat()


def stage(n):
    """1: live not set up; 2: set up, before go-live; 3: from go-live, writing open."""
    for f in ("x3_api_live.json", "x3_load_live.json"):
        (T / f).unlink(missing_ok=True)
    A.GO_LIVE = day(5) if n < 3 else day(0)
    if n > 1:
        (T / "x3_api_live.json").write_text(json.dumps(LIVE))
        (T / "x3_load_live.json").write_text(json.dumps(dict(LIVE, writes_from=A.GO_LIVE)))


PAGES = {"Live Orders": "/api/live-orders/dashboard", "Prototypes": "/api/live-orders/prototypes/page",
         "Regional Revenue": "/api/live-orders/revenue/page", "Sage X3 Search": "/api/live-orders/search/page",
         "Customer Services": "/api/live-orders/cs/page", "FGSL": "/api/live-orders/fgsl/page",
         "Purchase Invoice Match": "/api/live-orders/pinv/page", "Reconciliation": "/api/live-orders/recon/page"}


def main():
    from fastapi.testclient import TestClient
    PAGES["Estimate"] = next(r.path for r in ER.router.routes if r.path.endswith("/page"))
    PAGES["Daily Sales"] = next(r.path for r in DR.router.routes if r.path.endswith("/page"))
    c, fails = TestClient(app), []

    def ok(x, what):
        print(("PASS  " if x else "FAIL  ") + what)
        if not x:
            fails.append(what)

    for n, name in ((1, "live not set up"), (2, "set up, before go-live"), (3, "from go-live")):
        stage(n)
        print(f"== {name}")
        for k, u in PAGES.items():
            r = c.get(u)
            t = r.text
            btn = ('data-env="live"' in t) or ('data-src="live"' in t)
            first = "window.SDI_ENV0='live'" in t
            ok(r.status_code == 200 and btn == (n > 1) and first == (n == 3),
               f"{k}: live {'on' if n > 1 else 'not on'} its switch, opens on {'live' if n == 3 else 'the usual one'}")
        r = c.get("/api/live-orders/status?env=live")
        ok(r.status_code == (400 if n == 1 else 200), f"asking the portal for live: {'refused' if n == 1 else 'answered'} ({r.status_code})")
        ok(("live" in DR._sources()) == (n > 1), "Daily Sales can build from it" if n > 1 else "Daily Sales can't build from it")
        ok(E.sending("mig") == ("live" if n == 3 else "mig"), f"a scheduled email that names SDI Mig is sent from {'live' if n == 3 else 'SDI Mig'}")
        import x3_invoice_match as M
        import cs_multisite as S
        for w, f in (("purchase invoices", M.can_create), ("Customer Services orders", S.can_create)):
            y, why = f("live")
            ok(y == (n == 3) and (y or why), f"creating {w} on live: {'open' if y else why}")
        ok(M.can_create("uat")[0], "creating in We are SDI is as before")
    ok(E.subject("live") == "" and E.subject("mig").startswith("TEST") and E.subject("uat").startswith("TEST"),
       "from go-live an email from either test environment says TEST")
    stage(1)
    ok(E.subject("uat") == "" and E.default("uat") == "uat", "before go-live We are SDI is as before")
    A.GO_LIVE = day(0)
    ok(E.default("uat") == "uat" and E.subject("uat").startswith("TEST"), "go-live day without live set up: marked TEST, never passed off as live")
    ok(LR._env_of("SDI_Live_Orders_LIVE_2027-01-04_0815") == "live" and LR._runs("live").name.endswith("_LIVE")
       and LR._runs("mig") == LR.RUNS, "live's workbooks and folder are its own")
    print("\n" + ("ALL PASS" if not fails else f"{len(fails)} FAILED"))
    return 1 if fails else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["serve"]:
        import uvicorn
        stage(int(os.environ.get("LIVE_STAGE", "3")))
        uvicorn.run(app, port=int(sys.argv[2]), log_level="warning")
    else:
        sys.exit(main())
