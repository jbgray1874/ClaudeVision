"""Tests for the 15 Dec round-3 pairing rules in x3_invoice_match.py - each built from a real invoice the self-test's
lines file showed (Finance keyed it in Access; the screen didn't match it), with made-up suppliers and parts.

No Sage X3, no Claude, no network: the match function is called directly with a small made-up set of PO lines.

    python test_pinv_rules_r3.py      PASS / FAIL for each check; exits 1 if any fails
"""
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ.update(PINV_WORK=tempfile.mkdtemp(prefix="pinv_r3_"), PINV_PRICE_TOL="0.01", PINV_NO_PULL="1")
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "integration" / "x3_api")]
import x3_invoice_match as M  # noqa: E402

M._find_pos = lambda d, X: (list(d.get("po_numbers") or []), [])
FAILS = []


def ok(cond, what):
    print(("PASS  " if cond else "FAIL  ") + what)
    if not cond:
        FAILS.append(what)


def po(*lines, n="P1"):
    """(part, ordered, received, price[, desc]) -> PO lines as the screen holds them."""
    out = []
    for k, x in enumerate(lines):
        part, o, r, pr = x[:4]
        out.append(dict(po=n, line=str(k), supplier="S1", part=part, desc=x[4] if len(x) > 4 else "", unit="EA",
                        ordered=float(o), received=float(r), to_receive=float(o - r), price=float(pr), gross=float(pr),
                        invoiced=0.0, pid=f"{n}/{k}", tolerance="", currency="GBP", date="", closed=False, status=""))
    return out


def X(lines, n="P1"):
    return dict(basis="received", source="x3", by_vat={}, by_name={}, po={n: lines}, sup={}, prod={},
                invoices_read=False, receipts_read=False, pl_read=False, env="mig")


def ln(desc="", q=None, p=None, net=None, our="", sup="", unit=""):
    f = lambda v: "" if v is None else str(v)
    return dict(line_ref="", our_part_code=our, supplier_code=sup, description=desc, quantity=f(q), unit=unit,
                unit_price=f(p), net_amount=f(net))


def run(key, lines, po_lines, net=None, vat=None, gross=None, rate="20"):
    nt = round(sum(float(x["net_amount"] or 0) for x in lines), 2) if net is None else net
    v = round(nt * 0.2, 2) if vat is None else vat
    d = dict(document_type="invoice", supplier_name="TEST", invoice_number=key, invoice_date="2026-12-01",
             currency="GBP", net_total=str(nt), vat_total=str(v), gross_total=str(round(nt + v, 2) if gross is None else gross),
             vat_rate=rate, po_numbers=["P1"], delivery_note_numbers=[], lines=lines, readable="yes")
    return M.match({"id": key, "data": d}, X(po_lines), {})


def why(m):
    return " | ".join(m["reasons"])


def checks(m, what):
    return [c for L in m["lines"] for c in L["checks"] if c["what"] == what]


# a list price with the discount in the line's value (103.38 list, 72.37 net = the PO's 72.365)
m = run("R1", [ln("Router cutter", 1, 103.38, 72.37), ln("Delivered direct", 1, 13.0, 13.0, sup="VXPD")],
        po(("TOOL116", 1, 1, 72.365), ("CARRIAGE IN", 1, 1, 13.0)))
ok(m["status"] == "matched" and "after the invoice's discount" in str(checks(m, "Price")), "a discounted list price: Matched on the net price")
# two discounted lines with only descriptions - paired on their net prices
m = run("R1b", [ln("3mm drill left", 2, 22.20, 31.08, sup="70Q.030.L"), ln("3mm drill right", 2, 24.10, 33.74, sup="70Q.030.R")],
        po(("TOOL118", 2, 2, 15.54), ("TOOL119", 2, 2, 16.87)))
ok(m["status"] == "matched", "two discounted lines with no SDI code: each paired on its net price - Matched")
# packs: 3 x 5 litres at 13.85 = the PO's 15 litres
m = run("R2", [ln("Paint 5 litre", 3, 13.85, 207.75, unit="5.00 Litre"), ln("Solvent surcharge", 1, 12.47, 12.47)],
        po(("PAINT452", 15, 15, 13.85), ("SURCHARGE", 1, 1, 12.47)))
ok(m["status"] == "matched" and any("of the PO's units" in c["detail"] for c in checks(m, "Quantity")),
   "3 tins of 5 litres at the litre price: Matched as 15 litres")
ok(m["x3_invoice"] and m["x3_invoice"]["lines"][0]["qty"] == 15, "... and the Sage X3 line is 15 litres")
# priced per 100 m, no code: paired on its price per metre among other lines
m = run("R3", [ln("100M roll grey oak", 500, 110.0, 550.0, sup="ABS243"), ln("Birch ply", 5, 68.5, 342.5, sup="PB18")],
        po(("EDGE154", 500, 500, 1.10), ("SURCHARGE", 1, 1, 53.9), ("BIRCH005", 5, 5, 68.5)))
ok(m["status"] == "matched", "500 m at 110.00 per 100 m on a PO of several lines: Matched at 1.10 a metre")
# a surcharge printed with only a value
m = run("R4", [ln("Board 18mm", 10, 66.15, 661.5), ln("Supplier surcharge 5.5%", None, None, 36.38)],
        po(("MFC006", 10, 10, 66.15), ("SURCHARGE", 1, 1, 36.38), ("SURCHARGE", 1, 1, 4.12)))
ok(m["status"] == "matched" and "no quantity" not in why(m), "a surcharge with only its value: Matched to the surcharge line of that value")
# each size on its own line
sizes = [ln(f"Polo {s}", q, 8.5, round(q * 8.5, 2), sup=f"RX101-{s}") for s, q in (("M", 28), ("L", 31), ("XL", 26), ("XXL", 8), ("3XL", 4))]
tees = [ln(f"Tee {s}", q, 7.25, round(q * 7.25, 2), sup=f"RX151-{s}") for s, q in (("S", 6), ("M", 49), ("L", 35), ("XL", 47))]
m = run("R5", [ln("Please bag by name", 1, 0, 0)] + sizes + tees, po(("CLOTH02", 97, 97, 8.5), ("CLOTH15", 137, 137, 7.25)))
ok(m["status"] == "matched" and len(m["x3_invoice"]["lines"]) == 2 and m["x3_invoice"]["lines"][0]["qty"] == 97,
   "5 sizes = the PO's 97 polos, 4 sizes = 137 tees: Matched, one Sage X3 line each")
# one line for two PO lines (two cut sizes on one line)
m = run("R6", [ln("PETG 2mm cut to 54 @ 1277x420 and 24 @ ...", 78, None, 517.68, sup="PETGW-2000")],
        po(("PLAS1297", 600, 600, 0.15), ("PLAS1345", 54, 54, 5.32), ("PLAS1348", 24, 24, 9.60)))
ok(m["status"] == "matched" and sorted(x["part"] for x in m["x3_invoice"]["lines"]) == ["PLAS1345", "PLAS1348"],
   "one invoice line of 78 = the PO's 54 + 24: Matched, split into two Sage X3 lines")
m = run("R6b", [ln("PETG 0.8mm cut", 5706, None, 855.90, sup="PETGL-0800")],
        po(("PLAS1294", 5130, 5130, 0.15), ("PLAS1934", 2535, 2535, 0.19), ("PLAS716", 576, 576, 0.15)))
ok(m["status"] == "matched" and sorted(x["qty"] for x in m["x3_invoice"]["lines"]) == [576, 5130],
   "5,706 at 0.15 = the PO's 5,130 + 576 at 0.15 (it first paired with the 576 line): Matched, split in two")
# a value that is a whole number of the PO line's units - of several lines at that price, the one with that quantity
m = run("R7", [ln("Shelf collation x 709", 1, 1148.58, 1148.58), ln("Shelf collation x 164", 1, 483.80, 483.80)],
        po(("TES COLL", 709, 709, 1.62), ("TES COLL", 164, 164, 2.95), ("TES COLL", 896, 896, 1.62), ("TES COLL", 8, 8, 1.62)))
q709 = [x for x in (m["x3_invoice"] or {}).get("lines", []) if abs(x["net"] - 1148.58) < 0.01]
ok(m["status"] == "matched" and q709 and q709[0]["qty"] == 709 and q709[0]["po_line"] == "0",
   "1148.58 = 709 x 1.62: Matched to the 709 line, not the 896 one")
# a product priced in two parts (the box and its graphic) against one PO line
m = run("R8", [ln("Lightboxes", 5, 626.07, 3130.35), ln("Lightbox graphic", 5, 89.0, 445.0), ln("SDC", 1, 235.0, 235.0)],
        po(("LIGHTBOX", 5, 5, 715.07, "Travel money lightboxes"), ("CARRIAGE IN", 1, 1, 235.0)))
ok(m["status"] == "matched" and any(c["what"] == "Lump sum" for L in m["lines"] for c in L["checks"]),
   "626.07 + 89.00 = the PO's 715.07 each: Matched as one PO line")
# the one line left on each side, same quantity, cheaper than the PO: taken, with a note
m = run("R9", [ln("Gloves L", 36, 3.95, 142.2), ln("Gloves XL", 36, 3.95, 142.2), ln("Welding torch", 1, 51.95, 51.95),
               ln("0.8mm welding wire 15kg", 6, 18.95, 113.7), ln("Orbital pads", 200, 0.49, 98.0)],
        po(("CONS622", 36, 36, 3.95), ("CONS623", 36, 36, 3.95), ("TOOL22", 1, 1, 51.95), ("CONS13", 6, 6, 22.95),
           ("CONS542", 200, 200, 0.49)))
ok(m["status"] == "matched" and any(c["ok"] is None and "below the PO" in c["detail"] for c in checks(m, "Price")),
   "the last line left (6 = 6) at 18.95 against 22.95: Matched, the lower price noted")
# but a dearer price is never taken
m = run("R9b", [ln("Gloves L", 36, 3.95, 142.2), ln("0.8mm welding wire 15kg", 6, 24.95, 149.7)],
        po(("CONS622", 36, 36, 3.95), ("CONS13", 6, 6, 22.95)))
ok(m["status"] == "check" and "price 24.95" in why(m), "the same, dearer than the PO (24.95 against 22.95): Check")
# the net total misread as the first line's value: lines + VAT = gross, so the lines stand
m = run("R10", [ln("Equal angle", 2, 8.71, 17.42), ln("Carriage net", None, None, 50.0)],
        po(("EXTR501", 2, 2, 8.71), ("CARRIAGE IN", 1, 1, 50.0)), net=17.42, vat=13.48, gross=80.90)
ok(m["status"] == "matched" and any("is wrong" in c["detail"] for c in m["checks"] if c["what"] == "Lines add up"),
   "net total read as 17.42 on a 67.42 invoice (lines + VAT = gross): the lines stand - Matched")
# carriage in the net total but not read as a line: the PO's carriage line covers it
m = run("R11", [ln("Shelf divider", 8, 14.05, 112.4)], po(("27.60385", 8, 8, 14.05), ("CARRIAGE IN", 1, 1, 13.0)),
        net=125.40, vat=25.08)
ok(m["status"] == "matched" and len(m["x3_invoice"]["lines"]) == 2, "carriage only in the net total, on the PO: Matched, with the carriage line")
# an install priced only in total
m = run("R12", [ln("Collect steelwork", 1), ln("Deliver to site", 1), ln("Operators", 2)], po(("SIXT-INSTALL", 1, 1, 1150.0)),
        net=1150.0)
ok(m["status"] == "matched" and m["x3_invoice"]["lines"][0]["net"] == 1150.0, "lines with no prices, the net total = the one PO line: Matched")
# the supplier's code is the PO line's part; "our code" is SDI's drawing
m = run("R13", [ln("11232-01-J08 - Blanking panel", 6, 9.5, 57.0, our="11232-01-J08", sup="PRINT0097"),
                ln("11233-01-J15 - Main panel", 4, 9.5, 38.0, our="11233-01-J15", sup="PRINT0088")],
        po(("PRINT0097", 6, 6, 9.5), ("PRINT0088", 4, 4, 9.5)))
ok(m["status"] == "matched", "SDI's drawing as 'our code' and the PO part as the supplier's code: Matched")
# SDI's code inside the PO part, priced per piece against packs of 25
m = run("R14", [ln("Hinged shelf edge 210mm [25]", 20000, 0.39, 7800.0, our="0346551", sup="1913.003")],
        po(("M&S-0346551(25)", 900, 900, 9.75)))
ok(m["status"] == "matched" and m["x3_invoice"]["lines"][0]["qty"] == 800, "0346551 in M&S-0346551(25), 20,000 pieces = 800 packs: Matched")
# the PO line's description names SDI's drawing the supplier gives
m = run("R15", [ln("Solid oak machined as per 11772-01-03-02J", 34, 8.59, 292.06, our="11772-01-03-02J")],
        po(("TIMBER306-1", 136, 136, 8.59, "OAK 15X15 11772-01-03-02J"), ("TIMBER306-4", 35, 27, 8.59, "OAK 15X15 11772-01-03-01J")))
M._PN.clear()
ok(m["status"] == "matched" and m["x3_invoice"]["lines"][0]["part"] == "TIMBER306-1",
   "the PO line's description names the drawing on the invoice: Matched to that line, not its twin at the same price")
# installs: each value a whole number of one PO line's units
m = run("R16", [ln("3x 1 bay install", None, None, 330.0), ln("39x 4 bay install", None, None, 8775.0),
                ln("Drop box removal", None, None, 225.0), ln("22x aborts", None, None, 4720.0)],
        po(("INSTALLATION", 70, 70, 225.0), ("INSTALLATION", 10, 10, 110.0), ("INSTALLATION", 1, 1, 4720.0),
           ("TES-INSTALL", 1, 1, 225.0)))
ok(m["status"] == "matched", "installs priced only in value (3 x 110, 39 x 225, 1 x 225, 1 x 4720): Matched")
# a job priced in one sum against the PO's three lines
m = run("R17", [ln("Production of 4 logos, cutting, printing, installation", 1, 650.0, 650.0)],
        po(("PRINT1001", 4, 4, 90.0), ("COURIER CHARGE", 1, 1, 90.0), ("INSTALLATION", 1, 1, 200.0)))
ok(m["status"] == "matched" and len(m["x3_invoice"]["lines"]) == 3, "650.00 = 4 x 90 + 90 + 200: Matched across the PO's three lines")
# genuine Checks stay Checks
m = run("R18", [ln("Tesco installs, various stores", None, None, 8640.0)],
        po(("RBU-INSTALL", 188, 188, 110.0), ("RBU-INSTALL", 99, 99, 40.0), ("RBU-INSTALL", 12, 12, 50.0),
           ("RBU-INSTALL", 62, 62, 60.0), ("RBU-INSTALL", 116, 116, 70.0)))
ok(m["status"] == "check", "a lump no set of PO lines adds up to: still Check")
m = run("R19", [ln("Leg 1 artic", 1, 100.0, 100.0), ln("Leg 2 18T", 1, 220.0, 220.0), ln("Leg 3 van", 1, 35.0, 35.0)],
        po(("CARRIAGE", 1, 1, 220.0)))
ok(m["status"] == "check", "transport legs worth more than the PO's one carriage line: still Check")
m = run("R20", [ln("Freight charge", None, None, 5.0), ln("Screw-in sleeve", 100, 0.095, 9.5)], po(("030.00.208", 100, 100, 0.095)))
ok(m["status"] == "check" and "Carriage 5.00" in why(m), "carriage the PO doesn't have: still Check (Finance's carriage rule)")

print(f"\n{'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED'} - round-3 pairing rules")
sys.exit(1 if FAILS else 0)
