"""Regional Revenue: which invoice lines a works order decided, and what sub-con work Sage X3 shows on works orders
(James Gray, 7 Dec: "can I check the works orders? Do we have any to check?"). Read-only: it reads the exports folder
the screen reads (no Sage X3 call, nothing written) and prints examples to look up in Sage X3.

    python regional_revenue_wo_check.py --exports C:\\ProgramData\\SDI\\LiveOrders\\X3_exports_UAT [--tags <revenue_tags.json>]

Without --tags it uses the sub-con ticks of the runs folder beside the exports (*_UAT\\revenue_tags.json).
Prints customer / supplier codes: keep the output on the PC / server, never in git.
"""
import argparse
import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import regional_revenue as rr  # noqa: E402
from prototype_orders import g, newest, rows_of  # noqa: E402

SHOW = 8                                            # examples per heading


def find_tags(exports):
    near = sorted(Path(exports).parent.glob("*_UAT/revenue_tags.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    return near[0] if near else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--exports", required=True, help="the We are SDI exports folder, e.g. ...\\X3_exports_UAT")
    ap.add_argument("--tags", default="")
    a = ap.parse_args(argv)
    root = Path(a.exports)
    tf = Path(a.tags) if a.tags else find_tags(root)
    tags = json.loads(tf.read_text(encoding="utf-8")) if tf and tf.exists() else {}
    marked = sorted(k[len(rr.SUP_MARK):] for k, v in tags.items()
                    if k.startswith(rr.SUP_MARK) and (v or {}).get("v") == "ukcon")
    board = rr.build(root, "uat", tags)
    C = {c: i for i, c in enumerate(board["cols"])}
    rows = board["rows"]
    print(f"Exports: {root}")
    print("Data days: " + ", ".join(f"{k} {v}" for k, v in board["meta"]["days"].items() if v))
    print(f"Sub-con ticks: {tf or 'none found'} -> {len(marked)} UK supplier(s) ticked" +
          (f": {', '.join(marked)}" if marked else " (so no line can be Sub-con UK yet)"))
    x3 = [r for r in rows if len(r) <= C.get("origin", 99) or r[C["origin"]] != "access"]
    print(f"\nSage X3 invoice lines: {len(x3):,}")

    def block(title, pick, cols):
        hit = [r for r in x3 if pick(r)]
        print(f"\n{title}: {len(hit):,} lines, £{sum(r[C['gbp']] for r in hit):,.2f}")
        for r in sorted(hit, key=lambda r: -abs(r[C["gbp"]]))[:SHOW]:
            print("   " + " | ".join(str(r[C[c]]) for c in cols))
        return hit

    base = ["invoice_date", "invoice", "sales_order", "product"]
    block("1. Made on a works order for this sales order (in-house)", lambda r: r[C["why"]] == "wo",
          base + ["evidence", "gbp"])
    block("2. Works order set aside: the product is FG_OUTSRC (follows its purchase order)",
          lambda r: "set aside" in str(r[C["evidence"]]), base + ["source", "evidence", "gbp"])
    block("3. Sub-con UK: a purchase order on the works order to a ticked UK supplier",
          lambda r: r[C["why"]] == "po_wo_subcon", base + ["supplier", "evidence", "gbp"])
    block("4. A purchase order raised for this sales order", lambda r: r[C["why"]] == "po_so",
          base + ["source", "supplier", "country", "evidence", "gbp"])

    po = rows_of(newest(root, "po_lines"))
    with_wo = [p for p in po if str(p.get("workInProgressOrderNumber") or "").strip()]
    with_so = [p for p in po if str(g(p, "salesOrder.id", "salesOrder") or "").strip()]
    print(f"\n5. Purchase order lines: {len(po):,}; with a work-in-progress number {len(with_wo):,}; "
          f"naming a sales order {len(with_so):,}"
          + ("" if any("workInProgressOrderNumber" in p for p in po) else " (works order field not read yet: Read fresh)"))
    wop = rows_of(newest(root, "wo_products"))
    wo_numbers = {str(g(r, "workOrder.number", "workOrder") or "").strip() for r in wop} - {""}
    # 7 Dec: on We are SDI the numbers read WPJ-..., the works orders MFG-... - so say what they are before trusting them
    pre = collections.Counter(str(p.get("workInProgressOrderNumber")).strip().split("-")[0] for p in with_wo)
    typ = collections.Counter(str(p.get("workOrderInProgressType")) for p in po)
    real = [p for p in with_wo if str(p.get("workInProgressOrderNumber")).strip() in wo_numbers]
    print("   Number starts: " + (", ".join(f"{k} x{v:,}" for k, v in pre.most_common(8)) or "-"))
    print("   'workOrderInProgressType' values: " + ", ".join(f"{k} x{v:,}" for k, v in typ.most_common(8)))
    print(f"   Of those numbers, a works order on wo_products (e.g. MFG-...): {len(real):,}")
    for p in (real or with_wo)[:SHOW]:
        print(f"   PO {g(p, 'purchaseOrder.id')} line {p.get('lineNumber')} | {p.get('workInProgressOrderNumber')} | "
              f"type {p.get('workOrderInProgressType')} | supplier {g(p, 'orderFromSupplier._id')} | {g(p, 'product.code')}")

    wo_so = {}
    for r in wop:
        w, s = str(g(r, "workOrder.number", "workOrder") or "").strip(), str(g(r, "salesOrder") or "").strip()
        if w:
            wo_so.setdefault(w, s)
    invoiced_so = {r[C["sales_order"]] for r in x3 if r[C["sales_order"]]}
    print(f"\n6. Works orders: {len(wo_so):,}; made for a sales order {sum(1 for s in wo_so.values() if s):,}; "
          f"of those, the sales order is invoiced {sum(1 for s in wo_so.values() if s and s in invoiced_so):,}")

    ops_f = newest(root, "wo_operations")
    ops = rows_of(ops_f)
    print(f"\n7. Works order operations: {len(ops):,}" + (f" ({ops_f.parent.name})" if ops_f else " (none read)"))
    if ops and not any(k in ops[0] for k in ("subcontract", "businessPartner.code")):
        print("   The sub-contract fields aren't in this file yet: press Read fresh on Regional Revenue (We are SDI)"
              " after the update, then run this again.")
    elif ops:
        vals = collections.Counter(str(o.get("subcontract")) for o in ops)
        print("   'subcontract' values: " + ", ".join(f"{k} x{v:,}" for k, v in vals.most_common()))
        sub = [o for o in ops if str(o.get("businessPartner.code") or "").strip()]
        sups = collections.Counter(str(o.get("businessPartner.code")).strip().upper() for o in sub)
        print(f"   With a supplier (business partner): {len(sub):,} operations on "
              f"{len({str(g(o, 'workOrder.number', 'workOrder')) for o in sub}):,} works orders; suppliers: "
              + (", ".join(f"{k} x{v}" + (" (ticked)" if k in marked else "") for k, v in sups.most_common(12))
                 or "none"))
        for o in sub[:SHOW]:
            w = str(g(o, "workOrder.number", "workOrder") or "").strip()
            so = wo_so.get(w, "")
            print(f"   WO {w} op {o.get('operationNumber')} | subcontract {o.get('subcontract')} | supplier "
                  f"{o.get('businessPartner.code')} | PO {o.get('purchaseOrder') or '-'} | sales order {so or '-'}"
                  + (" (invoiced)" if so in invoiced_so else ""))

    # 7 Dec: 2026 from Access - Access records the works order a PO was costed to (POR_COST_WO), so this is where real
    # works orders, and sub-con work on them, show before go-live; and the UK suppliers on those POs are the likely
    # sub-con suppliers for James Ryan to tick (open item: "suggest them from Access")
    acc = [r for r in rows if len(r) > C.get("origin", 99) and r[C["origin"]] == "access"]
    hf = newest(root, "access_history")
    print("\n8. 2026 from Access: " + (f"{len(acc):,} lines on the screen, £{sum(r[C['gbp']] for r in acc):,.2f} (from {hf})"
                                       if hf else "not loaded yet - no access_history.json in the exports folder"))
    if hf:
        n, v = collections.Counter(), collections.defaultdict(float)
        for r in acc:
            n[r[C["why"]]] += 1
            v[r[C["why"]]] += r[C["gbp"]]
        for k in ("wo", "po_wo_subcon", "po_so"):
            print(f"   {rr.REASONS.get(k, k)}: {n[k]:,} lines, £{v[k]:,.2f}")
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "migration" / "rebuild"))
        from common import product_code                    # the same code rule the screen uses for Access parts
        h = json.loads(hf.read_text(encoding="utf-8-sig"))
        ctry = {str(k).upper(): str(c or "GB").upper() for k, c in (h.get("suppliers") or {}).items()}
        names = {str(k).upper(): s for k, s in (h.get("supplier_names") or {}).items()}
        wo_of = {}
        for w in h.get("wos") or []:
            wo_of.setdefault((str(w.get("so") or "").strip(), product_code(str(w.get("part") or ""))), str(w.get("wo") or "").strip())
        on_wo = collections.defaultdict(set)
        for p in h.get("pos") or []:
            if str(p.get("wo") or "").strip() and str(p.get("sup") or "").strip():
                on_wo[str(p["wo"]).strip()].add(str(p["sup"]).strip().upper())
        tot = collections.defaultdict(lambda: [0.0, set()])
        for L in h.get("lines") or []:
            w = wo_of.get((str(L.get("so") or "").strip(), product_code(str(L.get("part") or ""))))
            for s in on_wo.get(w, ()):
                if ctry.get(s, "GB") == "GB":
                    tot[s][0] += float(L.get("net") or 0)
                    tot[s][1].add(w)
        print(f"   UK suppliers on purchase orders costed to the 2026 works orders that were invoiced ({len(tot)}) - "
              "likely sub-con, for James Ryan to tick on the UK suppliers tab:")
        for s, (val, ws) in sorted(tot.items(), key=lambda x: -x[1][0])[:30]:
            print(f"     {s} {names.get(s, '')} | {len(ws):,} works orders | £{val:,.2f} of 2026 sales"
                  + (" (ticked)" if s in marked else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
