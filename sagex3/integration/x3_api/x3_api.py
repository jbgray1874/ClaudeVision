"""Read-only Sage X3 API client: GraphQL (Sage X3 Services) and REST (Syracuse $query). Written 20 Nov 2026.

It reads the data sets Live Orders needs straight from X3, with no browser and no Sage ID check. It
authenticates as a **connected application**: X3 Administration -> Authentication -> Connected
applications gives a client ID and a secret, and each request carries a short-lived token (a JWT
signed with that secret).

    python x3_api.py setup             # asks for the site, client ID, secret, user, endpoint; saves them privately
    python x3_api.py probe             # tries the URL / token forms and saves the one X3 accepts
    python x3_api.py diagnose          # if probe fails: how X3 answers each sign-in, and finds the token exchange
    python x3_api.py claims            # changes one thing in the token at a time, to see what X3 checks first
    python x3_api.py schema            # lists what the GraphQL API offers (works orders, stock, orders ...)
    python x3_api.py draft             # writes api_datasets.json for the pinned nodes (NODES) from the schema
    python x3_api.py pull --limit 3    # trial: 3 rows per data set to SDI_X3_samples, prints the column names
    python x3_api.py ping [--env uat]  # is X3 answering for SDI Mig / We are SDI? status codes only (22 Nov)
    python x3_api.py columns [names]   # the column names each data set will produce (no call to X3)
    python x3_api.py pull [names]      # pulls the data sets in api_datasets.json to the exports folder
    python x3_api.py rest ITMMASTER ITMMASTER --count 5          # one REST query
    python x3_api.py query my.graphql                            # one GraphQL query

**Read-only by design:** GraphQL mutations are refused, REST is GET only, and nothing here writes to X3.
Give the connected application's user an X3 profile with enquiry rights only, so X3 enforces it too.

**Private:** the settings file (%USERPROFILE%\\.sdi\\x3_api.json) holds the secret. Never in git or email.
The secret is never printed or logged.

Sage's documentation (developer.sage.com) could not be read from where this was written, so the exact
URL and token form are found by `probe` on the site itself, not assumed. Confirmed in public sources:
client ID + secret (shown once), a JWT signed with the secret (iss = client ID, iat / exp within the
connected application's token validity), sent as a Bearer token with an x-xtrem-endpoint header.
Found on our training site (20 Nov, `claims` test): endpoint X3ERPV12_SDIMIG, aud present but EMPTY, sub = the
allowed user's login; GraphQL at /xtrem/api.
"""
import argparse
import base64
import csv
import datetime as dt
import getpass
import hashlib
import hmac
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).parent
CONF = Path(os.environ.get("X3_API_CONFIG", Path.home() / ".sdi" / "x3_api.json"))
DATASETS = HERE / "api_datasets.json"
EXPORTS = Path(os.environ.get("X3_EXPORT_DIR", Path.home() / "SDI_X3_exports"))
GRAPHQL_PATHS = ["/xtrem/api", "/api", "/xtrem/graphql", "/graphql"]
MUTATION = re.compile(r"(^|[}\s])mutation\b\s*\w*\s*[({]", re.I)
# 23 Nov: 50 rows a request + 1 s pause took 45 min for SDI Mig's first run of the day (about 28,000 rows, mostly
# products / BOMs / routes). The 20 Nov overload was 200 rows x 159 fields with linked records; the LEAN field lists
# below are ~10-15 fields, so 200 a request is far lighter than that. Both can be set without a code change.
PAUSE = float(os.environ.get("X3_PAUSE", 0.3))    # seconds between pages
PAGE = int(os.environ.get("X3_PAGE", 200))        # rows per request
RETRY_WAITS = (15, 45, 120)                       # back off on 5xx / connection errors, then give that data set up

# The X3 environments the portal offers (James, 22 Nov: "SDI Mig / Stage choice ... We are SDI is the users' UAT").
# One site, one connected application: the endpoint picks the folder. Each environment's pulls go to their own
# exports folder, so the two never mix. Read-only here; x3_load.py decides what may be written.
# 23 Dec (Marc, 22 Dec: "This is the live (PROD) server that will be used on go-live"): LIVE is a third environment on its
# OWN server, so it has its own settings file beside this one (x3_api_live.json: its endpoint, connected application and
# user). It joins the list below only once that file is there and complete (add_live) - until then nothing offers it.
# Live is always told apart by its SITE, never by the endpoint's name: PROD may use the same names as training.
LIVE_SITE = "https://sdi-displays-prd.uk.sagex3.com"
GO_LIVE = "2027-01-04"
ENVS = {
    "mig": {"label": "SDI Mig (test)", "tag": "MIG", "endpoint": "X3ERPV12_SDIMIG", "folder": "SDIMIG"},
    "uat": {"label": "We are SDI (UAT)", "tag": "UAT", "endpoint": "X3ERPV12_ACUX3", "folder": "ACUX3"},
}


def exports_root(env=None):
    """SDI Mig keeps the original exports folder; any other environment gets <folder>_<TAG> beside it."""
    return EXPORTS if env in (None, "", "mig") else EXPORTS.with_name(f"{EXPORTS.name}_{ENVS[env]['tag']}")


def for_env(c, env):
    """The settings with that environment's endpoint (this run only; the saved settings are not changed). Live: its own
    settings file, whole - nothing of training's goes to live, and nothing of live's to training."""
    if env in (None, ""):
        return c
    if env == "live":
        return live_settings(c.get("_file"))
    if is_live(c):
        raise SystemExit(f"Refused: live's settings can't be used for {ENVS[env]['label']}")
    return dict(c, endpoint=ENVS[env]["endpoint"], folder=ENVS[env]["folder"])


# ---------------------------------------------------------------- settings
def load_conf():
    if not CONF.exists():
        sys.exit(f"No settings yet: run  python x3_api.py setup   (they go in {CONF})")
    return dict(json.loads(CONF.read_text()), _file=str(CONF))


def save_conf(c):
    f = live_file(c.get("_file")) if is_live(c) else CONF
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({k: v for k, v in c.items() if not k.startswith("_")}, indent=2))
    try:
        os.chmod(f, 0o600)
    except OSError:
        pass


def is_live(c):
    return str((c or {}).get("site") or "").rstrip("/").lower() == LIVE_SITE


def live_file(conf=None):
    """x3_api.json -> x3_api_live.json; x3_load.json -> x3_load_live.json (the write connection's)."""
    p = Path(conf or CONF)
    return p.with_name(p.stem + "_live.json")


def live_settings(conf=None):
    """Live's own settings, or a plain reason why it can't be used yet."""
    f = live_file(conf)
    if not f.exists():
        raise SystemExit(f"Live Sage X3 isn't set up yet: no {f} (x3_load.py setup-live)")
    c = json.loads(f.read_text())
    gaps = [k for k in ("site", "endpoint", "client_id", "user", "secret") if not c.get(k)]
    if gaps:
        raise SystemExit(f"Live Sage X3's settings aren't complete: {', '.join(gaps)} missing in {f}")
    if not is_live(c):
        raise SystemExit(f"Refused: {f} must point at {LIVE_SITE}, not {c['site']}")
    return dict(c, _file=str(conf or CONF))


def add_live():
    """Live joins the environments only when its read settings are there and complete. True if it's in the list."""
    try:
        c = live_settings()
    except (SystemExit, OSError, ValueError):
        ENVS.pop("live", None)
        return False
    ENVS["live"] = {"label": "We are SDI (LIVE)", "tag": "LIVE", "endpoint": c["endpoint"],
                    "folder": c.get("folder") or c["endpoint"]}
    return True


add_live()


def setup(_):
    c = json.loads(CONF.read_text()) if CONF.exists() else {}
    ask = lambda k, q, d="": input(f"{q} [{c.get(k, d)}]: ").strip() or c.get(k, d)
    c["site"] = ask("site", "Site address", "https://sdi-displays-trn.uk.sagex3.com").rstrip("/")
    c["folder"] = ask("folder", "X3 folder", "SDIMIG")
    c["endpoint"] = ask("endpoint", "Endpoint name (Administration -> Endpoints, the one for that folder)", c["folder"])
    c["connector"] = ask("connector", "X3 Connector chosen on the connected application", "x3-services_X3ERPV12")
    c["client_id"] = ask("client_id", "Connected application client ID")
    c["user"] = ask("user", "X3 user the connected application runs as (its login)")
    s = getpass.getpass("Connected application secret (typing is hidden; Enter keeps the saved one): ").strip()
    if s:
        c["secret"] = s
    c["token_seconds"] = int(ask("token_seconds", "Token lifetime in seconds (<= the app's token validity)", 300))
    save_conf(c)
    print(f"Saved to {CONF} - private: never in git or email. Next: python x3_api.py probe")


# ---------------------------------------------------------------- token
def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def make_jwt(c, aud=None):
    """HS256 JWT signed with the connected application's secret (no third-party library needed)."""
    now = int(time.time())
    # NO jti: with a token ID, X3 looks the token up in its own issued-token list, finds nothing and fails with
    # "Cannot read properties of null (reading 'info')" (20 Nov, training). The claims test without jti got in.
    # The whole life (exp - iat) must stay inside the connected application's "Tokens validity" (300 s here):
    # iat now-30 / exp now+300 = 330 s got "Error 27: Invalid token"; the claims test's 270 s got in (20 Nov).
    life = max(60, int(c.get("token_seconds", 300)) - 30)
    claims = {"iss": c["client_id"], "sub": c["user"], "iat": now - 30, "exp": now - 30 + life}
    aud = c.get("aud", "empty") if aud is None else aud
    if aud == "empty":                       # what X3 accepts (20 Nov, training): aud present but empty
        claims["aud"] = ""
    elif aud == "endpoint":
        claims["aud"] = c["endpoint"]
    elif aud == "connector":
        claims["aud"] = c.get("connector", "")
    elif aud == "url":
        claims["aud"] = c["site"] + c.get("graphql_path", GRAPHQL_PATHS[0])
    elif aud:
        claims["aud"] = aud
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64(json.dumps(claims, separators=(",", ":")).encode())
    sig = hmac.new(c["secret"].encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
    return f"{head}.{body}.{_b64(sig)}"


_TOKEN = {}                       # (site, client, endpoint) -> {tok, exp}
_TOKEN_LOCK = threading.Lock()    # 8 Dec: the portal's real-time workers (one per environment) share this process


def bearer(c, aud=None):
    """The token to send. If diagnose found an exchange (token_url), swap our signed JWT for X3's access token
    (cached until shortly before it expires, one per connection and environment); otherwise send the signed JWT."""
    if not c.get("token_url"):
        return make_jwt(c, aud)
    k = (c.get("site"), c.get("client_id"), c.get("endpoint"))
    with _TOKEN_LOCK:
        t = _TOKEN.get(k) or {}
        if t.get("exp", 0) > time.time() + 20:
            return t["tok"]
        code, _, text = exchange(c, c["token_url"], c["token_mode"])
        try:
            out = json.loads(text)
            tok = out["access_token"]
        except (ValueError, KeyError, TypeError):
            raise SystemExit(f"Token exchange {code}: {redact(text)[:300]}")
        _TOKEN[k] = dict(tok=tok, exp=time.time() + int(out.get("expires_in") or c.get("token_seconds", 300)))
        return tok


TOKEN_PATHS = ["/auth/oauth2/token", "/oauth2/token", "/auth/token", "/xtrem/auth/token", "/api/auth/token",
               "/auth/oauth/token", "/oauth/token", "/token", "/xtrem/token", "/syracuse-main/token"]
TOKEN_MODES = ["jwt-bearer", "client-credentials", "client-credentials-basic", "json-credentials"]


def exchange(c, path, mode):
    url = c["site"] + path
    h = {"Accept": "application/json", "User-Agent": "sdi-x3-readonly/1"}
    if mode == "jwt-bearer":
        data = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                       "assertion": make_jwt(c)}).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
    elif mode == "client-credentials":
        data = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": c["client_id"],
                                       "client_secret": c["secret"]}).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
    elif mode == "client-credentials-basic":
        data = urllib.parse.urlencode({"grant_type": "client_credentials"}).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
        h["Authorization"] = "Basic " + base64.b64encode(f"{c['client_id']}:{c['secret']}".encode()).decode()
    else:
        data = json.dumps({"grant_type": "client_credentials", "client_id": c["client_id"],
                           "client_secret": c["secret"], "user": c["user"]}).encode()
        h["Content-Type"] = "application/json"
    return raw("POST", url, h, data)


def redact(text):
    """Hide anything token-like before printing (access tokens, JWTs, secrets)."""
    return re.sub(r"[A-Za-z0-9_\-+/=.]{24,}", lambda m: f"<{len(m.group(0))} chars hidden>", text or "")


def raw(method, url, hdrs, data=None, timeout=60):
    if method not in ("GET", "POST"):
        raise ValueError("read-only client")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as e:
        return 0, {}, str(e)


def diagnose(_):
    """Work out how X3 wants to be signed in to. Prints status codes and X3's messages, never a secret or token."""
    c = load_conf()
    gq = c["site"] + "/xtrem/api"
    body = json.dumps({"query": "{ __typename }"}).encode()
    base = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "sdi-x3-readonly/1",
            "x-xtrem-endpoint": c.get("endpoint", "")}

    def show(label, code, hd, text):
        www = hd.get("WWW-Authenticate") or hd.get("www-authenticate") or ""
        loc = hd.get("Location") or hd.get("location") or ""
        print(f"  {label:<44} {code}  {redact(text)[:140].strip()}" + (f"  [WWW-Authenticate: {redact(www)}]" if www else "")
              + (f"  [-> {loc[:80]}]" if loc else ""))

    print("A. How X3 answers different sign-ins on /xtrem/api:")
    show("no sign-in", *raw("POST", gq, base, body))
    show("Bearer not-a-token", *raw("POST", gq, dict(base, Authorization="Bearer abc"), body))
    show("JWT signed with a WRONG secret", *raw("POST", gq, dict(base, Authorization="Bearer " + make_jwt(dict(c, secret="wrong"))), body))
    show("JWT with an unknown client ID", *raw("POST", gq, dict(base, Authorization="Bearer " + make_jwt(dict(c, client_id="unknown"))), body))
    show("JWT, our client ID and secret", *raw("POST", gq, dict(base, Authorization="Bearer " + make_jwt(c)), body))
    print("B. Looking for the token exchange (where X3 issues its own access token):")
    for path in TOKEN_PATHS:
        for mode in TOKEN_MODES:
            code, hd, text = exchange(c, path, mode)
            if code == 404 and mode != TOKEN_MODES[0]:
                continue
            show(f"{path} {mode}", code, hd, text)
            try:
                tok = json.loads(text).get("access_token")
            except (ValueError, AttributeError):
                tok = None
            if code == 200 and tok:
                for eh in (True, False):
                    h = dict(base, Authorization="Bearer " + tok)
                    if not eh:
                        h.pop("x-xtrem-endpoint")
                    for gpath in ("/xtrem/api", "/xtrem/graphql"):
                        code2, hd2, text2 = raw("POST", c["site"] + gpath, h, body)
                        show(f"   access token -> {gpath} {'with' if eh else 'no'} endpoint", code2, hd2, text2)
                        if code2 == 200 and '"data"' in text2:
                            c.update(token_url=path, token_mode=mode, graphql_path=gpath, endpoint_header=eh)
                            save_conf(c)
                            print(f"\nSIGNED IN: token from {path} ({mode}), GraphQL {gpath}. Saved. Next: python x3_api.py schema")
                            return
    print("\nNot signed in yet. Send Claude everything above (no secret or token is shown).")


def _jwt(claims, secret, head=None, alg="HS256"):
    h = _b64(json.dumps(head or {"alg": alg, "typ": "JWT"}, separators=(",", ":")).encode())
    b = _b64(json.dumps(claims, separators=(",", ":")).encode())
    dig = {"HS256": hashlib.sha256, "HS512": hashlib.sha512}.get(alg, hashlib.sha256)
    return f"{h}.{b}.{_b64(hmac.new(secret.encode(), f'{h}.{b}'.encode(), dig).digest())}"


def claims_test(_):
    """Change one thing in the token at a time; a different message from X3 shows what it checks first.
    Prints status codes and X3's messages only - never the secret or a token."""
    c = load_conf()
    now = int(time.time())
    base = {"iss": c["client_id"], "sub": c["user"], "aud": c["endpoint"], "iat": now - 30, "exp": now + 240}   # 270 s life
    gq = c["site"] + "/xtrem/api"
    rest = f"{c['site']}/api1/x3/erp/{c['folder']}/ITMMASTER?representation=ITMMASTER.$query&count=1"
    body = json.dumps({"query": "{ __typename }"}).encode()
    hdr = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "sdi-x3-readonly/1",
           "x-xtrem-endpoint": c["endpoint"]}
    drop = lambda k: {x: v for x, v in base.items() if x != k}
    cases = [
        ("baseline (iss, sub, aud=endpoint, iat, exp)", base, {}),
        ("sub = a user that doesn't exist", dict(base, sub="NOSUCHUSER"), {}),
        ("no sub", drop("sub"), {}),
        ("no aud", drop("aud"), {}),
        ("aud empty", dict(base, aud=""), {}),
        ("no iss", drop("iss"), {}),
        ("client_id claim instead of iss", dict(drop("iss"), client_id=c["client_id"]), {}),
        ("iat / exp in milliseconds", dict(base, iat=(now - 30) * 1000, exp=(now + 240) * 1000), {}),
        ("expired token", dict(base, iat=now - 900, exp=now - 600), {}),
        ("header without typ", base, {"head": {"alg": "HS256"}}),
        ("header with kid = client ID", base, {"head": {"alg": "HS256", "typ": "JWT", "kid": c["client_id"]}}),
        ("signed HS512", base, {"alg": "HS512"}),
    ]
    print("Each line: what was changed -> X3's status and message (GraphQL /xtrem/api)")
    for label, cl, kw in cases:
        tok = _jwt(cl, c["secret"], **kw)
        code, hd, text = raw("POST", gq, dict(hdr, Authorization="Bearer " + tok), body)
        print(f"  {label:<46} {code}  {redact(text)[:130].strip()}")
    tok = _jwt(base, c["secret"])
    for label, url, h in [
        ("token as ?access_token= (no header)", gq + "?access_token=" + tok, hdr),
        ("REST GET with the baseline token", rest, {k: v for k, v in hdr.items() if k != "x-xtrem-endpoint"}),
        ("lower-case 'bearer'", gq, dict(hdr, Authorization="bearer " + tok)),
    ]:
        if "Authorization" not in h and "access_token" not in url:
            h = dict(h, Authorization="Bearer " + tok)
        code, hd, text = raw("GET" if "api1" in url else "POST", url, h, None if "api1" in url else body)
        print(f"  {label:<46} {code}  {redact(text)[:130].strip()}")
    print("\nSend Claude everything above (no secret or token is shown).")


def headers(c, aud=None, endpoint_header=True):
    h = {"Authorization": "Bearer " + bearer(c, aud), "Accept": "application/json",
         "Content-Type": "application/json", "User-Agent": "sdi-x3-readonly/1"}
    if endpoint_header and c.get("endpoint"):
        h["x-xtrem-endpoint"] = c["endpoint"]
    return h


def http(method, url, hdrs, body=None, timeout=60):
    if method != "POST" and method != "GET":
        raise ValueError("read-only client: GET / POST (GraphQL queries) only")
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as e:
        return 0, str(e)


# ---------------------------------------------------------------- GraphQL
class X3Unavailable(SystemExit):
    """X3 didn't answer at all for this endpoint (connection error / 5xx such as '503 no available server'), after the
    retries. 22 Nov, We are SDI: every data set then waited ~3 minutes for the same answer - the pull now stops."""


class GqlError(SystemExit):
    """X3 answered with GraphQL errors. Keeps X3's error list (with each error's path) and any partial data."""
    def __init__(self, msg, errors=None, data=None):
        super().__init__(msg)
        self.errors, self.data = errors or [], data


def gql(c, query, variables=None):
    if MUTATION.search(query):
        raise SystemExit("Refused: this client is read-only (no GraphQL mutations).")
    url = c["site"] + c.get("graphql_path", GRAPHQL_PATHS[0])
    for wait in RETRY_WAITS + (None,):
        code, text = http("POST", url, headers(c, endpoint_header=c.get("endpoint_header", True)),
                          {"query": query, "variables": variables or {}}, timeout=120)
        if (code == 0 or code >= 500) and wait is not None:   # X3 struggling: back off, don't push on
            print(f"   X3 answered {code} ({redact(text)[:80]}) - waiting {wait}s before one more try")
            time.sleep(wait)
            continue
        break
    try:
        out = json.loads(text)
    except ValueError:
        if code == 0 or code >= 500:                         # no GraphQL answer at all: X3 isn't there for us
            raise X3Unavailable(f"Sage X3 isn't answering for endpoint {c.get('endpoint')}: {code} "
                                f"{redact(text)[:120].strip()}")
        raise SystemExit(f"GraphQL {code}: not JSON - {text[:300]}")
    if not isinstance(out, dict):
        raise SystemExit(f"GraphQL {code}: {text[:300]}")
    if code != 200 or out.get("errors"):
        raise GqlError(f"GraphQL {code}: {json.dumps(out.get('errors') or out)[:600]}", out.get("errors"), out.get("data"))
    return out["data"]


def probe(a):
    """Try each URL / audience / header form with a harmless query; save the first one X3 accepts."""
    c = for_env(load_conf(), "live" if getattr(a, "live", False) else None)
    tried, found = [], None
    forms = [(p, a, e) for p in ([c["graphql_path"]] if c.get("graphql_path") else []) + GRAPHQL_PATHS
             for a in ("empty", "endpoint", "connector", "url", "") for e in (True, False)]
    for path, aud, eh in dict.fromkeys(forms):
        cc = dict(c, graphql_path=path)
        code, text = http("POST", c["site"] + path, headers(cc, aud, eh), {"query": "{ __typename }"})
        tried.append((path, aud or "none", "x-xtrem-endpoint" if eh else "-", code, text[:160].replace("\n", " ")))
        if code == 200 and '"data"' in text and '"errors"' not in text:
            found = (path, aud, eh)
            break
    if found:
        c.update(graphql_path=found[0], aud=found[1], endpoint_header=found[2])
        save_conf(c)
        print(f"GraphQL OK: {c['site']}{found[0]}  (aud={found[1] or 'none'}, "
              f"endpoint header={'yes' if found[2] else 'no'}) - saved")
    else:
        print("GraphQL: no form accepted. What X3 said (send this to Claude; it holds no secret):")
        for t in tried:
            print("  ", *t)
    # REST, with the same token
    url = f"{c['site']}/api1/x3/erp/{c['folder']}/ITMMASTER?representation=ITMMASTER.$query&count=1"
    code, text = http("GET", url, headers(c, endpoint_header=False))
    print(f"REST {code}: {'OK' if code == 200 else text[:200]}")
    if code == 200:
        c["rest_ok"] = True
        save_conf(c)


INTROSPECT = """{ __schema { queryType { name } types { name kind fields { name
  type { name kind ofType { name kind ofType { name kind ofType { name kind } } } } } } } }"""


def _base(t):
    while t.get("ofType"):
        t = t["ofType"]
    return t


def load_schema(c, refresh=False):
    f = CONF.parent / "x3_schema.json"
    if refresh or not f.exists():
        f.write_text(json.dumps(gql(c, INTROSPECT)))
    s = json.loads(f.read_text())["__schema"]
    return s["queryType"]["name"], {t["name"]: t for t in s["types"]}


def schema(a):
    c = load_conf()
    root, types = load_schema(c, refresh=True)
    words = [w.lower() for w in (a.words or ["work", "manuf", "mfg", "stock", "salesorder", "purchaseorder",
                                             "product", "item", "billofmaterial", "bom", "routing", "operation"])]
    print(f"Schema saved ({len(types)} types). Data reachable from the root:")
    for top in types[root]["fields"] or []:
        tt = types.get(_base(top["type"])["name"], {})
        for f in tt.get("fields") or []:
            hit = any(w in f["name"].lower() for w in words)
            print(f"  {'*' if hit else ' '} {top['name']}.{f['name']}")
    print("* = matches", ", ".join(words))


# ---------------------------------------------------------------- draft data sets from the schema
SCALAR = {"SCALAR", "ENUM"}


def selection(types, tname, depth, seen=()):
    """Scalars of a type; object references one level deeper (their scalars only); connections skipped."""
    out = []
    for f in types.get(tname, {}).get("fields") or []:
        b = _base(f["type"])
        if b["kind"] in SCALAR:
            out.append(f["name"])
        elif b["kind"] == "OBJECT" and depth > 0 and b["name"] not in seen and not _is_conn(types, b["name"]):
            plain = [x for x in selection(types, b["name"], 0, seen + (tname,)) if "{" not in x]
            sub = [x for x in ("code", "id", "_id", "number", "name", "description", "localizedDescription") if x in plain][:3] or plain[:2]
            if sub:
                out.append(f"{f['name']} {{ {' '.join(sub)} }}")
    return out


def _is_conn(types, tname):
    fs = {f["name"] for f in types.get(tname, {}).get("fields") or []}
    return "query" in fs or "edges" in fs


# The X3 GraphQL nodes Live Orders reads, as listed by `schema` on our training site (20 Nov). Pinned, because
# matching by name picks the wrong ones (workOrderMaterialLine before workOrder). Line nodes are read directly.
NODES = {
    "works_orders":  ["x3Manufacturing", "workOrder"],
    "wo_products":   ["x3Manufacturing", "workOrderProductLine"],
    "wo_materials":  ["x3Manufacturing", "workOrderMaterialLine"],
    "wo_operations": ["x3Manufacturing", "workOrderOperationLine"],
    "stock":         ["x3StockData", "stock"],
    "so_lines":      ["x3Sales", "salesOrderLine"],
    "po_lines":      ["x3Purchasing", "purchaseOrderLine"],
    "products":      ["x3MasterData", "product"],
    "boms":          ["x3ManufacturingData", "manufacturingBomLine"],
    "routes":        ["x3Manufacturing", "routingOperation"],
    "work_centres":  ["x3ManufacturingData", "workCenter"],
    # 1 Dec (schema + fields on We are SDI): Daily Sales' Invoiced and DNI tabs, Commercial Invoices' pick tickets,
    # and the customer's sales reps / statistical groups (the account manager and report line in X3)
    "sales_invoices":       ["x3Sales", "salesInvoice"],
    "sales_invoice_lines":  ["x3Sales", "salesInvoiceLine"],
    "deliveries":           ["x3Sales", "salesDelivery"],
    "delivery_lines":       ["x3Sales", "salesDeliveryLine"],
    "pick_tickets":         ["x3Stock", "pickTicket"],
    "pick_ticket_lines":    ["x3Stock", "pickTicketLine"],
    "customer_reps":        ["x3MasterData", "customerSalesReps"],
    "customer_stat_groups": ["x3MasterData", "customerStatisticalGroups"],
    # 1 Dec (x3_fields2.txt): customer names / EORI / VAT for Daily Sales and Commercial Invoices; the product's
    # weight and commodity code (intrastatCommodity) for Commercial Invoices. Country of origin isn't on the product
    # node - SCRUM-374.
    "customers":            ["x3MasterData", "customer"],
    "products_customs":     ["x3MasterData", "product"],
    # 1 Dec (x3_fields3.txt): addresses for Commercial Invoices
    "customer_addresses":     ["x3MasterData", "customerAddress"],
    "customer_address_lines": ["x3MasterData", "customerAddressAddressLines"],
    "ship_to_addresses":      ["x3MasterData", "shipToCustomerAddress"],
    "delivery_address_lines": ["x3Sales", "salesDeliveryShipToCustomerAddressLines"],
    # 2 Dec (x3_fields on We are SDI): the project - name, category, status - for Prototype Orders
    "projects":               ["x3ProjectManagement", "project"],
    # 2 Dec (fields x3MasterData.supplier on SDI Mig): the suppliers a target holds, for the transaction reload's check
    "suppliers":              ["x3MasterData", "supplier"],
    # 9 Dec (SCRUM-384, Farhana's Capture process on Sage X3: each invoice line to the DELIVERY booked in for it - its
    # quantity awaiting invoice - and the invoice not already in Sage X3). Nodes and fields as `find-fields` listed
    # them on the server (x3_fields_capture.txt, 9 Dec) - none guessed. Read-only.
    "po_receipt_lines":       ["x3Purchasing", "purchaseReceiptLine"],
    "po_receipts":            ["x3Purchasing", "purchaseReceipt"],
    "purchase_invoices":      ["x3Purchasing", "purchaseInvoice"],
    "supplier_invoices":      ["x3Finance", "supplierInvoice"],
    # 9 Dec (step 6 - the portal creates the purchase invoice): the invoice types set up in this Sage X3, to choose from
    "purchase_invoice_types": ["x3PurchasingData", "purchaseInvoiceType"],
    # 9 Dec (Claire, Finance: map Access's trial balance to the Sage X3 codes): the chart of accounts - node and fields
    # as `find-fields account` listed them on the server (x3_fields_accounts.txt, 9 Dec). Read-only.
    "gl_accounts":            ["x3FinanceData", "account"],
    # 10 Dec (SCRUM-393, Finance's reconciliation): the customer and supplier OPEN ITEMS Sage X3 holds - what's owed and
    # what's paid against each - for the debtors side (SDI Mig has no sales invoices: the loaded debtors are open items
    # only). Node and fields as `find-fields customerinvoice openitem` listed them on the server
    # (x3_fields_customer_items.txt, 10 Dec) - none guessed. Read-only.
    "open_items":             ["x3FinanceData", "openItem"],
}
LIVE_ORDERS = {"works_orders", "wo_products", "wo_materials", "wo_operations", "stock", "so_lines", "po_lines", "products",
               "boms", "routes"}
# Only the fields Live Orders uses (x3_columns.json) - asking for all 159-182 fields with their linked records
# overloaded X3 Services on 20 Nov. `draft --all` writes every field instead (for exploring, with --limit).
LEAN = {
    "works_orders":  "number orderStatus productionSite { code } startDate endDate plannedQuantity totalCompletedQuantity "
                     "remainingQuantity allocationStatus _createStamp",
    "wo_products":   "workOrder { number } lineNumber product { code } majorProductVersion { code } salesOrder customer { code } "
                     "workOrderStatus lineStatus expectedQuantity releaseQuantity totalCompletedQuantity actualRejectedQuantity "
                     "remainingQuantity _createStamp startDate endDate",
    "wo_materials":  "number { number } lineNumber { _id } bomSequence product { code } requirementDate requiredQuantity "
                     "consumedQuantity allocatedQuantity shortageQuantity materialStatus allocationStatus",
    "wo_operations": "workOrder { number } operationNumber expectedWorkCenter { code } operationStatus startDate endDate "
                     "setupTime runTime unitTime expectedQuantity completedQuantity "
                     # 6 Dec (LO-13): from `fields x3Manufacturing.workOrderOperationLine` on We are SDI
                     "operationDescription timeUnit baseQuantity completedSetupTime",
    "stock":         "stockSite { code } product { _id } lot location { code } status { code } quantityInStockUnit "
                     "allocatedQuantity availableQuantity",
    "so_lines":      "salesOrder { id } lineNumber salesSite { code } shippingSite { code } soldToCustomer { _id } orderDate "
                     "requestedDeliveryDate product { code } productDescriptionInUserLanguage salesUnit { code } "
                     "quantityInSalesUnitOrdered quantityInSalesUnitDelivered grossPrice lineStatus",
    "po_lines":      "purchaseOrder { id } lineNumber purchaseSite { code } receiptSite { code } orderFromSupplier { _id } "
                     "orderDate product { code } productDescriptionInUserLanguage purchaseUnit { code } "
                     "quantityInPurchaseUnitOrdered quantityInPurchaseUnitReceived remainingQuantityToReceiveInPurchaseUnit "
                     "expectedReceiptDate grossPrice currency { code } isClosed lineStatus",
    "products":      "code productCategory { code } localizedDescription1 localizedDescription2 localizedDescription3 "
                     "stockUnit { code } productStatus isManufactured isPurchased",
    "boms":          "parentProduct { code } bomCode { _id } sequence componentProduct { code } linkQuantity "
                     "linkQuantityInBomUnit unit { code } validityStartDate validityEndDate",
    "routes":        "product { code } site { code } routing { _id } operationNumber alternateIndex mainWorkCenter { code } "
                     "operationDescription setupTime runTime rate baseQuantity managementUnit runTimeType",
    "work_centres":  "code description manufacturingSite { code } workCenterGroup { code }",
    # 1 Dec: only names `fields` listed on We are SDI (x3_fields.txt) - none guessed
    "sales_invoices":       "id invoiceType { code } category debitOrCredit status invoiceDate accountingDate "
                            "currency { code } soldToCustomer { _id } billToCustomer { _id } totalAmountExcludingTax "
                            "totalAmountExcludingTaxInCompanyCurrency salesSite { code } customerSourceDocument",
    "sales_invoice_lines":  "salesInvoice { id } lineNumber salesOrder { id } salesOrderLineNumber salesDelivery { id } "
                            "billToCustomer { _id } product { code } productDescriptionInUserLanguage salesRep1 { name } "
                            "quantityInSalesUnitInvoiced netPrice lineAmountExcludingTax invoiceDate lineType project { id }",
    "deliveries":           "id shipmentDate deliveryDate soldToCustomer { _id } currency { code } isInvoiced isValidated "
                            "salesInvoice { id } linesAmountExcludingTax linesAmountExcludingTaxInCompanyCurrency "
                            "salesOrder { id } shippingSite { code } incoterm { code } shipToCustomerAddress { _id } "
                            "shipToCustomerPostalCode shipToCustomerCity shipToCustomerCountryName "
                            "billToCustomerAddress { code } billToCustomerPostalCode billToCustomerCity "
                            "billToCustomerCountryName",
    "delivery_lines":       "salesDelivery { id } lineNumber salesOrder { id } salesOrderLineNumber soldToCustomer { _id } "
                            "product { code } productDescriptionInUserLanguage shipmentDate quantityInSalesUnitDelivered "
                            "quantityInStockUnitInvoiced salesUnitToStockUnitConversionFactor netPrice salesRep1 { name } "
                            "project { id } lineType",
    "pick_tickets":         "id stockSite { code } pickListNumber salesDelivery deliveryType { code } soldToCustomer { code } "
                            "shipToCustomerAddress { _id } shipmentDate deliveryDate pickTicketStatus isPacked "
                            "numberOfPackages grossWeight netWeight weightUnit { code }",
    "pick_ticket_lines":    "pickTicket pickTicketLine sourcePickTicketType sourcePickTicket sourcePickTicketLine lineType "
                            "product { code } productDescription quantityInStockUnit stockUnit { code } allocatedQuantity "
                            "canceledLine",
    "customer_reps":        "code denormalizedIndex salesRep { _id name }",
    "customer_stat_groups": "code denormalizedIndex value { code description }",
    "customers":            "_id companyName1 shortCompanyName country { code } currency { code } customerCategory { code } "
                            "europeanUnionVatNumber vatNumber economicOperatorRegistrationAndIdNumber isActive "
                            "accountingCode { _id localizedDescription } taxRule { code }",   # 2 Dec (fields x3MasterData.customer): _id is a
                            # record key (one per customer), so the description says which code (STD / EU / ID)
    "suppliers":            "_id companyName1 shortCompanyName country { code } currency { code } isActive "
                            "accountingCode { _id localizedDescription } europeanUnionVatNumber vatNumber siteIdentificationNumber "
                            "taxRule { code }",   # 9 Dec (fields x3MasterData.customer / supplier): the VAT code Sage applies (Claire)
    "gl_accounts":          "code localizedDescription localizedShortDescription chartOfAccounts { code } classification "
                            "isActive isControlAccount",
    "products_customs":     "code localizedDescription1 productWeight weightUnit { code } intrastatCommodity",
    "customer_addresses":     "customer { _id } code description zipCode city countryName country { code } isDefault",
    "customer_address_lines": "customer code denormalizedIndex addressLine",
    "ship_to_addresses":      "customer { _id } shipToAddress { code } incoterm { code } europeanUnionVatNumber isActive",
    "delivery_address_lines": "id denormalizedIndex addressLine",
    # 2 Dec: only names `fields` listed for x3ProjectManagement.project on We are SDI
    "projects":               "id localizedDescription localizedShortDescription category { code description } "
                              "customer { _id } salesRepresentative { name } projectStatus type isClosed isActive "
                              "openingDate startDate endDate dueDate",
    # 9 Dec (x3_fields_capture.txt): a receipt line - what Goods In booked in against a PO line, and how much of it is
    # already invoiced; the receipt's header holds the supplier's delivery note (supplierPackingSlip)
    "po_receipt_lines":       "_id purchaseReceipt { id } lineNumber receiptDate purchaseOrder { id } purchaseOrderLine { _id } "
                              "purchaseOrderSequence supplier { _id } billBySupplier { _id } product { code } "
                              "productDescriptionInUserLanguage purchaseUnit { code } quantityInPurchaseUnitReceived "
                              "quantityInPurchaseUnitRejected quantityInPurchaseUnitReturned quantityInPurchaseUnitInvoiced "
                              "isInvoiced grossPrice netPrice currency { code } lineAmountExcludingTax",
    "po_receipts":            "id receiptDate supplier { _id } supplierPackingSlip supplierPackingSlipDate invoicedStatus "
                              "numberOfLines numberOfLinesFullyInvoiced currency { code } totalAmountExcludingTax",
    # the supplier's invoice number as Sage X3 holds it, for "already in Sage X3": purchase invoices (matched to POs /
    # receipts) and the supplier invoices of the ledger (the open items loaded at go-live are there too)
    "purchase_invoices":      "id invoiceType { code } category status matchStatus debitOrCredit supplierSourceDocument "
                              "sourceDocumentDate invoiceNumber billBySupplier { _id } currency { code } "
                              "totalAmountExcludingTax totalAmountIncludingTax accountingDate",
    "supplier_invoices":      "id invoiceType { code } category status debitOrCredit supplierSourceDocument sourceDocumentDate "
                              "invoiceNumber billBySupplier { _id } currency { code } totalAmountIncludingTax accountingDate",
    "purchase_invoice_types": "code localizedDescription purchaseInvoiceCategory invoiceCategory",
    "open_items":             "_id documentType { code } documentNumber lineNumber openItemLineNumber "
                              "businessPartner { code } businessPartnerType currency { code } dueDate sign "
                              "amountInCurrency amountInCompanyCurrency paidAmountInCurrency paidAmountInCompanyCurrency "
                              "site { code } company { code }",
}
# Pulled on request (Daily Sales' Build, Commercial Invoices), not by Live Orders' Regenerate
ON_REQUEST = {"sales_invoices", "sales_invoice_lines", "deliveries", "delivery_lines", "pick_tickets",
              "pick_ticket_lines", "customer_reps", "customer_stat_groups", "customers", "products_customs",
              "customer_addresses", "customer_address_lines", "ship_to_addresses", "delivery_address_lines", "projects", "suppliers",
              "po_receipt_lines", "po_receipts", "purchase_invoices", "supplier_invoices", "purchase_invoice_types",
              "open_items"}
# 25 Nov: fields Live Orders wants whose names in this X3 aren't confirmed. Each is tried once per pull with one row
# (a wrong name fails only that try) and added to the data set's fields only if X3 accepts it.
#  - stock: the product's code (the stock read product { _id } only; if _id isn't the part code, every works order
#    shows red - We are SDI, 23 Nov: 17 red, no green)
#  - so_lines: the customer's order reference and the currency, from the order header (or the line); and who entered
#    the order (1 Dec, Rachael: "indicate by initials who has loaded the job") - X3's creation user, its GraphQL name
#    unconfirmed, so each likely spelling is tried
#  - 2 Dec (Prototype Live Orders, LO-10): the project, with its name, on sales-order and purchase-order lines -
#    "project { id localizedDescription }", as `fields` lists it on We are SDI (2 Dec). Kept optional so a folder
#    without it (SDI Mig) still pulls
OPTIONAL = {
    "stock":    ["product { code }"],
    # 10 Dec: listed by find-fields on openItem, kept optional so a wrong reading of a field's shape costs only itself
    "open_items": ["controlAccount", "closedStatus", "openItemType", "postedStatus", "paymentDate"],
    "so_lines": ["salesOrder { customerOrderReference }", "salesOrder { currency { code } }", "currency { code }",
                 "shipmentDate",                         # 2 Dec (Rachael): the line's ship date = the live order date
                 "majorProductVersion { code }",         # 2 Dec (Dave): the revision ordered on the line
                 "_createUser { code name }",           # 2 Dec: who entered the line - the name `fields` lists on
                 "project { id localizedDescription }"],  # We are SDI (the 1 Dec guesses on the header didn't exist)
    "po_lines": ["project { id localizedDescription }",
                 # 7 Dec (Regional Revenue, James Ryan's UK sub-con jobs): what the line was raised for - confirmed by
                 # `fields x3Purchasing.purchaseOrderLine` on We are SDI (x3_fields_subcon.txt), none guessed
                 "workInProgressOrderNumber", "workOrderInProgressType", "salesOrder { id }",
                 # 9 Dec (SCRUM-384, x3_fields_capture.txt): the PO line's own key (receipt lines point at it), its net
                 # price after discounts, what's invoiced so far, and its matching tolerance - for the invoice match
                 "_id", "netPrice", "quantityInPurchaseUnitInvoiced", "numberOfReceipts", "numberOfInvoices",
                 "matchingTolerance { code }"],
    # 6 Dec (LO-13): confirmed by `fields x3Manufacturing.workOrderOperationLine` on We are SDI; also tried here so a
    # server whose api_datasets.json was drafted before 6 Dec still gets them
    "wo_operations": ["operationDescription", "timeUnit", "baseQuantity", "completedSetupTime",
                      # 7 Dec (Regional Revenue, UK sub-con work on works orders): confirmed by `fields
                      # x3Manufacturing.workOrderOperationLine` on We are SDI (x3_fields_subcon.txt), none guessed
                      "subcontract", "businessPartner { code }", "purchaseOrder", "subcontractWorkCenter { code }"],
    # 7 Dec (Marc Davies: the product accounting code - FG_MANUF / FG_OUTSRC / RAWMAT - sets the sales account):
    # confirmed by `fields x3MasterData.product` on We are SDI; for Regional Revenue's made / bought and ledger check
    "products": ["accountingCode { _id localizedDescription }",
                 "intrastatCommodity"],      # 15 Dec (SCRUM-374): the commodity code, for Search and Commercial Invoices
    # 9 Dec (SCRUM-384): each receipt's and purchase invoice's own link into Sage X3's screens (recordUrl, listed by
    # find-fields) - so the invoice screen can open the record in Sage X3. Optional: a refusal fails nothing.
    "po_receipts": ["recordUrl"],
    "purchase_invoices": ["recordUrl"],
}
# (2 Dec, fields on We are SDI: salesOrderLine and purchaseOrderLine have project { id _id localizedDescription };
#  workOrderProductLine has no project - only projectTaskNumber - so works orders link through their sales order)


def _has_field(fields, f):
    """Whether the selection already asks for f. A plain name (9 Dec: the PO line's own _id) counts only at the top
    level - "orderFromSupplier { _id }" doesn't ask for the line's _id; a selection with braces as before."""
    if "{" in f:
        return f in fields
    top = fields
    while True:
        new = re.sub(r"\{[^{}]*\}", " ", top)
        if new == top:
            return f in top.split()
        top = new


def with_optional(c, name, ds):
    """ds with whichever of OPTIONAL[name] this X3 accepts (one tiny read each). X3 not answering stops the pull as
    before; any other refusal just leaves that field out, said on the log line."""
    extra = [f for f in OPTIONAL.get(name, []) if not _has_field(ds.get("fields", ""), f)]
    if not extra or ds.get("class"):
        return ds
    keep, drop = [], []
    for f in extra:
        try:
            pull_graphql(c, dict(ds, fields=f"{ds['fields']} {f}"), limit=1)
            keep.append(f)
        except X3Unavailable:
            raise
        except (SystemExit, Exception):                  # noqa: BLE001 - X3 doesn't know that field: leave it out
            drop.append(f)
        time.sleep(PAUSE)
    print(f"{name}: optional fields - " + ", ".join([f"+ {k}" for k in keep] + [f"not in this X3: {d}" for d in drop]),
          flush=True)
    return dict(ds, fields=" ".join([ds["fields"]] + keep)) if keep else ds


def draft(a):
    """Write api_datasets.json from the schema: every pinned node with all its plain fields, and the code of each
    linked record (product.code, site.code ...). Live Orders' own data sets are enabled. Read-only queries only."""
    c = load_conf()
    root, types = load_schema(c)
    tops = {f["name"]: _base(f["type"])["name"] for f in types[root]["fields"] or []}
    found, missing = {}, []
    for name, (top, node) in NODES.items():
        holder = types.get(tops.get(top, ""), {})
        f = next((x for x in holder.get("fields") or [] if x["name"] == node), None)
        node_t = _node_type(types, _base(f["type"])["name"]) if f else None
        if not node_t:
            missing.append(f"{top}.{node}")
            continue
        sel = " ".join(selection(types, node_t, 1)) if a.all or name not in LEAN else LEAN[name]
        found[name] = {"path": [top, node], "fields": sel, "filter": "", "enabled": name in LIVE_ORDERS}
        print(f"  {name:<14} {top}.{node}: {len(flat_names(sel))} fields")
    out = DATASETS if not DATASETS.exists() or a.force else HERE / "api_datasets.draft.json"
    out.write_text(json.dumps(found, indent=2))
    print(f"Wrote {out}" + (f"; not in this site's schema: {', '.join(missing)}" if missing else ""))
    if out != DATASETS:
        print("api_datasets.json already exists - kept. Use  draft --force  to replace it.")


def fields_cmd(a):
    """The field names of X3 nodes (1 Dec: invoices, deliveries, pick tickets, customer reps for Daily Sales and
    Commercial Invoices) - from the schema `schema` saved, so no call to X3 and no data. Linked records show their code
    fields, e.g. salesRep { code }. Lists of lines are not shown (they are nodes of their own)."""
    c = load_conf()
    root, types = load_schema(c)
    tops = {f["name"]: _base(f["type"])["name"] for f in types[root]["fields"] or []}
    out = []
    for want in a.nodes:
        top, _, node = want.partition(".")
        holder = types.get(tops.get(top, ""), {})
        f = next((x for x in holder.get("fields") or [] if x["name"] == node), None)
        node_t = _node_type(types, _base(f["type"])["name"]) if f else None
        if not node_t:
            out.append(f"{want}: not in this X3's schema")
            continue
        sel = selection(types, node_t, 1)
        out.append(f"{want}: {len(sel)} fields")
        if getattr(a, "lists", False):               # 8 Dec: lists held inside each record (selection skips them)
            for x in types.get(node_t, {}).get("fields") or []:
                lt = _base(x["type"])["name"]
                if _is_conn(types, lt):
                    out.append(f"   list: {x['name']} -> {_node_type(types, lt) or lt}")
        line = "   "
        for item in sel:
            if len(line) + len(item) + 3 > 118 and line.strip():
                out.append(line.rstrip(" |"))
                line = "   "
            line += item + " | "
        out.append(line.rstrip(" |"))
    text = "\n".join(out)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
        print(f"Saved in {a.out}")


def find_fields(a):
    """9 Dec (SCRUM-384 - Farhana's Capture process: each invoice line to a DELIVERY's quantity awaiting invoice, then a
    purchase invoice on hold): every Sage X3 node whose name holds one of the words, with all its fields and the lists
    inside it, in one go. Reads the schema only (refreshed first - a read-only introspection; no data) and saves the
    answer in a text file to send back. Field names are taken from this, never guessed."""
    import argparse as _ap
    c = load_conf()
    root, types = load_schema(c, refresh=not a.saved)
    words = [w.lower() for w in a.words]
    nodes = []
    for top in types[root]["fields"] or []:
        holder = types.get(_base(top["type"])["name"], {})
        for f in holder.get("fields") or []:
            if any(w in f["name"].lower() for w in words):
                nodes.append(f"{top['name']}.{f['name']}")
    out = a.out or str(CONF.parent / "x3_fields_capture.txt")
    print(f"{len(nodes)} Sage X3 nodes whose name holds {', '.join(words)}:")
    for n in nodes:
        print("  " + n)
    print()
    fields_cmd(_ap.Namespace(nodes=nodes or ["-"], lists=True, out=out))


def _node_type(types, conn_t):
    """X3 node -> query(...) -> edges -> node: return the node's type name."""
    t = types.get(conn_t, {})
    for f in t.get("fields") or []:
        if f["name"] == "query":
            return _node_type(types, _base(f["type"])["name"])
        if f["name"] == "edges":
            edge = types.get(_base(f["type"])["name"], {})
            return next((_base(x["type"])["name"] for x in edge.get("fields") or [] if x["name"] == "node"), None)
    return conn_t if t.get("fields") else None


def _first_lines(types, node_t):
    for f in types.get(node_t, {}).get("fields") or []:
        if f["name"].lower() in ("lines", "orderlines", "detail", "details") and _is_conn(types, _base(f["type"])["name"]):
            return f["name"]
    return ""


# ---------------------------------------------------------------- pull
def flatten(d, pre=""):
    out = {}
    for k, v in (d or {}).items():
        key = f"{pre}{k}"
        if isinstance(v, dict) and "edges" not in v and "query" not in v:
            out.update(flatten(v, key + "."))
        elif not isinstance(v, (dict, list)):
            out[key] = v
    return out


def _edges(v):
    if isinstance(v, dict) and "query" in v:
        v = v["query"]
    return [e["node"] for e in (v or {}).get("edges", [])]


def _bad_edge(errors):
    """The first record X3 couldn't return, from its errors' paths [..., "edges", 21, "node", ...] -> (21, message)."""
    hits = []
    for e in errors or []:
        p = e.get("path") or []
        if "edges" in p:
            i = p.index("edges")
            if i + 1 < len(p) and isinstance(p[i + 1], int):
                hits.append((p[i + 1], e.get("message", "")))
    return min(hits) if hits else (None, "")


def pull_graphql(c, ds, page=PAGE, limit=0, notes=None):
    """Page through one X3 node. A record X3 can't return (20 Nov: routing operations with no main work centre -
    "RoutingOperation.mainWorkCenter: Mandatory property") fails its whole page, so: take the records before it,
    step over it by its cursor, carry on - and count what was skipped in  notes  (never silently)."""
    if limit:
        page = limit
    path, fields, flt, explode = ds["path"], ds["fields"], ds.get("filter", ""), ds.get("explode", "")
    sel = fields + (f" {explode} {{ query(first: 500) {{ edges {{ node {{ {ds.get('line_fields', '')} }} }} }} }}"
                    if explode and ds.get("line_fields") else "")

    def q(first, edge):
        args = f"first: {first}, after: $after" + (f", filter: {json.dumps(flt)}" if flt else "")
        return ("query($after: String) { " + " { ".join(path) + f" {{ query({args}) {{ edges {{ {edge} }} "
                "pageInfo { endCursor hasNextPage } } " + "}" * len(path) + " }")

    def conn_of(data):
        for p in path + ["query"]:
            data = (data or {}).get(p)
        return data

    rows, after, skipped, why = [], None, 0, ""
    partial = 0          # 8 Dec: pages X3 sent with part of a record missing (an error on a field or a list inside it)

    def take(conn):
        nonlocal skipped
        for e in conn.get("edges") or []:
            node = (e or {}).get("node")
            if node is None:                                   # partial answer: X3 nulled this record
                skipped += 1
                continue
            head = flatten(node)
            lines = _edges(node.get(explode)) if explode else []
            rows.extend([dict(head, **{f"{explode}.{k}": v for k, v in flatten(l).items()}) for l in lines] or [head])

    def done():
        if skipped and notes is not None:
            notes.append(f"skipped {skipped} record(s) X3 couldn't return: {why[:200]}")
        if partial and notes is not None:                     # 8 Dec: said, never silent - e.g. a list inside
            notes.append(f"{partial} page(s) came back with part of a record missing - X3 said: {why[:200]}")
        return rows

    while True:
        try:
            conn = conn_of(gql(c, q(page, f"node {{ {sel} }}"), {"after": after}))
        except GqlError as e:
            idx, msg = _bad_edge(e.errors)
            part = conn_of(e.data)
            if part and part.get("edges") is not None and part.get("pageInfo"):
                why = why or msg or str((e.errors or [{}])[0].get("message", ""))   # X3 sent the rest of the page:
                conn = part                                                         # use it, and say so (done)
                partial += 1
            elif idx is None or limit:
                raise
            else:                                              # the whole page refused: step over record idx
                why = why or msg
                if idx:
                    take(conn_of(gql(c, q(idx, f"node {{ {sel} }}"), {"after": after})))
                cc = conn_of(gql(c, q(idx + 1, "cursor"), {"after": after}))
                edges = cc.get("edges") or []
                skipped += 1
                if len(edges) <= idx:                          # nothing after it
                    return done()
                after = edges[idx]["cursor"]
                if not cc["pageInfo"]["hasNextPage"] and len(edges) == idx + 1:
                    return done()
                time.sleep(PAUSE)
                continue
        take(conn)
        if limit or not conn["pageInfo"]["hasNextPage"]:
            return done()
        after = conn["pageInfo"]["endCursor"]
        if not limit and len(rows) % (page * 10) < page:      # a progress line every 10 pages
            print(f"   ... {len(rows)} rows so far", flush=True)
        time.sleep(PAUSE)


def pull_rest(c, ds):
    url = (f"{c['site']}/api1/x3/erp/{c['folder']}/{ds['class']}?representation={ds['representation']}.$query"
           f"&count={ds.get('count', 200)}" + (f"&where={urllib.parse.quote(ds['where'])}" if ds.get("where") else ""))
    rows = []
    while url:
        code, text = http("GET", url, headers(c, endpoint_header=False))
        if code != 200:
            raise SystemExit(f"REST {code}: {text[:300]}")
        out = json.loads(text)
        rows += [flatten(r) for r in out.get("$resources", [])]
        url = ((out.get("$links") or {}).get("$next") or {}).get("$url")
        time.sleep(PAUSE)
    return rows


def write_rows(rows, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.with_suffix(".json").write_text(json.dumps(rows, indent=1, default=str))
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path.with_suffix(".csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(rows)


def load_datasets():
    """api_datasets.json if there (written by  draft , may be edited); otherwise the Live Orders data sets straight from
    NODES / LEAN above - so a fresh copy of the repo (e.g. on the portal server, 20 Nov) can pull without a draft."""
    code = {n: {"path": NODES[n], "fields": LEAN[n], "filter": "", "enabled": n in LIVE_ORDERS} for n in NODES if n in LEAN}
    pg = product_groups_set()
    if pg:
        code["product_groups"] = pg
    if DATASETS.exists():
        sets = json.loads(DATASETS.read_text())
        for n, d in code.items():                    # 1 Dec: data sets added in the code since the file was drafted
            sets.setdefault(n, d)                    # (not enabled: pulled only when asked for by name)
        return sets
    return code


# 8 Dec (SCRUM-382). Selina: products grouped for a customer - standard / repeat lines, or a purpose such as ticketing -
# with their stock, usage, works orders and POs; Marc: Sage X3's five product statistical groups are free to use. Sage
# X3 holds a customer's statistical groups as a node of their own (customerStatisticalGroups: code denormalizedIndex
# value). The product's node is found in this Sage X3's own saved schema (x3_schema.json, written by `schema`): the
# node named product...statistical... (not a product category's), with the fields the schema lists for it - so no name
# is guessed. Not in the schema: not read, and the Search screen's Groups tab says so.
_PG = {}


def product_groups_set():
    f = CONF.parent / "x3_schema.json"
    try:
        m = f.stat().st_mtime
    except OSError:
        return None
    if _PG.get("m") == m:
        return _PG["set"]
    found = None
    try:
        s = json.loads(f.read_text())["__schema"]
        types = {t["name"]: t for t in s["types"]}
        hits = []
        for top in types[s["queryType"]["name"]]["fields"] or []:
            for fld in types.get(_base(top["type"])["name"], {}).get("fields") or []:
                n = fld["name"].lower()
                if n.startswith("product") and "statistic" in n and "categ" not in n:
                    node_t = _node_type(types, _base(fld["type"])["name"])
                    if node_t:
                        hits.append((len(fld["name"]), top["name"], fld["name"], node_t))
        if hits:
            _, top, node, node_t = min(hits)
            # optional: a refusal is said on the pull's log line but doesn't mark Live Orders' read as failed
            found = {"path": [top, node], "fields": _pg_core(types, node_t), "filter": "", "enabled": True,
                     "optional": True}
            # 8 Dec: Sage X3 answers system-error on this node (and on customerStatisticalGroups) however it's asked
            # (Support IDs in the runbook, 12:28-12:36). Each product also holds its groups as a list of its own
            # (product.statisticalGroups, `fields --lists`), and that reads cleanly on both environments (12:54: 16,000+
            # and 20,000+ products, no errors). So where the schema has that list it's the read, and the node is
            # only the fallback - no refused queries in every morning's log.
            prod = next((fld for top_f in types[s["queryType"]["name"]]["fields"] or [] if top_f["name"] == top
                         for fld in types.get(_base(top_f["type"])["name"], {}).get("fields") or []
                         if fld["name"] == "product"), None)
            prod_t = _node_type(types, _base(prod["type"])["name"]) if prod else None
            for fld in (types.get(prod_t, {}).get("fields") or []) if prod_t else []:
                lt = _base(fld["type"])["name"]
                if "statistic" in fld["name"].lower() and _is_conn(types, lt) and _node_type(types, lt):
                    node_ds = dict(found)
                    found = {"path": [top, "product"], "fields": "code", "explode": fld["name"], "flatten": fld["name"],
                             "line_fields": _pg_core(types, _node_type(types, lt)), "filter": "", "enabled": True,
                             "optional": True, "fallback": node_ds}
                    break
    except (OSError, ValueError, KeyError, TypeError):
        found = None
    _PG.update(m=m, set=found)
    return found


def _pg_core(types, node_t):
    """8 Dec 12:30 (We are SDI): every field the schema lists made Sage X3 answer "system-error" - so only the product,
    which group field and the group itself: code / product, denormalizedIndex, statisticalGroup { code description }
    (`fields x3MasterData.productStatisticalGroups`, 12:33; the customers' node is said to call it value), each checked
    against this node's own fields; all of them only if those aren't there."""
    fs = {f["name"]: f for f in types[node_t].get("fields") or []}
    core = []
    for name in ("code", "product", "denormalizedIndex", "statisticalGroup", "value"):
        f = fs.get(name)
        if not f:
            continue
        b = _base(f["type"])
        if b["kind"] in SCALAR:
            core.append(name)
        elif b["kind"] == "OBJECT":
            sub = [x["name"] for x in types.get(b["name"], {}).get("fields") or [] if _base(x["type"])["kind"] in SCALAR]
            pick = [x for x in ("code", "description") if x in sub] or sub[:1]
            if pick:
                core.append(f"{name} {{ {' '.join(pick)} }}")
    return " ".join(core) if len(core) >= 2 else " ".join(selection(types, node_t, 1))


def _pg_flat(rows, explode):
    """Groups read through each product (its own list) -> the node's column names, one row per group field."""
    pre, out = explode + ".", []
    for r in rows:
        x = {k[len(pre):]: v for k, v in r.items() if k.startswith(pre)}
        if x:
            x.setdefault("code", r.get("code"))
            out.append(x)
    return out


def _flat_if(ds, rows):
    """Rows read through each product's own list (ds 'flatten') -> one row per group field, as the node's."""
    return _pg_flat(rows, ds["flatten"]) if ds.get("flatten") else rows


def _pg_try(c, ds, code=None):
    key, forms = _pg_key(ds)
    return _flat_if(ds, _by_parent(c, ds, key, forms, code) if code else pull_graphql(c, ds))


def _pg_read(c, pg, code=None):
    """The groups (of one product, or all): the data set's own read, else its fallback."""
    try:
        return _pg_try(c, pg, code)
    except X3Unavailable:
        raise
    except (SystemExit, Exception):                    # noqa: BLE001
        if not pg.get("fallback"):
            raise
        return _pg_try(c, pg["fallback"], code)


def _pg_key(ds):
    """The product-code column of the groups node, and the filter forms that ask for one product's rows."""
    cols = set(flat_names(ds.get("fields", "")))
    if "code" in cols:
        return "code", ["{{code: '{c}'}}", "{{code: {{_eq: '{c}'}}}}"]
    return "product.code", ["{{product: {{code: '{c}'}}}}", "{{product: '{c}'}}"]


# 8 Dec (James: "when we switch environments - mig and wearesdi - that we don't mix them up"). Each environment has its
# own exports folder, Sage X3 connection and cache already; this makes a day folder say which Sage X3 its data came
# from (environment.json, beside the pull's api_log.json), and every reader skips a folder from the OTHER environment -
# e.g. one copied into the wrong folder by hand - instead of showing or topping it up as this one's.
def stamp_env(day, env):
    if env in ENVS and Path(day).is_dir() and not (Path(day) / "environment.json").exists():
        (Path(day) / "environment.json").write_text(json.dumps({"env": env, "endpoint": ENVS[env]["endpoint"]}))


def folder_env(day):
    """'mig' / 'uat' / 'live': which Sage X3 a day folder's data came from (environment.json, else the pull's
    api_log.json). 23 Dec: by the name it was stamped with, then by the server - live's endpoint may have the same name
    as training's. A live folder says 'live' even where live isn't set up, so it's never shown as training's."""
    for name in ("environment.json", "api_log.json"):
        try:
            d = json.loads((Path(day) / name).read_text(encoding="utf-8-sig"))
            ep, said, site = d.get("endpoint"), d.get("env"), d.get("site")
        except (OSError, ValueError, AttributeError):
            continue
        if said == "live" or is_live({"site": site}):
            return "live"
        if said in ENVS:
            return said
        hit = next((e for e, v in ENVS.items() if e != "live" and v["endpoint"] == ep), None)
        if hit:
            return hit
    return None


def env_of_root(root):
    try:
        r = Path(root).resolve()
        return next((e for e in ENVS if Path(exports_root(e)).resolve() == r), None)
    except OSError:
        return None


def wrong_env(day, root=None, want=None):
    """True when this day folder holds the OTHER environment's data (a folder that doesn't say is taken as its own).
    want: the environment the caller is working on (the top-up knows it); otherwise worked out from the folder."""
    want, got = want or env_of_root(root or Path(day).parent), folder_env(day)
    return bool(want and got and got != want)


PULL_MARKER = "_full_read_running.txt"     # 8 Dec: in the environment's exports folder while a pull writes


def pull(a):
    c = load_conf()
    sets = load_datasets()
    if a.endpoint:                                   # another X3 folder (e.g. Sage's demo SEED): trials only
        if not a.limit:
            sys.exit("--endpoint is only for trials (with --limit): another folder's data never goes to the exports")
        c = dict(c, endpoint=a.endpoint)               # this run only; the saved settings are not changed
    env = getattr(a, "env", None)
    if env:                                          # a portal environment (SDI Mig / We are SDI): its own exports
        c = for_env(c, env)
    names = a.names or [n for n, d in sets.items() if not n.startswith("_") and d.get("enabled")]
    if "products" in names and "product_groups" in sets and "product_groups" not in names and not a.limit:
        # 8 Dec (SCRUM-382): a product's statistical groups come with the products - so the 05:30 read and Live
        # Orders' Regenerate, which name the data sets they want, bring them too (optional: a refusal fails nothing)
        names = list(names) + ["product_groups"]
    # a trial (--limit) goes to SDI_X3_samples, never the exports folder run_x3.py reads
    day = (EXPORTS.parent / "SDI_X3_samples" if a.limit else exports_root(env)) / dt.date.today().isoformat()
    if a.endpoint or (env and a.limit):
        day = day.with_name(day.name + "_" + (a.endpoint or c["endpoint"]))
    print(f"X3 endpoint: {c.get('endpoint')}", flush=True)
    log, down = [], None
    # 8 Dec: while a full read is writing, the top-up (sync) leaves this environment alone - it sees this marker
    marker = (exports_root(env) / PULL_MARKER) if not (a.limit or a.endpoint) else None
    if marker:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(f"{dt.datetime.now().isoformat(timespec='seconds')} {os.getpid()} {' '.join(names)}\n")
    try:
        rc = _pull_sets(a, c, sets, names, day, log, down)
        if env and marker:
            stamp_env(day, env)                      # 8 Dec: the folder says which Sage X3 it came from
        return rc
    finally:
        if marker:
            marker.unlink(missing_ok=True)


def _pull_sets(a, c, sets, names, day, log, down):
    for n in names:
        if down:                                     # X3 isn't answering for this endpoint: don't wait again per set
            log.append(dict(name=n, ok=False, error=f"not tried - {down}"))
            continue
        if n not in sets:
            log.append(dict(name=n, ok=False, error="not a data set in api_datasets.json / the code"))
            print(f"{n}: FAILED - not a data set (api_datasets.json has no '{n}': run  draft --force  or delete the file)")
            continue
        ds = sets[n]
        t0 = time.time()
        try:
            notes = []
            ds = with_optional(c, n, ds)
            try:
                rows = pull_rest(c, ds) if ds.get("class") else _flat_if(ds, pull_graphql(c, ds, limit=a.limit, notes=notes))
            except X3Unavailable:
                raise
            except (SystemExit, Exception) as e0:          # noqa: BLE001
                # 8 Dec: an optional data set Sage X3 refuses is tried field by field - it says which field it won't
                # give, and the rest are read (only for optional sets: the others fail as before)
                nd, bad = (_narrow(c, ds, n) if ds.get("optional") and not ds.get("class") and not ds.get("explode")
                           else (None, []))
                fb = ds.get("fallback") if ds.get("optional") else None
                if nd:
                    notes.append(f"read without {', '.join(bad)} - Sage X3 refused {'it' if len(bad) == 1 else 'them'} "
                                 f"({str(e0)[:120]})")
                    rows = pull_graphql(c, nd, limit=a.limit, notes=notes)
                elif fb:
                    print(f"{n}: Sage X3 refused that read - trying {'.'.join(fb['path'])} instead ({str(e0)[:120]})",
                          flush=True)
                    rows = _flat_if(fb, pull_graphql(c, fb, limit=a.limit, notes=notes))
                    notes.append(f"read from {'.'.join(fb['path'])} - Sage X3 refused the first way")
                else:
                    raise
            write_rows(rows, day / n)
            log.append(dict(name=n, ok=True, rows=len(rows), seconds=round(time.time() - t0, 1), notes=notes))
            print(f"{n}: {len(rows)} rows" + (f" ({'; '.join(notes)})" if notes else ""), flush=True)
            if a.limit and rows:                       # column names only - no values printed
                cols = list(dict.fromkeys(k for r in rows for k in r))
                print("   columns:", ", ".join(cols))
        except (SystemExit, Exception) as e:            # noqa: BLE001 - one data set failing never stops the
            err = f"{e.__class__.__name__}: {e}" if not isinstance(e, SystemExit) else str(e)   # rest (20 Nov)
            log.append(dict(name=n, ok=False, error=err[:400], unavailable=isinstance(e, X3Unavailable)))
            print(f"{n}: FAILED - {err[:400]}", flush=True)
            if isinstance(e, X3Unavailable):
                down = str(e)
                print("Stopping: Sage X3 isn't answering for this environment, so the other data sets would only wait "
                      "for the same answer.", flush=True)
    day.mkdir(parents=True, exist_ok=True)           # even when every data set failed (20 Nov)
    entry = dict(at=dt.datetime.now().isoformat(timespec="seconds"), site=c.get("site"), endpoint=c.get("endpoint"),
                 runs=log, unavailable=down)
    (day / "api_log.json").write_text(json.dumps(entry, indent=1))   # this pull (run_x3 reads it)
    with open(day / "api_log_history.jsonl", "a", encoding="utf-8") as f:   # every pull of the day, kept (20 Nov:
        f.write(json.dumps(entry) + "\n")                                # a later pull overwrote the routes note)
    print(f"Files in {day}")
    return 0 if all(l["ok"] or sets.get(l["name"], {}).get("optional") for l in log) else 1


def _units(fields):
    """'a b { c d } e' -> ['a', 'b { c d }', 'e']: the top-level fields of a selection."""
    out, depth, cur = [], 0, []
    for tok in re.findall(r"[{}]|[^\s{}]+", fields or ""):
        if tok in "{}":
            depth += 1 if tok == "{" else -1
            cur.append(tok)
        else:
            if depth == 0 and cur:
                out.append(" ".join(cur))
                cur = []
            cur.append(tok)
    if cur:
        out.append(" ".join(cur))
    return out


def _narrow(c, ds, name):
    """Each top-level field on its own (5 rows): -> (the data set with only those Sage X3 gives, the ones it refused),
    or (None, refused) when it refuses every one or none (then the fault isn't one field)."""
    ok, bad = [], []
    for u in _units(ds.get("fields", "")):
        try:
            pull_graphql(c, dict(ds, fields=u), limit=5)
            ok.append(u)
        except X3Unavailable:
            raise
        except (SystemExit, Exception):                  # noqa: BLE001 - that field is the one it won't give
            bad.append(u)
        time.sleep(PAUSE)
    print(f"{name}: field by field - Sage X3 gives {', '.join(ok) or 'none'}; refuses {', '.join(bad) or 'none'}",
          flush=True)
    return (dict(ds, fields=" ".join(ok)), bad) if ok and bad else (None, bad)


def flat_names(fields):
    """'a b c { x y } d' -> a, b, c.x, c.y, d : the column names a pull of these fields produces."""
    out, stack, prev = [], [], None
    for tok in re.findall(r"[{}]|[^\s{}]+", fields):
        if tok == "{":
            stack.append(prev)
            if out and out[-1] == ".".join(stack):
                out.pop()                              # the parent itself is not a column
        elif tok == "}":
            stack.pop()
        else:
            prev = tok
            out.append(".".join(stack + [tok]))
    return out


def columns_cmd(a):
    """Print the column names each data set will produce - from api_datasets.json, no call to X3."""
    sets = load_datasets()
    for n in a.names or [n for n in sets if not n.startswith("_")]:
        print(f"{n} ({'.'.join(sets[n]['path'])}):")
        print("   " + ", ".join(flat_names(sets[n]["fields"])))


def ping(a):
    """Is Sage X3 answering for each environment? GraphQL (what the portal uses) and REST, status codes only - no data
    is printed. One try each, no retries (22 Nov: We are SDI answered '503 no available server')."""
    c = load_conf()
    for env in ([a.env] if a.env else sorted(ENVS)):
        ce = for_env(c, env)
        gcode, gtext = http("POST", ce["site"] + ce.get("graphql_path", GRAPHQL_PATHS[0]),
                            headers(ce, endpoint_header=ce.get("endpoint_header", True)), {"query": "{ __typename }"}, 30)
        rcode, rtext = http("GET", f"{ce['site']}/api1/x3/erp/{ce['folder']}/ITMMASTER?representation=ITMMASTER.$query"
                                   f"&count=1", headers(ce, endpoint_header=False), None, 30)
        ok = lambda code, text: "OK" if code == 200 and '"errors"' not in text else f"{code} {redact(text)[:90].strip()}"
        print(f"{ENVS[env]['label']:<20} endpoint {ce['endpoint']:<17} GraphQL: {ok(gcode, gtext):<40} "
              f"REST (folder {ce['folder']}): {ok(rcode, rtext)}")


def rest_cmd(a):
    c = load_conf()
    rows = pull_rest(c, {"class": a.cls, "representation": a.rep, "count": a.count, "where": a.where})
    print(json.dumps(rows[: a.count], indent=1, default=str))


def query_cmd(a):
    print(json.dumps(gql(load_conf(), Path(a.file).read_text()), indent=1, default=str))


# ---------------------------------------------------------------- 8 Dec: the top-up (sync)
# James: "Dave's / SDI Intelligence need to read from sagex3 not from files". The screens open from the newest pull of
# each data set (a full read takes 10-20 minutes, so it's done at 05:30 and at Regenerate). This keeps those copies
# current: every few minutes (Task Scheduler, x3_sync.ps1), for each data set, ask Sage X3 only for the records changed
# since the last ask - live-check (8 Dec, We are SDI) found every data set has _updateStamp and that X3 takes
# {_updateStamp: {_gt: '<yyyy-mm-ddThh:mm:ssZ>'}} (0.2 s) - and swap those rows into the copy. Read-only.
#   * merged on each data set's own key (SYNC_KEYS); a changed BOM or route is re-read whole for its part (SYNC_PARENT),
#     so a line taken off it goes too; stock (no single key, and X3 DELETES a stock record when it's used up) is read
#     again in full when anything that moves stock changed, and at least every STOCK_EVERY minutes.
#   * a record DELETED in X3 has no stamp to find: the 05:30 full read (and Regenerate's) still catch those.
#   * never while a full read is writing (PULL_MARKER); files swapped in whole (os.replace), so no screen reads half.
#   * each ask goes back 5 minutes before the last change seen (a record saved just then may land late); rows handed back
#     again unchanged (same row, same stamp - "seen" in sync_state.json) aren't counted or applied twice.
SYNC_KEYS = {"products": ("code",), "work_centres": ("code",), "customers": ("_id",), "suppliers": ("_id",),
             "works_orders": ("number",), "wo_products": ("workOrder.number", "lineNumber"),
             "wo_materials": ("number.number", "lineNumber._id", "bomSequence", "product.code"),
             "wo_operations": ("workOrder.number", "operationNumber"),
             "so_lines": ("salesOrder.id", "lineNumber"), "po_lines": ("purchaseOrder.id", "lineNumber"),
             "sales_invoices": ("id",), "sales_invoice_lines": ("salesInvoice.id", "lineNumber"),
             # 9 Dec (SCRUM-384): receipts and purchase / supplier invoices, for the invoice match - topped up once
             # the invoice screen has read them in full the first time
             "po_receipt_lines": ("purchaseReceipt.id", "lineNumber"), "po_receipts": ("id",),
             "purchase_invoices": ("id",), "supplier_invoices": ("id",), "purchase_invoice_types": ("code",)}
SYNC_PARENT = {"boms": ("parentProduct.code", ["{{parentProduct: {{code: '{c}'}}}}", "{{parentProduct: '{c}'}}"]),
               "routes": ("product.code", ["{{product: {{code: '{c}'}}}}", "{{product: '{c}'}}"])}
STOCK_MOVES = {"stock", "so_lines", "po_lines", "wo_materials", "wo_products", "works_orders"}
STOCK_EVERY = 30                 # minutes: stock read in full at least this often while the top-up runs
SYNC_STATE = "sync_state.json"   # in the environment's exports folder: where each data set's top-up got to
PARENTS_MAX = 300                # more changed BOMs / routes than this in one go: read that data set in full instead
# 8 Dec (James: "we need to build a real time cache"): the portal service runs these rounds itself every ~30 seconds
# (x3_live.py). While it does, it keeps LIVE_BEAT fresh in the exports folder and the 5-minute scheduled task stands
# aside (one writer at a time); if the service stops, the task carries on within minutes. Stock moves often in the
# day, so its full read waits at least STOCK_GAP seconds after the last one.
LIVE_BEAT = "_live_worker.json"
STOCK_GAP = 120
LAST = {}                        # env -> the last round: line, when, whether Sage X3 answered (for x3_live's status)
SYNC_LOCK = "_sync.lock"         # one round at a time per environment, whoever runs it (worker or scheduled task)
LOCK_STALE = 15 * 60             # a lock older than this was left by a round that died: taken over
QUIET_LOG = 5 * 60               # the worker logs a "no change" round at most this often (it runs every 30 s)
_logged = {}                     # env -> when the worker last wrote a "no change" line to sync.log


def _take_lock(root):
    """One writer at a time: the scheduled task and the portal's worker could otherwise both be mid-round when the
    worker starts or stops, writing the same files. Returns the lock file, or None if another round holds it."""
    f = Path(root) / SYNC_LOCK
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    for _ in range(2):
        try:
            fd = os.open(str(f), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.getpid()} {dt.datetime.now().isoformat(timespec='seconds')}".encode())
            os.close(fd)
            return f
        except FileExistsError:
            try:
                if time.time() - f.stat().st_mtime < LOCK_STALE:
                    return None
                f.unlink()                         # left behind by a round that never finished
            except OSError:
                return None
        except OSError:
            return None
    return None


def _newest(root, name, env=None):
    days = sorted((d for d in root.iterdir() if d.is_dir() and re.fullmatch(r"\d{4}-\d\d-\d\d", d.name)),
                  key=lambda d: d.name, reverse=True) if root.exists() else []
    # never top up from (or into the day of) a folder that holds the other environment's data
    return next((d / f"{name}.json" for d in days if (d / f"{name}.json").exists() and not wrong_env(d, root, env)), None)


def _utc(s):
    return dt.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc)


def _stamp(t):
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _key(r, keys):
    return tuple(str(r.get(k) if r.get(k) is not None else "").strip() for k in keys)


def _sig(r):
    """A changed row as Sage X3 gave it, stamp included: the same row and stamp next round = already in the copy."""
    return hashlib.sha1(json.dumps(r, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def _swap_in(rows, day, name):
    """Write a data set's rows beside the pull's files and swap them in whole (json and csv)."""
    tmp = day / f"_sync_{name}"
    write_rows(rows, tmp)
    for ext in (".json", ".csv"):
        os.replace(tmp.with_suffix(ext), day / f"{name}{ext}")


def _by_parent(c, ds, key, forms, value):
    lit = value.replace("\\", "\\\\").replace("'", "\\'")
    last = ""
    for form in forms:
        try:
            rows = pull_graphql(c, dict(ds, filter=form.format(c=lit)))
        except X3Unavailable:
            raise
        except (SystemExit, Exception) as e:          # noqa: BLE001 - that filter form isn't X3's: try the next
            last = str(e)[:160]
            continue
        mine = [r for r in rows if str(r.get(key) or "").strip() == value]
        if mine or not rows:
            return mine
    raise SystemExit(f"couldn't read {key} = {value}: {last or 'no filter form accepted'}")


def _and_stamp(flt, since):
    """The data set's own filter (if api_datasets.json gives it one) AND changed since - both in one object, so a top-up
    never brings in rows the full read leaves out."""
    stamp = f"_updateStamp: {{_gt: '{since}'}}"
    flt = (flt or "").strip()
    if flt.startswith("{") and flt.endswith("}") and flt[1:-1].strip():
        return "{" + flt[1:-1].strip() + ", " + stamp + "}"
    return "{" + stamp + "}"


def sync(a):
    """One round of the top-up for one environment. Prints a line per data set; appends it to sync.log."""
    root = exports_root(a.env)
    try:
        c = for_env(load_conf(), a.env)
        if not c.get("site"):
            raise SystemExit(f"no Sage X3 settings in {CONF} (X3_API_CONFIG)")
    except (Exception, SystemExit) as e:              # noqa: BLE001 - say why in sync.log, where people look
        line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {a.env}: FAILED before starting - {str(e)[:200]}"
        LAST[a.env] = dict(line=line, at=dt.datetime.now().isoformat(timespec="seconds"), answered=False, changed=False)
        print(line)
        try:
            with open(root / "sync.log", "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass
        return 1
    marker = root / PULL_MARKER
    now = dt.datetime.now(dt.timezone.utc)
    if marker.exists() and (time.time() - marker.stat().st_mtime) < 4 * 3600:
        print(f"{a.env}: a full read is running ({marker.read_text().strip()[:60]}) - skipped this round")
        return 0
    if not getattr(a, "worker", False):
        try:                                       # the portal service's own worker is keeping this environment current
            beat = json.loads((root / LIVE_BEAT).read_text(encoding="utf-8"))
            age = time.time() - dt.datetime.fromisoformat(beat["at"]).timestamp()
            if age < max(3 * int(beat.get("interval") or 30), 120):
                print(f"{a.env}: the portal's real-time worker is keeping this current (last round {int(age)} s ago) - "
                      "skipped this round")
                return 0
        except (OSError, ValueError, KeyError, TypeError):
            pass
    lock = _take_lock(root)
    if not lock:
        print(f"{a.env}: another top-up round is running - skipped this round")
        return 0
    try:
        return _round(a, c, root, now)
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


def _round(a, c, root, now):
    """One top-up round, under the environment's lock (sync)."""
    state_f = root / SYNC_STATE
    try:
        state = json.loads(state_f.read_text(encoding="utf-8")) if state_f.exists() else {}
    except ValueError:
        state = {}
    sets = load_datasets()
    day = root / dt.date.today().isoformat()
    if day.exists() and wrong_env(day, root, a.env):
        # today's folder holds the other environment's data (copied in by hand?): never top it up as this one's
        line = (f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {a.env}: FAILED - {day} holds "
                f"{ENVS[folder_env(day)]['label']} data, not {ENVS[a.env]['label']}: move it out; nothing was changed")
        print(line)
        try:
            with open(root / "sync.log", "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass
        return 1
    names = a.names or list(SYNC_KEYS) + list(SYNC_PARENT) + ["stock"]
    out, moved, t_all = [], set(), time.time()
    prod_codes = set()                                 # products changed this round: their statistical groups too
    for n in names:
        if n == "stock":
            continue                                   # below, once the others are known
        base_f = _newest(root, n, a.env)
        ds = sets.get(n)
        if not base_f or not ds or ds.get("class") or ds.get("explode"):
            continue                                   # never read in full here yet: nothing to top up
        st = state.setdefault(n, {})
        wm = st.get("wm") or _stamp(dt.datetime.fromtimestamp(base_f.stat().st_mtime, dt.timezone.utc)
                                    - dt.timedelta(minutes=60))
        if st.get("base") != str(base_f) or st.get("base_mtime", 0) < base_f.stat().st_mtime - 1:
            # a newer full read landed since the last round: start from just before it
            wm = _stamp(dt.datetime.fromtimestamp(base_f.stat().st_mtime, dt.timezone.utc) - dt.timedelta(minutes=60))
        since = _stamp(_utc(wm) - dt.timedelta(minutes=5))     # overlap: rows already in are just replaced
        try:
            if "fields" not in st or st.get("fields_day") != str(dt.date.today()):
                st["fields"], st["fields_day"] = with_optional(c, n, ds)["fields"], str(dt.date.today())
            dsx = dict(ds, fields=st["fields"])
            changed = pull_graphql(c, dict(dsx, fields=dsx["fields"] + " _updateStamp",
                                           filter=_and_stamp(dsx.get("filter", ""), since)))
            # the 5-minute overlap hands back rows already swapped in last round: drop those (same row, same stamp),
            # so they aren't counted as changes, and don't set off a stock read, every round (8 Dec 11:38-11:48 log)
            sigs = [_sig(r) for r in changed]
            seen = set(st.get("seen") or [])
            top = max((str(r.get("_updateStamp") or "") for r in changed), default="")
            changed = [r for r, s in zip(changed, sigs) if s not in seen]
            if n == "products":
                prod_codes = {str(r.get("code") or "").strip() for r in changed} - {""}
            if not changed:
                out.append(f"{n}: no change")
                st.update(wm=top if top and top > wm else wm, at=now.isoformat(timespec="seconds"), changed=0,
                          seen=sigs)
                continue
            try:
                base = json.loads(base_f.read_text(encoding="utf-8-sig"))
                base = base if isinstance(base, list) else base.get("rows", [])
            except (OSError, ValueError):
                out.append(f"{n}: {len(changed)} changed - the copy is being written by something else; next round")
                continue
            for r in changed:
                r.pop("_updateStamp", None)
            if n in SYNC_PARENT:
                key, forms = SYNC_PARENT[n]
                parents = sorted({str(r.get(key) or "").strip() for r in changed} - {""})
                if len(parents) > PARENTS_MAX:
                    rows, how = pull_graphql(c, dsx), f"{len(parents)} parts changed - read in full"
                    if not rows and base:
                        raise SystemExit(f"Sage X3 returned no rows; the copy has {len(base)} - kept as it is")
                else:
                    fresh = []
                    for p in parents:
                        fresh += _by_parent(c, dsx, key, forms, p)
                    rows = [r for r in base if str(r.get(key) or "").strip() not in set(parents)] + fresh
                    how = f"{len(parents)} part(s) re-read whole"
            else:
                keys = SYNC_KEYS[n]
                at = {_key(r, keys): i for i, r in enumerate(base)}
                rows, new = list(base), 0
                for r in changed:
                    i = at.get(_key(r, keys))
                    if i is None:
                        at[_key(r, keys)] = len(rows)
                        rows.append(r)
                        new += 1
                    else:
                        rows[i] = r
                how = f"{len(changed) - new} updated, {new} new"
            day.mkdir(parents=True, exist_ok=True)
            stamp_env(day, a.env)
            _swap_in(rows, day, n)
            f = day / f"{n}.json"
            st.update(wm=top if top and top > wm else wm, at=now.isoformat(timespec="seconds"), changed=len(changed),
                      base=str(f), base_mtime=f.stat().st_mtime, seen=sigs)
            moved |= {n} & STOCK_MOVES
            out.append(f"{n}: {len(changed)} changed since {since[11:16]} UTC - {how}")
        except X3Unavailable as e:
            out.append(f"{n}: Sage X3 isn't answering - stopped this round ({str(e)[:120]})")
            break
        except (SystemExit, Exception) as e:          # noqa: BLE001 - one data set failing never stops the rest
            out.append(f"{n}: FAILED - {str(e)[:200]}")
    # 8 Dec (SCRUM-382): a product's statistical groups are part of the product in Sage X3, so a product changed this
    # round has its groups read again - a group set in Sage X3 shows on the Search screen's Groups tab within minutes
    pg_f, pg = _newest(root, "product_groups", a.env), sets.get("product_groups")
    if prod_codes and pg_f and pg and not any("isn't answering" in o for o in out):
        try:
            key, forms = _pg_key(pg)
            base = json.loads(pg_f.read_text(encoding="utf-8-sig"))
            base = base if isinstance(base, list) else base.get("rows", [])
            if len(prod_codes) > PARENTS_MAX:
                rows, how = _pg_read(c, pg), f"{len(prod_codes)} products changed - read in full"
                if not rows and base:
                    raise SystemExit(f"Sage X3 returned no rows; the copy has {len(base)} - kept as it is")
            else:
                fresh = []
                for p in sorted(prod_codes):
                    fresh += _pg_read(c, pg, p)
                rows = [r for r in base if str(r.get(key) or "").strip() not in prod_codes] + fresh
                how = f"{len(prod_codes)} product(s) re-read"
            day.mkdir(parents=True, exist_ok=True)
            stamp_env(day, a.env)
            _swap_in(rows, day, "product_groups")
            out.append(f"product_groups: {how}")
        except X3Unavailable as e:
            out.append(f"product_groups: Sage X3 isn't answering ({str(e)[:120]})")
        except (SystemExit, Exception) as e:          # noqa: BLE001 - optional: said, not a failed round
            out.append(f"product_groups: not read - {str(e)[:200]}")
    if "stock" in names and _newest(root, "stock", a.env) and sets.get("stock"):
        st = state.setdefault("stock", {})
        last = st.get("full_at")
        age = (now - dt.datetime.fromisoformat(last)).total_seconds() if last else None
        due = age is None or age > STOCK_EVERY * 60
        pending = set(st.get("pending") or []) if isinstance(st.get("pending"), list) else set()
        if (moved or pending) and age is not None and age < STOCK_GAP:
            st["pending"] = sorted(pending | moved)    # read it once the gap is up, not on every 30-second round
            if moved - pending:
                out.append(f"stock: {', '.join(sorted(moved - pending))} changed - read in full in "
                           f"{int(STOCK_GAP - age)} s (no more than every {STOCK_GAP} s)")
            moved = set()
        elif pending:
            st.pop("pending", None)
            moved = moved | pending
        if moved or due:
            try:
                if "fields" not in st or st.get("fields_day") != str(dt.date.today()):
                    st["fields"], st["fields_day"] = with_optional(c, "stock", sets["stock"])["fields"], str(dt.date.today())
                rows = pull_graphql(c, dict(sets["stock"], fields=st["fields"]))
                had = st.get("rows") or len(json.loads(_newest(root, "stock", a.env).read_text(encoding="utf-8-sig")))
                if not rows and had:
                    raise SystemExit(f"Sage X3 returned no stock rows; the copy has {had} - kept as it is")
                day.mkdir(parents=True, exist_ok=True)
                stamp_env(day, a.env)
                _swap_in(rows, day, "stock")
                f = day / "stock.json"
                st.update(full_at=now.isoformat(timespec="seconds"), rows=len(rows), base=str(f),
                          base_mtime=f.stat().st_mtime)
                out.append(f"stock: read in full ({len(rows)} rows) - "
                           + (f"{', '.join(sorted(moved))} changed" if moved else f"{STOCK_EVERY}-minute check"))
            except (SystemExit, Exception) as e:      # noqa: BLE001
                out.append(f"stock: FAILED - {str(e)[:200]}")
    state_f.parent.mkdir(parents=True, exist_ok=True)
    tmp = state_f.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")
    os.replace(tmp, state_f)
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {a.env} ({time.time() - t_all:.1f}s): " + "; ".join(out)
    LAST[a.env] = dict(line=line, at=dt.datetime.now().isoformat(timespec="seconds"),
                       answered=not any("isn't answering" in o for o in out), changed=bool(moved) or any(
                           " changed" in o or "re-read" in o or "read in full" in o for o in out))
    if not getattr(a, "quiet", False):
        print(line)
    # the worker runs every 30 s: a quiet round goes in sync.log at most every 5 minutes (as often as the scheduled task
    # used to), so the log keeps days of history; every change, refusal or failure is still written
    quiet = getattr(a, "worker", False) and not LAST[a.env]["changed"] and not any(
        "FAILED" in o or "isn't answering" in o or "not read" in o for o in out)
    if quiet and time.time() - _logged.get(a.env, 0) < QUIET_LOG:
        return 0
    if quiet:
        _logged[a.env] = time.time()
    try:
        lf = root / "sync.log"
        old = lf.read_text(encoding="utf-8").splitlines()[-3000:] if lf.exists() else []
        lf.write_text("\n".join(old + [line]) + "\n", encoding="utf-8")
    except OSError:
        pass
    return 1 if any("FAILED" in o or "isn't answering" in o for o in out) else 0


def live_check(a):
    """8 Dec (James: "Dave's / SDI Intelligence need to read from sagex3 not from files ... we have the Sagex3 API
    access"). Read-only, a few small queries: what it takes for the screens to stay current with Sage X3 instead of a
    05:30 copy - for each data set the screens use, the fields that look like a last-changed time and whether X3 takes
    a 'changed since' filter on them; whether X3 can search a code / description by 'contains'; how long one part
    takes to read. Field and filter names are found here, never guessed. Nothing is written to X3 or to the exports."""
    c = for_env(load_conf(), a.env)
    t0 = time.time()
    s = gql(c, INTROSPECT)["__schema"]
    types, root = {t["name"]: t for t in s["types"]}, s["queryType"]["name"]
    tops = {f["name"]: _base(f["type"])["name"] for f in types[root]["fields"] or []}
    out = [f"Sage X3 live check - {ENVS.get(a.env, {}).get('label', a.env)} ({c.get('endpoint')}), "
           f"{dt.datetime.now():%d/%m/%Y %H:%M}", f"schema read in {time.time() - t0:.1f}s", ""]
    since_d = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    stamp = re.compile(r"(?i)upd|update|modif|stamp|chang|creat")

    def timed(path, fields, flt, n=5):
        t = time.time()
        try:
            rows = pull_graphql(c, {"path": path, "fields": fields, "filter": flt}, limit=n)
            return True, rows, time.time() - t, ""
        except X3Unavailable:
            raise
        except (SystemExit, Exception) as e:          # noqa: BLE001 - X3 refused this form: say so, carry on
            return False, [], time.time() - t, " ".join(str(e).split())[:140]

    for name in [n for n in ("products", "boms", "routes", "so_lines", "po_lines", "stock", "wo_products",
                             "works_orders") if n in NODES]:
        top, node = NODES[name]
        f = next((x for x in types.get(tops.get(top, ""), {}).get("fields") or [] if x["name"] == node), None)
        node_t = _node_type(types, _base(f["type"])["name"]) if f else None
        if not node_t:
            out.append(f"{name}: {top}.{node} not in this X3's schema")
            continue
        flds = [(x["name"], _base(x["type"]).get("name")) for x in types[node_t].get("fields") or []
                if _base(x["type"]).get("kind") in SCALAR]
        cands = [(n, t) for n, t in flds if stamp.search(n)]
        out.append(f"{name} ({top}.{node}): time-like fields " + (", ".join(f"{n} [{t}]" for n, t in cands) or "none"))
        for fld, _t in [x for x in cands if not re.search(r"(?i)creat", x[0])][:3]:
            for val in (since_d, f"{since_d}T00:00:00Z"):
                ok, rows, secs, why = timed([top, node], fld, f"{{{fld}: {{_gt: '{val}'}}}}")
                out.append(f"   {fld} > {val}: " + (f"ACCEPTED - {len(rows)} row(s) in {secs:.1f}s, e.g. "
                                                    f"{[r.get(fld) for r in rows[:2]]}" if ok else f"refused ({why})"))
                if ok:
                    break
        time.sleep(PAUSE)
    out.append("")
    probe = (a.code or "").strip()
    if probe:
        ok, rows, secs, why = timed(list(NODES["products"]), "code localizedDescription1", f"{{code: '{probe}'}}", 1)
        out.append(f"one product, exact code {probe}: " + (f"{len(rows)} row(s) in {secs:.1f}s" if ok else f"refused ({why})"))
        b = NODES["boms"]
        ok, rows, secs, why = timed(list(b), "sequence componentProduct { code }",
                                    f"{{parentProduct: {{code: '{probe}'}}}}", 500)
        out.append(f"its BOM lines: " + (f"{len(rows)} in {secs:.1f}s" if ok else f"refused ({why})"))
    word = (a.word or "MIRROR").upper()
    for fld in ("code", "localizedDescription1"):
        for flt in (f"{{{fld}: {{_regex: '{word}'}}}}", f"{{{fld}: {{_regex: '.*{word}.*'}}}}",
                    f"{{{fld}: {{_like: '%{word}%'}}}}", f"{{{fld}: {{_contains: '{word}'}}}}"):
            ok, rows, secs, why = timed(list(NODES["products"]), "code localizedDescription1", flt, 10)
            out.append(f"products where {flt}: " + (f"ACCEPTED - {len(rows)} row(s) in {secs:.1f}s, e.g. "
                                                    f"{[r.get('code') for r in rows[:3]]}" if ok else f"refused ({why})"))
            if ok and rows:
                break
    text = "\n".join(out)
    print(text)
    f = EXPORTS.parent / f"x3_live_check_{a.env or 'mig'}.txt"
    try:
        f.write_text(text + "\n", encoding="utf-8")
        print(f"\nSaved in {f}")
    except OSError:
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read-only Sage X3 API client")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("setup").set_defaults(fn=setup)
    pb = sp.add_parser("probe")
    pb.add_argument("--live", action="store_true", help="the live server (x3_api_live.json)")
    pb.set_defaults(fn=probe)
    sp.add_parser("diagnose").set_defaults(fn=diagnose)
    sp.add_parser("claims").set_defaults(fn=claims_test)
    s = sp.add_parser("schema")
    s.add_argument("words", nargs="*")
    s.set_defaults(fn=schema)
    fl = sp.add_parser("fields", help="the field names of X3 nodes, from the saved schema (no data): e.g. x3Sales.salesInvoiceLine")
    fl.add_argument("nodes", nargs="+")
    fl.add_argument("--out", help="also save the list in this text file")
    fl.add_argument("--lists", action="store_true", help="also the lists held inside each record (8 Dec)")
    fl.set_defaults(fn=fields_cmd)
    ff = sp.add_parser("find-fields", help="9 Dec: every node whose name holds a word, with its fields and lists, in one go "
                                           "(read-only schema; saves a text file)")
    ff.add_argument("words", nargs="*", default=["receipt", "purchaseinvoice", "purchaseorderline", "supplierinvoice"])
    ff.add_argument("--saved", action="store_true", help="use the schema already saved (no call to Sage X3)")
    ff.add_argument("--out", help="the text file (default: x3_fields_capture.txt beside the settings)")
    ff.set_defaults(fn=find_fields)
    d = sp.add_parser("draft")
    d.add_argument("--force", action="store_true")
    d.add_argument("--all", action="store_true", help="every field (exploring only, with pull --limit)")
    d.set_defaults(fn=draft)
    p = sp.add_parser("pull")
    p.add_argument("names", nargs="*")
    p.add_argument("--limit", type=int, default=0, help="trial: only this many rows per data set, to SDI_X3_samples")
    p.add_argument("--endpoint", help="trial only: read another X3 folder's endpoint (e.g. X3ERPV12_SEED) for column names")
    p.add_argument("--env", choices=sorted(ENVS), help="a portal environment: mig = SDI Mig (test), uat = We are SDI "
                                                     "(UAT); its own exports folder")
    p.set_defaults(fn=pull)
    sy = sp.add_parser("sync", help="read-only: top up the newest pull with what changed in Sage X3 since the last "
                                    "round (8 Dec; every few minutes from Task Scheduler, x3_sync.ps1)")
    sy.add_argument("names", nargs="*", help="data sets (default: all the screens use)")
    sy.add_argument("--env", choices=sorted(ENVS), default="uat")
    sy.set_defaults(fn=sync)
    lc = sp.add_parser("live-check", help="read-only: can the screens stay current with Sage X3? (8 Dec)")
    lc.add_argument("--env", choices=sorted(ENVS), default="uat")
    lc.add_argument("--code", default="DAVE8", help="a part to time a one-part read with")
    lc.add_argument("--word", default="MIRROR", help="a word to try a 'contains' search with")
    lc.set_defaults(fn=live_check)
    pg = sp.add_parser("ping")
    pg.add_argument("--env", choices=sorted(ENVS))
    pg.set_defaults(fn=ping)
    cc = sp.add_parser("columns")
    cc.add_argument("names", nargs="*")
    cc.set_defaults(fn=columns_cmd)
    r = sp.add_parser("rest")
    r.add_argument("cls")
    r.add_argument("rep")
    r.add_argument("--count", type=int, default=20)
    r.add_argument("--where", default="")
    r.set_defaults(fn=rest_cmd)
    q = sp.add_parser("query")
    q.add_argument("file")
    q.set_defaults(fn=query_cmd)
    a = ap.parse_args(argv)
    return a.fn(a) or 0


if __name__ == "__main__":
    sys.exit(main())
