"""BRIEF 855 (personality.md 3.4; 697c): the open lines minted again while the
repeat check was dead are merged into the first of them.

`tools/repair_855_repeated_lines.py` reads 854's held vectors (`agenda:<key>`
rows of `memory_vectors`, taken only while their words' hash matches), groups
open items at or above `curiosity.LINE_REPEAT_BAR` TRANSITIVELY, keeps the
oldest and merges the rest into it by the items' own route (`merged_into`,
their grounds and details carried, nothing deleted), one ledger row.

* three wordings, the first and third under the bar to each other but joined
  through the second, merge to one item carrying all three grounds;
* a pair at 0.86 is untouched;
* a second run merges nothing.

Every instant derives from the test's own clock read (`time.time()`); no day
is derived. A real `Store` under tmp_path. RED on c826e6b95: the tool did not
exist.
"""

from __future__ import annotations

import importlib.util
import math
import pathlib
import time

import pytest
from brain.store import Store
from mind.common import iso

from mind import curiosity

REPO = pathlib.Path(__file__).resolve().parents[2]
WRITER = "test-855"
ROCKET = ("What is the rocket on the shelf for?",
          "Is the rocket on the shelf a model you're building, or just for display?",
          "Is that model rocket on the shelf still for display?")
PAIR = ("Which Spire boss beat you last?", "Did the Spire run end on the second act?")


def _tool():
    path = REPO / "tools" / "repair_855_repeated_lines.py"
    spec = importlib.util.spec_from_file_location("repair_855_repeated_lines", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-855.db") as handle:
        yield handle


def _on(axis: int, degrees: float) -> list[float]:
    """A unit vector in the plane of dims `axis`, `axis + 1`."""
    out = [0.0] * 384
    out[axis] = math.cos(math.radians(degrees))
    out[axis + 1] = math.sin(math.radians(degrees))
    return out


def _item(store, key: str, line: str, vector: list[float], *, since: float,
          beat: str) -> None:
    from brain.context.warm_memory import _blob, _unit, text_hash
    from brain.mind_loop import line_repeat

    store.set("state", key, {"json": {
        "question": line, "status": "open", "origin": "loom", "kind": "loom",
        "first_seen": iso(since), "beat_ids": [beat],
        "details": [{"text": f"grounded on {beat}", "ts": since}]}}, writer=WRITER)
    store.set("memory_vectors", line_repeat.vector_key(key),
              {"text_hash": text_hash(line), "vector": _blob(_unit(vector))}, writer=WRITER)


def _seed(store) -> tuple[list[str], list[str], float]:
    now = time.time()
    rockets = [f"curiosity.loom-rocket-{i}" for i in range(3)]
    #: 0 deg, 18 deg, 36 deg: cos 0.951 between neighbours, 0.809 end to end --
    #: one group only by its middle wording.
    for i, (key, line) in enumerate(zip(rockets, ROCKET, strict=True)):
        _item(store, key, line, _on(0, 18.0 * i), since=now - 3600 * (3 - i), beat=f"t{100 + i}")
    pair = ["curiosity.loom-spire-0", "curiosity.loom-spire-1"]
    at = math.degrees(math.acos(0.86))
    for i, (key, line) in enumerate(zip(pair, PAIR, strict=True)):
        _item(store, key, line, _on(4, at * i), since=now - 600 * (2 - i), beat=f"t{200 + i}")
    return rockets, pair, now


def test_three_wordings_merge_to_one_with_all_three_grounds(store):
    tool = _tool()
    rockets, pair, now = _seed(store)
    dry = tool.plan(store)
    assert dry["count"] == 2 and len(dry["groups"]) == 1, tool.words(dry)
    group = dry["groups"][0]
    assert group["kept"]["key"] == rockets[0]  # the oldest
    assert {m["key"] for m in group["merged"]} == set(rockets[1:])
    assert min(m["cosine"] for m in group["merged"]) < curiosity.LINE_REPEAT_BAR
    assert "rocket" in tool.words(dry)
    out = tool.apply(store, expect=2, dry=dry, now=now)
    assert out["written"] and out["merged"] == 2
    kept = store.get("state", rockets[0])["json"]
    assert kept["beat_ids"] == ["t100", "t101", "t102"]
    assert len(kept["details"]) == 3 and sorted(kept["merged"]) == sorted(rockets[1:])
    for key in rockets[1:]:
        row = store.get("state", key)["json"]
        assert row["merged_into"] == rockets[0] and row["status"] == "open"  # nothing deleted
    events = [r for r in store.query("ledger", {"source": "route"})
              if (r.get("json") or {}).get("event") == tool.EVENT]
    assert len(events) == 1


def test_a_pair_at_086_is_untouched(store):
    tool = _tool()
    _rockets, pair, now = _seed(store)
    tool.apply(store, expect=2, now=now)
    for key in pair:
        assert not store.get("state", key)["json"].get("merged_into")
    assert all(pair[0] != g["kept"]["key"] for g in tool.plan(store)["groups"])


def test_the_second_run_merges_nothing(store):
    tool = _tool()
    _rockets, _pair, now = _seed(store)
    tool.apply(store, expect=2, now=now)
    again = tool.plan(store)
    assert again["count"] == 0 and again["groups"] == []
    out = tool.apply(store, expect=0, now=now + 60)
    assert out["written"] is False and out["merged"] == 0
    with pytest.raises(SystemExit):
        tool.apply(store, expect=2, now=now + 60)


def test_an_item_left_out_is_not_merged(store):
    tool = _tool()
    rockets, _pair, _now = _seed(store)
    dry = tool.plan(store, leave=(rockets[1],))
    #: without its middle wording the first and third are under the bar.
    assert dry["count"] == 0 and dry["left_out"] == [rockets[1]]


def test_two_questions_under_one_head_are_not_a_group(store):
    """854b's rule: "About <topic>: " lines at the bar whole but not as
    questions are no group; with no held question vector, not judged."""
    from brain.context.warm_memory import _blob, _unit, text_hash
    from brain.mind_loop import line_repeat

    tool = _tool()
    now = time.time()
    lines = ("About Mussolini's Racial Laws: Which clauses does the decree include?",
             "About Mussolini's Racial Laws: What was its legal status after 1944?")
    for i, line in enumerate(lines):
        key = f"curiosity.about-laws-{i}"
        _item(store, key, line, _on(8, 10.0 * i), since=now - 60 * (2 - i), beat=f"t{300 + i}")
        store.set("memory_vectors", line_repeat.vector_key(key + "#question"),
                  {"text_hash": text_hash(curiosity.question_of(line)),
                   "vector": _blob(_unit(_on(12, 60.0 * i)))}, writer=WRITER)
    dry = tool.plan(store)
    assert dry["count"] == 0 and dry["held"] == 2, tool.words(dry)
    store.delete_if("memory_vectors", {
        line_repeat.vector_key("curiosity.about-laws-1#question"): {}})
    assert tool.plan(store)["unheld"] == 1
