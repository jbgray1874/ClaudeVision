"""One estimate -> Sage X3 run, for the SDI Intelligence portal's Estimate → X3 page (20 Nov 2026).

    python est_run.py <estimate.xls|xlsx> <run_folder> [--products FILE] [--parent CODE] [--category FGML]
                      [--sheet-material CR4] [--rev-in-code] [--by NAME]

Writes into <run_folder>/out:
    <part>_ZSDIITM.txt / _YA00408BOM.txt / _ZSDIROU2.txt   the X3 load files (and their .xlsx)
    <part>_estimate_to_SageX3.xlsx                          the write-up workbook (est_workbook.py)
    <part>_CHECKS.xlsx                                      the converter's own check workbook
and <run_folder>/run.json - everything the page shows (no X3 product list in it).
With --publish (the portal passes EST_SHARE): a READY run's three load files and the write-up are also saved in
<publish>\<part>_<MIG|UAT>_<YYYY-MM-DD_HHMM>\ - K:\Operations\Reporting\SageEstimates, where they are loaded from (James,
20 Nov) - with run.json, so the page's Saved estimates list can reopen it. A NOT READY run isn't saved there: its
files mustn't be loaded. Nothing is ever overwritten.

The X3 product list: --products, else EST_PRODUCTS, else the newest products.json from the X3 pull
(X3_EXPORT_DIR, default %USERPROFILE%\\SDI_X3_exports) - the live list, refreshed daily with Live Orders.
Nothing is written to Sage X3. Exit 0 = ran (READY or NOT READY is in run.json), 1 = couldn't run (error in run.json).
"""
import argparse
import datetime as dt
import json
import os
import shutil
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "integration" / "x3_api"))
from x3_api import ENVS, exports_root  # noqa: E402  (22 Nov: SDI Mig / We are SDI)


def find_products(explicit=None, env="mig"):
    """The X3 product list of the environment the estimate is checked against (22 Nov): its newest products.json."""
    for p in (explicit, os.environ.get("EST_PRODUCTS") if env == "mig" else None):
        if p and Path(p).is_file():
            return Path(p)
    root = exports_root(env)
    cands = sorted(root.glob("*/products.json"), key=lambda p: p.stat().st_mtime) if root.exists() else []
    if not cands:
        raise SystemExit(f"No Sage X3 product list for {ENVS[env]['label']} yet: open Live Orders, choose "
                         f"{ENVS[env]['label']} at the top and press Regenerate (it pulls the product list), then run "
                         f"the estimate again")
    return cands[-1]


LIVE_MAX = 40          # codes asked of X3 live in one run - each is one small read


def live_lookup(codes, env):
    """Read-only: which of these codes Sage X3 has right now -> ({code: (category, description)}, error or "").

    2 Dec (Dave: part codes not matching the estimate's BOM, with errors): the pre-check's product list is read
    overnight (05:30) and at a Live Orders Regenerate, so a material set up by hand in X3 today - as Acuity asked for
    new base materials - was still "not a product in X3" when he pre-checked again. Only the codes the list doesn't
    have are asked, one small query each, with the filter forms x3_load.py already uses."""
    try:
        import x3_api
        import x3_load
        c = x3_api.for_env(x3_api.load_conf(), env)
    except (Exception, SystemExit) as e:                    # noqa: BLE001 - no settings: the list's answer stands
        return {}, f"no live check ({str(e)[:200] or e.__class__.__name__})"
    path, _, forms = x3_load.EXISTS["product"]
    found, err = {}, ""
    for code in list(dict.fromkeys(codes))[:LIVE_MAX]:
        lit = code.replace("\\", "\\\\").replace("'", "\\'")
        for form in forms:
            q = ("query { " + " { ".join(path) + f" {{ query(first: 5, filter: {json.dumps(form.format(c=lit))}) "
                 "{ edges { node { code productCategory { code } localizedDescription1 } } } " + "}" * len(path) + " }")
            # 2 Dec, first real run: one "}" too many here made every live check a GraphQL syntax error (Dave's
            # MISCMATL0014 was never asked). Balanced now, and test_live_query() checks it.
            try:
                d = x3_api.gql(c, q)
            except (Exception, SystemExit) as e:            # noqa: BLE001 - try the next form; keep the last reason
                err = str(e)[:200] or e.__class__.__name__
                continue
            for k in path + ["query", "edges"]:
                d = (d or {}).get(k) if isinstance(d, dict) else d
            for e in d or []:
                n = e.get("node") or {}
                if n.get("code") == code:
                    found[code] = ((n.get("productCategory") or {}).get("code") or "", n.get("localizedDescription1") or "")
            err = ""
            break
    return found, err


def test_live_query():
    """The live check's GraphQL text has balanced braces and the x3_load filter forms (no call to X3)."""
    import x3_api
    import x3_load
    sent = []
    x3_api.load_conf = lambda: {"endpoint": "X", "site": "https://t-trn.x.sagex3.com"}
    x3_api.gql = lambda c, q: sent.append(q) or {"x3MasterData": {"product": {"query": {"edges": [
        {"node": {"code": "MISCMATL0014", "productCategory": {"code": "RAWML"}, "localizedDescription1": "Misc"}}]}}}}
    found, err = live_lookup(["MISCMATL0014"], "uat")
    assert found == {"MISCMATL0014": ("RAWML", "Misc")} and not err, (found, err)
    assert all(q.count("{") == q.count("}") and q.count("(") == q.count(")") for q in sent), sent
    return sent[0]


def publish(out, names, folder, folder_user, code, env="mig"):
    """Copy a READY run's files into <folder>\<part>_<MIG|UAT>_<date>_<time>\ (seconds added if that minute is taken).
    The environment is in the name (22 Nov), so files checked against one X3 are never loaded into the other by hand."""
    import est_workbook
    now = dt.datetime.now()
    base = Path(folder)
    base.mkdir(parents=True, exist_ok=True)
    tag = ENVS[env]["tag"]
    name = f"{est_workbook.stem_of(code)}_{tag}_{now:%Y-%m-%d_%H%M}"
    if (base / name).exists():
        name = f"{est_workbook.stem_of(code)}_{tag}_{now:%Y-%m-%d_%H%M%S}"
    dest = base / name
    dest.mkdir()
    for n in names:
        shutil.copyfile(out / n, dest / n)
    shown = f"{folder_user.rstrip(chr(92))}\\{name}" if folder_user else str(dest)
    return {"folder": shown, "name": name, "files": names, "path": str(dest)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("estimate")
    ap.add_argument("run_folder")
    ap.add_argument("--products")
    ap.add_argument("--parent")
    ap.add_argument("--category", default="FGML")
    ap.add_argument("--sheet-material", default="CR4")
    ap.add_argument("--rev-in-code", action="store_true")
    ap.add_argument("--by", default="")
    ap.add_argument("--publish", default="", help="folder to save READY runs in (network path)")
    ap.add_argument("--publish-user", default="", help="the same folder as people see it (K:\\...)")
    ap.add_argument("--env", choices=sorted(ENVS), default="mig", help="mig = SDI Mig (test), uat = We are SDI (UAT)")
    a = ap.parse_args(argv)
    run = Path(a.run_folder)
    out = run / "out"
    info = dict(ok=False, started=dt.datetime.now().isoformat(timespec="seconds"), estimate=Path(a.estimate).name,
                by=a.by, options=dict(parent=a.parent or "", category=a.category, sheet_material=a.sheet_material,
                                      rev_in_code=a.rev_in_code), env=dict(key=a.env, **ENVS[a.env]))
    try:
        import est_to_x3
        import est_workbook
        products = find_products(a.products, a.env)
        info["products"] = dict(file=str(products), as_at=dt.datetime.fromtimestamp(products.stat().st_mtime)
                                .isoformat(timespec="minutes"))
        res = est_to_x3.build(a.estimate, out, products, a.parent or None, a.category, a.rev_in_code, a.sheet_material)
        if res.get("missing") and not a.products:          # not on the list: ask Sage X3 itself (2 Dec)
            found, err = live_lookup(res["missing"], a.env)
            info["live_check"] = dict(asked=res["missing"][:LIVE_MAX], found=sorted(found), error=err,
                                      at=dt.datetime.now().isoformat(timespec="seconds"))
            if found:                                       # build again with them, from a clean out folder
                shutil.rmtree(out, ignore_errors=True)
                res = est_to_x3.build(a.estimate, out, products, a.parent or None, a.category, a.rev_in_code,
                                      a.sheet_material, live=found)
            # a new parent is fine - and, 7 Dec, so are the new sub-parts an estimate makes
            still = [m for m in res.get("missing", []) if m not in found and m not in (res.get("parts") or [res["code"]])]
            if err and not found:
                res["checks"].append(["INFO", "X3 live check", "Couldn't ask Sage X3 directly about the codes that "
                                      "aren't on the product list", err])
            elif still:
                res["checks"].append(["INFO", "X3 live check", f"Asked Sage X3 directly: not there either - "
                                      f"{', '.join(still[:12])}" + (" ..." if len(still) > 12 else ""),
                                      f"the product list is as at {info['products']['as_at']}; X3 was asked at "
                                      f"{info['live_check']['at'][11:16]}"])
        d = res["detail"]
        book = out / f"{est_workbook.stem_of(res['code'])}_estimate_to_SageX3.xlsx"
        est_workbook.write(res, book)
        d.pop("x3", None)                                  # the whole product list: not for the page
        info.update(ok=True, code=res["code"], new=res["new"], ready=res["stop"] == 0, bom=res["bom"], ops=res["ops"],
                    stop=res["stop"], warn=res["warn"], checks=res["checks"], workbook=book.name,
                    load_files=d["load_files"], files=sorted(p.name for p in out.iterdir() if p.is_file()),
                    head={k: v for k, v in d["head"].items()}, existing=d.get("existing"),
                    bom_rows=d["bom_rows"], rou_rows=d["rou_rows"], itm_row=d["itm_row"],
                    # 7 Dec (Dave, DAVE5): an estimate that builds several parts - every product row (sub-parts first,
                    # the parent last) and what each part is. bom_rows / rou_rows hold every part's rows, as the files do
                    itm_rows=d.get("itm_rows") or [d["itm_row"]], parts=d.get("parts") or [], multi=bool(d.get("multi")),
                    cost_row=d.get("cost_row"), cost_rows=d.get("cost_rows") or [], cost_head=d.get("cost_head"),
                    new_materials=d.get("new_materials") or [],
                    sdi_drawing=d.get("sdi_drawing"),           # 6 Dec (Dave): the Part No. box / SDI drawing number
                    bom_read=[{k: v for k, v in b.items() if k != "sheet"} | ({"sheet": list(b["sheet"])} if b.get("sheet") else {})
                              for b in d["bom"]],
                    ops_read=d["ops"])
        if a.publish and info["ready"]:
            try:
                info["published"] = publish(out, [*d["load_files"], book.name], a.publish, a.publish_user, res["code"],
                                            a.env)
            except OSError as e:                               # the run stands; the page says it wasn't saved
                info["publish_error"] = f"Not saved to {a.publish_user or a.publish}: {e}"
    except (Exception, SystemExit) as e:                       # noqa: BLE001 - recorded for the page
        info["error"] = str(e) or e.__class__.__name__
        if isinstance(e, ModuleNotFoundError):
            info["error"] += (f' - install it for every account, in PowerShell as administrator:  "{sys.executable}" '
                              f'-s -m pip install {e.name}')
        info["trace"] = traceback.format_exc()[-1500:]
    info["finished"] = dt.datetime.now().isoformat(timespec="seconds")
    run.mkdir(parents=True, exist_ok=True)
    (run / "run.json").write_text(json.dumps(info, indent=1, default=str), encoding="utf-8")
    pub = info.get("published")
    if pub:                                    # the saved folder carries its own summary, so the page can reopen it
        try:                                   # from K: alone - "load up previously generated files" (James, 20 Nov)
            keep = {k: v for k, v in info.items() if k != "trace"}
            (Path(pub["path"]) / "run.json").write_text(json.dumps(keep, indent=1, default=str), encoding="utf-8")
        except OSError as e:
            info["publish_error"] = f"Files saved, but not the run summary: {e}"
            (run / "run.json").write_text(json.dumps(info, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: info.get(k) for k in ("ok", "code", "ready", "bom", "ops", "stop", "warn", "workbook", "error")},
                     default=str))
    return 0 if info["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
