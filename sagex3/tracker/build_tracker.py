"""
Programme tracker - the item list (PM-01, Jira SCRUM-363). Written 30 Nov 2026.

James (30 Nov): "can we put on another page / link below estimating and live orders so we can track all these jira /
reporting items which are also easily exportable for Marc to track and update and send back to us any changes?"

This builds tracker_items.json: every Sage X3 item, from
  * Jira (project SCRUM) - an export saved from the Jira search (the session's searchJiraIssuesUsingJql pages, merged
    into one list of {key, summary, status, parent, updated});
  * Customer Services' Sage questions workbook (Selina's "Sage_Questions.xlsx") - one row per question (CS-11);
  * the Import Run 5 fixes (Ethan, 20 Nov; MIG-R5) - one row per load file.
The portal page (tracker_page.html, tracker_routes.py) shows it, keeps what people type against each item on the
server, and exports / imports the Excel copy Acuity works in.

No customer names: they are taken out of titles (git, Acuity). The two finance-only rebate items (REP-22, REP-23) are
kept with a neutral title and finance_only = true: the Acuity export leaves them out (they are NOT done).

    python build_tracker.py --jira <jira_all.json> [--questions <Sage_Questions.xlsx>] [--out tracker_items.json]
"""
import argparse
import datetime as dt
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
JIRA_URL = "https://wearesdi.atlassian.net/browse/"

# Sage X3 scope: these parents and their children, plus top-level items with an X3 reference
X3_PARENTS = {"SCRUM-40", "SCRUM-208", "SCRUM-210", "SCRUM-212", "SCRUM-213", "SCRUM-241", "SCRUM-250"}
X3_REF = re.compile(r"^(REP|EST|LO|INT-X3|UAT|CS|MIG|SHT|OPP|PM)[-\s]", re.I)
LEFT_OUT = {"SCRUM-341"}                       # estimating performance on one pack - not Sage X3
# Sage X3 items with no parent epic and no X3 reference in the title - brought in by key (9 Dec sync with Jira)
INCLUDE = {"SCRUM-330": "Sage X3 set-up", "SCRUM-338": "Live Orders"}
GROUP_BY_PARENT = {"SCRUM-212": "Reports", "SCRUM-241": "Live Orders", "SCRUM-210": "Estimating",
                   "SCRUM-250": "Customer Services", "SCRUM-208": "Opportunities (SDI Live)",
                   "SCRUM-213": "Spreadsheets"}
GROUP_BY_REF = [("REP", "Reports"), ("LO", "Live Orders"), ("INT-X3-06", "Live Orders"), ("EST", "Estimating"),
                ("INT-X3-03", "Estimating"), ("CS", "Customer Services"), ("UAT", "Customer Services"),
                ("OPP", "Opportunities (SDI Live)"), ("SHT", "Spreadsheets"), ("PM", "Programme"),
                ("MIG", "Data migration"), ("INT-X3", "Integrations")]
# the new server (James, 23 Dec: "add the server and jira tickets to our daily sage" meetings): SDI's own, not Acuity's
SERVER_EPICS = {"SCRUM-278": "Licences and preparation", "SCRUM-279": "Host", "SCRUM-280": "VM 1 (Windows 11, graphics card)",
                "SCRUM-281": "VM 2 (Linux)", "SCRUM-282": "VM 1 software", "SCRUM-283": "VM 2 software",
                "SCRUM-284": "Backups, updates, power", "SCRUM-285": "Handover and go-live"}
FINANCE_ONLY = {"SCRUM-275": "REP-22 Rebate report (finance only)",
                "SCRUM-277": "REP-23 Partnership rebate tracking (finance only)"}
# SDI's own items, left out of Acuity's copy like the finance ones (1 Dec, James: the portal's direct loading into
# Sage X3 isn't raised with Acuity)
SDI_ONLY = {"SCRUM-335", "SCRUM-339"}
# Customer names never go in git or to Acuity. The patterns live in a PRIVATE file (not in git): --names
# <file.json>, a list of [regex, replacement]. Without it the build stops, so titles are never written unscrubbed.
NAMES = []
RUN5 = [  # Ethan, Import Run 5 (20 Nov) - MIG-R5, SCRUM-362. No customer names: countries only.
    ("BPC", "YA004BPC customers: add the held-back addresses back, fixed (Canadian postcodes without the space; "
            "Portuguese postcodes without the dash, county filled; state field emptied where it holds a city or "
            "country - UAE, Brazil)"),
    ("BPCDL", "YA004BPCDL delivery addresses: the held addresses back into the main file"),
    ("BPS", "YA004BPS suppliers: real VAT / SIRET for the 11 French and Spanish suppliers (from Finance), then retest"),
    ("BPSC", "YA004BPSC supplier banks: two bank account formats (one French, one Austrian supplier)"),
    ("ITM", "ZSDIITM products: an S-suffix FGML copy of every PHANT that is stocked, bought or sold (agreed with Marc)"),
    ("ITMSUP", "ZSDIITMSUP product-suppliers: 197 failed rows - use the S codes for PHANTs; check CARRIAGE and other "
               "non-stock rows"),
    ("ROU", "ZSDIROU2 routes: 1 error with an unclear message - investigate"),
    ("YITC", "YITC costs: a cost line for every new S product"),
    ("REGEN", "Regenerate every mapping template from fresh extracts, with the data cleansing, before this week's runs"),
]


def clean(text):
    s = str(text or "")
    for pat, rep in NAMES:
        s = re.sub(pat, rep, s)
    return re.sub(r"\s{2,}", " ", s).strip()


def split_ref(summary):
    m = re.match(r"^((?:REP|EST|LO|INT-X3|UAT|CS|MIG|SHT|OPP|PM|REP-X3)-[\w-]*\w)\s+(.*)$", summary or "")
    return (m.group(1), m.group(2)) if m else ("", summary or "")


def group_of(key, parent, ref):
    if key in INCLUDE:
        return INCLUDE[key]
    if parent in SERVER_EPICS:
        return "New server"
    if parent in GROUP_BY_PARENT:
        return GROUP_BY_PARENT[parent]
    for p, g in GROUP_BY_REF:
        if ref.upper().startswith(p):
            return g
    return "Data migration" if parent == "SCRUM-40" or key == "SCRUM-40" else "Programme"


def from_jira(rows):
    out = []
    for r in rows:
        key, parent, summary = r["key"], r.get("parent"), r.get("summary") or ""
        if key in LEFT_OUT:
            continue
        if not (key in X3_PARENTS or key in INCLUDE or parent in X3_PARENTS or parent in SERVER_EPICS or (not parent and X3_REF.match(summary))):
            continue
        fin = key in FINANCE_ONLY
        ref, title = split_ref(FINANCE_ONLY.get(key, summary))
        out.append(dict(id=key, ref=ref, jira=key, parent=parent or "", group=group_of(key, parent, ref),
                        area=SERVER_EPICS.get(parent, ""), title=clean(title), status=r.get("status") or "", priority="", owner="",
                        raised_by="", raised="", answer="", finance_only=fin, sdi_only=key in SDI_ONLY or parent in SERVER_EPICS,
                        kind="Jira item",
                        jira_updated=(r.get("updated") or "")[:10]))
    return out


def from_questions(path):
    from openpyxl import load_workbook
    ws = load_workbook(path, read_only=True, data_only=True).worksheets[0]
    out, seen = [], {}
    for r in ws.iter_rows(min_row=2, values_only=True):
        r = list(r or []) + [None] * 8
        if not r[2]:
            continue
        n = str(r[0]).strip() if r[0] is not None else str(len(out) + 1)
        n = n.split(".")[0]
        seen[n] = seen.get(n, 0) + 1                      # the workbook repeats 46-48: keep each, a / b
        qid = f"CSQ-{int(n):02d}" if n.isdigit() else f"CSQ-{n}"
        if seen[n] > 1:
            qid += "abcdef"[seen[n] - 1]
        ans = str(r[5] or "").strip().lower()
        status = "Answered" if ans == "yes" else "In progress" if ans == "no" else "Open"
        logged = str(r[4] or "").strip()
        out.append(dict(id=qid, ref=f"CS-11 Q{n}" + ("" if seen[n] == 1 else "abcdef"[seen[n] - 1]), jira="SCRUM-364",
                        parent="SCRUM-250", group="Customer Services - questions", area=str(r[1] or "").strip(),
                        title=clean(r[2]), status=status, priority="", owner="", raised_by=str(r[3] or "").strip(),
                        raised=logged, answer=clean(r[7]), finance_only=False, kind="Question", jira_updated=""))
    return out


def add_coverage(items, path):
    """The report guides' check (30 Nov): who uses each report, its Sage X3 home, what SDI's tools cover and the gap -
    on the REP-xx rows, for the Reports view."""
    if not path.exists():
        return 0
    cov = json.loads(path.read_text(encoding="utf-8")).get("reports", {})
    n = 0
    for it in items:
        c = cov.get(it.get("ref", ""))
        if c and it.get("kind") == "Jira item":
            it.update({k: clean(v) for k, v in c.items()})
            n += 1
    return n


def run5():
    return [dict(id=f"R5-{k}", ref=f"MIG-R5 {k}", jira="SCRUM-362", parent="SCRUM-40",
                 group="Data migration - Run 5 fixes", area="Import Run 5 (Ethan, 20 Nov)", title=t, status="To Do",
                 priority="P1", owner="SDI", raised_by="Ethan (Acuity)", raised="20.11.26", answer="",
                 finance_only=False, kind="Fix", jira_updated="") for k, t in RUN5]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jira", required=True, help="the Jira export: a JSON list of {key, summary, status, parent, updated}")
    ap.add_argument("--questions", help="Customer Services' Sage questions workbook (.xlsx)")
    ap.add_argument("--out", default=str(HERE / "tracker_items.json"))
    ap.add_argument("--names", help="PRIVATE customer-name patterns (JSON list of [regex, replacement])")
    a = ap.parse_args()
    if not a.names or not Path(a.names).exists():
        raise SystemExit("STOP: --names <private patterns file> is needed, so no customer name reaches git or Acuity")
    NAMES[:] = [tuple(x) for x in json.loads(Path(a.names).read_text(encoding="utf-8"))]
    items = from_jira(json.loads(Path(a.jira).read_text(encoding="utf-8"))) + run5()
    if a.questions:
        items += from_questions(a.questions)
    covered = add_coverage(items, HERE / "report_coverage.json")
    for it in items:                                     # P1 where the go-live depends on it
        if it["id"] in {"SCRUM-362", "SCRUM-369", "SCRUM-169", "SCRUM-170", "SCRUM-168"} and not it["priority"]:
            it["priority"] = "P1"
    doc = {"built": dt.datetime.now().isoformat(timespec="seconds"), "jira_url": JIRA_URL,
           "sources": ["Jira SCRUM (Sage X3 scope)", "Customer Services' Sage questions" if a.questions else None,
                       "Import Run 5 (Ethan, 20 Nov)"], "items": items}
    doc["sources"] = [s for s in doc["sources"] if s]
    Path(a.out).write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    by = {}
    for it in items:
        by[it["group"]] = by.get(it["group"], 0) + 1
    print(f"{len(items)} items -> {a.out} ({covered} reports with their coverage)")
    for g, n in sorted(by.items()):
        print(f"   {n:4}  {g}")


if __name__ == "__main__":
    main()
