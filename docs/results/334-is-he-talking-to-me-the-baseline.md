# 334: is he talking to me, the baseline

Box **gx10-1**, 2026-10-30. Read-only (`sqlite3 -readonly` on
`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`; never `Store.open`),
nothing restarted, no knob touched, no code changed. Serves
`docs/architecture/personality.md` section 2.5. This is the measurement ruling 61
gated the question on ("we can start without 'is he talking to me' until we do
some baseline measurements") and decision 100 made possible.

**POPULATION FROZEN ONCE, so every number shares a denominator.** The store is
live and grew twice mid-read (1,273 → 1,275 → 1,276), so: `ledger.id <= 3743709`
(`SELECT MAX(id) FROM ledger`, read 2026-10-30T18:22:11Z off the box's clock),
`json_extract(json,'$.ts') >= 1792817460.867108`, `turns.id <= 12815`. Every
query is in `bench/334/`. Every `ledger` query carries `source='social'`; no
string compare as a time filter (the bound is the row's own epoch `$.ts`, and
`unixepoch(ts)` on the `turns` side, validated against the row's own epoch at a
max delta of 0.656 s — write latency, not conversion error); no `datetime(?, ? ||
' days')`; the phantom `user`/`voice` row at 2026-10-29T18:40:25.984Z **excluded
by id (12315)**, visible as 223 → 222; the three `bench-286-steps34-gx10-1*`
sessions and `reachy-iv` excluded **first**, by `session_id`.

---

## 1. The knob: ON in the running child, since 2026-10-24 04:51:00.867Z

The brain's `MainPID` is **3232963**, the `uv` **launcher**; the real child is
**3232968** (`pgrep -P 3232963`), and **the reading is of pid 3232968**, taken
through a non-executing parser for those two names only, those two printed:

`BRAIN_DECIDE_ADDRESSED = '1'`; `BRAIN_DECIDE_ADDRESSED_MIN_P` **ABSENT**, so
the floor is `DEFAULT_MIN_P['addressed']` = 0.9.

The 0.9 is confirmed on the rows, not inferred: `$.min_p` is `0.9` on **1,276 of
1,276**, `$.options` is `["robot","room","other_person","self"]` on all 1,276
(2h, 3a).

**`/health` does not publish the knob**: 888 leaf paths, 24 match
`address|decide`, and `.gates` carries no `addressed` field — a reader settling
"is the shadow ask armed" from `/health` cannot. What it carries is
`.social.decision.questions.addressed`: `state: not_usable`, `floor: 0.9`,
`asked: 0`, `max_top_p: None`. **That `asked: 0` is this boot only** (the watch
is process-local; the brain restarted 17:49:21Z), not a statement about the six
days — taking it as one would repeat row 2.5's own fault.

**The first boot that carried it, from the journal's own timestamp:**
`2026-10-24T04:51:00.867108Z` (`journalctl --user -u brain.service … | grep ':
Started brain.service'`). `brain.env`'s mtime is **not** his edit — it has been
written since (2026-10-30 01:50:06Z) — so the boot is fixed from the journal and
bracketed by the rows: the first `addressed` row is 2026-10-24T04:59:52.165Z,
8 m 51 s after that start, the next start 4 h 37 m later. Epoch
`1792817460.867108` is the lower bound of every query here.

## 2. The ask rate: 1,276 asks over 222 turns of his

`addressed` rows all-time, capped: **1,276** (P1), of which **0** precede that
boot. His voice turns on the live session over the same span, the
**denominator**: **222** (2c; 223 before the phantom exclusion, 2d). CONTROL,
same span and `source=`: `worth` 159, `response` 6 (2f).

**1,276 / 222 = 5.75 asks per turn he actually took.** The question is asked on
the gate's incoming utterance stream, not on his turns: of the 1,276, **1,049
(82.2%)** carry `live_answer: not_robot` — speech the live path had already
classified as overheard — and **227 (17.8%)** carry `robot`. On the turn side all
1,006 `overheard` rows and 219 of 220 `voice` rows have an ask within 2 s; the 2
`web`, 78 `social` and 47 `presence` rows have none (2j), and 1,276 − 1,225 =
**51 asks have no `turns` row at all** (utterances the gate asked about and
dropped). **0 fallbacks**: `$.fallback` false and `$.fallback_reason` null on
1,276 of 1,276 (2g), so every ask was answered. Asks by day: 60, 418, 67, 259,
23, 152, 294 (2i) — a rate, not one lump.

## 3. The posterior: it almost never clears 0.9, and the stock floor fires 3 times

CONTROL (3a): `chosen` is the argmax of `probs` on **1,276 of 1,276**, the four
probabilities sum to 1 on all (0.999999–1.000001), every row has exactly four.
`top_p` is read as `probs[chosen]` — what the writer computes
(`decision/client.py:167`) — not as `MAX(probs)`.

| p10 | p50 | p90 | min | max |
|---|---|---|---|---|
| **0.3808** | **0.5276** | **0.7502** | 0.2798 | 0.9945 |

| floor | cleared | **would fire** (cleared AND `chosen` in `ADDRESSED_SUPPRESSING`) |
|---|---|---|
| 0.5 | 745 | 518 |
| 0.7 | 196 | 114 |
| 0.8 | 76 | 19 |
| **0.9 (stock)** | **47** | **3** |

The gap is the asymmetry built as data (`questions.py:131`): `robot` is not in
the suppressing set, so a cleared `robot` can never spend the floor, and 44 of the
47 rows clearing 0.9 chose `robot`. **The stock floor would have changed 3 turns
in six days out of 1,276.** `chosen` census: `self` 540, `other_person` 377,
`robot` 353, `room` 6 (3b) — `room` never exceeds 0.5526.

## 4. The shadow verdict: 72.6% is the ceiling, 17.9% at 0.9, no floor separates

The live axis is `$.live_answer` on the decision row itself, written by
`brain/src/brain/turn/gates.py` from the same `Ruling` the state machine produced
on that turn. It is **non-null on 1,276 of 1,276** (`robot` 227, `not_robot`
1,049): the gate judged every asked turn, so there is no `cannot_tell` hole.
**The `social.addressing` row is not a per-turn record**, so the brief's "the
same turn's row" mostly does not exist: 2,117 transition rows against 1,276
asks, but only **91 asks have any transition row within 2 s** (4m) — a
transition is written on a change of state and an utterance inside an
already-open conversation writes none. Neither row carries a joinable key
(`turn_id`/`run_id` json-null on 1,276 of 1,276, 5d), so the two-by-twos are
built from `live_answer` at its writer and the transition rows are joined by
nearest `ts` within 2 s for the listing only.

**(a) Answer agreement, floor-free** — the engine's four options folded onto the
live path's two; the **ceiling** any floor can reach (4b):

| | engine `robot` | engine `not_robot` |
|---|---|---|
| live `robot` (227) | **115** | 112 |
| live `not_robot` (1,049) | 238 | **811** |

**926 / 1,276 = 72.6%.** The shape matters more than the size: the engine says
`not_robot` on **112 of the 227 turns the live path admitted (49.3%)** — an
unfloored consumer would have silenced the robot on about half the turns he
addressed to it. **(b) At 0.9, the engine's effect as a consumer** (4c), which
suppresses only when the floor clears and the answer suppresses:

live `robot` → effect `robot` **226**, effect `not_robot` 1; live `not_robot` →
effect `robot` 1,047, effect `not_robot` **2**.
**228 / 1,276 = 17.9% agreement at 0.9** — agreement by abstention: the floor
fires 3 times and is **wrong on 1 of the 3**.

**(c) The best-separating candidate floor is the loosest one, which is the
finding.** The sweep 0.30→1.00 in 0.05 steps (4d) is **monotonically decreasing**
— 72.3% at 0.30, 47.9% at 0.50, 24.5% at 0.70, 18.3% at 0.80, 17.9% at 0.90,
17.8% at 0.95 — with no interior maximum. Of the brief's four candidates 0.5 is
best (611/1,276 = **47.9%**; 451/598/67/160), and only because it is loosest.
**No floor separates this question's right answers from its wrong ones.**

**(d) Why, measured: confidence does not predict correctness here** (4e, 4f) —
the concern ruling 61 was raised on, which results 157 could answer only at n=1:

| | n | median `top_p` | mean | ≥0.8 | ≥0.9 |
|---|---|---|---|---|---|
| agrees with the live path | 926 | **0.5298** | 0.5571 | 65 (7.0%) | 45 (4.9%) |
| disagrees | 350 | **0.5244** | 0.5357 | 11 (3.1%) | 2 (0.6%) |

The medians are indistinguishable. There is a little signal in the tail (4.9% of
agreements clear 0.9 against 0.6% of disagreements) but it lands almost entirely
on `robot` answers the floor can never spend, which is why (b)'s three firings
are 2 right and 1 wrong.

**The disagreements that would cost him a reply** (both rows' fields in
`bench/334/05-…txt`): 112 rows where the engine chose a suppressing option on a
turn the live path admitted — **67 at ≥0.5, 14 at ≥0.7, 6 at ≥0.8, 1 at ≥0.9**;
84 of the 112 have no transition row within 2 s. The one at 0.9 is
`2026-10-29T18:18:27.572Z, chosen other_person, top_p 0.9235, live robot,
state_chars 13, latency 75 ms, no transition row`. The ten most recent at ≥0.5
are in the raw file by timestamp; one (2026-10-30T16:16:34.646Z,
`other_person` 0.6376, 136 chars) sits on an `opening -> open` transition with
reason `reply` — the engine called `other_person` on the turn with which he
answered the robot.

## 5. What the ask costs: 85 ms at the median, on the turn's own path

The rows **do** carry their own timing: `$.latency_ms` is non-null on 1,276 of
1,276 — min **74**, p50 **85**, p90 **112**, p99 **222**, max **456**, mean 94.8
(5a, 5b). CONTROL, same service and span: `worth` n=159, min 102, mean 111.9,
max 210 (5c). **A per-turn total is NOT CARRIED**: no turn-latency field, and
`turn_id`/`run_id` json-null on 1,276 of 1,276, so these rows cannot be joined to
a turn's own timing. The with/without comparison does not exist inside the span
either — the knob has been on continuously since the 04:51:00.867Z boot, so there
are no "without" turns, and reaching back before it would be another regime.
What **is** measured is that the ask's latency is additive: it is taken at
`brain/src/brain/turn/gates.py:2226`, an `await` in the gate chain before
`_addressing` rules and before the turn is admitted, so 85 ms at the median and
112 ms at p90 land on every turn reaching the addressing gate, his included.

## 6. The choice is Ryan's. The numbers favour stopping the ask.

Named, not made: the three options are his — **give it a floor**, **keep it as
shadow**, **stop asking** — and this is a recommendation he may accept or reject.

- **A floor** is what the numbers argue against hardest. At 0.9 it fires 3 times
  in 1,276 and is wrong on 1 of the 3; loosening buys coverage by buying error
  (67 of his admitted turns silenced at 0.5), and the sweep has no interior
  maximum, so no floor pays. The ceiling on any floor is 72.6%, against a state
  machine already deciding well enough that 228 went to enforce.
- **Shadow** costs 85 ms at the median on every turn he takes plus a model call
  per utterance at the overheard rate (1,276 calls in six days, 82% about speech
  already classified as overheard), and buys a distribution now read. A second
  six days of these rows would answer no question this read leaves open.
- **Stop asking** is where the measurement he gated it on points: 61 asked for a
  baseline before arming, the baseline exists, and the question as posed does not
  separate. `BRAIN_DECIDE_ADDRESSED` unset in `brain.env` turns the ask off at
  the next restart with no code change, and the 1,276 rows stay as the record.

If he wants it kept alive, the thing to change is not the floor but the state it
is asked about: the engine gets the utterance text and nothing else
(`state_chars` is the row's only state field) while the live path has the
addressing state, the roster and the overheard count. A build brief, not a knob.

