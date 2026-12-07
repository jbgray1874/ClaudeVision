"""2026 from Access for Regional Revenue Generation (James Ryan, 7 Dec 2026: "bring 2026 in from Access" - comparisons
with last year from day one). Turns the output of regional_revenue_history.sql (read-only, SSMS Results To File, tab
delimited) into access_history.json, which regional_revenue.py reads from the Sage X3 exports folder and classifies by
the same rules as Sage X3's lines (tags, UK sub-con marks and accounting codes applied live).

    python regional_revenue_history.py <results file> <out access_history.json> [--year 2026]

Prints what it read: lines, total, date range, works orders, purchase order lines, suppliers, and the CHECK grid (the
sales history view's lines for the year by its Period year flag), to compare with the Daily Sales report's Invoiced tab.
The output holds Sage X3 customer / supplier codes and supplier names: keep it on the PC / server, never in git.
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "migration" / "rebuild"))
from common import read_grids  # noqa: E402  (the migration's reader for SSMS Results To File)

COLS = {"LINES": ["date", "type", "ref", "cus", "part", "so", "net"], "WOS": ["wo", "part", "so"],
        "POS": ["po", "part", "sup", "date", "so", "wo"], "POA": ["part", "sup", "date"],
        "SUPPLIERS": ["sup", "country", "name"], "CHECK": ["period_year", "lines", "net"]}


def num(v):
    try:
        return float(str(v).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def convert(path, year):
    if not Path(path).is_file():
        near = sorted(Path(path).parent.glob("*.rpt"), key=lambda p: p.stat().st_mtime, reverse=True)[:5]
        raise SystemExit(f"No results file at {path}. SSMS makes it first: open regional_revenue_history.sql on "
                         "SDILive, Query > Results To > Results To File (tab delimited, as for the migration "
                         f"extracts), Execute, and save as {path}."
                         + ("\nThe .rpt files in that folder: " + ", ".join(p.name for p in near) if near else ""))
    grids, _ = read_grids(path)
    missing = [g for g in ("LINES", "WOS", "POS", "SUPPLIERS") if g not in grids]
    if missing:
        raise SystemExit(f"{path}: no {', '.join(missing)} grid - run all of regional_revenue_history.sql, Results To "
                         "File, tab delimited")
    rec = lambda g: [dict(zip(COLS[g], [c.strip() for c in r] + [""] * (len(COLS[g]) - len(r)))) for r in grids.get(g, [])]
    lines = [dict(x, net=round(num(x["net"]), 2)) for x in rec("LINES") if x["date"][:4] == str(year)]
    pos = rec("POS")
    seen = {(p["part"], p["sup"], p["date"]) for p in pos}
    pos += [dict(po="", so="", wo="", **x) for x in rec("POA") if (x["part"], x["sup"], x["date"]) not in seen]
    sups = rec("SUPPLIERS")
    out = {"schema": "sdi.regional_revenue_history/1", "year": year,
           "made": dt.datetime.now().isoformat(timespec="seconds"), "from": Path(path).name,
           "lines": lines, "wos": rec("WOS"), "pos": pos,
           "suppliers": {s["sup"].upper(): (s["country"] or "GB").upper() for s in sups if s["sup"]},
           "supplier_names": {s["sup"].upper(): s["name"] for s in sups if s["sup"] and s["name"]},
           "check": rec("CHECK")}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("results")
    ap.add_argument("out")
    ap.add_argument("--year", type=int, default=2026)
    a = ap.parse_args(argv)
    out = convert(a.results, a.year)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    L = out["lines"]
    print(f"{len(L):,} invoiced lines, £{sum(x['net'] for x in L):,.2f}, "
          f"{min((x['date'] for x in L), default='-')} to {max((x['date'] for x in L), default='-')}")
    print(f"{len(out['wos']):,} works orders for those sales orders; {len(out['pos']):,} purchase order lines; "
          f"{len(out['suppliers']):,} suppliers")
    for c in out["check"]:
        print(f"  sales history view, Period year {c['period_year']!r}: {c['lines']} lines, £{num(c['net']):,.2f}")
    print(f"-> {a.out}")


if __name__ == "__main__":
    main()
