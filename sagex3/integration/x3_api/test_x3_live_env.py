"""Tests for the LIVE environment (23 Dec): its own settings, never mixed with training, locked for writing until its day.
No network: every call that would go out is caught. Run: python test_x3_live_env.py"""
import argparse
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

T = Path(tempfile.mkdtemp())
os.environ.update(X3_API_CONFIG=str(T / "x3_api.json"), X3_LOAD_CONFIG=str(T / "x3_load.json"), X3_EXPORT_DIR=str(T / "X3_exports"))
TRN = dict(site="https://sdi-displays-trn.uk.sagex3.com", folder="SDIMIG", endpoint="X3ERPV12_SDIMIG", graphql_path="/xtrem/api",
           aud="empty", endpoint_header=True, token_seconds=300, connector="conn")
(T / "x3_api.json").write_text(json.dumps(dict(TRN, client_id="trn-read", user="U", secret="s" * 20)))
(T / "x3_load.json").write_text(json.dumps(dict(TRN, client_id="trn-write", user="U", secret="w" * 20)))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import x3_api as A  # noqa: E402
import x3_load as L  # noqa: E402
import x3_product_text as P  # noqa: E402
import x3_soap as W  # noqa: E402
import x3_verify as V  # noqa: E402

fails, SENT = [], []


def ok(c, what):
    print(("PASS  " if c else "FAIL  ") + what)
    if not c:
        fails.append(what)


def no(fn, *a, has="", **k):
    try:
        fn(*a, **k)
    except SystemExit as e:
        return has.lower() in str(e).lower()
    return False


A.http = lambda m, url, h, body=None, timeout=60, **k: (SENT.append(url), (200, '{"data": {}}'))[1]
A.raw = lambda m, url, h, body=None, timeout=60, **k: (SENT.append(url), (200, {}, "<status>1</status>"))[1]
D = lambda n: (dt.date.today() + dt.timedelta(days=n)).isoformat()
ns = lambda **k: argparse.Namespace(**{**dict(endpoint="", client_id="", user="", connector="", folder="", soap_pool="",
                                             secret_from_clipboard=True), **k})
wr = lambda **k: argparse.Namespace(**{**dict(from_="", off=False, early=False, by="Tester"), **k})

print("== before live is set up")
ok(sorted(A.ENVS) == ["mig", "uat"], "only SDI Mig and We are SDI are offered")
ok(no(A.for_env, A.load_conf(), "live", has="isn't set up yet"), "asking for live says it isn't set up")
ok(V.main(["connections", "--env", "live"]) == 1, "the connection check says so too, without failing")
ok(no(L.run_env, {"env": {"key": "live", "label": "We are SDI (LIVE)"}}, has="isn't set up here"),
   "an estimate checked against live is never loaded into SDI Mig instead")

print("== setting it up")
L._clipboard = lambda: "L" * 24
ok(no(L.setup_live, ns(app="read"), has="--endpoint"), "nothing is saved without the endpoint, client ID and user")
ok(no(L.setup_live, ns(app="read", endpoint="X3ERPV12_ACUX3", client_id="trn-read", user="U"), has="TRAINING"),
   "training's client ID is refused")
# the worst case on purpose: live's endpoint has the SAME name as We are SDI's on training
ok(L.setup_live(ns(app="read", endpoint="X3ERPV12_ACUX3", client_id="live-read", user="INT")) == 0, "the read connection saves")
ok(L.setup_live(ns(app="write", endpoint="X3ERPV12_ACUX3", client_id="live-write", user="INT", soap_pool="SDILIVE")) == 0,
   "the write connection saves")
ok(A.add_live() and sorted(A.ENVS) == ["live", "mig", "uat"], "then live is offered")
ok(json.loads((T / "x3_api.json").read_text())["client_id"] == "trn-read", "training's own settings are untouched")

print("== never mixed")
r, w = A.for_env(A.load_conf(), "live"), A.for_env(L.load_conf(), "live")
ok((r["client_id"], w["client_id"], r["site"]) == ("live-read", "live-write", A.LIVE_SITE) and r["secret"] == "L" * 24,
   "live uses its own address, application and secret, for reading and for writing")
ok(r["graphql_path"] == "/xtrem/api" and r["aud"] == "empty", "how to sign in is copied from training")
u = A.for_env(L.load_conf(), "uat")
ok(u["site"] == TRN["site"] and u["client_id"] == "trn-write", "We are SDI still goes to training")
ok(no(A.for_env, r, "uat", has="Refused"), "live's settings can't be pointed at training")
ok(W.pool_for(u) == "SDIEST" and W.pool_for(w) == "SDILIVE", "each has its own import pool, though the endpoints share a name")
ok(L.schema_file(L.schema_key(u)) != L.schema_file(L.schema_key(w)), "and its own saved schema")
ok(A.exports_root("live").name == "X3_exports_LIVE", "live's data goes to its own folder")
for env in ("live", "uat"):
    d = A.exports_root(env) / "2027-01-04"
    d.mkdir(parents=True)
    A.stamp_env(d, env)
    ok(A.folder_env(d) == env and not A.wrong_env(d), f"a folder of {env}'s data is known as {env}'s")
d = T / "copied"
d.mkdir()
(d / "api_log.json").write_text(json.dumps({"site": A.LIVE_SITE, "endpoint": "X3ERPV12_ACUX3"}))
ok(A.folder_env(d) == "live" and A.wrong_env(d, want="uat"), "live data copied into We are SDI's folder is left out")
A.save_conf(dict(r, rest_ok=True))
ok(json.loads((T / "x3_api_live.json").read_text()).get("rest_ok") and "_file" not in (T / "x3_api_live.json").read_text()
   and "rest_ok" not in (T / "x3_api.json").read_text(), "saving live's settings changes live's file only")
for bad in ("https://sdi-displays-prd.uk.sagex3.com.evil.com", "https://other-prd.uk.sagex3.com", "http://sdi-displays-prd.uk.sagex3.com"):
    ok(no(L.guard, dict(w, site=bad), has="Refused"), f"refused: {bad}")

print("== live is locked until its day")
NODE = {"pi": ["x3Purchasing", "purchaseInvoice"], "so": ["x3Sales", "salesOrder"], "item": ["x3MasterData", "product"],
        "bp": ["x3MasterData", "supplier"]}
create = lambda c, n: L.send_create(c, NODE[n], "data", "X_Input", ["id"], {"a": 1})
imp = lambda c: W.import_lines(c, "SDILIVE", "YA004BOMP", ["E;1"])
text = lambda c: P._post(c, "mutation {}", {})


def locked(c, has):
    SENT.clear()
    return all(no(f, has=has) for f in (lambda: create(c, "pi"), lambda: create(c, "so"), lambda: create(c, "item"),
                                         lambda: imp(c), lambda: text(c))) and not SENT


ok(locked(w, "hasn't been switched on"), "switched off: no invoice, order, product, import or text leaves - nothing is sent")
s = L.status("live")
ok(s["setup"] and not s.get("target_ok") and "can only be read" in s.get("problem", "") and not s["ready"],
   "the Estimating screen is told live can only be read")
ok(no(L.live_writes, wr(from_="2026-12-28"), has="before go-live"), "a day before go-live is refused")
L.live_writes(wr(from_="2027-01-04"))
ok(L.writes_from(A.for_env(L.load_conf(), "live")) == "2027-01-04", "go-live day can be set in advance")
ok(locked(dict(w, writes_from=D(1)), "until"), "set for tomorrow: still nothing is sent today")
ok(locked(dict(w, writes_from="soon"), "hasn't been switched on"), "a date that isn't a date counts as off")
on = dict(w, writes_from=D(0))
SENT.clear()
ok(all(create(on, n)[0] for n in ("pi", "so", "item")) and len(SENT) == 3 and all(x.startswith(A.LIVE_SITE) for x in SENT),
   "from its day: invoices, orders and products are created, on live")
imp(on), text(on)
ok(len(SENT) == 5, "and the import templates and product texts go")
SENT.clear()
ok(no(create, on, "bp", has="can't be created on live") and not SENT, "nothing else can be created on live")
L.live_writes(wr(off=True))
ok(L.writes_from(A.for_env(L.load_conf(), "live")) == "", "and it can be switched off again")
ok(len(L.HISTORY.read_text().splitlines()) == 2, "each change is logged")

print("== training is as it was")
SENT.clear()
ok(create(u, "pi")[0] and create(u, "bp")[0] and SENT[0].startswith(TRN["site"]), "creates still go to training")
ok(no(L.guard, dict(u, endpoint="X3ERPV12_SEED"), has="Refused"), "other training folders are still refused")
ok(V.main(["connections", "--env", "live"]) in (0, 1), "the connection check runs for live")

print("\nALL PASS - live environment tests" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
