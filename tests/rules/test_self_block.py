"""Task 14 Part B: the Self block, line by line.

`docs/rules/mind-inner-voice.md` section 6 is the specification: fourteen
numbered line kinds, each with the condition it is emitted under, the row it
reads and its caps. One test per line kind, named for the line, plus the two
rules that hold the whole block together -- the order is a priority order and
the budget drops from its end (`tests/rules/test_context.py` owns the budget
half), and every key a line reads is in the read set `LiveBlockSource` fetches.

The rows here are the shapes task 14 Part A's engines actually write
(`mind/src/mind/{mood,soma,taste,route}.py`), not invented ones: `mind.mood`
carries `mood_line` and `stance.line`, `mind.soma` carries `vitals[name].line`
and `updated`, `mind.taste` carries the two precomputed lines of rule 120, and
`mind.route_intents_durable` carries rule 147's list.

The clock is fixed and *outside* quiet hours, because §6 line 13 is gated
"not quiet"; `test_the_intent_line_is_withheld_in_quiet_hours` uses the other
side of the same clock.
"""

from __future__ import annotations

import datetime
from typing import Any

from brain.context.blocks import SELF_HEADER, SELF_LINES, render_self
from brain.context.self_block import (
    LINES,
    REST_FRESH_S,
    SOMA_FRESH_S,
    VITALS,
    compose,
)

#: 2026-09-05 13:26 in America/Vancouver: a fixed clock, and not quiet hours
#: (rule 106's default window is 23..08).
NOW = 1_788_640_000.0
#: The same day at 02:20 local, which is inside the window.
NIGHT = 1_788_600_000.0


def _iso(now: float, ago_s: float = 0.0) -> str:
    return (datetime.datetime.fromtimestamp(now - ago_s, datetime.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


# -- the rows Part A's engines write ---------------------------------------
def mood_row(**over: Any) -> dict[str, Any]:
    """`mind.mood` as `mood.tick` writes it (`mind/src/mind/mood.py:1241`)."""
    row = {
        "ts": NOW, "valence": 0.22, "arousal": 0.41,
        "label": "content", "energy": "moderate", "lean": ["happy"],
        "mood_line": "Mood: content, energy moderate (leaning happy)",
        "stance": {
            "vector": {"readiness": 0.31, "approach": 0.4, "warmth": 0.7, "talk": 0.62},
            "bands": {"readiness": "neutral", "warmth": "high"},
            "line": "lean in a little; be warm",
        },
        "drives": {"social": 0.72, "restless": 0.31, "competence": 0.44},
        "updated_at": NOW,
    }
    row.update(over)
    return row


def soma_row(*, age_s: float = 60.0, degraded: tuple[str, ...] = ("disk",)) -> dict[str, Any]:
    """`mind.soma` as `soma.tick` writes it: one entry per vital, `line`
    non-null exactly when that vital is degraded (rule 94)."""
    text = {
        "sight": "I haven't been able to see for about half an hour.",
        "disk": "The disk is filling up; about 20 GB left.",
        "mind": "One of my engines has been unreachable for a few minutes.",
    }
    vitals = {
        name: {"status": "degraded" if name in degraded else "ok",
               "line": text.get(name, f"{name} is degraded.") if name in degraded else None}
        for name in VITALS
    }
    return {"version": 3, "vitals": vitals, "updated": NOW - age_s,
            "line": next((v["line"] for v in vitals.values() if v["line"]), None)}


def taste_row() -> dict[str, Any]:
    """`mind.taste`'s two precomputed self-block lines (rule 120)."""
    return {
        "line": "Taste: you're drawn to Steve Reich, long walks · you're cool on small talk",
        "concept_line": "Kinds of moments you've come to feel — drawn to: quiet mornings",
        "targets": {},
    }


def need_row(**over: Any) -> dict[str, Any]:
    """`mind.need_lane` as Part C's lane election writes it
    (`brain/mind_loop/residents.py:394-408`): `bands` is one entry per lane,
    `high` / `moderate` / `low`."""
    row: dict[str, Any] = {
        "ts": NOW, "lane": "connection", "why": "elected", "lane_since": NOW - 600,
        "levels": {"connection": 0.81, "stimulation": 0.42, "growth": 0.10},
        "discounted": {"connection": 0.81, "stimulation": 0.42, "growth": 0.10},
        "bands": {"connection": "high", "stimulation": "moderate", "growth": "low"},
        "acted_at": {}, "routed": True,
    }
    row.update(over)
    return row


def durable_row() -> dict[str, Any]:
    """`mind.route_intents_durable` (rule 147, cap 30)."""
    return {"intents": [
        {"ts": NOW - 7200, "date": "2026-09-05", "speaker": "Ryan",
         "text": "I'll swap the disk tomorrow", "intent": "swap the disk",
         "when_hint": "tomorrow", "status": "open"},
        {"ts": NOW - 600, "date": "2026-09-05", "speaker": "Ryan",
         "text": "I'll look at the logs", "intent": "look at the logs",
         "when_hint": "", "status": "open"},
    ]}


def rest_row(*, age_s: float = 20.0, **over: Any) -> dict[str, Any]:
    """`state.rest` as `brain.turn.gates` writes it (its sole writer)."""
    row = {"w": 0.9, "resting": False, "depth": 0.0, "ts": _iso(NOW, age_s),
           "reason": "interaction"}
    row.update(over)
    return row


def fixture_rows() -> dict[str, Any]:
    """The `state.self.*` rows as gx10-1's live store actually held them on
    2026-09-23: writer `bench.11.partD.fixture`, `updated_at`
    2026-09-06T20:44:06Z, seventeen days untouched.

    Verbatim from the store, because the point of the test below is that this
    exact text was in front of the model on every turn and came back out of
    its mouth as fact.
    """
    return {
        "self.mood": "Settled and a little curious; the afternoon has been quiet.",
        "self.stance": "listening, not filling the silence",
        "self.needs": "nothing urgent; the left front knee servo is running warm",
        "self.soma": {"ts": _iso(NOW, 60),
                      "text": "nominal; knee servo 47 C, battery 78 %"},
        "self.overheard": ["something about the kitchen light again",
                           "a delivery at the door around two"],
        "self.taste": "Still turning over the Reich record from last night.",
        "self.concept": "Thinking about how a room sounds different when it is empty.",
        "self.lately": "three days of short conversations, mostly about the house",
        "self.realign": {"ts": _iso(NOW, 2 * 86_400),
                         "text": "answer shorter; the long replies are landing as lectures"},
        "self.goal": "whether the kitchen light thing was ever actually resolved",
        "self.intent": "ask about the delivery when there is a gap",
        "self.with_you": "Ryan, about 20 minutes",
    }


def mind_rows() -> dict[str, Any]:
    """Every row the block reads, populated the way the engines write them."""
    return {
        "mind.mood": mood_row(),
        "mind.need_lane": need_row(),
        "mind.soma": soma_row(),
        "rest": rest_row(resting=True, w=0.1, depth=0.62),
        "mind.standing.taste": taste_row(),  # BRIEF 943 (d): the standing row
        "mind.route_intents_durable": durable_row(),
    }


def lines(rows: dict[str, Any], *, now: float = NOW, **kw: Any) -> list[str]:
    return compose(rows, now=now, **kw)


# -- the block ---------------------------------------------------------------
def test_the_order_is_section_sixes_order():
    """§6's order, then task 12 Part D's integration lines.

    Line 12 (the question) has no source in this slice. Lines 6, 9, 10 and 14
    were removed by TASK 77 PART B -- a `self.*` bench fixture row was their
    only source -- so nine of the fourteen kinds render here.

    **LINE 11 CAME BACK IN TASK 324 with the writer 77 Part B said it would
    need** (`mind/goals.py`'s `goal_line`). It is in the ORDER list below in
    §6's own position, between the concept line and `Holding an intent:`, and
    it renders NOTHING here because `mind_rows()` carries no goals row -- which
    is the same property the briefing line is asserted for two statements down,
    and the reason the nine rendered lines are unchanged by its arrival.
    """
    rows = mind_rows()
    rows["integration.roon"] = {"name": "roon", "reachable": False,
                                "line": "Music control is unavailable."}
    got = lines(rows)
    assert got == [
        "Mood: content, energy moderate (leaning happy)",              # 1
        "Stance: lean in a little; be warm",                           # 2
        "Needs: connection",                                           # 3
        "Body: The disk is filling up; about 20 GB left."
        " — worth mentioning if it feels honest to.",                  # 4
        "Rest: dozing.",                                               # 5
        "Taste: you're drawn to Steve Reich, long walks"
        " · you're cool on small talk",                                # 7
        "Kinds of moments you've come to feel — drawn to: quiet mornings",  # 8
        "Holding an intent: Ryan said they'd swap the disk (tomorrow)"
        " — gently follow up if the moment fits.",                     # 13
        "Music control is unavailable.",                               # task 12 D
    ]
    #: §6's eight, THEN task 170's briefing line. Not a §6 line and not an
    #: integration line: its sentence is keyed on `state.briefing.summary`,
    #: the summarise job's own row, and it sits last so `_cap_lines` -- which
    #: drops from the end -- gives it up before any of §6's.
    #: TASK 355: the `Just now` line, third -- after the mood and stance and
    #: ahead of §6 line 3, because the order is a priority order and this line
    #: is about the act his next words are answering. It renders nothing here
    #: (`mind_rows()` carries no `social.last_bid` row), which is why the
    #: rendered lines above are unchanged by its arrival.
    #: BRIEF 370: `Today you finished:` right after it, for the same priority
    #: reason; it renders nothing here (no `satisfaction` on the mood row).
    #: BRIEF 392: the `Seen:` line, after line 13 and above the briefing; it
    #: renders nothing here (no `mind.people` or `room_now` row).
    #: BRIEF 449: `Questions settled`, after the goal line (11) and before
    #: line 13; it renders nothing here (no `mind.curiosity` row).
    #: BRIEF 456: `Overnight:`, after the Seen line and above the briefing; it
    #: renders nothing here (no `mind.correspond` row).
    assert [spec.section for spec in LINES] == [
        "§6 line 1", "§6 line 2", "task 355", "brief 678", "brief 370",
        *(f"§6 line {n}" for n in (3, 4, 5, 7, 8, 11)),
        #: BRIEF 450: the `Interests:` line, after the goal line; it renders
        #: nothing here (no `mind.interests` row).
        "brief 450", "brief 449",
        #: BRIEF 713: the belief line, after `Questions settled`; it renders
        #: nothing here (no `mind.belief` row).
        "brief 713", "§6 line 13",
        "brief 392", "brief 456", "task 170 step 2",
    ]
    assert "social.last_bid" not in rows
    assert not any(line.startswith("Just now") for line in got)
    #: TASK 324: and it renders nothing without its row, for the briefing
    #: line's reason.
    assert "mind.goals" not in rows
    assert not any("Working toward" in line for line in got)
    #: It renders NOTHING without its row, which is why the eight lines above
    #: are unchanged by its arrival (`mind_rows()` carries no briefing row).
    assert "briefing.summary" not in rows
    assert not any("Briefing" in line for line in got)


def test_every_key_a_line_reads_is_in_the_read_set():
    """`LiveBlockSource.self_block` reads exactly the keys `SELF_LINES` names,
    so a line that reads a key the tuple does not name would be a line that is
    never emitted on the robot and always emitted in a test."""
    #: BRIEF 392: `SELF_EXTRA_KEYS` is read beside it by the same two readers.
    from brain.context.blocks import SELF_EXTRA_KEYS

    read_set = {key for key, _ in SELF_LINES} | set(SELF_EXTRA_KEYS)
    for spec in LINES:
        for key in spec.keys:
            assert key in read_set, f"{spec.name} reads {key}, which SELF_LINES does not name"


def test_a_block_with_no_rows_is_empty_and_one_row_is_one_line():
    assert compose({}, now=NOW) == []
    assert render_self({}, now=NOW) == ""
    one = mood_row(mood_line="Quiet.", stance={"vector": {}, "bands": {}, "line": ""})
    assert render_self({"mind.mood": one},
                       now=NOW, budget=None) == SELF_HEADER + "\nQuiet."


def test_the_bench_fixture_rows_render_nothing_at_all():
    """TASK 77 PART B, and the fault this task exists for.

    Ryan, 2026-09-23: "the robot consistently complains that its functions are
    down"; separately, that it keeps bringing up a kitchen light and a two
    o'clock delivery. Every `state.self.*` row in gx10-1's live store is
    written by `bench.11.partD.fixture` and has not been touched since
    2026-09-06T20:44:06Z, and the Self block was rendering them as live
    self-knowledge on every turn -- so the robot told him about a knee servo
    running warm, a Reich record and a delivery at the door, none of which had
    ever happened to it.

    Ryan's rule: nothing about its own state reaches the model that the brain
    has not verified this turn or in a bounded time before it. A row with no
    writer can never satisfy that, so it is not read and not rendered. The
    whole fixture set, handed straight in, must produce an empty block.
    """
    assert compose(fixture_rows(), now=NOW) == []
    assert render_self(fixture_rows(), now=NOW) == ""
    # and the read set `LiveBlockSource.self_block` fetches names none of them
    assert not [key for key, _ in SELF_LINES if key.startswith("self.")]


def test_a_row_that_cannot_be_rendered_costs_one_line_not_the_block():
    """One engine's bad row must not take the self with it."""

    class Hostile(dict):
        def get(self, *a: Any, **k: Any) -> Any:  # noqa: ANN401
            raise RuntimeError("boom")

    rows = mind_rows()
    rows["mind.mood"] = Hostile()
    got = lines(rows)
    assert not any(line.startswith("Mood:") or line.startswith("Stance:") for line in got)
    assert "Rest: dozing." in got and len(got) >= 5


# -- line 1, the mood line ---------------------------------------------------
def test_the_mood_line_comes_from_the_mind_row_then_the_placeholder():
    """§6 line 1, source `mood.json.mood_line` -- rule 70's line, which
    `mind.mood.tick` writes ready to print."""
    assert lines({"mind.mood": mood_row()})[0] == "Mood: content, energy moderate (leaning happy)"
    # no row, and an empty line on the row, are both simply no line
    assert lines({}) == []
    assert lines({"mind.mood": mood_row(mood_line="")}) == \
        ["Stance: lean in a little; be warm"]


# -- line 2, Stance ----------------------------------------------------------
def test_the_stance_line_is_the_vectors_own_line_when_it_is_non_empty():
    """§6 line 2, `Stance: <line>`, "non-empty" -- rule 64's imperative."""
    assert lines({"mind.mood": mood_row()})[1] == "Stance: lean in a little; be warm"
    quiet = mood_row(stance={"vector": {}, "bands": {}, "line": ""})
    assert lines({"mind.mood": quiet}) == ["Mood: content, energy moderate (leaning happy)"]


# -- line 3, Needs -----------------------------------------------------------
def test_needs_is_every_high_band_else_the_first_moderate():
    """§6 line 3: "any band `high` (all of them) else the first `moderate`",
    from `need_bands` {lane: none|moderate|high}. The lane order is
    `drives.LANE_OF_DRIVE`'s: connection, stimulation, growth."""
    two_high = need_row(bands={"growth": "high", "connection": "high",
                               "stimulation": "moderate"})
    assert lines({"mind.need_lane": two_high}) == ["Needs: connection · growth"]
    moderate = need_row(bands={"growth": "moderate", "stimulation": "moderate",
                               "connection": "low"})
    assert lines({"mind.need_lane": moderate}) == ["Needs: stimulation"]
    assert lines({"mind.need_lane": need_row(bands={"growth": "low"})}) == []


def test_the_need_lane_line_is_absent_until_part_c_writes_the_row():
    """The brief: "read its rules key ... and read the row if present, else
    omit the line". Part C owns the election (§1.2, "Need lane / bands /
    routed ... every spin, above the presence gate"); until it runs there is no
    `need_bands` and the line is simply not there."""
    assert lines({"mind.route": {"pressure": {"social": 0.4}}}) == []
    assert lines({}) == []
    # the rules document's own field name on the route row is read too, after
    # Part C's row, so the line does not depend on which row carries it
    assert lines({"mind.route": {"need_bands": {"connection": "high"}}}) == \
        ["Needs: connection"]
    both = {"mind.need_lane": need_row(), "mind.route": {"need_bands": {"growth": "high"}}}
    assert lines(both) == ["Needs: connection"]


# -- line 4, Body ------------------------------------------------------------
def test_body_walks_the_five_vitals_in_order_and_only_the_degraded_ones():
    """§6 line 4: ">= 1 vital `degraded`; order sight, room-sense, mind,
    memory-pressure, disk" -- and rule 94, a vital carries a `line` exactly
    when it is degraded, so a healthy body says nothing at all."""
    row = soma_row(degraded=("disk", "sight", "mind"))
    text = lines({"mind.soma": row})[0]
    assert text.startswith("Body: I haven't been able to see")   # sight first
    assert text.index("engines has been unreachable") < text.index("disk is filling")
    assert text.endswith(" — worth mentioning if it feels honest to.")
    assert lines({"mind.soma": soma_row(degraded=())}) == []


def test_body_is_withheld_by_the_stale_soma_rule_and_by_the_knob():
    """§6 line 4: "knob `soma_enabled`, `soma.json` fresh <= 1500 s". The
    reason is the 06-23 scar: never speak a stale `degraded` through a dead
    soma-tick. `mind.soma` stamps `updated`, not `ts`."""
    assert lines({"mind.soma": soma_row(age_s=SOMA_FRESH_S - 60)}) != []
    assert lines({"mind.soma": soma_row(age_s=SOMA_FRESH_S + 60)}) == []
    assert lines({"mind.soma": soma_row()}, soma_enabled=False) == []
    assert lines({"mind.soma": {"vitals": {"disk": {"line": "full."}}}}) == []  # no stamp


# -- line 5, Rest ------------------------------------------------------------
def test_rest_has_the_three_bands_and_the_groggy_window():
    """§6 line 5: "groggy wording for 90 s after `woke_from_rest_at`; then
    dozing / heavy-lidded (depth >= 0.5) / a little drowsy (depth > 0)"."""
    assert lines({"rest": rest_row(resting=True, depth=0.9)}) == ["Rest: dozing."]
    assert lines({"rest": rest_row(depth=0.5)}) == ["Rest: heavy-lidded."]
    assert lines({"rest": rest_row(depth=0.49)}) == ["Rest: a little drowsy."]
    assert lines({"rest": rest_row(depth=0.0)}) == []          # awake says nothing
    groggy = rest_row(depth=0.0, woke_from_rest_at=NOW - 30)
    assert lines({"rest": groggy}) == ["Rest: just up from a doze, still a little groggy."]
    assert lines({"rest": rest_row(depth=0.0, woke_from_rest_at=NOW - 300)}) == []


def test_rest_is_withheld_when_the_row_is_stale_or_the_gate_is_off():
    """§6 line 5: "`rest.json` enabled and fresh <= 90 s"."""
    assert lines({"rest": rest_row(age_s=REST_FRESH_S - 5, resting=True)}) == ["Rest: dozing."]
    assert lines({"rest": rest_row(age_s=REST_FRESH_S + 5, resting=True)}) == []
    assert lines({"rest": rest_row(resting=True, enabled=False)}) == []
    assert lines({"rest": rest_row(resting=True, ts=None)}) == []


# -- lines 7 and 8, taste and concept ----------------------------------------
def test_the_taste_and_concept_lines_are_rule_120s_two_precomputed_lines():
    """§6 lines 7 and 8, both bare and both "non-empty". `mind.taste` writes
    them on every save, so the block never recomputes taste."""
    #: BRIEF 943 (d): read by the tastes' standing row, never the whole one.
    got = lines({"mind.standing.taste": taste_row()})
    assert got == [taste_row()["line"], taste_row()["concept_line"]]
    assert lines({"mind.standing.taste": {"line": "", "concept_line": ""}}) == []
    assert lines({}) == []


# -- line 13, Holding an intent ----------------------------------------------
def test_the_intent_line_is_the_oldest_open_durable_intent():
    """§6 line 13, from `iv_intents_durable.json` -- `mind.route_intents_durable`
    in the store (rule 147). One line, the oldest `open` one, `<what[:90]>`."""
    assert lines({"mind.route_intents_durable": durable_row()}) == [
        "Holding an intent: Ryan said they'd swap the disk (tomorrow)"
        " — gently follow up if the moment fits."]
    closed = {"intents": [dict(i, status="done") for i in durable_row()["intents"]]}
    assert lines({"mind.route_intents_durable": closed}) == []
    long = {"intents": [{"ts": NOW, "speaker": "Ryan", "intent": "y" * 200,
                         "when_hint": "", "status": "open"}]}
    text = lines({"mind.route_intents_durable": long})[0]
    assert "y" * 90 in text and "y" * 91 not in text
    assert lines({}) == []


def test_the_intent_line_is_withheld_in_quiet_hours():
    """§6 line 13 is emitted "not quiet"; rule 106's canonical window is
    23..08, wrap-aware ("some used the wrap-only form ... silently zeroed the
    social/restless drives", 2026-06-22)."""
    rows = {"mind.route_intents_durable": durable_row()}
    assert lines(rows, now=NIGHT) == []
    assert lines(rows) != []


# -- after §6: task 12 Part D ------------------------------------------------
def test_the_integration_lines_come_last_and_only_when_unreachable():
    """Task 12 Part D, unchanged by this task: `SELF_LINES`'s three names in
    their order, then any other `integration.*` key, sorted."""
    rows = mind_rows()
    rows |= {
        "integration.roon": {"name": "roon", "reachable": False, "line": "roon is down."},
        "integration.home_assistant": {"name": "home_assistant", "reachable": True,
                                       "line": "unused"},
        "integration.thermostat": {"name": "thermostat", "reachable": False,
                                   "line": "The thermostat is unavailable."},
    }
    got = lines(rows)
    assert got[-2:] == ["roon is down.", "The thermostat is unavailable."]
    assert "unused" not in got
    assert lines({"integration.roon": {"name": "roon"}}) == []      # never probed
