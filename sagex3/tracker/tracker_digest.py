"""The Tracker's daily email: where the Sage X3 programme stands, what moved since yesterday, and buttons back to the
Tracker (10 Dec 2026).

James (10 Dec): "a daily job to send out an e-mail just to me for now, but for us to be able to add people as we go ...
very professional ... with links / buttons back to the tracker site page".

    python tracker_digest.py preview --out <file.html>     build today's email as a file; nothing is sent or saved
    python tracker_digest.py send                           send it to everyone in recipients.txt, then remember today
    python tracker_digest.py send --to name@wearesdi.com  one address only (a test); today isn't remembered
    python tracker_digest.py check                          say what's set up (recipients, mail settings), send nothing

What it reads - the same list the Tracker page shows:
  TRACKER_ITEMS   the item list (default C:\\SDI_X3\\repo\\sagex3\\tracker\\tracker_items.json)
  TRACKER_RUNS    what people typed on the page (edits.json, changes.jsonl; default ~\\SDI_X3_runs\\tracker)
  DIGEST_HOME     this email's own folder (default C:\\ProgramData\\SDI\\tracker_digest):
                    recipients.txt  one address per line - add a line to add a person (see below)
                    mail.json       how to send (below) - kept on the server, never in git
                    state.json      each item's status at the last send, so the next email can say what moved
                    sent.log        one line per email sent
recipients.txt, one per line, '#' for a comment. Tags after a comma:
    name@wearesdi.com, finance        finance: also sees the finance-only items
    name@acuity24.com, external          external: no SDI-only or finance-only items (Acuity's view)
Each person gets their own email (nobody sees the other addresses).

mail.json - Microsoft 365, either of:
    {"method": "smtp", "host": "smtp.office365.com", "port": 587, "starttls": true,
     "user": "portal@wearesdi.com", "password_env": "SDI_MAIL_PASSWORD", "from": "SDI Portal <portal@wearesdi.com>"}
    {"method": "graph", "tenant": "<tenant id>", "client_id": "<app id>", "client_secret_env": "SDI_GRAPH_SECRET",
     "sender": "portal@wearesdi.com"}
The password / secret is read from the named environment variable on the server (setx /M ...), never from a file in
git. An internal relay without a password: {"method": "smtp", "host": "<relay>", "port": 25, "from": "..."}.

Read-only on the Tracker, Jira and Sage X3: it reads two files and sends an email.
"""
import argparse
import datetime as dt
import html
import json
import os
import smtplib
import sys
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from email.message import EmailMessage
from pathlib import Path

ITEMS = Path(os.getenv("TRACKER_ITEMS", r"C:\SDI_X3\repo\sagex3\tracker\tracker_items.json"))
RUNS = Path(os.getenv("TRACKER_RUNS", str(Path.home() / "SDI_X3_runs" / "tracker")))
HOME = Path(os.getenv("DIGEST_HOME", r"C:\ProgramData\SDI\tracker_digest"))
PORTAL = os.getenv("TRACKER_URL", "http://10.0.0.5:8071/#tracker")
GO_LIVE = dt.date.fromisoformat(os.getenv("GO_LIVE", "2027-01-04"))
EDITABLE = ("status", "priority", "owner", "next_action", "answer", "notes")

# colours: one palette, email-safe (no CSS variables; Outlook reads bgcolor and inline styles)
NAVY, INK, MUTED, LINE, PAPER, BG = "#0B1A33", "#0F172A", "#5B6472", "#E3E8EF", "#FFFFFF", "#EEF2F7"
BLUE, GREEN, AMBER, RED, SLATE, TEAL = "#2563EB", "#15803D", "#B45309", "#B91C1C", "#475569", "#0E7490"
PILL = {"done": (GREEN, "#DCFCE7"), "answered": (GREEN, "#DCFCE7"), "in progress": (BLUE, "#DBEAFE"),
        "in review": (AMBER, "#FEF3C7"), "blocked": (RED, "#FEE2E2"), "open": (SLATE, "#E2E8F0"),
        "to do": (SLATE, "#E2E8F0")}
FONT = "'Segoe UI', Calibri, Arial, Helvetica, sans-serif"


def done(s):
    return str(s or "").strip().lower() in ("done", "answered")


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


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


def page_changes(since):
    """What people changed on the Tracker page since a moment (changes.jsonl): [(at, by, ref, field, old, new)]."""
    out, f = [], RUNS / "changes.jsonl"
    if not f.exists():
        return out
    for line in f.read_text(encoding="utf-8").splitlines():
        try:
            c = json.loads(line)
        except ValueError:
            continue
        if since and c.get("at", "") <= since:
            continue
        out.append(c)
    return out


def recipients():
    """[(address, {tags})] from recipients.txt."""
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
    """Finance-only items for 'finance' readers; nothing SDI-only or finance-only for 'external' readers."""
    if "external" in tags:
        return [i for i in items if not i.get("finance_only") and not i.get("sdi_only")]
    if "finance" not in tags:
        return [i for i in items if not i.get("finance_only")]
    return items


def load_state():
    try:
        return json.loads((HOME / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(items):
    HOME.mkdir(parents=True, exist_ok=True)
    st = {"at": dt.datetime.now().isoformat(timespec="seconds"),
          "items": {i["id"]: {"status": i.get("status", ""), "title": i.get("title", "")} for i in items}}
    tmp = HOME / "state.json.tmp"
    tmp.write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(HOME / "state.json")


def movements(items, state):
    """Since the last email: new items, finished, started, other status changes."""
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


# ---------------------------------------------------------------------------------------------------------- HTML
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


def bar(pct, color=GREEN, height=8, back=LINE):
    pct = max(0, min(100, round(pct)))
    if pct == 0:
        return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                f'<td height="{height}" bgcolor="{back}" style="background:{back};border-radius:4px;font-size:0;'
                f'line-height:0">&nbsp;</td></tr></table>')
    rest = f'<td width="{100 - pct}%" bgcolor="{back}" style="background:{back};font-size:0;line-height:0">&nbsp;</td>' \
        if pct < 100 else ""
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-radius:4px;'
            f'overflow:hidden"><tr><td width="{pct}%" height="{height}" bgcolor="{color}" style="background:{color};'
            f'font-size:0;line-height:0">&nbsp;</td>{rest}</tr></table>')


def tile(value, label, sub, color):
    return (f'<td class="tile" width="25%" valign="top" style="padding:6px">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="{PAPER}" '
            f'style="background:{PAPER};border:1px solid {LINE};border-radius:12px;border-top:4px solid {color}">'
            f'<tr><td style="padding:14px 14px 12px">'
            f'<div style="font:800 30px/34px {FONT};color:{INK};letter-spacing:-0.5px">{esc(value)}</div>'
            f'<div style="font:700 12px/16px {FONT};color:{INK};margin-top:4px">{esc(label)}</div>'
            f'<div style="font:400 11px/15px {FONT};color:{MUTED};margin-top:2px">{esc(sub)}</div>'
            f'</td></tr></table></td>')


def section(title, body, note=""):
    n = f'<div style="font:400 12px/17px {FONT};color:{MUTED};margin:2px 0 0">{note}</div>' if note else ""
    return (f'<tr><td style="padding:22px 28px 6px"><div style="font:800 16px/22px {FONT};color:{INK}">{title}</div>{n}'
            f'</td></tr><tr><td style="padding:6px 28px 4px">{body}</td></tr>')


def item_rows(rows, jira_url, show_from=False, limit=12):
    """rows: [(item, previous status or None)] -> a table."""
    if not rows:
        return f'<div style="font:400 13px/19px {FONT};color:{MUTED}">Nothing here today.</div>'
    out = [f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse">']
    for n, (i, prev) in enumerate(rows[:limit]):
        ref = i.get("ref") or i["id"]
        key = i.get("jira") if i.get("jira") and i.get("jira") == i.get("id") else ""
        link = (f'<a href="{esc(jira_url + key)}" target="_blank" style="color:{BLUE};text-decoration:none;'
                f'font-weight:600">{esc(key)}</a>') if key else f'<span style="color:{MUTED}">{esc(i["id"])}</span>'
        frm = (f'<span style="color:{MUTED};font:400 11px/16px {FONT}">{esc(prev or "new")} &rarr;</span> '
               if show_from else "")
        who = " · ".join(x for x in (i.get("owner") or "", i.get("raised_by") and f"raised by {i['raised_by']}") if x)
        nxt = i.get("next_action") or ""
        bg = "#FAFBFD" if n % 2 else PAPER
        out.append(
            f'<tr><td bgcolor="{bg}" style="background:{bg};padding:10px 12px;border-bottom:1px solid {LINE}">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td valign="top" style="font:600 13px/19px {FONT};color:{INK}">{esc(i.get("title", ""))}'
            f'<div style="font:400 11px/16px {FONT};color:{MUTED};margin-top:3px">{link} &nbsp;·&nbsp; {esc(ref)}'
            f' &nbsp;·&nbsp; {esc(i.get("group", ""))}{(" &nbsp;·&nbsp; " + esc(who)) if who else ""}</div>'
            + (f'<div style="font:400 12px/17px {FONT};color:{SLATE};margin-top:4px">Next: {esc(nxt[:180])}</div>' if nxt else "")
            + f'</td><td valign="top" align="right" width="150" style="padding-left:10px">{frm}{pill(i.get("status"))}</td>'
            f'</tr></table></td></tr>')
    if len(rows) > limit:
        out.append(f'<tr><td style="padding:8px 12px;font:400 12px/17px {FONT};color:{MUTED}">… and '
                   f'{len(rows) - limit} more on the Tracker.</td></tr>')
    out.append("</table>")
    return "".join(out)


def build(items, doc, state, reader="", today=None):
    today = today or dt.date.today()
    jira_url = doc.get("jira_url") or "https://wearesdi.atlassian.net/browse/"
    total = len(items)
    n_done = sum(1 for i in items if done(i.get("status")))
    n_prog = sum(1 for i in items if not done(i.get("status")) and "progress" in str(i.get("status")).lower())
    open_ = [i for i in items if not done(i.get("status"))]
    p1 = [i for i in open_ if i.get("priority") == "P1"]
    qs = [i for i in open_ if i.get("kind") == "Question"]
    pct = 100.0 * n_done / total if total else 0
    days = (GO_LIVE - today).days
    new, finished, started, other = movements(items, state)
    moved = len(new) + len(finished) + len(started) + len(other)
    first = not (state or {}).get("items")
    since = (state or {}).get("at", "")
    typed = page_changes(since) if since else page_changes((dt.datetime.now() - dt.timedelta(days=1)).isoformat())

    # ---- header
    when = today.strftime("%A %d %B %Y").replace(" 0", " ")
    count = (f"{days} days to go-live" if days > 1 else "Go-live tomorrow" if days == 1 else
             "Go-live today" if days == 0 else f"Day {-days + 1} after go-live")
    pre = (f"{len(open_)} open · {len(p1)} needed for go-live · {moved} moved since yesterday · {count}")
    head = (f'<tr><td bgcolor="{NAVY}" style="background:{NAVY};padding:28px 28px 24px;border-radius:14px 14px 0 0">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td style="font:700 12px/16px {FONT};color:#93C5FD;letter-spacing:2px;text-transform:uppercase">'
            f'we.are.sdi &nbsp;·&nbsp; Sage X3 programme</td>'
            f'<td align="right" style="font:600 12px/16px {FONT};color:#CBD5E1">{esc(when)}</td></tr></table>'
            f'<div style="font:800 30px/36px {FONT};color:#FFFFFF;margin-top:14px;letter-spacing:-0.5px">'
            f'Daily Tracker</div>'
            f'<div style="font:400 15px/22px {FONT};color:#CBD5E1;margin-top:6px">Where every Sage X3 item stands this '
            f'morning, and what moved since yesterday.</div>'
            f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin-top:18px"><tr>'
            f'<td bgcolor="#13284B" style="background:#13284B;border:1px solid #1E3A66;border-radius:10px;'
            f'padding:10px 16px"><span style="font:800 22px/26px {FONT};color:#FFFFFF">{esc(count.split(" ")[0])}'
            f'</span> <span style="font:600 13px/26px {FONT};color:#93C5FD">'
            f'{esc(" ".join(count.split(" ")[1:]))} &nbsp;·&nbsp; {GO_LIVE.strftime("%d %B %Y").lstrip("0")}</span></td>'
            f'</tr></table></td></tr>')

    # ---- tiles + progress
    tiles = (f'<tr><td bgcolor="{BG}" style="background:{BG};padding:16px 22px 4px">'
             f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
             + tile(len(open_), "Open", f"of {total} items", BLUE)
             + tile(len(p1), "Needed for go-live", "P1, not done", RED)
             + tile(n_prog, "In progress", "being worked on", AMBER)
             + tile(moved if not first else "—", "Moved since yesterday", "new, started or done" if not first else
                    "from tomorrow", TEAL)
             + '</tr></table></td></tr>'
             f'<tr><td bgcolor="{BG}" style="background:{BG};padding:6px 28px 22px">'
             f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
             f'<td style="font:700 12px/18px {FONT};color:{INK}">Overall: {n_done} of {total} done or answered</td>'
             f'<td align="right" style="font:800 12px/18px {FONT};color:{GREEN}">{pct:.0f}%</td></tr>'
             f'<tr><td colspan="2" style="padding-top:6px">{bar(pct, GREEN, 10, "#D7DEE8")}</td></tr></table>'
             f'<div style="text-align:center;padding-top:20px">{button("Open the Tracker  →", PORTAL, BLUE)}'
             f'&nbsp;&nbsp;{button("Open Jira", jira_url.rsplit("/browse/", 1)[0] + "/jira/software/projects/SCRUM/boards", NAVY, width=150)}</div>'
             f'</td></tr>')

    # ---- since yesterday
    if first:
        mv = (f'<div style="font:400 13px/19px {FONT};color:{SLATE}">This is the first daily email. From tomorrow '
              f'this section lists every item that was added, started or finished since the email before.</div>')
    else:
        rows = [(i, "new") for i in new] + finished + started + other
        mv = item_rows(rows, jira_url, show_from=True, limit=15)
    if typed:
        people = Counter(c.get("by", "?") for c in typed)
        mv += (f'<div style="font:400 12px/17px {FONT};color:{MUTED};margin-top:10px">Typed on the Tracker page: '
               f'{len(typed)} change{"s" if len(typed) != 1 else ""} by '
               + esc(", ".join(f"{p} ({n})" for p, n in people.most_common(6))) + '.</div>')

    # ---- go-live critical and questions
    order = {"Blocked": 0, "In Progress": 1, "In Review": 2, "Open": 3, "To Do": 4}
    p1s = sorted(p1, key=lambda i: (order.get(i.get("status"), 5), i.get("group", ""), i.get("ref") or i["id"]))
    qss = sorted(qs, key=lambda i: (i.get("raised") or "", i.get("ref") or i["id"]))

    # ---- workstreams
    g = defaultdict(lambda: [0, 0, 0])
    for i in items:
        k = i.get("group") or "Other"
        g[k][0] += 1
        if done(i.get("status")):
            g[k][1] += 1
        elif "progress" in str(i.get("status")).lower():
            g[k][2] += 1
    ws = [f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse">'
          f'<tr><td style="font:700 11px/16px {FONT};color:{MUTED};padding:0 0 6px;text-transform:uppercase;'
          f'letter-spacing:1px">Workstream</td><td align="right" style="font:700 11px/16px {FONT};color:{MUTED};'
          f'padding:0 8px 6px;text-transform:uppercase;letter-spacing:1px">Open</td><td width="38%" '
          f'style="font:700 11px/16px {FONT};color:{MUTED};padding:0 0 6px;text-transform:uppercase;letter-spacing:1px">'
          f'Done</td></tr>']
    for k, (t, d_, p_) in sorted(g.items(), key=lambda kv: -(kv[1][0] - kv[1][1])):
        ws.append(f'<tr><td style="font:600 13px/18px {FONT};color:{INK};padding:7px 0;border-top:1px solid {LINE}">'
                  f'{esc(k)}<div style="font:400 11px/15px {FONT};color:{MUTED}">{t} item{"s" if t != 1 else ""} · {p_} in progress</div></td>'
                  f'<td align="right" style="font:800 15px/18px {FONT};color:{INK};padding:7px 8px;border-top:1px solid '
                  f'{LINE}">{t - d_}</td><td style="padding:7px 0;border-top:1px solid {LINE}">'
                  f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td>'
                  f'{bar(100.0 * d_ / t if t else 0, GREEN, 8)}</td><td width="44" align="right" '
                  f'style="font:700 11px/14px {FONT};color:{MUTED}">{(100.0 * d_ / t if t else 0):.0f}%</td></tr></table>'
                  f'</td></tr>')
    ws.append("</table>")

    # ---- recently updated (typed on the page, or updated in Jira) in the last 7 days
    wk = (today - dt.timedelta(days=7)).isoformat()
    recent = [i for i in items if max(i.get("changed_at", "")[:10], str(i.get("jira_updated") or "")[:10]) >= wk]
    recent.sort(key=lambda i: max(i.get("changed_at", "")[:10], str(i.get("jira_updated") or "")[:10]), reverse=True)

    hello = f"Good morning{(' ' + reader) if reader else ''},"
    intro = (f'<tr><td style="padding:24px 28px 0;font:400 15px/23px {FONT};color:{INK}">{esc(hello)}<br>'
             f'Here is the Sage X3 Tracker this morning: <b>{len(open_)}</b> items open, <b>{len(p1)}</b> of them '
             f'needed for go-live, and <b>{len(qs)}</b> Customer Services questions waiting for an answer. '
             f'Click any Jira number to open it, or the button to work in the Tracker.</td></tr>')

    body = (
        f'<!doctype html><html lang="en" xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">'
        f'<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="x-apple-disable-message-reformatting"><title>SDI Daily Tracker</title>'
        f'<!--[if mso]><noscript><xml><o:OfficeDocumentSettings><o:PixelsPerInch>96</o:PixelsPerInch>'
        f'</o:OfficeDocumentSettings></xml></noscript><![endif]-->'
        f'<style>@media (max-width:620px){{.wrap{{width:100%!important}}.tile{{display:block!important;width:100%!important}}}}'
        f'a{{color:{BLUE}}}</style></head>'
        f'<body style="margin:0;padding:0;background:{BG}">'
        f'<div style="display:none;max-height:0;overflow:hidden;opacity:0">{esc(pre)}</div>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="{BG}" style="background:{BG}">'
        f'<tr><td align="center" style="padding:24px 10px">'
        f'<table role="presentation" class="wrap" width="680" cellpadding="0" cellspacing="0" bgcolor="{PAPER}" '
        f'style="width:680px;max-width:680px;background:{PAPER};border-radius:14px;box-shadow:0 2px 14px rgba(15,23,42,.08)">'
        + head + tiles + intro
        + section("Since yesterday", mv, "" if first else f"Compared with the email of {esc(since[:16].replace('T', ' '))}.")
        + section(f"Needed for go-live &nbsp;<span style=\"color:{RED}\">{len(p1)}</span>",
                  item_rows([(i, None) for i in p1s], jira_url, limit=12),
                  "P1 items not done yet - blocked and in-progress first.")
        + section(f"Customer Services questions &nbsp;<span style=\"color:{AMBER}\">{len(qs)}</span>",
                  item_rows([(i, None) for i in qss], jira_url, limit=8), "Open questions, oldest first.")
        + section("Every workstream", "".join(ws), "Open items and how much of each is done.")
        + section("Updated in the last 7 days", item_rows([(i, None) for i in recent], jira_url, limit=10),
                  "Changed in Jira or on the Tracker page.")
        + f'<tr><td align="center" style="padding:26px 28px 8px">{button("Open the Tracker  →", PORTAL, BLUE, width=260)}</td></tr>'
        f'<tr><td style="padding:18px 28px 26px;font:400 11px/17px {FONT};color:{MUTED};border-top:1px solid {LINE}">'
        f'Sent every morning by the SDI portal from the Tracker\'s own list (Jira, Customer Services\' questions and the '
        f'data-migration fixes), with what people typed on the Tracker page. The Tracker opens on the SDI network: '
        f'<a href="{esc(PORTAL)}" style="color:{BLUE}">{esc(PORTAL)}</a>. To be added or taken off this email, reply to '
        f'James Gray.</td></tr>'
        f'</table></td></tr></table></body></html>')
    subject = (f"SDI Daily Tracker · {today.strftime('%a %d %b').replace(' 0', ' ')} · {len(open_)} open · "
               f"{len(p1)} for go-live · {count}")
    return subject, body


# ---------------------------------------------------------------------------------------------------------- send
def mail_conf():
    f = HOME / "mail.json"
    if not f.exists():
        raise SystemExit(f"No {f} - how to send isn't set up yet (see the top of this file).")
    return json.loads(f.read_text(encoding="utf-8"))


def send_one(conf, to, subject, body):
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
        req = urllib.request.Request(
            f"https://graph.microsoft.com/v1.0/users/{urllib.parse.quote(conf['sender'])}/sendMail",
            data=json.dumps(msg).encode(), headers={"Authorization": f"Bearer {access}",
                                                    "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=30)
        return
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = subject, conf.get("from") or conf.get("user"), to
    m.set_content("The SDI Daily Tracker is an HTML email - open it in Outlook, or open the Tracker: " + PORTAL)
    m.add_alternative(body, subtype="html")
    with smtplib.SMTP(conf["host"], int(conf.get("port", 587)), timeout=60) as s:
        if conf.get("starttls", int(conf.get("port", 587)) == 587):
            s.starttls()
        if conf.get("user"):
            pw = os.environ.get(conf.get("password_env", "SDI_MAIL_PASSWORD"), "")
            if not pw:
                raise SystemExit(f"The password isn't set on this server ({conf.get('password_env')}).")
            s.login(conf["user"], pw)
        s.send_message(m)


def first_name(addr):
    n = addr.split("@")[0].split(".")[0]
    return n[:1].upper() + n[1:] if n.isalpha() else ""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("preview")
    p.add_argument("--out", required=True)
    p.add_argument("--tags", default="finance", help="whose view: finance (all), '' (internal), external")
    s = sp.add_parser("send")
    s.add_argument("--to", help="one address only (a test): today isn't remembered")
    sp.add_parser("check")
    a = ap.parse_args(argv)
    doc, items = merged()
    state = load_state()
    if a.cmd == "preview":
        tags = {t for t in a.tags.split(",") if t}
        subject, body = build(visible(items, tags), doc, state, "")
        Path(a.out).write_text(body, encoding="utf-8")
        print(subject)
        print(a.out)
        return 0
    if a.cmd == "check":
        r = recipients()
        print(f"Items: {ITEMS} ({len(items)}); page edits: {RUNS}; this email's folder: {HOME}")
        print(f"Recipients ({len(r)}): " + ", ".join(f"{x}{' [' + ','.join(sorted(t)) + ']' if t else ''}" for x, t in r))
        print("Mail settings: " + ("set (" + mail_conf().get("method", "smtp") + ")" if (HOME / "mail.json").exists()
                                   else "NOT SET - mail.json"))
        print("Last sent: " + (state.get("at") or "never"))
        return 0
    conf = mail_conf()
    targets = [(a.to, {"finance"})] if a.to else recipients()
    if not targets:
        raise SystemExit(f"Nobody to send to - add an address to {HOME / 'recipients.txt'}")
    HOME.mkdir(parents=True, exist_ok=True)
    for to, tags in targets:
        subject, body = build(visible(items, tags), doc, state, first_name(to))
        send_one(conf, to, subject, body)
        with open(HOME / "sent.log", "a", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now().isoformat(timespec='seconds')}\t{to}\t{subject}\n")
        print(f"sent to {to}: {subject}")
    if not a.to:
        save_state(items)
    return 0


if __name__ == "__main__":
    sys.exit(main())
