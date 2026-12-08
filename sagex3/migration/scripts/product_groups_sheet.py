"""Product groups from Access, for Sage X3's product statistical groups (8 Dec).

SDI asked: "We want to be able to group products together for certain customers ... standard lines (repeat products)
or specific products that serve a purpose (e.g. ticketing) ... reports which will show us stock levels, usage, WO and
POs in progress for those lines. Currently in Access SC, we group products together by using a common Description
field ... e.g. description line 2". Marc: "You have up to 5 statistical group fields on products ... free for you to
populate."

This reads one regenerate run (the product file it built, its open sales orders and stock, and the Access products
extract) and writes a workbook for SDI to decide the groups from what Access already holds:
  * Description 2 values - every distinct description 2 on the migrated products (case and spacing merged), how many
    products, with stock, on open orders, which customer accounts, what it looks like (a range, a purpose, a price or
    print note), and a proposed statistical group - for SDI to keep / merge / leave out;
  * Products - each migrated product with a description 2 or "ticket" in a description, with the proposed groups;
  * Ticketing - the products whose descriptions mention tickets (a purpose group Access never held as one);
  * The five groups - a proposed use of the five fields.
Read-only: nothing goes to Sage X3 or Access. The workbook holds product data, so it stays out of git (runbook 1e).

James, 8 Dec 12:05: "we are building a SAGEX3 solution. we are not to take anything for any report for SDI Intelligence"
- this is at most a MIGRATION aid, for filling the groups in Sage X3 if SDI wants a head start. No SDI Intelligence
screen reads it, or Access's descriptions: the Product groups report (x3_search.py groups) reads Sage X3 only.

    python product_groups_sheet.py <run folder> <out.xlsx>
    e.g. python product_groups_sheet.py C:\\SDI_X3\\runs\\2026-12-07 C:\\SDI_X3\\product_groups.xlsx
"""
import collections
import re
import sys
from pathlib import Path

from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rebuild"))
from common import add_sheet, extract_line, notes, product_code, read_grids, read_semi  # noqa: E402

# what a description 2 value looks like (first match wins); SDI decides, these are only suggestions
RANGES = {"A LINE", "A LINE RENEWAL", "STANDARD LINE", "HORTI", "LIMESTONE", "CONCEPT 11"}
LOOKS = [
    ("Range (customer standard line)", "1 Range", lambda v: v in RANGES),
    ("Stock policy", "3 Stock policy", lambda v: v == "SLOW"),
    ("Purpose", "2 Purpose", lambda v: re.search(r"INSTALL|SITE SURVEY|TICKET", v)),
    ("Price / unit note - not a group", "", lambda v: re.search(
        r"\bPRICE|\bPER\b|\bEACH\b|GBP|LITRE|\bLTR\b|\bMTR\b|METRE|METER|SET-UP|MOQ|\bPACK\b|\bPER UNIT|\bCOST", v)),
    ("Print note - not a group", "", lambda v: re.search(r"TEXT ON", v)),
    ("Instruction / check - not a group", "", lambda v: re.search(r"^CHECK|AS AGREED|FREE ISSUE|EXCLUDING|DO NOT", v)),
]


def norm(v):
    return re.sub(r"\s+", " ", (v or "").strip()).upper()


def looks(v):
    return next(((what, field) for what, field, test in LOOKS if test(v)), ("", ""))


def main(run, out_xlsx):
    run = Path(run)
    prods = {r[1]: r for r in read_semi(run / "out" / "ZSDIITM_products_MAPPED.txt") if len(r) > 4}
    so = collections.defaultdict(collections.Counter)
    for r in read_semi(run / "out" / "YA004SOHPJ_guide_MAPPED_clean_run.txt"):
        if len(r) > 17 and r[1] == "SON":
            so[r[16]][r[3]] += 1
    stocked = collections.Counter()
    for r in read_semi(run / "out" / "YA004SMR_guide_MAPPED_clean_run.txt"):
        if len(r) > 11 and r[0] == "19":              # ITMREF (8th field), QTYSTU (12th)
            try:
                stocked[r[7]] += float(r[11] or 0)
            except ValueError:
                pass
    grids, _ = read_grids(run / "extract" / "extract_products.txt")
    use = {}
    for u in grids.get("USE", []):
        use.setdefault(product_code(u[0]), u)

    def act(x):
        u = use.get(x)
        f = (lambda i: float(u[i] or 0)) if u else (lambda i: 0.0)
        return dict(stock=round(stocked.get(x, 0) or f(1), 2), so=sum(so.get(x, {}).values()), wo=int(f(5)),
                    po=int(f(4)), last_sale=(u[6].strip() if u else ""))

    # ---- description 2 values -------------------------------------------------------------
    vals = collections.defaultdict(list)
    for x, p in prods.items():
        if norm(p[3]):
            vals[norm(p[3])].append(x)
    vrows = []
    for v, xs in sorted(vals.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        a = [act(x) for x in xs]
        cust = collections.Counter()
        for x in xs:
            cust.update(so.get(x, {}))
        spell = collections.Counter(prods[x][3].strip() for x in xs)
        what, field = looks(v)
        vrows.append([spell.most_common(1)[0][0], len(xs), sum(1 for z in a if z["stock"] > 0),
                      sum(1 for z in a if z["so"]), sum(1 for z in a if z["wo"]), sum(1 for z in a if z["po"]),
                      len(cust), ", ".join(c for c, _ in cust.most_common(4)),
                      " / ".join(s for s, _ in spell.most_common()) if len(spell) > 1 else "",
                      what, field, v if field else "", "", ""])

    # ---- products: a description 2, or tickets mentioned ----------------------------------
    prow, trow = [], []
    for x, p in sorted(prods.items()):
        v = norm(p[3])
        ticket = bool(re.search(r"TICKET", " ".join(p[2:5]), re.I))
        if not v and not ticket:
            continue
        what, field = looks(v) if v else ("", "")
        a = act(x)
        cust = ", ".join(c for c, _ in so.get(x, collections.Counter()).most_common(3))
        row = [x, p[0], p[2], p[3], p[4], what,
               v if field == "1 Range" else "",
               "TICKETING" if ticket else (v if field == "2 Purpose" else ""),
               v if field == "3 Stock policy" else "",
               a["stock"], a["so"], a["wo"], a["po"], a["last_sale"], cust]
        prow.append(row)
        if ticket:
            trow.append([x, p[0], p[2], p[3], p[4], a["stock"], a["so"], a["wo"], a["po"], a["last_sale"], cust,
                         "TICKETING", ""])

    wb = Workbook()
    wb.remove(wb.active)
    notes(wb, [
        ["Product groups from Access - for Sage X3's product statistical groups"],
        ["What this is", "SDI groups products in Access by a shared description (description 2). Sage X3 has five "
                         "product statistical group fields, free to use (Marc). This lists what Access holds, so the "
                         "groups start from it instead of from scratch. Nothing here has gone to Sage X3."],
        extract_line(run / "extract" / "extract_products.txt"),
        ["Products", f"{len(prods):,} migrated products (the regenerate run's product file); {len(vals):,} distinct "
                     f"description 2 values on {sum(len(v) for v in vals.values()):,} of them. Description 2 already "
                     "goes into Sage X3's description 2 as it is, so nothing is lost meanwhile."],
        ["Mixed use", "Description 2 holds real groups (A Line, STANDARD LINE, HORTI ...) next to price notes "
                      "('Price each', 'GBP per litre'), print notes ('Black Text on White', in several spellings) and "
                      "checks. 'Looks like' sorts them; it's a suggestion - SDI decides."],
        ["To do (SDI)", "On 'Description 2 values': Keep / merge into / leave out, and the group name if different. "
                        "On 'Ticketing': keep or not. Then the agreed groups become Sage X3's statistical group values "
                        "and each product's groups are loaded (the product file or a small update - Acuity)."],
        ["Activity", "Stock = quantity in the stock file; open SO lines from the sales order file; open works orders "
                     "and open PO lines from Access (the products extract); last sale from Access."],
        ["Customer accounts", "Accounts on the product's open sales orders only (Access's sales history isn't in this "
                              "run) - so a group with no open orders shows none."],
    ])
    add_sheet(wb, "Description 2 values",
              ["Description 2 (as in Sage X3)", "Products", "With stock", "On open SO", "On open WO", "On open PO",
               "Customer accounts (open orders)", "Accounts", "Spellings merged", "Looks like", "Proposed field",
               "Proposed group", "Keep / merge into / leave out (SDI)", "Notes (SDI)"],
              vrows, [32, 9, 9, 9, 9, 9, 10, 30, 40, 30, 14, 22, 26, 30])
    add_sheet(wb, "Products",
              ["Product", "Category", "Description 1", "Description 2", "Description 3", "Description 2 looks like",
               "Proposed 1 Range", "Proposed 2 Purpose", "Proposed 3 Stock policy", "Stock qty", "Open SO lines",
               "Open works orders", "Open PO lines", "Last sale (Access)", "Customer accounts (open orders)"],
              prow, [22, 8, 30, 30, 30, 28, 18, 16, 14, 10, 9, 9, 9, 11, 26])
    add_sheet(wb, "Ticketing",
              ["Product", "Category", "Description 1", "Description 2", "Description 3", "Stock qty", "Open SO lines",
               "Open works orders", "Open PO lines", "Last sale (Access)", "Customer accounts (open orders)",
               "Proposed 2 Purpose", "Keep? (SDI)"],
              trow, [22, 8, 30, 30, 30, 10, 9, 9, 9, 11, 26, 16, 12])
    add_sheet(wb, "The five groups",
              ["Field", "Proposed use", "Examples", "Why"],
              [["1", "Range - a customer's standard / repeat lines", "A LINE, A LINE RENEWAL, STANDARD LINE, HORTI, "
                "LIMESTONE, CONCEPT 11", "The grouping SDI reports on today (description 2). One range per product."],
               ["2", "Purpose", "TICKETING, INSTALLATION", "Products that serve a purpose, across ranges - so a "
                "ticket in a range can be in both."],
               ["3", "Stock policy", "REPEAT, MAKE TO ORDER, SLOW", "'*SLOW*' is in description 2 today."],
               ["4", "Revenue source", "DESIGN", "Regional Revenue's tag (the board screen keeps it until Sage X3 "
                "has a field for it)."],
               ["5", "Spare", "", "Kept free."]],
              [8, 40, 50, 70])
    Path(out_xlsx).parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_xlsx)
    print(f"{out_xlsx}: {len(vrows):,} description 2 values, {len(prow):,} products, {len(trow):,} ticketing")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
