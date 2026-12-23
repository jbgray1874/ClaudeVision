"""SDI Purchase Stock Invoice Match Sage X3 (8 Dec 2026, SCRUM-384 / INT-X3-07) - the provisional screen.

James, 8 Dec: "Sage x3 is replacing access. read the K:\\Finance\\Purchase Ledger\\PL Invoices for the reading of the
documents....we need to build the provisional screen SDI PurchaseStockInvoiceMatchSageX3 . we need to start testing
ASAP. go live no go live decision this friday". And on sending invoices to Claude to read: "yes, details outside are
ok.. we already have sagex3 outside".

What Capture + Access's Purchase Invoice Register do today (Farhana's notes, 14 Oct), rebuilt on Sage X3:
  1. the supplier's invoice PDF - from the PL Invoices folder (read in place, read-only) or uploaded on the screen;
  2. READ by Claude (the portal's ANTHROPIC_API_KEY): supplier, VAT number, invoice number and date, PO numbers,
     delivery notes, currency, net / VAT / gross, and every line (code, description, quantity, unit price, net) -
     any supplier's layout, scans too. Each PDF is read once (kept by its SHA-1 in the work folder);
  3. MATCHED to Sage X3 (the environment chosen: SDI Mig or We are SDI, never mixed): the PO numbers on the invoice -
     Sage X3's own (POH-...) or the Access number (5xxxxxx), through the legacy-number register the go-live load
     builds (legacy_numbers.py) - then each line to its PO line: product code, unit price (within PINV_PRICE_TOL),
     quantity against what's been received; the supplier (the PO's, against the invoice's VAT number / name); the
     totals (lines = net, net + VAT = gross); the same invoice number read twice;
  4. SHOWN as Matched / Check (with every reason) / No PO / Not read.
Nothing is written to Sage X3 - posting the matched invoices is the next step, once Finance agrees the rules.

Read-only to Sage X3 and to the folder. Writes only its work folder (PINV_WORK, default <exports folder's parent>\\
PurchaseInvoices): uploads\\<sha>.pdf, reads\\<sha>.json, folder_index.json. Invoices are business documents: the work
folder stays on the server, never in git.

    python x3_invoice_match.py read <pdf> [--env uat|mig]       read one PDF (needs ANTHROPIC_API_KEY) and match it
    python x3_invoice_match.py match --env uat|mig              match everything already read, as the screen does
"""
import base64
import csv
import datetime as dt
import difflib
import hashlib
import io
import json
import os
import re
import shutil
import sys
import threading
import time
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from prototype_orders import exports_root, g, newest, num, rows_of  # noqa: E402

FOLDER = Path(os.environ.get("PINV_FOLDER") or r"\\sdi-dc01\shareddata$\Shared\Finance\Purchase Ledger\PL Invoices")
# 9 Dec (James: "needs to be the UNC path"): shown as the UNC path too - a mapped K: isn't there for every session
FOLDER_USER = os.environ.get("PINV_FOLDER_USER") or str(FOLDER)
MODEL = os.environ.get("PINV_MODEL") or "claude-opus-5-5"
EFFORT = os.environ.get("PINV_EFFORT") or ""             # blank: the API's default
PRICE_TOL = float(os.environ.get("PINV_PRICE_TOL") or 0.01)   # per unit, in the invoice's currency - Finance to set (Q3)
TOTAL_TOL = 0.02
MAX_MB = 25
REGISTER = Path(os.environ.get("LEGACY_NUMBERS", r"C:\ProgramData\SDI\legacy_numbers\legacy_numbers.csv"))
from x3_envs import NAMES as ENVS, can_write as live_open  # noqa: E402  (23 Dec: SDI Mig, We are SDI and, once set up, live)
GETS = ("info", "folder", "list", "detail", "pdf", "csv", "guide",   # what the portal's route may ask for (no restart)
        "suppliers")                 # 16 Dec: supplier names for Live Orders' PO Suggestions
GUIDE = HERE.parent.parent / "user_guides" / "SDI_Purchase_Stock_Invoice_Match_how_to.html"
POSTS = ("upload", "read", "mark", "setting", "create", "create_all", "access_refresh")
_lock = threading.Lock()
# 9 Dec (James: "build both, keep the reader off until I say"): the background reader is a command (`auto`) that a
# scheduled task runs every 15 minutes - a short-lived process that reads PDFs and nothing else, so nothing stays in the
# portal's memory. It does nothing until that task is created, and `_auto_off` in the work folder stops it at once.
AUTO_DAYS = int(os.environ.get("PINV_AUTO_DAYS") or 14)         # only invoices saved in the last N days
AUTO_MAX_RUN = int(os.environ.get("PINV_AUTO_MAX_RUN") or 10)   # at most this many Claude reads in one run
AUTO_MAX_DAY = int(os.environ.get("PINV_AUTO_MAX_DAY") or 150)  # and this many in a day
AUTO_TRIES = 2                                                  # a PDF Claude couldn't read is tried this often, then left
ENV_FILE = Path(os.environ.get("PINV_ENV_FILE") or r"C:\ClaudeVision\sdi-intelligence-backend\.env")
PRICES = {"claude-opus-5-5": (4.0, 20.0)}                       # list price per million tokens, in / out (for the cost line)
STATES = {"": "To do", "query": "Query", "done": "Done"}        # Farhana's work status on each invoice
# 9 Dec (James: "yes, build the test switch"): before go-live, goods are still booked in on Access, and the migrated PO
# lines carry only what was left to receive, with 0 received in Sage X3 - so a PO the screen finds can never pass the
# "invoiced <= received" check and nothing goes green. The TEST SWITCH (per environment, set on the screen, logged with who
# and when) compares the invoiced quantity with the PO line's quantity instead. It stops working by itself on TEST_UNTIL
# (go-live), whatever was left switched on, so a test result can never be taken for a real match afterwards.
TEST_UNTIL = os.environ.get("PINV_TEST_UNTIL") or "2027-01-04"
# 9 Dec (James, with Farhana's Capture document: "this is what we are trying to solve"): Capture matches each invoice
# line to the DELIVERY booked in for it - its quantity awaiting invoice - not to the PO line's total. Sage X3 holds each
# delivery as a purchase receipt (the supplier's delivery note on its header) and what's invoiced of each receipt line;
# its purchase and supplier invoices say whether an invoice is in Sage X3 already. Read-only, in full once a day by
# this screen (x3_api.py pull, in the background) and kept current by the 5-minute top-up (x3_api SYNC_KEYS).
CAPTURE_SETS = ("po_receipt_lines", "po_receipts", "purchase_invoices", "supplier_invoices", "purchase_invoice_types")
# 9 Dec (James's screen: "0 suppliers - suppliers not pulled yet" on SDI Mig): Live Orders' Regenerate doesn't read
# suppliers, so the screen's own daily read takes them too - without them the invoice's supplier is found only through
# its PO (no name or VAT number to recognise it by, and no VAT check)
PULL_SETS = CAPTURE_SETS + ("suppliers",)
# 9 Dec (James: "when we go live.. this will be through the portal.. we auto create"): step 6 - the portal creates the
# Sage X3 purchase invoice, NOT posted, its lines against their receipt lines, for Finance to post. Through Sage X3's own
# API (x3Purchasing.purchaseInvoice.create - `x3_load.py create-fields` listed it, and every field used, on SDI Mig and
# We are SDI), with Estimate -> Sage X3's write route and safety (x3_load.send_create: test site and endpoints only,
# create only, no retry). 9 Dec (James: "CAN WE STOP WITH ALL THESE CAVEATS"): on in both environments, no setting.
CREATE_ENVS = {"mig", "uat"}


def can_create(env):
    """(yes / no, why not). Live: only while writing to it is open (x3_load.may_write: from go-live day)."""
    if env == "live":
        return live_open() if env in ENVS else (False, "Live Sage X3 isn't set up yet.")
    return env in CREATE_ENVS, ""

SITE = os.environ.get("PINV_SITE") or "S01A"          # the purchasing / receiving site of the PO load (POHFCY, PRHFCY)
NO_PULL = bool(os.environ.get("PINV_NO_PULL"))                   # tests / screenshots: never start a Sage X3 read


def work_dir():
    w = Path(os.environ.get("PINV_WORK") or Path(exports_root("mig")).parent / "PurchaseInvoices")
    for sub in ("uploads", "reads"):
        (w / sub).mkdir(parents=True, exist_ok=True)
    return w


class ReadError(Exception):
    pass


# ---------------------------------------------------------------- 1. the invoices: the PL Invoices folder and uploads
# 9 Dec (the first test on the server: "The portal couldn't list the folder: Access is denied"): the portal service runs
# as SYSTEM, so on the network it is the server's computer account, which has no read access to Finance's folder. Until
# IT grants it (read-only), the screen reads a COPY on the server - <work folder>\PL Invoices copy, made from James's PC
# with robocopy - laid out the same way. The share is tried first; the copy is used when the share is refused.
def copy_dir():
    return work_dir() / "PL Invoices copy"


_SHARE = {}


def _share_ok():
    """Can the portal list the PL Invoices folder itself? (Asked at most once a minute - a refused share is slow.)"""
    if _SHARE.get("t", 0) > time.time() - 60:
        return _SHARE["ok"], _SHARE["why"]
    try:
        with os.scandir(FOLDER) as it:
            next(it, None)
        ok, why = True, ""
    except OSError as e:
        ok, why = False, (e.strerror or str(e))
    _SHARE.update(t=time.time(), ok=ok, why=why)
    return ok, why


def _base(kind=None):
    """('share' | 'copy', its folder, how it's shown) - the share if it can be read, else the copy on the server."""
    if kind == "copy" or (kind is None and not _share_ok()[0] and copy_dir().is_dir()):
        return "copy", copy_dir(), "the copy on the server"
    return "share", FOLDER, FOLDER_USER


def _safe(rel, kind=None):
    """A path inside the PL Invoices folder, or its copy (never outside it)."""
    rel = str(rel or "").replace("\\", "/").strip("/")
    if rel and (":" in rel or any(p in ("..", "", ".") for p in rel.split("/"))):
        raise ReadError("not a path inside the PL Invoices folder")
    kind, root, _shown = _base(kind)
    return ((root / rel) if rel else root), rel, kind


def _index():
    f = work_dir() / "folder_index.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _index_put(rel, size, mtime, sha):
    with _lock:
        idx = _index()
        idx[rel] = dict(size=size, mtime=mtime, sha=sha)          # keyed '<share|copy>:<path>' 
        f = work_dir() / "folder_index.json"
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(idx), encoding="utf-8")
        os.replace(tmp, f)


def get_folder(path="", **_):
    """The PL Invoices folder, one level at a time: its sub-folders and PDFs (newest first), and which are read."""
    try:
        base, rel, kind = _safe(path)
        share_ok, share_why = _share_ok()
        label = FOLDER_USER if kind == "share" else f"{FOLDER_USER} - the copy on the server"
        note = "" if kind == "share" else (f"The portal can't open {FOLDER_USER} itself ({share_why or 'no access'}), so this "
                                           "is the copy on the server. IT can give the server read access to the folder.")
        if not base.is_dir():
            why = (f"The portal can't open {FOLDER_USER} ({share_why or 'not there'}) and there's no copy on the server "
                   "yet. Upload the PDFs instead, or copy the folder to the server, or ask IT for read access."
                   if not share_ok else f"{rel} isn't a folder in {FOLDER_USER}.")
            return dict(ok=False, base=label, kind=kind, path=rel, dirs=[], files=[], why=why)
        idx, reads = _index(), _read_ids()
        dirs, files = [], []
        for e in os.scandir(base):
            try:
                if e.is_dir():                    # 16 Dec (explorer): with when it last changed, newest first
                    mt = e.stat().st_mtime
                    dirs.append(dict(name=e.name, mtime=mt, when=dt.datetime.fromtimestamp(mt).strftime("%Y-%m-%d %H:%M")))
                elif e.name.lower().endswith(".pdf"):
                    st = e.stat()
                    r = f"{rel}/{e.name}" if rel else e.name
                    hit = idx.get(f"{kind}:{r}")
                    sha = hit["sha"] if hit and hit["size"] == st.st_size and abs(hit["mtime"] - st.st_mtime) < 2 else ""
                    files.append(dict(name=e.name, rel=r, base=kind, size=st.st_size, mtime=st.st_mtime,
                                      when=dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
                                      id=sha if sha in reads else ""))
            except OSError:
                continue
        dirs.sort(key=lambda d: (d["mtime"], d["name"].lower()), reverse=True)
        files.sort(key=lambda f: f["mtime"], reverse=True)
        return dict(ok=True, base=label, kind=kind, note=note, path=rel, dirs=dirs[:500], files=files[:1000],
                    more=len(files) > 1000)
    except ReadError as e:
        return dict(ok=False, base=FOLDER_USER, path="", dirs=[], files=[], why=str(e))
    except OSError as e:
        return dict(ok=False, base=FOLDER_USER, path=str(path or ""), dirs=[], files=[],
                    why=f"The portal couldn't list the folder: {e.strerror or e}")


def post_upload(body=b"", name="", **_):
    """A PDF uploaded on the screen: kept in the work folder by its SHA-1 (the same PDF twice = one copy)."""
    if not body or not body[:5].startswith(b"%PDF"):
        raise ReadError("That isn't a PDF.")
    if len(body) > MAX_MB * 1024 * 1024:
        raise ReadError(f"That PDF is over {MAX_MB} MB.")
    sha = hashlib.sha1(body).hexdigest()
    f = work_dir() / "uploads" / f"{sha}.pdf"
    if not f.exists():
        f.write_bytes(body)
    nm = re.sub(r"[^\w .()&+,-]", "_", str(name or "upload.pdf"))[:120]
    (work_dir() / "uploads" / f"{sha}.name").write_text(nm, encoding="utf-8")
    return dict(id=sha, name=nm, read=(work_dir() / "reads" / f"{sha}.json").exists())


def _pdf_of(src):
    """(bytes, display name, source, rel) of an invoice: {'rel': path in PL Invoices} or {'id': uploaded sha}."""
    if src.get("rel"):
        p, rel, kind = _safe(src["rel"], src.get("base") if src.get("base") in ("share", "copy") else None)
        if p.suffix.lower() != ".pdf" or not p.is_file():
            raise ReadError(f"{rel} isn't a PDF in the PL Invoices folder.")
        b = p.read_bytes()
        st = p.stat()
        _index_put(f"{kind}:{rel}", st.st_size, st.st_mtime, hashlib.sha1(b).hexdigest())
        return b, p.name, ("folder" if kind == "share" else "folder copy"), rel
    sha = re.sub(r"[^0-9a-f]", "", str(src.get("id") or ""))
    f = work_dir() / "uploads" / f"{sha}.pdf"
    if not sha or not f.exists():
        raise ReadError("That uploaded PDF isn't on the server any more - upload it again.")
    nf = f.with_suffix(".name")
    return f.read_bytes(), (nf.read_text(encoding="utf-8") if nf.exists() else f.name), "upload", ""


# ---------------------------------------------------------------- 2. reading an invoice (Claude)
SYSTEM = """You read supplier invoices and credit notes sent to SDI Displays Ltd, a UK manufacturer (metal, joinery
and acrylic display fixtures). SDI is the CUSTOMER on these documents; the supplier is the company that issued it.
Your reading is matched automatically to SDI's purchase orders in Sage X3, so copy what is printed exactly and never
invent or guess a value: leave a field "" when the document doesn't show it.

Rules:
- Numbers: plain digits with a decimal point - no currency symbols, no thousands separators ("1,234.50" -> "1234.50").
  A credit note's amounts stay as printed (positive); document_type says it's a credit.
- Dates: YYYY-MM-DD. UK documents print day/month/year (13/10/2026 -> 2026-10-13).
- po_numbers: every SDI purchase order number on the document - labelled "Customer Order No", "Your Order", "Order
  No", "PO", "Purchase Order", "Your Ref", "Order Ref" or similar. SDI's older POs are 7 digits starting 50 (e.g.
  5029998); Sage X3 POs look like POH-S01A000123. Copy each as printed. Not the supplier's own sales order number,
  unless it is the only order number shown - then put it in notes instead.
- delivery_note_numbers: delivery note / despatch note numbers.
- account_ref: SDI's account number at the supplier ("Account Ref", "Customer No"), if shown.
- Lines: EVERY line printed in the item table, in order - including zero-value lines and text-only lines (sizes,
  fittings, notes); a carriage / delivery / freight charge is a line too. our_part_code is SDI's part code if the
  line shows one (often a code in the description, or a "Your part no" column); supplier_code is the supplier's own
  product code. unit_price is the price per unit before VAT; net_amount the line's value before VAT.
- currency: ISO code (GBP, EUR, USD). vat_rate: the main rate as a percentage number ("20").
- readable: "yes", "partly" (some of it can't be read - say what in notes) or "no".
- document_type: "invoice", "credit_note", "statement", "remittance", "proforma" or "other".
- other_invoice_numbers: when the PDF holds MORE than one invoice or credit note, read only the first and list the
  number of every other one here, in order (the same number again if a page is the same invoice printed twice, e.g. a
  "copy" page). Empty when the PDF is one invoice."""

PROMPT = "Read this document and return every field. Copy exactly; leave a field empty when it isn't shown."
_S = {"type": "string"}
_LINE = ["line_ref", "our_part_code", "supplier_code", "description", "quantity", "unit", "unit_price", "discount",
         "net_amount", "vat_rate", "po_number"]
_HEAD = ["document_type", "supplier_name", "supplier_vat_number", "supplier_company_number", "invoice_number",
         "invoice_date", "due_date", "account_ref", "currency", "net_total", "vat_total", "gross_total", "vat_rate",
         "carriage_total", "payment_terms", "readable", "notes"]
SCHEMA = {"type": "object", "additionalProperties": False,
          "properties": dict({k: _S for k in _HEAD},
                             po_numbers={"type": "array", "items": _S},
                             delivery_note_numbers={"type": "array", "items": _S},
                             other_invoice_numbers={"type": "array", "items": _S},
                             lines={"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                               "properties": {k: _S for k in _LINE},
                                                               "required": _LINE}}),
          "required": _HEAD + ["po_numbers", "delivery_note_numbers", "other_invoice_numbers", "lines"]}


def claude_read(pdf):
    """The invoice's fields and lines, read by Claude from the PDF itself (any layout; scans too)."""
    if not os.getenv("ANTHROPIC_API_KEY", "").strip():
        raise ReadError("Claude isn't switched on for the portal (no ANTHROPIC_API_KEY in its .env) - tell James.")
    try:
        import anthropic
    except ImportError:
        raise ReadError("The anthropic package isn't installed for the portal's Python - tell James.")
    client = anthropic.Anthropic().with_options(timeout=300.0, max_retries=2)
    content = [{"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                               "data": base64.standard_b64encode(pdf).decode("ascii")}},
               {"type": "text", "text": PROMPT}]
    oc = {"format": {"type": "json_schema", "schema": SCHEMA}}
    if EFFORT:
        oc["effort"] = EFFORT
    kw = dict(model=MODEL, max_tokens=32000, system=SYSTEM, messages=[{"role": "user", "content": content}])
    t0 = time.time()
    try:
        try:
            r = client.messages.create(**kw, output_config=oc)
        except TypeError:      # an older anthropic package that doesn't know output_config: the same request as is
            r = client.messages.create(**kw, extra_body={"output_config": oc})
    except anthropic.AuthenticationError:
        raise ReadError("The portal's Claude key was refused - tell James.")
    except anthropic.RateLimitError:
        raise ReadError("Claude is busy - read it again in a minute.")
    except anthropic.APIStatusError as e:
        raise ReadError(f"Claude answered with an error ({e.status_code}): {str(e)[:200]}")
    except anthropic.APIConnectionError:
        raise ReadError("The portal couldn't reach Claude - check the server's internet access.")
    if r.stop_reason == "refusal":
        raise ReadError("Claude didn't read this document (refused).")
    if r.stop_reason == "max_tokens":
        raise ReadError("The document is too long to read in one go.")
    text = next((b.text for b in r.content if getattr(b, "type", "") == "text"), "")
    try:
        data = json.loads(text)
    except ValueError:
        raise ReadError("Claude's answer wasn't readable - read it again.")
    u = getattr(r, "usage", None)
    return data, dict(model=getattr(r, "model", MODEL), seconds=round(time.time() - t0, 1),
                      input_tokens=getattr(u, "input_tokens", None), output_tokens=getattr(u, "output_tokens", None))


def _read_ids():
    return {f.stem for f in (work_dir() / "reads").glob("*.json")}


def _load_read(sha):
    try:
        return json.loads((work_dir() / "reads" / f"{sha}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _jload(f, default):
    try:
        return json.loads(Path(f).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _jsave(f, obj):
    f = Path(f)
    tmp = f.with_suffix(f.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, f)


def _tally(rec):
    """A running total of what reading has cost (tokens, seconds) - so the screen can say, without opening every reading."""
    c = rec.get("claude") or {}
    with _lock:
        u = _jload(work_dir() / "usage.json", dict(reads=0, errors=0, input_tokens=0, output_tokens=0, seconds=0.0))
        if rec.get("error"):
            u["errors"] += 1
        else:
            u["reads"] += 1
            u["input_tokens"] += int(c.get("input_tokens") or 0)
            u["output_tokens"] += int(c.get("output_tokens") or 0)
            u["seconds"] = round(u["seconds"] + float(c.get("seconds") or 0), 1)
        _jsave(work_dir() / "usage.json", u)


def _read_rec(pdf, name, source, rel, force=False):
    """Read one invoice with Claude - once (kept by its SHA-1); force reads it again. Returns (record, read_now).
    No Sage X3 data is touched here: the match is worked out when the screen looks (and by the page, not the reader)."""
    sha = hashlib.sha1(pdf).hexdigest()
    rec = _load_read(sha)
    old = rec if rec and rec.get("data") and not rec.get("error") else None
    if rec is None or force or rec.get("error"):
        rec = dict(id=sha, name=name, source=source, rel=rel, size=len(pdf),
                   read_at=dt.datetime.now().isoformat(timespec="seconds"))
        if source == "upload":
            rec["stored"] = f"uploads/{sha}.pdf"
        busy = work_dir() / "reads" / f"{sha}.busy"          # tells the background reader this one is being read now
        try:
            busy.write_text(str(os.getpid()), encoding="utf-8")
        except OSError:
            pass
        try:
            if len(pdf) > MAX_MB * 1024 * 1024:
                raise ReadError(f"Over {MAX_MB} MB - not read.")
            rec["data"], rec["claude"] = claude_read(pdf)
            rec["error"] = ""
        except ReadError as e:
            rec["data"], rec["error"] = None, str(e)
        finally:
            try:
                busy.unlink()
            except OSError:
                pass
        if old and rec.get("error"):
            # 15 Dec (a re-read of invoice 8144 from the command line had no key): reading again never throws away
            # a good reading - when the new read fails, the earlier one stays and the failure is said
            raise ReadError(f"Not read again: {rec['error']} The earlier reading is kept.")
        _jsave(work_dir() / "reads" / f"{sha}.json", rec)
        _tally(rec)
        return rec, True
    rec.setdefault("rel", rel)
    return rec, False


def post_read(body=b"", env="uat", force="", **_):
    """Read one invoice (once - kept by its SHA-1; force=1 reads it again) and match it to Sage X3 for env."""
    try:
        src = json.loads(body or b"{}")
    except ValueError:
        raise ReadError("Say which PDF to read.")
    pdf, name, source, rel = _pdf_of(src)
    rec, _now = _read_rec(pdf, name, source, rel, str(force) == "1")
    return _row(rec, matched_for(rec, env, _xb(env), _dups()), env, _marks())


# ---------------------------------------------------------------- 2a. the pre-go-live test switch
def _settings():
    return _jload(work_dir() / "settings.json", {})


def qty_basis(env):
    """'received' - the real check - or 'ordered' while the test switch is on for env and before TEST_UNTIL."""
    on = (_settings().get("test_qty_ordered") or {}).get(env) or {}
    return "ordered" if on.get("on") and dt.date.today().isoformat() < TEST_UNTIL else "received"


def _test_info(env):
    on = (_settings().get("test_qty_ordered") or {}).get(env) or {}
    return dict(on=qty_basis(env) == "ordered", set=bool(on.get("on")), by=on.get("by", ""), at=on.get("at", ""),
                until=TEST_UNTIL, expired=dt.date.today().isoformat() >= TEST_UNTIL)


def post_setting(body=b"", env="uat", **_):
    """Switch the test mode on or off for one environment (who and when kept, and logged)."""
    try:
        d = json.loads(body or b"{}")
    except ValueError:
        raise ReadError("Say what to change.")
    env = _env(env)
    by = " ".join(str(d.get("by") or "").split())[:60]
    if not by:
        raise ReadError("Say who you are - your name is asked once on each PC.")
    if "auto_read" in d:                             # 14 Dec (James: "let them choose"): the background reader on / off
        on = bool(d.get("auto_read"))
        F = _auto_files()
        at = dt.datetime.now().isoformat(timespec="seconds")
        with _lock:
            if on:
                F["off"].unlink(missing_ok=True)
            else:
                F["off"].write_text(f"switched off by {by} at {at}\n", encoding="utf-8")
            with open(work_dir() / "settings_log.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(dict(at=at, by=by, auto_read=on)) + "\n")
        return dict(ok=True, auto=_auto_info())
    if "invoice_type" in d:                          # 9 Dec: the Sage X3 invoice type the portal creates invoices with
        code = str(d.get("invoice_type") or "").strip().upper()[:20]
        known = [t["code"].upper() for t in _x3(env).get("itypes") or []]
        if code and known and code not in known:
            raise ReadError(f"{code} isn't one of {ENVS[env]}'s purchase invoice types ({', '.join(known)}).")
        at = dt.datetime.now().isoformat(timespec="seconds")
        with _lock:
            st = _settings()
            st.setdefault("invoice_type", {})[env] = dict(code=code, by=by, at=at)
            _jsave(work_dir() / "settings.json", st)
            with open(work_dir() / "settings_log.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(dict(at=at, by=by, env=env, invoice_type=code)) + "\n")
        return dict(ok=True, create=_create_info(env))
    if "test_access" in d:                           # 15 Dec: match against Access's own POs (test)
        on = bool(d.get("test_access"))
        if on and dt.date.today().isoformat() >= TEST_UNTIL:
            raise ReadError(f"Matching against Access stopped on {TEST_UNTIL} (go-live): every PO and delivery is in "
                            "Sage X3 now.")
        at = dt.datetime.now().isoformat(timespec="seconds")
        with _lock:
            st = _settings()
            st.setdefault("test_access", {})[env] = dict(on=on, by=by, at=at)
            _jsave(work_dir() / "settings.json", st)
            with open(work_dir() / "settings_log.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(dict(at=at, by=by, env=env, test_access=on)) + "\n")
        if on and not access_file().exists():        # first time: export now (read-only), in the background
            threading.Thread(target=lambda: _try_export(), daemon=True).start()
        return dict(ok=True, access=_access_info(env))
    if "trial_final" in d:                           # 23 Dec: try the go-live way, from the trial copy of Access
        on = bool(d.get("trial_final"))
        if dt.date.today().isoformat() >= TEST_UNTIL:
            raise ReadError("Go-live has passed: goods received in Access are matched from the final copy, with no switch.")
        if on and not access_file(_copy_dir(True)).exists():
            raise ReadError("There's no trial copy of Access on the server yet (x3_invoice_match.py access-final --trial).")
        at = dt.datetime.now().isoformat(timespec="seconds")
        with _lock:
            st = _settings()
            st.setdefault("trial_final", {})[env] = dict(on=on, by=by, at=at)
            if on:                                   # the trial is the real check: Sage X3 first, then Access's copy
                st.setdefault("test_access", {})[env] = dict(on=False, by=by, at=at)
                st.setdefault("test_qty_ordered", {})[env] = dict(on=False, by=by, at=at)
            _jsave(work_dir() / "settings.json", st)
            with open(work_dir() / "settings_log.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(dict(at=at, by=by, env=env, trial_final=on)) + "\n")
        return dict(ok=True, final=_final_info(env), access=_access_info(env))
    on = bool(d.get("test_qty_ordered"))
    if on and dt.date.today().isoformat() >= TEST_UNTIL:
        raise ReadError(f"The test switch stopped working on {TEST_UNTIL} (go-live): quantities are checked against "
                        "what Sage X3 says has been received.")
    at = dt.datetime.now().isoformat(timespec="seconds")
    with _lock:
        st = _settings()
        st.setdefault("test_qty_ordered", {})[env] = dict(on=on, by=by, at=at)
        _jsave(work_dir() / "settings.json", st)
        with open(work_dir() / "settings_log.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(at=at, by=by, env=env, test_qty_ordered=on)) + "\n")
    return dict(ok=True, test=_test_info(env))


# ---------------------------------------------------------------- 2b. the work status: what Finance has done with each invoice
def _marks():
    return _jload(work_dir() / "marks.json", {})


def _work(marks, sha):
    w = (marks or {}).get(sha) or {}
    return dict(state=w.get("state", ""), note=w.get("note", ""), by=w.get("by", ""), at=w.get("at", ""))


def _auto_work(d, m):
    """15 Dec (James: "Auto mark Done"): the work status the screen sets by itself when nobody has set one by hand -
    Done once the invoice is created in Sage X3, and, until go-live, Done when Finance has already keyed it in Access's
    purchase ledger (Access is still where invoices are entered, whichever environment or switch is on). None otherwise."""
    if m.get("status") == "created" or m.get("created"):
        x3 = (m.get("created") or {}).get("id", "")
        return dict(state="done", note=f"Created in Sage X3{' as ' + str(x3) if x3 else ''} - marked Done by itself",
                    by="SDI Intelligence", at=(m.get("created") or {}).get("at", ""), auto=True)
    k = m.get("access_keyed")
    if k and k.get("before") and k.get("same_gross") is not False:      # 23 Dec: in Access's final copy, the same total
        return dict(state="done", note="Entered in Access before go-live - marked Done by itself", by="SDI Intelligence", at="",
                    auto=True)
    if dt.date.today().isoformat() >= TEST_UNTIL or not d.get("invoice_number") or (k and k.get("before")):
        return None
    if k is None:
        A = _access_index()
        if A and A.get("pl_read"):
            n_ = _norm(d.get("invoice_number"))
            sup = ((m.get("supplier") or {}).get("code") or "").upper()
            hits = A["pl_by_sup"].get((sup, n_)) or (A["pl_by_ref"].get(n_) if len(A["pl_by_ref"].get(n_, [])) == 1 else [])
            k = dict(found=True, date=hits[0]["date"], type=hits[0]["type"]) if hits else None
    if k and k.get("found"):
        dd = str(k.get("date") or "")
        when = f" on {dd[6:8]}/{dd[4:6]}/{dd[2:4]}" if len(dd) == 8 else ""
        return dict(state="done", note=f"Already keyed in Access by Finance{when} - marked Done by itself (until go-live)",
                    by="SDI Intelligence", at="", auto=True)
    return None


def post_mark(body=b"", **_):
    """Set the work status (To do / Query / Done) and a note on one invoice or several - kept on the server, shared by
    everyone who opens the screen, with who and when; every change also goes on a log. Doesn't touch Sage X3."""
    try:
        d = json.loads(body or b"{}")
    except ValueError:
        raise ReadError("Say which invoice(s) and the work status.")
    ids = [re.sub(r"[^0-9a-f]", "", str(i)) for i in (d.get("ids") or ([d["id"]] if d.get("id") else []))][:200]
    state = str(d.get("state") or "")
    if state not in STATES:
        raise ReadError("The work status must be To do, Query or Done.")
    by = " ".join(str(d.get("by") or "").split())[:60]
    if not by:
        raise ReadError("Say who you are - your name is asked once on each PC.")
    note = None if d.get("note") is None else str(d["note"]).strip()[:500]
    at = dt.datetime.now().isoformat(timespec="seconds")
    out = {}
    with _lock:
        m = _marks()
        log = []
        for i in ids:
            if not i or not (work_dir() / "reads" / f"{i}.json").exists():
                continue
            keep = (m.get(i) or {}).get("note", "") if note is None else note
            # 15 Dec: kept even when set back to To do with no note - a choice made by hand always beats the Done the
            # screen works out by itself (_auto_work), so an invoice can be reopened
            m[i] = out[i] = dict(state=state, note=keep, by=by, at=at)
            log.append(json.dumps(dict(at=at, by=by, id=i, state=state, note=keep), ensure_ascii=False))
        if not out:
            raise ReadError("Those invoices haven't been read yet.")
        _jsave(work_dir() / "marks.json", m)
        with open(work_dir() / "marks_log.jsonl", "a", encoding="utf-8") as fh:
            fh.write("\n".join(log) + "\n")
    return dict(ok=True, marked=len(out), work=out)


# ---------------------------------------------------------------- 3. Sage X3 (one environment) and the register
_X3 = {}


def _env(env):
    if env not in ENVS:
        raise ReadError("env is mig (SDI Mig), uat (We are SDI) or live (once it's set up)")
    return env


def _norm(s):
    return re.sub(r"[^A-Z0-9]", "", str(s or "").upper())


def _vat(s):
    v = _norm(s)
    return v[2:] if v.startswith("GB") else v


NAME_DROP = {"LTD", "LIMITED", "PLC", "LLP", "INC", "CO", "COMPANY", "UK", "GROUP", "THE", "AND", "SONS", "GMBH",
             "SRL", "SPA", "SL", "SA", "BV", "SAS", "SARL"}


def _name(s):
    return " ".join(w for w in re.findall(r"[A-Z0-9]+", str(s or "").upper().replace("&", " AND ")) if w not in NAME_DROP)


def _xb(env):
    """The environment's Sage X3 data with the quantity basis (the test switch) for this look - a shallow copy, so the
    cached index is shared and the switch takes effect at once. With the Access test switch on (15 Dec), the purchase
    orders are Access's own, from the Access export, instead of Sage X3's."""
    env = _env(env)
    X = dict(_x3(env), basis=qty_basis(env))
    if access_on(env):
        A = _access_index()
        if A:
            X.update(A, basis="received", source="access")
    return X


# ---------------------------------------------------------------- 3b. the Access test switch (15 Dec)
# James: "another test switch which allows us to do the matching with the access supply exported files ... with the old
# access supply chain [PO] number until we get the new mapping file". Until the go-live load carries the Access order
# number (or the register is complete), most invoices quote an Access PO that Sage X3 can't be led to. With this switch on
# for an environment, the screen matches each invoice against ACCESS's purchase order lines instead: the PO number as the
# invoice prints it, the supplier (Access code -> Sage X3 code by the migration cross-reference), part, price, and the
# quantity Access says was delivered (less rejected) and already invoiced. It tests the reading and every matching rule on
# real invoices now. A match made this way is TEST: it can't be created in Sage X3 (no Sage X3 PO or delivery behind it).
# The Access PO lines come from a file on the server, written by `x3_invoice_match.py access-export` (read-only on Access,
# through the portal's own connection), refreshed by the background reader once an hour while the switch is on.
ACCESS_EXPORT_SQL = """
SELECT LTRIM(RTRIM(CAST(p.POR_NUMBER AS varchar(20))))                         AS po,
       p.POR_LINE_NO                                                           AS line,
       CONVERT(char(8), p.POR_ORDER_DATE, 112)                                 AS order_date,
       LTRIM(RTRIM(ISNULL(p.POR_SUP_CODE, '')))                                AS access_supplier,
       ISNULL(xs.SAGE_CODE, '')                                                AS supplier,
       LTRIM(RTRIM(ISNULL(p.POR_PART_ONLY, '')))                               AS part,
       LTRIM(RTRIM(ISNULL(p.POR_UOM, '')))                                     AS unit,
       CASE WHEN LTRIM(RTRIM(ISNULL(p.POR_CURR_CODE, ''))) IN ('EUR', 'USD')
            THEN LTRIM(RTRIM(p.POR_CURR_CODE)) ELSE 'GBP' END                  AS currency,
       CAST(ISNULL(p.POR_QTY_ORDERED, 0) AS decimal(18, 4))                    AS ordered,
       CAST(ISNULL(p.POR_QTY_DELIVERED, 0) AS decimal(18, 4))                  AS delivered,
       CAST(ISNULL(p.POR_QTY_REJECTED, 0) AS decimal(18, 4))                   AS rejected,
       CAST(ISNULL(p.POR_QTY_INVOICED, 0) AS decimal(18, 4))                   AS invoiced,
       CAST(ISNULL(p.POR_UOP_PRICE, 0) / NULLIF(CAST(NULLIF(p.POR_UOP_PRICE_PER, 0) AS decimal(18, 6)), 0)
            AS decimal(18, 5))                                                 AS price,
       REPLACE(REPLACE(REPLACE(ISNULL(m.description, ''), CHAR(9), ' '), CHAR(10), ' '), CHAR(13), ' ') AS description
FROM   dbo.ASC_POR_TBL p
LEFT JOIN migration.XREF_SAGE_BPS xs ON xs.ACCESS_CODE = LTRIM(RTRIM(p.POR_SUP_CODE)) COLLATE DATABASE_DEFAULT
-- 15 Dec (the self-test's lines file): the part's description from Access's part master, so an invoice line with only
-- the supplier's words (or SDI's drawing number) can be paired with the PO line - the PO line itself holds none
LEFT JOIN (SELECT LTRIM(RTRIM(PMA_PART_ONLY)) AS part,
                  MAX(LTRIM(RTRIM(ISNULL(NULLIF(LTRIM(RTRIM(PMA_DESC)), ''), PMA_DESC_1)))) AS description
           FROM dbo.ASC_PMA_TBL GROUP BY LTRIM(RTRIM(PMA_PART_ONLY))) m
       ON m.part = LTRIM(RTRIM(p.POR_PART_ONLY)) COLLATE DATABASE_DEFAULT
WHERE  p.POR_ORDER_DATE >= DATEADD(month, -18, GETDATE())
"""
# 23 Dec: the FINAL copy (access-final, below) also takes every older line still awaiting invoice - Finance's list of goods
# received and not invoiced goes back to 2023, and an invoice for one of those has to find its order too
FINAL_PO_WHERE = ("WHERE  p.POR_ORDER_DATE >= DATEADD(month, -18, GETDATE())\n"
                  "   OR  ISNULL(p.POR_QTY_DELIVERED, 0) - ISNULL(p.POR_QTY_REJECTED, 0) > ISNULL(p.POR_QTY_INVOICED, 0)")
FINAL_DVY_WHERE = ("WHERE  d.DVY_TRANS_TYPE = 'RS' AND (d.DVY_DATE >= DATEADD(month, -18, GETDATE())\n"
                   "   OR  ISNULL(d.DVY_QTY, 0) > ISNULL(d.DVY_QTY_INVOICED, 0))")
ACCESS_COLS = ["po", "line", "order_date", "access_supplier", "supplier", "part", "unit", "currency", "ordered",
               "delivered", "rejected", "invoiced", "price", "description"]
# 15 Dec (James's profile of ASC_DVY_TBL): Access keeps every goods-in booking, two rows each - RS (the receipt as the
# purchase ledger sees it: quantity, the supplier's delivery note, how much is invoiced and still outstanding) and RE
# (its mirror); RSV / REV are reversal pairs that net to nothing, RJ a handful of rejections. RS alone adds up to the PO
# line's delivered quantity (7,997 of 7,999 PO lines, last 6 months), so the deliveries are the RS rows.
ACCESS_DVY_SQL = """
SELECT d.DVY_UNIQUE                                                            AS id,
       ISNULL(d.DVY_RECEIPT_NO, 0)                                             AS receipt_no,
       ISNULL(d.DVY_NO, 0)                                                     AS dvy_no,
       LTRIM(RTRIM(ISNULL(d.DVY_PO_NUM, '')))                                  AS po,
       LTRIM(RTRIM(ISNULL(d.DVY_PART_ONLY, '')))                               AS part,
       CONVERT(char(8), d.DVY_DATE, 112)                                       AS dvy_date,
       CAST(ISNULL(d.DVY_QTY, 0) AS decimal(18, 4))                            AS qty,
       CAST(ISNULL(d.DVY_QTY_INVOICED, 0) AS decimal(18, 4))                   AS invoiced,
       CAST(ISNULL(d.DVY_QTY_OS, 0) AS decimal(18, 4))                         AS outstanding,
       CAST(ISNULL(d.DVY_VALUE, 0) AS decimal(18, 2))                          AS value,
       LTRIM(RTRIM(ISNULL(d.DVY_DEL_NOTE, '')))                                AS del_note,
       LTRIM(RTRIM(ISNULL(d.DVY_SUP, '')))                                     AS access_supplier
FROM   dbo.ASC_DVY_TBL d
WHERE  d.DVY_TRANS_TYPE = 'RS' AND d.DVY_DATE >= DATEADD(month, -18, GETDATE())
"""
ACCESS_DVY_COLS = ["id", "receipt_no", "dvy_no", "po", "part", "dvy_date", "qty", "invoiced", "outstanding", "value",
                   "del_note", "access_supplier"]
# 15 Dec (James: an hour "need to be a LOT more often than this"): the export is refreshed when it's older than this - by
# the screen itself (in the background, while anyone has it open) and by the background reader every 15 minutes - and at
# once with the screen's "Refresh from Access now". It's three read-only queries of a few seconds.
ACCESS_MAX_AGE = int(os.environ.get("PINV_ACCESS_MAX_AGE") or 300)
_ACC = {}


def _try_export(say=lambda *_: None):
    """One Access export at a time (the screen and the background reader may both want one): a lock file in the
    access folder, taken over when it's older than 10 minutes (a run that died). None when another is running or it failed."""
    lock = access_file().parent / "_exporting"
    try:
        lock.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        except FileExistsError:
            if time.time() - lock.stat().st_mtime < 600:
                return None
            lock.touch()
    except OSError:
        return None
    try:
        n = access_export(say=say)
        try:
            (access_file().parent / "export_error.json").unlink()
        except OSError:
            pass
        return n
    except Exception as e:                           # noqa: BLE001 - shown on the screen, never stops anything
        _jsave(access_file().parent / "export_error.json", dict(at=dt.datetime.now().isoformat(timespec="seconds"), error=str(e)[:300]))
        return None
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


_BG = {}


def _access_refresh_bg():
    """While the Access test switch is on anywhere: when the screen is looked at and the export is older than
    ACCESS_MAX_AGE, refresh it in the background - the screen answers at once with what it has; the next look has the new."""
    if NO_PULL or not any(access_on(e) for e in ENVS):
        return
    f = access_file()
    if f.exists() and time.time() - f.stat().st_mtime <= ACCESS_MAX_AGE:
        return
    t = _BG.get("t")
    if t and t.is_alive():
        return
    _BG["t"] = threading.Thread(target=_try_export, name="pinv-access-export", daemon=True)
    _BG["t"].start()


def post_access_refresh(body=b"", env="uat", **_):
    """The screen's "Refresh from Access now": the export, now (a few seconds), then what the screen shows of it."""
    if not access_on(_env(env)):
        raise ReadError("Matching against Access isn't switched on for this environment.")
    n = _try_export()
    if n is None:
        err = _jload(access_file().parent / "export_error.json", {})
        raise ReadError(f"Access wasn't read: {err.get('error') or 'another refresh is running - try again in a minute'}")
    return dict(ok=True, lines=n, access=_access_info(_env(env)))


def access_file(folder=None):
    return (folder or work_dir() / "access") / "access_po_lines.csv"


def access_on(env):
    # 15 Dec (James: a test plan "that still makes sense before go live"): like the test mode, it stops by itself on
    # TEST_UNTIL - after go-live every PO and delivery is Sage X3's, so a match against Access would be a wrong answer
    return (bool(((_settings().get("test_access") or {}).get(env) or {}).get("on"))
            and dt.date.today().isoformat() < TEST_UNTIL)


def _access_conn():
    """The portal's Access connection, read-only (as drawings_from_access.py / recon.py) - or PINV_ACCESS_CONN."""
    conn = os.getenv("PINV_ACCESS_CONN", "")
    if not conn:
        backend = Path(os.getenv("SDI_BACKEND_DIR", r"C:\ClaudeVision\sdi-intelligence-backend"))
        if str(backend) not in sys.path and backend.is_dir():
            sys.path.insert(0, str(backend))
        try:
            import config
            if not getattr(config, "DB_CONFIGURED", False):
                raise ReadError("The portal has no Access connection set (SDI_DB_SERVER / SDI_DB_NAME in its .env).")
            conn = config.db_connection_string()
        except ImportError:
            raise ReadError(f"No Access connection: the portal isn't at {backend} (set SDI_BACKEND_DIR) or set PINV_ACCESS_CONN.")
    if "applicationintent" not in conn.lower():
        conn = conn.rstrip(";") + ";ApplicationIntent=ReadOnly"
    import pyodbc
    return pyodbc.connect(conn, readonly=True, timeout=20, autocommit=True)


def access_dvy_file(folder=None):
    return (folder or work_dir() / "access") / "access_deliveries.csv"


def _write_csv(f, cols, rows):
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for r in rows:
            w.writerow(["" if v is None else (f"{v:g}" if isinstance(v, float) else str(v).strip()) for v in r])
    os.replace(tmp, f)


# 15 Dec (James: "should we do a few tests ourselves ... if finance have already matched it, what do we do?"): the
# invoices Finance keyed in Access's purchase ledger (PL_TRANSACTIONS) over the last 3 months - supplier, their invoice
# reference, date, gross. With the Access test switch on, each invoice read is looked up there: "keyed in Access on ..."
# and whether the gross Claude read agrees - the answer key for testing the reading, and the sign that Finance has
# already dealt with it. Only columns the table really has are read (PT_GROSS / PT_ORDER_NUMBER where present).
ACCESS_PL_COLS = ["access_supplier", "supplier", "ref", "type", "pl_date", "currency", "gross", "order_no", "access_no"]


def _access_pl_sql(cur):
    cur.execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'PL_TRANSACTIONS'")
    have = {str(r[0]).upper() for r in cur.fetchall()}
    gross = "CAST(t.PT_GROSS AS decimal(18, 2))" if "PT_GROSS" in have else "NULL"
    order = "LTRIM(RTRIM(CAST(t.PT_ORDER_NUMBER AS varchar(30))))" if "PT_ORDER_NUMBER" in have else "''"
    return f"""
SELECT LTRIM(RTRIM(ISNULL(t.PT_COPYSUPP, ''))), ISNULL(xs.SAGE_CODE, ''), LTRIM(RTRIM(ISNULL(t.PT_HEADER_REF, ''))),
       LTRIM(RTRIM(ISNULL(t.PT_TRANTYPE, ''))), CONVERT(char(8), t.PT_DATE, 112), LTRIM(RTRIM(ISNULL(t.PT_CURRENCYCODE, ''))),
       {gross}, {order}, CAST(t.PT_PRIMARY AS varchar(20))
FROM   dbo.PL_TRANSACTIONS t
LEFT JOIN migration.XREF_SAGE_BPS xs ON xs.ACCESS_CODE = LTRIM(RTRIM(t.PT_COPYSUPP)) COLLATE DATABASE_DEFAULT
WHERE  t.PT_DATE >= DATEADD(month, -3, GETDATE()) AND LTRIM(RTRIM(ISNULL(t.PT_HEADER_REF, ''))) <> ''
"""


def access_pl_file(folder=None):
    return (folder or work_dir() / "access") / "access_pl_invoices.csv"


def _access_read(final=False, say=print):
    """Access's PO lines, goods-in deliveries and purchase ledger invoices, read-only -> (rows, deliveries, pl or None).
    final: the wider read for the final copy (every line still awaiting invoice; 24 months of the ledger)."""
    po_sql, dv_sql = ACCESS_EXPORT_SQL, ACCESS_DVY_SQL
    if final:
        po_sql = po_sql.replace("WHERE  p.POR_ORDER_DATE >= DATEADD(month, -18, GETDATE())", FINAL_PO_WHERE)
        dv_sql = dv_sql.replace("WHERE  d.DVY_TRANS_TYPE = 'RS' AND d.DVY_DATE >= DATEADD(month, -18, GETDATE())", FINAL_DVY_WHERE)
    cn = _access_conn()
    try:
        cur = cn.cursor()
        cur.execute(po_sql)
        rows = [list(r) for r in cur.fetchall()]
        cur.execute(dv_sql)
        deliveries = [list(r) for r in cur.fetchall()]
        try:
            q = _access_pl_sql(cur)
            cur.execute(q.replace("DATEADD(month, -3, GETDATE())", "DATEADD(month, -24, GETDATE())") if final else q)
            pl = [list(r) for r in cur.fetchall()]
        except Exception as e:                       # noqa: BLE001 - the PO side still works without it
            say(f"  (Access purchase ledger not read: {str(e)[:160]})")
            pl = None
    finally:
        cn.close()
    return rows, deliveries, pl


def access_export(rows=None, deliveries=None, say=print, pl=None):
    """Write Access's purchase order lines and goods-in deliveries (last 18 months) to the export files - read-only on
    Access. rows / deliveries: given in tests. The deliveries are written first, so the PO lines' time stamps both."""
    if rows is None:
        rows, deliveries, pl = _access_read(say=say)
    if pl is not None:
        _write_csv(access_pl_file(), ACCESS_PL_COLS, pl)
    _write_csv(access_dvy_file(), ACCESS_DVY_COLS, deliveries or [])
    _write_csv(access_file(), ACCESS_COLS, rows)
    say(f"Access export: {len(rows)} PO lines, {len(deliveries or [])} deliveries, "
        f"{'-' if pl is None else len(pl)} purchase ledger items -> {access_file().parent}")
    return len(rows)


def _access_index(folder=None):
    """The export (or, 23 Dec, the final copy in `folder`), indexed like Sage X3's PO lines (cached by the file's time)."""
    f = access_file(folder)
    if not f.exists():
        return None
    key = f.stat().st_mtime
    if _ACC.get(str(f), {}).get("key") == key:
        return _ACC[str(f)]["idx"]
    po = {}
    with open(f, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            n = (r.get("po") or "").strip()
            if not n:
                continue
            dlv, rej, inv_ = num(r.get("delivered")), num(r.get("rejected")), num(r.get("invoiced"))
            po.setdefault(n, []).append(dict(
                po=n, line=str(r.get("line") or "").strip(), supplier=(r.get("supplier") or r.get("access_supplier") or "").strip(),
                part=(r.get("part") or "").strip(), desc=(r.get("description") or "").strip(), unit=(r.get("unit") or "").strip(), ordered=num(r.get("ordered")),
                received=max(0.0, dlv - rej), rejected=rej, to_receive=max(0.0, num(r.get("ordered")) - dlv), price=num(r.get("price")),
                # the PO line is only the fallback when the export has no deliveries file; then what Access has invoiced is
                # shown, not taken off (no delivery to count an invoice keyed in Access back to). With deliveries, see below.
                gross=num(r.get("price")), invoiced=0.0, access_invoiced=inv_, pid=f"ACCESS:{n}/{r.get('line')}", tolerance="",
                currency=(r.get("currency") or "GBP").strip(), date=(r.get("order_date") or "").strip(), closed=False, status=""))
    # each delivery Goods In booked in Access, as a receipt: the screen then matches an invoice delivery by delivery
    # (the supplier's delivery note, partial deliveries) exactly as it will against Sage X3's receipts after go-live.
    # 15 Dec (James: "it should absolutely behave as when we move to Sage X3"): what's awaiting invoice is what Access
    # hasn't invoiced - a delivery invoiced in Access is invoiced, as it would be in Sage X3, and one not invoiced yet just
    # waits. Only for an invoice Finance has keyed in Access already (its own entry is in what Access has invoiced) is that
    # quantity counted back ("back"): the delivery the invoice names, else the newest ones (_allocate_keyed).
    rc_by_part, slips, n_dv = {}, set(), 0
    fd = access_dvy_file(folder)
    if fd.exists():
        with open(fd, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                n, part = (r.get("po") or "").strip(), (r.get("part") or "").strip()
                q = num(r.get("qty"))
                if not n or not part or q <= 0:
                    continue
                n_dv += 1
                rec = str(r.get("receipt_no") or "").strip()
                rec = rec if rec not in ("", "0") else str(r.get("dvy_no") or r.get("id") or "").strip()
                slips.add(rec)
                rc_by_part.setdefault((n, part.upper()), []).append(dict(
                    receipt=f"GRN {rec}", line=str(r.get("id") or ""), po=n, rid=f"ACCESS-DVY:{r.get('id')}", pid="",
                    part=part, date=(r.get("dvy_date") or "").strip(), slip=(r.get("del_note") or "").strip(), url="",
                    received=q, returned=0.0, rejected=0.0, invoiced=min(q, num(r.get("invoiced"))),
                    access_invoiced=num(r.get("invoiced")), awaiting=max(0.0, q - num(r.get("invoiced"))),
                    back=min(q, num(r.get("invoiced"))), price=round(num(r.get("value")) / q, 5) if q else 0.0, supplier=""))
    pl_by_sup, pl_by_ref = {}, {}
    fp = access_pl_file(folder)
    if fp.exists():
        with open(fp, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                ref = _norm(r.get("ref"))
                if not ref:
                    continue
                it = dict(ref=(r.get("ref") or "").strip(), type=(r.get("type") or "").strip(), date=(r.get("pl_date") or "").strip(),
                          gross=(r.get("gross") or "").strip(), currency=(r.get("currency") or "").strip(),
                          supplier=(r.get("supplier") or r.get("access_supplier") or "").strip(), no=(r.get("access_no") or "").strip())
                pl_by_sup.setdefault((it["supplier"].upper(), ref), []).append(it)
                pl_by_ref.setdefault(ref, []).append(it)
    idx = dict(po=po, by_norm={_norm(p): p for p in po}, legacy={}, legacy_cand=set(), receipts_read=bool(n_dv), rc_by_pid={},
               rc_by_part=rc_by_part, receipt_lines=n_dv, receipts=len(slips), pl_read=fp.exists(), pl_by_sup=pl_by_sup,
               pl_by_ref=pl_by_ref,
               access=dict(file=str(f), at=dt.datetime.fromtimestamp(key).strftime("%d/%m/%y %H:%M"),
                           pos=len(po), lines=sum(len(v) for v in po.values()), deliveries=n_dv))
    _ACC[str(f)] = dict(key=key, idx=idx)
    return idx


def _access_info(env):
    st = (_settings().get("test_access") or {}).get(env) or {}
    A = _access_index()
    err = _jload(access_file().parent / "export_error.json", {})
    return dict(on=access_on(env), by=st.get("by", ""), at=st.get("at", ""), file=str(access_file()), until=TEST_UNTIL,
                every=round(ACCESS_MAX_AGE / 60), error=err.get("error", ""), error_at=err.get("at", ""),
                expired=dt.date.today().isoformat() >= TEST_UNTIL,
                exported=(A or {}).get("access", {}).get("at", ""), pos=(A or {}).get("access", {}).get("pos", 0),
                lines=(A or {}).get("access", {}).get("lines", 0), deliveries=(A or {}).get("access", {}).get("deliveries", 0))


# ---------------------------------------------------------------- 3c. goods received in Access before go-live (23 Dec)
# James: "it's [a] hybrid solution where we have to be able to cover [the] half way house ... YES, build Access matching".
# From go-live an invoice can be for goods Goods In booked in ACCESS: the go-live load moves only what was still to come, so
# Sage X3 has no delivery for them. They are matched against a FINAL COPY of Access's orders, deliveries and purchase
# ledger, taken once when Access stops (`access-final`, read-only on Access) into access\\final. Rules:
#   * every invoice is matched to Sage X3 first; one quoting an order in the final copy is matched to that too, and
#     _route decides which delivery it is for - by the delivery note, else when only one can be right. Never a guess: when
#     it could be either, it's a Check that says so.
#   * the copy never moves, so what each invoice takes from an Access delivery is counted here (_route_all): two invoices
#     can't both be matched to the same goods.
#   * an invoice already entered in Access before go-live is never matched again.
#   * a match to Access's goods has its own status ("access") and can't be created in Sage X3 - there is no receipt there.
#     Finance enters it against the accrual (how is Finance's and Acuity's decision) and marks it Done.
# Before go-live the same thing can be tried on one environment with a TRIAL copy (`access-final --trial`, access\\trial).
def _copy_dir(trial=False):
    return work_dir() / "access" / ("trial" if trial else "final")


def final_state(env):
    """Whether goods received in Access are matched on this environment now, and from which copy: {folder, trial, final,
    cut (the day Access stopped), at} - or None. From go-live: always, from the final copy - or, until that has been
    taken, from the last export the test switch made (said on the screen). Before: only where the trial is switched on."""
    live = dt.date.today().isoformat() >= TEST_UNTIL
    if live:
        d, is_final = _copy_dir(), True
        if not access_file(d).exists():
            d, is_final = work_dir() / "access", False
    else:
        if not ((_settings().get("trial_final") or {}).get(env) or {}).get("on"):
            return None
        d, is_final = _copy_dir(trial=True), False
    if not access_file(d).exists():
        return None
    about = _jload(d / "about.json", {})
    return dict(folder=d, trial=not live, final=is_final, cut=about.get("cut") or TEST_UNTIL,
                at=about.get("at") or dt.datetime.fromtimestamp(access_file(d).stat().st_mtime).isoformat(timespec="seconds"))


def _final_x(env, X, used=None):
    """The final copy as match() wants it: Access's orders and deliveries, with Sage X3's suppliers and invoices."""
    st = final_state(env)
    A = _access_index(st["folder"]) if st else None
    if not A:
        return None
    return dict(X, **dict(A, pl_read=False), basis="received", source="access", final=True, trial=st["trial"],
                used=used or {}, ledger=dict(sup=A["pl_by_sup"], ref=A["pl_by_ref"]), cut=st["cut"])


def _awaiting_totals(rows, deliveries):
    """What the copy holds awaiting invoice, for Finance to agree to the accrual: PO lines, and value by currency and by
    the year of the order (delivered less rejected less invoiced, at the PO price)."""
    n, by_cur, by_year = 0, {}, {}
    for r in rows:
        r = dict(zip(ACCESS_COLS, r))
        q = round(num(r["delivered"]) - num(r["rejected"]) - num(r["invoiced"]), 6)
        if q <= 0:
            continue
        n += 1
        cur = str(r["currency"] or "GBP").strip()
        by_cur[cur] = round(by_cur.get(cur, 0) + q * num(r["price"]), 2)
        y = str(r["order_date"] or "")[:4] or "?"
        by_year[y] = by_year.get(y, 0) + 1
    return dict(lines=n, value=by_cur, years=dict(sorted(by_year.items())))


def _as_at(rows, deliveries, pl, day):
    """For a TRIAL only: the copy as if Access had stopped on `day` (YYYY-MM-DD). Deliveries booked from that day on are
    left out; invoices DATED that day or later (the ledger holds the invoice's date, not the day it was keyed) are taken
    out of the ledger, and what they invoiced is put back as awaiting -
    found by matching each one that has been read, exactly as the Access test does."""
    d8 = day.replace("-", "")
    X = None
    for env in ENVS:
        if _x3(env).get("po"):
            X = dict(_x3(env))
            break
    A = _access_index()
    back, n = {}, 0
    if X is not None and A:
        X.update(A, basis="received", source="access")
        dups = _dups()
        waits = {x["rid"]: x["awaiting"] for v in A["rc_by_part"].values() for x in v}
        for f in sorted((work_dir() / "reads").glob("*.json")):
            rec = _jload(f, {})
            if not rec.get("data") or rec.get("error"):
                continue
            m = match(rec, X, dups)
            k = m.get("access_keyed") or {}
            if m.get("copy_of") or not k.get("found") or str(k.get("date") or "") < d8:
                continue
            n += 1
            for L in m["lines"]:
                for t in L.get("receipts") or []:
                    b = t["qty"] if t.get("back") else max(0.0, t["qty"] - waits.get(t["rid"], 0.0))
                    if b > 0:                         # only what Access counts as invoiced, never what was waiting anyway
                        back[t["line"]] = back.get(t["line"], 0) + b
    out_d, gone, freed = [], {}, {}
    for r in deliveries:
        r = dict(zip(ACCESS_DVY_COLS, r))
        k = (str(r["po"]).strip(), str(r["part"]).strip().upper())
        if str(r["dvy_date"] or "") >= d8:
            gone.setdefault(k, [0.0, 0.0])
            gone[k][0] += num(r["qty"])
            gone[k][1] += num(r["invoiced"])
            continue
        b = min(num(r["invoiced"]), back.get(str(r["id"]), 0.0))
        if b > 0:
            r["invoiced"] = round(num(r["invoiced"]) - b, 6)
            r["outstanding"] = round(num(r["outstanding"]) + b, 6)
            freed[k] = freed.get(k, 0.0) + b
        out_d.append([r.get(c, "") for c in ACCESS_DVY_COLS])
    out_r = []
    for r in rows:
        r = dict(zip(ACCESS_COLS, r))
        if str(r["order_date"] or "") >= d8:
            continue
        k = (str(r["po"]).strip(), str(r["part"]).strip().upper())
        if k in gone:                                 # the same part twice on a PO: taken off the first line, then the next
            t = min(num(r["delivered"]), gone[k][0])
            i = min(num(r["invoiced"]), gone[k][1])
            gone[k][0] -= t
            gone[k][1] -= i
            r["delivered"], r["invoiced"] = round(num(r["delivered"]) - t, 6), round(num(r["invoiced"]) - i, 6)
        if freed.get(k):
            t = min(num(r["invoiced"]), freed[k])
            freed[k] -= t
            r["invoiced"] = round(num(r["invoiced"]) - t, 6)
        out_r.append([r.get(c, "") for c in ACCESS_COLS])
    out_p = [r for r in pl or [] if str(dict(zip(ACCESS_PL_COLS, r))["pl_date"] or "") < d8]
    return out_r, out_d, out_p, n


def access_final(trial=False, again=False, as_at="", say=print, data=None):
    """Take the final copy of Access (once, when Finance and Goods In have stopped using it) - or a trial copy. Read-only on
    Access. The copy is written whole and then moved into place; an earlier final copy is kept beside it, never
    overwritten. data: (rows, deliveries, pl), given in tests."""
    dst = _copy_dir(trial)
    if as_at and not trial:
        raise ReadError("--as-at is for a trial copy only.")
    if as_at and not re.fullmatch(r"\d{4}-\d\d-\d\d", as_at):
        raise ReadError("--as-at wants a date as YYYY-MM-DD.")
    if access_file(dst).exists() and not trial and not again:
        raise ReadError(f"The final copy was taken already ({_jload(dst / 'about.json', {}).get('at', '?')}). Add --again to "
                        "take a newer one; the earlier copy is kept.")
    rows, deliveries, pl = data if data else _access_read(final=True, say=say)
    if not rows or not deliveries or not pl:
        raise ReadError(f"Not taken: Access gave {len(rows or [])} PO lines, {len(deliveries or [])} deliveries and "
                        f"{len(pl or [])} ledger invoices - all three are needed. Nothing was changed.")
    n_back = 0
    if as_at:
        rows, deliveries, pl, n_back = _as_at(rows, deliveries, pl, as_at)
    now = dt.datetime.now()
    tot = _awaiting_totals(rows, deliveries)
    about = dict(at=now.isoformat(timespec="seconds"), cut=as_at or (now.date().isoformat() if trial else TEST_UNTIL),
                 trial=trial, as_at=as_at, po_lines=len(rows), deliveries=len(deliveries), ledger=len(pl), awaiting=tot)
    tmp = dst.with_name(dst.name + "_new")
    if tmp.exists():
        shutil.rmtree(tmp)
    _write_csv(access_pl_file(tmp), ACCESS_PL_COLS, pl)
    _write_csv(access_dvy_file(tmp), ACCESS_DVY_COLS, deliveries)
    _write_csv(access_file(tmp), ACCESS_COLS, rows)
    _jsave(tmp / "about.json", about)
    if dst.exists():
        dst.rename(dst.with_name(f"{dst.name}_{now:%Y%m%d-%H%M%S}"))
    tmp.rename(dst)
    say(f"{'Trial' if trial else 'FINAL'} copy of Access taken: {len(rows):,} PO lines, {len(deliveries):,} deliveries, "
        f"{len(pl):,} purchase ledger invoices -> {dst}")
    say(f"Received and not invoiced: {tot['lines']:,} PO lines - "
        + (", ".join(f"{c} {v:,.2f}" for c, v in sorted(tot["value"].items())) or "none")
        + "  (by order year: " + ", ".join(f"{y} {c:,}" for y, c in tot["years"].items()) + ")")
    if as_at:
        say(f"As if Access had stopped on {as_at}: {n_back} invoice(s) dated from then on were counted back as not yet entered.")
    elif not trial:
        say("Agree that figure to Finance's accrual. An invoice entered in Access after this copy isn't in it.")
    return about


def _final_info(env):
    """For the screen: is it on, from which copy, and what the copy holds."""
    st = final_state(env)
    t = (_settings().get("trial_final") or {}).get(env) or {}
    trial_there = access_file(_copy_dir(True)).exists()
    live = dt.date.today().isoformat() >= TEST_UNTIL
    out = dict(on=bool(st), live=live, trial_there=trial_there, by=t.get("by", ""), set_at=t.get("at", ""), until=TEST_UNTIL,
               missing=live and not access_file(_copy_dir()).exists())
    if st:
        a = _jload(st["folder"] / "about.json", {})
        A = _access_index(st["folder"]) or {}
        out.update(trial=st["trial"], final=st["final"], cut=st["cut"], taken=st["at"], as_at=a.get("as_at", ""),
                   deliveries=A.get("receipt_lines", 0), pos=A.get("access", {}).get("pos", 0), awaiting=a.get("awaiting") or {})
    return out


def _x3(env):
    """Sage X3's purchase order lines, suppliers and products for one environment, indexed - and the legacy-number
    register (Access PO number -> Sage X3 PO). Rebuilt when any of the files changes; only what matching needs."""
    root = exports_root(env)
    files = {n: newest(root, n) for n in ("po_lines", "suppliers", "products") + CAPTURE_SETS}
    regs = [REGISTER.with_name(f"{REGISTER.stem}_{env}{REGISTER.suffix}"), REGISTER]
    key = tuple((n, str(f), f.stat().st_mtime if f else 0) for n, f in files.items()) + tuple(
        r.stat().st_mtime if r.exists() else 0 for r in regs)
    hit = _X3.get(env)
    if hit and hit["key"] == key:
        return hit
    po = {}
    for r in rows_of(files["po_lines"]):
        pid = str(g(r, "purchaseOrder.id", "purchaseOrder")).strip()
        if not pid:
            continue
        po.setdefault(pid, []).append(dict(
            po=pid, line=str(g(r, "lineNumber")).strip(), supplier=str(g(r, "orderFromSupplier._id")).strip(),
            part=str(g(r, "product.code")).strip(), desc=str(g(r, "productDescriptionInUserLanguage") or ""),
            unit=str(g(r, "purchaseUnit.code") or ""), ordered=num(r.get("quantityInPurchaseUnitOrdered")),
            received=num(r.get("quantityInPurchaseUnitReceived")),
            to_receive=num(r.get("remainingQuantityToReceiveInPurchaseUnit")),
            # 9 Dec: the price compared is the NET price (after the PO line's discounts) where Sage X3 gives it -
            # what Sage X3 invoices at; the gross price is kept to recognise an invoice printing gross less discount
            price=num(r.get("netPrice")) or num(r.get("grossPrice")), gross=num(r.get("grossPrice")),
            invoiced=num(r.get("quantityInPurchaseUnitInvoiced")), pid=str(g(r, "_id") or "").strip(),
            tolerance=str(g(r, "matchingTolerance.code") or ""),
            currency=str(g(r, "currency.code") or ""), date=str(g(r, "orderDate") or "")[:10],
            closed=str(g(r, "isClosed")).lower() in ("true", "1", "yes"), status=str(g(r, "lineStatus") or "")))
    by_norm = {_norm(p): p for p in po}
    sup, by_vat, by_name = {}, {}, {}
    for r in rows_of(files["suppliers"]):
        c = str(g(r, "_id", "code")).strip()
        if not c:
            continue
        nm = str(g(r, "companyName1", "shortCompanyName") or "")
        sup[c] = dict(code=c, name=nm, vat=" ".join(x for x in (str(g(r, "europeanUnionVatNumber") or ""),
                                                                 str(g(r, "vatNumber") or "")) if x.strip()))
        for v in (g(r, "europeanUnionVatNumber"), g(r, "vatNumber")):
            if _vat(v) and len(_vat(v)) >= 6:
                by_vat.setdefault(_vat(v), set()).add(c)
        for n in (nm, g(r, "shortCompanyName")):
            if _name(n):
                by_name.setdefault(_name(n), set()).add(c)
    prod = {}
    for r in rows_of(files["products"]):
        c = str(g(r, "code")).strip()
        if c:
            prod[c.upper()] = " ".join(str(g(r, k) or "") for k in ("localizedDescription1", "localizedDescription2",
                                                                    "localizedDescription3", "description1")).strip()
    # the register pairs Access numbers with the Sage X3 numbers of the environment the load went into: a per-
    # environment copy (legacy_numbers_uat.csv / _mig.csv beside it) wins; an entry counts only if that Sage X3 PO is
    # here AND with the same supplier - so SDI Mig's numbers are never taken for We are SDI's, or the other way round
    reg = REGISTER.with_name(f"{REGISTER.stem}_{env}{REGISTER.suffix}")
    reg = reg if reg.exists() else REGISTER
    legacy, cand = {}, set()
    try:
        with open(reg, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                x3n = (r.get("X3 number") or "").strip()
                if (r.get("Kind") or "").strip().upper() != "PO" or not x3n:
                    continue
                acc = (r.get("Account") or "").strip()
                ok = x3n in po and (not acc or any(ln["supplier"] == acc for ln in po[x3n]))
                legacy.setdefault(_norm(r.get("Access number")), {})[x3n] = ok
                if (r.get("How matched") or "").startswith("Candidate"):     # 15 Dec: not certain - pick by the lines
                    cand.add((_norm(r.get("Access number")), x3n))
    except OSError:
        reg = None
    # 9 Dec: each receipt (a delivery Goods In booked in, with the supplier's delivery note) and its lines, indexed by
    # the PO line they were booked against - Sage X3's own link (purchaseOrderLine._id) where both sides have it,
    # else the PO and the part
    hdr = {}
    for r in rows_of(files["po_receipts"]):
        rid = str(g(r, "id")).strip()
        if rid:
            hdr[rid] = dict(slip=str(g(r, "supplierPackingSlip") or "").strip(), date=str(g(r, "receiptDate") or "")[:10],
                            slip_date=str(g(r, "supplierPackingSlipDate") or "")[:10], url=str(g(r, "recordUrl") or ""))
    rc_by_pid, rc_by_part, n_rc = {}, {}, 0
    for r in rows_of(files["po_receipt_lines"]):
        rid = str(g(r, "purchaseReceipt.id")).strip()
        if not rid:
            continue
        n_rc += 1
        h = hdr.get(rid, {})
        rec_, ret, rej, inv_ = (num(r.get(k)) for k in ("quantityInPurchaseUnitReceived", "quantityInPurchaseUnitReturned",
                                                        "quantityInPurchaseUnitRejected", "quantityInPurchaseUnitInvoiced"))
        x = dict(receipt=rid, line=str(g(r, "lineNumber")).strip(), po=str(g(r, "purchaseOrder.id")).strip(),
                 rid=str(g(r, "_id") or "").strip(),
                 pid=str(g(r, "purchaseOrderLine._id") or "").strip(), part=str(g(r, "product.code")).strip(),
                 date=str(g(r, "receiptDate") or "")[:10] or h.get("date", ""), slip=h.get("slip", ""), url=h.get("url", ""),
                 received=rec_, returned=ret, rejected=rej, invoiced=inv_,
                 # awaiting invoice: booked in, less returned, rejected and already invoiced - rejected is taken off
                 # too (the cautious side: if Sage X3's received already leaves it out, the line shows Check, never a
                 # wrong Matched)
                 awaiting=round(max(0.0, rec_ - ret - rej - inv_), 6),
                 price=num(r.get("netPrice")) or num(r.get("grossPrice")),
                 supplier=str(g(r, "supplier._id") or g(r, "billBySupplier._id") or "").strip())
        if x["pid"]:
            rc_by_pid.setdefault(x["pid"], []).append(x)
        rc_by_part.setdefault((x["po"], x["part"].upper()), []).append(x)
    # the supplier's invoice number as Sage X3 holds it (supplierSourceDocument) - purchase invoices and the ledger's
    # supplier invoices - for "already in Sage X3"
    xinv, itype_use, pinv_url = {}, {}, {}
    for n in ("purchase_invoices", "supplier_invoices"):
        for r in rows_of(files[n]):
            if n == "purchase_invoices" and g(r, "recordUrl"):
                pinv_url[str(g(r, "id")).strip()] = str(g(r, "recordUrl"))
            tc = str(g(r, "invoiceType.code") or "").strip()
            if tc:                                   # 9 Dec: which invoice type Sage X3's own invoices use
                itype_use[tc] = itype_use.get(tc, 0) + 1
            sup_, doc = str(g(r, "billBySupplier._id") or "").strip(), _norm(g(r, "supplierSourceDocument"))
            if sup_ and doc:
                xinv.setdefault((sup_, doc), {})[str(g(r, "id")).strip()] = dict(
                    kind="purchase invoice" if n == "purchase_invoices" else "supplier invoice",
                    status=str(g(r, "status") or ""), date=str(g(r, "sourceDocumentDate") or "")[:10])
    itypes = [dict(code=str(g(r, "code") or "").strip(), name=str(g(r, "localizedDescription") or ""),
                   category=str(g(r, "purchaseInvoiceCategory") or g(r, "invoiceCategory") or ""))
              for r in rows_of(files["purchase_invoice_types"]) if str(g(r, "code") or "").strip()]
    out = dict(key=key, env=env, po=po, by_norm=by_norm, sup=sup, by_vat=by_vat, by_name=by_name, prod=prod,
               legacy=legacy, legacy_cand=cand, itypes=itypes, itype_use=itype_use, pinv_url=pinv_url, days={n: (f.parent.name if f else "") for n, f in files.items()},
               register=bool(reg), register_file=str(reg or ""),
               receipts_read=bool(files["po_receipt_lines"]), receipt_lines=n_rc, receipts=len(hdr),
               rc_by_pid=rc_by_pid, rc_by_part=rc_by_part,
               invoices_read=bool(files["purchase_invoices"] or files["supplier_invoices"]), xinv=xinv,
               x3_invoices=sum(len(v) for v in xinv.values()))
    _X3[env] = out
    return out


# ---------------------------------------------------------------- 4. matching one invoice
def _n(v):
    s = str(v or "").replace(",", "").replace("£", "").replace("€", "").replace("$", "").strip()
    if s.endswith("-"):
        s = "-" + s[:-1]
    try:
        return float(s)
    except ValueError:
        return None


def _words(s):
    return {w for w in re.findall(r"[a-z0-9]+", str(s or "").lower()) if len(w) >= 3}


CARRIAGE = re.compile(r"\b(carriage|delivery|freight|frt|postage|shipping|transport|courier|haulage|p\s*&\s*p)\b", re.I)


def _pick_candidate(d, X, cands):
    """15 Dec: of the Sage X3 POs an Access PO number could be (register 'Candidate' rows), the one whose lines best fit
    the invoice's - part code, unit price, quantity; then the one with deliveries booked; then the lowest number.
    -> (PO, a few words on why it won when it was close)."""
    inv = []
    for ln in d.get("lines") or []:
        q, p, net = _n(ln.get("quantity")), _n(ln.get("unit_price")), _n(ln.get("net_amount"))
        if p is None and q and net is not None:
            p = net / q
        inv.append((({_norm(ln.get("our_part_code")), _norm(ln.get("supplier_code"))} - {""}), _norm(ln.get("description")), q, p))
    ranked = []
    for po in cands:
        lines, score = X["po"].get(po, []), 0.0
        for codes, desc, q, p in inv:
            best = 0.0
            for b in lines:
                s_ = 0.0
                pc = _norm(b["part"])
                if pc and (pc in codes or (desc and pc in desc)):
                    s_ += 5
                if p is not None and b["price"] and abs(p - b["price"]) <= PRICE_TOL:
                    s_ += 3
                if q is not None and b["ordered"] and abs(q - b["ordered"]) < 1e-9:
                    s_ += 1
                best = max(best, s_)
            score += best
        booked = any(b.get("pid") in X.get("rc_by_pid", {}) or (po, b["part"].upper()) in X.get("rc_by_part", {}) for b in lines)
        ranked.append((-score, 0 if booked else 1, _natural(po), po, booked))
    ranked.sort()
    top = ranked[0]
    tie = len(ranked) > 1 and ranked[1][0] == top[0]
    return top[3], ("; as close as another, it has deliveries booked" if tie and top[4] and not ranked[1][4] else
                    "; as close as another, the lowest number" if tie else "")


def _natural(s):
    return [int(t) if t.isdigit() else t for t in re.findall(r"\d+|\D+", str(s))]


def _find_pos(d, X):
    """The Sage X3 POs an invoice names: Sage X3's own numbers, or an Access number through the register."""
    found, notes = [], []
    seen = set()
    names = [p for p in (d.get("po_numbers") or []) if str(p).strip()]
    names += [ln.get("po_number") for ln in (d.get("lines") or []) if str(ln.get("po_number") or "").strip()]
    for raw in names:
        n = _norm(raw)
        if not n or n in seen:
            continue
        seen.add(n)
        # 15 Dec (the overnight read): suppliers print SDI's PO as "PO5031209", "PO-5031062", "JL-5031117"... - when the
        # whole text isn't a PO number, the number in it is tried (Access POs are 5 to 7 digits)
        if n not in X["by_norm"] and n not in X["legacy"]:
            inner = [g for g in re.findall(r"\d{5,7}", n) if g in X["by_norm"] or g in X["legacy"]]
            if inner:
                notes.append(f"{raw} read as PO {inner[0]}")
                n = inner[0]
                seen.add(n)
        hits = []
        if n in X["by_norm"]:
            hits = [X["by_norm"][n]]
        elif n in X["legacy"]:
            hits = sorted(p for p, ok in X["legacy"][n].items() if ok)
            cands = [p for p in hits if (n, p) in X.get("legacy_cand", set())]
            if cands:
                best, why = _pick_candidate(d, X, cands)
                hits = [best]
                notes.append(f"{raw} is the Access number of {best} - " + (
                    f"the one of {len(cands)} possible Sage X3 POs ({', '.join(cands)}) whose lines match the invoice"
                    f"{why}" if len(cands) > 1 else "a candidate the register couldn't be certain of")
                    + " (legacy-number register)")
            elif hits:
                notes.append(f"{raw} is the Access number of {', '.join(hits)} (legacy-number register)")
            else:
                notes.append(f"{raw} is the Access number of {', '.join(sorted(X['legacy'][n]))} in the register, but "
                             f"that PO isn't in {ENVS[X['env']]}'s Sage X3 data with that supplier")
        elif len(n) >= 6:
            hits = [p for k, p in X["by_norm"].items() if k.endswith(n) and len(n) >= len(k) - 4]
        if hits:
            found += [h for h in hits if h not in found]
        elif n not in X["legacy"]:
            notes.append(f"{raw}: no such PO in Sage X3 ({ENVS[X['env']]})"
                         + ("" if X["register"] else " - and no legacy-number register on the server yet"))
    return found, notes


def _receipt_lines(X, b):
    """The receipt lines booked against one PO line: by Sage X3's own link where both sides have it, else PO + part."""
    if b.get("pid") and b["pid"] in X.get("rc_by_pid", {}):
        return X["rc_by_pid"][b["pid"]]
    out = [x for x in X.get("rc_by_part", {}).get((b["po"], b["part"].upper()), [])
           if not (b.get("pid") and x["pid"] and x["pid"] != b["pid"])]
    used = X.get("used")                             # 23 Dec: what other invoices took from Access's final copy
    if used:
        out = [dict(x, awaiting=round(max(0.0, x["awaiting"] - sum(q for _i, _n, q in used[x["rid"]])), 6),
                    taken=[(n_, q) for _i, n_, q in used[x["rid"]]]) if x["rid"] in used else x for x in out]
    return out


def _taken_by(pool):
    t = sorted({n_ for x in pool for n_, _q in x.get("taken") or []})
    q = sum(q for x in pool for _n, q in x.get("taken") or [])
    return f" - {q:g} matched to invoice {', '.join(t)} on this screen" if t else ""


def _allocate(q, rl, notes):
    """Capture's 'Select Delivery By Order': the invoice quantity taken from the receipts' quantity awaiting invoice,
    oldest first. When the invoice names a delivery note that Goods In booked for this PO line, ONLY those deliveries
    count - so an invoice for a delivery that's invoiced already shows 'already invoiced', never quietly takes another
    delivery's quantity. Returns (covered, taken, awaiting, the receipts used, whether by delivery note)."""
    named = [x for x in rl if x["slip"] and _norm(x["slip"]) in notes]
    pool = named or rl
    order = sorted(pool, key=lambda x: (x["date"] or "9", x["receipt"], x["line"]))
    left, taken = q, []
    for x in order:
        if left <= 1e-9:
            break
        if x["awaiting"] <= 1e-9:
            continue
        t = min(left, x["awaiting"])
        taken.append(dict(receipt=x["receipt"], line=x["line"], qty=round(t, 6), slip=x["slip"], date=x["date"],
                          awaiting=x["awaiting"], price=x["price"], rid=x.get("rid", ""), url=x.get("url", "")))
        left -= t
    return left <= 1e-9, taken, round(sum(x["awaiting"] for x in pool), 6), pool, bool(named)


def _allocate_keyed(q, rl, notes):
    """15 Dec, the Access test switch, for an invoice Finance has keyed in Access already: Access counts this very invoice
    in what it has invoiced, so its deliveries are counted back for it - those it names by delivery note in full; else the
    quantity Access hasn't invoiced first (oldest first, as Sage X3), then what Access has invoiced, newest delivery first
    (an invoice follows its delivery). Same answer as _allocate."""
    named = [x for x in rl if x["slip"] and _norm(x["slip"]) in notes]
    if named:
        return _allocate(q, [dict(x, awaiting=x["awaiting"] + x.get("back", 0.0)) for x in named], notes)
    left, taken = q, []
    first = sorted(rl, key=lambda x: (x["date"] or "9", x["receipt"], x["line"]))
    then = sorted(rl, key=lambda x: (x["date"] or "", x["receipt"], x["line"]), reverse=True)
    for phase, order in (("awaiting", first), ("back", then)):
        for x in order:
            if left <= 1e-9:
                break
            have = x.get(phase, 0.0)
            if have <= 1e-9:
                continue
            t = min(left, have)
            taken.append(dict(receipt=x["receipt"], line=x["line"], qty=round(t, 6), slip=x["slip"], date=x["date"],
                              awaiting=have, price=x["price"], rid=x.get("rid", ""), url=x.get("url", ""),
                              back=phase == "back"))
            left -= t
    return left <= 1e-9, taken, round(sum(x["awaiting"] + x.get("back", 0.0) for x in rl), 6), rl, False


def _unit_factor(a, b):
    """15 Dec (the self-test: one supplier 500 x 0.6235 against the PO's 10 x 31.18; another 40.71 per 100 against 0.4071;
    a third 6 x 8.90 against 1 x 53.40): the same goods priced in a different unit. The line's value must equal
    a whole number of the PO's units at the PO's price, and the units must differ by a clean factor (50, 100, 1000 or
    1/2) - so a price rise is never taken for it. Returns (quantity in the PO line's units, how) or None."""
    net, p, q, P = a["net"], a["p"], a["q"], b["price"]
    if not (net and p and q and P and P > 0):
        return None
    tol = max(TOTAL_TOL, abs(net) * 0.002)
    clean = lambda r: (r >= 1.5 and abs(r - round(r)) <= 0.01 * r) or (0 < r <= 0.67 and abs(1 / r - round(1 / r)) <= 0.01 / r)
    if abs(q * P - net) <= tol and p / P >= 1.5 and clean(p / P):        # priced per 100 / 1000, counted in the PO's units
        return q, f"priced per {round(p / P):g} on the invoice: {q:g} x {P:.4g} = {net:.2f}, as the PO"
    n = net / P                                                          # counted in packs, or in smaller units
    if n >= 0.999 and abs(n - round(n)) <= max(0.01, n * 0.002) and abs(round(n) * P - net) <= tol and clean(q / round(n)):
        return float(round(n)), (f"{q:g} on the invoice at {p:.4g} = {round(n):g} of the PO's units at {P:.4g} "
                                  f"({net:.2f}): priced in a different unit")
    return None


_PN = {}


def _prod_norm(X):
    """Every SDI product code in the environment, normalised - so the supplier's own code can be told from SDI's."""
    pr = X.get("prod") or {}
    if _PN.get("id") != id(pr):
        _PN.update(id=id(pr), s={_norm(k) for k in pr})
    return _PN["s"]


_CODES = {}


def _codes():
    """15 Dec: the supplier's own part codes paired with SDI's, learned when a match that relied on one is created in
    Sage X3 - {supplier: {their code (normalised): SDI part}}."""
    f = work_dir() / "supplier_codes.json"
    try:
        m = f.stat().st_mtime
    except OSError:
        return {}
    if _CODES.get("m") != m:
        _CODES.update(m=m, d=_jload(f, {}))
    return _CODES.get("d") or {}


def _learn_codes(m):
    sup = (m.get("supplier") or {}).get("code", "")
    new = [(c["learn"], L["po"]["part"]) for L in m.get("lines") or [] if L.get("po")
           for c in L.get("checks") or [] if c.get("learn")]
    if not (sup and new):
        return
    allc = _jload(work_dir() / "supplier_codes.json", {})
    allc.setdefault(sup, {}).update(dict(new))
    _jsave(work_dir() / "supplier_codes.json", allc)


def _x3_dup(d, X, sup):
    """Sage X3 invoices from this supplier with this invoice number (the supplier's number, supplierSourceDocument)."""
    n = _norm(d.get("invoice_number"))
    return X.get("xinv", {}).get((sup, n), {}) if sup and n else {}


# 15 Dec (the self-test's lines file, round 3): helpers for pairing invoice lines with PO lines by value
CARR_PART = re.compile(r"carriage|courier|freight|postage|delivery|transport|haulage", re.I)
# Finance's price tolerance (D1, to confirm): an invoice price BELOW the PO's is taken, with a note, when the line is
# certainly the PO line (the part code, the only line left, or within 2%) - Sage X3 books the invoice's price. Set
# PINV_LOWER_PRICE=check on the server to make every price below the PO a Check again.
LOWER_PRICE_OK = (os.environ.get("PINV_LOWER_PRICE") or "note").strip().lower() != "check"


def _carr_po(b):
    return bool(CARR_PART.search(b.get("part") or "") or CARRIAGE.search(b.get("desc") or ""))


def _po_desc_norm(X, b):
    return _norm(b.get("desc")) + "|" + _norm((X.get("prod") or {}).get((b.get("part") or "").upper(), ""))


def _whole(x):
    return x >= 0.999 and abs(x - round(x)) <= max(0.001, x * 1e-4)


def _qmax(b):
    return max(b.get("received") or 0, b.get("ordered") or 0)


def _qopts(b):
    """The quantities a PO line's value can stand for: awaiting invoice, delivered, ordered."""
    aw = max(0.0, (b.get("received") or 0) - (b.get("invoiced") or 0))
    return [x for x in dict.fromkeys((aw, b.get("received") or 0, b.get("ordered") or 0)) if x > 0]


def _split(a, po_lines, cand):
    """One invoice line for several PO lines: the only set of 2 to 6 of them whose value (each at its price for what's
    awaiting invoice) is the line's value - and, when the line has a quantity, whose quantities add up to it.
    -> [(PO line index, quantity, value)] or None."""
    net, q = a["net"], a["q"]
    tol = max(TOTAL_TOL, abs(net) * 0.001)
    vals = []
    for j in cand:
        b = po_lines[j]
        qs = _qopts(b)
        if b["price"] > 0 and qs:
            vals.append((j, qs[0], round(b["price"] * qs[0], 2)))
    sols = []
    for k in range(2, min(6, len(vals)) + 1):
        for combo in combinations(vals, k):
            if abs(sum(v for _j, _q, v in combo) - net) <= tol and (
                    q in (None, 1) or abs(sum(x for _j, x, _v in combo) - q) <= 1e-6):
                sols.append(list(combo))
                if len(sols) > 1:
                    return None
    return sols[0] if sols else None


def _qty_check(X, res, b, q_use, rl, notes_dn, basis, tag, out, d):
    """The invoice quantity (in the PO line's units) against what's awaiting invoice: the deliveries booked in for the
    PO line (Capture's match), or the PO line in test mode, or its totals before receipts are read. -> receipts taken."""
    alloc = []
    if X.get("receipts_read") and (rl or basis != "ordered"):
        # 9 Dec: Capture's match - the invoice line against the DELIVERIES booked in for it, their quantity
        # awaiting invoice (booked in, less returned / rejected / already invoiced), in Sage X3's purchase receipts
        keyed = X.get("source") == "access" and (res.get("access_keyed") or {}).get("found")
        ok, alloc, waiting, pool, by_dn = (_allocate_keyed if keyed else _allocate)(q_use, rl, notes_dn)
        if keyed and not by_dn:
            by_dn = bool([x for x in rl if x["slip"] and _norm(x["slip"]) in notes_dn])
        on = f" for delivery note {', '.join(sorted({x['slip'] for x in pool}))}" if by_dn else ""
        if X.get("final") and b.get("rejected") and ok:
            # 23 Dec: Access's deliveries don't say which one a rejected quantity came from, so on a PO line with goods
            # rejected the line's own total has to cover the invoice too
            mine = sum(q for x in rl for _n, q in x.get("taken") or [])
            left = round(b["received"] - (b.get("access_invoiced") or 0) - mine, 6)
            if q_use > left + 1e-9:
                why = (f"{b['rejected']:g} of the goods on this PO line were rejected in Access: {q_use:g} invoiced, only "
                       f"{max(0.0, left):g} accepted and not invoiced")
                out.append(dict(ok=False, what="Rejected", detail=why))
                res["reasons"].append(f"{tag}: {why}")
        if ok:
            out.append(dict(ok=True, what="Delivery", detail="; ".join(
                (f"{t['qty']:g} on {t['receipt']} (invoiced in Access - by this invoice, keyed there)" if t.get("back")
                 else f"{t['qty']:g} of {t['awaiting']:g} awaiting invoice on {t['receipt']}") for t in alloc)))
        elif not rl:
            why = ("no delivery booked in Access for this PO line" if X.get("source") == "access" else
                   "no receipt in Sage X3 for this PO line - the goods aren't booked in yet")
            out.append(dict(ok=False, what="Delivery", detail=why))
            res["reasons"].append(f"{tag}: {why}")
        elif waiting <= 1e-9:
            inv_ = sum(x["invoiced"] for x in pool)
            why = (f"nothing left to invoice{on}: {sum(x['received'] for x in pool):g} booked in, {inv_:g} invoiced in Access"
                   f"{_taken_by(pool)}" if _taken_by(pool) else
                   f"already invoiced - every {'delivery' if X.get('source') == 'access' else 'receipt'}"
                   f"{on or ' for this PO line'} is invoiced in {'Access' if X.get('source') == 'access' else 'Sage X3'} "
                   f"({sum(x['received'] for x in pool):g} booked in, {inv_:g} invoiced)")
            out.append(dict(ok=False, what="Delivery", detail=why))
            res["reasons"].append(f"{tag}: {why}")
        else:
            why = (f"{q_use:g} invoiced, only {waiting:g} awaiting invoice on {len(pool)} receipt(s){on} "
                   f"({sum(x['received'] for x in pool):g} booked in, {sum(x['invoiced'] for x in pool):g} already invoiced)"
                   f"{_taken_by(pool)}")
            out.append(dict(ok=False, what="Delivery", detail=why))
            res["reasons"].append(f"{tag}: {why}")
        if alloc and notes_dn:
            slips = {_norm(t["slip"]) for t in alloc if t["slip"]}
            if slips & notes_dn:
                out.append(dict(ok=True, what="Delivery note", detail=", ".join(sorted({t['slip'] for t in alloc if t['slip']}))))
            elif not slips:
                out.append(dict(ok=None, what="Delivery note", detail="the invoice gives "
                                + ", ".join(d.get("delivery_note_numbers") or []) + "; the receipt has none (Goods In "
                                "didn't enter the supplier's delivery note)"))
            else:
                out.append(dict(ok=None, what="Delivery note", detail="the invoice gives "
                                + ", ".join(d.get("delivery_note_numbers") or []) + "; the receipt has "
                                + ", ".join(sorted({t['slip'] for t in alloc if t['slip']}))))
    elif basis == "ordered":            # the pre-go-live test switch: the PO line's quantity, not receipts
        if q_use <= b["ordered"] + 1e-9:
            out.append(dict(ok=True, what="Ordered (TEST)", detail=f"{q_use:g} invoiced, {b['ordered']:g} on the PO "
                                                                  f"line - receipts not checked ({b['received']:g} received)"))
        else:
            out.append(dict(ok=False, what="Ordered (TEST)", detail=f"{q_use:g} invoiced, only {b['ordered']:g} on the PO line"))
            res["reasons"].append(f"{tag}: {q_use:g} invoiced, only {b['ordered']:g} on the PO line (test mode)")
    elif q_use <= b["received"] - b.get("invoiced", 0) + 1e-9:      # receipts not read yet: the PO line's totals
        out.append(dict(ok=True, what="Received", detail=f"{q_use:g} invoiced, {b['received']:g} received"
                        + (f", {b['invoiced']:g} already invoiced" if b.get("invoiced") else "")
                        + " - each receipt not read yet"))
    elif b.get("invoiced"):
        out.append(dict(ok=False, what="Received", detail=f"{q_use:g} invoiced, {b['received']:g} received of which "
                                                          f"{b['invoiced']:g} already invoiced"))
        res["reasons"].append(f"{tag}: {q_use:g} invoiced, {b['received']:g} received, {b['invoiced']:g} already invoiced")
    else:
        out.append(dict(ok=False, what="Received", detail=f"{q_use:g} invoiced, only {b['received']:g} received"))
        res["reasons"].append(f"{tag}: {q_use:g} invoiced, only {b['received']:g} received")
    return alloc


def match(rec, X, dups=None):
    """Matched / check / no_po / not_read, with every check and its reason."""
    d = rec.get("data") or {}
    res = dict(status="", reasons=[], checks=[], lines=[], pos=[], supplier=None, notes=[])
    basis = X.get("basis", "received")
    res["test"] = basis == "ordered" or (X.get("source") == "access" and not X.get("final")) or bool(X.get("trial"))
    res["source"] = X.get("source", "x3")
    if rec.get("error") or not d:
        res.update(status="not_read", reasons=[rec.get("error") or "Not read."])
        return res
    kind = (d.get("document_type") or "").lower()
    if kind not in ("invoice", "credit_note", ""):
        res.update(status="not_read", reasons=[f"Not an invoice: Claude read it as a {kind.replace('_', ' ')}."])
        return res

    def chk(ok, what, detail=""):
        res["checks"].append(dict(ok=ok, what=what, detail=detail))
        if ok is False:
            res["reasons"].append(f"{what}: {detail}" if detail else what)

    # 15 Dec (the self-test, fix 1): the same PDF saved twice - same supplier, invoice number and total. The first one read
    # is the invoice; a later one is a copy with nothing to do. A different total is a real question (Check, below).
    dk = _dupkey(d)
    grp = sorted(({"id": x} if isinstance(x, str) else x for x in (dups or {}).get(dk, [])),
                 key=lambda x: (x.get("at") or "", x.get("id") or ""))
    others = [x for x in grp if x.get("id") != rec.get("id")]
    g0 = _n(d.get("gross_total"))
    same_doc = bool(dk[1] and others and g0 is not None and all(
        x.get("gross") is not None and abs(abs(x["gross"]) - abs(g0)) <= TOTAL_TOL for x in others))
    if same_doc and grp[0].get("id") != rec.get("id"):
        res.update(status="not_read", copy_of=grp[0].get("id"),
                   reasons=[f"A copy: the same invoice ({d.get('invoice_number')}, same supplier and total) was read first "
                            f"from {grp[0].get('name') or 'another PDF'} - that one is the invoice; nothing to do with this copy."])
        return res

    if (d.get("readable") or "").lower() in ("partly", "no"):
        chk(False, "Readable", f"only partly - {d.get('notes') or 'see the PDF'}")
    if kind == "credit_note":
        chk(False, "Credit note", "credit notes aren't matched yet - enter it by hand in Sage X3")
    chk(bool(d.get("invoice_number")), "Invoice number", d.get("invoice_number") or "not found on the document")
    # 15 Dec (the self-test: invoice 8144 read as 249.48, keyed in Access as 498.96 - the PDF held two invoices and
    # only the first was read): a PDF with more than one invoice is never matched as one. The same invoice printed twice
    # (a "copy" page) is only noted. PDFs read before this field existed say nothing - "Read again" fills it in.
    oth = [str(x).strip() for x in d.get("other_invoice_numbers") or [] if str(x).strip()]
    diff_oth = [x for x in oth if _norm(x) != _norm(d.get("invoice_number"))]
    if diff_oth:
        chk(False, "More than one invoice", f"this PDF also holds {', '.join(diff_oth)} - only {d.get('invoice_number') or 'the first'} "
                                            "was read: save each invoice as its own PDF and read them, or enter them by hand")
    elif oth:
        chk(None, "More than one invoice", f"invoice {d.get('invoice_number')} is printed {len(oth) + 1} times in this PDF (a copy "
                                           "page) - read once; make sure it isn't keyed twice")
    chk(bool(d.get("invoice_date")), "Invoice date", d.get("invoice_date") or "not found on the document")
    # the supplier, from the invoice itself (VAT number first, then name)
    inv_sup, how = set(), ""
    if _vat(d.get("supplier_vat_number")) in X["by_vat"]:
        inv_sup, how = X["by_vat"][_vat(d["supplier_vat_number"])], "VAT number"
    elif _name(d.get("supplier_name")) in X["by_name"]:
        inv_sup, how = X["by_name"][_name(d["supplier_name"])], "name"
    pos, notes = _find_pos(d, X)
    res["notes"] += notes
    res["pos"] = pos
    po_lines = [ln for p in pos for ln in X["po"][p]]
    notes_dn = {_norm(x) for x in (d.get("delivery_note_numbers") or []) if _norm(x)}
    po_sup = sorted({ln["supplier"] for ln in po_lines if ln["supplier"]})
    if po_sup:
        res["supplier"] = dict(code=po_sup[0], name=X["sup"].get(po_sup[0], {}).get("name", ""), how="the PO")
        if inv_sup and not (inv_sup & set(po_sup)):
            chk(False, "Supplier", f"the invoice's {how} is {', '.join(sorted(inv_sup))}; the PO is with "
                                   f"{', '.join(po_sup)}")
        else:
            chk(True, "Supplier", f"{po_sup[0]} (the PO" + (f"; the invoice's {how} agrees)" if inv_sup else ")"))
    elif inv_sup:
        c = sorted(inv_sup)[0]
        res["supplier"] = dict(code=c, name=X["sup"].get(c, {}).get("name", ""), how=f"the invoice's {how}")
    sup_c = (res.get("supplier") or {}).get("code", "")
    dup_hit = _x3_dup(d, X, sup_c) if X.get("invoices_read") else {}
    if not X.get("invoices_read"):
        chk(None, "Already in Sage X3", "not checked yet - Sage X3's purchase and supplier invoices aren't read yet")
    elif not dup_hit and sup_c and d.get("invoice_number"):
        chk(True, "Already in Sage X3", f"no Sage X3 invoice from {sup_c} has the number {d.get('invoice_number')}")
    if X.get("pl_read") and d.get("invoice_number"):     # 15 Dec, Access test switch: what Finance keyed in Access
        n_ = _norm(d.get("invoice_number"))
        hits = X["pl_by_sup"].get((sup_c.upper(), n_)) or (X["pl_by_ref"].get(n_) if len(X["pl_by_ref"].get(n_, [])) == 1 else [])
        if hits:
            h = hits[0]
            g_read, g_acc = _n(d.get("gross_total")), _n(h["gross"])
            same = None if g_read is None or g_acc is None else abs(abs(g_read) - abs(g_acc)) <= 0.05
            # 15 Dec (the self-test: one supplier's EUR 780.00 keyed as 674.16, another's EUR 1,949.00 as 1,684.53 - both
            # x 0.8643): Access's ledger keeps the gross in pounds, so a foreign-currency invoice can't be compared with it
            fx = (d.get("currency") or "GBP").strip().upper() not in ("", "GBP")
            if fx:
                same = None
            res["access_keyed"] = dict(found=True, date=h["date"], gross=h["gross"], same_gross=same, type=h["type"])
            res["checks"].append(dict(ok=same, what="Keyed in Access",
                                      detail=f"{h['type']} {h['ref']} on {h['date'][6:8]}/{h['date'][4:6]}/{h['date'][2:4]}"
                                             + (f", gross {abs(g_acc):,.2f}" + (" in GBP - Access keeps foreign-currency "
                                                "invoices in pounds, so it isn't compared" if fx else "") if g_acc is not None else "")
                                             + ("" if same is None else " - the same as read" if same else
                                                f" - read {g_read:,.2f}: check the reading")))
            if same is False:
                # 15 Dec (the self-test: invoice 8144 read as 249.48, keyed as 498.96 - two invoices in one PDF, read
                # before Claude was asked for the others): while testing against Access, a gross that isn't what Finance
                # keyed is never Matched - the PDF holds more than was read, or it was misread. The self-test still counts
                # it as a wrong match (only Access caught it), so its score stays honest.
                res["reasons"].append(f"Keyed in Access: Finance keyed a gross of {abs(g_acc):,.2f}, read {g_read:,.2f} - check "
                                      "the reading (a second invoice in the PDF?) and read it again")
        else:
            res["access_keyed"] = dict(found=False)
            res["checks"].append(dict(ok=None, what="Keyed in Access", detail="not found in Access's purchase ledger (last 3 months)"))
    if dup_hit:
        where = "; ".join(f"{v['kind']} {k}" + (f" ({v['status']})" if v["status"] else "") for k, v in sorted(dup_hit.items()))
        # 15 Dec (the self-test: 125 of the 180 that differed): matching against Access, an invoice Finance has keyed in
        # Access is in Sage X3 because the migration loaded Access's open supplier invoices - its migrated copy, not a
        # second invoice. A note, not a reason to stop. Against Sage X3's own POs (and from go-live) it stays a Check.
        if X.get("source") == "access" and (res.get("access_keyed") or {}).get("found"):
            chk(None, "Already in Sage X3", f"{sup_c}'s invoice {d.get('invoice_number')} is in Sage X3 as the migrated copy "
                f"of what Finance keyed in Access: {where} (test - not a reason to stop)")
        else:
            chk(False, "Already in Sage X3", f"{sup_c}'s invoice {d.get('invoice_number')} is already in Sage X3: {where}")
    if not pos:
        res["status"] = "no_po"
        res["reasons"].insert(0, "No Sage X3 PO found" + (f": {'; '.join(notes)}" if notes else
                                                          " - the invoice shows no PO number"))
        res["lines"] = [dict(inv=ln, po=None, checks=[]) for ln in d.get("lines") or []]
        return res
    chk(True, "Purchase order", ", ".join(pos))
    cur = (d.get("currency") or "").upper()
    po_cur = sorted({ln["currency"].upper() for ln in po_lines if ln["currency"]})
    if cur and po_cur and cur not in po_cur:
        chk(False, "Currency", f"invoice {cur}, PO {', '.join(po_cur)}")
    # lines: each valued invoice line to its best PO line
    # 15 Dec (the self-test's lines file, round 3 - 79 invoices Finance keyed in Access that the screen didn't match):
    # suppliers print the same goods many ways. A list price with the discount in the line's value (72.37 net on a 103.38
    # list = the PO's 72.365); a price per pack or per 100 m (3 x 5 litres at 13.85 = the PO's 15 litres; 500 m at 110.00
    # per 100 m = 1.10 a metre); a charge with only a value (a surcharge, an install, a month's storage, carriage); each
    # size on its own line (5 sizes of one polo shirt = the PO's 97); one line for several PO lines (two cut sizes, four
    # installs); carriage left out of the lines but in the net total. Each is paired by its value only when the numbers
    # leave one answer - otherwise it stays a Check, as before.
    inv = []
    for i, ln in enumerate(d.get("lines") or []):
        q, p, net = _n(ln.get("quantity")), _n(ln.get("unit_price")), _n(ln.get("net_amount"))
        p_read = p
        if p is None and q and net is not None:
            p = round(net / q, 5)
        if net is None and q is not None and p is not None:
            net = round(q * p, 2)
        p_eff = (round(net / q, 5) if q and p is not None and net is not None
                 and abs(q * p - net) > max(TOTAL_TOL, abs(net) * 0.001) else None)
        charge = bool(net) and q in (None, 1) and (p_read is None or abs(p_read - net) <= TOTAL_TOL)
        inv.append(dict(i=i, ln=ln, q=q, p=p, net=net, p_eff=p_eff, charge=charge,
                        carr=bool(CARRIAGE.search(str(ln.get("description") or ""))),
                        valued=bool((net or 0) or ((q or 0) and (p or 0)))))
    net_t = _n(d.get("net_total"))
    if net_t and not any(a["valued"] for a in inv):        # an install priced only in total
        inv.append(dict(i=len(inv), ln={"description": "the invoice's net total - its lines carry no prices",
                                        "net_amount": net_t}, q=None, p=None, net=net_t, p_eff=None, charge=True,
                        carr=False, valued=True, synth=True))
    if net_t is not None and not any(a["carr"] for a in inv if a["valued"]):
        diff = round(net_t - sum(a["net"] or 0 for a in inv if a["valued"]), 2)
        if diff > TOTAL_TOL and [b for b in po_lines if _carr_po(b) and abs(b["price"] - diff) <= TOTAL_TOL]:
            inv.append(dict(i=len(inv), ln={"description": "Carriage - in the invoice's net total, not read as a line",
                                            "net_amount": diff, "quantity": 1, "unit_price": diff},
                            q=1.0, p=diff, net=diff, p_eff=None, charge=True, carr=True, valued=True, synth=True))
    ia = {a["i"]: a for a in inv}
    score, code_hit = [], set()
    learned = _codes().get(sup_c, {}) if sup_c else {}
    for a in inv:
        if not a["valued"]:
            continue
        codes = {_norm(a["ln"].get("our_part_code")), _norm(a["ln"].get("supplier_code"))} - {""}
        codes |= {_norm(learned[c]) for c in list(codes) if c in learned}
        dn_ = _norm(a["ln"].get("description"))
        aw = _words(a["ln"].get("description"))
        prices = [x for x in (a["p"], a["p_eff"]) if x is not None]
        for j, b in enumerate(po_lines):
            s = 0.0
            pc, pd = _norm(b["part"]), _po_desc_norm(X, b)
            if pc and (pc in codes or pc in dn_ or any(len(c) >= 5 and c in pc for c in codes)
                       or any(len(c) >= 6 and c in pd for c in codes)):
                s += 5
                code_hit.add((a["i"], j))
            if any(abs(x - b["price"]) <= PRICE_TOL for x in prices):
                s += 3
            elif any(x and b["price"] and abs(x - b["price"]) / max(b["price"], 1e-9) < 0.01 for x in prices):
                s += 1
            elif a["charge"] and b["price"] > 0 and _whole(a["net"] / b["price"]) and a["net"] / b["price"] <= _qmax(b) + 1e-6:
                s += 3                                       # a charge that is a whole number of the PO line's units
            if a["charge"] and b["price"] > 0 and any(abs(a["net"] / b["price"] - Q) <= 1e-6 for Q in _qopts(b)):
                s += 1                                       # ... exactly what's on this PO line (of several alike)
            if a["carr"] and _carr_po(b):
                s += 2
            bw = _words(b["desc"]) | _words(X["prod"].get(b["part"].upper(), ""))
            if aw and bw:
                s += 2 * len(aw & bw) / max(1, min(len(aw), len(bw)))
            if a["q"] is not None and a["q"] <= b[basis] + 1e-9:
                s += 1
            if str(a["ln"].get("line_ref") or "").strip() and str(a["ln"].get("line_ref")).strip() == b["line"]:
                s += 1
            score.append((s, a["i"], j))
    taken_a, taken_b, pairs = set(), set(), {}
    valued = [a for a in inv if a["valued"]]
    lumps, splits, elim = [], {}, set()

    def rem_a():
        done = {k for L in lumps for k in L["idx"]} | set(splits) | set(pairs)
        return [a for a in valued if a["i"] not in done]

    def rem_b():
        return [j for j in range(len(po_lines)) if j not in taken_b]

    # each size on its own line: invoice lines at one price that together are exactly one PO line at that price
    groups = {}
    for a in valued:
        if a["p"] is not None and a["q"] and not a["carr"] and not (a["charge"] and a["q"] is None):
            groups.setdefault(round(a["p"], 4), []).append(a)
    for pr, grp in sorted(groups.items()):
        if len(grp) < 2:
            continue
        tq = round(sum(a["q"] for a in grp), 6)
        hits = [j for j in rem_b() if abs(po_lines[j]["price"] - pr) <= PRICE_TOL
                and any(abs(tq - Q) <= 1e-6 for Q in _qopts(po_lines[j]))]
        if len(hits) == 1:
            lumps.append(dict(j=hits[0], idx=[a["i"] for a in grp], net=round(sum(a["net"] or 0 for a in grp), 2), q=tq,
                              how=f"{len(grp)} lines at {pr:g} ({' + '.join(format(a['q'], 'g') for a in grp)} = {tq:g}) - "
                                  f"one PO line of {tq:g} at {po_lines[hits[0]]['price']:.4g}"))
            taken_b.add(hits[0])
            taken_a.update(a["i"] for a in grp)
    for s, i, j in sorted(score, reverse=True):
        if i in taken_a or j in taken_b:
            continue
        if s >= 3 or (len(valued) == 1 and len(po_lines) == 1):
            pairs[i] = j
            taken_a.add(i)
            taken_b.add(j)
    # a line priced in parts: paired with a PO line at a different price, and with other lines of the same quantity
    # their prices add up to the PO line's (a light box 626.07 + its graphic 89.00 = the PO's 715.07 each)
    for i_, j in sorted(pairs.items()):
        a, b = ia[i_], po_lines[j]
        if (a["carr"] or not a["q"] or a["net"] is None or b["price"] <= 0
                or any(abs(x - b["price"]) <= PRICE_TOL for x in (a["p"], a["p_eff"]) if x is not None)):
            continue
        same_q = [x for x in rem_a() if not x["carr"] and x["q"] and x["net"] is not None and abs(x["q"] - a["q"]) <= 1e-6]
        target = b["price"] * a["q"]
        sols = [c for k in range(1, min(4, len(same_q)) + 1) for c in combinations(same_q, k)
                if abs(a["net"] + sum(x["net"] for x in c) - target) <= max(TOTAL_TOL, target * 0.001)]
        if len(sols) == 1:
            grp = [a] + list(sols[0])
            del pairs[i_]
            lumps.append(dict(j=j, idx=[x["i"] for x in grp], net=round(sum(x["net"] for x in grp), 2), q=a["q"],
                              how=f"{len(grp)} lines priced apart ({' + '.join(format(x['p'], 'g') for x in grp)} = "
                                  f"{b['price']:.4g} each, as the PO), {a['q']:g} of them"))
    # the lines left over for the one PO line left (two lines priced apart that are one PO line; an install priced in
    # parts); and the PO with one line and nothing paired, checked by value as before
    ra = [a for a in rem_a() if not a["carr"]]
    rb = [j for j in rem_b() if not _carr_po(po_lines[j])]
    if len(rb) == 1 and ra and po_lines[rb[0]]["price"] > 0:
        b = po_lines[rb[0]]
        tot = round(sum(a["net"] or 0 for a in ra), 2)
        qs = [Q for Q in _qopts(b) if abs(b["price"] * Q - tot) <= max(TOTAL_TOL, abs(tot) * 0.001)]
        if qs or (len(po_lines) == 1 and not pairs):
            how = (f"{len(ra)} lines with no part code, {tot:.2f} together" if len(ra) > 1 else f"{tot:.2f}")
            lumps.append(dict(j=rb[0], idx=[a["i"] for a in ra], net=tot, q=qs[0] if qs else None,
                              how=how + (f" = {qs[0]:g} x {b['price']:.4g}: the last line on the PO, checked by value" if qs
                                         else f" = {round(tot / b['price'], 6):g} x {b['price']:.4g}: the only line on the PO, "
                                              "checked by value")))
            taken_b.add(rb[0])
    # one invoice line for several PO lines: the only set of lines left whose value (and quantity) it is. A charge paired
    # on words alone with a price that's wrong is tried too (a 650.00 job against a PO of 4 x 90 + 90 + 200), and a line
    # paired with a PO line too small for it (5,706 sheets at 0.15 = the PO's 5,130 + 576 at 0.15).
    for a in list(valued):
        if not a["net"]:
            continue
        own = pairs.get(a["i"])
        if own is not None:
            P = po_lines[own]["price"]
            wrong_price = a["charge"] and all(abs(x - P) > PRICE_TOL for x in (a["p"], a["p_eff"]) if x is not None)
            too_many = bool(a["q"]) and a["q"] > _qmax(po_lines[own]) + 1e-6    # 5,706 pieces against a line of 576
            if not (wrong_price or too_many):
                continue
        elif a["i"] not in {x["i"] for x in rem_a()}:
            continue
        cand = rem_b() + ([own] if own is not None else [])
        if not 2 <= len(cand) <= 12:
            continue
        sol = _split(a, po_lines, cand)
        if sol:
            if own is not None:
                del pairs[a["i"]]
                taken_b.discard(own)
            splits[a["i"]] = sol
            taken_b.update(j for j, _q, _v in sol)
    # the one line left on each side, with the same quantity
    ra = [a for a in rem_a() if not a["carr"]]
    rb = [j for j in rem_b() if not _carr_po(po_lines[j])]
    if len(ra) == 1 and len(rb) == 1 and ra[0]["q"] and any(abs(ra[0]["q"] - Q) <= 1e-6 for Q in _qopts(po_lines[rb[0]])):
        pairs[ra[0]["i"]] = rb[0]
        taken_b.add(rb[0])
        elim.add(ra[0]["i"])
    lump_of = {k: L for L in lumps for k in L["idx"]}
    j_of = {id(b): j for j, b in enumerate(po_lines)}
    lines_net = 0.0
    for a in inv:
        ln, out = a["ln"], []
        if not a["valued"]:
            res["lines"].append(dict(inv=ln, po=None, checks=[dict(ok=None, what="No value",
                                                                   detail="not matched (as Capture)")]))
            continue
        lines_net += a["net"] or 0
        lm = lump_of.get(a["i"])
        if lm and a["i"] != lm["idx"][0]:
            b = po_lines[lm["j"]]
            res["lines"].append(dict(inv=ln, po=b, lumped=True, checks=[dict(
                ok=None, what="Lump sum", detail=f"one of {len(lm['idx'])} lines, {lm['net']:.2f} together against "
                                                 f"{b['part'] or b['po']} (PO {b['po']} line {b['line']}) - see the first")]))
            continue
        if a["i"] in splits:
            targets = [(po_lines[j], Q, v) for j, Q, v in splits[a["i"]]]
        elif lm:
            targets = [(po_lines[lm["j"]], None, None)]
        elif a["i"] in pairs:
            targets = [(po_lines[pairs[a["i"]]], None, None)]
        else:
            if a["carr"]:
                out.append(dict(ok=False, what="Carriage", detail=f"{a['net']:.2f} - not on the PO"))
                res["reasons"].append(f"Carriage {a['net']:.2f} isn't on the PO")
            else:
                out.append(dict(ok=False, what="PO line", detail="no line on the PO matches it"))
                res["reasons"].append(f"Line '{str(ln.get('description') or ln.get('our_part_code') or '')[:40]}' "
                                      "matches no PO line")
            res["lines"].append(dict(inv=ln, po=None, checks=out))
            continue
        for t_n, (b, Qs, vs) in enumerate(targets):
            out = []
            tag = f"{b['part'] or b['po']} (PO {b['po']} line {b['line']})"
            # the quantity to check, in the PO line's units
            q_use, how_q, net_po, eff_ok = a["q"], None, a["net"], False
            if Qs is not None:
                q_use, net_po = Qs, vs
                how_q = (f"one line on the invoice ({a['net']:.2f}) for {len(targets)} PO lines: this one {Qs:g} x "
                         f"{b['price']:.4g} = {vs:.2f}")
            elif lm:
                q_use = lm["q"] if lm["q"] is not None else round(lm["net"] / b["price"], 6)
                how_q, net_po = lm["how"], lm["net"]
            elif a["charge"] and b["price"] > 0 and _whole(a["net"] / b["price"]) and (
                    a["q"] is None or a["p"] is None or abs(a["net"] / b["price"] - (a["q"] or 0)) > 1e-6):
                q_use = float(round(a["net"] / b["price"]))
                how_q = (f"a charge of {a['net']:.2f} = {q_use:g} x {b['price']:.4g} on the PO, checked by value")
            elif (a["q"] is None or a["p"] is None) and a["net"] and len(po_lines) == 1 and b["price"] > 0:
                q_use = round(a["net"] / b["price"], 6)
                how_q = (f"no {'quantity' if a['q'] is None else 'unit price'} on the invoice: {a['net']:.2f} = {q_use:g} x "
                         f"{b['price']:.4g}, the only line on the PO, checked by value")
            elif a["p"] is not None and a["net"] and b["price"] > 0 and abs(a["p"] - b["price"]) > PRICE_TOL:
                f_ = _unit_factor(a, b)
                if f_:
                    q_use, how_q = f_
            if b.get("access_invoiced"):                 # 15 Dec, Access test switch: what Access already has invoiced
                out.append(dict(ok=None, what="Access", detail=f"{b['access_invoiced']:g} of {b['received']:g} delivered on "
                                                               "this PO line already invoiced in Access"))
            # 9 Dec: a line can pair on its price alone - so when the invoice gives SDI's part code and it isn't the PO
            # line's, say so (Check). 15 Dec: not when it IS the PO line's item - the supplier's code is the PO line's part
            # (an SDI drawing number given as "our code"), SDI's code sits inside it (0346551 in M&S-0346551(25)), or the
            # PO line's description names it (the drawing the timber is machined to)
            ic, pc = _norm(ln.get("our_part_code")), _norm(b["part"])
            sc, pd = _norm(ln.get("supplier_code")), _po_desc_norm(X, b)
            same_item = ("the supplier's code is the PO line's part" if pc and sc == pc else
                         "the PO line's part contains it" if pc and len(ic) >= 5 and ic in pc else
                         "the PO line's description names it" if len(ic) >= 6 and ic in pd else
                         "the invoice's description names the PO line's part" if pc and pc in _norm(ln.get("description"))
                         else "")
            code_differs = bool(ic and pc and ic != pc and not same_item)
            if ic and ic == pc:
                out.append(dict(ok=True, what="Part", detail=b["part"]))
            elif ic and pc and same_item:
                out.append(dict(ok=True, what="Part", detail=f"the invoice's {ln.get('our_part_code')} is {b['part']}: {same_item}"))
            if a["i"] in elim:
                out.append(dict(ok=None, what="Paired", detail="the only line left on the invoice and on the PO, with the "
                                                               "same quantity"))
            lower = False
            if how_q:
                out.append(dict(ok=True, what="Price", detail=how_q))
            elif a["p"] is None:
                out.append(dict(ok=False, what="Price", detail="no unit price on the invoice"))
                res["reasons"].append(f"{tag}: no unit price on the invoice")
            elif abs(a["p"] - b["price"]) <= PRICE_TOL:
                out.append(dict(ok=True, what="Price", detail=f"{a['p']:.4g} = PO"))
                if a["p_eff"] is not None and a["p"] > 0 and _whole(a["net"] / a["p"]) and a["q"] and _whole(a["net"] / a["p"] / a["q"]):
                    q_use = float(round(a["net"] / a["p"]))          # counted in packs: 3 x 5 litres = 15 litres
                    how_q = (f"{a['q']:g} {ln.get('unit') or 'packs'} on the invoice: {a['net']:.2f} / {a['p']:.4g} = "
                             f"{q_use:g} of the PO's units")
                    out.append(dict(ok=True, what="Quantity", detail=how_q))
            elif a["p_eff"] is not None and abs(a["p_eff"] - b["price"]) <= PRICE_TOL:
                eff_ok = True
                out.append(dict(ok=True, what="Price", detail=f"{a['p_eff']:.4g} net each after the invoice's discount "
                                                              f"(list {a['p']:.4g}) = PO"))
            elif (b.get("gross") and abs(a["p"] - b["gross"]) <= PRICE_TOL and a["q"] and a["net"] is not None
                  and abs(a["net"] - a["q"] * b["price"]) <= max(TOTAL_TOL, abs(a["net"]) * 0.001)):
                out.append(dict(ok=True, what="Price", detail=f"{a['p']:.4g} less discount = PO net {b['price']:.4g}"))
            elif (LOWER_PRICE_OK and min(x for x in (a["p"], a["p_eff"]) if x is not None) < b["price"] - PRICE_TOL
                  and ((a["i"], j_of[id(b)]) in code_hit or a["i"] in elim
                       or (b["price"] - min(x for x in (a["p"], a["p_eff"]) if x is not None)) / b["price"] <= 0.02)):
                lower = True
                pl_ = min(x for x in (a["p"], a["p_eff"]) if x is not None)
                out.append(dict(ok=None, what="Price", detail=f"below the PO: invoice {pl_:.4g}, PO {b['price']:.4g} "
                                                              f"({pl_ - b['price']:+.4g}) - the invoice's lower price is taken"))
            else:
                out.append(dict(ok=False, what="Price", detail=f"invoice {a['p']:.4g}, PO {b['price']:.4g} "
                                                               f"({a['p'] - b['price']:+.4g})"))
                res["reasons"].append(f"{tag}: price {a['p']:.4g} on the invoice, {b['price']:.4g} on the PO")
            rl = _receipt_lines(X, b) if X.get("receipts_read") else []
            alloc = []
            if q_use is None:
                out.append(dict(ok=False, what="Quantity", detail="no quantity on the invoice"))
                res["reasons"].append(f"{tag}: no quantity on the invoice")
            else:
                alloc = _qty_check(X, res, b, q_use, rl, notes_dn, basis, tag, out, d)
            if code_differs:
                # 15 Dec (the self-test, fix 3): the supplier's own code for SDI's part. Taken as the PO line only when
                # price AND quantity agree and it can only be that line: the only one at that price, a near-identical
                # code, or a pairing created in Sage X3 for this supplier before. Otherwise a Check, as before.
                price_ok = any(x["what"] == "Price" and x["ok"] for x in out)
                qty_ok = any(x["what"] in ("Delivery", "Ordered (TEST)", "Received") and x["ok"] for x in out)
                only = a["p"] is not None and sum(1 for x in po_lines if abs(a["p"] - x["price"]) <= PRICE_TOL) == 1
                near = difflib.SequenceMatcher(None, ic, pc).ratio() >= 0.8
                known = _norm(learned.get(ic, "")) == pc
                sdi_part = ic in _prod_norm(X)                 # another real SDI part: a different product - never taken
                if (known and not sdi_part) or (price_ok and qty_ok and not sdi_part and (only or near)):
                    why = ("paired before for this supplier" if known else "a near-identical code" if near
                           else "the only line on the PO at that price")
                    out.append(dict(ok=None, what="Part", learn=ic, detail=f"the invoice's {ln.get('our_part_code')} taken as "
                                                                           f"{b['part']}: " + (why if known else f"same price and quantity, {why}")))
                else:
                    out.insert(0, dict(ok=False, what="Part", detail=f"invoice {ln.get('our_part_code')}, PO line {b['part']}"))
                    res["reasons"].append(f"{tag}: the invoice's part {ln.get('our_part_code')} isn't the PO line's {b['part']}")
            disc = any(x["what"] == "Price" and x["ok"] and "less discount" in x["detail"] for x in out)
            if (not disc and not how_q and not eff_ok and not lower and a["q"] is not None and a["p"] is not None
                    and a["net"] is not None and abs(a["q"] * a["p"] - a["net"]) > max(TOTAL_TOL, abs(a["net"]) * 0.001)):
                out.append(dict(ok=False, what="Line sum", detail=f"{a['q']:g} x {a['p']:g} isn't {a['net']:.2f}"))
                res["reasons"].append(f"{tag}: quantity x price isn't the line's value")
            if b["closed"]:
                out.append(dict(ok=None, what="PO line", detail="closed in Sage X3"))
            L_ = dict(inv=ln, po=b, checks=out, receipts=alloc)
            if t_n:
                L_["split"] = True
            if how_q:                                   # the Sage X3 line is in the PO line's units, at the line's value
                L_.update(q_po=q_use, net_po=net_po)
            res["lines"].append(L_)
    # totals
    net, vat, gross, rate = (_n(d.get(k)) for k in ("net_total", "vat_total", "gross_total", "vat_rate"))
    if net is not None and abs(lines_net - net) > max(TOTAL_TOL, abs(net) * 0.001):
        if vat is not None and gross is not None and abs(lines_net + vat - gross) <= TOTAL_TOL:
            # 15 Dec (the self-test: 17.42 read as the net of a 67.42 invoice - the first line's value): the lines and the
            # VAT make the gross, so the net total was misread - the lines stand
            chk(True, "Lines add up", f"{lines_net:.2f} (the net total read, {net:.2f}, is wrong: the lines {lines_net:.2f} + "
                                      f"VAT {vat:.2f} = the gross {gross:.2f})")
            net = round(lines_net, 2)
        else:
            chk(False, "Lines add up", f"lines {lines_net:.2f}, net total {net:.2f}")
    elif net is not None:
        chk(True, "Lines add up", f"{net:.2f}")
    if None not in (net, vat, gross):
        if abs(net + vat - gross) > TOTAL_TOL:
            chk(False, "Net + VAT = gross", f"{net:.2f} + {vat:.2f} isn't {gross:.2f}")
        else:
            chk(True, "Net + VAT = gross", f"{gross:.2f}")
    if None not in (net, vat, rate) and rate and abs(net * rate / 100 - vat) > max(0.05, abs(vat) * 0.01):
        chk(False, "VAT", f"{vat:.2f} isn't {rate:g}% of {net:.2f} (mixed rates?)")
    # read twice: the same supplier and invoice number in another PDF
    if same_doc:
        chk(None, "Duplicate", f"also saved as {len(others)} other PDF(s), with the same total - those are marked as copies")
    elif dk[1] and others:
        chk(False, "Duplicate", f"the same invoice number is in {len(others)} other PDF(s) read"
                                + ("" if g0 is None else " with a different total"))
    res["status"] = "check" if res["reasons"] else "matched"
    res["x3_invoice"] = _proposal(d, res) if res["status"] == "matched" else None
    made = _created().get(f"{X.get('env')}:{rec.get('id')}")
    if made:
        res["created"] = dict(made, url=made.get("url") or X.get("pinv_url", {}).get(str(made.get("id")), ""))
        res["status"] = "created"
    return res


# ---------------------------------------------------------------- 4b. Sage X3's delivery, or Access's? (23 Dec)
def _got(m):
    """(the quantity this match found deliveries for, the quantity invoiced) over the lines with a PO line."""
    got = need = 0.0
    for L in m["lines"]:
        if L.get("po") and not L.get("lumped"):
            got += sum(t["qty"] for t in L.get("receipts") or [])
            need += (L["q_po"] if L.get("q_po") is not None else _n(L["inv"].get("quantity"))) or 0.0
    return round(got, 6), round(need, 6)


def _slips(m, X):
    """The supplier's delivery notes booked for the PO lines this match used."""
    return {_norm(x["slip"]) for L in m["lines"] if L.get("po") for x in _receipt_lines(X, L["po"]) if x.get("slip")}


def _ledger_hit(d, sup, XA):
    """This supplier's invoice number in the final copy of Access's purchase ledger. The supplier has to agree: from
    go-live another supplier's old invoice can have the same number, and that must never stop a new one."""
    n = _norm(d.get("invoice_number"))
    hits = XA["ledger"]["sup"].get(((sup or "").upper(), n)) if n and sup else None
    if not hits:
        return None
    h = hits[0]
    a, b = _n(d.get("gross_total")), _n(h["gross"])
    fx = (d.get("currency") or "GBP").strip().upper() not in ("", "GBP")
    return dict(found=True, date=h["date"], gross=h["gross"], type=h["type"], before=True,
                same_gross=None if fx or a is None or b is None else abs(abs(a) - abs(b)) <= 0.05)


def _check(m, why, **kw):
    m.update(kw, status="check", x3_invoice=None)
    m["reasons"] = [why] + [r for r in m["reasons"] if r != why]
    return m


def _route(rec, X, XA, dups):
    """One invoice, from go-live: Sage X3's delivery, Access's from before go-live, or a Check that says why it isn't
    clear. m["route"]: "x3", "access" or "either" (only "access" counts against Access's delivery)."""
    mx = match(rec, X, dups)
    mx["route"] = "x3"
    if mx["status"] in ("created", "not_read"):
        return mx
    d = rec.get("data") or {}
    pos, _notes = _find_pos(d, XA)
    ma = match(rec, XA, dups) if pos else None
    sup = (mx.get("supplier") or {}).get("code") or ((ma or {}).get("supplier") or {}).get("code") or ""
    k = _ledger_hit(d, sup, XA)
    if k:
        dd = k["date"]
        when = f" (dated {dd[6:8]}/{dd[4:6]}/{dd[2:4]})" if len(dd) == 8 else ""
        base = mx if mx["pos"] or not ma else dict(ma, route="access")
        return _check(base, f"Already entered in Access before go-live{when} - don't enter it again" + (
            f". Access has a gross of {abs(_n(k['gross'])):,.2f}, this one says {_n(d.get('gross_total')):,.2f}: make sure "
            "it's the same invoice" if k["same_gross"] is False else ""), access_keyed=k, counts=False)
    n_ = _norm(d.get("invoice_number"))
    if not sup and n_ in XA["ledger"]["ref"]:        # the supplier isn't recognised, so it can only be a warning
        mx["notes"].append(f"Access's ledger has an invoice {d.get('invoice_number')} too (supplier "
                           f"{XA['ledger']['ref'][n_][0]['supplier']}): make sure this isn't the same one.")
    if not ma:
        if mx["status"] == "no_po" and d.get("po_numbers"):
            mx["notes"].append("Not an order in the final copy of Access either.")
        return mx
    ma["route"] = "access"
    dn = {_norm(x) for x in d.get("delivery_note_numbers") or [] if _norm(x)}
    sx, sa = _slips(mx, X) if mx["pos"] else set(), _slips(ma, XA)
    dn_x, dn_a = bool(dn & sx), bool(dn & sa)
    cut = f"{XA['cut'][8:10]}/{XA['cut'][5:7]}/{XA['cut'][2:4]}"

    def access(m):
        if m["status"] == "matched":
            m.update(status="access", access_entry=m.pop("x3_invoice", None), x3_invoice=None)
            m["notes"].append(f"Goods received in Access before go-live ({cut}): matched to Access's final copy.")
        return m
    if dn_a and not dn_x:
        return access(ma)
    if dn_x and not dn_a:
        return mx
    ok_x, ok_a = mx["status"] == "matched", ma["status"] == "matched"
    gx, need = _got(mx)
    ga, need_a = _got(ma)
    need = need or need_a
    if ok_x and ok_a:
        return _check(ma, f"Could be for either delivery: {ga:g} received in Access before go-live, or {gx:g} booked in on Sage "
                          "X3. The invoice's delivery note doesn't settle it - check which goods it's for, and enter it by "
                          "hand", route="either", counts=False)
    if ok_x:
        return mx
    if ok_a:
        # only Access has the goods. Certain when nothing more was to come on those PO lines (so nothing of them moved to
        # Sage X3), or the invoice is dated before go-live and names no other delivery. Otherwise the goods may simply not
        # be booked in on Sage X3 yet - and taking Access's for them would leave the right invoice with nothing
        to_come = [L["po"] for L in ma["lines"] if L.get("po") and L["po"].get("to_receive", 0) > 1e-9]
        before = bool(d.get("invoice_date")) and str(d["invoice_date"])[:10] < XA["cut"]
        if not to_come or (before and not (dn and sa)):
            return access(ma)
        b = to_come[0]
        return _check(ma, f"Check which delivery it's for: Access has {ga:g} received before go-live and awaiting invoice, but "
                          f"{b['to_receive']:g} more were still to come on PO {b['po']} line {b['line']} and may not be booked in on "
                          "Sage X3 yet" + (f". The invoice gives delivery note {', '.join(d['delivery_note_numbers'])}; Access's "
                          f"{'is' if len(sa) == 1 else 'are'} {', '.join(sorted(sa))}" if dn and sa else ""),
                      route="either", counts=False)
    if gx > 0 and ga > 0 and need and gx < need - 1e-9 and ga < need - 1e-9 and gx + ga >= need - 1e-9:
        return _check(ma, f"Covers goods from both systems: {need:g} invoiced - {ga:g} received in Access before go-live and "
                          f"{gx:g} booked in on Sage X3. Enter it by hand", route="either", counts=False)
    if not mx["pos"] or (ga > 0 and gx <= 0):
        return access(ma)
    if not ga:
        mx["notes"].append("Nothing on this order is awaiting invoice in Access: what was received there before go-live is "
                           "all invoiced or matched.")
    return mx


_ROUTE = {}


def _route_all(env, X, dups):
    """Every invoice routed, in one pass, so each quantity in Access's final copy is used once: {reading id: match}, and
    what each delivery was used for. Invoices marked Done go first (Finance has entered them), then in the order they were
    read. Kept until anything it depends on changes. None when goods received in Access aren't matched here."""
    if X.get("source") == "access":                  # the Access test switch, or the self-test: everything is Access's
        return None
    st = final_state(env)
    XA = _final_x(env, X)
    if not XA:
        return None
    stamp = lambda f: (f.stat().st_mtime_ns, f.stat().st_size) if f.exists() else 0
    files = sorted((work_dir() / "reads").glob("*.json"))
    key = (X.get("key"), X.get("basis"), str(st["folder"]), stamp(access_file(st["folder"])), st["cut"],
           tuple((f.name,) + stamp(f) for f in files), stamp(access_pl_file()) if st["trial"] else 0, stamp(work_dir() / "marks.json"), stamp(work_dir() / "created.json"),
           stamp(work_dir() / "supplier_codes.json"))
    if _ROUTE.get(env, {}).get("key") == key:
        return _ROUTE[env]
    marks, recs = _marks(), []
    for f in files:
        rec = _jload(f, {})
        if rec.get("id"):
            w = marks.get(rec["id"]) or {}
            recs.append(((0, w.get("at", "")) if w.get("state") == "done" else (1, rec.get("read_at") or ""), rec["id"], rec))
    used, out = {}, {}
    for (rank, _t), i, rec in sorted(recs, key=lambda x: x[:2]):
        XA["used"] = used
        m = out[i] = _route(rec, X, XA, dups)
        if XA["trial"] and not m.get("access_keyed"):    # a trial is scored against what Finance has keyed since
            now = _access_index()
            k = _ledger_hit(rec.get("data") or {}, (m.get("supplier") or {}).get("code"),
                            dict(ledger=dict(sup=now["pl_by_sup"]))) if now else None
            m["access_keyed"] = dict(k, before=False) if k else dict(found=False)
        if m["route"] == "access" and m.get("counts", True) and (m["status"] == "access" or rank == 0):
            no = (rec.get("data") or {}).get("invoice_number") or i[:8]
            for L in m["lines"]:
                for t in L.get("receipts") or []:
                    used.setdefault(t["rid"], []).append((i, no, t["qty"]))
    _ROUTE[env] = dict(key=key, m=out, used=used)
    return _ROUTE[env]


def matched_for(rec, env, X, dups):
    """An invoice's match as the screen shows it: through _route from go-live (or in a trial), else as match()."""
    if "routes" not in X:                            # once per look (X is this look's own copy), not once per invoice
        X["routes"] = _route_all(env, X, dups)
    R = X["routes"]
    return (R["m"].get(rec.get("id")) if R else None) or match(rec, X, dups)


def _view_x(m, env, X, rid):
    """The data to show an invoice's order from: Access's final copy when that's what it was matched to, with what the
    OTHER invoices took from it (so 'awaiting' is what this one had to match against)."""
    if m.get("source") != "access" or X.get("source") == "access":
        return X
    R = _ROUTE.get(env) or {}
    return _final_x(env, X, {r: w for r, v in (R.get("used") or {}).items() if (w := [x for x in v if x[0] != rid])}) or X


def _ukd(s):
    s = str(s or "")
    return f"{s[8:10]}/{s[5:7]}/{s[2:4]}" if re.match(r"\d{4}-\d\d-\d\d", s) else s


def _proposal(d, res):
    """Step 6 of Farhana's process - the Sage X3 purchase invoice this match would make, ON HOLD for Finance: each line
    against its receipt. Shown only for now; next, the portal creates it in Sage X3 (James 9 Dec: "when we go live..
    this will be through the portal.. we auto create") - SDI Mig first, We are SDI from go-live with his sign-off."""
    lines = []
    for L in res["lines"]:
        b = L.get("po")
        if L.get("lumped"):
            continue
        q = L["q_po"] if L.get("q_po") is not None else _n(L["inv"].get("quantity"))
        na = L["net_po"] if L.get("net_po") is not None else _n(L["inv"].get("net_amount"))
        for t in L.get("receipts") or []:
            unit = round(na / q, 6) if q and na is not None else _n(L["inv"].get("unit_price"))   # net of any discount
            lines.append(dict(receipt=t["receipt"], receipt_line=t["line"], receipt_line_id=t.get("rid", ""), po=b["po"],
                              po_line=b["line"], po_line_id=b.get("pid", ""), part=b["part"], qty=t["qty"], price=unit,
                              net=round(t["qty"] * (unit or 0), 2)))
        if b and not L.get("receipts"):
            lines.append(dict(receipt="", receipt_line="", po=b["po"], po_line=b["line"], part=b["part"],
                              qty=q, price=round(na / q, 6) if q and na is not None else _n(L["inv"].get("unit_price")),
                              net=na))
    return dict(supplier=(res.get("supplier") or {}).get("code", ""), supplier_document=d.get("invoice_number", ""),
                document_date=d.get("invoice_date", ""), currency=d.get("currency", ""), net=d.get("net_total", ""),
                vat=d.get("vat_total", ""), gross=d.get("gross_total", ""), lines=lines, test=bool(res.get("test")))


def _dups():
    """{(supplier, invoice number): [{id, at (read), gross, name}]} over every PDF read."""
    out = {}
    for f in (work_dir() / "reads").glob("*.json"):
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        k = _dupkey(r.get("data") or {})
        if k[1]:
            out.setdefault(k, []).append(dict(id=r.get("id"), at=r.get("read_at") or "", name=r.get("rel") or r.get("name") or "",
                                              gross=_n((r.get("data") or {}).get("gross_total"))))
    return out


def _dupkey(d):
    """The same invoice twice = the same supplier (VAT number, else name) and the same invoice number."""
    return (_vat(d.get("supplier_vat_number")) or _name(d.get("supplier_name")), _norm(d.get("invoice_number")))


# ---------------------------------------------------------------- 5. what the screen shows
def _row(rec, m, env, marks=None):
    d = rec.get("data") or {}
    return dict(id=rec.get("id"), name=rec.get("name"), source=rec.get("source"), rel=rec.get("rel", ""),
                read_at=rec.get("read_at"), env=env, status=m["status"], reasons=m["reasons"],
                supplier_name=d.get("supplier_name", ""), x3_supplier=(m.get("supplier") or {}).get("code", ""),
                invoice_number=d.get("invoice_number", ""), invoice_date=d.get("invoice_date", ""),
                po_numbers=d.get("po_numbers") or [], pos=m["pos"], currency=d.get("currency", ""),
                net=d.get("net_total", ""), vat=d.get("vat_total", ""), gross=d.get("gross_total", ""),
                kind=d.get("document_type", ""), lines=len(d.get("lines") or []),
                work=(_work(marks, rec.get("id")) if rec.get("id") in (marks or {}) else
                      _auto_work(d, m) or _work(marks, rec.get("id"))),
                test=bool(m.get("test")), match_source=m.get("source", "x3"), route=m.get("route", ""),
                access_keyed=m.get("access_keyed"),
                x3_id=(m.get("created") or {}).get("id", ""))


def get_list(env="uat", **_):
    X = _xb(env)
    dups, rows, marks = _dups(), [], _marks()
    for f in sorted((work_dir() / "reads").glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        rows.append(_row(rec, matched_for(rec, env, X, dups), env, marks))
    n = {s: sum(1 for r in rows if r["status"] == s) for s in ("matched", "access", "created", "check", "no_po", "not_read")}
    w = {k: sum(1 for r in rows if r["work"]["state"] == k) for k in STATES}
    return dict(env=env, label=ENVS[env], rows=rows, counts=n, work=w, days=X["days"], register=X["register"],
                test=X["basis"] == "ordered", access=X.get("source") == "access")


def get_detail(id="", env="uat", **_):
    sha = re.sub(r"[^0-9a-f]", "", str(id))
    rec = _load_read(sha)
    if not rec:
        raise ReadError("Not read yet.")
    X = _xb(env)
    m = matched_for(rec, env, X, _dups())
    return dict(env=env, row=_row(rec, m, env, _marks()), data=rec.get("data"), match=m, claude=rec.get("claude"),
                error=rec.get("error", ""), po_view=_po_view(_view_x(m, env, X, rec.get("id")), m))


def _po_view(X, m):
    """16 Dec (James: "I want to look at a purchase order, a ... invoice and a delivery note to check it"): every line of
    the PO(s) the invoice was matched to - not only the lines on the invoice - each with every delivery Goods In booked
    (booking number, date, the supplier's delivery note, quantity, how much is invoiced and awaiting), and which lines
    this invoice uses. From Access while matching against Access, else from Sage X3."""
    used = {id(L["po"]) for L in m.get("lines") or [] if L.get("po")}      # the same PO line objects (cached index)
    src = ("Access's final copy" if X.get("final") else "Access") if X.get("source") == "access" else "Sage X3"
    out = []
    for p in m.get("pos") or []:
        lines = []
        for b in X["po"].get(p, []):
            rl = _receipt_lines(X, b) if X.get("receipts_read") else []
            lines.append(dict(line=b["line"], part=b["part"], desc=b.get("desc") or (X.get("prod") or {}).get(b["part"].upper(), ""),
                              ordered=b["ordered"], received=b["received"], invoiced=b.get("access_invoiced") or b.get("invoiced") or 0,
                              price=b["price"], currency=b.get("currency", ""), closed=bool(b.get("closed")), on_invoice=id(b) in used,
                              deliveries=[dict(receipt=x.get("receipt", ""), date=x.get("date", ""), slip=x.get("slip", ""),
                                               qty=x.get("received", 0), invoiced=x.get("access_invoiced", x.get("invoiced", 0)),
                                               awaiting=x.get("awaiting", 0), url=x.get("url", "")) for x in rl]))
        sup = lines and X["po"][p][0].get("supplier", "")
        out.append(dict(po=p, source=src, supplier=sup, supplier_name=(X.get("sup") or {}).get(sup, {}).get("name", "") if sup else "",
                        date=(X["po"][p][0].get("date", "") if X["po"].get(p) else ""), lines=lines))
    return out


def get_pdf(id="", path="", **_):
    """The PDF itself, for the screen to show beside what was read: ('pdf', bytes). 16 Dec (James: "open the PDFs as
    though we have a file explorer"): or any PDF in the PL Invoices folder by its place in it, read or not - never
    anything outside the folder (_safe), and only PDFs."""
    if path and not id:
        f, rel, _kind = _safe(path)
        if not rel.lower().endswith(".pdf") or not f.is_file():
            raise ReadError("That isn't a PDF in the PL Invoices folder.")
        if f.stat().st_size > 60 * 1024 * 1024:
            raise ReadError("That PDF is over 60 MB - open it from the folder in File Explorer.")
        return ("pdf", f.read_bytes())
    sha = re.sub(r"[^0-9a-f]", "", str(id))
    f = work_dir() / "uploads" / f"{sha}.pdf"
    if f.exists():
        return ("pdf", f.read_bytes())
    rec = _load_read(sha) or {}
    if rec.get("rel"):
        p, _r, _k = _safe(rec["rel"], "copy" if rec.get("source") == "folder copy" else "share")
        if p.is_file():
            b = p.read_bytes()
            if hashlib.sha1(b).hexdigest() == sha:
                return ("pdf", b)
            raise ReadError("The PDF in the folder has changed since it was read - read it again.")
    raise ReadError("The PDF isn't there any more.")


def get_csv(env="uat", **_):
    rows = get_list(env)["rows"]
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Status", "Supplier (invoice)", "Sage X3 supplier", "Invoice", "Date", "PO numbers (invoice)",
                "Sage X3 POs", "Currency", "Net", "VAT", "Gross", "Reasons", "Work status", "Note", "By", "When", "Quantity checked against", "File", "Read",
                "Keyed in Access", "Gross agrees with Access", "Gross keyed in Access"])
    for r in rows:
        w.writerow([r["status"], r["supplier_name"], r["x3_supplier"], r["invoice_number"], r["invoice_date"],
                    " ".join(r["po_numbers"]), " ".join(r["pos"]), r["currency"], r["net"], r["vat"], r["gross"],
                    " | ".join(r["reasons"]), STATES.get(r["work"]["state"], ""), r["work"]["note"], r["work"]["by"],
                    str(r["work"]["at"]).replace("T", " "),
                    "Access delivery, received before go-live" + (" (TRIAL)" if r["test"] else "") if r.get("route") == "access" else
                    ("Access PO line: delivered less rejected and invoiced (TEST)" if r.get("match_source") == "access" else
                     "PO line quantity (TEST - receipts not checked)") if r["test"] else "quantity received",
                    r["rel"] or r["name"], r["read_at"],
                    "" if not r.get("access_keyed") else ((r["access_keyed"].get("date") or "yes") if r["access_keyed"].get("found") else "no"),
                    "" if not (r.get("access_keyed") or {}).get("found") or r["access_keyed"].get("same_gross") is None
                    else ("yes" if r["access_keyed"]["same_gross"] else "NO"),
                    "" if not (r.get("access_keyed") or {}).get("found") or r["access_keyed"].get("gross") in (None, "")
                    else f"{abs(float(r['access_keyed']['gross'])):.2f}"])
    return ("csv", "\ufeff" + out.getvalue(), f"SDI_purchase_invoice_match_{env.upper()}_{dt.date.today()}.csv")


# ---------------------------------------------------------------- 7. step 6: create the Sage X3 purchase invoice (not posted)
def _created():
    return _jload(work_dir() / "created.json", {})


def default_type(X):
    """9 Dec (James: "why can't we work this out"): the invoice type, worked out from Sage X3 itself - of its purchase
    invoice types, the standard invoice ones: category exactly "invoice" (not a credit note, return or complementary
    invoice) and not one of the go-live load's "Migrated AP ..." types (SDI Mig, 9 Dec: INV Invoice beside MINV Migrated AP
    Open Invoice - which the 2,187 loaded open items use, so "most used" alone picked the wrong one). Of those, the one
    Sage X3's own invoices use most, else the only one. (code, why) - or ("", "") when Sage X3 doesn't make it clear."""
    ts = [t for t in X.get("itypes") or [] if (t.get("category") or "").lower() == "invoice"
          and "migrat" not in (t.get("name") or "").lower()]
    use = X.get("itype_use") or {}
    ts.sort(key=lambda t: -use.get(t["code"], 0))
    if ts and use.get(ts[0]["code"]):
        n = use[ts[0]["code"]]
        return ts[0]["code"], f"the standard invoice type Sage X3's own invoices use ({n:,} of them)"
    if len(ts) == 1:
        return ts[0]["code"], (f"Sage X3's standard invoice type ({ts[0].get('name') or ts[0]['code']}) - the "
                               "'Migrated' types are for the go-live load only")
    return "", ""


def invoice_type(env, X=None):
    """The type the portal creates invoices with: the one saved on the screen, else the one worked out from Sage X3."""
    saved = ((_settings().get("invoice_type") or {}).get(env) or {}).get("code", "")
    return saved or default_type(X if X is not None else _x3(env))[0]


def x3_payload(d, m, env, X=None):
    """The create data, in Sage X3's own field names (x3_load.py create-fields, 9 Dec): the header from the invoice and
    the PO's supplier; each line against its receipt line (and PO line), the quantity invoiced and its net price.
    Nothing else is sent - Sage X3 fills the rest (status: not posted; prices, taxes and accounts from the receipt)."""
    v = m.get("x3_invoice") or {}
    lines = []
    for x in v.get("lines") or []:
        ln = {"purchaseReceipt": x["receipt"], "purchaseOrder": x["po"], "product": x["part"],
              "quantityInPurchaseUnitInvoiced": x["qty"], "netPrice": x["price"]}
        if x.get("receipt_line_id"):
            ln["purchaseReceiptLine"] = x["receipt_line_id"]
        if x.get("po_line_id"):
            ln["purchaseOrderLine"] = x["po_line_id"]
        lines.append(ln)
    head = {"invoiceType": invoice_type(env, X), "site": SITE, "billBySupplier": v.get("supplier", ""),
            "supplierSourceDocument": v.get("supplier_document", ""), "sourceDocumentDate": v.get("document_date", ""),
            "currency": (v.get("currency") or "").upper(), "purchaseInvoiceLines": lines}
    for k, f in (("totalAmountExcludingTax", "net"), ("totalAmountIncludingTax", "gross")):
        if _n(v.get(f)) is not None:
            head[k] = _n(v.get(f))
    return {k: val for k, val in head.items() if val not in ("", None)}


def _write_conf(env):
    """The WRITE connection Estimate -> Sage X3 uses (x3_load.json), pointed at this environment, through its guard."""
    sys.path.insert(0, str(HERE.parent.parent / "integration" / "x3_api"))
    import x3_api as A
    import x3_load as L
    return L, L.guard(A.for_env(L.load_conf(), env))


def _send(env, data):
    """THE WRITE: one create mutation (x3_load.send_create - create only, test environments only, no retry)."""
    L, c = _write_conf(env)
    ok, out = L.send_create(c, ["x3Purchasing", "purchaseInvoice"], "data", "PurchaseInvoice_Input", ["id"], data)
    if not ok:
        return False, out
    try:
        return True, out["x3Purchasing"]["purchaseInvoice"]["create"]["id"]
    except (KeyError, TypeError):
        return True, json.dumps(out)[:200]


def post_create(body=b"", env="mig", **_):
    """Create the Sage X3 purchase invoice for one MATCHED invoice - not posted, for Finance to post. Refused unless the
    environment allows it, the person is named, the invoice number is typed again, the invoice type is chosen, every line
    is against a real receipt (never a test-mode match), it isn't in Sage X3 already and wasn't created here before."""
    try:
        d = json.loads(body or b"{}")
    except ValueError:
        raise ReadError("Say which invoice.")
    return _create_one(_env(env), str(d.get("id") or ""), " ".join(str(d.get("by") or "").split())[:60],
                       confirm=str(d.get("confirm") or ""))     # never None: one invoice always needs its number typed


CREATE_ALL_MAX = 25                                   # at most this many in one press (each is one Sage X3 call)


def post_create_all(body=b"", env="mig", **_):
    """14 Dec (James: "build create all matched in one go"): create the ticked Matched invoices in Sage X3, not posted,
    one after another, with every check post_create makes except the typed invoice number - instead the person types how
    many invoices they're creating. Each is logged as if created on its own; one refused doesn't stop the rest."""
    try:
        d = json.loads(body or b"{}")
    except ValueError:
        raise ReadError("Say which invoices.")
    env = _env(env)
    by = " ".join(str(d.get("by") or "").split())[:60]
    ids = [re.sub(r"[^0-9a-f]", "", str(i)) for i in (d.get("ids") or []) if str(i).strip()]
    ids = list(dict.fromkeys(i for i in ids if i))
    if not by:
        raise ReadError("Say who you are - your name is asked once on each PC.")
    if not ids:
        raise ReadError("Tick the Matched invoices to create.")
    if len(ids) > CREATE_ALL_MAX:
        raise ReadError(f"At most {CREATE_ALL_MAX} at a time - tick fewer.")
    if str(d.get("confirm") or "").strip() != str(len(ids)):
        raise ReadError(f"Type {len(ids)} (the number of invoices) to confirm.")
    done = []
    for sha in ids:
        rec = _load_read(sha) or {}
        num = ((rec.get("data") or {}).get("invoice_number")) or rec.get("name") or sha[:8]
        try:
            out = _create_one(env, sha, by, confirm=None)
            done.append(dict(id=sha, invoice_number=num, ok=True, x3_id=out["x3_id"], row=out["row"]))
        except ReadError as e:
            done.append(dict(id=sha, invoice_number=num, ok=False, error=str(e)))
    return dict(ok=True, created=sum(1 for x in done if x["ok"]), refused=sum(1 for x in done if not x["ok"]),
                results=done)


def _create_one(env, sha, by, confirm=None):
    """One invoice into Sage X3 (see post_create). confirm=None: the batch, confirmed by the count instead."""
    sha = re.sub(r"[^0-9a-f]", "", sha)
    ok, why = can_create(env)
    if not ok:
        raise ReadError(why or f"Creating invoices in Sage X3 isn't available for {ENVS[env]}.")
    if not by:
        raise ReadError("Say who you are - your name is asked once on each PC.")
    rec = _load_read(sha)
    if not rec:
        raise ReadError("That invoice hasn't been read.")
    key = f"{env}:{sha}"
    with _lock:
        if _created().get(key):
            raise ReadError(f"Already created in Sage X3: {_created()[key].get('id')} (by {_created()[key].get('by')}).")
        X = _xb(env)
        m = matched_for(rec, env, X, _dups())
        data = rec.get("data") or {}
        if m["status"] == "access":
            raise ReadError("These goods were received in Access before go-live, so Sage X3 has no delivery to create the "
                            "invoice against. Enter it by hand in Sage X3 against the accrual, then mark it Done.")
        if m["status"] != "matched" or not m.get("x3_invoice"):
            raise ReadError("Only a Matched invoice can be created in Sage X3. " + "; ".join(m["reasons"][:4]))
        if m.get("test") or any(not x.get("receipt") for x in m["x3_invoice"]["lines"]):
            raise ReadError("A test-mode match has no receipts behind it - it can't be created in Sage X3. Book the "
                            "deliveries in Sage X3 first.")
        same = lambda s: re.sub(r"\s", "", str(s or "")).upper()
        if not data.get("invoice_number"):
            raise ReadError("Claude found no invoice number on it - create it by hand in Sage X3.")
        if confirm is not None and same(confirm) != same(data.get("invoice_number")):
            raise ReadError(f"Type the invoice number ({data.get('invoice_number')}) to confirm.")
        if not invoice_type(env, X):
            raise ReadError(f"Sage X3 doesn't make clear which invoice type to use for {ENVS[env]} - choose it in the "
                            "Ready panel.")
        payload = x3_payload(data, m, env, X)
        at = dt.datetime.now().isoformat(timespec="seconds")
        try:
            ok, out = _send(env, payload)
        except SystemExit as e:                       # the write guard or settings refused - nothing was sent
            ok, out = False, str(e)
        entry = dict(at=at, by=by, env=env, id=sha, invoice_number=data.get("invoice_number"),
                     supplier=payload.get("billBySupplier"), ok=ok, x3=out if ok else "", error="" if ok else str(out)[:800],
                     payload=payload)
        with open(work_dir() / "created_log.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
        if not ok:
            raise ReadError(f"Sage X3 didn't create it: {str(out)[:500]}")
        allc = _created()
        allc[key] = dict(id=out, by=by, at=at, env=env, invoice_number=data.get("invoice_number"),
                         supplier=payload.get("billBySupplier"))
        _jsave(work_dir() / "created.json", allc)
        _learn_codes(m)                               # 15 Dec: the supplier's own codes this match relied on
    return dict(ok=True, x3_id=out, row=_row(rec, matched_for(rec, env, _xb(env), _dups()), env, _marks()))


def _create_info(env):
    sys.path.insert(0, str(HERE.parent.parent / "integration" / "x3_api"))
    try:
        import x3_load as L
        write = L.CONF.exists()
    except Exception:                                  # noqa: BLE001 - the writer isn't there: not set up
        write = False
    t = (_settings().get("invoice_type") or {}).get(env) or {}
    auto, why = default_type(_x3(env))
    ok, blocked = can_create(env)
    return dict(allowed=ok, blocked=blocked, envs=sorted(CREATE_ENVS), write=write, type=t.get("code") or auto,
                type_how=f"saved by {t.get('by')} {str(t.get('at', '')).replace('T', ' ')}" if t.get("code") else
                (f"worked out from Sage X3: {why}" if auto else ""), auto=auto,
                created=sum(1 for k in _created() if k.startswith(env + ":")))


_PULL = {}                       # env -> the background read of receipts and invoices: running / last result


def _pull_state_file():
    return work_dir() / "capture_pull.json"


def capture_pull(env, force=False):
    """Read Sage X3's purchase receipts, purchase / supplier invoices and suppliers in full for one environment, in the background
    (x3_api.py pull - read-only, as Daily Sales' Build does): when any of them has never been read, then once a day
    (a record deleted in Sage X3 drops out). Between reads the 5-minute top-up keeps them current. Never in tests."""
    if NO_PULL:
        return dict(state="off")
    st = _jload(_pull_state_file(), {})
    me = st.get(env, {})
    root = exports_root(env)
    missing = [n for n in PULL_SETS if not newest(root, n)]
    due = force or missing or me.get("day") != dt.date.today().isoformat()
    if _PULL.get(env, {}).get("running") or not due:
        return dict(me, running=bool(_PULL.get(env, {}).get("running")), missing=missing)
    if me.get("at") and not force and (time.time() - me.get("t", 0)) < 30 * 60 and not me.get("ok"):
        return dict(me, running=False, missing=missing)          # failed less than 30 minutes ago: not again yet
    _PULL[env] = dict(running=True, started=dt.datetime.now().isoformat(timespec="seconds"))

    def go():
        import subprocess
        api = HERE.parent.parent / "integration" / "x3_api" / "x3_api.py"
        try:
            r = subprocess.run([sys.executable, str(api), "pull", *PULL_SETS, "--env", env], capture_output=True,
                               text=True, timeout=1200, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            got = [ln.strip() for ln in r.stdout.splitlines() if any(ln.startswith(n + ":") for n in PULL_SETS)]
            ok = bool(got) and not any("FAILED" in x for x in got if "optional" not in x)
            res = dict(ok=ok, lines=got[-8:] or [(r.stderr or r.stdout).strip()[-300:]])
        except Exception as e:                       # noqa: BLE001 - a failed read never stops the screen
            res = dict(ok=False, lines=[str(e)[:300]])
        res.update(day=dt.date.today().isoformat(), at=dt.datetime.now().strftime("%d/%m/%y %H:%M"), t=time.time())
        with _lock:
            allst = _jload(_pull_state_file(), {})
            allst[env] = res
            _jsave(_pull_state_file(), allst)
        _PULL[env] = dict(running=False)

    threading.Thread(target=go, name=f"pinv-capture-pull-{env}", daemon=True).start()
    return dict(me, running=True, missing=missing)


def get_suppliers(env="uat", **_):
    """16 Dec (James, Live Orders' PO Suggestions: "Supplier is still a code.. can we keep that and add another column with
    the supplier name"): {code: name} from this environment's newest supplier list - the one this screen reads every day -
    so Live Orders shows the name whatever its last Regenerate held. Read-only."""
    env = _env(env)
    f = newest(exports_root(env), "suppliers")
    names = {}
    for r in rows_of(f) if f else []:
        c = str(g(r, "_id", "code") or "").strip()
        if c:
            names[c] = str(g(r, "companyName1", "shortCompanyName") or "").strip()
    return dict(env=env, day=f.parent.name if f else "", names=names)


def get_info(env="uat", **_):
    _access_refresh_bg()
    X = _x3(_env(env))
    pull = capture_pull(env)
    folder_ok, folder_why = _share_ok()
    copy_n, copy_at = 0, 0.0
    if copy_dir().is_dir():
        for root, _d, fs in os.walk(copy_dir()):
            for f in fs:
                if f.lower().endswith(".pdf"):
                    copy_n += 1
                    try:
                        copy_at = max(copy_at, os.path.getmtime(os.path.join(root, f)))
                    except OSError:
                        pass
            if copy_n > 20000:
                break
    try:
        import anthropic  # noqa: F401
        pkg = True
    except ImportError:
        pkg = False
    return dict(env=env, label=ENVS[env], folder=FOLDER_USER, folder_ok=folder_ok, folder_why=folder_why,
                copy=str(copy_dir()), copy_pdfs=copy_n,
                copy_newest=dt.datetime.fromtimestamp(copy_at).strftime("%d/%m/%y %H:%M") if copy_at else "",
                claude=bool(os.getenv("ANTHROPIC_API_KEY", "").strip()) and pkg, model=MODEL,
                claude_why="" if pkg else "the anthropic package isn't installed",
                days=X["days"], po_lines=sum(len(v) for v in X["po"].values()), pos=len(X["po"]),
                suppliers=len(X["sup"]), register=X["register"], legacy_pos=len(X["legacy"]),
                price_tol=PRICE_TOL, read=len(_read_ids()), auto=_auto_info(), usage=_usage_info(), test=_test_info(_env(env)),
                receipts_read=X["receipts_read"], receipts=X["receipts"], receipt_lines=X["receipt_lines"],
                invoices_read=X["invoices_read"], x3_invoices=X["x3_invoices"], pull=pull,
                itypes=X.get("itypes") or [], create=_create_info(env), access=_access_info(_env(env)),
                final=_final_info(_env(env)))


def get_guide(**_):
    """The screen's user guide (HTML, no data in it): the page shows it beside the screen."""
    try:
        return dict(html=GUIDE.read_text(encoding="utf-8"))
    except OSError:
        raise ReadError("The user guide isn't on the server yet - pull and robocopy.")


# ---------------------------------------------------------------- 6. the background reader (off until its scheduled task exists)
# `python x3_invoice_match.py auto` reads the newest PDFs nobody has read yet and stops. Run by a scheduled task every
# 15 minutes, so between runs nothing of it is in memory (the portal's included). It reads only: the match to Sage X3
# is worked out when someone opens the screen, so a run never loads Sage X3's data. Limits: AUTO_MAX_RUN per run,
# AUTO_MAX_DAY per day, only PDFs saved in the last AUTO_DAYS days, a PDF Claude couldn't read is tried AUTO_TRIES times.
def _auto_files():
    w = work_dir()
    return dict(off=w / "_auto_off", status=w / "auto_status.json", state=w / "auto_state.json",
                lock=w / "_auto.lock", log=w / "auto.log")


def reread(which, env="mig", say=print):
    """15 Dec (James: invoice 8144): read one invoice again - found by its invoice number as read, or its reading's
    id - from where it was read (an upload, the PL Invoices folder or its copy), exactly as Read again on the screen.
    A failed read keeps the earlier reading."""
    w = str(which).strip()
    recs = []
    for f in (work_dir() / "reads").glob("*.json"):
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (r.get("id") or "").startswith(w.lower()) or _norm((r.get("data") or {}).get("invoice_number")) == _norm(w):
            recs.append(r)
    if not recs:
        say(f"No reading with invoice number or id {w} in {work_dir()}")
        return []
    out = []
    for r in recs:
        say(f"Reading again: {r.get('rel') or r.get('name')} (read before {str(r.get('read_at')).replace('T', ' ')})")
        tries = [dict(id=r["id"])] + ([dict(rel=r["rel"], base="copy" if r.get("source") == "folder copy" else "share")]
                                      if r.get("rel") else [])
        row, err = None, ""
        for src in tries:
            try:
                row = post_read(json.dumps(src).encode(), env=env, force="1")
                break
            except ReadError as e:
                err = str(e)
        if not row:
            say(f"  not read again: {err}")
            continue
        d = (_load_read(r["id"]) or {}).get("data") or {}
        oth = ", ".join(str(x) for x in d.get("other_invoice_numbers") or []) or "none"
        say(f"  {row['status'].upper()} | {row['supplier_name']} | invoice {row['invoice_number']} | gross {row['gross']} | "
            f"other invoices in the PDF: {oth}")
        for x in row["reasons"][:4]:
            say(f"    - {x}")
        out.append(row)
    return out


def _key_from_env_file():
    """A scheduled task has no portal .env loaded: take ANTHROPIC_API_KEY from it, as the service does (never shown)."""
    if os.getenv("ANTHROPIC_API_KEY", "").strip():
        return True
    try:
        for ln in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            k, _, v = ln.strip().partition("=")
            if k.strip() == "ANTHROPIC_API_KEY" and v.strip():
                os.environ["ANTHROPIC_API_KEY"] = v.strip().strip("'\"")
                return True
    except OSError:
        pass
    return False


def _auto_candidates(days):
    """The PDFs saved in the last `days` days in the PL Invoices folder (or its copy), newest first."""
    kind, root, _shown = _base()
    cutoff = time.time() - days * 86400
    out, stack = [], [(root, "")]
    if not root.is_dir():
        return kind, out
    while stack:
        d, rel = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        r = f"{rel}/{e.name}" if rel else e.name
                        if e.is_dir():
                            stack.append((Path(e.path), r))
                        elif e.name.lower().endswith(".pdf"):
                            st = e.stat()
                            if st.st_mtime >= cutoff:
                                out.append((st.st_mtime, r, st.st_size))
                    except OSError:
                        continue
        except OSError:
            continue
    out.sort(reverse=True)
    return kind, out


def auto_run(days=None, max_run=None, max_day=None, dry=False, say=print):
    """One run of the background reader. Returns what it did (also kept in auto_status.json for the screen)."""
    F = _auto_files()
    days, max_run, max_day = days or AUTO_DAYS, max_run or AUTO_MAX_RUN, max_day or AUTO_MAX_DAY
    now = dt.datetime.now()
    st = dict(last_run=now.isoformat(timespec="seconds"), state="", why="", read=0, would_read=0, already=0, gave_up=0,
              errors=0, found=0, source="", days=days, max_run=max_run, max_day=max_day, today=0, dry_run=bool(dry),
              waiting=None, current="", queue=[])
    if not dry and any(access_on(e) for e in ENVS):    # 15 Dec: keep the Access test export fresh (read-only)
        f = access_file()
        if not f.exists() or time.time() - f.stat().st_mtime > ACCESS_MAX_AGE:
            _try_export(say)
    if not dry and not F["off"].exists():         # 14 Dec: the screen says "reading now" while a run is under way
        try:
            _jsave(F["status"], dict(_jload(F["status"], {}) or {}, state="running", last_run=st["last_run"],
                                     why="reading the newest PDFs now - they appear in the list as each is done"))
        except OSError:
            pass

    def finish(state, why="", save=True):
        st.update(state=state, why=why)
        if save and not dry:
            _jsave(F["status"], st)
            try:                                  # the log: a line when something happened, else at most one an hour
                if st["read"] or st["errors"] or state not in ("idle", "ok") or not F["log"].exists() or \
                        time.time() - F["log"].stat().st_mtime > 3600:
                    with open(F["log"], "a", encoding="utf-8") as fh:
                        fh.write(f"{st['last_run']}  {state}  read {st['read']}  errors {st['errors']}  already {st['already']}"
                                 f"  today {st['today']}/{max_day}  {st['source']}  {why}\n")
                    if F["log"].stat().st_size > 1_000_000:
                        F["log"].write_text("".join(F["log"].read_text(encoding="utf-8").splitlines(True)[-300:]), encoding="utf-8")
            except OSError:
                pass
        say(f"{'DRY RUN - ' if dry else ''}{state}{': ' + why if why else ''}  (found {st['found']} in {st['source'] or '-'}, "
            f"already read {st['already']}, read now {st['read']}, would read {st['would_read']}, errors {st['errors']}, "
            f"gave up on {st['gave_up']}; today {st['today']} of {max_day})")
        return st

    if F["off"].exists():
        return finish("paused", "the _auto_off file is in the work folder - delete it to carry on")
    try:
        if F["lock"].exists() and time.time() - F["lock"].stat().st_mtime < 1800 and not dry:
            return finish("busy", "the previous run is still going", save=False)
        if not dry:
            F["lock"].write_text(str(os.getpid()), encoding="utf-8")
    except OSError:
        pass
    try:
        if not _key_from_env_file():
            return finish("stopped", f"no ANTHROPIC_API_KEY in the environment or {ENV_FILE}")
        try:
            import anthropic  # noqa: F401
        except ImportError:
            return finish("stopped", "the anthropic package isn't installed for this Python")
        stt = _jload(F["state"], {})
        today = now.strftime("%Y-%m-%d")
        if stt.get("day") != today:
            stt = dict(day=today, count=0, tries=stt.get("tries", {}))
        st["today"] = stt["count"]
        room = min(max_run, max_day - stt["count"])
        if room <= 0 and not dry:
            # 16 Dec (James: "some sort of control panel ... what is being worked on ... and what is next"): even when the
            # day's limit stops it, say how many PDFs are waiting to be read
            kind, cands = _auto_candidates(days)
            st.update(source="the share" if kind == "share" else "the copy on the server", found=len(cands),
                      waiting=_waiting(kind, cands, st["queue"]))
            return finish("capped", f"{stt['count']} read today: the daily cap of {max_day} is reached")
        kind, cands = _auto_candidates(days)
        st.update(source="the share" if kind == "share" else "the copy on the server", found=len(cands))
        if not cands:
            return finish("idle", f"no PDFs saved in the last {days} days")
        idx, reads_dir, bad = _index(), work_dir() / "reads", 0
        for mtime, rel, size in cands:
            if not dry and st["read"] + st["errors"] >= room:
                break
            hit = idx.get(f"{kind}:{rel}")
            sha = hit["sha"] if hit and hit["size"] == size and abs(hit["mtime"] - mtime) < 2 else ""
            if sha:                       # known from the index: no need to open the PDF to know if it was read
                rec = _load_read(sha)
                if rec and not rec.get("error"):
                    st["already"] += 1
                    continue
                if rec and rec.get("error") and stt["tries"].get(sha, 0) >= AUTO_TRIES:
                    st["gave_up"] += 1
                    continue
            try:
                pdf, name, source, rel = _pdf_of(dict(rel=rel, base=kind))
            except ReadError:
                continue
            sha = hashlib.sha1(pdf).hexdigest()
            rec = _load_read(sha)
            if not pdf.startswith(b"%PDF") or (rec and not rec.get("error")):
                st["already"] += bool(rec and not rec.get("error"))
                continue
            if rec and rec.get("error") and stt["tries"].get(sha, 0) >= AUTO_TRIES:
                st["gave_up"] += 1
                continue
            busy = reads_dir / f"{sha}.busy"
            if busy.exists() and time.time() - busy.stat().st_mtime < 600:
                continue                  # someone is reading it on the screen right now
            if dry:
                st["would_read"] += 1
                continue
            try:                          # 16 Dec: the screen's flow panel shows which PDF is being read now
                _jsave(F["status"], dict(_jload(F["status"], {}) or {}, state="running", current=rel,
                                         read_now=st["read"], last_run=st["last_run"]))
            except OSError:
                pass
            rec, _n = _read_rec(pdf, name, source, rel)
            if rec.get("error"):
                st["errors"] += 1
                bad += 1
                stt["tries"][sha] = stt["tries"].get(sha, 0) + 1
                if "key was refused" in rec["error"] or "isn't switched on" in rec["error"] or bad >= 3:
                    _jsave(F["state"], stt)
                    return finish("stopped", f"{rec['error']}" + ("" if bad < 3 else " (three in a row)"))
            else:
                bad = 0
                st["read"] += 1
                stt["count"] += 1
                st["today"] = stt["count"]
            _jsave(F["state"], stt)
        st["waiting"] = _waiting(kind, cands, st["queue"])
        return finish("ok" if st["read"] or st["would_read"] else "idle",
                      "" if st["read"] else "nothing new to read")
    finally:
        if not dry:
            try:
                F["lock"].unlink()
            except OSError:
                pass


def _waiting(kind, cands, queue=None, keep=6):
    """How many of the PDFs found are still to be read - from the folder index alone (no PDF opened): known and read is
    done; anything else (new, or not yet opened by the reader) counts as waiting. 16 Dec (James: "show what is being
    worked on ... and what is next"): with a list, the first few waiting are added to it in the order the reader takes
    them (newest saved first), for the screen's "Next to read"."""
    idx, n = _index(), 0
    for mtime, rel, size in cands:
        hit = idx.get(f"{kind}:{rel}")
        sha = hit["sha"] if hit and hit["size"] == size and abs(hit["mtime"] - mtime) < 2 else ""
        rec = _load_read(sha) if sha else None
        if not (rec and not rec.get("error")):
            n += 1
            if queue is not None and len(queue) < keep:
                queue.append(dict(name=rel, saved=dt.datetime.fromtimestamp(mtime).isoformat(timespec="minutes")))
    return n


AUTO_EVERY = int(os.environ.get("PINV_AUTO_EVERY") or 15)       # minutes between the scheduled reader's runs


def _auto_info():
    F = _auto_files()
    st = _jload(F["status"], None)
    off = F["off"].exists()
    if not st:
        return dict(state="not set up", paused=off)
    try:
        age = round((dt.datetime.now() - dt.datetime.fromisoformat(st["last_run"])).total_seconds() / 60)
    except (KeyError, ValueError):
        age = None
    nxt = ""
    try:
        nxt = (dt.datetime.fromisoformat(st["last_run"]) + dt.timedelta(minutes=AUTO_EVERY)).strftime("%H:%M")
    except (KeyError, ValueError):
        pass
    return dict(paused=off, age_min=age, every=AUTO_EVERY, next=nxt,
                **{k: st.get(k) for k in ("state", "why", "last_run", "read", "errors", "already", "found", "source", "today",
                                          "max_day", "max_run", "days", "waiting", "current", "read_now", "queue",
                                          "gave_up")})


def _usage_info():
    u = _jload(work_dir() / "usage.json", {})
    n = int(u.get("reads", 0))
    out = dict(reads=n, errors=int(u.get("errors", 0)), input_tokens=int(u.get("input_tokens", 0)),
               output_tokens=int(u.get("output_tokens", 0)), avg_in=0, avg_out=0, avg_seconds=0, model=MODEL)
    if n:
        out.update(avg_in=round(out["input_tokens"] / n), avg_out=round(out["output_tokens"] / n),
                   avg_seconds=round(float(u.get("seconds", 0)) / n, 1))
        pr = PRICES.get(MODEL)
        if pr:
            cost = out["input_tokens"] * pr[0] / 1e6 + out["output_tokens"] * pr[1] / 1e6
            out.update(cost=round(cost, 2), per_invoice=round(cost / n, 3), prices=list(pr))
    return out


# ---------------------------------------------------------------- command line (testing on the server)
def _portal_settings():
    """The portal's own settings (its .env), so a command run by hand uses the same folders as the screen."""
    backend = Path(os.getenv("SDI_BACKEND_DIR", r"C:\ClaudeVision\sdi-intelligence-backend"))
    if backend.is_dir() and str(backend) not in sys.path:
        sys.path.insert(0, str(backend))
    try:
        import config  # noqa: F401
    except ImportError:
        pass


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("read")
    r.add_argument("pdf")
    r.add_argument("--env", default="uat")
    r.add_argument("--force", action="store_true")
    m = sub.add_parser("match")
    m.add_argument("--env", default="uat")
    t = sub.add_parser("auto", help="the background reader: read the newest PDFs nobody has read (scheduled task)")
    t.add_argument("--work", help="the work folder (PurchaseInvoices) - a scheduled task needs it spelled out")
    t.add_argument("--days", type=int, help=f"only PDFs saved in the last N days (default {AUTO_DAYS})")
    t.add_argument("--max-run", type=int, help=f"at most N Claude reads in this run (default {AUTO_MAX_RUN})")
    t.add_argument("--max-day", type=int, help=f"at most N in a day (default {AUTO_MAX_DAY})")
    t.add_argument("--dry-run", action="store_true", help="say what it would read; call Claude for nothing")
    rr = sub.add_parser("reread", help="read one invoice again by its invoice number (or reading id) - as Read again on the screen")
    rr.add_argument("which", help="the invoice number as read (e.g. 8144), or the reading's id")
    rr.add_argument("--env", default="mig")
    rr.add_argument("--work", help="the work folder (PurchaseInvoices)")
    r.add_argument("--work", help="the work folder (PurchaseInvoices)")
    x = sub.add_parser("access-export", help="write Access's PO lines (last 18 months) for the Access test switch - read-only")
    x.add_argument("--work", help="the work folder (PurchaseInvoices)")
    fc = sub.add_parser("access-final", help="take the final copy of Access's orders, deliveries and ledger, once, when Access "
                                             "stops - read-only on Access")
    fc.add_argument("--work", help="the work folder (PurchaseInvoices)")
    fc.add_argument("--trial", action="store_true", help="a trial copy instead, to try it before go-live")
    fc.add_argument("--as-at", default="", help="trial only: as if Access had stopped on this day (YYYY-MM-DD)")
    fc.add_argument("--again", action="store_true", help="take a newer final copy (the earlier one is kept)")
    a = ap.parse_args(argv)
    if a.cmd == "access-final":
        if a.work:
            os.environ["PINV_WORK"] = a.work
        _portal_settings()
        try:
            access_final(trial=a.trial, again=a.again, as_at=a.as_at)
        except ReadError as e:
            sys.exit(str(e))
        return
    if a.cmd == "access-export":
        if a.work:
            os.environ["PINV_WORK"] = a.work
        access_export()
        return
    if a.cmd == "auto":
        if a.work:
            os.environ["PINV_WORK"] = a.work
        auto_run(a.days, a.max_run, a.max_day, a.dry_run)
        return
    if getattr(a, "work", None):
        os.environ["PINV_WORK"] = a.work
    if a.cmd in ("read", "reread", "match"):
        # 15 Dec (reread 8144 looked in C:\Users\...\PurchaseInvoices): run by hand, take the portal's own settings first
        # (as pinv_selftest.py does), so it uses the same work folder and Sage X3 exports as the screen
        _portal_settings()
        print(f"Work folder: {work_dir()}")
    if a.cmd in ("read", "reread"):
        _key_from_env_file()            # 15 Dec: as the screen and the background reader - the portal's key, never shown
    if a.cmd == "reread":
        reread(a.which, a.env)
        return
    if a.cmd == "read":
        up = post_upload(Path(a.pdf).read_bytes(), Path(a.pdf).name)
        out = post_read(json.dumps({"id": up["id"]}).encode(), env=a.env, force="1" if a.force else "")
        print(json.dumps(get_detail(up["id"], a.env), indent=1, ensure_ascii=False)[:20000])
        print("\nStatus:", out["status"], "|", "; ".join(out["reasons"]) or "all checks passed")
    else:
        L = get_list(a.env)
        print(json.dumps(L["counts"]), "Sage X3 data:", L["days"])
        for x in L["rows"]:
            print(f"{x['status']:9} {x['invoice_number']:>12} {x['supplier_name'][:30]:30} {' '.join(x['pos'])[:30]:30} "
                  f"{'; '.join(x['reasons'])[:120]}")


if __name__ == "__main__":
    main()
