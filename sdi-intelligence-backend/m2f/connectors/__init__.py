"""
Connector registry. A workspace names a kind; this turns it into a Connector.

Built in:   excel_tracker   a tracker workbook on the file share
            mcp             a tool on any MCP server (Sage X3, SharePoint, ...)

More kinds without touching this file: put a module on the service's path that
calls register("my_kind", MyConnector), and list it in M2F_CONNECTOR_PLUGINS
(comma separated). It is imported when the registry is first used.
"""
from __future__ import annotations

import importlib
import os
from pathlib import Path

from m2f.connectors.base import Connector, ConnectorError  # noqa: F401
from m2f.connectors.excel_tracker import ExcelTrackerConnector
from m2f.connectors.mcp_source import McpConnector

_KINDS: dict[str, type[Connector]] = {}
_plugins_loaded = False


def register(kind: str, cls: type[Connector]) -> None:
    if not kind or not issubclass(cls, Connector):
        raise ValueError("register(kind, ConnectorSubclass)")
    _KINDS[kind] = cls


register(ExcelTrackerConnector.kind, ExcelTrackerConnector)
register(McpConnector.kind, McpConnector)


def _load_plugins() -> None:
    global _plugins_loaded
    if _plugins_loaded:
        return
    _plugins_loaded = True
    for name in filter(None, (x.strip() for x in os.getenv("M2F_CONNECTOR_PLUGINS", "").split(","))):
        importlib.import_module(name)


def kinds() -> list[str]:
    _load_plugins()
    return sorted(_KINDS)


def validate_spec(spec: dict, source: str = "") -> None:
    _load_plugins()
    cls = _KINDS.get(spec.get("kind"))
    if cls is None:
        raise ValueError(f"{source}: unknown connector kind '{spec.get('kind')}' (known: {', '.join(sorted(_KINDS))})")
    cls.validate(spec)


def create(spec: dict, data_dir: Path) -> Connector:
    validate_spec(spec)
    return _KINDS[spec["kind"]](spec, data_dir)
