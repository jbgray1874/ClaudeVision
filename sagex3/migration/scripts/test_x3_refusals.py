"""Tests for x3_refusals.py - the rows Sage X3 refuses (Ethan's Run 5 and Run 7 import logs). Made-up codes only.

    python test_x3_refusals.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import x3_refusals as R  # noqa: E402

OK = []


def check(name, cond):
    print(("PASS  " if cond else "FAIL  ") + name)
    OK.append(bool(cond))


# accounts - the Run 7 refusals
check("Spain with no VAT and no company number: refused (Run 7, a Spanish supplier)",
      len(R.account_reasons("ES", "", "")) == 2)
check("Sweden with the VAT number in the company number field: refused (Run 7, a Swedish customer)",
      R.account_reasons("SE", "SE123456789001", "SE123456789001"))
check("Sweden with a VAT number and an organisation number: accepted",
      not R.account_reasons("SE", "SE123456789001", "123456-7890"))
check("Sweden with no VAT number: refused", R.account_reasons("SE", "", ""))
check("France with VAT and a 14-digit SIRET: accepted", not R.account_reasons("FR", "FR12123456789", "12345678900012"))
check("France with no SIRET: refused (Run 5)", R.account_reasons("FR", "FR12123456789", ""))
# countries X3 accepted blank in Run 7 stay accepted
for cry in ("DE", "RO", "LT", "IE", "HK", "GB"):
    check(f"{cry} with no VAT or company number: accepted (Run 7 loaded it)", not R.account_reasons(cry, "", ""))
check("a VAT number of another country: refused", R.account_reasons("DE", "FR12123456789", ""))
check("Greece's VAT prefix is EL: accepted", not R.account_reasons("GR", "EL123456789", ""))
check("a GB account with a GB VAT number: accepted", not R.account_reasons("GB", "GB123456789", ""))
# Run 5 address rules (11 Dec - Marc's postcode / state points)
check("Canadian postcode with a space: refused", R.address_reasons("CA", "M5V 2T6"))
check("Canadian postcode without a space: accepted", not R.address_reasons("CA", "M5V2T6"))
check("Portuguese postcode with a dash: refused", R.address_reasons("PT", "1000-001", "LISBOA"))
check("Portuguese postcode, no dash, county filled: accepted", not R.address_reasons("PT", "1000001", "LISBOA"))
check("Portuguese address with no county: refused", R.address_reasons("PT", "1000001", ""))
check("UAE address with the state field filled: refused", R.address_reasons("AE", "", "", "DUBAI"))
check("UK address with UK in column AH: accepted", not R.address_reasons("GB", "AL4 0JJ", "", "UK"))
_bpc = [""] * 34; _bpc[1], _bpc[22], _bpc[24] = "CAN100", "M5V 2T6", "CA"
check("a customer row with a Canadian postcode with a space: refused", R.row_reasons("YA004BPC", _bpc))
_bps = [""] * 33; _bps[1], _bps[3], _bps[17], _bps[18] = "ABC500", "GB", "AL4 0JJ", "GB"
check("a UK supplier row: accepted", not R.row_reasons("YA004BPS", _bps))

# works orders - the build's own 'Issues to fix' wording
check("no BOM on code 10: refused", R.mfg_reason("product has no BOM on code 10 - loaded as it is; ..."))
check("no route on code 10: refused", R.mfg_reason("product has no route on code 10 - loaded as it is"))
check("raw material works order: refused", R.mfg_reason("works order on a bought-in product (RAWML) - loaded; ..."))
check("bought-in FGSL works order: not refused (Run 7 loaded them)",
      not R.mfg_reason("works order on a bought-in product (FGSL) - loaded; ..."))
check("nothing left to make: not refused (Run 7 loaded them)",
      not R.mfg_reason("nothing left to make in Access (made 2 of 2) - loaded at the 2 ordered"))

# quantities - Run 7's 0.00001 EA
po = ["S01A", "", "20261103", "AAA500", "GBP", "", "1000", "P1", "P1", "S01A", "EA", "0.00001", "20261211", "1", ""]
check("a PO line open for 0.00001: not open", R.under_open_min("YA004POH", po))
po[11] = "0.001"
check("a PO line open for 0.001: open", not R.under_open_min("YA004POH", po))
lot = ["19", "", "S01A", "20261201", "P2", "", "1", "P2", "EA", "0.0006", "EA", "0.0006"] + [""] * 7
check("a stock lot of 0.0006: not stock", R.under_open_min("YA004SMR", lot))
lot[9] = lot[11] = "2.5"
check("a stock lot of 2.5: stock", not R.under_open_min("YA004SMR", lot))
check("a works order file is never 'not open' on quantity", not R.under_open_min("YA004MFG", po))

print("\nALL PASS" if all(OK) else f"\n{OK.count(False)} FAILED")
sys.exit(0 if all(OK) else 1)
