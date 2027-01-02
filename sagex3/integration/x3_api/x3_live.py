"""The real-time cache (8 Dec 2026) - the Sage X3 screens kept within about 30 seconds of Sage X3.

James: "we need to build a real time cache" ... "can it be enabled for all services requiring it?"

Until now the screens read a copy of Sage X3's data on the server, topped up every 5 minutes by a scheduled task
(x3_api.py sync); and every time one data set in the copy changed, a screen read the WHOLE copy again (16,000+
products, 30,000+ BOM lines ...). This module, loaded once inside the portal service, changes both:

  * one worker per environment (SDI Mig, We are SDI) runs the same top-up round every INTERVAL seconds (30 by default),
    in the service: it asks Sage X3 only for what changed since its last round, and swaps those records into the copy.
    While it runs it keeps a heartbeat in the environment's exports folder, and the 5-minute scheduled task stands
    aside (one writer at a time); if the service stops, the task carries on within minutes.
  * cached_rows(file): one in-memory copy of each data set, shared by every screen (SDI Sage X3 Search, Prototype
    Orders, Regional Revenue ...). Only a data set whose file changed is read again; the rest stay in memory.
  * status(env): when the copy was last brought up to date, whether the worker is running, and each data set's
    file time - what a screen polls to know its data changed, and to say "as at hh:mm:ss".

Read-only to Sage X3, like everything that reads it. The environments never mix: each has its own worker, folder and
copy (x3_api.wrong_env guards the folders).

OFF unless the service's settings say X3_LIVE=1 (8 Dec, James: "how much memory will that take? the server has little
memory.. maybe we deploy onto the new server and keep as is for now"). Off, nothing changes: no worker, nothing kept in
memory - each screen reads the files as before and the 5-minute scheduled task keeps the copy current. Measured on
Sage X3-shaped rows at We are SDI's sizes: about 4-5x the JSON file size in memory; ~100 MB per environment on top of
what SDI Sage X3 Search holds today (~150 MB once opened), up to ~265 MB per environment with every data set held, and
briefly up to ~180 MB more while a round rewrites the biggest data set (routes; the scheduled task does the same today,
in its own process). When on: a file named _live_off in an environment's
exports folder pauses its worker with no restart (the scheduled task takes over); X3_LIVE_OFF=1 overrides X3_LIVE.
"""
import datetime as dt
import hashlib
import json
import os
import threading
import time
import types
from pathlib import Path

import x3_api

INTERVAL = max(10, int(os.environ.get("X3_LIVE_SECONDS") or 30))
MAX_BACKOFF = 600                 # seconds: Sage X3 not answering -> wait longer each time, up to 10 minutes
OFF_FILE = "_live_off"

_lock = threading.Lock()
_rows = {}                        # file path -> (mtime, size, rows)
_workers = {}                     # env -> thread
_status = {}                      # env -> dict


def enabled():
    """The real-time cache runs only where the portal's settings say X3_LIVE=1 (and not X3_LIVE_OFF=1)."""
    return os.environ.get("X3_LIVE") == "1" and os.environ.get("X3_LIVE_OFF") != "1"


def worker_here():
    """2 Jan 2027, the new server: the pages run as several processes there. One keeps the copy current; the others
    (X3_LIVE_WORKER=0) keep rows in memory the same way and show how current it is from that one's heartbeat."""
    return os.environ.get("X3_LIVE_WORKER", "1") != "0"


def _heard(root):
    """When another process's worker last had an answer from Sage X3, while its heartbeat is fresh; else None."""
    try:
        beat = json.loads((Path(root) / x3_api.LIVE_BEAT).read_text(encoding="utf-8"))
        age = time.time() - dt.datetime.fromisoformat(beat["at"]).timestamp()
        return beat["at"] if age < max(3 * int(beat.get("interval") or 30), 120) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _read(f):
    try:
        data = json.loads(Path(f).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, list) else data.get("rows", [])


# ---------------------------------------------------------------- the shared copy of each data set
def cached_rows(f):
    """The rows of one data-set file, read again only when the file changes (time and size), and shared by every
    screen. Callers only read them (checked 8 Dec: Search, Prototype Orders, Regional Revenue build their own rows).
    A file being written just then keeps the last good copy. With the cache off: read from the file every time and
    nothing kept - exactly as before 8 Dec."""
    if not f:
        return []
    if not enabled():
        return _read(f) or []
    f = Path(f)
    try:
        st = f.stat()
    except OSError:
        return []
    key = str(f)
    hit = _rows.get(key)
    if hit and hit[0] == st.st_mtime and hit[1] == st.st_size:
        return hit[2]
    rows = _read(f)
    if rows is None:
        return hit[2] if hit else []
    with _lock:
        # an older day's copy of the same data set in the same exports folder is no longer the newest: let it go
        for k in [k for k in _rows if k != key and Path(k).name == f.name and Path(k).parent.parent == f.parent.parent]:
            _rows.pop(k, None)
        _rows[key] = (st.st_mtime, st.st_size, rows)
    return rows


# ---------------------------------------------------------------- the worker
def start(env):
    """Start the worker for one environment (once per service; a second call does nothing). Off unless X3_LIVE=1."""
    if env not in x3_api.ENVS or not enabled() or not worker_here():
        return False
    with _lock:
        t = _workers.get(env)
        if t and t.is_alive():
            return True
        t = threading.Thread(target=_run, args=(env,), name=f"x3-live-{env}", daemon=True)
        _workers[env] = t
        _status[env] = dict(started=_now(), rounds=0, interval=INTERVAL, last=None, line="", error="", next=None)
        t.start()
    return True


def start_all():
    return {e: start(e) for e in x3_api.ENVS}


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def _beat(root, env):
    """The heartbeat the scheduled task looks at: while it's fresh, the task stands aside."""
    try:
        f = Path(root) / x3_api.LIVE_BEAT
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps({"pid": os.getpid(), "at": _now(), "interval": INTERVAL, "env": env}),
                       encoding="utf-8")
        os.replace(tmp, f)
    except OSError:
        pass


def _run(env):
    st = _status[env]
    wait = INTERVAL
    while True:
        t0 = time.time()
        root = Path(x3_api.exports_root(env))
        if (root / OFF_FILE).exists():
            st.update(error="switched off (_live_off in the exports folder) - the scheduled task keeps it current",
                      next=None)
            time.sleep(INTERVAL)
            continue
        try:
            x3_api.sync(types.SimpleNamespace(env=env, names=None, worker=True, quiet=True))
            last = x3_api.LAST.get(env, {})
            st.update(rounds=st["rounds"] + 1, line=last.get("line", ""), error="")
            if last.get("answered", True):
                st["last"] = last.get("at") or _now()     # 'as at' moves only when Sage X3 answered
                _beat(root, env)           # only when Sage X3 answered: otherwise the scheduled task keeps going
                wait = INTERVAL
            else:
                wait = min(max(wait * 2, INTERVAL), MAX_BACKOFF)
                line = last.get("line", "")
                why = (line.split("FAILED before starting - ", 1)[1][:160] if "FAILED before starting - " in line
                       else "Sage X3 isn't answering")
                st["error"] = f"{why} - trying again in {wait} s"
        except (Exception, SystemExit) as e:   # noqa: BLE001 - x3_api says some failures with sys.exit; a worker that
            #                                    stopped would leave the screens behind without anyone knowing
            wait = min(max(wait * 2, INTERVAL), MAX_BACKOFF)
            st.update(error=f"{e.__class__.__name__}: {str(e)[:200]} - trying again in {wait} s")
        st["next"] = (dt.datetime.now() + dt.timedelta(seconds=max(1, wait - (time.time() - t0)))).isoformat(
            timespec="seconds")
        time.sleep(max(1.0, wait - (time.time() - t0)))


# ---------------------------------------------------------------- what a screen polls
def status(env, names=None):
    """{as_at, live, interval, error, files {data set: file time}} for one environment. 'as_at' is when the copy was
    last brought up to date with Sage X3 - by this worker, or else the scheduled task (sync_state.json)."""
    root = Path(x3_api.exports_root(env))
    st = dict(_status.get(env) or {})
    t = _workers.get(env)
    live = enabled() and bool(t and t.is_alive()) and not (root / OFF_FILE).exists()
    as_at = st.get("last")
    if enabled() and not worker_here():
        as_at = _heard(root)
        live = bool(as_at) and not (root / OFF_FILE).exists()
    if not as_at:
        try:
            state = json.loads((root / x3_api.SYNC_STATE).read_text(encoding="utf-8"))
            ats = [v.get("at") or v.get("full_at") for v in state.values() if isinstance(v, dict)]
            ats = [x for x in ats if x]
            if ats:   # the task stores UTC times: shown in the server's local time
                as_at = dt.datetime.fromisoformat(max(ats)).astimezone().replace(tzinfo=None).isoformat(timespec="seconds")
        except (OSError, ValueError, TypeError):
            pass
    files = {}
    for n in names or []:
        f = x3_api._newest(root, n, env)
        if f:
            try:
                files[n] = f.stat().st_mtime
            except OSError:
                pass
    return dict(env=env, live=live, interval=INTERVAL if live else 300, as_at=as_at, rounds=st.get("rounds", 0),
                error=st.get("error", ""), next=st.get("next"), files=files,
                version=hashlib.sha1(json.dumps(sorted(files.items())).encode()).hexdigest()[:12])
