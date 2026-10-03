# Results 136: D1 candidates and the held queue, D3 rungs 2 and 3

**Box:** gx10-2 builds; gx10-1 lands with 135 in one gated brain restart.
**Brief:** `docs/tasks/136-initiating-rungs-0-to-3.md`. **Plans:** D1, D2, D3;
designs 3.5, 3.6. **Written:** 2026-10-02, this box's `date -u`. **Raw:**
`bench/136/`.

**D2 AND THE SIMULATED-HOUR BENCH ARE NOT IN THIS COMMIT** and are not started.
D2 moves the routing formula, the dampers and the hard gates out of
`mind/route.py` into `moment.py` with their tests — a cross-package refactor of
about 400 lines that can break the live mind loop — so it gets its own commit and
its own receipt rather than riding on D1's and D3's. Section 5 says exactly what
is left and in what order.

**Nothing is live.** `BRAIN_SOCIAL_MOMENT` is off in code and absent from
gx10-1's `brain.env`; nothing here speaks, and rungs 4 and 5 (speech) are phase E.

## 1. D1: a candidate, its pressure, and the held queue

`mind/src/mind/candidates.py` is the wrapper the gate consumes: source, target,
value, lowest rung, shelf life, obligation and a `why` SLUG. Two faculties
produce these and one gate consumes them, so the dataclass is the contract — a
dict would let each side spell the fields its own way, which is the fault this
repo paid for in eleven invented keys.

**The pressure is route's, not a second implementation.** `decay_pressure` and
`add_pressure` are IMPORTED: rule 126/127's 300 s half-life, the 0.05 floor and
the 20.0 cap already live in `mind/route.py` and the live loop already uses them.
The test asserts the identity (`cand.decay_pressure is route.decay_pressure`)
rather than re-checking the arithmetic, because what matters is that there is one
of them.

**`candidates(now, scene)` on each faculty, wrapping what the faculty already
decides.** Curiosity's come from `open_rows` valued at `effective_salience` —
the decayed reading the render and the budgets already use, not the stored
number — and ask for **rung 2**, because a glance cannot ask anything. Rhythm's
wrap `compare`'s own answers and ask for **rung 3**: rhythm expresses rather than
asks, and "the room is quieter than this hour usually is" is a feeling about the
day, not news. `compare` keeps its own confidence tests and rule 155's "an
unknown present is not a deviation, it is an absence of evidence", so an unknown
presence yields no candidate without this module having an opinion.

**The target is a person only when there is exactly one.** A question is about
the world and becomes about a person when there is one to ask; with two present
the candidate carries `None` and the gate decides what an untargeted curiosity is
worth. Picking the first roster key would be an invented join.

**The held queue** is on the moment row 135 already carries: cap 5 dropping the
**oldest** (not the cheapest — a queue that dropped by value would starve a quiet
candidate for ever, and the TTL already removes the stale), TTL 900 s, and a
flush that **takes** the queue rather than reading it, so one opening cannot act
on the same candidates twice. A `shelf_life_s` past the queue's TTL is refused by
the constructor, because such a candidate is unreachable. **An obligation bypasses
the queue entirely**: holding a promise behind four curiosities until an opening
is how it quietly becomes a lie.

## 2. D3: rungs 2 and 3

`compose(rung)` returns the frame TYPES a rung is made of and its stand-in label,
separately from the sending, so the composition is assertable per rung without a
hub — which is D3's own test list — and the one place that decides what a rung IS
is not also the place that writes frames.

| rung | parts | notes |
| --- | --- | --- |
| 0 | `glance` | a relay policy, not a frame |
| 1 | `emotion` | `curious 0.2` |
| 2 | `glance`, `emotion`, `sfx` | `curious 0.4`; the tick labelled `render: standin_tick` |
| 3 | `emotion` by valence | capped at 0.4, **never** `surprised`, nothing near zero valence |

**The tick is a stand-in and the row says so.** `face_lock` is a camera fact on
the Pi (`body/sfx.py:58`) and the bank D3 asks for does not exist, so the act row
carries `render: standin_tick`. A borrowed sound passing for the designed one is
what that label refuses — the same discipline as task 119's `speakable_now`,
where a guess about upstream reached a test.

**`beeps` off suppresses the tick and nothing else.** A rung 2 with beeps off is
still a delivered glance and emotion, and the row carries **two** parts rather
than three, which is how a reader tells a suppressed tick from a missing one.

**Rung 3 never uses `surprised`** however the valence reads: a surprise is a
reflex the body already owns, and an initiation that looks like a startle reads as
the robot being alarmed by its own idea. A valence near zero sends **nothing** —
rung 3 exists to express something, and "nothing in particular" is better said by
staying still than by a tag chosen to fill the slot.

**`initiate` is separate from `answer` because the EVIDENCE differs**, not
because the frames do: an initiation's outcome belongs to a different posterior
(design 3.4, HRI 8), and pooling them would learn neither. A rung 3 while
speaking is refused, and every rung is refused while resting — the same clamp
RYAN-DECISIONS 26.2 and 33 put on the gain, applied again at the act's own door.

## 3. The gates

All four on a still tree as one transient `--user` unit (`gates136b`, 14:45:55Z
to 15:30:55Z):

| Gate | Exit | What it read |
| --- | --- | --- |
| `make lint` | 0 | `ruff` clean; row-keys clean; shadow-lint **517 files** |
| `make test` | 0 | **7273 passed**, 23 skipped, 2 deselected, 1 xfailed; 0 anchored `FAILED `/`ERROR `; replay gate alone 3 skipped |
| `make test-orders` | 0 | seeds 148126162 / 643125148 / 1606132838, each **7298 collected in 253 files** |
| `make test-clock` | 0 | +30, +180, +400 days, each **"the 5 known artefacts and nothing else"** |

7273 = 7240 + 33 (18 for D3, 15 for D1); 7298 in 253 files against 135's 7265 in
252; shadow-lint 517 against 515, `candidates.py` and the new test file.

**THE FIRST RUN OF THIS CHAIN WENT RED ON `make lint`** — an import-order error in
`tests/rules/test_social_candidates.py`, the one new file I had not linted
individually (I had run `ruff` over `mind/` and `brain/` and over the module I
was editing at the time, and the test file was written last). The chain was
stopped by its unit, the whole tree was linted in one call (`ruff check .`, the
row-keys lint and shadow-lint), and the gates re-ran from the start. **A
per-directory lint is not the gate's population**; the gate's is the tree, and the
only reliable habit is to run the gate's own command before starting it.

## 3a. THE PRE-REGISTERED BANDS for the simulated-hour bench

**Written 2026-10-02 before D2's gate exists and before the bench is built**, from
design section 7's table and its starting values. Planning's ruling on why this
order and not the other: *a band is a prediction about BEHAVIOUR the design
specifies, not about code, so writing it before the gate is built is the
meaningful pre-registration; after D2 it would be a prediction about something I
had just read.*

### What the bench will be

An hour of simulated scene rows at the shared prior Beta(4, 4), on this box's
CPU, with no engine and no robot. **Interleaved idle/focused, never two blocks**
(task 94 arm A: this box's kernels are not batch-invariant against background
traffic, and two blocks measured apart disagreed about the same thing). The unit
of observation is a SIMULATED HOUR; the quantity is bids per hour by rung, split
by whether the hour is idle or focused.

### The bands, each with the test that puts a result in it

| # | the design's words | the band | the test |
| --- | --- | --- | --- |
| 1 | req. 1: "rung 0-2 acts per present hour ... tens per hour" | **10 to 99** rung 0-2 acts per present hour | the Poisson 95 % interval of the mean over n hours must lie inside [10, 99]; an interval straddling either edge is NOT in the band |
| 2 | req. 5: "rung distribution ... a pyramid" | counts **non-increasing** with rung: n(0) >= n(1) >= n(2) >= n(3) | each adjacent pair tested as a one-sided binomial sign test over the n hours at p < 0.05; a pair that fails is reported as the pair, not as "no pyramid" |
| 3 | starting values: "availability penalty 1 idle, 3 in focus" | **fewer** initiations (rungs 2-3) in a focused hour than an idle one | a one-sided paired test over the interleaved pairs; the DIRECTION is the prediction, and the size is reported without a band because the design gives none |
| 4 | D2's measure: "`welcome` draws per episode (exactly 1)" | **exactly 1.000** | any episode with 0 or 2+ draws is a failure, not a tail: this is a counting invariant, so the band is a point and one violation falsifies it |
| 5 | D2's measure: "refractory hits (should be ~0)" | **0** over the simulated hour | a point band for the same reason; refractories are 60 s at rung 2 and the bench's own cadence is slower, so a hit means the refractory is not being read |
| 6 | starting values: "epsilon = 0.05 per person per day" | epsilon-bids **> 0 and under 1 per person per day** | the 95 % interval of the per-person-day rate must exclude 0 (it must still explore) and lie under 1 |

### The n, and the power line beside it

**n = 40 simulated hours per arm, 80 in total**, interleaved. The binding band is
#3, the idle/focused direction, because it is the only one asking about a
DIFFERENCE rather than a level:

* At the design's penalties (1 idle against 3 in focus) the rung 2-3 rate should
  differ by roughly a factor of two. A one-sided paired sign test over 40 pairs
  detects a direction that holds in 70 % of pairs with power about 0.95 at
  p < 0.05; at 60 % of pairs the power falls to about 0.6, which is the honest
  limit of n = 40 and is stated here rather than discovered afterwards.
* Band #1 is a level and needs far less: at a true mean of 30 per hour, 40 hours
  put the 95 % interval inside +/- 2, well within [10, 99]. **A band that wide
  cannot fail for want of n**, which is worth saying: if it fails, the rate is
  wrong by an order of magnitude and not by sampling.
* Bands #4 and #5 are counting invariants. n is irrelevant to them: one violation
  in one hour falsifies them, and 40 hours is 40 chances to find it rather than a
  sample.
* **If band #3 lands between 50 % and 70 % of pairs the result is UNDERPOWERED
  and will be reported as untested, not as refuted** (task 73 Part C's rule: a
  negative from an arm that could not have confirmed is written as untested).

### What will NOT be concluded from this bench

It is a simulation at the prior with no learning, so it says nothing about
requirement 8 (posteriors diverging) or 10 (the negative rate falling): both need
weeks of real evidence. It also says nothing about whether any of this reads
WELL — that is Ryan's judgement on the robot, and the bench cannot have an
opinion about it.

## 3b. D2 part 1: the move out of `route.py`

**WHAT MOVED** to `mind/src/mind/gate.py`: the five dampers (`Dampers`,
`dampers`), `resting_depth`, the gains (`Gains`, `need_gain`, `mood_gain`,
`taste_gain`, `clamp_gains`), the hard gates (`Gates`, `gates`), the lane map and
every constant they read — and the formula itself, lifted out of `resolve` into
two named functions (`drive_net`, `act_probability`) so the arithmetic has a name
and the brain's gate and the mind's router cannot drift in how they compute it.

**WHAT STAYED** in `route.py`: `match_intent`, `fire_intent`, `record_bind`,
`TOLD_SILENT_RE`, `DURABLE_STATE`, the intent store, `add_durable`, `tick`,
`load`, `cold_start`, `feel_effect`, `apply_decision`, `Bid`, `Context`, the
pressure (`decay_pressure`, `add_pressure` — D1 imports them too) and `resolve`
itself, which now calls into `gate.py`. Those are the mind loop's bookkeeping and
its entry point; the new module is the arithmetic a gate does.

**WHY NOT `moment.py`, which is what the brief first said.** Checked rather than
assumed: `mind/` imports nothing from `brain/`, and `brain/` imports `mind`. Math
in the brain would leave `route.py` — which still runs the router whenever the
knob is off, i.e. every box today — either importing the brain (a cycle and a
layering inversion) or keeping its own COPY of the formula. Planning amended the
brief; the moment's gate imports from `mind/gate.py`, so there is exactly one.

**THE DISCRIMINATOR THAT THIS WAS A MOVE AND NOT A REWRITE: not one assertion
changed.** The fifteen tests for that arithmetic were cut whole into
`tests/rules/test_mind_gate.py`; the only edit inside them was `route.dampers` ->
`gate.dampers`, a module reference. 55 such references were re-pointed across the
suite and every one of the 46 tests in `test_mind_route.py` passed before a single
test was relocated, which is the strongest form of the check — the move was
proven green *before* the tests were moved, so the relocation could not be hiding
a behaviour change.

**AND A CALLER MY OWN GREP MISSED, found by a failing test.** I searched for
`route.<name>` and `brain/mind_loop/route_effects.py` aliases the module as
`route_engine`, so `route_engine.resting_depth` and
`route_engine.TASTE_CONF_SOLO` were invisible to the search and visible to
`test_mind_loop.py` immediately. That is CLAUDE.md's "a name is searched in every
spelling it takes" in the shape it takes for a MODULE rather than a key, and the
lesson is that the grep for a move must be over the aliases too — or simply that
the whole suite is the search.

### D2 part 1's gates, and the number that proves it was a move

All four on a still tree (`gatesd2a`, 16:41:51Z to 17:27:06Z): lint 0
(shadow-lint **519** files, +2 for `gate.py` and `test_mind_gate.py`), test 0,
test-orders 0 (seeds 2084229757 / 1691242714 / 1853778301), test-clock 0
(+30/+180/+400, the 5 known artefacts and nothing else).

**`make test` read 7273 passed — byte-identical to the count before the move —
and `test-orders` collected 7298 in 254 files against 7298 in 253.** That pair is
the proof a reviewer should want: the same tests, one more file, nothing added and
nothing lost. A move that changed a count would be a move that changed behaviour
or coverage, and this one changed neither.

## 3c. D2 part 2: the moment's gate

`Gate` in `brain/social/moment.py`, importing `mind/gate.py`'s arithmetic so the
knob-on path and the mind loop's knob-off router cannot drift. `decide` RETURNS a
decision rather than acting on one — drive, gain, the damper that got the blame,
the rung, the refusal — the way `route.resolve` returns its own, because a
decision nobody can inspect is a number nobody can argue with.

**The refusals, in the order they outrank each other:** `resting`, `speaking`,
`rung_not_built`, `drawn_this_episode`, `refractory`, `posterior`. Each is a
named string on the decision, so a rate that looks wrong is diagnosable rather
than mysterious.

**ONE DRAW PER (person, rung, episode)**, keyed by the episode's own identity and
not by a time window — a window would redraw whenever it rolled, which turns "one
draw per episode" into "one per window". The plan's instrument is a rate test over
a simulated hour: 360 ticks in one episode must produce **1** draw, and a mutant
that forgets the draw produces 360.

**The refractory is read BY QUERY over `social.act`**, not from a counter this
process holds: a restart must not forget it and a counter can drift from the rows
a census reads. A test rebuilds the gate with no memory and the refusal still
holds.

**MUTE IS NOT A VETO** (RYAN-DECISIONS 27: mute means stop listening only). A
muted robot may still glance, move its antennas and tick; what mute blocks is
rungs 4 and 5, which are speech and phase E. The mute check here is therefore a
DAMPER, with the 1800 s post-unmute damper beside it, because an unmute is not an
invitation. A gate that refused every rung while muted would make the robot go
blank when Ryan muted the microphone, which is not what muting a microphone means.

**The gain clamps to <= 0 while rest depth > 0** and there is no deep-night gate:
night reaches the decision through the rest damper and A6's energy, so a sleeping
robot initiates nothing without a clock rule anywhere in it — and a robot awake at
3 a.m. is not refused for the hour's sake.

**A stranger sits on the shared prior** Beta(4, 4) at every rung, asserted as the
ABSENCE of a difference between a named key and an anonymous one. **No daily cap**
(26.5): thirty episodes in an hour all draw, and what limits the rate is the
refractory and the dampers rather than a counter that stops the robot dead.

**Epsilon fires where the POSTERIOR refused and only there.** An exploration that
overrode a refractory or the rest clamp would be exploring the robot's own rules
rather than the person's welcome — driven as a test, and the mutant that widens it
to every refusal is caught. Without an injected `rng` it is deterministically off,
because a bench that drew randomly could not be compared against a pre-registered
band.

### The loop's knob, with the off-path as the tested case

`MindLoop.superseded_jobs()` returns `{mind_route, mind_appraise}` when
`BRAIN_SOCIAL_MOMENT=1` and an empty set otherwise; `attach` skips what it names.
`mind_presence` and `mind_residents` are untouched BY DESIGN — presence is what
tells the gate a person is there, and the residents' bookkeeping is nobody's
duplicate — and the test asserts the DIFFERENCE between the two arms rather than a
list, so a knob that took the gate's own inputs is caught.

**The knob-off arm is driven, not assumed.** It registers exactly the 21 jobs it
registered before task 136, and that is a test because "it is a no-op by
construction" is not one: task 84 B is the precedent, where twenty test files
exercised a pipeline the robot was not running because a dataclass default picked
the branch and nobody drove the other. The knob is declared on `MindConfig` and
read from `BRAIN_SOCIAL_MOMENT` in its own `from_env` with the same allowlist form
the brain's `Config` uses, so the two cannot disagree about what the operator set.

A third thing the suite caught: my `_FakeScheduler` double lacked `add_job`'s
`delay_s` keyword, which the reflective faculties' own registration passes, so
nine jobs vanished into `attach`'s `except` and the count came out wrong. A
stand-in carries the WHOLE signature its caller uses (task 112 C.13's lesson in a
scheduler's clothing).

### D2 part 2's audit, and the hole it found

`bench/136/mutate_136d2.py`: **16 mutants, 0 holes** — after a first run read one.
The hole was the fail-closed branch for an act row whose `ts` cannot be read: my
refractory test only ever wrote good stamps, so the guard was untested. Closing it
needed **the one fixture in that file not built by calling the writer**, and that
is the point — `Answerer` always writes a good stamp, so the state the guard exists
for cannot be produced by the writer, and a fixture rule that forbade the
hand-written row would forbid testing the guard. The row is labelled as
representing what no current writer produces, and the guard treats it as FRESH,
which refuses: a refused act is a quiet robot for 60 s, an unrefused one is two
acts the person experiences as a stutter, and the costs are not symmetric.

**And one test corrected my model of the composition rather than the code.** The
plan's sequence ends "none, cool down", and I asserted the per-episode rule would
be the refusal. It was the REFRACTORY: the answerer had written a rung-1 act
seconds earlier, so the gate read that row first. Both rules are live and the
refractory simply outranks the draw there; asserting the one I expected would have
been asserting my model of the composition instead of the composition. The test
now drives both refusals in the order the robot meets them.

### D2 part 2's gates

All four on a still tree (`gatesd2d`, 20:41:48Z to 21:26:55Z): lint 0
(shadow-lint **520** files), test 0 (**7292 passed** = 7273 + 19, the 16 gate
tests and the 3 loop-knob tests), test-orders 0 (seeds 391554388 / 1622588176 /
649364819, each **7317 collected in 255 files**), test-clock 0 (+30/+180/+400,
the 5 known artefacts and nothing else).

**I launched that chain twice with lint unverified and stopped it twice within
seconds.** Both times `ruff check .` had an error I had not run for — an import
order, then a `lambda` assignment — in the file I had just written. The lesson is
the one already in section 3's receipt from this morning and it is worth repeating
because I repeated the fault: a per-directory lint is not the gate's population,
and the only habit that works is running the gate's own command before starting a
45-minute chain. Nothing was published from either stopped run.

## 6. THE SIMULATED-HOUR BENCH: the result against the six bands

`bench/136/simulate_hour.py`, run `2026-10-02T22:44:04Z` on this box's CPU with no
engine, no robot and nothing live: `.venv/bin/python bench/136/simulate_hour.py
bench/136/simulate_hour.json` (Python 3.12.14, tree at `fec11f23` plus the two gate
fixes below), 4.47 s wall. Raw: `bench/136/simulate_hour.json`, and the first run,
kept because it is the run that found the faults, at
`bench/136/simulate_hour-RUN1-before-the-fixes.json`.

**THREE ARMS, AND ONLY THE FIRST IS THE PRE-REGISTERED ONE.** The hour arm (40
hours per condition, interleaved, paired seeds) is what bands 1 to 5 are read from.
The DAY arm (30 days per condition, 60 person-days) is band 6's, for the reason in
the next section. The third is post hoc and is labelled so wherever it appears.

### 6a. What the first run found: two faults in the gate, one in the bench

| # | where | what the bench saw | what was wrong |
| --- | --- | --- | --- |
| 1 | the gate | rungs 0-3 at **406 / 420 / 424 / 432** acts -- the pyramid INVERTED, sign tests p 0.76 to 0.95 with 25-32 ties | **the gate had no rung cost at all.** Every rung was offered at the same price, so the only thing separating them was which rung the bench happened to draw |
| 2 | the gate | **9.3 epsilon bids per person-day** against a band of "above 0 and under 1" | epsilon was a probability PER DECISION (`random() < 0.05` on every refusal), not a rate per person-day. A rate is not a probability per call divided by a cadence nobody wrote down |
| 3 | the bench | **478 of 480 episodes** with a draw count other than 1 | the BENCH was counting draws per EPISODE and design 3.6's rule is "ONE draw per (person, rung) per episode" (line 363); the arm offers a random rung per tick, so up to four draws in one episode are legitimate. The band is unchanged -- the counter was measuring something the design never claimed |

**Section 3a's own row abbreviated the rule the same way** ("`welcome` draws per
episode (exactly 1)") and is LEFT AS WRITTEN, because a pre-registration edited
after the run is not one. The design's line is the authority and the band's
substance -- a point band, one violation falsifies, n irrelevant -- is untouched by
reading the key correctly; what changed is the triple the count is keyed by.

**Fault 1's fix is a FLOOR, not a discount.** `RUNG_COST = {0: 0.0, 1: 1.0, 2: 3.0,
3: 5.0, 4: 12.0, 5: 20.0}` from design 3.6's table, applied as a floor on `act_p`.
Subtracting a cost from the candidate's value instead would let a large gain BUY a
rung the drive never earned, which is precisely what the damper invariant forbids
one level up. Section 7's starting values list `costs 0/1/3/5/8/14` where the table
has `.../12/20` at rungs 4 and 5; **the discrepancy is named in the code's comment
rather than silently resolved**, and it does not touch this task, whose rungs are
0 to 3 and identical in both.

**DATED CORRECTION, 2026-10-03 (gx10-2): THE SPEECH RUNGS ARE 8 AND 14, AND RYAN
HAD ALREADY RULED THEM WHEN THE SENTENCE ABOVE CALLED IT OPEN.** RYAN-DECISIONS
26.1: his word on 2026-09-30 was **"1. Warm."**, recorded as design revision 4's
action — *"Warm: the shared prior on `welcome` is Beta(4, 4) and rungs 4-5 cost 8
and 14; it learns downward from 'not now'."* So the ruling is the LATER statement
and design 3.6's rung table (12 and 20) is the stale half, not the reverse.
`RUNG_COST` now reads `0/1/3/5/8/14`, a test pins it to the ruling, and the code's
comment carries the correction.

Three things worth keeping. **Naming a discrepancy is not resolving it, and is the
wrong move when somebody already has** — the file this repo keeps for exactly that
purpose had the answer three days before this was written. The original code comment
**wrote the right answer down and then used the other one** ("the 'warm' line
records 12/20 moving TO 8/14, so 8/14 is the warmed value"), which is how a careful
note can still ship the wrong constant. And it was not academic: rungs 4 and 5 are
SPEECH, task 138 builds them, and a ladder priced 50 % high would have made the
robot speak less than the man asked for under a word that was specifically "Warm".

**No measurement in this file moves.** The simulated hour offers rungs 0 to 3 only,
whose costs are unchanged, so every band in section 6b stands exactly as recorded —
which is also why the error survived a receipt: nothing this task could run was able
to see it.

**Adding the cost made the `posterior` refusal unreachable, and that was worth
noticing rather than papering over.** Every cost is >= 0, so `act_p <= cost` fires
before `act_p <= 0` ever can. Collapsing them would have lost the difference a
census needs, between "wanted nothing" and "wanted something, but not enough for
THIS rung", so `posterior` is tested FIRST and means no drive at all, and `cost`
means there was drive and the rung was too expensive. **Epsilon then had to widen
to both**: they are the two forms of "the robot judged it not worth doing", which
is the judgement exploration exists to re-test, while `resting`, `speaking`,
`refractory`, `drawn_this_episode` and `rung_not_built` are RULES and an
exploration that overrode one would be exploring the robot's own constraints
instead of the person's welcome.

**Fault 2's fix is a budget, spent whether or not it fires.** At most one
exploration DECISION per person per rolling day, keyed by the day the wall clock is
in. Spending it on the draw and not on the success matters: otherwise a person
whose coin keeps coming up tails is re-drawn on every refusal for the rest of the
day, which is the per-decision rate again wearing a budget's name.

**And one placement correction the bench's own comment had wrong.** The first
version discounted the candidate's VALUE by the availability penalty and its
comment claimed that was "where the design puts it". Design 3.6 puts it on the
intrude side: `intrude = cost(r) x availability_penalty(p) x (1 - welcome)`. Both
placements make a focused person bid less, so band 3 -- which asks only about the
DIRECTION -- could not have told them apart, and only reading the formula could.
They are different claims: on the cost side the penalty scales what a rung must be
WORTH, so **a rung 0 glance stays free however busy the person is** (0 x 3 = 0),
and on the value side it would have charged a glance drive it never spends. A
glance at someone concentrating is the cheapest thing this robot does and the one
the design most wants it to keep doing. `decide` now takes
`availability_penalty` (default 1.0, so a caller that has not measured availability
pays the table's price rather than a penalty nobody took) and the test asserts the
penalty moves the FLOOR and leaves value, drive, gain and `act_p` untouched.

### 6b. The six bands

| # | band | result | verdict |
| --- | --- | --- | --- |
| 1 | 10 to 99 rung 0-2 acts per present hour, the 95 % interval of the mean inside the band | mean **14.06**, interval **[13.50, 14.63]** | **IN BAND** |
| 2 | counts non-increasing with rung, each adjacent pair a one-sided sign test at p < 0.05 | totals **440 / 428 / 257 / 179**, non-increasing. `1>=2` p = **2.8e-10**, `2>=3` p = **4.8e-8**, `0>=1` p = **0.168** (23 wins, 41 ties) | **TWO PAIRS IN BAND, `0>=1` NOT ESTABLISHED** -- reported as the pair, which is what the band's own test asks for |
| 3 | fewer initiations (rungs 2-3) in a focused hour than an idle one; direction is the prediction | idle **9.62**, focused **1.27**, **40 wins of 40**, 0 ties, p = **9.1e-13** | **IN BAND** |
| 4 | exactly 1 draw per (person, rung, episode); a point band, one violation falsifies | **0** of **1810** offered triples drew more than once; 1304 drew once, 506 never (refused) | **IN BAND** |
| 5 | 0 refractory hits | **0** | **IN BAND** |
| 6 | epsilon bids > 0 and under 1 per person-day | **4** bids over **60 person-days** = **0.0667** | **IN BAND** |

**Band 2's one pair, and why it does not separate.** The saturation is measured,
not asserted: acts as a share of the episodes offered are **0.917 / 0.892 / 0.535 /
0.373** at rungs 0 to 3. Rungs 0 and 1 are both pressed against the one-draw
ceiling, so at this arm's offer rate the CAP and not the rung's price is what
limits them, and the ladder has almost nothing left to separate them with -- which
also explains the 41 ties. The primary arm offers a candidate every tick with an
episode every ten minutes, so each (person, rung, episode) is offered about 2.5
times and a cheap rung draws on one of them nearly always.

**A SECONDARY ARM, WRITTEN AFTER SEEING THAT AND LABELLED POST HOC.** One episode
per tick removes the cap entirely (`draws_per_key_max` 1, with each triple offered
once), so the cost ladder is the only thing deciding: totals **1216 / 940 / 508 /
302**, and all three pairs separate -- `0>=1` p = **1.1e-5**, `1>=2` p = **1.5e-11**,
`2>=3` p = **1.1e-14**. **This replaces no reading.** It is evidence for the
MECHANISM behind the primary arm's one unseparated pair, and a bench that promoted
it to the band's answer would be choosing its instrument after seeing the result,
which is the thing pre-registration exists to prevent.

**The power line, as pre-registered.** n = 40 hours per arm, 80 interleaved; the
binding band is #3, which landed at 40 of 40 pairs -- far past the 70 % of pairs
the n was sized for, so it is not near the underpowered zone (50 to 70 % of pairs)
that would have been reported as untested. Band 6's arm carries its own line: at
the design's 0.05 per person-day, 60 person-days see at least one bid with
probability 1 - 0.95^60 = **0.954**, so a zero would have refuted rather than being
the expected outcome of too small an n; at the 20 person-days a first draft would
have used, a zero had probability 0.36 and would have refuted nothing.

**Band 6 needed its own arm because the hour arm cannot measure a per-day rate at
all.** Each simulated hour builds a fresh gate, so 80 hours hand out 80 daily
budgets across 3.3 simulated days: the instrument, not the rule. The day arm's wall
clock starts on an exact multiple of 86,400 so one simulated day is ONE day number
and no run straddles a boundary and gets two budgets. The hour arm's own epsilon
count (2) is carried in the output under a name that says it is not the instrument.

### 6b-i. The bench's gates, on the UNION, and the receipt that was voided first

| Gate | Exit | What it read |
| --- | --- | --- |
| `make lint` | 0 | `ruff` clean; shadow-lint **520 files** |
| `make test` | 0 | **7297 passed**, 23 skipped, 2 deselected, 1 xfailed, 387.44 s; 0 anchored `FAILED `/`ERROR `; the replay gate alone **3 skipped, 0 passed** |
| `make test-orders` | 0 | seeds 127297865 / 478934420 / 1293749199, each **7322 collected in 255 files**, 390.0 / 389.4 / 387.5 s |
| `make test-clock` | 0 | +30, +180, +400 days, each **"OK: the 5 known artefacts and nothing else"** |

One transient `--user` unit (`gates136union`, 22:49:57Z to 23:35:25Z) on a still
tree at `b87c506a`, cgroup confirmed outside the terminal scope, 0 dirty lines
before and after, and **zero pytest processes on the box at the start** by an
`argv[0]`/`argv[1]` census. Pushed as `f7fad6a2` after the final rebase, confirmed
by `merge-base --is-ancestor HEAD origin/main` rather than by the push's exit code.

**THE FIRST RECEIPT WAS VOIDED, NOT RED.** `gates136e` started on `ab63d3f3` and
had cleared `lint` when ten code files of gx10-1's landed on origin; a receipt on a
tree that is not the tree being pushed certifies nothing, so it was stopped through
its unit, its log kept as `gates136e-VOID-stopped-for-the-union`, and one receipt
taken on the union instead of two. The incoming code was the Makefile,
`brain/body/gaze_policy.py`, `perception/tick.py`, four files under
`deploy/model-performance-d9d10/`, and three test files; it was read as its own
call before the rebase rather than chained with it.

**Three numbers a reviewer should not misread.**

* **`anchored-FAILED` reads 3 on the test-clock log and that is its EXPECTED
  state**, not a failure: the Makefile echoes the artefact line once per offset.
  The verdict for that gate is `tools/pytest_clock_shift.py --check`'s own line,
  and the anchored count is the right instrument for the other three logs and the
  wrong one here.
* **shadow-lint stays at 520 although this commit adds a tracked `.py`**, because
  `bench` is in ruff's `extend-exclude` and shadow-lint's population is `git
  ls-files` minus those excludes. `bench/136/simulate_hour.py` is therefore never
  in the gate's population; it was linted by path separately (ruff clean,
  shadow-lint clean) rather than left unlinted because the gate cannot see it.
* **The replay gate SKIPPED on this box, both cases**, for want of the recordings,
  which live in gx10-1's `~/bench-archive/31/` outside the repo under the 5 MB
  rule. This commit touches no perception code, so nothing here is landed by the
  box that cannot run that gate -- but the skip is named, because 23 skipped
  against 22 is not a difference anybody reads.

**The count reconciliation.** 7322 collected in 255 files against D2 part 2's
**7317 in 255**: +5 = my 3 new gate tests (the cost ladder, the availability
penalty, the epsilon budget) and gx10-1's 2 in `test_social_gaze_policy.py` and
`test_quiet_gate.py`. And the +1 asymmetry that looked like a missing test until it
was chased: `make test` reports 7321 outcomes (7297 + 23 + 1 xfailed) where
test-orders collects 7320 selected, and `-m replay` reports **3** skipped where
`-m "not replay"` deselects **2**. Both are one **module-level** skip
(`tests/rules/test_perception_sev.py:81`, the detector's cv2 overlay), which is
reported in BOTH runs and is in NEITHER collection. The total is 7322 collected and
7323 reported outcomes across the two invocations, and nothing is lost.

**The final rebase used the docs-only exception** and the check was run rather than
assumed: the four commits that arrived during the receipt touched `CLAUDE.md`,
`docs/HANDOFF-PLANNING-SESSION.md` and `docs/RYAN-DECISIONS.md` and **no code path
at all**, so `make lint` on the union (green) is the requirement and the three
test gates stand. The read-dependency grep is the half worth recording: 150 lines
under `tests/` and `tools/` name those files and **every one is a citation in prose
or an assertion message**; zero are a read (`open`, `read_text`, a `Path`
expression). A grep for the filename alone would have refused a route the rule
allows, which is why gx10-1 amended the check to look for a read.

### 6c. What the bench says about the starting values, for planning and for Ryan

**At the design's starting values a person in FOCUS is very nearly unreachable
above rung 1, and curiosity cannot reach rung 3 at all.** The availability penalty
is 3 in focus, so the floors become 0 / 3 / 9 / 15, and curiosity's value tops out
at 8 (section 7), which at the lone-presence gain of 0.25 is `act_p` 10. Rung 3
focused needs more than 15: **no curiosity, at any salience, reaches it.** Rung 2
focused needs value above 7.2, the top tenth of curiosity's range. That is the
shape of idle 9.62 against focused 1.27, and most of the fall is rungs 2-3 going
away rather than thinning.

This is reported rather than tuned. It may be exactly right -- "do not interrupt
someone who is concentrating" is requirement 3's spirit and HRI 5's -- and the
ladder is not closed to everything: an obligation's value of 30 gives `act_p` 37.5
and reaches rung 3 focused, while an agenda item at the top of its range (12, so
`act_p` 15.0) lands exactly ON the floor and is refused, which is a boundary
somebody should decide on purpose. **No starting value was moved to make a band
pass**, and the two gate changes were faults (a missing cost table, a rate that was
a per-call probability), not tuning.

### 6d. What this bench does NOT say

As pre-registered: nothing about requirement 8 (posteriors diverging) or 10 (the
negative rate falling), both of which need weeks of real evidence, and nothing
about whether any of it reads WELL, which is Ryan's judgement on the robot. Added
by the run itself: **it says nothing about the pyramid at a REAL candidate rate**,
because the arm's offer rate is a guess (one candidate per tick) and it turned out
to be the thing that decided band 2's first pair. What the real rate is comes from
curiosity's and rhythm's own `candidates()` against real scene rows, which is a
measurement on gx10-1 after the knob goes on and not a simulation.

## 4. What is NOT here, and in what order it comes

1. **D2's move**: the formula, the dampers and the hard gates out of
   `mind/route.py` into `moment.py` with their tests; `match_intent`,
   `fire_intent`, `record_bind`, `TOLD_SILENT_RE` and `DURABLE_STATE` stay;
   `APPRAISE_JOB` and `ROUTE_JOB` unregistered under the knob. Its own commit
   and receipt, because it can break the live mind loop and because a refactor
   mixed with new features makes a bisect useless.
2. **The simulated-hour bench**, whose bands are pre-registered in this file
   BEFORE it runs, with the test that puts a result in each band and the power
   line beside the n. Not started, and the bands are not written yet — writing
   them after the bench would be the thing the HRI review asked us not to do.

## 5. Untested rules, named as untested

* **No candidate has ever reached a gate**, because the gate is D2. D1's
  candidates are produced and queued in tests and nothing consumes them yet.
* **No rung 2 or 3 has ever been sent by a decision** — `initiate` is driven
  directly in tests; what will call it is D2's draw.
* **The tick has never been heard.** `render: standin_tick` says the bank is not
  the designed one; whether the stand-in is tolerable is Ryan's ear after a Pi
  deploy that is not in any task yet.
* **Nothing has run with the knob on**, so D1's and D3's figures are this box's
  tests only.
