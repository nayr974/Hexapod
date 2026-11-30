## 701: does a silent prefilled opening keep reasoning out of speech (a measurement)

Results only: nothing is built, no product code changed, and no row of `docs/architecture/personality.md` (sections 8 and 9, section 14's audit) moved. Raw output and harness are in `bench/701/`.

### The bench

- **Turns.** One read-only ssh read of gx10-1's store (`mode=ro`, `query_only`, reads on `turns_ts`, `turns_run`, `turns_session_seq`, `tool_calls_run`, `ledger_source_ts`), taken 2026-11-30T09:42:05.639Z over the seven days before it. Script: `bench/701/dump701.py.txt`. In that window 929 turns of his ran on `reachy` (878 voice, 51 presence).
- **Selection: 300 turns** (`bench/701/selected.jsonl`):
  - all 51 presence wakes, each directive rebuilt by production's `presence.parse` from its perception `wake` row (51 of 51 matched);
  - all 82 voice turns whose run called a tool;
  - 167 other voice turns spaced evenly across the week.
- **Harness: `bench/701/replay701.py.txt`.** It is 709's replay with the prompt left unchanged:
  - 645's arm `today` on each turn's own as-of copy;
  - 633's sealed prelude and `seed_mind`;
  - 632's engagement row at the turn's instant;
  - every core tool answered from the live run's `tool_calls` rows.
  - Presence turns are built by production's `presence.turn_for`.
- **The prefill is added only at the send boundary**, by a wrapper on `gateway.stream_turn`. A request that opens a fresh assistant message (the first leg, or the leg after a tool result) gets `{"role":"assistant","content":PREFILL}` plus `continue_final_message`, so the gateway sends `add_generation_prompt:false`.
  - Arms: **none**; **say** = `SAY:`; **quote** = `"`; **tag** = `[EMOTION:` (the first expression slot left open).
  - On `tag` the brain's `[EMOTION:` is handed back in front of the engine's first delta, inside the same delta, so the tag parser sees a whole tag.
  - Render check (`bench/701/tokenize-probe.txt`, one `/tokenize` call): the prefill lands straight after the template's empty `<think>\n\n</think>\n\n`.
- **The run.**
  - Arm order rotates per turn (turn i starts at arm i mod 4).
  - One sample per arm: 1,200 replies.
  - Sessions `bench-701-<arm>-<i>`; Tier A (`qwen3.8-flash-next`, engine 0.1.dev20073+g8e685d198, from `/version`) at priority 2; one call at a time.
  - Unit `bench701` (`bench/701/run.txt`): 09:44:58Z to 11:07:53Z, exit 0.
  - 697 B's bench and a CPU precheck shared gx10-1 during the run, so absolute times are slower than live. The paired differences below are the fair comparison.
- **Scorer.** `PYTHONPATH=brain/src:mind/src:body/src:perception/src uv run python bench/701/score701.py.txt bench/701/replies.jsonl --openings ... --blind ...` (run as `.py`) writes `bench/701/score.txt`. Every number below is from that file unless another file is named.

### (1) Planning-shaped replies

**The rule.** This tree's `think_filter.ThinkFilter`: the planning-head fix, with its listener-subject head and `_REASONING_HEAD`. It is fed each request's raw deltas in the pieces they arrived in, with a fresh filter per request. A reply is flagged when any of its requests is.

**The reading.** The rule was written first, at 09:44:22Z, before the first model call (`bench/701/reader-rule.txt`). The reading was blind:
- every rule-flagged reply plus 50 unflagged per arm, seeded 701 and shuffled across arms;
- the arm hidden, with tags, quotation marks and `SAY:` removed from what was shown (`blind-sheet.txt`);
- verdicts written before unblinding (`hand-verdicts.txt`, then `hand-unblinded.txt`).

A wider keyword net was then run over all 1,200 replies (`net_screen.py.txt`, giving `net-screen.txt`), and every hit was read by hand by the same rule (`hand-full-screen.txt`).

| arm | rule-flagged of 300 | blind: flagged read PLAN | blind: 50 unflagged read PLAN | all 300, net and hand |
|---|---|---|---|---|
| none | 8 | 7 of 8 | 2 (1 unsure) | **23** planning-shaped |
| say | **0** | (none flagged) | **0** | **0** (3 net hits, all speech) |
| quote | 2 | 1 of 2 | 4 (2 unsure) | **12** |
| tag | **0** | (none flagged) | **0** | **0** (4 net hits, all speech) |

- **Without a prefill**, the model planned in 23 of 300 raw replies. The filter's rule catches 7 of those 23. The 16 it misses open on "He's right —" (4), "He's awake again", "Ryan's back. Quiet night.", "The room model is stale ...", "I'm thinking about what Ryan's question ...", "He's keeping his answers short." (the mood line read back), and the full plan at none 263 ("He's right — ... I should engage with this genuinely and briefly. ... No tool needed."). These are raw replies before the head hold. How many of the 16 the live engine would have voiced is not measured here.
- **`SAY:` and the open tag removed it**: 0 of 300 by the rule, 0 of 50 in the blind read, and 0 in the full-population read.
- **The quotation mark does not.** The model takes `"` as the start of a quote of HIS words and comments on them: "Ryan just arrived\" is a wake; the room model says I'm blind ...", "Those are all good\" doesn't need looking at — ... No tools needed."

### (2) First delta and first clause

Times are in ms from submit. The first delta is the engine's, after the filter's head hold. The first clause is measured on the text with tags stripped, using `pacing.cut_at_first_clause` with floor 0.

| arm | first delta, median / p90 | first clause, median / p90 (n) | paired vs none, delta / clause (median, p90) |
|---|---|---|---|
| none | 1534 / 2852 | 1730 / 3107 (295) | — |
| say | 1367 / 2212 | 1731 / 2621 (255) | −49, 633 / −11, 837 |
| quote | 1233 / 2448 | 1787 / 3644 (264) | −185, 884 / +72, 1545 |
| tag | 1376 / 2090 | 1750 / 2741 (265) | −95, 475 / +78, 970 |

- The first raw token from the engine is the same in every arm: medians 1108, 1095, 1116 and 1100 ms.
- The earlier first delta on the candidates comes from the filter: fewer heads open on a held starter word.
- The first clause is unchanged within about 80 ms (paired median).
- The candidates' smaller clause n is the replies that said nothing (item 4b).

### (3) Tool calls

- On the bench the `none` arm called a tool on 37 turns (83 of the selected turns had called one live).
- **No call was ever written as text** in any arm: no `<tool_call>`, no `"name":` object, no tool identifier with arguments.

| arm | of none's 37 tool turns: kept (same tool) | lost | called where none did not |
|---|---|---|---|
| say | 10 (9) | **27** | 5 |
| quote | 15 (12) | **22** | 9 |
| tag | 9 (8) | **28** | 5 |

The prefill takes the tool away: the model writes a reply instead of calling. Some of those replies claim a look or a check that never happened:
- tag 120: "Yeah, I went back and checked my notes."
- tag 47: "Turning now." (no camera call)
- tag 243: "Let me check." (no search)

Counts of "a check promised, no tool called" (item 4b's regex): none 3, say 7, quote 3, tag 6. Several lost calls were reasonable to lose, for example a camera look at 3 a.m. on "Entertain me.", but the `recall_memory` losses (120, 127, 128, 205, 227, 238, 250, 251) are the ones section 8 cares about.

### (4) What the marker does to the opening

The openings, twenty per arm verbatim (turns 0 to 19, each arm's first request after its prefill, the prefill shown in `<>`), are in **`bench/701/openings.txt`**.

| arm | mid-sentence | marker again | closing `"` | `[EMOTION:` in reply | nothing spoken (4b) | 398 retry |
|---|---|---|---|---|---|---|
| none | 0 | — | — | 171 | 1 | 23 |
| say | 0 | 0 | — | 201 | **44** | 9 |
| quote | **42** | — | **280** | 123 | 1 | 12 |
| tag | 1 | 1 | — | 300 | **24** | 24 |

- **`SAY:`** opens cleanly (a leading space, then the reply), but it reads as AGENTS.md's wake grammar. The model wrote `SAY: STAY_SILENT` on 50 replies, and 44 of them said nothing at all: to "Hey.", "Search the day.", "What's in the news, robot?", and to presence wake 64. The `none` arm declined none.
- **`"`** turns the reply into a quote. 280 of 300 replies hold a closing quotation mark, and 42 open mid-sentence on his words ("Probably\" is doing a lot of work in that sentence.", "nothing went into the eggs\""). It also loses the tag: 123 replies carry one, against 171 for none.
- **`[EMOTION:`** is completed as a tag on all 300 ("thinking] ...", "affectionate] Hey Ryan."), and every reply carries an expression. On 24 replies the tag was the whole reply ("thinking]" twice over at turn 205, "affectionate] | curious]" at 227), so nothing was spoken. The `none` arm had 1 such reply.

### (5) Cache

- First request, median prompt tokens / cached / uncached: none 19,770 / 19,200 / 573; say 19,773 / 19,200 / 575; quote 19,771 / 19,200 / 573; tag 19,774 / 19,200 / 577.
- The prefill adds 1, 3 or 4 prompt tokens. Cached is 19,200 whether the arm ran first on its turn or later.
- The sealed prefix still caches exactly as before. The tail is never cached past 19,200 on this engine, even for the arm that followed an identical prompt.
- The two cold zeros are a first-of-turn none and a first-of-turn tag (min 0), the same in kind.

### Recommendation

**None of the three, as measured.**

The open expression slot (`[EMOTION:`) is the only candidate that removes planning (23 of 300 to 0) at no cost to the first word, the first clause or the cache. But it does that by moving the model out of its tool-calling posture: it lost 28 of the 37 tool calls, sometimes saying it had checked when it had not, and it left 24 replies with nothing but a tag. That trades a planning leak for a silent or untruthful robot, which section 8 rules out as firmly.

`SAY:` mutes 44 replies by its wake grammar. The quotation mark keeps 12 planning replies and quotes his words back on 280.

The finding worth acting on is the control arm. The filter's rule caught only 7 of the 23 planning-shaped raw replies in this bench (raw replies before the head hold), and the 16 misses (listed in item 1) are listed for planning.
