"""Invoice emails - Customer Services Sage X3 (14 Dec 2026, CSQ-37; James: "Build the invoice emails for customer services").

After invoicing, each customer gets ONE email with all their invoices waiting, attached as Sage X3's own invoice PDFs
(the legal documents - nothing is re-drawn here), sent to the customer's invoice address and logged.

    1. The team saves the invoice PDFs Sage X3 prints, and drops them on the ✉ Invoice emails tab (or into the
       environment's inbox folder on the server). Each PDF is matched to its Sage X3 invoice by the invoice number in
       its file name (Sage X3's own invoice list, as last read).
    2. The tab groups the waiting invoices by customer, with the invoice date, the customer's reference and the amount
       from Sage X3, and the customer's invoice email address(es) - kept here, set once per customer.
    3. Send: one email per customer, the PDFs attached, through SDI Intelligence's Microsoft 365 sender (Graph, as the
       Tracker and morning emails). Sent PDFs move to sent/<date>; every email is logged.

TEST MODE until the server says otherwise: every email goes to the internal address the person gives (it must be
@wearesdi.com), marked TEST with the customer address it would have gone to. To customers only when INV_MAIL_LIVE=1
AND INV_MAIL_REPLY_TO is set on the server (so a customer's reply reaches a person, not the sender's mailbox).
"""
import base64
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from prototype_orders import exports_root, g, newest, rows_of  # noqa: E402

GETS = ("list", "history", "pdf", "status")
POSTS = ("upload", "address", "send", "remove", "read")
INV_HOME = Path(os.environ.get("INV_MAIL_HOME", r"C:\ProgramData\SDI\cs\invoice_mail"))
LIVE = os.environ.get("INV_MAIL_LIVE", "") == "1"
REPLY_TO = os.environ.get("INV_MAIL_REPLY_TO", "").strip()
SENDER = (os.environ.get("INV_MAIL_FROM") or os.environ.get("SDI_REVIEW_FROM") or "sdi-intelligence@wearesdi.com").strip()
COPY_TO = os.environ.get("INV_MAIL_CC", "").strip()               # optional: a copy of every email, for the record
INTERNAL = os.environ.get("INV_MAIL_INTERNAL_DOMAIN", "wearesdi.com").lower()
COMPANY = os.environ.get("INV_MAIL_COMPANY", "SDI Displays Limited")
MAX_MB = 10
from x3_envs import NAMES as ENV_NAMES  # noqa: E402  (23 Dec: live too, once it's set up)
EMAIL = re.compile(r"^[^@\s;,]+@[^@\s;,]+\.[^@\s;,]+$")
_lock = threading.Lock()


class MailError(ValueError):
    """A reason something can't go ahead - shown to the person as it is."""


def _env(env):
    return env if env in ENV_NAMES else "uat"


def _norm(s):
    return re.sub(r"[^0-9A-Z]", "", str(s or "").upper())


def _jload(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:                                    # noqa: BLE001 - nothing yet
        return default


def _jsave(p, data):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(p)


def inbox(env):
    return INV_HOME / env / "inbox"


def _addresses(env):
    return _jload(INV_HOME / f"addresses_{env}.json", {})


def _sent_ids(env):
    out = {}
    f = INV_HOME / f"sent_{env}.jsonl"
    if f.exists():
        for ln in f.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            if e.get("ok"):
                for i in e.get("invoices", []):
                    out[i] = e
    return out


def split_addresses(s):
    return [a.strip() for a in re.split(r"[;,\s]+", str(s or "")) if a.strip()]


# ------------------------------------------------------------------ Sage X3's invoices
def invoices(env):
    """Sage X3's sales invoices (and credit notes), as last read: id -> what the email shows."""
    f = newest(exports_root(env), "sales_invoices")
    cf = newest(exports_root(env), "customers")
    names = {str(g(r, "_id", "code")).strip(): str(g(r, "companyName1") or "").strip() for r in (rows_of(cf) if cf else [])}
    out = {}
    for r in rows_of(f) if f else []:
        i = str(r.get("id") or "").strip()
        if not i:
            continue
        cust = str(g(r, "billToCustomer._id") or g(r, "soldToCustomer._id") or "").strip()
        credit = str(r.get("debitOrCredit") or "") == "-1" or "credit" in str(r.get("category") or "").lower()
        amt = r.get("totalAmountExcludingTax")
        out[i] = dict(id=i, customer=cust, name=names.get(cust, ""), date=str(r.get("invoiceDate") or "")[:10],
                      ref=str(r.get("customerSourceDocument") or "").strip(), currency=str(g(r, "currency.code") or ""),
                      amount=float(amt) if amt not in (None, "") else None, credit=credit)
    return out, (f.parent.name if f else "")


def which_invoice(name, known):
    """The Sage X3 invoice a PDF is, from the invoice number in its file name - the longest that fits, one only."""
    n = _norm(Path(name).stem)
    hits = sorted((i for i in known if _norm(i) and _norm(i) in n), key=lambda i: -len(_norm(i)))
    if not hits:
        return None
    best = [i for i in hits if len(_norm(i)) == len(_norm(hits[0]))]
    return best[0] if len(best) == 1 else None


# ------------------------------------------------------------------ the tab's list
def get_list(env="uat", **_):
    env = _env(env)
    known, day = invoices(env)
    addr, sent = _addresses(env), _sent_ids(env)
    groups, unknown = {}, []
    for f in sorted(inbox(env).glob("*.pdf")) if inbox(env).exists() else []:
        inv = which_invoice(f.name, known)
        row = dict(file=f.name, size=f.stat().st_size,
                   added=dt.datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec="minutes"))
        if not inv:
            unknown.append(dict(row, why="no Sage X3 invoice number in the file name" + ("" if known else
                                                                                         " (invoices not read yet)")))
            continue
        k = known[inv]
        s = sent.get(inv)
        row.update(invoice=inv, date=k["date"], ref=k["ref"], currency=k["currency"], amount=k["amount"],
                   credit=k["credit"], sent_before=f"{s['at'][:16].replace('T', ' ')} to {s['to']}" if s else "")
        g_ = groups.setdefault(k["customer"], dict(customer=k["customer"], name=k["name"], invoices=[],
                                                   to=(addr.get(k["customer"]) or {}).get("to", "")))
        g_["invoices"].append(row)
    for g_ in groups.values():
        g_["ready"] = bool(split_addresses(g_["to"])) and all(EMAIL.match(a) for a in split_addresses(g_["to"]))
        g_["why"] = "" if g_["ready"] else ("no invoice email address yet" if not g_["to"] else "an address isn't valid")
    return dict(groups=sorted(groups.values(), key=lambda x: x["customer"]), unknown=unknown, invoices_read=day,
                live=LIVE and bool(REPLY_TO), sender=SENDER, reply_to=REPLY_TO,
                mode=("LIVE - emails go to customers" if LIVE and REPLY_TO else
                      "TEST - emails go to the internal address you give, not to customers"))


def get_status(env="uat", **_):
    env = _env(env)
    return dict(read=_jload(INV_HOME / f"read_{env}.json", {}), live=LIVE and bool(REPLY_TO), sender=SENDER,
                reply_to=REPLY_TO, invoices_read=invoices(env)[1])


def get_history(env="uat", **_):
    env = _env(env)
    f = INV_HOME / f"all_sends_{env}.jsonl"           # every send, test and failed ones included
    rows = []
    for ln in (f.read_text(encoding="utf-8").splitlines() if f.exists() else []):
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        rows.append({k: e.get(k) for k in ("at", "by", "customer", "name", "to", "invoices", "ok", "test", "error")})
    return dict(rows=rows[::-1][:300])


def get_pdf(env="uat", name="", **_):
    f = inbox(_env(env)) / Path(str(name)).name
    if not f.exists() or f.suffix.lower() != ".pdf":
        raise MailError("That PDF isn't waiting any more.")
    return ("pdf", f.read_bytes())


# ------------------------------------------------------------------ changes on the tab
def _body(body):
    try:
        return json.loads(body or b"{}")
    except ValueError:
        raise MailError("Nothing sent.")


def post_upload(env="uat", body=b"", **_):
    env = _env(env)
    d = _body(body)
    saved, refused = [], []
    inbox(env).mkdir(parents=True, exist_ok=True)
    for x in d.get("files") or []:
        name = re.sub(r"[^\w .()+-]", "_", Path(str(x.get("name") or "")).name)[:150]
        try:
            data = base64.b64decode(x.get("file") or "")
        except Exception:                                # noqa: BLE001
            data = b""
        if not name.lower().endswith(".pdf") or not data.startswith(b"%PDF"):
            refused.append(f"{name or '(no name)'}: not a PDF")
        elif len(data) > MAX_MB * 1_000_000:
            refused.append(f"{name}: over {MAX_MB} MB")
        else:
            (inbox(env) / name).write_bytes(data)
            saved.append(name)
    return dict(saved=saved, refused=refused)


def post_remove(env="uat", body=b"", **_):
    env = _env(env)
    f = inbox(env) / Path(str(_body(body).get("name") or "")).name
    if not f.exists():
        raise MailError("That PDF isn't waiting any more.")
    gone = INV_HOME / env / "removed"
    gone.mkdir(parents=True, exist_ok=True)
    f.replace(gone / f"{dt.datetime.now():%Y%m%d-%H%M%S}_{f.name}")      # kept, never deleted
    return dict(ok=True)


def post_address(env="uat", body=b"", **_):
    env = _env(env)
    d = _body(body)
    cust, by = str(d.get("customer") or "").strip().upper(), " ".join(str(d.get("by") or "").split())[:60]
    to = "; ".join(split_addresses(d.get("to")))
    if not cust:
        raise MailError("Say which customer.")
    if not by:
        raise MailError("Say who you are - your name is asked once on each PC.")
    bad = [a for a in split_addresses(to) if not EMAIL.match(a)]
    if bad:
        raise MailError(f"Not an email address: {', '.join(bad)}")
    with _lock:
        allc = _addresses(env)
        allc[cust] = dict(to=to, by=by, at=dt.datetime.now().isoformat(timespec="seconds"))
        _jsave(INV_HOME / f"addresses_{env}.json", allc)
    return dict(ok=True, customer=cust, to=to)


def email_html(name, rows, test_for=""):
    """The email the customer gets: a short covering note and the list of what's attached."""
    e = html.escape
    money = lambda r: (f"{e(r['currency'])} {r['amount']:,.2f}" if r.get("amount") is not None else "")   # noqa: E731
    trs = "".join(f"<tr><td style='padding:6px 10px;border-bottom:1px solid #e5e7eb'>{e(r['invoice'])}"
                  f"{' (credit note)' if r.get('credit') else ''}</td>"
                  f"<td style='padding:6px 10px;border-bottom:1px solid #e5e7eb'>{e(r['date'][8:10] + '/' + r['date'][5:7] + '/' + r['date'][:4]) if r.get('date') else ''}</td>"
                  f"<td style='padding:6px 10px;border-bottom:1px solid #e5e7eb'>{e(r.get('ref') or '')}</td>"
                  f"<td style='padding:6px 10px;border-bottom:1px solid #e5e7eb;text-align:right'>{money(r)}</td></tr>"
                  for r in rows)
    test = (f"<p style='background:#fef3c7;border-left:4px solid #f59e0b;padding:8px 12px;font:600 13px Arial'>TEST - "
            f"this would have gone to {e(test_for)}</p>") if test_for else ""
    many = len(rows) > 1
    return (f"<div style='font:14px/1.5 Arial,Helvetica,sans-serif;color:#111827;max-width:640px'>{test}"
            f"<p>Dear {e(name) or 'Customer'},</p>"
            f"<p>Please find attached {'your invoices' if many else 'your invoice'} from {e(COMPANY)}:</p>"
            f"<table cellspacing='0' cellpadding='0' style='border-collapse:collapse;font:14px Arial'>"
            f"<tr><th align='left' style='padding:6px 10px;border-bottom:2px solid #111827'>Invoice</th>"
            f"<th align='left' style='padding:6px 10px;border-bottom:2px solid #111827'>Date</th>"
            f"<th align='left' style='padding:6px 10px;border-bottom:2px solid #111827'>Your reference</th>"
            f"<th align='right' style='padding:6px 10px;border-bottom:2px solid #111827'>Amount (excl. VAT)</th></tr>"
            f"{trs}</table>"
            f"<p>If you have any questions, please reply to this email.</p>"
            f"<p>Kind regards,<br>Customer Services<br>{e(COMPANY)}</p></div>")


def _graph_send(to, subject, body, files):
    """Microsoft Graph sendMail from SDI Intelligence's sender, the PDFs attached (the portal's own app-only token)."""
    import urllib.parse
    import urllib.request
    import morning_review                                # the portal's mail helper (loaded in the portal)
    tok, why = morning_review.app_only_token()
    if not tok:
        raise RuntimeError(f"no Microsoft 365 token: {why}")
    msg = {"subject": subject, "body": {"contentType": "HTML", "content": body},
           "toRecipients": [{"emailAddress": {"address": a}} for a in to],
           "attachments": [{"@odata.type": "#microsoft.graph.fileAttachment", "name": n, "contentType": "application/pdf",
                            "contentBytes": base64.b64encode(data).decode("ascii")} for n, data in files]}
    if REPLY_TO and LIVE:
        msg["replyTo"] = [{"emailAddress": {"address": a}} for a in split_addresses(REPLY_TO)]
    if COPY_TO and LIVE:
        msg["bccRecipients"] = [{"emailAddress": {"address": a}} for a in split_addresses(COPY_TO)]
    urllib.request.urlopen(urllib.request.Request(
        f"https://graph.microsoft.com/v1.0/users/{urllib.parse.quote(SENDER)}/sendMail",
        data=json.dumps({"message": msg, "saveToSentItems": True}).encode(),
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}, method="POST"), timeout=120)


def post_send(env="uat", body=b"", **_):
    """Send the waiting invoices: one email per customer asked for. Test mode unless the server says live."""
    env = _env(env)
    d = _body(body)
    by = " ".join(str(d.get("by") or "").split())[:60]
    want = [str(c).strip().upper() for c in d.get("customers") or [] if str(c).strip()]
    live = LIVE and bool(REPLY_TO)
    test_to = str(d.get("test_to") or "").strip()
    if not by:
        raise MailError("Say who you are - your name is asked once on each PC.")
    if not want:
        raise MailError("Say which customers to send to.")
    if not live and not (EMAIL.match(test_to) and test_to.lower().endswith("@" + INTERNAL)):
        raise MailError(f"Test mode: give your own @{INTERNAL} address - every email goes there, not to the customer.")
    if str(d.get("confirm") or "").strip() != str(len(want)):
        raise MailError(f"Type {len(want)} (the number of customers) to confirm.")
    results = []
    with _lock:
        lst = {x["customer"]: x for x in get_list(env)["groups"]}
        for c in want:
            grp = lst.get(c)
            if not grp:
                results.append(dict(customer=c, ok=False, why="nothing waiting for this customer"))
                continue
            if not grp["ready"]:
                results.append(dict(customer=c, ok=False, why=grp["why"]))
                continue
            to_cust = split_addresses(grp["to"])
            to = to_cust if live else [test_to]
            files = [(r["file"], (inbox(env) / r["file"]).read_bytes()) for r in grp["invoices"]]
            many = len(files) > 1
            subject = (("" if live else "TEST - ") + f"{'Invoices' if many else 'Invoice'} from {COMPANY}: "
                       + ", ".join(r["invoice"] for r in grp["invoices"]))
            html_body = email_html(grp["name"] or grp["customer"], grp["invoices"], "" if live else "; ".join(to_cust))
            at = dt.datetime.now().isoformat(timespec="seconds")
            try:
                _graph_send(to, subject, html_body, files)
                ok, err = True, ""
            except Exception as e:                       # noqa: BLE001 - shown and logged; the PDFs stay waiting
                ok, err = False, f"{type(e).__name__}: {str(e)[:300]}"
            entry = dict(at=at, by=by, env=env, customer=c, name=grp["name"], to="; ".join(to),
                         customer_to="; ".join(to_cust), test=not live, ok=ok, error=err,
                         invoices=[r["invoice"] for r in grp["invoices"]], files=[r["file"] for r in grp["invoices"]])
            INV_HOME.mkdir(parents=True, exist_ok=True)
            if live and ok:                              # only a live send counts as the customer's copy
                with open(INV_HOME / f"sent_{env}.jsonl", "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(entry) + "\n")
            with open(INV_HOME / f"all_sends_{env}.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")
            if ok and live:                              # sent to the customer: the PDFs leave the inbox
                done = INV_HOME / env / "sent" / at[:10]
                done.mkdir(parents=True, exist_ok=True)
                for r in grp["invoices"]:
                    (inbox(env) / r["file"]).replace(done / r["file"])
            results.append(dict(customer=c, ok=ok, why=err, to="; ".join(to), invoices=len(files), test=not live))
    return dict(results=results, live=live)


def post_read(env="uat", **_):
    """Read Sage X3's invoices and customers again (x3_api.py pull, read-only), in the background."""
    env = _env(env)
    sf = INV_HOME / f"read_{env}.json"
    cur = _jload(sf, {})
    if cur.get("running") and (dt.datetime.now() - dt.datetime.fromisoformat(cur["started"])).seconds < 1800:
        return cur
    st = dict(running=True, started=dt.datetime.now().isoformat(timespec="seconds"))
    _jsave(sf, st)
    api = Path(os.environ.get("INV_X3_API", str(HERE.parent.parent / "integration" / "x3_api" / "x3_api.py")))

    def go():
        res = dict(st, running=False)
        try:
            r = subprocess.run([sys.executable, str(api), "pull", "sales_invoices", "customers", "--env", env],
                               capture_output=True, text=True, timeout=1800, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            got = [ln.strip() for ln in (r.stdout or "").splitlines() if re.match(r"(sales_invoices|customers):", ln)]
            res.update(ok=r.returncode == 0 and bool(got), lines=got[-2:] or [(r.stderr or r.stdout or "").strip()[-300:]])
        except Exception as e:                           # noqa: BLE001
            res.update(ok=False, lines=[str(e)[:300]])
        res["finished"] = dt.datetime.now().isoformat(timespec="seconds")
        _jsave(sf, res)

    threading.Thread(target=go, name=f"inv-read-{env}", daemon=True).start()
    return st
