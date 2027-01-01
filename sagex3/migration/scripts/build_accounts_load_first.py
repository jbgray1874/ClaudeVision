"""Customer and supplier records to load first: every account the run's files name that the target X3 doesn't hold.

8 Dec (runbook 1e / 1f): the accounts coded on 18 Nov and 7 Dec are in the cross-reference, so their orders and items
now come through - but the target X3 doesn't hold them yet, so those rows would fail. This builds their records from
the run's own extract_accounts.txt (migration.vw_BPC, dbo.SL_ADDRESSES, migration.vw_BPS for every account in the
cross-reference), with the 18 Nov rules (build_new_customers.py / build_new_suppliers.py: Ethan's character rule, tax
rule from the Access VAT code, valid VAT numbers only, UK postcodes tidied), so they load before the transactions.

    python build_accounts_load_first.py <run folder> [--also CODE,CODE]

--also (1 Jan 2027): accounts in our cross-reference that the target X3 doesn't hold and no open order or item names yet.
They still need to be there for new orders after go-live.

Reads <run>/out/*.txt (the accounts the files name), <run>/ref/x3/customers.csv and suppliers.csv (what the target
holds) and <run>/extract/extract_accounts.txt. Writes into <run>/out, each with its spreadsheet and its load file
written from it (rule 1c), and a Notes sheet stating the extract it came from (rule 1):
    YA004BPC_customers_load_first      YA004BPCDL_delivery_addresses_load_first      YA004BPS_suppliers_load_first
Anything for Finance (tax rule, VAT number, address) is on each workbook's 'Check' sheet. Names never go into git.
"""
import re
import csv
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "rebuild"))

from openpyxl import Workbook                                       # noqa: E402
from openpyxl.styles import Font, PatternFill                       # noqa: E402

from common import extract_line, read_grids, write_load            # noqa: E402
import build_bp_sheets as bp                                        # noqa: E402
import build_new_customers as bnc                                   # noqa: E402
import build_new_suppliers as bns                                   # noqa: E402
import acccod                                                       # noqa: E402
import apply_supplier_ids as asi                                    # noqa: E402
import finance_answers as fa                                        # noqa: E402

ENC = "cp850"
HF, FILL = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="44546A")


def load_rows(path):
    return [l.split(";") for l in Path(path).read_bytes().decode(ENC).split("\r\n") if l]


def named_accounts(out):
    """Customer and supplier codes the run's load files name (the columns the rules check reads)."""
    cus, sup = set(), set()
    for f in Path(out).glob("*.txt"):
        u = f.name.upper()
        if "LOAD_FIRST" in u:
            continue
        rows = load_rows(f)
        if u.startswith("YA004SOHPJ"):
            cus |= {r[3] for r in rows if len(r) > 3}
        elif u.startswith("YA004BICY"):
            cus |= {r[2] for r in rows if len(r) > 2}
        elif u.startswith("YA004POH"):
            sup |= {r[3] for r in rows if len(r) > 3}
        elif u.startswith("YA004BISY"):
            sup |= {r[2] for r in rows if len(r) > 2}
        elif u.startswith("ZSDIITMSUP"):
            sup |= {r[1] for r in rows if len(r) > 1}
    return {c for c in cus if c}, {s for s in sup if s}


def target(run, kind):
    with open(Path(run) / "ref" / "x3" / f"{kind}.csv", newline="", encoding="utf-8-sig") as fh:
        return {r["_id"].strip() for r in csv.DictReader(fh)}


def sheet(path, title, layout, rows, notes, check_head, check):
    wb = Workbook()
    n = wb.active
    n.title = "Notes"
    for r in notes:
        n.append(r)
    n["A1"].font = Font(bold=True, size=13)
    n.column_dimensions["A"].width = 26
    n.column_dimensions["B"].width = 110
    d = wb.create_sheet("Data with Headings")
    d.append([c for c, _, _ in layout])
    d.append([h for _, h, _ in layout])
    for c in d[2]:
        c.font = Font(bold=True)
    for r in rows:
        d.append(list(r))
    d.freeze_panes = "A3"
    if check:
        k = wb.create_sheet("Check")
        k.append(check_head)
        for c in k[1]:
            c.font, c.fill = HF, FILL
        for r in check:
            k.append(list(r))
    wb.save(path)
    txt, n_rows, _ = write_load(path, "Data with Headings", 3)
    assert n_rows == len(rows), (path.name, n_rows, len(rows))
    return txt


def build(run, also=()):
    run = Path(run)
    out = run / "out"
    g, _ = read_grids(run / "extract" / "extract_accounts.txt")
    src = extract_line(run / "extract" / "extract_accounts.txt")
    want_c, want_s = named_accounts(out)
    coded = [{r[0].strip() for r in g.get(x, [])} for x in ("XREFC", "XREFS")]
    unknown = [a for a in also if a not in coded[0] | coded[1]]
    if unknown:
        raise SystemExit(f"--also: not in the cross-reference: {', '.join(unknown)}")
    want_c |= {a for a in also if a in coded[0]}
    want_s |= {a for a in also if a in coded[1]}
    need_c = sorted(want_c - target(run, "customers"))
    need_s = sorted(want_s - target(run, "suppliers"))
    xc, xs = defaultdict(list), defaultdict(list)
    for r in g.get("XREFC", []):
        xc[r[0].strip()].append(r[1].strip())
    for r in g.get("XREFS", []):
        xs[r[0].strip()].append(r[1].strip())
    report = {"missing": []}

    # ---- customers: the 18 Nov builder, fed from this extract (vw_BPC 22 columns, SL_ADDRESSES 110)
    acc_c = {}
    for s in need_c:
        if not xc.get(s):
            report["missing"].append(["customer", s, "not in the cross-reference - its Access details aren't in the extract"])
            continue
        acc_c[sorted(xc[s])[0]] = s                      # two Access codes on one Sage code: the first one's details
    bpc_rows, bpcdl, c_report, c_held = [], [], [], []
    if acc_c:
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            det = [r for r in g["BPC"] if r[1].strip() in acc_c] + [r for r in g["ADR"] if r[0].strip() in acc_c]
            (t / "details.txt").write_text("\r\n".join("\t".join(r) for r in det) + "\r\n", encoding="utf-8")
            plan = Workbook()
            ws = plan.active
            ws.title = "Customers to add"
            ws.append(["Access", "Name", "", "", "", "Action", "New code"])
            for a, s in acc_c.items():
                ws.append([a, "", "", "", "", "Add", s])
            plan.save(t / "plan.xlsx")
            (t / "v8").mkdir()
            for f in ("YA004BPC_load6_customers.txt", "YA004BPCDL_load2_delivery_addresses.txt"):
                (t / "v8" / f).write_bytes(b"")
            bnc.V8 = str(t / "v8")
            _, bpc_rows, bpcdl, c_report, c_held = bnc.main(str(t / "details.txt"), str(t / "plan.xlsx"), str(t / "o"))

    # ---- suppliers: the 18 Nov record (33 columns) from vw_BPS (20 columns), on the cross-reference's code
    bps_by_acc = {r[1].strip(): r for r in g.get("BPS", [])}
    bps_rows, s_report = [], []
    for s in need_s:
        acc = sorted(xs.get(s, []))
        v = next((bps_by_acc[a] for a in acc if a in bps_by_acc), None)
        if v is None:
            report["missing"].append(["supplier", s, "not in the cross-reference / vw_BPS - its Access details aren't "
                                                     "in the extract"])
            continue
        bps_rows.append(bns.row([acc[0], v[2]], v, s, s_report))
    assert all(len(r) == 34 for r in bpc_rows) and all(len(r) == 33 for r in bps_rows)

    # ---- suppliers' VAT number and company number (SIRET / CIF) from Finance's sheet (Claire, 10 Dec), each checked
    sheet_ids = sorted(Path(run, "ref").glob("*VAT_SIRET*.xlsx"))
    ids_note = "no Finance VAT / SIRET sheet in ref/ - Access's numbers only"
    if bps_rows and sheet_ids:
        fx, still = asi.apply_rows(bps_rows, asi.finance_sheet(sheet_ids[0]))
        for sup, field, was, now in fx:
            s_report.append([sup, f"{field} from Finance", was, now, sheet_ids[0].name])
        for sup, cry, problem in still:
            s_report.append([sup, "VAT / company no.", "", "", f"{cry}: {problem}"])
        ids_note = f"From Finance's sheet ({sheet_ids[0].name}): {len(fx)} numbers set, each checked; {len(still)} still open (on 'Check')"

    # ---- accounting code (column Q) from Finance's list by Access code (10 Dec, SCRUM-395) - not the STD default
    tl = acccod.find_list(run)
    acc_note = ("NOT SET - Finance's customer list isn't in ref/ (Customer_List_master.xlsx): every customer is STD, "
                "which the rules check fails")
    if bpc_rows and tl:
        ch, prov = acccod.apply_rows(bpc_rows, [(r[0], r[1]) for r in g.get("XREFC", [])], acccod.finance_list(tl))
        for code, val, why in prov:
            c_report.append([code, "", "Accounting code (ACCCOD)", "", val, why])
        acc_note = (f"From Finance's list ({tl.name}, column T, by Access account): {ch} rows set; "
                    f"{len(prov)} provisional (on 'Check')")

    # ---- Finance's answers on accounts Sage X3 refused (Claire, 11 Dec; Ethan's Run 7 log, CRC100) - every customer row:
    #  * an EU accounting code (Finance's list) is a zero-rated EU supply, so the account is ROW / ROWC like every other
    #    overseas customer, never DOM / DOM from a UK VAT code left in Access ("invoiced against their Swedish VAT
    #    registration"; X3 has no EU tax rule, its overseas customers are ROW / ROWC)
    #  * a company registration number that is the account's VAT number is no company number: Access keeps the VAT
    #    number in both fields, and Sage X3 refuses it where the country checks the format (Sweden). It is blanked; the
    #    VAT number stays in its own field
    fin_note = "no change needed"
    if bpc_rows:
        fixed = []
        for r in bpc_rows:
            if r[16].strip().upper() == "EU" and r[14].strip().upper() == "DOM":
                c_report.append([r[1], r[17], "Tax rule", f"{r[0]} / {r[14]}", "ROW / ROWC",
                                 "Finance's accounting code is EU: zero-rated EU supply (Claire, 11 Dec)"])
                r[0], r[14] = "ROW", "ROWC"
                fixed.append(r[1])
            crn, eec = re.sub(r"\s", "", r[10]).upper(), re.sub(r"\s", "", r[12]).upper()
            if crn and crn == eec and r[24].strip().upper() not in ("GB", "XI"):
                c_report.append([r[1], r[17], "Co. Reg. No. (CRN)", r[10], "",
                                 "it held the VAT number, which stays in the VAT field (Ethan's Run 7 log)"])
                r[10] = ""
                fixed.append(r[1])
        if fixed:
            fin_note = f"{len(set(fixed))} accounts set from Finance's answers (on 'Check')"
    # 23 Dec: every answer Finance has given on a single account, from one place (finance_answers.py)
    got = fa.apply(bpc_rows, bps_rows, asi.finance_sheet(sheet_ids[0]) if sheet_ids else {},
                   fa.numbers_file(Path(run, "ref", "Finance_account_numbers.csv")))
    for kind, code, field, was, now, why in {(g[1], g[2]): g for g in got}.values():
        if kind == "customer":
            c_report.append([code, "", field, was, now, why])
        else:
            s_report.append([code, field, was, now, why])
    if got:
        fin_note = ("" if fin_note == "no change needed" else fin_note + "; ") + f"{len({g[1] for g in got})} accounts from finance_answers.py"

    notes = lambda title, what: [[title], [], src,
                                 ["What", what],
                                 ["Why", "The target X3 doesn't hold these accounts yet; the set's orders and open items "
                                         "name them, so they load FIRST (runbook 1f: nothing held back)"],
                                 ["Rules", "As the 18 Nov new accounts (build_new_customers.py / build_new_suppliers.py): "
                                           "Ethan's character rule, tax rule from the Access VAT code, a VAT number only "
                                           "when valid, UK postcodes tidied. Anything to confirm is on 'Check'"],
                                 ["Accounting code", acc_note],
                                 ["Supplier VAT / company no.", ids_note],
                                 ["Finance's account answers", fin_note]]
    made = []
    if bpc_rows:
        made.append(sheet(out / "YA004BPC_customers_load_first.xlsx", "Customers", bp.CUSTOMER, bpc_rows,
                          notes("YA004BPC - customers to load first",
                                f"{len({r[1] for r in bpc_rows})} customers, {len(bpc_rows)} address rows"),
                          ["Code", "Address", "What", "Access had", "Now / suggested", "Note"], c_report))
        made.append(sheet(out / "YA004BPCDL_delivery_addresses_load_first.xlsx", "Delivery addresses",
                          [("BPCNUM", "Customer", ""), ("BPAADD", "Address", ""), ("BPADES", "Description", "")],
                          bpcdl, notes("YA004BPCDL - their delivery addresses", f"{len(bpcdl)} addresses"), [], []))
    if bps_rows:
        made.append(sheet(out / "YA004BPS_suppliers_load_first.xlsx", "Suppliers", bp.SUPPLIER, bps_rows,
                          notes("YA004BPS - suppliers to load first", f"{len(bps_rows)} suppliers"),
                          ["Code", "What", "Access had", "Now / suggested", "Note"], s_report))
    return dict(customers=len({r[1] for r in bpc_rows}), customer_addresses=len(bpc_rows), suppliers=len(bps_rows),
                held=c_held, missing=report["missing"], checks=Counter(x[2] for x in c_report) + Counter(x[1] for x in s_report),
                files=[p.name for p in made])


if __name__ == "__main__":
    extra = sys.argv[sys.argv.index("--also") + 1].split(",") if "--also" in sys.argv else []
    print(build(sys.argv[1], [x.strip() for x in extra if x.strip()]))
