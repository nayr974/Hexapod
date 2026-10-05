# Task 142: attention that lingers on the person, and looking around driven by restlessness (gx10-2 builds; gx10-1 lands)

**Box:** gx10-2 builds; gx10-1 lands. **Written:** 2026-10-05 by the planning
session. **Results:** `docs/results/142-attention-and-restlessness.md`.
Goes AHEAD of the rest of 141 if 141 is not yet under receipt; otherwise next.

## Ryan's words (2026-10-05, verbatim)

"Regarding the robot watching behavior it looks around too much too quickly
after a conversation. Here are some approximate numbers on how I feel it
should behave: For ~ 5 minutes after a turn by either party, the robot should
primarily look at the conversation target. After 5 minutes or so, it looks
away and minds it's own business. However, this should not be a timer or gate,
there should be "attention pressure" that a conversation spikes, but other
things also influence, such as noticing attention from a person (looking at
the robot), hearing sound from a person, or it's own thoughts about a present
person. I also think the looking around behavior is too active still. I would
double the "time" between looks at different things. That said, I feel that
it also shouldn't be a time based system, but rather motivated by boredrum or
restlessness. Conversely, I could imagine that it might find a view or object
interesting, and stare at it longer / influence the inner voice to have
thoughts about it."

## Why it looks away so fast today (read 2026-10-05, re-read before use)

The per-person focus level already exists (`social/moment.py`, `decay`,
`raise_to`, `band`; constants in `social/rows.py`): a turn raises it to 1.0,
it decays with `FOCUS_HALF_LIFE_S = 20.0`, the head follows while it is at or
above `FOCUS_FOLLOW_F = 0.6` and trails to `FOCUS_TRAILING_F = 0.25`. From 1.0
that is about 15 s of following and 40 s to silence. He asks for about five
minutes. The explore cadence is a uniform draw, `EXPLORE_PERIOD_S = (8.0,
20.0)` in `brain/body/gaze_policy.py`.

## PART 0, gx10-1's, FIRST (2026-10-05 15:58Z): nothing raises focus at all

Ryan, 2026-10-05: "the robot is in active conversation with me and still
looking around all over the place". gx10-1's read: `Moment.note()`
(`moment.py:472-483`) is the only writer of the focus map and has NO
production caller; the live `social.moment` row reads `focus=[]` with him
identified and present, so `best_focus` returns nothing, Follow is never
rendered and the policy falls to explore (40 gaze_policy rows in fifteen
minutes, none `follow`). And three key spaces disagree: `turns.speaker` is a
diarizer tag, `room_now.identity_states` is keyed by bare name, the social
layer's `present` carries person keys (`id:Ryan`, `anon:<hex>`). The half-life
in Part 1 changes nothing until this exists. RULED, the shape: on a turn by
EITHER party in his session (his voice turn admitted; the robot's reply
starting), raise focus to 1.0 through `note()` on a PERSON KEY chosen so: the
speaker's key when the roster's own resolution gives exactly one present key
for that speaker; otherwise, when exactly one person is present, that key
(the common case, and no join invented); otherwise every present key (a
conversation in a room). And focus FOLLOWS a key migration: on
`person.key_migrated` the level held under `retired_from` moves to `key`,
because perception re-keys him many times an hour and a level left on a
retired key is the same fault one step later. The test that would have caught
the class: after a turn through the production turn path, the raised key is
one `best_focus(present)` matches and the rendered policy is Follow; red on
the pre-fix tree. gx10-1 builds Part 0 with its TTS-probe and greeting set
(one receipt, one restart); gx10-2's Parts 1 to 3 rebase onto it, and Part 2's
other inputs use the same key choice. ALSO for gx10-2, with 142: one test over
`brain/social/` and `mind/` asserting every designed entry point named in the
module docstrings (`note`, `decide`, `perform`, `words`, `interpret`,
`initiate`) has a non-test caller, by AST as 139.4 does for the rung set: four
no-caller faults in one subsystem is a gate, not four findings.

## Part 4, gx10-2's, AHEAD of Parts 2 and 3 and of 141 commit 2 (2026-10-05 23:12Z): who-less acts burst

Live after the 22:51:47Z restart (gx10-1): THIRTEEN `composed` rung-2 acts in
ONE SECOND at 23:00:22.2Z (corrected 2026-10-05 23:25Z from fourteen, gx10-1's own
miscount of its printed rows; the occasion's `social.initiate` row reads
`decided 13` as the independent witness; results 142 and 143 carry the
three queries), all delivered, all `who` NULL; remark bursts of
three, three and six. `Gate._refuse` applies `refractory` and
`acted_this_episode` only `if isinstance(who, str)`, so untargeted candidates
(rhythm's, and every rung-4 remark) have no spacing at the gate; `too_soon`
spaces the WORDS (one of a burst delivers), the acts upstream still fire three
to fourteen at a time in front of him, each a tone and an eye change. RULED:
the refractory and the one-act-per-episode rule apply to untargeted
candidates too, keyed by (kind or origin, episode) where the person key would
have been, with the existing per-rung refractory; a sequence test drives a
burst of N untargeted rung-2 candidates in one tick and asserts ONE act,
with N a parameter (the live occasion was 13; neither number is
load-bearing, the assertion is "one"), red on the pre-fix gate. No new constant beyond the key choice; the
remark burst is the same fix at rung 4.

## Build, in three commits; Part 1 goes live on gx10-1's next brain restart

1. **His two numbers, now.** `FOCUS_HALF_LIFE_S` becomes the value at which a
   level raised to 1.0 by a turn crosses `FOCUS_FOLLOW_F` at about 300 s
   (300 / log2(1 / 0.6), about 407 s; derive it in the constant from the two
   quantities, never type 407), with his words and the date beside it; and
   `EXPLORE_PERIOD_S` doubles to (16.0, 40.0), his second halving of the
   frequency, the slew unchanged. Every test that seeds a focus decay or an
   explore period reads the constants. This commit alone is his minimum ask.
2. **Attention pressure, not a timer.** The focus level is the pressure he
   describes and gains the inputs it lacks, each a bounded raise through
   `raise_to` with its own named amount, none a gate: a turn by either party
   (exists, to 1.0); the person looking at the robot (131's attentive opening);
   sound from the person's bearing (the orient reflex's source, when it lies
   within the person's last bearing); and the robot's own thoughts about a
   present person (an inner-voice or agenda item whose target resolves to that
   person through E1.1's resolver). "Primarily" means the head follows while
   the level is high with the existing occasional glance away; below the
   follow band it trails and then minds its own business, as the bands already
   do. One set of amounts, written in design section 7 with his words; the
   owner chooses them and records why.
3. **Looking around from restlessness, and lingering on what interests it.**
   The interval between explore goals stops being a uniform draw: it is set by
   the restless drive's level (`mind/drives.py`, `restless`), high
   restlessness meaning sooner, low meaning the head rests where it is, with
   (16, 40) s as the range at the drive's mid level so the doubled cadence is
   the centre, and no fixed period anywhere; looking at something new
   discharges a little restlessness (the design's F1 discharge, brought
   forward for this one act). And a view can hold it: when the gist reports an
   activity or object change in the direction it is looking, or a curiosity is
   armed about something in view, the dwell on that goal extends (bounded) and
   a curiosity is noted for the inner voice through the existing
   `note_curiosity` path, so a thing it stared at is a thing it can think
   about. Rest still scales and then silences all of it (s2.3 unchanged).

## Tests and landing

Sequences on the driver and the moment's own tick, fixtures by the writers'
functions, each change shown red on the pre-change code: a turn, then 4 min:
still following; 6 min of nothing: explore; a look from the person at minute 6
raises it back; restlessness low: no new goal for longer than 40 s;
restlessness high: sooner than 16 s; an interesting view: a dwell longer than
the period, bounded, and one curiosity noted, not one per tick. The simulated
hour re-run against results 136's bands, any moved band named. No new knob
(RYAN-DECISIONS 41); no new rows beyond what the acts already write. One
receipt announced to gx10-1, one done report, plain words first: what he will
see differently.

## Not in scope

Own activities beyond this one discharge (F1), music, the Pi, the sound
reflex's own rate.
