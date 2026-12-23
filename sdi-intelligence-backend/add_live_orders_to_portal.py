"""Adds Live Orders, Estimate → X3 and Daily Sales to a running SDI Intelligence portal. Written 20 Nov 2026 (Estimate →
X3 added the same evening; Daily Sales & Invoice Report 29 Nov).

    python add_live_orders_to_portal.py                        # PREVIEW: shows what it would change, changes nothing
    python add_live_orders_to_portal.py --apply                # makes the changes (backs up first)
    python add_live_orders_to_portal.py --target <backend folder> --runs <SDI_X3_runs folder>
    python add_live_orders_to_portal.py --finance-passcode    # Daily Sales: makes up a passcode and shows it ONCE
    python add_live_orders_to_portal.py --revenue-passcode    # Regional Revenue: its own passcode, shown ONCE
                                                              # (write it down); only a hash is stored
    python add_live_orders_to_portal.py --sql-connection      # Daily Sales' Access build: copy the read-only SQL
                                                              # Server connection string first (from the clipboard)

Default target: C:\\ClaudeVision\\sdi-intelligence-backend (the folder the SDIIntelligence service runs). It only ADDS:
  1. live_orders_routes.py + live_orders_dashboard.html and estimating_routes.py + est_x3_page.html (+ guide_ask.py,
     the "Ask the guide" box on both, 25 Nov), next to app.py
  2. two lines in app.py that mount the Live Orders endpoints (beside the HR ones)
  3. a "Live Orders" menu item, its page (the dashboard in a frame) and its label in sdi-intelligence-portal.html
  4. the Live Orders settings in .env (only those missing; a LIVE_ORDERS_ROUTES whose file isn't there is commented
     out, so the routings come from Sage X3): runs folder, Production's folder (network path), the
     repo's live_orders folder, the route file, the X3 API settings file and exports folder - full paths, because
     the service runs as a system account (no mapped drives, no home folder of yours)
  5. Daily Sales (29 Nov): daily_sales_routes.py + daily_sales_page.html, its mount, menu item ("Daily Sales", under
     Estimate → X3), page and label, and its settings in .env (DS_HOME, DS_RUNS, DS_PYTHON, DAILY_SALES_CONFIG).
     FINANCE ONLY: its data needs the Finance passcode too (--finance-passcode); without one the page stays locked.
  6. Tracker (30 Nov): tracker_routes.py + tracker_export.py + tracker_page.html, its mount, menu item ("Tracker",
     under Daily Sales), page and label, and TRACKER_ITEMS / TRACKER_RUNS in .env. The item list comes with the repo
     copy (robocopy).
  7. Commercial Invoices (30 Nov): commercial_invoice_routes.py + commercial_invoice_page.html, its mount, menu item
     (under Estimate -> X3), page and label, and CI_HOME / CI_RUNS / CI_SETTINGS in .env.
  9. SDI Sage X3 Search (2 Dec): a menu item under Prototype Orders, its page (the repo's x3_search_page.html, served
     by live_orders_routes.py) and its label. No new mount or setting: it reads Live Orders' Sage X3 data.
  8. Prototype Orders (2 Dec, LO-10): a menu item under Live Orders, its page (the repo's prototype_orders_page.html,
     served by live_orders_routes.py) and its label. No new mount or setting: it reads Live Orders' Sage X3 data.
 10. Regional Revenue Generation Sage X3 (4 Dec, board): a menu item under Daily Sales, its page (the repo's
     regional_revenue_page.html, served by live_orders_routes.py) and its label. No new mount or setting: it reads
     Sage X3's sales invoices through Live Orders' X3 settings. Locked by its OWN passcode (6 Dec; --revenue-passcode),
     not Daily Sales' Finance passcode: without one the page stays locked.
Every changed file is backed up first as <name>.bak-<date time>. Safe to run twice: anything already there is skipped.
Nothing else is touched. Restart the SDIIntelligence service afterwards so app.py is re-read.
"""
import argparse
import json
import os
import re
import datetime as dt
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DASH = REPO / "sagex3" / "production" / "live_orders" / "live_orders_dashboard.html"
EST_PAGE = REPO / "sagex3" / "estimating" / "est_x3_page.html"
DS_PAGE = REPO / "sagex3" / "reports" / "daily_sales" / "daily_sales_page.html"
TR_PAGE = REPO / "sagex3" / "tracker" / "tracker_page.html"
CI_PAGE = REPO / "sagex3" / "reports" / "commercial_invoice" / "commercial_invoice_page.html"

MOUNT = ('# -- Live Orders (Sage X3 -> board -> dashboard), read-only --\n'
         'from live_orders_routes import router as live_orders_router\n'
         'app.include_router(live_orders_router)\n')
NAV = ('      <a data-view="liveorders"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
       'stroke-width="2"><rect x="3" y="4" width="18" height="16" rx="2"/><line x1="7" y1="9" x2="17" y2="9"/>'
       '<line x1="7" y1="13" x2="13" y2="13"/><line x1="7" y1="17" x2="15" y2="17"/></svg>Live Orders</a>\n')
SECTION = ('    <section class="view" id="liveorders">\n'
           '      <iframe id="lo-frame" title="Live Orders" style="width:100%;height:calc(100vh - 150px);border:0;'
           'border-radius:10px;background:#fff"></iframe>\n'
           '    </section>\n')
EST_MOUNT = ('# -- Estimate -> Sage X3 (estimate -> product / BOM / route import files + write-up), read-only to X3 --\n'
             'from estimating_routes import router as estimating_router\n'
             'app.include_router(estimating_router)\n')
EST_NAV = ('      <a data-view="estx3"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
           'stroke-width="2"><path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/>'
           '<path d="M9 14h6"/><path d="M12 11v6"/></svg>Estimate → X3</a>\n')
EST_SECTION = ('    <section class="view" id="estx3">\n'
               '      <iframe id="est-frame" title="Estimate to Sage X3" style="width:100%;height:calc(100vh - 150px);border:0;'
               'border-radius:10px;background:transparent"></iframe>\n'
               '    </section>\n')
EST_FRAME_JS = ('  // Estimate -> X3: the page calls /api/estimate-x3 with the portal key (after #, never sent to the server)\n'
                '  (function(){const f=document.getElementById("est-frame");'
                'if(f)f.src="/api/estimate-x3/page#key="+encodeURIComponent(API_KEY||"");})();\n')
DS_MOUNT = ('# -- Daily Sales & Invoice Report (Sage X3 only, read-only; finance only: passcode) --\n'
            'from daily_sales_routes import router as daily_sales_router\n'
            'app.include_router(daily_sales_router)\n')
DS_NAV = ('      <a data-view="dailysales"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
          'stroke-width="2"><line x1="4" y1="20" x2="20" y2="20"/><rect x="6" y="11" width="3" height="7"/>'
          '<rect x="11" y="7" width="3" height="11"/><rect x="16" y="4" width="3" height="14"/></svg>Daily Sales</a>\n')
DS_SECTION = ('    <section class="view" id="dailysales">\n'
              '      <iframe id="ds-frame" title="Daily Sales and Invoice Report" style="width:100%;height:calc(100vh - 150px);'
              'border:0;border-radius:10px;background:transparent"></iframe>\n'
              '    </section>\n')
DS_FRAME_JS = ('  // Daily Sales: the page calls /api/daily-sales with the portal key (after #, never sent to the server) and,\n'
               '  // for any figure, the Finance passcode typed on the page itself\n'
               '  (function(){const f=document.getElementById("ds-frame");'
               'if(f)f.src="/api/daily-sales/page#key="+encodeURIComponent(API_KEY||"");})();\n')
TR_MOUNT = ('# -- Programme tracker (Jira / reports / questions; export for Acuity, import their copy) --\n'
            'from tracker_routes import router as tracker_router\n'
            'app.include_router(tracker_router)\n')
TR_NAV = ('      <a data-view="tracker"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
          'stroke-width="2"><path d="M9 11l3 3 8-8"/><path d="M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9"/>'
          '</svg>Tracker</a>\n')
TR_SECTION = ('    <section class="view" id="tracker">\n'
              '      <iframe id="tr-frame" title="Programme tracker" style="width:100%;height:calc(100vh - 150px);'
              'border:0;border-radius:10px;background:transparent"></iframe>\n'
              '    </section>\n')
TR_FRAME_JS = ('  // Tracker: the page calls /api/tracker with the portal key (after #, never sent to the server)\n'
               '  (function(){const f=document.getElementById("tr-frame");'
               'if(f)f.src="/api/tracker/page#key="+encodeURIComponent(API_KEY||"");})();\n')
# 14 Dec (James: "set up a read only to jira as currently I don't think users can see the jira page when they click the
# button"): the emails link each item to the portal - #tracker/<item> opens it in the Tracker (readable by everyone in
# the portal, no Jira licence needed) and #tracker/listen opens the voice briefing.
TR_DEEP_JS = ('  // 14 Dec: #tracker/<item> opens that item in the Tracker; #tracker/listen opens the voice briefing\n'
              '  (function(){function deep(){const m=location.hash.match(/^#tracker\\/([A-Za-z0-9_.-]+)$/);if(!m)return;'
              'const f=document.getElementById("tr-frame"),a=document.querySelector(\'.nav a[data-view="tracker"]\');'
              'if(f)f.src="/api/tracker/page#key="+encodeURIComponent(API_KEY||"")+"&open="+encodeURIComponent(m[1]);'
              'if(a)a.click();}window.addEventListener("hashchange",deep);'
              'if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",deep);else setTimeout(deep,0);})();\n')
CI_MOUNT = ('# -- Commercial Invoices (several sales orders / pick notes on one; read-only) --\n'
            'from commercial_invoice_routes import router as commercial_invoice_router\n'
            'app.include_router(commercial_invoice_router)\n')
CI_NAV = ('      <a data-view="comminv"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
          'stroke-width="2"><rect x="1" y="6" width="15" height="11" rx="1"/><path d="M16 10h4l3 3v4h-7"/>'
          '<circle cx="6" cy="18.5" r="1.8"/><circle cx="18" cy="18.5" r="1.8"/></svg>Commercial Invoices</a>\n')
CI_SECTION = ('    <section class="view" id="comminv">\n'
              '      <iframe id="ci-frame" title="Commercial Invoices" style="width:100%;height:calc(100vh - 150px);'
              'border:0;border-radius:10px;background:transparent"></iframe>\n'
              '    </section>\n')
CI_FRAME_JS = ('  // Commercial Invoices: the page calls /api/commercial-invoice with the portal key (after #)\n'
               '  (function(){const f=document.getElementById("ci-frame");'
               'if(f)f.src="/api/commercial-invoice/page#key="+encodeURIComponent(API_KEY||"");})();\n')
RP_NAV = ('      <a data-view="reports"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
          'stroke-width="2"><path d="M4 4h16v16H4z"/><path d="M8 9h8M8 13h8M8 17h5"/></svg>Reports</a>\n')
RP_SECTION = ('    <section class="view" id="reports">\n'
              '      <iframe id="rp-frame" title="Reports - requirements and coverage" style="width:100%;height:calc(100vh - 150px);'
              'border:0;border-radius:10px;background:transparent"></iframe>\n'
              '    </section>\n')
RP_FRAME_JS = ('  // Reports: the Tracker page opened on its Reports view (portal key after #)\n'
               '  (function(){const f=document.getElementById("rp-frame");'
               'if(f)f.src="/api/tracker/page#view=reports&key="+encodeURIComponent(API_KEY||"");})();\n')
PT_NAV = ('      <a data-view="protoorders"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
          'stroke-width="2"><path d="M9 3h6"/><path d="M10 3v6l-5 9a2 2 0 0 0 1.7 3h10.6a2 2 0 0 0 1.7-3l-5-9V3"/>'
          '<path d="M7.5 15h9"/></svg>Prototype Orders</a>\n')
PT_SECTION = ('    <section class="view" id="protoorders">\n'
              '      <iframe id="pt-frame" title="Prototype Live Orders" style="width:100%;height:calc(100vh - 150px);'
              'border:0;border-radius:10px;background:transparent"></iframe>\n'
              '    </section>\n')
PT_FRAME_JS = ('  // Prototype Orders (2 Dec, LO-10): reads /api/live-orders/prototypes with the portal key (after #)\n'
               '  (function(){const f=document.getElementById("pt-frame");'
               'if(f)f.src="/api/live-orders/prototypes/page#key="+encodeURIComponent(API_KEY||"");})();\n')
XS_NAV = ('      <a data-view="x3search"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
          'stroke-width="2"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>'
          '<path d="M8 11h6M11 8v6"/></svg>SDI Sage X3 Search</a>\n')
XS_SECTION = ('    <section class="view" id="x3search">\n'
              '      <iframe id="xs-frame" title="SDI Sage X3 Search" style="width:100%;height:calc(100vh - 150px);'
              'border:0;border-radius:10px;background:transparent"></iframe>\n'
              '    </section>\n')
XS_FRAME_JS = ('  // SDI Sage X3 Search (2 Dec): reads /api/live-orders/search with the portal key (after #)\n'
               '  (function(){const f=document.getElementById("xs-frame");'
               'if(f)f.src="/api/live-orders/search/page#key="+encodeURIComponent(API_KEY||"");})();\n')
# 10 Dec (Selina, Customer Services - SCRUM-409 / 407 / 405): the Customer Services screen, under SDI Sage X3 Search.
# Served by live_orders_routes.py (/cs/page); its data is the Search module's "cs" list. No new mount.
CS_NAV = ('      <a data-view="csorders"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
          'stroke-width="2"><path d="M3 7h13l5 5v5h-3"/><path d="M3 7v10h2"/><circle cx="7.5" cy="17.5" r="2"/>'
          '<circle cx="16.5" cy="17.5" r="2"/><path d="M9.5 17.5h5"/></svg>Customer Services Sage X3</a>\n')
CS_SECTION = ('    <section class="view" id="csorders">\n'
              '      <iframe id="cs-frame" title="Customer Services Sage X3" style="width:100%;height:calc(100vh - 150px);'
              'border:0;border-radius:10px;background:transparent"></iframe>\n'
              '    </section>\n')
CS_FRAME_JS = ('  // Customer Services Sage X3 (10 Dec): reads /api/live-orders/search/data?what=cs with the portal key (after #)\n'
               '  (function(){const f=document.getElementById("cs-frame");'
               'if(f)f.src="/api/live-orders/cs/page#key="+encodeURIComponent(API_KEY||"");})();\n')
# 15 Dec (Dave Wright, SCRUM-423): FGSL Stock Lines Sage X3, under Customer Services. Served by live_orders_routes.py
# (/fgsl/page, /fgsl/guide); its data is the Search module's "fgsl" list. No new mount.
FG_NAV = ('      <a data-view="fgsl"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
          'stroke-width="2"><path d="M3 9l9-5 9 5v8l-9 5-9-5z"/><path d="M3 9l9 5 9-5"/><path d="M12 14v8"/></svg>'
          'FGSL Stock Lines Sage X3</a>\n')
FG_SECTION = ('    <section class="view" id="fgsl">\n'
              '      <iframe id="fg-frame" title="FGSL Stock Lines Sage X3" style="width:100%;height:calc(100vh - 150px);'
              'border:0;border-radius:10px;background:transparent"></iframe>\n'
              '    </section>\n')
FG_FRAME_JS = ('  // FGSL Stock Lines Sage X3 (15 Dec): reads /api/live-orders/search/data?what=fgsl with the portal key (after #)\n'
               '  (function(){const f=document.getElementById("fg-frame");'
               'if(f)f.src="/api/live-orders/fgsl/page#key="+encodeURIComponent(API_KEY||"");})();\n')
# 14 Dec (James: "a new reconciliation screen and start with Purchase Invoice reconciliations"): Reconciliation Sage X3,
# under Purchase Invoice Match (just above the Tracker). Served by live_orders_routes.py (/recon/page, /recon/data).
RC_NAV = ('      <a data-view="recon"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
          'stroke-width="2"><path d="M12 3v18"/><path d="M7 21h10"/><path d="M4 7h16"/><path d="M7 7l-3 7a3 3 0 0 0 6 0z"/>'
          '<path d="M17 7l-3 7a3 3 0 0 0 6 0z"/></svg>Reconciliation Sage X3</a>\n')
RC_SECTION = ('    <section class="view" id="recon">\n'
              '      <iframe id="rc-frame" title="Reconciliation Sage X3" style="width:100%;height:calc(100vh - 150px);'
              'border:0;border-radius:10px;background:transparent"></iframe>\n'
              '    </section>\n')
RC_FRAME_JS = ('  // Reconciliation Sage X3 (14 Dec): reads /api/live-orders/recon/data with the portal key (after #)\n'
               '  (function(){const f=document.getElementById("rc-frame");'
               'if(f)f.src="/api/live-orders/recon/page#key="+encodeURIComponent(API_KEY||"");})();\n')
# 14 Dec (James: "able to view the tracker from phone if you click on the SDI Intelligence Tracker link from within
# outlook on your phone and it resolves permissions"): on the portal's outside address (App Proxy, SDI_PUBLIC_HOSTS)
# its guard lets only the app portal's own paths through - the Tracker came back "Not Found". /api/tracker joins that
# list (tracker_routes.py lets in a person signed in with Microsoft there, and sends anyone else to sign in first), and
# the Tracker is listed on the SDI Apps screen (services.json), so it's one tap from the app portal on a phone too.
PUBLIC_ALLOW_LINE = '    "/api/tracker",            # the Tracker (14 Dec): Microsoft sign-in there (tracker_routes.py)\n'
# 14 Dec (James: the email buttons on a phone outside the office): Purchase Invoice Match on the outside address too -
# Microsoft sign-in, and only the people named in PINV_OUTSIDE_USERS (live_orders_routes._check_pinv)
PUBLIC_ALLOW_PINV = '    "/api/live-orders/pinv",   # Purchase Invoice Match (14 Dec): sign-in + PINV_OUTSIDE_USERS\n'
TRACKER_SERVICE = {
    "id": "tracker", "name": "SDI Tracker", "status": "Live", "cls": "c-done", "category": "Live & in-flight",
    "app_category": "Apps", "surface": "both",
    "desc": "Every Sage X3 programme item, where it stands and who it's with - with a spoken briefing of the last two "
            "days.",
    "detail": "The programme tracker, kept in step with Jira: every item, its status, owner and latest note. "
              "<b>🔊 Listen</b> reads out what's new and what's changed in the last two working days. The 9am and 5pm "
              "Tracker email links straight here, and carries the briefing as a sound file.",
    "invoke": "Tap <b>Open</b>, or any link in the Tracker email. Sign in with your Microsoft account if asked.",
    "app_url": "/api/tracker/page",
}
RR_NAV = ('      <a data-view="regrevenue"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
          'stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a14 14 0 0 1 0 18"/>'
          '<path d="M12 3a14 14 0 0 0 0 18"/></svg>Regional Revenue Generation</a>\n')
RR_SECTION = ('    <section class="view" id="regrevenue">\n'
              '      <iframe id="rr-frame" title="Regional Revenue Generation" style="width:100%;height:calc(100vh - 150px);'
              'border:0;border-radius:10px;background:transparent"></iframe>\n'
              '    </section>\n')
RR_FRAME_JS = ('  // Regional Revenue Generation (4 Dec, board): reads /api/live-orders/revenue with the portal key (after #)\n'
               '  // and, for any figure, the Finance passcode typed on the page itself\n'
               '  (function(){const f=document.getElementById("rr-frame");'
               'if(f)f.src="/api/live-orders/revenue/page#key="+encodeURIComponent(API_KEY||"");})();\n')
# 4 Dec: every Sage X3 screen showed {"detail":"Not Found"} after a portal deploy replaced app.py without the Sage X3
# lines (the menu survived, the endpoints didn't). Each screen now checks its own page first (HEAD: 404 = not switched
# on; 405 / 200 = there) and, when it's missing, says so in words, with the fix.
X3_GUARD_JS = ('  // SDI_X3_GUARD (4 Dec): a Sage X3 screen whose endpoints are missing from app.py says so in words\n'
               '  setTimeout(function(){["lo-frame","pt-frame","xs-frame","est-frame","ci-frame","ds-frame","rr-frame",'
               '"tr-frame","rp-frame"].forEach(function(id){var f=document.getElementById(id);if(!f||!f.src)return;'
               'fetch(f.src.split("#")[0],{method:"HEAD",cache:"no-store"}).then(function(r){if(r.status!==404)return;'
               'f.srcdoc=\'<div style="font:15px/1.6 Segoe UI,Arial,sans-serif;margin:24px;padding:20px 22px;'
               'border-radius:12px;background:#fff7d6;color:#3a2f12;border:1px solid #e8c95a"><b>This Sage X3 screen is not '
               'switched on on the server.</b><br>The portal was updated without its Sage X3 lines, so the screen has '
               'nothing to talk to. Nothing is lost.<br><br><b>To fix (server window):</b> run '
               'add_live_orders_to_portal.py --apply, then Restart-Service SDIIntelligence -Force. '
               'Or tell James Gray.</div>\';}).catch(function(){});});},0);\n')
FRAME_JS = ('  // Live Orders: the dashboard reads /api/live-orders/latest with the portal key (after #, never sent to the server)\n'
            '  (function(){const f=document.getElementById("lo-frame");'
            'if(f)f.src="/api/live-orders/dashboard#key="+encodeURIComponent(API_KEY||"");})();\n')


# 2 Dec (James): the Sage X3 screens say so in the menu and the page title - "Live Orders Sage X3" ... "Tracker Sage X3".
# SDI Sage X3 Search already has it; "reports" is left alone - the portal has its own Status Reports view with
# that name. The page is turned back to the base names, changed as before, then renamed, so a
# second run finds nothing to do and never adds a label twice.
RENAME = {"liveorders": ("Live Orders", "Live Orders Sage X3"),
          "protoorders": ("Prototype Orders", "Prototype Orders Sage X3"),
          "estx3": ("Estimate → X3", "Estimate → Sage X3"),
          "comminv": ("Commercial Invoices", "Commercial Invoices Sage X3"),
          "dailysales": ("Daily Sales", "Daily Sales Sage X3"),
          "tracker": ("Tracker", "Tracker Sage X3"),
          "regrevenue": ("Regional Revenue Generation", "Regional Revenue Generation Sage X3")}   # 4 Dec, board


# 2 Dec (James: "pull across to the right to expand the column view"): the portal's .view is max-width:1180px, so on a
# wide screen these pages stopped short with empty space to the right. Their sections get max-width:none.
# 10 Dec (Adam Baldwin): a silver square with a yellow arrow hides the portal's left menu for more working room, and
# brings it back; remembered on this PC. Every screen gets it (the menu is the portal's, not one screen's).
SIDE_COLLAPSE = """<!-- SDI_SIDE_COLLAPSE (10 Dec, v2) -->
<style>
  #sideTog{position:fixed;top:18px;left:208px;z-index:60;width:30px;height:30px;padding:0;border:1px solid #8f8f8f;border-radius:4px;
    cursor:pointer;display:grid;place-items:center;background:linear-gradient(180deg,#e4e4e4,#b4b4b4);
    box-shadow:inset 0 1px 0 #fff,0 1px 3px rgba(0,0,0,.45)}
  #sideTog:hover{background:linear-gradient(180deg,#efefef,#c2c2c2)}
  #sideTog svg{width:20px;height:20px;transition:transform .15s}
  .app.side-off{grid-template-columns:1fr}
  .app.side-off>.side{display:none}
  body.sdi-tog-out .app>.main>.top{padding-left:56px}
  body.side-off #sideTog svg{transform:rotate(180deg)}
  @media(max-width:980px){#sideTog{display:none}}
</style>
<button id="sideTog" title="Hide the menu (more room for the screen)" aria-label="Hide the menu" aria-expanded="true">
  <svg viewBox="0 0 24 24"><path d="M4 12 13 4v5h7v6h-7v5z" fill="#f5d947" stroke="#6b5a00" stroke-width="1.2" stroke-linejoin="round"/></svg>
</button>
<script>
(function(){
  var app=document.querySelector('.app'),side=app&&app.querySelector('.side'),b=document.getElementById('sideTog');if(!app||!side||!b)return;
  function place(){var off=app.classList.contains('side-off'),w=off?0:side.getBoundingClientRect().width,out=off||w<150;
    b.style.left=(off?10:out?w+8:w-40)+'px';document.body.classList.toggle('sdi-tog-out',out)}
  function set(off){app.classList.toggle('side-off',off);document.body.classList.toggle('side-off',off);
    b.title=off?'Show the menu again':'Hide the menu (more room for the screen)';b.setAttribute('aria-label',b.title);
    b.setAttribute('aria-expanded',String(!off));try{localStorage.setItem('sdiSideOff',off?'1':'')}catch(e){}
    place();try{window.dispatchEvent(new Event('resize'))}catch(e){}}
  b.onclick=function(){set(!app.classList.contains('side-off'))};
  try{new MutationObserver(place).observe(app,{attributes:true,attributeFilter:['class']});
      new MutationObserver(place).observe(side,{attributes:true,attributeFilter:['class']})}catch(e){}
  window.addEventListener('resize',place);
  try{if(localStorage.getItem('sdiSideOff'))set(true);else place()}catch(e){place()}
})();
</script>
"""

WIDE = ["liveorders", "protoorders", "x3search", "csorders", "estx3", "comminv", "dailysales", "regrevenue", "tracker", "recon", "fgsl"]


def relabel(p, new=True):
    """The menu text and the title label of each Sage X3 screen: base -> new name (new=True) or back."""
    for view, (old, nw) in RENAME.items():
        a, b = (old, nw) if new else (nw, old)
        p = re.sub(r'(<a data-view="%s">.*?</svg>)%s(</a>)' % (view, re.escape(a)), lambda m: m.group(1) + b + m.group(2), p)
        p = p.replace(f"{view}:'{a}'", f"{view}:'{b}'")
    return p


def plan(target, runs, opts):
    app, page, env = target / "app.py", target / "sdi-intelligence-portal.html", target / ".env"
    for f in (app, page):
        if not f.exists():
            sys.exit(f"Not found: {f} - is --target the folder with app.py and the portal page?")
    changes = []                                    # (file, new text or None for a copy, source, description)
    for src, name in ((HERE / "live_orders_routes.py", "live_orders_routes.py"), (DASH, "live_orders_dashboard.html"),
                      (HERE / "estimating_routes.py", "estimating_routes.py"), (EST_PAGE, "est_x3_page.html"),
                      (HERE / "guide_ask.py", "guide_ask.py"),            # 25 Nov: "Ask the guide" on both pages
                      (HERE / "system_architecture.html", "system_architecture.html"),    # 29 Nov: 🏗 Architecture
                      (HERE / "daily_sales_routes.py", "daily_sales_routes.py"), (DS_PAGE, "daily_sales_page.html"),
                      (HERE / "tracker_routes.py", "tracker_routes.py"), (TR_PAGE, "tracker_page.html"),    # 30 Nov
                      (HERE / "tracker_export.py", "tracker_export.py"),  # 30 Nov: Excel + web page exports
                      (HERE / "commercial_invoice_routes.py", "commercial_invoice_routes.py"),
                      (CI_PAGE, "commercial_invoice_page.html")):
        dst = target / name
        if not dst.exists() or dst.read_bytes() != src.read_bytes():
            changes.append((dst, None, src, f"copy {name}" + (" (update)" if dst.exists() else "")))

    a = app.read_text(encoding="utf-8")
    if "live_orders_routes" not in a:
        anchor = "app.include_router(hr_router)\n"
        if anchor in a:
            a2 = a.replace(anchor, anchor + "\n" + MOUNT, 1)
        else:
            i = a.find('if __name__ == "__main__":')
            if i < 0:
                sys.exit("app.py: could not find where to add the two lines - add them by hand:\n" + MOUNT)
            a2 = a[:i] + MOUNT + "\n\n" + a[i:]
        changes.append((app, a2, None, "app.py: mount the Live Orders endpoints"))
        a = a2
    if "estimating_routes" not in a:
        anchor = "app.include_router(live_orders_router)\n"
        if anchor in a:
            a2 = a.replace(anchor, anchor + "\n" + EST_MOUNT, 1)
        else:
            i = a.find('if __name__ == "__main__":')
            if i < 0:
                sys.exit("app.py: could not find where to add the Estimate -> X3 lines - add them by hand:\n" + EST_MOUNT)
            a2 = a[:i] + EST_MOUNT + "\n\n" + a[i:]
        changes = [c for c in changes if c[0] != app]          # one write of app.py with both
        changes.append((app, a2, None, "app.py: mount the Live Orders and / or Estimate -> X3 endpoints"))
        a = a2
    if "daily_sales_routes" not in a:                       # Daily Sales (29 Nov), after Estimate -> X3
        anchor = "app.include_router(estimating_router)\n"
        if anchor in a:
            a2 = a.replace(anchor, anchor + "\n" + DS_MOUNT, 1)
        else:
            i = a.find('if __name__ == "__main__":')
            if i < 0:
                sys.exit("app.py: could not find where to add the Daily Sales lines - add them by hand:\n" + DS_MOUNT)
            a2 = a[:i] + DS_MOUNT + "\n\n" + a[i:]
        changes = [c for c in changes if c[0] != app]
        changes.append((app, a2, None, "app.py: mount the Live Orders / Estimate -> X3 / Daily Sales endpoints"))
        a = a2
    if "tracker_routes" not in a:                           # Programme tracker (30 Nov), after Daily Sales
        anchor = "app.include_router(daily_sales_router)\n"
        if anchor in a:
            a2 = a.replace(anchor, anchor + "\n" + TR_MOUNT, 1)
        else:
            i = a.find('if __name__ == "__main__":')
            if i < 0:
                sys.exit("app.py: could not find where to add the Tracker lines - add them by hand:\n" + TR_MOUNT)
            a2 = a[:i] + TR_MOUNT + "\n\n" + a[i:]
        changes = [c for c in changes if c[0] != app]
        changes.append((app, a2, None, "app.py: mount the Live Orders / Estimate -> X3 / Daily Sales / Tracker endpoints"))
        a = a2
    if "commercial_invoice_routes" not in a:                # Commercial Invoices (30 Nov), after the Tracker
        anchor = "app.include_router(tracker_router)\n"
        if anchor in a:
            a2 = a.replace(anchor, anchor + "\n" + CI_MOUNT, 1)
        else:
            i = a.find('if __name__ == "__main__":')
            if i < 0:
                sys.exit("app.py: could not find where to add the Commercial Invoices lines - add them by hand:\n" + CI_MOUNT)
            a2 = a[:i] + CI_MOUNT + "\n\n" + a[i:]
        changes = [c for c in changes if c[0] != app]
        changes.append((app, a2, None, "app.py: mount the portal endpoints (incl. Commercial Invoices)"))

    cur = next((c[1] for c in reversed(changes) if c[0] == app and c[1]), a)
    if "_PUBLIC_ALLOW" in cur and '"/api/tracker"' not in cur:   # 14 Dec: the Tracker on the outside address
        anchor = '    "/api/voicecrm",           # Nick\'s app\n'
        if anchor in cur:
            cur2 = cur.replace(anchor, anchor + PUBLIC_ALLOW_LINE, 1)
        else:
            cur2 = re.sub(r"(_PUBLIC_ALLOW = \(\n)", lambda m: m.group(1) + PUBLIC_ALLOW_LINE, cur, count=1)
        if cur2 != cur:
            changes = [c for c in changes if c[0] != app]
            changes.append((app, cur2, None, "app.py: endpoints mounted; the Tracker allowed on the outside address"))
    cur = next((c[1] for c in reversed(changes) if c[0] == app and c[1]), a)
    if "_PUBLIC_ALLOW" in cur and '"/api/live-orders/pinv"' not in cur:   # 14 Dec: the invoice screen outside
        if PUBLIC_ALLOW_LINE in cur:
            cur2 = cur.replace(PUBLIC_ALLOW_LINE, PUBLIC_ALLOW_LINE + PUBLIC_ALLOW_PINV, 1)
        else:
            cur2 = re.sub(r"(_PUBLIC_ALLOW = \(\n)", lambda m: m.group(1) + PUBLIC_ALLOW_PINV, cur, count=1)
        if cur2 != cur:
            changes = [c for c in changes if c[0] != app]
            changes.append((app, cur2, None, "app.py: Purchase Invoice Match allowed on the outside address"))
    svc = target / "services.json"
    if svc.exists():
        st = svc.read_text(encoding="utf-8")
        if '"id": "tracker"' not in st:
            body = json.dumps(TRACKER_SERVICE, indent=2, ensure_ascii=False).replace("\n", "\n    ")
            i = st.rstrip().rfind("]")
            j = st.rfind("}", 0, i)
            st2 = st[:j + 1] + ",\n    " + body + st[j + 1:]
            json.loads(st2)                                  # stays valid JSON, or nothing is written
            changes.append((svc, st2, None, "services.json: the Tracker on the SDI Apps screen"))

    p = page.read_text(encoding="utf-8")
    p2 = relabel(p, new=False)                               # base names, so the steps below work as written
    if 'data-view="liveorders"' not in p2:
        anchor = '<div class="grp">AI Services</div>'
        if anchor not in p2:
            sys.exit("portal page: could not find the menu - not changed")
        p2 = p2.replace(anchor, NAV.strip() + "\n      " + anchor, 1)
    if 'id="liveorders"' not in p2:
        anchor = '    <section class="view" id="aisvc">'
        if anchor not in p2:
            sys.exit("portal page: could not find where pages start - not changed")
        p2 = p2.replace(anchor, SECTION + anchor, 1)
    if "liveorders:'Live Orders'" not in p2:
        p2 = p2.replace("const labels={dashboard:'Dashboard',", "const labels={dashboard:'Dashboard',liveorders:'Live Orders',", 1)
    if 'id("lo-frame")' not in p2 and "getElementById(\"lo-frame\")" not in p2:
        anchor = "  function _hdr(){"
        if anchor not in p2:
            sys.exit("portal page: could not find the API key script - not changed")
        p2 = p2.replace(anchor, FRAME_JS + anchor, 1)
    if 'data-view="estx3"' not in p2:                       # Estimate -> X3, just under Live Orders
        p2 = p2.replace('<div class="grp">AI Services</div>', EST_NAV.strip() + "\n      " + '<div class="grp">AI Services</div>', 1)
    if 'id="estx3"' not in p2:
        p2 = p2.replace('    <section class="view" id="aisvc">', EST_SECTION + '    <section class="view" id="aisvc">', 1)
    if "estx3:" not in p2:
        p2 = p2.replace("liveorders:'Live Orders',", "liveorders:'Live Orders',estx3:'Estimate → X3',", 1)
    if 'getElementById("est-frame")' not in p2:
        p2 = p2.replace("  function _hdr(){", EST_FRAME_JS + "  function _hdr(){", 1)
    if 'data-view="dailysales"' not in p2:                  # Daily Sales, just under Estimate -> X3 (29 Nov)
        p2 = p2.replace('<div class="grp">AI Services</div>', DS_NAV.strip() + "\n      " + '<div class="grp">AI Services</div>', 1)
    if 'id="dailysales"' not in p2:
        p2 = p2.replace('    <section class="view" id="aisvc">', DS_SECTION + '    <section class="view" id="aisvc">', 1)
    if "dailysales:" not in p2:
        p2 = p2.replace("liveorders:'Live Orders',", "liveorders:'Live Orders',dailysales:'Daily Sales',", 1)
    if 'getElementById("ds-frame")' not in p2:
        p2 = p2.replace("  function _hdr(){", DS_FRAME_JS + "  function _hdr(){", 1)
    if 'data-view="tracker"' not in p2:                     # Tracker, just under Daily Sales (30 Nov)
        p2 = p2.replace('<div class="grp">AI Services</div>', TR_NAV.strip() + "\n      " + '<div class="grp">AI Services</div>', 1)
    if 'id="tracker"' not in p2:
        p2 = p2.replace('    <section class="view" id="aisvc">', TR_SECTION + '    <section class="view" id="aisvc">', 1)
    if "tracker:'Tracker'" not in p2:
        p2 = p2.replace("liveorders:'Live Orders',", "liveorders:'Live Orders',tracker:'Tracker',", 1)
    if 'getElementById("tr-frame")' not in p2:
        p2 = p2.replace("  function _hdr(){", TR_FRAME_JS + "  function _hdr(){", 1)
    if "#tracker/<item> opens" not in p2:                 # 14 Dec: item and briefing links from the emails
        p2 = p2.replace("  function _hdr(){", TR_DEEP_JS + "  function _hdr(){", 1)
    if 'data-view="reports"' not in p2:                     # Reports (30 Nov): the Tracker's Reports view, before Tracker
        anchor = '<a data-view="tracker">'
        if anchor in p2:
            p2 = p2.replace(anchor, RP_NAV.strip() + "\n      " + anchor, 1)
        else:
            p2 = p2.replace('<div class="grp">AI Services</div>', RP_NAV.strip() + "\n      " + '<div class="grp">AI Services</div>', 1)
    if 'id="reports"' not in p2:
        p2 = p2.replace('    <section class="view" id="aisvc">', RP_SECTION + '    <section class="view" id="aisvc">', 1)
    if "reports:'Reports'" not in p2:
        p2 = p2.replace("liveorders:'Live Orders',", "liveorders:'Live Orders',reports:'Reports',", 1)
    if 'getElementById("rp-frame")' not in p2:
        p2 = p2.replace("  function _hdr(){", RP_FRAME_JS + "  function _hdr(){", 1)
    if 'data-view="comminv"' not in p2:                     # Commercial Invoices, under Estimate -> X3 (30 Nov)
        anchor = '<a data-view="dailysales">'
        if anchor in p2:
            p2 = p2.replace(anchor, CI_NAV.strip() + "\n      " + anchor, 1)
        else:
            p2 = p2.replace('<div class="grp">AI Services</div>', CI_NAV.strip() + "\n      " + '<div class="grp">AI Services</div>', 1)
    if 'id="comminv"' not in p2:
        p2 = p2.replace('    <section class="view" id="aisvc">', CI_SECTION + '    <section class="view" id="aisvc">', 1)
    if "comminv:'Commercial Invoices'" not in p2:
        p2 = p2.replace("liveorders:'Live Orders',", "liveorders:'Live Orders',comminv:'Commercial Invoices',", 1)
    if 'getElementById("ci-frame")' not in p2:
        p2 = p2.replace("  function _hdr(){", CI_FRAME_JS + "  function _hdr(){", 1)
    if 'data-view="protoorders"' not in p2:                 # Prototype Orders, just under Live Orders (2 Dec)
        anchor = '<a data-view="estx3">'
        if anchor in p2:
            p2 = p2.replace(anchor, PT_NAV.strip() + "\n      " + anchor, 1)
        else:
            p2 = p2.replace('<div class="grp">AI Services</div>', PT_NAV.strip() + "\n      " + '<div class="grp">AI Services</div>', 1)
    if 'id="protoorders"' not in p2:
        p2 = p2.replace('    <section class="view" id="aisvc">', PT_SECTION + '    <section class="view" id="aisvc">', 1)
    if "protoorders:'Prototype Orders'" not in p2:
        p2 = p2.replace("liveorders:'Live Orders',", "liveorders:'Live Orders',protoorders:'Prototype Orders',", 1)
    if 'getElementById("pt-frame")' not in p2:
        p2 = p2.replace("  function _hdr(){", PT_FRAME_JS + "  function _hdr(){", 1)
    if 'data-view="x3search"' not in p2:                    # SDI Sage X3 Search, under Prototype Orders (2 Dec)
        anchor = '<a data-view="estx3">'
        if anchor in p2:
            p2 = p2.replace(anchor, XS_NAV.strip() + "\n      " + anchor, 1)
        else:
            p2 = p2.replace('<div class="grp">AI Services</div>', XS_NAV.strip() + "\n      " + '<div class="grp">AI Services</div>', 1)
    if 'id="x3search"' not in p2:
        p2 = p2.replace('    <section class="view" id="aisvc">', XS_SECTION + '    <section class="view" id="aisvc">', 1)
    if "x3search:'SDI Sage X3 Search'" not in p2:
        p2 = p2.replace("liveorders:'Live Orders',", "liveorders:'Live Orders',x3search:'SDI Sage X3 Search',", 1)
    if 'getElementById("xs-frame")' not in p2:
        p2 = p2.replace("  function _hdr(){", XS_FRAME_JS + "  function _hdr(){", 1)
    if 'data-view="csorders"' not in p2:                    # Customer Services Sage X3, under the Search (10 Dec)
        anchor = '<a data-view="estx3">'
        if anchor in p2:
            p2 = p2.replace(anchor, CS_NAV.strip() + "\n      " + anchor, 1)
        else:
            p2 = p2.replace('<div class="grp">AI Services</div>', CS_NAV.strip() + "\n      " + '<div class="grp">AI Services</div>', 1)
    if 'id="csorders"' not in p2:
        p2 = p2.replace('    <section class="view" id="aisvc">', CS_SECTION + '    <section class="view" id="aisvc">', 1)
    if "csorders:'Customer Services Sage X3'" not in p2:
        p2 = p2.replace("liveorders:'Live Orders',", "liveorders:'Live Orders',csorders:'Customer Services Sage X3',", 1)
    if 'getElementById("cs-frame")' not in p2:
        p2 = p2.replace("  function _hdr(){", CS_FRAME_JS + "  function _hdr(){", 1)
    if 'data-view="fgsl"' not in p2:                        # FGSL Stock Lines Sage X3, under Customer Services (15 Dec)
        anchor = '<a data-view="estx3">'
        if anchor in p2:
            p2 = p2.replace(anchor, FG_NAV.strip() + "\n      " + anchor, 1)
        else:
            p2 = p2.replace('<div class="grp">AI Services</div>', FG_NAV.strip() + "\n      " + '<div class="grp">AI Services</div>', 1)
    if 'id="fgsl"' not in p2:
        p2 = p2.replace('    <section class="view" id="aisvc">', FG_SECTION + '    <section class="view" id="aisvc">', 1)
    if "fgsl:'FGSL Stock Lines Sage X3'" not in p2:
        p2 = p2.replace("liveorders:'Live Orders',", "liveorders:'Live Orders',fgsl:'FGSL Stock Lines Sage X3',", 1)
    if 'getElementById("fg-frame")' not in p2:
        p2 = p2.replace("  function _hdr(){", FG_FRAME_JS + "  function _hdr(){", 1)
    if 'data-view="regrevenue"' not in p2:                  # Regional Revenue Generation, under Daily Sales (4 Dec)
        anchor = '<a data-view="tracker">'
        if anchor in p2:
            p2 = p2.replace(anchor, RR_NAV.strip() + "\n      " + anchor, 1)
        else:
            p2 = p2.replace('<div class="grp">AI Services</div>', RR_NAV.strip() + "\n      " + '<div class="grp">AI Services</div>', 1)
    if 'id="regrevenue"' not in p2:
        p2 = p2.replace('    <section class="view" id="aisvc">', RR_SECTION + '    <section class="view" id="aisvc">', 1)
    if "regrevenue:'Regional Revenue Generation'" not in p2:
        p2 = p2.replace("liveorders:'Live Orders',", "liveorders:'Live Orders',regrevenue:'Regional Revenue Generation',", 1)
    if 'getElementById("rr-frame")' not in p2:
        p2 = p2.replace("  function _hdr(){", RR_FRAME_JS + "  function _hdr(){", 1)
    if 'data-view="recon"' not in p2:                       # Reconciliation Sage X3, just above the Tracker (14 Dec)
        anchor = '<a data-view="tracker">'
        if anchor in p2:
            p2 = p2.replace(anchor, RC_NAV.strip() + "\n      " + anchor, 1)
        else:
            p2 = p2.replace('<div class="grp">AI Services</div>', RC_NAV.strip() + "\n      " + '<div class="grp">AI Services</div>', 1)
    if 'id="recon"' not in p2:
        p2 = p2.replace('    <section class="view" id="aisvc">', RC_SECTION + '    <section class="view" id="aisvc">', 1)
    if "recon:'Reconciliation Sage X3'" not in p2:
        p2 = p2.replace("liveorders:'Live Orders',", "liveorders:'Live Orders',recon:'Reconciliation Sage X3',", 1)
    if 'getElementById("rc-frame")' not in p2:
        p2 = p2.replace("  function _hdr(){", RC_FRAME_JS + "  function _hdr(){", 1)
    if "SDI_X3_GUARD" not in p2:                             # 4 Dec: say so when the endpoints are missing
        p2 = p2.replace("  function _hdr(){", X3_GUARD_JS + "  function _hdr(){", 1)
    for v in WIDE:                                           # 2 Dec: use the whole width, not the portal's 1,180px
        tag = f'<section class="view" id="{v}">'
        if tag in p2:
            p2 = p2.replace(tag, f'<section class="view" id="{v}" style="max-width:none">', 1)
    # 10 Dec (Adam): hide / show the left menu. The block goes before the LAST </body>: the page's own script holds
    # '</body>' in a string (the Sage X3 screen guard's srcdoc), and the first 15:03 apply put it there, which broke the
    # page's script (menu links stopped working). Any earlier copy, wherever it landed, is taken out first.
    p2 = re.sub(r"<!-- SDI_SIDE_COLLAPSE .*?\}\)\(\);\n</script>\n", "", p2, flags=re.S)
    if "</body>" in p2:
        i = p2.rfind("</body>")
        p2 = p2[:i] + SIDE_COLLAPSE + p2[i:]
    p2 = relabel(p2, new=True)                               # 2 Dec: "... Sage X3" names
    if p2 != p:
        changes.append((page, p2, None, "portal page: Live Orders / Prototype Orders / SDI Sage X3 Search / Estimate -> X3 / Commercial Invoices / Daily Sales / Regional Revenue Generation / Reconciliation / FGSL Stock Lines / Reports / Tracker menu items, pages and labels; the hide-the-menu button"))

    e = env.read_text(encoding="utf-8") if env.exists() else ""
    want = {"LIVE_ORDERS_RUNS": runs, "LIVE_ORDERS_SHARE": opts.share, "LIVE_ORDERS_SHARE_USER": opts.share_user,
            "LIVE_ORDERS_HOME": str(REPO / "sagex3" / "production" / "live_orders"), "LIVE_ORDERS_ROUTES": opts.routes_file,
            "X3_API_CONFIG": opts.x3_config, "X3_EXPORT_DIR": opts.exports,
            "LIVE_ORDERS_PYTHON": sys.executable,          # the python you run this with (it has openpyxl)
            "EST_RUNS": opts.est_runs, "EST_HOME": str(REPO / "sagex3" / "estimating"), "EST_PYTHON": sys.executable,
            "EST_SHARE": opts.est_share, "EST_SHARE_USER": opts.est_share_user,
            "X3_LOAD_CONFIG": opts.x3_load_config,       # Estimate -> X3's load into X3 (test company; 20 Nov night)
            "DS_HOME": str(REPO / "sagex3" / "reports" / "daily_sales"), "DS_RUNS": opts.ds_runs,   # Daily Sales (29 Nov)
            "DS_PYTHON": sys.executable, "DAILY_SALES_CONFIG": opts.ds_config,
            "TRACKER_ITEMS": str(REPO / "sagex3" / "tracker" / "tracker_items.json"),   # Tracker (30 Nov)
            "TRACKER_RUNS": str(Path.home() / "SDI_X3_runs" / "tracker"),
            "CI_HOME": str(REPO / "sagex3" / "reports" / "commercial_invoice"),     # Commercial Invoices (30 Nov)
            "CI_RUNS": str(Path.home() / "SDI_X3_runs" / "commercial_invoice"),
            "CI_SETTINGS": r"C:\ProgramData\SDI\commercial_invoice.json",
            # 1 Dec: invoices also saved to K:\Logistics\Commercial Invoices (network path: services don't see K:)
            "CI_SHARE": r"\\sdi-dc01\shareddata$\Shared\Logistics\Commercial Invoices",
            "CI_SHARE_USER": r"K:\Logistics\Commercial Invoices",
            # 10 Dec: the Customer Services Excel feed's own read-only token (made once; never the portal passcode)
            "CS_FEED_TOKEN": __import__("secrets").token_urlsafe(24)}
    bad = [m for m in re.finditer(r"(?m)^LIVE_ORDERS_ROUTES=(.*)$", e)   # a route file that isn't there (e.g. a
           if not Path(m.group(1).strip().strip('"')).is_file()]            # placeholder pasted): comment it out
    if bad:
        e2 = e
        for m in bad:
            e2 = e2.replace(m.group(0), "# " + m.group(0) + "   (file not found - X3 routings used)", 1)
        changes.append((env, e2, None, f".env: LIVE_ORDERS_ROUTES points to a file that isn't there - commented out, "
                                       f"Live Orders uses the routings in Sage X3"))
        e = e2
    add = [f"{k}={v}" for k, v in want.items() if v and not re.search(rf"(?m)^{k}=", e)]
    if add:
        block = "\n# -- Live Orders (add_live_orders_to_portal.py) --\n" + "\n".join(add) + "\n"
        changes = [c for c in changes if c[0] != env]       # one write of .env with both changes
        changes.append((env, e + ("" if e.endswith("\n") or not e else "\n") + block, None,
                        ".env: " + "; ".join(re.sub(r"^(CS_FEED_TOKEN=).*$", r"\1(new random token)", x) for x in add)))
    return changes


def runs_with(env, key):
    """The Python the portal runs a screen with: .env's, else the one running this (which .env is then given). 23 Dec: the
    warning looked at the Python running this script, so it cried wolf when that was the portal's .venv."""
    m = re.search(rf"(?m)^{key}=(.*)$", env.read_text(encoding="utf-8")) if env.exists() else None
    return (m.group(1).strip().strip('"') if m else "") or sys.executable


def has_module(python, mod):
    import subprocess
    try:
        return subprocess.run([python, "-s", "-c", f"import {mod}"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _clipboard(clear=False):
    """Windows clipboard via PowerShell - the secret is never typed on a command line or shown."""
    import subprocess
    if clear:
        subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ' '"], capture_output=True)
        return ""
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True, text=True)
    return (r.stdout or "").strip()


WORDS = ("amber apple arrow bakery banner beacon birch bridge cabin candle canyon castle cedar cherry cliff clover comet "
         "copper coral cotton crane crystal daisy delta desert dolphin eagle ember falcon feather fern forest fossil "
         "garden glacier granite harbour hazel heron island ivory jasmine jungle kettle lagoon lantern lemon lily "
         "linen maple marble meadow mint mirror moss nectar oak ocean olive orchard otter palm parrot pebble pepper "
         "pine planet plum quartz rabbit raven reef ribbon river robin saffron sage salmon shell silver spruce "
         "stone summit swan thistle timber topaz tulip valley velvet violet walnut willow winter").split()


def _new_passcode():
    """29 Nov: typing a hidden passcode hung in James's PowerShell (twice), so the passcode is made up here and shown
    once: three words and two digits - easy to read out to Finance, 100^3 x 100 possibilities, and the page locks for
    a minute after five wrong tries."""
    import secrets
    return "-".join(secrets.SystemRandom().sample(WORDS, 3)) + f"-{secrets.randbelow(90) + 10}"


PASSCODES = {   # what -> (.env key, screen name, who it's for)
    "passcode": ("DAILY_SALES_PASS_HASH", "Finance passcode for the Daily Sales page", "Finance"),
    # 6 Dec (James: "it can't be the same password as the sales screen"): Regional Revenue has its own
    "revenue": ("REVENUE_PASS_HASH", "Regional Revenue passcode", "the people who should see it"),
}


def set_secret(env, what):
    """--finance-passcode / --revenue-passcode: makes up a new passcode, shows it once, and writes a salted PBKDF2
    hash of it into DAILY_SALES_PASS_HASH / REVENUE_PASS_HASH (never the passcode). Running it again replaces that
    passcode only (29 Nov: the clipboard was confusing, and a hidden typed prompt hung in James's PowerShell, so
    nothing is typed).
    --sql-connection: the clipboard into SDI_SQL_CONN (read-only intent added if missing). .env backed up first."""
    import hashlib
    import os
    if what in PASSCODES:
        value = _new_passcode()
    else:
        value = _clipboard()
    if what in PASSCODES:
        key, name, who = PASSCODES[what]
        salt, rounds = os.urandom(16), 200000
        digest = hashlib.pbkdf2_hmac("sha256", value.encode("utf-8"), salt, rounds).hex()
        line = f"{key}=pbkdf2${rounds}${salt.hex()}${digest}"
        said = f"the {name.split(' for ')[0]} (as a hash - the passcode itself is not kept)"
    else:
        if "driver=" not in value.lower() or "\n" in value:
            sys.exit("Copy the SQL Server connection string first (one line, starting DRIVER=...), then run this "
                     "again. Nothing was changed.")
        if "applicationintent=readonly" not in value.replace(" ", "").lower():
            value = value.rstrip(";") + ";ApplicationIntent=ReadOnly"
        line, key, said = f"SDI_SQL_CONN={value}", "SDI_SQL_CONN", "the read-only SQL Server connection"
    e = env.read_text(encoding="utf-8") if env.exists() else ""
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    if env.exists():
        shutil.copy2(env, env.with_name(env.name + f".bak-{stamp}"))
    if re.search(rf"(?m)^{key}=.*$", e):
        e = re.sub(rf"(?m)^{key}=.*$", lambda m: line, e, count=1)
    else:
        e = e + ("" if e.endswith("\n") or not e else "\n") + f"# -- Sage X3 screens (add_live_orders_to_portal.py) --\n{line}\n"
    env.write_text(e, encoding="utf-8")
    if what not in PASSCODES:
        _clipboard(clear=True)
    else:
        print(f"\n  The {name} is:\n\n      " + value + "\n\n"
              "  Write it down now - it is not kept anywhere and won't be shown again (run this again for a new one).\n"
              f"  Give it to {who} in person or by phone - never by email, Teams or chat.\n")
    print(f"Stored {said} in {env} (backup .env.bak-{stamp})" + ("" if what in PASSCODES else "; the clipboard is cleared")
          + ". Restart the SDIIntelligence service so the portal reads it.")


HEAL_LOG = Path(os.getenv("X3_HEAL_LOG", r"C:\ProgramData\SDI\x3_screens_heal.log"))


def heal(target, a):
    """4 Dec: the Sage X3 screens showed {"detail":"Not Found"} three times - a portal deploy (main-2026's app.py, which
    has no Sage X3 lines) replaced the server's app.py. Run every few minutes by the "SDI X3 screens guard" scheduled
    task (install_x3_screens_guard.ps1): if anything of ours is missing it is put back, as --apply would (with
    backups), the .env is never touched, and the portal is restarted only when app.py or a .py file changed."""
    try:
        changes = [c for c in plan(target, a.runs, a) if c[0].name != ".env"]
    except SystemExit as e:                       # plan() stops with a message when it can't find its anchors
        changes, err = [], str(e)
    else:
        err = ""
    if not changes and not err:
        return
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    restart = False
    for f, text, src, desc in changes:
        if f.exists():
            shutil.copy2(f, f.with_name(f.name + f".bak-heal-{stamp}"))
            # 6 Dec: keep only the newest 5 heal backups of each file, so a repair that keeps recurring can't fill the disk
            for old in sorted(f.parent.glob(f.name + ".bak-heal-*"))[:-5]:
                try:
                    old.unlink()
                except OSError:
                    pass
        if src:
            shutil.copy2(src, f)
        else:
            f.write_text(text, encoding="utf-8")
        restart = restart or f.suffix == ".py"
    msg = "; ".join(d for _, _, _, d in changes) or err
    # 6 Dec: at most one restart in 30 minutes. If something keeps undoing the repair (another deploy or guard), the
    # portal must not be restarted every 5 minutes - say so in the log and leave the restart to a person.
    last = None
    try:
        for line in HEAL_LOG.read_text(encoding="utf-8").splitlines():
            if "| restarted SDIIntelligence" in line:
                last = dt.datetime.fromisoformat(line[:19])
    except (OSError, ValueError):
        pass
    if restart and last and dt.datetime.now() - last < dt.timedelta(minutes=30):
        restart = False
        msg += (f" | NOT restarted: the guard already restarted the portal at {last:%H:%M} - something keeps undoing "
                "the repair (another deploy?). Restart by hand once it's sorted")
    if restart:
        import subprocess
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command", "Restart-Service SDIIntelligence -Force"],
                               capture_output=True, text=True, timeout=120)
            msg += " | restarted SDIIntelligence" + ("" if r.returncode == 0 else f" - FAILED: {(r.stderr or '').strip()[:200]}")
        except (OSError, subprocess.SubprocessError) as e:
            msg += f" | could not restart SDIIntelligence: {e}"
    try:
        HEAL_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(HEAL_LOG, "a", encoding="utf-8") as lg:
            lg.write(f"{dt.datetime.now().isoformat(timespec='seconds')}  {msg}\n")
    except OSError:
        pass
    print(msg)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--target", default=r"C:\ClaudeVision\sdi-intelligence-backend")
    ap.add_argument("--runs", default=str(Path.home() / "SDI_X3_runs"))
    ap.add_argument("--share", default=r"\\sdi-dc01\shareddata$\Shared\Operations\Reporting\LiveOrders",
                    help="Production's workbook folder, as a network path (the service can't see K:)")
    ap.add_argument("--share-user", default=r"K:\Operations\Reporting\LiveOrders", help="the same folder as people see it")
    ap.add_argument("--routes-file", default="", help="optional: a route load file; default is X3 routings")
    ap.add_argument("--x3-config", default=str(Path.home() / ".sdi" / "x3_api.json"),
                    help="the read-only X3 API settings (the service runs as another account, so give the full path)")
    ap.add_argument("--exports", default=str(Path.home() / "SDI_X3_exports"))
    ap.add_argument("--est-runs", default=str(Path.home() / "SDI_X3_runs" / "estimating"),
                    help="where Estimate -> X3 keeps its runs")
    ap.add_argument("--est-share", default=r"\\sdi-dc01\shareddata$\Shared\Operations\Reporting\SageEstimates",
                    help="where READY estimates are saved for loading, as a network path")
    ap.add_argument("--est-share-user", default=r"K:\Operations\Reporting\SageEstimates", help="the same folder as people see it")
    ap.add_argument("--x3-load-config", default=str(Path.home() / ".sdi" / "x3_load.json"),
                    help="the X3 WRITE settings for 'Load into Sage X3' (test company only; x3_load.py setup)")
    ap.add_argument("--ds-runs", default=str(Path.home() / "SDI_X3_runs" / "daily_sales"),
                    help="where Daily Sales keeps its reports and the spreadsheets dropped in (finance only)")
    ap.add_argument("--ds-config", default=r"C:\ProgramData\SDI\daily_sales.json",
                    help="Daily Sales' private settings: report lines, forecast, rebates, budget (finance only)")
    ap.add_argument("--finance-passcode", action="store_true",
                    help="Daily Sales: make up a new Finance passcode, show it once, store only its hash in .env "
                         "(again = a new passcode)")
    ap.add_argument("--revenue-passcode", action="store_true",
                    help="Regional Revenue: make up its own passcode (not the Daily Sales one), show it once, store only "
                         "its hash in .env as REVENUE_PASS_HASH (again = a new passcode; Daily Sales' is untouched)")
    ap.add_argument("--sql-connection", action="store_true",
                    help="Daily Sales: store the read-only SQL Server connection string (SDI_SQL_CONN) - copy it "
                         "first; read from the clipboard")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--heal", action="store_true",
                    help="for the scheduled guard (4 Dec): put back only what's missing (app.py mounts, menu, pages - "
                         "never .env), restart the portal only if app.py or a .py changed, log it; silent otherwise")
    a = ap.parse_args()
    target = Path(a.target)
    if a.finance_passcode or a.revenue_passcode or a.sql_connection:
        return set_secret(target / ".env", "passcode" if a.finance_passcode else "revenue" if a.revenue_passcode else "sql")
    if a.heal:
        return heal(target, a)
    for key, mod, why in (("LIVE_ORDERS_PYTHON", "openpyxl", "Live Orders will fail"),
                          ("EST_PYTHON", "openpyxl", "Estimate -> X3 will fail"),
                          ("EST_PYTHON", "xlrd", "Estimate -> X3 can't read old .xls estimates (.xlsx still works)")):
        py = runs_with(target / ".env", key)
        if not has_module(py, mod):
            print(f"WARNING: {py} has no {mod} - {why} until you run:\n"
                  f'    "{py}" -s -m pip install {mod}\n  (in PowerShell as administrator; -s skips your own '
                  f'user folder, so it installs where the service can see it)')
    changes = plan(target, a.runs, a)
    if not changes:
        print("Nothing to do - Live Orders, Prototype Orders, SDI Sage X3 Search, Estimate -> X3, Commercial Invoices, Daily Sales, Regional Revenue Generation, Reports and the Tracker are already in the portal.")
        return
    print(("APPLYING" if a.apply else "PREVIEW (nothing changed - add --apply to make these changes)") + f" in {target}:")
    for f, _, _, desc in changes:
        print("  -", desc)
    if not a.apply:
        return
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    for f, text, src, desc in changes:
        if f.exists():
            shutil.copy2(f, f.with_name(f.name + f".bak-{stamp}"))
        if src:
            shutil.copy2(src, f)
        else:
            f.write_text(text, encoding="utf-8")
    print(f"Done. Backups: *.bak-{stamp}. Now restart the SDIIntelligence service so app.py is re-read.")


if __name__ == "__main__":
    main()
