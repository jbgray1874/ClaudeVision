"""Made-up lots: the stock file to send is the built file, and anything that differs from Access or the workbook stops it."""
import tempfile
from pathlib import Path

from openpyxl import Workbook, load_workbook

import ledger_send_files as f

LOTS = [("1", "AB-1", "AB/1", "5", "2.5", "KA06", "KA6", "01"), ("2", "CD2S", "CD2", "3", "0", "A001", "", "OS"),
        ("3", "EF3", "EF3*", "4", "1.25", "A001", "WELD", "01"), ("4", "GH4", "GH4", "1", "10", "B005", "B5", "01")]


def made(folder, lots=LOTS, book=None, access=None):
    row = lambda n, p, q, c, loc: ["19", "", "S01A", "20261231", p, "", n, p, "EA", q, "EA", q, c, "EA", q, "", "", loc, "A"]
    lines = [row(n, p, q, c, loc) for n, p, _, q, c, loc, _, _ in lots]
    (folder / "YA004SMR_guide_MAPPED_clean_run.txt").write_bytes("".join(";".join(r) + "\r\n" for r in lines).encode("cp850"))
    wb = Workbook()
    ws = wb.active
    ws.title = "Data with Headings"
    for r in [[f"F{i}" for i in range(19)], [f"Head {i}" for i in range(19)]] + [row(n, p, q, c, loc) for n, p, _, q, c, loc, _, _ in (book or lots)]:
        ws.append(r)
    wb.save(folder / "YA004SMR_guide_MAPPED_clean_run.xlsx")
    x = folder / "x.txt"
    x.write_text("".join("\t".join(["SMR", "19", "", "S01A", "20261031", "OPENING STOCK", "", n, a, "EA", q, "EA", q, c, "EA", q, "L", "", b, "A", wh, c, "0"]) + "\n"
                         for n, _, a, q, c, _, b, wh in (access or lots)), encoding="utf-8")
    return x


def stops(**k):
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        x = made(t, **k)
        try:
            f.build_stock(t, t, x)
        except SystemExit as e:
            return str(e).startswith("STOP")
    return False


def changed(i, col, v):
    return [tuple(v if (n, c) == (i, col) else y for c, y in enumerate(r)) for n, r in enumerate(LOTS)]


checks = {}
with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    (t / "o").mkdir()
    x = made(t)
    tot, moved, nobin = f.build_stock(t, t / "o", x)
    checks["load file is byte for byte the built one"] = (t / "o/YA004SMR_SDI.txt").read_bytes() == (t / "YA004SMR_guide_MAPPED_clean_run.txt").read_bytes()
    checks["totals"] = tot["Total"] == [4, 13.0, 27.5]
    checks["A001 lots, and how many have no bin"] = (moved, nobin) == (2, 1)
    wb = load_workbook(t / "o/YA004SMR_SDI.xlsx")
    checks["the three tabs"] = wb.sheetnames == ["Read me", "Data with Headings", "In A001 to move"]
    checks["Access's bin is shown"] = [r[7] for r in wb["In A001 to move"].iter_rows(min_row=2, values_only=True)] == [None, "WELD"]
checks["a changed quantity in the workbook stops it"] = stops(book=changed(0, 3, "6"))
checks["a changed quantity in Access stops it"] = stops(access=changed(3, 3, "2"))
checks["a different product in Access stops it"] = stops(access=changed(3, 2, "GH5"))
checks["a missing lot stops it"] = stops(access=LOTS[:3])
for k, ok in checks.items():
    print("PASS  " if ok else "FAIL  ", k)
print("ALL PASS" if all(checks.values()) else "FAILED")
raise SystemExit(0 if all(checks.values()) else 1)
