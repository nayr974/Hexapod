#!/usr/bin/env python3
"""The five-clause quiet gate for gx10-1, standalone and reusable.

WHAT IT DOES AND DOES NOT DO. It reads five clauses in ONE call and prints
them, then exits 0 on OPEN and NON-ZERO on SHUT. It restarts nothing, stops
nothing, and writes nothing: the store is opened read-only
(`sqlite3.connect("file:...?mode=ro", uri=True)`) and the only other I/O is
three HTTP GETs, two `docker inspect` reads and two bounded `docker logs`
reads.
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
file and line it was copied from, and `tests/test_quiet_gate.py` is the thing
that imports the writer, builds the fixture rows by CALLING it, and proves the
spellings still agree. THE TESTS IMPORT THE WRITER; THE TOOL DOES NOT. Nothing
under `brain/` may become an import of this file.

=============================== THE FIVE CLAUSES ===============================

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

CLAUSE 3 -- Tier A answers `/v1/models` 200, AT THE PORT THE ENGINE IS SERVING
ON.
    THE PORT IS READ FROM THE LIVE ENGINE, NEVER HARD-CODED. A `000` from a
    wrong port is indistinguishable from a dead service, and on 2026-09-26 a
    probe of `:8000` against an engine serving on `--port 18300` was nearly
    filed as a dead engine -- the third near-filing of an outage that was a
    port in one session (CLAUDE.md, task 112). A remembered port is the fault,
    so the gate carries none: `read_engine_argv` asks `docker inspect` for the
    container's own `Path` and `Args` (the live argv, exactly what the process
    was exec'd with) and `tier_a_url_from_argv`, a PURE FUNCTION over that
    list, takes `--host` and `--port` out of it.
      * `docker exec` is REFUSED and stays refused; `docker inspect` is a
        permitted read and needs no exec.
      * `pgrep -f`, `pgrep -a -f` and every other pattern match are REFUSED as
        a way to find the engine: `pgrep -f` matches the SEARCHER's own command
        line and has twice reported nonsense on this box (CLAUDE.md, task 40
        B.4, and the same worker four hours later). The container NAME is the
        handle. `tests/test_quiet_gate.py` asserts this file contains no
        `pgrep`.
      * A `--tier-a-url` given explicitly WINS, and the reading says
        `OPERATOR OVERRIDE`, so nobody reads an override as a measurement.
      * WHEN THE ARGV CANNOT BE READ THE CLAUSE FAILS. It does NOT fall back
        to 18300: "I could not find it" and "it is not running" are different
        answers (CLAUDE.md, task 99 G.1), and a gate whose fallback happens to
        be right today is a gate that is silently wrong at the next swap.
      * An absent `--port` is unreadable for the same reason: vLLM's own
        default (8000) is not evidence about THIS engine.
      * An absent `--host`, `0.0.0.0` or `::` means every interface, so the
        probe goes to loopback and the reading says so; the argv's own host is
        printed either way. The live engine runs `--network host` with
        `--host 127.0.0.1`, so its loopback port is the brain's own path to it.
    The clause distinguishes "answered non-200" (a server is there, the clause
    still fails) from "did not answer" (connect error or timeout) and prints
    which -- and those two have separate tests, because they are separate
    answers.
    The live reading, 2026-09-26 12:5xZ: `vllm serve
    local-inference-lab/Qwen3.8-Flash-Next-NVFP4 ... --host 127.0.0.1 --port
    18300`, 43 argv tokens, from `docker inspect qwen38-flash`.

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

CLAUSE 5 -- Ryan's own quiet since his last turn. WAIVED BY DEFAULT: the
            elapsed is MEASURED AND PRINTED on every run, and not waited on.
    The clause is still read, still printed and can still FAIL. What moved on
    2026-10-05 is only its DEFAULT WINDOW, from 600 s to 0.

    WAIVED, NOT DELETED -- AND WAIVED AT THE DEFAULT, NOT AT THE CALL SITES.
    Ryan, 2026-10-05 ~23:3xZ, in this box's own session: "make the edit", on
    his words of 2026-10-03 23:4xZ, after this clause held one arming restart
    fourteen times over thirteen minutes: "No wait. I've said multiple times
    nothing needs to consider my interactions before a restart." Earlier:
    "go ahead with any resets without waiting for my confirmation" (2026-10-02
    01:5xZ). And standing, given five times: "as I have consistently insisted,
    do not hold anything for my word, downtime is never a concern". Three
    distinct recorded declinings of this courtesy, none of them hedged.
      WHY THE DEFAULT AND NOT EACH CALLER'S FLAG. This is the whole point of
    the edit and it is written here because a future reader will otherwise
    "tidy" the waiver out into the call sites. CLAUDE.md's rule about this
    clause is that "The 600 s is a CLAUSE OF THE GATE, not a rule the worker
    remembers" -- it became a clause precisely because on 2026-10-01 a restart
    was taken on a remembered number that nothing checked (below). THE WAIVER
    INHERITS THAT LOGIC EXACTLY. A waiver that lives in every caller's flag is
    once again a rule the worker must remember, and the first restart that
    forgets the flag waits on a courtesy he has now declined three times --
    which is the fourteen-holds-in-thirteen-minutes failure returning by the
    back door. So the waiver lives where the clause lives: in the default.
      THE WAY BACK, documented and tested: `--courtesy-seconds 600`, the value
    `COURTESY_SECONDS_RULED_2026_09_18` still carries. Asking for the courtesy
    is one flag; nobody has to remember a flag to NOT wait.

    A gated restart waits on a longer quiet than a bench unit does, because the
    cost it imposes on him is larger: a bench unit dropped for his turn costs
    five rows and re-runs after a 120 s settle, while a brain restart mutes the
    robot for minutes and re-warms the prefix (CLAUDE.md, the 600 s paragraph).
    THAT REASONING IS WHY 600 WAS THE RULED FIGURE, and it is kept below as
    history; it is not the default any more, because the person the cost falls
    on has declined it in writing three times (above).
    Until this clause existed the number was a thing a WORKER REMEMBERED, and
    on 2026-10-01 23:06:50Z a perception restart was taken 577.8 s after his
    last turn with the four-clause gate reading OPEN -- because clause 1 asks
    about runs in flight and nothing at all asked about his quiet. THAT FAULT
    IS STILL FIXED: the clause is read and printed on every run. It is the WAIT
    that is waived, not the MEASUREMENT.

    WHERE THE 600 COMES FROM: IT IS A STATED COURTESY WITH RECORDED PROVENANCE,
    AND IT IS NOT A DERIVED BOUND. This is the one thing about this clause not
    to "improve". The figure is a COPY of a decision, reproduced here with its
    source the way every other name in this file is:
      * `docs/HANDOFF-PLANNING-SESSION.md:6603` (2026-09-18) is the ORIGIN:
        "ruled a courtesy, not a rule: his word or a ten-minute lull, else the
        gate within an hour under his standing word that build downtime is
        expected." THE TEN-MINUTE LULL IS WHERE 600 COMES FROM.
      * CLAUDE.md's 600 s paragraph gives the BASIS, and it is a judgement
        about cost and not a measurement: "a brain restart mutes the robot for
        minutes and re-warms the prefix" -- the BRAIN's own boot and prefix
        re-warm, set against a bench unit's five rows and 120 s settle.
      * and the ten minutes was CHOSEN, not read: "(gx10-1, 2026-09-25 01:54Z,
        held ten minutes after his 01:43:33Z turn)".
      * Ryan's only recorded words on it are a DECLINING of it ("go ahead with
        any resets without waiting for my confirmation", 2026-10-02 01:5xZ),
        so "when he is present and talking it is PRINTED and not waited on" --
        which is what the DEFAULT of 0 now expresses, after he repeated the
        declining on 2026-10-03 and authorised this edit on 2026-10-05.
    SO THERE IS NO DERIVATION HERE, AND THERE IS NOT MEANT TO BE ONE. A
    courtesy is a judgement about what is owed to a person. It is not a ceiling
    over a measured quantity, and a number expressing a judgement does not
    become more correct by being re-derived from something measurable.

    THE DERIVATION THAT WAS TRIED AND IS WRONG, written down so that nobody
    tries it again. The first version of this clause derived 600 s from the
    engine's start-to-serving gap -- 598.754 s (2026-09-23) and 591.251 s
    (2026-10-02) -- on the premise that this was the span across which his
    words go unanswered. THE PREMISE IS FALSE: A BRAIN RESTART DOES NOT RESTART
    THE ENGINE. Measured 2026-10-03: the engine container's `State.StartedAt`
    is 2026-10-02T20:54:59.952887951Z and `brain.service` entered active at
    2026-10-03 00:42:20Z, 13,640 s later, with the engine's `StartedAt`
    UNCHANGED by it (`docker inspect qwen38-flash`, `systemctl --user show
    brain -p ActiveEnterTimestamp`). The engine outlives a brain restart, so
    its boot is not part of what this courtesy covers -- and a margin on a
    bound derived from the wrong quantity is not a margin to widen. The two
    readings are real data about the ENGINE and they now live in
    `docs/results/130-phase-a-arming.md` s5.5, which says there too that they
    are NOT the basis of this clause. Clause 2's own refusal to bound on the
    process start cites its own measurement and does not depend on this one.

    WHAT IS MEASURED, AND THE CLOCK TRAPS IT STEPS AROUND.
      * `SELECT max(ts) FROM turns WHERE role = 'user'`.
        `brain/src/brain/store/schema.sql:47` carries the column's own CHECK,
        `role IN ('user', 'assistant', 'system')`, so `'user'` is the writer's
        spelling and not a guess. NO TURN TEXT IS READ OR PRINTED: the query
        names `ts` and `role` and nothing else, because `turns.text` is where
        Ryan's words live.
      * NOT `state.ts`. Per results 133 Part C `state.ts` is NOT an as-of --
        `room_now` carries a `ts` 27 days stale while `updated_at` tracks to
        the second, and 151 of 289 `state` rows are more than a day behind --
        so no window here is bounded on it.
      * NOT `brain.log`. It stamps `2026-10-02 22:54:14,328`: a SPACE and a
        comma, where this column carries a `T` and a `Z`. A bound written with
        the wrong one silently selects the wrong set and once produced a false
        "158 ERROR" scare.
      * `max()` ON A TEXT COLUMN IS LEXICOGRAPHIC, which is only chronological
        while every row has ONE shape. A space-form stamp sorts BELOW a
        `T`-form one (0x20 < 0x54), so a single malformed row would make
        `max(ts)` name an EARLIER turn, the elapsed read LARGER than the truth,
        and this clause open when it should be shut -- the UNSAFE direction.
        So the shape of every `role='user'` stamp is COUNTED in the same call
        (`CLAUSE5_SHAPE_SQL`) and one row that is not 24 characters with `T` at
        index 11 and a trailing `Z` makes the clause FAILED. Live reading
        2026-10-03 02:5xZ: 4,162 user turns, 0 malformed, whole scan 11 ms.
      * NO `ts >=` BOUND IS BUILT HERE, so traps 1-3 cannot apply: the clause
        reads ONE stamp out and does the arithmetic in Python, against the SAME
        instant the window bound was built from. The elapsed is printed WITH
        that instant, because "a duration quoted without its instant is
        unreadable by anyone else and unverifiable later" (CLAUDE.md: a correct
        1,598 s read as impossible to a session that had assumed the hour had
        not rolled; it survived midnight because it was computed in one query
        with `now()`).

    THE CASES. Each is a different answer, and not one of them is a silent pass:
      * NO `role='user'` ROW AT ALL -> OPEN. The instrument answered: there is
        no last turn, so no courtesy is owed. This is NOT "a clause that could
        not be evaluated", which is the FAILED case -- compare clause 2, where
        an unreadable serve line is FAILED because the INSTRUMENT failed. The
        distinction is the one between "I could not find it" and "it is not
        there" (CLAUDE.md, task 99 G.1).
      * A STAMP AHEAD OF THIS BOX'S CLOCK -> FAILED. Both the stamp and `now`
        come from this box, so a negative elapsed is a real disagreement and
        not a rounding, and it is refused rather than clamped to zero.
      * A COURTESY OF 0 -- WHICH IS THE DEFAULT -> OPEN, reading `COURTESY
        WAIVED`, with the elapsed and the instant printed beside it, so that
        nobody reads a waiver as a measurement and nobody reads it as the
        clause having been deleted. The reading is worded to be TRUE OF BOTH
        PATHS (the default, and an explicit `--courtesy-seconds 0`), because
        under a default of 0 the two carry the same decision: the operator who
        wants the courtesy asks for it with a value, not with a zero. It is NOT
        marked `OPERATOR OVERRIDE` -- a default is not an override, and that
        wording would have been false on every ordinary run from 2026-10-05.
        Compare clause 3, where `--tier-a-url` IS an override because its
        default is to read the engine.
      * A COURTESY OF 600 (`--courtesy-seconds 600`, the way back) -> SHUT
        while his quiet is under it, exactly as the clause read from
        2026-10-03 to 2026-10-05. Driven in the tests, because an untested way
        back makes the courtesy deleted rather than waived.
      * A MALFORMED STAMP OR A STAMP AHEAD OF THE CLOCK STILL FAILS THE CLAUSE
        EVEN WHEN THE COURTESY IS 0, because both checks run BEFORE the waiver:
        they are statements about the INSTRUMENT, not about the courtesy, and a
        store whose `ts` column has two shapes is not a store this gate takes
        any verdict from. Noted here because it surprises: waiving the wait
        does not waive the shape control.
    PRINTED AND NOT ACTED ON: the `source` of the latest user turn
    (`schema.sql:50`, one of 'voice', 'web', 'overheard'). An 'overheard' turn
    was not addressed to the robot, but whether that should widen or narrow the
    clause is a design choice and this gate does not make one -- the same
    treatment `DeadlineExceeded` gets in clause 2. `speaker` is not filtered
    either: EVERY `role='user'` turn counts, which is the direction that shuts
    more often.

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

  0  GATE OPEN   -- all five clauses OPEN.
  1  GATE SHUT   -- at least one clause SHUT or FAILED (including a clause
                    that could not be evaluated).
  2  usage, or the gate could not build a bound it trusts.

HOW IT IS INVOKED. It is stdlib-only and needs no venv:

    python3 tools/quiet_gate.py --window-seconds 900 && systemctl --user restart brain

THAT LINE IS COMPLETE AND IT WAIVES CLAUSE 5 BY DEFAULT: since 2026-10-05 the
courtesy default is 0, so the line above measures and PRINTS his quiet and does
not wait on it. No flag has to be added or remembered to get that behaviour,
which is the point of moving the default rather than the call sites. To ASK FOR
the ruled courtesy back, and be held SHUT while his quiet is under ten minutes:

    python3 tools/quiet_gate.py --window-seconds 900 --courtesy-seconds 600

`--window-seconds` is required (trap 4). Everything else has a default that
names the live system EXCEPT Tier A's URL, which is read from the engine (see
clause 3). Exit 0 is OPEN, 1 is SHUT, 2 is usage or an untrustworthy bound.

Written 2026-09-26 as `bench/112/gx10-1/quiet_gate.py`, where it gated one
brain restart (12:14:10Z, all four clauses OPEN); promoted to `tools/` the same
day so that `make lint` covers it (`bench` is in ruff's `extend-exclude`,
`pyproject.toml:107`) and so that its receipts became
`tests/test_quiet_gate.py` -- the last four copies of these clauses were lost
to their benches. The bench receipts it grew from are
`bench/112/gx10-1/quiet_gate_receipts.py` and `quiet_gate_receipts.txt`.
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
from collections.abc import Sequence
from typing import Any

# --------------------------------------------------------------------- names

#: `brain/src/brain/turn/states.py:21-29`, the six members, verbatim.
ALL_STATES = ("PENDING", "STREAMING", "FINAL", "SILENT", "ABORTED", "ERROR")
#: `brain/src/brain/turn/states.py:47`, `TERMINAL`, verbatim.
TERMINAL_STATES = ("FINAL", "SILENT", "ABORTED", "ERROR")
#: Derived, never typed twice: the complement is what clause 1 looks for.
NON_TERMINAL_STATES = tuple(s for s in ALL_STATES if s not in TERMINAL_STATES)

DEFAULT_DB = "/home/ryan/.local/share/hexapod/hexapod.db"
# THERE IS DELIBERATELY NO DEFAULT TIER A URL. See clause 3 in the docstring:
# the port is read from the engine's own argv, and an unreadable argv FAILS the
# clause instead of falling back to a remembered port.
DEFAULT_STT = "ws://192.168.200.2:18801/v1/realtime"
#: TASK 143 ITEM 1: THE BRAIN ASKS THE SAME QUESTION, AND THE DEFINITION IS
#: SHARED WITH IT -- the SPELLING of `probe()`'s rule below, not an import.
#: `brain/src/brain/gateway_voice/answering.py` holds it for the social path's
#: TTS probe, and `tests/rules/test_social_tts_probe.py` drives BOTH over one
#: table of outcomes (200, 401, 404, 500, a connect refusal, a timeout) and
#: asserts the verdicts agree. The arrangement is this file's own standing one
#: ("THE TESTS IMPORT THE WRITER; THE TOOL DOES NOT", and "Nothing under
#: `brain/` may become an import of this file"); the brain module's docstring
#: records why neither import direction was taken.
#: The URL itself is NOT the shared part: the brain reads
#: `BRAIN_VOICE_TTS_URL` for its own, so this default is the gate's.
DEFAULT_TTS = "http://192.168.200.2:8013"
DEFAULT_CONTAINER = "qwen38-flash"
#: The uvicorn/vLLM line that means the routes are being served.
SERVE_PATTERN = "Application startup complete"

#: `brain/src/brain/store/schema.sql:47`, the `turns.role` CHECK, verbatim.
TURN_ROLES = ("user", "assistant", "system")
#: Clause 5 asks about HIS turns. Derived from the tuple above, never retyped.
RYAN_ROLE = TURN_ROLES[0]

#: CLAUSE 5's RULED COURTESY, KEPT AS HISTORY AND NO LONGER THE DEFAULT.
#: A STATED COURTESY, NOT A DERIVED BOUND -- 600 s is the ten-minute lull ruled
#: at `docs/HANDOFF-PLANNING-SESSION.md:6603` (2026-09-18) and restated in
#: CLAUDE.md's 600 s paragraph. It is a judgement about what a brain restart
#: costs Ryan, not a ceiling over a measured span, and it is NOT to be
#: re-derived: the clause's docstring records the one derivation that was
#: attempted (the engine's start-to-serving gap) and why it is the wrong
#: quantity -- a brain restart does not restart the engine.
#: There is deliberately NO table of measurements behind this number.
#: THE NAME CARRIES THE RULING'S DATE on purpose, so that
#: `--courtesy-seconds 600` has one citable source in this file and a reader of
#: the flag can find the ruling without reading the whole docstring. This is
#: the DOCUMENTED WAY BACK to the courtesy and it is held by a test.
COURTESY_SECONDS_RULED_2026_09_18 = 10 * 60

#: CLAUSE 5's DEFAULT: 0, WAIVED. Ryan, 2026-10-03 23:4xZ, after this clause
#: held one arming restart fourteen times over thirteen minutes: "No wait. I've
#: said multiple times nothing needs to consider my interactions before a
#: restart." He authorised this edit in this box's own session on 2026-10-05
#: ~23:3xZ ("make the edit"); the same word stands in
#: `docs/RYAN-DECISIONS.md` decision 42 and in CLAUDE.md.
#: WAIVED IS NOT DELETED. The elapsed since his last turn is still COMPUTED AND
#: PRINTED on every single run, with the instant it was read at, and the
#: clause's instrument checks (malformed stamps, a stamp ahead of this box's
#: clock) still FAIL the gate. 0 means the gate does not WAIT; it does not mean
#: the gate stops LOOKING.
#: WHY HERE AND NOT IN EACH CALLER'S FLAG: "The 600 s is a CLAUSE OF THE GATE,
#: not a rule the worker remembers" (CLAUDE.md). A waiver carried in every call
#: site's argv is a rule the worker must remember, and the first caller that
#: forgets it waits on a courtesy he has declined -- the same failure the
#: clause was written to end. The waiver therefore lives where the clause does.
COURTESY_SECONDS = 0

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


# --------------------------------------------------------------- clause 5

#: ts AND role AND NOTHING ELSE. `turns.text` carries Ryan's words and is never
#: selected, here or anywhere in this file.
CLAUSE5_SQL = (
    "SELECT count(*), max(ts) FROM turns WHERE role = :role"
)

#: THE SHAPE CONTROL, in the same call. `max()` on a TEXT column is
#: lexicographic, so it is only chronological while every row has one shape; a
#: space-form stamp sorts BELOW a `T`-form one and would make `max(ts)` name an
#: EARLIER turn, the elapsed read LARGER than the truth, and this clause OPEN
#: when it should be SHUT. `substr(ts, 11, 1)` is 1-based: position 11 is the
#: `T` in `2026-10-03T01:23:33.020Z`.
CLAUSE5_SHAPE_SQL = (
    "SELECT count(*) FROM turns WHERE role = :role AND ("
    "length(ts) != 24 OR substr(ts, 11, 1) != 'T' OR substr(ts, 24, 1) != 'Z')"
)

#: A DIAGNOSTIC, never a verdict: which channel his latest turn came in on.
#: `schema.sql:50` -- 'voice', 'web' or 'overheard'. An enum, not text.
CLAUSE5_SOURCE_SQL = (
    "SELECT source FROM turns WHERE role = :role ORDER BY ts DESC, id DESC LIMIT 1"
)


def clause5(db: sqlite3.Connection, at: dt.datetime,
            courtesy_seconds: int) -> dict[str, Any]:
    """His quiet, measured against the instant the gate was read.

    `at` is the SAME instant clause 1's window bound was built from, so the
    elapsed and the bound cannot disagree, and it is printed beside the
    duration: a duration without its instant is unverifiable later.

    `courtesy_seconds=0` (THE DEFAULT since 2026-10-05) measures and prints and
    does not wait. The elapsed is computed on the same path either way, so a
    waived run and a held run read the same number.
    """
    # The name must not read "0 s of Ryan's own quiet", which states the
    # MEASUREMENT as zero when it is the COURTESY that is zero.
    name = ("Ryan's own quiet since his last turn -- COURTESY WAIVED (0 s)"
            if courtesy_seconds == 0 else
            f"{courtesy_seconds} s of Ryan's own quiet since his last turn")
    params = {"role": RYAN_ROLE}
    turns, latest = db.execute(CLAUSE5_SQL, params).fetchone()
    malformed = db.execute(CLAUSE5_SHAPE_SQL, params).fetchone()[0] or 0
    out: dict[str, Any] = {
        "name": name,
        "role": RYAN_ROLE,
        "courtesy_seconds": courtesy_seconds,
        "at": _iso_ms(at),
        "user_turns_all_time": turns,
        "last_user_turn_ts": latest,
        "malformed_stamps": malformed,
        "latest_turn_source": None,
        "elapsed_seconds": None,
        "sql": CLAUSE5_SQL,
        "sql_params": params,
        "shape_sql": CLAUSE5_SHAPE_SQL,
    }

    if malformed:
        out["verdict"] = FAILED
        out["reading"] = (
            f"{malformed} of {turns} role='{RYAN_ROLE}' stamps are not the "
            "store's 24-character T...Z shape, so max(ts) may name an EARLIER "
            "turn than the latest and this clause would read open when it "
            "should read shut. No verdict is taken from a column of two shapes."
        )
        return out

    if not turns or latest is None:
        out["verdict"] = OPEN
        out["reading"] = (
            f"no role='{RYAN_ROLE}' turn has ever been written, so there is no "
            "last turn and no courtesy is owed. The instrument ANSWERED; this "
            "is not a clause that could not be evaluated."
        )
        return out

    out["latest_turn_source"] = db.execute(CLAUSE5_SOURCE_SQL, params).fetchone()[0]
    try:
        normalised = normalise_store_ts(latest)
    except ValueError as exc:
        out["verdict"] = FAILED
        out["reading"] = f"the latest turn's stamp is unreadable: {exc}"
        return out
    out["last_user_turn_ts_normalised"] = normalised
    elapsed = (at - dt.datetime.fromisoformat(normalised.replace("Z", "+00:00"))
               ).total_seconds()
    out["elapsed_seconds"] = elapsed

    if elapsed < 0:
        out["verdict"] = FAILED
        out["reading"] = (
            f"his last turn is stamped {-elapsed:.3f} s AHEAD of this box's "
            "clock. Both stamps come from this box, so that is a real "
            "disagreement and not a rounding; it is refused, not clamped."
        )
        return out

    if courtesy_seconds == 0:
        # WORDED TO BE TRUE OF BOTH PATHS. 0 is the DEFAULT since 2026-10-05,
        # so "OPERATOR OVERRIDE" (the old wording, and clause 3's) would be
        # false on every ordinary run: a default is not an override. The two
        # paths are not distinguished because under a default of 0 they carry
        # the same decision -- an operator who wants the courtesy passes a
        # VALUE (`--courtesy-seconds 600`), never a zero.
        out["reading"] = (
            f"COURTESY WAIVED: the courtesy is 0 s, which is this gate's "
            f"DEFAULT (Ryan, 2026-10-03: \"nothing needs to consider my "
            f"interactions before a restart\"). His quiet is {elapsed:.1f} s, "
            f"MEASURED and PRINTED and not waited on. "
            f"--courtesy-seconds {COURTESY_SECONDS_RULED_2026_09_18} asks for "
            f"the ruled courtesy back."
        )
        out["verdict"] = OPEN
        return out

    short = elapsed < courtesy_seconds
    out["verdict"] = SHUT if short else OPEN
    out["reading"] = (
        f"his quiet is {elapsed:.1f} s, "
        f"{'UNDER' if short else 'past'} the {courtesy_seconds} s window"
        + (". A brain restart mutes the robot for longer than he has been "
           "quiet." if short else "")
    )
    return out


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


# ------------------------------------------------- the engine's port, from it

#: One `docker inspect` whose `--format` IS a JSON object, so the result parses
#: in one go: `.Path` is the executable and `.Args` everything after it, which
#: together are the live argv of the process in the container. `.Config.Cmd`
#: is NOT used: it is the argv as the image and the `docker run` line asked
#: for, and a container can be running something else.
INSPECT_ARGV_FORMAT = '{"path": {{json .Path}}, "args": {{json .Args}}}'

#: An address that means "every interface" is probed on loopback, because that
#: is where this box's own consumer (the brain) reaches it.
_EVERY_INTERFACE = {"0.0.0.0": "127.0.0.1", "": "127.0.0.1", "*": "127.0.0.1",
                    "::": "::1"}


class EngineArgvUnreadable(Exception):
    """The engine's argv could not be read, or carries no port.

    Raised, never defaulted: this is the "I could not find it" answer, and it
    is a different answer from "it is not running" (CLAUDE.md, task 99 G.1).
    """


def _last_flag_value(argv: Sequence[str], name: str) -> str | None:
    """The LAST value given for `--name`, in either spelling, or None.

    Both spellings, because both are real: this box's engine is launched with
    `--host 127.0.0.1 --port 18300` and `--port=18300` is the same flag. LAST
    wins, because that is what argparse does with a repeated option, so the
    gate reads the port the engine is actually using.

    A DANGLING `--port` at the end of the argv, or one followed by another
    flag, yields None and erases an earlier value rather than falling back to
    it: the argv is then not something this function understands, and saying
    so is the whole point of it.
    """
    value: str | None = None
    prefix = f"{name}="
    for i, token in enumerate(argv):
        if token == name:
            nxt = argv[i + 1] if i + 1 < len(argv) else None
            value = None if nxt is None or nxt.startswith("-") else nxt
        elif token.startswith(prefix):
            value = token[len(prefix):]
    return value


def tier_a_url_from_argv(argv: Sequence[str]) -> tuple[str, str]:
    """`(url, how it was read)` out of an engine's argv. PURE: a list in.

    Pure on purpose, so its test is a table of CAPTURED argv samples and never
    a call to the live docker -- a test that asks the live box fails on a box
    with no engine, and a gate that fails on the environment trains the push
    past it (CLAUDE.md, the `date.today()` incident).
    """
    tokens = list(argv)
    if not tokens:
        raise EngineArgvUnreadable("the engine's argv is empty")
    port = _last_flag_value(tokens, "--port")
    if port is None:
        raise EngineArgvUnreadable(
            f"no --port in the engine's argv ({len(tokens)} tokens read). "
            "The port is NOT assumed: vLLM's own default is not evidence "
            "about this engine."
        )
    if not port.isdigit() or not (0 < int(port) < 65536):
        raise EngineArgvUnreadable(f"--port is not a port number: {port!r}")
    raw_host = _last_flag_value(tokens, "--host")
    note = ""
    if raw_host is None:
        host, note = "127.0.0.1", "no --host in the argv (it binds every interface)"
    elif raw_host in _EVERY_INTERFACE:
        host = _EVERY_INTERFACE[raw_host]
        note = f"--host {raw_host} is every interface"
    else:
        host = raw_host
    authority = f"[{host}]" if ":" in host else host
    detail = f"--port {port}, --host {raw_host if raw_host is not None else '(absent)'}"
    if note:
        detail += f"; probing {host} because {note}"
    return f"http://{authority}:{port}", detail


def read_engine_argv(container: str, timeout: float) -> tuple[list[str] | None, str]:
    """The container's LIVE argv, from `docker inspect`. `(argv, source)`.

    NEVER `pgrep -f`: it matches the searcher's own command line. NEVER
    `docker exec`, which is refused. The container NAME is the handle, and
    `docker inspect` reads the daemon's own record of what it exec'd.
    """
    source = f"docker inspect {container}"
    try:
        rc, out, err = _docker(["inspect", "--format", INSPECT_ARGV_FORMAT, container],
                               timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"{source}: unavailable ({type(exc).__name__})"
    if rc != 0:
        return None, f"{source}: exit {rc}: {err.strip()[:120]}"
    try:
        payload = json.loads(out.strip() or "{}")
        argv = [str(payload["path"]), *(str(a) for a in payload["args"] or ())]
    except (ValueError, KeyError, TypeError) as exc:
        return None, f"{source}: unparseable inspect output ({type(exc).__name__})"
    return argv, source


def resolve_tier_a(args: argparse.Namespace) -> dict[str, Any]:
    """Where clause 3 will probe, and how that was decided.

    `--tier-a-url` wins and is LABELLED an override. Otherwise the engine's
    own argv decides, and if it cannot be read the answer is None -- which
    clause 3 turns into FAILED, not into a default.
    """
    if args.tier_a_url:
        return {"url": args.tier_a_url, "source": "--tier-a-url (OPERATOR OVERRIDE)",
                "detail": "given on the command line; NOT read from the engine",
                "argv_tokens": None}
    argv, source = read_engine_argv(args.engine_container, args.docker_timeout)
    if argv is None:
        return {"url": None, "source": source,
                "detail": "the engine's argv could not be read", "argv_tokens": None}
    try:
        url, detail = tier_a_url_from_argv(argv)
    except EngineArgvUnreadable as exc:
        return {"url": None, "source": source, "detail": str(exc),
                "argv_tokens": len(argv)}
    return {"url": url, "source": source, "detail": detail, "argv_tokens": len(argv)}


# ------------------------------------------------------------ clauses 3 and 4


def probe(url: str, timeout: float) -> dict[str, Any]:
    """One GET. Answered (any status) vs did not answer, and which.

    THIS FUNCTION IS THE DEFINITION OF "ANSWERING" FOR CLAUSE 4, and
    `brain.gateway_voice.answering.answering` is its copy on the brain side
    (task 143 item 1). The two are held equal by
    `tests/rules/test_social_tts_probe.py`, which drives both; see `DEFAULT_TTS`
    above for why this is a copy and not an import.
    """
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


def clause3(resolved: dict[str, Any], timeout: float) -> dict[str, Any]:
    name = "Tier A answers /v1/models 200 at the port read from its own argv"
    if resolved["url"] is None:
        return {
            "name": name, "verdict": FAILED,
            # NO PORT NUMBER APPEARS IN THIS MESSAGE, not even as an example:
            # a remembered port beside a failed read is how the wrong port gets
            # copied out of a log and into the next probe.
            "reading": f"NO PORT TO PROBE: {resolved['detail']}. A clause that "
                       "cannot be evaluated is not a clause that passed, and no "
                       "port is assumed.",
            "probe": None, "tier_a": resolved,
        }
    url = resolved["url"].rstrip("/") + "/v1/models"
    got = probe(url, timeout)
    if not got["answered"]:
        verdict, why = SHUT, f"DID NOT ANSWER ({got.get('failure')})"
    elif got["status"] == 200:
        verdict, why = OPEN, "answered 200"
    else:
        verdict, why = SHUT, f"ANSWERED {got['status']}, not 200"
    return {
        "name": name,
        "verdict": verdict, "reading": why, "probe": got, "tier_a": resolved,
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
        # `at`, not a second `now()`: the elapsed and the window bound are read
        # from ONE instant, and that instant is printed with the duration.
        c5 = clause5(db, at, args.courtesy_seconds)
    finally:
        db.close()
    c3 = clause3(resolve_tier_a(args), args.http_timeout)
    c4 = clause4(args.stt_url, args.tts_url, args.http_timeout)
    clauses = [c1, c2, c3, c4, c5]
    bounds_ok = all(t["passed"] for t in selftests)
    verdict = OPEN if bounds_ok and all(c["verdict"] == OPEN for c in clauses) else SHUT
    return {
        "at": _iso_ms(at),
        "host_window_bound": bound,
        "window_seconds": args.window_seconds,
        "courtesy_seconds": args.courtesy_seconds,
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
        # HONEST AT 0 BY DEFAULT. "0 = waived" read as a legend for a knob
        # somebody had turned; 0 is now the default, so the line says which
        # state this run is in and how to get the other one.
        f"  courtesy   {result['courtesy_seconds']} s  (clause 5: "
        + ("WAIVED by default -- his quiet is measured and printed, not "
           f"waited on; --courtesy-seconds {COURTESY_SECONDS_RULED_2026_09_18} "
           "asks for the ruled courtesy"
           if result["courtesy_seconds"] == 0 else
           "the quiet owed to Ryan before a restart; 0 waives it and is the "
           "default")
        + ")",
    ]
    for t in result["bound_self_tests"]:
        lines.append(
            f"  bound test {t['label']}: {'PASS' if t['passed'] else 'FAIL'} "
            f"(below={t['probe_below']} equal={t['probe_equal']} above={t['probe_above']}; "
            f"column typeof={t['column_typeof']} len={t['column_length']} "
            f"bound len={t['bound_length']}; max(ts)={t['column_max_ts']})"
        )
    c1, c2, c3, c4, c5 = result["clauses"]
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
        f"            tier A url: {c3['tier_a']['url']}  [{c3['tier_a']['source']}]",
        f"            {c3['tier_a']['detail']}"
        + (f"  ({c3['tier_a']['argv_tokens']} argv tokens)"
           if c3["tier_a"]["argv_tokens"] else ""),
        f"            {c3['probe']['probed'] if c3['probe'] else '(not probed)'}"
        f" -> {c3['reading']}",
        "",
        f"CLAUSE 4  {c4['verdict']:6}  {c4['name']}",
        f"            {c4['stt']['url']} -> {c4['stt']['status']}"
        + ("" if c4["stt"]["answered"] else f" {c4['stt'].get('failure')} NOT ANSWERING"),
        f"            {c4['tts']['url']} -> {c4['tts']['status']}"
        + ("" if c4["tts"]["answered"] else f" {c4['tts'].get('failure')} NOT ANSWERING"),
        "",
        f"CLAUSE 5  {c5['verdict']:6}  {c5['name']}",
        f"            {c5['reading']}",
        # The duration AND the instant it was measured at, always together.
        f"            elapsed {c5['elapsed_seconds']} s  "
        f"(last role='{c5['role']}' turn {c5['last_user_turn_ts']}, "
        f"read at {c5['at']})",
        f"            role='{c5['role']}' turns all-time "
        f"{c5['user_turns_all_time']}, malformed stamps "
        f"{c5['malformed_stamps']}"
        + ("   <-- max(ts) IS NOT CHRONOLOGICAL" if c5["malformed_stamps"] else ""),
        f"            diagnostic (NOT a clause): his latest turn's source is "
        f"{c5['latest_turn_source']!r}",
        f"            SQL: {c5['sql']}",
        f"            params: {c5['sql_params']}",
        "",
        f"GATE {result['verdict']}   (exit {result['exit']})",
    ]
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="quiet_gate.py",
        description="The five-clause quiet gate for gx10-1. Exits non-zero on SHUT.",
    )
    # TRAP 4: REQUIRED, no default, and no empty value.
    p.add_argument("--window-seconds", type=int, required=True,
                   help="clause 1's window, in seconds. REQUIRED; no default, "
                        "because ts >= '' admits every row ever written.")
    # CLAUSE 5. THE DEFAULT IS 0 -- WAIVED -- since 2026-10-05, on Ryan's word.
    # NOT A DERIVED NUMBER in either state: the old comment here claimed the
    # default was "A DERIVED default ... the two start-to-serving measurements
    # it outlasts", which CONTRADICTED the clause's own docstring (that
    # derivation was refuted: a brain restart does not restart the engine).
    # Corrected 2026-10-05 rather than carried forward.
    # 0 measures and prints and does not wait; the ruled courtesy is asked for
    # by VALUE. No negative value: a courtesy cannot be subtracted.
    p.add_argument("--courtesy-seconds", type=int, default=COURTESY_SECONDS,
                   help="clause 5's window: the quiet owed to Ryan since his "
                        f"last turn. Default {COURTESY_SECONDS} -- WAIVED, on "
                        "his standing word; his quiet is still measured and "
                        "printed. Pass "
                        f"{COURTESY_SECONDS_RULED_2026_09_18} for the STATED "
                        "courtesy ruled 2026-09-18 (the ten-minute lull), "
                        "which is not a derived bound either.")
    p.add_argument("--db", default=DEFAULT_DB)
    # NO DEFAULT, deliberately (clause 3): given, it is an OPERATOR OVERRIDE;
    # omitted, the port comes from the engine's own argv, and an argv that
    # cannot be read FAILS the clause rather than falling back to 18300.
    p.add_argument("--tier-a-url", default=None,
                   help="OPERATOR OVERRIDE for clause 3's target. Omit it and "
                        "the gate reads --host and --port from the engine "
                        "container's own live argv, by NAME and never by "
                        "pattern (see the docstring).")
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
    if args.courtesy_seconds < 0:
        p.error("--courtesy-seconds must be zero (waived) or a positive integer")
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
