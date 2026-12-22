"""YA00408BOM - bills of materials, from the run's extract (the BOM grid of extract_products.sql).

The BOM grid is every parent - component line in ASC_BOM_TBL, nothing filtered in SQL. The rules
(runbook 3 and 6.2, as the 27 Oct file):
  * 7 Dec (James: "WE DONT HOLD ANYTHING BACK ... WE GET THEM IMPORTED AND HIGHLIGHT THE ISSUES"; runbook 1f):
    every line of a migrated parent goes in. A line with an issue - a BOM on a bought-in parent (RAWML / FGSL;
    X3 builds manufactured products), no quantity in Access (loads at 0), an exact repeat of another line, a
    component not in the product file - is listed on "Issues to fix" with its row, and highlighted.
  * BOM code 10, use status 2, base quantity 1, management unit 1, component type 1 (the file
    loaded in Run 2). Valid from / to are Access's dates, blank where Access has none.
  * sequence 10, 20, 30 ... per parent, in Access's own line order (BOM_UNIQUE).
  * a BOM whose parent isn't migrated is listed on 'Not migrated' with the reason, so nothing is
    dropped silently.
Codes go through the same code map as the product file (common.product_codes).
"""
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import Workbook

from common import extract_line, product_code, add_sheet, ensure_dir, issues_sheet, notes, read_grids, write_load

HEAD = ["ITMREF", "BOMALT", "USESTA", "BOHSTRDAT", "BOHENDDAT", "BASQTY", "QTYCOD", "BOMSEQ", "CPNITMREF",
        "CPNTYP", "LIKQTY"]
TITLES = ["Parent Product", "BOM Code", "Use Status", "Valid from", "Valid to", "Base Quantity", "Management Unit",
          "Sequence", "Component", "Component Type", "Link Quantity"]
MADE = {"FGML", "PHANT"}


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def qty(v):
    f = num(v)
    return int(f) if f.is_integer() else round(f, 6)


def date(v):
    v = (v or "").strip()
    return int(v) if v.isdigit() and len(v) == 8 else None


def build(run_dir, rows, code, customer_owned=None, s_copies=None):
    """rows: {x3 code: ZSDIITM row} from products.build (column 0 = category); code: {Access code: x3}.
    customer_owned: {x3 code: Access Type} from products.build - 17 Dec (SCRUM-427, Simon / Marc) their BOMs don't
    migrate; each is listed on 'Not migrated' with the reason. A customer-owned COMPONENT of another BOM stays.
    s_copies: {PHANT code: its S copy} - 22 Dec: the S copy is a made product (FGML) that works orders sit on, so it
    takes a copy of its PHANT's BOM (the 7 Dec set did this in top_up.py; the go-live build had dropped it)."""
    customer_owned = customer_owned or {}
    run_dir = Path(run_dir)
    grids, _ = read_grids(run_dir / "extract" / "extract_products.txt")
    if "BOM" not in grids:
        raise SystemExit("extract_products.txt has no BOM grid - was the whole of extract_products.sql saved?")
    cat = {x: r[0] for x, r in rows.items()}
    lines = defaultdict(list)                                   # x3 parent -> [(line_id, component, raw row)]
    for r in grids["BOM"]:
        p, c = r[0].strip(), r[1].strip()
        # a component Access doesn't hold as a product keeps a code X3 can read (4.1), so its line loads and is flagged (1f)
        lines[code.get(p, p)].append((int(num(r[5])) if len(r) > 5 else 0, code.get(c) or product_code(c), r, p, c))

    copied = 0
    for x, s in (s_copies or {}).items():
        if s in rows and lines.get(x) and not lines.get(s):
            lines[s] = list(lines[x])
            copied += 1

    data, held, not_mig, missing, issues = [], [], [], [], []
    why = Counter()
    for parent in sorted(lines):
        ls = sorted(lines[parent], key=lambda t: t[0])
        if parent not in rows:
            not_mig.append([parent, ", ".join(sorted({t[3] for t in ls})), len(ls),
                            "parent is not in the product file (not live - see the product file's 'Not migrated')"])
            why["parent not migrated"] += len(ls)
            continue
        if parent in customer_owned:
            not_mig.append([parent, ", ".join(sorted({t[3] for t in ls})), len(ls),
                            f"customer-owned (Access Type {customer_owned[parent]}): migrates as FGSL with no BOM "
                            "(Simon / Marc, 17 Dec, SCRUM-427)"])
            why["customer-owned"] += len(ls)
            continue
        seen, seq = set(), 0
        for line_id, comp, r, p_raw, c_raw in ls:
            row = [parent, 10, 2, date(r[3]), date(r[4]), 1, 1, None, comp, 1, qty(r[2])]
            reason = None
            if cat[parent] not in MADE:
                reason = f"BOM on a bought-in product ({cat[parent]}) - X3 builds manufactured products only"
            elif num(r[2]) <= 0:
                reason = "no quantity in Access"
            elif comp not in rows:
                reason = "component is not in the product file"
                missing.append([parent, comp])
            elif (comp, row[10], row[3], row[4]) in seen:
                reason = "exact repeat of another line on this BOM"
            if reason:                                   # in the load, listed and highlighted (1f)
                why[reason.split(" (")[0]] += 1
                issues.append((len(data), reason + {"no quantity in Access": " - loaded at 0; Engineering to set it",
                               "component is not in the product file": " - load the component first or this line fails",
                               "exact repeat of another line on this BOM": " - loaded, so X3 shows both; Engineering "
                               "to remove one if it isn't needed twice"}.get(reason, " - Marc to make the parent FGML, "
                               "or X3's import log will say"), line_id))
            seen.add((comp, row[10], row[3], row[4]))
            seq += 10
            row[7] = seq
            data.append(row)

    keys = Counter((r[0], r[1], r[7]) for r in data)
    assert max(keys.values(), default=1) == 1, "parent / BOM code / sequence not unique"
    assert all(r[0] in rows for r in data)

    out = ensure_dir(run_dir / "out") / "YA00408BOM_boms_MAPPED.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data with Headings"
    ws.append(HEAD)
    ws.append(TITLES)
    for r in data:
        ws.append(r)
    ws.freeze_panes = "A3"
    issues_sheet(wb, ws, 3, [(i, why_, data[i] + [line_id]) for i, why_, line_id in issues],
                 TITLES + ["Access line (BOM_UNIQUE)"])
    add_sheet(wb, "Missing components", ["Parent (loads)", "Component not in the product file"], missing, [22, 30])
    add_sheet(wb, "Not migrated", ["Parent", "Access code(s)", "Lines", "Why"], not_mig, [22, 22, 8, 70])
    parents = len({r[0] for r in data})
    notes(wb, [["YA00408BOM - bills of materials"], [], extract_line(Path(run_dir) / "extract" / "extract_products.txt"),
               ["Source", "ASC_BOM_TBL, every line (BOM grid of extract_products.sql), this run's extract"],
               ["Rows", f"{len(data):,} lines on {parents:,} BOMs"],
               ["Rules", "Parent in the product file and made (FGML / PHANT); a quantity; component in the product "
                         "file; exact repeats out. BOM code 10, use status 2, sequence 10, 20 ... in Access's line order"],
               ["S copies", f"{copied:,} made (FGML) copies of a sub-assembly take a copy of its BOM"],
               ["Held back", "none - every line of a migrated parent is in the load (runbook 1f)"],
               ["With an issue", f"{len(issues):,}, in the load and highlighted ('Issues to fix'): "
                + ", ".join(f"{k} {v:,}" for k, v in why.items() if k != 'parent not migrated')],
               ["Not migrated", f"{len(not_mig):,} BOMs: {why['parent not migrated']:,} lines whose parent is not live, "
                                f"{why['customer-owned']:,} lines on customer-owned parents (SCRUM-427: no BOM)"]],
          index=0)
    wb.save(out)
    txt, n, lost = write_load(out, "Data with Headings", 3)
    assert n == len(data), (n, len(data))
    return out, dict(lines=len(data), boms=parents, s_copies_given_their_phants_bom=copied, held=len(held), issues=len(issues),
                     held_why={k: v for k, v in why.items() if k not in ("parent not migrated", "customer-owned")},
                     customer_owned_left_out=f"{sum(1 for r in not_mig if r[3].startswith('customer-owned')):,} BOMs "
                                             f"({why['customer-owned']:,} lines)",
                     missing_components=len(missing), not_migrated_boms=len(not_mig),
                     load_file=f"{txt.name} ({n:,} lines)")
