"""Read-only checks from the command line: are the connections working, and what does Sage X3 hold? 29 Nov 2026.

James, 29 Nov: "can we run from the command line the connection tests and that the boms, routes and products are
loaded or were there already? I can't check the database. we don't have direct access" - so these read X3 through
the same connections the portal uses. Nothing here writes anything to X3.

    python x3_verify.py connections [--env uat]
        Signs in with each connection and makes one small read: the Live Orders read-only connection, the Estimate
        loader connection, and the import web service (SOAP pool + AOWSIMPORT).
    python x3_verify.py part <PART> [--env uat]
        What X3 holds for one part now: the product, its product-sites, its BOM lines, its route operations.
    python x3_verify.py files <part code | folder | .txt files> [--env uat]
    python x3_verify.py stock <PART> [<PART> ...] [--env uat]
        X3's stock for these parts by site and status (in stock / allocated / available), and whether Live Orders can
        match the stock to the part code - for "why is this works order RED?".
        For an estimate's load files (an Estimate run or saved folder, or the .txt files themselves): is each of the
        product, BOM and route in X3, and is it the same as the file? - "loaded / already there / different / missing".

    python x3_verify.py descriptions [--env mig] [--dir <a pull's day folder>]
        14 Dec (James: "Product Descriptions have been updated, before Friday am they had not?"): what Sage X3's product
        descriptions look like now, from the newest products pull (x3_api.py pull products --env mig first): how many
        still carry the old rule's marks - Description 1 only repeating the group (e.g. STANDARD LINE), a name cut at
        30 with nothing run on - against the new rule's (a name run on into Description 2 / 3, the drawing number in
        Description 2). Read-only; prints counts and a few examples of each.

Settings: the same as the portal (X3_LOAD_CONFIG for the Estimate loader connection, x3_api.json for Live Orders).
Test environments only, like the loader. Nothing secret is printed.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import x3_api  # noqa: E402
import x3_load  # noqa: E402
import x3_soap  # noqa: E402

ONE_PRODUCT = "query { x3MasterData { product { query(first: 1) { edges { node { code } } } } } }"


def _ok(flag):
    return "OK  " if flag else "FAIL"


def _try_read(c):
    try:
        d = x3_api.gql(c, ONE_PRODUCT)
        edges = (((d or {}).get("x3MasterData") or {}).get("product") or {}).get("query", {}).get("edges")
        return edges is not None, "read one product" if edges is not None else f"unexpected answer: {str(d)[:150]}"
    except SystemExit as e:
        return False, x3_api.redact(str(e))[:300]
    except Exception as e:                                   # noqa: BLE001 - report, don't crash a check
        return False, f"{type(e).__name__}: {x3_api.redact(str(e))[:250]}"


def connections(a):
    print(f"Sage X3 connections - {x3_api.ENVS[a.env]['label']} ({x3_api.ENVS[a.env]['endpoint']}). Read-only checks.\n")
    results = []
    # 1. Live Orders: the read-only connection. The portal keeps its settings next to the loader's
    #    (C:\ProgramData\SDI\x3_api.json, set by X3_API_CONFIG in the portal's .env); a PowerShell window doesn't
    #    have that variable, so look there too (29 Nov: the check looked in the admin's own folder and said FAIL).
    try:
        if not os.environ.get("X3_API_CONFIG") and not x3_api.CONF.exists():
            alt = x3_load.CONF.parent / "x3_api.json"
            if alt.exists():
                x3_api.CONF = alt
        print(f"  (Live Orders settings: {x3_api.CONF})")
        c = x3_api.for_env(x3_api.load_conf(), a.env)
        ok, why = _try_read(c)
        print(f"  {_ok(ok)}  Live Orders connection (read-only), as {c.get('user')}: {why}")
    except SystemExit as e:
        ok = False
        print(f"  FAIL  Live Orders connection: {e}")
    results.append(ok)
    # 2. Estimate loader: its connection reads too (it checks what X3 has before writing)
    try:
        c = x3_load.guard(x3_api.for_env(x3_load.load_conf(), a.env))
        ok, why = _try_read(c)
        print(f"  {_ok(ok)}  Estimate loader connection, as {c.get('user')}: {why}")
        if a.env == "live":
            d = x3_load.writes_from(c)
            print(f"  --    Writing to live: {'starts ' + d if d else 'switched off'}")
    except SystemExit as e:
        ok, c = False, None
        print(f"  FAIL  Estimate loader connection: {e}")
    results.append(ok)
    # 3. The import web service: pool + AOWSIMPORT (asks it to describe itself - imports nothing)
    pool = x3_soap.pool_for(c) if c else None
    if not pool:
        print(f"  --    Import web service: no SOAP pool for this environment (BOMs and routes are imported by hand here)")
    else:
        try:
            code, _, text = x3_soap.call(c, "getDescription", pool, "AOWSIMPORT")
            p = x3_soap.parse(text)
            ok = code == 200 and p["status"] == "1"
            why = "AOWSIMPORT answered (published, pool running)" if ok else \
                f"HTTP {code}, status {p['status']}: " + "; ".join(m for _, m in p["messages"])[:300]
        except SystemExit as e:
            ok, why = False, str(e)
        print(f"  {_ok(ok)}  Import web service, pool {pool}: {why}")
        results.append(ok)
    print("\nAll connections working." if all(results) else "\nSomething isn't working - send Claude this output (no secret in it).")
    return 0 if all(results) else 1


def _rows(c, path, flt_forms, sel, code):
    lit = code.replace("\\", "\\\\").replace("'", "\\'")
    for form in flt_forms:
        q = ("query { " + " { ".join(path) + f" {{ query(first: 500, filter: {json.dumps(form.format(c=lit))}) "
             f"{{ edges {{ node {{ {sel} }} }} }} " + "}" * len(path) + " }")
        try:
            d = x3_api.gql(c, q)
        except SystemExit:
            continue
        for p in path + ["query", "edges"]:
            d = (d or {}).get(p) if isinstance(d, dict) else d
        return [e.get("node") or {} for e in d or []]
    return None


def product_sites(c, code):
    """The product's product-sites, if X3's API lets us read them (field names tried in turn)."""
    for sel in ("product { code } stockSite { code }", "product { code } site { code }"):
        rows = _rows(c, ["x3MasterData", "productSite"], ["{{product: {{code: '{c}'}}}}", "{{product: '{c}'}}"], sel, code)
        if rows is not None:
            return sorted({((r.get("stockSite") or r.get("site") or {}).get("code") or "?") for r in rows
                           if ((r.get("product") or {}).get("code")) == code})
    return None


def part(a):
    c = x3_load.guard(x3_api.for_env(x3_load.load_conf(), a.env))
    code = a.part.strip()
    print(f"What Sage X3 ({x3_api.ENVS[a.env]['label']}) holds for {code} now - read-only\n")
    prod = _rows(c, ["x3MasterData", "product"], x3_load.EXISTS["product"][2],
                 "code localizedDescription1 productCategory { code } productStatus isManufactured", code)
    prod = [p for p in (prod or []) if p.get("code") == code] if prod is not None else None
    if prod is None:
        print("PRODUCT   couldn't read")
    elif not prod:
        print("PRODUCT   not in X3")
    else:
        p = prod[0]
        print(f"PRODUCT   in X3: {p.get('localizedDescription1') or ''} - category {(p.get('productCategory') or {}).get('code')}"
              f", status {p.get('productStatus')}, manufactured {p.get('isManufactured')}")
        sites = product_sites(c, code)
        print("          product-sites: " + ("couldn't read them through the API - check in X3 (Product-sites)" if sites is None
                                           else ", ".join(sites) if sites else "NONE - works orders and routes need one"))
    for what, label in (("bom", "BOM"), ("route", "ROUTE")):
        now = x3_soap.current(c, what, code)
        if now is None:
            print(f"\n{label:<9} couldn't read")
            continue
        if not now:
            print(f"\n{label:<9} not in X3")
            continue
        n = len(now)
        print(f"\n{label:<9} in X3: {n} {'line' if what == 'bom' else 'operation'}{'' if n == 1 else 's'}")
        for k in sorted(now, key=lambda k: int(k) if str(k).isdigit() else 0):
            v = now[k]
            print(f"   line {k:>4}: {v[0]} x {v[1]}" if what == "bom"
                  else f"   op {k:>4}: {v[0]}  set-up {v[1]}  run {v[2]}  {v[3]}")
    return 0


SAVED_ROOTS = [os.getenv("EST_SHARE", r"\\sdi-dc01\shareddata$\Shared\Operations\Reporting\SageEstimates"),
               os.getenv("EST_SHARE_USER", r"K:\Operations\Reporting\SageEstimates")]


def latest_saved(code, env):
    """The newest saved folder for a part in SageEstimates: <part>_<MIG|UAT>_<date>_<time> (est_run.publish)."""
    stem = re.sub(r"[^\w\-]+", "_", code)
    tag = x3_api.ENVS[env]["tag"]
    for root in SAVED_ROOTS:
        r = Path(root)
        try:
            if not r.is_dir():
                continue
            hits = [d for d in r.iterdir() if d.is_dir() and d.name.upper().startswith(f"{stem}_{tag}_".upper())]
        except OSError:
            continue
        if hits:
            return max(hits, key=lambda d: d.name), len(hits)
    return None, 0


STOCK_SELS = ["stockSite { code } product { code _id } lot location { code } status { code } quantityInStockUnit "
              "allocatedQuantity availableQuantity",
              "stockSite { code } product { _id } lot location { code } status { code } quantityInStockUnit "
              "allocatedQuantity availableQuantity"]


def stock(a):
    """29 Nov ("most orders red"): what X3's stock holds for these parts - and whether Live Orders can match it.
    Live Orders keeps status A (or blank) and needs the stock's part code to equal the code on the BOM / order lines."""
    c = x3_load.guard(x3_api.for_env(x3_load.load_conf(), a.env))
    print(f"Sage X3 stock ({x3_api.ENVS[a.env]['label']}) - read-only\n")
    worst = 0
    for code in a.parts:
        rows, sel_used = None, None
        for sel in STOCK_SELS:
            rows = _rows(c, ["x3StockData", "stock"], ["{{product: {{code: '{c}'}}}}", "{{product: '{c}'}}",
                                                      "{{product: {{_id: '{c}'}}}}"], sel, code)
            if rows is not None:
                sel_used = sel
                break
        if rows is None:
            print(f"{code}: couldn't read X3's stock")
            worst = 2
            continue
        has_code = "code _id" in sel_used
        # X3 filtered on the part, so the rows are its stock; where the part code itself can be read, check it
        mine = [r for r in rows if (r.get("product") or {}).get("code") == code] if has_code else rows
        if not mine:
            print(f"{code}: NO STOCK in X3" + (f" ({len(rows)} line(s) came back for other parts)" if rows else ""))
            worst = max(worst, 1)
            continue
        tot = {}
        for r in mine:
            k = ((r.get("stockSite") or {}).get("code"), (r.get("status") or {}).get("code"))
            q = tot.setdefault(k, [0.0, 0.0, 0.0, 0])
            for i, f in enumerate(("quantityInStockUnit", "allocatedQuantity", "availableQuantity")):
                try:
                    q[i] += float(r.get(f) or 0)
                except (TypeError, ValueError):
                    pass
            q[3] += 1
        ids = sorted({(r.get("product") or {}).get("_id") for r in mine} - {None})
        codes = sorted({(r.get("product") or {}).get("code") for r in mine} - {None})
        # Live Orders takes the part before a "|" (X3 sends the product-site id "PART|SITE"; fixed 29 Nov)
        match = (code in codes) if has_code else any(str(i).split("|")[0] == code for i in ids)
        print(f"{code}: {len(mine)} stock line(s). Part code as X3 sends it: "
              + (f"code {', '.join(codes)}; " if has_code else "(code not readable here) ")
              + f"internal id {', '.join(map(str, ids)) or '-'} -> Live Orders "
              + ("CAN match it" + (" (part code before the |)" if any("|" in str(i) for i in ids) else "") if match
                 else "CAN'T match it (it would see 0 stock)"))
        for (site, sta), (q, al, av, n) in sorted(tot.items(), key=lambda x: str(x[0])):
            kept = sta in ("A", "", None)
            print(f"     site {site}  status {sta or '-'}: {q:g} in stock, {al:g} allocated, {av:g} available ({n} line(s))"
                  + ("" if kept else "  <- not status A: Live Orders doesn't count it"))
        worst = max(worst, 0 if match else 1)
    print("\nNothing was sent to X3.")
    return worst


def _find_files(items, env="uat"):
    """{template: path} from a folder (an Estimate run / saved folder), the .txt files themselves, or a part code
    (then the newest saved folder for it in SageEstimates, for this environment)."""
    paths = []
    for it in items:
        p = Path(it)
        if not p.exists() and not p.suffix and not any(ch in it for ch in "\\/:"):
            d, n = latest_saved(it, env)
            if d:
                print(f"Part {it}: newest of {n} saved folder(s) for {x3_api.ENVS[env]['label']}: {d}\n")
                p = d
            else:
                print(f"Part {it}: no saved folder for {x3_api.ENVS[env]['label']} in {' or '.join(SAVED_ROOTS)}")
                continue
        paths += sorted(p.glob("*.txt")) if p.is_dir() else [p]
    out = {}
    for p in paths:
        for tpl, (_, stem) in x3_soap.TEMPLATES.items():
            if p.name.upper().endswith(f"_{stem}.TXT"):
                out[tpl] = p
    return out, [p for p in paths if not p.exists()]


def files(a):
    c = x3_load.guard(x3_api.for_env(x3_load.load_conf(), a.env))
    found, missing = _find_files(a.items, a.env)
    for m in missing:
        print(f"Not found: {m}  (the files are in the part's saved folder in K:\\Operations\\Reporting\\SageEstimates)")
    if not found:
        print("No product / BOM / route load files found (..._ZSDIITM.txt, ..._YA00408BOM.txt, ..._ZSDIROU2.txt).")
        return 1
    print(f"Estimate load files compared with Sage X3 ({x3_api.ENVS[a.env]['label']}) now - read-only\n")
    worst = 0
    for tpl in x3_soap.TEMPLATES:                            # product, BOM, route - in load order
        if tpl not in found:
            continue
        what = x3_soap.TEMPLATES[tpl][0]
        P = x3_soap.prepare(c, tpl, x3_soap.file_lines(found[tpl]), product_coming=True)
        lab = {"product": "PRODUCT", "bom": "BOM", "route": "ROUTE"}[what]
        if P["action"] == "stop":
            print(f"{lab:<8} {P.get('part', '')}: couldn't check - {'; '.join(P['stops'])}")
            worst = max(worst, 2)
            continue
        if what == "product":
            print(f"{lab:<8} {P['part']}: " + ("IN X3" if P["has_it"] else "NOT IN X3 - Publish would create it"))
            worst = max(worst, 0 if P["has_it"] else 1)
            continue
        if not P["has_it"]:
            print(f"{lab:<8} {P['part']}: NOT IN X3 - Publish would create it ({len(P['lines'])} lines)")
            worst = max(worst, 1)
        elif not P["diff"]:
            n = len(P["lines"])
            print(f"{lab:<8} {P['part']}: IN X3, THE SAME as the file ({n} {'line' if what == 'bom' else 'operation'}{'' if n == 1 else 's'})")
        else:
            print(f"{lab:<8} {P['part']}: IN X3, DIFFERENT from the file - {len(P['diff'])} difference(s):")
            for d in P["diff"]:
                print("            " + d)
            for g in P["gone"]:
                print(f"            (in X3, not in the estimate: {g})")
            worst = max(worst, 1)
    print("\nNothing was sent to X3.")
    return worst


def _norm(v):
    return " ".join(str(v or "").upper().split())


def descriptions(a):
    root = Path(a.dir) if a.dir else None
    if root is None:
        base = x3_api.exports_root(a.env)
        days = sorted((d for d in base.glob("*") if (d / "products.json").exists()), key=lambda d: d.name)
        if not days:
            print(f"No products pull in {base} - run: x3_api.py pull products --env {a.env}")
            return 1
        root = days[-1]
    rows = json.loads((root / "products.json").read_text(encoding="utf-8-sig"))
    rows = rows if isinstance(rows, list) else rows.get("rows", [])
    groups = {"STANDARD LINE", "PRICE EACH"}
    old_group, cut30, drawing, ok = [], [], [], 0
    for r in rows:
        code = str(r.get("code") or "")
        d1, d2, d3 = (str(r.get(f"localizedDescription{i}") or "") for i in (1, 2, 3))
        n1, n2 = _norm(d1), _norm(d2)
        if n1 and (n1 == n2 or n1 in groups or any(n1.endswith(" " + g) and n1.startswith("BOM-") for g in groups)):
            old_group.append((code, d1, d2, d3))
        elif len(d1) == 30 and d1[-1:].isalnum() and (not n2 or n2 in groups or n2.startswith("DRG ")):
            cut30.append((code, d1, d2, d3))      # a name cut mid-word at 30 and nothing after it: the new rule never leaves that
        else:
            ok += 1
        if n2.startswith("DRG "):
            drawing.append((code, d1, d2, d3))
    print(f"Sage X3 {x3_api.ENVS.get(a.env, {}).get('label', a.env)} - products read {root.name} ({root}): {len(rows):,}")
    for title, lst, what in (
            ("OLD RULE - Description 1 only repeats the group (e.g. STANDARD LINE)", old_group,
             "the new build puts the name in Description 1 (Sue, CSQ-51)"),
            ("OLD RULE - name cut at 30, nothing run on", cut30, "the new build runs the name on into Description 2 / 3"),
            ("NEW RULE - drawing number in Description 2", drawing, "the drawing rule is in (Live Orders reads it)")):
        print(f"\n{title}: {len(lst):,}  ({what})")
        for code, d1, d2, d3 in lst[:5]:
            print(f"   {code:<22} 1: {d1!r:34} 2: {d2!r:34} 3: {d3!r}")
    marks = len(old_group) + len(cut30)
    verdict = (f"UPDATED - none of the old rule's marks are left ({ok:,} products read clean)" if not marks
               else f"NOT UPDATED - {marks:,} products still carry the old rule's descriptions" if not drawing
               else f"PART UPDATED - the drawing rule is in, but {marks:,} products still carry the old descriptions")
    print(f"\nVerdict: {verdict}.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("connections", "part", "files", "stock", "descriptions"):
        s = sub.add_parser(name)
        s.add_argument("--env", choices=("live", "mig", "uat"), default="uat", help="mig = SDI Mig, uat = We are SDI, "
                                                                                    "live = the live server")
        if name == "part":
            s.add_argument("part", help="the part code")
        if name == "stock":
            s.add_argument("parts", nargs="+", help="part codes - e.g. components of a works order that shows RED")
        if name == "descriptions":
            s.add_argument("--dir", help="a pull's day folder (default: the newest with products.json)")
        if name == "files":
            s.add_argument("items", nargs="+", help="a part code (its newest saved folder), an Estimate run / saved folder, "
                                                    "or the .txt load files")
    a = ap.parse_args(argv)
    if a.env == "live":                                      # 23 Dec: only once live has its own settings
        alt = x3_load.CONF.parent / "x3_api.json"
        if not os.environ.get("X3_API_CONFIG") and not x3_api.live_file().exists() and x3_api.live_file(alt).exists():
            x3_api.CONF = alt
        if not x3_api.add_live():
            try:
                x3_api.live_settings()
            except SystemExit as e:
                print(e)
            return 1
    return {"connections": connections, "part": part, "files": files, "stock": stock,
            "descriptions": descriptions}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
