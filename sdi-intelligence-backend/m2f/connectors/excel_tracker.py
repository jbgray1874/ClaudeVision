"""
excel_tracker: a team's tracker workbook on the file share.

    {"kind": "excel_tracker",
     "path": "env:M2F_TRACKER_PATH",     # UNC path, or "env:NAME"
     "allow_upload": true,               # a copy can be loaded from Settings for testing
     "profile": { ... }}                 # TrackerProfile: tabs, legend words, totals sheet ...

The workbook is opened read-only and re-read whenever it is saved. When uploads
are allowed, the newer of the configured file and the uploaded copy is used.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from m2f.connectors.base import Connector, ConnectorError
from m2f.tracker_import import TrackerProfile, import_tracker
from m2f.workspaces import env_value


class ExcelTrackerConnector(Connector):
    kind = "excel_tracker"

    @classmethod
    def validate(cls, spec: dict) -> None:
        TrackerProfile.from_dict(spec.get("profile"))
        unknown = set(spec) - {"kind", "path", "allow_upload", "profile"}
        if unknown:
            raise ValueError(f"unknown excel_tracker setting(s): {', '.join(sorted(unknown))}")

    def __init__(self, spec: dict, data_dir: Path):
        super().__init__(spec, data_dir)
        self.profile = TrackerProfile.from_dict(spec.get("profile"))
        self.supports_upload = bool(spec.get("allow_upload"))

    def configured_path(self) -> Path | None:
        value = env_value(self.spec.get("path"))
        return Path(value) if value else None

    def uploaded_path(self) -> Path:
        return self.data_dir / "uploaded_tracker.xlsx"

    def source_path(self) -> Path | None:
        candidates = [p for p in (self.configured_path(),) if p and p.exists()]
        if self.supports_upload and self.uploaded_path().exists():
            candidates.append(self.uploaded_path())
        return max(candidates, key=lambda p: p.stat().st_mtime) if candidates else None

    def fingerprint(self) -> str | None:
        path = self.source_path()
        return f"{path}|{path.stat().st_mtime}" if path else None

    def load(self):
        path = self.source_path()
        if path is None:
            where = self.spec.get("path") or "no path"
            raise ConnectorError(f"No tracker found ({where}). Set the path in .env"
                                 + (" or load a copy from Settings." if self.supports_upload else "."))
        try:
            return import_tracker(path, self.profile)
        except Exception as exc:  # noqa: BLE001 - a damaged or locked workbook is reported, not raised
            raise ConnectorError(f"Could not read {path.name}: {exc}") from exc

    def describe(self) -> dict:
        path = self.source_path()
        return {
            "kind": self.kind,
            "source": path.name if path else None,
            "source_kind": None if not path else ("uploaded" if path == self.uploaded_path() else "configured"),
            "source_modified": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds") if path else None,
            "upload_allowed": self.supports_upload,
        }

    def save_upload(self, data: bytes) -> None:
        if not self.supports_upload:
            raise ConnectorError("Uploading a tracker is switched off for this workspace.")
        if not data.startswith(b"PK"):
            raise ConnectorError("That file is not an .xlsx workbook.")
        self.uploaded_path().parent.mkdir(parents=True, exist_ok=True)
        self.uploaded_path().write_bytes(data)
