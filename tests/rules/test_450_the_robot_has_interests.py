"""BRIEF 450: the interest engine, its Self line and relief's READ subject.

`personality.md` 6.2; the old rule is `docs/rules/mind-faculties.md` s13.

**EVERY FIXTURE IS BUILT BY CALLING THE WRITER.** A worked topic is
`curiosity.add` then `topics.note_work`, a resolution is `curiosity.resolve`,
a music choice is a `mind.relief` row through `append_ledger`, an interest
entry is `interests.touch`. No interest dict is written by hand.

**EVERY STAMP IS DERIVED FROM `BASE`, AND `BASE` IS READ FROM THE CLOCK**
(324's rule): local noon of today, so `ref_epoch(TARGET) == BASE` and every
interval below is `BASE - n * DAY`. No date literal.

THE STORE IS A DOUBLE (`MemoryStore`), with the production signatures
(`append(..., *, writer: str)`), because the engine is `mind`'s and reads the
store only through `StoreLike`'s four calls. The two arms that need `brain`
import it inside the arm.

EACH ARM REDS ON THE ABSENCE OF `mind/interests.py` (`ModuleNotFoundError`);
the arms on existing code name their mutation. The landing's arms (his turns
as the theme source, READ reading about its subject, the activity layer's
context, `/health.mind.interests`) were each run red against the draft at
6a6a80ac before the code under them was written.
"""

from __future__ import annotations

import datetime as _dt
import fnmatch
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from mind.common import append_ledger, epoch, iso
from mind.nightly import Digest as Context

from mind import curiosity, faculties, interests, nightly, relief, topics

TZ = "America/Vancouver"
DAY = 86400.0


def _noon_today() -> float:
    """Local noon of today, read from the clock in this call (324's shape)."""
    now = _dt.datetime.now(ZoneInfo(TZ))
    return now.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


BASE = _noon_today()
TARGET = _dt.datetime.fromtimestamp(BASE, ZoneInfo(TZ)).date()


class MemoryStore:
    """`StoreLike`'s four calls over two dicts. `clock` stamps a ledger row's
    `ts`, as the store's own clock does."""

    def __init__(self) -> None:
        self.state: dict[str, dict] = {}
        self.ledger: list[dict] = []
        self.turns: list[dict] = []
        self.clock = BASE

    def get(self, table: str, key: str) -> dict[str, Any] | None:
        assert table == "state", table
        row = self.state.get(key)
        return None if row is None else {"key": key, "json": row["json"]}

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        assert table == "state", table
        self.state[key] = {"json": value["json"], "writer": writer}

    def append(self, table: str, value: dict, *, writer: str) -> int:
        if table == "turns":
            row = {"id": len(self.turns) + 1, "ts": iso(self.clock), **value}
            self.turns.append(row)
            return row["id"]
        assert table == "ledger", table
        row = {"id": len(self.ledger) + 1, "ts": iso(self.clock), "writer": writer,
               "source": value["source"], "json": value["json"]}
        self.ledger.append(row)
        return row["id"]

    def query(self, table: str, where: dict | None = None, order: str | None = None,
              limit: int | None = None) -> list[dict[str, Any]]:
        where = where or {}
        if table == "state":
            like = (where.get("key") or {}).get("like", "%")
            rows = [{"key": k, "json": v["json"]} for k, v in sorted(self.state.items())
                    if fnmatch.fnmatchcase(k, like.replace("%", "*"))]
        elif table == "turns":
            rows = [dict(r) for r in self.turns
                    if all(r.get(k) == v for k, v in where.items())]
            if order == "id desc":
                rows.reverse()
        else:
            assert table == "ledger", table
            rows = [dict(r) for r in self.ledger
                    if "source" not in where or r["source"] == where["source"]]
            if order == "id desc":
                rows.reverse()
        return rows if limit is None else rows[:limit]


@pytest.fixture()
def store():
    return MemoryStore()


@pytest.fixture(autouse=True)
def _clean_registry():
    """The faculty registry is module global; this file puts it back (324)."""
    before = list(nightly.FACULTIES)
    yield
    nightly.FACULTIES[:] = before


def ctx(day: _dt.date = TARGET, **digest: Any) -> Context:
    return Context(target_date=day, data=dict(digest), gateway=None)


def run(store, day: _dt.date = TARGET, **digest: Any) -> dict[str, Any]:
    return interests.nightly(store, ctx(day, **digest), day, tz=TZ)


def active(store) -> list[dict[str, Any]]:
    return interests.entries(interests.load(store))


QUESTION = "How do barn owls hunt in complete darkness?"
#: Three pieces of work that each add something the topic did not hold.
WORK = ("Their facial disc funnels sound toward asymmetric ear openings.",
        "Feather fringes break up turbulence so the wingbeat is nearly silent.",
        "Laboratory trials showed strikes on mice guided by rustling alone.")


def worked_topic(store, nights: int) -> str:
    """A topic armed four days back and worked on `nights` distinct days, the
    last an hour before the pass's reference. Through the writers."""
    made = curiosity.add(store, QUESTION, now=BASE - 4 * DAY)
    key = made["key"]
    for i in range(nights):
        at = BASE - (nights - 1 - i) * DAY - 3600.0
        state = topics.note_work(store, key, WORK[i], kind=topics.KIND_DETAIL, now=at)
        assert state == topics.STATE_WORK, state
    return key


# ------------------------------------------------------------ 1. registration


def test_the_faculty_is_REGISTERED_in_the_reserved_ORDER_44_before_goals():
    """MUTATION: drop `"interests"` from `faculties.ENGINE_MODULES`, or
    register at any other order."""
    assert "interests" in faculties.ENGINE_MODULES
    nightly.FACULTIES[:] = []
    interests.register_faculties()
    got = nightly.get("interests")
    assert got is not None and got.run is interests.nightly
    assert got.order == faculties.ORDER["interests"] == 44
    assert got.order < faculties.ORDER["goals"]
    assert got.deps == ("becoming",)


# ---------------------------------------------------------- 2. worked topics


def test_THREE_nights_of_one_worked_topic_write_ONE_entry(store):
    key = worked_topic(store, interests.TOPIC_NIGHTS)
    out = run(store)
    rows = active(store)
    assert len(rows) == 1, rows
    entry = rows[0]
    assert entry["topic"].startswith("How do barn owls hunt")
    assert entry["charge"] == interests.INCREMENTS[interests.SOURCE_TOPIC]
    assert len(entry["evidence"]) == 1 and entry["evidence"][0].startswith(key + "@")
    assert out["added"] == 1
    #: THE SAME NIGHT AGAIN ADDS NOTHING: the window is `(last pass, now]`.
    again = run(store)
    assert again["added"] == 0 and again["reinforced"] == 0
    assert active(store)[0]["charge"] == entry["charge"]


def test_TWO_nights_of_a_worked_topic_write_NONE(store):
    worked_topic(store, interests.TOPIC_NIGHTS - 1)
    out = run(store)
    assert active(store) == []
    assert out["added"] == 0 and out["from_topic"] == 0


# ------------------------------------------------------ 3. sourced curiosity


def test_a_SEARCH_resolution_WITH_a_source_adds_evidence(store):
    key = curiosity.add(store, QUESTION, now=BASE - 2 * DAY)["key"]
    got = curiosity.resolve(store, key, "By sound alone.", now=BASE - 3600.0,
                            via="search", source="https://example.org/barn-owls")
    assert got["ok"], got
    run(store)
    rows = active(store)
    assert len(rows) == 1
    assert rows[0]["evidence"] == [key]
    assert rows[0]["charge"] == interests.INCREMENTS[interests.SOURCE_CURIOSITY]


def test_a_search_resolution_WITHOUT_a_source_adds_NOTHING(store):
    key = curiosity.add(store, QUESTION, now=BASE - 2 * DAY)["key"]
    assert curiosity.resolve(store, key, "By sound alone.", now=BASE - 3600.0,
                             via="search")["ok"]
    out = run(store)
    assert active(store) == [] and out["from_curiosity"] == 0


def test_a_resolution_by_ASKING_him_is_not_this_source(store):
    """Brief 450 (2): "via search or look". `asked` carries a source and is
    still not one of the two routes."""
    key = curiosity.add(store, QUESTION, now=BASE - 2 * DAY)["key"]
    assert curiosity.resolve(store, key, "He said so.", now=BASE - 3600.0,
                             via="asked", source="turn:1")["ok"]
    run(store)
    assert active(store) == []


# ------------------------------------------------------------------ 4. music


def relief_row(store, *, at: float, choice: str = relief.MUSIC,
               query: str = "Nils Frahm", declined: Any = None) -> None:
    store.clock = at
    append_ledger(store, interests.RELIEF_SOURCE, {
        "event": interests.RELIEF_EVENT, "outcome": "decided", "choice": choice,
        "content": {"type": "artist", "query": query, "from": "its own words"},
        "declined": declined}, writer="test")
    store.clock = BASE


def test_music_the_robot_CHOSE_adds_and_a_declined_or_other_choice_does_not(store):
    relief_row(store, at=BASE - 3600.0)
    relief_row(store, at=BASE - 3000.0, query="Brian Eno", declined="music is not available")
    relief_row(store, at=BASE - 2400.0, choice=relief.READ, query="Max Richter")
    run(store)
    rows = active(store)
    assert [r["topic"] for r in rows] == ["Nils Frahm"]
    assert rows[0]["evidence"] == ["ledger:1"]
    assert rows[0]["charge"] == interests.INCREMENTS[interests.SOURCE_MUSIC]


def test_the_relief_event_is_the_activity_layers_own_spelling():
    """`mind` does not import `brain`, so the event is respelled; this holds
    the two equal."""
    from brain.mind_loop import activities

    assert interests.RELIEF_EVENT == activities.EVENT_RELIEF
    assert interests.RELIEF_SOURCE == activities.LEDGER_SOURCE
    assert interests.MUSIC_CHOICE == relief.MUSIC


# ----------------------------------------------------------------- 5. themes


def said(store, day: _dt.date, text: str, *, source: str = "voice",
         session: str = "reachy", role: str = "user") -> int:
    """One turn at local 10:00 of `day` (inside its robot-day), through the
    store's own `append`, stamped by the store's clock."""
    store.clock = _dt.datetime.combine(day, _dt.time(10), ZoneInfo(TZ)).timestamp()
    try:
        return store.append("turns", {"session_id": session, "role": role,
                                      "source": source, "text": text},
                            writer="test.450")
    finally:
        store.clock = BASE


THEME_TALK = ("The birds were migrating over the lake again this morning.",
              "Do you think the birds will come back north in April?",
              "Another flock of birds went over, heading south for the migration.")


def test_his_sources_are_the_brains_own_spelling():
    """MUTATION: respell `HIS_SOURCES` or the session's env name."""
    from brain import row_keys

    assert tuple(interests.HIS_SOURCES) == tuple(row_keys.HIS_TURN_SOURCES)
    assert interests.live_session({}) == "reachy"
    assert interests.live_session({"BRAIN_SESSION_ID": "live-1"}) == "live-1"


def test_a_theme_on_ONE_day_adds_a_weak_interest_and_each_return_adds_again(store):
    """The theme is in the digest AND in his turns of each day. BRIEF 471 (2):
    the digest's field is now `subjects` (short noun phrases), not `themes`.
    BRIEF 478 (1) amends 450's three-day bar: ONE day's carried subject adds a
    weak interest, and each further day it returns adds again."""
    days = [TARGET - _dt.timedelta(days=n) for n in (2, 1, 0)]
    turns = []
    for n, (day, text) in enumerate(zip(days, THEME_TALK, strict=True)):
        turns.append(said(store, day, text))
        out = run(store, day, subjects=["bird migration" if n else "Bird migration"])
        assert out["from_theme"] == 1, out
        assert out["added" if n == 0 else "reinforced"] == 1, out
    rows = active(store)
    assert len(rows) == 1 and rows[0]["topic"] == "Bird migration"
    assert rows[0]["evidence"] == [f"turn:{t}" for t in turns]


def test_a_digest_theme_HIS_TURNS_never_carried_adds_NOTHING(store):
    """The draft's gap: the digest's whole-day themes. A theme only the robot's
    own rows, a bench session or another source carried is not his.
    MUTATION: drop the `carried_by` filter, or read every turn."""
    days = [TARGET - _dt.timedelta(days=n) for n in (2, 1, 0)]
    for day, text in zip(days, THEME_TALK, strict=True):
        said(store, day, text, source="inner_life")
        said(store, day, text, session="bench-450")
        said(store, day, text, role="assistant")
        said(store, day, "What is on the calendar for tomorrow?")
        out = run(store, day, subjects=["bird migration"])
        assert out["from_theme"] == 0
    assert active(store) == [] and interests.load(store)["themes"] == {}


def test_a_theme_seen_twice_on_ONE_day_is_one_day(store):
    """BRIEF 478: one day mints one weak interest; re-running that night adds
    nothing twice (the same turn's ref is `seen`)."""
    said(store, TARGET, THEME_TALK[0])
    for _ in range(3):
        run(store, TARGET, subjects=["bird migration"])
    rows = active(store)
    assert len(rows) == 1 and len(rows[0]["evidence"]) == 1, rows
    assert rows[0]["charge"] == pytest.approx(
        interests.INCREMENTS[interests.SOURCE_THEME], abs=1e-3)


# ------------------------------------------------------------------ 6. decay


def test_the_CORE_and_NON_CORE_half_lives_apply_from_the_rows_own_last(store):
    """s13: |charge| >= 0.5 halves over 56 d, the rest over 4 d. Each entry is
    stamped at a different instant and decays from ITS OWN `last`."""
    state = interests.empty_state()
    core_at = BASE - interests.CORE_HALF_LIFE_D * DAY
    step = interests.INCREMENTS[interests.SOURCE_TOPIC]
    touches = 0
    while touches * step < interests.CORE_AT:
        interests.touch(state, "tides", source=interests.SOURCE_TOPIC,
                        ref=f"r{touches}", now=core_at)
        touches += 1
    light_at = BASE - interests.HALF_LIFE_D * DAY
    interests.touch(state, "lichen", source=interests.SOURCE_TOPIC, ref="r", now=light_at)
    core, light = interests.find(state, "tides"), interests.find(state, "lichen")
    core_was, light_was = core["charge"], light["charge"]
    assert core_was >= interests.CORE_AT > light_was
    assert epoch(core["last"]) == pytest.approx(core_at)

    interests.decay_entries(state, BASE)
    assert core["charge"] == pytest.approx(core_was / 2, abs=1e-5)
    assert light["charge"] == pytest.approx(light_was / 2, abs=1e-5)
    #: AND NOT THE OTHER WAY ROUND: the core entry over four days barely moves.
    assert interests.decayed_charge(
        {"charge": core_was, "last": iso(light_at)}, BASE) > core_was * 0.9


def test_an_entry_under_the_bar_is_FADED_IN_PLACE_and_revives_on_evidence(store):
    state = interests.empty_state()
    long_ago = BASE - 10 * interests.HALF_LIFE_D * DAY
    interests.touch(state, "lichen", source=interests.SOURCE_MUSIC, ref="a", now=long_ago)
    assert interests.decay_entries(state, BASE) == {"faded": 1}
    entry = interests.find(state, "lichen")
    assert entry["status"] == interests.FADED and entry["evidence"] == ["a"]
    assert interests.entries(state) == [] and interests.render_line(state) == ""
    assert interests.touch(state, "lichen", source=interests.SOURCE_MUSIC, ref="b",
                           now=BASE) == interests.REVIVED
    assert entry["status"] == interests.ACTIVE and entry["evidence"] == ["a", "b"]


# ---------------------------------------------------------------- 7. the cap

WORDS = ("tides", "lichen", "owls", "basalt", "fugues", "moss", "comets", "looms",
         "kelp", "sundials", "glaciers", "origami", "truffles", "lanterns",
         "sextants", "marimbas", "obsidian")


def test_the_17TH_entry_evicts_the_lowest_charge_and_deletes_nothing():
    assert len(WORDS) == interests.CAP + 1
    state = interests.empty_state()
    for i, word in enumerate(WORDS[:interests.CAP]):
        #: The fourth is the weakest: one music increment against a topic's.
        source = interests.SOURCE_MUSIC if i == 3 else interests.SOURCE_TOPIC
        assert interests.touch(state, word, source=source, ref="r", now=BASE) == interests.ADDED
    assert interests.enforce_cap(state, BASE) == 0
    interests.touch(state, WORDS[-1], source=interests.SOURCE_TOPIC, ref="r", now=BASE)
    assert interests.enforce_cap(state, BASE) == 1
    live = interests.entries(state)
    assert len(live) == interests.CAP and WORDS[3] not in [e["topic"] for e in live]
    gone = interests.find(state, WORDS[3])
    assert gone["status"] == interests.FADED and gone["evicted"] is True
    assert len(interests.entries(state, status=None)) == interests.CAP + 1


# ----------------------------------------------------------- 8. the meta cap


def test_a_THIRD_self_referential_entry_is_REFUSED():
    state = interests.empty_state()
    first = ("how my own memory works", "reading my code", "what self-awareness is")
    assert all(interests.is_meta(t) for t in first)
    assert not interests.is_meta("how barn owls hunt")
    got = [interests.touch(state, t, source=interests.SOURCE_THEME, ref="r", now=BASE)
           for t in first]
    assert got == [interests.ADDED, interests.ADDED, interests.META_REFUSED]
    assert len(interests.entries(state, status=None)) == interests.META_CAP
    #: An entry about the world is still admitted, and an existing meta entry
    #: is still reinforced: the cap is on how many, not on evidence.
    assert interests.touch(state, "tides", source=interests.SOURCE_THEME, ref="r",
                           now=BASE) == interests.ADDED
    assert interests.touch(state, first[0], source=interests.SOURCE_THEME, ref="r2",
                           now=BASE) == interests.REINFORCED


# ---------------------------------------------------------- 9. the Self line


def seeded(store) -> list[str]:
    """Four interests in a known charge order, saved through `save`."""
    state = interests.load(store)
    for n, word in zip((4, 3, 2, 1), WORDS[:4], strict=True):
        for i in range(n):
            interests.touch(state, word, source=interests.SOURCE_MUSIC, ref=f"r{i}", now=BASE)
    assert interests.save(store, state, now=BASE)
    return list(WORDS[:4])


def test_the_line_is_the_TOP_THREE_by_charge_and_NONE_when_empty(store):
    assert interests.render_line(interests.load(store)) == ""
    words = seeded(store)
    row = interests.load(store)
    assert row["line"] == "Interests: " + ", ".join(words[:interests.SELF_TOP])


def test_the_SELF_BLOCK_renders_the_line_after_the_goal_line(store):
    """MUTATION: drop the `interests` LineSpec, or `mind.interests` from the
    read set."""
    from brain.context import self_block
    from brain.context.blocks import SELF_EXTRA_KEYS, SELF_LINES

    seeded(store)
    row = interests.load(store)
    assert interests.STATE == self_block.INTERESTS_KEY
    assert interests.STATE in {k for k, _ in SELF_LINES} | set(SELF_EXTRA_KEYS)
    lines = self_block.compose({interests.STATE: row}, now=BASE, tz=TZ)
    assert row["line"] in lines
    assert self_block.compose({interests.STATE: interests.empty_state()},
                              now=BASE, tz=TZ) == []
    names = [spec.name for spec in self_block.LINES]
    assert names.index("goal") < names.index("interests") < names.index("intent")


# ----------------------------------------------------------- 10. relief READ


def test_READ_names_the_TOP_interest(store):
    """Brief 450 (4). The activity layer's context carries the top interest
    while reading is available, and `relief` names it. MUTATION: drop
    `interest` from `_relief_context`, from `relief.prepare`'s Pass, or the
    READ arm from `relief.apply`."""
    from types import SimpleNamespace

    from brain.mind_loop import activities as act

    words = seeded(store)
    assert interests.top_interest(store) == words[0]
    layer = act.Activities(SimpleNamespace(store=store))
    context = layer._relief_context(
        act.Readings(research_wired=True, research_quiet=True, tz=TZ), BASE)
    assert context["interest"] == words[0] and relief.READ in context["options"]
    closed = layer._relief_context(act.Readings(research_wired=True, tz=TZ), BASE)
    assert closed["interest"] == "", "no reading available, no subject"
    pass_ = relief.prepare(store, BASE, context={"options": [relief.READ, relief.WATCH],
                                                 "interest": context["interest"]})
    assert pass_.interest == words[0]
    assert f"If you read, it would be about: {words[0]}" in pass_.user
    got = relief.apply(store, BASE, {"choice": relief.READ, "why": "to settle",
                                     "thought": "something to read"}, pass_)
    assert got["decided"] and got["choice"] == relief.READ
    assert got["topic"] == words[0] and got["interest"] == words[0]
    #: Another choice is not given the interest as its subject.
    other = relief.apply(store, BASE, {"choice": relief.WATCH, "why": "to settle"}, pass_)
    assert other["decided"] and other["topic"] is None and "interest" not in other


def test_READ_with_NO_interest_is_as_it_was(store):
    pass_ = relief.prepare(store, BASE, context={"options": [relief.READ, relief.WATCH]})
    assert pass_.interest == "" and "If you read" not in pass_.user
    got = relief.apply(store, BASE, {"choice": relief.READ, "why": "to settle"}, pass_)
    assert got["decided"] and got["topic"] is None and "interest" not in got
    #: And READ not on offer names no subject.
    assert relief.prepare(None, BASE, context={"options": [relief.WATCH],
                                               "interest": "barn owls"}).interest == ""


# ------------------------------------------------------- 11. the READ doing


def _landed(store, got: dict[str, Any], **readings: Any) -> dict[str, Any]:
    """`Activities._relief_landed` over one finished deliberation."""
    import asyncio
    import time
    from types import SimpleNamespace

    from brain.mind_loop import activities as act

    task = act.Activities(SimpleNamespace(store=store))
    task._relief_asked_at = BASE
    task._relief_t0 = time.monotonic()
    loop = asyncio.new_event_loop()
    try:
        fut = loop.create_future()
        fut.set_result({"outcome": "ran", "decided": True, **got})
        r = act.Readings(research_wired=True, research_quiet=True, **readings)
        return task._relief_landed(fut, r, BASE)
    finally:
        loop.close()


def test_READ_of_an_interest_READS_ABOUT_IT(store):
    """Brief 450 (4): the reading pass is handed the interest as its topic.
    MUTATION: drop the `reading` arm in `_relief_landed`."""
    import asyncio
    from types import SimpleNamespace

    from brain.mind_loop import activities as act

    out = _landed(store, {"choice": relief.READ, "why": "to settle",
                          "topic": "barn owls", "interest": "barn owls"})
    assert out["act"] == "start" and out["choice"].name == act.READ
    assert out["reading"]["topic"] == "barn owls"
    assert out["relief"]["acted"] == "started read about barn owls"

    seen: list[dict[str, Any]] = []

    class Reading:
        async def mull(self, why: str = "", **kw: Any) -> dict[str, Any]:
            seen.append({"why": why, **kw})
            return {}

    async def go() -> dict[str, Any]:
        task = act.Activities(SimpleNamespace(store=store, inner_life=Reading()))
        doing = await task._read(**out["reading"])
        await task._reading
        return doing

    doing = asyncio.run(go())
    assert doing["topic"] == "barn owls" and seen[0]["topic"] == "barn owls"

    #: No interest: 318's own reading, as it was. Quiet (459's `asleep` door,
    #: bound to `RestScalar.quiet`): READ is not available, nothing starts.
    plain = _landed(store, {"choice": relief.READ, "why": "to settle"})
    assert plain["act"] == "start" and "reading" not in plain
    quiet = _landed(store, {"choice": relief.READ, "why": "to settle",
                            "interest": "barn owls"}, asleep=True)
    assert quiet["act"] == "fall" and "reading" not in quiet



# ------------------------------------------------------------ 12. /health


def test_HEALTH_carries_the_interest_count_under_mind(store):
    """Brief 450 (6). MUTATION: drop `interests` from `MindLoop.health`, or a
    key from either spelling."""
    from brain import row_keys

    assert set(interests.HEALTH_KEYS) == set(row_keys.HEALTH_MIND_INTERESTS_KEYS)
    assert "interests" not in row_keys.HEALTH_WRITES
    assert interests.health(store) == {"active": 0, "faded": 0, "meta": 0,
                                       "top": [], "last_pass": None}
    words = seeded(store)
    run(store)
    block = interests.health(store)
    assert block["active"] == len(active(store)) > 0
    assert block["top"] == words[:interests.SELF_TOP]
    assert block["last_pass"] == TARGET.isoformat()
    assert interests.health(None)["active"] is None


def test_the_MIND_LOOPS_health_carries_the_block(tmp_path):
    """The wiring: `/health.mind.interests` off a real store and a real loop.
    MUTATION: drop the `interests` line from `MindLoop.health`."""
    from brain.mind_loop.loop import MindConfig, MindLoop
    from brain.store import Store

    from brain import row_keys

    with Store.open(tmp_path / "bench-450.db") as real:
        words = seeded(real)
        mind = MindLoop(store=real, gateway=None,
                        config=MindConfig(enabled=True, prompts_root="prompts"),
                        clock=lambda: BASE + 1.0)
        block = mind.health()["interests"]
    assert set(block) == set(row_keys.HEALTH_MIND_INTERESTS_KEYS)
    assert block["active"] == 4 and block["top"] == words[:interests.SELF_TOP]
