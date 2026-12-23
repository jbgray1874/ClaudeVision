"""The go-live account files: Claire's two-year cut-off, and Finance's corrections to single accounts. Written 9 Dec 2026.

Claire (Finance, 8 Oct / 6 Dec): skip customers and suppliers whose last transaction is over two years old - "Is the 2 year
transaction limit still on your radar?". James, 9 Dec: "yes, do the two-year cut-off and BAL500 now".

An account stays in the go-live files when ANY of these holds (from extract_accounts.sql's ACTC / ACTS grids):
  * it has an open ledger item, or an open sales / purchase order line;
  * its last ledger entry, last order or (suppliers) last invoice date is within 24 months of the extract's as-at time.
Everything else is left out of YA004BPC / YA004BPCDL (customers) and YA004BPS / YA004BPSC (suppliers), and listed with
its last activity on "Accounts_two_year_cutoff.xlsx" - nothing disappears without a line on that list. An account in
the files with no ACTC / ACTS row (not in the cross-reference) is KEPT and listed, never dropped on a guess.

Finance's answers on single accounts (finance_answers.py, 23 Dec) are put on the rows kept: tax rules, countries,
accounting codes, VAT and company numbers. Numbers come from <run>/ref/*VAT_SIRET*.xlsx (Finance's sheet) and
<run>/ref/Finance_account_numbers.csv (private: kind,code,field,value). A made-up number from the November trial load is
never written: it's blanked, and the account is named at the end for Finance.

    python accounts_two_year_cutoff.py <run folder> --bpc YA004BPC.txt --bpcdl YA004BPCDL.txt --bps YA004BPS.txt
           [--bpsc YA004BPSC.txt] --out <folder> [--months 24]

The load files are ; separated, cp850, as the other load files. Read-only on everything but --out.
"""
import argparse
import datetime as dt
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rebuild"))
from common import read_grids  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
import apply_supplier_ids as asi  # noqa: E402
import finance_answers as fa  # noqa: E402

ENC = "cp850"
CODE_COL = {"bpc": 1, "bpcdl": 0, "bps": 1, "bpsc": 0}           # the account code's column in each load file
KIND = {"bpc": "C", "bpcdl": "C", "bps": "S", "bpsc": "S"}
# Accounts Finance wants in Sage X3 although nothing is open on them (Claire, 10 Dec - SCRUM-394 / SCRUM-395; added to
# the cross-reference by sql/add_accounts_2026-12-10.sql): kept by name, and listed as kept on the workbook
FINANCE_KEEP = {
    ("C", "MAR103"): "non-assigned account (Access MAR54): 'We need all 3 accounts in Sage' (Claire, 10 Dec)",
    ("C", "MAR104"): "assigned account (Access MAR003): 'We need all 3 accounts in Sage' (Claire, 10 Dec)",
    ("C", "DEL102"): "non-assigned account (Access TDG01): 'we need both in Sage' (Claire, 10 Dec)",
    ("C", "EAR100"): "Early settlement discount (Access ESD01): wanted in Sage (Claire, 10 Dec)",
    ("C", "HMR100"): "HMRC fuel scale charge (Access FSC01): wanted in Sage (Claire, 10 Dec)",
}


def read_load(path):
    return [l.split(";") for l in Path(path).read_bytes().decode(ENC).split("\r\n") if l]


def write_load(path, rows):
    Path(path).write_bytes("\r\n".join(";".join(r) for r in rows).encode(ENC, errors="replace") + b"\r\n")


def day(v):
    v = (v or "").strip()
    try:
        return dt.date.fromisoformat(v[:10]) if v and v != "NULL" else None
    except ValueError:
        return None


def activity(run):
    grids, _ = read_grids(Path(run) / "extract" / "extract_accounts.txt")
    if "ACTC" not in grids or "ACTS" not in grids:
        raise SystemExit("extract_accounts.txt has no ACTC / ACTS grid - run the 9 Dec extract_accounts.sql")
    as_at = next((day(r[1]) for r in grids.get("CHECK", []) if r and r[0].strip() == "as at"), None)
    if not as_at:
        raise SystemExit("extract_accounts.txt has no 'as at' line in its CHECK grid")
    xref = {("C", r[1].strip()): r[0].strip() for r in grids.get("XREFC", []) if len(r) > 1}
    xref.update({("S", r[1].strip()): r[0].strip() for r in grids.get("XREFS", []) if len(r) > 1})
    act = {}
    for kind, grid in (("C", "ACTC"), ("S", "ACTS")):
        for r in grids[grid]:
            r = (r + [""] * 6)[:6]
            sage = xref.get((kind, r[0].strip()))
            if not sage:
                continue
            last = max([d for d in (day(r[1]), day(r[2]), day(r[5])) if d], default=None)
            open_ = int(float(r[3] or 0)) + int(float(r[4] or 0))
            a = act.setdefault((kind, sage), {"access": [], "last": None, "open": 0})
            a["access"].append(r[0].strip())
            a["last"] = max([d for d in (a["last"], last) if d], default=None)
            a["open"] += open_
    return as_at, act


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run")
    for k in CODE_COL:
        ap.add_argument(f"--{k}")
    ap.add_argument("--out", required=True)
    ap.add_argument("--months", type=int, default=24)
    a = ap.parse_args()
    as_at, act = activity(a.run)
    cutoff = dt.date(as_at.year - a.months // 12, as_at.month, min(as_at.day, 28)) if a.months % 12 == 0 else \
        as_at - dt.timedelta(days=round(a.months * 30.44))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    def keep(kind, code):
        if (kind, code) in FINANCE_KEEP:
            return True, "kept by Finance: " + FINANCE_KEEP[(kind, code)]
        x = act.get((kind, code))
        if x is None:
            return True, "not in the cross-reference - kept, check"
        if x["open"]:
            return True, ""
        if x["last"] and x["last"] >= cutoff:
            return True, ""
        return False, f"nothing open; last activity {x['last'] or 'none'}"

    left, odd, changed, counts, missing = {}, {}, [], {}, []
    ref = Path(a.run) / "ref"
    sheets = sorted(ref.glob("*VAT_SIRET*.xlsx"))
    given = asi.finance_sheet(sheets[0]) if sheets else {}
    numbers = fa.numbers_file(ref / "Finance_account_numbers.csv")
    for k in CODE_COL:
        path = getattr(a, k)
        if not path:
            continue
        rows, kept = read_load(path), []
        for r in rows:
            code = r[CODE_COL[k]].strip()
            ok, why = keep(KIND[k], code)
            if not ok:
                left[(KIND[k], code)] = why
                continue
            if why:
                odd[(KIND[k], code)] = why
            kept.append(r)
        if k in ("bpc", "bps"):
            seen = set()
            for _, code, field, was, now, why in fa.apply(**{k: kept}, given=given, numbers=numbers):
                if (code, field) not in seen:                 # a customer's rows repeat: listed once
                    seen.add((code, field))
                    changed.append([k.upper(), code, field, was, now, why])
            missing += [f"{c} (customer): {w}" for (kd, c), w in fa.WANTED.items()
                        if k == "bpc" and c not in {r[1].strip() for r in kept}]
            missing += [f"{r[1]} (supplier): no VAT or company number, which Sage X3 needs in {r[3]}" for r in kept
                        if k == "bps" and r[3].strip() in ("FR", "ES") and not (r[5].strip() and r[6].strip())]
        write_load(out / Path(path).name, kept)
        counts[k] = (len(rows), len(kept))

    wb = Workbook()
    ws = wb.active
    ws.title = "Left out"
    ws.append(["Customer / supplier", "Sage code", "Access code(s)", "Last activity", "Why"])
    for (kind, code), why in sorted(left.items()):
        x = act.get((kind, code), {})
        ws.append(["Customer" if kind == "C" else "Supplier", code, ", ".join(x.get("access", [])),
                   str(x.get("last") or ""), why])
    ws2 = wb.create_sheet("Kept - check")
    ws2.append(["Customer / supplier", "Sage code", "Why"])
    for (kind, code), why in sorted(odd.items()):
        ws2.append(["Customer" if kind == "C" else "Supplier", code, why])
    ws3 = wb.create_sheet("Corrections")
    ws3.append(["File", "Sage code", "Column", "Was", "Now", "Why"])
    for r in changed:
        ws3.append(r)
    nt = wb.create_sheet("Notes", 0)
    for line in [["Go-live account files: the two-year cut-off (Claire)"], [],
                 ["As at", f"{as_at:%d %b %Y} (the accounts extract)"],
                 ["Rule", f"kept if anything is open, or the last ledger entry / order / invoice is on or after "
                          f"{cutoff:%d %b %Y} ({a.months} months)"],
                 ["Files"] + [f"{k.upper()}: {n} rows in, {m} kept" for k, (n, m) in counts.items()],
                 ["Left out", f"{sum(1 for k in left if k[0] == 'C')} customers, {sum(1 for k in left if k[0] == 'S')} suppliers"],
                 ["Corrections", f"{len(changed)} (Finance's, by account)"]]:
            nt.append(line)
    for m in missing:
        ws2.append(["Still needed", m.split(" ")[0], m])
    for s in (ws, ws2, ws3):
        for c in s[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="44546A")
        s.freeze_panes = "A2"
    nt["A1"].font = Font(bold=True, size=13)
    wb.save(out / "Accounts_two_year_cutoff.xlsx")
    print(f"as at {as_at}, cut-off {cutoff}: " + "; ".join(f"{k} {n}->{m}" for k, (n, m) in counts.items())
          + f"; left out {len(left)}; corrections {len(changed)}")
    for m in missing:
        print("STILL NEEDED:", m)


if __name__ == "__main__":
    main()
