"""Tests for new_server_check.py on made-up settings. Run: python test_new_server_check.py"""
import io
import os
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

import new_server_check as N

bad = 0


def ok(cond, what):
    global bad
    bad += not cond
    print(("PASS  " if cond else "FAIL  ") + what)


d = Path(tempfile.mkdtemp())
b = d / "ClaudeVision" / "sdi-intelligence-backend"
(b / "env").mkdir(parents=True)
share = d / "share"
share.mkdir()
SECRET = "S3cr3t-Value"
(b / "env" / "common.env").write_text("SHARED=one\nSDI_PORT=1\n", encoding="utf-8")
(b / ".env").write_text("\ufeff# notes = ignored\n"
                        f"SDI_DB_PASSWORD={SECRET}\n"
                        "SDI_PORT=8071\n"
                        f"SDI_SQL_CONN=\"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER=10.0.0.200;UID=u;PWD={SECRET}\"\n"
                        "SDI_DB_DRIVER=ODBC Driver 18 for SQL Server\n"
                        f"CRAFT_URL=http://user:{SECRET}@127.0.0.1:8090/api?key={SECRET}\n"
                        "SAMEDAY=SDI-APP01:8077\nNOT_OLD=http://10.0.0.50:9\nPUBLIC=https://sdi-app01.sdi.local:8443\n"
                        "SDI_FILE_ROOTS=\\\\srv\\a one|\\\\srv\\b\n"
                        "RUNS=C:\\Users\\someone\\SDI_X3_runs\n"
                        "export X3_EXPORT_DIR=C:\\ProgramData\\SDI\\x\n", encoding="utf-8")
g = N.settings(b)
ok(g["SDI_PORT"] == "8071" and g["SHARED"] == "one", ".env wins over common.env, and both are read")
ok("notes" not in " ".join(g) and g["X3_EXPORT_DIR"].endswith("\\x"), "comments are skipped, 'export' is allowed")
ok(N.drivers(g) == ["ODBC Driver 17 for SQL Server", "ODBC Driver 18 for SQL Server"], "both SQL drivers are found")
ok(N.addresses(g["CRAFT_URL"]) == ["http://127.0.0.1:8090"], "an address shows without its sign-in, path or key")
ok(N.addresses(g["SAMEDAY"]) == ["sdi-app01:8077"] and N.addresses(g["PUBLIC"]) == ["https://sdi-app01.sdi.local:8443"],
   "the old server is found by name, in any case")
ok(N.addresses(g["NOT_OLD"]) == [] and N.addresses(g["SDI_SQL_CONN"]) == [], "10.0.0.50 and 10.0.0.200 aren't the old server")
ok(N.folders(g, "network") == [("SDI_FILE_ROOTS", r"\\srv\a one"), ("SDI_FILE_ROOTS", r"\\srv\b")], "each network folder, spaces kept")
ok([k for k, _ in N.folders(g, "local")] == ["RUNS", "X3_EXPORT_DIR"], "local folders")
ok(N.on_old(r"C:\Users\x", r"\\10.0.0.5\c$") == r"\\10.0.0.5\c$\Users\x"
   and N.on_old(r"D:\y", r"\\10.0.0.5\c$") == r"\\10.0.0.5\d$\y", "a local folder's place on the old server")

t = d / "Windows" / "System32" / "Tasks"
t.mkdir(parents=True)
xml = ('<?xml version="1.0" encoding="UTF-16"?><Task xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task"><Settings>'
       '<Enabled>{0}</Enabled></Settings><Actions><Exec><Command>{1}</Command><Arguments>{2}</Arguments></Exec></Actions></Task>')
(t / "SDI top-up").write_text(xml.format("true", "powershell", r"-File C:\SDI_X3\repo\sagex3\x3_sync.ps1 -Env mig"), encoding="utf-16")
(t / "SDI other").write_text(xml.format("false", "x.exe", f"--token {SECRET}"), encoding="utf-16")
(t / "SDI broken").write_bytes(b"junk")
(t / "Vendor job").write_text("x", encoding="utf-16")
rows = N.old_tasks(str(d))
ok(any("on " in r and "SDI top-up" in r and r"sagex3\x3_sync.ps1 -Env mig" in r for r in rows), "our task: on, its script and options")
ok(any("off" in r and r.endswith("SDI other") for r in rows), "another task: off, its command not shown")
ok(any("SDI broken" in r and "couldn't" in r for r in rows) and not any("Vendor" in r for r in rows), "a bad file is said; others' tasks are left out")

ok(N.try_folder("SDI_FILE_ROOTS", str(share)).startswith("  OK") and not list(share.iterdir()), "a read folder is only listed")
ok("can save there" in N.try_folder("EST_SHARE", str(share)) and not list(share.iterdir()), "a save folder is tested and left clean")
ok(N.try_folder("EST_SHARE", str(d / "none")).startswith("  FAIL"), "a missing folder fails")

buf = io.StringIO()
with redirect_stdout(buf):
    N.main(["settings", "--backend", str(b), "--old", "127.0.0.1", "--old-root", str(d)])
    N.main(["access", "--backend", str(b)])
out = buf.getvalue()
ok(SECRET not in out and "PWD" not in out, "no password or key in anything shown")
ok("-- end --" in out and "the Sage X3 settings file isn't here" in out, "the access check finishes and says what's missing")
ok("isn't here" in out and "RUNS: C:\\Users\\someone\\SDI_X3_runs" in out, "a folder that wasn't copied is listed")

# the database test: a stand-in pyodbc whose error repeats the connection string
(b / "pyodbc.py").write_text("def connect(v, **k):\n    raise Exception('refused for ' + v)\n")
(b / "config.py").write_text(f"DB_CONFIGURED = True\ndef db_connection_string():\n    return 'DRIVER=x;UID=u;PWD={SECRET};Encrypt=yes'\n")
(b / "dotenv.py").write_text("def dotenv_values(f):\n    return {'SDI_SQL_CONN': 'DRIVER=y;PWD=" + SECRET + "', 'X': '1'}\n")
r = N.try_database(type("A", (), {"backend": str(b)}), g)
ok(r.count("FAIL") == 2 and SECRET not in r and "the portal" in r and "SDI_SQL_CONN" in r, "both connections are tried; the password is hidden in an error")
print("\nALL PASS" if not bad else f"\n{bad} FAILED")
sys.exit(bool(bad))
