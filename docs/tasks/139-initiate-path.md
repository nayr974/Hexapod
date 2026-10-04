# Task 139: the initiate path, D2/D3/E3's missing consumer (code and tests on gx10-2; landed by gx10-1)

**Box:** gx10-2 builds; gx10-1 lands. **Written:** 2026-10-03T07:3xZ by the
planning session. **Results:** `docs/results/139-initiate-path.md`; raw under
`bench/139/`. **Why it exists:** on 2026-10-03 gx10-2 found, reading for E3.1's
site, that `Gate.decide` (`social/moment.py:937`) has no production caller,
`bid.initiate` is called only from `l4.py`'s INSTEAD route, and the only live
social path is C2's ANSWER (`MomentTask._answer_new_openings`, `:790`, to
`Answerer.answer`). D1 shipped candidates and the held queue, D2 the gate, D3
the acts, E1 the agenda, E3 the words, and nothing joins them: the robot as
built can only respond. This task is the junction. Every locator here was read
on 2026-10-03 and is re-read before use.

## What to build: `MomentTask` initiates

One method on `MomentTask` (`social/moment.py:691`), run from its existing
`tick` (`:751`) after `_answer_new_openings`, behind `BRAIN_SOCIAL_MOMENT`
(the knob the task already runs under), with these fixed points:

1. **Drain the candidates** at every tick: `agenda.collect` (`mind/agenda.py:
   503`, its items through `to_candidate` `:472`), `curiosity.candidates`
   (`mind/curiosity.py:153`) and `rhythm.candidates` (`mind/rhythm.py:391`),
   each called by the signature it has, never re-implemented; the three
   sources tagged on the candidate so a census can count by origin.
2. **One draw per episode, at an OPENING.** The gate is asked only when the
   scene carries an opening (131's `social.opening` rows, the same reader the
   answer path uses) or a candidate is an obligation (D1: obligations bypass
   the queue, `candidates.py:57` `Candidate`); never on a bare tick, never
   twice for the same (person, rung, episode). The episode id is the
   opening's, so `Gate.decide`'s one-draw bookkeeping (`_drawn`) does its job.
3. **The held queue is `Moment`'s** (`hold_candidate` `:443`, `flush_held`
   `:457`, cap 5, TTL 900 s): a candidate refused on AVAILABILITY only is
   held; at the next opening the held ones are flushed FIRST, oldest first,
   every gate re-checked (D1's rule); refused on anything else, it is dropped
   with its reason in the row.
4. **Perform the decision** through E3.1's `social/perform` (gx10-2, today):
   rungs 0-3 to `bid.initiate`, 4 and 5 to `l4.words`, the act row from the
   performer. This task adds no second performer.
5. **Order against the answer path:** answering comes first (design 4: "the
   robot is reciprocal from day one and its initiations are not trained by its
   answers"); in one tick, if an opening was ANSWERED, no initiation is tried
   in that tick for that person; the per-person cooldown after an act
   (`rows.py`, after `EPISODE_RUNG1_S`) applies to both paths from one row
   census (`social.act` by `who`), never two counters.
6. **Nothing here speaks:** rungs 4 and 5 reach `perform` only when
   `BRAIN_SOCIAL_SPEECH` is on, which it is not; with it off the decision is
   recorded refused `speech_off` (E3.1's row) and the initiate path's live
   effect is rungs 0-3, glances and antenna emotions, exactly D3's.
7. **Resting and speaking:** `Moment.rest_factor` (`:394`) already clamps the
   gain at depth > 0 (D2); a tick while `speaking` initiates nothing (D3's
   rung-3 refusal generalised); both asserted by sequence.

## Rulings 2026-10-03 07:48Z (gx10-2's questions, before a line was written)

- **Rhythm's candidates come from `mind.rhythm_now`'s ripened `deviations`
  (reading b):** `rhythm.candidates(expected, observed, now, scene)` needs two
  inputs the live `mind_rhythm` job (60 s, `rhythm.tick`) already computes,
  compares, ripens and writes; the task reads that row and asks rhythm for
  nothing it has not already decided. No second comparator, rhythm's own
  confidence gate respected, no change to rhythm. Point 1's "by the signature
  it has" is amended to this for rhythm.
- **The cooldown is the EXISTING `Moment._cooldowns`, not a census:** one
  counter already shared (set by `Answerer`, `bid.py:287, 324`; read at `:433`;
  reloaded from the row on restart with the gap subtracted, `moment.py:631`),
  so point 5's "never two counters" is already met and a census would change
  the answer path, which this brief rules out. The initiate path reads the same
  `Moment`'s cooldown. Point 5's census wording is withdrawn.
- Noted, no action: `rhythm.tick`'s docstring names `update_now`, a function
  that does not exist (the comparator IS wired, `tick_rhythm` to `rhythm.tick`);
  a comment naming a missing thing makes a live path look dead.

## RE-SCOPED 2026-10-03 08:34Z: the wiring comes first (gx10-2's retraction)

`MomentTask` is never constructed: `app.py` declares `social_moment` and
`social_answer` and reads them from the env, and nothing consults either; the
only social object built is `SceneTask` (behind `BRAIN_SOCIAL_SCENE`). So the
answer path is NOT live and the brief's premise ("the knob the task already
runs under") was false. RULED (a): 139 is the WIRING and then the initiate
method, one task, in that order: `app.py` constructs `Moment`, `Answerer`,
the social `Gate` and `MomentTask` behind `BRAIN_SOCIAL_MOMENT` (the answerer
behind `BRAIN_SOCIAL_ANSWER`), binds the task's feed to the scene's loop as
131 built it, and attaches its `run()`; knob off, NOTHING is constructed and
the app's start-up is byte-for-byte today's (a test on the constructed object
set); knob on, the task is attached and ticking (a test through the app's own
wiring function, never a hand-built task). The sync/async seam is ruled now:
`tick` stays synchronous and RETURNS the decisions it made; `run()` awaits
`perform` for each, so the answer path's existing tests stand and the
performer's `await` lives in the loop that already owns the task. The results
name the constructing line and the first `social.moment` row a knob-on boot
writes, and gx10-1's arming step line reads that row before calling the knob
armed. Landing on gx10-1 is an app.py change: worktree, four gates, gated
restart.

## Accepted 2026-10-03 08:42Z, gx10-2's four decisions inside the wording

1. "Held on availability only" is a `cost` refusal with `availability_penalty
   > 1.0`; a cost refusal at penalty 1 is a want not worth its rung, which no
   opening changes, and holding it would fill the queue for ever.
2. `tick` returns the row PLUS `decisions`; the STORED row stays exactly
   `MOMENT_KEYS` (`_load` refuses any other key set), both halves tested.
3. The speech knob is injected as a CALLABLE read at the moment of use;
   unreadable or unwired reads False.
4. `agenda.due` is asked once per tick with the moment derived from the SCENE
   (attentive if anyone attends, else `any`), never from one occasion's kind.
Also: the gate is passed in, one per process (`_drawn` and the epsilon budget
are per instance); the held flush re-gates through a new `candidates.from_row`;
the E3.1 tripwire test fired on the wiring as designed and now asserts exactly
one caller each for the gate and for `perform`, both in `moment.py`.

## Point 6 CORRECTED 2026-10-03 08:47Z, and 139.1 opened

Point 6's "the initiate path's live effect is rungs 0-3" is FALSE at the
current values: no rung 0-3 candidate can clear its cost (curiosity passes
`effective_salience`, 0 to 1 against section 7's 0 to 8; rhythm's flat 1.0
against a rung-3 floor of 5.0); only agenda items at rung 4 pass, and rung 4 is
speech. RULED: 139 lands as the junction it is, its sequences asserted with
candidates the economics admit (an agenda intention, an obligation) and this
finding in results 139 as what the junction exposed. **139.1 (gx10-2, after
139):** (a) curiosity's value becomes `effective_salience x 8`, section 7's
own scale (a fresh question at 4.0 clears rung 2 at 5.0 against 3.0, a decayed
one does not), the multiplier a named constant beside the design's line; (c)
rhythm gets a scale in section 7 derived from the ripened deviation's
strength into the same 0 to 8 units, written into the design in the same
commit with the arithmetic table above re-run as a test (every source's value
range printed beside its floor); the costs (b) stand, Ryan's at 4-5 and the
table's at 0-3. Not a daily cap, not a cost change.

## Landed 2026-10-03 11:28Z, and 139.1's rhythm ruling

On origin, verified here: 8f99b67f (the wiring and the path), 835ba217
(gx10-2's regenerated d9d10 records, naming the run id and 3a9ad747), d1d5577c
and 02306284 (results 139). Receipt gates139c on tree 7065269c: four exits 0,
7,607 passed, 24 skipped. Three chains for this task (green voided by eight
incoming code paths; red on gx10-1's per-box record; green pushed), about
2 h 20 m of box time, in results 139 s6a.

**139.1, rhythm (ruled, reading ii):** `Deviation` is `{kind, text}` and a
ripened entry `{kind, text, first_seen}`; there is no strength, and `compare`
discards the quantities it decided on. Rhythm's candidate value is a FLAT
`RHYTHM_VALUE = 6.0` in section 7's units: it clears rung 3's floor of 5.0 at
gain 0 and at a lone person's 0.25 (act_p 7.5), and sits under rung 4's 8.0 so
a rhythm deviation alone can never buy speech; the 600 s ripening is rhythm's
own confidence gate, so a ripened deviation is already real enough to express.
The number and the reason go beside section 7's line in the design and in the
code; a per-kind magnitude (how far `presence_p` sits below
`PRESENCE_UNEXPECTED_BELOW`, etc.) is named in the design as the thing to build
IF the arming shows rhythm never or always acting, never invented inside a
scale fix. Curiosity `effective_salience x 8` as ruled; the table as a test;
the costs untouched.

## 139.1's table found a third scale fault; 139.2 ruled (2026-10-03 11:40Z)

With curiosity x 8 and rhythm 6.0 landed (711938ac, gates1391 from 11:38:40Z),
the table (results 139 s7b) shows becoming 6 / loom 5 / reverie 4 against rung
4's cost 8 can NEVER act, and spool 7 clears only with a lone person present
(8.75 against 8.0). Design section 7 prices an agenda item 4 to 12 and section
3.5 says "pressure integrates: wants below threshold accumulate rather than
vanish"; the cause of NEVER rather than SLOW is `moment.py:1234` passing
`pressure=0.0` as a literal, D1's pressure never reaching the gate. RULED:
neither the values nor the costs move (raising the three would make the robot
speak more about everything; a non-speech way to raise an item is undesigned).
**139.2 (gx10-2, after 139.1 lands):** wire D1's pressure into the gate, the
per-candidate pressure from the candidates' own ledger (`add_pressure`,
`decay_pressure`, the 300 s half-life, 0.05 floor, 20.0 cap, all existing)
replacing the literal at `:1234`; the unreachable-set pin flips to the empty
set and a new table (results 139 s7d) gives each origin its TIME TO CLEAR at a
lone present person and at none, pre-registered before the run; a clock-
shifted sequence test shows a loom item refused on cost at t0 and admitted
once pressure has accumulated, and an obligation unaffected. The spool's
lone-person threshold is the gain working as designed and is named, not
changed. Bearing on the arming, carried into its brief: with speech on,
intention, ritual, spool, obligation, curiosity and rhythm can act today and
becoming, loom and reverie cannot until 139.2; a silence from those three is
the pricing, not the gate.

## 139.3 opened 2026-10-03 14:38Z: the social gate applies two of section 7's six dampers

Found by gx10-2 enumerating the dampers for s7d's clause 3 (40725c17): `Gate.
_dampers` (`moment.py:1281-1304`) applies only `POST_UNMUTE_DAMPER` 10 and
`W_CONVERSING` 20; told_silent (26, 600 s half-life, `TOLD_SILENT_RE`), recency
40, resting 22 x depth and quiet hours live in `mind/gate.py:136-176` for the
MIND LOOP and the social path never reads them. So a person who said "not now"
does not damp the initiate path at all, today, before 139.2 touches anything;
"the robot kept bidding after I told it to be quiet" is the complaint this
predicts. Rest is covered three ways without its damper (`_refuse` returns
`resting` at any depth > 0, `_initiate` returns `[]` at rest_factor <= 0, D2's
gain clamp); recency is covered differently (the 60 s per-person-per-rung
refractory by query and one welcome draw per episode); quiet hours are night-
as-energy by RYAN-DECISIONS 26.2 (and section 7 says 8 where the mind loop's
constant is 22, a two-number trap for whoever wires it). **139.3 (gx10-2,
after 139.2 lands):** the social gate applies told_silent with person scope
through `capture_told_silent`'s heard window, the mind loop's own 26 and 600 s
half-life, one spelling (`mind/gate.py`'s), both consumers importing it; the
damper-set test from 139.2 flips to include it with its magnitude against 8.66
(decays under the steady state after about 952 s, so clause 3 is re-derived:
a told_silent person is damped for the window the design meant and pressure
alone never outlasts it inside that window); a sequence test: told silent,
then an opening and a candidate that would otherwise clear, refused on the
damper for the half-life's span; strangers' told_silent held for the visit
only (design 3.10). Recency and quiet hours are NOT wired (covered, and
ruled, respectively), said in the results. Carried into the arming brief: the
told_silent measure (bids after a told_silent within 952 s, expected 0) does
not exist until 139.3.

## 139.2b ruled 2026-10-03 15:08Z: the pressure dict is bounded by AGE, never by a count of climbers

139.2 as committed (tree b592f8c4, under receipt) keeps the 32 highest
pressures and drops the rest on every press; gx10-1's store holds 207 open
curiosities (888 `note_curiosity` rows all-time, growing), so about 85 percent
of that robot's wants would be structurally unreachable, tying at the bottom
for ever, and an unreachable want's rows are identical to a slow one's. Who
climbs is decided by `_drain`'s order and curiosity's value sort: a policy
chosen by a memory bound. RULED: a bigger constant is not the fix (207 is
today's figure). **139.2b (gx10-2, its own small commit after 139.2 lands,
before 139.3):** the pressure dict is bounded by AGE, the same eight
half-lives (2,400 s) the last-seen stamps already use, so a want not offered
for that long is forgotten and every want in rotation climbs; the only count
bound left is a SAFETY ceiling far above any realistic rotation (1,024), and
reaching it is a logged WARNING row (the dict's size and the oldest age), never
a silent trim. Tests: a rotation of 300 wants each offered once per opening
all reach their predicted clearing time (the s7f discrete scheme) with no
starvation; a want unoffered for eight half-lives is gone; the safety ceiling
logs and is seen to log. The pool's size (207 open curiosities) is a separate
question for the curiosity faculty, recorded, not this task's. The 139.2 bound
that was wrong (stamps capped by count, evicting the oldest-seen want, which
in a round-robin larger than the cap is the one about to be offered, so
NOTHING accrued, found by the mutation audit under a cap test with no gap)
is recorded as the family's example: a bound on a set the policy walks is
driven with a rotation LARGER than the bound before it is trusted. Clause 1's
replacement (an exact match against the discrete scheme written from the
published constants, five of seven cells late by one to three ticks against
the continuous integral, results 139 s7f) is accepted as recorded; the
band was not moved.

## 139.3 ruled GLOBAL (2026-10-03 18:36Z): told_silent has no person in the writer

`capture_told_silent` (`route_effects.py:428-437`) writes ONE global stamp,
`told_silent_at`, from heard rows whose speaker is the raw diarizer tag
(`turns.speaker`, `binder.py:14-40`), not a person; a person-scoped damper
would need a tag-to-pid-to-roster-key join that nobody has built (two of its
three writers per-turn only; the pid/roster-key suffix trap in CLAUDE.md).
RULED: the social gate applies told_silent GLOBALLY, route's one stamp, the
mind loop's 26 and 600 s half-life in one spelling, which is design section
7's clause as written (no person in it) and what saying "not now" in a room
means. The brief's "person scope through capture_told_silent's heard window"
and "strangers for the visit only" are withdrawn. Person scope is the named
conditional: built only if the arming shows the global damper suppressing
bids to someone who never said it (needs two people present), as its own task
with the three-hop join and a census on gx10-1's store; a presence-scoped
version is an inference and is labelled one; never inferred from a diarizer
tag inside a damper. Clause 3 becomes "pressure never outlasts a told_silent
inside its first ~950 s (26 decays under the 8.66 steady state at about
952 s), after which the damper has decayed by design", asserted as the
crossing, not the slogan. The sequence test fails on the pre-139.3 gate (a
"not now", an opening, a clearing candidate, today's gate bids anyway). The
AST tool's docstring sentence rides 139.3 as its own commit.

## 139.5 opened 2026-10-04 00:19Z: Ryan's "looser" on focused curiosity (RYAN-DECISIONS 38)

Offered three settings for what the robot's own curiosity may do while he is
focused: leave it (glances, barely a curious look, never a sound), looser (the
occasional small sound), stricter (nothing). Ryan: "looser". **139.5 (gx10-2,
after 139.4, the wording commit and 139.6):** under the focused state a
curiosity at full strength (value 8.0) can afford rung 2 (cost 3) and NOT
rung 3 (cost 5); made in the gate's focus term (the availability penalty or
the focused gain, one spelling, read from `mind/gate.py` and `moment.py`),
never a new constant or a cost change; design section 7 records his ruling
with the date; sequence tests (a focused person present, an armed curiosity
offered: rung 2 admitted, rung 3 refused on cost; unfocused unchanged); the
simulated hour's focused column re-run against results 136's bands with any
band that moves named as this ruling's effect; the first week's small sounds
while he is focused read on his turns and put to him if they grow.

## 139.6 opened, and the answered-skip scoped to the PERSON (2026-10-04 00:19Z)

The arming's first hour (results 130 s5.8 addendum): the initiate path produced
nothing because `_initiate` is asked only at an opening or for an obligation
(`moment.py:977-981`), every opening since the restart was an attentive one the
answerer answered at rung 0, and `moment.py:1020-1024` then skips the WHOLE
occasion whose person was answered this tick. So the gate was never asked,
which from outside is indistinguishable from the gate refusing: the counters
live only in `describe()`, emitted twice (built, attached); `/health` has no
`social` block; a refused or skipped decision writes no row (`perform.py:66`
returns not_chosen, `rows_act` only on a performed act). The SEV
`filtered_absent` family across the whole path. RULED, both gx10-2's, ahead
of 139.5: (1) **139.6:** one `social.initiate` row per OCCASION carrying
counts and slugs only (occasion kind, skipped_answered, drained_by_origin,
decided, refused_by_reason, held), answering "was the gate asked", which the
arming's measures cannot be read without; no words, no per-want detail. (2)
The answered-skip is scoped to the answered PERSON, not the occasion: an
initiation aimed at that person this tick is skipped (the design intent, not
talking over the exchange just joined); an obligation, a candidate aimed at
someone else present, and an untargeted candidate (rhythm's `target=None`)
proceed to the gate; design section 4's sentence reworded. Sequence test: an
answered opening with a lone person skips his curiosity and admits an
untargeted rhythm candidate. The rung-2 prediction is testable only at an
occasion the answerer declines or on an untargeted candidate (s5.8).

## Tests, under the repo's rules

Fixtures by calling the writers (131's opening writer, the drives' tick,
`agenda.add`); the SEQUENCE "scene quiet, candidate present, no opening: no
draw; opening: one draw; same episode again: no second draw; new episode: a
draw" on the task's own `tick`, not on `Gate.decide` alone; the held queue
"refused on availability, held; opening 10 min later: flushed first and
re-gated; a second candidate refused on cost: dropped with reason"; the
obligation bypass; "opening answered this tick: no initiation for that
person"; speaking and resting initiate nothing; knob off: `tick` is the
pre-139 tick (the 21/22/22/23 job table unchanged, and the answer path's
existing tests untouched and green); every candidate source counted by origin
in the row; the mutation audit on a green baseline with anchors asserted 1; the
four gates on a still tree, the receipt retaken on the union, the skipped
replays named. And the thing this task exists for, asserted in prose in the
results: for each of `Gate.decide`, `bid.initiate`, `l4.words` and
`social/perform`, the production caller named by file and function, read from
the tree, not from this brief.

## The simulated hour, re-run

`bench/136/simulate_hour.py` drives `Gate.decide` directly and so never
exercised this path. Re-run it THROUGH `MomentTask.tick` (a second harness
under `bench/139/`, the first kept as the control) against results 136's
pre-registered bands; a band that moves is a finding about the junction, not a
reason to re-fit the bands.

## Measure at the arming (gx10-1, later)

With `BRAIN_SOCIAL_MOMENT` armed: initiations per hour by rung and by origin,
held-queue depth and flushes, refusals by reason, and the answered-to-initiated
ratio; read against results 136's bands over the first day. Rungs 4-5 stay
unreachable until `BRAIN_SOCIAL_SPEECH` is armed on its own measure (138).

## Not in scope

G1 (receptivity; it needs this path to measure the initiated half, which is
why 139 precedes it), F, the Pi, any change to the gate's formula or to the
answer path's behaviour.
