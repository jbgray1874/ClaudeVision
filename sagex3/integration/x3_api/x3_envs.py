"""Which Sage X3 the screens, emails and jobs offer: one list for all of them. Written 23 Dec 2026 (SCRUM-384).

James, 23 Dec: "now add live to all the screens - can we do this without the permissions ?" - yes. Live is in the list
only once its settings are on the server (x3_load.py setup-live), so until then every screen is exactly as before.

  NAMES / INFO   the environments: SDI Mig, We are SDI and, once it's set up, live - asked afresh each time, no restart
  default(x)     which one a screen or job uses when nobody chose: x until go-live, live from GO_LIVE (4 January 2027)
  sending(x)     the same for an email going to its real recipients: from go-live never a test environment, even if the
                 scheduled task still names one
  subject(env)   what goes in front of an email's subject when it isn't live data
  page(html)     a screen's page with live added to its switch, and opened on live from go-live
  can_write()    whether writing to live is open (x3_load.may_write decides; this only asks)

Import it only after the portal's settings (.env) are loaded: x3_api reads where its files are when it's first imported.
Nothing here reads or writes Sage X3.
"""
import datetime as dt
import sys
from collections.abc import Mapping
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import x3_api as A  # noqa: E402


class _Envs(Mapping):
    """Reads like a dictionary, by environment key; live joins (or leaves) as its settings do."""
    def __init__(self, pick):
        self._pick = pick

    def _now(self):
        A.add_live()
        return {k: self._pick(v) for k, v in list(A.ENVS.items())}

    def __getitem__(self, k):
        return self._now()[k]

    def __iter__(self):
        return iter(self._now())

    def __len__(self):
        return len(self._now())


NAMES = _Envs(lambda v: v["label"])                                     # {"mig": "SDI Mig (test)", ...}
INFO = _Envs(lambda v: {"label": v["label"], "tag": v["tag"]})          # with the tag used in file names


def of_tag(tag):
    """MIG / UAT / LIVE in a file name -> the environment (no tag: SDI Mig's, from before 22 Nov)."""
    return {"UAT": "uat", "LIVE": "live"}.get(tag or "", "mig")


def gone_live(today=None):
    """From go-live day, once live is set up."""
    return (today or dt.date.today()).isoformat() >= A.GO_LIVE and "live" in NAMES


def default(before, today=None):
    return "live" if gone_live(today) else before


def sending(asked, today=None):
    return default(asked, today)


def subject(env, today=None):
    """'' for live. A test environment is always marked: SDI Mig now, We are SDI too from go-live."""
    if env == "live" or (env == "uat" and (today or dt.date.today()).isoformat() < A.GO_LIVE):
        return ""
    return f"TEST ({NAMES[env].split(' (')[0]}) · " if env in NAMES else "TEST · "


def can_write():
    """(True, '') when live can be written to, else (False, why) in plain words."""
    try:
        import x3_load as L
        L.may_write(A.live_settings(L.CONF))
        return True, ""
    except SystemExit as e:
        return False, str(e)
    except (OSError, ValueError) as e:
        return False, f"Live Sage X3's write settings can't be read ({type(e).__name__})"


# ---------------------------------------------------------------- the pages
# Each page carries three marks, all of them comments: where live's button goes, where its name goes, and where the page
# is told which environment to open on. Without live they stay comments and the page is as it was.
BUTTON, NAME, FIRST = "<!--LIVE_BTN-->", "/*LIVE_ENV*/", "/*LIVE_FIRST*/"


def page(text, today=None):
    if "live" not in NAMES:
        return text
    label = NAMES["live"]
    attr = "data-src" if 'data-src="uat"' in text else "data-env"
    text = text.replace(BUTTON, f'<button {attr}="live">{label}</button>').replace(NAME, f",live:'{label}'")
    if gone_live(today):
        # from go-live a page always opens on live; a test environment can still be looked at, but isn't remembered
        text = text.replace(FIRST, "window.SDI_ENV0='live';try{['sdiX3Env','sdiReconEnv','dsSrc'].forEach("
                                   "k=>localStorage.setItem(k,'live'))}catch(e){}", 1)
    return text
