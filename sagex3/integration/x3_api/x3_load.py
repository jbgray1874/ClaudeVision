"""Load an Estimate -> X3 run into Sage X3: CREATE-ONLY, and ONLY into the test environments. Written 20 Nov 2026.
22 Nov: a run goes back into the environment it was checked against - SDI Mig (test) or We are SDI (the users' UAT).

James, 20 Nov: "We also need to be able to save estimates to Sage X3, not just load up files." This is the write half
of Estimate -> X3. It sends the same product, BOM and route as the run's three load files (run.json holds their rows),
through X3's GraphQL API as create mutations, in the order X3 needs: product -> BOM -> route.

    python x3_load.py setup                    # the WRITE connected application -> x3_load.json (private, never in git)
    python x3_load.py mutations [--env uat]    # read-only: what X3 lets us create for product / BOM / routing, and how
                                               # each load-file field maps onto X3's create input; saves the schema
    python x3_load.py status [--json]          # set up? which X3? what can be created? (no call to X3)
    python x3_load.py plan <run_folder> [--json]                      # dry run: what would be created, what exists
    python x3_load.py load <run_folder> --apply --confirm <part> [--by NAME] [--json]   # creates what doesn't exist
    ... plan / load ... --update       # also change a BOM / route X3 already has (the plan lists each change first)

26 Nov: where the X3 endpoint has a Classic SOAP pool (We are SDI: SDIEST - x3_soap.POOLS), the product, BOM and route
go through X3's own import templates (ZSDIITM, YA004BOMP, ZSDIROU2) via the AOWSIMPORT web service, with the run's
load files - exactly what Estimating imports by hand (x3_soap.py). A product X3 has is never changed. A BOM or route
X3 has is changed only with --update (James 26 Nov: "if they change an estimate and resave"): the plan shows every
change, a BOM keeps X3's line number for each component it has (no swaps), nothing is deleted, and X3's version is
saved first so it can be put back. Elsewhere (SDI Mig) the GraphQL create-only route below still applies.

Safety, in the code (not settings):
  * WHERE: only the training site (sdi-displays-trn: X3ERPV12_SDIMIG, SDI Mig, and X3ERPV12_ACUX3, We are SDI UAT) and,
    from 23 Dec (James: "everything is going live. non negotiable"), the live server (sdi-displays-prd). Any other
    address is refused.
  * LIVE IS LOCKED until James switches writing on, from a date (`live-writes --from`): until that day it can only be
    read. Every write passes may_write(): this file's create, the import web service, the product texts. On live only
    a product, a supplier invoice (not posted) and a sales order can be created, plus the import templates.
  * CREATE ONLY: the only mutation this file can send is `create`. No update, no delete. Before each create it reads X3
    (live) and skips the record if X3 already has it (a product with that code; any BOM or route for that part) -
    an existing part, BOM or route is never changed. A replace is a separate, explicit decision (Acuity B6).
  * Stops at the first failure; nothing is retried (a retry could double-create).
  * A separate connected application and settings file from the read-only Live Orders one (x3_api.json), so the
    read-only one stays read-only. Its X3 user should have create rights on products, BOMs and routings only.
  * Every load is logged: <run_folder>/x3_load.json (what was sent, X3's answer) and x3_load_history.jsonl.
  * The secret is never printed, logged or put in a plan.

The field names on X3's side are not guessed blind: `mutations` reads X3's own schema (a read-only introspection
query) and maps each load-file field (ITMREF, TCLCOD, CPNITMREF, WST ...) onto the create input's fields from the
candidate names in MAP. Anything that doesn't map, and every required X3 field not covered, is listed; `plan` STOPs
on them, so nothing half-mapped is sent. X3 local-menu numbers (use status 2, time unit 2 ...) are sent as X3's enum
value at that menu position; `plan` shows each one ("USESTA 2 -> availableToUse") to check before the first load.
"""
import argparse
import datetime as dt
import getpass
import json
import subprocess
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import x3_api  # noqa: E402  (token, http, read-only gql for the existence checks)

CONF = Path(os.environ.get("X3_LOAD_CONFIG", Path.home() / ".sdi" / "x3_load.json"))
READ_CONF = x3_api.CONF                                  # the read-only Live Orders settings (for `mutations` only)
SCHEMA = CONF.parent / "x3_load_schema.json"           # SDI Mig's (the first one); other endpoints: schema_file()
HISTORY = Path(os.environ.get("X3_LOAD_HISTORY", CONF.parent / "x3_load_history.jsonl"))

TEST_SITE = re.compile(r"^https://[\w-]*-trn\.[\w.-]*sagex3\.com$", re.I)   # the training site only
# SDI Mig (test) and, from 22 Nov, We are SDI (the users' UAT; James: "write the save-back of the estimate to the
# relevant environment ... set up on We are SDI also so that the users can test, as that's their UAT"). Both on the
# training site. Never production.
TEST_ENDPOINTS = {x3_api.ENVS["mig"]["endpoint"], x3_api.ENVS["uat"]["endpoint"]}

# the load files' columns (est_to_x3.py ITM_H2 / BOM_HEAD / ROU_H2) - run.json holds the rows in this order
ITM = ["TCLCOD", "ITMREF", "ITMDES1", "ITMDES2", "ITMDES3", "STU", "PUU", "PUUSTUCOE", "SAU", "SAUSTUCOE", "WEU",
       "ITMWEI", "BASPRI"]
BOM = ["ITMREF", "BOMALT", "USESTA", "BOHSTRDAT", "BOHENDDAT", "BASQTY", "QTYCOD", "BOMSEQ", "CPNITMREF", "CPNTYP",
       "LIKQTY"]
ROU = ["ITMREF", "ROUALT", "FCY", "USESTA", "TIMUOMCOD", "WORTYP", "OPENUM", "WST", "ROODES", "SETTIM", "OPETIM"]

# Where each record goes in X3 and the candidate GraphQL names for each load-file field (first that X3 has wins).
# Read-side names (x3_api LEAN) come first: X3's create inputs normally use the same names.
MAP = {
    "product": {
        "nodes": [["x3MasterData", "product"]],
        "find": r"^product$",
        "header": {
            "TCLCOD": ["productCategory", "category"],
            "ITMREF": ["code", "product"],
            "ITMDES1": ["description1", "localizedDescription1", "description"],
            "ITMDES2": ["description2", "localizedDescription2"],
            "ITMDES3": ["description3", "localizedDescription3"],
            "STU": ["stockUnit"],
            "PUU": ["purchaseUnit"],
            "PUUSTUCOE": ["purchaseUnitToStockUnitConversionFactor", "purchaseToStockConversionFactor",
                          "purchaseUnitToStockUnitConversion", "purchaseStockConversion"],
            "SAU": ["salesUnit"],
            "SAUSTUCOE": ["salesUnitToStockUnitConversionFactor", "salesToStockConversionFactor",
                          "salesUnitToStockUnitConversion", "salesStockConversion"],
            "WEU": ["weightUnit"],
            "ITMWEI": ["productWeight", "weight", "itemWeight"],
            "BASPRI": ["basePrice", "salesBasePrice"],
        },
        "required": ["ITMREF", "TCLCOD"],
    },
    "bom": {
        "nodes": [["x3ManufacturingData", "manufacturingBom"], ["x3ManufacturingData", "billOfMaterial"],
                  ["x3ManufacturingData", "bom"], ["x3ManufacturingData", "manufacturingBomLine"]],
        "find": r"bom|billofmaterial",
        "header": {
            "ITMREF": ["parentProduct", "product"],
            "BOMALT": ["bomCode", "alternative", "code"],
            "USESTA": ["useStatus", "status"],
            "BOHSTRDAT": ["validityStartDate", "startDate"],
            "BOHENDDAT": ["validityEndDate", "endDate"],
            "BASQTY": ["baseQuantity"],
            "QTYCOD": ["managementUnit", "quantityCode", "bomUnit"],
        },
        "lines": ["lines", "bomLines", "components", "manufacturingBomLines", "componentLines"],
        "line": {
            "BOMSEQ": ["sequence", "lineNumber", "bomSequence"],
            "CPNITMREF": ["componentProduct", "component", "product"],
            "CPNTYP": ["componentType"],
            "LIKQTY": ["linkQuantity"],
        },
        "required": ["ITMREF", "CPNITMREF", "LIKQTY"],
    },
    "route": {
        "nodes": [["x3Manufacturing", "routing"], ["x3ManufacturingData", "routing"],
                  ["x3Manufacturing", "routingOperation"]],
        "find": r"routing",
        "header": {
            "ITMREF": ["product", "routing"],
            "ROUALT": ["routingCode", "code", "alternative"],
            "FCY": ["site", "productionSite"],
            "USESTA": ["useStatus", "status"],
            "TIMUOMCOD": ["timeUnit", "timeUnitCode"],
            "WORTYP": ["workOrderManagementMode", "managementMode"],
        },
        "lines": ["operations", "routingOperations", "lines"],
        "line": {
            "OPENUM": ["operationNumber"],
            "WST": ["mainWorkCenter", "workCenter"],
            "ROODES": ["operationDescription", "description"],
            "SETTIM": ["setupTime"],
            "OPETIM": ["runTime", "operationTime"],
        },
        "required": ["ITMREF", "OPENUM", "WST"],
    },
}
# read nodes for the existence checks (x3_api NODES) and the filter forms tried, in order
EXISTS = {
    "product": (["x3MasterData", "product"], "code", ["{{code: '{c}'}}", "{{code: {{_eq: '{c}'}}}}"]),
    "bom": (["x3ManufacturingData", "manufacturingBomLine"], "parentProduct { code }",
            ["{{parentProduct: {{code: '{c}'}}}}", "{{parentProduct: '{c}'}}", "{{parentProduct: {{_id: '{c}'}}}}"]),
    "route": (["x3Manufacturing", "routingOperation"], "product { code }",
              ["{{product: {{code: '{c}'}}}}", "{{product: '{c}'}}", "{{product: {{_id: '{c}'}}}}"]),
}
WHAT = {"product": "the product (ZSDIITM)", "bom": "the BOM (YA004BOMP)", "route": "the route (ZSDIROU2)",
        "cost": "the standard cost (YITC)"}        # 30 Nov: a new product's cost, from the estimate


# ---------------------------------------------------------------- settings and the test-only guard
def load_conf(path=CONF):
    if not path.exists():
        raise SystemExit(f"Loading into X3 isn't set up: no {path}. Run  python x3_load.py setup  (runbook, 20 Nov night)")
    return dict(json.loads(path.read_text()), _file=str(path))


def guard(c):
    """The training site's two test endpoints, or the live server with its own settings - in code, so no settings file can
    point this anywhere else. Being let through here is only being allowed to CONNECT: may_write decides on writing."""
    site, ep = c.get("site", ""), c.get("endpoint", "")
    if x3_api.is_live(c) and ep:
        return c
    if not TEST_SITE.match(site) or ep not in TEST_ENDPOINTS:
        raise SystemExit(f"Refused: loads go only to the training site (endpoints {', '.join(sorted(TEST_ENDPOINTS))}) "
                         f"or the live site. These settings point at {site} / {ep}.")
    return c


# What may be created on live through the API (the import web service has its own list: x3_soap.TEMPLATES)
LIVE_CREATES = {("x3MasterData", "product"), ("x3Purchasing", "purchaseInvoice"), ("x3Sales", "salesOrder")}


def writes_from(c):
    """The day writing to live starts (YYYY-MM-DD), or '' while it's switched off."""
    d = str((c or {}).get("writes_from") or "")
    return d if re.fullmatch(r"\d{4}-\d\d-\d\d", d) else ""


def may_write(c, node=None):
    """The last check before EVERY write. Training: as guard. Live: only once writing is switched on, from its day."""
    guard(c)
    if x3_api.is_live(c):
        day = writes_from(c)
        if not day or dt.date.today().isoformat() < day:
            raise SystemExit("Live Sage X3 can only be read " + (f"until {dt.date.fromisoformat(day):%d %B %Y}" if day else
                             "for now: writing to it hasn't been switched on") + ". Nothing was sent.")
        if node is not None and tuple(node) not in LIVE_CREATES:
            raise SystemExit(f"Refused: {'.'.join(node)} can't be created on live from here. Nothing was sent.")
    return c


def schema_key(c):
    """Each environment's saved schema: by endpoint, but live by its own name (its endpoint may be named like training's)."""
    return "LIVE" if x3_api.is_live(c) else c.get("endpoint")


def schema_file(endpoint):
    """X3's API set-up is per folder, so each endpoint's schema is read and kept on its own."""
    return SCHEMA if endpoint in (None, "", x3_api.ENVS["mig"]["endpoint"]) else CONF.parent / f"x3_load_schema_{endpoint}.json"


def run_env(run):
    """The X3 environment a run was checked against (run.json, 22 Nov); runs from before then are SDI Mig's."""
    k = (run.get("env") or {}).get("key") or "mig"
    if k not in x3_api.ENVS:                               # never into another environment than the one it was checked in
        raise SystemExit(f"This estimate was checked against {(run.get('env') or {}).get('label') or k}, which isn't set "
                         "up here - check it again against the one you want")
    return k


def _clipboard():
    """The secret from the Windows clipboard (26 Nov: on the server's consoles typed answers didn't arrive - ISE held
    them back, remote desktop only moved on after Ctrl+C). The clipboard is cleared after reading."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True,
                           text=True, timeout=20)
        val = (r.stdout or "").strip()
        subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ' '"], capture_output=True,
                       timeout=20)
        return val
    except (OSError, subprocess.SubprocessError):
        return ""


def setup(a):
    """Questions on screen, or none (26 Nov): with --client-id and --user given, nothing is asked - the other
    settings keep their saved / default values unless given, and the secret comes from the clipboard
    (--secret-from-clipboard) so it's never typed into the console or its history."""
    base = json.loads(READ_CONF.read_text()) if READ_CONF.exists() else {}
    c = json.loads(CONF.read_text()) if CONF.exists() else {
        k: base[k] for k in ("site", "folder", "endpoint", "connector", "graphql_path", "aud", "endpoint_header",
                             "token_seconds") if k in base}
    quiet = bool(getattr(a, "client_id", "") and getattr(a, "user", ""))
    def ask(k, q, d="", given=""):
        if given:
            return given
        if quiet:
            return c.get(k, d)
        return input(f"{q} [{c.get(k, d)}]: ").strip() or c.get(k, d)
    print("The WRITE connected application (not 'SDI Live Orders read-only'): see the runbook, 20 Nov night.")
    c["site"] = ask("site", "Site address (the TRAINING site)", "https://sdi-displays-trn.uk.sagex3.com",
                    getattr(a, "site", "")).rstrip("/")
    c["folder"] = ask("folder", "X3 folder", "SDIMIG", getattr(a, "folder", ""))
    c["endpoint"] = ask("endpoint", "Endpoint", "X3ERPV12_SDIMIG", getattr(a, "endpoint", ""))
    c["client_id"] = ask("client_id", "Write connected application client ID", "", getattr(a, "client_id", ""))
    c["user"] = ask("user", "X3 user it runs as (its login)", "", getattr(a, "user", ""))
    if getattr(a, "secret_from_clipboard", False):
        sec = _clipboard()
        if not sec or len(sec) < 16 or any(ch.isspace() for ch in sec):
            raise SystemExit("The clipboard doesn't hold a secret (copy the connected application's secret from Sage "
                             "X3 first, then run this again). Nothing saved.")
        c["secret"] = sec
        print(f"Secret read from the clipboard ({len(sec)} characters) and the clipboard cleared.")
    elif not quiet:
        sec = getpass.getpass("Its secret (typing is hidden; Enter keeps the saved one): ").strip()
        if sec:
            c["secret"] = sec
    if not c.get("secret"):
        raise SystemExit("No secret saved yet: run it again with --secret-from-clipboard. Nothing saved.")
    c["token_seconds"] = int(ask("token_seconds", "Token lifetime in seconds", 300))
    guard(c)
    CONF.parent.mkdir(parents=True, exist_ok=True)
    CONF.write_text(json.dumps(c, indent=2))
    try:
        os.chmod(CONF, 0o600)
    except OSError:
        pass
    print(f"Saved to {CONF} - private: never in git, email or chat. Next: python x3_load.py mutations --env mig "
          "(and --env uat)")


LIVE_KEEP = ("connector", "graphql_path", "aud", "endpoint_header", "token_seconds", "token_url", "token_mode", "soap_lang")


def setup_live(a):
    """23 Dec: live's own settings, for the read connection (x3_api_live.json) or the write one (x3_load_live.json). HOW to
    sign in is copied from training's settings (it was found by experiment there); WHO signs in is live's own: its
    endpoint, connected application, user and secret. Nothing is asked: the secret comes from the clipboard."""
    conf = CONF if a.app == "write" else READ_CONF
    f = x3_api.live_file(conf)
    base = json.loads(conf.read_text()) if conf.exists() else {}
    old = json.loads(f.read_text()) if f.exists() else {}
    c = {**{k: base[k] for k in LIVE_KEEP if k in base}, **old, "site": x3_api.LIVE_SITE}
    for k in ("endpoint", "client_id", "user", "connector", "folder", "soap_pool"):
        if getattr(a, k, ""):
            c[k] = getattr(a, k).strip()
    c.setdefault("folder", str(c.get("endpoint") or "").split("_", 1)[-1])
    c.setdefault("token_seconds", 300)
    gaps = [k for k in ("endpoint", "client_id", "user") if not c.get(k)]
    if gaps:
        raise SystemExit("Nothing saved. Still needed: " + ", ".join("--" + k.replace("_", "-") for k in gaps))
    if c["client_id"] == base.get("client_id"):
        raise SystemExit("Nothing saved: that's TRAINING's client ID. Live needs the connected application made on live.")
    if a.secret_from_clipboard:
        sec = _clipboard()
        if not sec or len(sec) < 16 or any(ch.isspace() for ch in sec):
            raise SystemExit("Nothing saved: the clipboard doesn't hold a secret. Copy it from live Sage X3, then press "
                             "Enter on this command again.")
        c["secret"] = sec
        print(f"Secret read from the clipboard ({len(sec)} characters) and the clipboard cleared.")
    if not c.get("secret"):
        raise SystemExit("Nothing saved: no secret yet. Add --secret-from-clipboard")
    if a.app == "read":
        c.pop("writes_from", None)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(c, indent=2))
    try:
        os.chmod(f, 0o600)
    except OSError:
        pass
    print(f"Saved to {f} - private: never in git, email or chat.\nLive {c['endpoint']} as {c['user']}, "
          + ("read-only" if a.app == "read" else "writing " + (f"from {writes_from(c)}" if writes_from(c) else "switched off"))
          + ".\nNext: x3_verify.py connections --env live")
    return 0


def live_writes(a):
    """Show, set or clear the day SDI Intelligence may start writing to live. Takes effect on the next write (no restart)."""
    f = x3_api.live_file(CONF)
    c = x3_api.live_settings(CONF)
    if a.off or a.from_:
        if a.from_:
            try:
                day = dt.date.fromisoformat(a.from_).isoformat()
            except ValueError:
                raise SystemExit("Nothing changed: the date is YYYY-MM-DD")
            if day < x3_api.GO_LIVE and not a.early:
                raise SystemExit(f"Nothing changed: {day} is before go-live ({x3_api.GO_LIVE}). Add --early only if Acuity "
                                 "know SDI Intelligence will write to live before then.")
        saved = json.loads(f.read_text())
        saved.pop("writes_from", None)
        if a.from_:
            saved["writes_from"] = day
        f.write_text(json.dumps(saved, indent=2))
        with open(HISTORY, "a", encoding="utf-8") as h:
            h.write(json.dumps({"when": dt.datetime.now().isoformat(timespec="seconds"), "what": "live writes",
                                "by": a.by, "from": saved.get("writes_from", "off")}) + "\n")
        c = x3_api.live_settings(CONF)
    d = writes_from(c)
    print(f"Live Sage X3 ({c['endpoint']}): " + ("can only be read - writing is switched off" if not d else
          f"writing is on, since {d}" if d <= dt.date.today().isoformat() else f"can only be read until {d}, then writing starts"))
    return 0


# ---------------------------------------------------------------- X3's schema: what can be created, and how
INTROSPECT = """query { __schema { queryType { name } mutationType { name } types { name kind
  fields { name args { name defaultValue type { ...T } } type { ...T } }
  inputFields { name defaultValue type { ...T } } enumValues { name } } } }
fragment T on __Type { name kind ofType { name kind ofType { name kind ofType { name kind ofType { name kind } } } } }"""


def _base(t):
    while t and t.get("ofType"):
        t = t["ofType"]
    return t or {}


def _sig(t):
    """GraphQL type text for a variable declaration: [Foo!]! etc."""
    if t["kind"] == "NON_NULL":
        return _sig(t["ofType"]) + "!"
    if t["kind"] == "LIST":
        return "[" + _sig(t["ofType"]) + "]"
    return t["name"]


def creates(schema):
    """Every create mutation X3 offers: {(root, node): {"arg": "data", "type": <arg type>, "returns": name}}."""
    s = schema["__schema"]
    types = {t["name"]: t for t in s["types"]}
    root = (s.get("mutationType") or {}).get("name")
    out = {}
    for top in (types.get(root, {}).get("fields") or []) if root else []:
        for node in types.get(_base(top["type"]).get("name"), {}).get("fields") or []:
            for op in types.get(_base(node["type"]).get("name"), {}).get("fields") or []:
                if op["name"] != "create":
                    continue
                arg = next((a for a in op.get("args") or [] if a["name"] == "data"), (op.get("args") or [None])[0])
                if arg:
                    out[(top["name"], node["name"])] = {"arg": arg["name"], "type": arg["type"],
                                                        "returns": _base(op["type"]).get("name")}
    return types, out


STD_OPS = {"create", "update", "delete"}
LOOK = re.compile(r"bom|rou|imp|zsdi|ya00|template|import", re.I)


def custom_ops(schema):
    """Mutations other than create / update / delete - e.g. an Import-type operation added in X3's Operations screen
    (GESAPIOPE) that runs an import template. 26 Nov: the BOM / routing route to automation. Read-only listing.
    {"root.node.op": {"args": [{"name", "sig", "fields": [[name, sig], ...]}], "returns": name}}"""
    s = schema["__schema"]
    types = {t["name"]: t for t in s["types"]}
    root = (s.get("mutationType") or {}).get("name")
    out, seen = {}, set()

    def walk(tname, path, depth):
        if not tname or tname in seen or depth > 3:
            return
        seen.add(tname)
        for f in types.get(tname, {}).get("fields") or []:
            b = _base(f["type"])
            if f.get("args"):
                if f["name"] not in STD_OPS:
                    out[".".join(path + [f["name"]])] = {
                        "returns": b.get("name"),
                        "args": [{"name": a["name"], "sig": _sig(a["type"]),
                                  "fields": [[x["name"], _sig(x["type"])] for x in
                                             types.get(_base(a["type"]).get("name"), {}).get("inputFields") or []][:40]}
                                 for a in f["args"]]}
            elif b.get("kind") == "OBJECT":
                walk(b.get("name"), path + [f["name"]], depth + 1)
    walk(root, [], 0)
    return out


def _field(types, tname, cands):
    fs = {f["name"]: f for f in types.get(tname, {}).get("inputFields") or []}
    low = {k.lower(): k for k in fs}
    for c in cands:
        if c in fs:
            return fs[c]
        if c.lower() in low:
            return fs[low[c.lower()]]
    return None


def _map(types, tname, table):
    got, miss = {}, []
    for code, cands in table.items():
        f = _field(types, tname, cands)
        if f:
            got[code] = f
        else:
            miss.append(code)
    return got, miss


def resolve(schema):
    """For product / bom / route: which create to use, header + lines or one create per line, the field map, and the
    X3 fields that are required but not covered. Pure function of the schema (tested with a fake one)."""
    types, cr = creates(schema)
    res = {"has_mutations": bool(cr), "creates": sorted(f"{a}.{b}" for a, b in cr)}
    for what, m in MAP.items():
        cands = [tuple(n) for n in m["nodes"] if tuple(n) in cr]
        cands += [k for k in cr if re.search(m["find"], k[1], re.I) and k not in cands]
        r = {"node": None}
        for node in cands:
            itype = _base(cr[node]["type"]).get("name")
            head, miss_h = _map(types, itype, m["header"])
            lines = None
            if "lines" in m:
                lf = _field(types, itype, m["lines"])
                if lf and _base(lf["type"]).get("kind") == "INPUT_OBJECT":
                    lines = lf
            if "lines" in m and lines:                         # header + lines in one create (preferred)
                ltype = _base(lines["type"])["name"]
                line, miss_l = _map(types, ltype, m["line"])
                mode = "header+lines"
            elif "lines" in m:                                 # a line node: one create per line, header on each
                line, miss_l = _map(types, itype, m["line"])
                ltype, mode = itype, "per-line"
            else:
                line, miss_l, ltype, mode = {}, [], None, "single"
            covered = {f["name"] for f in head.values()} | ({lines["name"]} if lines else set())
            req_h = [f["name"] for f in types[itype].get("inputFields") or []
                     if f["type"]["kind"] == "NON_NULL" and f.get("defaultValue") is None and f["name"] not in covered
                     and not (mode == "per-line" and f["name"] in {x["name"] for x in line.values()})]
            req_l = [f["name"] for f in types.get(ltype, {}).get("inputFields") or []
                     if mode == "header+lines" and f["type"]["kind"] == "NON_NULL" and f.get("defaultValue") is None
                     and f["name"] not in {x["name"] for x in line.values()}]
            need = [c for c in m["required"] if c not in head and c not in line]
            r = {"node": list(node), "mode": mode, "input": itype, "input_sig": _sig(cr[node]["type"]),
                 "arg": cr[node]["arg"], "returns": cr[node]["returns"],
                 "header": {k: _fdesc(types, f) for k, f in head.items()},
                 "lines_field": lines["name"] if lines else None, "line_input": ltype,
                 "line": {k: _fdesc(types, f) for k, f in line.items()},
                 "unmapped": [c for c in miss_h + miss_l if not (mode == "per-line" and c in line)],
                 "required_not_covered": req_h + req_l, "missing_ours": need,
                 "return_fields": _ret_fields(types, cr[node]["returns"])}
            if not need:
                break
        res[what] = r
    return res


def _fdesc(types, f):
    b = _base(f["type"])
    d = {"name": f["name"], "kind": b.get("kind"), "type": b.get("name"), "list": "LIST" in json.dumps(f["type"])}
    if b.get("kind") == "ENUM":
        d["enum"] = [e["name"] for e in types.get(b["name"], {}).get("enumValues") or []]
    return d


def _ret_fields(types, tname):
    fs = [f["name"] for f in types.get(tname, {}).get("fields") or [] if _base(f["type"]).get("kind") in ("SCALAR", "ENUM")]
    pick = [f for f in ("_id", "code", "id", "number") if f in fs]
    return pick[:2] or ["__typename"]


def create_fields(schema, words):
    """9 Dec (SCRUM-384, step 6 of Farhana's process - the portal creates the Sage X3 purchase invoice, not posted, its
    lines against their receipt lines): for every create / update mutation whose node name holds one of the words, the
    input fields X3 wants - name, type, required - and those of each input type inside it (the lines), two levels down.
    A pure function of the schema: field names come from X3 itself, never guessed."""
    s = schema["__schema"]
    types = {t["name"]: t for t in s["types"]}
    root = (s.get("mutationType") or {}).get("name")
    words = [w.lower() for w in words]
    out = []

    def fields_of(tname, depth, seen):
        rows = []
        for f in types.get(tname, {}).get("inputFields") or []:
            b = _base(f["type"])
            rows.append(("  " * depth) + f"{f['name']}: {_sig(f['type'])}" + ("  REQUIRED" if f["type"]["kind"] == "NON_NULL" else "")
                        + (" (enum: " + ", ".join(v["name"] for v in (types.get(b.get("name"), {}).get("enumValues") or [])[:12]) + ")"
                           if b.get("kind") == "ENUM" else ""))
            if b.get("kind") == "INPUT_OBJECT" and depth < 3 and b["name"] not in seen:
                rows += fields_of(b["name"], depth + 1, seen | {b["name"]})
        return rows

    for top in (types.get(root, {}).get("fields") or []) if root else []:
        for node in types.get(_base(top["type"]).get("name"), {}).get("fields") or []:
            if not any(w in node["name"].lower() for w in words):
                continue
            for op in types.get(_base(node["type"]).get("name"), {}).get("fields") or []:
                if op["name"] not in ("create", "update"):
                    continue
                out.append(f"{top['name']}.{node['name']}.{op['name']}  -> returns {_base(op['type']).get('name')}")
                for arg in op.get("args") or []:
                    b = _base(arg["type"])
                    out.append(f"  arg {arg['name']}: {_sig(arg['type'])}")
                    if b.get("kind") == "INPUT_OBJECT":
                        out += ["  " + r for r in fields_of(b["name"], 1, {b["name"]})]
    return out


def create_fields_cmd(a):
    """Read-only: introspect X3 (a query) and list what it lets us create for the given words, saved to a text file."""
    c = load_conf() if CONF.exists() else x3_api.load_conf()
    c = x3_api.for_env(c, a.env)
    sch = x3_api.gql(c, INTROSPECT)                     # a query - the read-only client sends it
    rows = create_fields(sch, a.words)
    out = Path(a.out or (x3_api.CONF.parent / f"x3_create_fields_{a.env}.txt"))
    text = (f"X3 endpoint: {c.get('endpoint')} ({x3_api.ENVS[a.env]['label']}) - create / update mutations for "
            f"{', '.join(a.words)}:\n" + ("\n".join(rows) if rows else "NONE - X3's GraphQL offers no create or update for these"))
    out.write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\nSaved in {out}")
    return 0


def mutations(a):
    """Read-only: introspect X3, save the schema, print what can be created and how our fields map."""
    c = load_conf() if CONF.exists() else x3_api.load_conf()
    c = x3_api.for_env(c, a.env)
    sch = x3_api.gql(c, INTROSPECT)                     # a query - the read-only client sends it
    f = schema_file(schema_key(c))
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"as_at": dt.datetime.now().isoformat(timespec="seconds"), "site": c.get("site"),
                             "endpoint": c.get("endpoint"), "schema": sch}))
    res = resolve(sch)
    res["custom"] = custom_ops(sch)
    if a.json:
        print(json.dumps(res, indent=1))
        return
    print(f"X3 endpoint: {c.get('endpoint')} - schema saved: {f}")
    print(f"Create mutations X3 offers: {len(res['creates'])}" + ("" if res["has_mutations"] else
          "  - NONE: X3's GraphQL has no create for us yet (see the runbook: X3 Builder -> API operations)"))
    for n in res["creates"]:
        if re.search(r"product|bom|billofmaterial|routing", n, re.I):
            print("   ", n)
    for what in MAP:
        r = res[what]
        print(f"\n{WHAT[what]}: " + (f"{'.'.join(r['node'])}.create ({r['mode']}, input {r['input']})" if r["node"]
                                    else "NO create found"))
        if not r["node"]:
            continue
        for k, f in list(r["header"].items()) + list(r["line"].items()):
            print(f"    {k:<10} -> {f['name']:<36} {f['type']}{' (enum: ' + ', '.join(f['enum'][:8]) + ')' if f.get('enum') else ''}")
        if r["unmapped"]:
            print("    not mapped (add the X3 name to MAP):", ", ".join(r["unmapped"]))
        if r["required_not_covered"]:
            print("    X3 REQUIRES, not in our files:", ", ".join(r["required_not_covered"]))
        if r["missing_ours"]:
            print("    STOP - can't place:", ", ".join(r["missing_ours"]))
    cu = res["custom"]
    hits = {k: v for k, v in cu.items() if LOOK.search(k)}
    print(f"\nOther X3 operations (not create / update / delete): {len(cu)}"
          + (f" - {len(hits)} look like BOM / routing / import:" if hits else " - none look like BOM / routing / import"))
    for k, v in sorted(hits.items()):
        print(f"    {k}  -> returns {v['returns']}")
        for ar in v["args"]:
            print(f"        arg {ar['name']}: {ar['sig']}")
            for n, sg in ar["fields"]:
                print(f"            {n}: {sg}")
    print("\nSend Claude this output (no secret in it).")


def load_schema(endpoint=None):
    f = schema_file(endpoint)
    if not f.exists():
        return None
    return json.loads(f.read_text())


# ---------------------------------------------------------------- values
def _value(f, v, notes, code):
    """A load-file value as X3's input wants it. Enums: the X3 local-menu number -> the enum value at that position."""
    if v is None or v == "":
        return None
    kind, t = f["kind"], (f["type"] or "")
    if kind == "ENUM":
        vals = f.get("enum") or []
        if isinstance(v, str) and v in vals:
            return v
        try:
            n = int(float(v))
        except (TypeError, ValueError):
            raise ValueError(f"{code} = {v!r}: not one of X3's {f['type']} values {vals}")
        if not 1 <= n <= len(vals):
            raise ValueError(f"{code} = {v}: X3's {f['type']} has {len(vals)} values {vals}")
        notes.append(f"{code} {v} -> {vals[n - 1]} (X3 menu position {n} of {', '.join(vals)})")
        return vals[n - 1]
    if kind == "INPUT_OBJECT":
        raise ValueError(f"{code}: X3 wants an object for {f['name']} ({t}) - send Claude the `mutations` output")
    if t in ("Int", "Integer", "Long"):
        return int(float(v))
    if t in ("Float", "Decimal", "BigDecimal", "Double"):
        return float(v)
    if t == "Boolean":
        return bool(v) and str(v) not in ("0", "False", "false", "N")
    if isinstance(v, float) and v == int(v):
        v = int(v)
    return str(v)


def _fill(table, row, cols, notes):
    out = {}
    for code, f in table.items():
        val = _value(f, row[cols.index(code)], notes, code)
        if val is not None:
            out[f["name"]] = val
    return out


def payloads(what, r, run):
    """The create data for one record, built from run.json's load-file rows (exactly what the .txt files hold)."""
    notes = []
    if what == "product":
        row = run.get("itm_row") or []
        return [_fill(r["header"], row, ITM, notes)], notes
    rows, cols, hcodes = ((run.get("bom_rows") or [], BOM, MAP["bom"]["header"]) if what == "bom"
                          else (run.get("rou_rows") or [], ROU, MAP["route"]["header"]))
    if not rows:
        return [], notes
    if r["mode"] == "header+lines":
        head = _fill(r["header"], rows[0], cols, notes)
        head[r["lines_field"]] = [_fill(r["line"], x, cols, notes) for x in rows]
        return [head], _uniq(notes)
    both = {**r["header"], **r["line"]}                                  # per-line: the header goes on every line
    return [_fill(both, x, cols, notes) for x in rows], _uniq(notes)


def _uniq(xs):
    return list(dict.fromkeys(xs))


# ---------------------------------------------------------------- reads: does X3 already have it?
def exists(c, what, code):
    """True / False from a live read of X3, or None if no filter form was accepted (then nothing is created)."""
    path, sel, forms = EXISTS[what]
    lit = code.replace("\\", "\\\\").replace("'", "\\'")
    for form in forms:
        flt = form.format(c=lit)
        q = ("query { " + " { ".join(path) + f" {{ query(first: 5, filter: {json.dumps(flt)}) "
             f"{{ edges {{ node {{ {sel} }} }} }} " + "}" * len(path) + " }")
        try:
            d = x3_api.gql(c, q)
        except SystemExit:                                              # GqlError too: try the next filter form
            continue
        for p in path + ["query", "edges"]:
            d = (d or {}).get(p) if isinstance(d, dict) else d
        edges = d or []
        def key(n):
            v = n.get("code") if what == "product" else (n.get("parentProduct") or n.get("product") or {})
            return v if isinstance(v, str) else (v or {}).get("code")
        return any(key(e.get("node") or {}) == code for e in edges)
    return None                                                  # no filter form accepted: don't guess


# ---------------------------------------------------------------- plan and load
def run_parts(run):
    """7 Dec (Dave, DAVE5): the parts a run loads, in load order - the sub-parts, then the parent - with each part's own
    rows: [(code, {"itm_row", "bom_rows", "rou_rows"})]. A run of one part (every run before 7 Dec) gives just that."""
    itms = run.get("itm_rows") or ([run["itm_row"]] if run.get("itm_row") else [])
    codes = [str(r[1]) for r in itms] or [run.get("code")]
    out = []
    for code in codes:
        out.append((code, {"itm_row": next((r for r in itms if str(r[1]) == code), run.get("itm_row")),
                           "bom_rows": [r for r in run.get("bom_rows") or [] if str(r[0]) == code],
                           "rou_rows": [r for r in run.get("rou_rows") or [] if str(r[0]) == code]}))
    return out


def plan(run_dir, c=None, update=False, keep=None):
    run_dir = Path(run_dir)
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    out = {"when": dt.datetime.now().isoformat(timespec="seconds"), "code": run.get("code"), "ok": False,
           "records": [], "stops": []}
    stop = out["stops"].append
    if not run.get("ok") or not run.get("ready"):
        stop("This run isn't READY TO LOAD: fix the STOP checks and run the estimate again.")
        return out
    try:
        env = run_env(run)
        out["env"] = dict(key=env, **x3_api.ENVS[env])
        c = c or guard(x3_api.for_env(load_conf(), env))     # the environment the estimate was checked against
    except SystemExit as e:
        stop(str(e))
        return out
    out["target"] = {"site": c["site"], "endpoint": c["endpoint"], "user": c.get("user"),
                     "label": x3_api.ENVS[env]["label"]}
    import x3_soap                                         # (late: x3_soap imports this file)
    pool = x3_soap.pool_for(c)
    if pool:
        return _plan_soap(run_dir, run, c, pool, out, update, keep)
    sch = load_schema(schema_key(c))
    if not sch:
        stop(f"X3's API hasn't been read yet for {x3_api.ENVS[env]['label']}: run  python x3_load.py mutations "
             f"--env {env}  once (read-only).")
        return out
    out["schema_as_at"] = sch.get("as_at")
    res = resolve(sch["schema"])
    parts = run_parts(run)
    multi = len(parts) > 1
    for what in ("product", "bom", "route"):
        r = res[what]
        rec = {"what": what, "label": WHAT[what], "node": ".".join(r["node"]) if r["node"] else None,
               "mode": r.get("mode"), "action": "stop", "why": "", "send": [], "notes": []}
        out["records"].append(rec)
        if what != "product" and not (run.get("bom_rows") if what == "bom" else run.get("rou_rows")):
            rec.update(action="none", why="nothing in the estimate for this")
            continue
        if not r["node"] and what != "product":
            # 26 Nov: X3 (We are SDI) lets the connection create products but not BOMs or routings yet. Rather than
            # refuse the whole estimate, the product is created and the BOM / route is imported by hand from the
            # saved file - the same import Estimating does today (Usage -> Imports).
            # 26 Nov: the X3 import template for BOMs is YA004BOMP ("Bill of Materials Essentials", object BOD - the
            # one Ethan's migration runs load with); YA00408BOM is only the migration pack's file name for it.
            tpl = {"bom": "YA004BOMP", "route": "ZSDIROU2"}[what]
            stem = {"bom": "YA00408BOM", "route": "ZSDIROU2"}[what]
            fname = next((f for f in run.get("load_files") or [] if stem in f), f"..._{stem}.txt")
            folder = (run.get("published") or {}).get("folder") or "the run's saved folder"
            rec.update(action="manual", template=tpl, file=fname, folder=folder,
                       why=f"X3 doesn't let the connection create this yet - import it by hand: Usage -> Imports, "
                           f"template {tpl}, file {fname} from {folder}")
            continue
        if not r["node"]:
            rec["why"] = "X3 offers no create for this yet (X3 Builder -> API operations; runbook 20 Nov night)"
            stop(f"{WHAT[what]}: {rec['why']}")
            continue
        if r["missing_ours"] or r["required_not_covered"]:
            rec["why"] = "; ".join(x for x in (
                f"our fields with no X3 place: {', '.join(r['missing_ours'])}" if r["missing_ours"] else "",
                f"X3 requires {', '.join(r['required_not_covered'])}, not in our files" if r["required_not_covered"] else "") if x)
            stop(f"{WHAT[what]}: {rec['why']}")
            continue
        out["records"].pop()                     # one record per part from here (7 Dec: an estimate with sub-parts)
        for code, own in parts:
            if what != "product" and not own["bom_rows" if what == "bom" else "rou_rows"]:
                continue                         # this part has no BOM / route in the estimate
            rec = {"what": what, "part": code, "label": WHAT[what] + (f" - {code}" if multi else ""),
                   "node": ".".join(r["node"]), "mode": r.get("mode"), "action": "stop", "why": "", "send": [],
                   "notes": []}
            out["records"].append(rec)
            try:
                rec["send"], rec["notes"] = payloads(what, r, own)
            except ValueError as e:
                rec["why"] = str(e)
                stop(f"{rec['label']}: {e}")
                continue
            if r["unmapped"]:
                rec["notes"].append("not sent (no X3 field found; X3's default applies): " + ", ".join(r["unmapped"]))
            have = exists(c, what, code)
            if have is None:
                rec["why"] = "couldn't check in X3 whether it already exists - not created"
                stop(f"{rec['label']}: {rec['why']}")
            elif have:
                rec.update(action="skip", why=f"X3 already has {'this product' if what == 'product' else 'one for ' + code}"
                                               " - left as it is (create-only)")
            else:
                n = len(rec["send"])
                rec.update(action="create", why=f"new in X3 - {n} create{'s' if n != 1 else ''}"
                                                + (f" ({r['mode']})" if what != "product" else ""))
    out["ok"] = not out["stops"]
    out["creates"] = sum(len(r["send"]) for r in out["records"] if r["action"] == "create")
    out["manual"] = [{k: r.get(k) for k in ("what", "label", "template", "file", "folder")}
                     for r in out["records"] if r["action"] == "manual"]
    (run_dir / "x3_load_plan.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    return out


CREATE_ONLY = re.compile(r"^mutation\s*\(\$data: [\w\[\]!]+\)\s*\{\s*\w+\s*\{\s*\w+\s*\{\s*create\(\w+: \$data\)"
                         r"\s*\{[\w\s]+\}\s*\}\s*\}\s*\}$")


def send_create(c, node, arg, sig, ret, data):
    """The one write this file makes: <root> { <node> { create(<arg>: $data) { id } } }. Checked against CREATE_ONLY."""
    q = f"mutation($data: {sig}) {{ {node[0]} {{ {node[1]} {{ create({arg}: $data) {{ {' '.join(ret)} }} }} }} }}"
    if not CREATE_ONLY.match(q):
        raise SystemExit("Refused: only a create mutation can be sent")
    may_write(c, node)
    url = c["site"] + c.get("graphql_path", x3_api.GRAPHQL_PATHS[0])
    h = x3_api.headers(c, endpoint_header=c.get("endpoint_header", True))
    h["User-Agent"] = "sdi-x3-estimate-loader/1"
    code, text = x3_api.http("POST", url, h, {"query": q, "variables": {"data": data}}, timeout=120)  # no retry
    try:
        out = json.loads(text)
    except ValueError:
        return False, f"X3 answered {code}: {x3_api.redact(text)[:300]}"
    if code != 200 or out.get("errors"):
        return False, f"X3 answered {code}: {json.dumps(out.get('errors') or out)[:800]}"
    return True, out.get("data")


def load(run_dir, confirm, by="", update=False):
    run_dir = Path(run_dir)
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    log = {"when": dt.datetime.now().isoformat(timespec="seconds"), "by": by, "code": run.get("code"),
           "estimate": run.get("estimate"), "ok": False, "results": []}
    same = lambda s: "".join(str(s or "").split()).upper()     # 2 Dec: capitals and spaces don't matter
    if not run.get("code") or same(confirm) != same(run.get("code")):
        log["error"] = f"Not loaded: type the part code ({run.get('code')}) to confirm"
        return _save_log(run_dir, run, log)
    try:
        env = run_env(run)
        log["env"] = dict(key=env, **x3_api.ENVS[env])
        c = may_write(x3_api.for_env(load_conf(), env))       # back into the environment it was checked against
    except SystemExit as e:
        log["error"] = f"Not loaded: {e}"
        return _save_log(run_dir, run, log)
    import x3_soap
    pool = x3_soap.pool_for(c)
    if pool:
        return _load_soap(run_dir, run, c, pool, log, by, update)
    p = plan(run_dir, c)                                       # fresh: X3 is read again just before writing
    log["target"], log["plan"] = p.get("target"), {k: p[k] for k in ("ok", "stops", "creates") if k in p}
    if not p["ok"]:
        log["error"] = "Not loaded: " + " | ".join(p["stops"])
        return _save_log(run_dir, run, log)
    res = resolve(load_schema(schema_key(c))["schema"])
    for rec in p["records"]:
        if rec["action"] != "create":
            log["results"].append({"what": rec["what"], "action": rec["action"], "why": rec["why"],
                                   **({k: rec.get(k) for k in ("template", "file", "folder")}
                                      if rec["action"] == "manual" else {})})
            continue
        r = res[rec["what"]]
        made = []
        for data in rec["send"]:
            ok, ans = send_create(c, r["node"], r["arg"], r["input_sig"], r["return_fields"], data)
            made.append({"ok": ok, "sent": data, "x3": ans})
            if not ok:
                break
            time.sleep(0.3)
        good = all(m["ok"] for m in made)
        log["results"].append({"what": rec["what"], "part": rec.get("part"), "action": "create", "ok": good,
                               "node": rec["node"], "created": sum(m["ok"] for m in made), "of": len(rec["send"]),
                               "calls": made})
        if not good:
            log["error"] = (f"{rec['label']}: X3 refused it - {made[-1]['x3']}. Stopped here: nothing after it "
                            f"was sent." + (f" {sum(m['ok'] for m in made)} of {len(rec['send'])} lines were created "
                                            "before the refusal - check them in X3." if len(made) > 1 else ""))
            return _save_log(run_dir, run, log)
    log["ok"] = True
    return _save_log(run_dir, run, log)


def _save_log(run_dir, run, log):
    text = json.dumps(log, indent=1, default=str)
    (run_dir / "x3_load.json").write_text(text, encoding="utf-8")
    pub = (run.get("published") or {}).get("path")
    if pub and Path(pub) != run_dir:
        try:
            (Path(pub) / "x3_load.json").write_text(text, encoding="utf-8")    # the saved folder shows it too
        except OSError:
            pass
    try:
        HISTORY.parent.mkdir(parents=True, exist_ok=True)
        with open(HISTORY, "a", encoding="utf-8") as f:
            f.write(json.dumps({k: log.get(k) for k in ("when", "by", "code", "estimate", "ok", "error", "target")}
                               | {"run": str(run_dir), "done": [(x["what"], x["action"], x.get("ok")) for x in
                                                                  log["results"]]}, default=str) + "\n")
    except OSError:
        pass
    return log


# ---------------------------------------------------------------- 26 Nov: through X3's import web service
SOAP_WORDS = {"create": "import", "update": "update"}


def _run_file(run_dir, fname):
    """A run's load file: est_run.py writes them in the run's out\\ folder; a saved folder (SageEstimates) has them at
    the top. 30 Nov: Dave's publish straight after Pre-check looked only at the top and said the product file
    "isn't in" the run - every publish of a fresh run would have; Saved estimates worked."""
    for d in (Path(run_dir), Path(run_dir) / "out"):
        if fname and (d / fname).exists():
            return d / fname
    return None


def _plan_soap(run_dir, run, c, pool, out, update, keep):
    """Where the endpoint has a Classic SOAP pool (We are SDI: SDIEST), the product, BOM and route go through X3's own
    import templates (ZSDIITM, YA004BOMP, ZSDIROU2) with the run's load files - the same as Usage -> Imports by hand.
    A product X3 has is never changed. A BOM / route X3 has is changed only with update=True (estimators re-saving
    an estimate, James 26 Nov), and the plan lists every change first."""
    import x3_soap
    stop = out["stops"].append
    out["via"] = f"X3 import templates, web service pool {pool}"
    coming, known = set(), {}                    # parts whose product this publish creates; parts X3 was read for
    multi = len(run_parts(run)) > 1
    for what in ("product", "bom", "route", "cost"):
        tpl = x3_soap.BY_WHAT[what]
        stem = x3_soap.TEMPLATES[tpl][1]
        rec = {"what": what, "label": WHAT[what].replace("YA00408BOM", tpl).replace("(YITC)", f"({tpl})"), "template": tpl, "action": "stop",
               "why": "", "diff": [], "notes": [], "send": []}
        out["records"].append(rec)
        if what == "cost" and not any(f.endswith("_YITC.txt") for f in run.get("load_files") or []):
            rec.update(action="none", why="no cost file - the product is already in X3 (its cost stays), or the "
                                          "estimate has no unit cost (or was run before costs were added: run it again)")
            continue
        if what in ("bom", "route") and not (run.get("bom_rows") if what == "bom" else run.get("rou_rows")):
            rec.update(action="none", why="nothing in the estimate for this")
            continue
        fname = next((f for f in run.get("load_files") or [] if f.endswith(f"_{stem}.txt")), None)
        fpath = _run_file(run_dir, fname)
        if not fpath:
            rec["why"] = f"the load file (..._{stem}.txt) isn't in {run_dir} or its out folder"
            stop(f"{WHAT[what]}: {rec['why']}")
            continue
        try:
            groups = x3_soap.split_parts(what, x3_soap.file_lines(fpath))
        except (OSError, UnicodeDecodeError) as e:
            rec["why"] = f"couldn't read the file: {e}"
            stop(f"{WHAT[what]}: {rec['why']}")
            continue
        out["records"].pop()                     # one record per part (7 Dec: sub-parts first, then the parent)
        base = rec
        for part, lines in groups:
            rec = dict(base, part=part, label=base["label"] + (f" - {part}" if multi else ""), diff=[], notes=[],
                       send=[])
            out["records"].append(rec)
            try:
                P = x3_soap.prepare(c, tpl, lines, product_coming=part in coming,
                                    has_product=True if part in coming else known.get(part))
            except (SystemExit, OSError, UnicodeDecodeError) as e:
                rec["why"] = f"couldn't read X3 or the file: {e}"
                stop(f"{rec['label']}: {rec['why']}")
                continue
            if what == "product" and P.get("has_it") is not None:
                known[part] = P["has_it"]
            rec.update(file=fname, lines=len(P["lines"]), diff=P["diff"],
                       notes=P["notes"] + [f"not in the estimate: {g} - left in X3 as it is" for g in P["gone"]])
            if keep is not None:
                keep[(what, part)] = (P, fpath)
            n = len(P["lines"])
            if P["action"] == "stop":
                rec["why"] = "; ".join(P["stops"])
                stop(f"{rec['label']}: {rec['why']}")
            elif P["action"] == "skip":
                rec.update(action="skip", why="X3 already has this product - left as it is (products are never changed)"
                           if what == "product" else "; ".join(P["notes"]) or "nothing to send")
            elif P["action"] == "same":
                extra = [d.split(":", 1)[-1].split("(not in")[0].strip() for d in P.get("x3_only") or []]
                rec.update(action="skip", why=f"X3 already has this {what}, the same as the estimate"
                           + (f" - X3 also has {', '.join(extra)}, which isn't in the estimate: left in X3 (remove it "
                              "there by hand if it should go)" if extra else ""))
            elif P["action"] == "create":
                rec.update(action="import", why=f"new in X3 - {n} line{'s' if n != 1 else ''} through template {tpl}")
                if what == "product":
                    coming.add(part)
            elif update:
                rec.update(action="update", why=f"X3 has a different {what} - it will be updated: {len(P['diff'])} "
                                                "change(s)")
            else:
                rec.update(action="differs", why=f"X3 already has a different {what} ({len(P['diff'])} difference(s)) - "
                                                 "tick Update Sage X3 to change it to match the estimate")
    out["ok"] = not out["stops"]
    out["creates"] = sum(r["action"] == "import" for r in out["records"])
    out["updates"] = sum(r["action"] == "update" for r in out["records"])
    out["differs"] = sum(r["action"] == "differs" for r in out["records"])
    out["manual"] = []
    (Path(run_dir) / "x3_load_plan.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    return out


def _load_soap(run_dir, run, c, pool, log, by, update):
    import x3_soap
    keep = {}
    p = plan(run_dir, c, update=update, keep=keep)          # fresh: X3 is read again just before writing
    log["target"], log["via"] = p.get("target"), p.get("via")
    log["plan"] = {k: p[k] for k in ("ok", "stops", "creates", "updates", "differs") if k in p}
    if not p["ok"]:
        log["error"] = "Not loaded: " + " | ".join(p["stops"])
        return _save_log(run_dir, run, log)
    # 7 Dec (DAVE5): every part's product in one import, then every BOM, every route, the cost - the way Usage ->
    # Imports takes a file of many parts, so each sub-part is in X3 before the parent's BOM names it. One part: as before.
    for what in ("product", "bom", "route", "cost"):
        recs = [r for r in p["records"] if r["what"] == what]
        for rec in recs:
            if rec["action"] not in ("import", "update"):
                log["results"].append({"what": rec["what"], "part": rec.get("part"), "action": rec["action"],
                                       "why": rec["why"], "diff": rec.get("diff") or []})
        send = [r for r in recs if r["action"] in ("import", "update")]
        if not send:
            continue
        got = x3_soap.apply_many(c, pool, [keep[(r["what"], r.get("part"))][0] for r in send], by,
                                 keep[(send[0]["what"], send[0].get("part"))][1])
        bad = []
        for rec, res in zip(send, got):
            res.pop("raw", None) if res["ok"] else None
            log["results"].append({**res, "action": rec["action"], "label": rec["label"], "diff": rec.get("diff") or []})
            if not res["ok"]:
                bad.append((rec, res))
        if bad:
            rec, res = bad[0]
            left = [d for d in (res.get("left") or []) if not d.startswith("X3 ONLY")]
            log["error"] = ((f"{len(bad)} of {len(send)} parts: " if len(send) > 1 else "")
                            + f"{rec['label']}: X3 reported a problem (status {res['o_status']}"
                            + (f", {res['o_message']}" if res.get("o_message") else "") + ")"
                            + (f" - {len(left)} line(s) don't match the estimate after the import" if left else "")
                            + (f". X3 said: {res['messages'][0][1][:200]}" if res.get("messages") else "")
                            + ". Stopped here: nothing after it was sent."
                            + (f" X3's previous version is saved: {res['before_saved']}" if res.get("before_saved") else ""))
            return _save_log(run_dir, run, log)
        time.sleep(0.3)
    log["ok"] = True
    return _save_log(run_dir, run, log)


def status(env="mig"):
    ep = "LIVE" if env == "live" else x3_api.ENVS[env]["endpoint"]
    f, c = x3_api.live_file(CONF) if env == "live" else CONF, None
    out = {"setup": f.exists(), "config": str(f), "schema": None, "test_only": sorted(TEST_ENDPOINTS),
           "env": dict(key=env, **x3_api.ENVS[env])}
    if f.exists():
        try:
            c = x3_api.for_env(load_conf(CONF) if CONF.exists() else {"_file": str(CONF)}, env)
            out.update(site=c.get("site"), endpoint=c.get("endpoint"), user=c.get("user"))
            if env == "live":
                out["writes_from"] = writes_from(c)
            may_write(c)
            out["target_ok"] = True
        except (SystemExit, ValueError) as e:
            out["target_ok"], out["problem"] = False, str(e)
    sch = load_schema(ep)
    if sch:
        res = resolve(sch["schema"])
        out["schema"] = sch.get("as_at")
        out["can_create"] = {w: (".".join(res[w]["node"]) if res[w]["node"] else None) for w in MAP}
        out["gaps"] = {w: res[w].get("missing_ours", []) + res[w].get("required_not_covered", []) for w in MAP if res[w]["node"]}
    out["ready"] = bool(out.get("target_ok") and sch and all((out.get("can_create") or {}).values())
                        and not any((out.get("gaps") or {}).values()))
    import x3_soap
    pool = x3_soap.pool_for(c) if c else None
    if pool:                                   # 26 Nov: product, BOM and route through X3's import templates
        out.update(soap_pool=pool, can_create={"product": "template ZSDIITM", "bom": "template YA004BOMP",
                                               "route": "template ZSDIROU2"}, gaps={},
                   ready=bool(out.get("target_ok")))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    su = sub.add_parser("setup", help="the write connection: questions, or none with --client-id and --user")
    su.add_argument("--client-id", dest="client_id", default="")
    su.add_argument("--user", default="")
    su.add_argument("--site", default="")
    su.add_argument("--folder", default="")
    su.add_argument("--endpoint", default="")
    su.add_argument("--secret-from-clipboard", dest="secret_from_clipboard", action="store_true",
                    help="read the secret from the clipboard (copy it first); never type it into the console")
    sl = sub.add_parser("setup-live", help="23 Dec: live's own settings, read or write connection (asks nothing)")
    sl.add_argument("--app", choices=("read", "write"), required=True)
    for k in ("endpoint", "client-id", "user", "connector", "folder", "soap-pool"):
        sl.add_argument("--" + k, dest=k.replace("-", "_"), default="")
    sl.add_argument("--secret-from-clipboard", dest="secret_from_clipboard", action="store_true")
    lw = sub.add_parser("live-writes", help="show or set the day SDI Intelligence may start writing to live")
    lw.add_argument("--from", dest="from_", default="", help="YYYY-MM-DD")
    lw.add_argument("--off", action="store_true")
    lw.add_argument("--early", action="store_true", help="allow a day before go-live")
    lw.add_argument("--by", default="")
    m = sub.add_parser("mutations")
    m.add_argument("--json", action="store_true")
    m.add_argument("--env", choices=sorted(x3_api.ENVS), default="mig", help="mig = SDI Mig, uat = We are SDI")
    cf = sub.add_parser("create-fields", help="9 Dec: read-only - what X3 lets us create for these words (purchase "
                                              "invoice, receipt), with every input field; saved to a text file")
    cf.add_argument("words", nargs="*", default=["purchaseinvoice", "supplierinvoice", "purchasereceipt"])
    cf.add_argument("--env", choices=sorted(x3_api.ENVS), default="mig")
    cf.add_argument("--out")
    s = sub.add_parser("status")
    s.add_argument("--json", action="store_true")
    s.add_argument("--env", choices=sorted(x3_api.ENVS), default="mig")
    p = sub.add_parser("plan")
    p.add_argument("run_folder")
    p.add_argument("--json", action="store_true")
    p.add_argument("--update", action="store_true", help="plan to update a BOM / route X3 already has")
    ld = sub.add_parser("load")
    ld.add_argument("run_folder")
    ld.add_argument("--apply", action="store_true", help="without it, load only plans")
    ld.add_argument("--confirm", default="", help="the part code, typed again")
    ld.add_argument("--by", default="")
    ld.add_argument("--update", action="store_true", help="also update a BOM / route X3 already has (shown first)")
    ld.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "setup":
        return setup(a)
    if a.cmd == "setup-live":
        return setup_live(a)
    if a.cmd == "live-writes":
        return live_writes(a)
    if a.cmd == "mutations":
        return mutations(a)
    if a.cmd == "create-fields":
        return create_fields_cmd(a)
    if a.cmd == "status":
        st = status(a.env)
        print(json.dumps(st, indent=1) if a.json else "\n".join(f"{k}: {v}" for k, v in st.items()))
        return 0
    if a.cmd == "plan" or (a.cmd == "load" and not a.apply):
        out = plan(a.run_folder, update=a.update)
        if a.json:
            print(json.dumps(out, default=str))
        else:
            print(f"{out.get('code')}: {'OK to load' if out['ok'] else 'NOT loadable'} - {out.get('creates', 0)} create(s)"
                  + (f", {out.get('updates', 0)} update(s), {out.get('differs', 0)} different in X3 (not changed)"
                     if "updates" in out else ""))
            for r in out["records"]:
                print(f"  {r['label']:<28} {r['action'].upper():<7} {r['why']}")
                for n in r.get("notes") or []:
                    print(f"      {n}")
                for d in r.get("diff") or []:
                    print(f"      {d}")
            for s_ in out["stops"]:
                print("  STOP", s_)
        return 0 if out["ok"] else 1
    out = load(a.run_folder, a.confirm, a.by, update=a.update)
    if a.json:
        print(json.dumps(out, default=str))
    else:
        print(f"{out.get('code')}: {'LOADED' if out['ok'] else 'NOT LOADED'} {out.get('error', '')}")
        for r in out["results"]:
            print(f"  {WHAT[r['what']]:<28} {r['action']} {'' if r.get('ok') is None else ('ok' if r['ok'] else 'FAILED')}"
                  + (f"  (X3's previous version: {r['before_saved']})" if r.get("before_saved") else ""))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
