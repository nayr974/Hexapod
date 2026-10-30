# 307: the cold connection to the speech engine

Box **gx10-1**, 2026-10-29 22:20–23:05Z, worktree `/home/ryan/Repos/hexapod-307`
on `origin/main` 938333fe. Serves `docs/architecture/personality.md`
**section 12 (The body plan)** — speech as expression — and
`docs/rules/turn-latency-invariants.md`, which gains **invariant 21** here.

## 1. Verdict

**The cold connection is real, happens on nearly every turn, and is not the
lag.** Brief 307's two halves were tested separately and come apart:

| the brief's claim | what the measurement says |
|---|---|
| httpx's default `Limits` expires an idle pooled connection | **true, at 5.0 s** — not 300 s, so it fires between ordinary clauses too |
| so every first clause after a pause reopens TCP | **true, and on 28 of 299's 30 turns**, not on the 11 the `first` split named |
| and this is "a third of the first-clause lag" | **refuted**: a cold open costs single-digit ms; 23 of those 28 cold turns spent ≤ 8.5 ms outside the service |
| `keepalive_expiry=None` on the brain's client is the fix | **would change nothing**: the SERVER closes the idle connection too, measured |

So **no keep-alive fix is shipped** (section 5: what one would have to be, and why it is a
bad trade at this price). What ships is the instrument step 1 ordered once the existing
stamps turned out unable to split connect from request: four ARRIVING fields on the clause
row, baseline filed, and a test that pins the mechanism and is seen to fail three ways. The
544.6 ms that motivated the brief is still unexplained and is now measurable rather than
arguable; section 7 names the one candidate left.

## 2. Step 1: read the client, not the theory

**The client.** `httpx 0.28.1`, `httpcore 1.0.9`, read from the live venv
(`httpx/__version__.py` plus an import that printed `httpx.__file__`).
`httpx/_config.py`: `Limits.__init__` takes `keepalive_expiry: float | None =
5.0` and `DEFAULT_LIMITS = Limits(max_connections=100,
max_keepalive_connections=20)` leaves it there. `Qwen3TtsEngine._http`
(symbol, `brain/src/brain/gateway_voice/tts.py`) passes `timeout=` and
`headers=` and **no `limits=`**, so the brain's one persistent TTS client
expires an idle pooled connection after **5.0 s**. Asserted, not narrated:
`test_the_client_carries_httpx_s_own_default_limits` reads it off the pool the
production constructor built.

**5.0 s, not 300 s, is the first correction to the brief**: the 300 s split
describes a conversation block, the pool's boundary is 5 s, and a pause between
two clauses can cross it. Section 3 is re-cut on it.

**Which side closes: both, and the server's close is the binding one.** The TTS
wrapper is FastAPI and `deploy/tts-qwen3-vc/run_server.py` ends at `openai_server.main()` —
upstream's entry point, inside the pinned image. That file is in the repo as
`bench/71/gx10-2/B-openai_server.py.extracted`, whose sha256 `92f9208138d4…cf9a8ae` is
exactly the sha `deploy/tts-qwen3-vc/openai_server-timing.patch` records for
`/app/examples/openai_server.py` inside image `sha256:85d459f30d60…dda44d16`
(faster-qwen3-tts 0.2.6, commit `5ae964a39fadec39141db779f5c5e4768ddd2b22`). Its line 618 is
`uvicorn.run(app, host=args.host, port=args.port)` — **no `timeout_keep_alive` argument** —
so uvicorn's default applies, and `uvicorn.Config.__init__`'s default read in this venv is
**5**.

That is a file read, so it was driven as a measurement too.
`bench/307/connection_probe.py` arm C runs **real uvicorn 0.52.4 with real
defaults** on loopback against a client told `keepalive_expiry=None`, waits 6 s
and sends a second request: `connection.connect_tcp.started` fires, status 200.
**The server closed the idle connection, and httpcore noticed and reopened
cleanly rather than erroring on a stale socket.**

*What this cannot settle:* the container's own uvicorn VERSION is nowhere in the
repo (the 5 is 0.52.4's, read here). One read out of the image on gx10-2 —
`docker create`/`cp`/`rm`, never `exec` — settles it, and cannot change the
verdict: the client's 5.0 s closes every gap over 5 s.

**The stamps cannot split connect from request.** `ClauseMark` carried
`t_request_ms` (re-stamped by `TtsTrace.engine_request` at the adapter's HTTP call) and
`t_engine_first_byte_ms` with nothing between them; the live row's clause keys censused at
24 and none named a connection (`bench/307/l3_split.py`'s second printed line). So the split
was added (section 4), and **the baseline is the absence**: on all 137 `tts_trace` rows from
2026-10-25T23:15Z the four keys are *missing*, not null, so any reading spanning the publish
is cut at the first row that has them.

## 3. Step 2: the control, then the rows

### 3.1 299's control reproduces, exactly, and its label does not

`bench/307/control_299.py` recomputes results 299 section 5 piece (a) from
299's own committed raw. **These are results 299's measurement, gx10-2's.**

```
outside the service   n=30  p50=4.5  p95=134.7  max=544.6     <- 299's figures, to the decimal
over 50 ms: 5 of 30 (544.6, 138.2, 130.4, 77.2, 67.9)
```

Four of the five match 299's text; its fourth is printed there as **78.2** and
recomputes from its own row to **77.2** (`760.9 − 683.677`) — a transcription
slip in 299, not a disagreement about the turn.

**The `first`/`later` split reproduces only under a rule that is not the one
the brief and 299 state in words.** The brief says `first` means "no TTS request
in the previous 300 s". Three candidate pools, same 30 turns, same quantity:

| the 300 s gap is taken against | `first` | `later` |
|---|---|---|
| **his own 30 turns** | **n=11 p95 341.4 max 544.6** | **n=19 p95 14.4 max 67.9** |
| the service's 639 accepted requests | n=4 p95 122.4 max 130.4 | n=26 p95 120.6 max 544.6 |
| the brain client's own 373 clause requests | n=4 (the same 4) | n=26 |

Only the first row is 299's published pair and it reproduces exactly, so
**the control passes and the figure is recovered** — what the brief required
before reading anything new. But the classification is "his previous TURN was over 300 s
ago", not "the service had no request", and on the real pool the ordering **reverses**: the
maximum moves to `later` and the p95 are 122.4 against 120.6. The 341.4 ms `first` p95 is an
artefact of grouping by conversation boundary, not by connection state.

### 3.2 On the mechanism's own bound, the split dies

`bench/307/l3_split.py` builds the pool that decides whether the socket is
warm: **every request the brain's client put on the wire**, later clauses and
the robot's unprompted speech included, stamped `t0_ts +
clauses[].t_request_ms` — all the brain's own clock, so no cross-box arithmetic
happens and the ~3 s skew enters nothing (291's part 1.8, by elimination).
*Completeness control, since a hole invents cold turns:* **135** assistant
turns with `spoken_ms > 0`, **137** `tts_trace` rows, and **0** spoken assistant turns whose
`run_id` has no row. `BRAIN_TTS_TRACE` read `1` on the live child 4168949 at 22:38:58Z.

Re-cut at 5 s — the expiry that exists — on 299's 30 turns, where the
service's own time can be subtracted:

```
gap > 5 s   COLD n=28  p50=4.3  p95=135.5  max=544.6
gap <= 5 s  WARM n= 2  p50=5.2  p95=5.5    max=5.5
```

**28 of 30 turns opened a new connection and 23 of them spent ≤ 8.5 ms outside
the service**; the five that did not are the five over 50 ms. The two genuinely warm
turns read 5.0 and 5.5 ms — inside the cold cluster, not below it. A
1,602.6 s-gap turn cost **2.7 ms**; the 544.6 ms turn had a 36.7 s gap, the
138.2 ms turn 19.3 s. Gap length and the quantity do not move together.

Independently, on loopback with the production default limits (arm B, n=25
interleaved cold/warm): `connect_tcp` p50 **0.249 ms**, cold request p50
0.779 ms against warm 0.375 ms, **cold − warm median 0.404 ms**. The LAN to
gx10-2 adds an RTT, not 100 ms.

### 3.3 His turns since 2026-10-26 05:15:36Z, brain-side

63 turns (`role='user' AND source IN ('voice','web')`, per-source `voice: 63`), 58 with a
timed first clause; **5 excluded by absence of the subject**, not by value: `rc00a45c9bcb1`
and `rd7c6779a399e` (299's own two, no TTS leg), `r253a58b883fe` and `ra69e20e18f68` (no
`tts_trace` row), and `r2c6005d2de5a`, the 18:40:25.984Z phantom turn results 301 names,
whose clause 0 has no first byte. L3 (`t_engine_first_byte_ms − t_request_ms`, first
clause), split on the client's own pool at 300 s:

```
all    n=58 p50=587.5 p95= 984.7 max=1133.3
first  n= 8 p50=595.7 p95= 737.0 max= 760.9
later  n=50 p50=586.5 p95=1004.0 max=1133.3
```

The service's own first chunk is ~576 ms of that (299 section 1), so L3 is a noisy carrier
for a 0.4 ms effect and is quoted for the SPLIT, not the level: `first` is *below* `later`
at p95 here too. Section 7 says what replaces the brief's step 4 target.

## 4. Step 3 and step 1's instrument: what was built

One module, `brain/src/brain/gateway_voice/tts.py`:

* **`ENGINE_TRACE_FIELDS`** — one mapping from httpcore's `trace` event name
  to the attribute it stamps: writer, readers and tests name the keys once.
* **Four ARRIVING fields** on `ClauseMark` and in `as_row`:
  `t_connect_start_ms`, `t_connect_done_ms`, `t_send_headers_ms`,
  `t_response_headers_ms`. The third is written on every request the hook saw,
  which is what makes a `None` connect pair mean **REUSED** and not **not
  measured** — indistinguishable with three fields.
* **`TtsTrace.engine_trace`** (first event wins, unknown ignored) and the
  coroutine `note_engine_trace`, which httpcore's async path requires.
* **`Qwen3TtsEngine.stream`** passes `extensions={"trace": note_engine_trace}`
  **only while a trace is open**, so with `BRAIN_TTS_TRACE` off the call is
  unchanged.

`tests/rules/test_tts_connection_reuse.py`, 5 arms, 0.36 s. The connection
count comes from a stub at httpcore's network boundary swapped into the pool
the *production* client built, so the pool, its expiry arithmetic, the
re-creation path and httpcore's event names are the real ones.

**Seen to fail, three mutations, each run on the restored file and with the
`.pyc` dropped between (file sha256 asserted identical after every restore):**

| mutation | reds |
|---|---|
| **M1** drop `extensions=extensions` from `stream` | the 10 s arm and the reuse arm (2 of 5) |
| **M2** delete one `ENGINE_TRACE_FIELDS` entry | those two plus the field-set arm (3 of 5) |
| **M3** add `limits=httpx.Limits(keepalive_expiry=None)` to the client | the premise arm and the 10 s arm (2 of 5) |

Unmutated control: 5 passed. On the pre-307 file the module does not import
(`ENGINE_TRACE_FIELDS` absent) — a collection error, not an assertion, which is
why M1 is the arm quoted as the reproduction.

**M3 mutates the brief's own fix on purpose**: two arms red the moment someone
sets `keepalive_expiry` without reading section 5.

## 5. The fix, refused, and what one would have to be

`keepalive_expiry=None` alone is inert: arm C shows the server closing the idle connection
at its own 5 s and the client reconnecting regardless. A working keepalive is therefore the
brief's second form — a periodic `GET /health` on the same client at an interval **under 5
s** — and at that interval it is **~21,600 requests a day to buy a measured 0.4 ms of
connect**, on a path whose failure mode is `TtsError` terminating an utterance. Refused as a
bad trade, recorded rather than asked, and M3 pins the refusal so the next reader re-opens
it on purpose. Raising the SERVER's `timeout_keep_alive` is a `deploy/` change on gx10-2's
box, not this brief's.

## 6. Deviations, and six corrections of my own

1. **The gate arm does not use a real socket (brief step 3 says "a stub
   server").** A local server needs an entry in `tests/conftest.py`'s
   `NET_ALLOWLIST`, and `tools/receipt_mode.py` sends any span touching that
   file to **FULL** — a 58-minute engine outage for an allowlist line. The
   real-socket form is arm A: run, 1 → 2 → 2 connections, output committed.
2. **The 10 s gap is driven by shifting the clock httpcore reads for expiry**
   (`httpcore._async.http11.time`), not by sleeping: `make test` pays no 20 s.
3. **My first split was the wrong pool and it looked right.** The 300 s gap
   against the service's 639 accepts gave `first n=4`, written up as a failure
   to reproduce before I checked the third pool, where it reproduced exactly.
   A reproduction I nearly reported as a red was the finding in 3.1.
4. **I began by treating "which side closes" as a file question only.**
   `uvicorn.run(...)` with no argument states a DEFAULT, not the running
   server; arm C drives the same framework and is what the verdict rests on.
5. **The cold-open cost was nearly published as an inference.** "A connect is
   cheap on a LAN" is not a measurement; arm B is, and so is the 2.7 ms turn
   after a 1,602.6 s silence in 299's own data.
6. **The pool's completeness was assumed for one draft**, in the direction that
   flatters the refutation: a missing `tts_trace` row invents a cold turn out of
   a warm one. The control in 3.2 was run because of that.
8. **My wait fired on the wrong event**: aimed at "origin/main changed", it
   reported a landing that was another session's `bench/usage/usage_audit.py`,
   and origin already held two `306`-SUBJECT commits that were planning's. It
   was re-aimed at the content brief 306 names as its code — the origin blob of
   `mind/src/mind/taste.py`, which moved at 23:27:02Z.
9. **Two announcements went to the planning session**, which decision 117 (Ryan,
   origin 472e53eae) then ruled against: a receipt announces to the OTHER BOX
   only. Receipt 2's arming line and push went to gx10-2 alone.
7. **"24 of 28 ≤ 8.5 ms" was 23 of 28**, re-derived from `l3_rows.json` joined
   to `control_299_rows.json` after the figure was written and committed. The
   code commit (`e8932870`, renamed from `410baade` by the union rebase) and its
   message carry the 24; this file and invariant 21 carry the 23 —
   corrected here, not by an amend, which would have voided the running
   receipt.

## 7. What is owed, and what would change these numbers

* **Step 4 is not this file's.** The publish rides tomorrow's planned restart
  after the ~20:40Z +24 h RSS read on brain child 4168949, with 305 and 306.
* **The after-read replaces the brief's target.** `first` p95 against 341.4 ms is
  not a quantity the mechanism predicts. What the new stamps answer, on his next
  day of turns, is the decomposition 299 could only bound: `t_send_headers_ms −
  t_request_ms` (pool acquisition and connect), `t_response_headers_ms −
  t_send_headers_ms` (the service and the wire), and `t_engine_first_byte_ms −
  t_response_headers_ms` (**this process's own read**, after the service has
  answered). The last is the one candidate left for the 544.6 ms — the brain's
  event loop busy between the response arriving and the adapter reading it. The
  reading is cut at the first row carrying the four keys.
* **n.** 58 of his turns carry an L3 and only 30 can have the service's time
  subtracted (it needs gx10-2's `tts.timing` log); a cross-box join of the new
  stamps against that log reads the decomposition on all 58.

## 8. Commands, versions, raw material

```
httpx 0.28.1  httpcore 1.0.9  uvicorn 0.52.4  python 3.12.14  pytest 9.1.1
store read-only: file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro
python bench/307/control_299.py --turns bench/299/turns.json \
    --control bench/299/control-639.json      # -> control_299_rows.json, .txt
python bench/307/l3_split.py --since 2026-10-26T05:15:36Z \
    --json bench/307/l3_rows.json             # -> gap_sweep.txt
python bench/307/connection_probe.py          # -> connection_probe.json
# every arm: the worktree's four src dirs on PYTHONPATH, brain…tts.__file__
# asserted inside it, UV_PROJECT_ENVIRONMENT=<live venv> and UV_NO_SYNC=1
```

`bench/307/` also holds `mutations.txt` (the three runs with their restore
assertions) and both receipts' logs.

## 9. The receipt, and what is on origin

**Receipt 1: LIGHT, green, no outage** — `tools/arm_watcher.sh --task 307 --unit
gates307 --ceiling 2400 -- tools/window_receipt.sh <worktree> ~/bench-archive/307
90 --window-minutes 40`. Classifier's reason line, verbatim: *"LIGHT: no
perception path, no replay-marked test, no shared test infrastructure, and nothing
collected only by test-overlay"*. `RECEIPT end 2026-10-29T22:58:38Z sum-of-exits 0
over 2 gates: lint 0 test 0` on tree `0532a84f…`, HEAD `410baade` (pre-rebase),
**dirty 0 both ends**; 10,906 passed, 16 skipped, 17 deselected, 1 xfailed, the
span's one file 5 passed in its own invocation. LIGHT **stopped nothing**:
`pre-state: running TierA=200`, no guard armed, no window on the engine, grid
CLEAR.

**THE HOLD WAS RULED AGAINST AND RECEIPT 1 DID NOT SURVIVE IT.** The brief had
this code ride tomorrow's batched restart, so it was held; the planning session
then ruled it to origin the same night on the repo's own rule — **origin is not
the live tree**, the pull is the publish, so landing changes nothing
operationally while a held commit's claims stay unverifiable. gx10-2's 306 went
first (`567f669d`; it unblocked more). `task-307` was rebased onto **`7cf2cae2`**
and **RE-RECEIPTED on the union**, because a rebase bringing code voids the
receipt before it: tree `0532a84f`'s green says nothing about a tree holding
their six code paths. **Receipt 2: LIGHT, green** — the classifier's reason line unchanged, `RECEIPT end 2026-10-29T23:47:07Z sum-of-exits 0 over 2 gates: lint 0 test 0` on tree `83e7df3de79e0f32414196d46b6303fa034940d9`, dirty 0 both ends, **10,921 passed**, 16 skipped, 17 deselected, 1 xfailed (15 more tests than receipt 1: gx10-2's 306 arms arrived with the rebase). Pushed on that tree: **`3de152a8` is ON ORIGIN** at 23:47:46Z, base `7cf2cae2`, 17 paths, asserted by `merge-base --is-ancestor` after a fetch. Logs `bench/307/receipt-union.txt`, `test-union.log`, `gates307b.log`.

## 10. PUBLISHED — the step line (2026-10-30T00:02:21Z restart)

**Commit in force: `d50c3ddac317669c853ef8e5e9568d8bc4b40ef4`**; 307's code is
`e8932870` and this file's last section landed at `6445e29e`, both asserted
`git merge-base --is-ancestor <hash> origin/main` = YES after a fetch. Span
from the dead child `0be721b14..d50c3dda`: 30 commits, 5 changed code paths,
of which 307 owns `brain/src/brain/gateway_voice/tts.py` and
`tests/rules/test_tts_connection_reuse.py`.

**Quiet gate run BARE with `$?` captured and branched on**, never in a
pipeline (`gate | grep && restart` tests grep): `python3 tools/quiet_gate.py
--window-seconds 900` → **exit 0, OPEN on all five clauses** at 00:02:01.337Z.
Clause 4 read the engine addresses out of `brain.env` and both answered 401.
`tools/restart_ordered.py` exit 0: brain 00:02:26Z, the store socket
**ANSWERED after 1.109 s** (2 probes), perception 00:02:28Z.

**The children.** `brain.service` MainPID **356585 is the `uv` LAUNCHER**
(`Name: uv`, 11 fds, 3 threads), not the brain; `pgrep -P 356585` resolves the
real child **356588** (`.venv/bin/python3 .venv/bin/brain`), started
00:02:26.827Z from `/proc/356588/stat`, and **every reading here is OF 356588**.
Perception's child **356719** (started 00:02:28.557Z) is confirmed by its own
`tick_started` row at 00:02:31.446Z, `writer='perception.tick'`, 1 row since
its start against the dead child's at 2026-10-29T20:40:05.246Z.

**307 IN FORCE.** `brain/src/brain/gateway_voice/__pycache__/tts.cpython-312.pyc`,
mtime **00:02:26.885Z**, is **NEWER than brain.service's
`ExecMainStartTimestamp`** (00:02:26 UTC) and newer than the child's own
00:02:26.827Z start — it was compiled BY this child — and its pyc header's
embedded source mtime and size equal the source's on disk (1793317774,
113,312 bytes). The five `.pth` files in site-packages were sha256'd before
and after the restart: **count 5 both times, all five digests identical**.
Full table in results 305 section 13.

**307's four new stamps: ABSENT, and the absence is the one this file
predicted.** `t_connect_start_ms`, `t_connect_done_ms`, `t_send_headers_ms`,
`t_response_headers_ms` ride the `tts_trace` ledger row's `clauses[]`
(`TtsTrace.row`, `tts.py:806`; `ClauseMark.as_row`). Censused on the live store
read-only (`?mode=ro`) by `json_extract(json,'$.event')='tts_trace'` — the path
read at the writer, not guessed, the ledger having no `event` column:

- **0 of 3,474** `tts_trace` rows all-time carry any of the four, each key
  counted separately. That is the baseline absence the code comment asserts.
- **0 rows since the brain child started** at 00:02:26.827Z; the newest
  `tts_trace` row of any kind is 2026-10-29T21:36:30.188Z, the dead child's.

**The hook is armed and only his speech is missing.** The stamps fire only
while a trace is open (`tts.py:2256`: `extensions = None if
current_trace.get() is None else {"trace": note_engine_trace}`), i.e. only with
`BRAIN_TTS_TRACE=1`. Read from the running child 356588, that one name and
only that name printed: **`BRAIN_TTS_TRACE=1`**. There are **0 rows in `turns`
since the restart** and his last turn was 2026-10-29T21:34:09.403Z — he has
been quiet 2 h 28 m. **What would produce the first one: a single reply the
robot speaks.** The first `tts_trace` row after 00:02:26.827Z is the
instrument; until it exists the fix is in force and unmeasured, and any reading
that spans this publish is cut at the first row carrying the four keys.

**`stt_source`, the first unit of real work: ABSENT**, same cause and same
carrier family — 0 `turn_marks` rows (`source='gateway'`) since the restart,
newest all-time 2026-10-29T21:36:30.187Z, newest with a non-null `stt_source`
2026-10-29T21:34:09.300Z.

**First minute, COUNTS and never lines**, from the unit's own log file
(`brain.service:570` `StandardOutput=append:`, not the journal, which holds
only 4 systemd lifecycle lines for this window), filtered on a parsed
timestamp and never a string compare: brain 00:02:26.827Z..00:03:26.827Z =
**297 lines, WARNING 5, ERROR 0**, CRITICAL 0 (3 `brain.body.gaze_relay`, 1
`brain.mind_loop`, 1 `brain.boot_probes`). Perception
00:02:28.557Z..00:03:28.557Z = 8 lines, **WARNING 0, ERROR 0**.

**300's knob stays OFF** (no line from Ryan): `BRAIN_MIND_TASTE_VERDICTS`
ABSENT from `/proc/356588/environ`, `/health` lists 20
`mind.jobs.registered` without `mind_taste`.

**Origin, the live tree, and which commit each one is.** Nothing was pushed
for this publish but this step line; the live tree was already at `origin/main`
when the task opened, so there was no pull to take.

- **The commit the running child LOADED: `d50c3ddac317669c853ef8e5e9568d8bc4b40ef4`**
  (on disk from the pull of 2026-10-29T23:58:33Z, the last pull before the
  00:02:26Z restart). That is what the bytecode proof above is about.
- **The commit the live tree READS now: `22dffe5b9bc906c3b0a3919e62e00f82787b8f5b`.**
  Origin moved FOUR times under this one task — `7e2cef0f` (309's results and
  `bench/309/`), `7ed83a44` (309 landed, 310 amended), `bcf8cdb79` (gx10-2's
  306 receipt section, then 308) and `22dffe5b9` (308 landed) — and the live
  tree was pulled forward each time by `git pull --ff-only` and nothing else.
- **The gap between those two is not a pending publish.**
  `git diff --name-only d50c3dda..22dffe5b9 | grep -vE '^(docs/|bench/)'`
  returns exactly four paths: `tools/census.py`, `tools/window_cost.py`,
  `tests/test_census.py`, `tests/test_window_cost.py`. A grep for
  `import census|from census|import window_cost|from window_cost` across
  `brain/src/`, `perception/src/` and `mind/src/` is **EMPTY**, and neither
  unit file names them — so they are tools and tests, **in force at the pull**
  and not at a restart, which is the same ruling 294 already took. 309's and
  310's landings carry **zero** code paths at all. **No second restart was
  taken, and none is owed**: `git diff --name-only d50c3dda..22dffe5b9` over
  the five modules the restart put in force is empty, so they are
  byte-identical and all five pyc headers were re-checked against the sources
  now on disk (match True, five of five). 309's files and `bench/309/` were
  never touched.

**The push waited out a window rather than crossing it.** The record was ready
at 00:11Z, when `tools/push_gate.sh --takes` reported `LIVE WINDOW
refs/push-take/receipt-gx10-2-1793325183` (LIGHT, tree `c9dc6b46`, due
2026-10-30T01:53:03Z). The docs-only route was run anyway to get the gate's own
verdict rather than infer it, and **refused at exit 14** — "the other box's
RECEIPT WINDOW is open" — with my local hold record reading `NO HOLD`, so the
refusal came off origin's ref alone. The refusal text went to gx10-2 by bridge
id. **Not crossed with `--cross-hold`.** One sleeping command waited it out;
the ref went at **00:21:43Z**, before its ceiling and with no done-ref, and
`--takes` then read `TAKES EMPTY` with no newer ref in its place.

**A correction of my own, recorded because it happened.** The first draft of
this step line was appended into gx10-1's **LIVE TREE**, which the live-tree
rule forbids outright. It was caught before any commit: the three files were
reverted by name with `git checkout --`, `git status` confirmed clean, and the
work was redone in the worktree `/home/ryan/b305pub/wt` on branch
`pub/305-306-307-gx10-1`. No commit was ever made in the live tree and nothing
in force was touched, but the edit was made and the rule says never, not
never-with-a-commit.
