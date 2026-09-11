#!/usr/bin/env python3
"""task 28 Part G: replay ONE fixed utterance through the live brain until THREE
CLEAN runs are collected, and decompose each reply the way Part E's turn 2 was.

WHY THIS EXISTS.  Turn 2 of Ryan's spoken turns (run `r8a8a7a3760f4`, task 26
Part E / task 28 Part F) had a 1,338 ms audible gap.  The brain's own per-chunk
TTS trace said what it was:

  * the transport is clear -- 2.51 ms was the worst brain-send lag over 90 chunks
  * synthesis is a flat ~560 ms floor on every clause, first or last
  * the one anomalous term is 815.6 ms of Tier A decode-wait in FRONT of clause 2
  * and the silence the audio budget predicts from that is 815.3 ms -- the same
    number to 0.4 ms, so the gap IS the decode-wait and nothing else

  * the cause is the cut: clause 0 was 5 characters ("Ryan." -- the model opens
    with a vocative) and clause 1 was 1 character.  Six characters buy 1,120 ms
    of audio and cost 1,109 ms of synthesis, so the Pi starts speaking with ~11 ms
    of reserve and starves while Tier A decodes the next 85-char clause.
    `ClauseCutter._first_boundary` in `brain/src/brain/gateway_voice/tts.py`
    returns on any SENTENCE_MARKS (".!?...") BEFORE it consults `first_min_words`,
    so the 8-word floor that exists cannot prevent this.

This script re-drives THE SAME utterance so that decomposition can be taken N
times on the arm as it stands (the baseline) and N times again after a cut knob
is changed (the later arm), with nothing else different between them.

THE CONTAMINATION CHECK, AND WHY EVERY ARM IS THREE *CLEAN* RUNS.  The robot
speaks on its own.  No human has spoken to it since 04:50:08Z on 2026-09-11, yet
turns keep firing every 3 to 11 minutes -- ambient / proactive turns on the same
`reachy` session.  One of those landing inside a replay contends for Tier A and
for gx10-2's single TTS engine, which is exactly the confound this replay exists
to rule out.  So each attempt's window is checked against the brain log:

    /home/ryan/.local/state/hexapod/log/brain.log        (read-only, tail only)
    "yield: ambient jobs held (first token of <run id>)"  -- brain.scheduler

Any run id OTHER than this attempt's own that produced a first token inside the
attempt's window contaminates it.  A contaminated attempt is DISCARDED and
re-run, until `--runs` clean runs are collected or `--max-attempts` is hit.
Nothing is done to the robot to make a window quiet: the ambient speech is the
mind doing what it is for.  This observes and retries around it.

Every discarded attempt is still written out in full, marked `clean: false` and
`discarded: true`, with the contaminating run ids and their timestamps.  The
summary states, in order: how many clean runs, how many discarded, and what
contaminated each.  The p50/min/max statistics are computed over the CLEAN runs
only, and say so.

WHAT IT REUSES AND WHAT IT DOES NOT HAND-ROLL.  The auth and the turn path are
the supported ones: `RobotTurn`, `read_token` and `ROBOT_TOKEN_KEYS` are
IMPORTED from `bench/19/partB/speak_trace.py`, the instrument task 19 built, and
driven exactly the way `bench/26/gx10-1/partD/second_busy.py` drives them -- the
token is read in-process from the env file and put in an `Authorization: Bearer`
header, never printed, never in a URL, never written to an output file.  The
session is `reachy`, `speak_trace`'s own `--run-session` default and the session
Part E's turns were spoken on, so the Pi is the speaker and the row this script
reads is the Pi's socket's row.

WHAT IT DOES NOT DO.  It starts nothing, stops nothing, restarts nothing, edits
no brain source and no env file.  The store is opened `mode=ro`.  The brain log
is opened `rb` and read from a tail offset -- never truncated, never rotated,
never git-added: a live writer holds it.  The only files it writes are its own
under `--out`.

    # the self-check: no turn is driven; the EXISTING turn-2 row is decomposed
    # and checked against the four numbers above
    uv run python bench/28/gx10-1/partG-replay/replay_turn2.py --dry-run

    # the baseline arm: three CLEAN replays of the utterance, 15 s apart
    uv run python bench/28/gx10-1/partG-replay/replay_turn2.py \
        --label baseline --runs 3 --gap 15

    # the later arm, after the cut knob is changed (same command, new label)
    uv run python bench/28/gx10-1/partG-replay/replay_turn2.py \
        --label min20 --runs 3 --gap 15

A NOTE ON `--row-wait`.  The `tts_trace` row is written when the LAST chunk of
the reply has been handed to the socket, which is well after the run reaches its
terminal state: on turn 2 the run's decode was done by ~6.9 s and the row landed
at 26.1 s.  The wait is bounded (it never spins forever) and it is a poll of the
store BY RUN ID -- it cannot match itself and it never fires on empty output.
If an attempt ends with `trace_missing`, the reply was longer than the bound,
not absent; re-run with a larger `--row-wait`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import re
import sqlite3
import sys
import time
from datetime import UTC, datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[3]  # bench/28/gx10-1/partG-replay -> the repo root

sys.path.insert(0, str(REPO / "bench/19/partB"))
from speak_trace import (  # noqa: E402  (the path is set on the line above)
    ROBOT_TOKEN_KEYS,
    RobotTurn,
    pct,  # the nearest-rank percentile rule bench/10 and task 19 use
    read_token,
)

SCHEMA = "bench28-partG-replay/2"

#: The utterance, exactly as Ryan spoke it in turn 2 of Part E.
UTTERANCE = "I don't think this is in your long."

#: Turn 2 itself: the row `--dry-run` decomposes, and the numbers it must get.
KNOWN_RUN_ID = "r8a8a7a3760f4"
KNOWN = {
    "clause 2 wait for Tier A, ms": ("wait", 815.6, 0.05),
    "clause 2 synthesis, ms": ("synth", 570.7, 0.05),
    "largest dry gap, ms (rounded)": ("gap", 815.0, 0.5),
    "largest brain-send lag, ms": ("lag", 2.51, 0.005),
}

DEFAULT_STORE = "/home/ryan/.local/share/hexapod/hexapod.db"
DEFAULT_ENV_FILE = "~/.config/hexapod/brain.env"
DEFAULT_ROBOT_URL = "ws://127.0.0.1:18792/robot"
#: `speak_trace.py`'s own `--run-session` default, and the session Part E's
#: turns were spoken on.  The Pi speaks what lands here.
DEFAULT_SESSION = "reachy"

#: The brain's own log, and the scheduler line that marks a run's first token.
DEFAULT_BRAIN_LOG = "/home/ryan/.local/state/hexapod/log/brain.log"
AMBIENT_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2}) (?P<time>\d{2}:\d{2}:\d{2}),(?P<ms>\d{3})\b"
    r".*yield: ambient jobs held \(first token of (?P<run_id>[A-Za-z0-9_-]+)\)"
)
#: The log's stamps are naive.  `timedatectl` on gx10-1 reports `Etc/UTC`, and
#: the ambient turns the coordinator listed in UTC line up with them exactly, so
#: they are read as UTC.
LOG_TZ = UTC
#: How much of the tail of the log to read.  A replay window is minutes wide and
#: the log grows at a few MB a day, so this is generous; the file is never read
#: whole and never written.
DEFAULT_LOG_TAIL_BYTES = 8_000_000

TTS_TRACE_EVENT = "tts_trace"
TTS_TRACE_WRITER = "brain.gateway_voice"

#: `chunk_fields` as the brain writes it today; used only if a row omits it.
DEFAULT_CHUNK_FIELDS = ("index", "bytes", "t_chunk_received_ms", "t_sent_to_pi_ms")

#: raw per-chunk arrays are dropped from a run json above this many chunks, so
#: no file under bench/ can approach the 5 MB rule (90 chunks is ~6 kB).
MAX_CHUNKS_IN_JSON = 4000
MAX_JSON_BYTES = 4 * 1024 * 1024


# ---------------------------------------------------------------- utilities


def iso(epoch: float | None = None) -> str:
    return (
        datetime.fromtimestamp(time.time() if epoch is None else epoch, UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def utc_now() -> datetime:
    """The real clock, to the millisecond.  Every window stamp comes from here."""
    return datetime.now(timezone.utc)  # noqa: UP017 -- spelled as the brief names it


def stamp(when: datetime) -> str:
    """ISO-8601 with milliseconds, UTC, `...Z` -- e.g. 2026-09-11T06:12:03.418Z.

    Never rounded to the second: the events gx10-2 slices to these windows are
    hundreds of milliseconds apart.
    """
    return when.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def mark(text: str) -> None:
    """A timestamped progress line, from the real clock.

    Every long step prints one before it starts and one when it ends, so a
    stall is never mistaken for a long step -- including inside the retry loop,
    where each attempt says whether it was clean or discarded and why.
    """
    print(f"[{stamp(utc_now())}] {text}", flush=True)


def store_uri(path: pathlib.Path) -> str:
    return f"file:{path}?mode=ro"


def fmt(value, nd: int = 1) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.{nd}f}"
    return str(value)


# ------------------------------------------------------------- the store


TRACE_SQL = """
select id, ts, writer, source, json
  from ledger
 where source = 'gateway'
   and writer = ?
   and json_extract(json,'$.event') = ?
   and json_extract(json,'$.run_id') = ?
 order by id asc
"""


def fetch_trace_rows(store: pathlib.Path, run_id: str) -> list[dict]:
    """Every `tts_trace` row for `run_id`.  Read-only, `mode=ro`, as task 10
    reads the store.  Returns the ROWS, not a count: a count is not evidence."""
    conn = sqlite3.connect(store_uri(store), uri=True)
    try:
        rows = conn.execute(TRACE_SQL, (TTS_TRACE_WRITER, TTS_TRACE_EVENT, run_id)).fetchall()
    finally:
        conn.close()
    out: list[dict] = []
    for row_id, ts, writer, source, payload in rows:
        try:
            body = json.loads(payload)
        except (TypeError, ValueError):
            continue
        if isinstance(body, dict):
            body["_id"] = int(row_id)
            body["_ts"] = ts
            body["_writer"] = writer
            body["_source"] = source
            out.append(body)
    return out


def print_rows(rows: list[dict], what: str) -> None:
    """Print the rows themselves.  Never report a match as a bare count."""
    if not rows:
        print(f"  {what}: no row")
        return
    for row in rows:
        totals = row.get("totals") or {}
        print(
            f"  {what}: ledger id={row['_id']} ts={row['_ts']} writer={row['_writer']} "
            f"source={row['_source']} event={row.get('event')} run_id={row.get('run_id')} "
            f"session={row.get('session_id')} socket={row.get('socket_id')} "
            f"clauses={totals.get('clauses')} chunks={totals.get('chunks')} "
            f"audio_s={totals.get('audio_seconds')}"
        )


# ------------------------------------------------- the contamination check


def first_token_lines(
    log_path: pathlib.Path, tail_bytes: int = DEFAULT_LOG_TAIL_BYTES
) -> tuple[list[dict], str]:
    """Every `yield: ambient jobs held (first token of <run id>)` line in the
    tail of the brain log, as `{run_id, ts, line}`.

    The file is opened `rb` and read from an offset.  It is never truncated,
    never rotated, never git-added: a live writer holds it.
    """
    try:
        size = log_path.stat().st_size
    except OSError as exc:
        return [], f"{type(exc).__name__}: {exc}"
    start = max(0, size - tail_bytes)
    try:
        with log_path.open("rb") as handle:
            handle.seek(start)
            blob = handle.read()
    except OSError as exc:
        return [], f"{type(exc).__name__}: {exc}"
    text = blob.decode("utf-8", "replace")
    if start:
        # the first line is probably a fragment; drop it rather than mis-parse
        text = text.partition("\n")[2]
    out: list[dict] = []
    for line in text.splitlines():
        m = AMBIENT_RE.match(line)
        if not m:
            continue
        stamp = datetime.strptime(
            f"{m.group('date')} {m.group('time')}.{m.group('ms')}", "%Y-%m-%d %H:%M:%S.%f"
        ).replace(tzinfo=LOG_TZ)
        out.append(
            {
                "run_id": m.group("run_id"),
                "ts": stamp.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "epoch": stamp.timestamp(),
                "line": line.strip(),
            }
        )
    return out, ""


def contamination(
    log_path: pathlib.Path,
    my_run_id: str | None,
    window_start: float,
    window_end: float,
    tail_bytes: int = DEFAULT_LOG_TAIL_BYTES,
) -> dict:
    """Which OTHER run ids produced a first token inside this attempt's window.

    `clean` is true only when that list is empty.  The list is what is reported,
    with each id's timestamp and the log line it came from -- a count is not
    evidence.
    """
    lines, error = first_token_lines(log_path, tail_bytes)
    inside = [row for row in lines if window_start <= row["epoch"] <= window_end]
    mine = [row for row in inside if my_run_id and row["run_id"] == my_run_id]
    others = [row for row in inside if not (my_run_id and row["run_id"] == my_run_id)]
    return {
        "log": str(log_path),
        "log_error": error,
        "pattern": "yield: ambient jobs held (first token of <run id>)",
        "window": {
            "t_start_utc": stamp(datetime.fromtimestamp(window_start, UTC)),
            "t_end_utc": stamp(datetime.fromtimestamp(window_end, UTC)),
            "seconds": round(window_end - window_start, 3),
        },
        "my_run_id": my_run_id,
        "my_first_token": mine[0] if mine else None,
        "other_run_ids_in_window": [
            {"run_id": row["run_id"], "ts": row["ts"], "line": row["line"]} for row in others
        ],
        "clean": (not others) and not error,
        "note": (
            "the brain log could not be read; an attempt is NOT called clean on a "
            "failed check" if error else ""
        ),
    }


def print_contamination(con: dict, what: str) -> None:
    others = con["other_run_ids_in_window"]
    window = con["window"]
    print(
        f"  {what} contamination check: window {window['t_start_utc']} .. {window['t_end_utc']}"
        f" ({window['seconds']:.1f} s), my run {con['my_run_id']}"
    )
    if con["log_error"]:
        print(f"    ! the brain log could not be read: {con['log_error']}")
    if not others:
        print("    other run ids with a first token inside the window: none -- CLEAN")
        return
    print("    other run ids with a first token inside the window -- CONTAMINATED:")
    for row in others:
        print(f"      {row['ts']}  {row['run_id']}   {row['line']}")


# -------------------------------------------------------- the decomposition


def decompose(trace: dict) -> dict:
    """The per-clause table, the audio budget and the send lag, from one row.

    * wait for Tier A  = `t_request_ms` - the previous clause's `t_end_ms`
                         (0 for clause 0: there is nothing in front of it)
    * synthesis        = `t_engine_first_byte_ms` - `t_request_ms`
    * audio            = bytes / (sample_rate * 2) * 1000   (16-bit mono PCM)
    * playback_start   = max(this clause's first byte, the previous clause's
                             playback_end)   -- the Pi plays gapless or waits
    * playback_end     = playback_start + audio
    * slack to next    = the next clause's first byte - this playback_end.
                         POSITIVE is a DRY GAP: the speaker ran out of audio
                         that many ms before the next clause's first byte.
    """
    rate = int(trace.get("sample_rate") or 24000)
    clauses = list(trace.get("clauses") or [])
    fields = list(trace.get("chunk_fields") or DEFAULT_CHUNK_FIELDS)
    index_of = {name: i for i, name in enumerate(fields)}
    chunks = list(trace.get("chunks") or [])

    table: list[dict] = []
    prev_end_ms: float | None = None
    prev_playback_end: float | None = None
    for i, clause in enumerate(clauses):
        request = clause.get("t_request_ms")
        first_byte = clause.get("t_engine_first_byte_ms")
        end = clause.get("t_end_ms")
        nbytes = clause.get("bytes") or 0
        wait = 0.0 if i == 0 else (
            None if (request is None or prev_end_ms is None) else round(request - prev_end_ms, 3)
        )
        synth = (
            None if (first_byte is None or request is None) else round(first_byte - request, 3)
        )
        audio_ms = round(nbytes / (rate * 2) * 1000.0, 3) if rate else None
        if first_byte is None or audio_ms is None:
            start = play_end = None
        else:
            start = first_byte if prev_playback_end is None else max(first_byte, prev_playback_end)
            play_end = round(start + audio_ms, 3)
        table.append(
            {
                "index": clause.get("index", i),
                "chars": clause.get("chars"),
                "bytes": nbytes,
                "t_request_ms": request,
                "t_engine_first_byte_ms": first_byte,
                "t_end_ms": end,
                "wait_for_tier_a_ms": wait,
                "synthesis_ms": synth,
                "audio_ms": audio_ms,
                "playback_start_ms": None if start is None else round(start, 3),
                "playback_end_ms": play_end,
                "slack_to_next_ms": None,
                "pause_ms": clause.get("pause_ms"),
            }
        )
        prev_end_ms = end
        prev_playback_end = play_end

    dry_gaps: list[dict] = []
    for i in range(len(table) - 1):
        end = table[i]["playback_end_ms"]
        nxt = table[i + 1]["t_engine_first_byte_ms"]
        if end is None or nxt is None:
            continue
        slack = round(nxt - end, 3)
        table[i]["slack_to_next_ms"] = slack
        if slack > 0:
            dry_gaps.append(
                {
                    "after_clause": table[i]["index"],
                    "before_clause": table[i + 1]["index"],
                    "gap_ms": slack,
                    "wait_for_tier_a_ms_of_next": table[i + 1]["wait_for_tier_a_ms"],
                    "synthesis_ms_of_next": table[i + 1]["synthesis_ms"],
                }
            )

    lag_i, recv_i = index_of.get("t_sent_to_pi_ms"), index_of.get("t_chunk_received_ms")
    lags: list[float] = []
    worst = None
    if lag_i is not None and recv_i is not None:
        for chunk in chunks:
            if len(chunk) <= max(lag_i, recv_i):
                continue
            sent, received = chunk[lag_i], chunk[recv_i]
            if sent is None or received is None:
                continue
            lag = round(sent - received, 3)
            lags.append(lag)
            if worst is None or lag > worst["lag_ms"]:
                worst = {
                    "index": chunk[index_of["index"]] if "index" in index_of else None,
                    "lag_ms": lag,
                    "t_chunk_received_ms": received,
                    "t_sent_to_pi_ms": sent,
                }

    largest = max(dry_gaps, key=lambda g: g["gap_ms"]) if dry_gaps else None
    first = table[0] if table else {}
    return {
        "sample_rate": rate,
        "t0_ts": trace.get("t0_ts"),
        "run_id": trace.get("run_id"),
        "session_id": trace.get("session_id"),
        "ledger_id": trace.get("_id"),
        "ledger_ts": trace.get("_ts"),
        "totals": trace.get("totals"),
        "clause_count": len(table),
        "clauses": table,
        "first_audio_ms": first.get("t_engine_first_byte_ms"),
        "first_clause_chars": first.get("chars"),
        "first_clause_audio_ms": first.get("audio_ms"),
        "dry_gaps": dry_gaps,
        "dry_gap_count": len(dry_gaps),
        "largest_dry_gap_ms": None if largest is None else largest["gap_ms"],
        "largest_dry_gap_before_clause": None if largest is None else largest["before_clause"],
        "dry_gap_total_ms": round(sum(g["gap_ms"] for g in dry_gaps), 3),
        "send_lag_ms_max": None if not lags else max(lags),
        "send_lag_ms_p50": pct(lags, 0.5),
        "send_lag_ms_p90": pct(lags, 0.9),
        "send_lag_ms_min": None if not lags else min(lags),
        "send_lag_chunks": len(lags),
        "send_lag_worst_chunk": worst,
        "max_wait_for_tier_a_ms": max(
            (c["wait_for_tier_a_ms"] for c in table if c["wait_for_tier_a_ms"] is not None),
            default=None,
        ),
    }


def print_decomposition(dec: dict, title: str) -> None:
    print()
    print(f"== {title}")
    totals = dec.get("totals") or {}
    print(
        f"   run {dec.get('run_id')}  session {dec.get('session_id')}  "
        f"ledger id {dec.get('ledger_id')} at {dec.get('ledger_ts')}"
    )
    print(
        f"   sample_rate {dec['sample_rate']} Hz  t0 {dec.get('t0_ts')}  "
        f"clauses {dec['clause_count']}  chunks {totals.get('chunks')}  "
        f"audio {totals.get('audio_seconds')} s"
    )
    print(
        f"   FIRST AUDIO (clause 0 engine first byte): {fmt(dec['first_audio_ms'])} ms"
        f"   [clause 0 = {dec.get('first_clause_chars')} chars, "
        f"{fmt(dec.get('first_clause_audio_ms'))} ms of audio]"
    )
    print()
    print("   | clause | chars | bytes | wait for Tier A ms | synthesis ms | audio ms |"
          " playback start ms | playback end ms | slack to next ms |")
    print("   |---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for c in dec["clauses"]:
        slack = c["slack_to_next_ms"]
        tag = "  <- DRY GAP" if (slack is not None and slack > 0) else ""
        print(
            f"   | {c['index']} | {c['chars']} | {c['bytes']} | {fmt(c['wait_for_tier_a_ms'])} |"
            f" {fmt(c['synthesis_ms'])} | {fmt(c['audio_ms'])} |"
            f" {fmt(c['playback_start_ms'])} | {fmt(c['playback_end_ms'])} |"
            f" {fmt(slack)} |{tag}"
        )
    print()
    if dec["dry_gaps"]:
        print(f"   dry gaps (positive slack = audible silence): {dec['dry_gap_count']}")
        for g in dec["dry_gaps"]:
            print(
                f"     {fmt(g['gap_ms'])} ms of silence before clause {g['before_clause']}"
                f"   (that clause waited {fmt(g['wait_for_tier_a_ms_of_next'])} ms for Tier A"
                f" and took {fmt(g['synthesis_ms_of_next'])} ms to synthesise)"
            )
        print(
            f"   LARGEST DRY GAP: {fmt(dec['largest_dry_gap_ms'])} ms"
            f" before clause {dec['largest_dry_gap_before_clause']}"
            f"   (total dry {fmt(dec['dry_gap_total_ms'])} ms)"
        )
    else:
        print("   dry gaps: none -- the speaker never ran out of audio")
    worst = dec.get("send_lag_worst_chunk") or {}
    print(
        f"   brain-send lag over {dec['send_lag_chunks']} chunks:"
        f" max {fmt(dec['send_lag_ms_max'], 2)} ms (chunk {worst.get('index')}),"
        f" p50 {fmt(dec['send_lag_ms_p50'], 2)} ms,"
        f" p90 {fmt(dec['send_lag_ms_p90'], 2)} ms,"
        f" min {fmt(dec['send_lag_ms_min'], 2)} ms"
    )
    print(f"   max wait for Tier A across clauses: {fmt(dec['max_wait_for_tier_a_ms'])} ms")


# ----------------------------------------------------------------- one run


async def wait_for_terminal(turn: RobotTurn, timeout: float, tick: float = 5.0) -> bool:
    """`turn.wait_done` in `tick`-second slices so a long decode prints progress.

    It waits on the turn's OWN terminal event -- nothing here matches a process
    list or a log line, so it cannot match itself, and it stops at `timeout`.
    """
    started = time.monotonic()
    deadline = started + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        if await turn.wait_done(min(tick, remaining)):
            return True
        mark(
            f"    ... still decoding: {time.monotonic() - started:.0f} s elapsed,"
            f" run {turn.run_id or '(no ack yet)'}, {turn.deltas} deltas,"
            f" {turn.chars} chars, state {turn.state or 'RUNNING'}"
        )


async def wait_for_trace_row(
    store: pathlib.Path, run_id: str, timeout: float, tick: float = 5.0
) -> list[dict]:
    """Poll the store for this run's `tts_trace` row, bounded by `timeout`.

    The row is written when the reply's last chunk has been handed to the
    socket, so it lands after the run's terminal.  The poll is by run id
    against the ledger; it never spins forever and it never fires on an empty
    result.
    """
    deadline = time.monotonic() + timeout
    started = time.monotonic()
    last_tick = started
    while True:
        rows = fetch_trace_rows(store, run_id)
        if rows:
            return rows
        now = time.monotonic()
        if now >= deadline:
            return []
        if now - last_tick >= tick:
            last_tick = now
            mark(
                f"    ... waiting for the tts_trace row of {run_id}:"
                f" {now - started:.0f} s of {timeout:.0f} s (the reply is still being spoken)"
            )
        await asyncio.sleep(0.5)


async def one_attempt(args, attempt: int, store: pathlib.Path, headers: dict) -> dict:
    """One replay of the utterance: drive it, pull its row, check its window."""
    log_path = pathlib.Path(args.brain_log).expanduser()
    window_start_dt = utc_now()
    window_start = window_start_dt.timestamp()
    record: dict = {
        "schema": SCHEMA,
        "label": args.label,
        "attempt": attempt,
        "max_attempts": args.max_attempts,
        "runs_wanted": args.runs,
        "require_clean": args.require_clean,
        "session": args.session,
        "utterance": args.text,
        "utterance_chars": len(args.text),
        "robot_url": args.robot_url,
        "auth": "Bearer header" if headers else "none",
        "started_utc": stamp(window_start_dt),
        "t_start_utc": stamp(window_start_dt),
    }
    mark(f"attempt {attempt} [{args.label}]: submitting the utterance on session "
         f"{args.session}: {args.text!r}")
    turn = RobotTurn(args.robot_url, args.session, headers)
    t_start = time.monotonic()
    try:
        await turn.start(args.text)
        got_delta = await turn.wait_first_delta(args.first_delta_wait)
        record["first_delta_seen"] = got_delta
        mark(
            f"attempt {attempt}: acked as run {turn.run_id or '(none)'},"
            f" first delta {'seen' if got_delta else 'NOT seen'}"
            f" after {time.monotonic() - t_start:.1f} s"
        )
        terminal = await wait_for_terminal(turn, args.timeout)
        record["reached_terminal"] = terminal
        state = str(turn.state) if terminal else "DID NOT reach a terminal"
        mark(
            f"attempt {attempt}: run {turn.run_id} {state} after"
            f" {time.monotonic() - t_start:.1f} s; {turn.deltas} deltas, {turn.chars} chars"
        )
    finally:
        record["turn"] = turn.record()
        record["run_id"] = turn.run_id
        record["reply_text_chars"] = turn.chars
        await turn.close()

    run_id = turn.run_id
    if run_id:
        mark(f"attempt {attempt}: waiting for the tts_trace row of {run_id}"
             f" (bounded at {args.row_wait:.0f} s)")
        rows = await wait_for_trace_row(store, run_id, args.row_wait)
        print_rows(rows, f"attempt {attempt} tts_trace")
        if rows:
            trace = rows[-1]
            record["decomposition"] = decompose(trace)
            chunks = trace.get("chunks") or []
            if len(chunks) <= MAX_CHUNKS_IN_JSON:
                record["chunk_fields"] = trace.get("chunk_fields")
                record["chunks"] = chunks
            else:
                record["chunks_omitted"] = (
                    f"{len(chunks)} chunks; the raw array is left out to keep this file "
                    f"small. The derived numbers are in decomposition."
                )
        else:
            record["trace_missing"] = (
                f"no tts_trace row for {run_id} within {args.row_wait:.0f} s; the reply may "
                f"be longer than the bound (the row is written when the last chunk is sent) "
                f"-- re-run with a larger --row-wait, or query the ledger by this run id"
            )
            mark(f"attempt {attempt}: ! {record['trace_missing']}")
    else:
        record["trace_missing"] = "no run id was acked; nothing to look up"
        mark(f"attempt {attempt}: ! {record['trace_missing']}")

    window_end_dt = utc_now()
    window_end = window_end_dt.timestamp()
    # the SAME pair of strings that goes into windows.json / windows.tsv, so
    # the per-run file and the window index can never disagree
    record["ended_utc"] = stamp(window_end_dt)
    record["t_end_utc"] = stamp(window_end_dt)
    record["window"] = {
        "t_start_utc": stamp(window_start_dt),
        "t_end_utc": stamp(window_end_dt),
        "seconds": round(window_end - window_start, 3),
    }
    record["contamination"] = contamination(
        log_path, run_id, window_start, window_end, args.log_tail_bytes
    )
    record["clean"] = record["contamination"]["clean"]
    print_contamination(record["contamination"], f"attempt {attempt}")
    if record.get("decomposition"):
        print_decomposition(
            record["decomposition"],
            f"attempt {attempt} [{args.label}]  run {run_id}"
            f"  {'CLEAN' if record['clean'] else 'CONTAMINATED'}",
        )
    return record


# ------------------------------------------------------------- the outputs


def write_json(path: pathlib.Path, payload: dict) -> pathlib.Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2) + "\n"
    if len(text.encode("utf-8")) > MAX_JSON_BYTES:
        payload = dict(payload)
        payload.pop("chunks", None)
        payload["chunks_omitted"] = "raw chunk array dropped: the file exceeded 4 MB"
        text = json.dumps(payload, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
    return path


WINDOW_FIELDS = (
    "arm",
    "run_index",
    "attempt",
    "run_id",
    "clean",
    "discarded",
    "t_start_utc",
    "t_end_utc",
    "contaminants",
)


def window_rows(records: list[dict], label: str) -> list[dict]:
    """One row per ATTEMPT, discards included.

    gx10-2's samplers cannot tell a replay from one of the robot's ambient
    turns, so it slices its passive TTS / Tier B samples to these windows --
    which means it needs the discarded windows too, to EXCLUDE them.
    """
    rows: list[dict] = []
    for record in records:
        con = record.get("contamination") or {}
        window = record.get("window") or {}
        rows.append(
            {
                "arm": label,
                # 1-based over the CLEAN runs only; null for a discarded attempt
                "run_index": record.get("run"),
                "attempt": record.get("attempt"),
                "run_id": record.get("run_id"),
                "clean": bool(record.get("clean")),
                "discarded": bool(record.get("discarded")),
                "t_start_utc": window.get("t_start_utc") or record.get("t_start_utc"),
                "t_end_utc": window.get("t_end_utc") or record.get("t_end_utc"),
                "contaminants": [
                    {"run_id": row["run_id"], "t_utc": row["ts"]}
                    for row in (con.get("other_run_ids_in_window") or [])
                ],
            }
        )
    return rows


def write_windows(
    out_dir: pathlib.Path, args, records: list[dict]
) -> tuple[pathlib.Path, pathlib.Path]:
    """`windows.json` and `windows.tsv`, rewritten after EVERY attempt.

    Rewritten each time, not appended, so a crash still leaves a complete file
    for everything that finished.
    """
    rows = window_rows(records, args.label)
    out_dir.mkdir(parents=True, exist_ok=True)
    jpath = out_dir / f"{args.label}-windows.json"
    tpath = out_dir / f"{args.label}-windows.tsv"
    jpath.write_text(
        json.dumps(
            {
                "schema": SCHEMA,
                "arm": args.label,
                "utterance": args.text,
                "session": args.session,
                "generated_utc": stamp(utc_now()),
                "note": (
                    "one row per attempt, discards included. Slice a passive sampler to "
                    "[t_start_utc, t_end_utc] of the rows with discarded=false; EXCLUDE the "
                    "windows of the rows with discarded=true. Stamps are UTC to the "
                    "millisecond."
                ),
                "fields": list(WINDOW_FIELDS),
                "runs": rows,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    lines = ["\t".join(WINDOW_FIELDS)]
    for row in rows:
        lines.append(
            "\t".join(
                [
                    str(row["arm"]),
                    "" if row["run_index"] is None else str(row["run_index"]),
                    str(row["attempt"]),
                    str(row["run_id"] or ""),
                    "true" if row["clean"] else "false",
                    "true" if row["discarded"] else "false",
                    str(row["t_start_utc"] or ""),
                    str(row["t_end_utc"] or ""),
                    # one field, so the TSV stays one row per run:
                    # `runid@ts` pairs joined by commas, empty when clean
                    ",".join(f"{c['run_id']}@{c['t_utc']}" for c in row["contaminants"]),
                ]
            )
        )
    tpath.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return jpath, tpath


def band(values: list[float]) -> dict:
    return {
        "n": len(values),
        "p50": pct(values, 0.5),
        "min": None if not values else round(min(values), 3),
        "max": None if not values else round(max(values), 3),
    }


def summarise(records: list[dict], args, kept: list[dict]) -> dict:
    """The arm's summary.  The statistics are over the KEPT (clean) runs only."""
    discarded = [r for r in records if r.get("discarded")]
    decs = [r["decomposition"] for r in kept if r.get("decomposition")]
    firsts = [d["first_audio_ms"] for d in decs if d["first_audio_ms"] is not None]
    gaps = [d["largest_dry_gap_ms"] or 0.0 for d in decs]
    lags = [d["send_lag_ms_max"] for d in decs if d["send_lag_ms_max"] is not None]
    waits = [d["max_wait_for_tier_a_ms"] for d in decs if d["max_wait_for_tier_a_ms"] is not None]
    return {
        "schema": SCHEMA,
        "label": args.label,
        "utterance": args.text,
        "session": args.session,
        "generated_utc": iso(),
        "require_clean": args.require_clean,
        "runs_wanted": args.runs,
        "max_attempts": args.max_attempts,
        "attempts_made": len(records),
        "clean_runs": len(kept),
        "discarded_runs": len(discarded),
        "complete": len(kept) >= args.runs,
        "statistics_population": (
            f"p50/min/max below are computed over the {len(kept)} CLEAN run(s) ONLY; "
            f"the {len(discarded)} discarded run(s) are recorded in full but excluded"
        ),
        "discards": [
            {
                "attempt": r["attempt"],
                "run_id": r.get("run_id"),
                "why": r.get("discard_reason"),
                "contaminating_runs": r["contamination"]["other_run_ids_in_window"],
                "window": r["contamination"]["window"],
                "file": r.get("file"),
            }
            for r in discarded
        ],
        "windows_json": f"{args.label}-windows.json",
        "windows_tsv": f"{args.label}-windows.tsv",
        "first_audio_ms": band(firsts),
        "largest_dry_gap_ms": band(gaps),
        "max_send_lag_ms": band(lags),
        "max_wait_for_tier_a_ms": band(waits),
        "clean_run_rows": [
            {
                "run": r["run"],
                "attempt": r["attempt"],
                "run_id": r.get("run_id"),
                "started_utc": r.get("started_utc"),
                "ended_utc": r.get("ended_utc"),
                "clean": r["clean"],
                "reply_chars": r.get("reply_text_chars"),
                "clauses": r["decomposition"]["clause_count"],
                "clause_0_chars": r["decomposition"]["first_clause_chars"],
                "first_audio_ms": r["decomposition"]["first_audio_ms"],
                "dry_gaps": r["decomposition"]["dry_gap_count"],
                "largest_dry_gap_ms": r["decomposition"]["largest_dry_gap_ms"],
                "largest_dry_gap_before_clause":
                    r["decomposition"]["largest_dry_gap_before_clause"],
                "dry_gap_total_ms": r["decomposition"]["dry_gap_total_ms"],
                "max_wait_for_tier_a_ms": r["decomposition"]["max_wait_for_tier_a_ms"],
                "max_send_lag_ms": r["decomposition"]["send_lag_ms_max"],
                "file": r.get("file"),
            }
            for r in kept if r.get("decomposition")
        ],
    }


def summary_markdown(s: dict) -> str:
    lines = [
        f"# task 28 Part G replay -- `{s['label']}`",
        "",
        f"- utterance: `{s['utterance']}`",
        f"- session: `{s['session']}`  (the Pi is the speaker)",
        f"- **clean runs: {s['clean_runs']} of {s['runs_wanted']} wanted**",
        f"- **discarded runs: {s['discarded_runs']}**  (contaminated, or no trace row)",
        f"- attempts made: {s['attempts_made']} of at most {s['max_attempts']};"
        f" require-clean {'ON' if s['require_clean'] else 'OFF'}",
        f"- arm complete: **{'yes' if s['complete'] else 'NO'}**",
        f"- generated {s['generated_utc']}",
        f"- windows for gx10-2 to slice to: `{s['windows_json']}`, `{s['windows_tsv']}`"
        " (one row per attempt, discards included so they can be excluded)",
        "",
        "## discards -- what contaminated each",
        "",
    ]
    if not s["discards"]:
        lines.append("None: every attempt was clean.")
    else:
        for d in s["discards"]:
            ids = d["contaminating_runs"]
            lines.append(
                f"- attempt {d['attempt']} (`{d['run_id']}`), window"
                f" {d['window']['t_start_utc']} .. {d['window']['t_end_utc']}: {d['why']}"
            )
            for row in ids:
                lines.append(f"    - `{row['run_id']}` first token at {row['ts']}")
            if not ids:
                lines.append("    - (no contaminating run id; see `why` above)")
    lines += [
        "",
        "## the clean runs",
        "",
        "| run | attempt | run id | clause 0 chars | clauses | first audio ms | dry gaps |"
        " largest dry gap ms | before clause | total dry ms | max Tier A wait ms |"
        " max send lag ms |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in s["clean_run_rows"]:
        lines.append(
            f"| {r['run']} | {r['attempt']} | `{r['run_id']}` | {r['clause_0_chars']} |"
            f" {r['clauses']} | {fmt(r['first_audio_ms'])} | {r['dry_gaps']} |"
            f" {fmt(r['largest_dry_gap_ms'])} | {r['largest_dry_gap_before_clause']} |"
            f" {fmt(r['dry_gap_total_ms'])} | {fmt(r['max_wait_for_tier_a_ms'])} |"
            f" {fmt(r['max_send_lag_ms'], 2)} |"
        )
    lines += [
        "",
        "## across runs",
        "",
        s["statistics_population"] + ".",
        "",
        "| measure | n | p50 | min | max |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, key, nd in (
        ("first audio (clause 0 first byte) ms", "first_audio_ms", 1),
        ("largest dry gap ms", "largest_dry_gap_ms", 1),
        ("max Tier A wait ms", "max_wait_for_tier_a_ms", 1),
        ("max brain-send lag ms", "max_send_lag_ms", 2),
    ):
        b = s[key]
        lines.append(
            f"| {name} | {b['n']} | {fmt(b['p50'], nd)} | {fmt(b['min'], nd)} |"
            f" {fmt(b['max'], nd)} |"
        )
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------- the self-check


def dry_run(args, store: pathlib.Path) -> int:
    """Decompose the EXISTING turn-2 row and check the four known numbers.

    Nothing is submitted, nothing is connected, nothing is written.
    """
    print(f"# bench/28/gx10-1/partG-replay/replay_turn2.py --dry-run   {iso()}")
    print(f"# store {store} (mode=ro)   no turn is driven, no file is written")
    print(f"# the utterance this driver would replay: {args.text!r}")
    print(f"# the session it would use: {args.session}   url {args.robot_url}")
    env_file = pathlib.Path(args.env_file).expanduser()
    token = read_token(env_file, ROBOT_TOKEN_KEYS)
    print(f"# auth: /robot {'Bearer header (token found)' if token else 'NO TOKEN FOUND'}"
          " -- no token value is ever printed or written")
    log_path = pathlib.Path(args.brain_log).expanduser()
    lines, error = first_token_lines(log_path, args.log_tail_bytes)
    print(f"# contamination source: {log_path} (read-only tail)")
    if error:
        print(f"#   ! could not be read: {error}")
    else:
        print(f"#   the last {min(len(lines), 10)} first-token lines in the tail, newest last:")
        for row in lines[-10:]:
            print(f"     {row['ts']}  {row['run_id']}")
        print("#   an attempt whose window contains any run id but its own is DISCARDED")
    print()
    print(f"# the known row, task 26/28 Part E turn 2, run {KNOWN_RUN_ID}:")
    rows = fetch_trace_rows(store, KNOWN_RUN_ID)
    print_rows(rows, "turn 2")
    if not rows:
        print(f"! no tts_trace row for {KNOWN_RUN_ID} in {store}; the self-check cannot run")
        return 1
    dec = decompose(rows[-1])
    print_decomposition(dec, f"turn 2 of Part E  run {KNOWN_RUN_ID}  (the known decomposition)")

    clause2 = next((c for c in dec["clauses"] if c["index"] == 2), None)
    got = {
        "wait": None if clause2 is None else clause2["wait_for_tier_a_ms"],
        "synth": None if clause2 is None else clause2["synthesis_ms"],
        "gap": None if dec["largest_dry_gap_ms"] is None else round(dec["largest_dry_gap_ms"]),
        "lag": dec["send_lag_ms_max"],
    }
    print()
    print("== self-check against the numbers task 28 Part F established")
    failures = 0
    for name, (key, want, tol) in KNOWN.items():
        value = got[key]
        ok = value is not None and abs(float(value) - want) <= tol
        failures += 0 if ok else 1
        print(f"   {'ok  ' if ok else 'FAIL'}  {name:34s} got {fmt(value, 3):>10}  "
              f"want {want} (+/- {tol})")
    print()
    print(f"# {len(KNOWN) - failures} of {len(KNOWN)} checks passed")
    if not failures:
        print("# the parser and the audio budget reproduce turn 2; the driver is ready to "
              "replay the utterance on the live brain.")
    return 1 if failures else 0


# ------------------------------------------------------------------- main


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="task 28 Part G: replay one fixed utterance until N CLEAN runs "
                    "are collected, and decompose each reply",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--runs", type=int, default=3,
                        help="how many CLEAN runs to collect (default 3)")
    parser.add_argument("--gap", type=float, default=15.0,
                        help="seconds between runs (default 15)")
    parser.add_argument("--out", default=str(HERE),
                        help="output directory (default: alongside this script)")
    parser.add_argument("--label", default="baseline",
                        help="tagged into every output file and its name, e.g. baseline | min20")
    parser.add_argument("--dry-run", action="store_true",
                        help="drive nothing; decompose the existing turn-2 row and self-check")
    parser.add_argument("--text", default=UTTERANCE,
                        help="the utterance to replay (default: Part E turn 2's, verbatim)")
    parser.add_argument("--session", default=DEFAULT_SESSION,
                        help="the /robot session (default reachy, as Part E used)")
    parser.add_argument("--robot-url", default=DEFAULT_ROBOT_URL)
    parser.add_argument("--env-file", default=DEFAULT_ENV_FILE)
    parser.add_argument("--store", default=DEFAULT_STORE)
    parser.add_argument("--brain-log", default=DEFAULT_BRAIN_LOG,
                        help="the brain log the contamination check reads (read-only tail)")
    parser.add_argument("--log-tail-bytes", type=int, default=DEFAULT_LOG_TAIL_BYTES)
    clean = parser.add_mutually_exclusive_group()
    clean.add_argument("--require-clean", dest="require_clean", action="store_true", default=True,
                       help="DEFAULT: discard a contaminated run and keep going until --runs "
                            "clean runs are collected")
    clean.add_argument("--no-require-clean", dest="require_clean", action="store_false",
                       help="observe and report only: keep every run, discard none")
    parser.add_argument("--max-attempts", type=int, default=8,
                        help="hard stop so a busy robot cannot spin this forever (default 8)")
    parser.add_argument("--timeout", type=float, default=300.0,
                        help="seconds to wait for a run's terminal state")
    parser.add_argument("--first-delta-wait", type=float, default=120.0)
    parser.add_argument("--row-wait", type=float, default=30.0,
                        help="bounded seconds to wait for the tts_trace row after the "
                             "terminal (default 30; raise it for a long reply)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    store = pathlib.Path(args.store).expanduser()
    if args.dry_run:
        return dry_run(args, store)

    out_dir = pathlib.Path(args.out).expanduser()
    env_file = pathlib.Path(args.env_file).expanduser()
    token = read_token(env_file, ROBOT_TOKEN_KEYS)
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    max_attempts = args.max_attempts if args.require_clean else args.runs

    print(f"# bench/28/gx10-1/partG-replay/replay_turn2.py   label {args.label}   {iso()}")
    print(f"  utterance:  {args.text!r}  ({len(args.text)} chars)")
    print(f"  session:    {args.session}   url {args.robot_url}")
    print(f"  wanted:     {args.runs} CLEAN run(s), {args.gap:g} s apart,"
          f" at most {max_attempts} attempt(s)")
    print(f"  clean rule: {'ON -- a contaminated run is discarded and re-run'
                           if args.require_clean else 'OFF -- every run is kept and reported'}")
    print(f"  store:      {store} (mode=ro)")
    print(f"  brain log:  {args.brain_log} (read-only tail, never written)")
    print(f"  out:        {out_dir}")
    print(f"  auth:       /robot {'Bearer header (token found)' if token else 'NO TOKEN FOUND'}"
          "   (no token value is printed or written)")
    if not token:
        print("  ! no /robot token in the env file or the environment; the socket would be "
              "closed with 4401. Nothing was submitted.")
        return 2

    records: list[dict] = []
    kept: list[dict] = []
    attempt = 0
    while attempt < max_attempts:
        attempt += 1
        mark(f"=== attempt {attempt} of at most {max_attempts};"
             f" {len(kept)} of {args.runs} clean run(s) collected so far")
        record = asyncio.run(one_attempt(args, attempt, store, headers))
        records.append(record)
        usable = bool(record.get("decomposition"))
        if args.require_clean and not (record["clean"] and usable):
            record["discarded"] = True
            record["discard_reason"] = (
                record.get("trace_missing")
                if not usable
                else "contaminated: another run produced a first token inside the window"
            )
        else:
            record["discarded"] = False
            record["discard_reason"] = None
            kept.append(record)
            record["run"] = len(kept)
        suffix = "discarded" if record["discarded"] else f"run{record.get('run', 0):02d}"
        path = out_dir / f"{args.label}-attempt{attempt:02d}-{suffix}.json"
        record["file"] = str(path)
        write_json(path, record)
        verdict = (
            f"DISCARDED ({record['discard_reason']})"
            if record["discarded"]
            else f"kept as clean run {record['run']} of {args.runs}"
        )
        if record["contamination"]["other_run_ids_in_window"]:
            ids = ", ".join(
                f"{row['run_id']}@{row['ts']}"
                for row in record["contamination"]["other_run_ids_in_window"]
            )
            verdict += f"; other run ids inside the window: {ids}"
        jpath, tpath = write_windows(out_dir, args, records)
        mark(f"attempt {attempt}: {verdict}; wrote {path}")
        mark(f"attempt {attempt}: window index updated -> {jpath} and {tpath}")
        if len(kept) >= args.runs:
            break
        if attempt < max_attempts:
            mark(f"sleeping {args.gap:g} s before attempt {attempt + 1}")
            time.sleep(args.gap)

    summary = summarise(records, args, kept)
    spath = write_json(out_dir / f"{args.label}-summary.json", summary)
    mpath = out_dir / f"{args.label}-summary.md"
    mpath.write_text(summary_markdown(summary), encoding="utf-8")
    print()
    print(summary_markdown(summary))
    mark(f"wrote {spath}")
    mark(f"wrote {mpath}")
    if not summary["complete"]:
        mark(
            f"! STOPPED at the cap: {summary['clean_runs']} clean run(s) of {args.runs} wanted,"
            f" {summary['discarded_runs']} discarded, {summary['attempts_made']} attempt(s)."
            " The arm is NOT padded with contaminated runs. Decide and re-run."
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
