# 227: a glance barely registers, and a held look accelerates

Box: **gx10-1** (REASSIGNED 2026-10-18 22:42Z by locality: `moment.py`, `rows.py`, `scene.py`
and `perception/track.py` are imported by its live units; the detector, the camera,
the 15-second focus sampler and the complaint are on its box; the replay arm and the
publish are its own). Ahead of 225 (the stare is live; the boot race is latent until
the next reboot). Author: the planning session,
2026-10-18 22:3xZ, on Ryan's rulings tonight, verbatim: "then the tuning is
wrong, I've barely looked directly at it and it's done nothing at all except
stare directly at me for 45 minutes" and "35 degrees is too wide. In my opinion
as well, attentive should accelerate. A brief glance should barely register.
Prolonged looking for 5-10 seconds might strongly increase it's rate"
(RYAN-DECISIONS 93). Serves **`docs/architecture/personality.md` section 3.1**
("focus on a person decays with interaction, so the robot does not stare"),
**section 2.1** (attention is one of the room model's readings) and section 14's
rule. Third person throughout.

## The inputs today, read in the tree (origin 3fee7678)

The head's focus level per person (`Moment.focus_of`, decaying with half-life
`FOCUS_HALF_LIFE_S` 407 s, following at or above `FOCUS_FOLLOW_F` 0.6 and
letting go below `FOCUS_TRAILING_F` 0.25) is raised by three inputs:

1. **A turn by EITHER party sets it to 1.0** (`_raise_focus`, `moment.py:2807-
   2830`, "a turn by EITHER PARTY raises focus to 1.0"; `FOCUS_ADDRESSED` 1.0,
   `rows.py:402`, "an addressed utterance, or a reply of the robot's"). So the
   robot's own greeting at 21:30:17Z and its remark at 21:30:56Z each reset its
   own clock on him: the robot's rows read as a person's, the family 219 and 220
   closed elsewhere.
2. **An attentive EPISODE adds `FOCUS_LOOK`** (0.2, a third of the follow band;
   `_raise_for_looks`, `:2882-2928`, one raise per episode edge read as a drop in
   the scene's `attentive_since`). The episode is perception's flag: median yaw
   ratio over a 1.5 s window at or below `ATTENTION_YAW_MAX` 0.35, "a head within
   roughly 35 degrees of the camera" (`track.py:141-145`), held until 0.47
   (`ATTENTION_YAW_HYST` 0.12). A person at a desk facing the robot satisfies it
   most of the time, and its flapping is a run of "looks": 32 `person.attentive_
   flip` rows in the twenty minutes after 21:53Z while, in his words, he barely
   looked at it. A flag edge is not a look, and a one-second glance earns the
   same 0.2 as ten seconds of looking.
3. **An answered bid adds 0.3**, and the robot's own thought half a look.

The scene already publishes the held duration (`attentive_since`, `scene.py:
302-320`) and already uses a 5 s hold for its own attentive OPENING
(`ATTENTIVE_HELD_S` 5.0, `rows.py:171`), so the quantity his ruling wants is on
the row today and read by one consumer.

## WITHDRAWN 2026-10-18 22:42Z (gx10-1's own retraction): the own-thought finding below rested
## on two rows of an `anon:` key, not his (`who` never projected); it stays only as an
## owed oddity. THE STARE'S MECHANISM IS THE LOOK INPUT, this brief's original premise,
## confirmed with the denominator: `social.focus` rows are BAND CROSSINGS (782 of 782
## carry `from_band`, the one write at `moment.py:1376` inside `if was != now_band`), so
## `/health.social` is the instrument: `focus_raised 494`, `looks_raised 73`,
## `thoughts_raised 141`, `focus_rows 14`, 480 of 494 top-ups wrote nothing. The decay
## is exact (six pairs 406.2 to 408.2 s against 407.07). Each attentive EPISODE adds
## 0.2 (`track.py:818` to the roster to `scene.py:660-664` to `moment.py:2917-2921`,
## joined at the millisecond twice); the equilibrium `F* = 0.2 / (1 - 0.5^(T/407.07))`
## crosses 0.6 at T = 238.1 s and the live median gap between episodes is 46.1 s (27
## edges since 21:53:03Z, 2 of 26 gaps over 238 s), so a man in a chair pins F above
## [AMENDED 2026-10-19 01:37Z: the 46.1 s DOES NOT REPRODUCE as any cut of the same 31
## episodes (gx10-1's own figure, relayed; its step-3 agent re-measured from
## `person.attentive_flip.prior_s` on the `id:` rung, 21:53:03Z to 22:43:44Z, the 31
## holds reproduced exactly): away gaps median 23.47 s (n 31, mean 52.25); episode
## START-TO-START median 64.64 s, mean 99.05 s (n 30); any-edge median 22.55 s (n 61);
## the '2 of 26 over 238 s' is the any-edge cut over the first 27 edges, median 16.23.
## The sound figure is 'one episode per 98 s' (start-to-start mean 99.05). The ramp
## costing below rests on the wrong cut and is RE-DERIVED by the step-2 arm on the
## start-to-start cut, the cut named in the test's own text; results 227 carries the
## four cuts and the correction. The conclusion may survive (FOCUS_LOOK 0.2 is 80
## percent of the 0.25 release line) and is re-derived, not carried.]
## the follow edge indefinitely; a forward simulation of +0.2 per edge reproduces
## three spot samples within 0.0007. The suite's 211 tests pin single episodes and
## fixed counts and NONE asserts anything about the episode ARRIVAL RATE, which
## decides whether Follow ever releases. The heading below is kept as the record.

## The release defect, attributed (gx10-1, 22:4xZ): THE ROBOT'S OWN THOUGHT SETS
## FOCUS TO FULL (WITHDRAWN, see above)

The decay is exactly as designed (implied half-lives 381, 438, 407 s from the
15-second sampler against the declared 407.1 s; the earlier 7.5x was two-point fits
straddling a re-anchor and is withdrawn). What holds the stare: `own_thought`,
declared as an ADD of `FOCUS_OWN_THOUGHT` 0.1 (`rows.py:471-475`'s `FOCUS_RAISE_ADDS`;
the constant's own comment at `:447-455`: 'a thought is evidence about the ROBOT ...
it should colour where the head rests and never capture it; at 0.1 a thought alone
never reaches even the trailing band'), behaves as a SET to 1.0. Two `social.focus`
rows 0.742 s apart: 22:28:17.584Z `look` f=0.2274 (high to SILENT, the release one
tick away), 22:28:18.326Z `own_thought` f=0.9988; an add of 0.1 predicts 0.3271 (error
0.67), a set to 1.0 decayed 0.742 s predicts 0.9987 (error 0.00006). `raise_to`
(`moment.py:150-178`) has two branches, `if reason in (ADDRESSED, REPLY): return 1.0`
else the adds table, so either a thought reaches the turn branch with a wrong reason
while the row's `raised_by` is written from another variable, or the thought path
bypasses `raise_to` and sets 1.0 itself; the two have different fixes and gx10-1's
agent names the line. The inner life thinks every 60 to 110 s in `reachy-iv`, and 1.0
takes 300 s to fall through `FOCUS_FOLLOW_F`, so a faculty that thinks more often than
every five minutes holds the head on him permanently with nobody looking at anybody.
The seven top-ups since 21:53:03Z: reply 2 (legitimately 1.0, the robot's spoken reply
to him is an exchange), addressed 1, look 3, own_thought 1 (the one whose label and
value disagree). The detector hypothesis stays refuted as the stare's CAUSE (28
attentive flips against 3 look raises) and stays miscalibrated for its own reason.

STEP 0.5 IS WITHDRAWN with the finding; the `anon:` key's 0.9988 under `own_thought`
(22:28:18.326Z) goes to results 227's owed list as an oddity to read at the writer.
Step 1's refinement stands: the robot's REPLY to his turn may set 1.0 (one exchange,
his turn already did); a robot-INITIATED utterance (a greeting, a remark) may not.
STEP 2 GAINS THE MISSING ARM: N attentive episodes at a stated cadence (the live 46 s)
for ten minutes, each a short hold under the floor, then silence, asserting
`focus_of(who) <= FOCUS_FOLLOW_F` inside 300 s of the last one; red today, for his
reason. gx10-1's three alternatives (a 238 s per-person refractory, which breaks
`FOCUS_LOOK_REACHES` and reds RYAN-DECISIONS 46's pin; a minimum away-time of about
60 s before a new episode counts, measured to keep 6 of 27 edges with peak F 0.557;
denying looks the follow band, which contradicts 43) are recorded in the results and
not built: the ruled ramp releases the follow without re-opening 43 or 46 (a short
episode adds next to nothing; three HELD looks still reach follow). The away-time
hysteresis is the detector's own stated intent (`track.py:147-150`, 'so a momentary
glance away does not flip it', hysteresis in angle where time was meant) and may be
taken in step 3 if the narrowed cone alone leaves sub-2 s episodes.

## Three layers, not one (gx10-1's step 0, 2026-10-18 22:43Z)

`Follow` DOES NOT RELEASE AT `FOCUS_FOLLOW_F` 0.6. `render` (`moment.py:302-327`)
returns `Follow(who)` for the ENGAGED openness AND for the whole trailing band
(`band()` at `:105-111`, 0.25 to 0.6), so the head follows until F falls below
`FOCUS_TRAILING_F` 0.25: 814 s (13.6 min) from a full raise, not 300 s; measured live
by the 15-second sampler, eight consecutive samples through 0.6 (0.6600 to 0.5843) with
the policy `follow` throughout and the decay clean at 395 to 436 s. By design: the
trailing band is where the look-asides were to live ('follow, with a look aside every
6-12 s'), delivered as follow with nothing. So the stare has three layers: (1) the look
top-ups pinning F above 0.6 (this brief's steps 2 and 3); (2) the release at 0.25, so
the break-even between looks for Follow to END is 945 s, not 238, against a measured
median gap of 46 s; (3) the trailing band's missing asides (brief 226). A ramp alone
leaves his last reply holding the head 13.6 minutes, 8.6 of them in a band whose
design says glancing away. RULED: 226 and 227 are read TOGETHER at the publish (gx10-1
takes both reads in one window, whatever order they land), and the length of the
trailing hold (13.6 minutes to let go after the last exchange, 5 of them engaged) is put
to Ryan as his number to confirm or shorten (`FOCUS_TRAILING_F` or the cross), not
changed here. The sampler's 'F CROSSED 0.6, the follow should release now' marker was a
wrong expectation of gx10-1's and is corrected in its log.

## The ramp costed against his real episodes (gx10-1's step 0, 2026-10-18 22:46Z)

31 attentive episodes in 21:53:03Z to 22:43:44Z (3,041 s), holds in seconds: 0.89 1.02
1.37 1.73 2.19 2.24 2.93 | 5.57 6.29 7.11 7.63 8.92 9.32 | 12.95 14.42 19.5 21.13 22.22
22.65 23.94 24.05 28.5 41.52 48.51 64.0 68.64 74.5 103.28 118.07 156.17 281.8; under 5 s
7 (23 percent), 5 to 10 s 6, over 10 s 18 (58 percent); mean 38.8 s, one per 98 s;
control, the pre-cut healthy window, 36 episodes, mean 83.5 s. THE SHORT EPISODES THE
RAMP DISCOUNTS ARE THE MINORITY. Costed by the even-spacing equilibrium against the
RELEASE line 0.25: today (+0.2 each) F* 1.000; a ramp with floor 2 s saturating at 10 s
0.934; floor 5 s saturating at 30 s 0.645; floor 10 s saturating at 60 s 0.436 [these
four F* were computed at an even spacing taken from the 46.1 s figure above, which
does not reproduce; superseded by the step-2 arm's recomputation on the
start-to-start cut, results 227]; every
shape stays PINNED above 0.25, because `FOCUS_LOOK` 0.2 is 80 percent of the release
line, so one full look alone lands a hair under release and two within several minutes
hold it; the break-even gap for release is 945 s against his sparsest plausible ramp's
293 s. SO THE RAMP BUYS A CALMER F AND NOT A RELEASED HEAD against this attention rate;
what he feels is relieved by 226's asides (whether the head ever looks away while
pointed), the trailing branch's own promise. Limits of the model: even spacing (his gaps
cluster; the sampler will say whether F ever dips below 0.25 between bursts); the ramp
shapes are gx10-1's reading of his words; one evening with one man at a desk is not a
base rate. NOT YET COSTED: step 3's narrower cone, which is the intended discriminator
between a face that is merely frontal and a face turned to the robot; gx10-1 is asked
to re-cut the 31 episodes by their yaw ratio at tighter thresholds, since a cone that
removes the desk-facing episodes changes the table above before any knob does. The
three knobs that WOULD release at this rate are Ryan's (RYAN-DECISIONS 95): raise
`FOCUS_TRAILING_F` (a narrower trailing band), cut `FOCUS_LOOK` below the release line
(re-opens 46's three-looks rule), or shorten `FOCUS_FOLLOW_CROSS_S` (the whole curve
faster). 227 changes none of them without his word.

## The departure, measured (gx10-1's sampler, 2026-10-18 22:50Z)

`Follow` DID NOT RELEASE BY DECAY. The 15-second sampler (56 samples, 22:34:04Z to
22:47:51Z) saw F enter the trailing band eleven times and be lifted out every time
before the release line; the one sample below 0.25 is the departure itself, `best_f`
0.0000 with `who` null, which is `best_focus` over an EMPTY present set: the follow
ended because he left the roster, not because the robot let go (gx10-1 checks the
`person.leave` row before writing 'he left'; a roster dropout has two causes, and the
post-repair migration count of zero makes churn unlikely). Eight top-ups in 13.8
minutes (one per 103 s, matching the 98 s from the episode gaps); three of them
(+0.1109, +0.1101, +0.0486) are `FOCUS_LOOK` 0.2 truncated by the 1.0 clamp, so the
visible step sizes UNDERSTATE the arrival rate. Bounded at `tick_started` 21:53:03Z,
the robot followed him 21:53:05.727Z to 22:47:48.143Z, 54 min 42 s unbroken (CONFIRMED
2026-10-18 22:51Z: `person.leave` on his `id:` rung at 22:47:48.143Z, the policy leaving `follow`
3.1 s later; the camera healthy through it, six `tick_summary` rows 22:45 to 22:50 with
`camera_ok 1` and 502 to 551 fresh frames each; not a roster dropout), 55 of 56 samples
`follow`, `glances 0` throughout, F below the release line ZERO times with him present;
his '45 minutes' was an underestimate. The
focus curve has been shown live never to release while he is in the room; the relief
is the asides (226), and 95's ruling stands on a measurement rather than a model. The
sampler's log and its correction file are at `~/bench-archive/227/`.

## Steps

0. **Re-read the premises against the tree and gx10-1's attribution** (asked
   22:2xZ: the focus raises by reason since 21:53Z, the `attentive_flip` rows by
   direction with their median gap, his voice turns with stamps, the flag and
   yaw ratio on his track now), quoted with provenance; the three input sites,
   `FOCUS_RAISED_*` reasons, the decay, the scene's `attentive_since` writer and
   `ATTENTIVE_HELD_S`'s consumer; `tests/rules/test_social_focus_inputs.py`'s
   pins (the three-looks derivation, the epsilon). Record any line that does
   not reproduce.

1. **Only his turn resets focus.** `_raise_focus` raises to 1.0 on a turn whose
   source is in `HIS_TURN_SOURCES` (`row_keys`, the one owner) and on nothing
   the robot says itself; the robot's reply to him is already covered by his
   turn that caused it. A test drives a presence greeting and a social remark
   with no turn of his and asserts the level unchanged; a voice turn of his
   raises it; reverse-apply shows the robot's own remark resetting the level.

2. **Attention accelerates with the hold, and a glance barely registers.** The
   look input becomes a function of the HELD duration read from
   `attentive_since` (never the flag edge): nothing, or next to nothing, for a
   hold under a floor (the worker names it from his words, about a second or
   two, so a glance does not move the band), then a rate that rises with the
   hold so that five to ten seconds of looking adds strongly (his "might
   strongly increase its rate"): the shape and its two numbers (the floor, the
   duration at which the rate is full) are the worker's with the derivation in
   the results, applied per tick on the growing `attentive_since` and bounded so
   a stare held for a minute saturates at the follow band rather than climbing
   without limit. The `FOCUS_LOOK`-per-edge raise and `FOCUS_LOOK_REACHES` go,
   their pins replaced by pins on the ramp's own properties (a 1 s glance leaves
   the band silent; 5 to 10 s held reaches follow; 60 s held does not exceed
   1.0), driven across a fixture whose `attentive_since` grows tick by tick
   through the scene's own writer, never a hand dict; reverse-apply shows a
   one-second flap earning 0.2.

3. **The attention cone narrows, in two acts, the first a publication.** (RULED
   2026-10-18 22:49Z on gx10-1's read: the median yaw ratio that `ATTENTION_YAW_MAX` is a
   threshold on is PUBLISHED ON NO SURFACE: not on the `attentive_flip` row (the
   flag only), not in any perception ledger row, not on `room_now`, the scene,
   `/health` or `faces.json`; it lives in memory at `track.py:505/754/763/817`. So
   the 31 episodes cannot be re-cut and a live sample has nothing to sample; gx10-1
   rightly refused to derive a head pose from the landmarks in `faces.json`, which
   are coordinates about his home.) ACT ONE: publish the ratio: the per-episode
   median (the value the comparison at `:818` computes, dimensionless, not a
   coordinate) on the `person.attentive_flip` row, and a distribution on
   `tick_summary`, declared in both `row_keys`; the threshold table at 0.30, 0.25
   and 0.20 is then built from a DAY of his real desk posture, never from one
   evening, and the results carry the cone's row as EMPTY and labelled 'not
   measurable until the ratio is published' until then. ACT TWO, independent of
   the cone: `ATTENTION_YAW_HYST` 0.12 is hysteresis on the ANGLE where
   `track.py:147-150`'s stated intent ('so a momentary glance away does not flip
   it') is about TIME, and 31 episodes with four under two seconds and one at
   0.89 s show it is not holding; a time debounce (a minimum away-time before a
   new episode counts, the worker deriving it from the published distribution, in
   the tens of seconds by the measured gaps) is the repair of that intent, a
   separate knob from the cone. The cone itself narrows only after act one's day
   of data, by Ryan's word on the table; the arithmetic bounds what it buys (even
   two thirds of the episodes removed leaves one per 294 s against a 945 s
   break-even, so the cone makes 'attentive' honest and does not release the
   head, which stays 226's). The original text of this step follows.
   **The attention cone narrows.** `ATTENTION_YAW_MAX` 0.35 ("roughly 35
   degrees") is too wide on his word; the worker reads rules 3's scale ("~0.3
   at 30 deg, ~0.5 at 45 deg, ~0.8 at 60 deg") and gx10-1's live yaw-ratio
   samples on his track (step 0) to choose a value that reads a desk-facing head
   as NOT attentive and a head turned to the robot as attentive, states the
   degrees it corresponds to, keeps the hysteresis proportionate, and records
   the choice; the replay arm on gx10-1 is the check that the recordings' known
   attentive episodes survive the narrowing (the rule that reads them is named
   with its count before and after). perception's `row_keys` are untouched; the
   flag's meaning changes, so the `attentive_flip` series carries the version at
   which it turned (the counter-meaning rule).

4. **The publish read** (gx10-1): over the first thirty minutes with Ryan in
   frame, the focus raises by reason (no raise from a robot turn; look raises
   only on holds past the floor), the `attentive_flip` count against the
   pre-landing twenty minutes' 32, the longest unbroken `follow` and the
   `follow` share of the span, with queries; and Ryan's own word on whether it
   still stares, which is his and goes to RYAN-DECISIONS 93.

## Acceptance

Results 227 with step 0's premises and attribution, steps 1 to 3 landed with
their reverse-apply reds and the ramp's derivation, the replay line from gx10-1,
the publish read, and the 3.1 audit row annotated (the focus inputs re-tuned on
his word, dated) in the same push as the code (the planning session writes 3.1's
prose line at the landing). One receipt (FULL by `perception/`), announced to
gx10-1 with its tree and due time; the replay arm and the restart gx10-1's.
Report once at done. Order on gx10-1: results 219's push after gates221d, then 227, then 225, then 210
step 4 as his arrivals come. gx10-2's order: 224, 226, 228, 222, 223, 207, 199,
results 205's open section.

LANDED AND LIVE 2026-10-19 06:15Z (gx10-1): on origin at 45ca4ab8 (the receipted tree 6de3e9e5, no rebase), gates227c FULL green (05:01:55Z to 06:09:32Z, 5 gates 0, 9,480 passed plus 16 skipped on all three orders, clock OK at +30/+180/+400); live from the ordered restart (brain, socket answering at 1.178 s, perception `tick_started` 06:11:10.337Z), span fed7e580..45ca4ab8 carrying 221, 222, 223 and 224 as passengers. Step 3's cone row EMPTY as ruled; the publish read that needs him in frame OWED (the robot resting, the Pi off). RESULTS 227 AND THE 3.1 AUDIT ROW ARE OWED: the push carried no docs path, and a result that exists only in a message does not exist.

DONE 2026-10-19 06:49Z: results 227 (897 lines) and the 3.1 audit row at origin a5990a56 by the docs-only route (0 non-docs, 0 read dependencies over 391 files, union lint 0, the live tree untouched at 45ca4ab8); the publish read that needs him in frame OWED.
