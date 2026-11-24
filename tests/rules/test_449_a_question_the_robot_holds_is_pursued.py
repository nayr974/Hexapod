"""BRIEF 449: a question the robot holds is pursued.

Decision 170 ("I'd hope for a richer variety of goals and interests that it
actively pursues"), map item 1 of `docs/architecture/initiative-read-2026-11-12.md`:
a curiosity carried a route and a `trigger.classes` that nothing ran or
matched. Look and observe had no caller, the inner life's search RESOLVE closed
a question without `curiosity.resolve`, the nightly resolve passed no via or
source, no caller passed `ephemeral=True`, and the one act a curiosity causes
habituated it.

Every arm drives the real writers on a real `Store` under tmp_path. Every
instant is derived from a row the arm seeds -- the curiosity row's own
`last_touched_ts` or `created_at`, a ledger row's store-stamped `ts` -- and
there is no date literal here.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest
from brain.context import blocks
from brain.context.self_block import compose
from brain.mind_loop import inner_life as il
from brain.social import perform as perform_mod
from brain.store import Store
from mind.common import epoch, iso

from mind import agenda, curiosity, residents

from .test_367_a_bid_knows_what_caused_it import WHO, rig

LABEL = "teapot"
KEY = f"{residents.CURIOSITY_PREFIX}view.object.{LABEL}"
TZ = "UTC"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "test-449.db") as handle:
        yield handle


def _pursuit():
    """Imported in the arm, so each arm reds on its own on a tree without it."""
    from mind import pursuit

    return pursuit


def _row(store, key: str) -> dict[str, Any]:
    got = store.get("state", key)
    assert got is not None, key
    return dict(got["json"])


def _moment(store, now: float) -> Any:
    """`Moment._note_view`'s own state, as test 444 builds it."""
    from brain.social import moment as moment_mod

    made = moment_mod.Moment.__new__(moment_mod.Moment)
    made._store = store              # noqa: SLF001
    made._view_noted = None          # noqa: SLF001
    made._wall = lambda: now         # noqa: SLF001
    made.curiosities_noted = 0
    return made


def _glance(store) -> float:
    """A `view.object` row through its real minter. Returns the row's stamp."""
    _moment(store, time.time())._note_view(why="object", subject=LABEL)  # noqa: SLF001
    return float(_row(store, KEY)["last_touched_ts"])


def _object_enter(store, label: str = LABEL) -> tuple[int, float]:
    """One perception `object.enter` row; returns its id and store-stamped instant."""
    ident = store.append("ledger", {"source": "perception",
                                    "json": {"event": "object.enter",
                                             "key": f"{label}-track-1", "label": label}},
                         writer="perception.objects")
    row = store.query("ledger", where={"id": ident})[0]
    return int(ident), float(epoch(row["ts"]))


def _room(store, at: float, *labels: str) -> None:
    store.set("state", "room_now", {"json": {"ts": iso(at),
                                             "objects": [{"label": x} for x in labels]}},
              writer="perception.room")


def _memory(store, event: str) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": "memory"}, order="id")
            if isinstance(r.get("json"), dict) and r["json"].get("event") == event]


def _opportunities(store) -> list[dict[str, Any]]:
    return _memory(store, "curiosity.opportunity")


def _opportunity_id(store) -> int:
    rows = [r for r in store.query("ledger", where={"source": "memory"}, order="id")
            if isinstance(r.get("json"), dict)
            and r["json"].get("event") == "curiosity.opportunity"]
    return int(rows[-1]["id"])


# ---------------------------------------------------------- (1) OPPORTUNITY


def test_A_TRIGGER_CLASS_MATCHING_A_VIEW_OBJECT_LABEL_WRITES_ONE_OPPORTUNITY(store):
    """WHAT REDS THIS (pre-449): `trigger.classes` was written and never matched,
    so an `object.enter` of the very label a glance is about did nothing."""
    p = _pursuit()
    born = _glance(store)
    p.tick(store, now=born, tz=TZ)                  # the cursor starts here
    assert _opportunities(store) == []

    _, seen = _object_enter(store)
    p.tick(store, now=seen, tz=TZ)
    got = _opportunities(store)
    assert len(got) == 1
    assert got[0]["key"] == KEY and got[0]["label"] == LABEL
    assert got[0]["route"] == "look"
    row = _row(store, KEY)
    assert row["opportunity"]["label"] == LABEL
    assert row["salience"] == curiosity.SPIKE_SALIENCE

    #: AND NO SECOND WHILE THE FIRST'S PRESSURE HOLDS (484: the refractory is
    #: its half-life), however often the label comes back.
    _, again = _object_enter(store)
    p.tick(store, now=again + curiosity.TRIGGER_REFRACTORY_S - 1.0, tz=TZ)
    assert len(_opportunities(store)) == 1


def test_TWO_OPPORTUNITIES_PROMOTE_AN_EPHEMERAL_GLANCE(store):
    """WHAT REDS THIS (pre-449): the view.object minter wrote `ephemeral: False`,
    so promotion (two spikes) was unreachable: 438 counted 0 promoted ever."""
    p = _pursuit()
    born = _glance(store)
    row = _row(store, KEY)
    assert row["ephemeral"] is True

    p.tick(store, now=born, tz=TZ)
    _, seen = _object_enter(store)
    p.tick(store, now=seen, tz=TZ)
    assert len(_opportunities(store)) == 1
    assert _row(store, KEY)["ephemeral"] is True

    _, back = _object_enter(store)
    p.tick(store, now=back + curiosity.TRIGGER_REFRACTORY_S + 1.0, tz=TZ)
    row = _row(store, KEY)
    assert len(_opportunities(store)) == 2
    assert row["spikes"] == curiosity.PROMOTE_SPIKES
    assert row["ephemeral"] is False and row.get("promoted_at")


def test_ARM_CURIOSITY_TAKES_AN_EPHEMERAL_PARAMETER_and_a_promoted_row_stays_durable(store):
    """RULING (10): `ephemeral` was hard-coded False in `arm_curiosity`."""
    now = time.time()
    key = residents.arm_curiosity(store, now=now, faculty="test", kind=residents.KIND_LOOM,
                                  arm_id="loom-449", question="Is the kettle on again?",
                                  watch_terms=["kettle"], refractory_s=60.0,
                                  ephemeral=True)
    born = float(_row(store, key)["last_touched_ts"])
    assert _row(store, key)["ephemeral"] is True
    curiosity.spike(store, key, now=born + 1.0)
    curiosity.spike(store, key, now=born + 2.0)
    assert _row(store, key)["ephemeral"] is False
    residents.arm_curiosity(store, now=born + 3.0, faculty="test", kind=residents.KIND_LOOM,
                            arm_id="loom-449", question="Is the kettle on again?",
                            watch_terms=["kettle"], refractory_s=60.0, ephemeral=True)
    row = _row(store, key)
    assert row["ephemeral"] is False and row["spikes"] == curiosity.PROMOTE_SPIKES


# ---------------------------------------------------------- (8)-(11) the ruling


@pytest.mark.parametrize(("cls", "label"), [
    ("bottle cap", "bottle_cap"), ("Water Bottle", "bottle"), ("Bottles", "bottle"),
    ("mug", "cup"), ("laptop", "monitor"), ("glasses", "glass"), ("pens", "pen"),
])
def test_ONE_NORMALISER_ON_BOTH_SIDES_matches_the_spellings_that_name_one_thing(cls, label):
    """WHAT REDS THIS (pre-449): a plain compare -- 17 of 764 classes matched."""
    assert _pursuit().matches(cls, label)


@pytest.mark.parametrize(("cls", "label"), [
    ("bottle", "bottle_cap"), ("doze", "lamp"), ("trust", "book"), ("glasses", "cup")])
def test_THE_NORMALISER_DOES_NOT_MATCH_DIFFERENT_THINGS(cls, label):
    assert not _pursuit().matches(cls, label)


def test_THE_NORMALISER_IS_PERCEPTIONS_AND_THE_CONSOLES_RULE():
    from brain.console import perception_views as pv

    from mind import labels
    from perception import detect_objects

    assert labels.ALIASES == detect_objects.ALIASES == pv.OBJECT_CLASS_ALIASES
    for raw in ("Water Bottle", "lamp base", "Monitor", "Bottle-Cap", "vinyl record"):
        assert labels.token(raw) == pv._normalise_token(raw)  # noqa: SLF001
        assert labels.normalise(raw) == labels.normalise(detect_objects.normalise(raw))
        assert labels.normalise(raw) == labels.normalise(pv._normalise_ref(raw))  # noqa: SLF001


def _scene(store, at: float, *, who: str = WHO, activity: str = "") -> None:
    store.set("state", "social.scene", {"json": {"ts": iso(at), "people": [{"who": who}],
                                                 "activity": activity}},
              writer="brain.social.scene")


def test_RYAN_MATCHES_ID_RYAN_on_the_person_arm(store):
    """RULING (9): persons against `scene.people[].who`, `id:` stripped, and
    against `trigger.person`."""
    p = _pursuit()
    assert p.person_matches("Ryan", "id:Ryan") and not p.person_matches("Ryan", "anon:1")
    now = time.time()
    key = residents.arm_curiosity(store, now=now, faculty="test", kind=residents.KIND_LOOM,
                                  arm_id="loom-ryan", question="Does he still read at night?",
                                  watch_terms=["reading"], refractory_s=60.0, person="Ryan")
    born = float(_row(store, key)["last_touched_ts"])
    p.tick(store, now=born, tz=TZ)
    assert _opportunities(store) == []
    _scene(store, born)
    p.tick(store, now=born + 1.0, tz=TZ)
    got = _opportunities(store)
    assert len(got) == 1 and got[0]["arm"] == "person" and got[0]["label"] == WHO


def test_AN_ACTIVITY_CLASS_MATCHES_THE_SCENES_ACTIVITY(store):
    p = _pursuit()
    now = time.time()
    key = residents.arm_curiosity(store, now=now, faculty="test", kind=residents.KIND_LOOM,
                                  arm_id="loom-read", question="What is he reading lately?",
                                  watch_terms=["reading"], refractory_s=60.0)
    born = float(_row(store, key)["last_touched_ts"])
    _scene(store, born, who="anon:9", activity="Reading")
    p.tick(store, now=born + 1.0, tz=TZ)
    got = _opportunities(store)
    assert len(got) == 1 and got[0]["arm"] == "activity"


def test_A_PRESENT_FIXTURE_WITH_NO_ENTER_EDGE_IN_THE_TICK_MATCHES_NOTHING(store):
    """RULING (9): 22 of 25 view arms are fixtures that never leave; `glasses`
    armed 1,931 times. Presence is not an opportunity; only the edge is."""
    p = _pursuit()
    born = _glance(store)
    p.tick(store, now=born, tz=TZ)
    store.set("state", "room_now", {"json": {"ts": iso(born),
                                             "objects": [{"label": LABEL}]}},
              writer="perception.room")
    _scene(store, born, who="anon:2")
    for step in range(3):
        p.tick(store, now=born + curiosity.TRIGGER_REFRACTORY_S * (step + 1), tz=TZ)
    assert _opportunities(store) == []


def test_TERMS_OF_ADMITS_A_SHORT_WORD_THE_CAMERA_CAN_SEE():
    """RULING (10): the four-letter floor kept `pen`, `cup` and `mug` unwatchable."""
    terms = residents.terms_of("a pen and a mug by the cup, and the open box")
    assert {"pen", "mug", "cup"} <= terms
    assert "and" not in terms and "the" not in terms
    assert "pen" not in residents.terms_of("a pencil")


def test_THE_THOUGHT_WRITERS_ARE_ASKED_FOR_A_WATCH_TERM_THE_CAMERA_CAN_SEE():
    """RULING (11): loom, reverie and preoccupation name what the camera sees."""
    from mind import loom, preoccupation, reverie

    for module in (loom, reverie, preoccupation):
        #: BRIEF 613: asked as a preference with no count ("at least one" was
        #: a bound nothing checks).
        assert "things the camera can see" in module.SYSTEM, module.__name__
        assert "headphones" in module.SYSTEM and "bottle cap" in module.SYSTEM


# ---------------------------------------------------------- (2) the look


def _look_ready(store) -> tuple[Any, Any, float]:
    p = _pursuit()
    born = _glance(store)
    p.tick(store, now=born, tz=TZ)
    _, seen = _object_enter(store)
    p.tick(store, now=seen, tz=TZ)
    r = rig(store, at=seen)
    got = [c for c in curiosity.candidates(store, seen, {"people": [{"who": WHO}]})
           if c.why == KEY]
    assert got, "the opportunity's row is no candidate"
    return r, got[0], seen


def test_THE_LOOK_ACT_LEAVES_THE_ROWS_HABITUATION_UNTOUCHED(store):
    """WHAT REDS THIS (pre-449): the one act a curiosity caused (a rung-2
    glance+curious) habituated the row that caused it, so looking spent the
    question it was looking for."""
    r, candidate, seen = _look_ready(store)
    assert candidate.meta.get("route") == "look"
    assert candidate.meta.get("look_at") == LABEL
    decision = r.decide(candidate)
    assert decision is not None and decision["act"] is True
    assert decision["rung"] == 2
    out = r.perform(decision)
    assert out["performed"] is True and out["act"]["delivered"] is True
    row = _row(store, KEY)
    assert curiosity.HABITUATION_FIELD not in row
    #: No muller on this rig: the question stays open with the look counted.
    assert row["status"] == "open" and row["looks"] == 1


class _Muller:
    """The inner life's `mull`, seen from `perform`: one pass, here the model's
    RESOLVE line applied through the inner life's own applier."""

    def __init__(self, store: Any, line: str | None) -> None:
        self.store, self.line, self.calls = store, line, []

    async def mull(self, why: str = "", *, now: float | None = None,
                   topic: str = "") -> dict[str, Any]:
        self.calls.append({"why": why, "topic": topic})
        if self.line:
            key, source = self.line.split(" | ")
            il.apply_effects(self.store, [{"kind": "RESOLVE", "key": key, "source": source}],
                             now=float(now or 0.0))
        return {"run_id": "r449"}


def test_THE_LOOK_IS_FOLLOWED_BY_ONE_PASS_THAT_RESOLVES_IT_VIA_LOOK(store):
    """WHAT REDS THIS (pre-449): no pass followed a look, and RESOLVE could cite
    only a turn, a tool row or a URL -- never what the robot saw."""
    r, candidate, seen = _look_ready(store)
    source = f"view:{_opportunity_id(store)}"
    muller = _Muller(store, f"{KEY} | {source}")
    decision = r.decide(candidate)
    out = asyncio.run(perform_mod.perform(decision, store=store, answerer=r.answerer,
                                          session_id="reachy", muller=muller, now=seen))
    assert out["performed"] is True
    assert len(muller.calls) == 1
    assert KEY in muller.calls[0]["topic"] and source in muller.calls[0]["topic"]
    row = _row(store, KEY)
    assert row["status"] == "resolved"
    assert row["resolve_via"] == "look" and row["resolved_source"] == source
    assert row["resolved_frivolous"] is False


# ---------------------------------------------------------- (3) the search


def test_A_SEARCH_RESOLVE_WITHOUT_A_SOURCE_IS_REFUSED_AND_ONE_WITH_A_SOURCE_RESOLVES(store):
    """WHAT REDS THIS (pre-449): a refused RESOLVE left no `curiosity.refused`
    count, and a sourced one wrote its own closure around `curiosity.resolve`,
    so no `resolve_via` and no route."""
    key = curiosity.add(store, "what year was the electric kettle invented",
                        now=time.time())["key"]
    born = float(epoch(_row(store, key)["created_at"]))

    il.apply_effects(store, [{"kind": "RESOLVE", "key": key, "source": ""}], now=born + 1.0)
    assert _row(store, key)["status"] == "open"
    refused = [r for r in _memory(store, residents.REFUSED_EVENT)
               if r.get("faculty") == "inner_life"]
    assert len(refused) == 1 and refused[0]["count"] == 1

    url = "https://example.invalid/kettle-history"
    il.apply_effects(store, [{"kind": "RESOLVE", "key": key, "source": url}], now=born + 2.0)
    row = _row(store, key)
    assert row["status"] == "resolved"
    assert row["resolve_via"] == "search" and row["resolved_source"] == url
    assert row["resolved_frivolous"] is False


# ---------------------------------------------------------- (4) the nightly


def _nightly_resolves(store, monkeypatch, key: str) -> float:
    import datetime as _dt

    from mind import becoming

    born = float(epoch(_row(store, key)["created_at"]))
    day = _dt.datetime.fromtimestamp(born, _dt.UTC).date()
    monkeypatch.setattr(becoming, "call_json", lambda *a, **k: (
        {"resolve": [{"id": key, "answer": "the defrost timer"}]}, ""))
    curiosity.nightly(store, None, day, tz=TZ)
    return becoming.ref_epoch(day, tz=TZ)


def test_THE_NIGHTLY_RESOLVE_IS_LABELLED_NIGHTLY(store, monkeypatch):
    """WHAT REDS THIS (pre-449): the nightly passed no via and no source, so its
    closure could not be told from a pursued one."""
    key = curiosity.add(store, "why does the freezer cycle twice a night",
                        now=time.time(), resolve_via="ask him or watch")["key"]
    _nightly_resolves(store, monkeypatch, key)
    row = _row(store, key)
    assert row["status"] == "resolved"
    assert row["resolve_via"] == "nightly"
    assert "resolved_source" not in row


def test_A_NIGHTLY_RESOLUTION_IS_COUNTED_APART_FROM_A_PURSUED_ONE(store, monkeypatch):
    """The On-my-mind counts and the Self block say how many were pursued and
    how many the night closed."""
    nightly_key = curiosity.add(store, "why does the freezer cycle twice a night",
                                now=time.time())["key"]
    looked_key = curiosity.add(store, "what is the new thing on the windowsill",
                               now=time.time())["key"]
    now = _nightly_resolves(store, monkeypatch, nightly_key)
    curiosity.resolve(store, looked_key, "a jade plant", now=now, via="look",
                      source="view:1")

    rendered = curiosity.render(store, now)
    assert rendered["resolved_nightly"] == 1 and rendered["resolved_pursued"] == 1
    counts = blocks.on_my_mind_resolutions(
        {k: r for k, r in curiosity.read_curiosities(store)})
    assert counts == {"resolved_pursued": 1, "resolved_nightly": 1}
    state = {key: (got or {}).get("json") for key, got in
             ((k, store.get("state", k)) for k, _ in blocks.SELF_LINES)}
    lines = [line for line in compose(state, now=now) if line.startswith("Questions settled")]
    assert len(lines) == 1
    assert "1 I pursued" in lines[0] and "1 closed by the nightly review" in lines[0]


# ---------------------------------------------------------- (5) the asked


def test_AN_ASKED_ROUTE_CURIOSITY_IS_ONE_AGENDA_ITEM_OF_VALUE_9_AND_A_SECOND_DAY_IS_HELD(store):
    """WHAT REDS THIS (pre-449): an asked-route curiosity reached the agenda only
    through a topic after two pieces of work, valued 5 -- under rung 4's 8."""
    p = _pursuit()
    #: seeded at noon of today (TZ is UTC): its cooling ends exactly a day after
    #: the raise, so a raise in the first minute of a day has no "next day"
    #: inside it (476's receipt seeded at 00:00:03Z and failed here)
    noon = time.time() // agenda.DAY_S * agenda.DAY_S + agenda.DAY_S / 2
    key = curiosity.add(store, "What is he building on the bench these days?",
                        now=noon, resolve_via="asked")["key"]
    curiosity.add(store, "Which of his records does he play the most?",
                  now=noon, resolve_via="asked")
    born = float(epoch(_row(store, key)["created_at"]))

    items = p.agenda_items(store, now=born, tz=TZ)
    assert len(items) == 1
    item = items[0]
    assert item.origin == "curiosity" and item.value == 9.0
    assert item.store_key.startswith(residents.CURIOSITY_PREFIX)

    agenda.collect(store, now=born, writers=(p,))
    state = agenda.load(store, now=born)
    mine = [r for r in state.get("items") or () if r.get("origin") == "curiosity"]
    assert len(mine) == 1
    ident = str(mine[0]["id"])
    family = agenda.family_of_row(state, ident)
    assert family == item.store_key

    #: Day one: raised in words and not taken up -- perform's own two marks,
    #: then the silence step the collect's watcher writes.
    agenda.mark_raised(state, ident, now=born, tz=TZ)
    agenda.note_family_raise(state, family, now=born, tz=TZ)
    agenda.family_cool(state, family, raised_ts=born)
    agenda.save(store, state)

    #: BRIEF 486: the step is pressure halving every 12 h (was a day); six
    #: hours on it still holds a plain want
    day_two = born + 6 * 3600.0
    agenda.collect(store, now=day_two, writers=(p,))
    state = agenda.load(store, now=day_two)
    row = next(r for r in state.get("items") or () if str(r.get("id")) == ident)
    assert agenda.family_blocked(state, row, now=day_two, tz=TZ) == "cooling"
    #: held: by its own raise's pressure (485) first, its family's under it
    assert agenda.due_refusal(state, row, now=day_two, moment=agenda.MOMENT_ANY,
                              tz=TZ) in (agenda.DUE_RAISE_PRESSURE,
                                         agenda.DUE_FAMILY_PREFIX + "cooling")


# ---------------------------------------------------------- (7) the prompt


def test_THE_ON_MY_MIND_INSTRUCTION_SAYS_A_LIVE_OPPORTUNITY_MAY_BE_LOOKED_AT_OR_ASKED():
    text = blocks.ON_MY_MIND_INSTRUCTION
    #: BRIEF 502 (2): it opens on "background" now, not "I hold these quietly".
    assert text.startswith("This is background")
    assert "opportunity" in text and "looked at or asked" in text


def test_THE_INNER_VOICE_BRIEF_CARRIES_THE_OPPORTUNITY_LINE(store):
    """WHAT REDS THIS (pre-449): `("OPPORTUNITY", _absent)`, brief.py:479."""
    from brain.mind_loop import brief as bf

    p = _pursuit()
    born = _glance(store)
    p.tick(store, now=born, tz=TZ)
    _, seen = _object_enter(store)
    p.tick(store, now=seen, tz=TZ)
    inputs = bf.read_inputs(store, seen, tz=TZ)
    emit = dict(bf.SECTIONS)["OPPORTUNITY"]
    lines = emit(inputs)
    assert len(lines) == 1 and lines[0].startswith("OPPORTUNITY:")
    assert LABEL in lines[0] and "haven't seen" in lines[0]
    #: and none once the opportunity is past its shelf.
    later = bf.read_inputs(store, seen + 2 * 900.0 + 1.0, tz=TZ)
    assert emit(later) == []


# ---------------------------------------------------------- 449 x 459: quiet

#: A detector class (`mind.labels.DETECTOR_CLASSES`), for the arms below that
#: turn the head: the camera can see a bottle.
SEEN = "bottle"
SEEN_KEY = f"{residents.CURIOSITY_PREFIX}view.object.{SEEN}"


def _glance_at(store, label: str) -> float:
    _moment(store, time.time())._note_view(why="object", subject=label)  # noqa: SLF001
    return float(_row(store, f"{residents.CURIOSITY_PREFIX}view.object.{label}")
                 ["last_touched_ts"])


def test_QUIET_HOLDS_THE_PURSUIT_no_opportunity_no_spike_and_no_stale_edge_after(store):
    """BRIEF 449 x 459. WHAT REDS THIS (pre-fix): `pursuit.tick` had no quiet,
    so from the first heavy blink a matched edge still wrote an opportunity,
    spiked the row and made its candidate a look -- a pursuit the robot starts
    while its eyes are closing."""
    p = _pursuit()
    born = _glance(store)
    p.tick(store, now=born, tz=TZ)
    before = _row(store, KEY)["salience"]
    _, seen = _object_enter(store)
    got = p.tick(store, now=seen, tz=TZ, quiet=True)
    assert got["quiet"] == 1 and got["opportunities"] == 0
    assert _opportunities(store) == []
    row = _row(store, KEY)
    assert row["salience"] == before and "opportunity" not in row
    #: the edge seen while quiet is not pursued stale once awake ...
    assert p.tick(store, now=seen + 1.0, tz=TZ)["opportunities"] == 0
    #: ... and a new edge awake is.
    _, again = _object_enter(store)
    assert p.tick(store, now=again, tz=TZ)["opportunities"] == 1


@pytest.mark.asyncio
async def test_THE_MIND_LOOPS_DOOR_HOLDS_THE_PURSUIT_AT_QUIET_and_admits_it_awake(store):
    """BRIEF 449 x 459: the residents poll passes its own door (`rest.quiet`,
    `app.py`'s `asleep=` binding) to the pursuit: at depth 0.3 nothing is
    pursued, at 0.29 the same edge is."""
    from brain.turn import gates as gates_mod

    from tests.conftest import rest_scalar_at
    from tests.rules.test_mind_loop_deliver import ScriptedGateway, make_engine, make_loop

    born = _glance(store)
    for depth, want in ((gates_mod.QUIET_DEPTH, 0), (0.29, 1)):
        scalar = rest_scalar_at(depth)
        engine = make_engine(store, ScriptedGateway())
        loop = make_loop(store, engine, clock=lambda: born, asleep=lambda s=scalar: s.quiet,
                         intent_enabled=False)
        await loop.tick_residents()                   # the cursor starts here
        _, seen = _object_enter(store)
        loop.clock = lambda s=seen: s
        out = await loop.tick_residents()
        assert out["pursuit"]["opportunities"] == want, depth
        assert len(_opportunities(store)) == want, depth


# ---------------------------------------------------------- 449 x 452: the object glance


class _Policies:
    def __init__(self) -> None:
        self.policies: list[Any] = []

    def set_policy(self, policy, *, now=None) -> bool:
        self.policies.append(policy)
        return True


def _seat(store, label: str, *, yaw: float = -0.6596) -> None:
    """The object's entity row, in `test_452`'s `look_store` shape, stamped now."""
    from brain.console import perception_views as pv

    store.set("entities", f"obj:{label}:1", {
        "kind": "object", "label": label, "yaw": yaw, "frame": "head_camera",
        "last_seen": pv._iso(time.time()), "confidence": 0.99, "source": "head",
    }, writer="perception.objects")


def _object_look(store, *, seat: bool) -> tuple[Any, list[Any]]:
    p = _pursuit()
    born = _glance_at(store, SEEN)
    p.tick(store, now=born, tz=TZ)
    if seat:
        _seat(store, SEEN)
    _, seen = _object_enter(store, SEEN)
    p.tick(store, now=seen, tz=TZ)
    r = rig(store, at=seen)
    relay = _Policies()
    r.answerer._relay = relay                        # noqa: SLF001
    got = [c for c in curiosity.candidates(store, seen, {"people": [{"who": WHO}]})
           if c.why == SEEN_KEY]
    assert got, "the opportunity's row is no candidate"
    decision = r.decide(got[0])
    assert decision is not None and decision["act"] is True and decision["rung"] == 2
    out = r.perform(decision)
    assert out["performed"] is True and out["act"]["delivered"] is True
    return out, relay.policies


def test_A_LOOK_TURNS_THE_HEAD_TO_THE_THING_it_is_about(store):
    """BRIEF 449 x 452 (6). WHAT REDS THIS (pre-fix): the look's glance part was
    `Glance(who)` -- his face -- because no social code could aim the head at a
    scene object; 452's `look.glance_for` is that primitive."""
    from brain.body.gaze_policy import Glance, is_bearing_glance

    _out, policies = _object_look(store, seat=True)
    glances = [g for g in policies if isinstance(g, Glance)]
    assert len(glances) == 1
    assert is_bearing_glance(glances[0]) and glances[0].label == SEEN
    assert glances[0].who is None


def test_A_LOOK_AT_A_THING_WITH_NO_BEARING_IS_THE_FACE_GLANCE_it_always_was(store):
    """The head is never turned toward an absence (`glance_for` None)."""
    from brain.body.gaze_policy import Glance, is_bearing_glance

    _out, policies = _object_look(store, seat=False)
    glances = [g for g in policies if isinstance(g, Glance)]
    assert len(glances) == 1 and not is_bearing_glance(glances[0])
    assert glances[0].who == WHO


def test_A_LOOK_NAMES_NO_OBJECT_ONCE_THE_ARM_IS_A_PERSON(store):
    """Only an object arm's label is a thing to look at."""
    key = curiosity.add(store, "what is he working on", now=time.time())["key"]
    row = _row(store, key)
    row["opportunity"] = {"at": time.time(), "label": "id:Ryan", "row": 1,
                          "route": "look", "arm": "person", "event_id": None}
    store.set("state", key, {"json": row}, writer="test")
    decision = {"source": "curiosity", "cause_source": key}
    assert perform_mod._look_label(store, decision, at=time.time()) == ""  # noqa: SLF001
