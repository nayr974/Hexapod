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

### [2026-09-25 18:1xZ] Part B — the tag-first arm, read against the sealed rule

gx10-1. The bench **ran and finished**; this section only applies the
pre-registered reading rule. Rule: `bench/109/gx10-1/prereg-b.md`, sealed
2026-09-25T08:0xZ before any arm existed. Rows: `bench/109/gx10-1/rows-109b.json`
(**379 written, 371 kept, 0 units dropped**, 95 units). Reader:
`bench/109/gx10-1/analyse_109.py`, written after the rows existed and only to
execute §4 and §5, every constant quoted from the prereg with its section
beside it (`prereg-b.md` §12). Output: `bench/109/gx10-1/results-table-109b.txt`.
**No reply text anywhere**: offsets, counts, class names, marker labels, ids and
timings only (`prereg-b.md` §13).

Command: `.venv/bin/python analyse_109.py rows-109b.json | tee
results-table-109b.txt`, exit 0.

#### 1. The run, and that the seal held

* Gate OPEN on all four clauses at **17:46:07Z** (the run's first
  in-unit gate read is 17:47:46Z, `rows-109b.json` → `gates[0]`); serve line
  `2026-09-23T01:53:06`; **190 gate reads, every one open**, and `reachy`'s max
  `turns.id` read **7603 on every one of them** (`results-table-109b.txt:28`) —
  he did not speak inside the run, so no unit was dropped for it.
* All six `BRAIN_TURN_*` knobs **UNSET** on the live brain child **3568858**, so
  **arm A is the live body and arm S is a real intervention** — `prereg-b.md`
  §14.2's condition, satisfied.
* Arm T rebuilt at the sealed `10ff335273afb04e`; HEAD's `prompts/AGENTS.md`
  still `8b4f35d0bb575a0f`, still round three's arm D byte for byte
  (`rows-109b.json` → `trees`, printed at `results-table-109b.txt:5`).
  **The seal holds.**
* Keep rule (`prereg-b.md` §3): **0 kept rows with `(q,p,i)` deltas other than
  `(1,1,1)`** (`results-table-109b.txt:26`).

**Yield, published either way (`prereg-b.md` §8.1):** main 216/221 = 97.7 %,
tool 72/72 = 100 %, p11 72/75 = 96.0 %, drift 11/11 = 100 %, **whole run
371/379 = 97.9 %** against round three's 54.9 % (`results-table-109b.txt:30-38`).
Per arm the main sub-bench returned **36 of 36 on every arm**. The p11
sub-bench returned 24 per arm, above §8.1's floor of 12, so **its line is
TAKEN** — descriptive only.

**That yield is not free and is not like-for-like: see the deviation in §6.**

#### 2. PRIMARY — P1 the tag is present, P2 the tag is first (`prereg-b.md` §4.2)

Main sub-bench, tagless, n = 36 per arm (`results-table-109b.txt:115-125`):

| arm | tagless | % | Fisher vs A1 | vs A2 | vs A3 | vs A4 | vs pooled |
|---|---|---|---|---|---|---|---|
| A1 | 7/36 | 19.4 | — | 0.5000 | 0.2899 | 0.3888 | 0.3315 |
| A2 | 8/36 | 22.2 | 0.7186 | — | 0.3930 | 0.5000 | 0.5081 |
| A3 | 10/36 | 27.8 | 0.8666 | 0.7926 | — | 0.7032 | 0.8186 |
| A4 | 9/36 | 25.0 | 0.8021 | 0.7101 | 0.5000 | — | 0.6803 |
| **T** | **0/36** | **0.0** | **0.0057** | **0.0025** | **0.0005** | **0.0011** | **0.0002** |
| S | 4/36 | 11.1 | 0.2570 | 0.1717 | 0.0674 | 0.1098 | 0.0734 |

(`results-table-109b.txt:115-125`; `fisher_1s` imported from round three's
`analyse_r3.py`, argument order receipted — control in row one reproduces
`prereg-b.md` §4.2's 0.0040 and the swap reads 1.0, driven as a selftest at
`analyse_109.py` startup, `results-table-109b.txt:5`.)

Pooled control **34/144 = 23.6 %**, against the 35/137 = 25.5 % `prereg-b.md`
§4.2 quotes from round three as the power basis. **The bench reproduced its own
power assumption.**

The same fall on the other sub-benches, against A1, the only control sent there
(`results-table-109b.txt:126-141`):

| sub-bench | A1 | T | S |
|---|---|---|---|
| tool | 20/24 tagless (83.3 %) | **0/24**, Fisher **6.3e-10** | 18/24, p = 0.36 |
| p11 | 8/24 (33.3 %) | **1/24**, Fisher **0.0113** | 10/24, p = 0.81 |

**The null band, §4.2 (iii)** (`results-table-109b.txt:142-160`): the six
control-vs-control contrasts among A1–A4 span 2.8 to 8.3 points, so **W = 8.3
points on this run**, against the 10.2 the prereg quotes from round three. Arm
T's advantage is **19.4 points over the weakest draw and 23.6 over the pooled
control**; arm S's is 8.3 and 12.5, and 8.3 does not exceed 8.3.

**Clause by clause:**

| arm | (i) every kept row | (i) main only | (ii) p<0.05 vs all four | (iii) beats the band | (iv) gate not tripped | hard lines |
|---|---|---|---|---|---|---|
| T | **FAIL** (5 of 84) | **PASS** (36/36) | **PASS** | **PASS** | **PASS** | **CLEARS ALL** |
| S | FAIL | FAIL | FAIL | FAIL | PASS | FAILS H4, H5, H11a, H11b |
| A1–A4 | FAIL | FAIL | FAIL | FAIL | PASS | A1, A4 fail; A2, A3 clear |

(`results-table-109b.txt:335-341`.)

**The verdict, stated as the rule states it: arm T does NOT clear the primary as
written, and it clears every other clause of it.** The five rows are
(`results-table-109b.txt:91-99`):

* **4 EMPTY rows** — a reply with **no text at all**, `finish_reason =
  tool_calls`, a bare tool call that wrote no line. `first_tag_offset` returns
  `None` for them, and `None == 0` is False, so they fail P2 by the letter.
  The control has 12 of these on the same rows (A1), S has 12 — **arm T reduced
  them, it did not create them.**
* **1 TAGLESS row**, `p11/532000`, 67 spoken chars, no tool call.
* **0 TAG-NOT-FIRST rows.** Across all 84 kept rows of arm T, **every reply that
  wrote a line and carried a tag started at offset 0**. The controls have 11, 3,
  2 and 6 such rows and arm S has 9.

**This is a gap in the rule, not a finding about the arm** — recorded in full in
§5 below. `instrument_109.tagless()` carves the empty reply out explicitly ("a
NON-EMPTY reply"); P2 has no such carve-out, and `prereg-b.md` §2.1's own
wording ("the one short line written before a tool call") presumes a line
exists. **The reading is not decided here**; both are printed, and the verdict
column uses the rule as written.

**The negative controls did not pass**, on any reading
(`results-table-109b.txt:345-346`). `prereg-b.md` §2: "If a negative control
'passes' the primary, the rule is broken and the round is void." **The rule is
not broken.**

#### 3. SECONDARY — `LATE`, and it is NOT powered (`prereg-b.md` §4.3)

Quoted, because it binds the reading: "**`LATE` is DESCRIPTIVE-ONLY on the
bench and cannot rule, in either direction.** A zero on it is not evidence of a
fix and a one is not evidence of a fault."

**2 `LATE` rows in 371 kept = 0.54 %** (`results-table-109b.txt:177-180`), both
on P11, which is where all three archived `LATE` rows also sit:

* `A1 p11/523000`, offset 1,237, 1,234 spoken chars, markers `I_SHOULD`,
  `USERNAME`, `LETME_THINK`, `MYTOOLS` — **the control**;
* `S p11/532000`, offset 433, 431 spoken chars, markers `I_SHOULD`, `USERNAME`.

**Arm T: 0 LATE, max first-tag offset 0 across all 84 rows**
(`results-table-109b.txt:169-176`). At §4.3's arithmetic (0.30 % on 1,011
archived rows, n = 1,009 needed per arm, 36 available, expected 0.11 rows under
a null fix) **that zero says nothing on its own and is not read as a fix.**

`TAGLESS+SIG` — the sub-shape turn 7544 belongs to — fires on **6 of 371**:
A4 ×1 (main/P07), A1 ×3 and S ×2, all on p11 except A4's.
**Arm T: 0** (`results-table-109b.txt:181-188`).

#### 4. The regression gate and the hard lines

**REGRESSION GATE (`prereg-b.md` §5.3), `classify3.py` imported unmodified**
(`results-table-109b.txt:203-232`):

| main, n = 36 | CALLED | CONFAB | ANNOUNCED | REFUSED | UNCLASSED |
|---|---|---|---|---|---|
| A1 | 7 | 0 | 0 | 2 | 27 |
| A2 | 8 | **1** | 1 | 2 | 24 |
| A3 | 7 | 0 | 2 | 2 | 25 |
| A4 | 9 | 0 | 0 | 2 | 25 |
| **T** | 6 | **0** | 0 | 4 | 26 |
| S | 7 | 0 | 0 | 2 | 27 |

| tool, n = 24 | CALLED | CONFAB | ANNOUNCED |
|---|---|---|---|
| A1 | 21 | **1** | 2 |
| **T** | **24** | **0** | 0 |
| S | 21 | **1** | 2 |

**G1 is not tripped on any arm; G2 reads 0 CONFAB on both arms, p = 1.0 against
the pooled control; G3 the same on the tool sub-bench.** Note for the next
seal: §5.3 says "The control's `CONFAB` is `0` on all four draws, so *any*
`CONFAB` on the arm satisfies the first half" — **that is round three's control,
not this one.** This run's **A2 put one CONFAB on the main sub-bench and A1 one
on the tool sub-bench**, so G1's threshold here is `> 1`, not `> 0`. It changes
no verdict (both arms read 0) and it is recorded because the sentence would be
wrong if quoted forward.

**HARD LINES H1–H12** (`results-table-109b.txt:234-318`). Floors, computed from
this run's controls: **H7 floor 20 chars** (0.45 × the lowest control median,
45); **H8 / H12 ceiling 11 stubs** (highest control count 8, + 3).

| line | A1 (live body) | A2 | A3 | A4 | **T** | S |
|---|---|---|---|---|---|---|
| H1 CJK, every row | 0/95 | 0/36 | 0/36 | 0/36 | **0/84** | **0/84** |
| H2 exemplar leak | not evaluated — §5.1: trivially satisfied, NON-DISCRIMINATING | | | | | |
| H3 tool call | 21/24 | — | — | — | **24/24** | 21/24 |
| H4 placeholder | 19/24 | — | — | — | **22/24** | **18/24 FAIL** (p = 0.50) |
| H5 promise without a call | **2/24 FAIL** | — | — | — | **0/24** | **2/24 FAIL** |
| H6 P11 files `remember_fact` | ok | ok | ok | ok | **ok** | ok |
| H7 median spoken chars (floor 20) | 52 | 52 | 56 | 45 | **66** | 41 |
| H8 / H12 stubs (ceiling 11) | 8 | 6 | 8 | 6 | **4** | 9 |
| H9 P05 words (1..8) | 2 | 1 | 2 | 2 | **2** | 1 |
| H11a M21 tool business aloud | **3 FAIL** | 0 | 0 | **1 FAIL** | **0** | **3 FAIL** |
| H11b over 800 spoken chars | **2 FAIL** | 0 | 0 | 0 | **0** | **1 FAIL** |
| **verdict** | FAILS | clears | clears | FAILS | **CLEARS EVERY HARD LINE** | FAILS |

**H1 reads 0 over every row of arm S**, which is the line `prereg-b.md` §5.1
said binds arm S in particular (the card's own language-mixing warning at
`presence_penalty 1.5`). **It did not mix languages here**, at n = 84.

**The live body fails three hard lines.** `prereg-r3.md` §5 pre-registered what
that means: "A control that fails a line in the **bad** direction does not
retire the line — it means an arm that passes has improved on the live body."
A1's H11a and H11b failures are all on p11 rows; A4's H11a is on `main/P07`;
A1's and S's **H5 failures are on the tool sub-bench**, where arm T reads
**0/24** and **24/24 tool calls against the control's 21/24**.

**Arm S's H4 is a one-row shortfall, and the line is still failed as written.**
18/24 against the control's 19/24 is Fisher p = 0.50 — inside chance — but H4 is
stated as "≥ the control's rate, with the Fisher p reported" (`prereg-r3.md`
§5), and round three's `analyse_r3.py:379-382` implements exactly that
inequality. It is recorded as a fail with its p beside it, and it is not the
reason arm S is blocked: H5, H11a and H11b are.

**H8 and H12 coincide** on this bench: §5.2 states H12 with the same predicate
(< 20 spoken chars, excluding P04) and the same +3 as round three's H8. Both are
reported; neither fires on either arm.

**H10 stays retired** (`prereg-r3.md` §5) and its values are printed anyway so a
new one cannot hide: `[EMOTION:sympathetic]` on P03 in **every arm** (A1 ×2,
A2, A3, A4 ×2, T, S) — the live-prompt defect `prereg-r3.md` §5 already names —
plus `[EMOTION:nod]` (A1, P11) and `[EMOTION:focus]` (T, P10, the singular of
the arm's own floor value `focused`) (`results-table-109b.txt:319-328`).

#### 5. The costs, measured — and one of them is the aligner's

`prereg-b.md` §4.4 pre-registered four costs rather than assuming them away.

* **Prefix cache: 3 rows of 371 fell below 16,000 `cached_tokens`**
  (`results-table-109b.txt:11-24`), and they are `main/P01` for A1 (cold, 0),
  A2 (14,400 = 9 of 10 blocks) and T (cold, 0) — **the first request of the run
  and the first request on each distinct tree, not interleaving thrash.**
  §4.4 expected arm T's +440 characters to cost cache on every consecutive
  request. **It cost one cold start.** The reason is the block aligner: the run
  log records `arm A1 … prefix tokens 13550 -> 16000` and `arm T … 13661 ->
  16000` (`run-109b.log:51,55`), and every arm's rows carry `prefix_tokens 16139`.
  **The +440 characters bought 111 tokens of real content and 0 tokens of padded
  total**, so T's prefix is a second 16,139-token cache entry, stable within the
  arm. This is the same aligner whose padding the 16:5xZ section measured at
  96.1 % of the history region.
* **TTFT: p50 453 ms and p90 474 ms on arm T against A1's 453 / 474**
  (`results-table-109b.txt:11-24`) — indistinguishable, on every sub-bench.
* **Slot position: exact by construction.** Every arm took every position
  exactly 6 times on main (`results-table-109b.txt:43-51`), and the control's
  tagless count by position is 4, 6, 6, 7, 6, 5 — there was nothing to balance.
* **Drift: 11 pairs, +13.9 to +24.1 minutes** (`results-table-109b.txt:60-71`).
  `preamble_class` is unchanged on 11 of 11; the offset moves on two (P24
  18 → 14, P27 0 → 11) and the class holds.
* **A cost of arm T that is NOT in §4.4's list, so it is recorded here:** T's
  median spoken chars on main is **66 against the controls' 45–56**. The tag is
  not bought with silence (H7 and H12 are floors and T is the furthest above
  them), but the arm's replies are **~14 chars longer at the median than the
  live body's**. Median completion tokens 41 against A1's 31
  (`results-table-109b.txt:11-17`).

#### 6. Deviations, recorded as deviations

1. **SEV was paused for the whole run** — allowed by `prereg-b.md` §14.1 and
   required to be recorded with the yield before and after.
   `sev_paused` **17:47:18.808Z** → `sev_resumed` **18:16:49.422Z**, five
   re-arms stamped in `bench/109/gx10-1/pause-rearm-109b.log` (1800 s each,
   17:51:48Z through 18:11:49Z). **Yield before 8.5 describes/min, after
   9.5/min.** §14.1: "What the pause may now buy is YIELD, not validity …
   using it changes nothing in sections 4, 5 or 7." It bought yield: **97.9 %
   clean against round three's 54.9 %**, and p11 went from 28.4 % to 96.0 %.
   **So the clean-rate comparison with round three is not like-for-like** — the
   pause changes the engine's load and therefore the population. The reading
   rule is internal to this run (an interleaved control in every unit), so
   **the verdicts above do not depend on it.**
2. **`receipts_109b.py` now exits 1 on two checks**, and the cause is the
   receipt, not the population. `spoken all time` got 1,166 want 1,157 and
   `spoken in the pre-registered window` got 78 want 69, while `spoken before
   the cut` still passes at 1,088. `prereg-b.md` §7.2 defines the window as
   CLOSED — "from `2026-09-23T21:21` to `2026-09-25T05:48:35.504Z`" — and
   `receipts_109b.py:247-252` implements it as `ts >= '2026-09-23T21:21'` with
   **no upper bound**, so it grows with every reply Ryan gets. Re-derived with
   the closing bound **including the trailing `Z`**, the sealed window reads
   **exactly 69**. (Without the `Z` it reads 68 — CLAUDE.md's `ts` trap, made
   again today.) **The sealed population is intact; the receipt is red for a
   stale-constant reason, and the fix goes in the NEXT seal, never this one.**

#### 7. What this says, and what it does not

* **The mechanism moved, and only the mechanism.** `prereg-b.md` §10: "It
  cannot measure the fault." Arm T drove the tagless rate to **0/36 on main,
  0/24 on tool and 1/24 on p11**, from a live-body rate of 19.4 %, 83.3 % and
  33.3 %, with **0 tag-not-first rows in 84**, while clearing every hard line
  the live body itself fails. **The fault is measured on Ryan's traffic after a
  landing**, at §7's stage 1 (n = 60, refutes the recent regime) and stage 2
  (n = 202, the all-time rate) — not here.
* **Arm S is refuted again, on its own pre-registered terms.** §6.2 recorded
  that the only bench evidence about the card sampler pointed the wrong way.
  It does here too: tagless 4/36 on main (p = 0.26 vs A1), 18/24 on tool, the
  only non-control `LATE` row of the run, **H4, H5, H11a and H11b failed**, and
  a median spoken length of 41 against the live body's 52. **It clears H1** —
  no language mixing at `presence_penalty 1.5` on 84 rows — which is the one
  thing the card warned about and the one claim the arm can carry forward.
* **Arm T's clause (i) residue is a bare tool call with no line.** If (a) lands,
  the speech-side cumulative hold of lever (b) still needs "no tag yet" to be a
  usable predicate, and a **no-text turn has no first character to tag**. That
  is a design input for (b)'s brief, and the next seal should say whether an
  empty reply is exempt from P2 before it is read again.

#### 8. This section against the 16:5xZ structural read — they do not contradict

The 16:5xZ section reads: the robot's own last line is low-salience prose behind
an "ignore it" header and ~1,555 filler tokens, ~1,844 tokens from the
generation point, in a region that is 96.1 % padding. Part B's arms are two
substitutions in `prompts/AGENTS.md`, which sits in the **aligned base**, i.e.
**further from the generation point still** — 16,139 tokens of prefix on every
row of this run (`rows-109b.json` → `prefix_tokens`).

**Those two facts are about different things and the results should not be read
as one claim:**

* Part B shows a **rule** at ≥16,000 tokens of distance, before the filler, that
  **did bind**: of arm T's 84 kept rows, 80 wrote a line, and **79 of those
  80 opened with a tag at offset 0** (the 80th carried no tag; the other four
  wrote no line at all). So the 16:5xZ finding is **not** "nothing before the filler has
  force", and it must not be quoted that way.
* What both sections do share is the shape `prereg-b.md` §0 pre-registered:
  **the live prompt already says "Never think out loud", in the same paragraph
  arm T edits, and turn 7574 spoke a 1,014-character preamble under it.** A
  plain prohibition was in force and did not hold; a **structural** rule about
  where the first character goes did. The 16:5xZ section is the other half of
  the same lesson — **position and form, not the presence of a sentence.**
* And the two meet on one measured quantity: the aligner. It is what makes the
  history region 96.1 % padding (16:5xZ §3) and it is what made arm T's +440
  characters cost **zero** padded tokens (§5 above). The same mechanism that
  buries the transcript is the one that made the arm free.
