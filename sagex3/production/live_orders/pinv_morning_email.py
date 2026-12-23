"""Supplier invoices morning email (14 Dec 2026, SCRUM-384): what's ready to go into Sage X3, what needs a look - weekdays.

James: "build invoice email" - Farhana Khan and Debbie Marshall get the day's list without opening the screen first. The same
list as SDI Purchase Stock Invoice Match (x3_invoice_match.get_list): invoices Claude has read, matched against Sage X3's
purchase orders and receipts. Read-only - nothing is created by the email; Create in Sage X3 stays on the screen.

    python pinv_morning_email.py check                        who it goes to, which Sage X3, today's subject
    python pinv_morning_email.py preview --out pinv.html      the email as a file, nothing sent
    python pinv_morning_email.py send [--to someone@...]       send it (--to: one address, a test)
    options: --env mig|uat (default mig until go-live: SDI Mig, TEST in the subject)
             --pull (read Sage X3's POs, receipts and invoices first, so the email is up to the minute)

Recipients: C:\\ProgramData\\SDI\\pinv_morning\\recipients.txt, one address per line (# for notes). Every run leaves a
line in runs.log beside it. Sent as SDI Intelligence (the Tracker email's sender). Scheduled on the server:
    schtasks --% /Create /TN "SDI Supplier invoices morning email" /TR "\\"C:\\ClaudeVision\\sdi-intelligence-backend\\.venv\\Scripts\\python.exe\\" C:\\SDI_X3\\repo\\sagex3\\production\\live_orders\\pinv_morning_email.py send --pull --env mig" /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST 07:50 /RU SYSTEM /RL HIGHEST /F
"""
import argparse
import datetime as dt
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
HOME = Path(os.getenv("PINV_MORNING_HOME", r"C:\ProgramData\SDI\pinv_morning"))
PORTAL = os.getenv("PINV_URL", "")                  # default: the Tracker email's address + /#pinvmatch (PORTAL_BASE)
LIMIT = 30


def _digest():
    """The Tracker email's module: its sender (SDI Intelligence, the portal's Graph route) and its email layout."""
    f = REPO / "sagex3" / "tracker" / "tracker_digest.py"
    spec = importlib.util.spec_from_file_location("tracker_digest", f)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def recipients():
    f = HOME / "recipients.txt"
    if not f.exists():
        return []
    out = []
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if "@" in line:
            out.append(line.split(",")[0].strip())
    return out


def log(msg):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line)
    try:
        HOME.mkdir(parents=True, exist_ok=True)
        with open(HOME / "runs.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def E():
    """The Sage X3 environments (x3_envs.py). Asked for only after the portal's .env is loaded: it says where they are."""
    folder = str(REPO / "sagex3" / "integration" / "x3_api")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import x3_envs
    return x3_envs


def pull(env):
    """Read Sage X3 now: the PO lines and suppliers, and the receipts and invoices the screen matches against. A pull that
    fails or runs long never stops the email - it goes out from the data already there, saying how old it is."""
    import x3_invoice_match as M
    py = os.getenv("LIVE_ORDERS_PYTHON") or sys.executable
    api = REPO / "sagex3" / "integration" / "x3_api" / "x3_api.py"
    sets = ["po_lines"] + list(M.PULL_SETS)
    try:
        r = subprocess.run([py, str(api), "pull", *sets, "--env", env], capture_output=True, text=True,
                           timeout=int(os.getenv("PINV_PULL_TIMEOUT", "1200")))
    except subprocess.TimeoutExpired:
        log(f"pull ({env}): still running after the time limit - stopped; the email uses the data already there")
        return
    except OSError as e:
        log(f"pull ({env}): couldn't start ({e}); the email uses the data already there")
        return
    log(f"pull ({env}): " + ("done" if not r.returncode else f"didn't finish ({r.returncode}) - the email uses the data "
                             "already there. " + " | ".join((r.stderr or r.stdout or "").strip().splitlines()[-3:])))


def data(env, now=None):
    """The screen's list, what was created in Sage X3 in the last day, the reader's state and the PDFs not read yet."""
    import x3_invoice_match as M
    now = now or dt.datetime.now()
    L = M.get_list(env)
    since = now - dt.timedelta(days=3 if now.weekday() == 0 else 1)          # on a Monday: since Friday morning
    created = []
    f = M.work_dir() / "created_log.jsonl"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                x = json.loads(line)
                if x.get("ok") and x.get("env") == env and dt.datetime.fromisoformat(x["at"]) >= since:
                    created.append(x)
            except (ValueError, KeyError):
                continue
    read_rels = {r.get("rel") for r in L["rows"] if r.get("rel")}
    try:
        _kind, cands = M._auto_candidates(M.AUTO_DAYS)
        waiting = [c for c in cands if c[1] not in read_rels]
    except OSError:
        waiting = []
    return L, created, M._auto_info(), waiting, since


def build(L, created, auto, waiting, env, since, today=None):
    T = _digest()
    # 14 Dec (James: "open the buttons from the email in a phone also outside of the network and vpn"): when the portal
    # is published outside (App Proxy, as the Tracker email uses), the button opens the screen there - on a phone
    # anywhere or a PC in the office alike, after the usual Microsoft sign-in, for the people in PINV_OUTSIDE_USERS
    outside = T.set_outside() if hasattr(T, "set_outside") else ""
    portal = PORTAL or (f"{outside}/api/live-orders/pinv/page#env={env}" if outside else T.PORTAL_BASE + "/#pinvmatch")
    today = today or dt.date.today()
    esc = T.esc
    rows = L["rows"]
    live = [r for r in rows if r["work"]["state"] != "done"]
    ready = [r for r in rows if r["status"] == "matched" and not r["test"] and not r["x3_id"]]
    test_ok = [r for r in rows if r["status"] == "matched" and r["test"] and not r["x3_id"]]
    in_access = [r for r in live if r["status"] == "access"]      # 23 Dec: goods received in Access before go-live
    check = [r for r in live if r["status"] == "check"]
    nopo = [r for r in live if r["status"] == "no_po"]
    notread = [r for r in live if r["status"] == "not_read"]

    def money(rs):
        by = {}
        for r in rs:
            try:
                by[r["currency"] or "GBP"] = by.get(r["currency"] or "GBP", 0) + float(str(r["gross"]).replace(",", "") or 0)
            except ValueError:
                continue
        return " · ".join(f"{k} {v:,.2f}" for k, v in sorted(by.items(), key=lambda kv: -kv[1])) or "-"

    def d(s):
        s = str(s or "")
        return f"{s[8:10]}/{s[5:7]}/{s[2:4]}" if len(s) >= 10 and s[4] == "-" else esc(s)

    def table(rs, cols, more_label):
        if not rs:
            return f'<p style="font:400 13px {T.FONT};color:#64748B">None.</p>'
        th = "".join(f'<th align="{"right" if n else "left"}" style="padding:6px 8px;font:700 11px {T.FONT};color:#475569;'
                     f'border-bottom:1px solid #E2E8F0;text-transform:uppercase;letter-spacing:.04em">{esc(h)}</th>'
                     for h, _, n in cols)
        body = ""
        for r in rs[:LIMIT]:
            body += "<tr>" + "".join(f'<td align="{"right" if n else "left"}" valign="top" style="padding:6px 8px;font:400 13px '
                                     f'{T.FONT};color:#0F172A;border-bottom:1px solid #F1F5F9">{fn(r)}</td>'
                                     for _, fn, n in cols) + "</tr>"
        more = (f'<p style="margin:8px 0 0;font:400 12px {T.FONT};color:#64748B">… and {len(rs) - LIMIT} more {more_label} '
                f'on the screen.</p>' if len(rs) > LIMIT else "")
        return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse">'
                f'<tr>{th}</tr>{body}</table>{more}')

    inv = lambda r: esc(r["invoice_number"] or r["name"])
    sup = lambda r: esc(r["supplier_name"]) + (f' <span style="color:#94A3B8">({esc(r["x3_supplier"])})</span>'
                                               if r["x3_supplier"] else "")
    po = lambda r: esc(", ".join(r["pos"] or r["po_numbers"] or []))
    gross = lambda r: f'{esc(r["currency"] or "GBP")} {esc(r["gross"])}'
    why = lambda r: esc("; ".join(r["reasons"][:2])) + (f' <span style="color:#94A3B8">+{len(r["reasons"]) - 2} more</span>'
                                                         if len(r["reasons"]) > 2 else "")
    work = lambda r: (esc({"query": "Query", "": "To do"}.get(r["work"]["state"], r["work"]["state"]))
                      + (f'<br><span style="color:#64748B">{esc(r["work"]["note"][:80])}</span>' if r["work"]["note"] else ""))
    base = [("Invoice", inv, False), ("Date", lambda r: d(r["invoice_date"]), False), ("Supplier", sup, False),
            ("PO", po, False), ("Gross", gross, True)]

    a = auto or {}
    if a.get("paused"):
        reader = "Automatic reading is <b>off</b> (switched off on the screen)."
    elif not a.get("state") or a.get("state") == "not set up":
        reader = "Automatic reading is <b>not running yet</b> (its scheduled task isn't on the server)."
    else:
        reader = (f'Automatic reading is <b>on</b>: last run {esc(str(a.get("last_run", "")).replace("T", " ")[:16])}, '
                  f'{a.get("today") or 0} read today.')
    wait_line = (f' {len(waiting):,} PDF{"s" if len(waiting) != 1 else ""} saved in the last 14 days '
                 f'{"haven&#39;t" if len(waiting) != 1 else "hasn&#39;t"} been read yet'
                 + (' - they will be within the hour.' if not a.get("paused") and a.get("state") not in (None, "", "not set up")
                    else ' - tick ' + ('them' if len(waiting) != 1 else 'it') + ' on the screen and press Read ticked.')) if waiting else " Every PDF saved in the last 14 days has been read."

    tiles = (T.tile(f"{len(ready):,}", "ready to create", money(ready) if ready else "matched to PO and receipt", T.GREEN)
             + T.tile(f"{len(check):,}", "to check", "price, quantity, VAT or duplicate", T.AMBER)
             + T.tile(f"{len(nopo):,}", "no PO found", "on the invoice or in Sage X3", T.RED)
             + T.tile(f"{len(created):,}", "created in Sage X3", "since " + since.strftime("%a %d %b"), T.BLUE))
    test_section = (T.section("Matched in test mode - checked against the PO line, not a receipt",
                              table(test_ok, base, "test-mode matches"),
                              "SDI Mig has no deliveries booked yet, so these can't be created in Sage X3 until Goods In books them.")
                    if test_ok else "")
    body = T.T(
        f'<tr><td style="background:#111827;border-bottom:4px solid #F5D947;padding:18px 28px">'
        f'<div style="font:800 12px {T.FONT};color:#F5D947;letter-spacing:.08em">WE.ARE.SDI · SAGE X3</div>'
        f'<div style="font:800 24px {T.FONT};color:#FFFFFF;margin-top:4px">Supplier invoices - {today:%A %d %B}</div>'
        f'<div style="font:400 13px {T.FONT};color:#CBD5E1;margin-top:4px">From {esc(E().NAMES.get(env, env))}: the invoices '
        f'read from PL Invoices, matched against Sage X3\'s purchase orders and receipts (Sage X3 data of '
        f'{esc(L["days"].get("po_receipt_lines") or L["days"].get("po_lines") or "?")}).</div></td></tr>'
        f'<tr><td style="padding:16px 22px 0">{T.T("<tr>" + tiles + "</tr>")}</td></tr>'
        f'<tr><td style="padding:12px 28px 0">{T.button("Open Purchase Invoice Match", portal, width=300)}</td></tr>'
        + T.section("Ready to create in Sage X3",
                    table(ready, base + [("Lines", lambda r: str(r["lines"]), True)], "ready to create"),
                    "Each matched its PO and the delivery booked in. On the screen: Tick all Matched, then Create ticked in "
                    "Sage X3 - they go in not posted, for Finance to post.")
        + test_section
        + (T.section("Goods received in Access before go-live - to enter by hand",
                     table(in_access, base + [("Work", work, False)], "to enter"),
                     "Each matched its Access order and delivery. Sage X3 has no delivery for them, so they can't be created "
                     "there: open the invoice on the screen to see what to enter, then mark it Done.") if in_access else "")
        + T.section("To check - something doesn't agree", table(check, base + [("Why", why, False), ("Work", work, False)],
                                                                 "to check"))
        + T.section("No PO found", table(nopo, base[:3] + [("Why", why, False), ("Work", work, False)], "with no PO"))
        + (T.section("Couldn't be read", table(notread, base[:3] + [("Why", why, False)], "unread"),
                     "Open it on the screen and press Read again, or key it by hand.") if notread else "")
        + T.section("Created in Sage X3 since " + since.strftime("%A %d %B"),
                    table(created, [("Invoice", lambda x: esc(x.get("invoice_number")), False),
                                    ("Supplier", lambda x: esc(x.get("supplier")), False),
                                    ("Sage X3 invoice", lambda x: esc(x.get("x3")), False),
                                    ("By", lambda x: esc(x.get("by")), False),
                                    ("When", lambda x: esc(str(x.get("at", "")).replace("T", " ")[:16]), False)],
                          "created"),
                    "Not posted - for Finance to check and post in Sage X3.")
        + T.section("Reading the PDFs", f'<p style="margin:0;font:400 13px {T.FONT};color:#334155">{reader}{wait_line}</p>')
        + T.section("Go straight to your screen", T.screens_block(), "Each link opens that screen in SDI Intelligence.")
        + f'<tr><td style="padding:18px 28px 22px;font:400 12px {T.FONT};color:#64748B">From SDI Intelligence, read-only: '
          f'nothing is created in Sage X3 by this email. Invoices marked Done on the screen aren\'t listed. Questions: '
          f'James Gray.</td></tr>',
        width="100%", extra=";max-width:1100px;background:#FFFFFF;border:1px solid #E2E8F0")
    subject = (E().subject(env)
               + f"Supplier invoices: {len(ready)} ready to create, {len(check)} to check, {len(nopo)} no PO"
               + (f", {len(in_access)} to enter by hand" if in_access else "")
               + (f" · {len(created)} created" if created else "") + f" · {today:%d %b}")
    return subject, body


def main(argv=None):
    T = _digest()
    # as the Tracker email: run again with the portal's own Python when this one hasn't its packages
    if (T.BACKEND / "morning_review.py").exists() and os.environ.get("DIGEST_IN_PORTAL_PYTHON") != "1":
        exe = T._portal_python()
        if exe:
            env = dict(os.environ, DIGEST_IN_PORTAL_PYTHON="1")
            return subprocess.call([str(exe), str(Path(__file__).resolve())] + list(sys.argv[1:] if argv is None else argv),
                                   env=env)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["check", "preview", "send"])
    ap.add_argument("--out")
    ap.add_argument("--to")
    ap.add_argument("--env", default="mig", choices=["uat", "mig", "live"],
                    help="from go-live an email to its real recipients is always from live (x3_envs.sending)")
    ap.add_argument("--pull", action="store_true")
    a = ap.parse_args(argv)
    try:
        return run(T, a)
    except SystemExit:
        raise
    except Exception as e:                  # a failure is logged and, for the scheduled send, emailed to James
        import traceback
        log(f"{a.cmd} ({a.env}) FAILED: {type(e).__name__}: {e} | " + " / ".join(traceback.format_exc().strip().splitlines()[-4:]))
        if a.cmd == "send" and not a.to:
            try:
                to = [x for x in recipients() if x.lower().startswith("james.gray@")] or recipients()[:1]
                if to:
                    T.send_one(T.mail_conf(), to[0], "Supplier invoices morning email: not sent today",
                               f"<p>The supplier invoices email couldn't be built this morning:</p><pre>{type(e).__name__}: {e}</pre>"
                               f"<p>The log on the server: {HOME / 'runs.log'}</p>")
            except Exception as e2:
                log(f"the failure note couldn't be sent either: {e2}")
        return 1


def run(T, a):
    if (T.BACKEND / "config.py").exists():
        T._portal(lambda mr: None)          # loads the portal's .env: where the Sage X3 data and the readings are
    asked = a.env                           # 23 Dec: from go-live the real email is from live, whatever the task names
    a.env = E().sending(asked) if a.cmd != "preview" and not a.to else asked
    if a.env not in E().NAMES:
        raise RuntimeError("live Sage X3 isn't set up on this server yet")
    if a.env != asked:
        log(f"{a.cmd}: from live Sage X3 (the command says {asked})")
    if a.pull:
        pull(a.env)
    L, created, auto, waiting, since = data(a.env)
    subject, body = build(L, created, auto, waiting, a.env, since)
    if a.cmd == "check":
        r = recipients()
        print(f"Sage X3: {E().NAMES[a.env]}; {len(L['rows']):,} invoices read; counts {L['counts']}")
        print(f"Recipients ({len(r)}): " + (", ".join(r) or f"none yet - add them to {HOME / 'recipients.txt'}"))
        out = T.set_outside() if hasattr(T, "set_outside") else ""
        print("Button: " + (f"{out}/api/live-orders/pinv/page - the outside address (phones anywhere, Microsoft sign-in, "
                            "people in PINV_OUTSIDE_USERS)" if out else f"{T.PORTAL_BASE}/#pinvmatch - the office address"))
        print(f"Subject today: {subject}")
        return 0
    if a.cmd == "preview":
        Path(a.out).write_text(body, encoding="utf-8")
        print(subject)
        print(a.out)
        return 0
    to = [a.to] if a.to else recipients()
    if not to:
        log(f"send ({a.env}): no recipients in {HOME / 'recipients.txt'} - nothing sent")
        return 1
    conf = T.mail_conf()
    sent = 0
    for x in to:
        try:
            T.send_one(conf, x, subject, body)
            sent += 1
            log(f"sent to {x}: {subject}")
        except SystemExit as e:             # one address failing doesn't stop the others
            log(f"NOT sent to {x}: {e}")
    return 0 if sent == len(to) else 1


if __name__ == "__main__":
    sys.exit(main())
