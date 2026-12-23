"""Tests for the monthly commission email (23 Dec 2026): a month sent early is looked at again, and Access's December lines
are kept before Access is switched off. Made-up lines; nothing is read from Access and no email leaves.
Run: python test_rebate_monthly.py"""
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

H = Path(tempfile.mkdtemp())
os.environ.update(REBATE_HOME=str(H), DIGEST_IN_PORTAL_PYTHON="1")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rebate_monthly_email as M  # noqa: E402

fails, MAIL, READS = [], [], []


def ok(c, what):
    print(("PASS  " if c else "FAIL  ") + what)
    if not c:
        fails.append(what)


class T:
    BACKEND = H / "none"
    mail_conf = staticmethod(lambda: {})
    send_one = staticmethod(lambda conf, to, subject, body, att=(): MAIL.append((to, subject, body, len(att))) or "")


def line(inv, qty, when, part="10932-00-GA1 M&M", cust="AAA01"):
    return dict(customer_code=cust, customer_name="Made-up customer", part_code=part, description="Goalpost", price_per="100",
                quantity=str(qty), invoice_no=inv, invoice_date=when, due_date=when, order_no="1", order_date=when,
                project_no="", customer_rebate_pct="0")


LINES, GONE = [], []


def access(end):
    READS.append(end)
    if GONE:
        raise OSError("Access is switched off")
    return [dict(x) for x in LINES]


M._digest, M.access_lines = lambda: T, access
NOW = [dt.datetime(2026, 12, 23, 10, 0)]


class Day(dt.date):
    @classmethod
    def today(cls):
        return cls(*NOW[0].timetuple()[:3])


class Now(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(*NOW[0].timetuple()[:6])


class DT:                                                     # the module's clock, set by at()
    date, datetime, timedelta = Day, Now, dt.timedelta


M.dt = DT
(H / "recipients.txt").write_text("nick@example.com\nclaire@example.com\n")


def at(y, m, d, *cmd):
    NOW[0] = dt.datetime(y, m, d, 7, 40)
    MAIL.clear()
    r = M.main(list(cmd))
    return r, list(MAIL)


def fresh():
    for f in ("sent.json", "sent_figures.json", "access/access_lines_latest.tsv", "access/access_lines_latest.json"):
        (H / f).unlink(missing_ok=True)
    GONE.clear()
    LINES[:] = [line("1", 0, "2026-12-01")]


SCHED = ("send", "--scheduled")
print("== December sent early, nothing changes")
fresh()
r, m = at(2026, 12, 23, "send", "--month", "2026-12")
ok(r == 0 and len(m) == 2 and "December 2026 to accrue £0.00" in m[0][1], "23 Dec: December goes to everyone")
ok("Taken early, on 23 December 2026" in m[0][2] and "again on 05 January" in m[0][2] and m[0][3] == 2,
   "it says it was taken early and when it's looked at again; both files attached")
ok(at(2026, 12, 24, *SCHED) == (0, []), "24 Dec: nothing goes")
READS.clear()
ok(at(2027, 1, 1, *SCHED) == (0, []) and READS == [(2026, 12)], "1 Jan: Access's December lines are kept, no email")
ok(at(2027, 1, 4, *SCHED) == (0, []) and M._kept()[2]["taken"][:10] == "2027-01-04", "4 Jan: kept again")
GONE.append(1)
ok(at(2027, 1, 5, *SCHED) == (0, []), "5 Jan, Access gone, no change: no second email")
ok(at(2027, 1, 5, *SCHED) == (0, []) and at(2027, 1, 6, *SCHED) == (0, []), "nor on a rerun, nor the next day")

print("== December sent early, then a line is added")
fresh()
at(2026, 12, 23, "send", "--month", "2026-12")
LINES.append(line("2", 10, "2026-12-30"))
at(2027, 1, 4, *SCHED)
GONE.append(1)
r, m = at(2027, 1, 5, *SCHED)
ok(r == 0 and len(m) == 2 and m[0][1].startswith("Updated - ") and "to accrue £60.00 (sales £1,000.00)" in m[0][1],
   "5 Jan: an updated report goes, from the kept lines")
ok("replaces the report sent on 23 December" in m[0][2] and "It said £0.00 to accrue" in m[0][2], "it says what it replaces")
ok(at(2027, 1, 5, *SCHED) == (0, []), "once only")

print("== not sent early: as before")
fresh()
at(2027, 1, 4, *SCHED)
r, m = at(2027, 1, 5, *SCHED)
ok(len(m) == 2 and not m[0][1].startswith("Updated") and "Taken early" not in m[0][2], "5 Jan: December goes as normal")
ok(at(2027, 1, 5, *SCHED) == (0, []), "once only")

print("== Access gone before its lines were kept")
fresh()
at(2026, 12, 23, "check", "--month", "2026-12")
GONE.append(1)
r, m = at(2027, 1, 4, *SCHED)
ok(r == 1 and len(m) == 1 and "be kept, and Access is being switched off" in m[0][2], "4 Jan: one warning email, not a short report")
r, m = at(2027, 1, 5, *SCHED)
ok(r == 1 and len(m) == 1 and "not sent" in m[0][1], "5 Jan: the report isn't sent from the mid-December copy")

print("\nALL PASS" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
