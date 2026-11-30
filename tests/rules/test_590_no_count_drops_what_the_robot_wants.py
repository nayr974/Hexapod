"""BRIEF 590: no count drops what the robot wants.

589 took the agenda's cap away; its grep found the same kind standing at a
dozen more sites. Each one sorted as a WANTED THING (a held want, a concern,
a commitment, a stated intent, a curiosity, an interest, a goal, a finding,
a realization, a ritual) is cut by no count here: it leaves by its own rule
(its want decays under its floor, it is met, it is withdrawn, its shelf runs
out), and where a reader can show only so many it is shown the highest by
want, the rest staying stored (decisions 83 and 187).

One set per site, three tests each, every one RED on the pre-590 code:

* more than the old count are added, and all are still stored and reachable;
* the view (the reader that shows only some) shows the highest wants;
* one leaves by its own rule, and nothing else leaves.

Every instant is derived from a row this file seeds.
"""

from __future__ import annotations

from typing import Any

import pytest
from brain.social import moment as moment_mod
from brain.store import Store
from mind.common import iso, write_state

from mind import (
    candidates,
    curiosity,
    goals,
    intentions,
    interests,
    loom,
    preoccupation,
    residents,
    reverie,
    rituals,
    route,
)
from tests.rules.test_295_a_glance_has_its_own_budget import write_glance
from tests.rules.test_380_a_scene_event_reaches_the_mind import seeded_now
from tests.rules.test_499_what_it_found_reaches_him import _goal
from tests.rules.test_mind_loom import residents_line

DAY = 86400.0


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-590.db") as handle:
        yield handle


def _payload(store, key: str) -> dict[str, Any]:
    got = store.get("state", key)
    assert got is not None, key
    return dict(got["json"])


def _reseed(store, key: str, **fields: Any) -> None:
    store.set("state", key, {"json": {**_payload(store, key), **fields}}, writer="test")


def _status(store, key: str) -> str | None:
    got = store.get("state", key)
    return None if got is None else got["json"].get("status")


# ===================================================== 1. the held queue
# `candidates.hold` kept the newest five (`QUEUE_CAP`).

SEVEN = 7


def _held(i: int, *, value: float, shelf: float = candidates.SHELF_LIFE_S):
    return candidates.Candidate(source="curiosity", target=None, value=value,
                                lowest_rung=2, why=f"q{i}", shelf_life_s=shelf)


def test_held_seven_wants_are_all_held(store):
    """RED on pre-590 code: the queue kept the newest five. MUTATION: put
    back `[-QUEUE_CAP:]` on `hold`'s return."""
    now = seeded_now(store)
    queue: list[dict[str, Any]] = []
    for i in range(SEVEN):
        queue = candidates.hold(queue, _held(i, value=float(i)), now=now + i)
    assert [e["why"] for e in candidates.due(queue, now=now + SEVEN)] == [
        f"q{i}" for i in range(SEVEN)]


def test_held_the_flush_gives_the_gate_the_highest_want_and_one_entry_per_want(store):
    """The flush hands every held want to the gate, which decides them
    highest first (`moment.best_first`); the OLDEST here is the most wanted.
    And the same want held at seven ticks is ONE entry -- the count was all
    that kept the queue free of repeats (live 2026-11-21: 276 holds in one
    900 s window). RED on pre-590 code: the highest want was cut, and the
    repeats filled the five. MUTATION: put back the slice; or drop the
    `_held_want` replacement in `hold`."""
    now = [seeded_now(store)]
    wall0 = now[0]
    m = moment_mod.Moment(store, clock=lambda: now[0], wall=lambda: wall0)
    for i in range(SEVEN):
        now[0] += 1.0
        m.hold_candidate(_held(i, value=20.0 - i))
    flushed = m.flush_held()
    assert max(e["value"] for e in flushed) == 20.0
    assert len(flushed) == SEVEN

    for _ in range(SEVEN):
        now[0] += 1.0
        m.hold_candidate(_held(99, value=5.0))
    assert [e["why"] for e in m.flush_held()] == ["q99"]


def test_held_a_want_leaves_when_its_shelf_runs_out_and_no_other_does(store):
    """A held want with a 60 s shelf is gone at 61 s; the six held after it
    stay, and the flush takes them. RED on pre-590 code: the five cut two of
    the six with no shelf run out. MUTATION: put back the slice."""
    now = seeded_now(store)
    queue = candidates.hold([], _held(0, value=1.0, shelf=60.0), now=now)
    for i in range(1, SEVEN):
        queue = candidates.hold(queue, _held(i, value=1.0), now=now + i)
    left = candidates.due(queue, now=now + 61.0)
    assert [e["why"] for e in left] == [f"q{i}" for i in range(1, SEVEN)]


# =================================================== 2. preoccupation
# `_commit` kept the two strongest concerns (`MAX_ALIVE`).


def _concerns(store, now: float, n: int) -> None:
    write_state(store, preoccupation.STATE, {"concerns": [
        {"id": f"po-{i}", "concern": f"concern {i}", "beat_ids": [f"m90{i}"],
         "strength": 1.0 - 0.1 * i, "last": now} for i in range(n)]}, writer="test")


def _a_new_concern(store, now: float) -> dict[str, Any]:
    """`preoccupation.apply`, the real pass, on three real beats."""
    ids = [f"m{residents.admit_moment(store, f'the deadline moved again ({i})',
                                      now=now - 60 * (3 - i), source='felt_unnamed')}"
           for i in range(3)]
    return preoccupation.apply(store, now, {
        "concern": "the deadline is still unsettled", "beat_ids": ids,
        "watch_terms": ["deadline"], residents.TO_HIM_FIELD: "Is your deadline settled?"},
        preoccupation.prepare(store, now))


def test_preoccupation_five_concerns_are_all_kept(store):
    """Four standing concerns and a new one: five on the row. RED on pre-590
    code: the write kept the two strongest. MUTATION: put back
    `concerns[:MAX_ALIVE]`."""
    now = seeded_now(store)
    _concerns(store, now, 4)
    _a_new_concern(store, now)
    kept = {c["id"] for c in preoccupation.load(store)["concerns"]}
    assert {f"po-{i}" for i in range(4)} <= kept
    assert len(kept) == 5


def test_preoccupation_alive_shows_the_strongest_and_the_rest_stay(store):
    """`alive` (the brief's ON MY MIND) is the view: the two strongest. The
    other three stay on the row. RED on pre-590 code: they were deleted.
    MUTATION: put back the cut."""
    now = seeded_now(store)
    _concerns(store, now, 4)
    _a_new_concern(store, now)
    shown = preoccupation.alive(store, now)
    assert len(shown) == preoccupation.MAX_ALIVE
    strengths = sorted((preoccupation.strength_of(c, now)
                        for c in preoccupation.load(store)["concerns"]), reverse=True)
    assert [c["decayed"] for c in shown] == [round(s, 4) for s in
                                             strengths[:preoccupation.MAX_ALIVE]]
    assert len(preoccupation.load(store)["concerns"]) == 5


def test_preoccupation_a_concern_leaves_by_its_fade_and_no_other_does(store):
    """A concern last touched three days ago is under `ALIVE_AT` and `prune`
    lets it go; the four others stay. RED on pre-590 code: the write had
    already cut three of them. MUTATION: put back the cut."""
    now = seeded_now(store)
    _concerns(store, now, 4)
    state = preoccupation.load(store)
    state["concerns"][3]["last"] = now - 3 * DAY
    write_state(store, preoccupation.STATE, state, writer="test")
    #: The pass prunes at its start (`prepare`), and the nightly again.
    _a_new_concern(store, now)
    preoccupation.prune(store, now)
    kept = {c["id"] for c in preoccupation.load(store)["concerns"]}
    assert "po-3" not in kept
    assert {"po-0", "po-1", "po-2"} <= kept and len(kept) == 4


# ================================= 3. the durable commitments (route + intentions)
# `route.add_durable` cut the ledger to 30, `_reconcile_onto` the open to 20.

THIRTY_ONE = 31


def _durable(store, now: float, n: int = THIRTY_ONE) -> None:
    durable: dict[str, Any] = {}
    for i in range(n):
        route.add_durable(durable, now=now + i, date=iso(now)[:10], speaker="Ryan",
                          text=f"I will fix the shelf number {i} tomorrow",
                          intent=f"fix the shelf number {i}", when_hint="tomorrow")
    write_state(store, intentions.DURABLE_STATE, durable, writer="test")


def _open(store) -> list[dict[str, Any]]:
    return [r for r in intentions.durable_rows(store)[1] if r.get("status") == "open"]


def test_durable_thirty_one_commitments_are_all_open_after_the_reconcile(store):
    """RED on pre-590 code: the add cut the ledger to 30 and the reconcile
    the open rows to 20. MUTATION: put back either cut."""
    now = seeded_now(store)
    _durable(store, now)
    assert len(_open(store)) == THIRTY_ONE
    intentions._reconcile_onto(store, day=iso(now)[:10], now=now + DAY, done=(), due=())  # noqa: SLF001
    assert len(_open(store)) == THIRTY_ONE


def test_durable_the_oldest_commitment_is_the_one_carried(store):
    """`self_block._intent` carries the OLDEST open commitment ("Holding an
    intent"), and the promotion is handed every open row. RED on pre-590
    code: the oldest was the first cut. MUTATION: put back the add's cut."""
    now = seeded_now(store)
    _durable(store, now)
    rows = sorted(_open(store), key=lambda r: r["ts"])
    assert rows[0]["intent"] == "fix the shelf number 0"
    promoted = intentions.promote_durable(store, rows, day=iso(now)[:10], now=now + 60.0)
    assert len(promoted) == THIRTY_ONE


def test_durable_a_commitment_leaves_when_done_and_by_its_age(store):
    """Done: the reconcile resolves it. Aged: past `DURABLE_MAX_AGE_DAYS` all
    expire. Nothing else closes one. RED on pre-590 code: the cuts closed
    eleven with neither. MUTATION: put back either cut."""
    now = seeded_now(store)
    _durable(store, now)
    first = sorted(_open(store), key=lambda r: r["ts"])[0]["id"]
    intentions._reconcile_onto(store, day=iso(now)[:10], now=now + 60.0,  # noqa: SLF001
                               done=(first,), due=())
    left = _open(store)
    assert first not in {r["id"] for r in left}
    assert len(left) == THIRTY_ONE - 1
    late = now + (intentions.DURABLE_MAX_AGE_DAYS + 1) * DAY
    intentions._reconcile_onto(store, day=iso(late)[:10], now=late, done=(), due=())  # noqa: SLF001
    assert _open(store) == []


# ========================================== 4. the stated intents (route)
# `route.add_intent` kept the last twelve (`INTENT_MAX`).

THIRTEEN = 13
SAID = ("kettle", "garden", "laundry", "bicycle", "piano", "mailbox", "printer",
        "oven", "dishes", "plants", "garage", "window", "curtains", "lamp")


def _intents(now: float, n: int = THIRTEEN) -> dict[str, Any]:
    state: dict[str, Any] = {}
    for i in range(n):
        route.add_intent(state, now=now + i, speaker="Ryan",
                         text=f"I'm going to sort the {SAID[i]} out",
                         intent=f"sort the {SAID[i]}")
    return state


def test_route_thirteen_stated_intents_are_all_kept(store):
    """RED on pre-590 code: the ledger kept the last twelve. MUTATION: put
    back `intents[-INTENT_MAX:]`."""
    state = _intents(seeded_now(store))
    assert [i["intent"] for i in state["intents"]] == [f"sort the {w}" for w in
                                                       SAID[:THIRTEEN]]


def test_route_the_first_intent_stated_still_binds(store):
    """The bind (`match_intent`) reaches the OLDEST intent still in its
    twenty minutes. RED on pre-590 code: it had been cut. MUTATION: put back
    the slice."""
    now = seeded_now(store)
    state = _intents(now)
    bound = route.match_intent(state, "kettle", now + THIRTEEN)
    assert bound is not None and bound["intent"] == "sort the kettle"


def test_route_an_intent_leaves_by_its_ttl_or_by_firing(store):
    """Past `INTENT_TTL_S` the oldest is pruned at the next add; a fired one
    is pruned at once; the rest stay. RED on pre-590 code: twelve kept.
    MUTATION: put back the slice."""
    now = seeded_now(store)
    state = _intents(now - route.INTENT_TTL_S - 1.0, 1)
    for i in range(1, THIRTEEN + 1):
        route.add_intent(state, now=now + i, speaker="Ryan",
                         text=f"I'm going to sort the {SAID[i]} out",
                         intent=f"sort the {SAID[i]}")
    fired = route.match_intent(state, "garden", now + 20.0)
    assert fired is not None
    route.fire_intent(state, fired["_key"], now + 20.0)
    assert [i["intent"] for i in state["intents"]] == [
        f"sort the {w}" for w in SAID[2:THIRTEEN + 1]]


# ================================== 5. the curiosity budgets (residents + curiosity)
# `decay_curiosities` archived each class's overflow (`BUDGET_CAPS`).

OLD_CAPS = {"ephemeral": residents.EPHEMERAL_CAP, "glance": residents.GLANCE_CAP,
            "reflective": residents.REFLECTIVE_CAP}
WORDS = ("kettle", "garden", "laundry", "bicycle", "piano", "mailbox", "printer",
         "oven", "dishes", "plants", "garage", "window", "curtains", "lamp")


def _wondering(store, budget: str, i: int, at: float) -> str:
    """One row of `budget`, through its own writer."""
    if budget == "ephemeral":
        out = curiosity.add(store, f"why the {WORDS[i]} rattled", ephemeral=True, now=at)
        assert out["action"] == "added", out
        return str(out["key"])
    if budget == "glance":
        return write_glance(store, "object", f"{WORDS[i]}_thing", at=at)
    return residents.arm_curiosity(
        store, now=at, faculty="loom", kind="loom", arm_id=f"loom-{i}",
        question=f"he keeps the {WORDS[i]} near the door", watch_terms=[WORDS[i]],
        refractory_s=loom.OPPORTUNITY_REFRACTORY_S, expires_in_s=loom.ARM_TTL_S)


def _class_of(store, budget: str, now: float) -> list[str]:
    """The old cap plus two rows of `budget`, the FIRST the most wanted."""
    keys = []
    for i in range(OLD_CAPS[budget] + 2):
        key = _wondering(store, budget, i, now - 60.0 + i)
        _reseed(store, key, salience=round(0.9 - 0.02 * i, 4), last_decay_ts=now - 1.0)
        assert curiosity.curiosity_budget(key, _payload(store, key)) == budget
        keys.append(key)
    return keys


BUDGETS = sorted(OLD_CAPS)


@pytest.mark.parametrize("budget", BUDGETS)
def test_budget_past_the_old_cap_every_row_stays_open(store, budget):
    """RED on pre-590 code: the decay pass archived the overflow, the least
    wanted (the oldest glance). MUTATION: put back the `BUDGET_CAPS` loop."""
    now = seeded_now(store)
    keys = _class_of(store, budget, now)
    residents.decay_curiosities(store, now)
    assert [k for k in keys if _status(store, k) != "open"] == []


@pytest.mark.parametrize("budget", BUDGETS)
def test_budget_the_gate_is_offered_the_most_wanted_and_the_rest_stay_armed(store, budget):
    """`curiosity.candidates` offers each class's most wanted per tick, a
    view (`BUDGET_OFFERED_PER_TICK`, the old numbers); every row stays open
    and competes next tick. RED on pre-590 code: the two were archived.
    MUTATION: put back the loop; or offer every non-durable row."""
    now = seeded_now(store)
    keys = _class_of(store, budget, now)
    #: BRIEF 625b: he could be asked (a held row with nobody here is offered
    #: nothing; `test_625b`'s).
    residents.decay_curiosities(store, now, could_ask=True)
    offered = [c.why for c in curiosity.candidates(store, now)]
    assert offered == keys[:OLD_CAPS[budget]]
    assert all(_status(store, k) == "open" for k in keys)


@pytest.mark.parametrize("budget", BUDGETS)
def test_budget_a_row_leaves_by_its_own_rule_and_no_other_does(store, budget):
    """The ephemeral untouched three hours, the arm past its `expires_at`, the
    glance untouched thirty days: that one is archived by its own rule, and
    every other row stays. RED on pre-590 code: the cap archived another.
    MUTATION: put back the loop."""
    now = seeded_now(store)
    keys = _class_of(store, budget, now)
    gone = keys[-1]
    if budget == "ephemeral":
        _reseed(store, gone, last_touched_ts=now - residents.EPHEMERAL_ABANDON_S - 1.0)
    elif budget == "glance":
        _reseed(store, gone, last_touched_ts=now - residents.DURABLE_ABANDON_S - 1.0)
    else:
        _reseed(store, gone, expires_at=iso(now - 1.0))
    residents.decay_curiosities(store, now)
    assert _status(store, gone) == "archived"
    assert [k for k in keys[:-1] if _status(store, k) != "open"] == []


# ======================================================== 6. interests
# `enforce_cap` faded the lowest |charge| past sixteen (`CAP`).

TOPICS = ("gardening", "chess openings", "sourdough baking", "birdwatching",
          "jazz piano", "woodworking", "astronomy", "mountain biking", "origami",
          "beekeeping", "pottery", "rock climbing", "calligraphy", "fly fishing",
          "sailing", "knitting", "cycling routes", "tea ceremonies", "bonsai trees",
          "film photography")


def _interests(store, now: float) -> dict[str, Any]:
    """Twenty interests, the FIRST the strongest, then a finding feeds the
    first (`interests.feed`, the path that ran the cap)."""
    state = interests.load(store)
    for i, topic in enumerate(TOPICS):
        interests.touch(state, topic, source=interests.SOURCE_THEME, ref=f"r{i}", now=now)
        interests.find(state, topic)["charge"] = round(0.9 - 0.04 * i, 4)
    interests.save(store, state, now=now)
    out = interests.feed(store, TOPICS[0], ref="f1", now=now + 1.0)
    assert out["result"] != interests.REFUSED, out
    return interests.load(store)


def test_interests_twenty_stay_active(store):
    """RED on pre-590 code: the feed's `enforce_cap` faded four. MUTATION: put
    back `enforce_cap` in `feed`."""
    now = seeded_now(store)
    state = _interests(store, now)
    assert {e["topic"] for e in interests.entries(state)} == set(TOPICS)


def test_interests_the_readers_take_the_highest_charge(store):
    """`top` (every reader's view) is by charge, the line its top three; and
    every one of the twenty is in it, ranked. RED on pre-590 code: four were
    faded. MUTATION: put back `enforce_cap`."""
    now = seeded_now(store)
    state = _interests(store, now)
    ranked = interests.top(state, len(TOPICS))
    assert [e["topic"] for e in ranked] == list(TOPICS)
    assert interests.render_line(state) == interests.LINE_PREFIX + ", ".join(TOPICS[:3])


def test_interests_one_fades_under_its_floor_and_no_other_does(store):
    """An entry whose charge decays under `FADE_UNDER` is faded in place by
    `decay_entries`; the other nineteen stay active. RED on pre-590 code: the
    cap had faded four more. MUTATION: put back `enforce_cap`."""
    now = seeded_now(store)
    state = _interests(store, now)
    interests.find(state, TOPICS[-1])["charge"] = interests.FADE_UNDER + 0.001
    interests.decay_entries(state, now + 2 * DAY)
    faded = {e["topic"] for e in interests.entries(state, status=interests.FADED)}
    assert faded == {TOPICS[-1]}
    assert len(interests.entries(state)) == len(TOPICS) - 1


# ============================================================ 7. goals
# `decay_goals` paused the stalest active goal past five (`ACTIVE_CAP`).

SEVEN_GOALS = ("learn the card game rules", "find a better tea", "map the garden beds",
               "read about kettles", "learn three jazz chords", "plan the shelf",
               "follow the bird feeder")


def _goals(store, now: float) -> dict[str, Any]:
    """Seven active goals, the FIRST minted the stalest (6 days untouched)."""
    state = goals.load(store)
    for i, title in enumerate(SEVEN_GOALS):
        goal = goals.mint(state, title=title, now=now, next_step=f"look into {title}")
        assert goal is not None
        goal["last_progressed"] = iso(now - (6 - i) * DAY)
    goals.save(store, state, now=now)
    return goals.load(store)


def test_goals_seven_stay_active_through_the_ladder(store):
    """RED on pre-590 code: the ladder paused the two stalest past five.
    MUTATION: put back the active cap in `decay_goals`."""
    now = seeded_now(store)
    state = _goals(store, now)
    counts = goals.decay_goals(state, now)
    assert counts["paused"] == 0 and counts["over_cap"] == 0
    assert len(goals.active_goals(state)) == len(SEVEN_GOALS)


def test_goals_the_subconscious_is_shown_the_freshest(store):
    """The subconscious's wants show three goals: the freshest by the
    ladder's own measure, not the first three in row order (the oldest).
    RED on pre-590 code: row order. MUTATION: take `[:3]` of `active_goals`."""
    from brain.mind_loop.subconscious import build_wants

    now = seeded_now(store)
    _goals(store, now)
    shown = [w["line"] for w in build_wants(store, now) if w.get("ref") in
             {g["id"] for g in goals.active_goals(goals.load(store))}]
    assert [s.split(" (next:")[0] for s in shown] == [
        f"goal: {t}" for t in reversed(SEVEN_GOALS[-3:])]


def test_goals_a_goal_leaves_active_by_the_ladder_and_no_other_does(store):
    """A goal untouched past `PAUSE_AFTER_D` is paused by the ladder; the
    other six stay active. RED on pre-590 code: the cap paused one more.
    MUTATION: put back the active cap."""
    now = seeded_now(store)
    state = _goals(store, now)
    state["goals"][0]["last_progressed"] = iso(now - (goals.PAUSE_AFTER_D + 1) * DAY)
    counts = goals.decay_goals(state, now)
    assert counts["paused"] == 1
    assert {g["title"] for g in goals.active_goals(state)} == set(SEVEN_GOALS[1:])


# ========================================================= 8. findings
# `_lookup_onto` kept a goal's last four findings, told or not (`FINDINGS_KEEP`).

SIX = 6


def _six_findings(store, now: float) -> dict[str, Any]:
    goal = _goal(store, now)
    for i in range(SIX):
        out = goals.record_lookup(store, goal["id"], {"run_id": f"r-590-{i}", "found": [
            {"kind": "DETAIL", "key": f"k{i}", "text": f"Fact number {i} about sleeves.",
             "source": f"https://example.org/{i}"}]}, now=now + i)
        assert out["advanced"], out
    return goals.find(goals.load(store), goal["id"])


def test_findings_six_untold_are_all_kept(store):
    """RED on pre-590 code: the goal kept its last four, so the first two were
    gone before they were ever said. MUTATION: put back
    `[-FINDINGS_KEEP:]` on the findings."""
    now = seeded_now(store)
    goal = _six_findings(store, now)
    assert [f["n"] for f in goal[goals.FINDINGS_FIELD]] == list(range(1, SIX + 1))


def test_findings_the_newest_carries_every_older_untold_one(store):
    """The act site's words (`finding_note`) are the newest finding with the
    older untold ones it carries -- the first included. RED on pre-590 code:
    the first two were cut. MUTATION: put back the slice."""
    now = seeded_now(store)
    goal = _six_findings(store, now)
    note = goals.finding_note(store, goals.finding_key(goal["id"], SIX))
    assert "Fact number 5" in note and "Fact number 0" in note


def test_findings_leave_untold_only_by_being_told(store):
    """Told, all six are marked told; the next lookup keeps the last four told
    as the trail and the new untold one. RED on pre-590 code: four kept, the
    new one among them. MUTATION: put back the slice."""
    now = seeded_now(store)
    goal = _six_findings(store, now)
    assert goals.told(store, goals.finding_key(goal["id"], SIX), now=now + 10.0,
                      said="I looked it up") is not None
    out = goals.record_lookup(store, goal["id"], {"run_id": "r-590-7", "found": [
        {"kind": "DETAIL", "key": "k7", "text": "Fact number 7 about sleeves.",
         "source": "https://example.org/7"}]}, now=now + 20.0)
    assert out["advanced"], out
    kept = goals.find(goals.load(store), goal["id"])[goals.FINDINGS_FIELD]
    assert [(f["n"], bool(f.get(goals.TOLD_FIELD))) for f in kept] == [
        (3, True), (4, True), (5, True), (6, True), (7, False)]


# ===================================================== 9. loom and reverie
# `prepare` refused or displaced at the arm cap (`ARM_CAP`, 4 and 3).

THOUGHTS = (
    "he waits by the kettle rather than sitting down",
    "the kettle is the only appliance he talks to",
    "every kettle boil lands between two of his questions",
    "a cold kettle in the morning means he slept badly",
    "the kettle sings louder when the window is open",
    "nobody else in the house ever fills the kettle",
)
SPECS = {"loom": loom.LOOM, "reverie": reverie.REVERIE}


def _arm(store, spec, at: float, text: str) -> str:
    """Arm by `prepare` + `apply`, the production path, on new beats."""
    ids = [f"m{residents.admit_moment(store, f'{text} ({i})', now=at - 60 * (3 - i),
                                      source='felt_unnamed')}"
           for i in range(3)]
    pass_ = loom.prepare(store, at, spec)
    assert pass_ is not None, "the pass was refused before the arm was written"
    out = loom.apply(store, at, {"realization": text,
                                 residents.TO_HIM_FIELD: residents_line(text), "beat_ids": ids,
                                 "watch_terms": ["kettle"]}, pass_)
    assert out["armed"], out
    return str(out["armed"])


def _six_arms(store, spec, now: float) -> list[str]:
    return [_arm(store, spec, now + i, text) for i, text in enumerate(THOUGHTS)]


@pytest.mark.parametrize("name", sorted(SPECS))
def test_arms_six_thoughts_are_all_live(store, name):
    """RED on pre-590 code: at the cap the pass was refused (or displaced the
    weakest). MUTATION: put back the cap check in `prepare`."""
    now = seeded_now(store)
    spec = SPECS[name]
    keys = _six_arms(store, spec, now)
    assert {k for k, _row in residents.live_arms(store, spec.prefix, now + 10)} == set(keys)


@pytest.mark.parametrize("name", sorted(SPECS))
def test_arms_the_gate_is_offered_every_arm_the_most_wanted_first(store, name):
    """Each arm reaches the gate (`curiosity.candidates`, highest first).
    RED on pre-590 code: only the cap's arms existed. MUTATION: put back the
    cap check."""
    now = seeded_now(store)
    spec = SPECS[name]
    keys = _six_arms(store, spec, now)
    for i, key in enumerate(keys):
        _reseed(store, key, salience=round(0.5 + 0.05 * i, 4))
    offered = [c.why for c in curiosity.candidates(store, now + 10)]
    assert offered == list(reversed(keys))


@pytest.mark.parametrize("name", sorted(SPECS))
def test_arms_an_arm_leaves_at_its_shelf_life_and_no_other_does(store, name):
    """The first arm past its `expires_at` is not live and the decay pass
    archives it as expired; the five others stay. RED on pre-590 code: the
    cap kept the others out. MUTATION: put back the cap check."""
    now = seeded_now(store)
    spec = SPECS[name]
    keys = _six_arms(store, spec, now)
    _reseed(store, keys[0], expires_at=iso(now + 5.0))
    residents.decay_curiosities(store, now + 10)
    assert _status(store, keys[0]) == "archived"
    assert {k for k, _row in residents.live_arms(store, spec.prefix, now + 10)} == set(keys[1:])


# ========================================================== 10. rituals
# `propose` refused or displaced past twelve active (`ACTIVE_CAP`).

FOURTEEN = 14


def _rituals(store, now: float) -> list[dict[str, Any]]:
    """Fourteen proposed beats beside the row's two seeded ones (the morning
    greeting and the welcome back), so sixteen active against the old 12."""
    out = []
    for i in range(FOURTEEN):
        row = rituals.propose(store, title=f"Beat {i}", prompt=f"say hello {WORDS[i]}",
                              kind="first_presence_in_window", person="ryan", now=now,
                              window_start="00:00", window_end="23:59")
        assert row is not None, f"beat {i} was refused"
        out.append(row)
    return out


def test_rituals_fourteen_are_all_active(store):
    """RED on pre-590 code: past twelve the newcomer was refused or the
    weakest retired `displaced`. MUTATION: put back the cap in `propose`."""
    now = seeded_now(store)
    made = _rituals(store, now)
    active = {r["id"] for r in rituals.active(rituals.load(store))}
    assert {r["id"] for r in made} <= active


def test_rituals_the_fire_selection_takes_the_highest_want(store):
    """Confirmed, every beat is selectable, the highest priority first. RED on
    pre-590 code: two were never stored. MUTATION: put back the cap."""
    now = seeded_now(store)
    made = _rituals(store, now)
    state = rituals.load(store)
    for i, row in enumerate(state["rituals"]):
        row.update(status="confirmed", priority=1 + i)
    picked = rituals.selectable(state, person="ryan", now=now, today=iso(now)[:10],
                                seen_before={}, cadence={}, tz="UTC")
    assert {r["id"] for r in made} <= {r["id"] for r in picked}
    assert picked[0]["id"] == made[-1]["id"]


def test_rituals_a_beat_retires_by_its_lifecycle_and_no_other_does(store):
    """A candidate that never recurred past its retire window is retired by
    `lifecycle`; the other thirteen stand. RED on pre-590 code: two never
    stood. MUTATION: put back the cap."""
    now = seeded_now(store)
    made = _rituals(store, now)
    state = rituals.load(store)
    old = iso(now - (rituals.RETIRE_BASE_DAYS + 2) * DAY)[:10]
    rituals.find(state, made[0]["id"]).update(first_seen=old, created=old)
    changes = rituals.lifecycle(state, today=iso(now)[:10], cadence={})
    assert [c["id"] for c in changes] == [made[0]["id"]]
    active = {r["id"] for r in rituals.active(state)}
    assert {r["id"] for r in made[1:]} <= active and made[0]["id"] not in active


# =============================================== 11. the nightly goals prompt
# `current_goals_str` listed every open goal: a reader that relied on the
# active cap keeping the list short. Its view is the old count, the freshest.


def test_goals_prompt_shows_the_old_count_freshest_and_the_rest_stay_stored(store):
    """The nightly (and the day's propose) prompt shows `PROMPT_GOALS` (the
    old cap, 5) goals, the freshest by the ladder's own measure; the other
    two stay stored and active. RED on pre-fix code: all seven were listed,
    so the prompt grows with the goals. MUTATION: list every row."""
    now = seeded_now(store)
    state = _goals(store, now)
    text = goals.current_goals_str(state)
    shown = [t for t in SEVEN_GOALS if t in text]
    assert shown == list(SEVEN_GOALS[-5:])
    assert len(goals.active_goals(state)) == len(SEVEN_GOALS)
    assert goals.PROMPT_GOALS == 5


# ============================================ 12. one shared step pressure
# Planning's ruling on 590: with no active cap the step rate must not
# multiply with the active goals. Stepping is ONE pressure over the set.

MULL_S = 90.0


def _stepping_goals(now: float, n: int) -> dict[str, Any]:
    state = goals.empty_state()
    for i in range(n):
        goal = goals.mint(state, title=f"Read about owl number {i}", now=now,
                          next_step=f"Read about owl number {i} and note one fact")
        assert goal is not None
        goal["last_progressed"] = iso(now - i * 60.0)
    assert goals.doable(state["goals"][0])
    return state


def _replay_a_day(state: dict[str, Any], start: float) -> list[str]:
    """A mull every 90 s for a day; each due goal is stepped as
    `apply_daily_step` stamps it."""
    stepped = []
    t = start
    while t < start + DAY:
        goal = goals.daily_step_goal(state, t)
        if goal is not None:
            live = goals.find(state, goal["id"])
            live[goals.STEP_AT_FIELD] = iso(t)
            live["last_progressed"] = iso(t)
            stepped.append(str(goal["id"]))
        t += MULL_S
    return stepped


def test_thirty_active_goals_take_no_more_steps_in_a_day_than_fifteen(store):
    """RED on the per-goal-only gate: each goal was stepped again every
    12 h by its own pressure, so thirty goals took six times five's steps.
    MUTATION: drop the shared pressure in `daily_step_goal`.

    BRIEF 621: the shared half-life is one hour (about 24 a day), so five
    goals' own 12 h pressures now hold them under it; past the dozen that
    fills a day, more goals take no more steps -- fifteen and thirty both take
    the set's day, never more than one per half-life."""
    now = seeded_now(store)
    fifteen = len(_replay_a_day(_stepping_goals(now, 15), now))
    thirty = len(_replay_a_day(_stepping_goals(now, 30), now))
    assert 0 < thirty <= fifteen <= 86_400.0 / goals.SET_STEP_HL_S, (fifteen, thirty)


def test_the_highest_step_want_steps_first(store):
    """His answer waiting raises a goal's step want (`STEP_ANSWER_WANT`); that
    goal takes the step, though it is neither the focus nor the freshest.
    RED on pre-fix code: the focus, then the freshest, stepped first.
    MUTATION: rank by the old order."""
    now = seeded_now(store)
    state = _stepping_goals(now, 30)
    answered = state["goals"][-1]
    answered["heard"] = [{"at": iso(now - 30.0), "note": goals.HEARD_PREFIX + "owls hoot",
                          "turn": 7}]
    assert goals.step_want(answered) > goals.STEP_WANT
    assert goals.daily_step_goal(state, now)["id"] == answered["id"]
