"""
mcp: projects and forecast from a tool on any MCP server (Streamable HTTP).

    {"kind": "mcp",
     "url": "env:M2F_SAGE_MCP_URL",          # the MCP endpoint
     "tool": "list_projects",                # the tool to call
     "arguments": {"owner": "KM"},           # passed to the tool as is
     "auth_env": "M2F_SAGE_MCP_TOKEN",       # optional: env var holding a bearer token
     "refresh_seconds": 300,                 # how often to call the tool again
     "fields": {"projects": {"name": "Title"}, "forecast": {"amount": "Value"}}}

The tool must return JSON (as structuredContent, or as a text content block)
shaped like:

    {"projects": [{"key": "P1", "name": "...", "account": "...", "segment": "...",
                   "pm": "...", "am": "...", "stage": "...", "next_step": "...",
                   "po_ref": "...", "hidden": false}],
     "forecast": [{"project_key": "P1", "period": "2027-03", "amount": 1200.0, "status": "Confirmed"}],
     "accounts": [{"name": "Boots UK", "parent": "Boots"}]}

"fields" renames the server's keys onto these. Records missing a key, name,
period or a readable amount are left out and reported, never filled in.
"""
from __future__ import annotations

import itertools
import json
import re
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

from m2f.connectors.base import Connector, ConnectorError, Dataset, ForecastLine, Project
from m2f.workspaces import env_value

PROTOCOL_VERSION = "2025-06-18"
_PERIOD = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_PROJECT_KEYS = ("key", "name", "account", "segment", "pm", "am", "stage", "next_step", "po_ref",
                 "sales_order", "project_code", "contact", "hidden")
_FORECAST_KEYS = ("project_key", "period", "amount", "status")


class McpError(ConnectorError):
    pass


class McpClient:
    """A minimal MCP client over Streamable HTTP: initialize, then call tools."""

    def __init__(self, url: str, headers: dict | None = None, timeout: float = 30.0, transport=None):
        import httpx  # the service already depends on it
        self.url = url
        self._ids = itertools.count(1)
        self._session_id = None
        self._http = httpx.Client(timeout=timeout, transport=transport, headers={
            "Accept": "application/json, text/event-stream", "Content-Type": "application/json",
            **(headers or {})})

    def _post(self, payload: dict) -> dict | None:
        headers = {"MCP-Protocol-Version": PROTOCOL_VERSION}
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        r = self._http.post(self.url, json=payload, headers=headers)
        if r.status_code in (401, 403):
            raise McpError(f"The MCP server refused the call ({r.status_code}). Check its token.")
        if r.status_code >= 400:
            raise McpError(f"The MCP server answered {r.status_code}.")
        self._session_id = r.headers.get("Mcp-Session-Id", self._session_id)
        if "id" not in payload:               # a notification: no answer expected
            return None
        if r.headers.get("content-type", "").startswith("text/event-stream"):
            for line in r.text.splitlines():
                if line.startswith("data:"):
                    msg = json.loads(line[5:].strip() or "{}")
                    if msg.get("id") == payload["id"]:
                        return msg
            raise McpError("The MCP server's stream ended without an answer.")
        return r.json()

    def request(self, method: str, params: dict | None = None) -> dict:
        msg = self._post({"jsonrpc": "2.0", "id": next(self._ids), "method": method, "params": params or {}})
        if msg is None or "error" in msg:
            err = (msg or {}).get("error", {})
            raise McpError(f"MCP {method} failed: {err.get('message', 'no answer')}")
        return msg.get("result", {})

    def initialize(self) -> dict:
        info = self.request("initialize", {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                                           "clientInfo": {"name": "sdi-monday2friday", "version": "1"}})
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return info

    def call_tool(self, name: str, arguments: dict | None = None):
        result = self.request("tools/call", {"name": name, "arguments": arguments or {}})
        if result.get("isError"):
            text = " ".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")
            raise McpError(f"The MCP tool '{name}' reported an error: {text[:300]}")
        if isinstance(result.get("structuredContent"), dict):
            return result["structuredContent"]
        for block in result.get("content", []):
            if block.get("type") == "text":
                try:
                    return json.loads(block["text"])
                except json.JSONDecodeError:
                    continue
        raise McpError(f"The MCP tool '{name}' did not return JSON.")

    def close(self):
        self._http.close()


def _amount(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        return Decimal(str(value).replace(",", "").replace("£", "").strip()).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


class McpConnector(Connector):
    kind = "mcp"
    transport = None          # tests swap in an in-process transport

    @classmethod
    def validate(cls, spec: dict) -> None:
        for key in ("url", "tool"):
            if not spec.get(key):
                raise ValueError(f"an mcp connector needs '{key}'")
        unknown = set(spec) - {"kind", "url", "tool", "arguments", "auth_env", "refresh_seconds", "fields"}
        if unknown:
            raise ValueError(f"unknown mcp setting(s): {', '.join(sorted(unknown))}")

    def __init__(self, spec: dict, data_dir: Path):
        super().__init__(spec, data_dir)
        self.refresh = max(30, int(spec.get("refresh_seconds", 300)))
        self.last_error = None

    def fingerprint(self) -> str | None:
        return f"{self.spec['tool']}|{int(time.time() // self.refresh)}"

    def _client(self) -> McpClient:
        url = env_value(self.spec["url"])
        if not url:
            raise McpError(f"The MCP server address is not set ({self.spec['url']}).")
        headers = {}
        if self.spec.get("auth_env"):
            token = env_value("env:" + self.spec["auth_env"])
            if not token:
                raise McpError(f"{self.spec['auth_env']} is not set, so the MCP server can't be called.")
            headers["Authorization"] = f"Bearer {token}"
        return McpClient(url, headers, transport=self.transport)

    def load(self) -> Dataset:
        client = self._client()
        try:
            client.initialize()
            payload = client.call_tool(self.spec["tool"], self.spec.get("arguments"))
        except McpError as exc:
            self.last_error = str(exc)
            raise
        except Exception as exc:  # noqa: BLE001 - network failures are shown, not raised raw
            self.last_error = f"Could not reach the MCP server: {exc}"
            raise McpError(self.last_error) from exc
        finally:
            client.close()
        self.last_error = None
        return self.to_dataset(payload)

    def to_dataset(self, payload: dict) -> Dataset:
        names = self.spec.get("fields") or {}
        pmap, fmap = names.get("projects", {}), names.get("forecast", {})
        src = f"mcp:{self.spec['tool']}"
        ds = Dataset(source=src)
        tab = f"MCP {self.spec['tool']}"
        keys = set()
        for i, raw in enumerate(payload.get("projects") or [], start=1):
            rec = {k: raw.get(pmap.get(k, k)) for k in _PROJECT_KEYS}
            key, name = str(rec["key"] or "").strip(), str(rec["name"] or "").strip()
            if not key or not name:
                ds.issue("record_incomplete", "check", f"Project record {i} has no key or name, so it was left out.", tab=tab)
                continue
            if key in keys:
                ds.issue("duplicate_key", "check", f"Project key '{key}' appears twice; the second was left out.", tab=tab)
                continue
            keys.add(key)
            account = str(rec["account"] or "").strip() or "Unassigned"
            fields = {f: rec[f] for f in ("pm", "am", "po_ref", "sales_order", "project_code", "contact") if rec[f]}
            if rec["stage"]:
                fields["stage_text"] = rec["stage"]
            if rec["next_step"]:
                fields["next_step"] = rec["next_step"]
            extra = {k: v for k, v in raw.items() if k not in {pmap.get(x, x) for x in _PROJECT_KEYS}}
            ds.projects.append(Project(key, tab, i, bool(rec["hidden"]), str(rec["segment"] or account),
                                       account, name, fields, extra))
        for i, raw in enumerate(payload.get("forecast") or [], start=1):
            rec = {k: raw.get(fmap.get(k, k)) for k in _FORECAST_KEYS}
            key, period = str(rec["project_key"] or "").strip(), str(rec["period"] or "").strip()
            amount = _amount(rec["amount"])
            if key not in keys:
                ds.issue("forecast_orphan", "check", f"Forecast line {i} names project '{key}', which wasn't returned.", tab=tab)
                continue
            if not _PERIOD.match(period):
                ds.issue("period_unreadable", "decision", f"Forecast line {i} has period '{period}', not YYYY-MM.", tab=tab, review_key=key)
                continue
            ds.forecast_lines.append(ForecastLine(key, tab, f"line {i}", period,
                                                  str(amount) if amount is not None else None,
                                                  str(rec["amount"]), "value", rec["status"] or None, "none"))
            if amount is None:
                ds.issue("amount_unreadable", "decision", f"'{rec['amount']}' is not a clear amount.", tab=tab, review_key=key)
        accounts = {p.account: {"name": p.account, "parent": None, "segment": p.segment} for p in ds.projects}
        for a in payload.get("accounts") or []:
            if a.get("name") in accounts and a.get("parent"):
                accounts[a["name"]]["parent"] = a["parent"]
                accounts.setdefault(a["parent"], {"name": a["parent"], "parent": None, "segment": a["parent"]})
        ds.accounts = list(accounts.values())
        return ds

    def describe(self) -> dict:
        return {"kind": self.kind, "source": f"MCP tool {self.spec['tool']}",
                "source_kind": "mcp", "refresh_seconds": self.refresh, "last_error": self.last_error,
                "upload_allowed": False}
