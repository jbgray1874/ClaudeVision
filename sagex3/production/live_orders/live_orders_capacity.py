"""Live capacity for Metal and Joinery, and work pencilled in - on Live Orders (Rachael, 3 Dec; SCRUM-370).

Rachael, 3 Dec: "would it be possible to incorporate my capacity charts into the overview page? ... If we could get to
pull the hours through in real time from live orders, it will be accurate all week instead of just on a Monday ...
Also I would need to be able to amend the labour hours we have available to account for holidays, sickness, machine
breakdowns etc." and "people 'reserve' capacity on the plan for upcoming jobs". Her spreadsheets (Metal and Joinery
Capacity Graphs, 19 Oct) were sent the same day, with two rules:
  * "the only processes using the hours loaded into that actual week are paint/powder & assembly. The other processes
    are the hours are loaded in a week earlier as by the week the job is due all of those processes are/should be
    completed already"
  * "Bench, Weld & ManM/Dress are loaded to 85% capacity (contingency)."

This module holds the settings and the pencilled-in work; the Live Orders page does the sums from the board's own
hours (route run time x balance, plus set-up if nothing is made yet, per X3 work centre - build_live_orders.py), so the
charts follow every Regenerate. Per process and week:

  load        hours on open works orders for the process's work centres, in the week the works order is due for
              processes marked "due week" (paint / powder, assembly), the week before for the rest; overdue -> this week
  pencilled   hours on jobs pencilled in for that week (not in Sage X3 - nothing goes to Sage)
  capacity    standard hours x the % it's loaded to (85 for Bench, Weld, ManM & Dress) x the shop's week % (bank
              holiday, shutdown) + that week's adjustment (holidays, sickness, breakdowns: - hours; overtime: + hours)
  used        (load + pencilled) / capacity
  carry-over  hours not done by the end of the week, carried into the next: max(0, carry + load + pencilled - capacity)
              (the spreadsheets let unused hours carry forward as negative arrears; here they don't - an empty week
              doesn't make the next one bigger)

Standard and core hours start from the spreadsheets' current figures (numbers only - the people behind them stay in
Rachael's sheet). Every change is kept with who and when, and logged; nothing is written to Sage X3.

The store: <runs>/capacity.json, one for all environments (settings, not test data), every change also in
capacity_log.jsonl.
"""
import datetime as dt
import json
import os
import re
import uuid
from pathlib import Path

SHOPS = {"M": "Metal", "J": "Joinery", "A": "Acrylics"}

# id, shop, name, X3 work centres (via work_centres.csv: Access dept -> X3), standard hours a week (people + overtime,
# less the prototype allowance), core hours (full strength, for reference), % loaded to, hours in the due week.
# Work centres are a first mapping from the Access departments. 8 Dec (Rachael): guillotine MLAB003 and rolling MLAB005
# are ManM; the robot MMAC005 waits for Dave (the Robomac? then a work centre of its own, "Wire").
DEFAULTS = [
    ("m-laser", "M", "Laser", ["MMAC002"], 65, 75, 100, False),
    ("m-punch", "M", "Punch", ["MMAC004"], 70, 75, 100, False),
    ("m-fold", "M", "Fold", ["MMAC001"], 126, 135.5, 100, False),
    ("m-tube", "M", "Tube bend / Drill", ["MMAC007", "MLAB006"], 15, 37.5, 100, False),
    ("m-spot", "M", "Spot weld", ["MMAC006"], 112.5, 75, 100, False),
    ("m-weld", "M", "Weld", ["MLAB007"], 325.5, 338, 85, False),
    ("m-manm", "M", "ManM & Dress", ["MLAB004", "MLAB002", "MLAB003", "MLAB005"], 148, 127.9, 85, False),
    ("m-powder", "M", "Powder coat", ["MMAC003"], 75.5, 35, 100, True),
    ("m-assy", "M", "Assy", ["MLAB001"], 583, 583, 100, True),
    ("j-cnc", "J", "CNC", ["JMAC001"], 93.5, 111, 100, False),
    ("j-edge", "J", "Edge", ["JMAC002"], 37.5, 37.5, 100, False),
    ("j-saw", "J", "Saw", ["JMAC004"], 83.5, 83.5, 100, False),
    ("j-mcj", "J", "MC J", ["JMAC003"], 83.5, 83.5, 100, False),
    ("j-bench", "J", "Bench", ["JLAB001"], 402.1, 412, 85, False),
    ("j-spray", "J", "Spray", ["JLAB003"], 82.5, 75, 100, True),
    ("j-pack", "J", "Manual / Pack", ["JLAB002"], 55.5, 112.5, 100, True),
]
KEYS = ("id", "shop", "name", "wcs", "std", "core", "pct", "due")
ID_RE = re.compile(r"^[a-z]-[a-z0-9-]{1,24}$")
WC_RE = re.compile(r"^[A-Z0-9_-]{1,12}$")
WEEK_RE = re.compile(r"^\d{4}-\d\d-\d\d$")
TEXT_BAD = re.compile(r"[<>\x00-\x1f]")


def defaults():
    return {"v": 1, "processes": [dict(zip(KEYS, (i, s, n, list(w), std, core, pct, due)))
                                  for i, s, n, w, std, core, pct, due in DEFAULTS],
            "adjust": {}, "shopweek": {}, "reservations": []}


def load(path):
    p = Path(path)
    d = defaults()
    try:
        if p.exists():
            got = json.loads(p.read_text(encoding="utf-8"))
            for k in ("processes", "adjust", "shopweek", "reservations"):
                if isinstance(got.get(k), type(d[k])):
                    d[k] = got[k]
            # 9 Dec (Rachael's answer): guillotine and rolling count in ManM - added to settings already saved, unless
            # someone has put them in a process themselves
            placed = {w for q in d["processes"] for w in q.get("wcs", [])}
            manm = next((q for q in d["processes"] if q.get("id") == "m-manm"), None)
            for wc in ("MLAB003", "MLAB005"):
                if manm is not None and wc not in placed:
                    manm.setdefault("wcs", []).append(wc)
    except (OSError, ValueError):
        pass
    return d


def save(path, store):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(store, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _num(v, lo, hi, what):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{what} must be a number")
    if not (lo <= x <= hi):
        raise ValueError(f"{what} must be between {lo:g} and {hi:g}")
    return round(x, 2)


def _text(v, n, what):
    s = str(v or "").strip()
    if len(s) > n:
        raise ValueError(f"{what}: {n} characters at most")
    if TEXT_BAD.search(s):
        raise ValueError(f"{what}: no < > or control characters")
    return s


def _week(v):
    s = str(v or "").strip()[:10]
    if not WEEK_RE.match(s):
        raise ValueError("week must be a date, YYYY-MM-DD")
    d = dt.date.fromisoformat(s)
    return (d - dt.timedelta(days=d.weekday())).isoformat()     # always the Monday


def apply(store, body, by, at):
    """One change. Returns the log entry. Raises ValueError with a message for the person."""
    a = str(body.get("action") or "")
    stamp = {"by": by, "at": at}
    procs = {p["id"]: p for p in store["processes"]}
    if a == "process":                                  # change (or add) one process's settings
        pid = str(body.get("id") or "").strip()
        if not ID_RE.match(pid):
            raise ValueError("Not a process id")
        p = procs.get(pid)
        if p is None:
            shop = str(body.get("shop") or "")
            if shop not in SHOPS or not pid.startswith(shop.lower() + "-"):
                raise ValueError("A new process needs its shop (M, J or A) and an id starting m-, j- or a-")
            p = {"id": pid, "shop": shop, "name": "", "wcs": [], "std": 0, "core": 0, "pct": 100, "due": False}
            store["processes"].append(p)
        old = dict(p)
        if "name" in body:
            p["name"] = _text(body["name"], 40, "Name") or p["name"] or pid
        if "wcs" in body:
            wcs = [str(w).strip().upper() for w in (body["wcs"] if isinstance(body["wcs"], list)
                                                    else re.split(r"[,\s]+", str(body["wcs"]))) if str(w).strip()]
            bad = [w for w in wcs if not WC_RE.match(w)]
            if bad:
                raise ValueError("Not a work-centre code: " + ", ".join(bad))
            taken = {w: q["name"] for q in store["processes"] if q["id"] != pid for w in q.get("wcs", [])}
            twice = [f"{w} (in {taken[w]})" for w in wcs if w in taken]
            if twice:
                raise ValueError("A work centre can only count in one process: " + ", ".join(twice))
            p["wcs"] = sorted(set(wcs), key=wcs.index)
        if "std" in body:
            p["std"] = _num(body["std"], 0, 5000, "Standard hours")
        if "core" in body:
            p["core"] = _num(body["core"], 0, 5000, "Core hours")
        if "pct" in body:
            p["pct"] = _num(body["pct"], 1, 100, "Loaded to %")
        if "due" in body:
            p["due"] = bool(body["due"])
        p.update(stamp)
        return {"action": a, "id": pid, "old": {k: old.get(k) for k in KEYS}, "new": {k: p.get(k) for k in KEYS}}
    if a == "week":                                     # one process, one week: +/- hours with the reason
        pid = str(body.get("id") or "")
        if pid not in procs:
            raise ValueError("Not a process")
        wk = _week(body.get("week"))
        h = _num(body.get("hours") or 0, -5000, 5000, "Hours")
        note = _text(body.get("note"), 200, "Reason")
        k = f"{wk}|{pid}"
        old = store["adjust"].get(k)
        if not h and not note:
            store["adjust"].pop(k, None)
        else:
            store["adjust"][k] = {"h": h, "note": note, **stamp}
        return {"action": a, "key": k, "old": old, "new": store["adjust"].get(k)}
    if a == "shopweek":                                 # a whole shop, one week: % open (bank holiday, shutdown)
        shop = str(body.get("shop") or "")
        if shop not in SHOPS:
            raise ValueError("Not a shop")
        wk = _week(body.get("week"))
        pct = _num(body.get("pct") if body.get("pct") not in (None, "") else 100, 0, 200, "Open %")
        note = _text(body.get("note"), 200, "Reason")
        k = f"{wk}|{shop}"
        old = store["shopweek"].get(k)
        if pct == 100 and not note:
            store["shopweek"].pop(k, None)
        else:
            store["shopweek"][k] = {"pct": pct, "note": note, **stamp}
        return {"action": a, "key": k, "old": old, "new": store["shopweek"].get(k)}
    if a == "reserve":                                  # pencil a job in
        shop = str(body.get("shop") or "")
        if shop not in SHOPS:
            raise ValueError("Not a shop")
        wk = _week(body.get("week"))
        job = _text(body.get("job"), 80, "Job")
        if not job:
            raise ValueError("Say what the job is")
        hours = {}
        for pid, h in (body.get("hours") or {}).items():
            if pid not in procs or procs[pid]["shop"] != shop:
                raise ValueError(f"{pid} isn't a {SHOPS[shop]} process")
            x = _num(h or 0, 0, 5000, "Hours")
            if x:
                hours[pid] = x
        if not hours:
            raise ValueError("Give the hours for at least one process")
        r = {"id": uuid.uuid4().hex[:10], "shop": shop, "week": wk, "job": job,
             "customer": _text(body.get("customer"), 60, "Customer"), "note": _text(body.get("note"), 300, "Note"),
             "hours": hours, **stamp}
        store["reservations"].append(r)
        return {"action": a, "new": r}
    if a == "unreserve":                                # take one off (the order came in, or it isn't happening)
        rid = str(body.get("id") or "")
        old = next((r for r in store["reservations"] if r.get("id") == rid), None)
        if not old:
            raise ValueError("That pencilled-in job isn't there any more")
        store["reservations"] = [r for r in store["reservations"] if r.get("id") != rid]
        return {"action": a, "old": old}
    raise ValueError("action is one of process, week, shopweek, reserve, unreserve")
