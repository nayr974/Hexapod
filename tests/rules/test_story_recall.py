"""BRIEF 317: the autobiography answers recall on request.

`docs/architecture/personality.md` 7.4 (the autobiography) and 7.2 (recall on
request). Ryan, decision 125: *"That is a gap, I would like daily and weekly
summeries written and stored and available if specific recall is requested
(probably not included in the current contextual search, or the lowest
priority given the time to return)"* and *"and allows the robot to search it,
with optional parameters for a search term and/or date range"*.

Three subjects, and they are here together because they are one behaviour:

* `recall_memory` gains `kind="day"` and `kind="week"`, backed by
  `mind.episodic.recall` -- s6's "PRIMARY autobiographical recall path",
  which had NO CALLER at all before this brief;
* the week chapter is written when the week CLOSES rather than 21 days
  later, so a week is recallable from its Monday;
* and the automatic recall block still reads no `episodic` row, which is the
  half of Ryan's ask that costs the turn nothing.

**NO DATE LITERAL ANYWHERE BELOW.** CLAUDE.md: "a test derives its day from
the row it seeds (a date literal is a fuse; `make test-clock` proves a clock
seam)". Every day, week and bound here is derived from the box's clock in the
same call and from the rows the test itself seeds, so the ISO-week boundary
these tests turn on is the real one on whatever day they are run -- including
the +30, +180 and +400 day runs of `make test-clock`.
"""

from __future__ import annotations

import ast
import datetime as _dt
import pathlib
from typing import Any

import pytest
from brain.mind_loop.loop import MindConfig
from brain.store import Store
from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig

from mind import episodic

#: pytest-asyncio is in STRICT mode (`pyproject.toml`), and this file holds
#: both halves of 317 -- the tool's async executor and the nightly's plain
#: functions -- so the mark goes on each async test rather than on the module.
aio = pytest.mark.asyncio


# --------------------------------------------------------------------------
# the fixture: a clock, a store, and the tool
# --------------------------------------------------------------------------


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


def today() -> _dt.date:
    """The box's clock, read in the same call (CLAUDE.md's evidence rule)."""
    return _dt.datetime.now(_dt.UTC).date()


def monday_of(day: _dt.date) -> _dt.date:
    """The ISO Monday of `day`'s week, derived and never typed."""
    return day - _dt.timedelta(days=day.weekday())


def tools(**overrides) -> dict[str, Any]:
    import dataclasses

    cfg = dataclasses.replace(ToolsConfig.from_env({}), **overrides)
    return {tool.name: tool for tool in memory_tool.build(cfg)}


def ctx(store) -> ToolContext:
    return ToolContext(store=store, session_id="reachy", run_id="run-317")


async def recall(store, **args):
    return await tools()["recall_memory"].executor(args, ctx(store))


def seed_days(store, *days: tuple[_dt.date, str], salience: float = 0.4) -> list[str]:
    """Write L1 episodes and answer the dates they were written under."""
    state = episodic.empty_state()
    state["episodes"] = [
        {"date": day.isoformat(), "summary": summary, "beats": [],
         "salience": salience}
        for day, summary in days
    ]
    episodic.save(store, state)
    return [e["date"] for e in state["episodes"]]


def seed_chapter(store, week_of: _dt.date, title: str, summary: str) -> str:
    """Write one L3 chapter for the ISO week `week_of` falls in."""
    week = episodic._iso_week(week_of.isoformat())
    monday = monday_of(week_of)
    episodic.save_archive(store, {"chapters": [
        {"week": week, "title": title, "summary": summary, "kind": "week",
         "from": monday.isoformat(),
         "to": (monday + _dt.timedelta(days=6)).isoformat()}], "vivid_days": []})
    return week


# --------------------------------------------------------------------------
# the day leg
# --------------------------------------------------------------------------


@aio
async def test_A_SEEDED_DAY_IS_FOUND_BY_A_WORD_OF_ITS_SUMMARY(store):
    """The brief's first fixture: the autobiography answers a term.

    `episodic.recall` has been in the tree since task 18 and nothing called
    it. This is the first caller, and the first time the L1 level can be read
    back by anything but the nightly that wrote it.
    """
    [day] = seed_days(store, (today() - _dt.timedelta(days=3),
                              "the hall light stopped flickering"))

    got = await recall(store, query="flickering", kind="day")

    assert got["ok"] is True
    assert got["found"] == 1, got["memories"]
    assert day in got["memories"][0]
    assert "stopped flickering" in got["memories"][0]


@aio
async def test_A_WORD_THAT_IS_NOT_IN_THE_DAY_FINDS_NOTHING(store):
    """The other half of a search: an answer of none is an answer."""
    seed_days(store, (today() - _dt.timedelta(days=3),
                      "the hall light stopped flickering"))

    got = await recall(store, query="submarines", kind="day")

    assert got["ok"] is True and got["found"] == 0 and got["memories"] == []


@aio
async def test_A_DAYS_OWN_DATE_IS_A_DIRECT_LOOKUP(store):
    """`episodic.recall`'s date-prefix leg, which the schema promises.

    The date is taken from the row the test seeded, so the lookup is of the
    day that exists rather than of a day somebody typed into a test.
    """
    [day] = seed_days(store, (today() - _dt.timedelta(days=5), "a quiet one"))

    got = await recall(store, query=day, kind="day")

    assert got["found"] == 1, got["memories"]
    assert got["memories"][0].startswith(day)


@aio
async def test_A_RANGE_WITH_NO_TERM_LISTS_EXACTLY_THE_SPANS_DAYS(store):
    """**A TERM AND A RANGE ARE EACH SUFFICIENT ALONE** (Ryan, 04:04Z: "with
    optional parameters for a search term and/or date range").

    Three days, a range over the middle one, no `query` at all. The bounds
    are the middle row's OWN date, read back off the seed, so the window this
    asserts is one day wide by construction and not by arithmetic a reader
    has to check against a calendar.
    """
    base = today() - _dt.timedelta(days=10)
    first, middle, last = seed_days(
        store,
        (base, "the first day"),
        (base + _dt.timedelta(days=1), "the middle day"),
        (base + _dt.timedelta(days=2), "the last day"),
    )

    got = await recall(store, kind="day", since=middle, until=middle)

    assert got["found"] == 1, got["memories"]
    assert middle in got["memories"][0]
    assert first not in " ".join(got["memories"])
    assert last not in " ".join(got["memories"])


@aio
async def test_A_TERM_PLUS_A_RANGE_THAT_EXCLUDES_ITS_DAY_FINDS_NOTHING(store):
    """Both together INTERSECT. A range is not a hint and a term is not a
    bypass: the day the term matches is outside the window, so it is never
    returned, and a tool that returned it anyway would make `since` decorative.

    BRIEF 446 (a) CHANGES WHAT THE MISS ANSWERS, not the window: the date is
    the lookup and the words only filter, so a term that keeps nothing inside
    the range gives back the range's own day, with a sentence saying the words
    matched nothing. The kettle day stays out."""
    base = today() - _dt.timedelta(days=10)
    first, _, last = seed_days(
        store,
        (base, "the first day"),
        (base + _dt.timedelta(days=1), "a kettle boiled"),
        (base + _dt.timedelta(days=2), "the last day"),
    )

    assert (await recall(store, query="kettle", kind="day"))["found"] == 1
    got = await recall(store, query="kettle", kind="day", since=last, until=last)

    assert got["found"] == 1, got["memories"]
    assert last in got["memories"][0] and "kettle" not in got["memories"][0]
    assert "'kettle' matched nothing" in got["note"], got


@aio
async def test_A_DAY_CALL_WITH_NEITHER_A_TERM_NOR_A_RANGE_IS_A_SCHEMA_ERROR(store):
    """"a call with neither for these kinds is a schema error" -- and not a
    dump of the autobiography, which is what an unbounded listing would be."""
    seed_days(store, (today() - _dt.timedelta(days=1), "a day"))

    got = await recall(store, kind="day")

    assert got["ok"] is False
    assert "query" in got["error"] and "range" in got["error"]


@aio
async def test_THE_DAYS_COME_BACK_NEWEST_FIRST(store):
    """A listing is in the order somebody asking "what have the last few days
    been" wants to read it, which is the console's order too."""
    base = today() - _dt.timedelta(days=6)
    first, middle, last = seed_days(
        store,
        (base, "the oldest"),
        (base + _dt.timedelta(days=1), "the middle"),
        (base + _dt.timedelta(days=2), "the newest"),
    )

    got = await recall(store, kind="day", since=first, until=last)

    assert [line.split(" · ")[0] for line in got["memories"]] == [last, middle, first]


# --------------------------------------------------------------------------
# the week leg
# --------------------------------------------------------------------------


@aio
async def test_A_SEEDED_CHAPTER_IS_FOUND_BY_KIND_WEEK(store):
    """L3 answers on request, by its ISO week and its text."""
    week = seed_chapter(store, today() - _dt.timedelta(days=14),
                        "The week of the hall light", "he fixed it on the Tuesday")

    got = await recall(store, query="hall light", kind="week")

    assert got["found"] == 1, got["memories"]
    assert got["memories"][0].startswith(week)
    assert "fixed it on the Tuesday" in got["memories"][0]


@aio
async def test_A_RANGE_FILTERS_A_CHAPTER_BY_THE_WEEK_IT_COVERS(store):
    """"a range filters episodes by date and chapters by the WEEK THEY COVER".

    A week is seven days, so a range of one day inside it selects it -- asking
    about the Wednesday is asking about that week -- and a range wholly before
    it does not. Both bounds are derived from the chapter's own Monday.
    """
    week_of = today() - _dt.timedelta(days=14)
    seed_chapter(store, week_of, "The week", "something happened")
    monday = monday_of(week_of)
    wednesday = (monday + _dt.timedelta(days=2)).isoformat()
    before = (monday - _dt.timedelta(days=3)).isoformat()
    day_before = (monday - _dt.timedelta(days=1)).isoformat()

    inside = await recall(store, kind="week", since=wednesday, until=wednesday)
    outside = await recall(store, kind="week", since=before, until=day_before)

    assert inside["found"] == 1, inside["memories"]
    assert outside["found"] == 0, outside["memories"]


# --------------------------------------------------------------------------
# what did NOT change, and the order inside `any`
# --------------------------------------------------------------------------


@aio
async def test_SINCE_ALONE_ON_KIND_FACT_STILL_WORKS_AS_BEFORE(store):
    """317 moved `query` out of the schema's `required` list and added
    `until`. The fact leg's own bound must be untouched by both: an existing
    caller that passes a query and a `since` gets exactly what it got."""
    await tools()["remember_fact"].executor(
        {"who": "ryan", "fact": "the tap drips"}, ctx(store))

    assert (await recall(store, query="tap", kind="fact",
                         since="2000-01-01"))["found"] >= 1
    assert (await recall(store, query="tap", kind="fact",
                         since="2099-01-01"))["found"] == 0
    #: and `query` is still required for a kind that is not day or week
    refused = await recall(store, kind="fact")
    assert refused["ok"] is False and "query is required" in refused["error"]


@aio
async def test_INSIDE_ANY_A_FACT_COMES_BEFORE_A_DAY(store):
    """**THE EPISODIC LEGS RANK LAST AND THAT IS RYAN'S WORDING, NOT A
    DEFAULT** (decision 125: "probably not included in the current contextual
    search, or the lowest priority given the time to return").

    `RECALL_MAX_LINES` cuts the answer after the legs have run in order, so
    "last" is also "only if there is room".
    """
    await tools()["remember_fact"].executor(
        {"who": "ryan", "fact": "the kettle is his favourite"}, ctx(store))
    seed_days(store, (today() - _dt.timedelta(days=2), "the kettle boiled over"))

    got = await recall(store, query="kettle", kind="any")

    assert got["found"] >= 2, got["memories"]
    assert "favourite" in got["memories"][0], got["memories"]
    assert "boiled over" in got["memories"][-1], got["memories"]


@aio
async def test_THE_SCOPE_LINE_NAMES_THE_TWO_NEW_LEVELS(store):
    """The answer says what was searched, because the model is the reader who
    would otherwise read an empty result as "nothing ever happened"."""
    got = await recall(store, query="anything at all", kind="any")

    assert "days and weeks" in got["scope"]
    assert "come last" in got["scope"]
    assert "this session only" in got["scope"]


@aio
async def test_THE_ROW_STILL_CARRIES_NO_WORDS_OF_HIS(store):
    """317 adds `until` to the tool's own ledger row as a BOOLEAN, the way
    `since` and `about` are already carried. The privacy rule is unchanged:
    lengths and counts, never the query and never a date somebody asked
    about, which is a fact about his life as much as the term is."""
    secret = "the thing his sister said at christmas"
    day = (today() - _dt.timedelta(days=4)).isoformat()
    await recall(store, query=secret, kind="day", since=day, until=day)

    rows = [r["json"] for r in store.query("ledger", {"source": "memory"})
            if r["json"].get("event") == "recall_memory"]
    assert len(rows) == 1, rows
    row = rows[0]
    assert row["query_chars"] == len(secret)
    assert row["kind"] == "day"
    assert row["since"] is True and row["until"] is True
    blob = repr(row)
    assert day not in blob, "a date he asked about is a fact about his life"
    for fragment in secret.split():
        if len(fragment) > 3:
            assert fragment not in blob, fragment


# --------------------------------------------------------------------------
# the week chapter, written at week close
# --------------------------------------------------------------------------


class Gateway:
    """The nightly's model, with its replies queued."""

    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.consumers: list[str] = []

    def complete_json(self, messages, schema, *, schema_name="response",
                      max_tokens=None, deadline_s=None, consumer="nightly"):
        self.consumers.append(consumer)
        if not self.replies:
            raise RuntimeError("no reply queued")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


CURATION: dict[str, Any] = {"threads": [], "today_threads": [], "revise": [],
                            "lately": "", "lately_line": ""}


def digest_for(gateway, summary: str):
    from mind.nightly import Digest as Context

    return Context(target_date=None, gateway=gateway, data={
        "day_summary": summary, "events": [], "people": [],
        "emotional_texture": "calm", "themes": [], "reactions": [],
        "questions": [], "intentions": []})


def nightly(store, gateway, day: _dt.date, summary: str):
    context = digest_for(gateway, summary)
    context.target_date = day
    return episodic.nightly(store, context, day)


@aio
async def test_A_CLOSED_WEEK_YIELDS_ONE_CHAPTER_AT_THE_NEXT_NIGHTLY(store):
    """**THE WEEK IS CHAPTERED WHEN IT CLOSES, NOT 21 DAYS LATER.**

    `L3_AFTER_DAYS` used to be the only thing that made a chapter, so a week
    was unrecallable for three weeks after it ended -- which is exactly the
    stretch in which somebody asks what last week was like. The 21-day rule
    keeps its own job (the prune of the raw episodes into the archive, vivid
    days kept) and is untouched by this.

    The week, its Monday and the nightly's target date are all derived from
    the box's clock, so this drives the real ISO boundary on any day it runs.
    """
    last_monday = monday_of(today()) - _dt.timedelta(days=7)
    seed_days(store, *((last_monday + _dt.timedelta(days=i),
                        f"day {i} of the week the kettle broke")
                       for i in range(7)))
    this_monday = monday_of(today())

    gateway = Gateway(CURATION, {"title": "The kettle week",
                                 "summary": "seven days of boiling water"})
    outcome = nightly(store, gateway, this_monday, "monday began")

    week = episodic._iso_week(last_monday.isoformat())
    assert outcome["chapter"] == week, outcome
    assert "episodic.chapter" in gateway.consumers
    chapters = episodic.load_archive(store)["chapters"]
    assert [c["week"] for c in chapters] == [week]
    assert chapters[0]["title"] == "The kettle week"
    assert chapters[0]["from"] == last_monday.isoformat()
    assert chapters[0]["to"] == (last_monday + _dt.timedelta(days=6)).isoformat()
    #: and the raw episodes are STILL IN L1: the chapter is not the prune.
    assert len(episodic.load(store)["episodes"]) == 8

    #: THE NIGHT AFTER: the week already has its chapter and is not asked
    #: again -- no second chapter and no second model call.
    second = Gateway(CURATION)
    nightly(store, second, this_monday + _dt.timedelta(days=1), "tuesday began")
    assert "episodic.chapter" not in second.consumers
    assert [c["week"] for c in episodic.load_archive(store)["chapters"]] == [week]


@aio
async def test_A_WEEK_THAT_HAS_NOT_CLOSED_IS_NOT_CHAPTERED(store):
    """The boundary, driven from the other side: the current week's own days
    are not a chapter however many of them there are."""
    this_monday = monday_of(today())
    seed_days(store, (this_monday, "monday"),
              (this_monday + _dt.timedelta(days=1), "tuesday"))

    assert episodic.chapter_due(episodic.load(store), episodic.load_archive(store),
                                date=(this_monday + _dt.timedelta(days=2)).isoformat()) == []


@aio
async def test_THE_CHAPTER_IS_RECALLABLE_FROM_THE_MONDAY_AFTER_ITS_WEEK(store):
    """What the whole change is FOR, end to end: the week closes, the nightly
    writes the chapter, and `recall_memory(kind="week")` answers it the same
    day -- rather than three weeks later."""
    last_monday = monday_of(today()) - _dt.timedelta(days=7)
    seed_days(store, *((last_monday + _dt.timedelta(days=i), f"day {i}")
                       for i in range(7)))
    nightly(store, Gateway(CURATION, {"title": "The kettle week",
                                      "summary": "seven days of boiling water"}),
            monday_of(today()), "monday began")

    got = await recall(store, query="boiling", kind="week")

    assert got["found"] == 1, got["memories"]
    assert "seven days of boiling water" in got["memories"][0]


@aio
async def test_A_FAILED_CHAPTER_CALL_WRITES_NOTHING_AND_IS_ASKED_AGAIN(store):
    """A model that does not answer must not produce a chapter -- an empty
    week in the autobiography is permanent -- and must not consume the week
    either, or the retry would never happen."""
    from mind import becoming

    last_monday = monday_of(today()) - _dt.timedelta(days=7)
    seed_days(store, *((last_monday + _dt.timedelta(days=i), f"day {i}")
                       for i in range(7)))
    this_monday = monday_of(today())

    nightly(store, Gateway(CURATION), this_monday, "monday began")

    assert episodic.load_archive(store)["chapters"] == []
    assert "episodic.chapter" in becoming.load_row(store)["gaps"]

    nightly(store, Gateway(CURATION, {"title": "T", "summary": "S"}),
            this_monday + _dt.timedelta(days=1), "tuesday began")
    assert len(episodic.load_archive(store)["chapters"]) == 1


# --------------------------------------------------------------------------
# the ledger rows the console and `ledger_fts` read
# --------------------------------------------------------------------------


def episodic_rows(store) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", {"source": "episodic"},
                                           order="id asc")]


@aio
async def test_THE_DAY_ROW_CARRIES_THE_SUMMARY_AND_A_DATE_IS_NOT_REWRITTEN(store):
    """**ONE ROW PER DATE, AND IT CARRIES THE TEXT.**

    The `event: episode` row existed before 317 and carried the pass's
    outcome only -- counts, names, flags -- so neither the console nor the
    `ledger_fts` triggers had the day's own words. And a re-integrate of the
    same night appended a second one, which would have put the day into the
    index twice.
    """
    day = today() - _dt.timedelta(days=1)
    nightly(store, Gateway(CURATION), day, "the hall light stopped flickering")

    rows = [r for r in episodic_rows(store) if r.get("event") == "episode"]
    assert len(rows) == 1, rows
    assert rows[0]["summary"] == "the hall light stopped flickering"

    nightly(store, Gateway(CURATION), day, "the hall light stopped flickering")
    rows = [r for r in episodic_rows(store) if r.get("event") == "episode"]
    assert len(rows) == 1, rows


@aio
async def test_THE_CHAPTER_WRITES_ITS_OWN_ROW(store):
    """`event: chapter`, source `episodic`, the text as its payload."""
    last_monday = monday_of(today()) - _dt.timedelta(days=7)
    seed_days(store, *((last_monday + _dt.timedelta(days=i), f"day {i}")
                       for i in range(7)))
    nightly(store, Gateway(CURATION, {"title": "The kettle week",
                                      "summary": "seven days of boiling water"}),
            monday_of(today()), "monday began")

    rows = [r for r in episodic_rows(store) if r.get("event") == "chapter"]
    assert len(rows) == 1, rows
    assert rows[0]["week"] == episodic._iso_week(last_monday.isoformat())
    assert rows[0]["title"] == "The kettle week"
    assert rows[0]["summary"] == "seven days of boiling water"


# --------------------------------------------------------------------------
# the automatic block pays nothing
# --------------------------------------------------------------------------


def reaches_episodic(source: str) -> str | None:
    """The first AST node in `source` that names `episodic`, or None.

    An AST pass and not a `grep`: a comment naming `episodic` is fine and so
    is a string; an IMPORT, an ATTRIBUTE or a NAME is not.
    """
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if "episodic" in alias.name:
                    return ast.dump(node)
        if isinstance(node, ast.ImportFrom):
            if "episodic" in (node.module or ""):
                return ast.dump(node)
            for alias in node.names:
                if "episodic" in alias.name:
                    return ast.dump(node)
        if isinstance(node, ast.Attribute) and node.attr == "episodic":
            return ast.dump(node)
        if isinstance(node, ast.Name) and node.id == "episodic":
            return ast.dump(node)
    return None


def test_THE_AUTOMATIC_RECALL_BLOCK_NEVER_CALLS_EPISODIC():
    """**PINNED BY THE SOURCE, BECAUSE THE COST IS THE TURN'S.**

    The brief's point 3: "the automatic recall block (`context/recall.py`)
    does NOT call `episodic.recall` and reads no `episodic` row ... so the
    turn's path pays nothing". That is Ryan's own framing of the ask -- "not
    included in the current contextual search" -- and it is the kind of rule
    a later convenience import breaks silently, because adding a leg to
    recall makes every existing test slower and none of them red.

    **A PIN CANNOT BE SEEN TO FAIL ON THE PRE-317 CODE -- it passes before
    and after, which is what a pin IS -- so the INSTRUMENT is driven both
    ways instead** (`make test-orders DROP=1` is the same arrangement). An
    allowlist nobody can see reject anything is how a real import hides
    inside a green pin.
    """
    from brain.context import recall as recall_mod

    assert reaches_episodic("from mind import episodic") is not None
    assert reaches_episodic("import mind.episodic") is not None
    assert reaches_episodic("mind.episodic.recall(store, q)") is not None
    assert reaches_episodic("# episodic is deliberately not read here") is None

    source = pathlib.Path(recall_mod.__file__).read_text(encoding="utf-8")
    assert reaches_episodic(source) is None, source

    #: and the ledger half: the block reads four sources and `episodic` is
    #: not one, so the rows 317 adds are findable on request and invisible
    #: to the turn.
    assert "episodic" not in recall_mod.LEDGER_SOURCES


# --------------------------------------------------------------------------
# the knob
# --------------------------------------------------------------------------


def test_THE_KNOB_IS_ALLOWLIST_FORM_AND_DEFAULTS_ON():
    """`BRAIN_MIND_STORY_RECALL`, read the way every sibling is read: the
    ALLOWLIST (1/true/yes/on) and never a denylist, where a typo turns a knob
    on. Read under one name by the config that ACTS on it (`ToolsConfig`) and
    by the config that PUBLISHES it (`MindConfig`), so the two cannot
    disagree about what the operator set."""
    assert ToolsConfig.from_env({}).story_recall is True
    assert MindConfig().story_recall is True
    assert MindConfig.from_env({}).story_recall is True
    for raw in ("1", "true", "YES", "on"):
        assert ToolsConfig.from_env({"BRAIN_MIND_STORY_RECALL": raw}).story_recall is True
        assert MindConfig.from_env({"BRAIN_MIND_STORY_RECALL": raw}).story_recall is True
    for raw in ("0", "no", "off", "maybe", " "):
        assert ToolsConfig.from_env({"BRAIN_MIND_STORY_RECALL": raw}).story_recall is False
        assert MindConfig.from_env({"BRAIN_MIND_STORY_RECALL": raw}).story_recall is False


def test_THE_KNOB_IS_ON_THE_HEALTH_SURFACE(store):
    """CLAUDE.md: "a knob's state is read from the running child (`/health`,
    environ), never a brief or a default" -- and a knob taking its code
    default is ABSENT from the child's environ, so without this line there is
    no way to establish what the robot is running."""
    from brain.mind_loop.loop import MindLoop

    off = MindLoop(store=store, gateway=None, engine=None,
                   config=MindConfig.from_env({"BRAIN_MIND_STORY_RECALL": "0"}))
    assert off.health()["story_recall"] == {"enabled": False}
    on = MindLoop(store=store, gateway=None, engine=None,
                  config=MindConfig.from_env({}))
    assert on.health()["story_recall"] == {"enabled": True}


@aio
async def test_THE_KNOB_OFF_IS_THE_PRE_317_TOOL_EXACTLY(store):
    """OFF IS THE WAY BACK and it is one env line.

    The two kinds leave the enum, `until` leaves the schema and the scope
    line goes back to what it said -- so a model on a box with the knob down
    is never offered a kind the box will not serve, which is a better
    refusal than an empty answer.
    """
    seed_days(store, (today() - _dt.timedelta(days=2), "the kettle boiled over"))
    built = tools(story_recall=False)["recall_memory"]

    assert "day" not in built.parameters["properties"]["kind"]["enum"]
    assert "week" not in built.parameters["properties"]["kind"]["enum"]
    assert "until" not in built.parameters["properties"]
    assert built.parameters["required"] == ["query"]

    refused = await built.executor({"query": "kettle", "kind": "day"}, ctx(store))
    assert refused["ok"] is False and "must be one of" in refused["error"]

    got = await built.executor({"query": "kettle"}, ctx(store))
    assert got["found"] == 0, got["memories"]
    assert got["scope"] == memory_tool.SCOPE_LINE_NO_STORY
