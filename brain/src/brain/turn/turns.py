"""What a submitted turn is, and what a run is while it lives.

`Turn` is the engine's inbound record: everything `chat.send` carries
(`docs/contracts/body-protocol-v1.md` 3.1) plus the trigger and priority the
admission rules need. `Run` is the mutable per-run state the engine owns
between `submit` and the single terminal frame.
"""

from __future__ import annotations

import dataclasses
import secrets
from typing import Any

from .states import RunState, priority_of

#: `engine.py:330-331` and the schema's `run_id` pattern: "r" + 12 lower hex.
RUN_ID_HEX = 12


#: BRIEF 676: `Turn.silence_ruled` when his turn was a dismissal the
#: addressing gate acted on ("be quiet"): the gates ruled the silence.
SILENCE_BE_QUIET = "be_quiet"
#: BRIEF 904 (a): the reply's own `not_for_me` read his line as not said to
#: it: nothing is spoken, and the engine ends the turn at the call.
SILENCE_NOT_FOR_ME = "not_for_me"


def new_run_id() -> str:
    return "r" + secrets.token_hex(RUN_ID_HEX // 2)


@dataclasses.dataclass
class Turn:
    """One submitted utterance, before it has a run."""

    text: str = ""
    session_id: str = "reachy"
    speaker: str | None = None
    speaker_epoch: str | None = None
    client_msg_id: str | None = None
    system_context: str | None = None
    supersedes_run_id: str | None = None
    #: **336: THE TURN'S OWN KEY, MINTED BEFORE THE GATE CHAIN RUNS.**
    #:
    #: Results 334 finding 3: the rows the gate chain writes BECAUSE of a turn
    #: carried no key -- `turn_id`/`run_id` json-null on 1,276 of 1,276
    #: `social.decision` rows -- so every read of "what became of his turn"
    #: joined by a two-second time window, and only 91 of those 1,276 asks had
    #: an addressing transition inside one. `RunEngine.submit` sets this on
    #: every turn it is handed, BEFORE `_gate_decision`, and `_start_run` then
    #: starts the run under it, so the id on the gate's rows is the id on
    #: `runs` and `turns` and the join is a key join.
    #:
    #: **IT IS "THE RUN THIS TURN WOULD HAVE" AND NOT "A RUN THAT RAN".** A
    #: turn that is dropped, merged into the active run or coalesced into the
    #: queued one never starts it, so its id reaches no `runs` row; what the
    #: key still does for those turns is join the gate chain's OWN rows to
    #: each other (`turn_dropped` to the shadow decision row, both to the
    #: addressing transition), which is precisely the join 334 had to make by
    #: timestamp. `queued_run_dropped.dropped_run_id` has carried an id for a
    #: turn that never ran since task 48, so this is that row's convention and
    #: not a new one.
    #:
    #: None only on a turn no engine has admitted -- a `Turn` built in a test
    #: or handed straight to a gate -- which is why every writer treats None
    #: as "no turn caused this row" rather than as a missing value.
    run_id: str | None = None
    trigger: str = "voice"
    via: str | None = "voice"
    #: TASK 45. What the microphone actually said, when `text` is not it.
    #: `brain.turn.fixups.fix_turn` rewrites this house's STT mishearings of
    #: the robot's name ("Richie", "Ricci", ...) to "Reachy" at the voice
    #: submitter, and when it does it parks the original here so the rewrite
    #: is not a one-way door. None on every turn nothing was rewritten on,
    #: which is 98.3% of them (`docs/results/45-name-fixups.md`).
    #:
    #: **It is kept in the LEDGER, not on the `turns` row** -- `turns` has no
    #: `text_original` column and adding one is a full-table rebuild under
    #: 0002's rule. `engine._record_name_fixup` writes one
    #: `source='gateway'` ledger row per rewritten turn, which is exactly the
    #: shape `_record_stripped_cues` and `_record_pacing` already use for
    #: per-turn facts with no column of their own (`engine.py:3800-3805`).
    text_raw: str | None = None
    #: BRIEF 779: the other listen's reading, when the two listens differed in
    #: words; taken from `readings.READINGS` by `RunEngine.submit` on a voice
    #: turn. It reaches his turn's TAIL only, as one line beside his words;
    #: `text` (the stored turn, the history, every writer) is the text that
    #: stood. None on every other turn.
    other_reading: str | None = None
    #: Task 14 Part C. A turn the robot started itself: the inner-voice
    #: proposer, and since task 138 the social bid (`social/submit.py`'s
    #: `remark_turn`). It may not change the world.
    #:
    #: **WHAT THIS FLAG DOES CHANGED IN TASK 177 AND THIS COMMENT WAS ONE OF
    #: THE TWO THAT STILL DESCRIBED THE OLD MECHANISM.** It used to make
    #: `RunEngine._tool_specs` render `ToolRegistry.specs(read_only=True)`,
    #: so such a turn was OFFERED only the read-only tools. Ryan's decision
    #: 70 ("Show the full list") ended that, because the offer sits at the
    #: head of the chat template and a shorter head is a different prefix
    #: family: the bid carried none of his resident prefix and waited 5.8 s
    #: against his 0.8 s (results 172). The flag now travels to
    #: `ToolContext.read_only` and `ToolRegistry.execute` refuses a tool
    #: whose own `read_only` is false -- the same guarantee, enforced where
    #: it is actually a wall rather than where it was a hint. Every other
    #: turn leaves it False. BRIEF 512: the turn's directive also opens on a
    #: line naming the tools that wall would refuse
    #: (`RunEngine._with_read_only_line`), in the tail, so the head is his.
    read_only: bool = False
    #: Task 20 Part B.5. On a delivering turn, the proposer run whose proposal
    #: this turn speaks. It lands on the assistant row (migration 0010) and is
    #: the exact identity `residents.writeback_drain` matches on -- "an EXACT
    #: match, NOT a timing/supersede heuristic", so no unrelated proactive or
    #: ritual delivery can be credited to a realization (`IV:938-948`). None on
    #: every ordinary turn.
    source_proposal_run: str | None = None
    #: TASK 44: THE **WIRE** PRIORITY, WHICH IS NOT `Turn.priority` BELOW.
    #: Two namespaces share the word. `priority` (the property) is the
    #: ADMISSION priority, higher-is-first, derived from the trigger, and it
    #: never leaves this process -- it decides what preempts what. This is the
    #: number vLLM is handed on `TurnRequest.priority`, where LOWER is served
    #: first. `None` means "whatever the engine was built with"
    #: (`engine.py:439`, 0), which is every interactive turn and must stay 0:
    #: lowering the engine's own default would demote Ryan's voice with it.
    #: Set to `AMBIENT_PRIORITY` by `mind_loop/deliver.proposer_turn` alone, so
    #: the inner voice queues in the same lane as `warm`, `history_summary` and
    #: the appraiser rather than shoulder to shoulder with the man talking.
    wire_priority: int | None = None
    #: Set by the engine when the turn lands in the depth-1 queue slot; the
    #: 30 s age cap is measured from here (`engine.py:741`, `1521`).
    enqueued_at: float = 0.0
    #: Task 30 Part B. **The submitter will write this turn's `turn_null_run`
    #: row itself, so `GateStack` must not.** Set only by a driving
    #: `VoiceSession`, which is the one submitter that also owns the turn's
    #: end and therefore the `turn_marks` row id the record has to join on
    #: (`brain/turn/why.py`, "THE JOIN"). Every other submitter -- the Pi over
    #: `/robot`, which is the deployed path, `body/server.py`'s dispatcher,
    #: the mind's deliveries -- leaves it False and the gate writes the row.
    #: Never both, and the False default is the pre-task behaviour exactly.
    records_null_run: bool = False
    #: Task 30 Part B, the other direction: set by `GateStack.decide` on a
    #: DROP, a `why.GateOutcome` with the deciding gate's own name, its own
    #: reason string, and `n_present` with its freshness as that gate read
    #: them. `None` on every admitted turn and on every turn no gate stack
    #: saw, so a submitter reads it as "was this dropped, and by what".
    #: Set by the engine like `enqueued_at`; typed `Any` because `gates.py`
    #: imports this module and not the other way round.
    gate_outcome: Any = None
    #: TASK 48 PART B, instrument 4. `gates.GateStack.decide` stamps the room
    #: it read on EVERY decision, admitted as well as dropped -- until this
    #: task only a DROP carried one (`gate_outcome`), which is why `n_present`
    #: is recorded nowhere after 01:57Z (16 rows in the whole store) and the
    #: merge veto's second witness was unauditable. A `why.RoomSeen`, typed
    #: `Any` for the same import-direction reason as `gate_outcome`.
    room_seen: Any = None
    #: TASK 48 PART B, instrument 3. Wall-clock seconds at which the
    #: endpointer COMMITTED this turn, when the submitter knows it. A turn
    #: row's `ts` is its ADMISSION time and 31 of 147 user rows sit >150 ms
    #: from any final (results 48 Part A), so sequences cannot be ordered from
    #: turn rows. `None` when the submitter did not supply one -- the engine
    #: then falls back to `committed.COMMITS` and records which answered.
    committed_at: float | None = None
    #: TASK 48 PART B. How many later fragments have been merged into this
    #: turn (`engine._merge_locked`). 0 on every turn that is not a
    #: continuation; the run of eight would reach 7.
    merged_fragments: int = 0
    #: **Has this turn's text been joined out of more than one submission?**
    #: Set by BOTH joins the engine performs -- `_merge_locked` (the 12 s
    #: continuation merge) and `_coalesce` (the depth-1 queue slot) -- and by
    #: nothing else, so a reader does not have to know which one happened.
    #:
    #: `merged_fragments` above counts the first of those and lands on the
    #: `turns` row; this one is engine-internal and covers both, because a
    #: coalesce leaves `merged_fragments` at 0 while still joining somebody
    #: else's words into the turn. Anything that treats a turn's text as
    #: having ONE author must test this and not the counter --
    #: `RunEngine._continuation_bound` is the first such reader.
    #:
    #: The coalesce half is LATENT today: `_queue_locked` refuses the queue
    #: slot to anything under `USER_PRIORITY`, so only priority-100 turns can
    #: be coalesced. It is set there regardless, because what keeps that half
    #: shut is an admission policy and not a property of the join.
    text_joined: bool = False
    #: **BRIEF 687: THE RUNS WHOSE WORDS THIS TURN NOW CARRIES.** Set by
    #: `_merge_locked`, where the merge is first known: the in-flight run's id,
    #: after every run that run had itself folded in (a chain A -> B -> C
    #: reaches C as `(A, B)`), and carried by `_coalesce`. The row this turn
    #: writes is their replacement, so `_persist_user_turn` marks their user
    #: rows `superseded_by` its own id once it has one -- never before, so a
    #: joined turn that is dropped before it runs leaves his first line
    #: standing rather than struck with nothing in its place. NOT
    #: `supersedes_run_id`: the body sets that on a resend as well.
    merged_over: tuple[str, ...] = ()
    #: BRIEF 884: THE CAPTURES THIS TURN'S WORDS CAME FROM, by their commit
    #: instants (`committed.COMMITS`, the key the engine already rules by).
    #: Set in `RunEngine._submit`, carried by both joins, and told what they
    #: became (`turn/capture_fate.py`) so each `turn_marks` row names its run.
    captures: tuple[float, ...] = ()
    #: TASK 73 PART A.2. **Is `system_context` OURS, or is it his?**
    #:
    #: The `turn_request` ledger row records enough to rebuild the request's
    #: body exactly, and `system_context` is the one part of that body which
    #: is "model-visible, never persisted" (line 34 above) -- the permanent
    #: fidelity floor under every reconstruction of a failing turn. Recording
    #: it verbatim removes the floor, and the privacy rule (CLAUDE.md, the
    #: secrets bullet) says his text is recorded as a LENGTH AND A HASH and
    #: never as text.
    #:
    #: The five setters are not all ours, so the engine cannot decide this
    #: and the submitter says. `mind_loop/deliver.py:643` composes the inner
    #: voice's grounding block, which renders `- Ryan: <his turn>` lines
    #: straight out of the `turns` table; `body/server.py:517` takes a
    #: directive off the wire and cannot know what is in it.
    #: `mind_loop/presence.py:466` passes a wake directive this repo wrote.
    #:
    #: **False is the safe default and it is the brief's own tie-break**: "if
    #: you are unsure whether a field is his or ours, treat it as his". With
    #: it False the row still carries `directive_chars` and `directive_sha`,
    #: so "there was no directive" and "there was this one" are both readable
    #: and only the bytes are withheld. Nothing sets it True today; the
    #: setters above are each one keyword away from doing so and which of
    #: them may is the launching session's call, not this agent's.
    system_context_ours: bool = False
    #: BRIEF 398: the INSTRUCTION texts this turn's builder wrote -- what the
    #: model is told to do or not do, never the content it is asked to voice
    #: (a delivered impulse, a want's note). The deliverer refuses a reply
    #: that restates one (`directive_echo.restates`) and its one retry has
    #: them removed. Empty on every turn a person makes.
    directives: tuple[str, ...] = ()
    #: BRIEF 610: the kind of private thinking pass this turn is (the inner
    #: life's trigger: `quiet_pressure`, `expectation`, ...), set by
    #: `InnerLife.turn` alone; None on every other turn. Nobody hears such a
    #: run, so its tools-free turns say no lookup is possible
    #: (`engine.PASS_NO_LOOKUP`) where a voice turn is told to finish its
    #: reply, a call that still arrives there ends it in no spoken line, and
    #: the dropped call's warning names the kind. It changes no tool list and
    #: nothing at the head of the prompt (decision 70).
    pass_kind: str | None = None
    #: BRIEF 741b (2): the ledger id of the row the camera armed this pass on
    #: (a scene event, a seen activity), set by `InnerLife.turn` on a scene
    #: pass alone; handed to its tools (`ToolContext.pass_seen`) so what it
    #: keeps traces to what was seen. None on every other turn.
    pass_seen: int | None = None
    #: BRIEF 621: a goal step's reading pass is handed the searches already
    #: made for that goal that came back empty or lost their source
    #: (`brain.tools.web.search_key` each). `InnerLife.turn` reads them off
    #: the step's scope (`web.searched_empty`); the engine hands them to the
    #: tool (`ToolContext.searched_empty`) and `web_search` does not re-issue
    #: one. Empty on every other turn, and nothing at the head of the prompt.
    searched_empty: tuple[str, ...] = ()
    #: BRIEF 676: a silence the gates ruled on this ADMITTED turn
    #: (`SILENCE_BE_QUIET`, set by `GateStack._addressing` on a dismissal it
    #: acted on). A run that then says nothing is not owed the engine's
    #: answer-now step. None on every other turn.
    silence_ruled: str | None = None
    #: BRIEF 728 (3): A RAISE'S RECALL IS QUERIED WITH WHAT THE LINE IS ABOUT
    #: (its note), not with the directive that stands where a person's turn
    #: would be. `recall_text` is that query; `recalled` its result, read once
    #: by the words job (`l4.words`) for the frame, which the run then uses
    #: rather than reading again (`RunEngine._prepare_recall`). None on every
    #: other turn, which queries with its text as before.
    recall_text: str | None = None
    recalled: Any = None

    @property
    def priority(self) -> int:
        return priority_of(self.trigger)


@dataclasses.dataclass
class Run:
    """One admitted turn on its way to exactly one terminal frame."""

    run_id: str
    session_id: str
    turn: Turn
    #: The session generation this run was admitted under. `abort` bumps the
    #: session's, which is what makes the emit chokepoint's guard work
    #: (`engine.py:1283-1291`, `1374`).
    generation: int
    started_at: float
    state: RunState = RunState.PENDING
    #: `assistant_delta.seq`: starts at 0 per run, +1 per delta (invariant 3).
    seq: int = 0
    text: str = ""
    #: Set once, by `_finalize`, and the reason a second terminal is impossible.
    finalized: bool = False
    reason: str = ""
    ttft_ms: int | None = None
    total_ms: int | None = None
    prompt_tokens: int | None = None
    cached_tokens: int | None = None
    completion_tokens: int | None = None
    error: str | None = None
    #: BRIEF 530: the turn that caused this run's ABORTED terminal, when the
    #: engine knows it (a merge's fragment, a preempting turn). Set by
    #: `RunEngine.abort`, read by `_record_aborted` and `_append_run_row`.
    #: `None` for a body barge: the Pi's clobber names no turn.
    aborted_by_trigger: str | None = None
    aborted_by_run_id: str | None = None
    #: `_finalize`'s `origin` (`why.ORIGIN_*`), for the `runs` row's cause.
    abort_origin: str = "engine"
    #: Task 10 Part D: how many streaming requests this reply took. 0 is the
    #: continuous path (one request, `max_tokens` at the reply cap); 1 or more
    #: is the paced path, and the three token counts above are then the SUM
    #: over the bursts. The count itself has no `runs` column and goes to the
    #: `ledger` (`engine._record_pacing`).
    bursts: int = 0
    #: Seconds this run spent waiting for the unspoken buffer to drain,
    #: summed over the burst boundaries. Ledger only, same row.
    pacing_wait_s: float = 0.0
    #: `prompt_tokens` per burst, in order, so the re-prefill a paced turn
    #: paid is queryable per burst and not only as the sum on the `runs` row
    #: (task 10 Part D addendum). Ledger only, same row.
    burst_prompt_tokens: list[int] = dataclasses.field(default_factory=list)
    #: Task 11 Part F, `first_clause_hold` only. The opening clause as the
    #: post-hoc cut found it (`pacing.cut_at_first_clause`), the tokens
    #: request 1 decoded, how long decode was held for the first audio chunk
    #: and why the hold ended (`audio_sent` | `cap` | `no_session`). All four
    #: are ledger-only, on the same `decode_pacing` row.
    first_clause_chars: int = 0
    #: Results 29: the SAME clause, measured as the speaker gets it -- through
    #: `parse_tags` and the cutter's own whitespace strip (`spoken_len`). Run
    #: `r9823dacd9764` is why both are on the row: the engine counted 78
    #: characters and the speaker received 15, 63 of them tags and whitespace
    #: and 18 of them one `[EMOTION:thinking]`. Tags buy no audio, so the two
    #: numbers side by side say whether a floor bought the audio it was set
    #: for -- and that has to be readable from one row, without the
    #: `tts_trace` beside it. Ledger only, same `decode_pacing` row.
    first_clause_spoken_chars: int = 0
    first_clause_tokens: int | None = None
    hold_s: float = 0.0
    hold_reason: str = ""
    #: Task 11 addendum, `first_clause_hold` only. Did request 1 end because
    #: the engine was cut off at the clause boundary (the mode as specified),
    #: or because it ran out of `max_tokens` / stopped on its own (the
    #: `BRAIN_FIRST_CLAUSE_ABORT=0` fallback, and any reply shorter than a
    #: clause)? And what `max_tokens` was request 1 issued with -- a ceiling
    #: the abort path is not expected to reach. Ledger only, same row.
    abort_used: bool = False
    request1_max_tokens: int | None = None
    #: Task 32, `first_clause_hold` only: when request 1 ended and the hold was
    #: armed, did the voice session still have clause 0 in its cutter -- held
    #: back by the floor with nothing left that could arrive to lift it? True
    #: means it was emitted there and then, with emit reason `head_end`, so
    #: first audio did not wait out `hold_max_s`. False means there was nothing
    #: to release: clause 0 had already gone out at a boundary or the ceiling,
    #: or no speaker was listening. Ledger only, same `decode_pacing` row.
    head_end: bool = False
    #: Task 29 Part A item 6, `first_clause_hold` only: WHEN the continuation
    #: was sent and WHEN its first delta came back, both on the engine's clock
    #: (`Clock.now()`, seconds). Results 28 could only derive the continuation's
    #: first-token time -- "about 607 ms, derived" -- by subtracting the hold
    #: and the request 1 window from the turn's total, and Part B has to size a
    #: floor on that number's p95: a derived p95 is a stack of three error
    #: bars. These two are measured at the two events themselves, and the
    #: difference is the wait. `None` on a turn that never reached the
    #: continuation (a reply shorter than one clause, an error, an abort of the
    #: run). Ledger only, on the same `decode_pacing` row.
    continuation_sent_at: float | None = None
    continuation_first_delta_at: float | None = None
    #: BRIEF 680, `first_clause_hold` with `one_request`: WHEN clause 0's cut
    #: was found in the one stream (`Clock.now()`, seconds), and that the
    #: reply took the one-request path at all. Ledger only, `decode_pacing`.
    first_clause_cut_at: float | None = None
    one_request: bool = False
    #: The arrival greeting's bound, `first_clause_hold` only: the SPOKEN
    #: characters this whole utterance -- request 1's clause and the
    #: continuation together -- was allowed, as
    #: `PacingConfig.greeting_bound_chars` computed it from this run's own
    #: `first_clause_spoken_chars`. `None` means **no bound was applied**,
    #: which is every turn that is not an arrival greeting (the gate is a
    #: `presence` trigger AND a non-empty per-turn `system_context`), and it
    #: is the value a query reads to tell "not bounded" from "bounded at 0".
    #:
    #: Here because nothing on the `decode_pacing` row said what request 2
    #: was ALLOWED. The row already carries `continuation_prompt_tokens`,
    #: `continuation_sent_ms`, `continuation_first_delta_ms` and
    #: `continuation_first_token_ms` -- when it was sent and how big its
    #: prompt was, and nothing about its output or its ceiling. Ledger only,
    #: same `decode_pacing` row.
    continuation_bound_chars: int | None = None
    #: **Did the bound actually fire?** `None` on an unbounded turn, `False` on
    #: a bounded turn whose reply ended on its own before the bound, `True` on
    #: one the engine cut. Separate from the value above because the value
    #: alone cannot tell those last two apart: a bound of 144 that threw the
    #: continuation away and a bound of 144 that was never reached wrote the
    #: same row, so "did it work" was not answerable from the receipt.
    #: Ledger only, same `decode_pacing` row.
    continuation_bound_hit: bool | None = None
    #: Task 12 Part B, the tool loop. `tool_specs` is the turn's OpenAI
    #: function definitions, rendered ONCE from the registry at the start of
    #: the turn and `None` for a turn that offered no tools (a family that is
    #: withdrawn mid-turn does not change what this turn was offered, which is
    #: why a withdrawn tool has to be answerable -- `docs/rules/archive/tools-rrrobot-2026-09-06.md`
    #: T9). `pending_tool_calls` is the calls the request now streaming has asked
    #: for, drained by the loop at the end of each request; `tool_messages` is
    #: the assistant-with-`tool_calls` and `tool` messages appended so far, in
    #: order, and rides every later request of the turn.
    tool_specs: Any = None
    pending_tool_calls: list[Any] = dataclasses.field(default_factory=list)
    tool_messages: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    #: BRIEF 665: `(key, messages)` -- the assembled base this run's requests
    #: share, so its steps append (`RunEngine._messages_for`).
    prompt_base: Any = None
    #: BRIEF 672: the speculative first request this run adopted
    #: (`speculation.Speculation`), or None.
    speculation: Any = None
    #: BRIEF 672: what became of the session's speculation at this run's first
    #: request -- the `commit_to_submit` row's `speculation` block, or None.
    speculation_outcome: Any = None
    #: BRIEF 683: this run's first build as named blocks
    #: (`speculation.blocks_of`), in memory only, and the speculation whose
    #: recall result it took (`RunEngine._reuse_pause_recall`), or None.
    prompt_blocks: Any = ()
    recall_reused: str | None = None
    #: Counters for the per-turn `tool_loop` ledger row. `tool_iterations` is
    #: how many times tools were executed and the turn re-opened (cap eight),
    #: `tool_calls_made` the number of individual calls across them,
    #: `tool_ms` their summed wall clock, `tool_cap_hit` whether the cap ended
    #: the loop and `tool_final_no_tools` whether the turn's last request was
    #: the cap's tools-free finish.
    tool_iterations: int = 0
    tool_calls_made: int = 0
    #: How many function definitions this turn was offered. Captured when they
    #: are rendered, not read back at the end: a family withdrawn mid-turn
    #: changes the registry and must not change what this turn's row says it
    #: offered.
    tools_offered: int = 0
    tool_ms: int = 0
    tool_cap_hit: bool = False
    tool_final_no_tools: bool = False
    #: How many of this turn's calls arrived with `arguments` that would not
    #: parse and were therefore never executed (task 12 Part E turn 6, the
    #: `first_clause_hold` ceiling cutting a call mid-JSON). On the per-turn
    #: `tool_loop` ledger row, so "the model asked and the wire cut it" is a
    #: thing a query can find.
    tool_truncated: int = 0
    #: TASK 177. Calls refused because this turn was one the robot started
    #: itself and the tool changes the world. On the `tool_loop` row, so the
    #: wall is a number a census can read and not only a log line.
    tool_refused_read_only: int = 0
    #: TASK 73 PART A.1, FIELD 1. Every `ToolCallDelta` this turn's requests
    #: produced, counted where `_consume` first sees one -- BEFORE the
    #: `if run.tool_specs:` that decides whether it is executed or thrown
    #: away -- and how many of them were thrown away.
    #:
    #: THE FIELD EXISTS BECAUSE `iterations 0, calls 0` IS THE SAME ROW FOR
    #: TWO OPPOSITE TURNS: one where the model never asked for a tool, and
    #: one where it asked and this engine dropped the ask. Five of Ryan's
    #: lookup questions on 2026-09-23 read `tools_offered 9, iterations 0,
    #: calls 0, ms 0` and the ledger cannot say which they were.
    #: `tool_deltas_seen == 0` is now "it never asked", full stop.
    #:
    #: `tool_deltas_dropped` counts the `else` branch of `_consume` -- a call
    #: that arrived while `run.tool_specs` was falsy, which is the tool
    #: loop's final tools-free request and Tier A's invented calls on a turn
    #: that offered nothing. A counter incremented inside the `if` instead
    #: reads 0 for a delta that arrived and was discarded, which is the exact
    #: state these two exist to tell apart. Both ledger-only, `tool_loop` row.
    tool_deltas_seen: int = 0
    tool_deltas_dropped: int = 0
    #: BRIEF 554: which tools-free request is streaming now --
    #: `engine.TOOLS_FREE_FINAL`, `TOOLS_FREE_EMPTY`, `TOOLS_FREE_LAST_STEP` --
    #: or `None` while tools are offered. The `_consume` warning's `cause=`.
    tools_free_cause: str | None = None
    #: BRIEF 759 (a): a private pass's tool list as its first request carried
    #: it. Its tools-free steps send it again on the wire (the template renders
    #: it at the HEAD of the prompt, so a step without it is prefilled whole);
    #: what may be CALLED is still `tool_specs`, which those steps leave empty.
    shown_tools: list[dict[str, Any]] | None = None
    #: BRIEF 554: how much the run had written when its last tools-free call
    #: was dropped. Words after that offset are an answer, and earn no step.
    tools_free_call_at: int = 0
    #: TASK 73 PART A.1, FIELD 2. The FIRST request of this turn as the wire
    #: ended it, or `aborted:<reason>` when this engine closed the stream
    #: itself. `first_clause_hold` aborts request 1 at the clause boundary,
    #: so on that path there is no `finish_reason` chunk to read and the
    #: engine is the only witness; on every other path the value comes off
    #: the gateway's own ledger row through `TurnRequest.ledger_extra`, which
    #: is resolved at row time, inside `stream_turn`'s `finally`, and costs
    #: the request no round trip at all.
    #:
    #: `None` is "nobody recorded why", which is NOT `stop`. Ledger only, on
    #: the `tool_loop` row.
    request1_finish_reason: str | None = None
    #: TASK 73 PART A.2. How many requests this turn has sent, counted at the
    #: two builders (`_burst_request`, `_request_for`) and used as the
    #: `turn_request` row's `request_index`. `Run.bursts` cannot serve: the
    #: continuous path never increments it, so the tool loop's post-tool
    #: passes would every one of them be request 0.
    requests_sent: int = 0
    #: TASK 104 ITEM 4, THE GROUNDING FIELD. The `## Room model (live)` block
    #: as the LAST `_messages_for` render put it into this turn's request --
    #: the FITTED slot, after `fit_tail`, so it is the bytes the model got and
    #: not the bytes the renderer produced -- and the `Scene (vlm, ...)` line
    #: inside it, separately.
    #:
    #: LENGTH AND HASH, NEVER THE TEXT. The scene is what the camera saw of
    #: Ryan's room and the roster is who was in it; both are his by the
    #: privacy rule's tie-break, and both stay in the store's own tables. The
    #: hash exists so two turns can be told to have carried the SAME block
    #: without either block being readable from the row.
    #:
    #: WHY IT HAD TO BE RECORDED AT ALL: the CONFAB class -- the robot
    #: answering as if it had looked -- cannot be recomputed after the fact,
    #: because `perception.gist_call` records `chars: 72` and never the
    #: sentence, exactly as the privacy rule requires, and the prompt folds
    #: that sentence into every turn. So a scene claim with no `camera` call
    #: may be perfectly grounded, and until this field there was nothing to
    #: check it against, ever (results 104 §5).
    #:
    #: `room_sha`/`scene_sha` are `None` when the block or the line was NOT
    #: rendered, which is not the hash of the empty string: `turn/rows.digest`
    #: keeps that distinction deliberately. Ledger only, on the
    #: `turn_request` row, one per request.
    room_chars: int = 0
    room_sha: str | None = None
    scene_chars: int = 0
    scene_sha: str | None = None
    #: BRIEF 463: the subconscious's line this run's prompt carried
    #: (`AssembledContext.noticed`), or None. Recorded on each request's row
    #: and spent when the reply is persisted.
    noticed: dict[str, Any] | None = None
    #: BRIEF 556: the bid's cause line this run's prompt carried
    #: (`AssembledContext.bid_cause`), or None; recorded on each request's row.
    bid_cause: dict[str, Any] | None = None
    #: BRIEF 720 (3): the camera lines this run's prompt carried
    #: (`AssembledContext.sightings`), or None; recorded on each request's row.
    sightings: dict[str, Any] | None = None
    #: BRIEF 962 (b): whether the directive's choice rode
    #: (`AssembledContext.choice_present`); recorded on each request's row.
    choice_present: bool | None = None
    #: BRIEF 962b: whether the item's point rode, and the frame's units cut
    #: (`AssembledContext.item_present`, `.frame_dropped`).
    item_present: bool | None = None
    frame_dropped: list[str] = dataclasses.field(default_factory=list)
    #: BRIEF O2 (rider): the page ids whose view rode into this run's prompts
    #: (`AssembledContext.views_rode`, every build, each once); written on the
    #: run's `late_context` row as `views_rode`.
    views_rode: list[str] = dataclasses.field(default_factory=list)
    #: BRIEF 867: the pages whose card rode (`AssembledContext.pages_rode`).
    pages_rode: list[str] = dataclasses.field(default_factory=list)
    #: BRIEF 923 (c): every page his turn matched and why one did not ride
    #: (`AssembledContext.pages_matched`, the last build's), on the row.
    pages_matched: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    #: BRIEF 724 (2): the message keys of this run's last recorded request
    #: (`rows.tail_record`), so the next row keeps only what is new.
    request_keys: list[str] = dataclasses.field(default_factory=list)
    #: BRIEF 641: on his turn asking what is on its mind, the invited
    #: section's reads (`ContextAssembler.invited_reads`), taken on a worker
    #: thread while recall ran, and what the built prompt carried
    #: (`AssembledContext.invited`); None on every other turn.
    invited_mind: Any = None
    invited: dict[str, Any] | None = None
    #: BRIEF 633 (1): `(key, text)` of the On-my-mind items a lively prompt
    #: offered the reply (`AssembledContext.offered`); () on every other turn.
    offered: tuple[tuple[str, str], ...] = ()
    #: BRIEF 645: the tail block of what was looked up early, read ONCE at the
    #: run's first build (None until then, "" for nothing); the result a fold
    #: is due for (set at the sentence boundary the stream was ended on, taken
    #: by `_tool_loop`); and how many folds the run made.
    late_tail: str | None = None
    late_fold: Any = None
    late_folds: int = 0
    #: BRIEF 670: the names of the calls this run made, in order (the
    #: afterthought's check is shown them); 1 once a promise with nothing
    #: behind it was continued (`RunEngine._continue_promise`); and whether
    #: his speech onset arrived while the run was active
    #: (`RunEngine.on_onset`), after which no such continuation starts.
    tool_names: list[str] = dataclasses.field(default_factory=list)
    promise_continued: int = 0
    #: BRIEF 790 (3): 1 when that continuation was a claimed write's (a reply
    #: that said a removal was done or under way with no write tool run).
    claim_held: int = 0
    #: Set by `_terminal_for` when this pass's claim is to be re-asked.
    claim_owed: bool = False
    heard_onset: bool = False
    #: Where the tool loop's latest pass began in the written text (645's
    #: answer step carries what that pass said).
    late_pass_mark: int = 0
    #: The store row's `turn_seq` for this run's user turn, echoed as
    #: `user_message.seq` (contract 4.2).
    user_seq: int | None = None
    #: BRIEF 600 (planning's ruling 1): an inner-life pass's observation row
    #: is written at its terminal, by the run that completes, not at its
    #: drive's start; True until then (`RunEngine._drive_turn`, `_finalize`).
    user_turn_deferred: bool = False
    #: Task 40 gx10-1 Part B: who the model is told is speaking -- the bound
    #: name for this turn's `<epoch>:<turn_seq>:<speaker_N>` when a
    #: `speaker_bindings` row has one, else the raw diarizer tag, else None
    #: (`RunEngine.label_for`, contract 4.2's `label`). Resolved ONCE per run,
    #: in `_drive` after the bind and before the first request, for the same
    #: reason `recall_block` is: every burst of a paced reply and every
    #: post-tool continuation must carry the identical user line, and a
    #: `chat.bind` landing mid-reply must not rename the speaker halfway
    #: through the model's own turn. `""` means "resolved to nothing"; None
    #: means "not resolved yet", which is how `_messages_for` can tell a run
    #: that never went through `_drive` (the prefix warm, a test) from one
    #: whose speaker really is anonymous.
    speaker_label: str | None = None
    gate: str = ""
    #: Task 11 integration: the rendered recall block this turn's prompt
    #: carried, and the `brain.context.recall.RecallResult` that produced it
    #: (`None` when recall did not run). Built ONCE, after the ack and before
    #: the first request, so every burst of a paced reply is the same prefix
    #: and the 0.4 s budget is spent once per turn rather than once per burst.
    recall_block: str = ""
    recall: Any = None
    #: BRIEF 667: recall's start, deadline and return, ms from `started_at`
    #: (the `recall` row's `marks`); whether it missed the deadline, and when
    #: the late result came in (ms from `started_at`, None until it has).
    recall_marks: dict[str, Any] | None = None
    recall_late: bool = False
    recall_late_ms: int | None = None
    #: BRIEF 667: the invited section's reads on their thread, and the first
    #: request's `assembler.build`, ms (the `commit_to_submit` row's legs);
    #: None when the leg did not run.
    invited_ms: int | None = None
    build_ms: int | None = None
    #: BRIEF 896: the stopwatch from admission to the first request
    #: (`engine._SubmitLegs`), None until the run is admitted.
    submit_legs: Any = None
    #: BRIEF 896: the first `turn_request` row's write on the store writer,
    #: its start and end on the legs' clock (`engine._record_request`).
    request_write_marks: Any = None
    #: Task 13 E.14, defect D-E2. The guard that stops a CONTINUATION request
    #: from re-emitting text this run has already spoken (`engine._EchoGuard`),
    #: armed for the request and `None` outside one, plus how many characters
    #: it swallowed over the whole turn. The counter is ledger-only, on the
    #: `tool_loop` and `decode_pacing` rows, so "the model said it twice and
    #: the engine caught it" is queryable rather than invisible.
    echo: Any = None
    echo_suppressed_chars: int = 0
    #: TASK 360. The POST-TOOL guard's verdict for this turn (`literal`,
    #: `similar`, `none`; `None` when no post-tool request was guarded), and
    #: what it dropped, on the turn's `echo_guard` ledger row and
    #: `/health.turn.echo_guard`. `echo_suppressed_chars` above stays the
    #: whole turn's, the hold path's request 2 included.
    echo_judged_by: str | None = None
    echo_post_tool_chars: int = 0
    echo_suppressed_clauses: int = 0
    #: BRIEF 692: the read-back guard over the opening of a reply of his
    #: (`echo.ReadBackGuard`), made on the run's first spoken text; None for
    #: a run that is not his, or before it spoke.
    read_back: Any = None
    #: BRIEF 398: the deliverer's verdict on this attempt's held reply
    #: (`directive_echo.Refusal`, None when it may be spoken), the refused
    #: reply itself (for the row, never the wire), and which attempt this is:
    #: 1 for the reply, 2 for the one retry with the directive removed.
    directive_refusal: Any = None
    directive_refused_text: str = ""
    directive_attempt: int = 1
    #: BRIEF 727 (b): this run's reply is the one more request a repeated,
    #: answered question earned (`RunEngine._retry_asked_again`); not checked.
    asked_retried: bool = False
    #: BRIEF 534: set when his voice turn failed before any audio and was
    #: answered anyway -- `retried:<cause>` after the one retry, or
    #: `lost_line:<cause>` when `LOST_LINE` was its reply. The FINAL `runs`
    #: row's `error`; None on every run that did not fail.
    recovered: str | None = None
    #: BRIEF 842 (1): the words he said while Tier A was down, `(label, text)`
    #: oldest first, that this run's requests carry (`engine._held_note`).
    held_words: tuple[tuple[str, str], ...] = ()
    #: BRIEF 849, 849b: the remark hold's line checks REFUSED this run's
    #: written line at its terminal (`RemarkHold.refused`; never the length
    #: bound or an afterthought's drop) -- `reply.lost` `withheld` at `_finalize`.
    withheld: bool = False
    #: BRIEF 657: the latest request's own `completion_tokens` (None until its
    #: usage arrives), whether it ended on its bound, whether the run is in a
    #: private pass's one closing step (`RunEngine._close_pass`), and the
    #: FINAL row's `error` for a pass that reached its bound
    #: (`engine.TOKEN_BOUND_CLOSED` / `TOKEN_BOUND_CUT`).
    request_completion: int | None = None
    request_at_bound: bool = False
    pass_closing: bool = False
    bound_reason: str | None = None
    #: The sampling fields this reply's requests carry, fixed at its first
    #: request (`RunEngine._sampling_for`): the console's setting read then,
    #: over the env default. None until that request.
    sampling_sent: dict[str, Any] | None = None
    #: BRIEF 722: the console's word-list entries this run's requests carry
    #: (`{text, strength}`), read with `sampling_sent`; None when none.
    word_bias_sent: list[dict[str, Any]] | None = None

    @property
    def priority(self) -> int:
        return self.turn.priority
