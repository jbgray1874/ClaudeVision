"""Customer Services morning email (SCRUM-405, 10 Dec 2026): what needs doing today, from Sage X3 - weekdays at 8am.

Selina Kuddus' team: "it comes to you; nobody has to go and check". The same order book as the Customer Services
screen (x3_search.py cs()): late lines, lines due this week not yet delivered, what can go out now, delivered but not
invoiced, and order lines to put right. Read-only on Sage X3. Sent as SDI Intelligence (the Tracker email's sender).

    python cs_morning_email.py check                         who it goes to, which Sage X3, how it's sent
    python cs_morning_email.py preview --out cs.html         the email as a file, nothing sent
    python cs_morning_email.py send [--to someone@...]        send it (--to: one address, a test)
    options: --env uat|mig (default uat: We are SDI)  --pull (read Sage X3 first, so the email is up to the minute)

Recipients: C:\\ProgramData\\SDI\\cs_morning\\recipients.txt, one address per line (# for notes). Until the team is on
Sage X3 for real (go-live) it goes to James and Selina only, from SDI Mig (--env mig), with TEST in the subject.
Scheduled (server, as the Tracker email):
    schtasks --% /Create /TN "SDI Customer Services morning email" /TR "\\"C:\\ClaudeVision\\sdi-intelligence-backend\\.venv\\Scripts\\python.exe\\" C:\\SDI_X3\\repo\\sagex3\\production\\live_orders\\cs_morning_email.py send --pull --env mig" /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST 07:45 /RU SYSTEM /RL HIGHEST /F
"""
import argparse
import datetime as dt
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
HOME = Path(os.getenv("CS_MORNING_HOME", r"C:\ProgramData\SDI\cs_morning"))
PORTAL = os.getenv("CS_URL", "")                    # default: the Tracker email's address + /#csorders (PORTAL_BASE)
LIMIT = 25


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
    """11 Dec (James: "no one has been getting them"): every run leaves a line in C:\\ProgramData\\SDI\\cs_morning\\runs.log,
    so a scheduled run that sends nothing says why."""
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
    """Read Sage X3 now (the same pull Live Orders uses): order lines, stock, works orders and invoice lines.
    11 Dec: never stops the email - a pull that fails or takes over 20 minutes (e.g. while Acuity reload SDI Mig) is
    logged and the email goes out from the data already there, saying how old it is."""
    py = os.getenv("LIVE_ORDERS_PYTHON") or sys.executable
    api = REPO / "sagex3" / "integration" / "x3_api" / "x3_api.py"
    sets = ["so_lines", "stock", "wo_products", "sales_invoices", "sales_invoice_lines", "customers",
            "open_items"]                     # 14 Dec: the pro formas - customers' receipts not yet allocated
    try:
        r = subprocess.run([py, str(api), "pull", *sets, "--env", env], capture_output=True, text=True,
                           timeout=int(os.getenv("CS_PULL_TIMEOUT", "1200")))
    except subprocess.TimeoutExpired:
        log(f"pull ({env}): still running after the time limit - stopped; the email uses the data already there")
        return
    except OSError as e:
        log(f"pull ({env}): couldn't start ({e}); the email uses the data already there")
        return
    if r.returncode:
        log(f"pull ({env}): didn't finish ({r.returncode}) - the email uses the data already there. "
            + " | ".join((r.stderr or r.stdout or "").strip().splitlines()[-3:]))
    else:
        log(f"pull ({env}): done")


def data(env):
    import x3_search
    D = x3_search.Data(x3_search.exports_root(env))
    cs = x3_search.cs(D)
    cols = [c for c, _ in cs["cols"]]
    rows = [dict(zip(cols, r)) for r in cs["rows"]]
    # 11 Dec (SCRUM-398): Selina's lines brought over from Access, still to invoice by hand in Sage X3
    acc = x3_search.dni(D) if hasattr(x3_search, "dni") else None
    D.env = env
    pf = x3_search.pf(D) if hasattr(x3_search, "pf") else None    # 14 Dec: the pro forma tracker
    return rows, cs, D.days.get("so_lines", ""), acc, pf


def build(rows, cs, asat, env, today=None, acc=None, pf=None):
    T = _digest()
    portal = PORTAL or T.PORTAL_BASE + "/#csorders"
    today = today or dt.date.today()
    esc = T.esc
    late = sorted([r for r in rows if r["Due"] == "Late"], key=lambda r: r["Required"] or "")
    week = sorted([r for r in rows if r["Due"] == "This week"], key=lambda r: r["Required"] or "")
    ready = sorted([r for r in rows if r["Outstanding"] and r["Ready"] in ("Ready - in stock", "Part ready")],
                   key=lambda r: r["Required"] or "9999")
    dni = sorted([r for r in rows if r["Delivered not invoiced"]], key=lambda r: r["Required"] or "")
    chk = [r for r in rows if r["Checks"]]

    def money(rs, c):
        by = {}
        for r in rs:
            by[r["Currency"] or "GBP"] = by.get(r["Currency"] or "GBP", 0) + float(r[c] or 0)
        return " · ".join(f"{k} {v:,.0f}" for k, v in sorted(by.items(), key=lambda kv: -kv[1])) or "0"

    def d(s):
        return f"{s[8:10]}/{s[5:7]}" if s else ""

    def table(rs, cols, more_label):
        th = "".join(f'<th align="{"right" if n else "left"}" style="padding:6px 8px;font:700 11px {T.FONT};color:#475569;'
                     f'border-bottom:1px solid #E2E8F0;text-transform:uppercase;letter-spacing:.04em">{esc(h)}</th>'
                     for h, _, n in cols)
        body = ""
        for r in rs[:LIMIT]:
            body += "<tr>" + "".join(f'<td align="{"right" if n else "left"}" style="padding:6px 8px;font:400 13px {T.FONT};'
                                     f'color:#0F172A;border-bottom:1px solid #F1F5F9">{f(r)}</td>' for _, f, n in cols) + "</tr>"
        more = (f'<p style="margin:8px 0 0;font:400 12px {T.FONT};color:#64748B">… and {len(rs) - LIMIT} more {more_label} '
                f'on the Customer Services screen.</p>' if len(rs) > LIMIT else "")
        return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse">'
                f'<tr>{th}</tr>{body}</table>{more}') if rs else f'<p style="font:400 13px {T.FONT};color:#64748B">None today.</p>'

    who = lambda r: esc(r["Customer name"] or r["Customer"])
    so = lambda r: esc(r["SO"]) + (f' <span style="color:#94A3B8">({esc(r["Access SO"])})</span>' if r["Access SO"] else "")
    qty = lambda c: (lambda r: f'{float(r[c] or 0):,.0f}')
    base = [("Order", so, False), ("Customer", who, False), ("Customer PO", lambda r: esc(r["Customer PO"]), False),
            ("Part", lambda r: esc(r["Part"]), False)]
    tiles = (T.tile(f"{len(late):,}", "late lines", "required date passed", T.RED)
             + T.tile(f"{len(week):,}", "due this week", "not yet delivered", T.AMBER)
             + T.tile(f"{len(ready):,}", "can go now", "the stock is in", T.GREEN)
             + T.tile(money(dni, "DNI value") if cs.get("invoices") else "-", "to invoice",
                      f"{len(dni):,} lines delivered, not invoiced" if cs.get("invoices") else "invoice lines not pulled yet",
                      T.BLUE))
    dni_body = (table(dni, base + [("Delivered", qty("Delivered"), True), ("Invoiced", qty("Invoiced"), True),
                                   ("To invoice", qty("Delivered not invoiced"), True)], "lines to invoice")
                if cs.get("invoices") else
                f'<p style="font:400 13px {T.FONT};color:#64748B">Sage X3\'s invoice lines aren\'t in the data yet, so '
                f'nothing can be counted as invoiced.</p>')
    can = lambda r: esc(r["Ready"])
    # 11 Dec (SCRUM-398): only when the list from Access is on the server - nothing is shown until it is
    acc_section = ""
    if acc and acc.get("rows"):
        ac = [c for c, _ in acc["cols"]]
        arows = [dict(zip(ac, r)) for r in acc["rows"]]
        aopen = [r for r in arows if r["Status"] != "Invoiced"]
        done = len(arows) - len(aopen)
        lead = (f'<p style="margin:0 0 8px;font:400 13px {T.FONT};color:#334155">{len(aopen):,} of {len(arows):,} lines still '
                f'to invoice by hand in Sage X3 - Full entry invoice, Stock Transaction = No '
                f'({money(aopen, "Value still to invoice")}); {done:,} invoiced since '
                f'{esc(d(acc.get("as_at", "")))}. What\'s still to invoice is also what\'s left of Finance\'s '
                f'delivered-not-invoiced accrual.</p>')
        acc_section = T.section(
            "From Access - delivered, still to invoice in Sage X3",
            lead + table(aopen, [("Access SO", lambda r: esc(r["Access SO"]), False),
                                 ("Customer", lambda r: esc(r["Customer name"] or r["Customer"]), False),
                                 ("Customer PO", lambda r: esc(r["Customer PO"]), False),
                                 ("Part", lambda r: esc(r["Part"]), False),
                                 ("Status", lambda r: esc(r["Status"]), False),
                                 ("Still to invoice", qty("Still to invoice"), True),
                                 ("Value", lambda r: f'{esc(r["Currency"])} {float(r["Value still to invoice"] or 0):,.2f}', True)],
                         "lines to invoice from Access"))
    # 14 Dec: the pro forma tracker - what's waiting for money, and what can now be released
    pf_section = ""
    if pf and pf.get("rows"):
        pc = [c for c, _ in pf["cols"]]
        prows = [dict(zip(pc, r)) for r in pf["rows"]]
        release = [r for r in prows if r["Status"] == "Paid - release"]
        waiting = [r for r in prows if r["Status"] in ("Awaiting payment", "Part paid")]
        pcols = [("Order", lambda r: esc(r["Order"]) + (f' <span style="color:#94A3B8">({esc(r["Access SO"])})</span>'
                                                         if r["Access SO"] else ""), False),
                 ("Customer", lambda r: esc(r["Customer name"] or r["Customer"]), False),
                 ("Status", lambda r: esc(r["Status"]), False),
                 ("With VAT", lambda r: f'{esc(r["Currency"])} {float(r["With VAT"] or 0):,.2f}', True),
                 ("Still to pay", lambda r: f'{esc(r["Currency"])} {float(r["Still to pay"] or 0):,.2f}', True)]
        pf_section = (T.section("Pro formas paid - these orders can be released", table(release, pcols, "to release"))
                      + T.section("Pro formas waiting for payment",
                                  table(sorted(waiting, key=lambda r: r["Order date"] or ""), pcols, "waiting")))
    body = T.T(
        f'<tr><td style="background:#111827;border-bottom:4px solid #F5D947;padding:18px 28px">'
        f'<div style="font:800 12px {T.FONT};color:#F5D947;letter-spacing:.08em">WE.ARE.SDI · SAGE X3</div>'
        f'<div style="font:800 24px {T.FONT};color:#FFFFFF;margin-top:4px">Customer Services - {today:%A %d %B}</div>'
        f'<div style="font:400 13px {T.FONT};color:#CBD5E1;margin-top:4px">From {esc(E().NAMES.get(env, env))}, order lines '
        f'as at {esc(asat or "?")}. What needs doing today - nobody has to go and check.</div></td></tr>'
        f'<tr><td style="padding:16px 22px 0">{T.T("<tr>" + tiles + "</tr>")}</td></tr>'
        f'<tr><td style="padding:12px 28px 0">{T.button("Open Customer Services", portal, width=260)}</td></tr>'
        + T.section("Late - required date passed, oldest first",
                    table(late, base + [("Required", lambda r: d(r["Required"]), False),
                                        ("Outstanding", qty("Outstanding"), True), ("Can it go?", can, False)], "late lines"))
        + T.section("Due this week, not yet delivered",
                    table(week, base + [("Required", lambda r: d(r["Required"]), False),
                                        ("Outstanding", qty("Outstanding"), True), ("Can it go?", can, False)],
                          "lines due this week"))
        + T.section("Ready to ship - the stock is in",
                    table(ready, base + [("Required", lambda r: d(r["Required"]), False),
                                         ("Can go now", qty("Can go now"), True), ("Outstanding", qty("Outstanding"), True)],
                          "lines ready to ship"))
        + T.section("Delivered, not invoiced - the invoicing to do", dni_body)
        + acc_section
        + pf_section
        + T.section("Order checks - lines to put right",
                    table(chk, base + [("What's wrong", lambda r: esc(r["Checks"]), False)], "lines to check"))
        + T.section("Go straight to your screen", T.screens_block(), "Each link opens that screen in SDI Intelligence.")
        + f'<tr><td style="padding:18px 28px 22px;font:400 12px {T.FONT};color:#64748B">Read-only from Sage X3 by SDI '
          f'Intelligence. "Can it go?" shares free stock out in required-date order, so two lines never count the same '
          f'stock. Questions: James Gray.</td></tr>',
        width="100%", extra=";max-width:1100px;background:#FFFFFF;border:1px solid #E2E8F0")
    subject = (E().subject(env) + f"Customer Services: {len(late)} late, {len(week)} due this week, {len(ready)} ready to ship"
               + (f", {money(dni, 'DNI value')} to invoice" if dni else "") + f" · {today:%d %b}")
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
    ap.add_argument("--env", default="uat", choices=["uat", "mig", "live"],
                    help="from go-live an email to its real recipients is always from live (x3_envs.sending)")
    ap.add_argument("--pull", action="store_true")
    a = ap.parse_args(argv)
    try:
        return run(T, a)
    except SystemExit:
        raise
    except Exception as e:                  # 11 Dec: a failure is logged and, for the scheduled send, emailed to James
        import traceback
        log(f"{a.cmd} ({a.env}) FAILED: {type(e).__name__}: {e} | " + " / ".join(traceback.format_exc().strip().splitlines()[-4:]))
        if a.cmd == "send" and not a.to:
            try:
                to = [x for x in recipients() if x.lower().startswith("james.gray@")] or recipients()[:1]
                if to:
                    T.send_one(T.mail_conf(), to[0], "Customer Services morning email: not sent today",
                               f"<p>The Customer Services morning email couldn't be built this morning:</p><pre>{type(e).__name__}: {e}</pre>"
                               f"<p>The log on the server: C:\\ProgramData\\SDI\\cs_morning\\runs.log</p>")
            except Exception as e2:
                log(f"the failure note couldn't be sent either: {e2}")
        return 1


def run(T, a):
    if (T.BACKEND / "config.py").exists():
        T._portal(lambda mr: None)          # loads the portal's .env: where the Sage X3 data is (X3_EXPORT_DIR)
    asked = a.env                           # 23 Dec: from go-live the real email is from live, whatever the task names
    a.env = E().sending(asked) if a.cmd != "preview" and not a.to else asked
    if a.env not in E().NAMES:
        raise RuntimeError("live Sage X3 isn't set up on this server yet")
    if a.env != asked:
        log(f"{a.cmd}: from live Sage X3 (the command says {asked})")
    if a.pull:
        pull(a.env)
    rows, cs, asat, acc, pf = data(a.env)
    subject, body = build(rows, cs, asat, a.env, acc=acc, pf=pf)
    if a.cmd == "check":
        r = recipients()
        print(f"Sage X3: {E().NAMES[a.env]}, order lines as at {asat or '?'}; {len(rows):,} lines to deliver or invoice")
        print(f"Recipients ({len(r)}): " + (", ".join(r) or f"none yet - add them to {HOME / 'recipients.txt'}"))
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
