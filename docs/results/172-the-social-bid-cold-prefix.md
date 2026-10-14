# Results 172: where the robot's own bid parts company with his prefix

Box: gx10-2. Brief: `docs/tasks/172-the-social-bid-cold-prefix.md`. The open
sentence this closes: invariant 17 (`docs/rules/turn-latency-invariants.md`),
"**WHY they diverge there is NOT established** and this entry does not guess:
reading the two prompts side by side is the open item."

**Provenance is marked on every figure**, as results 169 did. `(measured
here)` is gx10-2's own offline run through the real assembler and the engine's
own chat template; `(gx10-1, measured there)` is a number off the store on the
box that has one; `(from the record)` is a citation. gx10-2 has no store and
no Tier A, and touched neither.

## 0. The answer in four lines

1. **The two prompts part company at token 430 of 20,857** (measured here) --
   inside the `<tools>` block, at the first tool that is not `read_only`. Not
   at ~13.1k, and not in the history.
2. `submit.remark_turn` sets `Turn.read_only=True` (`social/submit.py:216`),
   `RunEngine._tool_specs` renders `ToolRegistry.specs(read_only=True)` for
   such a turn (`turn/engine.py:4205-4207`), and **this model's chat template
   renders the tool definitions at the HEAD of the system message**, above the
   merged system content. So the bid's whole aligned prefix -- bootstrap,
   prelude, filler, his sealed history -- sits **1,419 tokens earlier** than in
   his turns (measured here), and prefix caching is positional.
3. So the bid can reuse none of his resident prefix. What it DOES reuse is
   `[read-only tool head + static prefix]`, which the inner-voice proposer
   (`deliver.proposer_turn`, also `read_only=True`, also Tier A) keeps warm on
   its own session; and what it recomputes is **his entire sealed history
   region**. That is 12,974 cached and ~6,400 recomputed in this fixture
   (measured here) against **13,127 cached and 6,529 uncached live** (gx10-1,
   measured there, results 169 section 1) -- the same two numbers.
4. The bid's prompt is SMALLER *because* of the same mechanism: it drops the
   six write tools' 1,419 tokens of specs here, 3,629 live. **It is smaller and
   slower for one reason, not two.**

## 1. The instrument, and what in it is production

`bench/172/gx10-2/prompt_diff.py`, output in
`bench/172/gx10-2/prompt-diff.txt`. Run on HEAD with the brain's own venv plus
a scratch venv holding `jinja2` (the brain's venv has none, and a dependency is
not added to the live venv for a measurement):

    PYTHONPATH=<scratch venv>/site-packages .venv/bin/python \
        bench/172/gx10-2/prompt_diff.py

**Production, not a stand-in**: the tool registry as `app.py:2065-2190` builds
it (`register_core_families` plus the `rest` family over a real `GateStack`'s
scalar); `ContextAssembler` with a real `HistorySource`, aligned and sealed;
`RunEngine._tool_specs` and `RunEngine._messages_for`, the two builders
`_request_for` itself calls; `submit.remark_turn` for the bid; and the engine's
own `chat_template.jinja` out of the Tier A snapshot
(`local-inference-lab/Qwen3.8-Flash-Next-NVFP4`, declared in
`tools/declared_tokenizers.py` with its reason), rendered with `jinja2` and
tokenised with that snapshot's own `tokenizer.json`.

**Fixture**: a temporary store, a synthetic session of 120 turns (every word
in it this script's own -- the script prints prompt text, so none of Ryan's
goes near it), and a local counter standing in for Tier A's `/tokenize`.

**The counter is the one thing a reader should check first**, because the
first cut of this script got it wrong in a way that LOOKED like a finding.
`Brain.prefix_token_counter` is handed to `align()` and `seal_history()` and to
nothing else; the assembler keeps its default `approx_tokens` for the tail fit.
Passing the real counter to the constructor instead -- which is what the first
cut did -- makes every tail slot count the whole tool block, so `fit_tail`
reads ~14,000 tokens against a 500-token budget and trims the protected slots:
**the bid's deliberation frame vanished from the prompt and the two system
messages came out byte-identical.** That is a fault of the fixture, not of the
brain, and it is written down because an instrument whose error produces a
plausible headline is the one that gets published. The run now asserts the
frame survives the fit (it does, on the bid, and there is none on his turn).

## 2. The first differing token (measured here)

| | voice turn | the bid |
|---|---|---|
| tools offered | 9 | 3 |
| rendered prompt | 20,857 tokens, 85,285 chars | 19,510 tokens, 80,127 chars |
| `<tools>` opens | token 15 | token 15 |
| `</tools>` closes | **token 2,124** | **token 705** |
| our system content starts | **token 2,305** | **token 886** |
| his sealed history starts | token 14,393 | token 12,974 |
| his sealed history ends | token 20,793 | token 19,374 |

**FIRST DIFFERING TOKEN: index 430** of 20,857 and 19,510 -- 2.1 percent of
the way in. The two streams at that index:

    voice  ...'": "function"}\n{"function": {"description": "' || 'Think a hard question through properly: one slow, deliberate pass'...
    bid    ...'": "function"}\n{"function": {"description": "' || 'Fetch a web page and return its text. Give a full'...

`ToolRegistry.specs` sorts by name, so the full list's fourth entry is
`deep_think` and the read-only list's second is `web_fetch`: the prompts agree
through `camera` and part at the first write tool.

The registry on this box, with each tool's own JSON priced under the Tier A
tokenizer (measured here):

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

The six write tools are 1,324 tokens of JSON and the measured head delta is
**1,419 tokens** (2,124 - 705), the difference being the per-entry separators
and the block's own framing. The whole-prompt delta is 1,347, which is that
1,419 less the 72 tokens the bid's tail carries that his does not (the
`DIRECTIVE` marker and L4's frame): **1,419 - 72 = 1,347**, so nothing in the
prompt is unaccounted for.

## 3. Why the brief's four candidates are all refuted, in one assertion

Brief 172 listed: the bid built without the session's sealed history; the
history re-sealed or re-aligned for the bid; the frame inserted before the
history; or the bid landing in a different `session_id`. All four are claims
about the system MESSAGE, and (measured here)

> the bid's system message is his, byte for byte, with L4's frame appended as
> the final section.

76,017 chars against 76,149, `bid_system.startswith(voice_system)` true, the
sealed region present and identical in both, same session. `apply_system_context`
appends below every cached block exactly as its docstring says. Pinned by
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
which was driven once against a template edited to merge the system content
first and flags it (`(295, 253, False)` against the real `(173, 1301, True)`);
an order assertion that was never shown to fail is not an assertion.

So the tool head is counted as part of the prefix the alignment pads -- by
`Brain.prefix_token_counter`, whose `specs` default is `warm_tool_specs()`,
**the FULL list** (`app.py:3100-3117`). Two consequences follow, and the
second is the one nobody had priced.

## 5. Consequence one: the bid caches the proposer's prefix, not his

`[read-only tool head + static prefix]` is **session-independent**: bootstrap
files, the daily prelude, the filler. The other `read_only=True` turn in the
tree is the inner-voice proposer (`deliver.proposer_turn`, read_only at
`deliver.py:696`), which runs on Tier A every mind-loop tick on its OWN
session (`PROPOSER_SESSION = "reachy-iv"`, `deliver.py:146`). It therefore
keeps exactly that span resident at exactly the bid's offsets.

The arithmetic, and it is why this section is not a story:

| quantity | here (measured here) | live (gx10-1, measured there) |
|---|---|---|
| read-only head + static prefix | **12,974** | **13,127** cached mean |
| his sealed history region | **6,400** (4 blocks of 1,600) | **6,529** uncached mean |

The two numbers the live store reports for 89 bids are the two landmarks this
fixture produces, within 2 percent, from a mechanism that was derived without
looking at them. The live head is a little larger because gx10-1's registry
carries read-only integration tools this box's core-only registry does not
(`briefing_read` among them, registered 2026-10-14).

So: a bid recomputes **his whole sealed history** every time, because his
history exists in the cache only at the offsets his full-tools prompts put it
at -- 3,629 tokens further along (live).

## 6. Consequence two: the alignment is void for a read-only turn

The sealed boundary is padded to a whole block **counted with the full tool
list**. A prompt whose head is a different length therefore ends that region
off-grid. Measured here, with the block at 1,600:

* his turn: the sealed region ends at token 20,793, **7 tokens** short of a
  boundary (1,593 mod 1,600) -- on-grid to within the counter's calibrated
  overhead, which is what `align()` is for;
* the bid: ends at token 19,374, **174 tokens past** one.

So even against another prompt of its own shape (the next bid, the proposer)
the bid's last block cannot be reused. This is the fault `app.py:2142-2168`
already records at one-tool scale -- "164 tokens of `rest`'s own spec block
recorded into the region's size and never taken out again" -- happening
systematically, at 1,419 tokens here and ~3,629 live, on every bid and every
proposer turn. Nothing warms it either: `Brain.warm_tool_specs` is the full
list, so the prefix warm has never warmed a read-only turn's head.

## 7. The fix is a design question, and it is DECISION 70

Brief 172 step 3 asks for "the smallest change that makes the first differing
token sit at or after the sealed history's end". There is exactly one change
with that property, and it is not a position or a path:

**(A) Offer a read-only turn the FULL tool list and enforce read-only at
EXECUTION.** The prompt head becomes byte-identical to his, the bid's prefix
and his are the same bytes at the same offsets, and the bid's cached fraction
should go to his 97.4 percent. The registry already has the flag and the tool
loop already treats a refused call as a RESULT and not an error
(`registry.py`, "a withdrawn family, or a hallucinated tool -- both are
real"), so the enforcement is one check in `ToolRegistry.execute` plus the
run's `read_only`. **What it changes is what the model is OFFERED on a
robot-initiated turn**, and `Turn.read_only`'s own docstring says the proposer
"cannot be handed an actuator" while REWRITE-PLAN 6.4 says only that the
read-only family "is a flag on the registry, not a separate registry". Offer
versus execute is a choice about the robot's own behaviour, not an engineering
detail, so it is Ryan's: **decision 70**. The cost to name beside it: the
model may call a write tool on a bid and be refused, which spends a tool-loop
iteration (one extra request) on the turns where it happens.

**(B) Align the read-only head too** -- a second filler sized for the
read-only prompt, so a bid's sealed region ends on a boundary. Fixes section
6 only: a bid would reuse the proposer's resident span completely and still
recompute his history. Worth perhaps a block of the 6,529, not the 6,529.

**(C) Give the bid its own session** so its history is the one the proposer
keeps warm -- rejected on sight: the remark is on his session deliberately
(`social/l4.py`, "ONE CALL, ruled 2026-10-03") so it carries his
conversation, and the `social` row lands in `turns` with his session by 163.
Fixing latency by making the robot forget what he said is not a fix.

**RECOMMENDED: (A)**, with (B) as the fallback if Ryan would rather the robot
never be offered an actuator on its own initiative. Not built here: a worker
decides every engineering choice inside its brief, and this one is outside it.

The invariant (A) would establish is **pre-registered** as
`test_a_read_only_turn_is_offered_the_same_tool_list_as_a_voice_turn`,
`xfail(strict=True)` with decision 70 named in its reason. Strict matters:
the day someone makes it pass, the pin FAILS and has to be promoted, so the
test cannot sit there quietly agreeing with whatever the tree does. Driven
once with `--runxfail` to confirm it fails for its own reason and not an
import error: `AssertionError: assert ['a_read_tool'] == ['a_read_tool...
z_write_tool']`.

## 8. What gx10-1 can read live BEFORE any fix (and what the brief already assigns)

The brief gives gx10-1 the before/after at the publish. Two cheaper reads that
discriminate THIS mechanism from any other, needing no restart:

1. **`tools_offered` on the `tool_loop` ledger row**, grouped by the admitting
   trigger (the trigger is on `turn_admitted`, per invariant 17's own check
   line). A `proactive` run must read the registry's read-only COUNT and his
   voice turns the full count. `engine.py:4275` already documents a proposer
   row reading `tools_offered: 3`. If those two numbers are equal the
   mechanism above is wrong.
2. **A bid's `cached_tokens` against the age of the last `iv_proposal` run,
   not against the age of his last turn.** Under this mechanism a bid is warm
   because the PROPOSER was recent, and his own turns do nothing for it: the
   correlation should be with the former and absent for the latter. That is
   the one live arm that could refute section 5 without a fix.

A third, if it is cheap: the live `specs()` and `specs(read_only=True)` token
costs, which should differ by ~3,629 -- the live prompt delta -- rather than
by this box's 1,419.

## 9. What this does NOT do

* **No fix is built.** Decision 70 is open and the recommendation is in
  section 7; the test that would assert the fix is in the tree as a strict
  xfail, which is the whole of step 3 that can land before the ruling.
* **Invariant 17 is not edited here.** Its open sentence is answered by this
  file, and the brief puts the invariant's own update in the same push as the
  live before/after, which is gx10-1's.
* **The proposer is not measured live.** Its turns have the same head and the
  same off-grid seal, so `iv_proposal` runs should show the same cold prefix
  against their own session's history; nobody has read that, and it is named
  rather than assumed.
* **The engine's cache granularity is not re-derived.** Invariant 17 reasons
  at 3,184 tokens and the brain aligns to 1,600 (`BRAIN_PREFIX_BLOCK`,
  `resolve_block_size` refuses to start without it). Nothing here depends on
  which is right -- the divergence is at token 430 under any block size -- but
  the two figures should not be quoted side by side as if they agreed.
