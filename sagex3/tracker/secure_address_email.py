"""The SDI Intelligence email to its users about the move to a secure (https) address - sent by SDI Intelligence itself,
like the Tracker email (SCRUM-410, 11 Dec 2026).

James, 11 Dec: "I like the links to all the other services ... Good to know is good. We should add this to the html e-mail
content but we need an e-mail auto sent out from SDIIntelligence."

Every link opens the address users have today (tracker_digest.PORTAL_BASE, http://10.0.0.5:8071): it works on every PC now,
and once the front door's step 2 runs it forwards to https://sdi-app01.sdi.local:8443 on the same screen, so the links
never break. One email per person, greeting them by first name; signed by James; sent as SDI Intelligence through the
Tracker email's own sender (Microsoft Graph).

    python secure_address_email.py preview --out move.html      the email as a file, nothing sent
    python secure_address_email.py send --to someone@...        one address (a test)
    python secure_address_email.py send                         everyone in recipients.txt (one email each)

Recipients: C:\\ProgramData\\SDI\\portal_notice\\recipients.txt, one address per line (# for notes). Every send is
logged in sent.log beside it. Nobody is sent it twice unless --again is given.
"""
import argparse
import datetime as dt
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path(os.getenv("PORTAL_NOTICE_HOME", r"C:\ProgramData\SDI\portal_notice"))
NEW = "https://sdi-app01.sdi.local:8443"
SUBJECT = "SDI Intelligence is getting a secure address - nothing for you to change"


def _digest():
    spec = importlib.util.spec_from_file_location("tracker_digest", HERE / "tracker_digest.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def build(T, name=""):
    F, INK, MUTED, LINE, BLUE, GREEN, AMBER, RED = T.FONT, T.INK, T.MUTED, T.LINE, T.BLUE, T.GREEN, T.AMBER, T.RED
    old = getattr(T, "OLD_BASE", T.PORTAL_BASE)          # 14 Dec: the emails' own links are on the new address now
    p = lambda text, size=15, color=INK, margin="0 0 14px": (
        f'<p style="margin:{margin};font:400 {size}px/1.55 {F};color:{color}">{text}</p>')
    tag = lambda text, bg, fg: (f'<span style="display:inline-block;background:{bg};color:{fg};font:700 11px/1 {F};'
                                f'letter-spacing:.04em;padding:5px 8px;border-radius:999px;text-transform:uppercase">{text}</span>')

    def step(n, title, body, colour):
        return (f'<tr><td valign="top" style="padding:0 0 14px 0;width:46px">'
                f'<table role="presentation" cellspacing="0" cellpadding="0" border="0"><tr><td width="34" height="34" '
                f'align="center" bgcolor="{colour}" style="background:{colour};border-radius:17px;font:700 15px/34px {F};'
                f'color:#FFFFFF">{n}</td></tr></table></td><td valign="top" style="padding:2px 0 14px 0">'
                f'<div style="font:700 15px/1.4 {F};color:{INK}">{title}</div>'
                f'<div style="font:400 14px/1.55 {F};color:{MUTED};margin-top:2px">{body}</div></td></tr>')

    def faq(q, a):
        return (f'<tr><td style="padding:12px 0;border-top:1px solid {LINE}"><div style="font:700 14px/1.4 {F};'
                f'color:{INK}">{q}</div><div style="font:400 14px/1.55 {F};color:{MUTED};margin-top:3px">{a}</div></td></tr>')

    def box(label, address, badge, border, bg, colour):
        return (f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" '
                f'style="border:1px solid {border};border-radius:10px;background:{bg}"><tr><td style="padding:16px 18px">'
                f'<div style="font:700 11px/1 {F};letter-spacing:.1em;color:{colour};text-transform:uppercase;'
                f'margin-bottom:10px">{label}</div><div style="font:600 14px/1.4 Consolas,\'Courier New\',monospace;'
                f'color:{INK}">{address}</div><div style="margin-top:10px">{badge}</div></td></tr></table>')

    hello = f"Hi {T.esc(name)}," if name else "Hi,"
    body = f"""<!doctype html><html><head><meta charset="utf-8"><title>{T.esc(SUBJECT)}</title></head>
<body style="margin:0;padding:0;background:{T.BG}">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" bgcolor="{T.BG}" style="background:{T.BG}">
<tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="680" cellspacing="0" cellpadding="0" border="0" style="width:680px;max-width:100%">
<tr><td bgcolor="{T.NAVY}" style="background:{T.NAVY};border-radius:14px 14px 0 0;padding:30px 34px 28px">
  <div style="font:700 12px/1 {F};letter-spacing:.14em;color:#93A4C3;text-transform:uppercase">SDI Intelligence &nbsp;&middot;&nbsp; IT update</div>
  <div style="font:800 30px/1.2 {F};color:#FFFFFF;margin:14px 0 10px">A secure address for<br>SDI Intelligence</div>
  <div style="font:400 16px/1.5 {F};color:#C9D4E8">The padlock is coming to every screen. Nothing else changes, and your
  links and bookmarks keep working.</div>
</td></tr>
<tr><td height="5" bgcolor="#F5C518" style="background:#F5C518;font-size:0;line-height:0">&nbsp;</td></tr>
<tr><td bgcolor="#FFFFFF" style="background:#FFFFFF;padding:30px 34px 8px">
  {p(hello)}
  {p("SDI Intelligence is moving to a secure <b>https</b> address. Everything on its screens &ndash; orders, prices, "
     "stock, invoices &ndash; will travel encrypted between your PC and the server, and your browser will stop showing "
     "<b>&ldquo;Not secure&rdquo;</b> beside the address.")}
  {p("The screens, the data and the way you use them stay exactly the same. <b>You don't need to do anything today</b>: "
     "the links in this email work on every PC now, and will carry on working after the move.", margin="0 0 22px")}
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0"><tr>
    <td valign="top" width="50%" style="padding:0 6px 0 0">{box("Today", T.esc(old), tag("Not secure", "#FDE2E2", RED),
                                                                 LINE, "#F8FAFC", MUTED)}</td>
    <td valign="top" width="50%" style="padding:0 0 0 6px">{box("New, secure", "https://<wbr>sdi&#8209;app01.sdi.local:8443",
                                                                 tag("&#128274; Secure", "#D7F5E1", GREEN), "#BBE5C8",
                                                                 "#F0FBF4", GREEN)}</td>
  </tr></table>
  <div style="height:26px;line-height:26px;font-size:0">&nbsp;</div>
  <div style="font:800 19px/1.3 {F};color:{INK};margin:0 0 14px">What happens next</div>
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
    {step(1, "Today: nothing to do", "Keep using SDI Intelligence as you do now, or use the links below. They work on every PC.", BLUE)}
    {step(2, "Today and tomorrow: your PC updates itself",
          "A small Windows update lets your PC trust the new address. It arrives on its own within a couple of hours, "
          "or straight away when you restart your PC.", GREEN)}
    {step(3, "Next week: the old address forwards you",
          "Your usual link and bookmarks will take you to the secure address automatically, on the same screen. "
          "Nothing breaks. When you see the padlock, save the new address as your bookmark.", AMBER)}
  </table>
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin:10px 0 28px">
    <tr><td align="center">{T.button("Open SDI Intelligence  →", old + "/", BLUE, width=280)}</td></tr>
  </table>
  <div style="font:800 19px/1.3 {F};color:{INK};margin:0 0 4px">Go straight to your screen</div>
  {p("Each link opens that screen directly.", size=14, color=MUTED, margin="0 0 8px")}
</td></tr>
<tr><td bgcolor="#FFFFFF" style="background:#FFFFFF;padding:0 29px 18px">{T.screens_block(old)}</td></tr>
<tr><td bgcolor="#FFFFFF" style="background:#FFFFFF;padding:10px 34px 26px">
  <div style="font:800 19px/1.3 {F};color:{INK};margin:0 0 6px">Good to know</div>
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
    {faq("I see &ldquo;Your connection isn&rsquo;t private&rdquo;.",
         "Your PC hasn't had the update yet. Restart it, or use the links in this email for now. "
         "<b>Please don't click past the warning.</b>")}
    {faq("Will anything look or work differently?", "No. It's the same portal with the same screens and data, all from Sage X3 as now.")}
    {faq("My zoom or layout has gone back to normal.",
         "Your browser sees the secure address as a new site, so it forgets those choices once. Set them again and they'll stay.")}
    {faq("What about the emails from SDI Intelligence?",
         "The Tracker and Customer Services emails carry the same links and move over with everything else.")}
  </table>
</td></tr>
<tr><td bgcolor="#FFFFFF" style="background:#FFFFFF;border-radius:0 0 14px 14px;padding:0 34px 30px">
  {p("If anything looks wrong, or you're not sure, let James Gray know.", margin="6px 0 14px")}
  {p("Thanks,<br><b>James Gray</b><br><span style='color:" + MUTED + "'>AI and Systems Controller</span>", margin="0")}
</td></tr>
<tr><td align="center" style="padding:16px 10px 0;font:400 12px/1.5 {F};color:#8A94A6">
  Sent by SDI Intelligence for James Gray &nbsp;&middot;&nbsp; {T.esc(old)}
</td></tr>
</table></td></tr></table></body></html>"""
    return SUBJECT, body


def recipients():
    f = HOME / "recipients.txt"
    if not f.exists():
        return []
    out = []
    for line in f.read_text(encoding="utf-8").splitlines():
        a = line.split("#", 1)[0].strip().split(",")[0].strip()
        if "@" in a and a.lower() not in {x.lower() for x in out}:
            out.append(a)
    return out


def already_sent():
    f = HOME / "sent.log"
    if not f.exists():
        return set()
    return {ln.split("\t")[1].strip().lower() for ln in f.read_text(encoding="utf-8").splitlines() if ln.count("\t") >= 1}


def main(argv=None):
    T = _digest()
    if (T.BACKEND / "morning_review.py").exists() and os.environ.get("DIGEST_IN_PORTAL_PYTHON") != "1":
        exe = T._portal_python()
        if exe:
            env = dict(os.environ, DIGEST_IN_PORTAL_PYTHON="1")
            return subprocess.call([str(exe), str(Path(__file__).resolve())] + list(sys.argv[1:] if argv is None else argv),
                                   env=env)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["preview", "send"])
    ap.add_argument("--out")
    ap.add_argument("--to", help="one address only (a test)")
    ap.add_argument("--again", action="store_true", help="also those already sent it")
    a = ap.parse_args(argv)
    if a.cmd == "preview":
        subject, body = build(T, "James")
        out = Path(a.out or "secure_address_email.html")
        out.write_text(body, encoding="utf-8")
        print(subject)
        print(out)
        return 0
    targets = [a.to] if a.to else recipients()
    if not targets:
        raise SystemExit(f"Nobody to send to - add addresses to {HOME / 'recipients.txt'} (one per line)")
    if not a.to and not a.again:
        done = already_sent()
        skipped = [x for x in targets if x.lower() in done]
        targets = [x for x in targets if x.lower() not in done]
        if skipped:
            print(f"Already sent ({len(skipped)}), skipped: {', '.join(skipped)}")
    conf = T.mail_conf()
    HOME.mkdir(parents=True, exist_ok=True)
    for to in targets:
        subject, body = build(T, T.first_name(to))
        T.send_one(conf, to, subject, body)
        if not a.to:
            with open(HOME / "sent.log", "a", encoding="utf-8") as f:
                f.write(f"{dt.datetime.now().isoformat(timespec='seconds')}\t{to}\t{subject}\n")
        print(f"sent to {to}")
    print(f"Done: {len(targets)} sent.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
