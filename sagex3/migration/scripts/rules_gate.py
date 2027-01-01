"""Rules gate: a hand-over set is checked against the runbook's rules before it can be zipped or sent.

James, 7 Dec 2026: "we shouldn't even be running this.. we know to run this for every extract". Every load file in the
set is checked against the rules (runbook sections 1, 1a-1f, 4.1, 5, 6.6-6.9, 7, 9 and the 2-7 Dec decisions). Any FAIL
stops it: no zip is made and it exits 1. RULES_CHECK.md (and .xlsx) goes in the set, so the zip carries its own proof.
Rule 1f (James, 7 Dec: "WE DONT HOLD ANYTHING BACK ... WE GET THEM IMPORTED AND HIGHLIGHT THE ISSUES BUT STILL THEY
ARE VISIBLE"): a row held back, or an extract row missing from its file, is a FAIL; a data problem on a row that IS in
the load is an ISSUE - listed, never blocking.

    python rules_gate.py <set folder or .zip> --run <run dir> --stock-date 20261201 --required-date 20261209
                         --extract "2 Dec 2026 18:51" [--zip <out .zip>] [--report <folder>]

--run gives the target X3's own lists (<run>/ref/x3) and Jim's location listing (<run>/ref/Locations.xlsx).
Run 7 (Ethan, 9 Dec; James, 10 Dec: "the feeds all have to be perfect"): the account files are checked too, and a
row Sage X3 refuses (x3_refusals.py) must not be in a main load file - it belongs in 4_fix_first_load_after_the_fix
(fix_first.py). Routes at use status 2, no open quantity under 0.001, the stock's supplier lot blank.
Agreed exceptions: <set>/agreed_exceptions.json  [{"rule": "1b", "file": "load_first", "who": "...", "when": "...",
"why": "..."}] - an exception turns that FAIL into EXCEPTION, listed with who agreed it; nothing else does.
Read-only towards the set (except the report files and the zip it makes).
"""
import argparse
import csv
import io
import json
import os
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "rebuild"))

import order_layout as OL                                     # noqa: E402
import x3_refusals as RF                                      # noqa: E402

FIX_FIRST = "4_fix_first_load_after_the_fix"

# per file kind: template field count (runbook 3 / 1c: "one field for every template column"), and 0-based columns
KINDS = {
    "YA004SMR":   dict(n=19, product=[7], site=[2], date={3: "IPTDAT"}, loc=17),
    "YA004POH":   dict(n=15, product=[7], site=[0, 9], account=(3, "suppliers"), order=dict(line=6, head=[0, 2, 3, 4], full=list(range(0, 6))),
                       future={12: "EXTRCPDAT"}, orddat=2),
    "YA004SOHPJ": dict(n=22, product=[16], site=[0, 7], account=(3, "customers"),
                       order=dict(line=15, head=[0, 1, 3, 4, 11], full=list(range(0, 15))), future={5: "DEMDLVDAT"}, orddat=4, ship=8, deliv=5),
    "YA004MFG":   dict(n=11, product=[2, 7], site=[0], wo=True),
    "YA004BICY":  dict(n=24, site=[4, 18], account=(2, "customers")),
    "YA004BISY":  dict(n=24, site=[4, 18], account=(2, "suppliers")),
    "ZSDIITMSUP": dict(n=3, product=[0], account=(1, "suppliers")),   # before ZSDIITM: its name contains it (8 Dec)
    "ZSDIITM":    dict(n=13, product=[1], cat=0),
    "YITC":       dict(n=12, product=[2], site=[1]),
    "YA00408BOM": dict(n=11, product=[0, 8], key=[0, 1, 7], parent=0),
    "ZSDIROU2":   dict(n=11, product=[0], site=[2], key=[0, 1, 6], parent=0),
    # 10 Dec (Run 7): the account files were never checked - two accounts went to Acuity that X3 refused
    "YA004BPC":   dict(n=34, accounts=True),
    "YA004BPCDL": dict(n=3, accounts=True),
    "YA004BPS":   dict(n=33, accounts=True),
}
FREE_TEXT = re.compile(r"@|^\+?[0-9 ()\-./]+$")          # emails and phone numbers are left as they are (18 Nov)
ALLOWED = re.compile(r"^[A-Za-z0-9 \-_.]*$")          # runbook 5 (Ethan, 23 Oct): letters, digits, - _ . and spaces
V7 = re.compile(r"^[A-Z0-9-]+$")                     # runbook 4.1: letters, digits and hyphens only
ORDER_FLOOR = "20240101"                              # Ethan, 11 Nov: no order date before X3's calendar


def kind_of(name):
    """The file's kind - the longest matching name, so ZSDIITMSUP is never read as ZSDIITM (8 Dec)."""
    u = Path(name).name.upper()
    return max((k for k in KINDS if k in u), key=len, default=None)


def read_set(src):
    """{name: bytes} for every file in a folder (recursively) or a zip."""
    p = Path(src)
    if p.is_file() and p.suffix.lower() == ".zip":
        with zipfile.ZipFile(p) as z:
            return {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}
    return {str(f.relative_to(p)).replace("\\", "/"): f.read_bytes() for f in sorted(p.rglob("*")) if f.is_file()}


class Gate:
    def __init__(self):
        self.rows = []                                   # (rule, file, check, status, count, detail)

    def add(self, rule, file, check, bad, examples=(), note=False, issue=False):
        status = "PASS" if not bad else ("ISSUE" if issue else "NOTE" if note else "FAIL")
        ex = ", ".join(str(e) for e in list(examples)[:6])
        self.rows.append([rule, file, check, status, bad, ex])

    def apply_exceptions(self, agreed):
        for r in self.rows:
            if r[3] != "FAIL":
                continue
            a = next((x for x in agreed if x.get("rule") == r[0] and x.get("file", "") in r[1]), None)
            if a:
                r[3] = "EXCEPTION"
                r[5] = f"agreed by {a.get('who')} ({a.get('when')}): {a.get('why')}" + (f" | {r[5]}" if r[5] else "")

    @property
    def failed(self):
        return [r for r in self.rows if r[3] == "FAIL"]


def x3_lists(run):
    if not run:
        return {}
    from run_transactions import x3_lists as rx
    d = Path(run) / "ref" / "x3"
    return rx(d) if d.is_dir() else {}


def allowed_locations(run):
    if not run:
        return None
    from run_transactions import locations
    f = next(iter(sorted((Path(run) / "ref").glob("*ocation*.xlsx"))), None) or \
        next(iter(sorted((Path(run) / "ref").glob("*ocation*.csv"))), None)
    return {c.upper() for t, c in locations(f)} if f else None


def check(files, a):
    from openpyxl import load_workbook as _lw0
    g = Gate()
    pre = bool(getattr(a, "before_fix_first", False))
    lists = x3_lists(a.run)
    summary_md = Path(a.run) / "out" / "RUN_SUMMARY.md" if a.run else None      # 28 Dec: codes given with --account-code
    summary_text = summary_md.read_text(encoding="utf-8") if summary_md and summary_md.exists() else ""
    left_out = {o: int(n) for o, n in re.findall(r"^Sales order (?:line )?left out by decision, (\S+): (\d+)$", summary_text, flags=re.M)}
    new_codes = set(re.findall(
        r"^(?:Sales order|Purchase order|Customer item|Supplier item) lines on Access account \S+, given its new code (\S+): \d+$",
        summary_text, flags=re.M))
    prods = lists.get("products") or {}
    cat_of = dict(prods) if isinstance(prods, dict) else {}
    known = set(prods)
    locs = allowed_locations(a.run)
    loads = {n: b for n, b in files.items() if n.lower().endswith(".txt") and kind_of(n)}
    books = {n for n in files if n.lower().endswith(".xlsx") and kind_of(n)}
    if not loads:
        g.add("9", "(set)", "load files found", 1, ["no .txt load files of a known kind"])
        return g
    parsed = {}
    for n, b in loads.items():
        k = kind_of(n)
        # ---- 1c format: cp850, CRLF after every line, no quotes, one field per template column
        try:
            text = b.decode("cp850")
        except UnicodeDecodeError as e:
            g.add("1c", n, "DOS code page 850", 1, [str(e)[:60]])
            continue
        g.add("1c", n, "CRLF after every line", 0 if (not b or (b.endswith(b"\r\n") and b.count(b"\n") == b.count(b"\r\n"))) else 1,
              ["a line ends without CRLF"])
        lines = text[:-2].split("\r\n") if text.endswith("\r\n") else text.split("\r\n")
        rows = [OL.to_build(k, ln.split(";")) for ln in lines if ln != ""]      # a sent file is in Acuity's columns
        g.add("1c", n, "no quotes", sum(1 for ln in lines if '"' in ln), [f"line {i + 1}" for i, ln in enumerate(lines) if '"' in ln])
        bad = [i + 1 for i, r in enumerate(rows) if len(r) != KINDS[k]["n"]]
        g.add("9", n, f"field count = template ({KINDS[k]['n']})", len(bad), [f"line {i}" for i in bad])
        if k in OL.FILES:                                 # 24 Dec (SCRUM-392): the Access order number on every order
            no = OL.problems(k, rows) if not bad else []
            g.add("392", n, "every order carries its Access order number", len(no), no)
        parsed[n] = (k, rows)
    # S codes made for PHANT parts (Marc, 7 Dec: FGML), listed by the build - products to be loaded first
    for n, b in files.items():
        if Path(n).name.lower().startswith("phant_s_codes") and n.lower().endswith(".csv"):
            for r in csv.DictReader(io.StringIO(b.decode("utf-8-sig"))):
                s_ = (r.get("S copy") or r.get("S code (FGML, new)") or "").strip()
                if s_:
                    cat_of.setdefault(s_, "FGML")
                    known.add(s_)
    # 7 Dec: accounts loaded first in this set (its own YA004BPC / YA004BPS load files, code in column 2) count as known
    for n, b in files.items():
        u = Path(n).name.upper()
        if n.lower().endswith(".txt") and ("YA004BPC" in u and "YA004BPCDL" not in u
                                            or "YA004BPS" in u and "YA004BPSC" not in u):
            kind_ = "customers" if "YA004BPC" in u else "suppliers"
            codes_ = {ln.split(";")[1] for ln in b.decode("cp850", "replace").splitlines() if ln.count(";") >= 1}
            lists.setdefault(kind_, set())
            lists[kind_] = set(lists[kind_]) | codes_
    # load-first products (their categories count as known)
    for n, (k, rows) in parsed.items():
        if k == "ZSDIITM":
            for r in rows:
                if len(r) > 1:
                    cat_of[r[1]] = r[0]
                    known.add(r[1])
    for n, (k, rows) in parsed.items():
        K = KINDS[k]
        # ---- 5 Ethan's characters, every field
        badc = [(i + 1, j) for i, r in enumerate(rows) for j, v in enumerate(r)
                if not ALLOWED.match(v) and not (K.get("accounts") and FREE_TEXT.search(v))]
        g.add("5", n, "only letters, digits, - _ . and spaces", len(badc),
              [f"line {i} field {j + 1}: {rows[i - 1][j][:20]!r}" for i, j in badc])
        ff = FIX_FIRST in n
        # ---- Run 7 (10 Dec): rows Sage X3 refuses never sit in a main load file (x3_refusals.py, fix_first.py)
        if k in RF.ACCOUNT_COLS:
            c = RF.ACCOUNT_COLS[k]
            bad = [f"{r[c['code']]}: {'; '.join(RF.row_reasons(k, r))}" for r in rows if RF.row_reasons(k, r)]
            if not ff:
                g.add("Run 7", n, "no account Sage X3 refuses (mandatory VAT / company number, their formats; Run 5's "
                      "CA / PT postcode and AE / BR state rules) - those go to fix-first", len(bad), sorted(set(bad)),
                      note=pre)
        # ---- Finance (Claire, 6 Dec; runbook 12b): a new account's code is the first three letters, then 1xx for a
        # customer or 5xx for a supplier (8 Dec: the 7 Dec script numbered suppliers from 100)
        if k in ("YA004BPC", "YA004BPS"):
            pat = re.compile(r"[A-Z0-9]{3}1\d\d" if k == "YA004BPC" else r"[A-Z0-9]{3}5\d\d")
            bad = sorted({r[1] for r in rows if len(r) > 1 and not pat.fullmatch(r[1])})
            g.add("12b", n, f"account codes: three letters then {'1' if k == 'YA004BPC' else '5'}xx (Claire's "
                  "convention)", len(bad), bad)
        # ---- Finance (Claire, 10 Dec; runbook 12b F21): the accounting code (column Q) is Finance's, by Access account -
        # until 10 Dec every load-first customer went out STD, so items posted to the wrong debtors control account
        if k == "YA004BPC" and rows:
            import acccod as AC
            tl = AC.find_list(a.run) if a.run else None
            accx = Path(a.run or ".") / "extract" / "extract_accounts.txt"
            if not tl or not accx.exists():
                g.add("12b", n, "accounting code (column Q) from Finance's customer list", 1,
                      ["Finance's list isn't in ref/ (Customer_List_master.xlsx) - copy it in and run again"])
            else:
                from common import read_grids as _rg
                xg, _ = _rg(accx)
                want = [list(r) for r in rows]
                AC.apply_rows(want, [(x[0], x[1]) for x in xg.get("XREFC", [])], AC.finance_list(tl))
                bad = sorted({f"{r[1]} {r[AC.ACCCOD]} (list: {w[AC.ACCCOD]})" for r, w in zip(rows, want)
                              if len(r) > AC.ACCCOD and r[AC.ACCCOD] != w[AC.ACCCOD]})
                g.add("12b", n, f"accounting code (column Q) = Finance's list by Access account ({tl.name})", len(bad), bad)
        if K.get("accounts"):
            continue
        # ---- Finance (Claire, 1 Dec / 12 Nov; runbook 12b): every open item carries its Document (the Access invoice
        # number) and its Source Document (the order / the supplier's own reference - it prints on remittances), and
        # is dated the accounting date: --accounting-date, else the extract date (items dated after it move to it, keeping
        # their amount). Go-live 20261231 (Acuity, 1 Jan)
        if k in ("YA004BICY", "YA004BISY"):
            g.add("12b", n, "Document (column B) filled on every item", sum(1 for r in rows if len(r) > 1 and not r[1]))
            g.add("12b", n, "Source Document (column N) filled on every item", sum(1 for r in rows if len(r) > 13 and not r[13]))
            day = getattr(a, "accounting_date", "") or a.extract[:10].replace("-", "")
            if day:
                bad = Counter(r[5] for r in rows if len(r) > 5 and r[5] != day)
                g.add("12b", n, f"accounting date = {day}", sum(bad.values()),
                      [f"{d} x{c}" for d, c in bad.items()])
        if k == "ZSDIROU2":
            bad = Counter(r[3] for r in rows if len(r) > 3 and r[3] != "2")
            g.add("Run 7", n, "every route at use status 2, available to use (1 = In development: works orders refused)",
                  sum(bad.values()), [f"status {v} x{c}" for v, c in bad.items()])
        if k in RF.QTY_COLS and not ff:
            bad = [f"line {i + 1}: {r[K['product'][0]]}" for i, r in enumerate(rows) if RF.under_open_min(k, r)]
            g.add("Run 7", n, f"no open quantity under {RF.OPEN_MIN} (a rounding remainder, not open)", len(bad), bad,
                  note=pre)
        if k == "YA004SMR" and not os.environ.get("KEEP_SUPPLIER_LOT"):
            bad = sum(1 for r in rows if len(r) > 15 and r[15])
            g.add("Run 7", n, "supplier lot blank (lot management is off in Sage X3)", bad)
        # ---- 4.1 product codes
        codes = [(i + 1, r[c]) for i, r in enumerate(rows) for c in K.get("product", []) if len(r) > c and r[c]]
        g.add("4.1", n, "product codes: letters, digits, hyphens", sum(1 for _, c in codes if not V7.match(c)),
              [f"line {i}: {c}" for i, c in codes if not V7.match(c)])
        # ---- 9 every product resolves (target's list + load-first products)
        if known:
            miss = sorted({c for _, c in codes if c not in known})
            if k == "YA00408BOM":
                # 1f: a BOM component Access doesn't hold as a product - the line is loaded and flagged by the build
                # ('Issues to fix'); Engineering creates the product or removes the line
                comp_miss = sorted({r[8] for r in rows if len(r) > 8 and r[8] not in known})
                g.add("9 / 1f", n, "BOM components Access doesn't hold as products (loaded, flagged for Engineering)",
                      len(comp_miss), comp_miss, issue=True)
                miss = sorted({r[0] for r in rows if r[0] not in known})
            g.add("9", n, "every product is in the target X3 or loaded first", len(miss), miss)
        else:
            g.add("9", n, "every product is in the target X3 or loaded first", 1, ["no product list (--run <run>/ref/x3)"])
        # ---- PHANT never on stock / orders / works orders (Marc's S-code agreement, 7 Dec)
        if k in ("YA004SMR", "YA004POH", "YA004SOHPJ", "YA004MFG"):
            ph = sorted({c for _, c in codes if cat_of.get(c) == "PHANT"})
            g.add("7 Dec", n, "no PHANT product (moved to its S code)", len(ph), ph)
        # ---- 15 Dec (Sue, CSQ-51): an order line never carries only the product's group - Sage X3 prints the line's
        # description on the pick ticket, delivery note and invoice. The 11 Dec PO file still had 60 (a build bug).
        if k in ("YA004POH", "YA004SOHPJ"):
            dcol = K["product"][0] + 1
            bad = sorted({r[K["product"][0]] for r in rows if len(r) > dcol
                          and re.sub(r"^BOM-\d+\s+", "", " ".join(r[dcol].upper().split())) == "STANDARD LINE"})
            g.add("CSQ-51", n, "no order line described only as STANDARD LINE (the product's name instead)", len(bad), bad)
        # ---- 6.9 site
        if K.get("site"):
            bad = sum(1 for r in rows for c in K["site"] if len(r) > c and r[c] and r[c] != "S01A")
            g.add("6.9", n, "site S01A", bad)
        # ---- 9 accounts resolve
        if K.get("account"):
            col, kind = K["account"]
            have = set(lists.get(kind) or [])
            if have:
                miss = sorted({r[col] for r in rows if len(r) > col and r[col] not in have})
                # 28 Dec: a new customer given its code with run_transactions.py --account-code: its record loads first
                to_come = [c for c in miss if c in new_codes]
                miss = [c for c in miss if c not in new_codes]
                g.add("9", n, f"every {kind[:-1]} is in the target X3", len(miss), miss)
                if to_come:
                    g.add("9", n, f"new {kind} to load BEFORE this file (--account-code)", len(to_come), to_come, note=True)
            else:
                g.add("9", n, f"every {kind[:-1]} is in the target X3", 1, [f"no {kind} list (--run <run>/ref/x3)"])
        # ---- stock: posted date and locations (6.9, 7, 7 Dec decisions)
        if k == "YA004SMR":
            bad = Counter(r[3] for r in rows if len(r) > 3 and r[3] != a.stock_date)
            g.add("6.9", n, f"posted date (IPTDAT) = {a.stock_date}", sum(bad.values()), [f"{d} x{c}" for d, c in bad.items()])
            if locs is None:
                g.add("7", n, "every location is in Jim's listing", 1, ["no location listing (--run <run>/ref/Locations.xlsx)"])
            else:
                bad = Counter(r[17] for r in rows if len(r) > 17 and r[17].upper() not in locs)
                g.add("7", n, "every location is in Jim's listing (INT and the stray EXT BARD left out)",
                      sum(bad.values()), [f"{l} x{c}" for l, c in bad.most_common()])
            g.add("1a", n, "no zero or missing quantity", sum(1 for r in rows if len(r) > 11 and (r[11] in ("", "0"))))
            twins = Counter(tuple(v for j, v in enumerate(r) if j != 6) for r in rows)
            dup = sum(c - 1 for c in twins.values() if c > 1)
            g.add("11", n, "extra lots identical to another but for the line number (real, or doubled? - check the "
                  "stock valuation)", dup, [f"{k[6]} x{c}" for k, c in twins.items() if c > 1], note=True)
        # ---- orders: grouped by order (line 1000 starts one; header the same on every line), dates (Ethan)
        if K.get("order"):
            o, mixed, backwards, current, last = 0, [], 0, None, None
            for r in rows:
                ln = int(float(r[K["order"]["line"]] or 0))
                head = tuple(r[c] for c in K["order"]["head"])
                if ln == 1000 or current is None:
                    o, current, last = o + 1, head, ln
                    continue
                if head != current:
                    mixed.append(o)
                if ln <= last:
                    backwards += 1
                last = ln
            g.add("3 Dec", n, "each order's lines share its header (account, dates, currency)", len(set(mixed)),
                  [f"order #{x}" for x in sorted(set(mixed))])
            g.add("3 Dec", n, "line numbers rise within each order", backwards)
            heads, cur = [], None
            for r in rows:
                if int(float(r[K["order"]["line"]] or 0)) == 1000:
                    heads.append(tuple(r[c] for c in K["order"]["full"]))
            same = [i + 1 for i in range(1, len(heads)) if heads[i] == heads[i - 1]]
            acc = K["account"][0]
            # a warning, not a stop: whether the import splits orders on line 1000 or on the header changing is
            # still Ethan's to confirm (runbook, 7 Dec 14:20) - on line 1000 these load as two orders, as they should
            g.add("3", n, "no two orders in a row with the whole header the same (if X3 splits on the header, they'd merge)",
                  len(same), [f"orders #{i - 1} and #{i} ({heads[i - 1][acc]})" for i in same], note=True)
            for c, name in K.get("future", {}).items():
                bad = sum(1 for r in rows if r[c] and r[c] < a.required_date)
                g.add("Ethan 5 Nov", n, f"{name} not before {a.required_date}", bad)
            bad = sum(1 for r in rows if r[K["orddat"]] and r[K["orddat"]] < ORDER_FLOOR)
            g.add("Ethan 11 Nov", n, f"order date not before {ORDER_FLOOR}", bad)
            if K.get("ship") is not None:
                bad = sum(1 for r in rows if r[K["ship"]] and not (r[K["orddat"]] <= r[K["ship"]] <= (r[K["deliv"]] or "99999999")))
                g.add("Ethan 11 Nov", n, "order date <= ship date <= delivery date", bad)
        # ---- 9 BOM parents / routes / works orders on FGML or PHANT; keys unique
        if K.get("parent") is not None or K.get("wo"):
            col = K.get("parent", 2)
            bad = sorted({r[col] for r in rows if cat_of.get(r[col]) not in ("FGML", "PHANT")})
            # 1f (James, 7 Dec): loaded and highlighted, not held back - an ISSUE (Marc: make it FGML), never a stop
            g.add("9 / 1f", n, "parents / routed / works-order products are FGML or PHANT (else loaded and flagged for Marc)",
                  len(bad), bad, issue=True)
        if K.get("key"):
            dup = [kk for kk, c in Counter(tuple(r[i] for i in K["key"]) for r in rows).items() if c > 1]
            g.add("9", n, "keys unique", len(dup), ["/".join(d) for d in dup])
        if k == "ZSDIITM":
            dup = [c for c, x in Counter(r[1] for r in rows).items() if x > 1]
            g.add("9", n, "product codes unique", len(dup), dup)
        if k == "YITC":
            dup = [c for c, x in Counter(r[2] for r in rows).items() if x > 1]
            g.add("9", n, "one cost per product", len(dup), dup)
            zero = [r[2] for r in rows if len(r) > 9 and r[9] in ("0", "0.0", "")]
            g.add("1a", n, "products at zero cost (load at 0, listed for SDI to supply a cost)", len(zero), zero, note=True)
    # ---- Run 7 (10 Dec): rows that depend on a fix-first account are fix-first too (they'd fail for want of it)
    from fix_first import ACCOUNT_OF
    held_acc = {"c": set(), "s": set()}
    for n, (k, rows) in parsed.items():
        if FIX_FIRST in n and k in ("YA004BPC", "YA004BPS"):
            held_acc["c" if k == "YA004BPC" else "s"] |= {r[1] for r in rows if len(r) > 1}
    for n, (k, rows) in parsed.items():
        if FIX_FIRST in n or k not in ACCOUNT_OF:
            continue
        col, side = ACCOUNT_OF[k]
        bad = sorted({r[col] for r in rows if len(r) > col and r[col] in held_acc[side]})
        g.add("Run 7", n, "no row for an account that is fix-first (it moves with its account)", len(bad), bad)
    # ---- Run 7: every works order X3 refuses (no BOM 10 / no route 10 / raw material) has moved to fix-first
    for n in sorted(books):
        if kind_of(n) != "YA004MFG" or FIX_FIRST in n:
            continue
        wb = _lw0(io.BytesIO(files[n]), read_only=True)
        refused = {int(r[0]) for r in (wb["Issues to fix"].iter_rows(min_row=2, values_only=True)
                                       if "Issues to fix" in wb.sheetnames else []) if r and r[0] and RF.mfg_reason(r[1])}
        moved = {int(r[0]) for r in (wb["Moved to fix-first"].iter_rows(min_row=2, values_only=True)
                                     if "Moved to fix-first" in wb.sheetnames else []) if r and r[0]}
        left = sorted(refused - moved)
        g.add("Run 7", n, "no works order Sage X3 refuses (no BOM 10, no route 10, raw material) in the load - those go "
              "to fix-first", len(left), [f"data sheet row {x}" for x in left], note=pre)
    # ---- 1e a transactions set is complete: all six transaction files, never one quietly missing (7 Dec)
    six = ("YA004SMR", "YA004POH", "YA004SOHPJ", "YA004MFG", "YA004BICY", "YA004BISY")
    have = {kind_of(n) for n in loads}
    if getattr(a, "orders_only", False):
        six = ("YA004SOHPJ", "YA004MFG")            # 27 Dec: the two order files now, the other four on 1 January
    if have & set(six):
        miss = [k for k in six if k not in have]
        g.add("1e", "(set)", "both order files are in the set (orders only)" if getattr(a, "orders_only", False) else "all six transaction files are in the set",
              len(miss), miss)
    # ---- 1c every load file has its spreadsheet (and the other way round), with the same rows
    stem = lambda s: re.sub(r"\.(txt|xlsx)$", "", s, flags=re.I)
    tx, xl = {stem(n): n for n in loads}, {stem(n): n for n in books}
    for s_, n in tx.items():
        g.add("1c", n, "has its spreadsheet beside it", 0 if s_ in xl else 1, [] if s_ in xl else [Path(s_).name + ".xlsx missing"])
    for s_, n in xl.items():
        if s_ not in tx:
            g.add("1c", n, "has its load file beside it", 1, [Path(s_).name + ".txt missing"])
    # ---- 1f nothing held back: no load workbook keeps rows aside; every row with an issue is in the load
    from openpyxl import load_workbook as _lw
    for n in sorted(books):
        try:
            wb = _lw(io.BytesIO(files[n]), read_only=True)
        except Exception:                                    # noqa: BLE001
            continue
        if "Held back" in wb.sheetnames:
            held = sum(1 for r in wb["Held back"].iter_rows(min_row=2, values_only=True) if r and any(v not in (None, "") for v in r))
            g.add("1f", n, "nothing held back (every row in the load, issues highlighted)", held,
                  [f"{held} rows on its 'Held back' sheet - build with --load-all"])
        if "Issues to fix" in wb.sheetnames:
            iss = [r for r in wb["Issues to fix"].iter_rows(min_row=2, values_only=True) if r and r[1]]
            kinds = Counter(str(r[1]).split(" - ")[0][:60] for r in iss)
            g.add("1f", n, "rows with an issue - IN the load, highlighted, on 'Issues to fix'", len(iss),
                  [f"{k} x{v}" for k, v in kinds.most_common()], issue=True)
    # ---- 1f every extract row is in its file (transactions): the extract's grids against the load files
    ext = Path(a.run) / "extract" / "extract_transactions.txt" if a.run else None
    if ext and ext.exists():
        raw = ext.read_bytes()
        t = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig", "replace")
        grid = Counter(ln.split("\t", 1)[0] for ln in t.splitlines() if ln.strip())
        not_open = Counter()                 # Run 7: rows not open (under 0.001) - listed on the set workbook
        for n in files:
            if n.lower().endswith(".xlsx") and "accounted" in n.lower():
                wb = _lw0(io.BytesIO(files[n]), read_only=True)
                if "Not open (under 0.001)" in wb.sheetnames:
                    not_open.update(r[0] for r in wb["Not open (under 0.001)"].iter_rows(min_row=2, values_only=True) if r and r[0])
        for kind, gname in (("YA004SOHPJ", "SOH"), ("YA004POH", "POH"), ("YA004MFG", "WOR"), ("YA004SMR", "SMR"),
                            ("YA004BICY", "BICX"), ("YA004BISY", "BISX")):
            mine = [(n, rows) for n, (k, rows) in parsed.items() if k == kind]
            if not mine or not grid.get(gname):
                continue
            main_ = next((n for n, _ in mine if FIX_FIRST not in n), mine[0][0])
            in_load = sum(len(rows) for n, rows in mine if FIX_FIRST not in n)
            in_ff = sum(len(rows) for n, rows in mine if FIX_FIRST in n)
            out_ = sum(left_out.values()) if gname == "SOH" else 0          # 28 Dec: --leave-out-order
            if out_:
                g.add("1f", main_, "sales orders and lines left out by SDI's decision (--leave-out-order, --leave-out-line), lines", out_, sorted(left_out), note=True)
            short = grid[gname] - in_load - in_ff - not_open[kind] - out_
            g.add("1f", main_, f"every extract row is accounted for ({gname} {grid[gname]:,} in the extract: {in_load:,} "
                  f"in the load, {in_ff:,} fix-first, {not_open[kind]:,} not open" + (f", {out_:,} left out by decision" if out_ else "") + ")", max(short, 0),
                  [f"{short:,} rows missing"] if short > 0 else [])
    # ---- 9 STOP: rows dropped in the extract for want of an account (RUN_SUMMARY / the accounted-for workbook)
    texts = [b.decode("utf-8", "replace") for n, b in files.items() if n.lower().endswith(".md") and "RULES_CHECK" not in n]
    if a.run and (Path(a.run) / "out" / "RUN_SUMMARY.md").exists():
        texts.append((Path(a.run) / "out" / "RUN_SUMMARY.md").read_text(encoding="utf-8"))
    for n in files:
        if n.lower().endswith(".xlsx") and "accounted" in n.lower():
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(files[n]), read_only=True)
            texts.append(" ".join(str(v) for ws in wb.worksheets for r in ws.iter_rows(values_only=True) for v in r if v))
    dropped = Counter()
    for t in texts:
        # the extract's CHECK lines (old label "... dropped - ... no Sage account"; 7 Dec: "... no Sage account (in the
        # extract on the Access code)" and "... - not in the extract") - every one must be 0 (1f)
        for what, num in re.findall(r"^- ([^:\n]*(?:no Sage account|not in the extract)[^:\n]*): \*\*(\d+)\*\*$", t, flags=re.M):
            dropped[what] = max(dropped[what], int(num))
    if getattr(a, "orders_only", False):     # 28 Dec: only sales order lines matter to this set
        dropped = Counter({k: v for k, v in dropped.items() if k.startswith("SOH")})
    has_acc = any(kind_of(n) in ("YA004POH", "YA004SOHPJ", "YA004BICY", "YA004BISY") for n in loads)
    if not has_acc:
        pass                                     # stock / master data carry no account: the STOP check is the orders'
    elif not texts:
        g.add("9", "(set)", "STOP check: rows without a Sage account or a part / account code (must be 0)", 1,
              ["no RUN_SUMMARY.md to read the extract's CHECK grid from (--run <run dir>)"])
    elif has_acc:
        g.add("9", "(set)", "STOP check: rows without a Sage account or a part / account code (must be 0)", sum(dropped.values()),
              [f"{k} {v}" for k, v in dropped.items() if v])
    import datetime as _dt
    today = _dt.date.today().strftime("%Y%m%d")
    g.add("11", "(set)", f"moved dates ({a.required_date}) not already past today ({today})",
          0 if a.required_date >= today else 1, [] if a.required_date >= today else ["rebuild with a later --required-date"])
    # ---- 1 every file states its extract's time, and the run's files come from one extract session (within an hour)
    from openpyxl import load_workbook
    import datetime as _d
    times = {}
    for n in sorted(books):
        try:
            wb = load_workbook(io.BytesIO(files[n]), read_only=True)
            notes = wb["Notes"] if "Notes" in wb.sheetnames else None
            text = " ".join(str(v) for r in notes.iter_rows(values_only=True) for v in r if v) if notes else ""
        except Exception:                                    # noqa: BLE001 - a workbook openpyxl can't read
            text = ""
        m = re.search(r"as at (\d{4}-\d\d-\d\d \d\d:\d\d)", text)
        g.add("1", n, "states the time of the extract it came from", 0 if m else 1,
              [] if m else ["its Notes give no 'as at' time" + (" - the extract has none (re-extract, 1d)" if "isn't recorded" in text else "")])
        if m:
            times[n] = _d.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M")
    if getattr(a, "orders_only", False) or getattr(a, "master_sent", False):   # the products, BOMs and routes are the set already sent, on purpose
        now = ("YA004SOHPJ", "YA004MFG") if getattr(a, "orders_only", False) else \
            ("YA004SOHPJ", "YA004MFG", "YA004SMR", "YA004POH", "YA004BICY", "YA004BISY")
        old = {n: t for n, t in times.items() if kind_of(n) not in now}
        times = {n: t for n, t in times.items() if n not in old}
        if old:
            g.add("1", "(set)", f"products, BOMs and routes are the set already sent, extracted {min(old.values()):%d %b %H:%M} "
                  "(only the transaction files are new)", 0)
    if times:
        span = (max(times.values()) - min(times.values())).total_seconds() / 60
        g.add("1", "(set)", "one extract session: every file's 'as at' within 60 minutes", 0 if span <= 60 else 1,
              [] if span <= 60 else [f"{min(times.values()):%d %b %H:%M} to {max(times.values()):%d %b %H:%M}"])
        if a.extract:
            g.add("1", "(set)", f"the extract is the one named ({a.extract})", 0 if any(t.strftime("%Y-%m-%d %H:%M") == a.extract
                  for t in times.values()) else 1)
    return g


def report(g, folder, a, src):
    lines = ["# Rules check", "", f"Set: {src}  ", f"Stock date {a.stock_date} · required dates from {a.required_date} · "
             f"extract {a.extract or '-'} · target lists {Path(a.run) / 'ref' if a.run else '-'}", "",
             f"**{'FAILED' if g.failed else 'PASSED'}**: " + ", ".join(f"{k} {v}" for k, v in Counter(r[3] for r in g.rows).items()),
             "", "| Rule | File | Check | Result | Count | Examples |", "|---|---|---|---|---|---|"]
    lines += [f"| {r[0]} | {Path(r[1]).name} | {r[2]} | {r[3]} | {r[4]} | {r[5]} |" for r in g.rows]
    md = "\n".join(lines) + "\n"
    if folder:
        Path(folder).mkdir(parents=True, exist_ok=True)
        (Path(folder) / "RULES_CHECK.md").write_text(md, encoding="utf-8")
    return md


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("set", help="the hand-over folder (or a zip, to check one already made)")
    ap.add_argument("--run", default="", help="the run dir: <run>/ref/x3 (target lists) and <run>/ref/Locations.xlsx")
    ap.add_argument("--stock-date", required=True)
    ap.add_argument("--accounting-date", default="", help="the two ledgers' accounting date (default: the extract's date)")
    ap.add_argument("--required-date", required=True, help="the date past required / expected dates were moved to")
    ap.add_argument("--extract", default="", help="the extract's as-at as the Notes sheets state it, e.g. '2 Dec 2026 18:51'")
    ap.add_argument("--zip", default="", help="make this zip of the set - only if the check passes")
    ap.add_argument("--master-sent", action="store_true", help="28 Dec: products, BOMs and routes are the set Acuity has")
    ap.add_argument("--report", default="", help="folder for RULES_CHECK.md (default: the set folder)")
    ap.add_argument("--orders-only", action="store_true",
                    help="sales and works orders alone, against the product set already sent (27 Dec)")
    ap.add_argument("--before-fix-first", action="store_true",
                    help="a build's own out folder, before fix_first.py splits it (regenerate step 3b): rows Sage X3 "
                         "refuses are listed (NOTE), not a stop - the hand-over set's check stops on them")
    a = ap.parse_args(argv)
    files = read_set(a.set)
    g = check(files, a)
    ag = Path(a.set) / "agreed_exceptions.json" if Path(a.set).is_dir() else None
    agreed = json.loads(ag.read_text(encoding="utf-8")) if ag and ag.exists() else \
        json.loads(files.get("agreed_exceptions.json", b"[]").decode("utf-8"))
    g.apply_exceptions(agreed)
    folder = a.report or (a.set if Path(a.set).is_dir() else "")
    md = report(g, folder, a, a.set)
    print(md)
    if g.failed:
        print(f"STOP: {len(g.failed)} check(s) failed - no zip made. Fix the build (not the file by hand) and run again.")
        return 1
    if a.zip:
        src = Path(a.set)
        with zipfile.ZipFile(a.zip, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(src.rglob("*")):
                if f.is_file():
                    k, name = OL.kind_of(f.name), str(f.relative_to(src)).replace("\\", "/")
                    if k and f.suffix.lower() == ".txt":      # 24 Dec: the order files in Acuity's columns
                        z.writestr(name, OL.text_for_acuity(k, f.read_bytes()))
                    elif k and f.suffix.lower() == ".xlsx":
                        z.writestr(name, OL.workbook_for_acuity(k, f.read_bytes()))
                    else:
                        z.write(f, name)
        print(f"-> {a.zip} (with RULES_CHECK.md)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
