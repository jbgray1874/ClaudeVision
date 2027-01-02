"""Made-up products only."""
import sys
import tempfile
from pathlib import Path

from openpyxl import Workbook, load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stock_holder_costs as h  # noqa: E402

bad = 0


def ok(c, t):
    global bad
    bad += not c
    print("ok   " if c else "FAIL ", t)


def line(n, code, q, p):
    return ["19", "", "S01A", "20261231", code, "", str(n), code, "EA", str(q), "EA", str(q), str(p), "EA", str(q), "", "", "A001", "A"]


def cost(code, yr, m, lab):
    return ["I", "S01A", code, "1", "1", f"{yr}0101", f"{yr}0101", f"{yr}1231", "3", m, lab, "100", m, lab]


item = lambda c, k: f"ITEM\t{c}\t{k}"  # noqa: E731
use = lambda c, q: f"USE\t{c}\t{q}"  # noqa: E731
with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    (t / "out").mkdir()
    L = [line(1, "PIN1", 10, 350), line(2, "HOOK1", 5, 6.5), line(3, "MIX1", 4, 2), line(4, "ONE1", 1, 9), line(5, "ZERO1", 1, 3), line(6, "MADE1", 2, 7)]
    (t / "out" / f"{h.STEM}.txt").write_bytes("".join(";".join(r) + "\r\n" for r in L).encode("cp850"))
    w = Workbook()
    w.active.title = "Data with Headings"
    for r in [["x"] * 19] + L:
        w.active.append(r)
    w.save(t / "out" / f"{h.STEM}.xlsx")
    (t / "p.txt").write_text("\n".join([
        item("PIN 1", "RAWML"), item("PIN1", "RAWML"), use("PIN 1", 10), use("PIN1", 0),
        item("HOOK 1", "FGSL"), item("HOOK1", "FGML"), use("HOOK 1", 5), use("HOOK1", 0),
        item("MIX 1", "RAWML"), item("MIX1", "RAWML"), use("MIX 1", 3), use("MIX1", 1),
        item("ONE1", "FGSL"), use("ONE1", 1),
        item("ZERO 1", "RAWML"), item("ZERO1", "RAWML"), use("ZERO 1", 1),
        item("MADE 1", "FGML"), item("MADE1", "FGSL"), use("MADE 1", 2)]), encoding="utf-8")
    (t / "s.txt").write_text("\n".join("COST\t" + x for x in (
        "PIN 1\t0.69\t1", "PIN1\t350\t1", "HOOK 1\t19.24\t100", "HOOK1\t4.65\t1", "MIX 1\t2\t1", "MIX1\t1\t1", "ONE1\t4\t1", "ZERO 1\t0\t1",
        "MADE 1\t3\t1", "MADE1\t5\t1")), encoding="utf-8")
    C = [cost(c, y, m, x) for c, m, x in (("PIN1", "350", "0"), ("HOOK1", "4.65", "1.85"), ("MIX1", "2", "0"), ("ONE1", "9", "0"), ("ZERO1", "3", "0"),
                                          ("MADE1", "5", "2")) for y in (2026, 2027)]
    (t / "c.txt").write_bytes("".join(";".join(r) + "\r\n" for r in C).encode("cp850"))
    h.main([str(t / "out"), "--products", str(t / "p.txt"), "--standards", str(t / "s.txt"), "--costs", str(t / "c.txt"),
            "--to", str(t / "new"), "--cost-update", str(t / "u.txt")])
    n = {r[7]: r for r in h.semis(t / "new" / f"{h.STEM}.txt")}
    ok(n["PIN1"][12] == "0.69", "the holder's own standard")
    run = lambda *d: h.main([str(t / "out"), "--products", str(t / "p.txt"), "--standards", str(t / "s.txt"), "--costs", str(t / "c.txt"),  # noqa: E731
                             "--to", str(t / "set"), "--cost-update", str(t / "u2.txt"), *[y for z in d for y in ("--set-cost", z)]])
    run("ONE1=3.08")
    ok({r[7]: r[12] for r in h.semis(t / "set" / f"{h.STEM}.txt")}["ONE1"] == "3.08", "a decided cost goes on the stock")
    ok([r[9:14] for r in h.semis(t / "u2.txt") if r[2] == "ONE1"] == [["3.08", "0", "100", "3.08", "0"]] * 2, "and on both years' cost lines")
    for d, why in (("HOOK1=1", "a product we make"), ("NOPE=1", "an unknown product"), ("ONE1=0", "no cost")):
        try:
            run(d)
            ok(False, f"stops on {why}")
        except SystemExit as e:
            ok("STOP" in str(e), f"stops on {why}")
    only = lambda c: h.main([str(t / "out"), "--products", str(t / "p.txt"), "--standards", str(t / "s.txt"), "--costs", str(t / "c.txt"),  # noqa: E731
                             "--to", str(t / "less"), "--cost-update", str(t / "u3.txt"), "--leave-out", c])
    only("ONE1")
    left = h.semis(t / "less" / f"{h.STEM}.txt")
    ok([r[6] for r in left] == ["1", "2", "3", "5", "6"], "a service comes out, and the other lines keep their numbers")
    ok([str(r[6].value) for r in load_workbook(t / "less" / f"{h.STEM}.xlsx").active.iter_rows(min_row=2)] == ["1", "2", "3", "5", "6"], "out of the workbook too")
    try:
        only("NOPE")
        ok(False, "stops if the service has no stock")
    except SystemExit as e:
        ok("STOP" in str(e), "stops if the service has no stock")
    ok(n["HOOK1"][12] == "0.1924", "cost per 100 divided, and no labour on a bought-in holder")
    ok(n["MADE1"][12] == "5", "a made holder keeps its labour")
    ok(n["MIX1"][12] == "2", "split stock isn't changed")
    ok(n["ONE1"][12] == "9", "a code that isn't shared isn't touched")
    ok(n["ZERO1"][12] == "3", "a holder with no standard keeps the fall-back")
    ok([r[9] for r in h.semis(t / "new" / f"{h.STEM}.txt")] == [r[9] for r in L], "quantities and order unchanged")
    u = h.semis(t / "u.txt")
    ok(sorted({r[2] for r in u}) == ["HOOK1", "MADE1", "PIN1"] and len(u) == 6, "only the changed products, both years")
    ok(all(r[9:11] == r[12:14] for r in u) and u[0][9:11] == ["0.69", "0"], "both pairs of costs")
    s = load_workbook(t / "new" / f"{h.STEM}.xlsx").active
    ok(str(s["M2"].value) == "0.69", "workbook repriced too")
    import ledger_send_files as send
    A = [t / "p.txt", t / "s.txt", t / "c.txt"]
    ok(send.check_costs(t / "new", *A) == 3, "the send step accepts repriced stock")
    try:
        send.check_costs(t / "out", *A)
        ok(False, "the send step stops if this step was missed")
    except SystemExit as e:
        ok(str(e).startswith("STOP: 3 products") and "PIN1" in str(e), "the send step stops if this step was missed")
    try:
        send.main([str(t / "new"), "--out", str(t / "send"), "--stock", str(t / "x.txt")])
        ok(False, "the send step can't skip the check")
    except SystemExit as e:
        ok(e.code == 2 and not (t / "send").exists(), "the send step can't skip the check")
    ok((t / "out" / f"{h.STEM}.txt").read_bytes().count(b";350;") == 1, "the original is left alone")
print("ALL PASS" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
