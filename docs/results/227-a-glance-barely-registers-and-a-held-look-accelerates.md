# 227: a glance barely registers, and a held look accelerates

Box: gx10-1. Brief: `docs/tasks/227-a-glance-barely-registers-and-a-held-look-accelerates.md`.
Serves `docs/architecture/personality.md` section 3.1 (focus on a person decays
with interaction, so the robot does not stare) and section 2.1 (attention is one
of the room model's readings). **Audit row moved: 3.1** (the focus inputs).
**Section 2.1's audit row is NOT moved by this push** and is byte-identical to
`origin/main`'s: it moves with **230** (gx10-2's, the room block's blind
clause), which was already inside a receipted tree when this record was
written, so the row is moved once rather than twice. Act one's yaw-ratio
publication is recorded against it there, and in section 14 here.

Ryan, RYAN-DECISIONS 93, verbatim: "then the tuning is wrong, I've barely looked
directly at it and it's done nothing at all except stare directly at me for 45
minutes" and "35 degrees is too wide. In my opinion as well, attentive should
accelerate. A brief glance should barely register. Prolonged looking for 5-10
seconds might strongly increase it's rate".

**PROVENANCE IS MARKED ON EVERY FIGURE** in one of three words, because this
file carries readings from three sources and two of them are not this box's
hands: *measured here* (gx10-1's own instrument, in this session), *agent-
measured* (one of gx10-1's two build agents, read back by gx10-1), *relayed*
(gx10-2 or the planning session, not re-measured here).

On origin at `45ca4ab8` (receipted tree `6de3e9e5`, no rebase), live from the
ordered restart of 2026-10-19 06:11Z. Two of brief 227's own published figures
did not survive the landing and are retracted in place below, in sections 2 and
4.

---

## 1. Step 0: the stare attributed to three layers, and the release line

**Measured here 2026-10-18 22:34:04Z to 22:47:51Z**, by a 15-second sampler
(`~/bench-archive/227/focus_curve.py`, 56 samples; its log and its correction
file are at `~/bench-archive/227/focuscurve.log` and
`focuscurve.CORRECTION.txt`). The sampler reads three live surfaces and nothing
else: `/health.social.moment` (`best_f`, `policy`, `policy_who`, `policy_sets`),
`/health.body.gaze_relay.policy` (`policy`, `glances`, `counts.passed`) and
`/health.body.gaze_relay.counters` (`frames_new`).

The stare has **three layers, and only the first is this brief's**:

1. **The look top-ups pin `F` above the follow edge.** Each attentive EPISODE
   added a flat `FOCUS_LOOK` 0.2 (`rows.py`, pre-227) — a third of the follow
   band — on the episode edge read as a drop in the scene's `attentive_since`.
   Steps 2 and 3 are this layer.
2. **`Follow` does not release at `FOCUS_FOLLOW_F` 0.6. It releases at
   `FOCUS_TRAILING_F` 0.25.** `render` (`moment.py:302-327`) returns
   `Follow(who)` from TWO branches: the ENGAGED openness, and the whole trailing
   band (`band()` at `:105-111`, 0.25 ≤ f < 0.6). So a full raise holds the head
   **814 s = 13.6 min**, not the 300 s = 5.0 min a reader of the 0.6 edge would
   predict. Measured here: eight consecutive samples through 0.6 (0.6600 down to
   0.5843) with `policy=follow` throughout and the decay clean at 395 to 436 s
   against the declared `FOCUS_HALF_LIFE_S` 407.07.
3. **The trailing band's missing asides**, which are brief 226's and not this
   file's. The trailing branch's own design promise is "follow, with a look aside
   every 6-12 s"; it is delivered as follow with nothing
   (`glance_aside_period_s` has no production caller).

**A WRONG EXPECTATION OF GX10-1'S, CORRECTED IN PLACE 2026-10-18 22:4xZ.** The
sampler printed `*** F CROSSED 0.6 ... the follow should release now` at
22:34:20.005Z. That line is a wrong expectation, not a wrong measurement: layer
2 above is why. Every `best_f`, `policy`, `implied_half_life` and STEP UP line in
the same log is sound, and the `*** POLICY LEFT follow` line at 22:47:51.262Z is
the honest instrument for the release. The correction was written beside the log
rather than by restarting the sampler, because the continuous series was worth
more than a tidy log. The consequence: the break-even look cadence for the
follow to END is against 0.25 and is **945.2 s**, not the 238.1 s that merely
caps `F` at the band edge. A 238 s refractory caps `F` at 0.6 and renders the
same policy.

The decay itself is exactly as designed — six `social.focus` pairs at 406.2 to
408.2 s against 407.07 (measured here). An earlier "7.5×" figure of gx10-1's was
two-point fits straddling a re-anchor and is withdrawn (recorded in brief 227).

### 1.1 The own-thought finding, withdrawn before the build (dated in place)

Brief 227 carried, 2026-10-18 22:4xZ, "the robot's own thought sets focus to
full": two `social.focus` rows 0.742 s apart where an `own_thought` row read
f=0.9988 against an add of `FOCUS_OWN_THOUGHT` 0.1 predicting 0.3271.
**WITHDRAWN by gx10-1 2026-10-18 22:42Z**: both rows are on an `anon:` key and
not his (`who` was never projected), so the pair is two rows of a stranger's
level and says nothing about the stare. It stays in the owed list, section 13.

The denominator that confirmed the real mechanism instead (measured here):
`social.focus` rows are BAND CROSSINGS — 782 of 782 carry `from_band`, the one
write at `moment.py:1376` inside `if was != now_band` — so the instrument is
`/health.social`, which read `focus_raised 494`, `looks_raised 73`,
`thoughts_raised 141`, `focus_rows 14`. **480 of 494 top-ups wrote no row at
all.** A census over `social.focus` would have counted 14 of 494 and called the
rest absent.

---

## 2. CORRECTION, dated in place: brief 227's "live median gap 46.1 s" does not reproduce

**AMENDED 2026-10-19 01:37Z (gx10-1's own figure, retracted by gx10-1).** Brief
227's confirmed heading carried "the live median gap between episodes is 46.1 s
(27 edges since 21:53:03Z, 2 of 26 gaps over 238 s)". It does not reproduce as
any cut of the same episodes. The step-3 agent re-measured from
`person.attentive_flip.prior_s` on his `id:` rung, 21:53:03Z to 22:43:44Z, and
the 31 holds reproduce the brief's published list exactly — so the subject is
the same and only the gap statistic was wrong.

All four cuts (agent-measured, re-read here):

| cut | n | median | mean |
|---|---|---|---|
| away gaps (not-attentive stretches) | 31 | 23.47 s | 52.25 s |
| episode START-TO-START | 30 | 64.64 s | 99.05 s |
| any-edge gap (both directions) | 61 | 22.55 s | — |
| any-edge over the first 27 edges (the published cut) | 26 | 16.23 s | — |

So "46.1 s" is not the any-edge cut either; the "2 of 26 over 238 s" clause came
from that cut, whose median is 16.23 s. **The sound figure is one episode per
98 s** — the start-to-start mean 99.05 s — which is the brief's OTHER figure and
does reproduce.

**WHY IT MATTERS AND IS NOT A TIDYING.** A raise is paid per EPISODE, so the
cadence `T` the equilibrium `F* = credit / (1 - 0.5^(T/407.07))` is a function of
is start-to-start and nothing else. The away gap and the any-edge gap count
instants at which nothing is paid. Brief 227's step-0 cost table ("today F*
1.000; floor 2 s saturating at 10 s 0.934; floor 5 s / 30 s 0.645; floor 10 s /
60 s 0.436") was computed at an even spacing taken from 46.1 s and is therefore
superseded, not carried. It is re-derived in section 6.3.

The conclusion the wrong cut supported did survive, and was re-derived rather
than inherited: `FOCUS_LOOK` 0.2 is 80 percent of the 0.25 release line, so no
ramp shape releases the head at this attention rate.

---

## 3. The departure measured: 54 min 42 s, and what the number is of

**Measured here 2026-10-18 22:50Z to 22:51Z.** Bounded at perception's
`tick_started` 21:53:03Z, the robot followed him **21:53:05.727Z to
22:47:48.143Z = 54 min 42 s unbroken**:

* 55 of 56 samples `policy=follow` (the 56th is the departure itself);
* `glances 0` throughout — the trailing band's asides never fired, which is
  layer 3 and brief 226's;
* `F` below the release line 0.25 **zero times while he was present**. The one
  sample under 0.25 is `best_f 0.0000` with `who` null, which is `best_focus`
  over an EMPTY present set and not a decay;
* released **3.1 s after `person.leave`** on his `id:` rung (22:47:48.143Z);
* eleven entries into the trailing band, lifted out every time before the
  release line;
* eight top-ups in 13.8 minutes (one per 103 s, matching the 98 s start-to-start
  mean); three of them (+0.1109, +0.1101, +0.0486) are the flat 0.2 truncated by
  the 1.0 clamp, so the visible step sizes UNDERSTATE the arrival rate;
* not a roster dropout: six `tick_summary` rows 22:45 to 22:50Z with
  `camera_ok 1` and 502 to 551 fresh frames each, and the post-repair migration
  count zero.

**His "45 minutes" was an underestimate.** The focus curve has been shown live
never to release while he is in the room.

### 3.1 REFINEMENT, dated in place 2026-10-19 01:3xZ: the TRACKED follow is ~53 min 45 s

Measured here in gx10-1's own sampler log, which had not been read this way.
`counts.passed` — the relay's count of face frames actually delivered to the
body — **froze at 27,067** before the policy released:

| sample | `best_f` | `policy` | `counts.passed` |
|---|---|---|---|
| 22:46:51.244Z | 0.9897 | follow | 26,947 |
| 22:47:06.247Z | 0.9650 | follow | 27,067 ← last increment |
| 22:47:21.254Z | 0.9425 | follow | 27,067 |
| 22:47:36.257Z | 0.9165 | follow | 27,067 |
| 22:47:51.262Z | 0.0000 | explore | 27,067 |

So the last face frame reached the body inside the 15 s window ending
22:47:06.247Z, and the policy stayed `follow` for about 45 s more with ZERO
frames delivered.

* **"54 min 42 s unbroken follow" stands as the POLICY's duration.**
* **The TRACKED follow — the head following a face actually arriving — is about
  53 min 45 s**, ending inside the window closing 22:47:06.247Z.
* "released 3.1 s after he left the room" is better written as: released 3.1 s
  after THE ROSTER DROPPED HIM, which was itself 42.1 to 57.1 s after his last
  delivered frame (the bound is the sampler's 15 s poll). He left the frame
  about three quarters of a minute before the row said so.
* The interval is what the roster's own constants predict: persistence starts at
  1.0 (`PERSON_SIGHTING_PERSISTENCE`, `persistence.py:125`), decays `dt/60 s`,
  and `person.leave` needs `age > PERSON_TTL_S` 30.0 (`:179`) AND `persistence <
  PERSON_FORGET_TH` 0.05 (`:186`), so the binding term is persistence reaching
  0.05 at 57 s.
* **It strengthens the release attribution.** The release was the roster
  emptying, not focus decay: `F` was 0.9165 one sample earlier, miles above
  0.25.

### 3.2 Which pairs of witnesses are independent, and which are not

**STATED RATHER THAN SMOOTHED, because the two pairs read alike in a verdict
sentence and only one of them is corroboration.**

* **The moment's `policy` and the relay's `relay_policy` are NOT independent.**
  They agreed across 55 of 56 samples, and that agreement is CONSISTENCY, not
  corroboration: the relay is installed WITH the policy the moment rendered, so
  they share an input. What carries the measurement is that each is a LIVE read
  of the current policy — neither is a latched field. (Checked explicitly
  against gx10-2's 224 latch finding: the sampler touches neither `body.pose`
  nor `gaze_target()`.)
* **The relay's frame counter and the roster's leave row ARE independent.** Two
  writers on two paths bracket his departure to the same ~15 s window — the last
  `counts.passed` increment in the window closing 22:47:06.247Z, and
  `person.leave` at 22:47:48.143Z, 42.1 to 57.1 s later, against a constant
  (0.05 at 57 s) that predicts exactly that span. That pair is the independent
  corroboration in this section.

---

## 4. The head's journey home, measured — and it retracts two claims at once

**Measured here 2026-10-19 01:4xZ.** gx10-2 said this needed the Pi and was
therefore OWED (relayed). It did not: the window is 2026-10-18T22:47 and the
rows were already in the store. 29 `body.pose` ledger rows, 22:47:01.001Z to
22:47:49.291Z.

Query: `ledger` where `json_extract(json,'$.event')='body.pose'` and `ts` in the
window. Instrument: displacement from rest (yaw 0.0; wire pitch −5.0 per
CLAUDE.md's body-pose rule, `+pitch_deg` being UP while the channels are DOWN),
**normalised to its value at T0 = 22:47:06.247Z**, the last `passed` increment.
No bearing is printed — the table is percentages of one displacement.

| t − T0 | \|yaw\| % | \|Δpitch\| % | policy | moving | who |
|---|---|---|---|---|---|
| −0.2 s | 81.5 | 42.3 | follow | F | set |
| +1.0 s | 18.0 | 32.6 | follow | F | set |
| +5.3 s | 12.0 | 24.2 | follow | T | set |
| +6.4 s | 5.4 | 11.0 | follow | F | set |
| *(no rows for 35.6 s — the row is EDGE-DRIVEN, so this is an absence of movement edges, not a sample)* | | | | | |
| +41.9 s | 0.0 | 0.0 | explore | F | null (edge=`who`) |
| +43.0 s | 23.4 | 21.1 | explore | F | null (explore scanning) |

**So the head was 82% of the way to rest 1.0 s after the last delivered frame,
95% at 6.4 s, and at rest by +41.9 s.** Both earlier claims about this interval
were wrong, in opposite directions:

* **GX10-1'S OWN, RETRACTED 2026-10-19 01:4xZ.** Section 3.1 above concluded
  "the head held an empty bearing for ~45 s" from the policy's duration. **Wrong
  by about 7×.** The policy held; the head did not. The policy's name is not the
  head's pose, which is the same fault family as reading a latched field for a
  live one.
* **GX10-2'S PREDICTION, REFUTED (relayed, measured here).** They predicted
  "held ~5.4 s, then drifting home from 5.4 s to ~35.4 s under CALM_HOLD". The
  constants they named are right and were verified here at body **0.8.10** (the
  shell IS the live Pi app, `body/src/body`):
  * `TARGET_TTL_MS = 400` — `perception/src/perception/gaze.py:198`
  * `FACE_LOST_DELAY_S = 5.0` — `body/src/body/motion/attention.py:59`
  * `CALM_HOLD_S = 30.0` — `body/src/body/motion/gaze.py:167`
  * and the instrument's fourth figure, the wire rest the displacement is
    measured from: yaw 0.0, pitch **−5.0 deg** (CLAUDE.md's body-pose rule, not
    a constant in this chain — stated so a reader does not go looking for it in
    `gaze.py`).

  But the DRIFT was essentially complete INSIDE the WAITING window, not across
  `CALM_HOLD`. `CALM_HOLD` was spent already at rest, not drifting.
* **The honest figure: the head's exposure to an empty bearing is about one to
  six seconds**, and it was measured at rest (0.0%) 41.9 s after the last frame.

### 4.1 It confirms gx10-2's 224 latch finding from this side, without looking for it

The rows at +1.0 s through +6.4 s carry `policy=follow` and a non-null `who`
while the head was already 82 to 95% home. **The row says "aimed at him" about a
head that had left.** `who` only goes null at +41.9 s, on an `edge='who'` row.
That is their non-null staleness, visible in gx10-1's own data.

### 4.2 CONSEQUENCE FOR 226, and it is worse than the version gx10-2 withdrew

"Time to notice he is gone is ~45 s, a floor on any gaze policy" **does not
survive**. The head relaxes off the bearing in about a second. A trailing-band
aside every 6-12 s buys nothing in departure latency, because the body has
already left the chair before the first aside would fire. Whatever 226's asides
are for — and section 1's layer 3 says they are for something — it is not
this. Routed to 226, not changed here.

---

## 5. Step 1: only his turn resets focus

`moment.his_turn_live(conversation)` is the whole discriminator, and
`_raise_focus` counts a refusal in a new `/health` field `focus_not_his`.

**THE BRIEF'S OWN FORM WAS NOT AVAILABLE AT THE CALL SITE, and the build agent
said so rather than approximating it.** Brief 227 step 1 asked for "a turn whose
`source` is in `HIS_TURN_SOURCES` (`row_keys`, the one owner)". At
`_raise_focus` there is no turn and no source to read: the scene publishes a
conversation STATE, and both states it fires on can be produced by the robot
talking to itself —

* `speaking` is `speaking_state.writer().describe()["busy"]`, a BARE BOOLEAN
  about the robot's own audio going out. It carries no source, no role and no
  session, so a presence greeting, a social remark and an inner-life remark are
  indistinguishable from a reply here.
* `to_robot` is `runs_in_flight > 0 or onset_busy` on `rows.SCENE_SESSION`, and
  both `social/submit.remark_turn` and the presence greeting
  (`mind_loop/loop.py:1155`) are submitted on that same `reachy` session, so
  each puts a run in flight and reads as his turn. (The inner life's own pass is
  already excluded on the session, by task 220.)

So the clause is built from the two readings that ARE evidence about him, both
already on the scene's row and both filtered by their own owner:

* `onset_busy` — the microphone's effective onset. Only a PERSON drives it.
* `since_last_turn_end_s` ≤ `rows.ENDED_QUIET_S` — the age of the newest `turns`
  row with `role=TURN_ROLE_HIS` AND `source IN HIS_TURN_SOURCES` on this session
  (`SceneTask._since_last_turn_end`, task 220). The robot's own rows carry
  `social`, `presence`, `iv_proposal*` or NULL and cannot reach it.

The window is `ENDED_QUIET_S`, **the scene's own definition of a conversation
being over** — not a new knob and not one of RYAN-DECISIONS 95's five. Inside it
the robot's reply IS his exchange, which is why step 1 needs no separate
allowance for a reply.

**`None` IS "NO EVIDENCE" AND ANSWERS FALSE** — fail-closed, the opposite
direction from a `.get(..., 0.0)` that would read every absence as a turn that
just ended.

The arm is a sequence of four states
(`test_ONLY_HIS_TURN_RESETS_FOCUS_a_greeting_and_a_remark_of_its_own_do_not`),
and **each middle arm asserts the level is UNMOVED *and* the refusal is
COUNTED**, so a fix that simply stopped raising altogether fails the last arm
instead of passing:

1. the presence greeting (a run in flight on `reachy`, no turn of his): level
   0.0, `focus_raised 0`, `focus_not_his 1`, policy `Explore`;
2. a social remark (`speaking` true, still no turn of his): level 0.0,
   `focus_not_his 2`;
3. an OLD turn of his at `2 × ENDED_QUIET_S`: level 0.0, `focus_not_his 3` —
   the arm that says the window is read, not the mere existence of a row;
4. his voice turn 0.5 s ago: level **1.0**, `raised_by = reply`,
   `focus_raised 1`, policy `Follow`.

So the greeting at 21:30:17Z and the remark at 21:30:56Z — which each reset
their own clock on him on the pre-227 tree — would now leave the level where his
last turn left it.

---

## 6. Step 2: a look is worth its held duration

`moment.look_credit(held_s)` replaces the flat per-edge `FOCUS_LOOK`.

    credit(h) = FOCUS_LOOK_FULL * x ** FOCUS_LOOK_CURVE
    x         = clamp((h - FOCUS_LOOK_FLOOR_S)
                      / (FOCUS_LOOK_FULL_S - FOCUS_LOOK_FLOOR_S), 0, 1)

### 6.1 The four numbers, each with its derivation

| constant | value | derivation |
|---|---|---|
| `FOCUS_LOOK_FLOOR_S` | 2.0 s | his "about a second or two". Under it a look earns **EXACTLY ZERO**, not "next to nothing" — a floor that still pays a fraction is a floor a high enough flap rate climbs through, which is the whole fault |
| `FOCUS_LOOK_FULL_S` | `ATTENTIVE_HELD_S` = 5.0 s | **derived, not picked**: the hold the scene already requires before it will call a look an OPENING (`rows.py:171`). One definition of "a held look" in the file, so the two cannot drift. It is the BOTTOM of his "5 to 10 seconds", which is the end that has to be honoured |
| `FOCUS_LOOK_FULL` | ≈ 0.6031 | `FOCUS_FOLLOW_F` carried back across the ramp window. One held look reaches the follow band |
| `FOCUS_LOOK_CURVE` | 2.0 | what "accelerate" is in arithmetic: `d(credit)/d(held)` is zero at the floor and greatest at saturation. A LINEAR ramp would pay a 3 s look a third of a full one; this pays it a ninth |

**THE 0.6031 IS DERIVED AND NOT A TUNED MARGIN, and the derivation is worth the
line because the obvious value is wrong.** The credit is paid in pieces as the
hold grows, so the first pieces have been DECAYING for up to
`FULL_S − FLOOR_S` = 3.0 s by the time the last one lands. A saturation credit
of exactly `FOCUS_FOLLOW_F` 0.6 therefore arrives at **0.5992** and leaves the
follow band unreached — measured by the build agent, not feared. Dividing by the
decay across the window makes the WORST case (every piece paid at the floor)
land exactly on the edge and the real convex case land just above it. The
correction is 0.51 percent: 0.6031 against 0.6.

The credit curve (agent-measured, re-derived here):

| hold | credit | band from silence |
|---|---|---|
| 1 s | 0.0000 | SILENT |
| 2 s | 0.0000 | the floor itself |
| 3 s | 0.0667 | silent |
| 4 s | 0.2667 | trailing |
| 5 s | 0.6031 | **FOLLOW** |
| 60 s | 0.6031 | saturated |

### 6.2 Three properties that are not arithmetic

* **IT IS A TOTAL, NOT AN INCREMENT**, so it is tick-rate independent:
  `_raise_for_looks` pays only `look_credit(held) − credited`, keyed per
  `(person, episode)` in `_attentive_seen` as `(attentive_since, credited)`. A
  1 Hz tick and a 5 Hz tick leave the same level. A per-tick amount would have
  made the loop period a focus knob — the "a rate over an edge-driven writer"
  fault waiting for the period to change.
* **A LOOK HAS NO DEFAULT AMOUNT.** `FOCUS_RAISED_LOOK` was REMOVED from
  `rows.FOCUS_RAISE_ADDS`, and its absence is the declaration: `raise_to` raises
  `ValueError` for a look with no `amount=`. A default of 0.0 or of the saturated
  credit would be the getattr-default fault in arithmetic — a caller that forgot
  to measure the hold would be indistinguishable from a glance that earned
  nothing, for ever and in the quiet direction.
* **A FAILED NOTE STILL MOVES THE CURSOR.** The `except` around `note()` writes
  `(since, credited)` back before continuing, because a failed note that left
  `credited` behind would pay the same hold again on the next tick.

`FOCUS_OWN_THOUGHT`'s **derivation moved and its value did not**: it was
`FOCUS_LOOK / 2.0` and `FOCUS_LOOK` is gone, so it is written as the property its
own comment already claimed — `FOCUS_FOLLOW_F / 6`, six thoughts reach follow —
which is the same 0.1 to within 9e-16. It is deliberately NOT re-derived from
`FOCUS_LOOK_FULL`: half of a full HELD look is 0.3, above `FOCUS_TRAILING_F`, and
a thought that starts the head trailing toward a person on its own is the one
thing that constant exists to refuse.

**RYAN-DECISIONS 46's three-looks rule survives a fortiori.** Three HELD looks
still reach follow, because ONE does. The other half of 46 — "a passer-by's
single glance does not capture the head" — moves from the COUNT to the FLOOR and
is carried more tightly than before: a glance earns 0.0 where it used to earn
0.2.

### 6.3 The equilibrium re-derived, and the finding: step 2 changes nothing observable in his regime

**Measured here 2026-10-19 02:3xZ, half-life 407.07, clamp 1.0.** The build agent
concluded "against his real episodes it is strictly worse than before, not
calmer". That is **OVERSTATED FOR HIS REGIME**, and gx10-1 re-derived it rather
than accept it. Mean credit per episode rises from 0.200 to 0.469 (24 of his 31
episodes are held past 5 s).

| T (episode start-to-start) | old F\* (0.2/edge) | ramp F\* (mean credit 0.469) |
|---|---|---|
| 46.10 s (the retracted figure) | 2.649 → **1.0** | 6.212 → **1.0** |
| 64.64 s (median) | 1.919 → **1.0** | 4.500 → **1.0** |
| 99.05 s (mean, reproduces) | 1.289 → **1.0** | 3.022 → **1.0** |
| 117.00 s (post-debounce, section 8) | 1.107 → **1.0** | 2.596 → **1.0** |
| 400.00 s (a sparse visitor) | 0.405 | 0.949 ← the real delta |
| 945.20 s (the old break-even) | 0.250 | 0.586 |

**SO IN HIS MEASURED REGIME OLD AND NEW ARE OBSERVATIONALLY IDENTICAL: both pin
`F` at the clamp at every cadence between 46 and 117 s.** And the decay AFTER
attention stops is identical by construction, because both start from a clamped
1.0 — 300.0 s to `FOCUS_FOLLOW_F`, 814.1 s to `FOCUS_TRAILING_F`. The agent's
pre-clamp figures (3.022 against 1.289) are the margin ABOVE the clamp, which no
observable depends on at his rate.

**WHERE THE RAMP IS STRICTLY BETTER, and it is exactly his complaint**: his four
shortest episodes (0.89, 1.02, 1.37, 1.73 s) earn **0.0000** where they used to
earn 0.2000 each; 2.19 s earns 0.0024 and 2.93 s earns 0.0580. "I've barely
looked directly at it" is the sub-2-second flapping, and it now earns **nothing
at all**. On the pre-227 tree, seven flaps in ten minutes left `F` at 0.893 and
the head still following 150 s later (agent-measured).

**WHERE IT IS WORSE**: a sparse visitor at T ≈ 400 s goes from 0.405 (trailing
band) to 0.949 (high band). **A regime nobody has measured on this robot.**

**DECISION, gx10-1's as owner: LAND IT.** The regression is confined to a cadence
no measurement on this robot has ever shown; the improvement lands exactly on
the flapping his complaint names; and the amplification of the LONG desk-facing
episodes is the detector's own honesty problem, which is step 3's cone and is
deliberately deferred to a day of data and his ruling.

### 6.4 A brief-internal contradiction the agent found and resolved correctly

Brief 227 step 0's cost table assumes a ramp SATURATING AT 0.2, while the three
pins and step 2's prose both require 0.6 ("saturates at the follow band"). The
agent implemented the pins and the prose — two independent statements — over the
one table. gx10-1 agrees: **the table was gx10-1's arithmetic and the pins are
Ryan's words.**

### 6.5 What `looks_raised` means now, and the counter-meaning note

`/health.social.moment.looks_raised` **counts the TICKS THAT PAID, not the
episodes**: a held look pays over several ticks of the ramp and a sub-floor
glance pays on none. `looks_raised 0` with people attentive still means the look
input is broken rather than a quiet room — the 142 Part 0 reading survives — but
a census that reads it as an episode count over-counts the long looks and misses
the short ones entirely. **The episode rate lives on `person.attentive_flip`.**
`describe()` carries the warning on the field.

New field this task: `focus_not_his` (section 5), to be read BESIDE
`focus_raised`. That climbing while this is flat is the fix working; both flat
with him in frame and speaking is the raise having stopped altogether, which is
the opposite fault and reads identically in `focus_raised` alone.

---

## 7. Two behaviour changes for Ryan's eye. Not blockers, and not ours to decide

**(a) ONE held look of five seconds now captures the head.** From a trailing
level, 0.25 + 0.603 = **0.853**, above `FOCUS_FOLLOW_F` 0.6. The old flat 0.2
could not (0.45, below 0.6). **So a stranger who stares at the robot for five
seconds gets followed**, where the pre-227 rule made it take three looks
(RYAN-DECISIONS 46). That is his own ruling — "prolonged looking for 5-10
seconds might strongly increase it's rate" — and not a loosening of ours, but it
IS new behaviour and he has not seen it yet.

**(b) A held look makes the robot LESS willing to speak to him, at the moment
his look creates an opening.** `_penalty_for` (`moment.py:2455`, task 139.5)
prices a want about a person in the HIGH focus band at `AVAILABILITY_FOCUSED`
3.0 against `AVAILABILITY_IDLE` 1.0 (`rows.py:370-371`) — **3×**. A held look
now reaches that band where a glance did not, so the five-second look that makes
him available also triples the price of the robot's want about him. The build
agent refused to touch `_penalty_for` (139.5's and RYAN-DECISIONS 38's) and was
right to refuse. Routed to him, unchanged.

---

## 8. Step 3, act one: the yaw ratio is published

**RULED 2026-10-18 22:49Z on gx10-1's read: the median yaw ratio that
`ATTENTION_YAW_MAX` is a threshold on was PUBLISHED ON NO SURFACE** — not on the
`attentive_flip` row (the flag only), not in any perception ledger row, not on
`room_now`, the scene, `/health` or `faces.json`. It lived in memory at
`track.py:505/754/763/817`. So the 31 episodes could not be re-cut and a live
sample had nothing to sample. (gx10-1 refused to derive a head pose from the
landmarks in `faces.json`, which are coordinates about his home.)

Act one publishes it, dimensionless and never a coordinate:

* on `person.attentive_flip`: `yaw_median`, `prior_yaw_median`, `prior_yaw_n`,
  and `version` — `ATTENTIVE_FLIP_SCHEMA = 2`, so the counter-meaning rule is
  carried on the row and a reader can tell which definition of "attentive" a row
  was written under;
* on `tick_summary`, one level down at
  `stage_counters.persons.<key>`: the bucket distribution and `yaw_n`.
  Deliberately NOT top-level keys, and deliberately absent from
  `TICK_SUMMARY_WRITES`, which `tests/rules/test_row_keys.py` asserts EQUALS the
  top-level keys `summary_row` writes;
* `prior_yaw_n` is **THE DENOMINATOR, on the row**: `prior_yaw_median` is `None`
  exactly when `prior_yaw_n` is 0, and the replay arm asserts that biconditional,
  so ABSENT and 0.0 are distinguishable on the row itself;
* the tally is a bounded COUNTER keyed on the ratio rounded to
  `YAW_TALLY_STEP` 0.001 with an over-bucket at `YAW_TALLY_CAP` 2.0, not a list
  of samples — a non-attentive state can hold for hours at 8 Hz inside a live
  unit;
* the bucket edges ARE Ryan's threshold table: `YAW_DIST_EDGES = (0.20, 0.25,
  0.30, ATTENTION_YAW_MAX 0.35, 0.47)`, the last two being today's enter bar and
  hysteresis bar, so "how many of his readings would a 0.25 cone have called
  attentive" is a sum of buckets over `n` with no interpolation and no second
  definition of the bar.

### 8.1 The first real distribution, and the table it implies

**Agent-measured on gx10-1's replay recording `34-c3-enter-dwell-leave`,
2026-10-19 02:5xZ to 03:00Z**, read back here from
`### MARKER 227-cone-agent ... yaw distribution`:

**n = 226** decision-window medians: `le_020` 128, `le_025` 22, `le_030` 3,
`le_035` 1, `le_047` 64, `gt_047` 8.

| cone | readings at or below | share of n | share of today's 154 |
|---|---|---|---|
| 0.20 | 128 | 56.6% | 83.1% |
| 0.25 | 150 | 66.4% | 97.4% |
| 0.30 | 153 | 67.7% | 99.4% |
| **0.35 (today)** | **154** | **68.1%** | 100% |
| 0.47 (hysteresis bar) | 218 | 96.5% | — |

So on this recording, narrowing 0.35 → 0.30 removes 1 reading of 154, → 0.25
removes 4, and → 0.20 removes 26. **A cone at 0.25 would change almost nothing
on this material.**

**THE CAVEAT IS THE WHOLE REASON ACT ONE PUBLISHES THE RATIO RATHER THAN TURNING
THE KNOB.** This is ONE recording of ONE person and it is **not his desk
posture** — it is an enter/dwell/leave sequence from the 34-C.3 archive. The
threshold table Ryan is to rule on is to be built from a DAY of his real desk
posture, which is exactly the population this distribution is not.

**THE CONE'S OWN AUDIT ROW STAYS EMPTY AND LABELLED** "not measurable until the
ratio is published", as brief 227 rules. `ATTENTION_YAW_MAX` is **unchanged at
0.35**. The arithmetic already bounds what the cone can buy: even two thirds of
the episodes removed leaves one per 294 s against a 945 s break-even, so the cone
makes "attentive" HONEST and does not release the head — which stays 226's.

---

## 9. Step 3, act two: a minimum away-time before a new episode counts

`ATTENTION_AWAY_MIN_S = 10.0` (`track.py`). Once the flag is attentive and the
median has risen past the hysteresis bar, the flag is held attentive until an
above-bar reading has persisted for this long. A drop and a return inside the
window is **the same episode continuing**.

**IT IS THE REPAIR OF `ATTENTION_YAW_HYST`'S OWN STATED INTENT**, which is
hysteresis in ANGLE where its comment ("so a momentary glance away doesn't flip
it", `track.py:147-150`) is about TIME. It is **not** a floor on how long a look
must be held to count: a 0.89 s look preceded by a long absence is still its own
episode, and discounting it is step 2's job.

**THE TWO KNOBS COMPOSE AND NEITHER IS REDUNDANT**: `ATTENTION_YAW_HYST` decides
WHICH READINGS COUNT AS AWAY AT ALL; `ATTENTION_AWAY_MIN_S` decides HOW LONG an
away reading must persist.

**WHERE 10.0 COMES FROM — the design's own number first.** `person.attentive_
flip`'s row note in `docs/rules/perception.md` section 3 and
`PeopleModel._attention_flips`' own docstring both already name the bar for a NEW
look: "the design's 'a look' opening is 'to true after >= 10 s not attentive'".
That bar was written as a CONSUMER's rule and left to a consumer that never
applied it — `prior_s` is on the row for exactly this arithmetic and no reader
does it. This is the same 10 s, applied where the episode is DEFINED instead of
where somebody was supposed to re-derive it.

**AND THE MERGE COUNT IS DRIVEN, NOT COMPUTED — the two methods disagree.**
Agent-measured, read back here: the away gaps from `prior_s` on his 31 episodes
are n=31, median 23.47 s, mean 52.25 s, min 2.48 s, max 264.38 s. Arithmetic on
the raw gaps says **six** are under 10 s (2.48, 3.31, 4.21, 6.58, 8.49, 9.52).
Replaying that `(gap, hold)` sequence through the real `TrackManager` merges
**five**: the 2.48 s gap is the FIRST episode's, and an episode with no
predecessor inside the window has nothing to merge into. **A count of short gaps
is not a count of merges**, and the gap-arithmetic figure would have overstated
the change by one. The product's figure is the driven one.

So 31 episodes become 26, and the arrival rate falls from one per 98.1 s to
**one per 117.0 s** over the same 3,041 s.

**THE COST, read off the same run**: every one of the five merged episodes was
ITSELF a short look (holds 1.02, 2.19, 5.57, 7.63, 9.32 s, all under ten
seconds). None of the five reads as a man leaving the robot's attention and
coming back to it. 12 s is the first value that merges a sustained look — it
takes 7, two of them held 21.13 s and 22.22 s across gaps of 10.16 and 10.83 s;
15 s absorbs a 281.80 s look into the 1.37 s flap before it. **So the cost cliff
is between 10 and 12 s and 10.0 sits under it.** There is NO empty band in the
gap distribution at 10 s — 9.52 s and 10.16 s are neighbours — so the
discriminator is the cost column and not a hole in the data. Said here rather
than implied.

`ATTENTION_AWAY_MIN_S = 0.0` is exactly the pre-227 behaviour by construction,
which is what the reverse-apply arm and the replay arm's "before" leg use.

---

## 10. Reverse-apply

### 10.1 Step 2 (brain), measured by the build agent and read back here

The reversal is one line inside `look_credit`, returning the pre-227
`FOCUS_FOLLOW_F / 3` flat credit. Harness, mutation diff and both sha256s are
printed either side; the restore is asserted on the result (`porcelain after
restore: []`).

**8 failed, 8 passed** under the reversal, each an anchored `FAILED`:

* `test_THE_AMOUNTS_ARE_DERIVED_FROM_THE_BANDS_not_chosen`
* `test_A_HELD_LOOK_RAISES_THE_LEVEL_THROUGH_THE_PRODUCTION_PATH`
* `test_PIN_1_A_ONE_SECOND_GLANCE_LEAVES_THE_BAND_SILENT`
* `test_PIN_2_FIVE_TO_TEN_SECONDS_HELD_REACHES_THE_FOLLOW_BAND`
* `test_PIN_3_SIXTY_SECONDS_HELD_DOES_NOT_EXCEED_1_AND_SATURATES`
* `test_THE_FLAGS_OWN_CADENCE_NO_LONGER_PINS_THE_HEAD`
* `test_A_HELD_LOOK_IS_ONE_EPISODE_AND_ITS_CREDIT_IS_BOUNDED`
* `test_LOOK_AWAY_LOOK_IS_TWO_EPISODES_AND_TWO_CREDITS`

Two of the reds are worth quoting because they say what the defect WAS rather
than that something changed: the cadence arm read
`paid2 > paid1` false — "the finer run did not sample more often: [(1.0, 1,
0.19830…), (0.25, 1, 0.19830…)]", a per-edge raise being blind to the tick rate
by construction — and the two-episode arm read 0.3949 against 1.0, two flat 0.2
raises where two full held looks clamp.

**A caveat on this arm, stated:** the step-1 reversal (`mutate.py step1`, which
deletes the `his_turn_live` guard) was run by the agent and its output was not
kept to a file. The step-1 property is nevertheless DRIVEN rather than asserted
in the shipped arm — arm 4 of
`test_ONLY_HIS_TURN_RESETS_FOCUS_a_greeting_and_a_remark_of_its_own_do_not`
requires his real turn to still set 1.0, so "it raises nothing any more" cannot
pass as the fix (section 5). Recorded as a gap in the EVIDENCE FILE, not in the
pin.

### 10.2 Step 3 act two (perception)

The arm's own timing was found to be under-asserted BY reverse-applying act two
and watching the arm stay green (commit `0bc7e24f`, "the two-knobs arm asserts
its TIMING, not only its end state"): an end-state-only assertion is satisfied by
a debounce that fires at the wrong instant.
`tests/rules/test_perception_tracker.py:565` drives a 0.89 s flap — the shortest
of his 31 measured episodes — against the pre-227 value as its red.

---

## 11. The replay arm: a WITHDRAWN green, and coverage printed per clause

**THE REPLAY ARM'S FIRST GREEN IS WITHDRAWN. The recordings do not contain the
subject.** Read 2026-10-19 after the arm went green:

* `34-c3-one-person` carries **ZERO** attentive episodes even at
  `ATTENTION_AWAY_MIN_S` 0.0 (flips 0, keys 0) — it SKIPS, out loud, rather than
  passing on two zeros, because a blind read is not a zero;
* `34-c3-enter-dwell-leave` carries exactly **ONE** episode, which never closes
  (`closed` 0, so `attentive_s` 0 on both sides).

So on these two recordings the **MERGE** property is NOT EXERCISED (a merge needs
two episodes and a gap; 1 → 1 satisfies "merged, never split" vacuously) and the
**ATTENTIVE-TIME** property is NOT EXERCISED (with no closing edge the clause
compares 0 against 0). Only "never erased" (after ≥ 1) carries content.

**That is a fact about the recordings and not a defect to fix** — there are two
sequences on this box and neither holds a second episode. What WOULD be a defect
is a green that hides it, so **the arm now prints its coverage per clause** and a
reader of a pass sees which clauses were exercised:

    ### MARKER 227-cone-agent 34-c3-enter-dwell-leave COVERAGE: merge NOT
    EXERCISED (before 1 episode(s); a merge needs 2), attentive-time NOT
    EXERCISED (before 0 closed episode(s))

**The merge evidence is named rather than implied, and it is not the replay**: it
is the measured cut of his 31 live episodes — **5 merged at 10 s, driven through
the real `TrackManager`** (section 9) — plus the unit arms in
`tests/rules/test_perception_tracker.py`.

### 11.1 The same shape from gx10-2's 230, quoted as theirs

**Relayed from gx10-2's 230 build 2026-10-19, not re-derived here**, and recorded
because it is section 11's fault in another file and it sharpens how a green is
read. Both arms that pin the camera wording — `test_context.py:947` and
`test_perception_room.py:385` — build **fresh** rows with `camera_ok=False`, so
under either ordering they take the camera branch. **Neither covered the
discriminating row, stale AND dark together**, which is the untidy fixture 230
adds.

**So the existing suite could never have caught that defect, and that is the
finding rather than a relief:** the suite was green because no arm held the
discriminating case, **not** because the code was right. Section 11 above is the
same sentence about 227's own replay arm — one episode that never closes cannot
exercise a merge — and the remedy in both places is the arm declaring what it
covered rather than passing quietly.

What the replay arm DOES carry, and it is not nothing: the recording is asserted
unchanged on both legs (sha256 of `manifest.jsonl` and `meta.json`, plus the
directory listing); the override is asserted to have TAKEN (the child prints the
value it ran with) rather than assumed; the report's size and sha16 are printed
BEFORE its exit code is read, because an empty instrument exits 0 and
`e3b0c442` is the sha256 of nothing; and act one rode the same run, with
`version == 2`, a non-null `yaw_median` on every flip row, the ABSENT/zero
biconditional on `prior_yaw_median`/`prior_yaw_n`, and `yaw_n > 0` on the persons
block — read as VALUES, because a row carrying the keys with nothing in them
would pass a presence check.

---

## 12. The receipt, and `make test-clock`'s first earned catch

Three receipts, and the first two are part of the record.

**gates227 — RED, STOPPED by gx10-1 2026-10-19 02:49Z.** Tree `c6757d52`, FULL
by `receipt_mode` (7 named reasons). `lint` 0; `test` **exit 2**,
anchored-FAILED 2; `test-overlay` 0; `test-orders` in flight at the stop. The
failure was a real defect in 229 and not a flaky test —
`test_the_recorded_sequences_carry_the_head_fetch_counter` read
`{'attempts': 0, 'skipped': 0, ...}` against a non-zero tick count on both
recordings. It is settled in results 229 section 7.1. **gx10-1's as much as the
agent's: an unrun arm was accepted and an hour-long receipt launched behind it.**
A script published unrun is a claim, not an artefact. The stop was verified by
effect (through the unit, cgroup gone, zero stray pytest by an argv[0..1]
census, Tier A 200 and never stopped).

**A BLIND INSTRUMENT OF GX10-1'S, in the same window.** A `tail -f` watcher was
armed on the WATCHER LOG with a wide failure alternation, and `four_gates.sh`
writes every gate to FILES in its output dir and almost nothing to stdout. The
log sat at 528 bytes for 22 minutes while four gates ran — **silence identical to
progress** — and the red had been in `receipt.txt` for 11 minutes when gx10-1
went and looked. The output contract was in `four_gates.sh`'s own header, which
had been read FOR THE INVOCATION FORM and not for where its output goes. Read a
tool's header for its BEHAVIOUR, not only its argv.

**gates227b — RED at +400 days, and this is `make test-clock`'s first earned
catch.** `lint` 0, `test` 0, `test-overlay` 0, `test-orders` 0, **`test-clock`
exit 2**; +30 OK, +180 OK, +400 **1 finding**. The finding is a **true positive
on new code**, not a stale artefact: `test_the_counter_survives_a_summary_row_
being_read_twice` read `outage_since` as `2027-11-23T04:20:12.884Z` then
`…885Z` across two reads of one row. At +0, +30 and +180 both reads happened to
round together and the tree was green. The defect and its repair are results
229 section 7.2.

**AND ITS OWN WORDING NAMED THE WRONG FAULT CLASS.** The gate printed
`1 CALENDAR FINDING(S): a literal the clock has walked past` and then
`a CALENDAR FINDING is a literal stamp a TTL, a window or an age is read
against`. This was not a literal the clock walked past — it was an instant
DERIVED at read time whose millisecond rounding differed between two reads. The
gate found the right thing and described it as the wrong kind of thing, which
for eleven minutes made it look like one of the five declared artefacts. Routed
as a wording defect in `test-clock`, not fixed here.

**gates227c — GREEN.** Tree `6de3e9e5`, FULL, 22 paths, 05:01:55Z → 06:09:32Z.
**sum-of-exits 0 over 5 gates** (lint 0, test 0, test-overlay 0, test-orders 0,
test-clock 0). Suite **9,480 passed / 16 skipped** (17 deselected, 1 xfailed),
**identical in all three `test-orders` runs**, replay set 5 passed / 2 skipped in
each. `test-clock` OK at all three offsets — "the 5 known artefacts and nothing
else" at +30, +180 and +400. dirty-lines 0 both ends; import-site 4 of 4 inside
the worktree; MIDGATE PASS own-cgroup=2, so the bracket zeros are readings and
not arithmetic; grid CLEAR; nvrm-in-window 0.

Against gx10-2's gates223 (9,419 passed / 14 skipped, relayed): **+61 passed,
+2 skipped**, the two skips being this box's three absent Qwen snapshots under
the glob-parametrize case. Compared as passed-plus-skipped with the skip set
named, because a bare passed count across two boxes is not a comparison.

---

## 13. The landing, the publish, and what is OWED

**PUSH**: no rebase. On origin **`45ca4ab8`**, tree `6de3e9e5`, 06:10:09Z.
Verified **by content and not by hash**: origin's tree id equals the receipted
tree id, and `ingest_head.py`, `social/rows.py` and `brain/row_keys.py` are
sha256-identical at origin and in the worktree.

**PUBLISH**: live tree `fed7e580` → `45ca4ab8`, porcelain 0. Quiet gate OPEN,
exit 0, all five clauses (his quiet 8,512 s; Tier A 200 at the port read from its
own argv; STT/TTS 401 = up-and-keyed). `restart_ordered.py`: brain first, **the
socket answered after 1.178 s on probe 2** (connect + get), then perception;
exit 0. The new child's own first row was read before calling it done:
`tick_started` **06:11:10.337Z**. Passengers live alongside 227 and 229: 221,
222, 223, 224.

**OWED, and it is the brief's step 4.** The publish read needs Ryan in frame and
the robot was resting with the Pi off at the landing. What is owed, with its
queries:

* the focus raises by reason over the first thirty minutes with him in frame
  (`/health.social.moment`: `focus_raised`, `looks_raised`, `thoughts_raised`,
  **`focus_not_his`**) — expecting no raise from a robot turn, and look raises
  only on holds past the floor;
* the `attentive_flip` count against the pre-landing twenty minutes' 32
  (`ledger` where `json_extract(json,'$.event')='person.attentive_flip'`), read
  on `version = 2` rows only;
* the longest unbroken `follow` and the `follow` share of the span;
* **the first real yaw-ratio distribution on HIS desk posture** — the day of data
  act one exists for, which section 8.1's n=226 is not;
* Ryan's own word on whether it still stares, which is his and goes to
  RYAN-DECISIONS 93.

**Owed oddities, carried from step 0.5's withdrawal and the night's reads:**

* the `anon:` key's 0.9988 under `own_thought` at 22:28:18.326Z — to be read at
  the writer, since an ADD of 0.1 cannot produce it and the key is not his
  (section 1.1);
* "time to notice he is gone" is about 45 s as a ROSTER quantity (section 3.1)
  and about one to six seconds as a HEAD quantity (section 4). Two different
  things with one English name; any future release tuning reads the one it
  means.

---

## 14. The record: `docs/architecture/personality.md`

**Audit row moved: 3.1** (`the gaze policy, rest scaling, the sleep pose`),
annotated LIVE and dated 2026-10-19 with 227's focus inputs. The planning
session wrote 3.1's and 2.1's PROSE at `ac728b55`; this file moved **one audit
row**, which is the division CLAUDE.md states.

**SECTION 2.1's ROW WAS DELIBERATELY NOT MOVED, AND THAT IS A COLLISION AVOIDED
RATHER THAN AN OMISSION.** 227 serves 2.1 as well as 3.1 (attention is one of
the room model's readings), so act one's yaw-ratio publication would ordinarily
have been annotated onto that row. It is not, because gx10-2's **230** (tree
`0dc86e5e`, receipt gates230 due 2026-10-19 06:50Z, relayed) already carries a
2.1 edit **inside a receipted tree** — they cannot change it without voiding
their gates and this record was not yet written, so the cheap side was gx10-1's.
Two sessions moving one row risks landing two contradictory statuses on it. So:

* **the 2.1 row in this push is byte-identical to `origin/main`'s** (verified by
  diffing every `^| 2.1 ` row against `origin/main`, same line numbers);
* act one's publication (`person.attentive_flip.yaw_median` /
  `prior_yaw_median` / `prior_yaw_n` with `version` 2, the `tick_summary` bucket
  distribution, `ATTENTION_AWAY_MIN_S` 10.0) **is recorded here, in sections 8
  and 9**, and goes onto the 2.1 row when 230 moves it;
* **229's camera-leg annotation travels the same way** (results 229 section 12).

The audit's `Dated` line carries both facts, so a reader of section 14 is not
left to infer the deferral.

**AMENDED 2026-10-19: THE TWO SENTENCES ABOVE ABOUT "WHEN 230 MOVES IT" ARE
STALE, AND THE DEFERRAL POINTED AT NOTHING.** 230 (`4494dd3c`) **added a third
`| 2.1 |` row** for its own claim rather than moving the existing one, so the
move both deferrals were waiting on never happened and neither annotation had
landed anywhere — `grep -c` for `227` and `229` across all three `| 2.1 |` rows
returned **0, 0, 0**. Both landed on **row 718**, Ryan's 2026-10-14 room-model
row, in commit `d29bfb69`, beside 225's clause, with rows 719 and 720 untouched
and proved byte-identical to `origin/main`'s; **results 225 section 9 item 3**
has the full account. **The cause was gx10-1's**: it raised a collision that did
not exist and yielded the row on that premise, and this deferral is the
consequence (gx10-2 has separately recorded that it accepted the premise without
running the one `grep` that would have refuted it, so the symmetry is on the
record from both sides; the premise was gx10-1's). The wording above is kept as
written because it was true when written: what changed is that the move it
deferred to was not a move.

**THE PROSE AND THESE MEASUREMENTS DO NOT DISAGREE, AND ONE SENTENCE IS NARROWER
THAN THE MEASUREMENT RATHER THAN WRONG.** 3.1 reads "a look is worth its held
duration, a glance barely registering and a look held for seconds counting
strongly, so attention is a ramp and not a tally of flips". A glance under the
floor earns **exactly zero**, not "barely" — which is stronger than the prose
claims and is the direction a reader would rather be surprised in. Left alone,
per the rule that a disagreement with the prose is a finding to route and not an
edit to make; routed to the planning session as a possible tightening, not as a
correction.

**The cone's row is deliberately NOT moved**: `ATTENTION_YAW_MAX` is unchanged at
0.35 and stays EMPTY and labelled "not measurable until the ratio is published",
as brief 227 rules.

---

## 15. Limits

* **One evening, one man, one desk.** The 31 episodes, the four gap cuts, the
  merge count, the equilibrium table and the 54 min 42 s are all 2026-10-18
  21:53Z to 22:48Z on one track. **None of it is a base rate**, and act one
  exists so the same cuts can be taken over a day before any constant turns
  again.
* **The yaw distribution (n=226) is one replay recording and NOT his desk
  posture** (section 8.1). The threshold table Ryan rules on is not built yet.
* **The even-spacing equilibrium is a model**, not a measurement: his gaps
  cluster. What is measured is that `F` never fell below 0.25 with him present.
* **The sparse-visitor regression (T ≥ 400 s) is unmeasured in both directions** —
  nobody has shown that cadence on this robot, so "worse" there is arithmetic
  and not an observation.
* **RYAN-DECISIONS 95's three knobs are untouched**: `FOCUS_TRAILING_F`,
  `FOCUS_LOOK`'s successor below the release line, and `FOCUS_FOLLOW_CROSS_S`.
  227 changes none of them without his word, and the length of the trailing hold
  (13.6 minutes to let go after the last exchange, 5.0 of them engaged) is his
  number to confirm or shorten.
* **226 is the relief for what he actually feels**, and 226 and 227 were ruled to
  be read together. Section 4.2 has already cut one of 226's stated motivations
  out from under it; the asides may still be right for another reason, and that
  reason is 226's to state.
