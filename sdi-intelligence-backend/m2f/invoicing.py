"""
Invoicing rules: how each customer is invoiced, owned by the account managers.

Sage X3 is being asked (Jira SCRUM-377) to invoice deliveries automatically and
email the invoices, following each customer's rules. Those rules are CRM data:
the account managers know them, and Acuity needs them for the set-up. This is
where they're kept, one row per Sage customer code:

    invoice per        Delivery / Order / Monthly
    send invoices by   Email / Customer portal   (+ the email address(es) or the portal)
    PO number required Yes / No
    terms              Standard / Stage / Advance (+ detail)
    invoicing          Automatic / Manual         (which customers stay manual)

It is company-wide, not one team's workspace: every customer, whichever AM owns
it. A row can name the Monday2Friday account it belongs to (Boots UK, ...) and
its AM. Every change is recorded with who and when. The register goes out as an
"Invoicing rules" workbook whose columns are the ones it reads back in, so the
Sage X3 side can pre-fill customers from XREF_SAGE_BPC and an admin imports it.

Stored in M2F_DATA_DIR/_invoicing.sqlite. Nothing here talks to Sage X3.
"""
from __future__ import annotations

import csv
import io
import re
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

CHOICES = {
    "invoice_per": ("Delivery", "Order", "Monthly"),
    "send_by": ("Email", "Customer portal"),
    "po_required": ("Yes", "No"),
    "terms": ("Standard", "Stage", "Advance"),
    "invoicing": ("Automatic", "Manual"),
}
# Stored field -> column heading, in the order the workbook shows them. The same headings are
# read back in on import, so a sheet that went out comes back unchanged.
COLUMNS = [
    ("code", "Customer code"), ("name", "Customer name"), ("access_code", "Access code"),
    ("account", "Account"), ("am", "AM"),
    ("invoice_per", "Invoice per"), ("send_by", "Send invoices by"), ("invoice_emails", "Invoice email(s)"),
    ("customer_portal", "Customer portal"), ("po_required", "PO number required"),
    ("terms", "Terms"), ("terms_detail", "Terms detail"), ("invoicing", "Invoicing"), ("notes", "Notes"),
]
FIELDS = [f for f, _ in COLUMNS]
EDITABLE = [f for f in FIELDS if f != "code"]
LABELS = dict(COLUMNS)
# Headings people are likely to use for the same thing, so a hand-made sheet still imports.
ALIASES = {
    "customer code": "code", "sage code": "code", "sage customer code": "code", "bp code": "code", "bpcnum": "code",
    "customer": "name", "customer name": "name", "name": "name", "access code": "access_code", "access customer code": "access_code",
    "account": "account", "am": "am", "account manager": "am", "owner": "am",
    "invoice per": "invoice_per", "invoice frequency": "invoice_per", "send invoices by": "send_by", "send by": "send_by",
    "invoice email(s)": "invoice_emails", "invoice email": "invoice_emails", "invoice emails": "invoice_emails",
    "customer portal": "customer_portal", "portal": "customer_portal", "po number required": "po_required",
    "po required": "po_required", "terms": "terms", "terms detail": "terms_detail", "invoicing": "invoicing",
    "notes": "notes",
}
_EMAIL = re.compile(r"^[\w.+'-]+@[\w-]+(?:\.[\w-]+)+$")
_CODE = re.compile(r"^[A-Z0-9][A-Z0-9_.\-/]{0,29}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS customer (
    code TEXT PRIMARY KEY, name TEXT, access_code TEXT, account TEXT, am TEXT,
    invoice_per TEXT, send_by TEXT, invoice_emails TEXT, customer_portal TEXT, po_required TEXT,
    terms TEXT, terms_detail TEXT, invoicing TEXT, notes TEXT,
    created_at TEXT NOT NULL, created_by TEXT, updated_at TEXT NOT NULL, updated_by TEXT);
CREATE TABLE IF NOT EXISTS change_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, by TEXT, code TEXT NOT NULL,
    field TEXT NOT NULL, old TEXT, new TEXT);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean_code(code) -> str:
    c = str(code or "").strip().upper()
    if not _CODE.match(c):
        raise ValueError(f"'{code}' isn't a customer code. Use the Sage customer code, for example BOOTS01.")
    return c


def _choice(field: str, value) -> str | None:
    v = str(value or "").strip()
    if not v:
        return None
    for option in CHOICES[field]:
        if v.lower() == option.lower() or (field == "po_required" and v.lower() in {"y", "true", "1"} and option == "Yes") \
                or (field == "po_required" and v.lower() in {"n", "false", "0"} and option == "No"):
            return option
    raise ValueError(f"{LABELS[field]} must be one of {', '.join(CHOICES[field])} (not '{v}').")


def _emails(value) -> str | None:
    parts = [p.strip() for p in re.split(r"[;,\s]+", str(value or "")) if p.strip()]
    bad = [p for p in parts if not _EMAIL.match(p)]
    if bad:
        raise ValueError(f"'{bad[0]}' isn't an email address.")
    return "; ".join(parts) or None


def clean(data: dict) -> dict:
    """The editable fields present in data, checked and tidied. Blank means cleared."""
    out = {}
    for f in EDITABLE:
        if f not in data:
            continue
        v = data[f]
        if f in CHOICES:
            out[f] = _choice(f, v)
        elif f == "invoice_emails":
            out[f] = _emails(v)
        else:
            text = str(v or "").strip()
            out[f] = text[:500] or None
    return out


def missing(row: dict) -> list[str]:
    """What Acuity still needs for this customer before it can be set up."""
    need = [f for f in ("invoice_per", "send_by", "po_required", "terms", "invoicing") if not row.get(f)]
    if row.get("send_by") == "Email" and not row.get("invoice_emails"):
        need.append("invoice_emails")
    if row.get("send_by") == "Customer portal" and not row.get("customer_portal"):
        need.append("customer_portal")
    return need


class InvoicingRules:
    def __init__(self, data_root: str | Path):
        path = Path(data_root) / "_invoicing.sqlite"
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(SCHEMA)

    def _query(self, sql, params=()):
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, params).fetchall()]

    # ── Reading ──────────────────────────────────────────────────────────────
    def rows(self, q: str = "", account: str = "", incomplete: bool = False) -> list[dict]:
        rows = self._query("SELECT * FROM customer ORDER BY COALESCE(account, 'zzz'), name, code")
        out = []
        ql = q.strip().lower()
        for r in rows:
            r["missing"] = missing(r)
            if account and (r.get("account") or "") != account:
                continue
            if incomplete and not r["missing"]:
                continue
            if ql and ql not in " ".join(str(r.get(f) or "") for f in FIELDS).lower():
                continue
            out.append(r)
        return out

    def get(self, code: str) -> dict | None:
        rows = self._query("SELECT * FROM customer WHERE code = ?", (clean_code(code),))
        if not rows:
            return None
        rows[0]["missing"] = missing(rows[0])
        return rows[0]

    def summary(self) -> dict:
        rows = self.rows()
        return {"customers": len(rows), "complete": sum(1 for r in rows if not r["missing"]),
                "automatic": sum(1 for r in rows if r.get("invoicing") == "Automatic"),
                "manual": sum(1 for r in rows if r.get("invoicing") == "Manual"),
                "accounts": sorted({r["account"] for r in rows if r.get("account")}, key=str.lower)}

    def history(self, code: str | None = None, limit: int = 200) -> list[dict]:
        if code:
            return self._query("SELECT * FROM change_log WHERE code = ? ORDER BY id DESC LIMIT ?", (clean_code(code), limit))
        return self._query("SELECT * FROM change_log ORDER BY id DESC LIMIT ?", (limit,))

    # ── Changing ─────────────────────────────────────────────────────────────
    def _save(self, code: str, data: dict, by: str | None, at: str) -> list[tuple]:
        """The SQL for one customer's change, and its change-log rows. Nothing written yet."""
        current = self._query("SELECT * FROM customer WHERE code = ?", (code,))
        steps = []
        if not current:
            row = {f: data.get(f) for f in EDITABLE}
            cols = ["code", *EDITABLE, "created_at", "created_by", "updated_at", "updated_by"]
            steps.append((f"INSERT INTO customer ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                          (code, *[row[f] for f in EDITABLE], at, by, at, by)))
            steps.append(("INSERT INTO change_log (at, by, code, field, old, new) VALUES (?, ?, ?, ?, NULL, ?)",
                          (at, by, code, "added", data.get("name") or code)))
            return steps
        old = current[0]
        changed = {f: v for f, v in data.items() if (old.get(f) or None) != v}
        if not changed:
            return []
        sets = ", ".join(f"{f} = ?" for f in changed)
        steps.append((f"UPDATE customer SET {sets}, updated_at = ?, updated_by = ? WHERE code = ?",
                      (*changed.values(), at, by, code)))
        for f, v in changed.items():
            steps.append(("INSERT INTO change_log (at, by, code, field, old, new) VALUES (?, ?, ?, ?, ?, ?)",
                          (at, by, code, LABELS[f], old.get(f), v)))
        return steps

    def _run(self, steps: list[tuple]) -> None:
        with self._lock, self._db:
            for sql, params in steps:
                self._db.execute(sql, params)

    def save(self, code, data: dict, by: str | None) -> dict:
        code = clean_code(code)
        tidy = clean(data)
        if not self._query("SELECT code FROM customer WHERE code = ?", (code,)) and not tidy.get("name"):
            raise ValueError("A new customer needs a name.")
        self._run(self._save(code, tidy, by, now()))
        return self.get(code)

    def remove(self, code, by: str | None) -> None:
        code = clean_code(code)
        row = self.get(code)
        if row is None:
            raise KeyError(code)
        self._run([("DELETE FROM customer WHERE code = ?", (code,)),
                   ("INSERT INTO change_log (at, by, code, field, old, new) VALUES (?, ?, ?, 'removed', ?, NULL)",
                    (now(), by, code, row.get("name") or code))])

    # ── Spreadsheets in and out ──────────────────────────────────────────────
    @staticmethod
    def read_sheet(data: bytes) -> list[dict]:
        """Rows from an .xlsx (first sheet named 'Invoicing rules', else the first) or a .csv, keyed by field."""
        if data[:2] == b"PK":
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            ws = wb["Invoicing rules"] if "Invoicing rules" in wb.sheetnames else wb.worksheets[0]
            grid = [[("" if c is None else str(c).strip()) for c in row] for row in ws.iter_rows(values_only=True)]
        else:
            text = data.decode("utf-8-sig", errors="replace")
            grid = [[c.strip() for c in row] for row in csv.reader(io.StringIO(text))]
        if not grid:
            raise ValueError("The file is empty.")
        heads = [ALIASES.get(re.sub(r"\s+", " ", h.lower())) for h in grid[0]]
        if "code" not in heads:
            raise ValueError("The first row needs a 'Customer code' column (the Sage customer code).")
        rows = []
        for line in grid[1:]:
            rec = {f: line[i] if i < len(line) else "" for i, f in enumerate(heads) if f}
            if any(str(v).strip() for v in rec.values()):
                rows.append(rec)
        return rows

    def import_sheet(self, data: bytes, by: str | None, apply: bool = False) -> dict:
        """What importing a sheet would do (apply=False), or does it. Blank cells leave a field as it is,
        so a sheet carrying only codes and names never wipes rules people have filled in."""
        added, changed, unchanged, problems, steps = [], [], 0, [], []
        at = now()
        seen = set()
        for n, rec in enumerate(self.read_sheet(data), start=2):
            try:
                code = clean_code(rec.get("code"))
                if code in seen:
                    raise ValueError(f"{code} appears twice in the sheet.")
                seen.add(code)
                tidy = {f: v for f, v in clean({k: v for k, v in rec.items() if str(v or "").strip()}).items()}
                exists = self._query("SELECT * FROM customer WHERE code = ?", (code,))
                if not exists and not tidy.get("name"):
                    raise ValueError(f"{code} is new and has no name.")
                s = self._save(code, tidy, by, at)
                if not s:
                    unchanged += 1
                elif not exists:
                    added.append(code)
                else:
                    changed.append({"code": code, "fields": [LABELS[f] for f in tidy if (exists[0].get(f) or None) != tidy[f]]})
                steps += s
            except ValueError as exc:
                problems.append(f"Row {n}: {exc}")
        if apply and not problems:
            self._run(steps)
        return {"applied": bool(apply and not problems), "added": added, "changed": changed,
                "unchanged": unchanged, "problems": problems}

    def workbook(self, exported_by: str | None = None) -> bytes:
        from openpyxl import Workbook
        from openpyxl.styles import Font
        from openpyxl.worksheet.datavalidation import DataValidation
        wb = Workbook()
        ws = wb.active
        ws.title = "Invoicing rules"
        ws.append([h for _, h in COLUMNS] + ["Still needed", "Updated by", "Updated at"])
        for c in ws[1]:
            c.font = Font(bold=True)
        rows = self.rows()
        for r in rows:
            ws.append([r.get(f) for f in FIELDS] + [", ".join(LABELS[m] for m in r["missing"]) or None,
                                                    r.get("updated_by"), r.get("updated_at")])
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.number_format = "@"                 # codes stay text in Excel
                if cell.data_type == "f":               # text that starts with "=" stays text
                    cell.data_type = "s"
        last = max(len(rows) + 1, 500)
        for f, options in CHOICES.items():
            col = ws.cell(1, FIELDS.index(f) + 1).column_letter
            dv = DataValidation(type="list", formula1='"' + ",".join(options) + '"', allow_blank=True)
            dv.add(f"{col}2:{col}{last}")
            ws.add_data_validation(dv)
        for i, (_, h) in enumerate(COLUMNS, start=1):
            ws.column_dimensions[ws.cell(1, i).column_letter].width = max(12, min(40, len(h) + 6))
        ws.freeze_panes = "C2"
        hist = wb.create_sheet("Change history")
        hist.append(["When", "Who", "Customer code", "What", "Was", "Now"])
        for c in hist[1]:
            c.font = Font(bold=True)
        for h in self.history(limit=100000):
            hist.append([h["at"], h["by"], h["code"], h["field"], h["old"], h["new"]])
        about = wb.create_sheet("About")
        for row in (["Invoicing rules", "How each customer is invoiced, for the Sage X3 automatic invoicing set-up (SCRUM-377)."],
                    ["Exported at", now()], ["Exported by", exported_by],
                    ["Customers", len(rows)], ["Complete", sum(1 for r in rows if not r["missing"])],
                    ["Importing", "Edit the 'Invoicing rules' sheet and import it back in Monday2Friday. Blank cells "
                                  "leave a field as it is; the Customer code column is the key."]):
            about.append(row)
        about.column_dimensions["A"].width, about.column_dimensions["B"].width = 18, 90
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
