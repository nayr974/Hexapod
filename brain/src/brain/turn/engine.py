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
import json
import logging
from collections.abc import Callable, Iterable
from typing import Any

from ..body import frames
from ..context.emotion_tags import parse_reply
from ..gateway import (
    GatewayError,
    ReasoningDelta,
    TextDelta,
    ToolCallDelta,
    TurnRequest,
    UsageDelta,
)
from .clock import Clock, LoopClock
from .gate import AdmitEveryTurn, Gate, GateDecision
from .states import Admission, RunState
from .turns import Run, Turn, new_run_id

log = logging.getLogger(__name__)

#: `engine.py:41`, verbatim: a queued turn older than this is not coalesced
#: into and is dropped rather than promoted.
QUEUE_AGE_CAP_S = 30.0
#: `engine.py:42`. The rules mark the value "re-derive" (it mirrors a Pi
#: constant that is being dropped); the rule -- texts joined with " / " and
#: capped -- is verbatim.
COALESCE_MAX_CHARS = 800
COALESCE_JOIN = " / "
#: REWRITE-PLAN 6.1 as corrected: 120 s **since the last provider event**.
STALL_TIMEOUT_S = 120.0
#: A spoken turn is not a nightly job; this is the interactive budget.
DEFAULT_MAX_TOKENS = 512

#: `docs/contracts/store.md`: the `writer` on every row this module writes.
WRITER = "brain.turn"

Broadcast = Callable[[str, dict[str, Any]], None]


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
    task: asyncio.Task[None] | None = None
    stream: Any = None
    turn_seq: int = 0


class RunEngine:
    """The turn state machine. One instance per brain process."""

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
        deadline_s: float | None = None,
        stall_timeout_s: float = STALL_TIMEOUT_S,
        queue_age_cap_s: float = QUEUE_AGE_CAP_S,
        coalesce_max_chars: int = COALESCE_MAX_CHARS,
        writer: str = WRITER,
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
        self.deadline_s = deadline_s
        self.stall_timeout_s = stall_timeout_s
        self.queue_age_cap_s = queue_age_cap_s
        self.coalesce_max_chars = coalesce_max_chars
        self.writer = writer
        self._sessions: dict[str, _Session] = {}
        self._admit = asyncio.Lock()
        self._watchdogs: dict[str, Any] = {}
        self._background: set[asyncio.Task[None]] = set()
        self._closed = False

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
        for session_id in list(self._sessions):
            await self.abort(session_id, reason="shutdown")
        tasks = [s.task for s in self._sessions.values() if s.task is not None]
        tasks += list(self._background)
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

    async def drain(self) -> None:
        """Let every task this engine started reach its next await.

        Tests call it after `ManualClock.advance`; nothing in the running
        brain needs it, because the socket's own receive loop yields.
        """
        for _ in range(8):
            await asyncio.sleep(0)

    # ---------------------------------------------------------------- submit

    async def submit(self, turn: Turn) -> tuple[str | None, Admission]:
        """Admit, queue, coalesce or drop one turn. Returns (run_id, admission).

        The gate runs first and fails open (`engine.py:480-482`, "every gate
        fails OPEN (respond) on any exception"). A dropped turn is acked
        immediately with a null run id and nothing else happens to it.
        """
        decision = self._gate_decision(turn)
        if not decision.admit:
            # Contract 4.1 and invariant 1: the null-run ack is the only frame.
            self._emit_raw(
                turn.session_id, frames.user_message_ack(turn.client_msg_id, None)
            )
            return None, Admission.DROPPED

        async with self._admit:
            session = self._session(turn.session_id)
            if session.active is None:
                run = self._start_run(session, turn, decision)
                session.task = self._spawn(self._drive(session, run), f"drive:{run.run_id}")
                return run.run_id, Admission.RUN_NOW

            if turn.priority < 100:
                # `engine.py:748`: a low-priority turn colliding with an active
                # run is dropped, never queued. `chat.send` is 100, so the body
                # never sees this.
                return None, Admission.BUSY

            if session.queued is None:
                turn.enqueued_at = self.clock.now()
                session.queued = turn
                session.queued_run_id = new_run_id()
                return session.queued_run_id, Admission.QUEUED

            age = self.clock.now() - session.queued.enqueued_at
            if age <= self.queue_age_cap_s:
                session.queued = self._coalesce(session.queued, turn)
                return session.queued_run_id, Admission.COALESCED

            # The slot holds a turn the user has long since talked past. It is
            # dropped by the age cap here rather than at promotion, so the new
            # turn is not made to wait behind it; the terminal frame is the
            # same one promotion would have sent (`engine.py:1521-1531`).
            self._drop_by_age_cap(session)
            turn.enqueued_at = self.clock.now()
            session.queued = turn
            session.queued_run_id = new_run_id()
            return session.queued_run_id, Admission.QUEUED

    def _gate_decision(self, turn: Turn) -> GateDecision:
        try:
            return self.gate.decide(turn)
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
        queued.client_msg_id = incoming.client_msg_id
        queued.speaker = incoming.speaker or queued.speaker
        queued.speaker_epoch = incoming.speaker_epoch or queued.speaker_epoch
        queued.supersedes_run_id = incoming.supersedes_run_id or queued.supersedes_run_id
        if incoming.system_context:
            # "COMBINE directives, never replace" (`engine.py:392-397`).
            queued.system_context = (
                f"{queued.system_context}\n{incoming.system_context}"
                if queued.system_context
                else incoming.system_context
            )
        return queued

    def _drop_by_age_cap(self, session: _Session) -> None:
        """The age-cap terminal: a `runs` pair and one `run_state` frame.

        `engine.py:1525-1532`: "dropped queued turn gets `start_run` +
        `end_run(ABORTED)` + `run_state aborted, reason queue-age-cap`". No
        ack was ever sent for it (contract ambiguity 2 and 10): this frame is
        the first and only one carrying that run id.
        """
        turn, run_id = session.queued, session.queued_run_id
        session.queued = None
        session.queued_run_id = None
        if turn is None or run_id is None:
            return
        for state in (RunState.PENDING, RunState.ABORTED):
            self.store.append(
                "runs",
                {
                    "run_id": run_id,
                    "session_id": session.session_id,
                    "state": state.stored,
                    "admission_priority": turn.priority,
                    "gate": "queue-age-cap" if state is RunState.ABORTED else None,
                },
                writer=self.writer,
            )
        self._emit_raw(
            session.session_id,
            frames.run_state(run_id, RunState.ABORTED.wire, "queue-age-cap"),
        )

    def _start_run(self, session: _Session, turn: Turn, decision: GateDecision) -> Run:
        run = Run(
            run_id=new_run_id(),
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
        self, session_id: str, run_id: str | None = None, reason: str = "user"
    ) -> bool:
        """`chat.abort`. Authoritative, idempotent, and the only reply is the
        terminal `run_state` of the run it ended.

        Order, `engine.py:1367-1383`: bump the generation, close the provider
        stream, cancel the consumer, finalize `ABORTED`, promote the queued
        turn. A run id that is not this session's active, non-terminal run
        does nothing and sends nothing (contract 3.2, ambiguity 3: an abort
        naming a *queued* run is a silent no-op and that turn still runs).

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
        session.generation += 1
        task = session.task
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        stream = session.stream
        if stream is not None:
            with contextlib.suppress(Exception):
                await stream.aclose()
        await self._finalize(session, run, RunState.ABORTED, reason)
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
        """
        text = (turn.text or "").strip()
        if not text:
            return None
        try:
            return self.store.append(
                "turns",
                {
                    "session_id": turn.session_id,
                    "turn_seq": self._next_turn_seq(turn.session_id),
                    "role": "user",
                    "text": text,
                    "speaker": turn.speaker,
                    "source": "overheard",
                },
                writer=self.writer,
            )
        except Exception:
            log.exception("overheard row was not stored")
            return None

    def bind_speaker(
        self,
        session_id: str,
        speaker: str,
        label: str,
        *,
        confidence: float = 1.0,
        bound_by: str = "robot",
    ) -> dict[str, Any]:
        """`chat.bind`: persist the vote, then broadcast `speaker_relabel`.

        Contract 3.4 and 4.10 (`engine.py:1534-1558`). `seq_floor` is "first
        store seq this binding applies to", so it is the next turn sequence
        this session will write.
        """
        self.store.set(
            "speaker_bindings",
            speaker,
            {"name": label, "confidence": float(confidence), "bound_by": bound_by},
            writer=self.writer,
        )
        seq_floor = self._next_turn_seq(session_id)
        frame = frames.speaker_relabel(speaker, label, seq_floor)
        self._emit_raw(session_id, frame)
        return frame

    def label_for(self, speaker: str | None) -> str | None:
        """The bound name for a diarizer tag, else the tag, else None.

        Contract 4.2's `label` column (`engine.py:981`, `session.py:305-308`).
        """
        if not speaker:
            return None
        try:
            row = self.store.get("speaker_bindings", speaker)
        except Exception:
            return speaker
        if row and row.get("name"):
            return str(row["name"])
        return speaker

    # ------------------------------------------------------------- the drive

    async def _drive(self, session: _Session, run: Run) -> None:
        """Persist, ack, stream, finalize -- in that order (`engine.py:966-1137`).

        A crash anywhere here would otherwise wedge the session's active slot
        for good, so the whole body is guarded and ends in `ERROR` with reason
        `drive-crash` (the S1 done-callback of `engine.py:811-827`, folded into
        the coroutine because there is no fire-and-forget consumer here).
        """
        try:
            self._append_run_row(run, RunState.PENDING)
            run.user_seq = self._persist_user_turn(run)
            # The ack is pre-delta and synchronous (`engine.py:1028-1030`).
            self._emit(session, run, frames.user_message_ack(run.turn.client_msg_id, run.run_id))
            if run.turn.text:
                self._emit(
                    session,
                    run,
                    frames.user_message(
                        run_id=run.run_id,
                        text=run.turn.text,
                        speaker=run.turn.speaker,
                        label=self.label_for(run.turn.speaker),
                        seq=run.user_seq,
                        via=run.turn.via,
                        trigger=run.turn.trigger,
                        client_msg_id=run.turn.client_msg_id,
                    ),
                )
            state, reason = await self._stream(session, run)
            await self._finalize(session, run, state, reason)
        except asyncio.CancelledError:
            # `abort` cancelled us; it owns the terminal frame.
            raise
        except Exception as exc:  # noqa: BLE001 - a crash must still terminate the run
            log.exception("run %s crashed in the drive path", run.run_id)
            run.error = f"{type(exc).__name__}: {exc}"
            await self._finalize(session, run, RunState.ERROR, "drive-crash")

    async def _stream(self, session: _Session, run: Run) -> tuple[RunState, str]:
        """Consume the gateway stream; return the terminal this run earned."""
        request = self._request_for(run)
        stream = self.gateway.stream_turn(request)
        session.stream = stream
        self._arm_watchdog(session, run)
        try:
            async for delta in stream:
                self._arm_watchdog(session, run)  # inactivity timer, 6.1 as corrected
                if isinstance(delta, TextDelta):
                    if not delta.text:
                        continue
                    if run.ttft_ms is None:
                        run.ttft_ms = int((self.clock.now() - run.started_at) * 1000)
                        run.state = RunState.STREAMING
                        self._append_run_row(run, RunState.STREAMING)
                    run.text += delta.text
                    self._emit_delta(session, run, delta.text)
                elif isinstance(delta, ToolCallDelta):
                    # No tool loop in this slice; the frame is still the
                    # contract's (4.4) so the body sees what the model asked for.
                    preview = _args_preview(delta.arguments_json)
                    self._emit(session, run, frames.tool_call(run.run_id, delta.name, preview))
                elif isinstance(delta, UsageDelta):
                    run.prompt_tokens = delta.prompt_tokens
                    run.cached_tokens = delta.cached_tokens
                    run.completion_tokens = delta.completion_tokens
                elif isinstance(delta, ReasoningDelta):
                    # Reasoning never reaches the robot socket or TTS
                    # (`docs/rules/brain-core.md`, "Web-only frames").
                    continue
        except GatewayError as exc:
            # "No error is ever raised as a bare exception to the turn
            # engine's emit path" (model-gateway contract, Errors).
            run.error = f"{type(exc).__name__}: {exc}"
            return RunState.ERROR, str(exc)
        finally:
            self._disarm_watchdog(run)
            session.stream = None
        if run.seq == 0:
            # Invariant 4: "A `silent` run has zero deltas." Defined on the
            # delta count, not on the text, so the invariant holds by
            # construction: a run that emitted anything can never end SILENT.
            # `engine.py:1292-1301` tests the same thing ("`seq == 0` and
            # still classifying"); the structural-silence classifier that
            # supplies the rest of that test is a later slice.
            return RunState.SILENT, ""
        return RunState.FINAL, ""

    def _request_for(self, run: Run) -> TurnRequest:
        if self.assembler is not None:
            built = self.assembler.build(run.turn.text, speaker=run.turn.speaker)
            messages = list(built.messages)
        else:
            messages = [{"role": "user", "content": run.turn.text}]
        if run.turn.system_context:
            # Contract 3.1: model-visible per-turn directive, never persisted.
            messages = [*messages, {"role": "system", "content": run.turn.system_context}]
        return TurnRequest(
            tier=self.tier,
            priority=self.priority,
            deadline_s=self.deadline_s,
            messages=messages,
            max_tokens=self.max_tokens,
            tags={"consumer": "turn", "run_id": run.run_id, "session": run.session_id},
        )

    # -------------------------------------------------------------- finalize

    async def _finalize(
        self, session: _Session, run: Run, state: RunState, reason: str
    ) -> None:
        """The single terminal chokepoint. Idempotent; exactly one frame.

        `engine.py:1430-1508` order: set the terminal state, persist the
        assistant row, close the `runs` row, free the slot, emit the terminal
        frame, promote the queued turn.
        """
        if run.finalized:
            return
        run.finalized = True
        run.state = state
        run.reason = reason
        run.total_ms = int((self.clock.now() - run.started_at) * 1000)
        self._disarm_watchdog(run)
        if state is not RunState.ABORTED or reason != "superseded-merge":
            # `engine.py:1471-1477`: a superseded-merge abort writes no
            # assistant row -- "its half-reply stub is noise".
            self._persist_assistant_turn(run)
            self._record_stripped_cues(run)
        self._append_run_row(run, state)
        if session.active is run:
            session.active = None
            session.stream = None
            session.task = None
        self._emit(session, run, frames.run_state(run.run_id, state.wire, reason), terminal=True)
        await self._promote(session)

    async def _promote(self, session: _Session) -> None:
        """Start the queued turn, or drop it if the age cap passed.

        Under the same admission lock `submit` uses, so the slot is never
        seen empty between a run's terminal and its successor's start
        (`engine.py:14-15`, "mutated only under a short admission lock").
        """
        if session.queued is None or self._closed:
            return
        async with self._admit:
            self._promote_locked(session)

    def _promote_locked(self, session: _Session) -> None:
        if session.queued is None:
            return
        if self.clock.now() - session.queued.enqueued_at > self.queue_age_cap_s:
            self._drop_by_age_cap(session)
            return
        turn, run_id = session.queued, session.queued_run_id
        session.queued = None
        session.queued_run_id = None
        run = self._start_run(session, turn, GateDecision.admitted("queued"))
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

    def _persist_user_turn(self, run: Run) -> int:
        """The user row, before the ack (`engine.py:1002`)."""
        seq = self._next_turn_seq(run.session_id)
        self.store.append(
            "turns",
            {
                "session_id": run.session_id,
                "turn_seq": seq,
                "role": "user",
                "text": run.turn.text,
                "speaker": run.turn.speaker,
                "speaker_epoch": run.turn.speaker_epoch,
                "source": run.turn.via if run.turn.via in ("voice", "web") else None,
                "run_id": run.run_id,
            },
            writer=self.writer,
        )
        return seq

    def _persist_assistant_turn(self, run: Run) -> None:
        self.store.append(
            "turns",
            {
                "session_id": run.session_id,
                "turn_seq": self._next_turn_seq(run.session_id),
                "role": "assistant",
                "text": run.text,
                "run_id": run.run_id,
            },
            writer=self.writer,
        )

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

        The `turns` row keeps the reply VERBATIM. What the model said and what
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

    def _append_run_row(self, run: Run, state: RunState) -> None:
        """One `runs` row per state transition (`schema.sql`, `runs`).

        Task 08 Part D.4: "every `runs` row records `prompt_tokens` and
        `cached_tokens` from the gateway's `usage`, so the uncached count per
        turn is a queryable number."
        """
        self.store.append(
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
                "error": run.error if state is RunState.ERROR else None,
            },
            writer=self.writer,
        )

    # --------------------------------------------------------------- helpers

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
