"""Finance's customer and supplier master lists, filled in from Access and Sage X3 (Claire, 30 Dec 2026 / 1 Jan 2027).

Claire, 30 Dec: "with the changes would you be able to repopulate the attached so I have the information to hand in one
place?" Her new lists have every Access account and blank columns for the Sage X3 side. This fills the blanks; nothing she
typed is changed, and the rows stay in her order.

    python finance_lists.py --accounts extract_accounts.txt --bpc YA004BPC.txt --bps YA004BPS.txt
        --new-bpc YA004BPC_customers_load_first.txt --new-bps YA004BPS_suppliers_load_first.txt
        --customers <her new list> --suppliers <her new list> --last-customers <her list of 28 Dec> --last-suppliers <same>
        [--extras finance_list_extras.txt] --out <private folder>

Where each value comes from:
  * Sage code ................ the cross-reference (extract_accounts.txt, XREFC / XREFS)
  * VAT, terms, emails (Sage)  what was loaded into Sage X3 (--bpc / --bps), or the new accounts file; the VAT rule is the one
                               Claire asked for on 28 Dec where she changed it (finance_answers.py)
  * her own answers .......... short titles, French VAT, PL DOM / EU: her list of 28 Dec (--last-*)
  * VAT code, notes, terms, web address, bank details (Access) ... --extras; without it, VAT codes, notes and bank details come
                               from her list of 28 Dec (Access on 7 Dec) and the payment terms stay blank

The output holds customers' and suppliers' details and bank details: Finance only, private folder, never in git.
"""
import argparse
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "rebuild"))
from common import read_grids  # noqa: E402
import finance_answers as fa  # noqa: E402

ENC = "cp850"
MAIL = re.compile(r"[\w.+&'-]+@[\w-]+(?:\.[\w-]+)+")
NEW = PatternFill("solid", fgColor="E2EFDA")
GREY = PatternFill("solid", fgColor="D9D9D9")
# 0-based columns of the two load files: the address row's own flag, web address, first email; then terms and VAT rule
F = {"C": dict(tax=14, terms=15, short=4, web=27, mail=28, main=32), "S": dict(tax=7, terms=8, short=None, web=21, mail=22, main=None)}
RULE = {"French, zero-rated": "FRZER", "French customer": "French customer",
        "Polish domestic": "Polish domestic", "Polish EU": "Polish EU"}


def mails(text):
    return list(dict.fromkeys(m.strip("'").lower() for m in MAIL.findall(text or "")))


def faults(text, size=64, known=()):
    """What's wrong with an email field as loaded: cut short (at the field's size, or an address in `known`, Access's, goes on
    past it), or a word that isn't an address."""
    text, bad = (text or "").strip(), []
    if len(text) >= size or any(k != m and k.startswith(m) for m in mails(text) for k in known):
        bad.append("Cut short when loaded")
    for word in re.split(r"[\s;,/|]+", text):
        host = word.rpartition("@")[2].strip(".'").lower() if "@" in word else ""
        if "@" in word and (not MAIL.fullmatch(word.strip(".'<>()")) or re.search(r"\.(com|uk)[a-z]+$", host)):
            bad.append("Not a valid address")
            break
    return bad


def val(v):
    v = str(v if v is not None else "").strip()
    return "" if v == "NULL" else v


def load_file(path):
    return [ln.split(";") for ln in Path(path).read_bytes().decode(ENC).split("\r\n") if ln] if path else []


def sage_accounts(kind, rows, where):
    """{Sage code: what the load file puts on the account}, from its main address row."""
    f, out = F[kind], {}
    for r in rows:
        if f["main"] is not None and r[f["main"]].strip() != "2":
            continue
        out[r[1].strip()] = dict(where=where, tax=r[f["tax"]].strip(), terms=r[f["terms"]].strip(), mail=r[f["mail"]].strip(),
                                 web=r[f["web"]].strip(), short=r[f["short"]].strip() if f["short"] is not None else "")
    return out


def table(path):
    """Her list: (workbook, sheet, {heading: column}, {Access code: row})."""
    wb = load_workbook(path)
    ws = wb["List Data"]
    head = {}
    for c in ws[1]:
        if c.value not in (None, ""):
            head.setdefault(" ".join(str(c.value).split()).lower(), c.column)
    k = head["account code"]
    return wb, ws, head, {val(ws.cell(r, k).value).upper(): r for r in range(2, ws.max_row + 1) if val(ws.cell(r, k).value)}


def last_answers(path, names):
    _, ws, head, rows = table(path)
    return {code: {k: val(ws.cell(r, head[h]).value) for k, h in names.items() if h in head} for code, r in rows.items()}


def access(extras):
    """{(C/S, Access code): {vat, notes, mail, web, terms, sort, bank, other emails}} from finance_list_extras.txt."""
    out = defaultdict(lambda: defaultdict(list))
    grids, _ = read_grids(extras)
    for r in grids.get("ACCX", []):
        kind, code, tbl, col, v = r[0].strip(), r[1].strip().upper(), r[2].strip().upper(), r[3].strip().upper(), val(r[4] if len(r) > 4 else "")
        if not v:
            continue
        d = out[(kind, code)]
        if tbl == "SL_ADDRESSES":
            d["address"].append((col, v))
        elif col.endswith("TAX_CODE"):
            d["vat"].append(v)
        elif col == "SU_BANK_SORT":
            d["sort"].append(v)
        elif col == "SU_BANK_AC_NO":
            d["bank"].append(v)
        elif "NOTE" in col or "MEMO" in col:
            d["notes"].append(v)
        elif "WEB" in col:
            d["web"].append(v)
        elif "MAIL" in col:
            d["mail"].append(v)
        elif any(t in col for t in ("TERM", "DUE", "SETT")):
            d["terms"].append((col, v))
        elif "@" in v:
            d["other"].append((col, v))
    return out


def fill(kind, a, grids, sage, acc):
    wb, ws, head, rows = table(a.customers if kind == "C" else a.suppliers)
    last = last_answers(a.last_customers if kind == "C" else a.last_suppliers,
                        dict(short="short acc", vat="vat code access", fr="french vat", pl="pl dom / pl eu", notes="notes",
                             mail="statement email address") if kind == "C" else
                        dict(short="short account", vat="vat code access", notes="notes", mail="remittance email address",
                             sort="bank sort code", bank="bank account number"))
    xref = {r[1].strip().upper(): r[0].strip() for r in grids["XREFC" if kind == "C" else "XREFS"]}
    cc = defaultdict(list)                                     # a customer address's second email (AD_CC_EMAIL)
    at = {c[3]: int(c[2]) - 1 for c in grids.get("COLUMN", []) if c[0] == "ADR"}
    for r in grids.get("ADR", []) if kind == "C" and "AD_CC_EMAIL" in at else []:
        cc[r[at["AD_ACC_CODE"]].strip().upper()] += mails(r[at["AD_CC_EMAIL"]])
    view = {r[1].strip().upper(): r[19 if kind == "C" else 18] for r in grids["BPC" if kind == "C" else "BPS"]}
    tax = {k: RULE[rule] for rule, codes in (fa.FINANCE_TAX if kind == "C" else fa.FINANCE_TAX_S).items() for k in codes.split()}
    unused = (fa.UNUSED_C | fa.UNUSED_ORDERS) if kind == "C" else fa.UNUSED
    col = {k: head[h] for k, h in (dict(
        sage="sage acc code", short="sage short acc code", vat="vat code access", tax="vat code sage", fr="french vat",
        pl="pl dom / pl eu", mail="statement email address", web="invoice email address", notes="access notes",
        terms_a="access payment terms", terms="sage payment terms") if kind == "C" else dict(
        sage="sage acc code", short="sage short acc", vat="access vat code", tax="sage vat code", notes="access notes",
        mail="sage remittance address", sort="bank sort code", bank="bank account number", terms_a="access payment terms",
        terms="sage payment terms")).items()}
    flag = ws.max_column + 1
    ws.cell(1, flag, "Status in Sage X3")._style = ws.cell(1, flag - 1)._style
    n, check, name_at = Counter(), [], head["account name"]
    for code, r in rows.items():
        s = xref.get(code, "")
        x, p, g = sage.get(s, {}), last.get(code, {}), acc.get((kind, code), {})
        status = ("Not in Sage X3: nothing open and not used in two years" if not s else
                  "You marked it as not needed" + (": has old open sales orders" if s in getattr(fa, "UNUSED_ORDERS", ()) and kind == "C" else "")
                  if s in unused else
                  x["where"] if x else "Has a Sage code, but not loaded: nothing open")
        in_access = mails(" ".join(g.get("mail", []))) or mails(view.get(code, "")) or mails(p.get("mail", ""))
        main, web = mails(x.get("mail", "")), mails(x.get("web", ""))
        web_a = mails(" ".join(g.get("web", [])))
        v = dict(sage=s, short=p.get("short") or (x.get("short", "") if kind == "C" else ""),
                 vat=(g.get("vat") or [p.get("vat", "")])[0], tax=(tax.get(s) or x.get("tax", "")) if x else "",
                 fr=p.get("fr", ""), pl=p.get("pl", ""), mail="; ".join(main or in_access), web="; ".join(web_a or web),
                 notes=" | ".join(dict.fromkeys(g.get("notes", []))) or p.get("notes", ""),
                 terms_a="; ".join(f"{t}" for _, t in g.get("terms", [])), terms=x.get("terms", ""),
                 sort=(g.get("sort") or [p.get("sort", "")])[0], bank=(g.get("bank") or [p.get("bank", "")])[0])
        for k, c in col.items():
            if v[k] and ws.cell(r, c).value in (None, ""):
                cell = ws.cell(r, c, v[k])
                cell.fill = NEW
                n[k] += 1
        ws.cell(r, flag, status)
        n["status: " + status] += 1
        if x and s not in unused:
            why = faults(x["mail"], known=in_access) + [f"Website field: {f[0].lower()}{f[1:]}" for f in faults(x["web"], 80, in_access)]
            if not main and not why:
                why.append("No email in Sage X3")
            elif main and in_access and not set(in_access) & set(main):
                why.append("Sage X3 and Access differ")
            if web_a and set(web_a) - set(web):
                why.append("Web address not in Sage X3")
            check.append((s, code, val(ws.cell(r, name_at).value), x["mail"], "; ".join(in_access), x["web"],
                          "; ".join(dict.fromkeys(cc[code])), "; ".join(web_a), ". ".join(why)))
    ws.column_dimensions[ws.cell(1, flag).column_letter].width = 48
    for k in ("sage", "short", "tax", "mail", "terms"):
        L = ws.cell(1, col[k]).column_letter
        ws.column_dimensions[L].width = max(ws.column_dimensions[L].width or 0, 32 if k in ("mail", "tax") else 15)
    ws.freeze_panes = "E2"
    ws.auto_filter.ref = ws.dimensions
    missing = sorted(set(xref) - set(rows))
    return wb, n, check, missing


def emails_tab(wb, kind, check, have_web):
    ws = wb.create_sheet("Emails")
    what = "Statement" if kind == "C" else "Remittance"
    head = ["Sage code", "Access code", "Name", f"{what} email in Sage X3", f"{what} email in Access", "Website field in Sage X3"]
    head += (["Second (cc) email in Access"] if kind == "C" else []) + (["Web address in Access"] if have_web else []) + ["To check"]
    ws.append(head)
    for c in sorted(check, key=lambda c: (not c[8], not c[5], c[0])):
        ws.append(list(c[:6]) + ([c[6]] if kind == "C" else []) + ([c[7]] if have_web else []) + [c[8]])
    for c in ws[1]:
        c.font, c.fill = Font(bold=True), GREY
    for L, w in zip("ABCDEFGHI", (11, 12, 38, 46, 46, 46, 38, 46, 46)):
        ws.column_dimensions[L].width = w
    ws.freeze_panes, ws.auto_filter.ref = "D2", ws.dimensions


def read_me(wb, kind, n, missing, a, as_at, extras_at):
    ws = wb.create_sheet("Read me", 0)
    who = "customers" if kind == "C" else "suppliers"
    older = "From your list of 28 December, which has Access at 7 December" + ("" if kind == "C" else ". Suppliers that weren't on that list are blank")
    ax = f"Access, {extras_at}" if extras_at else older
    lines = [(f"SDI {who}: Access and Sage X3 side by side", ""), ("", ""),
             ("Green cells", "Filled in for you. Nothing you typed has been changed, and the rows are in your order"),
             ("Sage code", f"The account's code in Sage X3, from our code list on {as_at}"),
             ("Sage short code", "The short title you gave" + ("; otherwise the one loaded into Sage X3" if kind == "C" else "")),
             ("Sage VAT code", "The rule loaded into Sage X3, or the French or Polish rule you asked for on 28 December. Acuity set those by hand, so the code on screen will look different"),
             ("Access VAT code", ax), ("Access notes", ax),
             ("Sage payment terms", "As loaded. BAC = BACS, TFR = transfer, IMM = immediate, EOM = end of month, INV = from invoice date; the number is days"),
             ("Access payment terms", ax if extras_at else "Still to come: needs one more extract from Access"),
             ("Statement email" if kind == "C" else "Remittance address", "What was loaded into Sage X3; for accounts that aren't in Sage X3, what Access has")]
    lines += [("Invoice email", "Access's web address" if extras_at else "The email in Sage X3's website field, which is where Access's web address was loaded")] if kind == "C" else \
             [("Bank details", ax + ". CONFIDENTIAL: Finance only, please don't forward this file outside SDI")]
    lines += [("Emails tab", f"Every account in Sage X3 with its emails. The 'To check' column shows the ones with no email, an address that was cut short or isn't valid, or where Sage X3 and Access differ"), ("", ""),
              ("How many", "")]
    lines += [(k[8:], v) for k, v in sorted(n.items(), key=lambda kv: -kv[1]) if k.startswith("status: ")]
    if missing:
        lines += [("Not on your list", f"{', '.join(missing)}: has a Sage code, but wasn't on the list you sent")]
    for ln in lines:
        ws.append(ln)
    ws["A1"].font = Font(bold=True, size=13)
    for r in range(3, ws.max_row + 1):
        ws.cell(r, 1).font = Font(bold=True)
        ws.cell(r, 2).alignment = Alignment(wrap_text=True, vertical="top", horizontal="left")
        ws.cell(r, 1).alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 46, 100


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for x in ("accounts", "bpc", "bps", "customers", "suppliers", "last-customers", "last-suppliers", "out"):
        ap.add_argument("--" + x, required=True)
    for x in ("new-bpc", "new-bps", "extras"):
        ap.add_argument("--" + x)
    a = ap.parse_args(argv)
    grids, _ = read_grids(a.accounts)
    when = lambda t: datetime.strptime(t[:16], "%Y-%m-%d %H:%M").strftime("%d %B %Y, %H:%M").lstrip("0") if t[:2] == "20" else t
    as_at = when(next((r[1] for r in grids.get("CHECK", []) if r[0].strip() == "as at"), "the last extract"))
    acc, extras_at = {}, ""
    if a.extras:
        acc = access(a.extras)
        g2, _ = read_grids(a.extras)
        extras_at = when(next((r[1] for r in g2.get("CHECK", []) if r[0].strip() == "as at"), ""))
        if not acc or not extras_at:
            raise SystemExit(f"STOP: {a.extras} isn't the whole output of finance_list_extras.sql (no ACCX rows, or no time)")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for kind, old, new, name in (("C", a.bpc, a.new_bpc, "SDI_customer_list.xlsx"), ("S", a.bps, a.new_bps, "SDI_supplier_list.xlsx")):
        sage = sage_accounts(kind, load_file(new), "New: being loaded this weekend")
        sage.update(sage_accounts(kind, load_file(old), "In Sage X3"))
        wb, n, check, missing = fill(kind, a, grids, sage, acc)
        emails_tab(wb, kind, check, bool(extras_at) and kind == "C")
        read_me(wb, kind, n, missing, a, as_at, extras_at)
        wb.active = 0
        for ws in wb:
            ws.sheet_view.tabSelected = ws.title == "Read me"
        wb.save(out / name)
        print(name, dict(n), "| to check:", dict(Counter(c[8] for c in check)), "| not on the list:", missing)
    return 0


if __name__ == "__main__":
    sys.exit(main())
