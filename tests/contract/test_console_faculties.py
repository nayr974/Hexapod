"""Brief 649 slice 6 (the plan's 7.9): eleven more kinds of thought on
`GET /api/mind/domain/{name}`.

`brain.console.faculty_views` holds ten specs and `domain_views` the eleventh
(`loom`, beside its twin). What is asserted:

  * every state key is its WRITER'S constant, and every field a spec reads is
    one the writer wrote: each store here is seeded by the faculty's own
    writer (`rituals.honor`, `taste.note_store`, `interests.touch` and `save`,
    `soma.tick`, the retired predict row as it was left, `motive_gains.fold`,
    `Activities.start` and `stop`, `seen_activity.nightly`,
    `correspond.compose`, `people.save` and `note_seen`,
    `receptivity.write_counts`, `residents.arm_curiosity` and
    `loom.nightly_for`);
  * `mind.eras` is NOT served, with the reason read off its module;
  * each domain answers an empty store with "not written yet" and no zero,
    and a seeded one with its population, its members and its summary;
  * a SUMMARY carries counts, labels, ages and numbers and no sentence of
    his or the robot's; the members carry the words;
  * the members are bounded and ordered, the catalogue builds no summary, a
    summary that raises costs its card and nothing else, and nothing is
    written (no seed ritual, no return stamped on the note).

An arm's clock is the wall clock at the moment it runs and every day in it is
derived from that clock in the faculty's own zone; none names a date or an
hour. The arms that take `client` go through the route.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
import time
import types
from pathlib import Path
from typing import Any

import pytest
from brain.console import domain_views, faculty_views

from . import test_console_api as _console_api
from .test_console_api import auth

#: 838: THIS MODULE OWNS THE CONSOLE FIXTURES IT USES. A module-level fixture is
#: bound to its module; `tests/contract/conftest.py`'s re-exports were bound to a
#: Dir node that a root-level `tests/` path in the same run replaces, and then
#: they were "not found" (tests/test_838_collection_order_owns_its_fixtures.py).
store = _console_api.store
seeded = _console_api.seeded
hub = _console_api.hub
systemctl = _console_api.systemctl
app = _console_api.app
client = _console_api.client

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT = REPO_ROOT / "docs" / "contracts" / "console-api.md"

#: The eleven names slice 6 added, in the plan's order, and the one it did not.
NEW = ("rituals", "taste", "interests", "soma", "predict", "loom", "motive_gains",
       "activity", "seen_activity", "correspond", "people")
NOT_SERVED = "eras"

#: Sentences the fixtures write, his and the robot's. A member may carry one;
#: a SUMMARY, the catalogue and `/api/overview` never do.
SPOKEN = "Good morning, you are up early."
FACT = "He takes his tea without milk."
PERSON_SUMMARY = "The person it lives with, and talks to most."
REALIZATION = "whether the second click of the kettle means he is done"
RELATION = "his partner"
WORDS = (SPOKEN, FACT, PERSON_SUMMARY, REALIZATION, RELATION, "leaf blowers", "bird song",
         "Magic: The Gathering", "typing desk", "drinking mug", "While you were out",
         "the camera is dark", "I can't see", "Morning greeting", "Allison")

HOUR = 3600.0
DAY_S = 86400.0


def _day(at: float) -> str:
    """The faculties' own local day of an instant (`mind.common.local_date`)."""
    from mind.common import local_date

    return local_date(at)


# ---- the writers ------------------------------------------------------------
# Each builder runs the faculty's own writer against the store and returns
# what an arm needs to read the answer by. `now` is the arm's clock.


def seed_rituals(store: Any, now: float) -> dict[str, Any]:
    """The two seed rituals, and the morning greeting GIVEN twenty seconds ago:
    claimed as `rituals.claim` stamps a beat (`pending`, `last_fired`), then
    honoured by the real `rituals.honor` with a spoken line."""
    from mind import rituals

    state = rituals.empty_state(date=_day(now))
    beat = state["rituals"][0]
    beat["pending"] = {"fire_id": "fire-1", "person": "ryan", "prev_last_fired": None}
    beat["last_fired"] = now - 30.0
    assert rituals.save(store, state)
    done = rituals.honor(store, "fire-1", now=now - 20.0, spoken=SPOKEN)
    assert done["outcome"] == "honored", done
    return {"given": beat["id"], "titles": [r["title"] for r in state["rituals"]]}


def seed_taste(store: Any, now: float) -> None:
    """A like and a dislike the gate lets through (two verdicts each), and one
    impression too thin to be felt yet (one `episode`)."""
    from mind import taste

    for key, charge in (("jazz", 0.9), ("leaf blowers", -0.9)):
        for back in (200.0, 100.0):
            taste.note_store(store, key, "topic", charge, "verdict", now=now - back, label=key)
    taste.note_store(store, "the kettle", "topic", 0.4, "episode", now=now - 50.0,
                     label="the kettle")


def seed_interests(store: Any, now: float) -> None:
    """Two interests through `touch` (the one way a charge rises) and `save`
    (the one write path), then one of them faded in place as the decay does:
    the STRONGER of the two, so only the rule "the held first" puts it last."""
    from mind import interests

    state = interests.load(store)
    assert interests.touch(state, "Magic: The Gathering", source=interests.SOURCE_THEME,
                           ref="turn:1", now=now - 500.0) == interests.ADDED
    assert interests.touch(state, "Magic: The Gathering", source=interests.SOURCE_TOPIC,
                           ref="row:3", now=now - 450.0) == interests.REINFORCED
    assert interests.touch(state, "bird song", source=interests.SOURCE_CURIOSITY,
                           ref="row:2", now=now - 400.0) == interests.ADDED
    faded = interests.find(state, "Magic: The Gathering")
    faded["status"] = interests.FADED
    faded["faded_at"] = interests.iso(now - 200.0)
    interests.save(store, state, now=now - 100.0)


def seed_soma(store: Any, now: float) -> None:
    """Three real ticks ten minutes apart with the camera dark: sight degrades
    on its first bad reading (rule 85) and the other four settle to ok."""
    from mind.vitals import VITALS, Reading

    from mind import soma

    readings = {name: Reading("ok") for name in VITALS}
    readings["sight"] = Reading("bad", "the camera is dark", 1900.0)
    intent = soma.Intent(effective_on=True, anchor_ts=None)
    for back in (1500.0, 900.0, 300.0):
        soma.tick(store, now - back, inputs=soma.SomaInputs(readings=readings),
                  intent=intent, dark_since=now - 4000.0)


def seed_predict(store: Any, now: float) -> dict[str, Any]:
    """The retired row as predict LEFT it (brief 739): one forecast scored
    against him speaking inside its fifteen minutes, a second still open (it
    is never scored now), one surprise, its skill and its consume gate.

    Built by hand because its writer is gone with the faculty; the shape is
    the one `predict.apply`, `score_due` and `consumable` last wrote.
    """
    from mind.common import iso, write_state

    from mind import predict

    null = dict.fromkeys(predict.EVENTS, 0.2)
    scored = {"id": "f-scored", "ts": now - 1100.0, "cell": "wkdy:14", "llm": 0.3,
              "null": 0.2, "occurred": ["exchange"], "disagree": True}
    opened = {"id": "f-open", "ts": now - 100.0, "at": iso(now - 100.0), "t0": now - 100.0,
              "t1": now - 100.0 + predict.HORIZON_S, "cell": "wkdy:14",
              "p": {**null, "quiet": 0.5}, "null": null, "observable": list(predict.EVENTS),
              "why": "present"}
    write_state(store, predict.STATE, {
        "open": [opened], "history": [scored],
        "surprises": [{"event": "exchange", "ts": now - 1100.0, "at": iso(now - 1100.0),
                       "p": 0.05}],
        "skill": {"n_scored": 1, "llm_brier": 0.3, "null_brier": 0.2,
                  "consume_eligible": False},
        "consumable": {"ts": now - 90.0, "at": iso(now - 90.0), "consume": False,
                       "eligible": False},
    }, writer=predict.WRITER)
    return {"scored": scored["id"], "open": opened["id"]}


def seed_gains(store: Any, now: float) -> None:
    """Twelve answered raises of one origin (eight taken well) and one of
    another, as `social.outcome` rows, folded by the real `motive_gains.fold`."""
    from mind import motive_gains

    for i in range(12):
        store.append("ledger", {"source": motive_gains.SOCIAL_SOURCE, "json": {
            "event": motive_gains.OUTCOME_EVENT, "origin": "curiosity", "who": "id:Ryan",
            "verdict": motive_gains.POSITIVE if i % 3 else motive_gains.NEGATIVE}},
            writer="test-649")
    store.append("ledger", {"source": motive_gains.SOCIAL_SOURCE, "json": {
        "event": motive_gains.OUTCOME_EVENT, "origin": "night", "who": "id:Ryan",
        "verdict": motive_gains.POSITIVE}}, writer="test-649")
    assert motive_gains.fold(store, now=now - 60.0)["ok"]


def activities_task(store: Any, now: float) -> Any:
    """The real `Activities` over a mind that is a store, a clock and a config:
    no relay, no transport, no model. Enough to start and stop WATCH."""
    from brain.mind_loop import activities

    mind = types.SimpleNamespace(
        store=store, now=lambda: now, asleep=lambda: False, inner_life=None,
        music_zone=activities.MUSIC_ZONE, rest_depth=lambda: 0.0,
        config=types.SimpleNamespace(tz="UTC", activities=True, activities_music=False))
    return activities.Activities(mind)


def seed_activity(store: Any, now: float, *, stopped: bool = False) -> str:
    """WATCH begun fifteen minutes ago by the real `Activities.start`, and
    (`stopped`) ended five minutes ago by the real `stop` when a conversation
    opened. Returns the activity's word."""
    from brain.mind_loop import activities

    task = activities_task(store, now)
    readings = activities.Readings(enabled=True, restless=1.0)
    choice = activities.choose(readings, now - 900.0)
    assert choice is not None and choice.name == activities.WATCH, choice
    asyncio.run(task.start(choice, readings, now - 900.0))
    if stopped:
        asyncio.run(task.stop(task.state(), activities.REASON_CONVERSATION, now - 300.0))
    return choice.name


def seed_seen(store: Any, now: float) -> dict[str, str]:
    """Two confirmed sightings in yesterday's bucket and one in today's, on the
    tick's own row (`_record`, the function the tick records with), then the
    real nightly fold of yesterday into the ledger row."""
    from mind.common import write_state

    from mind import seen_activity

    #: Yesterday by the calendar, not by 24 hours back: on the long day a
    #: clock change makes, the hour before midnight is 24 hours after 00:30
    #: of the SAME date.
    today = _day(now)
    yesterday = (_dt.date.fromisoformat(today) - _dt.timedelta(days=1)).isoformat()
    day = seen_activity._empty_day()
    seen_activity._record(day, phrase="typing desk", cell="wkdy:14", date=yesterday,
                          now=now - DAY_S - 600.0, count=2, who="Ryan")
    seen_activity._record(day, phrase="drinking mug", cell="wkdy:15", date=yesterday,
                          now=now - DAY_S, count=3, who="Ryan")
    seen_activity._record(day, phrase="reading book", cell="wkdy:9", date=today,
                          now=now - 3000.0, count=2, who="Ryan")
    counts = seen_activity._today(day, today)
    counts.update(observed=5, confirmed=1, novel=1)
    assert write_state(store, seen_activity.DAY_STATE, day, writer=seen_activity.WRITER)
    folded = seen_activity.nightly(store, None, _dt.date.fromisoformat(yesterday), now=now)
    assert folded["folded"] == [yesterday], folded
    return {"today": today, "yesterday": yesterday}


def seed_note(store: Any, now: float) -> dict[str, Any]:
    """A question settled with a source and a thinking pass that left two
    ideas, then the real `correspond.compose` an hour ago."""
    from mind import correspond

    store.append("ledger", {"source": correspond.RESOLVED_EVENTS[0][0], "json": {
        "event": correspond.RESOLVED_EVENTS[0][1], "at": now - 4000.0,
        "key": "curiosity.birds", "source": "https://example.org/birds"}}, writer="test-649")
    store.append("ledger", {"source": correspond.PASS_EVENT[0], "json": {
        "event": correspond.PASS_EVENT[1], "at": now - 3900.0,
        "effects": {correspond.KIND_IDEA: 2, correspond.KIND_WONDER: 1}}}, writer="test-649")
    out = correspond.compose(store, now=now - HOUR)
    assert out["ok"] and out["things"] == 4, out
    return out


def seed_people(store: Any, now: float) -> None:
    """Two records through `people`'s own builders and `save`: him, with two
    facts, a sighting two minutes ago (`note_seen`) and thirty-one outcomes of
    being answered (`receptivity.write_counts`, through the `entities` row it
    resolves his roster key by); and a person he has only spoken of."""
    from mind import people, receptivity

    today = _day(now)
    state = people.empty_state()
    him = people.new_record("Ryan", date=today)
    him["summary"] = PERSON_SUMMARY
    assert people.add_fact(him, FACT, kind="pref", provenance="stated", date=today)
    assert people.add_fact(him, "He was mending the shed roof.", kind="event",
                           provenance="observed", date=today)
    state["people"][him["name"]] = him
    other = people.new_faceless("Allison", date=today, relation=RELATION)
    state["people"][other["name"]] = other
    assert people.save(store, state)
    assert people.note_seen(store, "ryan", at=now - 120.0) is not None
    store.set("entities", "id:Ryan", {"kind": "person", "label": "Ryan"}, writer="test-649")
    counts = receptivity.empty()
    for i in range(receptivity.PER_PERSON_ROWS + 1):
        receptivity.update(counts[receptivity.KIND_ANSWERED],
                           verdict=receptivity.POSITIVE if i % 4 else receptivity.NEGATIVE)
    receptivity.update(counts[receptivity.KIND_INITIATED], verdict=receptivity.NEGATIVE)
    assert receptivity.write_counts(store, "id:Ryan", counts)


def seed_loom(store: Any, now: float) -> None:
    """One realization armed as `loom.apply` arms it, and the night's count."""
    from mind import loom, residents

    residents.arm_curiosity(store, now=now - 700.0, faculty="loom", kind="loom",
                            arm_id=f"{loom.LOOM.prefix}a1", question=REALIZATION,
                            watch_terms=(), refractory_s=60.0)
    loom.nightly_for(store, _dt.date.fromisoformat(_day(now)), loom.LOOM)


def seed_all(store: Any, now: float) -> None:
    """Every new faculty's row, each through its writer."""
    seed_rituals(store, now)
    seed_taste(store, now)
    seed_interests(store, now)
    seed_soma(store, now)
    seed_predict(store, now)
    seed_gains(store, now)
    seed_activity(store, now)
    seed_seen(store, now)
    seed_note(store, now)
    seed_people(store, now)
    seed_loom(store, now)


def _one(store: Any, name: str, now: float, **kw: Any) -> dict[str, Any]:
    return domain_views.mind_domain(store, name, now=now, **kw)


# ---- the names --------------------------------------------------------------


def test_every_new_domain_reads_its_writers_own_key() -> None:
    """THE PLAN'S LIST WAS A LEAD. Each state key is the constant of the
    module that writes it, and the eleven are exactly the plan's twelve less
    the one with no writer that can run."""
    from brain.mind_loop import activities

    from mind import (
        correspond,
        interests,
        loom,
        motive_gains,
        people,
        predict,
        rituals,
        seen_activity,
        soma,
        taste,
    )

    keys = {name: domain_views.MIND_DOMAINS[name]["key"] for name in NEW}
    assert keys == {
        "rituals": rituals.STATE, "taste": taste.STATE, "interests": interests.STATE,
        "soma": soma.STATE, "predict": predict.STATE, "loom": loom.NIGHTLY_STATE,
        "motive_gains": motive_gains.STATE, "activity": activities.STATE,
        "seen_activity": seen_activity.LEDGER_STATE, "correspond": correspond.STATE,
        "people": people.STATE}
    assert faculty_views.ACTIVITY_STATE == activities.STATE
    assert set(faculty_views.DOMAINS) == set(NEW) - {"loom"}
    assert set(NEW) <= set(domain_views.DOMAIN_NAMES)
    #: BRIEF 859: and `asked`, his asks, beside the goals.
    #: BRIEF 973: and `projects`, beside the goals.
    assert len(domain_views.DOMAIN_NAMES) == 10 + len(NEW)
    #: Loom is reverie's twin: the same scan, under the faculty's own prefix.
    spec = domain_views.MIND_DOMAINS["loom"]
    assert spec["scan"] == domain_views.CURIOSITY_PREFIX + loom.LOOM.prefix
    assert spec["says"] == domain_views.MIND_DOMAINS["reverie"]["says"]
    #: Every one declares where its words are, and a spec with a container of
    #: its own names one the row really carries or brings its own `members`.
    for name in NEW:
        spec = domain_views.MIND_DOMAINS[name]
        assert spec["says"] and spec["what"], name
        assert spec.get("scan") or spec.get("summary"), f"{name} has nothing for a card"
    assert faculty_views.DOMAINS["interests"]["items"] == interests.ITEMS_MEMBER


def test_eras_is_not_served_because_nothing_can_write_its_first_row(store: Any) -> None:
    """`mind.eras` IS LEFT OUT, and this arm holds the reason to the code: the
    module has one write of its row, inside `weekly`, which is a no-op with no
    open era; nothing else in the tree touches the row, so an era can never be
    opened and the page could never fill. A whitelisted name that can never
    fill is worse than a 404."""
    from brain.console import knobs as knobmod

    from mind import eras

    assert NOT_SERVED not in domain_views.MIND_DOMAINS
    source = (REPO_ROOT / "mind/src/mind/eras.py").read_text(encoding="utf-8")
    assert source.count("write_state(store, STATE") == 1
    assert source.index("def weekly(") < source.index("write_state(store, STATE")
    assert eras.open_era(eras.load(store)) is None
    assert eras.ENABLED_KNOB not in knobmod.CATALOGUE_BY_NAME
    #: Nothing outside the module names the row or the list an era is opened on.
    for path in sorted((REPO_ROOT / "mind/src/mind").glob("*.py")) + sorted(
            (REPO_ROOT / "brain/src/brain").rglob("*.py")):
        if path.name == "eras.py" or "console" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        assert '"mind.eras"' not in text and "pending_transitions" not in text, path


def test_interests_has_a_writer_and_the_comment_that_said_otherwise_is_gone() -> None:
    """THE ROUTE'S OWN COMMENT SAID `interests` "STAYS GONE". Brief 450 built
    the engine; the name is served, and the comment says which writer."""
    from mind import faculties, interests

    assert "interests" in faculties.ENGINE_MODULES and "interests" in faculties.ORDER
    assert callable(interests.nightly) and callable(interests.register_faculties)
    assert interests.WRITER == "mind.interests" == interests.STATE
    source = (REPO_ROOT / "brain/src/brain/console/domain_views.py").read_text(encoding="utf-8")
    assert "**`interests` STAYS GONE**" not in source
    assert "`mind/interests.py` is registered at ORDER 44" in source
    contract = CONTRACT.read_text(encoding="utf-8")
    assert "**`interests` is gone**" not in contract


# ---- an empty store ----------------------------------------------------------


def test_an_empty_store_says_not_written_yet_and_serves_no_zero(store: Any) -> None:
    """NOTHING SEEDED, NOTHING INVENTED. Every new domain answers: no row yet,
    an unknown total (never 0), no member and no summary. The two scan-served
    ones count their rows, which is a reading: there are none."""
    now = time.time()
    for name in NEW:
        got = _one(store, name, now)
        spec = domain_views.MIND_DOMAINS[name]
        assert got["absent"][name] == f"state {spec['key']} has no row yet", name
        assert got["items"] == [] and got["returned"] == 0, name
        assert got["summary"] is None, f"{name} summarises a row nobody wrote"
        assert got["updated_age_s"] is None, name
        assert got["total"] == (0 if spec.get("scan") else None), name
    #: No seed ritual is served for a store that holds none (`rituals.load`
    #: would hand two back), and nothing was written by looking.
    assert store.query("state", where={"key": {"like": "mind.%"}}, limit=50) == []


def test_a_row_that_is_written_and_empty_is_a_zero_and_says_so(store: Any) -> None:
    """PRESENT-BUT-EMPTY IS NOT ABSENT, for the new shapes too: a row whose
    container is there and holds nothing is a population of 0 with its
    reason, and its summary is built (a count of 0 is a reading)."""
    from mind.common import write_state

    from mind import interests, motive_gains, people, taste

    now = time.time()
    write_state(store, taste.STATE, taste.empty_state(), writer=taste.WRITER)
    write_state(store, interests.STATE, interests.empty_state(), writer=interests.WRITER)
    write_state(store, people.STATE, people.empty_state(), writer=people.WRITER)
    for name in ("taste", "interests", "people"):
        got = _one(store, name, now)
        assert got["total"] == 0 and got["items"] == [], name
        assert any("EMPTY" in why for why in got["absent"].values()), got["absent"]
        assert got["summary"]["n"] == 0, name
    #: The gains row IS the mapping. The night's fold writes it EMPTY until
    #: an origin has an answered outcome: that is a row, holding nothing,
    #: and is not "no row yet".
    assert motive_gains.fold(store, now=now)["ok"]
    assert store.get("state", motive_gains.STATE)["json"] == {}
    got = _one(store, "motive_gains", now)
    assert got["total"] == 0 and got["items"] == []
    assert got["absent"]["motive_gains"] == (
        f"state {motive_gains.STATE} is written and holds nothing yet")
    assert got["summary"]["n"] == 0 and got["summary"]["learned"] == 0


# ---- each domain, seeded through its writer ----------------------------------


def test_rituals_are_listed_with_when_each_was_last_given(store: Any) -> None:
    from mind import rituals

    now = time.time()
    seeded = seed_rituals(store, now)
    got = _one(store, "rituals", now)
    assert store.get("state", rituals.STATE)["writer"] == rituals.WRITER
    assert got["total"] == 2 and [i["text"] for i in got["items"]] == seeded["titles"]
    given = next(i for i in got["items"] if i["id"] == seeded["given"])
    assert given["says_field"] == faculty_views.RITUAL_SAYS[0]
    assert given["status"] == "confirmed" and given["live"] is True
    assert given["last_honored_age_s"] == pytest.approx(20.0, abs=0.2)
    assert given["last_fired_age_s"] == pytest.approx(30.0, abs=0.2)
    assert given["honored_days"] == 1 and given["pending"] is False
    assert given["trigger"] == "first_presence_in_window"
    other = next(i for i in got["items"] if i["id"] != seeded["given"])
    assert other["last_honored_age_s"] is None and other["honored_days"] == 0
    summary = got["summary"]
    assert summary["n"] == summary["live"] == 2 and summary["by_status"] == {"confirmed": 2}
    assert summary["last_honored_age_s"] == pytest.approx(20.0, abs=0.2)
    assert summary["pending"] == 0
    assert got["updated_age_s"] is not None and got["updated_age_s"] < 60.0


def test_tastes_are_ordered_by_what_is_felt_and_gated_by_the_faculty(store: Any) -> None:
    from mind import taste

    now = time.time()
    seed_taste(store, now)
    got = _one(store, "taste", now)
    row = store.get("state", taste.STATE)["json"]
    assert got["total"] == len(row["targets"]) == 3
    by_key = {i["item_key"]: i for i in got["items"]}
    for key, target in row["targets"].items():
        assert by_key[key]["felt"] == pytest.approx(taste.gated(target), abs=1e-4), key
        assert by_key[key]["text"] == target["label"]
        assert by_key[key]["says_field"] == faculty_views.TASTE_SAYS[0]
    assert by_key["jazz"]["felt"] > 0 > by_key[taste.slug("leaf blowers")]["felt"]
    assert by_key[taste.slug("the kettle")]["felt"] == 0.0, "one impression is not yet felt"
    #: Strongest felt first; what is not felt yet comes last.
    assert [abs(i["felt"]) for i in got["items"]] == sorted(
        (abs(i["felt"]) for i in got["items"]), reverse=True)
    assert got["summary"] == {"n": 3, "likes": 1, "dislikes": 1, "unfelt": 1, "concepts": 0,
                              "newest_age_s": pytest.approx(50.0, abs=0.2),
                              "depth_on": False}


def test_interests_are_the_ones_it_holds_first_and_the_faded_after(store: Any) -> None:
    from mind import interests

    now = time.time()
    seed_interests(store, now)
    got = _one(store, "interests", now)
    assert store.get("state", interests.STATE)["writer"] == interests.WRITER
    assert got["total"] == 2
    assert [i["status"] for i in got["items"]] == [interests.ACTIVE, interests.FADED]
    held, faded = got["items"]
    assert held["text"] == "bird song" and held["says_field"] == faculty_views.INTEREST_SAYS[0]
    assert held["evidence_n"] == 1 and faded["evidence_n"] == 2
    assert abs(faded["charge"]) > abs(held["charge"]), "the fixture no longer tests the order"
    row = interests.find(interests.load(store), "bird song")
    assert held["charge"] == pytest.approx(row["charge"], abs=1e-4)
    assert held["charge_now"] == pytest.approx(interests.decayed_charge(row, now), abs=1e-4)
    assert held["charge_now"] < held["charge"], "the charge shown now has not decayed"
    assert got["summary"]["active"] == 1 and got["summary"]["faded"] == 1
    assert got["summary"]["n"] == 2 and got["summary"]["last_pass"] is None


def test_body_feel_is_the_five_vitals_in_the_faculties_order(store: Any) -> None:
    from mind.vitals import VITALS

    from mind import soma

    now = time.time()
    seed_soma(store, now)
    got = _one(store, "soma", now)
    assert store.get("state", soma.STATE)["writer"] == soma.WRITER
    assert [i["item_key"] for i in got["items"]] == list(VITALS)
    assert all(i["says_field"] == faculty_views.KEY_IS_THE_NAME[0] for i in got["items"])
    sight = got["items"][0]
    assert sight["status"] == "degraded" and sight["line"], sight
    assert sight["since_age_s"] == pytest.approx(1500.0, abs=0.5)
    assert all(i["status"] == "ok" and i["line"] is None for i in got["items"][1:])
    summary = got["summary"]
    assert summary["n"] == len(VITALS) and summary["degraded"] == ["sight"]
    assert summary["ok"] == len(VITALS) - 1
    assert summary["tick_age_s"] == pytest.approx(300.0, abs=0.5)
    assert summary["stale"] is False and summary["stale_after_s"] == soma.SOMA_STALE_S
    #: Past the consumer's own freshness bound the row is stale, and says so.
    later = _one(store, "soma", now + soma.SOMA_STALE_S)["summary"]
    assert later["stale"] is True


def test_expectation_is_what_it_forecast_scored_against_what_happened(store: Any) -> None:
    from mind import predict

    now = time.time()
    ids = seed_predict(store, now)
    got = _one(store, "predict", now)
    assert store.get("state", predict.STATE)["writer"] == predict.WRITER
    assert got["total"] == 1 and got["items"][0]["id"] == ids["scored"]
    scored = got["items"][0]
    assert scored["occurred"] == ["exchange"]
    assert scored["scored_age_s"] == pytest.approx(1100.0, abs=0.5)
    assert faculty_views.EVENT_WORDS["exchange"] in scored["sentence"]
    assert set(faculty_views.EVENT_WORDS) == set(predict.EVENTS)
    assert f"{scored['llm']:.3f}" in scored["sentence"]
    assert ("worse than" in scored["sentence"]) == (scored["llm"] > scored["null"])
    summary = got["summary"]
    assert summary["open_n"] == 1 and summary["open"][0]["id"] == ids["open"]
    assert summary["open"][0]["due_in_s"] == pytest.approx(predict.HORIZON_S - 100.0, abs=0.5)
    assert set(summary["open"][0]["p"]) <= set(predict.EVENTS)
    assert summary["scored_n"] == 1 and summary["better"] is False
    assert summary["surprises_n"] == 1
    assert summary["surprises"][0]["event"] == "exchange"
    assert summary["surprises"][0]["p"] == 0.05
    assert summary["surprises"][0]["sentence"] == (
        f"{faculty_views.EVENT_WORDS['exchange']}, which it had given 0.05")
    #: 739: the page says it is retired, with the date and its last score.
    assert summary["retired"]["on"] == predict.RETIRED_ON
    assert summary["retired"]["last_score"] == {"n_scored": 1, "llm_brier": 0.3,
                                                "null_brier": 0.2}
    assert summary["last_surprise_age_s"] == pytest.approx(1100.0, abs=0.5)
    assert summary["consume"] is False and summary["eligible"] is False


def test_the_scored_forecasts_are_newest_first_and_bounded(store: Any) -> None:
    """The writer appends, so the newest is last on the row; the page asks for
    the newest first, and `limit` cuts the old end."""
    from mind.common import write_state

    from mind import predict

    now = time.time()
    history = [{"id": f"f{i}", "ts": now - 1000.0 + i, "cell": "wkdy:9", "llm": 0.1,
                "null": 0.2, "occurred": ["quiet"], "disagree": False} for i in range(5)]
    opened = [{"id": f"o{i}", "t0": now - i, "t1": now + 900.0 - i, "p": {"quiet": 0.5,
               "NOT AN EVENT": 0.9}, "null": {}} for i in range(faculty_views.OPEN_SHOWN + 3)]
    write_state(store, predict.STATE, {"history": history, "open": opened},
                writer=predict.WRITER)
    got = _one(store, "predict", now, limit=2)
    assert [i["id"] for i in got["items"]] == ["f4", "f3"]
    assert got["total"] == 5 and got["truncated"] == "limit" and got["cap"]["value"] == 2
    summary = got["summary"]
    assert summary["open_n"] == len(opened)
    assert len(summary["open"]) == faculty_views.OPEN_SHOWN
    assert all(set(o["p"]) == {"quiet"} for o in summary["open"]), "an unknown event is served"


def test_the_gains_are_one_item_an_origin_and_say_which_are_learned(store: Any) -> None:
    from mind import motive_gains

    now = time.time()
    seed_gains(store, now)
    got = _one(store, "motive_gains", now)
    published = motive_gains.published(store)
    assert got["total"] == len(published) == 2
    by = {i["item_key"]: i for i in got["items"]}
    for origin, cell in published.items():
        assert by[origin]["text"] == origin
        assert by[origin]["gain"] == cell["gain"] and by[origin]["held"] == cell["held"]
    assert by["curiosity"]["held"] is False and by["curiosity"]["gain"] > 1.0
    assert by["night"]["held"] is True and by["night"]["gain"] == 1.0
    assert [i["item_key"] for i in got["items"]] == ["curiosity", "night"], "learned first"
    assert got["summary"] == {"n": 2, "learned": 1, "held": 1, "raised": 1, "lowered": 0,
                              "rows_to_learn": motive_gains.PER_ORIGIN_ROWS,
                              "enabled": motive_gains.enabled()}


def test_the_gains_switch_is_read_from_the_faculties_own_reader(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """SWITCHED OFF IS THE RUNNING PROCESS'S ANSWER: `summary.enabled` is
    `motive_gains.enabled()`, the reader the agenda's price asks."""
    from mind import motive_gains

    now = time.time()
    seed_gains(store, now)
    monkeypatch.setenv(motive_gains.ENABLED_ENV, "0")
    assert _one(store, "motive_gains", now)["summary"]["enabled"] is False
    monkeypatch.setenv(motive_gains.ENABLED_ENV, "1")
    assert _one(store, "motive_gains", now)["summary"]["enabled"] is True


def test_its_own_activity_is_what_it_is_doing_and_since_when(store: Any) -> None:
    from brain.mind_loop import activities

    now = time.time()
    word = seed_activity(store, now)
    got = _one(store, "activity", now)
    assert store.get("state", activities.STATE)["writer"] == activities.WRITER
    summary = got["summary"]
    assert summary["activity"] == word == activities.WATCH
    assert summary["since_age_s"] == pytest.approx(900.0, abs=0.5)
    assert summary["reason"] == activities.REASON_CHOSEN
    assert summary["signature"] == "explore" and summary["music"] is None
    assert got["total"] == 1
    assert got["items"][0]["item_key"] == word and got["items"][0]["in_force"] is True


def test_an_activity_that_ended_says_what_it_was_and_why_it_stopped(store: Any) -> None:
    from brain.mind_loop import activities

    now = time.time()
    word = seed_activity(store, now, stopped=True)
    got = _one(store, "activity", now)
    summary = got["summary"]
    assert summary["activity"] is None and summary["was"] == word
    assert summary["reason"] == activities.REASON_CONVERSATION
    assert summary["reason"] in activities.REASONS
    assert summary["since_age_s"] == pytest.approx(300.0, abs=0.5)
    assert got["items"][0]["in_force"] is False
    assert got["items"][0]["last_age_s"] == pytest.approx(300.0, abs=0.5)


def test_a_music_hold_is_served_while_it_is_in_force_and_not_after(store: Any) -> None:
    """343: he stopped the music by hand. The hold is the row's own two keys
    (`activities.hold_fields`), and it is served only while it is live."""
    from brain.mind_loop import activities
    from mind.common import write_state

    now = time.time()
    row = {"activity": None, "since_ts": now - 60.0, "reason": activities.REASON_HIS_HAND,
           "was": activities.MUSIC, "last": {activities.MUSIC: now - 60.0},
           **activities.hold_fields(now - 60.0, now + 1800.0)}
    write_state(store, activities.STATE, row, writer=activities.WRITER)
    assert _one(store, "activity", now)["summary"]["music_held_for_s"] == pytest.approx(
        1800.0, abs=0.5)
    assert _one(store, "activity", now + 1900.0)["summary"]["music_held_for_s"] is None
    assert activities.hold_now(row, now + 1900.0) == (0.0, 0.0)


def test_seen_activities_are_the_folded_ledger_counted_with_today(store: Any) -> None:
    from mind import seen_activity

    now = time.time()
    days = seed_seen(store, now)
    got = _one(store, "seen_activity", now)
    assert store.get("state", seen_activity.LEDGER_STATE)["writer"] == seen_activity.WRITER
    #: The members are the NIGHTLY's row: yesterday's two, newest seen first.
    assert got["total"] == 2
    assert [i["text"] for i in got["items"]] == ["drinking mug", "typing desk"]
    assert got["items"][0]["says_field"] == faculty_views.SEEN_SAYS[0]
    assert got["items"][0]["count"] == 3 and got["items"][0]["cell"] == "wkdy:15"
    assert got["items"][0]["who_n"] == 1
    #: The summary counts what it knows NOW: today's unfolded sighting too.
    summary = got["summary"]
    health = seen_activity.health(store, now)
    assert summary["folded"] == 2 and summary["phrases"] == health["phrases"] == 3
    assert summary["sightings"] == health["sightings"] == 7
    assert summary["last_fold"] == days["yesterday"] and summary["unfolded_days"] == 1
    assert summary["today"]["date"] == days["today"]
    assert summary["today"]["confirmed"] == 1 and summary["today"]["novel"] == 1


def test_a_first_day_of_sightings_is_summarised_before_any_night_folds(store: Any) -> None:
    """THE NIGHTLY WRITES ITS ROW ONLY ONCE A DAY HAS CLOSED. On the first day
    there is no ledger row and the day row holds the sightings: the members
    say "no row yet" and the summary still counts what it knows."""
    from mind.common import write_state

    from mind import seen_activity

    now = time.time()
    day = seen_activity._empty_day()
    seen_activity._record(day, phrase="reading book", cell="wkdy:9", date=_day(now),
                          now=now - 100.0, count=2, who="Ryan")
    write_state(store, seen_activity.DAY_STATE, day, writer=seen_activity.WRITER)
    got = _one(store, "seen_activity", now)
    assert got["total"] is None and "no row yet" in got["absent"]["seen_activity"]
    assert got["summary"]["phrases"] == 1 and got["summary"]["folded"] == 0


def test_the_note_is_one_item_and_says_whether_it_still_waits(store: Any) -> None:
    from mind import correspond

    now = time.time()
    seed_note(store, now)
    got = _one(store, "correspond", now)
    row = correspond.note(store)
    assert store.get("state", correspond.STATE)["writer"] == correspond.WRITER
    assert got["total"] == 1 and got["items"][0]["text"] == row["text"]
    assert got["items"][0]["says_field"] == faculty_views.NOTE_SAYS[0]
    summary = got["summary"]
    assert summary["things"] == row["things"] == 4 and summary["empty"] is False
    assert summary["counts"] == {k: row["counts"][k] for k in correspond.KINDS}
    assert summary["written_age_s"] == pytest.approx(HOUR, abs=0.5)
    assert summary["shelf_s"] == correspond.VISIT_SHELF_S
    #: He has not been back: the shelf has not started to run, however late.
    assert summary["waiting"] is True and summary["returned_age_s"] is None
    assert _one(store, "correspond", now + 30 * HOUR)["summary"]["waiting"] is True
    #: The agenda offers it on the same three tests and the same shelf.
    assert len(correspond.agenda_items(store, now=now)) == 1


def test_the_note_stops_waiting_six_hours_after_he_is_back(store: Any) -> None:
    """The shelf is `correspond.shelf_end`'s, from the return the row carries
    (`returned_ts`, which the agenda's collect writes): the page holds no
    six-hour rule of its own."""
    from mind.common import write_state

    from mind import correspond

    now = time.time()
    seed_note(store, now)
    row = correspond.note(store)
    row["returned_ts"] = round(now - 1800.0, 3)
    write_state(store, correspond.STATE, row, writer=correspond.WRITER)
    for later, waits in ((0.0, True), (correspond.VISIT_SHELF_S - 1900.0, True),
                         (correspond.VISIT_SHELF_S - 1700.0, False)):
        got = _one(store, "correspond", now + later)["summary"]
        assert got["waiting"] is waits, later
        end = correspond.shelf_end(created=row["created_ts"], back=row["returned_ts"],
                                   now=now + later)
        assert waits == (end > now + later)
    assert _one(store, "correspond", now)["summary"]["returned_age_s"] == pytest.approx(
        1800.0, abs=0.5)


def test_an_empty_night_is_a_note_with_nothing_in_it_and_does_not_wait(store: Any) -> None:
    from mind import correspond

    now = time.time()
    assert correspond.compose(store, now=now - 60.0)[correspond.EMPTY_FIELD] is True
    got = _one(store, "correspond", now)
    assert got["total"] == 0 and got["items"] == []
    assert got["summary"]["empty"] is True and got["summary"]["waiting"] is False
    assert got["summary"]["things"] == 0


def test_people_it_knows_are_him_first_with_facts_and_how_its_acts_land(store: Any) -> None:
    from mind import people, receptivity

    now = time.time()
    seed_people(store, now)
    got = _one(store, "people", now)
    assert store.get("state", people.STATE)["writer"] == people.WRITER
    assert got["total"] == 2 and [i["item_key"] for i in got["items"]] == ["ryan", "allison"]
    him, other = got["items"]
    assert him["name"] == "Ryan" and him["status"] == "primary"
    assert him["text"] == PERSON_SUMMARY and him["says_field"] == faculty_views.PERSON_SAYS[0]
    assert him["familiarity"] == people.PRIMARY_FAMILIARITY
    assert him["warmth"] == people.WARMTH_BASELINE
    assert him["last_seen_age_s"] == pytest.approx(120.0, abs=0.5)
    assert him["facts_n"] == 2 and him["facts"][0]["text"] == FACT, "strongest fact first"
    assert him["facts"][0]["provenance"] == "stated" and him["facts"][0]["kind"] == "pref"
    #: The answered posterior is HIS OWN (31 outcomes); the initiated one is
    #: still the shared prior (one outcome), and each says which.
    answered, started = him["receptivity"]["answered"], him["receptivity"]["initiated"]
    alpha, beta = receptivity.posterior(store, "id:Ryan", receptivity.KIND_ANSWERED)
    assert answered["own"] is True
    assert answered["mean"] == pytest.approx(alpha / (alpha + beta), abs=1e-4)
    assert started["own"] is False and started["rows"] == 1
    assert started["mean"] == receptivity.PRIOR_ALPHA / (
        receptivity.PRIOR_ALPHA + receptivity.PRIOR_BETA)
    assert set(him["receptivity"]) == set(receptivity.KINDS)
    assert other["faceless"] is True and other["relation"] == RELATION
    assert other["last_seen_age_s"] is None and other["facts"] == []
    summary = got["summary"]
    assert summary["n"] == 2 and summary["facts_n"] == 2 and summary["faceless"] == 1
    assert summary["by_status"] == {"new": 1, "primary": 1}
    assert summary["newest_fact_on"] == _day(now)
    assert summary["own_after_rows"] == receptivity.PER_PERSON_ROWS


def test_a_persons_facts_are_bounded_on_the_list(store: Any) -> None:
    from mind import people

    now = time.time()
    state = people.empty_state()
    him = people.new_record("Ryan", date=_day(now))
    for i in range(faculty_views.FACTS_SHOWN + 5):
        assert people.add_fact(him, f"fact number {i} about him", kind="event",
                               provenance="observed", date=_day(now))
    state["people"][him["name"]] = him
    people.save(store, state)
    got = _one(store, "people", now)["items"][0]
    assert got["facts_n"] == faculty_views.FACTS_SHOWN + 5
    assert len(got["facts"]) == faculty_views.FACTS_SHOWN


def test_realizations_are_the_looms_own_rows_and_last_nights_count(store: Any) -> None:
    from mind import loom

    now = time.time()
    seed_loom(store, now)
    got = _one(store, "loom", now)
    assert got["total"] == got["n"] == 1 and got["items"][0]["text"] == REALIZATION
    assert got["scan"]["prefix"] == f"curiosity.{loom.LOOM.prefix}"
    assert got["summary"] == {"night": _day(now), "live_arms": 1, "expired_arms": 0,
                              "arm_ttl_s": loom.LOOM.arm_ttl_s}
    assert got["updated_age_s"] is not None
    #: And reverie, its twin, is exactly what it was: no summary key at all.
    assert "summary" not in _one(store, "reverie", now)


# ---- what a summary may carry -------------------------------------------------


def test_no_summary_and_no_catalogue_row_carries_a_sentence(store: Any) -> None:
    """A SUMMARY IS COUNTS, LABELS, AGES AND NUMBERS. Every sentence the
    fixtures wrote is on a member (the page shows the words) and on no
    summary, and the catalogue serves neither members nor summaries."""
    now = time.time()
    seed_all(store, now)
    served = 0
    for name in NEW:
        got = _one(store, name, now)
        text = json.dumps(got["summary"])
        for word in WORDS:
            assert word not in text, f"{name}'s summary carries {word!r}"
        served += sum(1 for word in WORDS if word in json.dumps(got["items"]))
    assert served >= 9, "the fixtures' own words are not on the members either"
    catalogue = domain_views.mind_domains(store, now=now)
    assert {d["domain"] for d in catalogue["domains"]} == set(domain_views.DOMAIN_NAMES)
    text = json.dumps(catalogue)
    for word in WORDS:
        assert word not in text, word
    for row in catalogue["domains"]:
        assert "summary" not in row and "items" not in row
        if row["domain"] in NEW:
            assert row["present"] is True and row["total"] >= 1, row


def test_the_eight_before_slice_6_answer_exactly_what_they_answered(seeded: Any) -> None:
    """ADDITIVE ONLY. A domain that declares no summary serves no `summary`
    key, and its `updated_age_s` is still its payload's own `ts`."""
    from mind.common import write_state

    now = time.time()
    write_state(seeded, "mind.opinions", {"ts": now - 50.0, "opinions": {"a": {"summary": "x"}}},
                writer="test-649")
    for name in ("preoccupation", "curiosity", "opinions", "intentions", "tasks", "reverie",
                 "belief", "goals"):
        got = _one(seeded, name, now)
        assert "summary" not in got, name
    assert _one(seeded, "opinions", now)["updated_age_s"] == pytest.approx(50.0, abs=0.2)


def test_the_catalogue_builds_no_summary(store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """THE CATALOGUE ASKS EACH DOMAIN FOR ONE ITEM AND DRAWS NONE OF THIS: a
    summary is not built for it (the seen-activity one reads two more rows)."""
    now = time.time()
    seed_all(store, now)

    built: list[str] = []

    def counted(name: str) -> Any:
        def summarise(*a: Any, **k: Any) -> dict[str, Any]:
            built.append(name)
            return {}
        return summarise

    for name in NEW:
        monkeypatch.setitem(domain_views.MIND_DOMAINS, name,
                            {**domain_views.MIND_DOMAINS[name], "summary": counted(name)})
    catalogue = domain_views.mind_domains(store, now=now)
    assert len(catalogue["domains"]) == len(domain_views.DOMAIN_NAMES)
    #: Counted, not raised: a summary that raises is caught (the arm below).
    assert built == [], f"the catalogue built summaries: {built}"
    assert _one(store, "taste", now)["summary"] == {} and built == ["taste"]


def test_a_summary_that_raises_costs_the_card_and_nothing_else(
        store: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    now = time.time()
    seed_taste(store, now)

    def boom(*a: Any, **k: Any) -> dict[str, Any]:
        raise RuntimeError("a row in a shape nobody expected")

    monkeypatch.setitem(domain_views.MIND_DOMAINS, "taste",
                        {**domain_views.MIND_DOMAINS["taste"], "summary": boom})
    got = _one(store, "taste", now)
    assert got["summary"] is None and "could not be built" in got["absent"]["summary"]
    assert got["total"] == 3 and len(got["items"]) == 3


def test_a_row_in_a_shape_nobody_wrote_is_survived(store: Any) -> None:
    """Every container the wrong type, every stamp a string of nonsense: each
    domain answers, with nothing invented."""
    from mind.common import write_state

    now = time.time()
    junk = {"rituals": "no", "targets": [1, 2], "interests": {"a": 1}, "vitals": "x",
            "history": {"a": 1}, "open": "x", "surprises": 7, "skill": [], "consumable": "x",
            "last": [1], "activity": 9, "music": "x", "activities": [1], "text": 5,
            "counts": "x", "people": ["x"], "forgotten": "x", "last_nightly": "x",
            "last_pass": "x", "signature": 4, "since_ts": "never", "until": [], "gain": "x"}
    for name in NEW:
        write_state(store, domain_views.MIND_DOMAINS[name]["key"], dict(junk), writer="test-649")
    for name in NEW:
        got = _one(store, name, now)
        assert got["items"] == [], name
        assert "summary" in got and "could not be built" not in json.dumps(got["absent"]), name


def test_reading_the_domains_writes_nothing(store: Any) -> None:
    """READ-ONLY. Every state row and the ledger are as they were: no seed
    ritual is saved for a store that holds none, no return is stamped on the
    note (`correspond.agenda_items` does that on the collect), no cursor moves."""
    now = time.time()
    seed_all(store, now)

    def snapshot() -> tuple[Any, ...]:
        rows = store.query("state", order="key asc", limit=500)
        return (tuple((r["key"], r["updated_at"], json.dumps(r["json"], sort_keys=True))
                      for r in rows),
                len(store.query("ledger", order="id desc", limit=5000)))

    before = snapshot()
    for name in domain_views.DOMAIN_NAMES:
        _one(store, name, now)
    domain_views.mind_domains(store, now=now)
    assert snapshot() == before


# ---- the route ----------------------------------------------------------------


def test_the_route_serves_every_new_domain_behind_the_token(client: Any, seeded: Any) -> None:
    seed_all(seeded, time.time())
    for name in NEW:
        path = f"/api/mind/domain/{name}"
        assert client.get(path).status_code in (401, 403), name
        got = client.get(path + "?limit=40", headers=auth())
        assert got.status_code == 200, (name, got.json())
        body = got.json()
        assert body["domain"] == name and body["summary"] is not None, name
        assert body["state_key"] == domain_views.MIND_DOMAINS[name]["key"]
    catalogue = client.get("/api/mind/domains", headers=auth()).json()
    assert {d["domain"] for d in catalogue["domains"]} >= set(NEW)


def test_the_route_refuses_what_it_does_not_serve(client: Any) -> None:
    """`eras` is a 404 naming what exists (the whitelist), and a `limit` out
    of range is refused, never clamped (`_int_param`, this route's own 422)."""
    got = client.get(f"/api/mind/domain/{NOT_SERVED}", headers=auth())
    assert got.status_code == 404
    assert set(got.json()["error"]["detail"]["domains"]) == set(domain_views.DOMAIN_NAMES)
    for bad in ("0", "-1", "201", "many"):
        got = client.get(f"/api/mind/domain/people?limit={bad}", headers=auth())
        assert got.status_code == 422, bad


def test_the_contract_names_every_new_domain() -> None:
    text = CONTRACT.read_text(encoding="utf-8")
    section = text.split("### More kinds of thought (brief 649 slice 6)", 1)
    assert len(section) == 2, "the contract has no section for slice 6's domains"
    table = section[1].split("\n## ", 1)[0]
    for name in NEW:
        assert f"`{name}`" in table, name
        assert f"`{domain_views.MIND_DOMAINS[name]['key']}`" in table, name
    assert "`mind.eras`" in table and "not served" in table
