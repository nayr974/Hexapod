"""BRIEF 330, decision 128: the pass's last thought, in one line, in the next
prompt -- woven in as a distinct internal thought and never as a turn.

Ryan's own words (decision 128): *"Can we include a very short summery of the
last internal thought in the next reply prompt? I can appear woven in the
conversation log as a distinct internal thought perhaps?"*

The fact this exists against: the inner life runs on its own hidden session
(`reachy-iv`), the live prompt's history is scoped to HIS session and recall
refuses to cross sessions, so nothing of a pass reaches the next turn except
its effects on state -- the pass's own thinking is lost to the conversation.

THREE CLAIMS, AND EACH IS DRIVEN RATHER THAN COMMENTED:

1. RENDERED ONCE. Two consecutive assemblies are driven over one real store
   and BOTH are read: the block is in the first tail and gone from the second
   once the robot's reply has landed. Nothing here reads a flag that was
   supposed to prevent the second render.
2. ONLY WHEN NEWER THAN THE LAST ASSISTANT TURN. Both sides of that comparison
   are named: the thought's `at` on `state.mind.inner_life.last_thought`, and
   `SessionHistory.last_turn_at`, which `append_rows` sets from the terminal
   assistant row of THIS session. Four states, each its own arm -- newer,
   older, no thought at all, and no assistant turn yet -- because "no thought"
   is not "a thought that is stale" and a union of the cases would pass on a
   reader that cannot tell them apart.
3. NEVER A `turns` ROW. The arm counts rows and is SEEN TO CATCH ONE: the same
   checker is run against a planted row, so "none" is a measurement and not a
   convention.

**TIMING IS DERIVED FROM THE ROWS THE TEST SEEDS** (CLAUDE.md: a date literal
in a test is a fuse). The store stamps `turns.ts` with its own clock, so every
instant below is that stamp plus or minus an offset, and the assembler is
driven with the same derived `now`.
"""

from __future__ import annotations

import asyncio
import json
import pathlib
import time

import pytest
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.blocks import as_epoch
from brain.context.history import HistorySource
from brain.gateway import TextDelta
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.turn import ManualClock, RunEngine
from mind.common import read_state, write_state

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
#: HIS session, which is the one the prompt is built for. The pass's own
#: session is `reachy-iv` and is a different transcript entirely.
SESSION = "reachy"
#: The clock the mind loop is built with, for the pass-side arms. The state
#: row's `at` is asserted against THIS value rather than against a literal.
PASS_NOW = 1_788_000_000.0

THOUGHT_TEXT = "The kettle in that kitchen is the loudest thing he owns."
#: One pass's output: the grammar lines the faculty already parses, closed by
#: the one line 330 adds.
#: BRIEF 957: each line says what it rests on; a guess is kept marked.
WITH_THOUGHT = "\n".join([
    "NOTE he mentioned the kettle again [rests: guess]",
    "IDEA ask him about the kettle | pause_after_speech",
    f"THOUGHT {THOUGHT_TEXT} [rests: guess]",
])
KEPT = f"(my guess) {THOUGHT_TEXT}"
WITHOUT_THOUGHT = "\n".join([
    "NOTE he mentioned the kettle again [rests: guess]",
    "IDEA ask him about the kettle | pause_after_speech",
])


@pytest.fixture
def store(tmp_path):
    #: NOT `hexapod.db`: gx10-2 has no brain store and must never have a file
    #: by that name (CLAUDE.md, the live-tree rule).
    with Store.open(tmp_path / "bench-330.db") as s:
        yield s


def stub_tokens(text: str) -> int:
    """`bench/03/loadgen.py`'s convention, as the other prompt tests use it."""
    return int(round(len(text.split()) / 0.75))


# =====================================================================
# the pass: one closing line, on the row and on the state
# =====================================================================


class ScriptedGateway:
    """`stream_turn` yields the deltas given for each successive request."""

    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        reply = self.replies.pop(0) if self.replies else ""
        return self._run(reply)

    async def _run(self, reply):
        if reply is None:
            await asyncio.Event().wait()
        if reply:
            yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


def make_loop(store, *, reply: str):
    """A mind loop over a real `RunEngine` with a scripted gateway.

    Nothing reaches the robot: the pass runs on `reachy-iv`, the sink is a
    lambda, and the store is a tmp_path file.
    """
    engine = RunEngine(store=store, gateway=ScriptedGateway(reply),
                       broadcast=lambda s, f: None, clock=ManualClock(1000.0),
                       merge_window_s=0.0)
    return MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True),
                    clock=lambda: PASS_NOW, asleep=None)


def pass_rows(store) -> list[dict]:
    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", order="id asc")]
    return [r for r in rows if r.get("event") == il.LEDGER_EVENT]


@pytest.mark.asyncio
async def test_a_pass_that_closes_with_a_THOUGHT_line_carries_it_as_a_gist(store):
    """THE GIST, on the pass's own ledger row and on the faculty's state row.

    One pass, through the real engine. The quiet trigger, because an empty
    store arms nothing: this arm is about the closing line and not about which
    observation opened the pass.
    """
    loop = make_loop(store, reply=WITH_THOUGHT)
    got = await il.InnerLife(loop).mull("act")

    assert got["gist"] == KEPT, "the pass reports what it thought"
    (row,) = pass_rows(store)
    assert row["gist"] == KEPT, "and the row carries it"
    assert row["effects"]["NOTE"] == 1, "the effects are untouched by the line"

    state = read_state(store, il.STATE) or {}
    thought = state["last_thought"]
    assert thought["text"] == KEPT
    assert thought["trigger"] == got["trigger"]
    #: THE CLOCK THE LOOP WAS BUILT WITH, never a literal.
    assert as_epoch(thought["at"]) == pytest.approx(PASS_NOW)
    #: The cursor's own survival of this write is driven in
    #: `test_the_writer_writes_one_state_row_and_no_turns_row_and_the_arm_catches_one`
    #: below, where a cursor exists to survive: an empty store arms nothing, so
    #: this pass's row is the thought alone.
    assert set(state) == {"last_thought"}, state


@pytest.mark.asyncio
async def test_a_pass_with_no_THOUGHT_line_has_no_gist_and_none_is_synthesised(store):
    """A pass that wrote no closing line says so, and NOTHING is invented.

    The effects are right there to summarise and that is exactly what must not
    happen: a synthesised thought would read to the model as the robot's own
    voice while being this file's prose.
    """
    #: **THE TWO CASES, THROUGH ONE INSTRUMENT, COMPARED CASE BY CASE.** Two
    #: passes over one store: the first wrote no closing line, the second did.
    #: Asserting only the first would be the vacuous half -- a brain with no
    #: gist machinery at all passes it -- and asserting the union ("one of them
    #: has a gist") would pass on a reader that cannot tell them apart.
    loop = make_loop(store, reply=WITHOUT_THOUGHT)
    quiet = await il.InnerLife(loop).mull("act")

    assert quiet.get("gist") in (None, ""), quiet
    (row,) = pass_rows(store)
    assert "gist" not in row, "absent, not empty: the row says it wrote none"
    assert row["effects"]["NOTE"] == 1, "and the pass still happened"
    state = read_state(store, il.STATE) or {}
    assert "last_thought" not in state
    for word in ("kettle", "mentioned"):
        assert word not in json.dumps(state), f"{word} was synthesised"

    #: THE SAME DRIVER, THE SAME STORE, ONE LINE MORE.
    spoken = await il.InnerLife(make_loop(store, reply=WITH_THOUGHT)).mull("act")
    assert spoken["gist"] == KEPT
    before, after = pass_rows(store)
    assert "gist" not in before and after["gist"] == KEPT
    assert (read_state(store, il.STATE) or {})["last_thought"]["text"] \
        == KEPT


@pytest.mark.asyncio
async def test_a_pass_with_no_line_leaves_the_PREVIOUS_thought_where_it_was(store):
    """The row is not cleared by a pass that had nothing to add.

    Leaving it is the honest state and it costs nothing: a thought older than
    the last assistant turn renders nothing anyway, which is the prompt-side
    arm below. Clearing it would be a second writer of the same field.
    """
    il.note_thought(store, "An older thought of mine.", trigger="quiet",
                    now=PASS_NOW - 600)
    before = (read_state(store, il.STATE) or {})["last_thought"]
    loop = make_loop(store, reply=WITHOUT_THOUGHT)
    await il.InnerLife(loop).mull("act")
    assert (read_state(store, il.STATE) or {})["last_thought"] == before


@pytest.mark.parametrize("line", ["THOUGHT", "THOUGHT   ", "THOUGHT \t"])
def test_a_THOUGHT_line_with_no_words_is_no_thought(line):
    """A MISSING LINE AND AN EMPTY ONE ARE DIFFERENT INPUTS AND ONE OUTCOME.

    The model writing the keyword and nothing after it is not a thought, so the
    parser answers `""` -- the same answer it gives for an output with no
    THOUGHT line at all. The DIFFERENCE is kept one layer down: nothing is
    written, so `state.mind.inner_life` carries no `last_thought` KEY in either
    case, which is what the prompt side tells apart from a stale one.
    """
    assert il.deliver.parse_thought(f"NOTE something\n{line}") == ""


def test_the_closing_line_is_the_LAST_one_and_is_bounded():
    """The frame asks for one line and the parser takes the last, PROPOSE's own
    rule: a model that restates it must not have its first draft kept."""
    text = "THOUGHT first draft\nNOTE unrelated\nTHOUGHT the one it settled on"
    assert il.deliver.parse_thought(text) == "the one it settled on"
    long = "x" * 400
    assert len(il.deliver.parse_thought(f"THOUGHT {long}")) \
        == il.deliver.THOUGHT_MAX_CHARS


def test_the_frame_asks_for_the_closing_line_and_says_what_it_is_for():
    """A line the frame never asks for is a line no pass writes."""
    assert "THOUGHT" in il.FRAME
    assert il.deliver.THOUGHT_MAX_CHARS == 160
    assert "160" in il.FRAME, "the frame states the bound it is parsed with"


# =====================================================================
# never a `turns` row -- and the arm is seen to catch one
# =====================================================================


def turns_carrying(store, text: str) -> list[int]:
    """THE ARM. Every `turns` row whose text carries `text`, by row id.

    A negative wants a checker that would see the violation. This one is run
    against a planted row in the test below, so "no row carries the thought" is
    a reading and not a convention.
    """
    return [int(r["id"]) for r in store.query("turns", order="id asc")
            if text and text in str(r.get("text") or "")]


def test_the_writer_writes_one_state_row_and_no_turns_row_and_the_arm_catches_one(store):
    """330's writer touches `state` and nothing else.

    A thought is not a turn: a `turns` row would put it in the history region,
    in conversational recall and in the robot's own transcript as something
    that was said -- which is the one thing decision 128 asks it not to be.
    """
    assert turns_carrying(store, THOUGHT_TEXT) == [], "nothing to start with"
    #: A REAL CURSOR TO SURVIVE THE WRITE, built by the faculty's own arming
    #: writer over a real scene row -- never a hand-written dict, which would
    #: agree with whatever this file invented (the shape of this directory's
    #: own first defect, `test_inner_life.py`'s opening note).
    write_scene(store, ended=True)
    cursor, changed = il.arm(il.take_readings(store, PASS_NOW), {}, now=PASS_NOW)
    assert changed and cursor["levels"] == {"ended": True}
    write_state(store, il.STATE, cursor, writer=il.WRITER)

    il.note_thought(store, THOUGHT_TEXT, trigger="quiet", now=PASS_NOW)
    kept = read_state(store, il.STATE) or {}
    #: READ-MODIFY-WRITE: the thought lands on the row the trigger cursors live
    #: on, so a writer that replaced the payload rather than updating it would
    #: blind every trigger -- the ended edge would fire again on an exchange
    #: already thought about.
    assert kept["levels"] == {"ended": True} and kept["armed"] == cursor["armed"]

    assert list(store.query("turns", order="id asc")) == [], \
        "the writer wrote a turns row"
    assert turns_carrying(store, THOUGHT_TEXT) == []
    assert (read_state(store, il.STATE) or {})["last_thought"]["text"] == THOUGHT_TEXT

    #: SEEN TO CATCH IT. The same checker, over a row that does what the rule
    #: forbids -- so the empty lists above are measurements of a store the
    #: query can read, not of a query that reads nothing.
    planted = store.append("turns", {"session_id": SESSION, "role": "assistant",
                                     "text": f"I think {THOUGHT_TEXT}"},
                           writer="test")
    assert turns_carrying(store, THOUGHT_TEXT) == [planted]


@pytest.mark.asyncio
async def test_a_pass_puts_no_turn_of_its_own_on_HIS_session(store):
    """The pass runs on its own hidden session; HIS transcript gains nothing.

    Asserted on the live session by name rather than on the table as a whole,
    because the engine persists every run it drives -- including the pass's own
    -- and those rows are `reachy-iv`'s, where the live prompt's history and
    recall cannot reach them.
    """
    loop = make_loop(store, reply=WITH_THOUGHT)
    await il.InnerLife(loop).mull("act")

    #: THE LINE DID REACH THE BRAIN -- on the state row the prompt reads, which
    #: is what makes the absence below a reading about ROUTE and not about a
    #: pass that produced nothing.
    assert (read_state(store, il.STATE) or {})["last_thought"]["text"] \
        == KEPT
    his = [r for r in store.query("turns", order="id asc")
           if str(r["session_id"]) == SESSION]
    assert his == [], f"the pass wrote on his session: {his}"

    #: **AND THE ROWS THAT DO CARRY IT ARE THE PASS'S OWN, ON `reachy-iv`.**
    #: Named rather than passed over: the engine persists every run it drives,
    #: so a pass has always written a `user` row (its observation) and an
    #: `assistant` row (its whole output, THOUGHT line included) on the hidden
    #: session -- pre-330 behaviour that 330 neither adds to nor needs. The
    #: live prompt's history region and recall are per session
    #: (`assembly.refresh_history`, and recall refuses to cross sessions), so
    #: they cannot reach them. The non-empty assertion is what stops this arm
    #: from comparing one empty list with another.
    carried = turns_carrying(store, THOUGHT_TEXT)
    assert carried, "the pass's own rows are where the line is, and they exist"
    assert {str(r["session_id"]) for r in store.query("turns", order="id asc")
            if int(r["id"]) in carried} == {il.deliver.PROPOSER_SESSION}


# =====================================================================
# the prompt: the tail block, and the comparison it turns on
# =====================================================================


def write_scene(store, *, ended: bool) -> None:
    """`social.scene` as `brain/social/scene.py` builds it, so the arming
    cursor these arms lean on is the real one. The stamp is derived from the
    clock the arms use, never typed (CLAUDE.md: a date literal is a fuse)."""
    from brain.social import scene as scene_mod
    from mind.common import iso

    store.set("state", "social.scene", {"json": scene_mod.scene_row(
        people=[], ts=iso(PASS_NOW),
        conversation=scene_mod.conversation_block(
            runs_in_flight=0 if ended else 1, speaking=False, onset_busy=False,
            since_last_turn_end_s=600.0 if ended else 1.0, muted=False))},
        writer="test")


def a_moment_later() -> float:
    """The box's clock, ten milliseconds on. Returns the instant.

    **WHY A REAL MOMENT HAS TO PASS.** The store stamps `turns.ts` itself, to
    the MILLISECOND, and takes no time from a caller -- so the thought's own
    instant has to be a real one lying BETWEEN two rows, and an instant read
    in the same millisecond as the row just written is not between anything.
    The first version of these arms dated the thought `turn_at + 60`, which is
    newer than every row the test could then append, and the "rendered once"
    arm passed on a reader that compared nothing. The second dated it
    `time.time()` read in the row's own millisecond, and `iso()` truncating to
    milliseconds made the two EQUAL -- shown once by the renderer refusing it.
    Both are recorded here because each looked right.
    """
    time.sleep(0.01)
    return time.time()


def seeded(store, *, said: str = "is the kettle boiled",
           replied: str = "not yet, nearly") -> float:
    """One exchange of HIS, through the real store. Returns the assistant row's
    own epoch -- every instant in these arms is derived from it."""
    store.append("turns", {"session_id": SESSION, "role": "user", "text": said,
                           "speaker": "Ryan", "run_id": "r0"}, writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant",
                           "text": replied, "run_id": "r0"}, writer="test")
    rows = [r for r in store.query("turns", order="id asc")
            if str(r["role"]) == "assistant"]
    at = as_epoch(rows[-1]["ts"])
    assert at is not None, "the store stamped the row it just wrote"
    return float(at)


def assembler(store) -> ContextAssembler:
    return ContextAssembler(PROMPTS, count_tokens=stub_tokens,
                            live=LiveBlockSource(store, count_tokens=stub_tokens),
                            history=HistorySource(store))


def tail_of(ctx) -> str:
    return ctx.messages[-1]["content"]


def test_a_thought_newer_than_his_last_reply_is_rendered_ONCE(store):
    """THE WHOLE CLAIM, DRIVEN: two consecutive assemblies, both read.

    The second is not asserted from a flag -- there is no flag. The thought is
    newer than the last assistant turn on the first build and older than it on
    the second, because the robot replied in between, and that is the only
    thing holding the line to one appearance.
    """
    turn_at = seeded(store)
    #: **THE THOUGHT'S INSTANT IS THE BOX'S CLOCK, READ HERE**, between his
    #: reply and the robot's next one -- not an offset from `turn_at`. The
    #: store stamps `turns.ts` with its own clock and will not take one, so a
    #: thought dated `turn_at + 60` would still be NEWER than a reply appended
    #: a millisecond later and this arm would pass on a reader that never
    #: compares anything. (That is this test's own first version, and it
    #: passed.)
    at = a_moment_later()
    assert at > turn_at, "the exchange is behind us"
    il.note_thought(store, THOUGHT_TEXT, trigger="quiet", now=at)
    #: **THE AGE IS DERIVED FROM THE STAMP THE ROW CARRIES, NOT FROM `at`.**
    #: `iso()` rounds `at` to the microsecond before cutting it to the
    #: millisecond, so the stored `at` can be up to half a microsecond LATER
    #: than the wall-clock reading; `at + 60` was then 59.9999995 s past the
    #: stamp and rendered "less than a minute ago" (about 4 in 10,000 runs; a
    #: full suite caught it). Sixty seconds past the stamp itself is exact.
    stamped = as_epoch((read_state(store, il.STATE) or {})["last_thought"]["at"])
    assert stamped is not None and stamped > turn_at
    asm = assembler(store)
    asm.align(stub_tokens)

    first = asm.build("and now", now=stamped + 60, speaker="Ryan",
                      session_id=SESSION)
    assert THOUGHT_TEXT in tail_of(first)
    from brain.context import blocks

    assert blocks.THOUGHT_HEADER in tail_of(first)
    assert "1 minute ago" in tail_of(first), "its age, in minutes"
    assert "thought" in first.slot_names

    #: THE ROBOT REPLIES. One assistant row, which is what moves
    #: `SessionHistory.last_turn_at` past the thought -- the only thing in this
    #: brain that spends a thought.
    a_moment_later()
    store.append("turns", {"session_id": SESSION, "role": "user",
                           "text": "and now", "speaker": "Ryan",
                           "run_id": "r1"}, writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant",
                           "text": "it just boiled", "run_id": "r1"},
                 writer="test")
    second = asm.build("thanks", now=at + 120, speaker="Ryan",
                       session_id=SESSION)
    assert asm.histories[SESSION].last_turn_at > at, \
        "the reply the store stamped is later than the thought"

    assert THOUGHT_TEXT not in tail_of(second), \
        "the same thought came back on the next turn"
    assert blocks.THOUGHT_HEADER not in tail_of(second)
    assert "thought" not in second.slot_names
    #: AND THE SECOND TAIL IS A REAL TAIL. Without this the arm above passes on
    #: a build that rendered nothing at all.
    assert "## Now" in tail_of(second) and "thanks" in tail_of(second)


def test_a_thought_older_than_his_last_reply_renders_nothing(store):
    """A thought from BEFORE the robot last spoke has already had its turn.

    The rest of the tail is asserted present, so "nothing" is the block's
    absence and not the build's.
    """
    turn_at = seeded(store)
    il.note_thought(store, THOUGHT_TEXT, trigger="quiet", now=turn_at - 60)
    asm = assembler(store)
    asm.align(stub_tokens)
    ctx = asm.build("and now", now=turn_at + 120, speaker="Ryan",
                    session_id=SESSION)
    assert THOUGHT_TEXT not in tail_of(ctx)
    assert "thought" not in ctx.slot_names
    assert "## Now" in tail_of(ctx) and "and now" in tail_of(ctx)


def test_no_thought_at_all_is_not_the_same_as_a_stale_one(store):
    """THE TWO ABSENCES, TOLD APART AT THE SEAM THAT READS THEM.

    Both render nothing, and they are different facts: no `last_thought` key
    means no pass has written one, while a key whose text is empty means a
    writer wrote nothing -- which this brain never does (the parser answers
    `""` and nothing is written). The reader answers None for the first and
    refuses the second, and the rendering is empty either way.
    """
    from brain.context import blocks

    turn_at = seeded(store)
    live = LiveBlockSource(store, count_tokens=stub_tokens)
    #: 1. NO ROW AT ALL.
    assert live.last_thought() is None
    #: 2. THE ROW, WITH NO THOUGHT ON IT.
    write_state(store, il.STATE, {"levels": {"ended": True}}, writer="test")
    assert live.last_thought() is None, "a cursor row with no thought is none"
    #: 3. A THOUGHT WHOSE TEXT IS EMPTY -- a row only a future writer could
    #: make, and it is READ (a mapping, not None) and REFUSED at the render.
    write_state(store, il.STATE,
                {"levels": {}, "last_thought": {"text": "  ", "at": turn_at + 60,
                                                "trigger": "quiet"}},
                writer="test")
    assert live.last_thought() == {"text": "  ", "at": turn_at + 60,
                                  "trigger": "quiet"}
    assert blocks.render_thought(live.last_thought(), now=turn_at + 120,
                                 last_turn_at=turn_at) == ""
    #: 4. AND A THOUGHT WITH NO `at` CANNOT BE COMPARED, so it is not shown.
    assert blocks.render_thought({"text": THOUGHT_TEXT}, now=turn_at + 120,
                                 last_turn_at=turn_at) == ""

    asm = assembler(store)
    asm.align(stub_tokens)
    ctx = asm.build("and now", now=turn_at + 120, speaker="Ryan",
                    session_id=SESSION)
    assert "thought" not in ctx.slot_names


def test_a_thought_with_no_assistant_turn_yet_is_shown(store):
    """THE FOURTH STATE: a session the robot has not answered in yet.

    `SessionHistory.last_turn_at` is None there -- no terminal turn -- and the
    comparison has no right-hand side. It is shown: nothing has carried it yet,
    which is the condition the rule is really about, and the first reply this
    session lands moves `last_turn_at` past it for ever.
    """
    turn_at = seeded(store)
    #: His turn alone, on a session of its own: no assistant row, so no
    #: terminal turn and no `last_turn_at`.
    fresh = "reachy-fresh"
    store.append("turns", {"session_id": fresh, "role": "user",
                           "text": "are you there", "speaker": "Ryan",
                           "run_id": "f0"}, writer="test")
    il.note_thought(store, THOUGHT_TEXT, trigger="quiet", now=turn_at + 60)
    asm = assembler(store)
    asm.align(stub_tokens)
    ctx = asm.build("hello", now=turn_at + 120, speaker="Ryan", session_id=fresh)
    region = asm.histories[fresh]
    assert region.last_turn_at is None, "no reply of the robot's in this session"
    assert THOUGHT_TEXT in tail_of(ctx)


def test_a_thought_older_than_two_hours_renders_nothing(store):
    """Newer than his last reply and still stale. The two bounds are separate
    rules and this is the case that tells them apart: the comparison passes and
    the age refuses."""
    from brain.context import blocks

    turn_at = seeded(store)
    il.note_thought(store, THOUGHT_TEXT, trigger="quiet", now=turn_at + 60)
    asm = assembler(store)
    asm.align(stub_tokens)
    old = turn_at + 60 + blocks.THOUGHT_MAX_AGE_S + 1
    ctx = asm.build("and now", now=old, speaker="Ryan", session_id=SESSION)
    assert "thought" not in ctx.slot_names
    #: and one second inside the bound it is there, so the refusal above is the
    #: age and not something else.
    young = asm.build("and now", now=turn_at + 60 + blocks.THOUGHT_MAX_AGE_S - 1,
                      speaker="Ryan", session_id=SESSION)
    assert THOUGHT_TEXT in tail_of(young)


def test_the_block_sits_after_the_live_blocks_and_before_his_words(store):
    """Where it goes, and where it must never go.

    The system message -- the aligned prefix and the sealed history region --
    is asserted BYTE-IDENTICAL with the thought and without it, which is the
    cache claim: the block cannot have joined the cached region, and no
    re-alignment or re-warm can be owed to it.
    """
    from brain.context import blocks

    turn_at = seeded(store)
    asm = assembler(store)
    asm.align(stub_tokens)
    asm.refresh_history(SESSION)
    asm.seal_history(SESSION, stub_tokens)
    #: `self_block` is `build`'s own documented seam ("passing them explicitly
    #: is the test seam"): this store has no `self.*` rows, so the live source
    #: renders no `## Self (live)` header and the ordering below would have
    #: nothing to order against.
    live_self = f"{blocks.SELF_HEADER}\nSettled."
    without = asm.build("and now", now=turn_at + 120, speaker="Ryan",
                        self_block=live_self, session_id=SESSION)

    at = a_moment_later()
    il.note_thought(store, THOUGHT_TEXT, trigger="quiet", now=at)
    with_it = asm.build("and now", now=at + 60, speaker="Ryan",
                        self_block=live_self, session_id=SESSION)

    assert with_it.messages[0]["content"] == without.messages[0]["content"], \
        "the thought reached the cached prefix or the history region"
    names = list(with_it.slot_names)
    assert names.index("self") < names.index("thought") < names.index("user")
    tail = tail_of(with_it)
    assert tail.index(blocks.SELF_HEADER) < tail.index(blocks.THOUGHT_HEADER)
    assert tail.index(blocks.THOUGHT_HEADER) < tail.index("and now")
    #: THE STANDING INSTRUCTION travels with it: what it is, and what not to do
    #: with it.
    assert "never quote it" in tail


def test_the_console_prompt_tab_shows_it_as_a_named_slot(store):
    """A `PromptBlock` with its own tokens, like every other tail slot."""
    turn_at = seeded(store)
    il.note_thought(store, THOUGHT_TEXT, trigger="quiet", now=turn_at + 60)
    asm = assembler(store)
    asm.align(stub_tokens)
    ctx = asm.build("and now", now=turn_at + 120, speaker="Ryan",
                    session_id=SESSION)
    entry = asm.prompts.latest(SESSION)
    block = next(b for b in entry.blocks if b.name == "thought")
    assert block.kind == "tail" and block.tokens > 0
    assert THOUGHT_TEXT in entry.text_of(block)
    #: and the slots still sum to the tail the build measured, which is the
    #: prompt tab's own rule.
    assert sum(b.tokens for b in entry.blocks
               if b.kind in ("tail", "directive")) == ctx.tail_tokens


# =====================================================================
# the knob
# =====================================================================


def test_the_knob_is_on_by_default_and_reads_the_allowlist(monkeypatch):
    """Allowlist form: unset is ON, and only the four words keep it on."""
    from brain.context import blocks

    monkeypatch.delenv(blocks.LAST_THOUGHT_ENV, raising=False)
    assert blocks.last_thought_on() is True
    for word in ("1", "true", "yes", "on", "ON"):
        monkeypatch.setenv(blocks.LAST_THOUGHT_ENV, word)
        assert blocks.last_thought_on() is True, word
    for word in ("0", "false", "off", "no", "flase"):
        monkeypatch.setenv(blocks.LAST_THOUGHT_ENV, word)
        assert blocks.last_thought_on() is False, word


def test_the_knob_off_renders_nothing_and_the_rest_of_the_tail_is_untouched(
        store, monkeypatch):
    from brain.context import blocks

    turn_at = seeded(store)
    il.note_thought(store, THOUGHT_TEXT, trigger="quiet", now=turn_at + 60)
    asm = assembler(store)
    asm.align(stub_tokens)
    monkeypatch.setenv(blocks.LAST_THOUGHT_ENV, "0")
    off = asm.build("and now", now=turn_at + 120, speaker="Ryan",
                    session_id=SESSION)
    assert "thought" not in off.slot_names
    assert "## Now" in tail_of(off) and "and now" in tail_of(off)
    monkeypatch.setenv(blocks.LAST_THOUGHT_ENV, "1")
    on = asm.build("and now", now=turn_at + 120, speaker="Ryan",
                   session_id=SESSION)
    assert THOUGHT_TEXT in tail_of(on)


def test_the_knob_is_on_health(store, monkeypatch):
    """A knob's state is read from the running child, never from a default."""
    from brain.app import Brain, Config
    from brain.context import blocks

    monkeypatch.delenv(blocks.LAST_THOUGHT_ENV, raising=False)
    assert Brain(Config()).health()["context"]["last_thought"] is True
    monkeypatch.setenv(blocks.LAST_THOUGHT_ENV, "0")
    assert Brain(Config()).health()["context"]["last_thought"] is False
