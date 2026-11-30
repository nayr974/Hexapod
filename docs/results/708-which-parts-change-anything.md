# 708: which parts change anything, and is it mechanical (a measurement)

Worktree w708 from origin/main 09579de01 (live); gx10-1 read-only (`mode=ro`, indexed reads,
`timeout 120`); nothing built; raw and harnesses `bench/708/`; every `uv run` with
`UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 PYTHONPATH=brain/src:mind/src:body/src:perception/src:.`.

## Part 1: the gate's seven days, replayed
Window `2026-11-23T03:35:18.851Z` to `2026-11-30T03:35:18.851Z` (box clock, same call).
Read: `ssh ryan@192.168.88.1 'timeout 120 python3 -' < bench/708/dump_708.py.txt`, split
into `raw_708_initiate_{a,b}.json` + `raw_708_rest.json`; curiosity rows by key,
`dump_curiosity_708.py.txt` -> `raw_curiosity_708.json`. Replay:
`uv run python bench/708/replay_708.py.txt bench/708/raw_708_initiate_a.json
bench/708/raw_708_initiate_b.json bench/708/raw_708_rest.json bench/708/raw_curiosity_708.json`
-> `replay_708.out.json`.

**What can be replayed.** 4,941 `social.initiate` rows: 4,245 occasions, 696 declines.
An occasion decides up to 155 candidates but the row carries TWO in full (`chosen`, the
first act; `passed_over`, the refusal with the best margin), so 4,446 records. Every
flip below is over those records: a lower bound for the unrecorded candidates, which
sit further from the bar. 2,999 occasions acted on nothing, 1,178 once, 68 twice or more.

**The check** (the live tree's own `Gate._refuse` on the recorded want, floor, welcome;
floor re-summed from `pressures`; gain = `GAIN_PRESENT x product` where recorded; banked
pressure recovered as `want/(1+gain) - value + dampers`, and must be >= 0):
floor 4,446/4,446, gain 4,446/4,446, pressure 4,446/4,446, verdict 4,404/4,446.
**Match rate 99.06 % of records (4,404/4,446), 99.01 % of occasions (4,203/4,245).**
The 42 that do not match are rule verdicts the numbers cannot re-derive (`booting` 38,
`words_in_flight` 4): not mismatches, not replayable. Only the 4,203 matched occasions go on.
The dampers' split is separate (his turn from `turns`, told silent from route's stamp, the
mute part the remainder, checked against `damper_why`): 4,393/4,446 decompose; told
silent only 11/48 (route keeps one stamp, the latest; earlier ones are gone).

Before 698 (first row with `gain`: 2026-11-30T02:55:09Z) the gain was 0 or the flat 0.25,
unnamed: both carried; a `no_drive` record's pressure is bounded [0, dampers - value]: flips **lo-hi**.

### Inputs, from the code, each alone set neutral (occasions: of 4,203 matched)
| input (neutral) | file:line | record flips lo-hi (not mull) | occasion decision flips | first act differs | non-neutral occasions | verdict |
|---|---|---|---|---|---|---|
| mood term, 698 (1.0) | moment.py:6350 | 0-0 (0) | 0 | 0 | 1 (0.02 %) | DEAD* |
| need term, 698 (1.0) | moment.py:6351 | 0-0 | 0 | 0 | 0 | DEAD |
| taste term, 698 (1.0) | moment.py:6352 | 0-0 | 0 | 0 | 0 | DEAD |
| welcome draw (0.5) | moment.py:6744 | 457-459 (75) | 415-417 | 427-429 | 4,202 (99.98 %) | live |
| engagement level, 632 (0) | moment.py:6613-6619, 6725 | 12-12 (12) | 11 | 12 | 46 (1.09 %) | IDLE |
| motive gain by origin, 325 (1.0) | agenda.py:1697, moment.py:4188 | 5-6 (6) | 5-6 | 5-6 | 43 (1.02 %) | IDLE |
| said lately, 477 (0) | moment.py:6690 | 19-19 (19) | 10 | 14 | 196 (4.66 %) | IDLE |
| this episode's acts, 505 (0) | moment.py:6696 | 46-46 (34) | 12 | 13 | 62 (1.48 %) | IDLE |
| subject pressure, 500 (0) | moment.py:6720 | 3-3 (3) | 1 | 1 | 30 (0.71 %) | IDLE |
| recent act, 481 (0) | moment.py:6702 | 2-2 (2) | 2 | 2 | 8 (0.19 %) | IDLE |
| origin bar (goal), 484 (0) | moment.py:6710 | 8-8 (8) | 5 | 5 | 36 (0.86 %) | IDLE |
| want-less price + run hold + reaction hold (0) | moment.py:6657-6682 | 42-42 (42) | 30 | 34 | 583 (13.87 %) | live |
| availability penalty (1.0) | moment.py:6649 | 104-104 (104) | 57 | 61 | 506 (12.04 %) | live |
| banked pressure (0) | moment.py:6631 | 662-689 (53) | 658-678 | 662-689 | 3,817 (90.82 %) | live |
| damper: his turn (0) | moment.py:6992 | 535-896 (648) | 525-884 | 534-893 | 1,439 (34.24 %) | live |
| damper: muted / post-unmute (0) | moment.py:6956, 6968 | 609-990 (635) | 592-961 | 593-962 | 1,963 (46.70 %) | live |
| damper: told silent (0) | moment.py:6996 | 5-6 (2) | 5-6 | 5-6 | 11 (0.26 %)** | IDLE |
| damper: speaking (0) | moment.py:6976 | 0 | 0 | 0 | 0 (no record) | DEAD |
| rest depth (0) | moment.py:6600, 6637 | 14-20 (13) | 14-20 | 14-20 | 180 (4.28 %) | IDLE |
| cooling, 310 (1.0) | agenda.py:1510, moment.py:4210 | 0-0 | 0 | 0 | 1 (0.02 %) | DEAD |
| curiosity habituation, 367 (1.0) | curiosity.py:282, 316 | 3-3 (3) | 2 | 2 | >= 37 (0.88 %)*** | IDLE |
| rhythm's expectations (no deviation) | moment.py:4375-4380 | 0-0 | 0 | 0 | 37 (0.88 %) | DEAD |
| exploration, epsilon 486 (off) | moment.py:6858 | 2-2 (2) | 2 | 2 | 2 (0.05 %) | IDLE |

"Decision flips": the occasion acts at all / not at all. "First act differs": the act
it performs first changes (the chosen is refused, or the passed-over now acts with the
better margin). Rule: zero flips = DEAD; non-neutral on under one occasion in twenty =
IDLE. \* the mood term ran 40 minutes of the 7 days (698), on 33 records, and reached
the arithmetic on ONE (a want toward a present person): the sample is too small to call
it dead, and it is listed so. \*\* told silent's earlier stamps are not kept, so 37 of its
48 records could not be split: a lower bound. \*\*\* the habituation chain resolves 40 of
149 curiosity records; the other 109 are counted neutral: a lower bound.

### Why, one line each
- **need**: the connection level never cleared the need term's floor in the window: 1.0 on every record.
- **taste**: the appraisal it reads was retired (decisions 49, 71): `taste_source` "no source" on every record, by construction.
- **mood**: real (1.10 to 1.25 on all 33), but it multiplies only a present-target gain; 32 of 33 records were mulls or untargeted.
- **welcome**: the draw itself (Beta posterior, one per who/rung/episode) is what moves 457-459 records, 384 of them mulls, many at a margin of hundredths; the learned mean and the draw's variance cannot be told apart from the row.
- **engagement**: only rung 4/5 starts read it, and its rows begin 2026-11-29T07:03Z.
- **motive gain**: only the `curiosity` origin is off 1.0 (1.4); 48 such offers reached a record.
- **said / episode / subject / recent / goal bar**: each prices spoken (or repeated) offers, which are a few percent of occasions; where present they flip often (46 of 62 for episode).
- **want-less price, availability penalty**: the glance/emotion economy; live.
- **banked pressure, his turn, mute/post-unmute**: the three that decide most occasions, mull included; mute alone 1,963 occasions (the mic was muted for long stretches).
- **told silent**: two dismissals in seven days.
- **speaking**: an occasion while it speaks is declined at the door (moment.py:3378-3385) and the one want let through, a correction, is exempt (6605): unreachable.
- **rest**: 180 records with depth > 0, all refused `resting`; blanking it lets 14-20 act.
- **cooling**: a cooled item is valued down AND has its pressure dropped every tick (moment.py:4215), so it never reaches the best-margin slot: 1 record in 7 days.
- **habituation**: halves a spent curiosity for a day; 3 flips among the records it could be told on.
- **rhythm**: 37 deviation offers reached a record, all refused (`no_drive`/`cost`): never once the margin that decided.
- **epsilon**: as designed, about one draw per person per 12 h; 2 acts.

### Could NOT blank (and why)
- **lull (632)**, moment.py:3447: it turns a pause into a full occasion, which changes the
  OFFERED set (held queue flushed, wordless candidates withheld), not a price; the row does
  not record what would have been offered. Non-neutral: 52 of 673 pause openings
  (7.7 %) had a raised level (`part3_708.py.txt`, level halving 180 s).
- **the agenda's own filters**, agenda.py:1551-1599 (raise pressure 1591, family 1596,
  condition 1567, sighting 1576, moment match): an item they refuse never reaches the gate
  and is not on the row. Its ORDER (`by_want`, agenda.py:1643) is re-sorted by margin at
  moment.py:3521, so it breaks exact ties only.
- **the mull's value** (restless need, armed triggers, held wants; moment.py:4316): the row
  names the wants, not their parts.
- **curiosity salience decay** (curiosity.py:282, 597) and **attention's** own arithmetic:
  not on the row.
- **the mood's emotion tag** on a wordless rung-1 act (moment.py:3507): it changes WHICH
  act, never whether; the act row does not carry the tag (28 such recorded acts).
- **boot hold, words in flight** (moment.py:6730, 6751): rules, 42 records.

## Part 2: does each tail block change the reply?
**The substance rule, written before any reply was sent** (`bench/708/score_708.py.txt`):
each reply normalised (bracket tags out, lower case); the reply without the block DIFFERS IN
SUBSTANCE from the as-is reply when any of: (a) content-word Jaccard < 0.5 ([a-z']+, 3+
letters, a fixed stopword list); (b) exactly one asks him something ("?"); (c) the numbers
stated differ; (d) exactly one made a tool round. Otherwise same in substance. A pair whose
block was not in that turn's prompt is not counted for it.

Turns: his 30 newest voice turns to it with a `turn_request` row
(`pick_turns_708.py.txt` -> `turns_708.jsonl`, 2026-11-29T22:00Z to 2026-11-30T03:08Z).
Prompt rebuilt as 633's bench did (`tests/bench633/pairs.py`): the live tree's assembler,
the prelude from the turn's as-of copy, `seed_mind`, the turn's eight before seeded on
`bench-708-<arm>-<i>`. Bench limit, stated: the as-of copy hides the four live rows the tail's
blocks read (`room_now`, `mind.mood`, `mind.subconscious.surface`, `mind.engagement`), so
they are put back from the dump's own read (today's values, the surface's ages kept), not the
turn's. The removal is at the send boundary (`pairs_708.py.txt`, `Cutter`). Dry run: the block
was present in 30/30 prompts for mood+stance, noticed, On my mind, room; recall 21/30.

**Planning's addition (after the rule, which is unchanged):** a second as-is arm, the same
prompt sent again, scored by the same rule: the noise floor. Run: `systemd-run --user
--unit=bench708 --collect -p WorkingDirectory=/home/ryan/build/wt-708 /bin/bash
bench/708/bench708.sh.txt` (re-dump at 2026-11-30T03:59:46Z, then 30 turns x 7 arms, 210
calls one at a time, Tier A `qwen3.8-flash-next` :18300 pid 896916, priority 2, arm `today`:
no Tier B call, no key) 03:59:45Z to 04:18:16Z, exit 0; gx10-2 available 44 GiB at the start,
45 at the end. Raw: `pairs_708.jsonl`, `journal.txt`; scored: `python3 bench/708/score_708.py.txt
bench/708/pairs_708.jsonl` -> `score_708.out.json`; five pairs per block, verbatim:
`bench/708/five_pairs_708.txt`.
| arm | prompts holding the block | differ in substance | same | content-word Jaccard to as-is, mean / median |
|---|---|---|---|---|
| **as-is again (the floor)** | 30 | **29** | 1 | 0.135 / 0.083 |
| Mood and Stance lines removed | 30 | 28 | 2 | 0.146 / 0.111 |
| recall removed | 21 | 21 | 0 | 0.107 / 0.071 |
| Just noticed removed | 30 | 30 | 0 | 0.122 / 0.087 |
| On my mind removed | 30 | 28 | 2 | 0.163 / 0.107 |
| room model removed | 30 | 27 | 3 | 0.176 / 0.125 |

**No block is distinguishable from the floor.** The same prompt sent twice differs by the
rule 29 times in 30 (one asks him something and the other does not 17 times; the words share
under half 29 times), and every block sits at or below that: this bench can neither say a block
changes the reply nor that it does not. One reply came back empty (turn 22, room arm; scored as
differing). A reply of stopwords only ("Okay.") scores Jaccard 1.0, as the rule is written.
Five pairs per block, verbatim, each with its verdict: `bench/708/five_pairs_708.txt`.

## Part 3: variety, and how it answers him
`python3 bench/708/part3_708.py.txt bench/708/raw_708_rest.json` -> `part3_708.out.json`.
Rules (in the script's head, written before counting): an UNPROMPTED act is a delivered
`social.act` whose `cause.kind` is not `answer`; origin = `origin` else `cause.kind`; hour local
(America/Vancouver); normalised entropy H/ln K with K = 6 rungs, 9 origins seen, 24 hours.

- 197 unprompted acts. **Rung 0.728** (top: rung 2 43.7 %, rung 0 19.8 %, rung 4 18.3 %).
  **Origin 0.704** (curiosity 48.7 %, wordless 18.8 %, attention 11.2 %). **Hour 0.788**
  (14h 18.3 %, 15h 15.2 %, 17h 12.7 %).
- **Nearness** (rule: content-word Jaccard >= 0.5 with ANY earlier remark's spoken text in the
  window): **0 of 36 remarks** (0 %); beside the rule, the nearest is 0.455, 3 of 36 >= 0.3.
- **How he treats it.** Bids = unprompted acts in the 30 min after; matched windows = the
  30 min before, and the same clock window on the other days (mean). Baseline 0.586 per 30 min.

| event | n | after | before | same clock, other days | any bid after / before |
|---|---|---|---|---|---|
| brush-off (outcome negative, dismissal) | 28 | 0.50 | 1.04 | 0.86 | 8 / 12 |
| barge (speech_cancelled barge, barge_in) | 120 | 1.54 | 1.03 | 0.68 | 45 / 51 |
| disliked exchange (no correction row exists) | 18 | 2.06 | 1.89 | 0.75 | 7 / 10 — too small |
| liked exchange (628 `mood.exchange` liked) | 192 | 2.01 | 1.35 | 0.90 | 98 / 82 |

After a brush-off it bids half as much as before it; after a liked exchange, half again more.
A barge is followed by MORE bids than before it (he is present and talking), so presence, not
treatment, carries most of the after-windows: the before window is the fairer match.

## DEAD and IDLE, with a proposal each (no builds; none a cap or a silencing)
Part 2: no tail block is DEAD or IDLE by this bench: none rose above, or fell below, the
floor. Proposal: score the blocks by a paired distribution, not a pair: each arm sent k times
(k >= 5) per turn, and a block counts when its replies' distance to the as-is set exceeds the
as-is set's own spread; or a rule on the block's OWN content (does the reply use a fact only
that block carried). Part 1:
- **taste (DEAD)**: give the term the source the router now has (the concept a tick offers)
  or take it out of the product, so the product's range is what it claims.
- **need (DEAD)**: read the connection lane against the levels it actually reaches (the
  mood rows' social drive) so the term can move at all.
- **mood (DEAD by count, too new)**: re-replay after seven days of 698; it reaches only
  present-target wants, so measure planning's "value_scaled" figure (698's bench) beside it.
- **cooling (DEAD at the gate)**: its effect is upstream (value and pressure dropped every
  tick); record a cooled offer's want on the occasion row so its effect can be seen.
- **rhythm (DEAD)**: its deviations are never the deciding margin; price a deviation in the
  agenda's units (value against rung 3's 5 plus dampers) so a strong one can win.
- **speaking damper (DEAD)**: unreachable by construction; delete it or name it a rule.
- **told silent (IDLE)**: keep each stamp in the ledger, so a "not now" can be audited.
- **engagement, said, episode, subject, recent, goal bar (IDLE)**: they price spoken offers,
  which are rare; they flip when present. Re-measure on spoken offers only.
- **motive gain (IDLE)**: one origin learned (curiosity 1.4); widen its evidence to every origin.
- **habituation (IDLE)**: put its factor on the curiosity candidate's row (40 of 149 told now).
- **rest, epsilon (IDLE)**: night and exploration, as designed; no change proposed.

Results-only commit: no `personality.md` audit row moved (a measurement; nothing built).
