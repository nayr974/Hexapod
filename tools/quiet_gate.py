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

    TASK 294: AND THE SERVE LINE IS READ THE WAY THE BRAIN READS THE BOOT --
    A TAIL LADDER WITH THE TIME FILTER APPLIED HERE, NEVER `--since` ALONE.
    `find_serve_line` below carries the whole measurement. The short form:
    on this container every `--since` window after the 2026-10-24T10:00:33Z
    power-cut line returns ZERO entries, so the serve line was UNMEASURED on
    every read, the clause fell back to `StartedAt` 2.8 days earlier, and two
    ERROR runs from the engine's own cold load (16872 and 16874, 2026-10-26
    T05:05:5xZ, 63 s BEFORE that boot's serve line at 05:06:56.590Z) shut the
    gate three times in three days and had to be ruled an exception three
    times. The fallback is still there and is still right when the serve line
    is genuinely absent; what 294 changes is that an absent serve line now
    means the LADDER could not find it either.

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
    18300`, 43 argv tokens, from `docker inspect <engine>`.

CLAUSE 4 -- STT and TTS ANSWERING, one request each, in the same call.
    With the speech box dead (gx10-2 wedged 2026-09-24 16:41Z), Ryan's words
    never reach the brain, no `runs` row is ever created to be in flight or to
    fail, Tier A answers 200, and clauses 1-3 all read OPEN through the whole
    outage (CLAUDE.md, the gate's fourth clause). So:
      * STT's URL is a WEBSOCKET (`ws://…/v1/realtime`). The probe is HTTP at
        the same authority and path, and 426/400/404/401 are ANSWERING.
      * ANY HTTP status is healthy, 404 and 401 included (both read 401 on
        2026-09-26 11:57Z, which is a server answering). Only a connect
        failure, a timeout or a `000` is not answering.
    Read-only GETs at the speech box's endpoints are the whole of this gate's
    contact with that box; nothing else touches it.

    THE TWO ADDRESSES ARE READ, NOT REMEMBERED -- AND AN UNREADABLE ONE FAILS
    THE CLAUSE. Changed 2026-10-08, task 147 Part B.2. Until that day this
    file carried two literals, `ws://192.168.200.2:18801/v1/realtime` and
    `http://192.168.200.2:8013`: gx10-2 on the 200G fabric's /30, which Ryan
    unplugged on 2026-10-07/08 (`docs/tasks/147-lan-not-fabric.md`;
    RYAN-DECISIONS 47 leaves the adapters themselves untouched). Both
    addresses were then unreachable, and a gate that probes an unreachable
    address reads `000` -- INDISTINGUISHABLE from the dead speech box of
    2026-09-24 that this clause was written for. So:
      * `BRAIN_VOICE_STT_URL` and `BRAIN_VOICE_TTS_URL`, the keys THE BRAIN
        ITSELF dials on, are read from the environment first and from
        `$BRAIN_ENV_FILE` (default `~/.config/hexapod/brain.env`) second --
        the SAME RESOLUTION ORDER `deploy/wait-engine.sh:92-99,135-140`
        implements, so the gate and the brain's own readiness barrier can
        never disagree about which address they mean. `resolve_speech_url`
        states the two deviations from that script, one of them this:
      * THERE IS NO DEFAULT AND NO FALLBACK. An absent key, an empty value or
        an unreadable file FAILS clause 4, with the KEY NAMED. This is clause
        3's rule in clause 4's words -- "a wrong-port 000 cannot read as a
        dead engine" -- and the fabric's removal is what paid for it here.
      * `--stt-url` / `--tts-url` remain, each LABELLED an OPERATOR OVERRIDE,
        and the 03:00:07Z restart of 2026-10-08 was taken with them.
      * THE FILE IS FULL OF SECRETS AND ONLY THOSE TWO KEYS ARE READ FROM IT.
        See `read_env_file_key`: the caller names the key, no line of the file
        is ever returned, the `detail` string carries the path, the key name
        and counts only, and a test drives a file holding decoy secrets
        through the entry point and asserts none of them reaches stdout.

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
    UNCHANGED by it (`docker inspect <engine>`, `systemctl --user show
    brain -p ActiveEnterTimestamp`). The engine outlives a brain restart, so
    its boot is not part of what this courtesy covers -- and a margin on a
    bound derived from the wrong quantity is not a margin to widen. The two
    readings are real data about the ENGINE and they now live in
    `docs/results/130-phase-a-arming.md` s5.5, which says there too that they
    are NOT the basis of this clause. Clause 2's own refusal to bound on the
    process start cites its own measurement and does not depend on this one.

    WHAT IS MEASURED, AND THE CLOCK TRAPS IT STEPS AROUND.
      * `SELECT max(ts) FROM turns WHERE role = 'user'
        AND source IN ('voice', 'web')`.
        `brain/src/brain/store/schema.sql` carries the role column's own
        CHECK, `role IN ('user', 'assistant', 'system')` -- grep
        `role          TEXT NOT NULL CHECK`, for the same reason as below --
        and the same file's
        `turns.source` CHECK carries the source column's -- grep
        `source        TEXT CHECK`, which has moved twice and is why no line
        number is given here. So neither name is a guess. WHY THE SOURCE FILTER
        IS THERE AT ALL is THE POPULATION section below, and it is the one
        thing about this clause most likely to be read as a tidy-up: it is not.
        NO TURN TEXT IS READ OR PRINTED: the five queries name `ts`, `role`,
        `source` and `count(*)` and nothing else, because `turns.text` is where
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
      * NO TURN OF HIS AT ALL -> OPEN, with the per-source census printed, so
        that a store holding thirty-one of the robot's rows and none of his
        reads as what it is instead of as an empty table. The instrument
        answered: there is no last turn, so no courtesy is owed. This is NOT "a
        clause that could not be evaluated", which is the FAILED case --
        compare clause 2, where an unreadable serve line is FAILED because the
        INSTRUMENT failed. The distinction is the one between "I could not find
        it" and "it is not there" (CLAUDE.md, task 99 G.1).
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
    THE POPULATION: `role='user' AND source IN ('voice', 'web')`.
    A `role='user'` ROW IS NOT RYAN'S TURN, and reading it as one was a real
    fault in this clause, not an untidiness. The `turns.source` CHECK in
    `schema.sql` carries the column's own domain (quoted verbatim at
    `TURN_SOURCES` here; grep that name rather than a line number, which has
    moved twice); his two channels are SLICED out of it and never retyped, the
    same way `RYAN_ROLE = TURN_ROLES[0]` is.

    WHAT WENT WRONG. Migration 0020 (`turns_source_social`, task 137 E2,
    applied 2026-10-03) gave the social layer `role='user'` rows with
    `source='social'`: the robot's OWN impulses, written where a person's turn
    goes, because the user/assistant pairing is what every reader of the
    history is built on and `role` cannot change without breaking it.
    `brain/src/brain/context/history.py:205-222` calls such a row "THE ONE
    PLACE A WRONG LABEL PUTS THE ROBOT'S WORDS IN RYAN'S MOUTH". This clause
    was the second such place: it reset his quiet timer every time the robot
    talked to itself. Measured on gx10-1's live store on 2026-10-13, the 100
    `role='user'` rows were voice 64, web 1, social 31, NULL 4; at 17:17Z the
    clause read his quiet as 255 s while his last VOICE turn was 71 minutes old
    (16:06:28Z, the four rows since all the robot's), and under
    `--courtesy-seconds 600` that would have held a restart SHUT indefinitely
    on the robot's own activity.

    HISTORY OF THE CHOICE, kept rather than deleted, the way
    `COURTESY_SECONDS_RULED_2026_09_18` keeps the ruled 600. UNTIL 2026-10-13
    THIS PARAGRAPH SAID THE OPPOSITE, AND SAID IT DELIBERATELY: the `source` of
    the latest turn was "PRINTED AND NOT ACTED ON" because "whether that should
    widen or narrow the clause is a design choice and this gate does not make
    one", and `speaker` was not filtered either, because "EVERY `role='user'`
    turn counts, which is the direction that shuts more often". THAT WAS TRUE
    AND IT WAS THE SAFE DIRECTION: more rows resetting his quiet means a
    smaller elapsed and a clause that shuts more often. It was abandoned anyway,
    because the broad set WAS THE WRONG POPULATION -- it counted the robot's own
    speech as his. A SAFE DIRECTION COMPUTED OVER THE WRONG SET IS NOT SAFETY,
    and a margin on a quantity that is not the one wanted is not a margin. The
    old reasoning is recorded here so that the next reader who reaches for "but
    the broad set shuts more often" finds the answer already written down.

    THIS EDIT MOVES THE CLAUSE IN THE OPENING DIRECTION, said plainly because
    nothing else in this gate does: fewer rows now reset his quiet, so the
    elapsed reads LARGER and this clause reads OPEN more often than it did
    before 2026-10-13. With the courtesy WAIVED by default that changes no
    verdict today -- the clause measures and prints and does not wait -- and
    under `--courtesy-seconds 600`, the documented way back, it does.

    RULED (the `hexapod-planning` session, 2026-10-13): his turns are
    `source IN ('voice','web')`; `social` rows are the ROBOT'S; `overheard` is
    a human who is NOT Ryan and is counted SEPARATELY BY NAME, because folding
    it into his bucket would read as him having just spoken and folding it into
    the robot's would be as wrong; and NULL IS NOT LEGACY. That last clause is
    load-bearing and was corrected within the hour it was first written: four
    `role='user'`/`source IS NULL` rows were written by `brain.turn` on
    2026-10-13 itself (00:49:08Z, 01:48:49Z, 03:30:19Z and 15:25:45.803Z), so
    they are not pre-column history, and the predicate is NOT widened to cover
    the uncertainty. `docs/tasks/163-the-unlabelled-robot-turns.md` owns what
    those rows ARE.

    SO THE JOB HERE IS VISIBILITY, NOT CLASSIFICATION. Every `role='user'` row
    is counted BY SOURCE beside the filtered figure, NULL on its OWN NAMED LINE
    (never folded, never rendered as the empty string -- sqlite3's shell draws
    NULL and `''` identically and this project has already shipped a reader
    that could not tell them apart), and BOTH NUMBERS ARE PRINTED WITH THEIR
    DENOMINATOR, so the filtered count cannot be read as the total off a pasted
    receipt. The census CLOSES: its lines sum to `CLAUSE5_TOTAL_SQL`. And every
    value the CHECK admits is classified into exactly one of three named
    buckets (his channels, the robot's own, another human who is not Ryan) by
    `source_bucket()`, with the count of classified values asserted EQUAL to
    the domain's size in `tests/test_quiet_gate.py` -- so when brief 163's
    migration widens the column, that test goes red NAMING the unclassified
    value, and 163 cannot land silently.

    THE SHAPE CONTROL STAYS BROAD, over every `role='user'` row, and that is a
    judgement rather than an oversight. Narrowing it would be defensible now --
    a malformed `social` stamp can no longer corrupt the FILTERED `max(ts)` --
    but a store whose `ts` column has two shapes is not a store this gate takes
    any verdict from, and broad is the shutting direction. The newest-row
    diagnostic stays broad for the opposite reason: it is the line that CAUGHT
    this fault (255 s printed beside `'social'`), and a narrowed version would
    read `'voice'` for ever and see nothing. `speaker` is still not filtered,
    for the reason it never was: `source` is the column the writer uses to say
    which channel a row arrived on, and `speaker` is free text.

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
import os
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
#
# AND THERE IS DELIBERATELY NO DEFAULT STT OR TTS URL EITHER, from 2026-10-08
# (task 147 Part B.2). Until that day this file carried two literal addresses,
# `ws://192.168.200.2:18801/v1/realtime` and `http://192.168.200.2:8013` -- the
# 200G fabric's /30, which Ryan unplugged on 2026-10-07/08. Clause 4 now reads
# the two keys below by NAME from the brain's own env, in the SAME ORDER
# `deploy/wait-engine.sh:92-99,135-140` resolves them, and an address it cannot
# read FAILS the clause (see clause 4 in the docstring above). The reason is
# clause 3's, word for word: a wrong-port -- or wrong-host -- `000` reads
# exactly like a dead service, and on this box that cost hours.
#: CLAUSE 4'S TWO KEYS, BY NAME. These are the keys the BRAIN ITSELF dials on
#: (`brain/src/brain/gateway_voice/config.py:191,226`), which is the whole
#: point: the gate cannot probe one box and clear a restart of a brain that
#: speaks to another.
SPEECH_URL_KEYS = {"STT": "BRAIN_VOICE_STT_URL", "TTS": "BRAIN_VOICE_TTS_URL"}
#: systemd's `EnvironmentFile=` for `deploy/brain.service`, and the same path
#: `deploy/wait-engine.sh:87` and `deploy/speech-arm.sh` resolve. `$BRAIN_ENV_FILE`
#: overrides it there and here.
DEFAULT_BRAIN_ENV_FILE = "~/.config/hexapod/brain.env"
#: TASK 143 ITEM 1: THE BRAIN ASKS THE SAME QUESTION, AND THE DEFINITION IS
#: SHARED WITH IT -- the SPELLING of `probe()`'s rule below, not an import.
#: `brain/src/brain/gateway_voice/answering.py` holds it for the social path's
#: TTS probe, and `tests/rules/test_social_tts_probe.py` drives BOTH over one
#: table of outcomes (200, 401, 404, 500, a connect refusal, a timeout) and
#: asserts the verdicts agree. The arrangement is this file's own standing one
#: ("THE TESTS IMPORT THE WRITER; THE TOOL DOES NOT", and "Nothing under
#: `brain/` may become an import of this file"); the brain module's docstring
#: records why neither import direction was taken.
#: The URL is no longer the gate's own either: both sides now read
#: `BRAIN_VOICE_TTS_URL`, the brain through its config and the gate through
#: `resolve_speech_url` below, so there is nothing left to drift.
#: 399: NO DEFAULT CONTAINER. The engine's name is `BRAIN_ENGINE_CONTAINER` in
#: the brain's env file (`--brain-env-file`), read by `tools/engine_pin.py`, the
#: one tool every script reads the pin through; `--engine-container` is an
#: OPERATOR OVERRIDE. An unreadable or empty pin refuses at `parse_args`.
_ENGINE_PIN_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine_pin.py")


def _engine_pin():
    """`tools/engine_pin.py` as a module, loaded by path from beside this file."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("engine_pin_for_quiet_gate", _ENGINE_PIN_PATH)
    if spec is None or spec.loader is None:      # pragma: no cover
        raise ImportError(_ENGINE_PIN_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
#: The uvicorn/vLLM line that means the routes are being served.
SERVE_PATTERN = "Application startup complete"

#: ========== TASK 294: THE TAIL IS A LADDER, AND THE DEPTHS ARE THE BRAIN'S
#:
#: Copied VERBATIM from `brain/src/brain/engine_boot.py`'s `TAIL_DEPTHS` (288),
#: not imported: this file imports nothing from `brain/` and
#: `tests/test_quiet_gate.py::test_the_gate_imports_nothing_from_brain` pins
#: that. The arrangement for a name both components spell is this file's
#: standing one -- "THE TESTS IMPORT THE WRITER; THE TOOL DOES NOT" -- and
#: `test_294_F` imports that module and asserts the two tuples EQUAL, the same
#: way `tests/rules/test_social_tts_probe.py` holds `probe()` and the brain's
#: TTS probe together (task 143 item 1).
#:
#: WHY A LADDER AND NOT ONE DEEPER NUMBER. Coverage is NOT MONOTONE in the
#: depth on this container, measured here 2026-10-29T02:48:45Z by driving
#: `_read_log_slice` itself against the live Qwen container:
#:
#:   tail   4,000:   4,000 entries  2026-10-29T01:20:24Z..now   0 serve lines
#:   tail   5,000:   5,000 entries  2026-10-29T00:28:53Z..now   0 serve lines
#:   tail  40,000:  40,000 entries  2026-10-28T01:05:54Z..now   0 serve lines
#:   tail 120,000: 120,394 entries  2026-10-25T06:57:01Z..now   6, ONE of them
#:                 in [StartedAt, now]: 2026-10-26T05:06:56.590Z
#:   tail 200,000:  63,722 entries  2026-10-22T17:58:47Z..
#:                 2026-10-24T10:00:33.376Z  4, NONE in [StartedAt, now]
#:
#: The DEEPEST read is BLIND: it lands in the older rotated file and stops at
#: the power-cut instant, 2.03 days before this container's `StartedAt`. So
#: the first rung that FINDS A SERVE LINE wins, never the deepest and never a
#: pool across rungs -- and the window filter below is what keeps the four
#: pre-StartedAt serve lines at depth 200,000 from being read as this engine's.
SERVE_TAIL_DEPTHS: tuple[int, ...] = (5_000, 40_000, 120_000, 200_000)

#: `brain/src/brain/store/schema.sql:47`, the `turns.role` CHECK, verbatim.
TURN_ROLES = ("user", "assistant", "system")
#: Clause 5 asks about HIS turns. Derived from the tuple above, never retyped.
RYAN_ROLE = TURN_ROLES[0]

#: `brain/src/brain/store/schema.sql:66-69`, the `turns.source` CHECK, verbatim
#: and IN THE CHECK'S OWN ORDER, because the buckets below are SLICES of it:
#:     source        TEXT CHECK (source IS NULL OR source IN
#:                       ('voice', 'web', 'overheard', 'social',
#:                        'presence', 'iv_proposal', 'iv_proposal_deliver',
#:                        'inner_life', 'timer')),
#: **THIS QUOTE HAS NOW GONE STALE TWICE, AND IT IS THE CITATION THE WHOLE
#: DESIGN RESTS ON.** It said three values until 2026-10-13, because `social`
#: arrived in migration 0020 (task 137 E2) and the comment was never swept; it
#: said four until 2026-10-14, because task 163's migration 0021 added
#: `presence`, `iv_proposal` and `iv_proposal_deliver` and the TUPLE below was
#: widened in the same edit while this quote was not. Both times the tuple was
#: right and the sentence claiming to quote the schema was wrong -- which is
#: worse than no citation, because a reader checks the comment instead of the
#: file. The line numbers moved too (55-56 -> 63-65) and were re-read here, not
#: adjusted by arithmetic.
#: NULL is a further legal state (`source IS NULL OR ...`) and is deliberately
#: NOT a member of this tuple; see `TURN_SOURCE_UNLABELLED`. Eight values
#: (brief 429's migration 0023 appended `inner_life`), NINE states.
TURN_SOURCES = ("voice", "web", "overheard", "social",
                "presence", "iv_proposal", "iv_proposal_deliver", "inner_life", "timer")

#: THE THREE BUCKETS, SLICED OUT OF THE CHECK ABOVE AND NEVER RETYPED -- the
#: same convention as `RYAN_ROLE`. "A name two components both spell will be
#: spelled two ways", so clause 5's SQL, the per-source census's labels and the
#: domain pin in `tests/test_quiet_gate.py` are all built from these three
#: names and there is no second copy anywhere.
#: A value a later migration APPENDS to the CHECK lands in NO bucket: it reads
#: `UNCLASSIFIED` in this gate's own output and
#: `test_the_turns_source_domain_is_classified_into_exactly_three_buckets` goes
#: red naming it. That is the test's whole purpose.
#: HIS CHANNELS: 'voice' (the Pi) and 'web' (the console).
RYAN_SOURCES = TURN_SOURCES[0:2]
#: ANOTHER HUMAN WHO IS NOT RYAN, and whose turn was not addressed to the
#: robot. Counted BY NAME and never with his: an overheard turn moving his
#: quiet timer reads as him having just spoken when somebody else in the room
#: did.
OVERHEARD_SOURCES = TURN_SOURCES[2:3]
#: THE ROBOT'S OWN IMPULSE, written `role='user'` because it stands where a
#: person's turn goes (`brain/src/brain/context/history.py:205-222`: "THE ONE
#: PLACE A WRONG LABEL PUTS THE ROBOT'S WORDS IN RYAN'S MOUTH").
#: TASK 163 widened this from `[3:4]` to `[3:7]`: `presence`, `iv_proposal` and
#: `iv_proposal_deliver` joined `social` in the CHECK, and all four are the
#: ROBOT'S own turns rather than his. The slice is why that was a one-line
#: change -- an append to the tuple above moves these indices and nothing else,
#: and the failure mode of forgetting it is LOUD (the new names land in no
#: bucket, `source_bucket` returns UNCLASSIFIED and
#: `test_the_turns_source_domain_is_classified_into_exactly_three_buckets` reds
#: naming them), which is exactly what happened: that test went red in gx10-2's
#: 163 receipt and handed over the decision, as its docstring says it exists to.
#: BRIEF 429 widened it to `[3:8]`: `inner_life`, the inner life's pass, is
#: the robot's own turn.
#: BRIEF 535 widened it to `[3:9]`: `timer` (migration 0025), a timer he set
#: firing -- a turn the ROBOT wrote, whatever he asked of it.
ROBOT_SOURCES = TURN_SOURCES[3:9]

#: THE NAME FOR THE FOURTH STATE THE COLUMN ADMITS, so that the census line is
#: NAMED rather than blank. It is not folded into any bucket and not rendered
#: as the empty string: sqlite3's shell draws NULL and `''` identically, and a
#: reader that filtered `IS NULL` over a column of `''` matched nothing for
#: ever (`intent_call.gate`, 2026-09-25).
TURN_SOURCE_UNLABELLED = "(NULL)"

#: THE BUCKET LABELS, as the census prints them. Named constants rather than
#: literals inside the renderer, because the tests assert on them.
RYAN_BUCKET = "HIS"
OVERHEARD_BUCKET = "another human, not Ryan"
ROBOT_BUCKET = "the robot's own"
#: NULL: brief 163 owns what these rows are, and the gate's own output says so,
#: so a reader of a pasted receipt knows the decision is pending rather than
#: taken.
UNLABELLED_BUCKET = "unlabelled -- brief 163 owns what these are"
#: A VALUE THE CHECK HAS GROWN AND NOBODY HAS BUCKETED. The gate says so out
#: loud instead of silently treating it as not-his.
UNCLASSIFIED_BUCKET = "UNCLASSIFIED -- pick a bucket (brief 163)"

#: Which bucket each source belongs to, BUILT FROM THE THREE TUPLES above, so
#: the census's labels cannot disagree with the clause's own predicate.
TURN_SOURCE_BUCKETS = {
    **dict.fromkeys(RYAN_SOURCES, RYAN_BUCKET),
    **dict.fromkeys(OVERHEARD_SOURCES, OVERHEARD_BUCKET),
    **dict.fromkeys(ROBOT_SOURCES, ROBOT_BUCKET),
}


def source_bucket(source: str | None) -> str:
    """WHOSE a `role='user'` row is, by its `source`. A LABEL, never a verdict.

    The clause's verdict comes from the SQL predicate built out of
    `RYAN_SOURCES`; this names every other bucket for the census beside it, so
    that an `overheard` row is visibly another human's and a `social` row is
    visibly the robot's rather than both being "not his".
    """
    if source is None:
        return UNLABELLED_BUCKET
    return TURN_SOURCE_BUCKETS.get(source, UNCLASSIFIED_BUCKET)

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


#: **273 REPAIR 1: AN ABSENT SERVE LINE OVER A SERVING ENGINE BOUNDS ON
#: `StartedAt`, AND THE LINE SAYS SO.**
#:
#: Measured on gx10-1 after the 18:21:18Z power-cut boot: the engine container
#: came back SERVING -- clause 3 OPEN, `/v1/models` 200 at the port read from
#: its own argv, 107 runs since that boot with ONE ERROR -- with NO
#: `Application startup complete` line anywhere after its `StartedAt`. The
#: newest serve line readable at 21:2xZ is 2026-10-24T03:20:52Z, from 270's
#: own restart, and that is BEFORE the hard-down at 10:00Z. So clause 2's
#: SUBJECT WAS ABSENT and the clause reported that as FAILED, which shuts the
#: gate and blocks every restart and every receipt on a box whose engine is
#: demonstrably up.
#:
#: **WHAT THE OLD BRANCH DID AND DID NOT DO, because the difference matters:**
#: it returned FAILED and counted NOTHING -- no window, no rows, no
#: denominator. (It did not fall back to all time: `error_rows_all_time` is
#: computed only on the path below. The all-time pair a reader may have seen
#: beside this, 219 ERROR of 16,634 runs back to 2026-09-06, is the store's own
#: all-time census and was never this clause's window.)
#:
#: **WHY `StartedAt` IS THE RIGHT SECOND BOUND AND NOT A GUESS.** It is read
#: from `docker inspect`, not from the log, so it survives exactly the failure
#: that lost the serve line. A run older than the container's own start cannot
#: be evidence about the process now serving. And it is EARLIER than any true
#: serve line, so the window is strictly WIDER than the one this clause wants:
#: the substitution can only make the clause SHUT more readily, never less --
#: the fail-closed direction.
#:
#: **IT IS GATED ON CLAUSE 3, which is why `read_gate` probes Tier A BEFORE
#: this clause now.** Without a 200 the engine is not known to be serving and
#: an absent serve line is then the honest FAILED it always was: "the engine
#: never came up" and "it came up and the line was lost" are different claims
#: and only one of them licenses a bound.
def clause2(db: sqlite3.Connection, serve: str | None, source: str,
            note: str = "", *, started: str | None = None,
            tier_a_answering: bool = False,
            route: str | None = None) -> dict[str, Any]:
    bound, bound_is = serve, "the engine's own serve line"
    if serve is None and started is not None and tier_a_answering:
        bound = started
        bound_is = "StartedAt (serve line ABSENT)"
    if bound is None:
        return {
            "name": "no engine-side ERROR run since the engine last began serving",
            "verdict": FAILED,
            "reason": f"could not establish the engine's serve line ({note or source})",
            "serve_line": None,
            "serve_line_source": source,
            #: 294: WHICH READ ANSWERED, on the clause itself and not only
            #: inside the note's prose. `None` here is "no read answered",
            #: which is a different claim from `since` or `tail:<n>`.
            "serve_line_route": route,
            "serve_bound": None,
            "serve_bound_is": None,
            "sql": CLAUSE2_SQL,
            "sql_params": None,
        }
    rows = db.execute(CLAUSE2_SQL, {"serve": bound}).fetchall()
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
        #: 294: `since` or `tail:<n>` -- 288's provenance field, on the clause
        #: whose bound it produced.
        "serve_line_route": route,
        "serve_line_note": note,
        #: THE BOUND ACTUALLY USED, beside the serve line that may be absent.
        #: Two fields because they are two claims: `serve_line: None` with
        #: `serve_bound: <StartedAt>` is the state 273 repairs, and a reader
        #: must not have to infer which number the SQL ran with.
        "serve_bound": bound,
        "serve_bound_is": bound_is,
        "sql": CLAUSE2_SQL,
        "sql_params": {"serve": bound},
    }


# --------------------------------------------------------------- clause 5

#: ts AND role AND source AND NOTHING ELSE. `turns.text` carries Ryan's words
#: and is never selected, here or anywhere in this file.
#:
#: THE SOURCE FILTER IS THE 2026-10-13 FIX AND NOT A TIDY-UP: `role='user'` is
#: not the set of his turns (migration 0020's `social` rows are the ROBOT'S own
#: impulses), so this clause used to reset his quiet timer whenever the robot
#: talked to itself. THE POPULATION in the module docstring carries the whole
#: reasoning, the live breakdown it was measured on, and the fact that the
#: narrowing moves the clause in the OPENING direction.
#:
#: THE PREDICATE IS PARAMETERISED, NOT INTERPOLATED, for two reasons. (1) The
#: statement stays ONE string literal with no f-string in it, so
#: `test_no_turn_text_is_selected_anywhere_in_the_gate` can still walk it as a
#: single `ast.Constant` and check every identifier it names against an
#: allowlist; an interpolated `IN ('voice','web')` would split the statement
#: across AST nodes and quietly weaken the guard that keeps his words out of
#: this tool. (2) It is arity-independent: widening `RYAN_SOURCES` changes
#: nothing here, so the SQL and the bucket cannot drift apart.
CLAUSE5_SQL = (
    "SELECT count(*), max(ts) FROM turns WHERE role = :role "
    "AND source IN (SELECT value FROM json_each(:sources))"
)

#: THE DENOMINATOR, BROAD ON PURPOSE: every `role='user'` row, his or not. It is
#: printed beside the filtered count and beside the malformed-stamp count, so
#: neither can be read as a total -- "a figure carries its denominator or it
#: answers a question nobody asked of it".
CLAUSE5_TOTAL_SQL = "SELECT count(*) FROM turns WHERE role = :role"

#: THE PER-SOURCE CENSUS, and a CLOSED one: every `role='user'` row grouped by
#: `source`, COUNTS ONLY, with NULL on its own line. `ORDER BY source IS NULL`
#: puts the unlabelled line LAST rather than first, and nothing folds it into a
#: named channel. Its lines SUM to `CLAUSE5_TOTAL_SQL`, which is what makes it a
#: census rather than a list: a breakdown whose parts do not close against a
#: denominator cannot tell a missing bucket from an empty one.
CLAUSE5_BREAKDOWN_SQL = (
    "SELECT source, count(*) FROM turns WHERE role = :role "
    "GROUP BY source ORDER BY source IS NULL, source"
)

#: THE SHAPE CONTROL, in the same call. `max()` on a TEXT column is
#: lexicographic, so it is only chronological while every row has one shape; a
#: space-form stamp sorts BELOW a `T`-form one and would make `max(ts)` name an
#: EARLIER turn, the elapsed read LARGER than the truth, and this clause OPEN
#: when it should be SHUT. `substr(ts, 11, 1)` is 1-based: position 11 is the
#: `T` in `2026-10-03T01:23:33.020Z`.
#:
#: IT IS DELIBERATELY STILL BROAD -- every `role='user'` row, not just his --
#: and that is a judgement, taken 2026-10-13 when the clause itself narrowed.
#: Narrowing this too would be defensible, because a malformed `social` stamp
#: can no longer corrupt the FILTERED `max(ts)`. It is kept broad because a
#: store whose `ts` column has two shapes is not a store this gate takes any
#: verdict from, and because broad is the SHUTTING direction: the filtered
#: clause already moved one instrument toward opening and this one does not
#: follow it.
CLAUSE5_SHAPE_SQL = (
    "SELECT count(*) FROM turns WHERE role = :role AND ("
    "length(ts) != 24 OR substr(ts, 11, 1) != 'T' OR substr(ts, 24, 1) != 'Z')"
)

#: A DIAGNOSTIC, never a verdict, and DELIBERATELY BROAD: the `source` of the
#: NEWEST `role='user'` row of ANY channel, which the filtered clause above can
#: no longer tell you. THIS IS THE LINE THAT CAUGHT THE FAULT on 2026-10-13 --
#: the clause printed 255 s of quiet and this printed `'social'` beside it -- so
#: a narrowed version would read `'voice'` for ever and see nothing.
#: The domain is the `turns.source` CHECK in `schema.sql` -- SEVEN values and
#: NULL -- carried here as `TURN_SOURCES`, which is the name to grep: this
#: comment said `schema.sql:50` and listed three until 2026-10-13, then
#: `:55-56` and four until 2026-10-14, while the line numbers moved to 63-65.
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
    # HIS population, as DATA: `RYAN_SOURCES` reaches the query through
    # `json_each` rather than through an f-string, so the SQL stays one literal.
    params = {"role": RYAN_ROLE, "sources": json.dumps(list(RYAN_SOURCES))}
    # BROAD, on purpose: the denominator, the census and the shape control are
    # all about EVERY `role='user'` row, his or not.
    broad = {"role": RYAN_ROLE}
    ryan_turns, latest = db.execute(CLAUSE5_SQL, params).fetchone()
    user_turns = db.execute(CLAUSE5_TOTAL_SQL, broad).fetchone()[0] or 0
    by_source = [
        {"source": src,
         "label": TURN_SOURCE_UNLABELLED if src is None else src,
         "bucket": source_bucket(src),
         "turns": n}
        for src, n in db.execute(CLAUSE5_BREAKDOWN_SQL, broad).fetchall()
    ]
    malformed = db.execute(CLAUSE5_SHAPE_SQL, broad).fetchone()[0] or 0
    out: dict[str, Any] = {
        "name": name,
        "role": RYAN_ROLE,
        "ryan_sources": list(RYAN_SOURCES),
        "courtesy_seconds": courtesy_seconds,
        "at": _iso_ms(at),
        # TWO NUMBERS, AND NEITHER IS EVER PUBLISHED ALONE.
        # `ryan_turns_all_time` is this clause's own population;
        # `user_turns_all_time` is every `role='user'` row and is the
        # denominator that it and `malformed_stamps` are both read against.
        "ryan_turns_all_time": ryan_turns,
        "user_turns_all_time": user_turns,
        # THE CLOSED CENSUS: one line per source, NULL named and on its own,
        # and a sum a reader can check against the denominator above.
        "turns_by_source": by_source,
        "turns_by_source_sum": sum(r["turns"] for r in by_source),
        "last_user_turn_ts": latest,
        "malformed_stamps": malformed,
        "latest_turn_source": None,
        "latest_turn_bucket": None,
        "elapsed_seconds": None,
        "sql": CLAUSE5_SQL,
        "sql_params": params,
        "total_sql": CLAUSE5_TOTAL_SQL,
        "breakdown_sql": CLAUSE5_BREAKDOWN_SQL,
        "shape_sql": CLAUSE5_SHAPE_SQL,
    }

    if malformed:
        out["verdict"] = FAILED
        out["reading"] = (
            f"{malformed} of {user_turns} role='{RYAN_ROLE}' stamps are not "
            "the store's 24-character T...Z shape, so max(ts) may name an "
            "EARLIER turn than the latest and this clause would read open when "
            "it should read shut. No verdict is taken from a column of two "
            "shapes."
        )
        return out

    # THE BROAD DIAGNOSTIC, read BEFORE the branch below rather than after it,
    # so that a store holding only the ROBOT'S rows still prints whose they
    # are instead of reading like an empty table. `fetchone()` is None when
    # there is no `role='user'` row at all, which is a different answer from a
    # row whose `source` is NULL.
    newest = db.execute(CLAUSE5_SOURCE_SQL, broad).fetchone()
    out["latest_turn_source"] = newest[0] if newest else None
    out["latest_turn_bucket"] = (
        source_bucket(newest[0]) if newest else f"no role='{RYAN_ROLE}' row")

    if not ryan_turns or latest is None:
        out["verdict"] = OPEN
        out["reading"] = (
            f"no turn of HIS has ever been written: 0 of {user_turns} "
            f"role='{RYAN_ROLE}' rows carry source IN {tuple(RYAN_SOURCES)}, "
            "so there is no last turn and no courtesy is owed (the per-source "
            "census below says whose the other rows are). The instrument "
            "ANSWERED; this is not a clause that could not be evaluated."
        )
        return out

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


def _read_log_slice(args: list[str], timeout: float) -> dict[str, Any]:
    """ONE bounded `docker logs` read, reported with its OWN COVERAGE.

    **THE LINE COUNT AND THE STAMP RANGE, not only the matches (273).** The
    first version collected serve-pattern matches and nothing else, so a slice
    that returned NO LINES AT ALL and a slice that returned thousands with no
    match were the same reading -- the empty instrument, in the one function
    whose answer bounds clause 2. Measured on gx10-1 2026-10-24T21:2xZ, that is
    not hypothetical: `docker logs --since <anything>` on the Qwen container
    returns ZERO entries (rc 0, both streams empty, driven for
    `--since 1h`, `--since 3h` and three spellings of StartedAt) while
    `--tail 4000` returns 4,000 entries spanning 19:34:57Z..21:27:20Z. The
    boot slice below has therefore been contributing NOTHING on this box, and
    the old note said "no serve line in the boot slice or the last N lines" --
    a sentence about a window one of whose halves was never read.

    BOTH STREAMS, because the serve line is uvicorn's and arrives on the
    container's STDERR (measured: all four serve lines in the last 64,000
    entries are on stderr, 503 entries against stdout's 55,062).

    NO LOG LINE IS RETURNED OR PRINTED: only leading TIMESTAMPS leave here.
    """
    try:
        rc, out, err = _docker(args, timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "error": f"docker logs unavailable: {type(exc).__name__}"}
    if rc != 0:
        return {"ok": False, "error": f"docker logs exit {rc}: {err.strip()[:120]}"}
    stamps: list[str] = []
    serves: list[str] = []
    lines = 0
    for line in (out + err).splitlines():
        if not line.strip():
            continue
        lines += 1
        head = line.split(" ", 1)[0]
        try:
            ts = normalise_store_ts(head)
        except ValueError:
            continue
        stamps.append(ts)
        if SERVE_PATTERN in line:
            serves.append(ts)
    return {
        "ok": True, "error": "", "lines": lines, "stamped": len(stamps),
        "oldest": min(stamps) if stamps else None,
        "newest": max(stamps) if stamps else None,
        "serves": serves,
    }


def _stamp_gap_seconds(earlier: str, later: str) -> int:
    """Whole seconds between two normalised store stamps, floor 0."""
    a = dt.datetime.fromisoformat(earlier.replace("Z", "+00:00"))
    b = dt.datetime.fromisoformat(later.replace("Z", "+00:00"))
    return max(0, int((b - a).total_seconds()))


def _as_time(stamp: str) -> dt.datetime:
    """A normalised store stamp as a TIME. 294's window filter is arithmetic.

    "Never use a string compare as a time filter" (CLAUDE.md). The one place
    this file compares stamps as text -- the hole test in `find_serve_line` --
    asserts both operands' LENGTHS equal first and says why; the serve-line
    window filter does not have that guarantee to lean on, because one operand
    comes from a log line and the other from `docker inspect`, so it parses.
    """
    return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def find_serve_line(container: str, scan_seconds: int, tail_lines: int,
                    timeout: float) -> tuple[str | None, str, str, dict[str, Any]]:
    """The engine's own SERVE line, from a source this session may read.

    `docker exec` is REFUSED and stays refused; this never runs it. It reads
    the container's own recorded start time and then bounded slices of its
    output:
      * `--since StartedAt --until StartedAt+scan_seconds`, the boot slice
        (433 KB / 1,894 lines / 15 ms on 2026-09-26, against a 3-day log), and
      * `--tail tail_lines`, a backwards read (929,681 bytes / 4,000 entries
        measured 2026-10-24, reaching back 1.9 h of this engine's log), so a
        serve line from a LATER in-container restart is seen rather than
        assumed away.

    **273: THOSE TWO WINDOWS DO NOT HAVE TO MEET, and when they do not this
    adds ONE wide slice rather than leaving a hole.** The boot window ends at
    `StartedAt + scan_seconds`; the tail window begins wherever
    `tail_lines` entries happen to reach back to, which moves with the
    engine's log RATE. Measured on gx10-1: at 21:2xZ the 4,000-entry tail
    reached back only to 19:34:50Z while the boot window ended at 19:21:18Z --
    a **812 s hole** in which a serve line would have been invisible to both
    reads. So when the tail's own OLDEST STAMP is later than the boot
    window's end, `--since StartedAt` (to now) is read as well.

    **IT IS CONDITIONAL AND NOT UNCONDITIONAL, and that is a decision with a
    number behind it.** One window `StartedAt`..now was the shape asked for;
    on a container up for days it is the WHOLE log -- 231 bytes/entry measured
    (929,681 / 4,000), about 2,200 entries/h from this engine, so ~85 MB after
    a week -- read through the page cache the engine's 26.82 GiB PLE table
    lives in (CLAUDE.md's bulk-read rule). Paying it only when the cheap pair
    leaves a hole costs nothing in the ordinary case and closes the hole in
    every case.

    **294: AND WHEN ALL OF THAT FINDS NOTHING, THE TAIL CLIMBS -- the read
    `brain/src/brain/engine_boot.py` `read_window` makes for the boot, made
    here for the serve line.** 273 said the gate "must SAY SO instead of
    reporting an absence" and it did; what it could not do was go and GET the
    line. The three slices above are the cheap pair plus the hole, and on this
    container they answer: `--since` returns zero entries at any depth of
    history and the 4,000-entry tail reaches back about 1.5 h, while the serve
    line this gate wants was 2.8 DAYS old. So an UNMEASURED serve line became
    the normal reading, the clause fell back to `StartedAt`, and runs 16872
    and 16874 -- the engine's own cold load on 2026-10-26T05:05:5xZ, 63 s
    BEFORE its serve line at 05:06:56.590Z -- shut this gate three times in
    three days and were ruled an exception three times.

    TWO PROPERTIES THE CLIMB HAS AND THE OLD READ DID NOT:

      * **EVERY SERVE STAMP IS FILTERED TO [StartedAt, now] BEFORE IT CAN
        BECOME THE BOUND.** A deep tail lands in the log of PREVIOUS container
        runs: measured here at depth 200,000, FOUR serve lines, every one of
        them BEFORE this container's `StartedAt`, the newest
        2026-10-24T03:20:52Z, 2.03 days too early. Pooled and `max()`ed --
        which is what this function used to do -- that stamp is returned as
        "the engine's own serve line", with no ABSENT label and no fallback,
        and it widens clause 2's window by two days while LOOKING like the
        measurement succeeded. The dropped count is reported, never silently
        swallowed: a serve line that is real but belongs to another boot is a
        reading about the wrong subject.
      * **THE FIRST RUNG THAT FINDS ONE WINS, because coverage is not monotone
        in the depth** (288 section 1.3, re-measured here on the same
        container: depth 200,000 returns 63,722 entries where 120,000 returns
        120,394, and stops at the 2026-10-24T10:00:33Z power-cut instant). A
        rung that FAILS does not abort the ladder either, for 288 section
        2.1's reason: the read that exists for another read's failure must not
        be disabled by its neighbour's.

    THE DEEP RUNGS ARE PAID FOR ONLY WHEN THE CHEAP READS FOUND NO SERVE LINE,
    which is 273's conditional-cost argument unchanged. A LATER serve line --
    an in-container restart, the case the tail exists for -- is NEWER, so a
    shallow rung sees it more readily than a deep one; the ladder is only ever
    reaching for an OLD line, and stopping on the first success cannot miss a
    newer one. Measured cost of the rungs on this container, 2026-10-29
    02:48:45Z: 0.074 s at 5,000, 0.340 s at 40,000, 1.157 s at 120,000,
    0.613 s at 200,000, against a 15 s `--docker-timeout`.

    Returns `(serve, source, note, reading)`. **THE READING CARRIES THE
    DENOMINATOR**: per-slice entry counts and stamp ranges, each slice's serve
    lines split into in-window and pre-`StartedAt`, which ROUTE delivered the
    bound (`since` or `tail:<n>`, 288's provenance field), the hole in
    seconds, and whether a `--since` slice was CONTRADICTED -- a `--since`
    slice that returns zero entries while the tail returned entries inside
    that same window cannot be a true reading of it, which is exactly what
    this box reads today.

    **NO LOG LINE IS RETURNED OR PRINTED, by this or by `_read_log_slice`.**
    Only leading TIMESTAMPS and COUNTS leave either function: an engine's log
    can carry request text, and the coverage this now reports is stamps and
    integers for that reason.
    """
    try:
        rc, out, err = _docker(
            ["inspect", "--format", "{{.State.StartedAt}}", container], timeout
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "docker", f"docker inspect unavailable: {type(exc).__name__}", {}
    if rc != 0:
        return None, "docker", f"docker inspect exit {rc}: {err.strip()[:120]}", {}
    try:
        started = dt.datetime.fromisoformat(
            re.sub(r"(\.\d{6})\d+", r"\1", out.strip()).replace("Z", "+00:00")
        )
    except ValueError as exc:
        return None, "docker", f"unparseable StartedAt: {exc}", {}

    started_iso = _iso_ms(started)
    #: 294: the filter's left edge is the MILLISECOND-truncated StartedAt, not
    #: the nanosecond one, so a serve line stamped inside `StartedAt`'s own
    #: millisecond is kept. Trap 3's safe direction: a bound that moves EARLIER
    #: keeps its own boundary millisecond.
    started_ms = _as_time(started_iso)
    boot_until = _iso_ms(started + dt.timedelta(seconds=scan_seconds))
    reading: dict[str, Any] = {
        "started": started_iso, "boot_window_end": boot_until,
        "slices": [], "hole_seconds": None, "widened": False,
        "since_contradicted": False,
        #: 294's own denominators.
        "tail_depths_read": [tail_lines], "tail_rung_errors": [],
        "serve_lines_before_started": 0, "serve_route": None,
    }
    #: 294: `(stamp, route)`, and ONLY stamps inside [StartedAt, now]. It used
    #: to be a bare list of every serve stamp any slice returned.
    stamps: list[tuple[str, str]] = []

    def _take(what: str, route: str, args: list[str]) -> str:
        """Read one slice into `reading`; returns an error string or ''."""
        got = _read_log_slice(args, timeout)
        if not got["ok"]:
            return str(got["error"])
        inside = [ts for ts in got["serves"] if _as_time(ts) >= started_ms]
        before = len(got["serves"]) - len(inside)
        reading["serve_lines_before_started"] += before
        reading["slices"].append({
            "what": what, "entries": got["lines"], "stamped": got["stamped"],
            "oldest": got["oldest"], "newest": got["newest"],
            "serve_lines": len(got["serves"]),
            #: 294: THREE NUMBERS, NOT ONE. "2 serve lines" over a slice whose
            #: serve lines are all a previous container run's is a true count
            #: and a false reading.
            "serve_lines_in_window": len(inside),
            "serve_lines_before_started": before,
            "route": route,
        })
        stamps.extend((ts, route) for ts in inside)
        return ""

    err_note = _take(
        f"boot StartedAt..+{scan_seconds}s", "since",
        ["logs", "--timestamps", "--since", started_iso, "--until", boot_until, container],
    )
    if err_note:
        return None, "docker", err_note, reading
    err_note = _take(
        f"tail {tail_lines} entries", f"tail:{tail_lines}",
        ["logs", "--timestamps", "--tail", str(tail_lines), container],
    )
    if err_note:
        return None, "docker", err_note, reading

    #: index 1 is the tail slice, appended second by the two `_take` calls above.
    tail = reading["slices"][1]
    #: **STRING COMPARISON IS CHRONOLOGICAL HERE BY CONSTRUCTION, and only
    #: here**: both operands are the SAME 24-character shape, one from
    #: `_iso_ms` and one from `normalise_store_ts`, and the lengths are
    #: asserted equal before they are compared -- "never use a string compare
    #: as a time filter" is about comparing two shapes, which this refuses to
    #: do rather than assuming.
    if tail["oldest"] is not None and len(tail["oldest"]) == len(boot_until) \
            and tail["oldest"] > boot_until:
        reading["hole_seconds"] = _stamp_gap_seconds(boot_until, tail["oldest"])
        err_note = _take(
            "wide StartedAt..now (the hole)", "since",
            ["logs", "--timestamps", "--since", started_iso, container],
        )
        if err_note:
            return None, "docker", err_note, reading
        reading["widened"] = True

    #: ===== 294: THE LADDER, AND IT IS PAID FOR ONLY WHEN THE CHEAP READS
    #: FOUND NOTHING. See the docstring for the measurement; the two things
    #: this loop has to get right are that it STOPS at the first rung that
    #: finds an in-window serve line (coverage is not monotone in the depth, so
    #: a deeper rung can be blind) and that a rung which ERRORS does not take
    #: the rungs after it down with it (288 section 2.1: the primary read's
    #: failure disabled the route that existed for its failure).
    if not stamps:
        for depth in (d for d in SERVE_TAIL_DEPTHS if d > tail_lines):
            reading["tail_depths_read"].append(depth)
            err_note = _take(
                f"tail {depth} entries", f"tail:{depth}",
                ["logs", "--timestamps", "--tail", str(depth), container],
            )
            if err_note:
                reading["tail_rung_errors"].append(f"tail {depth}: {err_note}")
                continue
            if stamps:
                break

    #: **A `--since` SLICE THAT RETURNS NOTHING WHILE THE TAIL RETURNED
    #: ENTRIES INSIDE THE SAME WINDOW IS NOT A READING OF THAT WINDOW.** It is
    #: a superset by construction, so fewer entries is a contradiction and not
    #: a quiet container. Measured on gx10-1 2026-10-24: both `--since` slices
    #: return 0 entries while the tail returns 4,000 inside the same span, and
    #: a deeper `--tail 64000` returns only PRE-CRASH entries (ending
    #: 10:00:33Z, the hard-down at 10:00Z) -- so on this box neither widening
    #: is trustworthy and the gate must SAY SO instead of reporting an
    #: absence. Printed, never silently corrected.
    since_slices = [s for s in reading["slices"] if s["what"].startswith(("boot", "wide"))]
    if tail["entries"] > 0 and tail["newest"] is not None \
            and tail["newest"] > started_iso \
            and all(s["entries"] == 0 for s in since_slices):
        reading["since_contradicted"] = True

    where = "; ".join(
        f"{s['what']}: {s['entries']} entr{'y' if s['entries'] == 1 else 'ies'}"
        + (f" {s['oldest']}..{s['newest']}" if s["oldest"] else "")
        + (f", {s['serve_lines']} serve line(s)" if s["serve_lines"] else "")
        for s in reading["slices"]
    )
    coverage = (
        f"StartedAt {started_iso}; windows read -- {where}"
        + (f"; HOLE {reading['hole_seconds']}s between the boot window's end "
           f"{boot_until} and the tail's oldest entry, so `--since StartedAt`"
           " (to now) was read as well"
           if reading["hole_seconds"] is not None else "")
        + ("; `--since` IS CONTRADICTED on this container (0 entries over a"
           " window the tail read entries inside), so an ABSENT serve line"
           " here is UNMEASURED, not a quiet engine"
           if reading["since_contradicted"] else "")
        #: 294: the dropped set is a NUMBER in the sentence, not an absence.
        #: Four of these at depth 200,000 on this container, all from boots
        #: before the one running -- a reading about the wrong subject, which
        #: is why they are dropped and said rather than pooled.
        + (f"; {reading['serve_lines_before_started']} serve line(s) read were"
           f" stamped BEFORE StartedAt {started_iso}, so they are a PREVIOUS"
           " container run's and are not this engine's serve line"
           if reading["serve_lines_before_started"] else "")
        + (f"; tail rungs read {reading['tail_depths_read']} (294: the ladder"
           " climbs only while no serve line has been found, and stops at the"
           " first rung that finds one -- coverage is NOT monotone in the"
           " depth on this container)"
           if len(reading["tail_depths_read"]) > 1 else "")
        + (f"; rung errors: {'; '.join(reading['tail_rung_errors'])}"
           if reading["tail_rung_errors"] else "")
    )
    if not stamps:
        return (
            None,
            f"docker logs {container}",
            f"no {SERVE_PATTERN!r} line. {coverage}",
            reading,
        )
    #: 294: THE NEWEST IN-WINDOW STAMP, AND THE ROUTE THAT DELIVERED IT. A
    #: strict `>` means a tie goes to the slice read FIRST (`--since` before
    #: the tail), because the cheap read is the primary one and a route
    #: printed beside a stamp has to be the route that actually answered.
    serve, route, best = stamps[0][0], stamps[0][1], _as_time(stamps[0][0])
    for ts, came_by in stamps[1:]:
        at = _as_time(ts)
        if at > best:
            serve, route, best = ts, came_by, at
    reading["serve_route"] = route
    return (
        serve,
        f"docker logs {container}",
        f"{len(stamps)} serve line(s) seen; latest taken, read by {route}. "
        f"{coverage} (process start is NOT the serve line)",
        reading,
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


def default_brain_env_file() -> str:
    """`$BRAIN_ENV_FILE`, else `~/.config/hexapod/brain.env`.

    THE SAME TWO LINES `deploy/wait-engine.sh:87` AND `deploy/speech-arm.sh:80`
    ALREADY ARE, so the gate, the readiness barrier and the arm script cannot
    disagree about which FILE they mean before they even get to a key.
    """
    return os.environ.get("BRAIN_ENV_FILE") or os.path.expanduser(DEFAULT_BRAIN_ENV_FILE)


def _unquote(value: str) -> str:
    """One layer of matching quotes off, exactly `wait-engine.sh:98`'s two seds.

    `EnvironmentFile=` shape: no shell, no interpolation, so this is NOT
    `shlex` and must not become it -- a value is taken as written.
    """
    for q in ('"', "'"):
        if len(value) >= 2 and value.startswith(q) and value.endswith(q):
            return value[1:-1]
    return value


def read_env_file_key(path: str, key: str) -> tuple[str | None, str]:
    """ONE key, BY NAME, out of a systemd `EnvironmentFile=`. `(value, detail)`.

    THE FILE IS FULL OF SECRETS AND THIS FUNCTION IS WHY THAT IS SAFE.
    `~/.config/hexapod/brain.env` is mode 600 and holds `BRAIN_TOKEN`,
    `CONSOLE_TOKEN`, `BRAIN_VOICE_TTS_KEY`, `BRAIN_VOICE_STT_KEY` and
    `BRAIN_TIER_B_KEY` (`deploy/brain.service`, THE ENVIRONMENT FILE). So:
      * the caller names the key; nothing is returned for any other key, and
        no line of the file is returned, ever;
      * `detail` carries the PATH, the KEY NAME and COUNTS and never a value
        -- the one value that leaves this function is the asked-for key's, and
        the asked-for keys are two URLs (`SPEECH_URL_KEYS`);
      * `tests/test_quiet_gate.py` drives a file holding decoy secrets through
        the whole entry point and asserts that none of them reaches stdout.
    It is NEVER `source`d: CLAUDE.md's env-file rule (2026-09-20, a `--api-key
    <hex>` line that bash executed into a transcript and cost a rotation on
    both boxes). A parser that does not execute is the whole requirement.

    THE SHAPE, matching `wait-engine.sh:97` (`sed -n "s/^[[:space:]]*KEY=//p"
    | tail -n 1`): `KEY=value`, optional leading whitespace, LAST ASSIGNMENT
    WINS, no comment stripping (a `#` is not whitespace, so a commented-out
    line cannot match the anchor). An EMPTY value reads as ABSENT, which is
    what `wait-engine.sh:138`'s `[ -n "$service_url" ]` does with it -- and
    where the barrier then falls back to loopback, this clause FAILS.
    """
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError as exc:
        return None, f"{path}: UNREADABLE ({type(exc).__name__})"
    prefix = f"{key}="
    value, hits = None, 0
    for raw in lines:
        stripped = raw.lstrip(" \t")
        if stripped.startswith(prefix):
            hits += 1
            value = _unquote(stripped[len(prefix):])
    if hits == 0:
        return None, f"{path}: no {key}= line in {len(lines)} lines"
    if not value:
        return None, f"{path}: {key}= is EMPTY ({hits} assignment(s))"
    return value, f"{path}: {key}, the last of {hits} assignment(s) in {len(lines)} lines"


def resolve_speech_url(tag: str, override: str | None, env_file: str) -> dict[str, Any]:
    """Where clause 4 will probe ONE of its two endpoints, and how that was decided.

    THE ORDER IS `deploy/wait-engine.sh`'S, DELIBERATELY, SO THE GATE AND THE
    BARRIER CAN NEVER DISAGREE ABOUT WHICH ADDRESS THEY MEAN:
      1. the explicit flag, `--stt-url` / `--tts-url`, LABELLED an override
         (the gate has no equivalent in the barrier; the barrier's operator
         knob is the env, which is item 2);
      2. the key in THIS PROCESS'S ENVIRONMENT, non-empty -- `wait-engine.sh:94-95`.
         Under systemd this is the same thing as the file, because
         `brain.service`'s `EnvironmentFile=` has already put the file's keys
         there;
      3. the key in `$BRAIN_ENV_FILE` (default `~/.config/hexapod/brain.env`)
         -- `wait-engine.sh:96-98`.
    TWO STATED DEVIATIONS FROM THAT SCRIPT, both deliberate:
      * NO STEP 4. `wait-engine.sh:138` falls back to a loopback literal and
        this does not: an unread address FAILS clause 4. The barrier may fall
        back because its failure is LOUD (it waits 600 s and refuses to start);
        the gate's would be SILENT, a `000` from a wrong address reading as a
        dead speech box -- which is the fault this change exists to remove.
      * THE SERVICE URL, NOT THE HEALTH KNOB. `wait-engine.sh:135` prefers
        `BRAIN_VOICE_*_HEALTH_URL` and derives `/health` from the service URL
        only when it is absent, because its question is "is the engine ready".
        Clause 4's question is "can a turn BEGIN", which is about the address
        THE BRAIN DIALS, so it reads the service key and probes it as it
        stands. Nothing on either box sets a health knob today
        (`wait-engine.sh:53-56` says so); if one is ever set to a different
        authority than its service URL, the barrier and this clause will
        legitimately probe different addresses and each will be right.
    """
    key = SPEECH_URL_KEYS[tag]
    if override:
        return {"tag": tag, "key": key, "url": override,
                "source": f"--{tag.lower()}-url (OPERATOR OVERRIDE)",
                "detail": "given on the command line; NOT read from the brain's env"}
    from_env = os.environ.get(key) or ""
    if from_env:
        return {"tag": tag, "key": key, "url": from_env,
                "source": f"${key} (this process's environment)",
                "detail": "the environment wins over the file, as wait-engine.sh:94-95 does"}
    value, detail = read_env_file_key(env_file, key)
    return {"tag": tag, "key": key, "url": value,
            "source": f"{key} in {env_file}", "detail": detail}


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
    `tests/rules/test_social_tts_probe.py`, which drives both; see
    `SPEECH_URL_KEYS` above for why this is a copy and not an import.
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


def clause4(stt_resolved: dict[str, Any], tts_resolved: dict[str, Any],
            timeout: float) -> dict[str, Any]:
    """STT and TTS answering, AT THE ADDRESSES THE BRAIN'S OWN ENV NAMES.

    AN ADDRESS THAT CANNOT BE READ FAILS THE CLAUSE. It does not fall back to
    a remembered address and it does not probe one: clause 3's discipline,
    applied to clause 4 on 2026-10-08 after the fabric came out and the two
    literals this file used to carry became unreachable. The reading NAMES THE
    KEY that could not be read, because "I could not find the address" and
    "the speech box is dead" are different answers (CLAUDE.md, task 99 G.1).
    """
    name = "STT and TTS answering, at the addresses read from the brain's own env"
    unread = [r for r in (stt_resolved, tts_resolved) if not r["url"]]
    if unread:
        return {
            # NO ADDRESS APPEARS IN THIS MESSAGE, not even as an example: a
            # remembered address beside a failed read is how the wrong one
            # gets copied out of a log and into the next probe (clause 3's
            # own comment, and the reason this clause now has no default).
            "name": name, "verdict": FAILED,
            "reading": "NO ADDRESS TO PROBE: " + "; ".join(
                f"{r['tag']} could not read {r['key']} ({r['detail']})" for r in unread
            ) + ". A clause that cannot be evaluated is not a clause that "
                "passed, and no address is assumed.",
            "stt": None, "tts": None,
            "stt_resolved": stt_resolved, "tts_resolved": tts_resolved,
        }
    stt = probe(stt_resolved["url"], timeout)
    tts = probe(tts_resolved["url"], timeout)
    both = stt["answered"] and tts["answered"]
    return {
        "name": name,
        "verdict": OPEN if both else SHUT,
        "reading": " | ".join(
            f"{tag} {p['status']}" + ("" if p["answered"] else f" {p.get('failure')} NOT ANSWERING")
            for tag, p in (("STT", stt), ("TTS", tts))
        ),
        "stt": stt, "tts": tts,
        "stt_resolved": stt_resolved, "tts_resolved": tts_resolved,
    }


# ------------------------------------------------------------------ the gate


def read_gate(args: argparse.Namespace) -> dict[str, Any]:
    at = dt.datetime.now(dt.UTC)
    bound = _iso_ms(at - dt.timedelta(seconds=args.window_seconds))
    #: **CLAUSE 3 IS PROBED BEFORE THE STORE IS OPENED (273), and the ORDER OF
    #: THE PRINTED CLAUSES IS UNCHANGED.** Clause 2 needs to know whether the
    #: engine is answering before it may bound on `StartedAt`, and the only
    #: honest source for that is clause 3's own probe rather than a second
    #: read of the same port. It is lifted out of the `finally` block below so
    #: the store is held open for a shorter time, not longer.
    c3 = clause3(resolve_tier_a(args), args.http_timeout)
    db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True, timeout=args.sqlite_timeout)
    try:
        selftests = [bound_self_test(db, bound, "clause 1 window bound")]
        if args.serve_since is not None:
            serve, source, note = normalise_store_ts(args.serve_since), \
                "--serve-since (OPERATOR OVERRIDE)", "not read from the engine"
            log_reading: dict[str, Any] = {}
        else:
            serve, source, note, log_reading = find_serve_line(
                args.engine_container, args.serve_scan_seconds, args.serve_tail_lines,
                args.docker_timeout,
            )
        c2 = clause2(db, serve, source, note,
                     started=log_reading.get("started"),
                     tier_a_answering=c3["verdict"] == OPEN,
                     route=log_reading.get("serve_route"))
        #: THE BOUND THE CLAUSE ACTUALLY RAN WITH IS THE ONE SELF-TESTED, and
        #: it is labelled with which of the two it is: a self-test naming "the
        #: serve bound" over a StartedAt bound would be a true PASS about a
        #: subject nobody asked about (273).
        if c2.get("serve_bound"):
            selftests.append(bound_self_test(
                db, c2["serve_bound"],
                "clause 2 bound (" + str(c2["serve_bound_is"]) + ")"))
        c1 = clause1(db, bound)
        # `at`, not a second `now()`: the elapsed and the window bound are read
        # from ONE instant, and that instant is printed with the duration.
        c5 = clause5(db, at, args.courtesy_seconds)
    finally:
        db.close()
    c4 = clause4(
        resolve_speech_url("STT", args.stt_url, args.brain_env_file),
        resolve_speech_url("TTS", args.tts_url, args.brain_env_file),
        args.http_timeout,
    )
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
        #: **273: THE LINE SAYS WHICH BOUND IT RAN WITH.** "serve line: None"
        #: beside a count was the one reading a reader could take for a serve
        #: line of zero; `ABSENT (bounded on StartedAt)` is a different claim
        #: about the same number and is spelled as one.
        #: 294: AND WHICH READ ANSWERED, on this line. `since` is docker's own
        #: time filter; `tail:<n>` is the backwards read with the window
        #: applied by the gate -- the route 288 added to the brain's boot read
        #: and the reason an ABSENT serve line below now means the LADDER
        #: could not find it either.
        (f"            serve line: ABSENT (bounded on StartedAt)"
         f"  [{c2['serve_line_source']}]"
         if c2.get("serve_bound") and c2.get("serve_line") is None else
         f"            serve line: {c2['serve_line']}  [{c2['serve_line_source']}]"
         + (f"  read by {c2['serve_line_route']}"
            if c2.get("serve_line_route") else "")),
        *([f"            bound       {c2['serve_bound']}  ({c2['serve_bound_is']};"
           f" clause 3 answered 200, so the engine IS serving and a run older"
           f" than the container cannot be evidence about it)"]
          if c2.get("serve_bound") and c2.get("serve_line") is None else []),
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
        # The SOURCE of each address, on its own line, before its status: a
        # reader of the gate's output can tell an override from the env from
        # the file without reading this file (clause 3's `OPERATOR OVERRIDE`
        # line, for the same reason).
        *[f"            {r['tag']} url: {r['url']}  [{r['source']}]\n"
          f"            {' ' * len(r['tag'])}     {r['detail']}"
          for r in (c4["stt_resolved"], c4["tts_resolved"])],
        *([f"            {c4['reading']}"] if c4["verdict"] == FAILED else
          [f"            {c4['stt']['probed']} -> {c4['stt']['status']}"
           + ("" if c4["stt"]["answered"]
              else f" {c4['stt'].get('failure')} NOT ANSWERING"),
           f"            {c4['tts']['probed']} -> {c4['tts']['status']}"
           + ("" if c4["tts"]["answered"]
              else f" {c4['tts'].get('failure')} NOT ANSWERING")]),
        "",
        f"CLAUSE 5  {c5['verdict']:6}  {c5['name']}",
        f"            {c5['reading']}",
        # The duration AND the instant it was measured at, always together.
        f"            elapsed {c5['elapsed_seconds']} s  "
        f"(HIS last turn {c5['last_user_turn_ts']}, "
        f"read at {c5['at']})",
        # BOTH COUNTS WITH THE SAME DENOMINATOR, so the filtered figure cannot
        # be read as the total off a pasted receipt.
        f"            HIS turns (source IN {tuple(c5['ryan_sources'])}) "
        f"{c5['ryan_turns_all_time']} of {c5['user_turns_all_time']} "
        f"role='{c5['role']}' rows all-time; malformed stamps "
        f"{c5['malformed_stamps']} of {c5['user_turns_all_time']}"
        + ("   <-- max(ts) IS NOT CHRONOLOGICAL" if c5["malformed_stamps"] else ""),
        # THE CLOSED CENSUS, printed in full: NULL is a NAMED line of its own.
        f"            per-source census of all {c5['user_turns_all_time']} "
        f"role='{c5['role']}' rows (lines sum to {c5['turns_by_source_sum']}):",
        *[f"              {r['label']:<10} {r['turns']:>7}   [{r['bucket']}]"
          for r in c5["turns_by_source"]],
        f"            diagnostic (NOT a clause): the NEWEST role='{c5['role']}' "
        f"row of ANY source is {c5['latest_turn_source']!r} "
        f"[{c5['latest_turn_bucket']}]",
        f"            SQL: {c5['sql']}",
        f"            params: {c5['sql_params']}",
        f"            denominator SQL: {c5['total_sql']}",
        f"            census SQL: {c5['breakdown_sql']}",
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
    # NO DEFAULT EITHER, from 2026-10-08 (task 147 Part B.2), and for clause
    # 3's reason: given, each is an OPERATOR OVERRIDE; omitted, the address
    # comes from the brain's own env (`BRAIN_VOICE_STT_URL` /
    # `BRAIN_VOICE_TTS_URL`, the environment first and `--brain-env-file`
    # second), and an address that cannot be read FAILS clause 4 rather than
    # falling back to the fabric literals this file used to carry.
    p.add_argument("--stt-url", default=None,
                   help="OPERATOR OVERRIDE for clause 4's STT target. Omit it "
                        "and the gate reads BRAIN_VOICE_STT_URL from the "
                        "brain's own env, as deploy/wait-engine.sh does.")
    p.add_argument("--tts-url", default=None,
                   help="OPERATOR OVERRIDE for clause 4's TTS target. Omit it "
                        "and the gate reads BRAIN_VOICE_TTS_URL from the "
                        "brain's own env, as deploy/wait-engine.sh does.")
    p.add_argument("--brain-env-file", default=default_brain_env_file(),
                   help="the EnvironmentFile= clause 4's two keys are read "
                        "from when they are not in the environment. Defaults "
                        "to $BRAIN_ENV_FILE, else "
                        f"{DEFAULT_BRAIN_ENV_FILE}. ONLY those two keys are "
                        "read from it and no other key's value can reach this "
                        "tool's output; the file holds secrets.")
    p.add_argument("--engine-container", default=None,
                   help="OPERATOR OVERRIDE. Omit it and the name is BRAIN_ENGINE_CONTAINER "
                        "from --brain-env-file (tools/engine_pin.py); no name is assumed.")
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
    if not args.engine_container:
        try:
            pin = _engine_pin()
        except (OSError, ImportError) as exc:
            p.error(f"the engine pin cannot be read: {_ENGINE_PIN_PATH} did not load "
                    f"({type(exc).__name__}); no engine name is assumed (399)")
        outcome, name, detail = pin.read_pin(args.brain_env_file)
        if outcome != pin.OK:
            p.error(f"BRAIN_ENGINE_CONTAINER: {detail}; no engine name is assumed (399). "
                    "Set the pin or pass --engine-container")
        args.engine_container = name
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
