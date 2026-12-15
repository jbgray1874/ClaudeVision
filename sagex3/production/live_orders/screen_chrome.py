"""screen_chrome.py - every Sage X3 screen gets Full screen and a Light / Dark switch, and follows the portal's choice.

James, 11 Dec 2026: "make them all be able to have a full screen and also still switch between black and white
background. I see that the live orders only allows a full screen and then it switches to white and doesn't allow to
change colour again."

Why it happened: the portal remembers Light / Dark in the browser (localStorage 'sdi.view.theme', dark unless chosen),
but the screens never read it - they followed the PC's own colour setting. Live Orders' Full screen opens the page
in its own tab, outside the portal, where there was no switch at all.

What this adds to each page (between marker comments, so running it again replaces, never duplicates):
  * in <head>: the page takes the portal's choice before it draws (no white flash);
  * before </body>: two buttons at the TOP RIGHT of every screen, always shown (11 Dec, James: "the full screen still
    isn't available or the colour switch on those sage x3 screens" - at the bottom right they sat below the window
    inside the portal, and the switch was hidden there):
      - Light / Dark: inside the portal it presses the portal's own Light / Dark button, so the portal and every open
        screen change together (the browser's storage event); on its own it switches the screen;
      - Full screen: inside the portal it opens the screen in its own tab, filling the window; on its own it switches
        the browser to full screen (Esc to leave). Live Orders keeps its own Full screen button as well.
  The choice is the same one the portal uses, so it holds everywhere: portal, full screen, every screen, next visit.

    python screen_chrome.py            # apply to every screen page (prints what changed)
    python screen_chrome.py --check    # exit 1 if any page is missing or out of date
"""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PAGES = [
    "sagex3/production/live_orders/live_orders_dashboard.html",
    "sagex3/production/live_orders/prototype_orders_page.html",
    "sagex3/production/live_orders/x3_search_page.html",
    "sagex3/production/live_orders/cs_page.html",
    "sagex3/production/live_orders/regional_revenue_page.html",
    "sagex3/production/live_orders/x3_invoice_match_page.html",
    "sagex3/production/live_orders/recon_page.html",
    "sagex3/production/live_orders/fgsl_page.html",
    "sagex3/estimating/est_x3_page.html",
    "sagex3/reports/daily_sales/daily_sales_page.html",
    "sagex3/reports/commercial_invoice/commercial_invoice_page.html",
    "sagex3/tracker/tracker_page.html",
]

HEAD = """<!-- SDI_SCREEN_THEME (11 Dec; screen_chrome.py) -->
<script>(function(){var t='dark';try{var q=new URLSearchParams(location.search).get('theme'),s=localStorage.getItem('sdi.view.theme');
t=(q==='light'||q==='dark')?q:(s==='light'||s==='dark')?s:'dark'}catch(e){}document.documentElement.setAttribute('data-theme',t)})();</script>
<!-- /SDI_SCREEN_THEME -->"""

BODY = """<!-- SDI_SCREEN_CHROME (11 Dec; screen_chrome.py) -->
<style>
#sdiChrome{position:fixed;right:12px;top:8px;z-index:2147483000;display:flex;gap:6px;
  font:600 12px/1 "Segoe UI",system-ui,Arial,sans-serif}
#sdiChrome button{padding:6px 11px;border-radius:7px;border:1px solid rgba(128,128,128,.6);background:#262726;color:#f1f1ee;
  cursor:pointer;box-shadow:0 1px 4px rgba(0,0,0,.35);font:inherit}
:root[data-theme="light"] #sdiChrome button{background:#fff;color:#1c1c1c}
#sdiChrome button:hover{border-color:#f5d947}
#sdiChrome button[hidden]{display:none}
@media print{#sdiChrome{display:none}}
</style>
<div id="sdiChrome"><button type="button" id="sdiTheme"></button><button type="button" id="sdiFull"></button></div>
<script>
(function(){
  var R=document.documentElement,K='sdi.view.theme',framed;try{framed=window.top!==window.self}catch(e){framed=true}
  var tb=document.getElementById('sdiTheme'),fb=document.getElementById('sdiFull');if(!tb||!fb)return;
  function cur(){return R.getAttribute('data-theme')==='light'?'light':'dark'}
  function label(){var l=cur()==='light',fs=!!document.fullscreenElement;
    tb.textContent=l?'\\u263E Dark':'\\u2600 Light';tb.title=l?'Switch to a dark background':'Switch to a white background';
    fb.textContent=fs?'\\u2921 Exit full screen':'\\u26F6 Full screen';
    fb.title=framed?'Open this screen on its own, filling the window (a new tab)':(fs?'Leave full screen (or press Esc)':'Fill the whole screen (Esc to leave)')}
  function set(t,save){R.setAttribute('data-theme',t);if(save){try{localStorage.setItem(K,t)}catch(e){}}label();
    try{window.dispatchEvent(new CustomEvent('sdi-theme',{detail:t}))}catch(e){}}
  tb.onclick=function(){var pb=null;if(framed){try{pb=window.parent.document.getElementById('theme-btn')}catch(e){}}
    if(pb){pb.click();set(cur()==='light'?'dark':'light',false)}else set(cur()==='light'?'dark':'light',true)};
  fb.onclick=function(){if(framed){window.open(location.pathname+location.search+location.hash,'_blank');return}
    if(document.fullscreenElement){document.exitFullscreen()}else if(R.requestFullscreen){R.requestFullscreen().catch(function(){})}};
  document.addEventListener('fullscreenchange',label);
  window.addEventListener('storage',function(e){if(e.key===K&&(e.newValue==='light'||e.newValue==='dark'))set(e.newValue,false)});
  label();
})();
</script>
<!-- /SDI_SCREEN_CHROME -->"""


def put(text, marker, block, anchor_re, before):
    """Replace the marked block if there, else insert it at the anchor."""
    pat = re.compile(r"<!-- %s .*?<!-- /%s -->" % (marker, marker), re.S)
    if pat.search(text):
        return pat.sub(lambda m: block, text, count=1)
    m = None
    for m in re.finditer(anchor_re, text, re.I):
        if not before:
            break                                     # the first <head ...> (or <meta charset>)
    if not m:
        raise SystemExit(f"no {anchor_re} to anchor {marker}")
    i = m.start() if before else m.end()
    return text[:i] + ("\n" if not before else "") + block + ("\n" if before else "") + text[i:]


def apply(path):
    text = path.read_text(encoding="utf-8")
    new = put(text, "SDI_SCREEN_THEME", HEAD, r"<head[^>]*>", before=False)
    new = put(new, "SDI_SCREEN_CHROME", BODY, r"</body>", before=True)   # the last </body>
    return text, new


def main():
    check = "--check" in sys.argv
    bad = 0
    for rel in PAGES:
        p = REPO / rel
        old, new = apply(p)
        if old == new:
            print(f"  up to date  {rel}")
        elif check:
            bad += 1
            print(f"  OUT OF DATE {rel}")
        else:
            p.write_text(new, encoding="utf-8")
            print(f"  updated     {rel}")
    if check and bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
