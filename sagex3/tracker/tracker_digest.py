"""The Tracker's email (9am and 5pm, weekdays): where the Sage X3 programme stands, what moved since the last email, charts by workstream, area
and age, and buttons back to the Tracker (10 Dec 2026).

James (10 Dec): "a daily job to send out an e-mail just to me for now, but for us to be able to add people as we go ...
very professional ... with links / buttons back to the tracker site page"; "we can do so much more with the abundance
and quality of data we have. graphs and groups by area"; "use SDIIntelligence" (sdi-intelligence@wearesdi.com, the
sender of the HR morning summary).

    python tracker_digest.py preview --out <file.html>       build today's email as a file; nothing is sent or saved
    python tracker_digest.py send                             send it to everyone in recipients.txt, then remember today
    python tracker_digest.py send --to name@wearesdi.com      one address only (a test); today isn't remembered
    python tracker_digest.py check                            say what's set up (recipients, mail settings); sends nothing

24 Dec (James): the email covers all AI and software work, as a management overview - Sage X3, the new server, estimating,
creative design, technical design and the SDI apps. The Tracker page stays Sage X3 only, so the other streams' tickets
come from their own list (software_items.json, build_software.py). Without that list, and in any copy that goes outside
SDI, the email is the Sage X3 one it was.

What it reads - the same list the Tracker page shows:
  TRACKER_ITEMS   the item list (default C:\\SDI_X3\\repo\\sagex3\\tracker\\tracker_items.json)
  SOFTWARE_ITEMS  the other streams' tickets (default: software_items.json beside the item list)
  TRACKER_RUNS    what people typed on the page (edits.json, changes.jsonl; default: the newest edits.json under
                  any account's ~\\SDI_X3_runs\\tracker - so it runs as SYSTEM too)
  DIGEST_HOME     this email's own folder (default C:\\ProgramData\\SDI\\tracker_digest):
                    recipients.txt  one address per line - add a line to add a person (see below)
                    state.json      each item's status at the last send, so the next email can say what moved
                    history.json    one line of counts per day sent - the trend chart
                    sent.log        one line per email sent
                    mail.json       optional: other mail settings (below)
recipients.txt, one per line, '#' for a comment. Tags after a comma:
    name@wearesdi.com, finance        finance: also sees the finance-only items
    name@acuity24.com, external       external: no SDI-only or finance-only items (Acuity's view)
Each person gets their own email (nobody sees the other addresses).

How it sends: exactly as SDI Intelligence's HR morning summary and the morning review do - SDI Intelligence's own
sender, morning_review.send_via_graph in the portal (SDI_BACKEND_DIR, default C:\\ClaudeVision\\sdi-intelligence-backend):
the portal's config loads its own .env, and Microsoft Graph sends app-only from the SDI_REVIEW_FROM mailbox
(sdi-intelligence@wearesdi.com when that isn't set). Office 365 refuses the server's SMTP login (530 5.7.57 - the
portal's 4 Nov finding, and this email's first test on 10 Dec), so SMTP is used only where the portal isn't on the
machine: SMTP_HOST / SMTP_USER / SMTP_PASSWORD from the environment or a .env (DIGEST_ENV_FILE first). Nothing secret
is read or printed by this file. mail.json, if present, overrides both ({"method": "smtp", ...} or {"method": "graph",
"tenant", "client_id", "client_secret_env", "sender"}).

Read-only on the Tracker, Jira and Sage X3: it reads files and sends an email.
"""
import argparse
import base64
import datetime as dt
import html
import json
import os
import re
import smtplib
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from email.message import EmailMessage
from pathlib import Path

ITEMS = Path(os.getenv("TRACKER_ITEMS", r"C:\SDI_X3\repo\sagex3\tracker\tracker_items.json"))
SOFTWARE = Path(os.getenv("SOFTWARE_ITEMS") or ITEMS.parent / "software_items.json")


def _runs_default():
    """Where the portal keeps the Tracker page's edits (edits.json): under the home folder of the account the portal
    runs as. This email may run as another account (SYSTEM, like the HR summary's task - no password needed), so the
    newest edits.json among the places it can be wins; with none yet, this account's own folder."""
    places = [Path.home() / "SDI_X3_runs" / "tracker",
              Path(r"C:\Windows\System32\config\systemprofile\SDI_X3_runs\tracker")]
    users = Path(r"C:\Users")
    if users.exists():
        places += sorted(users.glob("*/SDI_X3_runs/tracker"))
    have = [d for d in places if (d / "edits.json").exists()]
    return max(have, key=lambda d: (d / "edits.json").stat().st_mtime) if have else places[0]


RUNS = Path(os.getenv("TRACKER_RUNS") or _runs_default())
HOME = Path(os.getenv("DIGEST_HOME", r"C:\ProgramData\SDI\tracker_digest"))
# 11 Dec (SCRUM-410): the one address every link to users starts from. 14 Dec (James: "the e-mail still points to the old
# http:// can we change to point to https://"): the secure address - every domain PC trusts it by Group Policy since 11 Dec.
# SDI_PORTAL_URL overrides it (http://10.0.0.5:8071 puts the old address back).
PORTAL_BASE = os.getenv("SDI_PORTAL_URL", "https://sdi-app01.sdi.local:8443").rstrip("/")
OLD_BASE = "http://10.0.0.5:8071"
PORTAL = os.getenv("TRACKER_URL", PORTAL_BASE + "/#tracker")
# 14 Dec (James: "a voice button that talks out the last 2 days"; "Jira link should still be on there. i can set up jira
# accounts"): an item's number opens it in Jira, its title opens it in the Tracker (in the portal, which everyone can
# read). LISTEN opens the Tracker's voice briefing; the email also carries the briefing as a sound file (below).
LISTEN = PORTAL_BASE + "/#tracker/listen"


# 14 Dec (James: "able to view the tracker from phone if you click on the SDI Intelligence Tracker link from within
# outlook on your phone and it resolves permissions, and also can play the .wav file"): when the portal is published
# outside (SDI_PUBLIC_HOSTS in its .env - the App Proxy address, as the SDI Apps screen uses), every Tracker link in the
# email goes there: it works on a phone anywhere and in the office alike, after the usual Microsoft sign-in. The
# Tracker page opens on its own (no portal menu needed), and the briefing gets a play link as well as the attachment.
# SDI_TRACKER_PUBLIC_URL sets the address outright; nothing published: the links stay on the office address.
OUTSIDE = ""


def set_outside():
    """Point the Tracker links at the portal's outside address, when it has one (read from the portal's .env)."""
    global OUTSIDE, PORTAL, LISTEN
    u = os.getenv("SDI_TRACKER_PUBLIC_URL", "").strip()
    if not u and not os.getenv("SDI_PUBLIC_HOSTS", "").strip() and (BACKEND / "config.py").exists():
        try:
            _portal(lambda mr: None)                     # loads the portal's .env, as sending does
        except Exception:                                # noqa: BLE001 - no portal here: the office address it is
            pass
    if not u:
        hosts = [h.strip() for h in os.getenv("SDI_PUBLIC_HOSTS", "").split(",") if h.strip()]
        u = f"https://{hosts[0]}" if hosts else ""
    OUTSIDE = u.rstrip("/")
    if OUTSIDE:
        PORTAL = OUTSIDE + "/api/tracker/page"
        LISTEN = OUTSIDE + "/api/tracker/page?open=listen"
    return OUTSIDE


def audio_link(view="internal"):
    return f"{OUTSIDE}/api/tracker/briefing?v={urllib.parse.quote(view or 'internal')}" if OUTSIDE else ""


def item_link(i):
    if i.get("stream"):                              # not on the Tracker page (Sage X3 only): its ticket in Jira
        return JIRA_URL + str(i["id"])
    if OUTSIDE:
        return f"{OUTSIDE}/api/tracker/page?open={urllib.parse.quote(str(i['id']))}"
    return f"{PORTAL_BASE}/#tracker/{urllib.parse.quote(str(i['id']))}"
# 11 Dec (James): "I like the links to all the other services" - every screen, linked, in the emails users get
SCREENS = [
    ("Live Orders", "liveorders", "The production board: works orders, materials, capacity"),
    ("Prototype Orders", "protoorders", "Every prototype job, by project"),
    ("SDI Sage X3 Search", "x3search", "Parts, BOMs, routes, orders and invoices"),
    ("Customer Services", "csorders", "Outstanding orders, ready to ship, order checks"),
    ("Estimate \u2192 Sage X3", "estx3", "Estimates into parts, BOMs and routes"),
    ("Commercial Invoices", "comminv", "Export paperwork from Sage X3"),
    ("Daily Sales", "dailysales", "The daily sales and invoice report"),
    ("Regional Revenue", "regrevenue", "Revenue by where the product comes from"),
    ("Purchase Invoice Match", "pinvmatch", "Supplier invoices against what was received"),
    ("Reconciliation", "recon", "Access against Sage X3, every difference named"),
    ("Tracker", "tracker", "Every Sage X3 item and where it stands"),
]
GO_LIVE = dt.date.fromisoformat(os.getenv("GO_LIVE", "2027-01-04"))
SENDER = "SDI Intelligence <sdi-intelligence@wearesdi.com>"
SENDER_ADDR = "sdi-intelligence@wearesdi.com"
BACKEND = Path(os.getenv("SDI_BACKEND_DIR", r"C:\ClaudeVision\sdi-intelligence-backend"))
ENV_FILES = [os.getenv("DIGEST_ENV_FILE", ""), r"C:\ClaudeVision\.env", r"C:\ClaudeVision\sdi-intelligence-backend\.env"]
JIRA_URL = "https://wearesdi.atlassian.net/browse/"
EDITABLE = ("status", "priority", "owner", "next_action", "answer", "notes")

# one palette, email-safe (no CSS variables; Outlook reads bgcolor and inline styles). Text always in INK / MUTED;
# colour marks status, and every chart has its legend or labels beside it.
NAVY, INK, MUTED, LINE, PAPER, BG = "#0B1A33", "#0F172A", "#5B6472", "#E3E8EF", "#FFFFFF", "#EEF2F7"
BLUE, GREEN, AMBER, RED, SLATE, TEAL = "#2563EB", "#15803D", "#B45309", "#B91C1C", "#475569", "#0E7490"
STATUS_ORDER = ["Done", "Answered", "In Review", "In Progress", "Open", "To Do", "Blocked"]
STATUS_COL = {"Done": "#16A34A", "Answered": "#4ADE80", "In Review": "#F59E0B", "In Progress": "#2563EB",
              "Open": "#94A3B8", "To Do": "#CBD5E1", "Blocked": "#DC2626"}
PILL = {"done": (GREEN, "#DCFCE7"), "answered": (GREEN, "#DCFCE7"), "in progress": (BLUE, "#DBEAFE"),
        "in review": (AMBER, "#FEF3C7"), "blocked": (RED, "#FEE2E2"), "open": (SLATE, "#E2E8F0"),
        "to do": (SLATE, "#E2E8F0")}
FONT = "'Segoe UI', Calibri, Arial, Helvetica, sans-serif"


def done(s):
    return str(s or "").strip().lower() in ("done", "answered")


def norm_status(s):
    s = str(s or "").strip().lower()
    for k in STATUS_ORDER:
        if s == k.lower():
            return k
    return "In Progress" if "progress" in s else "To Do"


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def raised_date(v):
    """2026-12-10, 08.10.26, 08/10/2026 ... -> date or None"""
    v = str(v or "").strip()
    for f in ("%Y-%m-%d", "%d.%m.%y", "%d.%m.%Y", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return dt.datetime.strptime(v[:10], f).date()
        except ValueError:
            continue
    return None


# ---------------------------------------------------------------------------------------------------------- data
def merged():
    """The items as the Tracker page shows them: the list, with what people typed on top (tracker_routes._merged)."""
    doc = json.loads(ITEMS.read_text(encoding="utf-8"))
    try:
        ed = json.loads((RUNS / "edits.json").read_text(encoding="utf-8")) if (RUNS / "edits.json").exists() else {}
    except (OSError, ValueError):
        ed = {}
    items = []
    for it in doc.get("items", []) + ed.get("_new", {}).get("items", []):
        it = dict(it)
        last = None
        for f, e in (ed.get(it["id"]) or {}).items():
            if f in EDITABLE:
                it[f] = e.get("v", "")
                if not last or e.get("at", "") > last["at"]:
                    last = e
        it["changed_at"] = last["at"] if last else ""
        it["changed_by"] = last["by"] if last else ""
        items.append(it)
    return doc, items


def software():
    """The other AI and software tickets -> (the list's own details, its tickets); ({}, []) when it isn't there."""
    try:
        d = json.loads(SOFTWARE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, []
    return d, d.get("items", [])


def streams(items, soft, sdoc):
    """Every work stream with its tickets, Sage X3 first: [(name, [items])]. The new server's open tickets are on the
    Tracker page and its finished ones in the other list; a heading (a ticket with tickets under it) isn't counted."""
    heads = set(sdoc.get("headings", []))
    out = [("Sage X3", [i for i in items if i.get("group") != "New server"]),
           ("New server", [i for i in items if i.get("group") == "New server" and i["id"] not in heads]
            + [i for i in soft if i["stream"] == "New server"])]
    return out + [(n, [i for i in soft if i["stream"] == n]) for n in sdoc.get("streams", []) if n != "New server"]


def page_changes(since):
    out, f = [], RUNS / "changes.jsonl"
    if not f.exists():
        return out
    for line in f.read_text(encoding="utf-8").splitlines():
        try:
            c = json.loads(line)
        except ValueError:
            continue
        if not since or c.get("at", "") > since:
            out.append(c)
    return out


def recipients():
    f, out = HOME / "recipients.txt", []
    if not f.exists():
        return out
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        if "@" in parts[0]:
            out.append((parts[0], {p.lower() for p in parts[1:] if p}))
    return out


def visible(items, tags):
    if "external" in tags:
        return [i for i in items if not i.get("finance_only") and not i.get("sdi_only")]
    if "finance" not in tags:
        return [i for i in items if not i.get("finance_only")]
    return items


def _read_json(name, default):
    try:
        return json.loads((HOME / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write_json(name, obj):
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = HOME / (name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(HOME / name)


def counts(items):
    open_ = [i for i in items if not done(i.get("status"))]
    return {"total": len(items), "open": len(open_), "done": len(items) - len(open_),
            "p1_open": sum(1 for i in open_ if i.get("priority") == "P1"),
            "in_progress": sum(1 for i in open_ if "progress" in str(i.get("status")).lower())}


def remember(items, today, soft=(), sdoc=None):
    _write_json("state.json", {"at": dt.datetime.now().isoformat(timespec="seconds"),
                               "items": {i["id"]: {"status": i.get("status", ""), "title": i.get("title", "")}
                                         for i in list(items) + list(soft)}})
    hist = [h for h in _read_json("history.json", []) if h.get("date") != today.isoformat()]
    day = dict(date=today.isoformat(), **counts(items))
    if soft:                                          # each stream's open and done, day by day (for a trend later)
        day["streams"] = {n: [counts(g)["open"], counts(g)["done"]] for n, g in streams(items, soft, sdoc or {})}
    hist.append(day)
    _write_json("history.json", sorted(hist, key=lambda h: h["date"])[-60:])


def movements(items, state):
    prev = (state or {}).get("items") or {}
    new, finished, started, other = [], [], [], []
    for i in items:
        p = prev.get(i["id"])
        if p is None:
            if prev:
                new.append(i)
            continue
        a, b = p.get("status", ""), i.get("status", "")
        if a == b:
            continue
        if done(b) and not done(a):
            finished.append((i, a))
        elif "progress" in b.lower() and "progress" not in a.lower():
            started.append((i, a))
        else:
            other.append((i, a))
    return new, finished, started, other


# ---------------------------------------------------------------------------------------------------------- HTML parts
def T(inner, width="100%", extra=""):
    return (f'<table role="presentation" width="{width}" cellpadding="0" cellspacing="0" border="0" '
            f'style="border-collapse:collapse{extra}">{inner}</table>')


def pill(status):
    fg, bg = PILL.get(str(status or "").strip().lower(), (SLATE, "#E2E8F0"))
    return (f'<span style="display:inline-block;padding:2px 9px;border-radius:999px;background:{bg};color:{fg};'
            f'font:600 11px/16px {FONT};white-space:nowrap">{esc(status or "To Do")}</span>')


def button(label, url, bg=BLUE, fg="#FFFFFF", width=230):
    """A 'bulletproof' button: VML for Outlook on Windows, a styled link everywhere else."""
    return (f'<!--[if mso]><v:roundrect xmlns:v="urn:schemas-microsoft-com:vml" href="{esc(url)}" '
            f'style="height:44px;v-text-anchor:middle;width:{width}px;" arcsize="18%" stroke="f" fillcolor="{bg}">'
            f'<w:anchorlock/><center style="color:{fg};font-family:Segoe UI,Arial,sans-serif;font-size:15px;'
            f'font-weight:bold;">{esc(label)}</center></v:roundrect><![endif]-->'
            f'<!--[if !mso]><!-- --><a href="{esc(url)}" target="_blank" style="display:inline-block;background:{bg};'
            f'color:{fg};font:700 15px/44px {FONT};text-decoration:none;border-radius:8px;padding:0 26px;'
            f'mso-hide:all">{esc(label)}</a><!--<![endif]-->')


def stacked(segments, height=12, back=LINE):
    """A 100% bar from [(value, colour)]; a 2px white gap between segments; empty -> a grey track."""
    tot = sum(v for v, _ in segments)
    if not tot:
        return T(f'<tr><td height="{height}" bgcolor="{back}" style="background:{back};font-size:0;line-height:0">'
                 f'&nbsp;</td></tr>')
    cells, shown = [], [(v, c) for v, c in segments if v > 0]
    widths = [max(1, round(100.0 * v / tot)) for v, _ in shown]
    widths[widths.index(max(widths))] += 100 - sum(widths)
    for n, ((v, c), w) in enumerate(zip(shown, widths)):
        gap = 'border-left:2px solid #FFFFFF;' if n else ''
        cells.append(f'<td width="{w}%" height="{height}" bgcolor="{c}" style="background:{c};{gap}font-size:0;'
                     f'line-height:0">&nbsp;</td>')
    return T("<tr>" + "".join(cells) + "</tr>", extra=";border-radius:4px;overflow:hidden")


def bar(pct, color=GREEN, height=8, back=LINE):
    pct = max(0.0, min(100.0, pct))
    return stacked([(pct, color), (100 - pct, back)], height, back)


def legend(entries):
    """[(colour, label, value)] -> a wrapped legend line."""
    out = []
    for c, label, v in entries:
        out.append(f'<td style="padding:0 14px 6px 0;white-space:nowrap"><table role="presentation" cellpadding="0" '
                   f'cellspacing="0"><tr><td width="10" height="10" bgcolor="{c}" style="background:{c};'
                   f'border-radius:2px;font-size:0;line-height:0">&nbsp;</td><td style="padding-left:6px;'
                   f'font:400 12px/16px {FONT};color:{INK}">{esc(label)} <b>{esc(v)}</b></td></tr></table></td>')
    rows, line = [], []
    for n, cell in enumerate(out):
        line.append(cell)
        if len(line) == 4:
            rows.append("<tr>" + "".join(line) + "</tr>")
            line = []
    if line:
        rows.append("<tr>" + "".join(line) + "</tr>")
    return T("".join(rows), width="auto")


def columns(values, labels, color=BLUE, max_h=96, notes=None, highlight=None):
    """A column chart in table cells: [(value)], [(label)] -> bars from a shared baseline, value above each."""
    top = max(values) if values and max(values) > 0 else 1
    cols = []
    for n, (v, lab) in enumerate(zip(values, labels)):
        h = int(round(max_h * v / top)) if v else 0
        c = highlight[n] if highlight else color
        bar_cell = (f'<tr><td height="{h}" bgcolor="{c}" style="background:{c};border-radius:4px 4px 0 0;font-size:0;'
                    f'line-height:0">&nbsp;</td></tr>' if h else "")
        cols.append(
            f'<td valign="bottom" align="center" style="padding:0 4px">'
            + T(f'<tr><td height="{max_h - h + 18}" valign="bottom" align="center" style="font:700 12px/16px {FONT};'
                f'color:{INK}">{v}</td></tr>{bar_cell}')
            + '</td>')
    labs = "".join(f'<td align="center" valign="top" style="padding:6px 2px 0;font:400 11px/14px {FONT};color:{MUTED}">'
                   f'{esc(l)}{("<br>" + esc(notes[n])) if notes and notes[n] else ""}</td>' for n, l in enumerate(labels))
    return T(f'<tr>{"".join(cols)}</tr><tr><td colspan="{len(values)}" height="1" bgcolor="{LINE}" '
             f'style="background:{LINE};font-size:0;line-height:0">&nbsp;</td></tr><tr>{labs}</tr>')


def hbars(rows, color=BLUE, label_w=170, value_w=40):
    """Horizontal bars: [(label, value, sub)] scaled to the largest."""
    top = max((v for _, v, _ in rows), default=0) or 1
    out = []
    for label, v, sub in rows:
        sub_html = (f'<div style="font:400 11px/14px {FONT};color:{MUTED}">{esc(sub)}</div>' if sub else "")
        out.append(
            f'<tr><td width="{label_w}" style="padding:5px 10px 5px 0;font:600 12px/16px {FONT};color:{INK}">'
            f'{esc(label)}{sub_html}'
            f'</td><td style="padding:5px 0">{bar(100.0 * v / top, color, 10, "#F1F4F8")}</td>'
            f'<td width="{value_w}" align="right" style="padding:5px 0 5px 8px;font:800 13px/16px {FONT};color:{INK}">'
            f'{v}</td></tr>')
    return T("".join(out))


def tile(value, label, sub, color):
    return (f'<td class="tile" width="25%" valign="top" style="padding:6px">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="{PAPER}" '
            f'style="background:{PAPER};border:1px solid {LINE};border-radius:12px;border-top:4px solid {color}">'
            f'<tr><td style="padding:14px 14px 12px">'
            f'<div style="font:800 30px/34px {FONT};color:{INK};letter-spacing:-0.5px">{esc(value)}</div>'
            f'<div style="font:700 12px/16px {FONT};color:{INK};margin-top:4px">{esc(label)}</div>'
            f'<div style="font:400 11px/15px {FONT};color:{MUTED};margin-top:2px">{esc(sub)}</div>'
            f'</td></tr></table></td>')


def section(title, body, note="", kicker=""):
    k = (f'<div style="font:700 10px/14px {FONT};color:{BLUE};letter-spacing:1.6px;text-transform:uppercase;'
         f'margin-bottom:2px">{esc(kicker)}</div>' if kicker else "")
    n = f'<div style="font:400 12px/17px {FONT};color:{MUTED};margin:2px 0 0">{note}</div>' if note else ""
    return (f'<tr><td style="padding:24px 28px 6px">{k}<div style="font:800 17px/22px {FONT};color:{INK}">{title}</div>'
            f'{n}</td></tr><tr><td style="padding:8px 28px 4px">{body}</td></tr>')


def screens_block(base=None):
    """Every SDI Intelligence screen as a linked card, two to a row (tables and inline styles, for Outlook)."""
    base = (base or PORTAL_BASE).rstrip("/")
    cell = lambda l, v, d: (f'<td valign="top" width="50%" style="padding:5px">'
                            f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
                            f'style="border:1px solid {LINE};border-radius:10px;background:#FFFFFF"><tr>'
                            f'<td style="padding:12px 14px"><a href="{esc(PORTAL if v == "tracker" and OUTSIDE else base + "/#" + v)}" target="_blank" '
                            f'style="font:700 14px/1.3 {FONT};color:{BLUE};text-decoration:none">{esc(l)} &rarr;</a>'
                            f'<div style="font:400 12px/1.45 {FONT};color:{MUTED};margin-top:3px">{esc(d)}</div>'
                            f'</td></tr></table></td>')
    rows = []
    for i in range(0, len(SCREENS), 2):
        pair = SCREENS[i:i + 2]
        rows.append("<tr>" + "".join(cell(*x) for x in pair) + ('<td width="50%"></td>' if len(pair) < 2 else "") + "</tr>")
    return ('<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">' + "".join(rows)
            + "</table>")


def secure_notice(today=None):
    """11 Dec (SCRUM-410): the move to the secure address, at the top of the Tracker email until SDI_NOTICE_UNTIL
    (default 18 Dec). Every link in the email uses PORTAL_BASE, the address that works on every PC today."""
    today = today or dt.date.today()
    try:
        until = dt.date.fromisoformat(os.getenv("SDI_NOTICE_UNTIL", "2026-12-18"))
    except ValueError:
        until = dt.date(2026, 12, 18)
    if today > until:
        return ""
    addr = lambda label, a, colour, bg, border, badge: (
        f'<td valign="top" width="50%" style="padding:4px"><table role="presentation" width="100%" cellpadding="0" '
        f'cellspacing="0" style="border:1px solid {border};border-radius:8px;background:{bg}"><tr><td style="padding:10px 12px">'
        f'<div style="font:700 10px/14px {FONT};letter-spacing:1.2px;color:{colour};text-transform:uppercase">{label}</div>'
        f'<div style="font:600 13px/19px Consolas,\'Courier New\',monospace;color:{INK};margin-top:3px">{a}</div>'
        f'<div style="font:700 11px/15px {FONT};color:{colour};margin-top:3px">{badge}</div></td></tr></table></td>')
    li = lambda t: f'<li style="margin:0 0 5px;font:400 13px/19px {FONT};color:{INK}">{t}</li>'
    body = card(
        f'<div style="font:700 14px/20px {FONT};color:{INK}">SDI Intelligence now has a secure (https) address</div>'
        f'<div style="font:400 13px/19px {FONT};color:{SLATE};margin:4px 0 8px">Encrypted, with the padlock in your '
        f'browser. <b>Every link in this email now opens the secure address.</b> Nothing else changes.</div>'
        + T("<tr>" + addr("Old", esc(OLD_BASE), MUTED, "#FFFFFF", LINE, "Not secure")
            + addr("New, secure", "https://<wbr>sdi&#8209;app01.sdi.local:8443", GREEN, "#F0FBF4", "#BBE5C8",
                   "&#128274; Secure") + "</tr>")
        + '<ul style="margin:10px 0 4px 18px;padding:0">'
        + li("<b>Nothing to do.</b> Use the links in this email, or SDI Intelligence as you do now.")
        + li("<b>Your PC is ready:</b> it was updated last week to trust the new address (a restart picks it up if it "
             "has been off).")
        + li("<b>This week:</b> your usual link and bookmarks start forwarding you to the secure address, on the same "
             "screen.")
        + li("<b>If you see &ldquo;Your connection isn&rsquo;t private&rdquo;</b>, your PC hasn't updated yet: restart it, "
             f"or use the old address ({esc(OLD_BASE)}) for now and tell James Gray. Please don't click past the warning.")
        + "</ul>", accent="#F5C518", bg="#FFFBEB")
    return section("A secure address for SDI Intelligence", body, "", "Heads-up")


def card(body, accent=BLUE, bg="#F8FAFC"):
    return T(f'<tr><td bgcolor="{bg}" style="background:{bg};border:1px solid {LINE};border-left:4px solid {accent};'
             f'border-radius:10px;padding:14px 16px">{body}</td></tr>')


def item_rows(rows, jira_url, show_from=False, limit=12):
    if not rows:
        return f'<div style="font:400 13px/19px {FONT};color:{MUTED}">Nothing here today.</div>'
    out = []
    for n, (i, prev) in enumerate(rows[:limit]):
        ref = i.get("ref") or i["id"]
        key = i.get("jira") if i.get("jira") and i.get("jira") == i.get("id") else ""
        link = (f'<a href="{esc(jira_url + key if key else item_link(i))}" target="_blank" style="color:{BLUE};'
                f'text-decoration:none;font-weight:600">{esc(key or i["id"])}</a>')
        frm = (f'<span style="color:{MUTED};font:400 11px/16px {FONT}">{esc(prev or "new")} &rarr;</span> '
               if show_from else "")
        who = " · ".join(x for x in (i.get("owner") or "", i.get("raised_by") and f"raised by {i['raised_by']}") if x)
        nxt = i.get("next_action") or ""
        p1 = (f'<span style="display:inline-block;padding:0 6px;border-radius:4px;background:#FEE2E2;color:{RED};'
              f'font:700 10px/16px {FONT};margin-right:6px">P1</span>' if i.get("priority") == "P1" else "")
        bg = "#FAFBFD" if n % 2 else PAPER
        out.append(
            f'<tr><td bgcolor="{bg}" style="background:{bg};padding:10px 12px;border-bottom:1px solid {LINE}">'
            + T(f'<tr><td valign="top" style="font:600 13px/19px {FONT};color:{INK}">{p1}<a href="{esc(item_link(i))}" '
                f'target="_blank" style="color:{INK};text-decoration:none">{esc(i.get("title", ""))}</a>'
                f'<div style="font:400 11px/16px {FONT};color:{MUTED};margin-top:3px">{link} &nbsp;·&nbsp; {esc(ref)}'
                f' &nbsp;·&nbsp; {esc(i.get("group", ""))}{(" &nbsp;·&nbsp; " + esc(who)) if who else ""}</div>'
                + (f'<div style="font:400 12px/17px {FONT};color:{SLATE};margin-top:4px">Next: {esc(nxt[:180])}</div>'
                   if nxt else "")
                + f'</td><td valign="top" align="right" width="150" style="padding-left:10px">{frm}'
                f'{pill(i.get("status"))}</td></tr>')
            + '</td></tr>')
    if len(rows) > limit:
        out.append(f'<tr><td style="padding:8px 12px;font:400 12px/17px {FONT};color:{MUTED}">… and '
                   f'{len(rows) - limit} more {"on the Tracker and in Jira" if any(i.get("stream") for i, _ in rows) else "on the Tracker"}.'
                   f'</td></tr>')
    return T("".join(out))


# ------------------------------------------------------------------------------------------- the spoken briefing
# 14 Dec (James: "The voice button should also appear on the e-mail so that people don't have to access from the tracker
# page"): an email can't run a voice, so the briefing travels with it as a sound file. The same words as the Tracker
# page's Listen button (the last two working days: new items, then changed ones), shorter, read by Windows' own speech
# (System.Speech, on the server - nothing leaves it) into a sound file any phone or PC plays. DIGEST_AUDIO=0: none.
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December"]
ROUTINE = re.compile(r"^(owner set to|jira (title|in step)|tracker and jira|jira and tracker)", re.I)
NOTE_AT = re.compile(r"\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)(?: \d{1,2}:\d\d)?: ")
AUDIO_MAX = int(os.getenv("DIGEST_AUDIO_MAX", str(2_500_000)))      # Graph: under 4 MB per send, base64 included
# 14 Dec (James: "Can we improve the voice also. Mis-pronounces some words such as live. says liv. very metallic"):
#  * what the voice says is put through SAY first - "live" is read "liv" by Windows' voices, UAT "you-at", SIRET
#    "sire-et", "11 Dec" "eleven deck" ... The words shown on screen don't change; only what's spoken. The Tracker page
#    uses the same list (its SAY), so the page and the email say things the same way.
#  * metallic: the old file was Windows' desktop voice at 8,000-11,025 samples a second, the most a .wav could hold
#    under the email limit. Now, in order: a natural (neural) voice that runs on the server itself - Piper, offline,
#    nothing leaves the server - when its model is in DIGEST_VOICE_DIR; else Windows' voice at full quality. Either way
#    it's saved as MP3 (lameenc) when that's installed: about a tenth of the size, so full quality fits the email.
VOICE_DIR = Path(os.getenv("DIGEST_VOICE_DIR", r"C:\ProgramData\SDI\voices"))
MONTH_OF = {"Jan": "January", "Feb": "February", "Mar": "March", "Apr": "April", "Jun": "June", "Jul": "July",
            "Aug": "August", "Sep": "September", "Sept": "September", "Oct": "October", "Nov": "November",
            "Dec": "December"}
SAY = [
    (r"(?i)\b(go)-live\b", r"\1 lyve"), (r"\bLive\b", "Lyve"), (r"\blive\b", "lyve"), (r"\bLIVE\b", "LYVE"),
    (r"\bUAT\b", "U A T"), (r"\bBOMs\b", "boms"), (r"\bBOM\b", "bom"),
    (r"\bPOs\b", "P Os"), (r"\bPO\b", "P O"), (r"\bSOs\b", "S Os"), (r"\bSO\b", "S O"),
    (r"\bWOs\b", "works orders"), (r"\bWO\b", "works order"), (r"\bSIRET\b", "see-ret"), (r"\bIBAN\b", "eye-ban"),
    (r"\bEAN\b", "E A N"), (r"\bCIF\b", "C I F"), (r"\bDNI\b", "D N I"), (r"\bGRNI\b", "G R N I"),
    (r"\bTB\b", "trial balance"), (r"\bX3\b", "X 3"), (r"\bSDI\b", "S D I"), (r"\bUNC\b", "U N C"),
    (r"\bCSV\b", "C S V"), (r"\bAPI\b", "A P I"), (r"\bHTTPS\b|\bhttps\b", "H T T P S"),
    (r"\be\.g\.", "for example"), (r"\bi\.e\.", "that is"), (r"\bvs\.?(?=\s)", "versus"), (r"\betc\.", "and so on"),
    (r"£(\d[\d,]*(?:\.\d+)?)k\b", r"£\1 thousand"), (r"£(\d[\d,]*(?:\.\d+)?)m\b", r"£\1 million"),
    (r"\b(\d{1,2}) (Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)\b", lambda m: f"{m[1]} {MONTH_OF[m[2]]}"),
    (r"\s[-\u2013\u2014]\s", ", "),
]


def say(t):
    """What the voice should actually say for a line of text (see SAY)."""
    t = str(t or "")
    for pat, rpl in SAY:
        t = re.sub(pat, rpl, t)
    return t


def since_day(today):
    d, n = today, 0
    while n < 2:
        d -= dt.timedelta(days=1)
        n += d.weekday() < 5
    return d


def day_of(v):
    v = str(v or "").strip()
    m = re.match(r"^(\d{4})-(\d\d)-(\d\d)", v)
    if m:
        return m.group(0)
    m = re.match(r"^(\d{1,2})[./](\d{1,2})[./](\d{2,4})", v)
    if m:
        y = m.group(3) if len(m.group(3)) == 4 else "20" + m.group(3)
        return f"{y}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return ""


def spoken(t):
    """What a voice can read: no brackets, paths, file names, quotes or underscores."""
    t = re.sub(r"\([^)]*\)", " ", str(t or ""))
    t = re.sub(r"`[^`]*`|https?://\S+", " ", t)
    t = " ".join(w for w in t.split() if not re.search(r"[\\/]", w)
                 and not re.search(r"\.(py|csv|json|xlsx|txt|html|sql|ps1|md)\b", w, re.I))
    t = re.sub(r'["“”]', "", t)
    t = re.sub(r"(^|\s)['‘’]+|['‘’]+(?=\s|$|[.,;:])", r"\1", t)
    t = t.replace("->", " to ").replace("→", " to ").replace("·", ",").replace("&", " and ").replace("_", " ")
    return re.sub(r"\s+", " ", re.sub(r"\s+([,.;:])", r"\1", t)).strip()


def sentences(t):
    return [x for x in re.split(r"(?<=[.!?])\s+", str(t or "")) if x]


def last_note(a):
    a = str(a or "")
    cuts = [(m.start(), m.end()) for m in NOTE_AT.finditer(a)]
    notes = [a[e:(cuts[n + 1][0] if n + 1 < len(cuts) else len(a))] for n, (_, e) in enumerate(cuts)] or sentences(a)[-1:]
    for x in reversed(notes):
        first = (sentences(spoken(x)) or [""])[0]
        if first and not ROUTINE.match(first):
            return first if len(first) <= 230 else first[:227].rsplit(" ", 1)[0] + "…"
    return ""


def briefing_lines(items, today=None, max_new=6, max_up=8):
    """The spoken briefing, line by line: the same rules as the Tracker page's Listen button."""
    today = today or dt.date.today()
    since = since_day(today)
    s0 = since.isoformat()
    changed = lambda i: max(str(i.get("changed_at") or "")[:10], str(i.get("jira_updated") or "")[:10])
    pr = lambda i: {"P1": 0, "P2": 1}.get(i.get("priority"), 2)
    nw = sorted([i for i in items if day_of(i.get("raised")) >= s0], key=lambda i: day_of(i.get("raised")), reverse=True)
    nw.sort(key=pr)                                   # go-live items first, newest first within each
    ids = {i["id"] for i in nw}
    up = sorted([i for i in items if i["id"] not in ids and changed(i) >= s0], key=lambda i: changed(i), reverse=True)
    up.sort(key=pr)
    stop = lambda t: t if re.search(r"[.!?…]$", t) else t + "."
    who = lambda o: ("" if not (o or "").strip() or re.fullmatch(r"(?i)sdi|-", o.strip())
                     else re.sub(r"\s*\(([^)]*)\)", r", \1", re.sub(r"\s*/\s*", " and ", o.strip())))
    days = (GO_LIVE - today).days
    part = "morning" if dt.datetime.now().hour < 12 else "afternoon"
    L = [f"Good {part}. This is the Sage X3 programme briefing for the last two working days, since "
         f"{since.strftime('%A')} {since.day} {MONTHS[since.month - 1]}. {len(nw)} new item{'s' if len(nw) != 1 else ''} "
         f"and {len(up)} updated." + (f" Go-live is in {days} day{'s' if days != 1 else ''}." if days > 0 else "")]
    if nw:
        L.append(f"New items, {len(nw)}.")
        for i in nw[:max_new]:
            w = who(i.get("owner"))
            L.append(("Needed for go-live: " if i.get("priority") == "P1" else "") + stop(spoken(i.get("title")))
                     + (f" With {spoken(w)}." if w else ""))
        if len(nw) > max_new:
            L.append(f"And {len(nw) - max_new} more new items on the Tracker.")
    if up:
        L.append(f"Updated, {len(up)}.")
        for i in up[:max_up]:
            w, n = who(i.get("owner")), last_note(i.get("answer"))
            L.append(stop(spoken(i.get("title"))) + (" Now done." if done(i.get("status")) else
                                                      f" Status: {str(i.get('status') or 'to do').lower()}.")
                     + (f" With {spoken(w)}." if w else "") + (f" Latest: {n}" if n else ""))
        if len(up) > max_up:
            L.append(f"And {len(up) - max_up} more updated items on the Tracker.")
    if not nw and not up:
        L.append("Nothing new or changed in that time.")
    L.append("That is the briefing. The detail is on the Tracker, and in this email.")
    return L


SPEAK_PS1 = r"""param([string]$Text, [string]$Out, [int]$Hz = 11025)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$all = @($s.GetInstalledVoices() | Where-Object { $_.Enabled })
$v = $all | Where-Object { $_.VoiceInfo.Culture.Name -eq 'en-GB' } | Select-Object -First 1
if (-not $v) { $v = $all | Where-Object { $_.VoiceInfo.Culture.Name -like 'en-*' } | Select-Object -First 1 }
if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo($Hz, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$s.SetOutputToWaveFile($Out, $fmt)
$s.Speak([System.IO.File]::ReadAllText($Text, [System.Text.Encoding]::UTF8))
$s.SetOutputToNull()
$s.Dispose()
Write-Output ('voice=' + $(if ($v) { $v.VoiceInfo.Name } else { 'default' }))
"""


# The natural voice, run as its own small process so its memory is handed back as soon as the file is made (the server
# is short of memory). Each paragraph is a line of the briefing, with a short pause between.
NEURAL_PY = r"""import sys, wave
from pathlib import Path
model, text, out = sys.argv[1:4]
try:
    from piper_tts import PiperVoice, SynthesisConfig
except ImportError:
    from piper import PiperVoice, SynthesisConfig
v = PiperVoice.load(model)
rate = v.config.sample_rate
cfg = SynthesisConfig(length_scale=1.06)
pcm, gap = bytearray(), bytes(2 * int(rate * 0.45))
for para in Path(text).read_text(encoding="utf-8").split("\n\n"):
    if para.strip():
        for ch in v.synthesize(para.strip(), syn_config=cfg):
            pcm += ch.audio_int16_bytes
        pcm += gap
with wave.open(out, "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(bytes(pcm))
print("voice=" + Path(model).name.replace(".onnx", "") + " (natural)")
"""


def neural_model():
    """The natural voice's model (.onnx with its .onnx.json), or None: DIGEST_VOICE (a file, or a name in
    DIGEST_VOICE_DIR), else the newest model in DIGEST_VOICE_DIR."""
    want = os.getenv("DIGEST_VOICE", "")
    if want:
        f = Path(want) if Path(want).suffix == ".onnx" else VOICE_DIR / f"{want}.onnx"
        return f if f.exists() and Path(str(f) + ".json").exists() else None
    if not VOICE_DIR.is_dir():
        return None
    ms = [f for f in VOICE_DIR.glob("*.onnx") if Path(str(f) + ".json").exists()]
    return max(ms, key=lambda f: f.stat().st_mtime) if ms else None


def to_mp3(wav):
    """The .wav as an .mp3 beside it (48 kbps mono: about a tenth of the size), or None when lameenc isn't installed."""
    try:
        import lameenc
        import wave
        with wave.open(str(wav), "rb") as w:
            rate, ch, pcm = w.getframerate(), w.getnchannels(), w.readframes(w.getnframes())
        e = lameenc.Encoder()
        e.set_bit_rate(48 if ch == 1 else 96)
        e.set_in_sample_rate(rate)
        e.set_channels(ch)
        e.set_quality(2)
        out = Path(wav).with_suffix(".mp3")
        out.write_bytes(bytes(e.encode(pcm)) + bytes(e.flush()))
        return out
    except Exception:                            # noqa: BLE001 - no encoder: the .wav it is
        return None


def voice_info():
    """One line for `check`: which voice the briefing will use, and whether it's MP3."""
    m = neural_model()
    try:
        import importlib.util
        has_piper = bool(importlib.util.find_spec("piper_tts") or importlib.util.find_spec("piper"))
        has_mp3 = bool(importlib.util.find_spec("lameenc"))
    except Exception:                            # noqa: BLE001
        has_piper = has_mp3 = False
    if m and has_piper:
        v = f"natural voice {m.name.replace('.onnx', '')} (Piper, on this server)"
    elif m:
        v = f"Windows speech - the natural voice {m.name} is here but piper-tts isn't installed"
    else:
        v = f"Windows speech - no natural voice in {VOICE_DIR}"
    return v + ("; MP3" if has_mp3 else "; WAV (pip install lameenc for MP3: full quality at a tenth of the size)")


def _engine_run(engine, work, text_lines, wav, hz):
    """Speak the lines into wav with one engine -> (ok, note)."""
    (work / "text.txt").write_text("\n\n".join(say(x) for x in text_lines), encoding="utf-8")
    if engine == "neural":
        (work / "neural.py").write_text(NEURAL_PY, encoding="utf-8")
        r = subprocess.run([sys.executable, str(work / "neural.py"), str(neural_model()), str(work / "text.txt"),
                            str(wav)], capture_output=True, text=True, timeout=600)
    else:
        ps = next((x for x in ("powershell.exe", "powershell") if shutil_which(x)), None)
        if not ps:
            return False, "no Windows PowerShell here (the server makes it)"
        (work / "speak.ps1").write_text(SPEAK_PS1, encoding="utf-8")
        r = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(work / "speak.ps1"),
                            "-Text", str(work / "text.txt"), "-Out", str(wav), "-Hz", str(hz)],
                           capture_output=True, text=True, timeout=300)
    if r.returncode != 0 or not Path(wav).exists():
        return False, (f"{engine} voice failed: " +
                       " | ".join((r.stderr or r.stdout or "").strip().splitlines()[-2:]))
    return True, (r.stdout or "").strip().splitlines()[-1:][0] if (r.stdout or "").strip() else engine


def speak_wav(lines, out):
    """-> (path, note): the briefing read aloud into a sound file - the natural voice if it's set up, else Windows'
    speech; MP3 when lameenc is installed (the path's suffix says which), else .wav. (None, why not) if it can't be
    made or won't fit an email even shortened. Never raises."""
    if os.getenv("DIGEST_AUDIO", "1") == "0":
        return None, "switched off (DIGEST_AUDIO=0)"
    out = Path(out)
    work = Path(tempfile.mkdtemp(prefix="briefing_"))
    engines = (["neural"] if neural_model() else []) + ["windows"]
    notes = []
    try:
        for engine in engines:
            last = None
            for hz, n_new, n_up in ((22050, None, None), (11025, None, None), (8000, None, None), (8000, None, 4),
                                    (8000, 4, 3), (8000, 3, 2), (8000, 2, 1)):
                if engine == "neural" and hz != 22050 and n_up is None:
                    continue                         # the natural voice keeps its own quality; only shorter
                ls = lines if n_up is None else _trim(lines, n_up, n_new)
                wav = work / "briefing.wav"
                wav.unlink(missing_ok=True)
                ok, note = _engine_run(engine, work, ls, wav, hz)
                if not ok:
                    notes.append(note)
                    break                            # try the next engine
                mp3 = to_mp3(wav)
                made = mp3 or wav
                final = out.with_suffix(made.suffix)
                final.write_bytes(made.read_bytes())
                last = final
                if final.stat().st_size <= AUDIO_MAX:
                    return final, note + ("" if engine == "neural" else f"; {hz} Hz") + ("; MP3" if mp3 else "; WAV")
            if last:
                return None, f"too long to attach ({last.stat().st_size:,} bytes even shortened; {last} is there to play)"
        return None, "; ".join(notes) or "no voice"
    except Exception as e:                       # noqa: BLE001 - the email goes without it, and says why in the log
        return None, f"{type(e).__name__}: {e}"
    finally:
        for f in work.glob("*"):
            f.unlink(missing_ok=True)
        work.rmdir()


def _trim(lines, n_up, n_new=None):
    """Fewer updated (and new) items, for a briefing too long to attach; each section says how many more there are."""
    out, sec, kept, extra = [], None, 0, 0

    def close():
        if sec and extra:
            out.append(f"And {extra} more {'new' if sec == 'New items' else 'updated'} items on the Tracker.")
    for x in lines:
        m = re.match(r"(New items|Updated), (\d+)\.$", x)
        more = re.match(r"And (\d+) more ", x)
        if m:
            close()
            sec, kept, extra = m.group(1), 0, 0
            out.append(x)
        elif more and sec:
            extra += int(more.group(1))
        elif x.startswith("That is the briefing"):
            close()
            sec = None
            out.append(x)
        else:
            cap = n_up if sec == "Updated" else n_new if sec == "New items" else None
            if sec and cap is not None and kept >= cap:
                extra += 1
            else:
                kept += sec is not None
                out.append(x)
    return out


def shutil_which(x):
    import shutil
    return shutil.which(x)


def minutes(lines):
    return max(1, round(sum(len(x.split()) for x in lines) / 165))


# ------------------------------------------------------------------------------------------- the management overview
# 24 Dec (James: "we should add all Jiras' into this.. estimating, creative and technical design also. so, it's a
# management overview"): one row per work stream, then what each is working on.
STREAM_NOTE = {"Sage X3": "The move from Access, go-live 4 January", "New server": "The AI and design server",
               "Estimating": "AI estimating", "Creative Design": "Debrief, Scout, Search, Presentation",
               "Technical Design": "Design Vault and SOLIDWORKS tools", "SDI Apps": "SDI Live, CRM, HR and other apps"}


def short_day(v):
    try:
        d = dt.date.fromisoformat(str(v)[:10])
    except ValueError:
        return ""
    return f"{d.day} {d:%b}"


def last_change(g):
    days = [str(i.get(k) or "")[:10] for i in g for k in ("jira_updated", "changed_at")]
    return max((d for d in days if re.fullmatch(r"\d{4}-\d\d-\d\d", d)), default="")


def stream_figures(ss, today):
    out = []
    for name, g in ss:
        st = Counter(norm_status(i.get("status")) for i in g)
        dn, last = st["Done"] + st["Answered"], last_change(g)
        lead = Counter(i["owner"].split(" (")[0] for i in g if i.get("owner") and not done(i.get("status"))).most_common(1)
        try:
            quiet = (today - dt.date.fromisoformat(last)).days
        except ValueError:
            quiet = None
        out.append(dict(name=name, total=len(g), done=dn, open=len(g) - dn, st=st, last=last, quiet=quiet,
                        working=st["In Progress"] + st["In Review"], lead=lead[0][0] if lead else "",
                        pct=100.0 * dn / len(g) if g else 0))
    return out


def overview_table(figs):
    head = (f'<tr><td width="150" style="padding:0 10px 6px 0;font:600 11px/14px {FONT};color:{MUTED}">Work stream</td>'
            f'<td style="padding:0 0 6px;font:600 11px/14px {FONT};color:{MUTED}">Done, being worked on, not started</td>'
            f'<td width="52" align="right" style="padding:0 0 6px 8px;font:600 11px/14px {FONT};color:{MUTED}">Open</td>'
            f'<td width="52" align="right" style="padding:0 0 6px 8px;font:600 11px/14px {FONT};color:{MUTED}">Done</td>'
            f'<td width="70" align="right" style="padding:0 0 6px 8px;font:600 11px/14px {FONT};color:{MUTED}">Last change'
            f'</td></tr>')
    rows = []
    for f in figs:
        old = f["quiet"] is not None and f["quiet"] > 14 and f["open"]
        cell = f"border-top:1px solid {LINE};padding:9px 0 9px 8px"
        rows.append(
            f'<tr><td width="150" style="padding:9px 10px 9px 0;border-top:1px solid {LINE};font:700 13px/17px {FONT};'
            f'color:{INK}">{esc(f["name"])}<div style="font:400 11px/15px {FONT};color:{MUTED}">'
            f'{esc(STREAM_NOTE.get(f["name"], ""))}</div></td>'
            f'<td style="padding:9px 0;border-top:1px solid {LINE}">'
            f'{stacked([(f["st"][s], STATUS_COL[s]) for s in STATUS_ORDER], 14)}'
            f'<div style="font:400 11px/15px {FONT};color:{MUTED};margin-top:4px">{f["working"]} being worked on, '
            f'{f["open"] - f["working"]} not started</div></td>'
            f'<td align="right" style="{cell};font:800 15px/18px {FONT};color:{INK}">{f["open"]}</td>'
            f'<td align="right" style="{cell};font:800 15px/18px {FONT};color:{GREEN}">{f["pct"]:.0f}%</td>'
            f'<td align="right" style="{cell};font:{"700" if old else "400"} 12px/18px {FONT};'
            f'color:{AMBER if old else INK}">{esc(short_day(f["last"]) or "-")}</td></tr>')
    st = Counter()
    for f in figs:
        st.update(f["st"])
    leg = legend([(STATUS_COL[s], s, st[s]) for s in STATUS_ORDER if st[s]])
    return T(head + "".join(rows)) + f'<div style="padding-top:12px;border-top:1px solid {LINE}">{leg}</div>'


def working_on(ss, limit=3):
    """What each stream is working on: its latest-changed items in progress or in review (go-live ones first)."""
    out = []
    for name, g in ss:
        now = [i for i in g if norm_status(i.get("status")) in ("In Progress", "In Review")]
        now.sort(key=lambda i: last_change([i]), reverse=True)
        now.sort(key=lambda i: i.get("priority") != "P1")
        lines = "".join(
            f'<div style="font:400 13px/19px {FONT};color:{INK};padding:2px 0 2px 12px;text-indent:-12px">&#8226;&nbsp; '
            f'<a href="{esc(item_link(i))}" target="_blank" style="color:{INK};text-decoration:none">'
            f'{esc(re.sub(r"^[A-Z]{2,5}-[0-9]+ ", "", i.get("title", ""))[:120])}</a></div>' for i in now[:limit])
        more = (f'<div style="font:400 11px/16px {FONT};color:{MUTED};padding-left:12px">and {len(now) - limit} more</div>'
                if len(now) > limit else "")
        out.append(f'<tr><td width="150" valign="top" style="padding:9px 10px 9px 0;border-top:1px solid {LINE};'
                   f'font:700 13px/19px {FONT};color:{INK}">{esc(name)}</td><td valign="top" style="padding:7px 0;'
                   f'border-top:1px solid {LINE}">'
                   + (lines + more or f'<div style="font:400 13px/19px {FONT};color:{MUTED}">Nothing marked as in '
                                      f'progress in Jira.</div>') + '</td></tr>')
    return T("".join(out))


def overview_lines(figs):
    """The overview, for the spoken briefing."""
    o, w = sum(f["open"] for f in figs), sum(f["working"] for f in figs)
    return [f"Across all AI and software work, {o} items are open and {w} are being worked on.",
            " ".join(f"{f['name']}: {f['open']} open, {f['pct']:.0f} percent done." for f in figs)]


# ---------------------------------------------------------------------------------------------------------- the email
def build(items, doc, state, reader="", today=None, history=None, reader_full="", audio=None, view="internal",
          soft=(), sdoc=None):
    """audio: (file name, minutes) of the spoken briefing attached to this email, or None. view: the email's view
    (internal / finance), for the briefing's play link. soft, sdoc: the other AI and software tickets (software());
    with them the email is the management overview, without them the Sage X3 email."""
    soft, sdoc = list(soft or []), sdoc or {}
    ss = streams(items, soft, sdoc) if soft else []
    today = today or dt.date.today()
    history = history if history is not None else _read_json("history.json", [])
    jira_url = doc.get("jira_url") or "https://wearesdi.atlassian.net/browse/"
    jira_home = jira_url.rsplit("/browse/", 1)[0] + "/jira/software/projects/SCRUM/boards"
    c = counts(items)
    open_ = [i for i in items if not done(i.get("status"))]
    p1_all = [i for i in items if i.get("priority") == "P1"]
    p1 = [i for i in open_ if i.get("priority") == "P1"]
    qs = [i for i in open_ if i.get("kind") == "Question"]
    pct = 100.0 * c["done"] / c["total"] if c["total"] else 0
    p1_pct = 100.0 * (len(p1_all) - len(p1)) / len(p1_all) if p1_all else 0
    days = (GO_LIVE - today).days
    new, finished, started, other = movements(items, state)
    seen = (state or {}).get("items") or {}
    if any(i["id"] in seen for i in soft):            # the other streams' moves, once an email has remembered them
        for have, more in zip((new, finished, started, other), movements(soft, state)):
            have.extend(more)
    moved = len(new) + len(finished) + len(started) + len(other)
    figs = stream_figures(ss, today)
    all_open, all_total = sum(f["open"] for f in figs), sum(f["total"] for f in figs)
    all_working = sum(f["working"] for f in figs)
    first = not (state or {}).get("items")
    since = (state or {}).get("at", "")
    part = "morning" if dt.datetime.now().hour < 12 else "afternoon"   # 10 Dec: sent at 9am and 5pm
    typed = page_changes(since or (dt.datetime.now() - dt.timedelta(days=1)).isoformat())
    age = {i["id"]: (today - d).days for i in open_ for d in [raised_date(i.get("raised"))] if d}

    hello = f"Good {part}{(' ' + reader) if reader else ''}."
    # ---- header
    when = today.strftime("%A %d %B %Y").replace(" 0", " ")
    count = (f"{days} days to go-live" if days > 1 else "Go-live tomorrow" if days == 1 else
             "Go-live today" if days == 0 else f"Day {-days + 1} after go-live")
    if ss:
        count_gl = count.replace("to go-live", "to Sage X3 go-live")
    pre = f"{c['open']} open · {c['p1_open']} needed for go-live · {moved} moved since the last email · {count}"
    if ss:
        pre = f"{all_open} open across {len(ss)} work streams · {c['p1_open']} needed for Sage X3 go-live · {count_gl}"
    kick = "SDI Intelligence &nbsp;·&nbsp; " + ("AI and software" if ss else "Sage X3 programme")
    line = (f"Here is where all our AI and software work stands this {part}: Sage X3, the new server, estimating, creative "
            f"design, technical design and the SDI apps." if ss else
            f"Here is where every Sage X3 item stands this {part}, what has moved since the last email, and what is "
            f"waiting on whom.")
    pill_1 = count_gl if ss else count
    pill_2 = "of all items done" if ss else "of go-live items done"
    pct_2 = 100.0 * (all_total - all_open) / all_total if ss and all_total else p1_pct
    head = (f'<tr><td bgcolor="{NAVY}" style="background:{NAVY};padding:28px 28px 24px;border-radius:14px 14px 0 0">'
            + T(f'<tr><td style="font:700 12px/16px {FONT};color:#93C5FD;letter-spacing:2px;text-transform:uppercase">'
                f'{kick}</td>'
                f'<td align="right" style="font:600 12px/16px {FONT};color:#CBD5E1">{esc(when)}</td></tr>')
            + f'<div style="font:800 30px/36px {FONT};color:#FFFFFF;margin-top:14px;letter-spacing:-0.5px">'
            f'Daily Tracker</div>'
            f'<div style="font:400 15px/22px {FONT};color:#CBD5E1;margin-top:6px">{esc(hello)} '
            f'{esc(line)}</div>'
            + T(f'<tr><td bgcolor="#13284B" style="background:#13284B;border:1px solid #1E3A66;border-radius:10px;'
                f'padding:10px 16px"><span style="font:800 22px/26px {FONT};color:#FFFFFF">{esc(pill_1.split(" ")[0])}'
                f'</span> <span style="font:600 13px/26px {FONT};color:#93C5FD">{esc(" ".join(pill_1.split(" ")[1:]))}'
                f' &nbsp;·&nbsp; {GO_LIVE.strftime("%d %B %Y").lstrip("0")}</span></td>'
                f'<td width="12"></td><td bgcolor="#13284B" style="background:#13284B;border:1px solid #1E3A66;'
                f'border-radius:10px;padding:10px 16px"><span style="font:800 22px/26px {FONT};color:#FFFFFF">'
                f'{pct_2:.0f}%</span> <span style="font:600 13px/26px {FONT};color:#93C5FD">{pill_2}'
                f'</span></td></tr>', width="auto", extra=";margin-top:18px")
            + f'<div style="padding-top:20px">{button("Open the Tracker  →", PORTAL, BLUE, width=220)}&nbsp;&nbsp;'
            f'{button("🔊 Listen: the last 2 days", LISTEN, "#F5D947", NAVY, width=250)}</div>'
            + (f'<div style="font:400 13px/19px {FONT};color:#CBD5E1;margin-top:12px">&#128264; The spoken briefing is also '
               f'<b style="color:#FFFFFF">attached to this email</b> ({esc(audio[0])}, about {audio[1]} min) - tap it to '
               f'listen on your phone or PC, wherever you are'
               + (f', or <a href="{esc(audio_link(view))}" style="color:#F5D947;font-weight:700">&#9654; play it here</a>'
                  if audio_link(view) else "") + '.</div>' if audio else "")
            + '</td></tr>')

    # ---- things to check (the HR summary's amber bar)
    todo_p1 = [i for i in p1 if norm_status(i.get("status")) == "To Do"]
    blocked = [i for i in open_ if norm_status(i.get("status")) == "Blocked"]
    old_q = [i for i in qs if age.get(i["id"], 0) > 30]
    checks = [(len(todo_p1), "go-live item" + ("s" if len(todo_p1) != 1 else "") + " not started"),
              (len(blocked), "blocked"),
              (len(old_q), "Customer Services question" + ("s" if len(old_q) != 1 else "") + " open over 30 days"),
              (len(new), "new since the last email")]
    checks = [(n, t) for n, t in checks if n]
    alert = ""
    if checks:
        alert = (f'<tr><td style="padding:18px 28px 0">'
                 + T(f'<tr><td bgcolor="#FFF7ED" style="background:#FFF7ED;border:1px solid #FED7AA;border-left:4px '
                     f'solid {AMBER};border-radius:10px;padding:12px 16px;font:400 13px/20px {FONT};color:{INK}">'
                     f'<b style="color:{AMBER}">{sum(n for n, _ in checks)} things to check today</b><br>'
                     + " &nbsp;·&nbsp; ".join(f"<b>{n}</b> {esc(t)}" for n, t in checks) + '</td></tr>')
                 + '</td></tr>')

    # ---- tiles
    tiles = (f'<tr><td bgcolor="{BG}" style="background:{BG};padding:16px 22px 8px">'
             + T('<tr>' + tile(all_open if ss else c["open"], "Open", f"of {all_total if ss else c['total']} items", BLUE)
                 + tile(c["p1_open"], "Needed for go-live", "Sage X3, not done" if ss else "P1, not done", RED)
                 + tile(all_working if ss else c["in_progress"], "Being worked on" if ss else "In progress",
                        "in progress or in review" if ss else "being worked on", AMBER)
                 + tile(moved if not first else "—", "Moved since last email",
                        "new, started or done" if not first else "from the next email", TEAL) + '</tr>')
             + '</td></tr>')

    # ---- status at a glance + go-live readiness + buttons
    st = Counter(norm_status(i.get("status")) for i in items)
    segs = [(st[s], STATUS_COL[s]) for s in STATUS_ORDER]
    leg = legend([(STATUS_COL[s], s, st[s]) for s in STATUS_ORDER if st[s]])
    glance = (card(T(f'<tr><td style="font:700 13px/18px {FONT};color:{INK};padding-bottom:8px">Every item by status'
                       f'</td><td align="right" style="font:800 13px/18px {FONT};color:{GREEN};padding-bottom:8px">'
                       f'{pct:.0f}% done</td></tr><tr><td colspan="2">{stacked(segs, 16)}</td></tr>'
                       f'<tr><td colspan="2" style="padding-top:10px">{leg}</td></tr>'
                       f'<tr><td style="font:700 13px/18px {FONT};color:{INK};padding:14px 0 8px">Go-live items (P1)</td>'
                       f'<td align="right" style="font:800 13px/18px {FONT};color:{INK};padding:14px 0 8px">'
                       f'{len(p1_all) - len(p1)} of {len(p1_all)} done</td></tr>'
                       f'<tr><td colspan="2">{bar(p1_pct, RED, 12, "#F3D5D5")}</td></tr>'), BLUE, PAPER))

    # ---- 14 Dec (James: "better organise and make the e-mail even more professional"): the summary first, in words
    mine = []
    if reader_full:
        rf = reader_full.lower()
        soft_open = [i for i in soft if not done(i.get("status"))]
        mine = sorted([i for i in open_ + soft_open if rf in (i.get("owner") or "").lower()],
                      key=lambda i: ({"P1": 0, "P2": 1}.get(i.get("priority"), 2), bool(i.get("stream")),
                                     -age.get(i["id"], 0)))
    oldest_q = max((age.get(i["id"], 0) for i in qs), default=0)
    pts = []
    if ss:
        slow = [f for f in figs if f["quiet"] is not None and f["quiet"] > 14 and f["open"]]
        pts.append(f"<b>{all_open}</b> of {all_total} items are open across {len(ss)} work streams, and "
                   f"<b>{all_working}</b> are being worked on.")
        if slow:
            pts.append("No change in Jira for over two weeks: "
                       + ", ".join(f"<b>{esc(f['name'])}</b> (since {short_day(f['last'])})" for f in slow) + ".")
    if not first:
        pts.append(f"<b>{len(new)}</b> new, <b>{len(started)}</b> started and <b>{len(finished)}</b> finished since the "
                   f"last email.")
    pts.append(f"<b>{c['p1_open']}</b> {'Sage X3 ' if ss else ''}go-live items still open: <b>{len(todo_p1)}</b> not started"
               + (f", <b>{len(blocked)}</b> blocked" if blocked else "") + f", {count.lower()}.")
    if mine:
        pts.append(f"<b>{len(mine)}</b> item{'s are' if len(mine) != 1 else ' is'} waiting on you - "
                   + ("the most urgent are listed below." if len(mine) > 10 else "listed below."))
    if qs:
        pts.append(f"<b>{len(qs)}</b> Customer Services questions open; the longest has waited <b>{oldest_q}</b> days.")
    pts.append(("Click any item to open it. " if ss else
                "Click an item's title to open it in the Tracker, or its number to open it in Jira. ")
               + (f"&#128264; <b>Listen</b>: the spoken briefing of the last two working days is attached "
                  f"(<b>{esc(audio[0])}</b>)." if audio else
                  f"<a href=\"{esc(LISTEN)}\" style=\"color:{BLUE};font-weight:700;text-decoration:none\">🔊 Listen</a> to "
                  f"the last two working days on your phone or PC."))
    intro = (f'<tr><td style="padding:22px 28px 0">'
             + card(f'<div style="font:700 10px/14px {FONT};color:{BLUE};letter-spacing:1.6px;text-transform:uppercase;'
                    f'margin-bottom:6px">At a glance</div>'
                    + "".join(f'<div style="font:400 14px/21px {FONT};color:{INK};padding:3px 0 3px 14px;'
                              f'text-indent:-14px">&#9656;&nbsp; {x}</div>' for x in pts), BLUE, "#F5F8FF")
             + '</td></tr>')
    mine_sec = (section(f"Waiting on you &nbsp;<span style=\"color:{BLUE}\">{len(mine)}</span>",
                        item_rows([(i, None) for i in mine], jira_url, limit=10),
                        "Items with your name as the owner, go-live items first.", "For you") if mine else "")

    over = ""
    if ss:
        read = str(sdoc.get("jira_read", ""))
        over = (section("Every work stream", overview_table(figs),
                        "Each bar is one stream's items by status. A last change over two weeks old is in amber."
                        + (f" The four other streams are as read from Jira on {short_day(read)}{read[10:]}." if read else ""),
                        "Management overview")
                + section("What each stream is working on", working_on(ss),
                          "The items in progress that changed most recently, go-live ones first.", "Now"))

    # ---- since yesterday
    if first:
        mv = (f'<div style="font:400 13px/19px {FONT};color:{SLATE}">This is the first Tracker email. From the next '
              f'one, this section lists every item added, started or finished since the email before.</div>')
    else:
        mv = item_rows([(i, "new") for i in new] + finished + started + other, jira_url, show_from=True, limit=15)
    if typed:
        people = Counter(x.get("by", "?") for x in typed)
        mv += (f'<div style="font:400 12px/17px {FONT};color:{MUTED};margin-top:10px">Typed on the Tracker page: '
               f'{len(typed)} change{"s" if len(typed) != 1 else ""} by '
               + esc(", ".join(f"{p} ({n})" for p, n in people.most_common(6))) + '.</div>')

    # ---- trend (from the days already sent)
    trend = ""
    hist = [h for h in history if h.get("date", "") < today.isoformat()][-13:] + [dict(date=today.isoformat(), **c)]
    if len(hist) >= 2:
        labs = [dt.date.fromisoformat(h["date"]).strftime("%d %b").lstrip("0") for h in hist]
        trend = section("Open items, day by day", columns([h["open"] for h in hist], labs, BLUE, 90,
                                                          highlight=[BLUE] * (len(hist) - 1) + [NAVY]),
                        f"From {labs[0]} to today: {hist[0]['open']} → {hist[-1]['open']} open "
                        f"({hist[-1]['open'] - hist[0]['open']:+d}).", "Trend")

    # ---- workstreams: stacked by status
    g = defaultdict(Counter)
    for i in items:
        g[i.get("group") or "Other"][norm_status(i.get("status"))] += 1
    ws = []
    for k, cnt in sorted(g.items(), key=lambda kv: -(sum(kv[1].values()) - kv[1]["Done"] - kv[1]["Answered"])):
        tot = sum(cnt.values())
        dn = cnt["Done"] + cnt["Answered"]
        ws.append(f'<tr><td width="180" style="padding:7px 10px 7px 0;border-top:1px solid {LINE};font:600 13px/17px '
                  f'{FONT};color:{INK}">{esc(k)}<div style="font:400 11px/15px {FONT};color:{MUTED}">{tot} item'
                  f'{"s" if tot != 1 else ""} · {cnt["In Progress"]} in progress</div></td>'
                  f'<td style="padding:7px 0;border-top:1px solid {LINE}">'
                  f'{stacked([(cnt[s], STATUS_COL[s]) for s in STATUS_ORDER], 12)}</td>'
                  f'<td width="70" align="right" style="padding:7px 0 7px 8px;border-top:1px solid {LINE};font:800 13px/17px '
                  f'{FONT};color:{INK}">{tot - dn}<span style="font:400 11px/17px {FONT};color:{MUTED}"> open</span></td></tr>')
    workstreams = T("".join(ws)) + f'<div style="padding-top:10px">{leg}</div>'

    # ---- by area (where the open work is)
    ar = defaultdict(Counter)
    for i in open_:
        ar[(i.get("area") or "").strip() or "No area set"][i.get("group") or "Other"] += 1
    area_rows = sorted(ar.items(), key=lambda kv: -sum(kv[1].values()))
    shown = [kv for kv in area_rows if kv[0] != "No area set"][:10]
    areas = hbars([(a, sum(cn.values()), " · ".join(f"{g_} {n}" for g_, n in cn.most_common(2)))
                   for a, cn in shown], TEAL)
    unset = sum(sum(cn.values()) for a, cn in area_rows if a == "No area set")
    area_note = (f"The {len(shown)} areas with the most open items." +
                 (f" {unset} open items have no area set yet." if unset else ""))

    # ---- age of the open items
    buckets = [("0-7", 0, 7), ("8-30", 8, 30), ("31-60", 31, 60), ("61-90", 61, 90), ("90+", 91, 10 ** 6)]
    ages = [sum(1 for v in age.values() if lo <= v <= hi) for _, lo, hi in buckets]
    no_date = len(open_) - len(age)
    ageing = columns(ages, [b[0] + " days" for b in buckets], BLUE, 80,
                     highlight=[TEAL, BLUE, BLUE, AMBER, RED])
    age_note = ("Open items by how long since they were raised; over 60 days in amber and red." +
                (f" {no_date} have no raised date." if no_date else ""))

    # ---- who raised the open items
    def raiser(v):
        """First names, except the two Jameses (Charlotte, 11 Dec): James Gray and James Ryan are kept apart."""
        w = re.split(r"[\s/(,]+", re.split(r"[/(,]", (v or "").strip())[0].strip())
        return " ".join(w[:2]) if w and w[0].lower() == "james" and len(w) > 1 and w[1] else (w[0] if w else "")
    rb = Counter(raiser(i.get("raised_by")) for i in open_)
    no_name = rb.pop("", 0)
    raisers = hbars([(n, v, "") for n, v in rb.most_common(8)], BLUE)
    raised_note = "Open items by the person who raised them." + (f" {no_name} came in with no name recorded." if no_name else "")

    # ---- go-live list, questions, recent
    order = {"Blocked": 0, "In Progress": 1, "In Review": 2, "Open": 3, "To Do": 4}
    p1s = sorted(p1, key=lambda i: (order.get(norm_status(i.get("status")), 5), i.get("group", ""),
                                    i.get("ref") or i["id"]))
    qss = sorted(qs, key=lambda i: -age.get(i["id"], 0))
    wk = (today - dt.timedelta(days=7)).isoformat()
    recent = [i for i in items if max(i.get("changed_at", "")[:10], str(i.get("jira_updated") or "")[:10]) >= wk]
    recent.sort(key=lambda i: max(i.get("changed_at", "")[:10], str(i.get("jira_updated") or "")[:10]), reverse=True)

    body = (
        '<!doctype html><html lang="en" xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">'
        '<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="x-apple-disable-message-reformatting"><title>SDI Daily Tracker</title>'
        '<!--[if mso]><noscript><xml><o:OfficeDocumentSettings><o:PixelsPerInch>96</o:PixelsPerInch>'
        '</o:OfficeDocumentSettings></xml></noscript><![endif]-->'
        f'<style>@media (max-width:620px){{.wrap{{width:100%!important}}.tile{{display:block!important;width:100%!important}}}}'
        f'a{{color:{BLUE}}}</style></head>'
        f'<body style="margin:0;padding:0;background:{BG}">'
        f'<div style="display:none;max-height:0;overflow:hidden;opacity:0">{esc(pre)}</div>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="{BG}" style="background:{BG}">'
        f'<tr><td align="center" style="padding:24px 10px">'
        f'<table role="presentation" class="wrap" width="680" cellpadding="0" cellspacing="0" bgcolor="{PAPER}" '
        f'style="width:680px;max-width:680px;background:{PAPER};border-radius:14px;box-shadow:0 2px 14px rgba(15,23,42,.08)">'
        + head + tiles + intro + over + alert + mine_sec + secure_notice(today)
        + section("Since the last email", mv, "" if first else f"Compared with the email of {esc(since[:16].replace('T', ' '))}.",
                  "What moved")
        + section(f"Needed for go-live &nbsp;<span style=\"color:{RED}\">{len(p1)}</span>",
                  item_rows([(i, None) for i in p1s], jira_url, limit=12),
                  "P1 items not done yet - blocked and in-progress first.", "Go-live")
        + section("Go straight to your screen", screens_block(), "Each link opens that screen in SDI Intelligence.",
                  "SDI Intelligence")
        + section("Sage X3 and the new server at a glance" if ss else "The programme at a glance", glance,
                  "Every item by status, and how far the go-live items have come.", "Progress")
        + trend
        + section("Sage X3, area by area" if ss else "Every workstream", workstreams, "Each bar is a workstream's items by status; open items on the right.",
                  "Progress")
        + section("Where the open work is", areas, area_note, "By area")
        + section("How long items have been open", ageing, age_note, "Age")
        + section("Who raised the open items", raisers, raised_note, "People")
        + section(f"Customer Services questions &nbsp;<span style=\"color:{AMBER}\">{len(qs)}</span>",
                  item_rows([(i, None) for i in qss], jira_url, limit=8), "Open questions, longest waiting first.",
                  "Questions")
        + section("Updated in the last 7 days", item_rows([(i, None) for i in recent], jira_url, limit=8),
                  "Changed in Jira or on the Tracker page.", "Recent")
        + f'<tr><td align="center" style="padding:28px 28px 10px">{button("Open the Tracker  →", PORTAL, BLUE, width=230)}'
        f'&nbsp;&nbsp;{button("🔊 Listen: the last 2 days", LISTEN, "#F5D947", NAVY, width=250)}'
        f'&nbsp;&nbsp;{button("Open Jira", jira_home, NAVY, width=150)}</td></tr>'
        f'<tr><td style="padding:18px 28px 26px;font:400 11px/17px {FONT};color:{MUTED};border-top:1px solid {LINE}">'
        f'Sent at 9am and 5pm every weekday by SDI Intelligence from the Tracker\'s own list (Jira, Customer Services\' questions '
        f'and the data-migration fixes), with what people typed on the Tracker page'
        + (', and from Jira for the other AI and software work. The Tracker page itself is Sage X3 only' if ss else '')
        + f'. An item\'s number opens it in Jira, '
        f'its title opens it in the Tracker. The Tracker opens on the SDI network: '
        f'<a href="{esc(PORTAL)}" style="color:{BLUE}">{esc(PORTAL)}</a>. To be added or taken off this email, email '
        f'James Gray.</td></tr>'
        '</table></td></tr></table></body></html>')
    subject = (f"Daily Tracker: {c['open']} open, {c['p1_open']} for go-live · {count}")
    if ss:
        subject = f"Daily Tracker, AI and software: {all_open} open, {c['p1_open']} for Sage X3 go-live · {count}"
    return subject, body


# ---------------------------------------------------------------------------------------------------------- send
def _env_smtp():
    """SMTP_* with a sign-in (host, user and password): from the environment, else from the first .env file that has all
    three (DIGEST_ENV_FILE first). Only the SMTP_ lines are read; no value is printed. -> (values, where, notes)"""
    keys = ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM")
    complete = lambda v: v.get("SMTP_HOST") and v.get("SMTP_USER") and v.get("SMTP_PASSWORD")
    env = {k: os.environ[k] for k in keys if os.environ.get(k)}
    if complete(env):
        return env, "environment", []
    notes = []
    for f in [x for x in ENV_FILES if x]:
        p = Path(f)
        if not p.exists():
            continue
        vals = {}
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"\s*(?:export\s+)?(SMTP_[A-Z]+)\s*=\s*(.*)\s*$", line)
            if m and m.group(1) in keys:
                vals[m.group(1)] = m.group(2).strip().strip('"').strip("'")
        if complete(vals):
            return vals, str(p), notes
        if vals.get("SMTP_HOST"):
            notes.append(f"{p} has SMTP_HOST but no " + " / ".join(k for k in ("SMTP_USER", "SMTP_PASSWORD") if not vals.get(k)))
    return {}, "", notes


def mail_conf():
    """mail.json if present; else SDI Intelligence's own sender (the portal's Graph route, as the HR morning summary);
    else SMTP with a sign-in. Always sent as SDI Intelligence."""
    f = HOME / "mail.json"
    if f.exists():
        c = json.loads(f.read_text(encoding="utf-8"))
        c.setdefault("from", SENDER)
        c["source"] = str(f)
        return c
    if (BACKEND / "morning_review.py").exists():
        return {"method": "portal", "source": f"{BACKEND} - morning_review.send_via_graph, as the HR morning summary"}
    e, src, notes = _env_smtp()
    if not e:
        raise SystemExit(f"SDI Intelligence's sender isn't at {BACKEND} (set SDI_BACKEND_DIR), and there are no SMTP "
                         "settings with a sign-in (SMTP_HOST, SMTP_USER, SMTP_PASSWORD) in the environment or in "
                         + ", ".join(x for x in ENV_FILES if x) + (". " + "; ".join(notes) if notes else "") + ".")
    return {"method": "smtp", "host": e["SMTP_HOST"], "port": int(e.get("SMTP_PORT") or 587), "starttls": True,
            "user": e.get("SMTP_USER", ""), "password": e.get("SMTP_PASSWORD", ""), "from": SENDER, "source": src}


def _portal(call):
    """Run call(morning_review) inside the portal, as its own scheduled emails do: from the portal's folder, after its
    config has loaded its .env (nothing printed here). The mailbox is SDI_REVIEW_FROM, else SDI Intelligence's."""
    here = os.getcwd()
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    try:
        os.chdir(BACKEND)
        import config  # noqa: F401  - loads the portal's .env
        import morning_review
        if not os.getenv("SDI_REVIEW_FROM", "").strip():
            os.environ["SDI_REVIEW_FROM"] = SENDER_ADDR
        return call(morning_review)
    finally:
        os.chdir(here)


def _graph_send(token, sender, to, subject, body, attachments):
    """Microsoft Graph sendMail with files attached ([(name, content type, bytes)])."""
    msg = {"message": {"subject": subject, "body": {"contentType": "HTML", "content": body},
                       "toRecipients": [{"emailAddress": {"address": to}}],
                       "attachments": [{"@odata.type": "#microsoft.graph.fileAttachment", "name": n, "contentType": ct,
                                        "contentBytes": base64.b64encode(data).decode("ascii")}
                                       for n, ct, data in attachments]},
           "saveToSentItems": True}
    urllib.request.urlopen(urllib.request.Request(
        f"https://graph.microsoft.com/v1.0/users/{urllib.parse.quote(sender)}/sendMail", data=json.dumps(msg).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, method="POST"), timeout=90)


def send_one(conf, to, subject, body, attachments=None):
    """-> "" when sent as asked, or why the attachment couldn't go (the email itself is then sent without it)."""
    if conf.get("method") == "portal" and attachments:
        try:                                          # the portal's own app-only token, its own mailbox
            tok, why = _portal(lambda mr: mr.app_only_token())
            if not tok:
                raise RuntimeError(f"no token: {why}")
            _graph_send(tok, os.getenv("SDI_REVIEW_FROM") or SENDER_ADDR, to, subject, body, attachments)
            return ""
        except Exception as e:                        # noqa: BLE001 - send it as before, without the file
            send_one(conf, to, subject, body)
            return f"sent without the briefing file ({type(e).__name__}: {e})"
    if conf.get("method") == "portal":
        res = _portal(lambda mr: mr.send_via_graph([to], subject, body))
        if not res.get("sent"):
            raise SystemExit(f"Not sent to {to}: {res.get('reason')}")
        return ""
    if conf.get("method", "smtp") == "graph":
        secret = os.environ.get(conf.get("client_secret_env", "SDI_GRAPH_SECRET"), "")
        if not secret:
            raise SystemExit(f"The secret isn't set on this server ({conf.get('client_secret_env')}).")
        tok = urllib.request.urlopen(urllib.request.Request(
            f"https://login.microsoftonline.com/{conf['tenant']}/oauth2/v2.0/token",
            data=urllib.parse.urlencode({"client_id": conf["client_id"], "client_secret": secret,
                                         "scope": "https://graph.microsoft.com/.default",
                                         "grant_type": "client_credentials"}).encode()), timeout=30)
        access = json.loads(tok.read())["access_token"]
        msg = {"message": {"subject": subject, "body": {"contentType": "HTML", "content": body},
                           "toRecipients": [{"emailAddress": {"address": to}}]}, "saveToSentItems": False}
        if attachments:
            msg["message"]["attachments"] = [{"@odata.type": "#microsoft.graph.fileAttachment", "name": n,
                                              "contentType": ct, "contentBytes": base64.b64encode(d).decode("ascii")}
                                             for n, ct, d in attachments]
        urllib.request.urlopen(urllib.request.Request(
            f"https://graph.microsoft.com/v1.0/users/{urllib.parse.quote(conf['sender'])}/sendMail",
            data=json.dumps(msg).encode(), headers={"Authorization": f"Bearer {access}",
                                                    "Content-Type": "application/json"}), timeout=30)
        return ""
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = subject, conf.get("from") or SENDER, to
    m.set_content("The SDI Daily Tracker is an HTML email - open it in Outlook, or open the Tracker: " + PORTAL)
    m.add_alternative(body, subtype="html")
    for n, ct, d in attachments or []:
        m.add_attachment(d, maintype=ct.split("/")[0], subtype=ct.split("/")[1], filename=n)
    with smtplib.SMTP(conf["host"], int(conf.get("port", 587)), timeout=60) as s:
        if conf.get("starttls", True):
            s.starttls()
        pw = conf.get("password") or (os.environ.get(conf["password_env"], "") if conf.get("password_env") else "")
        if conf.get("user") and pw:
            s.login(conf["user"], pw)
        s.send_message(m)
    return ""


def full_name(addr):
    """first.last@ -> "First Last" (for "Waiting on you"); "" when the address isn't first.last."""
    parts = addr.split("@")[0].split(".")
    return " ".join(x[:1].upper() + x[1:] for x in parts) if len(parts) >= 2 and all(x.isalpha() for x in parts) else ""


def first_name(addr):
    n = addr.split("@")[0].split(".")[0]
    return n[:1].upper() + n[1:] if n.isalpha() else ""


def _portal_python():
    """The portal's own Python (its .venv: dotenv, msal, httpx - what the HR summary and the morning review run with),
    or None if this Python can already load the portal, or there's no such venv."""
    try:
        import dotenv, msal, httpx  # noqa: F401,E401
        return None
    except ImportError:
        pass
    for exe in (BACKEND / ".venv" / "Scripts" / "python.exe", BACKEND / ".venv" / "bin" / "python"):
        if exe.exists():
            return exe
    return None


def main(argv=None):
    # 10 Dec: the server's Python 3.10 hasn't the portal's packages (No module named 'dotenv'), so the email runs
    # itself again with the portal's own Python - the one its scheduled emails use. This file needs only the standard
    # library, so it runs the same there.
    if (not (HOME / "mail.json").exists() and (BACKEND / "morning_review.py").exists()
            and os.environ.get("DIGEST_IN_PORTAL_PYTHON") != "1"):
        exe = _portal_python()
        if exe:
            env = dict(os.environ, DIGEST_IN_PORTAL_PYTHON="1")
            return subprocess.call([str(exe), str(Path(__file__).resolve())] + list(sys.argv[1:] if argv is None else argv),
                                   env=env)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("preview")
    p.add_argument("--out", required=True)
    p.add_argument("--tags", default="finance", help="whose view: finance (all), '' (internal), external")
    p.add_argument("--name", default="")
    p.add_argument("--to", default="", help="whose email to preview (their name and 'Waiting on you')")
    s = sp.add_parser("send")
    s.add_argument("--to", help="one address only (a test): today isn't remembered")
    sp.add_parser("check")
    bp = sp.add_parser("briefing", help="print the spoken briefing; --out also reads it into a sound file")
    bp.add_argument("--out", "--wav", dest="wav", default="",
                    help="the sound file to make: .mp3 when lameenc is installed, else .wav (the suffix is set to match)")
    bp.add_argument("--tags", default="")
    a = ap.parse_args(argv)
    doc, items = merged()
    if a.cmd in ("send", "preview"):
        set_outside()                                # the Tracker links: the outside address, when published
    state = _read_json("state.json", {})
    today = dt.date.today()
    sdoc, soft = software()
    inside = lambda tags: [] if "external" in tags else soft     # the other streams stay inside SDI
    if a.cmd == "preview":
        tags = {t for t in a.tags.split(",") if t}
        subject, body = build(visible(items, tags), doc, state, a.name or (first_name(a.to) if a.to else ""), today,
                              reader_full=full_name(a.to) if a.to else "", soft=inside(tags), sdoc=sdoc)
        Path(a.out).write_text(body, encoding="utf-8")
        print(subject)
        print(a.out)
        return 0
    if a.cmd == "briefing":
        lines = briefing_lines(visible(items, {t for t in a.tags.split(",") if t}), today)
        print("\n".join(lines))
        print(f"-- {len(lines)} lines, about {minutes(lines)} min")
        print("Voice: " + voice_info())
        if a.wav:
            wav, note = speak_wav(lines, Path(a.wav))
            print(f"{wav} ({wav.stat().st_size:,} bytes; {note})" if wav else f"Not attachable: {note}")
        return 0
    if a.cmd == "check":
        r = recipients()
        print(f"Items: {ITEMS} ({len(items)}); page edits: {RUNS}; this email's folder: {HOME}")
        print(f"The other AI and software work: {SOFTWARE} ({len(soft)} tickets"
              + (f", read from Jira {sdoc.get('jira_read')})" if soft else "; not there - the email is Sage X3 only)"))
        print(f"Recipients ({len(r)}): " + ", ".join(f"{x}{' [' + ','.join(sorted(t)) + ']' if t else ''}" for x, t in r))
        try:
            mc = mail_conf()
            if mc.get("method") == "portal":
                tok, why = _portal(lambda mr: mr.app_only_token())
                print(f"Mail: SDI Intelligence's own sender (Microsoft Graph) as {os.getenv('SDI_REVIEW_FROM')}; "
                      f"token: {'OK' if tok else 'NOT GOT - ' + str(why)}; from {mc['source']}")
                raise StopIteration
            pw = mc.get("password") or (os.environ.get(mc["password_env"], "") if mc.get("password_env") else "")
            print(f"Mail: {mc.get('method', 'smtp')} as {mc.get('from') or mc.get('sender')}; signs in as "
                  f"{mc.get('user') or mc.get('client_id') or '(nobody)'}; password set: {bool(pw)}; settings from "
                  f"{mc.get('source')}")
        except StopIteration:
            pass
        except SystemExit as e:
            print(f"Mail: NOT SET - {e}")
        print("Voice: " + voice_info())
        print("Tracker links: " + (f"{set_outside()} - the outside address (phones anywhere, after Microsoft sign-in)"
                                   if set_outside() else f"{PORTAL_BASE} - the office address (nothing published outside)"))
        print("Last sent: " + (state.get("at") or "never") + f"; days in the trend: {len(_read_json('history.json', []))}")
        return 0
    conf = mail_conf()
    targets = [(a.to, {"finance"})] if a.to else recipients()
    if not targets:
        raise SystemExit(f"Nobody to send to - add an address to {HOME / 'recipients.txt'}")
    HOME.mkdir(parents=True, exist_ok=True)
    audio = {}                                        # 14 Dec: the spoken briefing, made once per view
    for to, tags in targets:
        view = visible(items, tags)
        k = tuple(sorted(tags))
        if k not in audio:
            lines = briefing_lines(view, today, max_new=5, max_up=6)   # about 2 minutes
            if inside(tags):
                lines[1:1] = overview_lines(stream_figures(streams(view, soft, sdoc), today)) + ["Now Sage X3 in detail."]
            wav, note = speak_wav(lines, HOME / f"briefing_{'_'.join(k) or 'internal'}.mp3")
            name = f"SDI Tracker briefing - {today:%a} {today.day} {today:%b}{wav.suffix if wav else '.mp3'}"
            audio[k] = ((name, minutes(lines), wav.read_bytes(),
                         "audio/mpeg" if wav and wav.suffix == ".mp3" else "audio/wav") if wav else None, note)
            print(f"briefing ({'/'.join(k) or 'internal'}): " + (f"{name}, {len(audio[k][0][2]):,} bytes; {note}" if wav
                                                                 else f"not attached - {note}"))
        a_file, a_note = audio[k]
        subject, body = build(view, doc, state, first_name(to), today, reader_full=full_name(to),
                              audio=(a_file[0], a_file[1]) if a_file else None, view="_".join(k) or "internal",
                              soft=inside(tags), sdoc=sdoc)
        miss = send_one(conf, to, subject, body, [(a_file[0], a_file[3], a_file[2])] if a_file else None)
        with open(HOME / "sent.log", "a", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now().isoformat(timespec='seconds')}\t{to}\t{subject}"
                    + (f"\t{miss}" if miss else ("\twith the briefing" if a_file else f"\tno briefing: {a_note}")) + "\n")
        print(f"sent to {to}: {subject}" + (f" - {miss}" if miss else ""))
    if not a.to:
        remember(items, today, soft, sdoc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
