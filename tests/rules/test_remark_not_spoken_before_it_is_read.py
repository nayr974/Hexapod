"""TASK 219 STEP 2: nothing from a remark run reaches the speaker until the
reply has been read -- and then only within the frame's own bound.

**THE LIVE DEFECT, MEASURED ON TURN 9661** (gx10-1, 2026-10-17 19:20:49.048Z,
run `r7eaa9651b420`, `l4_words` ledger row 2056088). The reply was 1,085
characters of first-person deliberation -- the robot weighing a numbered menu
of rungs, naming the note it had been handed as "a hash identifier, not a real
question", and narrating its own mood. `tts_trace` t0 was 19:20:36.138Z; the
run's terminal existed at t0+12,910 ms and `parse_words` classified the reply at
t0+13,001 ms, while clause audio had been REQUESTED at t0+0.107, 3,122, 9,979
and 12,400 ms. So four of fourteen clauses were handed to TTS before the
terminal existed and three had finished playing: the first clause's audio was
asked for **12.91 s before the reply could be classified**. The robot said its
deliberation out loud, which is the complaint.

The mechanism was not a missing length gate -- there has never been one on the
delta path. It was the HEAD-HOLD's own release rule: `SilenceHold` holds while
the lead-stripped head is still a possible `STAY_SILENT` and releases at the
first character that is not, which for a deliberation is its first character.
`gates.RemarkHold` extends that hold to the terminal for a remark run, and
`l4.remark_verdict` decides there what may be spoken.

**WHAT MAKES EACH ARM FAIL** is stated in each test's own docstring, because a
green from an arm whose failure mode nobody read is not evidence.

**THE ORDERING IS ASSERTED, NOT THE OUTCOME.** `_WatchedGateway` records, at
every point in the stream, how many `assistant_delta` frames had already
reached the sink. Classification can only happen after the stream is exhausted
(`_terminal_for` -> `_flush_hold`), so a non-zero count at the last yield IS
"spoken before it was read" and a zero count is its negation. Counting the
frames at the end alone would pass for a run that spoke and then went quiet.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.gateway import TextDelta, ToolCallDelta
from brain.social import l4
from brain.social import rows as social_rows
from brain.social import submit as submit_mod
from brain.store import Store
from brain.turn import RunEngine, RunState, Turn
from brain.turn.gates import RemarkHold, SilenceHold
from brain.turn.states import SOCIAL_TRIGGER

#: `asyncio_mode = "strict"` (pyproject): every async test carries its own
#: mark, and a file-wide `pytestmark` would put it on the SYNC tests too and
#: warn on each one.
_async = pytest.mark.asyncio

SESSION = "reachy"

#: **THE 19:20 SHAPE, IN CLAUSES, AT THE MEASURED LENGTH.** Multi-sentence
#: first-person deliberation that NAMES A RUNG IN PROSE and carries no anchored
#: `INSTEAD: <n>` line and no sentinel -- which is exactly why `parse_words`
#: read the live reply as `words`. Padded to the row's own `note_chars` of
#: 1,085 so the arm is driven at the length that was measured and not at a
#: convenient one. The robot's actual sentences are NOT reproduced here: the
#: live text is his and this file carries its SHAPE and its LENGTH.
_DELIBERATION_CLAUSES = (
    "Looking at the note I have been handed, it is a hash identifier and not a "
    "real question. ",
    "There is no topic in it, no why, just an id. ",
    "I cannot fabricate a curiosity out of a bare id and pretend it was mine. ",
    "So what is actually open to me here. ",
    "The 3 is too much for this moment, it would read as a performance. ",
    "A glance, the 0, fits what I actually have. ",
    "I will take the glance. ",
)
#: ONE module-level assignment of `_DELIBERATION`, because
#: `test_row_shapes.py::test_no_module_level_constant_is_assigned_twice` scans the
#: whole tracked tree for a constant written more than once -- the first cut of this
#: file built it in five successive assignments and that tree-wide checker was in no
#: per-file "affected" list, so only the receipt found it.
_DELIBERATION_TAIL = (
    "And the rest of the weighing ran on in the "
    "same voice, sentence after sentence, which is "
    + "the part that was audible. " * 3
)
_DELIBERATION_HEAD = "".join(_DELIBERATION_CLAUSES) + _DELIBERATION_TAIL
#: Padded to the measured 1,085 with whole words, so the fixture's length IS
#: the row's `note_chars` and a reader can check it against ledger 2056088.
_DELIBERATION = _DELIBERATION_HEAD + "x" * (1085 - len(_DELIBERATION_HEAD))
assert len(_DELIBERATION) == 1085, len(_DELIBERATION)
assert len(_DELIBERATION.strip()) == 1085

#: The same reply as a clause script: the seven sentences above and then the
#: tail that carries it to the measured 1,085. Named once, because every arm
#: that needs a REFUSED reply needs this exact length.
_OVERLONG_CLAUSES = _DELIBERATION_CLAUSES + (
    _DELIBERATION[len("".join(_DELIBERATION_CLAUSES)):],)
assert "".join(_OVERLONG_CLAUSES) == _DELIBERATION

#: A remark the robot HAS said well: inside the bound, two sentences, the shape
#: the frame asks for. 119 characters -- the live median is 89 and p95 is 188.
_GOOD = ("That tap in the kitchen is still dripping. I keep meaning to say so "
         "and then the moment goes past me again.")
assert len(_GOOD) <= l4.REMARK_SPOKEN_MAX_CHARS

_GOOD_CLAUSES = ("That tap in the kitchen is still dripping. ",
                 "I keep meaning to say so ",
                 "and then the moment goes past me again.")
assert "".join(_GOOD_CLAUSES) == _GOOD


# ---------------------------------------------------------------- the doubles


class _Sink:
    """Every broadcast frame in order -- the Pi's end of the wire.

    `assistant_delta` IS the speaker: contract 4.3, and `engine._emit_delta` is
    the only thing that writes one (`turn/engine.py`, the `TextDelta` branch of
    `_consume` and `_flush_hold`). A test that asserted on `run.text` instead
    would be asserting on the LOG and would have passed before 219.
    """

    def __init__(self) -> None:
        self.frames: list[dict[str, Any]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append(dict(frame))

    def of(self, kind: str) -> list[dict]:
        return [f for f in self.frames if f.get("type") == kind]

    def spoken(self) -> str:
        return "".join(f["text"] for f in self.of("assistant_delta"))


class _WatchedGateway:
    """The reply in clauses, with the speaker watched at every step.

    `seen[i]` is the number of `assistant_delta` frames the sink held just
    before clause `i` went out, and `seen[-1]` is the number at the moment the
    stream closed -- which is the last instant at which the run's terminal, and
    therefore `parse_words`, cannot yet exist.
    """

    def __init__(self, clauses, sink: _Sink, *, tool_after: int | None = None) -> None:
        self.clauses = list(clauses)
        self.sink = sink
        self.tool_after = tool_after
        self.seen: list[int] = []
        self.requests: list[Any] = []

    def stream_turn(self, request):
        self.requests.append(request)
        return self._run()

    async def _run(self):
        for i, clause in enumerate(self.clauses):
            self.seen.append(len(self.sink.of("assistant_delta")))
            yield TextDelta(text=clause)
            if self.tool_after is not None and i == self.tool_after:
                # The 19:20 run made a tool call BETWEEN its two
                # `turn_request`s. `_consume`'s ToolCallDelta branch flushes
                # the ordinary head-hold on purpose; this is the door 219
                # closes for a remark.
                yield ToolCallDelta(id="t1", name="camera", arguments_json="{}")
        self.seen.append(len(self.sink.of("assistant_delta")))

    async def aclose(self) -> None:
        pass


class _PerRequestGateway:
    """One script per request, so a REAL tool loop runs: request 1 asks for the
    tool, request 2 continues after its result.

    The watcher is the same as `_WatchedGateway`'s and for the same reason: the
    tool loop's `_terminal_for` runs between the two requests, so "nothing on
    the wire while a stream is open" has to be true of BOTH of them.
    """

    def __init__(self, scripts, sink: _Sink) -> None:
        self.scripts = [list(s) for s in scripts]
        self.sink = sink
        self.seen: list[int] = []
        self.requests: list[Any] = []

    def stream_turn(self, request):
        script = self.scripts[min(len(self.requests), len(self.scripts) - 1)]
        self.requests.append(request)
        return self._run(script)

    async def _run(self, script):
        for item in script:
            self.seen.append(len(self.sink.of("assistant_delta")))
            yield item
        self.seen.append(len(self.sink.of("assistant_delta")))

    async def aclose(self) -> None:
        pass


def _camera_registry(seen: list | None = None):
    """A real `ToolRegistry`, so `run.tool_specs` is non-empty and the loop
    actually goes round. `family="camera"` is an ANNOUNCED family
    (`expected_s > SLOW_TOOL_S`), which is what arms the dead-air placeholder
    -- the second thing that speaks from inside the loop."""
    from brain.tools import ToolRegistry
    from brain.tools.registry import Tool

    async def look(arguments, context):
        (seen if seen is not None else []).append(arguments)
        return {"seen": "a wall"}

    return ToolRegistry([Tool(name="look", description="look at something.",
                              parameters={"type": "object", "properties": {}},
                              executor=look, family="camera",
                              #: OVER `SLOW_TOOL_S` (1.0), so `Tool.announced`
                              #: is true and the DEAD-AIR PLACEHOLDER arms.
                              #: Without this the placeholder half of this arm
                              #: cannot fail -- `_placeholder_for` returns ""
                              #: for a tool that declares neither, and a
                              #: reverse-apply of `_speak_placeholder`'s guard
                              #: stayed GREEN until this line was added.
                              expected_s=2.0,
                              #: `read_only=True` because a remark turn IS
                              #: read-only (`submit.remark_turn`, task 177's
                              #: wall): without it the registry refuses the
                              #: tool and the loop goes round on a REFUSAL
                              #: rather than on a result. The live `camera`
                              #: the 19:20 run called is read-only too.
                              read_only=True)])


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _engine(store, gateway, sink, *, remark: bool = True) -> RunEngine:
    """The real `RunEngine`, wired as `app.py` wires it.

    `remark=False` is the PRE-219 WIRING and not a mutant: before this step
    there was no `remark_silence` argument at all, so `_hold_for` fell back to
    `self.silence` for every trigger -- which is the path the reverse-apply arm
    below drives.
    """
    return RunEngine(
        store=store,
        gateway=gateway,
        broadcast=sink,
        silence=SilenceHold,
        remark_silence=(lambda: RemarkHold(speak=l4.speakable)) if remark else None,
        merge_window_s=0.0,
    )


async def _drive_remark(engine: RunEngine) -> str:
    """One remark, through E2's own turn builder and never a hand-built Turn."""
    run_id, _admission = await engine.submit(
        submit_mod.remark_turn(session_id=SESSION, agenda_id="loom:-:x",
                               system_context=l4.WORDS_FRAME))
    await engine.settle()
    return run_id


def _assistant_text(store, run_id: str) -> str:
    rows = store.query("turns", where={"run_id": run_id, "role": "assistant"},
                       order="id desc", limit=1)
    return str((rows[0] if rows else {}).get("text") or "")


# ============================================================ the three arms


@_async
async def test_an_overlong_remark_reaches_the_speaker_not_at_all(store):
    """ARM 1. The 19:20 deliberation, driven whole: ZERO clauses to the speaker.

    **FAILS IF** a single `assistant_delta` frame is broadcast for this run --
    which is what the live engine did fourteen times, four of them before the
    terminal existed. It also fails if the hold swallowed the reply from the
    RECORD as well: `l4.words` reads the assistant row through
    `deliver.await_terminal` and cannot write `note_chars` on a row it cannot
    see, so the last assertion is what stops this fix from blinding step 2's
    own census.
    """
    sink = _Sink()
    gateway = _WatchedGateway(_OVERLONG_CLAUSES, sink)
    engine = _engine(store, gateway, sink)

    run_id = await _drive_remark(engine)

    assert sink.of("assistant_delta") == [], (
        "the deliberation reached the speaker; 219 step 2 is not in force")
    assert sink.spoken() == ""
    assert gateway.seen == [0] * (len(gateway.clauses) + 1), (
        "a clause was on the wire while the stream was still open, i.e. before "
        "the reply could be classified")
    # The record, which is NOT the wire. `l4.words` measures `note_chars` here.
    assert _assistant_text(store, run_id) == _DELIBERATION


@_async
async def test_a_remark_inside_the_bound_is_spoken_but_not_before_it_is_read(store):
    """ARM 2. The ORDERING, not the outcome: one release, and it is after the
    stream closed.

    **FAILS IF** `seen[-1]` is non-zero -- a clause reached the speaker while
    the stream was open, so before the terminal and before `parse_words`. It
    ALSO fails if the words never arrive (`spoken() == _GOOD`), which is the
    mirror: a hold that withholds a good remark has broken the robot's voice
    rather than fixed it. The two assertions together are why this arm cannot
    pass by doing nothing OR by refusing everything.

    The single frame is the signature of the mechanism: the whole reply leaves
    as ONE release from `flush`, not as three streamed clauses.
    """
    sink = _Sink()
    gateway = _WatchedGateway(_GOOD_CLAUSES, sink)
    engine = _engine(store, gateway, sink)

    await _drive_remark(engine)

    assert gateway.seen == [0, 0, 0, 0], (
        f"the remark was spoken before it was read: {gateway.seen}")
    assert sink.spoken() == _GOOD, "a remark inside the bound must still be said"
    assert len(sink.of("assistant_delta")) == 1, (
        "the classified words are released as one act, not clause by clause")


@_async
async def test_a_tool_call_inside_a_remark_does_not_flush_the_hold(store):
    """ARM 2b. **THE REAL TOOL LOOP**, which is the door the 19:20 run used.

    That run made a tool call between its two `turn_request`s. THREE things
    inside `_tool_loop` can put text on the wire and all three are closed here:

    * `_consume`'s ToolCallDelta branch flushes the head as speech on purpose;
    * `_terminal_for` runs at the END OF EVERY ITERATION -- `_tool_loop` calls
      `_stream_once` in a while loop -- so its own `_flush_hold` is a second
      door onto the same wire;
    * `_speak_placeholder` emits the dead-air line through `_emit_delta`, and
      its guard is `run.seq`, which is 0 for a remark exactly because the hold
      has released nothing.

    **FAILS IF** any of the three is reopened: `spoken()` becomes non-empty and
    `seen` climbs. The first version of this arm drove a `ToolCallDelta` with no
    registry, so `run.tool_specs` was empty, the call was DROPPED with a
    warning, the loop never went round, and `_terminal_for` never ran twice --
    the arm passed while two of the three doors were still open. A tool arm
    whose tool never executes is a green that means nothing.
    """
    executed: list[Any] = []
    sink = _Sink()
    head = _OVERLONG_CLAUSES[:3]
    tail = _OVERLONG_CLAUSES[3:]
    gateway = _PerRequestGateway(
        [list(TextDelta(text=c) for c in head)
         + [ToolCallDelta(id="t1", name="look", arguments_json="{}")],
         [TextDelta(text=c) for c in tail]],
        sink)
    engine = RunEngine(
        store=store, gateway=gateway, broadcast=sink, silence=SilenceHold,
        remark_silence=lambda: RemarkHold(speak=l4.speakable),
        merge_window_s=0.0, tools=_camera_registry(executed))

    run_id = await _drive_remark(engine)

    assert len(gateway.requests) == 2, "the tool loop did not go round"
    assert executed, "the tool was never executed; the loop was not driven"
    assert sink.of("tool_call"), "the tool_call FRAME is still emitted"
    from brain.turn.engine import _placeholder_for

    assert _placeholder_for(_camera_registry().get("look")), (
        "the dead-air placeholder is not armed, so a third of this arm is inert")
    assert sink.spoken() == "", "a door inside the tool loop reached the speaker"
    assert gateway.seen == [0] * len(gateway.seen)
    # The model's pre-tool head must have been shown to it, or it starts over
    # and the hold releases two attempts as one reply (`_written`).
    assert "".join(head) in str(gateway.requests[1])
    assert _assistant_text(store, run_id) == _DELIBERATION, (
        "the record lost or duplicated the reply across the tool call")


@_async
async def test_an_ordinary_reply_is_byte_identical_to_today(store, tmp_path):
    """ARM 3. The non-remark path, pinned against the pre-219 wiring itself.

    Two engines, same script: one wired as `app.py` wires it now
    (`remark_silence` present), one wired as it was before 219
    (`remark_silence=None`). A voice turn's frames must be EQUAL -- not merely
    "still three deltas", which a changed release rule could also produce.

    **FAILS IF** the remark hold is selected on anything wider than the trigger
    string: a test on the admission priority 20 would catch `ritual` too, and a
    `read_only` or ambient-priority test would catch the inner voice. Either
    would make the two frame lists differ here. It also fails if `_hold_for`
    stops honouring a caller that wired `silence` alone.
    """
    after_sink, before_sink = _Sink(), _Sink()
    after_gw = _WatchedGateway(_GOOD_CLAUSES, after_sink)
    before_gw = _WatchedGateway(_GOOD_CLAUSES, before_sink)
    before_store = Store.open(tmp_path / "before.db")

    for st, gw, sk, remark in ((store, after_gw, after_sink, True),
                               (before_store, before_gw, before_sink, False)):
        engine = _engine(st, gw, sk, remark=remark)
        await engine.submit(Turn(text="did you look at the tap", speaker="ryan",
                                 trigger="voice", via="voice", session_id=SESSION))
        await engine.settle()

    def shape(sink: _Sink) -> list[tuple[str, str]]:
        return [(f["type"], f.get("text", "")) for f in sink.frames
                if f.get("type") in ("assistant_delta", "run_state")]

    assert shape(after_sink) == shape(before_sink), (
        "219 changed an ordinary reply's frames")
    assert after_gw.seen == before_gw.seen == [0, 1, 2, 3], (
        "an ordinary reply still streams clause by clause as it arrives")
    assert after_sink.spoken() == _GOOD


@_async
async def test_reverse_apply_the_deliberation_IS_spoken_before_the_terminal(store):
    """ARM 4, THE REVERSE-APPLY. The live defect, reproduced on the pre-219 path.

    `remark_silence=None` is not a mutant: it is the engine exactly as it was
    before this step, when `_hold_for` had one factory for every trigger. The
    same 1,085-character deliberation goes down it and the speaker gets all of
    it, clause by clause, while the stream is still open -- `seen` climbing
    from 0 to the clause count IS "four of fourteen clauses before the terminal
    existed", at this fixture's scale.

    **FAILS IF** the defect does not reproduce -- if the pre-fix path withholds
    anything, this file is testing something other than the live fault, and
    arms 1 and 2 would be killing a mutant of my own making instead.
    """
    sink = _Sink()
    clauses = _OVERLONG_CLAUSES
    gateway = _WatchedGateway(clauses, sink)
    engine = _engine(store, gateway, sink, remark=False)

    #: BRIEF 398 holds a remark that carries a directive to its terminal by
    #: its own route (`RunEngine._directive_guarded`), whatever `remark_silence`
    #: is. The pre-219 engine had no such route either, so the turn goes in
    #: WITHOUT its directives: that is the engine this arm reproduces.
    import dataclasses

    run_id, _admission = await engine.submit(dataclasses.replace(
        submit_mod.remark_turn(session_id=SESSION, agenda_id="loom:-:x",
                               system_context=l4.WORDS_FRAME), directives=()))
    await engine.settle()
    assert run_id

    assert sink.spoken() == _DELIBERATION, (
        "the pre-219 path must speak the whole deliberation; it does, live")
    assert gateway.seen[-1] == len(clauses), (
        f"the clauses did not reach the speaker during the stream: {gateway.seen}")
    assert gateway.seen[0] == 0 and gateway.seen[1] == 1, (
        "the FIRST clause is on the wire before the second arrives -- the hold "
        "released at the first character that was not a possible sentinel")


# ================================================= the bound and its record


def _l4_rows(store) -> list[dict]:
    out = []
    for row in store.query("ledger", order="id asc"):
        payload = row.get("json") or {}
        if payload.get("event") == social_rows.L4 and payload.get("job") == social_rows.L4_WORDS:
            out.append(payload)
    return out


class _TerminalEngine:
    """E2's engine contract plus the rows a real run leaves behind, so
    `deliver.await_terminal` -- really called, not stubbed -- reads what it
    would really read. Borrowed in shape from `test_agenda_raised_on_speech`."""

    def __init__(self, store, said: str, *, run_id: str = "r219",
                 state: str = "FINAL") -> None:
        self.store, self.said, self.run_id = store, said, run_id
        #: **THE TERMINAL STATE IS A PARAMETER BECAUSE THE FIX CHANGES IT.** A
        #: withheld remark emits no delta, so `_terminal_for`'s `run.seq == 0`
        #: branch ends it SILENT, not FINAL. A row arm that only ever drove
        #: FINAL would be testing a run shape the live engine no longer
        #: produces -- the two halves of this step meeting nowhere.
        self.state = state
        self.turns: list[Any] = []

    async def submit(self, turn):
        from brain.turn.states import Admission

        self.turns.append(turn)
        for state in ("PENDING", self.state):
            self.store.append("runs", {"run_id": self.run_id, "session_id": SESSION,
                                       "state": state}, writer="brain.turn.engine")
        self.store.append("turns", {"session_id": SESSION, "turn_seq": 2,
                                    "role": "assistant", "text": self.said,
                                    "run_id": self.run_id},
                          writer="brain.turn.engine")
        return self.run_id, Admission.RUN_NOW


class _Answerer:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def initiate(self, **kwargs):
        self.calls.append(dict(kwargs))
        return {"acted": True, "rung": kwargs.get("rung")}


def _words(store, said: str, answerer=None, state: str = "FINAL"):
    return asyncio.run(
        l4.words(_TerminalEngine(store, said, state=state), store, enabled=True,
                 rest_factor=0.0, asleep=False, hold=None, tts_ok=lambda: True,
                 session_id=SESSION, agenda_id="loom:-:x", why="act",
                 answerer=answerer, subject="curiosity loom 0a1b2c3d4e5",
                 origin="loom", store_key="curiosity:loom:0a1b2c3d4e5",
                 note="the tap in the kitchen", now=1_791_000_000.0))


def test_the_overlong_row_is_counted_overlong_with_its_note_chars(store):
    """ARM 5. The REFUSAL IS COUNTED, and it does the quieter thing.

    **FAILS IF** the row reads `words` (the bound is not applied in `l4` at
    all), or reads `stay_silent` (the length was mistaken for a decline, which
    is what a hold that dropped the text from the RECORD as well would have
    produced), or if `note_chars` is absent -- the census that re-takes the 400
    reads that column, and a refusal with no length cannot be weighed against
    the distribution it came from. It also fails if the glance is not
    performed: a refusal that leaves the robot doing nothing at all is not what
    the frame offers.
    """
    answerer = _Answerer()
    _words(store, _DELIBERATION, answerer=answerer)

    rows = _l4_rows(store)
    assert len(rows) == 1, rows
    row = rows[0]
    assert row["reason"] == l4.OVERLONG == "overlong"
    assert row["note_chars"] == 1085, "the length that was refused, 19:20's own"
    assert row["kind"] is None, "an overlong reply is not a `words` row"
    assert row["admitted"] is True, "the call ran; it was its REPLY that was refused"
    assert set(row) <= set(social_rows.L4_ROW_KEYS), set(row) - set(social_rows.L4_ROW_KEYS)

    assert [c["rung"] for c in answerer.calls] == [social_rows.RUNG_GLANCE], (
        "the quieter thing the frame offers is rung 0, through the one door "
        "that performs a rung")
    assert row["rung"] == social_rows.RUNG_GLANCE


def test_the_overlong_row_is_written_on_the_SILENT_terminal_the_fix_produces(store):
    """ARM 5a. The two halves of step 2 meeting, in the state the engine now ends in.

    A withheld remark emits no `assistant_delta`, so the run's terminal is
    SILENT (`_terminal_for`, `run.seq == 0`) while its assistant row holds the
    whole reply. `deliver.await_terminal` reads the ROW and not the state, and
    `TERMINALS` includes `SILENT`, so `l4.words` must still classify.

    **FAILS IF** the terminal state is ever allowed to stand in for the reply:
    a reader that treated SILENT as "nothing was said" would write
    `stay_silent` here and the `overlong` refusal would never be counted --
    which is precisely the row the next census of the bound reads.
    """
    answerer = _Answerer()
    _words(store, _DELIBERATION, answerer=answerer, state="SILENT")

    rows = _l4_rows(store)
    assert len(rows) == 1 and rows[0]["reason"] == l4.OVERLONG
    assert rows[0]["note_chars"] == 1085
    assert [c["rung"] for c in answerer.calls] == [social_rows.RUNG_GLANCE]


def test_a_remark_inside_the_bound_still_writes_the_words_row(store):
    """ARM 5b, the mirror. **FAILS IF** the bound is applied to everything --
    a `words` row with `note_chars` and no glance is what 400 must leave
    untouched, and 136 of the live 137 spoken remarks are this row."""
    answerer = _Answerer()
    _words(store, _GOOD, answerer=answerer)

    rows = _l4_rows(store)
    assert len(rows) == 1 and rows[0]["reason"] == ""
    assert rows[0]["kind"] == "words" and rows[0]["note_chars"] == len(_GOOD)
    assert answerer.calls == [], "a spoken remark is not also a glance"


def test_the_bound_is_400_and_sits_where_the_distribution_put_it():
    """ARM 6. The RULED window, driven at its edges from the measured figures.

    gx10-1 2026-10-17 23:27Z, `kind='words'` all time (measured here): n=147,
    median 89, p95 188, p99 301, max 1,085; >200: 5, >300: 2, >320: 1, >500: 1.
    So 320-500 refuses the 19:20 reply and nothing else, and 400 is its middle.

    **FAILS IF** the constant leaves that window in either direction: at 300 it
    would start refusing replies the robot has said well (p99 is 301), and at
    501 the 1,085 deliberation goes back out to the speaker. It does NOT assert
    `== 400` alone, because that pins the digit and not the reason.
    """
    assert 320 <= l4.REMARK_SPOKEN_MAX_CHARS <= 500
    assert l4.REMARK_SPOKEN_MAX_CHARS == 400
    assert l4.speakable("x" * 301) is True, "p99 of the live replies must still be said"
    assert l4.speakable("x" * 320) is True
    assert l4.speakable("x" * 1085) is False, "the 19:20 deliberation"
    assert l4.remark_verdict("x" * 401) == (l4.OVERLONG, None)
    assert l4.remark_verdict("x" * 400) == ("words", None)


def test_the_bound_never_overrides_a_decision_the_model_made():
    """ARM 6b. `stay_silent` and `instead` are decisions, never `overlong`.

    **FAILS IF** the bound is tested before the classifier: a long reply that
    ends in `STAY_SILENT` would then be refused as `overlong` and the decline
    would be lost, and a long one carrying `INSTEAD: 0` would lose its rung.
    """
    long_decline = ("I have been turning this over and it is not worth saying. "
                    * 10) + "\nSTAY_SILENT"
    assert len(long_decline) > l4.REMARK_SPOKEN_MAX_CHARS
    assert l4.remark_verdict(long_decline) == ("stay_silent", None)

    long_instead = ("Weighing it again and again and again, at length. " * 12
                    + "\nINSTEAD: 0")
    assert len(long_instead) > l4.REMARK_SPOKEN_MAX_CHARS
    assert l4.remark_verdict(long_instead) == ("instead", 0)


def test_the_hold_speaks_nothing_when_no_predicate_was_wired():
    """ARM 7. No predicate is NOT a pass.

    **FAILS IF** `RemarkHold(speak=None)` defaults to releasing: a wiring
    mistake in `app.py` would then be invisible and the step would be off while
    every surface read healthy. `submit._tts_ok`'s "NO PROBE IS NOT A PASS" is
    the same rule at the other door.
    """
    hold = RemarkHold()
    assert hold.feed("Something short and fine.") == ""
    assert hold.flush() == ("", False)
    assert hold.withheld == "Something short and fine."

    raising = RemarkHold(speak=lambda _t: 1 / 0)
    raising.feed("Short.")
    assert raising.flush() == ("", False), "a raising predicate is a refusal"


def test_the_hold_declines_the_sentinel_exactly_as_the_ordinary_one_does():
    """ARM 7b. **FAILS IF** the remark hold reports a decline as a refusal:
    `_terminal_for` reads `declined` to write `structural-silence` and to keep
    the assistant row `""`, so a `(text, False)` here would persist the token
    and `l4` would read it as the reply rather than as the decline."""
    hold = RemarkHold(speak=l4.speakable)
    assert hold.feed("STAY_SILENT") == ""
    assert hold.flush() == ("", True)
    assert hold.withheld == "", "a decline leaves nothing on the record either"
    assert hold.declined is True

    ordinary = SilenceHold()
    assert ordinary.feed("STAY_SILENT") == ""
    assert ordinary.flush() == ("", True)


@_async
async def test_the_remark_run_is_not_truncated_by_the_first_clause_hold(store):
    """ARM 8. The routing, and why it is not an optimisation.

    Both paced modes measure progress in RELEASED text, so a run that releases
    nothing reads as a reply that produced nothing:
    `_stream_first_clause_hold`'s `done = not aborted and (not text or produced
    < take)` would be True at request 1 and the remark would never be
    continued. Live, `BRAIN_DECODE_PACING=first_clause_hold`.

    **FAILS IF** the remark is not routed to the continuous path: the gateway
    sees ONE request and the whole reply arrives, and a truncating path would
    show either a second request or a short `run.text`.
    """
    from brain.turn.pacing import PacingConfig

    sink = _Sink()
    gateway = _WatchedGateway(_GOOD_CLAUSES, sink)
    engine = RunEngine(
        store=store, gateway=gateway, broadcast=sink, silence=SilenceHold,
        remark_silence=lambda: RemarkHold(speak=l4.speakable),
        merge_window_s=0.0,
        pacing=PacingConfig.from_env({"BRAIN_DECODE_PACING": "first_clause_hold"}),
        speech_progress=lambda _s: object(),
    )

    run_id = await _drive_remark(engine)

    assert len(gateway.requests) == 1, "the remark took a paced path"
    assert _assistant_text(store, run_id) == _GOOD, "the remark was truncated"
    assert sink.spoken() == _GOOD


@_async
async def test_the_overlong_run_still_reaches_a_terminal_and_frees_the_slot(store):
    """ARM 9. **FAILS IF** withholding the text wedges the run: `l4.words`
    polls `runs` for a terminal with a 120 s timeout, so a remark that never
    terminates holds the words job for two minutes and the next remark reads
    `run_in_flight`. The terminal frame and the freed slot are the effect."""
    sink = _Sink()
    clauses = _OVERLONG_CLAUSES
    gateway = _WatchedGateway(clauses, sink)
    engine = _engine(store, gateway, sink)

    run_id = await _drive_remark(engine)

    terminals = sink.of("run_state")
    assert terminals, "no terminal frame"
    #: `.wire` and NOT `.stored`: contract 4.5 spells the frame lower-case and
    #: `runs.state` upper-case, and the first version of this arm compared the
    #: frame against the stored spelling and read a true SILENT as a failure.
    assert terminals[-1]["state"] in (RunState.SILENT.wire, RunState.FINAL.wire)
    rows = store.query("runs", where={"run_id": run_id}, order="id desc", limit=1)
    assert rows and rows[0]["state"] in ("SILENT", "FINAL")
    assert engine._holds == {}, "the hold was not released with the run"


def test_the_trigger_is_selected_by_its_string_and_never_by_the_priority_20():
    """ARM 10. **FAILS IF** a reader selects the remark on its admission
    priority: `ritual` shares 20 (`states.PRIORITY`), so a priority test would
    put every ritual turn behind the terminal too. The remark turn E2 builds
    carries the trigger string, and this asserts the two are not the same key."""
    from brain.turn.states import PRIORITY

    assert SOCIAL_TRIGGER == "proactive"
    assert PRIORITY[SOCIAL_TRIGGER] == PRIORITY["ritual"] == 20
    assert submit_mod.remark_turn().trigger == SOCIAL_TRIGGER
