"""The run engine: one active run per session, one terminal frame per run.

The specification is `docs/rules/brain-core.md` sections 1 and 5, and
`docs/contracts/body-protocol-v1.md` sections 3, 4 and 5. What this module
owes them, in the order the rules state them:

* **States.** `PENDING`, `STREAMING`, and the four terminals (`states.py`).
* **One terminal frame per run.** `_finalize` is the only caller of the
  terminal branch of `_emit`, and it is idempotent through `run.finalized`
  (`engine.py:1430-1434`, `1505-1506`).
* **One emit chokepoint with the generation guard.** Every frame of a run
  leaves through `_emit`. A delta is dropped when the run's generation is
  stale or the run is already terminal; the terminal frame itself is never
  dropped, because "a terminal `run_state` frame is delivery-guaranteed to
  the robot" (`hub.py:102-104`, H4).
* **Abort is authoritative.** `abort` bumps the session generation first,
  then closes the provider stream, then cancels the consumer, then finalizes
  `ABORTED`, then promotes the queued turn (`engine.py:1367-1383`). Deltas
  already in flight carry the old run id, which is what the Pi's own filter
  keys on (invariant 5).
* **Single-flight with a depth-1 queue.** One active run, one queued turn,
  mutated under a short admission lock (`engine.py:14-15`, `321-328`).
* **The 30 s age cap**, at coalesce eligibility and at promotion, and its
  terminal frame with reason `queue-age-cap` (`engine.py:41`, `741`, `1521`).
* **The 120 s watchdog.** REWRITE-PLAN 6.1 as corrected, over extraction D6:
  "The rewrite makes it an inactivity timer, 120 s since the last provider
  event, terminal `ABORTED`, so long turns that are still producing survive."
  Reason `stall-timeout` (`engine.py:846`).
* **Persist, ack, stream, finalize.** `engine.py:1002`: "persist the user turn
  BEFORE acking (store is the log; crash must not lose it)". Finalize order
  from `engine.py:1430-1508`: set terminal, persist the assistant row, close
  the run's `runs` row, free the slot, emit the terminal frame, promote the
  queued turn.
* **Robot overflow** aborts the active run with reason `robot-overflow`
  (`hub.py:114-122`, `engine.py:1385-1389`).
* **Boot reconcile.** "non-terminal runs in the store become `error` at
  startup" (`session.py:439-446`, ops-6).
* **Decode paced to speech**, task 10 Part D, behind `turn.decode_pacing`
  and **off** by default. `paced` asks Tier A for the reply in
  sentence-sized bursts instead of one request, each burst a continuation of
  the text so far, held until the Pi's unspoken text buffer has drained.
  `paced_first_clause` is the same with a short opening burst cut at the
  first clause boundary and burst 2 held until the first audio frame has
  been sent. `first_clause_hold` (task 11 Part F) is not a loop at all: one
  short burst cut at the first clause, decode held until the first audio
  chunk is sent (cap `BRAIN_FIRST_CLAUSE_HOLD_MAX_S`), then exactly one
  continuation to the end.
  Bursts are invisible to every rule above: one ack, the same deltas in the
  same order with the same `seq`, one terminal frame, one run id, one set of
  `runs` rows. `pacing.py` has the mechanism and the knobs.

Task 12 Part B adds **the tool loop**, `_stream` and `_tool_loop`, around all
three of those shapes. `REWRITE-PLAN.md:431-432`: "Tool loop is always
engine-driven (OpenAI-style function calling). Eight iterations max. Tool
errors are results, never exceptions." The registry is injected
(`tools=ToolRegistry(...)`) and defaults to `None`, which is byte for byte
the path above: no `tools` field on any request and no loop. See `_stream`
for the shape, the cap's final tools-free turn, and what a tool call does to
`first_clause_hold`.

Task 11 wires two more things through this module, both injected and both
off by default (`brain/src/brain/app.py` turns them on):

* **the gates** -- `gate=GateStack(...)` and `silence=SilenceHold`, Part B;
* **recall** -- `recall=recall_for_turn` builds the turn's recall block after
  the ack and before the first request, and `embed=embed_turn` writes one
  `embeddings` row after each `turns` row (store contract rule 6), on a
  background task. What recall cost lands on the `ledger` as one `recall` row
  per turn (`_record_recall`).

The three ack shapes of contract ambiguity 2 are all here and all tested:
an admitted turn is acked when it is promoted and drives; a queued turn the
age cap drops gets a terminal `run_state` and **no** ack; a coalesced turn
keeps only the incoming `client_msg_id`, so the earlier one is never acked;
and a gate-dropped turn gets a `user_message_ack` with `run_id: null` and no
terminal at all (contract 4.1, invariant 1).
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import functools
import inspect
import json
import logging
import re
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from typing import Any

from mind.words import strip_emphasis, words_for_him

from .. import speech_onset
from ..body import frames
from ..context import ahead_laps as _ahead_laps
from ..context import canned as _canned
from ..context.assembly import ROOM_SLOT, apply_system_context
from ..context.blocks import carrying, scene_line, views_of
from ..context.emotion_tags import parse_reply, spoken_len
from ..context.history import USER_LABEL, ends_on_promise, head_labels, opens_with_promise
from ..context.recall import DEADLINE_S as RECALL_DEADLINE_S
from ..gateway import (
    GatewayError,
    ReasoningDelta,
    TextDelta,
    ToolCallDelta,
    TurnRequest,
    UsageDelta,
    deferrable,
)
from ..gateway.errors import TIER_NOT_ANSWERING
from ..gateway.pool import HIS_TURN_TAG
from ..row_keys import (
    BECAME_ADMITTED,
    BECAME_DROPPED,
    BECAME_MERGED,
    BECAME_OVERHEARD,
    DROPPED_EMPTY_REASON,
    TOOL_LOOP_CALLS,
    TOOL_LOOP_EVENT,
    TOOL_LOOP_EVENT_KEY,
    TOOL_LOOP_OPENS_WITH_PROMISE,
    TOOL_LOOP_REFUSED_READ_ONLY,
    TOOL_LOOP_RUN_ID,
    TOOL_LOOP_SOURCE,
)
from ..store.read_ahead import write_off_the_loop
from ..tools import ToolContext, ToolResult, error_result, parse_arguments
from ..tools import enrolment as _enrolment
from ..tools.registry import READ_ONLY_TURN_LINE
from . import asked_again as _asked
from . import binder as _binder
from . import directive_echo, why
from . import enrolment_wake as _enrolment_wake
from . import late_context as _late
from . import rows as turn_rows
from . import sampling as _sampling
from . import speculation as _spec
from . import word_bias as _word_bias
from .capture_fate import CAPTURES
from .clock import Clock, LoopClock
from .committed import COMMITS, KEY_UNMATCHED
from .committed import MAX_AGE_S as COMMITS_MAX_AGE_S
from .echo import (
    DEFAULT_HOLD_MS,
    DEFAULT_SIMILARITY,
    JUDGED,
    JUDGED_NONE,
    READ_BACK_EVENT,
    TOOL_RESULT_ALREADY_SAID,
    EchoGuard,
    ReadBackGuard,
    fold_already_said,
    strip_already_said,
)
from .gate import AdmitEveryTurn, Gate, GateDecision, mark_queued
from .gates import RemarkHold, contains_sentinel
from .heard import HEARD
from .pacing import (
    HOLD_RELEASE_AT_CUT,
    HOLD_RELEASE_AUDIO,
    HOLD_RELEASE_CAP,
    HOLD_RELEASE_NO_SESSION,
    HOLD_RELEASE_ONE_REQUEST,
    HOLD_RELEASE_SHORT_CLAUSE,
    PacingConfig,
    SpeechProgress,
    cut_at_first_clause,
    cut_at_first_sentence,
    cut_at_sentence_end,
)
from .played import PLAYED
from .readings import READINGS
from .sampling import TurnSampling
from .states import (
    INNER_LIFE_TRIGGER,
    NOTE_TRIGGERS,
    ROBOT_TURN_SOURCES,
    SOCIAL_TRIGGER,
    SPOKEN_ROBOT_TRIGGERS,
    TIMER_TRIGGER,
    Admission,
    RunState,
)
from .think_filter import (
    THINKING_EVENT,
    THINKING_ROW_MAX_CHARS,
    ThinkFilter,
    filtered_trigger,
    listener_name,
)
from .turn_route import (
    MERGE_MAX_CHARS,
    MERGE_WINDOW_S,
    Route,
    RouteInputs,
    is_empty_final,
    route_final,
)
from .turns import SILENCE_NOT_FOR_ME, Run, Turn, new_run_id

log = logging.getLogger(__name__)


#: `brain/turn/states.py`'s `PRIORITY` key and `mind_loop.presence.TRIGGER`,
#: named here so recognising a presence turn costs no import. A test pins the
#: three together.
PRESENCE_TRIGGER = "presence"


def _presence() -> Any:
    """`brain.mind_loop.presence`, imported on first use.

    Imported lazily and not at the top of this module on purpose. Nothing in
    `brain.mind_loop` reaches `brain.turn` at import time today -- the three
    places that want a `Turn` import it inside the function that builds one --
    but the mind package's `__init__` pulls in the whole ten-job loop, and a
    turn engine that cannot be imported without the inner voice would be a new
    coupling in the wrong direction. This keeps the dependency at the one call
    site that needs it: the wake vocabulary and the pending-wake row.
    """
    from ..mind_loop import presence

    return presence


#: What a model is told when it calls a tool this turn did not carry. Written
#: as a sentence the model can act on rather than a status: the one caller that
#: hits it in practice is the inner-voice proposer, whose whole turn is
#: read-only, and "you are only thinking" is the true and useful thing to say.
NOT_OFFERED = (
    "`{name}` is not available on this turn -- it was not among the tools you "
    "were given. Nothing was done. This is a read-only moment: think, look and "
    "search, but anything that changes the world has to wait for a turn where "
    "somebody asked for it."
)

#: `engine.py:41`, verbatim: a queued turn older than this is not coalesced
#: into and is dropped rather than promoted.
QUEUE_AGE_CAP_S = 30.0
#: BRIEF 969 (e4): at most this many `{kind, key, score}` per leg on the
#: turn's `recall` row.
RECALL_SCORES_MAX = 12
#: `engine.py:42`. The rules mark the value "re-derive" (it mirrors a Pi
#: constant that is being dropped); the rule -- texts joined with " / " and
#: capped -- is verbatim.
COALESCE_MAX_CHARS = 800
COALESCE_JOIN = " / "
#: `docs/rules/brain-core.md` section 1, "Preempt", verbatim: a turn whose
#: priority is higher than the active run's aborts it and re-admits, "bounded
#: to 8 re-admit attempts, then BUSY" (`engine.py:777`, the comment "bounded
#: re-admit after each preempt"). The bound exists because a preempt frees the
#: slot without claiming it: a third turn can win the re-admit race, and this
#: is what stops that from spinning.
PREEMPT_READMIT_ATTEMPTS = 8
#: The `run_state` reason a preempted run's terminal frame carries. It is the
#: string the frozen contract already enumerates -- `body-protocol-v1.md`
#: section 3.1 ("a lower-priority autonomous run is aborted with reason
#: `\"preempt\"` first"), 4.5's observed-values list and invariant 8 -- and the
#: one `docs/rules/brain-core.md:30` carries as verbatim.
PREEMPT_REASON = "preempt"

#: BRIEF 600 (planning's ruling 1): the terminal reason of an inner-life pass
#: whose Tier A drive a reply took (`AmbientAborted` at `abort_deferrable` or
#: at the gateway's door, `AmbientHeld` at the audio hold). The run ends
#: ABORTED with this reason, never ERROR, and writes nothing: no observation
#: row, no assistant row, no `run_aborted` row. The pass is submitted again
#: after the reply (`InnerLife._pass`), and that run writes the observation.
HELD_FOR_REPLY_REASON = "held_for_reply"

#: TASK 48 PART B. The reason a run is aborted BY A CONTINUATION of its own
#: turn. It is the string `_finalize` already special-cases -- "a
#: superseded-merge abort writes no assistant row, its half-reply stub is
#: noise" -- and it is a constant here rather than a literal in two places
#: because a reader and a writer share the key as one constant.
MERGE_REASON = "superseded-merge"

#: What the model is told when the merge cancelled a reply the person had
#: already begun to HEAR. RRRobot renders a cutoff note with how much landed;
#: this brain has no such renderer, so the directive says the one thing that
#: is certainly true and nothing that is not.
MERGE_CUTOFF_DIRECTIVE = (
    "[System: your previous reply was cut off partway through while the "
    "person kept speaking. Their whole utterance is the message above. "
    "Answer it; do not assume the earlier reply was heard in full.]"
)

#: The reason on a queued run a BARGE dropped. Distinct from
#: `queue-age-cap` -- that one is the slot ageing out, this one is the newest
#: utterance winning -- and results 48 Part A section 4 is why they must not
#: share a string: six of twelve barge aborts promoted the queued turn
#: instead, and "promoted" and "aged out" read identically without it.
BARGE_DROP_REASON = "barge-drop-queued"
#: BRIEF 534: AN ERROR ON HIS TURN DOES NOT END IN SILENCE. A voice turn of
#: his that fails before any of its words left the brain is tried once more on
#: the same run (`_stream_his`); a second failure, an engine that is not in a
#: state to take a retry, or a turn whose tool already ran ends in this line,
#: spoken as the run's own reply -- its delta, its `turns` row, its speech
#: outcome, its TTS -- so it is in the one record every speaking route writes.
#: BRIEF 842: the text lives in `context/canned.py` with the other fixed
#: lines, so the history can leave every one of them out.
LOST_LINE = _canned.LOST_LINE
#: The FINAL terminal's reason when the reply is `LOST_LINE`.
LOST_LINE_REASON = "lost-line"
#: BRIEF 842 (1): Tier A KNOWN DOWN -- the gateway's own state
#: (`ModelGateway.engine_down`: a connect refused or timed out, nothing serving
#: on the port, cleared by the next response) -- not one failed call. His turn
#: is answered ONCE per down spell with `OFFLINE_NOTICE`, spoken as the run's
#: reply (`OFFLINE_NOTICE_REASON`, FINAL); each later turn of the same spell
#: ends SILENT with `OFFLINE_ACK` on its row and a glance from the body
#: (`RunEngine.quiet_ack`), nothing spoken. What he said meanwhile is held on
#: the session (`_Session.held`) and rides the late tail of every one of his
#: requests until a reply is delivered (`_held_note`). `LOST_LINE` keeps its
#: meaning: one reply truly lost.
OFFLINE_NOTICE = _canned.OFFLINE_NOTICE
OFFLINE_ACK = _canned.OFFLINE_ACK
OFFLINE_NOTICE_REASON = "offline-notice"
OFFLINE_ACK_REASON = "offline-ack"
#: BRIEF 849: `run.recovered` prefixes of a reply that stood in for one lost
#: (534's line); `retried:` was answered. BRIEF 849b: 842's notice and
#: acknowledgement are the down spell's own behaviour, felt once as the spell.
LOST_RECOVERIES = ("lost_line:",)
#: The held words' size bound (characters, newest kept): a bound on bytes in
#: the request, not a count deciding what is said.
HELD_MAX_CHARS = 2000
#: The late tail's heading over the held words.
HELD_HEADING = ("Said to me while my thinking was offline, which I could not "
                "answer then (oldest first):")
#: The ledger row (`source='gateway'`) naming each attempt's cause and what
#: came of it: `answered`, `line`, or `nothing` (the retry's audio had begun).
RECOVERY_EVENT = "turn_recovery"
#: The priority at or above which a turn is a real user turn and is queued
#: rather than dropped on a collision (`engine.py:743-748`; the table is
#: `states.PRIORITY`, where `voice` and `web` are the only 100s).
USER_PRIORITY = 100

#: REWRITE-PLAN 6.1 as corrected: 120 s **since the last provider event**.
STALL_TIMEOUT_S = 120.0
#: A spoken turn is not a nightly job; this is the interactive budget.
DEFAULT_MAX_TOKENS = 512

#: **Reasoning was ON for the interactive turn** (`chat_template_kwargs.
#: enable_thinking`), on Ryan's word of 2026-09-17: *"Let me try with the 21
#: budget to see how it works."* It is a knob (`BRAIN_THINKING`) and not a
#: constant, because the whole case for it is a quality reading and quality
#: readings are the ones that turn out wrong.
#:
#: **What it is for.** With thinking OFF this model's chat template pre-closes
#: an empty `<think>` block, and a reasoning-first model with its scratchpad
#: shut deliberates in `content` instead -- which the robot then SPEAKS. On
#: 2026-09-17 at 20:37:29.225Z it said 12.88 s of its own deliberation aloud
#: (turn 6316), and the generation was reproduced verbatim off-line from a
#: reconstructed prompt. Measured over three prompt shapes, n=10 each
#: (`docs/results/40-thin-body-app-slice-4.md`, "The sweep"): leak **4/30**
#: with thinking off against **0/30** at this budget, clean-and-tagged
#: **14/30** against **26/30**, plus two stubs and two verbatim echoes under
#: `false` and neither shape at any budget.
#:
#: **Thinking on with no budget is worse than the fault**: 2 of 7 unbudgeted
#: runs spent the whole 512-token reply cap on reasoning and produced ZERO
#: content, 8-25 s of silence or no speech at all. The flag only ships with
#: the budget below, which is why they are one knob's worth of decision and
#: two fields.
#:
#: **BRIEF 516: OFF BY DEFAULT IN CODE.** The live child has run
#: `BRAIN_THINKING=0` since 515's reading (thinking stays off; the template's
#: thinking preamble moves the sealed prefix), so the code's default is the
#: live value: a missing env line cannot turn it on. `BRAIN_THINKING=1` is
#: the way back to the task-40 reading above.
DEFAULT_THINKING = False

#: `thinking_token_budget` on every interactive turn. **Twenty-one.**
#:
#: **The derivation.** vLLM cuts the reasoning at the budget and closes
#: `</think>` *for* the model, so the answer still follows in `content`;
#: `reasoning_tokens = budget - 1` held on every budgeted run (13/13 in the
#: re-verification, and again on every run of the 45-request sweep), so 21
#: buys **20 reasoning tokens**. Tier A's decode rate was measured at
#: **20.83 tok/s** on 2026-09-17 (p50 over six unbudgeted thinking runs,
#: range 20.72-21.18, spread 2.2 %), so 20 tokens is **~0.96 s** of thinking
#: -- Ryan's *"1 s or something to that effect"*, almost exactly. The wall
#: clock agrees independently of the usage counters: time to first SPOKEN
#: word went 454 ms -> 1,513 ms median over three prompts at n=10 each, i.e.
#: **+1.06 s**, and the slope across budgets 8/21/48/96 recovers 20.5 tok/s.
#: Other translations, if this is ever retuned: 0.5 s ~ 10, 1.5 s ~ 31,
#: 2.0 s ~ 42, 5.0 s ~ 104.
#:
#: **What it does NOT do.** It does not make the leak impossible, and the
#: earlier claim that it does is struck. At budget 32 one run had its
#: reasoning cut mid-sentence and carried on deliberating in `content` for
#: 1,603 characters. 1/45 across all budgets, 0/30 at 21. **The budget
#: suppresses the leak; it does not preclude it**, and the case for it rests
#: on the tagging and the absent stubs and echoes rather than on the leak
#: count, which 0/30 only bounds at roughly under 10 %.
#:
#: **It rides `DEFAULT_THINKING`**: with thinking off there is no reasoning to
#: bound and the gateway omits the field (`gateway._body`).
#: `BRAIN_THINKING_BUDGET`. All of the above is
#: `docs/results/40-thin-body-app-slice-4.md`, "The thinking probe", "One
#: second is thinking_token_budget 21" and "The sweep".
DEFAULT_THINKING_BUDGET = 21

#: `REWRITE-PLAN.md:431-432`: "Tool loop is always engine-driven (OpenAI-style
#: function calling). Eight iterations max. Tool errors are results, never
#: exceptions." RRRobot carries the same number as two independent literals
#: (`engine.py:43` and `cortex_resident.py:25`), neither derived and neither
#: followed by the plan's final tools-free turn -- `docs/rules/archive/tools-rrrobot-2026-09-06.md`
#: T2. One constant, one loop, and the cap ends in that final turn here.
MAX_TOOL_ITERATIONS = 8

#: BRIEF 617: the variable that overrides `MAX_TOOL_ITERATIONS`.
TOOL_ITERATIONS_ENV = "BRAIN_TOOL_MAX_ITERATIONS"

#: **BRIEF 621 (decision 230, his figure: "It becomes 16."): A PRIVATE PASS
#: HAS ITS OWN LOOP BOUND.** A run whose turn is an inner-life or research
#: pass (`Turn.pass_kind`, set by `InnerLife.turn` alone) stops at this many
#: tool iterations; every other run -- his voice turn first -- stops at
#: `max_tool_iterations` (`MAX_TOOL_ITERATIONS`, 8), which this does not move.
#: 610 counted 141 of 314 research passes at the shared 8; 258's 10 for a
#: quiet-room pass was silently undercut by it. It is still a loop's SAFETY
#: bound, not a quota: a pass that reaches it is told no lookup is possible
#: and concludes from what it has (`PASS_NO_LOOKUP`, 610).
#:
#: **THE ENV OVERRIDE (617) IS THE VOICE BOUND'S, NOT THIS.**
#: `BRAIN_TOOL_MAX_ITERATIONS` still sets `max_tool_iterations` for every
#: non-pass run; the pass bound is this one constant, with no variable of its
#: own (no new knob, and nothing lands switched off: decision 220). The
#: research frame states it from the running engine's
#: `max_pass_tool_iterations` (`inner_life.research_calls`), so the figure the
#: model is told is the bound its run keeps (613's walk).
MAX_PASS_TOOL_ITERATIONS = 16

#: **BRIEF 657: A PRIVATE THOUGHT IS NOT CUT OFF MID-LINE.** A private pass
#: (`Turn.pass_kind`) writes its reasoning first and the lines it wants kept
#: last (Ryan, 2026-11-27 02:01Z: "shouldn't the reasoning go first?"), and
#: at the voice turn's 512-token bound 22 of 97 passes in 24 h (22.7%) ended
#: inside it, losing the kept lines. A pass request is bounded at this many
#: output tokens instead (the planning session's figure, twice the old one);
#: a voice turn keeps `max_tokens`. A pass request that still ends AT it is
#: given ONE closing step (`_close_pass`, 645's late-answer shape): its own
#: text, `PASS_CLOSE_NOW`, and `PASS_CLOSING_TOKENS` of room. Both requests
#: are the pass's own deferrable drive, so a voice turn aborts either at once
#: (decision 216); nothing a reply waits on is added, and no switch (220).
PASS_MAX_TOKENS = 1024
PASS_CLOSING_TOKENS = 160
PASS_CLOSE_NOW = (
    "[system] That is the end of your room for this pass, and your last line was "
    "cut off. Finish with your kept lines now: write each line you want kept, "
    "whole and on its own line, the cut one again if you want it, and your THOUGHT "
    "line last. Reason no further and call no tool.")
#: The FINAL row's `runs.error` for a pass that reached its bound (657 (3):
#: runs carry no finish reason, so the reason is said where 534's is): its
#: closing step ended inside its own bound, or that step was cut too.
TOKEN_BOUND_CLOSED = "token_bound:closed"
TOKEN_BOUND_CUT = "token_bound:cut"


def tool_iterations(env: Mapping[str, str] | None = None) -> int:
    """The tool loop's bound as the brain resolves it: `BRAIN_TOOL_MAX_ITERATIONS`,
    or `MAX_TOOL_ITERATIONS` when unset; never below 0 (0 sends no tools).

    **ONE ACCESSOR, BOTH SIDES** (brief 617). `app.Config.from_env` builds the
    engine's `max_tool_iterations` from it, and the inner life's research frame
    states it (`inner_life.research_calls`, which reads the running engine's
    attribute first and this only when there is no engine), so setting the
    variable cannot leave the frame stating the default. `env` is the mapping
    the caller resolved; None is the process environment.
    """
    import os

    get = (os.environ if env is None else env).get
    return max(0, int(get(TOOL_ITERATIONS_ENV, str(MAX_TOOL_ITERATIONS))))

#: What the model is told when its own tool call arrived truncated (task 12
#: Part E turn 6, run `r47c30d30532b`). It is deliberately not the registry's
#: `arguments are not JSON (...)`: the model did not write bad arguments, it
#: was cut off mid-write, and "say it again" is the only recovery.
TRUNCATED_CALL = (
    "the {name} call was cut off before its arguments were complete "
    "({detail}), so nothing ran -- ask for it again"
)

#: **TASK 290 STEP 3: THE CAP IS SPENT AND THE MODEL IS TOLD SO.**
#:
#: On 2026-10-26 the robot spent all eight calls failing to play music and
#: its reply ended "It won't take the browse path either. One more." There
#: was no ninth call: `_tool_loop` silently offered no tools on the final
#: pass, the model answered with what it had, and Ryan was left waiting for
#: a try that could not happen (results 290 section 1.5, ledger 3127492,
#: `cap_hit: true`, `final_no_tools: true`). The loop's shape was right --
#: it asks once more rather than stopping mid-air, which is what RRRobot
#: never did -- but "no `tools` field" is not a sentence, and a model that
#: cannot see the cap writes a promise it cannot keep.
#:
#: So the final pass carries one message saying the budget is gone. It is a
#: `user`-role turn, not a system one: it lands after the `tool` results, it
#: is the shape every chat template on this box already handles, and 102's
#: directive path is not the place for a per-turn fact. It says what to do
#: -- finish, and say plainly what did not get done -- because "no tools
#: left" without that reads as permission to narrate one.
TOOL_CAP_SPENT = (
    "[system] You have used all {max_iterations} tool calls for this turn and "
    "cannot make another one. Finish your reply now with what you already "
    "have, and if you were part-way through something, say plainly that it "
    "did not finish rather than promising another try."
)

#: **BRIEF 554: A TOOL CALL ON A TURN THAT OFFERED NO TOOLS STILL ENDS IN A
#: REPLY.** gx10-1's `brain.log` carried the `_consume` warning below 19 times
#: (the latest run `r226f57107ff4`, 2026-11-18T16:05:26Z, `web_fetch`): the
#: model answered a request with no `tools` field -- the tool loop's final
#: tools-free turn, or an empty registry -- with a call. The call was dropped
#: and that pass's terminal was the run's, so the reply was whatever had been
#: said around the call, and a pass that was only the call ended SILENT.
#:
#: Now such a pass earns ONE more tools-free step (`_answer_without_tools`),
#: its last message this one-line notice; a call there too, or nothing said
#: at all, ends the turn in `LOOKUP_UNFINISHED_LINE`, spoken as the run's own
#: delta. Once per run, from the run's own state: nothing counts across turns.
NO_MORE_LOOKUPS = (
    "[system] No more lookups are available on this turn. Answer now from "
    "what you already have."
)
#: The plain line a second tools-free call ends in (brief 554).
LOOKUP_UNFINISHED_LINE = "Sorry, I couldn't finish looking that up."
#: BRIEF 645, planning's ruling (bench search 25 and 36): a turn whose early
#: lookup was in flight never ends silent or at its placeholder. The one more
#: step's instruction; `LOOKUP_UNFINISHED_LINE` if that says nothing either.
LATE_ANSWER_NOW = (
    "[system] The lookups for this turn are done. Answer him now, in a sentence "
    "or two, from what you have. Call no tool, do not say you are checking, and "
    "do not mention the lookup itself.")
#: The FINAL terminal's reason when the reply ends in that line.
LOOKUP_UNFINISHED_REASON = "lookup-unfinished"
#: **BRIEF 670 (1): A PROMISE WITH NOTHING BEHIND IT IS CONTINUED.** 669's
#: bench: a reply ended "Let me pull it up properly. One sec." with no lookup
#: made and none in flight, and nothing caught it (`opens_with_promise` was
#: only counted; 645's rule covers only a lookup that is out). A run of his
#: whose pass ends on the promise detector's yes, with no call made and none
#: in flight, is extended ONCE on the tool lap's seam with this line (the
#: tools still offered); his onset cancels it (`RunEngine.on_onset`), and what
#: was already spoken stands.
PROMISE_DO_IT_NOW = (
    "[system] You said you would do that, and no call was made. Do it now with "
    "the tool, or say plainly, in a sentence, that you will not.")
#: BRIEF 670 (planning's ruling a): A CALL IS NEVER FOLLOWED BY SILENCE. The
#: after-bench: two forget asks called `forget_fact`, it returned, and the pass
#: after said nothing audible, so the run ended SILENT and he never heard that
#: it was done. A run of his that made calls and whose terminal pass said
#: nothing gets ONE tools-free step with this line (645's step, by another
#: door: `_late_answer` takes only a run whose lookup was out).
AFTER_CALLS_ANSWER_NOW = (
    "[system] Your calls for this turn are done. Tell him now, in a sentence, "
    "what you did, or that it did not work. Call no tool.")
#: Its ledger event: the step ran, and whether it then said something.
AFTER_CALLS_EVENT = "after_calls_answered"
#: **BRIEF 676: A TURN OF HIS NEVER ENDS IN SILENCE.** 670's step, by the
#: other door: a run of his that made NO call and spoke nothing -- every pass
#: filtered as reasoning by 515's filter, empty, or tags only -- when no gate
#: ruled the silence (be quiet, overheard, refused, cancelled, spoken over).
#: The cause, read off gx10-1 (14 days, 7,934 turn streams, `reasoning_tokens`
#: 0 on every one): every turn request carries `enable_thinking: false`
#: (`BRAIN_THINKING=0`, 516), so Tier A's template pre-closes an empty
#: `<think></think>` and vLLM's `qwen3` parser, told thinking is off, hands
#: the whole output to `content`; a reasoning-first model then deliberates
#: in the reply text, untagged, and on four of his turns stopped there. The
#: step hands that deliberation back on the assistant message's `reasoning`
#: field, which the template renders inside `<think>`, so it is read as
#: thought already done and not done again (`_answer_now`).
SILENT_ANSWER_NOW = (
    "[system] Nothing you wrote reached him: he has heard no reply. Answer him "
    "now, out loud, in a sentence. Call no tool, and do not think it through "
    "again.")
#: Its ledger event, one per step: why it ran and whether it then spoke.
SILENT_ANSWERED_EVENT = "silent_answered"
SILENT_CAUSE_REASONING = "reasoning"
SILENT_CAUSE_TAGS = "tags_only"
SILENT_CAUSE_EMPTY = "empty"
#: BRIEF 692: the reply was his own line read back (`echo.ReadBackGuard`).
SILENT_CAUSE_READ_BACK = "read_back"
#: **BRIEF 790 (3): A REPLY MAY NOT CLAIM A WRITE IT DID NOT MAKE.** Live
#: 12-04 17:52:03Z: he said "I'd remove that", the reply was "On it." with no
#: call (`tool_loop.calls` 0) and it was spoken; nothing was removed. A turn
#: of his that asks a removal (`asks_removal`) is held to its terminal
#: (`_ClaimHold`); a pass that ends saying it is done or under way
#: (`claims_write`) with no write tool run is NOT spoken and is re-asked once
#: on the tool lap's seam, the tools offered -- the class of 733's failure
#: text, held and re-asked once.
CLAIM_DO_IT_NOW = (
    "[system] You told him it is done or being done, and nothing was written: "
    "no tool ran, and your line was not spoken. Take it back now with the tool "
    "(forget_fact, by the key you were shown), or tell him plainly, in a "
    "sentence, that you have not done it.")
#: His words ask a removal (a fact, a page line, a question of its own).
_ASKS_REMOVAL = re.compile(
    r"\b(?:remov\w*|forg[eo]t\w*|delet\w*|eras\w*|get rid of|scrap\w*|"
    r"take (?:it|that|this|those) (?:off|back|out)|take back|"
    r"(?:that'?s|that is|it'?s|it is) (?:wrong|not true|not right)|isn'?t true)\b",
    re.IGNORECASE)
#: A sentence that says the act is done or under way.
_CLAIMS_WRITE = re.compile(
    r"^\W*(?:okay,?\s+|ok,?\s+|sure,?\s+|alright,?\s+|right,?\s+|done[,.!]?\s+)?"
    r"(?:on it|done|gone|got it|will do|sure thing|"
    r"consider it (?:done|gone|forgotten|removed|dropped|not mentioned\w*)|"
    r"(?:it'?s|that'?s|it is|that is) (?:gone|done|off|removed|forgotten|deleted|dropped)|"
    r"(?:i'?ve|i have|i) (?:removed|forgotten|forgot|deleted|dropped|erased|scrapped|"
    r"taken (?:it|that) (?:off|back|out)|took (?:it|that) (?:off|back|out))|"
    r"(?:i'?m|i am) (?:removing|forgetting|deleting|dropping|"
    r"taking (?:it|that) (?:off|back|out))|removed|forgotten|deleted)\b",
    re.IGNORECASE)
_CLAIM_SENTENCE = re.compile(r"(?<=[.!?\u2026])\s+")


def asks_removal(text: str | None) -> bool:
    """BRIEF 790 (3): do his words ask a removal? Pure."""
    return bool(text) and bool(_ASKS_REMOVAL.search(str(text)))


def claims_write(text: str | None) -> bool:
    """BRIEF 790 (3): does any sentence of the reply say the removal is done
    or under way? Tags peeled. Pure."""
    plain = re.sub(r"\[[^\]\n]*\]", " ", str(text or ""))
    return any(_CLAIMS_WRITE.match(s.strip()) for s in _CLAIM_SENTENCE.split(plain)
               if s.strip())


#: Its own ledger event, one per continuation, with how it ended.
PROMISE_EVENT = "promise_continued"
PROMISE_CALLED = "called"
PROMISE_NO_CALL = "no_call"
PROMISE_ABORTED = "aborted"
#: The abort reason of a continuation his onset cancelled.
ONSET_CANCEL_REASON = "onset-cancelled-continuation"
#: Which tools-free request a dropped call arrived on: the warning's `cause=`
#: and `Run.tools_free_cause`. The cap's final turn, a turn whose registry
#: rendered no specs, and 554's one more step.
TOOLS_FREE_FINAL = "final_tools_free_turn"
TOOLS_FREE_EMPTY = "empty_registry"
TOOLS_FREE_LAST_STEP = "no_more_lookups_step"

#: **BRIEF 610: A THINKING PASS THAT REACHES FOR A TOOL IT WAS NOT GIVEN.**
#: gx10-1's `brain.log` carried the `_consume` warning 26 times on 23 runs
#: since 11-17, every one an inner-life pass at its eighth tool iteration: the
#: final tools-free turn told it, in a voice turn's words, to "finish your
#: reply", it asked for one more lookup, and on the three passes that asked
#: again on 554's step the observation ended in `LOOKUP_UNFINISHED_LINE` with
#: no line of the grammar (`r325aacd6f816`, 2026-11-23T21:52:30Z). A private
#: pass (`Turn.pass_kind`) is told this instead, on its tools-free turns
#: only: the message after the last result, never the head or the tool list
#: (decision 70). A call that still arrives ends the pass in the prose it
#: gave, or in nothing: nobody hears it, so no line is spoken into it.
PASS_NO_LOOKUP = (
    "[system] No lookup is possible now: no tool will run on this pass, "
    "whatever you call. Conclude from what you already have and write your "
    "lines."
)

#: Task 10 Part D: the longest the paced path sleeps in one go while the
#: unspoken buffer drains. The wait is re-computed from `SpeechProgress` after
#: every nap, so this is only how coarse the re-check is, and it is also the
#: interval at which the stall watchdog is re-armed across a wait.
PACING_POLL_S = 0.25

#: `docs/contracts/store.md`: the `writer` on every row this module writes.
WRITER = "brain.turn"

Broadcast = Callable[[str, dict[str, Any]], None]



#: BRIEF 596: the tools whose call is a request to gx10-2's Tier B (the
#: camera's describe), the GPU the TTS shares. On an inner-life pass such a
#: call does not START while a reply is spoken or a voice turn of his is in
#: flight (`RunEngine._wait_to_start`); on any other turn it is the turn's own
#: path and is never held.
TIER_B_TOOLS: frozenset[str] = frozenset({"camera"})

#: BRIEF 598: the runs whose reply is certain from the moment they start, and
#: so raise the reply hold (`RunEngine._reply_coming`): his voice and web turns
#: and the robot's turns spoken on his session. The inner life's own pass is
#: not here (it is private, and its look waits on this hold).
REPLY_TRIGGERS: frozenset[str] = frozenset(
    {*speech_onset.VOICE_TRIGGERS, *SPOKEN_ROBOT_TRIGGERS})


def _turn_source(turn: Any) -> str | None:
    """The `turns.source` for one turn: a person's channel, one of the robot's
    four internal paths, or nothing.

    TASK 137 E2. One function, so the readers that care -- `context/history.py`'s
    renderer, `mind_loop/deliver.py`'s grounding block and the console -- are
    reading a value with one definition.

    A ROBOT-WRITTEN ROW IS THE ROBOT'S OWN IMPULSE standing where a person's turn
    goes, and `source` is the only column that can say so: `role` cannot change
    without breaking the user/assistant pairing every history reader is built on,
    and `via` names the channel a person arrived on, which on these is nobody.

    **TASK 163 MADE THIS CLAIM TRUE.** It said "the only column that can say so"
    while naming ONE of the four paths that write such a row: `presence`,
    `iv_proposal` and `iv_proposal_deliver` all returned NULL -- and NULL is also
    what a person on an unrecognised channel gets, so three internal classes read
    identically to "somebody we do not recognise" for every reader listed above.
    442 such rows between 2026-09-06T23:34:29Z and 2026-10-13T15:25:45Z (gx10-1,
    measured without reading text), 4 on the last day against 64 voice turns. No
    test caught it because a classifier whose docstring states it is total was
    tested against the path somebody remembered.

    **THE 442 HISTORICAL NULLs STAY NULL.** The trigger is not on the row, so
    relabelling them would be a guess dressed as a backfill. A reader that wants
    them treats NULL as "an internal path written before task 163".
    """
    #: TASK 163: the table, not an `if` per path. Every trigger that writes a
    #: `role='user'` row the ROBOT produced is a key of `ROBOT_TURN_SOURCES`,
    #: so this function is now TOTAL over the robot's paths and the docstring
    #: above is true. A trigger absent from the table falls through to the
    #: `via` test and reads NULL, which is what an internal path we have not
    #: named should look like -- visible, not folded into an existing name.
    internal = ROBOT_TURN_SOURCES.get(getattr(turn, "trigger", None))
    if internal is not None:
        return internal
    via = getattr(turn, "via", None)
    return via if via in ("voice", "web") else None


class _AudioWaiter:
    """`first_clause_hold` + `RELEASE_EVENT`: the hold's first-audio wake-up.

    Registered with the speaker ONCE for the whole wait and armed per sleep,
    so the speaker's list does not grow a callback per poll and the engine
    keeps one object to discard in the wait's `finally`.

    `wake` is what `SpeechProgress` calls, from whichever task marked the
    audio. It does the least a callback can do -- hand the loop a
    `call_soon_threadsafe` -- because `note_first_audio_sent` is on the path
    that sends the first PCM frame and nothing on that path may block. The
    loop is captured at construction rather than looked up in `wake`, since
    `wake` may not run on it.
    """

    __slots__ = ("_fire", "_fired", "_loop")

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self._fire: Callable[[], None] | None = None
        self._fired = False

    def arm(self, fire: Callable[[], None] | None) -> None:
        """Point the wake-up at this sleep's `fire`, or at nothing.

        A wake that arrived while nothing was armed -- the mark landing in the
        window between the loop's `first_audio_sent` check and its next sleep
        -- is LATCHED and spent here. The speaker calls its waiters once and
        drops them, so without the latch that turn would silently fall back to
        polling, which is the bug this knob exists to remove.
        """
        self._fire = fire
        if fire is not None and self._fired:
            self._dispatch(fire)

    def wake(self) -> None:
        self._fired = True
        fire = self._fire
        if fire is not None:
            self._dispatch(fire)

    def _dispatch(self, fire: Callable[[], None]) -> None:
        try:
            self._loop.call_soon_threadsafe(fire)
        except RuntimeError:
            # The loop is closed: the turn is over and the sleep with it.
            pass


#: D-E2's re-say guard, and task 360's similarity judgement on the post-tool
#: continuation, live in `turn/echo.py` (the history and the rule are there).
_EchoGuard = EchoGuard


def _noop_broadcast(session_id: str, frame: dict[str, Any]) -> None:
    """The default sink: a brain with no body attached still runs."""


@dataclasses.dataclass
class _Session:
    """One conversation's single-flight state (`engine.py:321-328`)."""

    session_id: str
    generation: int = 0
    active: Run | None = None
    queued: Turn | None = None
    queued_run_id: str | None = None
    #: The gate stack's decision for the turn in the queue slot, carried from
    #: `submit` to `_promote_locked` so the promoted run's `runs.gate` is the
    #: trace the gates actually wrote (task 11 addendum). `None` is an empty
    #: slot, or a turn that was queued before this field existed.
    queued_decision: GateDecision | None = None
    task: asyncio.Task[None] | None = None
    stream: Any = None
    turn_seq: int = 0
    #: BRIEF 535: timers held while a reply of his (or another timer) speaks,
    #: oldest first, each with its gate decision. Never merged, coalesced or
    #: dropped BUSY: `_promote_locked` starts the first the moment the slot
    #: frees.
    timers: list[tuple[Turn, GateDecision]] = dataclasses.field(default_factory=list)
    #: BRIEF 842 (1): the gateway's down spell (`ModelGateway.engine_down`'s
    #: number) this session was told of with `OFFLINE_NOTICE`, or None.
    offline_told: int | None = None
    #: BRIEF 842 (1): his words while Tier A was down, `(label, text)` oldest
    #: first, carried by his requests until a reply is delivered.
    held: list[tuple[str, str]] = dataclasses.field(default_factory=list)


def _run_row_error(run: Run, state: RunState) -> str | None:
    """`runs.error`: the error's text on ERROR, and BRIEF 530's cause on
    ABORTED (`why.abort_cause`: `barge_in`, `superseded:voice`), so the
    turns-to-runs join reads why his turn ended without the ledger. Module
    level, because `_append_run_row` is also called unbound with a shim."""
    if state is RunState.ERROR:
        return run.error
    if run.recovered is not None and state in (RunState.FINAL, RunState.SILENT):
        # BRIEF 534: `retried:<cause>` or `lost_line:<cause>`, so the row of a
        # turn that was answered after a failure still names the failure.
        return run.recovered
    if run.bound_reason is not None and state in (RunState.FINAL, RunState.SILENT):
        # BRIEF 657 (3): a private pass that reached its token bound.
        return run.bound_reason
    if state is RunState.ABORTED:
        return why.abort_cause(run.reason, origin=run.abort_origin,
                               by_trigger=run.aborted_by_trigger)
    return None



def _seen_n_present(seen: Any) -> int:
    """The gate's `n_present` for this turn, AS THE GATE READ IT. Brief 671 (3).

    It was `int(getattr(seen, "n_present", 1) or 1)`, and `or 1` turned an
    empty room's 0 into 1: at 02:20:56Z on 2026-11-28 the gate row's floor
    detail and every `turn_null_run` row said 0 and the `turn_admitted` row
    said 1. The 1 is the blind fallback for NO reading (`gates.n_present_from`
    returns 1 when blind already); a reading of 0 is a reading. The merge
    route compares `<= 1`, so 0 and 1 route alike there.
    """
    value = getattr(seen, "n_present", None)
    if isinstance(value, bool) or not isinstance(value, int):
        return 1
    return value

class RunEngine:
    """The turn state machine. One instance per brain process."""

    #: BRIEF 942 (b1): told the ids `_mark_superseded` marked, so the warm
    #: turn matrix drops their vectors (`TurnMatrix.drop`, set by the app).
    #: Never raises into the turn.
    on_superseded: Callable[[list[int]], Any] | None = None

    def __init__(
        self,
        *,
        store: Any,
        gateway: Any,
        assembler: Any = None,
        broadcast: Broadcast | None = None,
        gate: Gate | None = None,
        clock: Clock | None = None,
        tier: str = "a",
        priority: int = 0,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        thinking: bool = DEFAULT_THINKING,
        thinking_budget: int = DEFAULT_THINKING_BUDGET,
        deadline_s: float | None = None,
        stall_timeout_s: float = STALL_TIMEOUT_S,
        queue_age_cap_s: float = QUEUE_AGE_CAP_S,
        coalesce_max_chars: int = COALESCE_MAX_CHARS,
        # TASK 48 PART B. Both UNSOURCED -- carried from the old app, no
        # derivation exists (`turn_route.MERGE_WINDOW_S`). Settable here
        # BECAUSE they are unsourced: results 48 Part A section 5's coverage
        # table is the only sizing evidence and Ryan reads it, so the number
        # has to be changeable without a code edit.
        merge_window_s: float = MERGE_WINDOW_S,
        merge_max_chars: int = MERGE_MAX_CHARS,
        writer: str = WRITER,
        pacing: PacingConfig | None = None,
        speech_progress: Callable[[str], SpeechProgress | None] | None = None,
        silence: Callable[[], Any] | None = None,
        #: TASK 219 STEP 2: the REMARK run's hold (`gates.RemarkHold`), which
        #: holds every delta to the terminal. A separate factory and not a flag
        #: on `silence`, because the predicate it carries is
        #: `brain.social.l4.speakable` and this module cannot import it: `app.py`
        #: builds both and hands them over. `None` is today's behaviour.
        remark_silence: Callable[[], Any] | None = None,
        recall: Callable[..., Any] | None = None,
        recall_deadline_s: float = RECALL_DEADLINE_S,
        embed: Callable[..., Any] | None = None,
        tools: Any = None,
        max_tool_iterations: int = MAX_TOOL_ITERATIONS,
        echo_similarity: float = DEFAULT_SIMILARITY,
        echo_hold_ms: float = DEFAULT_HOLD_MS,
        face_binder: Any = None,
        # TASK 73 PART A.2. One `turn_request` ledger row per request this
        # engine sends, carrying enough to rebuild that request's body
        # exactly (`turn/rows.py:build_turn_request_row`). ON by default,
        # because the thing it ends -- "the request bodies were never
        # recorded", so a failing turn can only be RECONSTRUCTED -- is a
        # permanent cost and the row is one `INSERT` on a path that already
        # takes the store lock mid-stream (`_append_run_row` on the first
        # delta). The knob is here so an operator can take it off without an
        # edit if a turn is ever seen to wait on it.
        record_requests: bool = True,
        # TASK 94 A.1. The voice turn's sampling parameters, from
        # `BRAIN_TURN_*`. `None` here builds `TurnSampling()`, every field of
        # which is None, which sends nothing and leaves the request body
        # byte-for-byte what it was before task 94. See `turn/sampling.py` for
        # why the turn sends nothing today and what the card recommends.
        sampling: TurnSampling | None = None,
    ) -> None:
        self.store = store
        self.gateway = gateway
        self.assembler = assembler
        self.broadcast: Broadcast = broadcast or _noop_broadcast
        self.gate: Gate = gate or AdmitEveryTurn()
        self.clock: Clock = clock or LoopClock()
        self.tier = tier
        self.priority = priority
        self.max_tokens = max_tokens
        #: BRIEF 600 (planning's ruling 2(ii)): each session's last request's
        #: prompt tokens (the engine's own usage), and the hook a run awaits
        #: before its first request: the brain's `await_history`, which waits
        #: only for a history fold at the context's hard edge.
        self.last_prompt_tokens: dict[str, int] = {}
        self.history_gate: Any = None
        #: BRIEF 628: the reply's last token hands the finished exchange (his
        #: turn and the robot's reply) to the brain's appraisal of how it
        #: landed (`mind_loop.exchange_appraisal.ExchangeAppraiser.exchange`).
        #: Synchronous and non-blocking; None in a brain without a mind.
        self.exchange_done: Any = None
        #: BRIEF 645: the early judgement, the lookups and their holding place
        #: (`turn.late_context.LateContext`), wired by `brain.app`; None runs
        #: every turn as before.
        self.late_context: Any = None
        #: BRIEF 750: `utterance_heard(session_id=, turn_id=)` after an
        #: overheard row is stored (the follower's note); None: nobody.
        self.utterance_heard: Any = None
        #: BRIEF 646: the afterthought check (`turn.afterthought.Afterthought`),
        #: wired by `brain.app`: started from `exchange_done`, stopped here when
        #: another reply becomes certain (`_reply_coming`). None: no check.
        self.afterthought: Any = None
        #: BRIEF 727 (b): the check of a reply's opening question against the
        #: questions he has answered (`turn.asked_again.Checker`), wired by
        #: `brain.app`; None: no reply is checked.
        self.asked_again: Any = None
        #: BRIEF 842 (1): `quiet_ack(run)`, the body's glance for a turn of his
        #: answered without speech while Tier A is down; wired by `brain.app`
        #: (the gaze relay). None: no glance. Never raises into the turn.
        self.quiet_ack: Any = None
        #: BRIEF 727 (b): each run's guard over its opening, by run id.
        self._asked_guards: dict[str, Any] = {}
        #: BRIEF 670: the runs whose continuation his onset may cancel (a
        #: promise's, or an undone act's follow-up), by run id.
        self._continuing: set[str] = set()
        #: On every request this engine makes, continuous, burst and the
        #: tool loop's continuation alike. They must agree: `enable_thinking`
        #: adds a +38-token preamble at the HEAD of the system message
        #: (measured 2026-09-17), so a
        #: burst that thought differently from its own first request would
        #: share nothing with it in the prefix cache.
        self.thinking = thinking
        self.thinking_budget = thinking_budget
        #: TASK 94 A.1. Both request constructions splat
        #: `as_request_kwargs()`, which is EMPTY unless a knob is set: the
        #: burst and the first request must sample identically or the
        #: continuation is not the same decode as the opening it continues,
        #: the same argument `thinking` above is pinned by.
        self.sampling = sampling or TurnSampling()
        #: THE CONSOLE'S SETTING for the voice reply (`turn/sampling.py`,
        #: `CONSOLE_KNOBS`): `{field: value}` of the fields set in the
        #: `knobs` table, installed at the console's mount from the stored
        #: rows and replaced WHOLE by `PUT /api/turn/sampling` after its
        #: store write -- never mutated, so a request reads one instant's
        #: setting. Read at request time by `_sampling_for`, over the env
        #: default above. Empty: the env default alone, as before.
        self.console_sampling: Mapping[str, Any] = {}
        #: BRIEF 722: THE CONSOLE'S WORD LIST, compiled
        #: (`word_bias.compile_groups`: `{group: {logit_bias, bad_words,
        #: entries}}`), installed at the console's mount from the stored row
        #: and replaced WHOLE by `PUT /api/turn/word_bias`. Read with the
        #: sampling at a run's first request (`_sampling_for`); empty sends
        #: nothing.
        self.word_bias: Mapping[str, Any] = {}
        self.deadline_s = deadline_s
        self.stall_timeout_s = stall_timeout_s
        self.queue_age_cap_s = queue_age_cap_s
        self.coalesce_max_chars = coalesce_max_chars
        self.record_requests = bool(record_requests)
        #: BRIEF 724 (2): the `prompt_text` shas this process stored or found,
        #: and the sessions whose prompt text is kept at all (the live one).
        self._prompt_texts: set[str] = set()
        self.replay_sessions: frozenset[str] = turn_rows.REPLAY_SESSIONS
        self.merge_window_s = merge_window_s
        self.merge_max_chars = merge_max_chars
        self.writer = writer
        #: BRIEF 429: `role='user'` rows written per robot `turns.source`, this
        #: process (`_persist_user_turn`, counted after the append). Read by
        #: `/health.mind.inner_life.rows_sourced`.
        self.rows_sourced: dict[str, int] = {}
        #: Task 10 Part D, `turn.decode_pacing`. Default `off`, and `off` is
        #: the continuous path this module has always taken, unchanged.
        self.pacing = pacing or PacingConfig()
        #: `session_id -> SpeechProgress | None`. `None` here, or `None` back
        #: for a session, means no speaker is attached and `paced` degrades to
        #: continuous (`pacing.py`, "Degrading to continuous").
        self.speech_progress = speech_progress
        #: Task 11 Part B.4, the head-hold classifier, one per live run
        #: (`gates.SilenceHold`). `None` -- the default -- is the slice-1
        #: behaviour: every delta is emitted as it arrives and `SILENT` is
        #: still the zero-delta terminal, only now nothing can produce it but
        #: an empty reply.
        self.silence = silence
        self.remark_silence = remark_silence
        #: Task 11 Part C, wired here by `brain.app`. `recall` is the awaited
        #: hook that produces this turn's recall block --
        #: `brain.context.recall.recall_for_turn(store, text, deadline_s=...,
        #: gateway=...)` -- and `embed` is the write side,
        #: `embed_turn(store, gateway, turn_id, text)`, called after each
        #: `turns` row (store contract rule 6). Both default to `None`, which
        #: is the slice-1 path byte for byte: no recall block, no vectors.
        #: They are injected rather than imported so a test can drive the real
        #: functions over a real store without the engine reaching for a
        #: gateway that may not have an embedder.
        self.recall = recall
        self.recall_deadline_s = recall_deadline_s
        self.embed = embed
        #: Task 12 Part B: `brain.tools.ToolRegistry`, or `None` for a brain
        #: with no tools at all. `None` and an EMPTY registry are the same
        #: thing on the wire -- `specs()` renders `None`, the request carries
        #: no `tools` field -- and the difference is only that an empty
        #: registry can gain a family while the brain runs, which is what the
        #: integration probes do (`REWRITE-PLAN.md:494-496`).
        self.tools = tools
        self.max_tool_iterations = max(0, int(max_tool_iterations))
        #: BRIEF 621: a private pass's own bound (`iteration_bound`).
        self.max_pass_tool_iterations = MAX_PASS_TOOL_ITERATIONS
        #: BRIEF 657: a private pass's own token bound (`token_bound`).
        self.max_pass_tokens = PASS_MAX_TOKENS
        #: TASK 360: the post-tool re-say guard's two knobs
        #: (`BRAIN_ECHO_GUARD_SIMILARITY`, `BRAIN_ECHO_GUARD_HOLD_MS`) and its
        #: per-process record for `/health.turn.echo_guard`.
        self.echo_similarity = float(echo_similarity)
        self.echo_hold_ms = max(0.0, float(echo_hold_ms))
        self._echo_judged = {name: 0 for name in JUDGED}
        self._echo_totals = {"suppressed_chars": 0, "suppressed_clauses": 0}
        self._echo_last: dict[str, Any] | None = None
        #: Task 32 Part C.1, wired here by `brain.app`:
        #: `brain.turn.binder.FaceSpeakerBinder`, which reads `faces.json` and
        #: says whether exactly one attentive person is in frame. `None` -- the
        #: default, and every test that does not care -- is the pre-slice
        #: behaviour exactly: no voice turn is ever bound to a face and
        #: `speaker_bindings.face_id` stays unwritten.
        self.face_binder = face_binder
        #: `session_id -> (speaker, pid, name)` last written by the binder, and
        #: `session_id -> True` once the two-people-in-frame case has been
        #: recorded. Both exist to keep a per-turn decision from becoming a
        #: per-turn store write and a per-turn `speaker_relabel` on the wire:
        #: RRRobot's own binder deduped the same way
        #: (`binder/asd_binder.py:191`, `self._last_sent.get(speaker) != label`).
        self._face_bound: dict[str, tuple[str, str, str]] = {}
        self._face_crowd_said: set[str] = set()
        #: BRIEF 383 / DECISION 151: `(session_id, tag) -> binder.Standing`,
        #: the tag a known face bound, kept while the room model holds that
        #: person (`binder.room_holds`). In memory: a restart starts with none,
        #: and the next turn his face is in view stands it up again.
        self._standing_bindings: dict[tuple[str, str], Any] = {}
        self._holds: dict[str, Any] = {}
        #: BRIEF 515: per run, the thinking filter (`None` when not spoken).
        self._thinks: dict[str, ThinkFilter | None] = {}
        #: BRIEF 398: per run, "does the deliverer read this reply first", and
        #: every directive a driven turn carried in the last
        #: `directive_echo.RECENT_S` -- ONE engine serves every session, so
        #: the inner life's directive on `reachy-iv` is in the vote of a reply
        #: on `reachy`.
        self._guarded: dict[str, bool] = {}
        #: BRIEF 660: is this run an afterthought correction's follow-up?
        #: Decided once per run (`_corrects`).
        self._correcting: dict[str, bool] = {}
        self.recent_directives = directive_echo.RecentDirectives()
        self._sessions: dict[str, _Session] = {}
        self._admit = asyncio.Lock()
        self._watchdogs: dict[str, Any] = {}
        self._background: set[asyncio.Task[None]] = set()
        #: BRIEF 618: the live-block reads in flight on worker threads
        #: (`_take_ahead`), which `drain` waits out: a loop yield cannot.
        self._reading_ahead: set[asyncio.Future[Any]] = set()
        #: BRIEF 672: at most one speculative first request per session, and
        #: the counters `/health` carries (`speculation_health`).
        self._speculations: dict[str, _spec.Speculation] = {}
        self.speculation_stats = _spec.SpeculationStats()
        self._closed = False
        # Task 11 Part B.3: the floor gate's classifier runs only when the
        # robot is not mid-reply ("mid-reply = margin only (#29)"), which is
        # the engine's own state, so a gate that wants it is handed a reader.
        bind = getattr(self.gate, "bind", None)
        if callable(bind):
            with contextlib.suppress(Exception):
                bind(robot_busy=self._session_busy)

    # ------------------------------------------------------------- lifecycle

    def reconcile_boot(self) -> list[str]:
        """Non-terminal runs in the store become `ERROR` (`session.py:439-446`).

        Append-only `runs` means "the current state of a run is its newest
        row" (`schema.sql`), so this reads the newest row per `run_id` and
        appends an `ERROR` row for every one that is `PENDING` or `STREAMING`.
        Returns the run ids it closed, for the startup log.
        """
        newest: dict[str, dict[str, Any]] = {}
        for row in self.store.query("runs", order="id asc"):
            newest[row["run_id"]] = row
        dangling = [
            row
            for row in newest.values()
            if row.get("state") in (RunState.PENDING.stored, RunState.STREAMING.stored)
        ]
        for row in dangling:
            self.store.append(
                "runs",
                {
                    "run_id": row["run_id"],
                    "session_id": row.get("session_id") or "reachy",
                    "state": RunState.ERROR.stored,
                    "error": "boot-reconcile",
                    "gate": row.get("gate"),
                    "admission_priority": row.get("admission_priority"),
                },
                writer=self.writer,
            )
        if dangling:
            log.warning(
                "boot reconcile: %d non-terminal run(s) closed as error: %s",
                len(dangling),
                ", ".join(r["run_id"] for r in dangling),
            )
        return [r["run_id"] for r in dangling]

    async def aclose(self) -> None:
        """Abort every live run and wait for its drive task. Idempotent."""
        self._closed = True
        for session_id in list(self._speculations):
            self.abandon_speculation(session_id, _spec.CAUSE_CLOSED)
        for session_id in list(self._sessions):
            await self.abort(session_id, reason="shutdown")
        tasks = [s.task for s in self._sessions.values() if s.task is not None]
        tasks += list(self._background)
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

    def _write_off_the_loop(self, fn: Any, *args: Any, **kwargs: Any) -> None:
        """BRIEF 798b (3): a write on the store's writer, in its order, that
        `drain` waits out (a test's `settle` sees its row). Made here, now,
        off the loop."""
        done = write_off_the_loop(fn, *args, **kwargs)
        if done is None:
            return
        pending = getattr(self, "_reading_ahead", None)
        if pending is None:
            return
        wrapped = asyncio.wrap_future(done)
        pending.add(wrapped)
        wrapped.add_done_callback(pending.discard)

    async def drain(self) -> None:
        """Let every task this engine started reach its next await.

        Tests call it after `ManualClock.advance`; nothing in the running
        brain needs it, because the socket's own receive loop yields.
        """
        for _ in range(8):
            await asyncio.sleep(0)
        #: BRIEF 618: a run awaiting its live-block reads on a worker thread
        #: is not at its next await until they land.
        while self._reading_ahead:
            await asyncio.wait(list(self._reading_ahead))
            for _ in range(8):
                await asyncio.sleep(0)

    async def settle(self, *, rounds: int = 8, timeout_s: float = 5.0) -> None:
        """`drain`, and then wait for the fire-and-forget work to finish.

        The embeds (`_embed_row`) run on a worker thread through the gateway,
        so a loop yield is not enough to see their `embeddings` rows -- a test
        that asserts on them waits here instead. Nothing in the running brain
        calls this; shutdown cancels the same tasks in `aclose`.
        """
        for _ in range(rounds):
            await self.drain()
            pending = [t for t in list(self._background) if not t.done()]
            if not pending:
                return
            await asyncio.wait(pending, timeout=timeout_s)

    # ---------------------------------------------------------------- submit

    @staticmethod
    def _ruling_key(turn: Turn) -> tuple[float | None, bool]:
        """BRIEF 389/390: `(the wall instant this utterance was committed,
        unmatched)`.

        `Turn.committed_at` when the submitter set it (the driven socket).
        Else, on the deployed path (the Pi submits the transcript over
        `/robot`), BRIEF 390: THE KEY CARRIED ON THE SUBMISSION, which is its
        own words -- `committed.COMMITS.key_for` finds the commit the gateway
        noted with those words, so a NEWER utterance that has already
        committed by the time this submission arrives is not taken for it.
        389 peeked the session's one slot, which holds the newest commit.
        `unmatched` True: commits with words are held and none is this
        submission's, so the ruling has no key and marks nothing. A registry
        that holds no words answers from the slot, as 389 did. The slot is
        never taken here, so the admitted row's own `take` is unchanged.
        Never raises.
        """
        if turn.committed_at is not None:
            return float(turn.committed_at), False
        try:
            at, how = COMMITS.key_for(turn.session_id, turn.text_raw or turn.text)
        except Exception:  # noqa: BLE001 - an unkeyed ruling is 387's ruling
            return None, False
        if how == KEY_UNMATCHED:
            return None, True
        if at is None or (time.time() - at) > COMMITS_MAX_AGE_S:
            return None, False
        return float(at), False

    async def submit(self, turn: Turn) -> tuple[str | None, Admission]:
        """`_submit`, and BRIEF 672's two admission-time rules for a voice turn.

        A REFUSED turn of his (a gate drop, an empty final) aborts the
        speculation on its session, so the speculation leaves no row, no
        history and no frame. An ADMITTED one aborts every speculation on any
        OTHER session (`yielded`): his voice cancels anything that delays it
        (decision 216), the same rule `_abort_ambient_for` applies to ambient
        calls. The speculation on his own session is left for his run's first
        request to claim or abort (`_claim_speculation`).

        BRIEF 779: a spoken turn takes the other listen's reading the gateway
        noted for these words (`readings.READINGS`), before anything else
        reads the turn. Never raises.
        """
        with contextlib.suppress(Exception):
            if turn.trigger == "voice" and turn.other_reading is None:
                turn.other_reading = READINGS.take(
                    turn.session_id, turn.text_raw or turn.text)
        outcome = await self._submit(turn)
        if turn.trigger in speech_onset.VOICE_TRIGGERS and self._speculations:
            if outcome[1] is Admission.DROPPED:
                self.abandon_speculation(turn.session_id, _spec.CAUSE_REFUSED)
            else:
                for other in [s for s in self._speculations if s != turn.session_id]:
                    self.abandon_speculation(other, _spec.CAUSE_YIELDED)
        return outcome

    async def _submit(self, turn: Turn) -> tuple[str | None, Admission]:
        """Admit, queue, coalesce or drop one turn. Returns (run_id, admission).

        The gate runs first and fails open (`engine.py:480-482`, "every gate
        fails OPEN (respond) on any exception"). A dropped turn is acked
        immediately with a null run id and nothing else happens to it.

        A decision may also carry `frames` -- the `rest` frames task 11's rest
        gate earns on a stir drop or an early wake. They are body state, not
        run frames, so they carry no run id and they follow the ack, which is
        RRRobot's own order (`engine.py:756-759`, the stir broadcast is after
        the drop).

        **Preempt** (`docs/rules/brain-core.md` section 1, verbatim; task 13
        Part C ruling 1). A turn that out-ranks the active run does not queue
        behind it: the active run is aborted with reason `preempt` through the
        one abort path -- terminal `aborted`, one terminal frame, one `runs`
        row, the Pi's late-delta filter dropping whatever was in flight -- and
        the new turn is then re-admitted into the freed slot and reported as
        `PREEMPT`. Equal or lower priority is the queue-and-coalesce path
        below, unchanged. The abort happens OUTSIDE the admission lock, which
        is both RRRobot's shape (`engine.py:777-791`, decide under the lock,
        abort, re-admit) and a requirement here: `_finalize` ends in
        `_promote`, which takes the same non-reentrant lock.
        """
        #: **336: THE TURN'S KEY IS MINTED HERE, BEFORE THE GATE.** Every row
        #: the gate chain writes for this turn (the `social.addressing`
        #: transition, the shadow `social.decision` row, `turn_dropped`) takes
        #: it, and `_start_run` starts the run under it -- so a reader joins
        #: those rows to the turn by key instead of by the two-second window
        #: results 334 finding 3 was reduced to. Minted even for a turn this
        #: method is about to drop, because the rows it causes still have to
        #: join to each other; `_promote_locked`'s reuse of `queued_run_id`
        #: is the same arrangement one step later in the turn's life.
        #:
        #: `or` and not an unconditional assignment: a re-admitted preempting
        #: turn comes back through here and must keep the id its gate rows
        #: already carry.
        turn.run_id = turn.run_id or new_run_id()
        #: BRIEF 389: THE RULING'S KEY, TAKEN BEFORE THE CLASSIFIER IS ASKED.
        #: The gate's ask is awaited, and a newer utterance may begin -- and
        #: commit -- while it runs; the session's commit mark read AFTER the
        #: ask could be that newer utterance's. Read, never taken: the
        #: `turn_admitted` row's `take` is unchanged.
        heard_at, unmatched = (self._ruling_key(turn)
                               if turn.trigger in speech_onset.VOICE_TRIGGERS
                               else (None, False))
        #: BRIEF 884: the capture these words came from, by the same key, so
        #: its `turn_marks` row can be told what it became.
        if heard_at is not None and not turn.captures:
            turn.captures = (float(heard_at),)
        decision = await self._gate_decision(turn)
        if not decision.admit:
            # Contract 4.1 and invariant 1: the null-run ack is the only frame
            # of the *run*; the turn had none.
            self._emit_raw(
                turn.session_id, frames.user_message_ack(turn.client_msg_id, None)
            )
            # RESULTS 111 NEXT-SLICE 26. The ack goes to the ONE client and is
            # written nowhere, so until now a gate drop could not be counted at
            # all -- silent since it was written.
            self._turn_dropped(turn, reason=str(decision.which or "gate"),
                               phase_idle=True,
                               became=(BECAME_OVERHEARD if decision.overhear
                                       else BECAME_DROPPED))
            if decision.overhear:
                #: TASK 228: THE DROP STORES THE UTTERANCE AS `overheard`.
                #: The gate decided it was not addressed to the robot, and
                #: "not mine to answer" is not "it did not happen" -- the
                #: room's talk is what the overheard ring and the context
                #: block are for. `overheard()` is the writer that has always
                #: existed for this row (task 45): no run, no ack, no reply
                #: frame, and it swallows its own exceptions, so a failed
                #: overheard row cannot cost the drop its ledger row above.
                self.overheard(turn)
                #: BRIEF 387: AND THE CLASSIFIER HAS SPOKEN ON THE ONSET. The
                #: drop buys no run, so nothing clears the onset before its
                #: ceiling; marking it ruled is what stops overheard speech
                #: reading as his turn (`moment.his_turn_live`, the voice
                #: admission). A voice turn only: the onset is the mic's.
                if turn.trigger in speech_onset.VOICE_TRIGGERS:
                    try:
                        speech_onset.writer().note_overheard(
                            session_id=turn.session_id, heard_at=heard_at,
                            unmatched=unmatched)
                    except Exception:  # noqa: BLE001 - a ruling never costs a drop
                        log.warning("overheard: the onset ruling was not noted",
                                    exc_info=True)
        for frame in decision.frames:
            self._emit_raw(turn.session_id, frame)
        if not decision.admit:
            return None, Admission.DROPPED

        self._abort_ambient_for(turn)

        preempted = False
        for _ in range(PREEMPT_READMIT_ATTEMPTS):
            async with self._admit:
                session = self._session(turn.session_id)
                active = session.active
                if active is not None and active.finalized:
                    # `engine.py:731-733`: "a terminal active is treated as
                    # free". `_finalize` clears the slot itself with no await
                    # between the latch and the clear, so this is belt and
                    # braces -- and it is also what keeps the preempt branch
                    # from picking a finalized run as its victim, which
                    # `abort` would refuse (returning False) on every one of
                    # the eight attempts.
                    active = session.active = None
                if active is None:
                    if is_empty_final(turn.text):
                        # RESULTS 111 NEXT-SLICE 26, AND THE BRANCH THAT NEVER
                        # ASKED. Point 6's rule -- an empty final "must not
                        # create or extend a turn" -- was enforced only where a
                        # run was already in flight, because this branch never
                        # called `route_final` and `_start_run` has no opinion
                        # about text, so an empty final arriving into a QUIET
                        # session bought a whole run. It did not show on the
                        # voice path, where `has_speech` withholds the
                        # `chat.send` upstream; every other submitter reaches
                        # this line.
                        #
                        # The frame shape is the contract's own for a dropped
                        # send -- the null-run ack and no further frames, which
                        # the Pi reads as "dropped, no reply coming" and
                        # returns to idle without sounds. v1 sections 3.1 and
                        # 4.1 were amended to name an empty `text` beside the
                        # three gates as the fourth reason for it, since until
                        # then that shape was defined for a gate drop alone and
                        # an empty send was ADMITTED here.
                        self._emit_raw(
                            turn.session_id,
                            frames.user_message_ack(turn.client_msg_id, None),
                        )
                        self._turn_dropped(turn, reason=DROPPED_EMPTY_REASON,
                                           phase_idle=True)
                        return None, Admission.DROPPED
                    run = self._start_run(session, turn, decision)
                    session.task = self._spawn(self._drive(session, run), f"drive:{run.run_id}")
                    # `engine.py:788-789`: RUN_NOW, unless a preempt got us
                    # here -- the caller is told the run it displaced.
                    return run.run_id, (Admission.PREEMPT if preempted else Admission.RUN_NOW)

                if turn.priority <= active.priority:
                    if turn.trigger == TIMER_TRIGGER:
                        #: BRIEF 535: a timer waits for the reply to END.
                        session.timers.append((turn, decision))
                        return turn.run_id, Admission.QUEUED
                    # BRIEF 530: VOICE WINS OVER PERCEPTION. A merge folds a
                    # fragment of HIS speech into his turn in flight; a turn
                    # that is not a person's (a presence wake, an inner-life
                    # pass, the inner voice, a proactive line, a task) must
                    # never be joined to his words or cancel his reply. Before
                    # this it took the route like any final and, inside the
                    # 12 s window, aborted his run `superseded-merge`. It
                    # yields: the queue, behind his reply.
                    if (active.turn.trigger in speech_onset.VOICE_TRIGGERS
                            and turn.trigger not in speech_onset.VOICE_TRIGGERS):
                        return self._queue_locked(session, turn, decision)
                    # TASK 48 PART B. **THE ROUTE.** Before this task every
                    # equal-priority collision went to the depth-1 queue, and
                    # results 48 Part A named the cost exactly: the first and
                    # second finals of a continuation can NEVER coalesce,
                    # because the first is ACTIVE and not queued -- only the
                    # third and later merge, which is why coalescing absorbed
                    # 5 of 145 finals (3.4 %) in sixteen hours while one
                    # conversation was shredded into eight commits, 5 runs and
                    # 5 replies. MERGE is the route that sees the boundary the
                    # queue cannot.
                    route = self._route_for(session, active, turn)
                    if route is Route.DROP:
                        # PART C.0 POINT 6. An empty final "must not create or
                        # extend a turn, and must not be joined as an empty
                        # segment". Queueing it would do the first; merging it
                        # would do the second and cost a live reply for no
                        # words. The run of eight contains exactly one
                        # (position 7, between "I mean that's not a bad" and
                        # "Not"). Dropped with the null-run ack, which is the
                        # shape contract 4.1 already gives a gated turn.
                        #
                        # This read `Route.NEW` until 2026-09-25, because NEW
                        # was the only answer point 6 had; `DROP` exists so
                        # that the same answer no longer means "drop" here and
                        # "start a run" on the branch above (results 111
                        # next-slice 26).
                        self._emit_raw(
                            turn.session_id,
                            frames.user_message_ack(turn.client_msg_id, None),
                        )
                        self._turn_dropped(turn, reason=DROPPED_EMPTY_REASON,
                                           phase_idle=False)
                        return None, Admission.DROPPED
                    if route is not Route.MERGE:
                        return self._queue_locked(session, turn, decision)
                    victim = self._merge_locked(session, active, turn)
                    break

                # `engine.py:738-739`: PREEMPT returns the victim and does NOT
                # claim the slot.
                victim = active.run_id

            preempted = True
            # `promote=False` (`engine.py:783`): the queued turn must not take
            # the slot in front of the turn that just preempted for it.
            await self.abort(turn.session_id, victim, reason=PREEMPT_REASON, promote=False,
                             by_trigger=turn.trigger, by_run_id=turn.run_id)

        else:
            # `engine.py:791`: lost too many preempt races.
            log.warning(
                "submit: %d preempt attempts on session %s did not free the slot",
                PREEMPT_READMIT_ATTEMPTS,
                turn.session_id,
            )
            return None, Admission.BUSY

        # -- the merge's cancel, OUTSIDE the admission lock ---------------
        # RRRobot's order of operations, `audio_coordinator.py:1515-1539`, and
        # the pieces of it that live above in `_merge_locked`: the
        # `supersedes_run_id` is captured BEFORE the cancel clears it, the
        # cutoff directive is rendered only if the reply was audible, the text
        # is joined, and the speaker/epoch/timestamp are re-stamped so the
        # window re-extends per fragment. This is the cancel itself: it bumps
        # the generation, records the dropped run, and spawns the abort.
        #
        # `promote=False` AND `drop_queued=True` together are the newest-
        # utterance-wins ruling: the slot is being freed *for* the joined turn
        # this call is holding, and anything already queued answers a fragment
        # the person has since talked past.
        await self.abort(
            turn.session_id, victim, reason=MERGE_REASON,
            promote=False, drop_queued=True,
            by_trigger=turn.trigger, by_run_id=turn.run_id,
        )
        async with self._admit:
            session = self._session(turn.session_id)
            if session.active is not None and session.active.finalized:
                session.active = None
            if session.active is None:
                run = self._start_run(session, turn, decision)
                session.task = self._spawn(self._drive(session, run), f"drive:{run.run_id}")
                return run.run_id, Admission.RUN_NOW
            # A third turn landed between the abort and here. It is newer than
            # this one, so it wins: this joined text goes to the queue rather
            # than preempting it, which is the "never worse than today" floor.
            return self._queue_locked(session, turn, decision)

    def _route_for(self, session: _Session, active: Run, turn: Turn) -> Route:
        """Which route this turn takes past the run already in flight.

        Pure decision in `turn_route.route_final`; this is the part that has
        to read the store and the clock. MUST be called under `self._admit`.
        """
        try:
            inflight_name = self._bound_name(
                active.turn.speaker, active.turn.speaker_epoch, active.user_seq)
            # The ARRIVING fragment has no `turn_seq` yet -- one is minted in
            # `_drive` -- so it can have no `speaker_bindings` row of its own,
            # and the authoritative witness has to be resolved another way.
            # `Turn.bound_name` is not a field: a submitter that knows the name
            # sets `turn.speaker` and the binder does the rest. So the
            # fragment's name is looked up against the RECENT bindings for its
            # own `(epoch, speaker_N)` on this session -- the same table, the
            # same key shape, read backwards from the in-flight turn's seq.
            # **This is the one place the veto's first witness is weaker than
            # Part A.2 describes**, and it is weaker in the permissive
            # direction: an unresolvable name is None, None is not a
            # difference, and not a difference merges.
            name = self._recent_bound_name(
                turn.speaker, turn.speaker_epoch, active.user_seq)
            seen = getattr(turn, "room_seen", None) or getattr(
                active.turn, "room_seen", None)
            n_present = _seen_n_present(seen)
            return route_final(
                RouteInputs(
                    phase_idle=False,
                    inflight_text=active.turn.text or "",
                    inflight_age_s=max(0.0, self.clock.now() - active.started_at),
                    text=turn.text or "",
                    inflight_bound_name=inflight_name,
                    bound_name=name,
                    inflight_speaker=active.turn.speaker,
                    inflight_epoch=active.turn.speaker_epoch,
                    speaker=turn.speaker,
                    speaker_epoch=turn.speaker_epoch,
                    n_present=n_present,
                ),
                window_s=self.merge_window_s,
                max_chars=self.merge_max_chars,
            )
        except Exception:  # noqa: BLE001 - a route never costs a turn
            log.exception("route: failed; falling back to the queue")
            return Route.SUPERSEDE

    def _bound_name(self, speaker: Any, epoch: Any, turn_seq: Any) -> str | None:
        """The `speaker_bindings` NAME, or None -- never the raw tag.

        `label_for` answers the tag when nothing is bound, and the merge veto
        must be able to tell "this voice is Ryan" from "this voice is
        `speaker_1`". A tag is not an identity and must never veto.
        """
        if not speaker:
            return None
        label = self.label_for(speaker, epoch, turn_seq)
        return None if not label or label == speaker else str(label)

    #: How far back `_recent_bound_name` looks for a binding on the arriving
    #: fragment's own tag. Bindings are per-turn and are never inherited, so
    #: this walks turns, not time; 8 covers the whole of the worst observed
    #: run (eight finals, five committed turns).
    BOUND_NAME_LOOKBACK = 8

    def _recent_bound_name(self, speaker: Any, epoch: Any, turn_seq: Any) -> str | None:
        """The most recent name bound to this `(epoch, speaker_N)`, if any."""
        if not speaker or not epoch or not turn_seq:
            return None
        try:
            seq = int(turn_seq)
        except (TypeError, ValueError):
            return None
        for back in range(self.BOUND_NAME_LOOKBACK):
            name = self._bound_name(speaker, epoch, seq - back)
            if name:
                return name
        return None

    def _merge_locked(self, session: _Session, active: Run, turn: Turn) -> str:
        """Fold this fragment into the turn already in flight. Returns the
        run id to cancel. MUST be called under `self._admit`.

        **THE ORDER OF OPERATIONS LIFTS VERBATIM FROM RRRobot
        `audio_coordinator.py:1515-1539`**, and each step is here for the
        reason it is there:

        1. `supersedes_run_id` is captured **before** the cancel clears it, and
           (BRIEF 687) recorded on the joined turn as `merged_over`. The joined
           turn runs as a new run and writes its OWN user row, carrying both
           fragments; nothing revises the first row in place. When that new
           row is appended, `_persist_user_turn` MARKS the first one
           `superseded_by` the new row's id (`Store.mark_superseded`,
           migration 0029): the first row is kept, never rewritten or
           deleted, and `row_keys.is_his_words` refuses it, so his words are
           in the record once.
        2. The cutoff directive is rendered **only if the reply was audible**.
           A reply the person never heard was not interrupted, and telling the
           model it was cut off is a lie about the room.
        3. The text is joined, oldest first.
        4. The speaker, the epoch and the timestamp are **re-stamped**, so the
           window RE-EXTENDS per fragment rather than being measured from the
           first one. The timestamp re-stamp is `_start_run`'s `started_at` on
           the run this merge is about to create -- a merged turn always gets
           a new run, so the age the next fragment is measured against is the
           age of the LAST fragment, which is RRRobot's `_inflight_sent_t`
           re-stamp by another name.
        5. No chirp. RRRobot passes `play_chirp=False` because the user
           already got the ack chirp for the utterance; this brain has no
           chirp at all, so the equivalent is that a merge emits **no ack of
           its own** -- the joined turn keeps the incoming fragment's
           `client_msg_id` and is acked once, by the run it starts.
        6. Batched finals park until the ack. RRRobot needs that because its
           `chat.send` is fire-and-forget and `_inflight_run_id` may still be
           unknown; here `submit` is awaited and the run id is in hand under
           the lock, so the park has nothing to protect and is not ported.
           **Recorded, not silently dropped.**

        The cancel itself (step 3 of RRRobot's list -- bump the generation,
        record the dropped run, spawn the abort, and call `interrupt()` only
        when the reply was audible) is `submit`'s `await self.abort(...)`
        outside the lock; `interrupt()`'s equivalent here is the floor barge
        that `_finalize`'s terminal already drives, and it is driven by the
        same `audible` reading taken at 2.
        """
        supersedes = active.run_id                      # (1) BEFORE the cancel
        #: BRIEF 502 (4): the in-flight run is about to be aborted and the
        #: joined turn runs under the incoming id, so what the gate holds
        #: under the in-flight one (501's "mute yourself") moves with it.
        self._gate_fold(supersedes, turn.run_id)
        audible = self._reply_audible(session.session_id)   # (2)
        prev = active.turn.text or ""
        fragment = turn.text
        joined = f"{prev} {fragment}".strip() if prev else fragment     # (3)
        if len(joined) > self.merge_max_chars:
            joined = joined[-self.merge_max_chars:]
        turn.text = joined
        turn.supersedes_run_id = supersedes
        #: BRIEF 687: the rows this turn's row will replace, marked when it
        #: is written (`_persist_user_turn`), oldest first.
        turn.merged_over = (*active.turn.merged_over, *turn.merged_over, supersedes)
        turn.merged_fragments = int(active.turn.merged_fragments) + 1
        #: BRIEF 884: the captures folded in are this run's now too.
        turn.captures = (*active.turn.captures, *turn.captures)
        # The incoming turn now carries the ACTIVE turn's words as well as its
        # own, and it keeps its own `trigger`, `via` and `client_msg_id` --
        # so nothing else on it says that its text has two authors.
        turn.text_joined = True
        turn.speaker = turn.speaker or active.turn.speaker               # (4)
        turn.speaker_epoch = turn.speaker_epoch or active.turn.speaker_epoch
        turn.committed_at = turn.committed_at or active.turn.committed_at
        if active.turn.system_context:
            # "COMBINE directives, never replace" (`_coalesce`, same rule).
            turn.system_context = (
                f"{active.turn.system_context}\n{turn.system_context}"
                if turn.system_context else active.turn.system_context
            )
        if audible:
            directive = MERGE_CUTOFF_DIRECTIVE
            turn.system_context = (
                f"{turn.system_context}\n{directive}"
                if turn.system_context else directive
            )
        seen = getattr(turn, "room_seen", None) or getattr(active.turn, "room_seen", None)
        why.write_row(
            self.store,
            turn_rows.build_turn_merged_row(
                session_id=session.session_id,
                run_id=None,
                supersedes_run_id=supersedes,
                fragment_seq=turn.merged_fragments,
                inflight_age_s=max(0.0, self.clock.now() - active.started_at),
                window_s=self.merge_window_s,
                max_chars=self.merge_max_chars,
                joined_text=joined,
                fragment_text=fragment,
                audible=audible,
                speaker=turn.speaker,
                speaker_epoch=turn.speaker_epoch,
                bound_name=self._bound_name(
                    active.turn.speaker, active.turn.speaker_epoch, active.user_seq),
                n_present=_seen_n_present(seen),
            ),
            writer=self.writer,
        )
        log.info(
            "merge: fragment %d folded into run %s on session %s (%d chars, "
            "audible=%s)",
            turn.merged_fragments, supersedes, session.session_id,
            len(joined), audible,
        )
        return supersedes

    def _reply_audible(self, session_id: str) -> bool:
        """Had any of the reply been heard? RRRobot's `ReplyPhase.SPEAKING`.

        **It is NOT a gate on the merge** and must not become one: results 48
        Part A measured that in the worst observed run every one of the four
        barges arrived AFTER the previous run's first audio, so a
        first-audio gate would have caught none of them (n=4, population = the
        eight-final run, span 17.09 s). It decides one thing only -- whether
        the model is told it was cut off.
        """
        try:
            return bool(HEARD.snapshot(session_id).speaking.playing)
        except Exception:  # noqa: BLE001
            return False


    def _abort_ambient_for(self, turn: Turn) -> list[str]:
        """A voice turn takes the engine slot back. Task 14 Part F.6.

        The yield rule's second half, and the only place the turn path reaches
        into the gateway. `REWRITE-PLAN.md` 6.1's hold stops the ambient call
        that has not been made yet; this stops the one that was already out
        when the person spoke, which Part F.3.7 measured as **16 of 41 turns
        waiting behind an in-flight priority-1 Tier A call, TTFT p50 3,017 ms
        against 571 ms** for the turns that met none.

        Three properties, and they are why it is four lines here rather than a
        new object:

        * **Only a voice turn.** `USER_PRIORITY` is `chat.send`'s own priority
          (100). A directive turn (the mind's own delivery, admission priority
          15) and anything else below the bar aborts nothing: the mind does not
          get to cancel the mind.
        * **Only ambient calls, and only on the turn's own tier.** The gateway
          keys on `tier` and `priority >= AMBIENT_PRIORITY`, so `priority=0`
          work -- every turn-path call there is -- and Tier B's floor
          classifier are outside it by construction.
        * **It costs the admission nothing.** `abort_ambient` cancels futures
          and returns; nothing is awaited, and a gateway that has no registry
          (every gateway built outside this brain, and every stub in a test)
          simply has no method and the turn goes on.
        """
        if turn.priority < USER_PRIORITY:
            return []
        abort = getattr(self.gateway, "abort_ambient", None)
        if not callable(abort):
            return []
        try:
            #: BRIEF 672: never its own session's speculative request, which is
            #: this very turn's request 1 when the run adopts it (an ambient
            #: wire priority -- the bench's -- would otherwise abort it here).
            stopped = (abort(tier=self.tier, reason=f"voice:{turn.session_id}",
                             spare=(_spec.CONSUMER, turn.session_id))
                       if turn.session_id in self._speculations else
                       abort(tier=self.tier, reason=f"voice:{turn.session_id}"))
        except Exception:  # noqa: BLE001 - an abort never costs a turn
            log.debug("submit: the ambient abort failed", exc_info=True)
            return []
        if stopped:
            log.info("yield: %d in-flight ambient call(s) aborted for a voice "
                     "turn on session %s (%s)",
                     len(stopped), turn.session_id, ", ".join(sorted(stopped)))
        return list(stopped)

    def _queue_locked(
        self, session: _Session, turn: Turn, decision: GateDecision
    ) -> tuple[str | None, Admission]:
        """The depth-1 queue, for a turn that did not out-rank the active run.

        MUST be called under `self._admit` (as `_promote_locked` must), which
        is what makes the slot's read-modify-write atomic.
        """
        if turn.priority < USER_PRIORITY:
            # `engine.py:748`: a low-priority turn colliding with an active
            # run is dropped, never queued. `chat.send` is 100, so the body
            # never sees this.
            return None, Admission.BUSY

        if session.queued is None:
            turn.enqueued_at = self.clock.now()
            session.queued = turn
            session.queued_decision = decision
            #: 336: the id `submit` already minted for this turn, so the ack
            #: the body gets, the gate rows this turn caused and the run that
            #: eventually starts are all one key.
            session.queued_run_id = turn.run_id or new_run_id()
            return session.queued_run_id, Admission.QUEUED

        age = self.clock.now() - session.queued.enqueued_at
        if age <= self.queue_age_cap_s:
            before = session.queued.text
            session.queued = self._coalesce(session.queued, turn)
            # TASK 48 PART B, INSTRUMENT 2. **A coalesce's only trace was the
            # `" / "` inside the turn text** -- which is how results 48 Part A
            # had to count them (4 in sixteen hours, turn ids 6647, 6649,
            # 6651, 6717; 5 of 145 finals absorbed, 3.4 %) and which says
            # nothing at all when the cap drops the head of the join.
            why.write_row(
                self.store,
                turn_rows.build_turn_coalesced_row(
                    session_id=session.session_id,
                    queued_run_id=session.queued_run_id,
                    active_run_id=None if session.active is None else session.active.run_id,
                    queued_age_s=age,
                    joined_text=session.queued.text,
                    incoming_text=turn.text or "",
                    capped=len(before) + len(turn.text or "") > self.coalesce_max_chars,
                    speaker=session.queued.speaker,
                    speaker_epoch=session.queued.speaker_epoch,
                ),
                writer=self.writer,
            )
            # The incoming turn's ids win a coalesce (`_coalesce`), so its
            # gate trace does too: the promoted run is answering the text
            # that arrived last, under the room the gates saw last.
            session.queued_decision = decision
            #: BRIEF 502 (4): but the RUN id is the queued one, so whatever
            #: the gate holds under the incoming turn's id (501's "mute
            #: yourself") moves to the run that will speak the joined text.
            self._gate_fold(turn.run_id, session.queued_run_id)
            return session.queued_run_id, Admission.COALESCED

        # The slot holds a turn the user has long since talked past. It is
        # dropped by the age cap here rather than at promotion, so the new
        # turn is not made to wait behind it; the terminal frame is the
        # same one promotion would have sent (`engine.py:1521-1531`).
        self._drop_queued(session)
        turn.enqueued_at = self.clock.now()
        session.queued = turn
        session.queued_decision = decision
        session.queued_run_id = turn.run_id or new_run_id()
        return session.queued_run_id, Admission.QUEUED

    async def _gate_decision(self, turn: Turn) -> GateDecision:
        """`Gate.decide`, sync or async, under the fail-open rule.

        The three real gates need one await (the floor gate's Tier B
        classifier, `engine.py:697-705`), and the slice-1 stubs do not, so
        `decide` may return a `GateDecision` or a coroutine for one and this
        is the single place that difference lives.
        """
        try:
            decision = self.gate.decide(turn)
            if inspect.isawaitable(decision):
                decision = await decision
            return decision
        except Exception:
            log.exception("gate raised; failing open and admitting the turn")
            return GateDecision.admitted("fail-open")

    def _coalesce(self, queued: Turn, incoming: Turn) -> Turn:
        """`engine.py:390-407`: join with " / ", cap, incoming's ids win.

        The earlier turn's `client_msg_id` is dropped here, which is contract
        ambiguity 2's "a coalesce keeps only the incoming turn's
        `client_msg_id`, so the earlier queued send's `client_msg_id` is never
        acked" -- the Pi times that send out after 30 s.
        """
        text = queued.text
        if incoming.text:
            text = (
                f"{queued.text}{COALESCE_JOIN}{incoming.text}" if queued.text else incoming.text
            )
        if len(text) > self.coalesce_max_chars:
            text = text[-self.coalesce_max_chars :]
        queued.text = text
        queued.text_joined = True      # two submissions' words, one turn
        queued.client_msg_id = incoming.client_msg_id
        queued.speaker = incoming.speaker or queued.speaker
        queued.speaker_epoch = incoming.speaker_epoch or queued.speaker_epoch
        queued.supersedes_run_id = incoming.supersedes_run_id or queued.supersedes_run_id
        #: BRIEF 687: both turns' folded runs travel with the joined one.
        queued.merged_over = (*queued.merged_over, *incoming.merged_over)
        #: BRIEF 884: and both turns' captures.
        queued.captures = (*queued.captures, *incoming.captures)
        if incoming.system_context:
            # "COMBINE directives, never replace" (`engine.py:392-397`).
            queued.system_context = (
                f"{queued.system_context}\n{incoming.system_context}"
                if queued.system_context
                else incoming.system_context
            )
        return queued

    def _drop_queued(
        self, session: _Session, reason: str = "queue-age-cap",
        *, barge_run_id: str | None = None,
    ) -> str | None:
        """The age-cap terminal: a `runs` pair and one `run_state` frame.

        `engine.py:1525-1532`: "dropped queued turn gets `start_run` +
        `end_run(ABORTED)` + `run_state aborted, reason queue-age-cap`". No
        ack was ever sent for it (contract ambiguity 2 and 10): this frame is
        the first and only one carrying that run id.
        """
        turn, run_id = session.queued, session.queued_run_id
        queued_age_s = (
            0.0 if turn is None else max(0.0, self.clock.now() - turn.enqueued_at)
        )
        session.queued = None
        session.queued_run_id = None
        session.queued_decision = None
        if turn is None or run_id is None:
            return None
        self._tell_captures(turn, None, BECAME_DROPPED, reason)
        if reason == "queue-age-cap":
            self._gate_dropped(run_id)
        elif reason == BARGE_DROP_REASON:
            #: BRIEF 511: the case 503 left open -- the barge's own drop. The
            #: gate holds a "mute yourself" it carried for his barging words.
            self._gate_dropped(run_id, barged=True)
        for state in (RunState.PENDING, RunState.ABORTED):
            self.store.append(
                "runs",
                {
                    "run_id": run_id,
                    "session_id": session.session_id,
                    "state": state.stored,
                    "admission_priority": turn.priority,
                    "gate": reason if state is RunState.ABORTED else None,
                    "error": (why.abort_cause(reason)
                              if state is RunState.ABORTED else None),
                },
                writer=self.writer,
            )
        # Task 30 Part B.2, the one `ABORTED` terminal that does not go through
        # `_finalize`: the turn aged out of the queue slot and never had a
        # `Run` at all, so `streamed` is structurally False and there are no
        # deltas, no text and no timings to report.
        why.write_row(
            self.store,
            why.build_aborted_row(
                run_id=run_id,
                session_id=session.session_id,
                reason=reason,
                origin=why.ORIGIN_ENGINE,
                streamed=False,
                trigger=turn.trigger,
                via=turn.via,
                client_msg_id=turn.client_msg_id,
                gate=reason,
                # Part B.3's follow-up is on EVERY aborted run, this one
                # included. A turn that aged out of the slot has no audio of
                # its own, so `speaking` here is the *previous* reply still
                # playing while this one waited -- which is the shape a Part C
                # queue would produce, and worth having from the first day.
                listening=HEARD.snapshot(session.session_id),
                # TASK 135 PART B. Structurally `None` here -- a turn that
                # aged out of the slot never had a `Run` and so never had a
                # reply the body could play -- and read through the same call
                # as the other site rather than left to the default, so the
                # row has one writer's rule and not two.
                played_ms_pi=PLAYED.peek(run_id),
            ),
            writer=self.writer,
        )
        # TASK 48 PART B, INSTRUMENT 2. **A queue-drop had no row of its own.**
        # `run_aborted` above is about the DROPPED run and cannot carry the
        # run the person interrupted, so a barge-drop and an age-cap drop were
        # the same row with a different reason string and Part A section 4's
        # pair -- abort at 08:11:07.378, promotion at 08:11:07.379 -- was
        # reconstructable only from two adjacent rows and a millisecond.
        why.write_row(
            self.store,
            turn_rows.build_queued_dropped_row(
                session_id=session.session_id,
                dropped_run_id=run_id,
                barge_run_id=barge_run_id,
                reason=reason,
                queued_age_s=queued_age_s,
                text=turn.text or "",
                trigger=turn.trigger,
                via=turn.via,
                client_msg_id=turn.client_msg_id,
            ),
            writer=self.writer,
        )
        self._emit_raw(
            session.session_id,
            frames.run_state(run_id, RunState.ABORTED.wire, reason),
        )
        return run_id

    def _start_run(self, session: _Session, turn: Turn, decision: GateDecision) -> Run:
        run = Run(
            #: 336: the id the turn has carried since `submit` minted it, so
            #: the gate's rows and this run's are one key. `new_run_id()`
            #: stays as the fallback for a caller that built the turn itself.
            run_id=turn.run_id or new_run_id(),
            session_id=session.session_id,
            turn=turn,
            generation=session.generation,
            started_at=self.clock.now(),
            gate=decision.which,
        )
        session.active = run
        return run

    # ----------------------------------------------------------------- abort

    async def abort(
        self,
        session_id: str,
        run_id: str | None = None,
        reason: str = "user",
        *,
        promote: bool = True,
        drop_queued: bool = False,
        origin: str = why.ORIGIN_ENGINE,
        by_trigger: str | None = None,
        by_run_id: str | None = None,
    ) -> bool:
        """`chat.abort`. Authoritative, idempotent, and the only reply is the
        terminal `run_state` of the run it ended.

        Order, `engine.py:1367-1383`: bump the generation, close the provider
        stream, cancel the consumer, finalize `ABORTED`, promote the queued
        turn. A run id that is not this session's active, non-terminal run
        does nothing and sends nothing (contract 3.2, ambiguity 3: an abort
        naming a *queued* run is a silent no-op and that turn still runs).

        `promote=False` is the preempt caller's (`engine.py:783`): `submit`
        is about to re-admit the preempting turn into the slot this abort
        frees, and a queued turn promoted here would take it first. Every
        other caller wants the default.

        TASK 48 PART B: `drop_queued=True` IS THE BARGE'S, AND IT IS THE HALF
        THIS ABORT NEVER HAD. The docstring above -- "an abort naming a queued
        run is a silent no-op and that turn still runs" -- describes a hole,
        and `_finalize`'s `promote=True` default turned that hole into a
        behaviour: results 48 Part A section 4 found **6 of the 12 barge
        aborts followed 1 ms later by a `runs` PENDING row for the promoted
        queued turn**, one of which then spoke for 12,320 ms answering
        material the person had talked past five seconds earlier. Ryan's own
        words: *"even when the barge cuts it off it is still responding to the
        next, earlier, turn."*

        So a barge now cancels the current reply AND every queued reply to
        earlier turns, and does not promote. The two flags are independent on
        purpose -- `promote=False` alone leaves the queued turn in the slot
        for the NEXT terminal to start, which is the same reply arriving
        later -- and `body/server.py` sets both together for exactly the
        reasons `why.is_body_barge` recognises.

        `origin` is task 30 Part B.2's: WHO asked. It is not the reason and it
        does not replace it -- it is the half of the cause that the reason
        string cannot carry, because RRRobot's `brain_bridge.abort` sends
        `chat.abort` with no reason at all on every caller but the supersede
        merge and the brain then defaults it to `user`. The engine's own call
        sites leave it `engine`; `body/server.py`'s dispatcher passes `body`;
        a console cancel, when one is wired, passes `console`. It reaches the
        `run_aborted` ledger row through `_finalize` and changes nothing else.

        Steps 2 and 3 are swapped against the RRRobot order, and the reason is
        a language fact, not a change of rule: `stream.aclose()` on an async
        generator that another task is currently suspended inside raises
        `RuntimeError: aclose(): asynchronous generator is already running`,
        and the consumer here is always suspended inside it. Cancelling the
        consumer throws `CancelledError` in at that same await, which runs the
        gateway's `finally` and aborts the HTTP stream -- the contract's "the
        caller closes the iterator; the gateway aborts the HTTP stream" -- and
        the explicit `aclose()` follows, on a generator that has stopped, to
        make the close unconditional. The generation bump is still first, so
        the guard is armed before either.
        """
        session = self._sessions.get(session_id)
        if session is None or session.active is None:
            return False
        run = session.active
        if run.finalized or (run_id is not None and run_id != run.run_id):
            return False
        # BRIEF 530: the turn that caused it, for `run_aborted` and `runs`.
        run.aborted_by_trigger = by_trigger
        run.aborted_by_run_id = by_run_id
        session.generation += 1
        #: The 2026-12-03 pool fault: read BEFORE the cancel. The drive's own
        #: `finally` sets `session.stream = None`, so a read after `await
        #: task` found nothing and the close below never ran.
        stream = session.stream
        task = session.task
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        if stream is not None:
            with contextlib.suppress(Exception):
                await stream.aclose()
        if drop_queued:
            # BEFORE `_finalize`, which ends in `_promote`. A queue drained
            # first and cleared second is a reply that already started. Under
            # the admission lock and released again before `_finalize`, which
            # takes the same non-reentrant lock in `_promote`.
            async with self._admit:
                self._drop_queued(session, BARGE_DROP_REASON, barge_run_id=run.run_id)
        await self._finalize(
            session, run, RunState.ABORTED, reason, promote=promote, origin=origin
        )
        return True

    def on_robot_overflow(self, session_id: str, run_id: str | None = None) -> None:
        """The hub's overflow latch reached the engine (`engine.py:1385-1389`).

        Synchronous, because the hub's broadcast is: it schedules the abort.
        """
        self._spawn(
            self.abort(session_id, run_id, reason="robot-overflow"),
            f"overflow:{session_id}",
        )

    # -------------------------------------------------- the non-run inbounds

    def overheard(self, turn: Turn) -> int | None:
        """`chat.overheard`: stored, no run, no ack, no reply frame.

        Contract 3.3 and `engine.py:1391-1420`. Empty or whitespace text is
        discarded (`engine.py:1412-1413`); exceptions are swallowed, because
        cross-talk must never cost a turn.

        **BRIEF 394: THE BINDER RUNS HERE TOO, FOR THE LABEL ONLY.** Until 394
        the binder ran only on the run path (`_drive`), and this row carried no
        `speaker_epoch`, so `binder.label_for` -- the console's and the
        history's one resolution -- had no key and showed his overheard line
        of 17:27Z on 2026-11-07 as `speaker_1`. The turn's sequence is minted
        first, the face and 383's standing binding (`bind_speaker_to_face`,
        which never raises) bind THIS turn's key, and the row carries the
        epoch the key is read with. It names him and opens nothing: no gate
        reads a binding, and decision 138's "a label change is never an
        opener" is that fact. It is a local file read, no network call on the
        loop (invariant 16).
        """
        text = (turn.text or "").strip()
        if not text:
            return None
        try:
            seq = self._next_turn_seq(turn.session_id)
            self.bind_speaker_to_face(turn, turn_seq=seq)
            #: BRIEF 509: before the row, so no history refresh reads the row
            #: without what it was heard over.
            self._record_heard_during_track(turn, turn_seq=seq)
            row_id = self.store.append(
                "turns",
                {
                    "session_id": turn.session_id,
                    "turn_seq": seq,
                    "role": "user",
                    "text": text,
                    "speaker": turn.speaker,
                    "speaker_epoch": turn.speaker_epoch,
                    "source": "overheard",
                },
                writer=self.writer,
            )
        except Exception:
            log.exception("overheard row was not stored")
            return None
        # Task 45: an overheard line has no run, so the ledger row carries the
        # `turns` row id alone. Same event, same source, `run_id` null.
        self._record_name_fixup(turn, row_id, run_id=None)
        #: BRIEF 750: the follower reads an overheard utterance too.
        heard = self.utterance_heard
        if heard is not None:
            try:
                heard(session_id=turn.session_id, turn_id=row_id)
            except Exception:  # noqa: BLE001 - cross-talk never costs a turn
                log.exception("overheard: the follower was not told")
        return row_id

    def _record_heard_during_track(self, turn: Turn, *, turn_seq: int | None) -> None:
        """BRIEF 509: an overheard line heard while a track plays, recorded.

        The `turns` row cannot say it (a fixed column list, and a column is a
        whole-table rebuild for a fact most rows never carry -- `_record_name_fixup`'s
        reasoning), so one `gateway` ledger row names the track, keyed by
        the session and the row's `turn_seq`, and none is written when the
        brain's own record (`mind.music.playing`, the scrobbler's newest
        reading) names no track. `HistorySource.labelled` reads it back, and an
        overheard line with no speaker identified is rendered as the music.
        A store read, no probe of Roon (invariant 16). Never raises.
        """
        if turn_seq is None:
            return
        try:
            from mind import music as _music

            from ..context.history import HEARD_DURING_EVENT

            track = _music.playing(self.store)
            if not track:
                return
            self.store.append(
                "ledger",
                {"source": "gateway", "json": {
                    "event": HEARD_DURING_EVENT, "session_id": turn.session_id,
                    "turn_seq": int(turn_seq), "title": track["title"],
                    "artist": track["artist"]}},
                writer=self.writer,
            )
        except Exception:  # noqa: BLE001 - cross-talk never costs a turn
            log.warning("overheard: the track it was heard over was not recorded",
                        exc_info=True)

    def _epoch_and_seq_for_speaker(
        self, session_id: str, speaker: str, epoch: str | None = None
    ) -> tuple[str | None, int | None]:
        """The epoch **and the turn** the brain last saw this tag on, from `turns`.

        **`chat.bind` carries no `speaker_epoch`.** The frame's four fields are
        `speaker`, `label`, `confidence`, `session_id`
        (`docs/contracts/body-protocol-v1.md` 3.4) and the Pi's emitter sends
        exactly those, so a vote arriving from the body has a positional id and
        nothing to make it mean anything. The brain, however, minted the epoch
        itself and wrote it beside the tag on every turn
        (`turns.speaker_epoch`, task 34 D.2), so "which socket was this tag
        on" is a question this store can answer: the newest turn of this
        session carrying this tag.

        It is the newest and not the only one because a tag recurs across
        sockets by construction, and a vote is about the conversation
        happening now. No turn, no epoch, and then `bind_speaker` writes
        nothing at all -- see `binder.binding_key`.

        **Part C.2: the same row answers both halves of the key.** The key is
        now `<epoch>:<turn_seq>:<speaker_N>`, and a `chat.bind` vote is about
        an utterance that has already happened -- this one, the newest turn of
        this session carrying that tag. So the vote binds THAT turn and no
        other, which is the same thing every other writer of this table does.
        One query, both fields, so they can never come from two different
        turns. When the caller already knows the epoch -- `chat.bind` may now
        carry one -- the query is narrowed to it, so the turn the vote is bound
        to is a turn on the socket the caller named and not merely the newest
        one wearing that tag.
        """
        if self.store is None or not (session_id and speaker):
            return None, None
        where: dict[str, Any] = {"session_id": session_id, "speaker": speaker}
        if epoch:
            where["speaker_epoch"] = epoch
        try:
            rows = self.store.query(
                "turns",
                where=where,
                order="turn_seq desc",
                limit=1,
            )
        except Exception:  # noqa: BLE001 -- an unreadable turn is not a binding
            log.debug("chat.bind: turns unreadable for the epoch of %r", speaker,
                      exc_info=True)
            return None, None
        for row in rows:
            epoch = str(row.get("speaker_epoch") or "").strip()
            seq = row.get("turn_seq")
            if epoch and seq is not None:
                return epoch, int(seq)
        return None, None

    def bind_speaker(
        self,
        session_id: str,
        speaker: str,
        label: str,
        *,
        confidence: float = 1.0,
        bound_by: str = "robot",
        face_id: str | None = None,
        speaker_epoch: str | None = None,
        turn_seq: int | None = None,
        broadcast: bool = True,
    ) -> dict[str, Any] | None:
        """`chat.bind`: persist the vote, then broadcast `speaker_relabel`.

        Contract 3.4 and 4.10 (`engine.py:1534-1558`). `seq_floor` is "first
        store seq this binding applies to", so it is the next turn sequence
        this session will write.

        A junk vote is a no-op and returns `None` (task 13 Part C ruling 2).
        RRRobot's `accept_binding_vote` opens with the same guard --
        `engine.py:1543`, `if not (session_id and speaker and label): return`
        -- and it is the engine's, not the schema's: contract 3.4 forbids an
        empty `label`, but the engine is the authority and an empty one here
        would ERASE a standing binding and broadcast the erasure. Debug, not
        warning: a diarizer that votes for nothing is noise, not an incident.

        `face_id` is task 32 Part C.1's, and is the pid of the person the
        camera had in frame when the voice arrived. Omitted -- which is every
        caller before that slice -- the column is not written at all rather
        than written NULL, because `Store.set` writes every column it is given
        and a NULL here would erase a pid the binder had put there.

        **THE ROW IS KEYED ON THE TRIPLE** `<speaker_epoch>:<turn_seq>:<speaker_N>`
        (task 34 Part C.2; `binder.binding_key` carries the argument). A
        caller that knows the epoch and the turn passes both -- the face
        binder does; a caller that knows neither -- `chat.bind`, whose frame
        has no such fields -- gets both resolved from the same `turns` row
        here. A vote that still has no epoch or no turn is **refused**, loudly
        enough to find in the log: a key missing either half is a key a later
        utterance can inherit, and writing one is worse than writing none.

        **`seq_floor` is the turn in the key**, and that is now one number
        rather than two. It used to be `_next_turn_seq`, which both consumed a
        sequence the vote never used and named a turn one past the one the
        binding was about; the same integer still goes into the row and onto
        the wire, so `speaker_relabel.seq_floor` and
        `mind.intentions.speaker_is_ryan` keep agreeing, and they now agree on
        the turn this binding is actually evidence about.

        The `speaker_relabel` frame keeps the **bare tag**: contract 4.10
        calls it "the raw tag that was bound" and `user_message.speaker`
        carries the same, so the epoch is the store's and never the wire's.
        """
        if not (session_id and speaker and label):
            log.debug(
                "chat.bind ignored: session_id=%r speaker=%r label=%r",
                session_id,
                speaker,
                label,
            )
            return None
        epoch, seq = speaker_epoch, turn_seq
        if not epoch or seq is None:
            found_epoch, found_seq = self._epoch_and_seq_for_speaker(
                session_id, speaker, epoch)
            epoch = epoch or found_epoch
            seq = found_seq if seq is None else seq
        key = _binder.binding_key(speaker, epoch, seq)
        if key is None:
            log.warning(
                "chat.bind ignored: %r has no speaker_epoch/turn_seq on this "
                "session and no turn to take them from; a diarizer tag alone is "
                "not a binding key -- a key without the turn is one a later "
                "utterance inherits",
                speaker,
            )
            return None
        # Migration 0013, narrowed by 0014: the SAME number goes into the row,
        # into the key, and onto the wire. The floor is the turn the binding is
        # about, which is the only turn whose key can reach this row at all.
        seq_floor = _binder.turn_seq_of_key(key)
        if seq_floor is None:  # pragma: no cover - binding_key guarantees it
            return None
        row: dict[str, Any] = {
            "name": label,
            "confidence": float(confidence),
            "bound_by": bound_by,
            "seq_floor": int(seq_floor),
        }
        if face_id:
            row["face_id"] = str(face_id)
        self.store.set("speaker_bindings", key, row, writer=self.writer)
        frame = frames.speaker_relabel(_binder.speaker_of_key(speaker), label, seq_floor)
        # Part C.2: the row is per turn, so the face binder calls this on every
        # turn the person is in view. The FRAME is not per turn -- it says a
        # name changed -- so the one caller that can tell passes
        # `broadcast=False` when it did not. `chat.bind` and the console always
        # broadcast: a vote is a change by definition.
        if broadcast:
            self._emit_raw(session_id, frame)
        return frame

    def label_for(self, speaker: str | None,
                  speaker_epoch: str | None = None,
                  turn_seq: int | None = None) -> str | None:
        """The bound name for a diarizer tag, else the tag, else None.

        Contract 4.2's `label` column (`engine.py:981`, `session.py:305-308`).

        Task 34 Part C.2: the lookup is on the triple, so **this turn reads
        this turn's row and nothing else**. That row was written moments
        earlier in `_drive` by `bind_speaker_to_face`, from the face in view,
        which is why a name still renders on every turn the person is visible
        for: the name travels on the FACE, not on the diarizer id. A turn with
        a tag but no epoch or no turn number has no key to look up
        (`binder.binding_key` returns None) and falls through to the tag,
        which is exactly what the contract says the column holds when nothing
        is bound.

        """
        #: TASK 303: DELEGATED, NOT REIMPLEMENTED. The console's transcript
        #: route and its live `turn` event need the same resolution, and a
        #: second speller of it is how two renderers come to disagree about
        #: who spoke. The body of this method is now
        #: `binder.label_for(store, ...)` and that function is the one owner
        #: all three import; the signature, the fallbacks and the
        #: never-raises contract here are unchanged.
        return _binder.label_for(self.store, speaker, speaker_epoch, turn_seq)

    def _speaker_label(self, run: Run) -> str | None:
        """Who this run is *said* to be from -- to the client and to the model.

        Task 40 gx10-1 Part B. `label_for` has resolved the `user_message`
        frame's `label` since task 32; the model was handed `run.turn.speaker`
        raw, so on 2026-09-16 every one of Ryan's turns reached it as
        `speaker_1: Hi Richie Robot` while `speaker_bindings` held a row per
        turn naming him by face at 0.87-0.99. The brain resolved the identity
        and then threw it away at the prompt boundary. This is the one
        resolution both consumers now share, so they cannot disagree.

        **One lookup per run, not one per burst.** `_messages_for` is called
        again for every burst of a paced reply and for every post-tool
        continuation; a fresh `store.get` there would let a `chat.bind` landing
        mid-reply rename the speaker halfway through the model's own turn, and
        the user line is part of the tail every burst rebuilds. Same rule, and
        the same reason, as `run.recall_block`.

        `""` is a resolved absence and is cached as one; the method still
        answers None so `ContextAssembler.build` renders the bare text exactly
        as it does for a turn nobody spoke. A run that never passed through
        `_drive` -- the prefix warm, a unit test calling `_messages_for`
        directly -- resolves here on first use instead, which for a turn with
        no `turn_seq` is `binding_key -> None -> the tag`: today's behaviour.
        """
        if run.speaker_label is None:
            run.speaker_label = self.label_for(
                run.turn.speaker, run.turn.speaker_epoch, run.user_seq) or ""
        return run.speaker_label or None

    # ------------------------------------------------- the face-speaker bind

    def bind_speaker_to_face(self, turn: Turn, *, now: float | None = None,
                             turn_seq: int | None = None) -> Any:
        """Task 32 Part C.1: attribute this voice turn to the face in frame.

        Called from `_drive` between `submit` and `_persist_user_turn`, which
        is the only moment that knows a voice turn has just arrived while the
        camera's 1.5 s snapshot is still fresh. Everything it can decide is in
        `brain/turn/binder.py`; what is here is the write, because the write
        needs `seq_floor` and the broadcast, which are the engine's.

        Returns the `binder.Decision` (or `None` when there is no binder), and
        **never raises**: a snapshot that cannot be read, a store that refuses
        the row, a broadcast that fails -- none of them may cost the turn the
        person is waiting on.

        Three things it does not do:

        * it does not write `turns.speaker`. That column holds the raw diarizer
          tag by contract (`schema.sql`) and the name is resolved at render
          time, by `label_for`, which now has a name to find;
        * it does not re-broadcast `speaker_relabel` for a binding that has
          not changed -- the row is written every turn, because the row IS the
          turn's evidence, but the frame that tells the client a name changed
          goes out only when one did;
        * it does not guess when two people are in frame. See the binder.

        **`turn_seq` is this turn's sequence, and it is in the key.** `_drive`
        mints it before calling here so the same integer reaches the binding
        and the `turns` row; a caller that does not pass one gets
        `_peek_turn_seq`, which is that same number without consuming it.
        """
        binder = self.face_binder
        if binder is None:
            return None
        speaker = (turn.speaker or "").strip()
        if not speaker or turn.via != _binder.VIA_VOICE:
            return None
        session_id = turn.session_id or "reachy"
        # Task 34 Part C.2: the binding is keyed on the triple, and this turn
        # is where all three halves are in hand. No epoch and no turn, no key,
        # no binding -- a key short of either is one a later utterance can
        # inherit, and the inherited binding calls a stranger Ryan.
        seq = self._peek_turn_seq(session_id) if turn_seq is None else int(turn_seq)
        binding_key = _binder.binding_key(speaker, turn.speaker_epoch, seq)
        if binding_key is None:
            log.debug("speaker binder: %r arrived with no speaker_epoch; not bound",
                      speaker)
            return None
        try:
            decision = binder.look(now)
        except Exception:  # noqa: BLE001 -- a binder that throws costs no turn
            log.warning("speaker binder: look() raised", exc_info=True)
            return None
        decision, rule = self._apply_standing(session_id, speaker, decision, now)
        if decision.outcome == _binder.CROWD:
            self._record_face_crowd(session_id, speaker, decision)
            return decision
        if not decision.bound:
            return decision
        mark = (speaker, decision.pid, decision.name)
        # **The row is written on EVERY turn**, because the row is this turn's
        # evidence and no other turn can read it -- that is what the turn in
        # the key means. Only the `speaker_relabel` broadcast and the ledger
        # row are still per-change: a frame that says "the name changed" must
        # not go out on a turn where it did not, and a ledger row per turn
        # would bury the run it belongs to.
        unchanged = self._face_bound.get(session_id) == mark
        try:
            if decision.name:
                # The tracker has already resolved this face to a name, so the
                # binding carries it and `label_for` reads it on this very
                # turn's `user_message` frame.
                self.bind_speaker(
                    session_id,
                    speaker,
                    decision.name,
                    confidence=decision.confidence,
                    #: BRIEF 383: the RULE that bound this turn, on this
                    #: turn's own row. `face` is task 32's, unchanged.
                    bound_by=rule or _binder.BOUND_BY,
                    face_id=decision.pid,
                    speaker_epoch=turn.speaker_epoch,
                    turn_seq=seq,
                    broadcast=not unchanged,
                )
            else:
                # Nobody has named this face yet. The pid goes in, the name
                # column is left alone (see `binder.py`, "what it binds"), and
                # no `speaker_relabel` is broadcast -- there is no new label to
                # relabel anything to.
                self.store.set(
                    "speaker_bindings",
                    binding_key,
                    {
                        "face_id": decision.pid,
                        "confidence": decision.confidence,
                        "bound_by": rule or _binder.BOUND_BY,
                        # Migration 0013, and this branch needs it as much as
                        # the named one: the name arrives later on THIS row,
                        # and a row that reached its name with an empty floor
                        # would claim every turn back to the beginning of the
                        # session. `_peek_turn_seq` rather than
                        # `_next_turn_seq` because this branch broadcasts
                        # nothing and must not consume a sequence number.
                        # Part C.2: it is the turn in the key, so the floor and
                        # the key can never name two different turns.
                        "seq_floor": seq,
                    },
                    writer=self.writer,
                )
        except Exception:  # noqa: BLE001
            log.warning("speaker binder: %s -> %s not written", speaker,
                        decision.pid, exc_info=True)
            return decision
        if unchanged:
            return decision
        self._face_bound[session_id] = mark
        self._face_ledger(session_id, speaker, decision, "speaker_bound", rule=rule)
        log.info("speaker binder: %s is face %s%s on turn %d by rule %s "
                 "(confidence %.2f, snapshot %.2f s)",
                 speaker, decision.pid,
                 f" -- {decision.name}" if decision.name else " (unnamed)",
                 seq, rule or _binder.BOUND_BY, decision.confidence,
                 decision.age_s or 0.0)
        return decision

    def _apply_standing(self, session_id: str, speaker: str, decision: Any,
                        now: float | None) -> tuple[Any, str]:
        """BRIEF 383 / DECISION 151: keep the tag bound while the room holds him.

        The face decides when one face is in view (`binder.apply_standing`);
        otherwise the tag's standing binding binds the turn -- but only while
        the room model still holds that person (`binder.room_holds`, the
        room's own `IDENTITY_LINGER_S` expiry). A standing binding the room no
        longer holds lapses here, before it can name anybody. Never raises: on
        any failure the face's own decision stands, which is task 32's rule.
        """
        key = (session_id, speaker)
        try:
            at = float(now) if now is not None else float(
                getattr(self.face_binder, "clock", time.time)())
            standing = self._standing_bindings.get(key)
            if standing is not None and not _binder.room_holds(self.store,
                                                               standing.name, at):
                self._standing_bindings.pop(key, None)
                log.info("speaker binder: %s's standing binding to %s lapsed -- "
                         "the room model no longer holds him", speaker, standing.name)
                standing = None
            out, rule, after = _binder.apply_standing(decision, standing, now=at)
        except Exception:  # noqa: BLE001 -- a standing binding never costs a turn
            log.warning("speaker binder: the standing binding failed", exc_info=True)
            return decision, (_binder.RULE_FACE if decision.bound else "")
        if after is None:
            self._standing_bindings.pop(key, None)
        else:
            self._standing_bindings[key] = after
        return out, rule

    def _record_face_crowd(self, session_id: str, speaker: str, decision: Any) -> None:
        """Two or more in frame: say so once per session, then stay quiet.

        The rule itself is the binder's; this is the record the brief asks for
        ("Record that case as the Pi-side list's and leave it unbound"). Once
        per session, because the condition holds for as long as two people
        stand there and a row per turn would bury the run it belongs to.
        """
        if session_id in self._face_crowd_said:
            return
        self._face_crowd_said.add(session_id)
        self._face_ledger(session_id, speaker, decision, "speaker_unbound")
        log.info("speaker binder: %d faces in frame, %s left unbound -- %s",
                 decision.faces, speaker, decision.reason)

    def _tell_captures(self, turn: Turn, run_id: str | None, became: str,
                       why_: str | None = None) -> None:
        """BRIEF 884: what this turn's captures became, for their
        `turn_marks` rows (`capture_fate.CAPTURES`; the row's write is off the
        loop there). Never raises."""
        for at in turn.captures:
            try:
                CAPTURES.became(turn.session_id, at, run_id=run_id,
                                became=became, why=why_)
            except Exception:  # noqa: BLE001 - a record never costs the turn
                log.warning("capture fate: not told", exc_info=True)

    def _turn_dropped(self, turn: Turn, *, reason: str, phase_idle: bool,
                      became: str = BECAME_DROPPED) -> None:
        """One `turn_dropped` row per refused turn. Never raises.

        RESULTS 111 NEXT-SLICE 26. **A DROP THAT LEAVES NO ROW CANNOT BE
        COUNTED.** Every drop path emitted the null-run ack and nothing else,
        and that ack goes to the one client over a websocket -- so "how often is
        a turn dropped, and why" had no query at all, on any of three paths. The
        gate drops were silent since they were written.

            select json from ledger where source='gateway'
              and json_extract(json,'$.event')='turn_dropped'

        `reason` is the gate's own name or `empty`; `phase_idle` separates the
        two empty-final paths, which is the distinction that made this defect
        invisible -- the in-flight path refused an empty final from the start,
        the idle path started a run for one, and neither left a trace.

        **Nothing in the running brain decides anything on this row.** The
        decision is the `return None, Admission.DROPPED` that has already
        happened by the time it is written, the same sentence
        `body/telemetry.py` writes about `state.body_pose`.

        BRIEF 884: and the turn's captures are told so (`became`: `dropped`,
        or `overheard` when the addressing gate filed it), with the reason.
        """
        self._tell_captures(
            turn, None, became, None if became == BECAME_OVERHEARD else reason)
        why.write_row(
            self.store,
            turn_rows.build_turn_dropped_row(
                session_id=turn.session_id,
                reason=reason,
                phase_idle=phase_idle,
                text=turn.text or "",
                trigger=turn.trigger,
                via=turn.via,
                client_msg_id=turn.client_msg_id,
                #: 336: the turn's key, minted in `submit` before the gate
                #: that refused this turn ran. It joins this row to the other
                #: two the same turn caused -- the shadow `social.decision`
                #: row and, when there was one, the addressing transition --
                #: which results 334 could only do by timestamp.
                run_id=turn.run_id,
            ),
            writer=self.writer,
        )

    def _face_ledger(self, session_id: str, speaker: str, decision: Any,
                     event: str, *, rule: str = "") -> None:
        try:
            self.store.append(
                "ledger",
                {
                    "source": "gateway",
                    "json": {
                        "event": event,
                        "session_id": session_id,
                        "speaker": speaker,
                        "outcome": decision.outcome,
                        "pid": decision.pid or None,
                        "name": decision.name or None,
                        "confidence": decision.confidence,
                        "faces": decision.faces,
                        "snapshot_age_s": decision.age_s,
                        "reason": decision.reason or None,
                        #: BRIEF 383: which binder rule bound the turn.
                        "rule": rule or None,
                    },
                },
                writer=self.writer,
            )
        except Exception:  # noqa: BLE001 -- accounting never costs a turn
            log.debug("speaker binder: ledger row for %s failed", event, exc_info=True)

    # ------------------------------------------- task 32 route 2, the wake

    def _note_presence_wake(self, run: Run) -> None:
        """A dwell wake just went to the model: record it as unanswered.

        Only the unregistered-face dwell wake, recognised from its own text by
        `presence.dwell_pid` -- an arrival wake is a greeting and asks for
        nothing, and an ordinary turn carrying a `[LOOK:...]` action tag is not
        a wake at all.

        **Written here, in the engine, and that is deliberate.** The obvious
        home is `MindLoop.tick_presence`, which is what submits the wake on the
        live box. But it is not the only submitter -- the replay gate builds
        the same `Turn` and submits it directly -- and a record written on one
        path and not the other would make the gate measure a mechanism the
        robot does not have. The drive is what every submitter shares.

        The row it writes is `state.mind.presence_wakes.pending`, under the
        `mind.` namespace that `brain/store/acl.py` keeps outside a perception
        client's reach: **nothing on the store socket can forge an unanswered
        wake**, and so nothing on the socket can cause the enrolment below.
        """
        if self.store is None or run.turn.trigger != PRESENCE_TRIGGER:
            return
        # The mind package is imported HERE and not above, so a brain with
        # `BRAIN_MIND_LOOP` off never pulls in the inner voice to serve a voice
        # turn -- only a presence turn, which only the mind loop mints.
        presence = _presence()
        pid = presence.dwell_pid(run.turn.text or "")
        if not pid:
            return
        presence.mark_pending(self.store, session_id=run.session_id, pid=pid,
                              now=time.time(), run_id=run.run_id)
        log.info("enrolment wake: %s has an unanswered dwell wake about %s",
                 run.session_id, pid)

    async def _answer_presence_wake(self, run: Run, face: Any) -> None:
        """The next thing that speaker says, put through the side extraction.

        The conditions, all of them necessary, none of them the model's to
        decide:

        1. this is a voice turn with words in it;
        2. **this session has an unresolved pending wake** -- the robot asked,
           and has not been answered;
        3. **exactly one person is in view** right now (`binder.decide`: zero
           is nobody to enrol, two or more is a guess about which of them
           spoke, and both mean no extraction, absolutely);
        4. if a speaker binding for this voice already carries a face, it is
           that face;
        5. the extraction returns a name;
        6. `enrol_face` itself accepts it -- a fresh `faces.json` and exactly
           one attentive unregistered person still in frame.

        **WHAT CHANGED, 2026-09-12, AND WHY.** This used to require that "the
        face binder tied this SPEAKER to exactly one face", which is a
        different and much stronger claim, and on the robot it is never true:
        `turns.speaker` is NULL on every voice turn the Pi sends (the diarizer
        tag is not in `chat.send`), so `bind_speaker_to_face` returns early,
        `speaker_bindings` is empty, and the binder ties nothing to anybody. On
        the walk-in that found this, `state.mind.presence_wakes.pending` read
        `extractions: 0` -- route 2 had never run once outside the replay gate,
        where the fixtures do set a speaker.

        The speaker binding is a **refinement for when more than one person is
        in view, and there is no such case here**: condition 3 has already
        established that exactly one person is in frame, so "which of them
        spoke" has one answer whether or not a diarizer tag exists. When a
        binding does exist it is still checked (condition 4), because a binding
        that says this voice is a different face is evidence and disagreeing
        with it would be guessing.

        The negative guard is untouched and absolute: **no pending wake, or
        more than one person in view, means no extraction.** Those two are what
        stand between this and enrolling whoever happens to be in frame when a
        name is said out loud.

        On a name the brain calls the tool **itself**, provisionally, and the
        turn's context gains one line saying so. On null the turn proceeds
        completely unchanged and the wake **stays pending** -- the robot asked
        and has not been answered yet, and the answer often comes a turn later.
        On a refusal the pending state clears and nothing is written anywhere.

        **The main turn is never hijacked.** No forced tool, no substituted
        reply, no second model deciding what the robot says. The only things
        that reach the reply are the three `enrolment_wake` system lines, each
        after the act it describes has actually happened: `SYSTEM_LINE` (the
        provisional was written), `CONFIRM_SYSTEM_LINE` (the name was kept),
        and `REFUSED_SYSTEM_LINE` (the tool refused a name that sounds like the
        robot's own, once, and this turn is where the person is told why and
        asked to say it again). A name dropped by the extraction itself -- the
        placeholders, `anon` -- reaches the reply as nothing at all, because no
        restatement of one would ever be taken.

        Never raises: every failure in here -- an unreadable state row, a
        gateway error, a tool that refuses -- leaves the turn exactly as it
        would have been without route 2 at all.
        """
        try:
            await self._answer_presence_wake_inner(run, face)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 -- route 2 must never cost a turn
            log.warning("enrolment wake: route 2 failed on run %s", run.run_id,
                        exc_info=True)

    def _one_in_view(self, run: Run, face: Any) -> Any:
        """The single person in front of the camera right now, or None.

        `face` is `bind_speaker_to_face`'s decision when it ran. It does NOT
        run on a turn with no `turns.speaker`, which on this robot is every
        turn the Pi sends, so when it is absent the binder is asked directly:
        the question here ("is exactly one person in view?") is a fact about
        `faces.json` and does not need a diarizer tag to have an answer.

        `None` for no binder, an unreadable snapshot, nobody attentive, or two
        or more attentive -- the last of which is the guard that matters and
        `binder.decide` is its one implementation.
        """
        decision = face
        if decision is None:
            binder = self.face_binder
            if binder is None:
                return None
            try:
                decision = binder.look(time.time())
            except Exception:  # noqa: BLE001 -- a binder that throws costs no turn
                log.warning("enrolment wake: look() raised", exc_info=True)
                return None
        return decision if getattr(decision, "bound", False) else None

    def _binding_disagrees(self, run: Run, pid: str) -> bool:
        """True only when a stored binding for this voice names a DIFFERENT face.

        No speaker on the turn, no row, or a row with no `face_id`: no
        disagreement, because there is nothing here that disagrees. This is
        condition 4, and it is the whole of what the speaker binding still does
        for route 2 -- a refinement that can veto, never a requirement that can
        block.
        """
        speaker = (run.turn.speaker or "").strip()
        if not speaker or self.store is None:
            return False
        # Task 34 Part C.2: on the triple, like every other read of this
        # table. A turn with no epoch or no sequence has no binding to
        # disagree with it.
        #
        # **This veto is narrower than it was and that is said out loud.** The
        # row it reads is this turn's own, written minutes-of-microseconds ago
        # by `bind_speaker_to_face` from the same `faces.json` snapshot this
        # route is about to read, so it can only disagree when the face in
        # view changed between the two reads -- it can no longer be vetoed by
        # a binding made earlier in the socket. That is the price of a key
        # that cannot be inherited, and the cheaper half of it: a stale veto
        # blocks an enrolment, a stale BINDING calls a stranger by a name.
        key = _binder.binding_key(speaker, run.turn.speaker_epoch, run.user_seq)
        if key is None:
            return False
        try:
            row = self.store.get("speaker_bindings", key)
        except Exception:  # noqa: BLE001 -- an unreadable row is not a veto
            log.debug("enrolment wake: speaker_bindings[%s] unreadable", key,
                      exc_info=True)
            return False
        bound = str((row or {}).get("face_id") or "").strip()
        if not bound or bound == str(pid):
            return False
        log.info("enrolment wake: %s is bound to face %s, not %s -- no extraction",
                 speaker, bound, pid)
        return True

    async def _answer_presence_wake_inner(self, run: Run, face: Any) -> None:
        if self.store is None or self.gateway is None:
            return
        if run.turn.via != _binder.VIA_VOICE or not (run.turn.text or "").strip():
            return
        presence = _presence()
        now = time.time()
        # THE NEGATIVE GUARD, BOTH HALVES, BEFORE ANYTHING ELSE.
        pending = presence.read_pending(self.store, session_id=run.session_id, now=now)
        if not pending:
            return
        view = self._one_in_view(run, face)
        if view is None:
            return
        if self._binding_disagrees(run, view.pid):
            return
        # THE STAGE IS DERIVED, NOT READ. `enrolment_wake.live_provisional` is
        # the whole of 19:06Z: the MODEL made the provisional itself, the wake
        # row stayed at `STAGE_NAME`, and Ryan's "Yes." was put through a NAME
        # extraction that could only ever return `no-name`. Whoever wrote the
        # provisional -- the model's own call or `_enrol_provisionally` below
        # -- there is an unconfirmed name for this person and the next thing
        # they say is the answer to it. The wake row's own `stage` is the
        # record of what the brain did and is no longer the gate, so the two
        # paths have nothing left to disagree about.
        held = _enrolment_wake.live_provisional(
            self.store,
            pids=(str(pending.get("pid") or ""), str(view.pid)),
            session_id=run.session_id,
            now=now,
        )
        if held is not None:
            await self._confirm_presence_wake(run, view, held, now=now)
            return
        result = await _enrolment_wake.extract(
            self.gateway,
            run.turn.text,
            tier=self.tier,
            priority=self.priority,
            run_id=run.run_id,
            session_id=run.session_id,
        )
        presence.note_extraction(self.store, session_id=run.session_id, now=now)
        if result.refused:
            presence.clear_pending(self.store, session_id=run.session_id, now=now,
                                   why="they would rather not say")
            self._enrolment_wake_ledger(run, "refused", result, pid=view.pid)
            return
        if not result.has_name:
            # Null, an ALWAYS-refused word dropped by the extraction (`anon`
            # and its kind), or a call that failed. All three leave the wake
            # pending: the question has been asked and not answered, and all
            # three leave the main turn's context untouched.
            #
            # **No system line here, ever, and that is the point of the
            # branch.** A dropped placeholder gets no spoken reason because no
            # restatement of it would be taken, and a line asking for one would
            # be a lie. The robot's own names no longer come down here at all:
            # they go to the tool and are refused out loud (below).
            outcome = "no-name" if result.ok else "failed"
            if result.dropped:
                outcome = f"refused-{result.dropped_rule or 'placeholder'}"
            self._enrolment_wake_ledger(run, outcome, result, pid=view.pid)
            return
        tool = await self._enrol_provisionally(run, result.name)
        body = tool.result if isinstance(tool.result, Mapping) else {}
        if not body.get("ok") and body.get("status") == "refused" \
                and body.get("insistable"):
            # REFUSED ONCE, OUT LOUD, AND THE MEMORY OF IT IS THE TOOL'S. Task
            # 35, closing the gap `b01908b` recorded in its own commit message:
            # route 2's extraction used to drop the robot's own names before
            # any call, so a real Rich arriving down the PRIMARY path was
            # dropped SILENTLY -- no refusal, no reason, nothing to insist
            # against -- while the same man got told why on the path the model
            # drives. The guarantee held where it was least needed.
            #
            # Nothing about the rule is implemented here. The refusal, its
            # keying (pid, then the squeezed name, session checked at lookup),
            # its 600 s expiry and its ledger row are `enrol_face`'s, in
            # `state.enrolment.refused`; this branch's whole job is to make the
            # refusal AUDIBLE, which is the one thing the tool cannot do from
            # inside a tool result the model never sees.
            #
            # The wake stays pending, so the next thing this person says is put
            # through the same extraction -- and if it is the same name again,
            # the same tool call takes it, on insistence, with its own ledger
            # row saying so. That is why the line asks for exactly one
            # restatement and asks the model NOT to call the tool itself.
            line = _enrolment_wake.REFUSED_SYSTEM_LINE.format(name=result.name)
            run.turn.system_context = (
                f"{run.turn.system_context}\n{line}" if run.turn.system_context
                else line
            )
            # The rule IS the outcome: `robot-name` today, and whatever the
            # next insistable rule is called if one is ever added. The tool_*
            # fields on the row are what separate this refusal (`tool_status:
            # refused`, `tool_rule: robot-name`) from the acceptance that may
            # follow it (`tool_status: provisional`, `tool_insisted: true`).
            self._enrolment_wake_ledger(run, str(body.get("rule") or "refused"),
                                        result, pid=view.pid, tool=tool)
            log.info("enrolment wake: %s refused %r once (%s) -- told to say it "
                     "again, on run %s", view.pid, result.name, body.get("rule"),
                     run.run_id)
            return
        if not body.get("ok"):
            # The tool refused for a reason nobody can insist past -- nobody in
            # frame any more, two people in frame, a stale snapshot, a
            # placeholder that got past the extraction, or another session
            # holding this pid's provisional. The wake stays pending and the
            # model is told nothing, because nothing it could say would change
            # the answer.
            self._enrolment_wake_ledger(run, "tool-refused", result, pid=view.pid,
                                        tool=tool)
            return
        # NOT cleared: moved on a stage. The robot has said a name back and is
        # now waiting to be agreed with, and the next thing this person says is
        # the answer to THAT question (`_confirm_presence_wake`).
        presence.mark_confirming(self.store, session_id=run.session_id,
                                 pid=str(view.pid), name=result.name, now=now,
                                 run_id=run.run_id)
        line = _enrolment_wake.SYSTEM_LINE.format(name=result.name)
        run.turn.system_context = (
            f"{run.turn.system_context}\n{line}" if run.turn.system_context else line
        )
        self._enrolment_wake_ledger(run, "enrolled", result, pid=view.pid, tool=tool)
        log.info("enrolment wake: %s enrolled provisionally as %s on run %s",
                 view.pid, result.name, run.run_id)

    async def _confirm_presence_wake(self, run: Run, view: Any,
                                     held: Mapping[str, Any], *,
                                     now: float) -> None:
        """They were asked "is that right?"; this is the brain reading the answer.

        **Why the brain and not the model.** 2026-09-12: the robot said "Ryan.
        Is that right?", Ryan said "Yes.", and the model replied "Right then.
        Ryan." and called nothing -- so the name he had agreed to sat in a
        state row until it expired and the robot asked him again. Route 2's
        first half exists because the model does not reliably make the first
        call; there was never a reason to believe it makes the second, and an
        assented name that is dropped is worse than a question never asked,
        because the person answered and watched it not take.

        Three outcomes, and the middle one is the common one:

        * **agreed** -> `enrol_face(confirmed=true)`, which is the ordinary
          tool under its own rules: the same session, a LATER run than the
          proposal (this is a later turn by construction), the provisional
          matched by name. `entities.label` is written, and only here.
        * **denied** -> the provisional is abandoned and the wake cleared.
          They said it is not their name; asking again on the next sentence
          would be the loop this whole task is about.
        * **neither** -> nothing at all happens and the wake stays pending,
          which is the design's standing rule for "asked and not answered".
        """
        presence = _presence()
        # `held` is the live provisional row itself (`live_provisional`), so
        # the name confirmed is the name actually written down and not a copy
        # of it kept somewhere else, and the pid dropped on a denial is the pid
        # it was written under.
        name = str(held.get("name") or "")
        pid = str(held.get("pid") or view.pid)
        assent = await _enrolment_wake.extract_assent(
            self.gateway,
            run.turn.text,
            name,
            tier=self.tier,
            priority=self.priority,
            run_id=run.run_id,
            session_id=run.session_id,
        )
        presence.note_extraction(self.store, session_id=run.session_id, now=now)
        result = _enrolment_wake.Extraction(name=name, ms=assent.ms, error=assent.error,
                                            raw=assent.raw)
        if assent.denied:
            # The provisional goes with the wake. "No, it's Brian" and a room
            # block that goes on saying "probably Ryan is here" for the next
            # ten minutes is the same defect this whole route is about, from
            # the other end.
            dropped = _enrolment.drop_provisional(
                self.store, pid=pid, session_id=run.session_id, now=now)
            presence.clear_pending(self.store, session_id=run.session_id, now=now,
                                   why=f"they said {name} is not their name")
            self._enrolment_wake_ledger(run, "confirm-denied", result, pid=view.pid)
            log.info("enrolment wake: %s is not %s; provisional %s", view.pid, name,
                     "dropped" if dropped else "was already gone")
            return
        if not assent.agreed:
            self._enrolment_wake_ledger(
                run, "confirm-none" if assent.ok else "confirm-failed",
                result, pid=view.pid)
            return
        tool = await self._enrol_provisionally(run, name, confirmed=True)
        body = tool.result if isinstance(tool.result, Mapping) else {}
        if not body.get("ok"):
            self._enrolment_wake_ledger(run, "confirm-tool-refused", result,
                                        pid=view.pid, tool=tool)
            return
        presence.clear_pending(self.store, session_id=run.session_id, now=now,
                               why=f"confirmed as {name}")
        line = _enrolment_wake.CONFIRM_SYSTEM_LINE.format(name=name)
        run.turn.system_context = (
            f"{run.turn.system_context}\n{line}" if run.turn.system_context else line
        )
        self._enrolment_wake_ledger(run, "confirmed", result, pid=view.pid, tool=tool)
        log.info("enrolment wake: %s confirmed as %s on run %s", view.pid, name,
                 run.run_id)

    async def _enrol_provisionally(self, run: Run, name: str, *,
                                   confirmed: bool = False) -> Any:
        """`enrol_face`, called by the brain, through the ordinary registry.

        Through the registry and not around it: the tool's guards -- the 1.5 s
        `faces.json` window and the exactly-one-attentive-unknown rule -- are
        the wall that stops this enrolling the wrong person, and a private path
        past them would be a second implementation of the only thing here that
        is load-bearing.

        `confirmed` is passed only by `_confirm_presence_wake`, and only after
        the person has been heard agreeing on a LATER turn than the proposal.
        The tool's own same-run refusal is still the thing that enforces that
        -- this passes the flag, it does not get to skip the rule, and if this
        module ever tried to confirm on the proposing run `_confirm` would
        refuse it exactly as it refuses the model.

        The `tool_calls` row is written with **this module's writer**, so the
        table distinguishes a call the brain made from a call the model asked
        for without needing a new column.
        """
        if self.tools is None or "enrol_face" not in self.tools:
            return error_result("enrol_face", "no enrolment tool is registered")
        context = ToolContext(
            store=self.store,
            gateway=self.gateway,
            session_id=run.session_id,
            run_id=run.run_id,
        )
        arguments: dict[str, Any] = {"name": name}
        if confirmed:
            arguments["confirmed"] = True
        result = await self.tools.execute(
            "enrol_face", json.dumps(arguments), context
        )
        try:
            self.store.append(
                "tool_calls",
                {
                    "run_id": run.run_id,
                    "name": result.name,
                    "arguments": result.arguments,
                    "result": result.result,
                    "ms": result.ms,
                    "error": result.error,
                },
                writer=_enrolment_wake.TOOL_WRITER,
            )
        except Exception:  # noqa: BLE001 -- accounting never costs the enrolment
            log.warning("enrolment wake: the tool_calls row was not stored",
                        exc_info=True)
        return result

    def _enrolment_wake_ledger(self, run: Run, outcome: str, result: Any, *,
                               pid: str, tool: Any = None) -> None:
        """One `ledger` row per extraction: what it cost and what it decided.

        The row carries the utterance's LENGTH and not the utterance -- the
        `turns` row already holds the words, and a second copy of what a person
        said, in a table nobody reads for that, is a copy to no purpose.
        """
        payload: dict[str, Any] = {
            "event": "enrolment_wake",
            "outcome": outcome,
            "run_id": run.run_id,
            "session_id": run.session_id,
            "pid": pid,
            "name": result.name,
            "refused": result.refused,
            "extraction_ms": round(result.ms, 1),
            "dropped": getattr(result, "dropped", "") or None,
            "dropped_rule": getattr(result, "dropped_rule", "") or None,
            "chars": len((run.turn.text or "").strip()),
            "error": result.error,
        }
        if tool is not None:
            body = tool.result if isinstance(tool.result, Mapping) else {}
            payload["tool_ok"] = bool(body.get("ok"))
            payload["tool_status"] = body.get("status") or body.get("error")
            payload["tool_ms"] = tool.ms
            # `reserved_names`' verdict, when there was one, so the refusal and
            # the acceptance-on-insistence are two rows a reader can tell apart
            # here as well as in the tool's own ledger rows.
            if body.get("rule"):
                payload["tool_rule"] = str(body.get("rule"))
            if body.get("insisted"):
                payload["tool_insisted"] = True
        try:
            self.store.append("ledger",
                              {"source": _enrolment_wake.LEDGER_SOURCE, "json": payload},
                              writer=_enrolment_wake.TOOL_WRITER)
        except Exception:  # noqa: BLE001
            log.debug("enrolment wake: the ledger row was not stored", exc_info=True)

    # ------------------------------------------------------------- the drive

    async def _drive(self, session: _Session, run: Run) -> None:
        """The run, inside its reply hold (BRIEF 598, `_reply_coming`)."""
        with self._reply_coming(session, run):
            await self._drive_turn(session, run)

    @contextlib.contextmanager
    def _reply_coming(self, session: _Session, run: Run) -> Iterator[None]:
        """BRIEF 598: THE REPLY HOLD, raised and lowered here and nowhere else.

        A run whose trigger speaks on the person's session (`REPLY_TRIGGERS`:
        his voice or web turn, a presence greeting, a social bid, a delivered
        proposal) raises `SpeechHold.reply_coming` as its drive starts --
        before its first token, which is when the audio hold rises and which
        14 of 596's 21 slow first bytes came after a Tier B call had already
        begun. A tool turn is one run, so the hold stands through the tool's
        wait and the answer's stream.

        THE ONE PLACE IT IS LOWERED is this `finally`, which every way out of
        the drive passes -- a terminal, a crash, the abort's cancel:

        * a run that failed, was cancelled or aborted, ended with nothing to
          say, or has no speaker on its session: lowered now;
        * a run that ended FINAL with a reply for a speaker: lowered at that
          reply's last audio, when the outcome recorder says the reply is over
          (`speech_outcome.RECORDER.when_over`: an audio end after the
          terminal, a dropped reply, or a terminal with nothing pending). The
          gap between the terminal and `audio.start`, where the audio hold is
          down, is covered.

        A reply whose end is never reported is dropped at the hold's own leak
        bound (`max_s`, `SpeechHold.reply_held`). Only 596's waiters read it
        (`scheduler.hold.wait_to_start`); nothing on this run waits on it.
        """
        hold = getattr(self.gateway, "ambient_hold", None)
        raise_hold = getattr(hold, "reply_coming", None)
        raised = False
        if run.turn.trigger in REPLY_TRIGGERS and callable(raise_hold):
            try:
                raised = bool(raise_hold(run.run_id))
            except Exception:  # noqa: BLE001 - a yield valve never breaks a reply
                log.exception("yield: could not raise the reply hold for %s", run.run_id)
        if raised and self.afterthought is not None:
            #: BRIEF 646 (decision 216): the afterthought check of an earlier
            #: exchange is stopped when this reply becomes certain.
            try:
                self.afterthought.on_reply_coming(run.run_id)
            except Exception:  # noqa: BLE001 - an abort never breaks a reply
                log.exception("afterthought: the stop failed for %s", run.run_id)
        if raised:
            #: DECISION 215: a deferrable Tier B call already out is aborted,
            #: so the GPU the TTS shares is free for this reply. Its owner is
            #: due again and runs after the release (`gateway.deferrable`).
            abort = getattr(self.gateway, "abort_deferrable", None)
            if callable(abort):
                try:
                    abort(reason=f"reply coming ({run.run_id})")
                except Exception:  # noqa: BLE001 - an abort never breaks a reply
                    log.exception("yield: the deferrable abort failed for %s", run.run_id)
        try:
            if run.turn.trigger in REPLY_TRIGGERS:
                #: A reply run's own calls are never deferrable work.
                with deferrable.outside():
                    yield
            else:
                yield
        finally:
            if raised:
                self._lower_reply_hold(hold, session, run)

    def _lower_reply_hold(self, hold: Any, session: _Session, run: Run) -> None:
        """`_reply_coming`'s exit: now, or at the reply's last audio. Never
        raises; a lowering that cannot be deferred happens now."""
        run_id = run.run_id

        def over() -> None:
            hold.reply_over(run_id, "last audio")

        try:
            spoken = (run.finalized and run.state is RunState.FINAL
                      and bool((run.text or "").strip())
                      and self._progress_for(session.session_id) is not None)
            if spoken:
                from ..mind_loop import speech_outcome

                speech_outcome.RECORDER.when_over(run_id, over)
                return
            hold.reply_over(run_id, f"run {run.state.wire}")
        except Exception:  # noqa: BLE001 - the hold is lowered, never leaked
            log.exception("yield: lowering the reply hold for %s", run_id)
            with contextlib.suppress(Exception):
                hold.reply_over(run_id, "lowered on a fault")

    async def _drive_turn(self, session: _Session, run: Run) -> None:
        """Persist, ack, stream, finalize -- in that order (`engine.py:966-1137`).

        A crash anywhere here would otherwise wedge the session's active slot
        for good, so the whole body is guarded and ends in `ERROR` with reason
        `drive-crash` (the S1 done-callback of `engine.py:811-827`, folded into
        the coroutine because there is no fire-and-forget consumer here).
        """
        try:
            self._append_run_row(run, RunState.PENDING)
            # Task 32 Part C.1, and it has to be HERE: before the turn row, so
            # the binding's `seq_floor` is this turn's own sequence and the
            # `user_message` frame below can read the name off it; and as close
            # to the utterance as the drive allows, because what it reads is
            # only good for 1.5 s (`brain/turn/binder.py`).
            # Part C.2: the turn's sequence is minted HERE, before the bind,
            # because it is half of the binding key and all of `seq_floor`.
            # `_persist_user_turn` reuses this number rather than taking a new
            # one, so the key, the floor, the `turns` row and the
            # `user_message` frame are one integer and not four.
            run.user_seq = self._next_turn_seq(run.session_id)
            face = self.bind_speaker_to_face(run.turn, turn_seq=run.user_seq)
            # Task 32 route 2, the recording half: a dwell wake that reaches
            # the model is a question the robot has just asked, and the row
            # that says so is written here rather than in `mind_presence`,
            # because THIS is the path every submitter shares -- the mind
            # loop's tick, the replay gate, and anything later.
            self._note_presence_wake(run)
            if run.turn.trigger == INNER_LIFE_TRIGGER:
                #: BRIEF 600 (planning's ruling 1): a pass's observation is
                #: written by the run that completes (`_finalize`), so a pass
                #: a reply took writes nothing. Its prompt is built from the
                #: turn, never from the row.
                run.user_turn_deferred = True
                user_turn_id = None
                #: BRIEF 896: no admission row; the span starts where it would.
                self._start_submit_legs(run)
            else:
                run.user_seq, user_turn_id = self._persist_user_turn(run)
                # Task 45: if the submitter rewrote a mishearing of the
                # robot's own name, the microphone's words go to the ledger
                # now that the row they belong to has an id.
                self._record_name_fixup(run.turn, user_turn_id, run_id=run.run_id)
            # `label_for` reads the binding this turn just wrote, on this
            # turn's key. Nothing else can read it, and it reads nothing else.
            # Task 40 gx10-1 Part B: resolved HERE, once, and kept on the run
            # -- the `user_message` frame below and every request
            # `_messages_for` builds for this turn (first, each paced burst,
            # each post-tool continuation) are then the same answer to "who is
            # speaking", and the model stops being told `speaker_1`.
            self._speaker_label(run)
            # The ack is pre-delta and synchronous (`engine.py:1028-1030`).
            self._emit(session, run, frames.user_message_ack(run.turn.client_msg_id, run.run_id))
            if run.turn.text:
                self._emit(
                    session,
                    run,
                    frames.user_message(
                        run_id=run.run_id,
                        text=run.turn.text,
                        # Contract 4.2/4.10: `speaker` is the RAW tag on the
                        # wire and `label` is the resolved name beside it. The
                        # frame was already right; it now reads the run's one
                        # resolution rather than making a second lookup of its
                        # own.
                        speaker=run.turn.speaker,
                        label=self._speaker_label(run),
                        seq=run.user_seq,
                        via=run.turn.via,
                        trigger=run.turn.trigger,
                        client_msg_id=run.turn.client_msg_id,
                    ),
                )
            # Store contract rule 6: the vector is written AFTER its source
            # row, and it is fire-and-forget -- an embed that fails costs a
            # vector, never the turn (`bench/11/partC/ASSEMBLY-NOTE.md`).
            if user_turn_id is not None:
                self._embed_row(run, user_turn_id, run.turn.text)
            #: BRIEF 727 (b): what a head question is checked against, read
            #: and embedded now, beside recall, never on the reply's path.
            self._prepare_asked(run)
            # Recall: after the ack (so the ack is never delayed by it) and
            # before the first request (so a paced reply's every burst carries
            # the same block). p95 is 7 ms on this store, 60 ms at 50,000 rows,
            # against a 0.4 s budget (`bench/11/partC/recall-timing.txt`).
            #: BRIEF 641: his turn asking what is on its mind has its section's
            #: reads taken on a worker thread WHILE recall runs, so the reply
            #: waits on nothing but the section's tokens (decision 216).
            asked = self._start_invited_reads(run)
            #: BRIEF 645 (spec 4.1): the early judgement starts HERE, at his
            #: turn's commit, beside the reply and never ahead of it: nothing
            #: below waits on it (decision 216). A kept result on this turn's
            #: subject is read while recall runs.
            kept = self._start_late(session, run, user_turn_id)
            #: BRIEF 896: each wait below is its own `commit_to_submit` leg.
            _enter_leg(run, "recall_wait_ms")
            await self._prepare_recall(
                run, exclude=(("turns", user_turn_id),) if user_turn_id is not None else ())
            _enter_leg(run, "late_wait_ms")
            if self.late_context is not None:
                self.late_context.recall_done(run)
            if kept is not None:
                with contextlib.suppress(Exception):
                    await kept
            _enter_leg(run, "invited_wait_ms")
            if asked is not None:
                run.invited_mind = await self._invited_reads_done(asked)
            _enter_leg(run, "presence_wake_ms")
            # Task 32 route 2, the answering half. After recall, so the ack and
            # the `user_message` frame are already out and nothing the person
            # sees waits on it; before `_stream`, because the one system line
            # it may add has to be in the context `_messages_for` builds.
            await self._answer_presence_wake(run, face)
            _enter_leg(run, "history_gate_ms")
            #: BRIEF 398: this turn's directives join the vote of every
            #: spoken robot turn for `directive_echo.RECENT_S`, on any session.
            self.recent_directives.note(run.turn.directives)
            gate = self.history_gate
            if gate is not None:
                #: BRIEF 600: the one wait decision 216 allows a reply.
                await gate(run.session_id)
            _enter_leg(run, "setup_ms")
            try:
                state, reason = await self._stream_his(session, run)
            except _asked.AskedAgain as hit:
                state, reason = await self._retry_asked_again(session, run, hit)
            if run.directive_refusal is not None:
                state, reason = await self._retry_without_directive(
                    session, run, state, reason)
            await self._finalize(session, run, state, reason)
        except asyncio.CancelledError:
            # `abort` cancelled us; it owns the terminal frame.
            raise
        except Exception as exc:  # noqa: BLE001 - a crash must still terminate the run
            log.exception("run %s crashed in the drive path", run.run_id)
            run.error = f"{type(exc).__name__}: {exc}"
            await self._finalize(session, run, RunState.ERROR, "drive-crash")

    async def _retry_without_directive(
        self, session: _Session, run: Run, state: RunState, reason: str
    ) -> tuple[RunState, str]:
        """BRIEF 398 (2): the refused reply's row, and ONE retry without it.

        The attempt that restated a directive released nothing (`_flush_hold`
        took the reply out of the hold before the flush), so it ended SILENT
        with no delta. This writes its `speech.refused_directive` row, then
        runs the turn ONCE MORE on the same run with the refused directive
        removed from what the model is shown -- the note, the system context
        and `Turn.directives` -- and that reply goes through the same vote.
        Refused again, nothing is said: the second row says so and the run
        ends SILENT. One run, one terminal, one assistant row: whoever awaits
        this run (`l4.words`, `deliver`) reads the reply that was spoken, or
        nothing.

        NO RETRY when the refused attempt ran a tool. The retry starts the
        reply from the top, and a tool that changed the world would run twice;
        the refusal stands and nothing is said, which is the brief's "else".
        """
        refusal = run.directive_refusal
        retry = (run.directive_attempt == 1 and not run.tool_calls_made)
        self._record_refused_directive(run, refusal, retried=retry)
        directive_echo.COUNTS.note_refused()
        run.directive_refusal = None
        run.directive_refused_text = ""
        if not retry:
            return state, reason
        directive_echo.COUNTS.note_retried()
        removed = refusal.directive if refusal.from_turn else ""
        turn = run.turn
        run.turn = dataclasses.replace(
            turn,
            text=directive_echo.strip_directive(turn.text, removed) or "",
            system_context=directive_echo.strip_directive(turn.system_context, removed) or None,
            directives=tuple(d for d in turn.directives if d != removed),
        )
        run.directive_attempt = 2
        self._restart_attempt(run)
        state, reason = await self._stream(session, run)
        if run.directive_refusal is not None:
            self._record_refused_directive(run, run.directive_refusal, retried=False)
            directive_echo.COUNTS.note_refused()
            run.directive_refusal = None
            run.directive_refused_text = ""
        return state, reason

    def _restart_attempt(self, run: Run) -> None:
        """The reply's per-attempt state cleared, so the run can be streamed
        again from the same prompt (BRIEF 398's retry, BRIEF 534's)."""
        run.text = ""
        run.tool_messages = []
        run.pending_tool_calls = []
        run.tool_iterations = 0
        run.echo = None
        self._holds.pop(run.run_id, None)
        think = self._thinks.get(run.run_id)
        if think is not None:
            think.restart()

    # ------------------------------------------------ BRIEF 727 (b): asked again

    def _prepare_asked(self, run: Run) -> None:
        """At his turn's commit: the session's resolved voiced questions read
        and embedded as a task (`asked_again.Checker.prepare`). Never raises."""
        checker = self.asked_again
        if checker is None:
            return
        try:
            if self._late_serves(run):
                checker.prepare(run.run_id)
        except Exception:  # noqa: BLE001 - a check unprepared is a check later
            log.debug("asked again: nothing prepared for %s", run.run_id, exc_info=True)

    def _asked_guard_for(self, run: Run) -> Any:
        """This run's guard over its opening, made on its first released text:
        his voice or web turn (`_late_serves`), the first attempt, nothing of
        the reply out yet. None otherwise (and for good, once decided)."""
        if run.run_id in self._asked_guards:
            return self._asked_guards[run.run_id]
        guard = None
        try:
            if (self.asked_again is not None and not run.asked_retried
                    and not run.text and not run.seq and self._late_serves(run)):
                guard = _asked.HeadGuard()
        except Exception:  # noqa: BLE001 - no guard is the reply as it was
            guard = None
        self._asked_guards[run.run_id] = guard
        return guard

    def _asked_feed(self, run: Run, text: str) -> str:
        """Text on its way to the voice, through the opening's guard."""
        if not text:
            return text
        guard = self._asked_guard_for(run)
        if guard is None or not guard.active:
            return text
        return guard.feed(text)

    def _asked_unchecked(self, session: _Session, run: Run) -> str:
        """A stretch ended where no check can be awaited (a tool call, the
        terminal's synchronous flush): what the guard holds goes on as it is."""
        guard = self._asked_guards.get(run.run_id)
        if guard is None or not guard.active:
            return ""
        return self._onward(session, run, guard.release())

    async def _settle_asked(self, session: _Session, run: Run, *, final: bool = False) -> str:
        """BRIEF 727 (b): settle the opening's guard. `final`: the stream ended,
        so what it holds is decided now. A question it holds is checked
        (`Checker.check`, the embed on the gateway's worker thread): a miss
        sends the held text on (returned, as `_consume` returns what it
        emitted); a hit drops it, closes the stream and raises `AskedAgain`
        out of the attempt, before any audio. Returns "" otherwise."""
        guard = self._asked_guards.get(run.run_id)
        if guard is None or not guard.active:
            return ""
        if final and not guard.waiting:
            out = guard.finish()
            if out:
                return self._onward(session, run, out)
        if not guard.waiting:
            return ""
        t0 = time.perf_counter()
        hit, cost = await self.asked_again.check(run.run_id, guard.question)
        cost["check_ms"] = round((time.perf_counter() - t0) * 1000, 3)
        if run.finalized or self._closed:
            guard.drop()
            return ""
        self._record_asked(run, guard.question, hit, cost)
        if hit is None:
            return self._onward(session, run, guard.release())
        dropped = guard.drop()
        stream = session.stream
        if stream is not None:
            with contextlib.suppress(Exception):
                await stream.aclose()
        raise _asked.AskedAgain(hit, dropped)

    def _record_asked(self, run: Run, question: str, hit: Any,
                      cost: Mapping[str, Any]) -> None:
        """One `asked_again` row per check (`source='gateway'`): the head
        question, the outcome, what it was compared with and what it cost.
        A record never costs the turn."""
        try:
            asked = hit.asked if hit is not None else None
            self.store.append("ledger", {"source": "gateway", "json": {
                "event": _asked.EVENT, "run_id": run.run_id, "session_id": run.session_id,
                "outcome": _asked.OUTCOME_HIT if hit is not None else _asked.OUTCOME_MISS,
                "question": question, "score": getattr(hit, "score", None),
                "asked": asked.question if asked else None,
                "asked_key": asked.key if asked else None,
                "asked_at": asked.at if asked else None,
                "answer": asked.answer if asked else None,
                "how": asked.how if asked else None,
                **dict(cost)}}, writer=self.writer)
        except Exception:  # noqa: BLE001 - a record never costs the turn
            log.debug("asked_again row failed for %s", run.run_id, exc_info=True)

    async def _retry_asked_again(self, session: _Session, run: Run,
                                 hit: Any) -> tuple[RunState, str]:
        """BRIEF 727 (b): THE HIT'S ONE MORE REQUEST. Nothing of the attempt
        reached the voice (`_settle_asked` raised before any delta of it). The
        reply is requested once more on the same run with one tail line
        (`asked_again.line_for`: what it asked, when, and his words), riding
        the run's late tail so the request carries it where 645's results
        ride. That attempt is not checked again; it is the reply."""
        line = _asked.line_for(hit.hit, getattr(self.asked_again, "tz", None))
        held = _late_tail_of(self, run)
        self._restart_attempt(run)
        run.asked_retried = True
        run.prompt_base = None
        #: BRIEF 877: the tail keeps its views' page ids across the join.
        run.late_tail = (carrying(f"{held}\n\n{line}", views_of(held)) if held
                         else line)
        self._asked_guards.pop(run.run_id, None)
        return await self._stream_his(session, run)

    @staticmethod
    def _recovers(run: Run) -> bool:
        """BRIEF 534: a VOICE turn of his. `turns.source` is the one definition
        of whose turn it is; the robot's own paths and the web are not."""
        return _turn_source(run.turn) == "voice"

    @staticmethod
    def _no_retry(run: Run) -> str | None:
        """Why this failed attempt is not tried again, or None.

        `tool_ran`: a retry starts the reply from the top and a tool that
        changed the world would run twice. `engine_down`: the connect was
        refused or timed out (`TierUnavailable`, `TIER_NOT_ANSWERING`), so the
        engine is not in a state to take one."""
        if run.tool_calls_made:
            return "tool_ran"
        if TIER_NOT_ANSWERING in (run.error or ""):
            return "engine_down"
        return None

    async def _attempt(self, session: _Session, run: Run) -> tuple[RunState, str]:
        """`_stream`, with a crash inside it (the prompt build, a consumer)
        returned as the ERROR `_drive` would have finalized it with."""
        try:
            return await self._stream(session, run)
        except (asyncio.CancelledError, _asked.AskedAgain):
            raise
        except Exception as exc:  # noqa: BLE001 - the drive's own guard, one level down
            log.exception("run %s crashed in its stream", run.run_id)
            run.error = f"{type(exc).__name__}: {exc}"
            return RunState.ERROR, "drive-crash"

    async def _stream_his(self, session: _Session, run: Run) -> tuple[RunState, str]:
        """BRIEF 534: his voice turn's stream, with one retry and the line.

        BEFORE ANY AUDIO is `run.seq == 0`: no delta of this run has been
        emitted, so nothing of it reached the voice socket, TTS or him. Any
        delta (the model's head, a tool's spoken placeholder) means the reply
        may be in his ears, and a failure then stops where it is: half a reply
        and then an apology is worse.

        THE RETRY is the same run: same run id, same user row and `turn_seq`
        (`_drive` wrote them before the first attempt and they are not written
        again), same slot in the session, so the depth-1 queue still waits
        behind it and his new speech still merges into it or barges it --
        `abort` cancels this task wherever it is, and the run ends ABORTED with
        nothing said. One retry, at once: no clock is added.

        THE LINE is `LOST_LINE` as this run's reply (`_say_lost_line`).
        """
        if not self._recovers(run):
            return await self._stream(session, run)
        #: BRIEF 842 (1): what he said while Tier A was down rides this run's
        #: late tail (`_held_note`), and leaves the session once it is read.
        run.held_words = tuple(session.held)
        state, reason = await self._attempt(session, run)
        if state is not RunState.ERROR or run.seq or run.finalized or self._closed:
            self._release_held(session, run, state)
            return state, reason
        causes = [run.error or reason]
        spell = self._engine_down_spell(run)
        if spell is not None:
            return self._say_offline(session, run, causes, spell)
        why_not = self._no_retry(run)
        if why_not is None:
            self._restart_attempt(run)
            run.error = None
            state, reason = await self._attempt(session, run)
            if state is not RunState.ERROR:
                run.recovered = f"retried:{causes[0]}"
                self._record_recovery(run, causes, retried=True, why_not=None,
                                      outcome="answered")
                return state, reason
            causes.append(run.error or reason)
            if run.seq or run.finalized or self._closed:
                self._record_recovery(run, causes, retried=True, why_not=None,
                                      outcome="nothing")
                return state, reason
        return self._say_lost_line(session, run, causes, retried=why_not is None,
                                   why_not=why_not)

    def _say_lost_line(self, session: _Session, run: Run, causes: list[str], *,
                       retried: bool, why_not: str | None) -> tuple[RunState, str]:
        """`LOST_LINE` as the run's reply: one delta through `_emit_delta` (the
        path `_speak_placeholder` takes), so the voice socket speaks it as it
        speaks any reply, `_finalize` writes it as the assistant row, and the
        speech outcome lands on that row. The run ends FINAL with
        `LOST_LINE_REASON`; the `runs` row's `error` keeps the cause."""
        self._restart_attempt(run)
        run.directive_refusal = None
        run.directive_refused_text = ""
        if run.ttft_ms is None:
            run.ttft_ms = int((self.clock.now() - run.started_at) * 1000)
            run.state = RunState.STREAMING
            self._append_run_row(run, RunState.STREAMING)
        run.text = LOST_LINE
        self._emit_delta(session, run, LOST_LINE)
        run.recovered = f"lost_line:{causes[-1]}"
        self._record_recovery(run, causes, retried=retried, why_not=why_not, outcome="line")
        return RunState.FINAL, LOST_LINE_REASON

    def _tier_down(self, run: Run) -> bool:
        """BRIEF 849b: the gateway's down spell holds for this run's tier
        (`ModelGateway.engine_down`). False when it keeps no such state."""
        reader = getattr(self.gateway, "engine_down", None)
        if not callable(reader):
            return False
        try:
            spell = reader(getattr(run, "tier", None) or self.tier)
        except Exception:  # noqa: BLE001 - an unreadable state is not "down"
            return False
        return isinstance(spell, int) and not isinstance(spell, bool)

    def _engine_down_spell(self, run: Run) -> int | None:
        """BRIEF 842 (1): the gateway's down spell for this run's tier, when
        Tier A is KNOWN down -- its own state (`ModelGateway.engine_down`), a
        stopped or loading engine -- and the failed attempt ran no tool. None
        for a gateway that keeps no such state: such a run keeps `LOST_LINE`."""
        if run.tool_calls_made:
            return None
        reader = getattr(self.gateway, "engine_down", None)
        if not callable(reader):
            return None
        try:
            spell = reader(getattr(run, "tier", None) or self.tier)
        except Exception:  # noqa: BLE001 - an unreadable state is not "down"
            log.debug("engine_down unreadable for %s", run.run_id, exc_info=True)
            return None
        return spell if isinstance(spell, int) and not isinstance(spell, bool) else None

    def _hold_words(self, session: _Session, run: Run) -> None:
        """BRIEF 842 (1): his words, kept for the first real reply. Newest kept
        within `HELD_MAX_CHARS`."""
        text = " ".join(str(run.turn.text or "").split())
        if not text:
            return
        session.held.append((self._speaker_label(run) or USER_LABEL, text))
        while len(session.held) > 1 and sum(len(t) for _, t in session.held) > HELD_MAX_CHARS:
            session.held.pop(0)

    @staticmethod
    def _release_held(session: _Session, run: Run, state: RunState) -> None:
        """BRIEF 842 (1): the held words this run carried leave the session
        once a reply read them (FINAL, or a SILENT the model chose)."""
        carried = getattr(run, "held_words", ())
        if not carried or state not in (RunState.FINAL, RunState.SILENT):
            return
        if tuple(session.held[:len(carried)]) == tuple(carried):
            del session.held[:len(carried)]

    def _say_offline(self, session: _Session, run: Run, causes: list[str],
                     spell: int) -> tuple[RunState, str]:
        """BRIEF 842 (1): his turn with Tier A known down. The first of the
        spell is answered with `OFFLINE_NOTICE`, spoken as `_say_lost_line`
        speaks its line; each later one ends SILENT with `OFFLINE_ACK` on its
        row (no delta, so nothing reaches TTS) and the body's glance. His words
        are held either way. No retry: the engine is not there to take one."""
        self._restart_attempt(run)
        run.directive_refusal = None
        run.directive_refused_text = ""
        self._hold_words(session, run)
        if session.offline_told != spell:
            session.offline_told = spell
            if run.ttft_ms is None:
                run.ttft_ms = int((self.clock.now() - run.started_at) * 1000)
                run.state = RunState.STREAMING
                self._append_run_row(run, RunState.STREAMING)
            run.text = OFFLINE_NOTICE
            self._emit_delta(session, run, OFFLINE_NOTICE)
            run.recovered = f"offline_notice:{causes[-1]}"
            self._record_recovery(run, causes, retried=False, why_not="engine_down",
                                  outcome="offline_notice", line=OFFLINE_NOTICE)
            return RunState.FINAL, OFFLINE_NOTICE_REASON
        run.text = OFFLINE_ACK
        run.recovered = f"offline_ack:{causes[-1]}"
        hook = self.quiet_ack
        if hook is not None:
            try:
                hook(run)
            except Exception:  # noqa: BLE001 - a glance never costs the turn
                log.debug("quiet_ack failed for %s", run.run_id, exc_info=True)
        self._record_recovery(run, causes, retried=False, why_not="engine_down",
                              outcome="offline_ack")
        return RunState.SILENT, OFFLINE_ACK_REASON

    async def _stall_line(self, session: _Session, run: Run) -> None:
        """BRIEF 534: the stall watchdog on his voice turn before any audio.
        `abort`'s order -- cancel the drive, close the stream -- then the line
        instead of ABORTED. No retry: an engine silent for `stall_timeout_s`
        is not in a state to take one. An abort that lands meanwhile owns the
        run (it bumped the generation), and this stands down."""
        generation = session.generation
        stream = session.stream  # before the cancel: see `abort`
        task = session.task
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        if stream is not None:
            with contextlib.suppress(Exception):
                await stream.aclose()
        if (run.finalized or session.active is not run or self._closed
                or session.generation != generation):
            return
        run.error = f"stall-timeout: no provider event in {self.stall_timeout_s:.0f} s"
        state, reason = self._say_lost_line(session, run, [run.error], retried=False,
                                            why_not="stall")
        await self._finalize(session, run, state, reason)

    def _record_recovery(self, run: Run, causes: list[str], *, retried: bool,
                         why_not: str | None, outcome: str,
                         line: str | None = None) -> None:
        """One `turn_recovery` row (`RECOVERY_EVENT`). Never raises."""
        why.write_row(self.store, {
            "event": RECOVERY_EVENT,
            "run_id": run.run_id,
            "session_id": run.session_id,
            "trigger": run.turn.trigger,
            "via": run.turn.via,
            "causes": [str(c)[:300] for c in causes],
            "retried": retried,
            "why_not": why_not,
            "outcome": outcome,
            "line": LOST_LINE if outcome == "line" else line,
            "tool_calls": run.tool_calls_made,
        }, writer=self.writer)

    def _record_refused_directive(self, run: Run, refusal: Any, *, retried: bool) -> None:
        """One `speech.refused_directive` row (`directive_echo.ROW_WRITES`)."""
        reply = run.directive_refused_text or ""
        try:
            self.store.append(
                "ledger",
                {
                    "source": directive_echo.SOURCE,
                    "json": {
                        "event": directive_echo.EVENT,
                        "run_id": run.run_id,
                        "session_id": run.session_id,
                        "trigger": run.turn.trigger,
                        "attempt": run.directive_attempt,
                        "retried": retried,
                        "phrase": refusal.phrase,
                        "directive_chars": len(refusal.directive),
                        "from_turn": refusal.from_turn,
                        "reply": reply.strip()[:directive_echo.REPLY_CLIP],
                        "reply_chars": len(reply.strip()),
                        "shared": refusal.shared,
                        "contain": refusal.contain,
                    },
                },
                writer=self.writer,
            )
        except Exception:  # noqa: BLE001 - a record is never worth the turn
            log.debug("the speech.refused_directive row could not be written",
                      exc_info=True)

    async def _stream(self, session: _Session, run: Run) -> tuple[RunState, str]:
        """The tool loop around the reply. Returns the terminal this run earned.

        Task 12 Part B, and `REWRITE-PLAN.md:431-432` in full: "Tool loop is
        always engine-driven (OpenAI-style function calling). Eight iterations
        max. Tool errors are results, never exceptions."

        **The shape.** The turn's function definitions are rendered ONCE, from
        the registry, before the first request (`_tool_specs`); RRRobot
        re-computed them per stream in one loop and cached them at build in the
        other, and neither is right for a family that comes and goes with an
        integration's probe (`docs/rules/archive/tools-rrrobot-2026-09-06.md` section 2, last row
        but one). Then, per pass:

        1. one request (`_stream_once`, which is the whole of the pre-tool
           engine: continuous, paced, or the first-clause hold);
        2. the gateway yields its `tool_call` deltas complete, at the end of
           the stream, and `_consume` has emitted the contract's `tool_call`
           frame for each and queued it on the run;
        3. if there are none, the turn is over and this pass's terminal is the
           run's;
        4. otherwise every call is executed under its own `timeout_s`, one
           assistant message carrying this pass's text AND all of its
           `tool_calls` is appended, then one `tool` message per result, and
           the loop goes round.

        **The cap, and what RRRobot never did.** `max_tool_iterations` (8)
        bounds step 4 (BRIEF 621: a private pass's `max_pass_tool_iterations`,
        16, bounds its own; `iteration_bound`). When it is reached the loop
        does NOT simply stop with
        whatever was spoken -- which is what both of RRRobot's loops do
        (`docs/rules/archive/tools-rrrobot-2026-09-06.md` T2, `engine.py:1232-1235`,
        `cortex_resident.py:188`) -- it issues one more request with **no
        `tools` field at all**, so the model has to answer with what it has.
        `final_no_tools` on the ledger row says that happened.

        **Errors.** A tool that raises, times out, is unknown, or was
        withdrawn mid-turn comes back as a result string and the loop
        continues; a *provider* error ends the turn, because a dead engine is
        a run failure and not something the model can narrate
        (`docs/rules/archive/tools-rrrobot-2026-09-06.md` section 2, "Provider errors are not
        results").

        **Interaction with the paced and hold modes**, which is this slice's
        own decision and is recorded in `docs/results/12-brain-slice-3.md`:
        *a tool call ends the current request normally, the tool runs, and the
        continuation after tools resumes on the CONTINUOUS path.* So in
        `first_clause_hold` -- the live mode -- request 1 still ends at the
        first clause and decode is still held for the first audio chunk; if
        the continuation then asks for a tool, the tool runs and the reply
        after it streams in one request with no second hold. The hold exists
        to put the first audible clause in front of the reply, and the first
        clause of this turn has already been spoken by then; a second hold
        would be a four-second pause in the middle of a sentence. `run.bursts`
        keeps counting across the whole turn, so the `decode_pacing` ledger row
        of a turn that used tools shows the post-tool requests too.

        A `tool_call` that arrives on an ABORTED request 1 is lost rather than
        executed, and that is a property of the abort, not a choice here: the
        gateway assembles tool-call fragments and yields them when the stream
        ends, and `_one_request` closes the stream at the clause boundary
        before that. It costs nothing in practice -- the tool call follows the
        model's spoken placeholder, so it lands on the continuation, which is
        exactly what the live flip probe recorded
        (`bench/11/addendum/flip/probe-hold.txt`).
        """
        run.tool_specs = self._tool_specs(run)
        run.tools_offered = len(run.tool_specs or ())
        #: BRIEF 759 (a): what a private pass's tools-free steps still show.
        if getattr(run.turn, "pass_kind", None):
            run.shown_tools = run.tool_specs
        if not run.tool_specs:
            # No tools offered: the request carries no `tools` field (the
            # gateway omits a falsy one) and there is no loop to run. This is
            # the byte-identical pre-slice path -- unless the model calls a
            # tool anyway, which brief 554 answers with one more step.
            run.tools_free_cause = TOOLS_FREE_EMPTY
            mark, dropped = len(self._written(run)), run.tool_deltas_dropped
            state, reason = await self._stream_once(session, run)
            state, reason = await self._answer_without_tools(
                session, run, state, reason, mark=mark, dropped=dropped)
            return await self._close_pass(session, run, state, reason)
        try:
            state, reason = await self._tool_loop(session, run)
            state, reason = await self._late_answer(session, run, state, reason)
            #: BRIEF 670 serves his turns only (`_late_serves`), 657 a
            #: private pass only, so at most one of the two steps is taken.
            state, reason = await self._answer_after_calls(session, run, state, reason)
            return await self._close_pass(session, run, state, reason)
        finally:
            self._continuing.discard(run.run_id)
            self._record_tool_loop(run)
            self._record_promise(run)
            self._record_echo_guard(run)

    def token_bound(self, run: Run) -> int:
        """BRIEF 657: a request's `max_tokens` for THIS run: a private pass's
        own (`max_pass_tokens`, 1,024), its closing step's (160), else the
        voice turn's `max_tokens`, which this does not move."""
        if getattr(run, "pass_closing", False):
            return PASS_CLOSING_TOKENS
        if getattr(getattr(run, "turn", None), "pass_kind", None):
            return self.max_pass_tokens
        return self.max_tokens

    def iteration_bound(self, run: Run) -> int:
        """BRIEF 621: the tool loop's bound for THIS run: a private pass's own
        (`max_pass_tool_iterations`, 16) when its turn is one
        (`Turn.pass_kind`), else the voice turn's `max_tool_iterations`."""
        if getattr(getattr(run, "turn", None), "pass_kind", None):
            return self.max_pass_tool_iterations
        return self.max_tool_iterations

    async def _tool_loop(self, session: _Session, run: Run) -> tuple[RunState, str]:
        """`_stream_once` until the model stops asking for tools, or the cap."""
        specs = run.tool_specs
        bound = self.iteration_bound(run)
        while True:
            with_tools = run.tool_iterations < bound
            run.tool_specs = specs if with_tools else None
            run.tools_free_cause = None if with_tools else TOOLS_FREE_FINAL
            mark, dropped = len(self._written(run)), run.tool_deltas_dropped
            run.late_pass_mark = mark
            state, reason = await self._stream_once(session, run)
            calls, run.pending_tool_calls = run.pending_tool_calls, []
            if not with_tools:
                # The cap's final turn: it was offered nothing, so whatever it
                # said is the reply, and any tool call it invented anyway (Tier
                # A does invent them, see `_consume`) is dropped -- and, since
                # brief 554, answered with one more tools-free step.
                run.tool_final_no_tools = True
                return await self._answer_without_tools(
                    session, run, state, reason, mark=mark, dropped=dropped)
            if (not calls and run.late_fold is not None and state is not RunState.ERROR
                    and not run.finalized and not self._closed
                    and reason != "structural-silence"):
                #: BRIEF 645 (spec 5): THE FOLD, a tool lap the model did not
                #: ask for. The stream ended at a sentence boundary; the lap
                #: is counted against the same bound.
                if self._fold_lap(run, mark):
                    if run.tool_iterations >= bound:
                        run.tool_cap_hit = True
                        run.tool_messages.append(
                            {"role": "user",
                             "content": TOOL_CAP_SPENT.format(max_iterations=bound)})
                    self._arm_watchdog(session, run)
                    continue
            if not calls and run.claim_owed and state is RunState.FINAL \
                    and not run.finalized and not self._closed:
                #: BRIEF 790 (3): the claimed write, held, re-asked once.
                self._continue_claim(run, mark)
                self._arm_watchdog(session, run)
                continue
            if not calls and self._promise_owed(run, state, reason):
                #: BRIEF 670 (1): the lap a promise is owed, once.
                self._continue_promise(run, mark)
                self._arm_watchdog(session, run)
                continue
            if state is RunState.ERROR or run.finalized or self._closed or not calls:
                return state, reason
            if reason == "structural-silence":
                # The head was the whole-turn decline (rules 4). A turn the
                # model chose not to speak does not then spend tool calls, and
                # a later iteration's deltas would break "a `silent` run has
                # zero deltas" (invariant 4). The calls are dropped, with their
                # `tool_call` frames already broadcast.
                return state, reason
            run.tool_iterations += 1
            run.tool_calls_made += len(calls)
            run.tool_names.extend(str(c.name or "") for c in calls)
            # The dead-air backstop, BEFORE the assistant message is built, so
            # a line the robot says is a line the model is shown it said.
            self._speak_placeholder(session, run, calls)
            assistant = self._assistant_tool_message(run, calls, self._written(run)[mark:])
            run.tool_messages.append(assistant)
            # The run stays WATCHED across its tools (the 6.1 additions of
            # 2026-09-06). The watchdog is an inactivity timer, and until this
            # line every streaming path disarmed it in its own `finally`, so a
            # tool ran with no watchdog at all: a run was unwatched from the
            # end of the request that asked for the tool to the start of the
            # one that read its result, and only `Tool.timeout_s` bounded it.
            # `_execute_tool` hands the tool a `progress` hook that re-arms
            # this, so a tool that is streaming its own model call ticks on
            # every delta (`tools/deep_think.py`) and a tool that has genuinely
            # stopped does not.
            self._arm_watchdog(session, run)
            for index, call in enumerate(calls):
                truncated = _bad_arguments(call.arguments_json)
                if truncated is None:
                    result = await self._execute_tool(session, run, call)
                else:
                    # Task 12 Part E, turn 6 (`r47c30d30532b`): a tool call cut
                    # off by a token ceiling arrives with unterminated JSON.
                    # The registry would report the parse error as this tool's
                    # result, which is right, but the model must ALSO be able
                    # to tell "your call was cut off, make it again" from "your
                    # arguments were wrong" -- and, above all, the malformed
                    # `arguments` must never reach the next request, which is
                    # what `_assistant_tool_message` now sanitises.
                    run.tool_truncated += 1
                    log.warning(
                        "run %s: the %s call arrived truncated (%s); it was not executed",
                        run.run_id,
                        call.name,
                        truncated,
                    )
                    result = error_result(
                        call.name,
                        TRUNCATED_CALL.format(name=call.name, detail=truncated),
                        arguments=call.arguments_json,
                    )
                run.tool_ms += result.ms
                #: TASK 177. Counted off the RESULT'S FLAG, never off its
                #: message text, and counted here rather than at the refusal
                #: site so a refusal from any caller of the registry lands in
                #: the same number. A fail-open path that writes no row is a
                #: degradation whose only symptom is an absence (CLAUDE.md's
                #: five instances); this one is a refusal, and it writes.
                if getattr(result, "refused_read_only", False):
                    run.tool_refused_read_only += 1
                run.tool_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": _tool_call_id(call, run.tool_iterations, index),
                        "content": result.content(),
                    }
                )
                self._record_tool_call(run, call, result)
            self._tell_it_was_said(run, assistant)
            if getattr(run.turn, "silence_ruled", None) == SILENCE_NOT_FOR_ME:
                #: BRIEF 904 (a): the reply read the line as not for it --
                #: nothing more is said, no further pass is asked for.
                return state, reason
            #: BRIEF 670: the pass after a tool opens its own head (515's
            #: classification), so planning after a spoken placeholder ("One
            #: sec." then "He wants it gone. I should ...") is not spoken.
            self._new_think_pass(run)
            if run.tool_iterations >= bound:
                run.tool_cap_hit = True
                #: 290 step 3. Appended HERE, with the tool results of the
                #: iteration that spent the cap, so the final pass's request
                #: carries it; appending at the top of the next lap would
                #: race the `not with_tools` return above.
                run.tool_messages.append(
                    {"role": "user",
                     "content": PASS_NO_LOOKUP if run.turn.pass_kind else
                     TOOL_CAP_SPENT.format(max_iterations=bound)})
            # A tool that took seconds is not the provider stalling.
            self._arm_watchdog(session, run)

    async def _answer_without_tools(
        self, session: _Session, run: Run, state: RunState, reason: str, *,
        mark: int, dropped: int,
    ) -> tuple[RunState, str]:
        """BRIEF 554: a tools-free pass that called a tool anyway gets ONE more
        tools-free step, and a second call ends in the plain line.

        `dropped` is `run.tool_deltas_dropped` before the pass, so "this pass
        called a tool it was not offered" is read off the counter `_consume`'s
        `else` branch already keeps. A pass that did not, a pass that went on
        to answer after its last such call (`Run.tools_free_call_at`), an
        error, an abort,
        the whole-turn decline and a run held to its terminal (a remark: no
        listener is waiting, and its hold has already judged the reply) are
        returned as they were, byte for byte.

        The step's messages are the pass's own words as an assistant message
        (no `tool_calls`: nothing was offered, so nothing is owed a result)
        and `NO_MORE_LOOKUPS`; it is the CONTINUOUS path, with the post-tool
        echo guard over what was already said. Its answer is the reply. If it
        calls again, or ends having said nothing on the whole run, the turn
        ends in `LOOKUP_UNFINISHED_LINE` -- never in silence and never in the
        call's text, which only ever rides the `tool_call` frame.
        """
        if (run.tool_deltas_dropped == dropped or state is RunState.ERROR
                or run.finalized or self._closed or reason == "structural-silence"
                or self._holds_to_terminal(run)):
            return state, reason
        if self._written(run)[run.tools_free_call_at:].strip():
            # The pass went on to answer AFTER the call it was not offered:
            # that answer is the reply, and the pre-554 path stands.
            return state, reason
        said = self._written(run)[mark:]
        if said:
            run.tool_messages.append({"role": "assistant", "content": said})
        run.tool_messages.append(
            {"role": "user",
             "content": PASS_NO_LOOKUP if run.turn.pass_kind else NO_MORE_LOOKUPS})
        run.tool_specs = None
        run.tools_free_cause = TOOLS_FREE_LAST_STEP
        dropped = run.tool_deltas_dropped
        state, reason = await self._stream_continuous(session, run)
        run.pending_tool_calls = []
        if state is RunState.ERROR or run.finalized or self._closed:
            return state, reason
        if reason == "structural-silence":
            return state, reason
        if run.seq and (run.tool_deltas_dropped == dropped
                        or self._written(run)[run.tools_free_call_at:].strip()):
            return state, reason
        if run.turn.pass_kind:
            # BRIEF 610: a private pass is heard by nobody; the prose it gave,
            # or nothing, is its observation, never a line spoken into it.
            return state, reason
        return self._say_lookup_unfinished(session, run)

    def _say_lookup_unfinished(self, session: _Session, run: Run) -> tuple[RunState, str]:
        """`LOOKUP_UNFINISHED_LINE` after whatever the run already said, through
        `_emit_delta` (the path `_say_lost_line` takes), so the voice socket
        speaks it and `_finalize` writes it on the assistant row."""
        if run.ttft_ms is None:
            run.ttft_ms = int((self.clock.now() - run.started_at) * 1000)
            run.state = RunState.STREAMING
            self._append_run_row(run, RunState.STREAMING)
        line = LOOKUP_UNFINISHED_LINE
        if run.text and not run.text[-1].isspace():
            line = " " + line
        run.text += line
        self._emit_delta(session, run, line)
        return RunState.FINAL, LOOKUP_UNFINISHED_REASON

    async def _stream_once(self, session: _Session, run: Run) -> tuple[RunState, str]:
        """One request-shaped pass of the reply: the pre-tool engine, unchanged.

        Two shapes behind one knob (task 10 Part D, `turn.decode_pacing`):

        * `off`, the default and everything before this task -- one streaming
          request with `max_tokens` at the reply cap, consumed to the end.
        * `paced` -- the same reply in sentence-sized bursts, each one a
          streaming request that continues the previous text, issued when the
          unspoken buffer has drained under the threshold.
        * `paced_first_clause` -- `paced`, except that burst 1 is small and
          ends at the first *clause* boundary and burst 2 waits for the
          speaker to report the first audio frame sent
          (`_await_first_audio`). From burst 2 on the two are identical.
        * `first_clause_hold` -- two requests and no loop
          (`_stream_first_clause_hold`): request 1 ends AT the first clause
          (the stream is aborted there), decode is held on the first audio
          chunk under a cap, then one continuation to the end.

        The **frames are the same either way**. `docs/rules/brain-core.md`
        section 1 is a per-run contract -- one ack, N deltas, one terminal --
        and a burst is not a run: bursts are invisible to `_emit`, to the run
        id, to the delta sequence and to the store's `runs` rows. The Pi sees
        the same text, later.

        **ONE EXCEPTION, ADDED 2026-10-10, and it is an exception to the TEXT
        and not to the contract.** A `first_clause_hold` turn that the greeting
        gate admits (`_continuation_bound`) has its continuation CUT at a
        sentence end, so its reply is shorter than what the model wrote and the
        sentence above is false for it: the Pi does not see the same text. Such
        a turn also releases the continuation a sentence at a time rather than
        a delta at a time. The ack/deltas/terminal contract is unchanged, and
        every turn outside that gate -- which is everything a person says -- is
        byte-identical to the pre-bound engine.

        A session with no `SpeechProgress` attached has no speaker to pace
        against, so `paced` degrades to the continuous path there (a text-only
        `/robot` turn, the conformance client, the prefix warm). That is the
        one decision taken once, at the run's start; **which** hook the burst
        gate waits on is re-resolved at every boundary, because on the
        deployed topology the socket that speaks the reply attaches after the
        run has begun (`gateway_voice/driven.py`).

        Once a tool has run in this turn, every later pass is CONTINUOUS: the
        turn's first audible clause is already out, and the messages now end in
        a `tool` message, which is not something `continue_final_message` can
        resume. See `_stream`, "Interaction with the paced and hold modes".
        """
        if run.tool_iterations or run.promise_continued:
            #: BRIEF 670: a promise's continuation is a lap too: its messages
            #: end in a `user` line the hold path cannot resume.
            return await self._stream_continuous(session, run)
        if self._holds_to_terminal(run):
            # **TASK 219 STEP 2, AND THIS IS NOT AN OPTIMISATION.** Both paced
            # modes measure their own progress in RELEASED text -- `_one_request`
            # returns `"".join(parts)`, and `parts` is what `_consume` let out --
            # so a run that releases nothing until its terminal reads as a reply
            # that produced nothing. Live (`BRAIN_DECODE_PACING=first_clause_hold`,
            # `~/.config/hexapod/brain.env:97`) that would have hit
            # `_stream_first_clause_hold`'s `done = not aborted and (not text or
            # produced < take)`: `text` is `""`, so `done` is True and the remark
            # would be TRUNCATED at request 1's token budget and never continued.
            # A remark has no first clause to pace -- nothing of it is audible
            # before the terminal either way -- so it takes the one path that
            # measures nothing: continuous.
            return await self._stream_continuous(session, run)
        if (self.pacing.paced or self.pacing.hold) and self._progress_for(
            run.session_id
        ) is not None:
            if self.pacing.hold:
                return await self._stream_first_clause_hold(session, run)
            return await self._stream_paced(session, run)
        return await self._stream_continuous(session, run)

    def _progress_for(self, session_id: str) -> SpeechProgress | None:
        """The voice session's unspoken-buffer hook, or None (`pacing.py`)."""
        if self.speech_progress is None:
            return None
        try:
            return self.speech_progress(session_id)
        except Exception:
            log.exception("speech progress lookup failed; pacing off for this run")
            return None

    async def _stream_continuous(self, session: _Session, run: Run) -> tuple[RunState, str]:
        """One request, `max_tokens` at the reply cap. The path since task 08.

        A post-tool pass is a CONTINUATION: the reply is already part-spoken
        and the messages end in a `tool` message, which `continue_final_message`
        cannot resume, so nothing but the assistant message stops the model
        starting its answer again from the top. `_EchoGuard` is what stops the
        robot saying it twice when it does (defect D-E2).
        """
        ahead = (None if self._speculation_may_serve(run)
                 else await self._take_ahead(run))
        request = (self._request_for(run) if ahead is None
                   else self._request_for(run, ahead=ahead))
        stream = self._open_stream(run, request)
        session.stream = stream
        self._arm_watchdog(session, run)
        run.request_completion = None
        if run.pass_closing:
            # BRIEF 657: the closing step re-writes a line it was cut inside,
            # on purpose; nobody hears a pass, so no re-say guard.
            self._arm_echo(run, "")
        elif (run.tool_iterations or run.tools_free_cause == TOOLS_FREE_LAST_STEP
                or run.promise_continued):
            # TASK 360: the POST-TOOL continuation, and only it, is judged by
            # similarity as well as bytes (`turn/echo.py`). The first-audible-
            # clause budget (turn-latency-invariants 8 and 20) belongs to the
            # pre-tool pass, which never reaches this line, so it is unchanged;
            # the hold here is bounded by one sentence or `echo_hold_ms`.
            self._arm_echo(run, run.text, session=session)
        else:
            self._arm_echo(run, "")
        try:
            async for delta in stream:
                self._arm_watchdog(session, run)  # inactivity timer, 6.1 as corrected
                self._consume(session, run, delta)
                await self._settle_asked(session, run)
            await self._settle_asked(session, run, final=True)
            self._finish_echo(session, run)
            # BRIEF 657: did this request end ON its bound? The finish reason
            # seen from its own usage (the deltas carry none).
            run.request_at_bound = (run.request_completion is not None
                                    and run.request_completion >= int(request.max_tokens))
        except GatewayError as exc:
            # "No error is ever raised as a bare exception to the turn
            # engine's emit path" (model-gateway contract, Errors).
            run.error = f"{type(exc).__name__}: {exc}"
            return RunState.ERROR, str(exc)
        finally:
            self._disarm_echo(run)
            self._disarm_watchdog(run)
            await self._let_go(session, stream)
        await self._precheck_terminal(run)
        return self._terminal_for(session, run)

    async def _let_go(self, session: _Session, stream: Any) -> None:
        """The 2026-12-03 pool fault: the drive that opened a stream closes
        it, whatever ended the drive -- its end, an error, an abort's cancel
        landing while the drive was suspended OUTSIDE the stream (an asked-
        again check, a hold), a fold. A stream left suspended at its `yield`
        holds its connection until a full collection finalizes it, and full
        collections wait while a reply is coming (BRIEF 612). Closing an
        exhausted or already-closed stream is a no-op. Never raises."""
        if session.stream is stream:
            session.stream = None
        with contextlib.suppress(Exception):
            await stream.aclose()

    def _arm_echo(self, run: Run, prior: str, *, session: _Session | None = None) -> None:
        """Arm D-E2's re-say guard for the request about to be issued.

        With `session` it is the post-tool guard (task 360): similarity on,
        and the hold's timer releases through `_emit_echo_release` on it.
        Without, task 13's literal guard, byte for byte -- which is what the
        hold path's request 2 (`continue_final_message`) keeps.
        """
        if not prior:
            run.echo = None
            return
        if session is None:
            run.echo = _EchoGuard(prior)
            return
        run.echo = _EchoGuard(
            prior,
            similar=True,
            threshold=self.echo_similarity,
            hold_ms=self.echo_hold_ms,
            clock=self.clock,
            release=lambda text: self._emit_echo_release(session, run, text),
        )

    def _emit_echo_release(self, session: _Session, run: Run, text: str) -> None:
        """Text the guard let go outside `_consume`: the timer, or the end."""
        if not text or run.finalized:
            return
        run.text += text
        self._emit_delta(session, run, text)

    def _finish_echo(self, session: _Session, run: Run) -> None:
        """A post-tool request ended (or turned to a tool call): judge the rest."""
        guard = run.echo
        if guard is None or not guard.similar:
            return
        self._emit_echo_release(session, run, guard.finish())

    def _disarm_echo(self, run: Run) -> None:
        """Disarm it, charging whatever it is still holding to the counter."""
        guard, run.echo = run.echo, None
        if guard is None:
            return
        dropped = guard.close()
        if guard.similar:
            # TASK 360: the turn's post-tool verdict, for its `echo_guard` row
            # and `/health.turn.echo_guard`. Several post-tool passes keep the
            # strongest verdict and sum what they dropped.
            verdict = guard.verdict()
            if run.echo_judged_by is None or verdict != JUDGED_NONE:
                run.echo_judged_by = verdict
            run.echo_post_tool_chars += dropped
            run.echo_suppressed_clauses += guard.suppressed_clauses
        if not dropped:
            return
        run.echo_suppressed_chars += dropped
        log.info(
            "run %s: a continuation re-said %d character(s) of the reply; they "
            "were not emitted a second time (D-E2)", run.run_id, dropped)
        # One `ledger` row, and only when it happened: an ADDITIVE event, so
        # every exact-shape assertion on the `tool_loop` and `decode_pacing`
        # rows still reads what it read. `source='gateway'` for the reason
        # `_record_pacing` gives -- this is the brain talking about its own
        # request, and `runs` has no `json` column to put it in.
        try:
            self.store.append(
                "ledger",
                {
                    "source": "gateway",
                    "json": {
                        "event": "echo_suppressed",
                        "run_id": run.run_id,
                        "session_id": run.session_id,
                        "chars": dropped,
                        "turn_total_chars": run.echo_suppressed_chars,
                        "tool_iterations": run.tool_iterations,
                        "requests": run.bursts,
                    },
                },
                writer=self.writer,
            )
        except Exception:  # noqa: BLE001 - a record is never worth the turn
            log.debug("the echo_suppressed ledger row could not be written",
                      exc_info=True)

    async def _stream_paced(self, session: _Session, run: Run) -> tuple[RunState, str]:
        """The reply in bursts, each a continuation of the text so far.

        The continuation mechanism is vLLM's `continue_final_message` (with
        `add_generation_prompt: false`): the text so far rides as the last
        `assistant` message and the engine resumes it in place, so burst k+1
        is the same prompt as burst k plus the tokens burst k produced -- a
        prefix-cache hit, which is what makes this affordable at all.
        Verified live in `bench/10/partD/00-continuation-probe.txt`.

        `prefix` grows only in whole sentences and `carry` holds the partial
        sentence after the last boundary, so `prefix + carry` is always
        exactly the text emitted so far: nothing is lost and nothing is sent
        twice. The cut is `pacing.cut_at_sentence_end`, which is the TTS
        adapter's own boundary rule.

        Stopping: the model finished (a burst that produced fewer tokens than
        it was allowed, which is `finish_reason: stop` seen from the token
        count -- the gateway's delta types carry no finish reason and this
        does not need one), a burst produced nothing, or the reply cap is
        spent. The three token counts on the run are the SUM over the bursts.

        The speaker is looked up **at every boundary**, not once: the Pi opens
        one socket per reply (contract 2.3) and the run it should pace is
        already streaming when that socket attaches, so a hook resolved once
        at the start would be the wrong object -- or no object at all -- for
        the whole turn. A boundary that resolves to nothing is simply not
        gated, which is also how the reply keeps flowing if the speaker hangs
        up mid-run instead of waiting out a buffer nobody will drain.
        """
        base = self._messages_for(run, ahead=await self._take_ahead(run))
        prefix = ""
        carry = ""
        budget = max(1, self.token_bound(run))
        # `paced_first_clause`: the opening stage. `opening_left` is what the
        # opening burst may still spend (it is extended once, and the total is
        # capped at the burst-token knob); `opening` is False the moment the
        # first clause boundary has been found or given up on, and
        # `first_audio_pending` is the one wait that follows it.
        opening = self.pacing.first_clause
        opening_left = self.pacing.burst_tokens
        first_audio_pending = self.pacing.first_clause
        self._arm_watchdog(session, run)
        try:
            while not run.finalized and not self._closed and budget > 0:
                if run.bursts and not opening:
                    progress = self._progress_for(run.session_id)
                    if progress is not None:
                        if first_audio_pending:
                            # `paced_first_clause`: burst 2 waits for the
                            # opening clause to be audible, not for the buffer.
                            await self._await_first_audio(session, run, progress)
                        else:
                            # The gate: hold the next burst while the Pi still
                            # has more than `buffer_s` of speech it has not
                            # played.
                            await self._await_buffer(session, run, progress)
                    first_audio_pending = False
                    if run.finalized or self._closed:
                        break
                if opening:
                    take = max(1, min(self.pacing.first_burst_tokens, opening_left, budget))
                else:
                    take = max(1, min(self.pacing.burst_tokens, budget))
                request = self._burst_request(run, base, prefix + carry, take)
                run.bursts += 1
                before = run.completion_tokens or 0
                before_prompt = run.prompt_tokens or 0
                stream = self._open_stream(run, request)
                session.stream = stream
                parts: list[str] = []
                try:
                    async for delta in stream:
                        self._arm_watchdog(session, run)
                        text = self._consume(session, run, delta, add_usage=True)
                        text += await self._settle_asked(session, run)
                        if text:
                            parts.append(text)
                    held = self._release_think_head(session, run)
                    held += await self._settle_asked(session, run, final=True)
                    if held:
                        parts.append(held)
                except GatewayError as exc:
                    run.error = f"{type(exc).__name__}: {exc}"
                    return RunState.ERROR, str(exc)
                finally:
                    await self._let_go(session, stream)
                # A burst boundary is a provider event: the 120 s inactivity
                # watchdog must not fire between bursts of a healthy reply.
                self._arm_watchdog(session, run)
                run.burst_prompt_tokens.append((run.prompt_tokens or 0) - before_prompt)
                text = "".join(parts)
                produced = (run.completion_tokens or 0) - before
                if produced <= 0:
                    # No usage from this tier: charge the budget an estimate so
                    # the loop always terminates (Qwen3 English prose runs a
                    # little over three characters a token).
                    produced = max(1, len(text) // 3)
                budget -= produced
                done = not text or produced < take
                if opening:
                    opening_left -= take
                    head, tail = cut_at_first_clause(
                        carry + text, self.pacing.first_clause_min_chars
                    )
                    if head:
                        # The opening clause is complete: burst 2 waits for it
                        # to be heard.
                        opening = False
                        carry = tail
                        prefix += head
                    elif done or opening_left <= 0:
                        # The model stopped, or the opening has spent its
                        # ceiling, before any clause boundary. A reply shorter
                        # than a clause just ends; a longer one falls back to
                        # the sentence rule from here.
                        opening = False
                        head, carry = cut_at_sentence_end(carry + text)
                        prefix += head
                    else:
                        # Extend the opening burst once, with no wait: there is
                        # no clause to speak yet, so there is nothing to pace
                        # against.
                        carry = carry + text
                else:
                    head, carry = cut_at_sentence_end(carry + text)
                    prefix += head
                if done or run.late_fold is not None:
                    break
        finally:
            self._disarm_watchdog(run)
            session.stream = None
        await self._precheck_terminal(run)
        return self._terminal_for(session, run)

    async def _stream_first_clause_hold(
        self, session: _Session, run: Run
    ) -> tuple[RunState, str]:
        """`first_clause_hold`: one clause, a hold on first audio, one finish.

        Task 11 Part F and this task's addendum, the third shape. **Exactly two
        requests**, and the second one is the whole rest of the reply:

            request 1   ends AT the first clause. `max_tokens` is
                        `burst_tokens` (40) as a ceiling, and the engine
                        aborts the stream on the delta that completes the
                        first CLAUSE boundary -- `cut_at_first_clause` applied
                        incrementally, which is `ClauseCutter._first_boundary`
                        (a sentence end anywhere, a clause mark after eight
                        words). Closing the iterator closes the HTTP response,
                        and a disconnected client is how vLLM is told to stop
                        generating.
            the hold    decode stops until the voice gateway marks the first
                        audio chunk sent (`note_first_audio_sent`), capped at
                        `hold_max_s`. `_await_first_clause_hold`.
            request 2   `continue_final_message` on everything emitted so far,
                        max_tokens = whatever is left of the reply cap. No
                        pacing after it: no buffer loop, no second hold.

        **Why the abort, and not the 40-token burst Part F measured.** That
        version cut the clause out of a whole 40-token burst afterwards, and
        40 tokens at 6-7 tok/s is about 6 s while the TTS needs about 3.3 s
        from the clause to the first frame: the audio had always gone out
        before the hold began, so `hold_s` was 0.000-0.753 s and the mode
        "did not hold decode; it just split every reply into two full-prefix
        requests" (`docs/results/11-brain-slice-2.md`, Part F Measurement).
        The lever is the size of request 1, and the abort is what sizes it to
        the thing the speaker is about to say.

        **Why not stop strings for request 1.** vLLM 0.28.0 does accept them,
        and `min_tokens` with them (both are on this box's `/openapi.json`),
        but neither can say what the *speaker* means by "the first clause":
        `min_tokens` masks EOS and `stop_token_ids` and not stop strings, so a
        comma two tokens in would end the request anyway, the eight-word floor
        cannot be expressed at all, and a matched stop string is dropped from
        the output unless `include_stop_str_in_output` is added -- which would
        hand the TTS a clause with no punctuation to cut on. The boundary test
        here is the speaker's own rule, from the speaker's own module.

        **The fallback**, `BRAIN_FIRST_CLAUSE_ABORT=0`: no abort, request 1 at
        `hold_request1_tokens` (16) and the post-hoc cut, which is Part F's
        shape at a size that does not outlast the TTS. `abort_used` on the
        ledger row says which path the turn took.

        **Everything decoded is emitted, in both paths.** As in
        `paced_first_clause`, every delta of request 1 reaches the Pi as it
        arrives; the cut decides where the *clause* ended, which is what the
        ledger records and what the speaker will speak first. The hold is on
        decode, never on emission -- and after an abort the two are the same
        text, because the request stopped at the boundary.

        The deadlock protections are task 10's, unchanged: the hold re-resolves
        the session's hook and gives up the moment it is not the one the wait
        started on (`no_session`), it asks the speaker to flush text its cutter
        is holding when a poll interval passes with nothing moving, and the cap
        ends it whatever happens (`cap`). A session with no `SpeechProgress`
        at all never reaches this method -- `_stream` sends it down the
        continuous path, as it does for `paced`.
        """
        #: BRIEF 672: a base the speculation may serve reads no live blocks.
        ahead = None if self._speculation_may_serve(run) else await self._take_ahead(run)
        base = self._messages_for(run, ahead=ahead)
        budget = max(1, self.token_bound(run))
        take = self._request1_tokens(run, budget)
        run.request1_max_tokens = take
        self._arm_watchdog(session, run)
        if self.pacing.one_request_reply:
            return await self._stream_one_request(session, run, base, take)
        try:
            text, produced, aborted = await self._one_request(
                session, run, base, "", take, stop_at_first_clause=self.pacing.hold_abort
            )
            if text is None:
                return RunState.ERROR, str(run.error)
            head, _tail = cut_at_first_clause(text, self.pacing.first_clause_min_chars)
            clause = head or text
            # Results 29: BOTH lengths. `first_clause_chars` is what the model
            # wrote, `first_clause_spoken_chars` what the speaker is handed --
            # `parse_tags` plus the cutter's whitespace strip. On run
            # `r9823dacd9764` those were 78 and 15.
            run.first_clause_chars = len(clause)
            run.first_clause_spoken_chars = spoken_len(clause, head=True)
            run.first_clause_tokens = produced
            run.abort_used = aborted
            if aborted:
                # TASK 73 A.1 FIELD 2, the hold path's half. The stream was
                # closed by THIS engine on the delta that completed the first
                # clause, so vLLM never sent a `finish_reason` chunk and
                # there is nothing on the wire to read: the turn engine is
                # the only witness to why request 1 ended, and this is what
                # it saw. Written over whatever the probe found, because an
                # abort is not a finish and a `stop` from a truncated stream
                # would be the more confident wrong answer.
                run.request1_finish_reason = turn_rows.FINISH_ABORTED_FIRST_CLAUSE
            budget -= produced
            # An aborted request 1 is never "the model stopped": the engine was
            # cut off mid-reply, and its usage block never arrived, so
            # `produced` is an estimate and cannot be compared to the ceiling.
            done = not aborted and (not text or produced < take)
            if done or budget <= 0 or run.finalized or self._closed \
                    or run.late_fold is not None:
                #: BRIEF 645: a fold cut request 1 at a sentence end; the
                #: tool loop folds and continues (no hold, no request 2).
                self._release_head_before_tools(run)
                await self._precheck_terminal(run)
                return self._terminal_for(session, run)

            progress = self._progress_for(run.session_id)
            if progress is None:
                run.hold_reason = HOLD_RELEASE_NO_SESSION
            elif head and self.pacing.continues_at_cut(run.first_clause_spoken_chars):
                # BRIEF 675: a short clause 0 cannot cover request 2's lead, so
                # holding for its first audio is only the gap after it
                # (`pacing.DEFAULT_EARLY_CONTINUATION`); BRIEF 675b: nor can a
                # long one cover the gap the hold opens, so EVERY clause 0
                # goes (`pacing.DEFAULT_CONTINUE_EVERY_CLAUSE`). The head is
                # still told to go out now; request 2 leaves at the cut. Only
                # a real cut (`head`): a request 1 that found no boundary
                # keeps the hold.
                run.head_end = progress.note_head_end()
                run.hold_s = 0.0
                run.hold_reason = (
                    HOLD_RELEASE_SHORT_CLAUSE
                    if self.pacing.short_first_clause(run.first_clause_spoken_chars)
                    else HOLD_RELEASE_AT_CUT
                )
            else:
                await self._await_first_clause_hold(session, run, progress)
            if run.finalized or self._closed:
                await self._precheck_terminal(run)
                return self._terminal_for(session, run)

            # One continuation, to the end of the reply cap. `text` is what
            # was emitted, whole -- the clause AND anything the abort did not
            # beat out of the engine -- so the model resumes exactly where the
            # Pi's transcript stops.
            run.continuation_bound_chars = self._continuation_bound(run)
            await self._one_request(
                session, run, base, text, max(1, budget), continuation=True,
                bound_chars=run.continuation_bound_chars,
            )
            if run.error:
                return RunState.ERROR, str(run.error)
        finally:
            self._disarm_watchdog(run)
            session.stream = None
        await self._precheck_terminal(run)
        return self._terminal_for(session, run)

    async def _stream_one_request(
        self, session: _Session, run: Run, base: list[dict[str, Any]], take: int
    ) -> tuple[RunState, str]:
        """BRIEF 680: THE REPLY IS WRITTEN IN ONE REQUEST.

        Request 1 is not aborted at clause 0's cut. `_one_request(one_stream=
        True)` finds the cut on the delta that completes it -- the same
        `cut_at_first_clause` at the same floor -- records it, tells the
        speaker the head is done (`note_head_end`, exactly what 675b's
        `at_cut` release does), sizes the greeting bound from it, and READS
        ON: the session cutter cuts every later clause from this one stream.
        No continuation request, no second first-token wait.

        What keeps a second request keeps it, and nothing here decides that:
        a fold (`_fold_watch` ends this stream at a sentence end and
        `_tool_loop` folds) and a tool call (the stream ends in `tool_calls`
        and the loop's next lap is continuous). A barge-in closes this stream
        through `session.stream`, as it closed request 2, and the words it
        records are the spoken characters (`speech_outcome`'s `cut` mark and
        `history.cut_line`), never what was decoded.
        """
        try:
            text, produced, _aborted = await self._one_request(
                session, run, base, "", take, one_stream=True)
            if text is None:
                return RunState.ERROR, str(run.error)
            if run.first_clause_cut_at is None:
                #: No boundary in the whole reply: the clause is the reply.
                run.first_clause_chars = len(text)
                run.first_clause_spoken_chars = spoken_len(text, head=True)
                run.first_clause_tokens = produced
            self._release_head_before_tools(run)
        finally:
            self._disarm_watchdog(run)
            session.stream = None
        await self._precheck_terminal(run)
        return self._terminal_for(session, run)

    def _note_one_request_cut(self, run: Run, text: str, clause: str) -> None:
        """BRIEF 680: clause 0's cut (`clause`, found mid-stream in `text` by
        `_one_request`'s own `cut_at_first_clause`). The fields the aborted
        request 1 wrote, from the same text, then the head released now."""
        run.first_clause_cut_at = self.clock.now()
        run.first_clause_chars = len(clause)
        run.first_clause_spoken_chars = spoken_len(clause, head=True)
        #: An estimate, as the aborted request's was: the usage block is the
        #: stream's last chunk and the stream is not over.
        run.first_clause_tokens = max(1, len(text) // 3)
        progress = self._progress_for(run.session_id)
        if progress is None:
            run.hold_reason = HOLD_RELEASE_NO_SESSION
            return
        run.head_end = progress.note_head_end()
        run.hold_s = 0.0
        run.hold_reason = HOLD_RELEASE_ONE_REQUEST

    def _release_head_before_tools(self, run: Run) -> None:
        """**Request 1 ended in `tool_calls`: speak the head NOW.** Task 51.

        RRRobot's rule is already here -- "a tool call means this is a WORKING
        turn ... flush it as speech NOW" (`_consume`'s `ToolCallDelta` branch,
        `engine.py:1198-1206`) -- and this is the half of it the cutter's floor
        took back.

        **Run `r8e90d718c26f`, 2026-09-19T20:13:14Z** ("What am I doing right
        now, Rich?", one `camera` call). The model opened
        `"[EMOTION:thinking] Looking. [LOOK:ryan]"` in front of the call, as
        the prompt asks. The session cutter is floored at 37 SPOKEN characters
        (`BRAIN_FIRST_CLAUSE_MIN_S=2.0` through
        `PacingConfig.first_cut_min_chars`), `"Looking."` is 8, so
        `_first_boundary` skipped the period (`tts.py:1148-1150`) and the two
        commas that followed were under `FIRST_CUT_MIN_WORDS`. Clause 0 went
        out at the 70-character ceiling -- `emit_reason: "forced"`, 47
        characters, `"Looking. \n\n Sitting at the desk, headphones on,"` --
        and the ceiling was only reached by text the CONTINUATION streamed,
        i.e. after the tool returned. First audio: **+7,988 ms**, against
        989-1,639 ms on ten non-tool turns the same half hour.

        The floor is not the defect and is not weakened here. `head_end` is
        the rescue that already exists for exactly this -- "when the turn
        engine's request 1 completes, the head is done ... emit what is held"
        (`ClauseCutter.head_end`) -- and its only trigger was
        `progress.note_head_end()` inside `_await_first_clause_hold`. A
        request that ends in `tool_calls` returns above that hold and goes to
        `_tool_loop`, so the hold never armed and the rescue was unreachable
        on the one path that needs it most: both tool turns of 2026-09-19 show
        `requests: 1, hold_s: 0.0, hold_release: ""` and `head_end: false`.

        So the notification is made here too. It is the SAME notification --
        "request 1 is over, there is no more text coming for now" -- and it is
        true earlier on this path than on the hold's, because the tool, not a
        decode, is what the head now sits in front of. `head_end` itself
        decides whether anything is owed: `[]` once clause 0 has gone out by a
        boundary, the ceiling or a flush, so a head at or above the floor is a
        no-op and every non-tool turn is untouched by construction -- nothing
        is pending there for this to release.

        Gated on `run.pending_tool_calls` and nothing else: a request 1 that
        merely finished short is a turn whose terminal frame is about to flush
        the cutter whole (`_on_terminal`), and releasing its head early would
        move a cut on a turn that has no tool in it.
        """
        if not run.pending_tool_calls:
            return
        progress = self._progress_for(run.session_id)
        if progress is None:
            return
        run.head_end = progress.note_head_end()

    def _continuation_bound(self, run: Run) -> int | None:
        """This turn's continuation bound in SPOKEN characters, or `None`.

        `docs/results/arrival-greeting-read-aloud-20261010.md`, "THE BOUND".
        The complaint was "the arrival messages are being read aloud now": the
        greeting was cut at its first clause and the CONTINUATION then ran to
        345-471 characters / 26-35 seconds, against 36-74 characters /
        2.1-4.5 s on every known-good day. The magnitude is
        `pacing.greeting_bound_chars`; this is the gate, and the gate is the
        whole safety argument.

        **IT IS NOT ONLY THE ARRIVAL GREETING.** Every `presence` wake that
        carries a directive is in scope, and `presence.py`'s `_unknown_dwell`
        is the second one: it also returns a directive and its turn is also
        `trigger="presence"`, so the dwell name-ask is bounded by this too.
        That is intended -- it asks for "one brief question" -- but it must be
        said, because sizing the constants on the arrival pair and then calling
        the gate "the arrival greeting" hides a second population inside it.

        **THREE CLAUSES, AND NONE IS REDUNDANT.**

        * `trigger == PRESENCE_TRIGGER`. Required because the inner voice
          (`mind_loop/deliver.py:673-682`) and the social remark
          (`social/submit.py:195-208`) also carry a per-turn directive, also
          default to session `"reachy"`, and also take the hold path -- and
          both want an ordinary-length line, not a greeting-length one.
        * `system_context` non-empty. `presence.py:733-741` passes
          `wake.directive or None`, so a wake with no directive falls out here;
          and the deployed Pi never sends one at all
          (`body/shell/audio.py:2956-2961` calls `frames.chat_send` without it
          and `body/frames.py:194-195` omits the key when it is `None`).
        * **`not text_joined` and `merged_fragments == 0`. THE CLAUSE THAT
          KEEPS RYAN'S OWN SPEECH OUT, AND THE FIRST TWO DO NOT DO IT.** The
          argument "`system_context` is `None` on everything he says" is true
          of what the Pi SENDS and false of what this gate READS, because the
          gate reads the turn after the engine's two joins:

          - `_merge_locked` (`engine.py:978`, the directive carry at
            `:1030-1045`) mutates the INCOMING turn. A presence wake arriving
            within `MERGE_WINDOW_S` (12.0 s, `turn_route.py:111`, and
            `route_final` has no trigger condition) of a live voice turn is
            `priority` 30 against 100 (`turn/states.py:67-80`), so it routes,
            merges, and the result is `trigger="presence"` WITH a directive and
            with Ryan's words joined into its text. `via` does not catch it --
            the merge never re-stamps `via`, and the wake's own `via` is
            `None`.
          - `_coalesce` (`engine.py:1209`) returns the QUEUED turn, so a
            presence wake in the queue slot with a voice final coalescing into
            it would be the same shape again -- and `merged_fragments` stays 0
            there, so the counter alone would not see it. **That half is
            LATENT, not live, and it was probed rather than argued:**
            `_queue_locked`'s first test refuses any turn under
            `USER_PRIORITY` the slot (`engine.py:1144-1147`, `Admission.BUSY`),
            presence is 30, so a wake can never occupy it and `_coalesce` can
            only ever join two priority-100 turns today. `text_joined` covers
            it anyway, because the clause that keeps it closed is an admission
            policy and not a property of the join.

          The merge is a turn whose text is a person's words. Bounding one
          answers Ryan's question under a greeting's budget, and **a bound that
          truncates ordinary conversation is a worse bug than the monologue it
          fixes.** The clause is conservative in the safe direction: two
          presence wakes that merge with each other also lose their bound,
          which costs the fix nothing it had before.

        A computed bound of 0 reads as no bound: both terms can be zeroed from
        the env file (`PacingConfig.from_env`) and a mis-set knob must not be
        able to mute the robot.

        **THE HOLE, LEFT OPEN ON PURPOSE: a greeting that calls a tool is NOT
        bounded.** Once `run.tool_iterations` is non-zero every later pass is
        continuous (`_stream_once`), and `_request_for` issues
        `max_tokens=self.max_tokens` -- the whole reply cap again. This bound
        lives on the hold path's continuation and does not reach that pass.
        It is left open rather than closed, and the reason is the magnitude and
        not the effort: `k * first_clause_spoken_chars` is a multiple of what
        THIS turn's opening clause was, and on a post-tool pass that quantity
        is either already spent or never existed -- a request 1 that ends in
        `tool_calls` emits no text, so the hold's continuation is never reached
        and `first_clause_spoken_chars` is 0, leaving only the FLOOR to bound a
        tool's ANSWER. Carrying this number onto a pass it was not measured
        from is the same fault as sizing the bound on the directive's length,
        which is the thing that was refused. Both live runs recorded
        `tool_loop.calls: 0`, so it is not what happened; what makes it
        measurable before anyone sizes it is that `continuation_bound_chars`
        and `continuation_bound_hit` are now on the `decode_pacing` row and
        `calls` is on the `tool_loop` row for the same `run_id`, so "a bounded
        greeting that also called a tool" is one join and no longer a guess.
        """
        if not self.pacing.hold:
            return None
        if run.turn.trigger != PRESENCE_TRIGGER:
            return None
        if run.turn.text_joined or run.turn.merged_fragments:
            return None
        if not (run.turn.system_context or "").strip():
            return None
        bound = self.pacing.greeting_bound_chars(run.first_clause_spoken_chars)
        return bound if bound > 0 else None

    def _release_held_tail(
        self, session: _Session, run: Run, tail: str, parts: list[str]
    ) -> None:
        """Release text the bound's buffer is holding. WHOLE, and always.

        Appends to `parts` in place, because `parts` is both what has been
        released and the running measure `_past_bound` is taken against.

        **Nothing is dropped here, and that is the fix for a splice.** An
        earlier version refused a tail the bound could not afford, which left
        text that had come off the wire unreleased while the stream stayed
        open -- so a later, shorter sentence could still be released and the
        utterance was spliced in the middle, with the spliced version the one
        persisted on the `turns` row. The bound is enforced in exactly one
        place now (`_past_bound`, after the release), so a release never has
        to decide affordability.
        """
        if not tail:
            return
        emitted = self._consume(session, run, TextDelta(text=tail), add_usage=True)
        if emitted:
            parts.append(emitted)

    def _past_bound(self, prior: str, said: list[str], bound: int) -> bool:
        """Has the utterance RELEASED SO FAR reached the bound?

        The measure spans the whole utterance, not request 2, because what Ryan
        heard was the utterance: request 1's clause (`prior`) and everything
        request 2 has released (`said`).

        Measured with `spoken_len(..., head=True)` -- tags stripped, the
        anchored `SAY:` prefix stripped, the cut point's whitespace stripped --
        because that is what the speaker is handed, and because it is the same
        function that produced `run.first_clause_spoken_chars`, which the bound
        is a multiple of. Measuring the bound and its own multiplicand in two
        different units is how a 78-character clause bought 15 characters of
        audio (results 29, run `r9823dacd9764`).

        **WHY THIS IS ASKED AFTER THE SENTENCE IS RELEASED, AND WHAT IT COSTS.**
        The caller releases a completed sentence and then asks this; the answer
        ends the stream. So the guarantee is **`bound` plus at most one
        sentence**, and NOT `<= bound`. That is a decision, taken by the owner
        2026-10-10, against the alternative of asking first:

        * Asking first -- refuse the sentence that would cross -- caps the
          utterance at the bound exactly, but `cut_at_sentence_end` returns
          EVERY completed sentence in the buffer, so when the continuation's
          first sentence alone exceeds the headroom the continuation
          contributes **nothing at all** and the reply ends wherever request
          1's abort fell, which is mid-word. On a 54-character clause the
          headroom is about 66 spoken characters and a 32B model's sentence
          runs 60-120, so that is the COMMON shape, not the exotic one: the fix
          would have produced half-greetings on most arrivals.
        * Cutting a partial clause prefix instead was refused as well: it puts
          a second cut rule in the engine competing with the voice gateway's
          own `ClauseCutter` (`brain/src/brain/gateway_voice/tts.py:1698`).

        A slightly-long greeting is a far better failure than a greeting that
        stops mid-word, so the overrun is taken. It is bounded above by one
        sentence and cannot compound: `>=` means the first crossing ends it.
        """
        return spoken_len(prior + "".join(said), head=True) >= bound

    async def _one_request(
        self, session: _Session, run: Run, base: list[dict[str, Any]],
        text_so_far: str, max_tokens: int, *, stop_at_first_clause: bool = False,
        continuation: bool = False, bound_chars: int | None = None,
        one_stream: bool = False,
    ) -> tuple[str | None, int, bool]:
        """One request of the hold path: its text, its tokens, and whether the
        engine was cut off at the first clause.

        `(None, 0, False)` when the tier failed, with `run.error` already set --
        the model-gateway contract's "no error is ever raised as a bare
        exception to the turn engine's emit path".

        **The abort.** With `stop_at_first_clause`, every delta is fed to
        `cut_at_first_clause` as it arrives and the first one that completes a
        clause boundary ends the request: the loop breaks and the iterator is
        closed. `stream_turn`'s own words -- "close the iterator (`aclose`, or
        leave the `async for`) and the HTTP stream is aborted" -- and a closed
        HTTP stream is a disconnected client, which is what makes vLLM stop
        generating rather than decode the rest of the ceiling into a socket
        nobody is reading. `abort()` closes the same generator the same way;
        this is that mechanism used deliberately rather than on a user's
        `chat.abort`.

        **What the abort costs, recorded rather than hidden.** The usage block
        is the LAST chunk of a stream (`stream_options.include_usage`), so a
        request that is cut short never delivers one: this request's
        `prompt_tokens` and `cached_tokens` do not reach the run's sums, and
        `produced` falls back to the character estimate below. The gateway's
        own `ledger` row for the call is written with `error: "GeneratorExit"`,
        exactly as it is for a `chat.abort`, because that is what a client
        close looks like from inside `stream_turn`. Both are the price of
        request 1 ending where the clause does, and the ledger's `abort_used`
        is what lets a query tell this shape from a failure.

        **`continuation` is task 29 Part A item 6**, and it only times: with it
        set, the request's send time and the arrival of its FIRST delta are
        stamped on the run (`continuation_sent_at`,
        `continuation_first_delta_at`) and land on the `decode_pacing` row.
        Their difference is the continuation's first-token time, which results
        28 could only derive from the turn's totals and which Part B has to
        take a p95 of. The stamp is on the first delta of any kind, not on the
        first delta that survives the echo guard: what is being measured is
        when Tier A started answering, and a delta the guard swallowed still
        came off the wire.

        **`bound_chars` is the arrival greeting's bound** (results
        `arrival-greeting-read-aloud-20261010.md`, "THE BOUND"), and it is the
        same mechanism as the abort above rather than a second one: the stream
        is CUT -- `break` out of the `async for`, then `aclose`, which
        disconnects the HTTP response -- and not given a smaller `max_tokens`.
        `max_tokens` is untouched by it, deliberately: a ceiling is in tokens
        and the complaint is in seconds of speech, so a token ceiling would
        need a fourth chars<->tokens ratio to be set or tested, and no test
        double in `tests/` generates according to `max_tokens` at all, so a
        ceiling-shaped bound would be green on pre-fix code.

        **Why the cut needs a buffer, and what it costs.** The bound is a
        promise about what the speaker is HANDED, so no delta may be released
        that breaks it -- and a released delta cannot be recalled. So with
        `bound_chars` set, this request releases text one SENTENCE at a time
        instead of one delta at a time: `cut_at_sentence_end` (the same
        boundary rule as the burst loop's, imported and not restated) holds the
        incomplete tail, and the first completed sentence that would take the
        utterance past the bound is dropped along with the rest of the stream.
        The cut therefore lands exactly on a sentence end and the utterance is
        never over the bound -- the two properties cannot both hold while every
        delta is released as it arrives. The cost is that the continuation's
        `assistant_delta` frames are sentence-sized on a bounded turn. That
        buys no silence, and the reason is NOT the Pi -- there is no cutter in
        `body/` at all: the clause cutter is the voice gateway's, in this
        process (`brain/src/brain/gateway_voice/tts.py:1698`), and it already
        holds text until a clause boundary before anything is synthesised. So
        sentence-sized frames reach the same cutter that was going to buffer
        them anyway. It is only ever on for a turn the gate let through; with
        `bound_chars=None` -- every turn Ryan speaks -- not one byte of this
        runs.

        **What it is NOT invisible to.** A bounded turn's reply is SHORTER than
        what the model wrote, so `_stream_once`'s "the Pi sees the same text,
        later" does not hold here and is qualified there. The per-run frame
        CONTRACT is untouched -- one ack, N deltas, one terminal -- and the
        bound is the one thing in this module that changes the text itself.
        """
        request = self._burst_request(run, base, text_so_far, max_tokens)
        run.bursts += 1
        before = run.completion_tokens or 0
        before_prompt = run.prompt_tokens or 0
        stream = self._open_stream(run, request)
        session.stream = stream
        # D-E2: request 2 of the hold path continues an assistant message the
        # engine has already spoken. `continue_final_message` is supposed to
        # make a re-say impossible; the guard costs one delta of buffering and
        # is what happens when it does not.
        self._arm_echo(run, text_so_far)
        parts: list[str] = []
        text = ""
        aborted = False
        bounded = False
        # The bound's buffer: the tail that has no sentence mark yet. Always
        # "" without `bound_chars`, which is what makes that path untouched.
        pending = ""
        # The bound's measure: the utterance before the bounded part (request
        # 2's prefix, or -- BRIEF 680, one stream -- the text at clause 0's
        # cut) and where in `parts` the bounded part starts.
        bound_prior, bound_mark = text_so_far, 0
        if one_stream:
            run.one_request = True
        if continuation:
            # The request as it goes out. `stream_turn` is a generator, so the
            # HTTP request is made on the first `__anext__` below; this is the
            # last instant the engine controls before the wait begins.
            run.continuation_sent_at = self.clock.now()
        try:
            async for delta in stream:
                if continuation and run.continuation_first_delta_at is None:
                    run.continuation_first_delta_at = self.clock.now()
                self._arm_watchdog(session, run)
                release = delta
                if bound_chars is not None:
                    if isinstance(delta, TextDelta):
                        pending += delta.text
                        sentences, pending = cut_at_sentence_end(pending)
                        if not sentences:
                            continue
                        # The completed sentences, as ONE delta. `delta` itself
                        # is left alone so the loop variable still says what
                        # came off the wire and this says what is released.
                        release = TextDelta(text=sentences)
                    elif pending:
                        # Anything that is NOT text -- a tool call, the usage
                        # block -- must not overtake text that came off the
                        # wire ahead of it. `_consume` emits a `tool_call`
                        # frame and flushes the head-hold, so a buffer held
                        # across it would reorder the turn's frames. Released
                        # WHOLE and unconditionally: a tail that came off the
                        # wire and is then dropped while a later, shorter
                        # sentence is still released splices the utterance,
                        # and the spliced text is what gets persisted.
                        held, pending = pending, ""
                        self._release_held_tail(session, run, held, parts)
                emitted = self._consume(session, run, release, add_usage=True)
                #: BRIEF 727 (b): a held opening question is checked here, off
                #: the loop; a hit raises out of the attempt before any audio.
                emitted += await self._settle_asked(session, run)
                if emitted:
                    parts.append(emitted)
                    if stop_at_first_clause or (one_stream and run.first_clause_cut_at is None):
                        text += emitted
                        head = cut_at_first_clause(text, self.pacing.first_clause_min_chars)[0]
                        if head:
                            if one_stream:
                                #: BRIEF 680: the cut, and the stream READS ON.
                                self._note_one_request_cut(run, text, head)
                                run.continuation_bound_chars = self._continuation_bound(run)
                                bound_chars = run.continuation_bound_chars
                                bound_prior, bound_mark = text, len(parts)
                                continue
                            aborted = True
                            break
                # THE BOUND, TESTED AFTER THE RELEASE AND NOT BEFORE IT, and
                # the whole of the trade is in that ordering. See
                # `_past_bound`.
                if bound_chars is not None and self._past_bound(
                    bound_prior, parts[bound_mark:], bound_chars
                ):
                    bounded = True
                    break
            if not aborted and not bounded:
                # BRIEF 515: a head the thinking filter still holds is decided
                # at the request's end, so `text` (the continuation's prefix)
                # is what was spoken.
                held = self._release_think_head(session, run)
                held += await self._settle_asked(session, run, final=True)
                if held:
                    parts.append(held)
            if pending and not bounded and bound_chars is not None:
                # End of stream with a tail that never got its sentence mark --
                # the model stopped mid-sentence, or on a mark that is the last
                # character (`cut_at_sentence_end` will not take that as a
                # boundary). It is the end of the reply either way, so it is
                # released rather than held: a greeting SHORTER than its bound
                # must come out byte for byte.
                #
                # Reachable only when the stream ends with NO non-text delta
                # after its last text -- vLLM sends the usage block last
                # (`stream_options.include_usage`), and that block takes the
                # `elif pending` branch above, so in production and under
                # `BurstGateway` this is the backstop and not the path.
                # `tests/rules/test_decode_pacing.py`'s `TruncatedGateway` is
                # the double that actually enters it.
                self._release_held_tail(session, run, pending, parts)
                pending = ""
            if aborted or bounded:
                # Out of the `async for`, so nothing is suspended inside the
                # generator and `aclose` cannot raise the "already running"
                # RuntimeError `abort` documents. It is still suppressed: a
                # close that fails must not cost the turn its continuation.
                with contextlib.suppress(Exception):
                    await stream.aclose()
        except GatewayError as exc:
            run.error = f"{type(exc).__name__}: {exc}"
            return None, 0, False
        finally:
            self._disarm_echo(run)
            await self._let_go(session, stream)
            if bound_chars is not None:
                # The RESULT of the bound, not its value: a row that carries
                # only `continuation_bound_chars` cannot tell a bound that
                # fired from a greeting that never reached it.
                run.continuation_bound_hit = bounded
        # A request boundary is a provider event, exactly as a burst boundary
        # is: the 120 s inactivity watchdog must not fire across the hold.
        self._arm_watchdog(session, run)
        run.burst_prompt_tokens.append((run.prompt_tokens or 0) - before_prompt)
        text = "".join(parts)
        produced = (run.completion_tokens or 0) - before
        if produced <= 0:
            # No usage from this tier, or an abort that beat the usage chunk:
            # charge an estimate so the budget still moves (Qwen3 English prose
            # runs a little over three chars a token).
            produced = max(1, len(text) // 3)
        return text, produced, aborted

    def _request1_tokens(self, run: Run, budget: int) -> int:
        """Request 1's `max_tokens` in `first_clause_hold`. **The abort's fix.**

        Task 12 Part E, turn 6, run `r47c30d30532b`: request 1 was issued with
        `max_tokens=40`, a turn that opens with a tool call emits no text, so
        `cut_at_first_clause` never fires and the abort never fires; request 1
        ran to the ceiling and cut the call's `arguments` mid-JSON, and the
        continuation carrying that assistant message came back HTTP 400. Three
        of the four turns whose tool call landed on request 1 hit exactly 40
        completion tokens; two survived on where their JSON happened to end.

        **The ceiling bounds TEXT. With the abort on, the abort bounds text,
        and a request that could be writing a tool call instead must not be
        cut** -- so on a turn that offers tools, with the abort on, request 1
        carries the whole reply budget. `pacing.request1_max_tokens` is
        `burst_tokens` (40) in that mode: a backstop for a reply that contains
        no clause boundary at all, and a backstop that fires on every tool call
        is worse than the case it guards. A reply is still cut at its first
        clause, by the abort, on the delta that completes it; a tool call now
        runs to its natural end (`finish_reason: "tool_calls"`) and arrives
        whole.

        **The two narrowings, and why each one is there.**

        * A turn with NO tools keeps task 10's ceiling exactly, because nothing
          on such a turn can be truncated into a 400 and the ceiling is also
          the deadlock protection that task 10 Part D measured
          (`tests/rules/test_decode_pacing.py`, the cutter flush).
        * With the abort OFF (`BRAIN_FIRST_CLAUSE_ABORT=0`) the ceiling is the
          only bound on request 1 there is, so it stands there too, and a call
          truncated by it is caught by the loop instead (`TRUNCATED_CALL`)
          rather than 400ing the turn.

        The alternative -- detect the tool-call fragment mid-stream and re-issue
        request 1 without the cap -- was NOT taken: the gateway assembles
        tool-call fragments and yields them only when the stream ends
        (`gateway.py` `_ToolCalls`), so the engine cannot see a call starting
        while it streams, and detecting it afterwards costs a second full
        prefill of a ~16,000-token prompt.
        """
        if self.pacing.one_request_reply:
            #: BRIEF 680: the one request is the whole reply. The speculation
            #: (672) sizes its request 1 here too, so adoption still matches.
            return max(1, budget)
        if self.pacing.hold_abort and run.tool_specs:
            return max(1, budget)
        return max(1, min(self.pacing.request1_max_tokens, budget))

    async def _await_first_clause_hold(
        self, session: _Session, run: Run, progress: SpeechProgress
    ) -> str:
        """Hold decode until the first audio chunk is sent, or the cap.

        Three ways out, and every one of them is recorded on the ledger row as
        `hold_release`:

        * `audio_sent` -- what the mode is for. The voice session calls
          `note_first_audio_sent` where it marks `first_audio`
          (`gateway_voice/session.py:_begin_audio`), which is the `audio.start`
          that precedes the first PCM frame.
        * `cap` -- `hold_max_s` elapsed. The continuation runs anyway. This is
          the arm of the safety net that catches a TTS backend that refused the
          clause, a speaker that hung up between the delta and the frame, and
          anything else nobody thought of.
        * `no_session` -- the session's hook stopped being the one this wait
          started on: the speaker's socket closed, or another socket took the
          session over. Waiting longer would hold the reply against speech
          nobody is going to produce.

        And, as in `_await_buffer`, a poll interval in which the unspoken
        buffer did not move at all asks the speaker to cut and speak the tail
        its `ClauseCutter` is sitting on (task 10 Part D's addendum,
        `bench/10/runs/d-paced/BLOCK.md`). That matters more here than
        anywhere: the burst is cut at a *clause*, so its text may carry no
        sentence mark at all, and the cutter would hold it until 200
        characters -- which, with no more text coming until the hold releases,
        is a hold on a frame the cutter is refusing to produce.

        **Who that question is addressed to, and when it is a question at
        all** (`BRAIN_FIRST_CLAUSE_FLUSH_STALL_ONLY`, off by default and
        therefore today's behaviour byte for byte; the frame is
        `pacing.DEFAULT_HOLD_FLUSH_STALL_ONLY`). `progress` is the SESSION's,
        not this run's, and its flush hook belongs to whichever socket is
        speaking now -- which, while reply *n* drains and the Pi has not yet
        opened reply *n+1*'s socket, is reply *n*'s. And the buffer was reset
        at this turn's `user_message_ack`, so `unspoken` is 0 until this run's
        own socket attaches and `unspoken >= last` reads `0 >= 0`: true on
        every poll, because nothing has happened. The two together are one
        run's hold loop cutting another run's buffer, every 0.25 s. With the
        knob on, the flush is `owned` -- addressed to the speaker that was
        handed THIS turn's text -- and an empty buffer is not a buffer that
        failed to drain. Neither narrowing touches the deadlock above: held
        text is unspoken text, and the socket holding it is this turn's.
        """
        started = self.clock.now()
        cap = max(0.0, self.pacing.hold_max_s)
        reason = HOLD_RELEASE_CAP
        last: int | None = None
        # **Task 32 item 3, and it happens BEFORE the first poll.** This is the
        # instant request 1 completed and the hold was armed, which is the one
        # fact the speaker cannot work out for itself: from inside the session,
        # "no more text is coming until I make audio" looks exactly like "more
        # text is on its way". Telling it here means a clause 0 the speaker was
        # withholding for the floor goes out now instead of at `hold_max_s`,
        # and the head is at or above the floor by the cut this method's caller
        # just made. Everything below is unchanged: the hold still ends on the
        # audio, still ends at the cap, and `head_end` moves no decode earlier.
        run.head_end = progress.note_head_end()
        audio = self._audio_waiter(progress)
        try:
            while not run.finalized and not self._closed:
                if self._progress_for(run.session_id) is not progress:
                    reason = HOLD_RELEASE_NO_SESSION
                    break
                if progress.first_audio_sent:
                    reason = HOLD_RELEASE_AUDIO
                    break
                left = cap - (self.clock.now() - started)
                if left <= 0:
                    reason = HOLD_RELEASE_CAP
                    break
                unspoken = progress.unspoken_chars()
                stale = last is not None and unspoken >= last
                if self.pacing.hold_flush_stall_only and unspoken <= 0:
                    # Nothing is owed, so nothing failed to drain. `0 >= 0` is
                    # the absence of speech, not a stalled cutter.
                    stale = False
                if stale:
                    progress.request_flush(owned=self.pacing.hold_flush_stall_only)
                last = unspoken
                self._arm_watchdog(session, run)
                await self._sleep(min(PACING_POLL_S, left), wake=audio)
        finally:
            if audio is not None:
                progress.discard_first_audio_waiter(audio.wake)
            held = self.clock.now() - started
            run.pacing_wait_s += held
            run.hold_s = held
            run.hold_reason = reason
        return reason

    def _consume(
        self, session: _Session, run: Run, delta: Any, *, add_usage: bool = False
    ) -> str:
        """One gateway delta onto the run. Returns the text it carried, if any.

        `add_usage` is the only difference between the two paths: continuous
        takes the one usage block as the run's counts, paced SUMS the bursts'.
        """
        if isinstance(delta, TextDelta):
            if not delta.text:
                return ""
            if run.ttft_ms is None:
                run.ttft_ms = int((self.clock.now() - run.started_at) * 1000)
                run.state = RunState.STREAMING
                self._append_run_row(run, RunState.STREAMING)
            # Task 11 Part B.4: the head-hold decides what leaves now. It
            # returns the delta unchanged once classification is over, which is
            # after the first non-sentinel character of every ordinary reply,
            # so the streamed text and its order are untouched. `run.text` is
            # the RELEASED text, which is what makes the SILENT persistence
            # rule ("assistant row text ``""``", `engine.py:1439-1443`) fall
            # out of the same code path rather than needing a second one.
            # BRIEF 515: thinking never leaves. The filter is FIRST, so the
            # head-hold, the echo guard, `run.text` (the `turns` row and the
            # history) and the frame the clause cutter reads all see the
            # spoken words only. `None` for a run that is not spoken.
            think = self._think_for(run)
            if think is None:
                return self._consume_spoken(session, run, delta.text)
            return self._consume_pieces(session, run, think.feed_pieces(delta.text))
        if isinstance(delta, ToolCallDelta):
            # TASK 73 A.1 FIELD 1, AND THE COUNTER IS HERE AND NOT THREE
            # LINES DOWN ON PURPOSE. `iterations 0, calls 0` is the same
            # `tool_loop` row for a turn the model never asked a tool of and
            # a turn whose ask this engine threw away, and the `else` below
            # is where the throwing away happens. A counter inside the `if
            # run.tool_specs:` would read 0 for both, which is the ambiguity
            # rather than the instrument.
            run.tool_deltas_seen += 1
            # TASK 360: a post-tool guard still holding a sentence judges it
            # now, so held text never comes out after the call's frame.
            self._finish_echo(session, run)
            # The frame goes to the body BEFORE execution, so the console's
            # chip shows while the tool runs (`engine.py:1207-1209`, contract
            # 4.4; `args` is the one-line preview, never the payload).
            preview = _args_preview(delta.arguments_json)
            self._emit(session, run, frames.tool_call(run.run_id, delta.name, preview))
            # "A tool call means this is a WORKING turn ... flush it as speech
            # NOW" (`engine.py:1198-1206`, 2026-06-14): the held head is the
            # spoken placeholder in front of the tool, and holding it until the
            # tool returns is the dead air the placeholder exists to prevent.
            # BRIEF 515: a head the thinking filter still holds goes first.
            self._flush_think(session, run)
            self._flush_hold(session, run, mid_run=True)
            #: BRIEF 727 (b): speech in front of a tool goes now, unchecked.
            self._asked_unchecked(session, run)
            if run.tool_specs:
                run.pending_tool_calls.append(delta)
            else:
                # Tier A asks for tools it was not offered. `--enable-auto-tool-
                # choice --tool-call-parser qwen3_coder` (deploy/tier-a-vllm.
                # service:277-278) runs the parser whether or not the request
                # carried a `tools` field, so invented markup is stripped out of
                # `content` and arrives here instead -- reproduced in
                # `bench/12/partB/02-finish-reason-tool-calls-probe.txt`, and it
                # is what the flip probe's `finish_reason: "tool_calls"` with an
                # empty reply was (`bench/11/addendum/flip/probe-hold.txt`). The
                # cause is the prompt: `prompts/TOOLS.md` and `prompts/AGENTS.md`
                # are RRRobot copies that tell the model it has tools this brain
                # does not have yet. Nothing to execute, so it is logged and the
                # frame stands.
                run.tool_deltas_dropped += 1
                run.tools_free_call_at = len(self._written(run))
                # BRIEF 610: ONE warning per run, its first dropped call, with
                # the pass's kind; a later one on the same run is INFO.
                log.log(
                    logging.WARNING if run.tool_deltas_dropped == 1 else logging.INFO,
                    "run %s: the model called %r but this request offered no tools "
                    "(an empty registry, or the tool loop's final tools-free turn); "
                    "source=%s kind=%s cause=%s",
                    run.run_id,
                    delta.name,
                    _turn_source(run.turn),
                    run.turn.pass_kind or "-",
                    run.tools_free_cause or TOOLS_FREE_EMPTY,
                )
        elif isinstance(delta, UsageDelta):
            run.request_completion = delta.completion_tokens
            if add_usage:
                run.prompt_tokens = _add(run.prompt_tokens, delta.prompt_tokens)
                run.cached_tokens = _add(run.cached_tokens, delta.cached_tokens)
                run.completion_tokens = _add(run.completion_tokens, delta.completion_tokens)
            else:
                run.prompt_tokens = delta.prompt_tokens
                run.cached_tokens = delta.cached_tokens
                run.completion_tokens = delta.completion_tokens
        elif isinstance(delta, ReasoningDelta):
            # Reasoning never reaches the robot socket or TTS
            # (`docs/rules/brain-core.md`, "Web-only frames").
            pass
        return ""

    def _consume_spoken(self, session: _Session, run: Run, spoken: str) -> str:
        """Text the thinking filter released, onto the run (pre-515 `_consume`)."""
        if not spoken:
            return ""
        # Task 11 Part B.4: the head-hold decides what leaves now. It
        # returns the delta unchanged once classification is over, which is
        # after the first non-sentinel character of every ordinary reply,
        # so the streamed text and its order are untouched. `run.text` is
        # the RELEASED text, which is what makes the SILENT persistence
        # rule ("assistant row text ``""``", `engine.py:1439-1443`) fall
        # out of the same code path rather than needing a second one.
        text = (self._hold_for(run).feed(spoken)
                if self.silence or self._directive_guarded(run) or self._asks_removal(run)
                else spoken)
        if not text:
            return ""
        return self._past_read_back(session, run, text)

    def _past_read_back(self, session: _Session, run: Run, text: str) -> str:
        """BRIEF 692: the read-back guard, then the echo guard, then the voice.

        THE JUDGEMENT IS HERE, BEFORE `_emit_delta`, and that is what keeps
        it before audio: the `assistant_delta` frame `_emit_delta` sends is
        what the voice gateway's clause cutter reads, and the first-clause
        cut (`_one_request`) is taken on what this returns, so a held opening
        has reached neither the speaker nor the cut.
        """
        guard = self._read_back_for(run)
        if guard is not None:
            text = guard.feed(text)
            if not text:
                return ""
        #: BRIEF 727 (b): an opening question is held for its check.
        text = self._asked_feed(run, text)
        if not text:
            return ""
        return self._onward(session, run, text)

    def _onward(self, session: _Session, run: Run, text: str) -> str:
        """Released text past the echo guard onto the run and the voice."""
        if run.echo is not None:
            # D-E2: a continuation that re-says the reply says it once.
            text = run.echo.feed(text)
            if not text:
                return ""
        run.text += text
        self._emit_delta(session, run, text)
        return text

    def _think_for(self, run: Run) -> ThinkFilter | None:
        """This run's thinking filter (brief 515), made on first use.

        `None` for a run whose reply is not spoken (`think_filter.
        filtered_trigger`): the inner life's pass and the goal steps are
        left exactly as they were.
        """
        if run.run_id in self._thinks:
            return self._thinks[run.run_id]
        #: BRIEF suspect: his words, already on the run (`Turn.text`), on his
        #: own voice or web turn only; no read.
        asked = run.turn.text if run.turn.trigger in ("voice", "web") else None
        think = (ThinkFilter(listener=self._listener_for(run), asked=asked)
                 if filtered_trigger(run.turn.trigger) else None)
        self._thinks[run.run_id] = think
        return think

    def _listener_for(self, run: Run) -> str:
        """BRIEF sixteen: who this spoken reply is said to, by name, for the
        thinking filter's narration rule: the run's bound label
        (`_speaker_label`), else the household's (`think_filter.listener_name`).
        A lookup that fails is the household's: never the turn's cost."""
        try:
            label = self._speaker_label(run)
        except Exception:  # noqa: BLE001 - the default listener is the reply as it was
            label = None
        return listener_name(label)

    def _read_back_for(self, run: Run) -> ReadBackGuard | None:
        """BRIEF 692: this run's read-back guard, made on its first spoken text.

        His voice or web turn only (`_late_serves`: not a pass, not the inner
        life, not read-only), and only while nothing of the reply has been
        released: a label can only open a reply. The labels are the ones the
        assembler could have put on his line -- his resolved label
        (`_speaker_label`, the `f"{speaker}: {user_text}"` head), his raw
        diarizer tag, and the history's `user` -- and his words are the turn's.
        """
        guard = run.read_back
        if guard is not None or run.text:
            return guard
        try:
            if not self._late_serves(run):
                return None
            labels = [self._speaker_label(run), run.turn.speaker, USER_LABEL]
            run.read_back = guard = ReadBackGuard(labels, run.turn.text or "")
        except Exception:  # noqa: BLE001 - no guard is the reply as it was
            log.debug("read-back: no guard for %s", run.run_id, exc_info=True)
            return None
        return guard

    def _finish_read_back(self, session: _Session, run: Run) -> str:
        """BRIEF 692: a stretch of reply ended; judge what the guard holds.

        Called after the thinking filter's own release at every place a
        stretch ends (`_flush_think`, `_release_think_head`). What it frees
        goes on through the echo guard to the voice; a line it drops is off
        the record too (`run.text` never carries it, so neither does the
        `turns` row nor the history the next turn is shown).
        """
        guard = run.read_back
        if guard is None or not guard.active:
            return ""
        text = guard.finish()
        if not text:
            return ""
        #: BRIEF 727 (b): the opening's check sees it too.
        text = self._asked_feed(run, text)
        if not text:
            return ""
        return self._onward(session, run, text)

    def _record_read_back(self, run: Run) -> None:
        """BRIEF 692: one `read_back_dropped` row for a run whose guard dropped
        a line (`echo.READ_BACK_ROW_KEYS`). A record never costs the turn."""
        guard = run.read_back
        if guard is None or not guard.passes:
            return
        try:
            self.store.append("ledger", {"source": "gateway", "json": {
                "event": READ_BACK_EVENT, "run_id": run.run_id,
                "session_id": run.session_id, "label": guard.label,
                "pass": guard.passes, "dropped_chars": guard.dropped,
                "followed": guard.followed}}, writer=self.writer)
        except Exception:  # noqa: BLE001 - a record never costs the turn
            log.debug("read_back_dropped row failed for %s", run.run_id, exc_info=True)

    def _flush_think(self, session: _Session, run: Run) -> str:
        """End of a stretch of reply: release a head the filter still holds.

        Idempotent. Called at the terminal, at a tool call and at finalize,
        each BEFORE the head-hold's own flush, so held speech keeps its order.
        BRIEF 692: then the read-back guard's verdict on what it holds.
        """
        think = self._thinks.get(run.run_id)
        released = (self._consume_pieces(session, run, think.flush_pieces())
                    if think is not None else "")
        return released + self._finish_read_back(session, run)

    def _release_think_head(self, session: _Session, run: Run) -> str:
        """A request's stream ended: a head the filter holds is decided now.

        The next request (a burst, the hold path's continuation) continues
        from the text RELEASED, so a head held across the boundary would be
        missing from its prefix and the reply would start again.
        """
        think = self._thinks.get(run.run_id)
        released = (self._consume_pieces(session, run, think.release_head())
                    if think is not None else "")
        return released + self._finish_read_back(session, run)

    def _consume_pieces(self, session: _Session, run: Run, pieces: list[str]) -> str:
        """Each released piece as its own delta, so the frames are the deltas."""
        return "".join(self._consume_spoken(session, run, p) for p in pieces)

    def _record_thinking(self, run: Run) -> None:
        """BRIEF 515: the thinking a reply carried, in its own row field.

        One `ledger` row per run that carried any, none for a clean reply,
        beside `stripped_cues` and for the same reason (`runs` has no json
        column): `{"event": "reply_thinking", "run_id", "session_id",
        "trigger", "forms", "thinking_chars", "thinking"}`. The console reads
        it there; the `turns` row holds the spoken words only.
        """
        think = self._thinks.pop(run.run_id, None)
        if think is None or not think.found:
            return
        thought = think.thinking_text
        try:
            self.store.append(
                "ledger",
                {
                    "source": "gateway",
                    "json": {
                        "event": THINKING_EVENT,
                        "run_id": run.run_id,
                        "session_id": run.session_id,
                        "trigger": run.turn.trigger,
                        "forms": list(think.forms),
                        "thinking_chars": len(thought),
                        "thinking": thought[:THINKING_ROW_MAX_CHARS],
                    },
                },
                writer=self.writer,
            )
        except Exception:  # noqa: BLE001 - an instrument is not a turn
            log.debug("reply_thinking row failed for %s", run.run_id, exc_info=True)

    def _hold_for(self, run: Run) -> Any:
        """This run's head-hold, made on first use (task 11 Part B.4).

        **TASK 219 STEP 2: a REMARK run gets a different hold.** Selected on the
        trigger STRING (`SOCIAL_TRIGGER`, `"proactive"`) and never on the
        admission priority 20, which `ritual` shares -- a priority test would
        put every ritual turn behind the terminal too. A remark's reply is a
        deliberation until its last token and `l4.words` only classifies it at
        the terminal, so `gates.RemarkHold` holds every delta that far; the
        ordinary hold, and therefore every ordinary reply, is untouched.

        `remark_silence` unwired means today's behaviour, deliberately: this
        picks the remark hold only when the app has given it one, so a caller
        that wires `silence` alone (every test harness written before 219, and
        `BRAIN_SILENCE=0`) still gets exactly the hold it asked for.
        """
        hold = self._holds.get(run.run_id)
        if hold is None:
            factory = self.silence
            if run.turn.trigger == SOCIAL_TRIGGER and self.remark_silence is not None:
                factory = self.remark_silence
            elif self._asks_removal(run):
                #: BRIEF 790 (3): his removal ask is held to its terminal, so a
                #: claimed write with nothing behind it is never spoken.
                factory = _ClaimHold
            elif self._directive_guarded(run):
                #: BRIEF 398: a spoken robot turn with a directive in play is
                #: held to its TERMINAL, as a remark is, so the deliverer can
                #: read the whole reply before the speaker hears a byte of it.
                #: Nothing else changes: the hold's sentinel decline is the
                #: ordinary one, and every other reply is released whole.
                factory = _directive_hold
            hold = factory() if factory is not None else None
            #: BRIEF 690 (5): a remark hold's checks are keyed by this run.
            if hold is not None and hasattr(hold, "run_id"):
                hold.run_id = run.run_id
            #: BRIEF 646: an afterthought's follow-up is judged at the terminal
            #: (empty, a tag alone, a greeting or farewell, a repeat: dropped).
            if hold is not None and hasattr(hold, "guard") \
                    and run.turn.trigger == SOCIAL_TRIGGER and self.afterthought is not None:
                try:
                    if self.afterthought.is_follow_up(run.turn):
                        hold.guard = functools.partial(self.afterthought.guard, run.run_id)
                        #: BRIEF 660: and its cut, before the guard.
                        if hasattr(hold, "edit") and hasattr(self.afterthought, "edit"):
                            hold.edit = functools.partial(self.afterthought.edit, run.run_id)
                except Exception:  # noqa: BLE001 - no guard is the hold as it was
                    log.debug("afterthought: no guard for %s", run.run_id, exc_info=True)
            self._holds[run.run_id] = hold
        return hold

    def _directive_guarded(self, run: Run) -> bool:
        """Does the deliverer read this run's reply before it is spoken? (398.)

        A robot-own turn spoken on the person's session
        (`states.SPOKEN_ROBOT_TRIGGERS`) with at least one directive in play:
        its own `Turn.directives`, or one another turn carried within
        `directive_echo.RECENT_S`. Decided ONCE per run, when the hold is
        made, and kept on the run's hold table: a directive noted mid-reply
        does not change a decision already taken. A person's turn is never
        guarded.
        """
        decided = self._guarded.get(run.run_id)
        if decided is None:
            decided = (run.turn.trigger in SPOKEN_ROBOT_TRIGGERS
                       and bool(self._directives_in_play(run)))
            self._guarded[run.run_id] = decided
        return decided

    def _directives_in_play(self, run: Run) -> list[str]:
        """Every directive the vote reads for this run: its own, then recent."""
        own = [d for d in run.turn.directives if isinstance(d, str) and d.strip()]
        return own + [d for d in self.recent_directives.recent(now=time.time())
                      if d not in own]

    def _directive_refused(self, run: Run, hold: Any) -> bool:
        """BRIEF 398 (2): the deliverer's verdict on the held reply, at its terminal.

        Called by `_flush_hold` before the hold's own flush, on a guarded run
        only. A reply that restates a directive (`directive_echo.restates`,
        381's 3/3 lexical vote) is TAKEN OUT OF THE HOLD, so the flush below
        releases nothing and the attempt ends SILENT with no delta -- the
        speaker hears nothing -- and the verdict stays on the run for `_drive`,
        which writes the row and retries once. A sentinel decline is the
        model's own choice and is never judged.
        """
        if not self._directive_guarded(run):
            return False
        held = str(getattr(hold, "held", "") or "")
        if not held.strip() or contains_sentinel(held):
            return False
        verdict = directive_echo.restates(
            held, self._directives_in_play(run), own=run.turn.directives)
        if verdict is None:
            return False
        run.directive_refusal = verdict
        run.directive_refused_text = held
        hold.held = ""
        return True

    def _written(self, run: Run) -> str:
        """Everything the model has written on this run: RELEASED plus still HELD.

        **TASK 219 STEP 2, and it is the tool loop's correctness and not a
        nicety.** `run.text` is the released text, and for an ordinary turn
        that is the whole of it -- this returns `run.text` unchanged and every
        pre-219 reading is byte-identical. For a remark the hold is still
        holding the head when the tool result comes back, so
        `_assistant_tool_message(run, calls, run.text[mark:])` would hand the
        model an EMPTY assistant message and the model would start its reply
        again from the top. The hold still holds the first attempt, so the two
        would then be released as one reply: a duplicated deliberation, longer
        than either, and more likely to be refused `overlong` for a reason that
        was the engine's and not the model's.

        The held text is NOT taken by this read. The model continues from it
        (it is in the message) and the hold still holds it, so at the terminal
        the hold's verdict is taken over head + continuation, which is the
        whole reply exactly once.
        """
        hold = self._holds.get(run.run_id)
        if hold is None or not getattr(hold, "holds_to_terminal", False):
            return run.text
        return run.text + (getattr(hold, "held", "") or "")

    def _remark_held(self, run: Run) -> bool:
        """Held to its terminal as a robot's own line is: not his removal ask
        (BRIEF 790 (3): his turn keeps 670's after-calls and silent steps; its
        hold only keeps a claimed write from being heard)."""
        return self._holds_to_terminal(run) and not isinstance(
            self._holds.get(run.run_id), _ClaimHold)

    def _holds_to_terminal(self, run: Run) -> bool:
        """Is this run's speech held until its terminal? (219 step 2.)

        Read off the HOLD rather than off the trigger, so the one question
        "will anything leave this run before its terminal" has one answer and
        the two readers (`_flush_hold`'s mid-run refusal and `_stream_once`'s
        routing) cannot disagree about a run.
        """
        return bool(getattr(self._hold_for(run), "holds_to_terminal", False))

    def _flush_hold(
        self, session: _Session, run: Run, *, mid_run: bool = False
    ) -> bool:
        """End the head-hold classification. Returns "the run declined".

        The two rules of rules section 4 that live here: `engine.py:1240-1245`
        (M1), a still-classifying head that is not a sentinel is flushed "else
        withheld prose / a body-action tag is lost from wire AND log"; and
        `engine.py:1292-1301`, a head that contains the sentinel is the
        whole-turn decline and is emitted nowhere. Idempotent, because both
        `_terminal_for` and `_finalize` call it -- the second is for the abort
        and error paths, which never reach the first.
        """
        hold = self._holds.get(run.run_id)
        if hold is None:
            return False
        if not mid_run and not getattr(hold, "_flushed", False):
            self._directive_refused(run, hold)
        if mid_run and getattr(hold, "holds_to_terminal", False):
            # TASK 219 STEP 2. The ONE caller that passes `mid_run` is the
            # `ToolCallDelta` branch, whose rule ("a tool call means this is a
            # WORKING turn ... flush it as speech NOW") is right for an answer
            # and is the exact door the 19:20 deliberation would still have
            # walked out of: run `r7eaa9651b420` made a tool call BETWEEN its
            # two `turn_request`s. A remark holds through it. Nothing else
            # changes -- the tool_call FRAME is still emitted above this, so
            # the console's chip still shows while the tool runs; what is
            # withheld is the speech, which is the whole step.
            return False
        released, declined = hold.flush()
        take = getattr(hold, "take_withheld", None)
        withheld = take() if callable(take) else ""
        if withheld:
            # TASK 219 STEP 2: THE RECORD WITHOUT THE WIRE. Rules 4's M1 says
            # withheld prose must not be "lost from wire AND log"; 219 takes it
            # off the wire on purpose, so the log is the only place left and it
            # has to be kept. `run.text` is what `_persist_assistant_turn`
            # writes, which is where `deliver.await_terminal` reads it and
            # `l4.words` measures `note_chars` to write the `overlong` row.
            # NOT emitted, and `run.seq` therefore stays where it was: the
            # delta count is still the honest "nothing reached the speaker",
            # which is what invariant 4 is defined on.
            run.text += withheld
            if not declined and getattr(hold, "refused", False):
                #: BRIEF 849b: refused by its line checks, not trimmed by the
                #: length bound or dropped as an afterthought.
                run.withheld = True
        if released and not declined:
            #: BRIEF 692: a head the hold kept goes past the read-back guard
            #: as every delta does, and the stretch ends here, so it is judged.
            guard = self._read_back_for(run)
            if guard is not None and guard.active:
                released = guard.feed(released) + guard.finish()
        if released:
            #: BRIEF 727 (b): a head the hold kept is the reply's opening too.
            released = self._asked_feed(run, released)
        if released:
            run.text += released
            self._emit_delta(session, run, released)
        return declined

    async def _precheck_terminal(self, run: Run) -> None:
        """**BRIEF 715 (i): A REMARK'S BLOCKING CHECK, OFF THE LOOP, BEFORE ITS
        TERMINAL.** The hold's `precheck` (`l4.precheck_run`: the recount's
        search of the store) on the held text, on a worker thread
        (`gates.precheck_hold`), so `_terminal_for`'s synchronous flush only
        reads its verdict. Not at a tool loop's mid-run pass (the reply is not
        finished). Never raises."""
        if getattr(run, "pending_tool_calls", None) or getattr(run, "late_fold", None) is not None:
            return
        hold = self._holds.get(run.run_id)
        if hold is None:
            return
        from .gates import precheck_hold

        await precheck_hold(hold)

    def _terminal_for(self, session: _Session, run: Run) -> tuple[RunState, str]:
        # **TASK 219 STEP 2: THIS IS CALLED PER TOOL-LOOP ITERATION AND IS NOT
        # ALWAYS THE TERMINAL.** `_tool_loop` runs `_stream_once` in a while
        # loop and every path out of it ends here, so a run that asked for a
        # tool reaches this method with more requests to come. For an ordinary
        # turn flushing here is the point -- the head in front of the tool is
        # the spoken placeholder. For a remark it would hand the deliberation's
        # head to the speaker through the back of the same door `_consume`'s
        # ToolCallDelta branch was closed at, and run `r7eaa9651b420` made a
        # tool call, so this is the live shape and not a hypothetical. Pending
        # calls ARE "the loop will go round again": `_tool_loop` continues on
        # exactly `calls` being non-empty.
        self._flush_think(session, run)
        #: BRIEF 790 (3): a claimed write with nothing behind it is decided
        #: HERE, before the hold lets go of it; the tool loop re-asks it.
        claim = not run.pending_tool_calls and self._claim_owed(run)
        declined = self._flush_hold(
            session, run,
            mid_run=bool(run.pending_tool_calls) or run.late_fold is not None or claim)
        if claim:
            run.claim_owed = True
            return RunState.FINAL, ""
        #: BRIEF 727 (b): nothing is left held past a stretch's end.
        self._asked_unchecked(session, run)
        if declined:
            # Rules 4, "Whole-turn SILENT test": the head never became speech.
            # `engine.py:1444-1456`: a SILENT on a direct turn is a misfire,
            # "(2026-06-10: Ryan caught direct questions being swallowed; the
            # quiet-wake rules had leaked)". The alert transport changes with
            # the port, so this is a warning on the operator's log.
            if run.turn.trigger in ("voice", "web"):
                log.warning(
                    "silent-misfire: run %s declined a direct %s turn with %s",
                    run.run_id,
                    run.turn.trigger,
                    "the silence sentinel",
                )
            return RunState.SILENT, "structural-silence"
        if run.seq == 0:
            # Invariant 4: "A `silent` run has zero deltas." Defined on the
            # delta count, not on the text, so the invariant holds by
            # construction: a run that emitted anything can never end SILENT.
            # `engine.py:1292-1301` tests the same thing ("`seq == 0` and
            # still classifying"). The two definitions agree because the hold
            # is the only thing that can keep a non-empty reply at seq 0, and
            # it does that only for the sentinel: an empty reply is SILENT
            # with no reason, a declined one is SILENT with `structural-silence`.
            return RunState.SILENT, ""
        return RunState.FINAL, ""

    async def _await_buffer(
        self, session: _Session, run: Run, progress: SpeechProgress
    ) -> None:
        """Hold until the unspoken text buffer is under the threshold.

        The buffer is `SpeechProgress`: reply characters emitted minus reply
        characters whose audio has been sent to the Pi, at `chars_per_s`. The
        watchdog is re-armed on every nap, because waiting on the speaker is
        not the provider stalling.

        The wait ends the moment the session's hook stops being the one it
        started on -- the speaker's socket closed, or another socket took the
        session over. A wait that outlived its speaker would hold the reply
        against speech that is never going to be produced; the next boundary
        resolves whatever is there now.

        **The Part D addendum: the wait may not depend on text the speaker is
        holding.** Task 10 Part D's measurement deadlocked here
        (`bench/10/runs/d-paced/BLOCK.md`): the threshold is 90 characters at
        the defaults, the speaker's `ClauseCutter` holds a clause with no
        sentence mark in it up to 200 characters before it forces a cut, and
        text inside the cutter counts as emitted and not spoken. The engine
        waited for the cutter; the cutter waited for the engine.

        So a poll interval in which the buffer did not move at all is read as
        "the speaker is idle with text pending only in its cutter", and the
        speaker is asked to cut it (`SpeechProgress.request_flush`). The check
        is on *no progress* rather than on entering the wait, so a reply whose
        clauses are draining normally is never cut mid-sentence. A speaker that
        registers no flush hook is not covered -- and does not need to be:
        with no cutter between `note_emitted` and `note_spoken` there is no
        text to hold. The alternative fix, flooring the threshold at
        `LATER_CUT_MAX_CHARS / chars_per_s` = 13.3 s, was not taken: it removes
        the deadlock by removing the pacing.
        """
        started = self.clock.now()
        buffer_s = self.pacing.buffer_s
        last: int | None = None
        try:
            while not run.finalized and not self._closed:
                if self._progress_for(run.session_id) is not progress:
                    return
                unspoken = progress.unspoken_chars()
                left = progress.unspoken_seconds(self.pacing.chars_per_s) - buffer_s
                if left <= 0:
                    return
                flushed = False
                if last is not None and unspoken >= last:
                    flushed = progress.request_flush()
                last = unspoken
                self._arm_watchdog(session, run)
                # After a flush the clause is being synthesised, so re-check at
                # the poll rate rather than sleeping out the whole backlog.
                await self._sleep(
                    PACING_POLL_S if flushed else max(PACING_POLL_S, min(left, buffer_s))
                )
        finally:
            run.pacing_wait_s += self.clock.now() - started

    async def _await_first_audio(
        self, session: _Session, run: Run, progress: SpeechProgress
    ) -> None:
        """`paced_first_clause`: hold burst 2 until the first audio frame went.

        The mode's whole claim is that the opening clause reaches the Pi's
        speaker before the rest of the reply is even asked for, so the gate on
        burst 2 is `SpeechProgress.first_audio_sent` -- set where the voice
        session marks `first_audio` -- and not the buffer.

        Two ways out that are not "the audio went", because a wait with one
        exit is the bug this addendum is fixing:

        * the speaker consumed everything that was emitted and produced no
          audio at all (`unspoken == 0` with something emitted): a TTS backend
          that refused the clause, an opening that was all emoji. There will be
          no first audio for this turn, so the reply carries on under `paced`'s
          own rule from here.
        * the hook stopped being the one this wait started on, as in
          `_await_buffer`.

        and, as there, a poll interval with nothing moving asks the speaker to
        flush the clause it is holding -- which is the case that matters most
        here, since the opening burst is cut at a *clause* boundary and its
        remainder may carry no sentence mark at all.
        """
        started = self.clock.now()
        last: int | None = None
        try:
            while not run.finalized and not self._closed:
                if self._progress_for(run.session_id) is not progress:
                    return
                if progress.first_audio_sent:
                    return
                unspoken = progress.unspoken_chars()
                if unspoken == 0 and progress.emitted_chars > 0:
                    return
                if last is not None and unspoken >= last:
                    progress.request_flush()
                last = unspoken
                self._arm_watchdog(session, run)
                await self._sleep(PACING_POLL_S)
        finally:
            run.pacing_wait_s += self.clock.now() - started

    async def _sleep(self, delay: float, *, wake: _AudioWaiter | None = None) -> None:
        """`asyncio.sleep` on the injectable clock, so a test can drive it.

        `wake` is `first_clause_hold`'s `RELEASE_EVENT` knob and nothing else:
        the sleep also ends the moment the speaker marks the first audio, so
        the continuation is submitted ON that mark instead of up to
        `PACING_POLL_S` after it. Task 11's addendum measured that interval on
        the robot -- request 2 started 0.046-0.246 s (p50 0.213) after the
        `first_audio` mark on all nine of the arm's aborted requests
        (`bench/11/addendum/runs/first_clause_hold/ledger-audit.txt`) -- and
        `bench/12/ttft/ANALYSIS.md` is why it is worth a knob.
        """
        waiter: asyncio.Future[None] = asyncio.get_running_loop().create_future()

        def fire() -> None:
            if not waiter.done():
                waiter.set_result(None)

        if wake is not None:
            wake.arm(fire)
        timer = self.clock.call_later(delay, fire)
        try:
            await waiter
        finally:
            timer.cancel()
            if wake is not None:
                wake.arm(None)

    def _audio_waiter(self, progress: SpeechProgress) -> _AudioWaiter | None:
        """The hold's first-audio wake-up, registered once for the whole wait.

        `None` in the shipped `poll` mode, which is the byte-identical path:
        no waiter is registered, nothing is handed to the speaker, and the wait
        is exactly what the addendum measured.
        """
        if not self.pacing.hold_release_event:
            return None
        waiter = _AudioWaiter(asyncio.get_running_loop())
        if progress.add_first_audio_waiter(waiter.wake):
            # The audio beat the registration. The loop's own
            # `first_audio_sent` check on the next pass is what releases the
            # hold; there is nothing to wake.
            return None
        return waiter

    def _wire_priority(self, run: Run) -> int:
        """The priority vLLM is served with, for this run.

        `self.priority` is the engine's default and is 0 on the one engine this
        brain builds (`app.py:1527`, no `priority=`), which is what an
        interactive turn must keep. A turn may name its own instead --
        `Turn.wire_priority` -- and exactly one does: the inner voice's
        proposer, at `AMBIENT_PRIORITY`. Read through `getattr` so a `Turn`
        double in a test that predates the field still works.
        """
        named = getattr(run.turn, "wire_priority", None)
        return self.priority if named is None else int(named)

    def _burst_request(
        self, run: Run, base: list[dict[str, Any]], text_so_far: str, max_tokens: int
    ) -> TurnRequest:
        """Burst k: the same prefix, plus the reply so far to be continued."""
        run.requests_sent += 1
        request = self._burst_shape(run, base, text_so_far, max_tokens)
        _enter_leg(run, "request_row_ms")  # BRIEF 896
        #: BRIEF 672: request 1 claims (or aborts) the speculation BEFORE its
        #: rows, so `commit_to_submit` says which happened.
        self._claim_speculation(run, request)
        self._record_request(run, self._recorded_request(run, request), run.requests_sent)
        if run.requests_sent == 1:
            self._record_submit(run)
        return request

    def _burst_shape(
        self, run: Run, base: list[dict[str, Any]], text_so_far: str, max_tokens: int
    ) -> TurnRequest:
        """`_burst_request`'s request, built and nothing recorded: the one
        builder the speculative start (BRIEF 672) and the run share."""
        messages = list(base)
        if text_so_far:
            messages.append({"role": "assistant", "content": text_so_far})
        return TurnRequest(
            tier=self.tier,
            priority=self._wire_priority(run),
            deadline_s=self.deadline_s,
            thinking=self.thinking,
            thinking_budget=self.thinking_budget,
            messages=messages,
            tools=run.tool_specs or run.shown_tools,
            max_tokens=max_tokens,
            continue_final_message=bool(text_so_far),
            # TASK 94 A.1; the console's setting for a reply, THINKING for an
            # inner-voice pass (brief 721).
            **self._sampling_for(run),
            ledger_extra=self._finish_probe(run, run.requests_sent),
            tags={
                "consumer": "turn",
                "run_id": run.run_id,
                "session": run.session_id,
                "burst": str(run.bursts + 1),
                **self._his_tag(run),
            },
        )

    def _request_for(self, run: Run, ahead: Any = None) -> TurnRequest:
        # Contract 3.1: a model-visible per-turn directive, never persisted.
        # It joins the *leading* system message as a delimited final section
        # and is never a second `system` turn: Qwen3's template answers HTTP
        # 400 "System message must be at the beginning", which cost two live
        # turns in task 09 Part D.5. The assembler does the merge itself, so
        # the section is charged to the tail budget and lands after the
        # aligned prefix, where it cannot disturb a cached block (task 10
        # Part A.1).
        run.requests_sent += 1
        request = self._request_shape(run, self._messages_for(run, ahead=ahead))
        _enter_leg(run, "request_row_ms")  # BRIEF 896
        self._claim_speculation(run, request)
        self._record_request(run, self._recorded_request(run, request), run.requests_sent)
        if run.requests_sent == 1:
            self._record_submit(run)
        return request

    def _request_shape(self, run: Run, messages: list[dict[str, Any]]) -> TurnRequest:
        """`_request_for`'s request, built and nothing recorded (BRIEF 672)."""
        return TurnRequest(
            tier=self.tier,
            priority=self._wire_priority(run),
            deadline_s=self.deadline_s,
            thinking=self.thinking,
            thinking_budget=self.thinking_budget,
            messages=messages,
            tools=run.tool_specs or run.shown_tools,
            max_tokens=self.token_bound(run),
            # TASK 94 A.1; the console's setting for a reply, THINKING for an
            # inner-voice pass (brief 721).
            **self._sampling_for(run),
            ledger_extra=self._finish_probe(run, run.requests_sent),
            tags={"consumer": "turn", "run_id": run.run_id, "session": run.session_id,
                  **self._correction_tags(run), **self._his_tag(run)},
        )

    def _his_tag(self, run: Run) -> dict[str, str]:
        """The 2026-12-03 pool fault: his turn (a person on voice or web, at
        priority 0) is marked so the gateway never makes it wait for a
        connection (`gateway/pool.py`). A speculation's request is re-tagged
        with this run's tags when the run adopts it."""
        if self._wire_priority(run) == 0 and _turn_source(run.turn) in ("voice", "web"):
            return {HIS_TURN_TAG: "1"}
        return {}

    def _sampling_for(self, run: Run) -> dict[str, Any]:
        """The sampling fields this run's requests carry: the env default
        (`self.sampling`) with the console's set fields over it, read from
        `self.console_sampling` at the run's FIRST request and kept on the
        run, so every burst decodes as its opening did even if the setting
        moves mid-reply.

        BRIEF 721: THE INNER VOICE LEAVES THE REPLY'S SETTING. A run that
        SPEAKS (the reply, its speculative start, the unprompted lines) takes
        the env default with the console's reply setting over it, as before.
        A run that THINKS (`sampling.work_for_turn`: the inner life's pass,
        the proposer's observation, any private pass by kind) takes the
        table's THINKING row with the console's THINKING group over it, and
        neither `BRAIN_TURN_*` nor the reply's console setting reaches it.
        """
        kept = getattr(run, "sampling_sent", None)
        if kept is None:
            work = _sampling.work_for_turn(getattr(run, "turn", None))
            if work == _sampling.THINKING:
                kept = _sampling.request_kwargs(_sampling.THINKING)
            else:
                kept = _sampling.overlay(self.sampling,
                                         self.console_sampling).as_request_kwargs()
            #: BRIEF 722: the console's word list for this run's work
            #: (SPEAKING, or THINKING for a ticked entry), kept with the
            #: sampling so every burst carries what the opening did. Tier A
            #: alone: the ids are its tokenizer's.
            group = (_word_bias.THINKING if work == _sampling.THINKING
                     else _word_bias.SPEAKING)
            if str(self.tier) == "a":
                kept = {**kept, **_word_bias.request_fields(self.word_bias, group)}
                run.word_bias_sent = _word_bias.entries_for(self.word_bias, group) or None
            run.sampling_sent = kept
        return dict(kept)

    def _correction_tags(self, run: Run) -> dict[str, str]:
        """BRIEF 660 (planning's ruling): a correction's follow-up passes the
        gateway's speech hold (`gateway.HOLD_EXEMPT_CORRECTION`); every other
        request is tagged as before. Decided once per run."""
        decided = self._correcting.get(run.run_id)
        if decided is None:
            decided = False
            after = self.afterthought
            if after is not None and run.turn.trigger == SOCIAL_TRIGGER:
                try:
                    decided = bool(after.corrects(run.turn))
                except Exception:  # noqa: BLE001 - not known is not exempt
                    decided = False
            if decided:
                from .afterthought import note_correction_run

                note_correction_run(run.run_id)
            if len(self._correcting) > 256:
                self._correcting.clear()
            self._correcting[run.run_id] = decided
        if not decided:
            return {}
        from ..gateway.gateway import HOLD_EXEMPT_CORRECTION, HOLD_EXEMPT_TAG

        return {HOLD_EXEMPT_TAG: HOLD_EXEMPT_CORRECTION}

    # ------------------------------------------ task 73 Part A: the record

    def _finish_probe(self, run: Run, index: int) -> Any:
        """Request 1's own finish reason, off the gateway's own ledger row.

        TASK 73 A.1 FIELD 2, AND WHY IT IS NOT DERIVED. The engine can guess:
        a `ToolCallDelta` arrived so it must have been `tool_calls`,
        `produced >= take` so it must have been `length`. Both are arithmetic
        wearing a label, and `produced` is itself an ESTIMATE whenever the
        usage block did not arrive (`_one_request`, "charge an estimate so
        the budget still moves"). The gateway has the real string on
        `_Call.finish` and puts it on the row it writes in `stream_turn`'s
        `finally`; `ledger_extra` is the hook that hands a caller that row,
        at row time, after the last chunk, at the cost of one function call
        and NO round trip. This is that hook used as a read.

        Only request 1 carries the probe -- that is the request the hold path
        aborts and the one whose finish reason the ledger has never had. It
        returns `None`, so the gateway's own row shape is unchanged: nothing
        is added to it and nothing can collide with a declared column.
        """
        if index != 1:
            return None

        def probe(row: Any) -> None:
            if run.request1_finish_reason is None:
                run.request1_finish_reason = getattr(row, "finish_reason", None)
            return None

        return probe

    def _history_region(self, session_id: str) -> Any:
        """This session's folded history region, or `None`.

        `.get`, never `session_history()`: an instrument must not CREATE the
        region for a session that has none, or the reading changes the thing
        read.
        """
        histories = getattr(self.assembler, "histories", None)
        if not isinstance(histories, Mapping):
            return None
        return histories.get(session_id)

    def _fold_state(self, region: Any) -> dict[str, Any]:
        """The region's state at the instant this request went out.

        Read through `getattr` with a default, one name at a time, because
        this runs on the turn path and a history implementation that has
        moved on must cost the row a null, never the turn an exception.
        """
        if region is None:
            return {}
        names = ("sealed_blocks", "max_blocks", "sealed_tokens", "lines_words",
                 "summary_words", "summaries", "summarised", "reseeds", "dropped",
                 "scale", "last_row_id", "boundary_seq", "layout", "at_ceiling",
                 "at_backstop",
                 # TASK 104 ITEM 4. Task 73 D.1's cut had NO durable record
                 # that it had ever fired: `promises_cut` lived only on
                 # `/health.history` as a per-process counter, so across the
                 # 17 brain restarts since the fix landed there was no
                 # evidence it had done anything on his history (results 104
                 # §5). It is a region counter and `dropped` is already here
                 # beside it; the two are not the same number and the
                 # docstring at `history.py` says why.
                 "promises_cut")
        state: dict[str, Any] = {}
        for name in names:
            try:
                value = getattr(region, name, None)
            except Exception:  # noqa: BLE001 - a property that raises is a null
                value = None
            if isinstance(value, bool | int | float | str) or value is None:
                state[name] = value
        return state

    def _record_request(self, run: Run, request: TurnRequest, index: int) -> None:
        """One `turn_request` ledger row: enough to rebuild this body exactly.

        TASK 73 PART A.2. Part B of this task established that **the request
        bodies were never recorded** -- zero ledger rows in the whole store
        match `"messages"`, `"tools":`, `"system"` or `"prompt":`, against
        positive controls of 3,616 and 19,623 on the same reader -- so Part C
        had to RECONSTRUCT the request that failed instead of replaying it,
        and `turns.py:34`'s "model-visible, never persisted" directive is a
        floor no reconstruction can get under. This row is that floor removed
        for every request after it.

        BRIEF 724 amends the next paragraph: the request's text rides the
        row's `tail` and the `prompt_text` rows (`_store_prompt_text`), so a
        past request replays exactly; the other fields are as it says.

        THE PRIVACY RULE IS ENFORCED IN THE BUILDER, NOT HERE, and it is
        absolute: his text is a length and a hash. `messages` never carries
        content, the system message is `row_keys.system_sha` (the same one
        recipe the gateway's own row uses, so the two are joinable), and the
        directive's bytes ride only when the submitter has said they are ours
        (`Turn.system_context_ours`, False by default).

        IT IS THE SAME COST AS EVERY OTHER PER-TURN ROW THIS ENGINE WRITES.
        One `store.append`, synchronous, exactly as `_record_pacing`,
        `_record_recall` and `_record_tool_loop` are -- and the turn path
        already takes that lock mid-stream, in `_consume`, on the first delta
        (`_append_run_row(run, RunState.STREAMING)`). It cannot raise into
        the turn: the whole body is one `try`, and a failure costs the row
        and nothing else. It can be taken off with `record_requests=False`.
        """
        if not self.record_requests or self.store is None:
            # `store=None` is a real construction (`tests/test_prefix_warm.py`
            # builds one), and an instrument must not fill that engine's log
            # with its own tracebacks.
            return
        try:
            region = self._history_region(run.session_id)
            entries = list(getattr(region, "entries", ()) or ())
            #: BRIEF 724 (2): the tail on the row (only what the run's previous
            #: request did not carry), so this request can be replayed exactly
            #: -- on the live session only (`replay_sessions`); any other
            #: session's row keeps its shas.
            kept = run.session_id in getattr(self, "replay_sessions", turn_rows.REPLAY_SESSIONS)
            tail = None
            if kept:
                tail, run.request_keys = turn_rows.tail_record(
                    request.messages, run.request_keys)
            row = turn_rows.build_turn_request_row(
                run_id=run.run_id,
                session_id=run.session_id,
                request_index=index,
                tier=str(request.tier),
                messages=request.messages,
                tools=request.tools,
                max_tokens=request.max_tokens,
                temperature=request.temperature,
                # TASK 94 A.1. Off the REQUEST, never off `self.sampling`: the
                # row is a record of what was sent, and a row that read the
                # engine's intention instead would agree with itself for ever.
                sampling={
                    name: getattr(request, name, None)
                    for name in ("top_p", "top_k", "min_p",
                                 "presence_penalty", "seed",
                                 # BRIEF 722: the word list as SENT.
                                 "logit_bias", "bad_words")
                },
                word_bias=getattr(run, "word_bias_sent", None),
                stop=request.stop,
                priority=request.priority,
                thinking=bool(request.thinking),
                thinking_budget=request.thinking_budget,
                continue_final_message=bool(request.continue_final_message),
                directive=run.turn.system_context,
                directive_is_ours=bool(
                    getattr(run.turn, "system_context_ours", False)),
                history_row_ids=[
                    int(getattr(e, "row_id", 0) or 0) for e in entries],
                history_run_ids=[getattr(e, "run_id", None) for e in entries],
                fold=self._fold_state(region),
                # TASK 104 ITEM 4, set by `_note_room_block` when this
                # request's messages were assembled.
                room_chars=run.room_chars,
                room_sha=run.room_sha,
                scene_chars=run.scene_chars,
                scene_sha=run.scene_sha,
                noticed=run.noticed,
                bid_cause=run.bid_cause,
                sightings=run.sightings,
                choice_present=run.choice_present,
                item_present=run.item_present,
                frame_dropped=run.frame_dropped,
                tail=tail,
            )
            #: BRIEF 724 (2): the prefix and the tools once each by sha.
            listed = list(request.messages or ()) if kept else []
            system = (row["messages"][0]["sha"], listed[0].get("content")) if (
                listed and isinstance(listed[0], Mapping)
                and listed[0].get("role") == "system") else None
            tools = ((row[turn_rows.TURN_REQUEST_TOOLS_SHA], list(request.tools or ()))
                     if kept and row[turn_rows.TURN_REQUEST_TOOLS_SHA] else None)
        except Exception:
            log.exception("the turn_request ledger row for %s was not stored",
                          run.run_id)
            return
        run_id = run.run_id
        #: BRIEF 896: the first row's write is stamped on the legs' clock,
        #: start and end, for the `commit_to_submit` row queued after it.
        marks: list[float] | None = [] if index == 1 else None
        if marks is not None:
            with contextlib.suppress(Exception):
                run.request_write_marks = marks

        def write() -> None:
            if marks is not None:
                marks.append(time.monotonic())
            try:
                if system is not None:
                    self._store_prompt_text("system", *system)
                if tools is not None:
                    self._store_prompt_text("tools", *tools)
                self.store.append(
                    "ledger", {"source": "gateway", "json": row}, writer=self.writer
                )
            except Exception:
                log.exception("the turn_request ledger row for %s was not stored", run_id)
            finally:
                if marks is not None:
                    marks.append(time.monotonic())

        #: BRIEF 798b (3, 6): the row is built here; it and the prompt texts
        #: (`_store_prompt_text`'s read and its write, together) are made on
        #: the store's writer in that order (`_record_request` held his turn
        #: 20 times, `_store_prompt_text` 18).
        RunEngine._write_off_the_loop(self, write)

    #: BRIEF 724 (2): how far back the store is looked at for a text already
    #: kept, on a sha this process has not seen (`ledger_source_event_id`).
    PROMPT_TEXT_SCAN = 64

    def _store_prompt_text(self, kind: str, sha: str | None, text: Any) -> None:
        """One `prompt_text` row for `sha`, ONCE: a sha this process stored or
        found is never written again, and a sha it has not seen is looked for
        among the newest `PROMPT_TEXT_SCAN` such rows first (a restart re-seals
        the same prefix). Raises what the store raises; the caller's `try`
        costs the row and nothing else."""
        if not sha or text is None:
            return
        seen = getattr(self, "_prompt_texts", None)
        if seen is None:  # an engine a test made without `__init__`
            seen = self._prompt_texts = set()
        if sha in seen:
            return
        found = self.store.query("ledger", where={"source": "gateway",
                                                  "event": turn_rows.PROMPT_TEXT_EVENT},
                                 order="id desc", limit=self.PROMPT_TEXT_SCAN)
        if len(seen) > 4096:
            seen.clear()
        if any(isinstance(r.get("json"), Mapping) and r["json"].get("sha") == sha
               for r in found):
            seen.add(sha)
            return
        self.store.append("ledger", {"source": "gateway",
                                     "json": turn_rows.build_prompt_text_row(
                                         kind=kind, sha=sha, text=text)},
                          writer=self.writer)
        seen.add(sha)

    def _start_invited_reads(self, run: Run) -> asyncio.Future[Any] | None:
        """BRIEF 641: the invited section's reads, started on a worker thread,
        on a turn of his (`voice`, `web`) that the matcher reads as asking
        what is on its mind; None on every other turn (the matcher is pure,
        a few regexes). Never raises."""
        read = getattr(self.assembler, "invited_reads", None)
        if read is None or _turn_source(run.turn) not in ("voice", "web"):
            return None
        from ..context.invited import is_invitation

        if not is_invitation(run.turn.text):
            return None
        def timed() -> Any:
            #: BRIEF 667: marked, not bounded (the `commit_to_submit` legs).
            t0 = time.perf_counter()
            try:
                return read()
            finally:
                run.invited_ms = int((time.perf_counter() - t0) * 1000)

        try:
            return asyncio.ensure_future(asyncio.to_thread(timed))
        except Exception:  # noqa: BLE001 - the build reads them itself
            log.warning("engine: the invited reads could not start", exc_info=True)
            return None

    async def _invited_reads_done(self, reading: asyncio.Future[Any]) -> Any:
        try:
            return await reading
        except Exception:  # noqa: BLE001 - a turn is never lost to a read
            log.warning("engine: the invited reads failed", exc_info=True)
            return None

    def _raise_invited(self, run: Run, state: RunState) -> None:
        """BRIEF 641 (2): THE SAME QUEUE. A FINAL reply to his asking what is
        on its mind, whose prompt carried the agenda's item and whose words
        are ON it (`mind.subject.turn_on`, the one matcher), is the agenda
        raising that item, origin `invited` (`social.perform.invited_raise`),
        on a worker thread after the reply's row: nothing the reply waits on.
        Never raises."""
        item = run.invited
        if not item or not item.get("id") or state is not RunState.FINAL \
                or not (run.text or "").strip():
            return
        try:
            from mind import subject

            if not subject.turn_on(run.text, str(item.get("text") or "")):
                return
        except Exception:  # noqa: BLE001 - an unread match raises nothing
            log.debug("engine: the invited match failed", exc_info=True)
            return
        from ..social.perform import invited_raise

        said, at = run.text, time.time()

        async def _run() -> None:
            await asyncio.to_thread(invited_raise, self.store, dict(item), at=at,
                                    said=said, session_id=run.session_id,
                                    run_id=run.run_id)

        self._spawn(_run(), f"invited:{run.run_id}")

    def _raise_taken_up(self, run: Run, state: RunState) -> None:
        """BRIEF 633 (1), planning's rider 1: AN ITEM TAKEN UP INSIDE A REPLY
        IS RAISED. In the lively state the prompt offered its On-my-mind items
        to the reply (`AssembledContext.offered`); a FINAL reply whose words
        are ON one (`mind.subject.turn_on`, the one matcher) raised it, as the
        agenda raising it would (`social.perform.taken_up_raise`), on a worker
        thread after the reply's row. Never raises."""
        offered = getattr(run, "offered", ()) or ()
        if not offered or state is not RunState.FINAL or not (run.text or "").strip():
            return
        try:
            from mind import subject

            taken = [(k, t) for k, t in offered if k and subject.turn_on(run.text, t)]
        except Exception:  # noqa: BLE001 - an unread match raises nothing
            log.debug("engine: the taken-up match failed", exc_info=True)
            return
        if not taken:
            return
        from ..social.perform import taken_up_raise

        said, at = run.text, time.time()

        async def _run() -> None:
            for key, text in taken:
                await asyncio.to_thread(taken_up_raise, self.store, key, text, at=at,
                                        said=said, session_id=run.session_id,
                                        run_id=run.run_id)

        self._spawn(_run(), f"taken-up:{run.run_id}")

    def _note_voiced(self, run: Run, state: RunState) -> None:
        """BRIEF 725 (C3): THE FRAME OF A REPLY, BY ID. The On-my-mind items a
        lively reply was offered and its words are on, and an invited reply's
        item, are noted against the reply's run (`mind.voiced.note_frame`), so
        the answer judgement on his next turn books a question the reply
        asked against its row. On a worker thread after the reply's row; a
        reply with no such item notes nothing (its question is booked by
        meaning). Never raises."""
        if self.store is None or state is not RunState.FINAL or not (run.text or "").strip():
            return
        try:
            from mind import subject

            keys = [k for k, t in (getattr(run, "offered", ()) or ())
                    if str(k or "").startswith("curiosity.") and subject.turn_on(run.text, t)]
            item = getattr(run, "invited", None) or {}
            store_key = str(item.get("store_key") or "") if isinstance(item, dict) else ""
            if store_key.startswith("curiosity.") and \
                    subject.turn_on(run.text, str(item.get("text") or "")):
                keys.append(store_key)
        except Exception:  # noqa: BLE001 - an unread frame is a booking by meaning
            log.debug("engine: the voiced frame was not read", exc_info=True)
            return
        if not keys:
            return
        from mind import voiced

        store, run_id = self.store, run.run_id

        async def _run() -> None:
            await asyncio.to_thread(voiced.note_frame, store, run_id, keys,
                                    origin=voiced.ORIGIN_REPLY)

        self._spawn(_run(), f"voiced:{run.run_id}")

    async def _take_ahead(self, run: Run) -> Any:
        """BRIEF 618: the assembler's live-block reads for this run's build,
        awaited on a worker thread (`ContextAssembler.take_ahead`), so the
        synchronous build after it reads none of those rows on the loop. None
        -- an assembler (or double) without it, or reads that raised -- and
        the build reads them itself, as before."""
        take = getattr(self.assembler, "take_ahead", None)
        if take is None:
            return None
        #: BRIEF 715 (c): his words ride along, so a challenge's search of
        #: the log is made here, off the loop (`LiveReads.log_check`).
        words = str(getattr(getattr(run, "turn", None), "text", "") or "")
        #: BRIEF 733 (B): a turn of HIS is handed in as the turn being built,
        #: whose row the speculation's read runs ahead of (`own_line.block`).
        his = getattr(getattr(run, "turn", None), "trigger", None) in speech_onset.VOICE_TRIGGERS

        #: BRIEF 905: the laps inside `ahead_ms`, stamped on the worker on
        #: the stopwatch's own clock (`ahead_laps`); only while it is open.
        watch = getattr(run, "submit_legs", None)
        entered = _enter_leg(run, "ahead_ms")
        laps = (_ahead_laps.Laps(watch.now)
                if entered is not None and watch is not None else None)

        def _take() -> Any:
            with _ahead_laps.recording(laps):
                if laps is not None:
                    laps.lap(_ahead_laps.START)
                try:
                    return _read()
                finally:
                    if laps is not None:
                        laps.lap(_ahead_laps.DONE)

        def _read() -> Any:
            if his and words:
                try:
                    return take(run.session_id, user_text=words, pending=words)
                except TypeError:  # an assembler (or double) before 733
                    pass
            try:
                return take(run.session_id, user_text=words)
            except TypeError:  # an assembler (or double) before 715
                return take(run.session_id)

        reading = asyncio.ensure_future(asyncio.to_thread(_take))
        self._reading_ahead.add(reading)
        reading.add_done_callback(self._reading_ahead.discard)
        try:
            return await reading
        except Exception:  # noqa: BLE001 - a turn is never lost to a read
            log.warning("engine: the live reads could not be taken ahead",
                        exc_info=True)
            return None
        finally:
            resumed = _enter_leg(run, "assemble_ms")
            if laps is not None and resumed is not None:
                with contextlib.suppress(Exception):
                    watch.add_laps(_ahead_laps.split(entered, list(laps.marks), resumed))

    def _messages_for(self, run: Run, ahead: Any = None) -> list[dict[str, Any]]:
        """The turn's messages, the prefix the paced path reuses every burst.

        The tool loop's messages ride on the end, in the order they were made:
        one assistant message per iteration carrying that iteration's text and
        all of its `tool_calls`, then one `tool` message per result. They are
        appended here rather than by the loop so that every shape of request --
        continuous, a burst, the post-tool continuation -- carries the same
        transcript without any of them knowing about tools.
        """
        _enter_leg(run, "assemble_ms")  # BRIEF 896
        user_text, directive = note_in_instruction_position(run.turn)
        directive = self._with_read_only_line(run, directive)
        #: BRIEF 665: THE STEPS OF A RUN APPEND. The tail (`## Now`, the room,
        #: `## Self`, the reads taken ahead) was rendered again for every
        #: request of the run, and it sits AHEAD of the tool messages, so a
        #: clock or a room line that moved re-prefilled every tool result
        #: after it: on `reachy-iv` 1,354 later steps cached exactly what the
        #: run's first step cached (30,400 / 32,000 / 33,600) while the prompt
        #: grew to 64k, and one pass re-prefilled ~15k tokens per step. The
        #: base is now built once per run and reused while what the run itself
        #: says (its words, its directive, its late tail, its invited reads)
        #: is unchanged; a changed one rebuilds, as before.
        key = (user_text, directive, _late_tail_of(self, run),
               id(getattr(run, "invited_mind", None)))
        held = getattr(run, "prompt_base", None)
        if held is not None and held[0] == key:
            return list(held[1]) + [dict(m) for m in run.tool_messages]
        #: BRIEF 672: the speculation's assembled base, when this is his
        #: run's first build and its assembly inputs are the speculation's.
        messages = RunEngine._speculative_base(self, run, user_text, directive)
        if messages is None:
            #: Through the class, as `_messages_for` itself is driven on engine
            #: doubles (`tests/rules/test_promise_and_scene_instruments.py`).
            messages = RunEngine._build_base(self, run, user_text, directive, ahead)
        with contextlib.suppress(Exception):
            run.prompt_base = (key, list(messages))
        return messages + [dict(m) for m in run.tool_messages]

    def _build_base(self, run: Run, user_text: str, directive: str,
                    ahead: Any) -> list[dict[str, Any]]:
        """The assembled messages ahead of the tool transcript (`_messages_for`)."""
        if self.assembler is not None:
            #: BRIEF 465 (1): the inner life's pass gets its own tail (no line
            #: for the speaking self, the frame last). Named only when true, so
            #: an assembler double that predates it builds every other turn.
            own_tail = ({"inner_life": True}
                        if run.turn.trigger == INNER_LIFE_TRIGGER else {})
            #: BRIEF 618: the reads taken ahead, named only when there are
            #: some, so an assembler double that predates them builds.
            if ahead is not None:
                own_tail["ahead"] = ahead
            #: BRIEF 641: the invited reads, named only when there are some.
            if run.invited_mind is not None:
                own_tail["invited"] = run.invited_mind
            #: BRIEF 645: what was looked up early, named only when there is
            #: some, so an assembler double that predates it builds.
            late = _late_tail_of(self, run)
            if late:
                own_tail["late"] = late
            #: BRIEF 779: the other listen's reading, named only when there
            #: is one, so an assembler double that predates it builds.
            other = _other_reading_of(run)
            if other:
                own_tail["other_reading"] = other
            #: BRIEF 959 (a): his TYPED turn's last line says so, named only
            #: when true, so an assembler double that predates it builds.
            if _turn_source(run.turn) == "web":
                own_tail["typed"] = True
            #: BRIEF 963: a turn that answers nobody (a remark, its retry, an
            #: afterthought) has its own tail budget; named only when true.
            if run.turn.trigger == SOCIAL_TRIGGER:
                own_tail["remark"] = True
            build_t0 = time.perf_counter()
            built = self.assembler.build(
                user_text,
                recall=run.recall_block,
                # Task 40 gx10-1 Part B: the BOUND NAME, not the diarizer's
                # tag. `assembly.py` renders `f"{speaker}: {text}"` and that
                # render is right; what it was handed was wrong -- the raw
                # `run.turn.speaker`, so a turn the brain had already resolved
                # to Ryan by face reached the model as `speaker_1:` and the
                # model reasoned about a voice id instead of a person. Unbound
                # is unchanged and correct: an unattributable voice is still
                # `speaker_2:`, because that is the true thing to say about it.
                speaker=self._speaker_label(run),
                session_id=run.session_id,
                system_context=directive,
                **own_tail,
            )
            if run.build_ms is None:
                #: BRIEF 667: the first request's build, marked, not bounded.
                run.build_ms = int((time.perf_counter() - build_t0) * 1000)
            messages = list(built.messages)
            #: BRIEF 683: the build as named blocks, so an abort for a
            #: different prompt can name the first block that differed.
            with contextlib.suppress(Exception):
                run.prompt_blocks = _spec.blocks_of(messages, getattr(built, "slots", ()))
            self._note_room_block(run, built)
            #: BRIEF 463 (5): the line this prompt carried. Every build of the
            #: run sets it, so a later request records what IT carried.
            noticed = getattr(built, "noticed", None)
            run.noticed = dict(noticed) if isinstance(noticed, Mapping) else None
            #: BRIEF 556: and the bid's cause line, the same way.
            why = getattr(built, "bid_cause", None)
            run.bid_cause = dict(why) if isinstance(why, Mapping) else None
            #: BRIEF 720 (3): and the camera lines it carried.
            seen = getattr(built, "sightings", None)
            run.sightings = dict(seen) if isinstance(seen, Mapping) else None
            #: BRIEF 962 (b): whether the directive's choice rode, every build's.
            run.choice_present = getattr(built, "choice_present", None)
            #: BRIEF 962b: and its point, and what of the frame was cut.
            run.item_present = getattr(built, "item_present", None)
            run.frame_dropped = list(getattr(built, "frame_dropped", ()) or ())
            #: BRIEF O2 (rider): and the views that rode, every build's.
            for pid in getattr(built, "views_rode", ()) or ():
                if str(pid) not in run.views_rode:
                    run.views_rode.append(str(pid))
            #: BRIEF 867: and the pages whose card rode.
            for pid in getattr(built, "pages_rode", ()) or ():
                if str(pid) not in run.pages_rode:
                    run.pages_rode.append(str(pid))
            #: BRIEF 923 (c): and every page his turn matched, with its reason.
            matched = getattr(built, "pages_matched", ()) or ()
            if matched or not run.pages_matched:
                run.pages_matched = [dict(m) for m in matched]
            #: BRIEF 641: what the invited section carried, for the raise.
            asked = getattr(built, "invited", None)
            run.invited = dict(asked) if isinstance(asked, Mapping) else None
            #: BRIEF 633 (1): what a lively reply was offered, for the raise.
            run.offered = tuple(getattr(built, "offered", ()) or ())
        else:
            late = _late_tail_of(self, run)
            if late:
                user_text = f"{late}\n\n{user_text}"
            messages = list(
                apply_system_context([{"role": "user", "content": user_text}], directive)
            )
            with contextlib.suppress(Exception):
                run.prompt_blocks = _spec.blocks_of(messages)
        return messages

    def _note_room_block(self, run: Run, built: Any) -> None:
        """TASK 104 ITEM 4: what the room-and-scene block WAS, never what it said.

        THE FITTED SLOT, NOT THE RENDERER'S OUTPUT. `AssembledContext.slots`
        is `fit_tail`'s return, so this is the text `render_tail` joined into
        the user message -- the bytes the model got. The unfitted `room` string
        would say "present" on a turn whose tail budget trimmed the block away,
        and `room` is unprotected and trimmed FIRST (`blocks.fit_tail`), so
        that is a state and not a hypothetical. A trim also rejoins the block
        with spaces, which is why a trimmed Scene line reads absent: it is not
        a line any more, and it was not one to the model either.

        LENGTH AND HASH ONLY. The block is the roster of who was in Ryan's
        room and one clamped sentence of what the camera saw of it; both are
        his by the privacy rule's tie-break and neither leaves the store's own
        tables. `None` for a block that was never rendered, which
        `turn_rows.digest` keeps distinct from the hash of `""`.

        Called once per `_messages_for`, so it is set before the `TurnRequest`
        it describes is built and therefore before `_record_request` reads it,
        on both builders (`_request_for` renders per request; `_stream_paced`
        and `_stream_first_clause_hold` render once and every burst of that
        reply carries the same base). It cannot raise into the turn: an
        assembler double with no `slots` costs the row a zero.
        """
        try:
            slots = getattr(built, "slots", ()) or ()
            room = next((block.text for block in slots
                         if getattr(block, "name", None) == ROOM_SLOT), "")
            scene = scene_line(room)
            # THE HASH IS INSIDE THE GUARD TOO, not only the lookup: `digest`
            # ends in `text.encode("utf-8")`, which raises on a lone surrogate,
            # and this string comes out of the store. An instrument on the turn
            # path must not be able to cost the turn its reply -- and the four
            # values are computed before ANY of them is assigned, so a raise
            # leaves the run's four fields as they were rather than half
            # written, which would be a row nobody could read.
            measured = (len(room), turn_rows.digest(room) if room else None,
                        len(scene), turn_rows.digest(scene) if scene else None)
        except Exception:  # noqa: BLE001 - an instrument is not a turn
            log.debug("the room block could not be measured for %s", run.run_id,
                      exc_info=True)
            return
        (run.room_chars, run.room_sha,
         run.scene_chars, run.scene_sha) = measured

    # ----------------------------------------------------------------- tools

    def _tool_specs(self, run: Run | None = None) -> list[dict[str, Any]] | None:
        """The turn's OpenAI function definitions, or `None` for no tools.

        `None` is the whole of "this request carries no `tools` field":
        `ToolRegistry.specs` renders `None` rather than `[]` for an empty
        registry (`registry.py:51-52`) and `gateway._body` omits a falsy
        `tools`. A registry that raises here costs the turn its tools and
        nothing else -- a broken integration must not be able to stop a reply.

        Task 14 Part C, and the only engine change that part needed: a turn
        that sets `Turn.read_only` is rendered the registry's read-only subset
        instead of all of it (`REWRITE-PLAN.md` 6.4: "The read-only tool
        family is a flag on the registry, not a separate registry"). `run`
        defaults to None so the prefix warm and `tests/test_prefix_warm.py` --
        which compare this renderer against `Brain.warm_tool_specs` -- keep
        calling it with no argument and keep getting the full list.

        **"THE INNER-VOICE PROPOSER, AND NOTHING ELSE" WAS TRUE WHEN IT WAS
        WRITTEN AND HAS BEEN FALSE SINCE TASK 138**: `social/submit.py:216`'s
        `remark_turn` sets it too, so the SOCIAL BID takes this branch on every
        bid (gx10-1 read it at source, 2026-10-14). That matters beyond the
        comment, which is why task 172 exists: the two lists are what the chat
        template puts at the HEAD of the prompt, so a read-only turn is a
        separate prefix family from his -- 1,324 tokens shorter here, every
        offset below it shifted, and prefix caching is positional. Measured
        live, `tools_offered` is 3 on all 94 `proactive` runs against 9 on all
        670 voice turns, with 94 distinct `system_sha` values for 94 bids
        (results 172).

        **TASK 177 ENDED THE SUBSET HERE, BY RYAN'S DECISION 70: "Show the
        full list."** Every turn is now rendered `self.tools.specs()`, so a
        bid's prompt head is byte-identical to his and the two are one prefix
        family again. The read-only GUARANTEE did not move with it: it lives
        at `ToolRegistry.execute`, which refuses any tool whose own
        `read_only` is false when the context says the turn is read-only
        (`registry.NOT_ON_OWN_TURN`). That is where it always had to be --
        `_not_offered` below records the night a filtered OFFER let
        `enrol_face` run twice on a turn that was never shown it -- and the
        two halves landed in ONE commit, because widening the offer without
        the execution wall is the dangerous intermediate, not a step.

        The paragraphs below are the history of the subset this line used to
        render. They are kept because the measurement in them is why the
        subset went, not because the branch is still here.

        **`getattr(..., "read_only", False)` CANNOT REPORT ABSENT**, which is
        171's own defect one module over: a `run.turn` that is not a `Turn`
        and carries no such attribute reads exactly like a turn declaring
        False, and the reading that means "mis-wired" is spelled the same as
        the reading that means "an ordinary turn". It is benign today --
        `Turn` is a dataclass with the field and the fail-open answer is the
        full list, which is the SAFE direction for the cache and the LOOSE one
        for the offer -- and it is a named follow-up rather than a one-line
        change here, because the honest repair needs a counter a census can
        read (CLAUDE.md's fail-open rule) and that means a declared row key in
        both `row_keys` modules, or an attribute check where the engine takes
        the turn, which would refuse every double in the suite that is not a
        real `Turn`. Recorded in results 172 section 8 with both candidates.
        """
        if self.tools is None:
            return None
        try:
            return self.tools.specs()
        except Exception:  # noqa: BLE001 - a broken registry is not a lost turn
            log.exception("the tool registry could not render its specs; this turn has no tools")
            return None

    def _assistant_tool_message(
        self, run: Run, calls: list[Any], text: str
    ) -> dict[str, Any]:
        """One assistant message per iteration: its text AND all of its calls.

        `cortex_resident.py:168-172`, carried: "ONE assistant message carrying
        the pre-tool text (preserved, or the model re-says it and the user
        hears it twice) + ALL of this iteration's tool_calls with UNIQUE ids
        (empty ids collide)". `text` is what this iteration emitted, which the
        speaker has already said; leaving it out is how the robot says its
        placeholder twice.

        **The arguments are sanitised, and that is task 12 Part E's turn 6.**
        A tool call truncated by a token ceiling carries unterminated JSON, and
        putting it back on the wire is an HTTP 400 from Tier A that kills the
        run (`Unterminated string starting at: line 1 column 14`, run
        `r47c30d30532b`). `_safe_arguments` replaces anything that is not a
        JSON object with `{}` so the assistant message and its `tool` reply
        stay a well-formed pair; what happened is told to the model by the tool
        result, which says the call was cut off and asks for it again.
        """
        return {
            "role": "assistant",
            "content": text,
            "tool_calls": [
                {
                    "id": _tool_call_id(call, run.tool_iterations, index),
                    "type": "function",
                    "function": {
                        "name": call.name,
                        "arguments": _safe_arguments(call.arguments_json),
                    },
                }
                for index, call in enumerate(calls)
            ],
        }

    def _tell_it_was_said(self, run: Run, assistant: dict[str, Any], *,
                          fold: bool = False) -> None:
        """TASK 360 item 3: the model is TOLD the pre-tool answer was spoken.

        The assistant message already SHOWS it (above), and on turn 13306 the
        model re-said the answer anyway. So the last `tool` message of the
        iteration gains one trailing line in the brain's voice,
        `TOOL_RESULT_ALREADY_SAID` -- once per iteration, on the request that
        follows the tool (request 3 of a hold-path turn), never on the requests
        before it, which carry no tool message at all.

        Not added when the line would be false or idle: the pass said nothing;
        what it said is a promise placeholder ("Let me look."), which is not
        an answer the model could repeat and is exactly what it should go on
        from; or the run holds its speech until the terminal (a remark), so
        nothing of it has been said aloud yet.

        TASK 366: THE LINE ONCE. The tool messages accumulate across
        iterations and every request carries all of them, so a turn with a
        second tool call carried the line twice on its next request. It now
        rides on the LATEST tool result only: an earlier iteration's line is
        stripped here, before the next request is built, and it MOVES to the
        latest result when this iteration's own text would not earn it (a
        promise, or nothing) -- the earlier answer was still said aloud. The
        strip changes the request's bytes inside the tool tail, past the
        sealed prefix; Tier A caches whole 1,600-token blocks
        (`docs/rules/turn-latency-invariants.md`, invariant 1), so at most one
        block of the tail is prefilled again, and only when a block boundary
        falls between the stripped line and the end of the previous request.

        BRIEF 909: ON A FOLD LAP (`fold`) the line QUOTES the words this lap
        said aloud (`FOLD_ALREADY_SAID`): after the results, "the above" read
        as the results. A tool lap's line is unchanged; either kind is
        stripped from an earlier result the same way.
        """
        line = TOOL_RESULT_ALREADY_SAID
        carried = False
        for message in run.tool_messages:
            if message is assistant:
                break
            content = message.get("content")
            if message.get("role") == "tool" and isinstance(content, str):
                bare = strip_already_said(content)
                if bare != content:
                    message["content"] = bare
                    carried = True
        said = str(assistant.get("content") or "")
        earned = bool(said.strip()) and not opens_with_promise(said)
        if not (earned or carried) or self._holds_to_terminal(run):
            return
        if fold and earned:
            #: The words heard: tags and a wake turn's `SAY:` (at the run's
            #: head only) out, as the speaker had them.
            head = self._written(run).startswith(said)
            line = fold_already_said(parse_reply(said, head=head)[0])
        suffix = f"\n{line}"
        for message in reversed(run.tool_messages):
            if message.get("role") == "tool":
                message["content"] = f"{message['content']}{suffix}"
                return
            if message is assistant:
                return

    def _offered_names(self, run: Run) -> frozenset[str] | None:
        """The names this turn's request actually carried, or None for no list.

        `None` means "there was no `tools` field" (`_tool_specs` renders `None`
        and the gateway omits the key), and a model that calls a tool on a
        request with no tools has invented the whole thing -- that is the
        registry's existing "not here" error and not this gate's business.
        """
        specs = run.tool_specs
        if not specs:
            return None
        names = set()
        for spec in specs:
            function = spec.get("function") if isinstance(spec, Mapping) else None
            name = (function or {}).get("name") if isinstance(function, Mapping) else None
            if isinstance(name, str) and name:
                names.add(name)
        return frozenset(names)

    @staticmethod
    def _read_only(run: Run) -> bool:
        """Is this a turn the robot started itself?

        One reader, so the engine cannot disagree with itself about a
        question the registry now refuses calls on. It is still a `getattr`
        and that is still the shape CLAUDE.md warns about -- a `run.turn`
        that is not a `Turn` reads exactly like a turn declaring False -- but
        the fail-open direction here is the PERMISSIVE one (the call runs, as
        it did before 177), never a silent refusal of a tool his own turn
        asked for. The strict reading is `Turn`'s field, and results 172
        section 8 carries the two candidates for making absence legible.
        """
        return bool(getattr(getattr(run, "turn", None), "read_only", False))

    def _with_read_only_line(self, run: Run, directive: str) -> str:
        """BRIEF 512: a read-only turn's directive opens on what is refused.

        The offer is the full list (decision 70), so the model is shown the
        writing tools; this tells it, in the TAIL, which of them the registry
        will refuse, so it does not spend a call learning it. The head -- the
        tool list and the sealed prefix -- is untouched, which is the whole
        reason it is said here and not by filtering the offer. PREPENDED, so
        an inner-life frame still ends on its closing sentence (brief 465).
        An ordinary turn, a registry with no writing tools, or one that cannot
        say gets the directive unchanged.
        """
        if not self._read_only(run) or self.tools is None:
            return directive
        try:
            #: BRIEF 597: for this turn's source, so an inner-life pass is
            #: not told its two allowed writers are refused.
            names = list(self.tools.refused_on_read_only(
                turn_source=_turn_source(getattr(run, "turn", None))))
        except Exception:  # noqa: BLE001 - a line is never a lost turn
            log.debug("read-only line: the registry could not name its writers",
                      exc_info=True)
            return directive
        if not names:
            return directive
        line = READ_ONLY_TURN_LINE.format(names=", ".join(names))
        return f"{line}\n\n{directive}" if (directive or "").strip() else line

    def _not_offered(self, run: Run, name: str) -> Any:
        """A result refusing a tool this turn was never offered, or None.

        **THE PROPERTY, AND THE NIGHT IT WAS MISSING.** 2026-09-12: the inner
        voice's proposer turn on session `reachy-iv` is built with
        `Turn.read_only`, so `_tool_specs` offered it three tools and
        `enrol_face` -- `read_only=False` -- was not one of them. Its
        `tool_loop` row says `tools_offered: 3`. **It called `enrol_face`
        anyway, twice, and the engine ran it**, because offering was filtered
        and execution was not: `ToolRegistry.execute` resolves a name against
        the whole registry. The second call overwrote the provisional name the
        person in the room had just given the conversation.

        A model can name a tool it was not shown -- from its own history, from
        another session's transcript in a grounding block, or from nothing at
        all. So the read-only surface has to be a wall on the execution path
        and not a hint on the request, and this is the wall: **a run may only
        execute what its own request offered.** That makes the inner voice's
        exclusion of `enrol_face` -- and of every other tool that acts on the
        world through a run the person did not start -- a consequence of one
        rule rather than a list somebody has to remember to update.

        It is a refusal and not an exception: a tool call that cannot run is a
        result the model reads and answers, which is plan 432's rule for every
        other way a call can fail.

        **TASK 177 MOVED THE READ-ONLY PROPERTY OUT OF THIS GUARD, AND THIS
        PARAGRAPH IS HERE SO THE DOCSTRING ABOVE DOES NOT GO ON ASSERTING A
        PROPERTY THE LINE NO LONGER IMPLEMENTS** (the comment-that-outlived-
        its-line fault, which this repo files about once a day). Every turn
        is offered the whole registry now, so "a run may only execute what its
        own request offered" no longer EXCLUDES anything on a read-only turn:
        the exclusion is `ToolRegistry.execute`'s, on `ToolContext.read_only`
        against `Tool.read_only`. This guard stays, and is not redundant: it
        is still the wall for a name no request carried (a narrowed family, a
        later surface that offers a subset again) and it is the one that
        writes `tool_not_offered` where a census can find it.
        """
        offered = self._offered_names(run)
        if offered is None or name in offered:
            return None
        log.warning("run %s (session %s) called %s, which this turn was not "
                    "offered (%d tools); refused", run.run_id, run.session_id,
                    name, len(offered))
        try:
            self.store.append(
                "ledger",
                {"source": "gateway",
                 "json": {"event": "tool_not_offered", "run_id": run.run_id,
                          "session_id": run.session_id, "tool": name,
                          "offered": sorted(offered),
                          "read_only": bool(getattr(run.turn, "read_only", False))}},
                writer=self.writer,
            )
        except Exception:  # noqa: BLE001 -- accounting never costs a turn
            log.debug("tool_not_offered: ledger row failed", exc_info=True)
        return error_result(name, NOT_OFFERED.format(name=name))

    async def _execute_tool(self, session: _Session, run: Run, call: Any) -> Any:
        """One call, under its own timeout. Never raises into the emit path.

        `ToolRegistry.execute` already promises this (`registry.py:64-67`,
        "Executors NEVER raise into the stream"), and the guard here is for a
        registry that is not that one -- a stub, a later family that overrides
        `execute`. `CancelledError` still passes: an aborted run is not a tool
        result.

        `progress` is the run's own inactivity watchdog, handed to the tool:
        see `_tool_progress`.
        """
        refusal = self._not_offered(run, call.name)
        if refusal is not None:
            return refusal
        answered = await self._answered_early(run, call)
        if answered is not None:
            return answered
        if (call.name in TIER_B_TOOLS
                and getattr(run.turn, "trigger", None) == INNER_LIFE_TRIGGER):
            #: BRIEF 598 (decision 215): the look is deferrable work. Aborted
            #: by a reply coming, it waits out the hold and is asked again.
            while True:
                await self._wait_to_start(session, run)
                with deferrable.deferrable(f"look:{run.run_id}", nested=True) as scope:
                    result = await self._execute_tool_now(session, run, call)
                    lost = list(scope.lost)
                if not lost:
                    return result
                log.info("yield: an inner-life look on %s lost its Tier B call (%s) to a "
                         "reply coming; it is asked again after the reply", run.run_id,
                         ", ".join(lost))
        return await self._execute_tool_now(session, run, call)

    async def _execute_tool_now(self, session: _Session, run: Run, call: Any) -> Any:
        """`_execute_tool`'s body: the context and the registry's call."""
        context = self._tool_context(session, run)
        try:
            return await self.tools.execute(call.name, call.arguments_json, context)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - tool errors are results (plan 432)
            log.exception("tool %s failed outside the registry's own guard", call.name)
            return error_result(call.name, f"{type(exc).__name__}: {exc}")

    def _tool_context(self, session: _Session, run: Run, *, watched: bool = True) -> Any:
        """The `ToolContext` a call of this run is handed. `watched=False` is
        BRIEF 645's early lookup: it runs beside the reply, not inside a lap,
        so it does not re-arm the run's inactivity watchdog."""
        return ToolContext(
            store=self.store,
            gateway=self.gateway,
            session_id=run.session_id,
            run_id=run.run_id,
            progress=(lambda: self._tool_progress(session, run)) if watched else None,
            #: TASK 177: the wall. From this task the OFFER is the full list
            #: on every turn, so this flag is the only thing standing between
            #: a turn the robot started itself and a tool that changes the
            #: world. `_read_only(run)` is the one reader; the registry
            #: refuses and the loop carries on with the refusal as a result.
            read_only=self._read_only(run),
            #: BRIEF 406: whose turn asked, by the same column every rule
            #: counts his turns by. `recall_memory` reads it for its budget.
            turn_source=_turn_source(getattr(run, "turn", None)),
            #: BRIEF 738 (1): which inner-life pass asked, for its rows.
            pass_kind=getattr(getattr(run, "turn", None), "pass_kind", None),
            #: BRIEF 741b (2): the row the camera armed the pass on.
            pass_seen=getattr(getattr(run, "turn", None), "pass_seen", None),
            #: BRIEF 621: its goal's empty or lost searches, not made again.
            searched_empty=tuple(getattr(run.turn, "searched_empty", ()) or ()),
            #: BRIEF 882: his words, only on a reply to his voice or web turn.
            his_text=self._his_text(run),
            speaker=getattr(getattr(run, "turn", None), "speaker", None),
            #: BRIEF 886: `go_quiet` rules his turn's silence as the phrase does.
            rule_silence=self._rule_silence(run),
        )

    def _rule_silence(self, run: Run) -> Callable[[str], None] | None:
        """BRIEF 886: set `Turn.silence_ruled` on this run's turn; None where
        `_his_text` is empty (no turn of his to rule)."""
        turn = getattr(run, "turn", None)
        if turn is None or not self._his_text(run):
            return None

        def rule(word: str) -> None:
            turn.silence_ruled = str(word)

        return rule

    def _his_text(self, run: Run) -> tuple[str, ...]:
        """BRIEF 882: his turn's words as transcribed, or () when this run is
        not a reply to a voice or web turn of his (a robot-started run, an
        inner-life pass, any read-only turn)."""
        turn = getattr(run, "turn", None)
        if _turn_source(turn) not in ("voice", "web") or self._read_only(run):
            return ()
        if getattr(turn, "pass_kind", None):
            return ()
        return tuple(t for t in (getattr(turn, "text", None), getattr(turn, "text_raw", None))
                     if isinstance(t, str) and t.strip())

    async def _wait_to_start(self, session: _Session, run: Run) -> None:
        """BRIEF 596: an inner-life pass's Tier B look waits out the hold.

        The pass is private (`reachy-iv`) and its camera runs at priority 0,
        which the gateway's hold never covered: 10 of the 21 replies whose TTS
        first byte passed 1.5 s since 11-17 had such a look on Tier B beside
        them. So the call waits on the one hold (`SpeechHold`, by
        `until_released`) before it starts, with no bound of its own. The
        run's 120 s inactivity watchdog does not run across the wait (a hold
        is not the pass going quiet, and a pass killed by it would lose the
        work already paid for); it is armed again the moment the wait ends.
        Never raises but for the run's own cancel."""
        from ..scheduler.hold import wait_to_start

        hold = getattr(self.gateway, "ambient_hold", None)
        try:
            #: BRIEF 598: the reply hold too, where the valve has one.
            ask = getattr(hold, "deferring", None) or getattr(hold, "held", None)
            shut = bool(ask is not None and ask())
        except Exception:  # noqa: BLE001 - an unreadable valve holds nothing
            shut = False
        if not shut:
            return
        self._disarm_watchdog(run)
        try:
            await wait_to_start(hold)
        finally:
            if not run.finalized and not self._closed:
                self._arm_watchdog(session, run)

    def _tool_progress(self, session: _Session, run: Run) -> None:
        """`ToolContext.progress`: a running tool saying "still working".

        It re-arms the run's 120 s inactivity watchdog and does nothing else.
        In particular it emits NOTHING: a tool's own model call streams
        reasoning, and "reasoning never reaches the robot socket or TTS"
        (`docs/rules/brain-core.md`, "Web-only frames") is not weakened by that
        being what keeps the run alive.

        `REWRITE-PLAN.md` 6.1 as corrected reads "120 s since the last provider
        event", and a token the brain asked for on this run's behalf is a
        provider event whichever request it arrived on.
        """
        if run.finalized or self._closed:
            return
        self._arm_watchdog(session, run)

    def _speak_placeholder(self, session: _Session, run: Run, calls: list[Any]) -> None:
        """The dead-air backstop in front of a slow tool. Usually a no-op.

        `prompts/TOOLS.md` ("Voice placeholders before tool calls") makes the
        placeholder the MODEL's line -- "one short line of visible text",
        varied, "only before the FIRST tool call of a turn" -- and the engine
        already honours it: `_consume` flushes the held head as speech the
        moment a `tool_call` delta arrives. So the rule is not a fixed phrase,
        and this method does not make it one: a run that has emitted any delta
        at all is left alone.

        What it covers is the turn that opens straight into a slow tool having
        said nothing, which is task 12 Part E's turn 6 -- `deep_think` called
        with no lead, then up to three minutes of silence.

        **Which tools get one is the registry's answer, not this method's**
        (task 12, closing addition 3): `Tool.announced` is
        `expected_s > SLOW_TOOL_S` -- one second, the number
        `docs/rules/archive/tools-rrrobot-2026-09-06.md` line 85 and `prompts/TOOLS.md` both carry
        -- and `Tool.spoken_placeholder` is the tool's own line or the neutral
        backstop. Today that is `camera`, `deep_think`, `web_fetch` and
        `web_search`, and not the three memory writes, which is the rules'
        own list on both sides. An integration family that declares itself
        slow is announced by the same rule with no change here.

        The line is appended to `run.text` before the assistant message is
        built, so the model is shown the words the robot said and does not say
        them again -- and it goes out through `_emit_delta`, the path every
        other reply delta takes, so the voice session speaks it, marks
        `first_audio` on it, and `first_clause_hold`'s wait on
        `note_first_audio_sent` is released by it exactly as it would be by
        the model's own opening clause.

        Only the first declaring tool of the iteration speaks: "one line covers
        the whole turn" is the rule's own wording.
        """
        if run.seq or run.finalized or self.tools is None:
            return
        if self._holds_to_terminal(run):
            # TASK 219 STEP 2. The placeholder goes out through `_emit_delta`,
            # which is the speaker, and `run.seq` -- the guard above -- is 0 for
            # a remark precisely BECAUSE its hold has released nothing, so that
            # guard reads "this turn has said nothing yet" and lets the line
            # through. For a remark the honest reading of a zero seq is "and it
            # may never say anything": the reply is still unclassified and may
            # be `overlong` or `STAY_SILENT`, and a backstop line spoken in
            # front of a refusal is the robot announcing a remark it then does
            # not make. The dead air it exists to prevent is dead air a LISTENER
            # is waiting through; nobody is waiting on an unprompted remark.
            return
        get = getattr(self.tools, "get", None)
        if get is None:
            return
        for call in calls:
            try:
                tool = get(call.name)
            except Exception:  # noqa: BLE001 - a broken registry is not a lost turn
                log.exception("the registry could not resolve %s for its placeholder", call.name)
                return
            line = _placeholder_for(tool)
            if line:
                if run.ttft_ms is None:
                    # It is the turn's first audible text, so it is the turn's
                    # time to first token -- the same bookkeeping `_consume`
                    # does, for the same reason.
                    run.ttft_ms = int((self.clock.now() - run.started_at) * 1000)
                    run.state = RunState.STREAMING
                    self._append_run_row(run, RunState.STREAMING)
                run.text += line
                self._emit_delta(session, run, line)
                return

    def _record_tool_call(self, run: Run, call: Any, result: Any) -> None:
        """One `tool_calls` row per call: arguments, result, ms, error.

        `docs/contracts/store.md`'s columns exactly, and three of them are new
        against RRRobot, which stored `run_id, session_id, name, args,
        created_at` with `args` the 80-character console preview and no result,
        duration or error at all (`docs/rules/archive/tools-rrrobot-2026-09-06.md` T4). The row is
        written AFTER the call, because the result and the milliseconds are two of the
        six columns; what RRRobot got from writing it first -- the audit trail
        that says the robot really did act -- is the `tool_call` frame, which
        still goes to the body before execution.

        Best-effort: a store that refuses the row must not cost the turn its
        tool result, which the model is already holding.
        """
        try:
            self.store.append(
                "tool_calls",
                {
                    "run_id": run.run_id,
                    "name": result.name,
                    "arguments": result.arguments,
                    "result": result.result,
                    "ms": result.ms,
                    "error": result.error,
                },
                writer=self.writer,
            )
        except Exception:
            log.exception("the tool_calls row for %s was not stored", call.name)
        if result.error and not getattr(result, "refused_read_only", False):
            #: BRIEF 848 (3): a tool call that failed is felt, as the mirror
            #: of a resolved curiosity's emote, under its own cause.
            try:
                from mind import mood as _mood

                _mood.felt_row(self.store, time.time(), *_mood.TOOL_FAILED, source="tool_calls",
                               cause=f"self:{result.name} failed")
            except Exception:
                log.debug("the failed tool call was not felt", exc_info=True)

    def _record_echo_guard(self, run: Run) -> None:
        """TASK 360 item 4: the post-tool re-say guard's verdict, once per turn.

        One `ledger` row, `source='gateway'`, `event='echo_guard'`, for every
        turn that issued a guarded post-tool request -- `none` included, so the
        evening read can count the turns it judged and not only the ones it
        caught. A SEPARATE event rather than three keys on the `tool_loop` row,
        whose shape is asserted exactly; `echo_suppressed` is unchanged. The
        same three numbers go to `/health.turn.echo_guard` as `last`, beside
        per-verdict counts since the process started.
        """
        if run.echo_judged_by is None:
            return
        verdict = {
            "judged_by": run.echo_judged_by,
            "suppressed_chars": run.echo_post_tool_chars,
            "suppressed_clauses": run.echo_suppressed_clauses,
        }
        self._echo_judged[run.echo_judged_by] = self._echo_judged.get(run.echo_judged_by, 0) + 1
        self._echo_totals["suppressed_chars"] += run.echo_post_tool_chars
        self._echo_totals["suppressed_clauses"] += run.echo_suppressed_clauses
        self._echo_last = {"run_id": run.run_id, **verdict}
        try:
            self.store.append(
                "ledger",
                {
                    "source": "gateway",
                    "json": {
                        "event": "echo_guard",
                        "run_id": run.run_id,
                        "session_id": run.session_id,
                        **verdict,
                        "tool_iterations": run.tool_iterations,
                    },
                },
                writer=self.writer,
            )
        except Exception:  # noqa: BLE001 - a record is never worth the turn
            log.debug("the echo_guard ledger row could not be written", exc_info=True)

    def echo_guard_health(self) -> dict[str, Any]:
        """`/health.turn.echo_guard` (task 360): the knobs, counts, last verdict."""
        return {
            "similarity": self.echo_similarity,
            "hold_ms": self.echo_hold_ms,
            "judged": dict(self._echo_judged),
            **self._echo_totals,
            "last": dict(self._echo_last) if self._echo_last else None,
        }

    def _record_tool_loop(self, run: Run) -> None:
        """What the tool loop did this turn: one `ledger` row, `source='gateway'`.

        WHERE THIS GOES, and why not on the `runs` row -- the same reasoning as
        `_record_pacing` and `_record_recall`: `docs/contracts/store.md` gives
        `runs` a fixed column list and no `json` column, and the per-call
        detail is already its own table. One row per turn that was OFFERED
        tools, so "the registry was live and the model used nothing" is as
        queryable as "it used four":

            {"event": "tool_loop", "run_id": ..., "session_id": ...,
             "tools_offered": 6, "iterations": 2, "calls": 3, "ms": 812,
             "cap_hit": false, "final_no_tools": false, "truncated": 0,
             "max_iterations": 8}

        TASK 73 PART A.1 ADDS THE THREE FIELDS THE REFUTATION NAMED, because
        the row above cannot tell two opposite turns apart. On 2026-09-23
        five of Ryan's lookup questions were answered with a promise and no
        call, and every one of them reads `tools_offered 9, iterations 0,
        calls 0, ms 0` -- the same row a turn would write if the model HAD
        asked and this engine had dropped the ask, and the same row whether
        request 1 ended in `stop`, in `length`, or under the hold path's
        abort. The three keys are `rows.TOOL_DELTAS_SEEN`,
        `rows.TOOL_DELTAS_DROPPED` and `rows.REQUEST1_FINISH_REASON`, spelled
        once each in `turn/rows.py` so a reader cannot name a key this writer
        does not write.
        """
        try:
            self.store.append(
                "ledger",
                {
                    # TASK 73 D.1 GAVE THIS ROW A READER INSIDE THE BRAIN.
                    # `context/history.py:HistorySource._tool_loop_row` asks
                    # it one question -- did this run call a tool -- to decide
                    # whether a promise turn is carried into the fold. The
                    # four names that reader selects on are spelled here from
                    # `row_keys` and nowhere else, because a reader and a
                    # writer share the key as one constant, never as two
                    # strings (`pcm_sec`/`pcm_seconds`,
                    # `present_duration_s`/`present_s`). The rest of the row
                    # has no reader outside a query and keeps its literals.
                    "source": TOOL_LOOP_SOURCE,
                    "json": {
                        TOOL_LOOP_EVENT_KEY: TOOL_LOOP_EVENT,
                        TOOL_LOOP_RUN_ID: run.run_id,
                        "session_id": run.session_id,
                        "tools_offered": run.tools_offered,
                        "iterations": run.tool_iterations,
                        TOOL_LOOP_CALLS: run.tool_calls_made,
                        "ms": run.tool_ms,
                        "cap_hit": bool(run.tool_cap_hit),
                        "final_no_tools": bool(run.tool_final_no_tools),
                        "truncated": run.tool_truncated,
                        #: TASK 177. How many calls this turn asked for and
                        #: did not get because the turn was one the robot
                        #: started itself. ARRIVING, not moved: every row
                        #: from the landing restart carries it and no row
                        #: before it does, so a window spanning the restart
                        #: branches on KEY PRESENCE and never on 0.
                        TOOL_LOOP_REFUSED_READ_ONLY: run.tool_refused_read_only,
                        #: BRIEF 621: the bound THIS run kept (a pass's 16).
                        "max_iterations": self.iteration_bound(run),
                        turn_rows.TOOL_DELTAS_SEEN: run.tool_deltas_seen,
                        turn_rows.TOOL_DELTAS_DROPPED: run.tool_deltas_dropped,
                        turn_rows.REQUEST1_FINISH_REASON: run.request1_finish_reason,
                        # TASK 104 ITEM 4. The LIVE production predicate's
                        # verdict on this reply's opening clause, beside the
                        # `calls` it is read against. A boolean, never the
                        # text; see `row_keys.TOOL_LOOP_OPENS_WITH_PROMISE`
                        # for what it can and cannot reveal.
                        TOOL_LOOP_OPENS_WITH_PROMISE: opens_with_promise(run.text),
                    },
                },
                writer=self.writer,
            )
        except Exception:
            log.exception("the tool_loop ledger row was not stored")

    # ---------------------------------------------------------------- recall

    # ------------------------------------------ BRIEF 645: late context

    # ------------------------------------------ BRIEF 670: it does what it says

    def _promise_owed(self, run: Run, state: RunState, reason: str) -> bool:
        """Does this pass end on a promise with nothing behind it? His voice or
        web turn, not yet continued, no call made and none in flight (a lookup
        that is out is 645's: `_late_answer`), no onset of his since, and the
        run's text flagged by the one promise detector (`opens_with_promise`,
        on the whole text or its last paragraph)."""
        if (state in (RunState.ERROR, RunState.ABORTED) or run.finalized or self._closed
                or reason == "structural-silence" or run.promise_continued
                or run.tool_calls_made or run.late_folds or run.heard_onset
                or self._holds_to_terminal(run)):
            return False
        turn = run.turn
        if (_turn_source(turn) not in ("voice", "web") or getattr(turn, "pass_kind", None)
                or self._read_only(run)):
            return False
        late = self.late_context
        if late is not None and (late.wanted(run) or late.active(run)):
            return False
        text = self._written(run)
        paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
        #: BRIEF 678 (4): or ends on one ("Fair enough. Let me look.").
        return bool(opens_with_promise(text)
                    or (paragraphs and opens_with_promise(paragraphs[-1]))
                    or ends_on_promise(text))

    def _asks_removal(self, run: Run) -> bool:
        """BRIEF 790 (3): his voice or web turn, not a pass, whose words ask
        a removal (`asks_removal`)."""
        turn = run.turn
        return (_turn_source(turn) in ("voice", "web") and not getattr(turn, "pass_kind", None)
                and not self._read_only(run) and asks_removal(getattr(turn, "text", "")))

    def _wrote(self, run: Run) -> bool:
        """Did a write tool (not read-only) run on this run?"""
        tools = self.tools
        for name in run.tool_names:
            got = tools.get(name) if tools is not None else None
            if got is None or not getattr(got, "read_only", False):
                return True
        return False

    def _claim_owed(self, run: Run) -> bool:
        """BRIEF 790 (3): does this held pass of his removal ask end saying the
        write is done or under way, with no write tool run? Once per run, and
        never a sentinel decline (that is the hold's own)."""
        hold = self._holds.get(run.run_id)
        if (not isinstance(hold, _ClaimHold) or not hold.classifying
                or run.finalized or self._closed or run.promise_continued
                or run.heard_onset or self._wrote(run)):
            return False
        text = self._written(run)
        return not contains_sentinel(text) and claims_write(text)

    def _continue_claim(self, run: Run, mark: int) -> None:
        """The claim, never spoken: it goes to the model as what it wrote,
        the hold lets go of it, and `CLAIM_DO_IT_NOW` follows, tools offered."""
        said = self._written(run)[mark:]
        if said:
            run.tool_messages.append({"role": "assistant", "content": said})
        run.tool_messages.append({"role": "user", "content": CLAIM_DO_IT_NOW})
        hold = self._holds.get(run.run_id)
        if hold is not None:
            hold.held = ""
        run.claim_owed = False
        run.promise_continued = 1
        run.claim_held = 1
        self._continuing.add(run.run_id)
        self._new_think_pass(run)

    def _continue_promise(self, run: Run, mark: int) -> None:
        """The conversation extended as a tool lap extends it: what this pass
        said as an assistant message, then `PROMISE_DO_IT_NOW`. The request
        shape is the tool loop's own, tools offered; the next pass streams on
        the continuous path with the echo guard over what was said."""
        said = self._written(run)[mark:]
        if said:
            run.tool_messages.append({"role": "assistant", "content": said})
        run.tool_messages.append({"role": "user", "content": PROMISE_DO_IT_NOW})
        run.promise_continued = 1
        self._continuing.add(run.run_id)
        self._new_think_pass(run)

    def _new_think_pass(self, run: Run) -> None:
        """BRIEF 670: a pass the engine asked for ITSELF (a promise's
        continuation, the after-calls step) opens its own head, and the
        thinking filter (515) classifies it as it classifies a reply's first:
        the model is asked to act inside a speaking turn, and its planning
        ("He wants it gone. I should call ...") must not reach the voice."""
        think = self._thinks.get(run.run_id)
        if think is not None:
            think.new_pass()

    async def _answer_after_calls(self, session: _Session, run: Run, state: RunState,
                                  reason: str) -> tuple[RunState, str]:
        """BRIEF 670 (ruling a): his run made calls, its terminal pass said
        nothing audible and the run as a whole said nothing but its promise
        (`_said_nothing`) -- ONE tools-free step told to say what was done or
        that it was not. BRIEF 676: his run that made NO call and spoke
        nothing at all gets the same step (`_answer_silent`). Every other run
        is returned as it was."""
        if (state in (RunState.ERROR, RunState.ABORTED)
                or run.finalized or self._closed or reason == "structural-silence"
                or getattr(run.turn, "silence_ruled", None) == SILENCE_NOT_FOR_ME
                or run.heard_onset or run.tools_free_cause == TOOLS_FREE_LAST_STEP
                or self._remark_held(run) or not self._late_serves(run)):
            return state, reason
        if not run.tool_calls_made:
            return await self._answer_silent(session, run, state, reason)
        said = self._written(run)[run.late_pass_mark:]
        if parse_reply(said, head=True)[0].strip() or not self._said_nothing(run):
            #: Something was said after the calls, or the run already spoke
            #: an answer before them (the echo guard's re-said reply, D-E2):
            #: he has heard it. Only a run that said nothing, or only its
            #: promise or placeholder, is owed the step.
            return state, reason
        state, reason, spoke = await self._answer_now(session, run, AFTER_CALLS_ANSWER_NOW)
        self._ledger_step(run, AFTER_CALLS_EVENT, calls=run.tool_calls_made,
                          names=list(run.tool_names), spoke=spoke)
        return state, reason

    async def _answer_silent(self, session: _Session, run: Run, state: RunState,
                             reason: str) -> tuple[RunState, str]:
        """BRIEF 676: his run made no call and nothing of it was speech --
        every pass reasoning (515's filter took it), empty, or tags only --
        and no gate ruled the silence: a dropped turn (`gate_outcome`, the
        overheard), "be quiet" (`Turn.silence_ruled`), the sentinel's
        refusal and a cancelled or spoken-over run are excluded by the
        caller and here. ONE tools-free step under the same filter; a second
        result with no speech ends SILENT, and the row counts it."""
        turn = run.turn
        if (reason or getattr(turn, "silence_ruled", None)
                or getattr(turn, "gate_outcome", None) is not None
                or parse_reply(self._written(run), head=True)[0].strip()):
            return state, reason
        think = self._thinks.get(run.run_id)
        thought = think.pass_thinking if think is not None else ""
        guard = run.read_back
        cause = (SILENT_CAUSE_READ_BACK if guard is not None and guard.read_back
                 else SILENT_CAUSE_REASONING if thought.strip()
                 else SILENT_CAUSE_TAGS if self._written(run).strip() else SILENT_CAUSE_EMPTY)
        state, reason, spoke = await self._answer_now(session, run, SILENT_ANSWER_NOW,
                                                      reasoning=thought)
        self._ledger_step(run, SILENT_ANSWERED_EVENT, cause=cause, spoke=spoke)
        return state, reason

    async def _answer_now(self, session: _Session, run: Run, line: str, *,
                          reasoning: str = "") -> tuple[RunState, str, bool]:
        """The one tools-free step (670's, and 676's): the last pass's words
        as an assistant message -- with its filtered deliberation on the
        `reasoning` field, which Tier A's template renders inside `<think>`
        -- then `line`, on the continuous path with the echo guard. His onset
        cancels it (`_continuing`, `on_onset`). Returns the terminal and
        whether the step spoke."""
        said = self._written(run)[run.late_pass_mark:]
        if said or reasoning.strip():
            message: dict[str, Any] = {"role": "assistant", "content": said}
            if reasoning.strip():
                message["reasoning"] = reasoning.strip()
            run.tool_messages.append(message)
        run.tool_messages.append({"role": "user", "content": line})
        run.tool_specs = None
        run.tools_free_cause = TOOLS_FREE_LAST_STEP
        run.late_pass_mark = len(self._written(run))
        self._continuing.add(run.run_id)
        self._new_think_pass(run)
        state, reason = await self._stream_continuous(session, run)
        run.pending_tool_calls = []
        spoke = bool(parse_reply(self._written(run)[run.late_pass_mark:], head=True)[0].strip())
        return state, reason, spoke

    def _ledger_step(self, run: Run, event: str, **fields: Any) -> None:
        """One row per answer-now step. A record never costs the turn."""
        try:
            self.store.append("ledger", {"source": TOOL_LOOP_SOURCE, "json": {
                "event": event, "run_id": run.run_id, "session_id": run.session_id,
                **fields}}, writer=WRITER)
        except Exception:  # noqa: BLE001 - a record never costs the turn
            log.warning("the %s row was not stored", event, exc_info=True)

    def _record_promise(self, run: Run) -> None:
        """BRIEF 670 (4): one `promise_continued` row per continuation, with
        how it ended: a call made, none, or cancelled by his onset."""
        if not run.promise_continued:
            return
        if run.tool_calls_made:
            outcome = PROMISE_CALLED
        elif run.heard_onset or run.state is RunState.ABORTED:
            outcome = PROMISE_ABORTED
        else:
            outcome = PROMISE_NO_CALL
        try:
            self.store.append("ledger", {"source": TOOL_LOOP_SOURCE, "json": {
                "event": PROMISE_EVENT, "run_id": run.run_id, "session_id": run.session_id,
                #: BRIEF 790 (3): which continuation it was.
                "kind": "claimed_write" if run.claim_held else "promise",
                "outcome": outcome, "calls": run.tool_calls_made,
                "names": list(run.tool_names)}}, writer=WRITER)
        except Exception:  # noqa: BLE001 - a record never costs the turn
            log.warning("the promise_continued row was not stored", exc_info=True)

    def continues_by_onset(self, run: Run) -> bool:
        """Is this run a continuation his onset cancels? A promise's (1), or
        an undone act's follow-up (2, `afterthought.is_undone_follow_up`)."""
        if run.run_id in self._continuing:
            return True
        after = self.afterthought
        check = getattr(after, "is_undone_follow_up", None)
        try:
            return bool(callable(check) and check(run.turn))
        except Exception:  # noqa: BLE001
            return False

    def on_onset(self) -> int:
        """BRIEF 670: HIS SPEECH ONSET (decision 216: his voice cancels what
        delays it). Every active run is marked as having heard it, so no
        promise continuation starts after it, and a continuation under way --
        a promise's, or an undone act's follow-up -- is aborted; what it
        already said stands. Synchronous; returns how many it aborted. Never
        raises."""
        stopped = 0
        try:
            for session in list(self._sessions.values()):
                run = session.active
                if run is None or run.finalized:
                    continue
                run.heard_onset = True
                if self.continues_by_onset(run):
                    stopped += 1
                    self._spawn(self.abort(session.session_id, run.run_id,
                                           reason=ONSET_CANCEL_REASON),
                                f"onset-cancel:{run.run_id}")
        except Exception:  # noqa: BLE001 - an onset never breaks
            log.debug("engine: the onset was not taken", exc_info=True)
        return stopped

    def _late_serves(self, run: Run) -> bool:
        """His voice or web turn, asking and not a pass: the turns 645 serves."""
        turn = run.turn
        return (_turn_source(turn) in ("voice", "web")
                and turn.trigger != INNER_LIFE_TRIGGER
                and not getattr(turn, "pass_kind", None)
                and not self._read_only(run))

    def _start_late(self, session: _Session, run: Run,
                    user_turn_id: int | None) -> asyncio.Task[Any] | None:
        """BRIEF 645 (spec 4.1): the early judgement, started and not awaited.
        Returns the kept-results read (`LateContext.prepare`) to await after
        recall, or None. Never raises."""
        late = self.late_context
        if late is None or self.tools is None or not self._late_serves(run):
            return None
        try:
            #: BRIEF 798 (1): the read itself, taken by the judgement on a
            #: worker thread: this `turns` query held the loop on 269 of his
            #: 911 reply runs in 7 days (794, median 40 ms, worst 262).
            session_id = run.session_id

            def lines() -> list[str]:
                return self._late_lines(session_id, user_turn_id)

            async def execute(name: str, arguments_json: str) -> Any:
                return await self.tools.execute(
                    name, arguments_json, self._tool_context(session, run, watched=False))

            late.start(run, execute=execute, lines=lines)
            return asyncio.ensure_future(late.prepare(run))
        except Exception:  # noqa: BLE001 - a lookup never costs the turn
            log.exception("late context: run %s started no judgement", run.run_id)
            return None

    def partial_heard(self, session_id: str, text: str) -> bool:
        """BRIEF 751: his streaming partial, from the voice socket: 645's
        faculty may name lookups from it while he speaks
        (`LateContext.partial`). The lookups run under a context of no run
        yet, read-only like a lookup; a commit adopts them. Never raises."""
        late = self.late_context
        if late is None or self.tools is None or not callable(getattr(late, "partial", None)):
            return False
        try:
            context = ToolContext(store=self.store, gateway=self.gateway,
                                  session_id=str(session_id), run_id="", progress=None,
                                  read_only=True, turn_source="voice")

            async def execute(name: str, arguments_json: str) -> Any:
                return await self.tools.execute(name, arguments_json, context)

            return bool(late.partial(session_id, text, execute=execute,
                                     lines=lambda: self._late_lines(session_id, None)))
        except Exception:  # noqa: BLE001 - a lookup never costs his turn
            log.exception("late context: the partial was not handed on")
            return False

    def _late_lines(self, session_id: str, user_turn_id: int | None) -> list[str]:
        """The last few lines of this session's conversation before his turn,
        oldest first, as the judgement reads them."""
        try:
            where: dict[str, Any] = {"session_id": session_id}
            if user_turn_id is not None:
                where["id"] = {"<": int(user_turn_id)}
            rows = self.store.query("turns", where=where, order="id desc",
                                    limit=_late.HISTORY_LINES)
        except Exception:  # noqa: BLE001 - no lines is a judgement on his words
            return []
        out = []
        for row in reversed(rows):
            text = str(row.get("text") or "").strip()
            if text:
                who = "the robot" if row.get("role") == "assistant" else "the person"
                out.append(f"{who}: {text}")
        return out

    def _open_stream(self, run: Run, request: TurnRequest) -> Any:
        """The request's stream; while a lookup of this run may still land and
        a lap is left to fold it into, watched for the fold (`_fold_watch`)."""
        adopted = getattr(run, "speculation", None)
        if adopted is not None and adopted.claimed is request:
            #: BRIEF 672: the running request IS this one; read on from the
            #: buffer, then the live stream.
            stream = _spec.Replay(adopted)
        else:
            stream = self.gateway.stream_turn(request)
        late = self.late_context
        if (late is None or not run.tool_specs
                or run.tool_iterations >= self.iteration_bound(run)
                or not late.active(run)):
            return stream
        return self._fold_watch(run, stream)

    async def _fold_watch(self, run: Run, stream: Any) -> Any:
        """BRIEF 645 (spec 5, the boundary): once a result of this run has
        landed, the stream is ended at the NEXT SENTENCE BOUNDARY of what is
        written from then on: the sentence in progress is finished and handed
        to the voice, the text after the boundary is dropped unspoken, and
        `run.late_fold` names the result for `_tool_loop`'s fold lap. Every
        delta before that passes through untouched."""
        late = self.late_context
        armed: Any = None
        acc = ""
        try:
            async for delta in stream:
                if not isinstance(delta, TextDelta):
                    yield delta
                    continue
                if armed is None:
                    armed = late.fold_due(run) if late is not None else None
                if armed is None:
                    yield delta
                    continue
                before = acc
                acc += delta.text
                head, _rest = cut_at_first_sentence(acc)
                if not head:
                    yield delta
                    continue
                run.late_fold = armed
                part = head[len(before):]
                if part:
                    yield TextDelta(text=part)
                return
        finally:
            with contextlib.suppress(Exception):
                await stream.aclose()

    def _fold_lap(self, run: Run, mark: int) -> bool:
        """BRIEF 645 (spec 5, the mechanism): the conversation extended as a
        tool lap extends it -- one assistant message with the text written so
        far and a synthetic `early_lookup` call, one `tool` message with the
        guarded result -- so the next request is the continuous one a tool lap
        uses, the cache covers everything before the new messages, and the
        "already said" line and the echo guard apply unchanged. False when the
        result was used elsewhere in the meantime (it is never used twice)."""
        lookup, run.late_fold = run.late_fold, None
        late = self.late_context
        text = late.fold(run, lookup) if late is not None else None
        if not text:
            return False
        run.tool_iterations += 1
        run.late_folds += 1
        call = ToolCallDelta(
            id=f"early_{lookup.ident}", name=_late.EARLY_LOOKUP,
            arguments_json=json.dumps({"source": lookup.source, "query": lookup.query}))
        assistant = self._assistant_tool_message(run, [call], self._written(run)[mark:])
        run.tool_messages.append(assistant)
        run.tool_messages.append({"role": "tool",
                                  "tool_call_id": _tool_call_id(call, run.tool_iterations, 0),
                                  "content": text})
        self._tell_it_was_said(run, assistant, fold=True)
        return True

    def _said_nothing(self, run: Run) -> bool:
        """Nothing spoken, or only the opening promise ("One moment, checking.")."""
        speech = parse_reply(self._written(run), head=True)[0].strip()
        if not speech:
            return True
        _head, rest = cut_at_first_sentence(speech + " ")
        if rest.strip():
            return False
        #: The tools' own spoken placeholders count ("One moment, checking." is
        #: `web_search`'s, and `opens_with_promise` does not read it as one).
        lines = set()
        for name in (self.tools.names() if self.tools is not None else ()):
            line = _placeholder_for(self.tools.get(name))
            if line:
                lines.add(line.casefold())
        return opens_with_promise(speech) or speech.casefold() in lines

    async def _late_answer(self, session: _Session, run: Run, state: RunState,
                           reason: str) -> tuple[RunState, str]:
        """BRIEF 645, planning's ruling: a turn whose early lookup was in flight
        never ends silent or at its placeholder (bench search 36: a fold, five
        laps, SILENT; search 25: seven requests ending at "One moment,
        checking."). One more tools-free step told to answer now; if it says
        nothing either, `LOOKUP_UNFINISHED_LINE`. Every other turn, and every
        turn that said something, is returned as it was."""
        late = self.late_context
        if (late is None or state in (RunState.ERROR, RunState.ABORTED) or run.finalized
                or self._closed or not self._late_serves(run) or not late.wanted(run)
                or not self._said_nothing(run)):
            return state, reason
        said = self._written(run)[run.late_pass_mark:]
        if said:
            run.tool_messages.append({"role": "assistant", "content": said})
        run.tool_messages.append({"role": "user", "content": LATE_ANSWER_NOW})
        run.tool_specs = None
        run.tools_free_cause = TOOLS_FREE_LAST_STEP
        state, reason = await self._stream_continuous(session, run)
        run.pending_tool_calls = []
        if state is RunState.ERROR or run.finalized or self._closed:
            return state, reason
        if self._said_nothing(run):
            return self._say_lookup_unfinished(session, run)
        return state, reason

    async def _close_pass(self, session: _Session, run: Run, state: RunState,
                          reason: str) -> tuple[RunState, str]:
        """BRIEF 657 (2): a private pass whose last request ended ON its bound
        is given ONE closing step, 645's late-answer shape: what that request
        wrote as its own assistant message, `PASS_CLOSE_NOW`, no tools, and
        `PASS_CLOSING_TOKENS` of room. The order of the pass is unchanged: the
        reasoning it wrote stays first and the kept lines follow it.

        The line the bound ended inside is taken off the run's RECORD before
        the step (the model is still handed it, whole, as its own text), so
        the stored output never carries a half line for the parser to mint;
        the step writes it again if it wants it kept. `bound_reason` says on
        the FINAL row which way the step ended. Every other run, and a pass
        that ended inside its bound, is returned as it was."""
        if (not run.turn.pass_kind or not run.request_at_bound or run.pass_closing
                or state in (RunState.ERROR, RunState.ABORTED) or run.finalized
                or self._closed or reason == "structural-silence"):
            return state, reason
        said = self._written(run)[run.late_pass_mark:]
        if said:
            run.tool_messages.append({"role": "assistant", "content": said})
        run.tool_messages.append({"role": "user", "content": PASS_CLOSE_NOW})
        head, newline, cut = run.text.rpartition("\n")
        run.text = head + newline
        log.info("run %s: a %s pass ended on its %d-token bound inside %r; one "
                 "closing step", run.run_id, run.turn.pass_kind,
                 self.token_bound(run), cut[:80])
        run.tool_specs = None
        run.pass_closing = True
        run.late_pass_mark = len(self._written(run))
        state, reason = await self._stream_continuous(session, run)
        run.pending_tool_calls = []
        if state in (RunState.ERROR, RunState.ABORTED) or run.finalized or self._closed:
            return state, reason
        run.bound_reason = TOKEN_BOUND_CUT if run.request_at_bound else TOKEN_BOUND_CLOSED
        return state, reason

    async def _answered_early(self, run: Run, call: Any) -> Any:
        """BRIEF 645 (spec 4.2): the model's own `web_search` for what an early
        search has in flight or back is handed that search, and no second one
        is made. None otherwise."""
        late = self.late_context
        if late is None or call.name != "web_search":
            return None
        t0 = self.clock.now()
        try:
            body = await late.answer_call(run, call.name, call.arguments_json)
        except Exception:  # noqa: BLE001 - the model's own call then runs
            log.debug("late context: the early search could not answer", exc_info=True)
            return None
        if body is None:
            return None
        return ToolResult(name=call.name, arguments=call.arguments_json, result=body,
                          ms=int((self.clock.now() - t0) * 1000))

    def _record_late(self, run: Run) -> None:
        """BRIEF 645: the reply's last token -- what it did not use is kept
        (646's window) -- and the run's one `late_context` ledger row."""
        late = self.late_context
        if late is None:
            return
        try:
            late.reply_done(run)
            row = late.row(run)
            if row is not None:
                #: BRIEF O2 (rider): the page ids whose view rode, [] for none.
                row["views_rode"] = list(getattr(run, "views_rode", None) or ())
                #: BRIEF 867: the page ids whose card rode, [] for none.
                row["pages_rode"] = list(getattr(run, "pages_rode", None) or ())
                #: BRIEF 923 (c): each page his turn matched, and why it did
                #: not ride (no room, stale list, own line, not his subject).
                row["pages_matched"] = list(getattr(run, "pages_matched", None) or ())
                self.store.append("ledger", {"source": _late.LEDGER_SOURCE, "json": row},
                                  writer=self.writer)
        except Exception:  # noqa: BLE001 - a record never costs the turn
            log.exception("late context: the row of %s was not stored", run.run_id)

    async def _prepare_recall(
        self, run: Run, *, exclude: tuple[tuple[str, int], ...] = ()
    ) -> None:
        """This turn's recall block, once, under the voice deadline.

        `bench/11/partC/ASSEMBLY-NOTE.md`: `result = await recall_for_turn(
        store, user_text, deadline_s=0.4, gateway=gateway)`, then
        `assembler.build(..., recall=result.block)`. The block is a string or
        it is empty -- an empty store, a query under 24 characters, a dead
        embedder, a blown deadline all render `""` and `render_tail` drops the
        slot -- and it never raises, so there is no `try` around the call
        itself. The guard here is for a *hook* that misbehaves, not for
        `recall_for_turn`, which the module promises cannot.

        `exclude` is this turn's own `turns` row, which was written a few lines
        earlier so the ack could carry its `seq`: without it the first thing
        every recall finds is the sentence the speaker has just said, quoted
        back at them inside a block that says it came from memory.

        `session_id` is the run's, always (task 13 E.14, defect D-E4). The
        rule is "Recall scope: this session only" and the module honours it
        when it is told which session it is in; nothing else knows.

        "Recall is garnish" (`docs/rules/brain-core.md` section 11): a turn
        with no recall is a turn, so nothing in this method can stop one.
        """
        #: BRIEF 728 (3): a raise's recall was read with its note by the words
        #: job, for its frame; the run takes that result and reads nothing.
        if getattr(run.turn, "recalled", None) is not None:
            now = self.clock.now()
            run.recall = run.turn.recalled
            run.recall_block = getattr(run.recall, "block", "") or ""
            run.recall_marks = {"start_ms": _ms_from(run.started_at, now),
                                "deadline_ms": None,
                                "return_ms": _ms_from(run.started_at, now),
                                "given": True}
            return
        if self.recall is None or not run.turn.text:
            return
        #: BRIEF 683 (2): recall is read once. The pause read it for these
        #: words on this session, whole, inside its deadline; the commit takes
        #: that result rather than a second read whose jitter (a hit past the
        #: deadline, a row that landed) would make the two prompts differ.
        if self._reuse_pause_recall(run):
            return
        #: BRIEF 667: THE DEADLINE IS THE TURN'S WAIT. Before 667 this line
        #: awaited the hook to its end, and the hook's 0.4 s was a budget its
        #: legs checked BETWEEN reads on a worker thread: one read in flight
        #: (live: `HistorySource.heard_during` under `_hydrate_turns`) held
        #: his request 4.4-19.1 s on twelve turns in fourteen days. The hook
        #: now runs as a task this wait leaves at the deadline; the request
        #: goes with what recall has by then (nothing rendered: the scope is
        #: the rule, and no hit is shown unscoped), and the late result is
        #: held (`_hold_late_recall`).
        started = self.clock.now()
        deadline = self.recall_deadline_s
        run.recall_marks = {
            "start_ms": _ms_from(run.started_at, started),
            "deadline_ms": (None if deadline is None
                            else _ms_from(run.started_at, started + float(deadline))),
            "return_ms": None,
        }
        call: asyncio.Future[Any] | None = None
        try:
            call = asyncio.ensure_future(self.recall(
                self.store,
                #: BRIEF 728 (3): a raise's query is its note when it has one.
                getattr(run.turn, "recall_text", None) or run.turn.text,
                deadline_s=self.recall_deadline_s,
                gateway=self.gateway,
                exclude=exclude,
                # `docs/rules/brain-core.md` section 8, "Recall scope: this
                # session only". Defect D-E4: this argument was never passed,
                # so recall read the whole store and turn 3 of the closing
                # pass was answered with a sentence from task 12's
                # `restart-probe` session, quoted back as if Ryan had said it
                # (results E.13.2 item 2).
                session_id=run.session_id,
            ))
            if deadline is None:
                run.recall = await call
            else:
                run.recall = await asyncio.wait_for(asyncio.shield(call),
                                                    max(0.0, float(deadline)))
            run.recall_block = getattr(run.recall, "block", "") or ""
        except TimeoutError:
            from ..context.recall import RecallResult

            waited_ms = (self.clock.now() - started) * 1e3
            run.recall = RecallResult(truncated=True, reason="deadline",
                                      query_ms=round(waited_ms, 3))
            run.recall_block = ""
            run.recall_late = True
            if call is not None:
                self._hold_late_recall(run, call)
        except asyncio.CancelledError:
            if call is not None:
                call.cancel()
            raise
        except Exception:  # noqa: BLE001 - garnish; a broken hook is not a lost turn
            log.exception("recall failed for run %s; the turn goes out without it", run.run_id)
            run.recall = None
            run.recall_block = ""
        run.recall_marks["return_ms"] = _ms_from(run.started_at, self.clock.now())

    def _hold_late_recall(self, run: Run, call: asyncio.Future[Any]) -> None:
        """BRIEF 667 (2): a recall that missed its deadline, still running.
        His turn: to 645's holding place under its memory rule
        (`LateContext.hold_recall`), where his next onset cancels it. Any
        other turn: it is cancelled now, which stops its thread at the next
        read. Its landing is stamped on the run for the recall row."""

        def landed(task: asyncio.Future[Any]) -> None:
            if task.cancelled():
                return
            run.recall_late_ms = _ms_from(run.started_at, self.clock.now())
            with contextlib.suppress(BaseException):
                task.exception()

        call.add_done_callback(landed)
        late = self.late_context
        if late is not None and self._late_serves(run):
            if late.hold_recall(run, call) is not None:
                return
        call.cancel()

    # ------------------------------------- BRIEF 672: the speculative start

    def speculation_health(self) -> dict[str, Any]:
        """`/health.turn.speculation`: the counters, and what is in flight."""
        out = self.speculation_stats.health()
        out["in_flight"] = sorted(s for s, x in self._speculations.items() if x.live)
        return out

    def speculating(self, session_id: str) -> _spec.Speculation | None:
        spec = self._speculations.get(session_id)
        return spec if spec is not None and spec.live else None

    async def speculate(self, turn: Turn) -> bool:
        """Start (or keep) the speculative first request for `turn`, his words
        at a pause. Returns at once; the request is assembled and sent on a
        task of its own. True when one is running for exactly these words.

        Not started while his session is mid-reply: the turn that commits then
        merges, queues or barges, and none of those is a fresh run's request 1.
        """
        sid = turn.session_id
        text = turn.text or ""
        if self._closed or not text.strip() or turn.trigger not in speech_onset.VOICE_TRIGGERS:
            return False
        held = self._speculations.get(sid)
        if held is not None and held.live:
            if held.text == text:
                return True
            self._end_speculation(held, _spec.CAUSE_SUPERSEDED)
        if self._session_busy(sid):
            return False
        spec = _spec.Speculation(turn, started_at=self.clock.now())
        self._speculations[sid] = spec
        self.speculation_stats.started += 1
        spec.task = self._spawn(self._run_speculation(spec), f"speculate:{sid}")
        with contextlib.suppress(RuntimeError):
            spec.expiry = asyncio.get_running_loop().call_later(
                _spec.TTL_S, self._expire_speculation, spec)
        log.info("speculate: started on %s (%d chars)", sid, len(text))
        return True

    def abandon_speculation(self, session_id: str, cause: str) -> bool:
        """Abort the session's speculation, if one is live. Never waits."""
        spec = self._speculations.get(session_id)
        if spec is None or not spec.live:
            return False
        self._end_speculation(spec, cause)
        return True

    def speculation_final(self, session_id: str, text: str) -> None:
        """The gateway's final for this session, as the Pi will submit it: a
        speculation on other words is aborted now, before the Pi's round trip
        (`changed_final`). The name fix-up is applied exactly as `dispatch`
        applies it, so equal means equal after it."""
        spec = self.speculating(session_id)
        if spec is None:
            return
        from . import fixups

        probe = Turn(text=text or "", session_id=session_id)
        with contextlib.suppress(Exception):
            fixups.fix_turn(probe)
        if probe.text != spec.text:
            self._end_speculation(spec, _spec.CAUSE_CHANGED)

    def _expire_speculation(self, spec: _spec.Speculation) -> None:
        if spec.live:
            self._end_speculation(spec, _spec.CAUSE_EXPIRED)

    def _end_speculation(self, spec: _spec.Speculation, cause: str, *,
                         differs: str | None = None, block: str | None = None) -> None:
        if not spec.live:
            return
        spec.ended = cause
        spec.stop()
        if self._speculations.get(spec.session_id) is spec:
            del self._speculations[spec.session_id]
        self.speculation_stats.note_abort(cause, differs=differs, block=block)
        self.speculation_stats.last = {"session_id": spec.session_id,
                                       "outcome": "aborted", "cause": cause,
                                       **({"differs": differs, "block": block}
                                          if cause == _spec.CAUSE_PROMPT else {})}
        if cause == _spec.CAUSE_PROMPT:
            log.info("speculate: aborted on %s (%s: %s differs, first block %s)",
                     spec.session_id, cause, differs, block)
        else:
            log.info("speculate: aborted on %s (%s)", spec.session_id, cause)

    async def _run_speculation(self, spec: _spec.Speculation) -> None:
        """Assemble request 1 exactly as his committed run will, send it, and
        buffer what comes back. Nothing here persists, emits or executes."""
        turn = spec.turn
        sid = spec.session_id
        try:
            shadow = Run(run_id=spec.spec_id, session_id=sid, turn=turn,
                         generation=-1, started_at=self.clock.now())
            #: The sequence his run will mint, so the label is read on the key
            #: his run's binding will be written under.
            shadow.user_seq = self._peek_turn_seq(sid)
            shadow.speaker_label = self._predicted_label(turn, shadow.user_seq) or ""
            #: 645's early judgement and 641's invited reads start at the
            #: commit, never here: the speculation carries neither, and a run
            #: whose first request does is not adopted.
            #: BRIEF 901: but the late tail IS read here, as his commit's
            #: `tail_for` will read it (`LateContext.pause_tail`): the warm
            #: memory in hand this instant and the kept results on his subject
            #: (read beside recall, as the commit reads them), never a wait for
            #: a leg still out. The commit compares the bytes (`KEY_FIELDS`).
            riding = self._pause_riding(shadow)
            #: BRIEF 910: and the lookup his commit would make on his final
            #: words is made now on these, beside recall; the request leaves
            #: when it lands, its result in the tail, and the commit reuses it.
            looked = self._pause_lookup(shadow, spec)
            try:
                shadow.recall_block = await self._speculative_recall(turn, spec)
                await self._pause_lookup_landed(spec, looked)
                shadow.late_tail = await self._pause_tail(shadow, spec, riding)
            finally:
                if riding is not None and not riding.done():
                    riding.cancel()
            if not spec.live:
                return
            shadow.tool_specs = self._tool_specs(shadow)
            user_text, directive = note_in_instruction_position(turn)
            directive = self._with_read_only_line(shadow, directive)
            ahead = await self._take_ahead(shadow)
            if not spec.live:
                return
            base = RunEngine._build_base(self, shadow, user_text, directive, ahead)
            request = self._speculative_request(shadow, base)
            if request is None:
                self._end_speculation(spec, _spec.CAUSE_UNSUPPORTED)
                return
            request.tags = {"consumer": _spec.CONSUMER, "run_id": spec.spec_id,
                            "session": sid, "burst": "1"}
            #: BRIEF 683 (3): its gateway row says it is speculative until a
            #: run adopts it (the adoption puts the run's own in its place).
            request.ledger_extra = _spec.ledger_mark(spec)
            spec.shadow = shadow
            spec.blocks = getattr(shadow, "prompt_blocks", ()) or ()
            spec.key = self._speculation_key(shadow, user_text, directive)
            spec.base = base
            spec.request = request
            spec.sent_at = self.clock.now()
            spec.sent_wall = time.time()
            await spec.pump(self.gateway.stream_turn(request), self.clock)
            if spec.error is not None and spec.live:
                self._end_speculation(spec, _spec.CAUSE_ERROR)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - a speculation never costs a turn
            log.exception("speculate: the speculative start on %s failed", sid)
            self._end_speculation(spec, _spec.CAUSE_ERROR)
        finally:
            self._holds.pop(spec.spec_id, None)

    def _speculative_request(self, shadow: Run, base: list[dict[str, Any]]) -> TurnRequest | None:
        """Request 1 in the shape `_stream_once` will choose for his run:
        `first_clause_hold`'s request 1, or the continuous request. `paced`
        (not the live mode) is not built."""
        if (self.pacing.paced or self.pacing.hold) and self._progress_for(
                shadow.session_id) is not None:
            if not self.pacing.hold:
                return None
            take = self._request1_tokens(shadow, max(1, self.max_tokens))
            return self._burst_shape(shadow, base, "", take)
        return self._request_shape(shadow, base)

    async def _speculative_recall(self, turn: Turn,
                                  spec: _spec.Speculation | None = None) -> str:
        """Recall's block for his words at the pause: the same hook, the same
        session scope, the same deadline as `_prepare_recall`. Safe to start
        here because it only reads, and checked rather than trusted: his run
        reads recall again at the commit as today, and a block that differs is
        not adopted. The exclusion of his own row is moot -- it is not written
        yet. A late result is dropped, never held."""
        if self.recall is None or not turn.text:
            return ""
        call = asyncio.ensure_future(self.recall(
            self.store, turn.text, deadline_s=self.recall_deadline_s,
            gateway=self.gateway, exclude=(), session_id=turn.session_id))
        try:
            deadline = self.recall_deadline_s
            result = await (call if deadline is None else
                            asyncio.wait_for(asyncio.shield(call), max(0.0, float(deadline))))
            block = getattr(result, "block", "") or ""
            if spec is not None:
                #: BRIEF 683 (2): whole, inside its deadline: the commit may
                #: take it (`_reuse_pause_recall`). A cut one is read again.
                spec.recall, spec.recall_block = result, block
                spec.recall_whole = not bool(getattr(result, "truncated", False))
            return block
        except asyncio.CancelledError:
            call.cancel()
            raise
        except Exception:  # noqa: BLE001 - garnish, as in `_prepare_recall`
            call.cancel()
            return ""

    def _predicted_label(self, turn: Turn, seq: int) -> str | None:
        """The label `bind_speaker_to_face` and `label_for` will give his run,
        read without writing: the face binder's look and the standing binding,
        and nothing bound, nothing broadcast. A wrong guess is not adopted."""
        speaker = (turn.speaker or "").strip()
        binder = self.face_binder
        if not speaker:
            #: BRIEF 683: THE PAUSE CARRIES NO TAG. The diarizer's tags ride the
            #: engine's final only, so live every pause turn came untagged and
            #: predicted no label where the commit's was `Ryan`: 11 of 13
            #: `prompt_differs`. One named face in view binds his turn whatever
            #: its tag (the face decides when one face is in view), so that name
            #: is the commit's label; anything less is not known yet.
            if binder is None or turn.via != _binder.VIA_VOICE:
                return None
            try:
                decision = binder.look(None)
                if decision.outcome != _binder.CROWD and decision.bound and decision.name:
                    return str(decision.name)
            except Exception:  # noqa: BLE001 - a guess that fails is no label
                log.debug("speculate: the untagged label could not be predicted",
                          exc_info=True)
            return None
        if (binder is not None and turn.via == _binder.VIA_VOICE
                and _binder.binding_key(speaker, turn.speaker_epoch, seq) is not None):
            try:
                decision = binder.look(None)
                at = float(getattr(binder, "clock", time.time)())
                standing = self._standing_bindings.get((turn.session_id or "reachy", speaker))
                if standing is not None and not _binder.room_holds(self.store, standing.name, at):
                    standing = None
                out, _rule, _after = _binder.apply_standing(decision, standing, now=at)
                if out.outcome != _binder.CROWD and out.bound and out.name:
                    return str(out.name)
            except Exception:  # noqa: BLE001 - a guess that fails is the tag
                log.debug("speculate: the label could not be predicted", exc_info=True)
        return self.label_for(speaker, turn.speaker_epoch, seq)

    def _late_reads_at_pause(self, shadow: Run) -> Any:
        """BRIEF 901: the late context, when his commit will read a tail for
        this turn (`_start_late`'s own test), else None."""
        late = self.late_context
        if (late is None or self.tools is None or not self._late_serves(shadow)
                or not callable(getattr(late, "pause_tail", None))):
            return None
        return late

    def _pause_riding(self, shadow: Run) -> asyncio.Future[Any] | None:
        """BRIEF 901: the kept results on his subject, read beside the pause's
        recall (`LateContext.pause_riding`). Never raises."""
        late = self._late_reads_at_pause(shadow)
        if late is None:
            return None
        try:
            return asyncio.ensure_future(late.pause_riding(
                shadow.session_id, getattr(shadow.turn, "text", "") or ""))
        except Exception:  # noqa: BLE001 - a speculation never costs a turn
            log.debug("speculate: no kept-results read at the pause", exc_info=True)
            return None

    def _pause_lookup(self, shadow: Run, spec: _spec.Speculation) -> Any:
        """BRIEF 910: the commit's warm lookup, made at the pause on his words
        so far (`LateContext.pause_lookup`); None when his commit would read
        no tail or there are no warm legs. Never raises."""
        late = self._late_reads_at_pause(shadow)
        if late is None or not callable(getattr(late, "pause_lookup", None)):
            return None
        with contextlib.suppress(Exception):
            looked = late.pause_lookup(shadow.session_id,
                                       getattr(shadow.turn, "text", "") or "")
            if looked is not None:
                spec.pause_lookup = str(getattr(looked, "ident", "") or "") or None
            return looked
        return None

    async def _pause_lookup_landed(self, spec: _spec.Speculation, looked: Any) -> None:
        """BRIEF 910: wait for the pause's lookup to land; what the wait added
        to the speculation's start (after recall) is `pause_lookup_ms`. The
        lookup is never cancelled by a speculation that ends: it is his
        commit's. His speech resuming or his commit ends the speculation as
        before (`_end_speculation`, `CAUSE_NOT_READY`)."""
        task = getattr(looked, "task", None) if looked is not None else None
        t0 = self.clock.now()
        if task is not None and not task.done():
            await asyncio.wait({task})
        spec.pause_lookup_ms = max(0, int(round((self.clock.now() - t0) * 1000)))

    async def _pause_tail(self, shadow: Run, spec: _spec.Speculation,
                          riding: asyncio.Future[Any] | None) -> str:
        """BRIEF 901: the speculation's late tail, read as his commit's would
        be (`LateContext.pause_tail`), with what warm memory holds NOW."""
        late = self._late_reads_at_pause(shadow)
        if late is None:
            return ""
        kept: list[Any] = []
        if riding is not None:
            with contextlib.suppress(Exception):
                kept = list(await riding or ())
        return str(late.pause_tail(shadow, riding=kept, recall=spec.recall) or "")

    def _speculation_split(self, run: Run, cause: str | None,
                           differs: str | None) -> str:
        """BRIEF 901: the adoption table's column for this claim: `kept`, a
        late tail with warm memory the pause did not ride (`tail_memory`), a
        tail of kept results only (`tail_riding`), 779's other listen
        (`other_listen`), or `rest`."""
        if cause is None:
            return "kept"
        if _other_reading_of(run):
            return "other_listen"
        if differs == "late_tail":
            late = self.late_context
            memory, riding = (False, 0)
            with contextlib.suppress(Exception):
                memory, riding = late.tail_parts(run)
            if memory:
                return "tail_memory"
            if riding:
                return "tail_riding"
        return "rest"

    def _speculation_key(self, run: Run, user_text: str, directive: str) -> tuple[Any, ...]:
        """The assembly inputs a run and a speculation must share (module
        docstring, rule 1). The history is not in it: the session is idle at
        the pause (`speculate` refuses a busy one), so the only row that can
        reach it before the commit is his own, which the region holds back
        until his run is terminal."""
        return (user_text, directive, _late_tail_of(self, run),
                getattr(run, "invited_mind", None) is None,
                run.recall_block or "", self._speaker_label(run) or "",
                run.turn.trigger, bool(getattr(run.turn, "read_only", False)))

    def _speculation_may_serve(self, run: Run) -> bool:
        """Could the session's speculation give this run its base? (The live
        reads `_take_ahead` would take are then not needed.)"""
        spec = (getattr(self, "_speculations", None) or {}).get(
            getattr(run, "session_id", None))
        return (spec is not None and spec.live and spec.ready
                and not getattr(run, "requests_sent", 0)
                and not _other_reading_of(run)  # BRIEF 779: it never serves one
                and spec.text == (getattr(getattr(run, "turn", None), "text", None) or ""))

    def _speculative_base(self, run: Run, user_text: str,
                          directive: str) -> list[dict[str, Any]] | None:
        """The speculation's base for his run's first build, or None (build as
        today). Taken only on the run's first request and only when every
        assembly input agrees; the request comparison follows in the claim."""
        spec = (getattr(self, "_speculations", None) or {}).get(run.session_id)
        #: BRIEF 779: the speculation was built before either listen settled,
        #: so it never carries the other reading's line.
        if _other_reading_of(run):
            return None
        if (spec is None or not spec.live or not spec.ready or run.requests_sent > 1
                or run.tool_messages
                or run.turn.trigger not in speech_onset.VOICE_TRIGGERS
                or spec.text != (run.turn.text or "")):
            return None
        key = self._speculation_key(run, user_text, directive)
        if spec.key != key:
            #: BRIEF 683: named, for the abort's row and `/health`.
            spec.differs = _spec.key_difference(spec.key, key)
            return None
        shadow = spec.shadow
        #: BRIEF 901: and the views and pages that rode the pause's build,
        #: its late tail's among them (877), as the turn's own.
        for name in ("build_ms", "noticed", "bid_cause", "invited", "room_chars",
                     "room_sha", "scene_chars", "scene_sha", "sightings",
                     "views_rode", "pages_rode", "pages_matched"):
            with contextlib.suppress(Exception):
                setattr(run, name, getattr(shadow, name))
        spec.base_taken_by = run.run_id
        return list(spec.base or [])

    def _claim_speculation(self, run: Run, request: TurnRequest) -> None:
        """His run's request 1 against the session's speculation: adopt it when
        the base was taken and the wire body is byte-identical; otherwise abort
        it, naming why. Never waits."""
        if run.requests_sent != 1:
            return
        spec = (getattr(self, "_speculations", None) or {}).get(run.session_id)
        if spec is None or not spec.live or run.turn.trigger not in speech_onset.VOICE_TRIGGERS:
            return
        if spec.text != (run.turn.text or ""):
            cause = _spec.CAUSE_CHANGED
        elif not spec.ready:
            cause = _spec.CAUSE_NOT_READY
        elif spec.done and spec.error is not None:
            #: A request that already failed is never adopted: the run opens
            #: its own rather than inherit the error (and 534's retry).
            cause = _spec.CAUSE_ERROR
        elif spec.base_taken_by != run.run_id:
            cause = _spec.CAUSE_PROMPT
            differs = spec.differs or "base_not_taken"
        else:
            #: The base is the pause's own, so the messages are; what is left
            #: to differ is a field of the request the decode mode sets.
            differs = _spec.wire_difference(request, spec.request)
            cause = _spec.CAUSE_PROMPT if differs is not None else None
        #: BRIEF 901: whether the pause rode a late tail, and the claim's
        #: column (`_speculation_split`), on every outcome.
        rode = {"pause_tail": bool(getattr(spec.shadow, "late_tail", "") or ""),
                #: BRIEF 910: when the speculation's request left (ISO UTC,
                #: wall clock; None when it never left), the pause's lookup's
                #: id, and the ms its wait added to that start after recall.
                "started_at": _spec.iso_utc(spec.sent_wall),
                "pause_lookup": spec.pause_lookup,
                "pause_lookup_ms": spec.pause_lookup_ms}
        if cause is not None:
            detail: dict[str, Any] = {}
            if cause == _spec.CAUSE_PROMPT:
                #: BRIEF 683: the first input, and the first assembled block,
                #: that the commit and the pause did not share, by name.
                detail = {"differs": differs,
                          "block": _spec.block_difference(
                              spec.blocks, getattr(run, "prompt_blocks", ()) or ())}
            split = self._speculation_split(run, cause, detail.get("differs"))
            self._end_speculation(spec, cause, **detail)
            run.speculation_outcome = {"outcome": "aborted", "cause": cause, **detail,
                                       "split": split, **rode}
            return
        spec.adopted_by = run.run_id
        spec.adopted_at = self.clock.now()
        spec.claimed = request
        handle, spec.expiry = spec.expiry, None
        if handle is not None:
            handle.cancel()
        del self._speculations[run.session_id]
        #: The gateway writes its row at the stream's end and reads these
        #: then, so the adopted call is recorded as his run's own.
        with contextlib.suppress(Exception):
            spec.request.tags = dict(request.tags or {})
            spec.request.ledger_extra = request.ledger_extra
        run.speculation = spec
        saved = spec.saved_ms()
        self.speculation_stats.note_adopted(saved)
        run.speculation_outcome = {
            "outcome": "adopted", "lead_ms": spec.lead_ms(), "saved_ms": saved,
            "first_delta_before_submit": spec.first_delta_at is not None,
            #: BRIEF 683: the turn's prompt IS the pause's (`_recorded_request`)
            #: and its recall the pause's read when it was reused.
            "prompt": spec.spec_id,
            "recall_reused": getattr(run, "recall_reused", None) == spec.spec_id,
            "split": self._speculation_split(run, None, None), **rode,
        }
        self.speculation_stats.last = {"session_id": run.session_id,
                                       "run_id": run.run_id, **run.speculation_outcome}
        log.info("speculate: adopted by %s on %s (lead %s ms, saved %s ms)",
                 run.run_id, run.session_id, spec.lead_ms(), saved)

    def _recorded_request(self, run: Run, request: TurnRequest) -> TurnRequest:
        """BRIEF 683 (1): the request recorded as the turn's: the pause's own
        when this run adopted it (the prompt it sent, its volatile lines as
        the pause had them), else the run's."""
        adopted = getattr(run, "speculation", None)
        if adopted is not None and adopted.claimed is request and adopted.request is not None:
            return adopted.request
        return request

    def _reuse_pause_recall(self, run: Run) -> bool:
        """BRIEF 683 (2): take the session's speculation's recall for this run
        when its inputs are this run's -- the same words on the same session
        (recall's whole query; the exclusion of his own row is moot at the
        pause, when it is not written) -- and it was read whole, inside its
        deadline. True when taken; the read is then not made again."""
        spec = (getattr(self, "_speculations", None) or {}).get(run.session_id)
        if (spec is None or not spec.live or not spec.recall_whole or spec.recall is None
                or run.turn.trigger not in speech_onset.VOICE_TRIGGERS
                or spec.text != (run.turn.text or "")):
            return False
        now = self.clock.now()
        run.recall = spec.recall
        run.recall_block = spec.recall_block
        run.recall_reused = spec.spec_id
        run.recall_marks = {"start_ms": _ms_from(run.started_at, now),
                            "deadline_ms": None,
                            "return_ms": _ms_from(run.started_at, now),
                            "reused": spec.spec_id}
        return True

    def _record_submit(self, run: Run) -> None:
        """BRIEF 667 (4): commit to submit, its own leg: one row per run, at
        its first request, from the run's start (the PENDING row) to the
        request leaving. The console's `commit_to_submit` series reads it."""
        if self.store is None:
            return
        try:
            marks = getattr(run, "recall_marks", None) or {}
            recall_ms = (None if marks.get("return_ms") is None
                         else marks["return_ms"] - marks["start_ms"])
            late = self.late_context
            #: BRIEF 896: the admission-to-request stopwatch, closed here, at
            #: the `turn_request` row's hand-off to the store writer.
            watch = getattr(run, "submit_legs", None)
            closed = watch.close() if watch is not None else None
            span_legs: dict[str, Any] = dict.fromkeys(turn_rows.COMMIT_TO_SUBMIT_SPAN_LEGS)
            row = {
                "event": turn_rows.COMMIT_TO_SUBMIT_EVENT,
                "run_id": run.run_id,
                "session_id": run.session_id,
                "source": _turn_source(run.turn),
                "ms": _ms_from(run.started_at, self.clock.now()),
                "recall_ms": recall_ms,
                "recall_late": bool(getattr(run, "recall_late", False)),
                #: BRIEF 667: each leg inside the span, ms, None when it did
                #: not run, so the next slow turn names its own: recall's
                #: wait, the invited reads (on a thread, beside recall), the
                #: kept results' subject embed, the first `assembler.build`.
                "legs": {
                    "recall_ms": recall_ms,
                    "invited_ms": run.invited_ms,
                    "embed_ms": (late.embed_ms(run) if late is not None else None),
                    "build_ms": run.build_ms,
                    #: BRIEF 896: the waits, each its own leg, summing to
                    #: `admitted_ms` (`turn_rows.COMMIT_TO_SUBMIT_SPAN_LEGS`).
                    **span_legs,
                },
                #: BRIEF 896: the turn's admission (its `turn_admitted` row)
                #: to this request's `turn_request` row, ms, on the clock
                #: the legs above are read on; None for a run never admitted.
                "admitted_ms": None,
                #: BRIEF 672: what became of the speculative start at this
                #: request -- adopted (its lead and the ms saved) or aborted
                #: (the cause) -- or None when there was none to claim.
                "speculation": run.speculation_outcome,
            }
        except Exception:  # noqa: BLE001 - an instrument never costs the turn
            log.exception("the commit_to_submit row for %s was not stored", run.run_id)
            return
        marks = getattr(run, "request_write_marks", None)
        run_id = run.run_id

        def write() -> None:
            #: BRIEF 896: on the store writer, behind the `turn_request` row
            #: (one writer, in order), so its queue and its write are known.
            try:
                if closed is not None:
                    legs, t0, handed = closed
                    end = handed
                    if isinstance(marks, list) and len(marks) == 2:
                        legs["writer_queue_ms"] = max(0.0, marks[0] - handed) * 1e3
                        legs["request_write_ms"] = (marks[1] - marks[0]) * 1e3
                        end = marks[1]
                    else:
                        legs["writer_queue_ms"] = legs["request_write_ms"] = None
                    row["legs"].update({k: (None if v is None else round(v, 1))
                                        for k, v in legs.items()})
                    row["admitted_ms"] = round((end - t0) * 1e3, 1)
                self.store.append("ledger", {"source": "gateway", "json": row},
                                  writer=self.writer)
            except Exception:  # noqa: BLE001 - an instrument never costs the turn
                log.exception("the commit_to_submit row for %s was not stored", run_id)

        RunEngine._write_off_the_loop(self, write)

    def _embed_row(self, run: Run, turn_id: int, text: str) -> None:
        """One `embeddings` row for a `turns` row, after it (rule 6).

        Fire-and-forget, and deliberately so: the vector is worth ~6 ms of CPU
        on a worker thread and the turn must not wait for it. A crash between
        the `turns` row and this loses a vector, not a memory -- the turn is
        durable and a re-embed job can find rows with no `embeddings` row
        (`bench/11/partC/ASSEMBLY-NOTE.md`). Failures are logged and nothing
        else; `RunEngine.aclose` cancels a still-running embed on shutdown for
        the same reason.
        """
        if self.embed is None or not (text or "").strip():
            return

        async def _run() -> None:
            try:
                await self.embed(self.store, self.gateway, turn_id, text)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - a vector is never worth a turn
                log.warning(
                    "embed failed for turns row %s (run %s); the turn is unaffected",
                    turn_id,
                    run.run_id,
                    exc_info=True,
                )

        self._spawn(_run(), f"embed:{turn_id}")

    def _record_recall(self, run: Run) -> None:
        """What recall cost this turn: one `ledger` row, `source='gateway'`.

        WHERE THIS GOES, and why not on the `runs` row -- the same reasoning as
        `_record_stripped_cues` and `_record_pacing`. `docs/contracts/store.md`
        gives `runs` a fixed column list and no `json` column, and recall's
        interesting numbers are two (`embed_ms` and `query_ms` scale
        differently: the embed is a constant, the store legs grow with the
        corpus, `bench/11/partC/recall-timing.txt`). So it is one row per turn
        that ran recall, whatever it found:

            {"event": "recall", "run_id": ..., "session_id": ...,
             "hits": 3, "legs": ["vec", "turns_fts", "ledger_fts"],
             "reason": "", "truncated": false, "chars": 412,
             "embed_ms": 5.9, "query_ms": 1.1, "total_ms": 7.0,
             "deadline_s": 0.4}

        `reason` carries `short` / `empty` / `deadline` / `leg-error` when
        there is nothing in the block, so "how often does recall find nothing,
        and why" is one query and not an inference from a missing row. A turn
        that never ran recall (the hook is unwired, or the text was empty)
        writes no row, which is what makes `event='recall'` the query for
        "recall was live on this turn".
        """
        result = run.recall
        if result is None:
            return
        try:
            #: BRIEF 969 (e4): each hit's score, `{kind, key, score}`: quick
            #: recall's (kind its table) and the warm legs' landed so far,
            #: each best first and bounded.
            hit_scores = [{"kind": str(getattr(h, "source_table", "")),
                           "key": str(getattr(h, "source_id", "")),
                           "score": round(float(getattr(h, "score", 0.0) or 0.0), 4)}
                          for h in (getattr(result, "hits", ()) or ())][:RECALL_SCORES_MAX]
            late = getattr(self, "late_context", None)
            warm_scores = (late.warm_scores(run.run_id, RECALL_SCORES_MAX)
                           if late is not None and hasattr(late, "warm_scores") else [])
            self.store.append(
                "ledger",
                {
                    "source": "gateway",
                    "json": {
                        "event": "recall",
                        "run_id": run.run_id,
                        "session_id": run.session_id,
                        "hits": len(getattr(result, "hits", ()) or ()),
                        "legs": list(getattr(result, "legs", ()) or ()),
                        "reason": getattr(result, "reason", "") or "",
                        "truncated": bool(getattr(result, "truncated", False)),
                        "chars": len(run.recall_block),
                        "embed_ms": getattr(result, "embed_ms", None),
                        "query_ms": getattr(result, "query_ms", None),
                        "total_ms": round(float(getattr(result, "total_ms", 0.0)), 3),
                        "deadline_s": self.recall_deadline_s,
                        #: BRIEF 667: missed its deadline (the request left
                        #: without it), when it came in if it has by now, and
                        #: the three marks, ms from the run's start.
                        "late": bool(getattr(run, "recall_late", False)),
                        "late_ms": getattr(run, "recall_late_ms", None),
                        "marks": dict(getattr(run, "recall_marks", None) or {}),
                        "scores": hit_scores,
                        "warm_scores": warm_scores,
                    },
                },
                writer=self.writer,
            )
        except Exception:
            log.exception("the recall ledger row was not stored")

    # -------------------------------------------------------------- finalize

    async def _finalize(
        self,
        session: _Session,
        run: Run,
        state: RunState,
        reason: str,
        *,
        promote: bool = True,
        origin: str = why.ORIGIN_ENGINE,
    ) -> None:
        """The single terminal chokepoint. Idempotent; exactly one frame.

        `engine.py:1430-1508` order: set the terminal state, persist the
        assistant row, close the `runs` row, free the slot, emit the terminal
        frame, promote the queued turn.

        `promote=False` is the preempt path only (`abort`): the slot is being
        freed *for* a turn `submit` is holding, so the queue must not be drained
        into it here.
        """
        if run.finalized:
            return
        #: BRIEF 672: an adopted request whose stream was never read to its end
        #: (an abort before the first delta) is stopped with its run.
        adopted = getattr(run, "speculation", None)
        if adopted is not None:
            adopted.stop()
        #: BRIEF 600 (planning's ruling 1): an inner-life pass a reply took is
        #: held, not failed: ABORTED `held_for_reply`, and it writes nothing.
        held = self._held_for_reply(run, state)
        if held:
            state, reason = RunState.ABORTED, HELD_FOR_REPLY_REASON
            #: The pass's scope (the drive task carries it) records the loss,
            #: an `AmbientHeld` included, so `InnerLife._pass` waits out the
            #: reply and submits it again.
            scope = deferrable.current()
            if scope is not None and not scope.lost:
                scope.lost.append(HELD_FOR_REPLY_REASON)
        # Before the finalized latch, so the emit chokepoint will still take
        # it: the abort and error paths never reach `_terminal_for`, and a
        # head still under classification there is rules 4's M1 case. On an
        # abort the generation guard drops the frame anyway ("abort is
        # authoritative") and the text survives on `run.text` for the log,
        # which is exactly what M1 asks for.
        self._flush_think(session, run)
        self._flush_hold(session, run)
        self._holds.pop(run.run_id, None)
        self._guarded.pop(run.run_id, None)
        #: BRIEF 727 (b): the opening's guard and its prepared read go with it.
        self._asked_guards.pop(run.run_id, None)
        if self.asked_again is not None:
            with contextlib.suppress(Exception):
                self.asked_again.forget(run.run_id)
        run.finalized = True
        run.state = state
        run.reason = reason
        run.abort_origin = origin
        run.total_ms = int((self.clock.now() - run.started_at) * 1000)
        if run.prompt_tokens:
            self.last_prompt_tokens[run.session_id] = int(run.prompt_tokens)
        self._disarm_watchdog(run)
        #: BRIEF 859c (c): AN INNER-LIFE PASS WHOSE REPLY CAME BACK EMPTY OR
        #: ERRORED WRITES NO TURN PAIR: its observation is not written and no
        #: empty reply row stands under it. 12-06 22:54:52Z-22:56:27Z wrote 32
        #: identical 1,860-char observations, each over an empty row, with
        #: Tier A down. The `runs` row keeps the terminal.
        unwritten = held or (run.turn.trigger == INNER_LIFE_TRIGGER and (
            state is RunState.ERROR or not (run.text or "").strip()))
        if run.user_turn_deferred and not unwritten:
            #: BRIEF 600: the pass's observation row, written once, by the run
            #: that completes, before its reply's row.
            run.user_turn_deferred = False
            run.user_seq, user_turn_id = self._persist_user_turn(run)
            self._embed_row(run, user_turn_id, run.turn.text)
        if not unwritten and (state is not RunState.ABORTED or reason != MERGE_REASON):
            # `engine.py:1471-1477`: a superseded-merge abort writes no
            # assistant row -- "its half-reply stub is noise".
            assistant_turn_id = self._persist_assistant_turn(run)
            self._record_stripped_cues(run)
            # Rule 6 again, on the reply this time: what the robot said is as
            # recallable as what it was told.
            if not _canned.is_canned(run.text):
                #: BRIEF 842 (3): a fixed line is not recallable as said.
                self._embed_row(run, assistant_turn_id, run.text)
            self._exchange_done(run, state)
            self._raise_invited(run, state)
            self._raise_taken_up(run, state)
            self._note_voiced(run, state)
        self._record_thinking(run)
        self._record_read_back(run)
        self._record_pacing(run)
        self._record_recall(run)
        self._record_late(run)
        if not held:
            self._record_aborted(run, state, reason, origin)
        self._append_run_row(run, state)
        if not held:
            self._note_reply_lost(run, state)
        if session.active is run:
            session.active = None
            session.stream = None
            session.task = None
        # Rules 5, "Finalize order": ... health -> floor engagement (FINAL
        # only) -> rest wake/settle -> terminal frame. A gate that keeps that
        # state says so with `on_terminal` and hands back the frames it earned;
        # the stub gates have no such method and this is a no-op for them.
        for frame in self._gate_terminal(run, state):
            self._emit_raw(session.session_id, frame)
        self._emit(session, run, frames.run_state(run.run_id, state.wire, reason), terminal=True)
        if promote:
            await self._promote(session)

    def _note_reply_lost(self, run: Run, state: RunState) -> None:
        """BRIEF 849: a reply of its own that did not reach him, for a reason
        that is not his barge-in, at its terminal: `fault` (an ERROR, or 534's
        lost line standing in) or `withheld` (its line checks refused the line
        at the remark hold's silent terminal). Runs that speak on his session
        only (`REPLY_TRIGGERS`); an ABORTED run (a barge, a merge, a preempt)
        and a decline the model chose write nothing. BRIEF 849b: inside a down
        spell of the run's tier the spell is the one felt cause, so 842's
        notice and acks, and any fault while the spell holds, write nothing.
        Never raises."""
        if run.turn.trigger not in REPLY_TRIGGERS or state is RunState.ABORTED:
            return
        recovered = str(run.recovered or "")
        if state is RunState.ERROR:
            reason, cause = "fault", str(run.error or run.reason or "error")
        elif recovered.startswith(LOST_RECOVERIES):
            reason, cause = "fault", recovered
        elif state is RunState.SILENT and run.withheld:
            reason, cause = "withheld", str(run.reason or "check")
        else:
            return
        if reason == "fault" and self._tier_down(run):
            return
        try:
            from ..mind_loop import felt_faults

            felt_faults.reply_lost(self.store, run.run_id, reason, cause=cause,
                                   trigger=run.turn.trigger, session_id=run.session_id)
        except Exception:  # noqa: BLE001 - a record never costs the turn
            log.warning("the lost reply of %s was not recorded", run.run_id, exc_info=True)

    def _exchange_done(self, run: Run, state: RunState) -> None:
        """BRIEF 628: AT THE REPLY'S LAST TOKEN, the exchange to its appraisal.

        His turn only (`turns.source` voice or web) and a reply with words: a
        FINAL one starts the appraisal; one he cut off (an abort, a barge) is
        kept, and his next exchange's appraisal covers it. Never before this
        point -- the reply's model is done with the turn -- and never raises."""
        hook = self.exchange_done
        if hook is None or _turn_source(run.turn) not in ("voice", "web") \
                or state not in (RunState.FINAL, RunState.ABORTED):
            return
        self._note_calls(run)
        try:
            hook(heard=run.turn.text, said=run.text, who=self._speaker_label(run),
                 run_id=run.run_id, session_id=run.session_id,
                 final=state is RunState.FINAL)
        except Exception:  # noqa: BLE001 - an appraisal never costs the turn
            log.exception("the exchange of %s could not be handed on", run.run_id)

    def _note_calls(self, run: Run) -> None:
        """BRIEF 670 (2): the afterthought is shown the run's tool calls and
        the tools that act (the registry's writers) before its exchange."""
        after = self.afterthought
        note = getattr(after, "note_calls", None)
        if not callable(note):
            return
        try:
            acts = []
            for name in (self.tools.names() if self.tools is not None else ()):
                one = self.tools.get(name)
                if one is not None and not getattr(one, "read_only", True):
                    acts.append(name)
            note(run.run_id, list(run.tool_names), acts)
        except Exception:  # noqa: BLE001 - never costs the turn
            log.debug("the calls of %s were not noted", run.run_id, exc_info=True)

    def _gate_fold(self, from_run_id: str | None, into_run_id: str | None) -> None:
        """BRIEF 502 (4): tell the gate one turn's run was folded into another
        (`GateStack.note_run_folded`). The stub gates have no such method and
        this is a no-op for them. Never raises."""
        hook = getattr(self.gate, "note_run_folded", None)
        if not callable(hook):
            return
        try:
            hook(from_run_id, into_run_id)
        except Exception:  # noqa: BLE001 - a fold never costs a turn
            log.exception("gate fold hook raised; the turn is unaffected")

    def _gate_dropped(self, run_id: str, *, barged: bool = False) -> None:
        """BRIEF 503 (5): tell the gate a queued turn aged out unspoken
        (`GateStack.note_run_dropped`), so the "mute yourself" it held is
        still set. The stub gates have no such method. Never raises.

        BRIEF 511: `barged` for the barge's drop, passed only then, so a
        one-argument hook still hears the age cap."""
        hook = getattr(self.gate, "note_run_dropped", None)
        if not callable(hook):
            return
        try:
            if barged:
                hook(run_id, barged=True)
            else:
                hook(run_id)
        except Exception:  # noqa: BLE001 - a drop never costs a turn
            log.exception("gate drop hook raised; the turn is unaffected")

    def _gate_terminal(self, run: Run, state: RunState) -> Iterable[dict[str, Any]]:
        hook = getattr(self.gate, "on_terminal", None)
        if not callable(hook):
            return ()
        try:
            return hook(run, state) or ()
        except Exception:
            log.exception("gate terminal hook raised; the run is unaffected")
            return ()

    def _session_busy(self, session_id: str) -> bool:
        """Is this session mid-reply? The floor gate's `robot_busy` (#29).

        `engine.py:702`: `sess.active is not None and sess.active.state not in
        TERMINAL`. `finalized` is this engine's spelling of the same thing and
        is set before the terminal state is, so it is the tighter test.
        """
        session = self._sessions.get(session_id)
        return session is not None and session.active is not None and not session.active.finalized

    async def _promote(self, session: _Session) -> None:
        """Start the queued turn, or drop it if the age cap passed.

        Under the same admission lock `submit` uses, so the slot is never
        seen empty between a run's terminal and its successor's start
        (`engine.py:14-15`, "mutated only under a short admission lock").
        """
        if (session.queued is None and not session.timers) or self._closed:
            return
        async with self._admit:
            self._promote_locked(session)

    def _promote_locked(self, session: _Session) -> None:
        if session.timers and session.active is None:
            #: BRIEF 535: a held timer fires the moment the reply ends, ahead
            #: of the queue; his queued words wait from now, not age out.
            timer, held = session.timers.pop(0)
            if session.queued is not None:
                session.queued.enqueued_at = self.clock.now()
            run = self._start_run(session, timer, mark_queued(held))
            session.task = self._spawn(self._drive(session, run), f"drive:{run.run_id}")
            return
        if session.queued is None:
            return
        if self.clock.now() - session.queued.enqueued_at > self.queue_age_cap_s:
            self._drop_queued(session)
            return
        turn, run_id = session.queued, session.queued_run_id
        decision = session.queued_decision
        session.queued = None
        session.queued_run_id = None
        session.queued_decision = None
        run = self._start_run(session, turn, mark_queued(decision))
        if run_id:
            # The id was minted when the turn was queued (`engine.py:745-747`);
            # keep it, so a body that saw it in a queue-age-cap frame and a
            # body that sees it in an ack are looking at the same run.
            run.run_id = run_id
        session.task = self._spawn(self._drive(session, run), f"drive:{run.run_id}")

    # ------------------------------------------------------------ the emitter

    def _emit(
        self, session: _Session, run: Run, frame: dict[str, Any], *, terminal: bool = False
    ) -> None:
        """The one chokepoint, carrying the generation guard.

        `engine.py:1283-1291`: a frame is dropped when the run's generation is
        stale or the run is already terminal. The terminal frame is the
        exception, and it is the exception on purpose: "a terminal `run_state`
        frame is delivery-guaranteed to the robot ... so the robot's
        exactly-one-terminal cleanup always fires" (`hub.py:102-104`, H4).
        """
        if not terminal and (run.finalized or run.generation != session.generation):
            return
        self._emit_raw(session.session_id, frame)

    def _emit_delta(self, session: _Session, run: Run, text: str) -> None:
        if run.finalized or run.generation != session.generation:
            return
        frame = frames.assistant_delta(run.run_id, run.seq, text)
        run.seq += 1
        self._emit_raw(session.session_id, frame)

    def _emit_raw(self, session_id: str, frame: dict[str, Any]) -> None:
        try:
            self.broadcast(session_id, frame)
        except Exception:
            log.exception("broadcast of a %s frame failed", frame.get("type"))

    # ------------------------------------------------------------- watchdog

    def _arm_watchdog(self, session: _Session, run: Run) -> None:
        self._disarm_watchdog(run)
        self._watchdogs[run.run_id] = self.clock.call_later(
            self.stall_timeout_s, lambda: self._on_stall(session, run)
        )

    def _disarm_watchdog(self, run: Run) -> None:
        timer = self._watchdogs.pop(run.run_id, None)
        if timer is not None:
            timer.cancel()

    def _on_stall(self, session: _Session, run: Run) -> None:
        if run.finalized:
            return
        log.warning("run %s: no provider event in %.0f s", run.run_id, self.stall_timeout_s)
        if self._recovers(run) and not run.seq and session.active is run:
            # BRIEF 534: his voice turn, nothing of it said yet: the line.
            self._spawn(self._stall_line(session, run), f"stall-line:{run.run_id}")
            return
        self._spawn(
            self.abort(session.session_id, run.run_id, reason="stall-timeout"),
            f"stall:{run.run_id}",
        )

    # -------------------------------------------------------------- the store

    def _session(self, session_id: str) -> _Session:
        session = self._sessions.get(session_id)
        if session is None:
            session = _Session(session_id)
            session.turn_seq = self._max_turn_seq(session_id)
            self._sessions[session_id] = session
        return session

    def _max_turn_seq(self, session_id: str) -> int:
        rows = self.store.query(
            "turns", where={"session_id": session_id}, order="turn_seq desc", limit=1
        )
        return int(rows[0]["turn_seq"] or 0) if rows else 0

    def _next_turn_seq(self, session_id: str) -> int:
        session = self._session(session_id)
        session.turn_seq += 1
        return session.turn_seq

    def _peek_turn_seq(self, session_id: str) -> int:
        """The sequence the next persisted turn will get, without taking it.

        Migration 0013's `speaker_bindings.seq_floor` is "the first turn this
        binding speaks for", which is exactly that number -- and the one caller
        writes a row and broadcasts nothing, so it must not consume a sequence
        the way `_next_turn_seq` does.
        """
        return self._session(session_id).turn_seq + 1

    def _persist_user_turn(self, run: Run) -> tuple[int, int]:
        """The user row, before the ack (`engine.py:1002`).

        Returns `(turn_seq, row id)`. The row id is the store's own, and it is
        what an `embeddings` row's `source_id` must be (store contract rule 6);
        `turn_seq` is the per-session counter the body protocol echoes.

        Part C.2: `run.user_seq` is minted in `_drive` before the speaker
        binder runs, because the binding key carries it. When it is already
        set this reuses it rather than taking a second number -- otherwise the
        row and the binding would name two different turns and the binding
        would be unreadable by the only turn allowed to read it.
        """
        seq = run.user_seq or self._next_turn_seq(run.session_id)
        source = _turn_source(run.turn)
        row_id = self.store.append(
            "turns",
            {
                "session_id": run.session_id,
                "turn_seq": seq,
                "role": "user",
                "text": run.turn.text,
                "speaker": run.turn.speaker,
                "speaker_epoch": run.turn.speaker_epoch,
                #: TASK 137 E2. A THIRD VALUE, and it comes from the TRIGGER rather
                #: than from `via`: `via` names the channel a PERSON arrived on, and
                #: on a proactive remark nobody arrived -- the robot chose to speak.
                #: The row still has `role='user'` because it stands where a
                #: person's turn would, which is exactly why `source` has to say it
                #: is not one: `context/history.py` and
                #: `mind_loop/deliver.py`'s grounding block both label a `role='user'`
                #: row as RYAN by default, and without this they would put the
                #: robot's own directive in his mouth.
                "source": source,
                "run_id": run.run_id,
            },
            writer=self.writer,
        )
        if source in ROBOT_TURN_SOURCES.values():
            self.rows_sourced[source] = self.rows_sourced.get(source, 0) + 1
        self._mark_superseded(run, row_id)
        self._record_turn_admitted(run, seq, row_id)
        return seq, row_id

    def _mark_superseded(self, run: Run, row_id: int) -> None:
        """BRIEF 687: this row replaces the rows of the runs the merge folded
        into it (`Turn.merged_over`); mark them so. HERE and not in
        `_merge_locked` because the replacement's id exists only now, and a
        joined turn that never wrote a row must leave his first line standing.
        Before `_record_turn_admitted` and before any reader of this run can
        build a request, so the history region's refresh that takes this row
        in finds the mark already written. Never raises: a mark must not cost
        the turn."""
        over = tuple(r for r in run.turn.merged_over if r and r != run.run_id)
        if not over:
            return
        mark = getattr(self.store, "mark_superseded", None)
        if not callable(mark):
            return
        try:
            marked = mark(over, by=row_id, session_id=run.session_id, writer=self.writer)
        except Exception:  # noqa: BLE001 - a mark never costs the turn
            log.warning("merge: the superseded mark for run %s was not written",
                        run.run_id, exc_info=True)
            return
        log.info("merge: turn %s replaces %s (runs %s)", row_id, list(marked or ()),
                 ",".join(over))
        #: BRIEF 942 (b1): the writer that supersedes tells the turn matrix,
        #: so quick recall's vector leg never returns the line he talked past.
        tell = self.on_superseded
        if marked and tell is not None:
            try:
                tell([int(t) for t in marked])
            except Exception:  # noqa: BLE001 - a mark never costs the turn
                log.warning("merge: the turn matrix was not told of %s", list(marked),
                            exc_info=True)

    def _start_submit_legs(self, run: Run) -> None:
        """BRIEF 896: the run's admission-to-request stopwatch, started once
        and only before its first request (a deferred row written at the
        finish starts nothing). Never raises."""
        if (getattr(run, "submit_legs", None) is not None
                or getattr(run, "requests_sent", 0)):
            return
        with contextlib.suppress(Exception):
            run.submit_legs = _SubmitLegs("admit_ms")

    def _record_turn_admitted(self, run: Run, seq: int, turn_id: int) -> None:
        """TASK 48 PART B, INSTRUMENTS 3 AND 4, on one id-joinable row.

        The `turns` row above carries the turn's ADMISSION time as its `ts`
        and carries no presence count at all. Results 48 Part A: **31 of 147
        user rows sit >150 ms from any final**, so the sequences this task is
        about could not be ordered from turn rows and the pair population had
        to be built on `reason=final` `turn_marks` instead. Results 48
        Part A.2: **`n_present` is on no row after 01:57Z**, 16 in the whole
        store, so the merge veto's second witness is unauditable.

        A `turns` COLUMN for either would be a full table rebuild under
        migration 0002's rule (`turns_fts` dropped, three triggers recreated,
        the index refilled) for two fields, so this takes the cheaper place
        that already has four tenants -- `ledger`, `source='gateway'` -- and
        keys on the `turns` row id, exactly as `_record_name_fixup` does, so
        the join is on an id and not on a timestamp guess.

        Never raises: a bookkeeping row must not cost the turn.
        """
        turn = run.turn
        #: BRIEF 884: admitted. A joined turn's captures all name this run.
        self._tell_captures(
            turn, run.run_id,
            BECAME_MERGED if (turn.merged_fragments or turn.text_joined)
            else BECAME_ADMITTED)
        committed, source = turn.committed_at, "body"
        if committed is None:
            committed = COMMITS.take(run.session_id)
            source = "gateway" if committed is not None else "none"
        seen = getattr(turn, "room_seen", None)
        #: BRIEF 896: the span the `commit_to_submit` legs partition starts
        #: here, with `admitted_ts`; the row's own write is `admit_ms`.
        self._start_submit_legs(run)
        why.write_row(
            self.store,
            turn_rows.build_turn_admitted_row(
                session_id=run.session_id,
                run_id=run.run_id,
                turn_id=turn_id,
                turn_seq=seq,
                admitted_ts=time.time(),
                commit_ts=committed,
                commit_source=source,
                n_present=_seen_n_present(seen),
                n_present_fresh=bool(getattr(seen, "fresh", False)),
                room_age_s=getattr(seen, "age_s", None),
                trigger=turn.trigger,
                via=turn.via,
                speaker=turn.speaker,
                speaker_epoch=turn.speaker_epoch,
                merged_fragments=int(turn.merged_fragments),
            ),
            writer=self.writer,
        )

    def _persist_assistant_turn(self, run: Run) -> int:
        turn_id = self.store.append(
            "turns",
            {
                "session_id": run.session_id,
                "turn_seq": self._next_turn_seq(run.session_id),
                "role": "assistant",
                #: BRIEF 788: the words that reach him, from their one owner:
                #: a line-start `SAY:` is control, never kept as said (tags
                #: stay, the history learns its tag habit from them).
                #: BRIEF 792: and the history's own labels at the reply's
                #: head (`history.head_labels`); the console draws this row.
                #: BRIEF 921 RIDER: and its paired emphasis marks, so the
                #: row is what was said (`tts.shape_text` strips them per
                #: clause) and the history does not teach `*Title*`.
                "text": strip_emphasis(words_for_him(
                    run.text, keep_tags=True,
                    head_labels=head_labels(run.session_id))),
                "run_id": run.run_id,
                # Task 20 Part B.5, migration 0010: on a delivering turn this
                # names the proposal being spoken, which is what the writeback
                # drain matches on. None on every ordinary turn.
                "source_proposal_run": run.turn.source_proposal_run,
            },
            writer=self.writer,
        )
        # Task 21 Part B, ruling 3: "a mark that arrives before the turn row
        # exists is held and applied when the row is persisted, never dropped".
        # A barge-in reaches the gateway seconds BEFORE the run terminates and
        # this row is written -- live, that was two cancels 3 s and 6 s early,
        # both lost (B.2) -- so the recorder holds the mark and this is where it
        # lands. Imported here rather than at the module top because
        # `brain.mind_loop` pulls in the mind package and the scheduler, which
        # are this engine's peers and not its dependencies; the module itself
        # imports nothing but the standard library and never raises out.
        from ..mind_loop.speech_outcome import RECORDER

        #: BRIEF 727 (a): A SPOKEN-KIND REPLY THAT ENDED SILENT WITH NOTHING
        #: SENT is `silent` on the row from the instant it exists, before any
        #: await: the history's refresh after a reply (the per-turn seal) read
        #: such a row before the recorder's mark landed (turn 48147's row and
        #: its mark 5 ms apart) and kept a line nobody heard as said. The
        #: recorder writes the same outcome at the terminal; a held mark (a
        #: barge's `cancelled`) is applied over it just below.
        if run.state is RunState.SILENT and not run.seq \
                and filtered_trigger(run.turn.trigger):
            setter = getattr(self.store, "set_speech_outcome", None)
            if callable(setter):
                with contextlib.suppress(Exception):
                    setter(turn_id, outcome="silent", writer=self.writer)
        RECORDER.apply_pending(run.run_id, turn_id, store=self.store)
        self._spend_noticed(run, turn_id)
        return turn_id

    def _spend_noticed(self, run: Run, turn_id: int) -> None:
        """BRIEF 463 (2): A THOUGHT RIDES ONE REPLY. The reply that carried a
        "Just noticed:" line is persisted, so its thought is spent: its key is
        appended to `state.mind.subconscious.carried` (the last
        `NOTICED_CARRIED_MAX`), with this reply's `turns` id and run id. The
        inner life's own pass is not a reply and spends nothing. Never raises:
        a bookkeeping row must not cost the turn."""
        from ..context.blocks import (
            NOTICED_CARRIED_MAX,
            NOTICED_UNSPENDING_TRIGGERS,
            SUBCONSCIOUS_CARRIED_KEY,
        )

        noticed = run.noticed
        if not noticed or run.turn.trigger in NOTICED_UNSPENDING_TRIGGERS:
            return
        try:
            row = self.store.get("state", SUBCONSCIOUS_CARRIED_KEY)
            prior = (row or {}).get("json") if isinstance(row, Mapping) else None
            ids = list((prior or {}).get("ids") or []) if isinstance(prior, Mapping) else []
            key = noticed.get("key", noticed.get("ledger_id"))
            ids = [*[i for i in ids if i != key], key][-NOTICED_CARRIED_MAX:]
            self.store.set("state", SUBCONSCIOUS_CARRIED_KEY, {"json": {
                "ids": ids, "turn_id": int(turn_id), "run_id": run.run_id,
                "session_id": run.session_id, "at": time.time()}}, writer=self.writer)
        except Exception:  # noqa: BLE001 - an instrument is not a turn
            log.debug("the noticed line could not be spent for %s", run.run_id,
                      exc_info=True)

    def _record_name_fixup(
        self, turn: Turn, turn_id: int, *, run_id: str | None
    ) -> None:
        """The microphone's own words, for a turn whose name was rewritten.

        TASK 45. **WHERE THIS GOES, AND WHY THERE IS NO MIGRATION.** The
        `turns` table has no `text_original` column and `docs/contracts/store.md`
        gives it a fixed column list, so keeping the original *on the row*
        means a new column -- and under migration 0002's rule that is a full
        `turns` rebuild, `turns_fts` (an FTS5 external-content index over it)
        dropped, its three triggers recreated and the index refilled, for a
        field 1.7% of turns will ever set. The cheaper place already exists
        and already has three tenants: `ledger`, `source='gateway'`, which is
        this side of the process, exactly as `_record_stripped_cues` (the
        reply's stripped cues), `_record_pacing` and `_record_recall` use it.
        One row per rewritten turn, none for the other 98.3%::

            {"event": "stt_name_fixup", "run_id": ..., "session_id": ...,
             "turn_id": 81421, "text_raw": "Hey Richie, look.",
             "text": "Hey Reachy, look."}

        `turn_id` is the `turns` row's own id, so the original is recoverable
        by a join and not by a timestamp guess, and `select json from ledger
        where source='gateway'` answers "how often is the microphone still
        mishearing it" the same way the cue row answers its question.

        Never raises: a bookkeeping row must not cost the turn the person is
        waiting on.
        """
        raw = getattr(turn, "text_raw", None)
        if not raw:
            return
        try:
            self.store.append(
                "ledger",
                {
                    "source": "gateway",
                    "json": {
                        "event": "stt_name_fixup",
                        "run_id": run_id,
                        "session_id": turn.session_id,
                        "turn_id": turn_id,
                        "text_raw": raw,
                        "text": turn.text,
                    },
                },
                writer=self.writer,
            )
        except Exception:
            log.exception("name fixup was applied but not recorded")

    def _record_stripped_cues(self, run: Run) -> None:
        """The cues this reply carried that never reach the speaker.

        WHERE THIS GOES, and why not on the `runs` row. `docs/contracts/store.md`
        gives `runs` a fixed column list -- `run_id`, `session_id`, `state`,
        `admission_priority`, `gate`, `ttft_ms`, `total_ms`, the three token
        counts, `error` -- and no `json` or `metadata` column
        (`brain/store/schema.sql`). The closest DOCUMENTED place is `ledger`,
        the contract's "every JSONL ledger", whose columns are `source` and
        `json`; `gateway` is the source that means this side of the process.
        One row per run that carried a cue, none for a clean reply:

            {"event": "stripped_cues", "run_id": ..., "session_id": ...,
             "cues": ["SAY:", "[thinking]"]}

        so `select json from ledger where source='gateway'` answers "how often
        is the prompt still emitting these" without a migration. Adding a
        `runs.json` column is the alternative and it is a schema change for a
        record that is not per state transition -- this is per reply.

        The `turns` row keeps the reply VERBATIM but for a line-start `SAY:`
        cue (BRIEF 788: control, never words). What the model said and what
        the speaker hears are different things and the store keeps both.
        """
        _, _, cues = parse_reply(run.text, head=True)
        if not cues:
            return
        self.store.append(
            "ledger",
            {
                "source": "gateway",
                "json": {
                    "event": "stripped_cues",
                    "run_id": run.run_id,
                    "session_id": run.session_id,
                    "cues": cues,
                },
            },
            writer=self.writer,
        )

    def _record_pacing(self, run: Run) -> None:
        """The burst count, and the knobs it ran under, for a paced run.

        WHERE THIS GOES, and why not on the `runs` row -- the same reasoning as
        `_record_stripped_cues`. `docs/contracts/store.md` gives `runs` a fixed
        column list (`run_id`, `session_id`, `state`, `admission_priority`,
        `gate`, `ttft_ms`, `total_ms`, the three token counts, `error`) and no
        `json` column, and task 10 Part D is an experiment that may be turned
        off again; a schema migration for a knob under test is the wrong
        trade. So the burst count goes to `ledger`, `source='gateway'`, one row
        per paced run:

            {"event": "decode_pacing", "run_id": ..., "session_id": ...,
             "mode": "paced", "bursts": 7, "burst_tokens": 40,
             "buffer_s": 6.0, "chars_per_s": 15.0, "wait_s": 4.31,
             "prompt_tokens": ..., "cached_tokens": ..., "completion_tokens": ...}

        `first_clause_hold` (task 11 Part F, extended by this task's addendum
        and by task 12's `bench/12/ttft/ANALYSIS.md`) adds nine fields to that
        row and changes none of them, so a query
        written against task 10's rows still reads task 11's::

            "requests": 2,                    # what `bursts` counts here
            "first_clause_chars": 47,         # the clause, as the cutter cuts
            "first_clause_spoken_chars": 44,  # ... and as the speaker gets it
            "first_clause_tokens": 11,        # request 1's decoded tokens
            "abort_used": true,               # request 1 ended AT the clause
            "request1_max_tokens": 40,        # the ceiling it was issued with
            "continuation_bound_chars": 144,  # ... and what request 2 was allowed
            "continuation_bound_hit": true,   # ... and whether the cut fired
            "reply_spoken_chars": 166,        # ... and what was actually said
            "hold_s": 2.41,                   # decode held for first audio
            "hold_release": "audio_sent",     # audio_sent|cap|no_session|short_clause|at_cut
            "hold_release_mode": "poll",      # poll | event: how it noticed
            "hold_max_s": 4.0,
            "continuation_prompt_tokens": 16087,
            "continuation_sent_ms": 3021,      # task 29: measured, not derived
            "continuation_first_delta_ms": 3628,
            "continuation_first_token_ms": 607

        The three `continuation_*` times are task 29 Part A item 6. The first
        two are milliseconds from `run.started_at` -- the same origin as the
        `runs` row's `ttft_ms` and `total_ms`, so the four read on one
        timeline -- and the third is their difference, the continuation's
        first-token time, on the row because Part B sizes the opening clause's
        floor on its p95 and a p95 should not be a subtraction in every query.
        All three are `None` on a turn that never issued a continuation.

        `first_clause_chars` is the clause itself, RAW -- every character the
        model wrote, tags included. `first_clause_spoken_chars` is the same
        clause through `parse_tags` and the cutter's whitespace strip, which is
        what actually becomes audio, and the floor is compared against THAT
        (results 29). Run `r9823dacd9764` is the reason both are here: 78 and
        15, and the gap was invisible on this row until it had two columns.
        `first_clause_tokens` is request 1's whole decode -- which, with the
        abort on, IS about the clause, and is an ESTIMATE (`len(text) // 3`)
        rather than the tier's own count, because a request cut off at the
        boundary never delivers the usage chunk that carries it.
        `request1_max_tokens` is the ceiling request 1 was issued with, so the
        two together say whether the clause or the ceiling ended it;
        `abort_used` says which mechanism did.

        The same missing usage chunk is why an aborted turn's `prompt_tokens`
        and `cached_tokens` price request 2 only, and why
        `prompt_tokens_per_burst` opens with a 0. That is a real change to what
        this row means under `abort_used: true` and it is stated here rather
        than left to be discovered from a re-prefill that looks half the size
        it was.

        **THREE ZEROS ON A CUT TURN MEAN "NOT MEASURED", NOT "ZERO", and the
        bound makes a second way in.** The usage block is the LAST chunk of a
        stream, so any request this engine disconnects never delivers one --
        already true of an aborted request 1, and now true of a bounded
        continuation as well. On a turn whose bound fired,
        `continuation_prompt_tokens` reads 0 and `prompt_tokens`,
        `cached_tokens` and `completion_tokens` lose request 2's share, so a
        bounded turn is indistinguishable by those columns from a perfect
        prefix-cache hit and must not be read as one. `continuation_bound_hit`
        is the field that says which it was, and it is on this same row for
        exactly that reason: there is no way to measure the tokens of a request
        we hung up on, so the row says so instead of implying a number.

        and the SUMS also land on the `runs` row through its existing token
        columns, so `select ... from runs` still prices the turn and
        `select json from ledger where source='gateway'` says how many
        requests it took. A continuous run writes no row at all, which is what
        makes `bursts is null` the query for "this turn was not paced".
        """
        if run.bursts <= 0:
            return
        extra: dict[str, Any] = {}
        if self.pacing.hold:
            extra = {
                "requests": run.bursts,
                "first_clause_chars": run.first_clause_chars,
                "first_clause_spoken_chars": run.first_clause_spoken_chars,
                "first_clause_tokens": run.first_clause_tokens,
                "abort_used": bool(run.abort_used),
                "request1_max_tokens": run.request1_max_tokens,
                # Task 32: did the speaker have a clause 0 still in hand when
                # request 1 ended, and therefore emit it as `head_end` rather
                # than wait out the hold? The `tts_trace` row's `emit_reason`
                # is the other half; this one is on the decode row so the
                # question is answerable without joining.
                "head_end": bool(run.head_end),
                "hold_s": round(run.hold_s, 3),
                "hold_release": run.hold_reason,
                # WHY the hold ended (`hold_release`) and HOW it noticed
                # (`hold_release_mode`) are different questions; a measurement
                # that compares the two release modes needs the second one on
                # the row to tell its arms apart.
                "hold_release_mode": self.pacing.hold_release,
                "hold_max_s": self.pacing.hold_max_s,
                "continuation_prompt_tokens": (
                    run.burst_prompt_tokens[1] if len(run.burst_prompt_tokens) > 1 else None
                ),
                "continuation_sent_ms": _ms_from(run.started_at, run.continuation_sent_at),
                "continuation_first_delta_ms": _ms_from(
                    run.started_at, run.continuation_first_delta_at
                ),
                "continuation_first_token_ms": _ms_from(
                    run.continuation_sent_at, run.continuation_first_delta_at
                ),
                # The arrival greeting's bound, and the one field on this row
                # that says what request 2 was ALLOWED rather than when it was
                # sent. `None` is "no bound on this turn", which is every turn
                # that is not an arrival greeting; a number is the SPOKEN
                # characters the whole utterance was allowed, so a live read of
                # the next arrival can be asserted in both directions -- the
                # bound was applied, and the reply came in under it -- off one
                # row. Added deliberately: the row's key test is containment,
                # so a field nobody adds on purpose is simply not there.
                "continuation_bound_chars": run.continuation_bound_chars,
                "continuation_bound_hit": run.continuation_bound_hit,
                # BRIEF 680: the reply in one request, and when clause 0's cut
                # was found in it (ms from `run.started_at`, as `ttft_ms`).
                "one_request": bool(run.one_request),
                "first_clause_cut_ms": _ms_from(run.started_at, run.first_clause_cut_at),
                # The RESULT, in the bound's own unit, on every hold turn
                # whether bounded or not -- so the row carries both the cap and
                # what the utterance came to, and the known-good distribution
                # the constants were sized on keeps being measured.
                "reply_spoken_chars": spoken_len(run.text, head=True),
            }
        try:
            self.store.append(
                "ledger",
                {
                    "source": "gateway",
                    "json": {
                        **extra,
                        "event": "decode_pacing",
                        "run_id": run.run_id,
                        "session_id": run.session_id,
                        "mode": self.pacing.mode,
                        "bursts": run.bursts,
                        "burst_tokens": self.pacing.burst_tokens,
                        "first_burst_tokens": self.pacing.first_burst_tokens,
                        # The re-prefill this turn paid, per burst: the sum is
                        # already on the `runs` row and hides the shape (task 10
                        # Part D, "the cache holds, but in blocks").
                        "prompt_tokens_per_burst": list(run.burst_prompt_tokens),
                        "buffer_s": self.pacing.buffer_s,
                        "chars_per_s": self.pacing.chars_per_s,
                        "wait_s": round(run.pacing_wait_s, 3),
                        "prompt_tokens": run.prompt_tokens,
                        "cached_tokens": run.cached_tokens,
                        "completion_tokens": run.completion_tokens,
                    },
                },
                writer=self.writer,
            )
        except Exception:
            log.exception("the decode_pacing ledger row was not stored")

    @staticmethod
    def _held_for_reply(run: Run, state: RunState) -> bool:
        """BRIEF 600: did a reply take this inner-life pass's drive? Its
        gateway call ended `AmbientAborted` or `AmbientHeld` (the error the
        stream's handler put on the run)."""
        if state is not RunState.ERROR or run.turn.trigger != INNER_LIFE_TRIGGER:
            return False
        error = str(run.error or "")
        return error.startswith(("AmbientAborted", "AmbientHeld"))

    def _record_aborted(
        self, run: Run, state: RunState, reason: str, origin: str
    ) -> None:
        """Task 30 Part B.2: one `run_aborted` ledger row per aborted run.

        Results 29 item 7: 193 runs have ended `ABORTED` since 2026-09-06 and
        the store holds no cause for any of them. `runs` has no `reason`
        column -- `_append_run_row` writes the six it has -- and the reason
        string has, until now, gone only to the terminal `run_state` frame and
        the Pi. 55 of the 193 left a `turn_marks` row saying `tts_cancel`,
        which names what happened to the *synthesis* and not why the run died;
        136 left nothing at all.

        So: `why` (the cause, classified from the reason and the origin),
        `reason` (the raw string, kept so the classification can be audited
        rather than believed), the run id, and `streamed` -- 107 of the 193
        had already begun streaming when they died.

        Not on any other terminal: `FINAL`, `SILENT` and `ERROR` all leave
        their own evidence on the `runs` row (`error` included), and a row per
        run for a fact that is already a column would be noise.

        Part B.3's follow-up, and why the snapshot is taken HERE. The first
        live day of `why` produced 143 aborts in 26 minutes, all of them
        `body_abort`/`user`, and three readings fit them equally well -- a
        deliberate barge, the room, or the robot's own voice
        (`brain/turn/heard.py`). `_finalize` calls this **before** it emits the
        terminal `run_state` frame, so the speaking socket has not yet been
        told to stop and `speaking` is still the state the abort landed on.
        The gateway's own barge-in can still have cancelled the audio a moment
        earlier off the speech onset, which is exactly why
        `heard_while_speaking` is recorded at the utterance as well.
        """
        if state is not RunState.ABORTED:
            return
        row = why.build_aborted_row(
            run_id=run.run_id,
            session_id=run.session_id,
            reason=reason,
            origin=origin,
            # `ttft_ms` is set exactly once, with the STREAMING transition
            # (`engine.py`, `_emit_delta`), and `_finalize` never clears it,
            # so it is still the honest answer here. `seq` and the released
            # text are the evidence behind the boolean.
            streamed=run.ttft_ms is not None,
            deltas=run.seq,
            chars=len(run.text or ""),
            ttft_ms=run.ttft_ms,
            total_ms=run.total_ms,
            trigger=run.turn.trigger,
            via=run.turn.via,
            client_msg_id=run.turn.client_msg_id,
            gate=run.gate,
            listening=HEARD.snapshot(run.session_id),
            # TASK 135 PART B: what the Pi's speaker actually played for THIS
            # run, keyed on the run id and never on the session, so an abort
            # whose `speaker_report` has not landed reads `None` instead of
            # the previous reply's figure. The untidy case this exists for --
            # an abort after the audio finished -- should have its report
            # already in hand here, which is the case `speaking_audio_ms` read
            # as 0, and that ordering is why the field survived here when the
            # `turn_marks` half was removed on 2026-10-03 (it was non-null on
            # 0 of 12 rows, the report landing 1.5-2.0 s after the row).
            #
            # **UNMEASURED.** "Should" is the honest word: 0 `run_aborted`
            # rows carry this key, all-time, because no run has aborted since
            # it landed. The ordering is argued from the writers and has not
            # been seen once. The first abort after a drained reply is the
            # measurement; what reached the room on the NORMAL path is read
            # off `body.speaker` instead (`console/mind_views.py`).
            played_ms_pi=PLAYED.peek(run.run_id),
            by_trigger=run.aborted_by_trigger,
            by_run_id=run.aborted_by_run_id,
        )
        why.write_row(self.store, row, writer=self.writer)

    def _append_run_row(self, run: Run, state: RunState) -> None:
        """One `runs` row per state transition (`schema.sql`, `runs`).

        Task 08 Part D.4: "every `runs` row records `prompt_tokens` and
        `cached_tokens` from the gateway's `usage`, so the uncached count per
        turn is a queryable number."

        TASK 54 PART B.1'S TAP, AND IT IS ONE LINE BECAUSE THIS IS THE
        CHOKEPOINT. Every run state transition passes here -- PENDING from
        `_drive`'s first statement, STREAMING at the first token, and the
        terminal from `_finalize` -- so the onset writer learns a run's birth
        and its death from one call site rather than three.

        It binds on PENDING and clears on the terminal, and the binding is
        what keeps a run that was ALREADY streaming when Ryan opened his mouth
        from clearing the busy state in the middle of his sentence.
        `speech_onset` carries that argument in full.
        """
        speech_onset.writer().note_run_state(
            run_id=run.run_id, session_id=run.session_id,
            trigger=run.turn.trigger, state=state)
        #: BRIEF 798b (3): the row is made here and appended on the store's
        #: writer, in its order (`_append_run_row` held his turn 24 times).
        RunEngine._write_off_the_loop(
            self,
            self.store.append,
            "runs",
            {
                "run_id": run.run_id,
                "session_id": run.session_id,
                "state": state.stored,
                "admission_priority": run.priority,
                "gate": run.gate or None,
                "ttft_ms": run.ttft_ms,
                "total_ms": run.total_ms if state.terminal else None,
                "prompt_tokens": run.prompt_tokens,
                "cached_tokens": run.cached_tokens,
                "completion_tokens": run.completion_tokens,
                "error": _run_row_error(run, state),
            },
            writer=self.writer,
        )

    # --------------------------------------------------------------- helpers

    def voice_in_flight(self) -> bool:
        """Read current runs, not historical PENDING ledger rows."""
        for session in self._sessions.values():
            run = session.active
            if (run is not None and not run.finalized
                    and run.turn.trigger in speech_onset.VOICE_TRIGGERS):
                return True
            if session.queued is not None and session.queued.trigger in speech_onset.VOICE_TRIGGERS:
                return True
        return False

    def written_so_far(self, run_id: str) -> str:
        """BRIEF 920 (c): what the model has written on this run so far, while
        it is still some session's active run (`_written`), else "". The inner
        life's pass that its deadline cut keeps the whole lines in it."""
        for session in self._sessions.values():
            run = session.active
            if run is not None and run.run_id == run_id:
                return self._written(run)
        return ""

    def active_run_id(self, session_id: str) -> str | None:
        session = self._sessions.get(session_id)
        if session is None or session.active is None or session.active.finalized:
            return None
        return session.active.run_id

    def queued_run_id(self, session_id: str) -> str | None:
        session = self._sessions.get(session_id)
        return None if session is None else session.queued_run_id

    def sessions(self) -> Iterable[str]:
        return tuple(self._sessions)

    def _spawn(self, coro: Any, name: str) -> asyncio.Task[None]:
        task = asyncio.get_running_loop().create_task(coro, name=name)
        self._background.add(task)
        task.add_done_callback(self._background.discard)
        return task


def _other_reading_of(run: Any) -> str:
    """BRIEF 779: the other listen's reading this run's prompt carries, or "".

    Only on his spoken turn as one utterance: a turn whose text joined
    another's (a merge, a coalesce) is no longer the words either listen
    read, so it carries none.
    """
    turn = getattr(run, "turn", None)
    other = getattr(turn, "other_reading", None)
    if (not other or getattr(turn, "trigger", None) != "voice"
            or getattr(turn, "text_joined", False)
            or getattr(turn, "merged_fragments", 0)):
        return ""
    return str(other)


def note_in_instruction_position(turn: Turn) -> tuple[str, str]:
    """`(user text, system_context)` as the request carries them. BRIEF 398 (1).

    A person's turn is unchanged: his words on the user line, the
    directive (if any) in the system position. A turn whose text is the
    BRAIN'S OWN NOTE (`states.NOTE_TRIGGERS`: the presence wake, the
    remark's "nothing was said to you", the impulse marker, the inner
    life's observation) has that text moved INTO the system position,
    ahead of the turn's own directive, and an empty user line -- so the
    model is never shown an instruction as a line of the conversation it
    may answer or quote (turn 19566 quoted 19564's "Greeting them is not
    this thought's to do"). The user message is never dropped: the tail
    (`## Now`, the room, `## Self`) still fills it, which is the floor the
    engine's template needs (`assembly.build`, "THE EMPTY USER MESSAGE").

    The persisted `turns` row and the `user_message` frame keep the text:
    this is where the MODEL reads it, not what the record says.
    """
    directive = turn.system_context or ""
    if turn.trigger not in NOTE_TRIGGERS:
        return turn.text, directive
    note = (turn.text or "").strip()
    if not note:
        return "", directive
    return "", f"{note}\n\n{directive}" if directive.strip() else note


def _late_tail_of(engine: Any, run: Any) -> str:
    """BRIEF 645 (spec 3, window 1): the run's late-context tail, read ONCE at
    its first build, so every request of the reply carries the same tail
    bytes. Through `getattr`, because `_messages_for` is also called on an
    engine double and a run double that predate 645 (they get "")."""
    held = getattr(run, "late_tail", None)
    if held is None:
        late = getattr(engine, "late_context", None)
        serves = getattr(engine, "_late_serves", None)
        held = (late.tail_for(run) if late is not None and callable(serves)
                and serves(run) else "")
        #: BRIEF 842 (1): his words from the engine-down spell, ahead of it.
        note = _held_note(run)
        if note:
            held = carrying(f"{note}\n\n{held}", views_of(held)) if held else note
        with contextlib.suppress(Exception):
            run.late_tail = held
    return held


def _held_note(run: Any) -> str:
    """BRIEF 842 (1): the words he said while Tier A was down, as one block
    of the late tail, or "". Through `getattr` for run doubles."""
    words = getattr(run, "held_words", ()) or ()
    lines = [f"{label}: {text}" for label, text in words if text]
    return HELD_HEADING + "\n" + "\n".join(lines) if lines else ""


def _speak_any(text: str) -> bool:
    """The terminal hold's verdict for a non-remark turn: every reply may go.

    BRIEF 398. What may NOT go is decided before this is asked, by
    `RunEngine._directive_refused`; this exists because `RemarkHold` with no
    predicate speaks nothing ("no predicate is not a pass").
    """
    return True


class _ClaimHold(RemarkHold):
    """BRIEF 790 (3): his removal ask's hold: a `RemarkHold` that speaks any
    words at its terminal (`_speak_any`), so the engine can drop a claimed
    write before a byte of it is heard."""

    __slots__ = ()

    def __init__(self) -> None:
        super().__init__(speak=_speak_any)


def _directive_hold() -> Any:
    """BRIEF 398: the terminal hold a guarded presence or delivery turn gets."""
    return RemarkHold(speak=_speak_any)


class _SubmitLegs:
    """BRIEF 896: the stopwatch from a run's admission to its first request.

    One monotonic clock (`time.monotonic`, the loop's own in production, and
    readable on the store's writer thread) read at each boundary; the time
    since the last boundary is charged to the leg the run was in, and the run
    then enters the next. The legs therefore partition the span and sum to it
    (`turn_rows.COMMIT_TO_SUBMIT_SPAN_LEGS`). Closed on the loop at the first
    request's hand-off to the store writer; every later boundary (a post-tool
    pass, a retry) is a no-op. The writer's two legs are added by the
    `commit_to_submit` row's own write (`RunEngine._record_submit`)."""

    __slots__ = ("_now", "_leg", "_at", "_t0", "legs")

    def __init__(self, first: str, now: Callable[[], float] = time.monotonic) -> None:
        self._now = now
        self._t0 = self._at = float(now())
        self._leg: str | None = first
        self.legs = dict.fromkeys(turn_rows.COMMIT_TO_SUBMIT_SPAN_LEGS, 0.0)

    def enter(self, leg: str | None) -> float | None:
        """Charge the leg so far and enter `leg`; the boundary's time, or None
        once closed."""
        if self._leg is None:
            return None
        t = float(self._now())
        self.legs[self._leg] = self.legs.get(self._leg, 0.0) + (t - self._at) * 1e3
        self._at, self._leg = t, leg
        return t

    @property
    def now(self) -> Callable[[], float]:
        """BRIEF 905: the clock the boundaries are read on (for the laps)."""
        return self._now

    def add_laps(self, laps: Mapping[str, float]) -> None:
        """BRIEF 905: laps INSIDE a leg (`ahead_laps.split`), beside the span
        legs in the same dict; they overlap the leg, never the span's sum."""
        for key, ms in laps.items():
            self.legs[key] = self.legs.get(key, 0.0) + float(ms)

    def close(self) -> tuple[dict[str, float | None], float, float] | None:
        """The legs (ms) so far, the span's start and the close, both on the
        clock; once, None after."""
        if self._leg is None:
            return None
        self.enter(None)
        return dict(self.legs), self._t0, self._at


def _enter_leg(run: Any, leg: str) -> float | None:
    """BRIEF 896: the run enters `leg` of its admission-to-request span. A
    module function, not a method, so an engine double that drives
    `_messages_for` through the class needs nothing; never raises. BRIEF
    905: the boundary's time on the stopwatch's clock, or None (no
    stopwatch, or one already closed)."""
    legs = getattr(run, "submit_legs", None)
    if legs is not None:
        with contextlib.suppress(Exception):
            t = legs.enter(leg)
            return t if isinstance(t, float) else None
    return None


def _ms_from(start: float | None, end: float | None) -> int | None:
    """`end - start` in whole milliseconds, or `None` if either never happened.

    Task 29 Part A item 6. A turn that ended before its continuation has no
    continuation time, and 0 would read as "instant" in exactly the query that
    is about to take a p95 of it, so it is `None`.
    """
    if start is None or end is None:
        return None
    return int(round((end - start) * 1000))


def _add(total: int | None, delta: int | None) -> int | None:
    """Sum a burst's usage onto the run's. `None` plus a number is the number."""
    if delta is None:
        return total
    return delta if total is None else total + delta


def _placeholder_for(tool: Any) -> str:
    """The line the robot says before `tool` runs, or `""`.

    `Tool.spoken_placeholder` is the whole rule (task 12, closing addition 3):
    a tool is announced when its `expected_s` is over `SLOW_TOOL_S` or it
    declares a line, and the line is its own or the neutral backstop. Read
    through `getattr` because the registry is a protocol here, not a class:
    a stub `Tool`-alike from an older tree, or a test double, has neither
    attribute and gets silence, which is what it had before this rule existed.
    """
    if tool is None:
        return ""
    spoken = getattr(tool, "spoken_placeholder", None)
    if isinstance(spoken, str):
        return spoken.strip()
    return str(getattr(tool, "placeholder", "") or "").strip()


def _tool_call_id(call: Any, iteration: int, index: int) -> str:
    """`tool.id or f"call_{i}"` (`cortex_resident.py:170`), made unique per turn.

    The comment there is "empty ids collide", and it is right for one
    iteration; across a turn's iterations `call_0` would collide with the
    previous round's `call_0` as well, so the iteration is in the fallback.
    """
    return call.id or f"call_{iteration}_{index}"


def _bad_arguments(arguments_json: str) -> str | None:
    """The parse error when a call's `arguments` are not a JSON object, else None.

    `brain.tools.parse_arguments` is the one parser -- the registry's `execute`
    calls it too -- so the loop and the registry can never disagree about what
    is malformed.
    """
    _arguments, bad = parse_arguments(arguments_json)
    return bad


def _safe_arguments(arguments_json: str) -> str:
    """Arguments that a provider will accept back: the original, or `{}`.

    An assistant message whose `tool_calls[].function.arguments` will not parse
    is rejected by vLLM with HTTP 400 and takes the whole run with it, so a
    truncated call is carried as an empty object and the `tool` message beside
    it says what happened. `_assistant_tool_message`.
    """
    return arguments_json if _bad_arguments(arguments_json) is None else "{}"


def _args_preview(arguments_json: str, limit: int = 80) -> str:
    """`engine.py:1697-1706`: a one-line `k=v` preview, cut at 80 plus an ellipsis."""
    try:
        args = json.loads(arguments_json or "{}")
    except ValueError:
        args = None
    if isinstance(args, dict):
        text = " ".join(f"{k}={v!r}" for k, v in args.items())
    else:
        text = (arguments_json or "").replace("\n", " ")
    return text if len(text) <= limit else text[:limit] + "…"
