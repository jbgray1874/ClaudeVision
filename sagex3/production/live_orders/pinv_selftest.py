"""Score the invoice-match screen against what Finance actually did in Access (15 Dec, SCRUM-384).

James: "should we do a few tests ourselves" before Farhana and Debbie. With "Match against Access (test)" switched on,
the screen's Excel (CSV) download carries, for every invoice read, the screen's result and whether Finance has already
keyed that invoice in Access's purchase ledger (and whether the gross agrees). That is an answer key nobody has to type:

  - keyed in Access and Matched        -> the screen agrees with Finance
  - keyed in Access but Check / No PO  -> Finance processed it, the screen wouldn't: each one to look at (a real difference
                                          Finance accepted, or a rule / reading the screen has wrong)
  - gross not the same as Access       -> a reading to check against the PDF
  - not keyed yet and Matched          -> what the screen would hand Farhana today

It also picks real invoices for each scenario of the session with Farhana and Debbie (the training plan's table).

Usage:  python pinv_selftest.py <the screen's CSV> [--out scorecard.xlsx] [--show]
        python pinv_selftest.py --env mig --show      (on the server: no download needed)
Reads only the CSV; writes one workbook. Nothing else is touched.
"""
import argparse
import json
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

STATUS = {"matched": "Matched", "access": "Matched - in Access", "created": "Created in Sage X3", "check": "Check", "no_po": "No PO",
          "not_read": "Not read"}

# a Check reason -> the kind of difference, first match wins (the screen's own wording, x3_invoice_match.match)
KINDS = [
    ("Already in Sage X3 / read twice", r"already in sage x3|read twice|duplicate"),
    ("Credit note", r"credit note"),
    ("Not booked in yet", r"not booked in|no delivery booked|aren't booked|isn't booked|no receipt"),
    ("Already invoiced", r"already invoiced|invoiced in access"),
    ("More than awaiting invoice", r"more than"),
    ("Price differs", r"price"),
    ("Carriage not on the PO", r"carriage"),
    ("Line not on the PO", r"no line on the po|isn't the po line|not on the po"),
    ("Supplier differs", r"supplier"),
    ("Currency", r"currency"),
    ("Totals", r"total"),
    ("No quantity / price read", r"no quantity|no unit price"),
]

# the session's scenarios (training plan, section 3): how to find a real invoice for each in the CSV
SCENARIOS = [
    ("S1", "Matched, already keyed in Access", lambda r: r["status"] in ("matched", "access") and r["keyed"] == "yes"),
    ("S2", "Matched, not keyed yet", lambda r: r["status"] == "matched" and r["keyed"] == "no"),
    ("S3", "Price differs", lambda r: "Price differs" in r["kinds"]),
    ("S4", "Goods not booked in yet", lambda r: "Not booked in yet" in r["kinds"]),
    ("S5", "Already invoiced", lambda r: "Already invoiced" in r["kinds"]),
    ("S6", "More than awaiting invoice (part delivery)", lambda r: "More than awaiting invoice" in r["kinds"]),
    ("S7", "Carriage not on the PO", lambda r: "Carriage not on the PO" in r["kinds"]),
    ("S8", "Credit note", lambda r: "Credit note" in r["kinds"]),
    ("S9", "Already in Sage X3 / read twice", lambda r: "Already in Sage X3 / read twice" in r["kinds"]),
    ("S10", "Foreign currency", lambda r: r["currency"] not in ("", "GBP") and r["status"] in ("matched", "check")),
    ("S11", "No PO", lambda r: r["status"] == "no_po"),
    ("S12", "Not read (statement, remittance...)", lambda r: r["status"] == "not_read"),
    ("S13", "Reading to check (gross not as keyed in Access)", lambda r: r["same_gross"] == "NO"),
]


def kinds_of(reasons):
    out = []
    for part in [p.strip() for p in (reasons or "").split("|") if p.strip()]:
        low = part.lower()
        k = next((k for k, rx in KINDS if re.search(rx, low)), "Other")
        if k not in out:
            out.append(k)
    return out


def read_csv(path):
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            st = (r.get("Status") or "").strip()
            keyed = (r.get("Keyed in Access") or "").strip()
            rows.append(dict(
                status=st, supplier=r.get("Supplier (invoice)", ""), x3_supplier=r.get("Sage X3 supplier", ""),
                invoice=r.get("Invoice", ""), date=r.get("Date", ""), po=r.get("PO numbers (invoice)", ""),
                pos=r.get("Sage X3 POs", ""), currency=(r.get("Currency") or "").strip().upper(),
                gross=r.get("Gross", ""), reasons=r.get("Reasons", ""), file=r.get("File", ""),
                basis=r.get("Quantity checked against", ""),
                keyed="" if keyed == "" else ("no" if keyed.lower() == "no" else "yes"), keyed_on=keyed,
                same_gross=(r.get("Gross agrees with Access") or "").strip(),
                acc_gross=(r.get("Gross keyed in Access") or "").strip(),
                kinds=kinds_of(r.get("Reasons", "")) if st == "check" else []))
    return rows


def score(rows):
    n = len(rows)
    # matched against Access: the ordinary test says so in its own column; a trial (23 Dec) by its results
    access = sum(1 for r in rows if "Access" in r["basis"] or r["status"] == "access" or "before go-live" in r["reasons"])
    by = Counter(r["status"] for r in rows)
    # 15 Dec (fix 1): a copy of a PDF already read isn't an invoice to process - left out of the scoring, counted apart
    copies = [r for r in rows if r["status"] == "not_read" and r["reasons"].startswith("A copy")]
    # 23 Dec (--trial): entered in Access before the copy was taken - rightly refused, so not one to agree on
    before = [r for r in rows if r["reasons"].startswith("Already entered in Access before go-live")]
    keyed = [r for r in rows if r["keyed"] == "yes" and r not in copies and r not in before]
    agree = [r for r in keyed if r["status"] in ("matched", "access", "created")]
    differ = [r for r in keyed if r["status"] not in ("matched", "access", "created")]
    misread = [r for r in rows if r["same_gross"] == "NO"]
    # 15 Dec (the test plan): the one result that must be 0 before go-live - Matched (it could be created in Sage X3 as
    # it stands) but its gross isn't what Finance keyed in Access for that invoice
    # 15 Dec: a Check whose only reason is Access's different gross would have been Matched on the rules alone - still a
    # wrong match (the screen only stops it while testing against Access)
    wrong = [r for r in misread if r["status"] in ("matched", "access", "created") or (r["status"] == "check" and all(
        x.strip().startswith("Keyed in Access") for x in r["reasons"].split(" | ") if x.strip()))]
    kinds = Counter(k for r in rows for k in r["kinds"])
    nopo = Counter(re.sub(r"\d{3,}", "#", (r["reasons"].split("|")[0] if r["reasons"] else "no reason given")).strip()[:90]
                   for r in rows if r["status"] == "no_po")
    cases = defaultdict(list)
    for sid, _, test in SCENARIOS:
        for r in rows:
            if len(cases[sid]) < 3 and test(r):
                cases[sid].append(r)
    return dict(n=n, access=access, by=by, keyed=keyed, agree=agree, differ=differ, misread=misread, kinds=kinds,
                nopo=nopo, cases=cases, wrong=wrong, copies=copies, before=before)


def summary_lines(s):
    k, a = len(s["keyed"]), len(s["agree"])
    lines = [f"Invoices read: {s['n']}"
             + ("" if s["access"] else "  - NOTE: 'Match against Access (test)' was OFF for this download, so there is "
                                        "no answer key; switch it on and download again"),
             "By result: " + ", ".join(f"{STATUS.get(x, x)} {c}" for x, c in s["by"].most_common())
             + (f" (of the Not read, {len(s['copies'])} are copies of a PDF read already - left out below)" if s.get("copies") else ""),
             *([f"Entered in Access before the copy was taken: {len(s['before'])} - all stopped, none matched again"]
               if s.get("before") else []),
             f"Keyed in Access by Finance: {k}; the screen agrees (Matched) on {a}"
             + (f" ({a / k:.0%})" if k else "") + f"; differs on {len(s['differ'])}",
             f"Gross not as keyed in Access (readings to check): {len(s['misread'])}",
             f"Matched, but not the gross Finance keyed (must be 0): {len(s['wrong'])}",
             "Check, by kind: " + (", ".join(f"{x} {c}" for x, c in s["kinds"].most_common()) or "none"),
             "Session cases found: " + ", ".join(f"{sid} {len(s['cases'][sid])}" for sid, _, _ in SCENARIOS)]
    return lines


def write_book(s, out):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    for line in summary_lines(s):
        ws.append([line])
    ws.append([])
    ws.append(["How to read it"])
    for t in ("Keyed in Access and Matched: the screen agrees with what Finance did.",
              "Keyed in Access but Check or No PO: look at each one on the 'Keyed, screen differs' sheet - a real "
              "difference Finance accepted (say so, and the rule may need a tolerance) or something the screen has wrong.",
              "Gross not as keyed: open the PDF beside what was read on the screen - a misread total or invoice number.",
              "Session cases: real invoices for each scenario of the session with Farhana and Debbie."):
        ws.append([t])
    ws.column_dimensions["A"].width = 140
    cols = ["Result", "Supplier (invoice)", "Sage X3 supplier", "Invoice", "Date", "PO (invoice)", "PO found", "Currency",
            "Gross", "Keyed in Access", "Gross agrees", "Gross in Access", "Reasons", "File"]

    def row(r):
        return [STATUS.get(r["status"], r["status"]), r["supplier"], r["x3_supplier"], r["invoice"], r["date"], r["po"],
                r["pos"], r["currency"], r["gross"], r["keyed_on"], r["same_gross"], r.get("acc_gross", ""), r["reasons"], r["file"]]

    def sheet(title, head, data, widths=None):
        w = wb.create_sheet(title)
        w.append(head)
        for c in w[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1F3A5F")
        for d in data:
            w.append(d)
        for i, wd in enumerate(widths or [], 1):
            w.column_dimensions[w.cell(1, i).column_letter].width = wd
        w.freeze_panes = "A2"
        return w

    wide = [14, 28, 12, 16, 11, 16, 16, 8, 11, 13, 10, 80, 40]
    sheet("Keyed, screen differs", cols, [row(r) for r in s["differ"]], wide)
    sheet("Readings to check", cols, [row(r) for r in s["misread"]], wide)
    sheet("Check by kind", ["Kind of difference", "Invoices"], [[k, c] for k, c in s["kinds"].most_common()], [40, 10])
    sheet("No PO reasons", ["Reason (numbers as #)", "Invoices"], [[k, c] for k, c in s["nopo"].most_common()], [90, 10])
    data = []
    for sid, name, _ in SCENARIOS:
        found = s["cases"][sid]
        if not found:
            data.append([sid, name, "none in this download - find one on the screen or skip"] + [""] * 12)
        for r in found:
            data.append([sid, name, ""] + row(r))
    sheet("Session cases", ["#", "Scenario", "Note"] + cols, data, [5, 36, 20] + wide)
    sheet("All", cols + ["Kinds"], [row(r) + [", ".join(r["kinds"])] for r in s.get("rows", [])], wide + [30])
    wb.save(out)



def from_screen(env, as_screen=False, trial=False):
    """The screen's own CSV, made on the server from what it has read - the same as pressing Excel (CSV) on the screen,
    with whatever switch is on for that environment. Saved in the work folder's selftest\\ folder."""
    import os
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    # the portal's settings first (its .env: the exports folder, so the same work folder the screen uses) - as
    # x3_invoice_match's Access export does; without them the work folder falls back to an empty one
    backend = Path(os.getenv("SDI_BACKEND_DIR", r"C:\ClaudeVision\sdi-intelligence-backend"))
    if backend.is_dir() and str(backend) not in sys.path:
        sys.path.insert(0, str(backend))
    try:
        import config  # noqa: F401
    except ImportError:
        pass
    import x3_invoice_match as M
    reads = M.work_dir() / "reads"
    n = len(list(reads.glob("*.json")))
    print(f"Work folder: {M.work_dir()} ({n} invoices read)")
    if not n:
        sys.exit(f"Nothing read in {reads}. If the screen shows invoices, its work folder is elsewhere: "
                 "add --work <the folder> (the reader's scheduled task uses C:\\ProgramData\\SDI\\LiveOrders\\PurchaseInvoices).")
    if trial:
        # 23 Dec: as after go-live, from the trial copy of Access (x3_invoice_match.py access-final --trial) - in THIS run
        # only, whatever the screen's switches say. Scored against what Finance has keyed in Access since the copy
        if not M.access_file(M._copy_dir(True)).exists():
            sys.exit("No trial copy of Access on the server yet - run: x3_invoice_match.py access-final --trial --as-at <date>")
        base = M._settings
        M._settings = lambda: dict(base(), trial_final={env: {"on": True}}, test_qty_ordered={}, test_access={})
        f_ = M._final_info(env)
        print(f"Trial copy of Access taken {str(f_['taken']).replace('T', ' ')}"
              + (f", as if Access had stopped on {f_['as_at']}" if f_.get("as_at") else "")
              + f"; received and not invoiced: {(f_.get('awaiting') or {}).get('lines', '?')} PO lines")
    elif not as_screen:
        # the self-test is about Access: match against Access's POs and deliveries in THIS run only - the screen's own
        # switch (which everyone using that environment sees) is left as it is
        M.access_on = lambda _env: True
        if not M._access_index():
            sys.exit("No Access export on the server yet - run: x3_invoice_match.py access-export")
    _, text, name = M.get_csv(env)
    if trial or not as_screen:
        name = name.replace(".csv", "_TRIAL.csv" if trial else "_ACCESS.csv")
    folder = M.work_dir() / "selftest"
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / name
    f.write_text(text, encoding="utf-8")
    return f


def trial_key(M, env):
    """23 Dec: the trial's own answer key. Every invoice Finance has keyed that the ordinary Access test matches, by when its
    goods were booked in: all before the day the trial says Access stopped -> the trial must match it to Access's delivery;
    any from that day on -> it must NOT (after go-live those goods would be booked in on Sage X3, not Access)."""
    st = M.final_state(env)
    cut, A, dups = st["cut"].replace("-", ""), M._access_index(), M._dups()
    if not A:
        return None
    X0, XT = dict(M._x3(env)), M._xb(env)
    X0.update(A, basis="received", source="access")
    k = dict(cut=st["cut"], before=0, before_ok=0, after=0, after_wrong=[], miss=[])
    for f in sorted((M.work_dir() / "reads").glob("*.json")):
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        d = rec.get("data") or {}
        m0 = M.match(rec, X0, dups)
        a = m0.get("access_keyed") or {}
        days = [str(t.get("date") or "").replace("-", "") for L in m0["lines"] for t in L.get("receipts") or []]
        if m0["status"] != "matched" or not a.get("found") or str(a.get("date") or "") < cut or not days:
            continue
        m = M.matched_for(rec, env, XT, dups)
        who = f"{(d.get('supplier_name') or '')[:28]} inv {d.get('invoice_number')} -> {STATUS.get(m['status'], m['status'])}: {'; '.join(m['reasons'])[:170]}"
        if max(days) < cut:
            k["before"] += 1
            if m["status"] == "access":
                k["before_ok"] += 1
            else:
                k["miss"].append(who)
        else:
            k["after"] += 1
            if m["status"] == "access":
                k["after_wrong"].append(who)
    return k


def trial_lines(k):
    p = f" ({k['before_ok'] / k['before']:.0%})" if k["before"] else ""
    return [f"THE TRIAL, against what Finance has keyed on invoices dated from {k['cut']}:",
            f"  Goods booked in on Access before {k['cut']}: {k['before']} invoices, {k['before_ok']} matched to them{p}",
            f"  Goods booked in from {k['cut']} on (these would be on Sage X3): {k['after']} invoices, "
            f"{len(k['after_wrong'])} matched to an earlier delivery (must be 0)",
            *[f"    not matched: {x}" for x in k["miss"][:40]], *[f"    WRONGLY matched: {x}" for x in k["after_wrong"]]]


def explain(env, out):
    """15 Dec: for each invoice the screen doesn't match but Finance keyed in Access, what was read (each line: codes,
    description, quantity, price, value) beside the PO lines it was matched against (part, description, ordered,
    delivered, invoiced, price, deliveries) and the reasons - so each Check can be traced to its cause. Server only."""
    import x3_invoice_match as M
    X, dups, lines = M._xb(env), M._dups(), []
    w = lines.append
    for f in sorted((M.work_dir() / "reads").glob("*.json")):
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        m = M.match(rec, X, dups)
        d = rec.get("data") or {}
        if m["status"] == "matched" or not (m.get("access_keyed") or {}).get("found") or m.get("copy_of"):
            continue
        w("=" * 110)
        w(f"{m['status'].upper()} | {d.get('supplier_name')} | inv {d.get('invoice_number')} | {d.get('document_type')} | "
          f"POs read {d.get('po_numbers')} -> {m['pos']} | DN {d.get('delivery_note_numbers')} | {d.get('currency')} "
          f"net {d.get('net_total')} vat {d.get('vat_total')} gross {d.get('gross_total')} | keyed {m['access_keyed']}")
        for r in m["reasons"]:
            w(f"   reason: {r}")
        w("   INVOICE LINES (ref | our code | supplier code | description | qty | unit | price | net):")
        for ln in d.get("lines") or []:
            w(f"     {ln.get('line_ref')!s:4} | {ln.get('our_part_code')!s:16} | {ln.get('supplier_code')!s:16} | "
              f"{str(ln.get('description') or '')[:60]:60} | {ln.get('quantity')} | {ln.get('unit')} | "
              f"{ln.get('unit_price')} | {ln.get('net_amount')}")
        w("   PO LINES (po/line | part | description | ordered | received | invoiced | access inv | price | closed):")
        for p_ in m["pos"]:
            for b in X["po"].get(p_, []):
                rl = M._receipt_lines(X, b) if X.get("receipts_read") else []
                w(f"     {b['po']}/{b['line']:3} | {b['part']:16} | {str(b['desc'] or '')[:50]:50} | {b['ordered']:g} | "
                  f"{b['received']:g} | {b.get('invoiced', 0):g} | {b.get('access_invoiced', 0) or 0:g} | {b['price']:g} | "
                  f"{'closed' if b['closed'] else ''}")
                for x in rl[:6]:
                    w(f"         delivery {x.get('receipt')} slip {x.get('slip')} on {x.get('date', '')}: "
                      f"{x.get('received', 0):g} in, {x.get('invoiced', 0):g} invoiced, {x.get('awaiting', 0):g} awaiting")
        w("   PAIRED: " + "; ".join(
            f"{str((L['inv'] or {}).get('description') or '')[:30]} -> "
            + (f"{L['po']['part']} ({L['po']['po']}/{L['po']['line']})" if L.get("po") else "none")
            + " [" + ", ".join(f"{c['what']}:{'ok' if c['ok'] else '?' if c['ok'] is None else 'NO'}" for c in L["checks"]) + "]"
            for L in m["lines"]))
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def show(s):
    """One line per invoice to look at, for pasting into the chat."""
    def line(r):
        return (f"  {STATUS.get(r['status'], r['status']):9} | {r['supplier'][:28]:28} | inv {r['invoice'][:14]:14} | "
                f"PO {r['po'][:16]:16} | {r['currency']} {r['gross']:>10} | keyed {r['keyed_on'] or '-':10}"
                + (f" {r['acc_gross']:>10}" if r.get("same_gross") == "NO" and r.get("acc_gross") else "") + " | "
                f"{r['reasons'][:150]}")
    print(f"\nKeyed in Access, screen differs ({len(s['differ'])}):")
    for r in s["differ"][:60]:
        print(line(r))
    print(f"\nMatched, but not the gross Finance keyed - must be 0 ({len(s['wrong'])}):")
    for r in s["wrong"]:
        print(line(r))
    print(f"\nReadings to check - gross not as keyed ({len(s['misread'])}):")
    for r in s["misread"][:40]:
        print(line(r))
    print("\nSession cases:")
    for sid, name, _ in SCENARIOS:
        found = s["cases"][sid]
        print(f" {sid} {name}: " + ("none found" if not found else ""))
        for r in found[:2]:
            print(line(r))


def main(argv=None):
    # 21 Dec: the Windows console is cp1252, so a supplier name such as one with 'Ł' stopped the run after the report
    # was written. The report file stays UTF-8; on screen a character the console can't show prints as '?'.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("csv", nargs="?", help="the screen's CSV; leave out and give --env to make it on the server")
    ap.add_argument("--env", choices=("mig", "uat", "live"), help="make the CSV from the screen's own data (on the server)")
    ap.add_argument("--work", help="the screen's work folder (default: as the portal has it)")
    ap.add_argument("--as-screen", action="store_true",
                    help="with --env: use the screen's own switches instead of matching against Access")
    ap.add_argument("--trial", action="store_true", help="with --env: match as after go-live, from the trial copy of Access")
    ap.add_argument("--out", default="")
    ap.add_argument("--show", action="store_true", help="also print each invoice to look at and the session cases")
    ap.add_argument("--explain", action="store_true",
                    help="with --env: also write each invoice that isn't matched beside its PO lines (server only)")
    a = ap.parse_args(argv)
    if not a.csv and not a.env:
        ap.error("give the CSV, or --env mig to make it from the screen's data on the server")
    if a.work:
        import os
        os.environ["PINV_WORK"] = a.work
    src = Path(a.csv) if a.csv else from_screen(a.env, a.as_screen, a.trial)
    rows = read_csv(src)
    if not rows:
        sys.exit(f"No invoices in {src}.")
    s = score(rows)
    s["rows"] = rows
    out = Path(a.out) if a.out else src.with_name(src.stem + "_scorecard.xlsx")
    write_book(s, out)
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        print(f"From: {src}")
        for line in summary_lines(s):
            print(line)
        print(f"Scorecard: {out}")
        if a.trial and a.env:
            import x3_invoice_match as M
            tk = trial_key(M, a.env)
            if tk:
                print("\n" + "\n".join(trial_lines(tk)))
        show(s)                       # always in the report file; on screen only with --show
    report = out.with_name(out.stem.replace("_scorecard", "") + "_report.txt")
    report.write_text(buf.getvalue(), encoding="utf-8")
    text = buf.getvalue()
    print(text if a.show else text.split("\nKeyed in Access, screen differs")[0])
    print(f"Report: {report}")
    if a.explain and a.env:
        print(f"Lines: {explain(a.env, out.with_name(out.stem.replace('_scorecard', '') + '_lines.txt'))}")


if __name__ == "__main__":
    main()
