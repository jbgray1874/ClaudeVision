"""Git holds everything the portal server runs: the Sage X3 screens and Monday2Friday CRM included.

Until 6 Dec 2026 the Sage X3 menu, its app.py mounts and its route modules were added to the server's own
files by the Sage X3 installer and held in no branch, so every deploy, restore or other copy of the page from
git took them off (1 Dec, 2-4 Dec, the laptop on 6 Dec). MONDAY2FRIDAY_HANDOVER.md step 3 put them here.
If one of these fails, something has gone back to being patched on the server: put it in the committed files.
"""
import importlib
import re
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
PAGE = (BACKEND / "sdi-intelligence-portal.html").read_text(encoding="utf-8")
APP = (BACKEND / "app.py").read_text(encoding="utf-8")

# The menu as it stands under Dashboard, in order: the Sage X3 screens, then Monday2Friday CRM.
MENU = ["liveorders", "protoorders", "x3search", "estx3", "comminv", "dailysales", "regrevenue", "tracker", "m2f"]
MODULES = ["live_orders_routes", "estimating_routes", "daily_sales_routes", "tracker_routes", "commercial_invoice_routes"]
BESIDE_APP = MODULES + ["guide_ask", "tracker_export"]
PAGES = ["live_orders_dashboard.html", "est_x3_page.html", "daily_sales_page.html", "tracker_page.html",
         "commercial_invoice_page.html", "system_architecture.html"]


def _nav() -> str:
    return PAGE.split('<div class="grp">AI Services</div>')[0]


def test_the_menu_has_the_sage_x3_screens_then_monday2friday_above_ai_services():
    nav = _nav()
    found = re.findall(r'<a data-view="([a-z0-9]+)"', nav)
    assert [v for v in found if v in MENU] == MENU


def test_each_of_those_menu_items_has_its_section_and_title_label():
    for view in MENU:
        assert f'<section class="view" id="{view}"' in PAGE, view
        assert f"{view}:'" in PAGE, view


def test_monday2friday_is_not_listed_again_under_ai_services():
    assert "SERVICES.filter(s=>s.ai_services!==false).forEach" in PAGE


def test_app_py_mounts_the_sage_x3_screens_guarded_and_monday2friday():
    assert "from m2f_routes import router as m2f_router" in APP
    assert APP.index("app.include_router(hr_router)") < APP.index("_x3_mod in")   # after HR: merges without conflict
    for mod in MODULES:
        assert f'"{mod}"' in APP, mod
    assert "except Exception" in APP.split("Sage X3 screens", 1)[1][:2500]   # one failing screen can't stop the portal


def test_the_sage_x3_modules_and_pages_sit_beside_app_py():
    for mod in BESIDE_APP:
        assert (BACKEND / f"{mod}.py").is_file(), mod
    for page in PAGES:
        assert (BACKEND / page).is_file(), page


def test_each_sage_x3_module_imports_and_has_a_router():
    sys.path.insert(0, str(BACKEND))
    for mod in MODULES:
        assert hasattr(importlib.import_module(mod), "router"), mod


def test_the_monday2friday_menu_script_has_nothing_left_to_do():
    import add_m2f_to_portal
    assert add_m2f_to_portal.patch(PAGE) == (PAGE, [])
