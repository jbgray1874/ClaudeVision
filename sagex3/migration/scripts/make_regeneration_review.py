"""The regeneration, laid out for checking: every SQL extract in run order and every data-cleansing rule (2 Dec 2026).

James, 2 Dec: "for the SQL runs, are the SQL all ready and do we have all the rules in? Can we see all those so I
can check them, for the data cleansing."

Built straight from the files that run, so what is checked is what will run:
  * each SQL file in run order: its own description (the comment at its top), what it writes - scanned from the SQL
    (temporary tables only = read-only; migration.* = SDI's own migration objects; anything else is flagged), the
    grids it outputs, and the full SQL to read;
  * each Python builder's rules (its docstring) and the transaction rules Ethan's runs added;
  * the runbook's rule sections (golden rules, codes, characters, data rules by area, locations, checks, traps);
  * the dates and settings that must be right for this run, and the open questions.

    python make_regeneration_review.py <out.html>

The page can hold account names (the cross-reference SQL lists the new accounts), so it's written outside git.
"""
import ast
import datetime as dt
import html
import re
import subprocess
import sys
from pathlib import Path

import markdown

MIG = Path(__file__).resolve().parent.parent
REPO = MIG.parent.parent
RUNBOOK = MIG / "SDI_X3_Migration_Runbook.md"

STEPS = [  # (step, file, when / why)
    ("1a", "sql/add_new_accounts_to_xref.sql", "First. Puts the new accounts into SDI's own cross-reference tables (migration schema)."),
    ("1b", "sql/views_v2.sql", "Straight after 1a. Re-creates SDI's own migration views the transactions are read through."),
    ("2", "rebuild/sql/extract_accounts.sql", "Every customer and supplier with its Sage code; any opened since the last build (NEWC / NEWS)."),
    ("3", "rebuild/sql/extract_products.sql", "Products, their activity, stock, orders, BOMs and costs."),
    ("4", "sql/product_suppliers_v4.sql", "Every supplier of every product, with the new supplier codes."),
    ("5", "rebuild/sql/extract_routes.sql", "Routes (operations, work centres, times)."),
    ("6", "rebuild/sql/extract_transactions.sql", "After 1a / 1b have committed. Open SOs, POs, stock, customer and supplier open items, works orders."),
    ("7", "sql/branch_addresses.sql", "The supermarket account's store branch numbers (MIG-BR)."),
    ("8", "sql/bins_and_delivery.sql", "New to the list (2 Dec): Access bins by warehouse, for the stock locations."),
]
BUILDERS = [  # (group, file, function docstrings too)
    ("Master data (Track 2) - rebuild/run.py", "rebuild/run.py", []),
    ("Master data (Track 2) - rebuild/run.py", "rebuild/common.py", ["product_code", "x3_text"]),
    ("Master data (Track 2) - rebuild/run.py", "rebuild/products.py", []),
    ("Master data (Track 2) - rebuild/run.py", "rebuild/boms.py", []),
    ("Master data (Track 2) - rebuild/run.py", "rebuild/routes.py", []),
    ("Master data (Track 2) - rebuild/run.py", "rebuild/costs.py", []),
    ("Master data (Track 2) - rebuild/run.py", "rebuild/product_suppliers.py", []),
    ("Customers and suppliers", "scripts/apply_run5_customer_fixes.py", []),
    ("Customers and suppliers", "scripts/renumber_branch_addresses.py", []),
    ("Customers and suppliers", "scripts/apply_supplier_ids.py", []),
    ("Customers and suppliers", "scripts/merge_new_accounts.py", []),
    ("Opening transactions and finance (Track 1) - scripts/run_transactions.py", "scripts/run_transactions.py",
     ["x3_rules", "reference_inputs", "references"]),
    ("Opening transactions and finance (Track 1) - scripts/run_transactions.py", "scripts/map_bins.py", []),
    ("Opening transactions and finance (Track 1) - scripts/run_transactions.py", "scripts/build_mapped_guides.py", []),
    ("Opening transactions and finance (Track 1) - scripts/run_transactions.py", "scripts/populate_guides.py", []),
    ("Opening transactions and finance (Track 1) - scripts/run_transactions.py", "scripts/recode_ledgers_v7.py", []),
    ("Opening transactions and finance (Track 1) - scripts/run_transactions.py", "scripts/build_mfg.py", []),
    ("Opening transactions and finance (Track 1) - scripts/run_transactions.py", "scripts/build_bicy_bisy.py", []),
    ("Opening transactions and finance (Track 1) - scripts/run_transactions.py", "scripts/build_sheets.py", []),
]
RULE_SECTIONS = ["## 1.", "## 4.", "## 5.", "## 6.", "## 7.", "## 8.", "## 9.", "## 11."]
WRITE = re.compile(r"\b(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM|MERGE\s+INTO|ALTER\s+TABLE|TRUNCATE\s+TABLE|"
                   r"DROP\s+(?:TABLE|VIEW|INDEX)(?:\s+IF\s+EXISTS)?|SELECT\b[^;]*?\bINTO|"
                   r"CREATE\s+(?:OR\s+ALTER\s+)?(?:UNIQUE\s+)?(?:CLUSTERED\s+|NONCLUSTERED\s+)?(?:TABLE|VIEW|INDEX\s+\w+\s+ON))"
                   r"\s+([#\w.\[\]]+)", re.I | re.S)
OPEN = [
    "<b>Stock posted date</b> (YA004SMR column D): the day Ethan loads the stock. <code>run_transactions.py --stock-date</code> "
    "still defaults to 20261031 (Run 3) - give the load day for this run, and 20261231 for go-live.",
    "<b>Accounting date</b> (YA004BICY / BISY column F): the extract's own 'as at' date (James, 12 Nov). The view's "
    "20261031 literals are replaced by it. Go-live: the 31 Dec extract gives 20261231.",
    "<b>Cost year</b> (YITC): <code>--cost-year 2026</code> (fiscal year 3) for test loads, 2027 (fiscal year 4) for "
    "go-live. Ethan: which for this week's production load?",
    "<b>PHANT transactions</b>: do open stock, SO lines and PO lines on a PHANT move to its new S code? (Ethan / Marc; "
    "<code>phant_s_codes.csv</code> is the map.)",
    "<b>Portuguese county</b> (YA004BPC column X): Ethan's summary says fill it, his tested lines leave it blank - "
    "the build follows the tested lines.",
    "<b>Finance</b>: the real VAT / SIRET for the 11 French and Spanish suppliers, and the IBANs for BAL500 (FR) and "
    "LKW500 (AT).",
    "<b>Customs data on products</b> (for Commercial Invoices after go-live): the product template ZSDIITM has no "
    "commodity code or country of origin column, so Access's PMA_COMMODITY_CODE / origin don't reach X3. Ethan: "
    "which template / columns carry them (SCRUM-374)?",
    "<b>ZSDIROU2</b>: the one Run 5 route error - Ethan to send its details.",
    "<b>New accounts since 18 Nov</b>: if extract_accounts shows any (NEWC / NEWS), their builders still read the "
    "old scratchpad and are fixed the same way on the day.",
]
UPLOADS = ["the 8 SQL outputs above (Results To File, tab-delimited, the whole output)",
           "Run 5's loaded files: YA004BPC, YA004BPCDL, YA004BPS, YA004BPSC, ZSDIITM, YITC",
           "Marc's X3 location list (the 22 Oct spreadsheet)",
           "the supermarket account's X3 code(s) for the branch renumbering",
           "Ethan's Run 5 fixed lines and the held-addresses workbook are already here (uploaded 30 Nov / 1 Dec)"]


def esc(s):
    return html.escape(str(s or ""))


def header_comment(text):
    out = []
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("--"):
            out.append(s[2:].rstrip())
        elif s == "" and out:
            out.append("")
        elif out:
            break
    return "\n".join(out).strip()


def strip_sql(text):
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = re.sub(r"--[^\n]*", " ", text)
    return re.sub(r"'(?:[^']|'')*'", "''", text)


def writes(text):
    temp, own, other = set(), set(), set()
    for m in WRITE.finditer(strip_sql(text)):
        t = m.group(1).strip("[]")
        if t.startswith("#") or t.lower().startswith("@"):
            temp.add(t)
        elif t.lower().startswith("migration."):
            own.add(t)
        else:
            other.add(t)
    return sorted(temp), sorted(own), sorted(other)


def grids(text):
    if not re.search(r"AS\s+grid\b", text, re.I):      # a script that outputs no labelled grids (e.g. the views)
        return []
    return sorted(set(re.findall(r"SELECT\s+'([A-Z0-9_]{2,12})'\s+AS\s+grid", text, re.I)) |
                  set(re.findall(r"SELECT\s+'([A-Z0-9_]{2,12})'\s*,", text)))


def docs(path, funcs):
    t = ast.parse(path.read_text(encoding="utf-8"))
    out = [("", ast.get_docstring(t) or "(no description)")]
    for n in ast.walk(t):
        if isinstance(n, ast.FunctionDef) and n.name in funcs and ast.get_docstring(n):
            out.append((n.name + "()", ast.get_docstring(n)))
    return out


def runbook_sections(md):
    lines, keep, on = md.splitlines(), [], False
    for ln in lines:
        if ln.startswith("## "):
            on = any(ln.startswith(s) for s in RULE_SECTIONS)
        if on:
            keep.append(ln)
    return "\n".join(keep)


def main(argv=None):
    out = Path((argv or sys.argv[1:] or ["Regeneration_review.html"])[0])
    try:
        commit = subprocess.run(["git", "-C", str(REPO), "log", "-1", "--format=%h %cd", "--date=format:%d %b %Y %H:%M"],
                                capture_output=True, text=True).stdout.strip()
    except OSError:
        commit = ""
    parts, flags = [], []
    rows = []
    for step, rel, why in STEPS:
        f = MIG / rel
        if not f.exists():
            flags.append(f"{rel} is missing")
            rows.append(f"<tr class='bad'><td>{step}</td><td><code>{esc(rel)}</code></td><td colspan='3'>MISSING</td></tr>")
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        temp, own, other = writes(text)
        if other:
            flags.append(f"{rel} writes to {', '.join(other)} - outside the migration schema")
        ro = ("<span class='ok'>read-only</span>" + (" (temporary tables only)" if temp else "")) if not own and not other \
            else ("<span class='own'>changes SDI's own migration objects only</span>: " + esc(", ".join(own))) if not other \
            else "<span class='badtxt'>WRITES OUTSIDE THE MIGRATION SCHEMA</span>: " + esc(", ".join(other))
        dates = sorted(set(re.findall(r"'(20\d{6})'", text)))
        rows.append(f"<tr><td><b>{step}</b></td><td><code>{esc(rel)}</code><br><span class='muted'>{len(text.splitlines())} lines</span></td>"
                    f"<td>{esc(why)}</td><td>{ro}</td><td>{esc(', '.join(grids(text))) or '-'}"
                    + (f"<br><span class='muted'>date literals: {esc(', '.join(dates))}</span>" if dates else "") + "</td></tr>")
        parts.append(f"<details class='sql'><summary><b>{step}</b> <code>{esc(rel)}</code> - {esc(why)}</summary>"
                     f"<h4>What it says about itself</h4><pre class='doc'>{esc(header_comment(text))}</pre>"
                     f"<h4>The SQL</h4><pre class='code'>{esc(text)}</pre></details>")
    builder_html, last = [], None
    for group, rel, funcs in BUILDERS:
        f = MIG / rel
        if group != last:
            builder_html.append(f"<h3>{esc(group)}</h3>")
            last = group
        if not f.exists():
            builder_html.append(f"<p class='badtxt'>{esc(rel)} missing</p>")
            continue
        body = "".join(f"<h4>{esc(n)}</h4><pre class='doc'>{esc(d)}</pre>" if n else f"<pre class='doc'>{esc(d)}</pre>"
                       for n, d in docs(f, funcs))
        builder_html.append(f"<details class='py'><summary><code>{esc(rel)}</code> - {esc(docs(f, [])[0][1].splitlines()[0])}</summary>{body}</details>")
    rules = markdown.markdown(runbook_sections(RUNBOOK.read_text(encoding="utf-8")), extensions=["tables", "sane_lists"])
    status = ("<div class='box ok'><b>All 9 SQL files are in the repo, and every one is read-only or changes only SDI's "
              "own migration objects.</b> The build scripts are coded with every rule below; the transactions chain no "
              "longer depends on the lost scratchpad (2 Dec).</div>") if not flags else \
        "<div class='box bad'><b>Check:</b><ul>" + "".join(f"<li>{esc(x)}</li>" for x in flags) + "</ul></div>"
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Regeneration review</title><style>
:root{{--y:#F5D947;--t:#1f2321;--muted:#626763;--line:#e3e4e0;--bg:#f2f2ee;--card:#fff;--soft:#f7f7f4;--g:#1e7a3a;--gb:#e3f4e8;--a:#a06400;--ab:#fff1c7;--r:#b42318;--rb:#fde2e1;--ink:#1d1e1d}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;--card:#1c1d1c;--soft:#222322;--g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;--r:#ff998d;--rb:#3a1d1b}}}}
:root[data-theme="dark"]{{--t:#ececea;--muted:#a3a7a4;--line:#363837;--bg:#121312;--card:#1c1d1c;--soft:#222322;--g:#7fd39a;--gb:#16301f;--a:#f2c661;--ab:#3a2f12;--r:#ff998d;--rb:#3a1d1b}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--t);font:14px/1.5 'Segoe UI',Arial,sans-serif}}
header{{background:linear-gradient(135deg,#1b1c1b,#2b2c2a);color:#fff;border-bottom:4px solid var(--y);padding:20px 16px}}
header .brand{{color:var(--y);font-weight:800;font-size:13px}}header h1{{margin:4px 0;font-size:26px}}header p{{margin:0;color:#cfd1ce;font-size:13px}}
main{{max-width:1200px;margin:0 auto;padding:16px}}
section{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin-bottom:16px;overflow-wrap:anywhere}}
h2{{font-size:18px;margin:0 0 8px}}h3{{font-size:15px;margin:16px 0 6px}}h4{{font-size:13px;margin:10px 0 4px;color:var(--muted)}}
table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{border-top:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:var(--ink);color:#fff;font-weight:600}}td:first-child,th:first-child{{white-space:nowrap}}.tw{{overflow-x:auto}}
code{{background:var(--soft);border:1px solid var(--line);border-radius:4px;padding:0 4px;font-size:12px}}
pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:var(--soft);border:1px solid var(--line);border-radius:8px;padding:10px;font-size:12px;max-height:520px;overflow:auto}}
pre.doc{{font-family:inherit;font-size:13px}}details{{border:1px solid var(--line);border-radius:10px;padding:8px 12px;margin:8px 0;background:var(--card)}}
summary{{cursor:pointer}}.ok{{color:var(--g);font-weight:700}}.own{{color:var(--a);font-weight:700}}.badtxt{{color:var(--r);font-weight:700}}.muted{{color:var(--muted)}}
.box{{border-radius:10px;padding:10px 14px;margin:8px 0}}.box.ok{{background:var(--gb)}}.box.bad{{background:var(--rb)}}.box.warn{{background:var(--ab)}}
.rules table{{margin:8px 0}}.rules h2{{font-size:17px;margin-top:22px;border-top:2px solid var(--y);padding-top:10px}}
nav a{{color:inherit;margin-right:14px;font-weight:600}}
</style></head><body>
<header><div class="brand">we.are.sdi · Sage X3 migration</div><h1>Regeneration: the SQL and the cleansing rules</h1>
<p>Generated {dt.datetime.now():%d %b %Y %H:%M} from branch claude/eloquent-babbage-o9etz3 ({esc(commit)}) - straight from the files that run.</p></header>
<main>
<nav><a href="#ready">Ready?</a><a href="#sql">1. The SQL, in order</a><a href="#build">2. What the build does</a><a href="#rules">3. The cleansing rules</a><a href="#open">4. To confirm</a></nav>
<section id="ready"><h2>Ready to run?</h2>{status}
<h3>Upload after running the SQL</h3><ul>{''.join(f'<li>{esc(u)}</li>' for u in UPLOADS)}</ul>
<h3>Then Claude runs</h3><ol><li><code>rebuild/run.py</code> - products (with the PHANT S copies), BOMs, routes, costs, product-suppliers, and the what-changed write-up</li>
<li><code>scripts/run_transactions.py</code> - YA004SMR (stock), YA004POH (POs), YA004SOHPJ (SOs), YA004MFG (works orders), YA004BICY / BISY (customer and supplier open items), with its run summary and control totals</li>
<li><code>scripts/apply_run5_customer_fixes.py</code> then <code>scripts/renumber_branch_addresses.py</code> - YA004BPC / BPCDL</li>
<li>the checklist in section 9 of the runbook (below), then the full set back to James with the change report</li></ol></section>
<section id="sql"><h2>1. The SQL, in the order to run it</h2>
<p class="muted">In SSMS on SDILive, one morning, Results To File (tab-delimited, the whole output). "Writes" is scanned from each file: temporary tables (#...) disappear when the query ends.</p>
<div class="tw"><table><thead><tr><th>Step</th><th>File</th><th>When / why</th><th>Writes</th><th>Grids it outputs</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<h3>Each file: its own description and the full SQL</h3>{''.join(parts)}</section>
<section id="build"><h2>2. What the build does with it - each script's rules, in its own words</h2>{''.join(builder_html)}</section>
<section id="rules" class="rules"><h2>3. The cleansing rules (runbook sections 1, 4-9 and 11)</h2>{rules}</section>
<section id="open"><h2>4. To confirm before or during this run</h2><ul>{''.join(f'<li>{o}</li>' for o in OPEN)}</ul></section>
</main></body></html>"""
    out.write_text(page, encoding="utf-8")
    print(f"{out} - {len(STEPS)} SQL files, {len(BUILDERS)} scripts; " + ("all clear" if not flags else "; ".join(flags)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
