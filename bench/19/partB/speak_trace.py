#!/usr/bin/env python3
"""bench/19/partB/speak_trace.py -- one three-point trace of one fixed reply.

Task 19 Part B, and the measurement task 15 D.3.3 said was missing: "a
per-chunk arrival trace under a fixed synthetic reply". The reply is
`bench/19/partB/fixed-text.txt`, the same text every run, and it is spoken by
**the brain's own speak path**, never by a direct call to the TTS engine.

THE THREE POINTS, and where each one comes from:

  1. the engine's first byte, as the brain's TTS adapter sees it
        `brain/src/brain/gateway_voice/tts.py`, `Qwen3TtsEngine.stream` ->
        `note_engine_first_byte`, written to the ledger row as
        `clauses[i].t_engine_first_byte_ms`
  2. every chunk the adapter yields, and the moment the brain hands that
     chunk's 20 ms frames to the socket
        `brain/src/brain/gateway_voice/session.py`, `VoiceSession._speak` ->
        `chunk_received` / `chunk_sent`, written as the row's `chunks` list,
        `[index, bytes, t_chunk_received_ms, t_sent_to_pi_ms]`
  3. the Pi's arrival and playback deficit
        its own `ws-speak summary ... ws_arrival[chunks= slow= max_gap=
        behind=]` line, read read-only over SSH and masked at capture by
        `bench/10/pi_summary.py`

Points 1 and 2 are one ledger row, `source='gateway'`, `event='tts_trace'`,
written only when the brain was started with **`BRAIN_TTS_TRACE=1`**; with the
knob off the brain writes the `turn_marks` row it always wrote and this script
says so and stops. The knob is read at session construction, so setting it
means an edit to `~/.config/hexapod/brain.env` and one `restart brain`.

TWO WAYS TO GET THE REPLY SPOKEN, and the honest difference between them:

  --via tts   (default) THE FIXED TEXT. This script opens a voice socket of
              its own -- the way `bench/10/mic_feed.py` opens one, token read
              in process from the env file and sent as a Bearer header, never
              printed, never in the URL -- and sends the text as v1 `tts`
              requests (contract 4.2), cut into clauses by the gateway's own
              `ClauseCutter` so the engine sees the same sequence of requests
              a real reply gives it. Everything from the engine to
              `send_bytes` is the deployed path byte for byte. What is NOT the
              deployed path is the socket at the far end: it is this process,
              on `gx10-1`, not the Pi over the head link. So points 1 and 2
              are exact and the Pi column is empty.

  --via run   THE PI SPEAKS. There is no frame in either contract that makes
              the robot speak a given string: the Pi opens its per-reply TTS
              socket only when a run's reply starts (voice contract 10.2), so
              the only way its speaker is on the far end of the trace is a
              real turn. This mode submits one `chat.send` on `/robot` and
              lets the Pi's driven socket speak the answer; the `tts_trace`
              row is then the Pi's socket's row, joined to its `ws-speak
              summary` by `run_id`. The text is the model's, so it is NOT
              fixed, and the run's json says `fixed_text: false`.

  Neither mode is a substitute for the other and both are recorded the same
  way, so the four cells can be read with the fixed text (production and the
  brain's send) and the head-link share can be read from the run-borne trace.

THE FOUR CELLS are the brief's: `local-idle`, `local-busy`, `remote-idle`,
`remote-busy`. `--busy` (implied by a `-busy` cell) first puts Tier A to work:
one `/robot` text turn on the session `busy-probe` asking for a long answer,
started and left decoding while the trace runs, then aborted. `busy-probe` is
not the robot's session, so the Pi neither hears it nor speaks it.

THE RUN ANNOUNCES ITSELF (task 36 Part E.4). Perception's gist yields to
speech by reading the store, and `--via tts` writes nothing to the store, so
the instrument was invisible to the very behaviour it was built to measure.
Each `--via tts` run now writes one `PENDING` row before its first request and
one terminal row at close, on the driver's OWN session, with a `run_id` nothing
else could produce. The block comment above `ANNOUNCE_KEY` says how it writes,
why not through the socket or `Store.open`, what happens when the write fails,
and the four things that stop a dead driver wedging the yield.

THE PROVENANCE KEY (task 36 Part E.2). Every run records the state it was
taken in -- this file's own measurement version, the commits the brain and
perception PROCESSES were started on, Tier A's model and revision as Tier A
reports them, and whether perception's gist was on -- under `provenance` in
`run.json`. `cells.py` groups by that key and refuses to print one row across
two states. It exists because `runs/remote-idle/` holds fifteen runs from two
evenings either side of the gist, and one median over both said nothing. Every
field is observed at run time, `?` is a value that never matches anything, and
the block comment above `PROVENANCE_KEY` says how each field is obtained and
what it cannot say.

THE QUIET GATE, BEFORE AND THROUGH THE RUN (task 36 Part E). Tier A and the
TTS are shared with the robot's live conversation, so a turn on any other
session inside a run's window is contention and the run's numbers are not the
cell's. The gate is asked twice with the same code: once before anything is
connected (`--quiet-gate`, on by default -- the run is refused, nothing is
written), and once over the whole window after the run (`contamination` in
`run.json`, `summary.contaminated`). `cells.py` drops the marked runs by rule
and prints what it dropped. Runs taken before the check existed are marked by
`--judge`. The full rule, and why it is an interval intersection rather than
the `ts BETWEEN` the hand query used, is in the block comment above
`CONTAMINATION_KEY`.

WHAT THIS SCRIPT DOES NOT DO: it starts nothing, stops nothing, restarts
nothing, and writes nothing anywhere but its own output directory. Its only
contact with the Pi is one read-only `journalctl` over SSH, masked before it
touches the disk. It never touches `gx10-2`; the remote cells are the brain's
own configuration, switched by `deploy/speech-arm.sh` before this runs.

    # the whole cell, three runs
    uv run python bench/19/partB/speak_trace.py --cell local-idle --runs 3

    # one run, with Tier A decoding a long reply throughout
    uv run python bench/19/partB/speak_trace.py --cell remote-busy --runs 1

    # the Pi as the speaker, so the arrival deficit has a row to join to
    uv run python bench/19/partB/speak_trace.py --cell local-idle --via run

    # everything it would do, and nothing done
    uv run python bench/19/partB/speak_trace.py --cell local-idle --dry-run
"""

from __future__ import annotations

import argparse
import asyncio
import atexit
import contextlib
import csv
import hashlib
import json
import os
import pathlib
import platform
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import uuid
from datetime import UTC, datetime

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
BENCH10 = REPO / "bench" / "10"
if str(BENCH10) not in sys.path:
    sys.path.insert(0, str(BENCH10))

SCHEMA = "bench19-speak-trace/1"
CELLS = ("local-idle", "local-busy", "remote-idle", "remote-busy")

DEFAULT_TEXT = str(HERE / "fixed-text.txt")
DEFAULT_ENV_FILE = "~/.config/hexapod/brain.env"
DEFAULT_STORE = "~/.local/share/hexapod/hexapod.db"
DEFAULT_VOICE_URL = "ws://127.0.0.1:18800/v1/realtime"
DEFAULT_ROBOT_URL = "ws://127.0.0.1:18792/robot"
DEFAULT_HEALTH_URL = "http://127.0.0.1:18792/health"
DEFAULT_SSH = "pollen@10.0.0.43"
DEFAULT_OUT = str(HERE / "runs")

#: The driver's own voice session. Deliberately NOT `reachy`: a socket on the
#: robot's session would attach to the robot's runs and could speak over a real
#: turn. Nothing else in the system uses this id, which is also how the run's
#: ledger rows are found (`session_id` in the row).
DEFAULT_SESSION = "bench19-speak"
#: The busy probe's session, from the brief.
DEFAULT_BUSY_SESSION = "busy-probe"
BUSY_PROMPT = (
    "Please give me a long, detailed answer, at least four hundred words, in plain "
    "prose with no lists: describe how a six-legged walking robot keeps its balance "
    "on uneven ground, what its legs and sensors have to do at each step, and how "
    "that differs from a wheeled robot on the same terrain."
)
#: `--via run`'s prompt. Long enough that the reply is worth tracing.
RUN_PROMPT = (
    "In about eighty words of plain prose, describe what a quiet room looks like "
    "early in the morning."
)

#: Task 17 Part C.2, measured ON `gx10-2` with no LAN hop and no brain in the
#: path: `POST /v1/audio/speech` to first PCM byte. The remote arm's own first
#: byte minus this is the hop's share (task 19 Part B.3).
GX10_2_STANDALONE_FIRST_CHUNK_MS = 556.2
#: Task 17 C.2 again: 78 characters produced 6.000 s of audio at 24 kHz, i.e.
#: 13.0 characters per second. That is what sizes the fixed text.
CHARS_PER_AUDIO_SECOND = 13.0

TTS_TRACE_EVENT = "tts_trace"
TURN_MARKS_EVENT = "turn_marks"


# ---------------------------------------------------------------- utilities


def iso(epoch: float | None = None) -> str:
    return (
        datetime.fromtimestamp(time.time() if epoch is None else epoch, UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def pct(values: list[float], q: float) -> float | None:
    """The percentile `bench/10` uses: nearest-rank on the sorted list."""
    clean = sorted(v for v in values if v is not None)
    if not clean:
        return None
    index = min(len(clean) - 1, max(0, int(round(q * (len(clean) - 1)))))
    return round(clean[index], 3)


def load_env_file(path: pathlib.Path) -> dict[str, str]:
    """`KEY=value`, `#` comments, no interpolation -- systemd's shape.

    Restated here rather than imported so this script is stdlib, exactly as
    `bench/10/mic_feed.py` restates it.
    """
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return values
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


#: The voice socket's token, in `VoiceConfig.from_env`'s order.
VOICE_TOKEN_KEYS = ("BRAIN_VOICE_TOKEN", "BRAIN_TOKEN")
#: `/robot`'s. The body protocol's own key, and only it: a box that set a
#: separate `BRAIN_VOICE_TOKEN` would have the voice socket accepted and the
#: `/robot` socket closed with 4401 if this borrowed the voice one.
ROBOT_TOKEN_KEYS = ("BRAIN_TOKEN",)


def read_token(
    env_file: pathlib.Path, keys: tuple[str, ...] = VOICE_TOKEN_KEYS
) -> str | None:
    """The first of `keys` with a value, from the env file or the environment.

    The value is held in this process only: it goes into an
    `Authorization: Bearer` header and is never printed, never put in a URL
    (the query carrier is what uvicorn writes to the log) and never written to
    any output file.
    """
    env = load_env_file(env_file)
    for key in keys:
        value = env.get(key) or os.environ.get(key)
        if value:
            return value
    return None


#: The only keys this script ever reads out of the env file besides the token.
#: They carry no secret -- they are the three lines `bench/17/speech-box.env`
#: publishes -- and they are what says which arm a run was taken on.
ARM_KEYS = (
    "BRAIN_VOICE_TTS_URL",
    "BRAIN_VOICE_STT_URL",
    "BRAIN_TIER_B_URL",
    "BRAIN_TIER_A_URL",
    "BRAIN_TTS_TRACE",
)


def read_arm(env_file: pathlib.Path) -> dict[str, str]:
    env = load_env_file(env_file)
    out = {key: (os.environ.get(key) or env.get(key) or "") for key in ARM_KEYS}
    host = urllib.parse.urlsplit(out["BRAIN_VOICE_TTS_URL"] or "").hostname or ""
    out["tts_host"] = host
    out["arm"] = "local" if host in ("", "127.0.0.1", "localhost", "::1") else "remote"
    return out


def store_uri(path: pathlib.Path) -> str:
    return f"file:{path}?mode=ro"


def store_max_id(path: pathlib.Path) -> int:
    conn = sqlite3.connect(store_uri(path), uri=True)
    try:
        row = conn.execute("select coalesce(max(id), 0) from ledger").fetchone()
    finally:
        conn.close()
    return int(row[0] if row else 0)


GATEWAY_SQL = """
select id, ts, json
  from ledger
 where source = 'gateway'
   and json_extract(json,'$.event') in ('tts_trace','turn_marks')
   and id > ?
 order by id asc
"""


def new_gateway_rows(path: pathlib.Path, after_id: int) -> list[dict]:
    """Every gateway row newer than `after_id`. Read-only, as task 10 reads it."""
    conn = sqlite3.connect(store_uri(path), uri=True)
    try:
        rows = conn.execute(GATEWAY_SQL, (after_id,)).fetchall()
    finally:
        conn.close()
    out: list[dict] = []
    for row_id, ts, payload in rows:
        try:
            body = json.loads(payload) if isinstance(payload, str) else payload
        except (TypeError, ValueError):
            continue
        if isinstance(body, dict):
            body["_id"] = int(row_id)
            body["_ts"] = ts
            out.append(body)
    return out


# --------------------------------------------- the live-turn contamination check
#
# THE FAULT THIS FIXES (task 36 Part E, from results 33 A.3.6). The quiet gate
# was checked before a run and never again. On 2026-09-13 run 8 of
# `remote-idle` came out at RTF 0.8611 against its neighbours' 1.236-1.245, and
# the cause was not the gist overlap under study but a live `reachy` turn that
# arrived 17 s into the run: Ryan spoke to the robot while the bench was
# running. Nothing of the bench reached him -- `bench19-speak` is not his
# session -- but Tier A and the TTS are shared, so the number was contaminated,
# and it looked exactly like the effect being measured. It was excluded by
# hand, and only because the correlation it broke was strong enough to send
# someone looking; a weaker effect would have been reported as a result.
#
# WHAT COUNTS AS "A LIVE TURN'S ROWS", precisely:
#
#   * A turn is a `run_id` in the `runs` table, NOT a row. One turn writes
#     PENDING, then STREAMING, then one of FINAL/ABORTED/ERROR/SILENT; run 8's
#     contaminating turn is three rows, not three turns.
#   * Its interval is [start, end]:
#       start -- the earliest of its rows' `ts`, and, when a terminal row
#                carries `total_ms`, also `terminal_ts - total_ms`, which is
#                the admission instant. The two agree over all 2499 turns that
#                have both, to within -18..+31 ms:
#                `with p as (select run_id, min(ts) pts from runs where
#                state='PENDING' group by run_id), f as (select run_id, ts fts,
#                total_ms from runs where state in
#                ('FINAL','ABORTED','ERROR','SILENT')) select count(*),
#                min((julianday(f.fts)-julianday(p.pts))*86400000-f.total_ms),
#                max((julianday(f.fts)-julianday(p.pts))*86400000-f.total_ms)
#                from f join p using(run_id) where f.total_ms is not null`
#                -> 2499, -18.0, 31.0.
#       end   -- the latest of its rows' `ts`, or *now* when no terminal row
#                has landed, because a turn with no terminal is a turn that is
#                still decoding. (The store currently holds none:
#                `select count(distinct run_id) from runs where run_id not in
#                (select run_id from runs where state in
#                ('FINAL','ABORTED','ERROR','SILENT'))` -> 0.)
#   * A run is contaminated when any such interval INTERSECTS the run's own
#     window as closed intervals: `start <= until and end >= since`. Touching
#     at an endpoint counts; the check errs towards flagging, because a turn
#     that ends on the instant the run begins is still draining Tier A and the
#     TTS into it.
#
# WHY INTERSECTION AND NOT `ts BETWEEN started_ts AND finished_ts`. The hand
# query in results 33 A.3.6 counted ROWS inside the window. That catches a turn
# that begins inside the run, and a turn that ends inside it, but it is blind
# to the worst case: a turn admitted before the run and still decoding after it
# has no row inside the window at all and reads as clean, while Tier A was busy
# for every second of the measurement. Turns that long are not hypothetical on
# this box -- `select run_id, session_id, state, ts, total_ms from runs order by
# total_ms desc limit 1` -> `rdd727ec05094  reachy  ABORTED
# 2026-09-06T10:16:45.728Z  753606`, i.e. 753.6 s, which spans a 22 s bench
# window thirty times over.
#
# WHOSE TURNS COUNT: every session's, except the turns this run started itself.
# The contention is Tier A and the TTS, and every turn shares them whatever
# session it is on, so a whitelist of `reachy` would pass silently for a turn
# on the console's session, on another bench's, or on a harness that does not
# exist yet. The rule is "any turn that is not ours", and "ours" is exactly:
#
#   - the driver's own voice session (`--session`, default `bench19-speak`).
#     The `--via tts` path speaks over a play-only socket and writes no turn
#     rows at all today, but it has written them before -- `select
#     count(distinct run_id) from runs where session_id='bench19-speak'` -> 101,
#     all between 2026-09-11T17:21:45.909Z and 2026-09-12T05:01:48.072Z -- so
#     the exemption is named rather than assumed.
#   - the busy probe's turn, when THIS run started one. In a `-busy` cell the
#     probe is the effect under study, not contamination. It is excused by its
#     `run_id` when the probe reported one, and by `--busy-session` otherwise.
#     In an `-idle` cell nothing excuses it, so a stray `busy-probe` turn there
#     IS contamination -- which is the right answer.
#   - the traced turn itself under `--via run`, by `run_id` only, never by
#     session: a SECOND `reachy` turn arriving inside a run-borne trace is
#     still contamination.
#
# WHY THE STORE. It is the only place that reports a turn's INTERVAL: `/health`
# is a snapshot with no per-session turn window in it, so it could only answer
# "busy now", which is the question that was already being asked and is the
# question that missed run 8. The read is one query on `runs`, read-only, once
# per run after the run has ended, and it is durable -- which is what let the
# nine runs of 2026-09-13 be re-judged today without re-running anything. The
# evidence is copied into `run.json`, so `cells.py` never touches the store.

#: The block's key in `run.json`, and the flag's key inside it and in the
#: summary. One constant each, imported by `cells.py`, because CLAUDE.md's rule
#: is that a reader and a writer share the key as one constant, never as two
#: strings (task 34's `pcm_sec` against `pcm_seconds`).
CONTAMINATION_KEY = "contamination"
CONTAMINATED_FLAG = "contaminated"
#: ... and the same for the start gate's block.
QUIET_AT_START_KEY = "quiet_at_start"

#: The states that close a turn. A `run_id` with none of these has not finished.
TERMINAL_STATES = ("FINAL", "ABORTED", "ERROR", "SILENT")

#: How far before a window to look for rows. It matters ONLY for a turn that is
#: still in flight when the check runs: a turn that has finished and overlaps
#: the window necessarily has its terminal row at `ts >= since`, so it is found
#: with no lookback at all. 900 s is above the longest turn this store has ever
#: held (753.6 s, the query is in the comment above) with room to spare.
DEFAULT_CONTAMINATION_LOOKBACK_S = 900.0

LIVE_TURN_SQL = "select run_id, session_id, state, ts, total_ms from runs where ts >= ? order by ts asc"

RULE = (
    "a run is contaminated when the interval of any turn it did not itself start "
    "intersects its window, as closed intervals; a turn is one run_id in `runs`, "
    "its interval is [min(ts), max(ts)] with the start also taken from "
    "terminal_ts - total_ms, and an unterminated turn runs to now"
)


def parse_ts(text) -> float | None:
    """`2026-09-13T21:40:24.827Z` -> epoch seconds. None if it is not one."""
    if not isinstance(text, str) or not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def live_turns(
    store: pathlib.Path,
    since: float,
    until: float,
    *,
    ours_sessions=(),
    ours_run_ids=(),
    lookback_s: float = DEFAULT_CONTAMINATION_LOOKBACK_S,
    now: float | None = None,
) -> list[dict]:
    """Every turn not ours whose interval intersects `[since, until]`.

    Read-only, one query, `runs` grouped by `run_id` in process. The rule and
    the reasons are in the block comment above this one.
    """
    ours_sessions = set(ours_sessions)
    ours_run_ids = {r for r in ours_run_ids if r}
    conn = sqlite3.connect(store_uri(store), uri=True)
    try:
        rows = conn.execute(LIVE_TURN_SQL, (iso(since - lookback_s),)).fetchall()
    finally:
        conn.close()

    by_turn: dict[str, dict] = {}
    for run_id, session_id, state, ts, total_ms in rows:
        at = parse_ts(ts)
        if at is None:
            continue
        turn = by_turn.setdefault(
            run_id,
            {"run_id": run_id, "session_id": session_id, "states": [], "rows": 0,
             "_first": at, "_last": at, "total_ms": None, "terminal": None},
        )
        turn["rows"] += 1
        turn["states"].append(state)
        turn["_first"] = min(turn["_first"], at)
        turn["_last"] = max(turn["_last"], at)
        if state in TERMINAL_STATES:
            turn["terminal"] = state
            if isinstance(total_ms, int | float):
                turn["total_ms"] = float(total_ms)

    now = time.time() if now is None else now
    out: list[dict] = []
    for turn in by_turn.values():
        start = turn["_first"]
        if turn["total_ms"] is not None:
            start = min(start, turn["_last"] - turn["total_ms"] / 1000.0)
        still_open = turn["terminal"] is None
        end = max(turn["_last"], now) if still_open else turn["_last"]
        # closed-interval intersection; touching at an endpoint counts
        if not (start <= until and end >= since):
            continue
        if turn["session_id"] in ours_sessions or turn["run_id"] in ours_run_ids:
            continue
        out.append(
            {
                "run_id": turn["run_id"],
                "session_id": turn["session_id"],
                "states": turn["states"],
                "rows": turn["rows"],
                "start_ts": iso(start),
                "end_ts": iso(end),
                "still_open": still_open,
                "total_ms": turn["total_ms"],
                "overlap_s": round(min(end, until) - max(start, since), 3),
            }
        )
    return sorted(out, key=lambda t: t["start_ts"])


def contamination(
    store: pathlib.Path,
    *,
    since: float,
    until: float,
    ours_sessions=(),
    ours_run_ids=(),
    lookback_s: float = DEFAULT_CONTAMINATION_LOOKBACK_S,
    judged: str = "at run",
    now: float | None = None,
) -> dict:
    """The block that lands in `run.json` under `CONTAMINATION_KEY`.

    `contaminated` is a THREE-valued flag: True, False, or None when the store
    could not be read -- a check that cannot do its work says so rather than
    reporting a clean zero (CLAUDE.md, task 35's replays).
    """
    ours_sessions = sorted(set(ours_sessions))
    ours_run_ids = sorted({r for r in ours_run_ids if r})
    window = {"since": iso(since), "until": iso(until)}
    query = (
        f"select run_id, session_id, state, ts, total_ms from runs where ts >= "
        f"'{iso(since - lookback_s)}'  -- grouped by run_id; interval [min(ts), max(ts)], "
        f"start also terminal_ts-total_ms/1000, unterminated runs to now; kept when it "
        f"intersects ['{window['since']}','{window['until']}']; "
        f"sessions {ours_sessions} and run_ids {ours_run_ids} are this run's own and excused"
    )
    block = {
        CONTAMINATED_FLAG: None,
        "rule": RULE,
        "window": window,
        "lookback_s": lookback_s,
        "excused_sessions": ours_sessions,
        "excused_run_ids": ours_run_ids,
        "store": str(store),
        "judged": judged,
        "judged_ts": iso(),
        "query": query,
    }
    try:
        turns = live_turns(
            store, since, until,
            ours_sessions=ours_sessions, ours_run_ids=ours_run_ids,
            lookback_s=lookback_s, now=now,
        )
    except sqlite3.Error as exc:
        block["error"] = f"{type(exc).__name__}: {exc}"
        block["why"] = f"NOT JUDGED: the `runs` table could not be read ({block['error']})"
        return block
    block[CONTAMINATED_FLAG] = bool(turns)
    block["turns"] = turns
    block["n_turns"] = len(turns)
    block["n_rows"] = sum(turn["rows"] for turn in turns)
    if turns:
        who = "; ".join(
            f"{t['run_id']} on '{t['session_id']}' {t['start_ts']}..{t['end_ts']}"
            f" ({'/'.join(t['states'])}, {t['overlap_s']:g} s inside"
            f"{', still open' if t['still_open'] else ''})"
            for t in turns
        )
        block["why"] = (
            f"{block['n_rows']} row(s) from {len(turns)} live turn(s) not this run's "
            f"overlapped the window: {who}"
        )
    else:
        block["why"] = "no turn outside this run's own overlapped the window"
    return block


def quiet_at_start(
    store: pathlib.Path, at: float, *, ours_sessions=(), lookback_s: float = DEFAULT_CONTAMINATION_LOOKBACK_S
) -> dict:
    """The same rule over a zero-length window: is any turn live at `at`?

    This is the gate the instrument did NOT have. The one that ran the nine
    runs of results 33 A.3.6 lived in the wrapper around it
    (`bench/28/gx10-1/partE2/run_cells.py`-style, 60 s of silence on `reachy`
    before an attempt), so it did not travel with the script and it asked only
    about the instant before the run. This asks the same question with the same
    code the through-the-run check uses, so the two cannot drift apart.
    """
    return contamination(
        store, since=at, until=at, ours_sessions=ours_sessions,
        lookback_s=lookback_s, judged="at start",
    )


def judge_record(record: dict, store: pathlib.Path, *, lookback_s: float, judged: str) -> dict:
    """Re-judge one already-written `run.json` from its own recorded window.

    This is how runs taken before this check existed are marked. It is stamped
    `judged: "backfill"` and with the moment it was judged, so nobody can read a
    later judgement as something the run recorded about itself.
    """
    window = record.get("window") or {}
    since = parse_ts(window.get("since")) or parse_ts(record.get("started_ts"))
    until = parse_ts(window.get("until")) or parse_ts(record.get("finished_ts"))
    if since is None or until is None:
        return {CONTAMINATED_FLAG: None, "judged": judged, "judged_ts": iso(),
                "why": "NOT JUDGED: the run records no window"}
    ours_sessions = {(record.get("driver") or {}).get("session")}
    ours_sessions.add((record.get("turn") or {}).get("session"))  # row-keys-lint: ignore
    ours_sessions.add((record.get("busy") or {}).get("session"))
    ours_run_ids = {(record.get("turn") or {}).get("run_id"),  # row-keys-lint: ignore
                    (record.get("busy") or {}).get("run_id")}
    return contamination(
        store, since=since, until=until,
        ours_sessions={s for s in ours_sessions if s},
        ours_run_ids={r for r in ours_run_ids if r},
        lookback_s=lookback_s, judged=judged,
    )


# ----------------------------------------- announcing the run to the yield
#
# WHY (task 36 Part E.4). Task 36 Part B made the gist yield to speech: no
# Tier B call starts while a run is speaking or queued, read from the store by
# `perception.gist.SpeechProbe.busy()` -- the newest `runs` row per `run_id`
# inside 900 s being PENDING or STREAMING, or an assistant `turns` row with
# `speech_outcome` NULL inside 120 s.
#
# `--via tts` -- the default, and the path of all nine runs of 2026-09-13 --
# opens its own voice socket and drives the TTS directly. It writes NO `runs`
# row and NO `turns` row, so to that probe the bench is silence:
#
#   select json_extract(json,'$.session_id'), json_extract(json,'$.run_id'),
#          count(*) from ledger where source='gateway'
#      and json_extract(json,'$.event')='tts_trace' and ts >= '2026-09-13T21:39:00Z'
#    group by 1,2
#   -> bench19-speak | null | 9      and      reachy | r4e0bc08f7c53 | 1
#
# The robot's one turn is visible to the yield; the instrument's nine are not.
# A re-measurement would show the gist calling Tier B straight through nine
# bench replies and would prove nothing. So the instrument announces itself:
# one `PENDING` row when the first `tts` request goes out, one terminal row at
# close, on the driver's OWN session.
#
# HOW IT WRITES, and why not the other two ways:
#
#   * NOT the store socket. Its ACL kind is `PERCEPTION`
#     (`brain/store/server.py:88`), whose `append_tables` is
#     `{"ledger", "embeddings"}` (`brain/store/acl.py:206-222`). It may not
#     append to `runs`, and this is not perception.
#   * NOT `brain.store.Store.open`. It MIGRATES: `_migrate.migrate(conn, ...)`
#     then `_load_views()`, which DROPs and CREATEs the views
#     (`brain/store/store.py:138-166`). Running DDL against a live database
#     from a second process, while the brain holds it open, is not a risk a
#     bench script gets to take.
#   * SO: a plain `sqlite3.connect` in autocommit, `busy_timeout = 5000`, and
#     one single-row `INSERT INTO runs` per state -- which is exactly what
#     `Store.append` emits (`brain/store/store.py`, `append`), without the
#     migration and view machinery.
#
#     Why that is safe: the store is WAL (`PRAGMA journal_mode = WAL`, set at
#     `store.py:153` and persistent in the file), and WAL is designed for
#     multiple processes -- readers never block, writers serialise on one lock,
#     and `busy_timeout` makes the loser wait rather than fail. Each write here
#     is ONE statement in autocommit, so the lock is held for microseconds and
#     no transaction is ever open across an await. The connection sets no
#     PRAGMA that could change the file for anyone else: `journal_mode` is
#     already WAL and is deliberately not re-set.
#
#     The one thing it must not do is write a row the reader cannot use, so
#     the columns are checked against `PRAGMA table_info(runs)` before the
#     first write and a missing one is a loud failure, not a silent skip.
#
# WHEN THE WRITE FAILS the run is still taken -- the speech numbers are still
# the speech numbers -- but it is marked `announced: false` in `run.json` with
# the error, `summary.announced` is false, and `cells.py` prints it on the
# run's row. A run the yield could not see is not evidence about the yield, and
# it says so instead of passing for one. `--require-announce` refuses the run
# instead, for a measurement whose whole point is the yield.
#
# WHAT THE ROWS MUST NOT DO:
#
#   * Not make the run look contaminated to Part E's rule. That rule excuses
#     turns on `--session`, which is where these rows go -- but "it is excused"
#     is checked (`test_the_announcement_does_not_contaminate_its_own_run`),
#     not assumed.
#   * Not pass for a real turn. Three independent markers say otherwise: the
#     `run_id` carries `BENCH_RUN_ID_PREFIX`, the `writer` is
#     `bench19.speak_trace` and not `brain.turn`, and the `session_id` is the
#     driver's own, which the Pi never speaks. Nothing is written to `turns`,
#     which is what the robot's history actually reads.
#   * Not leave a dangling PENDING. `runs` is append-only and a run's state is
#     its NEWEST row, so a driver killed between the two rows leaves the yield
#     reading busy. Three things close it, in order of how soon they fire:
#     the `finally` and the `atexit` hook here (every exit but SIGKILL); the
#     sweep at the start of the next run, which closes any of THIS
#     instrument's dangling rows on its OWN session older than
#     `--announce-stale-s` with an `ERROR` row, exactly as the brain's own
#     `reconcile_boot` does for its runs (`brain/turn/engine.py:480-512`, and
#     that reconcile is a fourth backstop: it closes these rows too, on the
#     brain's next start); and finally the probe's own 900 s lookback
#     (`perception.ingest_head.RUN_LOOKBACK_S`), which is the hard bound on how
#     long a crash can wedge the yield even if the instrument is never run
#     again.
#
# ONLY `--via tts`. Under `--via run` the turn is a real turn on the robot's
# own path and the brain announces it already; a second announcement would be
# a duplicate run in the store for one reply.

#: The two states, imported from the module that READS them rather than typed
#: again here (CLAUDE.md: a reader and a writer share the constant). The
#: fallback keeps the instrument runnable on a box with no perception, and
#: `test_the_states_written_are_the_states_the_probe_reads` asserts the two
#: agree, so the fallback cannot drift in silence.
try:
    from perception.ingest_head import (  # noqa: PLC0415
        RUN_LIVE as PROBE_RUN_LIVE,
        RUN_QUEUED as PROBE_RUN_QUEUED,
        RUN_TERMINAL as PROBE_RUN_TERMINAL,
    )
    RUN_STATE_SOURCE = "perception.ingest_head"
except Exception as _exc:  # noqa: BLE001 -- perception may be absent or mid-edit
    PROBE_RUN_QUEUED = "PENDING"
    PROBE_RUN_LIVE = frozenset({"PENDING", "STREAMING"})
    PROBE_RUN_TERMINAL = frozenset({"FINAL", "ERROR", "SILENT", "ABORTED"})
    RUN_STATE_SOURCE = f"this file's fallback ({type(_exc).__name__}: {_exc})"

#: The state a finished announcement closes with, and the one a sweep uses.
ANNOUNCE_OPEN_STATE = PROBE_RUN_QUEUED
ANNOUNCE_CLOSE_STATE = "FINAL"
ANNOUNCE_SWEEP_STATE = "ERROR"

ANNOUNCE_KEY = "announcement"
ANNOUNCED_FLAG = "announced"
#: Unmistakable, and unmistakably not a turn: the brain's ids are `r` + 12 hex.
BENCH_RUN_ID_PREFIX = "bench19-speak-trace-"
BENCH_WRITER = "bench19.speak_trace"
#: A dangling row older than this is a crashed run, not a live one. A run is
#: ~22 s of speech plus at most `--row-wait` (30 s) of waiting for the ledger,
#: so 120 s is comfortably past any legitimate one and well inside the probe's
#: 900 s lookback.
DEFAULT_ANNOUNCE_STALE_S = 120.0

ANNOUNCE_COLUMNS = ("run_id", "session_id", "state", "ttft_ms", "total_ms", "error")


def bench_run_id() -> str:
    return BENCH_RUN_ID_PREFIX + uuid.uuid4().hex[:12]


def announce_conn(store: pathlib.Path) -> sqlite3.Connection:
    """A read-write connection that changes nothing about the file.

    `journal_mode` is NOT set: it is already WAL and persistent, and re-setting
    it from a second process is the one PRAGMA here that could affect the
    brain. `busy_timeout` and autocommit are per-connection.
    """
    conn = sqlite3.connect(str(store), isolation_level=None, timeout=10.0)
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def check_runs_columns(conn: sqlite3.Connection) -> None:
    """Fail loudly if the row this writes is not the row the probe reads."""
    have = {row[1] for row in conn.execute("PRAGMA table_info(runs)").fetchall()}
    missing = [name for name in ANNOUNCE_COLUMNS if name not in have]
    if missing:
        raise RuntimeError(
            f"the `runs` table has no column(s) {missing}; it has {sorted(have)}. "
            "Refusing to write a row the yield cannot read."
        )


def sweep_stale_announcements(
    store: pathlib.Path, session: str, *, older_than_s: float, now: float | None = None
) -> list[dict]:
    """Close this instrument's own dangling rows, and only its own.

    Scoped three ways -- the run id prefix, the writer and the session -- so it
    can never close a turn that belongs to the robot.
    """
    now = time.time() if now is None else now
    cutoff = iso(now - older_than_s)
    closed: list[dict] = []
    conn = announce_conn(store)
    try:
        check_runs_columns(conn)
        rows = conn.execute(
            "select run_id, max(id) from runs "
            " where run_id like ? and writer = ? and session_id = ? group by run_id",
            (BENCH_RUN_ID_PREFIX + "%", BENCH_WRITER, session),
        ).fetchall()
        for run_id, last_id in rows:
            state, ts = conn.execute(
                "select state, ts from runs where id = ?", (last_id,)
            ).fetchone()
            if state in PROBE_RUN_TERMINAL or ts > cutoff:
                continue
            cur = conn.execute(
                "insert into runs (ts, writer, run_id, session_id, state, error) "
                "values (?,?,?,?,?,?)",
                (iso(), BENCH_WRITER, run_id, session, ANNOUNCE_SWEEP_STATE,
                 "bench19-speak-trace: no terminal row; closed by a later run of the "
                 "instrument so the gist's yield does not read it as busy"),
            )
            closed.append({"run_id": run_id, "was": state, "since": ts,
                           "closed_as": ANNOUNCE_SWEEP_STATE, "id": cur.lastrowid})
    finally:
        conn.close()
    return closed


class RunAnnouncement:
    """Two `runs` rows so the gist's yield can see this bench run.

    Nothing else in this file writes to the store; everything else opens it
    `mode=ro`.
    """

    def __init__(self, store: pathlib.Path, session: str, *, enabled: bool = True) -> None:
        self.store = store
        self.session = session
        self.enabled = enabled
        self.run_id = bench_run_id()
        self.rows: list[dict] = []
        self.error: str | None = None
        self.opened = False
        self.closed = False
        self._atexit_registered = False

    # ------------------------------------------------------------- the rows

    def _append(self, state: str, **cols) -> dict:
        conn = announce_conn(self.store)
        try:
            check_runs_columns(conn)
            names = ["ts", "writer", "run_id", "session_id", "state", *cols]
            values = [iso(), BENCH_WRITER, self.run_id, self.session, state, *cols.values()]
            cur = conn.execute(
                f"insert into runs ({', '.join(names)}) "
                f"values ({', '.join('?' * len(names))})",
                values,
            )
            row = {"state": state, "id": cur.lastrowid, "ts": values[0], **cols}
        finally:
            conn.close()
        self.rows.append(row)
        return row

    def open(self) -> dict:
        """The `PENDING` row, written before the first `tts` request goes out."""
        if not self.enabled:
            return self.record()
        try:
            self._append(ANNOUNCE_OPEN_STATE)
            self.opened = True
            if not self._atexit_registered:
                atexit.register(self._at_exit)
                self._atexit_registered = True
        except (sqlite3.Error, RuntimeError, OSError) as exc:
            self.error = f"{type(exc).__name__}: {exc}"
        return self.record()

    def close(self, *, ttft_ms: float | None = None, total_ms: float | None = None,
              state: str = ANNOUNCE_CLOSE_STATE, error: str | None = None) -> dict:
        """The terminal row. Idempotent, and safe to call from a `finally`."""
        if not self.enabled or not self.opened or self.closed:
            return self.record()
        try:
            self._append(
                state,
                ttft_ms=None if ttft_ms is None else int(round(ttft_ms)),
                total_ms=None if total_ms is None else int(round(total_ms)),
                error=error,
            )
            self.closed = True
        except (sqlite3.Error, RuntimeError, OSError) as exc:
            self.error = f"{type(exc).__name__}: {exc}"
        return self.record()

    def _at_exit(self) -> None:
        """Every exit but SIGKILL. The sweep and the probe's lookback cover that."""
        with contextlib.suppress(Exception):
            self.close(state=ANNOUNCE_SWEEP_STATE,
                       error="bench19-speak-trace: the driver exited before its terminal row")

    # ------------------------------------------------------------ the record

    def record(self) -> dict:
        announced = None if not self.enabled else (self.opened and self.error is None)
        return {
            ANNOUNCED_FLAG: announced,
            "enabled": self.enabled,
            "run_id": self.run_id,
            "session_id": self.session,
            "writer": BENCH_WRITER,
            "store": str(self.store),
            "states": {"open": ANNOUNCE_OPEN_STATE, "close": ANNOUNCE_CLOSE_STATE,
                       "swept": ANNOUNCE_SWEEP_STATE, "source": RUN_STATE_SOURCE},
            "rows": self.rows,
            "closed": self.closed,
            "error": self.error,
            "why": self._why(announced),
        }

    def _why(self, announced) -> str:
        if announced is None:
            return ("--no-announce: this run wrote no `runs` row, so "
                    "perception's gist could not see it and did not yield to it. "
                    "Its numbers are not evidence about the yield.")
        if not announced:
            return (f"the run could NOT announce itself ({self.error}); the gist's "
                    "yield could not see it. The speech numbers stand; the yield "
                    "numbers do not.")
        if not self.closed:
            return (f"announced as {ANNOUNCE_OPEN_STATE} but never closed -- the next "
                    "run's sweep, or the probe's 900 s lookback, will close it")
        return (f"{len(self.rows)} `runs` row(s) on {self.session!r} as {self.run_id}: "
                f"{'/'.join(row['state'] for row in self.rows)}, so the gist's yield "
                "saw this run the way it sees the robot's")


# ------------------------------------------------------- the provenance key
#
# THE HAZARD THIS FIXES (task 36 Part E.2). `runs/remote-idle/` holds FIFTEEN
# runs: six from 2026-09-07, taken before the gist existed, and nine from
# 2026-09-13, taken with it running. A default `cells.py` printed ONE row whose
# median was a mix of the two -- which is the fault of Part E again, one level
# up: a number that averages two states and does not say so. So every run
# carries the state it was taken in, and `cells.py` refuses to put two states
# in one row.
#
# WHAT THE KEY CARRIES, and how each field is obtained HONESTLY. Every field is
# observed at run time; `?` is a real value that never equals anything, so an
# unknown provenance can never group with a known one.
#
#   instrument  `SCHEMA` and `MEASUREMENT_VERSION` -- this file's own version,
#               bumped whenever the MEASUREMENT changes, so a run taken before
#               Part E's contamination check is distinguishable from one taken
#               after. See `MEASUREMENT_VERSIONS`. For a run that carries no
#               provenance block at all the version is INFERRED (`infer_
#               measurement_version`), never assumed to be the current one.
#
#   brain       the commit the brain PROCESS was started on -- not
#               `git rev-parse HEAD` at trace time. A restart is a publish, so
#               the tree that is live is the tree at the process's start, and
#               three commits landed on this box between the brain's
#               2026-09-13T21:35:12Z start and the writing of this comment.
#               The start instant comes from the unit
#               (`systemctl --user show brain.service -p
#               ExecMainStartTimestamp` -> `Sun 2026-09-13 21:35:12 UTC`,
#               ExecMainPID 90913) and the commit from THIS CLONE'S REFLOG at
#               that instant (`git rev-parse 'HEAD@{2026-09-13 21:35:12
#               +0000}'` -> 42b5924). The reflog reaches the clone,
#               2026-09-04T05:37:59Z, so both evenings resolve.
#
#               WHAT IT CANNOT SAY: whether the working tree was CLEAN at that
#               instant. The unit runs `uv run brain` from the tree, so a dirty
#               tree publishes files no commit describes, and nothing on this
#               box records that after the fact. The field is therefore the
#               best available LABEL for the process, and `tree_verified` is
#               false always, stated rather than implied. The process identity
#               (`pid`, `started_ts`) is recorded beside it as the fact that IS
#               certain: two runs served by one process ran the same code.
#
#   perception  the same, for `perception.service`. Absent before task 31, so
#               the 2026-09-07 runs resolve to `?` -- the journal has no start
#               for the unit at or before them, and "the unit did not exist"
#               and "the journal does not reach" are not distinguishable from
#               here, so it is recorded as unknown rather than as absence.
#
#   engine      Tier A is on THIS box and answers for itself:
#               `GET {BRAIN_TIER_A_URL}/v1/models` ->
#               `id: qwen3.8-flash-next`, `root:
#               /hf/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4/snapshots/
#               7b719225242aacd3dbd3f9407468c2ee9a9d2594-fp8hybrid`, i.e. the
#               model AND its revision, from the engine rather than from a
#               manifest. It is worth reading rather than assuming:
#               `deploy/models.lock` still pins tier-a as
#               `unsloth--Qwen3.8-27B-NVFP4@57926bac`, which is NOT what is
#               serving.
#
#               The TTS is on `gx10-2` and this script never touches `gx10-2`,
#               so its model and revision are NOT OBSERVABLE from here and are
#               recorded as unknown with that reason. `/health` carries no
#               engine block at all (its live keys are `ambient console
#               decode_pacing gates history ... voice` -- no `engines`, `tts`,
#               `tier_a` or `tier_b`), and the model string the brain's adapter
#               sends is the OpenAI-compatible placeholder `"tts-1"`
#               (`brain/src/brain/gateway_voice/tts.py:1248`), which identifies
#               nothing. What IS observed and does distinguish the arms is the
#               TTS URL, so that is what the field carries for the TTS half.
#
#   gist        A PERCEPTION-SIDE setting read by a BRAIN-SIDE measurement, so
#               the instrument reads the running perception process's OWN
#               environment (`/proc/<ExecMainPID>/environ`) -- not the env
#               file, which can have changed since the process started. The
#               switch is `PERCEPTION_GIST`
#               (`perception/src/perception/tick.py:711`) and it is ON WHEN
#               UNSET: `_env_on(name, default=True)`
#               (`perception/src/perception/tick.py:724`, applied at :865).
#               That default is why reading the env file and finding nothing
#               would have given exactly the wrong answer -- `PERCEPTION_GIST`
#               appears in neither `~/.config/hexapod/perception.env` nor the
#               running process's environment, and the gist is ON.
#               The RAW observed value is recorded beside the derived state, so
#               if perception's default ever flips a reader can re-derive
#               rather than trust this file's copy of someone else's rule.

#: The block's key in `run.json`.
PROVENANCE_KEY = "provenance"
#: What an unobserved field reads as. It is a value, not a blank: `?` never
#: equals a commit, so a run of unknown provenance can never group with a
#: known one. Two `?`s group together only as "equally unknown", and
#: `cells.py` marks any group containing one as unresolved.
UNKNOWN = "?"

#: This file's measurement version. BUMP IT when the measurement changes --
#: not when a comment, a message or the output format changes.
MEASUREMENT_VERSION = 4
MEASUREMENT_VERSIONS = {
    1: "the three-point trace as task 19 Part B shipped it, 2026-09-07: no "
       "contamination check, no provenance key",
    2: "task 36 Part E: the quiet gate at the start of a run and the "
       "through-the-run contamination check",
    3: "task 36 Part E.2: the provenance key, recorded per run",
    4: "task 36 Part E.4: the run announces itself in `runs` on the driver's own "
       "session, so perception's gist yields to it as it yields to the robot. This "
       "is the version that changes what the measurement DOES to the system it "
       "measures, not only what it records about it -- which is why it is its own "
       "number and not a footnote on 3.",
}

BRAIN_UNIT = "brain.service"
PERCEPTION_UNIT = "perception.service"

#: `perception/src/perception/tick.py:711`. Read from the RUNNING process, and
#: ON when unset -- `_env_on(name, default=True)` at :724, applied at :865.
GIST_ENV = "PERCEPTION_GIST"
GIST_DEFAULT_ON = True
GIST_TRUE = ("1", "true", "yes", "on")
GIST_SOURCE = "perception/src/perception/tick.py:711,724,865"

#: The fields of the key, in the order they are compared and printed.
PROVENANCE_FIELDS = ("instrument", "brain", "perception", "engine", "gist")


def run_text(cmd: list[str], timeout: float = 10.0) -> str | None:
    """One read-only command's stdout, or None. Nothing here writes anything."""
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout if proc.returncode == 0 else None


def unit_process(unit: str) -> dict:
    """`{active, pid, started_ts}` for a user unit. Read-only: `systemctl show`
    only prints properties; nothing here starts, stops or restarts anything."""
    out = {"unit": unit, "active": None, "pid": None, "started_ts": None}
    text = run_text([
        "systemctl", "--user", "show", unit,
        "-p", "ActiveState", "-p", "ExecMainPID", "-p", "ExecMainStartTimestamp",
    ])
    if text is None:
        out["why"] = "systemctl --user show did not answer"
        return out
    for line in text.splitlines():
        key, _, value = line.partition("=")
        value = value.strip()
        if key == "ActiveState":
            out["active"] = value
        elif key == "ExecMainPID" and value.isdigit() and value != "0":
            out["pid"] = int(value)
        elif key == "ExecMainStartTimestamp" and value:
            stamp = parse_unit_stamp(value)
            out["started_ts"] = iso(stamp) if stamp is not None else None
            out["started_raw"] = value
    return out


def parse_unit_stamp(value: str) -> float | None:
    """`Sun 2026-09-13 21:35:12 UTC` -> epoch. systemd's own format."""
    parts = value.split()
    if len(parts) < 4:
        return None
    try:
        naive = datetime.strptime(" ".join(parts[1:3]), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return naive.replace(tzinfo=UTC).timestamp()


def unit_started_before(unit: str, at: float) -> dict:
    """The unit's last start at or before `at`, from journald. This is how a
    run taken days ago gets the process that served it: the journal on this box
    reaches 2026-09-06T04:53:18Z for `brain.service`."""
    out: dict = {"unit": unit, "started_ts": None}
    text = run_text([
        "journalctl", "--user", "-u", unit, "-o", "short-iso", "--no-pager",
        "--until", iso(at).replace("T", " ").replace("Z", ""),
    ], timeout=30.0)
    if text is None:
        out["why"] = "journalctl did not answer"
        return out
    starts = [line for line in text.splitlines() if f"Started {unit.split('.')[0]}" in line]
    if not starts:
        out["why"] = (f"no `Started {unit}` line at or before {iso(at)} in the journal; "
                      "the unit may not have existed, or the journal may not reach -- "
                      "those are not distinguishable from here")
        return out
    stamp = parse_ts(starts[-1].split()[0].replace("+00:00", "Z"))
    out["started_ts"] = iso(stamp) if stamp is not None else None
    out["journal_line"] = starts[-1].split(" gx10")[0]
    return out


def commit_at(at_ts: str | None) -> dict:
    """The commit this clone's HEAD pointed at, at `at_ts`. The reflog, not
    `git log --before`: the reflog says where HEAD WAS, which is the tree the
    unit was launched from."""
    out: dict = {"commit": None, "source": None}
    if not at_ts:
        out["why"] = "no start instant to resolve a commit at"
        return out
    stamp = parse_ts(at_ts)
    if stamp is None:
        out["why"] = f"unparseable start instant {at_ts!r}"
        return out
    spec = datetime.fromtimestamp(stamp, UTC).strftime("HEAD@{%Y-%m-%d %H:%M:%S +0000}")
    text = run_text(["git", "-C", str(REPO), "rev-parse", spec])
    if not text or not text.strip():
        out["why"] = f"the reflog does not resolve {spec}"
        return out
    out["commit"] = text.strip()
    out["source"] = f"git -C {REPO} rev-parse '{spec}'"
    # A restart publishes the TREE, not the commit. Nothing on this box records
    # whether the tree was clean at that instant, so this is never claimed.
    out["tree_verified"] = False
    return out


def unit_provenance(unit: str, *, at: float | None = None) -> dict:
    """The process that served a run, and the commit it was started on.

    `at=None` asks about the process running NOW (a live run). `at` asks the
    journal which process was running then (a run being judged after the fact).
    """
    proc = unit_process(unit) if at is None else unit_started_before(unit, at)
    block = dict(proc)
    block.update(commit_at(proc.get("started_ts")))
    return block


def tier_a_engine(url: str) -> dict:
    """Tier A's model and revision, from Tier A. It is on this box, on
    loopback, and it answers for itself -- `deploy/models.lock` does not."""
    out: dict = {"url": url or None, "model": None, "revision": None, "source": None}
    if not url:
        out["why"] = "BRAIN_TIER_A_URL is unset"
        return out
    body = get_json(url.rstrip("/") + "/v1/models", timeout=5.0)
    entries = (body or {}).get("data") if isinstance(body, dict) else None
    if not entries:
        out["why"] = f"{url}/v1/models did not answer with a model list"
        return out
    first = entries[0] if isinstance(entries[0], dict) else {}
    out["model"] = first.get("id")
    root = first.get("root") or ""
    out["root"] = root or None
    # HF cache layout: .../snapshots/<revision>[-suffix]/...  The revision is
    # the snapshot directory's name, carried whole (the `-fp8hybrid` suffix is
    # part of what is serving and is not trimmed off).
    parts = [p for p in str(root).split("/") if p]
    if "snapshots" in parts:
        index = parts.index("snapshots")
        if index + 1 < len(parts):
            out["revision"] = parts[index + 1]
    out["source"] = f"GET {url.rstrip('/')}/v1/models"
    return out


def tts_engine(arm: dict) -> dict:
    """What can honestly be said about the TTS engine from `gx10-1`.

    Not much, and the field says so rather than borrowing the manifest's pin:
    the engine is on `gx10-2`, this script never touches `gx10-2`, `/health`
    carries no engine block, and the adapter's `model` is the placeholder
    `"tts-1"` (`brain/src/brain/gateway_voice/tts.py:1248`).
    """
    url = arm.get("BRAIN_VOICE_TTS_URL") or ""
    return {
        "url": url or None,
        "host": arm.get("tts_host") or None,
        "request_model": "tts-1",
        "request_model_source": "brain/src/brain/gateway_voice/tts.py:1248 (the adapter's default)",
        "model": None,
        "revision": None,
        "why": ("the TTS engine runs on gx10-2 and this script never touches gx10-2; "
                "/health carries no engine block and the adapter's model string is an "
                "OpenAI-compatible placeholder, so the engine's model and revision are "
                "not observable from gx10-1"),
    }


def gist_state(pid: int | None, *, authoritative_for: str = "") -> dict:
    """`PERCEPTION_GIST`, from the running perception process's own environment.

    Not the env file: the file can have been edited since the process started,
    and it is the process that ran the tick. ON WHEN UNSET -- the raw value is
    recorded beside the derived state so the derivation stays auditable.
    """
    out: dict = {"state": UNKNOWN, "raw": None, "env": GIST_ENV,
                 "default_on": GIST_DEFAULT_ON, "source": GIST_SOURCE}
    if not pid:
        out["why"] = "no running perception process to read an environment from"
        return out
    try:
        raw_env = pathlib.Path(f"/proc/{pid}/environ").read_bytes()
    except OSError as exc:
        out["why"] = f"/proc/{pid}/environ: {exc}"
        return out
    found: str | None = None
    for item in raw_env.split(b"\0"):
        name, _, value = item.decode("utf-8", "replace").partition("=")
        if name == GIST_ENV:
            found = value
    out["raw"] = found
    out["pid"] = pid
    if found is None or not found.strip():
        out["state"] = "on" if GIST_DEFAULT_ON else "off"
        out["why"] = f"{GIST_ENV} is unset in the process environment, and unset is the default"
    else:
        out["state"] = "on" if found.strip().lower() in GIST_TRUE else "off"
        out["why"] = f"{GIST_ENV}={found.strip()!r} in the process environment"
    if authoritative_for:
        out["authoritative_for"] = authoritative_for
    return out


def infer_measurement_version(record: dict) -> tuple[int, str]:
    """The version of the instrument that TOOK an already-written run.

    Never the current one by default: a run written by version 1 has no
    provenance block and no contamination block, and saying otherwise would be
    this file claiming credit for a measurement it did not take.
    """
    block = record.get(PROVENANCE_KEY)
    if isinstance(block, dict):
        recorded = (block.get("instrument") or {}).get("measurement_version")
        if isinstance(recorded, int):
            return recorded, "recorded by the run itself"
    contam = record.get(CONTAMINATION_KEY)
    if isinstance(contam, dict) and contam.get("judged") == "at run":
        return 2, "no provenance block, but the run judged its own contamination"
    return 1, "no provenance block and no contamination judged at run time"


def provenance(
    *,
    arm: dict,
    judged: str = "at run",
    at: float | None = None,
    record: dict | None = None,
) -> dict:
    """The block that lands in `run.json` under `PROVENANCE_KEY`.

    `at is None` is a live run: every field is observed now. `at` is a run
    being judged after the fact, and then only the fields that are RECOVERABLE
    after the fact are filled -- the unit starts from journald and the commits
    from the reflog. The engine is not one of them: today's Tier A is not
    evidence about a run taken six days ago, so it stays `?` rather than being
    filled with a number that looks like a measurement.
    """
    version, version_why = (
        (MEASUREMENT_VERSION, "this run was taken by this version")
        if record is None
        else infer_measurement_version(record)
    )
    block: dict = {
        "judged": judged,
        "judged_ts": iso(),
        "instrument": {
            "schema": SCHEMA,
            "measurement_version": version,
            "what_it_means": MEASUREMENT_VERSIONS.get(version, "unknown version"),
            "why": version_why,
        },
        "brain": unit_provenance(BRAIN_UNIT, at=at),
        "perception": unit_provenance(PERCEPTION_UNIT, at=at),
    }
    if at is None:
        block["engine"] = {  # row-keys-lint: ignore
            "tier_a": tier_a_engine(arm.get("BRAIN_TIER_A_URL") or ""),
            "tts": tts_engine(arm),
        }
        block["gist"] = gist_state(block["perception"].get("pid"))  # row-keys-lint: ignore
    else:
        block["engine"] = {  # row-keys-lint: ignore
            "tier_a": {"model": None, "revision": None,
                       "why": "not observable after the fact: the engine answers for "
                              "what it is serving NOW, which is not evidence about a "
                              "run taken earlier"},
            "tts": tts_engine(arm),
        }
        # The one exception, and only when it is genuinely authoritative: if
        # the perception process running NOW was already running when the run
        # was taken, its environment IS the environment that run saw.
        live = unit_process(PERCEPTION_UNIT)
        started = parse_ts(live.get("started_ts"))
        if live.get("pid") and started is not None and started <= at:
            block["gist"] = gist_state(
                live["pid"],
                authoritative_for=(
                    f"the perception process that was running at {iso(at)} is still "
                    f"running (pid {live['pid']}, started {live['started_ts']}), so its "
                    "environment is the one this run saw"
                ),
            )
        else:
            block["gist"] = {
                "state": UNKNOWN, "env": GIST_ENV, "source": GIST_SOURCE,
                "why": "the perception process that served this run is gone; its "
                       "environment is not recoverable",
            }
    block["key"] = list(provenance_key(block))
    block["label"] = provenance_label(block)
    return block


def provenance_key(block: dict | None) -> tuple[str, ...]:
    """The tuple two runs must match on to share a row.

    Every element is a string, and `UNKNOWN` is one of the strings: it never
    equals a commit, a model or `on`, so an unknown field can never group with
    a known one. Two runs both unknown in the same field group together as
    EQUALLY UNKNOWN, which `cells.py` marks as unresolved rather than passing
    off as a matched state.
    """
    # A record with NO provenance block and a record with an EMPTY one are the
    # same amount of unknown, so they go through the same code and come out
    # with the same key.
    block = block if isinstance(block, dict) else {}
    instrument = block.get("instrument") or {}
    version = instrument.get("measurement_version")
    brain = (block.get("brain") or {}).get("commit")
    perception = (block.get("perception") or {}).get("commit")  # row-keys-lint: ignore
    engine = block.get("engine") or {}  # row-keys-lint: ignore
    tier_a = engine.get("tier_a") or {}
    tts = engine.get("tts") or {}
    tier_a_part = (
        f"{tier_a['model']}@{str(tier_a.get('revision') or UNKNOWN)[:12]}"
        if tier_a.get("model") else UNKNOWN
    )
    tts_part = tts.get("url") or UNKNOWN
    engine_part = (
        UNKNOWN
        if tier_a_part == UNKNOWN and tts_part == UNKNOWN
        else f"tierA {tier_a_part} / tts {tts_part}"
    )
    gist = (block.get("gist") or {}).get("state") or UNKNOWN
    return (
        f"v{version}" if isinstance(version, int) else UNKNOWN,
        brain[:7] if brain else UNKNOWN,
        perception[:7] if perception else UNKNOWN,
        engine_part,
        gist,
    )


def provenance_label(block: dict | None) -> str:
    """The key as one line, for a table cell and for a person."""
    key = provenance_key(block)
    return " · ".join(f"{name} {value}" for name, value in zip(PROVENANCE_FIELDS, key, strict=True))


def provenance_resolved(block: dict | None) -> bool:
    """True when no field of the key is `?`."""
    return all(UNKNOWN not in part for part in provenance_key(block))


def health_keys() -> tuple[str, ...]:
    """`/health` carries the whole brain; only these say which arm answered.

    TASK 36 PART J, AND THIS TUPLE IS WHY THE PART EXISTS. From task 19 until
    2026-09-13 it read

        ("status", "version", "engines", "voice", "tts", "stt",
         "tier_a", "tier_b", "mind")

    and **five of those nine have never existed on this brain** (results 36
    E.3): `/health` carries no engine block and never has. `trim_health` kept
    `key for key in HEALTH_KEYS if key in health`, so the five simply vanished
    and every `run.json` since task 19 is missing the one thing the tuple was
    written to record. That is the `pcm_sec`/`pcm_seconds` shape for the fifth
    time, and CLAUDE.md's rule against it -- "a reader and a writer share the
    key as one constant, never as two strings" -- is now enforced:
    `brain.row_keys.HEALTH_READS` is the constant, `Brain.health()` is the
    writer, and `tests/rules/test_row_keys.py` asserts every key in it is one
    the writer writes.

    `voice.stt_url` is the only key on `/health` that names the speech arm at
    all, which is what the five phantoms were reaching for.
    """
    try:
        from brain.row_keys import HEALTH_READS  # noqa: PLC0415
    except ImportError:  # a checkout without the workspace installed
        sys.path.insert(0, str(REPO / "brain" / "src"))
        from brain.row_keys import HEALTH_READS  # noqa: PLC0415
    return tuple(sorted(HEALTH_READS))


def trim_health(health) -> dict | None:
    """`/health` down to the keys that say which arm this run was taken on.

    A key the brain does not answer is now REPORTED, not dropped: quiet
    degradation is what kept the five phantom keys invisible for three weeks.
    """
    if not isinstance(health, dict):
        return health
    keys = health_keys()
    kept = {key: health[key] for key in keys if key in health}
    absent = [key for key in keys if key not in health]
    if absent:
        kept["_absent"] = absent
    text = json.dumps(kept)
    if len(text) > 20000:
        return {"note": f"/health kept keys are {len(text)} bytes; only status kept",
                "status": health.get("status")}
    return kept or {"note": "none of the expected /health keys were present"}


def get_json(url: str, timeout: float = 5.0) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310
            return json.loads(response.read().decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001 - a health probe never fails a run
        return {"error": f"{type(exc).__name__}: {exc}"}


# ------------------------------------------------------------- the clauses


def cut_clauses(text: str, arm_env: dict[str, str]) -> list[str]:
    """The clauses the gateway itself would cut this text into.

    Imported from the brain rather than reimplemented: `ClauseCutter` is the
    thing under measurement and a second copy of its rules here would be a
    second thing to get wrong. The three cut knobs are read from the same env
    file the brain reads, so a box with non-default cuts is traced with its
    own.
    """
    try:
        from brain.gateway_voice.tts import ClauseCutter  # noqa: PLC0415
    except ImportError:  # a checkout without the workspace installed
        sys.path.insert(0, str(REPO / "brain" / "src"))
        from brain.gateway_voice.tts import ClauseCutter  # noqa: PLC0415

    def knob(name: str, default: int) -> int:
        raw = os.environ.get(name) or arm_env.get(name) or ""
        try:
            return int(raw)
        except (TypeError, ValueError):
            return default

    cutter = ClauseCutter(
        first_max_chars=knob("BRAIN_VOICE_TTS_FIRST_CUT_CHARS", 70),
        later_max_chars=knob("BRAIN_VOICE_TTS_LATER_CUT_CHARS", 200),
        first_min_words=knob("BRAIN_VOICE_TTS_FIRST_MIN_WORDS", 8),
    )
    clauses = cutter.feed(text)
    clauses += cutter.flush()
    return [clause for clause in clauses if clause.strip()]


# ------------------------------------------------------------- the sockets


async def speak_over_socket(args, clauses: list[str], headers: dict) -> dict:
    """Send the clauses down a voice socket and time everything that comes back.

    The driver's own clock is `time.time()` as well as `time.monotonic()`: on
    the local arm the brain is on this box, so its row's `t0_ts` and these wall
    stamps are the same clock and `brain send -> driver receive` is a real
    number. Across the head link it would not be, which is exactly why the Pi
    is asked for its own accounting instead of being timed from here.
    """
    from websockets.asyncio.client import connect  # noqa: PLC0415

    url = f"{args.url}?session={urllib.parse.quote(args.session)}&drive=0"
    out: dict = {
        "url_without_query": args.url,
        "session": args.session,
        "clauses": len(clauses),
        "frames": [],
        "binary_frames": 0,
        "bytes": 0,
        "arrivals": [],
    }
    t0 = time.monotonic()
    async with connect(url, additional_headers=headers, max_size=None) as ws:
        out["t_connect_ms"] = round((time.monotonic() - t0) * 1000.0, 3)
        out["t_connect_wall"] = time.time()
        for clause in clauses:
            await ws.send(json.dumps({"type": "tts", "text": clause, "flush": True}))
        out["t_requests_sent_ms"] = round((time.monotonic() - t0) * 1000.0, 3)
        deadline = time.monotonic() + args.timeout
        cumulative = 0
        while time.monotonic() < deadline:
            try:
                message = await asyncio.wait_for(ws.recv(), timeout=args.recv_timeout)
            except TimeoutError:
                out["error"] = "timed out waiting for a frame"
                break
            now_mono, now_wall = time.monotonic(), time.time()
            if isinstance(message, bytes | bytearray):
                cumulative += len(message)
                out["binary_frames"] += 1
                out["bytes"] = cumulative
                out.setdefault("t_first_binary_ms", round((now_mono - t0) * 1000.0, 3))
                out.setdefault("t_first_binary_wall", now_wall)
                out["t_last_binary_ms"] = round((now_mono - t0) * 1000.0, 3)
                out["t_last_binary_wall"] = now_wall
                # (cumulative bytes, wall) is what joins a driver arrival to
                # the brain's own chunk boundaries without assuming a framing.
                out["arrivals"].append((cumulative, now_wall))
                continue
            frame = json.loads(message)
            kind = frame.get("type")
            out["frames"].append(kind)
            if kind == "audio.start":
                out["t_audio_start_ms"] = round((now_mono - t0) * 1000.0, 3)
                out["sample_rate"] = frame.get("sample_rate")
            elif kind == "error":
                out["error_frame"] = frame
            elif kind in ("audio.end", "audio.cancelled"):
                out["t_audio_end_ms"] = round((now_mono - t0) * 1000.0, 3)
                out["terminal"] = kind
                if len(
                    [f for f in out["frames"] if f in ("audio.end", "audio.cancelled")]
                ) >= len(clauses):
                    break
        else:
            out["error"] = out.get("error") or "timed out waiting for audio.end"
    out["t_closed_ms"] = round((time.monotonic() - t0) * 1000.0, 3)
    rate = int(out.get("sample_rate") or 24000)
    out["audio_seconds"] = round(out["bytes"] / (2.0 * rate), 4) if rate else None
    return out


class RobotTurn:
    """One `chat.send` on `/robot`, its run id, and its terminal.

    Used twice: by `--busy` on the `busy-probe` session, and by `--via run` on
    the robot's own session, where the Pi is the speaker.
    """

    def __init__(self, url: str, session: str, headers: dict) -> None:
        self.url = url
        self.session = session
        self.headers = headers
        self.run_id: str | None = None
        self.client_msg_id = uuid.uuid4().hex
        self.deltas = 0
        self.chars = 0
        self.state: str | None = None
        self.reason: str = ""
        self.t_submit = 0.0
        self.t_ack: float | None = None
        self.t_first_delta: float | None = None
        self.t_terminal: float | None = None
        self._ws = None
        self._reader: asyncio.Task | None = None
        self._first_delta = asyncio.Event()
        self._done = asyncio.Event()

    async def start(self, text: str) -> None:
        from websockets.asyncio.client import connect  # noqa: PLC0415

        url = f"{self.url}?session={urllib.parse.quote(self.session)}"
        self._ws = await connect(url, additional_headers=self.headers, max_size=None)
        self._reader = asyncio.create_task(self._read())
        self.t_submit = time.monotonic()
        await self._ws.send(
            json.dumps(
                {
                    "type": "chat.send",
                    "client_msg_id": self.client_msg_id,
                    "text": text,
                    "speaker": None,
                }
            )
        )

    async def _read(self) -> None:
        assert self._ws is not None
        with contextlib.suppress(Exception):
            async for message in self._ws:
                if isinstance(message, bytes | bytearray):
                    continue
                frame = json.loads(message)
                kind = frame.get("type")
                if kind == "user_message_ack" and frame.get("client_msg_id") == (
                    self.client_msg_id
                ):
                    self.run_id = frame.get("run_id")
                    self.t_ack = time.monotonic()
                elif kind == "assistant_delta" and frame.get("run_id") == self.run_id:
                    self.deltas += 1
                    self.chars += len(frame.get("text") or "")
                    if self.t_first_delta is None:
                        self.t_first_delta = time.monotonic()
                        self._first_delta.set()
                elif kind == "run_state" and frame.get("run_id") == self.run_id:
                    self.state = frame.get("state")
                    self.reason = frame.get("reason") or ""
                    self.t_terminal = time.monotonic()
                    self._done.set()

    async def wait_first_delta(self, timeout: float) -> bool:
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._first_delta.wait(), timeout)
            return True
        return False

    async def wait_done(self, timeout: float) -> bool:
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._done.wait(), timeout)
            return True
        return False

    async def abort(self, reason: str = "bench19-partB") -> bool:
        if self._ws is None or self.run_id is None or self._done.is_set():
            return False
        with contextlib.suppress(Exception):
            await self._ws.send(
                json.dumps({"type": "chat.abort", "run_id": self.run_id, "reason": reason})
            )
            return True
        return False

    async def close(self) -> None:
        if self._reader is not None:
            self._reader.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._reader
        if self._ws is not None:
            with contextlib.suppress(Exception):
                await self._ws.close()

    def record(self) -> dict:
        def rel(value: float | None) -> float | None:
            return None if value is None else round((value - self.t_submit) * 1000.0, 3)

        return {
            "session": self.session,
            "run_id": self.run_id,
            "client_msg_id": self.client_msg_id,
            "deltas": self.deltas,
            "reply_chars": self.chars,
            "state": self.state,
            "reason": self.reason,
            "ack_ms": rel(self.t_ack),
            "first_delta_ms": rel(self.t_first_delta),
            "terminal_ms": rel(self.t_terminal),
        }


# ------------------------------------------------------------------ the Pi


def pi_rows(args, since: float, until: float) -> dict:
    """The Pi's `ws-speak summary` rows in the window, read-only and masked.

    `bench/10/pi_summary.py` owns the SSH command, the parse and the masking;
    this is the same call `bench/15/partD/run_turns.sh` makes, with a window
    rather than a chain.
    """
    out: dict = {"queried": False, "ssh": args.ssh, "rows": [], "note": ""}
    if not args.pi:
        out["note"] = "--no-pi: the Pi's journal was not read"
        return out
    import pi_summary  # noqa: PLC0415

    out["queried"] = True
    try:
        text, command = pi_summary.fetch_journal(
            args.ssh, args.unit, since - args.pi_pad, until + args.pi_pad, []
        )
    except SystemExit as exc:
        out["note"] = f"journal not read: {exc}"
        return out
    out["command"] = command
    out["rows"] = pi_summary.parse_journal(text)
    return out


# ------------------------------------------------------------- the summary


def summarise(record: dict) -> dict:
    """The per-run numbers the cells table is built from."""
    trace = record.get("trace") or {}
    totals = trace.get("totals") or {}
    clauses = trace.get("clauses") or []
    chunks = trace.get("chunks") or []
    first = clauses[0] if clauses else {}
    arm = record.get("arm") or {}

    def gap(a, b):
        if a is None or b is None:
            return None
        return round(a - b, 3)

    lags = [
        round(chunk[3] - chunk[2], 3)
        for chunk in chunks
        if len(chunk) >= 4 and chunk[2] is not None and chunk[3] is not None
    ]
    engine_first = gap(first.get("t_engine_first_byte_ms"), first.get("t_request_ms"))
    summary = {
        # the brief's "first chunk": request out -> the engine's first byte,
        # as the adapter sees it, on the reply's FIRST clause
        "first_chunk_engine_ms": engine_first,
        # ... and the same instant measured at the session, one hand-off later
        "first_chunk_session_ms": gap(first.get("t_first_chunk_ms"), first.get("t_request_ms")),
        "first_clause_audio_seconds": first.get("audio_seconds"),
        # the brief's "real-time factor of production": audio seconds produced
        # per wall second. Above 1.0 is faster than real time.
        "produce_audio_s_per_wall_s": totals.get("audio_s_per_wall_s"),
        "produce_wall_s_per_audio_s": totals.get("wall_s_per_audio_s"),
        "audio_seconds": totals.get("audio_seconds"),
        "produce_wall_s": (
            None if totals.get("produce_ms") is None else round(totals["produce_ms"] / 1000.0, 3)
        ),
        "clauses": totals.get("clauses"),
        "chunks": totals.get("chunks"),
        "chunk_bytes_p50": pct([float(c[1]) for c in chunks], 0.5),
        # what the send itself costs: chunk received -> its frames handed over
        "send_lag_ms_p50": pct(lags, 0.5),
        "send_lag_ms_p90": pct(lags, 0.9),
        "send_lag_ms_max": max(lags) if lags else None,
        "lan_hop_ms": None,
        "lan_hop_note": "",
    }
    if arm.get("arm") == "remote" and engine_first is not None:
        # Part B.3: the brain's first byte across the LAN minus `gx10-2`'s own
        # standalone first chunk, which is the same instant with no hop.
        summary["lan_hop_ms"] = round(engine_first - GX10_2_STANDALONE_FIRST_CHUNK_MS, 3)
        summary["lan_hop_note"] = (
            f"brain-seen first byte minus gx10-2's standalone "
            f"{GX10_2_STANDALONE_FIRST_CHUNK_MS} ms (task 17 Part C.2)"
        )
    elif engine_first is not None:
        summary["lan_hop_note"] = "local arm: no LAN hop in this number"

    # the Pi's own accounting for this reply, when there is a row for it
    pi_row = record.get("pi_row")
    if pi_row:
        wall_ms = (pi_row.get("wall_s") or 0.0) * 1000.0
        behind = pi_row.get("behind_ms")
        summary["pi_behind_ms"] = behind
        summary["pi_behind_pct_of_wall"] = (
            None if not wall_ms or behind is None else round(100.0 * behind / wall_ms, 2)
        )
        summary["pi_slow"] = pi_row.get("slow")
        summary["pi_chunks"] = pi_row.get("chunks")
        summary["pi_slow_pct"] = (
            None
            if not pi_row.get("chunks")
            else round(100.0 * (pi_row.get("slow") or 0) / pi_row["chunks"], 2)
        )
        summary["pi_max_gap_ms"] = pi_row.get("max_gap_ms")
        summary["pi_underrun_chunks"] = pi_row.get("underrun_chunks")
        summary["pi_wall_s"] = pi_row.get("wall_s")
        # The brief's "brain-side minus Pi-side": the gateway handed the whole
        # reply over in `produce_wall_s`; the Pi took `wall_s` to play it and
        # says how much of that it spent waiting. What is left is the link's.
        if summary["produce_wall_s"] is not None and pi_row.get("wall_s"):
            summary["brain_minus_pi_s"] = round(
                summary["produce_wall_s"] - float(pi_row["wall_s"]), 3
            )
    else:
        summary["pi_behind_ms"] = None
        summary["pi_note"] = record.get("pi", {}).get("note") or "no ws-speak row for this reply"
    # Where the contamination lands in the summary, and the only place
    # `cells.py` looks: three-valued, True / False / None for "not judged"
    # (a run taken before this check existed, or a store that would not read).
    block = record.get(CONTAMINATION_KEY)
    summary[CONTAMINATED_FLAG] = (
        None if not isinstance(block, dict) else block.get(CONTAMINATED_FLAG)
    )
    # Part E.4, the same three-valued shape: True, False, or None for a run
    # that never tried (an older run, or `--no-announce`).
    announced = record.get(ANNOUNCE_KEY)
    summary[ANNOUNCED_FLAG] = (
        None if not isinstance(announced, dict) else announced.get(ANNOUNCED_FLAG)
    )
    return summary


def chunk_rows(record: dict) -> list[dict]:
    """The per-chunk CSV: the row's three points, plus the driver's arrival.

    The driver's arrival is joined by CUMULATIVE BYTES, not by frame count: the
    gateway re-frames every chunk into 20 ms frames, so the instant the driver
    has as many bytes as the brain had sent by the end of chunk *i* is the
    instant chunk *i* had fully arrived.
    """
    trace = record.get("trace") or {}
    chunks = trace.get("chunks") or []
    driver = record.get("driver") or {}
    arrivals = list(driver.get("arrivals") or [])
    rate = int(trace.get("sample_rate") or 24000)
    t0_wall = None
    if trace.get("t0_ts"):
        with contextlib.suppress(ValueError):
            t0_wall = datetime.fromisoformat(trace["t0_ts"].replace("Z", "+00:00")).timestamp()
    rows: list[dict] = []
    cumulative = 0
    cursor = 0
    for chunk in chunks:
        index, nbytes, received, sent = (chunk + [None, None])[:4]
        cumulative += int(nbytes or 0)
        row = {
            "index": index,
            "bytes": nbytes,
            "t_chunk_received_ms": received,
            "t_sent_to_pi_ms": sent,
            "send_lag_ms": (
                None if received is None or sent is None else round(sent - received, 3)
            ),
            "cum_bytes": cumulative,
            "cum_audio_s": round(cumulative / (2.0 * rate), 4) if rate else None,
            "t_sent_wall": (
                None if (t0_wall is None or sent is None) else round(t0_wall + sent / 1000.0, 6)
            ),
            "driver_recv_wall": None,
            "brain_to_driver_ms": None,
        }
        while cursor < len(arrivals) and arrivals[cursor][0] < cumulative:
            cursor += 1
        if cursor < len(arrivals):
            row["driver_recv_wall"] = round(float(arrivals[cursor][1]), 6)
            if row["t_sent_wall"] is not None:
                row["brain_to_driver_ms"] = round(
                    (float(arrivals[cursor][1]) - row["t_sent_wall"]) * 1000.0, 3
                )
        rows.append(row)
    return rows


CSV_FIELDS = (
    "index",
    "bytes",
    "t_chunk_received_ms",
    "t_sent_to_pi_ms",
    "send_lag_ms",
    "cum_bytes",
    "cum_audio_s",
    "t_sent_wall",
    "driver_recv_wall",
    "brain_to_driver_ms",
)


# --------------------------------------------------------------- one run


async def one_run(args, index: int, text: str, clauses: list[str], out_dir: pathlib.Path) -> dict:
    env_file = pathlib.Path(args.env_file).expanduser()
    store = pathlib.Path(args.store).expanduser()
    arm = read_arm(env_file)
    token = read_token(env_file)
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    robot_token = read_token(env_file, ROBOT_TOKEN_KEYS)
    robot_headers = {"Authorization": f"Bearer {robot_token}"} if robot_token else {}

    record: dict = {
        "schema": SCHEMA,
        "cell": args.cell,
        "run": index,
        "of_runs": args.runs,
        "via": args.via,
        "fixed_text": args.via == "tts",
        "started_ts": iso(),
        "host": platform.node(),
        "arm": arm,
        "arm_matches_cell": (args.cell.startswith(arm["arm"])),
        "auth": {
            "voice": "Bearer header" if token else "none",
            "robot": "Bearer header" if robot_token else "none",
        },
        "text": {
            "path": str(pathlib.Path(args.text_file)),
            "chars": len(text),
            "words": len(text.split()),
            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "estimated_audio_seconds": round(len(text) / CHARS_PER_AUDIO_SECOND, 2),
            "clauses": clauses,
        },
        "health": trim_health(get_json(args.health_url)),
        # The state this run was taken in, observed now. `cells.py` will not
        # put two of these in one row.
        PROVENANCE_KEY: provenance(arm=arm),
    }
    print(f"  provenance:{record[PROVENANCE_KEY]['label']}")
    if not record["arm_matches_cell"]:
        print(
            f"  ! WARNING: --cell {args.cell} but BRAIN_VOICE_TTS_URL points at "
            f"the {arm['arm']} arm ({arm['tts_host'] or 'loopback'})"
        )
    if str(arm.get("BRAIN_TTS_TRACE", "")).strip().lower() not in ("1", "true", "yes", "on"):
        print(
            "  ! WARNING: BRAIN_TTS_TRACE is not set in the env file. If the brain "
            "was not started with it, there will be no tts_trace row."
        )

    # THE START GATE. Before anything is connected, submitted or written.
    ours_sessions = {args.session}
    if args.busy:
        ours_sessions.add(args.busy_session)
    if args.via == "run":
        ours_sessions.discard(args.session)
    gate = quiet_at_start(
        store, time.time(), ours_sessions=ours_sessions,
        lookback_s=args.contamination_lookback,
    )
    record[QUIET_AT_START_KEY] = gate
    print(f"  quiet gate: {'BUSY' if gate[CONTAMINATED_FLAG] else 'quiet'} -- {gate['why']}"
          f"   [{gate['query']}]")
    if gate[CONTAMINATED_FLAG] and args.quiet_gate:
        print("  ! REFUSED: a turn is live at the start of this run. Nothing was "
              "connected, submitted, read or written. (--no-quiet-gate to take it "
              "anyway; it will be marked contaminated and the summary will drop it.)")
        return None
    if gate[CONTAMINATED_FLAG] is None:
        print("  ! the start gate could not read the store; the run is taken and "
              "will be reported as NOT JUDGED, never as clean")

    # THE ANNOUNCEMENT (Part E.4). `--via run` announces itself: the brain
    # writes that turn's rows already, and a second set would be a duplicate
    # run in the store for one reply.
    announce = RunAnnouncement(
        store, args.session, enabled=args.announce and args.via == "tts"
    )
    if announce.enabled:
        try:
            swept = sweep_stale_announcements(
                store, args.session, older_than_s=args.announce_stale_s
            )
        except (sqlite3.Error, RuntimeError, OSError) as exc:
            swept = []
            print(f"  ! the stale-announcement sweep could not run: "
                  f"{type(exc).__name__}: {exc}")
        if swept:
            print(f"  swept {len(swept)} dangling announcement(s) from an earlier "
                  f"run of this instrument: {[row['run_id'] for row in swept]}")
    else:
        swept = []

    last_id = store_max_id(store)
    busy: RobotTurn | None = None
    turn: RobotTurn | None = None
    t_start = time.time()
    try:
        if args.busy:
            busy = RobotTurn(args.robot_url, args.busy_session, robot_headers)
            await busy.start(args.busy_prompt)
            got = await busy.wait_first_delta(args.busy_wait)
            record["busy_first_delta"] = got
            if not got:
                print("  ! the busy probe produced no delta before the trace started")
            await asyncio.sleep(args.busy_warmup)

        if args.via == "tts":
            announce.open()
            if announce.enabled:
                # The `why` line is composed AFTER `close()`, in the `finally`
                # below, not here. Printed at this point it read "announced as
                # PENDING but never closed" on every run that then closed
                # perfectly -- a stale read of the announcement's own state,
                # and a reader who trusted it would have gone hunting a
                # dangling-row bug that does not exist. Task 36 B.3 caught it
                # on six runs whose `FINAL` rows were all in the store.
                if announce.error and args.require_announce:
                    print("  ! REFUSED: --require-announce and the run could not "
                          "announce itself, so the gist would not have yielded to it.")
                    return None
            record["driver"] = await speak_over_socket(args, clauses, headers)
        else:
            turn = RobotTurn(args.robot_url, args.run_session, robot_headers)
            await turn.start(args.run_prompt)
            await turn.wait_done(args.timeout)
            # The Pi's socket closes after `audio.end`, and the row is written
            # then; the reply's audio outlives the run's terminal.
            await asyncio.sleep(args.run_drain)
            record["turn"] = turn.record()  # row-keys-lint: ignore
    finally:
        t_end = time.time()
        driver = record.get("driver") or {}
        announce.close(
            ttft_ms=driver.get("t_first_binary_ms"),
            total_ms=(t_end - t_start) * 1000.0,
        )
        if args.via == "tts" and announce.enabled:
            print(f"  announced: {announce.record()['why']}")
        if busy is not None:
            record["busy"] = busy.record()
            record["busy"]["aborted"] = await busy.abort()
            await busy.close()
        if turn is not None:
            await turn.close()

    record["finished_ts"] = iso(t_end)
    record["window"] = {"since": iso(t_start), "until": iso(t_end)}

    # the ledger rows this run produced
    rows = []
    deadline = time.monotonic() + args.row_wait
    while time.monotonic() < deadline:
        rows = new_gateway_rows(store, last_id)
        if any(row.get("event") == TTS_TRACE_EVENT for row in _mine(rows, args, record)):
            break
        await asyncio.sleep(0.25)
    mine = _mine(rows, args, record)
    traces = [row for row in mine if row.get("event") == TTS_TRACE_EVENT]
    marks = [row for row in mine if row.get("event") == TURN_MARKS_EVENT]
    record["trace"] = traces[-1] if traces else None
    record["marks"] = marks[-1] if marks else None
    record["ledger_rows_seen"] = len(rows)
    if record["trace"] is None:
        record["trace_missing"] = (
            "no tts_trace row: the brain is not running with BRAIN_TTS_TRACE=1, "
            "or the reply was spoken by a socket on another session"
        )
        print(f"  ! {record['trace_missing']}")

    # the Pi's side
    record["pi"] = pi_rows(args, t_start, t_end)
    run_id = (record.get("trace") or {}).get("run_id") or (
        (record.get("turn") or {}).get("run_id")  # row-keys-lint: ignore
    )
    record["pi_row"] = None
    for row in record["pi"]["rows"]:
        if run_id and row.get("run_id") == run_id:
            record["pi_row"] = row
    if record["pi"]["rows"] and record["pi_row"] is None:
        record["pi"]["note"] = (
            f"{len(record['pi']['rows'])} ws-speak row(s) in the window, none for "
            f"{run_id or 'this reply'}"
            + (
                " -- expected with --via tts: this driver is the speaker, so the "
                "rows in the window are the robot's own turns"
                if args.via == "tts"
                else ""
            )
        )
    # THE THROUGH-THE-RUN CHECK. After `row_wait`, so a turn that finished
    # inside the window has had the same grace to write its terminal row that
    # the gateway rows get.
    ours_run_ids = {
        (record.get("busy") or {}).get("run_id"),
        (record.get("turn") or {}).get("run_id"),  # row-keys-lint: ignore
    }
    record[CONTAMINATION_KEY] = contamination(
        store, since=t_start, until=t_end,
        ours_sessions=ours_sessions, ours_run_ids=ours_run_ids,
        lookback_s=args.contamination_lookback,
    )
    if record[CONTAMINATION_KEY][CONTAMINATED_FLAG]:
        print(f"  ! CONTAMINATED: {record[CONTAMINATION_KEY]['why']}")
        print(f"    query: {record[CONTAMINATION_KEY]['query']}")
        print("    the run is kept on disk and marked; cells.py excludes it by rule.")

    record[ANNOUNCE_KEY] = announce.record()
    record[ANNOUNCE_KEY]["swept"] = swept
    if record[ANNOUNCE_KEY][ANNOUNCED_FLAG] is False:
        print(f"  ! NOT ANNOUNCED: {record[ANNOUNCE_KEY]['why']}")

    record["summary"] = summarise(record)

    rows_csv = write_run(record, out_dir)
    print(f"  -> {out_dir}/run.json  ({len(rows_csv)} chunks)")
    print("  " + one_line(record))
    return record


def write_run(record: dict, out_dir: pathlib.Path) -> list[dict]:
    """One JSON and one per-chunk CSV. The only files this script writes."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows_csv = chunk_rows(record)
    with (out_dir / "chunks.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(CSV_FIELDS))
        writer.writeheader()
        writer.writerows(rows_csv)
    # The per-frame arrival list is the CSV's join key and nothing else; it is
    # a thousand pairs for a 20 s reply, so it stays out of the json.
    if isinstance(record.get("driver"), dict):
        record["driver"]["arrival_count"] = len(record["driver"].pop("arrivals", []) or [])
    (out_dir / "run.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return rows_csv


def _mine(rows: list[dict], args, record: dict) -> list[dict]:
    """The rows this run produced: the driver's own session, or the run's id."""
    if args.via == "tts":
        return [row for row in rows if row.get("session_id") == args.session]
    run_id = (record.get("turn") or {}).get("run_id")  # row-keys-lint: ignore
    return [row for row in rows if run_id and row.get("run_id") == run_id]


def one_line(record: dict) -> str:
    s = record.get("summary") or {}
    parts = [
        f"first chunk {fmt(s.get('first_chunk_engine_ms'))} ms",
        f"RTF {fmt(s.get('produce_audio_s_per_wall_s'))} audio s/wall s",
        f"audio {fmt(s.get('audio_seconds'))} s in {fmt(s.get('produce_wall_s'))} s",
        f"send lag p50 {fmt(s.get('send_lag_ms_p50'))} ms",
    ]
    if s.get("pi_behind_ms") is not None:
        parts.append(f"Pi behind {fmt(s.get('pi_behind_pct_of_wall'))}% of wall")
    if s.get("lan_hop_ms") is not None:
        parts.append(f"LAN hop {fmt(s.get('lan_hop_ms'))} ms")
    flag = s.get(CONTAMINATED_FLAG)
    parts.append("CONTAMINATED" if flag else ("clean" if flag is False else "not judged"))
    heard = s.get(ANNOUNCED_FLAG)
    parts.append("announced" if heard else ("NOT ANNOUNCED" if heard is False else "unannounced"))
    return " | ".join(parts)


def fmt(value) -> str:
    return "-" if value is None else (f"{value:g}" if isinstance(value, int | float) else str(value))


# ------------------------------------------------------- the self-check


def synthetic_record(*, arm: str = "remote", with_pi: bool = True) -> dict:
    """A run record shaped exactly as a real one, with numbers chosen so the
    arithmetic can be checked by hand.

    Two clauses at 24 kHz. Clause 0: request at 0 ms, the engine's first byte
    at 500 ms, then 60 chunks of 4,800 B (0.1 s of audio each) one every
    100 ms, so 6.000 s of audio is produced between 0 and 6,400 ms. Clause 1
    is the same shape 500 ms later and half as long. Each chunk is handed to
    the socket 2 ms after it is received, and the driver has it 3 ms after
    that. The Pi's row is a real `ws-speak summary` line's fields.
    """
    rate = 24000
    chunk_bytes = 4800  # 0.1 s of audio
    chunks: list[list] = []
    clauses: list[dict] = []
    index = 0
    t0_wall = 1_757_000_000.0
    arrivals: list[list] = []
    cumulative = 0
    for clause_index, (t_request, count) in enumerate(((0.0, 60), (6900.0, 30))):
        first_byte = t_request + 500.0
        first_chunk = last_chunk = None
        for i in range(count):
            received = first_byte + 100.0 * i
            sent = received + 2.0
            chunks.append([index, chunk_bytes, round(received, 3), round(sent, 3)])
            cumulative += chunk_bytes
            arrivals.append([cumulative, round(t0_wall + (sent + 3.0) / 1000.0, 6)])
            first_chunk = first_chunk if first_chunk is not None else received
            last_chunk = received
            index += 1
        clauses.append(
            {
                "index": clause_index,
                "chars": 82,
                "t_request_ms": t_request,
                "t_engine_first_byte_ms": first_byte,
                "t_first_chunk_ms": first_chunk,
                "t_last_chunk_ms": last_chunk,
                "t_end_ms": last_chunk + 2.0,
                "chunks": count,
                "bytes": count * chunk_bytes,
                "pause_ms": 200,
                "audio_seconds": round(count * chunk_bytes / (2.0 * rate), 4),
                "produce_ms": round(last_chunk - t_request, 3),
                "error": None,
            }
        )
    total_bytes = sum(c[1] for c in chunks)
    produce_ms = clauses[-1]["t_last_chunk_ms"] - clauses[0]["t_request_ms"]
    audio_s = total_bytes / (2.0 * rate)
    record: dict = {
        "schema": SCHEMA,
        "synthetic": True,
        "cell": "self-check",
        "run": 1,
        "via": "run" if with_pi else "tts",
        "fixed_text": not with_pi,
        "started_ts": iso(t0_wall),
        "arm": {"arm": arm, "BRAIN_VOICE_TTS_URL": "http://10.0.0.46:8013"},
        "arm_matches_cell": True,
        "driver": {"arrivals": arrivals, "bytes": total_bytes},
        "trace": {
            "event": TTS_TRACE_EVENT,
            "run_id": "r0123456789ab",
            "session_id": "reachy",
            "socket_id": "abcd1234",
            "sample_rate": rate,
            "t0_ts": iso(t0_wall),
            "totals": {
                "clauses": len(clauses),
                "chunks": len(chunks),
                "chunks_recorded": len(chunks),
                "truncated": False,
                "bytes": total_bytes,
                "audio_seconds": round(audio_s, 4),
                "t_first_request_ms": 0.0,
                "t_engine_first_byte_ms": 500.0,
                "t_first_chunk_ms": 500.0,
                "t_last_chunk_ms": clauses[-1]["t_last_chunk_ms"],
                "t_last_sent_ms": chunks[-1][3],
                "produce_ms": round(produce_ms, 3),
                "audio_s_per_wall_s": round(audio_s / (produce_ms / 1000.0), 4),
                "wall_s_per_audio_s": round((produce_ms / 1000.0) / audio_s, 4),
            },
            "clauses": clauses,
            "chunk_fields": list(("index", "bytes", "t_chunk_received_ms", "t_sent_to_pi_ms")),
            "chunks": chunks,
        },
        "pi": {"queried": True, "rows": [], "note": ""},
        "pi_row": None,
    }
    if with_pi:
        record["pi_row"] = {
            "run_id": "r0123456789ab",
            "wall_s": 14.0,
            "first_text_ms": 0,
            "spoken_chars": 278,
            "underrun_chunks": 1,
            "buffered_at_end": 0,
            "chunks": 700,
            "slow": 21,
            "max_gap_ms": 1097,
            "behind_ms": 1946,
        }
        record["pi"]["rows"] = [record["pi_row"]]
    record["summary"] = summarise(record)
    return record


def self_check(out_dir: pathlib.Path) -> int:
    """Run the summariser and the CSV join over a record whose numbers are
    known, and write it out so `cells.py` can be exercised on it too.

    This is the only part of this script that can be verified without the
    brain, the engines, the robot and a measurement window; it is what
    `bench/19/partB/01-self-check.txt` records.
    """
    record = synthetic_record()
    s = record["summary"]
    checks: list[tuple[str, object, object]] = [
        ("first chunk (engine - request)", s["first_chunk_engine_ms"], 500.0),
        ("first chunk (session - request)", s["first_chunk_session_ms"], 500.0),
        ("audio seconds", s["audio_seconds"], 9.0),
        ("production wall s", s["produce_wall_s"], 10.3),
        ("RTF, audio s per wall s", s["produce_audio_s_per_wall_s"], 0.8738),
        ("RTF, wall s per audio s", s["produce_wall_s_per_audio_s"], 1.1444),
        ("chunks", s["chunks"], 90),
        ("send lag p50 ms", s["send_lag_ms_p50"], 2.0),
        ("send lag max ms", s["send_lag_ms_max"], 2.0),
        ("LAN hop ms (first byte - 556.2)", s["lan_hop_ms"], round(500.0 - 556.2, 3)),
        ("Pi behind ms", s["pi_behind_ms"], 1946),
        ("Pi behind %% of wall", s["pi_behind_pct_of_wall"], 13.9),
        ("Pi slow %% of chunks", s["pi_slow_pct"], 3.0),
        ("brain - Pi s", s["brain_minus_pi_s"], round(10.3 - 14.0, 3)),
    ]
    rows = chunk_rows(record)
    checks += [
        ("csv rows", len(rows), 90),
        ("csv send_lag_ms", rows[0]["send_lag_ms"], 2.0),
        ("csv cum_audio_s (last)", rows[-1]["cum_audio_s"], 9.0),
        ("csv brain_to_driver_ms", rows[0]["brain_to_driver_ms"], 3.0),
    ]
    failures = 0
    print(f"# bench/19/partB/speak_trace.py --self-check  {iso()}")
    print("# a synthetic run whose numbers are known, through the same summariser")
    print("# and the same per-chunk CSV join the real runs use. Nothing is dialled.")
    print()
    for name, got, want in checks:
        ok = got == want
        failures += 0 if ok else 1
        print(f"  {'ok  ' if ok else 'FAIL'}  {name:34s} got {got!r:>14}  want {want!r}")
    write_run(record, out_dir)
    print()
    print(f"  wrote {out_dir}/run.json and {out_dir}/chunks.csv")
    print(f"  now: uv run python bench/19/partB/cells.py --runs-dir {out_dir.parent.parent}")
    print()
    print(f"# {len(checks) - failures} of {len(checks)} checks passed")
    return 1 if failures else 0


# ------------------------------------------------------------------- main


def judge_tree(args) -> int:
    """`--judge`: mark already-written runs for contamination, from their own
    recorded windows and the store, and write the judged copies out.

    The nine `remote-idle` runs of 2026-09-13 (7-15) were taken before this
    check existed, and results 33 A.3.6 excluded run 8 by hand. This is the
    same exclusion made by rule. It is stamped `judged: "backfill"` with the
    moment it ran, because a judgement made a day later is not something the
    run recorded about itself -- and it writes to `--judge-out` by default,
    since a run directory is a record and rewriting one needs `--in-place`
    said out loud.
    """
    root = pathlib.Path(args.judge).expanduser().resolve()
    store = pathlib.Path(args.store).expanduser()
    if not args.in_place and not args.judge_out:
        raise SystemExit("--judge needs --judge-out DIR, or --in-place to rewrite in place")
    out_root = None if args.in_place else pathlib.Path(args.judge_out).expanduser().resolve()
    paths = sorted([root] if root.name == "run.json" else root.rglob("run.json"))
    print(f"# bench/19/partB/speak_trace.py --judge  {iso()}")
    print(f"  runs:      {root}  ({len(paths)} run.json)")
    print(f"  store:     {store}  (read-only)")
    print(f"  out:       {'IN PLACE' if args.in_place else out_root}")
    print(f"  lookback:  {args.contamination_lookback:g} s")
    print(f"  rule:      {RULE}")
    print()
    counts = {"contaminated": 0, "clean": 0, "not judged": 0}
    for path in paths:
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"  !! {path}: {exc}")
            counts["not judged"] += 1
            continue
        block = judge_record(
            record, store, lookback_s=args.contamination_lookback, judged="backfill"
        )
        record[CONTAMINATION_KEY] = block
        if not args.no_provenance:
            window = record.get("window") or {}
            at = parse_ts(window.get("since")) or parse_ts(record.get("started_ts"))
            record[PROVENANCE_KEY] = provenance(
                arm=record.get("arm") or {}, judged="backfill", at=at, record=record
            )
        record["summary"] = summarise(record)
        flag = block.get(CONTAMINATED_FLAG)
        word = "CONTAMINATED" if flag else ("clean" if flag is False else "not judged")
        counts["contaminated" if flag else ("clean" if flag is False else "not judged")] += 1
        rel = path.relative_to(root if root.is_dir() else root.parent)
        target = path if args.in_place else (out_root / rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        csv_src = path.parent / "chunks.csv"
        if not args.in_place and csv_src.is_file():
            target.parent.joinpath("chunks.csv").write_bytes(csv_src.read_bytes())
        print(f"  {word:12s}  {rel}  RTF "
              f"{fmt((record.get('summary') or {}).get('produce_audio_s_per_wall_s'))}"
              f"  -- {block.get('why')}")
        print(f"                query: {block.get('query')}")
        prov = record.get(PROVENANCE_KEY)
        if prov:
            print(f"                key:   {prov['label']}"
                  f"{'' if provenance_resolved(prov) else '   [UNRESOLVED]'}")
    print()
    print(f"# {counts['contaminated']} contaminated, {counts['clean']} clean, "
          f"{counts['not judged']} not judged, of {len(paths)}")
    print(f"# next: uv run python bench/19/partB/cells.py --runs-dir "
          f"{root if args.in_place else out_root}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cell", choices=CELLS, help="which of the four cells")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--start-run", type=int, default=1, help="number the first run this")
    parser.add_argument("--text-file", default=DEFAULT_TEXT)
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--via", choices=("tts", "run"), default="tts")
    parser.add_argument("--cut", choices=("clause", "whole"), default="clause",
                        help="clause: the gateway's own cut, one tts request per clause")
    parser.add_argument("--url", default=DEFAULT_VOICE_URL)
    parser.add_argument("--robot-url", default=DEFAULT_ROBOT_URL)
    parser.add_argument("--health-url", default=DEFAULT_HEALTH_URL)
    parser.add_argument("--session", default=DEFAULT_SESSION)
    parser.add_argument("--env-file", default=DEFAULT_ENV_FILE)
    parser.add_argument("--store", default=DEFAULT_STORE)
    parser.add_argument("--gap", type=float, default=10.0, help="seconds between runs")
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--recv-timeout", type=float, default=120.0)
    parser.add_argument("--row-wait", type=float, default=30.0,
                        help="how long to wait for the ledger rows to land")
    parser.add_argument("--run-drain", type=float, default=5.0,
                        help="--via run: seconds to wait after the terminal for the audio")
    parser.add_argument("--run-session", default="reachy")
    parser.add_argument("--run-prompt", default=RUN_PROMPT)
    busy = parser.add_mutually_exclusive_group()
    busy.add_argument("--busy", dest="busy", action="store_true", default=None)
    busy.add_argument("--no-busy", dest="busy", action="store_false")
    parser.add_argument("--busy-session", default=DEFAULT_BUSY_SESSION)
    parser.add_argument("--busy-prompt", default=BUSY_PROMPT)
    parser.add_argument("--busy-wait", type=float, default=60.0,
                        help="how long to wait for the busy probe's first delta")
    parser.add_argument("--busy-warmup", type=float, default=3.0,
                        help="seconds of decode before the trace starts")
    parser.add_argument("--ssh", default=DEFAULT_SSH)
    parser.add_argument("--unit", default="reachy-mini-daemon.service")
    parser.add_argument("--pi-pad", type=float, default=30.0)
    pi = parser.add_mutually_exclusive_group()
    pi.add_argument("--pi", dest="pi", action="store_true", default=True)
    pi.add_argument("--no-pi", dest="pi", action="store_false")
    gate = parser.add_mutually_exclusive_group()
    gate.add_argument("--quiet-gate", dest="quiet_gate", action="store_true", default=True,
                      help="refuse to take a run while a turn that is not this run's is "
                           "live (default)")
    gate.add_argument("--no-quiet-gate", dest="quiet_gate", action="store_false",
                      help="take the run anyway; it is still marked contaminated")
    parser.add_argument("--contamination-lookback", type=float,
                        default=DEFAULT_CONTAMINATION_LOOKBACK_S,
                        help="seconds before the window to look for a turn still in flight")
    parser.add_argument("--judge", metavar="PATH",
                        help="judge already-written run.json files under PATH for "
                             "contamination and write the judged copies out. Nothing is "
                             "connected, submitted or spoken.")
    parser.add_argument("--judge-out", metavar="DIR",
                        help="--judge: write the judged copies under here (required "
                             "unless --in-place)")
    parser.add_argument("--in-place", action="store_true",
                        help="--judge: rewrite the run.json files where they are. A run "
                             "directory is a record; this edits one, so it is opt-in.")
    ann = parser.add_mutually_exclusive_group()
    ann.add_argument("--announce", dest="announce", action="store_true", default=True,
                     help="write two `runs` rows on the driver's own session so "
                          "perception's gist yields to this run (default)")
    ann.add_argument("--no-announce", dest="announce", action="store_false",
                     help="write nothing to the store; the gist will not see the run")
    parser.add_argument("--require-announce", action="store_true",
                        help="refuse the run if it could not announce itself")
    parser.add_argument("--announce-stale-s", type=float, default=DEFAULT_ANNOUNCE_STALE_S,
                        help="a dangling announcement older than this is swept")
    parser.add_argument("--no-provenance", action="store_true",
                        help="--judge: leave the provenance key alone")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--self-check", action="store_true",
                        help="check the summariser and the CSV join against known numbers")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.judge:
        return judge_tree(args)
    if args.self_check:
        return self_check(pathlib.Path(args.out) / "self-check" / "1")
    if not args.cell:
        raise SystemExit("--cell is required (or --self-check)")
    if args.busy is None:
        args.busy = args.cell.endswith("-busy")
    text = pathlib.Path(args.text_file).expanduser().read_text(encoding="utf-8").strip()
    if not text:
        raise SystemExit(f"no text in {args.text_file}")
    env_file = pathlib.Path(args.env_file).expanduser()
    arm = read_arm(env_file)
    clauses = cut_clauses(text, load_env_file(env_file)) if args.cut == "clause" else [text]
    out_root = pathlib.Path(args.out) / args.cell

    print(f"# bench/19/partB/speak_trace.py  cell {args.cell}  {iso()}")
    print(f"  text:      {args.text_file}  {len(text)} chars, {len(text.split())} words, "
          f"~{len(text) / CHARS_PER_AUDIO_SECOND:.1f} s at {CHARS_PER_AUDIO_SECOND} chars/s")
    print(f"  clauses:   {len(clauses)} ({args.cut})")
    for i, clause in enumerate(clauses):
        print(f"    {i}: {len(clause):3d} chars  {clause}")
    print(f"  arm:       {arm['arm']}  tts={arm['BRAIN_VOICE_TTS_URL'] or '(unset)'}")
    print(f"  trace knob:BRAIN_TTS_TRACE={arm['BRAIN_TTS_TRACE'] or '(unset)'}")
    print(f"  via:       {args.via}  ({'the fixed text down the play-only tts path'
                                       if args.via == 'tts'
                                       else 'a /robot turn, the Pi speaks'})")
    print(f"  busy:      {args.busy}  (session {args.busy_session})")
    print(f"  pi:        {'journal read over ssh ' + args.ssh if args.pi else 'not read'}")
    print(f"  out:       {out_root}")
    token = read_token(env_file)
    robot_token = read_token(env_file, ROBOT_TOKEN_KEYS)
    print(f"  auth:      voice {'Bearer header (token found)' if token else 'none'}"
          f"   /robot {'Bearer header (token found)' if robot_token else 'none'}"
          "   (no token value is ever printed or written)")
    if args.dry_run:
        print("  --dry-run: nothing was connected, submitted, read or written")
        return 0

    records = []
    refused = 0
    for offset in range(args.runs):
        index = args.start_run + offset
        print(f"\n== run {index} of {args.start_run + args.runs - 1}  {iso()}")
        record = asyncio.run(one_run(args, index, text, clauses, out_root / str(index)))
        if record is None:
            # The gate refused it. The index is spent, not retried: retrying
            # inside the instrument is how a bench turns into an unbounded
            # number of turns against a live robot. The wrapper that owns the
            # pacing decides whether to ask for another (see `--want N clean`
            # in `bench/28/gx10-1/partE2/run_cells.py`).
            refused += 1
        else:
            records.append(record)
        if offset + 1 < args.runs:
            time.sleep(args.gap)
    marked = sum(
        1 for r in records if (r.get("summary") or {}).get(CONTAMINATED_FLAG)
    )
    print(f"\n# done: {len(records)} run(s) under {out_root}; "
          f"{refused} refused by the start gate; {marked} taken and marked contaminated")
    print("# next: uv run python bench/19/partB/cells.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
