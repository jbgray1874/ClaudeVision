"""add_m2f_to_portal.py puts Monday2Friday CRM under the Sage X3 screens, only adds, and runs twice safely.

From 6 Dec 2026 the committed page already carries the item (MONDAY2FRIDAY_HANDOVER.md, step 3), so the
script has nothing to do there; these tests use a small page shaped like the portal's as it was before.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import add_m2f_to_portal as m  # noqa: E402

PAGE = Path(__file__).resolve().parents[1] / "sdi-intelligence-portal.html"
BEFORE = ("<nav>\n"
          '      <a data-view="dashboard"><svg></svg>Dashboard</a>\n'
          '      <div class="grp">AI Services</div>\n'
          "</nav>\n<main>\n"
          '    <section class="view" id="aisvc">\n    </section>\n'
          "</main>\n<script>\n"
          "  const labels={dashboard:'Dashboard',aisvc:'AI Services'};\n"
          "    SERVICES.forEach(s=>{\n      const a=document.createElement('a'); a.className='svc-link';\n    });\n"
          "</script>\n")
X3 = ('      <a data-view="liveorders"><svg></svg>Live Orders Sage X3</a>\n'
      '      <a data-view="tracker"><svg class="ic"></svg>Tracker Sage X3</a>\n'
      '      <div class="grp">AI Services</div>')


def _with_x3(text: str = BEFORE) -> str:
    """The page as the Sage X3 installer left it on the server (menu part only), before Monday2Friday."""
    return text.replace('      <div class="grp">AI Services</div>', X3, 1)


def test_the_committed_page_already_has_it():
    page = PAGE.read_text(encoding="utf-8")
    assert m.patch(page) == (page, [])


def test_it_goes_directly_under_tracker_and_adds_section_and_label():
    page = _with_x3()
    new, done = m.patch(page)
    assert len(done) == 4 and "AI Services" in done[3]
    assert "SERVICES.filter(s=>s.ai_services!==false).forEach" in new
    nav = new.split('<div class="grp">AI Services</div>')[0]
    assert nav.index('data-view="tracker"') < nav.index('data-view="m2f"')
    assert '      <a data-view="m2f">' in new                       # same indent as the other items
    assert '<section class="view" id="m2f"' in new and 'src="/m2f"' in new
    assert "const labels={dashboard:'Dashboard',m2f:'Monday2Friday CRM'," in new
    assert new.replace(m.NAV, "").replace(m.SECTION, "").replace("m2f:'Monday2Friday CRM',", "").replace("\n      \n", "\n") \
        .count("\n") >= page.count("\n") - 1                        # nothing else removed
    again, done2 = m.patch(new)
    assert again == new and done2 == []                              # a second run does nothing


def test_it_refuses_without_the_sage_x3_menu():
    with pytest.raises(m.NotReady, match="Sage X3 installer first"):
        m.patch(BEFORE)


def test_preview_changes_nothing_and_apply_backs_up(tmp_path, capsys):
    (tmp_path / m.PAGE).write_text(_with_x3(), encoding="utf-8")
    before = (tmp_path / m.PAGE).read_text(encoding="utf-8")
    assert m.main(["--target", str(tmp_path)]) == 0 and (tmp_path / m.PAGE).read_text(encoding="utf-8") == before
    assert "PREVIEW" in capsys.readouterr().out
    assert m.main(["--target", str(tmp_path), "--apply"]) == 0
    assert 'data-view="m2f"' in (tmp_path / m.PAGE).read_text(encoding="utf-8")
    assert list(tmp_path.glob(f"{m.PAGE}.bak-*"))
    assert m.main(["--target", str(tmp_path), "--apply"]) == 0 and "already in the menu" in capsys.readouterr().out
