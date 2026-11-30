"""
The connector contract. A connector turns one data source into a Dataset.

    kind            the name a workspace uses: {"connector": {"kind": "..."}}
    validate(spec)  reject a bad workspace setting at load time, not at first use
    fingerprint()   changes whenever the source changes; the workspace re-loads then
    load()          read the source into a Dataset (projects, forecast lines, issues ...)
    describe()      what the Settings page shows about the source

A connector never invents data. Records it cannot read cleanly are left out,
or kept raw, and reported as issues on the Dataset.
"""
from __future__ import annotations

from pathlib import Path

from m2f.tracker_import import ForecastLine, ImportIssue, Project, TrackerImport as Dataset  # noqa: F401


class ConnectorError(RuntimeError):
    """The source can't be read right now. The message is shown to people as is."""


class Connector:
    kind = ""
    capabilities = frozenset({"projects", "forecast"})
    supports_upload = False

    def __init__(self, spec: dict, data_dir: Path):
        self.spec = spec
        self.data_dir = Path(data_dir)

    @classmethod
    def validate(cls, spec: dict) -> None:
        """Raise ValueError for a setting that can never work."""

    def fingerprint(self) -> str | None:
        raise NotImplementedError

    def load(self) -> Dataset:
        raise NotImplementedError

    def describe(self) -> dict:
        return {"kind": self.kind}

    def save_upload(self, data: bytes) -> None:
        raise ConnectorError("This workspace's source can't be replaced by uploading a file.")
