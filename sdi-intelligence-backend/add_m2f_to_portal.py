"""Puts Monday2Friday CRM in the SDI Intelligence menu, directly under the Sage X3 screens.

FROM 6 DEC 2026 THE COMMITTED PAGE ALREADY CARRIES IT (with the Sage X3 menu), so this finds it there and
does nothing. It is kept only for a page from before then. Don't patch the server's page: change the committed one.

    python add_m2f_to_portal.py              # PREVIEW: says what it would change, changes nothing
    python add_m2f_to_portal.py --apply      # makes the change (backs the page up first)
    python add_m2f_to_portal.py --target <backend folder>

WHY A SCRIPT, ON THE SERVER. The Sage X3 screens (Live Orders ... Tracker Sage X3) are added
to the server's own sdi-intelligence-portal.html by the Sage X3 installer
(add_live_orders_to_portal.py, branch claude/eloquent-babbage-o9etz3), each inserted just above
the "AI Services" heading. No branch of this repository holds them, so a Monday2Friday item put
in the committed page would sit ABOVE them, and the deploy holds the server's page back anyway.
So, like the installer, this adds its lines to the server's page in place:

  1. the menu item "Monday2Friday CRM", straight after the Tracker Sage X3 item;
  2. its section: the Monday2Friday app (/m2f) in a full-width frame, like the Sage X3 screens;
  3. its label in the title bar;
  4. the AI Services list leaves out any service marked "ai_services": false in services.json,
     which Monday2Friday is, so it's listed once, under the Sage X3 screens.

It only ADDS, backs the page up first as sdi-intelligence-portal.html.bak-<date time>, and is
safe to run twice (an item already there is left alone). It refuses if the Sage X3 menu isn't
on the page, because the item would then land above those screens once they're put back: run
the Sage X3 installer first, then this. No restart is needed (the page is read from disk on
every request), but do a hard refresh. Nothing in .env, app.py or anything else is touched.

The Sage X3 side has been asked to carry the same item in its own portal-branch commit; when
that lands, this finds the item already there and does nothing.
"""
from __future__ import annotations

import argparse
import datetime as dt
import shutil
import sys
from pathlib import Path

PAGE = "sdi-intelligence-portal.html"
VIEW = "m2f"
NAV = ('<a data-view="m2f"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">'
       '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>'
       '<line x1="3" y1="13" x2="21" y2="13"/></svg>Monday2Friday CRM</a>')
SECTION = ('    <section class="view" id="m2f" style="max-width:none">\n'
           '      <iframe id="m2f-frame" title="Monday2Friday CRM" src="/m2f" loading="lazy" '
           'style="width:100%;height:calc(100vh - 150px);border:0;border-radius:10px;background:var(--bg)"></iframe>\n'
           '    </section>\n')
TRACKER = '<a data-view="tracker">'
SECTION_ANCHOR = '    <section class="view" id="aisvc">'
LABELS_ANCHOR = "const labels={dashboard:'Dashboard',"
SVC_LOOP = "    SERVICES.forEach(s=>{\n      const a=document.createElement('a'); a.className='svc-link';"
SVC_FILTERED = ("    SERVICES.filter(s=>s.ai_services!==false).forEach(s=>{\n      const a=document.createElement('a'); "
                "a.className='svc-link';")


class NotReady(Exception):
    """The page isn't in a state this can safely change."""


def patch(page: str) -> tuple[str, list[str]]:
    """The page with Monday2Friday CRM added, and what was done. Raises NotReady if it can't be placed."""
    done = []
    if f'data-view="{VIEW}"' not in page:
        i = page.find(TRACKER)
        if i < 0:
            raise NotReady("The Sage X3 menu isn't on this page (no Tracker Sage X3 item). Run the Sage X3 installer "
                           "first (add_live_orders_to_portal.py --apply), then this.")
        end = page.find("</a>", i)
        if end < 0:
            raise NotReady("The Tracker Sage X3 menu item isn't closed; the page looks damaged.")
        end += len("</a>")
        line_start = page.rfind("\n", 0, i) + 1
        indent = page[line_start:i] if page[line_start:i].strip() == "" else "      "
        page = page[:end] + "\n" + indent + NAV + page[end:]
        done.append("menu item 'Monday2Friday CRM', under Tracker Sage X3")
    if f'id="{VIEW}"' not in page.replace('data-view="m2f"', ""):
        if SECTION_ANCHOR not in page:
            raise NotReady("Can't find where the portal's sections start (the AI Services section).")
        page = page.replace(SECTION_ANCHOR, SECTION + SECTION_ANCHOR, 1)
        done.append("its section: Monday2Friday (/m2f) in a full-width frame")
    if f"{VIEW}:'" not in page:
        if LABELS_ANCHOR not in page:
            raise NotReady("Can't find the portal's title-bar labels.")
        page = page.replace(LABELS_ANCHOR, LABELS_ANCHOR + "m2f:'Monday2Friday CRM',", 1)
        done.append("its title-bar label")
    if "s.ai_services!==false" not in page:
        if SVC_LOOP in page:
            page = page.replace(SVC_LOOP, SVC_FILTERED, 1)
            done.append("Monday2Friday taken off the AI Services list (it has its own menu item now)")
        else:
            done.append("NOTE: couldn't find the AI Services list code, so Monday2Friday may still be listed there too")
    return page, done


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--target", default=r"C:\ClaudeVision\sdi-intelligence-backend", help="the portal's backend folder")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    path = Path(a.target) / PAGE
    if not path.exists():
        print(f"No {PAGE} in {a.target}")
        return 2
    text = path.read_text(encoding="utf-8")
    try:
        new, done = patch(text)
    except NotReady as exc:
        print(f"Nothing changed. {exc}")
        return 1
    if not done:
        print("Nothing to do: Monday2Friday CRM is already in the menu.")
        return 0
    print(("APPLYING" if a.apply else "PREVIEW (nothing changed; add --apply to make these changes)") + f" in {path}:")
    for d in done:
        print("  -", d)
    if not a.apply:
        return 0
    backup = path.with_name(f"{PAGE}.bak-{dt.datetime.now():%Y%m%d-%H%M%S}")
    shutil.copy2(path, backup)
    path.write_text(new, encoding="utf-8")
    print(f"Done. Backup: {backup.name}. No restart needed: do a hard refresh in the browser.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
