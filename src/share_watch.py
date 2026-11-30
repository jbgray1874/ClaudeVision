"""A share that stops answering is waited for, not fatal (JG, 30 Nov 2026).

"I need to avoid missing hours of downtime due to simple disconnections." The estimating laptop
reaches the office shares over a VPN that drops and comes back. Before this, a drop ended the
batch driver with "connect VPN first" or an OSError, the runner started jobs into a dead share,
and the work stood still until a person noticed and pasted the command again — hours, on an
evening. Now the tunnel reconnects on its own (the licensed FortiClient's Always Up), and the
code's part is to wait for the share and carry on exactly where it was.

One module, one rule, used by every road onto the queue:

  * `ShareWatch(roots).wait()` returns as soon as every root answers. While one does not, it
    says so ONCE with the time the share went, says "still waiting" every five minutes, polls
    every `SDI_SHARE_POLL_S` seconds (30), and says when the share is back and how long it was
    away. It returns False only when a stop file appears or a maximum wait is given and passed:
    nothing here raises, so the caller decides what a stop means.
  * `reachable(root)` is one probe: the folder lists. An unreadable UNC root is False, never an
    exception.
  * `roots_from_env()` is the list the runner and the batch drivers watch: `SDI_SHARE_ROOTS`
    (UNC paths separated by `;`), or, unset, the two shares the drive map names (K and W). Set
    it empty to watch nothing (a machine that never crosses a VPN).

What this does not do: it never retries a job submission (an uncertain POST is never sent
twice, as before), never changes a run's evidence, and never disguises a real error. A caller
that catches OSError asks `missing()` first: an OSError with the share answering is a real
error and is raised as it was.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence

DEFAULT_POLL_S = 30.0
SAY_EVERY_S = 300.0


def reachable(root) -> bool:
    """Does the share answer? The folder lists; anything else is no."""
    try:
        return Path(str(root)).is_dir()
    except OSError:
        return False
    except Exception:                                           # noqa: BLE001 — a probe, not a fault
        return False


def poll_seconds(env: Optional[Dict[str, str]] = None) -> float:
    e = os.environ if env is None else env
    try:
        v = float(str(e.get("SDI_SHARE_POLL_S", "")).strip() or DEFAULT_POLL_S)
    except ValueError:
        v = DEFAULT_POLL_S
    return max(1.0, v)


def roots_from_env(env: Optional[Dict[str, str]] = None, windows: Optional[bool] = None) -> List[str]:
    """The shares to watch. SDI_SHARE_ROOTS wins; unset, on Windows, the drive map's shares;
    empty, or off Windows (a UNC path means nothing there, and the cloud never crosses the
    VPN), none."""
    e = os.environ if env is None else env
    raw = e.get("SDI_SHARE_ROOTS")
    if raw is not None:
        return [p.strip().rstrip("\\/") for p in str(raw).split(";") if p.strip()]
    if not ((os.name == "nt") if windows is None else windows):
        return []
    try:
        import drive_map
        parsed = drive_map.parse(e.get("SDI_DRIVE_MAP") or drive_map.DEFAULT)
    except Exception:                                           # noqa: BLE001
        return []
    out: List[str] = []
    for letter in sorted(parsed):
        unc = parsed[letter]
        if unc and unc not in out:
            out.append(unc)
    return out


def _hms(seconds: float) -> str:
    s = int(max(0.0, seconds))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min {s % 60:02d} s"
    return f"{s // 3600} h {(s % 3600) // 60:02d} min"


class ShareWatch:
    """Waits for the shares in `roots`, saying what it is doing, and nothing else."""

    def __init__(self, roots: Iterable, poll_s: Optional[float] = None, stop_file=None,
                 say: Callable[[str], None] = None, sleep: Callable[[float], None] = time.sleep,
                 probe: Callable[[object], bool] = reachable, clock: Callable[[], float] = time.time,
                 what: str = "the share"):
        self.roots = [str(r) for r in roots if str(r).strip()]
        self.poll_s = float(poll_s) if poll_s is not None else poll_seconds()
        self.stop_file = Path(stop_file) if stop_file else None
        self.say = say or (lambda line: print(line, flush=True))
        self.sleep = sleep
        self.probe = probe
        self.clock = clock
        self.what = what
        self.since: Optional[float] = None          # when the share was first seen missing
        self.waits = 0                               # how many times a wait was needed
        self.waited_s = 0.0                          # time spent waiting, in all

    def missing(self) -> List[str]:
        return [r for r in self.roots if not self.probe(r)]

    def ok(self) -> bool:
        return not self.missing()

    def note(self) -> Dict[str, object]:
        """What a status line or a check-in can carry."""
        gone = self.missing()
        if gone and self.since is None:
            self.since = self.clock()
        if not gone:
            self.since = None
        return {"ok": not gone, "missing": gone,
                "since": time.strftime("%H:%M", time.localtime(self.since)) if gone else None,
                "waits": self.waits, "waited_s": round(self.waited_s, 1)}

    def wait(self, max_wait_s: Optional[float] = None) -> bool:
        """True once every root answers (at once, when they already do). False on the stop
        file, or when `max_wait_s` is given and runs out; never an exception."""
        gone = self.missing()
        if not gone:
            self.since = None
            return True
        started = self.clock()
        self.since = self.since or started
        self.waits += 1
        self.say(f"[{time.strftime('%H:%M:%S')}] {self.what} is not answering "
                 f"({', '.join(gone)}): waiting for it, checking every {self.poll_s:g} s. "
                 f"Nothing is submitted, nothing is lost; this carries on by itself when the "
                 f"share is back.")
        last_said = started
        while True:
            if self.stop_file is not None and self.stop_file.exists():
                self.say(f"[{time.strftime('%H:%M:%S')}] stop file {self.stop_file} seen while "
                         f"waiting for {self.what}: stopping.")
                self.waited_s += self.clock() - started
                return False
            if max_wait_s is not None and (self.clock() - started) >= max_wait_s:
                self.say(f"[{time.strftime('%H:%M:%S')}] {self.what} still not answering after "
                         f"{_hms(self.clock() - started)}: giving up this wait.")
                self.waited_s += self.clock() - started
                return False
            self.sleep(self.poll_s)
            gone = self.missing()
            if not gone:
                away = self.clock() - started
                self.waited_s += away
                self.say(f"[{time.strftime('%H:%M:%S')}] {self.what} is back after "
                         f"{_hms(away)}; carrying on.")
                self.since = None
                return True
            if self.clock() - last_said >= SAY_EVERY_S:
                last_said = self.clock()
                self.say(f"[{time.strftime('%H:%M:%S')}] still waiting for {self.what} "
                         f"({_hms(self.clock() - started)} so far; {', '.join(gone)}).")


def run_until_the_share_holds(work: Callable[[], object], watch: ShareWatch,
                              max_tries: Optional[int] = None):
    """Run `work`; when it fails with an OSError while the share is missing, wait for the share
    and run it again (the driver resumes from its own ledger, exactly as a person pasting the
    command again would). An OSError with the share answering is a real error and is raised.
    A stop file ends the waiting and raises the last error."""
    tries = 0
    while True:
        tries += 1
        try:
            return work()
        except OSError as exc:
            if not watch.missing():
                raise
            if max_tries is not None and tries >= max_tries:
                raise
            watch.say(f"[{time.strftime('%H:%M:%S')}] stopped by the share going away "
                      f"({type(exc).__name__}: {exc}); it will be run again from its ledger "
                      f"when the share answers.")
            if not watch.wait():
                raise
