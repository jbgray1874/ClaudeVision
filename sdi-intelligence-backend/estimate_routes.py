"""
Estimating endpoints for the intranet — the SDI Estimating Intelligence page.

Mount in app.py with two lines:
    from estimate_routes import router as estimate_router
    app.include_router(estimate_router)

WHY THIS IS A QUEUE AND NOT A SUBPROCESS ANY MORE.

The engine drives SOLIDWORKS and Excel through COM. COM needs a licensed,
interactive desktop session — not a Windows service — so whatever runs an
estimate needs a SOLIDWORKS seat, an Office licence and somebody logged in.
SDI-APP01 has none of those and cannot get them: it already carries the PDM
archive service, the SolidNetWork licence manager, the TRUMPF stack and two SQL
Server instances on 32 GB, and a hung Excel on that box is a PDM outage rather
than a failed estimate.

So the work moves and the web service stays. This service holds the page, the
queue and the run history — no COM, no Excel, no seat — and can sit on SDI-APP01
today. A RUNNER on a machine that does have a seat polls for work, executes it
locally and reports back.

THE RUNNER DIALS OUT. It is never connected TO. That means no inbound firewall
rule, no fixed address, and a runner that is somebody's laptop can move desks,
go home, or join over VPN without anything being reconfigured.

A runner is a ROLE, not a machine. One laptop today, a dedicated host when one
is bought, two hosts when throughput matters — the same code, and capacity is
however many are checked in.

Endpoints (all require header  X-SDI-Key: <SDI_API_KEY> when a key is set):

    the page
      POST /api/estimate                 queue a run  -> {run_id, output_path}
      GET  /api/estimate/{run_id}        progress
      GET  /api/estimate                 every run this service knows about
      GET  /api/estimate/runners         who is checked in, and is anyone

    the runner
      POST /api/estimate/runner/claim              take the oldest queued run
      POST /api/estimate/runner/{run_id}/progress  log lines + renew the lease
      POST /api/estimate/runner/{run_id}/complete  done or failed, with results
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import urllib.parse
import time
import uuid
from dataclasses import dataclass, field
from filing_recovery import may_recover as may_recover_filing
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.background import BackgroundTask
from pydantic import BaseModel

import config
try:
    from service_config import the_service_config
except ImportError:                    # loaded by path, without this folder on sys.path
    import importlib.util as _ilu
    import pathlib as _pl
    _scs = _ilu.spec_from_file_location("service_config", _pl.Path(__file__).with_name("service_config.py"))
    _scm = _ilu.module_from_spec(_scs)
    _scs.loader.exec_module(_scm)
    the_service_config = _scm.the_service_config
config = the_service_config(config)   # this service's, even where the engine's holds the name
import docmgr
import estimate_email
import estimate_history
import estimate_walkthrough
import bundle_link
import pack_link
import quote_release
import self_running_switch
import staging

router = APIRouter(prefix="/api/estimate", tags=["estimate"])

# ── ESTIMATOR OVERRIDE: run the engine's quote regenerator OUT OF PROCESS ─────
# The regenerator lives in the engine's src/ and imports the engine's config; this
# service has its OWN config, so importing it in-process would collide on the module
# name. A subprocess keeps the two configs in separate interpreters — the isolation
# the in-process path could not guarantee — for a job that is a ~1s xlsx read anyway.
_REPO_ROOT = Path(__file__).resolve().parent.parent
_ENGINE_PYTHON = os.getenv(
    "SDI_ENGINE_PYTHON", str(_REPO_ROOT / ".venv" / "Scripts" / "python.exe"))
_OVERRIDE_CLI = str(_REPO_ROOT / "src" / "client_quote_regen.py")
_PARITY_CLI = str(_REPO_ROOT / "src" / "parity_run.py")
_PRINT_CLI = str(_REPO_ROOT / "src" / "drawings_print.py")
_MATERIAL_CLI = str(_REPO_ROOT / "src" / "material_confirmation.py")
_QA_CLI = str(_REPO_ROOT / "src" / "estimate_qa.py")
_PRODUCT_CLI = str(_REPO_ROOT / "src" / "product_identity.py")
_EXTRACT_CLI = str(_REPO_ROOT / "src" / "bom_and_route_extract.py")
_MAX_OVERRIDE_UPLOAD_BYTES = int(os.getenv("SDI_MAX_OVERRIDE_UPLOAD_MB", "20")) * 1024 * 1024

# Where finished estimates are filed. A DRIVE LETTER IS NOT A LOCATION: K: is the
# default mapping here and "sometimes falls off", and a service account never has
# one at all. The UNC form is the only spelling that means the same thing to a
# laptop today and to a dedicated host later.
OUTPUT_ROOT = Path(os.getenv(
    "SDI_ESTIMATE_OUTPUT_ROOT",
    r"\\sdi-dc01\shareddata$\Shared\Estimating\Completed\AI Estimating\AISheets"))

# A SECOND COPY WHERE THE ESTIMATORS FILE THEIR WORK (D-617). JG, 1 Nov 2026: "when we save down
# the estimates ... I now need a save down to K:\Estimating\Completed\Live Enquiries\completed AI
# briefs\$ClientArea\ followed by the job pack number, if we do multiple runs for the same job
# pack we create a new sub dir below this with a timestamp and some other identifier like a
# version number so that we have a record of them all." The runner copies every finished run's
# files to <this>\<client area>\<job pack>\<queued time> v<N> (<units> off). It is also the
# folder the phone's question box reads filed estimates from, so every run becomes askable
# there. UNC like OUTPUT_ROOT; the same setting the portal's approved areas read.
# SDI_FILE_TO_COMPLETED_BRIEFS=0 switches the copy off on one machine.
COMPLETED_BRIEFS_ROOT = Path(os.getenv(
    "SDI_COMPLETED_AI_BRIEFS_ROOT",
    r"\\sdi-dc01\shareddata$\Shared\Estimating\Completed\Live Enquiries\completed AI briefs"))
FILE_TO_COMPLETED_BRIEFS = os.getenv(
    "SDI_FILE_TO_COMPLETED_BRIEFS", "1").strip().lower() not in ("0", "false", "no", "off")

_MAX_LOG_LINES = 4000

# How long a runner's claim on a run survives without word from it. A laptop that
# sleeps mid-estimate must not leave a job "running" for ever while an estimator
# watches a spinner — the lease expires, the run is failed with a reason, and the
# queue moves on.
#
# THREE MINUTES WAS A BET THAT LOST FOUR TIMES IN ONE MORNING, ALL OF THEM WRONGLY.
# 11650 was killed at 180s, 181s, 180s and 180s while the engine was working perfectly:
# it goes quiet for minutes driving Excel and SOLIDWORKS over COM, and _execute runs
# INLINE in the poll loop, so during a run the runner does not poll either. Nothing spoke,
# so the service concluded the machine had died and destroyed a completed piece of work.
#
# The two errors are not symmetric. Expiring too early throws away real work and tells the
# operator to go and check a laptop that was never asleep. Expiring too late leaves a queue
# blocked — annoying, recoverable, and now recoverable ON PURPOSE: the short lease was
# compensating for having no way to release a stuck claim, and POST /{run_id}/abandon is
# that way. The compensation can go.
#
# The runner also heartbeats now, every LEASE/6 while the engine process is alive, so a
# genuinely dead machine is still noticed within a few beats of the truth.
LEASE_SECONDS = int(os.getenv("SDI_RUNNER_LEASE_SECONDS", "900"))

# A runner that has not polled within this is treated as gone, and the page says
# so rather than quietly queueing work nobody will pick up.
RUNNER_ONLINE_SECONDS = int(os.getenv("SDI_RUNNER_ONLINE_SECONDS", "90"))
# TWO RUNNERS ARE TWO THAT ARE BOTH STILL TALKING. A live runner checks in every 5 s, so two
# real ones both appear inside 20 s. Judged over the 90 s online window instead, every restart
# showed a conflict for a minute and a half — the process just stopped still counted — and on
# 23 Sep 2026 the page told James "Two runners are running on this machine... Stop one" about
# a runner that had been ended on purpose seconds before.
RUNNER_CONFLICT_SECONDS = int(os.getenv("SDI_RUNNER_CONFLICT_SECONDS", "20"))


# ── access gate, identical to app.py's ───────────────────────────────────────
def _check_key(x_sdi_key: Optional[str]) -> str:
    """Admit the portal's key or a partner site's (config.PARTNER_KEYS, D-401), and say
    which: "" for the portal, the site's name for a partner, so a run can carry who asked."""
    if not config.API_KEY and not getattr(config, "PARTNER_KEYS", None):
        return ""
    if config.API_KEY and x_sdi_key == config.API_KEY:
        return ""
    for _name, _key in (getattr(config, "PARTNER_KEYS", None) or {}).items():
        if x_sdi_key and x_sdi_key == _key:
            return str(_name)
    raise HTTPException(status_code=401, detail="Invalid or missing X-SDI-Key")


# ── path safety ──────────────────────────────────────────────────────────────
def _within_a_root(target: str) -> Optional[Path]:
    """The same containment rule app.py serves files under. Repeated here rather
    than imported so a change to one is a deliberate change to both."""
    t = os.path.normcase(os.path.normpath(target))
    for root in config.FILE_ROOTS:
        r = os.path.normcase(os.path.normpath(root))
        if t == r or t.startswith(r + os.sep):
            return Path(os.path.normpath(target))
    return None


_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def run_folder_name(started_at: float, units: int) -> str:
    """The name of the folder ONE run files into.

    NOTHING IS EVER OVERWRITTEN. Every run of a drawing lands in its own folder,
    so a re-run cannot replace the quote belonging to an earlier workbook — which
    is what made the flat layout wrong. The engine names the workbook from the job
    NUMBER with a timestamp and the quote from the job STEM without one, so a
    second run left two spreadsheets beside a single report that described only
    the newer of them. An estimator opening the older one got a report for a
    different estimate, with nothing on screen saying so.

    Sortable-first date, so Explorer's default name order is time order. The
    quantity is in the name because a re-run at a different quantity is a
    DIFFERENT ESTIMATE, and it is the one thing you cannot tell from a timestamp.
    """
    stamp = time.strftime("%Y-%m-%d %H-%M-%S", time.localtime(started_at))
    return f"{stamp} ({int(units)} off)"


def safe_segment(text: Any) -> str:
    """A client name and a drawing number become FOLDER names, and a folder name
    is not free text. Windows refuses some characters outright and silently
    truncates a trailing dot; a name that survives typing must also survive
    being a directory. Sanitised on the SERVER because the page can be bypassed."""
    cleaned = _UNSAFE.sub("-", str(text or "")).strip()
    cleaned = re.sub(r"\s+", " ", cleaned).rstrip(". ")
    return cleaned[:120]


# ── registries ───────────────────────────────────────────────────────────────
@dataclass
class Run:
    run_id: str
    client: str
    drawing_number: str
    units: int
    job_folder: str
    output_path: str
    # The other quantities this estimate is wanted at. The run happens at `units`; these
    # are recalculated from the finished workbook and filed beside it. Defaulted, so every
    # existing caller and every queued run that predates this field still constructs.
    quantity_breaks: List[int] = field(default_factory=list)
    status: str = "queued"          # queued | running | done | error
    error: str = ""
    queued_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None      # when a runner claimed it
    finished_at: Optional[float] = None
    runner: str = ""                        # which runner is doing it
    # ONE PDF, NOT A PACK. An M&S-style enquiry is a hundred unrelated drawings that each
    # want their own estimate, which is main.py's --pdf mode; a job FOLDER is the 11650
    # case, where every drawing in it contributes to one BOM. The two are different
    # questions about the same files, and the runner has to be told which was asked.
    pdf_path: str = ""
    manual_workbook: str = ""               # parity partner, if one was attached to this run
    compare_with_manual: bool = False       # D-621: find the manual sheet when it finishes
    batch_id: str = ""                      # which enquiry this drawing came in with
    # THE SECOND OPINION, KEPT BESIDE THE FIRST AND NEVER MIXED INTO IT. An LLM read of the
    # drawing arrives in seconds; the engine's estimate takes tens of minutes and runs one
    # at a time. Holding both on the run means the page can show the fast answer now and
    # the real one when it lands -- and can show where they disagree, which is the entire
    # reason for having two methods rather than a faster one.
    llm_price_gbp: Optional[float] = None
    llm: Dict[str, Any] = field(default_factory=dict)
    engine_price_gbp: Optional[float] = None
    # THE PRICE AT EVERY QUANTITY THE RUN PRICED (D-610): [{"quantity": 5, "unit_gbp": ...}].
    quantity_prices: List[Dict[str, Any]] = field(default_factory=list)
    # THE WALKTHROUGH PAGE'S TOKEN (D-610), when the run filed a walkthrough.
    walkthrough: str = ""
    # THE LINK TO THE EXACT PACK THIS RUN WAS GIVEN (13 Nov 2026): the token of the record
    # made when its pack was kept at queue time. Empty where no copy was kept.
    pack_token: str = ""
    # THE LINK TO THIS RUN'S FILED BUNDLE ON THE SHARE (13 Nov 2026), made when it finishes.
    bundle_token: str = ""
    # WHETHER A RUNNER SHOULD EVER PICK THIS UP. Nothing sets this False any more: an
    # LLM-only enquiry used to end at the fast text read — no runner, no workbook — and
    # since 22 Sep 2026 it queues a runner job like every other method, because "populate
    # the pricing s/sheet from the LLM only model" is a workbook and workbooks are runner
    # work. The field stays because the claim filter reads it and because the next method
    # that genuinely needs no runner will want it back.
    wants_engine: bool = True
    # THE VISION MODEL ALONE, AS A MEASUREMENT. Distinct from wants_engine, which decides
    # whether a runner picks the run up at all: this run DOES need a runner -- it produces a
    # workbook and deliverables like any other -- it simply reads the pack with one reader
    # instead of four. main.py --llm-only turns off the deterministic BOM reader, the DXF
    # flat patterns and the SolidWorks extract, and says so on every run it produces.
    llm_only: bool = False
    # ASK THE MODEL AGAIN, FOR THIS RUN ONLY. The two LLM caches are keyed on content, so a
    # pack that has not changed replays its stored answers and never reaches Grok -- which is
    # right for an estimate and wrong for a measurement of the model. Nothing is deleted: the
    # engine is told to bypass them, so no other job loses its settled answer.
    fresh_read: bool = False
    # THE DRAWING READER ON ITS OWN (D-753, SCRUM-194): main.py --deterministic-only. No
    # language model reads the drawings and no cached answer is replayed; a test of the
    # deterministic reader, never an estimate to quote.
    deterministic_only: bool = False
    # THE READER MODE (run modes): "targeted" (main.py --targeted), "solidworks"
    # (--solidworks-only), "docmgr" (--docmgr-only); "" for a full estimate. One per run, chosen
    # on the page, never from the runner machine's .env.
    reader_mode: str = ""
    # A PRE-RUN FOR ESTIMATING (job_type "bom_routes", main.py --bom-routes-only): the pack read
    # and the routes compiled, BOMs and Routes written, no workbook and nothing priced shown.
    bom_routes_only: bool = False
    # THE INSTRUCTION WAS GIVEN AND NOT CARRIED OUT. Set when the engine's own command line
    # comes back on the log without a flag this run asked for -- either of them; see
    # _check_the_engine_was_told below. It forces the outcome to a failure whatever the runner
    # reports, because a run that answered a different question did not succeed at this one.
    #
    # NOT NAMED llm_only_refused ANY MORE. It was, while --llm-only was the only flag that
    # could go missing; a second one arrived within the hour, and a field whose name covers
    # half of what it means is how the second case ends up with its own parallel flag and its
    # own half of the check.
    instruction_refused: bool = False
    # Said once. The command echo arrives on one line, but the guard reads every progress
    # line, and a warning repeated down the log stops being read.
    breaks_warned: bool = False
    qty_warned: bool = False
    # AND THE REASON, KEPT SEPARATELY FROM `error`. /complete assigns `run.error = req.error`
    # unconditionally — the runner's own verdict, which on this path is None, because the
    # engine exited 0 and the runner has nothing to complain about. Holding the reason only in
    # `error` meant the guard wrote a full explanation and the completion handler blanked it
    # one line later, leaving a failed run with no stated cause.
    refusal_reason: str = ""
    # STOP MEANS STOP, NOT "LOOK STOPPED". Abandoning a run frees the queue and leaves the
    # engine running -- SOLIDWORKS and Excel carry on driving a desktop nobody is watching,
    # for the fifteen minutes the job had left, and the next run queues behind work that has
    # already been given up on. The runner cannot be interrupted from here, so it is TOLD, on
    # the heartbeat it already sends, and it does the killing at its end.
    cancel_requested: bool = False
    # A PERSON STOPPED IT (JG, 10 Nov 2026), from the estimating page or Grid Control, as against
    # a run that failed. Self-Running reads it and holds the job on its sheet instead of
    # queueing it again as "attempt 2": a stop means stop until somebody marks it Re-Run.
    stopped_by_hand: bool = False
    lease_expired: bool = False          # filing-only recovery, never automatic re-execution
    # WHO GETS THIS ONE, decided when the job was queued and not when it finished. A person
    # saw the box, and what they left in it is what happens; empty means nobody, so an engine
    # test does not land in an estimator's inbox at two in the morning.
    email_to: List[str] = field(default_factory=list)
    email_quote: bool = False
    email_result: Dict[str, Any] = field(default_factory=dict)
    # WHO ASKED (D-401): "" for the portal, else the partner site whose key queued the run.
    requested_by: str = ""
    # WHAT THE JOB IS CALLED AND WHICH SHEET ROW IT CAME FROM (JG, 22 Nov 2026: "Description
    # not recorded looks not great"). The request carried a job_title for the drop-off folder's
    # name and the run never kept it, so every card on the wall said "not recorded".
    job_title: str = ""
    source_row: Optional[int] = None
    # WHERE IT CAME FROM, in words for Grid Control: see job_source().
    source: str = ""
    # WHAT THE RUNNER THAT CLAIMED IT SAID IT CAN DO (11 Nov 2026). Kept on the run, which
    # survives a restart of this service; the runner registry does not. After the 17:55
    # restart the laptop's runner, mid-job, came back through its progress posts with no
    # capabilities, so the second slot was told "one desktop drives one SolidWorks and one
    # estimate" and sat idle beside a queued job.
    runner_capabilities: List[str] = field(default_factory=list)
    lease_until: float = 0.0
    # WHICH RUNNER PROCESS CLAIMED IT (D-369). The runner's id is the machine's (host and
    # network card), so a runner restarted mid-job comes back under the same id; only the
    # process tells the two apart. Empty for a runner too old to say.
    claimed_by_process: str = ""
    # THE SCOPE AS SUBMITTED (D-604): customer, drawing, quantity, method, how long the brief
    # was and which documents were declared reference. Handed to the engine through the
    # runner, so the book can show whether what arrived is what was sent. The HPP 01:12 run
    # of 31 Oct went out as Samsung / TG_Standalone with no brief and no reference, and
    # nothing between the page and the book could say what had been meant.
    submitted_scope: Dict[str, Any] = field(default_factory=dict)
    # WHAT KIND OF JOB (D-640). "" is an estimate. "sw_extract" / "xai_extract" read the pack
    # with ONE reader and file that reader's organised output; no workbook is built. Handed
    # only to a runner that says on its claim it can run one (RUNNER_CAPABILITIES there).
    job_type: str = ""
    # WHEN THE ENGINE LAST SAID ANYTHING (D-737), so the wall monitor can tell a long run from
    # a stalled one. Set on every progress post that carries lines; 0 until the first.
    last_line_at: float = 0.0
    # THE DESKTOP'S SOLIDWORKS, AS THIS RUN SAID IT (D-738): when it took the turn (0 when it
    # holds none) and when it began waiting for it (0 when not waiting). Read off the engine's
    # own lines as they arrive, so the wall can say who has the licence, since when, and how
    # long each waiting run has waited of its 30 minutes.
    sw_turn_at: float = 0.0
    sw_wait_since: float = 0.0
    # AND HOW LONG IT WAITED IN ALL (D-739), so a finished run's time can be read net of its
    # SolidWorks waits: an ETA that adds today's wait to a history that already holds waits
    # counts the delay twice.
    sw_waited_s: float = 0.0
    # WHAT STILL NEEDS A PERSON (D-739): the engine's REVIEW_TALLY line, kept as said.
    review: Dict[str, Any] = field(default_factory=dict)
    # THE FINISH WINDOW PREDICTED WHEN IT STARTED (D-739): {lo_s, mid_s, hi_s, basis}, the
    # run's own duration net of waits as history predicted it, so the error can be measured.
    predicted: Dict[str, Any] = field(default_factory=dict)
    # WHAT READ THE MODELS, FROM THE WHOLE CONSOLE (D-745), worked out when the run finishes and
    # saved with it: a restart keeps only the end of the console, where the model read is not.
    evidence_kept: Dict[str, Any] = field(default_factory=dict)
    log: List[str] = field(default_factory=list)
    deliverables: List[Dict[str, str]] = field(default_factory=list)

    def line(self, text: str) -> None:
        if len(self.log) < _MAX_LOG_LINES:
            self.log.append(text.rstrip("\n"))
        elif len(self.log) == _MAX_LOG_LINES:
            self.log.append("… log truncated; the full console is in the run's .log file")

    def as_json(self) -> Dict[str, Any]:
        ref = self.started_at or self.queued_at
        return {
            "run_id": self.run_id, "status": self.status, "error": self.error,
            "client": self.client, "drawing_number": self.drawing_number,
            "units": self.units, "quantity_breaks": list(self.quantity_breaks),
            "output_path": self.output_path,
            "job_folder": self.job_folder, "runner": self.runner,
            "pdf_path": self.pdf_path, "batch_id": self.batch_id,
            "llm_price_gbp": self.llm_price_gbp, "llm": self.llm,
            "engine_price_gbp": self.engine_price_gbp,
            # A PRICE IS VALIDATED ONLY BY A FINISHED RUN THAT FILED ITS WORKBOOK (12 Nov 2026).
            "price_validated": price_is_validated(self.status, self.error, self.deliverables, self.engine_price_gbp),
            "quantity_prices": list(self.quantity_prices),
            "walkthrough_url": (estimate_walkthrough.url_for(self.walkthrough)
                                if self.walkthrough else ""),
            "bundle_token": self.bundle_token,
            "bundle_url": bundle_link.url_for(self.bundle_token) if self.bundle_token else "",
            "pack_token": self.pack_token,
            "pack_url": pack_link.url_for(self.pack_token) if self.pack_token else "",
            "log": self.log, "deliverables": self.deliverables,
            "email_to": list(self.email_to), "email_result": dict(self.email_result),
            "requested_by": self.requested_by,
            "source": self.source,
            "job_title": self.job_title, "source_row": self.source_row,
            "submitted_scope": dict(self.submitted_scope),
            "job_type": self.job_type,
            "stopped_by_hand": self.stopped_by_hand,
            "filing_recovery_allowed": may_recover_filing(self),
            "queued_at": self.queued_at, "started_at": self.started_at,
            "finished_at": self.finished_at,
            "seconds": round((self.finished_at or time.time()) - ref, 1),
        }


@dataclass
class Runner:
    runner_id: str
    hostname: str = ""
    last_seen: float = field(default_factory=time.time)
    run_id: str = ""                       # what it is working on, if anything
    # EVERY PROCESS THAT HAS ANSWERED TO THIS ID, and when it last did.
    #
    # runner_id is deliberately stable per machine, so a restart does not leave a graveyard
    # of dead runners — which means two processes on one desktop register as ONE runner and
    # the page shows a single green tick. That is what happened on SDI-DESKTOP: 3668 on the
    # venv interpreter and 14796 on a user-installed Python 3.10, same script, same engine
    # root, same server, both polling and both claiming, for three days, with nothing
    # anywhere able to say so. The single-runner lock exists to make that impossible and
    # fails OPEN by design, so when it does not hold, nothing else was watching.
    processes: Dict[str, float] = field(default_factory=dict)
    build: str = ""
    # BUSY FOR ANOTHER SERVICE. One runner serves every service on its list (the installed
    # one on 8071 and a hand-started one on 8072); while it costs a job for one, the others
    # hear from it through /runner/heartbeat and say so, instead of "No runner connected".
    busy_elsewhere: bool = False
    # WHAT IT CAN RUN BESIDES AN ESTIMATE (D-640), as it said on its last claim.
    capabilities: List[str] = field(default_factory=list)
    # WHAT ITS MACHINE IS USING (D-743): the newest sample it sent, and the last fifteen
    # minutes of CPU and memory for the wall's trace. Measured by the runner, never guessed.
    compute: Dict[str, Any] = field(default_factory=dict)
    compute_history: List[List[float]] = field(default_factory=list)
    # ITS LAST COMPUTE CHECK (JG, 10 Nov 2026): slot, when, what was measured, and whether it
    # left room for a run. Sent by a slot 2 or more on every claim, and on a check-in while
    # the check holds it back, so Grid Control can show that it checked.
    gate: Dict[str, Any] = field(default_factory=dict)
    # WHY ITS LAST CLAIM WAS HANDED NOTHING WHILE WORK WAS QUEUED; empty when it took work or
    # nothing was queued. See _note_held.
    held: Dict[str, Any] = field(default_factory=dict)

    @property
    def online(self) -> bool:
        return (time.time() - self.last_seen) <= RUNNER_ONLINE_SECONDS

    def live_processes(self, within: Optional[float] = None) -> List[str]:
        """Those that have answered inside the window (the online one by default), newest
        first."""
        now = time.time()
        window = RUNNER_ONLINE_SECONDS if within is None else within
        return [p for p, seen in sorted(self.processes.items(), key=lambda kv: -kv[1])
                if (now - seen) <= window]

    def as_json(self) -> Dict[str, Any]:
        # The processes STILL TALKING, where any are; a runner deep in a job does not claim,
        # so it falls back to the online window rather than reading as nobody.
        live = self.live_processes(RUNNER_CONFLICT_SECONDS) or self.live_processes()
        return {"runner_id": self.runner_id, "hostname": self.hostname,
                "online": self.online, "run_id": self.run_id,
                "seconds_since_seen": round(time.time() - self.last_seen, 1),
                "build": self.build,
                "processes": live,
                # NOT A COUNT WHEN NOBODY SAID. A runner too old to report its process
                # leaves this empty, and empty means UNKNOWN — the page must not read it
                # as "one", because "one" is exactly the reassurance that was wrong for
                # three days. None says so; a number is only ever reported by runners
                # that actually named themselves.
                "process_count": len(live) or None,
                "conflict": len(self.live_processes(RUNNER_CONFLICT_SECONDS)) > 1,
                "busy_elsewhere": bool(self.busy_elsewhere and self.online),
                "gate": dict(self.gate), "held": dict(self.held)}


_RUNS: Dict[str, Run] = {}
_RUNNERS: Dict[str, Runner] = {}
_LOCK = threading.Lock()


# ── RESTART-SAFE HISTORY (D-618) ─────────────────────────────────────────────────────────
# Every run is written to disk at each change of state and read back when the service starts,
# so a deployment no longer forgets queued, running and finished jobs. See estimate_history.
_PROGRESS_SAVE_SECONDS = 10.0
_last_progress_save: Dict[str, float] = {}


def _note_evidence(run: "Run") -> None:
    """A finished estimate's evidence, read once from its whole console (D-745). Read again
    only when the console has grown since, and never from a console a restart trimmed."""
    if run.status not in ("done", "error") or run.job_type or not run.log:
        return
    if (run.evidence_kept or {}).get("lines") == len(run.log):
        return
    if run.evidence_kept and "earlier line(s) are in the run's .log file" in str(run.log[0]):
        return
    import estimate_wall
    found = estimate_wall.evidence_from_log(run.log, ended=True, sw_wait_since=run.sw_wait_since)
    run.evidence_kept = {**found, "lines": len(run.log)}


def _keep(run: "Run") -> None:
    """Save one run's state. A save that fails is said on the run's log, never raised."""
    try:
        _note_evidence(run)
    except Exception as exc:                                         # noqa: BLE001
        print(f"[history] the evidence of {run.run_id} was not noted: {exc}", flush=True)
    why = estimate_history.save(run)
    if why:
        run.line(f"(The run's history could not be saved: {why}. It is safe until the service "
                 f"restarts.)")


def _restore_history() -> int:
    now = time.time()
    try:
        restored = estimate_history.load(Run, now=now)
    except Exception as exc:                                        # noqa: BLE001
        print(f"[history] runs could not be restored: {type(exc).__name__}: {exc}", flush=True)
        return 0
    for run in restored.values():
        note = estimate_history.restored_note(run, now)
        if note:
            run.line(note)
        if run.email_result.get("sending"):
            run.email_result = {"sent": False, "reason": (
                "the service restarted while this e-mail was being sent, so it is not sent "
                "again; check the inbox before sending it by hand")}
            run.line("E-mail: " + run.email_result["reason"] + ".")
    _RUNS.update(restored)
    if restored:
        print(f"[history] restored {len(restored)} run(s) from {estimate_history.store_dir()}",
              flush=True)
    return len(restored)


_restore_history()


def _expire_dead_claims() -> None:
    """A GATE NOBODY ASKS REPORTS NOTHING, so this is called on every request that
    reads or changes the queue rather than left to a timer that might not be
    running. A claim whose lease has run out means the runner stopped talking —
    lid closed, VPN dropped, process killed — and the run must be failed with a
    reason rather than left looking busy for ever."""
    now = time.time()
    for run in _RUNS.values():
        if run.status == "running" and run.lease_until and run.lease_until < now:
            run.status = "error"
            run.lease_expired = True
            run.error = (f"The runner ({run.runner or 'unknown'}) stopped responding "
                         f"{int(now - run.lease_until) + LEASE_SECONDS}s into the run. "
                         f"Nothing was filed by this service and no completion arrived. The "
                         f"runner may hold a saved local result with its filing pending: check "
                         f"that before resubmitting; do not re-run blindly.")
            run.line(run.error)
            run.finished_at = now
            r = _RUNNERS.get(run.runner)
            if r is not None and r.run_id == run.run_id:
                r.run_id = ""
            _keep(run)


def _release_runs_orphaned_by_a_restart(runner_id: str, process: str) -> None:
    """Fail any run this machine's runner claimed under a process that has since been replaced.

    A RESTARTED RUNNER CANNOT FINISH THE JOB ITS PREDECESSOR STARTED (D-369). The M&S steel
    run of 30 Sep claimed at 17:5x; the runner was restarted at 18:04; the engine finished on
    the laptop and nothing filed it. The service kept the run "running" because the new
    runner, under the same machine id, kept polling, and the next run of the job was refused
    as a duplicate for 27 minutes until it was released by hand.

    No timer decides this. A different process under the same runner id is proof the old one
    is gone (the runner holds a lock so only one runs per machine), whatever the job's size."""
    if not runner_id or not process:
        return
    now = time.time()
    for run in _RUNS.values():
        if (run.status == "running" and run.runner == runner_id
                and run.claimed_by_process and run.claimed_by_process != process):
            run.status = "error"
            run.error = (f"The runner on {run.runner} was restarted while this job was running "
                         f"({run.claimed_by_process} was replaced by {process}), so nothing can "
                         f"finish or file it. If the engine completed, its book and report are "
                         f"in the engine's output\\estimates folder on that machine; otherwise "
                         f"run the job again. Restart a runner only between jobs.")
            run.line(run.error)
            run.finished_at = now
            run.lease_until = 0.0
            r = _RUNNERS.get(runner_id)
            if r is not None and r.run_id == run.run_id:
                r.run_id = ""
            _keep(run)


def _host_of(runner_id: str) -> str:
    """The machine name in a runner id ("DESKTOP-GFAAP80-90faa0001-s2" -> "DESKTOP-GFAAP80"),
    for a runner this service has only heard from mid-job, which does not say its name."""
    m = re.match(r"^(.+?)-[0-9a-fA-F]{8,}(?:-s\d+)?$", str(runner_id or ""))
    return m.group(1) if m else ""


def _release_runs_its_runner_has_left(runner_id: str, now: float) -> None:
    """Fail a run of this service that its runner is plainly not working on.

    A GHOST HELD RUN 1 ON 8072 (JG, 10 Nov 2026). The runner finished or dropped 11896-08-01-GA
    while 8072 was restarting, so its report never landed; 8072 restored the run "running" with
    its claim, and the same runner went on to work a job for 8071. A runner says it is busy
    for ANOTHER service only through /runner/heartbeat, so a heartbeat from the runner a run
    here is claimed by means nothing is working on that run. Held to runs that have also had
    no progress for two minutes, so a beat crossing a fresh claim on the wire frees nothing."""
    for run in _RUNS.values():
        if run.status != "running" or run.runner != runner_id:
            continue
        last = max(float(run.lease_until or 0) - LEASE_SECONDS, float(run.started_at or 0),
                   float(run.last_line_at or 0))
        if now - last < 120:
            continue
        run.status = "error"
        run.error = (f"Its Grid Runner ({runner_id}) is working on another service's job, so "
                     f"nothing is working on this one; its finish report was probably lost "
                     f"while this service restarted. If the engine finished, its book is in "
                     f"the engine's output\\estimates folder on that machine; otherwise run "
                     f"the job again.")
        run.line(run.error)
        run.finished_at = now
        run.lease_until = 0.0
        r = _RUNNERS.get(runner_id)
        if r is not None and r.run_id == run.run_id:
            r.run_id = ""
        _keep(run)


def _online_runners() -> List[Runner]:
    return [r for r in _RUNNERS.values() if r.online]


def _to_unc(path: Optional[str]) -> Optional[str]:
    """A mapped drive letter rewritten as the share it stands for, or the path untouched.

    Applied only where a path arrives from ANOTHER MACHINE — today that is the Document
    Manager's `outputDir`. Everything the portal produces itself is UNC already, and
    translating those would be a rule applied where there is nothing to fix.

    A letter is a per-logon-session mapping: it means nothing to a service, it can differ
    between two machines, and it is not the form SDI_FILE_ROOTS is written in. So a folder
    that is genuinely readable fails both the containment check and the open, which is how
    staging failed with "cannot find the path specified: 'K:\\'".
    """
    p = str(path or "").strip()
    if len(p) < 2 or p[1] != ":":
        return p or None                       # already UNC, relative, or empty
    unc = (getattr(config, "DRIVE_MAP", {}) or {}).get(p[0].upper())
    if not unc:
        return p                               # a letter we have no mapping for: say so, do not guess
    rest = p[2:].lstrip("\\/")
    return (unc + "\\" + rest) if rest else unc


def _busy_runner() -> Optional[Run]:
    """ONE ESTIMATE AT A TIME PER RUNNER. Two concurrent automations of one Excel
    instance on one desktop is not a supported thing to do, whatever folders they
    write to. Capacity comes from more runners, not from more parallel COM."""
    for run in _RUNS.values():
        if run.status == "running":
            return run
    return None


# ── MORE THAN ONE RUN AT ONCE, WHERE IT IS SAFE (D-703, SCRUM-183 phase 1) ───────────
#
# _busy_runner() refused every claim while ANY run was running, so a second runner on another
# machine sat idle beside a queue of work. The rule it protects is real but narrower: one
# desktop drives one SolidWorks and one estimate. So a claim is refused when this runner, or
# another runner on the same desktop, already has a run, or when the number running has reached
# SDI_MAX_CONCURRENT_RUNS. That setting defaults to 1, which is exactly the old behaviour.
def _max_concurrent_runs() -> int:
    try:
        return max(1, int(str(os.getenv("SDI_MAX_CONCURRENT_RUNS", "1")).strip() or "1"))
    except ValueError:
        return 1


def _claim_refused_because(runner_id: str, hostname: str,
                           capabilities: Optional[List[str]] = None) -> str:
    """Why this runner may not take another run now, or "" when it may.

    SEVERAL RUNS ON ONE DESKTOP (SCRUM-183 phase 2, D-731). Runners that declare
    "desktop_token" run an engine that takes the desktop's one SolidWorks in turn: a run whose
    model read finds it in use waits for it, and every run reads its models the same way it
    would alone. So the one-run-per-desktop rule stands only between runners that do not both
    declare it."""
    running = [r for r in _RUNS.values() if r.status == "running"]
    if not running:
        return ""
    if len(running) >= _max_concurrent_runs():
        return "another run is in progress"
    host = str(hostname or "").strip().upper()
    _mine_shares = "desktop_token" in set(capabilities or [])
    for r in running:
        if str(r.runner or "") == str(runner_id or ""):
            return "this runner already has a run in progress"
        other = _RUNNERS.get(str(r.runner or ""))
        if host and other is not None and str(other.hostname or "").strip().upper() == host:
            _theirs = set(other.capabilities or []) or set(r.runner_capabilities or [])
            if _mine_shares and "desktop_token" in _theirs:
                continue
            return (f"another run is in progress on {hostname}: one desktop drives one "
                    f"SolidWorks and one estimate")
    return ""


# A PACK THAT NEEDS A MODEL READER is not handed to a runner that says it cannot read models
# (capability "no_models"): it would be priced from PDF and DXF alone and differ from the same
# job on a runner with SolidWorks. Runners that say nothing are treated as able, as before.
_MODEL_SUFFIXES = (".sldprt", ".sldasm")
_EXTRACT_NAME = "_sw_native_extract.json"
_MODEL_POINTER = "_sdi_model_sources.json"


def price_is_validated(status: Any, error: Any, deliverables: Any, unit_price: Any = None) -> bool:
    """Whether a run's price may be shown as its result.

    "Incomplete runs must not present a validated price." A run that failed, or finished
    without filing a workbook, has a figure nobody can check against a record.
    """
    if status != "done" or error:
        return False
    from decimal import Decimal, InvalidOperation
    try:
        price=Decimal(str(unit_price))
        if isinstance(unit_price,bool) or not price.is_finite() or price<=0: return False
    except (InvalidOperation,ValueError,TypeError):
        return False
    names = [str((d or {}).get("name") if isinstance(d, dict) else d or "").lower()
             for d in (deliverables or [])]
    return any(n.endswith((".xlsx", ".xlsm")) for n in names)


def _extract_left_files_unread(extract: Path) -> bool:
    """Whether the saved SolidWorks extract records a model file it could not read."""
    try:
        man = (json.loads(extract.read_text(encoding="utf-8")) or {}).get("_manifest") or {}
        return bool(int(man.get("files_failed") or 0) or man.get("errors"))
    except Exception:                                                # noqa: BLE001
        return False


def _needs_model_reader(job_folder: Any) -> bool:
    try:
        folder = Path(str(job_folder or ""))
        if not str(job_folder or "").strip() or not folder.is_dir():
            return False
        newest_model = 0.0
        for path in list(folder.glob("*")) + list(folder.glob("*/*")):
            if path.is_file() and path.suffix.lower() in _MODEL_SUFFIXES:
                newest_model = max(newest_model, path.stat().st_mtime)
        if not newest_model and not (folder / _MODEL_POINTER).is_file():
            return False
        extract = folder / _EXTRACT_NAME
        if extract.is_file() and newest_model and extract.stat().st_mtime >= newest_model:
            # An extract that failed on a file is not finished: the run needs a machine that
            # can read the models again (6364-01 and 12674-02-GA, 12 Nov 2026).
            return _extract_left_files_unread(extract)
        return True
    except OSError:
        return False


def _active_run_for(client: str, drawing: str) -> Optional[Run]:
    """A run of THIS job that has not finished — queued or running.

    STAGING MADE A SECOND RUN OF THE SAME JOB DESTRUCTIVE, AND NOTHING SAID SO.

    The staged folder is one per client and job, and it is CLEARED before it is filled so a
    re-run cannot inherit a drawing that was taken off the list. That is right for a re-run
    that happens after the first has finished, and it is the whole reason staging exists.

    But staging happens the moment Run is pressed, not when the run is claimed. So pressing
    Run again while the first is still working deletes the folder the ENGINE IS READING, and
    fills it with a different set of drawings. The first estimate then prices some mixture of
    the two packs, or fails on a file that vanished under it, and the sheet it produces looks
    entirely ordinary. This is the only way in the service to corrupt a run that was going
    perfectly well.

    Queueing a DIFFERENT job behind this one is fine and stays fine -- a hundred-drawing
    enquiry is a hundred different job folders. It is only the same client and the same
    drawing that collide, because they are the same folder.

    AND "THE SAME FOLDER" IS A FILESYSTEM QUESTION, NOT A STRING ONE.
    #
    This compared client and drawing exactly, and the folder these name is on Windows, where
    paths are case-insensitive. So "Fanatics" and "fanatics" are ONE folder and were TWO jobs:
    the guard saw a different client, let the second run through, and staging cleared the
    folder the first run was reading. Every word of the paragraph above then applies, reached
    by nothing more than typing the customer's name differently the second time -- which is
    exactly what happens when a job is re-queued an hour later by somebody else.

    Compared case-insensitively, and trimmed, because that is how the filesystem will read
    them. Erring towards refusing a run is the safe direction: the cost of a false match is a
    message telling you to wait, and the cost of a miss is a corrupted estimate that looks
    entirely ordinary.
    """
    for run in _RUNS.values():
        if run.status in {"queued", "running"} \
                and _same_job_key(run.client, client) \
                and _same_job_key(run.drawing_number, drawing):
            return run
    return None


def _same_job_key(a: Any, b: Any) -> bool:
    """Whether two client or drawing names would land in the same staged folder."""
    return str(a or "").strip().casefold() == str(b or "").strip().casefold()


# ── request models ───────────────────────────────────────────────────────────
def _run_log_drop_off(run: "Run", folder: Any, client: str, drawing: str, title: str,
                      sources: List[str],
                      left_out: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Keep the staged pack in the drop-off folder and say so (pack_dropoff.py). Never raises."""
    import pack_dropoff
    result: Dict[str, Any] = {"saved": False, "why": "not attempted"}
    try:
        where: Dict[str, str] = {}
        for src in sources:
            sp = Path(str(src))
            try:
                found = [sp] if sp.is_file() else [x for x in sp.iterdir() if x.is_file()]
            except OSError:
                found = []
            for x in found:
                where.setdefault(x.name.lower(), str(x))
        try:
            if str(_REPO_ROOT / "src") not in sys.path:
                sys.path.insert(0, str(_REPO_ROOT / "src"))
            from pack_resolver import revision_from_name as _rev
        except Exception:                                                # noqa: BLE001
            _rev = None
        result = pack_dropoff.save(folder, client, drawing, _REPO_ROOT, run_id=run.run_id,
                                   title=title, sources=where, revision_of=_rev, safe=safe_segment,
                                   left_out=left_out)
        line = pack_dropoff.said(result)
        if line:
            run.line(("Drop-off  " if result.get("saved") else "") + line)
        # THE LINK THE E-MAIL AND THE FILED NOTE WILL CARRY, to this version of the pack and
        # no later one. Made here, where the pack is kept, for every way a job is queued.
        try:
            run.pack_token = pack_link.make(run.run_id, client, drawing, result)
            if run.pack_token:
                run.line(f"Pack link for this run (version {result.get('version')}): "
                         f"{pack_link.url_for(run.pack_token)}")
        except OSError as _pexc:
            run.line(f"WARNING: the link to this run's pack could not be recorded ({_pexc}).")
        note = Path(str(folder)) / pack_dropoff.RESULT_NOTE
        if line:
            note.write_text(json.dumps(dict(result, said=line), indent=1), encoding="utf-8")
        elif note.exists():
            note.unlink()
    except Exception as exc:                                             # noqa: BLE001
        print(f"[drop-off] {drawing}: {type(exc).__name__}: {exc}", flush=True)
    return result


class EstimateRequest(BaseModel):
    client: str
    drawing_number: str
    units: int
    # WHERE THE JOB CAME FROM (JG, 11 Nov 2026: "the grid runner views also need to pick up all
    # jobs running through any part of the estimator"): "self_running", "tti", or empty for the
    # estimating page. Shown on Grid Control beside the job.
    source: str = ""
    # THE QUANTITIES THE ESTIMATE IS ALSO WANTED AT. The estimate is RUN at `units`; these
    # are recalculated from the finished workbook, which is what an estimator does by hand.
    # Empty means one sheet, exactly as before.
    quantity_breaks: List[int] = []
    job_folder: Optional[str] = None
    files: List[str] = []
    # WHAT THE PACK RESOLVER FOUND FOR THIS JOB (12 Nov 2026), filed beside the staged drawings
    # as pack_manifest.json so the covering note can name what the pack lacks. Absent for a
    # job nobody resolved a pack for; then no file is left from an earlier run either.
    pack_manifest: Optional[Dict[str, Any]] = None
    # WHAT THE JOB IS CALLED, for the drop-off folder's name: "<drawing> - <title>".
    job_title: Optional[str] = None
    source_row: Optional[int] = None         # the tracker row the job came from, for the wall
    output_root: Optional[str] = None
    deliverables: bool = True
    # THE MANUAL ESTIMATE, ATTACHED UP FRONT. Optional, and a path on the share rather than an
    # upload, because the runner executes on a different machine from this service and a temp
    # file here would not exist there. Given, the runner passes it to main.py as
    # --parity-workbook and the parity bundle lands with the rest of the deliverables — which is
    # the only way the comparison gets made at the moment somebody is actually looking at
    # the job, rather than never.
    manual_workbook: Optional[str] = None
    # OR COMPARE WITH THE MANUAL ESTIMATE WHEN THIS FINISHES (D-621): the runner finds it by job
    # number under Manual Estimates, and compares only when the choice is clear; otherwise the
    # run's log says so and the parity card offers the candidates.
    compare_with_manual: bool = False
    # THE SAME THREE WORDS THE BATCH ENDPOINT ALREADY VALIDATES. "both" and "engine" are the
    # normal run and behave identically here -- this endpoint has always produced a full
    # estimate and still does. "llm" is the new one: read the pack with the vision model
    # alone, which is a MEASUREMENT of the model and not an estimate.
    #
    # A pack of one PDF is a pack, so this covers a single drawing and a whole folder with
    # no branching. That is why it belongs here rather than on the batch endpoint, which has
    # to keep treating every file as a separate enquiry.
    method: str = "both"
    # A PRE-RUN: BOMs and Routes only, stopped before the workbook (run modes). Any method.
    bom_routes_only: bool = False
    # ASK THE MODEL AGAIN, rather than replaying what it said about this pack last time.
    # Only meaningful alongside an LLM read; harmless and ignored on an ordinary estimate,
    # which has three other readers and does not want its one reproducible source moving.
    fresh_read: bool = False
    # THE ENQUIRY BRIEF (D-360). Free text typed for an LLM-only run — "600 x 600 x 1200mm
    # bump bin with lid, 1800mm back panel, plywood with print, 350 off" — filed into the job
    # folder as ENQUIRY_BRIEF.txt and read by the concept read as stated facts. Filed on every
    # method (D-598y): an estimate whose drawings no reader can read falls back to that read,
    # and a measured pack's drawings stay its facts, the brief set aside on the book.
    enquiry_brief: Optional[str] = None
    concept_document: bool = False
    # REFERENCE / STANDARDS DOCUMENTS (D-474). File names among the submitted files that the
    # estimator declares to be the customer's standards or requirements manual, not the
    # product — Boots' 101-page in-store equipment manual illustrates example fixtures and
    # test rigs that must never become BOM parts. Filed as REFERENCE_DOCUMENTS.json beside
    # the pack; the concept read sends their words under the standards section and renders
    # none of their pages as the product.
    reference_documents: Optional[List[str]] = None
    # WHO TO SEND THE FINISHED ESTIMATE TO. One or more addresses, however they were typed —
    # commas, semicolons, newlines. Absent or empty means send to nobody, which is what a
    # test run wants and what an API caller that has never heard of this field gets.
    email_to: Optional[str] = None
    # The customer quote is the one deliverable written to be read by a customer, and on a
    # provisional estimate it looks exactly like a quotation for a figure nobody has stood
    # behind. Withheld unless asked for.
    email_quote: bool = False
    # THE ESTIMATOR'S MATERIAL CONFIRMATION, from the pre-run step (D-313). None means the
    # step was not used and the run is exactly as it was before it existed. The answers are
    # checked against the pack BEFORE staging and written into the staged folder as the job's
    # answers file — src/material_confirmation.build_answers, never a price.
    material_answers: Optional[Dict[str, Any]] = None
    # THE CUSTOMER'S CHANGES SINCE THE DRAWINGS (D-507), ticked on the page. None means the box
    # was not used. Checked before staging and written into the staged folder as
    # `<drawing>_customer_changes.json` — src/customer_changes.build_changes_file, never a price.
    customer_changes: Optional[Dict[str, Any]] = None
    # THE MEMBER SCHEDULE, CHECKED AGAINST THE DRAWING (D-535). LLM read only. None: whatever is
    # on file for the job stands (and the log says which). {"set_aside": true}: the schedule on
    # file is renamed, so the model reads the drawing again. Otherwise the panel's table,
    # checked before staging by src/accepted_construction.build_file and filed beside the pack
    # as `<drawing>_construction.json` — priced in place of the model's read. Never a price.
    construction: Optional[Dict[str, Any]] = None
    # THE DELIVERY DECLARATION (D-524): {"requested": bool, "postcode": "LE19 ..."} from the
    # Run form's checkbox and postcode box. None means the form predates the field or the
    # caller never heard of it — the run costs exactly as before. Written into the staged
    # folder as DELIVERY_DECLARED.json (the concept-marker pattern: reset every run); the
    # engine's DELIVERY line honours it, and the postcode is what the per-mile delivery
    # calculator will price from when it lands.
    delivery: Optional[Dict[str, Any]] = None
    # SET ONLY BY THE PARTNER ENDPOINT (D-529). The estimating page never sends it, so its runs
    # are exactly as they were; a partner run reports its stage and where its time went.
    partner_api: bool = False


class RecipientsRequest(BaseModel):
    recipients: str = ""


class ReleaseRequest(BaseModel):
    """What an estimator records when they release a quotation.

    `folder` and `stem` identify the estimate on the share; `unit_gbp` is the figure being
    authorised, which the record keeps so a later re-run at a different price cannot go out
    on this signature.
    """
    folder: str
    stem: str
    authorised_by: str = ""
    unit_gbp: Optional[float] = None
    unit_cell: str = ""
    commercial_inputs: Dict[str, Any] = {}


class SendRequest(BaseModel):
    recipients: str = ""
    # Which of the run's OWN deliverables to attach. Empty means all of them except the
    # customer quote, which is the same rule the automatic send follows.
    files: List[str] = []


# ── RUN MODES: ONE PER RUN, CHOSEN ON THE PAGE ────────────────────────────────────────
# "both"/"engine" a full estimate; "llm" the vision read alone; "deterministic" the drawing reader
# alone (D-753); "targeted" the drawing reader first and the model asked only about the gaps
# (SCRUM-194 requirement 3); "solidworks" and "docmgr" the pack's models read by one reader.
READER_MODE_FLAG = {"targeted": "--targeted", "solidworks": "--solidworks-only",
                    "docmgr": "--docmgr-only"}
READER_MODE_SAYS = {
    "targeted": "TARGETED: the drawing reader runs first; the whole-pack model read, the vision "
                "BOM reader, the page vision pass and the DXF interpretation are OFF, and the model "
                "is asked one question per gap on that part's own pages. Every ask is on the record.",
    "solidworks": "SOLIDWORKS-ONLY: the pack's models are read by the SolidWorks analyser alone; no "
                  "language model reads the drawings. A measurement of what the models give, not "
                  "an estimate to quote.",
    "docmgr": "DOCUMENT-MANAGER-ONLY: the pack's models are read by the SolidWorks Document Manager "
              "alone; no language model reads the drawings and the COM analyser is not driven. A "
              "measurement, not an estimate to quote.",
}
RUN_METHODS = {"both", "llm", "engine", "deterministic"} | set(READER_MODE_FLAG)
BATCH_METHODS = {"both", "llm", "engine", "deterministic", "targeted"}


class BatchRequest(BaseModel):
    """A hundred drawings that are a hundred enquiries, not one pack."""
    client: str
    units: int
    quantity_breaks: List[int] = []
    files: List[str] = []
    output_root: Optional[str] = None
    # "both" runs the fast LLM read AND queues the full estimate. "llm" scans only, which is
    # the only method that finishes a hundred drawings the same day. "engine" is the full
    # estimate alone. Default both, because the point of two methods is the comparison.
    method: str = "both"


class ClaimRequest(BaseModel):
    runner_id: str
    hostname: str = ""
    # WHICH PROCESS IS ASKING, AND ON WHICH BUILD. Both default to "" because a runner
    # that predates this says neither, and the service must then report that it does not
    # know rather than inventing a confident answer about a machine it cannot see.
    process: str = ""
    build: str = ""
    # THE JOB TYPES IT CAN RUN BESIDES AN ESTIMATE (D-640); empty for a runner that predates
    # them, which is then never handed one.
    capabilities: List[str] = []
    # WHAT ITS MACHINE IS USING (D-743); absent from a runner that predates it.
    compute: Optional[Dict[str, Any]] = None
    # ITS LAST COMPUTE CHECK (slot 2 or more); absent from a runner that predates it.
    gate: Optional[Dict[str, Any]] = None


def _note_held(runner: "Runner", reason: str, now: float) -> None:
    """Why this runner was handed nothing although work is queued (JG, 11 Nov 2026: "there is
    only one grid runner working despite the second one being queued. why is it not picked
    up"). The reason went back to the runner's own log and nowhere a person looks; Grid Control
    now shows it on the runner's tile."""
    queued = sum(1 for r in _RUNS.values() if r.status == "queued")
    runner.held = {"reason": str(reason or "")[:300], "at": now, "queued": queued} if queued else {}


def _note_gate(runner: "Runner", gate: Any, now: float) -> None:
    if not isinstance(gate, dict) or not gate:
        return
    try:
        runner.gate = {"slot": int(gate.get("slot") or 1), "ok": bool(gate.get("ok")),
                       "measured": str(gate.get("measured") or "")[:300],
                       "at": float(gate.get("at") or now), "received_at": now,
                       # WHAT HELD THE SLOT (JG, 30 Nov 2026): "compute" or "share", so the Wall
                       # says a share that is not answering as that, not as a memory check.
                       "kind": str(gate.get("kind") or "compute")[:20]}
    except (TypeError, ValueError):
        return


class ProgressRequest(BaseModel):
    runner_id: str
    process: str = ""
    lines: List[str] = []
    compute: Optional[Dict[str, Any]] = None


# ── WHAT EACH MACHINE IS USING (D-743) ───────────────────────────────────────────────────
# JG, 7 Nov 2026: "a graphical representation of the compute resources available on the
# laptop ... what compute resource each job is taking and it updates dynamically and the
# remaining compute is also available. we can then add the server downstairs and the new
# machine." The runner measures; the service keeps only numbers it recognises, rounded, so a
# runner can never fill the wall with anything but figures.
_COMPUTE_NUMBERS = ("at", "cpu_pct", "threads", "cores", "mem_total_gb", "mem_used_gb",
                    "mem_free_gb", "disk_free_gb", "disk_total_gb")
# FIFTEEN MINUTES OF READINGS, BY TIME (D-746). It was 180 points of whatever arrived at least
# 4 s apart: a reading re-sent by the next post counted again, so the "15 MIN" line could span
# 12 minutes or 45. Now one point per new reading (its own "at"), and only the last 900 s.
_COMPUTE_WINDOW_S = 900.0
_COMPUTE_HISTORY = 500          # a cap only: 900 s at the runner's shortest 2 s sample is 450


def _num_or_none(v: Any) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    f = float(v)
    return round(f, 2) if f == f and abs(f) < 1e12 else None


def _clean_compute(sample: Any) -> Dict[str, Any]:
    if not isinstance(sample, dict):
        return {}
    out: Dict[str, Any] = {k: _num_or_none(sample.get(k)) for k in _COMPUTE_NUMBERS}
    out = {k: v for k, v in out.items() if v is not None}
    for k in ("host", "by", "disk", "error"):
        if sample.get(k) is not None:
            out[k] = str(sample[k])[:120]

    def uses(block: Any, limit: int) -> Dict[str, Dict[str, float]]:
        kept: Dict[str, Dict[str, float]] = {}
        for name, use in list((block or {}).items())[:limit] if isinstance(block, dict) else []:
            if isinstance(use, dict):
                kept[str(name)[:64]] = {k: v for k, v in (
                    (k, _num_or_none(use.get(k))) for k in ("cpu_pct", "mem_gb", "count", "procs"))
                    if v is not None}
        return kept
    out["apps"] = uses(sample.get("apps"), 8)
    out["jobs"] = uses(sample.get("jobs"), 8)
    return out


def _note_compute(runner: "Runner", sample: Any, now: float) -> None:
    clean = _clean_compute(sample)
    if not clean:
        return
    before = (runner.compute or {}).get("at")
    clean["received_at"] = now
    runner.compute = clean
    hist = runner.compute_history
    at = clean.get("at")
    new = (at != before) if at is not None else (not hist or now - hist[-1][0] >= 4.0)
    if new:
        total, used = clean.get("mem_total_gb"), clean.get("mem_used_gb")
        hist.append([round(now, 1), clean.get("cpu_pct"),
                     round(100.0 * used / total, 1) if total and used is not None else None])
    while hist and now - hist[0][0] > _COMPUTE_WINDOW_S:
        hist.pop(0)
    del hist[:-_COMPUTE_HISTORY]


class CompleteRequest(BaseModel):
    runner_id: str
    status: str                              # done | error
    error: str = ""
    local_first_delivery: bool = False
    recover_expired_run: bool = False
    lines: List[str] = []
    deliverables: List[Dict[str, str]] = []
    # THE ENGINE'S OWN ANSWER, so the page can put it beside the LLM's. Reported by the
    # runner because the runner is the machine that has the summary JSON; this service has
    # never read an estimate and is not about to start.
    unit_cost_gbp: Optional[float] = None
    # AND AT EVERY QUANTITY ASKED FOR (D-610).
    quantity_prices: List[Dict[str, Any]] = []


# ══ THE RUNNER'S ENDPOINTS ═══════════════════════════════════════════════════
# DECLARED BEFORE /{run_id}. FastAPI matches in declaration order, and a path
# parameter will happily swallow "runner" as a run id if given the chance.

# THE OTHER PORTAL ON THIS MACHINE (D-369). 30 Sep 2026: the laptop had services on 8071 and
# 8072 at once, each with its own queue and its own idea of which runner was connected. A job
# started on one was invisible to the other; the page on each looked healthy. The ports asked
# are the house convention, overridable by SDI_LOCAL_SERVICE_PORTS, and the answer is cached
# so the page's 15-second poll does not probe on every call.
_LOCAL_PROBE: Dict[str, Any] = {"at": 0.0, "for": None, "found": []}


def _other_local_services(own_port: Optional[int]) -> List[Dict[str, Any]]:
    import urllib.request
    now = time.time()
    if _LOCAL_PROBE["for"] == own_port and now - _LOCAL_PROBE["at"] < 60:
        return list(_LOCAL_PROBE["found"])
    ports = [p.strip() for p in os.getenv("SDI_LOCAL_SERVICE_PORTS", "8071,8072").split(",")]
    found: List[Dict[str, Any]] = []
    for port in ports:
        if not port.isdigit() or int(port) == (own_port or -1):
            continue
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/estimating", timeout=1) as resp:
                found.append({"port": int(port),
                              "commit": resp.headers.get("X-SDI-Commit") or ""})
        except Exception:                                            # noqa: BLE001
            continue
    _LOCAL_PROBE.update({"at": now, "for": own_port, "found": found})
    return list(found)


@router.get("/runners")
def runners(request: Request = None, x_sdi_key: Optional[str] = Header(default=None)):
    """Who is checked in. The page asks this so it can say "no runner is
    connected" instead of queueing work that nobody will ever pick up."""
    _check_key(x_sdi_key)
    with _LOCK:
        _expire_dead_claims()
        listed = [r.as_json() for r in sorted(_RUNNERS.values(),
                                              key=lambda r: r.last_seen, reverse=True)]
        # WHAT IT IS BUSY WITH, not merely that it holds a run id. The page has to be able
        # to say "busy — 11650-00 for Boots, 67s in" in the same words the 409 uses when it
        # refuses a second estimate, or the two disagree about one fact and the operator is
        # left to guess which is right.
        for entry in listed:
            run = _RUNS.get(entry.get("run_id") or "")
            entry["running"] = None if run is None or run.status != "running" else {
                "run_id": run.run_id,
                "drawing_number": run.drawing_number, "client": run.client,
                "seconds": round(time.time() - (run.started_at or time.time())),
            }
        online = [r for r in listed if r["online"]]
        queued = sum(1 for run in _RUNS.values() if run.status == "queued")
    # NAMED AT THE TOP LEVEL, so the page does not have to walk the list to find out that
    # its one green tick is two processes fighting over one SOLIDWORKS seat.
    try:
        _own = int(request.url.port) if request is not None and request.url.port else None
    except Exception:                                                # noqa: BLE001
        _own = None
    import sys as _sys_c
    return {"other_local_services": _other_local_services(_own),
            # THIS SERVICE'S BUILD, so the page can say when the other one differs.
            "service_commit": str(getattr(_sys_c.modules.get("app"), "SDI_COMMIT", "") or ""),
            "runners": listed, "online": len(online), "queued": queued,
            "busy": sum(1 for r in online if r.get("running")),
            # HOW MANY THE SERVICE MAY RUN AT ONCE (D-732), so the page can say a second or
            # third window is off, not merely empty.
            "max_runs": _max_concurrent_runs(),
            "conflicts": [r["runner_id"] for r in online if r.get("conflict")]}


# ── THE WALL MONITOR (D-737) ─────────────────────────────────────────────────────────────
# JG, 7 Nov 2026: a full-screen page for the wall, live runs with red / amber / green, the
# fleet of machines, and KPIs on run times and activity. One read of everything the service
# holds, worked out by estimate_wall (pure, tested); the page only draws it.

# ── NEW DRAWING PACKS ON THE DESIGN SHARE (design sweep) ─────────────────────────────────
# src/design_sweep.py runs hourly on the estimating machine (which holds the share rights) and
# posts its report here; the control panel shows the candidates and lets them be dismissed.
def _design_sweep_file() -> Path:
    return estimate_email.state_dir() / "design_sweep.json"


def design_sweep_for_wall() -> Dict[str, Any]:
    """The last sweep's report, dismissed candidates removed, with its age."""
    try:
        data = json.loads(_design_sweep_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"state": "never", "candidates": [],
                "why": "no sweep has reported: start the design sweep on the estimating machine "
                       "(tools/start/install-design-sweep-task.ps1)"}
    rep = dict(data.get("report") or {})
    gone = set(data.get("dismissed") or [])
    # THE FILE LISTS STAY HERE (JG, 10 Nov 2026): Grid Control refreshes every 4 s, so each
    # candidate carries only how many files were listed; "files" asks for one list.
    rep["candidates"] = [{**{k: v for k, v in c.items() if k != "listing"},
                          "listed": len(((c.get("listing") or {}).get("files")) or [])}
                         for c in (rep.get("candidates") or []) if c.get("folder") not in gone]
    # ONE LINE PER JOB (12 Nov 2026): a job's line goes when every one of its folders is dismissed.
    _jobs = []
    for j in rep.get("jobs") or []:
        left = [f for f in (j.get("folders") or []) if f.get("folder") not in gone]
        if left:
            _jobs.append(dict(j, folders=left))
    rep["jobs"] = _jobs
    rep["dismissed"] = len(gone)
    rep["received_at"] = data.get("received_at")
    try:
        age = time.time() - float(data.get("received_ts") or 0)
        rep["age_s"] = int(age)
        every = float(rep.get("every_minutes") or 60) * 60
        rep["state"] = "late" if age > 2.5 * every else "ok"
    except (TypeError, ValueError):
        rep["state"] = "ok"
    return rep


@router.get("/design-sweep/files")
def design_sweep_files(folder: str, x_sdi_key: Optional[str] = Header(default=None)):
    """The files the last sweep listed in one candidate pack, for Grid Control's file view."""
    _check_key(x_sdi_key)
    try:
        data = json.loads(_design_sweep_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise HTTPException(404, "No sweep has reported yet.")
    for c in (data.get("report") or {}).get("candidates") or []:
        if c.get("folder") == folder:
            return {"folder": folder, "client": c.get("client"), "name": c.get("name"),
                    **(c.get("listing") or {"files": [], "more": 0})}
    raise HTTPException(404, "That folder is not a candidate in the last sweep.")


@router.post("/design-sweep/report")
def design_sweep_report(report: Dict[str, Any], x_sdi_key: Optional[str] = Header(default=None)):
    """The sweep's report, kept as sent; the dismissals made on the panel are kept beside it."""
    _check_key(x_sdi_key)
    f = _design_sweep_file()
    try:
        old = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"report": report or {}, "dismissed": list(old.get("dismissed") or []),
                             "received_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                             "received_ts": time.time()}, indent=1), encoding="utf-8")
    return {"ok": True, "candidates": len((report or {}).get("candidates") or [])}


@router.get("/design-sweep")
def design_sweep_get(x_sdi_key: Optional[str] = Header(default=None)):
    _check_key(x_sdi_key)
    return design_sweep_for_wall()


class DesignSweepDismiss(BaseModel):
    folder: str


@router.post("/design-sweep/dismiss")
def design_sweep_dismiss(req: DesignSweepDismiss, x_sdi_key: Optional[str] = Header(default=None)):
    """Taken off the candidate list: discussed, not a job, or already in hand."""
    _check_key(x_sdi_key)
    f = _design_sweep_file()
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise HTTPException(404, "No sweep has reported yet.")
    gone = list(data.get("dismissed") or [])
    if req.folder not in gone:
        gone.append(req.folder)
    data["dismissed"] = gone[-5000:]
    f.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return design_sweep_for_wall()


# ── PARITY: ONE COMPARISON IN DETAIL, AND RE-ESTIMATE THEN COMPARE (control panel) ─────
@router.get("/parity/detail")
def parity_detail(folder: str, x_sdi_key: Optional[str] = Header(default=None)):
    """One filed comparison's own index (parity_index.json): its headline, the quantity note,
    how the two sheets were matched, every cost / selling / commercial line AI against manual,
    the differences, and links to the files filed with it. Only folders under the parity root."""
    _check_key(x_sdi_key)
    root = Path(_parity_env()["SDI_PARITY_ROOT"]).resolve()
    try:
        target = Path(folder).resolve()
        target.relative_to(root)
    except (ValueError, OSError):
        raise HTTPException(403, "That folder is not a comparison under the parity root.")
    idx = target / "parity_index.json"
    try:
        data = json.loads(idx.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise HTTPException(404, f"No parity_index.json in {target.name}.")
    data.setdefault("folder", str(target))
    return _report_links(data)


class ParityRerunRequest(BaseModel):
    jobs: List[str]
    client: str = ""
    method: str = "both"


@router.post("/parity/rerun")
def parity_rerun(req: ParityRerunRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """RE-ESTIMATE, THEN COMPARE. For each job: its newest AI run in AISheets gives the pack,
    the client, the drawing and the quantities; the pack's drawings are copied out of the staged
    folder (staging clears that folder, so it is never its own source), and a fresh estimate is
    queued on the current build with compare-with-manual on. Each comparison is filed by the
    runner when its estimate finishes and lands in the parity list like any other."""
    _caller = _check_key(x_sdi_key)
    jobs = [j.strip() for j in (req.jobs or []) if str(j or "").strip()][:50]
    if not jobs:
        raise HTTPException(400, "Name at least one job number.")
    method = str(req.method or "both").strip().lower()
    if method not in RUN_METHODS:
        raise HTTPException(400, f"Unknown method {req.method!r}.")
    out: List[Dict[str, Any]] = []
    for job in jobs:
        try:
            # The same finder as Parity by job number, run as the engine's own CLI.
            runs = _parity_job(["find", job[:80]] + (["--client", req.client[:80]] if req.client else []),
                               timeout=120).get("ai") or []
        except HTTPException as exc:
            out.append({"job": job, "queued": False, "why": f"AISheets could not be read: {exc.detail}"})
            continue
        if not runs:
            out.append({"job": job, "queued": False,
                        "why": "no AI estimate of this job is filed, so there is no pack to re-run from"})
            continue
        last = runs[0]
        try:
            rec = json.loads(Path(last.get("record") or last["summary"]).read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError):
            rec = {}
        staged = [Path(str(x)) for x in (rec.get("staged_inputs") or []) if str(x or "").strip()]
        staged = [x for x in staged if x.is_file()]
        if not staged:
            out.append({"job": job, "queued": False,
                        "why": "its last run's record names no drawing that is still there"})
            continue
        import shutil
        # HELD UNDER THE STAGING SHARE: start() reads only folders inside SDI_FILE_ROOTS, which
        # the staging root is in; this service's own state folder is not.
        hold = _held_dir("parity_rerun") / f"{re.sub(r'[^0-9A-Za-z-]', '', job)[:40]}_{uuid.uuid4().hex[:6]}"
        hold.mkdir(parents=True, exist_ok=True)
        files = []
        for f in staged:
            dest = hold / f.name
            shutil.copy2(f, dest)
            files.append(str(dest))
        breaks = sorted({int(r.get("quantity")) for r in ((rec.get("quantity_sweep") or {}).get("rows") or [])
                         if isinstance(r, dict) and str(r.get("quantity") or "").isdigit()})
        units = int(last.get("units") or (breaks[0] if breaks else 1))
        ereq = EstimateRequest(client=last["client"], drawing_number=last["drawing"], units=units,
                               quantity_breaks=[q for q in breaks if q != units],
                               files=files, method=method, compare_with_manual=True,
                               enquiry_brief=str(rec.get("enquiry_brief") or ""))
        try:
            started = start(ereq, x_sdi_key=x_sdi_key)
        except HTTPException as exc:
            out.append({"job": job, "queued": False, "why": str(exc.detail)})
            continue
        out.append({"job": job, "queued": True, "run_id": (started or {}).get("run_id"),
                    "client": last["client"], "drawing": last["drawing"], "units": units,
                    "breaks": breaks, "from_run": last.get("run_folder")})
    return {"requested_by": _caller, "results": out,
            "queued": sum(1 for r in out if r.get("queued")),
            "note": "each comparison is filed when its estimate finishes; it appears under Parity runs"}


# ── TTI PRICER (JG, 9 Nov 2026) ──────────────────────────────────────────────────────────
# src/tti_pricer.py prices each row of a TTI tracker sheet: the drawings found under the design
# and prototype areas get a full estimate, a row with none gets an LLM estimate from its notes and
# thumbnails, and each unit cost is written to the sheet's AICost column. Started here, in the
# background, against this service; its status file is read back by the page.
_TTI_TASKS: Dict[str, Dict[str, Any]] = {}


class TTIRequest(BaseModel):
    sheet: str
    rows: str = ""
    method: str = "both"
    dry_run: bool = True
    sheet_name: str = ""
    at_once: int = 2
    drawings_only: bool = True
    next: int = 0                # the next N rows not yet run, in sheet order
    from_row: int = 0
    drawings: str = ""           # only these drawing numbers
    run_again: bool = False      # a new estimate for named rows that already finished


# THE ROWS THE BATCH ITSELF ACCEPTS (15 Nov 2026): a row, a range, a list, or a mix
# ("134,137", "5-12", "10, 114, 134-137"). The route allowed a single range only, so the page
# could not name the approved rows, and a range takes in every held row between its ends.
_TTI_ROWS = re.compile(r"\s*\d+(\s*-\s*\d+)?(\s*[,;]\s*\d+(\s*-\s*\d+)?)*\s*")
TTI_AT_ONCE_MAX = 2


def _tti_lock_file() -> Path:
    return estimate_email.state_dir() / "tti" / "batch.lock"


def _tti_batch_args(sheet: Path, method: str, server: str, status: Path, rows: str = "",
                    sheet_name: str = "", dry_run: bool = False, at_once: int = 2,
                    drawings_only: bool = True, next_n: int = 0, from_row: int = 0,
                    drawings: str = "", run_again: bool = False) -> List[str]:
    """The batch's command line, the same for the sheet button and the changes button: the rows
    named exactly, two estimates open at most (one per Grid Runner), and only rows that carry a
    drawing number priced; the rest are listed, never estimated from their notes unasked."""
    args = [_ENGINE_PYTHON, str(_REPO_ROOT / "src" / "tti_pricer.py"), "--sheet", str(sheet),
            "--method", method, "--server", server, "--status-file", str(status),
            "--at-once", str(max(1, min(TTI_AT_ONCE_MAX, int(at_once or 1))))]
    if drawings_only:
        args.append("--drawings-only")
    if rows:
        args += ["--rows", re.sub(r"\s+", "", rows.replace(";", ","))]
    if sheet_name:
        args += ["--sheet-name", sheet_name]
    if dry_run:
        args.append("--dry-run")
    if next_n:
        args += ["--next", str(int(next_n))]
        if from_row:
            args += ["--from-row", str(int(from_row))]
    if drawings:
        args += ["--drawings", re.sub(r"\s*[,;]\s*", ",", drawings.strip())]
    if run_again:
        args.append("--run-again")
    return args


def _tti_spawn(args: List[str], status: Path, key: Optional[str], writes: bool, tid: str) -> int:
    """Start the batch; returns its process id. ONE WRITER: a batch that writes is refused (409)
    while another that writes is still alive, whichever button or service started it. A dry run
    writes nothing and is never refused."""
    import tti_batch_lock
    if writes:
        held = tti_batch_lock.holder(_tti_lock_file())
        if held:
            raise HTTPException(409, f"A tracker batch is already running (task {held.get('task_id')}). "
                                     f"Wait for it to finish; nothing was started.")
    status.parent.mkdir(parents=True, exist_ok=True)
    status.write_text(json.dumps({"state": "starting", "rows": []}), encoding="utf-8")
    env = dict(os.environ)
    if key:
        env["SDI_API_KEY"] = key
    # The drawings and thumbnails each row is priced from are copied where start() may read them.
    if not env.get("SDI_TTI_INPUTS", "").strip():
        env["SDI_TTI_INPUTS"] = str(_held_dir("tti"))
    log = status.with_suffix(".log")
    with open(log, "w", encoding="utf-8") as fh:
        proc = subprocess.Popen(args, stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=str(_REPO_ROOT))
    _TTI_PROCS[tid] = proc                 # kept so the finished child is reaped, not left a zombie
    if writes:
        try:
            tti_batch_lock.claim(_tti_lock_file(), tid, proc.pid)
        except tti_batch_lock.Busy as exc:
            proc.terminate()               # another service claimed it in the same moment
            raise HTTPException(409, str(exc)) from None
    return proc.pid


_TTI_PROCS: Dict[str, Any] = {}


def _tti_status_file(tid: str) -> Path:
    return estimate_email.state_dir() / "tti" / f"{tid}.json"


def _tti_reports(limit: int = 4) -> List[Dict[str, Any]]:
    """The newest TTI batch reports: those this service started, and the laptop's own command-line
    batch (output/tti/last_tti_run.json)."""
    files = [p for p in (estimate_email.state_dir() / "tti").glob("*.json")] \
        if (estimate_email.state_dir() / "tti").is_dir() else []
    own = _REPO_ROOT / "output" / "tti" / "last_tti_run.json"
    if own.is_file():
        files.append(own)
    out: List[Dict[str, Any]] = []
    for p in sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return out


class PackFindRequest(BaseModel):
    drawing: str
    client: str = ""
    store: bool = False


@router.post("/pack/find")
def pack_find(req: PackFindRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """THE DRAWING PACK FOR A DRAWING NUMBER (SCRUM-199/203), through the one shared resolver the
    tracker pricer and Self-Running use: candidates from the design share's drawing index, the GA
    proved by its own text, the members, revisions and status, and why. store=True also keeps it
    in Live Enquiry\\<client>\\<drawing> (re-used if unchanged, a new version if changed) and
    returns the kept copies, which is what the run is then given. Run as the engine's own CLI, so
    this service never imports the engine."""
    _check_key(x_sdi_key)
    _engine_ready()
    drawing = str(req.drawing or "").strip()
    client = str(req.client or "").strip()
    if not re.fullmatch(r"[\w .\-]{3,80}", drawing):
        raise HTTPException(400, "Type the drawing number, e.g. 11896-01-00-GA.")
    if client and not re.fullmatch(r"[\w .&'\-]{1,80}", client):
        raise HTTPException(400, "That client name has characters a folder cannot hold.")
    args = [_ENGINE_PYTHON, str(_REPO_ROOT / "src" / "pack_resolver.py"), "--drawing", drawing,
            "--client", client, "--json"] + (["--store"] if req.store else [])
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=900, cwd=str(_REPO_ROOT))
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Finding the pack took longer than 15 minutes; is the drawing index built?")
    try:
        data = json.loads(proc.stdout or "{}")
    except ValueError:
        data = {}
    if proc.returncode not in (0, 2) or not data:
        raise HTTPException(502, "The pack resolver did not answer: " + (proc.stderr or proc.stdout or "")[-600:])
    if data.get("stored_files"):
        data["usable_files"] = [f for f in data["stored_files"] if _within_a_root(f)]
        if len(data["usable_files"]) < len(data["stored_files"]):
            data["usable_note"] = ("The pack was kept outside the shares this service may read; add its "
                                   "folder to SDI_FILE_ROOTS.")
    return data


def _held_dir(kind: str) -> Path:
    """Inputs this service gathers for a run it starts itself (a parity re-estimate, a TTI row):
    under the staging share, so start() may read them, and never in a client/job folder that
    staging clears. `_held` is never a client name."""
    root = staging.staging_root()
    if not str(root):
        raise HTTPException(503, "No staging folder is configured (SDI_STAGING_ROOT), so there is "
                                 "nowhere this service may read the gathered drawings from.")
    return root / "_held" / kind


@router.post("/tti/run")
def tti_run(req: TTIRequest, request: Request, x_sdi_key: Optional[str] = Header(default=None)):
    _check_key(x_sdi_key)
    _engine_ready()
    sheet = Path(str(req.sheet or "").strip().strip('"'))
    if sheet.suffix.lower() not in (".xlsx", ".xlsm") or not sheet.is_file():
        raise HTTPException(400, f"No workbook at {sheet} that this service can read. Check the path, "
                                 f"and that the file is saved as .xlsx.")
    if req.method not in ("both", "targeted", "deterministic", "llm"):
        raise HTTPException(400, f"Unknown method {req.method!r}.")
    if req.rows and not _TTI_ROWS.fullmatch(req.rows):
        raise HTTPException(400, "Rows are sheet rows, ranges or both, e.g. 134,137 or 5-12.")
    if req.drawings and not re.fullmatch(r"[\w .,;-]{1,400}", req.drawings):
        raise HTTPException(400, "Drawings are drawing numbers separated by commas, e.g. 12181-00-GA.")
    if not 0 <= int(req.next or 0) <= 50 or int(req.from_row or 0) < 0:
        raise HTTPException(400, "Next is a whole number of jobs from 1 to 50.")
    if req.next and (req.rows or req.run_again):
        raise HTTPException(400, "Next chooses the rows itself: leave the rows box empty, and "
                                 "run a row again by naming it.")
    if req.run_again and not (req.rows or req.drawings):
        raise HTTPException(400, "Run again needs the rows or drawings named. Nothing was started.")
    tid = uuid.uuid4().hex[:8]
    status = _tti_status_file(tid)
    server = str(request.base_url).rstrip("/")
    args = _tti_batch_args(sheet, req.method, server, status, rows=req.rows, sheet_name=req.sheet_name,
                           dry_run=req.dry_run, at_once=req.at_once, drawings_only=req.drawings_only,
                           next_n=req.next, from_row=req.from_row, drawings=req.drawings,
                           run_again=req.run_again)
    _tti_spawn(args, status, x_sdi_key, writes=not req.dry_run, tid=tid)
    _TTI_TASKS[tid] = {"sheet": str(sheet), "dry_run": req.dry_run, "started_at": time.time()}
    return {"task_id": tid, "status_url": f"/api/estimate/tti/{tid}", "dry_run": req.dry_run}


@router.get("/tti/{tid}")
def tti_status(tid: str, x_sdi_key: Optional[str] = Header(default=None)):
    _check_key(x_sdi_key)
    if not re.fullmatch(r"[0-9a-f]{8}", tid or ""):
        raise HTTPException(400, "Bad task id.")
    f = _tti_status_file(tid)
    try:
        body = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise HTTPException(404, "No such TTI task.")
    try:
        body["log_tail"] = f.with_suffix(".log").read_text(encoding="utf-8", errors="replace")[-3000:]
    except OSError:
        body["log_tail"] = ""
    return body


# ── THE ONE BUTTON: price what changed on the master tracker (JG, 15 Nov 2026) ──────────────
# "we want to just run that command button whenever estimating / PMs say that the s.sheet has
# new rows / changes to it, so that our process finds that s/sheet on the sharepoint, does the
# delta and prices any changes." Check always answers; pricing is off until SDI_TTI_CHANGES_RUN=1.
# The decisions and reservations are one SQLite file in the shared state folder, so both
# services see the same claim; the batch is the one /tti/run starts, under the same one writer.
_TTI_STORES: Dict[str, Any] = {}


class _TTIChangesStore:
    """The store, opened on first use where the state folder then is."""

    def __getattr__(self, name: str) -> Any:
        import tti_incremental
        path = estimate_email.state_dir() / "tti" / "changes.sqlite"
        store = _TTI_STORES.get(str(path))
        if store is None:
            store = _TTI_STORES[str(path)] = tti_incremental.Store(path)
        return getattr(store, name)


def _tti_changes_spawn(*, task_id: str, sheet: Path, tab: str, rows: str, replace_costs: bool,
                       server: str, key: str) -> Dict[str, Any]:
    _engine_ready()
    status = _tti_status_file(task_id)
    args = _tti_batch_args(sheet, "both", server, status, rows=rows, sheet_name=tab,
                           dry_run=False, at_once=TTI_AT_ONCE_MAX, drawings_only=True)
    if replace_costs:
        args.append("--replace-costs")
    _tti_spawn(args, status, key or None, writes=True, tid=task_id)
    _TTI_TASKS[task_id] = {"sheet": str(sheet), "dry_run": False, "started_at": time.time()}
    return {"task_id": task_id, "status_url": f"/api/estimate/tti/{task_id}", "rows": rows}


def _tti_status_of(tid: str) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(_tti_status_file(tid).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _tti_busy() -> Optional[str]:
    import tti_batch_lock
    held = tti_batch_lock.holder(_tti_lock_file())
    return (f"A tracker batch is already running (task {held.get('task_id')}). Wait for it to "
            f"finish; nothing was started.") if held else None


def _tti_ledgers() -> List[Dict[str, Any]]:
    import tti_changes
    folders = [estimate_email.state_dir() / "tti", _REPO_ROOT / "output" / "tti"]
    folders += [Path(p.strip()) for p in os.getenv("SDI_TTI_LEDGER_DIRS", "").split("|") if p.strip()]
    return [ledger for folder in folders for ledger in tti_changes.ledgers_in(folder)]


def _tti_changes_router() -> APIRouter:
    import tti_batch_lock
    import tti_changes
    import tti_incremental_routes
    store = _TTIChangesStore()
    return tti_incremental_routes.make_router(
        store, allowed_trackers={tti_changes.TRACKER_ID},
        snapshot=tti_changes.make_snapshot(lambda: _ENGINE_PYTHON, _REPO_ROOT,
                                           lambda: estimate_email.state_dir() / "tti"),
        submit=tti_changes.make_submit(_tti_changes_spawn),
        check_key=_check_key, run_enabled=tti_changes.run_enabled, busy=_tti_busy,
        reconcile=tti_changes.make_reconcile(
            store, _tti_status_of, lambda: tti_batch_lock.holder(_tti_lock_file())),
        ledgers=_tti_ledgers, prefix="/tti/changes")


router.include_router(_tti_changes_router())


# ── BOUNDED BATCHES AND DELIBERATE RERUNS BY PERMANENT ROW ID (package of 15 Nov 2026) ──────
# "set the number of jobs we want to run next based on where we are on the sheet list ... a
# re-run ... so that we can re run a row we already have ran" (JG). Rows, Preview and Review
# answer; RUN IS OFF and stays off until the seven capabilities the controller names are built
# and proved (cost written by row ID, the checked pack pinned, one locked writer, ...). The
# submit below therefore never starts anything. Same store, tracker and reconcile as the
# changes button, so both see one reservation and one review gate.
def _tti_batch_submit_not_built(*_a: Any, **_k: Any) -> Dict[str, Any]:
    raise RuntimeError("The bounded-batch submit is not built; nothing was started.")


_TTI_BATCH_CONTROLS: Dict[str, Any] = {}


class _TTIBatchControls:
    """The controller, made on first use where the state folder then is (it opens the store)."""

    def __getattr__(self, name: str) -> Any:
        import tti_batch_controls
        import tti_batch_lock
        import tti_changes
        where = str(estimate_email.state_dir() / "tti")
        controls = _TTI_BATCH_CONTROLS.get(where)
        if controls is None:
            store = _TTIChangesStore()
            held = tuple(h.strip() for h in os.getenv("SDI_TTI_HOLD_OUT", "").split(",") if h.strip())
            controls = _TTI_BATCH_CONTROLS[where] = tti_batch_controls.BatchControls(
                store,
                snapshot=tti_changes.make_snapshot(lambda: _ENGINE_PYTHON, _REPO_ROOT,
                                                   lambda: estimate_email.state_dir() / "tti"),
                submit=_tti_batch_submit_not_built, busy=_tti_busy,
                reconcile=tti_changes.make_reconcile(
                    store, _tti_status_of, lambda: tti_batch_lock.holder(_tti_lock_file())),
                enabled=lambda: False, capabilities=(),
                **({"held_drawings": held} if held else {}))
        return getattr(controls, name)


def _tti_batches_router() -> APIRouter:
    import tti_batch_controls_routes
    import tti_changes
    return tti_batch_controls_routes.make_router(
        _TTIBatchControls(), check_key=_check_key, allowed_trackers=(tti_changes.TRACKER_ID,))


router.include_router(_tti_batches_router())


@router.get("/wall")
def wall(local: bool = False, x_sdi_key: Optional[str] = Header(default=None)):
    """Grid Control's picture. local=1 is this service alone: what another service on the
    grid asks for, so the two never ask each other back."""
    _check_key(x_sdi_key)
    import sys as _sys
    import estimate_wall
    with _LOCK:
        _expire_dead_claims()
        runs = []
        for r in _RUNS.values():
            d = r.as_json()
            d["last_line_at"] = r.last_line_at
            d["sw_turn_at"] = r.sw_turn_at
            d["sw_wait_since"] = r.sw_wait_since
            d["sw_waited_s"] = r.sw_waited_s
            d["review"] = dict(r.review or {})
            d["predicted"] = dict(r.predicted or {})
            if r.status != "running":
                d["log"] = []
            runs.append(d)
        runners_now = [r.as_json() for r in _RUNNERS.values()]
        for rn, obj in zip(runners_now, _RUNNERS.values()):
            rn["capabilities"] = list(obj.capabilities or [])
            rn["compute"] = dict(obj.compute or {})
            rn["compute_history"] = [list(x) for x in obj.compute_history]
    commit = str(getattr(_sys.modules.get("app"), "SDI_COMMIT", "") or "")
    snap = estimate_wall.snapshot(runs, runners_now, max_runs=_max_concurrent_runs(),
                                  service_commit=commit, tail_lines=80)
    # WHICH MACHINE THIS IS (D-750). Each service keeps its own queue, and the phone reaches
    # the published service while a run is going on the laptop's: the phone's panel showed
    # "0 of 0 online" and an empty slot, which read as a page that would not refresh.
    import platform as _platform
    snap["service_host"] = _platform.node()
    tasks = parity_tasks_for_wall()
    snap["parity_tasks"] = tasks
    snap["parity"] = parity_for_wall(force=_parity_moved(tasks))
    snap["design_sweep"] = design_sweep_for_wall()
    # THE VOICE THE PAGES WILL USE (D-744), so falling back to the device's voice is seen.
    voice = speech_status()
    snap["speech"] = voice
    if not voice.get("speech_tts") and voice.get("speech_reason"):
        snap["alerts"] = list(snap.get("alerts") or []) + [
            "Voice: the pages are using the device's own voice: " + voice["speech_reason"]]
    # WORK NOT YET QUEUED (11 Nov 2026): Self-Running reading or staging, a TTI batch's rows.
    try:
        snap["intake"] = estimate_wall.intake(self_running_switch.view(), _tti_reports(),
                                              snap.get("now") or time.time())
    except Exception as exc:                                        # noqa: BLE001
        snap["intake"] = [{"from": "intake", "error": f"{type(exc).__name__}: {exc}"}]
    # THE WHOLE GRID (JG, 10 Nov 2026): the other services' jobs, queue and Grid Runners.
    import grid_peers
    snap["grid_service_id"] = grid_peers.SERVICE_ID
    if not local:
        try:
            grid_peers.merge(snap)
        except Exception as exc:                                    # noqa: BLE001
            snap["grid"] = [{"service": "", "label": "grid", "ok": False,
                             "error": f"{type(exc).__name__}: {exc}", "live": [],
                             "queue": [], "fleet": []}]
    return snap


class GridStopRequest(BaseModel):
    service: str
    run_id: str


# ── RE-RUN ANY FINISHED JOB (JG, 11 Nov 2026) ──────────────────────────────────────────────
# "why do only some of the jobs have a re-run button against them ... the tti jobs and the ones
# ran manually one by one don't even appear in the list". Re-Run was only on Self-Running's own
# card. Every finished job on Grid Control now has one, whichever part of the estimator ran it:
#   * a Self-Running job is handed back to Self-Running, which reads the Live Enquiry sheet and
#     gathers the pack again (so drawings found since, and resolver fixes, are used);
#   * any other job is queued again with what that run read: the same client, drawing, units,
#     quantity breaks, method, brief and recipients, from a copy of the inputs it staged (staging
#     clears the client/job folder, so the copy is taken first). A TTI row re-run here does not
#     write the tracker: the pricer's --rows N --replace-costs does that, and the answer says so.
# THE RUN FORM'S OWN DECLARATIONS ARE NOT INPUTS: staging writes them afresh for every run (the
# capital-lettered .json markers beside the drawings, and the brief's own file), so a re-run
# never carries a declaration the new run did not make.
_STAGE_MARKER = re.compile(r"[A-Z][A-Z_]+\.json|ENQUIRY_BRIEF\.txt")


def _rerun_method(run: "Run") -> str:
    if run.llm_only:
        return "llm"
    if run.deterministic_only:
        return "deterministic"
    if run.reader_mode in READER_MODE_FLAG:
        return run.reader_mode
    return "both"


class GridRerunRequest(BaseModel):
    service: str
    run_id: str


@router.post("/grid/rerun")
def grid_rerun(req: GridRerunRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """Re-run a finished job held by ANOTHER service of the grid, from this one's Grid Control."""
    _check_key(x_sdi_key)
    import grid_peers
    try:
        return grid_peers.rerun_on(req.service, req.run_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/grid/stop")
def grid_stop(req: GridStopRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """Stop a job that is on ANOTHER service of the grid, from this one's Grid Control. The
    same stop as that service's own page; only a service on SDI_GRID_PEERS is asked."""
    _check_key(x_sdi_key)
    import grid_peers
    try:
        return grid_peers.stop_on(req.service, req.run_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:                                        # noqa: BLE001
        raise HTTPException(502, f"{req.service} did not take the stop: "
                                 f"{type(exc).__name__}: {exc}")


# ── HISTORY ON THE WALL (D-744) ──────────────────────────────────────────────────────────
# JG, 7 Nov 2026: "the control panel should have the entire stats / history of runs and parity
# runs, etc. and we can build vizuals around that and details." Two records: this service's
# own runs (thirty days, with how each ended, its times, machine, evidence and open items),
# worked out when asked; and every estimate ever filed in AISheets (src/run_history.py), read
# from the share in the background at most every SDI_WALL_HISTORY_SECONDS (ten minutes), each
# summary once, through a cache beside the service's state.
_RUN_HISTORY_CLI = str(_REPO_ROOT / "src" / "run_history.py")
_HISTORY_VIEW: Dict[str, Any] = {"at": 0.0, "days": 0, "body": None}
_HISTORY_VIEW_LOCK = threading.Lock()
_HISTORY_VIEW_SECONDS = 20.0
_FILED: Dict[str, Any] = {"at": 0.0, "tried": 0.0, "body": None, "busy": False, "error": ""}
_FILED_LOCK = threading.Lock()


def _filed_every() -> float:
    try:
        return max(60.0, float(os.getenv("SDI_WALL_HISTORY_SECONDS", "600") or 600))
    except ValueError:
        return 600.0


def _filed_read() -> None:
    body, error = None, ""
    try:
        _engine_ready()
        cache = estimate_email.state_dir() / "run_history_cache.json"
        proc = subprocess.run([_ENGINE_PYTHON, _RUN_HISTORY_CLI, "--json", "--cache", str(cache)],
                              capture_output=True, text=True, timeout=600, env=_parity_env(),
                              cwd=str(_REPO_ROOT))
        line = next((ln for ln in reversed((proc.stdout or "").splitlines())
                     if ln.strip().startswith("{")), "")
        got = json.loads(line) if line else {}
        if got.get("error") or proc.returncode != 0:
            error = str(got.get("error") or (proc.stderr or "the history read failed").strip()
                        .splitlines()[-1:] or "the history read failed")[:300]
        else:
            body = got
            for r in body.get("recent") or []:
                r["book_url"] = _file_link(r.get("workbook"))
    except HTTPException as exc:
        error = str(exc.detail)
    except Exception as exc:                                         # noqa: BLE001
        error = f"{type(exc).__name__}: {exc}"
    with _FILED_LOCK:
        if body is not None:
            _FILED.update(at=time.time(), body=body)
        _FILED.update(busy=False, error=error, tried=time.time())


def filed_for_wall(force: bool = False) -> Dict[str, Any]:
    now = time.time()
    with _FILED_LOCK:
        last = max(_FILED["at"], _FILED["tried"])
        if not _FILED["busy"] and (force or now - last >= _filed_every()):
            _FILED["busy"] = True
            threading.Thread(target=_filed_read, daemon=True, name="wall-history").start()
        body, at, busy, error = _FILED["body"], _FILED["at"], _FILED["busy"], _FILED["error"]
    out = dict(body or {})
    out.update(state="ready" if body else "reading" if busy else "unavailable",
               read_at=at or None, age_s=round(now - at) if at else None, refreshing=busy,
               read_error=error, every_s=_filed_every())
    return out


@router.get("/wall/history")
def wall_history(days: int = 30, refresh: bool = False,
                 x_sdi_key: Optional[str] = Header(default=None)):
    """The control panel's history: this service's runs, every filed estimate, and when each
    was read."""
    _check_key(x_sdi_key)
    import estimate_wall
    days = max(1, min(int(days or 30), 90))
    # ONE READING AT A TIME, KEPT FOR A FEW SECONDS (D-745): every open control panel asks each
    # minute, and the answer is the same for all of them; a second page waits for the first
    # reading rather than making its own beside it.
    with _HISTORY_VIEW_LOCK:
        held = _HISTORY_VIEW
        if (not refresh and held["body"] is not None and held["days"] == days
                and time.time() - held["at"] < _HISTORY_VIEW_SECONDS):
            service = held["body"]
        else:
            with _LOCK:
                runs = []
                for r in _RUNS.values():
                    d = r.as_json()
                    d["review"] = dict(r.review or {})
                    d["sw_waited_s"] = r.sw_waited_s
                    d["sw_wait_since"] = r.sw_wait_since
                    d["evidence_kept"] = dict(r.evidence_kept or {})
                    runs.append(d)
            service = estimate_wall.history_view(runs, days=days)
            _HISTORY_VIEW.update(at=time.time(), days=days, body=service)
    return {"service": service, "filed": filed_for_wall(force=refresh),
            "kept_days": float(os.getenv("SDI_RUN_HISTORY_DAYS", "30") or 30)}


# THE WALL'S PARITY VIEW (D-741) is read from the parity share in the background, at most once
# every SDI_WALL_PARITY_SECONDS (five minutes), so the wall's four-second poll never waits on
# the share. The wall is told when it was read, and why it could not be when it could not.
_PARITY_WALL: Dict[str, Any] = {"at": 0.0, "tried": 0.0, "body": None, "busy": False,
                                "error": ""}
_PARITY_WALL_LOCK = threading.Lock()


def _parity_wall_every() -> float:
    try:
        return max(30.0, float(os.getenv("SDI_WALL_PARITY_SECONDS", "300") or 300))
    except ValueError:
        return 300.0


def _parity_wall_read() -> None:
    body, error = None, ""
    try:
        body = _parity_job(["wall"], timeout=180)
        for row in body.get("recent") or []:
            links = _report_links(row)
            row["report_url"], row["listen_url"] = links["report_url"], links["listen_url"]
        for period in body.get("periods") or []:
            period["summary_url"] = _summary_link(period)
    except HTTPException as exc:
        body, error = None, str(exc.detail)
    except Exception as exc:                                         # noqa: BLE001
        body, error = None, f"{type(exc).__name__}: {exc}"
    with _PARITY_WALL_LOCK:
        if body is not None:
            _PARITY_WALL.update(at=time.time(), body=body)
        _PARITY_WALL.update(busy=False, error=error, tried=time.time())


def parity_for_wall(force: bool = False) -> Dict[str, Any]:
    """The last parity view read, starting a fresh read in the background when it is due."""
    now = time.time()
    with _PARITY_WALL_LOCK:
        last = max(_PARITY_WALL["at"], _PARITY_WALL["tried"])
        if not _PARITY_WALL["busy"] and (force or now - last >= _parity_wall_every()):
            _PARITY_WALL["busy"] = True
            threading.Thread(target=_parity_wall_read, daemon=True, name="wall-parity").start()
        body, at = _PARITY_WALL["body"], _PARITY_WALL["at"]
        busy, error = _PARITY_WALL["busy"], _PARITY_WALL["error"]
    out = dict(body or {})
    out.update(state="ready" if body else "reading" if busy else "unavailable",
               read_at=at or None, age_s=round(now - at) if at else None,
               refreshing=busy, read_error=error, every_s=_parity_wall_every())
    return out


# PARITY RUNNING, ON THE WALL (D-742). JG, 7 Nov 2026: "I want to run one off jobs, compare a
# whole set of jobs v manual etc. and see the output in the main screen". Every comparison the
# service started in the last twelve hours, from the wall, the estimating page or the phone, is
# read from its own status file: what it is, how far it has got, each drawing's outcome as it
# lands, and its summary when it ends. One that has written nothing for half an hour is said
# to have stalled rather than shown as running for ever.
_PARITY_TASK_HOURS = 12.0
_PARITY_TASK_STALL_S = 1800.0


def _signed(idx: Dict[str, Any]) -> Optional[float]:
    h, q = idx.get("headline") or {}, idx.get("quantity") or {}
    ai = q.get("ai_unit_at_manual_qty") if q.get("ai_unit_at_manual_qty") is not None \
        else h.get("ai_unit_cost_gbp")
    manual = h.get("manual_unit_cost_gbp")
    if not isinstance(ai, (int, float)) or not isinstance(manual, (int, float)) or not manual:
        return None
    return round((ai - manual) / abs(manual) * 100.0, 2)


def _parity_task(tid: str, path: Path, now: float) -> Dict[str, Any]:
    try:
        body = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        body = {}
    meta = _PARITY_TASKS.get(tid, {})
    try:
        updated = path.stat().st_mtime
    except OSError:
        updated = now
    finished = bool(body.get("finished"))
    state = str(body.get("state") or ("done" if finished else "running"))
    if finished and state in ("running", "starting"):
        state = "done"
    if not finished and now - updated > _PARITY_TASK_STALL_S:
        state = "stalled"
    kind = meta.get("kind") or body.get("kind") or ("job" if ("job" in body or "result" in body)
                                                   else "period")
    label = meta.get("label") or body.get("job") or (
        f"{body['start']} to {body['end']}" if body.get("start") else "a comparison")
    rows = list(body.get("rows") or []) + list(body.get("rows_a") or []) + list(body.get("rows_b") or [])
    out: Dict[str, Any] = {
        "task_id": tid, "kind": kind, "label": label, "state": state, "finished": finished,
        "done": body.get("done"), "of": body.get("of"), "step": str(body.get("step") or ""),
        "started_at": meta.get("started_at") or body.get("started_at"), "updated_at": updated,
        "error": str(body.get("error") or "")[:400], "preview": bool(body.get("preview")),
        "rows": [{"drawing": r.get("drawing"), "client": r.get("client"),
                  "outcome": r.get("outcome"), "pct": r.get("pct"),
                  "report_url": (_file_link(Path(r["folder"]) / r["report"])
                                 if r.get("folder") and r.get("report") else None)}
                 for r in rows[-8:]],
        "rows_total": len(rows),
        "stats": body.get("stats") or body.get("stats_b"),
        "summary_url": (_summary_link(body) if body.get("summary_html")
                        or body.get("summary_portal_html") else None)}
    if isinstance(body.get("result"), dict):
        idx = body["result"]
        links = _report_links(idx)
        h, q = idx.get("headline") or {}, idx.get("quantity") or {}
        out["result"] = {"drawing": idx.get("drawing"), "client": idx.get("client"),
                         "outcome": idx.get("outcome"), "signed_pct": _signed(idx),
                         "ai_unit": q.get("ai_unit_at_manual_qty") or h.get("ai_unit_cost_gbp"),
                         "manual_unit": h.get("manual_unit_cost_gbp"),
                         "quantity_note": q.get("note", "") if not q.get("comparable", True) else "",
                         "report_url": links["report_url"], "listen_url": links["listen_url"]}
    if state == "choose":
        out["candidates"] = len(body.get("candidates") or [])
    return out


def parity_tasks_for_wall(limit: int = 8) -> List[Dict[str, Any]]:
    """The comparisons started in the last twelve hours, running ones first, newest first."""
    now = time.time()
    folder = _parity_status_file("x").parent
    try:
        files = [(p.stat().st_mtime, p) for p in folder.glob("*.json")]
    except OSError:
        return []
    recent = sorted(((m, p) for m, p in files if now - m <= _PARITY_TASK_HOURS * 3600),
                    reverse=True)[:limit]
    tasks = [_parity_task(p.stem, p, now) for _, p in recent if _PARITY_TASK_ID.match(p.stem)]
    tasks.sort(key=lambda t: (t["state"] not in ("running", "starting"), -t["updated_at"]))
    return tasks


def _parity_moved(tasks: List[Dict[str, Any]], every: float = 60.0) -> bool:
    """A comparison has filed something since the parity view was last read, and the last read
    was a minute or more ago: read it again, so the tiles and charts follow the run."""
    with _PARITY_WALL_LOCK:
        last_read = _PARITY_WALL["at"]
        last_try = max(_PARITY_WALL["at"], _PARITY_WALL["tried"])
    return any(t["updated_at"] > last_read and (t["finished"] or t.get("done"))
               and not t.get("preview") for t in tasks) and time.time() - last_try >= every


@router.get("/wall/parity")
def wall_parity(refresh: bool = False, x_sdi_key: Optional[str] = Header(default=None)):
    """The wall's parity view alone; refresh=1 reads the share again now."""
    _check_key(x_sdi_key)
    return parity_for_wall(force=refresh)


@router.post("/runner/heartbeat")
def heartbeat(req: ClaimRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """A runner saying it is alive while it works a job for ANOTHER service.

    Never hands out work — that is the whole difference from /runner/claim, and the reason
    it exists: a claim sent mid-job would give the runner a second job while SOLIDWORKS and
    Excel are busy with the first."""
    _check_key(x_sdi_key)
    now = time.time()
    with _LOCK:
        _release_runs_orphaned_by_a_restart(req.runner_id, req.process)
        _release_runs_its_runner_has_left(req.runner_id, now)
        runner = _RUNNERS.setdefault(req.runner_id, Runner(runner_id=req.runner_id))
        runner.hostname = req.hostname or runner.hostname
        runner.last_seen = now
        if req.process:
            runner.processes[req.process] = now
        if req.build:
            runner.build = req.build
        # A SLOT HELD BACK BY ITS COMPUTE CHECK is checking in, not busy for another service.
        runner.busy_elsewhere = not (req.gate and not req.gate.get("ok"))
        _note_compute(runner, req.compute, now)
        _note_gate(runner, req.gate, now)
    return {"ok": True}


@router.post("/runner/claim")
def claim(req: ClaimRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """A runner asking for work. Returns a run to execute, or nothing."""
    _check_key(x_sdi_key)
    now = time.time()
    with _LOCK:
        _expire_dead_claims()
        _release_runs_orphaned_by_a_restart(req.runner_id, req.process)
        runner = _RUNNERS.setdefault(req.runner_id, Runner(runner_id=req.runner_id))
        runner.hostname = req.hostname or runner.hostname
        runner.last_seen = now
        if req.process:
            runner.processes[req.process] = now
        if req.build:
            runner.build = req.build
        runner.capabilities = list(req.capabilities or [])
        runner.busy_elsewhere = False
        _note_compute(runner, req.compute, now)
        _note_gate(runner, req.gate, now)

        _refused = _claim_refused_because(req.runner_id, req.hostname, req.capabilities)
        if _refused:
            _note_held(runner, _refused, now)
            return {"run": None, "reason": _refused}

        _can = set(req.capabilities or [])
        _no_models = "no_models" in _can
        # AN EXTRACT-ONLY RUNNER NEVER TAKES AN ESTIMATE (10 Nov 2026): it has no Excel, and an
        # estimate is written and recalculated in Excel. It takes the pack extracts it names.
        _extract_only = "extract_only" in _can
        queued = sorted((r for r in _RUNS.values()
                         if r.status == "queued" and r.wants_engine
                         and not (_extract_only and not r.job_type)
                         and (not r.job_type or r.job_type in _can)
                         and not (_no_models and _needs_model_reader(r.job_folder))),
                        key=lambda r: r.queued_at)
        if not queued:
            _estimates = [r for r in _RUNS.values() if r.status == "queued" and r.wants_engine
                          and not r.job_type]
            if _extract_only and _estimates:
                _why = (
                    f"{len(_estimates)} estimate(s) queued; this runner takes pack extracts "
                    f"only (no Excel here), so a runner with Excel takes them")
                _note_held(runner, _why, now)
                return {"run": None, "reason": _why}
            _for_models = [r for r in _RUNS.values() if r.status == "queued" and r.wants_engine
                           and _no_models and _needs_model_reader(r.job_folder)]
            if _for_models:
                _why = (
                    f"{len(_for_models)} queued job(s) need a model reader (SolidWorks or "
                    f"the Document Manager) and this runner has neither")
                _note_held(runner, _why, now)
                return {"run": None, "reason": _why}
            _waiting = [r for r in _RUNS.values() if r.status == "queued" and r.job_type
                        and r.job_type not in _can]
            if _waiting:
                _why = (
                    f"{len(_waiting)} pack extract(s) queued need a runner restarted on the "
                    f"current build (this runner does not run {_waiting[0].job_type})")
                _note_held(runner, _why, now)
                return {"run": None, "reason": _why}
            runner.held = {}
            return {"run": None, "reason": "nothing queued"}

        run = queued[0]
        run.status = "running"
        run.runner = req.runner_id
        run.runner_capabilities = list(req.capabilities or [])
        runner.held = {}
        run.started_at = now
        # THE FINISH WINDOW, AS HISTORY PREDICTS IT AT THE START (D-739), kept so the wall can
        # measure how good its ETAs are against the runs that finish.
        if not run.job_type:
            try:
                import estimate_wall as _ew
                run.predicted = _ew.window_for(
                    [{**r.as_json(), "sw_waited_s": r.sw_waited_s} for r in _RUNS.values()
                     if r.run_id != run.run_id], run.as_json(), now) or {}
            except Exception:                                        # noqa: BLE001
                run.predicted = {}
        run.lease_until = now + LEASE_SECONDS
        run.claimed_by_process = req.process or ""
        runner.run_id = run.run_id
        run.line(f"Claimed by runner {req.hostname or req.runner_id}")
        _keep(run)

    return {"run": {
        "run_id": run.run_id, "client": run.client, "units": run.units,
        "drawing_number": run.drawing_number, "job_folder": run.job_folder,
        "output_path": run.output_path,
        # WHICH QUESTION WAS ASKED OF THESE FILES. Empty means the job folder is the job
        # and every drawing in it pools into one estimate; set means this one drawing is
        # the job. The runner cannot infer it -- both arrive as paths under the same share.
        "pdf_path": run.pdf_path,
        # THE PARITY PARTNER, IF ONE WAS ATTACHED. Empty means no comparison was asked for.
        # The runner passes it to main.py as --parity-workbook; it is a share path, readable
        # from the runner's machine, never a temp file from this service's disk.
        "manual_workbook": run.manual_workbook,
        # THE OTHER QUANTITIES THIS RUN WAS ASKED FOR. Everything else on the path carried
        # these — the page sends them, the request models accept them, Run stores them, the
        # runner passes them to main.py as --quantity-breaks — and THIS dictionary did not,
        # so the runner read None every time and the flag never once reached the engine.
        # 11908-21 was asked for 1, 50, 100, 250 and 500 and produced one workbook at 1 off,
        # with nothing in any log to say why: an absent flag leaves no trace, which is why it
        # took reading the runner's command echo to find.
        "quantity_breaks": [int(q) for q in (run.quantity_breaks or [])],
        "llm_only": bool(run.llm_only),
        "fresh_read": bool(run.fresh_read),
        "deterministic_only": bool(getattr(run, "deterministic_only", False)),
        "reader_mode": str(getattr(run, "reader_mode", "") or ""),
        "bom_routes_only": bool(getattr(run, "bom_routes_only", False)),
        "job_type": run.job_type,
        # WHAT WAS SUBMITTED (D-604), for the engine to compare with what it receives.
        "submitted_scope": dict(run.submitted_scope),
        # THE SECOND COPY (D-617): where, and the run's own time, so its folder there carries
        # the same stamp as its folder in AISheets. Empty: no second copy on this machine.
        "archive_root": str(COMPLETED_BRIEFS_ROOT) if FILE_TO_COMPLETED_BRIEFS else "",
        "archive_stamp": time.strftime("%Y-%m-%d %H-%M-%S", time.localtime(run.queued_at)),
        # AND THE PARITY FOLDER (D-619), when a manual estimate came with the run or is to be
        # found when it finishes (D-621): the runner files the comparison there, searchable
        # beside the ones run by job number.
        "parity_root": str(PARITY_ROOT) if (run.manual_workbook or run.compare_with_manual) else "",
        "compare_with_manual": bool(run.compare_with_manual),
    }}



_BRIEF_FILENAME = "ENQUIRY_BRIEF.txt"
_BRIEF_MAX_CHARS = 4000


def _file_enquiry_brief(run: "Run", job: Any, brief: Optional[str]) -> str:
    """Write this run's brief into the job folder, or remove a stale one (D-360).

    THE BRIEF IS THIS RUN'S. A job folder is reused run after run, so a brief left from the
    last one would silently shape an LLM read nobody typed a brief for. Typed: written.
    Blank: any earlier file is removed, and the log says which happened.

    RETURNS WHAT HAPPENED, and the route hands it back to the page (D-362): "filed",
    "removed", "none" or "failed". A page that sent a brief and does not hear "filed" is
    talking to a service older than itself — the 13:34 M&S run was, and read the render
    alone while the log said nothing about the brief either way."""
    text = str(brief or "").strip()[:_BRIEF_MAX_CHARS]
    path = Path(str(job)) / _BRIEF_FILENAME
    try:
        if text:
            path.write_text(text + "\n", encoding="utf-8")
            run.line(f"ENQUIRY BRIEF filed with the pack ({len(text)} chars) — the model "
                     f"reads it as stated facts that outrank what the render suggests:")
            for ln in text.splitlines()[:8]:
                if ln.strip():
                    run.line("  | " + ln.strip()[:160])
            return "filed"
        if path.exists():
            path.unlink()
            run.line("No enquiry brief this run — the one filed by an earlier run was removed.")
            return "removed"
        run.line("No enquiry brief with this run — the model reads the pack alone.")
        return "none"
    except OSError as exc:
        # The route refuses the run on "failed" (D-607a), so this line is the reason it gives.
        run.line(f"The enquiry brief could not be "
                 f"{'saved' if text else 'cleared of the one an earlier run left'} ({exc}).")
        return "failed"

def brief_fingerprint(text: Any) -> str:
    """The brief's content as a short hash, whitespace collapsed (D-604a). Identical to
    run_provenance.brief_fingerprint in the engine; a test holds the two together."""
    import hashlib
    norm = " ".join(str(text or "").split())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16] if norm else ""


def submitted_scope(run: "Run", method: str, brief: Optional[str], brief_status: str,
                    reference_documents: List[str]) -> Dict[str, Any]:
    """What this run was asked to price, as the page sent it (D-604), the brief by its
    content's fingerprint as well as its length (D-604a)."""
    _text = str(brief or "").strip()[:_BRIEF_MAX_CHARS]
    return {"client": run.client, "drawing_number": run.drawing_number,
            "units": int(run.units), "method": str(method or ""),
            "brief_chars": len(_text), "brief_sha256": brief_fingerprint(_text),
            "brief_status": str(brief_status or ""),
            "reference_documents": [str(n) for n in (reference_documents or [])]}


def scope_sentence(scope: Dict[str, Any]) -> str:
    """One line a person reads: who, which drawing, how many, which method, brief, references."""
    refs = ", ".join(scope.get("reference_documents") or []) or "none declared"
    brief = (f"brief {scope.get('brief_chars')} chars ({scope.get('brief_status')})"
             if scope.get("brief_chars") else "no brief")
    return (f"customer {scope.get('client') or '—'} · drawing {scope.get('drawing_number') or '—'}"
            f" · {scope.get('units')} off · method {scope.get('method') or '—'} · {brief}"
            f" · reference documents: {refs}")


def _check_the_engine_was_told(run: "Run", text: str) -> None:
    """THE RUNNER IS A LONG-LIVED PROCESS AND `git pull` DOES NOT RELOAD IT.

    This cost a live run on 10575-02. The service was current: it set llm_only, put it in the
    claim and printed its LLM-ONLY banner on the run's own log. The runner had been up since
    before --llm-only existed, so it built the command from the module it loaded at start —
    without the flag — and the engine did the ordinary thing: eleven DXF flat patterns, the
    SolidWorks extract applied, the hierarchy applied, Path A and Path B both reading.

    A full four-reader estimate came back wearing an LLM-only label, into a folder named for
    an LLM-only run, with the page saying UNVERIFIED over the top of it. That is the precise
    file this whole feature exists to stop existing, and NOTHING caught it. It was found by
    reading a command echo in a log by eye.

    So the service checks that the instruction it gave was carried out. It cannot inspect the
    runner's code, but the runner echoes the command it is about to run, and that echo is the
    ground truth about what the engine was told. Wrong reader means STOP — cancelled on the
    next heartbeat, before Excel writes anything, rather than fifteen minutes later.

    ONLY THE COMMAND ECHO, and only for a run that asked. `startswith("$ ")` is the runner's
    own convention for it; the LLM-ONLY banner and this guard's own words are prose on the
    same log and must not be mistaken for it."""
    line = text.strip()
    if not line.startswith("$ ") or "main.py" not in line:
        return

    # SAID, NOT STOPPED. Missing quantity breaks do not make the estimate wrong — they make
    # it incomplete, and killing a good hour of work over four variant workbooks would be a
    # worse outcome than the one being reported. But it must not pass in silence either: the
    # only symptom is files that are not there, and nobody counts files they did not get.
    # ── AND THE QUANTITY ITSELF, WHICH IS THE WHOLE ESTIMATE ─────────────────────────
    #
    # The breaks are variant workbooks; the ORDER QUANTITY is the estimate. Set-up is
    # amortised over it, batch economics turn on it, and every labour line is divided by
    # it — a job priced at 1 off when 50 were asked for is not incomplete, it is wrong,
    # and it is wrong in a way that looks entirely normal on the page.
    #
    # 11908-21 was asked for 50 and produced FOUR consecutive books at D6 = 1. Nobody
    # could see why, because an absent flag leaves no trace: the page said 50, the claim
    # said 50, and the only evidence was a cell in a workbook that reads 1 whether it was
    # told nothing or told one. That is the same shape as the missing --quantity-breaks
    # recorded above, on the number that matters most.
    #
    # The echo is the ground truth about what the engine was told, so it is asked. Said,
    # not stopped: the run may still be wanted, and killing it would lose the hour.
    if int(run.units or 0) > 1 and not run.qty_warned:
        _want = f"--order-qty {int(run.units)}"
        if "--order-qty" not in line:
            run.qty_warned = True
            run.line(f"WARNING — this run asked for {int(run.units)} off and the engine "
                     f"was NOT told the quantity. It will cost at the quantity it infers, "
                     f"usually 1, and every set-up will be amortised over that instead of "
                     f"{int(run.units)}. The estimate will look ordinary and be wrong. The "
                     f"usual cause is a runner started before this flag existed — it holds "
                     f"the module it loaded at start, and git pull does not reload it.")
        elif _want not in line:
            run.qty_warned = True
            run.line(f"WARNING — this run asked for {int(run.units)} off and the engine "
                     f"was told a DIFFERENT quantity (the command echo does not contain "
                     f"'{_want}'). Check the runner before reading the unit cost: the two "
                     f"numbers are amortising the same set-ups over different batches.")

    if run.quantity_breaks and "--quantity-breaks" not in line and not run.breaks_warned:
        run.breaks_warned = True
        run.line("WARNING — this run asked for "
                 + ", ".join(str(q) for q in run.quantity_breaks)
                 + " off as well, and the engine was NOT told to price them. The estimate "
                   "itself is unaffected; the variant workbooks will simply not be written. "
                   "The usual cause is a runner started before that flag existed — it holds "
                   "the module it loaded at start, and git pull does not reload it.")

    wanted = [f for f, asked in (("--llm-only", run.llm_only),
                                 ("--fresh-read", run.fresh_read),
                                 ("--deterministic-only",
                                  getattr(run, "deterministic_only", False)),
                                 (READER_MODE_FLAG.get(getattr(run, "reader_mode", "") or "", ""),
                                  bool(getattr(run, "reader_mode", ""))),
                                 ("--bom-routes-only", getattr(run, "bom_routes_only", False))) if asked]
    if not wanted or run.instruction_refused:
        return
    missing = [f for f in wanted if f not in line]
    if not missing:
        return
    run.instruction_refused = True
    run.cancel_requested = True
    # WHAT EACH MISSING FLAG ACTUALLY COSTS, rather than one message covering both. They fail
    # differently and an estimator reading the log has to know which happened.
    _why = {
        "--llm-only": "the deterministic BOM reader, the DXF flat patterns and the SolidWorks "
                      "extract all ran, so what this produces is a NORMAL estimate that would "
                      "be filed and labelled as an LLM read",
        "--fresh-read": "the LLM caches were used, so the model was never asked — the run "
                        "replays the answer held for this pack and would be reported as a "
                        "fresh reading of it",
        "--targeted": "the whole-pack model reads ran, so the run cannot show what the targeted "
                      "gap fill alone supplies",
        "--solidworks-only": "the run was not limited to the SolidWorks reader",
        "--docmgr-only": "the run was not limited to the Document Manager reader",
        "--bom-routes-only": "the run went on to build and price a workbook instead of stopping "
                             "at the BOMs and Routes",
        "--deterministic-only": "the language-model readers ran or their cached answers were "
                                "applied, so the run could not show what the drawing reader "
                                "supplies on its own (SCRUM-194)",
    }
    run.refusal_reason = ("This run asked for " + " and ".join(missing) + " and the engine was "
                          "NOT told to do it. Stopped rather than filed.")
    run.error = run.refusal_reason
    run.line("STOPPED — THE ENGINE WAS NOT TOLD TO DO WHAT THIS RUN ASKED FOR.")
    for _flag in missing:
        run.line(f"The command above has no {_flag}, so " + _why.get(_flag, "the run would not "
                 "have been the one that was asked for") + ".")
    run.line("The usual cause is a runner process started before that flag existed: it holds "
             "the module it loaded at start, and git pull does not reload it. Restart the "
             "runner on that machine and run this again.")


_SW_TAKEN = re.compile(r"SolidWorks turn taken|SolidWorks is free after", re.I)
_SW_GIVEN = re.compile(r"SolidWorks turn given back|SWITCHING TO THE DOCUMENT MANAGER", re.I)
_SW_WAITING = re.compile(r"Waiting for the desktop's SolidWorks|Still waiting for the desktop's "
                         r"SolidWorks", re.I)


def _note_solidworks_turn(run: "Run", text: str, now: float) -> None:
    """Keep the run's SolidWorks state, and its open-item tally, from its own words (D-738,
    D-739). A wait that ends, by the turn coming or by the Document Manager switch, is added
    to the run's total wait."""
    if text.lstrip().startswith("REVIEW_TALLY="):
        try:
            tally = json.loads(text.split("=", 1)[1])
            if isinstance(tally, dict):
                run.review = tally
        except ValueError:
            pass
        return
    ended = _SW_TAKEN.search(text) or _SW_GIVEN.search(text)
    if ended and run.sw_wait_since:
        run.sw_waited_s = round(run.sw_waited_s + max(0.0, now - run.sw_wait_since), 1)
    if _SW_TAKEN.search(text):
        run.sw_turn_at, run.sw_wait_since = now, 0.0
    elif _SW_GIVEN.search(text):
        run.sw_turn_at, run.sw_wait_since = 0.0, 0.0
    elif _SW_WAITING.search(text) and not run.sw_wait_since:
        run.sw_wait_since = now


@router.post("/runner/{run_id}/progress")
def progress(run_id: str, req: ProgressRequest,
             x_sdi_key: Optional[str] = Header(default=None)):
    """Log lines from the engine, and the heartbeat that renews the lease."""
    _check_key(x_sdi_key)
    now = time.time()
    with _LOCK:
        run = _RUNS.get(run_id)
        if run is None:
            raise HTTPException(404, "No such run.")
        if run.runner != req.runner_id:
            raise HTTPException(409, "That run is claimed by a different runner.")
        if run.status != "running":
            raise HTTPException(409, f"That run is {run.status}, not running.")
        # Renew the actual process identity throughout a long job, not just at
        # claim time. Legacy progress requests can use the identity captured on
        # THIS run's claim; never manufacture one from runner_id or last_seen.
        process = req.process or run.claimed_by_process
        if req.process and run.claimed_by_process and req.process != run.claimed_by_process:
            raise HTTPException(409, "Progress process differs from the process that claimed this run.")
        for text in req.lines:
            run.line(text)
            _check_the_engine_was_told(run, text)
            _note_solidworks_turn(run, text, now)
        if req.lines:
            run.last_line_at = now
        run.lease_until = now + LEASE_SECONDS
        # A RUNNER MID-JOB IS A CONNECTED RUNNER (D-618). After a restart of this service the
        # runner is not in the registry until it next asks for work, and it does not ask while
        # it works, so the page said "No estimating runner is connected" and refused new jobs
        # beside a runner that was plainly busy. Its heartbeat puts it back.
        r = _RUNNERS.setdefault(req.runner_id, Runner(runner_id=req.runner_id))
        r.last_seen = now
        r.run_id = run.run_id
        if process:
            r.processes[process] = now
        if not r.capabilities and run.runner_capabilities:
            r.capabilities = list(run.runner_capabilities)
        # ITS MACHINE BY NAME (JG, 10 Nov 2026): after a restart of this service a runner mid-job
        # is heard only here, which does not carry its name, so Grid Control listed it by its
        # raw id, not as the Laptop, and showed the Laptop as a second, planned runner.
        if not r.hostname:
            r.hostname = _host_of(req.runner_id)
        _note_compute(r, req.compute, now)
        if now - _last_progress_save.get(run_id, 0.0) >= _PROGRESS_SAVE_SECONDS:
            _last_progress_save[run_id] = now
            _keep(run)
        _cancel = run.cancel_requested
    # THE ANSWER TO A HEARTBEAT IS WHERE A CANCELLATION FITS. The runner is a separate
    # process on another machine and cannot be reached; it can only be told something the
    # next time it speaks, and it already speaks every few seconds to renew the lease.
    return {"ok": True, "lease_seconds": LEASE_SECONDS, "cancel": _cancel}


@router.post("/runner/{run_id}/complete")
def complete(run_id: str, req: CompleteRequest,
             x_sdi_key: Optional[str] = Header(default=None)):
    """The runner reporting the outcome. The runner files the deliverables — it
    is the machine that has them — and tells us what it wrote."""
    _check_key(x_sdi_key)
    now = time.time()
    with _LOCK:
        run = _RUNS.get(run_id)
        if run is None:
            raise HTTPException(404, "No such run.")
        if run.runner != req.runner_id:
            raise HTTPException(409, "That run is claimed by a different runner.")
        # A FINISH ALREADY RECORDED IS NOT RECORDED TWICE (D-618). The runner reports again
        # when an answer is lost on the way back; the second report re-made the walkthrough and
        # sent the e-mail a second time.
        if (req.status == "done" and run.status == "done" and run.finished_at
                and run.deliverables):
            return {"ok": True, "already_recorded": True}
        if req.local_first_delivery and (run.cancel_requested or run.stopped_by_hand or run.instruction_refused):
            raise HTTPException(409, "Stopped or refused run: retained local files are not a successful completion.")
        if req.recover_expired_run and not (req.local_first_delivery and may_recover_filing(run)):
            raise HTTPException(409, "This run is not eligible for filing-only lease recovery.")
        for text in req.lines:
            run.line(text)
            _check_the_engine_was_told(run, text)
            if text.lstrip().startswith("REVIEW_TALLY="):
                _note_solidworks_turn(run, text, time.time())
        run.status = "done" if req.status == "done" else "error"
        run.error = req.error
        # A RUN THAT PRODUCED THE WRONG KIND OF WORKBOOK DID NOT SUCCEED, whatever the runner
        # thinks. The engine exits 0 either way — it was never told there was a second kind of
        # run — so the runner reports "done" in perfect good faith, and "done" on this page is
        # what makes an estimator open the file and believe it. Overridden last, so nothing
        # after this can put the reassuring word back.
        if run.instruction_refused:
            run.status = "error"
            run.error = run.refusal_reason + (
                f" Restart the runner on {run.runner or 'that machine'} and run it again. "
                "Anything already written to the output folder is the ORDINARY kind of run: "
                "it is not what was asked for and must not be filed as though it were.")
        if req.unit_cost_gbp is not None:
            try:
                run.engine_price_gbp = round(float(req.unit_cost_gbp), 2)
            except (TypeError, ValueError):
                pass
        run.quantity_prices = []
        for _qp in req.quantity_prices or []:
            try:
                run.quantity_prices.append({"quantity": int(_qp.get("quantity")),
                                            "unit_gbp": round(float(_qp.get("unit_gbp")), 2)})
            except (AttributeError, TypeError, ValueError):
                continue
        run.deliverables = _only_this_runs_files(run, list(req.deliverables))
        run.finished_at = now
        run.lease_until = 0.0
        # THE WALKTHROUGH PAGE, ON DISK (D-610): the e-mail links to a record that outlives a
        # restart of this service, never to the run id held in memory.
        if run.status == "done":
            try:
                run.walkthrough = estimate_walkthrough.make(run.as_json(),
                                                            run.deliverables) or ""
            except OSError as _wexc:
                run.line(f"The walkthrough page could not be recorded ({_wexc}).")
        # THE FILED BUNDLE, ON DISK, FOR EVERY FINISHED ESTIMATE (13 Nov 2026): the link the
        # e-mail, the filed note and Grid Control's completed list all carry. Whichever runner
        # ran it, the bundle is the one folder on the share.
        if not run.job_type and not run.bundle_token:
            try:
                run.bundle_token = bundle_link.make(run.as_json())
            except OSError as _bexc:
                run.line(f"The link to this run's filed bundle could not be recorded ({_bexc}).")
        r = _RUNNERS.get(req.runner_id)
        if r is not None:
            r.last_seen, r.run_id = now, ""
        # AT MOST ONCE (D-618): marked as being sent, on disk, before the send starts; a run
        # whose e-mail was already tried is never sent it again, after a restart or otherwise.
        _send_to = [] if run.email_result else list(run.email_to)
        if _send_to:
            run.email_result = {"sending": True, "at": now}
        _snapshot = run.as_json()
        _quote = run.email_quote
        _provisional = run.status != "done" or _looks_provisional(run)
        _deliverables = list(run.deliverables)
        _archived = [m.group(1).strip() for m in
                     (_ARCHIVED_TO.search(str(line)) for line in run.log) if m]
        _keep(run)

    # THE ASK AND LISTEN BUTTONS IN THE FILED NOTE (D-709), outside the lock like the e-mail:
    # writing to the share can take seconds. The engine wrote the covering note before this
    # service made the walkthrough page, so the filed copies, in AISheets and in the completed
    # AI briefs area, gain the same two buttons the e-mail carries.
    # THE LINK TO THE RUN'S PACK IN EVERY FILED NOTE (13 Nov 2026), walkthrough or not: the
    # engine left a mark in its drawing pack section and the link is filled in here. The link
    # to the filed bundle, and what the check of it found, goes in with it.
    try:
        _linked = pack_link.stamp_note_files(_filed_note_copies(_deliverables, _archived), _snapshot)
        _linked = sorted(set(_linked) | set(bundle_link.stamp_note_files(
            _filed_note_copies(_deliverables, _archived), _snapshot)))
    except Exception as _lexc:                                       # noqa: BLE001
        _linked = []
        print(f"[pack-link] {run_id}: {type(_lexc).__name__}: {_lexc}", flush=True)
    if _linked:
        with _LOCK:
            _live = _RUNS.get(run_id)
            if _live is not None:
                _live.line(f"Links to this run's drawing pack and filed bundle written into "
                           f"{len(_linked)} filed covering note(s).")
                _keep(_live)
    if _snapshot.get("walkthrough_url"):
        _note_files = _filed_note_copies(_deliverables, _archived)
        _stamped = estimate_walkthrough.stamp_note_files(
            _note_files, _snapshot["walkthrough_url"], estimate_walkthrough.audio_of(_deliverables))
        if _stamped:
            with _LOCK:
                _live = _RUNS.get(run_id)
                if _live is not None:
                    _live.line(f"Ask and Listen buttons written into {len(_stamped)} filed "
                               f"covering note(s).")
                    _keep(_live)

    # OUTSIDE THE LOCK. Talking to a mail server takes seconds and can hang; holding the
    # registry lock while it does would stall every other run, the page's polling and the
    # runner's next heartbeat. The runner is told the job is filed either way — a mail that
    # will not send is not a reason to lose the estimate.
    if _send_to:
        _result = _email_finished_run(_snapshot, _deliverables, _send_to, _quote,
                                      _provisional)
        with _LOCK:
            _live = _RUNS.get(run_id)
            if _live is not None:
                _live.email_result = _result
                _live.line(
                    f"Emailed to {', '.join(_send_to)}"
                    + (f" — {', '.join(_result.get('attached') or []) or 'no attachments'}"
                       if _result.get("sent") else
                       f" — NOT SENT: {_result.get('reason')}"))
                _keep(_live)
    return {"ok": True}


def _only_this_runs_files(run: "Run", files: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """The run's files without any named for another job's workbook (12 Nov 2026).

    Two runners wrote into one output folder and each filed what appeared during its run, so
    6364-01 was filed, and its e-mail composed, with 12674-01-GA's workbook and covering note
    beside its own. The runner now leaves those behind; this is the same rule at the door, so
    a runner on an older build cannot hand another job's note to the e-mail. Nothing is
    deleted: the names are written on the run's log."""
    try:
        src = Path(__file__).resolve().parent.parent / "src"
        if str(src) not in sys.path:
            sys.path.append(str(src))
        import own_record  # noqa: PLC0415
        theirs = set(own_record.other_jobs_files(files, run.drawing_number or "",
                                                 float(run.started_at or 0.0)))
    except Exception:                                      # noqa: BLE001
        return files
    if not theirs:
        return files
    run.line(f"Not taken as this run's files, named for another job: {', '.join(sorted(theirs)[:8])}")
    return [f for f in files if str((f or {}).get("name") or "") not in theirs]


# The runner's own line naming the completed AI briefs folder it copied the files to (D-617).
_ARCHIVED_TO = re.compile(r"\[archive\] \d+ of \d+ file\(s\) also filed to (.+)$")


def _filed_note_copies(deliverables: List[Dict[str, Any]], archived: List[str]) -> List[str]:
    """Every filed copy of the run's covering note this service may write: the deliverable
    itself and its copy in each completed AI briefs folder the runner named, inside the shares
    this service serves (D-709)."""
    out: List[str] = []
    for d in deliverables or []:
        if not isinstance(d, dict) or not d.get("path"):
            continue
        path = str(d["path"])
        name = str(d.get("name") or Path(path).name)
        if not name.lower().endswith(("_covering_email.html", "_covering_note.html")):
            continue
        for cand in [path] + [str(Path(f) / name) for f in archived or []]:
            if cand not in out and _within_a_root(cand) is not None:
                out.append(cand)
    return out


def _looks_provisional(run: "Run") -> bool:
    """Whether the customer quote should be withheld.

    THIS SERVICE HAS NEVER READ AN ESTIMATE and is not about to start, so it asks the only
    record it has: the run's own console. The engine prints PROVISIONAL when the pack did not
    support a credible cost, and every estimate produced so far has been provisional. Erring
    towards withholding is the safe direction — the cost of holding a quote back is an email
    asking for it, and the cost of sending one early is a customer reading a number nobody
    has stood behind.
    """
    for line in run.log:
        if "PROVISIONAL" in str(line).upper():
            return True
    return True


def _email_finished_run(snapshot: Dict[str, Any], deliverables: List[Dict[str, str]],
                        recipients: List[str], include_quote: bool,
                        provisional: bool) -> Dict[str, Any]:
    """Compose and send. Any failure is recorded on the run, never raised at the runner."""
    try:
        paths, held = estimate_email.choose_attachments(
            deliverables, provisional=provisional, include_quote=include_quote)
        note = estimate_email.compose(snapshot, deliverables, provisional=provisional)
        # THE LINK TO THE FILED BUNDLE FIRST, so the Ask and Listen buttons, added next, still
        # lead (D-613). The filed note is stamped in the same order.
        note = bundle_link.into_note(note, snapshot)
        if snapshot.get("walkthrough_url"):
            note = estimate_walkthrough.email_button(note, snapshot["walkthrough_url"],
                                                     estimate_walkthrough.audio_of(deliverables))
        # THE DRAWING PACK SECTION, WITH ITS LINK, IN EVERY E-MAIL (13 Nov 2026).
        note = pack_link.into_note(note, snapshot)
        result = estimate_email.send(recipients, note["subject"], note["html"],
                                     note["text"], paths)
        if held:
            result.setdefault("held_back", held)
        return result
    except Exception as exc:                                     # noqa: BLE001
        return {"sent": False, "reason": f"{type(exc).__name__}: {exc}"}


# ══ THE PAGE'S ENDPOINTS ═════════════════════════════════════════════════════
@router.post("/release")
def release(req: ReleaseRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """Record that the commercial inputs are complete and a named estimator has released it.

    THE KEY TO THE GATE. D-145 built the release model and nothing could open it: the engine
    read `commercial_inputs.complete` and `quote_release.authorised_by` and nothing anywhere
    wrote either, so every estimate produced a portal copy — correct, and permanently correct.

    The record goes BESIDE THE DELIVERABLES, not into the summary. The summary is a run
    artefact the engine rewrites whole on every estimate; this is a person's decision, made
    once, outliving the run it was made about. `release_record` is the engine's half.

    IT IS NOT AN OVERRIDE. Everything else `quote_state` asks — a traceable price, nothing
    open on the costed record, money that can be evidenced, the right batch — is still asked
    when the quote is built. This endpoint records the two facts only a person can supply.
    """
    _check_key(x_sdi_key)
    folder = _within_a_root(req.folder)
    if folder is None:
        raise HTTPException(
            403, "That folder is outside the shares this service may write to.")
    if not folder.is_dir():
        raise HTTPException(404, "No such folder.")
    who = (req.authorised_by or "").strip()
    if not who:
        raise HTTPException(
            400, "An authorisation needs the name of the person making it.")
    if req.unit_gbp is None:
        raise HTTPException(
            400, "An authorisation must name the unit figure it authorises, so a later "
                 "re-run at a different price cannot go out on this signature.")
    try:
        record = quote_release.write_release_record(
            folder, req.stem, authorised_by=who, unit_gbp=req.unit_gbp,
            unit_cell=req.unit_cell, commercial_inputs=req.commercial_inputs)
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc))
    return {"ok": True, "record": record,
            "path": str(quote_release.record_path(folder, req.stem)),
            "note": "The next quote generated for this job is the customer document."}


class RegenerateQuoteRequest(BaseModel):
    """The run's summary JSON, and where the quote should land."""
    json_path: str
    folder: str = ""


@router.post("/quote/regenerate")
def quote_regenerate(req: RegenerateQuoteRequest,
                     x_sdi_key: Optional[str] = Header(default=None)):
    """Rebuild this job's quotation from its summary, picking up the release record.

    WITHOUT THIS THE FORM APPEARS TO DO NOTHING. Releasing writes a record the ENGINE reads
    when it builds a quote — so until a quote is built again, the file on the share is still
    the portal copy, and every delivery route goes on holding it. Correct, and invisible: an
    estimator who has just authorised a job would be looking at a page that says PORTAL VIEW
    and a send button that refuses.

    It runs the engine's own generator rather than reproducing any of it, so the audience, the
    filename and the declaration in the document are decided in exactly one place.
    """
    _check_key(x_sdi_key)
    summary = _within_a_root(req.json_path)
    if summary is None or not summary.is_file():
        raise HTTPException(403, "That summary is outside the shares this service may read.")
    out_dir = _within_a_root(req.folder) if req.folder else summary.parent
    if out_dir is None or not out_dir.is_dir():
        raise HTTPException(403, "That folder is outside the shares this service may write.")
    cmd = [sys.executable, str(_REPO_ROOT / "src" / "client_quote_html.py"),
           "--json", str(summary), "--out-dir", str(out_dir)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except Exception as exc:                                     # noqa: BLE001
        raise HTTPException(502, f"The quote generator could not be run: {exc}")
    if proc.returncode != 0:
        raise HTTPException(
            502, (proc.stderr or proc.stdout or "The quote generator failed.").strip()[-800:])
    written = ""
    for line in (proc.stdout or "").splitlines():
        if line.startswith("Wrote quote:"):
            written = line.split(":", 1)[1].strip()
    return {"ok": True, "path": written,
            "released": bool(written) and quote_release.may_go_to_a_customer(written)}


class SplitScansRequest(BaseModel):
    """One run of the delivery-note splitter."""
    source: str = ""
    out: str = ""
    dry_run: bool = False
    since_days: int = 0
    recurse: bool = False


@router.post("/logistics/split-scans")
def logistics_split_scans(req: SplitScansRequest,
                          x_sdi_key: Optional[str] = Header(default=None)):
    """Split the day's scanned delivery notes into one PDF per note.

    James Gray, 21 September 2026: "to start with I can run manually, then we add it to the
    SDI Intelligence suite of apps for a user to run."

    THE SAME SCRIPT THE SCHEDULED TASK RUNS, not a second implementation of it. A button and
    a nightly task that read a document differently is two answers to one question, and the
    one nobody is watching is the one that goes wrong.

    RUNNING IT TWICE IS THE ORDINARY CASE, so it is safe: a note whose file is already on the
    share is recognised by its number and not written again. That is asked of the folder
    rather than of a record about the folder, which is why a button somebody leans on does
    not produce eleven copies of Tuesday.
    """
    _check_key(x_sdi_key)
    source = _within_a_root(req.source) if req.source else None
    if source is None or not source.is_dir():
        raise HTTPException(
            403, "That scan folder is outside the shares this service may read.")
    out = _within_a_root(req.out) if req.out else None
    if req.out and out is None:
        raise HTTPException(
            403, "That output folder is outside the shares this service may write.")

    cmd = [sys.executable,
           str(_REPO_ROOT / "tools" / "logistics" / "split_delivery_notes.py"),
           "--source", str(source)]
    if out is not None:
        cmd += ["--out", str(out)]
    if req.dry_run:
        cmd.append("--dry-run")
    if req.since_days and req.since_days > 0:
        cmd += ["--since", str(int(req.since_days))]
    if req.recurse:
        cmd.append("--recurse")
    try:
        # OCR IS SLOW AND THAT IS NORMAL. A forty-page batch is a few minutes; the limit is
        # here so a wedged tesseract cannot hold a worker open all afternoon.
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "The splitter took longer than 30 minutes and was stopped.")
    except Exception as exc:                                     # noqa: BLE001
        raise HTTPException(502, f"The splitter could not be run: {exc}")
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "The splitter failed.").strip()
        if "tesseract" in detail.lower():
            detail += ("  The scans have no text layer, so nothing can be read without "
                       "Tesseract on this machine's PATH.")
        raise HTTPException(502, detail[-1200:])
    lines = [l for l in (proc.stdout or "").splitlines() if l.strip()]
    return {"ok": True, "summary": lines[-1] if lines else "", "lines": lines}


@router.post("/release/withdraw")
def release_withdraw(req: ReleaseRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """Take an authorisation back. The next quote for this job is the portal copy again."""
    _check_key(x_sdi_key)
    folder = _within_a_root(req.folder)
    if folder is None:
        raise HTTPException(403, "That folder is outside the shares this service may write.")
    return {"ok": True, "withdrawn": quote_release.clear_release_record(folder, req.stem)}


# ── AI ESTIMATE SELF-RUNNING (D-588) ─────────────────────────────────────────────────
# The page's button is a switch held here; the watcher on the estimating machine
# (src/self_running.py) asks it on every beat and does the work. Defined BEFORE the
# catch-all GET /{run_id} below, so "self-running" is never read as a run id.

class SelfRunningSwitch(BaseModel):
    by: str = ""


# ONE SWITCH, KEPT IN ONE PLACE (D-651). The phone reaches SDI-App01 and the laptop's page
# reaches the laptop, and each service kept its own switch, so the two screens could say
# different things (3 Nov 2026: "The states of the web portal and the phone need to be in
# sync"). A service told SDI_SELF_RUNNING_HOME (the laptop's .env: http://10.0.0.5:8071)
# keeps no switch of its own: every self-running read, press and watcher beat is passed to
# that service and its answer returned, so every screen shows the same switch by
# construction. Unreachable is said plainly, never answered from a local copy, because a
# local copy is a second switch. A request already passed on is served where it lands, so
# a mistaken setting on SDI-App01 itself cannot loop.
_SR_FORWARDED = "X-SDI-Self-Running-Forwarded"


def _self_running_home(request: Request) -> str:
    if request.headers.get(_SR_FORWARDED):
        return ""
    return os.getenv("SDI_SELF_RUNNING_HOME", "").strip().rstrip("/")


def _self_running_at_home(home: str, method: str, tail: str = "",
                          body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    import urllib.error
    import urllib.request
    data = json.dumps(body or {}).encode("utf-8") if method == "POST" else None
    req = urllib.request.Request(
        f"{home}/api/estimate/self-running{tail}", data=data, method=method,
        headers={"Content-Type": "application/json", "X-SDI-Key": config.API_KEY or "",
                 _SR_FORWARDED: "1"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            out = json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            said = json.loads(exc.read().decode("utf-8") or "{}").get("detail") or ""
        except Exception:                                             # noqa: BLE001
            said = ""
        raise HTTPException(502, f"The self-running switch is kept on {home}, which refused "
                                 f"this ({exc.code}{': ' + str(said) if said else ''}).")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        raise HTTPException(503, f"The self-running switch is kept on {home} (SDI-App01), and "
                                 f"this machine cannot reach it ({reason}). Connect to the "
                                 f"office network or the VPN and try again.")
    if isinstance(out, dict):
        out["home"] = home
    return out


@router.get("/self-running")
def self_running_view(request: Request, x_sdi_key: Optional[str] = Header(default=None)):
    """The switch and the watcher as last heard from — what the page shows."""
    _check_key(x_sdi_key)
    home = _self_running_home(request)
    if home:
        return _self_running_at_home(home, "GET")
    return self_running_switch.view()


@router.post("/self-running/start")
def self_running_start(req: SelfRunningSwitch, request: Request,
                       x_sdi_key: Optional[str] = Header(default=None)):
    """Switch self-running on, and ask the watcher to read the sheet at once. Switching on
    with no watcher connected is allowed — it starts as soon as one reports — and says so."""
    who = _check_key(x_sdi_key)
    home = _self_running_home(request)
    if home:
        return _self_running_at_home(home, "POST", "/start", {"by": req.by or who})
    out = self_running_switch.switch(True, by=req.by or who)
    if not out["watcher"].get("connected"):
        out["note"] = ("Switched on, but no self-running watcher is connected: nothing will run "
                       "until it is started on the estimating machine "
                       "(tools\\start\\install-self-running-task.ps1).")
    return out


@router.post("/self-running/stop")
def self_running_stop(req: SelfRunningSwitch, request: Request,
                      x_sdi_key: Optional[str] = Header(default=None)):
    """Switch self-running off. The job in progress finishes on the portal; nothing more is
    queued."""
    who = _check_key(x_sdi_key)
    home = _self_running_home(request)
    if home:
        return _self_running_at_home(home, "POST", "/stop", {"by": req.by or who})
    return self_running_switch.switch(False, by=req.by or who)


class SelfRunningRerun(BaseModel):
    drawing: str
    customer: str = ""
    by: str = ""


@router.post("/self-running/rerun")
def self_running_rerun(req: SelfRunningRerun, request: Request,
                       x_sdi_key: Optional[str] = Header(default=None)):
    """Run one Self-Running job again: the watcher takes it on its next beat."""
    _check_key(x_sdi_key)
    home = _self_running_home(request)
    if home:
        return _self_running_at_home(home, "POST", "/rerun", req.dict())
    try:
        return self_running_switch.rerun(req.drawing, req.customer, by=req.by)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/self-running/heartbeat")
def self_running_heartbeat(report: Dict[str, Any], request: Request,
                           x_sdi_key: Optional[str] = Header(default=None)):
    """The watcher's beat. Answers {enabled, run_now}; keeps what it reported."""
    _check_key(x_sdi_key)
    home = _self_running_home(request)
    if home:
        return _self_running_at_home(home, "POST", "/heartbeat", report or {})
    return self_running_switch.heartbeat(report or {})



# A RE-RUN BY RUN ID IS DECLARED AFTER EVERY ROUTE WITH A FIXED NAME IN ITS PLACE (JG and the
# reviewer, 12 Nov 2026: "Could not ask for a re-run: That run is not on this service"). It sat
# above /self-running/rerun, so the Self-Running button's request was read as a re-run of a run
# called "self-running", found none, and was refused; nothing was queued. A test walks every
# route of this router and fails if a pattern can swallow a fixed path declared after it.
@router.post("/{run_id}/rerun")
def rerun(run_id: str, x_sdi_key: Optional[str] = Header(default=None)):
    """Queue a finished job again (see above). Returns how it was queued."""
    _check_key(x_sdi_key)
    with _LOCK:
        run = _RUNS.get(run_id)
        if run is None:
            raise HTTPException(404, "That run is not on this service.")
        if run.status in ("queued", "running"):
            raise HTTPException(409, f"{run.drawing_number} is still {run.status}: stop it first, or let it finish.")
        client, drawing, source = run.client, run.drawing_number, str(run.source or "")
        folder = Path(str(run.job_folder or ""))
        units, breaks = int(run.units), list(run.quantity_breaks or [])
        method, email = _rerun_method(run), ", ".join(run.email_to or []) or None
        bom_routes = bool(run.bom_routes_only)
    if source == "Self-Running":
        try:
            out = self_running_switch.rerun(drawing, client, by="Grid Control")
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        return {"ok": True, "how": "self_running", "drawing": drawing,
                "said": f"{drawing} handed back to Self-Running: it reads the Live Enquiry sheet and "
                        f"gathers the pack again on its next beat", "self_running": out}
    if not folder.is_dir():
        raise HTTPException(409, f"The inputs {drawing} ran from are no longer at {folder}: start it "
                                 f"again from the estimating page.")
    import shutil
    hold = _held_dir("rerun") / f"{safe_segment(drawing)[:40]}_{uuid.uuid4().hex[:6]}"
    copied = 0
    for p in sorted(folder.rglob("*")):
        if p.is_file() and not _STAGE_MARKER.fullmatch(p.name):
            dest = hold / p.relative_to(folder)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest)
            copied += 1
    brief_path = folder / _BRIEF_FILENAME
    brief = brief_path.read_text(encoding="utf-8", errors="replace") if brief_path.is_file() else ""
    if not copied and not brief.strip():
        raise HTTPException(409, f"{drawing}'s staged inputs are empty: start it again from the estimating page.")
    req = EstimateRequest(client=client, drawing_number=drawing, units=units, quantity_breaks=breaks,
                          job_folder=str(hold) if copied else None, method=method,
                          enquiry_brief=brief or None, email_to=email, bom_routes_only=bom_routes,
                          source=(source + " re-run").strip() if source else "Re-run")
    started = start(req, x_sdi_key=x_sdi_key)
    note = (" A TTI row re-run here does not write the tracker: run the pricer with --rows N "
            "--replace-costs for that." if source == "TTI batch" else "")
    return {"ok": True, "how": "queued", "drawing": drawing, "run_id": (started or {}).get("run_id"),
            "said": f"{drawing} queued again with the {copied} input file(s) its last run read, "
                    f"{units} off, method {method}.{note}"}


@router.get("/recipients")
def recipients_get(x_sdi_key: Optional[str] = Header(default=None)):
    """The list the estimating page pre-fills its box with."""
    _check_key(x_sdi_key)
    out = estimate_email.saved_recipients()
    out["smtp_configured"] = estimate_email.smtp_configured()
    out["sending"] = estimate_email.sending_state()
    return out


@router.post("/recipients")
def recipients_set(req: RecipientsRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """Change the saved default. Reports anything that was not an address rather than
    dropping it, because a saved list that is quietly one short is worse than a refusal."""
    _check_key(x_sdi_key)
    out = estimate_email.save_recipients(req.recipients)
    out["smtp_configured"] = estimate_email.smtp_configured()
    out["sending"] = estimate_email.sending_state()
    return out


class ProductCheckRequest(BaseModel):
    drawing_number: str = ""
    files: List[str] = []


def _product_identity():
    """The ENGINE's resolver, loaded by path. The service has its own `config`, so the
    engine's src folder is appended (never prepended) to the search path — nothing here can
    shadow a module the service already imports."""
    import importlib.util
    src = Path(__file__).resolve().parents[1] / "src"
    if str(src) not in sys.path:
        sys.path.append(str(src))
    spec = importlib.util.spec_from_file_location("sdi_product_identity",
                                                  src / "product_identity.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)                                     # type: ignore[union-attr]
    return mod


def _names_in(paths: List[str], limit: int = 2000) -> List[str]:
    """File names from what the page added: files as themselves, a folder as its contents
    (top level and one below — where a pack's drawings actually sit). Only inside the shares
    this service may read."""
    out: List[str] = []
    for raw in paths or []:
        p = _within_a_root(str(raw or ""))
        if p is None:
            # Outside the shares: the NAME is still what the estimator added, and the name is
            # all this check reads.
            out.append(str(raw or ""))
            continue
        try:
            if p.is_dir():
                for child in sorted(p.iterdir()):
                    if child.is_file():
                        out.append(child.name)
                    elif child.is_dir():
                        out.extend(g.name for g in sorted(child.iterdir()) if g.is_file())
                    if len(out) >= limit:
                        break
            else:
                out.append(p.name)
        except OSError:
            out.append(p.name)
    return out[:limit]


def _drawing_texts(paths: List[str]) -> Dict[str, str]:
    """Each drawing PDF's words, read out of process with the ENGINE's python (PyMuPDF), as
    the material step reads title blocks. Empty when it cannot be read here — never a guess."""
    import json as _json
    import subprocess
    resolved = [str(p) for p in (_within_a_root(str(r or "").strip()) for r in paths or [])
                if p is not None]
    if not resolved or not Path(_ENGINE_PYTHON).exists():
        return {}
    try:
        proc = subprocess.run([_ENGINE_PYTHON, _PRODUCT_CLI, "--texts", *resolved, "--json"],
                              capture_output=True, text=True, timeout=60)
        data = _json.loads(proc.stdout.strip().splitlines()[-1]) if proc.returncode == 0 else {}
    except (subprocess.TimeoutExpired, OSError, ValueError, IndexError):
        return {}
    texts = data.get("texts") if isinstance(data, dict) else None
    return texts if isinstance(texts, dict) else {}


@router.post("/product-check")
def product_check(req: ProductCheckRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """WHICH DRAWING WILL THIS RUN PRICE — answered before Run, with the engine's own resolver.

    James Gray, 23 Sep 2026: "we need to centre the job estimate around the drawing number
    entered into the estimating portal." The 11650-02 run priced the cabinet top because that
    is what 11650-02 names, set Tim's kit aside, and nobody could see it for forty minutes.
    None or several matches: the page asks the estimator to correct the number; it never
    picks one. One match beside other assemblies: the page names them, and guesses nothing."""
    _check_key(x_sdi_key)
    try:
        pi = _product_identity()
        names = _names_in(req.files)
        out = pi.resolve_product(req.drawing_number, names)
        # THE JOB NUMBER ALONE (D-337): which of the job's GAs is on top is in the drawings'
        # parts lists, not their names, so the drawings are read — by the engine's python,
        # which has the PDF reader. Where there is none, the name-only answer stands and the
        # run settles it from the same tables.
        if out.get("status") == "job" and not out.get("match"):
            texts = _drawing_texts(req.files)
            if texts:
                out = pi.resolve_product(req.drawing_number, names, texts=texts)
        return out
    except Exception as exc:                                         # noqa: BLE001
        return {"status": "unchecked", "declared": req.drawing_number, "match": None,
                "matches": [], "others": [],
                "message": f"The Drawing Number could not be checked ({type(exc).__name__})."}


# ── THE PRE-RUN MATERIAL STEP (D-313) ──────────────────────────────────────────────────
#
# "PDF/PNG-only jobs often state materials the engine cannot resolve or that estimating wants
# costed differently." The page shows what each part's sheet states — material, thickness,
# finish, and where each came from — and the questions the wording raises ("The drawings say
# 'PLAIN CARBON STEEL'. Cost it as Mild Steel?"). The estimator answers from controlled lists;
# the answers become the job's answers file, which the engine already reads at its own ranks.
def _material_module():
    """src/material_confirmation, loaded by path like the product resolver. Pure python: the
    checking and writing need no PDF library, so this runs on the service anywhere."""
    import importlib.util
    src = Path(__file__).resolve().parents[1] / "src"
    if str(src) not in sys.path:
        sys.path.append(str(src))
    spec = importlib.util.spec_from_file_location("sdi_material_confirmation",
                                                  src / "material_confirmation.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)                                     # type: ignore[union-attr]
    return mod


def _read_materials(paths: List[str]) -> Dict[str, Any]:
    """What the pack states, read out of process with the ENGINE's python — the one with
    PyMuPDF — exactly as printing does. A machine without the engine says so; it never
    guesses a reading."""
    import json as _json
    import subprocess
    resolved = []
    for raw in paths or []:
        ok = _within_a_root(str(raw).strip())
        if ok is None:
            raise HTTPException(
                403, f"That drawing is outside the shares this service may read: {raw}")
        resolved.append(str(ok))
    if not resolved:
        return {"status": "empty", "message": "Add the drawings first."}
    if not Path(_ENGINE_PYTHON).exists():
        return {"status": "unavailable",
                "message": "the drawings can only be read on the machine that runs "
                           "estimates (no engine python here)"}
    try:
        proc = subprocess.run([_ENGINE_PYTHON, _MATERIAL_CLI, "--read", *resolved, "--json"],
                              capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired:
        return {"status": "unavailable", "message": "reading the drawings took too long"}
    if proc.returncode != 0:
        return {"status": "unavailable",
                "message": f"the reader failed: {(proc.stderr or proc.stdout)[-300:]}"}
    try:
        data = _json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"status": "unavailable", "message": "the reader returned nothing usable"}
    return {"status": "ok", "reading": data.get("reading") or {},
            "vocabulary": data.get("vocabulary") or {}}


class MaterialReadRequest(BaseModel):
    files: List[str] = []


@router.post("/materials/read")
def materials_read(req: MaterialReadRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """Per part: what the sheets and DXF names state, the questions it raises, and the
    dropdowns. Nothing is written."""
    _check_key(x_sdi_key)
    out = _read_materials(req.files)
    if out.get("status") != "ok":
        out["vocabulary"] = _material_module().vocabulary(None)
    return out


class MaterialCheckRequest(BaseModel):
    drawing_number: str = ""
    reading: Dict[str, Any] = {}
    answers: Dict[str, Any] = {}


@router.post("/materials/check")
def materials_check(req: MaterialCheckRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """The answers as the run would take them, or the reasons they would be refused — so the
    page can show a missing reason before Run. The Run itself checks again, against the pack."""
    _check_key(x_sdi_key)
    data, errors = _material_module().build_answers(req.reading or {}, req.answers or {},
                                                    req.drawing_number or "")
    return {"ok": not errors, "errors": errors, "parts": (data or {}).get("parts") or {}}


# ── CUSTOMER CHANGES SINCE THE DRAWINGS (D-507) ────────────────────────────────────────
#
# "It happens sometimes and we don't have time to change the drawing pack." The estimator
# pastes the customer's e-mail; the engine reads it against the pack's own part list and
# proposes changes — part, field, what the drawing states, what is asked, the e-mail's words.
# Nothing is applied without a tick and a name, a change typed by hand needs a reason, and
# whatever this cannot change becomes a question on the book. Never a price.
_CHANGES_CLI = str(_REPO_ROOT / "src" / "customer_changes.py")


def _changes_module():
    """src/customer_changes, loaded by path like the material step. The checking and writing
    are pure python; only the e-mail read needs the engine (out of process)."""
    import importlib.util
    src = Path(__file__).resolve().parents[1] / "src"
    if str(src) not in sys.path:
        sys.path.append(str(src))
    spec = importlib.util.spec_from_file_location("sdi_customer_changes",
                                                  src / "customer_changes.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)                                     # type: ignore[union-attr]
    return mod


class ChangesReadRequest(BaseModel):
    files: List[str] = []
    email: str = ""


@router.post("/changes/read")
def changes_read(req: ChangesReadRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """The e-mail read against the drawings: proposed changes and open questions. Nothing is
    written. A machine without the engine says so, and the page still takes changes by hand."""
    import json as _json
    import subprocess
    _check_key(x_sdi_key)
    vocab = _changes_module().vocabulary()
    if not str(req.email or "").strip():
        return {"status": "empty", "message": "Paste the customer's e-mail first.",
                "changes": [], "questions": [], "vocabulary": vocab}
    resolved = []
    for raw in req.files or []:
        ok = _within_a_root(str(raw).strip())
        if ok is None:
            raise HTTPException(
                403, f"That drawing is outside the shares this service may read: {raw}")
        resolved.append(str(ok))
    if not Path(_ENGINE_PYTHON).exists():
        return {"status": "unavailable", "changes": [], "questions": [], "vocabulary": vocab,
                "message": "the e-mail can only be read on the machine that runs estimates "
                           "(no engine python here) — add the changes by hand"}
    try:
        proc = subprocess.run([_ENGINE_PYTHON, _CHANGES_CLI, "--read", *resolved],
                              input=str(req.email), capture_output=True, text=True,
                              encoding="utf-8", timeout=300)
    except subprocess.TimeoutExpired:
        return {"status": "unavailable", "changes": [], "questions": [], "vocabulary": vocab,
                "message": "reading the e-mail took too long — add the changes by hand"}
    if proc.returncode != 0:
        return {"status": "unavailable", "changes": [], "questions": [], "vocabulary": vocab,
                "message": f"the reader failed: {(proc.stderr or proc.stdout)[-300:]}"}
    try:
        data = _json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"status": "unavailable", "changes": [], "questions": [], "vocabulary": vocab,
                "message": "the reader returned nothing usable — add the changes by hand"}
    data.setdefault("vocabulary", vocab)
    return data


class ChangesCheckRequest(BaseModel):
    drawing_number: str = ""
    customer_changes: Dict[str, Any] = {}


@router.post("/changes/check")
def changes_check(req: ChangesCheckRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """The ticked changes as the run would take them, or why they would be refused — so the
    page shows a missing name or reason before Run. The Run checks again."""
    _check_key(x_sdi_key)
    data, errors = _changes_module().build_changes_file(req.customer_changes or {},
                                                        req.drawing_number or "")
    return {"ok": not errors, "errors": errors,
            "accepted": len((data or {}).get("changes") or []),
            "questions": len((data or {}).get("questions") or [])}


# ── THE MEMBER SCHEDULE, CHECKED AGAINST THE DRAWING (D-535) ────────────────────────────
#
# "Verify the member schedule against the PDF, then replay that accepted construction through
# pricing — not repeatedly ask Grok for another fresh design." The first way to file one was a
# JSON file edited in Notepad and copied onto the share by hand, which a re-run's staging then
# deleted. So it is made here, like the materials and the customer's changes: the last read
# (or the schedule already on file) loads into a table, the estimator corrects it against the
# drawing, ticks and names it, and the Run files it beside the pack. Never a price.

def _construction_module():
    """src/accepted_construction, loaded by path like the other steps — pure python, so this
    service checks a schedule by the run's own rules without carrying the engine."""
    import importlib.util
    src = Path(__file__).resolve().parents[1] / "src"
    spec = importlib.util.spec_from_file_location("sdi_accepted_construction",
                                                  src / "accepted_construction.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)                                     # type: ignore[union-attr]
    return mod


class ConstructionReadRequest(BaseModel):
    client: str = ""
    drawing_number: str = ""
    # A schedule file the estimator opened in the browser: shown as the table's rows and its
    # refusals, never filed — only a Run files a schedule.
    schedule: Optional[Dict[str, Any]] = None


@router.post("/construction/read")
def construction_read(req: ConstructionReadRequest,
                      x_sdi_key: Optional[str] = Header(default=None)):
    """For this client and job: the schedule the next LLM run would price, one set aside, and
    the last read's lines to start from. Reads the staged job folder; writes nothing."""
    _check_key(x_sdi_key)
    mod = _construction_module()
    if req.schedule is not None:
        return {"status": "ok", "opened": mod.schedule_view(req.schedule or {}),
                "vocabulary": mod.vocabulary()}
    client, drawing = safe_segment(req.client), safe_segment(req.drawing_number)
    if not client or not drawing:
        return {"status": "empty", "message": "Enter the client and the drawing number first.",
                "vocabulary": mod.vocabulary()}
    try:
        folder = staging.job_folder_for(client, drawing)
    except staging.StagingError as exc:
        return {"status": "unavailable", "message": str(exc), "vocabulary": mod.vocabulary()}
    if _within_a_root(str(folder)) is None:
        raise HTTPException(403, f"The staged job folder {folder} is outside the shares this "
                                 f"service may read.")
    if not Path(folder).is_dir():
        return {"status": "no_job", "folder": str(folder), "vocabulary": mod.vocabulary(),
                "message": "This job has not been run yet, so there is no read to start from — "
                           "run the LLM read once, or build the schedule line by line."}
    out = mod.on_file(folder, drawing)
    out.update({"status": "ok", "vocabulary": mod.vocabulary()})
    return out


class ConstructionCheckRequest(BaseModel):
    drawing_number: str = ""
    construction: Dict[str, Any] = {}


@router.post("/construction/check")
def construction_check(req: ConstructionCheckRequest,
                       x_sdi_key: Optional[str] = Header(default=None)):
    """The schedule as the run would take it, or every reason it would be refused — so the
    page shows a missing size or name before Run. The Run checks again."""
    _check_key(x_sdi_key)
    data, errors = _construction_module().build_file(req.construction or {},
                                                     safe_segment(req.drawing_number))
    return {"ok": not errors, "errors": errors, "lines": len((data or {}).get("parts") or [])}


class BriefRequest(BaseModel):
    """A run queued from a typed brief with no drawings (D-401) — the shape another site
    posts. `reference` is the enquiry or drawing number the job is filed under."""
    client: str
    reference: str
    units: int
    brief: str
    quantity_breaks: List[int] = []
    email_to: Optional[str] = None
    fresh_read: bool = False


@router.post("/brief")
def start_from_brief(req: BriefRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """Queue an LLM-only run from a brief alone. The same run as the page's LLM-only
    method with the brief box filled and nothing attached; the book reaches the estimators
    named in `email_to` and is fetched by run id from /{run_id}/deliverables/{name}."""
    if not str(req.brief or "").strip():
        raise HTTPException(400, "The brief is empty. Describe the product: what it is, its "
                                 "sizes, materials, finish and how many.")
    return start(EstimateRequest(client=req.client, drawing_number=req.reference,
                                 units=req.units, quantity_breaks=list(req.quantity_breaks),
                                 method="llm", enquiry_brief=req.brief, email_to=req.email_to,
                                 fresh_read=bool(req.fresh_read)),
                 x_sdi_key=x_sdi_key)


_SOURCES = {"self_running": "Self-Running", "tti": "TTI batch", "page": "Estimating page",
            "brief": "Brief", "parity": "Parity"}


def job_source(said: Any, caller: Any = "") -> str:
    """The words Grid Control shows for where a job came from: a known entry point by its name,
    a partner site by its key's name, else the estimating page."""
    key = str(said or "").strip().lower().replace("-", "_").replace(" ", "_")
    if key in _SOURCES:
        return _SOURCES[key]
    if str(said or "").strip():
        return str(said).strip()[:40]
    return f"Partner: {caller}" if str(caller or "").strip() else "Estimating page"


@router.post("")
def start(req: EstimateRequest, x_sdi_key: Optional[str] = Header(default=None)):
    _caller = _check_key(x_sdi_key)

    client = safe_segment(req.client)
    drawing = safe_segment(req.drawing_number)
    if not client or not drawing:
        raise HTTPException(400, "A client and a drawing number are both required.")
    if not isinstance(req.units, int) or req.units < 1:
        raise HTTPException(400, "Number of units must be a whole number of 1 or more.")
    # REFUSED HERE, BEFORE STAGING. A quantity list with a typo in it would otherwise reach
    # the runner and fail an hour in, on a folder that has already been rewritten.
    _breaks: List[int] = []
    for _q in (req.quantity_breaks or []):
        try:
            _n = int(_q)
        except (TypeError, ValueError):
            raise HTTPException(400, f"'{_q}' is not a number of units.")
        if _n < 1:
            raise HTTPException(400, "Every quantity must be 1 or more.")
        if _n != req.units and _n not in _breaks:
            _breaks.append(_n)
    if len(_breaks) > 12:
        raise HTTPException(400, "Twelve quantities is the most a run will file; each one "
                                 "is a workbook an estimator has to look at.")

    # CHECKED BEFORE ANYTHING IS STAGED. Staging clears and refills a folder on the share;
    # doing that and then refusing the run over a typo in one word leaves the estimator's
    # job folder rewritten for nothing.
    method = str(req.method or "both").strip().lower()
    # "deterministic" (D-753): the full engine with no language model reading the drawings and
    # no cached answer replayed — the SCRUM-194 reader test. Queued like "engine".
    if method not in RUN_METHODS:
        raise HTTPException(400, f"Unknown pricing method {req.method!r}. Use "
                                 f"{', '.join(sorted(RUN_METHODS))}.")
    # A MODE THAT NEEDS A READER NO CONNECTED RUNNER HAS IS REFUSED BEFORE STAGING.
    with _LOCK:
        _caps = [set(r.capabilities or []) for r in _online_runners()]
    if method == "docmgr" and _caps and not any("dm_extract" in c for c in _caps):
        raise HTTPException(503, "No connected runner holds the Document Manager licence key, so a "
                                 "Document-Manager-only run cannot read the models. Add "
                                 "SDI_SW_DOCMGR_KEY to the runner machine's .env and restart the runner.")
    if req.bom_routes_only and _caps and not any("bom_routes" in c for c in _caps):
        raise HTTPException(503, "The connected runner cannot run a BOMs & routes pre-run yet: restart "
                                 "it on the current build (.\\tools\\start\\restart-runner.ps1).")
    if req.concept_document and method != "llm":
        raise HTTPException(400, "Client-document costing requires the LLM read method.")
    _ref_docs = [Path(str(f)).name for f in (req.reference_documents or [])
                 if str(f or "").strip()]
    # A DECLARED REFERENCE DOCUMENT RIDES EVERY METHOD (D-599a, SCRUM-107). The engine holds a
    # declared file out of every reader on any run (D-474) and gives its words to the vision
    # read; refused here, an estimate of the HPP pack had to drop the screen maker's guide or
    # read it as part of the product.
    if req.construction and method != "llm":
        raise HTTPException(400, "A member schedule rides on the LLM read method only.")
    if _ref_docs and req.files:
        _file_names = {Path(str(f)).name for f in req.files if str(f or "").strip()}
        _unknown = sorted(set(_ref_docs) - _file_names)
        if _unknown:
            raise HTTPException(400, f"These reference documents are not among the submitted "
                                     f"files: {', '.join(_unknown)}.")
        if _file_names and set(_ref_docs) >= _file_names:
            raise HTTPException(400, "Every submitted document is declared reference/standards "
                                     "— there is no product to cost. A standards manual states "
                                     "requirements; stage the product's pack or brief beside "
                                     "it, or untick one.")

    # CHECKED BEFORE ANYTHING IS STAGED, for the same reason `method` is: a typo in an
    # address should not cost the estimator a rewritten job folder. Reported rather than
    # dropped — an estimate going to three people when four were asked for is exactly the
    # kind of failure nobody notices.
    _email_to, _email_bad = estimate_email.parse_recipients(req.email_to)
    if _email_bad:
        raise HTTPException(
            400, f"These are not email addresses: {', '.join(_email_bad)}. Correct them, or "
                 f"clear the box to send the estimate to nobody.")

    # THE DRAWINGS ARE STAGED, AND THE STAGED FOLDER IS THE JOB.
    #
    # Selection used to mean almost nothing. The picks were used to derive a common parent and
    # then discarded; the runner got the FOLDER and priced everything in it. Three drawings
    # chosen out of twelve produced an estimate built from twelve, and no line said so. It also
    # made two sources impossible to combine: a Document Manager extract and the estimating
    # share are different parents, so the run was refused outright.
    #
    # So every selected drawing is copied into one folder per client and job, and THAT is what
    # the engine reads. Selection means selection, two sources merge, and the folder is a
    # durable record of exactly which drawings produced a number.
    _sources: List[str] = []
    if req.job_folder and str(req.job_folder).strip():
        _sources.append(str(req.job_folder).strip())
    _sources += [str(f).strip() for f in (req.files or []) if str(f).strip()]
    # A BRIEF ALONE IS A PACK (D-401) — on the LLM method only, because the drawing readers
    # have nothing to read and the concept read is the one reader a brief can feed.
    _brief_only = (not _sources and method == "llm"
                   and bool(str(req.enquiry_brief or "").strip()))
    if not _sources and not _brief_only:
        raise HTTPException(400, "Add a job folder, or the drawings for this job — or, for "
                                 "an LLM-only read, an enquiry brief with no drawings.")

    # Everything the page offers has already come from a listing this service produced, but it
    # arrives back over HTTP and is checked again — the page can be bypassed.
    for _src in _sources:
        if _within_a_root(_src) is None:
            raise HTTPException(
                403, f"That drawing is outside the shares this service may read: {_src}")

    # BEFORE ANYTHING IS DELETED. Staging clears this job's folder, and clearing it under a
    # run that is reading it is the one way to quietly corrupt an estimate that was going
    # perfectly well. So the same job twice is refused while the first is still live, and the
    # refusal names the run holding it in the form the page knows how to offer a release for.
    with _LOCK:
        _expire_dead_claims()
        dup = _active_run_for(client, drawing)
    if dup is not None:
        _for = int(time.time() - (dup.started_at or dup.queued_at or time.time()))
        raise HTTPException(
            409,
            f"{drawing} for {client} is already {dup.status} ({_for}s). Running it again now "
            f"would replace the drawings that run is reading, so it is refused. Wait for it "
            f"to finish, or release it: POST /api/estimate/{dup.run_id}/abandon")

    # THE MATERIAL CONFIRMATION IS CHECKED BEFORE STAGING, against the pack itself, read
    # again here rather than taken back from the page: the reading decides which answers
    # override a drawing and need a reason, and a reading that came back over HTTP could say
    # anything. A refused answer costs the estimator nothing, because nothing has moved yet.
    _material_file: Optional[Dict[str, Any]] = None
    if req.material_answers:
        _mread = _read_materials([str(s) for s in _sources])
        if _mread.get("status") != "ok":
            raise HTTPException(
                503, "The material confirmation could not be checked against the drawings: "
                     + str(_mread.get("message") or "the pack could not be read")
                     + ". Run without it, or try again on the machine with the engine.")
        _mfile, _merrs = _material_module().build_answers(
            _mread["reading"], req.material_answers, drawing)
        if _merrs:
            raise HTTPException(400, "Material confirmation not accepted: " + "; ".join(_merrs))
        _material_file = _mfile

    # THE CUSTOMER'S CHANGES, CHECKED BEFORE STAGING for the same reason: a missing name or
    # reason is refused while nothing has moved. Part codes are not checked against the pack
    # here — the engine reports any code that matches no part, on the book.
    _changes_file: Optional[Dict[str, Any]] = None
    if req.customer_changes:
        _cfile, _cerrs = _changes_module().build_changes_file(req.customer_changes, drawing)
        if _cerrs:
            raise HTTPException(400, "Customer changes not accepted: " + "; ".join(_cerrs))
        _changes_file = _cfile or None

    # THE MEMBER SCHEDULE (D-535), CHECKED BEFORE STAGING by the rules the run applies: a line
    # with no section size or no name is refused while nothing has moved. LLM read only — a
    # drawing pack's readers measure the parts themselves.
    _construction_file: Optional[Dict[str, Any]] = None
    _construction_set_aside = False
    if req.construction:
        if req.construction.get("set_aside"):
            _construction_set_aside = True
        else:
            _kfile, _kerrs = _construction_module().build_file(req.construction, drawing)
            if _kerrs:
                raise HTTPException(400, "Member schedule not accepted: " + "; ".join(_kerrs))
            _construction_file = _kfile

    try:
        if _brief_only:
            staged = staging.stage_brief_only(client=client, drawing=drawing,
                                              brief=str(req.enquiry_brief or ""))
        else:
            staged = staging.stage(_sources, client=client, drawing=drawing)
    except staging.StagingDependencyError as exc:
        raise HTTPException(503, {"code": "brief_renderer_unavailable",
                                  "accepted": False, "message": str(exc)})
    except staging.StagingInUse as exc:
        raise HTTPException(409, str(exc))
    except staging.StagingError as exc:
        raise HTTPException(400, str(exc))
    except OSError as exc:
        # A share that has gone away, or an account without write rights on it. Say which,
        # because the two have completely different fixes.
        raise HTTPException(
            502, f"The drawings could not be staged to {staging.staging_root()} "
                 f"({type(exc).__name__}: {exc}). Check the share is reachable and writable.")
    folder = staged["folder"]
    # The pack manifest, reset for every submission like the markers below. A manifest that
    # cannot be written does not stop the estimate: the note then says none was saved.
    _pack_manifest = Path(folder) / "pack_manifest.json"
    try:
        if req.pack_manifest:
            _pack_manifest.write_text(json.dumps(req.pack_manifest, indent=1), encoding="utf-8")
        elif _pack_manifest.exists():
            _pack_manifest.unlink()
    except OSError as exc:
        print(f"[staging] the pack manifest of {drawing} was not filed: {exc}", flush=True)
    _document_marker = Path(folder) / "CONCEPT_DOCUMENT.json"
    try:
        if req.concept_document:
            _document_marker.write_text('{"mode": "client_document"}\n', encoding="utf-8")
        elif _document_marker.exists():
            _document_marker.unlink()
    except OSError as exc:
        raise HTTPException(502, f"Could not file the client-document mode: {exc}. Nothing queued.")
    # The reference-document declaration, beside it and under the same reset-every-run rule.
    _reference_marker = Path(folder) / "REFERENCE_DOCUMENTS.json"
    try:
        if _ref_docs:
            _reference_marker.write_text(
                json.dumps({"files": _ref_docs}) + "\n", encoding="utf-8")
        elif _reference_marker.exists():
            _reference_marker.unlink()
    except OSError as exc:
        raise HTTPException(502, f"Could not file the reference-document declaration: {exc}. "
                                 f"Nothing queued.")
    # The delivery declaration (D-524), under the same reset-every-run rule: the checkbox
    # and postcode from the Run form, written beside the drawings for the engine's DELIVERY
    # line and, when it lands, the per-mile delivery calculator.
    _delivery_marker = Path(folder) / "DELIVERY_DECLARED.json"
    try:
        if req.delivery and isinstance(req.delivery, dict) and \
                isinstance(req.delivery.get("requested"), bool):
            _delivery_marker.write_text(json.dumps({
                "requested": bool(req.delivery.get("requested")),
                "postcode": str(req.delivery.get("postcode") or "").strip().upper()[:16],
                "declared_on": "run_form",
            }) + "\n", encoding="utf-8")
        elif _delivery_marker.exists():
            _delivery_marker.unlink()
    except OSError as exc:
        raise HTTPException(502, f"Could not file the delivery declaration: {exc}. "
                                 f"Nothing queued.")
    # The partner marker (D-529), reset every run: only a run the partner endpoint queued
    # carries it, so a folder an API run once used gives a later portal run nothing extra.
    _partner_marker = Path(folder) / "PARTNER_API_RUN.json"
    try:
        if req.partner_api:
            _partner_marker.write_text(json.dumps({"queued_by": "partner_api"}) + "\n",
                                       encoding="utf-8")
        elif _partner_marker.exists():
            _partner_marker.unlink()
    except OSError as exc:
        raise HTTPException(502, f"Could not file the partner-run marker: {exc}. "
                                 f"Nothing queued.")
    # Written AFTER staging, because staging clears the folder. With no confirmation this run,
    # a file the portal wrote on an earlier run is removed, so an old answer cannot govern
    # a new job; a file somebody wrote by hand is left alone.
    try:
        _material_module().write_answers(folder, drawing, _material_file)
    except OSError as exc:
        if _material_file:
            raise HTTPException(
                502, f"The drawings were staged but the material confirmation could not be "
                     f"written beside them ({type(exc).__name__}: {exc}). Nothing was queued.")
    # The customer's changes, under the same rule: written after staging, and a file the
    # portal wrote on an earlier run is removed when this run carries none.
    try:
        _changes_module().write_changes(folder, drawing, _changes_file)
    except OSError as exc:
        if _changes_file:
            raise HTTPException(
                502, f"The drawings were staged but the customer changes could not be "
                     f"written beside them ({type(exc).__name__}: {exc}). Nothing was queued.")
    # The member schedule, after staging (which keeps one already on file as the job's own
    # data): filed, set aside, or — with neither asked — whatever is on file stands, and the
    # run's log says which below.
    _construction_status = "not_an_llm_read" if method != "llm" else "none"
    _construction_on_file: Optional[Dict[str, Any]] = None
    if method == "llm":
        _kmod = _construction_module()
        try:
            if _construction_file:
                _kmod.write(folder, drawing, _construction_file)
                _construction_status = "filed"
            elif _construction_set_aside:
                _construction_status = ("set_aside" if _kmod.set_aside(folder, drawing)
                                        else "none")
            _construction_on_file = (_kmod.on_file(folder, drawing) or {}).get("on_file")
            if _construction_on_file and _construction_status == "none":
                _construction_status = "on_file"
        except OSError as exc:
            raise HTTPException(
                502, f"The drawings were staged but the member schedule could not be filed "
                     f"beside them ({type(exc).__name__}: {exc}). Nothing was queued.")

    job = _within_a_root(folder)
    if job is None:
        raise HTTPException(
            403, f"The staging folder {folder} is outside the shares this service may read. "
                 f"Add SDI_STAGING_ROOT to SDI_FILE_ROOTS.")
    # NOTE: existence is NOT checked here. This service may not be able to see the
    # share at all — that is rather the point of a runner — so the runner checks,
    # and reports a missing folder as a failed run with a reason.

    # THE OPTIONAL PARITY PARTNER. Checked HERE, at the moment it is offered, rather than at the
    # far end of a forty-minute run: a path typo that surfaces after the estimate has finished
    # costs the whole run to correct, and the estimator has by then moved on.
    manual_wb = ""
    if req.manual_workbook and req.manual_workbook.strip():
        _mw = _within_a_root(req.manual_workbook.strip())
        if _mw is None:
            raise HTTPException(
                403, "That manual estimate is outside the shares this service may read.")
        if _mw.suffix.lower() not in (".xlsx", ".xlsm", ".xls"):
            raise HTTPException(
                400, f"The manual estimate must be a workbook (.xlsx, .xlsm, .xls) — "
                     f"got '{_mw.suffix}'.")
        manual_wb = str(_mw)

    root = Path(req.output_root) if req.output_root else OUTPUT_ROOT
    queued_at = time.time()
    drawing_folder = root / client / drawing
    out = drawing_folder / run_folder_name(queued_at, req.units)

    with _LOCK:
        _expire_dead_claims()
        if not _online_runners():
            raise HTTPException(
                503, "No estimating runner is connected, so there is nothing to run "
                     "this job. Start the runner on a machine with SOLIDWORKS and "
                     "Excel, then try again.")
        # A QUEUE THAT REFUSES WORK WHILE IT IS WORKING IS NOT A QUEUE.
        #
        # This raised 409 whenever anything was RUNNING, which made a hundred-drawing M&S
        # enquiry impossible to submit: the first drawing would be claimed within five
        # seconds and the other ninety-nine would all be refused. It also refused a second
        # ordinary job that could perfectly well have waited.
        #
        # The one-at-a-time rule is real -- two concurrent COM automations against one
        # desktop is not a supported thing to do -- but it is a rule about EXECUTION, and
        # claim() is where it is enforced: a runner is handed nothing while another run is
        # in progress. Queueing is not executing. The guard was in the wrong place, and the
        # cost of it being there was that the queue could only ever hold one thing.
        busy = _busy_runner()
        run = Run(run_id=uuid.uuid4().hex[:12], client=client, drawing_number=drawing,
                  units=int(req.units), quantity_breaks=list(_breaks),
                  job_folder=str(job), output_path=str(out),
                  manual_workbook=manual_wb, queued_at=queued_at,
                  compare_with_manual=bool(req.compare_with_manual) and not manual_wb,
                  llm_only=(method == "llm"),
                  fresh_read=bool(req.fresh_read) and method not in ("deterministic", "solidworks", "docmgr"),
                  deterministic_only=(method == "deterministic"),
                  reader_mode=method if method in READER_MODE_FLAG else "",
                  bom_routes_only=bool(req.bom_routes_only),
                  job_type="bom_routes" if req.bom_routes_only else "",
                  email_to=_email_to, email_quote=bool(req.email_quote),
                  requested_by=_caller, source=job_source(req.source, _caller),
                  job_title=str(req.job_title or "").strip()[:240],
                  source_row=(int(req.source_row) if req.source_row else None))
        # NOT QUEUED YET (D-607). A run in _RUNS can be claimed, and a runner polling between
        # here and the brief below would take a job whose brief was not yet filed and whose
        # scope was not yet recorded. It is queued once both are done.

    run.line(f"{drawing} · {client} · {run.units} off")
    if _caller:
        run.line(f"Queued by the {_caller} site under its own key.")
    if _brief_only:
        run.line("BRIEF ONLY: no drawings were given. The brief is staged as its own page and "
                 "read by the concept read as stated facts; every size and count on this book "
                 "comes from the brief or is an assumption the sheet names for confirmation.")
    if _email_to:
        run.line(f"On completion: emailed to {', '.join(_email_to)}"
                 + ("" if req.email_quote else " — the customer quote is not attached"))
    else:
        run.line("No recipients — the finished estimate will be filed, not sent.")
    if run.llm_only:
        # ON THE RUN'S OWN LOG, not only in the engine's console. The estimator watching this
        # page sees the log; the banner main.py prints scrolls past in a window nobody has
        # open. A workbook produced this way is indistinguishable from a real estimate once
        # it is sitting on the share.
        run.line("LLM-ONLY: read by the vision model alone — the deterministic BOM reader, "
                 "the DXF flat patterns and the SolidWorks extract are all OFF. This is a "
                 "MEASUREMENT of the model, not an estimate, and its total must not be "
                 "quoted or compared with a normal run's.")
    if getattr(run, "reader_mode", ""):
        run.line(READER_MODE_SAYS[run.reader_mode])
    if getattr(run, "bom_routes_only", False):
        run.line("PRE-RUN: the pack is read and the routes compiled as an estimate would, then "
                 "the run stops before the workbook. You get the BOMs and Routes (xlsx and page) "
                 "and the record; nothing priced is shown.")
    if getattr(run, "deterministic_only", False):
        run.line("DETERMINISTIC-ONLY: no language model reads the drawings and no cached "
                 "answer from one is reused (whole-pack read, vision BOM reader, page vision, "
                 "DXF interpretation, note scan and concept read all OFF). This TESTS the "
                 "drawing reader; it is not an estimate to quote.")
    # EVERY RUN FILES ITS OWN BRIEF, OR CLEARS A STALE ONE (D-598y). An estimate of a drawing
    # no reader can read falls back to the vision read (D-598g), and that read takes the brief;
    # filed only on LLM runs, a customer's change could never reach it. On a measured pack the
    # engine sets the brief aside and the book says so.
    _brief_status = _file_enquiry_brief(run, job, req.enquiry_brief)
    # A BRIEF THAT COULD NOT BE SAVED IS NOT QUEUED (D-607a). Queued, the run would read the
    # pack without the customer's words, or with a stale brief nobody typed for it. The run is
    # not in the queue yet, so refusing here leaves nothing a runner can claim.
    if _brief_status == "failed":
        raise HTTPException(500, (run.log[-1] if run.log else "The enquiry brief could not be "
                                  "saved.") + " The run was NOT queued. Check the job folder "
                                 "can be written, then run again.")
    # THE SCOPE AS SUBMITTED, kept on the run and said on its log (D-604).
    run.submitted_scope = submitted_scope(run, method, req.enquiry_brief, _brief_status,
                                          _ref_docs)
    run.line("SCOPE AS SUBMITTED — " + scope_sentence(run.submitted_scope))
    # QUEUED NOW, with its brief filed and its scope recorded, so no runner can claim it
    # without them (D-607).
    with _LOCK:
        _RUNS[run.run_id] = run
        _keep(run)
    # WHICH CONSTRUCTION THIS RUN PRICES, said where the estimator is looking (D-535): a
    # schedule on file changes what the run is, and a run that silently priced last week's
    # schedule — or silently asked the model again — is the failure this panel exists to end.
    if _construction_status == "set_aside":
        run.line("MEMBER SCHEDULE set aside — the model reads the drawing this run; the "
                 "schedule is kept beside the pack to start from again.")
    elif _construction_on_file and not _construction_on_file.get("problems"):
        _k = _construction_on_file
        run.line(f"MEMBER SCHEDULE {'filed' if _construction_status == 'filed' else 'on file'} "
                 f"— {len(_k.get('rows') or [])} line(s) accepted by {_k.get('accepted_by')}"
                 + (f" on {_k['accepted_on']}" if _k.get("accepted_on") else "")
                 + ". This run prices the schedule; the model is NOT asked to read the pack "
                   "(Fresh read does not change that). Set it aside in the Member schedule "
                   "panel to have the model read the drawing.")
        for _x in (_k.get("excluded") or [])[:4]:
            run.line(f"  not part of the product: {_x}")
    elif _construction_on_file:
        run.line("WARNING — a member schedule is on file but would be refused: "
                 + "; ".join(_construction_on_file.get("problems") or [])
                 + ". The model reads the drawing instead. Correct it in the Member "
                   "schedule panel.")
    if req.concept_document:
        run.line("CLIENT DOCUMENT: read extracted PDF text, all page images and the enquiry "
                 "brief together; infer a provisional BOM and route for ordinary costing.")
    if _ref_docs:
        run.line("REFERENCE DOCUMENTS: " + ", ".join(_ref_docs) + " — read as the customer's "
                 "standards: applicable requirements become named allowances, and the "
                 "objects they illustrate never become parts.")
    if run.fresh_read:
        # SAID, BECAUSE IT CHANGES WHAT THE ANSWER MEANS. A cached run repeats the last
        # answer exactly; this one may not, and "the number moved and nothing changed" is
        # otherwise the most alarming thing this page can show an estimator.
        run.line("FRESH READ: both LLM caches bypassed — every page goes to the model again. "
                 "The answer may differ from the last run on the same pack; that difference "
                 "is the measurement.")
    # THE PACK IS ALSO KEPT IN THE DROP-OFF FOLDER (JG and the reviewer, 12 Nov 2026): the
    # exact files just staged, under <client>\\<drawing> - <title>. It never stops the job; what
    # happened goes in this log and beside the staged drawings, where the note reads it.
    if not _brief_only:
        _run_log_drop_off(run, folder, client, drawing, str(req.job_title or ""), _sources,
                          left_out=list((staged or {}).get("skipped") or []))
    run.line(f"Staged    {staged['copied_count']} drawing(s) into {job}"
             + (f" (replaced {staged['replaced_count']} from a previous run)"
                if staged["replaced_count"] else ""))
    if staged.get("job_data_kept"):
        # THE JOB'S OWN DATA SURVIVED THE RE-STAGE, AND THE LOG SAYS WHICH (review of D-492).
        run.line(f"  kept      {', '.join(staged['job_data_kept'])} — the job's own data "
                 f"(estimator answers, the previous read's bill), carried across the re-stage")
    # SAY WHEN THE SOLIDWORKS EXTRACT CAME WITH IT, and say when it did not. Layer 0 applying
    # or not is the single biggest difference between two runs of the same pack, and it used to
    # be invisible either way.
    if staged.get("sidecars"):
        run.line(f"  carried   {', '.join(staged['sidecars'])} — the SOLIDWORKS extract "
                 f"applies to this run")
    elif staged.get("extract_carried_forward"):
        run.line("  kept      the extract the last run of this pack generated — the engine "
                 "re-checks it against the models and regenerates it if any have moved on")
    elif staged.get("native_staged"):
        # THIS LINE IS PRINTED WHEN THE JOB IS QUEUED, WHICH IS BEFORE THE ENGINE HAS HAD A
        # CHANCE TO DO ANYTHING. It used to say "no SOLIDWORKS extract found beside these
        # drawings — the job is costed from the drawings", and with the models sitting in the
        # pack that was simply wrong: the engine generates the extract itself, and the half
        # hour of silence that follows IS that read. Read at the top of a log it looks like a
        # verdict on the finished estimate, and a perfectly good SolidWorks-backed run was
        # written off as drawings-only on the strength of it.
        run.line(f"  {len(staged['native_staged'])} SOLIDWORKS model(s) came with the drawings "
                 f"and no extract yet — the runner reads them itself before costing anything. "
                 f"That read is the long silent stretch at the start of the run.")
    elif staged.get("native_unselected_count"):
        # THE ONE THAT IS WORTH A SENTENCE. The models are there; they were not on the list, so
        # the pack arrived without them and Layer 0 is off for a reason nobody chose.
        _where = ", ".join(staged.get("native_unselected_folders") or []) or "the same folder"
        run.line(f"  no SOLIDWORKS extract — but {staged['native_unselected_count']} model "
                 f"file(s) sit beside these drawings in {_where} and were not selected. "
                 f"The job is costed from the drawings alone: add the models to the selection "
                 f"(or select the folder) and the runner reads them itself.")
    else:
        run.line("  no SOLIDWORKS extract and no models beside these drawings — the job is "
                 "costed from the drawings")
    for _sk in staged["skipped"][:6]:
        run.line(f"  not staged: {Path(_sk['path']).name} — {_sk['reason']}")
    run.line(f"Reading   {job}")
    run.line(f"Filing to {out}")
    if manual_wb:
        run.line(f"Parity against {Path(manual_wb).name} — the bundle files with the "
                 f"deliverables")
    if busy is not None:
        run.line(f"Queued behind {busy.drawing_number} for {busy.client}, which has been "
                 f"running {int(time.time() - (busy.started_at or 0))}s. SOLIDWORKS and "
                 f"Excel are driven on one desktop, so estimates run one after another.")
    else:
        run.line("Queued — waiting for a runner to pick it up.")
    return {"run_id": run.run_id, "output_path": str(out),
            "drawing_folder": str(drawing_folder),
            "waiting_behind": busy.run_id if busy is not None else None,
            "enquiry_brief": _brief_status,
            "construction": _construction_status,
            "reference_documents": list(_ref_docs),
            "concept_document": bool(req.concept_document)}


@router.post("/llm")
async def start_llm_estimate(
    prompt: str = Form(...),
    image: Optional[UploadFile] = File(default=None),
    client: str = Form(default="SDI"),
    reference: str = Form(default=""),
    quantities: str = Form(default="1"),
    delivery_postcode: str = Form(default=""),
    x_sdi_key: Optional[str] = Header(default=None),
):
    """ONE CALL FOR A CONCEPT ESTIMATE (D-526): a prompt and an image in, a queued LLM run out.

    Built for a partner page (Muhammad's portal): the full /api/estimate endpoint wants file
    paths this service can already see, which a remote caller does not have. This one takes
    the image AS AN UPLOAD and the prompt AS THE ENQUIRY BRIEF, stages them, and queues the
    same LLM-only run the estimating page queues — nothing new is costed here, and every
    rule of that path holds: the figure is a MEASUREMENT of the model, not an estimate, the
    workbook says DRAFT, and the customer quotation stays behind the release gate. The
    caller polls GET /api/estimate/{run_id}, reads GET /{run_id}/summary, and downloads the
    deliverables by name — the covering-note HTML is the summarised estimate, ready to embed.
    """
    _check_key(x_sdi_key)
    _prompt = " ".join(str(prompt or "").split())
    if len(_prompt) < 10:
        raise HTTPException(400, "The prompt is the enquiry brief — say what the product is, "
                                 "its size, its materials and anything the image cannot show. "
                                 "A few words is not enough to estimate from.")
    if image is None or not (image.filename or "").strip():
        raise HTTPException(400, "An image of the product is required: PNG, JPG, WEBP or a "
                                 "PDF sheet, as multipart field 'image'.")
    _suffix = Path(str(image.filename)).suffix.lower()
    if _suffix not in {".png", ".jpg", ".jpeg", ".webp", ".pdf"}:
        raise HTTPException(400, f"{_suffix or 'that file'} is not an image the read accepts "
                                 f"— send PNG, JPG, WEBP or PDF.")
    _data = await image.read()
    if not _data:
        raise HTTPException(400, "The image upload is empty.")
    if len(_data) > 40 * 1024 * 1024:
        raise HTTPException(400, "The image is over 40 MB — send the sheet or render, not "
                                 "the whole pack archive.")
    _qs: List[int] = []
    for _t in re.split(r"[^0-9]+", str(quantities or "")):
        if _t:
            _n = int(_t)
            if not 1 <= _n <= 100000:
                raise HTTPException(400, f"Quantity {_n} is outside 1..100000.")
            _qs.append(_n)
    if not _qs:
        _qs = [1]
    # The reference is the folder and workbook name. A caller with an enquiry number gives
    # it; one without gets a timestamped one rather than a refusal — this path exists so a
    # person with nothing but a picture can still ask.
    _ref = safe_segment(reference) or time.strftime("ENQ-LLM-%d%H%M%S", time.gmtime())
    import tempfile
    _inbox = Path(tempfile.mkdtemp(prefix="llm_api_"))
    _img_name = (safe_segment(Path(str(image.filename)).stem) or "enquiry") + _suffix
    _img_path = _inbox / _img_name
    _img_path.write_bytes(_data)
    req = EstimateRequest(
        client=safe_segment(client) or "SDI", drawing_number=_ref,
        units=_qs[0], quantity_breaks=_qs[1:],
        files=[str(_img_path)], method="llm", fresh_read=False,
        enquiry_brief=_prompt, deliverables=True,
        delivery=({"requested": True, "postcode": str(delivery_postcode).strip()}
                  if str(delivery_postcode or "").strip() else None),
        partner_api=True,
    )
    try:
        out = dict(start(req, x_sdi_key))
    finally:
        # stage() copied the upload into the job folder; the temp inbox has done its job.
        import shutil
        shutil.rmtree(_inbox, ignore_errors=True)
    _rid = str(out.get("run_id") or "")
    out.update({
        "reference": _ref,
        "poll": f"/api/estimate/{_rid}",
        "summary": f"/api/estimate/{_rid}/summary",
        "note": ("Queued as an LLM-only concept read. Poll until status is 'done', then read "
                 "/summary for the figure, the embeddable covering note and the workbook "
                 "download. The figure is a measurement of the vision model, not a "
                 "quotation, and the workbook says so."),
    })
    return out


# ══ THE WALKTHROUGH PAGE (D-610) ═════════════════════════════════════════════
# Behind the e-mail's button: /estimating/walkthrough/<token> is the page; these are its data,
# its files and its question box. Keyed by the record on disk, so a link survives a restart.

def _walkthrough_or_404(token: str) -> Dict[str, Any]:
    rec = estimate_walkthrough.load(token)
    if rec is None:
        raise HTTPException(404, "This walkthrough is not known here. It was recorded by the "
                                 "service that ran the estimate; open the link on the SDI "
                                 "network, from the e-mail it came in.")
    return rec


def _relayed(request: Optional[Request], path: str,
             body: Optional[Dict[str, Any]] = None) -> Optional[Tuple[bytes, str, str]]:
    """A walkthrough this service does not hold, from another service on the grid; never a
    request that was itself relayed here."""
    import grid_peers
    if request is not None and request.headers.get(grid_peers.RELAY_HEADER):
        return None
    if estimate_walkthrough.load_token_ok(path):
        return grid_peers.relay(path, body)
    return None


@router.get("/walkthrough/{token}")
def walkthrough_view(token: str, request: Request = None,
                     x_sdi_key: Optional[str] = Header(default=None)):
    _check_key(x_sdi_key)
    if estimate_walkthrough.load(token) is None:
        got = _relayed(request, f"/api/estimate/walkthrough/{token}")
        if got is not None:
            return Response(content=got[0], media_type=got[1] or "application/json")
    return estimate_walkthrough.public_view(_walkthrough_or_404(token))


def _walkthrough_file_relayed(request: Optional[Request], token: str,
                              name: str) -> Optional[Response]:
    """One of a walkthrough's files from the service that holds it, when this one does not.
    THE SAME RELEASE GATE AS A LOCAL FILE (D-645): a quotation is checked here as well as there,
    from its own declaration, and one not released goes inline, sandboxed and marked
    portal, never as a download."""
    if estimate_walkthrough.load(token) is not None:
        return None
    got = _relayed(request, f"/api/estimate/walkthrough/{token}/file/{urllib.parse.quote(name)}")
    if got is None:
        return None
    content, media, disposition = got
    if quote_release.looks_like_a_quote(Path(name)):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            held = Path(tmp) / Path(name).name
            held.write_bytes(content)
            released = quote_release.may_go_to_a_customer(held)
        if not released:
            return Response(content=content, media_type=media,
                            headers={"Content-Disposition": f'inline; filename="{Path(name).name}"',
                                     "X-SDI-Quote-Release": "portal",
                                     "Content-Security-Policy":
                                         "sandbox allow-downloads allow-popups"})
    return Response(content=content, media_type=media,
                    headers={"Content-Disposition": disposition} if disposition else {})


@router.get("/walkthrough/{token}/file/{name}")
def walkthrough_file(token: str, name: str, request: Request = None,
                     x_sdi_key: Optional[str] = Header(default=None)):
    """One of the run's own files, by name, as listed in its record; nothing else."""
    _check_key(x_sdi_key)
    relayed = _walkthrough_file_relayed(request, token, name)
    if relayed is not None:
        return relayed
    path = estimate_walkthrough.file_for(_walkthrough_or_404(token), name)
    if path is None:
        raise HTTPException(404, f"{name!r} is not one of this estimate's files, or it has "
                                 f"been moved.")
    media, _ = mimetypes.guess_type(path.name)
    # THE PORTAL CLIENT ESTIMATE, EVERY TIME (D-645). A quotation not yet released for a
    # customer is served to read, as /api/file serves it: in the browser, sandboxed, marked as
    # the portal working copy, never as a download to forward. Released ones are files.
    if quote_release.looks_like_a_quote(path) and not quote_release.may_go_to_a_customer(path):
        return FileResponse(str(path), media_type=media or "application/octet-stream",
                            filename=path.name, content_disposition_type="inline",
                            headers={"X-SDI-Quote-Release": "portal",
                                     "Content-Security-Policy":
                                         "sandbox allow-downloads allow-popups"})
    return FileResponse(str(path), media_type=media or "application/octet-stream",
                        filename=path.name)


# ── ONE COMPLETED-ESTIMATES LIST, AND EACH RUN'S FILED BUNDLE (13 Nov 2026) ──────────────
# JG: "We should not need to identify a runner or search two folders." Every finished
# estimate this service knows, whichever runner ran it, with its bundle on the share checked.
_COMPLETED: Dict[str, Any] = {"at": 0.0, "body": None}
_COMPLETED_LOCK = threading.Lock()
_COMPLETED_SECONDS = 45.0


@router.get("/wall/completed")
def wall_completed(refresh: bool = False, x_sdi_key: Optional[str] = Header(default=None)):
    _check_key(x_sdi_key)
    with _COMPLETED_LOCK:
        if (not refresh and _COMPLETED["body"] is not None
                and time.time() - _COMPLETED["at"] < _COMPLETED_SECONDS):
            return _COMPLETED["body"]
        with _LOCK:
            # A RUN THAT FINISHED BEFORE THIS LIST EXISTED GETS ITS LINK NOW. Making the record
            # reads nothing and changes no file of the run; nothing is sent.
            for r in _RUNS.values():
                if (not r.job_type and r.status == "done" and not r.bundle_token
                        and r.output_path):
                    try:
                        r.bundle_token = bundle_link.make(r.as_json())
                        _keep(r)
                    except OSError:
                        pass
            runs = [r.as_json() for r in _RUNS.values()]
        rows = bundle_link.completed(runs)          # the share is looked at outside the lock
        body = {"rows": rows, "read_at": time.time(),
                "counts": {"completed": sum(1 for x in rows if x["outcome"] == "completed"),
                           "verified": sum(1 for x in rows if x["bundle_state"] == "verified"),
                           "incomplete": sum(1 for x in rows if x["bundle_state"] == "INCOMPLETE"),
                           "not_checked": sum(1 for x in rows if x["bundle_state"] == "NOT CHECKED"),
                           "did_not_finish": sum(1 for x in rows if x["outcome"] != "completed")},
                "bundle_root": str(OUTPUT_ROOT)}
        _COMPLETED.update(at=time.time(), body=body)
        return body


def _bundle_relayed(request: Optional[Request], path: str) -> Optional[Tuple[bytes, str, str]]:
    import grid_peers
    if request is not None and request.headers.get(grid_peers.RELAY_HEADER):
        return None
    m = re.match(r"^/api/estimate/bundle/([^/]+)(?:/|$)", path)
    return grid_peers.relay(path) if m and bundle_link.token_ok(m.group(1)) else None


def _bundle_or_404(token: str) -> Dict[str, Any]:
    rec = bundle_link.load(token)
    if rec is None:
        raise HTTPException(404, "This bundle link is not known here. It was recorded by the "
                                 "service the run reported to; open it there.")
    return rec


@router.get("/bundle/{token}")
def bundle_view(token: str, request: Request = None,
                x_sdi_key: Optional[str] = Header(default=None)):
    _check_key(x_sdi_key)
    if bundle_link.load(token) is None:
        got = _bundle_relayed(request, f"/api/estimate/bundle/{token}")
        if got is not None:
            return Response(content=got[0], media_type=got[1] or "application/json")
    return bundle_link.view(_bundle_or_404(token))


@router.get("/bundle/{token}/file/{name}")
def bundle_file(token: str, name: str, request: Request = None,
                x_sdi_key: Optional[str] = Header(default=None)):
    """One of the bundle's own files, by exact name; nothing else. A quotation not yet
    released is read in the browser, never downloaded: the same gate as /api/file."""
    _check_key(x_sdi_key)
    if bundle_link.load(token) is None:
        got = _bundle_relayed(request, f"/api/estimate/bundle/{token}/file/{urllib.parse.quote(name)}")
        if got is not None:
            content, media, disposition = got
            if quote_release.looks_like_a_quote(Path(name)):
                import tempfile
                with tempfile.TemporaryDirectory() as tmp:
                    held = Path(tmp) / Path(name).name
                    held.write_bytes(content)
                    released = quote_release.may_go_to_a_customer(held)
                if not released:
                    return Response(content=content, media_type=media,
                                    headers={"Content-Disposition": f'inline; filename="{Path(name).name}"',
                                             "X-SDI-Quote-Release": "portal",
                                             "Content-Security-Policy": "sandbox allow-downloads allow-popups"})
            return Response(content=content, media_type=media,
                            headers={"Content-Disposition": disposition} if disposition else {})
    path = bundle_link.file_for(_bundle_or_404(token), name)
    if path is None:
        raise HTTPException(404, f"{name!r} is not one of this bundle's files, or it has been moved.")
    media, _ = mimetypes.guess_type(path.name)
    if quote_release.looks_like_a_quote(path) and not quote_release.may_go_to_a_customer(path):
        return FileResponse(str(path), media_type=media or "application/octet-stream",
                            filename=path.name, content_disposition_type="inline",
                            headers={"X-SDI-Quote-Release": "portal",
                                     "Content-Security-Policy": "sandbox allow-downloads allow-popups"})
    return FileResponse(str(path), media_type=media or "application/octet-stream",
                        filename=path.name)


# ── THE PACK A RUN WAS GIVEN (13 Nov 2026) ───────────────────────────────────────────────
# Behind the link in the e-mail and the filed note: /estimating/pack/<token> is the page;
# these are its data and its files. Only the files the kept pack's manifest lists.
def _pack_relayed(request: Optional[Request], path: str) -> Optional[Tuple[bytes, str, str]]:
    import grid_peers
    if request is not None and request.headers.get(grid_peers.RELAY_HEADER):
        return None
    m = re.match(r"^/api/estimate/pack/([^/]+)(?:/|$)", path)
    return grid_peers.relay(path) if m and pack_link.token_ok(m.group(1)) else None


def _pack_or_404(token: str) -> Dict[str, Any]:
    rec = pack_link.load(token)
    if rec is None:
        raise HTTPException(404, "This drawing pack link is not known here. It was recorded by "
                                 "the service that queued the run; open it there.")
    return rec


@router.get("/pack/{token}")
def pack_view(token: str, request: Request = None,
              x_sdi_key: Optional[str] = Header(default=None)):
    _check_key(x_sdi_key)
    if pack_link.load(token) is None:
        got = _pack_relayed(request, f"/api/estimate/pack/{token}")
        if got is not None:
            return Response(content=got[0], media_type=got[1] or "application/json")
    return pack_link.view(_pack_or_404(token))


@router.get("/pack/{token}/file/{name:path}")
def pack_file(token: str, name: str, request: Request = None,
              x_sdi_key: Optional[str] = Header(default=None)):
    """One of the kept pack's own files, as its manifest lists it; nothing else."""
    _check_key(x_sdi_key)
    if pack_link.load(token) is None:
        got = _pack_relayed(request, f"/api/estimate/pack/{token}/file/{urllib.parse.quote(name)}")
        if got is not None:
            return Response(content=got[0], media_type=got[1],
                            headers={"Content-Disposition": got[2]} if got[2] else {})
    path = pack_link.file_for(_pack_or_404(token), name)
    if path is None:
        raise HTTPException(404, f"{name!r} is not one of this pack's files, or it has been moved.")
    media, _ = mimetypes.guess_type(path.name)
    # A PACK IS DRAWINGS AND MODELS, NEVER A QUOTATION. Should one ever sit in a pack, it is
    # held by the same gate as everywhere else: read in the browser, never downloaded.
    if quote_release.looks_like_a_quote(path) and not quote_release.may_go_to_a_customer(path):
        return FileResponse(str(path), media_type=media or "application/octet-stream",
                            filename=path.name, content_disposition_type="inline",
                            headers={"X-SDI-Quote-Release": "portal",
                                     "Content-Security-Policy": "sandbox allow-downloads allow-popups"})
    return FileResponse(str(path), media_type=media or "application/octet-stream",
                        filename=path.name)


class AskRequest(BaseModel):
    question: str = ""


@router.post("/walkthrough/{token}/ask")
def walkthrough_ask(token: str, req: AskRequest, request: Request = None,
                    x_sdi_key: Optional[str] = Header(default=None)):
    """A question about the estimate, answered from its own record by the engine
    (src/estimate_qa.py), in its own interpreter like the other engine calls here."""
    _check_key(x_sdi_key)
    if estimate_walkthrough.load(token) is None:
        got = _relayed(request, f"/api/estimate/walkthrough/{token}/ask",
                       {"question": req.question})
        if got is not None:
            try:
                return json.loads(got[0].decode("utf-8"))
            except ValueError:
                pass
    rec = _walkthrough_or_404(token)
    question = str(req.question or "").strip()[:1000]
    if not question:
        raise HTTPException(400, "Type a question about the estimate first.")
    if not Path(_ENGINE_PYTHON).exists():
        return {"status": "unavailable",
                "answer": "Questions are answered on the machine that runs estimates, and "
                          "this one has no engine. Open the link on the estimating laptop."}
    # THE SHARED QUESTION SERVICE (D-616): the run's own files go, and the engine answers from
    # the single *_record.json among them, or says "record unavailable"; the run is named back.
    payload = {"question": question, "records": estimate_walkthrough.records_json(rec),
               "run_id": rec.get("run_id") or "",
               "commentary": estimate_walkthrough.commentary(rec),
               "quantity_prices": rec.get("quantity_prices") or [],
               "drawing_number": rec.get("drawing_number"), "client": rec.get("client")}
    try:
        proc = subprocess.run([_ENGINE_PYTHON, _QA_CLI], input=json.dumps(payload),
                              capture_output=True, text=True, encoding="utf-8", timeout=150)
    except subprocess.TimeoutExpired:
        return {"status": "unavailable", "answer": "The answer took too long. Ask again, or "
                                                   "more narrowly."}
    for line in reversed((proc.stdout or "").strip().splitlines()):
        try:
            got = json.loads(line)
        except ValueError:
            continue
        if isinstance(got, dict) and "answer" in got:
            return got
    return {"status": "unavailable",
            "answer": "No answer came back: " + ((proc.stderr or "").strip()[-300:]
                                                 or "the engine said nothing")}


@router.get("/{run_id}/summary")
def run_summary(run_id: str, x_sdi_key: Optional[str] = Header(default=None)):
    """A finished run reduced to what a partner page renders (D-526): the figure, the
    caveats, and each deliverable as a download URL — never a disk path. The covering-note
    HTML is the summarised estimate itself, written for a reader, self-contained and safe
    to embed; the workbook is the SDI estimate sheet."""
    _check_key(x_sdi_key)
    with _LOCK:
        run = _RUNS.get(run_id)
        items = list(run.deliverables) if run is not None else []
        log = list(run.log) if run is not None else []
    if run is None:
        raise HTTPException(404, "No such run. The service may have restarted.")
    stage, stages, timing = _partner_progress(run.status, log)
    delivs = []
    for d in items:
        _n = str((d or {}).get("name") or "")
        if _n:
            delivs.append({"name": _n,
                           "download": f"/api/estimate/{run_id}/deliverables/{_n}"})

    def _first(pred) -> Optional[str]:
        return next((d["download"] for d in delivs if pred(d["name"].lower())), None)

    return {
        "run_id": run_id,
        "status": run.status,
        "client": run.client,
        "drawing_number": run.drawing_number,
        "units": run.units,
        "unit_cost_gbp": run.engine_price_gbp,
        "provisional": _looks_provisional(run),
        "error": run.error or None,
        # Where the run is (reading → checking → pricing → workbook → filing → done), each
        # stage with the seconds since the engine started; and, once done, where the time
        # went: the phase table and every model call — count, seconds, cache hits, failures.
        "stage": stage,
        "stages": stages,
        "timing": timing,
        # The covering note is the summary a person wrote nothing for: the run's own
        # figure, open items and workings as one self-contained HTML page.
        "summary_html": _first(lambda n: "covering" in n and n.endswith(".html")),
        "workbook_xlsx": _first(lambda n: n.endswith(".xlsx")),
        "report_html": _first(lambda n: n.endswith(".html") and "covering" not in n),
        "deliverables": delivs,
        "caution": ("An LLM-only read is a measurement of the vision model, not an "
                    "estimate: it prices the work it can see and is silently short of "
                    "what it cannot. The total must not be quoted. The customer "
                    "quotation is withheld until an estimator releases it."),
    }


_API_STAGE_RE = re.compile(r"\[api-stage\]\s+(.+?)\s+\+(\d+)s\s*$")


def _partner_progress(status: str, log: List[str]) -> Tuple[str, List[Dict[str, Any]], Any]:
    """A partner run's stage, the stages it has passed with their elapsed seconds, and the
    timing data its engine printed at the end (D-529) — read from the run's own log lines."""
    stages: List[Dict[str, Any]] = []
    timing: Any = None
    for text in log or []:
        line = str(text or "")
        m = _API_STAGE_RE.search(line)
        if m:
            stages.append({"stage": m.group(1), "elapsed_s": int(m.group(2))})
            continue
        at = line.find("[api-timing] ")
        if at >= 0:
            try:
                timing = json.loads(line[at + len("[api-timing] "):])
            except ValueError:
                timing = None
    if status in ("done", "error", "cancelled"):
        current = status
    elif status == "queued" or not stages:
        current = "queued" if status == "queued" else "starting"
    else:
        current = stages[-1]["stage"]
    return current, stages, timing


@router.post("/override")
async def estimate_override(
    units: int = Form(...),
    drawing: str = Form(...),
    client: str = Form(...),
    file: Optional[UploadFile] = File(default=None),
    # THE SHEET IS USUALLY ALREADY ON THE SHARE, WHICH IS WHERE WE PUT IT.
    #
    # This accepted an upload and nothing else, so regenerating a quote from a run's own
    # workbook meant finding it on disk in Explorer first -- for a file this service had
    # written, to a folder this service can browse, and had just listed on the same page.
    # The parity card sitting directly above offers "Choose from share" on both of its
    # sides, so the panel read as though it had lost a capability it never had.
    #
    # A share path also skips the round trip entirely: the CLI takes a path, so there is no
    # upload, no temp file and no copy of an estimate sitting in the box's temp folder.
    share_path: Optional[str] = Form(default=None),
    x_sdi_key: Optional[str] = Header(default=None),
):
    """Regenerate a CLIENT QUOTE from an estimator's amended workbook — the manual-override path.

    The estimator uploads the sheet they edited (hours or days after the run) and re-enters the
    three facts a saved sheet cannot be trusted to carry: units, drawing number, client. This
    reads the estimator's own figure off that sheet and re-renders ONLY the client quote to the
    AISheets share, from where the portal serves it. No engine re-run, no drawing read, no change
    to the job report or provenance tab. Runs the regenerator out of process (config isolation).
    """
    _check_key(x_sdi_key)

    _shared = (share_path or "").strip()
    if bool(_shared) == bool(file is not None and (file.filename or "").strip()):
        raise HTTPException(
            status_code=400,
            detail="Choose the amended workbook either from the share or as an upload — "
                   "one of the two, not both and not neither.")

    import json as _json
    import subprocess
    import tempfile
    from urllib.parse import quote as _urlquote

    tf = None
    if _shared:
        # NEVER A BARE PATH FROM THE PAGE. Same gate as every other share read here: it must
        # resolve inside a configured root, or this becomes a way to hand the engine any file
        # on the server that the service account can open.
        _ok = _within_a_root(_shared)
        if _ok is None:
            raise HTTPException(
                status_code=400,
                detail=f"That workbook is outside the folders this service is allowed to "
                       f"read: {_shared}")
        if _ok.suffix.lower() != ".xlsx":
            raise HTTPException(status_code=415, detail="Only .xlsx workbooks are accepted")
        if not _ok.is_file():
            raise HTTPException(status_code=404, detail=f"No workbook at {_shared}")
        _workbook = str(_ok)
    else:
        name = (file.filename or "").strip()
        if not name.lower().endswith(".xlsx"):
            raise HTTPException(status_code=415, detail="Only .xlsx workbooks are accepted")
        # Read with a hard cap so a huge upload cannot exhaust the box's memory or disk.
        data = await file.read(_MAX_OVERRIDE_UPLOAD_BYTES + 1)
        if len(data) > _MAX_OVERRIDE_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"Workbook exceeds {_MAX_OVERRIDE_UPLOAD_BYTES // (1024 * 1024)} MB")
        if not data:
            raise HTTPException(status_code=400, detail="The uploaded workbook is empty")
        tf = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
        tf.write(data)
        tf.close()
        _workbook = tf.name

    try:
        # Write BOTH deliverables to the same share this service serves files from, so the
        # portal can display the quote straight away and the paths never leave the allowed root.
        cmd = [_ENGINE_PYTHON, _OVERRIDE_CLI, "--workbook", _workbook,
               "--units", str(units), "--drawing", drawing, "--client", client,
               "--quote-dir", str(OUTPUT_ROOT), "--override-xlsx-dir", str(OUTPUT_ROOT),
               "--json"]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            raise HTTPException(status_code=504, detail="Quote regeneration timed out")
        except FileNotFoundError:
            raise HTTPException(
                status_code=500,
                detail=f"Engine python not found at {_ENGINE_PYTHON} — set SDI_ENGINE_PYTHON")
        if proc.returncode != 0:
            # The CLI surfaces a plain ValueError for a bad/uncalculated sheet or a missing
            # field — hand its last line to the estimator as a 400, not a 500.
            msg = (proc.stderr or proc.stdout or "override failed").strip()
            last = msg.splitlines()[-1][:300] if msg else "override failed"
            raise HTTPException(status_code=400, detail=last)
        line = next((ln for ln in reversed(proc.stdout.splitlines())
                     if ln.strip().startswith("{")), "")
        result = _json.loads(line) if line else {}
    finally:
        # ONLY OUR OWN TEMP FILE. tf is None when the workbook came off the share, and
        # unlinking there would DELETE THE ESTIMATOR'S SHEET off the AISheets folder as a
        # side effect of reading it.
        if tf is not None:
            try:
                os.unlink(tf.name)
            except OSError:
                pass

    quote_html = result.get("quote_html")
    return {
        "manual_override": True,
        "quote_html": quote_html,
        # A ready-to-open link the portal can drop straight into its viewable list.
        "quote_url": (f"/api/file?path={_urlquote(quote_html)}" if quote_html else None),
        "override_xlsx": result.get("override_xlsx"),
        "units": units, "drawing": drawing, "client": client,
        "price": result.get("price"), "price_source": result.get("price_source"),
        "sell_price": result.get("sell_price"), "unit_cost": result.get("unit_cost"),
        # IS THIS THE WHOLE QUOTE? False means the job's own summary was not found, so the
        # quotation carries the estimator's price but none of the engine's reading of the
        # drawings -- no GA image, "Material: As drawing", two generic operations. It looks
        # like a finished document and it is a thin one, so the page has to be able to say so.
        "source_summary_found": bool(result.get("source_summary_found")),
        "source_summary_stem": result.get("source_summary_stem"),
    }


# ── Parity: the AI estimate against the manual one ───────────────────────────
#
# TWO WAYS IN, BECAUSE THERE ARE TWO MOMENTS WHEN THE COMPARISON IS WANTED.
#
#   1. AFTER THE FACT — a job already run, and the manual estimate that exists for it. Both
#      sides come from the share, picked in the file browser. This is how the back catalogue
#      gets compared, and it is the only way to build parity evidence for jobs already issued.
#   2. AT RUN TIME — the estimator attaches their manual sheet to a fresh run, and the bundle
#      lands with the other deliverables. See EstimateRequest.manual_workbook.
#
# This endpoint serves (1). Either side may be a path on the share OR an upload, because a
# manual estimate is very often sitting in somebody's mail rather than filed yet, and telling an
# estimator to save it to the share first is how a feature goes unused.
#
# It runs on THIS box, not on a runner: parity reads two files and does arithmetic. It needs no
# SOLIDWORKS seat and no drawing read, so it must not queue behind a forty-minute estimate.
_MAX_PARITY_UPLOAD_BYTES = int(os.getenv("SDI_MAX_PARITY_UPLOAD_MB", "20")) * 1024 * 1024
_AI_SUFFIXES = (".json", ".xlsx", ".xlsm")
_MANUAL_SUFFIXES = (".xlsx", ".xlsm", ".xls")


async def _side_to_path(upload: Optional[UploadFile], path: Optional[str],
                        *, label: str, suffixes: tuple, stack: list) -> str:
    """One side of the comparison as a path on disk, from either an upload or the share.

    Uploads are spooled into a temp DIRECTORY, under the name the estimator's file actually had.
    That directory is registered on `stack` for the caller to remove; share paths are checked
    against the allowed roots exactly as every other file endpoint is, so this cannot become a
    way to read C:\Windows.

    THE NAME IS NOT COSMETIC. The AI side of a parity report is the engine's SUMMARY, and when an
    estimator hands us the workbook instead - which is what they were sent, so it is what they
    reach for - the summary is resolved from the workbook's filename: '1057502_20260824_162345.xlsx'
    means '1057502.json'. Spooling to tempfile's own random name threw that away, so every uploaded
    AI workbook resolved to 'tmpq7x3k1a9.json', which exists nowhere. The upload route could not
    do the one thing the resolver was written to make possible, and it failed with a message
    quoting a temp path the estimator has never seen.
    """
    if upload is not None and (upload.filename or "").strip():
        name = (upload.filename or "").strip()
        if not name.lower().endswith(suffixes):
            raise HTTPException(
                status_code=415,
                detail=f"The {label} must be one of {', '.join(suffixes)} — got '{name}'")
        data = await upload.read(_MAX_PARITY_UPLOAD_BYTES + 1)
        if len(data) > _MAX_PARITY_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"The {label} exceeds {_MAX_PARITY_UPLOAD_BYTES // (1024 * 1024)} MB")
        if not data:
            raise HTTPException(status_code=400, detail=f"The uploaded {label} is empty")
        import tempfile
        # Take the basename only, and only from the parts of it we control: a browser is not
        # obliged to send a clean name, and this one is used to build a path.
        safe = re.sub(r"[^A-Za-z0-9._ +-]", "_", Path(name.replace("\\", "/")).name).lstrip(".")
        if not safe.lower().endswith(suffixes):        # sanitising must not smuggle past the gate
            raise HTTPException(
                status_code=415,
                detail=f"The {label} must be one of {', '.join(suffixes)} — got '{name}'")
        tmpdir = tempfile.mkdtemp(prefix="sdi_parity_")
        stack.append(tmpdir)
        dest = Path(tmpdir) / safe
        dest.write_bytes(data)
        return str(dest)

    if path and path.strip():
        resolved = _within_a_root(path.strip())
        if resolved is None:
            raise HTTPException(
                status_code=403,
                detail=f"That {label} is outside the shares this service may read.")
        if not resolved.is_file():
            raise HTTPException(status_code=404, detail=f"The {label} was not found: {path}")
        return str(resolved)

    raise HTTPException(status_code=400, detail=f"No {label} was given.")


@router.post("/parity")
async def estimate_parity(
    ai_file: Optional[UploadFile] = File(default=None),
    manual_file: Optional[UploadFile] = File(default=None),
    ai_path: Optional[str] = Form(default=None),
    manual_path: Optional[str] = Form(default=None),
    read_via_excel: bool = Form(default=False),
    x_sdi_key: Optional[str] = Header(default=None),
):
    """Compare one AI estimate against one manual estimate and return the bundle.

    The AI side may be the engine's summary JSON or its own workbook — the workbook's summary is
    resolved from its filename, because an estimator reaches for the spreadsheet they were sent,
    not for a JSON they have never seen.
    """
    _check_key(x_sdi_key)

    import json as _json
    import subprocess
    from urllib.parse import quote as _urlquote

    temps: list = []
    try:
        ai = await _side_to_path(ai_file, ai_path, label="AI estimate",
                                 suffixes=_AI_SUFFIXES, stack=temps)
        manual = await _side_to_path(manual_file, manual_path, label="manual estimate",
                                     suffixes=_MANUAL_SUFFIXES, stack=temps)

        cmd = [_ENGINE_PYTHON, _PARITY_CLI, "--ai", ai, "--manual", manual,
               "--out-dir", str(OUTPUT_ROOT), "--json"]
        if read_via_excel:
            cmd.append("--read-via-excel")
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        except subprocess.TimeoutExpired:
            raise HTTPException(status_code=504, detail="The parity report timed out")
        except FileNotFoundError:
            raise HTTPException(
                status_code=500,
                detail=f"Engine python not found at {_ENGINE_PYTHON} — set SDI_ENGINE_PYTHON")
        if proc.returncode != 0:
            # parity_run exits 2 with a single explanatory line for anything the estimator can
            # fix — a missing summary, the wrong file type. Hand that back verbatim as a 400;
            # anything else is ours and is a 500.
            msg = (proc.stderr or proc.stdout or "parity failed").strip()
            last = msg.splitlines()[-1][:400] if msg else "parity failed"
            raise HTTPException(status_code=400 if proc.returncode == 2 else 500, detail=last)

        line = next((ln for ln in reversed(proc.stdout.splitlines())
                     if ln.strip().startswith("{")), "")
        result = _json.loads(line) if line else {}
    finally:
        import shutil
        for t in temps:                    # directories now, one per uploaded side
            shutil.rmtree(t, ignore_errors=True)

    bundle_json = result.get("bundle_json")
    bundle_csv = result.get("bundle_csv")
    bundle_html = result.get("bundle_html")
    # D-623: bundle_html is the line-by-line report when it could be made; the money-cell page
    # and the detail record travel beside it.
    legacy_html = result.get("legacy_html")
    detail_json = result.get("detail_json")

    def url(p):
        return f"/api/file?path={_urlquote(p)}" if p else None
    return {
        "parity": True,
        "job_stem": result.get("job_stem"),
        "ai_summary": result.get("ai_summary"),
        "manual_workbook": result.get("manual_workbook"),
        "bundle_json": bundle_json,
        "bundle_csv": bundle_csv,
        "bundle_html": bundle_html,
        "bundle_json_url": url(bundle_json),
        "bundle_csv_url": url(bundle_csv),
        "bundle_html_url": url(bundle_html),
        "legacy_html_url": url(legacy_html) if legacy_html and legacy_html != bundle_html else None,
        "detail_json_url": url(detail_json),
        # The spoken comparison (D-627), where the engine's machine has a voice.
        "walkthrough_url": url(result.get("walkthrough_wav")),
        "headline": result.get("headline") or {},
    }


# ── Speech for the question boxes (D-622) ────────────────────────────────────
# Whether the AM CRM's Azure speech is configured, so the estimating pages know whether to
# record for the service (iPhones, browsers with no recognition) and speak in its voice. Only
# the three speech facts: nothing else about the CRM's settings reaches these pages.
@router.get("/speech")
def speech_status():
    """Whether this service can give the pages the neural voice, and WHY NOT when it cannot
    (D-744). JG, 7 Nov 2026: "the voice has regressed back to the old one again". Every page
    falls back to the device's own voice when this says no, silently, so a service started a
    different way that lost the speech settings sounded like a regression in the pages. It
    names the missing settings; it never shows a value."""
    reason, missing = "", []
    try:
        import voicecrm_speech
        st = voicecrm_speech.status()
        missing = [n for n, v in (("SDI_SPEECH_KEY", voicecrm_speech.KEY),
                                  ("SDI_SPEECH_REGION", voicecrm_speech.REGION)) if not v]
        if missing:
            reason = (f"{' and '.join(missing)} {'is' if len(missing) == 1 else 'are'} not set "
                      f"for this service, so the pages use the device's own voice")
        elif not st.get("speech_tts"):
            reason = "SDI_SPEECH_TTS is off for this service"
    except Exception as exc:                                         # noqa: BLE001
        st = {}
        reason = f"the speech module could not load here: {type(exc).__name__}: {exc}"[:240]
    return {"speech_ready": bool(st.get("speech_ready")),
            "speech_stt": str(st.get("speech_stt") or "off"),
            "speech_tts": bool(st.get("speech_tts")),
            "speech_voice": str(st.get("speech_voice") or ""),
            "speech_reason": reason, "speech_missing": missing}


class SpeakRequest(BaseModel):
    text: str = ""


@router.post("/speak")
def speech_speak(req: SpeakRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """The neural voice for the estimating pages, behind the estimating pages' own gate (D-673).

    JG, 4 Nov 2026: "the phone is pretty good but the app is very robotic". The pages asked
    the AM CRM's /api/voicecrm/speak, which needs a signed-in CRM user. The e-mail walkthrough
    page and the desk page on the estimating laptop have none, so the request was refused and
    the device's own voice read the answer; a phone signed in through the portal heard Azure.
    The same voice, the same text limit, the same configuration (voicecrm_speech)."""
    _check_key(x_sdi_key)
    import voicecrm_speech
    audio, err = voicecrm_speech.synthesize(str(req.text or ""))
    if err:
        return JSONResponse(status_code=503, content=err)
    return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


# ── Parity by job number (D-619, D-621) ──────────────────────────────────────
#
# JG, 1 Nov 2026: "a new parity option where we can compare one job - can choose / find from
# file system or name for the tool to search by job number ... we take the most obvious s/sheet
# candidate and we run a parity against it from our AI estimate with html outputs. the s/sheets
# that are used are stored at K:\Estimating\Completed\AI Estimating\parity and below this for
# every run we save down the two s/sheets compared and the parity reports that are available to
# be searched through in the web page and app ... also, can run a search and comparison between
# all manual and AI estimates ran across two time periods."
#
# The finding, filing and searching live in src/parity_job.py, run in the engine's Python like
# the parity route above: one place for the rules, the same answer from the command line, the
# desk page and the phone. These routes check the key and the paths, run it, and add links.
#
# THE REVIEW (D-621): a single comparison now runs in the background too, with an id the page
# polls, so a slow share never invites a second press; the same comparison asked for again
# while one is running returns the first one's id. An ambiguous manual sheet comes back as a
# choice, never a guess.
_PARITY_JOB_CLI = str(_REPO_ROOT / "src" / "parity_job.py")
PARITY_ROOT = Path(os.getenv(
    "SDI_PARITY_ROOT",
    r"\\sdi-dc01\shareddata$\Shared\Estimating\Completed\AI Estimating\parity"))
MANUAL_ESTIMATES_ROOT = Path(os.getenv(
    "SDI_MANUAL_ESTIMATES_ROOT",
    r"\\sdi-dc01\shareddata$\Shared\Estimating\Completed\Manual Estimates"))
_PARITY_TASK_ID = re.compile(r"^[a-f0-9]{8,12}$")
_PARITY_RUNNING: Dict[str, str] = {}          # what was asked -> the task already doing it
_PARITY_LOCK = threading.Lock()
# What each background comparison is, for the wall (D-742): its name and when it began. The
# status file holds the progress; this holds what the status file does not say.
_PARITY_TASKS: Dict[str, Dict[str, Any]] = {}


def _parity_env() -> Dict[str, str]:
    env = dict(os.environ)
    env.setdefault("SDI_PARITY_ROOT", str(PARITY_ROOT))
    env.setdefault("SDI_MANUAL_ESTIMATES_ROOT", str(MANUAL_ESTIMATES_ROOT))
    env.setdefault("SDI_ESTIMATE_OUTPUT_ROOT", str(OUTPUT_ROOT))
    return env


def _engine_ready() -> None:
    if not Path(_ENGINE_PYTHON).exists():
        raise HTTPException(
            status_code=500,
            detail=f"Engine python not found at {_ENGINE_PYTHON} — set SDI_ENGINE_PYTHON")


def _parity_job(args: List[str], timeout: int = 300) -> Dict[str, Any]:
    """Run parity_job.py with --json and return its answer. Exit 2 is a reason a person can act
    on (no manual estimate found, a bad date), a 400 in its own words; exit 3 is a choice to
    make, a 409 carrying the candidates."""
    _engine_ready()
    try:
        proc = subprocess.run([_ENGINE_PYTHON, _PARITY_JOB_CLI, *args, "--json"],
                              capture_output=True, text=True, timeout=timeout, env=_parity_env(),
                              cwd=str(_REPO_ROOT))
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="The parity search timed out on the share")
    line = next((ln for ln in reversed((proc.stdout or "").splitlines())
                 if ln.strip().startswith("{")), "")
    try:
        body = json.loads(line) if line else {}
    except ValueError:
        body = {}
    if proc.returncode == 3:
        raise HTTPException(status_code=409, detail=body)
    if proc.returncode == 2:
        raise HTTPException(status_code=400, detail=str(body.get("error") or "parity refused"))
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout or "parity failed").strip().splitlines()
        raise HTTPException(status_code=500, detail=(msg[-1] if msg else "parity failed")[:400])
    return body


def _parity_background(args: List[str], key: str = "", label: str = "",
                       kind: str = "") -> Dict[str, Any]:
    """Start parity_job.py in the background with a status file; the id to poll. The same
    request while one is still running gets the running one's id."""
    _engine_ready()
    with _PARITY_LOCK:
        running = _PARITY_RUNNING.get(key) if key else None
        if running:
            try:
                state = json.loads(_parity_status_file(running).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                state = {}
            if not state.get("finished"):
                return {"started": False, "already_running": True, "task_id": running,
                        "status_url": f"/api/estimate/parity/task/{running}"}
        tid = uuid.uuid4().hex[:8]
        status = _parity_status_file(tid)
        status.parent.mkdir(parents=True, exist_ok=True)
        status.write_text(json.dumps({"state": "starting", "done": 0, "of": None,
                                      "started_at": time.time()}), encoding="utf-8")
        subprocess.Popen([_ENGINE_PYTHON, _PARITY_JOB_CLI, *args, "--json",
                          "--status-file", str(status)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=_parity_env(),
                         cwd=str(_REPO_ROOT))
        if key:
            _PARITY_RUNNING[key] = tid
        _PARITY_TASKS[tid] = {"label": label or " ".join(args[:2]), "kind": kind or args[0],
                              "started_at": time.time()}
    return {"started": True, "task_id": tid, "status_url": f"/api/estimate/parity/task/{tid}"}


def _file_link(path: Any) -> Optional[str]:
    return f"/api/file?path={urllib.parse.quote(str(path))}" if path else None


class ParityAskRequest(BaseModel):
    folder: str
    question: str = ""


@router.post("/parity/ask")
def parity_ask(req: ParityAskRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """A question about one FILED comparison (D-628), answered by the shared question service
    from that exact saved record: the line-by-line detail, with the spoken summary as its
    commentary. It reads the filed copies and changes nothing; from outside the office the
    parity prefix already holds this to the named estimators."""
    _check_key(x_sdi_key)
    question = str(req.question or "").strip()[:1000]
    if not question:
        raise HTTPException(400, "Type a question about the comparison first.")
    folder = Path(str(req.folder or "").strip())
    try:
        inside = folder.resolve()
        root = PARITY_ROOT.resolve()
        ok = inside == root or root in inside.parents
    except OSError:
        ok = False
    if not ok:
        raise HTTPException(400, "That folder is not a filed comparison under the parity area.")
    if not (folder / "parity_index.json").is_file():
        raise HTTPException(404, "No filed comparison was found in that folder.")
    detail = sorted(folder.glob("*.parity_detail.json"))
    if not detail:
        raise HTTPException(409, "This comparison predates the line-by-line report. Press "
                                 "Compare and file again — the filed copies are reused and "
                                 "it takes seconds — then ask.")
    if not Path(_ENGINE_PYTHON).exists():
        return {"status": "unavailable",
                "answer": "Questions are answered on the machine that runs estimates, and "
                          "this one has no engine."}
    commentary = ""
    spoken = sorted(folder.glob("*_parity_walkthrough.txt"))
    if spoken:
        try:
            commentary = spoken[0].read_text(encoding="utf-8")[:4000]
        except OSError:
            commentary = ""
    payload = {"question": question, "comparison_path": str(detail[0]),
               "comparison_id": folder.name,
               "sources": [p.name for p in detail] + [p.name for p in spoken],
               "commentary": commentary}
    try:
        proc = subprocess.run([_ENGINE_PYTHON, _QA_CLI], input=json.dumps(payload),
                              capture_output=True, text=True, encoding="utf-8", timeout=150)
    except subprocess.TimeoutExpired:
        return {"status": "unavailable", "answer": "The answer took too long. Ask again, or "
                                                   "more narrowly."}
    for line in reversed((proc.stdout or "").strip().splitlines()):
        try:
            got = json.loads(line)
        except ValueError:
            continue
        if isinstance(got, dict) and "answer" in got:
            return got
    return {"status": "unavailable",
            "answer": "No answer came back: " + ((proc.stderr or "").strip()[-300:]
                                                 or "the engine said nothing")}


def _report_links(idx: Dict[str, Any]) -> Dict[str, Any]:
    """One filed comparison with links to its report and the filed copies of both sheets."""
    folder = Path(str(idx.get("folder") or ""))

    def at(name: Any) -> Optional[str]:
        return _file_link(folder.joinpath(*str(name).split("/"))) if name and str(folder) else None
    return {**idx,
            "report_url": at(idx.get("report_html")),
            "listen_url": at(idx.get("walkthrough_wav")),
            "spoken_words_url": at(idx.get("walkthrough_txt")),
            "legacy_report_url": at(idx.get("legacy_html")),
            "detail_json_url": at(idx.get("detail_json")),
            "bundle_json_url": at(idx.get("bundle_json")),
            "bundle_csv_url": at(idx.get("bundle_csv")),
            "manual_url": at((idx.get("manual") or {}).get("copied_as")),
            "ai_url": at((idx.get("ai") or {}).get("copied_as"))}


def _summary_link(body: Dict[str, Any]) -> Optional[str]:
    """A period summary through the portal: the copy whose links go through /api/file."""
    return _file_link(body.get("summary_portal_html") or body.get("summary_html"))


def _parity_path(path: Optional[str], label: str) -> Optional[str]:
    if not path or not path.strip():
        return None
    resolved = _within_a_root(path.strip())
    if resolved is None:
        raise HTTPException(status_code=403,
                            detail=f"That {label} is outside the shares this service may read.")
    return str(resolved)


def _day_arg(value: Optional[str]) -> Optional[str]:
    """A date, or a date with a time (D-625): a period can be a day, or hours within one, so
    two runs of the same drawing on the same day can be compared against each other's era."""
    v = (value or "").strip()[:19]
    if v and not re.fullmatch(r"\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2})?)?", v):
        raise HTTPException(status_code=400,
                            detail=f"'{v}' is not a date as YYYY-MM-DD, or a date and time as "
                                   f"YYYY-MM-DD HH:MM.")
    return v or None


@router.get("/parity/find")
def parity_find(job: str, client: str = "", x_sdi_key: Optional[str] = Header(default=None)):
    """What a comparison of this job would use: every manual workbook for the job number,
    likeliest first with why, whether the choice is clear or must be made, and every AI run."""
    _check_key(x_sdi_key)
    args = ["find", job.strip()[:80]] + (["--client", client.strip()[:80]] if client.strip() else [])
    body = _parity_job(args, timeout=120)
    for c in body.get("manual") or []:
        c["url"] = _file_link(c.get("path"))
    for r in body.get("ai") or []:
        r["url"] = _file_link(r.get("workbook"))
    return body


class ParityJobRequest(BaseModel):
    job: str
    client: Optional[str] = None
    manual_path: Optional[str] = None       # chosen by hand; otherwise only a clear choice
    ai_path: Optional[str] = None           # chosen by hand; otherwise the newest run
    read_via_excel: bool = False


@router.post("/parity/job")
def parity_job_run(req: ParityJobRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """Compare one job in the background and file both sheets and the report under the parity
    folder; poll the returned status_url."""
    who = _check_key(x_sdi_key)
    manual = _parity_path(req.manual_path, "manual estimate")
    ai = _parity_path(req.ai_path, "AI estimate")
    job = req.job.strip()[:80]
    args = ["job", job, "--made-by", f"portal{' ' + who if who else ''}"]
    if (req.client or "").strip():
        args += ["--client", req.client.strip()[:80]]
    if manual:
        args += ["--manual", manual]
    if ai:
        args += ["--ai", ai]
    if req.read_via_excel:
        args.append("--read-via-excel")
    return _parity_background(args, key="job|" + "|".join([job.lower(), manual or "", ai or ""]),
                              label=job, kind="job")


def _parity_status_file(tid: str) -> Path:
    return estimate_email.state_dir() / "parity_periods" / f"{tid}.json"


@router.get("/parity/task/{tid}")
def parity_task_status(tid: str, x_sdi_key: Optional[str] = Header(default=None)):
    """How far a background comparison has got: its step or progress, then its result, the
    choice to make, or why it failed."""
    _check_key(x_sdi_key)
    if not _PARITY_TASK_ID.match(tid):
        raise HTTPException(status_code=404, detail="No such parity comparison")
    try:
        body = json.loads(_parity_status_file(tid).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="No such parity comparison")
    except (OSError, ValueError):
        return {"state": "running", "note": "progress is being written; ask again in a moment"}
    if isinstance(body.get("result"), dict):
        body["result"] = _report_links(body["result"])
    if body.get("summary_html") or body.get("summary_portal_html"):
        body["summary_url"] = _summary_link(body)
    for key in ("rows", "rows_a", "rows_b"):
        for row in body.get(key) or []:
            if row.get("folder") and row.get("report"):
                row["report_url"] = _file_link(Path(row["folder"]) / row["report"])
    for c in body.get("candidates") or []:
        c["url"] = _file_link(c.get("path"))
    return body


# The period routes of D-619 answer to their first name as well.
@router.get("/parity/period/{tid}")
def parity_period_status(tid: str, x_sdi_key: Optional[str] = Header(default=None)):
    return parity_task_status(tid, x_sdi_key)


@router.get("/parity/reports")
def parity_reports(q: str = "", start: Optional[str] = None, end: Optional[str] = None,
                   outcome: str = "", x_sdi_key: Optional[str] = Header(default=None)):
    """Filed comparisons, newest first, by job, drawing or client, date and outcome; and the
    period comparisons already run."""
    _check_key(x_sdi_key)
    args = ["search"] + ([q.strip()[:80]] if q.strip() else [])
    if _day_arg(start):
        args += ["--from", _day_arg(start)]
    if _day_arg(end):
        args += ["--to", _day_arg(end)]
    if outcome.strip():
        args += ["--outcome", outcome.strip()[:30]]
    reports = [_report_links(i) for i in _parity_job(args, timeout=120).get("reports") or []]
    periods = _parity_job(["history"], timeout=60).get("periods") or []
    for p in periods:
        p["summary_url"] = _summary_link(p)
    return {"reports": reports, "periods": periods, "parity_root": str(PARITY_ROOT)}


class ParityPeriodRequest(BaseModel):
    start: str
    end: str
    client: str = ""
    job: str = ""
    preview: bool = False
    read_via_excel: bool = False


def _filters(client: str, job: str) -> List[str]:
    out = []
    if client.strip():
        out += ["--client", client.strip()[:80]]
    if job.strip():
        out += ["--job", job.strip()[:80]]
    return out


@router.post("/parity/period")
def parity_period(req: ParityPeriodRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """Every drawing estimated within one period against its manual estimate. A preview
    answers at once; a real run starts in the background and returns an id to poll."""
    _check_key(x_sdi_key)
    args = ["period", "--from", _day_arg(req.start) or "", "--to", _day_arg(req.end) or ""] \
        + _filters(req.client, req.job)
    if req.read_via_excel:
        args.append("--read-via-excel")
    if req.preview:
        return _parity_job(args + ["--preview"])
    started = _parity_background(args, key="period|" + "|".join(args),
                                 label=f"{req.start} to {req.end}"
                                 + (f" · {req.client.strip()}" if req.client.strip() else ""),
                                 kind="period")
    started["period_id"] = started["task_id"]
    return started


class ParityTwoPeriodsRequest(BaseModel):
    a_start: str
    a_end: str
    b_start: str
    b_end: str
    client: str = ""
    job: str = ""
    preview: bool = False
    read_via_excel: bool = False


@router.post("/parity/periods")
def parity_two_periods(req: ParityTwoPeriodsRequest,
                       x_sdi_key: Optional[str] = Header(default=None)):
    """Period A against Period B (D-621): the comparable pairs in each and how the variance
    moved, with missing partners, ambiguous matches and quantity mismatches listed apart."""
    _check_key(x_sdi_key)
    args = ["periods", "--a-from", _day_arg(req.a_start) or "", "--a-to", _day_arg(req.a_end) or "",
            "--b-from", _day_arg(req.b_start) or "", "--b-to", _day_arg(req.b_end) or ""] \
        + _filters(req.client, req.job)
    if req.read_via_excel:
        args.append("--read-via-excel")
    if req.preview:
        return _parity_job(args + ["--preview"], timeout=600)
    return _parity_background(args, key="periods|" + "|".join(args),
                              label=f"A {req.a_start} to {req.a_end} against B {req.b_start} to {req.b_end}",
                              kind="two periods")


class ParityJobsRequest(BaseModel):
    jobs: List[str] = []          # job or drawing numbers
    text: str = ""                # or pasted: one per line, or separated by commas
    client: str = ""
    preview: bool = False
    read_via_excel: bool = False


_JOB_TOKEN = re.compile(r"^\d{3,}[A-Za-z0-9._\-]{0,77}$")


@router.post("/parity/jobs")
def parity_jobs(req: ParityJobsRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """A set of jobs against their manual estimates (D-742), named by job or drawing number:
    a bare job number takes every drawing estimated under it. A preview answers at once with
    what would be compared and what could not be; a real run starts in the background."""
    _check_key(x_sdi_key)
    words = [w for w in re.split(r"[,;\s]+", " ".join(list(req.jobs) + [req.text or ""])) if w]
    jobs, seen, rejected = [], set(), []
    for w in words:
        w = w.strip().strip(".")
        if not _JOB_TOKEN.match(w):
            rejected.append(w)
        elif w.lower() not in seen:
            seen.add(w.lower())
            jobs.append(w)
    if not jobs:
        raise HTTPException(status_code=400, detail=(
            "Name at least one job or drawing number, such as 12002-02-GA."
            + (f" These are not job numbers: {', '.join(rejected[:8])}." if rejected else "")))
    if len(jobs) > 200:
        raise HTTPException(status_code=400, detail=f"{len(jobs)} jobs is more than one set "
                                                    f"takes (200). Split it, or compare a period.")
    args = ["jobs", *jobs] + _filters(req.client, "")
    if req.read_via_excel:
        args.append("--read-via-excel")
    if req.preview:
        body = _parity_job(args + ["--preview"], timeout=600)
        body["not_job_numbers"] = rejected + list(body.get("not_job_numbers") or [])
        return body
    named = jobs[0] + (f" … {jobs[-1]}" if len(jobs) > 1 else "")
    started = _parity_background(args, key="jobs|" + "|".join(sorted(seen)) + "|" + req.client.lower(),
                                 label=f"{len(jobs)} job{'s' if len(jobs) != 1 else ''}: {named}"
                                 + (f" · {req.client.strip()}" if req.client.strip() else ""),
                                 kind="jobs")
    started["not_job_numbers"] = rejected
    return started


# ── Print the drawings behind an estimate ────────────────────────────────────
#
# An estimate is checked against the drawings, and printing them meant opening the job folder
# on the share and printing twelve files one at a time. Reviewing is what the parallel run
# depends on; every step that makes it more tedious shows up as a job that never came back.
#
# Returns ONE PDF, bookmarked per drawing, served inline so it opens in the browser's viewer
# where Ctrl+P does the rest. Merged out of process with the engine's python, which is where
# PyMuPDF lives — the same isolation the override and parity paths use.
class PrintRequest(BaseModel):
    """Files and/or job folders. Folders are walked, because the Drawings panel holds a job
    folder as often as it holds files and "print the drawings" means the pack either way."""
    paths: List[str] = []
    job: Optional[str] = None


@router.post("/drawings/print")
def drawings_print(req: PrintRequest, x_sdi_key: Optional[str] = Header(default=None)):
    _check_key(x_sdi_key)
    if not req.paths:
        raise HTTPException(400, "No drawings were given to print.")

    # Every path checked against the allowed roots, exactly as every other file endpoint is.
    # Printing must not become a way to read anything on the box.
    resolved: List[str] = []
    for raw in req.paths:
        if not str(raw).strip():
            continue
        ok = _within_a_root(str(raw).strip())
        if ok is None:
            raise HTTPException(
                403, f"That drawing is outside the shares this service may read: {raw}")
        resolved.append(str(ok))
    if not resolved:
        raise HTTPException(400, "No drawings were given to print.")

    import json as _json
    import subprocess
    import tempfile

    out = Path(tempfile.gettempdir()) / f"sdi_drawings_{uuid.uuid4().hex[:10]}.pdf"
    cmd = [_ENGINE_PYTHON, _PRINT_CLI, *resolved, "--out", str(out), "--json"]
    if req.job:
        cmd += ["--job", req.job]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Merging the drawings timed out — is this a very large pack?")
    except FileNotFoundError:
        raise HTTPException(
            500, f"Engine python not found at {_ENGINE_PYTHON} — set SDI_ENGINE_PYTHON")
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout or "could not build the print").strip()
        last = msg.splitlines()[-1][:400] if msg else "could not build the print"
        raise HTTPException(400 if proc.returncode == 2 else 500, detail=last)

    line = next((ln for ln in reversed(proc.stdout.splitlines())
                 if ln.strip().startswith("{")), "")
    result = _json.loads(line) if line else {}
    if not out.is_file():
        raise HTTPException(500, "The merged PDF was not written.")

    # WHAT WAS LEFT OUT TRAVELS WITH THE FILE. The cover page says it on paper; these headers
    # say it to the page, so the estimator is told before they walk to the printer as well as
    # after. A PDF body cannot carry JSON, so the counts ride on the response.
    headers = {
        "Content-Disposition": f'inline; filename="{_safe_pdf_name(req.job)}"',
        "X-SDI-Printed": str(result.get("printed_count", 0)),
        "X-SDI-Skipped": str(result.get("skipped_count", 0)),
        "X-SDI-Pages": str(result.get("pages") or 0),
    }
    return FileResponse(str(out), media_type="application/pdf", headers=headers,
                        background=BackgroundTask(_unlink_quietly, out))


def _safe_pdf_name(job: Optional[str]) -> str:
    stem = safe_segment(job) if job else ""
    return f"{stem or 'drawings'}-drawings.pdf"


def _unlink_quietly(path: Path) -> None:
    """The merged PDF is a temp file; delete it once it has been sent, not before.

    Deleting it before the response is written truncates the download, and leaving it deletes
    nothing at all — a box printing packs all day would fill its temp folder.
    """
    try:
        Path(path).unlink()
    except OSError:
        pass


# ── Document Manager extract — importing what it produced ────────────────────
#
# FIRST PASS, AND THE LINE IS DRAWN DELIBERATELY. Yogesh's DM API tool pulls a job's CAD files
# out of Document Manager and writes them to an output share. This portal does not run that
# extraction and does not need to: it imports the pack the extraction left behind, which means
# the two services can be deployed and upgraded independently, and a DM outage costs an import
# rather than an estimate.
#
# Asking the tool to RUN an extract is the next step and needs its API contract — the base URL
# and the request/response shapes. Until those are known this reports that it is not configured
# rather than guessing at somebody else's endpoint and failing in a way nobody can diagnose.
@router.get("/dm/status")
def dm_status(x_sdi_key: Optional[str] = Header(default=None)):
    """Whether a DM extract can be imported, and if not, exactly what is missing.

    The page asks this before showing the button as usable, so an estimator is told "not
    configured yet" instead of pressing something that quietly does nothing.
    """
    _check_key(x_sdi_key)
    root = (getattr(config, "DM_OUTPUT_ROOT", "") or "").strip()
    if not root:
        return {"configured": False,
                "reason": "SDI_DM_OUTPUT_ROOT is not set — point it at the folder the "
                          "Document Manager tool writes its extracts to.",
                "root": None, "reachable": False, "within_roots": False}

    # It has to be inside SDI_FILE_ROOTS as well, or the browser will list it and then be
    # refused when it tries to read it — which looks like a broken button, not a setting.
    within = _within_a_root(root) is not None
    reachable = os.path.isdir(root)
    reason = ""
    if not within:
        reason = (f"{root} is not inside SDI_FILE_ROOTS, so this service may not read it. "
                  f"Add it to SDI_FILE_ROOTS.")
    elif not reachable:
        reason = f"{root} is not reachable from this machine."
    return {"configured": bool(within and reachable), "reason": reason,
            "root": root, "reachable": reachable, "within_roots": within,
            "api_base": docmgr.base_url() or None,
            "api_configured": docmgr.configured()}


@router.get("/dm/health")
def dm_health(x_sdi_key: Optional[str] = Header(default=None)):
    """Is the Document Manager up, and can it drive SOLIDWORKS right now?

    Asked before the button is offered rather than after it is pressed. DM accepts an extract
    whether or not its COM is working and fails it minutes later, so "comAvailable" is the
    difference between a sentence now and a wasted wait.
    """
    _check_key(x_sdi_key)
    if not docmgr.configured():
        return {"configured": False, "reachable": False, "com_available": None,
                "reason": "The Document Manager API is not configured. Set DOCMGR_BASE_URL "
                          "and DOCMGR_ACCESS_SECRET in the service's .env — those are the "
                          "names the Document Manager's own guide gives to callers.",
                "api_base": docmgr.base_url() or None}
    try:
        hp = docmgr.health()
    except docmgr.DocMgrError as exc:
        return {"configured": True, "reachable": False, "com_available": None,
                "reason": str(exc), "api_base": docmgr.base_url()}
    return {
        "configured": True, "reachable": True,
        "com_available": hp.get("comAvailable"),
        "queue_depth": hp.get("queueDepth"),
        "reason": ("" if hp.get("comAvailable") is not False else
                   "The host is up but cannot drive SOLIDWORKS, so an extract would fail."),
        "api_base": docmgr.base_url(),
    }


class DmExtractRequest(BaseModel):
    project_number: str
    customer: str = ""
    assembly_folder: str = ""


@router.post("/dm/extract")
def dm_extract(req: DmExtractRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """Ask the Document Manager for a file pack. Returns its job id; the page polls below.

    NOT BLOCKING, DELIBERATELY. An extract is minutes of COM work. A request held open for
    minutes is one dropped connection away from reporting a failure on work that is going
    perfectly well — and the estimator would then run it again, on a host that does one heavy
    extract at a time.
    """
    _check_key(x_sdi_key)
    try:
        started = docmgr.start_extract(req.project_number, customer=req.customer,
                                       assembly_folder=req.assembly_folder)
    except docmgr.DocMgrError as exc:
        raise HTTPException(400, str(exc))
    return {"job_id": started.get("jobId"), "status": started.get("status") or "queued",
            "requested": started.get("requested"), "source_path": started.get("sourcePath")}


@router.get("/dm/extract/{job_id}")
def dm_extract_status(job_id: str, x_sdi_key: Optional[str] = Header(default=None)):
    """Where that extract has got to, and — when it is done — whether WE can read the pack.

    THE PART THAT WILL BITE, AND IT IS NOT AN API PROBLEM. DM returns `outputDir` as a path on
    ITS OWN HOST. Unless that folder is a share this machine can also read, the extract
    genuinely succeeded and the drawings are still unreachable from here — and every symptom
    of that appears at our end, in a file browser that lists nothing, long after the API call
    that "worked". So the answer says plainly whether the pack is readable from this machine
    and inside SDI_FILE_ROOTS, and does not describe a job as usable when it is not.
    """
    _check_key(x_sdi_key)
    try:
        info = docmgr.job(job_id)
    except docmgr.DocMgrError as exc:
        raise HTTPException(400, str(exc))

    # A PATH FROM ANOTHER MACHINE, IN WHATEVER FORM THAT MACHINE USES.
    #
    # The share is one both machines reach, so this is not expected to bite — but the form the
    # path arrives in is not something we get to choose. SDI_FILE_ROOTS is written in UNC, so a
    # drive-letter path fails the containment check and the open even when the folder is right
    # there and readable; staging already failed that way once. Translating a mapped letter to
    # its UNC form costs nothing when the path is already UNC, because nothing matches.
    out_dir = _to_unc(info.get("output_dir"))
    readable = bool(out_dir) and os.path.isdir(out_dir)
    within = bool(out_dir) and _within_a_root(out_dir) is not None
    note = ""
    if info.get("ok") and out_dir:
        if not within:
            note = (f"The extract succeeded and wrote to {out_dir}, but that folder is not "
                    f"inside SDI_FILE_ROOTS, so this service may not read it. Add it to "
                    f"SDI_FILE_ROOTS, or have the Document Manager write to a shared folder.")
        elif not readable:
            note = (f"The extract succeeded and wrote to {out_dir}, but that folder is not "
                    f"reachable from this machine — it is a path on the Document Manager's "
                    f"own host. It has to be a share both machines can see.")
    elif info.get("ok") and not out_dir:
        note = "The extract completed but reported no output folder, so there is nothing to import."

    return {
        "job_id": job_id,
        "status": info.get("status"),
        "finished": info.get("finished"),
        "ok": info.get("ok"),
        "progress": info.get("progress"),
        "error": info.get("error"),
        "output_dir": out_dir,
        "file_count": info.get("file_count"),
        "readable_here": readable and within,
        "note": note,
    }


@router.post("/batch")
def batch(req: BatchRequest, x_sdi_key: Optional[str] = Header(default=None)):
    """An enquiry that is many drawings, each wanting its own estimate.

    THE M&S SHAPE. A customer sends a hundred PDFs and asks what each one costs. That is a
    hundred estimates, not one: the drawings are unrelated, they do not share a BOM, and
    pooling them would produce a single meaningless total. It is the opposite of the 11650
    shape, where four drawings ARE one cabinet and pooling them is the whole point.

    Both shapes already exist in the engine -- main.py --pdf reads one drawing as one job,
    main.py --job pools a folder -- and both already exist in this queue. So this adds no
    execution path and no new way for an estimate to be produced. It queues one ordinary
    run per drawing and lets the queue do what a queue does: one at a time, in order,
    each filing into its own folder under the client.

    Filed as  <root>/<client>/<drawing>/<dated run>  which is the existing convention with
    the drawing taken from the PDF's own filename. The filename is used deliberately: it is
    knowable BEFORE the run, so a drawing that fails still has a named folder and the
    estimator can match it to the file they were sent. The title-block number is read
    during the run and appears in the outputs.
    """
    _check_key(x_sdi_key)
    client = safe_segment(req.client)
    if not client:
        raise HTTPException(400, "A client is required — it names the folder every one of "
                                 "these estimates is filed under.")
    if not isinstance(req.units, int) or req.units < 1:
        raise HTTPException(400, "Number of units must be a whole number of 1 or more.")

    # CHECKED BEFORE ANYTHING IS STAGED. Staging clears and refills a folder on the share;
    # doing that and then refusing the run over a typo in one word leaves the estimator's
    # job folder rewritten for nothing.
    method = str(req.method or "both").strip().lower()
    if method not in BATCH_METHODS:
        raise HTTPException(400, f"Unknown pricing method {req.method!r}. Use "
                                 f"{', '.join(sorted(BATCH_METHODS))}.")
    if not req.files:
        raise HTTPException(400, "Add the drawings to estimate.")

    method = str(req.method or "both").strip().lower()
    if method not in BATCH_METHODS:
        raise HTTPException(400, f"Unknown pricing method {req.method!r}. Use "
                                 f"{', '.join(sorted(BATCH_METHODS))}.")
    root = Path(req.output_root) if req.output_root else OUTPUT_ROOT
    batch_id = uuid.uuid4().hex[:12]
    queued_at = time.time()
    accepted, refused = [], []

    with _LOCK:
        _expire_dead_claims()
        # ONLY THE METHODS THAT CANNOT START WITHOUT A RUNNER ARE REFUSED WITHOUT ONE. An
        # LLM-only enquiry now produces workbooks too, so it does queue runner work — but
        # its fast figures arrive from this service in minutes either way, which is the one
        # method that can answer a hundred drawings today. So it is accepted runner-less:
        # the scans run now, the workbook runs sit queued, and each run's own log says so
        # rather than leaving somebody watching a progress bar that cannot move.
        if method != "llm" and not _online_runners():
            raise HTTPException(
                503, "No estimating runner is connected, so there is nothing to run these "
                     "jobs. Start the runner on a machine with SOLIDWORKS and Excel, then "
                     "try again — or run this enquiry as an LLM scan, whose fast figures "
                     "need no runner (its workbooks queue until one connects).")
        _runnerless_llm = (method == "llm" and not _online_runners())
        # ORDER IS THE ORDER THEY WERE GIVEN IN. An estimator working down a customer's
        # list wants the answers to arrive in that list's order, not in whatever order a
        # file dialog happened to hand them over.
        for raw in req.files:
            path = _within_a_root(raw)
            if path is None:
                refused.append({"file": raw, "why": "outside the shares this service may read"})
                continue
            drawing = safe_segment(Path(raw).stem)
            if not drawing:
                refused.append({"file": raw, "why": "its name leaves nothing to call a folder"})
                continue
            out = root / client / drawing / run_folder_name(queued_at, req.units)
            # ── "LLM scan only" NOW POPULATES THE PRICING SHEET ─────────────────────
            #
            # James Gray, 22 Sep 2026: "we need to build in the pipeline to populate the
            # pricing s/sheet from the LLM only model."
            #
            # This route used to set wants_engine=False for method="llm": the fast text
            # read ran on this service and the run was marked done — no runner, no
            # workbook, nothing an estimator could open in Excel. That was built when
            # "llm" meant a comparison figure. It now means AN ESTIMATE READ BY ONE
            # READER: the run queues for the runner with llm_only=True, main.py --llm-only
            # reads the pack with the vision model alone (a render pack gets the concept
            # read), and the ordinary waterfall fills the workbook. Lighter than a full
            # run — no SolidWorks seat, no DXF pass — but a real run, filed like one, and
            # wearing its LLM-ONLY label on every deliverable.
            run = Run(run_id=uuid.uuid4().hex[:12], client=client, drawing_number=drawing,
                      units=int(req.units), job_folder=str(Path(raw).parent),
                      output_path=str(out), queued_at=queued_at,
                      pdf_path=str(path), batch_id=batch_id,
                      llm_only=(method == "llm"),
                      deterministic_only=(method == "deterministic"),
                      reader_mode=method if method in READER_MODE_FLAG else "")
            # ITS SCOPE AS SUBMITTED, like a single run's (D-607): a batch run takes no brief
            # and no reference document, and its book compares what arrived with that.
            run.submitted_scope = submitted_scope(run, method, None, "none", [])
            _RUNS[run.run_id] = run
            _keep(run)
            accepted.append(run)
            queued_at += 0.001          # keeps the queue order stable and the sort total

    for i, run in enumerate(accepted, start=1):
        run.line(f"{run.drawing_number} · {client} · {run.units} off")
        run.line(f"Reading   {run.pdf_path}")
        run.line(f"Filing to {run.output_path}")
        run.line(f"Queued — drawing {i} of {len(accepted)} in this enquiry.")
        if run.llm_only:
            run.line("LLM-ONLY: the fast figure arrives from the scan below; the estimate "
                     "workbook is a runner job that reads the pack with the vision model "
                     "alone and prices it through the ordinary waterfall."
                     + (" No runner is connected — the workbook run starts when one is."
                        if _runnerless_llm else ""))

    # THE SCAN RUNS IN THE BACKGROUND AND THE REQUEST RETURNS NOW. A hundred drawings at a
    # few seconds each is minutes; holding the HTTP request open for that would time out in
    # the browser and leave the estimator with no batch id for work that is running anyway.
    if method in {"both", "llm"}:
        threading.Thread(target=_scan_batch, args=(list(accepted),),
                         name=f"llm-scan-{batch_id}", daemon=True).start()

    if not accepted:
        # AN ENQUIRY THAT QUEUED NOTHING IS NOT AN ENQUIRY THAT WAS ACCEPTED. Returning 200
        # with an empty list would read on the page as "submitted", and the estimator would
        # wait for a hundred answers that nobody is producing.
        raise HTTPException(400, "None of those drawings could be queued: "
                            + "; ".join(f"{Path(r['file']).name} — {r['why']}"
                                        for r in refused[:6]))
    return {"batch_id": batch_id, "client": client, "units": int(req.units),
            "method": method, "client_folder": str(root / client),
            "queued": [r.run_id for r in accepted], "refused": refused}


def _scan_one(run: "Run") -> None:
    """The fast read, on the service, for one drawing.

    NOT ON THE RUNNER, DELIBERATELY. The runner exists because SOLIDWORKS and Excel need an
    interactive desktop and can only do one thing at a time; an LLM read needs neither. Put
    it in that queue and a hundred scans would file in behind a forty-minute estimate and
    arrive tomorrow, which is the exact problem this method exists to solve.

    Never raises. A hundred-drawing enquiry runs this a hundred times and drawing seven
    failing must not cost the other ninety-three -- the failure goes on the row.
    """
    try:
        import sys
        _src = str(Path(__file__).resolve().parents[1] / "src")
        if _src not in sys.path:
            sys.path.insert(0, _src)
        from llm_scan_price import scan_price
        out = scan_price(run.pdf_path, run.units)
    except Exception as exc:                                 # noqa: BLE001
        out = {"found": False,
               "why": f"the scan could not run ({type(exc).__name__}: {str(exc)[:160]})"}
    with _LOCK:
        run.llm = out
        run.llm_price_gbp = out.get("price_gbp") if out.get("found") else None
        # A DRAWING IS NO LONGER FINISHED WHEN THE SCAN IS. This branch closed llm-only
        # runs here, back when "llm" ended at the fast figure; an llm-only run now owes a
        # workbook, so it stays queued for the runner like everything else and is finished
        # by the run that fills the book. The guard stays for the day a method that truly
        # ends at the scan returns.
        if not run.wants_engine and run.status == "queued":
            run.status = "done"
            run.finished_at = time.time()
    run.line("LLM scan: " + (
        f"£{out['price_gbp']:.2f} — {out.get('basis') or 'no basis given'}"
        if out.get("found") else f"no figure — {out.get('why') or 'no reason given'}"))


def _scan_batch(runs: List["Run"]) -> None:
    """One at a time, in the enquiry's order.

    SEQUENTIAL ON PURPOSE. Firing a hundred concurrent requests at an account is how a key
    gets rate-limited, and this project has already watched SerpAPI answer 429 seven times
    in one run. Seconds each, in order, is fast enough to be useful and slow enough to be
    allowed.
    """
    for run in runs:
        if run.status in {"done", "error"}:
            continue                     # released or already finished while we worked
        _scan_one(run)


@router.get("/batch/{batch_id}")
def batch_status(batch_id: str, x_sdi_key: Optional[str] = Header(default=None)):
    """Every drawing in one enquiry, in the order it was queued.

    ONE REQUEST, NOT A HUNDRED. The page polls this every couple of seconds; asking after
    each run separately would be a hundred requests per tick, and the log lines that make a
    single run readable are noise when what you want is a list of a hundred answers.
    """
    _check_key(x_sdi_key)
    with _LOCK:
        _expire_dead_claims()
        runs = sorted((r for r in _RUNS.values() if r.batch_id == batch_id),
                      key=lambda r: r.queued_at)
    if not runs:
        raise HTTPException(404, "No such enquiry. The service may have restarted.")
    done = [r for r in runs if r.status in {"done", "error"}]
    return {
        "batch_id": batch_id, "client": runs[0].client, "units": runs[0].units,
        "total": len(runs), "finished": len(done),
        "failed": sum(1 for r in done if r.status == "error"),
        "runs": [{"run_id": r.run_id, "drawing_number": r.drawing_number,
                  "status": r.status, "error": r.error,
                  "llm_price_gbp": r.llm_price_gbp,
                  "engine_price_gbp": r.engine_price_gbp,
                  "llm_basis": (r.llm or {}).get("basis") or (r.llm or {}).get("why") or "",
                  "llm_confidence": (r.llm or {}).get("confidence"),
                  "seconds": round((r.finished_at or time.time())
                                   - (r.started_at or r.queued_at), 1),
                  "output_path": r.output_path,
                  "deliverables": r.deliverables} for r in runs],
    }


@router.post("/batch/{batch_id}/abandon")
def batch_abandon(batch_id: str, x_sdi_key: Optional[str] = Header(default=None)):
    """Stop the rest of an enquiry. Finished drawings keep their estimates.

    A hundred queued drawings is the one case where changing your mind is expensive to act
    on one row at a time, and an estimator who has spotted that the wrong folder was picked
    should not have to click ninety-nine times to say so.
    """
    _check_key(x_sdi_key)
    released = 0
    with _LOCK:
        runs = [r for r in _RUNS.values() if r.batch_id == batch_id]
        if not runs:
            raise HTTPException(404, "No such enquiry. The service may have restarted.")
        for run in runs:
            if run.status not in {"queued", "running"}:
                continue
            was = run.status
            # STOPPING A HUNDRED DRAWINGS MEANS THE SAME AS STOPPING ONE. A batch was the
            # one place where "stop" still only freed the queue: the drawing being worked on
            # carried on driving SOLIDWORKS and Excel for the fifteen minutes it had left,
            # on an enquiry the estimator had already given up on. The single-run stop
            # learned to end the engine; this is the same act, ninety-nine times over, and
            # it had no reason to mean less.
            run.cancel_requested = True
            run.stopped_by_hand = True
            run.status = "error"
            run.error = ("Released with the rest of this enquiry. "
                         + ("It had not started." if was == "queued" else
                            "It was running; the runner ends the engine on its next "
                            "heartbeat."))
            run.line(run.error)
            run.finished_at = time.time()
            run.lease_until = 0.0
            r = _RUNNERS.get(run.runner)
            if r is not None and r.run_id == run.run_id:
                r.run_id = ""
            _keep(run)
            released += 1
    return {"ok": True, "released": released}


@router.post("/{run_id}/abandon")
def abandon(run_id: str, x_sdi_key: Optional[str] = Header(default=None)):
    """Release a claim a HUMAN knows is dead, without waiting out the lease.

    WHY THIS EXISTS AT ALL. The lease was three minutes because there was no other way to
    unstick a queue, and three minutes is far too short for a job whose expensive phase
    prints nothing — so it killed four healthy runs of 11650 in one morning. The lease is
    now generous, which it can be precisely because this exists: the operator standing in
    front of the machine knows whether it is working, and the service does not.

    It does NOT stop the engine. The runner is a separate process on another machine and
    may still be working; if it finishes it will try to report and be told the run is no
    longer its own. That is why this says so plainly rather than pretending to cancel.
    """
    _check_key(x_sdi_key)
    with _LOCK:
        run = _RUNS.get(run_id)
        if run is None:
            raise HTTPException(404, "No such run. The service may have restarted.")
        if run.status not in {"queued", "running"}:
            raise HTTPException(409, f"That run is already {run.status}.")
        was = run.status
        # SET BEFORE THE STATUS CHANGES. Once the run is no longer "running", the heartbeat
        # endpoint refuses it with a 409 and the runner never gets to read this flag -- so the
        # 409 is what actually carries the message, and this records the INTENT for anything
        # that reads the run afterwards. Both halves matter: the 409 says "not yours any more",
        # which is also true of a run this runner genuinely lost, and only this says a person
        # asked for it to stop.
        run.cancel_requested = True
        run.stopped_by_hand = True
        run.status = "error"
        run.error = ("Released by hand from the page. The queue is free; if the runner was "
                     "in fact still working, its result will be refused when it reports.")
        run.line(run.error)
        run.finished_at = time.time()
        run.lease_until = 0.0
        r = _RUNNERS.get(run.runner)
        if r is not None and r.run_id == run.run_id:
            r.run_id = ""
        _keep(run)
    return {"ok": True, "was": was, "run_id": run_id}


@router.post("/{run_id}/email")
def email_run(run_id: str, req: SendRequest,
              x_sdi_key: Optional[str] = Header(default=None)):
    """Send a finished run to somebody, now, from the page.

    THE AUTOMATIC SEND ONLY EVER FIRES ONCE, at the moment the runner reports the job done —
    so an estimate finished before the recipients box existed, or one whose recipients were
    left empty, or one somebody now wants a second person to see, could not be mailed at all
    without going to the folder and doing it by hand. That is the job this closes.

    ONLY THIS RUN'S OWN FILES. The paths come back from a page, and this service can read
    whole shares; accepting an arbitrary path would turn a send button into a way to mail any
    file the service account can see. Anything not among the run's deliverables is refused by
    name rather than silently dropped, because a missing attachment nobody was told about is
    how somebody quotes off a report they never received.
    """
    _check_key(x_sdi_key)
    with _LOCK:
        run = _RUNS.get(run_id)
        if run is None:
            raise HTTPException(404, "No such run.")
        _snapshot = run.as_json()
        _deliverables = list(run.deliverables)
        _provisional = _looks_provisional(run)

    people, bad = estimate_email.parse_recipients(req.recipients)
    if bad:
        raise HTTPException(400, f"These are not email addresses: {', '.join(bad)}.")
    if not people:
        raise HTTPException(400, "Nobody to send it to. Add at least one address.")
    if not _deliverables:
        raise HTTPException(409, "That run produced no deliverables to send.")

    _own = {str(d.get("path")) for d in _deliverables if isinstance(d, dict) and d.get("path")}
    chosen = [str(f) for f in (req.files or [])]
    _foreign = [f for f in chosen if f not in _own]
    if _foreign:
        raise HTTPException(
            400, f"These are not files this run produced: {', '.join(_foreign)}")

    if chosen:
        # THE ESTIMATOR'S CHOICE IS SENT AS CHOSEN, QUOTE INCLUDED (D-646). JG, 3 Nov 2026:
        # "estimating still control this process".
        paths, held = list(chosen), []
    else:
        paths, held = estimate_email.choose_attachments(
            _deliverables, provisional=_provisional, include_quote=False)
    if held and not paths:
        raise HTTPException(
            409, "Nothing in that selection may be sent: "
                 + "; ".join(f"{Path(h['path']).name} — {h['why']}" for h in held))

    note = estimate_email.compose(_snapshot, _deliverables, provisional=_provisional)
    result = estimate_email.send(people, note["subject"], note["html"], note["text"], paths)
    if held:
        result["held_back"] = held
    with _LOCK:
        _live = _RUNS.get(run_id)
        if _live is not None:
            _live.email_result = result
            _live.line(f"Sent to {', '.join(people)}"
                       + (f" — {', '.join(result.get('attached') or []) or 'no attachments'}"
                          if result.get("sent") else f" — NOT SENT: {result.get('reason')}"))
    if not result.get("sent"):
        raise HTTPException(502, str(result.get("reason") or "The mail could not be sent."))
    return result


@router.get("/{run_id}")
def status(run_id: str, x_sdi_key: Optional[str] = Header(default=None)):
    _check_key(x_sdi_key)
    with _LOCK:
        _expire_dead_claims()
        run = _RUNS.get(run_id)
    if run is None:
        raise HTTPException(404, "No such run. The service may have restarted.")
    # THE ESTIMATE'S OWN OPEN ITEMS TRAVEL WITH ITS STATUS (11 Nov 2026): a caller that writes a
    # cost back (the TTI batch) must tell "finished" from "ready for an estimator", and only the
    # engine's tally (missing costs, provisional figures, decisions) can say which.
    d = run.as_json()
    d["review"] = dict(run.review or {})
    try:
        import estimate_wall
        d["quality"] = estimate_wall.quality(d)
    except Exception:                                                # noqa: BLE001
        d["quality"] = {}
    return d


@router.get("/{run_id}/deliverables/{name}")
def deliverable(run_id: str, name: str, x_sdi_key: Optional[str] = Header(default=None)):
    """One of a finished run's own deliverables, by the file name the run reported (D-401).

    A site that queued a run fetches the book here, by run id and name, and nothing else:
    the path served is the one the runner filed for THIS run, never a path the caller typed,
    so the shared file API and the shares behind it stay closed to a partner key."""
    _check_key(x_sdi_key)
    with _LOCK:
        run = _RUNS.get(run_id)
        items = list(run.deliverables) if run is not None else []
    if run is None:
        raise HTTPException(404, "No such run. The service may have restarted.")
    if run.status != "done":
        raise HTTPException(409, f"The run is {run.status}; its deliverables are filed when "
                                 f"it finishes.")
    want = str(name or "").strip()
    hit = next((d for d in items if str(d.get("name") or "") == want), None)
    if hit is None or "/" in want or "\\" in want:
        raise HTTPException(404, f"{want!r} is not one of this run's deliverables: "
                                 + ", ".join(str(d.get("name")) for d in items))
    path = Path(str(hit.get("path") or ""))
    if not path.is_file():
        raise HTTPException(404, f"{want} was filed at {path} and is not there now.")
    # THE RELEASE GATE, AS ON /api/file. A quotation is a deliverable too, and a site that
    # queued a provisional run must not be able to hand the customer quote out as a download;
    # it is released by an estimator on the estimating page and nowhere else.
    if quote_release.looks_like_a_quote(path) and not quote_release.may_go_to_a_customer(path):
        raise HTTPException(403, "That is the customer quotation and it has not been released: "
                                 + (quote_release.why_held(path) or "an estimator releases it on "
                                    "the estimating page."))
    media, _ = mimetypes.guess_type(path.name)
    return FileResponse(str(path), media_type=media or "application/octet-stream",
                        filename=path.name)


@router.get("")
def recent(x_sdi_key: Optional[str] = Header(default=None), limit: int = 25):
    """Every run this service has queued, newest first: kept on disk since D-618, so a
    restart no longer forgets them (estimate_history)."""
    _check_key(x_sdi_key)
    with _LOCK:
        _expire_dead_claims()
        runs = sorted(_RUNS.values(), key=lambda r: r.queued_at, reverse=True)[:limit]
        out = [{k: v for k, v in r.as_json().items() if k != "log"} for r in runs]
    return {"runs": out}


# ══ EXTRACTS ════════════════════════════════════════════════════════════════════════════
#
# THE TWO QUESTIONS THAT COME BEFORE A PRICE: what parts are in this pack, and what work did
# the engine decide each one needs. Both were only reachable by opening a costed workbook,
# which is the wrong artefact for the question — and the route half was not reachable at all:
# the extraction audit read `canonical_route` while every real run writes
# `canonical_route_shadow`, so its Operations sheet was empty on every job.
#
# NO RUNNER, NO QUEUE, NO EXCEL. The answer is already in the saved record of the job's last
# run: BOM rows from the readers, decisions from the compiled route. Rebuilding two files from
# a record takes a moment and needs no SOLIDWORKS seat, so this endpoint answers directly
# rather than queueing work on a machine that might be busy costing something. An extract that
# cannot be taken because the estimating runner is mid-job would be useless precisely when
# somebody wants to look at a pack before committing to costing it.
#
# WHAT IT WILL NOT DO is read drawings. If the job has never been run there is nothing to
# extract, and this says so and names the button that produces it, rather than silently
# returning empty sheets that read as "this pack contains nothing".

# ── PACK EXTRACT (D-640): ONE READER ON A PACK, ORGANISED; NO ESTIMATE ──────────────────
#
# JG, 2 Nov 2026: a SolidWorks drawing-pack extract and an xAI extract, each its own button,
# on files chosen exactly as "Add drawing files…" chooses them. The drawings are staged as an
# estimate's are (same checks, same folder), queued as a runner job of their own type, and the
# runner runs src/pack_extract.py instead of main.py: the SolidWorks analyser needs the seat on
# the runner's machine, and the xAI read needs the engine's key. The organised workbook and
# the JSON come back as the run's deliverables.
_PACK_EXTRACT_JOB = {"sw": "sw_extract", "xai": "xai_extract", "dm": "dm_extract"}
_PACK_EXTRACT_LABEL = {"sw": "SolidWorks pack extract", "xai": "xAI extract",
                       "dm": "SolidWorks Document Manager extract"}
# THE THIRD BUTTON (D-737, JG 7 Nov 2026): the Document Manager's read of the same models, in
# the SolidWorks extract's tables, so the two can be compared pack by pack (SCRUM-184). It needs
# no SolidWorks seat, only the licence key on the runner, which says so with "dm_extract".


class PackExtractRequest(BaseModel):
    kind: str                                   # "sw" | "xai" | "dm"
    client: str
    drawing_number: str
    job_folder: str = ""
    files: List[str] = []


@router.post("/pack-extract")
def start_pack_extract(req: PackExtractRequest,
                       x_sdi_key: Optional[str] = Header(default=None)):
    _caller = _check_key(x_sdi_key)
    kind = str(req.kind or "").strip().lower()
    if kind not in _PACK_EXTRACT_JOB:
        raise HTTPException(400, f"Unknown extract {req.kind!r}: use 'sw', 'xai' or 'dm'.")
    job_type, label = _PACK_EXTRACT_JOB[kind], _PACK_EXTRACT_LABEL[kind]
    client = safe_segment(req.client)
    drawing = safe_segment(req.drawing_number)
    if not client or not drawing:
        raise HTTPException(400, "A client and a drawing number are both required — they "
                                 "name the folder the extract is filed in.")
    _sources: List[str] = []
    if req.job_folder and str(req.job_folder).strip():
        _sources.append(str(req.job_folder).strip())
    _sources += [str(f).strip() for f in (req.files or []) if str(f).strip()]
    if not _sources:
        raise HTTPException(400, "Add a job folder, or the drawings to read.")
    for _src in _sources:
        if _within_a_root(_src) is None:
            raise HTTPException(
                403, f"That drawing is outside the shares this service may read: {_src}")
    if kind in ("sw", "dm") and not any(
            Path(x).suffix.lower() in (".sldprt", ".sldasm", ".slddrw")
            for x in _sources if Path(x).suffix):
        if not req.job_folder:
            raise HTTPException(400, f"The {label} reads models: add the pack's "
                                     ".SLDPRT / .SLDASM / .SLDDRW files, or its folder.")
    if kind == "xai" and not req.job_folder and not any(
            Path(x).suffix.lower() == ".pdf" for x in _sources):
        raise HTTPException(400, "The xAI extract reads PDF drawings: add the pack's PDFs, "
                                 "or its folder.")
    with _LOCK:
        _expire_dead_claims()
        dup = _active_run_for(client, drawing)
        able = [r for r in _online_runners() if job_type in (r.capabilities or [])]
        online = _online_runners()
    if dup is not None:
        raise HTTPException(
            409, f"{drawing} for {client} is already {dup.status}. Staging again now would "
                 f"replace the drawings that run is reading. Wait for it to finish, or "
                 f"release it: POST /api/estimate/{dup.run_id}/abandon")
    if not online:
        raise HTTPException(503, "No estimating runner is connected. Start the runner on the "
                                 "machine with SOLIDWORKS, then try again.")
    if not able and kind == "dm":
        raise HTTPException(503, "No connected runner holds the Document Manager licence key. "
                                 "Add SDI_SW_DOCMGR_KEY to the runner machine's .env, then "
                                 "restart the runner (.\\tools\\start\\restart-runner.ps1).")
    if not able:
        raise HTTPException(503, f"The connected runner cannot run a {label} yet: restart it "
                                 f"on the current build (.\\tools\\start\\restart-runner.ps1).")
    try:
        staged = staging.stage(_sources, client=client, drawing=drawing)
    except staging.StagingInUse as exc:
        raise HTTPException(409, str(exc))
    except staging.StagingError as exc:
        raise HTTPException(400, str(exc))
    except OSError as exc:
        raise HTTPException(
            502, f"The drawings could not be staged to {staging.staging_root()} "
                 f"({type(exc).__name__}: {exc}). Check the share is reachable and writable.")
    job = _within_a_root(staged["folder"])
    if job is None:
        raise HTTPException(
            403, f"The staging folder {staged['folder']} is outside the shares this service "
                 f"may read. Add SDI_STAGING_ROOT to SDI_FILE_ROOTS.")
    queued_at = time.time()
    out = OUTPUT_ROOT / client / drawing / (
        time.strftime("%Y-%m-%d %H-%M-%S", time.localtime(queued_at)) + f" ({label})")
    run = Run(run_id=uuid.uuid4().hex[:12], client=client, drawing_number=drawing, units=1,
              job_folder=str(job), output_path=str(out), queued_at=queued_at,
              requested_by=_caller, job_type=job_type)
    run.line(f"{label.upper()} — {drawing} · {client}. One reader, no estimate: nothing is "
             f"priced and no workbook template is used.")
    run.line(f"Staged    {staged['copied_count']} file(s) into {job}")
    with _LOCK:
        _RUNS[run.run_id] = run
        _keep(run)
    return {"run_id": run.run_id, "output_path": str(out), "job_type": job_type,
            "label": label}


class ExtractRequest(BaseModel):
    """`kind` is which of the three buttons was pressed. `run_folder`, or `run_id` for a run
    this service queued, is the run the estimator CHOSE: an extract is taken from one named
    run's saved record, never from whichever run happens to be newest (SCRUM-132). The rest
    mirrors an estimate request so the page can send what it already has."""
    kind: str = "both"
    run_folder: Optional[str] = None
    run_id: Optional[str] = None
    job_folder: Optional[str] = None
    files: List[str] = []
    output_root: Optional[str] = None
    client: Optional[str] = None
    drawing_number: Optional[str] = None


def _extract_job_label(req: "ExtractRequest") -> str:
    """The job's own name, from whatever the page sent. A pack is identified by its folder
    before it is identified by anything a person typed — the folder is what the drawings came
    out of, and it is right even when the client box is empty."""
    if req.job_folder:
        name = Path(str(req.job_folder)).name.strip()
        if name:
            return name
    for raw in (req.files or []):
        parent = Path(str(raw)).parent.name.strip()
        if parent:
            return parent
    return (req.drawing_number or "").strip() or "job"


def _readable_run_folder(raw: str) -> Optional[Path]:
    """A run folder this service may read: inside the share it files to, or an allowed root."""
    t = os.path.normcase(os.path.normpath(str(raw)))
    for root in [str(OUTPUT_ROOT)] + list(getattr(config, "FILE_ROOTS", []) or []):
        r = os.path.normcase(os.path.normpath(str(root)))
        if t == r or t.startswith(r + os.sep):
            return Path(os.path.normpath(str(raw)))
    return None


def _run_records(folder: Path) -> List[Path]:
    """The run records filed in one run folder: JSON the engine wrote about a job, not the
    timing file or a copied answers file. The runner files flat, so they sit at the top."""
    found = []
    for p in sorted(folder.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:                                                # noqa: BLE001
            continue
        if isinstance(data, dict) and ("estimate_summary" in data
                                       or "manufacturing_writeup" in data):
            found.append(p)
    return found


@router.get("/extract/runs")
def estimate_extract_runs(client: Optional[str] = None, drawing_number: Optional[str] = None,
                          job: Optional[str] = None,
                          x_sdi_key: Optional[str] = Header(default=None)):
    """The saved runs of one drawing, for the estimator to choose from. Newest first, but the
    choice is theirs: the extract never takes one of these on its own."""
    _check_key(x_sdi_key)
    drawing = safe_segment(drawing_number or job or "")
    if not drawing:
        raise HTTPException(400, "Give the drawing number to list its saved runs.")
    root = Path(str(OUTPUT_ROOT))
    bases = ([root / safe_segment(client) / drawing] if client
             else sorted(p / drawing for p in root.glob("*") if (p / drawing).is_dir()))
    runs = []
    for base in bases:
        if not base.is_dir():
            continue
        for folder in sorted((d for d in base.iterdir() if d.is_dir()), reverse=True):
            records = _run_records(folder)
            if records:
                runs.append({"run_folder": str(folder), "name": folder.name,
                             "client": base.parent.name,
                             "records": [p.name for p in records]})
    return {"drawing": drawing, "runs": runs[:40]}


@router.post("/extract")
def estimate_extract(req: ExtractRequest,
                     x_sdi_key: Optional[str] = Header(default=None)):
    _check_key(x_sdi_key)
    kind = str(req.kind or "both").strip().lower()
    if kind not in ("boms", "routes", "both"):
        raise HTTPException(400, f"kind must be boms, routes or both — not {req.kind!r}")

    # THE RUN THE ESTIMATOR CHOSE, AND ONLY THAT RUN (SCRUM-132). This read
    # `config.OUTPUT_ROOT`, a name the service's configuration never defined, so every press
    # was a server error; and it looked for `json/<label>.json` under the share, where the
    # runner files nothing. Taking "the newest matching folder" instead would quietly extract
    # from the wrong evidence the day a second run lands, so nothing is chosen for them.
    raw = (req.run_folder or "").strip()
    if not raw and req.run_id:
        with _LOCK:
            run = _RUNS.get(str(req.run_id))
        if run is None:
            raise HTTPException(404, f"Run {req.run_id} is not known to this service — it "
                                     f"forgets runs when it restarts. Choose the run's "
                                     f"folder instead.")
        raw = run.output_path
    if not raw:
        raise HTTPException(400, "Choose the run to extract from. The extract is rebuilt from "
                                 "one run's saved record; it reads no drawings and never "
                                 "picks a run for you.")
    folder = _readable_run_folder(raw)
    if folder is None:
        raise HTTPException(403, f"{raw} is outside the folders this service may read.")
    if not folder.is_dir():
        raise HTTPException(404, f"No run folder at {folder}.")

    records = _run_records(folder)
    label = safe_segment(req.drawing_number or "") or _extract_job_label(req)
    if len(records) > 1:
        named = [p for p in records if p.stem.lower() == label.lower()]
        if len(named) != 1:
            raise HTTPException(409, f"{folder.name} holds {len(records)} run records ("
                                     + ", ".join(p.name for p in records)
                                     + ") and none is named for this drawing alone. Nothing "
                                       "was guessed.")
        records = named
    if not records:
        # NAMED, NOT EMPTY SHEETS. Blank tables would read as "this pack contains nothing",
        # which is the one answer this feature must never give by accident.
        raise HTTPException(
            404, f"{folder.name} holds no saved run record, so there is nothing to extract. "
                 f"A run that stopped before its record was written has none.")
    record_path = records[0]
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except Exception as err:                                             # noqa: BLE001
        raise HTTPException(422, f"{record_path.name} could not be read: "
                                 f"{type(err).__name__}: {err}")
    job = str(record.get("job_output_stem") or record_path.stem)
    built = record.get("build_stamp") or {}
    lines: List[str] = [
        f"Run {folder.name}, record {record_path.name}.",
        f"Record written {record.get('processed_at') or 'at a time it does not state'}.",
        ("Build " + str(built.get("line") or built.get("commit"))) if built
        else "Build: not recorded in this record.",
        "Reads no drawings and prices nothing: every figure is the saved run's."]

    # THE RUN'S OWN FILES FIRST. Every run writes its BOMs and routes beside its record, with
    # the full engine, at the time; the runner files them flat in the run folder under the names
    # the record lists. Those are this run's evidence exactly, and serving them needs nothing on
    # this server but the share.
    own: Dict[str, Path] = {}
    for k in ("xlsx", "html"):
        listed = str(((record.get("saved_output_paths") or {}).get(f"boms_and_routes_{k}")) or "")
        name = re.split(r"[\\/]", listed)[-1] if listed else ""
        if name and (folder / name).is_file():
            own[k] = folder / name
    if len(own) == 2:
        result: Dict[str, Any] = {"xlsx": str(own["xlsx"]), "html": str(own["html"]),
                                  "boms": None, "routes": None}
        lines.append("These are the files the run itself wrote, from this record.")
        if kind != "both":
            lines.append(f"The {'BOMs' if kind == 'boms' else 'routes'} are the "
                         f"{'BOMs' if kind == 'boms' else 'Routes'} sheet of that workbook.")
    else:
        # REBUILT OUT OF PROCESS, in the engine's own Python, like the override and parity
        # helpers. The extract reaches into engine modules that load the engine's `config`;
        # inside this service that name is the service's own, so loading them here would either
        # quietly degrade the file or bind the wrong settings. Derived files never go into the
        # run folder: they are written beside it, under the same client and drawing.
        root = Path(str(OUTPUT_ROOT))
        try:
            out_dir = root / "_extracts" / folder.relative_to(root)
        except ValueError:
            out_dir = folder.parent / f"{folder.name} extracts"
        if not Path(_ENGINE_PYTHON).exists():
            raise HTTPException(503, f"{folder.name} has no extract files of its own, and "
                                     f"rebuilding them needs the engine's Python, which is not "
                                     f"at {_ENGINE_PYTHON} on this machine. Set "
                                     f"SDI_ENGINE_PYTHON, or rebuild on the estimating laptop.")
        cmd = [_ENGINE_PYTHON, _EXTRACT_CLI, "--record", str(record_path), "--out", str(out_dir),
               "--job", job, "--want", kind]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180,
                                  cwd=str(_REPO_ROOT))
        except subprocess.TimeoutExpired:
            raise HTTPException(504, "The extract took longer than three minutes and was stopped.")
        try:
            result = json.loads((proc.stdout or "").strip().splitlines()[-1])
        except Exception:                                                # noqa: BLE001
            result = {}
        if proc.returncode != 0 or result.get("error") or not (result.get("xlsx")
                                                                or result.get("html")):
            why = result.get("error") or (proc.stderr or proc.stdout or "").strip()[-400:]
            raise HTTPException(500, f"The extract could not be built: {why}")
        lines.append("Rebuilt from this record by the engine; the run wrote no extract files.")

    # WHAT THE RECORD CAN AND CANNOT SUPPORT, said here rather than left to an empty sheet.
    if kind in ("routes", "both") and not result.get("routes"):
        lines.append("This record carries NO route decisions. That is a "
                     "fact about the record, not about the pack"
                     " — a run whose workbook stage did not complete has none. See "
                     "money_provenance on the record, which says why.")
    if kind in ("boms", "both") and not result.get("boms"):
        lines.append("This record carries NO BOM rows.")
    files = [f for f in (result.get("xlsx"), result.get("html")) if f]
    return {"ok": True, "kind": kind, "job": job, "run_folder": str(folder),
            "record": str(record_path), "processed_at": record.get("processed_at"),
            "xlsx": result.get("xlsx"), "html": result.get("html"),
            "downloads": [{"name": Path(f).name,
                           "url": "/api/file?path=" + urllib.parse.quote(str(f))}
                          for f in files],
            "boms": result.get("boms"), "routes": result.get("routes"), "lines": lines}
