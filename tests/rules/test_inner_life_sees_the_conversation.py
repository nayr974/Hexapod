"""TASK 214: the reflection is handed the conversation it reflects on.

Ryan, 2026-10-17 01:27Z, verbatim: *"Another example of a timestamp or prompt
issue missing conversation context. The robot was asked to reflect on a
conversation that just ended, but was again convinced that there was no
conversation"*. The pass's own thinking, which he pasted, had worked it out
honestly from what it was shown: its history on `reachy-iv` is its own
previous passes talking to system prompts, the recalled stamps disagreed with
its clock, and so it concluded that the last real conversation was that
morning. The conversation it was asked about had ended minutes earlier.

**Serves `docs/architecture/personality.md` section 4.1**: mulling after a
conversation ends is thinking about WHAT WAS SAID, and a pass that cannot see
the conversation is not that.

The five arms are brief 214 step 4. Two of them are here for reasons the
brief gives in its own words -- the bound is the SPAN and not a count, and
the hidden session's rows must carry none of his words -- and both are
assertions about what the robot is shown rather than about a return value,
which is why the fixtures are built through the writers and read back
through `InnerLife.turn` as production assembles it.
"""

from __future__ import annotations

import datetime as _dt
import json
from zoneinfo import ZoneInfo

import pytest
from brain.gateway import TextDelta
from brain.mind_loop import deliver
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.social import scene as scene_mod
from brain.store import Store
from brain.turn import ManualClock, RunEngine
from mind.common import DEFAULT_TZ

#: 2026-08-29T10:40:00Z, which is 03:40 in the robot's zone. The two renders
#: differ in the HOUR, so arm (d)'s UTC mutant cannot pass by coincidence.
NOW = 1_788_000_000.0
ROBOT_TZ = ZoneInfo(DEFAULT_TZ)

#: The ending is TEN MINUTES before the pass, not twenty-five seconds.
#: `ENDED_QUIET_S` is 25, so a conversation is "ended" long before the gate
#: affords a mull, and a block bounded against `now` would have lost this
#: exchange entirely -- which is the defect, in the other direction. The
#: anchor is the scene's own derived end instant, so a late pass still sees
#: what it is about.
ENDED_AGO_S = 600.0

#: Fixture words chosen to be unmistakable in a prompt or a row. The privacy
#: arm greps for them, so none of them may appear in this file's other
#: fixtures by accident.
HIS_LINES = ("the dripping kitchen tap is driving me mad",
             "I might call a plumber on Thursday")
ITS_LINES = ("a washer costs less than a plumber",
             "Thursday is soon enough for a tap")
OLD_LINE = "we talked about the allotment this morning"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def iso(at: float) -> str:
    return _dt.datetime.fromtimestamp(at, _dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def write_turn(store, *, at: float, role: str, text: str,
               source: str | None = "voice", session_id: str = "reachy") -> None:
    """One turn through the store's own writer, then backdated.

    **THE BACKDATE IS A SECOND STATEMENT ON PURPOSE.** `turns.ts` is written
    by the store and the writer refuses a caller's stamp (`store.py:534`), so
    a fixture that needs a span cannot plant one at append time; it appends
    through the writer -- which is what fills every other column and is the
    rule this repo keeps -- and then moves the one column the writer owns.
    `tests/test_quiet_gate.py` and `test_speaker_binding_seq_floor.py` do the
    same, for the same reason.
    """
    row = {"session_id": session_id, "role": role, "text": text}
    if source is not None:
        row["source"] = source
    store.append("turns", row, writer="test")
    rowid = store._conn.execute("SELECT MAX(id) FROM turns").fetchone()[0]
    store._conn.execute("UPDATE turns SET ts = ? WHERE id = ?", (iso(at), int(rowid)))
    store._conn.commit()


def write_conversation(store, *, ended_at: float) -> list[float]:
    """The exchange that just ended: four turns, his and the robot's."""
    stamps = [ended_at - 80.0, ended_at - 60.0, ended_at - 40.0, ended_at - 20.0]
    write_turn(store, at=stamps[0], role="user", text=HIS_LINES[0])
    write_turn(store, at=stamps[1], role="assistant", text=ITS_LINES[0], source=None)
    write_turn(store, at=stamps[2], role="user", text=HIS_LINES[1])
    write_turn(store, at=stamps[3], role="assistant", text=ITS_LINES[1], source=None)
    return stamps


def write_older_conversation(store, *, at: float) -> None:
    """A DIFFERENT conversation, two hours before: three turns, clustered.

    Three and not thirteen, so the total stays under `GROUNDING_TURNS`: a
    block bounded by a COUNT would render all seven turns and pass arm (b)
    for the wrong reason. The bound under test is the gap between them.
    """
    write_turn(store, at=at - 20.0, role="user", text=OLD_LINE)
    write_turn(store, at=at - 10.0, role="assistant", text="the beans did well",
               source=None)
    write_turn(store, at=at, role="user", text="they did")


def write_scene(store, *, ended: bool, ts: float, since_s: float) -> None:
    """The scene row, through `scene.scene_row` and its own block builder."""
    row = scene_mod.scene_row(
        people=[], ts=iso(ts),
        conversation=scene_mod.conversation_block(
            runs_in_flight=0 if ended else 1, speaking=False, onset_busy=False,
            since_last_turn_end_s=since_s, muted=False),
    )
    store.set("state", "social.scene", {"json": row}, writer="test")


class ScriptedGateway:
    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        reply = self.replies.pop(0) if self.replies else ""
        return self._run(reply)

    async def _run(self, reply):
        if reply:
            yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


def make_loop(store, *, engine=None, **kw):
    return MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True, **kw),
                    clock=lambda: NOW)


def ended_trigger(store, *, now: float = NOW) -> il.Trigger:
    """The ended trigger as PRODUCTION builds it, never hand-written.

    `choose_trigger` is the one place that spells the directive, and it is
    the directive the model is answering; a trigger typed here would let the
    arms agree with a pass the robot never takes.
    """
    readings = il.take_readings(store, now)
    cursor, _changed = il.arm(readings, {}, now=now)
    trigger = il.choose_trigger(readings, cursor, now=now)
    assert trigger is not None and trigger.kind == il.TRIGGER_ENDED, trigger
    return trigger


def frame_for(store, trigger, **kw) -> str:
    """The pass's frame, without 465's closing grammar sentence and 657's room
    line (asserted here on every call, so neither is silently absent)."""
    context = il.InnerLife(make_loop(store, **kw)).turn(trigger).system_context or ""
    close = "\n\n" + il.FRAME_CLOSE
    assert context.endswith(close)
    #: BRIEF 657: and the room line before it, asserted the same way.
    frame, _sep, room = context[:-len(close)].rpartition("\n\n")
    assert room.startswith("You have room for about ")
    return frame


# ------------------------------------------------------------------ arm (a)


def test_AN_ENDED_PASS_IS_HANDED_THE_CONVERSATION_IN_THE_ROBOTS_ZONE(store):
    """(a) The lines, the robot's zone, and the ended-ago head.

    On the pre-fix code the system context is `FRAME` alone; the
    reverse-apply that shows it is in results 214.
    """
    ended_at = NOW - ENDED_AGO_S
    stamps = write_conversation(store, ended_at=ended_at)
    write_scene(store, ended=True, ts=NOW, since_s=ENDED_AGO_S)

    context = frame_for(store, ended_trigger(store))

    #: THE FRAME IS STILL THERE. The conversation is added beside it, never
    #: in place of it: the grammar and the two outs are what make the pass's
    #: output readable at all.
    assert il.FRAME in context
    assert deliver.CONVERSATION_HEAD in context

    #: EVERY LINE OF THE EXCHANGE, attributed and in the order it was said.
    for line in HIS_LINES + ITS_LINES:
        assert line in context, f"the pass cannot see: {line}"
    assert context.index(HIS_LINES[0]) < context.index(ITS_LINES[1])
    assert "Ryan:" in context and "you said (out loud):" in context  # BRIEF 957

    #: THE ZONE IS THE ROBOT'S, through task 211's one renderer. The UTC
    #: spelling of the same instant must be absent, which is the half of
    #: Ryan's report ("the stamps are at odds with the clock") that this
    #: block would otherwise reproduce inside the fix for the other half.
    for at in stamps:
        assert _stamp(at, ROBOT_TZ) in context
        assert _stamp(at, _dt.UTC) not in context

    #: THE HEAD SAYS WHEN, computed once, so the model is not left to work it
    #: out from stamps -- which is exactly what it did wrong.
    assert "ended 10 min ago" in context


def _stamp(at: float, tz) -> str:
    return _dt.datetime.fromtimestamp(at, tz).strftime("%Y-%m-%d %H:%M")


# ------------------------------------------------------------------ arm (b)


def test_THE_BOUND_IS_THE_SPAN_AND_NOT_A_COUNT(store):
    """(b) An earlier conversation, inside the count and outside the span."""
    ended_at = NOW - ENDED_AGO_S
    write_older_conversation(store, at=ended_at - 7200.0)
    write_conversation(store, ended_at=ended_at)
    write_scene(store, ended=True, ts=NOW, since_s=ENDED_AGO_S)

    #: SEVEN TURNS, under `GROUNDING_TURNS`, so a block bounded by a count
    #: would render all seven and this arm would pass without the span.
    total = store._conn.execute(
        "SELECT COUNT(*) FROM turns WHERE session_id = 'reachy'").fetchone()[0]
    assert 4 < total <= deliver.GROUNDING_TURNS, total

    context = frame_for(store, ended_trigger(store))
    for line in HIS_LINES + ITS_LINES:
        assert line in context
    assert OLD_LINE not in context, "the earlier conversation is not this one"
    assert "the beans did well" not in context


def test_A_CONVERSATION_THAT_IS_NOT_THIS_ONE_RENDERS_NOTHING(store):
    """(b), the other direction: no recent exchange means NO block.

    An empty block is the honest answer when the newest turn predates the
    ending the scene is talking about. Rendering the last conversation
    whatever its age would show the model one he did not just have, which is
    this task's own failure with its sign flipped.

    **THE CONTROL IS IN THE ARM**, because "nothing rendered" is what the
    pre-fix code prints on every input, so an assertion of absence alone
    passes on the defect it was written against. The same store is then
    given an exchange inside the span and must render it: the two halves
    disagree only if the span is being read at all.
    """
    ended_at = NOW - ENDED_AGO_S
    write_older_conversation(store, at=ended_at - 7200.0)
    write_scene(store, ended=True, ts=NOW, since_s=ENDED_AGO_S)

    context = frame_for(store, ended_trigger(store))
    assert context == il.FRAME
    assert OLD_LINE not in context

    write_conversation(store, ended_at=ended_at)
    context = frame_for(store, ended_trigger(store))
    assert deliver.CONVERSATION_HEAD in context, (
        "the absence above was the renderer never rendering, not the bound")
    assert HIS_LINES[0] in context and OLD_LINE not in context


# ------------------------------------------------------------------ arm (c)


@pytest.mark.asyncio
async def test_THE_HIDDEN_SESSIONS_ROWS_CARRY_NONE_OF_HIS_WORDS(store):
    """(c) The privacy pin: his conversation rides in the SYSTEM position.

    The block goes beside `FRAME` and not into the directive, so
    `_persist_user_turn` -- which writes `run.turn.text`, the USER position
    -- cannot copy his words into a second session's rows. The one site that
    could persist a system context is `turn/rows.py`'s `directive`, gated on
    `system_context_ours`, which is False and set nowhere in any package; its
    siblings `directive_chars` and `directive_sha` write unconditionally and
    are the sanctioned task 73 A.2 shape. This arm asserts the OUTCOME of all
    that against a real pass, because a claim about a writer is worth less
    than a census of what it wrote.
    """
    ended_at = NOW - ENDED_AGO_S
    write_conversation(store, ended_at=ended_at)
    write_scene(store, ended=True, ts=NOW, since_s=ENDED_AGO_S)

    gateway = ScriptedGateway("NOTE: the tap came up twice")
    engine = RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                       clock=ManualClock(1000.0), merge_window_s=0.0)
    got = await il.InnerLife(make_loop(store, engine=engine)).mull("act")
    assert got["trigger"] == il.TRIGGER_ENDED

    #: THE MODEL SAW IT -- otherwise the census below passes vacuously on a
    #: pass that never carried the conversation at all.
    (request,) = gateway.requests
    sent = json.dumps([dict(m) for m in request.messages])
    assert HIS_LINES[0] in sent

    rows = store.query("turns", where={"session_id": deliver.PROPOSER_SESSION},
                       order="id asc")
    assert rows, "the pass wrote no rows; the census would be vacuous"
    blob = json.dumps([dict(r) for r in rows])
    for line in HIS_LINES + ITS_LINES:
        assert line not in blob, f"a reachy-iv row carries his words: {line}"

    #: AND THE LEDGER TOO, by the same rule: the faculty's row is counts.
    ledger = json.dumps([
        json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
        for r in store.query("ledger", order="id asc")])
    for line in HIS_LINES + ITS_LINES:
        assert line not in ledger


# ------------------------------------------------------------------ arm (d)


def test_A_MUTANT_THAT_DROPS_THE_BLOCK_OR_STAMPS_IN_UTC_GOES_RED(store):
    """(d) The two mutants this fix has to survive, driven at the renderer.

    Driven here rather than by editing the file, because both mutants are
    one ARGUMENT away: the block the frame omits, and the zone the stamps are
    rendered in. An arm that could only catch a deleted call would miss the
    second, which is the one Ryan actually reported.
    """
    ended_at = NOW - ENDED_AGO_S
    stamps = write_conversation(store, ended_at=ended_at)
    write_scene(store, ended=True, ts=NOW, since_s=ENDED_AGO_S)

    real = deliver.conversation_block(store, now=NOW, tz=ROBOT_TZ, ended_at=ended_at)
    #: MUTANT 1: no block. This is the pre-fix system context exactly.
    assert real and real != ""
    assert il.FRAME != f"{il.FRAME}\n\n{real}"
    #: MUTANT 2: the same block rendered in UTC. It must not be byte-equal to
    #: the robot's, or the zone assertion above is untestable on this box --
    #: which is the gx10-2 coincidence results 211 records (the box's own
    #: zone IS the robot's there, so a bare `.astimezone()` passes locally).
    utc = deliver.conversation_block(store, now=NOW, tz=_dt.UTC, ended_at=ended_at)
    assert utc != real, "the stamp does not depend on the zone it was given"
    for at in stamps:
        assert _stamp(at, ROBOT_TZ) in real and _stamp(at, ROBOT_TZ) not in utc


def test_THE_GAP_IS_MEASURED_BETWEEN_TURNS_AND_NOT_FROM_NOW(store):
    """(d), the mutant in the SPAN: a window instead of a walk.

    A window is a count wearing a clock. With the ending ten minutes back,
    every turn of the exchange is already outside a `CONVERSATION_GAP_S`
    window measured from `now`, so a mutant that bounded the span that way
    would render nothing at all on this fixture -- and the pass would be
    blind again, for a new reason.
    """
    ended_at = NOW - ENDED_AGO_S
    stamps = write_conversation(store, ended_at=ended_at)
    assert all(NOW - at > deliver.CONVERSATION_GAP_S for at in stamps)
    lines = deliver.conversation_lines(store, now=NOW, tz=ROBOT_TZ, anchor=ended_at)
    assert len(lines) == 4, lines


# ------------------------------------------------------------------ arm (e)


def test_ONLY_THE_ENDED_TRIGGER_ASKS_ABOUT_WHAT_WAS_SAID(store):
    """(e) The quiet and briefing passes render NO conversation block.

    They are not about the conversation, and a block on every pass would be
    the prompt growing for no reason on the two triggers that have no use
    for it.
    """
    write_conversation(store, ended_at=NOW - ENDED_AGO_S)
    write_scene(store, ended=True, ts=NOW, since_s=ENDED_AGO_S)

    for trigger in (il.quiet_trigger(0.9),
                    il.Trigger(il.TRIGGER_BRIEFING, "the briefing filled", "read it")):
        context = frame_for(store, trigger)
        assert context == il.FRAME, trigger.kind
        assert deliver.CONVERSATION_HEAD not in context

    #: THE CONTROL, for the reason the span arm above carries one: on the
    #: pre-fix code NO trigger renders a block, so the two assertions above
    #: pass on the defect. The ended trigger on this same store must render.
    assert deliver.CONVERSATION_HEAD in frame_for(store, ended_trigger(store))


# ------------------------------------------------- the frame's one line (3)


def test_THE_FRAME_SAYS_THE_SPEAKING_SELFS_TAGS_DO_NOT_BELONG_IN_A_PASS():
    """Brief 214 step 3, and it is the contradiction the pass itself noticed.

    The frame says the robot cannot speak or move while the shared prompt
    head (decision 70) and the pass's own past replies carry the speaking
    persona's tag grammar; the model found its instructions and its history
    disagreeing and spent the pass on that. `malformed_effects` already
    counts stray lines; this says which lines are stray.
    """
    assert "[EMOTION:" in il.FRAME and "[LOOK:" in il.FRAME
    assert "never to a pass" in il.FRAME
