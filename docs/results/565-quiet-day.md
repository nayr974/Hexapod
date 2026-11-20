# 565: what held the robot quiet over a waking day

Brief `docs/tasks/565-what-held-the-robot-quiet-over-a-waking-day.md` (personality.md sections 6 and 10).
Read-only: gx10-1's store opened with `mode=ro` by scripts scp'd to `/tmp/565_*.py` and run there with
`ssh ryan@192.168.88.1 'python3 /tmp/565_<name>.py'`. Read 2026-11-20 00:40-00:48Z (each `.out` prints the
box's `now`). Scripts and outputs are in `bench/565/`. No probe, nothing sent, no restart. The decision record
is `social.initiate`, one row per occasion (`moment.py` `initiate_row`), carrying `refused` by reason, `chosen`
and `passed_over` (the best refusal by `want - floor`, `moment.py:1121`), each with value, want (`act_p`),
floor (the cost) and its terms. The gate's reasons and their order come from `Gate._refuse` (`moment.py:6746`).

## The three days (`q_presence.py` -> `presence.out`)
Presence runs from `person.enter` (key `id:Ryan`, source `perception`) to the next `person.leave`, split
at local midnight (America/Vancouver, -08:00). Every local day since 2026-11-01 has 2 h or more, so the last
three are **2026-11-17 (6.93 h), 2026-11-18 (9.67 h) and 2026-11-19 (6.86 h, read to the 00:40Z cutoff)**.
Clipped to [2026-11-17T08:00Z, 2026-11-20T00:40Z): 58 intervals, **22.99 h present**, 45 hour buckets.
Over the same hours the robot's own rest state (`body.rest`, held until the next row; `q_rest.py` -> `rest.out`) was: **awake 8.94 h, resting 8.12 h, quiet 5.15 h, dim 0.77 h**
(`main.out` PRESENT_HOURS_BY_REST). His turns 52, 40, 13 (`turns.out`); restarts in presence 14 (`rest.out`).

## Per hour of his presence (`summarize.py main.out` -> `summary.out`; 45 buckets in PER_HOUR_BUCKET)
The three days folded by local hour of day. Acts are unprompted acts that reached the body (s/w/so/l =
spoken/wordless/sound/look); occasion columns are `social.initiate` rows of kind `occasion` by outcome.

| hour | days | present min | awake min | acts s/w/so/l | took up | visible act | want refused | mull only | no want |
|---|---|---|---|---|---|---|---|---|---|
| 08 | 3 | 14 | 14 | 0/1/0/0 | 0 | 0 | 22 | 35 | 8 |
| 09 | 3 | 164 | 131 | 4/0/7/1 | 6 | 12 | 65 | 52 | 34 |
| 10 | 3 | 160 | 49 | 1/0/1/0 | 0 | 3 | 31 | 7 | 16 |
| 11 | 3 | 51 | 9 | 0/1/0/0 | 0 | 0 | 10 | 7 | 5 |
| 12 | 3 | 138 | 59 | 0/3/4/1 | 3 | 9 | 28 | 14 | 8 |
| 13 | 3 | 99 | 50 | 2/1/4/1 | 6 | 8 | 29 | 19 | 11 |
| 14 | 3 | 164 | 100 | 0/1/3/0 | 1 | 5 | 73 | 26 | 37 |
| 15 | 3 | 123 | 42 | 0/0/0/0 | 0 | 0 | 27 | 7 | 2 |
| 16 | 2 | 24 | 0 | 0/0/0/0 | 0 | 0 | 0 | 0 | 0 |
| 17 | 2 | 6 | 6 | 0/0/1/0 | 1 | 0 | 5 | 13 | 6 |
| 18 | 2 | 5 | 4 | 0/0/0/0 | 0 | 0 | 5 | 5 | 10 |
| 19 | 2 | 51 | 44 | 1/0/5/1 | 3 | 5 | 22 | 6 | 22 |
| 20 | 1 | 55 | 0 | 0/0/0/0 | 0 | 0 | 0 | 0 | 1 |
| 21 | 1 | 56 | 0 | 0/0/0/0 | 0 | 0 | 0 | 0 | 0 |
| 22 | 2 | 17 | 0 | 0/0/0/0 | 0 | 0 | 0 | 0 | 0 |
| 23 | 2 | 54 | 11 | 0/0/1/0 | 1 | 1 | 8 | 6 | 2 |
| 00 | 2 | 58 | 5 | 0/1/0/0 | 0 | 0 | 8 | 6 | 3 |
| 01 | 2 | 65 | 5 | 0/0/0/0 | 0 | 0 | 4 | 7 | 4 |
| 02 | 2 | 43 | 10 | 0/0/0/0 | 0 | 0 | 12 | 14 | 3 |
| 03 | 1 | 32 | 0 | 0/0/0/0 | 0 | 0 | 0 | 0 | 0 |

## (a) Unprompted acts that reached the body (`main.out` ACT lines, ACT_CENSUS; `summary.out` ACTS)
An act is a `social.act` row whose `cause.kind` is not `answer`. It reached the body when `delivered` is set
(and, for a wordless act, `clients > 0`). It was taken up when the next matching `social.outcome` within 180 s
reads `positive`. **46 in 22.99 present hours (2.0 per hour; 5.1 per awake hour), 21 taken up.**
- spoken 8 (rung 4 remarks): curiosity 2, topic 2, goal 1, the night note 1, and 2 from the `connect`
  origin, caused by an event (a sighting, `event/6716447`, and one of his turns, `event/t30485`); 5 taken
  up. 9 more act rows with `delivered` false never reached him (the words job, below).
- sound 26 (rung 2 composed: a glance, an emotion and the stand-in tick), all curiosity; 14 taken up.
- wordless 8 (glance or emotion): 3 reactions to a sighting, 3 ambient-gate emotions, 2 "instead" emotions
  from the words job; 1 taken up.
- look 4 (the attention source, a look at a thing he holds or does); 1 taken up.
All 46 fell while the robot was awake (`main.out` ACTS_BY_REST). Prompted answers to an opening, not counted
above: 69 (28 activity-change emotions, 22 arrival glances, 15 pause glances, 4 others).

## (b) A want, and nothing visible done (`main.out` WANT_NOT_ACTED, PASSED_OVER, MEDIANS, sum_hours.out)
788 occasions were written while he was present. 43 performed a visible act. **224 performed only the mull**
(rung 6, a thought on the robot's own hidden session; 196 of them on the mull's own occasion). **349 had a
want and acted on nothing**, decided by the best refusal's reason: cost 226, posterior (the welcome draw) 99,
resting 20, booting 4. At the median such moment: **value 8.69, want 8.79, cost (floor) 11.0**. The best
refusal was the mull in 309 of the 349. Where it was a visible want (40): value 7.0, want 7.98, cost 9.35;
by reason cost 23 (median shortfall 1.43), posterior 8, resting 5, booting 4. Every gate decision in these
hours (each candidate at each occasion, the rows' `refused`): no_drive 4,282, cost 4,006, booting 372,
resting 354, posterior 144. The record keeps value and cost only for the best refusal of each occasion, so a
visible want refused behind a mull is counted in those totals but cannot be priced.

## (c) No want at all, and what each source offered (`main.out` NO_WANT, CHOSEN, OPENINGS, AGENDA_CREATED)
**172 occasions had no want**: every candidate's drive was zeroed by a damper, `his_turn` 99, `muted` 35,
`told_silent` 28, `post_unmute` 10. While the robot rested, no occasion was weighed at all: the drain declined
before it (declined rows asleep 17, quiet 21, speaking 80; run counts reported on present rows asleep 35,016,
quiet 9,230, speaking 545 ticks). **279 of the 565 openings in his presence arrived while it was resting
(135), quiet (133) or dim (11)** (`main.out` OPENINGS_IN_PRESENCE).
What each source offered over 22.99 present hours (drained candidate offers, re-offered each tick; new agenda
items by origin, distinct refs; what the gate chose):
- curiosity: 18,376 offers (800/h); 13 new agenda items; the first act at 24 occasions (20 sound, 4 remark).
- goals: 13 new items; chosen 1 (spoken); one more decided line was `stay_silent`.
- page questions: 18 armed, none reached the drain (see (d)).
- intentions: 1 new item; chosen 0 while he was present.
- reactions to what it sees and hears: attention 87 offers (3.8/h), chosen 4 (looks); connect 10 new items,
  chosen 4, spoken 2 (the sighting and "wake Allison at two"); 3 wordless glances at sightings; expectation
  24 new items, chosen 0.
- greetings: 152 arrival openings, 47 of them while it rested; 22 answered with a glance; 1 night note
  spoken on arrival. No greeting line otherwise.
- rituals: 74 new ritual items (the daily re-creation); chosen 0, never the best refusal.
- the rest: agenda 17,158 offers (topic 359 new items, chosen 4), mull 698, rhythm 225 (chosen 2).

## (d) The 18 page questions routed "asked" (`q_pages.py` -> `pages.out`, `q_pages2.py` -> `pages2.out`)
18 entries with `route: asked` sit in `mind.page.*` rows' `asks`: 6 pages with 3 each (tribble-card,
thai-food, common-land-card, tropical-houseplant, sacd-vs-vinyl, speaker-1). Each is a curiosity row with
`origin: page` and `resolve_via: asked`, all created 2026-11-19T08:47:09.350Z. **Spoken: 0.** All 18 were
archived at 08:50:25.592Z, 3 min 16 s later, `archived_why: "over the durable budget (8)"`. The only ledger
rows that name them are their 18 `page.filed` rows: no candidate, act or L4 row ever carried one.

**The words job after the gate** (`main.out` L4_WORDS_IN_PRESENCE): 17 `social.l4` words calls while he was present: spoke 8, refused by the words job's pressure 5,
`instead` 2 (an emotion in place of the line), `stay_silent` 1, refused `speaking` 1. Four of the five
pressure refusals re-tried a want that had spoken or gone `instead` 0-17 s before (`q_l4.py` -> `l4.out`:
19:11:03, 20:40:18, 02:07:57, 02:08:12Z). So **5 distinct decided lines went unspoken**.

## What accounts for the quiet
Three terms account for most of it. **First, the rest band while he is in the room.** The robot was resting,
quiet or dim for 14.04 of his 22.99 present hours (61%). At most 6.18 h of that began within an hour of one
of his quiet or sleep asks (0.44 h within ten minutes; `q_rest_episodes.py` -> `rest_episodes.out`); the
resting rows he was present for carry a median wake level `w` of 0.03 (`rest.out`). 279 openings fell in it. At the awake
rate (46 unprompted acts per 286 awake openings) **they would have released about 45 acts**, doubling the
46 he got. **Second, the dampers that zero a want's drive:** 172 occasions had no want. In **77 of them** the best
visible candidate would have cleared its floor with the damper removed: `his_turn` 43, `muted` 19,
`told_silent` 11, `post_unmute` 4 (`main.out` RELEASE, `clears_without_damper`). The 43 under his own turn
are the robot keeping out of his conversation; the **23 under mute** are a microphone state reaching the
want. **Third, the questions are lost before they reach the gate.** **All 18 page questions** were evicted by the
durable curiosity budget of 8, three minutes after they were armed, so none was ever a candidate: 18 asks.
After the gate, the words job dropped 5 distinct lines more (`instead` 2, `stay_silent` 1, `speaking` 1,
pressure 1). The gate's own price matters less than these three. Removing one named
floor term clears the best visible want at only 17 occasions (`empty_bid`), 10 (`said`) and 5 (`subject`).
The welcome draw refused 8 visible wants that cleared their floor, and the 23 visible cost refusals fell
short by a median of 1.43.
