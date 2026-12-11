"""memory: the three model-facing writes, against a real store.

Task 12 Part C.3, `REWRITE-PLAN.md:697`, `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 6
and T5. Every test here opens a real `brain.store.Store` in `tmp_path`, so the
rows are asserted against the real schema and its CHECK constraints -- which
is how difference C1 was found (`ledger.source` has no `memory`).

The shapes asserted are the ones 6.4 will read: one `ledger` row per call, one
keyed `state` row per fact key, and the key grammar
`fact.<who>.<kind>.<slug>` / `curiosity.<slug>`.
"""

from __future__ import annotations

import dataclasses

import pytest
from brain.store import Store
from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig

pytestmark = pytest.mark.asyncio


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


def tools(**overrides) -> dict[str, object]:
    cfg = dataclasses.replace(ToolsConfig.from_env({}), **overrides)
    return {tool.name: tool for tool in memory_tool.build(cfg)}


def ctx(store) -> ToolContext:
    return ToolContext(store=store, session_id="reachy", run_id="run-7")


def ledger_rows(store):
    """The family's own rows. BRIEF 669: a fact about him now files to his
    page as it is written, and that filing is the pages' row, not this one."""
    return [r for r in store.query("ledger", order="id asc") if r.get("writer") != "mind.pages"]


# --------------------------------------------------------------------------
# the family's shape
# --------------------------------------------------------------------------


async def test_the_family_is_three_writes_and_ONE_read():
    """TASK 254 made this four, and the fourth is the family's first READ.

    The three writes stay `read_only=False` -- each adds a row -- and
    `recall_memory` is True, which is what lets a robot-started turn call it:
    the forbidden set is about ACTS, and looking something up is not one.
    """
    built = tools()
    assert sorted(built) == [
        "forget_fact", "intend", "mark_moment", "note_curiosity", "on_my_mind",
        "recall_memory", "remember_fact", "start_project", "task", "think_over"]
    for tool in built.values():
        assert tool.family == "memory"
        assert tool.parameters["additionalProperties"] is False
    assert built["recall_memory"].read_only is True
    #: 641 (3): the family's second read.
    assert built["on_my_mind"].read_only is True
    #: 859: `think_over` writes his ask; 915: `start_project` his project.
    for name in ("forget_fact", "intend", "mark_moment", "note_curiosity", "remember_fact",
                 "start_project", "task", "think_over"):
        assert built[name].read_only is False, name


async def test_remember_facts_schema_is_rrrobots_carried_whole():
    """`wrappers.py:105-118`, "the best one in the file"."""
    props = tools()["remember_fact"].parameters["properties"]
    assert tools()["remember_fact"].parameters["required"] == ["who", "fact"]
    assert props["kind"]["enum"] == ["life", "trait", "pref", "relation", "state", "event"]
    assert props["pin"]["type"] == "boolean"
    assert "YYYY-MM-DD" in props["valid_until"]["description"]


async def test_mark_moments_schema_is_carried_with_its_default_of_high():
    props = tools()["mark_moment"].parameters["properties"]
    assert props["significance"]["enum"] == ["normal", "high"]
    assert memory_tool.DEFAULT_SIGNIFICANCE == "high"


# --------------------------------------------------------------------------
# remember_fact
# --------------------------------------------------------------------------


async def test_remember_fact_writes_one_state_row_and_one_ledger_row(store):
    result = await tools()["remember_fact"].executor(
        {"who": "Ryan", "fact": "takes his coffee black", "kind": "pref"}, ctx(store)
    )
    assert result["ok"] is True
    assert result["key"] == "fact.ryan.pref.takes-his-coffee-black"
    assert result["times"] == 1

    row = store.get("state", "fact.ryan.pref.takes-his-coffee-black")
    assert row is not None
    assert row["writer"] == "brain.tools.memory"
    payload = row["json"]
    assert payload["who"] == "Ryan"
    assert payload["fact"] == "takes his coffee black"
    assert payload["kind"] == "pref"
    assert payload["provenance"] == "stated"
    assert payload["pin"] is False
    assert payload["valid_until"] is None
    assert payload["run_id"] == "run-7"
    assert payload["session_id"] == "reachy"
    assert payload["times"] == 1
    assert payload["first_seen"] == payload["last_seen"]

    rows = ledger_rows(store)
    assert len(rows) == 1
    entry = rows[0]["json"]
    assert entry["event"] == "remember_fact"
    assert entry["family"] == "memory"
    assert entry["key"] == "fact.ryan.pref.takes-his-coffee-black"
    assert entry["run_id"] == "run-7"
    assert rows[0]["writer"] == "brain.tools.memory"


async def test_the_ledger_source_is_memory_and_the_knob_is_still_the_way_back(store):
    """Difference C1, closed by migration 0005 rather than described.

    Part C wrote these rows as `gateway` because `ledger.source` was
    CHECK-constrained to five values without `memory`.
    `brain/store/migrations/0005_ledger_sources.sql` rebuilt `ledger` with ten,
    so the default is now the honest label -- and `BRAIN_MEMORY_LEDGER_SOURCE`
    still writes `gateway` for a brain pointed at a store that has not been
    migrated yet. `docs/results/12-brain-slice-3.md` "Migration 0005".
    """
    import sqlite3

    await tools()["mark_moment"].executor({"moment": "we fixed it", "rests_on": "guess"},
                                          ctx(store))
    assert ledger_rows(store)[0]["source"] == "memory"
    assert ToolsConfig.from_env({}).memory_ledger_source == "memory"

    # The knob still decides, and its old value is still a legal source.
    result = await tools(memory_ledger_source="gateway")["mark_moment"].executor(
        {"moment": "again", "rests_on": "guess"}, ctx(store)
    )
    assert result["ok"] is True
    assert [row["source"] for row in ledger_rows(store)] == ["memory", "gateway"]

    # The CHECK is wider, not gone.
    with pytest.raises(sqlite3.IntegrityError):
        store.append("ledger", {"source": "bogus", "json": {}}, writer="test")
    result = await tools(memory_ledger_source="bogus")["mark_moment"].executor(
        {"moment": "no", "rests_on": "guess"}, ctx(store)
    )
    assert result["ok"] is False
    assert "could not mark that" in result["error"]


async def test_the_source_is_what_recall_filters_on(store):
    """The label is the point: recall reads `memory` and never reads `gateway`.

    `brain/context/recall.py` LEDGER_SOURCES. A row wearing `gateway` -- which
    is what these tools wrote before 0005 -- is invisible to the FTS leg, so
    the module docstring's "findable by recall in the same session" was only
    true from 0005 on.
    """
    from brain.context.recall import LEDGER_SOURCES

    assert "memory" in LEDGER_SOURCES
    assert "gateway" not in LEDGER_SOURCES

    await tools()["remember_fact"].executor(
        {"who": "ryan", "fact": "keeps the good coffee in the freezer"}, ctx(store)
    )
    await tools(memory_ledger_source="gateway")["remember_fact"].executor(
        {"who": "ryan", "fact": "hides the biscuits in the freezer too"}, ctx(store)
    )
    #: BRIEF 797: recall's ledger leg reads `ledger_recall_fts` (0024), which
    #: holds only `LEDGER_SOURCES` rows; `ledger_fts` is gone (0030).
    visible = store.query("ledger_recall_fts", {"ledger_recall_fts": "freezer"})
    assert [row["source"] for row in visible] == ["memory"]


async def test_all_six_optional_fields_round_trip(store):
    await tools()["remember_fact"].executor(
        {
            "who": "ryan",
            "fact": "is allergic to penicillin",
            "kind": "life",
            "provenance": "observed",
            "pin": True,
            "valid_until": "2027-01-31",
        },
        ctx(store),
    )
    payload = store.get("state", "fact.ryan.life.is-allergic-to-penicillin")["json"]
    assert payload["provenance"] == "observed"
    assert payload["pin"] is True
    assert payload["valid_until"] == "2027-01-31"


async def test_restating_a_fact_updates_the_same_row_and_counts_it(store):
    tool = tools()["remember_fact"]
    first = await tool.executor({"who": "ryan", "fact": "likes jazz"}, ctx(store))
    second = await tool.executor({"who": "ryan", "fact": "likes jazz"}, ctx(store))
    assert first["key"] == second["key"]
    assert second["times"] == 2
    row = store.get("state", first["key"])
    assert row["json"]["times"] == 2
    # `first_seen` survives the update; `ts` is the row's creation time and
    # `updated_at` moved, which is `Store.set`'s own contract.
    assert row["json"]["first_seen"] <= row["json"]["last_seen"]
    assert row["ts"] <= row["updated_at"]
    # Two ledger rows: the state row is the fact, the ledger is the telling.
    assert len(ledger_rows(store)) == 2


async def test_the_default_kind_is_state_and_it_is_in_the_key(store):
    result = await tools()["remember_fact"].executor(
        {"who": "ryan", "fact": "is at the desk"}, ctx(store)
    )
    assert result["key"] == "fact.ryan.state.is-at-the-desk"


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ({"fact": "x"}, "who is required"),
        ({"who": "ryan"}, "fact is required"),
        ({"who": "", "fact": "x"}, "who is required"),
        ({"who": "ryan", "fact": "   "}, "fact is required"),
        ({"who": "ryan", "fact": "x", "kind": "vibe"}, "kind must be one of"),
        ({"who": "ryan", "fact": "x", "valid_until": "soon"}, "valid_until must be a date"),
        ({"who": "ryan", "fact": "x", "valid_until": "2027-13-40"}, "valid_until"),
        ({"who": "ryan", "fact": "x", "pin": "yes"}, "pin must be true or false"),
        ({"who": 12, "fact": "x"}, "who must be a string"),
        ({"who": "ryan", "fact": "x", "colour": "blue"}, "unknown field(s): colour"),
    ],
)
async def test_a_schema_violation_is_a_result_and_writes_nothing(store, arguments, expected):
    result = await tools()["remember_fact"].executor(arguments, ctx(store))
    assert result["ok"] is False
    assert expected in result["error"]
    assert ledger_rows(store) == []


async def test_no_store_is_a_result_body():
    result = await tools()["remember_fact"].executor(
        {"who": "ryan", "fact": "x"}, ToolContext(store=None)
    )
    assert result == {"ok": False, "error": "memory unavailable (no store)"}


async def test_a_store_that_refuses_the_write_is_a_result_body(store):
    class Broken:
        def get(self, table, key):
            return None

        def set(self, *a, **k):
            raise OSError("database is locked")

        def append(self, *a, **k):
            raise OSError("database is locked")

    result = await tools()["remember_fact"].executor(
        {"who": "ryan", "fact": "x"},
        ToolContext(store=Broken(), session_id="reachy"),
    )
    assert result["ok"] is False
    assert "could not remember that" in result["error"]
    assert "database is locked" in result["error"]


# --------------------------------------------------------------------------
# the key grammar
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Ryan", "ryan"),
        ("  takes his COFFEE black!  ", "takes-his-coffee-black"),
        ("a/b c", "a-b-c"),
        ("", "x"),
        ("!!!", "x"),
        ("Ünïcodé", "n-cod"),  # non-ascii collapses to hyphens, never to nothing
    ],
)
async def test_slug_is_lowercase_hyphenated_and_never_empty(text, expected):
    got = memory_tool.slug(text)
    assert got == got.strip("-").lower()
    assert got
    assert got == expected


async def test_a_long_fact_is_truncated_with_a_digest_so_two_do_not_collide():
    a = "the hall light flickers whenever the dryer starts its second cycle"
    b = "the hall light flickers whenever the kettle is on and the fridge kicks in"
    ka, kb = memory_tool.slug(a), memory_tool.slug(b)
    assert len(ka) <= memory_tool.MAX_SLUG
    assert len(kb) <= memory_tool.MAX_SLUG
    assert ka != kb
    assert ka.startswith("the-hall-light-flickers-whenever-the")
    # Stable for the same input.
    assert memory_tool.slug(a) == ka


async def test_the_key_helpers_are_the_documented_grammar():
    assert memory_tool.fact_key("Ryan", "pref", "likes jazz") == "fact.ryan.pref.likes-jazz"
    assert memory_tool.curiosity_key("Why does it flicker?") == "curiosity.why-does-it-flicker"


# --------------------------------------------------------------------------
# mark_moment
# --------------------------------------------------------------------------


async def test_mark_moment_writes_a_ledger_row_and_no_state_row(store):
    before = set(r["key"] for r in store.query("state"))
    result = await tools()["mark_moment"].executor(
        {"moment": "Ryan got the arm working", "rests_on": "guess"}, ctx(store)
    )
    assert result["ok"] is True
    assert result["significance"] == "high"
    assert isinstance(result["ledger_id"], int)
    rows = ledger_rows(store)
    assert len(rows) == 1
    entry = rows[0]["json"]
    assert entry["event"] == "mark_moment"
    assert entry["family"] == "memory"
    #: BRIEF 957: a guess is stored marked as one, its field on the row.
    assert entry["moment"] == "(my guess) Ryan got the arm working"
    assert entry["rests_on"] == "guess"
    assert entry["significance"] == "high"
    assert entry["run_id"] == "run-7"
    assert set(r["key"] for r in store.query("state")) == before


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ({}, "moment is required"),
        ({"moment": ""}, "moment is required"),
        ({"moment": "x", "significance": "enormous"}, "significance must be one of"),
        ({"moment": "x", "when": "now"}, "unknown field(s): when"),
    ],
)
async def test_mark_moment_validation_is_a_result(store, arguments, expected):
    result = await tools()["mark_moment"].executor(arguments, ctx(store))
    assert result["ok"] is False
    assert expected in result["error"]
    assert ledger_rows(store) == []


async def test_mark_moment_takes_normal_too(store):
    result = await tools()["mark_moment"].executor(
        {"moment": "the kettle boiled", "significance": "normal", "rests_on": "guess"},
        ctx(store)
    )
    assert result["significance"] == "normal"


# --------------------------------------------------------------------------
# note_curiosity -- designed here, not ported (docs/rules/archive/tools-rrrobot-2026-09-06.md T5)
# --------------------------------------------------------------------------


async def test_note_curiosity_writes_an_open_question_as_state_and_ledger(store):
    result = await tools()["note_curiosity"].executor(
        {
            "question": "Why does the hall light flicker?",
            "topic": "the hall light",
            "why": "Ryan mentioned it twice",
            "rests_on": "guess",
        },
        ctx(store),
    )
    assert result["ok"] is True
    assert result["key"] == "curiosity.why-does-the-hall-light-flicker"
    assert result["status"] == "open"

    payload = store.get("state", result["key"])["json"]
    assert payload["question"] == "Why does the hall light flicker?"
    assert payload["topic"] == "the hall light"
    assert payload["why"] == "Ryan mentioned it twice"
    assert payload["status"] == "open"
    assert payload["run_id"] == "run-7"
    assert payload["times"] == 1

    entry = ledger_rows(store)[0]["json"]
    assert entry["event"] == "note_curiosity"
    assert entry["family"] == "memory"
    assert entry["key"] == result["key"]


async def test_note_curiosity_needs_only_the_question(store):
    result = await tools()["note_curiosity"].executor(
        {"question": "who built it?", "rests_on": "guess"}, ctx(store))
    assert result["ok"] is True
    payload = store.get("state", result["key"])["json"]
    assert payload["topic"] == ""
    assert payload["why"] == ""


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ({}, "question is required"),
        ({"question": " "}, "question is required"),
        ({"question": "x", "answer": "y"}, "unknown field(s): answer"),
    ],
)
async def test_note_curiosity_validation_is_a_result(store, arguments, expected):
    result = await tools()["note_curiosity"].executor(arguments, ctx(store))
    assert result["ok"] is False
    assert expected in result["error"]
    assert ledger_rows(store) == []


async def test_asking_the_same_question_twice_updates_one_row(store):
    tool = tools()["note_curiosity"]
    await tool.executor({"question": "why?", "rests_on": "guess"}, ctx(store))
    second = await tool.executor({"question": "why?", "rests_on": "guess"}, ctx(store))
    assert second["times"] == 2
    assert len(ledger_rows(store)) == 2


# --------------------------------------------------------------------------
# what the rows are for
# --------------------------------------------------------------------------


async def test_a_remembered_fact_is_findable_by_the_ledger_fts_leg(store):
    """The insert trigger of `ledger_recall_fts` (migration 0024; the index the
    leg named `ledger_fts` searches since 496, and the only one since 797)
    indexes it, so what the robot was just told is recallable in the same
    session -- which RRRobot's `memory_write` could not do until the nightly
    re-index (`memory_tools.py:157-159`)."""
    await tools()["remember_fact"].executor(
        {"who": "ryan", "fact": "keeps the good coffee in the freezer"}, ctx(store)
    )
    hits = store.query("ledger_recall_fts", {"ledger_recall_fts": "freezer"}, limit=5)
    assert hits
    assert "freezer" in hits[0]["json"]


async def test_the_free_text_fields_are_clipped(store):
    long = "x" * 5000
    result = await tools()["remember_fact"].executor(
        {"who": "ryan", "fact": long}, ctx(store)
    )
    payload = store.get("state", result["key"])["json"]
    assert len(payload["fact"]) == memory_tool.MAX_TEXT


# --------------------------------------------------------------------------
# task 77 Part C: a memory write belongs to the robot's own sessions
# --------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["remember_fact", "note_curiosity", "mark_moment"])
async def test_a_bench_session_cannot_write_a_memory(store, name):
    """TASK 77 PART C. Ryan, 2026-09-23: the robot keeps bringing up a kitchen
    light and a two o'clock delivery.

    Both come from **bench sessions**. `partE-baseline`, 2026-09-06T21:27:40Z,
    made two `note_curiosity` calls -- "Is there any way for me to sense or
    control the kitchen light ...?" and "Who was the ~2pm delivery at the door
    for ...?" -- and each wrote a keyed `state` row that `mind.residents` has
    been maintaining ever since. Thirteen of the sixty-nine memory-tool ledger
    rows in gx10-1's store are from harness sessions, including one false
    durable fact about Ryan written by `t22-probe`.

    A harness is not the robot's life. The write is refused and **nothing**
    lands -- no `state` row and no `ledger` row, so nothing becomes recallable
    and nothing reaches the mind engines.
    """
    arguments = {
        "remember_fact": {"who": "ryan", "fact": "The kitchen light is on."},
        "note_curiosity": {"question": "Is the kitchen light on?", "rests_on": "guess"},
        "mark_moment": {"moment": "A delivery at the door around two.", "rests_on": "guess"},
    }[name]
    bench = ToolContext(store=store, session_id="partE-baseline", run_id="r58aa5c3fce69")
    result = await tools()[name].executor(arguments, bench)
    assert result["ok"] is False
    assert result["status"] == "refused"
    assert "not my life" in result["error"]
    # nothing recallable, nothing durable
    assert ledger_rows(store) == []
    assert [r["key"] for r in store.query("state")
            if r["key"] != "schema_version"] == []

    # and the same call on the robot's own session, and its inner voice, lands
    for session in ("reachy", "reachy-iv"):
        ok = await tools()[name].executor(
            arguments, ToolContext(store=store, session_id=session, run_id="run-7"))
        assert ok["ok"] is True, session
    assert len(ledger_rows(store)) == 2


async def test_an_unscoped_tools_config_admits_every_session(store):
    """The field is empty by default (`ToolsConfig.memory_sessions`), which is
    what every caller got before task 77 and what a test that does not care
    about sessions wants. Only a config that names the robot's sessions --
    which `from_env` and `resolve` both build -- turns the guard on."""
    unscoped = {tool.name: tool
                for tool in memory_tool.build(ToolsConfig())}
    result = await unscoped["remember_fact"].executor(
        {"who": "ryan", "fact": "x"},
        ToolContext(store=store, session_id="partE-baseline", run_id="r1"))
    assert result["ok"] is True


# ==========================================================================
# 254: the robot searches its own memory on purpose
# ==========================================================================
#
# Ryan's ask, verbatim: "Can we give the robot the ability to search it's own
# memories?" Every fixture below is built by CALLING THE WRITERS, as the brief
# requires, so the read is exercised against rows the tools actually produce
# rather than rows a test invented -- the hand-written-stub fault that put two
# unusable Roon tools in front of him.


async def _write(store, name, args, session="reachy"):
    built = tools()[name]
    if name in ("mark_moment", "note_curiosity"):
        args = {"rests_on": "guess", **args}  # BRIEF 957: the field, required
    return await built.executor(args, ToolContext(
        store=store, session_id=session, run_id="run-7"))


async def _recall(store, **args):
    return await tools()["recall_memory"].executor(args, ctx(store))


async def test_A_FACT_A_MOMENT_AND_A_TURN_COME_BACK_AND_THE_INNER_LIFE_DOES_NOT(store):
    """The brief's step 3 fixture, built through the writers."""
    await _write(store, "remember_fact",
                 {"who": "ryan", "fact": "the kitchen tap drips", "kind": "state"})
    await _write(store, "mark_moment", {"moment": "fixed the kitchen tap together"})

    got = await _recall(store, query="kitchen tap")

    assert got["ok"] is True
    blob = " ".join(got["memories"])
    assert "kitchen tap drips" in blob
    assert "fixed the kitchen tap" in blob
    assert got["found"] == len(got["memories"]) <= 10


async def test_THE_CONVERSATION_LEG_IS_THIS_SESSION_ONLY_AND_SAYS_SO(store):
    """**THE REACH IS NOT UNIFORM AND THE ANSWER CARRIES THE CAVEAT.**

    `recall()` refuses `session_id=None` by rule (brain-core §8, task 185
    step 1, no escape hatch), so the conversation leg cannot reach last
    week. Facts and moments are cross-session. A model that got an empty
    result would otherwise conclude nothing was ever said, so the scope
    travels in the answer rather than only in a docstring.
    """
    got = await _recall(store, query="anything at all")

    assert "this session only" in got["scope"]
    assert "across all time" in got["scope"]


async def test_CURIOSITIES_ARE_NOT_A_KIND_AND_ARE_NEVER_RETURNED(store):
    """**THE ROWS WHOSE KEYS ARE MADE FROM HIS LIFE.**

    `note_curiosity` writes `curiosity.<slug>` where the slug is built from
    the robot's question about Ryan. CLAUDE.md counts those by prefix and
    never lists them, so a memory search that walked the keyed table would
    be the one surface that reads them out. The enum is a closed set and
    `curiosity` is deliberately not in it.
    """
    await _write(store, "note_curiosity",
                 {"question": "why does the kitchen tap drip", "topic": "tap"})

    assert "curiosity" not in memory_tool.RECALL_KINDS
    got = await _recall(store, query="kitchen tap drip")

    assert got["ok"] is True
    blob = " ".join(got["memories"])
    assert "why does the kitchen tap drip" not in blob
    assert "curiosity.why-does" not in blob, "the key is built from his words"
    #: AND THE FAMILY'S OWN LEDGER ROWS DO NOT COME BACK AS CONVERSATION.
    #: Driving this is what found them: a `note_curiosity` row matched the
    #: lexical leg and rendered as `ledger/memory · note_curiosity` -- the
    #: event name and no content, spending one of the ten. The tool's OWN
    #: rows are indexed too, so without this a search would match its own
    #: past searches.
    assert "note_curiosity" not in blob, blob
    assert got["found"] == 0, got["memories"]


async def test_SINCE_BOUNDS_AND_AN_UNDATED_ROW_DOES_NOT_SNEAK_THROUGH(store):
    """A bound nothing can be shown to satisfy must exclude, not include.

    An undated row is KEPT when no bound is asked for and DROPPED when one
    is: passing it silently would make `since` look like it worked.
    """
    await _write(store, "remember_fact", {"who": "ryan", "fact": "tap drips"})

    assert (await _recall(store, query="tap", since="2000-01-01"))["found"] >= 1
    assert (await _recall(store, query="tap", since="2099-01-01"))["found"] == 0


async def test_AN_EMPTY_STORE_IS_AN_ANSWER_AND_NOT_AN_ERROR(store):
    got = await _recall(store, query="anything")
    assert got["ok"] is True and got["found"] == 0 and got["memories"] == []


async def test_THE_ROW_CARRIES_LENGTHS_AND_COUNTS_AND_NEVER_THE_QUERY(store):
    """CLAUDE.md's privacy rule, scanned for rather than asserted.

    The query is the model's words about Ryan's life and `about` is a roster
    key. Step 4's read needs the length, the kind and the hit count, and
    nothing it needs is the text.
    """
    secret = "the thing his sister said at christmas"
    await _recall(store, query=secret, about="ryan", kind="fact")

    rows = [r["json"] for r in ledger_rows(store)
            if r["json"].get("event") == "recall_memory"]
    assert len(rows) == 1, rows
    row = rows[0]
    assert row["query_chars"] == len(secret)
    assert row["kind"] == "fact" and row["about"] is True
    assert isinstance(row["hits"], int)
    blob = repr(row)
    for fragment in secret.split():
        if len(fragment) > 3:
            assert fragment not in blob, fragment
    assert "ryan" not in blob, "the roster key is a person"


async def test_A_FOREIGN_SESSION_IS_REFUSED_LIKE_THE_WRITERS(store):
    """Task 77 Part C's guard, and a read needs it MORE than a write: a
    foreign write adds a row somebody can delete, a foreign read hands that
    session Ryan's facts."""
    await _write(store, "remember_fact", {"who": "ryan", "fact": "tap drips"})

    got = await tools()["recall_memory"].executor(
        {"query": "tap"}, ToolContext(store=store, session_id="someone-else"))

    assert got["ok"] is False and got["status"] == "refused"
    assert "memories" not in got


async def test_THE_CONVERSATION_LEG_RETURNS_THIS_SESSION_AND_NEVER_THE_INNER_LIFE(store):
    """**THE SIDE DOOR THE BRIEF NAMES, DRIVEN.**

    The tool reuses `context.recall.recall()` rather than issuing its own
    queries, so the inner life's hidden session is excluded by the SAME rule
    that excludes it from the automatic block -- rather than by a second
    filter that could drift from it. `reachy-iv` is the session that reached
    a conversation once before (defect D-E4) and the scoping rule exists
    because of it.
    """
    store.append("turns", {"session_id": "reachy", "role": "user",
                           "text": "the hall light flickers again"}, writer="test")
    store.append("turns", {"session_id": "reachy", "role": "assistant",
                           "text": "I will look at the hall light"}, writer="test")
    store.append("turns", {"session_id": "reachy-iv", "role": "assistant",
                           "text": "I wonder about the hall light at night"},
                 writer="test")

    got = await _recall(store, query="hall light", kind="conversation")

    blob = " ".join(got["memories"])
    assert "flickers again" in blob, blob
    assert "I wonder about" not in blob, "the inner life reached a conversation"


async def test_AN_UNSCOPED_CALL_RETURNS_NOTHING_RATHER_THAN_THE_CORPUS(store):
    """`recall()` REFUSES `session_id=None` and has no escape hatch, because
    the firewall used to be switched off by an argument being absent. A tool
    context with no session gets no conversation hits -- not the store."""
    store.append("turns", {"session_id": "reachy", "role": "user",
                           "text": "the hall light flickers"}, writer="test")

    got = await tools()["recall_memory"].executor(
        {"query": "hall light", "kind": "conversation"},
        ToolContext(store=store, session_id="reachy", run_id="r"))
    assert got["ok"] is True

    #: and with the session emptied, the leg contributes nothing at all
    from brain.tools import memory as m
    counts = {"fact": 0, "moment": 0, "conversation": 0}
    assert m._recall_turns(store, "memory", "hall light", "", counts) == []
    assert counts["conversation"] == 0
