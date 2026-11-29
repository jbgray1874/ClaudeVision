"""Run in the portal checkout. Only signed-in, unambiguous membership supplies a briefing preference."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from starlette.requests import Request
from sameday_proxy import headers_out


class BriefingRoleHeaderTests(unittest.TestCase):
    def test_role_is_derived_from_the_portal_identity(self):
        request = Request({"type": "http", "scheme": "http", "method": "GET", "path": "/sameday/",
                           "headers": [(b"x-sdi-briefing-role", b"design")]})
        settings = {"SDI_LIVE_ACCOUNT_MANAGER_OIDS": "am-group", "SDI_LIVE_DESIGN_OIDS": "design-oid",
                    "SDI_LIVE_CUSTOMER_SERVICE_OIDS": "cs-group"}
        for oid, groups, role in (("person", ["AM-GROUP"], "account_manager"),
                                  ("design-oid", [], "design"), ("person", ["cs-group"], "customer_service"),
                                  ("design-oid", ["am-group"], None), ("person", [], None)):
            with self.subTest(oid=oid, groups=groups), patch.dict(os.environ, settings):
                user = {"kind": "user", "oid": oid, "email": "am@example.com", "groups": groups}
                self.assertEqual(headers_out(request, user).get("X-SDI-Briefing-Role"), role)
                self.assertNotIn("X-SDI-Briefing-Role", headers_out(request, None))
