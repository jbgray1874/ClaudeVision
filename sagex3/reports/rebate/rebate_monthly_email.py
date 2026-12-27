"""Morrisons commission - the monthly email (REP-22, SCRUM-275). Nick Garrish, 17 Dec 2026: "Can we start the new report
from 1st November and then automate it so an updated report is sent to the team each month, please?"

Each month, on the 2nd working day, it builds the Morrisons commission report for the month just ended - the Morrisons
year to date from 1 November (Morrisons' year runs November to October), with that month as the one to accrue - and
emails it to the people in C:\\ProgramData\\SDI\\rebate\\recipients.txt (Nick, Claire, Debbie), sent by SDI Intelligence
with the workbook and the report attached. Nick sense-checks it and gives Claire the month's figure.

Where the lines come from (read-only, nothing is changed anywhere):
  * a month up to December 2026: Access (SDILive), rebate_rolling.sql through the portal's own Access connection. Each
    run keeps a copy of the lines (rebate\\access\\access_lines_latest.tsv), because Access is retired on 4 January 2027;
  * January 2027 on: Sage X3 - sales invoice lines dated from go-live (4 Jan 2027) - read by rebate_from_x3.py from a
    fresh pull, plus the kept Access lines for November and December 2026. An invoice dated before go-live is Access's
    (Sage X3 holds the open ones too, migrated), so nothing counts twice.
A month sent before it ended (23 Dec 2026: Claire asked for December early, before the move to Sage X3) is looked at again
on its send day: it goes out a second time, marked Updated, only if a figure has changed.
On 1 to 4 January 2027 the weekday run also keeps Access's lines to the end of December, so nobody has to on go-live day.
The rules are build_rebate_report.py's: the parts on rebate_parts.csv, not orders placed by Morrisons itself
(rebate_excluded_customers.csv), 6%, months by the order line's due date.

    python rebate_monthly_email.py check                    what it would send, to whom, and whether Access / Sage X3 answer
    python rebate_monthly_email.py preview --out x.html     build it and write the email
    python rebate_monthly_email.py send --to me@...          build and send it to one address (a test)
    python rebate_monthly_email.py send --scheduled         the scheduled task: only on the 2nd working day, once a month
Options: --month YYYY-MM (the month to accrue; default the month before today), --env (Sage X3 environment, default
REBATE_X3_ENV, else We are SDI until go-live and live from then), --no-pull (use the newest pull on disk).
"""
import argparse
import csv
import datetime as dt
import html
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
HOME = Path(os.getenv("REBATE_HOME", r"C:\ProgramData\SDI\rebate"))
GO_LIVE = dt.date(2027, 1, 4)
# England and Wales bank holidays (gov.uk); rebate\bank_holidays.txt (one YYYY-MM-DD per line) adds more
BANK_HOLIDAYS = {dt.date(*d) for d in [(2026, 12, 25), (2026, 12, 28), (2027, 1, 1), (2027, 3, 26), (2027, 3, 29),
                                        (2027, 5, 3), (2027, 5, 31), (2027, 8, 30), (2027, 12, 27), (2027, 12, 28),
                                        (2028, 1, 3)]}
e = html.escape


def _digest():
    """The Tracker email's module: SDI Intelligence's sender (the portal's Graph route), as the morning emails use."""
    f = REPO / "sagex3" / "tracker" / "tracker_digest.py"
    spec = importlib.util.spec_from_file_location("tracker_digest", f)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def log(msg):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line)
    try:
        HOME.mkdir(parents=True, exist_ok=True)
        with open(HOME / "runs.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def recipients():
    f = HOME / "recipients.txt"
    if not f.exists():
        return []
    return [x.split("#", 1)[0].split(",")[0].strip() for x in f.read_text(encoding="utf-8").splitlines()
            if "@" in x.split("#", 1)[0]]


def holidays():
    extra = HOME / "bank_holidays.txt"
    out = set(BANK_HOLIDAYS)
    if extra.exists():
        for x in extra.read_text(encoding="utf-8").split():
            try:
                out.add(dt.date.fromisoformat(x.strip()))
            except ValueError:
                pass
    return out


def working_day(n, year, month):
    """The n-th working day (Mon-Fri, not a bank holiday) of a month."""
    d, k, hol = dt.date(year, month, 1), 0, holidays()
    while True:
        if d.weekday() < 5 and d not in hol:
            k += 1
            if k == n:
                return d
        d += dt.timedelta(days=1)


def x3_env():
    """We are SDI until go-live, live from then (integration/x3_api/x3_envs.py)."""
    folder = str(REPO / "sagex3" / "integration" / "x3_api")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import x3_envs
    return x3_envs.default("uat")


def month_before(d):
    return (d.year - 1, 12) if d.month == 1 else (d.year, d.month - 1)


def morrisons_start(end):
    """Morrisons' year starts on 1 November."""
    return (end[0], 11) if end[1] >= 11 else (end[0] - 1, 11)


def label(ym):
    return dt.date(ym[0], ym[1], 1).strftime("%B %Y")


# ---- the lines --------------------------------------------------------------------------------------------------
def access_lines(end):
    """rebate_rolling.sql for the 13 months to `end`, through the portal's read-only Access connection."""
    sys.path.insert(0, str(REPO / "sagex3" / "production" / "live_orders"))
    import drawings_from_access as D                      # the portal's Access connection, read-only
    sql = (HERE / "rebate_rolling.sql").read_text(encoding="utf-8")
    old = "DATEADD(MONTH, -1, DATEFROMPARTS(YEAR(GETDATE()), MONTH(GETDATE()), 1))"
    assert old in sql, "rebate_rolling.sql has changed - its end month can no longer be set"
    sql = sql.replace(old, f"'{end[0]:04d}-{end[1]:02d}-01'", 1)
    cn = D.connect()
    try:
        cur = cn.cursor()
        cur.execute(sql)
        while cur.description is None and cur.nextset():
            pass
        names = [d[0] for d in cur.description]
        rows = [dict(zip(names, ["" if v is None else str(v) for v in r])) for r in cur.fetchall()]
    finally:
        cn.close()
    return rows


def save(rows, path, cols=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = cols or (list(rows[0].keys()) if rows else ["customer_code", "customer_name", "part_code", "description",
                                                     "price_per", "quantity", "invoice_no", "invoice_date", "due_date",
                                                     "order_no", "order_date", "project_no", "customer_rebate_pct"])
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def load(path):
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def x3_folder(env, pull=True):
    sys.path.insert(0, str(REPO / "sagex3" / "integration" / "x3_api"))
    import x3_api as A
    if pull:
        r = subprocess.run([sys.executable, str(Path(A.__file__)), "pull", "sales_invoices", "sales_invoice_lines",
                            "so_lines", "customers", "--env", env], capture_output=True, text=True, timeout=3600)
        if r.returncode:
            raise RuntimeError(f"Sage X3 pull failed ({env}): {(r.stderr or r.stdout)[-600:]}")
    root = A.exports_root(env)
    days = sorted(p for p in root.iterdir() if p.is_dir() and (p / "sales_invoice_lines.json").exists()) if root.exists() else []
    if not days:
        raise RuntimeError(f"no Sage X3 pull with sales invoice lines in {root}")
    return days[-1]


def _kept():
    """The kept Access lines, the note of when they were taken, and whether they hold all of December 2026 (only a copy
    taken after the month ended does)."""
    keep = HOME / "access" / "access_lines_latest.tsv"
    stamp = HOME / "access" / "access_lines_latest.json"
    st = json.loads(stamp.read_text(encoding="utf-8")) if stamp.exists() else {}
    return keep, stamp, st, keep.exists() and st.get("end") == "2026-12" and st.get("taken", "") >= "2027-01-01"


def keep_access(end):
    """Read Access's lines to the end of a month and keep a copy (read-only: nothing in Access changes)."""
    keep, stamp, _, _ = _kept()
    rows = access_lines(end)
    save(rows, HOME / "access" / f"access_lines_{end[0]}-{end[1]:02d}.tsv")
    save(rows, keep)
    stamp.write_text(json.dumps({"taken": dt.datetime.now().isoformat(timespec="seconds"),
                                 "end": f"{end[0]}-{end[1]:02d}"}), encoding="utf-8")
    return rows


def gather(end, env, pull=True):
    """-> (lines, source text). Access for a month up to Dec 2026; Access's kept lines + Sage X3 from Jan 2027."""
    keep, stamp, st, complete = _kept()
    if end < (GO_LIVE.year, GO_LIVE.month):
        try:
            return keep_access(end), "Access SupplyChain"
        except Exception:                                    # 23 Dec: Access is switched off on 4 Jan, December goes on 5 Jan
            if end != (2026, 12) or not complete:
                raise
            log(f"Access can't be read any more - using its lines kept on {st['taken'][:16].replace('T', ' ')}")
            return load(keep), f"Access SupplyChain, as at {st['taken'][:10]}"
    # 17 Dec: the kept lines count only if taken after December 2026 ended (a copy from a check run mid-December would
    # miss the rest of the month); otherwise Access is read again, and if it can't be, the email stops and says so
    if not complete:
        try:
            keep_access((2026, 12))
        except Exception as ex:                            # noqa: BLE001
            raise RuntimeError("Access's lines to the end of December 2026 aren't kept on this server (" +
                               (f"the copy was taken {st.get('taken')}, before December ended" if st else "no copy")
                               + f") and Access can't be read ({type(ex).__name__}: {ex}) - November and December "
                               "2026 would be missing or short") from ex
    acc = [r for r in load(keep) if (r.get("invoice_date") or "")[:10] < GO_LIVE.isoformat()]
    import rebate_from_x3 as X
    folder = x3_folder(env, pull)
    x3, _ = X.build(folder, since=GO_LIVE.isoformat())
    return acc + x3, f"Access SupplyChain to 3 Jan 2027 + Sage X3 ({folder.name})"


# ---- the report and the email -------------------------------------------------------------------------------------
def make(end, env, pull=True):
    import build_rebate_report as B
    rows, source = gather(end, env, pull)
    run = HOME / "runs" / f"{end[0]}-{end[1]:02d}_{dt.datetime.now():%Y%m%d-%H%M%S}"
    save(rows, run / "lines.tsv")
    res = B.build(run / "lines.tsv", run, end=end, start=morrisons_start(end), source=source)
    res["start"] = morrisons_start(end)
    return res, rows, source


def figures(res):
    """What a second look compares: the month's sales and commission, and the year to date."""
    _, sales, reb = res["latest"]
    return [round(float(x), 2) for x in (sales, reb, res["grand"], res["rebate"])]


def months_of(meta, res):
    """The report's months in order, as (year, month): the Morrisons year from November."""
    return __import__("build_rebate_report").months_from(res["start"])


def email(res, end, source, note="", updated=False):
    B = __import__("build_rebate_report")
    meta = res["meta"]
    lab, sales, reb = res["latest"]
    i = meta["latest"]
    gbp = lambda x: f"£{x:,.2f}"
    month_rows = []
    lines = [r for r in B.read_lines(Path(res["xlsx"]).parent / "lines.tsv")]
    pset, moved = {B.part_key(p) for p in meta["parts"]}, B.read_months()
    for r in lines:
        if B.part_key(r["part_code"]) not in pset or r["customer_code"].strip().upper() in meta["excluded"]:
            continue
        d = B.day(r.get("due_date")) or B.day(r.get("invoice_date"))
        if d and moved.get((B.part_key(r["part_code"]), d), (d.year, d.month)) == end:
            q, p = float(r.get("quantity") or 0), float(r.get("price_per") or 0)
            month_rows.append((r.get("customer_name") or r["customer_code"], r["part_code"], r.get("invoice_no", ""),
                               r.get("due_date", "")[:10], q * p))
    tbl = "".join(f"<tr><td>{e(c)}</td><td>{e(pt)}</td><td>{e(inv)}</td><td>{e(due)}</td>"
                  f"<td style='text-align:right'>{gbp(v)}</td></tr>" for c, pt, inv, due, v in sorted(month_rows))
    tbl = (f"<table style='border-collapse:collapse;width:100%;font-size:13px' cellpadding='6'>"
           f"<tr style='background:#282928;color:#fff'><th align='left'>Customer</th><th align='left'>Part</th>"
           f"<th align='left'>Invoice</th><th align='left'>Due</th><th align='right'>Value</th></tr>{tbl}</table>"
           if month_rows else f"<p>Nothing on the list falls in {e(lab)}.</p>")
    by_month = [(m, s, x) for m, s, x in zip([label(w) for w in months_of(meta, res)], res["month_tot"], res["month_reb"]) if s]
    earlier = [f"{m} {gbp(x)} (sales {gbp(s)})" for m, s, x in by_month if m != lab]
    earlier = f"<p style='font-size:13px'>Earlier months this year: {e('; '.join(earlier))}.</p>" if earlier else ""
    un = meta.get("unlisted") or []
    check = ("<p style='background:#FFF8D6;border-left:4px solid #F5D947;padding:8px 12px;font-size:13px'><b>Not counted - "
             f"should {'these' if len(un) > 1 else 'this'} be on the list?</b><br>" + "<br>".join(
                 f"{e(r.get('customer_name') or r['customer_code'])}: {e(r['part_code'])}, invoice {e(r.get('invoice_no', ''))}, "
                 f"{gbp(float(r.get('quantity') or 0) * float(r.get('price_per') or 0))}" for r in un) + "</p>") if un else ""
    ytd_s, ytd_r = res["grand"], res["rebate"]
    left = len(meta.get("left_out") or [])
    subject = ("Updated - " if updated else "") + f"Morrisons commission: {lab} to accrue {gbp(reb)} (sales {gbp(sales)}) · year to date {gbp(ytd_r)}"
    tile = lambda t, v, s: (f"<td style='background:#FBFBF8;border:1px solid #E6E7E4;padding:12px;width:50%'>"
                            f"<div style='color:#6B6F6C;font-size:12px;text-transform:uppercase'>{t}</div>"
                            f"<div style='font-size:24px;font-weight:700;color:#282928'>{v}</div>"
                            f"<div style='color:#6B6F6C;font-size:12px'>{s}</div></td>")
    body = f"""<div style="font-family:Segoe UI,Calibri,Arial,sans-serif;max-width:720px;color:#282928">
<div style="background:#282928;padding:16px 20px;border-bottom:4px solid #F5D947">
<div style="color:#F5D947;font-weight:700">we.are.sdi</div>
<div style="color:#fff;font-size:20px;font-weight:700">Morrisons commission · {e(lab)}</div>
<div style="color:#ccc;font-size:12px">{e(meta['period'])} · {meta['rate'] * 100:.0f}% · months by due date</div></div>
<table style="width:100%;border-collapse:separate;border-spacing:8px;margin-top:8px"><tr>
{tile(f'{e(lab)} – to accrue', gbp(reb), f'sales {gbp(sales)}')}
{tile('Morrisons year to date', gbp(ytd_r), f'sales {gbp(ytd_s)} since 1 November')}
</tr></table>{f"<p style='background:#FFF8D6;border-left:4px solid #F5D947;padding:8px 12px;font-size:13px'>{e(note)}</p>" if note else ""}
<h3 style="margin:16px 0 6px">Lines counted in {e(lab)}</h3>{tbl}{earlier}{check}
<p style="font-size:13px">Nick: please sense-check and pass {e(lab)}'s figure to Claire for the accrual.</p>
<p style="font-size:12px;color:#6B6F6C">The workbook (every line, by month, by customer, by part) and the report are
attached. Counted: the parts on the rebate list, at {meta['rate'] * 100:.0f}% of the invoiced value, in the month the order
line was due. Not counted: orders placed by Morrisons itself ({left} line{'s' if left != 1 else ''} this year, on the
workbook's 'Not counted' sheet). Source: {e(source)}, read-only. Built {e(meta['stamp'])} by SDI Intelligence.</p></div>"""
    return subject, body


def main(argv=None):
    T = _digest()
    if (T.BACKEND / "morning_review.py").exists() and os.environ.get("DIGEST_IN_PORTAL_PYTHON") != "1":
        exe = T._portal_python()                            # the portal's own Python, with its packages
        if exe:
            env = dict(os.environ, DIGEST_IN_PORTAL_PYTHON="1")
            return subprocess.call([str(exe), str(Path(__file__).resolve())] + list(sys.argv[1:] if argv is None else argv),
                                   env=env)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["check", "preview", "send"])
    ap.add_argument("--out")
    ap.add_argument("--to")
    ap.add_argument("--month", help="the month to accrue, YYYY-MM (default: the month before today)")
    ap.add_argument("--env", help="Sage X3 environment for months from Jan 2027 (default: REBATE_X3_ENV, else live from go-live)")
    ap.add_argument("--no-pull", action="store_true")
    ap.add_argument("--scheduled", action="store_true", help="send only on the 2nd working day, once a month")
    a = ap.parse_args(argv)
    if (T.BACKEND / "config.py").exists():
        T._portal(lambda mr: None)                        # loads the portal's .env (Access connection, Sage X3 settings)
    a.env = a.env or os.getenv("REBATE_X3_ENV") or x3_env()
    today = dt.date.today()
    end = tuple(int(x) for x in a.month.split("-")) if a.month else month_before(today)
    try:
        return run(T, a, end, today)
    except SystemExit:
        raise
    except Exception as ex:                               # logged and, for the scheduled send, emailed to James
        import traceback
        log(f"{a.cmd} {end[0]}-{end[1]:02d} FAILED: {type(ex).__name__}: {ex} | "
            + " / ".join(traceback.format_exc().strip().splitlines()[-4:]))
        if a.cmd == "send" and not a.to:
            try:
                to = [x for x in recipients() if x.lower().startswith("james.gray@")] or recipients()[:1]
                if to:
                    T.send_one(T.mail_conf(), to[0], "Morrisons commission email: not sent",
                               f"<p>The Morrisons commission email for {e(label(end))} couldn't be built:</p>"
                               f"<pre>{e(type(ex).__name__)}: {e(str(ex))}</pre><p>Log: {HOME / 'runs.log'}</p>")
            except Exception as ex2:                      # noqa: BLE001
                log(f"the failure note couldn't be sent either: {ex2}")
        return 1


def run(T, a, end, today):
    sent_file = HOME / "sent.json"
    sent = json.loads(sent_file.read_text(encoding="utf-8")) if sent_file.exists() else {}
    key = f"{end[0]}-{end[1]:02d}"
    day2 = working_day(2, today.year, today.month)
    fig_file = HOME / "sent_figures.json"
    figs = json.loads(fig_file.read_text(encoding="utf-8")) if fig_file.exists() else {}
    last = dt.date(end[0] + end[1] // 12, end[1] % 12 + 1, 1) - dt.timedelta(days=1)          # the month's last day
    early = key in sent and sent[key][:10] <= last.isoformat()
    if a.cmd == "send" and a.scheduled and today >= dt.date(2027, 1, 1) and (today <= GO_LIVE or not _kept()[3]):
        try:                                              # 23 Dec: Access's December, kept while Access is still there
            log(f"kept Access's lines to the end of December 2026: {len(keep_access((2026, 12)))} lines")
        except Exception as ex:                           # noqa: BLE001
            if today <= GO_LIVE and not _kept()[3]:
                raise RuntimeError(f"Access's December lines couldn't be kept, and Access is being switched off: {ex}") from ex
            log(f"Access's December lines couldn't be read: {type(ex).__name__}: {ex}")
    if a.cmd == "send" and a.scheduled:
        if today != day2:                                 # not the day: one line in the log, so each run shows
            nxt = day2 if today < day2 else working_day(2, *(((today.year + 1, 1) if today.month == 12
                                                             else (today.year, today.month + 1))))
            log(f"scheduled: not the send day - next send {nxt:%a %d %b %Y} ({label(month_before(nxt))})")
            return 0
        if key in sent and not early:
            log(f"{key}: already sent on {sent[key]} - not sent again")
            return 0
    if a.cmd == "check":
        r = recipients()
        print(f"Month to accrue: {label(end)}; Morrisons year from {label(morrisons_start(end))}")
        print(f"Source: {'Access (SDILive)' if end < (GO_LIVE.year, GO_LIVE.month) else 'kept Access lines + Sage X3 (' + a.env + ')'}")
        print(f"This month's send day (2nd working day): {day2:%a %d %b %Y}" + (" - today" if day2 == today else ""))
        print(f"Recipients ({len(r)}): " + (", ".join(r) or f"none yet - add them to {HOME / 'recipients.txt'}"))
        print(f"Already sent: {', '.join(f'{k} on {v}' for k, v in sorted(sent.items())) or 'nothing yet'}")
        res, rows, source = make(end, a.env, pull=not a.no_pull)
        lab, s, rb = res["latest"]
        print(f"Built: {res['name']} from {len(rows):,} lines ({source}); {lab}: sales £{s:,.2f}, rebate £{rb:,.2f}; "
              f"year to date £{res['grand']:,.2f}, rebate £{res['rebate']:,.2f}")
        print(f"Files: {res['xlsx']}")
        return 0
    if a.cmd == "send" and not a.to and end >= (GO_LIVE.year, GO_LIVE.month) and a.env != "live":
        raise RuntimeError(f"{label(end)} comes from live Sage X3, and live isn't set up here - test invoices are never sent as the figure")
    res, rows, source = make(end, a.env, pull=not a.no_pull)
    note, updated = "", False
    if a.cmd == "send" and a.scheduled and early:         # sent before the month ended: once more, only if it changed
        if figs.get(key) == figures(res):
            log(f"{key}: sent early on {sent[key]}; looked at again, no figure has changed - not sent again")
            sent[key] = f"{dt.datetime.now():%Y-%m-%d %H:%M}"
            sent_file.write_text(json.dumps(sent, indent=1), encoding="utf-8")
            return 0
        updated, was = True, figs.get(key)
        note = (f"This replaces the report sent on {dt.date.fromisoformat(sent[key][:10]):%d %B}, before {label(end)} had ended"
                + (f". It said £{was[1]:,.2f} to accrue, and £{was[3]:,.2f} for the year to date." if was else "."))
    elif today <= last:
        note = (f"Taken early, on {today:%d %B %Y}, before {label(end)} has ended. It is looked at again on "
                f"{working_day(2, last.year + last.month // 12, last.month % 12 + 1):%d %B}: you'll get an updated report "
                "only if a figure has changed.")
    subject, body = email(res, end, source, note, updated)
    if a.cmd == "preview":
        Path(a.out).write_text(body, encoding="utf-8")
        print(subject)
        print(a.out)
        return 0
    to = [a.to] if a.to else recipients()
    if not to:
        log(f"send {key}: no recipients in {HOME / 'recipients.txt'} - nothing sent")
        return 1
    att = [(res["xlsx"].name, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", res["xlsx"].read_bytes()),
           (res["html"].name, "text/html", res["html"].read_bytes())]
    conf, ok = T.mail_conf(), 0
    for x in to:
        try:
            why = T.send_one(conf, x, subject, body, att)
            ok += 1
            log(f"sent to {x}: {subject}" + (f" ({why})" if why else ""))
        except SystemExit as ex:
            log(f"NOT sent to {x}: {ex}")
    if ok and not a.to:
        sent[key] = f"{dt.datetime.now():%Y-%m-%d %H:%M}"
        sent_file.write_text(json.dumps(sent, indent=1), encoding="utf-8")
        figs[key] = figures(res)
        fig_file.write_text(json.dumps(figs, indent=1), encoding="utf-8")
    return 0 if ok == len(to) else 1


if __name__ == "__main__":
    sys.exit(main())
