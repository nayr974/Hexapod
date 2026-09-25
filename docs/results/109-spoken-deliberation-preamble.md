# Task 109 Part A — the spoken deliberation preamble, structurally (gx10-1, 2026-09-25)

READ ONLY. Store opened `file:...hexapod.db?mode=ro` with `PRAGMA query_only=ON`.
No source file changed, no bench run, no model request, no restart.
**No reply text, no transcript and no paraphrase of either appears anywhere in
this file.** Offsets, character counts, marker LABELS, ids, timestamps, field
names and numeric ledger fields only.

Scripts: `<scratchpad>/t109/{bound,pop,detail,req,req2,rt,pos,master,ctrl,lenmatch,order,order2,clause,clause2,power,power2,final,fisher,robust,bound2}.py`

## 0. Bounds and emptiness, driven

`turns.ts` is `typeof()='text'`, ISO-8601 with ms and a trailing `Z`
(`2026-09-25T05:46:31.998Z`). Population `session_id='reachy' AND
role='assistant'`, n = 2,930, 2026-09-06T07:14:44.937Z .. 2026-09-25T05:48:35.504Z.
All four `ts` traps reproduced against turn 7574 (must be IN, 05:46) and 7544
(must be OUT, 03:20) at bound `2026-09-25T04:04:02`:

| bound form | count `ts >=` | verdict |
|---|---|---|
| `'2026-09-25T04:04:02'` | 13 | correct; 7574 in, 7544 out |
| `'2026-09-25 04:04:02'` (space) | 29 | admits all of 09-25 (0x20 < 0x54) |
| `'2026-09-25T04:04:02Z'` | 13 | same here only because the bound is at second precision |
| `''` | 2,930 | admits every row |
| `1790000000` (epoch int) | 2,930 | admits every row |

`typeof(turns.text)='text'` on all 2,930; `text = ''` on **123**, `text IS NULL`
on **0** — the two render identically in the shell, so every "no reply" test
below uses `= ''`, never `IS NULL`.
`model_gateway` rows: `json_type(json)='text'` on **all 30,839** (double-encoded,
`json.loads` twice). `source='gateway'`: `json_type='object'` on all 442,166.

## 1. The population

Instrument (results 104 §5, pre-registered): offset of the first **labelled**
cue tag, `re'\[[A-Z_]+:[^\]]*\]'`.

- replies carrying >= 1 labelled tag: **2,154**
- first-tag offset >= 300: **23** — ids 116, 242, 650, 684, 1434, 3622, 4064,
  4148, 4710, 4909, 5280, 5282, 5284, 5643, 5662, 6716, 6977, 6979, 7161,
  7425, 7448, 7474, 7574. Confirms results 104's count exactly.

First-tag offset over all 2,154 tagged replies (the control):
p50 **0**, p75 5, p90 **48**, p95 98, p97.5 152, p99 **300**, p99.5 403, max 1,463, mean 17.9.
`>=50` 212 (9.84 %) · `>=100` 105 (4.87 %) · `>=150` 56 (2.60 %) · `>=200` 39
(1.81 %) · `>=250` 30 (1.39 %) · `>=300` 23 (1.07 %) · `>=600` 5 · `>=1000` 2.

A broader regex admitting free-form voice cues (`\[[^\]\n]{1,60}\]`) returns the
**same offset on all 23** — no free-form cue stands in front of the labelled one,
so the narrow instrument loses nothing on this population.

## 2. THE INSTRUMENT'S BLIND SET — a correction to the brief

**653 non-empty replies carry no labelled tag at all (23.3 % of non-empty
replies; 7.8 % since 09-23, 18.5 % since the 01:54 block).** A reply with no tag
has no offset, so the pre-registered instrument cannot see it — including
**turn 7544, one of the two turns that motivated this task**: 788 chars,
`spoken`, 62.07 s, 13 chunks, **0 labelled tags, offset undefined**.

Untagged, non-empty, >= 300 chars: **76**, of which **16 were spoken**
(2972, 3182, 3276, 3318, 3500, 4914, 5009, 5274, 5288, 5311, 6340, 6947, 6949,
7442, 7544, 7568). Six of those 16 carry the deliberation signature of §4
(4914, 5009, 5274, 6340, 6949, 7544); the other ten are long replies without it.

**The brief's "the offset of the first cue tag is the instrument that sees it"
is only two-thirds true. It misses every tagless preamble, and 7544 is one.**

## 3. The structural table (the 23, plus 7544)

`off` = first labelled-tag offset; `aft` = chars after it; `ntag` = labelled tags
in the reply; `r1fin` = `tool_loop.request1_finish_reason`; `think` =
`turn_request.thinking`; `rtok` = `model_gateway.reasoning_tokens` per call.

| turn | ts | total | off | aft | ntag | outcome | spoken_ms | chunks | calls | iter | r1fin | thinking | reasoning_tokens | prompt tree |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 116 | 09-06T11:19:20.085Z | 454 | 403 | 51 | 1 | – | – | – | – | – | – | – | NULL | 4b656343ae7e* |
| 242 | 09-06T14:21:16.823Z | 442 | 305 | 137 | 2 | – | – | – | – | – | – | – | NULL | 1928228dc153* |
| 650 | 09-06T20:32:13.079Z | 593 | 504 | 89 | 2 | – | – | – | 0 | 0 | – | – | NULL | 8ae5dd811457* |
| 684 | 09-06T20:43:40.936Z | 571 | 348 | 223 | 1 | – | – | – | 0 | 0 | – | – | NULL | 8ae5dd811457* |
| 1434 | 09-06T23:12:15.978Z | 360 | 300 | 60 | 2 | – | – | – | 0 | 0 | – | – | NULL | 8ae5dd811457* |
| 3622 | 09-11T16:22:25.896Z | 563 | 434 | 129 | 2 | spoken | 43,280 | 10 | 1 | 1 | – | – | NULL | b587fb26b0ef* |
| 4064 | 09-11T20:33:49.876Z | 326 | 301 | 25 | 1 | cancelled | 640 | – | 0 | 0 | – | – | NULL | b587fb26b0ef* |
| 4148 | 09-11T21:21:38.220Z | 759 | 353 | 406 | 3 | spoken | 47,960 | 11 | 1 | 1 | – | – | NULL | b587fb26b0ef* |
| 4710 | 09-13T00:05:52.969Z | 1,162 | 762 | 400 | 3 | spoken | 73,560 | 12 | 1 | 1 | – | – | NULL | ef002352d8ce* |
| 4909 | 09-13T06:07:51.784Z | 569 | 483 | 86 | 1 | cut | 0 | 7 | 0 | 0 | – | – | NULL | e4f3d807acba* |
| 5280 | 09-15T02:18:00.894Z | 599 | 351 | 248 | 3 | cut | 0 | 6 | 1 | 1 | – | – | NULL | e4f3d807acba |
| 5282 | 09-15T02:18:29.861Z | 725 | 365 | 360 | 2 | cut | 0 | 11 | 2 | 2 | – | – | NULL | e4f3d807acba |
| 5284 | 09-15T02:19:25.514Z | 896 | 342 | 554 | 3 | cut | 0 | 6 | 3 | 3 | – | – | NULL | e4f3d807acba |
| 5643 | 09-15T16:39:49.917Z | 962 | 416 | 546 | 3 | spoken | 65,400 | 14 | 1 | 1 | – | – | NULL | e4f3d807acba |
| 5662 | 09-15T19:59:41.511Z | 863 | 420 | 443 | 3 | silent | – | – | 1 | 1 | – | – | NULL | e4f3d807acba |
| 6716 | 09-19T08:21:57.597Z | 1,575 | 914 | 661 | 5 | cut | 43,607 | 15 | 2 | 2 | – | – | **0,0,0,0** | e9ce72c76f7c |
| 6977 | 09-21T05:34:00.490Z | 727 | 460 | 267 | 3 | spoken | 46,680 | 10 | 0 | 0 | – | – | **0,0** | e9ce72c76f7c |
| 6979 | 09-21T05:35:06.165Z | 598 | 367 | 231 | 3 | spoken | 39,560 | 8 | 1 | 1 | – | – | **0,0,0** | e9ce72c76f7c |
| 7161 | 09-21T20:18:49.616Z | 531 | 382 | 149 | 3 | spoken | 38,360 | 8 | 0 | 0 | – | – | **0,0** | e9ce72c76f7c |
| 7425 | 09-24T01:07:06.361Z | 1,175 | 752 | 423 | 4 | spoken | 76,020 | 16 | 0 | 0 | aborted:first_clause | **False** | **0,0** | 3bf62d8ce380 |
| 7448 | 09-24T02:46:40.822Z | 516 | 340 | 176 | 3 | spoken | 34,900 | 8 | 0 | 0 | aborted:first_clause | **False** | **0,0** | 3bf62d8ce380 |
| 7474 | 09-24T07:11:53.501Z | 1,991 | 1,463 | 528 | 4 | spoken | 148,030 | 26 | 0 | 0 | aborted:first_clause | **False** | **0,0** | 626bfbd42932 |
| 7574 | 09-25T05:46:31.998Z | 1,399 | 1,014 | 385 | 4 | spoken | 104,740 | 25 | 0 | 0 | aborted:first_clause | **False** | **0,0** | 076ce2c120ed |
| *7544* | 09-25T03:20:26.026Z | 788 | **none** | – | **0** | spoken | 62,070 | 13 | 0 | 0 | aborted:first_clause | **False** | **0,0** | 0a09eb637a53 |

\* prompt tree by commit time of `prompts/`, not by restart — `brain_started`
rows only begin 2026-09-13T23:19:51.395Z (81 rows). Rows without \* are the last
`brain_started.commit` before the turn, resolved with `git rev-parse <commit>:prompts`.

**Note total = 1,991 for turn 7474.** Results 104 §5 and the 109 brief both say
1,463 chars for 7474; 1,463 is its *first-tag offset*, and 1,991 is the reply.
Same for 7574: 1,399 total, 1,014 offset. The brief's "7474 ran 1,463 chars"
mislabels an offset as a length.

`aborted:first_clause` is **not** discriminating: it is `tool_loop`'s modal
`request1_finish_reason` on `reachy` since 09-24 (53 of 75; 93 all time).

## 4. The generator: marker counts, with base rates

Markers matched on TAG-STRIPPED text (so a tag cannot fire its own marker),
on the **preamble only** (`text[:offset]`) for the 23. Two controls: the whole
of every other tagged reply, and — the honest one — a **length-matched prefix**
control (for each preamble of length L, the first L chars of every ordinary
reply at least L long; 6,817 pooled draws; preamble heads median 400 chars,
ordinary replies median 166).

| marker | preamble (n=23) | whole ordinary reply (n=2,131) | **length-matched prefix** | enrichment vs matched |
|---|---|---|---|---|
| **I_SHOULD** ("I should / I need to / I must / I have to") | **15 (65 %)** | 56 (2.6 %) | 5.90 % | **11×** |
| **RESPONSE_WORD** ("my reply/response/answer", "I'll respond") | 3 (13 %) | 17 (0.8 %) | 0.32 % | **40×** |
| **THE_USER** ("the user", "the human") | 2 (9 %) | 2 (0.1 %) | 0.32 % | **28×** |
| USERNAME ("Ryan") | 14 (61 %) | 484 (22.7 %) | 26.70 % | 2.3× |
| TOOLNAME (the 8 registered tool names) | 6 (26 %) | 222 (10.4 %) | **22.22 %** | **1.2× — not discriminating** |
| LETME_THINK | 1 (4 %) | 22 (1.0 %) | 1.51 % | 2.7× |
| **PROMPTFILE** (`*.md`, "the system prompt", "my instructions") | **0 (0 %)** | 1 | — | — |
| **MYTOOLS** ("my tools", "the tools I", "a tool call") | **0 (0 %)** | 4 | — | — |
| SELFREF_ROBOT ("as the robot", "my character", "persona") | 0 | 0 | — | — |

**The 23 share one generator, and it is not the one the brief names.** The
signature is first-person deontic self-address about what to do next
(`I_SHOULD`, 15/23) together with third-person reference to the user
(`THE_USER`) and to the reply as an object (`RESPONSE_WORD`) — assistant-style
chain-of-thought emitted as ordinary prose. **Naming a tool does not
discriminate at matched length (26 % vs 22 %), and naming a prompt file or "my
tools" fires on ZERO of the 23.** Turn 7544 — the tagless one — is the only turn
in the whole set that carries `PROMPTFILE` and `MYTOOLS`, which is why task
104's M21 markers found it and the offset instrument did not: **7544 is a
different sub-shape from the 23, and the brief treats them as one.**

Split, with counts: 15/23 `I_SHOULD`; 5/23 carry `I_SHOULD` + `THE_USER` or
`RESPONSE_WORD`; 8/23 carry none of the three deliberation markers and are
distinguished only by the offset (a long opening before the first tag).

## 5. Tool calls: the preamble is not tool narration

- **14 of the 23 made no tool call at all** (`tool_loop.calls = 0`, or no row
  for the two 09-06 turns that predate `tool_loop`), including **all four
  recent ones (7425, 7448, 7474, 7574) and 7544**.
- 9 made 1–3 calls. For all 8 of those with a `tts_trace`, clause 0 was handed
  to TTS **3.93 to 23.65 s BEFORE the `tool_calls` row's timestamp** — the
  preamble was spoken first, the call followed. (5662 has no `tts_trace`;
  outcome `silent`.)
- `tool_loop.final_no_tools = False` on every one of the 23.

## 6. THINKING AND THE ENGINE'S REASONING FIELD — the verdict

**The deliberation is the model writing prose as ordinary `content`. It is not
a reasoning field leaking through. Lever (c) is refuted, three ways:**

1. **The request.** `turn_request` rows on `session_id='reachy'` (n = 257,
   2026-09-23T11:17:22.555Z .. 2026-09-25T05:48:33.771Z) read `thinking = False`
   and `thinking_budget = 21` on **every single row**, tier `a`. Written at
   `brain/src/brain/turn/rows.py:631-633`; the value comes from
   `BRAIN_THINKING` at `brain/src/brain/app.py:1019`. This is the ledger's
   own record of what was sent, not the knob.
2. **The engine's own field.** `model_gateway.reasoning_tokens`, taken from
   `usage.completion_tokens_details.reasoning_tokens`
   (`brain/src/brain/gateway/gateway.py:189-191`), on every
   `tags.consumer='turn'` call: **NULL on 5,320 (all calls before 2026-09-18),
   `0` on 1,010 (every call 09-18 onward), and never once above zero.**
   Per-day: 09-18 {0:91, NULL:45}, 09-19 {0:295}, … 09-25 {0:53}.
   **Positive control, same box, same engine, two days ago:** one row at
   2026-09-23T18:12:22.863Z, `method=stream_turn`, `tier=a`,
   `tags={'tool':'deep_think'}`, **`reasoning_tokens = 736`** of 888 completion
   tokens. The field moves when reasoning happens; it reads 0 on every one of
   Ryan's turns.
3. **The path.** Even a non-zero reasoning stream cannot be spoken. A
   `reasoning`/`reasoning_content` delta becomes a `ReasoningDelta`
   (`brain/src/brain/gateway/gateway.py:1201-1204`) and the turn engine
   discards it: `brain/src/brain/turn/engine.py:3268-3271`,
   `elif isinstance(delta, ReasoningDelta): … pass` with the comment
   "Reasoning never reaches the robot socket or TTS".

One inconsistency to record: `gateway/ledger.py:47-53` says `0` means "asked to
think and thought nothing" and `None` "the engine never said";
`gateway/gateway.py:186-188` says `None` is "not asked to think" and `0` is
"what a thinking-off call reports". They disagree about which value means
thinking-off. The measurement is unaffected — `0` on 1,010 turn calls means the
engine returned a reasoning count of zero either way — but the two docstrings
should be reconciled.

## 7. Sampling

`turn_request.sampling` is **`null` on 186 rows and `{}` on 54** — no sampler
field is set on any voice turn. `temperature` is **`None` on all 257**.
`max_tokens` 450–512 (512 modal, n=148; the rest are the budget-trimmed
continuations). Confirmed by source: `brain/src/brain/turn/sampling.py:3-33` —
"**Today the voice turn sends none of them**"; every field defaults to `None`
and `None` sends nothing, so decoding runs at the served checkpoint's
`generation_config.json` under vLLM's `--generation-config auto`
(`do_sample true, temperature 1.0, top_k 20, top_p 0.95`) — **the model card's
thinking-mode values, on a brain running with thinking off.** The card's
non-thinking recommendation is `temperature 0.7, top_p 0.80, top_k 20,
presence_penalty 1.5`.

**This is a fourth candidate lever the brief does not list**: the 23 are decoded
at `temperature 1.0 / top_p 0.95` because no sampler is sent, and task 94 Part A
already built the module that would send one. It is not a prompt change and not
a speech change. Part A cannot show it is causal — nothing in the store varies
sampling — but it is the one setting that is demonstrably mismatched to the
mode the brain runs in.

## 8. A.2 — CLAUSE GRANULARITY: **a per-clause bound could NOT have caught it**

From `decode_pacing` and `tts_trace` (both `source='gateway'`, not
double-encoded), chars only, no clause text read.

| | 7574 | 7544 | 7474 |
|---|---|---|---|
| `mode` | first_clause_hold | first_clause_hold | first_clause_hold |
| `first_clause_chars` / `first_clause_spoken_chars` | 66 / **65** | 58 / **57** | 120 / **119** |
| `hold_s` / `hold_release` / `hold_release_mode` | 0.611 / audio_sent / event | 0.545 / audio_sent / event | 0.552 / audio_sent / event |
| clause 0 released at | **656 ms** | **592 ms** | **608 ms** |
| clauses | 25 | 13 | 26 |
| audio | 102.96 s | 61.20 s | 146.40 s |
| first labelled tag at stored char | 1,014 | **never** | 1,463 |
| largest single clause before the tag | 170 | 114 | 189 |

**What the speech path could have known at the first clause of 7574: 65 spoken
characters and no cue tag. At the first clause of 7544: 57 spoken characters and
no cue tag — and there would never be one.** Nothing else. The preamble did not
arrive as one 1,014-character clause; it arrived as **17 clauses** (cumulative
chars crossing 1,014 at clause index 17), the first of which was 65 chars and
the largest 170.

And the first clause is not distinguishable by size: `first_clause_spoken_chars`
over the confirmed preamble turns is median **71** (min 36, max 119) against
median **50** (p10 19, **p90 85**, max 163) over 910 other spoken replies. The
preamble's opening clause sits inside the ordinary distribution.

> **A per-clause bound could not have caught 7574 or 7544. Only a cumulative
> bound can.** A per-clause rule would have to fire below 65 chars to catch
> 7574's first clause, which is under the median ordinary first clause.

Where a **cumulative** bound of N spoken chars with no cue tag yet would have
fired, and how much of the reply it would have stopped:

| N | 7574 (103.0 s) | 7544 (61.2 s) | 7474 (146.4 s) |
|---|---|---|---|
| 100 | 7.7 s → 95.2 s saved | 3.7 s → 57.5 s | 0.6 s → 145.8 s |
| 150 | 9.3 s → 93.6 s | 8.7 s → 52.5 s | 7.3 s → 139.1 s |
| 200 | 9.3 s → 93.6 s | 11.3 s → 49.9 s | 10.8 s → 135.6 s |
| **300** | **21.1 s → 81.9 s** | **20.9 s → 40.3 s** | **10.8 s → 135.6 s** |
| 400 | 21.1 s → 81.9 s | 25.2 s → 36.0 s | 22.7 s → 123.7 s |
| 500 | 35.9 s → 67.1 s | 34.6 s → 26.6 s | 32.1 s → 114.3 s |

A bound at 300 would have stopped **258 s of the 311 s** these three turns spoke.

Cost of a cumulative "no cue tag yet by N chars" rule over the whole store:

| N | tagged replies tripped | % of tagged | untagged non-empty replies reaching N |
|---|---|---|---|
| 100 | 105 | 4.87 % | 205 |
| 150 | 56 | 2.60 % | 157 |
| 200 | 39 | 1.81 % | 120 |
| **300** | **23** | **1.07 %** | **76** |
| 400 | 12 | 0.56 % | 57 |
| 600 | 5 | 0.23 % | 25 |

**The second column is the brief's calculation; the third is the one that
decides it.** 653 non-empty replies (23.3 % all time, 7.8 % since 09-23,
18.5 % since the block) carry no labelled tag at all, so a tag-presence
predicate fires on every one of them that reaches N chars — good replies
included. **Lever (b) is not implementable on today's cue protocol; it needs
lever (a) first**, so that a tag is guaranteed and its absence means something.

## 9. The power line — the brief's numbers do not hold

Denominator `session_id='reachy' AND role='assistant' AND speech_outcome='spoken'`
(bench sessions excluded by the session id; `speech_outcome` first non-null
2026-09-07T14:48:04.603Z). Outcomes all time: spoken 1,157, cancelled 435,
cut 177, silent 33, NULL 1,128.

- **Only 11 of the 23 were ever spoken** (3622, 4148, 4710, 5643, 6977, 6979,
  7161, 7425, 7448, 7474, 7574). The rest are `cut` (4), `cancelled` (1),
  `silent` (1), or predate the field (5).
- **There are 1,157 spoken replies in the store, not ~460.** ~460 is roughly
  the count since 09-18 (400).

| numerator | denominator | rate | n for a clean zero, one-sided p<0.05 (rule of three) |
|---|---|---|---|
| offset>=300 & spoken: **11** | 1,157 all time | **0.95 %** | **314** |
| + tagless>=300 with the §4 signature: **17** | 1,157 all time | **1.47 %** | **202** |
| + all tagless>=300: 27 | 1,157 all time | 2.33 % | 127 |
| signature union: 5 | 69 since 09-23T21:21 | 7.25 % | 39 |

> **"23 such turns in ~460 spoken replies, a true zero clears at ~60" is wrong
> as written.** It counts 23 turns of which 12 were never spoken, against a
> denominator that is either 400 (one window) or 1,157 (the store). On the
> defensible all-time reading the rate is **1.5 %** and a clean zero needs
> **~200 spoken replies**, not 60. The ~60 figure is only reachable by pairing
> the recent-window rate with the recent-window denominator, and that window
> holds 69 spoken replies — it can support the arm, but it must be
> pre-registered as the window, not borrowed as a rate for the whole store.

**His observed rate**, from the store, ending 2026-09-25T05:48:35.504Z:
last 2 h → 10 spoken (5.0/h); 6 h → 23 (3.8/h); 12 h → 25 (2.1/h); 24 h → 46
(1.9/h); 48 h → 113 (2.4/h); 72 h → 140 (1.9/h). Spoken replies per day:
09-19 105, 09-20 29, 09-21 61, 09-22 32, 09-23 62, 09-24 40, 09-25 23 (partial).

**So: 200 spoken replies is 3 to 7 days of his traffic at the last week's rate
(29–105/day); 60 is 1 to 2 days.** A landed fix demonstrated on the all-time
reading is a multi-day claim, and on the recent-window reading a one-to-two-day
claim with a 7 % base rate that the next section says may itself be unstable.

## 10. THE RATE IS NOT UNCHANGED — the brief's central claim, contradicted

The brief and results 104 §5 say the rate is "unchanged across every prompt
configuration (4/340 baseline, 0/11, 1/11)". On the spoken denominator with the
§4 signature union it is not.

| prompt tree window | spoken | hits | rate | ids |
|---|---|---|---|---|
| f22d345/3c0cb9b/b587fb2 (09-07 → 09-12) | 352 | 2 | 0.57 % | 3622, 4148 |
| a77975b/ef00235 (09-12) | 52 | 1 | 1.92 % | 4710 |
| e4f3d80 (09-13 → 09-18) | 353 | 5 | 1.42 % | 4914, 5009, 5274, 5643, 6340 |
| e9ce72c (09-18 → 09-23T21:21) | 331 | 4 | 1.21 % | 6949, 6977, 6979, 7161 |
| **3bf62d8 (09-23 → 09-24)** | 25 | 2 | **8.00 %** | 7425, 7448 |
| **626bfbd (09-24 → 09-25T01:54)** | 23 | 1 | **4.35 %** | 7474 |
| **0a09eb6 THE BLOCK (01:54 → 04:04)** | 11 | 1 | **9.09 %** | 7544 |
| **076ce2c block + 104 fix (04:04 → now)** | 10 | 1 | **10.00 %** | 7574 |

Pooled at 2026-09-23T21:21: **5/69 = 7.25 % after, 12/1,088 = 1.10 % before,
a 6.6× rise, Fisher exact two-sided p = 0.0023.**

Robustness to the cut point (the cut was chosen **after** seeing the table —
this is exploratory, not pre-registered): 09-21 p=0.0015, 09-22 p=0.0683,
09-23 p=0.0289, 09-23T21:21 p=0.0023, 09-24 p=0.0015, 09-24T06:18 p=0.0240,
09-25 p=0.0429. Significant at every cut but one.

Not a length artefact: conditional on spoken replies of >= 300 chars, the rate
goes 2/237 (0.8 %) → 6/67 (9.0 %) → 4/98 (4.1 %) → **5/27 (18.5 %)** across the
same four eras, while the share of spoken replies at >= 300 chars went
60 % → 18.5 % → 29.6 % → 39.1 %.

**Ryan is right and the inference drawn from him is wrong.** The shape does
predate the style changes — the earliest instance in the store is 2026-09-06
(turn 116) and the earliest *spoken* one 2026-09-07 (turn 2972). But "it
predates the changes" does not license "the rate is unchanged": on this
instrument the recent configurations carry it 6.6× more often, at n = 69.
Both statements can be true at once, and only the first is his.

## 11. Which lever Part A's evidence supports

- **(c) request-side, i.e. the engine returning reasoning as content — REFUTED.**
  §6: thinking `False` on every request, `reasoning_tokens` `0` on every turn
  call since 09-18 with a live positive control at 736, and `ReasoningDelta`
  discarded at `turn/engine.py:3268-3271` before TTS. Do not spend Part B on it.
- **(b) speech-side hold, alone — NOT IMPLEMENTABLE TODAY.** §8: it must be
  cumulative, not per-clause (that part is sound and the saving is large: 258 s
  of 311 s at N=300, touching 1.07 % of tagged replies). But 7.8–23 % of replies
  carry no labelled tag at all, so "no tag yet" is not a usable predicate until
  a tag is guaranteed.
- **(a) tag-first cue protocol — the lever the evidence supports, and it is the
  prerequisite for (b), not an alternative to it.** It is also the only lever
  that addresses the generator §4 actually identifies: the model writing
  first-person deliberation as content, with no tool, no prompt-file reference
  and no reasoning field involved.
- **A fourth, unlisted: send the sampler.** §7 — the voice turn sends no
  sampling at all and decodes at the checkpoint's thinking-mode defaults
  (temperature 1.0, top_p 0.95) while the brain runs thinking off; task 94 Part A
  built the module for it. Untestable from the store (nothing varies), cheap to
  bench, and neither a prompt change nor a speech change.

**Recommended order: (a) with (b) built on it; (c) struck; the sampler benched
beside (a) on the same harness since both are request-or-prompt-side and the
style harness can interleave them.**

## 12. Corrections to the brief, collected

1. **7544 is not in the 23 and the instrument cannot see it** — 0 labelled tags,
   no offset. The brief presents 7544 and 7574 as one shape measured by one
   instrument; they are two sub-shapes and the instrument sees one (§2, §4).
2. **"7474 ran 1,463 chars"** — 1,463 is its first-tag offset; the reply is
   **1,991** chars (§3). Same conflation for 7574 (1,014 vs 1,399).
3. **"23 such turns in ~460 spoken replies"** — 12 of the 23 were never spoken;
   the store holds 1,157 spoken replies. The spoken rate is 11/1,157 = 0.95 %
   on the offset instrument, 17/1,157 = 1.47 % with the tagless signature set (§9).
4. **"A true zero clears at ~60 of his spoken replies"** — ~200 on the all-time
   rate, ~314 on the offset instrument alone. ~60 holds only inside the 69-reply
   window since 09-23T21:21, which must be pre-registered as the window (§9).
5. **"at an unchanged rate across every prompt configuration"** — 6.6× higher
   since 09-23T21:21, p = 0.0023, not explained by reply length (§10).
6. **"whether the preamble names a tool, a prompt file, 'my tools'"** — a tool
   name does not discriminate at matched length (26 % vs 22 %); prompt file and
   "my tools" fire on **zero** of the 23. The discriminating markers are
   `I_SHOULD` (65 % vs 5.9 %), `RESPONSE_WORD` (40×) and `THE_USER` (28×) (§4).
7. **"is the model's reasoning being returned as content"** — no, on all three
   available tests (§6).
8. **`aborted:first_clause`** looks specific to these turns and is not: it is
   the modal `request1_finish_reason` on `reachy` since 09-24 (§3).
9. `gateway/ledger.py:47-53` and `gateway/gateway.py:186-188` give opposite
   meanings for `reasoning_tokens = 0` vs `None` (§6).

## 13. What this read did not do

No source file changed, nothing staged or committed, nothing restarted, no
model request, no bench, no `docker`, no `gx10-2`, no `sudo`, no pattern-based
process lookup. The brain log was not read at all. Scratchpad files are text
only, under 300 KB total.

---

## Orchestrator's note on the rate claim (2026-09-25, before this was quoted onward)

**The 6.6x rate difference is recorded as EXPLORATORY and is NOT
established.** Part A flags it as post-hoc at n = 69 and that flag is
kept.

**I tried to reconcile the denominators and could not from outside.**
Using one instrument across the whole span -- `turn_marks` rows carrying
`first_audio`, which exists from 2026-09-06 -- the split at 09-23T21:21 is
**2,342 before / 79 after**, against Part A's **1,088 / 69**. The recent
window agrees closely; **the older one does not**, and the likeliest
reason is a `session_id='reachy'` filter I did not apply (bench sessions
such as `bench19-speak` carry spoken rows and would inflate my older
count). **That is a plausible explanation, not a verified one.**

Two things follow:

1. **Before the 6.6x is quoted anywhere, the denominator needs ONE stated
   definition** applied identically to both windows, with the session
   filter named -- the same reconciliation A.2 and E owe each other in
   results 106.
2. **`speech_outcome` begins only at 2026-09-23T22:52:41Z** (78 rows).
   Any "spoken" count that uses it for the recent window and something
   older for the earlier one **compares two instruments across the exact
   boundary the claim is about.** Part A appears to have used
   `first_audio` throughout, which would be sound -- **but it must say so
   explicitly**, because this is the third time tonight an instrument
   younger than its baseline has changed a conclusion
   (`underruns_speech`, `intent_call`, `resolved_check`).

**What is NOT in doubt:** the shape predates every change (earliest
2026-09-06), 7574 was spoken for 1 min 45 s **after** the 104 fix, and
Ryan's own account is corroborated. **What is in doubt is only my own
earlier phrase "at an unchanged rate"** -- which Part A's evidence points
against, and which I should not have written as settled from 4/340 vs
1/11 counts that small.

### [2026-09-25 16:5xZ] A reply that ignores its own last line — the structural read

gx10-1, read-only, while the robot was live. Brain child pid **3568858**, unit
active since 2026-09-25 11:11:45 UTC. **Nothing restarted, nothing sent to
`reachy`, no commit.** No text of his or the robot's is in this section:
positions, token counts, char-lengths, shas and file:line only.

**The report.** At ~16:45Z Ryan said the robot did not have its own previous
line in context: it spoke a line at 16:40:17Z (turn 7582, spoken, 4,930 ms, 2
clauses), he asked about it at 16:40:24Z (turn 7583), and the 16:40:27Z reply
(turn 7584) answered as though it had not said it.

#### 1. The plumbing was exonerated FIRST, so nobody re-litigates the store

* `turn_request` ledger id 644660 (16:40:24.532Z, run `r95499549c494`) carries
  `history_row_ids = [7579, 7580, 7581, 7582]` — **the 16:40:17Z assistant turn
  is in the prefix.**
* **36 of 36 `reachy` exchanges today carry the previous same-session assistant
  turn, 29 of them before the `BRAIN_HISTORY_DEFER_RESEAL` landing at
  11:11:45Z.** Full query and the boundary-row exception in results 96, this
  date, §4.
* The deferred re-seal cannot remove content: `assembly.py:1069` refreshes the
  region on every build and `history.py:1466-1476` renders sealed + unsealed.
  Source argument in results 96 §4.

**The turn was there. The question is where it was.**

#### 2. Message shape: there is no assistant-role turn in the request at all

`turn_request` 644660, `messages` (role + chars + sha per message; never the
text, `turn/rows.py:645`):

| # | role | chars |
|---|---|---|
| 0 | system | **69,222** |
| 1 | user | 820 |

`request_index` 2 of the same run adds one 77-char `assistant` message — that
is the in-flight tool iteration, not history.

**The robot's own prior replies are never `assistant`-role messages.** They are
prose lines concatenated into the system string at `assembly.py:1069-1076`:
`prefix += history_text` where `history_text = region.region_text()`.

#### 3. Token layout of the 19,200-token system prefix

From the three `history_reseed` rows and the three aligner lines (results 96,
this date, §2); corroborated by `runs`: `prompt_tokens 19489 /
cached_tokens 19200`, so system = 19,200 and the tail = 289 tokens.

| segment | tokens | contents |
|---|---|---|
| aligned base (bootstrap files + prelude + its own filler) | 16,000 | — |
| history header + intro + lines for turns **7579, 7580** | ~75 | `label: text` lines |
| **filler run 1** (`ALIGN_HEAD` + 1,491 `ALIGN_WORDS`) | 1,525 | padding |
| lines for turns **7581, 7582** | ~45 | `label: text` lines |
| **filler run 2** (`ALIGN_HEAD` + 1,521 `ALIGN_WORDS`) | 1,555 | padding |
| *(then the user message)* | 289 | now / room / self / recall / **his new line** / directive |

Derivation: seal 1 aligned 16,075 → 17,600, so base = 16,000 and the first two
history lines are ~75 tokens; seal 2 aligned 17,645 → 19,200, and 17,645 −
17,600 = ~45 tokens for the next two lines — **the filler accumulates inside
the sealed region** because `seal()` sets `_sealed_text =
aligned.text[len(base_text)+2:]` (`history.py:1849`), i.e. lines **plus** the
filler the aligner appended.

The numbers that follow from it:

* **The robot's own last line (turn 7582, 101 chars) ends ~1,555 tokens before
  the end of the system message and ~1,844 tokens before the generation
  point.** His new line sits in the last ~289 tokens.
* **A seal boundary falls between the two exchanges** (block 1 closes after
  filler run 1), and **a padding run falls between the last history line and
  the user message**.
* Conversation content in the whole region: **~120 tokens against 3,080 tokens
  of filler — 96.1 % of the history region is padding.**

#### 4. The filler tells the model to ignore everything after it

`ALIGN_HEAD` (`context/align.py:118-119`), ours, so quoted in full:

    "\n\n## Block alignment filler\n\n(Padding only, so the stable prefix above ends
     on a whole attention block. It carries no instruction and no content; ignore it.)\n"

followed by `align_filler(words)` (`align.py:132-138`), a deterministic cycle
of `ALIGN_WORDS` (`align.py:125-129`) — short one-BPE-token function words.

**Nothing re-establishes the transcript after it.** Read top-down, the model
sees two conversation lines, then an explicit *ignore everything from here*
header, then 1,521 filler words, then the tail with his new question.

#### 5. Roles are distinguishable, but only by a text label

`history.py:1201`:

    line = f"{label}: {_clip(body, self.turn_chars)}"

* assistant rows take `self.robot_label` — `BRAIN_HISTORY_ROBOT_LABEL`, default
  `"reachy"` (`history.py:212`), and the knob IS set in `brain.env` (name read,
  value not);
* user rows take the collapsed bound speaker name, or `USER_LABEL = "user"`
  when the row names no speaker (`history.py:207`, `:1200`).

`HISTORY_TURN_CHARS = 1200` (`history.py:200`), so the 101-char reply was
**not** clipped. `_clip` (`history.py:553`) only bites past 1,200 chars.

So the distinction is present but it is one word of prose, inside a system
message, at ~1,844 tokens of distance — not a role boundary the chat template
marks.

#### 6. What this is, stated so a brief can be built without re-measuring

**A reply that ignores its own last line.** The mechanism is not a missing
turn: it is that the robot's own last line is **low-salience prose, buried
behind an "ignore it" header and 1,555 filler tokens, in a region that is
96.1 % padding, with no `assistant`-role message anywhere in the request** —
while the new user line is adjacent to the generation point.

Ryan reports having seen it "a number of times", which the 29 pre-lever
exchanges are consistent with: the shape predates 2026-09-25 entirely, because
the `per_turn` layout, the block filler and the two-message shape all do.

**Not measured, and named as the open questions:**

* whether an `assistant`-role rendering of the last exchange (or a short
  unpadded recap after the filler) changes the behaviour — that is an
  experiment, not a reading, and it costs prefix cache;
* the base rate. This section is **n = 1 exchange**. A rate needs a predicate
  over `turns` that does not read his text, which is not obviously available,
  and CLAUDE.md's rule applies: a population that cannot be rebuilt is not a
  base rate.
* whether the filler's own "ignore it" sentence is load-bearing, or whether
  distance alone accounts for it. The two are confounded today because the
  filler is always both.
