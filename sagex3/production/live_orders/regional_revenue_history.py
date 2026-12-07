"""2025 and 2026 from Access for Regional Revenue Generation (James Ryan, 7 Dec 2026: "bring 2026 in from Access" -
comparisons with last year from day one; James Gray, 7 Dec: "make the extract take both years", so 2026 compares with
2025 on the screen now). Turns the output of regional_revenue_history.sql (read-only, SSMS Results To File, tab
delimited) into access_history.json, which regional_revenue.py reads from the Sage X3 exports folder and classifies by
the same rules as Sage X3's lines (tags, UK sub-con marks and accounting codes applied live).

    python regional_revenue_history.py <results file> <out access_history.json> [--years 2025 2026] [--flag 2025=X]

The results file is either SSMS "Results To File" of regional_revenue_history.sql (a grid per kind), or - the plain
way - the one grid of regional_revenue_history_plain.sql saved with Save Results As > Text (Tab delimited).

Which lines: the sales history view's [Year], and its [Period year] flag - 'C' for the latest year (as the Daily Sales
report's Invoiced tab), and for an earlier year the one flag the view uses for it. If an earlier year has more than one
flag the converter stops and lists them with their lines and totals; say which is the invoiced sales with --flag
(never guessed). Prints what it read: lines, total and date range per year, works orders, purchase order lines,
suppliers, and the CHECK grid to compare with the Daily Sales report's Invoiced tab.
The output holds Sage X3 customer / supplier codes and supplier names: keep it on the PC / server, never in git.
"""
import argparse
import collections
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "migration" / "rebuild"))
from common import read_grids  # noqa: E402  (the migration's reader for SSMS Results To File)

COLS = {"LINES": ["date", "type", "ref", "cus", "part", "so", "net", "yr", "py"], "WOS": ["wo", "part", "so"],
        "POS": ["po", "part", "sup", "date", "so", "wo"], "POA": ["part", "sup", "date"],
        "SUPPLIERS": ["sup", "country", "name"], "CHECK": ["year", "period_year", "lines", "net"]}


def num(v):
    try:
        return float(str(v).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


_THIS = dt.date.today().year
EXPECT = {_THIS: "C", _THIS - 1: "L"}       # the sales history view's [Period year]: Current / Last, relative to today


def convert(path, years, flags=None):
    flags = dict(flags or {})
    if not Path(path).is_file():
        near = sorted(Path(path).parent.glob("*.rpt"), key=lambda p: p.stat().st_mtime, reverse=True)[:5]
        raise SystemExit(f"No results file at {path}. SSMS makes it first: paste regional_revenue_history_plain.sql "
                         "into SSMS, press F5, right-click the grid > Save Results As > Text (Tab delimited), and "
                         f"save it as {path}."
                         + ("\nThe .rpt files in that folder: " + ", ".join(p.name for p in near) if near else ""))
    grids, plain = read_grids(path)
    for block in plain:                  # 7 Dec: the plain SQL's one grid (every row labelled), saved from SSMS's grid
        for r in block:
            lab = r[0].strip()
            if lab in COLS and len(r) > 1:
                grids.setdefault(lab, []).append(r[1:])
    missing = [g for g in ("LINES", "WOS", "POS", "SUPPLIERS") if g not in grids]
    if missing:
        raise SystemExit(f"{path}: no {', '.join(missing)} grid - run all of regional_revenue_history.sql, Results To "
                         "File, tab delimited")
    rec = lambda g: [dict(zip(COLS[g], [c.strip() for c in r] + [""] * (len(COLS[g]) - len(r)))) for r in grids.get(g, [])]
    every = rec("LINES")
    lines, used = [], {}
    for y in sorted(years):
        mine = [x for x in every if (x["yr"] or x["date"][:4]) == str(y)]
        have = collections.Counter(x["py"] for x in mine)
        if str(y) in flags:
            flag = flags[str(y)]
        elif not mine or not any(have):              # an older results file (no flag column): the dates decide
            flag = None
        elif EXPECT.get(y) in have:                     # 7 Dec, seen in SDILive: 'C' this year (as the Daily Sales
            flag = EXPECT[y]                            # report), 'L' last year - 2025: 'L' 14,911 lines £37.48m,
                                                        # 'C' 2 lines £0.00. Relative to today, so it holds in January
        elif len(have) == 1:
            flag = next(iter(have))
        else:
            tot = collections.defaultdict(float)
            for x in mine:
                tot[x["py"]] += num(x["net"])
            raise SystemExit(f"{y}: the sales history view has more than one Period year flag - "
                             + "; ".join(f"'{k}' {have[k]:,} lines £{tot[k]:,.2f}" for k in sorted(have))
                             + f". Which is the invoiced sales? Run again with --flag {y}=<flag> (compare with the "
                             f"Daily Sales report for {y}).")
        keep = [x for x in mine if flag is None or x["py"] == flag]
        used[y] = (flag, len(keep), sorted(k for k in have if k != flag))
        lines += [{k: x[k] for k in COLS["LINES"][:7]} | {"net": round(num(x["net"]), 2)} for x in keep]
    pos = rec("POS")
    seen = {(p["part"], p["sup"], p["date"]) for p in pos}
    pos += [dict(po="", so="", wo="", **x) for x in rec("POA") if (x["part"], x["sup"], x["date"]) not in seen]
    sups = rec("SUPPLIERS")
    ys = sorted(years)
    out = {"schema": "sdi.regional_revenue_history/1", "year": f"{ys[0]}–{ys[-1]}" if len(ys) > 1 else ys[0],
           "years": ys, "flags": {str(y): u[0] for y, u in used.items()},
           "made": dt.datetime.now().isoformat(timespec="seconds"), "from": Path(path).name,
           "lines": lines, "wos": rec("WOS"), "pos": pos,
           "suppliers": {s["sup"].upper(): (s["country"] or "GB").upper() for s in sups if s["sup"]},
           "supplier_names": {s["sup"].upper(): s["name"] for s in sups if s["sup"] and s["name"]},
           "check": rec("CHECK")}
    return out, used


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("results")
    ap.add_argument("out")
    ap.add_argument("--years", type=int, nargs="+", default=[2025, 2026])
    ap.add_argument("--flag", action="append", default=[], help="YEAR=FLAG: the Period year flag to keep for a year")
    a = ap.parse_args(argv)
    flags = dict(f.split("=", 1) for f in a.flag)
    out, used = convert(a.results, a.years, flags)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    for y in sorted(a.years):
        L = [x for x in out["lines"] if x["date"][:4] == str(y)]
        flag, n, other = used[y]
        print(f"{y}: {n:,} invoiced lines, £{sum(x['net'] for x in L):,.2f}, "
              f"{min((x['date'] for x in L), default='-')} to {max((x['date'] for x in L), default='-')}"
              + (f" (Period year '{flag}'" + (f"; left out: {', '.join(repr(o) for o in other)}" if other else "") + ")"
                 if flag else ""))
    print(f"{len(out['wos']):,} works orders for those sales orders; {len(out['pos']):,} purchase order lines "
          f"({sum(1 for p in out['pos'] if p.get('wo')):,} costed to a works order); {len(out['suppliers']):,} suppliers")
    for c in out["check"]:
        print(f"  sales history view {c['year']}, Period year {c['period_year']!r}: {c['lines']} lines, £{num(c['net']):,.2f}")
    print(f"-> {a.out}")


if __name__ == "__main__":
    main()
