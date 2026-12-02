"""
Where commercial invoices are kept, and the past-invoices search (REP-27, Jira SCRUM-366). Written 1 Dec 2026.

James (1 Dec): "K:\\Logistics\\Commercial Invoices - set it up as you suggest ... Can we change the web form to allow him to
look through historical ones?"

Each invoice made is kept twice:
  the server's copy  CI_RUNS (the portal's own folder): .json (the data), .xlsx, .html (the printable layout) and .pdf.
                     The portal lists and searches these, so the search is quick and works even if K: is down.
  the team's copy    CI_SHARE = \\\\sdi-dc01\\shareddata$\\Shared\\Logistics\\Commercial Invoices (K:\\Logistics\\Commercial
                     Invoices, CI_SHARE_USER - the path people see). Services don't see mapped drives, so the network path.
                       <year>\\   real invoices (from live Sage X3, after go-live), by the year made
                       Test\\     everything made before go-live: Demo, SDI Mig and We are SDI
                     Each invoice as its PDF, its Excel and its data (.json), plus a running list (Excel) of every invoice.
  If K: can't be reached, the invoice is still made and kept on the server, and the page says so. The next invoice made
  copies across anything missing.

The PDF is made on the server from the same layout as the page's preview (doc_html - one layout for screen, PDF and
print), with Microsoft Edge in headless mode: its own temporary profile, and only that one process (and its children) is
ever stopped. If Edge isn't there or fails, the invoice is still made, the printable .html goes to K: instead, and the
page says so - Print / save as PDF in the browser still works.

Nothing here reads or writes Access SupplyChain or Sage X3.
"""
import datetime as dt
import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RUNS = Path(os.getenv("CI_RUNS", str(Path.home() / "SDI_X3_runs" / "commercial_invoice")))
SHARE = Path(os.getenv("CI_SHARE", r"\\sdi-dc01\shareddata$\Shared\Logistics\Commercial Invoices"))
SHARE_USER = os.getenv("CI_SHARE_USER", r"K:\Logistics\Commercial Invoices")
TEST_DIR = "Test"
LIST_REAL = "Commercial invoices list.xlsx"
LIST_TEST = "Commercial invoices list - test.xlsx"
SYNC_MAX = 20                       # old invoices copied across per invoice made (each PDF takes a second or two)
PDF_TIMEOUT = 60


# ------------------------------------------------------------------ test or real
def kind_of(inv):
    """'real' only for invoices made from live Sage X3 (after go-live). Demo, SDI Mig and We are SDI are tests."""
    return "real" if (inv.get("source") or "") == "live" else "test"


def share_sub(inv):
    return TEST_DIR if kind_of(inv) == "test" else str(inv.get("made") or dt.date.today().isoformat())[:4]


def share_user_path(sub=""):
    return SHARE_USER + ("\\" + sub if sub else "")


# ------------------------------------------------------------------ the invoice layout (screen, PDF, print)
DOC_CSS = """
.doc{background:#fff;color:#111;max-width:1120px;margin:0 auto;padding:34px 38px;font:12px/1.35 Arial,Helvetica,sans-serif}
.doc h1{font-size:26px;margin:0;letter-spacing:.5px}.doc .top{display:flex;justify-content:space-between;gap:20px;border-bottom:3px solid #F5D947;padding-bottom:10px}
.doc .kv{display:grid;grid-template-columns:auto 1fr;gap:2px 10px}.doc .kv b{font-weight:700}
.doc .addr{display:grid;grid-template-columns:1fr 1fr 1fr 0.9fr;gap:14px;margin:14px 0}.doc .addr h4{margin:0 0 3px;font-size:11px;text-transform:uppercase;color:#555}
.doc .addr div{white-space:pre-line}.doc table{border-collapse:collapse;width:100%;font-size:11px}
.doc th{background:#222;color:#fff;font-size:10.5px;font-weight:600;white-space:normal;text-align:left;vertical-align:top}
.doc td,.doc th{border:1px solid #bbb;padding:4px 5px;text-align:left;vertical-align:top}.doc td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.doc .desc{color:#444;font-size:10.5px}.doc .tot td{font-weight:700;background:#f3f3ef}
.doc .stmt{white-space:pre-line;margin-top:14px;font-size:10.5px;border-top:1px solid #ccc;padding-top:8px}
.doc .sig{margin-top:6px}.doc .sig span{display:inline-block;min-width:220px;border-bottom:1px solid #333}
.doc .sig .esig{font-family:'Segoe Script','Lucida Handwriting','Brush Script MT','Bradley Hand',cursive;font-size:17px;
  padding:0 10px 1px;min-width:200px;color:#1b2a59}.doc .sig small{display:block;color:#555;font-size:9.5px;margin-top:2px}
"""


def _e(v):
    return html.escape(str(v if v is not None else ""), quote=True)


def _n2(v):
    try:
        return f"{float(v or 0):,.2f}"
    except (TypeError, ValueError):
        return "0.00"


def _q(v):
    s = _n2(v)
    return s[:-3] if s.endswith(".00") else s


def _sig(inv):
    """The signature box (Lee, 2 Dec: "a digital signature to match the name of the 'raised by' person, so we don't
    need to print a copy and scan it back in"): the raised-by name in a handwriting style, with the date and time
    it was made. An electronic signature (typed name), not a certificate-based one. No name, no signature."""
    who = str(inv.get("raised_by") or "").strip()
    if not who:
        return '<div class="sig"><b>Raised by:</b> &nbsp; <b>Signature:</b> <span>&nbsp;</span></div>'
    made = str(inv.get("made") or "")
    when = (f"{made[8:10]}/{made[5:7]}/{made[:4]} {made[11:16]}" if len(made) >= 16 else
            dt.datetime.now().strftime("%d/%m/%Y %H:%M"))
    return (f'<div class="sig"><b>Raised by:</b> {_e(who)} &nbsp; <b>Signature:</b> <span class="esig">{_e(who)}</span>'
            f'<small>Signed electronically by {_e(who)}, {_e(when)}</small></div>')


def doc_html(inv):
    """The invoice itself, as the page shows it and as it prints - one layout for screen, PDF and paper."""
    tv = inv.get("total_value") or {}
    d = str(inv.get("collection_date") or "")
    lines = "".join(
        f'<tr><td>{_e(l.get("customer_po"))}</td><td><b>{_e(l.get("part"))}</b><div class="desc">{_e(l.get("description"))}</div>'
        f'<div class="desc">SDI SO no: {_e(l.get("so"))}</div></td><td>{_e(l.get("commodity"))}</td><td>{_e(l.get("cpc"))}</td>'
        f'<td>{_e(l.get("origin"))}</td><td class="n">{_q(l.get("qty"))}</td><td class="n">{_n2(l.get("weight_per"))}</td>'
        f'<td class="n">{_n2(l.get("total_weight"))}</td><td>{_e(l.get("currency"))}</td><td class="n">{_n2(l.get("unit_value"))}</td>'
        f'<td class="n">{_n2(l.get("sub_total"))}</td></tr>' for l in inv.get("lines") or [])
    totals = " · ".join(f"{_e(c)} {_n2(v)}" for c, v in tv.items())
    stmt = f'<div class="stmt">{_e(inv.get("statement"))}</div>' if inv.get("statement") else ""
    return (
        f'<div class="top"><div><h1>COMMERCIAL INVOICE</h1><div style="margin-top:6px" class="kv">'
        f'<b>Invoice No:</b><span>{_e(inv.get("invoice_no"))}</span>'
        f'<b>Customer:</b><span>{_e(inv.get("customer_name") or inv.get("customer"))}</span>'
        f'<b>Pick notes:</b><span>{_e(", ".join(str(p) for p in inv.get("picks") or []))}</span>'
        f'<b>Sales orders:</b><span>{_e(", ".join(str(s) for s in inv.get("sales_orders") or []))}</span></div>'
        + _sig(inv) + '</div>'
        f'<div class="kv" style="align-content:start"><b>Collection Date:</b><span>{_e("/".join(reversed(d.split("-"))) if d else "")}</span>'
        f'<b>Number of Pallets:</b><span>{_n2(inv.get("pallets"))}</span>'
        f'<b>Total Gross Weight (KG):</b><span>{_n2(inv.get("gross_weight"))}</span>'
        f'<b>Shipped by:</b><span>{_e(inv.get("shipped_by"))}</span></div></div>'
        f'<div class="addr"><div><h4>Delivery Address</h4><div>{_e(inv.get("delivery_address"))}</div></div>'
        f'<div><h4>Invoice Address</h4><div>{_e(inv.get("invoice_address"))}</div></div>'
        f'<div><h4>Consignee</h4><div>{_e(inv.get("consignee"))}</div></div>'
        f'<div class="kv" style="align-content:start"><b>Incoterms:</b><span>{_e(inv.get("incoterms"))}</span>'
        f'<b>Materials Used:</b><span>{_e(inv.get("materials"))}</span><b>Reason for Sale:</b><span>{_e(inv.get("reason"))}</span>'
        f'<b>EORI:</b><span>{_e(inv.get("eori"))}</span></div></div>'
        '<table><thead><tr><th>Customer PO</th><th>Part</th><th>Commodity Code</th><th>CPC Code</th><th>Country of Origin</th>'
        '<th>Del Qty</th><th>Weight per</th><th>Total Weight</th><th>Currency</th><th>Unit Value</th><th>Sub Total Value</th></tr>'
        f'</thead><tbody>{lines}<tr class="tot"><td colspan="5">Totals</td><td class="n">{_q(inv.get("total_qty"))}</td><td></td>'
        f'<td class="n">{_n2(inv.get("net_weight"))}</td><td colspan="3" class="n">{totals}</td></tr></tbody></table>{stmt}')


def doc_page(inv):
    """A whole, printable page (A4 landscape) - what the PDF is made from, and kept beside it."""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Commercial invoice {_e(inv.get("invoice_no"))}</title>'
            f'<style>body{{margin:0;background:#fff}}{DOC_CSS}@page{{size:A4 landscape;margin:12mm}}'
            f'@media print{{.doc{{padding:0;max-width:none}}}}</style></head><body><div class="doc">{doc_html(inv)}</div></body></html>')


# ------------------------------------------------------------------ the PDF (Microsoft Edge, headless)
def find_browser():
    if os.getenv("CI_PDF_BROWSER") and Path(os.environ["CI_PDF_BROWSER"]).exists():
        return os.environ["CI_PDF_BROWSER"]
    cands = []
    for base in (os.getenv("ProgramFiles(x86)"), os.getenv("ProgramFiles"), os.getenv("LOCALAPPDATA")):
        if base:
            cands += [Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
                      Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"]
    cands += [Path(p) for p in ("/usr/bin/microsoft-edge", "/usr/bin/google-chrome", "/usr/bin/chromium",
                                "/usr/bin/chromium-browser")]
    return next((str(p) for p in cands if p.exists()), None)


def _stop_tree(p):
    """Stop only the process we started, and its own children - never any other Edge window."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, timeout=20)
        else:
            p.kill()
    except Exception:                                       # noqa: BLE001 - best effort
        pass


def make_pdf(html_path, pdf_path):
    """(True, '') or (False, why). The PDF from the printable page, A4 landscape as the page sets it."""
    exe = find_browser()
    if not exe:
        return False, "Microsoft Edge wasn't found on the server"
    prof = tempfile.mkdtemp(prefix="sdi_ci_pdf_")
    pdf_path = Path(pdf_path)
    tmp = pdf_path.with_suffix(".pdf.part")
    args = [exe, "--headless", "--disable-gpu", "--no-sandbox", "--no-first-run", "--no-default-browser-check",
            "--disable-extensions", "--disable-sync", f"--user-data-dir={prof}", "--no-pdf-header-footer",
            "--print-to-pdf-no-header", f"--print-to-pdf={tmp}", Path(html_path).resolve().as_uri()]
    try:
        p = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            p.wait(timeout=PDF_TIMEOUT)
        except subprocess.TimeoutExpired:
            _stop_tree(p)
            return False, f"Edge didn't finish the PDF within {PDF_TIMEOUT} seconds"
        if not tmp.exists() or tmp.stat().st_size < 500:
            return False, "Edge ran but made no PDF"
        os.replace(tmp, pdf_path)
        return True, ""
    except OSError as e:
        return False, f"Edge couldn't be started: {e}"
    finally:
        shutil.rmtree(prof, ignore_errors=True)
        try:
            tmp.unlink()
        except OSError:
            pass


# ------------------------------------------------------------------ the server's copy and the team's copy
def _shared_state(runs):
    f = runs / "shared.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_shared_state(runs, s):
    f = runs / "shared.json"
    t = f.with_suffix(".tmp")
    t.write_text(json.dumps(s, indent=1), encoding="utf-8")
    os.replace(t, f)


def _local_files(runs, stem, ci, inv):
    """Make sure the server has the .xlsx, .html and .pdf for this invoice (old ones may lack the html / pdf)."""
    notes = []
    x, h, p = runs / f"{stem}.xlsx", runs / f"{stem}.html", runs / f"{stem}.pdf"
    if not x.exists():
        ci.write_xlsx(inv, x)
    if not h.exists():
        h.write_text(doc_page(inv), encoding="utf-8")
    if not p.exists():
        ok, why = make_pdf(h, p)
        if not ok:
            notes.append(why)
    return notes


def _copy_to_share(runs, stem, inv):
    """Copy the PDF (or, without one, the printable page), the Excel and the data to K:. Returns the share folder."""
    sub = share_sub(inv)
    dest = SHARE / sub
    dest.mkdir(parents=True, exist_ok=True)
    pdf = runs / f"{stem}.pdf"
    for src in (pdf if pdf.exists() else runs / f"{stem}.html", runs / f"{stem}.xlsx", runs / f"{stem}.json"):
        if src.exists():
            shutil.copy2(src, dest / src.name)
    return sub


def save(inv, stem, ci, runs=None):
    """Keep a new invoice: on the server (data, Excel, printable page, PDF), then on K: with the running list.
    Returns what happened, in words the page can show."""
    runs = Path(runs or RUNS)
    runs.mkdir(parents=True, exist_ok=True)
    (runs / f"{stem}.json").write_text(json.dumps(inv, indent=1, default=str), encoding="utf-8")
    out = {"server": True, "pdf": False, "pdf_note": "", "share": "", "share_note": "", "list_note": ""}
    notes = _local_files(runs, stem, ci, inv)
    out["pdf"] = (runs / f"{stem}.pdf").exists()
    out["pdf_note"] = "; ".join(notes)
    try:
        sub = _copy_to_share(runs, stem, inv)
        state = _shared_state(runs)
        state[stem] = sub
        _save_shared_state(runs, state)
        out["share"] = share_user_path(sub)
        sync(ci, runs)                                     # anything made while K: was down, or before 1 Dec
        out["list_note"] = write_list(kind_of(inv), runs)
    except OSError as e:
        out["share_note"] = (f"Kept on the server, but couldn't save to {SHARE_USER}: {e.strerror or e}. "
                             "It will be copied across with the next invoice made.")
    return out


def sync(ci, runs=None, limit=SYNC_MAX):
    """Copy to K: the invoices the server has that aren't there yet (oldest first, a few at a time)."""
    runs = Path(runs or RUNS)
    state, done = _shared_state(runs), 0
    for f in sorted(runs.glob("Commercial_invoice_*.json"), key=lambda p: p.stat().st_mtime):
        if f.stem in state or done >= limit:
            continue
        try:
            inv = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        _local_files(runs, f.stem, ci, inv)
        state[f.stem] = _copy_to_share(runs, f.stem, inv)
        done += 1
    if done:
        _save_shared_state(runs, state)
        for k in ("test", "real"):
            write_list(k, runs)
    return done


# ------------------------------------------------------------------ the running list (Excel)
LIST_COLS = [("Made", 17), ("Invoice no", 13), ("Customer", 11), ("Customer name", 28), ("Pick notes", 26),
             ("Sales orders", 22), ("Customer POs", 22), ("Lines", 7), ("Qty", 9), ("Net kg", 11), ("Pallets", 8),
             ("Gross kg", 11), ("Currency", 9), ("Value", 13), ("Incoterms", 10), ("Shipped by", 16), ("EORI", 17),
             ("Collection date", 13), ("Raised by", 14), ("Source", 11), ("File", 46)]


def write_list(kind, runs=None):
    """Rebuild the running list for real or test invoices from the server's copies. '' or why it wasn't written."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    rows = [s for s in index(runs) if s["kind"] == kind]
    folder = SHARE if kind == "real" else SHARE / TEST_DIR
    target = folder / (LIST_REAL if kind == "real" else LIST_TEST)
    if not rows and not target.exists():
        return ""                                          # no real invoices before go-live: no empty list
    wb = Workbook()
    ws = wb.active
    ws.title = "Invoices"
    ws.append([c for c, _ in LIST_COLS])
    for i, (c, w) in enumerate(LIST_COLS, 1):
        cell = ws.cell(1, i)
        cell.font, cell.fill = Font(bold=True, color="F5D947"), PatternFill("solid", fgColor="282928")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = w
    for s in rows:
        tv = s["total_value"] or {}
        one = len(tv) == 1
        try:
            made = dt.datetime.fromisoformat(s["made"])
        except (TypeError, ValueError):
            made = s["made"]
        ws.append([made, s["invoice_no"], s["customer"], s["customer_name"], ", ".join(map(str, s["picks"])),
                   ", ".join(s["sales_orders"]), ", ".join(s["customer_pos"]), s["lines"], s["total_qty"], s["net_weight"],
                   s["pallets"], s["gross_weight"], " + ".join(tv) if not one else next(iter(tv)),
                   next(iter(tv.values())) if one else " · ".join(f"{c} {v:,.2f}" for c, v in tv.items()),
                   s["incoterms"], s["shipped_by"], s["eori"], s["collection_date"], s["raised_by"],
                   {"demo": "Demo", "x3": "Sage X3 test", "live": "Sage X3"}.get(s["source"], s["source"] or "Demo"),
                   s["name"] + (".pdf" if s["has_pdf"] else ".html")])
        r = ws.max_row
        ws.cell(r, 1).number_format = "dd/mm/yyyy hh:mm"
        for c in (9, 10, 11, 12) + ((14,) if one else ()):
            ws.cell(r, c).number_format = "#,##0.00"
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(LIST_COLS))}{max(1, ws.max_row)}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:1"
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / f"~list_{os.getpid()}.tmp.xlsx"
    try:
        wb.save(tmp)
        os.replace(tmp, target)
        return ""
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        return f"The list ({target.name}) couldn't be updated - is it open in Excel? It catches up with the next invoice."


# ------------------------------------------------------------------ past invoices: the index and the search
def _summary(f, inv):
    lines = inv.get("lines") or []
    return {
        "name": f.stem, "invoice_no": str(inv.get("invoice_no") or ""), "made": str(inv.get("made") or ""),
        "customer": str(inv.get("customer") or ""), "customer_name": str(inv.get("customer_name") or ""),
        "picks": inv.get("picks") or [], "sales_orders": [str(s) for s in inv.get("sales_orders") or []],
        "customer_pos": sorted({str(l.get("customer_po")) for l in lines if l.get("customer_po")}),
        "parts": sorted({str(l.get("part")) for l in lines if l.get("part")}),
        "lines": len(lines), "total_qty": inv.get("total_qty") or 0, "net_weight": inv.get("net_weight") or 0,
        "gross_weight": inv.get("gross_weight") or 0, "pallets": inv.get("pallets") or 0,
        "total_value": inv.get("total_value") or {}, "incoterms": inv.get("incoterms") or "",
        "shipped_by": inv.get("shipped_by") or "", "eori": inv.get("eori") or "",
        "collection_date": inv.get("collection_date") or "", "raised_by": inv.get("raised_by") or "",
        "source": inv.get("source") or "", "kind": kind_of(inv), "has_pdf": f.with_suffix(".pdf").exists(),
    }


def index(runs=None, cache=None):
    """Every invoice the server keeps, newest first. cache: {path: (mtime, summary)}, kept by the caller."""
    runs = Path(runs or RUNS)
    cache = {} if cache is None else cache
    out = []
    for f in runs.glob("Commercial_invoice_*.json"):
        try:
            m = f.stat().st_mtime
            hit = cache.get(str(f))
            if not hit or hit[0] != m:
                hit = (m, _summary(f, json.loads(f.read_text(encoding="utf-8"))))
                cache[str(f)] = hit
            s = hit[1]
            s["has_pdf"] = f.with_suffix(".pdf").exists()
            out.append(s)
        except (OSError, ValueError):
            continue
    return sorted(out, key=lambda s: (s["made"], s["name"]), reverse=True)


def search(q="", frm="", to="", kind="", offset=0, limit=50, runs=None, cache=None):
    """Past invoices matching every word typed (invoice no, pick note, sales order, customer, customer PO, part,
    raised by, shipped by), made between frm and to (YYYY-MM-DD), real / test / all."""
    words = [w for w in str(q or "").lower().split() if w]
    rows = []
    for s in index(runs, cache):
        if kind in ("real", "test") and s["kind"] != kind:
            continue
        day = s["made"][:10]
        if (frm and day < frm) or (to and day > to):
            continue
        if words:
            hay = " ".join([s["invoice_no"], s["customer"], s["customer_name"], s["raised_by"], s["shipped_by"],
                            " ".join(map(str, s["picks"])), " ".join(s["sales_orders"]), " ".join(s["customer_pos"]),
                            " ".join(s["parts"])]).lower()
            if not all(w in hay for w in words):
                continue
        rows.append(s)
    offset, limit = max(0, int(offset or 0)), max(1, min(int(limit or 50), 500))
    return {"total": len(rows), "offset": offset, "limit": limit, "invoices": rows[offset:offset + limit]}


# ------------------------------------------------------------------ is K: there, and can Edge make PDFs?
def status():
    out = {"share_user": SHARE_USER, "test_folder": share_user_path(TEST_DIR), "reachable": False, "writable": False,
           "why": "", "pdf": bool(find_browser())}
    try:
        out["reachable"] = SHARE.exists()
        if not out["reachable"]:
            parent = SHARE.parent
            out["why"] = (f"{SHARE_USER} isn't there yet" if parent.exists()
                          else f"{share_user_path().rsplit(chr(92), 1)[0]} can't be reached from the server")
            if parent.exists():                          # create it, as Live Orders does with its folder
                SHARE.mkdir(exist_ok=True)
                out["reachable"], out["why"] = True, ""
        if out["reachable"]:
            t = SHARE / f".sdi_write_check_{os.getpid()}.tmp"
            t.write_text("x", encoding="utf-8")
            t.unlink()
            out["writable"] = True
    except OSError as e:
        out["why"] = f"The server can't save to {SHARE_USER}: {e.strerror or e}"
    return out


if __name__ == "__main__":                                  # python ci_store.py status | sync  (on the server)
    if len(sys.argv) > 1 and sys.argv[1] == "sync":
        import importlib.util
        spec = importlib.util.spec_from_file_location("commercial_invoice", Path(__file__).with_name("commercial_invoice.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        print(f"Copied {sync(mod, limit=10_000)} invoice(s) to {SHARE_USER}")
    else:
        print(json.dumps(status(), indent=1))
