"""TASK 258: the inner life takes its time, and writes what it found down.

Ryan, 2026-10-23, verbatim: *"once we add the memory search tool, we should
also nudge the model to use memory search / web search during it's inner life
when fast response time is less critical, it can take the time to flesh out
and refine its curiosities or thoughts with detail"*.

Two changes and this file drives both. **The budget** follows the room rather
than the trigger, and the frame states the figure the pass actually has.
**The `DETAIL` line** adds to an open curiosity instead of closing it, which
is the shape the grammar could not express: results 189 Part II measured
`RESOLVE` 0 of 74 passes, and a faculty whose only word for a curiosity is
"answered" writes nothing on every pass that merely learned something.

The discipline is `test_inner_life.py`'s and is inherited deliberately: every
curiosity in here is created BY CALLING A WRITER (`route_effects.
note_curiosity`, or the memory tool), never by hand-writing a `curiosity.*`
row. The carry-over arm below is the reason that matters -- the defect it
pins is one writer silently erasing another's field, and a hand-written
fixture would have agreed with whichever reader wrote it.
"""

from __future__ import annotations

import pytest
from brain.gateway import AMBIENT_PRIORITY, INNER_LIFE_WIRE_PRIORITY, TextDelta
from brain.mind_loop import deliver, route_effects
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.social import scene as scene_mod
from brain.store import Store
from brain.tools.memory import CURIOSITY_CARRIED, DETAILS_KEPT, curiosity_key
from brain.turn import ManualClock, RunEngine

pytestmark = pytest.mark.asyncio

NOW = 1_788_000_000.0
TS = "2026-10-14T23:00:00Z"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def write_scene(store, *, quiet: bool, ts: str = TS) -> None:
    """The scene row, through `scene_row`/`conversation_block` as its owner
    builds it -- the four clauses `research_budget` reads come off this."""
    row = scene_mod.scene_row(
        people=[],
        ts=ts,
        conversation=scene_mod.conversation_block(
            runs_in_flight=0 if quiet else 1,
            speaking=False,
            onset_busy=False,
            since_last_turn_end_s=600.0 if quiet else 1.0,
            muted=False,
        ),
    )
    store.set("state", "social.scene", {"json": row}, writer="test")


def make_loop(store, *, engine=None, **kw):
    return MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, **kw), clock=lambda: NOW)


# ------------------------------------------------- the budget, both arms


QUIET = dict(scene_runs_in_flight=0, scene_speaking=False,
             scene_onset_busy=False, since_his_turn_s=900.0)


def test_A_QUIET_ROOM_GETS_THE_RESEARCH_BUDGET_AND_A_BUSY_ONE_DOES_NOT():
    """Step 1's two arms, as a pure function of the readings."""
    assert il.research_budget(il.Readings(**QUIET)) is True
    assert il.research_budget(il.Readings(**{**QUIET, "scene_runs_in_flight": 1})) is False
    assert il.research_budget(il.Readings(**{**QUIET, "scene_speaking": True})) is False
    assert il.research_budget(il.Readings(**{**QUIET, "scene_onset_busy": True})) is False
    assert il.research_budget(il.Readings(**{**QUIET, "since_his_turn_s": 5.0})) is False


@pytest.mark.parametrize("field", ["scene_runs_in_flight", "scene_speaking",
                                   "scene_onset_busy"])
def test_A_READING_THAT_IS_NONE_IS_NOT_QUIET(field):
    """**CANNOT TELL IS NOT ZERO**, and on this one decision it fails CLOSED.

    Every other permissive reading in `inner_life` fails toward taking a
    pass, because the cost of being wrong is one model call. The research
    budget's cost is ten calls and five minutes of an engine that may be
    about to serve his voice, so it requires positive evidence of quiet.

    Driven per field rather than all at once: a conjunction written as one
    `all(...)` passes this assertion while being blind to four of its five
    terms, which is the shape of every blind instrument in this repo.
    """
    assert il.research_budget(il.Readings(**{**QUIET, field: None})) is False


def test_HE_HAS_NEVER_SPOKEN_IS_QUIET_AND_IT_IS_THE_ONE_NONE_THAT_IS():
    """`since_his_turn_s=None` is "no turn of his on this store", which is
    evidence of quiet and not an absence of evidence -- the reason that
    clause is written the other way round from the three above."""
    assert il.research_budget(il.Readings(**{**QUIET, "since_his_turn_s": None})) is True


def test_THE_DEFAULT_READINGS_ARE_NOT_QUIET():
    """A `Readings()` with nothing filled must not buy the expensive budget:
    an unwritten scene row is exactly the case the None arms are about."""
    assert il.research_budget(il.Readings()) is False


def test_THE_FLOOR_IS_MOMENTS_OWN_CONSTANT_AND_NOT_A_SECOND_120():
    """A number two faculties must agree about has one owner. If `moment`
    moves `HIS_TURN_FADE_S`, this predicate moves with it."""
    from brain.social.moment import HIS_TURN_FADE_S

    just_under = il.Readings(**{**QUIET, "since_his_turn_s": HIS_TURN_FADE_S - 0.1})
    exactly = il.Readings(**{**QUIET, "since_his_turn_s": HIS_TURN_FADE_S})
    assert il.research_budget(just_under) is False
    assert il.research_budget(exactly) is True


# ------------------------------------------------------------- the frame


def test_THE_FRAME_STATES_THE_BUDGET_THE_PASS_ACTUALLY_HAS():
    """**THE KNOB THE MODEL CANNOT SEE IS THE INERT FLOOR OF BRIEF 255.**

    A frame saying four while `_pass` waits five minutes for ten calls is a
    budget that was raised for nobody. The research figure is interpolated
    from the argument, so the two cannot drift. BRIEF 613: the voice-adjacent
    frame states no count at all, because nothing keeps its four.
    """
    assert "tool calls" not in il.frame(4)
    assert "the few lookups the thought needs" in il.frame(4)
    assert "At most 10 tool calls" in il.frame(10, research=True)
    assert "At most 7 tool calls" in il.frame(7, research=True)
    #: and the default constant is DERIVED from the builder, not a copy
    assert il.FRAME == il.frame(il.MAX_TOOL_CALLS)


def test_THE_RESEARCH_FRAME_SAYS_TAKE_THE_TIME_AND_THE_VOICE_ONE_DOES_NOT():
    """Ryan's point is the TIME, so the paragraph that changes is the one
    about hurry -- and it names `recall_memory`, which is the tool 254 added
    and the frame could not previously ask for by name."""
    research = il.frame(il.MAX_TOOL_CALLS_RESEARCH, research=True)
    assert "NOBODY IS WAITING, SO TAKE THE TIME" in research
    assert "recall_memory" in research
    assert "NOBODY IS WAITING, SO TAKE THE TIME" not in il.FRAME


def test_BOTH_FRAMES_CARRY_THE_DETAIL_LINE_AND_ITS_SOURCE_RULE():
    """The grammar is not conditional on the budget: a voice-adjacent pass
    that learns something must be able to say so too."""
    for text in (il.FRAME, il.frame(il.MAX_TOOL_CALLS_RESEARCH, research=True)):
        assert "DETAIL <curiosity> | <what you found> | <source>" in text
        assert "RESOLVE closes a question; DETAIL adds to one" in text
        assert "A RESOLVE or a DETAIL without a source is discarded" in text


def test_THE_FRAME_THE_PASS_SENDS_IS_BUILT_FROM_THE_BUDGET_IT_RESOLVED(store):
    """`_frame_for` through the faculty, both arms, with no engine.

    The arm that matters is the CONFIGURED one: a knob read in `_budget` and
    then ignored by the frame builder would be a number with a reader and no
    effect, which is 255's finding wearing a different hat.
    """
    loop = make_loop(store, inner_life=True, inner_life_research_calls=13)
    life = il.InnerLife(loop)
    trigger = il.quiet_trigger(0.5)
    assert "tool calls" not in life._frame_for(trigger, research=False)
    #: BRIEF 617: the knob is no bound the engine keeps, so the frame states
    #: the engine's own; with a running engine, that engine's attribute.
    assert (f"At most {il.MAX_TOOL_CALLS_RESEARCH} tool calls"
            in life._frame_for(trigger, research=True))
    #: BRIEF 621: a pass's bound on the running engine is its own.
    loop.engine = type("Engine", (), {"max_pass_tool_iterations": 6})()
    assert "At most 6 tool calls" in life._frame_for(trigger, research=True)


def test_THE_BUDGET_COMES_FROM_THE_CONFIG_AND_FALLS_BACK_TO_THE_CONSTANT(store):
    """A double built before these fields existed gets the real default, not
    a zero: `getattr` with the module constant behind it, this file's idiom
    for `mind.config` one screen down from `proposer_session`."""
    life = il.InnerLife(make_loop(store, inner_life=True))
    assert life._budget(False) == (il.MAX_TOOL_CALLS, il.PASS_TIMEOUT_S)
    assert life._budget(True) == (il.MAX_TOOL_CALLS_RESEARCH,
                                  il.PASS_TIMEOUT_RESEARCH_S)

    life.mind.config = None  # the oldest double there is
    assert life._budget(True) == (il.MAX_TOOL_CALLS_RESEARCH,
                                  il.PASS_TIMEOUT_RESEARCH_S)


def test_A_CONFIGURED_BUDGET_REACHES_BOTH_THE_CEILING_AND_THE_DEADLINE(store):
    """Both knobs, read through the one function that resolves them. BRIEF
    617: the ceiling is the engine's bound, which the calls knob is not."""
    loop = make_loop(store, inner_life=True, inner_life_research_calls=12,
                     inner_life_research_timeout_s=450.0)
    assert il.InnerLife(loop)._budget(True) == (il.MAX_TOOL_CALLS_RESEARCH, 450.0)


# -------------------------------------------------------- the DETAIL shape


@pytest.mark.parametrize("rest,expected", [
    ("tides | the moon pulls twice a day | https://noaa.gov",
     {"kind": "DETAIL", "key": "tides",
      "text": "the moon pulls twice a day", "source": "https://noaa.gov"}),
    #: THE TEXT IS THE MIDDLE FIELD AND KEEPS ITS OWN PIPES: `partition` from
    #: the left for the key, `rpartition` from the RIGHT for the source. A
    #: naive `split("|")` would have stolen "b | c" into the source.
    ("tides | a | b | c | https://x",
     {"kind": "DETAIL", "key": "tides", "text": "a | b | c",
      "source": "https://x"}),
])
def test_A_WELL_FORMED_DETAIL_PARSES(rest, expected):
    assert deliver.parse_self_effect("DETAIL", rest) == expected


@pytest.mark.parametrize("rest", [
    "tides | the moon pulls twice a day",   # no source at all
    "tides | the moon pulls twice a day |",  # an empty one
    "tides |  | https://x",                 # no text
    " | text | https://x",                  # no curiosity named
    "tides",                                # no pipes
    "",                                     # nothing
])
def test_A_MALFORMED_DETAIL_IS_REFUSED(rest):
    """**AN UNSOURCED DETAIL IS WORSE THAN AN UNSOURCED RESOLVE**, which is
    already refused (brief 181 step 3): a resolution closes a question, but a
    detail is KEPT and read back to the next pass, so an invented one becomes
    a premise the robot reasons from tomorrow."""
    assert deliver.parse_self_effect("DETAIL", rest) is None


def test_DETAIL_IS_IN_THE_INNER_LIFE_GRAMMAR_AND_NOT_THE_SHARED_ONE():
    """The foreground turn's self-effects are a narrower set and stay that
    way: `SELF_EFFECT_KINDS` is what `route_effects` parses off a turn Ryan
    can hear, and a curiosity detail is not something to write from one."""
    assert "DETAIL" in deliver.INNER_LIFE_KINDS
    assert "DETAIL" not in deliver.SELF_EFFECT_KINDS
    assert deliver.SELF_EFFECT_RE.match("DETAIL a | b | c") is None
    assert deliver.INNER_LIFE_RE.match("DETAIL a | b | c") is not None


# ------------------------------------------------- DETAIL against the row


def open_curiosity(store, question: str = "why does the kettle whistle") -> str:
    """Created BY THE WRITER, never hand-written (this file's whole rule)."""
    key = route_effects.note_curiosity(store, question, now=NOW, why="he asked",
                                       rests_on="guess")
    assert key == curiosity_key(question)
    return key


def read_row(store, key: str) -> dict:
    row = store.get("state", key)
    return row["json"] if isinstance(row.get("json"), dict) else {}


def test_A_DETAIL_LANDS_ON_THE_ROW_AND_LEAVES_THE_QUESTION_OPEN(store):
    key = open_curiosity(store)
    ok = il._detail_curiosity(
        store, {"key": key, "text": "it is the resonance of the spout",
                "source": "https://physics.example"}, now=NOW)
    assert ok is True
    row = read_row(store, key)
    #: THE DIFFERENCE FROM RESOLVE, asserted and not assumed.
    assert row["status"] == "open"
    assert "resolved_at" not in row and "resolved_source" not in row
    assert [d["text"] for d in row["details"]] == ["it is the resonance of the spout"]
    assert row["details"][0]["source"] == "https://physics.example"
    assert row["details"][0]["ts"] == NOW


def test_DETAILS_ACCUMULATE_NEWEST_LAST_AND_ARE_BOUNDED(store):
    """The row is read back into a prompt, so the list has a ceiling and the
    bound drops the OLDEST -- asserted by naming which ones survive."""
    key = open_curiosity(store)
    for i in range(DETAILS_KEPT + 3):
        assert il._detail_curiosity(
            store, {"key": key, "text": f"finding {i}", "source": f"src{i}"},
            now=NOW + i) is True
    kept = [d["text"] for d in read_row(store, key)["details"]]
    assert len(kept) == DETAILS_KEPT
    assert kept == [f"finding {i}" for i in range(3, DETAILS_KEPT + 3)]


def test_A_DETAIL_ON_A_QUESTION_NOBODY_ASKED_IS_REFUSED(store):
    """177's wall, one module over: the model can name a key it never saw."""
    assert il._detail_curiosity(
        store, {"key": "curiosity.never-asked", "text": "t", "source": "s"},
        now=NOW) is False


def test_A_DETAIL_ON_A_RESOLVED_QUESTION_IS_REFUSED(store):
    """A detail on a closed question is either the model having lost track of
    its own answer or a resolution being quietly undone. Neither is written
    silently."""
    key = open_curiosity(store)
    assert il._resolve_curiosity(
        store, {"key": key, "source": "https://answered"}, now=NOW) is True
    assert read_row(store, key)["status"] == "resolved"

    assert il._detail_curiosity(
        store, {"key": key, "text": "one more thing", "source": "s"},
        now=NOW) is False
    #: and the resolution is intact -- the refusal wrote nothing at all.
    row = read_row(store, key)
    assert row["status"] == "resolved" and row["resolved_source"] == "https://answered"
    assert "details" not in row


def test_A_DETAIL_WITHOUT_A_SOURCE_NEVER_REACHES_THE_ROW(store):
    """The parser refuses it first; this is the applier's own guard, driven
    directly, because a second caller must not be able to get past it."""
    key = open_curiosity(store)
    assert il._detail_curiosity(store, {"key": key, "text": "t", "source": ""},
                                now=NOW) is False
    assert il._detail_curiosity(store, {"key": key, "text": "", "source": "s"},
                                now=NOW) is False
    assert "details" not in read_row(store, key)


def test_THE_LEDGER_ROW_CARRIES_THE_LENGTH_AND_THE_SOURCE_AND_NEVER_THE_TEXT(store):
    """CLAUDE.md, task 72: a ledger row records the LENGTH of the text it
    handled, never the text. The SOURCE travels whole -- it is a URL or a
    tool name, and it is the thing an audit of "did it really look it up" is
    about."""
    key = open_curiosity(store)
    secret = "the spout resonates at about two kilohertz"
    il._detail_curiosity(store, {"key": key, "text": secret,
                                 "source": "https://physics.example"}, now=NOW)
    rows = [r for r in store.query("ledger", where={"source": "route"}, limit=50)
            if (r.get("json") or {}).get("event") == "inner_life.detailed"]
    assert len(rows) == 1
    row = rows[0]["json"]
    assert row["chars"] == len(secret)
    assert row["source"] == "https://physics.example"
    assert row["kept"] == 1
    assert secret not in str(row)


def test_apply_effects_ROUTES_DETAIL_AND_COUNTS_A_MISS(store):
    """Through the applier, which is what a pass actually calls."""
    key = open_curiosity(store)
    counts = il.apply_effects(store, [
        {"kind": "DETAIL", "key": key, "text": "found a thing", "source": "s"},
        {"kind": "DETAIL", "key": "curiosity.not-a-thing", "text": "x", "source": "s"},
    ], now=NOW)
    assert counts["DETAIL"] == 1
    assert counts["drops"]["detail_no_such_curiosity"] == 1
    assert len(read_row(store, key)["details"]) == 1


# -------------------------------------- the carry: one writer, another's field


def test_RE_ASKING_A_QUESTION_DOES_NOT_ERASE_WHAT_WAS_LEARNED(store):
    """**THE DEFECT THIS PINS IS DATA LOSS WITH NO ERROR AND NO ROW.**

    `note_curiosity` builds a FRESH payload on every call and carried only
    `first_seen` and `times` across. That was invisible while those were the
    only fields another writer could add -- and becomes four tool calls of
    research erased by the next mention of the same question, with the
    pass's own row still counting the DETAIL it wrote.

    Both writers are driven, because the set is only useful if every writer
    reads it: the mind's (`route_effects`) and the tool's.
    """
    question = "why does the kettle whistle"
    key = open_curiosity(store, question)
    il._detail_curiosity(store, {"key": key, "text": "resonance",
                                 "source": "https://physics.example"}, now=NOW)
    assert len(read_row(store, key)["details"]) == 1

    #: the same question comes up again, through the mind's writer
    route_effects.note_curiosity(store, question, now=NOW + 60, why="again", rests_on="guess")
    row = read_row(store, key)
    assert [d["text"] for d in row["details"]] == ["resonance"]
    #: and the fields that writer DOES own still moved
    assert row["times"] == 2
    assert row["why"] == "again"


async def test_THE_MEMORY_TOOLS_OWN_WRITER_CARRIES_THE_DETAILS_TOO(store):
    """The second writer of the same row, driven through the tool."""
    from brain.tools import memory as memory_tool
    from brain.tools.config import ToolsConfig
    from brain.tools.registry import ToolContext

    question = "why does the kettle whistle"
    key = open_curiosity(store, question)
    il._detail_curiosity(store, {"key": key, "text": "resonance",
                                 "source": "https://physics.example"}, now=NOW)

    tools = {t.name: t for t in memory_tool.build(ToolsConfig.from_env({}))}
    got = await tools["note_curiosity"].executor(
        {"question": question, "rests_on": "guess"},  # BRIEF 957: the field
        ToolContext(store=store, session_id="reachy", run_id="run-7"),
    )
    assert got["ok"] is True
    assert [d["text"] for d in read_row(store, key)["details"]] == ["resonance"]


def test_THE_CARRIED_SET_HOLDS_ONLY_FIELDS_COPIED_VERBATIM():
    """`first_seen` and `times` are COMPUTED from the old row, not copied, so
    a tuple listing them beside `details` would be wrong about half of
    itself. One owner, and it says what it is."""
    #: BRIEF 369 adds the topic's own fields, each copied verbatim too.
    assert CURIOSITY_CARRIED == ("details", "work", "rederived", "joined",
                                 "merged_into", "merged")


# ------------------------------------------------- one pass, for real


DETAIL_REPLY = "\n".join([
    "NOTE I went and looked this up [rests: guess]",  # BRIEF 957
    "DETAIL why does the kettle whistle | the spout resonates | https://physics.example",
    "IDEA tell him about the kettle | pause_after_speech",
])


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
        if reply:
            yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


def make_engine(store, gateway, **kw):
    kw.setdefault("merge_window_s", 0.0)
    return RunEngine(store=store, gateway=gateway, broadcast=lambda s, f: None,
                     clock=ManualClock(1000.0), **kw)


async def test_A_QUIET_PASS_RESEARCHES_AND_ITS_DETAIL_LANDS_ON_THE_ROW(store):
    """End to end through the real `RunEngine`: the quiet room buys the
    research budget, the frame that went out says so, and the DETAIL the
    model wrote is on the curiosity when the pass is over."""
    from mind.mood import tick as mood_tick

    mood_tick(store, NOW)
    write_scene(store, quiet=True)
    key = open_curiosity(store)
    gateway = ScriptedGateway(DETAIL_REPLY)
    loop = make_loop(store, engine=make_engine(store, gateway), inner_life=True)

    got = await il.InnerLife(loop).mull("act")

    assert got["research"] is True
    assert got["max_tool_calls"] == il.MAX_TOOL_CALLS_RESEARCH
    assert got["effects"]["DETAIL"] == 1
    assert [d["text"] for d in read_row(store, key)["details"]] == ["the spout resonates"]

    #: **THE FRAME THAT ACTUALLY WENT ON THE WIRE**, read off the request's
    #: own messages and not off `_frame_for` a second time: a budget that
    #: reached the builder and not the engine would pass the unit arm above
    #: and change nothing about what the model was told.
    sent = gateway.requests[0]
    wire = "\n".join(str(getattr(m, "content", m)) for m in sent.messages)
    assert f"At most {il.MAX_TOOL_CALLS_RESEARCH} tool calls" in wire  # 611: the engine's bound
    assert "NOBODY IS WAITING, SO TAKE THE TIME" in wire
    #: and it is still ambient traffic: a longer pass that outranked his
    #: voice would be the opposite of what 258 is for.
    #: BRIEF 665: one lane behind the warm of his prefix, still ambient.
    assert sent.priority == INNER_LIFE_WIRE_PRIORITY > AMBIENT_PRIORITY


async def test_A_BUSY_ROOM_KEEPS_THE_VOICE_ADJACENT_BUDGET_END_TO_END(store):
    """The control arm, interleaved with the one above and differing in one
    fixture: the same reply, the same engine, a scene with a run in flight."""
    from mind.mood import tick as mood_tick

    mood_tick(store, NOW)
    write_scene(store, quiet=False)
    #: an ENDED trigger needs the scene's own verdict, so drive the quiet
    #: pass instead: the budget is the subject here, not the trigger.
    key = open_curiosity(store)
    gateway = ScriptedGateway(DETAIL_REPLY)
    loop = make_loop(store, engine=make_engine(store, gateway), inner_life=True)

    got = await il.InnerLife(loop).mull("act")

    assert got["research"] is False
    assert got["max_tool_calls"] == il.MAX_TOOL_CALLS
    sent = gateway.requests[0]
    wire = "\n".join(str(getattr(m, "content", m)) for m in sent.messages)
    assert "the few lookups the thought needs" in wire and "At most 4 tool calls" not in wire
    assert "NOBODY IS WAITING, SO TAKE THE TIME" not in wire
    #: the DETAIL still lands -- the grammar is not gated on the budget
    assert got["effects"]["DETAIL"] == 1
    assert len(read_row(store, key)["details"]) == 1


async def test_THE_PASS_ROW_CARRIES_THE_BUDGET_IT_RAN_WITH(store):
    """Step 4 reads this row for a week. Without the ceiling on it, "tool
    calls per pass went up" cannot be attributed to the thing that changed."""
    from mind.mood import tick as mood_tick

    mood_tick(store, NOW)
    write_scene(store, quiet=True)
    open_curiosity(store)
    loop = make_loop(store, engine=make_engine(store, ScriptedGateway(DETAIL_REPLY)),
                     inner_life=True)
    await il.InnerLife(loop).mull("act")

    rows = [r["json"] for r in store.query("ledger", where={"source": "route"}, limit=50)
            if (r.get("json") or {}).get("event") == "mind.inner_life"]
    assert len(rows) == 1
    assert rows[0]["research"] is True
    assert rows[0]["max_tool_calls"] == il.MAX_TOOL_CALLS_RESEARCH
    assert rows[0]["timeout_s"] == il.PASS_TIMEOUT_RESEARCH_S
    assert rows[0]["effects"]["DETAIL"] == 1


async def test_A_PASS_CUT_SHORT_KEEPS_WHAT_IT_HAD_ALREADY_WRITTEN(store):
    """**A YIELDED PASS WRITES WHAT IT HAS** (step 1's last clause).

    The longer budget means a longer window in which his voice can arrive,
    so the question "what happens to a pass that does not finish" stops
    being academic. The mechanism is the gateway's (`abort_ambient` on a
    turn at `USER_PRIORITY`, which this pass is abortable by because
    `turn()` sets `wire_priority=AMBIENT_PRIORITY`); what this drives is the
    FACULTY's half -- a terminal that arrives with partial text still has
    its effects applied, so four tool calls of research are not thrown away
    because the fifth was interrupted.
    """
    from mind.mood import tick as mood_tick

    mood_tick(store, NOW)
    write_scene(store, quiet=True)
    key = open_curiosity(store)
    #: the reply stops mid-IDEA, as a cut stream does
    partial = ("NOTE I went and looked this up [rests: guess]\n"
               "DETAIL why does the kettle whistle | the spout resonates "
               "| https://physics.example\n"
               "IDEA tell him abo")
    loop = make_loop(store, engine=make_engine(store, ScriptedGateway(partial)),
                     inner_life=True)

    got = await il.InnerLife(loop).mull("act")

    assert got["effects"]["DETAIL"] == 1
    assert [d["text"] for d in read_row(store, key)["details"]] == ["the spout resonates"]
    assert got["effects"]["NOTE"] == 1

    #: **AND A FINDING, PINNED HERE BECAUSE IT IS NOT WHAT I EXPECTED**
    #: (results 258 §7). The truncated last line still parses: `IDEA` needs
    #: only a subject (189 made the moment optional, correctly), so
    #: "IDEA tell him abo" is a VALID idea with a half-written subject, and
    #: it reaches the agenda -- the one effect of a pass that can later be
    #: spoken to Ryan. A cut stream therefore commits a truncated subject.
    #:
    #: Not fixed under 258: the fix is a decision about where truncation is
    #: detected (the engine knows the run was cut; the parser cannot), it
    #: touches every faculty that parses effects and not just this one, and
    #: 258 is about the budget and the DETAIL line. Recorded, with this arm
    #: as the reproduction, rather than left for someone to rediscover.
    assert got["effects"]["IDEA"] == 1
    from mind.agenda import load as load_agenda

    #: BRIEF 369: the truncated subject no longer reaches the AGENDA -- an
    #: IDEA is a topic with no work on it -- so the finding now lands on a
    #: curiosity row, where it can be worked, merged or decay, and is not
    #: spoken until it has been worked twice.
    assert load_agenda(store)["items"] == []
    topics_of = [r["json"].get("topic") for r in store.query("state", order="key asc")
                 if str(r["key"]).startswith("curiosity.")]
    #: BRIEF 715 (3): and no longer a curiosity either: "tell him abo" is no
    #: line to him (697 B's gate), so it is kept as a reflection.
    assert "tell him abo" not in topics_of


# ------------------------------------------------------ what reads it back


def test_THE_BRIEF_READS_THE_NEWEST_DETAIL_BACK(store):
    """A detail nothing reads back is a write-only field: the next pass would
    search the same question again and the conversation would never show
    that the robot had looked."""
    from brain.mind_loop import brief as brief_mod

    key = open_curiosity(store)
    for i, text in enumerate(("resonance", "about two kilohertz")):
        il._detail_curiosity(store, {"key": key, "text": text, "source": "s"},
                             now=NOW + i)
    rows = [{"id": key, **read_row(store, key)}]
    lines = brief_mod._hooks_line(brief_mod.BriefInputs(now=NOW, curiosities=rows))

    assert any("why does the kettle whistle" in line for line in lines)
    assert any("what I've found so far: about two kilohertz" in line
               for line in lines)


def test_A_CURIOSITY_WITH_NO_DETAILS_RENDERS_AS_IT_ALWAYS_DID(store):
    """The empty input, shown first: a feature that changes the brief for
    every curiosity that has not been researched would be a regression on
    the 99% case."""
    from brain.mind_loop import brief as brief_mod

    key = open_curiosity(store)
    rows = [{"id": key, **read_row(store, key)}]
    lines = brief_mod._hooks_line(brief_mod.BriefInputs(now=NOW, curiosities=rows))
    assert len(lines) == 1
    assert "what I've found so far" not in lines[0]
