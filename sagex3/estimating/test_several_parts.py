"""Several-part estimates (7 Dec, Dave's DAVE5): a made-up estimate in the template layout, with a parent part in the
PARENT PART box (A5, under its label) and two sub-parts named in column A, run through est_to_x3.build() and then loaded
into a FAKE Sage X3 (x3_load / x3_soap with X3's reads and the import replaced - nothing leaves this machine).

    python test_several_parts.py          (or pytest test_several_parts.py)

Made-up codes and values only: no customer, supplier or real part data.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

from openpyxl import Workbook

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "integration" / "x3_api"))


def _estimate(path, box=True):
    """The estimating template's blocks, found by their headings in column C (est_to_x3.template_blocks)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Estimate"
    if box:
        ws["A4"], ws["A5"] = "PARENT PART", "TESTP"
    ws["C4"], ws["D4"], ws["C5"], ws["D5"], ws["F5"], ws["G5"] = "Description", "TEST UNIT", "Drawing", 999, "Rev", "A"
    ws["C6"], ws["D6"], ws["F6"], ws["G6"] = "Quantity", 10, "Unit Cost", 123.45
    ws["C9"] = "Standard Materials"
    ws["C10"], ws["H10"], ws["K10"] = "Bill of Materials (Per Unit)", "Part code", "Qty Per Unit"
    std = [("TESTP", "SCREW", "TSCREW1", 4), ("TESTP", "", "TESTPSUB1", 2), ("TESTP", "", "TESTPSUB2", 1),
           ("TESTPSUB1", "RIVET", "TRIVET1", 6), ("", "DELIVERY", None, 0.25)]
    for i, (a, c, h, k) in enumerate(std, 11):
        ws[f"A{i}"], ws[f"C{i}"], ws[f"H{i}"], ws[f"K{i}"] = a or None, c or None, h, k
    ws["C20"] = "Wire"
    ws["C21"] = "Part Description"
    ws["C24"] = "Sheet Steel"
    ws["C25"], ws["E25"], ws["H25"], ws["I25"], ws["J25"], ws["K25"] = ("Part Description", "Qty Per Unit", "Gauge",
                                                                        "Sheet Length", "Sheet Width", "Qty Per Sheet")
    for i, (a, c) in enumerate([("TESTPSUB1", "SIDE PANEL"), ("TESTPSUB2", "DOOR")], 26):
        ws[f"A{i}"], ws[f"C{i}"], ws[f"E{i}"], ws[f"F{i}"], ws[f"G{i}"] = a, c, 1, 500, 400
        ws[f"H{i}"], ws[f"I{i}"], ws[f"J{i}"], ws[f"K{i}"] = 1.2, 2500, 1250, 10
    ws["C30"] = "Other Sheet Material"
    ws["C31"] = "Part Description"
    ws["C34"] = "Total Material Cost"
    ws["C36"] = "Labour"
    ws["C37"], ws["D37"], ws["H37"], ws["I37"] = "Operation", "Part Description", "Qty Per Unit", "Rate Per Hour"
    lab = [("TESTPSUB1", "Laser (Metal)", "SIDE PANEL - Laser", "LASM"), ("TESTPSUB1", "Fold", "SIDE PANEL - Fold", "FOLD"),
           ("TESTPSUB2", "Laser (Metal)", "DOOR ASSY - Laser", "LASM"), ("TESTP", "Assemble/pack (Metal)", "PACK", "PACM")]
    for i, (a, c, d, g) in enumerate(lab, 38):
        ws[f"A{i}"], ws[f"C{i}"], ws[f"D{i}"], ws[f"G{i}"], ws[f"H{i}"], ws[f"I{i}"], ws[f"L{i}"] = a, c, d, g, 1, 30, 5
    ws["C45"] = "Total Labour Cost"
    wb.save(path)
    return path


def _products(path):
    rows = [{"code": c, "productCategory.code": "RAW", "localizedDescription1": c} for c in ("TSCREW1", "TRIVET1")]
    rows.append({"code": "SHEETMETALT1", "productCategory.code": "RAW", "localizedDescription1": "SHEET",
                 "localizedDescription2": "2500 x 1250 x 1.2mm CR4", "localizedDescription3": ""})
    Path(path).write_text(json.dumps(rows))
    return path


def test_build_several_parts():
    import est_to_x3
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        r = est_to_x3.build(_estimate(t / "est.xlsx"), t / "out", _products(t / "p.json"))
        d = r["detail"]
        assert r["code"] == "TESTP" and r["parts"] == ["TESTPSUB1", "TESTPSUB2", "TESTP"], r["parts"]
        assert r["stop"] == 0, [c for c in r["checks"] if c[0] == "STOP"]
        bom = {p: [(x[8], x[10]) for x in d["bom_rows"] if x[0] == p] for p in r["parts"]}
        assert bom["TESTP"] == [("TSCREW1", 4), ("TESTPSUB1", 2), ("TESTPSUB2", 1)], bom["TESTP"]
        # 7 Dec (Dave): a sub-part's lines are per parent unit; TESTP uses 2 TESTPSUB1, so they're halved
        assert bom["TESTPSUB1"] == [("TRIVET1", 3), ("SHEETMETALT1", 0.05)], bom["TESTPSUB1"]
        assert bom["TESTPSUB2"] == [("SHEETMETALT1", 0.1)], bom["TESTPSUB2"]
        # 9 Dec (Marc / Dave, 8 Dec: no routes on phantoms): the PHANT sub-parts have no route; their labour is on the
        # parent's route, first, each description led by the sub-part's code, run times per PARENT unit
        ops = {p: [(x[6], x[7]) for x in d["rou_rows"] if x[0] == p] for p in r["parts"]}
        assert ops["TESTPSUB1"] == [] and ops["TESTPSUB2"] == [], ops
        assert [o[0] for o in ops["TESTP"]] == [5, 10, 15, 20], ops
        texts = [x[8] for x in d["rou_rows"] if x[0] == "TESTP"]
        assert texts[0].startswith("TESTPSUB1") and texts[2].startswith("TESTPSUB2") and not texts[3].startswith("TESTPSUB"), texts
        runs = [(x[9], x[10]) for x in d["rou_rows"] if x[0] == "TESTP"]
        assert runs[:3] == [(5, 2), (5, 2), (5, 2)], runs        # set-up kept; TESTPSUB1's halved run back x2
        assert all(x[3] == 2 for x in d["rou_rows"]), "use status 2 (available to use)"
        assert [x[1] for x in d["itm_rows"]] == r["parts"]
        assert [x[2] for x in d["itm_rows"]] == ["SIDE PANEL", "DOOR ASSY", "TEST UNIT"], d["itm_rows"]
        # 14 Dec (option B; Dave): Description 2 only continues a name - "Sub-part of" in 3, no drawing in any description
        assert d["itm_rows"][0][3] is None and d["itm_rows"][0][4] == "Sub-part of TESTP" and d["itm_rows"][2][3] is None
        assert not any("Drg" in str(v) for r_ in d["itm_rows"] for v in r_[2:5])
        assert d["cost_row"] and d["cost_row"][2] == "TESTP"                         # the parent's cost only
        assert any(c[0] == "WARN" and "DELIVERY" in c[2] for c in r["checks"])       # a cost, not a STOP
        assert "TESTPSUB1" not in [m for m in r["missing"] if m not in r["parts"]]
        assert est_to_x3.part_no_box(est_to_x3.open_estimate(t / "est.xlsx"))[1:] == ("A5", "TESTP")


def test_column_a_typo_stops():
    """DAVE6 (7 Dec): DAVESUB3 in column A, for DAVE4SUB3 - a near-miss code stops, naming the code it looks like."""
    import est_to_x3
    from openpyxl import load_workbook
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        f = _estimate(t / "est.xlsx")
        wb = load_workbook(f)
        wb["Estimate"]["A27"] = "TESTPSUBB2"                 # the DOOR sheet, mistyped
        wb.save(f)
        r = est_to_x3.build(f, t / "out", _products(t / "p.json"))
        stop = next(c for c in r["checks"] if c[0] == "STOP" and "did you mean TESTPSUB2" in c[2])
        # 7 Dec, DAVE8: it says where the estimate already uses the right code
        assert "row 27 says TESTPSUBB2, but the BOM names TESTPSUB2 (H" in stop[3], stop


def test_several_parts_need_a_parent():
    import est_to_x3
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        r = est_to_x3.build(_estimate(t / "est.xlsx", box=False), t / "out", _products(t / "p.json"))
        assert any(c[0] == "STOP" and "no parent part code" in c[2] for c in r["checks"]), r["checks"]
        r = est_to_x3.build(t / "est.xlsx", t / "out2", t / "p.json", parent="TESTP")   # typed on the page
        assert r["stop"] == 0 and r["parts"][-1] == "TESTP"


def test_load_several_parts_fake_x3():
    """Plan + load through the import templates into a fake X3: one import per template, sub-parts before the parent."""
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        os.environ["X3_LOAD_HISTORY"] = str(t / "hist.jsonl")
        import est_run
        est_run.live_lookup = lambda codes, env: ({}, "")
        assert est_run.main([str(_estimate(t / "est.xlsx")), str(t / "run"), "--products",
                             str(_products(t / "p.json")), "--env", "uat"]) == 0
        import x3_api
        import x3_load
        import x3_soap
        X3, imports = {"product": set(), "bom": {}, "route": {}}, []
        x3_load.exists = lambda c, w, code: code in X3["product"] if w == "product" else bool(X3[w].get(code))
        x3_soap.current = lambda c, w, part: dict(X3[w].get(part, {}))

        def imp(c, pool, template, lines):
            what = x3_soap.TEMPLATES[template][0]
            imports.append((template, [x3_soap.part_of(what, ln) for ln in lines]))
            for ln in lines:
                f = ln.split(";") + [""] * 12
                if what == "product":
                    X3["product"].add(f[1])
                elif what == "bom":
                    X3["bom"].setdefault(f[0], {})[f[7]] = (f[8], f[10])
                elif what == "route":
                    X3["route"].setdefault(f[0], {})[f[6]] = (f[7], f[9], f[10], f[8])
            return {"ok": True, "http": 200, "status": "1", "o_status": 1, "o_message": "", "messages": [], "raw": None}
        x3_soap.import_lines = imp
        x3_load.load_conf, x3_load.guard = (lambda *a: {}), (lambda c: c)
        x3_api.for_env = lambda conf, env: {"endpoint": x3_api.ENVS["uat"]["endpoint"], "site": "https://t-trn.x.sagex3.com"}
        x3_load.time.sleep = lambda s: None
        p = x3_load.plan(t / "run")
        assert p["ok"] and p["creates"] == 3 + 3 + 1 + 1, p    # products, BOMs, ONE route (the parent's), cost
        log = x3_load.load(t / "run", "testp")
        assert log["ok"], log.get("error")
        assert [i[0] for i in imports] == ["ZSDIITM", "YA004BOMP", "ZSDIROU2", "YITC"]
        assert list(dict.fromkeys(imports[0][1])) == ["TESTPSUB1", "TESTPSUB2", "TESTP"]
        assert set(X3["bom"]) == {"TESTPSUB1", "TESTPSUB2", "TESTP"} and set(X3["route"]) == {"TESTP"}
        assert len(X3["route"]["TESTP"]) == 4                  # the sub-parts' labour is on the parent's route


if __name__ == "__main__":
    for f in (test_build_several_parts, test_several_parts_need_a_parent, test_column_a_typo_stops,
              test_load_several_parts_fake_x3):
        f()
        print("ok", f.__name__)
