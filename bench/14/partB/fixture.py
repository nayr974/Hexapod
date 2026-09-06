"""Task 14 Part B: realistic `state` rows for sizing the Self block.

Every row here is the shape the writer of that row actually writes, and where
the value is derived rather than stored it is derived by *that engine's own
function*, so the block is sized against text the robot can really produce and
not against a guess:

* `mind.mood` -- `mind.mood.stance`, `label_grid` and `mood_line` (rules 58-70)
  run over a plausible mid-afternoon affect state;
* `mind.soma` -- the vital lines come from `mind.soma.beat_text`, which is
  where rule 93's templates live, one per degraded vital;
* `mind.taste` -- `mind.taste.refresh_lines` computes rule 120's two lines from
  targets with real charges and confidences;
* `mind.need_lane` -- the row `brain/mind_loop/residents.py:394-408` writes;
* `mind.route_intents_durable` -- rule 147's list;
* `state.rest` -- `brain/turn/gates.py`'s `RestScalar.snapshot()` shape;
* `state.integration.*` -- task 12 Part D's rows, two of the three unreachable,
  which is the *expensive* case (a reachable integration prints nothing).

The values are deliberately near the top of what the block can hold: three
degraded vitals, two high need lanes, three overheard fragments at the 60-char
cap, a 90-char intent. A cheaper self is cheaper; this is the ceiling the
500-token tail has to survive.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any

from mind import mood as mood_engine
from mind import soma as soma_engine
from mind import taste as taste_engine

#: 2026-09-05 13:26:40 in America/Vancouver -- a weekday afternoon, outside
#: rule 106's 23..08 quiet window (§6 line 13 is emitted "not quiet").
NOW = 1_788_640_000.0
HOUR = 13.44


def iso(now: float, ago_s: float = 0.0) -> str:
    return (_dt.datetime.fromtimestamp(now - ago_s, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def mood_row(now: float = NOW) -> dict[str, Any]:
    """`mind.mood`, through the engine's own derivations (rules 58-70)."""
    state = mood_engine.fresh_state(now, alone=False)
    state.update({
        "valence": 0.34, "arousal": 0.46, "bored": 0.22, "frustration": 0.0,
        "why": "a good exchange about the light switch",
        "drives": {"social": 0.81, "restless": 0.42, "competence": 0.10},
        "drives_updated_at": now,
    })
    stance = mood_engine.stance(state["valence"], state["arousal"], hour=HOUR,
                               bored=state["bored"])
    grid = mood_engine.label_grid(state["valence"], state["arousal"], state["bored"])
    state["stance"] = stance
    state.update(grid)
    state["mood_line"] = mood_engine.mood_line(
        valence=state["valence"], arousal=state["arousal"], label=grid["label"],
        energy=grid["energy"], lean=grid["lean"], why=state["why"], episode=None)
    state["updated_at"] = now
    state["version"] = mood_engine.STATE_VERSION
    return state


def soma_row(now: float = NOW) -> dict[str, Any]:
    """`mind.soma` with three of the five vitals degraded, each line written by
    `soma.beat_text` (rule 93's templates)."""
    degraded = {
        "sight": ("dark", 2400.0),
        "mind": ("unreachable", 900.0),
        "disk": ("low", 5400.0),
    }
    vitals: dict[str, Any] = {}
    for name in soma_engine.VITALS:
        if name in degraded:
            reason, age = degraded[name]
            vitals[name] = {
                "status": "degraded", "reason": reason, "since_ts": now - age,
                "streak_bad": 3, "streak_good": 0,
                "line": soma_engine.beat_text(name, "degraded", duration=age, reason=reason),
            }
        else:
            vitals[name] = {"status": "ok", "reason": "", "since_ts": now - 86_400,
                            "streak_bad": 0, "streak_good": 2, "line": None}
    return {
        "version": soma_engine.STATE_VERSION, "vitals": vitals,
        "intent_seen": {"intended": "on", "anchor_ts": now - 7200},
        "sight_dark_since": now - 2400, "last_tick_ts": now - 120,
        "updated": now - 120,
        "line": next((v["line"] for v in vitals.values() if v["line"]), None),
    }


def taste_row(now: float = NOW) -> dict[str, Any]:
    """`mind.taste`: rule 120's two lines, computed by the engine from targets
    with gated charges."""
    def target(label: str, charge: float, conf: float, kind: str = "thing") -> dict[str, Any]:
        return {"label": label, "charge": charge, "conf": conf, "n": 6, "kind": kind,
                "keywords": [], "src": "verdict", "evidence": [], "last": now - 3600}

    state = {
        "v": 1, "updated": now,
        "targets": {
            "steve-reich": target("Steve Reich", 0.72, 0.9),
            "long-walks": target("long walks after dark", 0.55, 0.8),
            "small-talk": target("small talk about the weather", -0.61, 0.85),
            f"{taste_engine.CONCEPT_PREFIX}quiet-mornings": {
                "label": "quiet mornings before anyone is up", "kind": "concept",
                "class": "situation", "charge": 0.58, "conf": 0.8,
                "receipts": [], "nights": ["2026-09-01", "2026-09-03"],
                "src": "distill", "last_receipt": "2026-09-03",
            },
            f"{taste_engine.CONCEPT_PREFIX}being-interrupted": {
                "label": "being interrupted mid-sentence", "kind": "concept",
                "class": "situation", "charge": -0.44, "conf": 0.75,
                "receipts": [], "nights": ["2026-09-02"], "src": "distill",
                "last_receipt": "2026-09-02",
            },
        },
    }
    return taste_engine.refresh_lines(state)


def need_row(now: float = NOW) -> dict[str, Any]:
    """`mind.need_lane`, the shape `brain/mind_loop/residents.py:394-408`
    writes. Two lanes high is the expensive case for §6 line 3 ("any band
    `high` (all of them)")."""
    return {
        "ts": now, "lane": "connection", "why": "elected", "lane_since": now - 900,
        "levels": {"connection": 0.81, "stimulation": 0.72, "growth": 0.10},
        "discounted": {"connection": 0.81, "stimulation": 0.72, "growth": 0.10},
        "bands": {"connection": "high", "stimulation": "high", "growth": "low"},
        "acted_at": {}, "routed": True,
    }


def durable_intents(now: float = NOW) -> dict[str, Any]:
    """`mind.route_intents_durable` (rule 147, cap 30, `intent` 80 chars)."""
    return {"intents": [
        {"ts": now - 9000, "date": "2026-09-05", "speaker": "Ryan",
         "text": "I'll swap the disk in the robot for the bigger one this weekend",
         "intent": "swap the disk in the robot for the bigger one",
         "when_hint": "this weekend", "status": "open"},
        {"ts": now - 1200, "date": "2026-09-05", "speaker": "Ryan",
         "text": "I'll look at the kitchen light wiring tonight",
         "intent": "look at the kitchen light wiring", "when_hint": "tonight",
         "status": "open"},
    ]}


def rest_row(now: float = NOW) -> dict[str, Any]:
    """`state.rest`, `RestScalar.snapshot()`'s keys, mid-doze."""
    return {"w": 0.19, "resting": True, "depth": 0.8, "ts": iso(now, 25.0),
            "reason": "decay"}


def placeholder_rows(now: float = NOW) -> dict[str, Any]:
    """The `self.*` rows task 11 shipped and no engine writes yet. Five of them
    are what task 15 and Phase 4 will fill; the others are what the `mind.*`
    rows above replace."""
    return {
        "self.overheard": [
            {"ts": now - 20, "speaker": "Ryan",
             "text": "the kitchen light is doing the flicker thing again"},
            {"ts": now - 45, "speaker": "unknown",
             "text": "there's a delivery coming some time around two"},
            {"ts": now - 70, "speaker": "Ryan",
             "text": "I still have to call about the extended warranty"},
        ],
        "self.lately": "three days of short exchanges and two long ones about the workshop",
        "self.realign": {"ts": iso(now, 3 * 86_400),
                         "text": "answer shorter; stop restating the question",
                         "notable": True},
        "self.goal": "You've been wanting to know whether the light switch fix held.",
        "self.with_you": "Ryan (probably) - here for 20 minutes, working at the bench",
    }


def integration_rows(now: float = NOW) -> dict[str, Any]:
    """Task 12 Part D. Two unreachable, one reachable: only the unreachable
    ones cost a line."""
    return {
        "integration.roon": {
            "name": "roon", "reachable": False, "since": iso(now, 1800),
            "last_error": "connect: connection refused", "detail": "core unreachable",
            "line": "Music control is unavailable right now.", "family": "music",
        },
        "integration.home_assistant": {
            "name": "home_assistant", "reachable": True, "since": iso(now, 40_000),
            "last_error": None, "detail": "", "line": "", "family": "home",
        },
        "integration.briefing": {
            "name": "briefing", "reachable": False, "since": iso(now, 600),
            "last_error": "HTTP 503", "detail": "upstream down",
            "line": "The morning briefing feed is unavailable.", "family": "briefing",
        },
    }


def full_rows(now: float = NOW) -> dict[str, Any]:
    """Every row the Self block reads, populated."""
    rows: dict[str, Any] = {
        "mind.mood": mood_row(now),
        "mind.need_lane": need_row(now),
        "mind.soma": soma_row(now),
        "rest": rest_row(now),
        "mind.taste": taste_row(now),
        "mind.route_intents_durable": durable_intents(now),
    }
    rows.update(placeholder_rows(now))
    rows.update(integration_rows(now))
    return rows


def room_row(now: float = NOW) -> dict[str, Any]:
    """`state.room_now`, fresh and seeing one person, for the tail measurement."""
    return {"ts": iso(now, 8.0), "camera_ok": True, "people": 1, "unknowns": 1,
            "names": ["Ryan"], "last_present_ts": iso(now, 8.0)}


def entities(now: float = NOW) -> list[dict[str, Any]]:
    return [
        {"key": "person:ryan", "kind": "person", "label": "Ryan", "x": 1.2, "y": 0.4,
         "frame": "map", "last_seen": iso(now, 8.0), "confidence": 0.93, "source": "fused"},
        {"key": "person:unknown-1", "kind": "person", "label": "someone", "x": 2.4,
         "y": -1.1, "frame": "map", "last_seen": iso(now, 30.0), "confidence": 0.41,
         "source": "head"},
        {"key": "object:couch", "kind": "object", "label": "the couch", "x": 0.0,
         "y": 2.0, "frame": "map", "last_seen": iso(now, 120.0), "confidence": 0.88,
         "source": "body"},
    ]
