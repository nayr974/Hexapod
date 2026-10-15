# Results 177: the robot's own turns are offered the full tool list

Box: gx10-2 (brain code; gx10-1 publishes with a gated brain restart and reads
the first bids). Brief: `docs/tasks/177-the-full-tool-list-on-the-robots-own-turns.md`.
Ruled by Ryan, RYAN-DECISIONS 70, verbatim: **"70. Show the full list."**

**Serves `docs/architecture/personality.md` sections 8 and 3.6.** Section 8's
firewall already reads "**Read-only is mechanical.** A tool the robot may not
use on its own turn is refused where it would run, counted, and the executor is
never invoked" — this landing is the three clauses of that sentence: *where it
would run* (the registry's `execute`, not the offer), *counted* (a
`tool_loop` key), *never invoked* (asserted on a recording executor, not on a
result). The audit rows moved: **section 8**'s "read-only at the registry" row
and **section 3.6**'s bid row (section 7 below).

---

## 1. What changed

| | before | after |
|---|---|---|
| what a `read_only` turn is OFFERED | `ToolRegistry.specs(read_only=True)` — 3 tools on 94 proactive runs | the whole registry — 9, the same list as his turns |
| where read-only is ENFORCED | the offer, plus `_not_offered` (the request's own list) | `ToolRegistry.execute`, on `ToolContext.read_only` against `Tool.read_only` |
| what the refusal leaves behind | a `tool_not_offered` ledger row | `refused_read_only` on the per-turn `tool_loop` row |

One commit, because widening the offer without the execution wall is not a
step: it is the 2026-09-12 defect restored (section 3).

## 2. The two halves, and why they are one commit

The OFFER had to widen because the tool list is at the **head** of the chat
template: a bid rendered with a shorter head is a different prefix family, and
prefix caching is positional, so the robot's own turns carried none of his
resident prefix — 5.8 s against 0.8 s to first words (results 172, with
gx10-1's pairing: the bid's deficit is two evicted blocks and the tool head
itself is not a term, so rendering the bid against the full head is the lever
that reaches all of it).

The GUARANTEE could not travel with it, and the night that proves the offer
was never the wall is in `_not_offered`'s own docstring: on **2026-09-12** the
inner voice's proposer was offered three tools, **called `enrol_face` anyway,
and the engine ran it** — twice — overwriting the provisional name the person
in the room had just given the conversation. A model can name a tool it was
not shown.

So: `ToolContext` gains a **declared** `read_only` field (not a `getattr`, by
the brief and by the 2026-10-14 rest-scalar entry: `app.py:2575`'s
`getattr(self._rest, "depth", 0.0)` read 0 at every depth because the reading
that means BROKEN was spelled like the reading that means AWAKE), the engine
fills it from the turn at its `ToolContext` site, and `execute` refuses any
tool whose own `read_only` is false — **before the arguments are parsed**, because
a call that may not run at all is refused for the reason that matters.

## 3. Both reverse-apply readings (the brief's step 3)

Taken against the landed tree, each with the file restored byte-identical
afterwards (`sha256sum -c`, both OK, printed).

**Arm A — the pre-177 OFFER, the wall kept.** `_tool_specs` put back to
`specs(read_only=read_only)`:

```
E   assert ['look'] == ['change_the_world', 'look']
FAILED test_A_READ_ONLY_TURN_IS_OFFERED_EVERYTHING_AND_MAY_RUN_ONLY_THE_READERS
FAILED test_a_read_only_turn_is_offered_the_same_tool_list_as_a_voice_turn
```

The defect reproduced on the pre-fix code: the subset, and the bid's head
differing from his. (2 against 1 here; 9 against 3 live.)

**Arm B — the OFFER widened and the wall removed.** The condition in
`ToolRegistry.execute` short-circuited:

```
E   assert ['change_the_world'] == []
FAILED test_THE_REGISTRY_REFUSES_A_WRITER_ON_A_READ_ONLY_CONTEXT
FAILED test_A_READ_ONLY_TURN_IS_OFFERED_EVERYTHING_AND_MAY_RUN_ONLY_THE_READERS
```

**The executor RAN.** That is the dangerous intermediate, demonstrated rather
than argued: a tree with step 1 and not step 2 is 2026-09-12 again, with a
wider surface. The list is appended to by the executor itself, so "never
invoked" is a fact about the list and not about the result — a refusal that
ran the tool and threw the answer away would pass an assertion on the result.

## 4. The tests

* `test_THE_REGISTRY_REFUSES_A_WRITER_ON_A_READ_ONLY_CONTEXT` — the wall, with
  **two controls**: the same call on an ordinary context runs, and a
  **read-only tool runs on a read-only turn**, so the refusal is by the TOOL's
  flag and not by the turn's alone.
* `test_A_READ_ONLY_TURN_IS_OFFERED_EVERYTHING_AND_MAY_RUN_ONLY_THE_READERS` —
  through `_tool_loop`: both tools on the wire, executor never invoked, the
  refusal arrives as a tool message the model reads, the loop continues to its
  answer, and the row carries `refused_read_only: 1`.
* `test_AN_ORDINARY_TURN_STILL_RUNS_THE_WRITER_and_counts_no_refusal` — the
  control that catches a wall built in the wrong place: a flag read off the
  registry instead of the turn would refuse HIS calls too and every assertion
  in the arm above would still pass.
* `test_THE_ENGINE_HANDS_THE_TURNS_READ_ONLY_FLAG_TO_THE_REGISTRY` — the seam,
  asserted on what the engine PASSED (a recording subclass of the registry),
  not on what the refusal did, because a `getattr` that always answers False
  is invisible from the refusal's side.
* `test_a_read_only_turn_is_offered_the_same_tool_list_as_a_voice_turn` —
  **promoted from `xfail(strict=True)`**, which is what a strict pin is for:
  pre-registered as the invariant a fix would establish, before Ryan ruled,
  and it fails the day it passes. It now also compares the **serialised**
  list, not only the names (brief step 4): the head is bytes, so the
  invariant is asserted on bytes.

## 5. Five tests that asserted the old behaviour, and what each became

Every one is a pin of the property that MOVED, not a regression; each now
carries why, so the next reader does not read a weakened test.

1. `test_one_tool_loop_ledger_row_per_turn_that_was_offered_tools` — the exact
   row shape. It reddened the moment the key was added, which is exactly what
   its own comment asks of it; `refused_read_only: 0` added.
2. `test_the_proposer_is_offered_only_the_read_only_tools` → **turned around**
   and renamed `..._is_offered_the_SAME_tools_as_a_voice_turn`, now asserting
   the two requests' lists are equal.
3. `test_the_proposer_turn_is_rendered_the_read_only_surface` → renamed
   `..._is_rendered_THE_WHOLE_LIST_since_177`.
4. `test_a_tool_the_turn_was_not_offered_is_refused_not_executed` — **the
   2026-09-12 test.** Kept, and strengthened: it now ASSERTS THE PREMISE
   (`enrol_face` really is in this turn's `tool_specs`) before asserting the
   refusal, so it cannot quietly go back to testing `_not_offered` the day
   something narrows the offer again. The executor still raises if reached.
   Its ledger assertion inverts: no `tool_not_offered` row, because that guard
   is not what refused it.
5. `test_the_warm_and_the_turn_hash_to_one_prompt_and_a_read_only_turn_does_not`
   → `test_the_warm_the_turn_AND_a_read_only_turn_all_hash_to_one_prompt`. The
   three digests are now ONE, which is the landing's own instrument. **And
   three equalities in a row is the shape of a digest that cannot see
   anything**, so the test gained a sensitivity arm: withdraw a family, change
   the rendered list, watch the hash move.

## 5b. And four more that only the WHOLE TREE could see

`make test` on the landed tree read **4 failed, 8,676 passed** — four
key-declaration tests in two files the change never touched, all four
`assert 0 == 1` on a row that was never written. The cause is the rule that
says a required field added to a shared type is followed in the same commit
by a grep for every construction site: `_record_tool_loop` reads
`run.tool_refused_read_only`, the doubles are `SimpleNamespace`s built field
by field, and a missing attribute raises inside the writer's own `except`, so
**the row disappears** rather than the test failing where the field is.

That double is a `SimpleNamespace` deliberately — its own comment says so,
from task 104's identical landing: it fails with an `AttributeError` instead
of silently, which is why the key announced itself here instead of being
quietly absent from a live row. Fixed by carrying the field to both doubles.
The five files' own tests were green throughout, which is the whole content
of "a publish is preceded by the whole tree's tests, never only the changed
module's".

## 6. Decisions taken as owner

1. **The row key is declared in `brain/row_keys.py` only, not in both
   modules** as the brief asked. `tool_loop` is a row only the brain writes and
   `perception/row_keys.py` carries no `TOOL_LOOP_*` name at all;
   `test_the_two_keys_modules_agree` builds `MIRRORED` from `vars(pk)`, so the
   mirror rule is about names perception HAS. Declaring this one there would
   be declaring a key that module's writers never write — the invented-spelling
   fault from the declaration side. (The 132 lesson the brief is quoting is
   about keys both sides really write.)
2. **The counter is read off a flag, never off the message text.**
   `ToolResult.refused_read_only`, beside `timed_out`. A counter that greps its
   own error string breaks the day the wording improves.
3. **It is counted in the loop, not at the refusal site**, so a refusal from
   any caller of the registry lands in the same number.
4. **`ToolRegistry.specs(read_only=True)` stays.** Nothing in production calls
   it now; four tests and the method's own contract do. It is the registry's
   statement of which tools are readers and the natural thing for a future
   narrowed surface; removing it would delete a tested method to make a
   greppable claim about callers.
5. **`_not_offered` stays and its docstring says what moved.** It is still the
   wall for a name no request carried, and it is what writes
   `tool_not_offered`. A docstring asserting a property its line no longer
   implements is the fault this repo files about once a day; the paragraph is
   explicit about where the read-only property went.
6. **`_execute_enrol`'s own `ToolContext` is left at `read_only=False`.** That
   is the BRAIN enrolling a face it was asked to, on the voice path, not the
   model asking on a turn it started itself.

## 7. The audit rows and the two stale comments

`personality.md` row **8** (read-only) and row **3.6** (the bid's wait) moved
to "IN THE TREE at `279aa223` (the rebase onto 176 renamed the pre-push `efb98213`; the landed one is this, by `merge-base --is-ancestor`), not yet on the robot" — the landing is not a field
change until gx10-1 restarts the brain (section 9). The prose of section 8
already describes the landed behaviour and is the planning session's; I moved
rows only.

Two comments that described the old mechanism, swept in the same commit
(`turns.py`'s `read_only` field and `mind_loop/deliver.py`'s D3d paragraph).
Both said `_tool_specs` renders the subset. `docs/contracts/store.md`'s
`tool_loop` CHANGE-LOG gains a dated `refused_read_only` paragraph and the
note that **`tools_offered` changes MEANING at the same restart** — it will
read 9 on bids where it read 3, a counter changing under a fixed name, which
is why the entry dates both.

## 8. What this does NOT do

* **It does not make the bid fast.** It removes one of two terms. gx10-1's
  pairing found the bid's deficit is two evicted blocks on a second cache
  trunk that goes cold after about 30 minutes; the tool head is what put the
  bid on a separate trunk at all. If a bid after a long gap still reads 0
  cached, that is the next finding and is recorded as one, not smoothed.
* **It does not re-arm the inner voice** (decision 71, task 181). The proposer
  sets `read_only` and is retired; the same offer and the same wall apply if
  it ever runs again.
* **`Turn.read_only` is still read through a `getattr`** in one place
  (`RunEngine._read_only`). The fail-open direction is PERMISSIVE — a run
  whose `turn` is not a `Turn` runs the call, as it did before 177 — never a
  silent refusal of a tool his own turn asked for. Results 172 section 8
  carries the two candidates for making absence legible.

## 9. The gates, the publish and the read

```
RECEIPT start 2026-10-14T21:55:06Z   end 2026-10-14T22:52:58Z
sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
HEAD 922ea641  TREE a46a9c3b  dirty-lines-before 0  dirty-lines-after 0
8683 passed, 24 skipped, 2 deselected, 1 xfailed  (x3 orders)
```

Unit `gates180` on gx10-2, the union of 177, 180 and gx10-1's 176. **`xfailed`
went 2 -> 1**, which is this task's own trace in the verdict line: the strict
pin was promoted, so it is one of the 8,683 now.

**PUBLISHED 2026-10-14T22:56:43Z by gx10-1** (live tree `34bb4c33` ->
`19641c4d`, child pid 4051809, NRestarts 0, `/health` 200 inside 3 s, quiet
gate OPEN on five clauses; live `tools.count` 9 and `prefix_tools` 9, warm
cached 17,600 of a 17,617-token prompt). The three blobs this task changed are
byte-identical between the receipted tree `a46a9c3b` and the running one.

**AND THE READ IS OWED, NOT TAKEN: `runs` holds 0 rows since the restart.**
The robot has not bid once, so there are no first three bids and there is no
`refused_read_only` on any row yet. That is recorded as owed rather than
reported as a zero — a count of 0 bids and a count of 0 refusals on 94 bids
are different facts and only one of them is a reading. The audit rows say
ON THE ROBOT with the sha and the stamp, and do NOT claim the measurement.

**One prediction of section 8 paid within seconds, on a different key.** Three
seconds after the restart gx10-1 read `/health` and `d["body"]["policy"]`
raised `KeyError`: the gaze relay had not started, so the key was ABSENT. A
`.get("policy", {})` would have read `asleep=0, passed=0` and filed it as a
176 regression against the tree just published. The warning was written about
`refused_read_only` and it caught `body.policy`; a `getattr` default cannot
report absent and neither can a `dict.get`.

**The step line, when a bid happens**, reads: `tools_offered` (9, where it read 3), `cached`
against the nearest voice turn by the 172 pairing's query, and the wait to
first words from `tts_trace`. Two things it must branch on KEY PRESENCE and
never on 0: `refused_read_only` does not exist on a row from before that
restart, and `tools_offered` changes MEANING at it. The audit rows go to LIVE
on that reading, not on this receipt.

## 10. THE READ, TAKEN 2026-10-15 ON A REAL BID — AND §9's OWED LINE WAS WRONG ABOUT WHY

§9 recorded the read as owed because *"`runs` holds 0 rows since the restart.
The robot has not bid once."* **The count was real and the reason was false.**
It was taken seconds after the 22:56:43Z restart, when nothing could yet have
run, and then carried forward for hours as a standing fact. The robot bid 116
times between 22:00Z and 06:00Z (`social.initiate`, gx10-1), and Ryan was in
frame in every hour of it. The owed read was never blocked; nobody looked.
Recorded here rather than quietly fixed above, because §9's sentence is what a
later reader would have believed.

### 10.1 The bid, and `refused_read_only` read by PRESENCE

Run `rb893c377d673`, session `reachy`, the proactive remark of
2026-10-15T06:41:20.917Z — a `social` submit at `turns` id 8982 producing the
assistant row 8983:

    tool_loop (gateway), run_id rb893c377d673
      tools_offered           = 9
      refused_read_only       = 0        <- the KEY IS PRESENT; this is not a default
      calls = 0   iterations = 0   tool_deltas_seen = 0
      request1_finish_reason  = 'stop'

**`tools_offered` reads 9 on a bid**, where before 177 it read 3: the whole
registry is offered on the robot's own turn and the read-only guarantee has
moved to `ToolRegistry.execute`. And `refused_read_only` **exists** on this
row, which is the only way its 0 means anything — a row written before
22:56:43Z does not carry the key at all, so a window spanning the restart
branches on presence and never on the value. The 0 itself is the expected
reading: the bid asked for no tool, so nothing could be refused.

### 10.2 The second term: the bid is on HIS trunk

§8 pre-registered the falsifier — *"if a bid after a long gap still reads 0
cached, that is the next finding"*. It does not read 0:

    rb893c377d673 (the bid)         cached 24,000  of prompt 24,576
    r6d01c107c6cd (his next turn)   cached 25,600  of prompt 25,868

**The bid shares his cache trunk; trunk death did not occur.** One limit, and
it is why audit row 3.6 does not move to LIVE outright: the gap from the
previous turn (`turns` 8981 at 06:30:35Z) to the bid was **10.7 minutes**, not
the 30-plus that §8's condition names. The 30-minute arm is still owed. The
row therefore reads *"shares his trunk at a 10.7-minute gap; the 30-minute arm
still owed"* — a term measured is not a term proved at the bound it was
registered at.

### 10.3 What this read also settles, and what it does not

Ryan reported from his console that he replied to the remark and the robot's
answer treated his sentence as being about the news briefing. Three mechanical
suspects were read and **all three are clear**:

| suspect | reading |
|---|---|
| the remark missing from context | `history_reseed` 06:41:21.189Z sealed `turns=30, dropped=0`, window ids **8942..8983** — 8983 is in it, 14 s before his reply. Composition `assistant/<none>` 14, `user/social` 8, `user/voice` 8: **nothing is excluded by source** |
| the briefing served as counts by mistake | **by design.** `context/self_block.py:434-436` renders "N stories, ask me for them" with `n = len(state["stories"])` = 4, and `:394`'s docstring gives the reason. `state.briefing.summary` holds `text` 1,401 chars and `stories` 4; `briefing.cache` holds 86 items. Nothing serves the ledger's counts in place of the summary, and the answer's description of its own prompt was accurate |
| his sentence truncated | `turn_cut` 06:41:35.793Z: `partial_chars` 22, `complete = true`, against 23 characters stored. One character apart |

**A MECHANISM CANDIDATE, RECORDED AS A CANDIDATE.** `decode_pacing` on the
answer run, mode `first_clause_hold`:

    requests = 2   abort_used = 1
    first_clause_spoken_chars = 50   reply_spoken_chars = 95
    hold_s = 0.529  (hold_max_s 4.0)
    continuation_sent_ms = 2011      continuation_first_delta_ms = 2387

**50 of the 95 spoken characters left the speaker at ~529 ms; the continuation
was not sent until 2,011 ms.** Request 1 was aborted at the first clause and
request 2 extended what had already been said, so the opening attribution was
committed aloud about 1.5 s before the rest of the answer existed — and the
continuation had to stay consistent with it, because it is in the
continuation's own context. Of 2026-10-15's 48 `tool_loop` rows:
`stop` 24, **`aborted:first_clause` 16**, absent 5, `tool_calls` 3.

**This is not offered as the cause and nothing is built on it.** It explains
how a mis-attribution becomes unretractable; it does not show the clause would
have been right with more time. **The falsifiable form, for when a second
instance exists:** if mis-attributions cluster in `aborted:first_clause` turns
against `stop` turns, the pacing is implicated; if they fall evenly across
both, it is comprehension and the pacing only makes it audible. One instance
cannot separate those, and this section says so rather than choosing.

The briefing line's content — subjects against a count — is Ryan's to rule
(decision 74). 170's choice stands until he does.
