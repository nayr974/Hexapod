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
    OVERHEARD_CHARS,
    OVERHEARD_MAX,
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


def placeholder_rows() -> dict[str, Any]:
    """The `self.*` rows task 11 shipped, which nothing writes yet. They are
    what the block degrades to on a store with no `mind.*` rows in it."""
    return {
        "self.mood": "Settled, a little curious.",
        "self.stance": "listening",
        "self.needs": "nothing urgent",
        "self.soma": {"ts": _iso(NOW, 60), "text": "nominal"},
        "rest": rest_row(resting=True, w=0.1, depth=0.8),
        "self.overheard": ["the kitchen light again", "a delivery at two"],
        "self.taste": "Still on the Reich record.",
        "self.concept": "How a room sounds when it is empty.",
        "self.lately": "three days of short conversations",
        "self.realign": {"ts": _iso(NOW, 2 * 86_400), "text": "answer shorter"},
        "self.goal": "You've been wondering whether the light thing was resolved.",
        "self.intent": "ask about the delivery",
        "self.with_you": "Ryan, 20 minutes",
    }


def mind_rows() -> dict[str, Any]:
    """Every row the block reads, populated the way the engines write them."""
    return {
        "mind.mood": mood_row(),
        "mind.need_lane": need_row(),
        "mind.soma": soma_row(),
        "rest": rest_row(resting=True, w=0.1, depth=0.62),
        "self.overheard": [
            {"ts": NOW - 30, "speaker": "Ryan", "text": "the kitchen light again"},
            {"ts": NOW - 12, "speaker": "unknown", "text": "a delivery at two"},
        ],
        "mind.taste": taste_row(),
        "self.lately": "three days of short conversations",
        "self.realign": {"ts": _iso(NOW, 2 * 86_400), "text": "answer shorter"},
        "self.goal": "You've been wondering whether the light thing was resolved.",
        "mind.route_intents_durable": durable_row(),
        "self.with_you": "Ryan, 20 minutes",
    }


def lines(rows: dict[str, Any], *, now: float = NOW, **kw: Any) -> list[str]:
    return compose(rows, now=now, **kw)


# -- the block ---------------------------------------------------------------
def test_the_order_is_section_sixes_order():
    """§6's table, rows 1-14 in order, then task 12 Part D's integration lines.

    Line 12 (the question) has no source in this slice and line 11's reach-out
    suffix has no gate; both are Part C's and task 15's, so twelve of the
    fourteen kinds render here.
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
        'Overheard nearby (not addressed to you): "the kitchen light again"'
        ' · "a delivery at two"',                                      # 6
        "Taste: you're drawn to Steve Reich, long walks"
        " · you're cool on small talk",                                # 7
        "Kinds of moments you've come to feel — drawn to: quiet mornings",  # 8
        "Lately: three days of short conversations",                   # 9
        "Realign: answer shorter",                                     # 10
        "You've been wondering whether the light thing was resolved.",  # 11
        "Holding an intent: Ryan said they'd swap the disk (tomorrow)"
        " — gently follow up if the moment fits.",                     # 13
        "With you: Ryan, 20 minutes",                                  # 14
        "Music control is unavailable.",                               # task 12 D
    ]
    assert [spec.section for spec in LINES] == [
        f"§6 line {n}" for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 14)
    ]


def test_every_key_a_line_reads_is_in_the_read_set():
    """`LiveBlockSource.self_block` reads exactly the keys `SELF_LINES` names,
    so a line that reads a key the tuple does not name would be a line that is
    never emitted on the robot and always emitted in a test."""
    read_set = {key for key, _ in SELF_LINES}
    for spec in LINES:
        for key in spec.keys:
            assert key in read_set, f"{spec.name} reads {key}, which SELF_LINES does not name"


def test_a_block_with_no_rows_is_empty_and_one_row_is_one_line():
    assert compose({}, now=NOW) == []
    assert render_self({}, now=NOW) == ""
    assert render_self({"self.mood": "Quiet."}, now=NOW, budget=None) == \
        SELF_HEADER + "\nQuiet."


def test_no_mind_rows_degrades_to_the_placeholder_block():
    """The brief's condition: "keep behaviour identical when no mind rows exist
    yet: the block must degrade to today's content". Every `self.*` row task 11
    shipped still produces its line, in the same order, with no `mind.*` row in
    the store at all."""
    got = lines(placeholder_rows())
    assert got == [
        "Settled, a little curious.",
        "Stance: listening",
        "Needs: nothing urgent",
        "Body: nominal — worth mentioning if it feels honest to.",
        "Rest: dozing.",
        'Overheard nearby (not addressed to you): "the kitchen light again"'
        ' · "a delivery at two"',
        "Still on the Reich record.",
        "How a room sounds when it is empty.",
        "Lately: three days of short conversations",
        "Realign: answer shorter",
        "You've been wondering whether the light thing was resolved.",
        "Holding an intent: ask about the delivery",
        "With you: Ryan, 20 minutes",
    ]


def test_a_row_that_cannot_be_rendered_costs_one_line_not_the_block():
    """One engine's bad row must not take the self with it."""

    class Hostile(dict):
        def get(self, *a: Any, **k: Any) -> Any:  # noqa: ANN401
            raise RuntimeError("boom")

    rows = mind_rows()
    rows["mind.mood"] = Hostile()
    got = lines(rows)
    assert not any(line.startswith("Mood:") or line.startswith("Stance:") for line in got)
    assert "Rest: dozing." in got and len(got) >= 9


# -- line 1, the mood line ---------------------------------------------------
def test_the_mood_line_comes_from_the_mind_row_then_the_placeholder():
    """§6 line 1, source `mood.json.mood_line` -- rule 70's line, which
    `mind.mood.tick` writes ready to print."""
    assert lines({"mind.mood": mood_row()})[0] == "Mood: content, energy moderate (leaning happy)"
    assert lines({"self.mood": "Quiet."}) == ["Quiet."]
    # the mind row wins, and an empty one falls through rather than blanking
    both = {"mind.mood": mood_row(mood_line=""), "self.mood": "Quiet."}
    assert lines(both)[0] == "Quiet."


# -- line 2, Stance ----------------------------------------------------------
def test_the_stance_line_is_the_vectors_own_line_when_it_is_non_empty():
    """§6 line 2, `Stance: <line>`, "non-empty" -- rule 64's imperative."""
    assert lines({"mind.mood": mood_row()})[1] == "Stance: lean in a little; be warm"
    quiet = mood_row(stance={"vector": {}, "bands": {}, "line": ""})
    assert lines({"mind.mood": quiet}) == ["Mood: content, energy moderate (leaning happy)"]
    assert lines({"self.stance": "listening"}) == ["Stance: listening"]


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
    # the placeholder still renders when no lane row exists
    assert lines({"self.needs": "nothing urgent"}) == ["Needs: nothing urgent"]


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


# -- line 6, Overheard -------------------------------------------------------
def test_overheard_says_it_was_not_addressed_to_you_and_keeps_the_last_three():
    """§6 line 6: `Overheard nearby (not addressed to you): "..." · "..."`,
    "last 3 x 60 chars", entries <= 90 s. The prefix is the line's point: the
    floor gate let these through *without* a reply."""
    ring = [{"ts": NOW - 10, "text": f"line {i}"} for i in range(5)]
    text = lines({"self.overheard": ring})[0]
    assert text.startswith("Overheard nearby (not addressed to you): ")
    assert text.count(" · ") == OVERHEARD_MAX - 1 and "line 4" in text and "line 1" not in text
    long = [{"ts": NOW - 10, "text": "x" * 200}]
    assert lines({"self.overheard": long})[0].count("x") == OVERHEARD_CHARS
    stale = [{"ts": NOW - 600, "text": "old"}, {"ts": NOW - 10, "text": "new"}]
    assert lines({"self.overheard": stale}) == [
        'Overheard nearby (not addressed to you): "new"']
    assert lines({"self.overheard": []}) == []


# -- lines 7 and 8, taste and concept ----------------------------------------
def test_the_taste_and_concept_lines_are_rule_120s_two_precomputed_lines():
    """§6 lines 7 and 8, both bare and both "non-empty". `mind.taste` writes
    them on every save, so the block never recomputes taste."""
    got = lines({"mind.taste": taste_row()})
    assert got == [taste_row()["line"], taste_row()["concept_line"]]
    assert lines({"mind.taste": {"line": "", "concept_line": ""}}) == []
    assert lines({"self.taste": "a", "self.concept": "b"}) == ["a", "b"]


# -- lines 9, 10, 11 ---------------------------------------------------------
def test_lately_realign_and_the_goal_line():
    """§6 line 9 `Lately:`, line 10 `Realign:` (<= 10 days), line 11 the goal
    line bare -- §6 gives it no label, only an optional reach-out suffix that
    needs a gate this slice does not have."""
    rows = {"self.lately": "three quiet days",
            "self.realign": {"ts": _iso(NOW, 9 * 86_400), "text": "answer shorter"},
            "self.goal": "You've been wondering about the light."}
    assert lines(rows) == ["Lately: three quiet days", "Realign: answer shorter",
                           "You've been wondering about the light."]
    rows["self.realign"] = {"ts": _iso(NOW, 11 * 86_400), "text": "answer shorter"}
    assert "Realign: answer shorter" not in lines(rows)
    rows["self.realign"] = {"text": "answer shorter"}          # no stamp is not fresh
    assert "Realign: answer shorter" not in lines(rows)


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
    assert lines({"self.intent": "ask about the delivery"}) == [
        "Holding an intent: ask about the delivery"]


def test_the_intent_line_is_withheld_in_quiet_hours():
    """§6 line 13 is emitted "not quiet"; rule 106's canonical window is
    23..08, wrap-aware ("some used the wrap-only form ... silently zeroed the
    social/restless drives", 2026-06-22)."""
    rows = {"mind.route_intents_durable": durable_row(), "self.intent": "ask about it"}
    assert lines(rows, now=NIGHT) == []
    assert lines(rows) != []


# -- line 14, With you -------------------------------------------------------
def test_with_you_prints_its_row():
    """§6 line 14: the roster half is perception's (Phase 4) and the ritual
    clauses are task 15's; the block prints the row it is given."""
    assert lines({"self.with_you": "Ryan (probably)"}) == ["With you: Ryan (probably)"]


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
