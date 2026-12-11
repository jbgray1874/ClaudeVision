"""Makes SDI_Intelligence_secure_address_email.html: James's email to the portal's users about the move to the secure
(https) address (SCRUM-410). 11 Dec 2026.

James, 11 Dec: "a MUCH better write up ... with the button working and pointing to the old link."

Every button opens the OLD address (http://10.0.0.5:8071/#<screen>): it works on every PC today, and once the front door's
step 2 runs (setup_https_front_door.ps1 -Forward) it forwards each visit to https://sdi-app01.sdi.local:8443, the same
screen - so the buttons never break and need no change later.

Built for pasting into Outlook: tables, inline styles, buttons as coloured table cells with a link (they survive a paste,
unlike VML). Open the .html in Edge, Ctrl+A, Ctrl+C, then paste into a new Outlook email. Outlook adds the signature.

    python make_secure_address_email.py [out.html]
"""
import html
import sys
from pathlib import Path

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("SDI_Intelligence_secure_address_email.html")
OLD = "http://10.0.0.5:8071"
NEW = "https://sdi-app01.sdi.local:8443"
SUBJECT = "SDI Intelligence is getting a secure address - nothing for you to change"

NAVY, INK, MUTED, LINE, PAPER, BG = "#0B1A33", "#0F172A", "#5B6472", "#E3E8EF", "#FFFFFF", "#EEF2F7"
BLUE, GREEN, RED, AMBER, YELLOW = "#2563EB", "#15803D", "#B91C1C", "#B45309", "#F5C518"
FONT = "'Segoe UI', Calibri, Arial, Helvetica, sans-serif"
esc = html.escape

SCREENS = [
    ("Live Orders", "liveorders", "The production board: works orders, materials, capacity"),
    ("Prototype Orders", "protoorders", "Every prototype job, by project"),
    ("SDI Sage X3 Search", "x3search", "Parts, BOMs, routes, orders and invoices"),
    ("Customer Services", "csorders", "Outstanding orders, ready to ship, order checks"),
    ("Estimate → Sage X3", "estx3", "Estimates into parts, BOMs and routes"),
    ("Commercial Invoices", "comminv", "Export paperwork from Sage X3"),
    ("Daily Sales", "dailysales", "The daily sales and invoice report"),
    ("Regional Revenue", "regrevenue", "Revenue by where the product comes from"),
    ("Purchase Invoice Match", "pinvmatch", "Supplier invoices against what was received"),
    ("Tracker", "tracker", "Every Sage X3 item and where it stands"),
]


def p(text, size=15, color=INK, margin="0 0 14px", weight=400):
    return f'<p style="margin:{margin};font:{weight} {size}px/1.55 {FONT};color:{color}">{text}</p>'


def button(label, url, bg=BLUE, size=15, pad="13px 28px"):
    """A coloured table cell holding a link: survives being pasted into Outlook."""
    return (f'<table role="presentation" cellspacing="0" cellpadding="0" border="0" style="border-collapse:separate">'
            f'<tr><td bgcolor="{bg}" style="background:{bg};border-radius:8px">'
            f'<a href="{esc(url)}" target="_blank" style="display:inline-block;padding:{pad};font:700 {size}px/1.2 {FONT};'
            f'color:#FFFFFF;text-decoration:none;border-radius:8px">{esc(label)}</a></td></tr></table>')


def tag(text, bg, fg="#FFFFFF"):
    return (f'<span style="display:inline-block;background:{bg};color:{fg};font:700 11px/1 {FONT};letter-spacing:.04em;'
            f'padding:5px 8px;border-radius:999px;text-transform:uppercase">{text}</span>')


def step(n, title, body, colour):
    return (f'<tr><td valign="top" style="padding:0 0 14px 0;width:46px">'
            f'<table role="presentation" cellspacing="0" cellpadding="0" border="0"><tr>'
            f'<td width="34" height="34" align="center" bgcolor="{colour}" style="background:{colour};border-radius:17px;'
            f'font:700 15px/34px {FONT};color:#FFFFFF">{n}</td></tr></table></td>'
            f'<td valign="top" style="padding:2px 0 14px 0">'
            f'<div style="font:700 15px/1.4 {FONT};color:{INK}">{title}</div>'
            f'<div style="font:400 14px/1.55 {FONT};color:{MUTED};margin-top:2px">{body}</div></td></tr>')


def screen_cell(label, view, blurb):
    return (f'<td valign="top" width="50%" style="padding:6px">'
            f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
            f'style="border:1px solid {LINE};border-radius:10px;background:{PAPER}"><tr>'
            f'<td style="padding:14px 16px">'
            f'<a href="{esc(OLD)}/#{view}" target="_blank" style="font:700 15px/1.3 {FONT};color:{BLUE};'
            f'text-decoration:none">{esc(label)} →</a>'
            f'<div style="font:400 13px/1.45 {FONT};color:{MUTED};margin-top:4px">{esc(blurb)}</div></td></tr></table></td>')


def faq(q, a):
    return (f'<tr><td style="padding:12px 0;border-top:1px solid {LINE}">'
            f'<div style="font:700 14px/1.4 {FONT};color:{INK}">{q}</div>'
            f'<div style="font:400 14px/1.55 {FONT};color:{MUTED};margin-top:3px">{a}</div></td></tr>')


rows = []
for i in range(0, len(SCREENS), 2):
    pair = SCREENS[i:i + 2]
    rows.append("<tr>" + "".join(screen_cell(*s) for s in pair) + ("<td width='50%'></td>" if len(pair) < 2 else "")
                + "</tr>")

body = f"""<!doctype html><html><head><meta charset="utf-8"><title>{esc(SUBJECT)}</title></head>
<body style="margin:0;padding:0;background:{BG}">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" bgcolor="{BG}" style="background:{BG}">
<tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="680" cellspacing="0" cellpadding="0" border="0" style="width:680px;max-width:100%">

<tr><td bgcolor="{NAVY}" style="background:{NAVY};border-radius:14px 14px 0 0;padding:30px 34px 28px">
  <div style="font:700 12px/1 {FONT};letter-spacing:.14em;color:#93A4C3;text-transform:uppercase">SDI Intelligence &nbsp;·&nbsp; IT update</div>
  <div style="font:800 30px/1.2 {FONT};color:#FFFFFF;margin:14px 0 10px">A secure address for<br>SDI Intelligence</div>
  <div style="font:400 16px/1.5 {FONT};color:#C9D4E8">The padlock is coming to every screen. Nothing else changes, and your
  links and bookmarks keep working.</div>
</td></tr>
<tr><td height="5" bgcolor="{YELLOW}" style="background:{YELLOW};font-size:0;line-height:0">&nbsp;</td></tr>

<tr><td bgcolor="{PAPER}" style="background:{PAPER};padding:30px 34px 8px">
  {p("Hi all,")}
  {p("SDI Intelligence is moving to a secure <b>https</b> address. Everything on its screens &ndash; orders, prices, "
     "stock, invoices &ndash; will travel encrypted between your PC and the server, and your browser will stop showing "
     "<b>&ldquo;Not secure&rdquo;</b> beside the address.")}
  {p("The screens, the data and the way you use them stay exactly the same. <b>You don't need to do anything today</b>: "
     "the buttons in this email work on every PC now, and will carry on working after the move.", margin="0 0 22px")}

  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="border-collapse:separate">
  <tr>
    <td valign="top" width="50%" style="padding:0 6px 0 0">
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
             style="border:1px solid {LINE};border-radius:10px;background:#F8FAFC"><tr><td style="padding:16px 18px">
        <div style="font:700 11px/1 {FONT};letter-spacing:.1em;color:{MUTED};text-transform:uppercase;margin-bottom:10px">Today</div>
        <div style="font:600 14px/1.4 Consolas,'Courier New',monospace;color:{INK}">{OLD}</div>
        <div style="margin-top:10px">{tag("Not secure", "#FDE2E2", RED)}</div>
      </td></tr></table>
    </td>
    <td valign="top" width="50%" style="padding:0 0 0 6px">
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"
             style="border:1px solid #BBE5C8;border-radius:10px;background:#F0FBF4"><tr><td style="padding:16px 18px">
        <div style="font:700 11px/1 {FONT};letter-spacing:.1em;color:{GREEN};text-transform:uppercase;margin-bottom:10px">New, secure</div>
        <div style="font:600 14px/1.4 Consolas,'Courier New',monospace;color:{INK}">https://<wbr>sdi&#8209;app01.sdi.local:8443</div>
        <div style="margin-top:10px">{tag("&#128274; Secure", "#D7F5E1", GREEN)}</div>
      </td></tr></table>
    </td>
  </tr></table>

  <div style="height:26px;line-height:26px;font-size:0">&nbsp;</div>
  <div style="font:800 19px/1.3 {FONT};color:{INK};margin:0 0 14px">What happens next</div>
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
    {step(1, "Today: nothing to do", "Keep using SDI Intelligence as you do now, or use the buttons below. They work on every PC.", BLUE)}
    {step(2, "Today and tomorrow: your PC updates itself",
           "A small Windows update lets your PC trust the new address. It arrives on its own within a couple of hours, "
           "or straight away when you restart your PC.", GREEN)}
    {step(3, "Next week: the old address forwards you",
           "Your usual link and bookmarks will take you to the secure address automatically, on the same screen. "
           "Nothing breaks. When you see the padlock, save the new address as your bookmark.", AMBER)}
  </table>

  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin:10px 0 28px">
    <tr><td align="center">{button("Open SDI Intelligence  →", OLD + "/", size=16, pad="15px 34px")}</td></tr>
  </table>

  <div style="font:800 19px/1.3 {FONT};color:{INK};margin:0 0 4px">Go straight to your screen</div>
  {p("Each button opens the screen directly.", size=14, color=MUTED, margin="0 0 8px")}
</td></tr>

<tr><td bgcolor="{PAPER}" style="background:{PAPER};padding:0 28px 18px">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">{''.join(rows)}</table>
</td></tr>

<tr><td bgcolor="{PAPER}" style="background:{PAPER};padding:10px 34px 26px">
  <div style="font:800 19px/1.3 {FONT};color:{INK};margin:0 0 6px">Good to know</div>
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
    {faq("I see &ldquo;Your connection isn&rsquo;t private&rdquo;.",
         "Your PC hasn't had the update yet. Restart it, or use the buttons in this email for now. "
         "<b>Please don't click past the warning.</b>")}
    {faq("Will anything look or work differently?",
         "No. It's the same portal with the same screens and data, all from Sage X3 as now.")}
    {faq("My zoom or layout has gone back to normal.",
         "Your browser sees the secure address as a new site, so it forgets those choices once. Set them again and "
         "they'll stay.")}
    {faq("What about the emails from SDI Intelligence?",
         "The Tracker and Customer Services emails keep working the same way and move over with everything else.")}
  </table>
</td></tr>

<tr><td bgcolor="{PAPER}" style="background:{PAPER};border-radius:0 0 14px 14px;padding:0 34px 30px">
  {p("If anything looks wrong, or you're not sure, just reply to this email.", margin="6px 0 14px")}
  {p("Thanks,<br>James", margin="0")}
</td></tr>

<tr><td align="center" style="padding:16px 10px 0;font:400 12px/1.5 {FONT};color:#8A94A6">
  SDI Intelligence &nbsp;·&nbsp; AI and Systems
</td></tr>
</table></td></tr></table>
</body></html>
"""
OUT.write_text(body, encoding="utf-8")
print(f"Subject: {SUBJECT}")
print(OUT)
