"""
Monday2Friday as an MCP server, so agents and Claude can read a workspace.

Endpoint:   POST /mcp/m2f   (MCP Streamable HTTP, JSON responses, stateless)
Identity:   the same sign-in as the pages (Entra session), or X-SDI-Key for a
            machine while the shared key is allowed. A caller sees only the
            workspaces its identity may open.
Tools:      read-only. Writing (freezes, variations, answers) stays in the app
            until it has the confirm-and-journal step VoiceCRM uses.
"""
from __future__ import annotations

import json

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26")
SERVER_INFO = {"name": "sdi-monday2friday", "version": "1"}
INSTRUCTIONS = ("Monday2Friday holds each SDI account team's forecast, projects, weekly review and open questions. "
                "Call list_workspaces first, then pass a workspace id to the other tools. Amounts are GBP; "
                "periods are YYYY-MM. Statuses come from the team's own source and may be Unclassified.")

_WS = {"workspace": {"type": "string", "description": "Workspace id from list_workspaces"}}
_ASOF = {"asof": {"type": "string", "pattern": r"^\d{4}-\d{2}$", "description": "Month to treat as this month, YYYY-MM"}}
TOOLS = [
    {"name": "list_workspaces", "description": "The workspaces this caller may open, with their owner and source.",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "get_dashboard",
     "description": "This month, next month and full-year forecast by status, forecast by account, and projects at risk.",
     "inputSchema": {"type": "object", "properties": {**_WS, **_ASOF}, "required": ["workspace"], "additionalProperties": False}},
    {"name": "list_projects", "description": "Projects in a workspace, optionally filtered by text or account.",
     "inputSchema": {"type": "object", "properties": {**_WS,
         "query": {"type": "string", "description": "Text to look for in name, PO, stage or next step"},
         "account": {"type": "string"}, "include_hidden": {"type": "boolean"}},
         "required": ["workspace"], "additionalProperties": False}},
    {"name": "get_project", "description": "One project with its forecast by month, import issues and variations.",
     "inputSchema": {"type": "object", "properties": {**_WS, "pid": {"type": "string"}},
                     "required": ["workspace", "pid"], "additionalProperties": False}},
    {"name": "get_weekly_review",
     "description": "What moved since a forecast freeze (the latest unless freeze_id is given), with reasons and open variations.",
     "inputSchema": {"type": "object", "properties": {**_WS, **_ASOF, "freeze_id": {"type": "integer"}},
                     "required": ["workspace"], "additionalProperties": False}},
    {"name": "get_open_questions", "description": "Decisions the workspace owner still has to make, with evidence and any answers.",
     "inputSchema": {"type": "object", "properties": {**_WS}, "required": ["workspace"], "additionalProperties": False}},
    {"name": "search_help", "description": "Search the Monday2Friday guide's FAQs.",
     "inputSchema": {"type": "object", "properties": {"question": {"type": "string"}},
                     "required": ["question"], "additionalProperties": False}},
]
for _t in TOOLS:
    _t["annotations"] = {"readOnlyHint": True, "openWorldHint": False}


class ToolError(Exception):
    pass


def _workspace(platform, user, wid):
    try:
        defn = platform.registry.get(wid or "")
    except KeyError:
        raise ToolError(f"No workspace '{wid}'. Call list_workspaces for the ids.")
    if not defn.allows(user):
        raise ToolError(f"No workspace '{wid}'. Call list_workspaces for the ids.")
    ws = platform.workspace(wid)
    if not ws.ready():
        raise ToolError(f"The workspace's source can't be read right now: {ws.error}")
    return ws


def _call(name: str, args: dict, platform, helpdesk, user) -> dict:
    if name == "list_workspaces":
        return {"workspaces": [w.summary() for w in platform.registry.visible_to(user)]}
    if name == "search_help":
        return {"matches": [{k: m[k] for k in ("id", "q", "a")} for m in helpdesk.search(args.get("question", ""))]}
    ws = _workspace(platform, user, args.get("workspace"))
    if name == "get_dashboard":
        return ws.dashboard(args.get("asof"))
    if name == "list_projects":
        q, acc = str(args.get("query") or "").lower(), args.get("account")
        rows = [p for p in ws.project_rows(include_hidden=bool(args.get("include_hidden")))
                if (not acc or p["account"] == acc)
                and (not q or q in " ".join(str(p.get(k) or "") for k in ("name", "po_ref", "stage", "next_step")).lower())]
        return {"count": len(rows), "projects": rows[:200], "truncated": len(rows) > 200}
    if name == "get_project":
        detail = ws.project_detail(args.get("pid", ""))
        if detail is None:
            raise ToolError("No project with that pid. Use list_projects to find it.")
        return detail
    if name == "get_weekly_review":
        fid = args.get("freeze_id") or (ws.latest_freeze() or {}).get("id")
        if not fid:
            raise ToolError("This workspace has no forecast freeze yet.")
        result = ws.review(int(fid), args.get("asof"))
        if result["freeze"] is None:
            raise ToolError(f"No freeze {fid} in this workspace.")
        return result
    if name == "get_open_questions":
        return {"questions": ws.questions()}
    raise ToolError(f"Unknown tool '{name}'.")


def handle(message, platform, helpdesk, user: dict):
    """One JSON-RPC message in, the response out (None for a notification)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or "method" not in message:
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
    mid, method, params = message.get("id"), message["method"], message.get("params") or {}
    if "id" not in message:                       # notifications, e.g. notifications/initialized
        return None

    def ok(result):
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    if method == "initialize":
        asked = params.get("protocolVersion")
        return ok({"protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                   "capabilities": {"tools": {"listChanged": False}},
                   "serverInfo": SERVER_INFO, "instructions": INSTRUCTIONS})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        try:
            data = _call(params.get("name"), params.get("arguments") or {}, platform, helpdesk, user)
        except ToolError as exc:
            return ok({"isError": True, "content": [{"type": "text", "text": str(exc)}]})
        text = json.dumps(data, default=str)
        return ok({"isError": False, "structuredContent": json.loads(text),
                   "content": [{"type": "text", "text": text}]})
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {method}"}}
