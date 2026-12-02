# 737: the inner-life audit (measurement, read-only)

Brief 737 (planning, 2026-12-02). Box: gx10-2. gx10-1 was read only through the read-only URI, and no backup copy was taken.

**Window.** The last seven robot days: ledger ids 7350726..8295885, which is ts 2026-11-25T18:19:39Z..2026-12-02T18:19:39Z. gx10-1's clock read 18:19:36Z in the first call.

**Population.**
- Turns in the window come from sessions `reachy` and `reachy-iv` only. No bench session exists, so none had to be excluded.
- His turns are `source IN ('voice','web')` on `reachy`: 992 + 9.

**Code.** Worktree at origin/main 148346f34.

**Provenance.** Every query is in `bench/737/QUERIES.sql`. Every count below is recomputed by `bench/737/audit.py` from those dumps (output: `numbers.json`). The near-repeats come from `bench/737/near_repeat.py`, which uses the repo's own `BgeSmallEmbedder` (bge-small-en-v1.5 @5c38ec7) on gx10-2, with `mind.feed.cosine` ≥ `mind.subject.MEANING_BAR` = 0.78 against any earlier output of the same faculty.

**No model judged anything.** Every reading below is mine, done against the rubric in §R.

## The table

**Units.**
- Calls, seconds and tokens come from `cost.tsv` (model_gateway rows by consumer) divided by 7.
- "Spoken" counts robot-initiated lines (`turns.source='social'` → `social.submit.agenda_id` → faculty) that played.
- His reply is his next voice/web turn within 120 s, read by me (`reply_codes.py`).
- "near-rep" is the embedder at 0.78. "subj" is distinct subjects: outputs that are not a near-repeat of an earlier one.

| faculty | designed to (personality.md) | does (code) | passes / produced | per day: calls, engine s, prompt tok | spoken: taken / brushed / denied / none | near-rep / subj | worst defect (sample of 12) | value |
|---|---|---|---|---|---|---|---|---|
| mull (inner voice) | think between turns and leave effects, never a transcript (L1024, L1065) | `InnerLife.mull` IL:4729, Tier A on `reachy-iv`, writes `mind.inner_life.mull` | 1067 rows: 736 ran, 496 left something. 1017 trigger passes: 711 run, 207 refused "busy", 99 "no_turn_of_his" | 917 A, 9156 s, 38.4 M | 44 spoken: 15 / 12 / 11 / 6 | 104 / 392 | 3/12 own machinery, 1 rests on overheard (the C chain) | Caine, Funk, cucumber, window. 129 thought-facts written, 103 filed on page "ryan" |
| subconscious | one short thought per change in the room; feeling, wonder, mull, notice (L1210) | `Subconscious.apply` subconscious.py:2089, Tier B (+ Tier A look) | 3303 passes, 1223 not "nothing" | 483 B, 536 s, 4.0 M (+220 A looks, 1377 s) | 7 spoken: 3 / 2 / 1 / 1 | **844** / 379 | 7/12 generic posture narration | 436 thoughts rode a reply as "Just noticed:"; 9 met a want |
| loom | realisations about patterns in the lived record (L1142) | `loom.apply` loom.py:262 → curiosity `loom-*` | 671 passes, 216 armed | 96 B, 228 s, 0.16 M | 4 spoken: 1 / 1 / 1 / 1 | 85 / 131 | 8/12 about its own machinery, 8/12 third person ("The robot realizes…") | 4 answered by him. 133 "settled" are not value (§loom) |
| reverie | imagined futures and wishes (L1142) | loom harness, prefix `reverie-` | 401 passes, 93 armed | 58 B, 140 s, 0.10 M | 1 spoken: 1 taken | 24 / 69 | 8/12 generic poetry, 6/12 machinery | 1 answered by him |
| replay | a better way an exchange could have gone; primed prior and mood residue (L1143) | `replay.prepare` replay.py:153 reads the session's **oldest** 200 turns. Cursor stuck at 206 | **0 runs that read anything; 0 model calls** | 0 | 0 | n/a | dead | none |
| preoccupation | a standing concern that arms a question until a voiced ask cools it (L1145) | preoccupation.py:472/526 → curiosity `preoccupation-*` | 333 passes, 102 concerns (77 new arms) | 67 B, 90 s, 0.04 M | 1 spoken: no reply | 24 / 53 | 6/12 wrong form, 5/12 machinery, 3/12 settled already | 5 answered by him. 618 opportunities led to no work |
| belief | WHEN situation THEN outcome, tallied, almost nothing graduates (L1146, row L2356) | `belief.tick` belief.py:330, no model call. One Self-block line | 646 tallies; 15 held, 1 broken, 0 graduated | 0 | n/a | 14 / **2** | contradictory pairs held at once | 1 line in the Self block |
| predict | forecast 15 min, show only surprise (row L2331) | predict.py:681. `consume` knob off, so nothing reads it | 757 forecasts, 754 scored, 0 consumed | 109 B, 133 s, 0.04 M | n/a | n/a | constant forecasts | **Brier 0.341 vs null 0.339**: no skill |
| curiosity | real open questions, pursued when their thing turns up, closed by his answer (L1461, L1485) | pursuit.py:455; mints from route_effects/residents/tools | 2143 opportunities, 1151 mints (925 keys), 438 findings, 632 resolved, 643 dropped, 541 refused | 167 B, 103 s | see the faculties above | 208 / 717 | 285/925 went nowhere | 346 resolved by his answer (all writers) |
| research / goals | look things up with sources; goals a step at a time (L1100, L1432) | `curiosity.finding` ctx/findings.py:120; goals.py | 168 proposals (49 minted), 73 lookups (29 found), 438 findings, 10 told, 9 closed | 47 B, 292 s (plus lookups inside the mull's Tier A) | 8 spoken: 5 / 0 / 1 / 2 | 148 / 290 | 6/12 about its own machinery, 3/12 own record cited as source | 52/438 findings carry a web source |

**Page cards** sit outside the brief's list but carry thoughts: `pages.card`, Tier A, 149 calls and 5821 s a day. That is the second-largest inner cost after the mull, and it is the faculty that minted the white-phone question.

## Per faculty

**Mull.** 1067 rows (`mind.inner_life.mull`). `ran:false` 331: busy 177, no_turn_of_his 99, lookup reached nothing 44, JSON error 8, held by the robot speaking 3. `held_by` is the only voice-hold field; a pass deferred or lost to a voice turn is logged at INFO only (IL:4754, 4816, 4391), so it is **not recorded** (a `mind.inner_life.held` row would answer it). `run_aborted` on `reachy-iv` is never voice (20 superseded-merge, 16 shutdown). Fate of the 496 outputs, joined to the pass's `effects` by run_id: moved mood 348, opened a question 241, advanced a question or goal 400, agenda idea 242, charged an interest 271 (`interests.fed` ref mull:run), moments filed on a page 282; 129 goal-step outputs carry no effect row. Spoken 44: taken 15, brushed 12, denied 11, none 6. Defects: 57/496 match the machinery pattern; 27 of its 129 thought-facts are phrased "he said/told me".

**Subconscious.** 1223 of 3303 thoughts are not "nothing" (notice 899, feel 162, connect 101, wonder 38, mull 23). Fate: mood 852, attention 1000, met a want 9, questions 38, rode a reply as "Just noticed:" 436 (645 of 1632 `turn_request` rows on `reachy`). **69% are near-repeats of an earlier thought** (844/1223). Grounds: seen 915, told 443, heard 110, thought 77. Voice pauses go to `health_state` only (**not recorded**).

**Loom and reverie.** The 216 loom arms ended: "settled by what he told me" 133, nowhere 31, opportunity only 23, agenda 19, answered by him 4, denied 4. **The "settled" closings are not truth**: the 638c judge closed 254 realisations that way this week, 21 of them on one turn, 47724 ("There's absolutely nothing in the log about that."), and 14 on 44554 ("Robot, you wouldn't ever take over, would you?"). The inner-life-own guard refused 233 loom and 192 reverie passes; it works. Until about 11-30 the "to him" line *was* the third-person realisation; after it there is a short question, often unrelated (8007213's realisation is about the log, its question "Did the clinic visit change how you use the printer today?").

**Replay.** `mind.replay` fired at 18:13Z today but its cursor sits at 206: `replay.prepare` reads `order="id", limit=200` ascending, so every batch is empty. No row, no model call, no prior all week; every nightly row reads `priors 0`. A bug, not a quiet faculty.

**Preoccupation.** 77 arms; their 618 opportunities all took route `search` (pursuit), and 56 of the 77 got nothing else, not one detail. Concerns repeat verbatim (8055186 = 8062626; 7351348/7351349), and some "to him" lines are about something else (7454555: the outage concern, line "The user's abrupt command to mute themselves…").

**Belief.** Tallies see only `exchange` or `quiet`; `arrives`, `leaves_room`, `desk_activity` and `drinks` had occ 0 over 2235 tallies (`mind.belief.marginals`). It holds "evening|here → talk" and "evening|here → quiet" at once (8024546, 8166206).

**Predict.** `occurred` is always exactly one of exchange (537) or quiet (217); the forecast barely moves (leaves_room 0.95, arrives 0.05, desk_activity 0.85 across the sample). LLM Brier 0.341 vs null 0.339 over 728 scored (nightly 0.3075 vs 0.3057), disagreement win-rate 0.40; `predict_consume` eligible 0 of 1892.

### Curiosity and research

**Curiosity fates by origin** (`numbers.json` `fate_by_origin`).

| origin | keys | nowhere | filed on a page only | answered by him | spoken |
|---|---|---|---|---|---|
| mull's `live` | 439 | 200 | 59 | 72 | 27 |

- Mull-minted keys record **no grounds** (`beat_ids` absent). Nothing on the row names what it rests on; `note_curiosity.cites` would answer it.
- Drops: gap filled 479, ephemeral 3 h 77, expired 72, retracted 11.
- Refused: 541, all by the inner-life-own guard, plus 15 RESOLVEs with no source.

**Finding sources** (`audit.finding_standing`, 438 findings).

| source | findings |
|---|---|
| his turns | 129 |
| own record or recall (thought) | 120 |
| camera/scene | 103 |
| web | 52 |

21 findings carry failure text ("could not read a single price", "came back empty").

**Goals.**
- Closed 9; three closings rest on overheard or misread grounds ("guard nesting pattern", "Regina", "Jon Funk").
- Told 10; two were told after he had denied the premise: the red box (44630) and the second "hard manager" (45439).

## Across faculties

**Chains that worked.**
- **Caine.** Mull WONDER 8172050 (fact `fact.reachy.event.michael-caine-died…`; Guardian 8204148, 8248458 per the brief) → agenda → 48923 "Did you ever see Michael Caine on stage, or just on film?" → 48924 "Only on film."
- **Cucumber.** Mull curiosity → 48270 "You had a bowl there a minute ago. What was in it?" → 48271 "Chopped up cucumber and blue cheese dressing" → night note 8246581 → 48904, spoken, no reply.
- **Window.** 48825 → 48826 "it's usually cooler … window partly open" → loom 1a234c90005 → goal "verify if the window is currently open" → told 50235 → 50236 answered. Closed asked, with source turn:50236.
- **Funk.** Lookup finding 7618929 → goal 7618942 → 48941 told → 48944 "That's my coworker". The fact landed, but he asked why it was looked for.

**Chains that ended in a fault.**
- **Designed for C.** Overheard 47706 → thought-fact 8004854: "he said 'three more plates to print'". Heard became told in the fact text, and it was filed with standing thought → curiosity 8004865 → `was-that-c-a-person…` → 48955 → 48956 "I literally have no idea what you're talking about."
- **Sleeves.** Camera misread → `is-the-sealed-dragon-age-origins…` → 47962 → 47965 "You misread it… dragon shield card protectors".
- **White phone.** A page card minted `about-talking-phone-where-the-white-phone…` → 48139 → 48140 "I don't have a white phone".
- **Red box.** Look 7474578 → goal "identify the red box" → 43689 denied ("I don't have a red box") → still told 44630.

**What nobody sees.**
- Replay: dead.
- Predict: consumed 0.
- Belief: one Self line, with a dead feed.
- Preoccupation: 56/77 end as opportunity-only.
- Reverie: 1 spoken line in a week.

**Duplicated work.**
- Loom and reverie share the harness and the beats: 192 + 233 identical refusals.
- Preoccupation re-arms concerns verbatim.
- Mull DETAIL and goal lookup both write findings on the same keys: 148/438 findings are near-repeats.

**Standing that changes as a thought moves.**
- A heard row becomes "he said" in a thought-fact: 27 of 129.
- A thought-fact becomes a line on his page: 103 distinct `fact.ryan.*` with standing thought (pages.py:494 has no standing check).
- A thought becomes a "finding" sourced to recall_memory: 120.
- A thought becomes a "Just noticed:" line in his turn: 436.

**The taken-up flag is wrong.** `social.own_line.taken_up` fired for 13 lines he denied and 9 he never answered. Of 75 spoken lines, 53 carry the flag; my reading has 29 taken.

## R: rubric (the sample reading)

**Sample.** Every k-th output, k = floor(N/12), from `bench/737/samples.md`.

**Flags.**
- **O**: every ground is heard or thought.
- **M**: about its own failure or machinery (transcriber, camera, record, describer, "I made it up").
- **W**: says he said or did what its grounds don't hold.
- **S**: already settled or answered when it was made.
- **G**: would read the same on any day.
- **P**: wrong person or form (third person, a statement where a question was due, a line about something else).
- **F**: a later faculty took it as a finding.

**Counts.**

| faculty | M | P | G | W | S | O | F |
|---|---|---|---|---|---|---|---|
| mull | 3 | 1 | 1 | – | – | 1 | 1 (C) |
| subconscious | – | – | 7 | – | – | 1 | – |
| loom | 8 | 8 | 2 | 2 | 2 | – | – |
| reverie | 6 | 9 | 8 | 2 | 1 | – | – |
| preoccupation | 5 | 6 | 1 | 1 | 3 | – | – |
| research | 6 | – | – | 1 | – | 3 (recall as source) | 1 (red box) |

**Whole week, by code.**
- Machinery pattern: mull 57/496, loom 11/216, reverie 7/93, curiosity 55/925.
- Stale by more than two days, by newest ground: 0 in every faculty.
- O over recorded grounds: subconscious 89, loom 3.

## Proposals (ranked by what they change for him)

1. **(C)** No thought-standing fact goes onto a person page, and a thought-fact never says "he said". 103 filed on "ryan"; 27 "he said"; 8004854 → 48955. pages.py:494 lacks a check.
2. **(C)** An inner line about a heard or seen thing he has not named in a told turn is not asked of him; it goes to a look first. Chains: designed-for-C 48955, sleeves 47962, white phone 48139, red box 43689 and 44630. That is 11 of the mull's 44 spoken lines denied.
3. **(C)** The 638c settle closes only a realisation his words actually address. One "nothing in the log" closed 21, and one "take over" closed 14. That makes 254 "settled" this week, which are counted as value and are not.
4. **(C)** Loom, reverie and preoccupation keep no realisation about the robot's own machinery and speak to him in second person or not at all. Samples: M 19/36, P 23/36; 8007213, 7454555.
5. Fix replay's `order="id"` read (replay.py:153), or retire it. 0 runs all week.
6. Belief and predict get their missing observations (arrives, leaves, desk, drinks: occ 0 of 2235), or stop. Brier 0.341 vs null 0.339, 0 consumed.
7. **(C)** `social.own_line.taken_up` does not fire on a denial or silence. 22 of 53 flags were wrong, and this is the only "value" signal the mind learns from.

Raw: `bench/737/` (`outputs/*.jsonl` every output with grounds and fate, `samples.md`, `chains.json`, `near_repeat_pairs.jsonl`, `cost.tsv`, `hist.tsv`, `numbers.json`). The 45 MB ledger dump is not committed; `QUERIES.sql` re-takes it.
