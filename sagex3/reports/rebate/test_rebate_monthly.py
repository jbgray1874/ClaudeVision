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

print("== 27 Dec: Nick's four brands, the month he gave, and a bay nobody has listed")
fresh()
LINES[:] = [dict(line("10", 10, "2026-10-30", "10932-00-GA1 PEP"), description="Pepsi"),
            dict(line("11", 5, "2026-10-30", "10932-00-GA1 M&M"), description="Goalpost"),
            dict(line("12", 2, "2026-12-11", "10932-00-GA CCE"), description="Coke"),
            dict(line("13", 3, "2026-11-20", "OS Guinness Bay"), description="Bay"),
            dict(line("14", 7, "2026-12-02", "12264-01 OS CCE"), description="Drinks bay"),
            dict(line("15", 7, "2026-12-02", "12264-01 OS CCE", cust="WMM01"), description="Drinks bay"),
            dict(line("16", 9, "2026-10-01", "12264-01 OS"), description="Drinks bay"),
            dict(line("19", 8, "2026-10-30", "12264-01 OS"), description="Drinks bay"),
            dict(line("17", 1, "2026-12-03", "99999-X"), description="OS bay for Morrisons"),
            dict(line("18", 1, "2026-12-03", "10083-00-GA1"), description="Another goalpost")]
r, m = at(2026, 12, 28, "send", "--month", "2026-12")
ok("to accrue £12.00 (sales £200.00)" in m[0][1] and "year to date £90.00" in m[0][1],
   "December 200 (Coke); year 1,500: Pepsi moved from 30 Oct to November, October's other line stays out")
ok("Earlier months this year: November 2026 £78.00 (sales £1,300.00)" in m[0][2], "November is shown: Pepsi 1,000 + Guinness 300")
chk = m[0][2].split("Not counted - ", 1)[1].split("</p>")[0]
ok("12264-01 OS CCE, invoice 14, £700.00" in chk and "99999-X" in chk, "the unlisted drinks bay and the one named Morrisons are flagged")
ok("12264-01 OS, invoice 19, £800.00" in chk, "28 Dec: the Pepsi drinks bays, dated 30 October, are flagged too and add nothing")
ok("invoice 15" not in chk and "invoice 16" not in chk and "10083" not in chk,
   "not flagged: Morrisons' own order, last year's, another retailer's")
import openpyxl  # noqa: E402
wb = openpyxl.load_workbook(next((H / "runs").glob("2026-12_20261228-*")) / "SDI_Morrisons_Commission_2026-12.xlsx")
ok("Not on the list - check" in wb.sheetnames and wb["Not on the list - check"].max_row == 4, "and on the workbook's own sheet")
B = __import__("build_rebate_report")
sql = (Path(M.__file__).parent / "rebate_rolling.sql").read_text(encoding="utf-8")
ok(all(f"'{r['part_code'].strip()}'" in sql for r in B.csv.DictReader(open(Path(M.__file__).parent / "rebate_parts.csv"))),
   "the SQL's list and rebate_parts.csv are the same")
old = B.build(next((H / "runs").glob("2026-12_20261228-*")) / "lines.tsv", H / "roll", end=(2026, 10))
ok(float(old["grand"]) == 500.0, "last year (to October) is unchanged: Pepsi isn't added to it")

print("\nALL PASS" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
