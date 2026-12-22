"""YITC2: the standard cost file with labour in its own column (Acuity's new template, 22 Dec 2026).

Ethan (Acuity), 22 Dec: "the new product standard costs template YITC2. The only change is that we've now added a
labour cost column." Marc, 21 Dec: no machine or overhead split - for go-live "we just put it all in labour".

Acuity's guide (YITC2_Guide.xlsx), 14 fields, table ITMCOST:
    /  STOFCY  ITMREF  CSTTYP  ITCSEQ  ITCDAT  ITCSTRDAT  ITCENDDAT  FIYNUM  MATCST  LABCST  CLCQTY  MATLEVCST  LABLEVCST
The old YITC had 12: the same without LABCST and LABLEVCST, so a made product's MATCST held material + labour.

Rule (no hand edits - golden rule 1g): built from the set's own YITC<suffix>.txt and SDI_labour_and_manufacturing.xlsx
(tab "Made products": material, labour and manufacturing, new standard), after add_labour_and_manufacturing.py:
  * a made product in that tab: MATCST = MATLEVCST = its material (James Ryan's field, or the build's where his field
    is empty); LABCST = LABLEVCST = its labour and manufacturing (Access's own labour, or route x rate). The old line's
    MATCST must equal material + labour, or the run STOPS - so the split can never disagree with the standard.
  * every other line: MATCST and MATLEVCST as they were, LABCST = LABLEVCST = 0.
Every other field, every line and their order are kept. Same encoding and line ends as the set's other files.

    python yitc2.py <set dir> [--suffix _SDI]      ->  YITC2<suffix>.txt beside YITC<suffix>.txt
"""
import argparse
import sys
from pathlib import Path

from openpyxl import load_workbook

FIELDS = ("/", "STOFCY", "ITMREF", "CSTTYP", "ITCSEQ", "ITCDAT", "ITCSTRDAT", "ITCENDDAT", "FIYNUM",
          "MATCST", "LABCST", "CLCQTY", "MATLEVCST", "LABLEVCST")
TOL = 0.0001


def lines(path):
    return [ln.rstrip("\r\n").split(";") for ln in path.read_bytes().decode("latin-1").split("\n") if ln.strip()]


def write(path, rows):
    path.write_bytes(("\r\n".join(";".join(r) for r in rows) + "\r\n").encode("latin-1"))


def num(v):
    return f"{v:.5f}".rstrip("0").rstrip(".")


def made_split(set_dir):
    """{product: (material, labour, new standard)} from the labour workbook's "Made products" tab."""
    p = Path(set_dir) / "SDI_labour_and_manufacturing.xlsx"
    if not p.exists():
        raise SystemExit(f"STOP: {p.name} isn't in the set - run add_labour_and_manufacturing.py first")
    ws = load_workbook(p, read_only=True)["Made products"]
    rows = ws.iter_rows(values_only=True)
    head = next(rows)
    if tuple(head[:4]) != ("Product", "Material (James Ryan's field)", "Labour and manufacturing used", "New standard"):
        raise SystemExit(f"STOP: {p.name} 'Made products' columns changed: {head[:4]}")
    return {str(r[0]): (float(r[1] or 0), float(r[2] or 0), float(r[3] or 0)) for r in rows if r and r[0]}


def build(set_dir, suffix="_SDI"):
    d = Path(set_dir)
    src = d / f"YITC{suffix}.txt"
    old = lines(src)
    bad = [r for r in old if len(r) != 12 or r[0] != "I"]
    if bad:
        raise SystemExit(f"STOP: {src.name}: {len(bad)} lines aren't the 12-field YITC layout, e.g. {';'.join(bad[0])}")
    made = made_split(d)
    out, split, wrong, seen = [], 0, [], set()
    for r in old:
        p = r[2]
        if p in made:
            m, lab, new = made[p]
            for k in (9, 11):
                if abs(float(r[k] or 0) - new) > TOL:
                    wrong.append(f"{p} {FIELDS[k if k == 9 else 12]} {r[k]} <> material {m} + labour {lab}")
            out.append(r[:9] + [num(m), num(lab), r[10], num(m), num(lab)])
            split += 1
            seen.add(p)
        else:
            out.append(r[:9] + [r[9], "0", r[10], r[11], "0"])
    if wrong:
        raise SystemExit(f"STOP: {len(wrong)} YITC lines don't equal material + labour, e.g. {wrong[:3]}")
    dst = d / f"YITC2{suffix}.txt"
    write(dst, out)
    labour = sum(made[p][1] for p in seen)
    return {"file": dst.name, "lines": len(out), "products": len({r[2] for r in out}),
            "made products split": len(seen), "lines split": split,
            "made products in the workbook with no cost line": len(set(made) - seen),
            "labour per unit summed": round(labour, 2)}


def test():
    import tempfile
    from openpyxl import Workbook
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        write(d / "YITC_SDI.txt", [
            "I;S01A;MADE1;1;1;20260101;20260101;20261231;3;12.5;100;12.5".split(";"),
            "I;S01A;MADE1;1;1;20270101;20270101;20271231;4;12.5;100;12.5".split(";"),
            "I;S01A;BOUGHT;1;1;20260101;20260101;20261231;3;4.2;100;4.2".split(";")])
        wb = Workbook()
        ws = wb.active
        ws.title = "Made products"
        ws.append(["Product", "Material (James Ryan's field)", "Labour and manufacturing used", "New standard"])
        ws.append(["MADE1", 10.0, 2.5, 12.5])
        wb.save(d / "SDI_labour_and_manufacturing.xlsx")
        c = build(d)
        got = [ln.split(";") for ln in (d / "YITC2_SDI.txt").read_text(encoding="latin-1").splitlines()]
        assert got[0] == "I;S01A;MADE1;1;1;20260101;20260101;20261231;3;10;2.5;100;10;2.5".split(";"), got[0]
        assert got[1][8:] == ["4", "10", "2.5", "100", "10", "2.5"], got[1]
        assert got[2] == "I;S01A;BOUGHT;1;1;20260101;20260101;20261231;3;4.2;0;100;4.2;0".split(";"), got[2]
        assert all(len(x) == len(FIELDS) for x in got) and c["lines split"] == 2, c
        assert (d / "YITC2_SDI.txt").read_bytes().endswith(b"\r\n")
        write(d / "YITC_SDI.txt", ["I;S01A;MADE1;1;1;20260101;20260101;20261231;3;99;100;99".split(";")])
        try:
            build(d)
        except SystemExit as e:
            assert "don't equal material + labour" in str(e), e
        else:
            raise AssertionError("a standard that isn't material + labour must STOP")
    print("yitc2: ALL PASS")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("set_dir", nargs="?")
    ap.add_argument("--suffix", default="_SDI")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args(argv)
    if a.test:
        return test()
    if not a.set_dir:
        ap.error("set_dir is required")
    for k, v in build(a.set_dir, a.suffix).items():
        print(f"   {k}: {v:,}" if isinstance(v, (int, float)) else f"   {k}: {v}")


if __name__ == "__main__":
    sys.exit(main())
