# Task 14: mind slice 1, the affect engines and the inner voice

Results for `docs/tasks/14-mind-slice-1-affect-and-inner-voice.md`. Raw output,
scripts and logs under `bench/14/`.

## Part A: the library

*Not written by this pass.*

## Part B: the self block

*Not written by this pass.*

## Part C: the inner-voice loop

*Not written by this pass.*

## Part D: the yield rule and preempt, made real

*Not written by this pass.*

## Part E: the history ceiling

**The question, verbatim.** "The task 13 addendum found first-token time grows
with cached prefix size. Ten harness turns each at history ceilings of two,
four, six and eight blocks, same inputs, after enough turns to fill the region:
post-gate first-token time and cached tokens per arm. Set the default ceiling
to the largest value whose first-token cost is under 0.5 s over the no-history
baseline, and record the curve in the results and in 6.1's history bullet."

**The answer in one paragraph.** The ceiling is a much weaker latency lever
than the addendum's numbers implied, and the thing it was suspected of is not
what costs the time. A *cached* block of history costs **15-50 ms** of
first-token time (six paired contrasts, below). What costs the second is the
**one block of region the append-only design re-reads on every turn** — the
block the transcript is growing into, plus the filler behind it — and that is
paid at **every** ceiling, two included. So no history-on ceiling is within
0.5 s of the no-history baseline: the cheapest region that remembers anything
is already **+914 ms**. The bar was therefore applied to what the knob actually
controls — cost over that cheapest region — and **the default ceiling is now
four blocks** (`BRAIN_HISTORY_MAX_BLOCKS=4`), the largest value inside +0.5 s
of the two-block arm (+492 ms measured, +92 ms like for like). Four is also the
value `39b4bc3` set in the plan pending this measurement, so the plan text does
not move; the reason under it does.

### E.1 Where, when, and on what

| | |
|---|---|
| box | `gx10-1`, 2026-09-06 **21:18-22:0x UTC** |
| HEAD | `4c01dc9` "Mind rules extracted; 6.4 corrected; task 14 brief" |
| working tree | this pass edits three files (E.9); another session's task 14 Part A work (`mind/`, migration 0007, `schema.sql`, `docs/contracts/store.md`) appeared in the tree while this ran and is not this pass's |
| kernel / OS | `Linux 6.17.0-1032-nvidia aarch64`, Ubuntu 24.04.4 LTS |
| GPU / driver / CUDA | NVIDIA GB10, `580.173.02`, CUDA 13.0 V13.0.88 |
| uv / python | `uv 0.12.9`, Python 3.12.14 (never the system python) |
| Tier A | `tier-a` = `unsloth/Qwen3.8-27B-NVFP4`, `max_model_len` 65,536, block 1,568 (`/health.prefix_block`, source `metrics`), unit `tier-a-vllm` **MainPID 2306 since 05:51:50Z, not restarted in this pass** |
| the other three engine units | `tier-b-vllm` 42210, `tts-qwen3-vc` 202095, `stt-nemo-speech` 43533, all on their pre-task starts, **none restarted** |
| versions file | `bench/14/partE/00-versions.txt` |

Everything below is `brain.service` only. Seven restarts, one per arm plus the
closing one, each recorded in E.3.

### E.2 The design of the arms, and why it is the design

**The harness is `bench/13/history/measure.py`'s ten turns**, unchanged, and
identical for all six arms. `bench/10/inputs.tsv` is task 10's ten *WAV files*
for the spoken path, not text, so it cannot be the input to a text harness;
the ten in `measure.py` are the ones task 13 Part E and its addendum measured
the history on, and six of them cannot be answered without an earlier turn.

**Post-gate first-token time is read twice, and the difference matters.**

* `request1_ttft_ms` — the **first** Tier A request's own first token, from the
  `model_gateway` ledger. This is the prefill the question is about, and it is
  what the curve is read on.
* `runs.ttft_ms` — the run's first token, which starts after `GateStack.decide`
  has returned (`docs/results/13-addendum.md`: "`runs.ttft_ms` never contains
  the floor classifier") but belongs to whichever request first emitted text.
  On a turn that called a tool it therefore carries the *second* request's
  first token plus the tool's wall time. Both columns are reported; they agree
  to within 20 ms on every single-request turn.

**Single-request turns, confirmed.** `RunEngine._stream_once` takes the paced
or hold path only when `self._progress_for(run.session_id)` returns a
`SpeechProgress` — "a session with no `SpeechProgress` attached has no speaker
to pace against ... a text-only `/robot` turn". These are text turns on a probe
session, so `first_clause_hold` never engages and a turn is one request unless
the model calls a tool. Measured: **51 of the 60 measured turns made exactly
one request**, and every arm's steady rows are single-request.

**Nothing reached the robot.** Every turn of this pass went to
`ws://127.0.0.1:18792/robot?session=<arm>` on a session that is not `reachy`;
the Pi is registered on `reachy`, saw no frame of any of it, and nothing was
spoken. No `mic_feed`, no robot action, no tier/TTS/STT unit touched.

**One session per arm, primed to the ceiling.** A ceiling costs nothing until
the region is at it, so each arm has its own session (`ceiling-2` …
`ceiling-8`) built fresh inside that arm's process by
`bench/14/partE/prime.py`, which sends ~1,000-character user lines asking for a
one-word answer (≈250 tokens of transcript an exchange, a fraction of a second
of decode) until `/health.history` for **that** session reports
`blocks == ceiling` **and** `dropped > 0` — the region full at its ceiling with
at least one drop-oldest behind it, which is the state the ceiling rule
describes. `/health.history` reports `BRAIN_SESSION_ID`'s region at the top
level and every other session under `others`; both scripts read the probe's own
entry through `measure.region_of` (task 13's defect D-E5, already fixed there).

**The baseline is `BRAIN_HISTORY=0`.** A ceiling of 0 is not expressible:
`SessionHistory.__init__` and `Config.from_env` both clamp with `max(1, ...)`,
and a ceiling of **1** is degenerate rather than small — `drop_to_ceiling`'s
budget is `(max_blocks - 1) * block * 0.75 - head_words`, which at
`max_blocks=1` is negative, so the first ceiling reseal would drop the entire
transcript and seal a block of pure filler. So the smallest ceiling that
remembers anything is two, and the no-history baseline is the knob's `0`,
measured on the same ten inputs on its own session. It was run **first and
again last** to bound drift.

**Everything else held identical between arms**: `BRAIN_DECODE_PACING=first_clause_hold`
(request 1 40 tokens, abort on, hold 4.0 s, release `event`), gates
`presence/rest/floor = shadow`, silence hold on, 7 tools in 4 core families,
base prefix 15,680 tokens on a 1,568-token block, `BRAIN_HISTORY_RESEAL_MIN_S`
unset (30 s). The only two lines that moved between arms are `BRAIN_HISTORY`
and `BRAIN_HISTORY_MAX_BLOCKS`.

### E.3 The restarts, and the schema version at each

`bench/14/partE/set_history_and_restart.sh` is `bench/11/partF/set_knob_and_restart.sh`'s
mechanism extended to the two history knobs: `sed -i` on the `^BRAIN_HISTORY=`
and `^BRAIN_HISTORY_MAX_BLOCKS=` lines alone, appended if absent, and **no other
line of the 600-mode env file is read, written or printed**. Both keys were
absent before this task (`bench/14/partE/01-env-before.txt`, 101 lines, mode
600, owner `ryan`), so the first arm appended them and the file has been **103
lines** ever since; nothing else in it changed.

| # | arm | issued (UTC) | MainPID | `schema_version` | `/health` ok after | the startup warm |
|---|---|---|---|---|---|---|
| 1 | baseline, history off | 21:23:55Z | 1203333 | 6 | 1 s | 295 ms, prompt 15,887, cached 15,680 |
| 2 | ceiling 2 | 21:28:31Z | 1204381 | 6 | 4 s | 2,116 ms, prompt 30,190, cached 28,224 |
| 3 | ceiling 4 | 21:36:16Z | 1205961 | 6 | 3 s | 1,574 ms, prompt 30,620, cached 29,792 |
| 4 | ceiling 6 | 21:41:00Z | 1207309 | **7** | 2 s | 1,089 ms, prompt 30,620, cached 29,792 |
| 5 | ceiling 8 | 21:45:31Z | 1208412 | 7 | 2 s | 1,076 ms, prompt 30,665, cached 29,792 |
| 6 | baseline repeat | 21:52:01Z | 1218711 | 7 | 2 s | 387 ms, prompt 15,887, cached 15,680 |
| 7 | **the closing restart, ceiling 4** | 21:57:26Z | **1248548** | 7 | 2 s | 936 ms, prompt 30,665, cached 29,792 |

Each restart loads the working tree, which two other sessions were editing
(`brain/src/brain/context/`, `app.py`, `scheduler/`, `prompts/`, `mind/`)
while this ran. All seven starts came up `ok` in 1-4 s with the same seven
tools and the same aligned prefix, so no half-written file was ever loaded;
`uv run python -c "import brain.app"` was added as the pre-restart guard on the
coordinator's instruction after the closing restart and is recorded passing at
22:00:56Z in `bench/14/partE/21-final-state.txt`. No file of theirs was
touched by this pass.

**`schema_version` went 6 → 7 at restart 4, 21:41:00Z.** Another session put
`brain/src/brain/store/migrations/0007_ledger_mind_sources.sql` in the tree
while this pass was running and this restart applied it, exactly as the brief
anticipated. Nothing in this measurement depends on the store schema; the arms
either side of it are the baseline pair, whose p50s differ by 2 ms (E.5), so
the migration did not move the instrument. `NRestarts=0` throughout (systemd
counts only unclean restarts). Records: `bench/14/partE/<arm>/00-restart.txt`
and `bench/14/partE/20-final-restart.txt`.

### E.4 What the priming cost

`bench/14/partE/<arm>/01-priming.{txt,json}`. "Own reseals" counts only the
arm session's; the ceiling reseal that fills the region is the last of them.

| arm | priming turns | wall | own reseals | `/tokenize` align | re-warm | region at the end |
|---|---|---|---|---|---|---|
| baseline | 3 (warm-up only; no region to fill) | 4.5 s | 0 | — | — | none, `enabled: false` |
| ceiling 2 | 44 | 95.1 s | 2 | 491 ms | 3,915 ms | 2 blocks, 71 lines dropped, 15 lines held |
| ceiling 4 | 45 | 96.4 s | 1 recorded (a second landed between polls) | 194 ms | 2,083 ms | 4 blocks, 51 dropped, 37 held |
| ceiling 6 | 56 | 135.7 s | 3 | 790 ms | 9,481 ms | 6 blocks, 47 dropped, 63 held |
| ceiling 8 | 72 | 163.5 s | 3 recorded + the ceiling reseal in flight at the last poll | 656 ms | 5,152 ms | 8 blocks, 55 dropped, 87 held |
| baseline repeat | 3 | 4.5 s | 0 | — | — | none |

Per reseal that is **171-314 ms** of `/tokenize` alignment off the event loop
and **1.5-8.4 s** of re-warm — the same range task 13 E.13.5 measured, and the
re-warm is still the expensive half. Two shapes are worth naming because they
are properties of the code and not of this measurement:

1. **The first seal of a process ignores the ceiling.** `SessionHistory.seal`
   computes `want = sealed_blocks + 1` and only calls `drop_to_ceiling` when
   `want > max_blocks`; on a first seal `want` is 1, and the number of blocks
   that comes back is whatever the aligned text needed. Every arm's first seal
   therefore landed at **five blocks** (the transcript accumulated during the
   30 s reseal throttle), above the ceiling for the two- and four-block arms,
   and the *next* reseal is what dropped to it. Same shape on the robot's own
   session at every restart (E.8).
2. **A "grew" reseal can also overshoot.** `blocks` is read back from the
   alignment rather than clamped to `want`, so ceiling 8's third reseal went
   7 → **9** blocks in one step; the reseal after it dropped 55 lines and
   sealed at 8. The ten measured turns of that arm ran at 8 blocks, sealed,
   as intended.

### E.5 The curve

`bench/14/partE/curve.csv`, `per-turn.csv`, `10-curve.txt`; per-arm raw in
`bench/14/partE/<arm>/03-ten-turns.{txt,json}`. Ten turns per arm, the same ten
inputs, region full at the ceiling for every history-on arm.

| arm | ceiling | cached (p50) | uncached (p50) | prompt (p50) | **request-1 TTFT p50** | p90 | `runs.ttft_ms` p50 | cost over baseline |
|---|---|---|---|---|---|---|---|---|
| baseline, history off | — | 15,680 | 222 | 15,902 | **213 ms** | 220 ms | 238 ms | — |
| ceiling 2 | 2 | 17,248 | 1,949 | 19,197 | **1,127 ms** | 1,160 ms | 1,146 ms | **+914 ms** |
| ceiling 4 | 4 | 19,600 | 2,732 | 22,330 | **1,619 ms** | 2,320 ms | 1,632 ms | **+1,406 ms** |
| ceiling 6 | 6 | 21,952 | 3,652 | 25,691 | **2,202 ms** | 2,369 ms | 2,232 ms | **+1,989 ms** |
| ceiling 8 | 8 | 25,088 | 3,674 | 28,762 | **2,331 ms** | 2,941 ms | 2,342 ms | **+2,118 ms** |
| baseline repeat, 34 min later | — | 15,680 | 222 | 15,902 | **215 ms** | 221 ms | 231 ms | +3 ms |

**Drift is 2 ms over the 34 minutes and six restarts that separate the two
baselines** (213 → 215 ms p50, 220 → 221 ms p90), so the arms are comparable
and the migration between them changed nothing measurable.

The Tier A prefix-cache hit rate over each arm's ten turns, from `/metrics`
(`vllm:prefix_cache_hits_total` / `vllm:prefix_cache_queries_total`, in
tokens, differenced across the arm): baseline **97.0 %**, ceiling 2 **91.2 %**,
ceiling 4 **89.4 %**, ceiling 6 **89.2 %**, ceiling 8 **85.1 %**, baseline
repeat **98.0 %**. The fall with the ceiling is the same fact the `uncached`
column is: a bigger region means more tokens re-read per turn, not a worse
cache.

### E.6 What the curve is actually made of

The p50 column above is **not** a clean function of cached tokens, and reading
it as one would put the whole of the history's cost on the ceiling. Two
regimes appear *inside* every history-on arm, because the region's growth point
moves: the block the transcript is growing into — and every byte after it,
filler included, since appending a line spends the padding down — differs from
anything the engine has cached, so it is re-read. When the growth point is one
block from the end of the region `cached` is high and `uncached` is ~1 block;
one reseal later it is two blocks from the end and `uncached` is ~2 blocks.
An arm's ten turns can straddle both, and its p50 depends on the mix.

Grouped by the value of `cached` each turn actually got:

| arm | cached | n | uncached (mean) | request-1 TTFT (median) |
|---|---|---|---|---|
| baseline | 15,680 | 9 | 220 | 213 ms |
| baseline repeat | 15,680 | 9 | 222 | 215 ms |
| ceiling 8, the turn right after a drop-oldest | 15,680 | 1 | **13,829** | **8,240 ms** |
| ceiling 2 | 17,248 | 9 | 1,950 | 1,127 ms |
| ceiling 4 | 18,816 | 5 | 3,447 | 2,019 ms |
| ceiling 4 | 20,384 | 5 | 2,000 | 1,219 ms |
| ceiling 6 | 21,952 | 6 | 3,693 | 2,238 ms |
| ceiling 6 | 23,520 | 4 | 2,234 | 1,391 ms |
| ceiling 8 | 25,088 | 9 | 3,680 | 2,330 ms |

A least-squares fit over all 57 request-1 points,
`ttft ≈ a + b·uncached + c·cached`, gives **a = 18.7 ms, b = 0.609 ms per
uncached token, c = 0.0037 ms per cached token, R² = 0.911**. `b` is task 03's
uncached-token cost measured again from the other end; `c` is not well
identified by that fit, because with the 13.8k-token point removed `cached` and
`uncached` move in opposite directions by exactly one block within each arm and
the regression turns collinear (it then reports a *negative* `c`, which is an
artefact and is printed in `10-curve.txt` with that warning).

**So the cached coefficient is estimated from pairs of arms measured at the
same uncached load**, where only the region's sealed size differs
(`b·Δuncached` removes the small residual):

| pair | Δcached | Δuncached | Δ TTFT | ms per cached block |
|---|---|---|---|---|
| ceiling 2 @17,248 → ceiling 4 @20,384 | +3,136 | +50 | +92 ms | **31 ms** |
| ceiling 2 @17,248 → ceiling 6 @23,520 | +6,272 | +283 | +265 ms | **23 ms** |
| ceiling 4 @18,816 → ceiling 6 @21,952 | +3,136 | +245 | +220 ms | **35 ms** |
| ceiling 4 @18,816 → ceiling 8 @25,088 | +6,272 | +232 | +312 ms | **43 ms** |
| ceiling 4 @20,384 → ceiling 6 @23,520 | +3,136 | +233 | +173 ms | **15 ms** |
| ceiling 6 @21,952 → ceiling 8 @25,088 | +3,136 | −13 | +92 ms | **50 ms** |

**15-50 ms per cached block, 0.010-0.032 ms per cached token.** The top of that
range is exactly the addendum's own number (0.032 ms/token: 15,680 → 28,224
cached for 370 → 770 ms), so the two measurements agree; what this one adds is
that the *rest* of the addendum's second was never the cached tokens. Eight
blocks of cached history is **120-400 ms**, not two seconds.

**Where the two seconds go.** From the baseline to ceiling 2: cached +1,568
(≈+50 ms) and uncached +1,727 (≈+1,050 ms at b). That +1,727 is the region's
own changing block plus the filler behind it, and it is paid at **any**
ceiling ≥ 2 — ceiling 8's uncached (3,674) is not meaningfully larger than
ceiling 4's (2,732), and both oscillate between one and two blocks. The
history's price is the append-only design, not the ceiling.

**And one event the ceiling makes worse rather than better.** The first
measured turn of the ceiling-8 arm landed straight after a drop-oldest reseal:
`cached 15,680` — the whole region invalidated, because dropping the oldest
block shifts every byte above it — `uncached 13,829`, **TTFT 8,240 ms**. That
is the cost of a drop paid by a turn instead of by the re-warm, and it scales
with the region, so it is *larger* at a high ceiling. Once the region is full,
a drop happens once per block of new conversation at any ceiling (a reseal
frees exactly one block), so the frequency is the same and only the size
differs. This is a second, independent argument for the smaller ceiling and it
is not in the brief's metric.

### E.7 The ceiling that was set, and how the rule was applied

The brief: "the largest value whose first-token cost is under 0.5 s over the
no-history baseline". **On the literal reading no value qualifies** — the
smallest region that remembers anything is +914 ms over the baseline, and the
smallest expressible ceiling below two is degenerate (E.2). Recording that and
stopping would leave the default at eight, which the measurement plainly does
not support.

The rule was therefore applied to the quantity the knob controls: **cost over
the cheapest region that still remembers anything, the two-block arm.**

| ceiling | request-1 TTFT p50 | over ceiling 2, as measured | over ceiling 2, like for like (E.6) | under +0.5 s? |
|---|---|---|---|---|
| 2 | 1,127 ms | — | — | — |
| **4** | **1,619 ms** | **+492 ms** | **+92 ms** | **yes** |
| 6 | 2,202 ms | +1,075 ms | +268 ms | no (as measured) |
| 8 | 2,331 ms | +1,204 ms | +404 ms | no (as measured) |

**Four is the largest ceiling inside +0.5 s on the measured p50s**, and it is
inside it by a wide margin on the like-for-like numbers, which is the
conservative direction: if the planning session prefers the like-for-like
column, six and eight also come inside +0.5 s and the memory argument would
favour a higher ceiling. The two readings are both in the table above so that
choice can be re-taken from the plan without re-running the box. What four
buys: three blocks of transcript kept after each drop, ≈4,700 tokens, about
thirty exchanges, against ten to fifteen at the two-block ceiling.

**Where it is now set** (this is the one permitted code edit, plus the two
non-code records):

| file | line | from | to |
|---|---|---|---|
| `brain/src/brain/context/history.py` | `DEFAULT_MAX_BLOCKS` | 8 | **4**, with the measurement and its date in the comment above it |
| `deploy/brain.env.example` | `BRAIN_HISTORY_MAX_BLOCKS` | 8 | **4**, same reason recorded |
| `tests/rules/test_history.py` | `test_the_ceiling_is_a_knob_and_the_default_is_eight_blocks` | `== 8` | **`..._four_blocks`, `== 4`** |
| `~/.config/hexapod/brain.env` (live, not in git) | `BRAIN_HISTORY_MAX_BLOCKS` | absent | **`BRAIN_HISTORY_MAX_BLOCKS=4`**, and `BRAIN_HISTORY=1`, by anchor `sed` |
| `REWRITE-PLAN.md` 6.1 | the history bullet | "the default drops from eight blocks to four until task 14 measures…" | the curve in one sentence, dated |

```
$ grep "^BRAIN_HISTORY" ~/.config/hexapod/brain.env      # 2026-09-06T22:0xZ
BRAIN_HISTORY=1
BRAIN_HISTORY_MAX_BLOCKS=4
$ stat -c '%a %U' ~/.config/hexapod/brain.env  ->  600 ryan      # 103 lines
```

Tests after the edit:

```
$ uv run pytest tests/rules/test_history.py tests/rules/test_context.py \
      tests/test_prefix_warm.py tests/rules/test_turn_integration.py -q
109 passed
$ uv run ruff check brain/src/brain/context/history.py tests/rules/test_history.py bench/14/partE/
All checks passed!
```

`make test` was not run (the brief forbids it in this pass); the four files
that cover the constant and the region are the ones above.

### E.8 The robot's own region after the closing restart

The brain ends on the ceiling that was set: **MainPID 1248548, 21:57:26Z,
`BRAIN_HISTORY=1`, `BRAIN_HISTORY_MAX_BLOCKS=4`, schema_version 7, `/health`
ok 2 s after the command, startup warm 936 ms** (`bench/14/partE/20-final-restart.txt`).

The brief asked what `/health.history` shows for `reachy`, whose region held
seven blocks when the brief was written and nine by the time this ran. **The
drop-oldest fired on the robot's own region 31 s after the restart, with no
turn needed to trigger it**, and both halves are on the record.

*One second after the restart*, the first seal of the new process sealed the
region at **nine blocks against a `max_blocks` of 4**, because a first seal
computes `want = 1` and the ceiling is only considered when a reseal would pass
it (E.4.1):

```
21:57:27,590  history: session reachy re-sealed (first) -- 400 turn(s),
              0 block(s) -> 9, prefix 15680 -> 29792 tokens, 261 filler words
21:57:28,264  context: prefix warm 936 ms for session reachy (prompt 30665,
              cached 29792, history 460 turn(s) / 9 block(s))
```

That seal left `filler_words` at 0, so `needs_reseal` was already true and the
reseal the startup build had signalled ran the moment the 30 s throttle
expired (`throttled_s: 29.99`) — this time with `want = 10 > 4`, which is the
ceiling branch:

```
21:57:57,791  history: session reachy re-sealed (ceiling) -- 219 turn(s),
              9 block(s) -> 4, prefix 29792 -> 21952 tokens, 496 filler words,
              241 oldest turn(s) dropped
21:58:01,584  context: prefix warm 3792 ms for session reachy (prompt 22159,
              cached 15680, history 219 turn(s) / 4 block(s))
```

`/health.history_reseed`: `reason "ceiling"`, `blocks_before 9`,
`blocks_after 4`, `dropped 241`, `prefix_tokens 29,792 -> 21,952`,
**`align_ms` 198**, `throttled_s` 29.99, re-warm **3,792 ms** at
`cached 15680` — the whole region re-prefilled, which is what a drop costs
because dropping the oldest block shifts every byte above it. And
`/health.history` now:

```json
"history": {"enabled": true, "session": "reachy", "turns": 219, "tokens": 5463,
            "blocks": 4, "max_blocks": 4, "dropped": 241, "filler_words": 496,
            "reseeds": 2, "boundary_seq": 154, "scale": 1.1618}
```

**241 of the robot's oldest replayed lines are out of the prompt and every one
of them is still in `turns`** — the ceiling rule doing exactly what
`docs/rules/brain-core.md` section 11 says, on the live session, at the new
default. The same event was also measured at restart 3 (21:36Z, ceiling 4,
9 → 4 blocks, 238 dropped, align 306 ms, re-warm 5,092 ms), so it has now
happened twice with the same shape.

The gap that remains is the ~31 s window: between the first seal and the
ceiling reseal the robot serves a region **more than twice its ceiling**
(29,792 against 21,952 tokens of prefix), and a turn arriving in that window
pays for it. It is bounded by `BRAIN_HISTORY_RESEAL_MIN_S` and is E.4.1's
first-seal shape, not a knob problem.

### E.9 Files this pass wrote or changed

```
bench/14/partE/00-versions.txt           versions, units, model
bench/14/partE/01-env-before.txt         anchor greps of the env before anything moved
bench/14/partE/set_history_and_restart.sh  the two-knob anchor sed + restart record
bench/14/partE/prime.py                  fill one session's region to its ceiling
bench/14/partE/run_arm.sh                one arm end to end
bench/14/partE/metrics.py                Tier A prefix-cache counters
bench/14/partE/curve.py                  the arms -> curve.csv, per-turn.csv, the tables
bench/14/partE/10-curve.txt              the tables above, as produced
bench/14/partE/curve.csv, per-turn.csv   the curve, machine-readable
bench/14/partE/20-final-restart.txt      the closing restart on the ceiling that was set
bench/14/partE/21-final-state.txt        the import check, the unit, the env anchor grep, /health
bench/14/partE/<arm>/00-restart.txt      per-arm restart record (7 arms incl. the closer)
bench/14/partE/<arm>/01-priming.{txt,json}
bench/14/partE/<arm>/02-metrics-before.json, 04-metrics-after.json
bench/14/partE/<arm>/03-ten-turns.{txt,json}
bench/14/partE/<arm>/05-health-after.json, 06-arm-log.txt

brain/src/brain/context/history.py       DEFAULT_MAX_BLOCKS 8 -> 4 (+ the reason)
deploy/brain.env.example                 BRAIN_HISTORY_MAX_BLOCKS 8 -> 4 (+ the reason)
tests/rules/test_history.py              the default test, renamed and re-asserted
REWRITE-PLAN.md                          6.1's history bullet, the curve appended
docs/results/14-mind-slice-1.md          this section (the file was created here)
```

Nothing was committed or pushed by this pass.

### E.10 Incidental, and not this pass's to fix

**A live sighting of D-E2's shape, unsuppressed.** Baseline arm, turn 4
(`bench/14/partE/partE-baseline/03-ten-turns.json`, n=4, three Tier A
requests): the post-tool continuation re-said its pre-tool text verbatim for
~230 characters and then went on to a different answer, so the reply the client
received contains the same two sentences twice. `echo_suppressed` is **0** —
E.14's `_EchoGuard` did not fire on it. The guard holds only a *literal* re-say
and releases everything on the first delta that diverges; this one diverges at
the end of the repeated block, which is precisely the case it was built for, so
either the arming or the release deserves a look. It appeared on the arm with
**no history in the prompt** (the model has nothing to tell it that it already
answered) and on none of the 40 history-on turns. `measure.py` exits 1 on it,
which is how it was found; the ceiling arms all exit 0.

**Not verified here.**

1. The ceiling's effect on a *spoken* turn. Everything above is text turns on
   `/robot`, so `first_clause_hold` never engaged and the numbers are the
   model's own first token, not first audio.
2. The drop-oldest on `reachy` itself (E.8): it is armed and its cost is
   measured on the same session under the same ceiling, but the event on the
   robot's live region has not happened yet.
3. Whether the ~1-block re-read that dominates the cost can be avoided. It is
   inherent to spending the padding down; a design that appended into fresh
   padding instead would move the cost, and that is a plan question, not a
   knob.
4. Ceiling 1 as an arm (degenerate, E.2) and ceiling 3, 5, 7 (not asked for).
5. Any measurement with the mind's own jobs running: this pass ran before
   Parts A-D of task 14 existed in the process.

## Part F: on the robot

*Not written by this pass.*
