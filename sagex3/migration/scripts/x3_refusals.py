"""Rows Sage X3 refuses on import - learned from Acuity's import logs, shared by fix_first.py and rules_gate.py.

James, 10 Dec 2026 (Ethan's Run 7): "the feeds all have to be perfect". A row X3 is certain to refuse goes to a
separate fix-first file with its reason and owner, never into the main load (James chose this over rule 1f's "load
it and highlight it" for refusals only, 10 Dec). Each rule below names the import that taught it. Add a rule here when
Acuity's log shows a new refusal - fix_first.py and the rules check both pick it up.

Accounts (YA004BPC / YA004BPS): X3's country set-up makes some fields mandatory, with a format.
  * FR, ES: VAT number (EECNUM) and company registration number (CRN) - Run 5 (11 French / Spanish suppliers) and
    Run 7 (a Spanish supplier: "CRN and VAT are mandatory fields for Spanish BP's").
  * SE: VAT number in the Swedish format; a CRN, when given, must be a Swedish organisation number, not the VAT
    number - Run 7 (a Swedish-coded customer: "EECNUM mandatory field. VAT format is incorrect"; its CRN held the VAT number).
  * Any VAT number given must start with its account's country code (EL for Greece).
  Countries not listed were accepted with these fields blank (Run 7: DE, RO, LT and IE customers loaded).
  * Addresses (Run 5, Ethan's log; apply_run5_customer_fixes.py fixed them, 11 Dec - Marc asked if any are left, so
    the rules check now guards them): a Canadian postcode has no space; a Portuguese postcode has no dash and its
    county / region is filled; a UAE or Brazilian customer address leaves the state field (column AH) empty.
Works orders (YA004MFG): X3 refuses one whose product has no BOM 10 or no route 10, or is a bought-in raw material
(RAWML) - Run 7 ("BOM does not exist"; SUB... RAWML products). The build already names these on the works-order
workbook's 'Issues to fix'; this reads them from there, so the two can't disagree.
Open quantities: under 0.001 left is a rounding remainder Access leaves on a line received or used in full, not an
open line or lot - Run 7 (a PO line at 0.00001 EA). Those rows are not loaded at all (listed, never sent).
"""
import re

# ---- accounts
MANDATORY = {"FR": ("EECNUM", "CRN"), "ES": ("EECNUM", "CRN"), "SE": ("EECNUM",)}
VAT_RE = {"FR": r"FR[0-9A-Z]{2}\d{9}", "ES": r"ES[0-9A-Z]\d{7}[0-9A-Z]", "SE": r"SE\d{10}01"}
CRN_RE = {"FR": r"\d{14}", "ES": r"[0-9A-Z]\d{7}[0-9A-Z]", "SE": r"\d{6}-?\d{4}"}
VAT_CC = {"GR": "EL"}
# 0-based columns in the load files (template order)
ACCOUNT_COLS = {"YA004BPC": dict(code=1, cry=24, crn=10, eec=12, acry=24, pc=22, cty=23, sat=33),
                "YA004BPS": dict(code=1, cry=3, crn=5, eec=6, acry=18, pc=17, cty=15)}


def address_reasons(cry, postcode, county="", state=""):
    """Why X3 will refuse this address (Run 5) - [] if it won't."""
    cry, pc = (cry or "").strip().upper(), (postcode or "").strip()
    out = []
    if cry == "CA" and " " in pc:
        out.append(f"Canadian postcode {pc!r} has a space (Run 5)")
    if cry == "PT" and "-" in pc:
        out.append(f"Portuguese postcode {pc!r} has a dash (Run 5)")
    if cry == "PT" and not (county or "").strip():
        out.append("Portuguese address with no county / region (Run 5)")
    if cry in ("AE", "BR") and (state or "").strip():
        out.append(f"state field (column AH) must be empty for {cry}, holds {state.strip()!r} (Run 5)")
    return out


def row_reasons(kind, r):
    """Every reason X3 will refuse this account row: the account's numbers and its address."""
    c = ACCOUNT_COLS[kind]
    get = lambda k: r[c[k]] if k in c and c[k] < len(r) else ""   # noqa: E731
    return account_reasons(get("cry"), get("eec"), get("crn")) + address_reasons(get("acry"), get("pc"), get("cty"), get("sat"))


def account_reasons(cry, eec, crn):
    """Why X3 will refuse this account row ([] if it won't)."""
    cry, eec, crn = (cry or "").strip().upper(), (eec or "").strip().upper(), (crn or "").strip().upper()
    out = []
    need = MANDATORY.get(cry, ())
    if "EECNUM" in need and not eec:
        out.append(f"VAT number missing - mandatory in X3 for {cry}")
    if "CRN" in need and not crn:
        out.append(f"company registration number missing - mandatory in X3 for {cry}")
    if eec and cry and eec[:2].isalpha() and eec[:2] != VAT_CC.get(cry, cry) and cry not in ("GB", "XI"):
        out.append(f"VAT number {eec} is not a {cry} number (account country {cry})")
    if eec and cry in VAT_RE and not re.fullmatch(VAT_RE[cry], eec):
        out.append(f"VAT number {eec} is not in the {cry} format")
    if crn and cry in CRN_RE and not re.fullmatch(CRN_RE[cry], crn):
        out.append(f"company registration number {crn} is not in the {cry} format")
    return out


# ---- works orders: the build's own 'Issues to fix' wording (run_transactions.py)
MFG_REFUSED = ("product has no BOM on code 10", "product has no route on code 10", "works order on a bought-in product (RAWML)")


def mfg_reason(issue_text):
    t = str(issue_text or "")
    return next((r for r in MFG_REFUSED if t.startswith(r)), "")


# ---- quantities: 0-based columns of the open quantity
QTY_COLS = {"YA004POH": [11], "YA004SOHPJ": [19], "YA004SMR": [9, 11]}
OPEN_MIN = 0.001


def under_open_min(kind, row):
    """True when the row's open quantity is above 0 but under 0.001 - a rounding remainder, not open."""
    for c in QTY_COLS.get(kind, ()):
        try:
            q = abs(float(row[c]))
        except (IndexError, ValueError):
            continue
        if 0 < q < OPEN_MIN:
            return True
    return False


# ---- who fixes what
OWNER = {"account": "Finance (in Access, before the next extract)",
         "mfg": "Production / Marc (in Access, or a BOM / route in Sage X3)",
         "dependent": "follows its account - loads once the account does"}
