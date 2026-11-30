"""A share that stops answering is waited for, not fatal (JG, 30 Nov 2026).

"I need to avoid missing hours of downtime due to simple disconnections." The estimating laptop
reaches K and W over a VPN that drops and comes back. Before this, a drop ended the concept
batch with "connect VPN first", stopped the tracker batch until a person pasted the command
again, let the runner claim a job into a dead share, and cost the Live Enquiry watch a failed
cycle and a poll interval. Now `src/share_watch.py` waits, says so once, says when the share is
back, and every road onto the queue uses it:

  * the concept batch's archive writes to K again after the share returns, and a real
    archive error with the share answering is still raised;
  * the tracker batch runs again from its ledger when the share stopped it, and only then;
  * the runner holds while a watched share is away and tells the Wall why, in those words;
  * off Windows nothing is watched, so no test and no cloud run ever waits on a UNC path.

Fake clock, fake sleep, fake probes; no share, no VPN.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "runner"))
sys.path.insert(0, str(ROOT / "sdi-intelligence-backend"))

import share_watch as sw                                                 # noqa: E402


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def _watch(flips, clock, **kw):
    """A probe that answers False for the first `flips` asks of each root, then True."""
    asked = {}

    def probe(root):
        asked[root] = asked.get(root, 0) + 1
        return asked[root] > flips
    said = []
    w = sw.ShareWatch(["\\\\srv\\k", "\\\\srv\\w"], poll_s=30, say=said.append, sleep=clock.sleep,
                      probe=probe, clock=clock, **kw)
    return w, said, asked


# ── the wait itself ───────────────────────────────────────────────────────────────────

def test_a_share_that_answers_is_not_waited_for():
    clock = Clock()
    w, said, _ = _watch(0, clock)
    assert w.wait() is True
    assert said == [] and clock.t == 1000.0 and w.waits == 0


def test_a_share_that_is_away_is_waited_for_and_said_once_each_way():
    clock = Clock()
    w, said, _ = _watch(3, clock)
    assert w.wait() is True
    # the first ask finds it away; the probe answers on its fourth ask, after three polls
    assert w.waits == 1 and clock.t == 1000.0 + 3 * 30
    assert len(said) == 2
    assert "not answering" in said[0] and "checking every 30 s" in said[0]
    assert "Nothing is submitted, nothing is lost" in said[0]
    assert "is back after 1 min 30 s" in said[1]
    assert w.note()["ok"] and w.note()["since"] is None


def test_a_long_wait_says_still_waiting_every_five_minutes_not_every_poll():
    clock = Clock()
    w, said, _ = _watch(25, clock)                            # 24 polls of 30 s = 12 minutes
    assert w.wait() is True
    stills = [s for s in said if "still waiting" in s]
    assert len(stills) == 2, said                             # at 5 and 10 minutes
    assert "5 min 00 s so far" in stills[0]


def test_a_stop_file_ends_the_wait_without_an_exception(tmp_path):
    clock = Clock()
    stop = tmp_path / "STOP.txt"
    w, said, _ = _watch(10 ** 6, clock, stop_file=stop)
    polls = {"n": 0}

    def sleep(s):
        clock.sleep(s)
        polls["n"] += 1
        if polls["n"] == 3:
            stop.write_text("stop")
    w.sleep = sleep
    assert w.wait() is False
    assert any("stop file" in s for s in said)


def test_a_maximum_wait_gives_up_in_its_own_words():
    clock = Clock()
    w, said, _ = _watch(10 ** 6, clock)
    assert w.wait(max_wait_s=90) is False
    assert any("giving up this wait" in s for s in said)
    assert w.waited_s >= 90


def test_the_note_carries_since_when_for_the_wall():
    clock = Clock()
    w, _, _ = _watch(2, clock)
    first = w.note()
    assert first["ok"] is False and first["missing"] == ["\\\\srv\\k", "\\\\srv\\w"]
    assert first["since"] is not None
    assert w.note()["since"] == first["since"]               # kept across checks while away
    assert w.note()["ok"] is True                             # probes flip after two asks


def test_an_unreadable_root_is_a_no_never_an_exception(tmp_path):
    assert sw.reachable(tmp_path) is True
    assert sw.reachable(tmp_path / "missing") is False
    assert sw.reachable("\\\\no-such-server-\x00\\share") is False


# ── which shares are watched ───────────────────────────────────────────────────────────

def test_the_roots_come_from_the_setting_or_the_drive_map_on_windows_only():
    assert sw.roots_from_env({"SDI_SHARE_ROOTS": r"\\a\b;\\c\d\\"}, windows=False) == [r"\\a\b", r"\\c\d"]
    assert sw.roots_from_env({"SDI_SHARE_ROOTS": ""}, windows=True) == []
    assert sw.roots_from_env({}, windows=False) == []
    on_windows = sw.roots_from_env({}, windows=True)
    assert on_windows == [r"\\sdi-dc01\shareddata$\Shared", r"\\sdi-dc01\CAD"]
    assert sw.roots_from_env({"SDI_DRIVE_MAP": r"K=\\x\y"}, windows=True) == [r"\\x\y"]


def test_the_poll_interval_is_a_setting_with_a_floor():
    assert sw.poll_seconds({}) == 30.0
    assert sw.poll_seconds({"SDI_SHARE_POLL_S": "5"}) == 5.0
    assert sw.poll_seconds({"SDI_SHARE_POLL_S": "0"}) == 1.0
    assert sw.poll_seconds({"SDI_SHARE_POLL_S": "soon"}) == 30.0


# ── the tracker batch runs again from its ledger ──────────────────────────────────────

def test_a_batch_the_share_stopped_runs_again_when_the_share_is_back():
    clock = Clock()
    state = {"gone": False}
    said = []
    w = sw.ShareWatch(["\\\\srv\\k"], poll_s=30, say=said.append, clock=clock,
                      probe=lambda root: not state["gone"])

    def sleep(s):
        clock.sleep(s)
        state["gone"] = False                                  # the VPN comes back while we wait
    w.sleep = sleep
    calls = {"n": 0}

    def work():
        calls["n"] += 1
        if calls["n"] < 3:
            state["gone"] = True                               # the share goes mid-batch
            raise OSError(22, "The network path was not found")
        return {"rows": calls["n"]}
    assert sw.run_until_the_share_holds(work, w) == {"rows": 3}
    assert calls["n"] == 3 and w.waits == 2
    assert sum("run again from its ledger" in s for s in said) == 2


def test_an_os_error_with_the_share_answering_is_the_real_error_and_is_raised():
    clock = Clock()
    w, _, _ = _watch(0, clock)

    def work():
        raise PermissionError("the tracker is open read-only")
    with pytest.raises(PermissionError):
        sw.run_until_the_share_holds(work, w)


def test_a_stopped_wait_raises_the_last_error(tmp_path):
    clock = Clock()
    stop = tmp_path / "STOP.txt"
    stop.write_text("stop")
    w, _, _ = _watch(10 ** 6, clock, stop_file=stop)

    def work():
        raise OSError("gone")
    with pytest.raises(OSError):
        sw.run_until_the_share_holds(work, w)


# ── the concept batch's archive ──────────────────────────────────────────────────────

def test_the_archive_writes_to_k_again_after_the_share_returns(tmp_path, monkeypatch):
    monkeypatch.delenv("SDI_ESTIMATE_LOCAL_FIRST", raising=False)
    import tti_concept_batch as cb
    local, shared = tmp_path / "C" / "key", tmp_path / "K" / "key"
    local.mkdir(parents=True); shared.mkdir(parents=True)
    archive = cb.Archive(local, shared)
    assert archive.watch is not None
    clock = Clock()
    archive.watch.sleep, archive.watch.clock, archive.watch.poll_s = clock.sleep, clock, 30
    said = []
    archive.watch.say = said.append
    state = {"gone": True}
    archive.watch.probe = lambda root: not state["gone"]
    real_write = archive._write

    def write(root, relative, data, immutable):
        if root is archive.roots[1] and state["gone"]:
            raise OSError(53, "The network path was not found")
        return real_write(root, relative, data, immutable)
    archive._write = write

    def sleep(s):
        clock.sleep(s)
        state["gone"] = False                                  # the VPN comes back
    archive.watch.sleep = sleep
    archive.put("events/one.json", b'{"a":1}\n')
    assert (local / "events" / "one.json").read_bytes() == b'{"a":1}\n'
    assert (shared / "events" / "one.json").read_bytes() == b'{"a":1}\n'
    assert any("is back after" in s for s in said)


def test_an_archive_error_with_the_share_answering_is_raised_as_before(tmp_path, monkeypatch):
    monkeypatch.delenv("SDI_ESTIMATE_LOCAL_FIRST", raising=False)
    import tti_concept_batch as cb
    local, shared = tmp_path / "C" / "key", tmp_path / "K" / "key"
    local.mkdir(parents=True); shared.mkdir(parents=True)
    archive = cb.Archive(local, shared)
    archive.watch.probe = lambda root: True                    # the share answers
    archive._write = lambda *a, **k: (_ for _ in ()).throw(OSError("disk full"))
    with pytest.raises(OSError, match="disk full"):
        archive.put("events/two.json", b"x")


# ── the runner and the Wall ───────────────────────────────────────────────────────────

def test_the_runner_holds_while_the_share_is_away_and_the_wall_says_so():
    import sdi_estimate_runner as runner
    import estimate_wall as wall
    clock = Clock()
    w, _, _ = _watch(1, clock)
    held = runner.share_hold(w)
    assert held.startswith("the share is not answering (\\\\srv\\k, \\\\srv\\w) since ")
    gate = runner.note_gate(2, False, held, kind="share")
    assert gate["kind"] == "share" and gate["ok"] is False
    rag, why = wall.runner_rag({"online": True, "gate": gate, "seconds_since_seen": 2.0})
    assert rag == wall.AMBER
    assert why.startswith("holding: the share is not answering")
    assert "room for one more run" not in why
    assert runner.share_hold(w) == ""                          # the probe answers on the next ask
    assert runner.share_hold(None) == ""


def test_a_compute_hold_still_reads_as_a_compute_hold():
    import sdi_estimate_runner as runner
    import estimate_wall as wall
    gate = runner.note_gate(2, False, "free 1.2 GB")
    assert gate["kind"] == "compute"
    rag, why = wall.runner_rag({"online": True, "gate": gate, "seconds_since_seen": 2.0})
    assert rag == wall.AMBER and "not the room for one more run (free 1.2 GB)" in why


def test_off_windows_nothing_is_watched_so_no_test_ever_waits_on_a_unc_path(monkeypatch):
    monkeypatch.delenv("SDI_SHARE_ROOTS", raising=False)
    import os
    if os.name != "nt":
        assert sw.roots_from_env() == []


def test_the_service_keeps_the_kind_of_hold_the_runner_reported():
    import estimate_routes as er
    r = er.Runner(runner_id="r1") if hasattr(er, "Runner") else None
    if r is None:
        pytest.skip("no Runner record in this build")
    er._note_gate(r, {"slot": 1, "ok": False, "measured": "the share is not answering (\\\\srv\\k) since 14:02",
                      "at": 1.0, "kind": "share"}, now=2.0)
    assert r.gate["kind"] == "share" and r.gate["ok"] is False
    er._note_gate(r, {"slot": 2, "ok": True, "measured": "free 9 GB", "at": 3.0}, now=4.0)
    assert r.gate["kind"] == "compute"


def test_the_wall_page_says_a_share_hold_for_every_slot():
    page = (ROOT / "sdi-intelligence-backend" / "sdi-estimating-wall.html").read_text(encoding="utf-8")
    assert 'g.kind === "share"' in page
    assert "Share check, slot" in page and "carries on by itself when it is back" in page
