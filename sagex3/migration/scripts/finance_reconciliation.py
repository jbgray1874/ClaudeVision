"""Debtors and creditors: Access -> our extract -> the load files -> Sage X3 (SDI Mig), every difference named (10 Dec).

    python finance_reconciliation.py --run <run folder> --set <set folder> --xout <xlsx>
        [--earlier <an earlier extract_transactions.txt>]       e.g. the 2 Dec 18:51 sign-off extract
        [--access-debtors <xlsx>] [--access-creditors <xlsx>]   Finance's own Access aged reports
        [--pull <SDI Mig pull folder>]                          x3_api.py pull open_items supplier_invoices --env mig
                                                                (debtors: open_items, else sales_invoices - 10 Dec)

Claire (10 Dec): "have you reconciled these like last time?" - the November sign-off workbook, for the current load.
One walk per ledger, each step an item-by-item match, so every difference has its items and its reason:

  Finance's Access report        (if given) matched to the extract taken at the same moment (--earlier, else ours)
  The earlier extract            (if given) -> timing: items new, cleared or part-paid between the two extracts
  Our extract (AGEDDR / AGEDCR)  the aged ledgers as Access holds them at the moment of the extract
  The load files (BICY / BISY)   what went to Acuity: each extract item to its load row (Document = the Access invoice
                                 number for debtors, the Access transaction number for creditors), plus the fix-first
                                 folder (items held until an account is put right)
  Sage X3 (SDI Mig)              (if pulled) each load row to the open item Sage X3 holds - type, account, amount, date

The ledgers are the control accounts (Claire: "the totals of the debtors and creditors will be the TB figures"), so a
walk that ties to the penny ties the trial balance's debtors and creditors control too.
Names and balances: the workbook is Finance's, kept in the scratchpad and sent to James - never in git.
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "rebuild"))
from common import read_grids  # noqa: E402
from compare_access_reports import compare, effect, read_access  # noqa: E402
from expected_totals import HEAD, MONEY, SIGN, TOTAL, data_rows, num  # noqa: E402

GRID = {"debtors": "AGEDDR", "creditors": "AGEDCR"}
STEM = {"debtors": "YA004BICY", "creditors": "YA004BISY"}
NODE = {"debtors": "sales_invoices", "creditors": "supplier_invoices"}
# 10 Dec: SDI Mig holds the loaded debtors as OPEN ITEMS only (no sales invoices) - x3FinanceData.openItem, pulled as
# open_items. Used for debtors when the pull has it.
# Between two of our own extracts an account with nothing open on one side is timing, not a report filter
EXTRACT_GROUPS = {"Population - account on Finance's report only": "Timing - account cleared since the earlier extract",
                  "Population - account on our report only": "Timing - account new since the earlier extract",
                  "Timing - new since the earlier report": "Timing - new since the earlier extract",
                  "Timing - cleared since the earlier report": "Timing - cleared since the earlier extract",
                  "Timing - amount changed": "Timing - part paid / allocated since the earlier extract"}
CREDIT = {"debtors": {"PAY", "CRN", "ACR"}, "creditors": {"PAY", "CRN", "ADR"}}


def r2(x):
    return round(x + 0.0, 2)


def read_extract(path, kind):
    """The extract's BICX / BISX grid - the open items the build turns into BICY / BISY, one row per Access item:
    [type, document, Sage acc, site, acc date, ccy, (BISX: company ccy,) GBP, amount, date, ... , Access type, date,
    Access account]. Its total is the aged ledger's (AGEDDR / AGEDCR, where the extract has it). The item's sign is
    Access's type (an Access credit note typed MINV in the grid is a credit; the build re-types it MCRN)."""
    g, _ = read_grids(path)
    asat = next((r[1].strip()[:16] for r in g.get("CHECK", []) if r and r[0].strip() == "as at"), "")
    names = {r[0].strip().upper(): r[2].strip() for r in g.get(GRID[kind], []) if len(r) > 2}
    grid, gi = ("BICX", 6) if kind == "debtors" else ("BISX", 7)
    items = []
    for r in g.get(grid, []):
        acc, typ = r[-1].strip().upper(), r[-3].strip().upper()
        gbp = num(r[gi])                                # an Access invoice can be negative (it loads as MCRN)
        doc = r[1].strip().upper()
        items.append({"account": acc, "sage": r[2].strip().upper(), "name": names.get(acc, ""), "type": typ,
                      "doc": doc, "trans": doc,
                      # repeated receipt references are numbered in the extract (BACS -> BACS-2 ...): compare on the base
                      "ref": re.sub(r"^([A-Z]+)-\d+$", r"\1", doc) if kind == "debtors" else doc,
                      "date": r[gi + 2].strip()[:8], "ccy": r[5].strip() or "GBP",
                      # a credit in Access is a credit; otherwise the grid's own type carries the sign (a negative
                      # Access invoice is typed MCRN by the views since 3 Dec)
                      "balance": -abs(gbp) if typ in CREDIT[kind] else SIGN[kind].get(r[0].strip().upper(), 1) * abs(gbp)})
    return items, asat


def read_load(path, kind, where):
    rows = []
    for r in data_rows(path, "Data with Headings", 2):
        if not r or not r[0]:
            continue
        t = str(r[0]).strip().upper()
        s = SIGN[kind].get(t, 1)
        rows.append({"type": t, "doc": str(r[1] or "").strip().upper(), "acc": str(r[2] or "").strip().upper(),
                     "ccy": str(r[6] or "GBP").strip().upper(), "gbp": r2(s * num(r[7])), "amt": r2(s * num(r[8])),
                     "date": str(r[9] or "")[:8], "due": str(r[11] or "")[:8] if len(r) > 11 else "",
                     "src": str(r[13] or "").strip(), "where": where})
    return rows


def find_one(folder, stem):
    hits = sorted(p for p in Path(folder).rglob(f"*{stem}*.xlsx") if not p.name.startswith("~$"))
    main = [p for p in hits if "FIX_FIRST" not in p.name]
    fix = [p for p in hits if "FIX_FIRST" in p.name]
    return (main[0] if main else None), (fix[0] if fix else None)


def read_open_items(path, kind):
    """Sage X3's open items (x3FinanceData.openItem) for one side, one row per document: the amounts of its open-item
    lines added up, the earliest due date, and what's been paid / allocated against it since the load. Field names as
    find-fields listed them (10 Dec)."""
    rows = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    rows = rows if isinstance(rows, list) else rows.get("rows", [])
    want = "cust" if kind == "debtors" else "supp"
    docs = {}
    for r in rows:
        bpt = str(r.get("businessPartnerType") or "").lower()
        if bpt and want not in bpt and bpt not in (("1",) if kind == "debtors" else ("2",)):
            continue
        t = str(r.get("documentType.code") or "").strip().upper()
        # SDI Mig types the loaded items MSINV / MSCRN ... (customers) and MPINV / MPPAY ... (suppliers): the load's
        # MINV / MCRN ... with S or P after the M (pull of 10 Dec)
        t = "M" + t[2:] if re.match(r"^M[SP][A-Z]{3}$", t) else t
        if t not in SIGN[kind]:
            continue                                   # Sage X3's own documents since the load, not migrated items
        acc = str(r.get("businessPartner.code") or "").strip().upper()
        k = (t, str(r.get("documentNumber") or ""), acc)
        d = docs.setdefault(k, {"type": t, "acc": acc, "ccy": str(r.get("currency.code") or "").upper(), "amt": 0.0,
                                "gbp": 0.0, "paid": 0.0, "paid_gbp": 0.0, "due": "", "id": k[1]})
        d["amt"] += abs(num(r.get("amountInCurrency")))
        d["gbp"] += abs(num(r.get("amountInCompanyCurrency")))
        d["paid"] += abs(num(r.get("paidAmountInCurrency")))
        d["paid_gbp"] += abs(num(r.get("paidAmountInCompanyCurrency")))
        due = str(r.get("dueDate") or "").replace("-", "")[:8]
        d["due"] = min(x for x in (d["due"], due) if x) if (d["due"] or due) else ""
    held = []
    for d in docs.values():
        s = SIGN[kind][d["type"]]
        held.append({"type": d["type"], "acc": d["acc"], "ccy": d["ccy"], "amt": r2(s * d["amt"]), "gbp": r2(s * d["gbp"]),
                     "date": d["due"], "due": d["due"], "src": "", "id": d["id"], "status": "",
                     "paid_gbp": r2(s * d["paid_gbp"]), "acdate": ""})
    return held


def read_pull(pull, kind):
    oi = Path(pull) / "open_items.json"
    if kind == "debtors" and oi.exists():
        return read_open_items(oi, kind)
    p = Path(pull) / f"{NODE[kind]}.json"
    if not p.exists():
        return None
    rows = json.loads(p.read_text(encoding="utf-8-sig"))
    rows = rows if isinstance(rows, list) else rows.get("rows", [])
    held = []
    for r in rows:
        t = str(r.get("invoiceType.code") or "").strip().upper()
        if t not in SIGN[kind]:
            continue                                   # Sage X3's own invoices since the load, not migrated items
        s = SIGN[kind][t]
        if kind == "debtors":
            acc = r.get("billToCustomer._id") or r.get("soldToCustomer._id")
            amt, gbp = num(r.get("totalAmountExcludingTax")), num(r.get("totalAmountExcludingTaxInCompanyCurrency"))
            src, date = r.get("customerSourceDocument"), r.get("invoiceDate")
        else:
            acc = r.get("billBySupplier._id")
            amt, gbp = num(r.get("totalAmountIncludingTax")), None
            src, date = r.get("supplierSourceDocument"), r.get("sourceDocumentDate")
        held.append({"type": t, "acc": str(acc or "").strip().upper(), "ccy": str(r.get("currency.code") or "").upper(),
                     "amt": r2(s * abs(amt)), "gbp": None if gbp is None else r2(s * abs(gbp)),
                     "date": str(date or "").replace("-", "")[:8], "src": str(src or "").strip(),
                     "id": str(r.get("id") or ""), "status": str(r.get("status") or ""),
                     "acdate": str(r.get("accountingDate") or "")[:10]})
    return held


def match(a, b, keys):
    """Greedy one-to-one, most exact key first -> pairs [(i, j, level)], a-only, b-only"""
    left_a, left_b, pairs = list(range(len(a))), list(range(len(b))), []
    for level, key in enumerate(keys):
        idx = defaultdict(list)
        for j in left_b:
            idx[key(b[j])].append(j)
        still = []
        for i in left_a:
            hit = idx.get(key(a[i]))
            if hit:
                pairs.append((i, hit.pop(0), level))
            else:
                still.append(i)
        used = {j for _, j, _ in pairs}
        left_a, left_b = still, [j for j in left_b if j not in used]
    return pairs, left_a, left_b


def head(ws, cols, widths):
    ws.append(cols)
    for i, w in enumerate(widths, 1):
        c = ws.cell(row=ws.max_row, column=i)
        c.font, c.fill = Font(bold=True, color="FFFFFF"), HEAD
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = ws.cell(row=ws.max_row + 1, column=1)


def money(ws, cols):
    for row in ws.iter_rows(min_row=2):
        for c in row:
            if c.column in cols and isinstance(c.value, (int, float)):
                c.number_format = MONEY


def ledger(a, kind, wb, walk):
    """One ledger's walk. Appends walk rows [(step, text, items, GBP, kind of row)] and writes its sheets."""
    items, asat = read_extract(Path(a.run) / "extract" / "extract_transactions.txt", kind)
    total = lambda xs, f="balance": r2(sum(x[f] for x in xs))
    diffs_rows = []                        # (stage, group, account, Sage, type, ref, date, GBP effect, note)
    per_acc = defaultdict(lambda: defaultdict(float))
    name = {i["account"]: i["name"] for i in items}
    sage_of = {i["account"]: i["sage"] for i in items}

    # 1. Finance's report, 2. the earlier extract -> ours (timing)
    earlier, e_asat = (read_extract(a.earlier, kind) if a.earlier else (None, ""))
    fin_path = a.access_debtors if kind == "debtors" else a.access_creditors
    if fin_path:
        fin, filters = read_access(fin_path)
        base, base_name = (earlier, f"our extract {e_asat}") if earlier else (items, f"our extract {asat}")
        d, matched = compare(fin, base, ours_later=True)
        walk.append(("A", f"Access aged {kind} - Finance's report ({'; '.join(f for f in filters if 'As At' in f) or 'as run'})",
                     len(fin), total(fin), "start"))
        for g in sorted({x[0] for x in d}):
            xs = [x for x in d if x[0] == g]
            walk.append(("A", f"  {g} (Finance's report -> {base_name})", len(xs), r2(sum(effect(x) for x in xs)), "step"))
            for x in xs:
                it = x[2]
                diffs_rows.append(("Finance's report -> extract", g, it["account"], sage_of.get(it["account"], ""),
                                   it["type"], it["ref"], it["date"], r2(effect(x)), ""))
        for f in fin:
            per_acc[f["account"]]["finance"] += f["balance"]
            name.setdefault(f["account"], f.get("name", ""))
    if earlier:
        walk.append(("B", f"Our extract {e_asat} (Access, read-only)", len(earlier), total(earlier),
                     "start" if not fin_path else "sub"))
        d, matched = compare(earlier, items, ours_later=True)
        for g in sorted({EXTRACT_GROUPS.get(x[0], x[0]) for x in d}):
            xs = [x for x in d if EXTRACT_GROUPS.get(x[0], x[0]) == g]
            walk.append(("B", f"  {g}", len(xs), r2(sum(effect(x) for x in xs)), "step"))
            for x in xs:
                it = x[2]
                diffs_rows.append((f"Extract {e_asat} -> {asat}", g, it["account"], it.get("sage", ""), it["type"],
                                   it["ref"], it["date"], r2(effect(x)),
                                   "" if x[1] != "both" else f"was {x[3]:,.2f}"))
        for e in earlier:
            per_acc[e["account"]]["earlier"] += e["balance"]
            name.setdefault(e["account"], e["name"])
            sage_of.setdefault(e["account"], e["sage"])
    walk.append(("C", f"Our extract {asat} - Access aged {kind} at the moment of the load extract",
                 len(items), total(items), "sub" if (earlier or fin_path) else "start"))
    for i in items:
        per_acc[i["account"]]["extract"] += i["balance"]

    # 3. extract -> load files (and the fix-first folder)
    main_p, fix_p = find_one(a.set, STEM[kind])
    if not main_p:
        raise SystemExit(f"no {STEM[kind]} workbook under {a.set}")
    load = read_load(main_p, kind, "load") + (read_load(fix_p, kind, "fix-first") if fix_p else [])
    pairs, only_x, only_l = match(items, load, [lambda r: (r["sage"], r["doc"], r2(r["balance"])) if "balance" in r else
                                                (r["acc"], r["doc"], r["gbp"]),
                                                lambda r: (r["sage"], r["doc"]) if "balance" in r else (r["acc"], r["doc"])])
    loaded = [load[j] for _, j, _ in pairs]
    changed = [(items[i], load[j]) for i, j, lv in pairs if abs(items[i]["balance"] - load[j]["gbp"]) >= 0.005]
    for i, j, _ in pairs:
        acc = items[i]["account"]
        per_acc[acc]["fix" if load[j]["where"] == "fix-first" else "loaded"] += load[j]["gbp"]
    for i in only_x:
        it = items[i]
        diffs_rows.append(("Extract -> load file", "In the extract, not in a load file", it["account"], it["sage"],
                           it["type"], it["doc"], it["date"], -it["balance"], "not loaded"))
    for x, l in changed:
        diffs_rows.append(("Extract -> load file", "Amount differs", x["account"], x["sage"], x["type"], x["doc"],
                           x["date"], r2(l["gbp"] - x["balance"]), f"extract {x['balance']:,.2f}, file {l['gbp']:,.2f}"))
    for j in only_l:
        l = load[j]
        diffs_rows.append(("Extract -> load file", "In a load file, not in the extract", "", l["acc"], l["type"], l["doc"],
                           l["date"], l["gbp"], l["where"]))
    fix_rows = [l for l in load if l["where"] == "fix-first"]
    if only_x:
        walk.append(("C", "  In the extract, not in a load file", len(only_x), -total([items[i] for i in only_x]), "step"))
    if changed:
        walk.append(("C", "  Amount differs between extract and load file", len(changed),
                     r2(sum(l["gbp"] - x["balance"] for x, l in changed)), "step"))
    if only_l:
        walk.append(("C", "  In a load file, not in the extract", len(only_l), total([load[j] for j in only_l], "gbp"), "step"))
    if fix_rows:
        walk.append(("C", f"  Held in the fix-first folder until the account is put right ({', '.join(sorted({l['acc'] for l in fix_rows}))})",
                     len(fix_rows), -total(fix_rows, "gbp"), "step"))
    main_rows = [l for l in load if l["where"] == "load"]
    walk.append(("D", f"Sent to Acuity: {main_p.name}", len(main_rows), total(main_rows, "gbp"), "sub"))

    # 4. load file -> Sage X3 (SDI Mig)
    held = read_pull(a.pull, kind) if a.pull else None
    sage_lines = []
    if held is not None and not held:
        walk.append(("E", f"Sage X3 (SDI Mig): {NODE[kind]} holds none of the migrated types ({', '.join(SIGN[kind])}) - "
                     "the open items are in another node: find it with  x3_api.py find-fields  (never guessed)", "", "", "note"))
        held = None
    elif held is None:
        walk.append(("E", f"Sage X3 (SDI Mig): not pulled yet - run  x3_api.py pull {NODE[kind]} --env mig", "", "", "note"))
    else:
        cur = "amt"                                    # match on the document-currency amount Sage X3 holds
        oi_mode = any("paid_gbp" in h for h in held)
        p2, only_s, only_h = match(main_rows, held,
                                   # open items carry the due date, not the document date: compare like with like
                                   [lambda r: (r["type"], r["acc"], r[cur], r["due"] if oi_mode else r["date"]),
                                    lambda r: (r["type"], r["acc"], r[cur]),
                                    lambda r: (r["acc"], r[cur]),
                                    lambda r: (r["acc"], r["src"], r["date"]) if r["src"] else (id(r),)])
        lv_name = ("exact", "due date differs" if oi_mode else "date differs", "type differs", "amount differs")

        def gbp_of(s, h):                              # Sage X3's GBP; for a supplier item, at the rate we sent
            if h["gbp"] is not None:
                return h["gbp"]
            return r2(s["gbp"] * h["amt"] / s["amt"]) if s["amt"] else s["gbp"]
        in_sage, moved = 0.0, []
        for i, j, lv in p2:
            s, h = main_rows[i], held[j]
            gbp = gbp_of(s, h)
            in_sage += gbp
            acc = next((x["account"] for x in items if x["sage"] == s["acc"]), s["acc"])
            per_acc[acc]["sage"] += gbp
            if abs(gbp - s["gbp"]) >= 0.005:
                moved.append(gbp - s["gbp"])
            if lv or abs(gbp - s["gbp"]) >= 0.005:
                note = lv_name[lv] + ("" if abs(gbp - s["gbp"]) < 0.005 and lv != 3 else
                                      f"; sent {s['ccy']} {s['amt']:,.2f} (GBP {s['gbp']:,.2f}), Sage X3 {h['ccy']} {h['amt']:,.2f}")
                diffs_rows.append(("Load file -> Sage X3", "Loaded, with a difference", acc, s["acc"], s["type"], s["doc"],
                                   s["date"], r2(gbp - s["gbp"]), f"{note}; Sage X3 {h['id']} {h['type']} {h['date']}"))
        for i in only_s:
            s = main_rows[i]
            acc = next((x["account"] for x in items if x["sage"] == s["acc"]), s["acc"])
            diffs_rows.append(("Load file -> Sage X3", "Sent, not in Sage X3", acc, s["acc"], s["type"], s["doc"], s["date"],
                               -s["gbp"], "rejected by the import, or loaded under another account"))
        for j in only_h:
            h = held[j]
            gbp = h["gbp"] if h["gbp"] is not None else (h["amt"] if h["ccy"] in ("GBP", "") else 0.0)
            per_acc[h["acc"]]["sage"] += gbp
            diffs_rows.append(("Load file -> Sage X3", "In Sage X3, not sent", "", h["acc"], h["type"], h["id"], h["date"],
                               r2(gbp), f"left from an earlier load or keyed by hand ({h['ccy']} {h['amt']:,.2f}"
                               + ("" if h["ccy"] in ("GBP", "") or h["gbp"] is not None else ", not in GBP: 0 counted") + ")"))
        paid = r2(sum(h.get("paid_gbp") or 0.0 for h in held))
        if oi_mode and abs(paid) >= 0.005:
            walk.append(("E", f"Paid / allocated in SDI Mig since the load (testing), not a load difference: GBP {paid:,.2f}",
                         "", paid, "note"))
        if only_s:
            walk.append(("E", "  Sent, not in Sage X3", len(only_s), -total([main_rows[i] for i in only_s], "gbp"), "step"))
        if moved:
            walk.append(("E", "  Loaded at a different amount", len(moved), r2(sum(moved)), "step"))
        extra = [held[j] for j in only_h]
        if extra:
            walk.append(("E", "  In Sage X3, not sent (earlier load / keyed by hand)", len(extra),
                         r2(sum(h["gbp"] if h["gbp"] is not None else (h["amt"] if h["ccy"] in ("GBP", "") else 0)
                                for h in extra)), "step"))
        walk.append(("E", f"Sage X3 (SDI Mig): migrated open items ({', '.join(sorted({h['type'] for h in held}))})",
                     len(held), r2(in_sage + sum(h["gbp"] if h["gbp"] is not None else
                                                  (h["amt"] if h["ccy"] in ("GBP", "") else 0) for h in extra)), "end"))
        sage_lines = held

    # sheets
    ws = wb.create_sheet(f"{kind.capitalize()} by account")
    cols = ["Access account", "Sage code", "Name"]
    keys = []
    if fin_path:
        cols.append("Finance's report"); keys.append("finance")
    if earlier:
        cols.append(f"Extract {e_asat}"); keys.append("earlier")
    cols += [f"Extract {asat}", "Load file", "Fix-first"]; keys += ["extract", "loaded", "fix"]
    if held is not None:
        cols.append("Sage X3 (SDI Mig)"); keys.append("sage")
    cols.append("Load file - extract")
    if held is not None:
        cols.append("Sage X3 - load file")
    head(ws, cols, [12, 10, 34] + [15] * (len(cols) - 3))
    for acc in sorted(per_acc, key=lambda k: -abs(per_acc[k]["extract"] or per_acc[k].get("earlier", 0))):
        v = per_acc[acc]
        row = [acc, sage_of.get(acc, acc if acc not in name else ""), name.get(acc, "")] + [r2(v[k]) for k in keys]
        row.append(r2(v["loaded"] + v["fix"] - v["extract"]))
        if held is not None:
            row.append(r2(v["sage"] - v["loaded"]))
        ws.append(row)
    money(ws, set(range(4, len(cols) + 1)))

    ws = wb.create_sheet(f"{kind.capitalize()} differences")
    head(ws, ["Stage", "Group", "Access account", "Sage code", "Type", "Reference / document", "Date", "GBP effect", "Note"],
         [26, 44, 12, 10, 7, 18, 10, 14, 60])
    for d in diffs_rows:
        ws.append(list(d))
    money(ws, {8})
    return {"extract": (len(items), total(items)), "asat": asat, "earlier": e_asat, "load": (len(main_rows), total(main_rows, "gbp")),
            "fix": (len(fix_rows), total(fix_rows, "gbp")), "sage": None if held is None else len(sage_lines),
            "diffs": Counter(d[1] for d in diffs_rows)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", required=True)
    ap.add_argument("--set", required=True)
    ap.add_argument("--earlier")
    ap.add_argument("--access-debtors")
    ap.add_argument("--access-creditors")
    ap.add_argument("--pull")
    ap.add_argument("--xout", required=True)
    a = ap.parse_args()

    wb = Workbook()
    rd = wb.active
    rd.title = "Read me"
    sm = wb.create_sheet("Summary")
    out = {}
    walks = {}
    for kind in ("debtors", "creditors"):
        walks[kind] = []
        out[kind] = ledger(a, kind, wb, walks[kind])

    head(sm, ["", "Step", "Items", "GBP"], [4, 100, 10, 18])
    for kind in ("debtors", "creditors"):
        sm.append([])
        sm.append(["", f"AGED {kind.upper()} (GBP, credits negative)", "", ""])
        sm.cell(row=sm.max_row, column=2).font = Font(bold=True)
        for step, text, n, gbp, k in walks[kind]:
            sm.append([step, ("= " if k in ("sub", "end") else "") + text, n, gbp])
            if k in ("start", "sub", "end"):
                for c in range(1, 5):
                    sm.cell(row=sm.max_row, column=c).fill = TOTAL
                    sm.cell(row=sm.max_row, column=c).font = Font(bold=True)
    money(sm, {4})

    d, c = out["debtors"], out["creditors"]
    lines = [
        ("SDI - Sage X3 migration: debtors and creditors reconciliation", ""),
        ("Position", f"Access at the extract {d['asat']}" + (f", walked from the earlier extract {d['earlier']}" if d["earlier"] else "")),
        ("What this compares", "Each open item through every step: Finance's Access report (where given), our extract "
         "(read-only from Access), the load files sent to Acuity (YA004BICY / YA004BISY) and the fix-first folder, and the "
         "open items Sage X3 (SDI Mig) holds. Matched item by item; every difference is listed with its reason."),
        ("Summary", "START HERE: the walk for each ledger, each total tying to the next."),
        ("Debtors / Creditors by account", "Every account at each step, and the difference between steps."),
        ("Debtors / Creditors differences", "Every item behind every difference, with its stage, group and note."),
        ("Dates", "The extract is taken after the day's posting; Acuity loads it the next working day. Each open item keeps "
         "its own document and due dates (so its ageing is Access's); its accounting date in Sage X3 is the extract day."),
        ("Trial balance", "The aged ledgers are the debtors and creditors control accounts, so a walk that ties ties the TB's "
         "control balances at the same moment."),
        ("Codes", "Access account codes are converted to the new Sage codes through the cross-reference; the Access invoice "
         "number stays on each debtor item (Document) with the sales order as Source Document, and the supplier's invoice "
         "number stays on each creditor item (Source Document)."),
        ("Confidential", "Names customers, suppliers and balances - Finance only, do not forward."),
    ]
    for k, v in lines:
        rd.append([k, v])
    rd.column_dimensions["A"].width, rd.column_dimensions["B"].width = 30, 120
    rd["A1"].font = Font(bold=True, size=13)
    for row in rd.iter_rows(min_row=2):
        row[0].font = Font(bold=True)
        row[1].alignment = Alignment(wrap_text=True, vertical="top")
    wb._sheets.sort(key=lambda w: {"Read me": 0, "Summary": 1}.get(w.title, 2))
    Path(a.xout).parent.mkdir(parents=True, exist_ok=True)
    wb.save(a.xout)
    for kind in ("debtors", "creditors"):
        o = out[kind]
        print(f"{kind}: extract {o['extract'][0]} items {o['extract'][1]:,.2f}; load file {o['load'][0]} {o['load'][1]:,.2f}; "
              f"fix-first {o['fix'][0]} {o['fix'][1]:,.2f}; Sage X3 " + ("not pulled" if o["sage"] is None else f"{o['sage']} items"))
        for g, n in o["diffs"].most_common():
            print(f"   {n:5}  {g}")
    print(a.xout)


if __name__ == "__main__":
    main()
