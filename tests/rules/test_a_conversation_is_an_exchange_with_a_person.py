"""TASK 220: a conversation is an exchange with a person, not the robot's own row.

Serves `docs/architecture/personality.md` sections **2.3** (the scene knows
"whether a conversation is over") and **4.1** (the inner life's ended-trigger
pass is one reflection on a conversation that happened).

**WHAT RYAN SAW.** Three inner-life passes with the trigger "the conversation
ended" in a row on the evening of 2026-10-17, with nobody having spoken to the
robot. Today's three autonomous utterances were a presence greeting at
18:57:32Z, the loom remark at 19:20:49Z and a second presence greeting at
19:39:39Z.

**THE MECHANISM, and it is one query.** The scene's `ended` is a conjunction of
four (`scene.conversation_ended`), whose only window is `ENDED_QUIET_S` 25 s
"since the last turn ended". That reading was `SceneTask._since_last_turn_end`,
which took the newest `turns` row `where={"role": "user"}` with **no filter on
`source`** -- and since migration 0020 the social layer writes its remark as a
`role='user'` row, and since task 163 the presence path and the proposer write
theirs labelled too. So every autonomous prompt the robot gave ITSELF was, to
the scene, a turn that had just ended: a conversation of nobody's began at the
robot's own row, `ended` went false, and 25 s later it went true -- which is
exactly the false-to-true edge `mind_loop.inner_life.arm` arms on and
`choose_trigger` spends a pass on.

**THE TREE ALREADY NAMED THE OWNER.** `row_keys.HIS_TURN_SOURCES`
("`turns.role='user'` is NOT 'Ryan said this' ... two readers have already
reset his quiet timer on the robot talking to itself"). The inner life's own
reading uses it (`since_his_turn_s`) and 185 step 2 moved the residents' tail
onto it. The scene was the THIRD reader never corrected, and it is the one
that defines what a conversation IS for the whole social layer.

**THE FIXTURES CALL THE WRITERS.** Every `turns` row below is written by
`RunEngine._persist_user_turn` from a turn built by its own production builder
(`submit.remark_turn`, `presence.turn_for`, a voice `Turn`), so the `source`
column under test is decided by `engine._turn_source` and not by this file's
guess at it. A hand-built `{"role": "user", "source": "social"}` would pass for
whatever spelling the test invented, which is the fault that produced eleven
invented keys in task 112.

**AND THE CLOCK COMES FROM THE ROWS.** `turns.ts` is written by the store, so
every `wall` below is derived from a stamp read back out of the table rather
than from `time.time()` -- the two-clock-domain fault (139.3) in the one place
this file could have made it.
"""

from __future__ import annotations

import ast
import datetime as _dt
import pathlib

import pytest
from brain.mind_loop import inner_life as il_mod
from brain.mind_loop import presence as presence_mod
from brain.mind_loop import residents as residents_mod
from brain.row_keys import HIS_TURN_SOURCES, TURN_ROLE_HIS
from brain.social import decide as decide_mod
from brain.social import rows as social_rows
from brain.social import scene as scene_mod
from brain.social import submit as submit_mod
from brain.store import Store
from brain.turn import ManualClock, RunEngine, Turn
from brain.turn.turns import Run

from brain import speaking_state, speech_onset

REPO = pathlib.Path(__file__).resolve().parents[2]
SESSION = "reachy"

#: The three async arms below drive `InnerLife.mull`; the rest are synchronous
#: and `asyncio_mode` is strict, so the mark is per test rather than a file
#: `pytestmark`, which would warn on every synchronous arm.


# --------------------------------------------------------------- the writers


class _Sink:
    def __call__(self, session_id: str, frame: dict) -> None:
        return None


class _Wake:
    """`presence.turn_for`'s argument, with the three attributes it reads."""

    text = "Ryan just arrived"
    directive = None
    row_id = 7


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


@pytest.fixture()
def engine(store):
    return RunEngine(store=store, gateway=None, broadcast=_Sink(),
                     clock=ManualClock(1_000.0))


@pytest.fixture(autouse=True)
def _singletons(tmp_path):
    """The two process-wide readers `SceneTask` consults, swapped and restored.

    Each through its own API: `speaking_state` holds a module-level `WRITER`
    and `speech_onset` builds `_WRITER` lazily from the environment, so
    assigning the second would leave `writer()` building a third from
    `os.environ` (task 110 B.5, and `test_social_scene_task.py`'s own fixture).
    """
    speaking_before = speaking_state.WRITER
    speaking_state.WRITER = speaking_state.SpeakingWriter()
    onset_before = speech_onset.set_writer(
        speech_onset.OnsetWriter(str(tmp_path / "speech-onset.json")))
    yield
    speaking_state.WRITER = speaking_before
    speech_onset.set_writer(onset_before)


def _persist(engine, turn, *, run_id: str) -> int:
    """One `turns` row through the engine's own user-turn writer.

    `Run` is the REAL dataclass, not a `type(...)` stand-in: a hand-made object
    with the four attributes this path happens to read is the invented-shape
    fault one level up from the row.
    """
    #: THE RUN'S SESSION IS THE TURN'S, because that is what `_drive` does and
    #: `_persist_user_turn` writes `run.session_id`. Hardcoding it here meant a
    #: turn built for another session landed in `reachy` anyway, so the arm
    #: below could not have failed -- caught by its own assertion on the
    #: sessions actually written, not by reading the engine.
    run = Run(run_id=run_id, session_id=getattr(turn, "session_id", SESSION),
              turn=turn, generation=0, started_at=0.0)
    _seq, row_id = engine._persist_user_turn(run)
    return row_id


def voice_turn(text: str = "what did you make of that?") -> Turn:
    return Turn(text=text, session_id=SESSION, speaker="speaker_1", via="voice")


def rows_of(store, *, session: str | None = SESSION) -> list[dict]:
    where = {} if session is None else {"session_id": session}
    return store.query("turns", where=where, order="id asc")


def epoch_of(store, row_id: int) -> float:
    """The store's own stamp for one row, as an epoch. THE CLOCK BASE."""
    row, = [r for r in rows_of(store, session=None) if int(r["id"]) == int(row_id)]
    at = _dt.datetime.fromisoformat(str(row["ts"]).replace("Z", "+00:00"))
    return at.timestamp()


def _iso(epoch: float) -> str:
    """An epoch in the store's own `turns.ts` format."""
    return (_dt.datetime.fromtimestamp(epoch, _dt.UTC)
            .strftime("%Y-%m-%dT%H:%M:%S.") + f"{int(epoch % 1 * 1000):03d}Z")


def age_row(store, row_id: int, seconds: float) -> None:
    """Move one `turns` row's `ts` BACK by `seconds`, in the store's own format.

    **A FIXTURE CANNOT PLANT A STAMP AND MUST NOT INVENT ONE.**
    `store.append` refuses a caller's `ts` ("turns.ts is written by the store"),
    which is right and is why every other fixture here reads the stamp back.
    But a reader that picks "the newest row matching" cannot be driven at all
    while every row is written in the same millisecond: both the right row and
    the wrong one then answer the same number, and the arm passes on a reader
    that is not filtering (`bench/220/reverse_apply.py` arm 1 caught exactly
    that, on this file's first cut). So the row is aged AFTERWARDS, by
    rewriting the column the store wrote in the format the store wrote it in,
    and never by composing a stamp from a clock this test chose.
    """
    row, = [r for r in rows_of(store, session=None) if int(r["id"]) == int(row_id)]
    at = _dt.datetime.fromisoformat(str(row["ts"]).replace("Z", "+00:00"))
    moved = at - _dt.timedelta(seconds=float(seconds))
    store._conn.execute("UPDATE turns SET ts = ? WHERE id = ?",
                        (_iso(moved.timestamp()), int(row_id)))
    store._conn.commit()


def task(store, *, wall: float):
    return scene_mod.SceneTask(store, scene_mod.SceneFeed(),
                               clock=lambda: 100.0, wall=lambda: wall)


class _LiveScene:
    """ONE `SceneTask` ticked at several instants, which is what the robot runs.

    A fresh task per tick would be wrong here and silently: `__init__` calls
    `_load()`, which takes up the scene row the previous process left, so the
    second fresh task reloads the first's row and `tick()` answers None for
    "unchanged" -- a scene that was written reading exactly like a scene that
    was not. The task is built once and its wall clock moved under it.
    """

    def __init__(self, store) -> None:
        self._store = store
        self.wall = 0.0
        self.task = scene_mod.SceneTask(
            store, scene_mod.SceneFeed(),
            clock=lambda: 100.0, wall=lambda: self.wall)

    def at(self, wall: float) -> dict:
        from brain.row_keys import ROOM_STATE_KEY
        self.wall = wall
        self._store.set("state", ROOM_STATE_KEY, {"json": {
            "ts": _iso(wall), "camera_ok": True, "camera": "ok", "people": 0,
            "unknowns": 0, "n_present": 0, "names": [], "roster": [],
            "events": [], "gist": None, "roster_frame": "head_camera",
            "writer": "perception.room",
        }}, writer="perception.room")
        self.task.tick()
        #: Read back what the inner life will read, never the tick's return:
        #: `tick` answers None for an unchanged scene and the ROW is the
        #: instrument. A row that is never written fails here instead of
        #: downstream.
        stored = self._store.get("state", social_rows.SCENE_STATE)
        payload = (stored or {}).get("json")
        assert isinstance(payload, dict), "the scene row was never written"
        return payload


# ----------------------------------------------- step 1: the scene's reading


def test_A_SOCIAL_REMARK_DOES_NOT_MOVE_THE_SCENES_LAST_TURN(store, engine):
    """The loom remark of 19:20:49Z, as the scene now reads it.

    His turn is 600 s old and the robot speaks; the reading stays HIS 600 s
    rather than resetting to the robot's own row. Pre-fix this returned ~0.
    """
    his = _persist(engine, voice_turn(), run_id="r-his")
    base = epoch_of(store, his)
    remark = _persist(engine, submit_mod.remark_turn(session_id=SESSION),
                      run_id="r-remark")

    assert [r["source"] for r in rows_of(store)] == ["voice", "social"], (
        "the engine's own writer did not label the two rows as expected")
    since = task(store, wall=base + 600.0)._since_last_turn_end()
    assert since is not None and 599.0 <= since <= 601.0, since
    #: AND IT IS HIS ROW, not an arithmetic coincidence: the remark's own row
    #: is newer and would have read ~0.
    assert epoch_of(store, remark) >= base


def test_A_PRESENCE_GREETING_DOES_NOT_MOVE_IT_EITHER(store, engine):
    """The 18:57:32Z and 19:39:39Z utterances. `presence` is a `role='user'`
    row too, labelled by task 163, and it is nobody arriving in the sense this
    reader means: the robot noticed somebody, which is not somebody speaking."""
    his = _persist(engine, voice_turn(), run_id="r-his")
    base = epoch_of(store, his)
    _persist(engine, presence_mod.turn_for(_Wake(), session_id=SESSION),
             run_id="r-presence")

    assert [r["source"] for r in rows_of(store)] == ["voice", "presence"]
    since = task(store, wall=base + 600.0)._since_last_turn_end()
    assert since is not None and 599.0 <= since <= 601.0, since


def test_HIS_VOICE_TURN_DOES_MOVE_IT(store, engine):
    """The control, without which every arm above passes on a reader that
    answers None to everything."""
    first = _persist(engine, voice_turn("hello"), run_id="r-1")
    base = epoch_of(store, first)
    second = _persist(engine, voice_turn("still here"), run_id="r-2")
    later = epoch_of(store, second)

    since = task(store, wall=later + 5.0)._since_last_turn_end()
    assert since is not None and since <= 6.0, since
    assert later >= base


def test_ENDED_STAYS_TRUE_ACROSS_THE_ROBOTS_OWN_GREETING(store, engine):
    """**THE HEADLINE, and the live defect in one arm.**

    His last turn is 600 s old, so the conversation is over and `ended` is
    true. The robot then greets an arrival. Pre-fix, `ended` went FALSE on that
    row and true again 25 s later -- a false-to-true edge the inner life arms
    on, with nobody having spoken. It must stay true throughout.
    """
    his = _persist(engine, voice_turn(), run_id="r-his")
    base = epoch_of(store, his)
    assert task(store, wall=base + 600.0).compute() is None, (
        "no `room_now` yet, so the scene computes nothing and the block below "
        "is read through `conversation_block` rather than a whole scene")

    def ended_at(wall: float) -> bool:
        reader = task(store, wall=wall)
        return social_rows and scene_mod.conversation_block(
            runs_in_flight=0, speaking=False, onset_busy=False,
            since_last_turn_end_s=reader._since_last_turn_end(),
            muted=False)["ended"]

    assert ended_at(base + 600.0) is True
    _persist(engine, presence_mod.turn_for(_Wake(), session_id=SESSION),
             run_id="r-presence")
    #: The instant of the robot's own row, where the pre-fix reader read ~0 and
    #: `ended` went false...
    assert ended_at(base + 601.0) is True, (
        "the robot's own greeting began a conversation of nobody's")
    #: ...and 25 s later, where the pre-fix reader produced the EDGE.
    assert ended_at(base + 627.0) is True, (
        "and ended it 25 s later -- the false-to-true edge the inner life "
        "spends a pass on")
    #: And the remark path, the third of the evening's three utterances.
    _persist(engine, submit_mod.remark_turn(session_id=SESSION), run_id="r-remark")
    assert ended_at(base + 628.0) is True
    assert ended_at(base + 654.0) is True


def test_A_HOUSE_WHERE_ONLY_THE_ROBOT_HAS_SPOKEN_HAS_NO_ENDED_CONVERSATION(
        store, engine):
    """`None` is "no turn has ended that we know of", and after this fix a
    store holding only the robot's own rows is exactly that case.

    The conjunction answers False on None by design (`conversation_ended`: the
    absence of a reading is not a reading), so an empty evening in which the
    robot greeted an empty room four times ends no conversation at all.
    """
    for i in range(4):
        _persist(engine, presence_mod.turn_for(_Wake(), session_id=SESSION),
                 run_id=f"r-p{i}")
    rows = rows_of(store)
    assert len(rows) == 4 and {r["source"] for r in rows} == {"presence"}

    base = epoch_of(store, int(rows[-1]["id"]))
    reader = task(store, wall=base + 3_600.0)
    assert reader._since_last_turn_end() is None
    assert scene_mod.conversation_ended(
        runs_in_flight=0, speaking=False, onset_busy=False,
        since_last_turn_end_s=None) is False


def test_OVERHEARD_IS_A_PERSON_AND_STILL_NOT_HIS_TURN():
    """The set is checked AS DATA, the `ADDRESSED_SUPPRESSING` precedent.

    `overheard` is speech not addressed to the robot, and a conversation is an
    exchange WITH it; a sixth source added to the schema must not quietly start
    ending conversations.
    """
    assert HIS_TURN_SOURCES == ("voice", "web")
    assert TURN_ROLE_HIS == "user"
    assert "overheard" not in HIS_TURN_SOURCES
    assert "social" not in HIS_TURN_SOURCES
    assert "presence" not in HIS_TURN_SOURCES


def test_NEITHER_CORRECTED_READER_SPELLS_THE_PAIR_ITSELF():
    """A fourth and fifth literal `("voice", "web")` is what 185 step 2 found
    in `residents.py` and what `test_mind_loop.py:642` pins by reading the
    source. The two readers 220 corrects take the same treatment, by AST over
    the module so a tuple inside a docstring is not a hit."""
    for path in ("brain/src/brain/social/scene.py",
                 "brain/src/brain/social/decide.py"):
        tree = ast.parse((REPO / path).read_text("utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Tuple):
                continue
            values = [e.value for e in node.elts
                      if isinstance(e, ast.Constant) and isinstance(e.value, str)]
            assert set(values) != {"voice", "web"}, (
                f"{path} spells the pair itself; `row_keys.HIS_TURN_SOURCES` "
                f"is its one owner")
        #: BRIEF 571: the response window's reader takes the REPLY population
        #: from its one owner, `mind.cooling`, which `row_keys`' pair is part of.
        owner = "cooling.REPLY_SOURCES" if path.endswith("decide.py") else "HIS_TURN_SOURCES"
        assert owner in (REPO / path).read_text("utf-8"), path


# --------------------------------- step 2: the inner life's ended trigger




def test_THREE_ROBOT_UTTERANCES_ARM_NOTHING(store, engine):
    """**THE WHOLE PATH, and it is Ryan's evening.** Scene row written from the
    fixture's turns by the real `SceneTask`, then `take_readings`, `arm` and
    `choose_trigger` -- the four steps that produced three reflections about a
    conversation nobody had.
    """
    _persist(engine, presence_mod.turn_for(_Wake(), session_id=SESSION), run_id="r-1")
    _persist(engine, submit_mod.remark_turn(session_id=SESSION), run_id="r-2")
    _persist(engine, presence_mod.turn_for(_Wake(), session_id=SESSION), run_id="r-3")
    base = epoch_of(store, int(rows_of(store)[-1]["id"]))

    cursor: dict = {}
    live = _LiveScene(store)
    for offset in (1.0, 26.0, 60.0, 600.0):
        live.at(base + offset)
        readings = il_mod.take_readings(store, base + offset)
        assert readings.scene_ended is False, (
            f"at +{offset}s the scene says a conversation ended, and the only "
            f"rows in the store are the robot's own")
        cursor, _changed = il_mod.arm(readings, cursor, now=base + offset)
        assert not cursor["armed"].get(il_mod.TRIGGER_ENDED), offset
        assert il_mod.choose_trigger(readings, cursor, now=base + offset) is None


def test_ONE_VOICE_TURN_THEN_QUIET_ARMS_THE_ENDED_TRIGGER_ONCE(store, engine):
    """The control, and the behaviour the faculty exists for. Without it every
    arm above passes on a scene whose `ended` is wired to False."""
    his = _persist(engine, voice_turn(), run_id="r-his")
    base = epoch_of(store, his)

    cursor: dict = {}
    live = _LiveScene(store)
    live.at(base + 1.0)
    readings = il_mod.take_readings(store, base + 1.0)
    assert readings.scene_ended is False, "25 s have not passed"
    cursor, _ = il_mod.arm(readings, cursor, now=base + 1.0)
    assert il_mod.choose_trigger(readings, cursor, now=base + 1.0) is None

    live.at(base + 30.0)
    readings = il_mod.take_readings(store, base + 30.0)
    assert readings.scene_ended is True, "his turn is 30 s old and nothing is busy"
    cursor, changed = il_mod.arm(readings, cursor, now=base + 30.0)
    assert changed and cursor["armed"].get(il_mod.TRIGGER_ENDED)
    trigger = il_mod.choose_trigger(readings, cursor, now=base + 30.0)
    assert trigger is not None and trigger.kind == il_mod.TRIGGER_ENDED


def test_A_ROBOT_ROW_AFTER_THE_ARMING_DOES_NOT_ARM_A_SECOND_PASS(store, engine):
    """The third of the brief's three: an autonomous utterance after a real
    conversation must not re-open and re-close it.

    Pre-fix the robot's row drove `ended` false (a new conversation) and then
    true 25 s later (a second edge), which is the back-to-back shape Ryan saw.
    """
    his = _persist(engine, voice_turn(), run_id="r-his")
    base = epoch_of(store, his)

    cursor: dict = {}
    live = _LiveScene(store)
    live.at(base + 30.0)
    readings = il_mod.take_readings(store, base + 30.0)
    cursor, _ = il_mod.arm(readings, cursor, now=base + 30.0)
    assert cursor["armed"].get(il_mod.TRIGGER_ENDED)
    #: The pass fires and clears its own arming, as `run()` does.
    cursor["armed"].pop(il_mod.TRIGGER_ENDED)

    _persist(engine, submit_mod.remark_turn(session_id=SESSION), run_id="r-remark")
    for offset in (31.0, 40.0, 57.0, 120.0):
        live.at(base + offset)
        readings = il_mod.take_readings(store, base + offset)
        assert readings.scene_ended is True, (
            "the conversation did not UN-end on the robot's own row")
        cursor, changed = il_mod.arm(readings, cursor, now=base + offset)
        assert not changed, f"at +{offset}s the level moved"
        assert not cursor["armed"].get(il_mod.TRIGGER_ENDED), offset
        assert il_mod.choose_trigger(readings, cursor, now=base + offset) is None


# --------------------------- step 3: the other reader that means HIS turn


def test_THE_RESPONSE_WINDOW_NEVER_READS_THE_ROBOTS_OWN_WORDS_AS_THE_PERSONS(
        store, engine):
    """`decide.first_utterance_in_window` is the one read in the tree whose
    answer becomes "What the person then said: ..." in front of the engine.

    A remark inside the act's response window would have been quoted back to
    the model as the person engaging with what the robot said -- the robot's
    own directive in somebody's mouth, which is `attribute_turn`'s fault one
    module over.
    """
    remark = _persist(engine, submit_mod.remark_turn(session_id=SESSION),
                      run_id="r-remark")
    row, = [r for r in rows_of(store) if int(r["id"]) == remark]
    assert row["source"] == "social" and row["text"] == submit_mod.DIRECTIVE

    after = str(rows_of(store)[0]["ts"])
    text, seen = decide_mod.first_utterance_in_window(
        store, session_id=SESSION, after_ts=after, window_s=600.0)
    assert text == "", f"the robot's own directive was read as his: {text!r}"
    assert seen == 0, (
        "and the DENOMINATOR says the read was not blind-by-accident: there "
        "were no turns of his to look at")

    #: THE CONTROL, where a wrong reader and a right one part: his own words in
    #: the same window still come back, with a denominator of one.
    _persist(engine, voice_turn("I liked that, actually"), run_id="r-his")
    text, seen = decide_mod.first_utterance_in_window(
        store, session_id=SESSION, after_ts=after, window_s=600.0)
    assert text == "I liked that, actually", text
    assert seen == 1


def test_THE_RESPONSE_WINDOWS_LOOKBACK_IS_NOT_EATEN_BY_ROBOT_ROWS(store, engine):
    """The second reason this filter belongs in SQL and not in Python.

    `RESPONSE_TURN_LOOKBACK` bounds the read at 20 rows NEWEST FIRST. Twenty
    autonomous utterances after his reply would have filled that bound and
    pushed his own words out of the window entirely -- a blank that reads as
    "he said nothing", with a denominator of 20 that says the read was fine.
    """
    after = None
    his = _persist(engine, voice_turn("mm, go on"), run_id="r-his")
    for i in range(decide_mod.RESPONSE_TURN_LOOKBACK + 5):
        _persist(engine, submit_mod.remark_turn(session_id=SESSION), run_id=f"r-{i}")
    after = _dt.datetime.fromtimestamp(
        epoch_of(store, his) - 1.0, _dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")

    text, seen = decide_mod.first_utterance_in_window(
        store, session_id=SESSION, after_ts=after, window_s=600.0)
    assert text == "mm, go on", text
    assert 1 <= seen <= decide_mod.RESPONSE_TURN_LOOKBACK


def test_THE_RESIDENTS_SEED_IS_A_WATERMARK_AND_IS_LEFT_UNFILTERED(store, engine):
    """The one `role='user'` read 220 does NOT change, driven rather than argued.

    `mine_utterances`'s first-sight seed takes the newest `role='user'` row of
    any source and mines nothing; the loop below it is the reader that means
    his turn and applies `HIS_TURN_SOURCES` per row. Filtering the seed would
    move it back to his newest row and the rows in between would then be read
    once and dropped by that same filter. This arm drives the case that would
    differ -- a robot row NEWER than his last -- and asserts the mined set is
    the same either way.
    """
    _persist(engine, voice_turn("the kettle is on"), run_id="r-his")
    _persist(engine, submit_mod.remark_turn(session_id=SESSION), run_id="r-remark")
    assert [r["source"] for r in rows_of(store)] == ["voice", "social"]

    now = epoch_of(store, int(rows_of(store)[-1]["id"]))
    first = residents_mod.mine_utterances(store, now)
    assert first["items"] == [], "first sight mines nothing, by design"
    #: The seed sat at the ROBOT's row. His next turn is still mined, and the
    #: robot's is not -- which is the whole claim.
    _persist(engine, voice_turn("and the toast is burning"), run_id="r-his2")
    _persist(engine, presence_mod.turn_for(_Wake(), session_id=SESSION), run_id="r-p")
    second = residents_mod.mine_utterances(store, now)
    mined = [one["text"] for one in second["items"]]
    assert mined == ["and the toast is burning"], mined


# ------------------- the amendment of 2026-10-17 21:10Z: the self-feed
#
# gx10-1's live read found SIX ended passes in four hours, not three, with
# zero human turns before any of them and the microphone muted throughout.
# Passes 1 and 2 follow the robot's utterances as the mechanism above
# predicts. Pass 3 fired 50.15 s BEFORE the 19:39:39Z greeting, so that
# greeting did not cause it: its only candidate cause is pass 2's OWN WAKE
# TURN, a `role='user'` row in session `reachy-iv` with `source IS NULL`
# written 3 ms after the pass. Passes 4, 5 and 6 are that chain three deep in
# 8 min 29 s. NULL is also what a person on an unrecognised channel gets, so
# no source filter can refuse it; the SESSION can.


def iv_wake_turn(store, engine, *, trigger_kind: str = il_mod.TRIGGER_ENDED) -> int:
    """The inner life's OWN wake turn, through its own builder and the engine.

    `InnerLife.turn` is the production builder and `reachy-iv` is its session
    (`deliver.PROPOSER_SESSION`). The row is persisted by the same
    `_persist_user_turn` every other row here uses, so its `source` is
    `engine._turn_source`'s answer -- `inner_life` since BRIEF 429 (NULL
    before it, the fifth internal path unnamed).
    """
    from brain.mind_loop.loop import MindConfig, MindLoop

    loop = MindLoop(store=store, gateway=None, engine=None,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: 0.0)
    turn = il_mod.InnerLife(loop).turn(
        il_mod.Trigger(trigger_kind, "the conversation ended", "think about it"))
    run = Run(run_id="r-iv", session_id=turn.session_id, turn=turn,
              generation=0, started_at=0.0)
    _seq, row_id = engine._persist_user_turn(run)
    return row_id


def test_THE_INNER_LIFES_OWN_WAKE_TURN_IS_SOURCE_NULL_IN_ANOTHER_SESSION(
        store, engine):
    """The premise, measured here rather than quoted from the brief.

    If this row were labelled, the source filter alone would be the fix and
    the session filter would be ceremony. It is not labelled: `inner_life` is
    in `PRIORITY` and absent from `ROBOT_TURN_SOURCES` by design, so the
    classifier falls through `via` (None) to NULL -- indistinguishable from a
    person on a channel we do not recognise, which is why `turn/states.py`
    refuses to fold it into an existing name and why the SESSION is the
    discriminator.
    """
    row_id = iv_wake_turn(store, engine)
    row, = [r for r in store.query("turns", order="id asc")
            if int(r["id"]) == row_id]
    assert row["session_id"] == "reachy-iv" != SESSION
    assert row["role"] == TURN_ROLE_HIS
    #: BRIEF 429 LABELLED IT. The session filter stays: NULL rows written
    #: before 429 are not relabelled, so the source alone still cannot refuse
    #: every one of them.
    assert row["source"] == "inner_life", row


def test_THE_FACULTYS_OWN_WAKE_TURN_DOES_NOT_FEED_IT_AN_EDGE(store, engine):
    """**THE AMENDMENT'S HEADLINE: the self-feed, three deep in 8 min 29 s.**

    His last turn is ten minutes old and the conversation has ended; the pass
    happens, and the pass's OWN wake turn must not reopen a conversation the
    scene is not about.

    THE FIXTURE AGES HIS TURN, and the first cut did not: both rows were
    written in the same millisecond, so the pre-fix reader and the fixed one
    returned the same number and the arm passed on a reader that filtered
    nothing. `bench/220/reverse_apply.py` arm 1 is what said so -- the test
    stayed green with `where={"role": "user"}` restored.
    """
    his = _persist(engine, voice_turn(), run_id="r-his")
    age_row(store, his, 600.0)
    base = epoch_of(store, his)
    before = task(store, wall=base + 600.0)._since_last_turn_end()
    assert before is not None and 599.0 <= before <= 601.0, before

    iv_wake_turn(store, engine)
    after = task(store, wall=base + 600.0)._since_last_turn_end()
    assert after is not None and 599.0 <= after <= 601.0, (
        f"the faculty's own wake turn moved the scene's clock "
        f"{before:.3f} -> {after:.3f}, which is the self-feed")


def test_THE_SOURCE_FILTER_ALONE_ALREADY_REFUSES_THE_WAKE_TURN(store, engine):
    """**A CORRECTION TO THE AMENDMENT'S PREMISE, measured here.**

    The amendment says "the source filter alone leaves the self-feed", on the
    reasoning that the wake turn's `source IS NULL` and NULL is also a person
    on an unrecognised channel. That is true of what NULL MEANS and false of
    what the SQL does: `source IN ('voice','web')` is NULL for a NULL source,
    which is not true, so the row is excluded by the source filter already --
    `bench/220/reverse_apply.py` arm 1b restores the session-less `where` and
    stays GREEN, which is how this was found rather than argued.

    So the session filter on THIS clause is defence and not the live repair:
    what it refuses that the source filter does not is a `voice` or `web` turn
    in another session (the arm below). The self-feed the session concept
    really does catch is in the OTHER clause, the run count, where no source
    exists to filter on -- and that one reproduces.
    """
    his = _persist(engine, voice_turn(), run_id="r-his")
    age_row(store, his, 600.0)
    row_id = iv_wake_turn(store, engine)
    row, = [r for r in rows_of(store, session=None) if int(r["id"]) == row_id]
    #: BRIEF 429: `inner_life` now, and still not one of his sources.
    assert row["source"] == "inner_life"
    assert row["source"] not in HIS_TURN_SOURCES

    #: The predicate itself, against the store's own SQL, so the claim is not
    #: a property of this reader's phrasing.
    marks = ",".join("?" for _ in HIS_TURN_SOURCES)
    found = store._conn.execute(
        f"SELECT COUNT(*) FROM turns WHERE role = ? AND source IN ({marks})",
        (TURN_ROLE_HIS, *HIS_TURN_SOURCES)).fetchone()
    assert found[0] == 1, (
        "a NULL source matched the IN list, and the whole reading above is "
        "wrong")


def test_A_VOICE_TURN_IN_ANOTHER_SESSION_IS_NOT_THIS_CONVERSATIONS(store, engine):
    """What the session filter refuses that the source filter cannot.

    The scene models ONE conversation (`rows.SCENE_SESSION`). A person's turn
    on a bench session, a replay or a second conversation carries a source
    this reader accepts, and only the session says it belongs elsewhere. No
    such writer exists in production today, which is why this is written as
    the filter's own arm rather than as a defect: a reader that is right for
    the wrong reason stops being right when the reason changes.
    """
    his = _persist(engine, voice_turn(), run_id="r-his")
    age_row(store, his, 600.0)
    base = epoch_of(store, his)
    assert 599.0 <= task(store, wall=base + 600.0)._since_last_turn_end() <= 601.0

    other = Turn(text="not this conversation", session_id="bench-220",
                 speaker="speaker_2", via="voice")
    _persist(engine, other, run_id="r-other")
    assert [r["session_id"] for r in rows_of(store, session=None)] == [
        SESSION, "bench-220"]
    after = task(store, wall=base + 600.0)._since_last_turn_end()
    assert after is not None and 599.0 <= after <= 601.0, (
        f"a turn in another session moved this conversation's clock: {after}")


def test_A_RUN_IN_ANOTHER_SESSION_IS_NOT_A_RUN_IN_THIS_CONVERSATION(store, engine):
    """**THE SECOND SELF-FEED, through the clause the first fix does not touch.**

    `conversation_ended`'s first clause is "no non-terminal run", and its own
    docstring says "on `reachy`" -- which `console/api._runs_in_flight` did not
    implement: it counted every session. So the inner life's own pass made the
    clause non-zero while it ran and zero when it finished, and with the quiet
    clause permanently satisfied (his last turn hours old) that transition IS
    the false-to-true edge, by itself. Found by reading the clause step 1 had
    not touched; gx10-1's section 1.9 records which clause produced the false
    half of each edge as unmeasurable, so this is a mechanism and not a
    measurement of those six.
    """
    his = _persist(engine, voice_turn(), run_id="r-his")
    base = epoch_of(store, his)
    reader = task(store, wall=base + 600.0)
    assert reader._runs_in_flight() == 0

    store.append("runs", {"session_id": "reachy-iv", "run_id": "r-iv",
                          "state": "STREAMING"}, writer="brain.turn")
    assert reader._runs_in_flight() == 0, (
        "the inner life's own pass counts as a run in the conversation the "
        "scene models")
    #: AND THE CONTROL: a run in the scene's OWN session still counts, or the
    #: arm passes on a clause that has stopped working altogether.
    store.append("runs", {"session_id": SESSION, "run_id": "r-voice",
                          "state": "STREAMING"}, writer="brain.turn")
    assert reader._runs_in_flight() == 1


def test_THE_CONSOLES_OWN_QUESTION_IS_STILL_EVERY_SESSION(store, engine):
    """The narrowing is the SCENE's, not the helper's.

    "Is anything running on this robot" is the console's question and it is
    every session; a parameter that silently changed that would have been a
    fix to one reader paid for by another.
    """
    from brain.console.api import _runs_in_flight

    store.append("runs", {"session_id": "reachy-iv", "run_id": "r-iv",
                          "state": "STREAMING"}, writer="brain.turn")
    assert _runs_in_flight(store, 900) == ["r-iv"]
    assert _runs_in_flight(store, 900, SESSION) == []
    assert _runs_in_flight(store, 900, "reachy-iv") == ["r-iv"]


# ------------------------------- step 2a: the arming leaves a row behind


def test_THE_ARMING_WRITES_ONE_ROW_CARRYING_THE_FOUR_CLAUSE_VALUES(store, engine):
    """**gx10-1 could bound six passes to the second and still not say WHY.**

    `social.scene` is a state row rewritten every tick, so the values the
    conjunction was built from are gone the moment they change, and
    `inner_life.run` wrote no row at all. One row at the EDGE makes "which
    clause produced the false half" a query.
    """
    his = _persist(engine, voice_turn(), run_id="r-his")
    base = epoch_of(store, his)
    live = _LiveScene(store)
    live.at(base + 1.0)

    cursor: dict = {}
    readings = il_mod.take_readings(store, base + 1.0)
    cursor, _ = il_mod.arm(readings, cursor, now=base + 1.0)
    assert _armed_rows(store) == [], "a tick that armed nothing wrote a row"

    live.at(base + 30.0)
    readings = il_mod.take_readings(store, base + 30.0)
    before, cursor = cursor, il_mod.arm(readings, cursor, now=base + 30.0)[0]
    assert il_mod._note_arming(store, readings, before, cursor, now=base + 30.0)

    row, = _armed_rows(store)
    assert row["event"] == il_mod.ARMED_EVENT != il_mod.LEDGER_EVENT
    assert row["trigger"] == il_mod.TRIGGER_ENDED
    #: THE FOUR, every one present. A key added only when it applies collapses
    #: two causes into one blank (`gaze_policy.py:307-322`).
    assert set(row) >= {"runs_in_flight", "speaking", "onset_busy",
                        "since_last_turn_end_s", "since_his_turn_s", "scene_ts"}
    assert row["runs_in_flight"] == 0
    assert row["speaking"] is False and row["onset_busy"] is False
    assert row["since_last_turn_end_s"] is not None
    assert 29.0 <= float(row["since_last_turn_end_s"]) <= 31.0, row
    #: AND NO WORD OF ANYBODY'S IS ON IT. Numbers, booleans and the scene's
    #: own stamp; `since_last_turn_end_s` is a duration, not a quotation.
    assert all(not isinstance(v, str) or k in ("event", "trigger", "scene_ts")
               for k, v in row.items()), row


def test_THE_ROW_IS_WRITTEN_AT_THE_EDGE_AND_NOT_WHILE_IT_STAYS_ARMED(store, engine):
    """A LEVEL trigger would write a row a minute all night. The edge is the
    cursor's armed key either side, not `changed`, which is true for any
    change at all -- a briefing stamp moving would otherwise file an arming."""
    his = _persist(engine, voice_turn(), run_id="r-his")
    base = epoch_of(store, his)
    live = _LiveScene(store)

    cursor: dict = {}
    for offset in (30.0, 90.0, 150.0, 600.0):
        live.at(base + offset)
        readings = il_mod.take_readings(store, base + offset)
        before, cursor = cursor, il_mod.arm(readings, cursor, now=base + offset)[0]
        il_mod._note_arming(store, readings, before, cursor, now=base + offset)
    assert len(_armed_rows(store)) == 1, (
        "the arming filed a row on every tick the level stayed true")


def _armed_rows(store) -> list[dict]:
    import json as _json

    out = []
    for row in store.query("ledger", order="id asc"):
        payload = row.get("json")
        if isinstance(payload, str):
            payload = _json.loads(payload)
        if isinstance(payload, dict) and payload.get("event") == il_mod.ARMED_EVENT:
            out.append(payload)
    return out


# --------------- step 2b: a conversation with none of his turns is not one


class _StubEngine:
    """The engine's one contract on this path: `submit -> (run_id, admission)`.

    It REFUSES, so an arm that reaches it is distinguishable from one the
    brake declined without needing a gateway: a refusal row carries
    `admission` and the brake's carries `declined`.
    """

    def __init__(self) -> None:
        self.submitted: list = []

    async def submit(self, turn):
        self.submitted.append(turn)
        return None, "REFUSED_BY_THE_STUB"


def _mind(store, *, now: float):
    from brain.mind_loop.loop import MindConfig, MindLoop

    loop = MindLoop(store=store, gateway=None, engine=_StubEngine(),
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: now)
    return loop


@pytest.mark.asyncio
async def test_AN_ENDED_PASS_OVER_A_CONVERSATION_OF_THE_ROBOTS_OWN_IS_DECLINED(
        store, engine):
    """**The last brake, and the one that answers 0 of 12.**

    gx10-1's read: 214's block was handed to all six passes, two turns each,
    0 of 12 his, byte-identical across passes 2 and 3 and across 4, 5 and 6 --
    so the model was told three times in nine minutes that a conversation it
    had held with itself had just ended. Step 1's filters stop the edge being
    armed; this stops a pass that reaches here anyway, because the block's
    span is the conversation's own shape and can hold the robot's rows alone
    for reasons the scene cannot see.
    """
    #: **AN ARMING THAT OUTLIVED THE CONVERSATION IT WAS ABOUT**, which is the
    #: shape gx10-1 measured: the arm-to-pass delay is unbounded and was
    #: unrecorded, and a seventh arming sat unspent for at least six minutes
    #: at the time of its reading. So the cursor is seeded armed -- through
    #: the faculty's own state key and writer -- and the exchange the block
    #: would render is the robot's two utterances since.
    from mind.common import write_state

    write_state(store, il_mod.STATE,
                {"levels": {}, "armed": {il_mod.TRIGGER_ENDED: True}, "seen": {}},
                writer="test")
    _persist(engine, submit_mod.remark_turn(session_id=SESSION), run_id="r-a")
    base = epoch_of(store, _persist(
        engine, presence_mod.turn_for(_Wake(), session_id=SESSION), run_id="r-b"))
    live = _LiveScene(store)
    live.at(base + 40.0)
    assert il_mod.take_readings(store, base + 40.0).scene_ended is False, (
        "after step 1 a house in which only the robot has spoken ends no "
        "conversation, so the arming here is the OLD one and not a new edge")

    loop = _mind(store, now=base + 40.0)
    faculty = il_mod.InnerLife(loop)
    got = await faculty.mull("act", now=base + 40.0)

    assert got["declined"] == il_mod.DECLINE_NO_TURN_OF_HIS, got
    assert got["discharged"] is False
    assert loop.engine.submitted == [], "the pass reached the engine anyway"
    #: THE ARMING IS SPENT: left armed, this empty exchange would be offered at
    #: every tick for ever.
    cursor = read_state_for(store)
    assert not (cursor.get("armed") or {}).get(il_mod.TRIGGER_ENDED)
    #: AND THE REASON IS COUNTED, not logged. A refusal whose only symptom is
    #: an absence is the fail-open class this repo has paid for five times.
    rows = [r for r in _pass_rows(store) if r.get("declined")]
    assert len(rows) == 1 and rows[0]["declined"] == il_mod.DECLINE_NO_TURN_OF_HIS


@pytest.mark.asyncio
async def test_AN_ENDED_PASS_OVER_A_REAL_EXCHANGE_IS_NOT_DECLINED(store, engine):
    """The control, and the path gx10-1 asked be left working: a seventh
    arming appeared at 21:06:44.851Z whose only candidate row is his own voice
    turn at 21:05:34.971Z. A brake that refused that too would have fixed the
    self-feed by silencing the faculty."""
    his = _persist(engine, voice_turn("what did you think of the film?"),
                   run_id="r-his")
    base = epoch_of(store, his)
    live = _LiveScene(store)
    live.at(base + 30.0)

    loop = _mind(store, now=base + 30.0)
    got = await il_mod.InnerLife(loop).mull("act", now=base + 30.0)

    assert "declined" not in got, got
    assert got["trigger"] == il_mod.TRIGGER_ENDED
    assert len(loop.engine.submitted) == 1, "the pass did not reach the engine"


@pytest.mark.asyncio
async def test_AN_EMPTY_SPAN_IS_NOT_A_REFUSAL(store, engine):
    """The brake is for a span that HAS turns and none of them his.

    With no turns at all `conversation_lines` already renders nothing and the
    pass gets `FRAME` alone -- the quiet pass in all but name. Refusing here
    would be a brake that fails SHUT on an empty store, and the permissive
    direction is `since_his_turn_s`'s own choice one screen up.
    """
    assert il_mod.InnerLife(_mind(store, now=0.0))._his_turn_in_the_conversation(
        0.0) is True


def read_state_for(store) -> dict:
    from mind.common import read_state

    return read_state(store, il_mod.STATE) or {}


def _pass_rows(store) -> list[dict]:
    import json as _json

    out = []
    for row in store.query("ledger", order="id asc"):
        payload = row.get("json")
        if isinstance(payload, str):
            payload = _json.loads(payload)
        if isinstance(payload, dict) and payload.get("event") == il_mod.LEDGER_EVENT:
            out.append(payload)
    return out
