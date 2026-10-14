# Results 172: where the robot's own bid parts company with his prefix

Box: gx10-2, with three live reads from gx10-1 that refuted two of this file's
first numbers and one of its mechanisms (section 5a). Brief:
`docs/tasks/172-the-social-bid-cold-prefix.md`. The open sentence this closes:
invariant 17 (`docs/rules/turn-latency-invariants.md`), "**WHY they diverge
there is NOT established** and this entry does not guess: reading the two
prompts side by side is the open item."

**Provenance is marked on every figure**, as results 169 did. `(measured
here)` is gx10-2's own offline run through the real assembler and the engine's
own chat template; `(gx10-1, measured there)` is a number off the store or
Tier A on the box that has them; `(from the record)` is a citation. gx10-2 has
no store and no Tier A and touched neither.

## 0. The answer in five lines

1. **The two prompts part company at token 392 of 20,857** (measured here) --
   inside the `<tools>` block, at the `name` of the fourth tool, the first one
   that is not `read_only`. Not at ~13.1k, and not in the history.
2. `submit.remark_turn` sets `Turn.read_only=True` (`social/submit.py:216`),
   `RunEngine._tool_specs` renders `ToolRegistry.specs(read_only=True)` for
   such a turn (`turn/engine.py:4205-4207`), and **this model's chat template
   renders the tool definitions at the HEAD of the system message**, above the
   merged system content. So the bid's whole aligned prefix -- bootstrap,
   prelude, filler, his sealed history -- sits **exactly 1,324 tokens
   earlier** than in his turns, and prefix caching is positional.
3. **The bid is therefore a separate prefix family from his.** Confirmed on
   the live box three ways (gx10-1, measured there): `tools_offered` is 3 on
   all 94 `proactive` runs against 9 on all 670 voice turns with no
   exceptions; `turn_request.tool_count` is [3] across 119 bid requests and
   [9] across 292 voice requests; and `system_sha` has **zero intersection
   between any two triggers**, 94 distinct shas for 94 bids.
4. **What warms the bid is the PREVIOUS BID, not his conversation and not the
   inner voice.** 10 of 47 measurable bids read `cached_tokens` exactly 0 --
   impossible if a bid shared his prefix at all -- and within a run of
   consecutive bids cached climbs in exact 1,600 steps (0, 14,400, 16,000,
   17,600, 19,200, 20,800), each landing one block below the previous bid's
   own prompt (gx10-1, measured there, over the **47 of 94 bids that carry
   token fields at all** -- the other 47 terminate ERROR with NULLs, section
   8). This file's first version attributed
   that residency to the inner-voice proposer; that was wrong and section 5a
   records how wrong.
5. The bid's prompt is SMALLER, and the head is PART of why: it drops the
   six write tools' 1,324 tokens of specs. **CORRECTED 2026-10-14 by gx10-1's
   nearest-in-time pairing (section 5c): the measured gap is ~2,750 tokens,
   not 1,324**, so the head is about half of it and the remainder is
   unexplained. The original sentence here read "smaller and slower for one
   reason, not two" and that is the claim the pairing refutes. The live arms, same window, terminal rows only (gx10-1,
   measured there): bids n=47 median uncached **4,040** and ttft **3,543 ms**;
   his voice n=126 median uncached **416** and ttft **675 ms**;
   `corr(uncached, ttft)` within bids **+0.785**.

## 1. The instrument, and what in it is production

`bench/172/gx10-2/prompt_diff.py`, output in
`bench/172/gx10-2/prompt-diff.txt`. Run on HEAD with the brain's own venv plus
a scratch venv holding `jinja2` (the brain's venv has none, and a dependency
is not added to the live venv for a measurement):

    PYTHONPATH=<scratch venv>/site-packages .venv/bin/python \
        bench/172/gx10-2/prompt_diff.py

**Production, not a stand-in**: the tool registry as `app.py:2065-2190` builds
it (`register_core_families` plus the `rest` family over a real `GateStack`'s
scalar); `ContextAssembler` with a real `HistorySource`, aligned and sealed;
`RunEngine._tool_specs` and `RunEngine._messages_for`, the two builders
`_request_for` itself calls; `submit.remark_turn` for the bid; and the
engine's own `chat_template.jinja` out of the Tier A snapshot
(`local-inference-lab/Qwen3.8-Flash-Next-NVFP4`, declared in
`tools/declared_tokenizers.py` with its reason; `tokenizer.json` from
snapshot `7c4f1bc1`), rendered through the environment the ENGINE renders it
in (section 2a) and tokenised with that snapshot's own tokenizer.

**Fixture**: a temporary store, a synthetic session of 120 turns (every word
in it this script's own -- the script prints prompt text, so none of Ryan's
goes near it), and a local counter standing in for Tier A's `/tokenize`.

**TWO FIXTURE FAULTS, BOTH CAUGHT, BOTH WRITTEN DOWN BECAUSE EACH PRODUCED A
PLAUSIBLE WRONG ANSWER.**

*The counter's placement.* `Brain.prefix_token_counter` is handed to `align()`
and `seal_history()` and to nothing else; the assembler keeps its default
`approx_tokens` for the tail fit. Passing the real counter to the constructor
instead -- the first cut -- makes every tail slot count the whole tool block,
so `fit_tail` reads ~14,000 tokens against a 500-token budget and trims the
protected slots: **the bid's deliberation frame vanished from the prompt and
the two system messages came out byte-identical.** A fault of the fixture, not
of the brain. The run now asserts the frame survives the fit (it does, on the
bid; there is none on his turn).

*The renderer's environment.* Section 2a. It cost 95 tokens and only the other
box's engine-rendered reading could see it.

## 2. The first differing token (measured here)

| | voice turn | the bid |
|---|---|---|
| tools offered | 9 | 3 |
| rendered prompt | 20,857 tokens, 85,746 chars | 19,605 tokens, 80,693 chars |
| the tool HEAD alone | **2,170 tokens** | **846 tokens** |
| `<tools>` opens | token 15 | token 15 |
| `</tools>` closes | token 1,983 | token 659 |
| our system content starts | **token 2,164** | **token 840** |
| his sealed history starts | token 14,393 | token 13,069 |
| his sealed history ends | token 20,793 | token 19,469 |

**FIRST DIFFERING TOKEN: index 392** of 20,857 and 19,605 -- 1.9 percent of
the way in. The two streams at that index:

    voice  ...'type": "function", "function": {"name": "' || 'deep_think", "description": "Think a hard question'...
    bid    ...'type": "function", "function": {"name": "' || 'web_fetch", "description": "Fetch a web page and'...

`ToolRegistry.specs` sorts by name, so the full list's fourth entry is
`deep_think` and the read-only list's second is `web_fetch`: the prompts agree
through `camera` and part at the first write tool.

Every offset below the head differs by the SAME 1,324 tokens -- 1,983-659,
2,164-840, 14,393-13,069, 20,793-19,469 -- which is the whole claim in one
column. The registry on this box, each tool's JSON priced under the Tier A
tokenizer (measured here; **identical to gx10-1's reading of its own
registry, tool for tool**):

| tool | read_only | tokens |
|---|---|---|
| camera | yes | 360 |
| web_search | yes | 175 |
| web_fetch | yes | 105 |
| enrol_face | **no** | 359 |
| remember_fact | **no** | 348 |
| note_curiosity | **no** | 168 |
| rest | **no** | 164 |
| mark_moment | **no** | 146 |
| deep_think | **no** | 139 |

The six write tools sum to **1,324**, which is the measured head delta
exactly. The whole-prompt delta is 1,252, which is that 1,324 less the 72
tokens the bid's tail carries that his does not (the `DIRECTIVE` marker and
L4's frame): **1,324 - 72 = 1,252**, so nothing in the prompt is
unaccounted for.

## 2a. CORRECTION: the head delta was 1,419 here and 1,324 there, and this box was wrong

gx10-1 measured the head three ways with zero spread -- local `tokenizers`,
Tier A `/tokenize` on the two strings, and Tier A `/tokenize` on the
messages+tools form where the ENGINE renders the template -- and got
2,163/839, 2,163/839 and 2,170/846, a difference of **1,324** every time. This
file first said 1,419, and the 95 tokens between them were not a tokenizer
difference: **the renderer's environment was.**

vLLM renders through `transformers.apply_chat_template`, whose environment is
an `ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)` with
`tojson` REPLACED by `json.dumps(..., ensure_ascii=False)`. Jinja2's own
`tojson` is `htmlsafe_json_dumps`, which escapes `<`, `>`, `&` and `'` as
`<` and friends -- and these tool descriptions are full of apostrophes.
Under the default filter the full head renders **2,258** tokens; under the
engine's, **2,170**. The read-only head barely moves (846), so the DELTA
carried the whole error.

With the environment corrected this box now reads **2,170 / 846**, which is
gx10-1's engine-rendered pair to the token, and the first differing token
moved from 430 to 392 because the un-escaped JSON tokenises differently.

Two lessons, and the second is the one worth keeping: a renderer that is not
the engine's renderer is a different prompt; and **this error was invisible
from the box that made it** -- every figure it produced was self-consistent,
the per-tool table was right, the arithmetic closed (1,419 - 72 = 1,347), and
only another box rendering through the real engine disagreed. gx10-1 killed
four candidates for the 95 before asking for the one read that would settle
it, and the answer was in neither box's registry.

## 3. Why the brief's four candidates are all refuted, in one assertion

Brief 172 listed: the bid built without the session's sealed history; the
history re-sealed or re-aligned for the bid; the frame inserted before the
history; or the bid landing in a different `session_id`. All four are claims
about the system MESSAGE, and (measured here)

> the bid's system message is his, byte for byte, with L4's frame appended as
> the final section.

76,628 chars against 76,760, `bid_system.startswith(voice_system)` true, the
sealed region present and identical in both, same session.
`apply_system_context` appends below every cached block exactly as its
docstring says. Pinned by
`tests/rules/test_social_bid_prompt_head.py::test_the_two_turns_system_messages_differ_ONLY_by_the_directive`
so the next reader does not re-chase those four.

The divergence is in the `tools` FIELD, which the template renders above that
message. The brief's own premise -- "the section alone should not uncache the
history. Something else does" -- was right; the something else is one field
over.

## 4. The premise, and where it is already written down

`brain/context/tokenizer.py`'s module docstring, and `app.py:2055-2063`:

> the chat template renders the tool definitions at the HEAD of the system
> message: the tools text is 1,436 tokens of stable prefix on this box, and an
> alignment that does not count it seals a boundary 1,436 tokens past a block

Results 12 measured it live ("the two token streams diverge at index 3 and the
tools text costs 1,436 tokens, prepended"). The structural check that THIS
box's template still does it is
`test_the_tier_a_template_puts_the_tool_definitions_BEFORE_the_system_content`,
driven once against a template edited to merge the system content first, which
it flags (`(295, 253, False)` against the real `(173, 1301, True)`); an order
assertion that was never shown to fail is not an assertion.

**That 1,436 is stale and is corrected in this task's commit** (gx10-1's
find): it was measured on 2026-09-06 against a SEVEN-tool registry, before
`enrolment` and `rest` existed. The same head is 2,165 through `/tokenize`
today (gx10-1, measured there) and 2,170 rendered here -- so anything
budgeting 1,436 is ~730 light. The figure recurred unqualified at
`app.py:2058`, `:2059`, `:3912` and `:4012`; each now names the date and the
registry size it was measured on rather than carrying a third literal.

**AND THE ERA HAS A SECOND INSTRUMENT, INDEPENDENT OF GIT** (gx10-1,
2026-10-14, after this section was written): the registry's size is datable
off the LEDGER's own `tools_offered` column, with no reference to when
`enrolment` and `rest` were committed -- **7 tools from 2026-09-06T15:58 to
2026-09-12T05:01, 8 from 09-12T07:10 to 09-18T06:30, 9 from 09-18T15:16
onward**. Results 12's measurement is stamped 2026-09-06, which falls inside
the 7-tool era and inside no other. Two instruments, one conclusion, and the
one that does not read `git log` is the one a reader can re-run against the
store today.

So the tool head is counted as part of the prefix the alignment pads -- by
`Brain.prefix_token_counter`, whose `specs` default is `warm_tool_specs()`,
**the FULL list** (`app.py:3100-3117`). Two consequences follow.

## 5. Consequence one: the bid is a prefix family of its own, warmed only by bids

`[read-only head + static prefix]` is **session-independent** -- bootstrap
files, the daily prelude, the filler -- and is 13,069 tokens here (measured
here). But what makes a bid fast or slow is not that span's size; it is
whether ANY prompt of the bid's own shape is still resident, because no prompt
of his shape can help it at any offset.

The live evidence, all gx10-1, measured there:

* **10 of 47 measurable bids read `cached_tokens` exactly 0.** His
  conversation was resident throughout -- 126 voice turns in the same window
  read a median 416 uncached and *none* read 0 cached. A bid reading 0 while
  his prefix is hot is the fork, and nothing else explains it.
* Within a run of consecutive bids, cached climbs in exact 1,600 steps -- 0,
  14,400, 16,000, 17,600, 19,200, 20,800 -- each bid landing within one block
  below the block-floor of the previous bid's `prompt_tokens`.
  `corr(cached, age-of-previous-bid) = -0.343`, the strongest of any age.
* Every observed `cached_tokens` is an exact multiple of 1,600 (8 distinct
  values, 0 to 24,000).

That last point retires this file's first arithmetic: it claimed 13,069 (then
12,974) "is" the live 13,127 cached mean. **A mean is not a reading**, and no
single bid can ever have cached 13,069, because cached comes in whole blocks.
The agreement was a coincidence between a landmark on this box and an average
over bids at different positions in their runs, and it should never have been
presented as a prediction landing.

## 5a. CORRECTION: the proposer-residency mechanism is refuted at the root

This file first said the inner-voice proposer (`deliver.proposer_turn`, the
other `read_only=True` turn, Tier A) keeps `[read-only head + static prefix]`
resident at the bid's offsets. gx10-1 refuted it three ways and the refutation
is better than a correlation would have been (gx10-1, measured there):

* **the proposer has not run since 2026-10-06T15:01** --
  `turn_admitted trigger=iv_proposal` ends 2026-10-06T15:00:38Z,
  `runs.session_id='reachy-iv'` ends 15:01:16Z -- while the bids run
  2026-10-05 to 2026-10-14. 39 of 47 measurable bids POSTDATE the proposer
  entirely, and 31 of those 39 still read cached > 0, including the
  best-cached bid in the population (2026-10-13T19:01:19, cached 24,000 of
  24,874, 96.5 percent) **7.2 days** after the proposer's last run. Pearson
  on the predictor is +0.115 -- the wrong sign.
* `iv_proposal` requests carry `history_row_ids` of length **0**: the
  proposer's prompt has no history region at all, so it could not warm the
  bid's history offsets even in principle.
* ~~29 `engine_boot_verified` events fall inside the bid window~~
  **WITHDRAWN BY ITS AUTHOR within the hour** (gx10-1, 2026-10-14): that row
  is a BRAIN start, not an engine boot -- `app.py:358`, one row per brain
  process, 54 rows with 54 distinct pids -- and a brain restart does not flush
  the engine's KV cache, so the count said nothing about residency. Kept
  struck rather than deleted: it was the one sentence in that message dressed
  up as structural, and the refutation never needed it.

The population also discriminates (the ages are not collinear, -0.344, and
cached is not near-constant), so this is a real refutation and not an
underpowered one. What this box got right was the FORK; what it got wrong was
inventing a warmer for it. The warmer is the previous bid, and that is read
off the store rather than reasoned about.

## 5b. And the ~3,629 prediction was backwards

This file predicted gx10-1's live head delta at ~3,629 -- the live difference
in mean `prompt_tokens` -- on the reasoning that its registry carries more
families. **It is 1,324 there too**, and the reasoning was structurally wrong
(gx10-1's find): a read-only integration tool enters BOTH lists and cancels
exactly. `briefing_read` is `read_only=True` (`briefing.py:798`), 112 tokens
in each list, and the heads with the briefing family are 2,275/951 -- still
1,324 apart. Only `read_only=False` tools widen the gap, and gx10-1's write
tools are this box's six, summing to the same 1,324.

**So 1,324 is the whole budget the offset argument has, on both boxes, and it
does not grow when integrations arrive.** The live 3,629-token difference in
MEAN prompt size is therefore NOT the head delta and is still unexplained:
1,324 of it is the head, and the rest is a difference between two populations
measured at different instants (his turns cluster when he is talking, by which
time the history region has grown). **OPEN, with the discriminating read
named**: compare a bid's `prompt_tokens` against HIS turn nearest in time
rather than the two means; under this mechanism the pair should differ by
1,324 less the tail delta, about 1,252.

## 5c. CLOSED 2026-10-14: the read section 5b named was taken, MY PREDICTION WAS WRONG, and the 3,630 is real by a mechanism that is not the head

Section 5b pre-registered a discriminating read — *"compare a bid's
`prompt_tokens` against HIS turn nearest in time rather than the two means;
under this mechanism the pair should differ by 1,324 less the tail delta,
**about 1,252**"*. gx10-1 took exactly that read. **The prediction is
refuted**, and the pairing was not underpowered: median bid-to-nearest-turn
gap 11.0 min, 18 pairs inside 60 s.

**THE BID'S PROMPT IS ~2,750 TOKENS SHORTER THAN HIS, negative on 51 of 52
pairs** — more than twice the 1,324 the head can account for and about 1,500
more than this file predicted. So the head is roughly half the size gap and
the rest is not yet explained. That is an open residual created by closing a
question, and it is named here rather than left implicit.

**AND THE ~3,629 IS REAL, BUT IT IS `d_uncached` AND NOT `d_prompt`.** Per
pair, `d_uncached` median **+3,630** at ≤60 s and **+3,616** over all 52, and
it decomposes exactly — 0 violations over 184 rows against
`uncached ≡ residue + deficit` at block 1,600:

| term | median | what it is |
|---|---|---|
| bid cache deficit | **+3,200** | **TWO evicted 1,600-token blocks** of the bid's own trunk |
| his cache deficit | **+0** | zero on every tight pair; 124 of 132 of his turns are 100 % block-resident |
| residue difference | **+431** | |
| | **+3,630** | and 3,200 + 431 = 3,631, which is the decomposition closing |

**The 1,324 landmark is EMPTY — 1 of 52 — while the 3,629 band holds 14 of
52.** So the head delta is not a term in the cache arithmetic at all, and it
could not be: cache accounting is in whole 1,600-token blocks, and 1,324 is
smaller than one block. **The head decides WHICH TRUNK a bid lands on; the
deficit decides HOW MANY TOKENS MISS.** Two mechanisms, one for the family
and one for the magnitude, and this file previously had only the first while
implying it explained the second.

**THE SECOND TRUNK, QUANTIFIED** — and it is section 0 point 4's finding with
a half-life attached: bids with a previous read-only admission **5-30 min**
back read median **16,000** cached, and **every bid with a gap over 30 min
reads 0**. The trunk survives roughly ten minutes of idle and is gone by half
an hour. Consistent with, and independent of, section 5a's proposer
refutation: other **bids** keep it warm, and badly.

**TWO INSTRUMENT NOTES FROM THAT READ, both of which would have cost somebody
a hunt:**

* **"about 3,629" is reproducible only as a MEDIAN. The mean is 6,228**,
  dragged by the zero-cache bids. A reader taking the mean would go looking
  for a 6,228-token prefix that does not exist — the label-is-not-the-
  arithmetic family.
* **it is a FLOOR, not an estimate.** Every figure is over the surviving
  **52 of 99** bids; the other 47 terminate ERROR with NULL token fields
  (section 8). If ERROR correlates with a cold cache — and the longest-idle
  bids are exactly the ones reading 0 — then the true difference is larger
  than 3,630.

**What section 5b got right and what it got wrong, stated separately so the
next reader can tell them apart.** Right: that the two MEANS were not the
instrument, that the nearest-in-time pairing was the discriminating read, and
that 1,324 is the whole budget the offset argument has on both boxes. Wrong:
the predicted magnitude (~1,252 against a measured ~2,750), and the implicit
assumption that the prompt-size gap and the uncached-token gap are the same
question. They are not, and the decomposition above is what separates them.

## 6. Consequence two: the alignment is void for a read-only turn

The sealed boundary is padded to a whole block **counted with the full tool
list**. A prompt whose head is a different length therefore ends that region
off-grid. Measured here, with the block at 1,600:

* his turn: the sealed region ends at token 20,793, **7 tokens** short of a
  boundary (1,593 mod 1,600) -- on-grid to within the counter's calibrated
  overhead, which is what `align()` is for;
* the bid: ends at token 19,469, **269 tokens past** one (1,324 mod 1,600
  below his, as every other offset is).

So even against another prompt of its own shape -- the next bid, which section
5 shows is its only warmer -- the bid's last block cannot be reused.
**gx10-1 sees exactly this live**, from the other end: within a run of bids,
each one lands "within one block below the block-floor of the previous bid's
`prompt_tokens`", one whole block withheld from every prefix. Two
instruments, two boxes, one phenomenon.

This is the fault `app.py:2142-2168` already records at one-tool scale -- "164
tokens of `rest`'s own spec block recorded into the region's size and never
taken out again" -- happening systematically at 1,324 tokens on every bid.
Nothing warms it either: `Brain.warm_tool_specs` is the full list, so the
prefix warm has never warmed a read-only turn's head.

## 7. The fix is a design question, and it is DECISION 70

Brief 172 step 3 asks for "the smallest change that makes the first differing
token sit at or after the sealed history's end". There is exactly one change
with that property, and it is not a position or a path:

**(A) Offer a read-only turn the FULL tool list and enforce read-only at
EXECUTION.** The head becomes byte-identical to his, the bid joins his prefix
family, and its cached fraction should go to his. The registry already has the
flag and the tool loop already treats a refused call as a RESULT and not an
error, so the enforcement is one check in `ToolRegistry.execute` plus the
run's `read_only`. **What it changes is what the model is OFFERED on a
robot-initiated turn**, and `Turn.read_only`'s own docstring says the proposer
"cannot be handed an actuator" while REWRITE-PLAN 6.4 says only that the
read-only family "is a flag on the registry, not a separate registry". Offer
versus execute is a choice about the robot's own behaviour, so it is Ryan's:
**decision 70**, with the planning session since 11:1xZ. The cost to name
beside it: the model may call a write tool on a bid and be refused, which
spends one extra request on the turns where it happens.

**(B) Align the read-only head too** -- a second filler sized for the
read-only prompt, so a bid's sealed region ends on a boundary. Fixes section 6
only: a bid would reuse the previous bid's resident span completely instead of
losing a block to the offset, which on gx10-1's own numbers is 1,600 of the
4,040 median uncached. Worth having whichever way 70 goes, and it does NOT
need a ruling.

**(C) Give the bid its own session** -- rejected on sight: the remark is on
his session deliberately (`social/l4.py`, "ONE CALL, ruled 2026-10-03") so it
carries his conversation, and the `social` row lands in `turns` with his
session by 163. Fixing latency by making the robot forget what he said is not
a fix.

**RECOMMENDED: (A), with (B) as its own commit either way.** Not built here: a
worker decides every engineering choice inside its brief, and (A) is outside
it.

The invariant (A) would establish is **pre-registered** as
`test_a_read_only_turn_is_offered_the_same_tool_list_as_a_voice_turn`,
`xfail(strict=True)` with decision 70 named in its reason. Strict matters: the
day someone makes it pass, the pin FAILS and has to be promoted, so the test
cannot sit there quietly agreeing with whatever the tree does. Driven once
with `--runxfail` to confirm it fails for its own reason and not an import
error.

## 8. What the live reads settled, and what is still open there

gx10-1 took all three reads this file asked for (section 8 of its first
version). Settled: the fork (read 1, which was this file's own falsifier and
did not fire), the head delta (read 3, and it corrected this box), and the
warmer (read 2, which refuted this box's mechanism). Still open, and gx10-1's
to take or leave:

* **the 3,629**, per section 5b, by the nearest-in-time pairing;
* **47 of 94 bids terminate ERROR, and they are TWO kinds with a clean
  discriminator** (gx10-1's own find, nobody asked for it):

  | kind | n | `ttft_ms` | `total_ms` |
  |---|---|---|---|
  | `TierUnavailable` | 30 | NULL on 30/30 | 836-1,607 ms |
  | `AmbientHeld` | 17 | non-NULL on 17/17 | 3,639-15,508 ms |

  The 30 are the box, not the bid path: all raise at the connect-failure site,
  all sit in windows where no session got a token for 70.9 to 556.0 minutes,
  and voice (53 all-time) and presence (12) fail in the same windows. Bids
  merely have worse exposure -- they fire every ~10-12 minutes through the
  night while Ryan submits nothing. A denominator effect.

  **The 17 are a bid-path defect exclusive to it**: `AmbientHeld` all-time is
  proactive 17, `iv_proposal` 8, **voice 0, presence 0**. A bid is sent at
  `AMBIENT_PRIORITY` so his voice can cancel it, and under
  `first_clause_hold` a remark longer than its first clause needs a SECOND
  request, which the ambient hold then held against the hold the run's own
  first token had just taken -- the hold did not know whose it was. Fixed by
  `f79bf1c5` (`self_exempt`, live, `/health.mind.hold.self_exempt`), and the
  commit quotes Ryan at 2026-10-13T03:35:08Z, "the robot went to speak but
  said nothing" -- which is one of these 17 rows. His complaint and the error
  row are the same event. gx10-1 cannot yet show the fix has been EXERCISED:
  0 `AmbientHeld` in 41 post-fix terminal bids, but no post-fix bid came
  within six tokens of the 40-token first-request cap, so none may have
  attempted a second request at all. An unexercised instrument, not a pass.

  **THE DENOMINATOR, STATED WHERE THE NUMBERS ARE**: an ERROR row carries NULL
  for `cached_tokens`, `prompt_tokens` and `ttft_ms` -- absent, not zero. So
  every token figure in this file and in results 169 is about the surviving
  47 of 94, and gx10-1's means over those 47 are 12,936 cached / 6,780
  uncached against the 13,127 / 6,529 quoted here from 169's n=89. Same rows
  under different counts; the right denominator is 47.
* **THE POPULATION IS CLEAN AGAINST THE INSTRUMENT-ARRIVING FAULT**, checked
  by gx10-1 and refuted as a concern (it was mine: if the tool head itself
  changed size inside the bid window, this file would be pooling eras the way
  results 118 8.6a pooled a column's own start date). `tools_offered` has four
  distinct values all-time -- 7, 8, 9 and 3 -- and **inside the bid window
  (2026-10-05T22:51 onward) only 3 (96 rows) and 9 (220)**, which are exactly
  the two sides of the fork. No 7 and no 8 row is in any figure here.
* **THE BY-TRIGGER JOIN HAS A SECOND ROW-SELECTION PATH AND THEY AGREE TO THE
  ROW**: the slow unindexed form reads `iv_proposal` 3/63,
  `iv_proposal_deliver` 9/4, `presence` 9/231, `proactive` 3/94, `voice` 9/670,
  `web` 9/1 -- identical to the indexed read, and **the six sum to 1,063,
  exactly `turn_admitted`'s total**. So every admitted turn has a `tool_loop`
  row, the remaining 3,318 rows are warms, probes and bench sessions, and that
  is the population results 169's queries exclude by `session_id`. Two routes
  to one table is weaker than two instruments, which is why the sum against an
  independently-written total is the part that carries it.
* ~~**the proposer has been dead for eight days**~~ **-- CAUSE FOUND, and it
  is task 173, landed in this same commit**: `mind_propose` is an armed job
  whose only hand is an `act` verdict in `tick_appraise`, and
  `superseded_jobs()` unregisters `tick_appraise`'s job under
  `BRAIN_SOCIAL_MOMENT=1`, so it stayed registered, armed and unfireable from
  2026-10-12T22:39:50Z with no row anywhere saying so. See results 173.

## 9. What this does NOT do

* **No fix is built.** Decision 70 is open; (B) is recommended independently
  and is not in this commit either, because it belongs with whichever way 70
  goes.
* **Invariant 17 is not edited here.** Its open sentence is answered by this
  file, and the brief puts the invariant's own update in the same push as the
  live before/after, which is gx10-1's.
* **The proposer is not measured.** It has not run since 2026-10-06, so there
  is nothing to measure until the mind loop runs again; its turns have the
  same head and the same off-grid seal, so when it returns it will pay the
  same cost against its own session.
* **The engine's cache granularity is not re-derived.** Invariant 17 reasons
  at 3,184 tokens; the brain aligns to 1,600 (`BRAIN_PREFIX_BLOCK`, which
  `resolve_block_size` refuses to start without) and every `cached_tokens`
  gx10-1 read is an exact multiple of 1,600, which is evidence for 1,600 and
  against 3,184. Nothing here depends on it -- the divergence is at token 392
  under any block size -- but the two figures should not be quoted side by
  side as if they agreed, and 1,600 is the one with rows behind it.
