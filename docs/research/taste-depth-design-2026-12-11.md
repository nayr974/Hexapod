# Tastes: one thing, how much, how fresh, and what it does to the mood

Design, 2026-12-11. Status: REVISED after review (section 7), for Ryan. Nothing here is built. It replaces briefs 947 and 949 (held on his word: "let's put a bit more thought into this, write a spec, have a review done on it").

Serves `docs/architecture/personality.md` sections 5.1 (mood) and 5.3 (tastes). Decisions: 391 (a taste is its own or not recorded), 395 (a feeling about its situation is not a taste), 396 (its reaction to what is done to it is its own), 397 (strength, and a depth that builds), 398 (a taste raised in talk moves the mood at once), 399 (neither built without limit nor un-liked by disuse).

## 1. What he asked for

| His words | Requirement |
|---|---|
| "should there be a measure of how much it likes or dislikes something? that could accumulate over time?" | R1: a taste carries how much; it builds with real occasions |
| "If I tease it about butter in it's joints it might anger quickly" | R2: a taste raised in talk reaches the reply and the mood in that turn |
| "how do we prevent these from building to infinite ... purely addative?" | R3: every quantity is bounded by its shape |
| "People don't un-like things just because they haven't done them in a long time" | R4: an established taste is not worn away by disuse |

## 2. What the code does today

Read from `origin/main` 16606ff21 and the live store (`mode=ro`, 2026-12-11).

### 2.1 Storage and identity

| Fact | Where |
|---|---|
| A verdict's key is the exact slug of the miner's phrase: `concept::<slug>` | `mind/src/mind/taste.py:1088`, `:376` |
| The miner's spelling hint leaves out every concept row, so an existing taste's wording is never offered | `taste.py:659` |
| Every verdict is also written as an opinion (`opinion_add`, stance ±0.7), and the nightly promotion writes it back as a second, plain-slug taste row | `taste.py:1146`; `mind/src/mind/becoming.py:3065-3102` |
| 791 held rows = 364 concept + 427 plain; 357 of 434 distinct stems are twins; twins can disagree in sign ("being talked to" −0.10 / +0.43) | live store |
| Median distinct exchanges behind a taste: 1; p90: 1; max 7. Three things were renewed on five or more days | live store |
| Of the 200 nearest label pairs (cosine ≥ 0.77), a blind Tier B read called 124 the same thing (42 groups, up to 254 rows; the read is generous) | bench, 2026-12-11 |

### 2.2 Arithmetic

| Quantity | Rule | Fault against R1 to R4 |
|---|---|---|
| Impression | every verdict is ±`VERDICT_MAG` 0.7, whatever was said | no strength (R1) |
| Target `charge` | `c ← c·0.5^(Δt/21 d)`, then `c ← c + 0.5·(imp − c)`; decayed only when the next note arrives, never on read | saturates at 0.7 in three or four; a stale charge reads as fresh; one opposite verdict takes +0.7 to exactly 0 (R1, R4) |
| Target `conf` | `conf ← conf + rate·(1 − conf)`; one verdict gives 0.6, over both gates | only rises; gates nothing in practice |
| Concept `charge` | mean of the last 12 receipts; nightly ×`0.5^(days/21)`, overwritten by the next receipt | same |
| Concept `conf` | `0.15 × len(nights)`; `nights` is never trimmed | only rises |
| Opinion `stance` | same sign grows by 0.15 to 0.3 per verdict to ±1, no decay | only rises (R3) |
| `n`, `keywords` | only grow; `keywords` widens what `resolve` matches | R3 |

### 2.3 Readers

| Reader | Reads | Live |
|---|---|---|
| Self block lines 7 and 8 (`self_block.py:403`) | the two precomputed lines (top 5, likes first, so with five likes no dislike shows; 4 concepts) | yes; 9th and 10th of 17 lines, the block dropping from the end when over 130 tokens |
| Exchange appraisal prompt (`exchange_appraisal.py:244`) | the two lines, as text | yes |
| Relief "What you like" (`activities.py:859`) | `taste_line` | yes |
| Music `_taste_match` (`activities.py:839`) | gated > 0, label equals an artist | yes |
| `goals.own_ground`, `interest_work` (`goals.py:2068-2140`) | `taste_line`; raw charge > 0 | yes; ignores `retired` |
| Mood rule 51, a track playing (`mood.py:2409`) | `resolve("artist — title")` | 0 in 7 days |
| Mood rule 52, an object seen (`mood.py:2441`) | `resolve(class)`, \|c\| ≥ 0.30 | 273 in 7 days |
| Route taste gain (`route_effects.py:206`) | concept charge × conf | NOT live under `BRAIN_SOCIAL_MOMENT=1` |
| Moment gate's "taste" term (`moment.py:6787`) | NOT tastes: `mind.spent` and the nearest OPINION by cosine ≥ 0.78 | yes, range 0.80 to 1.20 |
| `position.care_lines`, `selfhood.offer_tastes`, `concept_candidates` | gated rows; `offer_tastes` uses the nights gate as "has stood" | yes |
| `people._taste_words`, `interest_work` | `keywords`, `src`, `last` | yes |
| `taste_origin.gather` / `held`, the console | raw `charge`, `n`, `evidence` | yes |

Readers split on the key prefix: `taste_line`, `resolve` (rules 51 and 52), `lookup` and `care_lines` read plain rows only; `concept_line`, `offer_tastes` and `concept_candidates` read concept rows only. A concept row is felt only after three nights (a liking) or four (a dislike); the promoted plain twin at conf 0.7 is how a one-night verdict is felt today. `decay_and_prune_concepts` is the only nightly re-render of the saved lines.

### 2.4 Taste and mood

- No per-turn match of his words against tastes exists. Warm memory holds pages, facts and moments only.
- The only route from talk to mood is the after-exchange appraisal (Tier B), which sees the taste lines as text: 212 of 797 exchanges landed in 7 days; what a taste contributed is not recorded.
- Mood writes no taste: `dislike_capture` (rule 57) has no caller.
- The appraisal's trace multiplier has no bound (one move of 3.65 on 12-06): brief 948, not in this spec.

## 3. Design

Three briefs, in dependency order.

### 3.1 Part A: a reaction finds its taste

Depth cannot build while a second occasion is written as a new row.

1. **The miner reads an exchange once, not a line at a time** (brief 946 gives it the exchange). Its unit of output is one answer per thing per exchange. The dedup key is the taste and the exchange's first turn id.
2. **Found by meaning.** After the thing is named (`target_named` included), the candidates are the six standing tastes nearest it by embedding of label and gloss. The call answers with a fixed token, `C1` to `C6` or `none`; the schema does not change per call. `none` mints a new row.
3. **A miss is repaired.** A nightly pass puts each row minted that day against its neighbours with the same judgement and joins what is the same thing. Every join writes a row and is reversible (6).
4. **Same thing, not same family.** "being called robot" and "getting called robotic" are one thing. "being called robot" and "clanker" are two. No family or alias table.
5. **A row does not drift.** The first wording is the label and the vector's source. Later wordings are kept in `said_as` (bounded) for display and are not matched on.
6. **Joining is a pointer.** The joined row gets `joined_into`; each occasion keeps the key and wording it was written under; the surviving row's numbers are a replay of its occasions. Un-joining removes the pointer and replays both. Test: join then un-join restores both rows exactly.
7. **The held rows.** Same-thing groups are judged pair by pair on Tier A with both rows' evidence exchanges, not labels alone. Dry run by name to Ryan. A group whose members disagree in sign is left apart unless the full pass's `shown_sign` settles it.

In this brief the twin keyspaces and the nightly opinion promotion are left as they are: readers depend on them until Part B moves every reader.

Bar, marked blind before the build, both ways: 60 pairs from the store. 30 a reader calls the same thing, ten of them drawn from outside each other's six nearest neighbours so a top-six miss is measured; 30 near neighbours that are different things. At least 26 of 30 same are joined; at most 1 of 30 different is joined.

### 3.2 Part B: occasions, strength, and how much

**An occasion** is one exchange (bounded as `taste_origin.exchange_turns` bounds it) in which the robot shows a reaction to the thing. Its time is the exchange's own time, not the miner's clock, so a backlog scan is not a binge. One ledger row each: taste, sign, strength, the exchange's turn ids, the wording, origin, and `primed` when the raised-taste line of Part C rode in that exchange.

**Strength** is read in the miner's call from the robot's own words across the exchange: mild 0.3, clear 0.6, strong 1.0. Mixed or none is no occasion.

**How much.** A taste holds a sign and two parts. `L = K + R` in [0, 1].

| Part | Meaning | Changed by |
|---|---|---|
| `R` recent | what recent occasions put there | occasions; fades with a 21-day half-life, applied at every read and before every update |
| `K` kept | what coming back to it has confirmed | spaced occasions; contrary occasions; never by time |

At an occasion of the same sign, strength `s`, `Δ` days after the previous occasion (`g = 0` at the first):

```
fade:     R ← R · 2^(−Δ/H)
spacing:  g = 1 − 2^(−Δ/τ)
confirm:  m = κ(s) · g · R            K ← K + m     R ← R − m        κ(s) = min(1, κ · s / 0.6)
move:     d = a · (s − (K + R))
          d ≥ 0:   K ← K + g·d        R ← R + (1 − g)·d
          d < 0:   take |d| from R, then from K
```

At a contrary occasion (opposite sign, strength `s`): fade `R`; take `b · s` from `R` then `K`; if that passes zero the sign turns and the remainder is the new sign's `R`.

`H` 21 days, `τ` 7 days, `a` 0.3, `κ` 0.5, `b` 0.3. Five settings and three strength values, in the console.

| Property | Why it holds |
|---|---|
| Bounded (R3) | every move is toward `s ≤ 1`; confirmation moves `R` to `K` and creates nothing; fading happens before confirming, so nothing is banked that a reader could not already see |
| No ratchet | the move runs both ways: a thing it now reacts to mildly drifts down to mild. Weekly clear reactions with 5% misread as strong hold a mean of 0.63 over three years |
| Kept by coming back (R4) | a spaced occasion puts its own contribution, and what is left of `R`, into `K`. `K` does not fade |
| A strong reaction is kept sooner | `κ(s)`: his answer to question 1 |
| A binge is a phase | within a day `g` is near 0, so it all sits in `R`; a later return keeps it: his answer to question 2 |
| A liking can sour | a strong contrary occasion takes 0.30, whatever the depth: a liking kept at 0.59 goes to 0.29, then turns |
| Contrary outweighs agreement | a clear contrary takes 0.18; a clear agreeing occasion gives at most 0.18, and less the deeper the taste |

| Occasions | `L` after the last | `K` kept | `L` a year on |
|---|---|---|---|
| 1 mild | 0.09 | 0.00 | 0.00 |
| 1 clear | 0.18 | 0.00 | 0.00 |
| 1 strong | 0.30 | 0.00 | 0.00 |
| 2 clear, a week apart | 0.28 | 0.10 | 0.10 |
| 2 clear, a year apart | 0.18 | 0.18 | 0.18 |
| 2 strong, a week apart | 0.47 | 0.21 | 0.21 |
| 3 strong, weekly | 0.59 | 0.39 | 0.39 |
| 5 mild, weekly | 0.22 | 0.14 | 0.14 |
| 5 clear, weekly | 0.44 | 0.33 | 0.33 |
| 5 strong, weekly | 0.75 | 0.63 | 0.63 |
| 10 clear, weekly | 0.54 | 0.50 | 0.50 |
| 10 clear, monthly | 0.57 | 0.57 | 0.57 |
| 4 clear, quarterly | 0.40 | 0.40 | 0.40 |
| 20 mild, weekly | 0.29 | 0.28 | 0.28 |
| 20 strong, weekly | 0.99 | 0.99 | 0.99 |
| 6 strong in one day | 0.88 | 0.04 | 0.04 |
| 6 strong in a day, then 1 mild a year on | 0.12 | 0.12 | 0.12 |
| 20 strong weekly, then 20 mild weekly | 0.30 | 0.30 | 0.30 |

**A single reaction that never recurs fades to nothing in about three months.** This is deliberate and is the one place the design reads R4 narrowly: one remark is not yet a taste, and the miner misreads about one exchange in forty. A second occasion, however much later, keeps it.

**Freshness** `F` in [0, 1], how much it is on its mind: `F ← max(F, s)` at an occasion; `F ← F + 0.3·(1 − F)` when the appraisal confirms the thing was raised in talk without a reaction; fades with the 21-day half-life at read.

**Two derived numbers. Readers take one of them, never the stored parts.**

| Number | Formula | Meaning |
|---|---|---|
| `felt` | `sign · L` | how it feels about the thing when it is in front of it |
| `pull` | `sign · L · (w + (1 − w)·F)`, `w` 0.25 | how much the thing draws its attention unprompted |

**One keyspace, every reader moved, in this brief.** The row shape above replaces `charge`, `conf`, `n`, `nights`, `keywords` and the `TAU` gates; the `concept::` prefix and its filters go; the nightly opinion promotion stops minting taste rows (opinions keep their own row and their readers: `mind.spent`, the moment gate).

| Reader | Takes | Note |
|---|---|---|
| Self block taste line | the deepest by `L` whatever the sign, at least one of each sign when both exist; `F` under 0.1 marked "it has been a while" | re-rendered at save and nightly, with `R` faded |
| Relief "What you like", `goals.own_ground`, `interest_work`, 928's exploring, music `_taste_match` | `pull` | `retired` honoured; `interest_work` no longer reads `src` or `keywords` |
| Mood rules 51 and 52 | `felt`, found by the same meaning match as Part A | thresholds re-set (below) |
| `position.care_lines`, `selfhood.offer_tastes`, `concept_candidates` | `felt`; "has stood" becomes `K > 0` | |
| `people._taste_words` | the label | |
| Exchange appraisal | the line; Part C's raised taste | text |
| `taste_origin.gather` / `held`, the console | occasions, `L`, `K`, `R`, `F` | |
| `decay_and_prune_concepts` | replaced: the nightly pass re-renders the lines and retires by row a taste whose `L` has stayed under 0.01 for 60 days | nothing deleted |
| Moment gate's taste term | unchanged (reads opinions) | question 5 |

**The scale changes, and the thresholds with it.** One verdict is 0.7 today and at most 0.30 here. `LINE_MIN_ABS_CHARGE` 0.1 and rule 52's 0.30 are re-set so that the count each reader fires over a replay of the last seven days is within a fifth of today's; the DONE gives both counts. "No reader exceeds its bound" is tested together with "no reader goes silent".

**Migration.** Occasions are rebuilt from the ledger's verdict rows (not the truncated evidence lists), grouped into exchanges, with each exchange's own time; strength is read for them in a journaled pass, not assumed. `K` and `R` are the replay of those occasions. With a median of one exchange per taste, nearly all start at `K` 0 with `R` already faded. Dry run to Ryan: the thirty deepest and thirty shallowest by name. Nothing deleted.

### 3.3 Part C: a taste raised in talk

What R2 gets, precisely: **the reply in that same turn can carry the feeling; the mood itself moves after the exchange and shows from the next turn.** The appraisal runs after the reply's last token and is cancelled by his next onset; that is unchanged.

1. **At the turn.** Standing tastes above a small `L` have their vectors in warm memory. His utterance is embedded for the match, including the short ones quick recall skips today (under 24 characters): one in-process embed, about 3 ms, no engine call. The nearest taste above a nearness floor is the raised taste, one at most.
2. **One line of state**, placed directly after the mood line so it is not dropped when the block is over budget: what it is, liked or disliked, how much and how long. Plain wording with no intensifier beyond the strength word. It does not tell the reply what to do. The request speculated at the pause carries the same line, byte for byte, or is discarded as today.
3. **The miner runs when an exchange closes**, as a deferrable call his voice cancels, not on the quarter hour. A first tease is then a held taste within the minute, so a second tease gets the line.
4. **The mood.** The appraisal is handed the raised taste by name with `felt`, and its schema gains two fields: `raised` (was the thing in fact the subject: yes / no) and `on_raised` (did the exchange land on it: yes / no). When `on_raised`, the push is today's push scaled by `(1 + g·L)`, `g` 1.0, inside the room the mood has left. The trace is banked from the UNSCALED size, so scaling and the repeat multiplier (948) do not compound. The cause records the taste id.
5. **Freshness** rises only when `raised` is yes. A wrong match costs one true line of state and nothing else.
6. **The line must not deepen the taste by its own weight.** Before landing: 30 exchanges replayed with and without the line; the miner's strength read of the reply compared. If the line raises the read by more than half a step on average, a primed occasion moves `L` at half `a`.

Bars, marked blind before the build:
- The match: 40 of his utterances, 20 raising a held taste (ten of them short) and 20 near misses. At least 17 of the first and at most 2 of the second matched.
- The landing: 40 exchanges in which a held taste's thing is raised, marked up / down / plain mention. Of those marked up or down, at least 80% move, in the marked direction; of those marked plain mention, at most 2 move.
- The base rate: over one week of his real turns replayed, how many turns carry the line. Reported, with thirty at random for Ryan to read.

Latency: the turn-latency invariants gain a rule with its test: the path to first token makes no engine call for the match, and the match with its embed is under 5 ms at p99.

### 3.4 Console

Each taste shows sign, `L`, `K`, `R`, `F`, its occasions (date, strength, wording, primed), `said_as`, and `joined_into`. The settings are editable.

### 3.5 Tests (each red first on its own assertion)

- Ten thousand occasions in a simulated year: `L ≤ 1`.
- Weekly clear occasions with one in twenty read as strong, three years: mean `L` under 0.70.
- Twenty strong then twenty mild, weekly: `L` within 0.05 of 0.30.
- One clear occasion: `L` under 5% of its start a year on.
- Ten clear occasions a month apart, then a year of none: `L` at least 90% of its value; `F` under 10%; one occasion restores `F`.
- Six strong in a day then one mild a year on: `L` under 0.2 (nothing banked unseen).
- Two strong contrary occasions turn a liking kept at 0.59; one does not.
- A contrary clear occasion takes at least what a clear agreeing one gave.
- Ten lines in one exchange: one occasion. A backlog of twenty exchanges scanned at once: twenty occasions at their own times.
- A second wording finds its row; a near neighbour does not; join then un-join restores both rows.
- Each reader in 3.2: fires within a fifth of its count today on the replayed week; none exceeds its bound.
- The butter exchange as said: one occasion, disliking, strong. A tease a minute later carries the line in that turn and the mood moves down after it. "The butter is for me": `raised` yes, `on_raised` no, no move.
- Three strong teases five minutes apart at `L` 1: the total move is within the bound 948 states.

## 4. What this does not do

- No tiers, counters or caps that gate behaviour. Every limit is the shape of a curve.
- No family or alias table; no word list.
- The inner voice proposes no action from a taste.
- It does not change who decides to speak. The moment gate's term is untouched.
- It does not delete a taste. Retiring and joining are by row and reversible.

## 5. Questions put to Ryan, and what was ruled

1. **How fast is "kept"?** "Probably. I think less for stronger reactions, more for weaker reactions - however judged I'm not sure." Built in as `κ(s)`: three strong weekly occasions keep 0.39; five mild keep 0.14.
2. **Does a binge count?** "A phase is fine, subseqent re-enforcment can push it up." As designed.

Questions 3 to 6: "I'll take your judgement on those." The planner's rulings:

3. His merely mentioning a liked thing keeps it on its mind, a little: `F` only, never `L`.
4. Opinions and tastes stay two lists; the copy stops. Opinions still archive at 180 days and turn on one verdict; that is named and not changed here.
5. The speak-first "taste" term is left as it is. It is pointed at `pull` in a later brief, after a week of live values.
6. Forms of address stay separate tastes.

**Still for him to know, not a question:**
- The taste line will show few and shallow entries for the first weeks. That is the true state: almost nothing has been returned to yet.
- A single reaction that never recurs is gone in about three months.
- An old favourite it has not met for months draws a quarter of the attention it would when fresh, and all of the feeling when it comes up.

## 6. Briefs

| Brief | Part | Depends on |
|---|---|---|
| 947a | A: a reaction finds its taste; the nightly repair; the join's dry run | 946; the full pass's apply |
| 947b | B: occasions, strength, `K`/`R`/`F`, one keyspace, every reader, thresholds, migration, console | 947a |
| 949 | C: raised in talk; the miner at the exchange's close; the appraisal's two fields | 947b, 948 |

## 7. Review

An independent review (spec and code, not the author's reasoning) returned "build after fixes" with four blockers. What changed:

| Finding | Change |
|---|---|
| Confirming before fading banked an amount no reader could see (six strong in a day, one mild a year on, kept 0.50) | fade first; a spaced occasion keeps its own contribution instead |
| `L` ratcheted to the strongest read ever (5% misreads took weekly "clear" to 0.96) | the move runs both ways; a noisy-strength test added |
| The contrary rule halved and could never turn a sign; the spec's own test could not pass | an absolute `b·s`, the remainder to the new sign |
| Part A could not land alone: readers split on the key prefix and depend on the promoted twin | the keyspace and the promotion move in Part B with every reader |
| Readers of the retired fields were missed; the scale change would silence rule 52 and empty the line | every reader listed; thresholds re-set against a replayed week |
| "No new call" and "in that turn" were each only partly true | the short-utterance embed, the miner at the exchange's close, and the precise statement of what R2 gets |
| The push scale compounded with the trace; the line could deepen its own taste | the trace banked unscaled; a with-and-without replay before landing |
| Per-call enum; per-line miner; no un-join; drifting `said_as`; a bar that could not see a top-six miss | fixed tokens; one answer per thing per exchange; joining as a pointer with replay; label fixed; the bar redrawn |
| Migration from truncated lists at a flat strength | from the ledger, with strength read and each exchange's own time |
| A simpler one-quantity model meets R1 to R4 | not taken: it keeps every single remark for good. The two parts are kept for one reason, that a reaction never returned to fades; if Ryan would rather a single remark were kept, the one-quantity model replaces 3.2 |
