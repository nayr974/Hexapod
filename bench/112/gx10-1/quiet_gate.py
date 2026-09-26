#!/usr/bin/env python3
"""The four-clause quiet gate for gx10-1, standalone and reusable.

WHAT IT DOES AND DOES NOT DO. It reads four clauses in ONE call and prints
them, then exits 0 on OPEN and NON-ZERO on SHUT. It restarts nothing, stops
nothing, and writes nothing: the store is opened read-only
(`sqlite3.connect("file:...?mode=ro", uri=True)`) and the only other I/O is
three HTTP GETs, one `docker inspect` and two bounded `docker logs` reads.
CLAUDE.md, "A gate's verdict GATES": the caller puts this command in front of
`systemctl` with `&&`, so a SHUT stops the chain on THIS command's exit status
and never on some other command's. It does NOT read `git status`; a restart
line still reads the gate and `git status` in the same call, because a restart
publishes the disk (CLAUDE.md, "A restart is a publish").

WHY IT IS NOT A brain IMPORT. The gate deliberately imports nothing from
`brain/`: a half-applied refactor in the live tree is un-importable for as long
as it takes to finish (CLAUDE.md, the worktree rule, 2026-09-25 05:5xZ), and a
gate that cannot run in that minute is a gate that is missing when it is most
needed. So every name the store's writer uses is copied here WITH the
file and line it was copied from, and the mutation harness beside this file
(`quiet_gate_receipts.py`) is the thing that imports the writer, builds the
fixture rows by CALLING it, and proves the spellings still agree.

=============================== THE FOUR CLAUSES ===============================

CLAUSE 1 -- no non-terminal run in the window.
    `runs` holds ONE ROW PER STATE TRANSITION (`brain/src/brain/store/schema.sql:24`,
    `brain/src/brain/turn/engine.py:4924-4925`), so the clause is THE LATEST
    STATE PER `run_id` WITHIN THE WINDOW BEING NON-TERMINAL. It is never a
    count of rows in PENDING or STREAMING: every completed run leaves those
    behind for ever (3,921 PENDING and 3,764 STREAMING rows in the live store
    on 2026-09-26; 7,367 of them on 2026-09-23, when the wrong shape was read
    at every gate of a night and fell in empty windows by luck -- CLAUDE.md,
    task 71).

    THE STATE NAMES ARE READ FROM THE WRITER'S SOURCE, not guessed and not
    taken from a census of values (a state that is young reads absent exactly
    like a state that does not exist):
      * `brain/src/brain/turn/states.py:21-29` -- the six members
        `PENDING STREAMING FINAL SILENT ABORTED ERROR`.
      * `brain/src/brain/turn/states.py:47` -- `TERMINAL = frozenset({FINAL,
        SILENT, ABORTED, ERROR})`, so NON-TERMINAL is exactly
        `{PENDING, STREAMING}`.
      * `brain/src/brain/turn/states.py:37-39` -- `RunState.stored` is the
        member NAME, which is what `runs.state` carries (the wire spelling is
        lowercase and never in this column).
      * `brain/src/brain/store/schema.sql:81-82` -- the column's own CHECK
        lists the same six, an independent second witness.
    The writer is `RunEngine._append_run_row`
    (`brain/src/brain/turn/engine.py:4924-4961`), which writes `state.stored`
    through `Store.append` (`brain/src/brain/store/store.py:277-296`).

    Ordering is by `id` (`MAX(id)` per `run_id`), not by `ts`: `ts` carries
    milliseconds and two transitions of one run can share one.

    LIMITATION, STATED. A run whose last transition is OLDER than the bound is
    invisible to this clause by construction -- an orphan left by a kill with
    no boot reconcile would not hold the gate shut. `engine.py:625-656` closes
    non-terminal runs as ERROR at boot, so an orphan does not survive a brain
    start; the all-time reading is printed as a DIAGNOSTIC (never a verdict)
    so that an orphan is visible without ever holding the gate shut for ever.

CLAUSE 2 -- no engine-side ERROR run since the engine last began SERVING.
    Bounded by the engine's own SERVE line, not by the window and not by the
    engine's process start. A fixed window false-positives on every planned
    boot, which is exactly when the brain most needs restarting (CLAUDE.md,
    2026-09-21 04:05Z), and the process start is 599 s too early on this box:
    the container's `State.StartedAt` is 2026-09-23T01:43:07.271874021Z and
    the serve line is 2026-09-23T01:53:06.025521514Z (measured 2026-09-26
    11:53Z). A warm that hit a loading engine logged `TierUnavailable` 81 s
    before the serve line and held a gate shut for ever (task 56).

    "ENGINE-SIDE" IS PARSED STRUCTURALLY FROM THE WRITER'S OWN FORMAT, never
    by a substring hunt. `runs.error` is written as
    `f"{type(exc).__name__}: {exc}"` (`brain/src/brain/turn/engine.py:2663`,
    and the same line at `:2426`, `:2791`, `:3106`), and the gateway's message
    formats are:
      * `TierUnavailable: tier <t> is not answering: <repr>`
        -- `brain/src/brain/gateway/gateway.py:1266`, a connect error.
      * `TierUnavailable: tier <t> dropped the connection: <repr>`
        -- `brain/src/brain/gateway/gateway.py:1274`, a transport error.
      * `EngineError: tier <t>: HTTP <status>: <body snippet>`
        -- `brain/src/brain/gateway/gateway.py:1254-1258`; engine-side only
        when `<status>` is 5xx. The status is taken from that FIXED POSITION
        and never searched for in the body, because the body is free text.
    NOT engine-side, and each one of these is a gate that was held shut:
      * `AmbientAborted: ... aborted_for_voice` -- the priority system working
        (`brain/src/brain/gateway/errors.py:104-141`, `REASON` at `:133`). A
        `LIKE '%tier a%'` pattern matched it and held a gate shut indefinitely
        (CLAUDE.md, task 56). Its message contains the words "tier a".
      * `AmbientHeld: ...` -- the yield rule, raised before anything is sent
        (`brain/src/brain/gateway/errors.py:75-101`).
      * `EngineError: ... HTTP 4xx` -- our own bad request, not the engine
        failing (the live store holds 5 such, all 2026-09-06).
      * `DeadlineExceeded`, `BadJson`, `ImageLimitExceeded`
        (`brain/src/brain/gateway/errors.py:36,45,66`). DEVIATION FROM THE
        BRIEF'S THREE-ITEM LIST, STATED: `DeadlineExceeded` can also be an
        engine that stalled, and this gate does NOT count it, because the
        brief names "TierUnavailable, a 5xx, or a connect error" and a gate
        that widens its own definition is a gate nobody can predict. It is
        printed in the breakdown, so a `DeadlineExceeded` run since serve is
        VISIBLE at every gate read without changing the verdict.
    The error TEXT is never printed: `docs/results` and this transcript get
    the class name (the token before the first `:`), the status for an
    `EngineError`, and counts. `EngineError`'s body snippet is the engine's
    reply to one of our prompts.

    A CLAUSE THAT CANNOT BE EVALUATED IS NOT A CLAUSE THAT PASSED. If the
    serve line cannot be established, clause 2 is FAILED and the gate is SHUT.

CLAUSE 3 -- Tier A answers `/v1/models` 200.
    `BRAIN_TIER_A_URL=http://127.0.0.1:18300`. THE PORT IS 18300. Not 8000,
    not 8600, not 18792: a `000` from a wrong port is indistinguishable from a
    dead service, and this session has twice read one as an outage. The gate
    distinguishes "answered non-200" (a server is there, the clause still
    fails) from "did not answer" (connect error or timeout) and prints which.

CLAUSE 4 -- STT and TTS ANSWERING, one request each, in the same call.
    With the speech box dead (gx10-2 wedged 2026-09-24 16:41Z), Ryan's words
    never reach the brain, no `runs` row is ever created to be in flight or to
    fail, Tier A answers 200, and clauses 1-3 all read OPEN through the whole
    outage (CLAUDE.md, the gate's fourth clause). So:
      * STT `ws://192.168.200.2:18801/v1/realtime` is a WEBSOCKET. The probe is
        HTTP at the same authority and path, and 426/400/404/401 are ANSWERING.
      * TTS `http://192.168.200.2:8013`.
      * ANY HTTP status is healthy, 404 and 401 included (both read 401 on
        2026-09-26 11:57Z, which is a server answering). Only a connect
        failure, a timeout or a `000` is not answering.
    Read-only GETs at gx10-2's endpoints are the whole of this gate's contact
    with that box; nothing else touches it.

============================= THE TIMESTAMP TRAPS ==============================

All four have bitten this project, and the gate carries an instrument for each
rather than a comment:
  1. `datetime('now',...)` returns a SPACE where the column has a `T`, and `T`
     sorts above a space, so that comparison silently does not filter (task
     39, 63 rows in a window that held none). No SQLite date function is used
     here at all: the bound is built in Python.
  2. An EPOCH cutoff against the TEXT column returns EVERYTHING, because any
     text compares greater than any integer in SQLite (task 89 B.5).
  3. A bound written WITH a trailing `Z` at a coarser precision than the
     column drops every row in its own boundary second, because `'.'` (0x2E)
     sorts below `'Z'` (0x5A). The bound is written to the precision the
     column carries: `store.py:125-127`'s
     `isoformat(timespec="milliseconds").replace("+00:00","Z")`, 24 characters.
     The docker serve stamp is RFC3339Nano and is TRUNCATED (never rounded) to
     that precision, so the boundary millisecond is included.
  4. THE WINDOW BOUND IS A REQUIRED ARGUMENT WITH NO EMPTY DEFAULT.
     `ts >= ''` admits every row ever written; on 2026-09-24 a gate called
     directly, bypassing its argument parsing, ran at `''`, counted all 16
     historical `TierUnavailable` rows as current and read SHUT.
     `--window-seconds` is `required=True` and must be a positive integer, and
     an empty or non-ISO `--serve-since` is refused with exit 2.
THE BOUND SELF-TEST runs on EVERY invocation, for BOTH bounds, inside the same
SQLite connection that will answer the clauses:
  * the column is confirmed `typeof(ts)='text'` with a sample, and the
    sample's length and suffix are compared against the bound's -- a bound of
    a different precision is refused, not silently used;
  * SQLite itself is asked `bound-1ms >= bound` (must be 0), `bound >= bound`
    (must be 1) and `bound+1ms >= bound` (must be 1). An epoch bound, a
    space-separated datetime or a coarse `Z` bound fails this before it can
    produce a verdict.
Each windowed count is printed beside its ALL-TIME control in the same call,
because equal is the instrument, not the answer.

================================ EXIT STATUS ==================================

  0  GATE OPEN   -- all four clauses OPEN.
  1  GATE SHUT   -- at least one clause SHUT or FAILED (including a clause
                    that could not be evaluated).
  2  usage, or the gate could not build a bound it trusts.

Written 2026-09-26 for `bench/112/gx10-1/`. Run with
`/home/ryan/Repos/Hexapod/.venv/bin/python`. Receipts, including the
must-open/must-shut exercise of every clause, are in
`quiet_gate_receipts.py` and `quiet_gate_receipts.txt` beside this file.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.request
from typing import Any

# --------------------------------------------------------------------- names

#: `brain/src/brain/turn/states.py:21-29`, the six members, verbatim.
ALL_STATES = ("PENDING", "STREAMING", "FINAL", "SILENT", "ABORTED", "ERROR")
#: `brain/src/brain/turn/states.py:47`, `TERMINAL`, verbatim.
TERMINAL_STATES = ("FINAL", "SILENT", "ABORTED", "ERROR")
#: Derived, never typed twice: the complement is what clause 1 looks for.
NON_TERMINAL_STATES = tuple(s for s in ALL_STATES if s not in TERMINAL_STATES)

DEFAULT_DB = "/home/ryan/.local/share/hexapod/hexapod.db"
DEFAULT_TIER_A = "http://127.0.0.1:18300"          # BRAIN_TIER_A_URL. 18300.
DEFAULT_STT = "ws://192.168.200.2:18801/v1/realtime"
DEFAULT_TTS = "http://192.168.200.2:8013"
DEFAULT_CONTAINER = "qwen38-flash"
#: The uvicorn/vLLM line that means the routes are being served.
SERVE_PATTERN = "Application startup complete"

OPEN, SHUT, FAILED = "OPEN", "SHUT", "FAILED"

# ----------------------------------------------------------------- timestamps


def _iso_ms(when: dt.datetime) -> str:
    """The store's own timestamp shape: `brain/src/brain/store/store.py:127`.

    Copied rather than imported (see the module docstring); the harness beside
    this file asserts the two agree by calling the writer.
    """
    return (
        when.astimezone(dt.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


_TS_RE = re.compile(
    r"^(?P<head>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})"
    r"(?:\.(?P<frac>\d+))?"
    r"(?P<off>Z|z|[+-]\d{2}:?\d{2})?$"
)


def normalise_store_ts(raw: str) -> str:
    """An RFC3339 stamp of any precision -> the store's ms+`Z` shape.

    TRUNCATES the fraction, never rounds: a bound that moves EARLIER keeps its
    own boundary millisecond, which is trap 3's safe direction.
    """
    text = (raw or "").strip()
    m = _TS_RE.match(text)
    if not m:
        raise ValueError(f"not an ISO-8601 timestamp: {text!r}")
    frac = (m.group("frac") or "")[:6].ljust(6, "0")
    off = m.group("off") or "Z"
    off = "+00:00" if off in ("Z", "z") else off
    when = dt.datetime.fromisoformat(f"{m.group('head').replace(' ', 'T')}.{frac}{off}")
    return _iso_ms(when.replace(microsecond=(when.microsecond // 1000) * 1000))


def _shift_ms(bound: str, delta_ms: int) -> str:
    when = dt.datetime.fromisoformat(bound.replace("Z", "+00:00"))
    return _iso_ms(when + dt.timedelta(milliseconds=delta_ms))


def bound_self_test(db: sqlite3.Connection, bound: str, label: str) -> dict[str, Any]:
    """Prove the bound filters, in the connection that will use it.

    Traps 1, 2 and 3 all present as a comparison that does not compare. This
    asks SQLite directly, and the caller treats a failure as fatal (exit 2).
    """
    below, equal, above = _shift_ms(bound, -1), bound, _shift_ms(bound, 1)
    got = db.execute(
        "SELECT (? >= ?), (? >= ?), (? >= ?)",
        (below, bound, equal, bound, above, bound),
    ).fetchone()
    sample = db.execute(
        "SELECT typeof(ts), length(ts), max(ts) FROM runs"
    ).fetchone()
    out = {
        "label": label,
        "bound": bound,
        "probe_below": got[0],
        "probe_equal": got[1],
        "probe_above": got[2],
        "column_typeof": sample[0],
        "column_length": sample[1],
        "column_max_ts": sample[2],
        "bound_length": len(bound),
    }
    ok = (got[0], got[1], got[2]) == (0, 1, 1)
    if sample[0] is not None:                      # an empty table has no sample
        ok = ok and sample[0] == "text" and sample[1] == len(bound)
        ok = ok and bound.endswith("Z") and str(sample[2]).endswith("Z")
    out["passed"] = bool(ok)
    return out


# --------------------------------------------------------------- clause 1


CLAUSE1_SQL = f"""
WITH touched AS (
    SELECT run_id, MAX(id) AS last_id
      FROM runs
     WHERE ts >= :bound
     GROUP BY run_id
)
SELECT r.run_id, r.state, r.ts
  FROM runs AS r
  JOIN touched AS t ON r.id = t.last_id
 WHERE r.state IN ({", ".join("'" + s + "'" for s in NON_TERMINAL_STATES)})
 ORDER BY r.id
""".strip()

CLAUSE1_CONTROL_SQL = (
    "SELECT (SELECT count(*) FROM runs WHERE ts >= :bound), (SELECT count(*) FROM runs)"
)

CLAUSE1_DIAGNOSTIC_SQL = f"""
WITH latest AS (SELECT run_id, MAX(id) AS last_id FROM runs GROUP BY run_id)
SELECT count(*)
  FROM runs AS r JOIN latest AS l ON r.id = l.last_id
 WHERE r.state IN ({", ".join("'" + s + "'" for s in NON_TERMINAL_STATES)})
""".strip()


def clause1(db: sqlite3.Connection, bound: str) -> dict[str, Any]:
    rows = db.execute(CLAUSE1_SQL, {"bound": bound}).fetchall()
    in_window, all_time = db.execute(CLAUSE1_CONTROL_SQL, {"bound": bound}).fetchone()
    orphans = db.execute(CLAUSE1_DIAGNOSTIC_SQL).fetchone()[0]
    return {
        "name": "no non-terminal run in the window",
        "verdict": OPEN if not rows else SHUT,
        "in_flight": len(rows),
        "in_flight_runs": [{"run_id": r[0], "state": r[1], "ts": r[2]} for r in rows],
        "rows_in_window": in_window,
        "rows_all_time": all_time,
        "window_equals_all_time": in_window == all_time and all_time > 0,
        "non_terminal_states": list(NON_TERMINAL_STATES),
        "diagnostic_all_time_non_terminal_latest": orphans,
        "sql": CLAUSE1_SQL,
        "sql_params": {"bound": bound},
        "control_sql": CLAUSE1_CONTROL_SQL,
    }


# --------------------------------------------------------------- clause 2

CLAUSE2_SQL = "SELECT id, ts, error FROM runs WHERE state = 'ERROR' AND ts >= :serve ORDER BY id"

_ENGINE_ERROR_RE = re.compile(r"^EngineError: tier (?P<tier>\S+): HTTP (?P<status>\d{3}): ")
_TIER_UNAVAILABLE_RE = re.compile(r"^TierUnavailable: tier (?P<tier>\S+) ")


def classify_error(error: str | None) -> tuple[bool, str]:
    """(is_engine_side, reason). Structural, from the writer's own format.

    Never a substring hunt: `AmbientAborted`'s own message contains "tier a",
    and an `EngineError` body can contain any three digits.
    """
    text = (error or "").strip()
    if not text:
        return False, "empty"
    cls = text.split(":", 1)[0]
    m = _TIER_UNAVAILABLE_RE.match(text)
    if m:
        return True, f"{cls} (tier {m.group('tier')})"
    m = _ENGINE_ERROR_RE.match(text)
    if m:
        status = int(m.group("status"))
        engine = 500 <= status <= 599
        return engine, f"{cls} HTTP {status} (tier {m.group('tier')})"
    return False, cls


def clause2(db: sqlite3.Connection, serve: str | None, source: str,
            note: str = "") -> dict[str, Any]:
    if serve is None:
        return {
            "name": "no engine-side ERROR run since the engine last began serving",
            "verdict": FAILED,
            "reason": f"could not establish the engine's serve line ({note or source})",
            "serve_line": None,
            "serve_line_source": source,
            "sql": CLAUSE2_SQL,
            "sql_params": None,
        }
    rows = db.execute(CLAUSE2_SQL, {"serve": serve}).fetchall()
    breakdown: dict[str, int] = {}
    engine_side = 0
    for _id, _ts, error in rows:
        is_engine, reason = classify_error(error)
        key = ("ENGINE-SIDE " if is_engine else "not engine-side ") + reason
        breakdown[key] = breakdown.get(key, 0) + 1
        engine_side += int(is_engine)
    all_error = db.execute("SELECT count(*) FROM runs WHERE state = 'ERROR'").fetchone()[0]
    return {
        "name": "no engine-side ERROR run since the engine last began serving",
        "verdict": OPEN if engine_side == 0 else SHUT,
        "engine_side_since_serve": engine_side,
        "error_rows_since_serve": len(rows),
        "error_rows_all_time": all_error,
        "breakdown": breakdown,            # class names and counts. Never the text.
        "serve_line": serve,
        "serve_line_source": source,
        "serve_line_note": note,
        "sql": CLAUSE2_SQL,
        "sql_params": {"serve": serve},
    }


# ------------------------------------------------------- the engine serve line


def _docker(args: list[str], timeout: float) -> tuple[int, str, str]:
    p = subprocess.run(
        ["docker", *args], capture_output=True, text=True, timeout=timeout, check=False
    )
    return p.returncode, p.stdout, p.stderr


def find_serve_line(container: str, scan_seconds: int, tail_lines: int,
                    timeout: float) -> tuple[str | None, str, str]:
    """The engine's own SERVE line, from a source this session may read.

    `docker exec` is REFUSED and stays refused; this never runs it. It reads
    the container's own recorded start time and then TWO BOUNDED slices of its
    stdout:
      * `--since StartedAt --until StartedAt+scan_seconds`, which is the boot
        (433 KB / 1,894 lines / 15 ms on 2026-09-26, against a 3-day log), and
      * `--tail tail_lines`, a backwards read (870 KB / 33 ms for 4,000 lines,
        12.4 h of this engine's log), so a serve line from a LATER in-container
        restart is seen rather than assumed away.
    Neither is a bulk read of the whole log, which on this box would evict the
    page cache the engine's n-gram table lives in (CLAUDE.md).

    NO LOG LINE IS RETURNED OR PRINTED. Only the leading timestamp of a line
    that matches the serve pattern leaves this function: an engine's log can
    carry request text.
    """
    try:
        rc, out, err = _docker(
            ["inspect", "--format", "{{.State.StartedAt}}", container], timeout
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "docker", f"docker inspect unavailable: {type(exc).__name__}"
    if rc != 0:
        return None, "docker", f"docker inspect exit {rc}: {err.strip()[:120]}"
    try:
        started = dt.datetime.fromisoformat(
            re.sub(r"(\.\d{6})\d+", r"\1", out.strip()).replace("Z", "+00:00")
        )
    except ValueError as exc:
        return None, "docker", f"unparseable StartedAt: {exc}"

    stamps: list[str] = []
    slices = [
        [
            "logs", "--timestamps",
            "--since", _iso_ms(started),
            "--until", _iso_ms(started + dt.timedelta(seconds=scan_seconds)),
            container,
        ],
        ["logs", "--timestamps", "--tail", str(tail_lines), container],
    ]
    for args in slices:
        try:
            rc, out, err = _docker(args, timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            return None, "docker", f"docker logs unavailable: {type(exc).__name__}"
        if rc != 0:
            return None, "docker", f"docker logs exit {rc}: {err.strip()[:120]}"
        # BOTH streams. The serve line is uvicorn's and arrives on the
        # container's STDERR: the first run of this gate (2026-09-26 12:01Z)
        # read clause 2 as FAILED because it scanned stdout alone, while the
        # hand command that found the line had merged the two with `2>&1`.
        for line in (out + err).splitlines():
            if SERVE_PATTERN in line:
                head = line.split(" ", 1)[0]
                try:
                    stamps.append(normalise_store_ts(head))
                except ValueError:
                    continue
    if not stamps:
        return (
            None,
            f"docker logs {container}",
            f"no {SERVE_PATTERN!r} line in the boot slice "
            f"(StartedAt +{scan_seconds}s) or the last {tail_lines} lines",
        )
    serve = max(stamps)
    return (
        serve,
        f"docker logs {container}",
        f"{len(stamps)} serve line(s) seen; latest taken. "
        f"StartedAt {_iso_ms(started)} (process start is NOT the serve line)",
    )


# ------------------------------------------------------------ clauses 3 and 4


def probe(url: str, timeout: float) -> dict[str, Any]:
    """One GET. Answered (any status) vs did not answer, and which."""
    target = re.sub(r"^ws://", "http://", re.sub(r"^wss://", "https://", url))
    try:
        with urllib.request.urlopen(                       # noqa: S310 - fixed schemes
            urllib.request.Request(target, method="GET"), timeout=timeout
        ) as r:
            return {"url": url, "probed": target, "answered": True, "status": r.status}
    except urllib.error.HTTPError as exc:
        return {"url": url, "probed": target, "answered": True, "status": exc.code}
    except urllib.error.URLError as exc:
        reason = exc.reason
        name = type(reason).__name__ if isinstance(reason, BaseException) else str(reason)
        return {"url": url, "probed": target, "answered": False, "status": "000",
                "failure": name}
    except TimeoutError:
        return {"url": url, "probed": target, "answered": False, "status": "000",
                "failure": "timeout"}
    except Exception as exc:                               # noqa: BLE001 - a gate never raises
        return {"url": url, "probed": target, "answered": False, "status": "000",
                "failure": type(exc).__name__}


def clause3(tier_a_url: str, timeout: float) -> dict[str, Any]:
    url = tier_a_url.rstrip("/") + "/v1/models"
    got = probe(url, timeout)
    if not got["answered"]:
        verdict, why = SHUT, f"DID NOT ANSWER ({got.get('failure')})"
    elif got["status"] == 200:
        verdict, why = OPEN, "answered 200"
    else:
        verdict, why = SHUT, f"ANSWERED {got['status']}, not 200"
    return {
        "name": "Tier A answers /v1/models 200",
        "verdict": verdict, "reading": why, "probe": got,
    }


def clause4(stt_url: str, tts_url: str, timeout: float) -> dict[str, Any]:
    stt, tts = probe(stt_url, timeout), probe(tts_url, timeout)
    both = stt["answered"] and tts["answered"]
    return {
        "name": "STT and TTS answering",
        "verdict": OPEN if both else SHUT,
        "reading": " | ".join(
            f"{tag} {p['status']}" + ("" if p["answered"] else f" {p.get('failure')} NOT ANSWERING")
            for tag, p in (("STT", stt), ("TTS", tts))
        ),
        "stt": stt, "tts": tts,
    }


# ------------------------------------------------------------------ the gate


def read_gate(args: argparse.Namespace) -> dict[str, Any]:
    at = dt.datetime.now(dt.UTC)
    bound = _iso_ms(at - dt.timedelta(seconds=args.window_seconds))
    db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True, timeout=args.sqlite_timeout)
    try:
        selftests = [bound_self_test(db, bound, "clause 1 window bound")]
        if args.serve_since is not None:
            serve, source, note = normalise_store_ts(args.serve_since), \
                "--serve-since (OPERATOR OVERRIDE)", "not read from the engine"
        else:
            serve, source, note = find_serve_line(
                args.engine_container, args.serve_scan_seconds, args.serve_tail_lines,
                args.docker_timeout,
            )
        if serve is not None:
            selftests.append(bound_self_test(db, serve, "clause 2 serve bound"))
        c1 = clause1(db, bound)
        c2 = clause2(db, serve, source, note)
    finally:
        db.close()
    c3 = clause3(args.tier_a_url, args.http_timeout)
    c4 = clause4(args.stt_url, args.tts_url, args.http_timeout)
    clauses = [c1, c2, c3, c4]
    bounds_ok = all(t["passed"] for t in selftests)
    verdict = OPEN if bounds_ok and all(c["verdict"] == OPEN for c in clauses) else SHUT
    return {
        "at": _iso_ms(at),
        "host_window_bound": bound,
        "window_seconds": args.window_seconds,
        "db": args.db,
        "db_mode": "ro",
        "bound_self_tests": selftests,
        "bound_self_tests_passed": bounds_ok,
        "clauses": clauses,
        "verdict": verdict,
        "exit": 0 if verdict == OPEN else 1,
    }


def render(result: dict[str, Any]) -> str:
    lines = [
        f"quiet gate   at {result['at']}  (this box's own clock, UTC)",
        f"  store      {result['db']}  (opened mode=ro)",
        f"  window     {result['window_seconds']} s  ->  ts >= '{result['host_window_bound']}'",
    ]
    for t in result["bound_self_tests"]:
        lines.append(
            f"  bound test {t['label']}: {'PASS' if t['passed'] else 'FAIL'} "
            f"(below={t['probe_below']} equal={t['probe_equal']} above={t['probe_above']}; "
            f"column typeof={t['column_typeof']} len={t['column_length']} "
            f"bound len={t['bound_length']}; max(ts)={t['column_max_ts']})"
        )
    c1, c2, c3, c4 = result["clauses"]
    lines += [
        "",
        f"CLAUSE 1  {c1['verdict']:6}  {c1['name']}",
        f"            latest state per run_id in the window, non-terminal "
        f"{c1['non_terminal_states']}: {c1['in_flight']}",
        f"            runs rows in window {c1['rows_in_window']} of "
        f"{c1['rows_all_time']} all-time"
        + ("   <-- EQUAL: check the bound" if c1["window_equals_all_time"] else ""),
        f"            diagnostic (NOT a clause): all-time run_ids whose latest "
        f"state is non-terminal: {c1['diagnostic_all_time_non_terminal_latest']}",
        f"            SQL: {' '.join(c1['sql'].split())}",
        f"            params: {c1['sql_params']}",
        "",
        f"CLAUSE 2  {c2['verdict']:6}  {c2['name']}",
        f"            serve line: {c2['serve_line']}  [{c2['serve_line_source']}]",
        f"            {c2.get('serve_line_note') or c2.get('reason', '')}",
    ]
    if c2["verdict"] != FAILED:
        lines += [
            f"            engine-side ERROR runs since serve: "
            f"{c2['engine_side_since_serve']}  "
            f"(ERROR rows since serve {c2['error_rows_since_serve']} of "
            f"{c2['error_rows_all_time']} all-time)",
            f"            breakdown (class names and counts, never the text): "
            f"{c2['breakdown'] or '{}'}",
            f"            SQL: {' '.join(c2['sql'].split())}",
            f"            params: {c2['sql_params']}",
        ]
    lines += [
        "",
        f"CLAUSE 3  {c3['verdict']:6}  {c3['name']}",
        f"            {c3['probe']['probed']} -> {c3['reading']}",
        "",
        f"CLAUSE 4  {c4['verdict']:6}  {c4['name']}",
        f"            {c4['stt']['url']} -> {c4['stt']['status']}"
        + ("" if c4["stt"]["answered"] else f" {c4['stt'].get('failure')} NOT ANSWERING"),
        f"            {c4['tts']['url']} -> {c4['tts']['status']}"
        + ("" if c4["tts"]["answered"] else f" {c4['tts'].get('failure')} NOT ANSWERING"),
        "",
        f"GATE {result['verdict']}   (exit {result['exit']})",
    ]
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="quiet_gate.py",
        description="The four-clause quiet gate for gx10-1. Exits non-zero on SHUT.",
    )
    # TRAP 4: REQUIRED, no default, and no empty value.
    p.add_argument("--window-seconds", type=int, required=True,
                   help="clause 1's window, in seconds. REQUIRED; no default, "
                        "because ts >= '' admits every row ever written.")
    p.add_argument("--db", default=DEFAULT_DB)
    p.add_argument("--tier-a-url", default=DEFAULT_TIER_A)
    p.add_argument("--stt-url", default=DEFAULT_STT)
    p.add_argument("--tts-url", default=DEFAULT_TTS)
    p.add_argument("--engine-container", default=DEFAULT_CONTAINER)
    p.add_argument("--serve-since", default=None,
                   help="OPERATOR OVERRIDE for clause 2's bound (ISO 8601). "
                        "Omit it and the gate reads the engine's own serve line.")
    p.add_argument("--serve-scan-seconds", type=int, default=3600)
    p.add_argument("--serve-tail-lines", type=int, default=4000)
    p.add_argument("--http-timeout", type=float, default=3.0)
    p.add_argument("--docker-timeout", type=float, default=15.0)
    p.add_argument("--sqlite-timeout", type=float, default=5.0)
    p.add_argument("--json", action="store_true", help="also print the reading as JSON")
    args = p.parse_args(argv)
    if args.window_seconds <= 0:
        p.error("--window-seconds must be a positive integer")
    if args.serve_since is not None:
        try:
            normalise_store_ts(args.serve_since)
        except ValueError as exc:
            p.error(f"--serve-since: {exc}")   # an empty bound is refused here
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        result = read_gate(args)
    except sqlite3.Error as exc:
        print(f"quiet gate: store unreadable: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(render(result))
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    if not result["bound_self_tests_passed"]:
        print("quiet gate: A BOUND FAILED ITS SELF-TEST; no verdict is trustworthy",
              file=sys.stderr)
        return 2
    return int(result["exit"])


if __name__ == "__main__":
    raise SystemExit(main())
