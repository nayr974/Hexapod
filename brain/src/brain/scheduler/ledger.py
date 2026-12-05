"""The `jobs` table as the scheduler's ledger.

RRRobot keeps a `job_runs` history table of its own
(`scheduler.py:76-145`). The Hexapod store already has the table this
replaces -- `docs/contracts/store.md`, Tables: "`jobs` | keyed | job name |
`schedule`, `misfire_policy`, `after_guards` (json), `last_start`, `last_end`,
`last_status`, `running_pid`, `wall_cap_s` | scheduler state" -- and it is
keyed, one row per job, not a run history. So:

* the **row** carries the current truth: what the job is, when it last
  started and ended, how it ended, and (while it runs) the pid holding it.
  Every start, end, skip and misfire writes it.
* the **history** goes to `ledger` with `source = "scheduler"`, the source the
  contract already names for it, one row per event, carrying the detail the
  row has no column for (`scheduler.py:102`, "last 1,000 chars of output kept
  per run"). Nothing reads it back; it is the record.

Deriving the two timestamps the catch-up rule needs from one row is exact,
not an approximation, as long as `last_status` is written on every terminal
event:

    last_started_at  = last_start
    last_success_at  = last_end   if last_status == "success" else None

`scheduler.py:174-181` asks for `last_success >= previous_fire` (already ran)
and `last_started > last_success` (killed mid-run). With a single row the
second is "the last run did not succeed", which is the same set of jobs: a
job whose newest run failed or was killed has `last_started > last_success`
by definition, and one whose newest run succeeded has neither.
"""

from __future__ import annotations

import datetime as _dt
import logging
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

log = logging.getLogger("brain.scheduler")

WRITER = "brain.scheduler"

#: `scheduler.py:102`, `:242`.
DETAIL_CHARS = 1000

#: What `last_status` can hold. `running` is the only non-terminal one, and a
#: row still holding it at boot is a job that was killed mid-run.
RUNNING = "running"
SUCCESS = "success"
ERROR = "error"
SKIPPED = "skipped"
MISFIRE = "misfire"
#: Task 14 Part D, `REWRITE-PLAN.md` 6.1: an ambient job whose fire the speech
#: hold stopped. Recorded like a skip -- `last_end` and `last_status` move,
#: `last_start` does not -- so `should_catch_up`'s killed-mid-run rule reads a
#: held job exactly as it reads a skipped one, and a quiet job (which every
#: ambient job is) writes no `ledger` row for it at all.
HELD = "held"
#: **250: THE JOB RAN, REACHED ITS DEPENDENCY, AND THE DEPENDENCY WAS NOT
#: THERE.** Not `error` -- nothing is broken and nobody need look at the
#: code -- and emphatically not `success`, which is what it recorded until
#: today.
#:
#: Inside the gates241 outage `briefing_summarize` fired at 10:20:05.623Z,
#: wrote its own ledger row `unavailable / TierUnavailable: tier a is not
#: answering / items 78 / stories 0`, and then the SCHEDULER wrote
#: `success` over it 2.2 ms later. Ryan got no briefing that morning and
#: every status a reader of `jobs` could see was green; the only trace was
#: a row whose status is a word that is not an error.
#:
#: For `should_catch_up` this behaves exactly as `error` does and that is
#: deliberate: the job RAN, so `last_start` moves and `last_success_at`
#: stays None, which lands on the killed-mid-run branch and declines the
#: catch-up. A leg whose tier was down is not re-run by the catch-up path
#: today and this does not change that; 232's retry shape is where a retry
#: would go.
UNAVAILABLE = "unavailable"

#: The terminal statuses a HANDLER may ask for by returning them. `running`
#: is excluded because it is not terminal, and `error` because a handler
#: that wants `error` raises -- a handler quietly asking to be recorded as
#: broken, rather than raising and carrying a traceback, is a worse record
#: than the exception it swallowed.
HANDLER_STATUSES: frozenset[str] = frozenset({SKIPPED, HELD, MISFIRE, UNAVAILABLE})

#: The key a handler sets on its returned mapping to ask for one. Reserved,
#: and namespaced so it cannot collide with a payload's own fields: the
#: briefing's handler returns the same dict it writes to `state`.
HANDLER_STATUS_KEY = "job_status"

#: BRIEF 807: the end row's field holding each named stage's seconds and
#: rows read, `{stage: {"s": seconds, "rows": rows}}`.
STAGES_FIELD = "stages"

#: `scheduler.py:258`: a run killed at its wall-clock cap exits 124 and is
#: recorded `error`.
TIMEOUT_EXIT_CODE = 124


def _iso(when: _dt.datetime) -> str:
    """A wall-clock instant as UTC ISO 8601 with milliseconds, the store's form."""
    return (
        when.astimezone(_dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )


@dataclass(frozen=True)
class JobRow:
    """The `jobs` row, read back."""

    key: str
    last_start: _dt.datetime | None
    last_end: _dt.datetime | None
    last_status: str | None
    running_pid: int | None

    @property
    def last_success_at(self) -> _dt.datetime | None:
        return self.last_end if self.last_status == SUCCESS else None


def _parse(value: Any) -> _dt.datetime | None:
    if not value:
        return None
    text = str(value)
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return _dt.datetime.fromisoformat(text)
    except ValueError:  # pragma: no cover - only a hand-edited row gets here
        return None


class JobLedger:
    """Reads and writes one job's row, and appends the run history."""

    def __init__(self, store: Any, *, history: bool = True,
                 quiet: Iterable[str] = ()) -> None:
        self.store = store
        self.history = history
        #: Task 12 Part D: jobs whose runs keep their `jobs` row and write no
        #: `ledger` history. `JobSpec.quiet` says which; the integration
        #: probes are the reason (a 10 s probe times three integrations, on a
        #: table the contract never prunes).
        self.quiet: set[str] = set(quiet)

    # ------------------------------------------------------------- reading

    def row(self, name: str) -> JobRow | None:
        raw = self.store.get("jobs", name)
        if raw is None:
            return None
        pid = raw.get("running_pid")
        return JobRow(
            key=name,
            last_start=_parse(raw.get("last_start")),
            last_end=_parse(raw.get("last_end")),
            last_status=raw.get("last_status"),
            running_pid=int(pid) if pid is not None else None,
        )

    def last_success_at(self, name: str) -> _dt.datetime | None:
        row = self.row(name)
        return None if row is None else row.last_success_at

    # ------------------------------------------------------------- writing

    def register(self, spec: Any) -> None:
        """Write the job's declaration onto its row, at start-up.

        The three declaration columns (`schedule`, `misfire_policy`,
        `after_guards`) are what makes the table answerable without the yaml:
        the console reads the row, not the file.
        """
        schedule = spec.cron or (f"every {spec.every_s}s" if spec.every_s else None)
        self.store.set(
            "jobs",
            spec.name,
            {
                "schedule": schedule,
                "misfire_policy": spec.misfire,
                "after_guards": list(spec.after),
                "wall_cap_s": float(spec.wall_cap_s),
            },
            writer=WRITER,
        )

    def start(self, name: str, when: _dt.datetime) -> None:
        self.store.set(
            "jobs",
            name,
            {"last_start": _iso(when), "last_status": RUNNING, "running_pid": os.getpid()},
            writer=WRITER,
        )
        self._event(name, RUNNING, when, detail="", exit_code=None)

    def end(
        self,
        name: str,
        status: str,
        when: _dt.datetime,
        *,
        detail: str = "",
        exit_code: int | None = None,
        ms: float | None = None,
        stages: Mapping[str, Any] | None = None,
    ) -> None:
        self.store.set(
            "jobs",
            name,
            {"last_end": _iso(when), "last_status": status, "running_pid": None},
            writer=WRITER,
        )
        self._event(name, status, when, detail=detail, exit_code=exit_code, ms=ms,
                    stages=stages)

    def record(
        self,
        name: str,
        status: str,
        when: _dt.datetime,
        *,
        detail: str = "",
    ) -> None:
        """A run that never started: a skip, or a misfire.

        It writes `last_end` and `last_status` and leaves `last_start` alone,
        so the catch-up rule still sees the last run that really ran.
        """
        self.store.set(
            "jobs",
            name,
            {"last_end": _iso(when), "last_status": status, "running_pid": None},
            writer=WRITER,
        )
        self._event(name, status, when, detail=detail, exit_code=None)

    def mark_orphans(self, names: list[str], when: _dt.datetime) -> list[str]:
        """Boot reconciliation (`scheduler.py:125-131`): `running` rows become
        `error`. Returns the jobs that were killed mid-run."""
        orphans: list[str] = []
        for name in names:
            row = self.row(name)
            if row is not None and row.last_status == RUNNING:
                orphans.append(name)
                self.end(
                    name,
                    ERROR,
                    when,
                    detail=f"orphan: still 'running' at boot (pid {row.running_pid})",
                )
                log.warning("job %s was killed mid-run; row reconciled to error", name)
        return orphans

    # -------------------------------------------------------------- history

    def _event(
        self,
        name: str,
        status: str,
        when: _dt.datetime,
        *,
        detail: str,
        exit_code: int | None,
        ms: float | None = None,
        stages: Mapping[str, Any] | None = None,
    ) -> None:
        if not self.history or name in self.quiet:
            return
        payload: dict[str, Any] = {
            "job": name,
            "status": status,
            "at": _iso(when),
            "exit_code": exit_code,
            "ms": None if ms is None else round(ms, 1),
            "detail": detail[-DETAIL_CHARS:],
        }
        #: BRIEF 807: a job that names its stages (`job_meter.stage`) carries
        #: each one's seconds and rows read on its end row, one field; a job
        #: that names none writes the row it always did.
        if stages:
            payload[STAGES_FIELD] = {str(k): dict(v) for k, v in stages.items()}
        try:
            self.store.append("ledger", {"source": "scheduler", "json": payload}, writer=WRITER)
        except Exception as exc:  # pragma: no cover - the row is the record
            log.warning("scheduler ledger append failed for %s: %s", name, exc)

    def history_rows(self, limit: int = 50) -> list[dict[str, Any]]:
        """The run history, newest first. For `/health` and the tests."""
        rows = self.store.query(
            "ledger", where={"source": "scheduler"}, order="id desc", limit=limit
        )
        return [dict(r) for r in rows]
