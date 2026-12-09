"""A product's full name onto Sage X3, so it reaches the order line and the paperwork. Written 9 Dec 2026.

Sue (CSQ-51): names over 30 characters, with the customer's article number and EAN, must show in full. Sage X3 copies only
the product's Description 1 (30 characters) onto a sales order line (James: "order isn't fixed then is it? ... needs fixed").
So each long-named product gets:
  * its full name in the product's SALES TEXT (productSalesText), which Sage X3 copies onto each new sales order line as
    the line text, and
  * its EAN in the product's own EAN field (globalTradeItemNumber), Sue's "one for Barcode EAN number".
Both field names come from Sage X3's own schema (x3_load.py create-fields, 9 Dec: x3MasterData.product.update takes
productSalesText { value } and globalTradeItemNumber) - not guessed.

The list comes from the product build: out/ZSDIITM_product_texts.csv (product, sales_text, ean) - one row per product
whose name runs on past Description 1 (rebuild/products.py, 9 Dec).

    python x3_product_text.py plan  <texts.csv> --env mig [--only CODE,CODE] [--limit N]
    python x3_product_text.py apply <texts.csv> --env mig --confirm <number to write> [--only ...] [--limit N] [--by NAME]
    [--fields text|ean|both]   one field at a time, to find which one Sage X3 objects to (default both)

Safety, in the code (not settings):
  * Test environments only: x3_load.guard (the -trn site; SDI Mig or We are SDI). We are SDI is refused from go-live
    day (GO_LIVE) - production live data is never changed from here (James: "under any circumstances").
  * One mutation only: x3MasterData { product { update } }. data holds the product's key, code (ITMREF -> code in
    Sage X3's schema), and only productSalesText and globalTradeItemNumber - checked before anything is sent.
    First test, 9 Dec 19:30: with the _id argument alone Sage X3 answered "Product: Record not found: {}" (nothing
    changed) - it finds the product by the key in data. So the key goes in data, sent without _id first; only if
    Sage X3 again answers "Record not found" (nothing changed) is the same data sent once more with _id as well.
  * Sage X3 is read first (plan): a product already right is skipped; a sales text or EAN that someone has put in and
    that differs is never overwritten - it is listed instead. A product Sage X3 hasn't got is listed, never created.
  * An EAN goes only with a correct check digit (worked out in the product build).
  * apply needs --confirm with the number of products it will write; it stops at the first refusal (nothing retried,
    apart from the one "Record not found" key shape above) and logs every call - who, when, what was sent, Sage X3's
    answer - to product_text_log.jsonl beside the csv. Afterwards it reads Sage X3 again and says how many now match.
"""
import argparse
import csv
import datetime as dt
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import x3_api  # noqa: E402
import x3_load  # noqa: E402

GO_LIVE = dt.date(2027, 1, 4)
FIELDS = ("productSalesText", "globalTradeItemNumber")
UPDATES = (("by code", "mutation($data: Product_Input) { x3MasterData { product { update(data: $data) { code } } } }"),
           ("by code and _id", "mutation($id: ID, $data: Product_Input) { x3MasterData { product { "
                               "update(_id: $id, data: $data) { code } } } }"))
PAGE = 500


def connect(env):
    c = x3_load.guard(x3_api.for_env(x3_load.load_conf(), env))
    if env == "uat" and dt.date.today() >= GO_LIVE:
        raise SystemExit(f"Refused: We are SDI is live from {GO_LIVE:%d %b %Y} - product texts are written before go-live only")
    return c


def read_list(path, only=(), limit=0):
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            x = (r.get("product") or "").strip()
            if x and (not only or x in only):
                rows.append({"product": x, "sales_text": " ".join((r.get("sales_text") or "").split()),
                             "ean": (r.get("ean") or "").strip()})
    return rows[:limit] if limit else rows


def read_x3(c, codes):
    """Each product's _id, sales text and EAN as Sage X3 holds them now (read-only, paged)."""
    want, got, after = set(codes), {}, None
    q = ("query($after: String) { x3MasterData { product { query(first: %d, after: $after) { edges { node { _id code "
         "productSalesText { value } globalTradeItemNumber } } pageInfo { endCursor hasNextPage } } } } }" % PAGE)
    while True:
        d = x3_api.gql(c, q, {"after": after})["x3MasterData"]["product"]["query"]
        for e in d["edges"]:
            n = e["node"]
            if n.get("code") in want:
                got[n["code"]] = {"_id": n.get("_id"), "text": " ".join(((n.get("productSalesText") or {}).get("value")
                                                                           or "").split()),
                                  "ean": (n.get("globalTradeItemNumber") or "").strip()}
        if not d["pageInfo"]["hasNextPage"] or len(got) == len(want):
            return got
        after = d["pageInfo"]["endCursor"]


def plan(c, rows, fields=FIELDS):
    x3 = read_x3(c, [r["product"] for r in rows])
    out = {"write": [], "right": [], "kept": [], "missing": []}
    for r in rows:
        p = x3.get(r["product"])
        if not p:
            out["missing"].append(r["product"])
            continue
        data, kept = {}, []
        if "productSalesText" in fields and r["sales_text"] and p["text"] != r["sales_text"]:
            (kept.append(f"sales text in Sage X3: {p['text'][:60]}") if p["text"] else
             data.__setitem__("productSalesText", {"value": r["sales_text"]}))
        if "globalTradeItemNumber" in fields and r["ean"] and p["ean"] != r["ean"]:
            (kept.append(f"EAN in Sage X3: {p['ean']}") if p["ean"] else data.__setitem__("globalTradeItemNumber", r["ean"]))
        if kept:
            out["kept"].append({"product": r["product"], "why": "; ".join(kept)})
        if data:
            out["write"].append({"product": r["product"], "_id": p["_id"], "data": data})
        elif not kept:
            out["right"].append(r["product"])
    return out


def _post(c, query, variables):
    x3_load.guard(c)
    url = c["site"] + c.get("graphql_path", x3_api.GRAPHQL_PATHS[0])
    h = x3_api.headers(c, endpoint_header=c.get("endpoint_header", True))
    h["User-Agent"] = "sdi-x3-product-text/1"
    code, text = x3_api.http("POST", url, h, {"query": query, "variables": variables}, timeout=120)   # no retry
    try:
        out = json.loads(text)
    except ValueError:
        return False, f"Sage X3 answered {code}: {x3_api.redact(text)[:300]}"
    if code != 200 or out.get("errors"):
        return False, f"Sage X3 answered {code}: {json.dumps(out.get('errors') or out)[:800]}"
    return True, out.get("data")


def send(c, rec):
    """[(shape, ok, answer)] - the key (code) in data; a second shape only after "Record not found" (nothing changed)."""
    data = rec["data"]
    if not data or set(data) - set(FIELDS):
        raise SystemExit(f"Refused: only {', '.join(FIELDS)} can be written ({sorted(data)})")
    data = {"code": rec["product"], **data}
    tries = []
    for shape, query in UPDATES:
        if shape == "by code and _id" and not rec.get("_id"):
            break
        ok, ans = _post(c, query, {"data": data} if shape == "by code" else {"id": rec["_id"], "data": data})
        tries.append((shape, ok, ans))
        if ok or "Record not found" not in str(ans):
            break
    return tries


def show(p, env):
    print(f"{x3_api.ENVS[env]['label']}: {len(p['write'])} to write, {len(p['right'])} already right, "
          f"{len(p['kept'])} with other text kept (not overwritten), {len(p['missing'])} not in Sage X3")
    for r in p["write"][:5]:
        print("  write", r["product"], json.dumps(r["data"])[:150])
    for r in p["kept"][:5]:
        print("  kept ", r["product"], r["why"])
    if p["missing"]:
        print("  not in Sage X3:", ", ".join(p["missing"][:10]))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", choices=("plan", "apply"))
    ap.add_argument("texts")
    ap.add_argument("--env", choices=("mig", "uat"), required=True)
    ap.add_argument("--only", default="", help="product codes, comma-separated (a first test on one product)")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--confirm", type=int, help="apply: the number of products the plan says it will write")
    ap.add_argument("--by", default="")
    ap.add_argument("--fields", choices=("both", "text", "ean"), default="both")
    a = ap.parse_args()
    fields = {"both": FIELDS, "text": ("productSalesText",), "ean": ("globalTradeItemNumber",)}[a.fields]
    c = connect(a.env)
    rows = read_list(a.texts, {x.strip() for x in a.only.split(",") if x.strip()}, a.limit)
    p = plan(c, rows, fields)
    show(p, a.env)
    if a.action == "plan":
        return
    if a.confirm != len(p["write"]):
        raise SystemExit(f"Not written: add --confirm {len(p['write'])} (the number to write) to go ahead")
    log = Path(a.texts).with_name("product_text_log.jsonl")
    done, shape = 0, ""
    for rec in p["write"]:
        tries = send(c, rec)
        with open(log, "a", encoding="utf-8") as f:
            for how, ok, ans in tries:
                f.write(json.dumps({"when": dt.datetime.now().isoformat(timespec="seconds"), "by": a.by, "env": a.env,
                                    "product": rec["product"], "how": how, "sent": rec["data"], "ok": ok,
                                    "answer": ans}, default=str) + "\n")
        how, ok, ans = tries[-1]
        if not ok:
            raise SystemExit(f"Stopped at {rec['product']} after {done} written ({how}): {ans}")
        if not shape:
            shape = how
            print(f"   Sage X3 took the update {how}")
        done += 1
        if done % 100 == 0:
            print(f"   {done} written")
    print(f"Written: {done} products in {x3_api.ENVS[a.env]['label']}. Log: {log}")
    if done:
        back = plan(c, [r for r in rows if r["product"] in {w["product"] for w in p["write"]}], fields)
        print(f"Read back from Sage X3: {len(back['right'])} of {done} now hold "
              + {"both": "the full name and EAN", "text": "the full name", "ean": "the EAN"}[a.fields]
              + (f"; still different: {', '.join(w['product'] for w in back['write'][:10])}" if back["write"] else ""))


if __name__ == "__main__":
    main()
