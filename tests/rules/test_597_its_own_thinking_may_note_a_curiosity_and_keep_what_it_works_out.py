"""Brief 597: its own thinking may note a curiosity and keep what it works out.

Decision 214, his words: "I think it should be both able to note curiosities
and save facts it works out on its own - given that they can be revised
later". An inner-life pass is a read-only turn (177's wall); from this brief
`note_curiosity` and `remember_fact` pass the wall there and nothing else does.
A fact kept so is the robot's OWN INFERENCE: standing `thought`, set in code,
with its source (the pass and the rows it reasoned from), shown as its own
thought wherever it is shown, superseded by his later words and never
promoted to told. Every day here is derived from a row the test seeded.
"""

from __future__ import annotations

import dataclasses
import json

import pytest
from brain.context.recall import recall
from brain.context.views import render_people_view
from brain.store import Store
from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools import registry as registry_mod
from brain.tools.config import ToolsConfig
from brain.tools.registry import Tool, ToolRegistry
from brain.turn.states import INNER_LIFE_TRIGGER, ROBOT_TURN_SOURCES
from mind.common import epoch

from mind import curiosity, pages, people

pytestmark = pytest.mark.asyncio

SESSION = "reachy"
IV_SESSION = "reachy-iv"
PASS_RUN = "r597-pass"
INFERRED = "Allison is his partner."
HIS = "Allison is my sister."
THOUGHT_QUERY = "Allison partner sister"
#: `turns.source` of an inner-life pass (`states.ROBOT_TURN_SOURCES`).
INNER_LIFE_SOURCE = "inner_life"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


def _registry(*extra: Tool) -> ToolRegistry:
    cfg = dataclasses.replace(ToolsConfig.from_env({}))
    return ToolRegistry([*memory_tool.build(cfg), *extra])


def _pass_ctx(store, run_id=PASS_RUN):
    """The context the engine hands a tool on an inner-life pass."""
    return ToolContext(store=store, session_id=IV_SESSION, run_id=run_id,
                       read_only=True, turn_source=INNER_LIFE_SOURCE)


def _his_ctx(store, run_id="r597-his"):
    return ToolContext(store=store, session_id=SESSION, run_id=run_id,
                       turn_source="voice")


async def _exec(registry, name, ctx, **args):
    if name in ("mark_moment", "note_curiosity"):
        args = {"rests_on": "guess", **args}  # BRIEF 957: the field, required
    res = await registry.execute(name, json.dumps(args), ctx)
    return res


def _seed_pass_rows(store, run_id=PASS_RUN):
    """The pass's own prompt row and one tool call it made before the write."""
    tid = store.append("turns", {"session_id": IV_SESSION, "run_id": run_id, "role": "user",
                                 "text": "[inner life] he mentioned Allison twice",
                                 "source": INNER_LIFE_SOURCE}, writer="test.597")
    lid = store.append("ledger", {"source": "gateway", "json": {
        "event": "tool_call", "tool": "recall_memory", "run_id": run_id,
        "session_id": IV_SESSION}}, writer="test.597")
    return tid, lid


async def test_the_registrys_inner_life_name_is_the_engines() -> None:
    assert getattr(registry_mod, "INNER_LIFE_SOURCE", None) == ROBOT_TURN_SOURCES[
        INNER_LIFE_TRIGGER] == INNER_LIFE_SOURCE


async def test_a_PASS_note_curiosity_is_kept_and_can_be_armed(store):
    registry = _registry()
    res = await _exec(registry, "note_curiosity", _pass_ctx(store),
                      question="Who is Allison to him?", topic="person:Allison")
    assert not res.refused_read_only, res
    assert res.ok and res.result["ok"] is True, res
    key = res.result["key"]
    row = store.get("state", key)["json"]
    #: THE SAME ROW A TURN'S note_curiosity WRITES (568's and 589's rules).
    turn = await _exec(registry, "note_curiosity", _his_ctx(store),
                       question="What does he sing?")
    twin = store.get("state", turn.result["key"])["json"]
    #: BRIEF 738 (5): and, a pass's own, what it reasoned from (`cites`).
    assert set(row) - {"cites"} == set(twin), (sorted(row), sorted(twin))
    now = epoch(row["last_seen"])
    armed = curiosity.armed(store, now, limit=10)
    assert key in {a["key"] for a in armed}, armed


async def test_a_PASS_remember_fact_is_kept_with_standing_thought_and_its_source(store):
    tid, lid = _seed_pass_rows(store)
    res = await _exec(_registry(), "remember_fact", _pass_ctx(store),
                      who="Allison", fact=INFERRED, kind="relation", provenance="stated")
    assert not res.refused_read_only, res
    assert res.result["ok"] is True, res
    row = store.get("state", res.result["key"])["json"]
    #: SET IN CODE: the model said "stated"; a pass never tells.
    assert row["standing"] == pages.THOUGHT
    assert row["provenance"] != "stated"
    assert row["source"]["pass"] == f"run:{PASS_RUN}"
    assert f"turn:{tid}" in row["source"]["rows"]
    assert f"ledger:{lid}" in row["source"]["rows"]
    #: Repeated, it is still a thought: never promoted by repetition.
    again = await _exec(_registry(), "remember_fact", _pass_ctx(store, "r597-pass-2"),
                        who="Allison", fact=INFERRED, kind="relation")
    assert store.get("state", again.result["key"])["json"]["standing"] == pages.THOUGHT


async def test_deep_think_and_every_other_writer_are_STILL_refused_in_a_pass(store):
    ran: list = []

    async def deep_think(args, ctx):
        ran.append(1)
        return {"ok": True}

    registry = _registry(Tool(name="deep_think", description="think", parameters={
        "type": "object", "properties": {}, "additionalProperties": False},
        executor=deep_think, family="think"))
    res = await _exec(registry, "deep_think", _pass_ctx(store))
    assert res.refused_read_only and ran == [], res
    for name in ("forget_fact", "mark_moment"):
        if name in registry:
            got = await _exec(registry, name, _pass_ctx(store))
            assert got.refused_read_only, (name, got)
    #: The two are allowed on the INNER LIFE only: another robot-started
    #: read-only turn (the proposer, a social remark) is refused them still.
    other = ToolContext(store=store, session_id=IV_SESSION, run_id="r-iv",
                        read_only=True, turn_source="iv_proposal")
    got = await _exec(registry, "remember_fact", other, who="ryan", fact="x is y")
    assert got.refused_read_only, got
    #: The line a pass is told names what is refused, and not the two.
    names = registry.refused_on_read_only(turn_source=INNER_LIFE_SOURCE)
    assert "deep_think" in names and "remember_fact" not in names \
        and "note_curiosity" not in names, names
    assert "remember_fact" in registry.refused_on_read_only(), "other turns unchanged"


async def test_his_later_contrary_statement_SUPERSEDES_the_inferred_fact_and_recall_gives_his(
        store):
    registry = _registry()
    mine = await _exec(registry, "remember_fact", _pass_ctx(store),
                       who="Allison", fact=INFERRED, kind="relation")
    old = mine.result["key"]
    his = await _exec(registry, "remember_fact", _his_ctx(store),
                      who="Allison", fact=HIS, kind="relation", replaces=old)
    assert his.result["ok"] is True and his.result["superseded"] == [old], his
    kept = store.get("state", old)["json"]
    assert kept["fact"] == INFERRED and kept["status"] == "superseded", "kept, never deleted"
    assert store.get("state", his.result["key"])["json"]["standing"] == pages.TOLD
    got = await _exec(registry, "recall_memory", _his_ctx(store, "r597-recall"),
                      query=THOUGHT_QUERY, kind="fact")
    lines = got.result["memories"]
    assert len(lines) == 1 and lines[0].endswith(HIS), lines

    #: HIS SAME WORDS over a thought: the row becomes his, the thought kept.
    same = await _exec(registry, "remember_fact", _pass_ctx(store, "r597-pass-3"),
                       who="ryan", fact="Ryan sings Rose.", kind="pref")
    told = await _exec(registry, "remember_fact", _his_ctx(store, "r597-his-2"),
                       who="ryan", fact="Ryan sings Rose.", kind="pref")
    assert told.result["key"] == same.result["key"]
    row = store.get("state", same.result["key"])["json"]
    assert row["standing"] == pages.TOLD
    assert row["was_thought"][-1]["source"]["pass"] == "run:r597-pass-3"

    #: A LATER INFERENCE THAT CONTRADICTS ONE supersedes it, both kept.
    a = await _exec(registry, "remember_fact", _pass_ctx(store, "r597-p4"),
                    who="ryan", fact="Ryan works nights.", kind="state")
    b = await _exec(registry, "remember_fact", _pass_ctx(store, "r597-p5"),
                    who="ryan", fact="Ryan works days.", kind="state",
                    replaces=a.result["key"])
    assert b.result["superseded"] == [a.result["key"]], b
    assert store.get("state", a.result["key"])["json"]["status"] == "superseded"
    assert store.get("state", b.result["key"])["json"]["standing"] == pages.THOUGHT


async def test_an_inferred_fact_about_a_named_person_does_not_OVERWRITE_a_told_one(store):
    registry = _registry()
    told = await _exec(registry, "remember_fact", _his_ctx(store),
                       who="Allison", fact=HIS, kind="relation")
    key = told.result["key"]
    #: Aimed at it, and in the same words: neither overwrites his.
    aimed = await _exec(registry, "remember_fact", _pass_ctx(store),
                        who="Allison", fact=INFERRED, kind="relation", replaces=key)
    assert aimed.result["ok"] is True and "superseded" not in aimed.result, aimed
    same = await _exec(registry, "remember_fact", _pass_ctx(store, "r597-pass-2"),
                       who="Allison", fact=HIS, kind="relation")
    assert same.result["key"] == key
    row = store.get("state", key)["json"]
    assert row["standing"] == pages.TOLD and row.get("status") in (None, ""), row
    assert row["run_id"] == "r597-his", "his row, not rewritten by the pass"

    #: ON HIS RECORD OF HER: his fact in `facts`, the inference beside it
    #: marked as thought, never among the told facts, however often repeated.
    day = store.get("state", key)["json"]["last_seen"][:10]
    record = people.new_faceless("Allison", date=day)
    for _ in range(2):
        people.adopt_tool_facts(store, record, date=day)
    assert [f["text"] for f in record["facts"]] == [HIS], record["facts"]
    thoughts = record[getattr(people, "THOUGHTS_FIELD", "thoughts")]
    assert [t["text"] for t in thoughts] == [INFERRED], thoughts
    assert thoughts[0]["standing"] == pages.THOUGHT


async def test_the_models_view_marks_an_inferred_fact_as_ITS_OWN_THOUGHT(store):
    registry = _registry()
    mine = await _exec(registry, "remember_fact", _pass_ctx(store),
                       who="Allison", fact=INFERRED, kind="relation")
    key = mine.result["key"]
    got = await _exec(registry, "recall_memory", _his_ctx(store, "r597-recall"),
                      query=THOUGHT_QUERY, kind="fact")
    line = got.result["memories"][0]
    assert getattr(memory_tool, "THOUGHT_MARK", "\x00") in line and line.endswith(INFERRED), line
    assert "he told me" not in line
    #: The automatic block of its next pass (the row's own session).
    block = recall(store, "does Allison is his partner", embed=None,
                   session_id=IV_SESSION).block
    assert INFERRED.rstrip(".") in block, block
    assert getattr(memory_tool, "THOUGHT_MARK", "\x00") in block, block
    #: The console's people view: beside his facts, marked as thought.
    day = store.get("state", key)["json"]["last_seen"][:10]
    record = people.new_faceless("Allison", date=day)
    people.adopt_tool_facts(store, record, date=day)
    view = render_people_view({"people": {"allison": record}}, now=0.0)
    assert INFERRED in view and getattr(memory_tool, "THOUGHT_MARK", "\x00") in view, view
