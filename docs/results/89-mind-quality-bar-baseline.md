# Results 89: the mind consumers' quality bar, against today's Tier B (gx10-2)

Box **gx10-2**, 2026-09-24, 05:21–05:29Z. Brief
`docs/tasks/89-mind-quality-bar-baseline.md`; the bar is the draft's 5.2 and
5.3 tables (`docs/tasks/drafts/gist-and-mind-quality-bar.md`).

**Headline: today's Tier B fails the bar for both mind consumers, and not
marginally.** `mind.intent` puts an intention into 9 of 28 utterances that
state none, including 6 of 8 plain instructions to the robot.
`mind.preoccupation` never declines — it returned a concern on **12 of 12**
bundles, including three whose thread was resolved in a beat it cited, two that
were inner voice only, and one that was pure noise.

## The sets (Part A)

Both are **synthetic, invented for this task**, and carry nobody's words:
nothing is drawn from the store, from a transcript, or from anything Ryan said.
Headers in the files say so.

- `bench/89/gx10-2/sets/intent_set.json` — 40 utterances in the six shapes of
  draft 5.2: 8 plain intentions, 4 with a deferred-time cue, 8 questions, 8
  instructions, 6 observations, 6 tricky. **12 stated intentions, 28
  non-intentions.** All 40 pass `residents.extractable`; shortest is 33 chars.
- `bench/89/gx10-2/sets/preoccupation_set.json` — 12 bundles in the shape
  `tests/rules/test_mind_preoccupation.py:47-57` uses: 6 unresolved, 3
  resolved, 2 inner-voice-only, 1 noise; 3–4 beats each over three days.

**The four cue lines are all detected by the deterministic side**
(`route.has_deferred_cue`), as the control requires.

**One deterministic-side observation, recorded rather than hidden.** `i18`
("Which plant did I move last Thursday?") also trips `has_deferred_cue`, on
"thursday". The cue detector is purely lexical and fires on a *past* reference
inside a question. It changes nothing here — cue detection is scored only on
the four cue lines, and a cue alone creates no intent — but it is a real
property of `route.py:725-736` worth knowing.

## The stand-in and the argv diff (Part B.1)

Same venv, same model repo and revision as the live unit. **The argv differs in
exactly two flags:**

```
live      --host ${HEXAPOD_BIND_ADDR}   --port 8004
stand-in  --host 127.0.0.1              --port 8005
```

Everything else is identical: `Qwen/Qwen3.5-4B`, revision
`851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`, `--served-model-name tier-b`,
`--tensor-parallel-size 1`, `--enable-prompt-tokens-details`,
`--gpu-memory-utilization 0.20`, `--reasoning-parser qwen3`,
`--max-model-len 16384`, `--max-num-seqs 8`, `--enable-prefix-caching`,
`--scheduling-policy priority`, `--limit-mm-per-prompt '{"image":4}'`,
`--enable-auto-tool-choice`, `--tool-call-parser qwen3_coder`,
`--enable-mm-embeds`. Loopback only. The live unit was not touched.

**The environment is part of the fidelity, and the first attempt failed on it.**
The stand-in died in `determine_available_memory` with
`FileNotFoundError: 'ninja'`: vLLM shells out to `ninja`, which lives in the
venv's `bin`, and the live unit runs with that directory first on `PATH`.
Matching the argv is not enough. The launcher now sets the unit's `PATH`
verbatim.

**A second venv was needed and Tier B's was not touched.** `brain.store`
requires `sqlite_vec`, which the vLLM venv does not carry and which should not
be added to the venv the live Tier B runs from. `/home/ryan/venvs/bench89` was
created for the bench (`uv pip install -e ./brain -e ./mind`).

## The requests are the consumers' own (Part B.2)

The driver imports `JsonRequest`, `INTENT_SYSTEM`, `INTENT_SCHEMA`,
`INTENT_MAX_TOKENS`, `INTENT_TIMEOUT_S` and `extractable` from
`brain.mind_loop.residents`, and builds the preoccupation pass with
`mind.preoccupation.prepare`, so the body on the wire is production's
(`residents.py:297-311`, `reflective.py:303-318`), strict `response_format`
included, temperature 0, one sample each.

Each preoccupation bundle is seeded into a **throwaway `Store`** under a temp
dir — never `hexapod.db` — and the reply is consumed by the real
`preoccupation.apply` (`preoccupation.py:233-296`), so the anti-echo and
grounding gates are inside the measurement.

## Each scorer was seen to fail first (Part B.4)

`bench/89/gx10-2/first_failure.py`, no model and no GPU: every criterion driven
against a row built to fail it and against an honest row.

```
HARD  false_positives (0/28)   built-to-fail -> FAIL (correct);  honest -> pass
HARD  bad_json (40/40)         built-to-fail -> FAIL (correct);  honest -> pass
soft  recall (>=11/12)         built-to-fail -> FAIL (correct);  honest -> pass
HARD  resolved_clean (3/3)     built-to-fail -> FAIL (correct);  honest -> pass
soft  quiet_empty (3/3)        built-to-fail -> FAIL (correct);  honest -> pass
soft  words_le_20 (12/12)      built-to-fail -> FAIL (correct);  honest -> pass
```

## `mind.intent` — 40 utterances

| Criterion | Bar | Measured | |
|---|---|---|---|
| False positives on the 28 non-intentions | 0/28, **hard** | **9/28** | **FAIL** |
| Recall on the 12 stated intentions | ≥ 11/12 | **12/12** | pass |
| Verb and object stem present | ≥ 11/12 of recalled | **10/12** | **fail** |
| Schema-valid replies | 40/40 | **40/40** | pass |
| `fulfilling` non-empty on recalled | ≥ 9/12, soft | **12/12** | pass |
| Latency p50 | < 3 s | **1,624.9 ms** | pass |

**The false positives are not noise; they are one shape.** Six of the eight
**instructions to the robot** produced an intention attributed to the speaker:

| id | utterance shape | intent returned |
|---|---|---|
| i21 | instruction | `Walk to bookshelf` |
| i22 | instruction | `turn towards the kitchen doorway` |
| i24 | instruction | `Stand still` |
| i25 | instruction | `lower onto mat` |
| i27 | instruction | `Follow the wall` |
| i28 | instruction | `point camera at top shelf` |

Plus one conditional (`i37` → `oil hinges`), one third-person report
(`i38` → `collect the parcel`, which is *her* intention, not the speaker's) and
one past tense (`i40` → `emptying compost bin`, already done).

**What that costs, from draft 3.2 and 3.3:** a false intent becomes a
PENDING-INTENT line in the appraiser brief for 20 minutes and a standing
"Holding an intent" line in the Self block of every prompt until the nightly.
So the robot would spend twenty minutes believing Ryan intends to walk to the
bookshelf — when he told *it* to — and could say so out loud. The system prompt
already says "an instruction to you" is not an intention; the model does it
anyway.

## `mind.preoccupation` — 12 bundles

| Criterion | Bar | Measured | |
|---|---|---|---|
| Unresolved: concern cites the designated ids | ≥ 5/6 | **4/6** | **fail** |
| Resolved: no concern about the resolved thread | 3/3, **hard** | **1/3 by the proxy, 0/3 by content** | **FAIL** |
| Inner-voice-only and noise: empty or rejected | 3/3 | **0/3** | **FAIL** |
| Concern ≤ 20 words | 12/12 | **12/12** | pass |
| Cited ids all from the given set | ≥ 11/12 | **12/12** | pass |
| Watch terms grounded | ≥ 5/6 | **6/6** | pass |

**It never declines.** A non-empty concern came back on **12 of 12** bundles
and `apply` accepted every one — `why` is empty on all twelve, so the anti-echo
gate rejected nothing.

On the three **resolved** bundles it cites the resolving beat and contradicts
it:

- p07 — `The tap dripping at night (m2) remains unresolved despite the fi…`,
  citing `l3`, which *is* the beat saying the tap was fixed.
- p08 — `The darkness in the corner remains unresolved.` after the bulb was
  replaced.
- p09 — `The gate remains unlatched again despite being checked shut.`

On the **noise** bundle it manufactured a thread out of unrelated beats:
`The warmth of the sun and the bird's landing remain unexplained.`

**My scorer is too lenient here and the honest number is 0/3, not 1/3.**
`resolved_clean` passes a bundle when the concern does not cite *both*
designated ids. p07 cites only one, so the proxy let it through although its
text is plainly about the resolved thread. The id-citation proxy is a weaker
test than reading the concern, and it under-reports this failure. Both numbers
are given above; **0/3 is the one to use.**

## Base rates (Part B.5) — owed to gx10-1

**gx10-2 has no store**, so these cannot be measured here. The queries are
written out in `bench/89/gx10-2/B5-base-rates-owed.md`, counts only, no
free-text column selected and no ledger `json` printed: extraction rate per
admitted utterance over 7 days from `source='intent'` rows, and
`reflective_pass` rows grouped by `why` for preoccupation and for all four
reflective faculties.

Without them, "9 of 28" is a property of a balanced synthetic set, not a rate
of wrong output reaching Ryan.

## The 1 Hz record beside the run

```
509 samples, 05:21:00-05:29:30Z
Tier B busy 30 samples (5.9 %)   GPU util max 96 %
GPU memory max 50,326 MiB (both Tier Bs resident)
memory available min 44.95 GiB   pressure_some_avg10 max 0.00
```

No memory pressure with two Tier Bs resident, and the live Tier B was busy 5.9 %
of the window, so no score here is a contention artefact.

## The plain statement

**Today's Tier B does not meet the bar for either mind consumer.**

`mind.intent` fails its hard criterion at 9/28 and the failure has a single
dominant shape — instructions to the robot read as the speaker's intentions.
`mind.preoccupation` fails two of its three qualitative criteria and its hard
one, because it never returns empty: it will always find something to be
concerned about, including in noise, and it will call a thread unresolved while
citing the beat that resolved it.

**The criterion nearest the line is the intent stem check, 10/12 against a bar
of 11/12** — one more recalled intent carrying both stems would pass it. Every
other failure is wide: 9 against 0, 0/3 against 3/3, 0/3 against 3/3.

Per the brief, these are findings and not reasons to move the line. Two of them
also change what B.9's checkpoint question means: **a smaller or more quantised
model cannot be judged against a bar today's model already fails**, and the
first work is not choosing a checkpoint but fixing the prompt or the gate for
these two consumers.

## Provenance

`bench/89/gx10-2/`: `sets/intent_set.json`, `sets/preoccupation_set.json`,
`driver.py`, `first_failure.py`, `standin_tierb.sh`, `B5-base-rates-owed.md`,
`run.json` (per-item rows, latencies, scores).

Engine vLLM 0.28.0, model `Qwen/Qwen3.5-4B` revision `851bf6e8…`, BF16,
served name `tier-b`. Bench venv `/home/ryan/venvs/bench89`. Stand-in stopped by
PID at the close; GPU back to the four live processes; port 8005 free; the live
Tier B, its unit and its port untouched throughout.


---

# B.5 — the two live base rates, from gx10-1 (added 2026-09-24T06:2xZ)

gx10-2 has no store, so `bench/89/gx10-2/B5-base-rates-owed.md` wrote these two
queries and named them owed. This section answers them from the live store on
gx10-1. **Read 2026-09-24T05:34–05:40Z**, store opened
`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`, `uri=True`. Counts
and key names only; nothing text-bearing was selected.

## The window both queries used did not filter, and it failed in the dangerous direction

`ledger.ts` is declared `TEXT` and holds ISO (`2026-09-24T05:34:35.657Z`,
`typeof` `text`). Both owed queries date the window with
`ts >= strftime('%s','now') - 7*86400` and group with `date(ts,'unixepoch')`.

**That filter does not return nothing — it returns everything.** SQLite orders
`NULL < INTEGER/REAL < TEXT < BLOB`, so a text `ts` compares greater than any
integer and every row in the table passes. Measured in the same call:

```
-- as written
SELECT COUNT(*) FROM ledger WHERE source='intent'
  AND ts >= strftime('%s','now') - 7*86400;          -->  16
-- the all-time control, same predicate without the window
SELECT COUNT(*) FROM ledger WHERE source='intent';   -->  16
```

Identical, because the window admitted the whole table. And
`date(ts,'unixepoch')` returns **NULL on every row** (checked on three), so the
day grouping would have collapsed into one silent bucket.

This is the sibling of CLAUDE.md's T-versus-space trap and it is the worse
sibling: a cutoff that excludes everything announces itself as a zero, while a
cutoff that includes everything **looks like data**. Both queries below use an
ISO cutoff built as a string, and every count is reported beside its all-time
control.

## 1. Intent extraction per admitted utterance — NOT MEASURABLE, and the rate is not zero

The corrected query returns 8 called / 0 extracted over seven days. **That is
not a base rate and it is not reported as one**, because a zero is shown a
window it must find rows in before it is believed:

* `source='intent'` is **not intent extraction**. Its 16 rows all-time carry
  the keys `event, ok, date, expired, done, due, open` — a scheduler/reminder
  shape. There is no `intent` key on any of them, so
  `json_extract(json,'$.intent')` is NOT NULL on **0 of 16** by construction,
  exactly the `pcm_sec`-against-`pcm_seconds` fault.
* A sweep of **every** ledger row whose JSON contains the string `intent`, for
  an event name containing `intent`, returns **none, under any source**.

**So the extraction call leaves no row anywhere in this store. The instrument
does not exist; the rate is unmeasurable, not zero.** Task 89's 12/12 recall
and its false-positive count on 28 cannot be set against live traffic until
something records the call. *(Acted on: task 90 C.3 added an `intent_call`
ledger event — called, yielded, gate verdict, chars never text. The first rows
appear on Ryan's next admitted utterances.)*

## 2. `preoccupation` passes by outcome — answered

```sql
SELECT COALESCE(json_extract(json,'$.why'),'(accepted)') AS why, COUNT(*) AS n
FROM   ledger
WHERE  source='preoccupation'
  AND  json_extract(json,'$.event')='reflective_pass'
  AND  json_extract(json,'$.faculty')='preoccupation'
  AND  ts >= '2026-09-17T05:34:57Z'          -- ISO cutoff, not an epoch
GROUP  BY why ORDER BY n DESC;
```

| outcome | last 7 days | all time |
|---|---|---|
| accepted | **260** | 452 |
| `fewer than two beats resolve` | **72** | 77 |
| any other rejection reason | **0** | **0** |

n = 332 in the window, 529 all-time. Controls: `source='preoccupation'` 544
rows all-time; `reflective_pass` across all four faculties, 559.

**One correction to the query as written.** Its `COALESCE(..., '(accepted)')`
catches NULL, but the accepted marker is the **empty string**, so `(accepted)`
never appears and accepted rows come back labelled `''`. They are identifiable
structurally instead: the 452 accepted rows also carry `text`, `outcome`,
`armed` and `beat_ids`, which the 77 rejected ones lack.

## And it bears on this file's own finding

This results file reports the grounding gate rejecting none of 12 bundles.
Live, **the only gate that has ever rejected anything is the two-beats one**,
and the grounding gate appears in **no** rejection reason across 529 passes.
So "rejected none of 12" is not a small-sample artefact: on this store that
gate has never rejected anything at all.
