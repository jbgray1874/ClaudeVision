"""Tests for the Sage X3 pages as several processes (2 Jan 2027). No network. Run: python test_x3_pages_split.py"""
import ast
import datetime as dt
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
T = Path(tempfile.mkdtemp())
os.environ.update(X3_API_CONFIG=str(T / "x3_api.json"), X3_EXPORT_DIR=str(T / "X3_exports"), X3_LIVE="1", X3_LIVE_WORKER="0")
sys.path[:0] = [str(HERE), str(HERE.parent / "sagex3" / "integration" / "x3_api")]
import x3_api  # noqa: E402
import x3_live  # noqa: E402
import x3_pages_split as P  # noqa: E402

fails = []


def ok(c, what):
    print(("PASS  " if c else "FAIL  ") + what)
    if not c:
        fails.append(what)


print("== which addresses the readers may answer")
ok(P.can_read("GET", "/api/live-orders/latest") and P.can_read("HEAD", "/api/tracker/items"), "looking something up: yes")
ok(P.can_read("GET", "/api/live-orders/run/SDI_Live_Orders_x"), "one saved run: yes")
ok(not any(P.can_read(m, "/api/live-orders/notes") for m in ("POST", "PUT", "DELETE", "PATCH")), "any change: no")
ok(not P.can_read("GET", "/api/live-orders/latestx") and not P.can_read("GET", "/api/live-orders/status"), "only the exact address")
ok(P.can_read("GET", "/api/live-orders/search/data", {"what": "parts"}) and
   not P.can_read("GET", "/api/live-orders/search/data", {"what": "partso"}), "part done orders can read Access again: the main one only")
ok(all(r.startswith(P.PREFIXES) for r in P.READS), "every one is a Sage X3 page")
routes = {}
for f, pre in (("live_orders_routes.py", "/api/live-orders"), ("estimating_routes.py", "/api/estimate-x3"), ("tracker_routes.py", "/api/tracker")):
    src = (HERE / f).read_text(encoding="utf-8")
    for n in ast.walk(ast.parse(src)):
        for d in getattr(n, "decorator_list", []):
            if isinstance(d, ast.Call) and getattr(d.func, "attr", "") == "get" and d.args:
                routes[pre + d.args[0].value] = ast.get_source_segment(src, n)
for r in P.READS:
    hit = [u for u in routes if (u.startswith(r[:-1]) if r.endswith("*") else u == r)]
    bad = [u for u in hit if re.search(r"global |_lock\b|Thread\(|Popen|write_text|_save_|_save\(|\.start\(\)", routes[u])]
    ok(hit and not bad, f"{r}: exists, and changes nothing" + (f" (see {bad})" if bad else ""))

print("== a reader never reads from Sage X3, and says how current the copy is from the main process's heartbeat")
root = Path(x3_api.exports_root("mig"))
root.mkdir(parents=True)
ok(x3_live.start("mig") is False and not x3_live._workers, "no worker starts in a reader")
ok(x3_live.status("mig")["live"] is False, "no heartbeat: not live")
beat = lambda age: (root / x3_api.LIVE_BEAT).write_text(json.dumps(
    {"pid": 1, "interval": 30, "env": "mig", "at": (dt.datetime.now() - dt.timedelta(seconds=age)).isoformat(timespec="seconds")}))
beat(20)
s = x3_live.status("mig")
ok(s["live"] and s["interval"] == x3_live.INTERVAL and s["as_at"], "a fresh heartbeat: live, and its time shows")
beat(900)
ok(x3_live.status("mig")["live"] is False, "an old heartbeat: not live")
beat(20)
(root / x3_live.OFF_FILE).write_text("")
ok(x3_live.status("mig")["live"] is False, "switched off: not live")
(root / x3_live.OFF_FILE).unlink()
f = root / "a.json"
f.write_text("[1]")
ok(x3_live.cached_rows(f) is x3_live.cached_rows(f), "rows are kept in memory in a reader too")
os.environ["X3_LIVE_WORKER"] = "1"
ok(x3_live.worker_here(), "the main process (and the portal as it is today) still runs the worker")
print("\nALL PASS" if not fails else f"\n{len(fails)} FAILED")
sys.exit(bool(fails))
