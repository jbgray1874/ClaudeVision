#!/usr/bin/env python3
"""Made-up data only. python3 test_order_layout.py [folder with Ethan's two guide_V2 workbooks]"""
import io
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from openpyxl import Workbook, load_workbook

import order_layout as O
import rules_gate

bad = 0


def ok(name, got, want):
    global bad
    good = got == want
    bad += not good
    print(("PASS " if good else "FAIL ") + name + ("" if good else f": got {got!r}, want {want!r}"))


SO = ["SALFCY", "SOHTYP", "SOHNUM", "BPCORD", "ORDDAT", "DEMDLVDAT", "CUSORDREF", "STOFCY", "SHIDAT", "BPTNUM", "INVDTAAMT(0)",
      "CUR", "*71", "DIE(1)", "CCE(1)", "SOPLIN", "ITMREF", "ITMDES", "SAU", "QTY", "GROPRI", "*91"]
PO = ["POHFCY", "POHNUM", "ORDDAT", "BPSNUM", "CUR", "*71", "POPLIN", "ITMREF", "ITMDES", "PRHFCY", "UOM", "QTYUOM",
      "EXTRCPDAT", "GROPRI", "*91"]


def so(no, acc, line, item, qty, price="1.5"):
    return ["S01A", "SON", no, acc, "20261201", "20270105", "REF 1", "S01A", "20270105", "", "", "GBP", "", "D02", "P00003", line,
            item, "A THING", "EA", qty, price, ""]


def po(no, acc, line, item, qty):
    return ["S01A", no, "20261201", acc, "GBP", "", line, item, "A PART", "S01A", "EA", qty, "20270105", "2", ""]


sos = [so("1001", "AAA100", "1000", "P1", "5"), so("1001", "AAA100", "2000", "P2", "2.5"), so("1002", "BBB100", "1000", "P1", "1")]
pos = [po("5000001", "CCC500", "1000", "R1", "10"), po("5000002", "CCC500", "1000", "R1", "10")]
for kind, rows, head in (("YA004SOHPJ", sos, SO), ("YA004POH", pos, PO)):
    a = O.to_acuity(kind, rows[0])
    c = O.FILES[kind]["no"]
    ok(f"{kind}: Order no blank, the number beside it, one more column", (a[c], a[c + 1], len(a)), ("", rows[0][c], len(head) + 1))
    ok(f"{kind}: nothing else moved", a[:c] + a[c + 2:], rows[0][:c] + rows[0][c + 1:])
    ok(f"{kind}: and back again", O.to_build(kind, a), rows[0])
    ok(f"{kind}: good rows", O.problems(kind, rows), [])
no = lambda rows: len(O.problems("YA004SOHPJ", rows))                                   # noqa: E731
ok("a line without a number is caught", no([so("", "AAA100", "1000", "P1", "5")]), 1)
ok("an order's lines apart are caught", no([sos[0], sos[2], sos[1]]), 1)
ok("two orders with one number are caught", no([sos[0], so("1001", "AAA100", "1000", "P1", "5")]), 1)
ok("two accounts on one number are caught", no([sos[0], so("1001", "BBB100", "2000", "P1", "5")]), 1)


def grid(kind, rows):
    """extract_transactions.sql's rows for them"""
    f, out = O.FILES[kind], []
    for r in rows:
        r = r[:13] + r[15:] if kind == "YA004SOHPJ" else list(r)
        n, r[f["no"]] = r[f["no"]], ""
        out.append([f["grid"]] + r + [n, "x"])
    return out


tmp = Path(tempfile.mkdtemp())
for d in ("built", "tpl", "out"):
    (tmp / d).mkdir()
put = lambda p, rows: p.write_bytes("".join(";".join(r) + "\r\n" for r in rows).encode("cp850"))   # noqa: E731
put(tmp / "built" / "YA004SOHPJ_guide_MAPPED_clean_run.txt", sos)
put(tmp / "built" / "YA004POH_guide_MAPPED_clean_run.txt", pos)
ext = grid("YA004SOHPJ", sos) + [[""]] + grid("YA004POH", pos)
(tmp / "x.txt").write_text("\r\n".join("\t".join(r) for r in ext) + "\r\n", encoding="utf-8")
if len(sys.argv) > 1:
    tpl = Path(sys.argv[1])
else:
    tpl = tmp / "tpl"
    for kind, head in (("YA004SOHPJ", SO), ("YA004POH", PO)):
        wb = Workbook()
        wb.active.title = "Data with Headings"
        wb.active.append(head[:O.FILES[kind]["no"] + 1] + [O.FIELD] + head[O.FILES[kind]["no"] + 1:])
        wb.active.append(["heading"] * (len(head) + 1))
        wb.active.append(["example"] * (len(head) + 1))
        wb.save(tpl / f"{kind}_guide_V2.xlsx")
ok("the two files are made", O.main([str(tmp / "built"), "--extract", str(tmp / "x.txt"), "--templates", str(tpl), "--out", str(tmp / "out")]), 0)
got = (tmp / "out" / "YA004SOHPJ_SDI.txt").read_bytes().decode("cp850").split("\r\n")
ok("sales order file", got[0].split(";")[:5], ["S01A", "SON", "", "1001", "AAA100"])
got = (tmp / "out" / "YA004POH_SDI.txt").read_bytes().decode("cp850").split("\r\n")
ok("purchase order file", got[1].split(";")[:5], ["S01A", "", "5000002", "20261201", "CCC500"])
ws = load_workbook(tmp / "out" / "YA004SOHPJ_V2_SDI.xlsx")["Data with Headings"]
ok("Ethan's workbook: his headings, our lines, no examples", (ws["D1"].value, ws["D3"].value, ws["C3"].value, ws.max_row), (O.FIELD, "1001", None, 5))
(tmp / "built" / "YA004POH_guide_MAPPED_clean_run.txt").rename(tmp / "po.keep")
ok("--only: sales orders on their own", (O.main([str(tmp / "built"), "--extract", str(tmp / "x.txt"), "--templates", str(tpl), "--out",
   str(tmp / "one"), "--only", "YA004SOHPJ"]), sorted(p.name for p in (tmp / "one").iterdir())), (0, ["YA004SOHPJ_SDI.txt", "YA004SOHPJ_V2_SDI.xlsx"]))
(tmp / "po.keep").rename(tmp / "built" / "YA004POH_guide_MAPPED_clean_run.txt")
lost = grid("YA004SOHPJ", sos + [so("1003", "BBB100", "1000", "P1", "4")]) + [[""]] + grid("YA004POH", pos)
(tmp / "y.txt").write_text("\r\n".join("\t".join(r) for r in lost) + "\r\n", encoding="utf-8")
try:
    O.main([str(tmp / "built"), "--extract", str(tmp / "y.txt"), "--templates", str(tpl), "--out", str(tmp / "out2")])
    ok("an order missing from the file stops it", False, True)
except SystemExit as e:
    ok("an order missing from the file stops it", ("1003: in Access, not in the file" in str(e), (tmp / "out2").exists()), (True, False))

# 28 Dec: an order SDI decided not to load is accounted for by the build's summary, and is refused if it's still in the file
summ = tmp / "built" / "RUN_SUMMARY.md"
summ.write_text("# x\nSales order left out by decision, 1003: 1\n", encoding="utf-8")
ok("an order left out by decision doesn't stop it", O.main([str(tmp / "built"), "--extract", str(tmp / "y.txt"), "--templates", str(tpl),
   "--out", str(tmp / "out3")]), 0)
summ.write_text(f"Sales order left out by decision, {sos[0][2]}: 1\n", encoding="utf-8")
try:
    O.main([str(tmp / "built"), "--extract", str(tmp / "x.txt"), "--templates", str(tpl), "--out", str(tmp / "out4")])
    ok("one left out by decision but still in the file stops it", False, True)
except SystemExit as e:
    ok("one left out by decision but still in the file stops it", "in the file, not in Access" in str(e), True)

# 1 Jan: one line of an order (VAT keyed as a line), the rest of the order still loads
extra = grid("YA004SOHPJ", sos + [so(sos[0][2], "AAA100", "9000", "VAT", "1")]) + [[""]] + grid("YA004POH", pos)
(tmp / "z.txt").write_text("\r\n".join("\t".join(r) for r in extra) + "\r\n", encoding="utf-8")
summ.write_text(f"# x\nSales order line left out by decision, {sos[0][2]}/9000: 1\n", encoding="utf-8")
ok("a line left out by decision doesn't stop it", O.main([str(tmp / "built"), "--extract", str(tmp / "z.txt"), "--templates", str(tpl),
   "--out", str(tmp / "out5")]), 0)
summ.write_text(f"Sales order line left out by decision, {sos[0][2]}/8000: 1\n", encoding="utf-8")
try:
    O.main([str(tmp / "built"), "--extract", str(tmp / "z.txt"), "--templates", str(tpl), "--out", str(tmp / "out6")])
    ok("another line number doesn't account for it", False, True)
except SystemExit as e:
    ok("another line number doesn't account for it", "in Access" in str(e), True)
summ.unlink()

b = io.BytesIO()
wb = Workbook()
ws = wb.active
ws.title = "Data with Headings"
for r in (PO, ["h"] * 15, *pos):
    ws.append(r)
wb.save(b)
w2 = load_workbook(io.BytesIO(O.workbook_for_acuity("YA004POH", b.getvalue())))["Data with Headings"]
ok("a built workbook gets the column", ([c.value for c in w2[1]][:4], [c.value for c in w2[3]][:4]),
   (["POHFCY", "POHNUM", O.FIELD, "ORDDAT"], ["S01A", None, "5000001", "20261201"]))

args = type("A", (), dict(run="", stock_date="20261231", required_date="20270104", extract="", before_fix_first=False))()
g = lambda rows: {r[2]: r[3] for r in rules_gate.check({"YA004POH_x.txt": "".join(";".join(r) + "\r\n" for r in rows).encode("cp850")}, args).rows
                  if r[0] == "392" or "field count" in r[2]}                          # noqa: E731
ok("the rules check passes a built file", set(g(pos).values()), {"PASS"})
ok("and the file as sent", set(g([O.to_acuity("YA004POH", r) for r in pos]).values()), {"PASS"})
ok("and fails one without numbers", g([po("", "CCC500", "1000", "R1", "1")])["every order carries its Access order number"], "FAIL")
# 1 Jan: the two ledgers carry the accounting date asked for, not the day of the extract
day = lambda d, want: {r[3] for r in rules_gate.check({"YA004BICY_x.txt": (";".join(["MINV", "1", "AAA100", "C01", "S01A", d, "GBP", "1", "1", "20261216"] + ["x"] * 14)
                       + "\r\n").encode("cp850")}, type("A", (), dict(vars(args.__class__), extract="2027-01-01 06:42", accounting_date=want))()).rows
                       if r[2].startswith("accounting date")}                         # noqa: E731
ok("the ledger date asked for passes", day("20261231", "20261231"), {"PASS"})
ok("the extract's date is refused when another was asked for", day("20270101", "20261231"), {"FAIL"})
ok("and is the default", day("20270101", ""), {"PASS"})
print("ALL PASS" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
