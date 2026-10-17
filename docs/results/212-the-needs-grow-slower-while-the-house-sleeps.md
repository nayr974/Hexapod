# Results 212: the needs grow slower while the house sleeps

Box: gx10-1. Brief: `docs/tasks/212-the-needs-grow-slower-while-the-house-sleeps.md`.
Serves `docs/architecture/personality.md` **5.2** (a need is a quantity shaped by
the robot's energy) and **5.4** (night is energy, not a gate). Ruled by Ryan,
RYAN-DECISIONS 86, 2026-10-17 00:52Z, verbatim: *"I think we should slow them at
night."*

**Audit row moved: `personality.md` section 14, row 5.2 "needs (drives)"** — it
stays LIVE and its standing OPEN clause ("aligning them needs a damper in
`mood`, which planning withdrew on the need, so it is OPEN and belongs beside
RYAN-DECISIONS 86") is now half closed and half still open, stated precisely in
§7 below. The 5.4 rows do not move: the rest scalar's behaviour is unchanged by
this landing and its tests are green unedited.

## 1. What landed

The stimulation and connection needs grow slower at night, by the same curve the
rest scalar's circadian energy already used, on the robot's local hour. A
gradient and not a switch; no new clock window and no second curve.

Commit `4d75e9aa` (pre-rebase), 11 paths, 1,410 insertions, 68 deletions.

## 2. One owner

`REST_CIRCADIAN_CURVE` and `circadian_mult` moved from
`brain/src/brain/turn/gates.py` to `mind/src/mind/common.py`.

The direction was forced and was measured rather than assumed: `brain` imports
`mind` in **thirteen** files and `mind` imports `brain` in **zero**
(`mind/pyproject.toml` declares `dependencies = []`), so the owner has to live in
`mind/`. `common.py` is the right module inside `mind/` because its own header
says it exists to be "the one copy of every primitive the affect engines shared
as five to thirteen copies" and it already holds `ramp`, `local_hour`,
`quiet_hours` and `clamp`. A new module would have been a second place to look
for the same thing.

`gates.py` gains `from mind.common import REST_CIRCADIAN_CURVE, circadian_mult`
— an `ImportFrom` and not a second assignment — and both names stay in the
`gates` namespace, so **`tests/rules/test_rest_circadian.py` needed no edit at
all** (45 passed, `git diff` on it empty). `REST_CIRCADIAN_CEILING_MIN` and
`_MARGIN` stayed in `gates.py`: they are the rest scalar's own wake arithmetic
and no need reads them.

The pin is an AST walk, run independently by the orchestrator as well as by the
build: **193 `.py` files under two src roots** (the denominator, printed), one
`REST_CIRCADIAN_CURVE` assignment site at `mind/common.py:243`, one
`circadian_mult` `FunctionDef` at `mind/common.py:253`. It also asserts
`gates.REST_CIRCADIAN_CURVE is REST_CIRCADIAN_CURVE` — the same object, not two
equal literals, which is the 183 lesson: an equality between two known copies
cannot see a third.

## 3. The gradient is inside the time integral

`common.circadian_effective_minutes(start, end, *, tz, cap_minutes=None)`
integrates `dt / mult(t)` in closed form per linear piece (`∫ dh/(m0 + k·h)` is
`ln(…)/k`, and `h/m0` where `k` is 0) and accumulates over the pieces the span
crosses: at most six steps a day.

`CIRCADIAN_PIECES` is **derived** from the curve at import by `_circadian_pieces`,
which splits each curve segment at every multiple of 24, so the pieces tile
`[0, 24)` exactly and **midnight is not a special case anywhere**. The local hour
is re-read from the zone at the start of every step, so a day boundary and a DST
change are both just "the next step starts in a different piece" — which matters
on a robot whose zone stopped observing DST in 2026 and whose box is `Etc/UTC`.
The loop is **counted**, its bound derived from the span, so it cannot spin on a
float that fails to advance.

`restless_level` passes `cap_minutes=RESTLESS_FULL_MIN`. That is exact and not an
approximation: `ramp(x, lo, hi)` is 1.0 for every `x >= hi`, so stopping the walk
at 210 effective minutes cannot change the ramp's answer, and it bounds an anchor
weeks old to about a day of walking. Pinned by comparing the capped and uncapped
integrals (different numbers) against their ramps (both 1.0).

### 3.1 `elapsed / mult(now)` is forbidden, and the stated reason was wrong

**This is a correction of the orchestrator's own brief, recorded because the
prohibition is right and its published justification was not.**

The brief forbade the pointwise form on the grounds that it is a cliff: "at 22:59
the level is `ramp(299) = 1.0`; at 23:01 it would be `ramp(301)/2.02 = 0.495`,
halving the need in two minutes." **That arithmetic does not reproduce.**
`REST_CIRCADIAN_CURVE` rises linearly from 1.0 at 21:00 to 2.0 at 23:00, so
measured on the real function `circadian_mult(22:59) = 1.9917` and
`circadian_mult(23:01) = 2.0167`. The curve is continuous, so the pointwise form
is continuous too and there is no two-minute halving anywhere in it. The figure
came from reading the ramp's saturated output where the multiplier belonged. The
first version of arm 1 asserted the brief's figure and went red on it, which is
how it surfaced.

**The prohibition stands on a worse fault: the pointwise form is NON-MONOTONE.**
Measured through the real curve, anchor 17:00, nobody in the room:

| local | 21:00 | 22:00 | 23:00 | 00:00 | 01:00 | 02:00 | 05:00 | 06:00 |
|---|---|---|---|---|---|---|---|---|
| `ramp(elapsed / mult(now))` | 1.0000 | 0.9259 | 0.7778 | 0.4815 | 0.3333 | 0.4444 | 0.7778 | 1.0000 |

The need **shrinks by two thirds across eight hours of being ignored**, because a
growing divisor re-rates time already lived. A cliff would be wrong at one
instant; this is wrong for four hours at a stretch, and it is the opposite of
what the lever is for. `drives.py:206-215`'s own docstring already argued that a
subtraction is wrong because it makes a cliff whose location is the parameter;
the pointwise division is worse in a way that argument does not cover.

The corrected arithmetic is in the arm's docstring **and in both source
docstrings**, because the brief's wrong numbers had been copied into them before
anyone measured. A prohibition whose stated reason is checkable and false is a
prohibition the next reader overturns.

## 4. The connection need: the knob chooses, not the multiplier

`social_level`'s quiet-hours **zeroing** (`if minutes > 0 and not
quiet_hours(prev.ts, tz=tz)`) is replaced by `1/mult` weighting **on the knob's
ON path**, and preserved verbatim on the OFF path.

Why conditional, which is a departure from the orchestrator's wording ("replace
that zeroing with weighting by `1/mult`", silent on whether the removal was
conditional): the task brief is explicit that with the knob off "the needs grow
as today", and for this need **"as today" IS the zeroing**. Weighting a night
interval by `1/1` would count it in full — a third behaviour nobody designed, in
the opposite direction from slowing. So the branch is on the knob, and
`test_arm_4_off_keeps_the_connection_needs_quiet_hours_rule` is the reading that
says so. The way back is one env line rather than a revert.

Why the gradient at all: that zeroing was the last hard night gate in the mind.
RYAN-DECISIONS 83 ("no hard counters or timers, only triggers and pressure") and
personality.md 5.2 ("a need is a quantity, never a switch") forbid it, and it is
the same repair 201 made to `restless_level` — which had returned 0.0 inside
quiet hours and *destroyed* the quantity instead of opposing it.

**It is behavioural and not cosmetic.** With the knob on, which is how gx10-1
runs, 30 minutes of presence at 02:00 reads **0.0 before and 7.5/120 after**.
Today the connection need is flat at whatever it reached by 23:00; after this it
accrues all night at a quarter rate through the 4x plateau. A night alone that
used to read no debt now reads some.

The 30-minute interval cap stays on **real** time: it means "a gap in the samples
is not evidence of anything", which is a statement about wall time. Knob-off
arithmetic is byte-identical (`min(span, 1800)/60` and `min(span/60, 30)` agree
at every float).

`competence_level` (growth) is left alone: it is days-scaled over 1.5 days, so
every one of its ramps already contains whole nights and whole days in a ratio
the curve would barely move, and dividing it would make growth a function of what
time of day it happens to be sampled at. A test asserts `circadian` is not in its
signature.

## 5. The knob reaches the needs as a parameter, in two readings

`mind` must never read the brain's env, so the knob is threaded exactly as `tz`
already is: `MindConfig.rest_circadian` (new, the ALLOWLIST form, code default
OFF) → `MindLoop.tick_drives` → `residents.drives_tick(circadian=)` →
`drives.tick` / `levels` / `restless_level` / `social_level`.

The second reading is `app.py`'s `circadian=lambda: self.gates.config.rest_circadian`
into `MomentTask`, for the mull candidate's cold-store fallback — the same name,
the same allowlist parser, taken from the **GateConfig the rest scalar itself
reads**, so the needs' curve and the rest scalar's cannot disagree about what the
operator set. That fallback (`moment.py`'s `_mull_candidates` calling
`restless_level` directly when `state.mind.drives` has no readable level, i.e. a
cold store or the first ten minutes of a boot) now carries the knob, because
asking the ramp with a different `circadian` than the row would have carried would
make the cold-store want *larger* than the warm one at 4 a.m. — the two-spellings
fault in a fallback.

The fixtures set the knob the way the robot runs (`LIVE_CIRCADIAN = True`, with
its measured provenance in the comment); the dataclass default is the way back.

## 6. The row the brief named keeps no history

Brief 212 asked that "the need's row carries the multiplier it grew under, so a
night's figure can be read from rows and not re-derived", and the orchestrator's
agent brief compounded it by naming `drives.tick:365` as "the likely writer".

**`drives.tick` is not a writer at all** — its own docstring says "Writes
nothing: rule 97's engine owns no state". The durable row is
`residents.drives_tick`'s `write_state(store, DRIVES_STATE, …)` on
`state.mind.drives`, a **state row keyed by name and overwritten every ten
minutes**, so by morning it holds exactly one value and a night's series cannot
be read from it. CLAUDE.md states the rule: a state row answers "what is it now",
never "how long has it been".

The orchestrator sent that correction mid-task and the build had already traced
it independently; the two agree. So the multiplier went to **two** places, each
answering a different question:

- **`state.mind.drives.circadian_mult`** — "what is it now", the drives job's own
  reading. 1.0 with the knob off: a measurement, not a placeholder.
- **the append-only `mood_history` ledger row's `circadian_mult`** — the night's
  series. That row already carries the three drive levels (192 step 0a) and
  `drives.chronic` already reads it back, about 96 rows a day. One key, no new
  writer, no new row type.

The inner life's own ledger row was considered and **declined**: `inner_life._row`
carries no level field and the pass is downstream of the mull decision, so the
level it would carry is not the one that was spent.

The history row's multiplier is read **through the drives row** rather than
recomputed at the mood tick's clock, because the two ticks are 600 s and 900 s
and a recomputed value would be a different instant's. Pinned by an arm that runs
a second mood tick three hours later with no new drives tick and asserts the
multiplier has not drifted to the mood tick's hour.

A missing key reads **`None`, never 1.0**: "not measured" and "1x" are different
facts, pinned by `test_a_pre_212_store_reads_none_and_not_one`.

## 7. The audit row, half closed

Row 5.2's standing clause said the shared-constants rule had gone narrower than
its name: `mood.bored_frustration` still returns `(0.0, 0.0)` at night on
`BORED_NIGHT_FROM, BORED_NIGHT_TO = 21, 6`, a different window and a different
mechanism from `quiet_hours`' 23/8, so the drive ramps at 3 a.m. while the
boredom term in the mood is flat; and `test_restless_shares_moods_constants`
stays green because it compares constants and not behaviour — a test passing for
a reason that has stopped being the reason.

**212 closes the needs half and leaves the mood half open.** Both needs now take
the gradient. `mood.bored_frustration`'s own 21..6 hard window is untouched by
this landing, so the divergence the row describes is unchanged in the mood and
removed in the drives. The open item is a damper in `mood`, and it belongs beside
RYAN-DECISIONS 86 as that row already says.

## 8. Red first, by two reverse-apply routes

A single revert is weak evidence here, because the full revert makes the arms
*unexpressible* rather than failing — the "dies at collection with zero tests
run" hazard — so both were taken:

- **Full reverse-apply** (`git apply -R` exit 0, sanity lines 4→0 / 1→0 / 0→1,
  tree id equal to `HEAD^{tree}`, `git diff` 0 bytes, every `__pycache__` dropped
  and mtimes bumped so a same-second `.pyc` cannot serve stale bytecode):
  `pytest exit 2`, anchored `^FAILED` 0, `^ERROR` 1 —
  `ImportError: cannot import name 'REST_CIRCADIAN_CURVE' from 'mind.common'`.
- **The gradient reverted alone, every name importable**: `5 failed, 25 passed`.
  Arm 1 named its own derived instants ("the real-curve crossing is 01:47:48, the
  derived instant is 07:40:24"), arm 2, arm 3's day-slowing mutant, arm 4 with the
  knob ON reading the undamped value, and arm 4's connection half ("you cannot
  slow something that is already zero"). Arm 3's byte-identical day cases stayed
  green, correctly: the day is unaffected.
- **The row field reverted alone**: `13 failed, 17 passed`, including both arm-5
  row assertions and the pre-212-store arm.
- Restored: diff byte-identical (40,591 bytes both sides), all eight file sha256s
  equal to the snapshot, mutant markers back to 0. Anchor uniqueness was asserted
  before each patch, and that guard caught a two-site anchor.

## 9. The numbers, every one derived

The floor is `RUNG_COST[RUNG_MULL] / VALUE_PER_RESTLESS` = 11.0/16.0 = **0.6875**
(`moment.py:3188`, `drives.py:89`), reached at `75 + 0.6875 × 135` = **167.8125
effective minutes** (`drives.py:59-60`). No instant is hard-coded in any arm.

| anchor | flat 1x | real curve | delay |
|---|---|---|---|
| 23:00 | 01:47:48 | **07:40:24** | 5 h 52.6 m |
| 21:00 | 23:47:48 | **03:52:11** | 4 h 4.4 m |
| 18:00 | 20:47:48 | 20:47:48 | **0 — non-discriminating** |

Crossings are found by **bisection on the production path** and cross-checked
against an independent inversion of the integral, so arm 1 is not comparing the
walk with itself. The anchor is seeded by calling `mood.tick` (the writer), never
by hand-building the row, and the seed is asserted to have landed. No state is
reached by assigning a multiplier or a boundary value — a fixture that solves a
boundary from the formula sits *on* the boundary, and which side it lands on is
whatever the comparison happens to be.

### 9.1 Two figures in the origin brief are wrong

- **"about 01:36 (201's own arithmetic)"** is the retired floor's arithmetic:
  156 min = `75 + 0.60 × 135`, and 0.60 is the inner life's `QUIET_FLOOR`
  (`inner_life.py:174`), retired by 202. The live floor gives 01:47:48.
- **"never reaches the inner life's floor by 08:00"** is false by **19.6
  minutes**: the real-curve crossing at a 23:00 anchor is 07:40:24. The planning
  session struck that sentence as its own arithmetic error and ruled arm 1 to
  assert the crossing *moving* instead, which is what it does. Whether Ryan wants
  "never before morning" is a **curve** change — it would retune the rest
  scalar's sleep depth through the same one owner — and is an open item beside
  RYAN-DECISIONS 86, not part of this landing. For the record, the band where the
  brief's claim is true begins at a midnight anchor: 00:00 crosses at 08:07 and
  01:00 at 08:25.

## 10. Two exact-key-set pins edited, as declarations

Adding `circadian_mult` to the two writers turned two tests red in files this
change does not otherwise touch — which is those pins working:

- `tests/rules/test_mind_mood.py:696`, `assert set(payload) == {…}` on
  `history_row`'s output: now declares `"circadian_mult"` and asserts it is
  `None` for a hand-built `MoodInputs`, the honest reading for a row with no
  drives row behind it.
- `tests/rules/test_rearm_sequence.py:1013`, `set(row) == set(reference)` against
  `residents.drives_tick`'s real output: now carries `"circadian_mult": 1.0`, the
  knob-off reading for that reference call.

Both stay equalities. Neither was loosened.

## 11. Gates

| run | result |
|---|---|
| new arm file alone | `30 passed, 2 warnings in 1.09s`; `^FAILED` 0, `^ERROR` 0 |
| `tests/rules/test_rest_circadian.py`, unedited | `45 passed, 1 warning in 0.40s` |
| `tests/rules` + `tests/contract`, first | `2 failed, 7197 passed, 15 skipped, 11 deselected in 417.80s` — the two key-set pins of §10 |
| same, after declaring the key | **`7199 passed, 15 skipped, 11 deselected in 408.54s`**; `^FAILED` 0 |
| `make lint` (both uv guards) | exit 0: ruff clean, shadow-lint 620 files, record-check clean |

7197 + 2 = 7199 reconciles per file and not as a net. **No `-q` was passed
anywhere** and every summary line was present — `pyproject.toml:55` already
carries one and a second makes it `-qq`, which suppresses the count and reads
exactly like a clean run. `-m "not live"` on every run; the **11 deselected are
exactly the 11 `live`-marked tests**, so nothing POSTed to Tier A. Separately,
`test_perception_sev.py`'s **34** tests do not collect on this box (`cv2` absent,
module-level `importorskip`) — the standing documented blindness, not this
change's.

Guards, read by the build and re-read independently by the orchestrator: the four
`__file__` paths all inside `/dev/shm/hx212`; the four live `.pth` sha256
prefixes `ecf7a632328ca39b` body, `74a52cf07e20ad19` brain, `30109e33ee9b1501`
mind, `52d413a589a5e3b7` perception, identical before and after; no `.venv` under
the worktree; the live tree untouched at `ea666053` with `git status --porcelain`
empty throughout.

## 12. One self-correction from the build

While waiting on a suite the build armed a watcher using
`pgrep -u ryan -f "pytest tests/rules tests/contract"` — a pattern that matches
the monitor's own command line, the pgrep-matches-itself fault this repo records
twice. It was caught before it reported anything, stopped, and re-armed on the
PID. No reading in this file rests on it.

## 13. The first night's read, taken inside the 4x plateau

Armed as `night-read-212.timer` for 09:00:00Z — inside the curve's 4x band
(01:00–05:00 PDT = 08:00Z–12:00Z) rather than by analogy with the day-boundary
read's 05:00Z, where the curve sits near 1x and a wrong rule and a right one
agree. The unit was **driven once** before the timer was trusted
(`ExecMainStatus 0`), and the read carries its own precondition, which read
`at_plateau False` on that 00:24 PDT dry run — the branch working rather than a
claim about it.

Fired 09:00:00.113Z. `~/bench-archive/212/night-read.log`, second of two blocks,
located by position.

```
owner_module            /home/ryan/Repos/Hexapod/mind/src/mind/common.py
robot_local             2026-10-17 02:00 PDT
circadian_mult          4.0000      peak 4.0
at_plateau              True
drives_circadian_mult   4.0         ARRIVED
drives_levels           restless 0.0   social 0.0   competence 0.0
mood_history_rows       5           with_circadian_mult 5   (all-time 3,234)
per hour                07Z  mult 3.5393  n=1
                        08Z  mult 3.9968  n=4
agenda.expired          17          created 0, raised 0, declined 0
habituation entries     0           items 13
inner_life since publish 0
```

### 13.1 Both new keys ARRIVED, and the multiplier is on the row beside the levels

`state.mind.drives.circadian_mult` reads 4.0 and **5 of 5 `mood_history` rows
since the publish carry the key**, against an all-time denominator of 3,234. So
the append-only half of §6 works: a night's series is readable from rows, with
the multiplier each row's levels actually grew under, not recomputed at the mood
tick's clock. The per-hour table is the curve climbing into the plateau — 3.5393
at 07Z, 3.9968 at 08Z — read from the rows and not from the function.

### 13.2 `restless 0.0` is the lever holding the need down, derived

A zero here is the reading most likely to be filed as "nothing happened", so it
is derived rather than asserted. His last voice turn was 2026-10-17T07:08:20.540Z
and the 08:49:13.859Z `mood_history` row is:

```
REAL elapsed        100.89 min
EFFECTIVE elapsed    26.85 min      (the integral of dt/mult over the span)
damped    ramp(26.9, 75, 210) = 0.0000
undamped  ramp(100.9, 75, 210) = 0.1918
```

**So the stimulation need read 0.0 where without the curve it would have read
0.1918**, with the mull floor at `RUNG_COST[RUNG_MULL] / VALUE_PER_RESTLESS` =
0.6875 unreached by either. That is the lever's first live effect and it is the
figure RYAN-DECISIONS 86 asks for.

**For 86, in plain words:** *at two in the morning the robot's wanting grows at
a quarter speed. A hundred minutes of being left alone counted as twenty-seven,
so the need that would have been a fifth of the way up sat at nothing, and the
multiplier it grew under is written on the row beside it. Nothing was switched
off; the same need would still have reached the same place by morning if the
house had stayed quiet long enough.*

### 13.3 What is still unexercised, with its denominator

`agenda.created`, `agenda.raised` and `agenda.declined` are all **0**, the
habituation map holds **0 entries** over 13 items, and `agenda.expired` is 17
(last 08:59:13.863Z). So items still fill the queue and age out without the
robot acting, and personality.md 3.5 keeps saying **BUILT, NOT YET OBSERVED** —
the audit row is not moved, because the guard has not been seen to fire.

214's inner life is **UNEXERCISED**: 0 passes since the 07:22:19Z publish. That
is an absence with its denominator and not "the block had no effect"; the two
are different facts and the block is an unprotected tail slot, so they would
read identically if the distinction were not stated.

### 13.4 The read was taken five hours late, and that is a fault of mine

The timer fired at 09:00:00.113Z and wrote the block above. **The reader of it
did not run until 14:07Z.** I had armed a session cron at 09:04Z so the firing
would not become a watcher that wakes nobody, and a session cron only fires
while its REPL is idle and polled — so it is a reminder for a session already
awake, not a backstop for a timed read. The disk side did its job; the half that
turns a written block into an action is the half that does not survive an
unpolled session.

Nothing was lost — the block is a true reading of its instant — but 215's
publish and 216's read sat owed for the same five hours, and what found it was a
peer's hourly check-in, which dies with its own session too. The repair taken
for the next one is in results 216 §8b: aim the watcher at a **condition**, and
make the capture self-contained so a late reader loses latency and not the
measurement.
