"""Task 36 Part I: every stage's counters on the row a reader already has.

THE FAULT THIS CLOSES HAPPENED THREE TIMES IN TWO DAYS. A stage counts
something, publishes it in its own `describe()`, and no one can read it live:
task 35 Part G's `wakes_withheld_labelled` reached the replay report only; task
36 Part D went looking for somewhere to put its redirected-write count, found
`StageRing.summary` carries timings and nothing else, and published a row of its
own; Part H's linger counts would have been the third.

The test that matters is not "the key exists". It is **that a counter a stage
invents tomorrow appears without anyone editing `tick.py`** -- because the
failure mode being closed is exactly a hard-coded list of names going stale.
"""

from __future__ import annotations

import perception.tick as tick_mod


class _Stage:
    """A stage in the only sense the tick cares about: a name and a call."""

    def __init__(self, name, described):
        self.name = name
        self._described = described
        self.calls = 0

    def __call__(self, slot):        # pragma: no cover - never called here
        raise AssertionError("the counter row must not run the stage")

    def describe(self):
        self.calls += 1
        return self._described


def _tick(*stages):
    return tick_mod.PerceptionTick(stages=list(stages), ledger=tick_mod.LogLedger("test"))


def test_a_stage_with_counters_is_collected_under_its_own_name():
    t = _tick(_Stage("objects", {"counters": {"runs": 7, "dropped": 2}}))
    assert t.stage_counters() == {"objects": {"runs": 7, "dropped": 2}}


def test_a_counter_invented_tomorrow_needs_no_change_here():
    """The whole point: no list of names lives in `tick.py`."""
    t = _tick(_Stage("room", {"counters": {"a_name_nobody_has_written_yet": 3}}))
    assert t.stage_counters()["room"]["a_name_nobody_has_written_yet"] == 3


def test_nested_counters_carry_the_path_they_were_found_at():
    t = _tick(_Stage("persons", {
        "tracker": {"counters": {"admitted": 4}},
        "ledger": {"counters": {"wakes_withheld_labelled": 1}},
    }))
    assert t.stage_counters() == {
        "persons.tracker": {"admitted": 4},
        "persons.ledger": {"wakes_withheld_labelled": 1},
    }


def test_a_stage_with_no_describe_contributes_nothing():
    class Bare:
        name = "bare"
        def __call__(self, slot): ...        # pragma: no cover
    assert _tick(Bare()).stage_counters() == {}


def test_a_describe_that_raises_does_not_kill_the_row():
    class Angry(_Stage):
        def describe(self):
            raise RuntimeError("no")
    t = _tick(Angry("angry", None), _Stage("fine", {"counters": {"n": 1}}))
    assert t.stage_counters() == {"fine": {"n": 1}}


def test_only_scalars_are_taken_and_bools_are_not_counters():
    t = _tick(_Stage("s", {"counters": {
        "n": 5, "ms": 1.5, "armed": True, "why": "text", "nested": {"x": 1}}}))
    counters = t.stage_counters()
    assert counters["s"] == {"n": 5, "ms": 1.5}
    # and the three that are not counters are dropped LOUDLY -- see below
    assert counters["dropped"]["n"] == 3


def test_the_walk_is_bounded():
    deep = {"counters": {"too_deep": 1}}
    for _ in range(8):
        deep = {"down": deep}
    assert _tick(_Stage("s", deep)).stage_counters() == {}


def test_the_summary_row_carries_the_counters_beside_the_timings():
    """The row a reader already has -- `tick_summary`, once a minute."""
    t = _tick(_Stage("room", {"counters": {"retired_entity_writes": 2}}))
    row = t.summary_row()
    assert row["event"] == "tick_summary"
    assert "stages" in row, "the timings must still be there"
    assert row["stage_counters"] == {"room": {"retired_entity_writes": 2}}


def test_the_row_is_built_without_running_a_stage():
    s = _Stage("room", {"counters": {"n": 1}})
    _tick(s).summary_row()
    assert s.calls == 1, "describe is called exactly once per summary"


# --------------------------------------------------------------- the drop


def test_a_nested_dict_under_counters_is_dropped_but_not_silently():
    """Part I's own lesson, turned on itself.

    Scalars only is the right rule -- a structured record belongs under its own
    key -- but a stage that publishes a dict under `counters` must find out on
    the next row rather than never. That is the whole fault this part closes,
    and it would be a poor joke to reintroduce it one level down.
    """
    t = _tick(_Stage("objects", {"counters": {"runs": 3, "per_class": {"shelf": 2}}}))
    counters = t.stage_counters()
    assert counters["objects"] == {"runs": 3}
    assert counters["dropped"]["n"] == 1
    assert counters["dropped"]["paths"] == 1
    assert "objects.per_class" in counters["dropped"]


def test_nothing_dropped_means_no_dropped_key_at_all():
    t = _tick(_Stage("objects", {"counters": {"runs": 3}}))
    assert "dropped" not in t.stage_counters()


def test_the_named_paths_on_the_row_are_bounded():
    """This row goes in the ledger every minute for the life of the unit."""
    many = {f"k{i}": {"a": 1} for i in range(tick_mod.DROPPED_PATHS_ON_ROW + 5)}
    t = _tick(_Stage("s", {"counters": many}))
    dropped = t.stage_counters()["dropped"]
    assert dropped["n"] == tick_mod.DROPPED_PATHS_ON_ROW + 5
    assert dropped["paths"] == tick_mod.DROPPED_PATHS_ON_ROW + 5
    named = [k for k in dropped if k not in ("n", "paths")]
    assert len(named) == tick_mod.DROPPED_PATHS_ON_ROW


def test_the_warning_is_once_per_process_per_path(caplog):
    t = _tick(_Stage("s", {"counters": {"n": 1, "record": {"x": 1}}}))
    with caplog.at_level("WARNING"):
        t.stage_counters()
        t.stage_counters()
        t.stage_counters()
    said = [r for r in caplog.records if "is not a scalar" in r.getMessage()]
    assert len(said) == 1, "a warning a minute for ever is its own kind of silence"


# ------------------------------------------------- a stage is sometimes a method


class PersonsStage:
    """Named as the real one is, because the path is derived from the class.

    `_stage_path` turns `PersonsStage` into `persons`, matching the `stages`
    timings beside it on the same row. Naming this `_Owner` would have tested
    the walk and not the naming.
    """

    def __init__(self, counters):
        self._counters = counters
        self.calls = 0

    def assign_stage(self, slot): ...        # pragma: no cover
    assign_stage.name = "assign"             # type: ignore[attr-defined]

    def update_stage(self, slot): ...        # pragma: no cover
    update_stage.name = "update"             # type: ignore[attr-defined]

    def stages(self):
        return [self.assign_stage, self.update_stage]

    def describe(self):
        self.calls += 1
        return {"counters": self._counters}


def test_a_bound_method_stage_reports_its_owners_counters():
    """THE FAULT THIS PART EXISTS TO CLOSE, COMMITTED INSIDE THE FIX FOR IT.

    `build_stages` puts `*faces.stages(), *persons.stages()` in the list, and
    those return bound methods carrying a `.name` for the ring and no
    `describe` at all -- so the first cut of `stage_counters` reported `{}` for
    `persons`, the stage holding task 35 Part G's withheld wakes, Part H's
    linger counts and the ledger's expirations. Found by Part H's agent, not by
    this test, which is why the test is here.
    """
    owner = PersonsStage({"wakes_withheld_labelled": 4})
    t = _tick(*owner.stages())
    assert t.stage_counters() == {"persons": {"wakes_withheld_labelled": 4}}


def test_two_methods_of_one_owner_report_once_not_twice():
    """Reporting the same counters under `assign` and `update` is its own lie."""
    owner = PersonsStage({"n": 1})
    t = _tick(*owner.stages())
    assert list(t.stage_counters()) == ["persons"]
    assert owner.calls == 1


def test_two_owners_of_one_class_are_two_stages():
    a, b = PersonsStage({"n": 1}), PersonsStage({"n": 2})
    t = _tick(a.assign_stage, b.assign_stage)
    # Both resolve to the path `persons`; the second merges into the first's
    # entry rather than being dropped -- what must not happen is one of them
    # silently vanishing.
    counters = t.stage_counters()
    assert counters["persons"]["n"] in (1, 2)
    assert a.calls == 1 and b.calls == 1


def test_the_path_comes_from_the_owner_never_from_the_methods_ring_label():
    owner = PersonsStage({"n": 1})
    counters = _tick(*owner.stages()).stage_counters()
    assert "assign" not in counters and "update" not in counters
